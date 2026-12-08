"""Import of KLE XML: parsing of the stub and idempotent loading into the database."""

from datetime import UTC, date, datetime

import pytest
from sqlalchemy import func, select

from app.core.exceptions import LoadInProgressError
from app.models import (
    Facet,
    FacetCategory,
    Keyword,
    KleFilter,
    KleGroup,
    KleVersion,
    MainGroup,
    SourceReference,
    Topic,
)
from app.services.kle_import import load_kle
from app.services.kle_parser import parse_facets, parse_topic_plan


def test_parser_reads_publication_date_and_hierarchy(topic_plan_stub: bytes) -> None:
    data = parse_topic_plan(topic_plan_stub)

    assert data.publication_date == date(2026, 11, 1)
    assert [m.number for m in data.main_groups] == ["02"]
    group = data.main_groups[0].groups[0]
    assert group.number == "02.02"
    assert [t.number for t in group.topics] == ["02.02.00", "02.02.01"]


def test_parser_turns_guidance_into_plain_text(topic_plan_stub: bytes) -> None:
    topic = parse_topic_plan(topic_plan_stub).main_groups[0].groups[0].topics[0]

    assert topic.guidance is not None
    assert "<" not in topic.guidance
    assert "- ansøgning om byggetilladelse" in topic.guidance
    assert "- tilladelse til carport & udhus" in topic.guidance


def test_parser_sorts_keywords_by_order(topic_plan_stub: bytes) -> None:
    group = parse_topic_plan(topic_plan_stub).main_groups[0].groups[0]

    assert [k.text for k in group.topics[0].keywords] == ["byggetilladelse", "tilladelse"]
    assert [k.text for k in group.keywords] == ["byggesag", "sagsbehandling"]


def test_parser_handles_missing_fields(topic_plan_stub: bytes) -> None:
    topic = parse_topic_plan(topic_plan_stub).main_groups[0].groups[0].topics[1]

    assert topic.guidance is None
    assert topic.deletion_rule is None
    assert topic.preservation == "B"
    assert topic.sources == []


def test_parser_links_topic_facet_keywords_to_facet_number(topic_plan_stub: bytes) -> None:
    topic = parse_topic_plan(topic_plan_stub).main_groups[0].groups[0].topics[0]

    assert [(number, k.text) for number, k in topic.facet_keywords] == [("A00", "byggesag")]


def test_parser_reads_facets(facets_stub: bytes) -> None:
    categories = parse_facets(facets_stub)

    assert [c.number for c in categories] == ["A"]
    assert [f.number for f in categories[0].facets] == ["A00", "A01"]
    assert categories[0].facets[1].keywords[0].text == "sagsbehandling"


async def _count(session_factory, model) -> int:  # type: ignore[no-untyped-def]
    async with session_factory() as session:
        return await session.scalar(select(func.count()).select_from(model)) or 0


async def test_load_writes_the_whole_hierarchy(session_factory, topic_plan_stub, facets_stub) -> None:
    version_id = await load_kle(session_factory, topic_plan_stub, facets_stub)

    assert await _count(session_factory, MainGroup) == 1
    assert await _count(session_factory, KleGroup) == 1
    assert await _count(session_factory, Topic) == 2
    assert await _count(session_factory, FacetCategory) == 1
    assert await _count(session_factory, Facet) == 2
    # Main group 1 + group 2 + topics 3 + facets 2 + topic-facet keyword 1
    assert await _count(session_factory, Keyword) == 9
    assert await _count(session_factory, KleFilter) == 1 + 1 + 2 + 1
    assert await _count(session_factory, SourceReference) == 2

    async with session_factory() as session:
        version = await session.get(KleVersion, version_id)
        assert version is not None
        assert version.status == "completed"
        assert version.topic_count == 2
        assert version.publication_date == date(2026, 11, 1)


async def test_loading_twice_gives_the_same_counts(session_factory, topic_plan_stub, facets_stub) -> None:
    models = (Topic, Keyword, KleFilter, SourceReference)

    await load_kle(session_factory, topic_plan_stub, facets_stub)
    first = {model: await _count(session_factory, model) for model in models}

    await load_kle(session_factory, topic_plan_stub, facets_stub)
    second = {model: await _count(session_factory, model) for model in models}

    assert first == second
    assert await _count(session_factory, MainGroup) == 1


async def test_failed_load_rolls_back(session_factory, topic_plan_stub, facets_stub) -> None:
    await load_kle(session_factory, topic_plan_stub, facets_stub)

    # The topic refers to facet A00, which is removed from the facets here.
    facets_without_a00 = facets_stub.replace(b"<HandlingsfacetNr>A00<", b"<HandlingsfacetNr>Z99<")
    with pytest.raises(ValueError, match="A00"):
        await load_kle(session_factory, topic_plan_stub, facets_without_a00)

    # The old edition is still there, and the status row says 'failed'.
    assert await _count(session_factory, Topic) == 2
    async with session_factory() as session:
        statuses = (await session.scalars(select(KleVersion.status).order_by(KleVersion.id))).all()
    assert list(statuses) == ["completed", "failed"]


async def test_concurrent_load_is_rejected(session_factory, topic_plan_stub, facets_stub) -> None:
    async with session_factory() as session:
        async with session.begin():
            session.add(KleVersion(status="running", started_at=datetime.now(UTC)))

    with pytest.raises(LoadInProgressError):
        await load_kle(session_factory, topic_plan_stub, facets_stub)
