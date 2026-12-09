"""MCP tools: they must give the same result as the routes. The database is the test database."""

from datetime import date

import pytest

from app import mcp_server
from app.core import database
from app.main import app
from app.services.kle_import import load_kle
from app.tests.test_update import StubKleSource


@pytest.fixture
def mcp_database(monkeypatch, session_factory):  # type: ignore[no-untyped-def]
    """The MCP tools read the session factory from the database module, so the test factory is patched in."""
    monkeypatch.setattr(database, "session_factory", session_factory)
    return session_factory


async def _call(name: str, arguments: dict) -> object:  # type: ignore[type-arg]
    content = (await mcp_server.mcp.call_tool(name, arguments)).structured_content
    # FastMCP wraps non-object results (lists) in {"result": ...}. Objects are returned as they are.
    return content["result"] if set(content) == {"result"} else content


async def test_all_tools_are_registered() -> None:
    names = {tool.name for tool in await mcp_server.mcp.list_tools()}

    assert names == {
        "search_kle",
        "suggest_kle",
        "get_topic",
        "list_main_groups",
        "get_group",
        "get_main_group",
        "get_facet",
        "list_facet_categories",
        "update_kle_data",
    }


async def test_search_tool_matches_the_route(mcp_database, topic_plan_stub, facets_stub, client) -> None:  # type: ignore[no-untyped-def]
    await load_kle(mcp_database, topic_plan_stub, facets_stub)

    tool_hits = await _call("search_kle", {"text": "byggetilladelse", "limit": 5})
    route_hits = (await client.get("/api/v1/search", params={"q": "byggetilladelse", "limit": 5})).json()

    assert [h["number"] for h in tool_hits] == [h["number"] for h in route_hits]


async def test_topic_tool_matches_the_route(mcp_database, topic_plan_stub, facets_stub, client) -> None:  # type: ignore[no-untyped-def]
    await load_kle(mcp_database, topic_plan_stub, facets_stub)

    tool_topic = await _call("get_topic", {"number": "02.02.00"})
    route_topic = (await client.get("/api/v1/topics/02.02.00")).json()

    assert tool_topic == route_topic


async def test_suggest_tool_rejects_cpr_text(mcp_database, topic_plan_stub, facets_stub) -> None:  # type: ignore[no-untyped-def]
    await load_kle(mcp_database, topic_plan_stub, facets_stub)

    with pytest.raises(Exception) as info:
        await _call("suggest_kle", {"text": "Sag vedr. 010170-1234"})

    assert "010170" not in str(info.value)


async def test_suggest_tool_returns_suggestions(mcp_database, topic_plan_stub, facets_stub) -> None:  # type: ignore[no-untyped-def]
    await load_kle(mcp_database, topic_plan_stub, facets_stub)

    result = await _call("suggest_kle", {"text": "Byggetilladelse til carport", "count": 2})

    assert result["source"] in {"llm", "lexical"}
    assert len(result["suggestions"]) <= 2


async def test_update_tool_uses_the_update_service(monkeypatch, mcp_database, topic_plan_stub, facets_stub) -> None:  # type: ignore[no-untyped-def]
    source = StubKleSource(topic_plan_stub, facets_stub, date(2026, 11, 1))
    monkeypatch.setattr(mcp_server, "HttpKleSource", lambda settings: source)

    first = await _call("update_kle_data", {})
    second = await _call("update_kle_data", {})

    assert first == {"loaded": True, "publication_date": "2026-11-01", "reason": "loaded"}
    assert second["loaded"] is False
    assert second["reason"] == "unchanged"


def test_mcp_is_mounted_on_the_app() -> None:
    paths = [getattr(route, "path", "") for route in app.routes]

    assert "/mcp" in paths
