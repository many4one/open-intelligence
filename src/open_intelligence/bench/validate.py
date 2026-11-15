"""Check every quotation of a model output against the corpus text and resolve it to byte offsets.

Two independent steps, both deterministic:

1. ``research.verify.locate`` decides whether the quotation stands on the stated page
   (``exact``, ``normalized``, ``loose``), on another page (``wrong_page``) or nowhere
   (``not_found``, ``too_short``). Only the first three count as verified.
2. The position is resolved in the corpus text: the quotation and the text are compared with
   all whitespace and hyphens removed, through an index map, so the match leads back to exact
   character and byte offsets of the versioned text file. A quotation that crosses a page break
   and was matched only after removing running headers has no contiguous range; it stays
   verified by step 1 and gets ``offset_status: not_contiguous``.

A quotation that is not verified is never given a location. If the model names a document the
quotation is not in, the other documents are searched and the result is ``wrong_document``:
reported, never accepted. Offsets a model claims are compared with the resolved ones and never
trusted.
"""

from __future__ import annotations

from open_intelligence.ai.document import EQUIVALENT
from open_intelligence.bench.corpus import Corpus, CorpusDocument
from open_intelligence.research.verify import MIN_QUOTE_CHARS, locate, loose, page_number

VERIFIED = ("exact", "normalized", "loose")


def _dropped(char: str) -> bool:
    return char.isspace() or char in "-­" or "‐" <= char <= "―"


def loose_map(text: str) -> tuple[str, list[int]]:
    """``research.verify.loose`` of ``text`` plus, for each kept character, its index in ``text``."""
    kept, index = [], []
    for i, char in enumerate(text.translate(EQUIVALENT)):
        if not _dropped(char):
            kept.append(char)
            index.append(i)
    return "".join(kept), index


_MAPS: dict[str, tuple[str, list[int]]] = {}


def _document_map(doc: CorpusDocument) -> tuple[str, list[int]]:
    key = doc.entry["text_sha256"]
    if key not in _MAPS:
        _MAPS[key] = loose_map(doc.text)
    return _MAPS[key]


def find_spans(doc: CorpusDocument, quote: str) -> list[tuple[int, int]]:
    """All character ranges of ``doc.text`` that equal ``quote`` up to whitespace and hyphens."""
    wanted = loose(quote or "")
    if len(wanted) < MIN_QUOTE_CHARS:
        return []
    text, index = _document_map(doc)
    spans, start = [], text.find(wanted)
    while start >= 0:
        spans.append((index[start], index[start + len(wanted) - 1] + 1))
        start = text.find(wanted, start + 1)
    return spans


def check_quote(corpus: Corpus, doc_id, quote, stated_page) -> dict:
    """Evidence record of one quotation. ``valid`` is True only for a verified quotation."""
    quote = quote.strip() if isinstance(quote, str) else ""
    page = page_number(stated_page)
    result = {"valid": False, "status": "not_found", "doc_id": doc_id, "stated_page": page, "found_page": None,
              "occurrences": 0, "page_break": False, "char_start": None, "char_end": None, "byte_start": None,
              "byte_end": None, "pages": [], "offset_status": "none", "text_sha256": None, "pdf_sha256": None,
              "representation": corpus.manifest["representation"]}
    doc = corpus.get(doc_id) if isinstance(doc_id, str) else None
    if not quote:
        return {**result, "status": "no_quote"}
    if doc is None:
        elsewhere = [d.doc_id for d in corpus.documents if find_spans(d, quote)]
        return {**result, "status": "wrong_document" if elsewhere else "unknown_document", "found_in": elsewhere}
    found = locate(quote, doc.pages, page)
    result.update(status=found.status, found_page=found.found_page, occurrences=found.occurrences,
                  page_break=found.page_break, text_sha256=doc.entry["text_sha256"], pdf_sha256=doc.entry["pdf_sha256"])
    if found.status == "not_found":
        elsewhere = [d.doc_id for d in corpus.documents if d is not doc and find_spans(d, quote)]
        if elsewhere:
            return {**result, "status": "wrong_document", "found_in": elsewhere}
        return result
    if found.status not in VERIFIED:
        return result
    result["valid"] = True
    spans = find_spans(doc, quote)
    chosen = next((s for s in spans if doc.page_of_char(s[0]) == found.found_page), spans[0] if spans else None)
    if chosen is None:
        return {**result, "offset_status": "not_contiguous"}
    start, end = chosen
    result.update(char_start=start, char_end=end, byte_start=doc.byte_offset(start), byte_end=doc.byte_offset(end),
                  pages=sorted({doc.page_of_char(start), doc.page_of_char(end - 1)}),
                  offset_status="resolved" if len(spans) == 1 else "resolved_first_of_several",
                  verbatim=doc.text[start:end] == quote)
    return result


def check_claimed_offsets(evidence: dict, claimed_start, claimed_end) -> str:
    """Compare offsets a model stated with the resolved ones (models cannot count bytes reliably)."""
    if type(claimed_start) is not int or type(claimed_end) is not int:
        return "not_stated"
    if evidence.get("byte_start") is None:
        return "unresolvable"
    return "match" if (claimed_start, claimed_end) == (evidence["byte_start"], evidence["byte_end"]) else "mismatch"


def validate_output(output: dict, corpus: Corpus, *, default_doc: str | None = None,
                    context: list[dict] | None = None) -> dict:
    """Attach an ``evidence`` record to every statement, entity and relation of a normalized
    output (in place) and return the counts. ``context`` is the list of character ranges that
    were given to the model (``{"doc_id", "char_start", "char_end"}``); a verified quotation
    outside it is marked ``in_context: False`` (the text exists, but the model was not shown it)."""
    counts = {"items": 0, "valid": 0, "exact": 0, "normalized": 0, "loose": 0, "wrong_page": 0, "not_found": 0,
              "too_short": 0, "no_quote": 0, "wrong_document": 0, "unknown_document": 0, "offsets_resolved": 0,
              "ambiguous": 0, "outside_context": 0}
    for kind in ("statements", "entities", "relations"):
        for item in output.get(kind) or []:
            doc_id = item.get("doc_id") or default_doc
            evidence = check_quote(corpus, doc_id, item.get("quote"), item.get("page"))
            evidence["claimed_offsets"] = check_claimed_offsets(evidence, item.get("byte_start"), item.get("byte_end"))
            if evidence["valid"] and context is not None and evidence["char_start"] is not None:
                evidence["in_context"] = any(c["doc_id"] == doc_id and c["char_start"] <= evidence["char_start"]
                                             and evidence["char_end"] <= c["char_end"] for c in context)
                counts["outside_context"] += not evidence["in_context"]
            item["evidence"] = evidence
            item["semantic_support"] = "not_assessed"
            counts["items"] += 1
            counts[evidence["status"]] = counts.get(evidence["status"], 0) + 1
            counts["valid"] += evidence["valid"]
            counts["offsets_resolved"] += evidence["byte_start"] is not None
            counts["ambiguous"] += evidence["valid"] and evidence["occurrences"] > 1
    return counts
