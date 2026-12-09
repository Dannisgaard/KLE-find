"""Pydantic schemas for the generic MCP tool endpoints."""

from typing import Any

from pydantic import BaseModel, Field


class ToolCallIn(BaseModel):
    arguments: dict[str, Any] = Field(default_factory=dict)


class ToolOut(BaseModel):
    name: str
    description: str
    input_schema: dict[str, Any]
