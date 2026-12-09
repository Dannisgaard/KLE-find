"""Lookups of KLE elements by number, with their parents and children."""

from sqlalchemy import ColumnElement, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models import (
    Facet,
    FacetCategory,
    Keyword,
    KleFilter,
    KleGroup,
    MainGroup,
    SourceReference,
    Topic,
)
from app.schemas.kle import (
    FacetCategoryOut,
    FacetCategoryRef,
    FacetKeywordsOut,
    FacetOut,
    FacetSummary,
    GroupOut,
    GroupRef,
    GroupSummary,
    MainGroupSummary,
    KeywordOut,
    MainGroupOut,
    MainGroupRef,
    SourceOut,
    TopicOut,
    TopicSummary,
)


async def get_topic(session: AsyncSession, number: str) -> TopicOut:
    row = (
        await session.execute(
            select(Topic, KleGroup, MainGroup)
            .join(KleGroup, Topic.group_id == KleGroup.id)
            .join(MainGroup, KleGroup.main_group_id == MainGroup.id)
            .where(Topic.number == number)
        )
    ).one_or_none()
    if row is None:
        raise NotFoundError(f"Emnet {number} findes ikke")
    topic, group, main_group = row

    return TopicOut(
        number=topic.number,
        title=topic.title,
        guidance=topic.guidance,
        preservation=topic.preservation,
        deletion_rule=topic.deletion_rule,
        created_date=topic.created_date,
        updated_date=topic.updated_date,
        filter_titles=await _filter_titles(session, KleFilter.topic_id == topic.id),
        keywords=await _keywords(session, Keyword.level == "topic", Keyword.topic_id == topic.id),
        facet_keywords=await _topic_facet_keywords(session, topic.id),
        sources=await _sources(session, SourceReference.topic_id == topic.id),
        group=GroupRef(number=group.number, title=group.title),
        main_group=MainGroupRef(number=main_group.number, title=main_group.title),
    )


async def get_group(session: AsyncSession, number: str) -> GroupOut:
    row = (
        await session.execute(
            select(KleGroup, MainGroup)
            .join(MainGroup, KleGroup.main_group_id == MainGroup.id)
            .where(KleGroup.number == number)
        )
    ).one_or_none()
    if row is None:
        raise NotFoundError(f"Gruppen {number} findes ikke")
    group, main_group = row

    topics = await session.execute(
        select(Topic.number, Topic.title).where(Topic.group_id == group.id).order_by(Topic.number)
    )
    return GroupOut(
        number=group.number,
        title=group.title,
        guidance=group.guidance,
        created_date=group.created_date,
        updated_date=group.updated_date,
        filter_titles=await _filter_titles(session, KleFilter.group_id == group.id),
        keywords=await _keywords(session, Keyword.level == "group", Keyword.group_id == group.id),
        sources=await _sources(session, SourceReference.group_id == group.id),
        main_group=MainGroupRef(number=main_group.number, title=main_group.title),
        topics=[TopicSummary(number=n, title=t) for n, t in topics.all()],
    )


async def get_main_group(session: AsyncSession, number: str) -> MainGroupOut:
    main_group = (
        await session.scalars(select(MainGroup).where(MainGroup.number == number))
    ).one_or_none()
    if main_group is None:
        raise NotFoundError(f"Hovedgruppen {number} findes ikke")

    groups = await session.execute(
        select(KleGroup.number, KleGroup.title)
        .where(KleGroup.main_group_id == main_group.id)
        .order_by(KleGroup.number)
    )
    return MainGroupOut(
        number=main_group.number,
        title=main_group.title,
        guidance=main_group.guidance,
        created_date=main_group.created_date,
        updated_date=main_group.updated_date,
        filter_titles=await _filter_titles(session, KleFilter.main_group_id == main_group.id),
        keywords=await _keywords(
            session, Keyword.level == "main_group", Keyword.main_group_id == main_group.id
        ),
        groups=[GroupSummary(number=n, title=t) for n, t in groups.all()],
    )


async def list_main_groups(session: AsyncSession) -> list[MainGroupSummary]:
    main_groups = await session.execute(
        select(MainGroup.number, MainGroup.title).order_by(MainGroup.number)
    )
    return [MainGroupSummary(number=n, title=t) for n, t in main_groups.all()]


async def get_facet(session: AsyncSession, number: str) -> FacetOut:
    row = (
        await session.execute(
            select(Facet, FacetCategory)
            .join(FacetCategory, Facet.facet_category_id == FacetCategory.id)
            .where(Facet.number == number)
        )
    ).one_or_none()
    if row is None:
        raise NotFoundError(f"Handlingsfacetten {number} findes ikke")
    facet, category = row

    return FacetOut(
        number=facet.number,
        title=facet.title,
        guidance=facet.guidance,
        preservation=facet.preservation,
        created_date=facet.created_date,
        updated_date=facet.updated_date,
        keywords=await _keywords(session, Keyword.level == "facet", Keyword.facet_id == facet.id),
        category=FacetCategoryRef(number=category.number, title=category.title),
    )


async def list_facet_categories(session: AsyncSession) -> list[FacetCategoryOut]:
    categories = (
        await session.scalars(select(FacetCategory).order_by(FacetCategory.number))
    ).all()
    result: list[FacetCategoryOut] = []
    for category in categories:
        facets = await session.execute(
            select(Facet.number, Facet.title)
            .where(Facet.facet_category_id == category.id)
            .order_by(Facet.number)
        )
        result.append(
            FacetCategoryOut(
                number=category.number,
                title=category.title,
                guidance=category.guidance,
                created_date=category.created_date,
                updated_date=category.updated_date,
                facets=[FacetSummary(number=n, title=t) for n, t in facets.all()],
            )
        )
    return result


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _keywords(session: AsyncSession, *conditions: ColumnElement[bool]) -> list[KeywordOut]:
    rows = await session.execute(
        select(Keyword.text, Keyword.position).where(*conditions).order_by(Keyword.position)
    )
    return [KeywordOut(text=text, position=position) for text, position in rows.all()]


async def _topic_facet_keywords(session: AsyncSession, topic_id: int) -> list[FacetKeywordsOut]:
    rows = await session.execute(
        select(Facet.number, Keyword.text, Keyword.position)
        .join(Facet, Keyword.facet_id == Facet.id)
        .where(Keyword.level == "topic_facet", Keyword.topic_id == topic_id)
        .order_by(Facet.number, Keyword.position)
    )
    grouped: dict[str, list[KeywordOut]] = {}
    for facet_number, text, position in rows.all():
        grouped.setdefault(facet_number, []).append(KeywordOut(text=text, position=position))
    return [FacetKeywordsOut(facet_number=n, keywords=kw) for n, kw in grouped.items()]


async def _sources(session: AsyncSession, *conditions: ColumnElement[bool]) -> list[SourceOut]:
    sources = await session.scalars(
        select(SourceReference).where(*conditions).order_by(SourceReference.position)
    )
    return [
        SourceOut(
            title=source.title,
            paragraph_or_chapter=source.paragraph_or_chapter,
            accession_number=source.accession_number,
            url=source.url,
        )
        for source in sources.all()
    ]


async def _filter_titles(session: AsyncSession, condition: ColumnElement[bool]) -> list[str]:
    rows = await session.scalars(select(KleFilter.title).where(condition).order_by(KleFilter.id))
    return list(rows.all())
