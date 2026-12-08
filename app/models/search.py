"""Denormalized search table and load status.

search_document is purely derived data and is rebuilt in full on every load.
kle_version records which edition was loaded and prevents two concurrent loads.
"""

from datetime import date, datetime

from sqlalchemy import Date, DateTime, Index, Integer, String, Text, column
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class SearchDocument(Base):
    """One searchable row per main group, group, topic or facet.

    tsv is set during the load using SQLAlchemy constructs (not as a generated
    column). Weights: title A, keywords B, guidance C.
    """

    __tablename__ = "search_document"

    id: Mapped[int] = mapped_column(primary_key=True)
    level: Mapped[str] = mapped_column(String(20))
    number: Mapped[str] = mapped_column(String(8))
    title: Mapped[str] = mapped_column(String(300))
    keyword_text: Mapped[str] = mapped_column(Text, default="")
    guidance_text: Mapped[str] = mapped_column(Text, default="")
    tsv: Mapped[str | None] = mapped_column(TSVECTOR)

    __table_args__ = (
        Index("ix_search_document_tsv", "tsv", postgresql_using="gin"),
        Index(
            "ix_search_document_title_trgm",
            "title",
            postgresql_using="gin",
            postgresql_ops={"title": "gin_trgm_ops"},
        ),
        Index(
            "ix_search_document_keyword_text_trgm",
            "keyword_text",
            postgresql_using="gin",
            postgresql_ops={"keyword_text": "gin_trgm_ops"},
        ),
    )


class KleVersion(Base):
    """One row per load attempt. status: 'running' | 'completed' | 'failed'.

    The partial unique index makes sure at most one row has status 'running'.
    """

    __tablename__ = "kle_version"

    id: Mapped[int] = mapped_column(primary_key=True)
    publication_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    topic_count: Mapped[int | None] = mapped_column(Integer)
    error_message: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        Index(
            "uq_kle_version_one_running",
            "status",
            unique=True,
            postgresql_where=column("status") == "running",
        ),
    )
