"""SQLAlchemy models for the action facets: facet category and facet."""

from datetime import date

from sqlalchemy import Date, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class FacetCategory(Base):
    """Facet category, e.g. 'A' (organisation and administration)."""

    __tablename__ = "facet_category"

    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(1), unique=True)
    title: Mapped[str] = mapped_column(String(300))
    guidance: Mapped[str | None] = mapped_column(Text)
    created_date: Mapped[date | None] = mapped_column(Date)
    updated_date: Mapped[date | None] = mapped_column(Date)


class Facet(Base):
    """Facet, e.g. 'A00'."""

    __tablename__ = "facet"

    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(3), unique=True)
    title: Mapped[str] = mapped_column(String(300))
    guidance: Mapped[str | None] = mapped_column(Text)
    preservation: Mapped[str | None] = mapped_column(String(5))
    created_date: Mapped[date | None] = mapped_column(Date)
    updated_date: Mapped[date | None] = mapped_column(Date)
    facet_category_id: Mapped[int] = mapped_column(
        ForeignKey("facet_category.id", ondelete="CASCADE"), index=True
    )
