"""Tool endpoints: the MCP client must call the same tools as the MCP server, and must block update_kle_data.

The client is pointed at the in-process MCP server, so the tests need no running HTTP server.
"""

import pytest
from fastmcp import Client

from app import mcp_server
from app.services import mcp_client
from app.services.kle_import import load_kle
from app.tests.test_mcp import mcp_database  # noqa: F401 - fixture reused


@pytest.fixture(autouse=True)
def in_process_mcp(monkeypatch):  # type: ignore[no-untyped-def]
    monkeypatch.setattr(mcp_client, "_client", lambda: Client(mcp_server.mcp))


async def test_list_tools_hides_update_kle_data(client) -> None:  # type: ignore[no-untyped-def]
    names = {tool["name"] for tool in (await client.get("/api/v1/tools")).json()}

    assert "update_kle_data" not in names
    assert "get_topic" in names


async def test_update_kle_data_is_refused(client) -> None:  # type: ignore[no-untyped-def]
    response = await client.post("/api/v1/tools/update_kle_data", json={"arguments": {}})

    assert response.status_code == 403
    assert response.json()["code"] == "tool_not_allowed"


async def test_topic_tool_matches_the_route(mcp_database, topic_plan_stub, facets_stub, client) -> None:  # type: ignore[no-untyped-def]
    await load_kle(mcp_database, topic_plan_stub, facets_stub)

    via_tool = await client.post("/api/v1/tools/get_topic", json={"arguments": {"number": "02.02.00"}})
    via_route = await client.get("/api/v1/topics/02.02.00")

    assert via_tool.status_code == 200
    assert via_tool.json() == via_route.json()


async def test_main_group_list_matches_the_route(mcp_database, topic_plan_stub, facets_stub, client) -> None:  # type: ignore[no-untyped-def]
    await load_kle(mcp_database, topic_plan_stub, facets_stub)

    via_tool = await client.post("/api/v1/tools/list_main_groups", json={"arguments": {}})
    via_route = await client.get("/api/v1/main-groups")

    assert via_tool.json() == via_route.json()
    assert via_route.json()


async def test_tool_error_keeps_the_message_without_the_fastmcp_prefix(mcp_database, topic_plan_stub, facets_stub, client) -> None:  # type: ignore[no-untyped-def]
    await load_kle(mcp_database, topic_plan_stub, facets_stub)

    response = await client.post("/api/v1/tools/get_topic", json={"arguments": {"number": "99.99.99"}})

    assert response.status_code == 422
    assert response.json() == {"code": "tool_error", "message": "Emnet 99.99.99 findes ikke"}
