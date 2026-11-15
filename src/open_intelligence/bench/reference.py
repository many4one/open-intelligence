"""Build the bench reference set from the statement catalogue of the 2026-11 review.

Input: ``eval/gold/v2-draft/aussagenkatalog.jsonl`` (statements written from the complete
documents, each with verbatim quotations checked in the PDFs). Gold v1 is not used: it is
comparison material, and its isolated table cells are not units here.

Each reference statement gets, for every quotation, the byte and character range in the corpus
text and the surrounding text (``context``), so a person can check it without opening other
files. A quotation that cannot be resolved stops the build. Every statement starts as
``review: unreviewed``; the owner's decision is recorded separately and is never implied.
"""

from __future__ import annotations

import json
from pathlib import Path

from open_intelligence.bench.corpus import Corpus
from open_intelligence.bench.validate import check_quote

FORMAT = "open-intelligence/bench-reference/v1"
CONTEXT_CHARS = 350
_CAVEAT_KINDS = ("limitation", "assessment", "claim", "position")


class ReferenceError(Exception):
    pass


def _evidence(corpus: Corpus, doc_id: str, quote: dict, *, alternative: bool) -> dict:
    found = check_quote(corpus, doc_id, quote["text"], quote["page"])
    if not found["valid"]:
        raise ReferenceError(f"{doc_id} p. {quote['page']}: quotation not verified ({found['status']}): {quote['text'][:60]}")
    doc = corpus.get(doc_id)
    record = {"doc_id": doc_id, "page": quote["page"], "quote": quote["text"], "status": found["status"],
              "char_start": found["char_start"], "char_end": found["char_end"], "byte_start": found["byte_start"],
              "byte_end": found["byte_end"], "page_break": found["page_break"], "alternative": alternative}
    if found["char_start"] is not None:
        low, high = max(0, found["char_start"] - CONTEXT_CHARS), min(len(doc.text), found["char_end"] + CONTEXT_CHARS)
        record["context"] = doc.text[low:high]
        record["context_char_start"] = low
    return record


def build(catalogue: Path, corpus: Corpus) -> list[dict]:
    reference = []
    for line in Path(catalogue).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        evidence = [_evidence(corpus, item["doc_id"], q, alternative=False) for q in item["quotes"]]
        for other in item.get("alternative_evidence") or []:
            evidence += [_evidence(corpus, other["doc_id"], q, alternative=True) for q in other["quotes"]]
        text = " ".join([item.get("notes") or ""] + list(item.get("context_elements") or []))
        reference.append({
            "id": item["id"], "doc_id": item["doc_id"], "statement": item["statement"], "speaker": item["speaker"],
            "kind": item["kind"], "stichtag_or_period": item.get("stichtag_or_period"), "numbers": item.get("numbers") or [],
            "questions": item.get("questions") or {}, "relations": item.get("relations") or [],
            "context_elements": item.get("context_elements") or [],
            "is_table": "Tabelle" in text,
            "needs_uncertainty": item["kind"] in _CAVEAT_KINDS or any(r.get("type") == "differs_from"
                                                                      for r in item.get("relations") or []),
            "evidence": evidence,
            "source": {"catalogue": "eval/gold/v2-draft/aussagenkatalog.jsonl", "id": item["id"]},
            "review": {"status": "unreviewed", "by": None, "note": "written by one reviewer; owner adjudication pending"}})
    return reference


def write(reference: list[dict], corpus: Corpus, out_dir: Path, catalogue_sha256: str) -> dict:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "reference.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in reference),
                                             encoding="utf-8")
    summary = {"format": FORMAT, "statements": len(reference), "quotations": sum(len(r["evidence"]) for r in reference),
               "quotations_with_byte_range": sum(e["byte_start"] is not None for r in reference for e in r["evidence"]),
               "tables": sum(r["is_table"] for r in reference), "with_caveat": sum(r["needs_uncertainty"] for r in reference),
               "by_document": {d.doc_id: sum(r["doc_id"] == d.doc_id for r in reference) for d in corpus.documents},
               "corpus": corpus.describe(), "catalogue_sha256": catalogue_sha256, "review": "unreviewed"}
    (out_dir / "reference.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return summary
