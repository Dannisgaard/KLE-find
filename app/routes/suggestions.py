"""Suggestion endpoints. The routes are thin and call the services."""

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import get_session
from app.schemas.suggestions import DocumentSuggestionsOut, SuggestionIn, SuggestionsOut
from app.services import document as document_service
from app.services import suggestions as suggestions_service
from app.services.llm.base import LlmProvider

router = APIRouter(prefix="/api/v1", tags=["suggestions"])


@router.post("/suggestions/text", response_model=SuggestionsOut)
async def suggest_from_text(
    body: SuggestionIn,
    session: Annotated[AsyncSession, Depends(get_session)],
    provider: Annotated[LlmProvider | None, Depends(suggestions_service.get_llm_provider)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SuggestionsOut:
    return await suggestions_service.suggest(session, provider, body.text, body.count, settings)


@router.post("/suggestions/document", response_model=DocumentSuggestionsOut)
async def suggest_from_document(
    file: Annotated[UploadFile, File()],
    session: Annotated[AsyncSession, Depends(get_session)],
    provider: Annotated[LlmProvider | None, Depends(suggestions_service.get_llm_provider)],
    settings: Annotated[Settings, Depends(get_settings)],
    count: Annotated[int, Form(ge=1, le=25)] = 5,
) -> DocumentSuggestionsOut:
    # Read one byte more than the limit, so an oversized file is detected without loading it all.
    data = await file.read(settings.max_filesize_bytes + 1)
    document_service.check_size(data, settings)
    text = document_service.extract_text(file.filename or "", data)
    result = await suggestions_service.suggest(session, provider, text, count, settings)
    # The approved text goes back to the browser, so the chat can show the document's content.
    return DocumentSuggestionsOut(
        **result.model_dump(),
        case_text=suggestions_service.approved_case_text(text, settings),
    )
