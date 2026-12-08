"""FastAPI-applikationen for KLE-Find."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.core.config import hent_settings
from app.core.database import engine
from app.core.exceptions import KleFindFejl


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Lukker databaseforbindelser pænt ned ved nedlukning."""
    yield
    await engine.dispose()


app = FastAPI(
    title="KLE-Find",
    description=(
        "Finder korrekte KLE-numre ud fra tekst eller et uploadet dokument. "
        "Eksponeres både som REST-API og som MCP-server."
    ),
    version="0.1.0",
    lifespan=lifespan,
)


@app.exception_handler(KleFindFejl)
async def haandter_domaenefejl(request: Request, exc: KleFindFejl) -> JSONResponse:
    """Oversætter domænefejl til et ensartet JSON-fejlsvar."""
    indhold: dict[str, object] = {"kode": exc.kode, "besked": str(exc)}

    # CPR-fund rapporteres med antal og positioner, aldrig med numrene selv.
    antal_fund = getattr(exc, "antal_fund", None)
    if antal_fund is not None:
        indhold["antal_fund"] = antal_fund
        indhold["positioner"] = getattr(exc, "positioner", [])

    return JSONResponse(status_code=exc.status_kode, content=indhold)


@app.get("/health", tags=["drift"])
async def health() -> dict[str, str]:
    """Simpelt liveness-tjek."""
    return {"status": "ok"}


@app.get("/", tags=["drift"])
async def rod() -> dict[str, str]:
    indstillinger = hent_settings()
    return {
        "navn": "KLE-Find",
        "version": "0.1.0",
        "model": indstillinger.openai_model,
        "dokumentation": "/docs",
    }
