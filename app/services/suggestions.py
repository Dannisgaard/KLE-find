"""Suggestions: CPR check → candidates → LLM re-ranking, with a lexical fallback.

The service never depends on the LLM answering. A timeout, a network error or
an invalid answer returns the lexical ranking with reranked=False.
"""

import logging
from functools import lru_cache

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.exceptions import TooLargeError
from app.schemas.suggestions import SuggestionOut, SuggestionsOut
from app.services import kle_lookup
from app.services.cpr import approve_text
from app.services.llm.base import Candidate, LlmProvider, RankedSuggestion
from app.services.llm.openai_provider import OpenAiProvider
from app.services.search import SearchHit, search

logger = logging.getLogger(__name__)


class InvalidLlmAnswerError(Exception):
    """The LLM answer does not match the candidate list. It is rejected as a whole."""


async def suggest(
    session: AsyncSession,
    provider: LlmProvider | None,
    text: str,
    count: int,
    settings: Settings,
) -> SuggestionsOut:
    if len(text) > settings.max_text_length:
        raise TooLargeError(f"Teksten er længere end {settings.max_text_length} tegn")

    # 1. The CPR check comes first. Everything after it works on approved text only.
    approved = approve_text(text, settings.cpr_policy)

    # 2. Lexical candidates from the database.
    hits = await search(session, approved.text, settings.number_of_candidates)
    if not hits:
        return SuggestionsOut(suggestions=[], reranked=False, source="lexical")

    # 3. Re-ranking. Falls back to the lexical order on any failure.
    hits_by_number = {h.number: h for h in hits}
    picked: list[SearchHit] = hits[:count]
    reasoning_by_number: dict[str, str] = {}
    source = "lexical"
    if provider is not None:
        candidates = [
            Candidate(level=h.level, number=h.number, title=h.title, excerpt=h.excerpt) for h in hits
        ]
        try:
            ranked = await provider.rerank(approved, candidates)
            _validate_answer(ranked, hits_by_number, count)
            picked = [hits_by_number[r.number] for r in ranked]
            reasoning_by_number = {r.number: r.reasoning for r in ranked}
            source = "llm"
        except Exception as exc:
            # Only the exception type is logged. The text and the answer are never logged.
            logger.warning("LLM re-ranking failed, using lexical order (%s)", type(exc).__name__)

    suggestions = [
        await _to_output(session, hit, reasoning_by_number.get(hit.number)) for hit in picked
    ]
    return SuggestionsOut(suggestions=suggestions, reranked=source == "llm", source=source)


def _validate_answer(ranked: list[RankedSuggestion], hits_by_number: dict[str, SearchHit], count: int) -> None:
    if not ranked:
        raise InvalidLlmAnswerError("Tomt svar")
    numbers = [r.number for r in ranked]
    if len(set(numbers)) != len(numbers):
        raise InvalidLlmAnswerError("Samme nummer er valgt flere gange")
    unknown = [n for n in numbers if n not in hits_by_number]
    if unknown:
        # The model invented a number outside the candidate list. Reject the whole answer.
        raise InvalidLlmAnswerError("Svaret indeholder numre, der ikke er kandidater")
    if len(numbers) > count:
        raise InvalidLlmAnswerError("Svaret indeholder flere forslag end ønsket")


async def _to_output(session: AsyncSession, hit: SearchHit, reasoning: str | None) -> SuggestionOut:
    preservation: str | None = None
    deletion_rule: str | None = None
    sources = []
    if hit.level == "topic":
        topic = await kle_lookup.get_topic(session, hit.number)
        preservation = topic.preservation
        deletion_rule = topic.deletion_rule
        sources = topic.sources
    return SuggestionOut(
        number=hit.number,
        title=hit.title,
        level=hit.level,
        score=hit.score,
        reasoning=reasoning,
        preservation=preservation,
        deletion_rule=deletion_rule,
        sources=sources,
    )


def approved_case_text(text: str, settings: Settings) -> str:
    """The text as the LLM sees it: with CPR numbers masked under the mask policy."""
    return approve_text(text, settings.cpr_policy).text


@lru_cache
def _openai_provider() -> OpenAiProvider:
    settings = get_settings()
    return OpenAiProvider(
        api_key=settings.openai_api_key or "",
        model=settings.openai_model,
        base_url=settings.openai_base_url,
        timeout_seconds=settings.openai_timeout_seconds,
    )


def get_llm_provider() -> LlmProvider | None:
    """Dependency for the route. Returns None when the LLM is off or has no key.

    Then the lexical ranking is used directly.
    """
    settings = get_settings()
    if not settings.llm_enabled or not settings.openai_api_key:
        return None
    return _openai_provider()
