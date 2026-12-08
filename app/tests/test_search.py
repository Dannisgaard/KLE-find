"""Lexical search: keyword extraction, weighting and trigram for spelling mistakes."""

from app.services.kle_import import load_kle
from app.services.search import extract_keywords, search


def test_extract_keywords_drops_stop_words_and_short_words() -> None:
    words = extract_keywords("Ansøgning om tilladelse til carport og et skur", limit=10)

    assert "om" not in words
    assert "til" not in words
    assert "og" not in words
    assert "skur" in words  # Four letters, so it is kept
    assert "ansøgning" in words
    assert "tilladelse" in words
    assert "carport" in words


def test_extract_keywords_orders_by_frequency_and_respects_limit() -> None:
    words = extract_keywords("skur skur skur carport carport tilladelse", limit=2)

    assert words == ["skur", "carport"]


def test_extract_keywords_output_is_letters_and_digits_only() -> None:
    words = extract_keywords("ansøgning: (byg-tilladelse) 'carport'; & <script>", limit=10)

    assert all(word.isalnum() for word in words)


async def test_search_finds_topic_by_title(session_factory, topic_plan_stub, facets_stub) -> None:
    await load_kle(session_factory, topic_plan_stub, facets_stub)

    async with session_factory() as session:
        hits = await search(session, "byggetilladelse", limit=10)

    assert hits[0].number == "02.02.00"
    assert hits[0].level == "topic"


async def test_search_tolerates_spelling_mistakes(session_factory, topic_plan_stub, facets_stub) -> None:
    await load_kle(session_factory, topic_plan_stub, facets_stub)

    async with session_factory() as session:
        hits = await search(session, "bygetilladelse", limit=10)

    assert "02.02.00" in [hit.number for hit in hits]


async def test_title_match_outranks_keyword_match(session_factory, topic_plan_stub, facets_stub) -> None:
    await load_kle(session_factory, topic_plan_stub, facets_stub)

    # "Carport og skur" has the word in its title (weight A).
    # Topic 02.02.00 only mentions carport in its guidance text (weight C).
    async with session_factory() as session:
        hits = await search(session, "carport", limit=10)

    assert hits[0].number == "02.02.01"


async def test_long_text_finds_relevant_topics(session_factory, topic_plan_stub, facets_stub) -> None:
    await load_kle(session_factory, topic_plan_stub, facets_stub)
    case = (
        "Ansøgning om byggetilladelse til en carport tæt på skel. Ansøgeren ønsker "
        "også at opføre et skur, og ansøgningen skal behandles efter byggeloven."
    )

    async with session_factory() as session:
        hits = await search(session, case, limit=10)

    assert {"02.02.00", "02.02.01"} <= {hit.number for hit in hits[:3]}
