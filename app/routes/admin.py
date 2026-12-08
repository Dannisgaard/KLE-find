"""Admin endpoints for loading KLE data. The routes are thin and call the update service."""

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import session_factory
from app.core.exceptions import LoadInProgressError
from app.schemas.admin import UpdateStartedOut, UpdateStatusOut, VersionOut
from app.services import kle_update
from app.services.kle_update import HttpKleSource, KleSource

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    return session_factory


def get_kle_source(settings: Annotated[Settings, Depends(get_settings)]) -> KleSource:
    return HttpKleSource(settings)


SessionFactoryDep = Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)]
KleSourceDep = Annotated[KleSource, Depends(get_kle_source)]


@router.post(
    "/update-kle",
    response_model=UpdateStartedOut,
    status_code=status.HTTP_202_ACCEPTED,
)
async def start_kle_update(
    background_tasks: BackgroundTasks,
    factory: SessionFactoryDep,
    source: KleSourceDep,
    force: Annotated[bool, Query()] = False,
) -> UpdateStartedOut:
    if await kle_update.is_running(factory):
        raise LoadInProgressError("En KLE-indlæsning kører allerede")
    background_tasks.add_task(kle_update.run_update_in_background, factory, source, force)
    return UpdateStartedOut(status="started")


@router.get("/status", response_model=UpdateStatusOut)
async def kle_status(factory: SessionFactoryDep) -> UpdateStatusOut:
    latest = await kle_update.latest_version(factory)
    return UpdateStatusOut(
        running=await kle_update.is_running(factory),
        latest_version=VersionOut.model_validate(latest, from_attributes=True) if latest else None,
    )
