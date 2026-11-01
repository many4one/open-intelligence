"""E2: offline experiment on the hybrid fusion - reads files only, calls no model, changes no search.

The hybrid list of the search is the reciprocal rank fusion (RRF, k=60) of the first
``CANDIDATES`` (50) entries of two rankings: full text with any term (``words-any``) and
semantic. The candidate pool, the embedding model and the index stay as they are; this
script fuses the SAME two frozen candidate lists differently and measures every variant on
the gold files with the metrics of ``evaluate_gold.question_metrics``.

Fixed before the first run (no other combinations are tried):

- ``rrf-k60``: the current fusion. It must reproduce the frozen hybrid list exactly and its
  metrics must equal those the measurement recorded for ``hybrid``; otherwise the run stops.
- ``rrf-k20``: RRF with k=20.
- ``weighted``: 1.5/(60 + rank in words-any) + 1.0/(60 + rank in semantic).
- ``protected``: the top 10 holds at least two single-list hits (a chunk in exactly one of
  the two candidate lists), if there are any. If the rrf-k60 top 10 holds fewer, the best
  missing ones are added - best = lowest rank in their own list, then higher RRF, then
  document SHA-256 and chunk id - and take the places of the lowest-RRF entries; the top 10 is
  ordered by rrf-k60 and everything after it continues in rrf-k60 order.

Every list is cut to 50 entries, as the search returns them. Success (fixed beforehand): at
least one more relevance-2 unit in the top 10 over all questions than rrf-k60, and for no
question fewer relevance >= 1 units or required facts in the top 10. Results at k=5 and 20
and all losses are reported as well.

Chunks of documents the gold standard does not assess are counted as "not assessed"; they
are neither relevant nor irrelevant, so no precision is claimed.

The inputs must first pass ``gold_error_analysis.identity_problems`` (gold files, corpus,
text originals, rankings files by SHA-256, ranks recomputable) - fail closed, exit 2.

    python scripts/fusion_experiment.py --results final/results.json --gold eval/gold/v1 \\
        --rankings rankings-words-1.json --rankings rankings-semantic.json [--json e2.json]
"""

from __future__ import annotations

import argparse
from collections import Counter
import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("gold_error_analysis", HERE / "gold_error_analysis.py")
analysis = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(analysis)
ev = analysis.ev
CANDIDATES, RRF_K = analysis.CANDIDATES, analysis.RRF_K

FORMAT = "open-intelligence-fusion-experiment/v1"
LIMIT = ev.SCAN                        # the hybrid list the search returns (50)
TOP = 10
PROTECTED = 2
VARIANTS = ("rrf-k60", "rrf-k20", "weighted", "protected")
DESCRIPTION = {"rrf-k60": "RRF k=60 (current, baseline)", "rrf-k20": "RRF k=20",
               "weighted": "weighted RRF k=60, words-any 1.5, semantic 1.0",
               "protected": f"rrf-k60, at least {PROTECTED} single-list hits in the top {TOP}"}
KEYS = ("recall_rel2", "recall_rel1", "fact_recall", "required_facts_met")
LABELS = {"recall_rel2": "recall rel=2", "recall_rel1": "recall rel>=1", "fact_recall": "fact recall",
          "required_facts_met": "required facts"}


def candidates(per: dict) -> dict:
    """{(sha256, chunk_id): {"words-any": rank, "semantic": rank}} of the two candidate lists."""
    pool: dict = {}
    for name in ("words-any", "semantic"):
        for rank, hit in enumerate(per[name][:CANDIDATES], 1):
            pool.setdefault(analysis._key(hit), {})[name] = rank
    return pool


def rrf(entry: dict, k: int = RRF_K, weights=(1.0, 1.0)) -> float:
    return sum(w / (k + entry[name]) for name, w in zip(("words-any", "semantic"), weights) if name in entry)


def ordered(pool: dict, score) -> list:
    """Keys by score, ties by document and chunk id as in the search."""
    return sorted(pool, key=lambda key: (-score(pool[key]), key[0], key[1]))


def protected(pool: dict, base: list, need: int = PROTECTED, top: int = TOP) -> list:
    single = {key for key, entry in pool.items() if len(entry) == 1}
    missing = need - sum(key in single for key in base[:top])
    if missing <= 0:
        return list(base)
    best = sorted((key for key in single if key not in base[:top]),
                  key=lambda key: (min(pool[key].values()), -rrf(pool[key]), key[0], key[1]))[:missing]
    position = {key: i for i, key in enumerate(base)}
    head = sorted([key for key in base if key not in best][:top - len(best)] + best, key=position.get)
    return head + [key for key in base if key not in head]


def fuse(per: dict) -> dict:
    """{variant: [key, ...]} for one question, each cut to LIMIT entries."""
    pool = candidates(per)
    base = ordered(pool, rrf)
    lists = {"rrf-k60": base, "rrf-k20": ordered(pool, lambda e: rrf(e, k=20)),
             "weighted": ordered(pool, lambda e: rrf(e, weights=(1.5, 1.0))), "protected": protected(pool, base)}
    return {name: keys[:LIMIT] for name, keys in lists.items()}


def measure(results: dict, gold: Path, merged: dict) -> dict:
    """Metrics, ranks and the fused lists of every variant, per question."""
    questions = {q["id"]: q for q in json.loads((gold / "questions.json").read_text(encoding="utf-8"))["questions"]}
    spans = ev.evaluation_set(gold)[0]
    pairs = ev.supersession(spans)
    docs = analysis._doc_shas(gold)
    out = {"metrics": {}, "ranks": {}, "lists": {}}
    for qid in results["metrics"]:
        lists = fuse(merged[qid])
        out["lists"][qid] = lists
        rows = [copy.deepcopy(s) for s in results["spans"] if qid in s["question_ids"]]
        out["metrics"][qid], out["ranks"][qid] = {}, {}
        for name, keys in lists.items():
            position = {key: i + 1 for i, key in enumerate(keys)}
            for r in rows:
                runs = [[(docs[r["doc_id"]], c) for c in run] for run in r["chunk_runs"]]
                r.setdefault("ranks", {})[name] = ev.span_ranks(runs, position)
            out["metrics"][qid][name] = {k: ev.question_metrics(questions[qid], rows, [c for _, c in keys], pairs, name, k)
                                         for k in ev.KS}
            out["ranks"][qid][name] = {r["span_id"]: r["ranks"][name]["lenient"] for r in rows}
    return out


def baseline_problems(results: dict, merged: dict, measured: dict) -> list[str]:
    """rrf-k60 must be the frozen hybrid list and give the recorded hybrid metrics."""
    problems = []
    for qid in results["metrics"]:
        frozen = [analysis._key(h) for h in merged[qid]["hybrid"]]
        if measured["lists"][qid]["rrf-k60"] != frozen:
            problems.append(f"{qid}: RRF k={RRF_K} does not reproduce the frozen hybrid list")
        for k in ev.KS:
            if measured["metrics"][qid]["rrf-k60"][k] != results["metrics"][qid]["hybrid"][str(k)]:
                problems.append(f"{qid}: rrf-k60 metrics at k={k} differ from the recorded hybrid metrics")
    return problems


def totals(metrics: dict, name: str, k: int) -> dict:
    return {key: [sum(metrics[q][name][k][key][i] for q in metrics) for i in (0, 1)] for key in KEYS}


def verdict(metrics: dict, name: str) -> dict:
    """The success criterion fixed beforehand (k=10) and, for information, the same at k=5/20."""
    def at(k):
        gain = totals(metrics, name, k)["recall_rel2"][0] - totals(metrics, "rrf-k60", k)["recall_rel2"][0]
        losses = [f"{q} {LABELS[key]} {metrics[q]['rrf-k60'][k][key][0]} -> {metrics[q][name][k][key][0]}"
                  for q in metrics for key in ("recall_rel1", "required_facts_met")
                  if metrics[q][name][k][key][0] < metrics[q]["rrf-k60"][k][key][0]]
        return {"rel2_gain": gain, "losses": losses, "met": gain >= 1 and not losses}
    return {k: at(k) for k in ev.KS}


def shifts(results: dict, ranks: dict, name: str) -> list[tuple]:
    """(span, question, relevance, rrf-k60 rank, variant rank) for assessed spans whose rank
    crosses 5, 10 or 20."""
    relevance = {s["span_id"]: s.get("relevance") for s in results["spans"]}
    ambiguous = {s["span_id"] for s in results["spans"] if s.get("ambiguous")}
    out = []
    for qid, per in ranks.items():
        for sid, before in per["rrf-k60"].items():
            after = per[name][sid]
            if sid in ambiguous or (relevance[sid] or 0) < 1 or before == after:
                continue
            if any(((before or 99) <= cut) != ((after or 99) <= cut) for cut in ev.KS):
                out.append((sid, qid, relevance[sid], before, after))
    return sorted(out, key=lambda x: (x[1], len(x[0]), x[0]))


def assessed_counts(results: dict, lists: dict, gold: Path, name: str, qid: str) -> dict:
    docs = set(analysis._doc_shas(gold).values())
    holding = {(analysis._doc_shas(gold)[s["doc_id"]], c) for s in results["spans"] if qid in s["question_ids"]
               for run in s["chunk_runs"] for c in run}
    top = lists[qid][name][:TOP]
    labelled = [key for key in top if key[0] in docs]
    return {"not_assessed": len(top) - len(labelled), "labelled": len(labelled),
            "holding_gold_span": sum(key in holding for key in labelled)}


def report(results: dict, gold: Path, measured: dict) -> str:
    metrics, ranks, lists = measured["metrics"], measured["ranks"], measured["lists"]
    f = lambda v: f"{v[0]}/{v[1]}"
    out = ["## Variants (fixed before the run)", ""] + [f"- `{n}`: {DESCRIPTION[n]}" for n in VARIANTS]
    out += ["", f"`rrf-k60` reproduces the frozen hybrid list and the recorded hybrid metrics for every question "
                "(checked; the run stops otherwise).", "",
            "## Results per question", "",
            "| question | variant | " + " | ".join(f"{LABELS[key]} @5 / @10 / @20" for key in KEYS) + " |",
            "| --- | --- | " + " | ".join("---" for _ in KEYS) + " |"]
    for qid in metrics:
        for name in VARIANTS:
            out.append(f"| {qid} | {name} | " + " | ".join(
                " / ".join(f(metrics[qid][name][k][key]) for k in ev.KS) for key in KEYS) + " |")
    out += ["", "## All questions", "",
            "| variant | " + " | ".join(f"{LABELS[key]} @5 / @10 / @20" for key in KEYS) + " |",
            "| --- | " + " | ".join("---" for _ in KEYS) + " |"]
    for name in VARIANTS:
        out.append(f"| {name} | " + " | ".join(" / ".join(f(totals(metrics, name, k)[key]) for k in ev.KS)
                                               for key in KEYS) + " |")
    out += ["", "## Success criterion (fixed beforehand: k=10)", "",
            "| variant | relevance-2 units gained @10 | losses @10 (rel>=1, required facts, per question) | met @10 "
            "| met @5 | met @20 |", "| --- | ---: | --- | --- | --- | --- |"]
    for name in VARIANTS[1:]:
        v = verdict(metrics, name)
        out.append(f"| {name} | {v[10]['rel2_gain']:+d} | {'; '.join(v[10]['losses']) or 'none'} | "
                   f"{'yes' if v[10]['met'] else 'no'} | {'yes' if v[5]['met'] else 'no'} | "
                   f"{'yes' if v[20]['met'] else 'no'} |")
    out += ["", "Losses at k=5 and k=20 (for information):"]
    for name in VARIANTS[1:]:
        v = verdict(metrics, name)
        out.append(f"- {name}: @5 {'; '.join(v[5]['losses']) or 'none'}; @20 {'; '.join(v[20]['losses']) or 'none'}")
    out += ["", "## Rank shifts against rrf-k60 (relevance >= 1, crossing rank 5, 10 or 20)", ""]
    for name in VARIANTS[1:]:
        moved = shifts(results, ranks, name)
        out.append(f"**{name}**: " + ("; ".join(f"{sid} ({qid}, rel {rel}): {b or '>50'} -> {a or '>50'}"
                                                for sid, qid, rel, b, a in moved) or "no span crosses rank 5, 10 or 20"))
        out.append("")
    out += ["## Where the top 10 come from", "",
            "Chunks of labelled documents; of these, chunks holding a gold span of the question; chunks of other "
            "corpus documents are **not assessed** (no precision is claimed).", "",
            "| question | " + " | ".join(VARIANTS) + " |", "| --- | " + " | ".join("---" for _ in VARIANTS) + " |"]
    for qid in metrics:
        cells = []
        for name in VARIANTS:
            c = assessed_counts(results, lists, gold, name, qid)
            cells.append(f"{c['labelled']} labelled ({c['holding_gold_span']} with gold span), {c['not_assessed']} not assessed")
        out.append(f"| {qid} | " + " | ".join(cells) + " |")
    return "\n".join(out) + "\n"


def commit() -> dict:
    def git(*args):
        try:
            return subprocess.run(["git", "-C", str(HERE), *args], capture_output=True, text=True, check=True).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            return None
    status = git("status", "--porcelain", "--", "scripts")
    return {"sha": git("rev-parse", "HEAD"), "scripts_clean": status == "" if status is not None else None}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="E2: offline experiment on the hybrid fusion (files only)")
    parser.add_argument("--results", required=True, help="results.json of evaluate_gold.py measure (with hybrid)")
    parser.add_argument("--gold", required=True)
    parser.add_argument("--rankings", action="append", required=True, help="compare_search.py output (repeatable)")
    parser.add_argument("--json", help="write metrics, ranks, verdicts and input digests to this file")
    args = parser.parse_args(argv)
    try:
        gold, paths = Path(args.gold), [Path(p) for p in args.rankings]
        results = json.loads(Path(args.results).read_text(encoding="utf-8"))
        data = [json.loads(p.read_text(encoding="utf-8")) for p in paths]
    except (OSError, ValueError) as error:
        print(f"inputs unreadable: {error}", file=sys.stderr)
        return 2
    problems = analysis.identity_problems(gold, results, paths, data)
    if not problems and not {"words-any", "semantic", "hybrid"} <= set(analysis.measured_modes(results)):
        problems.append("the measurement needs words-any, semantic and hybrid")
    if problems:
        print("inputs do not prove that they belong together - nothing written:\n" + "\n".join(problems), file=sys.stderr)
        return 2
    merged = analysis.rankings_by_question(data)
    short = [f"{q} {m}" for q in results["metrics"] for m in ("words-any", "semantic") if len(merged[q][m]) < CANDIDATES]
    if short:
        print(f"candidate lists shorter than {CANDIDATES}: {', '.join(short)}; the pool is not known", file=sys.stderr)
        return 2
    measured = measure(results, gold, merged)
    problems = baseline_problems(results, merged, measured)
    if problems:
        print("baseline not reproduced - nothing written:\n" + "\n".join(problems), file=sys.stderr)
        return 2
    print(report(results, gold, measured), end="")
    if args.json:
        record = {"format": FORMAT, "code": {**commit(), **{n: analysis.sha256_file(HERE / n) for n in
                                                          ("fusion_experiment.py", "gold_error_analysis.py",
                                                           "evaluate_gold.py")}},
                  "inputs": {"results_sha256": analysis.sha256_file(Path(args.results)),
                             "gold_manifest_sha256": analysis.sha256_file(gold / "MANIFEST.sha256"),
                             "corpus_sha256": results["inputs"].get("corpus_sha256"),
                             "rankings": [{"file": p.name, "sha256": analysis.sha256_file(p)} for p in paths]},
                  "variants": DESCRIPTION, "candidates": CANDIDATES, "limit": LIMIT,
                  "metrics": {q: {n: {str(k): {key: m[k][key] for key in KEYS} for k in ev.KS} for n, m in per.items()}
                              for q, per in measured["metrics"].items()},
                  "verdict": {n: {str(k): v for k, v in verdict(measured["metrics"], n).items()} for n in VARIANTS[1:]},
                  "shifts": {n: shifts(results, measured["ranks"], n) for n in VARIANTS[1:]}}
        Path(args.json).write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
