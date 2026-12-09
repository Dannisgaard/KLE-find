"""Tool endpoints: list the MCP tools and call one. The route is thin and calls the MCP client."""

from typing import Any

from fastapi import APIRouter

from app.schemas.tools import ToolCallIn, ToolOut
from app.services import mcp_client

router = APIRouter(prefix="/api/v1/tools", tags=["tools"])


@router.get("", response_model=list[ToolOut])
async def list_tools() -> list[ToolOut]:
    return [ToolOut(**tool) for tool in await mcp_client.list_tools()]


@router.post("/{name}")
async def call_tool(name: str, body: ToolCallIn) -> Any:
    return await mcp_client.call_tool(name, body.arguments)
