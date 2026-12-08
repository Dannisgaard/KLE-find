"""Lexical search endpoint. The route is thin and calls the search service."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.schemas.search import SearchHitOut
from app.services import search as search_service

router = APIRouter(prefix="/api/v1", tags=["search"])


@router.get("/search", response_model=list[SearchHitOut])
async def search(
    session: Annotated[AsyncSession, Depends(get_session)],
    q: Annotated[str, Query(min_length=1, max_length=2000)],
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
) -> list[SearchHitOut]:
    hits = await search_service.search(session, q, limit)
    return [SearchHitOut(**hit.__dict__) for hit in hits]
