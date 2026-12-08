"""SQLAlchemy models for the KLE hierarchy: main group, group and topic.

Number and title fields mirror the KLE XML. Parent relations are foreign keys
with ON DELETE CASCADE, so a reload can delete the root rows and let the
database remove everything below them.
"""

from datetime import date

from sqlalchemy import Date, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class MainGroup(Base):
    """Main group, e.g. '00 Kommunens styrelse'."""

    __tablename__ = "main_group"

    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(2), unique=True)
    title: Mapped[str] = mapped_column(String(300))
    guidance: Mapped[str | None] = mapped_column(Text)
    created_date: Mapped[date | None] = mapped_column(Date)
    updated_date: Mapped[date | None] = mapped_column(Date)


class KleGroup(Base):
    """Group, e.g. '00.01 Kommunens styrelse - grundlæggende'."""

    __tablename__ = "kle_group"

    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(5), unique=True)
    title: Mapped[str] = mapped_column(String(300))
    guidance: Mapped[str | None] = mapped_column(Text)
    created_date: Mapped[date | None] = mapped_column(Date)
    updated_date: Mapped[date | None] = mapped_column(Date)
    main_group_id: Mapped[int] = mapped_column(
        ForeignKey("main_group.id", ondelete="CASCADE"), index=True
    )


class Topic(Base):
    """Topic, e.g. '02.02.00'. This is the number that cases are filed under."""

    __tablename__ = "topic"

    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(8), unique=True)
    title: Mapped[str] = mapped_column(String(300))
    guidance: Mapped[str | None] = mapped_column(Text)
    preservation: Mapped[str | None] = mapped_column(String(5))
    deletion_rule: Mapped[str | None] = mapped_column(String(20))
    created_date: Mapped[date | None] = mapped_column(Date)
    updated_date: Mapped[date | None] = mapped_column(Date)
    group_id: Mapped[int] = mapped_column(
        ForeignKey("kle_group.id", ondelete="CASCADE"), index=True
    )


class SourceReference(Base):
    """Legal source attached to a topic or a group. Exactly one of topic_id and group_id is set."""

    __tablename__ = "source_reference"

    id: Mapped[int] = mapped_column(primary_key=True)
    topic_id: Mapped[int | None] = mapped_column(
        ForeignKey("topic.id", ondelete="CASCADE"), index=True
    )
    group_id: Mapped[int | None] = mapped_column(
        ForeignKey("kle_group.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(500))
    paragraph_or_chapter: Mapped[str | None] = mapped_column(String(300))
    accession_number: Mapped[str | None] = mapped_column(String(50))
    url: Mapped[str | None] = mapped_column(String(1000))


class KleFilter(Base):
    """Filter title (part plan) attached to a main group, a group or a topic."""

    __tablename__ = "kle_filter"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(300))
    main_group_id: Mapped[int | None] = mapped_column(
        ForeignKey("main_group.id", ondelete="CASCADE"), index=True
    )
    group_id: Mapped[int | None] = mapped_column(
        ForeignKey("kle_group.id", ondelete="CASCADE"), index=True
    )
    topic_id: Mapped[int | None] = mapped_column(
        ForeignKey("topic.id", ondelete="CASCADE"), index=True
    )


class Keyword(Base):
    """Keyword on one of five levels.

    level: 'main_group' | 'group' | 'topic' | 'facet' | 'topic_facet'.
    The level decides which foreign keys are set:
      main_group   -> main_group_id      group       -> group_id
      topic        -> topic_id           facet       -> facet_id
      topic_facet  -> topic_id + facet_id (keyword that only applies to a topic within a facet)
    """

    __tablename__ = "keyword"

    id: Mapped[int] = mapped_column(primary_key=True)
    level: Mapped[str] = mapped_column(String(20), index=True)
    position: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(String(500))
    main_group_id: Mapped[int | None] = mapped_column(
        ForeignKey("main_group.id", ondelete="CASCADE"), index=True
    )
    group_id: Mapped[int | None] = mapped_column(
        ForeignKey("kle_group.id", ondelete="CASCADE"), index=True
    )
    topic_id: Mapped[int | None] = mapped_column(
        ForeignKey("topic.id", ondelete="CASCADE"), index=True
    )
    facet_id: Mapped[int | None] = mapped_column(
        ForeignKey("facet.id", ondelete="CASCADE"), index=True
    )
