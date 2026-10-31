"""Error analysis of a finished gold measurement - reads files only, calls no model.

Input is what ``evaluate_gold.py measure`` and ``compare_search.py`` already wrote: the
``results.json`` of a measurement, optionally the ``results.json`` of an earlier measurement
on the SAME rankings (to separate the effect of changed labels), and the rankings. Output is
Markdown with:

- the earlier and the current measurement at k=10 with their denominators;
- per mode, how many spans are in the top k, at rank k+1..50, or not ranked at all;
- which spans only one mode finds;
- by speaker (government answer, claim of questioners or movers, quoted third party);
- chunk boundary, missing speaker cue and context, among the found spans;
- where the top k come from (chunks of the labelled documents or other corpus documents);
- relevance-2 spans no mode ranks, and the top k per question with the gold spans they hold.

Nothing here decides relevance: a chunk of another document counts as "other", not as wrong.

    python scripts/gold_error_analysis.py --results run/results.json [--earlier old/results.json] \\
        --documents eval/gold/v1/documents.json --rankings rankings-words.json --rankings rankings-semantic.json
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

KEYS = ("recall_rel2", "recall_rel1", "fact_recall", "required_facts_met")
LABELS = ("recall rel=2", "recall rel>=1", "fact recall", "required facts")


def _frac(v) -> str:
    return f"{v[0]}/{v[1]}"


def _rank(span: dict, mode: str):
    return (span.get("ranks", {}).get(mode) or {}).get("lenient")


def _within(span: dict, mode: str, k: int) -> bool:
    rank = _rank(span, mode)
    return rank is not None and rank <= k


def _best(span: dict, modes) -> int | None:
    ranks = [r for r in (_rank(span, m) for m in modes) if r is not None]
    return min(ranks) if ranks else None


def _order(ids) -> list[str]:
    return sorted(ids, key=lambda s: (len(s), s))


def rankings_by_question(paths: list[Path]) -> dict:
    merged: dict = {}
    for path in paths:
        for question, modes in json.loads(path.read_text(encoding="utf-8"))["rankings"].items():
            merged.setdefault(question, {}).update(modes)
    return merged


def analyse(results: dict, rankings: dict, documents: dict, earlier: dict | None = None, k: int = 10) -> str:
    """Markdown error analysis; ``documents`` maps text-original SHA-256 to doc id."""
    spans = results["spans"]
    modes = [m for m in ("words-all", "words-any", "semantic", "hybrid")
             if any(m in s.get("ranks", {}) for s in spans)]
    ks = str(k)
    out: list[str] = []
    if earlier is not None:
        out += [f"## Earlier and current measurement, same rankings (k={k})", "",
                "| question | mode | " + " | ".join(LABELS) + " |", "| --- | --- | " + " | ".join("---" for _ in KEYS) + " |"]
        for q, per in results["metrics"].items():
            for m in modes:
                a, b = earlier["metrics"].get(q, {}).get(m, {}).get(ks), per.get(m, {}).get(ks)
                if a and b:
                    out.append(f"| {q} | {m} | " + " | ".join(f"{_frac(a[x])} -> {_frac(b[x])}" for x in KEYS) + " |")
        before, now = {s["span_id"]: s for s in earlier["spans"]}, {s["span_id"]: s for s in spans}
        moved = Counter((before[s]["relevance"], now[s]["relevance"]) for s in now
                        if s in before and before[s]["relevance"] != now[s]["relevance"])
        out += ["", f"Spans: earlier {len(before)}, now {len(now)}; no longer counted: "
                f"{', '.join(_order(set(before) - set(now))) or 'none'}; new: {', '.join(_order(set(now) - set(before))) or 'none'}.",
                "Relevance that counts, earlier -> now: " +
                (", ".join(f"{a} -> {b}: {n}" for (a, b), n in sorted(moved.items())) or "unchanged") + ".", ""]
    out += [f"## Outcome per span (top {k}; rank {k + 1}-50; not ranked)", "",
            f"| mode | top {k} | rank {k + 1}-50 | not ranked |", "| --- | ---: | ---: | ---: |"]
    for m in modes:
        top = sum(_within(s, m, k) for s in spans)
        ranked = sum(_rank(s, m) is not None for s in spans)
        out.append(f"| {m} | {top} | {ranked - top} | {len(spans) - ranked} |")
    found = {m: {s["span_id"] for s in spans if _within(s, m, k)} for m in modes}
    union = set().union(*found.values()) if found else set()
    out += ["", f"In the top {k} of any mode: {len(union)} of {len(spans)}."]
    for m in modes:
        only = found[m] - set().union(*(found[o] for o in modes if o != m))
        if only:
            out.append(f"Only {m}: {', '.join(_order(only))}.")
    out += ["", f"## By speaker (top {k})", "",
            "| speaker | spans | relevance 2 / 1 / 0 | " + " | ".join(modes) + " | any mode |",
            "| --- | ---: | --- | " + " | ".join("---:" for _ in modes) + " | ---: |"]
    groups = defaultdict(list)
    for s in spans:
        groups[s.get("speaker")].append(s)
    for speaker, members in sorted(groups.items(), key=lambda x: (-len(x[1]), str(x[0]))):
        rel = Counter(s.get("relevance") for s in members)
        out.append(f"| {speaker} | {len(members)} | {rel[2]}/{rel[1]}/{rel[0]} | " +
                   " | ".join(str(sum(_within(s, m, k) for s in members)) for m in modes) +
                   f" | {sum(s['span_id'] in union for s in members)} |")
    claims = [s for s in spans if s["span_id"] in union and s.get("speaker") in ("questioners", "motion")]
    if claims:
        out.append("Claims of questioners or movers in a top list: " + "; ".join(
            f"{s['span_id']} ({s['speaker']}, questions {', '.join(s.get('question_ids') or [])}, " +
            ", ".join(f"{m} {_rank(s, m)}" for m in modes if _within(s, m, k)) + ")" for s in claims) + ".")
    misleading = [s for s in spans if s.get("doc_type_misleads")]
    if misleading:
        out.append("Document type would name another speaker: " +
                   ", ".join(f"{s['span_id']} ({s['speaker']}, document {s.get('doc_type_role')})" for s in misleading) + ".")
    out += ["", f"## Chunk boundary, speaker cue, context (spans in the top {k} of any mode)", ""]
    for name, test in (("quote split over two chunks", lambda s: s.get("chunk") == "split"),
                       ("speaker cue not in the chunk", lambda s: s.get("speaker_cue_in_chunk") is False),
                       ("context needed, in the same chunk", lambda s: s.get("context") == "in_chunk"),
                       ("context lost", lambda s: s.get("context") == "lost")):
        members = [s for s in spans if test(s)]
        out.append(f"- {name}: {len(members)} spans, {sum(s['span_id'] in union for s in members)} found"
                   + (f" ({', '.join(_order(s['span_id'] for s in members))})" if members else ""))
    out += ["", f"## Where the top {k} come from", "",
            f"| question | mode | chunks of labelled documents | chunks holding a gold span | other documents (most frequent) |",
            "| --- | --- | ---: | ---: | --- |"]
    holding = defaultdict(set)
    for s in spans:
        for chunk in s.get("chunks") or []:
            for q in s.get("question_ids") or []:
                holding[(q, chunk)].add(s["span_id"])
    for q in results["metrics"]:
        for m in modes:
            hits = (rankings.get(q) or {}).get(m) or []
            top = hits[:k]
            if not top:
                out.append(f"| {q} | {m} | 0/0 | 0 | (no result) |")
                continue
            own = sum(h["sha256"] in documents for h in top)
            gold = sum(bool(holding.get((q, h["chunk_id"]))) for h in top)
            other = Counter(h.get("title", "")[:60].replace("|", "/") for h in top if h["sha256"] not in documents)
            out.append(f"| {q} | {m} | {own}/{len(top)} | {gold} | " +
                       "; ".join(f"{t} ({n})" for t, n in other.most_common(2)) + " |")
    unranked = [s for s in spans if s.get("relevance") == 2 and _best(s, modes) is None]
    near = [s for s in spans if s.get("relevance") == 2 and (_best(s, modes) or 0) > k]
    out += ["", "## Relevance-2 spans", "",
            f"- in no ranking of any mode (top 50): {len(unranked)} of {sum(s.get('relevance') == 2 for s in spans)}"
            + (": " + ", ".join(f"{s['span_id']} ({s['doc_id']})" for s in unranked) if unranked else ""),
            f"- best rank {k + 1}-50: {len(near)}" +
            (": " + ", ".join(f"{s['span_id']} ({_best(s, modes)})" for s in near) if near else "")]
    out += ["", f"## Top {k} per question", ""]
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
                    "other: " + h.get("title", "")[:44].replace("|", "/")
                held = _order(holding.get((q, h["chunk_id"]), ()))
                cells.append(where + (f" **{', '.join(held)}**" if held else ""))
            out.append(f"| {i + 1} | " + " | ".join(cells) + " |")
        out.append("")
    return "\n".join(out) + "\n"


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--results", required=True, help="results.json of evaluate_gold.py measure")
    parser.add_argument("--earlier", help="results.json of an earlier measurement on the same rankings")
    parser.add_argument("--documents", required=True, help="documents.json of the gold files")
    parser.add_argument("--rankings", action="append", required=True, help="compare_search.py output (repeatable)")
    parser.add_argument("--k", type=int, default=10)
    args = parser.parse_args(argv)
    documents = {d["text_original"]["sha256"]: d["doc_id"]
                 for d in json.loads(Path(args.documents).read_text(encoding="utf-8"))["documents"]}
    earlier = json.loads(Path(args.earlier).read_text(encoding="utf-8")) if args.earlier else None
    print(analyse(json.loads(Path(args.results).read_text(encoding="utf-8")),
                  rankings_by_question([Path(p) for p in args.rankings]), documents, earlier, args.k), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
