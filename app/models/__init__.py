"""Imports all models so that Base.metadata is complete for Alembic and the tests."""

from app.models.facet import Facet, FacetCategory
from app.models.kle import (
    Keyword,
    KleFilter,
    KleGroup,
    MainGroup,
    SourceReference,
    Topic,
)
from app.models.llm_log import LlmCallLog
from app.models.search import KleVersion, SearchDocument

__all__ = [
    "Facet",
    "FacetCategory",
    "Keyword",
    "KleFilter",
    "KleGroup",
    "KleVersion",
    "LlmCallLog",
    "MainGroup",
    "SearchDocument",
    "SourceReference",
    "Topic",
]
