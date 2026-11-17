"""Compare stored analysis-full, analysis-lines and analysis-sections runs; reads runs, changes nothing, calls no model.

Keeps apart: evidence exactness, valid evidence selection, semantic support (never assessed
here), coverage and run time. The summary is free model text and is reported as unchecked.

    uv run python scripts/line_method_report.py work/lines-compare
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import median

from open_intelligence.bench import corpus as corpus_module, lines, metrics

CORPUS = Path("eval/bench/corpus/bt-cum-8-v1")
REFERENCE = Path("eval/bench/reference-v1/reference.jsonl")
METHODS = ("analysis-full", "analysis-lines", "analysis-sections")


def pieces(statement: dict) -> list[tuple[int, int, int]]:
    """(page, char_start, char_end) of every valid evidence piece of a statement."""
    if statement.get("evidence_pieces") is not None:
        return [(p["page"], p["char_start"], p["char_end"]) for p in statement["evidence_pieces"]] \
            if statement["evidence"]["valid"] else []
    e = statement["evidence"]
    return [(e["found_page"], e["char_start"], e["char_end"])] if e["valid"] and e.get("char_start") is not None else []


def strict(statement: dict, doc) -> bool:
    """Byte-identical to the text file at resolved offsets, on one page, which is the stated page."""
    e = statement["evidence"]
    if statement.get("evidence_pieces") is not None:
        return e["valid"] and all(p["bytes_identical"] and p["page_matches_position"] for p in statement["evidence_pieces"])
    return bool(e["valid"] and e.get("char_start") is not None and e.get("verbatim")
                and doc.text[e["char_start"]:e["char_end"]] == statement["quote"]
                and e.get("pages") == [statement.get("page")])


def evaluate(record: dict, corpus, reference: list[dict]) -> dict:
    doc = corpus.get(record["documents"][0]["doc_id"])
    out = record.get("output") or {}
    statements = out.get("statements") or []
    items = lines.lines(doc)
    valid = [s for s in statements if s["evidence"]["valid"]]
    numbers_outside = 0
    for s in valid:
        evidence_text = " ".join(doc.text[a:b] for _, a, b in pieces(s))
        numbers_outside += bool(metrics._statement_numbers(s) - metrics._tokens(evidence_text))
    spans = [(a, b) for s in valid for _, a, b in pieces(s)]
    ref_spans = [(r["id"], e["char_start"], e["char_end"]) for r in reference
                 for e in r["evidence"] if e["doc_id"] == doc.doc_id and e.get("char_start") is not None]
    touched = [rid for rid, a, b in ref_spans if any(x < b and a < y for x, y in spans)]
    cited_lines = sum(any(x < l["char_end"] and l["char_start"] < y for x, y in spans) for l in items)
    score = metrics.score(record, reference)
    rows = Counter_(r["status"] for r in score["coverage"]["rows"])
    summary_numbers = metrics._tokens(out.get("summary") or "")
    supported = set().union(*(metrics._tokens(" ".join(doc.text[a:b] for _, a, b in pieces(s))) for s in valid)) if valid else set()
    full_status = defaultdict(int)
    for s in statements:
        full_status[s["evidence"]["status"]] += 1
    over_400 = sum(len(s.get("quote") or "") > 400 for s in statements if s.get("evidence_pieces") is None)
    usage = record["usage"]
    return {"run_id": record["run_id"], "doc": doc.doc_id, "method": record["method"], "status": record["status"],
            "statements": len(statements), "valid": len(valid), "strict": sum(strict(s, doc) for s in statements),
            "status_counts": dict(full_status), "over_400": over_400,
            "line_checks": record.get("checks") if record["method"] in ("analysis-lines", "analysis-sections") else None,
            "numbers_outside_own_evidence": numbers_outside,
            "ref_spans": len(ref_spans), "ref_spans_touched": len(touched), "ref_ids_touched": sorted(set(touched)),
            "v1": {k: rows.get(k, 0) for k in ("covered", "covered_jointly", "evidence_only", "missed")},
            "lines_total": len(items), "lines_cited": cited_lines,
            "summary_numbers": len(summary_numbers), "summary_numbers_without_evidence": sorted(summary_numbers - supported),
            "seconds": usage["seconds"], "prompt_tokens": usage["prompt_tokens"],
            "completion_tokens": usage["completion_tokens"], "requests": usage["requests"],
            "raw": "\n".join(record.get("raw_replies") or [""]),
            "schema_problems": out.get("schema_problems") or [], "entities": len(out.get("entities") or []),
            "relations": len(out.get("relations") or []),
            "entities_relations_valid": sum(i["evidence"]["valid"] for k in ("entities", "relations") for i in out.get(k) or [])}


def Counter_(values):
    counts = defaultdict(int)
    for value in values:
        counts[value] += 1
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    corpus, reference = corpus_module.load(CORPUS), metrics.load_reference(REFERENCE)
    results = [evaluate(json.loads(p.read_text()), corpus, reference) for p in sorted((args.out / "runs").glob("*.json"))]
    if args.json:
        print(json.dumps([{k: v for k, v in r.items() if k != "raw"} for r in results], indent=1, ensure_ascii=False))
        return
    groups = defaultdict(list)
    for r in results:
        groups[(r["doc"], r["method"])].append(r)
    docs = sorted({r["doc"] for r in results}, key=lambda d: [r["doc"] for r in results].index(d))

    def per(key, fmt=str):
        return lambda rs: " / ".join(fmt(key(r)) for r in rs)

    rows = [
        ("Läufe abgeschlossen", lambda rs: f"{sum(r['status'] == 'completed' for r in rs)}/{len(rs)}"),
        ("Aussagen je Lauf", per(lambda r: r["statements"])),
        ("Belegexakt (byteidentisch, richtige Seite)", per(lambda r: f"{r['strict']}/{r['statements']}")),
        ("Beleg akzeptiert (Altbegriff verifiziert bzw. Verweis gültig)", per(lambda r: f"{r['valid']}/{r['statements']}")),
        ("Aussagen mit Zahl außerhalb des eigenen Belegs", per(lambda r: r["numbers_outside_own_evidence"])),
        ("Referenzbelegspannen berührt", per(lambda r: f"{r['ref_spans_touched']}/{r['ref_spans']}")),
        ("v1 covered + jointly / evidence_only / missed", per(lambda r: f"{r['v1']['covered']}+{r['v1']['covered_jointly']}/"
                                                                       f"{r['v1']['evidence_only']}/{r['v1']['missed']}")),
        ("Dokumentzeilen in gültigen Belegen", per(lambda r: f"{r['lines_cited']}/{r['lines_total']}")),
        ("Zusammenfassung: Zahlen ohne Beleg (ungeprüfter Freitext)", per(lambda r: len(r["summary_numbers_without_evidence"]))),
        ("Modellaufrufe", per(lambda r: r["requests"])),
        ("Sekunden", per(lambda r: f"{r['seconds']:.0f}")),
        ("Eingabetokens", per(lambda r: r["prompt_tokens"])),
        ("Ausgabetokens", per(lambda r: r["completion_tokens"])),
        ("verschiedene Rohantworten", lambda rs: f"{len({r['raw'] for r in rs})} von {len(rs)}"),
    ]
    methods = [m for m in METHODS if any(r["method"] == m for r in results)]
    for doc in docs:
        print(f"\n### {doc}\n\n| Kennzahl (Lauf 1 / 2 / 3) | " + " | ".join(methods) + " |\n| --- |" + " --- |" * len(methods))
        for label, fn in rows:
            print(f"| {label} | " + " | ".join(fn(groups[(doc, m)]) for m in methods) + " |")
    print("\n### Ablehnungen und Altstatus\n")
    for r in results:
        detail = (f"Verweise {r['line_checks']['ranges_valid']}/{r['line_checks']['ranges']} gültig, "
                  f"abgelehnt {r['line_checks']['rejected']}, ohne Verweis {r['line_checks']['no_reference']}, "
                  f"Gründe {({k: v for k, v in r['line_checks']['invalid_ranges'].items() if v})}"
                  + (f", Kontextverweise ungültig {r['line_checks']['context_ranges_invalid']}/{r['line_checks']['context_ranges']}"
                     if "context_ranges" in r["line_checks"] else "")
                  if r["line_checks"] else f"Status {r['status_counts']}, >400 Zeichen {r['over_400']}")
        print(f"- {r['doc']} {r['method']} {r['run_id'][-4:]}: {detail}; Entitäten/Relationen gültig "
              f"{r['entities_relations_valid']}/{r['entities'] + r['relations']}; Schemaprobleme {len(r['schema_problems'])}")
    print("\n### Summen über alle Dokumente (Median je Lauf in Klammern)\n")
    for method in METHODS:
        rs = [r for r in results if r["method"] == method]
        if not rs:
            continue
        total = lambda k: sum(r[k] for r in rs)
        print(f"- {method}: {len(rs)} Läufe, {total('statements')} Aussagen (Median je Lauf {median(r['statements'] for r in rs)}), "
              f"belegexakt {total('strict')}, akzeptiert {total('valid')}, Zahl außerhalb eigenen Belegs "
              f"{total('numbers_outside_own_evidence')}, Referenzspannen berührt {total('ref_spans_touched')}/{total('ref_spans')}, "
              f"Aufrufe {total('requests')}, Sekunden {total('seconds'):.0f} (Median {median(r['seconds'] for r in rs):.0f}), "
              f"Eingabe-/Ausgabetokens {total('prompt_tokens')}/{total('completion_tokens')}")


if __name__ == "__main__":
    main()
