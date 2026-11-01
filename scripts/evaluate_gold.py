"""Gold-standard evaluation of the document pipeline: source rendition, extraction,
chunking, context, speaker cues and retrieval ranks, measured against independently
labelled evidence spans (``eval/gold/v1``). The pipeline itself is not changed.

    python scripts/evaluate_gold.py validate --gold eval/gold/v1
    python scripts/evaluate_gold.py verify-pdfs --store EVAL_STORE --gold eval/gold/v1 --out DIR
    python scripts/evaluate_gold.py measure --store CORPUS_COPY --gold eval/gold/v1 \
        --rankings RANKINGS.json [--rankings ...] [--verification DIR/verification.jsonl] --out DIR
    python scripts/evaluate_gold.py check-report --gold eval/gold/v1 --dir DIR

- ``verify-pdfs`` looks up each official PDF (``drucksache-pdf``, acquired with
  ``open-intelligence dip acquire --number ...``) in a separate evaluation store, checks
  DIP's reported MD5, extracts the text layer with poppler ``pdftotext`` (independent of
  the pipeline's PDF engine) and locates every span. Unconfirmed spans are marked
  ``unverified`` and never corrected.
- ``measure`` re-runs the existing extraction and chunking on the DIP text originals,
  compares them with the stored chunks, and follows every span through the stages; the
  retrieval ranks come from ``scripts/compare_search.py`` output for the gold questions.
- Matching is a fixed ladder: L0 exact, L1 whitespace and quote/dash variants
  (``ai.evidence.key``), L2 additionally line-break hyphenation, L3 additionally running
  headers and page numbers at page breaks (spans may cross pages). Nothing else is
  repaired; page footers and other text are never removed. The PDF is read twice:
  in reading order, and, for spans not found there, with ``pdftotext -layout`` (lines as
  printed: table rows, hyphens at line ends); a span found only there is marked
  ``text_layer: layout``.
- Page headers and footers (owner decision 2026-10-30, docs/gold-pdf-verification.md): every
  result also gets a ``match_class``, counted apart from ``status``. A span the ladder does
  not find may be found again without page-edge rows that the PDF shows to be page furniture
  (same text at the same place on other pages, or the page number; not content in a tagged
  PDF): MATCH_WITH_PAGE_ARTIFACTS, ``status`` stays ``unverified``, every left-out range is
  recorded. Other page-edge text is never left out; NEEDS_MANUAL_REVIEW names it.

This is an evaluation helper. It only reads the stores and the gold files and writes into
``--out``.
"""

from __future__ import annotations

import argparse
import functools
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from open_intelligence.ai.evidence import EQUIVALENT
from open_intelligence.cli_common import context, current_restrictions
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import OperatorAuthority
from open_intelligence.documents import service
from open_intelligence.documents.chunking import CHUNKER_VERSION, ChunkConfig, chunk
from open_intelligence.documents.extract import ExtractionConfig, extract
from open_intelligence.documents.index import DocumentIndex

AUTHORITY = OperatorAuthority("gold-evaluation", "open-source-research",
                              frozenset({Operation.READ, Operation.REFERENCE, Operation.PROCESS}), "evaluation")
FORMAT = "open-intelligence-gold-evaluation/v1"
LEVELS = ("L0", "L1", "L2", "L3")
TABLE_WINDOW = 4000                               # characters after a table caption that hold its cells
HEADER_LINES = 4                                  # lines at the top of a page that may be a running header
PAGE_NUMBER = re.compile(r"[-–—\s]*#[-–—\s]*")    # a page number after digits became "#"
KS = (5, 10, 20)
SCAN = 50
ROLES = ("government", "questioners", "motion", "committee", "plenary_speaker", "quoted_third_party")
NUMBER_KINDS = ("case_count_closed", "case_count_in_progress", "reclaimed", "reclaimed_or_not_credited",
                "reclaimed_or_refund_rejected", "payment_received", "claimed_recovered", "interest_paid",
                "suspected_volume_in_progress", "estimated_damage", "provision", "reported_burden",
                "institution_count", "other")
STATUSES = ("candidate", "confirmed", "rejected")
NUMBER_FLAGS = ("includes_paid_and_potential", "not_tax_damage", "double_count_possible")
PRECEDENCE = ("owner", "chatgpt", "claude")       # whose assessment counts when several exist
RELEVANCE = (0, 1, 2)                             # 0 not relevant, 1 partly or with context, 2 answers directly
REQUIRED = ("span_id", "status", "question_ids", "fact_id", "doc_id", "dip_id", "quote", "speaker", "stichtag",
            "number_semantics", "supersedes", "superseded_by", "needs_context", "context_anchors")
# speaker cues that the chunk text itself can carry (letters may be spaced out in DIP texts)
CUES = {"questioners": ("vorbemerkungderfragesteller", "fragesteller", "fragestellenden"),
        "government": ("vorbemerkungderbundesregierung", "bundesregierung"),
        "motion": ("derbundestagwollebeschließen", "fordertdiebundesregierungauf", "antrag"),
        "committee": ("beschlussempfehlung", "ausschuss")}
DOC_TYPE_ROLE = {"Antwort": "government", "Antrag": "motion", "Beschlussempfehlung und Bericht": "committee"}


# -- matching ladder ----------------------------------------------------------------------

@dataclass
class Normalized:
    text: str
    index: list          # position in the original text for every character of ``text``


def running_headers(text: str) -> list[tuple[int, int]]:
    """Character ranges of running headers at page breaks (form feeds, as pdftotext writes
    them): up to HEADER_LINES non-empty lines directly after a form feed, contiguous from
    the top of the page, that are a page number (``–3–``) or recur, digits ignored, at the
    top of another page. Lines at the bottom of a page and the first page are not touched."""
    if "\f" not in text:
        return []
    tops = []                                     # per page: [(start, end, key), ...]
    for start in [0] + [m.end() for m in re.finditer("\f", text)]:
        lines, i = [], start
        while len(lines) < HEADER_LINES and i < len(text):
            j = min([k for k in (text.find("\n", i), text.find("\f", i)) if k >= 0] or [len(text)])
            line = " ".join(text[i:j].split())
            if line:
                lines.append((i, j, re.sub(r"\d+", "#", line.translate(EQUIVALENT))))
            if j < len(text) and text[j] == "\f":
                break
            i = j + 1
        tops.append(lines)
    pages_with = {}
    for n, lines in enumerate(tops):
        for _, _, key in lines:
            pages_with.setdefault(key, set()).add(n)
    ranges = []
    for lines in tops[1:]:
        for start, end, key in lines:
            if not (PAGE_NUMBER.fullmatch(key) or len(pages_with[key]) >= 2):
                break
            ranges.append((start, end))
    return ranges


def normalize(text: str, level: str) -> Normalized:
    """L0 identity; L1 quote/dash variants and whitespace runs as one space; L2 also joins
    line-break hyphenation (``Kredit-\\ninstitute`` -> ``Kreditinstitute``) and removes the
    break after a hyphen or slash before a capital (``Cum/Cum-\\nGestaltungen``); L3 also
    removes running headers and page numbers at page breaks (``running_headers``)."""
    if level == "L0":
        return Normalized(text, list(range(len(text))))
    if level == "L3":
        removed = {i for start, end in running_headers(text) for i in range(start, end)}
        keep = [i for i in range(len(text)) if i not in removed]
        n = normalize("".join(text[i] for i in keep), "L2")
        return Normalized(n.text, [keep[i] for i in n.index])
    drop = set()
    if level == "L2":
        for m in re.finditer(r"(?<=\w)-[ \t]*\n\s*(?=[a-zäöüß])", text):
            drop.update(range(m.start(), m.end()))
        for m in re.finditer(r"(?<=[\w/])[-/][ \t]*\n\s*(?=[A-ZÄÖÜ0-9])", text):
            drop.update(range(m.start() + 1, m.end()))
    chars, index, space = [], [], False
    for i, ch in enumerate(text):
        if i in drop:
            continue
        ch = ch.translate(EQUIVALENT)
        if ch.isspace():
            if space or not chars:
                continue
            ch, space = " ", True
        else:
            space = False
        chars.append(ch)
        index.append(i)
    while chars and chars[-1] == " ":
        chars.pop(), index.pop()
    return Normalized("".join(chars), index)


GROUP_SPACE = "    "                # a single one of these may separate thousands (229 900 000,00)


def whole_numbers(quote: str, text: str, start: int, end: int) -> bool:
    """A quote that starts or ends with a digit must not cut a number in ``text``:
    not after or before another digit or letter (``253`` in ``1253``, ``2001 1`` in
    ``2001 14``), not after or before a thousands or decimal separator that belongs to the
    number (``253`` in ``1.253``, ``5 Mio`` in ``2,5 Mio``, ``1.185`` in ``1.185,5``), and
    not next to a three-digit group behind one space (``900 000,00`` in ``229 900 000,00``,
    ``Institut 1 229`` in ``Institut 1 229 900``)."""
    if quote[:1].isdigit() and start > 0:
        before = text[max(0, start - 5):start]
        if (before[-1:].isalnum() or re.search(r"\d[.,]$", before)
                or (re.search(rf"(?<![\d.,])\d{{1,3}}[{GROUP_SPACE}]$", before) and re.match(r"\d{3}(?!\d)", quote))):
            return False
    if quote[-1:].isdigit():
        after = text[end:end + 5]
        if (re.match(r"\d|[.,]\d", after)
                or (re.match(rf"[{GROUP_SPACE}]\d{{3}}(?![\d])", after) and re.search(r"(?<![\d.,])\d{1,3}$", quote))):
            return False
    return True


@functools.lru_cache(maxsize=64)
def _normalized(text: str, level: str) -> Normalized:
    return normalize(text, level)                 # the same document is searched for many quotes


def _matches(quote: str, text: str, windows: list[tuple[int, int]]) -> tuple[str, list[tuple[int, int]]] | None:
    """(level, [(start, end), ...]): the first ladder level that finds ``quote`` inside one of
    ``windows`` (a match must start and end inside the same window), and every distinct
    match at any level - a match found only at a higher level is still another occurrence.
    Matches that overlap are one occurrence. None if no level finds it."""
    q1 = normalize(quote, "L1").text
    if not q1:
        return None
    first, hits = None, []
    for level in LEVELS:
        if level == "L3" and "\f" not in text:
            break                                 # no page break: L3 is L2
        if level == "L0":
            haystack, needle, index = text, quote, None
        else:
            n = _normalized(text, level)
            haystack, needle, index = n.text, q1, n.index
        position = 0
        while (position := haystack.find(needle, position)) >= 0:
            start, end = ((position, position + len(needle)) if index is None
                          else (index[position], index[position + len(needle) - 1] + 1))
            position += 1
            if not any(lo <= start and end <= hi for lo, hi in windows) or not whole_numbers(quote, text, start, end):
                continue
            if not any(start < e and s < end for s, e in hits):
                hits.append((start, end))
                first = first or level
    return (first, sorted(hits)) if hits else None


def find_all(quote: str, text: str, after: str | None = None) -> tuple[str, list[tuple[int, int]]] | None:
    """Every match of ``quote`` (level, [(start, end), ...]), first ladder level that finds it.
    With ``after`` (a table caption): only matches that start within TABLE_WINDOW characters
    after an occurrence of the caption and before its next occurrence (a table continued on
    the next page repeats its caption) - so that a short table cell is found in its table.
    More than one match means the quote is ambiguous in ``text``; callers report it."""
    windows = [(0, len(text))]
    if after is not None:
        anchors = _matches(after, text, windows)
        if anchors is None:
            return None
        ends = [end for _, end in anchors[1]]
        starts = [start for start, _ in anchors[1]][1:] + [len(text)]
        windows = [(end, min(end + TABLE_WINDOW, following)) for end, following in zip(ends, starts)]
    return _matches(quote, text, windows)


def find(quote: str, text: str, after: str | None = None) -> tuple[str, int, int] | None:
    """(level, start, end) of the first match (``find_all``), None if there is none."""
    found = find_all(quote, text, after)
    return (found[0], *found[1][0]) if found else None


def compact(text: str) -> str:
    return re.sub(r"\s+", "", text or "").casefold()


# -- gold files -----------------------------------------------------------------------------

def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def is_relevance(value) -> bool:
    return type(value) is int and value in RELEVANCE


def _is_list_of_str(value, *, empty: bool = True) -> bool:
    return isinstance(value, list) and (empty or bool(value)) and all(isinstance(x, str) for x in value)


JSON_TYPES = {"string": (str,), "boolean": (bool,), "integer": (int,), "number": (int, float), "array": (list,),
              "object": (dict,), "null": (type(None),)}
STICHTAG = re.compile(r"(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?")     # YYYY, YYYY-MM or YYYY-MM-DD (schema.json)


def schema_problems(value, schema: dict, where: str) -> list[str]:
    """Problems of ``value`` against the JSON Schema keywords that schema.json uses (type,
    enum, pattern, minLength, minItems, required, properties, items). Never raises."""
    types = schema.get("type")
    if types is not None:
        types = [types] if isinstance(types, str) else types
        if not any(isinstance(value, JSON_TYPES[t]) and not (t in ("integer", "number") and isinstance(value, bool))
                   for t in types):
            return [f"{where}: expected {' or '.join(types)}, not {type(value).__name__}"]
    if "enum" in schema and not any(value == e and type(value) is type(e) for e in schema["enum"]):
        return [f"{where}: {value!r} is not one of the allowed values"]
    problems = []
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            problems.append(f"{where}: shorter than {schema['minLength']} characters")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            problems.append(f"{where}: {value!r} does not match {schema['pattern']}")
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            problems.append(f"{where}: fewer than {schema['minItems']} items")
        if "items" in schema:
            for i, item in enumerate(value):
                problems += schema_problems(item, schema["items"], f"{where}[{i}]")
    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                problems.append(f"{where}: missing {key}")
        for key, sub in schema.get("properties", {}).items():
            if key in value:
                problems += schema_problems(value[key], sub, f"{where}.{key}")
    return problems


def _stichtag_ok(value) -> bool:
    if value is None:
        return True
    m = STICHTAG.fullmatch(value) if isinstance(value, str) else None
    if m is None:
        return False
    try:
        datetime(int(m[1]), int(m[2] or 1), int(m[3] or 1))
    except ValueError:
        return False
    return True


def _span_problems(name: str, record: dict, schema: dict, qids: set, documents: dict) -> list[str]:
    """One span record: schema.json ``$defs.span`` plus what the schema cannot express."""
    sid = record.get("span_id")
    problems = schema_problems(record, schema["$defs"]["span"], f"{name} {sid}")
    if problems:
        return problems                           # the checks below assume the schema holds
    if not set(record["question_ids"]) <= qids:
        problems.append(f"{name} {sid}: unknown question {record['question_ids']}")
    if record["doc_id"] not in documents:
        problems.append(f"{name} {sid}: unknown document {record['doc_id']}")
    elif record["dip_id"] != documents[record["doc_id"]].get("dip_id"):
        problems.append(f"{name} {sid}: dip_id {record['dip_id']!r} is not the one of {record['doc_id']}")
    if len(record["quote"].strip()) < 3:
        problems.append(f"{name} {sid}: quote must be text of at least 3 characters")
    if not record["fact_id"].strip():
        problems.append(f"{name} {sid}: fact_id must be text")
    if not _stichtag_ok(record["stichtag"]):
        problems.append(f"{name} {sid}: stichtag {record['stichtag']!r} is not a date YYYY, YYYY-MM or YYYY-MM-DD")
    if any(type(p) is not int or p < 1 for p in record.get("pdf_pages") or []):
        problems.append(f"{name} {sid}: pdf_pages must be page numbers")
    if "table" in record and not record["table"]["id"].strip():
        problems.append(f"{name} {sid}: table cell without table id")
    if record.get("relevance_final") is not None and not is_relevance(record["relevance_final"]):
        problems.append(f"{name} {sid}: relevance_final {record['relevance_final']!r}")
    return problems


def _adjudication_problems(record: dict, schema: dict, qids: set) -> list[str]:
    """One adjudication: schema.json ``$defs.adjudication``, ``final`` true for the owner and
    only for the owner, and valid values of the fields the evaluation reads."""
    sid, field, value = record.get("span_id"), record.get("field"), record.get("value")
    where = f"adjudications.jsonl {sid} {record.get('assessor')} {field}"
    problems = [p.replace(f"{where}.assessor: ", f"{where}: unknown assessor ")
                for p in schema_problems(record, schema["$defs"]["adjudication"], where)]
    if problems:
        return problems
    if record["final"] != (record["assessor"] == "owner"):
        problems.append(f"{where}: final must be true for owner decisions and only for them")
    if field == "relevance" and not is_relevance(value):
        problems.append(f"{where}: relevance must be 0, 1 or 2, not {value!r}")
    elif field == "status" and value not in STATUSES:
        problems.append(f"{where}: status {value!r}")
    elif field == "pdf_pages" and not (isinstance(value, list) and value
                                       and all(type(p) is int and p > 0 for p in value)):
        problems.append(f"{where}: pdf_pages must be page numbers")
    elif field == "question_ids" and not (_is_list_of_str(value, empty=False) and set(value) <= qids):
        problems.append(f"{where}: unknown question {value!r}")
    elif field == "speaker" and (value.get("role") if isinstance(value, dict) else value) not in ROLES:
        problems.append(f"{where}: speaker role {value!r}")
    elif field == "number_flags" and not (_is_list_of_str(value) and set(value) <= set(NUMBER_FLAGS)):
        problems.append(f"{where}: number flags {value!r}")
    elif field == "stichtag" and not _stichtag_ok(value):
        problems.append(f"{where}: stichtag {value!r}")
    return problems


def _records(path: Path, problems: list) -> list[dict]:
    """The JSON objects of a JSONL file; lines that are no JSON object become problems."""
    if not path.exists():
        return []
    out = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except ValueError:
            problems.append(f"{path.name} line {n}: not valid JSON")
            continue
        if not isinstance(record, dict):
            problems.append(f"{path.name} line {n}: not a JSON object")
            continue
        out.append(record)
    return out


def cycles(pairs: set[tuple[str, str]]) -> list[list[str]]:
    """Supersession cycles of any length (each once, as its sorted span ids)."""
    following = {}
    for older, newer in pairs:
        following.setdefault(newer, set()).add(older)
    found, state = set(), {}

    def visit(node, path):
        state[node] = "open"
        for nxt in sorted(following.get(node, ())):
            if state.get(nxt) == "open":
                found.add(tuple(sorted(path[path.index(nxt):])))
            elif nxt not in state:
                visit(nxt, path + [nxt])
        state[node] = "done"

    for node in sorted(following):
        if node not in state:
            visit(node, [node])
    return [list(c) for c in sorted(found)]


def _owner_decision_applied(record: dict, field: str, value) -> bool:
    """Whether the span record carries the owner's final decision on ``field``."""
    if field == "question_ids":
        return set(record.get("question_ids") or []) == set(value)
    if field == "number_flags":
        return any(set(item.get("flags") or []) == set(value) for item in record.get("number_semantics") or [])
    if field in ("quote", "speaker", "stichtag", "fact_id", "number_semantics"):
        return record.get(field) == value
    return True                                   # relevance, status, ...: read from adjudications.jsonl


def replaced_identity(line: dict) -> dict:
    """What a revising owner line must name of the line it replaces: its value, date and source."""
    return {"value": line.get("value"), "at": line.get("at"), "source": line.get("source")}


def replaces(record: dict, previous: dict) -> bool:
    """An owner decision revises the earlier one on the same field only explicitly: ``replaces``
    names exactly the preceding owner line (``replaced_identity``: value, date, source) and the
    new line gives another value. The earlier line stays in the file; the later one counts
    (owner review 2026-10-30; checked completely since the review of 2026-10-31)."""
    return (record.get("replaces") == replaced_identity(previous) and record.get("value") != previous.get("value")
            and isinstance(previous.get("at"), str))


def supersession(spans: list[dict]) -> set[tuple[str, str]]:
    """(older, newer) span ids from both directions: ``older.superseded_by`` and
    ``newer.supersedes``."""
    return ({(s["span_id"], o) for s in spans for o in s.get("superseded_by") or []}
            | {(o, s["span_id"]) for s in spans for o in s.get("supersedes") or []})


def validate(gold: Path, notes: list | None = None) -> list[str]:
    """Problems in the gold directory (empty list = valid): the rules of schema.json for
    every record, unique span ids, the separation of the layers (candidates propose, only
    the owner decides, gold holds owner-confirmed copies of candidates), supersession and
    required facts. Findings that do not affect a metric go to ``notes``."""
    problems, notes = [], notes if notes is not None else []
    try:
        schema = json.loads((gold / "schema.json").read_text(encoding="utf-8"))
        questions = json.loads((gold / "questions.json").read_text(encoding="utf-8"))["questions"]
        documents = {d["doc_id"]: d for d in json.loads((gold / "documents.json").read_text(encoding="utf-8"))["documents"]}
        qids = {q["id"] for q in questions}
    except (OSError, ValueError, KeyError, TypeError) as error:
        return [f"{gold}: schema.json, questions.json or documents.json unreadable ({type(error).__name__})"]
    if len(qids) != len(questions):
        problems.append("questions.json: question ids are not unique")
    files = {}
    for name in ("candidates.jsonl", "gold.jsonl"):
        files[name] = {}
        for record in _records(gold / name, problems):
            sid = record.get("span_id")
            if sid in files[name]:
                problems.append(f"{name} {sid}: span id is not unique")
            found = _span_problems(name, record, schema, qids, documents)
            if name == "gold.jsonl" and record.get("status") != "confirmed":
                found.append(f"gold.jsonl {sid}: only confirmed spans belong in gold")
            problems += found
            if not found:                         # only well-formed records enter the checks across records
                files[name].setdefault(sid, record)
    candidates, confirmed = files["candidates.jsonl"], files["gold.jsonl"]
    adjudications = []
    for record in _records(gold / "adjudications.jsonl", problems):
        found = _adjudication_problems(record, schema, qids)
        problems += found
        if not found:
            adjudications.append(record)
    owner, owner_lines = {}, {}
    for record in adjudications:
        if record.get("span_id") not in candidates:
            problems.append(f"adjudications.jsonl: unknown span {record.get('span_id')}")
        if record.get("assessor") == "owner":
            key = (record.get("span_id"), record.get("field"))
            if key in owner_lines and not replaces(record, owner_lines[key]):
                problems.append(f"adjudications.jsonl {key[0]}: conflicting owner decisions on {key[1]}"
                                + (" (a later owner decision must name the exact line it replaces in 'replaces')"
                                   if owner_lines[key].get("value") != record.get("value") else " (repeated)"))
            owner_lines[key] = record
            owner[key] = record.get("value")
        elif "replaces" in record:
            problems.append(f"adjudications.jsonl {record.get('span_id')}: only owner decisions replace others")
    relevance = {}
    for record in adjudications:
        if record.get("field") == "relevance":
            key = (record.get("span_id"), record.get("assessor"))
            if key in relevance and not (record.get("assessor") == "owner" and replaces(record, relevance[key])):
                problems.append(f"adjudications.jsonl {key[0]}: more than one relevance by {key[1]}")
            relevance[key] = record
    # layers: candidates are proposals, the owner decides, gold.jsonl holds confirmed copies
    for sid, record in candidates.items():
        if record.get("status") == "confirmed":
            problems.append(f"candidates.jsonl {sid}: confirmed spans belong in gold.jsonl only")
        if owner.get((sid, "status")) == "rejected" and record.get("status") != "rejected":
            problems.append(f"candidates.jsonl {sid}: rejected by the owner but status {record.get('status')!r}")
        for (span, field), value in owner.items():
            if span == sid and not _owner_decision_applied(record, field, value):
                problems.append(f"candidates.jsonl {sid}: {field} differs from the owner's final decision")
    for sid, record in confirmed.items():
        if sid not in candidates:
            problems.append(f"gold.jsonl {sid}: not a candidate")
            continue
        if owner.get((sid, "status")) != "confirmed":
            problems.append(f"gold.jsonl {sid}: no final owner decision 'status: confirmed'")
        if candidates[sid].get("status") == "rejected":
            problems.append(f"gold.jsonl {sid}: the candidate is rejected")
        for key in sorted((set(record) | set(candidates[sid])) - {"status"}):
            if record.get(key) != candidates[sid].get(key):
                problems.append(f"gold.jsonl {sid}: {key} differs from the candidate")
    for (sid, field), value in owner.items():
        if field == "status" and value == "confirmed" and sid not in confirmed:
            problems.append(f"gold.jsonl: {sid} is confirmed by the owner but missing")
    # supersession: known spans, no self-reference or cycle, both directions recorded
    # where the two spans answer a common question (only there it enters a metric)
    pairs = supersession(list(candidates.values()))
    for cycle in cycles(pairs):
        problems.append(f"candidates.jsonl {cycle[0]}: supersedes itself" if len(cycle) == 1 else
                        f"candidates.jsonl {'/'.join(cycle)}: supersede each other (cycle)")
    for older, newer in sorted(pairs):
        if older not in candidates or newer not in candidates:
            problems.append(f"candidates.jsonl: supersession {newer} > {older} refers to an unknown span")
            continue
        if newer not in candidates[older]["superseded_by"] or older not in candidates[newer]["supersedes"]:
            message = f"candidates.jsonl: supersession {newer} > {older} is recorded in one direction only"
            common = set(candidates[older]["question_ids"]) & set(candidates[newer]["question_ids"])
            (problems if common else notes).append(message + ("" if common else " (no common question, "
                                                                                  "not used in any metric)"))
    for q in questions:
        facts = {r["fact_id"] for r in candidates.values() if q["id"] in r["question_ids"] and r["status"] != "rejected"}
        for assessor, required in required_facts(q)[1].items():
            for alternatives in required:
                for fact in alternatives:
                    if fact not in facts:
                        problems.append(f"questions.json {q['id']}: required fact {fact} ({assessor}) has no span "
                                        f"for this question")
    return problems


def evaluation_set(gold: Path) -> tuple[list[dict], str, set[str]]:
    """(spans, basis, owner-confirmed span ids). The population is always every candidate
    that is not rejected - confirming some spans does not shrink it; a confirmed span is
    taken from gold.jsonl. The basis says how much of it the owner has confirmed."""
    confirmed = {r["span_id"]: r for r in load_jsonl(gold / "gold.jsonl")}
    spans = [confirmed.get(r["span_id"], r) for r in load_jsonl(gold / "candidates.jsonl") if r["status"] != "rejected"]
    done = {r["span_id"] for r in spans if r["span_id"] in confirmed}
    if spans and len(done) == len(spans):
        return spans, "gold (owner-adjudicated)", done
    if done:
        return spans, f"PARTIAL: {len(done)} of {len(spans)} spans confirmed by the owner, the others are " \
                      f"provisional candidates", done
    return spans, "PROVISIONAL: candidates, not yet adjudicated", done


def manifest(gold: Path) -> dict:
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(gold.iterdir())
            if p.is_file() and p.name != "MANIFEST.sha256"}


def manifest_problems(gold: Path) -> list[str]:
    """MANIFEST.sha256 must exist and list exactly the files of the gold directory with
    their current SHA-256 - so that no measurement uses changed labels unnoticed."""
    recorded = gold / "MANIFEST.sha256"
    if not recorded.is_file():
        return [f"{gold}: MANIFEST.sha256 missing"]
    listed = {}
    for line in recorded.read_text(encoding="utf-8").splitlines():
        digest, _, name = line.partition("  ")
        if line and not (re.fullmatch(r"[0-9a-f]{64}", digest) and name):
            return [f"{gold}: MANIFEST.sha256 is malformed"]
        if line:
            listed[name] = digest
    actual = manifest(gold)
    return [f"{gold}: {name} {'missing' if name not in actual else 'not in MANIFEST.sha256' if name not in listed else 'changed'}"
            f" (MANIFEST.sha256 does not match the files; run validate --write-manifest after a reviewed change)"
            for name in sorted(set(listed) | set(actual)) if listed.get(name) != actual.get(name)]


def measurement_problems(gold: Path, results: dict) -> list[str]:
    """Whether a measurement (``results.json`` of ``measure``) belongs to exactly these gold
    files and this DIP corpus: known format, the current gold manifest and evaluation basis,
    every labelled text original with the SHA-256 and retrieval id of documents.json, and the
    corpus archive documents.json pins. Missing values count as a mismatch. Shared by
    ``report_problems`` and the error analysis (scripts/gold_error_analysis.py)."""
    problems, current = [], manifest(gold)
    if results.get("format") != FORMAT:
        problems.append("measurement format unknown")
    measured = results.get("gold_manifest")
    if measured != current:
        changed = sorted(set(current) | set(measured or {}), key=str)
        changed = [n for n in changed if (measured or {}).get(n) != current.get(n)]
        problems.append("measurement made on other gold files: " + (", ".join(
            f"{n} expected {str(current.get(n))[:12]}, found {str((measured or {}).get(n))[:12]}" for n in changed[:3])
            if measured else "no gold manifest recorded"))
    if results.get("basis") != evaluation_set(gold)[1]:
        problems.append("measurement of another evaluation basis")
    listed = json.loads((gold / "documents.json").read_text(encoding="utf-8"))["documents"]
    originals = {d["doc_id"]: d["text_original"] for d in listed}
    measured = (results.get("pipeline") or {}).get("documents") or {}
    if set(measured) != set(originals):
        problems.append("the run measured other documents than documents.json lists")
    for doc_id, original in sorted(originals.items()):
        got = measured.get(doc_id) or {}
        if got.get("sha256_matches") is not True:
            problems.append(f"{doc_id}: the run found its text original different from documents.json")
        for key, expected in (("text_sha256", original["sha256"]), ("retrieval_id", original["retrieval_id"])):
            if got.get(key) != expected:
                problems.append(f"{doc_id}: text original of the run differs from documents.json ({key} expected "
                                f"{str(expected)[:12]}, found {str(got.get(key))[:12]})")
    pins = {o["corpus"]["sha256"] for o in originals.values()}
    corpus = (results.get("inputs") or {}).get("corpus_sha256")
    if len(pins) != 1 or corpus not in pins:
        problems.append(f"corpus of the run differs from documents.json (expected {', '.join(p[:12] for p in pins)}, "
                        f"found {str(corpus)[:12]})")
    return problems


def report_problems(gold: Path, records: list[dict], pdfs: dict, results: dict) -> list[str]:
    """Whether the files of one gold-evaluation run (verification.jsonl, pdfs.json,
    run-1/results.json) belong to exactly these gold files, this DIP corpus and these PDFs:
    the measurement passes ``measurement_problems``; every official PDF was acquired with the
    MD5 that DIP reports (``pdf_failures``); every span result is there once, for its own
    document, for the quote it now has (``verification_input``) and from the PDF file listed
    in pdfs.json. Missing values count as a mismatch. Empty if the run may be shown for these
    files."""
    problems, current = measurement_problems(gold, results), manifest(gold)
    if pdfs.get("format") != FORMAT:
        problems.append("report format unknown")
    measured = pdfs.get("gold_manifest")
    if measured != current:
        changed = sorted(set(current) | set(measured or {}), key=str)
        changed = [n for n in changed if (measured or {}).get(n) != current.get(n)]
        problems.append("PDF check made on other gold files: " + (", ".join(
            f"{n} expected {str(current.get(n))[:12]}, found {str((measured or {}).get(n))[:12]}" for n in changed[:3])
            if measured else "no gold manifest recorded"))
    spans, basis, _ = evaluation_set(gold)
    if pdfs.get("basis") != basis:
        problems.append("report of another evaluation basis")
    documents = {d["doc_id"] for d in json.loads((gold / "documents.json").read_text(encoding="utf-8"))["documents"]}
    acquired = {a.get("doc_id"): a for a in pdfs.get("documents") or []}
    if set(acquired) != documents or pdf_failures(list(acquired.values())):
        problems.append("official PDFs missing, without the MD5 that DIP reports, with contradicting MD5 values or "
                        "without PDF SHA-256: " + ", ".join(sorted(map(str, set(pdf_failures(list(acquired.values())))
                                                                       | (documents - set(acquired))))))
    by_span = {}
    for r in records:
        by_span.setdefault(r.get("span_id"), []).append(r)
    if set(by_span) != {s["span_id"] for s in spans} or any(len(v) != 1 for v in by_span.values()):
        problems.append("span results do not cover exactly the spans of the gold files")
    adjudications = load_jsonl(gold / "adjudications.jsonl")
    wrong_pdf, wrong_input = [], []
    for s in spans:
        for r in by_span.get(s["span_id"], []):
            listed = (acquired.get(s["doc_id"]) or {}).get("pdf_sha256")
            if (r.get("doc_id") != s["doc_id"] or not isinstance(listed, str) or not HEX["sha256"].fullmatch(listed)
                    or r.get("pdf_sha256") != listed):
                wrong_pdf.append(f"{s['span_id']} (expected PDF SHA-256 {str(listed)[:12]} of {s['doc_id']}, "
                                 f"found {str(r.get('pdf_sha256'))[:12]} of {r.get('doc_id')})")
            expected = verification_input(s, adjudications)
            if r.get("input_sha256") != expected:
                wrong_input.append(f"{s['span_id']} (expected input {expected[:12]}, found "
                                   f"{str(r.get('input_sha256'))[:12]})")
    if wrong_pdf:
        problems.append(f"span results not made on the listed PDF of their document: {'; '.join(wrong_pdf[:5])}"
                        f"{' …' if len(wrong_pdf) > 5 else ''}")
    if wrong_input:
        problems.append(f"span results made for another quote, caption or wording correction: "
                        f"{'; '.join(wrong_input[:5])}{' …' if len(wrong_input) > 5 else ''}")
    return problems


KNOWN_MODES = ("words-all", "words-any", "semantic", "hybrid")
FULL_TEXT_MODES = ("words-all", "words-any")


def ranking_problems(rankings: list[dict], questions: list[dict], expected_modes) -> list[str]:
    """The rankings must cover exactly the gold questions with every expected mode: a mode
    that failed (``{"error": ...}``), is missing, unknown, given twice or holds malformed or
    duplicate chunk ids makes the measurement fail instead of silently dropping out."""
    qids, problems, seen = [q["id"] for q in questions], [], {}
    for n, data in enumerate(rankings, 1):
        got = data.get("rankings") if isinstance(data, dict) else None
        if not isinstance(got, dict):
            problems.append(f"rankings file {n}: no rankings")
            continue
        model = data.get("model")
        if model is not None and not (isinstance(model, dict) and isinstance(model.get("model"), str)
                                      and isinstance(model.get("digest"), str)):
            problems.append(f"rankings file {n}: unsupported model metadata")
        for qid in sorted(set(got) - set(qids)):
            problems.append(f"rankings file {n}: unexpected question {qid}")
        modes = set()
        for qid in qids:
            per = got.get(qid)
            if not isinstance(per, dict) or not per:
                problems.append(f"rankings file {n}: question {qid} missing")
                continue
            modes |= set(per)
            for mode, ranked in per.items():
                if mode not in KNOWN_MODES:
                    problems.append(f"rankings file {n}: {qid} unknown mode {mode!r}")
                if not isinstance(ranked, list):
                    reason = ranked.get("error") if isinstance(ranked, dict) else type(ranked).__name__
                    problems.append(f"rankings file {n}: {qid} {mode} failed ({reason})")
                    continue
                ids = [r.get("chunk_id") if isinstance(r, dict) else None for r in ranked]
                if not all(isinstance(i, str) and i for i in ids):
                    problems.append(f"rankings file {n}: {qid} {mode} has entries without chunk id")
                elif len(set(ids)) != len(ids):
                    problems.append(f"rankings file {n}: {qid} {mode} has duplicate chunk ids")
                if (qid, mode) in seen:
                    problems.append(f"{qid} {mode}: in rankings files {seen[(qid, mode)]} and {n}")
                seen.setdefault((qid, mode), n)
        for qid in qids:
            for mode in sorted(modes - set((got.get(qid) or {}))):
                problems.append(f"rankings file {n}: {qid} lacks mode {mode}")
    for qid in qids:
        for mode in expected_modes:
            if (qid, mode) not in seen:
                problems.append(f"{qid}: expected mode {mode} not in the rankings")
    return problems


# -- verify-pdfs ------------------------------------------------------------------------------

def pdf_text(pdf: bytes, layout: bool = False) -> tuple[str, str]:
    """(text with form feeds between pages, tool version) from poppler pdftotext: reading
    order (default), or ``-layout`` - lines as printed, which keeps table rows together and
    the hyphen at a line end that reading order drops when it joins the lines."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "document.pdf"
        path.write_bytes(pdf)
        text = subprocess.run(["pdftotext", "-enc", "UTF-8", *(["-layout"] if layout else []), str(path), "-"],
                              check=True, capture_output=True, timeout=120).stdout.decode("utf-8")
    version = subprocess.run(["pdftotext", "-v"], capture_output=True, text=True).stderr.splitlines()[0]
    return text, version


def diagnose(quote: str, text: str) -> dict:
    """For an unverified quote: how many leading words are found (ladder), and the PDF text that
    follows them - to let a person see the difference. Nothing is corrected."""
    words = quote.split()
    found, hit = 0, None
    for n in range(1, len(words) + 1):
        h = find(" ".join(words[:n]), text)
        if h is None:
            break
        found, hit = n, h
    if hit is None:
        return {"leading_words_found": 0, "of_words": len(words)}
    return {"leading_words_found": found, "of_words": len(words),
            "pdf_text_from_match": text[hit[1]:hit[2] + 200]}


def required_facts(question: dict) -> tuple[str | None, dict]:
    """(assessor whose list counts, {assessor: [[fact alternatives], ...]}) from
    ``required_facts_proposals`` (or an older plain ``required_facts`` list, Claude's)."""
    proposals = question.get("required_facts_proposals")
    if proposals is None:
        proposals = {"claude": question["required_facts"]} if question.get("required_facts") else {}
    return next((a for a in PRECEDENCE if a in proposals), None), proposals


def caption_of(span: dict) -> str | None:
    """Caption of the table that holds a table cell (``table.caption``), else None."""
    return (span.get("table") or {}).get("caption")


def proposed_pages(span: dict, adjudications: list[dict]) -> dict:
    """PDF pages that assessors gave for a span ({assessor: [pages]}): the proposer's
    ``pdf_pages`` and every ``pdf_pages`` assessment, to compare with the machine result."""
    out = {span["proposed_by"]: span["pdf_pages"]} if span.get("pdf_pages") and span.get("proposed_by") else {}
    for r in adjudications:
        if r["span_id"] == span["span_id"] and r["field"] == "pdf_pages":
            out[r["assessor"]] = r["value"]
    return out


HEX = {"md5": re.compile(r"[0-9a-f]{32}"), "sha256": re.compile(r"[0-9a-f]{64}")}


def pdf_failures(acquired: list[dict]) -> list[str]:
    """Documents whose official PDF is missing, differs from DIP's MD5, has no MD5 from DIP
    (unknown provenance is not verified provenance), or whose recorded values contradict each
    other: the MD5 of the file and DIP's must both be there and be equal, and the file must
    have a SHA-256."""
    def ok(a):
        md5, dip = a.get("pdf_md5"), a.get("dip_pdf_md5")
        return (a.get("status") == "acquired" and a.get("md5_matches_dip") is True
                and isinstance(md5, str) and HEX["md5"].fullmatch(md5) and md5 == dip
                and isinstance(a.get("pdf_sha256"), str) and HEX["sha256"].fullmatch(a["pdf_sha256"]))
    return [a.get("doc_id") for a in acquired if not ok(a)]


def verification_input(span: dict, adjudications: list[dict]) -> str:
    """SHA-256 of what the PDF check of a span looks for: its document, quote, table caption
    and the wording corrections given for it. A result is valid only for this input."""
    corrections = sorted(r["value"] for r in adjudications
                         if r["span_id"] == span["span_id"] and r["field"] == "wording_correction")
    data = {"span_id": span["span_id"], "doc_id": span["doc_id"], "quote": span["quote"],
            "caption": caption_of(span), "corrections": corrections}
    return hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


# -- page artifacts (owner decision 2026-10-30) ---------------------------------------------
#
# The ladder of 28.10 (L0-L3) and its "verified" status stay as they are. In addition, a
# strictly limited mode may leave out page headers and footers that the PDF itself shows to
# be page furniture. A span found only that way is MATCH_WITH_PAGE_ARTIFACTS: its old status
# stays "unverified", it is counted apart, and every left-out range is recorded. Text at a
# page edge that is not shown to be furniture is never left out; a span that would need it
# is NEEDS_MANUAL_REVIEW, as is every span with more than one match.

MATCH_CLASSES = ("EXACT_MATCH", "MATCH_WITH_RUNNING_HEADERS", "MATCH_WITH_PAGE_ARTIFACTS", "NEEDS_MANUAL_REVIEW",
                 "NOT_FOUND")
SAME_PLACE = 2.0      # points: a header or footer stands at the same height on every page it recurs on
EDGE_GAP = 1.5        # a page-edge band ends at an empty space taller than this many body line pitches
SMALL_TYPE = 0.85     # or where the type gets larger again: band rows are smaller than the body (footnotes)
EDGE_ZONE = 0.15      # band rows lie in the top or bottom 15 % of the page (a short last page has no band)


def pdf_layout(pdf: bytes) -> dict:
    """Lines with their position on each page (poppler ``pdftotext -bbox-layout``), whether
    the PDF is tagged and, if so, the text of its logical structure (``pdfinfo -struct-text``;
    page furniture marked as an artifact is not part of it)."""
    from lxml import etree
    from open_intelligence.data.xml_safe import _safe_parser
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "document.pdf"
        path.write_bytes(pdf)
        xhtml = subprocess.run(["pdftotext", "-bbox-layout", "-enc", "UTF-8", str(path), "-"],
                               check=True, capture_output=True, timeout=120).stdout
        info = subprocess.run(["pdfinfo", str(path)], capture_output=True, text=True, timeout=60).stdout
        tagged = re.search(r"^Tagged:\s+yes", info, re.M) is not None
        structure = None
        if tagged:
            got = subprocess.run(["pdfinfo", "-struct-text", str(path)], capture_output=True, timeout=120)
            structure = got.stdout.decode("utf-8", "replace") if got.returncode == 0 and got.stdout.strip() else None
    xhtml = re.sub(rb"<!DOCTYPE[^>]*>", b"", xhtml, count=1)    # the safe parser loads no external DTD
    try:
        root = etree.fromstring(xhtml, _safe_parser())
    except etree.XMLSyntaxError as error:     # no positions: nothing can be shown to be page furniture
        return {"tagged": tagged, "structure_text": structure, "pages": [], "error": f"bbox layout: {error}"[:200]}
    pages = []
    for page in root.iter("{*}page"):
        lines = []
        for line in page.iter("{*}line"):
            text = " ".join(" ".join(w.text or "" for w in line.iter("{*}word")).split())
            if text:
                lines.append({"y0": float(line.get("yMin")), "y1": float(line.get("yMax")),
                              "x0": float(line.get("xMin")), "text": text})
        pages.append({"height": float(page.get("height")), "lines": sorted(lines, key=lambda l: (l["y0"], l["x0"]))})
    return {"tagged": tagged, "structure_text": structure, "pages": pages}


def _rows(lines: list[dict]) -> list[dict]:
    """Lines at the same height (a header in parts, in different type sizes) as one row, top
    to bottom: a line joins the row it overlaps vertically by at least half its height."""
    rows = []
    for line in lines:
        overlap = min(line["y1"], rows[-1]["y1"]) - max(line["y0"], rows[-1]["y0"]) if rows else 0
        if rows and overlap >= 0.5 * min(line["y1"] - line["y0"], rows[-1]["y1"] - rows[-1]["y0"]):
            rows[-1]["parts"].append(line)
            rows[-1]["y1"] = max(rows[-1]["y1"], line["y1"])
        else:
            rows.append({"y0": line["y0"], "y1": line["y1"], "parts": [line]})
    for row in rows:
        row["parts"].sort(key=lambda l: l["x0"])
        row["text"] = " ".join(p["text"] for p in row["parts"])
    return rows


def structure_content(listing: str | None) -> str | None:
    """The text of a tagged PDF's logical structure (the quoted strings of ``pdfinfo
    -struct-text``), joined and without whitespace (``compact``) - None without one."""
    if not listing:
        return None
    return compact("".join(m.group(1) for m in re.finditer(r'^\s*"(.*)"\s*$', listing, re.M)))


def _median(values: list[float]) -> float | None:
    values = sorted(values)
    return values[len(values) // 2] if values else None


def _band(rows: list[dict], pitch: float, height: float, margin) -> list[dict]:
    """Rows from the page edge up to an empty space taller than EDGE_GAP line pitches or the
    end of small type, at most HEADER_LINES rows and all within the page margin (EDGE_ZONE);
    none if neither comes in time (no band)."""
    for i in range(min(HEADER_LINES, len(rows) - 1)):
        if not margin(rows[i]):
            return []
        upper, lower = sorted((rows[i], rows[i + 1]), key=lambda r: r["y0"])
        gap = lower["y0"] - upper["y1"]
        small = all(r["y1"] - r["y0"] < SMALL_TYPE * height for r in rows[:i + 1])
        if gap > EDGE_GAP * pitch or (small and rows[i + 1]["y1"] - rows[i + 1]["y0"] >= SMALL_TYPE * height):
            return rows[:i + 1]
    return []


def page_edges(layout: dict) -> list[dict]:
    """Rows at the top and bottom edge of every page, each with the evidence that it is page
    furniture. ``identified`` only if the PDF shows it for every part of the row: the same
    text with letters (digits ignored) stands at the same height (SAME_PLACE) at the same edge
    of at least one other page (headers of even and odd pages swap their parts), or the part
    is the number of its own page - and, in a tagged PDF, the row is not part of the logical
    structure.
    Everything else at a page edge is listed but not identified."""
    pages = [_rows(p["lines"]) for p in layout["pages"]]
    pitches = [b["y0"] - a["y0"] for rows in pages for a, b in zip(rows, rows[1:]) if b["y0"] > a["y0"]]
    pitch = _median(pitches) or 12.0
    height = _median([r["y1"] - r["y0"] for rows in pages for r in rows]) or 10.0
    structure = structure_content(layout.get("structure_text"))
    edges = []
    for n, (rows, page) in enumerate(zip(pages, layout["pages"]), 1):
        zone = EDGE_ZONE * page["height"]
        top = _band(rows, pitch, height, lambda r: r["y1"] <= zone)
        bottom = [r for r in _band(rows[::-1], pitch, height, lambda r: r["y0"] >= page["height"] - zone)
                  if r not in top]
        for edge, band in (("top", top), ("bottom", bottom[::-1])):
            for row in band:
                edges.append({"page": n, "edge": edge, "text": row["text"], "parts": [p["text"] for p in row["parts"]],
                              "y0": round(row["y0"], 1),
                              "keys": [re.sub(r"\d+", "#", " ".join(p["text"].translate(EQUIVALENT).split()))
                                       for p in row["parts"]]})
    for e in edges:
        parts = []
        for text, key in zip(e["parts"], e["keys"]):
            same = sorted({o["page"] for o in edges if o["page"] != e["page"] and o["edge"] == e["edge"]
                           and key in o["keys"] and abs(o["y0"] - e["y0"]) <= SAME_PLACE})
            number = bool(PAGE_NUMBER.fullmatch(key)) and re.sub(r"\D", "", text) == str(e["page"])
            if not re.search(r"[^\W\d_]", key):
                same = []                         # a bare number counts only as the number of its own page
            parts.append({"text": text, "recurs_at_same_place_on_pages": same, "page_number": number})
        in_tree = (compact(e["text"]) in structure) if structure is not None else None
        e["evidence"] = {"parts": parts, "tagged": layout["tagged"], "in_structure_tree": in_tree}
        e["identified"] = all(p["recurs_at_same_place_on_pages"] or p["page_number"] for p in parts) and not in_tree
    for e in edges:
        del e["keys"]
    return edges


def _loose(part: str) -> re.Pattern:
    """``part`` with any whitespace between its characters (the reading order writes "–2–"
    for the row "– 2 –"), not inside a longer word or number."""
    chars = [re.escape(c) for c in part if not c.isspace()]
    return re.compile((r"(?<!\w)" if part[:1].isalnum() else "") + r"\s*".join(chars)
                      + (r"(?!\w)" if part[-1:].isalnum() else ""))


def locate_edges(edges: list[dict], text: str) -> list[dict]:
    """Each edge row with its character ranges in the reading-order text (``ranges``): every
    part must occur exactly once on its own page (``_loose``), else ``ranges`` is None (not
    located, so it is never left out)."""
    starts = [0] + [m.end() for m in re.finditer("\f", text)]
    ends = [m.start() for m in re.finditer("\f", text)] + [len(text)]
    out = []
    for e in edges:
        ranges = []
        if e["page"] <= len(starts):
            window = [(starts[e["page"] - 1], ends[e["page"] - 1])]
            for part in e["parts"]:
                found = [m.span() for m in _loose(part).finditer(text, *window[0])]
                if len(found) != 1:
                    ranges = None
                    break
                ranges.append(found[0])
        else:
            ranges = None
        out.append({**e, "ranges": ranges})
    return out


def _without(text: str, ranges: list[tuple[int, int]]) -> tuple[str, list[int]]:
    removed = {i for a, b in ranges for i in range(a, b)}
    keep = [i for i in range(len(text)) if i not in removed]
    return "".join(text[i] for i in keep), keep


def find_with_page_artifacts(quote: str, text: str, edges: list[dict], caption: str | None = None) -> dict:
    """For a quote the ladder does not find: search again without the identified, located page
    edges (MATCH_WITH_PAGE_ARTIFACTS, exactly one match that crosses a left-out range); if that
    fails, without every located page edge, only to tell a person what would have to be left
    out (NEEDS_MANUAL_REVIEW, never a match). The text itself is not changed."""
    def search(chosen):
        ranges = [r for e in chosen for r in e["ranges"]]
        if not ranges:
            return None
        stripped, keep = _without(text, ranges)
        found = find_all(quote, stripped, caption)
        if found is None:
            return None
        hits = [(keep[a], keep[b - 1] + 1) for a, b in found[1]]
        return found[0], hits, [[e for e in chosen if any(a < x < b for x, _ in e["ranges"])] for a, b in hits]

    located = [e for e in edges if e["ranges"]]
    record = lambda e: {k: e[k] for k in ("page", "edge", "text", "y0", "identified", "evidence", "ranges")}
    found = search([e for e in located if e["identified"]])
    if found:
        level, hits, inside = found
        if len(hits) > 1:
            return {"match_class": "NEEDS_MANUAL_REVIEW", "review_reason": f"{len(hits)} matches without page artifacts",
                    "candidates": [list(h) for h in hits]}
        if inside[0]:
            return {"match_class": "MATCH_WITH_PAGE_ARTIFACTS", "level": level, "span": list(hits[0]),
                    "skipped": [record(e) for e in inside[0]]}
    found = search(located)
    if found:
        level, hits, inside = found
        return {"match_class": "NEEDS_MANUAL_REVIEW", "candidates": [list(h) for h in hits],
                "review_reason": "found only if text at a page edge is left out that is not shown to be a page "
                                 "header or footer" + (f" ({len(hits)} matches)" if len(hits) > 1 else ""),
                "would_skip": [record(e) for e in inside[0]]}
    if any(e["ranges"] is None for e in edges):
        return {"match_class": "NOT_FOUND", "unlocated_edges": [e["text"] for e in edges if e["ranges"] is None]}
    return {"match_class": "NOT_FOUND"}


def page_breaks(text: str, edges: list[dict], width: int = 80) -> list[dict]:
    """For every page break: the last characters of the page before it and the first of the
    page after it, without that page's top edge rows (for showing the break elsewhere)."""
    starts = [0] + [m.end() for m in re.finditer("\f", text)]
    out = []
    for n in range(1, len(starts)):
        end, start = text[starts[n - 1]:starts[n] - 1], text[starts[n]:(starts[n + 1] - 1 if n + 1 < len(starts) else len(text))]
        offset = starts[n]
        top = [(a - offset, b - offset) for e in edges if e["page"] == n + 1 and e["edge"] == "top" and e["ranges"]
               for a, b in e["ranges"]]
        start = _without(start, top)[0]
        if not start.strip():
            continue                              # the form feed after the last page
        out.append({"after_page": n, "end_text": " ".join(end.split())[-width:],
                    "start_text": " ".join(start.split())[:width]})
    return out


def localize(views: dict) -> dict:
    """Where a quote stands, from the pages of its matches in each reading of the PDF
    ({"reading_order": [[pages], ...], "layout": [...]}).

    - ``unique``: every reading that finds the quote finds it exactly once, and on the same
      pages. That is one page location; it does not prove that both readings matched the
      same characters.
    - ``ambiguous``: a reading finds it more than once. ``ambiguous_pages`` is the union of
      the pages of every match of every reading; ``occurrences`` is the largest count of one
      reading, a lower bound of the physical occurrences.
    - ``conflicting``: single matches on different pages; ``candidate_pages`` names them all.

    Only ``unique`` has ``pages``."""
    found = {name: hits for name, hits in views.items() if hits}
    if not found:
        return {"localization": "not_found", "occurrences": 0, "pages": None, "views": views}
    union = sorted({tuple(p) for hits in found.values() for p in hits})
    most = max(len(hits) for hits in found.values())
    if most > 1:
        return {"localization": "ambiguous", "occurrences": most, "pages": None,
                "ambiguous_pages": [list(p) for p in union], "views": views}
    if len(union) > 1:
        return {"localization": "conflicting", "occurrences": 1, "pages": None,
                "candidate_pages": [list(p) for p in union], "views": views}
    return {"localization": "unique", "occurrences": 1, "pages": list(union[0]), "views": views}


def match_class(level: str, localization: str, occurrences: int = 1) -> dict:
    """The class of a match the ladder found (the rule of 28.10, unchanged); a quote without a
    unique location needs a person."""
    if localization == "ambiguous":
        return {"match_class": "NEEDS_MANUAL_REVIEW", "review_reason": f"{occurrences} matches"}
    if localization == "conflicting":
        return {"match_class": "NEEDS_MANUAL_REVIEW",
                "review_reason": "the reading order and the layout reading put it on different pages"}
    return {"match_class": "MATCH_WITH_RUNNING_HEADERS" if level == "L3" else "EXACT_MATCH"}


def read_pdf(content: bytes) -> dict:
    """The text layers of a PDF that spans are checked against: reading order, layout, and the
    rows at its page edges (``page_edges``) located in the reading order."""
    text, tool = pdf_text(content)
    layout = pdf_layout(content)
    edges = locate_edges(page_edges(layout), text)
    return {"reading_order": text, "layout": pdf_text(content, layout=True)[0], "edges": edges, "tool": tool,
            "pdf_layout": layout,
            "page_layout": {"tagged": layout["tagged"], "structure_tree": layout["structure_text"] is not None,
                            "edges": edges, "breaks": page_breaks(text, edges),
                            **({"error": layout["error"]} if "error" in layout else {})}}


def locate_in_pdf(quote: str, layers: dict, caption: str | None = None) -> dict:
    """Where ``quote`` stands in a PDF (``read_pdf``): the ladder of 28.10 in reading order, then
    in layout (status "verified" or "unverified", unchanged), and its match class; for a quote
    the ladder does not find, the separate page-artifact mode (``find_with_page_artifacts``)."""
    entry = {}
    readings = {name: find_all(quote, layers[name], caption) for name in ("reading_order", "layout")}
    pages = lambda t, a, b: sorted({t.count("\f", 0, a) + 1, t.count("\f", 0, b) + 1})
    views = {name: [pages(layers[name], a, b) for a, b in hit[1]] if hit else [] for name, hit in readings.items()}
    text, found = layers["reading_order"], readings["reading_order"]
    if found is None:                         # second reading: lines as printed (tables, line-end hyphens)
        if readings["layout"] is not None:
            text, found = layers["layout"], readings["layout"]
            entry["text_layer"] = "layout"
    if found is None:
        entry.update(status="unverified", localization="not_found",
                     reason="quote not found in the PDF text layer at L0-L3 "
                     "(reading order and layout)",
                     **diagnose(quote, text))
        # the separate mode (owner decision 30.10); the status above stays "unverified"
        text = layers["reading_order"]
        extra = find_with_page_artifacts(quote, text, layers["edges"], caption)
        pages = lambda a, b: sorted({text.count("\f", 0, a) + 1, text.count("\f", 0, b) + 1})
        if "span" in extra:
            extra.update(pages=pages(*extra["span"]), pdf_wording=text[extra["span"][0]:extra["span"][1]])
        if "candidates" in extra:
            extra["candidate_pages"] = [pages(a, b) for a, b in extra["candidates"]]
        entry.update({k if k in ("match_class", "review_reason") else f"page_artifacts_{k}": v
                      for k, v in extra.items()})
    else:
        level, ((start, end), *others) = found[0], found[1]
        # "verified": the wording is in the PDF text layer. Where it stands is a separate matter,
        # judged from both readings (``localize``); without a unique location no page and no
        # wording is picked
        location = localize(views)
        entry.update(status="verified", level=level, **location)
        if location["localization"] == "unique":
            entry["pdf_wording"] = text[start:end]
        entry.update(match_class(level, location["localization"], location["occurrences"]))
        if level == "L3":                     # show what was left out
            removed = [(a, b) for a, b in running_headers(text) if start <= a < end]
            entry["removed_headers"] = [" ".join(text[a:b].split()) for a, b in removed]
            # is what L3 left out also shown to be page furniture (separate mode)? Only the reading
            # order has located page edges; in the layout reading it is not known.
            shown = [r for e in layers["edges"] if e["identified"] and e["ranges"] for r in e["ranges"]]
            entry["removed_headers_identified"] = (None if "text_layer" in entry else
                                                   all(any(x < b and a < y for x, y in shown) for a, b in removed))
            if not entry["removed_headers_identified"] and entry["match_class"] != "NEEDS_MANUAL_REVIEW":
                entry.update(match_class="NEEDS_MANUAL_REVIEW", review_reason="L3 left out text at a page break "
                             "that the PDF does not show to be a page header (the status of 28.10 is unchanged)")
    return entry


def page_artifact_report(acquired: list[dict], results: list[dict]) -> str:
    """The separate account of the page-artifact mode: per PDF what was and was not shown to
    be a page header or footer, and the count of every match class."""
    lines = ["", "Page headers and footers (owner decision 30.10; separate - the verified count above is unchanged):"]
    for a in acquired:
        layout = a.get("page_layout")
        if not layout:
            continue
        groups, shown = {}, {}
        for e in layout["edges"]:
            key = (e["edge"], e["identified"], e["ranges"] is not None,
                   re.sub(r"\d+", "#", " ".join(e["text"].translate(EQUIVALENT).split())))
            groups.setdefault(key, []).append(e["page"])
            shown.setdefault(key, e["evidence"])
        lines.append(f"{a['doc_id']}: {a['pages']} pages, tagged: {'yes' if layout['tagged'] else 'no'}"
                     f"{' (with structure tree)' if layout['structure_tree'] else ''}; "
                     f"identified {sum(e['identified'] for e in layout['edges'])}, "
                     f"not identified {sum(not e['identified'] for e in layout['edges'])}"
                     f"{'; ' + layout['error'] if layout.get('error') else ''}")
        for (edge, identified, located, key), pages in sorted(groups.items(), key=lambda g: (g[1][0], g[0][0])):
            evidence = shown[(edge, identified, located, key)]
            proof = "; ".join(f"{p['text'][:24]!r} " + ("page number" if p["page_number"] else
                                                        f"same place p.{','.join(map(str, p['recurs_at_same_place_on_pages']))}"
                                                        if p["recurs_at_same_place_on_pages"] else "only here")
                              for p in evidence["parts"])
            lines.append(f"  {'IDENTIFIED' if identified else 'not identified'} {edge} p.{','.join(map(str, pages))}"
                         f"{'' if located else ' (not located in the text)'}: {key[:90]!r} [{proof}"
                         f"{'; content in the structure tree' if evidence['in_structure_tree'] else ''}]")
    counts = {c: sum(r.get("match_class") == c for r in results) for c in MATCH_CLASSES}
    lines.append("match classes: " + ", ".join(f"{c} {n}" for c, n in counts.items()))
    for r in results:
        if r.get("match_class") in ("MATCH_WITH_PAGE_ARTIFACTS", "NEEDS_MANUAL_REVIEW"):
            skipped = r.get("page_artifacts_skipped") or r.get("page_artifacts_would_skip") or []
            lines.append(f"{r['span_id']}: {r['match_class']}"
                         f"{' - ' + r['review_reason'] if r.get('review_reason') else ''}"
                         + "".join(f"; {'skipped' if e['identified'] else 'would skip'} p.{e['page']} {e['edge']} "
                                   f"{e['text'][:70]!r}" for e in skipped))
    return "\n".join(lines)


def page_edge_listing(acquired: list[dict], texts: dict) -> str:
    """Per page the top-most and bottom-most rows of the PDF with height and size, and the band
    rows found there - to check the page-edge detection against the documents themselves."""
    lines = []
    for a in acquired:
        layout = (texts.get(a["doc_id"]) or {}).get("pdf_layout")
        if not layout:
            continue
        edges = a["page_layout"]["edges"]
        lines.append(f"{a['doc_id']} tagged={layout['tagged']}")
        for n, page in enumerate(layout["pages"], 1):
            rows = _rows(page["lines"])
            if not rows:
                continue
            show = lambda r: f"{r['text'][:60]!r} y={r['y0']:.0f}-{r['y1']:.0f}"
            band = lambda edge: [("ID " if e["identified"] else "") + e["text"][:40] for e in edges
                                 if e["page"] == n and e["edge"] == edge]
            lines.append(f"  p{n} h={page['height']:.0f} first {show(rows[0])}; second {show(rows[1]) if len(rows) > 1 else '-'}"
                         f"; last {show(rows[-1])}; band top {band('top')} bottom {band('bottom')}")
    return "\n".join(lines)


def verify_pdfs(args) -> int:
    gold, out = Path(args.gold), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    ctx = context(args.store, None)
    store = ctx.originals()
    pdfs = {r.record_id: r for r in store.list(authority=AUTHORITY, provider="dip") if r.record_kind == "drucksache-pdf"}
    problems = validate(gold) + manifest_problems(gold)
    if problems:
        print("gold files invalid:\n" + "\n".join(problems), file=sys.stderr)
        return 2
    documents = json.loads((gold / "documents.json").read_text(encoding="utf-8"))["documents"]
    spans, basis, _ = evaluation_set(gold)
    adjudications = load_jsonl(gold / "adjudications.jsonl")
    acquired, results, texts = [], [], {}
    for doc in documents:
        retrieval = pdfs.get(doc["dip_id"])
        if retrieval is None:
            acquired.append({"doc_id": doc["doc_id"], "status": "missing"})
            continue
        _, content = store.read(retrieval.retrieval_id, authority=AUTHORITY, current=current_restrictions(retrieval))
        md5 = hashlib.md5(content).hexdigest()
        reported = (retrieval.metadata or {}).get("pdf_md5_reported_by_dip")
        layers = texts[doc["doc_id"]] = read_pdf(content)
        text = layers["reading_order"]
        acquired.append({"doc_id": doc["doc_id"], "status": "acquired", "retrieval_id": retrieval.retrieval_id,
                         "pdf_sha256": retrieval.sha256, "pdf_md5": md5, "dip_pdf_md5": reported,
                         "md5_matches_dip": (md5 == reported) if reported else None,
                         "md5_status": ("verified" if md5 == reported else "differs") if reported else "not reported",
                         "pages": text.count("\f") + (0 if text.endswith("\f") else 1), "tool": layers["tool"],
                         "page_layout": layers["page_layout"]})
    for span in spans:
        layers = texts.get(span["doc_id"])
        entry = {"span_id": span["span_id"], "doc_id": span["doc_id"], "method": "pdftotext text layer",
                 "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        if layers is None:
            entry.update(status="unverified", reason="PDF not acquired", match_class="NOT_FOUND")
        else:
            entry["pdf_sha256"] = next(a["pdf_sha256"] for a in acquired if a["doc_id"] == span["doc_id"])
            entry["input_sha256"] = verification_input(span, adjudications)
            entry.update(locate_in_pdf(span["quote"], layers, caption_of(span)))
        corrections = [r for r in adjudications if r["span_id"] == span["span_id"] and r["field"] == "wording_correction"]
        for r in corrections if layers is not None else []:   # checked like a quote; the span's quote stays as it is
            found = [(name, h) for name in ("reading_order", "layout")
                     if (h := find(r["value"], layers[name], caption_of(span)))]
            entry.setdefault("corrections", []).append(
                {"assessor": r["assessor"], "wording": r["value"],
                 **({"status": "verified", "level": found[0][1][0], "text_layer": found[0][0]} if found
                    else {"status": "unverified"})})
        given = proposed_pages(span, adjudications)
        if given:
            entry["pages_given"] = given
            if entry.get("pages"):                # only a unique location is compared
                entry["pages_agree"] = {a: sorted(p) == entry["pages"] for a, p in given.items()}
        results.append(entry)
    (out / "pdfs.json").write_text(json.dumps({"format": FORMAT, "basis": basis, "gold_manifest": manifest(gold),
                                               "documents": acquired},
                                              ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "page-edges.txt").write_text(page_edge_listing(acquired, texts), encoding="utf-8")
    (out / "verification.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in results),
                                            encoding="utf-8")
    verified = sum(r["status"] == "verified" for r in results)
    ambiguous = [r["span_id"] for r in results if r.get("localization") == "ambiguous"]
    conflicting = [r["span_id"] for r in results if r.get("localization") == "conflicting"]
    print(f"PDFs: {sum(a['status'] == 'acquired' for a in acquired)}/{len(acquired)} acquired; "
          f"spans verified in the PDF: {verified}/{len(results)} (status: the wording is in the PDF text layer, "
          f"rule of 28.10); unverified: {len(results) - verified}")
    print(f"location in the PDF: unique {sum(r.get('localization') == 'unique' for r in results)}, ambiguous "
          f"{len(ambiguous)}{' (' + ', '.join(ambiguous) + ': no page chosen)' if ambiguous else ''}, readings "
          f"disagree {len(conflicting)}{' (' + ', '.join(conflicting) + ')' if conflicting else ''}, not found "
          f"{sum(r.get('localization') == 'not_found' for r in results)}")
    for r in results:
        if r.get("occurrences", 1) > 1:
            print(f"{r['span_id']}: AMBIGUOUS, {r['occurrences']} matches in the PDF on pages {r['ambiguous_pages']}")
    print(page_artifact_report(acquired, results))
    for r in results:
        for c in r.get("corrections", []):
            print(f"{r['span_id']}: span {r['status']}; wording corrected by {c['assessor']}: {c['status']}"
                  f"{' ' + c['level'] + ' ' + c['text_layer'] if c['status'] == 'verified' else ''}")
        for assessor, agree in (r.get("pages_agree") or {}).items():
            if not agree:
                print(f"{r['span_id']}: pages {r['pages']} in the PDF, {assessor} gave {r['pages_given'][assessor]}")
    failed = pdf_failures(acquired)
    if failed:                                    # missing, changed, or without the MD5 that DIP reports
        print(f"PDF missing, MD5 differs from DIP or DIP reports no MD5: {', '.join(failed)}", file=sys.stderr)
        return 1
    return 0


# -- measure ------------------------------------------------------------------------------

def covering(quote: str, chunks: list[dict], caption: str | None = None) -> tuple[list[list[str]], str | None]:
    """Where the span is in the chunks of its document: one run of consecutive chunk ids
    per match (one chunk, or the chunks the match crosses), and the ladder level. The
    chunks are joined in order as in the extracted text, so a match is assigned to exactly
    the chunks its characters fall into. A table cell (``caption``) only counts after an
    occurrence of its caption (``find_all``). More than one run: the quote is ambiguous in
    the document. ([], None) if it is not found."""
    joined, offsets, position = "\n".join(c["text"] for c in chunks), [], 0
    for c in chunks:
        offsets.append(position)
        position += len(c["text"]) + 1
    found = find_all(quote, joined, caption)
    if found is None:
        return [], None
    runs = []
    for start, end in found[1]:
        run = [c["chunk_id"] for c, offset in zip(chunks, offsets) if offset < end and offset + len(c["text"]) > start]
        if run not in runs:
            runs.append(run)
    return runs, found[0]


def ranks(rankings: list[dict], question: str) -> dict:
    """{mode: [chunk_id, ...]} from compare_search output files."""
    out = {}
    for data in rankings:
        for mode, ranked in (data.get("rankings", {}).get(question) or {}).items():
            if isinstance(ranked, list):
                out[mode] = [r["chunk_id"] for r in ranked]
    return out


def span_ranks(runs: list[list[str]], position: dict) -> dict:
    """Ranks of a span from the positions of its chunks: ``lenient`` the best rank of any of
    its chunks, ``strict`` the rank at which all chunks of one match are retrieved (the best
    such match). Every match (run) of an ambiguous quote counts."""
    lenient = [position[c] for run in runs for c in run if c in position]
    strict = [max(position[c] for c in run) for run in runs if run and all(c in position for c in run)]
    return {"lenient": min(lenient, default=None), "strict": min(strict, default=None)}


def question_metrics(question: dict, qrows: list[dict], ranked: list[str], pairs: set, mode: str, k: int) -> dict:
    """Metrics of one question, one search mode and cut-off ``k``. Only spans with a
    relevance assessment count; table cells count as one unit per table (of one document);
    precision counts the chunks of positively relevant spans (relevance >= 1) as relevant; a
    stale figure is a span that is retrieved while a span that supersedes it for the same
    question is not. Every match of an ambiguous quote counts; ``conservative`` repeats the
    headline metrics with ambiguous spans neither hit nor relevant (a lower bound)."""
    def retrieved(r):
        rank = r["ranks"][mode]["lenient"]
        return rank is not None and rank <= k
    assessed = [r for r in qrows if r["relevance"] is not None]

    def headline(hit, spans):
        units = {}
        for r in spans:
            units.setdefault((r.get("doc_id"), r["table_id"]) if r.get("table_id") else r["span_id"], []).append(r)
        unit_relevance = {u: max(r["relevance"] for r in rs) for u, rs in units.items()}
        unit_hit = {u: any(map(hit, rs)) for u, rs in units.items()}
        rel2 = [u for u, v in unit_relevance.items() if v == 2]
        rel1 = [u for u, v in unit_relevance.items() if v >= 1]
        positive = [r for r in spans if r["relevance"] >= 1]
        facts = {}
        for r in positive:
            facts[r["fact_id"]] = facts.get(r["fact_id"], False) or hit(r)
        counted_by, proposals = required_facts(question)
        met_by = {a: [any(facts.get(f) for f in alternatives) for alternatives in req] for a, req in proposals.items()}
        met = met_by.get(counted_by, [])
        relevant = {c for r in positive if hit is retrieved or not r.get("ambiguous") for run in r["chunk_runs"]
                    for c in run}
        top = ranked[:k]
        return {"recall_rel2": [sum(unit_hit[u] for u in rel2), len(rel2)],
                "recall_rel1": [sum(unit_hit[u] for u in rel1), len(rel1)],
                "fact_recall": [sum(facts.values()), len(facts)],
                "required_facts_met": [sum(met), len(met)],
                "required_facts_by": counted_by,
                "required_facts_met_by": {a: [sum(m), len(m)] for a, m in met_by.items()},
                "answer_coverage": bool(met) and all(met),
                "precision_lower_bound": [sum(c in relevant for c in top), len(top)]}

    out = headline(retrieved, assessed)
    conservative = headline(lambda r: retrieved(r) and not r.get("ambiguous"), assessed)
    by_id = {r["span_id"]: r for r in qrows}
    out["stale_figure_only"] = sorted({older for older, newer in pairs if older in by_id and newer in by_id
                                       and retrieved(by_id[older]) and not retrieved(by_id[newer])})
    out["unassessed_spans"] = len(qrows) - len(assessed)
    out["ambiguous_spans"] = sorted(r["span_id"] for r in qrows if r.get("ambiguous"))
    out["conservative"] = {key: conservative[key] for key in ("recall_rel2", "recall_rel1", "fact_recall",
                                                             "required_facts_met", "answer_coverage",
                                                             "precision_lower_bound")}
    return out


def measure(args) -> int:
    gold, out = Path(args.gold), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    problems = validate(gold) + manifest_problems(gold)
    if problems:
        print("gold files invalid:\n" + "\n".join(problems), file=sys.stderr)
        return 2
    questions = json.loads((gold / "questions.json").read_text(encoding="utf-8"))["questions"]
    rankings = [json.loads(Path(p).read_text(encoding="utf-8")) for p in args.rankings]
    expected = [m.strip() for m in args.modes.split(",") if m.strip()]
    problems = ([f"unknown mode {m!r}" for m in expected if m not in KNOWN_MODES]
                + ranking_problems(rankings, questions, expected))
    if problems:
        print("rankings incomplete or invalid:\n" + "\n".join(problems), file=sys.stderr)
        return 2
    ctx = context(args.store, None)
    index = DocumentIndex(ctx.directory, scope=ctx.scope)
    documents = {d["doc_id"]: d for d in json.loads((gold / "documents.json").read_text(encoding="utf-8"))["documents"]}
    spans, basis, confirmed = evaluation_set(gold)
    verification = {r["span_id"]: r for r in load_jsonl(Path(args.verification))} if args.verification else {}
    chunk_config = ChunkConfig()
    digest = service.processing_digest(ExtractionConfig(), chunk_config)

    stored_digest = {d["sha256"]: d["processing_digest"] for d in index.documents()}
    docs = {}
    for doc_id, doc in documents.items():
        original = doc["text_original"]
        holder, retrieval = ctx.find_original(original["retrieval_id"], authority=AUTHORITY)
        _, content = holder.read(retrieval.retrieval_id, authority=AUTHORITY, current=current_restrictions(retrieval))
        rendition = json.loads(content).get("text") or ""
        extraction = extract(content, retrieval.content_type, retrieval.record_id)
        extracted = "\n".join(b.text for b in extraction.blocks)
        stored = index.chunks(retrieval.sha256)
        rechunked = chunk(extraction.blocks, source_sha256=retrieval.sha256, config=chunk_config,
                          processing_digest=digest)
        docs[doc_id] = {"type": doc["type"], "rendition": rendition, "extracted": extracted, "chunks": stored,
                        "sha256_matches": retrieval.sha256 == original["sha256"],
                        "text_sha256": hashlib.sha256(content).hexdigest(), "retrieval_id": retrieval.retrieval_id,
                        "rechunk_identical_text": [c["text"] for c in stored] == [c.text for c in rechunked],
                        "rechunk_identical_ids": [c["chunk_id"] for c in stored] == [c.chunk_id for c in rechunked],
                        "stored_processing_digest": stored_digest.get(retrieval.sha256)}
    changed = [doc_id for doc_id, d in docs.items() if not d["sha256_matches"]]
    if changed:                                   # the corpus copy is not the one the gold was labelled on
        print(f"text originals differ from documents.json: {', '.join(changed)}", file=sys.stderr)
        return 2

    rows = []
    for span in spans:
        d = docs[span["doc_id"]]
        v = verification.get(span["span_id"])
        row = {"span_id": span["span_id"], "fact_id": span["fact_id"], "doc_id": span["doc_id"],
               "table_id": (span.get("table") or {}).get("id"), "confirmed": span["span_id"] in confirmed,
               "question_ids": span["question_ids"],
               "speaker": span["speaker"]["role"], "stichtag": span["stichtag"],
               "pdf": v["status"] if v else "not_checked",
               "pdf_level": " ".join(x for x in ((v or {}).get("level"), (v or {}).get("text_layer")) if x) or None,
               "pdf_pages": (v or {}).get("pages"), "pdf_occurrences": (v or {}).get("occurrences"),
               "pdf_location": (v or {}).get("localization") or ("not_classified" if v else "not_checked"),
               "pdf_class": (v or {}).get("match_class") or ("not_classified" if v else "not_checked")}
        caption = caption_of(span)
        hit = find(span["quote"], d["rendition"], caption)
        row["rendition"] = hit[0] if hit else None
        hit = find(span["quote"], d["extracted"], caption)
        row["extraction"] = hit[0] if hit else None
        runs, level = covering(span["quote"], d["chunks"], caption)
        row["chunk_runs"], row["chunk_level"] = runs, level
        row["chunks"] = runs[0] if runs else []           # the first match; every run counts for the ranks
        row["ambiguous"] = len(runs) > 1
        row["chunk"] = "single" if len(row["chunks"]) == 1 else ("split" if runs else "missing")
        texts = ["\n".join(c["text"] for c in d["chunks"] if c["chunk_id"] in run) for run in runs]
        missing = sorted({a for text in texts for a in span["context_anchors"] if find(a, text) is None})
        row["context"] = ("not_needed" if not span["needs_context"] else
                          ("in_chunk" if not missing else "lost")) if runs else None
        row["context_missing"] = missing
        role = span["speaker"]["role"]
        row["speaker_cue_in_chunk"] = all(any(cue in compact(text) for cue in CUES.get(role, ())) for text in texts) \
            if runs else None
        prior = DOC_TYPE_ROLE.get(d["type"])
        row["doc_type_role"] = prior
        row["doc_type_misleads"] = prior is not None and prior != role
        rows.append(row)

    relevance = {}
    for r in load_jsonl(gold / "adjudications.jsonl"):
        if r["field"] == "relevance":
            relevance.setdefault(r["span_id"], {})[r["assessor"]] = r["value"]
    for row in rows:
        by = relevance.get(row["span_id"], {})
        row["relevance_assessments"] = by
        row["relevance_by"] = next((a for a in PRECEDENCE if a in by), None)
        row["relevance"] = by[row["relevance_by"]] if row["relevance_by"] else None     # unassessed: not counted

    by_question, metrics = {}, {}
    pairs = supersession(spans)
    for q in questions:
        qid = q["id"]
        qrows = [r for r in rows if qid in r["question_ids"]]
        metrics[qid] = {}
        for mode, ranked in ranks(rankings, qid).items():
            position = {cid: i + 1 for i, cid in enumerate(ranked[:SCAN])}
            for r in qrows:
                # ``ranks`` keeps the last question's ranks (compared by the restore test); a span
                # of several questions has its ranks for each question in ``ranks_by_question``
                r.setdefault("ranks", {})[mode] = span_ranks(r["chunk_runs"], position)
                r.setdefault("ranks_by_question", {}).setdefault(qid, {})[mode] = r["ranks"][mode]
            metrics[qid][mode] = {k: question_metrics(q, qrows, ranked, pairs, mode, k) for k in KS}
        by_question[qid] = [r["span_id"] for r in qrows]

    for r in rows:
        r["classification_by_question"] = {
            qid: {mode: {str(k): classify({**r, "ranks": per}, mode, k) for k in KS} for mode in per}
            for qid, per in r.get("ranks_by_question", {}).items()}
        # Preserve the historical restore fields; reports use question-specific ranks below.
        r["classification"] = {}
        for mode in sorted({m for q in metrics.values() for m in q}):
            if mode not in r.get("ranks", {}):
                continue
            r["classification"][mode] = {str(k): classify(r, mode, k) for k in KS}

    summary = {"spans": len(rows), "span_question_pairs": sum(len(r["question_ids"]) for r in rows),
               "pdf": count(rows, "pdf"), "pdf_location": count(rows, "pdf_location"),
               "pdf_class": count(rows, "pdf_class"),
               "rendition": count(rows, "rendition"), "extraction": count(rows, "extraction"),
               "chunk": count(rows, "chunk"), "context": count(rows, "context"),
               "speaker_cue_in_chunk": count(rows, "speaker_cue_in_chunk"),
               "doc_type_misleads": sum(r["doc_type_misleads"] for r in rows),
               "confirmed": sum(r["confirmed"] for r in rows),
               "ambiguous": sorted((r["span_id"] for r in rows if r["ambiguous"] or (r["pdf_occurrences"] or 1) > 1),
                                   key=lambda x: int(x[1:]) if x[1:].isdigit() else 0),
               "unassessed": sum(r["relevance"] is None for r in rows)}
    result = {"format": FORMAT, "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "basis": basis, "gold_manifest": manifest(gold),
              "inputs": {"store": str(args.store),
                         # the SHA-256 of every rankings file: two measurements are on the same rankings
                         # only if these agree (scripts/gold_error_analysis.py checks it)
                         "rankings": [{"file": Path(p).name, "sha256": hashlib.sha256(Path(p).read_bytes()).hexdigest(),
                                       "model": r.get("model")} for p, r in zip(args.rankings, rankings)],
                         "verification": bool(verification), "corpus_sha256": args.corpus_sha256},
              "pipeline": {"processing_digest": digest, "chunker": CHUNKER_VERSION,
                           "documents": {k: {x: v[x] for x in ("sha256_matches", "text_sha256", "retrieval_id",
                                                                "rechunk_identical_text", "rechunk_identical_ids",
                                                                "stored_processing_digest")}
                                         for k, v in docs.items()}},
              "summary": summary, "metrics": metrics, "spans": rows}
    (out / "results.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "report.md").write_text(render(result, questions), encoding="utf-8")
    print(f"{len(rows)} spans measured ({basis}); report: {out / 'report.md'}")
    return 0


def classify(row: dict, mode: str, k: int) -> dict:
    """First failing stage (miss) plus risk flags that also apply to hits."""
    if row["pdf"] == "unverified":
        cause = "unverified"
    elif row["rendition"] is None:
        cause = "source_rendition"
    elif row["extraction"] is None:
        cause = "extraction"
    elif row["chunk"] == "missing":
        cause = "chunking"
    else:
        rank = row["ranks"][mode]["lenient"]
        cause = "hit" if rank is not None and rank <= k else ("ranking" if rank is not None else "retrieval")
    risks = []
    if row["chunk"] == "split":
        risks.append("chunk_boundary")
    if row["context"] == "lost":
        risks.append("context_loss")
    if row["speaker_cue_in_chunk"] is False:
        risks.append("speaker_cue_missing")
    if row["doc_type_misleads"]:
        risks.append("doc_type_speaker_mismatch")
    return {"outcome": cause, "risks": risks}


def count(rows: list[dict], key: str) -> dict:
    out: dict = {}
    for r in rows:
        value = str(r[key])
        out[value] = out.get(value, 0) + 1
    return out


def render(result: dict, questions: list[dict]) -> str:
    s, lines = result["summary"], []
    lines += [f"# Gold-standard evaluation ({result['basis']})", "",
              f"Created {result['created_at']} · chunker {result['pipeline']['chunker']} · processing digest "
              f"`{result['pipeline']['processing_digest'][:16]}` · gold manifest "
              f"`{hashlib.sha256(json.dumps(result['gold_manifest'], sort_keys=True).encode()).hexdigest()[:16]}`", "",
              "> Recall is measured against the labelled documents only (see `eval/gold/v1/README.md`); "
              "it is not a statement about retrieval completeness for the corpus. Precision counts chunks "
              "outside the labelled spans as not relevant and is therefore a lower bound.", "",
              "## Stages (all spans)", "", "| stage | result |", "| --- | --- |"]
    for key, label in (("pdf", "PDF: wording in the text layer (status, rule of 28.10)"),
                       ("pdf_location", "PDF: location (only a single match is one)"),
                       ("rendition", "DIP text rendition (quote integrity)"),
                       ("extraction", "extracted text (current code)"), ("chunk", "chunks"),
                       ("context", "context anchors in the same chunk"),
                       ("speaker_cue_in_chunk", "speaker cue in the chunk")):
        lines.append(f"| {label} | " + ", ".join(f"{k}: {v}" for k, v in sorted(s[key].items())) + " |")
    if "pdf_class" in s:                          # separate from the row above (owner decision 30.10)
        lines.append("| PDF match class (separate; page headers and footers) | "
                     + ", ".join(f"{k}: {v}" for k, v in sorted(s["pdf_class"].items())) + " |")
    lines.append(f"| document type would mislabel the speaker | {s['doc_type_misleads']} of {s['spans']} |")
    lines.append(f"| confirmed by the owner | {s['confirmed']} of {s['spans']} |")
    lines.append(f"| quote matches more than once (every match counts for the ranks) | "
                 f"{', '.join(s['ambiguous']) or '–'} |")
    lines.append(f"| without relevance assessment (not counted) | {s['unassessed']} |")
    docs = result["pipeline"]["documents"]
    lines += ["", f"Re-extraction and re-chunking with the current code reproduce the stored chunk texts for "
              f"{sum(d['rechunk_identical_text'] for d in docs.values())}/{len(docs)} documents "
              f"(identical chunk ids: {sum(d['rechunk_identical_ids'] for d in docs.values())}/{len(docs)}; chunk ids "
              f"hash the processing digest, which includes the installed Docling version: stored "
              f"{', '.join(sorted({(d['stored_processing_digest'] or '?')[:12] for d in docs.values()}))}, current "
              f"{result['pipeline']['processing_digest'][:12]}).", ""]
    lines += ["## Retrieval per question", ""]
    for q in questions:
        counted_by, proposals = required_facts(q)
        lines += [f"### {q['id']}: {q['question']}", "",
                  f"Required facts: the list proposed by {counted_by or '–'} counts"
                  + (f"; met by the others at k=10: " + ", ".join(
                      f"{a} {m['required_facts_met_by'][a][0]}/{m['required_facts_met_by'][a][1]} ({mode})"
                      for mode, per in result["metrics"].get(q["id"], {}).items() for m in [per.get(10) or per.get("10")]
                      if m for a in sorted(proposals) if a != counted_by) if len(proposals) > 1 else "") + ". "
                  "Table cells count as one unit per table.", "",
                  "| mode | k | recall rel=2 | recall rel≥1 | fact recall | "
                  "required facts | precision (lower bound) | stale figure only |", "| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |"]
        for mode, per in result["metrics"].get(q["id"], {}).items():
            for k, m in per.items():
                f = lambda pair: f"{pair[0]}/{pair[1]}"
                lines.append(f"| {mode} | {k} | {f(m['recall_rel2'])} | {f(m['recall_rel1'])} | {f(m['fact_recall'])} | "
                             f"{f(m['required_facts_met'])} | {f(m['precision_lower_bound'])} | "
                             f"{', '.join(m['stale_figure_only']) or '–'} |")
        lines.append("")
        changed = [f"{mode} k={k} {key.replace('_', ' ')} {m[key][0]}/{m[key][1]} -> {c[0]}/{c[1]}"
                   for mode, per in result["metrics"].get(q["id"], {}).items() for k, m in per.items()
                   for key, c in (m.get("conservative") or {}).items() if key != "answer_coverage" and c != m[key]]
        ambiguous = sorted({x for per in result["metrics"].get(q["id"], {}).values() for m in per.values()
                            for x in m.get("ambiguous_spans", [])})
        if ambiguous:
            lines += [f"Ambiguous quotes ({', '.join(ambiguous)}) count with every match above. Not counting them "
                      f"(conservative): " + ("; ".join(changed) if changed else "no metric changes") + ".", ""]
    lines += ["## Every span–question pair (k = 10)", "",
              f"{s['spans']} unique spans; {sum(len(r['question_ids']) for r in result['spans'])} span–question pairs. "
              "These counts precede the per-question table-unit collapsing used in recall denominators. "
              "Ranks are question-specific; unavailable historical question ranks are shown as unknown.", "",
              "Relevance: the value that counts, by whom, and differing assessments in "
              "brackets.", "", "| span | question | doc | speaker | relevance | PDF | rendition | extraction | chunk | "
              "context | ranks (lenient) | outcome @10 | risks |",
              "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in result["spans"]:
        others = [f"{a} {v}" for a, v in sorted(r["relevance_assessments"].items())
                  if a != r["relevance_by"] and v != r["relevance"]]
        relevance = (f"{r['relevance']} {r['relevance_by']}" if r["relevance_by"] else "unassessed") + \
            (f" ({', '.join(others)})" if others else "")
        for qid in r["question_ids"]:
            per = r.get("ranks_by_question", {}).get(qid)
            if per is None:
                per = r.get("ranks", {}) if len(r["question_ids"]) == 1 else {}
            classes = {m: classify({**r, "ranks": per}, m, 10) for m in per}
            modes = sorted(per)
            ranks_text = "; ".join(f"{m} {per[m]['lenient'] or '>50'}" for m in modes) or "unknown"
            outcome = "; ".join(f"{m}: {classes[m]['outcome']}" for m in modes) or "unknown"
            risks = sorted({x for m in modes for x in classes[m]["risks"]})
            lines.append(f"| {r['span_id']} | {qid} | {r['doc_id']} | {r['speaker']} | {relevance} | "
                         f"{r['pdf']}"
                         f"{' ' + r['pdf_level'] if r['pdf_level'] else ''}"
                         f"{' AMBIGUOUS' if r.get('pdf_location') == 'ambiguous' else ''} | {r['rendition'] or 'missing'} | "
                         f"{r['extraction'] or 'missing'} | {r['chunk']} | {r['context'] or '–'}"
                         f"{' (' + ', '.join(r['context_missing']) + ')' if r['context_missing'] else ''} | {ranks_text} | "
                         f"{outcome} | {', '.join(risks) or '–'} |")
    lines += ["", "Not measured in phase 1: speaker, Stichtag and semantic errors in generated reports (needs report "
              "runs with a model, decision D7). `doc_type_speaker_mismatch` and `speaker_cue_missing` are retrieval-level "
              "risks, not observed errors."]
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="gold-standard evaluation of the document pipeline")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("validate")
    p.add_argument("--gold", required=True)
    p.add_argument("--write-manifest", action="store_true", help="(re)write MANIFEST.sha256 after a valid check")
    p = sub.add_parser("verify-pdfs")
    p.add_argument("--store", required=True, help="evaluation store with the official PDFs")
    p.add_argument("--gold", required=True)
    p.add_argument("--out", required=True)
    p = sub.add_parser("measure")
    p.add_argument("--store", required=True, help="a COPY of the frozen corpus store")
    p.add_argument("--gold", required=True)
    p.add_argument("--rankings", action="append", default=[], help="compare_search.py output (repeatable)")
    p.add_argument("--verification", help="verification.jsonl from verify-pdfs")
    p.add_argument("--corpus-sha256", help="SHA-256 of the corpus archive the store was unpacked from (recorded and "
                                            "checked against documents.json by check-report)")
    p.add_argument("--modes", default=",".join(FULL_TEXT_MODES),
                   help="search modes every question must have in the rankings (comma-separated; "
                        f"default {','.join(FULL_TEXT_MODES)})")
    p.add_argument("--out", required=True)
    p = sub.add_parser("check-report", help="do the files of a run belong to these gold files, corpus and PDFs?")
    p.add_argument("--gold", required=True)
    p.add_argument("--dir", required=True, help="DIR with verification.jsonl, pdfs.json and run-1/results.json")
    args = parser.parse_args(argv)
    if args.command == "validate":
        gold, notes = Path(args.gold), []
        problems = validate(gold, notes)
        for note in notes:
            print(f"note: {note}")
        if problems:
            print("\n".join(problems))
            return 1
        files = manifest(gold)
        if args.write_manifest:
            (gold / "MANIFEST.sha256").write_text("".join(f"{h}  {n}\n" for n, h in files.items()), encoding="utf-8")
        problems = manifest_problems(gold)
        if problems:
            print("\n".join(problems))
            return 1
        print(f"{gold}: valid, {len(files)} files match MANIFEST.sha256")
        return 0
    if args.command == "verify-pdfs":
        if shutil.which("pdftotext") is None:
            print("pdftotext (poppler-utils) is required", file=sys.stderr)
            return 2
        return verify_pdfs(args)
    if args.command == "check-report":
        folder = Path(args.dir)
        problems = report_problems(Path(args.gold), load_jsonl(folder / "verification.jsonl"),
                                   json.loads((folder / "pdfs.json").read_text(encoding="utf-8")),
                                   json.loads((folder / "run-1" / "results.json").read_text(encoding="utf-8")))
        print("\n".join(problems) or "report belongs to these gold files, this corpus and these PDFs")
        return 1 if problems else 0
    return measure(args)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
