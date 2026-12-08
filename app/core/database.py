"""Async engine, sessionfabrik og FastAPI-dependency."""

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import hent_settings


class Base(DeclarativeBase):
    """Fælles baseklasse for alle SQLAlchemy-modeller."""


_settings = hent_settings()

engine: AsyncEngine = create_async_engine(
    _settings.database_url,
    echo=_settings.database_echo,
    pool_pre_ping=True,
)

SessionFabrik: async_sessionmaker[AsyncSession] = async_sessionmaker(
    engine,
    expire_on_commit=False,
    autoflush=False,
)


async def hent_session() -> AsyncIterator[AsyncSession]:
    """FastAPI-dependency der giver en session pr. forespørgsel."""
    async with SessionFabrik() as session:
        yield session
