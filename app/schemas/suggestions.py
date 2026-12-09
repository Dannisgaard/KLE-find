"""Pydantic schemas for suggestions (input and output)."""

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.kle import SourceOut


class SuggestionIn(BaseModel):
    text: str = Field(min_length=1)
    count: int = Field(default=5, ge=1, le=25)


class SuggestionOut(BaseModel):
    number: str
    title: str
    level: str
    score: float
    reasoning: str | None
    preservation: str | None
    deletion_rule: str | None
    sources: list[SourceOut]


class SuggestionsOut(BaseModel):
    suggestions: list[SuggestionOut]
    # True when the LLM ranked the candidates. False means the lexical ranking was used.
    reranked: bool
    source: Literal["llm", "lexical"]


class DocumentSuggestionsOut(SuggestionsOut):
    """Suggestions from an uploaded document. case_text is the approved text, so the chat can show it."""

    case_text: str
