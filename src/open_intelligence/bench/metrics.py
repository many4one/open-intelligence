"""Score a run against a reference set, and compare runs.

What is measured automatically, and what it means:

- **Source quality** (deterministic): share of statements whose quotation is verified in the
  corpus text; invented quotations (``not_found``), wrong pages, wrong documents, resolved byte
  offsets. An unverified quotation is never counted as evidence for anything.
- **Coverage of the reference** (deterministic, a proxy): a reference statement counts as
  ``covered`` when a model statement cites verified text that overlaps one of the reference's
  evidence passages and the reference's numbers occur in that model statement; ``evidence_only``
  when the passage is cited but a number is missing or different; else ``missed``. This shows
  that the model found the passage and reproduced its figures. It does not show that the
  model's wording is correct: that is the manual rating.
- **Attribution for question answering**: for every reference statement a question needs, whether
  its evidence was inside the text given to the model (``provided``) and whether the answer used
  it. ``not_provided`` is a loss of the retrieval step, ``provided_not_used`` a loss of the model.
  The two are never added up.
- **Factual quality** needs a person: ``ratings`` (correct, partly, incorrect, unsupported) per
  model statement. Without ratings the result says ``not_rated``; nothing is inferred.
- **Operation**: seconds, tokens, tokens per second, memory, cost, and agreement between repeats.

Model statements outside the reference are reported as ``outside_reference``: they may be
correct additions or errors; only a rating decides.
"""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import re

from open_intelligence.research.verify import numbers as number_tokens

RATINGS = ("correct", "partly", "incorrect", "unsupported")
MIN_OVERLAP = 0.5      # share of the shorter passage that must overlap


def load_reference(path: Path) -> list[dict]:
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def load_ratings(path: Path | None, run_id: str) -> dict[str, dict]:
    """Latest rating per statement of ``run_id`` from an append-only JSON-lines file."""
    ratings = {}
    if path is None or not Path(path).is_file():
        return ratings
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            entry = json.loads(line)
            if entry.get("run_id") == run_id and entry.get("rating") in RATINGS:
                ratings[entry["statement_id"]] = entry
    return ratings


def _overlap(a: tuple[int, int], b: tuple[int, int]) -> float:
    shared = min(a[1], b[1]) - max(a[0], b[0])
    shorter = min(a[1] - a[0], b[1] - b[0])
    return shared / shorter if shared > 0 and shorter > 0 else 0.0


def _span(evidence: dict) -> tuple[int, int] | None:
    if evidence.get("char_start") is None:
        return None
    return evidence["char_start"], evidence["char_end"]


def _reference_numbers(reference: dict) -> set[str]:
    found = set()
    for number in reference.get("numbers") or []:
        found |= number_tokens(str(number.get("value") or ""))
    return {t for t in found if len(t) >= 2} or found


def _statement_numbers(statement: dict) -> set[str]:
    text = " ".join([statement.get("text") or ""] + [str(n.get("value") or "") for n in statement.get("numbers") or []])
    return number_tokens(text)


def source_quality(statements: list[dict]) -> dict:
    status = Counter(s["evidence"]["status"] for s in statements)
    total = len(statements)
    valid = sum(s["evidence"]["valid"] for s in statements)

    def share(count):
        return round(count / total, 3) if total else None
    unsupported = []
    for s in statements:
        if s["evidence"]["valid"]:
            missing = sorted(_statement_numbers(s) - number_tokens(s["quote"]) - number_tokens(" ".join(s.get("dates") or [])))
            if missing:
                unsupported.append({"id": s["id"], "numbers_not_in_quote": missing})
    return {"statements": total, "quotation_verified": valid, "quotation_verified_share": share(valid),
            "verbatim_exact": status.get("exact", 0), "after_normalization": status.get("normalized", 0) + status.get("loose", 0),
            "invented_or_not_found": status.get("not_found", 0), "invented_share": share(status.get("not_found", 0)),
            "wrong_page": status.get("wrong_page", 0), "wrong_document": status.get("wrong_document", 0) + status.get("unknown_document", 0),
            "no_or_too_short_quote": status.get("no_quote", 0) + status.get("too_short", 0),
            "page_correct_share": share(valid),
            "byte_offsets_resolved": sum(s["evidence"]["byte_start"] is not None for s in statements),
            "ambiguous_location": sum(s["evidence"]["valid"] and s["evidence"]["occurrences"] > 1 for s in statements),
            "unbelegt": total - valid,
            "numbers_not_in_own_quote": unsupported,
            "note": "verified = the corpus text contains the quotation on the stated page; says nothing about meaning or truth"}


def match_reference(statements: list[dict], reference: list[dict], doc_ids: set[str]) -> list[dict]:
    """One row per reference statement of the run's documents: covered / evidence_only / missed."""
    rows = []
    for ref in reference:
        passages = [e for e in ref["evidence"] if e["doc_id"] in doc_ids and e.get("char_start") is not None]
        if not passages:
            continue
        citing = []
        for statement in statements:
            span = _span(statement["evidence"]) if statement["evidence"]["valid"] else None
            doc = statement["evidence"].get("doc_id")
            if span and any(p["doc_id"] == doc and _overlap(span, (p["char_start"], p["char_end"])) >= MIN_OVERLAP
                            for p in passages):
                citing.append(statement)
        wanted = _reference_numbers(ref)
        with_numbers = [s for s in citing if wanted <= (_statement_numbers(s) | number_tokens(s["quote"]))]
        stated = [s for s in citing if wanted <= _statement_numbers(s)]
        status = "covered" if stated else "evidence_only" if citing else "missed"
        speakers = {s["speaker"] for s in (stated or citing)}
        rows.append({"reference_id": ref["id"], "doc_id": ref["doc_id"], "status": status, "is_table": ref.get("is_table", False),
                     "needs_uncertainty": ref.get("needs_uncertainty", False), "reference_speaker": ref.get("speaker"),
                     "model_statements": [s["id"] for s in citing],
                     "numbers_expected": sorted(wanted), "numbers_only_in_quote": bool(with_numbers) and not stated,
                     "speaker_matches": None if not citing or not ref.get("speaker") else ref["speaker"] in speakers,
                     "uncertainty_marked": None if not citing else any(s["uncertainty"] != "none" for s in citing)})
    return rows


def _rate(rows: list[dict], predicate=lambda r: True) -> dict:
    chosen = [r for r in rows if predicate(r)]
    counts = Counter(r["status"] for r in chosen)
    return {"reference_statements": len(chosen), "covered": counts.get("covered", 0),
            "evidence_only": counts.get("evidence_only", 0), "missed": counts.get("missed", 0),
            "covered_share": round(counts.get("covered", 0) / len(chosen), 3) if chosen else None}


def factual_quality(statements: list[dict], ratings: dict[str, dict]) -> dict:
    rated = [ratings[s["id"]]["rating"] for s in statements if s["id"] in ratings]
    counts = Counter(rated)
    return {"rated": len(rated), "not_rated": len(statements) - len(rated),
            **{name: counts.get(name, 0) for name in RATINGS},
            "correct_share_of_rated": round(counts.get("correct", 0) / len(rated), 3) if rated else None,
            "status": "rated in full" if rated and len(rated) == len(statements) else
                      "partly rated" if rated else "not_rated: factual correctness needs a manual rating"}


def attribution(record: dict, reference: list[dict], rows: list[dict], question: dict | None) -> dict | None:
    """Question answering only: for every reference statement the question needs, was its
    evidence in the provided context, and did the answer use it?"""
    if "question" not in record:
        return None
    qid = record["question"]["id"]
    ranges = record["context"].get("ranges") or []
    by_id = {r["reference_id"]: r for r in rows}
    items = []
    for ref in reference:
        need = (ref.get("questions") or {}).get(qid)
        if need not in ("must", "should") or ref["id"] not in by_id:
            continue
        provided = any(c["doc_id"] == e["doc_id"] and c["char_start"] <= e["char_start"] and e["char_end"] <= c["char_end"]
                       for e in ref["evidence"] if e.get("char_start") is not None for c in ranges)
        used = by_id[ref["id"]]["status"] in ("covered", "evidence_only")
        outcome = ("used" if provided else "used_but_not_in_recorded_context") if used else \
                  ("provided_not_used" if provided else "not_provided")
        items.append({"reference_id": ref["id"], "need": need, "provided": provided, "used": used, "outcome": outcome,
                      "coverage": by_id[ref["id"]]["status"]})
    counts = Counter(i["outcome"] for i in items)
    groups = []
    for group in (question or {}).get("must_groups") or []:
        members = [i for i in items if i["reference_id"] in group["alternatives"]]
        met = any(i["used"] for i in members)
        groups.append({"id": group["id"], "alternatives": group["alternatives"],
                       "outcome": "used" if met else "provided_not_used" if any(i["provided"] for i in members)
                       else "not_provided"})
    group_counts = Counter(g["outcome"] for g in groups)
    return {"question_id": qid, "needed_statements": len(items), "used": counts.get("used", 0) + counts.get("used_but_not_in_recorded_context", 0),
            "provided_not_used": counts.get("provided_not_used", 0), "not_provided": counts.get("not_provided", 0),
            "reading": "not_provided = lost before the model (retrieval/selection); provided_not_used = lost by the model",
            "must_groups": {"total": len(groups), "used": group_counts.get("used", 0),
                            "provided_not_used": group_counts.get("provided_not_used", 0),
                            "not_provided": group_counts.get("not_provided", 0), "groups": groups},
            "items": items}


def score(record: dict, reference: list[dict], *, ratings: dict[str, dict] | None = None,
          questions: list[dict] | None = None) -> dict:
    output = record.get("output") or {}
    statements = output.get("statements") or []
    doc_ids = {d["doc_id"] for d in record["documents"]}
    rows = match_reference(statements, reference, doc_ids)
    if "question" in record:
        qid = record["question"]["id"]
        needed = {r["id"] for r in reference if (r.get("questions") or {}).get(qid) in ("must", "should")}
        scope_rows = [r for r in rows if r["reference_id"] in needed]
    else:
        scope_rows = rows
    cited_reference = {sid for r in rows for sid in r["model_statements"]}
    question = next((q for q in questions or [] if q["id"] == (record.get("question") or {}).get("id")), None)
    tables = _rate(scope_rows, lambda r: r["is_table"])
    hedged = [r for r in scope_rows if r["needs_uncertainty"] and r["model_statements"]]
    speakers = [r for r in scope_rows if r["speaker_matches"] is not None]
    usage = record.get("usage") or {}
    return {
        "run_id": record["run_id"], "method": record["method"], "model": record["model"]["key"],
        "location": record["model"]["location"], "documents": sorted(doc_ids), "status": record["status"],
        "source_quality": source_quality(statements),
        "coverage": {**_rate(scope_rows), "basis": "reference statements of the run's documents"
                     if "question" not in record else "reference statements this question needs (must/should)",
                     "outside_reference": sum(s["evidence"]["valid"] and s["id"] not in cited_reference for s in statements),
                     "outside_reference_ids": [s["id"] for s in statements
                                               if s["evidence"]["valid"] and s["id"] not in cited_reference],
                     "important_additions": sorted(i for i, r in (ratings or {}).items() if r.get("important_addition")
                                                   and i not in cited_reference),
                     "rows": scope_rows},
        "factual_quality": factual_quality(statements, ratings or {}),
        "analytical": {
            "tables": tables,
            "numbers": {"reference_with_numbers": sum(bool(r["numbers_expected"]) for r in scope_rows),
                        "numbers_stated_correctly": sum(bool(r["numbers_expected"]) and r["status"] == "covered" for r in scope_rows),
                        "passage_found_but_number_missing": sum(bool(r["numbers_expected"]) and r["status"] == "evidence_only"
                                                                for r in scope_rows)},
            "uncertainty": {"reference_statements_with_caveat_found": len(hedged),
                            "marked_uncertain_by_model": sum(bool(r["uncertainty_marked"]) for r in hedged)},
            "speaker": {"compared": len(speakers), "matching": sum(bool(r["speaker_matches"]) for r in speakers)},
            "entities": len(output.get("entities") or []), "relations": len(output.get("relations") or []),
            "contradictions_reported": len(output.get("contradictions") or []),
            "entities_with_verified_quote": sum(e["evidence"]["valid"] for e in output.get("entities") or []),
            "relations_with_verified_quote": sum(r["evidence"]["valid"] for r in output.get("relations") or [])},
        "attribution": attribution(record, reference, rows, question),
        "operation": {"seconds": usage.get("seconds"), "requests": usage.get("requests"),
                      "prompt_tokens": usage.get("prompt_tokens"), "completion_tokens": usage.get("completion_tokens"),
                      "output_tokens_per_second": usage.get("output_tokens_per_second"),
                      "input_tokens_per_second": usage.get("input_tokens_per_second"),
                      "model_load_seconds": usage.get("model_load_seconds"),
                      "hidden_reasoning_chars": usage.get("hidden_reasoning_chars"),
                      "memory": usage.get("memory"), "cost_usd": usage.get("cost_usd"),
                      "schema_problems": len(output.get("schema_problems") or []),
                      "error": record.get("error")}}


def _evidence_keys(record: dict) -> set:
    return {(s["evidence"]["doc_id"], s["evidence"]["char_start"] // 200) for s in (record.get("output") or {}).get("statements") or []
            if s["evidence"]["valid"] and s["evidence"]["char_start"] is not None}


def reproducibility(records: list[dict], reference: list[dict]) -> dict:
    """Agreement between repeats of the same test: Jaccard overlap of the covered reference
    statements and of the cited places (200-character cells of the corpus text)."""
    if len(records) < 2:
        return {"runs": len(records), "note": "needs at least two runs of the same test"}
    covered = []
    for record in records:
        rows = match_reference((record.get("output") or {}).get("statements") or [], reference,
                               {d["doc_id"] for d in record["documents"]})
        covered.append({r["reference_id"] for r in rows if r["status"] == "covered"})
    places = [_evidence_keys(r) for r in records]

    def jaccard(sets):
        pairs = [(a, b) for i, a in enumerate(sets) for b in sets[i + 1:]]
        values = [len(a & b) / len(a | b) if a | b else 1.0 for a, b in pairs]
        return round(sum(values) / len(values), 3)
    return {"runs": len(records), "covered_reference_jaccard": jaccard(covered), "cited_places_jaccard": jaccard(places),
            "covered_in_every_run": len(set.intersection(*covered)), "covered_in_any_run": len(set.union(*covered)),
            "identical_raw_replies": len({json.dumps(r.get("raw_replies")) for r in records}) == 1}


def compare(a: dict, b: dict) -> dict:
    """Two scores side by side, with the reference statements only one of them covered."""
    rows_a = {r["reference_id"]: r["status"] for r in a["coverage"]["rows"]}
    rows_b = {r["reference_id"]: r["status"] for r in b["coverage"]["rows"]}
    shared = sorted(set(rows_a) & set(rows_b), key=lambda x: [int(n) if n.isdigit() else n for n in re.split(r"(\d+)", x)])

    def pick(score, *path):
        value = score
        for key in path:
            value = None if value is None else value.get(key)
        return value
    lines = [("Aussagen", ("source_quality", "statements")), ("Zitat verifiziert (Anteil)", ("source_quality", "quotation_verified_share")),
             ("erfundene Zitate", ("source_quality", "invented_or_not_found")), ("falsche Seite", ("source_quality", "wrong_page")),
             ("Referenz abgedeckt", ("coverage", "covered")), ("nur Beleg, Zahl fehlt", ("coverage", "evidence_only")),
             ("Referenz verfehlt", ("coverage", "missed")), ("Abdeckung (Anteil)", ("coverage", "covered_share")),
             ("Tabellen abgedeckt", ("analytical", "tables", "covered")), ("außerhalb der Referenz", ("coverage", "outside_reference")),
             ("manuell: korrekt (Anteil)", ("factual_quality", "correct_share_of_rated")),
             ("Sekunden", ("operation", "seconds")), ("Ausgabe-Tokens/s", ("operation", "output_tokens_per_second")),
             ("Eingabe-Tokens", ("operation", "prompt_tokens")), ("Ausgabe-Tokens", ("operation", "completion_tokens")),
             ("Kosten USD", ("operation", "cost_usd"))]
    return {"a": {"run_id": a["run_id"], "model": a["model"], "method": a["method"]},
            "b": {"run_id": b["run_id"], "model": b["model"], "method": b["method"]},
            "comparable": a["documents"] == b["documents"],
            "table": [{"metric": label, "a": pick(a, *path), "b": pick(b, *path)} for label, path in lines],
            "only_a": [r for r in shared if rows_a[r] == "covered" and rows_b[r] != "covered"],
            "only_b": [r for r in shared if rows_b[r] == "covered" and rows_a[r] != "covered"],
            "both": [r for r in shared if rows_a[r] == "covered" and rows_b[r] == "covered"],
            "neither": [r for r in shared if rows_a[r] != "covered" and rows_b[r] != "covered"]}
