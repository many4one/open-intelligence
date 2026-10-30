"""Cheap retrieval diagnostics on a finished gold measurement - no model is called.

Takes the rankings the evaluation already produced (``compare_search.py`` output, limit 50)
and changes exactly one factor of what a report would read from them, then measures the
result with the same gold measures as ``evaluate_gold.py measure`` (``question_metrics``):

- ``baseline``   the first k chunks of a mode;
- ``no-metadata`` chunks that are field listings of a structured record ("key: value" lines,
  as the JSON renderer writes them) are left out and the list refilled from the ranking;
- ``dedup``      a chunk whose text repeats an earlier one (normalized) is left out and refilled;
- ``near-dedup`` the same with most word 5-grams shared (repeated introductions, the same
  passage in two representations of a document);
- ``neighbours`` each hit is read with the chunk before and after it in its document, in
  ranking order, until the characters of the baseline are used up (same text budget);
- ``pool``       whether a relevant span is anywhere in the 50 ranked chunks of any mode.

The rules use only the structure of the text and the ranking; nothing names a gold span,
question or document. Results are provisional (candidate gold, eight documents).

    python scripts/retrieval_diagnostics.py --results DIR/results.json --store STORE \\
        --rankings rankings-words.json --rankings rankings-semantic.json --gold eval/gold/v1 [--k 20]
"""

from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
import re
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("evaluate_gold", ROOT / "scripts/evaluate_gold.py")
ev = importlib.util.module_from_spec(_spec)
sys.modules["evaluate_gold"] = ev
_spec.loader.exec_module(ev)

FIELD_LINE = re.compile(r"^[A-Za-z_][\w]*(?:\[\d+\])?(?:\.[A-Za-z_][\w]*(?:\[\d+\])?)*: ")


def is_field_listing(text: str) -> bool:
    """A chunk that is mostly "path: value" lines - the rendering of a record's fields."""
    lines = [line for line in text.splitlines() if line.strip()]
    return bool(lines) and sum(bool(FIELD_LINE.match(line)) for line in lines) / len(lines) > 0.5


def normalized(text: str) -> str:
    return " ".join(re.sub(r"[^\w]+", " ", text.casefold()).split())


def shingles(text: str, n: int = 5) -> set:
    words = normalized(text).split()
    return {" ".join(words[i:i + n]) for i in range(max(1, len(words) - n + 1))}


def near_duplicate(a: set, b: set, threshold: float = 0.5) -> bool:
    """Most word 5-grams shared (Jaccard) - the same introduction or paragraph, also in
    another representation of the document."""
    return bool(a and b) and len(a & b) / len(a | b) >= threshold


def corpus(store: Path) -> dict:
    """chunk id -> {text, sha256, sequence} and per document the chunk ids in order."""
    chunks, order = {}, {}
    for path in sorted(store.rglob("documents.sqlite3")):
        with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as db:
            for chunk_id, sha, sequence, text in db.execute(
                    "SELECT chunk_id, sha256, sequence, text FROM chunks ORDER BY sha256, sequence"):
                chunks[chunk_id] = {"text": text, "sha256": sha, "sequence": sequence}
                order.setdefault(sha, []).append(chunk_id)
    return {"chunks": chunks, "order": order}


def refill(ranked: list[str], keep, k: int) -> list[str]:
    out = []
    for chunk_id in ranked:
        if keep(chunk_id, out):
            out.append(chunk_id)
        if len(out) == k:
            break
    return out


def neighbours(ranked: list[str], data: dict, budget: int) -> list[str]:
    """Hits in ranking order, each with its neighbours in the document, until ``budget``
    characters are read; a chunk is read once."""
    out, used = [], 0
    for chunk_id in ranked:
        info = data["chunks"].get(chunk_id)
        if info is None:
            continue
        ids = data["order"][info["sha256"]]
        i = ids.index(chunk_id)
        for c in (ids[i - 1] if i else None, chunk_id, ids[i + 1] if i + 1 < len(ids) else None):
            if c is None or c in out:
                continue
            size = len(data["chunks"][c]["text"])
            if used + size > budget:
                return out
            out.append(c)
            used += size
    return out


def characters(ids: list[str], data: dict) -> int:
    return sum(len(data["chunks"][c]["text"]) for c in ids if c in data["chunks"])


def measure(rows: list[dict], question: dict, ranked: list[str], pairs: set) -> dict:
    """``question_metrics`` of evaluate_gold for one read list (every chunk of it counts)."""
    position = {c: i + 1 for i, c in enumerate(ranked)}
    qrows = []
    for r in rows:
        if question["id"] in r["question_ids"]:
            qrows.append({**r, "ranks": {"variant": ev.span_ranks(r["chunk_runs"], position)}})
    return ev.question_metrics(question, qrows, ranked, pairs, "variant", len(ranked)), qrows


def run(args) -> dict:
    results = json.loads(Path(args.results).read_text(encoding="utf-8"))
    rows = results["spans"]
    gold = Path(args.gold)
    questions = json.loads((gold / "questions.json").read_text(encoding="utf-8"))["questions"]
    pairs = ev.supersession(ev.evaluation_set(gold)[0])
    rankings = [json.loads(Path(p).read_text(encoding="utf-8")) for p in args.rankings]
    data = corpus(Path(args.store))
    cache = {}

    def grams(chunk_id):
        if chunk_id not in cache:
            cache[chunk_id] = shingles(data["chunks"].get(chunk_id, {}).get("text", ""))
        return cache[chunk_id]
    out = {"k": args.k, "questions": {}}
    for q in questions:
        modes = ev.ranks(rankings, q["id"])
        pool = {c for ranked in modes.values() for c in ranked}
        entry = out["questions"][q["id"]] = {"question": q["question"], "modes": {}}
        for mode in args.modes:
            ranked = modes.get(mode) or []
            base = ranked[:args.k]
            budget = characters(base, data)
            variants = {
                "baseline": base,
                "no-metadata": refill(ranked, lambda c, _: not is_field_listing(data["chunks"].get(c, {}).get("text", "")),
                                      args.k),
                "dedup": refill(ranked, lambda c, seen: normalized(data["chunks"].get(c, {}).get("text", ""))
                                not in {normalized(data["chunks"].get(s, {}).get("text", "")) for s in seen}, args.k),
                "near-dedup": refill(ranked, lambda c, seen: not any(
                    near_duplicate(grams(c), grams(x)) for x in seen), args.k),
                "neighbours": neighbours(ranked, data, budget),
            }
            measured = {}
            for name, ids in variants.items():
                metrics, qrows = measure(rows, q, ids, pairs)
                hit = {r["span_id"] for r in qrows if r["ranks"]["variant"]["lenient"] is not None
                       and r["relevance"] is not None and r["relevance"] >= 1}
                measured[name] = {"recall_rel2": metrics["recall_rel2"], "recall_rel1": metrics["recall_rel1"],
                                  "required_facts_met": metrics["required_facts_met"], "chunks": len(ids),
                                  "characters": characters(ids, data),
                                  "field_listings": sum(is_field_listing(data["chunks"].get(c, {}).get("text", ""))
                                                        for c in ids),
                                  "hit": sorted(hit, key=lambda s: int(s[1:]))}
            base_hit = set(measured["baseline"]["hit"])
            for name, m in measured.items():
                m["gained"] = sorted(set(m["hit"]) - base_hit, key=lambda s: int(s[1:]))
                m["lost"] = sorted(base_hit - set(m["hit"]), key=lambda s: int(s[1:]))
            entry["modes"][mode] = measured
        # pool: relevant spans that no mode ranks within its 50
        relevant = [r for r in rows if q["id"] in r["question_ids"] and (r["relevance"] or 0) >= 1]
        absent = [r["span_id"] for r in relevant if not any(c in pool for run in r["chunk_runs"] for c in run)]
        not_chunked = [r["span_id"] for r in relevant if not r["chunk_runs"]]
        counted_by, proposals = ev.required_facts(q)
        missing_facts = []
        for alternatives in proposals.get(counted_by, []):
            spans = [r for r in relevant if r["fact_id"] in alternatives]
            if not any(c in pool for r in spans for run in r["chunk_runs"] for c in run):
                missing_facts.append(alternatives)
        entry["pool"] = {"relevant": len(relevant), "absent_from_all_rankings": absent,
                         "not_in_any_chunk": not_chunked, "required_facts_absent": missing_facts,
                         "pool_size": len(pool)}
    return out


def render(out: dict) -> str:
    lines = [f"Retrieval diagnostics (no model; k = {out['k']}; provisional gold)", ""]
    for qid, q in out["questions"].items():
        lines += [f"## {qid}: {q['question']}", "", "| mode | variant | rel=2 | rel>=1 | required facts | chunks | "
                  "characters | field listings | gained | lost |", "| --- | --- | ---: | ---: | ---: | ---: | ---: | "
                  "---: | --- | --- |"]
        for mode, variants in q["modes"].items():
            for name, m in variants.items():
                lines.append(f"| {mode} | {name} | {m['recall_rel2'][0]}/{m['recall_rel2'][1]} | "
                             f"{m['recall_rel1'][0]}/{m['recall_rel1'][1]} | {m['required_facts_met'][0]}/"
                             f"{m['required_facts_met'][1]} | {m['chunks']} | {m['characters']} | {m['field_listings']} | "
                             f"{', '.join(m['gained']) or '–'} | {', '.join(m['lost']) or '–'} |")
        p = q["pool"]
        lines += ["", f"Pool (all modes, 50 each, {p['pool_size']} chunks): {len(p['absent_from_all_rankings'])} of "
                      f"{p['relevant']} relevant spans in no ranking ({', '.join(p['absent_from_all_rankings']) or '–'}); "
                      f"required facts absent from every ranking: {p['required_facts_absent'] or '–'}", ""]
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--results", required=True, help="results.json of evaluate_gold.py measure")
    parser.add_argument("--store", required=True, help="the store the measurement used (read only)")
    parser.add_argument("--rankings", action="append", required=True)
    parser.add_argument("--gold", required=True)
    parser.add_argument("--k", type=int, default=20)
    parser.add_argument("--modes", default="semantic,hybrid,words-any")
    parser.add_argument("--json", help="write the full result here")
    args = parser.parse_args(argv)
    args.modes = args.modes.split(",")
    out = run(args)
    if args.json:
        Path(args.json).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(render(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
