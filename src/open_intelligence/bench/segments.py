"""Conservative layout segmentation of the existing, hash-checked corpus representation.

Structure labels are heuristics, never extracted facts. Text and offsets are unchanged.
Context is referenced separately; PDF byte offsets are deliberately not offered.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
import re

from open_intelligence.bench import schema, validate
from open_intelligence.research.model import ResearchError

VERSION = "layout-segments/v1"
INSTRUCTIONS = """
Die Eingabe besteht aus Segmenten desselben Dokuments. 'text' ist unveränderter
Quelltext. Alle anderen Felder sind technische, heuristische Metadaten, keine
Quellenaussagen. context_ids verweisen auf benötigten Kontext (Überschrift,
vorheriger Absatz, Tabellenkopf oder Seitenfortsetzung). Prüfe Sprecher und Rolle
selbst im Text; rate sie nicht aus dem Layout. Verknüpfe Frage und Antwort,
Tabellenzeilen mit Spaltenüberschrift, Einheit und Stichtag. Erfasse auch Vorbehalte.
Analysiere nur target_ids, Kontext dient der Deutung. Zitiere weiterhin eine
zusammenhängende Originalstelle im Feld quote mit ihrer PDF-Seite in page.
Für zusätzliche benötigte Belege hat jede Aussage ein Feld supporting_quotes:
[{"segment_id": "ID", "page": 1, "quote": "weiteres wörtliches Zitat"}].
Verwende [] wenn kein zusätzlicher Beleg nötig ist. Getrennte Belege niemals zu
 einem angeblich zusammenhängenden Zitat verbinden. Kontext allein beweist nichts.
"""


def response_schema():
    result = deepcopy(schema.ANALYSIS_SCHEMA)
    item = result["properties"]["statements"]["items"]
    item["required"].append("supporting_quotes")
    item["properties"]["supporting_quotes"] = {
        "type": "array", "items": {"type": "object", "additionalProperties": False,
        "required": ["segment_id", "page", "quote"], "properties": {
            "segment_id": {"type": "string"}, "page": {"type": "integer"}, "quote": {"type": "string"}}}}
    return result


def segment(doc):
    result, heading, previous, table, speaker = [], None, None, None, None
    for page in doc.entry["pages"]:
        body = doc.text[page["char_start"]:page["char_end"]]
        for match in re.finditer(r"\S[^\n]*(?:\n(?![ \t]*\n)[^\n]+)*", body):
            text = match.group()
            lines = text.splitlines()
            columns = sum(bool(re.search(r"\S[ \t]{2,}\S|\|", line.strip())) for line in lines)
            numbered = bool(re.match(r"(?:\d+[.)]|[a-z][.)]|[•–-])\s", text))
            kind = "table" if columns >= 2 else "list_item" if numbered else "paragraph"
            if len(text) < 180 and not re.search(r"[.!?;:]$", text.rstrip()) and columns == 0:
                kind = "heading"
            if match.start() < 10 and columns and len(lines) <= 2:
                kind = "page_header"
            if not result and kind == "heading":
                kind = "title"
            start, end = page["char_start"] + match.start(), page["char_start"] + match.end()
            sid = sha256(f"{VERSION}:{doc.doc_id}:{doc.entry['text_sha256']}:{start}:{end}".encode()).hexdigest()[:24]
            refs = list(dict.fromkeys(x for x in (heading, speaker, previous, table if kind == "table" else None) if x))
            result.append({"id": sid, "doc_id": doc.doc_id, "type": kind, "text": text,
                           "page": page["number"], "char_start": start, "char_end": end,
                           "byte_start": doc.byte_offset(start), "byte_end": doc.byte_offset(end),
                           "text_sha256": doc.entry["text_sha256"], "pdf_sha256": doc.entry["pdf_sha256"],
                           "representation": "poppler-layout-pages/v1", "context_ids": refs,
                           "structure_status": "heuristic", "producer": VERSION})
            if kind in ("heading", "title"):
                heading, table = sid, None
            if kind == "table":
                table = sid
            if re.match(r"(?:Vorbemerkung|Statement|Stellungnahme|Erklärung) (?:der|des|von) ", text):
                speaker = sid
            if kind != "page_header":
                previous = sid
    return result


def render(items, targets):
    return json.dumps({"target_ids": [s["id"] for s in targets], "segments": [
        {k: s[k] for k in ("id", "doc_id", "type", "page", "context_ids", "text")} for s in items]}, ensure_ascii=False)


def batches(items, budget, *, allow_oversized=False, size=None):
    """Bound actual serialized input, including explicitly supplied context; never truncate.
    ``allow_oversized``: a single unit (with its context) larger than ``budget`` becomes a group
    of its own instead of an error (still nothing is cut). ``size(material, targets)`` replaces
    the default measure (length of ``render``)."""
    groups, pending = [], []
    measure = size or (lambda material, targets: len(render(material, targets)))

    def material(targets):
        ids = {s["id"] for s in targets}
        ids.update(i for s in targets for i in s["context_ids"])
        return [s for s in items if s["id"] in ids]

    units = []
    for item in items:
        if units and (units[-1][-1]["type"] in ("heading", "title", "page_header") or
                      (units[-1][-1]["type"] == "list_item" and
                       units[-1][-1]["text"].rstrip().endswith("?") and item["type"] != "list_item")):
            units[-1].append(item)
        else:
            units.append([item])
    for unit in units:
        candidate = pending + unit
        if pending and measure(material(candidate), candidate) > budget:
            groups.append((material(pending), pending))
            pending = []
        pending.extend(unit)
        if measure(material(pending), pending) > budget:
            if allow_oversized:
                groups.append((material(pending), pending))
                pending = []
                continue
            raise ResearchError("too_large", f"segment group {unit[0]['id']} plus context exceeds {budget} characters; nothing cut")
    if pending:
        groups.append((material(pending), pending))
    return groups


def normalize(raw):
    result = schema.normalize_analysis(raw)
    # Match by normalization order, including dropped malformed items and duplicate IDs.
    originals = [s for s in schema._list(raw.get("statements"))
                 if isinstance(s, dict) and schema._text(s.get("text") or s.get("statement"))] if isinstance(raw, dict) else []
    for item, original in zip(result["statements"], originals):
        item["supporting_quotes"] = [{"segment_id": schema._text(q.get("segment_id"), 100),
            "page": q.get("page"), "quote": schema._quote(q.get("quote"))}
            for q in schema._list(original.get("supporting_quotes"))[:16] if isinstance(q, dict)]
    return result


def attach_evidence(output, corpus, doc, items, supplied_by_part):
    lookup = {s["id"]: s for s in items}
    for statement in output["statements"]:
        supplied = supplied_by_part.get(statement["part"], set())
        ev = statement["evidence"]
        statement["segment_ids"] = [s["id"] for s in items if ev.get("char_start") is not None
            and s["char_start"] < ev["char_end"] and ev["char_start"] < s["char_end"]]
        ev["in_context"] = bool(statement["segment_ids"]) and all(
            sid in supplied for sid in statement["segment_ids"])
        statement["independent_corroboration"] = "not_assessed"
        for quote in statement.get("supporting_quotes", []):
            evidence = validate.check_quote(corpus, doc.doc_id, quote["quote"], quote["page"])
            s = lookup.get(quote["segment_id"])
            associated = bool(s and s["id"] in supplied and evidence.get("char_start") is not None
                and s["char_start"] <= evidence["char_start"] < evidence["char_end"] <= s["char_end"])
            quote["evidence"] = {**evidence, "segment_association_valid": associated,
                                 "valid": evidence["valid"] and associated}
