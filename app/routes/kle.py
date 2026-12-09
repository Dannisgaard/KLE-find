"""Read endpoints for KLE elements. The routes are thin and call the lookup service."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.schemas.kle import (
    FacetCategoryOut,
    FacetOut,
    GroupOut,
    MainGroupOut,
    MainGroupSummary,
    TopicOut,
)
from app.services import kle_lookup

router = APIRouter(prefix="/api/v1", tags=["kle"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]


@router.get("/topics/{number}", response_model=TopicOut)
async def read_topic(number: str, session: SessionDep) -> TopicOut:
    return await kle_lookup.get_topic(session, number)


@router.get("/groups/{number}", response_model=GroupOut)
async def read_group(number: str, session: SessionDep) -> GroupOut:
    return await kle_lookup.get_group(session, number)


@router.get("/main-groups", response_model=list[MainGroupSummary])
async def list_main_groups(session: SessionDep) -> list[MainGroupSummary]:
    return await kle_lookup.list_main_groups(session)


@router.get("/main-groups/{number}", response_model=MainGroupOut)
async def read_main_group(number: str, session: SessionDep) -> MainGroupOut:
    return await kle_lookup.get_main_group(session, number)


@router.get("/facets/{number}", response_model=FacetOut)
async def read_facet(number: str, session: SessionDep) -> FacetOut:
    return await kle_lookup.get_facet(session, number)


@router.get("/facet-categories", response_model=list[FacetCategoryOut])
async def list_facet_categories(session: SessionDep) -> list[FacetCategoryOut]:
    return await kle_lookup.list_facet_categories(session)
