"""Deterministic checks of model output against page texts.

``locate`` decides whether a quotation stands on the stated page, in this order:

- ``exact``: verbatim in the page text.
- ``normalized``: after the equivalence rules of ``ai.evidence.key`` (typographic quotes and
  dashes, collapsed whitespace), with line breaks joined in two readings: a hyphen at a line
  end dropped (syllable break, ``Steuer-⏎schuld``) or kept (compound, ``Cum/Cum-⏎Gestaltungen``,
  ``Cum/⏎Cum``).
- ``loose``: equal after removing all whitespace and hyphens on both sides. Catches a quote
  that contains both kinds of line-end hyphen. Counted as verified, reported separately.
- A quote crossing a page break is matched against the joined pages, with up to four trailing
  lines of the earlier page and three leading lines of the later page removed (running
  footers and headers); the removed line counts are recorded.
- ``wrong_page``: found on another page of the same document. ``not_found``. ``too_short``.

``unsupported_numbers`` lists numbers of an answer that occur in none of its verified
quotations. It is a flag for human review, not a verdict (a date written as 31.12.2024 in the
answer and as "31. Dezember 2024" in the source is flagged).

These are source-integrity checks only. They never show that a statement follows from its
quotation or that it is true.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict, field
from functools import lru_cache
import re

from open_intelligence.ai.document import EQUIVALENT
from open_intelligence.ai.evidence import key
from open_intelligence.research.pages import DocumentText

_SYLLABLE_BREAK = re.compile(r"(?<=\w)[-­‐‑]\n[ \t]*(?=\w)")
_KEEP_BREAK = re.compile(r"(?<=\w)([-‐‑/])\n[ \t]*(?=\w)")
_LOOSE_DROP = re.compile(r"[\s\-­‐-―]+")
_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
MIN_QUOTE_CHARS = 5          # after loose normalization; table rows such as "2015 46" are legitimate
MAX_FOOTER_LINES, MAX_HEADER_LINES = 4, 3
VERIFIED = ("exact", "normalized", "loose")


@lru_cache(maxsize=8192)
def normalize(text: str) -> str:
    """Syllable-break reading (hyphen at a line end dropped), then ``key``."""
    return key(_SYLLABLE_BREAK.sub("", (text or "").replace("­\n", "").replace("­", "")))


@lru_cache(maxsize=8192)
def normalize_keep(text: str) -> str:
    """Compound reading (hyphen or slash at a line end kept, line break removed), then ``key``."""
    return key(_KEEP_BREAK.sub(r"\1", (text or "").replace("­", "")))


@lru_cache(maxsize=8192)
def loose(text: str) -> str:
    return _LOOSE_DROP.sub("", (text or "").translate(EQUIVALENT))


@dataclass(frozen=True)
class QuoteLocation:
    status: str                 # exact | normalized | loose | wrong_page | not_found | too_short
    stated_page: int | None
    found_page: int | None
    occurrences: int = 0
    page_break: bool = False
    removed_lines: tuple = field(default=())   # (footer lines of the earlier page, header lines of the later)

    @property
    def verified(self) -> bool:
        return self.status in VERIFIED

    def as_dict(self) -> dict:
        data = asdict(self)
        data["removed_lines"] = list(self.removed_lines)
        return {**data, "verified": self.verified, "ambiguous": self.verified and self.occurrences > 1}


def _match(quote: str, text: str) -> tuple[str, int] | None:
    """Best matching level of ``quote`` in ``text`` with its number of occurrences."""
    if quote and quote in text:
        return "exact", text.count(quote)
    for variant in (normalize, normalize_keep):
        q, t = variant(quote), variant(text)
        if q and q in t:
            return "normalized", t.count(q)
    q, t = loose(quote), loose(text)
    if q and q in t:
        return "loose", t.count(q)
    return None


def _trim(lines: list[str], count: int, *, tail: bool) -> list[str]:
    """Remove ``count`` non-empty lines from the end (tail) or the start of ``lines``."""
    lines = list(lines)
    removed = 0
    while lines and removed < count:
        line = lines.pop() if tail else lines.pop(0)
        if line.strip():
            removed += 1
    return lines


@lru_cache(maxsize=4096)
def _joined(earlier: str, later: str, footer: int, header: int) -> str:
    a, b = earlier.rstrip("\n").split("\n"), later.split("\n")
    return "\n".join(_trim(a, footer, tail=True)) + "\n" + "\n".join(_trim(b, header, tail=False))


def _across(quote: str, earlier: str, later: str):
    probe = loose(quote)
    edge = min(12, max(1, len(probe) // 3))
    # a quote crossing the break starts on the earlier page and ends on the later one
    if probe[:edge] not in loose(earlier) or probe[-edge:] not in loose(later):
        return None
    for footer in range(MAX_FOOTER_LINES + 1):
        for header in range(MAX_HEADER_LINES + 1):
            found = _match(quote, _joined(earlier, later, footer, header))
            if found:
                return found, (footer, header)
    return None


def locate(quote: str, document: DocumentText, stated_page) -> QuoteLocation:
    quote = (quote or "").strip()
    page = stated_page if isinstance(stated_page, int) and not isinstance(stated_page, bool) else None
    if len(loose(quote)) < MIN_QUOTE_CHARS:
        return QuoteLocation("too_short", page, None)
    current = document.page(page) if page is not None else None
    if current is not None:
        found = _match(quote, current.text)
        if found:
            return QuoteLocation(found[0], page, page, found[1])
        for earlier, later in ((document.page(page - 1), current), (current, document.page(page + 1))):
            if earlier is None or later is None:
                continue
            crossing = _across(quote, earlier.text, later.text)
            if crossing:
                (status, count), removed = crossing
                return QuoteLocation(status, page, page, count, True, removed)
    for other in document.pages:
        if other.number == page:
            continue
        found = _match(quote, other.text)
        if found:
            return QuoteLocation("wrong_page", page, other.number, found[1])
    for earlier, later in zip(document.pages, document.pages[1:]):
        if page in (earlier.number, later.number):
            continue
        crossing = _across(quote, earlier.text, later.text)
        if crossing:
            return QuoteLocation("wrong_page", page, earlier.number, crossing[0][1], True, crossing[1])
    return QuoteLocation("not_found", page, None)


def page_number(value) -> int | None:
    """A page as the model gave it: 3, "3", "S. 3", "3-4" (first page)."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        found = re.search(r"\d+", value)
        return int(found.group()) if found else None
    return None


def numbers(text: str) -> set[str]:
    return {re.sub(r"[.,]", "", n) for n in _NUMBER.findall(text or "")}


def unsupported_numbers(answer: str, quotes: list[str]) -> list[str]:
    supported = set()
    for quote in quotes:
        supported |= numbers(quote)
    cleaned = re.sub(r"\[[^\]]{0,60}\]", " ", answer or "")          # evidence markers [E1], [21/915:D4]
    cleaned = re.sub(r"\b\d{1,2}/\d{2,6}\b", " ", cleaned)            # Drucksache numbers
    return sorted(n for n in numbers(cleaned) if n not in supported)
