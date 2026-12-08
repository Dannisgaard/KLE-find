"""Shared test fixtures: a separate test database, schema via Alembic and plain XML stubs.

The tests never touch the network or OpenAI. TEST_DATABASE_URL must point to a
separate database (e.g. kle_test). It is set as DATABASE_URL before the app
modules are imported, because app.core.database creates its engine on import.
"""

import os
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import httpx

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
if not TEST_DATABASE_URL:
    raise RuntimeError(
        "TEST_DATABASE_URL is not set. Point it at a separate test database, "
        "e.g. postgresql+asyncpg://kleuser:<password>@db:5432/kle_test"
    )
os.environ["DATABASE_URL"] = TEST_DATABASE_URL

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy import delete  # noqa: E402
from sqlalchemy.ext.asyncio import (  # noqa: E402
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool  # noqa: E402

from app.models import FacetCategory, KleVersion, MainGroup, SearchDocument  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
DATA = Path(__file__).resolve().parent / "data"


@pytest.fixture(scope="session", autouse=True)
def database_schema() -> Iterator[None]:
    """Creates the schema with the real migrations and drops it again after the test run."""
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "alembic"))
    command.upgrade(config, "head")
    yield
    command.downgrade(config, "base")


@pytest.fixture
async def session_factory() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """Its own engine per test, so connections are not tied to another event loop."""
    engine = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool)
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    try:
        yield factory
    finally:
        async with factory() as session:
            async with session.begin():
                await session.execute(delete(SearchDocument))
                await session.execute(delete(KleVersion))
                await session.execute(delete(MainGroup))
                await session.execute(delete(FacetCategory))
        await engine.dispose()


@pytest.fixture
def topic_plan_stub() -> bytes:
    return (DATA / "topic_plan_stub.xml").read_bytes()


@pytest.fixture
def facets_stub() -> bytes:
    return (DATA / "facets_stub.xml").read_bytes()


@pytest.fixture
async def client(session_factory, topic_plan_stub: bytes, facets_stub: bytes) -> AsyncIterator[httpx.AsyncClient]:
    """HTTP client against the real app. The database is the test database, and the LLM is a stub."""
    # Imported here, so the app is created after the test database URL is set.
    from app.core.database import get_session
    from app.main import app
    from app.services.kle_import import load_kle
    from app.services.llm.stub import StubProvider
    from app.services.suggestions import get_llm_provider


    await load_kle(session_factory, topic_plan_stub, facets_stub)

    async def override_session():  # type: ignore[no-untyped-def]
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_llm_provider] = lambda: StubProvider()
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
            yield http
    finally:
        app.dependency_overrides.clear()
