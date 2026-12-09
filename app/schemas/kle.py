"""Pydantic schemas for KLE lookups (API responses)."""

from datetime import date

from pydantic import BaseModel


class KeywordOut(BaseModel):
    text: str
    position: int


class FacetKeywordsOut(BaseModel):
    """Keywords that only apply to the topic within one facet."""

    facet_number: str
    keywords: list[KeywordOut]


class SourceOut(BaseModel):
    title: str
    paragraph_or_chapter: str | None
    accession_number: str | None
    url: str | None


class MainGroupRef(BaseModel):
    number: str
    title: str


class GroupRef(BaseModel):
    number: str
    title: str


class TopicSummary(BaseModel):
    number: str
    title: str


class GroupSummary(BaseModel):
    number: str
    title: str


class FacetSummary(BaseModel):
    number: str
    title: str


class TopicOut(BaseModel):
    number: str
    title: str
    guidance: str | None
    preservation: str | None
    deletion_rule: str | None
    created_date: date | None
    updated_date: date | None
    filter_titles: list[str]
    keywords: list[KeywordOut]
    facet_keywords: list[FacetKeywordsOut]
    sources: list[SourceOut]
    group: GroupRef
    main_group: MainGroupRef


class GroupOut(BaseModel):
    number: str
    title: str
    guidance: str | None
    created_date: date | None
    updated_date: date | None
    filter_titles: list[str]
    keywords: list[KeywordOut]
    sources: list[SourceOut]
    main_group: MainGroupRef
    topics: list[TopicSummary]


class MainGroupSummary(BaseModel):
    number: str
    title: str


class MainGroupOut(BaseModel):
    number: str
    title: str
    guidance: str | None
    created_date: date | None
    updated_date: date | None
    filter_titles: list[str]
    keywords: list[KeywordOut]
    groups: list[GroupSummary]


class FacetCategoryRef(BaseModel):
    number: str
    title: str


class FacetOut(BaseModel):
    number: str
    title: str
    guidance: str | None
    preservation: str | None
    created_date: date | None
    updated_date: date | None
    keywords: list[KeywordOut]
    category: FacetCategoryRef


class FacetCategoryOut(BaseModel):
    number: str
    title: str
    guidance: str | None
    created_date: date | None
    updated_date: date | None
    facets: list[FacetSummary]
