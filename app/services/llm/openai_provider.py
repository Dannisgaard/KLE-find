"""OpenAI provider for re-ranking the candidates.

The provider accepts only ApprovedText, so the CPR check has always run before
any text leaves the system. The model may only pick numbers from the candidate
list. The service validates that again, after the answer has been parsed.
"""

from openai import AsyncOpenAI
from pydantic import BaseModel

from app.services.llm.base import ApprovedText, Candidate, RankedSuggestion
from app.services.llm_log import track

_SYSTEM_PROMPT = (
    "Du hjælper sagsbehandlere i en dansk kommune med at finde det rette KLE-nummer. "
    "Du får en sag som tekst og en liste af kandidater. "
    "Vælg de bedste kandidater, højst det antal brugeren beder om, og begrund hvert valg kort på dansk. "
    "Du må kun vælge numre fra kandidatlisten. Opfind aldrig numre. "
    'Svar kun med JSON i formen {"suggestions": [{"number": "...", "reasoning": "..."}]}.'
)


class _Pick(BaseModel):
    number: str
    reasoning: str


class _Answer(BaseModel):
    suggestions: list[_Pick]


def _user_message(text: ApprovedText, candidates: list[Candidate]) -> str:
    candidate_lines = "\n".join(
        f"- {c.number} | {c.level} | {c.title} | {c.excerpt}" for c in candidates
    )
    return f"Sag:\n{text.text}\n\nKandidater (nummer | niveau | titel | uddrag):\n{candidate_lines}"


class OpenAiProvider:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str | None,
        timeout_seconds: float,
    ) -> None:
        self._model = model
        # Retries are off. A failure falls back to the lexical ranking immediately.
        self._client = AsyncOpenAI(
            api_key=api_key,
            base_url=base_url or None,
            timeout=timeout_seconds,
            max_retries=0,
        )

    async def rerank(
        self,
        text: ApprovedText,
        candidates: list[Candidate],
    ) -> list[RankedSuggestion]:
        async with track("rerank", self._model) as record:
            response = await self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "system", "content": _SYSTEM_PROMPT},
                    {"role": "user", "content": _user_message(text, candidates)},
                ],
                response_format={"type": "json_object"},
            )
            record.set_usage(response.usage)
            content = response.choices[0].message.content or ""
            answer = _Answer.model_validate_json(content)
            # Counts only, never the text or the answer.
            record.detail = f"{len(candidates)} kandidater, valgte {len(answer.suggestions)}"
            return [RankedSuggestion(number=p.number, reasoning=p.reasoning) for p in answer.suggestions]
