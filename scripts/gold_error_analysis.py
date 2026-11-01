"""Error analysis of a finished gold measurement - reads files only, calls no model.

Input is what ``evaluate_gold.py measure`` and ``compare_search.py`` already wrote: the
``results.json`` of a measurement, the gold files it was measured on, the rankings files,
and optionally an earlier ``results.json`` with its own gold files (to separate the effect of
changed labels). Output is Markdown, and with ``--provenance`` a JSON record of every input
digest.

Before anything is written, the inputs must prove that they belong together (fail closed,
exit 2): the gold files are valid and match their manifest; the measurement passes
``evaluate_gold.measurement_problems`` (these gold files, these text originals, this corpus);
it records the SHA-256 of its rankings files and they are exactly the files given here; the
rankings pass ``evaluate_gold.ranking_problems`` for the modes of the measurement; every
result names its document (SHA-256) and one chunk id stands for one document only; the span
ranks recomputed from the rankings by (document SHA-256, chunk id) equal the recorded ones,
for each question. An earlier measurement is compared only if, in addition, it is bound to
its own gold files the same way, was made on the same rankings files (same SHA-256), the same
corpus, text originals, processing digest, questions and documents - so that a difference
can come from the labels only.

The analysis counts span-question pairs (a span may belong to two questions) and keeps apart:

- relevance 2, relevance >= 1 and relevance 0 (and unassessed, if any);
- in the top k; at rank k+1 to the end of the returned list; not in the returned list (the
  lists hold at most 50 entries: this is "not in the top 50", not "not found by the search");
  not located in any chunk; ambiguous (several places, never counted as found);
- for hybrid, the candidate pool - only if the fusion of the two candidate lists
  (words-any and semantic, each the first ``CANDIDATES`` entries, reciprocal rank fusion with
  ``RRF_K``) reproduces the hybrid list exactly; otherwise it says so;
- rank shifts by the fusion: spans in the top k of words-any or semantic but not of hybrid,
  with their ranks, their RRF score and the RRF score at hybrid rank k;
- chunks of other corpus documents are "not assessed" - the gold standard does not judge
  them, so they are neither relevant nor irrelevant here.

    python scripts/gold_error_analysis.py --results run/results.json --gold eval/gold/v1 \\
        [--earlier old/results.json --earlier-gold old/eval/gold/v1] \\
        --rankings rankings-words.json --rankings rankings-semantic.json [--k 10] [--provenance prov.json]
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys

from open_intelligence.documents.service import CANDIDATES, RRF_K


def _evaluate_gold():
    """scripts/evaluate_gold.py of this repository: its checks are reused, not repeated."""
    path = Path(__file__).resolve().with_name("evaluate_gold.py")
    module = sys.modules.get("evaluate_gold")
    if module is not None and getattr(module, "__file__", None) == str(path):
        return module
    spec = importlib.util.spec_from_file_location("evaluate_gold", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["evaluate_gold"] = module          # dataclasses look the module up while it executes
    spec.loader.exec_module(module)
    return module


ev = _evaluate_gold()

FORMAT = "open-intelligence-gold-error-analysis/v1"
MODES = ev.KNOWN_MODES
KEYS = ("recall_rel2", "recall_rel1", "fact_recall", "required_facts_met")
LABELS = ("recall rel=2", "recall rel>=1", "fact recall", "required facts")
SHA256 = re.compile(r"[0-9a-f]{64}")
CLASSES = (("relevance 2", lambda r: r == 2), ("relevance >= 1", lambda r: r is not None and r >= 1),
           ("relevance 0", lambda r: r == 0), ("unassessed", lambda r: r is None))


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _order(ids) -> list[str]:
    return sorted(set(ids), key=lambda s: (len(s), s))


def _doc_shas(gold: Path) -> dict:
    """doc_id -> SHA-256 of its text original (documents.json)."""
    return {d["doc_id"]: d["text_original"]["sha256"]
            for d in json.loads((gold / "documents.json").read_text(encoding="utf-8"))["documents"]}


def rankings_by_question(data: list[dict]) -> dict:
    """{question: {mode: [hit, ...]}} from compare_search outputs (checked by ``ranking_problems``)."""
    merged: dict = {}
    for d in data:
        for question, modes in d["rankings"].items():
            for mode, hits in modes.items():
                if isinstance(hits, list):
                    merged.setdefault(question, {})[mode] = hits
    return merged


def _key(hit: dict) -> tuple:
    return hit.get("sha256"), hit.get("chunk_id")


# -- identity of the inputs ---------------------------------------------------------------

def hit_problems(data: list[dict]) -> list[str]:
    """Every result names its document (SHA-256) and a chunk id; one chunk id stands for one
    document in all files. The index enforces a unique chunk id per store and hashes the
    document SHA-256 into it; across stores and files that is only an expectation, so it is
    checked here, and a chunk id with two documents is refused instead of being assigned."""
    problems, owner = [], {}
    for n, d in enumerate(data, 1):
        for q, modes in (d.get("rankings") or {}).items():
            for mode, hits in (modes or {}).items():
                for i, h in enumerate(hits if isinstance(hits, list) else [], 1):
                    sha, cid = _key(h) if isinstance(h, dict) else (None, None)
                    if not (isinstance(sha, str) and SHA256.fullmatch(sha)):
                        problems.append(f"rankings file {n}: {q} {mode} rank {i} has no document SHA-256")
                        continue
                    if owner.setdefault(cid, sha) != sha:
                        problems.append(f"chunk id {str(cid)[:16]} stands for two documents "
                                        f"({owner[cid][:12]}, {sha[:12]}): assignment ambiguous")
    return problems


def span_problems(gold: Path, results: dict, what: str) -> list[str]:
    """Each span of the gold files once; its chunks not claimed by another document."""
    spans = results.get("spans")
    if not isinstance(spans, list):
        return [f"{what}: no spans"]
    ids = [s.get("span_id") for s in spans]
    problems = [f"{what}: span {sid} {n} times" for sid, n in sorted(Counter(ids).items(), key=str) if n > 1]
    expected = {s["span_id"] for s in ev.evaluation_set(gold)[0]}
    if missing := expected - set(ids):
        problems.append(f"{what}: spans of the gold files missing: {', '.join(_order(missing))}")
    if extra := set(ids) - expected:
        problems.append(f"{what}: spans not in the gold files: {', '.join(_order(map(str, extra)))}")
    docs, claimed = _doc_shas(gold), {}
    for s in spans:
        if s.get("doc_id") not in docs:
            problems.append(f"{what}: {s.get('span_id')} of unknown document {s.get('doc_id')}")
            continue
        for run in s.get("chunk_runs") or []:
            for c in run:
                if claimed.setdefault(c, s["doc_id"]) != s["doc_id"]:
                    problems.append(f"{what}: chunk {c[:16]} belongs to spans of {claimed[c]} and {s['doc_id']}")
    return problems


def measured_modes(results: dict) -> list[str]:
    modes = {m for per in (results.get("metrics") or {}).values() for m in per}
    return [m for m in MODES if m in modes] + sorted(modes - set(MODES))


def recorded_rankings(results: dict) -> list | None:
    """SHA-256 of the rankings files the measurement records; None if any is missing."""
    listed = (results.get("inputs") or {}).get("rankings")
    if not isinstance(listed, list) or not listed:
        return None
    digests = [r.get("sha256") if isinstance(r, dict) else None for r in listed]
    return None if not all(isinstance(d, str) and SHA256.fullmatch(d) for d in digests) else sorted(digests)


def span_question_ranks(span: dict, question: str, merged: dict, doc_sha: str, modes) -> dict:
    """Ranks of one span for one question, from the rankings by (document SHA-256, chunk id)."""
    runs = [[(doc_sha, c) for c in run] for run in span.get("chunk_runs") or []]
    out = {}
    for mode in modes:
        position = {_key(h): i + 1 for i, h in enumerate((merged.get(question) or {}).get(mode, [])[:ev.SCAN])}
        out[mode] = ev.span_ranks(runs, position)
    return out


def rank_problems(results: dict, merged: dict, docs: dict, modes, what: str) -> list[str]:
    """The ranks the measurement recorded must follow from these rankings, for each question
    of each span; a chunk of a span found under another document is an ambiguous assignment."""
    problems = []
    by_chunk = {h.get("chunk_id"): h.get("sha256") for per in merged.values() for hits in per.values() for h in hits}
    for s in results.get("spans") or []:
        sha = docs.get(s.get("doc_id"))
        for c in {c for run in s.get("chunk_runs") or [] for c in run}:
            if c in by_chunk and by_chunk[c] != sha:
                problems.append(f"{what}: chunk {c[:16]} of {s['span_id']} is ranked for document "
                                f"{str(by_chunk[c])[:12]}, not {str(sha)[:12]} of {s['doc_id']}: assignment ambiguous")
        recorded = s.get("ranks_by_question")
        if not isinstance(recorded, dict) or set(recorded) != set(s.get("question_ids") or []):
            problems.append(f"{what}: {s.get('span_id')} has no ranks per question (measure again with the current "
                            f"evaluate_gold.py)")
            continue
        for q in s["question_ids"]:
            again = span_question_ranks(s, q, merged, sha, modes)
            if {m: recorded[q].get(m) for m in modes} != again:
                problems.append(f"{what}: ranks of {s['span_id']} for {q} do not follow from these rankings")
    return problems


def identity_problems(gold: Path, results: dict, ranking_paths: list[Path], data: list[dict]) -> list[str]:
    """Empty if the measurement belongs to these gold files, this corpus and these rankings."""
    problems = [f"gold files: {p}" for p in ev.validate(gold) + ev.manifest_problems(gold)]
    if problems:
        return problems
    problems += ev.measurement_problems(gold, results)
    problems += span_problems(gold, results, "measurement")
    questions = json.loads((gold / "questions.json").read_text(encoding="utf-8"))["questions"]
    modes = measured_modes(results)
    if not modes:
        problems.append("measurement: no search mode measured")
    if set(results.get("metrics") or {}) != {q["id"] for q in questions}:
        problems.append("measurement: metrics do not cover exactly the gold questions")
    for q, per in (results.get("metrics") or {}).items():
        if missing := set(modes) - set(per):
            problems.append(f"measurement: {q} lacks mode {', '.join(sorted(missing))}")
    problems += ev.ranking_problems(data, questions, modes)
    recorded = recorded_rankings(results)
    given = sorted(sha256_file(p) for p in ranking_paths)
    if recorded is None:
        problems.append("measurement does not record the SHA-256 of its rankings files (made before this check); "
                        "measure again with the current evaluate_gold.py on the same rankings")
    elif recorded != given:
        problems.append("rankings files given here differ from those of the measurement (SHA-256 "
                        f"recorded {', '.join(d[:12] for d in recorded)}, given {', '.join(d[:12] for d in given)})")
    problems += hit_problems(data)
    if not problems:
        problems += rank_problems(results, rankings_by_question(data), _doc_shas(gold), modes, "measurement")
    return problems


def comparison_problems(gold: Path, results: dict, earlier_gold: Path, earlier: dict,
                        merged: dict, ranking_paths: list[Path]) -> list[str]:
    """Empty if the earlier measurement differs from this one only in its labels."""
    problems = [f"earlier gold files: {p}" for p in ev.validate(earlier_gold) + ev.manifest_problems(earlier_gold)]
    if problems:
        return problems
    problems += [f"earlier: {p}" for p in ev.measurement_problems(earlier_gold, earlier)]
    problems += span_problems(earlier_gold, earlier, "earlier measurement")
    for name in ("questions.json", "documents.json"):
        if sha256_file(gold / name) != sha256_file(earlier_gold / name):
            problems.append(f"earlier gold files have another {name}: not a comparison of labels only")
    recorded, now = recorded_rankings(earlier), recorded_rankings(results)
    if recorded is None:
        problems.append("earlier measurement does not record the SHA-256 of its rankings files; measure again "
                        "with the current evaluate_gold.py on the same rankings")
    elif recorded != now or recorded != sorted(sha256_file(p) for p in ranking_paths):
        problems.append("earlier measurement made on other rankings files: not a comparison of labels only")
    if (earlier.get("inputs") or {}).get("corpus_sha256") != (results.get("inputs") or {}).get("corpus_sha256"):
        problems.append("earlier measurement made on another corpus")
    a, b = earlier.get("pipeline") or {}, results.get("pipeline") or {}
    for key in ("processing_digest", "chunker", "documents"):
        if a.get(key) is None or a.get(key) != b.get(key):
            problems.append(f"earlier measurement differs in pipeline {key}")
    if measured_modes(earlier) != measured_modes(results):
        problems.append("earlier measurement has other search modes")
    if not problems:
        problems += rank_problems(earlier, merged, _doc_shas(earlier_gold), measured_modes(earlier),
                                  "earlier measurement")
    return problems


# -- analysis -----------------------------------------------------------------------------

def pairs(results: dict) -> list[tuple[dict, str]]:
    """(span, question) for every question of every span, in question order."""
    order = list(results["metrics"])
    return [(s, q) for q in order for s in results["spans"] if q in (s.get("question_ids") or [])]


def _rank(span: dict, q: str, mode: str):
    return ((span.get("ranks_by_question") or {}).get(q, {}).get(mode) or {}).get("lenient")


def counted(span: dict) -> bool:
    """A span found in several places in its document is never counted as found here."""
    return not span.get("ambiguous")


def outcome(span: dict, q: str, mode: str, k: int) -> str:
    if span.get("chunk") == "missing" or not span.get("chunk_runs"):
        return "not located in any chunk"
    if not counted(span):
        return "ambiguous (not counted)"
    rank = _rank(span, q, mode)
    return "not in the returned list" if rank is None else (f"top k" if rank <= k else "below top k")


OUTCOMES = ("top k", "below top k", "not in the returned list", "not located in any chunk", "ambiguous (not counted)")


def fusion(q: str, merged: dict) -> dict:
    """Whether the hybrid list of ``q`` is exactly the reciprocal rank fusion of the first
    ``CANDIDATES`` entries of words-any and semantic (same order, ties by document and chunk
    id as in the search). Only then the candidate pool and the RRF scores are known."""
    per = merged.get(q) or {}
    words, semantic, hybrid = per.get("words-any"), per.get("semantic"), per.get("hybrid")
    if words is None or semantic is None or hybrid is None:
        return {"proven": False, "reason": "words-any, semantic or hybrid missing"}
    if len(words) < CANDIDATES or len(semantic) < CANDIDATES:
        return {"proven": False, "reason": f"a candidate list holds fewer than {CANDIDATES} entries; the search may "
                                           "have used more than the file shows"}
    scores: dict = {}
    for name, ranked in (("words-any", words[:CANDIDATES]), ("semantic", semantic[:CANDIDATES])):
        for rank, h in enumerate(ranked, 1):
            entry = scores.setdefault(_key(h), {"rrf": 0.0})
            entry["rrf"] += 1.0 / (RRF_K + rank)
            entry[name] = rank
    order = sorted(scores, key=lambda key: (-scores[key]["rrf"], key[0], key[1]))
    if order[:len(hybrid)] != [_key(h) for h in hybrid]:
        return {"proven": False, "reason": "the hybrid list is not the fusion of the two candidate lists in these "
                                           "files (another computation of a ranking)"}
    return {"proven": True, "scores": scores, "position": {key: i + 1 for i, key in enumerate(order)}}


def analyse(results: dict, rankings: dict, documents: dict, earlier: dict | None = None, k: int = 10) -> str:
    """Markdown error analysis of checked inputs; ``documents`` maps text-original SHA-256 to doc id."""
    sha_of = {doc: sha for sha, doc in documents.items()}
    spans, modes, ks = results["spans"], measured_modes(results), str(k)
    sq = pairs(results)
    out: list[str] = []
    if earlier is not None:
        out += [f"## Earlier and current measurement, same rankings files (SHA-256 checked), k={k}", "",
                "| question | mode | " + " | ".join(LABELS) + " |", "| --- | --- | " + " | ".join("---" for _ in KEYS) + " |"]
        for q, per in results["metrics"].items():
            for m in modes:
                a, b = earlier["metrics"].get(q, {}).get(m, {}).get(ks), per.get(m, {}).get(ks)
                if a and b:
                    out.append(f"| {q} | {m} | " + " | ".join(f"{a[x][0]}/{a[x][1]} -> {b[x][0]}/{b[x][1]}"
                                                            for x in KEYS) + " |")
        before, now = {s["span_id"]: s for s in earlier["spans"]}, {s["span_id"]: s for s in spans}
        moved = Counter((before[s]["relevance"], now[s]["relevance"]) for s in now
                        if s in before and before[s]["relevance"] != now[s]["relevance"])
        out += ["", f"Spans: earlier {len(before)}, now {len(now)}; no longer counted: "
                f"{', '.join(_order(set(before) - set(now))) or 'none'}; new: {', '.join(_order(set(now) - set(before))) or 'none'}.",
                "Relevance that counts, earlier -> now: " +
                (", ".join(f"{a} -> {b}: {n}" for (a, b), n in sorted(moved.items(), key=str)) or "unchanged") + ".", ""]

    lengths = {q: {m: len((rankings.get(q) or {}).get(m) or []) for m in modes} for q in results["metrics"]}
    multi = [s["span_id"] for s in spans if len(s.get("question_ids") or []) > 1]
    out += [f"## Outcome per span and question (k={k})", "",
            f"Counted are span-question pairs: {len(sq)} pairs of {len(spans)} spans"
            + (f" ({', '.join(_order(multi))} belong to two questions)" if multi else "") + ". "
            "Returned list lengths: " + "; ".join(f"{q} " + ", ".join(f"{m} {n}" for m, n in per.items())
                                                  for q, per in lengths.items()) + ". "
            f"\"Not in the returned list\" means not among those entries (at most {ev.SCAN}); it does not show that "
            "the search could not find the span.", "",
            "| relevance | mode | pairs | " + " | ".join(o.replace("top k", f"top {k}").replace(
                "below top k", f"rank {k + 1}-end of list") for o in OUTCOMES) + " |",
            "| --- | --- | ---: | " + " | ".join("---:" for _ in OUTCOMES) + " |"]
    for label, test in CLASSES:
        members = [(s, q) for s, q in sq if test(s.get("relevance"))]
        if not members and label == "unassessed":
            continue
        for m in modes:
            c = Counter(outcome(s, q, m, k) for s, q in members)
            out.append(f"| {label} | {m} | {len(members)} | " + " | ".join(str(c[o]) for o in OUTCOMES) + " |")
    found = {m: {(s["span_id"], q) for s, q in sq if outcome(s, q, m, k) == "top k"} for m in modes}
    union = set().union(*found.values()) if found else set()
    out += ["", f"In the top {k} of any mode: {len(union)} of {len(sq)} pairs."]
    for m in modes:
        only = found[m] - set().union(*(found[o] for o in modes if o != m))
        if only:
            out.append(f"Only {m}: " + ", ".join(f"{sid} ({q})" for sid, q in sorted(only, key=lambda x: (x[1], len(x[0]), x[0]))) + ".")

    proofs = {q: fusion(q, rankings) for q in results["metrics"]} if "hybrid" in modes else {}
    if proofs:
        out += ["", "## Hybrid candidate pool and rank shifts by the fusion", ""]
        for q, p in proofs.items():
            out.append(f"- {q}: " + (f"the hybrid list is exactly the RRF (k={RRF_K}) of the first {CANDIDATES} "
                                     "entries of words-any and semantic: pool and scores are known"
                                     if p["proven"] else f"pool not determinable: {p['reason']}"))
        out += ["", f"| relevance | pairs | in the pool, hybrid top {k} | in the pool, not top {k} | "
                    "not in the pool (neither candidate list) | pool not determinable | not located / ambiguous |",
                "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
        for label, test in CLASSES:
            members = [(s, q) for s, q in sq if test(s.get("relevance"))]
            if not members and label == "unassessed":
                continue
            c = Counter()
            for s, q in members:
                o = outcome(s, q, "hybrid", k)
                if o in ("not located in any chunk", "ambiguous (not counted)"):
                    c["other"] += 1
                elif not proofs[q]["proven"]:
                    c["unknown"] += 1
                elif o == "top k":
                    c["top"] += 1
                elif any(_rank(s, q, m) is not None and _rank(s, q, m) <= CANDIDATES for m in ("words-any", "semantic")):
                    c["pool"] += 1
                else:
                    c["out"] += 1
            out.append(f"| {label} | {len(members)} | {c['top']} | {c['pool']} | {c['out']} | {c['unknown']} | {c['other']} |")
        shifted = []
        for s, q in sq:
            if not proofs[q]["proven"] or not counted(s) or (s.get("relevance") or 0) < 1:
                continue
            if _rank(s, q, "hybrid") is not None and _rank(s, q, "hybrid") <= k:
                continue
            sources = [m for m in ("words-any", "semantic") if (_rank(s, q, m) or k + 1) <= k]
            if sources:
                shifted.append((s, q))
        if shifted:
            out += ["", f"Spans in the top {k} of words-any or semantic but not of hybrid (ranks of the span's best "
                        f"chunk; RRF = sum of 1/({RRF_K} + rank) over the two candidate lists):", "",
                    f"| span | question | relevance | words-any | semantic | RRF | hybrid rank | RRF at hybrid rank {k} |",
                    "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
            for s, q in shifted:
                p, sha = proofs[q], sha_of.get(s["doc_id"])
                keys = [(sha, c) for run in s["chunk_runs"] for c in run if (sha, c) in p["scores"]]
                best = min(keys, key=lambda key: p["position"][key])
                score, hybrid = p["scores"][best], rankings[q]["hybrid"]
                kth = p["scores"][_key(hybrid[k - 1])] if len(hybrid) >= k else None
                position = p["position"][best]
                out.append(f"| {s['span_id']} | {q} | {s['relevance']} | {score.get('words-any', '–')} | "
                           f"{score.get('semantic', '–')} | {score['rrf']:.5f} | "
                           f"{position if position <= len(hybrid) else f'{position} (beyond the list)'} | "
                           + (f"{kth['rrf']:.5f} (words-any {kth.get('words-any', '–')}, semantic {kth.get('semantic', '–')})"
                              if kth else "–") + " |")
            out.append("")
            out.append("A chunk found by one list only gets at most 1/(60+1) = 0.01639; a chunk that both lists rank "
                       "moderately high passes it. That is the shift shown here, computed from the files, not assumed.")

    out += ["", f"## By speaker (top {k}, span-question pairs, ambiguous spans not counted)", "",
            "| speaker | pairs | relevance 2 / 1 / 0 | " + " | ".join(modes) + " | any mode |",
            "| --- | ---: | --- | " + " | ".join("---:" for _ in modes) + " | ---: |"]
    groups = defaultdict(list)
    for s, q in sq:
        groups[s.get("speaker")].append((s, q))
    for speaker, members in sorted(groups.items(), key=lambda x: (-len(x[1]), str(x[0]))):
        rel = Counter(s.get("relevance") for s, _ in members)
        out.append(f"| {speaker} | {len(members)} | {rel[2]}/{rel[1]}/{rel[0]} | " +
                   " | ".join(str(sum((s['span_id'], q) in found[m] for s, q in members)) for m in modes) +
                   f" | {sum((s['span_id'], q) in union for s, q in members)} |")
    claims = [(s, q) for s, q in sq if (s["span_id"], q) in union and s.get("speaker") in ("questioners", "motion")]
    if claims:
        out.append("Claims of questioners or movers in a top list: " + "; ".join(
            f"{s['span_id']} ({s['speaker']}, question {q}, relevance {s.get('relevance')}, " +
            ", ".join(f"{m} {_rank(s, q, m)}" for m in modes if (s['span_id'], q) in found[m]) + ")" for s, q in claims) + ".")
    confused = [(s, q) for s, q in claims if s.get("doc_type_misleads") and s.get("speaker_cue_in_chunk") is False]
    if confused:
        out.append("Source-role confusion possible (a claim in a top list, the document type names "
                   "another speaker, no speaker cue in the chunk): " + "; ".join(
                       f"{s['span_id']} ({q}: {s['speaker']}, document type says {s.get('doc_type_role')})"
                       for s, q in confused) + ".")
    misleading = [s for s in spans if s.get("doc_type_misleads")]
    if misleading:
        out.append("Document type would name another speaker: " +
                   ", ".join(f"{s['span_id']} ({s['speaker']}, document {s.get('doc_type_role')})" for s in misleading) + ".")
    out += ["", f"## Chunk boundary, speaker cue, context (spans in the top {k} of any mode for any of their questions)", ""]
    found_spans = {sid for sid, _ in union}
    for name, test in (("quote split over two chunks", lambda s: s.get("chunk") == "split"),
                       ("speaker cue not in the chunk", lambda s: s.get("speaker_cue_in_chunk") is False),
                       ("context needed, in the same chunk", lambda s: s.get("context") == "in_chunk"),
                       ("context lost", lambda s: s.get("context") == "lost"),
                       ("found in several places (ambiguous, never counted)", lambda s: s.get("ambiguous"))):
        members = [s for s in spans if test(s)]
        out.append(f"- {name}: {len(members)} spans, {sum(s['span_id'] in found_spans for s in members)} found"
                   + (f" ({', '.join(_order(s['span_id'] for s in members))})" if members else ""))

    holding = defaultdict(set)
    for s, q in sq:
        if counted(s):
            for run in s.get("chunk_runs") or []:
                for c in run:
                    holding[(q, sha_of.get(s["doc_id"]), c)].add(s["span_id"])
    out += ["", f"## Where the top {k} come from", "",
            "The gold standard assesses the labelled documents only. Chunks of other corpus documents are "
            "**not assessed** - not relevant and not irrelevant; precision is a lower bound.", "",
            "| question | mode | chunks of labelled documents | of these holding a gold span of the question | "
            "not assessed (other documents, most frequent) |", "| --- | --- | ---: | ---: | --- |"]
    for q in results["metrics"]:
        for m in modes:
            top = ((rankings.get(q) or {}).get(m) or [])[:k]
            if not top:
                out.append(f"| {q} | {m} | 0/0 | 0 | (no result) |")
                continue
            own = sum(h["sha256"] in documents for h in top)
            gold = sum(bool(holding.get((q, h["sha256"], h["chunk_id"]))) for h in top)
            other = Counter((h.get("title") or "")[:60].replace("|", "/") for h in top if h["sha256"] not in documents)
            out.append(f"| {q} | {m} | {own}/{len(top)} | {gold} | {len(top) - own}: " +
                       "; ".join(f"{t} ({n})" for t, n in other.most_common(2)) + " |")

    rel2 = [(s, q) for s, q in sq if s.get("relevance") == 2 and counted(s)]
    best = {(s["span_id"], q): min([r for r in (_rank(s, q, m) for m in modes) if r is not None], default=None)
            for s, q in rel2}
    unranked = [(s, q) for s, q in rel2 if best[(s["span_id"], q)] is None]
    near = [(s, q) for s, q in rel2 if (best[(s["span_id"], q)] or 0) > k]
    out += ["", "## Relevance-2 spans (span-question pairs)", "",
            f"- in no returned list of any mode (top {ev.SCAN}): {len(unranked)} of {len(rel2)}"
            + (": " + ", ".join(f"{s['span_id']} ({q}, {s['doc_id']})" for s, q in unranked) if unranked else ""),
            f"- best rank {k + 1}-{ev.SCAN}: {len(near)}" +
            (": " + ", ".join(f"{s['span_id']} ({q}, {best[(s['span_id'], q)]})" for s, q in near) if near else "")]

    out += ["", f"## Top {k} per question", "", "\"not assessed\": a document the gold standard does not judge.", ""]
    shown = [m for m in modes if any((rankings.get(q) or {}).get(m) for q in rankings)]
    for q in results["metrics"]:
        out += [f"**{q}**", "", "| # | " + " | ".join(shown) + " |", "| ---: | " + " | ".join("---" for _ in shown) + " |"]
        for i in range(k):
            cells = []
            for m in shown:
                hits = (rankings.get(q) or {}).get(m) or []
                if i >= len(hits):
                    cells.append("–")
                    continue
                h = hits[i]
                where = f"Ds {documents[h['sha256']]}" if h["sha256"] in documents else \
                    "not assessed: " + (h.get("title") or "")[:40].replace("|", "/")
                held = _order(holding.get((q, h["sha256"], h["chunk_id"]), ()))
                cells.append(where + (f" **{', '.join(held)}**" if held else ""))
            out.append(f"| {i + 1} | " + " | ".join(cells) + " |")
        out.append("")
    return "\n".join(out) + "\n"


def provenance(args, results: dict, earlier: dict | None, merged: dict) -> dict:
    """Machine-readable record of every input, by SHA-256."""
    def gold_record(gold: Path, res: dict) -> dict:
        return {"path": str(gold), "manifest_sha256": sha256_file(gold / "MANIFEST.sha256"),
                "files": ev.manifest(gold), "basis": res.get("basis")}
    record = {"format": FORMAT, "k": args.k,
              "code": {name: sha256_file(Path(__file__).resolve().with_name(name))
                       for name in ("gold_error_analysis.py", "evaluate_gold.py")},
              "results": {"path": args.results, "sha256": sha256_file(Path(args.results)),
                          "created_at": results.get("created_at")},
              "gold": gold_record(Path(args.gold), results),
              "corpus_sha256": (results.get("inputs") or {}).get("corpus_sha256"),
              "pipeline": {k: (results.get("pipeline") or {}).get(k) for k in ("processing_digest", "chunker")},
              "text_originals": {d: {x: v.get(x) for x in ("text_sha256", "retrieval_id")}
                                 for d, v in sorted(((results.get("pipeline") or {}).get("documents") or {}).items())},
              "rankings": [{"path": p, "sha256": sha256_file(Path(p))} for p in args.rankings],
              "rankings_models": [r.get("model") for r in (results.get("inputs") or {}).get("rankings") or []],
              "hybrid_fusion_reproduced": {q: fusion(q, merged)["proven"] for q in results["metrics"]}
              if "hybrid" in measured_modes(results) else None,
              "checks": "identity_problems passed" + (", comparison_problems passed" if earlier else "")}
    if earlier is not None:
        record["earlier"] = {"results": {"path": args.earlier, "sha256": sha256_file(Path(args.earlier)),
                                         "created_at": earlier.get("created_at")},
                             "gold": gold_record(Path(args.earlier_gold), earlier)}
    return record


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="error analysis of a finished gold measurement (files only)")
    parser.add_argument("--results", required=True, help="results.json of evaluate_gold.py measure")
    parser.add_argument("--gold", required=True, help="the gold directory the measurement was made on")
    parser.add_argument("--earlier", help="results.json of an earlier measurement on the same rankings files")
    parser.add_argument("--earlier-gold", help="the gold directory of the earlier measurement")
    parser.add_argument("--rankings", action="append", required=True, help="compare_search.py output (repeatable)")
    parser.add_argument("--k", type=int, default=10, help=f"cut-off, one of {', '.join(map(str, ev.KS))}")
    parser.add_argument("--provenance", help="write the input digests as JSON to this file")
    args = parser.parse_args(argv)
    if args.k not in ev.KS:
        parser.error(f"--k must be one of {', '.join(map(str, ev.KS))} (the cut-offs the measurement computes)")
    if bool(args.earlier) != bool(args.earlier_gold):
        parser.error("--earlier and --earlier-gold go together")
    if len(set(map(str, args.rankings))) != len(args.rankings):
        parser.error("a rankings file is given twice")
    try:
        gold = Path(args.gold)
        paths = [Path(p) for p in args.rankings]
        results = json.loads(Path(args.results).read_text(encoding="utf-8"))
        data = [json.loads(p.read_text(encoding="utf-8")) for p in paths]
        earlier = json.loads(Path(args.earlier).read_text(encoding="utf-8")) if args.earlier else None
    except (OSError, ValueError) as error:
        print(f"inputs unreadable: {error}", file=sys.stderr)
        return 2
    problems = identity_problems(gold, results, paths, data)
    merged = rankings_by_question(data) if not problems else {}
    if not problems and earlier is not None:
        problems = comparison_problems(gold, results, Path(args.earlier_gold), earlier, merged, paths)
    if problems:
        print("inputs do not prove that they belong together - no analysis written:\n" + "\n".join(problems),
              file=sys.stderr)
        return 2
    documents = {sha: doc for doc, sha in _doc_shas(gold).items()}
    print(analyse(results, merged, documents, earlier, args.k), end="")
    if args.provenance:
        Path(args.provenance).write_text(json.dumps(provenance(args, results, earlier, merged), ensure_ascii=False,
                                                    indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
