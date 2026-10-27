"""Combine the outputs of ``compare_search.py`` into Markdown for review.

    python scripts/compare_report.py --questions FILE --out-dir DIR RESULT.json...

Writes ``summary.md`` (corpus, CPU cost per model, number of results per method) and
``pool-1.md``, ``pool-2.md``, ... : per question the union of the top results of every
method ("pooling"), each passage with its source and the ranks each method gave it, so
the passages can be judged for relevance once and every method scored on the same
judgments. Files stay below the size of one GitHub comment.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

LIMIT = 60000
SHORT = {"BAAI/bge-m3": "bge-m3", "Qwen/Qwen3-Embedding-0.6B": "qwen3-0.6b",
         "ibm-granite/granite-embedding-311m-multilingual-r2": "granite-r2",
         "intfloat/multilingual-e5-small": "e5-small"}


def method_rankings(results: list[dict]) -> dict:
    """{method label: {question id: ranking or {"error": ...}}}"""
    methods = {}
    for result in results:
        model = result["model"]
        for qid, modes in result["rankings"].items():
            for mode, ranking in modes.items():
                label = mode if model is None else f"{SHORT.get(model['model'], model['model'])}/{mode}"
                methods.setdefault(label, {})[qid] = ranking
    return methods


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--questions", required=True, type=Path)
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--depth", type=int, default=5, help="top results per method that are pooled")
    parser.add_argument("--chars", type=int, default=1000, help="passage text shown per pooled result")
    parser.add_argument("results", nargs="+", type=Path)
    args = parser.parse_args(argv)
    questions = json.loads(args.questions.read_text(encoding="utf-8"))["questions"]
    results = [json.loads(p.read_text(encoding="utf-8")) for p in args.results if p.is_file()]
    methods = method_rankings(results)
    args.out_dir.mkdir(parents=True, exist_ok=True)

    corpus = results[0]["corpus"] if results else {}
    lines = ["## Search comparison: full text, semantic and hybrid", "",
             f"Corpus: {corpus.get('documents')} documents, {corpus.get('chunks')} chunks "
             f"({', '.join(corpus.get('providers', []))}). Offline after the model download.", "",
             "| model | revision | licence | size MiB | dims | device | load s | embed s | chunks/s | peak RSS MiB | query ms |",
             "| --- | --- | --- | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: |"]
    for r in results:
        m, t = r["model"], r["timing"]
        if m is None:
            lines.append(f"| full text (BM25) | – | – | – | – | – | – | – | – | {t.get('peak_mib')} | {t.get('query_ms_mean')} |")
            continue
        lines.append(f"| {m['model']} | {str(m['revision'])[:10]} | {m.get('license')} | {m.get('size_mib')} | "
                     f"{m['dimensions']} | {m.get('device', 'cpu')} | {t.get('load_seconds')} | {t.get('embed_seconds')} | "
                     f"{t.get('chunks_per_second')} | {t.get('peak_mib')} | {t.get('query_ms_mean')} |")
    lines += ["", "Results per question and method (number returned, at most 10):", "",
              "| question | " + " | ".join(methods) + " |", "| --- |" + " ---: |" * len(methods)]
    for q in questions:
        cells = []
        for label in methods:
            ranking = methods[label].get(q["id"])
            cells.append("err" if isinstance(ranking, dict) else str(len(ranking or [])))
        lines.append(f"| {q['id']} | " + " | ".join(cells) + " |")
    (args.out_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    pool_doc, pool_json = [], {}
    for q in questions:
        pooled: dict = {}
        for label, by_question in methods.items():
            ranking = by_question.get(q["id"])
            if not isinstance(ranking, list):
                continue
            for item in ranking:
                entry = pooled.setdefault(item["chunk_id"], {"item": item, "ranks": {}})
                entry["ranks"][label] = item["rank"]
        selected = [e for e in pooled.values() if min(e["ranks"].values()) <= args.depth]
        selected.sort(key=lambda e: (min(e["ranks"].values()), -len(e["ranks"]), e["item"]["chunk_id"]))
        block = [f"### {q['id']}: {q['question']}", ""]
        pool_json[q["id"]] = {}
        for n, entry in enumerate(selected, 1):
            item, label = entry["item"], f"{q['id']}/P{n}"
            pool_json[q["id"]][item["chunk_id"]] = label
            ranks = ", ".join(f"{k} {v}" for k, v in sorted(entry["ranks"].items(), key=lambda kv: kv[1]))
            text = " ".join(item["text"].split())
            text = text if len(text) <= args.chars else text[:args.chars] + " …"
            heading = " > ".join(item.get("headings") or [])
            block.append(f"**{label}** · {item['provider']} {item.get('record_kind') or ''} {item['record_id']} · "
                         f"{(item.get('title') or '')[:140]}" + (f" · {heading[:100]}" if heading else ""))
            block.append(f"ranks: {ranks}")
            block.append(f"> {text}")
            block.append("")
        top = []
        for label, by_question in methods.items():
            ranking = by_question.get(q["id"])
            if isinstance(ranking, list):
                top.append(f"- {label}: " + " ".join(pool_json[q["id"]].get(i["chunk_id"], "·").split("/")[-1]
                                                     for i in ranking))
        block += ["Top 10 per method (P = pooled passage, · = not in the pool):", *top, ""]
        pool_doc.append("\n".join(block))
    (args.out_dir / "pool.json").write_text(json.dumps(pool_json, indent=1), encoding="utf-8")

    parts, current = [], ""
    for block in pool_doc:
        if current and len(current) + len(block) > LIMIT - 200:
            parts.append(current)
            current = ""
        current += block[:LIMIT - 200] + "\n"
    if current:
        parts.append(current)
    for n, part in enumerate(parts, 1):
        (args.out_dir / f"pool-{n}.md").write_text(f"## Search comparison: pooled passages, part {n}/{len(parts)}\n\n"
                                                   + part, encoding="utf-8")
    print(f"summary.md and {len(parts)} pool part(s) written to {args.out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
