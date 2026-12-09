"""Chat about the suggestions. An agent answers and may call the KLE tools through MCP.

Every piece of user content goes through approve_text() before it reaches the LLM.
That includes the case text, the shown suggestions and the history the browser sends
back. Tool results come from our own MCP tools and are not user input.
"""

import json
import logging
from functools import lru_cache
from typing import Any

from app.core.config import Settings, get_settings
from app.core.exceptions import KleFindError, LlmUnavailableError
from app.schemas.chat import ChatIn, ChatOut, ToolCallOut
from app.services import mcp_client
from app.services.cpr import approve_text
from app.services.llm.base import ChatMessage, ChatProvider, ChatTurn, ToolCall, ToolSpec
from app.services.llm.openai_chat import OpenAiChatProvider

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "Du hjælper sagsbehandlere i en dansk kommune med at finde det rette KLE-nummer. "
    "Du får sagens tekst og de forslag, der allerede er vist. Brugeren kan stille spørgsmål til forslagene, "
    "eller bede dig finde et bedre nummer. Brug værktøjerne til at slå op i KLE, og nævn kun KLE-numre, "
    "som værktøjerne har returneret. Svar kort og på dansk. Hvis et bedre nummer findes, så forklar hvorfor. "
    "Svar aldrig med personoplysninger fra sagen."
)

# Limits what goes back into the context from one tool result.
MAX_TOOL_RESULT_CHARS = 20_000
UNFINISHED_REPLY = "Jeg nåede ikke frem til et endeligt svar. Prøv at stille spørgsmålet mere præcist."


async def answer(body: ChatIn, provider: ChatProvider, settings: Settings) -> ChatOut:
    policy = settings.cpr_policy
    shown = "\n".join(f"- {s.number} {s.title}" for s in body.suggestions) or "(ingen)"
    context = approve_text(
        f"Sagen:\n{body.case_text}\n\nForslag der er vist til brugeren:\n{shown}",
        policy,
    )
    messages: list[ChatMessage] = [
        ChatMessage(role="system", content=approve_text(SYSTEM_PROMPT, policy)),
        ChatMessage(role="user", content=context),
    ]
    for message in body.messages:
        messages.append(
            ChatMessage(role=message.role, content=approve_text(message.content, policy))
        )

    tools = [
        ToolSpec(name=t["name"], description=t["description"], input_schema=t["input_schema"])
        for t in await mcp_client.list_tools()
    ]

    tool_calls_out: list[ToolCallOut] = []
    numbers: list[str] = []
    for _ in range(settings.chat_max_tool_rounds):
        turn = await _ask(provider, messages, tools)
        if not turn.tool_calls:
            return ChatOut(reply=turn.text or "", tool_calls=tool_calls_out, kle_numbers=numbers)
        messages.append(_assistant_message(turn))
        for call in turn.tool_calls:
            ok, result_text, data = await _run_tool(call)
            tool_calls_out.append(ToolCallOut(name=call.name, ok=ok))
            if ok:
                numbers = _merge(numbers, _collect_numbers(data))
            messages.append(ChatMessage(role="tool", content=result_text, tool_call_id=call.id))

    return ChatOut(reply=UNFINISHED_REPLY, tool_calls=tool_calls_out, kle_numbers=numbers)


async def _ask(provider: ChatProvider, messages: list[ChatMessage], tools: list[ToolSpec]) -> ChatTurn:
    """Asks the LLM for the next step. A failure is reported as 'unavailable', not as a server error."""
    try:
        return await provider.complete(messages, tools)
    except Exception as exc:
        # Only the exception type is logged. The messages and the answer are never logged.
        logger.warning("Chat LLM call failed (%s)", type(exc).__name__)
        raise LlmUnavailableError() from exc


def _assistant_message(turn: ChatTurn) -> ChatMessage:
    return ChatMessage(role="assistant", content=turn.text or "", tool_calls=tuple(turn.tool_calls))


async def _run_tool(call: ToolCall) -> tuple[bool, str, Any]:
    """Runs one tool. A failure goes back to the LLM as text, so it can try something else."""
    try:
        data = await mcp_client.call_tool(call.name, call.arguments)
    except KleFindError as exc:
        return False, f"Fejl: {exc}", None
    text = json.dumps(data, ensure_ascii=False, default=str)
    return True, text[:MAX_TOOL_RESULT_CHARS], data


def _collect_numbers(data: Any) -> list[str]:
    """The KLE numbers that a tool result is about: its own number, its suggestions, or its list items.

    Parent and child numbers inside the result are left out, so a topic does not also show its group.
    """
    if isinstance(data, list):
        return [item["number"] for item in data if isinstance(item, dict) and isinstance(item.get("number"), str)]
    if not isinstance(data, dict):
        return []
    found: list[str] = []
    if isinstance(data.get("number"), str):
        found.append(data["number"])
    suggestions = data.get("suggestions")
    if isinstance(suggestions, list):
        found.extend(_collect_numbers(suggestions))
    return found


def _merge(existing: list[str], new: list[str]) -> list[str]:
    merged = list(existing)
    for number in new:
        if number not in merged:
            merged.append(number)
    return merged


@lru_cache
def _openai_chat_provider() -> OpenAiChatProvider:
    settings = get_settings()
    return OpenAiChatProvider(
        api_key=settings.openai_api_key or "",
        model=settings.openai_model,
        base_url=settings.openai_base_url,
        timeout_seconds=settings.openai_timeout_seconds,
    )


def get_chat_provider() -> ChatProvider | None:
    """Dependency for the route. Returns None when the LLM is off or has no key."""
    settings = get_settings()
    if not settings.llm_enabled or not settings.openai_api_key:
        return None
    return _openai_chat_provider()


def require_chat_provider(provider: ChatProvider | None) -> ChatProvider:
    if provider is None:
        raise LlmUnavailableError()
    return provider
