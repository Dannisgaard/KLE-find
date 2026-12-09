"""OpenAI provider for the chat. It uses function calling with the MCP tools.

Messages are converted to the OpenAI format here. Only ApprovedText is read as
user or system content, so the CPR check has run before any content reaches this file.
"""

import json
from collections.abc import Sequence
from typing import Any

from openai import NOT_GIVEN, AsyncOpenAI

from app.services.llm.base import ApprovedText, ChatMessage, ChatTurn, ToolCall, ToolSpec
from app.services.llm_log import track


def _content_text(content: ApprovedText | str) -> str:
    return content.text if isinstance(content, ApprovedText) else content


def _to_openai(message: ChatMessage) -> dict[str, Any]:
    if message.role == "tool":
        return {"role": "tool", "tool_call_id": message.tool_call_id, "content": _content_text(message.content)}
    if message.role == "assistant" and message.tool_calls:
        return {
            "role": "assistant",
            "content": _content_text(message.content) or None,
            "tool_calls": [
                {
                    "id": call.id,
                    "type": "function",
                    "function": {"name": call.name, "arguments": json.dumps(call.arguments, ensure_ascii=False)},
                }
                for call in message.tool_calls
            ],
        }
    return {"role": message.role, "content": _content_text(message.content)}


def _parse_arguments(raw: str | None) -> dict[str, Any]:
    try:
        value = json.loads(raw or "{}")
    except json.JSONDecodeError:
        return {}
    return value if isinstance(value, dict) else {}


class OpenAiChatProvider:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str | None,
        timeout_seconds: float,
    ) -> None:
        self._model = model
        self._client = AsyncOpenAI(
            api_key=api_key,
            base_url=base_url or None,
            timeout=timeout_seconds,
            max_retries=0,
        )

    async def complete(self, messages: Sequence[ChatMessage], tools: Sequence[ToolSpec]) -> ChatTurn:
        tool_defs = [
            {
                "type": "function",
                "function": {"name": tool.name, "description": tool.description, "parameters": tool.input_schema},
            }
            for tool in tools
        ]
        async with track("chat", self._model) as record:
            response = await self._client.chat.completions.create(
                model=self._model,
                messages=[_to_openai(m) for m in messages],
                tools=tool_defs or NOT_GIVEN,
                # gpt-6-luna refuses function tools on chat/completions unless reasoning is off.
                reasoning_effort="none",
            )
            record.set_usage(response.usage)
            message = response.choices[0].message
            calls = [
                ToolCall(id=call.id, name=call.function.name, arguments=_parse_arguments(call.function.arguments))
                for call in (message.tool_calls or [])
            ]
            # Tool names are shown only when they are our own tools. The model may invent a name.
            known = {tool.name for tool in tools}
            names = [c.name if c.name in known else "ukendt værktøj" for c in calls]
            record.detail = f"{len(messages)} beskeder" + (f", bad om: {', '.join(names)}" if names else ", svar uden værktøj")
            return ChatTurn(text=message.content, tool_calls=calls)
