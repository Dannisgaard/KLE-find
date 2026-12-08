"""Pydantic schemas for the admin endpoints."""

from datetime import date, datetime

from pydantic import BaseModel


class VersionOut(BaseModel):
    id: int
    status: str
    publication_date: date | None
    started_at: datetime
    finished_at: datetime | None
    topic_count: int | None
    error_message: str | None


class UpdateStatusOut(BaseModel):
    running: bool
    latest_version: VersionOut | None


class UpdateStartedOut(BaseModel):
    status: str
