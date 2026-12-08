"""Fetching and idempotent loading of KLE data.

A load deletes all KLE rows and inserts them again in one transaction. Readers
therefore see either the old or the new edition, and a failure rolls everything
back. The status row in kle_version is written in its own transaction, so a
failed load can still be recorded.
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

import httpx
from sqlalchemy import delete, func, insert, literal_column, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.exceptions import LoadInProgressError
from app.models import (
    Facet,
    FacetCategory,
    Keyword,
    KleFilter,
    KleGroup,
    KleVersion,
    MainGroup,
    SearchDocument,
    SourceReference,
    Topic,
)
from app.services.kle_parser import (
    FacetCategoryData,
    KeywordRow,
    SourceRow,
    TopicPlanData,
    parse_facets,
    parse_topic_plan,
)

KLE_PATH_TOPIC_PLAN = "/resources/kle/emneplan"
KLE_PATH_FACETS = "/resources/kle/handlingsfacetter"


async def fetch_kle_xml(settings: Settings) -> tuple[bytes, bytes]:
    """Fetches the topic plan and the facets as raw XML bytes.

    The source only answers with XML. Do not set Accept to application/xml, as
    the server then replies 406.
    """
    async with httpx.AsyncClient(
        base_url=settings.kle_base_url,
        timeout=settings.kle_fetch_timeout_seconds,
        headers={"Accept": "*/*"},
    ) as client:
        topic_plan = await client.get(KLE_PATH_TOPIC_PLAN)
        topic_plan.raise_for_status()
        facets = await client.get(KLE_PATH_FACETS)
        facets.raise_for_status()
    return topic_plan.content, facets.content


async def load_kle(
    session_factory: async_sessionmaker[AsyncSession],
    topic_plan_xml: bytes,
    facets_xml: bytes,
) -> int:
    """Loads a complete KLE edition and returns the id of its kle_version row."""
    version_id = await _start_version(session_factory)
    try:
        topic_plan = parse_topic_plan(topic_plan_xml)
        facets = parse_facets(facets_xml)
        async with session_factory() as session:
            async with session.begin():
                topic_count = await _write_data(session, topic_plan, facets)
                version = await session.get(KleVersion, version_id)
                if version is None:
                    raise RuntimeError("The kle_version row disappeared during the load")
                version.status = "completed"
                version.publication_date = topic_plan.publication_date
                version.topic_count = topic_count
                version.finished_at = datetime.now(UTC)
    except Exception as exc:
        await _mark_failed(session_factory, version_id, exc)
        raise
    return version_id


async def _start_version(session_factory: async_sessionmaker[AsyncSession]) -> int:
    """Creates the status row with status 'running'.

    The partial unique index on status='running' allows only one load at a time,
    even if two calls arrive at the same moment.
    """
    async with session_factory() as session:
        try:
            async with session.begin():
                version = KleVersion(status="running", started_at=datetime.now(UTC))
                session.add(version)
                await session.flush()
                return version.id
        except IntegrityError as exc:
            raise LoadInProgressError("En KLE-indlæsning kører allerede") from exc


async def _mark_failed(
    session_factory: async_sessionmaker[AsyncSession],
    version_id: int,
    exc: Exception,
) -> None:
    # Only the exception type and a short message are recorded. Never log XML content.
    async with session_factory() as session:
        async with session.begin():
            version = await session.get(KleVersion, version_id)
            if version is not None:
                version.status = "failed"
                version.finished_at = datetime.now(UTC)
                version.error_message = f"{type(exc).__name__}: {str(exc)[:500]}"


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------


async def _write_data(
    session: AsyncSession,
    topic_plan: TopicPlanData,
    facets: list[FacetCategoryData],
) -> int:
    """Deletes the old KLE data and writes the new. Returns the number of topics."""
    # ON DELETE CASCADE removes the whole hierarchy below main groups and categories.
    await session.execute(delete(SearchDocument))
    await session.execute(delete(MainGroup))
    await session.execute(delete(FacetCategory))

    facet_id_by_number = await _write_facets(session, facets)
    topic_count = await _write_topic_plan(session, topic_plan, facet_id_by_number)
    await _write_search_documents(session, topic_plan, facets)
    return topic_count


async def _write_search_documents(
    session: AsyncSession,
    topic_plan: TopicPlanData,
    facets: list[FacetCategoryData],
) -> None:
    """Writes the denormalized search table, built from the parsed data.

    Keywords are joined into one text per row. The tsvector is set with
    SQLAlchemy constructs: title weight A, keywords B, guidance C.
    """
    rows: list[dict[str, Any]] = []
    for main_group in topic_plan.main_groups:
        rows.append(
            _search_row(
                "main_group",
                main_group.number,
                main_group.title,
                main_group.keywords,
                main_group.guidance,
            )
        )
        for group in main_group.groups:
            rows.append(
                _search_row("group", group.number, group.title, group.keywords, group.guidance)
            )
            for topic in group.topics:
                topic_facet_keywords = [keyword for _, keyword in topic.facet_keywords]
                rows.append(
                    _search_row(
                        "topic",
                        topic.number,
                        topic.title,
                        [*topic.keywords, *topic_facet_keywords],
                        topic.guidance,
                    )
                )
    for category in facets:
        for facet in category.facets:
            rows.append(
                _search_row("facet", facet.number, facet.title, facet.keywords, facet.guidance)
            )

    await _bulk_insert(session, SearchDocument, rows)
    await session.execute(
        update(SearchDocument).values(
            tsv=(
                func.setweight(
                    func.to_tsvector("danish", SearchDocument.title), literal_column("'A'")
                )
                .op("||")(
                    func.setweight(
                        func.to_tsvector("danish", SearchDocument.keyword_text),
                        literal_column("'B'"),
                    )
                )
                .op("||")(
                    func.setweight(
                        func.to_tsvector("danish", SearchDocument.guidance_text),
                        literal_column("'C'"),
                    )
                )
            )
        )
    )


def _search_row(
    level: str,
    number: str,
    title: str,
    keywords: Sequence[KeywordRow],
    guidance: str | None,
) -> dict[str, Any]:
    return {
        "level": level,
        "number": number,
        "title": title,
        "keyword_text": " ".join(keyword.text for keyword in keywords),
        "guidance_text": guidance or "",
    }


async def _write_facets(
    session: AsyncSession,
    categories: list[FacetCategoryData],
) -> dict[str, int]:
    facet_id_by_number: dict[str, int] = {}
    keyword_rows: list[dict[str, Any]] = []

    for category in categories:
        category_orm = FacetCategory(
            number=category.number,
            title=category.title,
            guidance=category.guidance,
            created_date=category.created_date,
            updated_date=category.updated_date,
        )
        session.add(category_orm)
        await session.flush()

        facet_orm = [
            Facet(
                number=facet.number,
                title=facet.title,
                guidance=facet.guidance,
                preservation=facet.preservation,
                created_date=facet.created_date,
                updated_date=facet.updated_date,
                facet_category_id=category_orm.id,
            )
            for facet in category.facets
        ]
        session.add_all(facet_orm)
        await session.flush()

        for facet, orm in zip(category.facets, facet_orm, strict=True):
            facet_id_by_number[facet.number] = orm.id
            keyword_rows += _keyword_rows(facet.keywords, "facet", facet_id=orm.id)

    await _bulk_insert(session, Keyword, keyword_rows)
    return facet_id_by_number


async def _write_topic_plan(
    session: AsyncSession,
    topic_plan: TopicPlanData,
    facet_id_by_number: dict[str, int],
) -> int:
    keyword_rows: list[dict[str, Any]] = []
    filter_rows: list[dict[str, Any]] = []
    source_rows: list[dict[str, Any]] = []
    # A topic's keywords per facet can only be linked to the topic's id after the topics are flushed.
    topic_facet_keywords: list[tuple[int, str, KeywordRow]] = []
    topic_count = 0

    for main_group in topic_plan.main_groups:
        main_group_orm = MainGroup(
            number=main_group.number,
            title=main_group.title,
            guidance=main_group.guidance,
            created_date=main_group.created_date,
            updated_date=main_group.updated_date,
        )
        session.add(main_group_orm)
        await session.flush()
        keyword_rows += _keyword_rows(
            main_group.keywords, "main_group", main_group_id=main_group_orm.id
        )
        filter_rows += _filter_rows(main_group.filter_titles, main_group_id=main_group_orm.id)

        group_orm = [
            KleGroup(
                number=group.number,
                title=group.title,
                guidance=group.guidance,
                created_date=group.created_date,
                updated_date=group.updated_date,
                main_group_id=main_group_orm.id,
            )
            for group in main_group.groups
        ]
        session.add_all(group_orm)
        await session.flush()

        for group, group_row in zip(main_group.groups, group_orm, strict=True):
            keyword_rows += _keyword_rows(group.keywords, "group", group_id=group_row.id)
            filter_rows += _filter_rows(group.filter_titles, group_id=group_row.id)
            source_rows += _source_rows(group.sources, group_id=group_row.id)

            topic_orm = [
                Topic(
                    number=topic.number,
                    title=topic.title,
                    guidance=topic.guidance,
                    preservation=topic.preservation,
                    deletion_rule=topic.deletion_rule,
                    created_date=topic.created_date,
                    updated_date=topic.updated_date,
                    group_id=group_row.id,
                )
                for topic in group.topics
            ]
            session.add_all(topic_orm)
            await session.flush()

            for topic, topic_row in zip(group.topics, topic_orm, strict=True):
                topic_count += 1
                keyword_rows += _keyword_rows(topic.keywords, "topic", topic_id=topic_row.id)
                filter_rows += _filter_rows(topic.filter_titles, topic_id=topic_row.id)
                source_rows += _source_rows(topic.sources, topic_id=topic_row.id)
                for facet_number, keyword in topic.facet_keywords:
                    topic_facet_keywords.append((topic_row.id, facet_number, keyword))

    for topic_id, facet_number, keyword in topic_facet_keywords:
        facet_id = facet_id_by_number.get(facet_number)
        if facet_id is None:
            # Better to fail the whole load than to silently drop keywords.
            raise ValueError(f"Topic refers to unknown facet {facet_number}")
        keyword_rows += _keyword_rows(
            [keyword], "topic_facet", topic_id=topic_id, facet_id=facet_id
        )

    await _bulk_insert(session, Keyword, keyword_rows)
    await _bulk_insert(session, KleFilter, filter_rows)
    await _bulk_insert(session, SourceReference, source_rows)
    return topic_count


# ---------------------------------------------------------------------------
# Row builders for bulk inserts
# ---------------------------------------------------------------------------


async def _bulk_insert(session: AsyncSession, model: type[Any], rows: Sequence[dict[str, Any]]) -> None:
    """Bulk insert through the ORM. Empty lists are skipped."""
    if rows:
        await session.execute(insert(model), list(rows))


def _keyword_rows(
    keywords: Sequence[KeywordRow],
    level: str,
    *,
    main_group_id: int | None = None,
    group_id: int | None = None,
    topic_id: int | None = None,
    facet_id: int | None = None,
) -> list[dict[str, Any]]:
    # Every row has the same keys, so executemany can be used.
    return [
        {
            "level": level,
            "position": keyword.position,
            "text": keyword.text,
            "main_group_id": main_group_id,
            "group_id": group_id,
            "topic_id": topic_id,
            "facet_id": facet_id,
        }
        for keyword in keywords
    ]


def _filter_rows(
    titles: Sequence[str],
    *,
    main_group_id: int | None = None,
    group_id: int | None = None,
    topic_id: int | None = None,
) -> list[dict[str, Any]]:
    return [
        {
            "title": title,
            "main_group_id": main_group_id,
            "group_id": group_id,
            "topic_id": topic_id,
        }
        for title in titles
    ]


def _source_rows(
    sources: Sequence[SourceRow],
    *,
    group_id: int | None = None,
    topic_id: int | None = None,
) -> list[dict[str, Any]]:
    return [
        {
            "position": position,
            "title": source.title,
            "paragraph_or_chapter": source.paragraph_or_chapter,
            "accession_number": source.accession_number,
            "url": source.url,
            "group_id": group_id,
            "topic_id": topic_id,
        }
        for position, source in enumerate(sources, 1)
    ]
