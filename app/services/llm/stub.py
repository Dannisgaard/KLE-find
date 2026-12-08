"""Deterministic provider for tests. It makes no network calls.

By default it reverses the candidate list, so tests can see that the LLM order
replaces the lexical order. It can also be told to raise an error, to test the
lexical fallback.
"""

from collections.abc import Sequence

from app.services.llm.base import ApprovedText, Candidate, RankedSuggestion


class StubProvider:
    def __init__(
        self,
        *,
        picks: Sequence[str] | None = None,
        error: Exception | None = None,
    ) -> None:
        self._picks = picks
        self._error = error

    async def rerank(
        self,
        text: ApprovedText,
        candidates: list[Candidate],
    ) -> list[RankedSuggestion]:
        if self._error is not None:
            raise self._error
        numbers = list(self._picks) if self._picks is not None else [c.number for c in reversed(candidates)]
        return [RankedSuggestion(number=n, reasoning=f"stub: {n}") for n in numbers]
