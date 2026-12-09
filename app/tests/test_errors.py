"""Unexpected errors return the same JSON shape as domain errors, and no internal details."""

import httpx

from app.main import app
from app.services import kle_lookup


async def test_unexpected_error_is_json_without_details(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    async def broken(*args, **kwargs):  # type: ignore[no-untyped-def]
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr(kle_lookup, "get_topic", broken)
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/topics/02.02.00")

    assert response.status_code == 500
    assert response.json() == {"code": "internal_error", "message": "Der opstod en fejl på serveren. Prøv igen."}
    assert "secret" not in response.text
