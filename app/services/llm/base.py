"""LLM provider protocol and the ApprovedText type.

ApprovedText is the only text type an LLM provider accepts. It can be created
only by cpr.approve_text(), which runs the CPR check. Without the key below, the
constructor raises TypeError. This makes it impossible to send unchecked text to
a provider, whether the call comes from a route, an MCP tool or future code.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal, Protocol

# Private key. Only app.services.cpr imports it. Do not import it anywhere else.
_APPROVAL_KEY = object()


class ApprovedText:
    """Text that has passed the CPR check."""

    __slots__ = ("_text",)

    def __init__(self, text: str, *, key: object) -> None:
        if key is not _APPROVAL_KEY:
            raise TypeError("ApprovedText can only be created by cpr.approve_text()")
        self._text = text

    @property
    def text(self) -> str:
        return self._text

    def __repr__(self) -> str:
        # Never show the content, only its size.
        return f"ApprovedText(length={len(self._text)})"


@dataclass(frozen=True)
class Candidate:
    """A KLE element that the lexical search has selected as a possible match."""

    level: str
    number: str
    title: str
    excerpt: str


@dataclass(frozen=True)
class RankedSuggestion:
    """A candidate picked by the LLM, with the reason it was picked."""

    number: str
    reasoning: str


class LlmProvider(Protocol):
    async def rerank(
        self,
        text: ApprovedText,
        candidates: list[Candidate],
    ) -> list[RankedSuggestion]:
        """Picks the best candidates. May only return numbers from the candidate list."""
        ...


# ---- Chat ----
#
# Chat content follows the same rule as ApprovedText. User and system content must be
# ApprovedText. Assistant and tool messages are plain str: they are our own output.
# The chat service approves the history the browser sends back, so it cannot skip the check.


@dataclass(frozen=True)
class ToolCall:
    """A tool the LLM asks to call. The arguments are a dict; the id links the result back."""

    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class ToolSpec:
    """A tool the LLM may call, taken from the MCP server."""

    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass(frozen=True)
class ChatMessage:
    role: Literal["system", "user", "assistant", "tool"]
    content: ApprovedText | str
    tool_call_id: str | None = None
    tool_calls: tuple[ToolCall, ...] = ()


@dataclass(frozen=True)
class ChatTurn:
    """One answer from the LLM: either text, or tool calls that must be run first."""

    text: str | None
    tool_calls: list[ToolCall]


class ChatProvider(Protocol):
    async def complete(self, messages: Sequence[ChatMessage], tools: Sequence[ToolSpec]) -> ChatTurn:
        """Returns the next step of the conversation."""
        ...
