"""MCP client for the back-end. It calls the KLE-Find MCP server over HTTP.

Only the tools in ALLOWED_TOOLS can be called through this client. update_kle_data
is left out on purpose: it has no login, so neither the browser nor the LLM may
start a KLE load through MCP. The admin REST route handles that instead.
"""

import re
from typing import Any

from fastmcp import Client
from fastmcp.exceptions import ToolError

from app.core.config import get_settings
from app.core.exceptions import KleFindError

ALLOWED_TOOLS: frozenset[str] = frozenset(
    {
        "search_kle",
        "suggest_kle",
        "get_topic",
        "list_main_groups",
        "get_group",
        "get_main_group",
        "get_facet",
        "list_facet_categories",
    }
)


class ToolNotAllowedError(KleFindError):
    status_code = 403
    code = "tool_not_allowed"


# FastMCP puts "Error calling tool 'name': " in front of the message. The caseworker only needs the message.
_TOOL_ERROR_PREFIX = re.compile(r"^Error calling tool '[^']*': ")


class ToolFailedError(KleFindError):
    """The MCP tool itself reported an error, e.g. a CPR finding or an unknown number.

    The message is the server's own Danish message. It never contains the CPR numbers.
    """

    status_code = 422
    code = "tool_error"


class ToolCallError(KleFindError):
    """The MCP server could not be reached or answered badly."""

    status_code = 502
    code = "tool_call_failed"


def _client() -> Client:
    return Client(get_settings().mcp_server_url)


async def list_tools() -> list[dict[str, Any]]:
    """Lists the tools that this client may call, with their input schemas."""
    async with _client() as client:
        tools = await client.list_tools()
    return [
        {
            "name": tool.name,
            "description": tool.description or "",
            "input_schema": tool.input_schema,
        }
        for tool in tools
        if tool.name in ALLOWED_TOOLS
    ]


async def call_tool(name: str, arguments: dict[str, Any]) -> Any:
    """Calls one allowed MCP tool and returns its result as plain data."""
    if name not in ALLOWED_TOOLS:
        raise ToolNotAllowedError(f"Værktøjet '{name}' kan ikke kaldes")
    try:
        async with _client() as client:
            result = await client.call_tool(name, arguments)
    except ToolError as exc:
        raise ToolFailedError(_TOOL_ERROR_PREFIX.sub("", str(exc), count=1)) from exc
    except Exception as exc:  # noqa: BLE001 - transport failures become one domain error
        raise ToolCallError("Kaldet til KLE-serveren fejlede") from exc
    content = result.structured_content or {}
    # FastMCP wraps non-object results (lists) in {"result": ...}, as in test_mcp.py.
    return content["result"] if set(content) == {"result"} else content
