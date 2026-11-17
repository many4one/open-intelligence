"""Experimental method ``analysis-lines``: the model points at numbered lines; the code cuts the evidence.

Each non-empty line of the stored, hash-checked text representation gets an id ``L1``, ``L2`` ...
in reading order. The ids depend only on this module's ``VERSION`` and the text (whose SHA-256
is checked when the corpus is loaded), so the same text always gives the same ids; every id
maps to exact character and UTF-8 byte offsets and a page. Leading and trailing whitespace of
a line is not part of it. A line longer than ``MAX_LINE_CHARS`` is split at whitespace into
several ids (none of the corpus texts has such a line; continuous text from other sources would).

The model never writes a quotation or a page. It names line ranges (``{"from": "L12", "to":
"L14"}``); the code checks every range and cuts the evidence from the stored text:

- a range is valid only if both ids exist, ``from`` is not after ``to`` and it spans at most
  ``MAX_RANGE_LINES`` lines; at most ``MAX_RANGES`` ranges per item are read;
- a range that crosses a page break becomes one piece per page (never a joined quotation);
- every piece is the exact slice ``text[char_start:char_end]``; it is checked again against the
  UTF-8 bytes of the text file and with the unchanged quotation checker (``validate.check_quote``);
- an item with any invalid range is rejected as a whole (``invalid_line_reference``) and every
  invalid range is counted with its reason. Nothing is repaired or guessed.

The evidence is exact by construction. That shows only that these lines are in the source;
whether they support the statement (semantic support) stays ``not_assessed``, and so does
independent corroboration. The summary stays free model text and is marked unchecked.

For the unchanged scoring in ``metrics`` the statement keeps the fields of the other methods:
``quote`` and ``evidence`` describe the first piece; all pieces are in ``evidence_pieces``.
"""

from __future__ import annotations

from collections import Counter
from hashlib import sha256
import re

from open_intelligence.bench import schema, validate

VERSION = "text-lines/v1"
MAX_LINE_CHARS = 300
MAX_RANGE_LINES = 8
MAX_RANGES = 4
REASONS = ("malformed", "unknown_line", "reversed", "too_many_lines", "too_many_ranges")
_LINE_ID = re.compile(r"L(\d+)")
SUMMARY_STATUS = "free_model_text_not_checked"


def _split_long(start: int, text: str) -> list[tuple[int, int]]:
    """(start, end) character ranges of at most MAX_LINE_CHARS, cut at whitespace when possible."""
    parts, offset = [], 0
    while len(text) - offset > MAX_LINE_CHARS:
        cut = text.rfind(" ", offset + MAX_LINE_CHARS // 2, offset + MAX_LINE_CHARS)
        cut = cut if cut > offset else offset + MAX_LINE_CHARS
        piece = text[offset:cut].rstrip()
        parts.append((start + offset, start + offset + len(piece)))
        offset = cut
        while offset < len(text) and text[offset].isspace():
            offset += 1
    parts.append((start + offset, start + len(text)))
    return parts


def lines(doc) -> list[dict]:
    """All line ids of ``doc`` with exact positions. Deterministic for a given text."""
    result = []
    for page in doc.entry["pages"]:
        body = doc.text[page["char_start"]:page["char_end"]]
        for match in re.finditer(r"[^\n]+", body):
            raw = match.group()
            stripped = raw.strip()
            if not stripped:
                continue
            start = page["char_start"] + match.start() + (len(raw) - len(raw.lstrip()))
            for char_start, char_end in _split_long(start, stripped):
                number = len(result) + 1
                uid = sha256(f"{VERSION}:{doc.doc_id}:{doc.entry['text_sha256']}:{char_start}:{char_end}"
                             .encode()).hexdigest()[:16]
                result.append({"id": f"L{number}", "number": number, "uid": uid, "page": page["number"],
                               "char_start": char_start, "char_end": char_end,
                               "byte_start": doc.byte_offset(char_start), "byte_end": doc.byte_offset(char_end)})
    return result


def render(doc, items: list[dict]) -> str:
    """Document text for the prompt: page markers and ``L17| text`` per line.

    The layout of ``analysis-full`` is kept: blank lines stay blank (without id) and a line's
    indentation is shown after the id, so table columns and paragraphs look the same. The
    indentation is not part of the line and never part of a cut quotation."""
    by_start = {line["char_start"]: line for line in items}
    out = []
    for page in doc.entry["pages"]:
        out.append(f"=== Dokument {doc.doc_id} | PDF-Seite {page['number']} ===")
        body = doc.text[page["char_start"]:page["char_end"]]
        for match in re.finditer(r"[^\n]*", body):
            if match.start() > 0 and body[match.start() - 1] != "\n":
                continue                          # empty match right after a line
            raw, start = match.group(), page["char_start"] + match.start()
            if not raw.strip():
                out.append("")
                continue
            indent = len(raw) - len(raw.lstrip())
            position = start + indent
            first = True
            while position in by_start:
                line = by_start[position]
                out.append(f"{line['id']}| {raw[:indent] if first else ''}"
                           f"{doc.text[line['char_start']:line['char_end']]}")
                first = False
                nxt = items[line["number"]] if line["number"] < len(items) else None
                if nxt is None or nxt["char_start"] >= start + len(raw):
                    break
                position = nxt["char_start"]
        while out and out[-1] == "":
            out.pop()
    return "\n".join(out) + "\n"


def describe(doc, items: list[dict]) -> dict:
    """Line table for the run record (positions, no text: the text is in the hash-checked corpus)."""
    return {"version": VERSION, "doc_id": doc.doc_id, "text_sha256": doc.entry["text_sha256"],
            "pdf_sha256": doc.entry["pdf_sha256"], "lines": len(items), "max_line_chars": MAX_LINE_CHARS,
            "max_range_lines": MAX_RANGE_LINES, "max_ranges": MAX_RANGES,
            "table": [{k: line[k] for k in ("id", "uid", "page", "char_start", "char_end", "byte_start", "byte_end")}
                      for line in items]}


_RANGE = {"type": "object", "additionalProperties": False, "required": ["from", "to"],
          "properties": {"from": {"type": "string"}, "to": {"type": "string"}}}
_RANGES = {"type": "array", "items": _RANGE}


def response_schema() -> dict:
    """Same content fields as ``schema.ANALYSIS_SCHEMA``; ``quote``/``page`` replaced by
    ``evidence_lines``, which comes first in every item; ``summary`` comes last."""
    base = schema._statement(False)["properties"]
    statement = {"evidence_lines": _RANGES, **{k: v for k, v in base.items() if k not in ("page", "quote")}}
    entity = {"name": {"type": "string"}, "type": {"type": "string", "enum": list(schema.ENTITY_TYPES)},
              "role": {"type": "string"}, "evidence_lines": _RANGES}
    relation = {"subject": {"type": "string"}, "predicate": {"type": "string"}, "object": {"type": "string"},
                "evidence_lines": _RANGES}
    contradiction = schema.ANALYSIS_SCHEMA["properties"]["contradictions"]

    def obj(properties):
        return {"type": "object", "additionalProperties": False, "required": list(properties), "properties": properties}
    return {"$schema": "https://json-schema.org/draft/2020-12/schema", "title": "open-intelligence/bench-analysis-lines/v1",
            "type": "object", "additionalProperties": False,
            "required": ["statements", "entities", "relations", "contradictions", "summary"],
            "properties": {"statements": {"type": "array", "items": obj(statement)},
                           "entities": {"type": "array", "items": obj(entity)},
                           "relations": {"type": "array", "items": obj(relation)},
                           "contradictions": contradiction, "summary": {"type": "string"}}}


def _ranges(value) -> list:
    return value if isinstance(value, list) else []


def normalize(data) -> dict:
    """Like ``schema.normalize_analysis``; keeps the raw ``evidence_lines`` of every item."""
    problems: list[str] = []
    if not isinstance(data, dict):
        return {"format": schema.ANALYSIS_FORMAT, "summary": "", "statements": [], "entities": [], "relations": [],
                "contradictions": [], "schema_problems": ["reply is not a JSON object"]}
    for key in ("statements", "entities", "relations", "contradictions", "summary"):
        if key not in data:
            problems.append(f"missing key {key}")
    statements = []
    for index, raw in enumerate(schema._list(data.get("statements")), 1):
        ignored: list[str] = []      # "no quotation" does not apply: the code makes the quotation
        item = schema._statement_item(raw, index, ignored, with_doc=False)
        if item is None:
            problems.append(f"statement {index}: not an object with text")
            continue
        item["evidence_lines"] = _ranges(raw.get("evidence_lines"))
        statements.append(item)
    schema._unique_ids(statements, problems)
    entities = [{"name": schema._text(e.get("name"), 200), "type": schema._choice(e.get("type"), schema.ENTITY_TYPES, "other"),
                 "role": schema._text(e.get("role"), 300), "page": None, "quote": "",
                 "evidence_lines": _ranges(e.get("evidence_lines"))}
                for e in schema._list(data.get("entities")) if isinstance(e, dict) and schema._text(e.get("name"), 200)]
    relations = [{"subject": schema._text(r.get("subject"), 200), "predicate": schema._text(r.get("predicate"), 200),
                  "object": schema._text(r.get("object"), 200), "page": None, "quote": "",
                  "evidence_lines": _ranges(r.get("evidence_lines"))}
                 for r in schema._list(data.get("relations")) if isinstance(r, dict) and schema._text(r.get("subject"))
                 and schema._text(r.get("predicate")) and schema._text(r.get("object"))]
    known = {s["id"] for s in statements}
    contradictions = [{"description": schema._text(c.get("description")),
                       "statement_ids": [i for i in (schema._text(x, 20) for x in schema._list(c.get("statement_ids"))) if i in known]}
                      for c in schema._list(data.get("contradictions")) if isinstance(c, dict) and schema._text(c.get("description"))]
    return {"format": schema.ANALYSIS_FORMAT, "summary": schema._text(data.get("summary"), 6000),
            "summary_status": SUMMARY_STATUS, "statements": statements, "entities": entities, "relations": relations,
            "contradictions": contradictions, "schema_problems": problems}


def _line_number(value) -> int | None:
    if not isinstance(value, str):
        return None
    match = _LINE_ID.fullmatch(value.strip())
    return int(match.group(1)) if match else None


def check_range(raw, items: list[dict], allowed: set[int] | None = None) -> dict:
    """One range: ``{"from", "to", "valid", "reason", "lines": [first, last] (1-based)}``.
    ``allowed``: line numbers the model was shown; a range touching any other line is
    ``not_supplied`` (used by ``analysis-sections``; ``analysis-lines`` shows every line)."""
    result = {"from": raw.get("from") if isinstance(raw, dict) else None,
              "to": raw.get("to") if isinstance(raw, dict) else None, "valid": False, "reason": None, "lines": None}
    first, last = _line_number(result["from"]), _line_number(result["to"])
    if not isinstance(raw, dict) or first is None or last is None:
        return {**result, "reason": "malformed"}
    if not (1 <= first <= len(items) and 1 <= last <= len(items)):
        return {**result, "reason": "unknown_line"}
    if first > last:
        return {**result, "reason": "reversed"}
    if last - first + 1 > MAX_RANGE_LINES:
        return {**result, "reason": "too_many_lines"}
    if allowed is not None and not all(n in allowed for n in range(first, last + 1)):
        return {**result, "reason": "not_supplied"}
    return {**result, "valid": True, "lines": [first, last]}


def pieces(doc, items: list[dict], first: int, last: int) -> list[dict]:
    """The evidence of lines first..last (1-based): one exact slice per page."""
    chosen = items[first - 1:last]
    out = []
    for line in chosen:
        if out and out[-1]["page"] == line["page"]:
            out[-1]["char_end"], out[-1]["line_to"] = line["char_end"], line["id"]
        else:
            out.append({"page": line["page"], "char_start": line["char_start"], "char_end": line["char_end"],
                        "line_from": line["id"], "line_to": line["id"]})
    encoded = doc.text.encode("utf-8")
    for piece in out:
        piece["text"] = doc.text[piece["char_start"]:piece["char_end"]]
        piece["byte_start"], piece["byte_end"] = doc.byte_offset(piece["char_start"]), doc.byte_offset(piece["char_end"])
        piece["bytes_identical"] = encoded[piece["byte_start"]:piece["byte_end"]] == piece["text"].encode("utf-8")
        piece["page_matches_position"] = (doc.page_of_char(piece["char_start"]) == piece["page"]
                                          == doc.page_of_char(piece["char_end"] - 1))
    return out


def attach(item: dict, corpus, doc, items: list[dict], allowed: set[int] | None = None) -> dict:
    """Resolve ``item["evidence_lines"]`` in place; returns the range checks."""
    raw = item.get("evidence_lines") or []
    checks = [check_range(r, items, allowed) for r in raw[:MAX_RANGES]]
    checks += [{"from": r.get("from") if isinstance(r, dict) else None, "to": r.get("to") if isinstance(r, dict) else None,
                "valid": False, "reason": "too_many_ranges", "lines": None} for r in raw[MAX_RANGES:]]
    item["line_checks"] = checks
    accepted = bool(checks) and all(c["valid"] for c in checks)
    evidence_pieces = [p for c in checks if c["valid"] for p in pieces(doc, items, *c["lines"])] if accepted else []
    for piece in evidence_pieces:
        recheck = validate.check_quote(corpus, doc.doc_id, piece["text"], piece["page"])
        # ``status`` exact = the unchanged checker finds the text verbatim on the stated page.
        # Its offset resolution drops hyphens at the edges of a match, so ``resolver_verbatim``
        # and ``same_position`` can be False for an exact piece that ends in a line-end hyphen.
        piece["independent_check"] = {"status": recheck["status"], "resolver_verbatim": recheck.get("verbatim"),
                                      "same_position": (recheck["char_start"], recheck["char_end"])
                                      == (piece["char_start"], piece["char_end"]),
                                      "occurrences": recheck["occurrences"]}
    item["evidence_pieces"] = evidence_pieces
    base = {"doc_id": doc.doc_id, "stated_page": None, "text_sha256": doc.entry["text_sha256"],
            "pdf_sha256": doc.entry["pdf_sha256"], "representation": corpus.manifest["representation"],
            "evidence_source": "code cut from line ids", "line_method": VERSION}
    if not evidence_pieces:
        item["quote"], item["page"] = "", None
        item["evidence"] = {**base, "valid": False, "status": "no_line_reference" if not checks else "invalid_line_reference",
                            "found_page": None, "occurrences": 0, "page_break": False, "char_start": None,
                            "char_end": None, "byte_start": None, "byte_end": None, "pages": [], "offset_status": "none"}
    else:
        first = evidence_pieces[0]
        exact = all(p["bytes_identical"] and p["page_matches_position"] for p in evidence_pieces)
        item["quote"], item["page"] = first["text"], first["page"]
        item["evidence"] = {**base, "valid": exact, "status": "exact" if exact else "internal_error",
                            "found_page": first["page"], "occurrences": first["independent_check"]["occurrences"],
                            "page_break": len({p["page"] for p in evidence_pieces}) > 1,
                            "char_start": first["char_start"], "char_end": first["char_end"],
                            "byte_start": first["byte_start"], "byte_end": first["byte_end"],
                            "pages": sorted({p["page"] for p in evidence_pieces}), "offset_status": "from_line_ids",
                            "verbatim": exact, "pieces": len(evidence_pieces), "in_context": True}
    item["semantic_support"] = "not_assessed"
    item["independent_corroboration"] = "not_assessed"
    return {"ranges": len(checks), "valid": sum(c["valid"] for c in checks)}


def validate_output(output: dict, corpus, doc, items: list[dict]) -> dict:
    """Resolve every item; counts of accepted items and of invalid ranges by reason."""
    counts = {"items": 0, "accepted": 0, "rejected": 0, "no_reference": 0, "ranges": 0, "ranges_valid": 0,
              "invalid_ranges": dict.fromkeys(REASONS, 0), "pieces": 0, "pieces_exact": 0,
              "pieces_independently_exact": 0, "by_kind": {}}
    for kind in ("statements", "entities", "relations"):
        kind_counts = Counter()
        for item in output.get(kind) or []:
            attach(item, corpus, doc, items)
            counts["items"] += 1
            kind_counts["items"] += 1
            state = ("accepted" if item["evidence"]["valid"] else
                     "no_reference" if item["evidence"]["status"] == "no_line_reference" else "rejected")
            counts[state] += 1
            kind_counts[state] += 1
            for check in item["line_checks"]:
                counts["ranges"] += 1
                counts["ranges_valid"] += check["valid"]
                if not check["valid"]:
                    counts["invalid_ranges"][check["reason"]] += 1
            for piece in item["evidence_pieces"]:
                counts["pieces"] += 1
                counts["pieces_exact"] += piece["bytes_identical"] and piece["page_matches_position"]
                counts["pieces_independently_exact"] += piece["independent_check"]["status"] == "exact"
        counts["by_kind"][kind] = dict(kind_counts)
    counts["valid"] = counts["accepted"]          # the key ``bench run`` and ``bench show`` print
    return counts
