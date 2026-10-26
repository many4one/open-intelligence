"""Deterministic quotation verification against the stored original.

A model *proposes* a quotation. This module independently decides whether it can
be found, and where:

- ``exact_in_original``: the quotation's encoded bytes occur verbatim in the
  original; the byte range is a direct match.
- ``found_in_extracted_text``: the quotation occurs in the text prepared from the
  original (markup removed, entities decoded, whitespace collapsed, typographic
  quotes/dashes treated as equal). The byte range comes from the per-character
  map, and the original bytes in that range are prepared again and must
  reproduce the quotation.
- ``not_found``: unverified. Never reported as verified.

Verification establishes source integrity only: the source contains this text.
It does not establish that a finding is semantically supported by the text or
that it is true.
"""

from bisect import bisect_left
from dataclasses import dataclass
import re

from open_intelligence.ai.document import EQUIVALENT, PreparedText, prepare

MIN_QUOTE_CHARS = 3
_SPACE = re.compile(r"\s+")


def key(text: str) -> str:
    """Index-preserving equivalence for characters, then whitespace collapse."""
    return _SPACE.sub(" ", text.translate(EQUIVALENT)).strip()


@dataclass(frozen=True)
class QuoteCheck:
    status: str  # exact_in_original | found_in_extracted_text | not_found
    byte_start: int | None = None
    byte_end: int | None = None
    occurrences: int = 0
    method: str = ""
    original_excerpt: str | None = None
    text_start: int | None = None  # position in the prepared text (for context passages)
    text_end: int | None = None

    @property
    def verified(self) -> bool:
        return self.status in ("exact_in_original", "found_in_extracted_text")

    def as_dict(self) -> dict:
        return {"status": self.status, "verified": self.verified, "byte_start": self.byte_start,
                "byte_end": self.byte_end, "occurrences": self.occurrences, "method": self.method,
                "original_excerpt": self.original_excerpt, "text_start": self.text_start,
                "text_end": self.text_end}


class Verifier:
    def __init__(self, original: bytes, prepared: PreparedText, content_type: str | None):
        self.original, self.prepared, self.content_type = original, prepared, content_type
        self._key_text = prepared.text.translate(EQUIVALENT)  # same length as prepared.text

    def _excerpt(self, start: int, end: int) -> str:
        raw = self.original[start:end]
        text = raw.decode(self.prepared.encoding, errors="replace")
        return text if len(text) <= 600 else text[:597] + "..."

    def check(self, quote: str, *, near: tuple[int, int] | None = None) -> QuoteCheck:
        """Verify ``quote``; ``near`` is the text range the model saw (preferred among repeats)."""
        if not isinstance(quote, str) or len(quote.strip()) < MIN_QUOTE_CHARS:
            return QuoteCheck("not_found", method="quotation missing or too short")
        quote = quote.strip()
        try:
            encoded = quote.encode(self.prepared.encoding)
        except (UnicodeEncodeError, LookupError):
            encoded = b""
        # Plain text: every byte is document text, so a raw byte search is sound. In
        # markup, a raw match could sit inside tags, scripts or hidden metadata the
        # model never saw, so markup is always resolved through the extracted text.
        if encoded and self.prepared.mode == "plain":
            positions = [m.start() for m in re.finditer(re.escape(encoded), self.original)]
            if positions:
                start = positions[0]
                if near is not None and near[1] > near[0]:
                    low, high = self.prepared.byte_range(*near)
                    start = next((p for p in positions if low <= p < high), start)
                text_start = bisect_left(self.prepared.starts, start)
                text_end = bisect_left(self.prepared.starts, start + len(encoded))
                return QuoteCheck("exact_in_original", start, start + len(encoded), len(positions),
                                  "verbatim byte match in the original", self._excerpt(start, start + len(encoded)),
                                  text_start, text_end)
        wanted = key(quote)
        if len(wanted) < MIN_QUOTE_CHARS:
            return QuoteCheck("not_found", method="quotation missing or too short")
        positions = [m.start() for m in re.finditer(re.escape(wanted), self._key_text)]
        if not positions:
            return QuoteCheck("not_found", method="not found in the original or in its extracted text")
        start = positions[0]
        if near is not None:
            start = next((p for p in positions if near[0] <= p < near[1]), start)
        byte_start, byte_end = self.prepared.byte_range(start, start + len(wanted))
        # Independent re-check: prepare the original bytes of that range again.
        again = prepare(self.original[byte_start:byte_end], self.content_type,
                        mode=self.prepared.mode, encoding=self.prepared.encoding)
        if key(again.text) != wanted:
            return QuoteCheck("not_found", occurrences=len(positions),
                              method="text match could not be confirmed in the original byte range")
        if self.original[byte_start:byte_end] == encoded:
            return QuoteCheck("exact_in_original", byte_start, byte_end, len(positions),
                              "verbatim byte match in the original document text",
                              self._excerpt(byte_start, byte_end), start, start + len(wanted))
        return QuoteCheck("found_in_extracted_text", byte_start, byte_end, len(positions),
                          "match after " + ", ".join(self.prepared.transformations + ("quote/dash equivalence",)),
                          self._excerpt(byte_start, byte_end), start, start + len(wanted))

    def check_location(self, quote: str, byte_start, byte_end) -> QuoteCheck:
        """Verify that ``quote`` occurs at exactly the stated original byte range.

        Used when a quotation and its location come from outside (e.g. a stored analysis
        file): the location is accepted only if it is a range ``check`` could have
        produced - a verbatim match in plain text, or the byte span of an occurrence in the
        extracted document text whose original bytes reproduce the quotation.
        """
        if (type(byte_start) is not int or type(byte_end) is not int
                or not 0 <= byte_start < byte_end <= len(self.original)):
            return QuoteCheck("not_found", method="byte range missing or outside the original")
        if not isinstance(quote, str) or len(quote.strip()) < MIN_QUOTE_CHARS:
            return QuoteCheck("not_found", method="quotation missing or too short")
        quote = quote.strip()
        try:
            encoded = quote.encode(self.prepared.encoding)
        except (UnicodeEncodeError, LookupError):
            encoded = b""
        if encoded and self.prepared.mode == "plain" and self.original[byte_start:byte_end] == encoded:
            return QuoteCheck("exact_in_original", byte_start, byte_end, 1, "verbatim byte match at the stated range",
                              self._excerpt(byte_start, byte_end))
        wanted = key(quote)
        if len(wanted) < MIN_QUOTE_CHARS:
            return QuoteCheck("not_found", method="quotation missing or too short")
        for match in re.finditer(re.escape(wanted), self._key_text):
            start = match.start()
            if self.prepared.byte_range(start, start + len(wanted)) != (byte_start, byte_end):
                continue
            again = prepare(self.original[byte_start:byte_end], self.content_type,
                            mode=self.prepared.mode, encoding=self.prepared.encoding)
            if key(again.text) != wanted:
                break
            status = "exact_in_original" if self.original[byte_start:byte_end] == encoded else "found_in_extracted_text"
            return QuoteCheck(status, byte_start, byte_end, 1, "quotation confirmed at the stated range",
                              self._excerpt(byte_start, byte_end), start, start + len(wanted))
        return QuoteCheck("not_found", method="quotation not found at the stated byte range")
