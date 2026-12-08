"""Parser for the KLE XML: the topic plan and the action facets.

Pure functions with no database and no network access. The topic plan (~7 MB)
is streamed with iterparse, and each main group is removed from the tree once
it has been read, so the whole document never sits in memory as a DOM. The
facets (under 1 MB) are read in one go.

Guidance text is already XML elements (<p>, <ul>, <li>), so it is turned into
plain text by walking the tree. No HTML parsing is needed.
"""

import io
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import date

_BLOCK_ELEMENTS = frozenset({"p", "ul", "ol", "li", "br"})


@dataclass(frozen=True)
class KeywordRow:
    position: int
    text: str


@dataclass(frozen=True)
class SourceRow:
    title: str
    paragraph_or_chapter: str | None
    accession_number: str | None
    url: str | None


@dataclass
class TopicData:
    number: str
    title: str
    guidance: str | None
    preservation: str | None
    deletion_rule: str | None
    created_date: date | None
    updated_date: date | None
    filter_titles: list[str] = field(default_factory=list)
    keywords: list[KeywordRow] = field(default_factory=list)
    sources: list[SourceRow] = field(default_factory=list)
    # Keywords that only apply to the topic within one facet: (facet number, keyword).
    facet_keywords: list[tuple[str, KeywordRow]] = field(default_factory=list)


@dataclass
class GroupData:
    number: str
    title: str
    guidance: str | None
    created_date: date | None
    updated_date: date | None
    filter_titles: list[str] = field(default_factory=list)
    keywords: list[KeywordRow] = field(default_factory=list)
    sources: list[SourceRow] = field(default_factory=list)
    topics: list[TopicData] = field(default_factory=list)


@dataclass
class MainGroupData:
    number: str
    title: str
    guidance: str | None
    created_date: date | None
    updated_date: date | None
    filter_titles: list[str] = field(default_factory=list)
    keywords: list[KeywordRow] = field(default_factory=list)
    groups: list[GroupData] = field(default_factory=list)


@dataclass
class TopicPlanData:
    publication_date: date | None
    main_groups: list[MainGroupData] = field(default_factory=list)


@dataclass
class FacetData:
    number: str
    title: str
    guidance: str | None
    preservation: str | None
    created_date: date | None
    updated_date: date | None
    keywords: list[KeywordRow] = field(default_factory=list)


@dataclass
class FacetCategoryData:
    number: str
    title: str
    guidance: str | None
    created_date: date | None
    updated_date: date | None
    facets: list[FacetData] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _text(element: ET.Element, path: str) -> str | None:
    """Stripped text at a sub-path, or None if the element is missing or empty."""
    child = element.find(path)
    if child is None or child.text is None:
        return None
    value = child.text.strip()
    return value or None


def _date_value(element: ET.Element, path: str) -> date | None:
    value = _text(element, path)
    return date.fromisoformat(value) if value else None


def _guidance_to_text(element: ET.Element) -> str:
    """Turns a VejledningTekst element into plain text, with line breaks between blocks."""
    parts: list[str] = []

    def walk(node: ET.Element) -> None:
        if node.tag == "li":
            parts.append("\n- ")
        elif node.tag in _BLOCK_ELEMENTS:
            parts.append("\n")
        if node.text:
            parts.append(node.text)
        for child in node:
            walk(child)
            if child.tail:
                parts.append(child.tail)
        # List items end without a newline, so consecutive items stay on adjacent lines.
        if node.tag in _BLOCK_ELEMENTS and node.tag != "li":
            parts.append("\n")

    walk(element)
    raw = "".join(parts)
    raw = re.sub(r"[ \t\r\f\v]+", " ", raw)
    raw = re.sub(r" *\n *", "\n", raw)
    raw = re.sub(r"\n{3,}", "\n\n", raw)
    return raw.strip()


def _guidance(element: ET.Element, prefix: str) -> str | None:
    guidance_element = element.find(f"{prefix}Vejledning/VejledningTekst")
    if guidance_element is None:
        return None
    text = _guidance_to_text(guidance_element)
    return text or None


def _keywords(element: ET.Element, path: str) -> list[KeywordRow]:
    """Keywords sorted by Orden. Without Orden, document order is used."""
    rows: list[tuple[int, int, str]] = []
    for index, item in enumerate(element.findall(path)):
        text = _text(item, "Tekst")
        if not text:
            continue
        order_text = _text(item, "Orden")
        order = int(order_text) if order_text and order_text.isdigit() else index
        rows.append((order, index, text))
    rows.sort()
    return [KeywordRow(position=pos, text=text) for pos, (_, _, text) in enumerate(rows, 1)]


def _sources(element: ET.Element, path: str) -> list[SourceRow]:
    return [
        SourceRow(
            title=_text(reference, "RetskildeTitel") or "",
            paragraph_or_chapter=_text(reference, "ParagrafEllerKapitel"),
            accession_number=_text(reference, "RetsinfoAccessionsNr"),
            url=_text(reference, "RetsinfoURL"),
        )
        for reference in element.findall(path)
        if _text(reference, "RetskildeTitel")
    ]


def _filter_titles(element: ET.Element, prefix: str) -> list[str]:
    titles = [(item.text or "").strip() for item in element.findall(f"{prefix}Filter/FilterTitel")]
    return [title for title in titles if title]


def _topic_facet_keywords(element: ET.Element) -> list[tuple[str, KeywordRow]]:
    """Keywords that only apply to the topic within a facet, grouped by facet and sorted by Orden."""
    rows: list[tuple[str, int, int, str]] = []
    for index, item in enumerate(element.findall("EmneOgHandlingsfacetStikord")):
        facet_number = _text(item, "HandlingsfacetNr")
        text = _text(item, "Tekst")
        if not facet_number or not text:
            continue
        order_text = _text(item, "Orden")
        order = int(order_text) if order_text and order_text.isdigit() else index
        rows.append((facet_number, order, index, text))
    rows.sort()

    positions: dict[str, int] = {}
    result: list[tuple[str, KeywordRow]] = []
    for facet_number, _, _, text in rows:
        positions[facet_number] = positions.get(facet_number, 0) + 1
        result.append((facet_number, KeywordRow(position=positions[facet_number], text=text)))
    return result


# ---------------------------------------------------------------------------
# Topic plan
# ---------------------------------------------------------------------------


def _topic(element: ET.Element) -> TopicData:
    return TopicData(
        number=_text(element, "EmneNr") or "",
        title=_text(element, "EmneTitel") or "",
        guidance=_guidance(element, "Emne"),
        preservation=_text(element, "BevaringJaevnfoerArkivloven"),
        deletion_rule=_text(element, "SletningJaevnfoerPersondataloven"),
        created_date=_date_value(element, "EmneAdministrativInfo/OprettetDato"),
        updated_date=_date_value(element, "EmneAdministrativInfo/RettetDato"),
        filter_titles=_filter_titles(element, "Emne"),
        keywords=_keywords(element, "EmneStikord"),
        sources=_sources(element, "EmneRetskildeReference"),
        facet_keywords=_topic_facet_keywords(element),
    )


def _group(element: ET.Element) -> GroupData:
    return GroupData(
        number=_text(element, "GruppeNr") or "",
        title=_text(element, "GruppeTitel") or "",
        guidance=_guidance(element, "Gruppe"),
        created_date=_date_value(element, "GruppeAdministrativInfo/OprettetDato"),
        updated_date=_date_value(element, "GruppeAdministrativInfo/RettetDato"),
        filter_titles=_filter_titles(element, "Gruppe"),
        keywords=_keywords(element, "GruppeStikord"),
        sources=_sources(element, "GruppeRetskildeReference"),
        topics=[_topic(child) for child in element.findall("Emne")],
    )


def _main_group(element: ET.Element) -> MainGroupData:
    return MainGroupData(
        number=_text(element, "HovedgruppeNr") or "",
        title=_text(element, "HovedgruppeTitel") or "",
        guidance=_guidance(element, "Hovedgruppe"),
        created_date=_date_value(element, "HovedgruppeAdministrativInfo/OprettetDato"),
        updated_date=_date_value(element, "HovedgruppeAdministrativInfo/RettetDato"),
        filter_titles=_filter_titles(element, "Hovedgruppe"),
        keywords=_keywords(element, "HovedgruppeStikord"),
        groups=[_group(child) for child in element.findall("Gruppe")],
    )


def parse_topic_plan(data: bytes) -> TopicPlanData:
    """Parses the topic plan's XML bytes. Each main group is removed from the tree after it is read."""
    publication_date: date | None = None
    main_groups: list[MainGroupData] = []

    for _, element in ET.iterparse(io.BytesIO(data), events=("end",)):
        if element.tag == "UdgivelsesDato" and element.text:
            publication_date = date.fromisoformat(element.text.strip())
        elif element.tag == "Hovedgruppe":
            main_groups.append(_main_group(element))
            element.clear()

    return TopicPlanData(publication_date=publication_date, main_groups=main_groups)


# ---------------------------------------------------------------------------
# Action facets
# ---------------------------------------------------------------------------


def _facet(element: ET.Element) -> FacetData:
    return FacetData(
        number=_text(element, "HandlingsfacetNr") or "",
        title=_text(element, "HandlingsfacetTitel") or "",
        guidance=_guidance(element, "Handlingsfacet"),
        preservation=_text(element, "BevaringJaevnfoerArkivloven"),
        created_date=_date_value(element, "HandlingsfacetAdministrativInfo/OprettetDato"),
        updated_date=_date_value(element, "HandlingsfacetAdministrativInfo/RettetDato"),
        keywords=_keywords(element, "HandlingsfacetStikord"),
    )


def parse_facets(data: bytes) -> list[FacetCategoryData]:
    """Parses the action facets' XML bytes into categories with their facets."""
    root = ET.fromstring(data)
    categories: list[FacetCategoryData] = []
    for element in root.findall("HandlingsfacetKategori"):
        categories.append(
            FacetCategoryData(
                number=_text(element, "HandlingsfacetKategoriNr") or "",
                title=_text(element, "HandlingsfacetKategoriTitel") or "",
                guidance=_guidance(element, "HandlingsfacetKategori"),
                created_date=_date_value(
                    element, "HandlingsfacetKategoriAdministrativInfo/OprettetDato"
                ),
                updated_date=_date_value(
                    element, "HandlingsfacetKategoriAdministrativInfo/RettetDato"
                ),
                facets=[_facet(child) for child in element.findall("Handlingsfacet")],
            )
        )
    return categories
