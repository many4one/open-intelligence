"""Which must statements of the catalogue are present in the material each phase-B condition
sends to the model? Model-free diagnostic of the inputs, computed after the method freeze; it
changes no condition. A statement counts as present when all its quotations (or all quotations
of one alternative location) occur in the material (loose match, same as research.verify).

    uv run python eval/gold/v2-draft/input_coverage.py --pdf-dir DIR --passages-dir DIR \
        --run-config experiments/sanierung/phase-b/v1.1/run-config.json
"""

import argparse
import json
from pathlib import Path

from open_intelligence.research import verify
from open_intelligence.research.cli import b2c_selection, load_config, load_passages, load_questions
from open_intelligence.research.pages import DocumentText, load_documents, read_manifest

HERE = Path(__file__).resolve().parent


def locations(statement: dict):
    return [(statement["doc_id"], statement["quotes"])] + [
        (a["doc_id"], a["quotes"]) for a in statement.get("alternative_evidence", [])]


def present_in_passages(statement: dict, material_by_doc: dict) -> bool:
    """Passages: every quotation of one location occurs in the passages of that document."""
    for doc_id, quotes in locations(statement):
        text = material_by_doc.get(doc_id, "")
        if text and all(verify.loose(q["text"]) in text for q in quotes):
            return True
    return False


def present_on_pages(statement: dict, documents: dict) -> bool:
    """Whole pages: every quotation of one location verifies on its page among the given pages
    (the runner's check, including page breaks with running headers)."""
    for doc_id, quotes in locations(statement):
        document = documents.get(doc_id)
        if document and all(verify.locate(q["text"], document, verify.page_number(q["page"])).verified for q in quotes):
            return True
    return False


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pdf-dir", required=True)
    parser.add_argument("--passages-dir", required=True)
    parser.add_argument("--run-config", required=True)
    parser.add_argument("--json", help="write the result to this file")
    args = parser.parse_args(argv)
    config, _ = load_config(Path(args.run_config))
    base = Path(args.run_config).parent
    documents = load_documents(Path(args.pdf_dir), read_manifest(base / config["manifest"]))
    questions = load_questions(base / config["questions"], False)
    passages = {q["id"]: load_passages(args.passages_dir, q["id"]) for q in questions}
    selection = b2c_selection(config, documents, questions, passages)
    catalogue = {s["id"]: s for s in map(json.loads, (HERE / "aussagenkatalog.jsonl").read_text(encoding="utf-8").splitlines())}
    groups = {q["id"]: q["must_groups"] for q in json.loads((HERE / "questions.json").read_text(encoding="utf-8"))["questions"]}
    full = {d.doc_id: d for d in documents}

    def passage_material(items):
        joined = {}
        for p in items:
            joined[p["doc_id"]] = joined.get(p["doc_id"], "") + verify.loose(p["text"])
        return joined

    def page_material(items):
        chosen = {}
        for p in items:
            chosen.setdefault(p["doc_id"], set()).update(p["pages"])
        return {d.doc_id: DocumentText(d.doc_id, d.sha256, [pg for pg in d.pages if pg.number in chosen[d.doc_id]], d.tool)
                for d in documents if d.doc_id in chosen}

    result = {}
    for q in questions:
        b2b, b2c = passage_material(passages[q["id"]]), page_material(selection[q["id"]])
        rows = []
        for g in groups[q["id"]]:
            alts = [catalogue[a] for a in g["alternatives"]]
            rows.append({"group": g["id"], "b2b": any(present_in_passages(a, b2b) for a in alts),
                         "b2c": any(present_on_pages(a, b2c) for a in alts),
                         "full text": any(present_on_pages(a, full) for a in alts)})
        inputs = ("b2b", "b2c", "full text")
        result[q["id"]] = {"groups": rows, **{name: f"{sum(r[name] for r in rows)}/{len(rows)}" for name in inputs}}
    for qid, r in result.items():
        print(qid, {k: v for k, v in r.items() if k != "groups"})
        for row in r["groups"]:
            print("  ", row)
    if args.json:
        Path(args.json).write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
