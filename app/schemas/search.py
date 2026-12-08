"""Pydantic schemas for search results."""

from pydantic import BaseModel


class SearchHitOut(BaseModel):
    level: str
    number: str
    title: str
    excerpt: str
    score: float
