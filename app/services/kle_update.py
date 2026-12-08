"""Updating KLE data: version check, load and status.

An update checks UdgivelsesDato in the source first. If it matches the latest
completed load, the load is skipped. ?force=true skips the check.
The source is a protocol, so tests can replace the network with a stub.
"""

import logging
import re
from dataclasses import dataclass
from datetime import date
from typing import Protocol

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.models import KleVersion
from app.services.kle_import import KLE_PATH_TOPIC_PLAN, fetch_kle_xml, load_kle

logger = logging.getLogger(__name__)

_PUBLICATION_DATE = re.compile(rb"<UdgivelsesDato>\s*(\d{4}-\d{2}-\d{2})\s*</UdgivelsesDato>")
_HEADER_LIMIT_BYTES = 64 * 1024


class KleSource(Protocol):
    async def read_publication_date(self) -> date | None:
        """UdgivelsesDato from the source, or None if it cannot be read."""
        ...

    async def fetch(self) -> tuple[bytes, bytes]:
        """The topic plan and the facets as raw XML bytes."""
        ...


class HttpKleSource:
    """The real source: kle-online's open REST API."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def read_publication_date(self) -> date | None:
        # UdgivelsesDato is the first element in the topic plan. Stream only the start of the file.
        async with httpx.AsyncClient(
            base_url=self._settings.kle_base_url,
            timeout=self._settings.kle_fetch_timeout_seconds,
            headers={"Accept": "*/*"},
        ) as client:
            async with client.stream("GET", KLE_PATH_TOPIC_PLAN) as response:
                response.raise_for_status()
                buffer = b""
                async for chunk in response.aiter_bytes(4096):
                    buffer += chunk
                    match = _PUBLICATION_DATE.search(buffer)
                    if match:
                        return date.fromisoformat(match.group(1).decode("ascii"))
                    if len(buffer) > _HEADER_LIMIT_BYTES:
                        break
        return None

    async def fetch(self) -> tuple[bytes, bytes]:
        return await fetch_kle_xml(self._settings)


@dataclass(frozen=True)
class UpdateResult:
    loaded: bool
    publication_date: date | None
    reason: str  # 'loaded' | 'unchanged'


async def update_kle(
    session_factory: async_sessionmaker[AsyncSession],
    source: KleSource,
    force: bool,
) -> UpdateResult:
    remote_date = await source.read_publication_date()
    if not force and remote_date is not None:
        local_date = await latest_publication_date(session_factory)
        if local_date == remote_date:
            return UpdateResult(loaded=False, publication_date=remote_date, reason="unchanged")

    topic_plan_xml, facets_xml = await source.fetch()
    await load_kle(session_factory, topic_plan_xml, facets_xml)
    return UpdateResult(loaded=True, publication_date=remote_date, reason="loaded")


async def run_update_in_background(
    session_factory: async_sessionmaker[AsyncSession],
    source: KleSource,
    force: bool,
) -> None:
    """For BackgroundTasks. Errors are logged by type only, never with content."""
    try:
        result = await update_kle(session_factory, source, force)
        logger.info("KLE update finished: %s", result.reason)
    except Exception as exc:
        logger.error("KLE update failed (%s)", type(exc).__name__)


async def latest_version(session_factory: async_sessionmaker[AsyncSession]) -> KleVersion | None:
    async with session_factory() as session:
        return await session.scalar(select(KleVersion).order_by(KleVersion.id.desc()).limit(1))


async def is_running(session_factory: async_sessionmaker[AsyncSession]) -> bool:
    async with session_factory() as session:
        running = await session.scalar(
            select(KleVersion.id).where(KleVersion.status == "running").limit(1)
        )
    return running is not None


async def latest_publication_date(session_factory: async_sessionmaker[AsyncSession]) -> date | None:
    """The publication date of the latest completed load."""
    async with session_factory() as session:
        return await session.scalar(
            select(KleVersion.publication_date)
            .where(KleVersion.status == "completed")
            .order_by(KleVersion.id.desc())
            .limit(1)
        )
