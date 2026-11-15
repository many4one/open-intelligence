"""Score a run against a reference set, and compare runs.

Four dimensions are kept apart (``score()["dimensions"]``); none stands in for another:

- **Quotation verification** (deterministic, source integrity): for statements, entities and
  relations alike, whether the cited text stands in the corpus text on the stated page; invented
  quotations (``not_found``), wrong pages, wrong documents, resolved byte offsets. Counted with
  one rule for all three kinds and reported per kind. Numbers and dates a statement asserts
  (text, ``numbers``, ``dates``) that are not in its own quotation, and numbers of the summary
  or answer that no verified quotation contains, are listed for review. An unverified quotation
  is never counted as evidence for anything.
- **Content recognition** (deterministic, against the reference, precision-like): of the
  reference statements whose passage the model cited, how many it reproduced with all figures
  (by one statement or jointly by several atomic statements), with the right speaker and with
  the caveat marked.
- **Completeness** (deterministic, against the reference, recall-like, a proxy): a reference
  statement is ``covered`` when one model statement cites verified text overlapping one of the
  reference's evidence passages and states all the reference's numbers; ``covered_jointly`` when
  no single statement does but the verified statements citing its passages state them together;
  ``evidence_only`` when a passage is cited but a number is missing; else ``missed``. The
  reference set is frozen and itself incomplete (``eval/bench/reference-v1/LIMITATIONS.md``).
- **Factual correctness**: only a person's rating decides (see below); semantic support stays
  ``not_assessed`` until assessed. Nothing here is inferred from the three measures above.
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


KINDS = ("statements", "entities", "relations")
_DRUCKSACHE = re.compile(r"\b\d{1,2}/\d{3,6}\b")       # document numbers such as 21/7322 are names, not figures


def _tokens(text: str) -> set[str]:
    return number_tokens(_DRUCKSACHE.sub(" ", text or ""))


def _reference_numbers(reference: dict) -> set[str]:
    """Every figure of the curated reference values, single digits included ("3 Meldungen")."""
    found = set()
    for number in reference.get("numbers") or []:
        found |= number_tokens(str(number.get("value") or ""))
    return found


def _statement_numbers(statement: dict) -> set[str]:
    text = " ".join([statement.get("text") or ""] + [str(n.get("value") or "") for n in statement.get("numbers") or []])
    return _tokens(text)


def anchors_not_in_quote(statement: dict) -> dict:
    """Numbers and dates the statement asserts that its own quotation does not contain.

    The quotation is the only support: a date the model wrote into ``dates`` does not support
    a number in the text (that was the earlier error: ``dates`` was subtracted as if it were
    evidence). Dates are compared by their digits; month names are not compared."""
    supported = _tokens(statement.get("quote") or "")
    return {"numbers": sorted(_statement_numbers(statement) - supported),
            "dates": sorted(_tokens(" ".join(statement.get("dates") or [])) - supported)}


def _check_counts(items: list[dict]) -> dict:
    status = Counter(i["evidence"]["status"] for i in items)
    total, verified = len(items), sum(i["evidence"]["valid"] for i in items)
    return {"items": total, "verified": verified, "verified_share": round(verified / total, 3) if total else None,
            "exact": status.get("exact", 0), "after_normalization": status.get("normalized", 0) + status.get("loose", 0),
            "not_found": status.get("not_found", 0), "wrong_page": status.get("wrong_page", 0),
            "wrong_document": status.get("wrong_document", 0) + status.get("unknown_document", 0),
            "no_or_too_short_quote": status.get("no_quote", 0) + status.get("too_short", 0),
            "byte_offsets_resolved": sum(i["evidence"].get("byte_start") is not None for i in items)}


def quotation_checks(output: dict) -> dict:
    """One counting rule for statements, entities and relations; ``all`` equals the run's
    ``checks`` (what ``bench show`` prints), ``by_kind`` keeps the kinds apart."""
    by_kind = {kind: _check_counts([i for i in output.get(kind) or [] if "evidence" in i]) for kind in KINDS}
    every = [i for kind in KINDS for i in output.get(kind) or [] if "evidence" in i]
    return {"all": _check_counts(every), "by_kind": by_kind}


def summary_check(output: dict) -> dict:
    """Numbers in the summary (or answer) that no verified quotation of the output contains.
    The summary is free model text: it is never evidence, and its figures need a verified source."""
    text = output.get("summary") or output.get("answer") or ""
    verified = set()
    for kind in KINDS:
        for item in output.get(kind) or []:
            if (item.get("evidence") or {}).get("valid"):
                verified |= _tokens(item.get("quote") or "")
    numbers = _tokens(text)
    return {"field": "summary" if output.get("summary") else "answer" if output.get("answer") else None,
            "numbers": len(numbers), "numbers_without_verified_quote": sorted(numbers - verified),
            "note": "free model text; a number listed here is not backed by any verified quotation of this run"}


def source_quality(statements: list[dict]) -> dict:
    status = Counter(s["evidence"]["status"] for s in statements)
    total = len(statements)
    valid = sum(s["evidence"]["valid"] for s in statements)

    def share(count):
        return round(count / total, 3) if total else None
    unsupported = []
    for s in statements:
        if s["evidence"]["valid"]:
            missing = anchors_not_in_quote(s)
            if missing["numbers"] or missing["dates"]:
                unsupported.append({"id": s["id"], "numbers_not_in_quote": missing["numbers"],
                                    "dates_not_in_quote": missing["dates"]})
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
    """One row per reference statement of the run's documents:
    covered / covered_jointly / evidence_only / missed (see the module docstring)."""
    rows = []
    for ref in reference:
        passages = [e for e in ref["evidence"] if e["doc_id"] in doc_ids and e.get("char_start") is not None]
        if not passages:
            continue
        citing, cited_passages = [], set()
        for statement in statements:
            span = _span(statement["evidence"]) if statement["evidence"]["valid"] else None
            doc = statement["evidence"].get("doc_id")
            hits = {i for i, p in enumerate(passages)
                    if span and p["doc_id"] == doc and _overlap(span, (p["char_start"], p["char_end"])) >= MIN_OVERLAP}
            if hits:
                citing.append(statement)
                cited_passages |= hits
        wanted = _reference_numbers(ref)
        with_numbers = [s for s in citing if wanted <= (_statement_numbers(s) | number_tokens(s["quote"]))]
        stated = [s for s in citing if wanted <= _statement_numbers(s)]
        together = set().union(*(_statement_numbers(s) for s in citing)) if citing else set()
        status = ("covered" if stated else "covered_jointly" if len(citing) > 1 and wanted <= together
                  else "evidence_only" if citing else "missed")
        speakers = {s["speaker"] for s in (stated or citing)}
        rows.append({"reference_id": ref["id"], "doc_id": ref["doc_id"], "status": status, "is_table": ref.get("is_table", False),
                     "needs_uncertainty": ref.get("needs_uncertainty", False), "reference_speaker": ref.get("speaker"),
                     "model_statements": [s["id"] for s in citing],
                     "passages_cited": len(cited_passages), "passages_total": len(passages),
                     "numbers_expected": sorted(wanted), "numbers_stated": sorted(wanted & together),
                     "numbers_missing": sorted(wanted - together),
                     "numbers_only_in_quote": bool(with_numbers) and not stated and status != "covered_jointly",
                     "speaker_matches": None if not citing or not ref.get("speaker") else ref["speaker"] in speakers,
                     "uncertainty_marked": None if not citing else any(s["uncertainty"] != "none" for s in citing)})
    return rows


def _rate(rows: list[dict], predicate=lambda r: True) -> dict:
    chosen = [r for r in rows if predicate(r)]
    counts = Counter(r["status"] for r in chosen)
    jointly = counts.get("covered_jointly", 0)
    return {"reference_statements": len(chosen), "covered": counts.get("covered", 0), "covered_jointly": jointly,
            "evidence_only": counts.get("evidence_only", 0), "missed": counts.get("missed", 0),
            "covered_share": round(counts.get("covered", 0) / len(chosen), 3) if chosen else None,
            "covered_incl_joint_share": round((counts.get("covered", 0) + jointly) / len(chosen), 3) if chosen else None}


COVERED = ("covered", "covered_jointly")


def recognition(rows: list[dict]) -> dict:
    """Of the reference statements whose passage the model cited: figures, speaker, caveat."""
    found = [r for r in rows if r["model_statements"]]
    hedged = [r for r in found if r["needs_uncertainty"]]
    speakers = [r for r in found if r["speaker_matches"] is not None]
    return {"passage_found": len(found),
            "figures_complete": sum(r["status"] in COVERED for r in found),
            "figures_complete_by_one_statement": sum(r["status"] == "covered" for r in found),
            "figures_complete_jointly": sum(r["status"] == "covered_jointly" for r in found),
            "figures_incomplete": sum(r["status"] == "evidence_only" for r in found),
            "passages_cited": sum(r["passages_cited"] for r in found), "passages_total": sum(r["passages_total"] for r in found),
            "speaker_matching": sum(bool(r["speaker_matches"]) for r in speakers), "speaker_compared": len(speakers),
            "caveat_marked": sum(bool(r["uncertainty_marked"]) for r in hedged), "caveat_needed": len(hedged),
            "note": "only reference statements the model touched; says nothing about the ones it missed (see completeness)"}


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
        used = by_id[ref["id"]]["status"] in COVERED + ("evidence_only",)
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
    coverage = {**_rate(scope_rows), "basis": "reference statements of the run's documents"
                if "question" not in record else "reference statements this question needs (must/should)",
                "outside_reference": sum(s["evidence"]["valid"] and s["id"] not in cited_reference for s in statements),
                "outside_reference_ids": [s["id"] for s in statements
                                          if s["evidence"]["valid"] and s["id"] not in cited_reference],
                "important_additions": sorted(i for i, r in (ratings or {}).items() if r.get("important_addition")
                                              and i not in cited_reference),
                "rows": scope_rows}
    sources, facts = source_quality(statements), factual_quality(statements, ratings or {})
    dimensions = {
        "quotation_verification": {
            "what": "the cited text stands in the stored original on the stated page; not meaning, not truth",
            **quotation_checks(output), "statement_anchors_not_in_quote": sources["numbers_not_in_own_quote"],
            "summary": summary_check(output)},
        "content_recognition": {"what": "reference passages the model cited, reproduced with figures, speaker, caveat",
                                **recognition(scope_rows)},
        "completeness": {"what": "share of the frozen reference covered (a proxy; the reference is itself incomplete)",
                         **{k: v for k, v in coverage.items() if k != "rows"}},
        "factual_correctness": {"what": "manual ratings only; never inferred from the measures above", **facts,
                                "semantic_support": dict(Counter(s.get("semantic_support", "not_assessed")
                                                                 for s in statements))}}
    return {
        "dimensions": dimensions,
        "run_id": record["run_id"], "method": record["method"], "model": record["model"]["key"],
        "location": record["model"]["location"], "documents": sorted(doc_ids), "status": record["status"],
        "source_quality": sources,
        "coverage": coverage,
        "factual_quality": facts,
        "analytical": {
            "tables": tables,
            "numbers": {"reference_with_numbers": sum(bool(r["numbers_expected"]) for r in scope_rows),
                        "numbers_stated_correctly": sum(bool(r["numbers_expected"]) and r["status"] in COVERED for r in scope_rows),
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
        covered.append({r["reference_id"] for r in rows if r["status"] in COVERED})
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
             ("Zitate verifiziert, alle Arten", ("dimensions", "quotation_verification", "all", "verified")),
             ("Zitate geprüft, alle Arten", ("dimensions", "quotation_verification", "all", "items")),
             ("Referenz abgedeckt", ("coverage", "covered")), ("gemeinsam abgedeckt", ("coverage", "covered_jointly")),
             ("nur Beleg, Zahl fehlt", ("coverage", "evidence_only")),
             ("Referenz verfehlt", ("coverage", "missed")), ("Abdeckung (Anteil)", ("coverage", "covered_share")),
             ("Abdeckung inkl. gemeinsam", ("coverage", "covered_incl_joint_share")),
             ("Tabellen abgedeckt", ("analytical", "tables", "covered")), ("außerhalb der Referenz", ("coverage", "outside_reference")),
             ("manuell: korrekt (Anteil)", ("factual_quality", "correct_share_of_rated")),
             ("Sekunden", ("operation", "seconds")), ("Ausgabe-Tokens/s", ("operation", "output_tokens_per_second")),
             ("Eingabe-Tokens", ("operation", "prompt_tokens")), ("Ausgabe-Tokens", ("operation", "completion_tokens")),
             ("Kosten USD", ("operation", "cost_usd"))]
    return {"a": {"run_id": a["run_id"], "model": a["model"], "method": a["method"]},
            "b": {"run_id": b["run_id"], "model": b["model"], "method": b["method"]},
            "comparable": a["documents"] == b["documents"],
            "table": [{"metric": label, "a": pick(a, *path), "b": pick(b, *path)} for label, path in lines],
            "only_a": [r for r in shared if rows_a[r] in COVERED and rows_b[r] not in COVERED],
            "only_b": [r for r in shared if rows_b[r] in COVERED and rows_a[r] not in COVERED],
            "both": [r for r in shared if rows_a[r] in COVERED and rows_b[r] in COVERED],
            "neither": [r for r in shared if rows_a[r] not in COVERED and rows_b[r] not in COVERED]}
