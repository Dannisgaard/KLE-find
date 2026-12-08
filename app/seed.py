"""Loads KLE data on startup if no completed load exists.

Run with: python -m app.seed
The API container runs this after the migrations. A failure is logged and does
not stop the API from starting.
"""

import asyncio
import sys

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.models import KleVersion
from app.services.kle_import import fetch_kle_xml, load_kle


async def seed() -> bool:
    """Returns True if data was loaded, False if it was already present."""
    settings = get_settings()
    engine = create_async_engine(settings.database_url)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with session_factory() as session:
            completed = await session.scalar(
                select(KleVersion.id).where(KleVersion.status == "completed").limit(1)
            )
        if completed is not None:
            print("KLE: data already present, skipping load", flush=True)
            return False

        topic_plan_xml, facets_xml = await fetch_kle_xml(settings)
        version_id = await load_kle(session_factory, topic_plan_xml, facets_xml)
        print(f"KLE: loaded version {version_id}", flush=True)
        return True
    finally:
        await engine.dispose()


if __name__ == "__main__":
    try:
        asyncio.run(seed())
    except Exception as exc:
        # Only the type is printed. The XML and the database contents are never logged.
        print(f"KLE: seed failed ({type(exc).__name__}: {exc})", file=sys.stderr, flush=True)
        sys.exit(1)
