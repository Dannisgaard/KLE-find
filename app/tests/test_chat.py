"""Chat: the agent calls MCP tools, CPR text never reaches the LLM, and the chat is off without an LLM.

The LLM is a stub with scripted turns. The MCP server is the in-process one.
"""

import pytest
from fastmcp import Client

from app import mcp_server
from app.main import app
from app.services import chat as chat_service
from app.services import mcp_client
from app.services.kle_import import load_kle
from app.services.llm.base import ChatTurn, ToolCall
from app.services.llm.stub import StubChatProvider
from app.tests.test_mcp import mcp_database  # noqa: F401 - fixture reused


@pytest.fixture(autouse=True)
def in_process_mcp(monkeypatch):  # type: ignore[no-untyped-def]
    monkeypatch.setattr(mcp_client, "_client", lambda: Client(mcp_server.mcp))


@pytest.fixture(autouse=True)
def clear_overrides():  # type: ignore[no-untyped-def]
    yield
    app.dependency_overrides.pop(chat_service.get_chat_provider, None)


def _use(provider: StubChatProvider) -> None:
    app.dependency_overrides[chat_service.get_chat_provider] = lambda: provider


def _body(text: str = "Ansøgning om carport tæt på skel") -> dict:  # type: ignore[type-arg]
    return {
        "case_text": text,
        "suggestions": [{"number": "02.02.00", "title": "Bebyggelsens højde- og afstandsforhold"}],
        "messages": [{"role": "user", "content": "Passer et bedre nummer?"}],
    }


async def test_agent_calls_a_tool_and_answers(mcp_database, topic_plan_stub, facets_stub, client) -> None:  # type: ignore[no-untyped-def]
    await load_kle(mcp_database, topic_plan_stub, facets_stub)
    provider = StubChatProvider(
        [
            ChatTurn(text=None, tool_calls=[ToolCall(id="c1", name="get_topic", arguments={"number": "02.02.00"})]),
            ChatTurn(text="Nummer 02.02.00 passer godt.", tool_calls=[]),
        ]
    )
    _use(provider)

    response = await client.post("/api/v1/chat", json=_body())

    assert response.status_code == 200
    data = response.json()
    assert data["reply"] == "Nummer 02.02.00 passer godt."
    assert data["tool_calls"] == [{"name": "get_topic", "ok": True}]
    assert data["kle_numbers"] == ["02.02.00"]
    # The LLM saw the case text and the suggestions, and the tool list has no update_kle_data.
    first_call = provider.calls[0]
    assert "carport" in first_call["messages"][1].content.text
    assert "update_kle_data" not in first_call["tools"]


async def test_cpr_in_the_case_never_reaches_the_llm(client) -> None:  # type: ignore[no-untyped-def]
    provider = StubChatProvider([])
    _use(provider)

    response = await client.post("/api/v1/chat", json=_body("Sag vedr. 010170-1234"))

    assert response.status_code == 422
    assert response.json()["code"] == "cpr_found"
    assert "010170" not in response.text
    assert provider.calls == []


async def test_cpr_in_the_history_is_rejected_too(client) -> None:  # type: ignore[no-untyped-def]
    provider = StubChatProvider([])
    _use(provider)
    body = _body()
    body["messages"] = [
        {"role": "user", "content": "Mit CPR er 010170-1234"},
        {"role": "user", "content": "Hvad mener du?"},
    ]

    response = await client.post("/api/v1/chat", json=body)

    assert response.status_code == 422
    assert provider.calls == []


async def test_failed_tool_goes_back_to_the_llm(client) -> None:  # type: ignore[no-untyped-def]
    provider = StubChatProvider(
        [
            ChatTurn(text=None, tool_calls=[ToolCall(id="c1", name="get_topic", arguments={"number": "99.99.99"})]),
            ChatTurn(text="Nummeret findes ikke.", tool_calls=[]),
        ]
    )
    _use(provider)

    response = await client.post("/api/v1/chat", json=_body())

    data = response.json()
    assert data["reply"] == "Nummeret findes ikke."
    assert data["tool_calls"] == [{"name": "get_topic", "ok": False}]
    tool_message = provider.calls[1]["messages"][-1]
    assert tool_message.role == "tool"
    assert "findes ikke" in tool_message.content


async def test_chat_is_unavailable_without_an_llm(client) -> None:  # type: ignore[no-untyped-def]
    app.dependency_overrides[chat_service.get_chat_provider] = lambda: None

    response = await client.post("/api/v1/chat", json=_body())

    assert response.status_code == 503
    assert response.json()["code"] == "llm_unavailable"


class _BrokenProvider:
    async def complete(self, messages, tools):  # type: ignore[no-untyped-def]
        raise ConnectionError("network blocked")


async def test_llm_failure_gives_503_not_500(client) -> None:  # type: ignore[no-untyped-def]
    app.dependency_overrides[chat_service.get_chat_provider] = lambda: _BrokenProvider()

    response = await client.post("/api/v1/chat", json=_body())

    assert response.status_code == 503
    assert response.json()["code"] == "llm_unavailable"


async def test_last_message_must_be_from_the_user(client) -> None:  # type: ignore[no-untyped-def]
    _use(StubChatProvider([]))
    body = _body()
    body["messages"] = [{"role": "assistant", "content": "Hej"}]

    response = await client.post("/api/v1/chat", json=body)

    assert response.status_code == 422


async def test_document_suggestions_return_the_approved_case_text(client) -> None:  # type: ignore[no-untyped-def]
    files = {"file": ("sag.txt", "Ansøgning om byggetilladelse til carport".encode(), "text/plain")}

    response = await client.post("/api/v1/suggestions/document", files=files, data={"count": "3"})

    assert response.status_code == 200
    assert response.json()["case_text"] == "Ansøgning om byggetilladelse til carport"
