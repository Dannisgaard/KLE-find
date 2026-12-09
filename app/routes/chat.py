"""Chat endpoint. The route is thin and calls the chat service."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.schemas.chat import ChatIn, ChatOut
from app.services import chat as chat_service
from app.services.llm.base import ChatProvider

router = APIRouter(prefix="/api/v1", tags=["chat"])


@router.post("/chat", response_model=ChatOut)
async def chat(
    body: ChatIn,
    provider: Annotated[ChatProvider | None, Depends(chat_service.get_chat_provider)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ChatOut:
    return await chat_service.answer(body, chat_service.require_chat_provider(provider), settings)
