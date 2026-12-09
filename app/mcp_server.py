"""MCP server for KLE-Find, mounted on the FastAPI app at /mcp.

Each tool is a few lines that call the same service as the matching route.
The database session factory is read through the module at call time, so tests
can replace it.
"""

from typing import Any

from fastmcp import FastMCP

from app.core import database
from app.core.config import get_settings
from app.core.exceptions import LoadInProgressError
from app.schemas.search import SearchHitOut
from app.services import kle_lookup, kle_update
from app.services import search as search_service
from app.services import suggestions as suggestions_service
from app.services.kle_update import HttpKleSource

mcp = FastMCP(
    name="KLE-Find",
    instructions=(
        "Find the correct KLE numbers (Kommunernes Landsforenings emneplan) for a case. "
        "Use suggest_kle with the case text, and the lookup tools to read the details of a number."
    ),
)


@mcp.tool
async def search_kle(text: str, limit: int = 10) -> list[dict[str, Any]]:
    """Searches KLE elements lexically. Returns the best matches, most relevant first."""
    async with database.session_factory() as session:
        hits = await search_service.search(session, text, limit)
    return [SearchHitOut(**hit.__dict__).model_dump(mode="json") for hit in hits]


@mcp.tool
async def suggest_kle(text: str, count: int = 5) -> dict[str, Any]:
    """Suggests KLE numbers for a case text. Gives retention and sources for topics.

    Text with CPR numbers is rejected. The numbers are never sent on.
    """
    settings = get_settings()
    provider = suggestions_service.get_llm_provider()
    async with database.session_factory() as session:
        result = await suggestions_service.suggest(session, provider, text, count, settings)
    return result.model_dump(mode="json")


@mcp.tool
async def get_topic(number: str) -> dict[str, Any]:
    """Details for one topic, e.g. '02.02.00': title, retention, deletion rule, keywords, sources."""
    async with database.session_factory() as session:
        return (await kle_lookup.get_topic(session, number)).model_dump(mode="json")


@mcp.tool
async def list_main_groups() -> list[dict[str, Any]]:
    """All main groups with their numbers and titles, e.g. '02' Byggeri."""
    async with database.session_factory() as session:
        groups = await kle_lookup.list_main_groups(session)
    return [group.model_dump(mode="json") for group in groups]


@mcp.tool
async def get_group(number: str) -> dict[str, Any]:
    """Details for one group, e.g. '02.02', with its topics."""
    async with database.session_factory() as session:
        return (await kle_lookup.get_group(session, number)).model_dump(mode="json")


@mcp.tool
async def get_main_group(number: str) -> dict[str, Any]:
    """Details for one main group, e.g. '02', with its groups."""
    async with database.session_factory() as session:
        return (await kle_lookup.get_main_group(session, number)).model_dump(mode="json")


@mcp.tool
async def get_facet(number: str) -> dict[str, Any]:
    """Details for one action facet, e.g. 'A00'."""
    async with database.session_factory() as session:
        return (await kle_lookup.get_facet(session, number)).model_dump(mode="json")


@mcp.tool
async def list_facet_categories() -> list[dict[str, Any]]:
    """All action facet categories with their facets."""
    async with database.session_factory() as session:
        categories = await kle_lookup.list_facet_categories(session)
    return [category.model_dump(mode="json") for category in categories]


@mcp.tool
async def update_kle_data(force: bool = False) -> dict[str, Any]:
    """Checks the KLE source for a new edition and loads it. force=True loads even if unchanged."""
    if await kle_update.is_running(database.session_factory):
        raise LoadInProgressError("En KLE-indlæsning kører allerede")
    result = await kle_update.update_kle(
        database.session_factory,
        HttpKleSource(get_settings()),
        force=force,
    )
    return {
        "loaded": result.loaded,
        "publication_date": result.publication_date.isoformat() if result.publication_date else None,
        "reason": result.reason,
    }
