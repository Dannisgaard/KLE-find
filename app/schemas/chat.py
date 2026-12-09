"""Pydantic schemas for the chat endpoint."""

from typing import Literal

from pydantic import BaseModel, Field, model_validator

MAX_MESSAGES = 30
MAX_MESSAGE_LENGTH = 5_000
MAX_CASE_TEXT_LENGTH = 200_000


class SuggestionRef(BaseModel):
    """A suggestion the user has already been shown. It is context for the chat, not a lookup."""

    number: str = Field(min_length=1, max_length=20)
    title: str = Field(max_length=500)


class ChatMessageIn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=MAX_MESSAGE_LENGTH)


class ChatIn(BaseModel):
    case_text: str = Field(min_length=1, max_length=MAX_CASE_TEXT_LENGTH)
    suggestions: list[SuggestionRef] = Field(default_factory=list, max_length=25)
    messages: list[ChatMessageIn] = Field(min_length=1, max_length=MAX_MESSAGES)

    @model_validator(mode="after")
    def last_message_is_from_the_user(self) -> "ChatIn":
        if self.messages[-1].role != "user":
            raise ValueError("Den sidste besked skal være fra brugeren")
        return self


class ToolCallOut(BaseModel):
    """The tool name and whether it worked. Arguments are not returned: they may contain case text."""

    name: str
    ok: bool


class ChatOut(BaseModel):
    reply: str
    tool_calls: list[ToolCallOut]
    # KLE numbers that the tools returned during this answer, in order. The UI shows them as chips.
    kle_numbers: list[str]
