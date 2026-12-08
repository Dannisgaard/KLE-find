"""Lexical candidate search in the database.

Two signals are combined:
  ts_rank_cd(tsv, query)          full text, weighted title > keywords > guidance
  similarity(title, text)         trigram, catches spelling mistakes

The query is reduced to its most frequent content words first, so a long case
description and a short search term take the same path.
"""

import re
from collections import Counter
from dataclasses import dataclass

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import SearchDocument

# Common Danish function words. They carry no meaning for the search.
DANISH_STOP_WORDS = frozenset(
    """
    af aldrig alle allerede als altid and at bare begge blandt blive bliver da de dem den denne
    der deres det dette dig din dine disse dog du efter ej eller en end ene eller enten er et
    for fra før få får gennem gjorde gør hans hej her hende hendes her hos hun hvad hvem hver hvilke
    hvis hvor hvordan i ikke ind ingen intet jeg kan kun kunne lidt man mange med meget men mellem
    mig min mine mod mere mest mig mit når nogen noget nogle nu og også om once op os over på sådan
    sig sin sine sit skal skulle som til ud under var ved vi vil ville vor vores være været
    """.split()
)

_WORD_PATTERN = re.compile(r"[a-zæøåA-ZÆØÅ0-9]+")
_MIN_WORD_LENGTH = 4
_MAX_TERMS = 25
_TRIGRAM_WEIGHT = 0.5
_TRIGRAM_THRESHOLD = 0.3
_EXCERPT_LENGTH = 200


@dataclass(frozen=True)
class SearchHit:
    level: str
    number: str
    title: str
    excerpt: str
    score: float


def extract_keywords(text: str, limit: int) -> list[str]:
    """The most frequent content words in the text, most frequent first.

    Normalizes to lowercase, drops stop words and words of 3 characters or fewer.
    Only letters and digits are kept, so the result is safe to pass to a tsquery.
    """
    words = [w.lower() for w in _WORD_PATTERN.findall(text)]
    content = [w for w in words if len(w) >= _MIN_WORD_LENGTH and w not in DANISH_STOP_WORDS]
    return [word for word, _ in Counter(content).most_common(limit)]


async def search(session: AsyncSession, query: str, limit: int) -> list[SearchHit]:
    """Ranks KLE elements by how well they match the query text.

    The query's content words are combined with OR. AND would return nothing for
    any phrase where one word is missing from a single element, and the ranking
    already puts the elements with the most matching words first.
    """
    terms = extract_keywords(query, limit=_MAX_TERMS)
    if not terms:
        return []

    # Words are letters and digits only, so the joined input is safe to pass to websearch.
    tsquery = func.websearch_to_tsquery("danish", " or ".join(terms))
    trigram = func.similarity(SearchDocument.title, query)
    score = (func.ts_rank_cd(SearchDocument.tsv, tsquery) + trigram * _TRIGRAM_WEIGHT).label("score")

    rows = await session.execute(
        select(
            SearchDocument.level,
            SearchDocument.number,
            SearchDocument.title,
            SearchDocument.guidance_text,
            score,
        )
        .where(or_(SearchDocument.tsv.op("@@")(tsquery), trigram > _TRIGRAM_THRESHOLD))
        .order_by(score.desc(), SearchDocument.number)
        .limit(limit)
    )
    return [
        SearchHit(
            level=level,
            number=number,
            title=title,
            excerpt=guidance[:_EXCERPT_LENGTH],
            score=float(hit_score),
        )
        for level, number, title, guidance, hit_score in rows.all()
    ]

