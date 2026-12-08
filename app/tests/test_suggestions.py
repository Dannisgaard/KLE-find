"""Suggestions: CPR check, LLM re-ranking and lexical fallback. No network calls."""

import pytest

from app.core.config import CprPolicy, get_settings
from app.core.exceptions import CprFoundError
from app.services.kle_import import load_kle
from app.services.llm.base import ApprovedText, Candidate, RankedSuggestion
from app.services.llm.stub import StubProvider
from app.services.suggestions import suggest

FAKE_CPR = "010170-1234"
CASE = "Byggetilladelse til carport"


class RecordingProvider:
    """Records which text the provider received, then answers like StubProvider."""

    def __init__(self) -> None:
        self.texts: list[str] = []

    async def rerank(self, text: ApprovedText, candidates: list[Candidate]) -> list[RankedSuggestion]:
        self.texts.append(text.text)
        return await StubProvider().rerank(text, candidates)


async def _loaded(session_factory, topic_plan_stub, facets_stub) -> None:  # type: ignore[no-untyped-def]
    await load_kle(session_factory, topic_plan_stub, facets_stub)


async def test_llm_order_replaces_lexical_order(session_factory, topic_plan_stub, facets_stub) -> None:
    await _loaded(session_factory, topic_plan_stub, facets_stub)
    settings = get_settings()

    async with session_factory() as session:
        result = await suggest(session, StubProvider(), CASE, count=3, settings=settings)

    assert result.reranked is True
    assert result.source == "llm"
    assert result.suggestions[0].reasoning is not None
    assert result.suggestions[0].reasoning.startswith("stub:")


async def test_provider_error_falls_back_to_lexical(session_factory, topic_plan_stub, facets_stub) -> None:
    await _loaded(session_factory, topic_plan_stub, facets_stub)

    async with session_factory() as session:
        result = await suggest(
            session,
            StubProvider(error=TimeoutError("timeout")),
            CASE,
            count=3,
            settings=get_settings(),
        )

    assert result.reranked is False
    assert result.source == "lexical"
    assert result.suggestions
    assert all(s.reasoning is None for s in result.suggestions)


async def test_invented_number_rejects_the_whole_answer(session_factory, topic_plan_stub, facets_stub) -> None:
    await _loaded(session_factory, topic_plan_stub, facets_stub)

    async with session_factory() as session:
        result = await suggest(
            session,
            StubProvider(picks=["02.02.00", "99.99.99"]),
            CASE,
            count=3,
            settings=get_settings(),
        )

    assert result.reranked is False
    assert all(s.number != "99.99.99" for s in result.suggestions)


async def test_duplicate_numbers_reject_the_answer(session_factory, topic_plan_stub, facets_stub) -> None:
    await _loaded(session_factory, topic_plan_stub, facets_stub)

    async with session_factory() as session:
        result = await suggest(
            session,
            StubProvider(picks=["02.02.00", "02.02.00"]),
            CASE,
            count=3,
            settings=get_settings(),
        )

    assert result.reranked is False


async def test_cpr_text_never_reaches_the_provider(session_factory, topic_plan_stub, facets_stub) -> None:
    await _loaded(session_factory, topic_plan_stub, facets_stub)
    provider = RecordingProvider()

    async with session_factory() as session:
        with pytest.raises(CprFoundError) as info:
            await suggest(session, provider, f"Sag {FAKE_CPR}", count=3, settings=get_settings())

    assert info.value.finding_count == 1
    assert provider.texts == []


async def test_mask_policy_sends_only_masked_text(session_factory, topic_plan_stub, facets_stub) -> None:
    await _loaded(session_factory, topic_plan_stub, facets_stub)
    provider = RecordingProvider()
    settings = get_settings().model_copy(update={"cpr_policy": CprPolicy.MASK})

    async with session_factory() as session:
        await suggest(session, provider, f"Byggetilladelse {FAKE_CPR}", count=3, settings=settings)

    assert len(provider.texts) == 1
    assert "010170" not in provider.texts[0]
    assert "XXXXXX-XXXX" in provider.texts[0]


async def test_topic_suggestion_carries_retention_and_sources(session_factory, topic_plan_stub, facets_stub) -> None:
    await _loaded(session_factory, topic_plan_stub, facets_stub)

    async with session_factory() as session:
        result = await suggest(session, None, "byggetilladelse", count=1, settings=get_settings())

    first = result.suggestions[0]
    assert first.number == "02.02.00"
    assert first.preservation == "K"
    assert first.deletion_rule == "P1825D"
    assert [s.title for s in first.sources] == ["Byggeloven"]


async def test_no_candidates_gives_empty_result(session_factory, topic_plan_stub, facets_stub) -> None:
    await _loaded(session_factory, topic_plan_stub, facets_stub)

    async with session_factory() as session:
        result = await suggest(session, StubProvider(), "zzqxv", count=3, settings=get_settings())

    assert result.suggestions == []
    assert result.source == "lexical"
