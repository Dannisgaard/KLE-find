"""LLM call log: rows are written with metadata, never with text, and a broken log never breaks a call."""

import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy import delete, select

from app.core import database
from app.main import app
from app.models.llm_log import LlmCallLog
from app.services import llm_log
from app.services.cpr import approve_text
from app.services.llm.base import Candidate, ToolSpec
from app.services.llm.openai_chat import OpenAiChatProvider
from app.services.llm.openai_provider import OpenAiProvider
from app.core.config import CprPolicy

MARKER = "MARKØR-SAG-7731"


@pytest.fixture
async def log_factory(monkeypatch, session_factory):  # type: ignore[no-untyped-def]
    """Points the log at the test database. Log rows are removed after each test."""
    monkeypatch.setattr(database, "session_factory", session_factory)
    yield session_factory
    async with session_factory() as session:
        async with session.begin():
            await session.execute(delete(LlmCallLog))


async def _rows(factory, model: str) -> list[LlmCallLog]:  # type: ignore[no-untyped-def]
    async with factory() as session:
        return list((await session.scalars(select(LlmCallLog).where(LlmCallLog.model == model))).all())


def _usage(prompt: int, completion: int, reasoning: int | None = None) -> SimpleNamespace:
    details = SimpleNamespace(reasoning_tokens=reasoning) if reasoning is not None else None
    return SimpleNamespace(
        prompt_tokens=prompt,
        completion_tokens=completion,
        total_tokens=prompt + completion,
        completion_tokens_details=details,
    )


class FakeClient:
    """Stands in for AsyncOpenAI. It returns one prepared response."""

    def __init__(self, response: object) -> None:
        self._response = response
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **kwargs: object) -> object:
        return self._response


async def test_track_writes_an_ok_row_with_tokens_and_time(log_factory) -> None:  # type: ignore[no-untyped-def]
    model = f"test-{uuid.uuid4()}"
    async with llm_log.track("rerank", model) as record:
        record.set_usage(_usage(120, 30, reasoning=10))
        record.detail = "3 kandidater, valgte 1"

    (row,) = await _rows(log_factory, model)
    assert (row.status, row.kind, row.error_type) == ("ok", "rerank", None)
    assert (row.prompt_tokens, row.completion_tokens, row.total_tokens, row.reasoning_tokens) == (120, 30, 150, 10)
    assert row.duration_ms >= 0
    assert row.detail == "3 kandidater, valgte 1"


async def test_failed_call_is_logged_by_type_and_the_error_goes_on(log_factory) -> None:  # type: ignore[no-untyped-def]
    model = f"test-{uuid.uuid4()}"

    with pytest.raises(ConnectionError):
        async with llm_log.track("chat", model):
            raise ConnectionError("secret network detail")

    (row,) = await _rows(log_factory, model)
    assert (row.status, row.error_type) == ("error", "ConnectionError")
    assert "secret" not in str(row.__dict__)


async def test_a_failing_log_write_never_breaks_the_call(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    def broken_factory() -> None:
        raise RuntimeError("database is down")

    monkeypatch.setattr(database, "session_factory", broken_factory)

    async with llm_log.track("rerank", "test-broken") as record:
        record.detail = "ok"
    # Reaching this line is the test: the call finished although the log could not be written.


async def test_provider_logs_metadata_and_never_the_case_text(log_factory) -> None:  # type: ignore[no-untyped-def]
    model = "gpt-6-luna"
    provider = OpenAiProvider(api_key="x", model=model, base_url=None, timeout_seconds=5)
    answer = '{"suggestions": [{"number": "02.02.00", "reasoning": "passer"}]}'
    provider._client = FakeClient(
        SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=answer))],
            usage=_usage(500, 40),
        )
    )
    text = approve_text(f"Sag: {MARKER} om carport", CprPolicy.REJECT)
    candidates = [Candidate(level="topic", number="02.02.00", title="T", excerpt="E")] * 3

    await provider.rerank(text, candidates)

    rows = [r for r in await _rows(log_factory, model) if r.kind == "rerank"]
    assert len(rows) == 1
    assert rows[0].detail == "3 kandidater, valgte 1"
    assert rows[0].total_tokens == 540
    for column in LlmCallLog.__table__.columns:
        value = getattr(rows[0], column.name)
        assert MARKER not in str(value)


async def test_chat_log_names_only_known_tools(log_factory) -> None:  # type: ignore[no-untyped-def]
    model = "gpt-6-luna"
    provider = OpenAiChatProvider(api_key="x", model=model, base_url=None, timeout_seconds=5)
    calls = [
        SimpleNamespace(id="c1", function=SimpleNamespace(name="get_topic", arguments='{"number": "02.02.00"}')),
        SimpleNamespace(id="c2", function=SimpleNamespace(name="Skriv hemmelighed", arguments="{}")),
    ]
    provider._client = FakeClient(
        SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=None, tool_calls=calls))],
            usage=_usage(900, 60),
        )
    )
    tools = [ToolSpec(name="get_topic", description="d", input_schema={"type": "object"})]
    from app.services.llm.base import ChatMessage

    await provider.complete([ChatMessage(role="user", content=MARKER)], tools)

    (row,) = [r for r in await _rows(log_factory, model) if r.kind == "chat"]
    assert row.detail == "1 beskeder, bad om: get_topic, ukendt værktøj"
    assert "hemmelighed" not in row.detail


async def test_summary_and_list_routes(log_factory, client) -> None:  # type: ignore[no-untyped-def]
    model = f"test-{uuid.uuid4()}"
    async with llm_log.track("rerank", model) as record:
        record.set_usage(_usage(10, 5))
    with pytest.raises(ValueError):
        async with llm_log.track("chat", model):
            raise ValueError("boom")

    listed = (await client.get("/api/v1/admin/llm-log", params={"limit": 500})).json()
    ours = [r for r in listed if r["model"] == model]
    assert {r["status"] for r in ours} == {"ok", "error"}

    summary = (await client.get("/api/v1/admin/llm-log/summary", params={"days": 1})).json()
    assert summary["calls"] >= 2
    assert summary["errors"] >= 1
    assert summary["total_tokens"] >= 15
