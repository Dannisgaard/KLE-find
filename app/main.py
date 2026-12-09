"""FastAPI application for KLE-Find. Serves the REST API and the MCP server at /mcp."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.database import engine
from app.core.exceptions import KleFindError
from app.mcp_server import mcp
from app.routes import admin, chat, kle, llm_log, search, suggestions, tools

mcp_app = mcp.http_app(path="/")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Starts the MCP session manager and closes the database connections on shutdown."""
    async with mcp_app.router.lifespan_context(app):
        yield
    await engine.dispose()


app = FastAPI(
    title="KLE-Find",
    description=(
        "Finds the correct KLE numbers from text or an uploaded document. "
        "Exposed as both a REST API and an MCP server."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(kle.router)
app.include_router(search.router)
app.include_router(suggestions.router)
app.include_router(admin.router)
app.include_router(tools.router)
app.include_router(chat.router)
app.include_router(llm_log.router)
app.mount("/mcp", mcp_app)


@app.exception_handler(KleFindError)
async def handle_domain_error(request: Request, exc: KleFindError) -> JSONResponse:
    """Translates domain errors into one consistent JSON error response."""
    content: dict[str, object] = {"code": exc.code, "message": str(exc)}

    # CPR findings are reported with a count and positions, never with the numbers themselves.
    finding_count = getattr(exc, "finding_count", None)
    if finding_count is not None:
        content["finding_count"] = finding_count
        content["positions"] = getattr(exc, "positions", [])

    return JSONResponse(status_code=exc.status_code, content=content)


@app.exception_handler(Exception)
async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    """Last resort. The client gets one JSON shape and no internal details. The traceback is in the log."""
    return JSONResponse(
        status_code=500,
        content={"code": "internal_error", "message": "Der opstod en fejl på serveren. Prøv igen."},
    )


@app.get("/health", tags=["operations"])
async def health() -> dict[str, str]:
    """Simple liveness check."""
    return {"status": "ok"}


@app.get("/", tags=["operations"])
async def root() -> dict[str, str]:
    settings = get_settings()
    return {
        "name": "KLE-Find",
        "version": "0.1.0",
        "model": settings.openai_model,
        "documentation": "/docs",
    }
