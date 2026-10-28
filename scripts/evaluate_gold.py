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
import bisect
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


def whole_numbers(quote: str, text: str, start: int, end: int) -> bool:
    """A quote that starts or ends with a digit must not cut a number in ``text``
    (``2001 1`` does not match ``2001 14``; ``253`` does not match ``1253``)."""
    if quote[:1].isdigit() and start > 0 and text[start - 1].isalnum():
        return False
    if quote[-1:].isdigit() and re.match(r"\d|[.,]\d", text[end:end + 2]):
        return False
    return True


def find(quote: str, text: str, after: str | None = None) -> tuple[str, int, int] | None:
    """(level, start, end) in ``text`` of the first ladder level that finds ``quote``.
    With ``after`` (a table caption), only a match within TABLE_WINDOW characters after
    the caption counts - so that a short table cell is found in its table."""
    lo, hi = 0, len(text)
    if after is not None:
        anchor = find(after, text)
        if anchor is None:
            return None
        lo, hi = anchor[2], anchor[2] + TABLE_WINDOW
    q1 = normalize(quote, "L1").text
    for level in LEVELS:
        if level == "L3" and "\f" not in text:
            break                                 # no page break: L3 is L2
        if level == "L0":
            haystack, needle, index = text, quote, None
        else:
            n = normalize(text, level)
            haystack, needle, index = n.text, q1, n.index
        position = lo if index is None else bisect.bisect_left(index, lo)
        while (position := haystack.find(needle, position)) >= 0:
            start, end = ((position, position + len(needle)) if index is None
                          else (index[position], index[position + len(needle) - 1] + 1))
            if start >= hi:
                break
            if start >= lo and whole_numbers(quote, text, start, end):
                return level, start, end
            position += 1
    return None


def compact(text: str) -> str:
    return re.sub(r"\s+", "", text or "").casefold()


# -- gold files -----------------------------------------------------------------------------

def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def validate(gold: Path) -> list[str]:
    """Problems in the gold directory (empty list = valid). Checks the rules of schema.json."""
    problems = []
    questions = json.loads((gold / "questions.json").read_text(encoding="utf-8"))["questions"]
    documents = {d["doc_id"]: d for d in json.loads((gold / "documents.json").read_text(encoding="utf-8"))["documents"]}
    qids = {q["id"] for q in questions}
    spans = {}
    for name in ("candidates.jsonl", "gold.jsonl"):
        for record in load_jsonl(gold / name):
            sid = record.get("span_id")
            for key in REQUIRED:
                if key not in record:
                    problems.append(f"{name} {sid}: missing {key}")
            if record.get("status") not in STATUSES:
                problems.append(f"{name} {sid}: status {record.get('status')!r}")
            if name == "gold.jsonl" and record.get("status") != "confirmed":
                problems.append(f"gold.jsonl {sid}: only confirmed spans belong in gold")
            if (record.get("speaker") or {}).get("role") not in ROLES:
                problems.append(f"{name} {sid}: speaker role {record.get('speaker')!r}")
            if not set(record.get("question_ids") or []) <= qids:
                problems.append(f"{name} {sid}: unknown question {record.get('question_ids')}")
            if record.get("doc_id") not in documents:
                problems.append(f"{name} {sid}: unknown document {record.get('doc_id')}")
            if "table" in record and not (record["table"] or {}).get("id"):
                problems.append(f"{name} {sid}: table cell without table id")
            for item in record.get("number_semantics") or []:
                if item.get("kind") not in NUMBER_KINDS:
                    problems.append(f"{name} {sid}: number kind {item.get('kind')!r}")
                if not set(item.get("flags") or []) <= set(NUMBER_FLAGS):
                    problems.append(f"{name} {sid}: number flags {item.get('flags')!r}")
            spans.setdefault(name, {})[sid] = record
    candidates = spans.get("candidates.jsonl", {})
    for sid, record in candidates.items():
        for other in record["supersedes"] + record["superseded_by"]:
            if other not in candidates:
                problems.append(f"candidates.jsonl {sid}: supersession refers to unknown {other}")
    for q in questions:
        facts = {r["fact_id"] for r in candidates.values() if q["id"] in r["question_ids"]}
        for assessor, required in required_facts(q)[1].items():
            for alternatives in required:
                for fact in alternatives:
                    if fact not in facts:
                        problems.append(f"questions.json {q['id']}: required fact {fact} ({assessor}) has no span "
                                        f"for this question")
    for record in load_jsonl(gold / "adjudications.jsonl"):
        if record.get("span_id") not in candidates:
            problems.append(f"adjudications.jsonl: unknown span {record.get('span_id')}")
    return problems


def evaluation_set(gold: Path) -> tuple[list[dict], str]:
    """Confirmed gold spans if any exist, else the candidates (provisional)."""
    confirmed = load_jsonl(gold / "gold.jsonl")
    if confirmed:
        return confirmed, "gold (owner-adjudicated)"
    return [r for r in load_jsonl(gold / "candidates.jsonl") if r["status"] != "rejected"], \
        "PROVISIONAL: candidates, not yet adjudicated"


def manifest(gold: Path) -> dict:
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(gold.iterdir())
            if p.is_file() and p.name != "MANIFEST.sha256"}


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


def verify_pdfs(args) -> int:
    gold, out = Path(args.gold), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    ctx = context(args.store, None)
    store = ctx.originals()
    pdfs = {r.record_id: r for r in store.list(authority=AUTHORITY, provider="dip") if r.record_kind == "drucksache-pdf"}
    documents = json.loads((gold / "documents.json").read_text(encoding="utf-8"))["documents"]
    spans, basis = evaluation_set(gold)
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
                         "pages": text.count("\f") + (0 if text.endswith("\f") else 1), "tool": tool})
    for span in spans:
        layers = texts.get(span["doc_id"])
        entry = {"span_id": span["span_id"], "doc_id": span["doc_id"], "method": "pdftotext text layer",
                 "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        if layers is None:
            entry.update(status="unverified", reason="PDF not acquired")
        else:
            caption = caption_of(span)
            text, hit = layers["reading_order"], find(span["quote"], layers["reading_order"], caption)
            if hit is None:                       # second reading: lines as printed (tables, line-end hyphens)
                layout_hit = find(span["quote"], layers["layout"], caption)
                if layout_hit is not None:
                    text, hit = layers["layout"], layout_hit
                    entry["text_layer"] = "layout"
            if hit is None:
                entry.update(status="unverified", reason="quote not found in the PDF text layer at L0-L3 "
                             "(reading order and layout)",
                             **diagnose(span["quote"], text))
            else:
                level, start, end = hit
                entry.update(status="verified", level=level, pages=sorted({text.count("\f", 0, start) + 1,
                                                                            text.count("\f", 0, end) + 1}),
                             pdf_wording=text[start:end])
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
          f"spans verified in the PDF: {verified}/{len(results)}")
    for r in results:
        for c in r.get("corrections", []):
            print(f"{r['span_id']}: span {r['status']}; wording corrected by {c['assessor']}: {c['status']}"
                  f"{' ' + c['level'] + ' ' + c['text_layer'] if c['status'] == 'verified' else ''}")
        for assessor, agree in (r.get("pages_agree") or {}).items():
            if not agree:
                print(f"{r['span_id']}: pages {r['pages']} in the PDF, {assessor} gave {r['pages_given'][assessor]}")
    return 0


# -- measure ------------------------------------------------------------------------------

def covering(quote: str, chunks: list[dict], caption: str | None = None) -> tuple[list[str], str | None]:
    """Chunk ids that hold the span: one chunk, or the smallest run of up to four
    consecutive chunks (joined as in the extracted text). ([], None) if none. A table
    cell (``caption``) is looked for after the caption, in the caption's chunk or later."""
    if caption is not None:
        first = covering(caption, chunks)[0]
        if not first:
            return [], None
        begin = next(i for i, c in enumerate(chunks) if c["chunk_id"] == first[0])
        for end in range(begin + 1, min(begin + 5, len(chunks)) + 1):
            run = chunks[begin:end]
            hit = find(quote, "\n".join(c["text"] for c in run), caption)
            if hit:                               # the smallest run from the caption on: keep only the chunks needed
                joined, offset, ids = "\n".join(c["text"] for c in run), 0, []
                for c in run:
                    if offset < hit[2] and offset + len(c["text"]) > hit[1]:
                        ids.append(c["chunk_id"])
                    offset += len(c["text"]) + 1
                return ids, hit[0]
        return [], None
    for c in chunks:
        hit = find(quote, c["text"])
        if hit:
            return [c["chunk_id"]], hit[0]
    for width in (2, 3, 4):
        for i in range(len(chunks) - width + 1):
            run = chunks[i:i + width]
            hit = find(quote, "\n".join(c["text"] for c in run))
            if hit:
                return [c["chunk_id"] for c in run], hit[0]
    return [], None


def ranks(rankings: list[dict], question: str) -> dict:
    """{mode: [chunk_id, ...]} from compare_search output files."""
    out = {}
    for data in rankings:
        for mode, ranked in (data.get("rankings", {}).get(question) or {}).items():
            if isinstance(ranked, list):
                out[mode] = [r["chunk_id"] for r in ranked]
    return out


def measure(args) -> int:
    gold, out = Path(args.gold), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    problems = validate(gold)
    if problems:
        print("gold files invalid:\n" + "\n".join(problems), file=sys.stderr)
        return 2
    ctx = context(args.store, None)
    index = DocumentIndex(ctx.directory, scope=ctx.scope)
    questions = json.loads((gold / "questions.json").read_text(encoding="utf-8"))["questions"]
    documents = {d["doc_id"]: d for d in json.loads((gold / "documents.json").read_text(encoding="utf-8"))["documents"]}
    spans, basis = evaluation_set(gold)
    verification = {r["span_id"]: r for r in load_jsonl(Path(args.verification))} if args.verification else {}
    rankings = [json.loads(Path(p).read_text(encoding="utf-8")) for p in args.rankings]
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

    rows = []
    for span in spans:
        d = docs[span["doc_id"]]
        v = verification.get(span["span_id"])
        row = {"span_id": span["span_id"], "fact_id": span["fact_id"], "doc_id": span["doc_id"],
               "table_id": (span.get("table") or {}).get("id"),
               "question_ids": span["question_ids"], "relevance": span.get("relevance_final"),
               "speaker": span["speaker"]["role"], "stichtag": span["stichtag"],
               "pdf": v["status"] if v else "not_checked",
               "pdf_level": " ".join(x for x in ((v or {}).get("level"), (v or {}).get("text_layer")) if x) or None,
               "pdf_pages": (v or {}).get("pages")}
        caption = caption_of(span)
        hit = find(span["quote"], d["rendition"], caption)
        row["rendition"] = hit[0] if hit else None
        hit = find(span["quote"], d["extracted"], caption)
        row["extraction"] = hit[0] if hit else None
        ids, level = covering(span["quote"], d["chunks"], caption)
        row["chunks"], row["chunk_level"] = ids, level
        row["chunk"] = "single" if len(ids) == 1 else ("split" if ids else "missing")
        text = "\n".join(c["text"] for c in d["chunks"] if c["chunk_id"] in ids)
        missing = [a for a in span["context_anchors"] if find(a, text) is None]
        row["context"] = ("not_needed" if not span["needs_context"] else
                          ("in_chunk" if not missing else "lost")) if ids else None
        row["context_missing"] = missing
        role = span["speaker"]["role"]
        row["speaker_cue_in_chunk"] = any(cue in compact(text) for cue in CUES.get(role, ())) if ids else None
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
        row["relevance"] = by[row["relevance_by"]] if row["relevance_by"] else 1

    by_question, metrics = {}, {}
    for q in questions:
        qid = q["id"]
        qrows = [r for r in rows if qid in r["question_ids"]]
        modes = ranks(rankings, qid)
        relevant_chunks = {c for r in qrows for c in r["chunks"]}
        metrics[qid] = {}
        for mode, ranked in modes.items():
            position = {cid: i + 1 for i, cid in enumerate(ranked[:SCAN])}
            per = {}
            for r in qrows:
                found = [position.get(c) for c in r["chunks"]]
                r.setdefault("ranks", {})[mode] = {"lenient": min([p for p in found if p], default=None),
                                                   "strict": max(found) if found and all(found) else None}
            for k in KS:
                def hit(r):
                    rank = r["ranks"][mode]["lenient"]
                    return rank is not None and rank <= k
                units = {}                        # the cells of one table count as one unit
                for r in qrows:
                    units.setdefault(r.get("table_id") or r["span_id"], []).append(r)
                unit_relevance = {u: max(r["relevance"] for r in rs) for u, rs in units.items()}
                unit_hit = {u: any(map(hit, rs)) for u, rs in units.items()}
                rel2 = [u for u, v in unit_relevance.items() if v == 2]
                rel1 = [u for u, v in unit_relevance.items() if v >= 1]
                facts = {}
                for r in qrows:
                    if r["relevance"] >= 1:
                        facts[r["fact_id"]] = facts.get(r["fact_id"], False) or hit(r)
                counted_by, proposals = required_facts(q)
                met_by = {a: [any(facts.get(f) for f in alternatives) for alternatives in req]
                          for a, req in proposals.items()}
                met = met_by.get(counted_by, [])
                top = ranked[:k]
                pairs = [(r, o) for r in qrows for o in qrows if o["span_id"] in
                         next(s for s in spans if s["span_id"] == r["span_id"])["superseded_by"]]
                stale = [r["span_id"] for r, newer in pairs if hit(r) and not hit(newer)]
                per[k] = {"recall_rel2": [sum(unit_hit[u] for u in rel2), len(rel2)],
                          "recall_rel1": [sum(unit_hit[u] for u in rel1), len(rel1)],
                          "fact_recall": [sum(facts.values()), len(facts)],
                          "required_facts_met": [sum(met), len(met)],
                          "required_facts_by": counted_by,
                          "required_facts_met_by": {a: [sum(m), len(m)] for a, m in met_by.items()},
                          "answer_coverage": bool(met) and all(met),
                          "precision_lower_bound": [sum(c in relevant_chunks for c in top), len(top)],
                          "stale_figure_only": stale}
            metrics[qid][mode] = per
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
               "doc_type_misleads": sum(r["doc_type_misleads"] for r in rows)}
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
    lines += ["## Every span (k = 10)", "", "Relevance: the value that counts, by whom, and differing assessments in "
              "brackets.", "", "| span | question | doc | speaker | relevance | PDF | rendition | extraction | chunk | "
              "context | ranks (lenient) | outcome @10 | risks |",
              "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in result["spans"]:
        others = [f"{a} {v}" for a, v in sorted(r["relevance_assessments"].items())
                  if a != r["relevance_by"] and v != r["relevance"]]
        relevance = f"{r['relevance']} {r['relevance_by'] or 'default'}" + (f" ({', '.join(others)})" if others else "")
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
    p.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    if args.command == "validate":
        gold = Path(args.gold)
        problems = validate(gold)
        if problems:
            print("\n".join(problems))
            return 1
        files = manifest(gold)
        if args.write_manifest:
            (gold / "MANIFEST.sha256").write_text("".join(f"{h}  {n}\n" for n, h in files.items()), encoding="utf-8")
        recorded = gold / "MANIFEST.sha256"
        if recorded.exists():
            listed = dict(reversed(line.split("  ", 1)) for line in recorded.read_text().splitlines() if line)
            if listed != files:
                print(f"{gold}: MANIFEST.sha256 does not match the files (run with --write-manifest after a reviewed change)")
                return 1
        print(f"{gold}: valid, {len(files)} files match MANIFEST.sha256" if recorded.exists() else f"{gold}: valid")
        return 0
    if args.command == "verify-pdfs":
        if shutil.which("pdftotext") is None:
            print("pdftotext (poppler-utils) is required", file=sys.stderr)
            return 2
        return verify_pdfs(args)
    return measure(args)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
