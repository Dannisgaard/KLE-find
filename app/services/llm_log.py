"""Writing and reading the LLM call log.

track() wraps one call to the LLM. It measures the time and writes one row when the
call ends, including when it fails. The write uses its own session, and a failing write
never reaches the caller: a LLM call must not fail because of its log.
"""

import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import database
from app.core.config import get_settings
from app.models.llm_log import LlmCallLog

logger = logging.getLogger(__name__)


@dataclass
class CallRecord:
    """Filled in while the call runs. The provider sets the usage and the detail."""

    kind: str
    model: str
    status: str = "ok"
    error_type: str | None = None
    duration_ms: int = 0
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    reasoning_tokens: int | None = None
    detail: str = ""

    def set_usage(self, usage: Any) -> None:
        """Copies the token counts from an OpenAI usage object. Missing values stay None."""
        if usage is None:
            return
        self.prompt_tokens = getattr(usage, "prompt_tokens", None)
        self.completion_tokens = getattr(usage, "completion_tokens", None)
        self.total_tokens = getattr(usage, "total_tokens", None)
        details = getattr(usage, "completion_tokens_details", None)
        self.reasoning_tokens = getattr(details, "reasoning_tokens", None) if details else None


@asynccontextmanager
async def track(kind: str, model: str) -> AsyncIterator[CallRecord]:
    record = CallRecord(kind=kind, model=model)
    started = time.perf_counter()
    try:
        yield record
    except Exception as exc:
        record.status = "error"
        # Only the exception type is stored, never its message.
        record.error_type = type(exc).__name__
        raise
    finally:
        record.duration_ms = int((time.perf_counter() - started) * 1000)
        await _write(record)


async def _write(record: CallRecord) -> None:
    settings = get_settings()
    if not settings.llm_log_enabled:
        return
    try:
        async with database.session_factory() as session:
            session.add(
                LlmCallLog(
                    created_at=datetime.now(UTC),
                    kind=record.kind,
                    model=record.model,
                    duration_ms=record.duration_ms,
                    status=record.status,
                    error_type=record.error_type,
                    prompt_tokens=record.prompt_tokens,
                    completion_tokens=record.completion_tokens,
                    total_tokens=record.total_tokens,
                    reasoning_tokens=record.reasoning_tokens,
                    detail=record.detail[:300],
                )
            )
            cutoff = datetime.now(UTC) - timedelta(days=settings.llm_log_retention_days)
            await session.execute(delete(LlmCallLog).where(LlmCallLog.created_at < cutoff))
            await session.commit()
    except Exception as exc:
        logger.warning("LLM-log kunne ikke skrives (%s)", type(exc).__name__)


async def list_calls(session: AsyncSession, limit: int) -> list[LlmCallLog]:
    result = await session.scalars(
        select(LlmCallLog).order_by(LlmCallLog.created_at.desc(), LlmCallLog.id.desc()).limit(limit)
    )
    return list(result.all())


async def summary(session: AsyncSession, days: int) -> dict[str, Any]:
    since = datetime.now(UTC) - timedelta(days=days)
    row = (
        await session.execute(
            select(
                func.count(LlmCallLog.id),
                func.count(LlmCallLog.id).filter(LlmCallLog.status == "error"),
                func.coalesce(func.sum(LlmCallLog.prompt_tokens), 0),
                func.coalesce(func.sum(LlmCallLog.completion_tokens), 0),
                func.coalesce(func.sum(LlmCallLog.total_tokens), 0),
                func.coalesce(func.avg(LlmCallLog.duration_ms), 0),
            ).where(LlmCallLog.created_at >= since)
        )
    ).one()
    return {
        "days": days,
        "calls": int(row[0]),
        "errors": int(row[1]),
        "prompt_tokens": int(row[2]),
        "completion_tokens": int(row[3]),
        "total_tokens": int(row[4]),
        "average_duration_ms": round(float(row[5])),
    }
