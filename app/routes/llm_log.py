"""Admin read API for the LLM call log. The routes are thin and call the log service."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.schemas.llm_log import LlmCallOut, LlmSummaryOut
from app.services import llm_log as llm_log_service

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


@router.get("/llm-log", response_model=list[LlmCallOut])
async def list_llm_calls(
    session: Annotated[AsyncSession, Depends(get_session)],
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[Any]:
    return await llm_log_service.list_calls(session, limit)


@router.get("/llm-log/summary", response_model=LlmSummaryOut)
async def llm_summary(
    session: Annotated[AsyncSession, Depends(get_session)],
    days: Annotated[int, Query(ge=1, le=365)] = 7,
) -> dict[str, Any]:
    return await llm_log_service.summary(session, days)
