"""Deterministic checks of model output against page texts.

- ``locate``: is the quotation on the stated page? ``exact`` (verbatim), ``normalized``
  (after the equivalence rules of ``ai.evidence.key`` plus joined line-end hyphenation),
  ``wrong_page`` (found elsewhere in the document), ``not_found``.
- ``unsupported_numbers``: numbers in an answer that occur in none of its cited quotations.

These are source-integrity checks only. They never show that a statement follows from its
quotation or that it is true.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
import re

from open_intelligence.ai.evidence import key
from open_intelligence.research.pages import DocumentText

_HYPHEN_BREAK = re.compile(r"(?<=\w)[-­‐‑]\n\s*(?=\w)")
_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
MIN_QUOTE_CHARS = 8


def normalize(text: str) -> str:
    """Join words hyphenated at a line end, then apply the index-free equivalence of ``key``."""
    return key(_HYPHEN_BREAK.sub("", text or ""))


@dataclass(frozen=True)
class QuoteLocation:
    status: str                 # exact | normalized | wrong_page | not_found | too_short
    stated_page: int | None
    found_page: int | None
    occurrences: int = 0

    @property
    def verified(self) -> bool:
        return self.status in ("exact", "normalized")

    def as_dict(self) -> dict:
        return {**asdict(self), "verified": self.verified}


def _count(quote: str, text: str) -> tuple[int, int]:
    """(verbatim occurrences, normalized occurrences)."""
    exact = text.count(quote) if quote else 0
    normalized = normalize(text).count(normalize(quote))
    return exact, normalized


def locate(quote: str, document: DocumentText, stated_page) -> QuoteLocation:
    """Where ``quote`` stands in ``document``. A quote that crosses a page break counts as
    found on the stated page when it occurs in the text of that page joined with a neighbour."""
    quote = (quote or "").strip()
    page = stated_page if isinstance(stated_page, int) and not isinstance(stated_page, bool) else None
    if len(normalize(quote)) < MIN_QUOTE_CHARS:
        return QuoteLocation("too_short", page, None)
    if page is not None:
        current = document.page(page)
        if current is not None:
            exact, normalized = _count(quote, current.text)
            if exact:
                return QuoteLocation("exact", page, page, exact)
            if normalized:
                return QuoteLocation("normalized", page, page, normalized)
            # A quote that crosses the page break: not on either page alone, but in the join.
            for neighbour in (document.page(page - 1), document.page(page + 1)):
                if neighbour is not None and normalize(quote) not in normalize(neighbour.text):
                    joined = (neighbour.text + "\n" + current.text) if neighbour.number < page \
                        else (current.text + "\n" + neighbour.text)
                    if normalize(quote) in normalize(joined):
                        return QuoteLocation("normalized", page, page, 1)
    for other in document.pages:
        if other.number == page:
            continue
        exact, normalized = _count(quote, other.text)
        if exact or normalized:
            return QuoteLocation("wrong_page", page, other.number, exact or normalized)
    return QuoteLocation("not_found", page, None)


def numbers(text: str) -> set[str]:
    return {re.sub(r"[.,]", "", n) for n in _NUMBER.findall(text or "")}


def unsupported_numbers(answer: str, quotes: list[str]) -> list[str]:
    """Numbers of ``answer`` (separators removed) that appear in no quotation. Years and
    amounts alike; a number that is the digit string of another (e.g. '2024' in '20240')
    does not count as supported."""
    supported = set()
    for quote in quotes:
        supported |= numbers(quote)
    # Statement ids and evidence markers such as "[E1]" or "21/915:D4" are not figures.
    cleaned = re.sub(r"\[[^\]]{0,40}\]", " ", answer or "")
    cleaned = re.sub(r"\b\d{1,2}/\d{2,6}\b", " ", cleaned)          # Drucksache numbers
    return sorted(n for n in numbers(cleaned) if n not in supported)
