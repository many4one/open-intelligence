"""One output format for every model: whole-document analysis and question answering.

``ANALYSIS_SCHEMA`` and ``ANSWER_SCHEMA`` are JSON Schemas. They are given to runtimes that
support schema-constrained output (Ollama ``format``) and describe the format in the prompts.
``normalize_*`` turns whatever a model returned into the same structure: unknown values become
``other``/``unknown``, malformed items are dropped and counted, nothing is invented.

Byte offsets are not asked from the model: ``validate`` resolves them from the quotation.
"""

from __future__ import annotations

from open_intelligence.research.verify import page_number

ANALYSIS_FORMAT = "open-intelligence/bench-analysis/v1"
ANSWER_FORMAT = "open-intelligence/bench-answer/v1"
CATEGORIES = ("reported_figure", "event", "finding", "legal_measure", "procedure", "assessment", "claim",
              "limitation", "other")
SPEAKERS = ("government", "questioners", "motion", "committee", "court", "third_party", "author", "unknown")
UNCERTAINTY = ("none", "estimate", "hedged", "disputed", "contradiction", "unclear")
ENTITY_TYPES = ("person", "company", "authority", "organization", "court", "location", "law", "other")
MAX_TEXT, MAX_QUOTE, MAX_ITEMS = 1200, 1000, 400

_STRING = {"type": "string"}
_NUMBER = {"type": "object", "additionalProperties": False, "required": ["value", "unit", "meaning"],
           "properties": {"value": _STRING, "unit": _STRING, "meaning": _STRING}}
_ENTITY_REF = {"type": "object", "additionalProperties": False, "required": ["name", "type"],
               "properties": {"name": _STRING, "type": {"type": "string", "enum": list(ENTITY_TYPES)}}}


def _statement(with_doc: bool) -> dict:
    properties = {
        "id": _STRING, "text": _STRING, "category": {"type": "string", "enum": list(CATEGORIES)},
        "speaker": {"type": "string", "enum": list(SPEAKERS)},
        "entities": {"type": "array", "items": _ENTITY_REF},
        "numbers": {"type": "array", "items": _NUMBER},
        "dates": {"type": "array", "items": _STRING},
        "page": {"type": "integer"}, "quote": _STRING,
        "uncertainty": {"type": "string", "enum": list(UNCERTAINTY)},
        "uncertainty_note": _STRING}
    required = ["id", "text", "category", "speaker", "entities", "numbers", "dates", "page", "quote", "uncertainty",
                "uncertainty_note"]
    if with_doc:
        properties["doc_id"] = _STRING
        required.append("doc_id")
    return {"type": "object", "additionalProperties": False, "required": required, "properties": properties}


ANALYSIS_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema", "title": ANALYSIS_FORMAT, "type": "object",
    "additionalProperties": False, "required": ["summary", "statements", "entities", "relations", "contradictions"],
    "properties": {
        "summary": _STRING,
        "statements": {"type": "array", "items": _statement(False)},
        "entities": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["name", "type", "role", "page", "quote"],
            "properties": {"name": _STRING, "type": {"type": "string", "enum": list(ENTITY_TYPES)}, "role": _STRING,
                           "page": {"type": "integer"}, "quote": _STRING}}},
        "relations": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["subject", "predicate", "object", "page", "quote"],
            "properties": {"subject": _STRING, "predicate": _STRING, "object": _STRING, "page": {"type": "integer"},
                           "quote": _STRING}}},
        "contradictions": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["description", "statement_ids"],
            "properties": {"description": _STRING, "statement_ids": {"type": "array", "items": _STRING}}}}}}

ANSWER_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema", "title": ANSWER_FORMAT, "type": "object",
    "additionalProperties": False, "required": ["answer", "answerable", "statements", "gaps"],
    "properties": {"answer": _STRING, "answerable": {"type": "string", "enum": ["yes", "partly", "no"]},
                   "statements": {"type": "array", "items": _statement(True)}, "gaps": _STRING}}


def _text(value, limit=MAX_TEXT) -> str:
    if value is None or isinstance(value, (dict, list)):
        return ""
    return " ".join(str(value).split())[:limit]


def _choice(value, allowed, default):
    value = _text(value, 40).lower().replace(" ", "_")
    return value if value in allowed else default


def _quote(value) -> str:
    return value.strip()[:MAX_QUOTE] if isinstance(value, str) else ""


def _list(value) -> list:
    return value[:MAX_ITEMS] if isinstance(value, list) else []


def _statement_item(raw, number: int, problems: list, *, with_doc: bool) -> dict | None:
    if not isinstance(raw, dict) or not _text(raw.get("text") or raw.get("statement")):
        problems.append(f"statement {number}: not an object with text")
        return None
    numbers = [{"value": _text(n.get("value"), 80), "unit": _text(n.get("unit"), 40), "meaning": _text(n.get("meaning"), 300)}
               for n in _list(raw.get("numbers")) if isinstance(n, dict) and _text(n.get("value"), 80)]
    entities = [{"name": _text(e.get("name"), 200), "type": _choice(e.get("type"), ENTITY_TYPES, "other")}
                for e in _list(raw.get("entities")) if isinstance(e, dict) and _text(e.get("name"), 200)]
    item = {"id": _text(raw.get("id"), 20) or f"A{number}", "text": _text(raw.get("text") or raw.get("statement")),
            "category": _choice(raw.get("category"), CATEGORIES, "other"),
            "speaker": _choice(raw.get("speaker"), SPEAKERS, "unknown"), "entities": entities, "numbers": numbers,
            "dates": [_text(d, 60) for d in _list(raw.get("dates")) if _text(d, 60)],
            "page": page_number(raw.get("page")), "quote": _quote(raw.get("quote")),
            "uncertainty": _choice(raw.get("uncertainty"), UNCERTAINTY, "unclear"),
            "uncertainty_note": _text(raw.get("uncertainty_note"), 400)}
    for name in ("byte_start", "byte_end"):          # only if a model volunteers them; never trusted
        if type(raw.get(name)) is int:
            item[name] = raw[name]
    if with_doc:
        item["doc_id"] = _text(raw.get("doc_id"), 40)
    if not item["quote"]:
        problems.append(f"statement {item['id']}: no quotation")
    return item


def _unique_ids(statements: list[dict], problems: list):
    seen = set()
    for index, item in enumerate(statements, 1):
        if item["id"] in seen:
            problems.append(f"duplicate statement id {item['id']}")
            item["id"] = f"{item['id']}-{index}"
        seen.add(item["id"])


def normalize_analysis(data) -> dict:
    problems: list[str] = []
    if not isinstance(data, dict):
        return {"format": ANALYSIS_FORMAT, "summary": "", "statements": [], "entities": [], "relations": [],
                "contradictions": [], "schema_problems": ["reply is not a JSON object"]}
    for key in ANALYSIS_SCHEMA["required"]:
        if key not in data:
            problems.append(f"missing key {key}")
    statements = [s for i, raw in enumerate(_list(data.get("statements")), 1)
                  if (s := _statement_item(raw, i, problems, with_doc=False))]
    _unique_ids(statements, problems)
    entities = [{"name": _text(e.get("name"), 200), "type": _choice(e.get("type"), ENTITY_TYPES, "other"),
                 "role": _text(e.get("role"), 300), "page": page_number(e.get("page")), "quote": _quote(e.get("quote"))}
                for e in _list(data.get("entities")) if isinstance(e, dict) and _text(e.get("name"), 200)]
    relations = [{"subject": _text(r.get("subject"), 200), "predicate": _text(r.get("predicate"), 200),
                  "object": _text(r.get("object"), 200), "page": page_number(r.get("page")), "quote": _quote(r.get("quote"))}
                 for r in _list(data.get("relations")) if isinstance(r, dict)
                 and _text(r.get("subject")) and _text(r.get("predicate")) and _text(r.get("object"))]
    known = {s["id"] for s in statements}
    contradictions = [{"description": _text(c.get("description")),
                       "statement_ids": [i for i in (_text(x, 20) for x in _list(c.get("statement_ids"))) if i in known]}
                      for c in _list(data.get("contradictions")) if isinstance(c, dict) and _text(c.get("description"))]
    return {"format": ANALYSIS_FORMAT, "summary": _text(data.get("summary"), 6000), "statements": statements,
            "entities": entities, "relations": relations, "contradictions": contradictions, "schema_problems": problems}


def normalize_answer(data) -> dict:
    problems: list[str] = []
    if not isinstance(data, dict):
        return {"format": ANSWER_FORMAT, "answer": "", "answerable": "no", "statements": [], "gaps": "",
                "schema_problems": ["reply is not a JSON object"]}
    for key in ANSWER_SCHEMA["required"]:
        if key not in data:
            problems.append(f"missing key {key}")
    statements = [s for i, raw in enumerate(_list(data.get("statements")), 1)
                  if (s := _statement_item(raw, i, problems, with_doc=True))]
    _unique_ids(statements, problems)
    return {"format": ANSWER_FORMAT, "answer": _text(data.get("answer"), 8000),
            "answerable": _choice(data.get("answerable"), ("yes", "partly", "no"), "partly"),
            "statements": statements, "gaps": _text(data.get("gaps"), 2000), "schema_problems": problems}
