"""KLE update: version check, force, the admin endpoints and the running guard. Uses a stub source."""

from datetime import UTC, date, datetime

import httpx
import pytest
from sqlalchemy import func, select

from app.core.database import get_session
from app.core.exceptions import LoadInProgressError
from app.main import app
from app.models import KleVersion, Topic
from app.routes.admin import get_kle_source, get_session_factory
from app.services import kle_update
from app.services.kle_import import load_kle
from app.services.kle_update import update_kle


class StubKleSource:
    """Replaces the network. Counts how often the full data is fetched."""

    def __init__(self, topic_plan: bytes, facets: bytes, publication_date: date | None) -> None:
        self._topic_plan = topic_plan
        self._facets = facets
        self._publication_date = publication_date
        self.fetch_count = 0

    async def read_publication_date(self) -> date | None:
        return self._publication_date

    async def fetch(self) -> tuple[bytes, bytes]:
        self.fetch_count += 1
        return self._topic_plan, self._facets


async def test_first_update_loads_and_second_is_skipped(session_factory, topic_plan_stub, facets_stub) -> None:
    source = StubKleSource(topic_plan_stub, facets_stub, date(2026, 11, 1))

    first = await update_kle(session_factory, source, force=False)
    second = await update_kle(session_factory, source, force=False)

    assert first.loaded is True
    assert second.loaded is False
    assert second.reason == "unchanged"
    assert source.fetch_count == 1


async def test_force_loads_even_when_unchanged(session_factory, topic_plan_stub, facets_stub) -> None:
    source = StubKleSource(topic_plan_stub, facets_stub, date(2026, 11, 1))
    await update_kle(session_factory, source, force=False)

    forced = await update_kle(session_factory, source, force=True)

    assert forced.loaded is True
    assert source.fetch_count == 2


async def test_unknown_source_date_always_loads(session_factory, topic_plan_stub, facets_stub) -> None:
    source = StubKleSource(topic_plan_stub, facets_stub, None)

    await update_kle(session_factory, source, force=False)
    await update_kle(session_factory, source, force=False)

    assert source.fetch_count == 2


async def test_new_edition_is_loaded(session_factory, topic_plan_stub, facets_stub) -> None:
    await update_kle(session_factory, StubKleSource(topic_plan_stub, facets_stub, date(2026, 11, 1)), force=False)

    newer = await update_kle(
        session_factory, StubKleSource(topic_plan_stub, facets_stub, date(2026, 12, 1)), force=False
    )

    assert newer.loaded is True


@pytest.fixture
async def admin_client(session_factory, topic_plan_stub: bytes, facets_stub: bytes):  # type: ignore[no-untyped-def]
    source = StubKleSource(topic_plan_stub, facets_stub, date(2026, 11, 1))

    async def override_session():  # type: ignore[no-untyped-def]
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_session_factory] = lambda: session_factory
    app.dependency_overrides[get_kle_source] = lambda: source
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
            yield http, source
    finally:
        app.dependency_overrides.clear()


async def test_admin_update_returns_202_and_loads_in_background(admin_client, session_factory) -> None:  # type: ignore[no-untyped-def]
    client, source = admin_client

    response = await client.post("/api/v1/admin/update-kle")

    assert response.status_code == 202
    assert source.fetch_count == 1
    async with session_factory() as session:
        assert await session.scalar(select(func.count()).select_from(Topic)) == 2


async def test_admin_status_shows_latest_version(admin_client) -> None:  # type: ignore[no-untyped-def]
    client, _ = admin_client
    await client.post("/api/v1/admin/update-kle")

    response = await client.get("/api/v1/admin/status")

    body = response.json()
    assert body["running"] is False
    assert body["latest_version"]["status"] == "completed"
    assert body["latest_version"]["topic_count"] == 2


async def test_admin_update_is_rejected_while_running(admin_client, session_factory) -> None:  # type: ignore[no-untyped-def]
    client, _ = admin_client
    async with session_factory() as session:
        async with session.begin():
            session.add(KleVersion(status="running", started_at=datetime.now(UTC)))

    response = await client.post("/api/v1/admin/update-kle")

    assert response.status_code == 409
    assert response.json()["code"] == "load_in_progress"


async def test_update_while_running_raises(session_factory, topic_plan_stub, facets_stub) -> None:  # type: ignore[no-untyped-def]
    async with session_factory() as session:
        async with session.begin():
            session.add(KleVersion(status="running", started_at=datetime.now(UTC)))

    assert await kle_update.is_running(session_factory)
    with pytest.raises(LoadInProgressError):
        await load_kle(session_factory, topic_plan_stub, facets_stub)
