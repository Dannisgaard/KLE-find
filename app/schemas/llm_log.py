"""Pydantic schemas for the LLM call log (admin read API)."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class LlmCallOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    kind: str
    model: str
    duration_ms: int
    status: str
    error_type: str | None
    prompt_tokens: int | None
    completion_tokens: int | None
    total_tokens: int | None
    reasoning_tokens: int | None
    detail: str


class LlmSummaryOut(BaseModel):
    days: int
    calls: int
    errors: int
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    average_duration_ms: int
