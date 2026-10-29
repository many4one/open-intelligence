"""Gold-standard evaluation of the document pipeline: source rendition, extraction,
chunking, context, speaker cues and retrieval ranks, measured against independently
labelled evidence spans (``eval/gold/v1``). The pipeline itself is not changed.

    python scripts/evaluate_gold.py validate --gold eval/gold/v1
    python scripts/evaluate_gold.py verify-pdfs --store EVAL_STORE --gold eval/gold/v1 --out DIR
    python scripts/evaluate_gold.py measure --store CORPUS_COPY --gold eval/gold/v1 \
        --rankings RANKINGS.json [--rankings ...] [--verification DIR/verification.jsonl] --out DIR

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
    owner = {}
    for record in adjudications:
        if record.get("span_id") not in candidates:
            problems.append(f"adjudications.jsonl: unknown span {record.get('span_id')}")
        if record.get("assessor") == "owner":
            key = (record.get("span_id"), record.get("field"))
            if key in owner and owner[key] != record.get("value"):
                problems.append(f"adjudications.jsonl {key[0]}: conflicting owner decisions on {key[1]}")
            owner[key] = record.get("value")
    relevance = {}
    for record in adjudications:
        if record.get("field") == "relevance":
            key = (record.get("span_id"), record.get("assessor"))
            if key in relevance:
                problems.append(f"adjudications.jsonl {key[0]}: more than one relevance by {key[1]}")
            relevance[key] = record.get("value")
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


def pdf_failures(acquired: list[dict]) -> list[str]:
    """Documents whose official PDF is missing, differs from DIP's MD5, or has no MD5 from
    DIP (unknown provenance is not verified provenance)."""
    return [a["doc_id"] for a in acquired if a["status"] != "acquired" or a.get("md5_matches_dip") is not True]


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
        text, tool = pdf_text(content)
        texts[doc["doc_id"]] = {"reading_order": text, "layout": pdf_text(content, layout=True)[0]}
        acquired.append({"doc_id": doc["doc_id"], "status": "acquired", "retrieval_id": retrieval.retrieval_id,
                         "pdf_sha256": retrieval.sha256, "pdf_md5": md5, "dip_pdf_md5": reported,
                         "md5_matches_dip": (md5 == reported) if reported else None,
                         "md5_status": ("verified" if md5 == reported else "differs") if reported else "not reported",
                         "pages": text.count("\f") + (0 if text.endswith("\f") else 1), "tool": tool})
    for span in spans:
        layers = texts.get(span["doc_id"])
        entry = {"span_id": span["span_id"], "doc_id": span["doc_id"], "method": "pdftotext text layer",
                 "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        if layers is None:
            entry.update(status="unverified", reason="PDF not acquired")
        else:
            caption = caption_of(span)
            text, found = layers["reading_order"], find_all(span["quote"], layers["reading_order"], caption)
            if found is None:                     # second reading: lines as printed (tables, line-end hyphens)
                layout_found = find_all(span["quote"], layers["layout"], caption)
                if layout_found is not None:
                    text, found = layers["layout"], layout_found
                    entry["text_layer"] = "layout"
            if found is None:
                entry.update(status="unverified", reason="quote not found in the PDF text layer at L0-L3 "
                             "(reading order and layout)",
                             **diagnose(span["quote"], text))
            else:
                level, ((start, end), *others) = found[0], found[1]
                pages = lambda a, b: sorted({text.count("\f", 0, a) + 1, text.count("\f", 0, b) + 1})
                entry.update(status="verified", level=level, pages=pages(start, end), pdf_wording=text[start:end],
                             occurrences=1 + len(others))
                if others:                        # reported, not resolved: pages of every match
                    entry["ambiguous_pages"] = [pages(a, b) for a, b in found[1]]
                if level == "L3":                 # show what was left out
                    entry["removed_headers"] = [" ".join(text[a:b].split()) for a, b in running_headers(text)
                                                if start <= a < end]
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
            if "pages" in entry:
                entry["pages_agree"] = {a: sorted(p) == entry["pages"] for a, p in given.items()}
        results.append(entry)
    (out / "pdfs.json").write_text(json.dumps({"format": FORMAT, "basis": basis, "documents": acquired},
                                              ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "verification.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in results),
                                            encoding="utf-8")
    verified = sum(r["status"] == "verified" for r in results)
    print(f"PDFs: {sum(a['status'] == 'acquired' for a in acquired)}/{len(acquired)} acquired; "
          f"spans verified in the PDF: {verified}/{len(results)}; unverified: {len(results) - verified}")
    for r in results:
        if r.get("occurrences", 1) > 1:
            print(f"{r['span_id']}: AMBIGUOUS, {r['occurrences']} matches in the PDF on pages {r['ambiguous_pages']}")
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
               "pdf_pages": (v or {}).get("pages"), "pdf_occurrences": (v or {}).get("occurrences")}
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
                r.setdefault("ranks", {})[mode] = span_ranks(r["chunk_runs"], position)
            metrics[qid][mode] = {k: question_metrics(q, qrows, ranked, pairs, mode, k) for k in KS}
        by_question[qid] = [r["span_id"] for r in qrows]

    for r in rows:
        r["classification"] = {}
        for mode in sorted({m for q in metrics.values() for m in q}):
            if mode not in r.get("ranks", {}):
                continue
            r["classification"][mode] = {str(k): classify(r, mode, k) for k in KS}

    summary = {"spans": len(rows),
               "pdf": count(rows, "pdf"), "rendition": count(rows, "rendition"), "extraction": count(rows, "extraction"),
               "chunk": count(rows, "chunk"), "context": count(rows, "context"),
               "speaker_cue_in_chunk": count(rows, "speaker_cue_in_chunk"),
               "doc_type_misleads": sum(r["doc_type_misleads"] for r in rows),
               "confirmed": sum(r["confirmed"] for r in rows),
               "ambiguous": sorted((r["span_id"] for r in rows if r["ambiguous"] or (r["pdf_occurrences"] or 1) > 1),
                                   key=lambda x: int(x[1:]) if x[1:].isdigit() else 0),
               "unassessed": sum(r["relevance"] is None for r in rows)}
    result = {"format": FORMAT, "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "basis": basis, "gold_manifest": manifest(gold),
              "inputs": {"store": str(args.store), "rankings": [{"file": Path(p).name, "model": r.get("model")}
                                                                for p, r in zip(args.rankings, rankings)],
                         "verification": bool(verification)},
              "pipeline": {"processing_digest": digest, "chunker": CHUNKER_VERSION,
                           "documents": {k: {x: v[x] for x in ("sha256_matches", "rechunk_identical_text",
                                                                "rechunk_identical_ids", "stored_processing_digest")}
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
    for key, label in (("pdf", "PDF text layer (official PDF)"), ("rendition", "DIP text rendition"),
                       ("extraction", "extracted text (current code)"), ("chunk", "chunks"),
                       ("context", "context anchors in the same chunk"),
                       ("speaker_cue_in_chunk", "speaker cue in the chunk")):
        lines.append(f"| {label} | " + ", ".join(f"{k}: {v}" for k, v in sorted(s[key].items())) + " |")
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
    lines += ["## Every span (k = 10)", "", "Relevance: the value that counts, by whom, and differing assessments in "
              "brackets.", "", "| span | question | doc | speaker | relevance | PDF | rendition | extraction | chunk | "
              "context | ranks (lenient) | outcome @10 | risks |",
              "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in result["spans"]:
        others = [f"{a} {v}" for a, v in sorted(r["relevance_assessments"].items())
                  if a != r["relevance_by"] and v != r["relevance"]]
        relevance = (f"{r['relevance']} {r['relevance_by']}" if r["relevance_by"] else "unassessed") + \
            (f" ({', '.join(others)})" if others else "")
        modes = sorted(r.get("classification", {}))
        ranks_text = "; ".join(f"{m} {r['ranks'][m]['lenient'] or '>50'}" for m in modes) or "–"
        outcome = "; ".join(f"{m}: {r['classification'][m]['10']['outcome']}" for m in modes) or "–"
        risks = sorted({x for m in modes for x in r["classification"][m]["10"]["risks"]})
        lines.append(f"| {r['span_id']} | {', '.join(r['question_ids'])} | {r['doc_id']} | {r['speaker']} | {relevance} | "
                     f"{r['pdf']}"
                     f"{' ' + r['pdf_level'] if r['pdf_level'] else ''} | {r['rendition'] or 'missing'} | "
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
    p.add_argument("--modes", default=",".join(FULL_TEXT_MODES),
                   help="search modes every question must have in the rankings (comma-separated; "
                        f"default {','.join(FULL_TEXT_MODES)})")
    p.add_argument("--out", required=True)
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
    return measure(args)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
