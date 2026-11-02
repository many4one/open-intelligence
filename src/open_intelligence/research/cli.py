"""``answer``: read original PDFs with a language model and answer research questions with
checked quotations (experimental, phase F1 of the 2026-11 review).

    open-intelligence answer --pdf-dir DIR --manifest FILE --questions FILE --prompts DIR
                             --condition b1|b2a|b2b|b2c --out NEW_DIR --actor NAME
                             [--model M] [--base-url URL] [--allow-external] [--passages-dir DIR]
                             [--repeat N] [--budget-usd X] [--max-input-chars N] [--no-strict-model]
                             [--dry-run]

Inputs are a directory of PDFs with a manifest of their SHA-256 (fail closed on mismatch), a
questions file (``questions[].id``, ``question``), the registered prompt files, and for the
retrieval condition b2b the archived E8a passage files ``A0-<question>-top20.json``. Output per
repetition: ``<out>/<condition>-r<k>/result.json`` and ``answers.md``; ``run-context.json``
records inputs, prompt digests, model configuration and the model-call journal (no key).
External endpoints need ``--allow-external`` and a manifest that states
``"external_processing_permitted": true`` for its sources (ADR-039). Exit codes as in
``cli_common``.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

from open_intelligence.ai.analyze import Budget
from open_intelligence.ai.model import ModelConfig, ModelError, OpenAICompatibleModel
from open_intelligence.cli_common import FAILED, OK, USAGE
from open_intelligence.research import reading
from open_intelligence.research.pages import PageExtractionError, load_documents, read_manifest

MODEL_FACTORY = None   # tests: callable(config) -> model with .complete(messages)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="open-intelligence answer",
                                description="Answer research questions by reading original PDFs with a language "
                                            "model; every quotation is checked against the page text (experimental)")
    p.add_argument("--actor", required=True, help="name of the local operator, recorded in the run context")
    p.add_argument("--pdf-dir", required=True, help="directory with the original PDFs named in the manifest")
    p.add_argument("--manifest", required=True, help="JSON manifest: documents[] with doc_id, file, sha256")
    p.add_argument("--questions", required=True, help="JSON file with questions[] (id, question)")
    p.add_argument("--prompts", required=True, help="directory with the registered prompt files")
    p.add_argument("--condition", required=True, choices=reading.CONDITIONS, help="comparison condition")
    p.add_argument("--out", required=True, help="new output directory (must not exist)")
    p.add_argument("--question-ids", help="comma-separated subset of question ids (default: all)")
    p.add_argument("--passages-dir", help="b2b: directory with A0-<question>-top20.json (E8a output)")
    p.add_argument("--budget-chars", help="b2c: JSON file {question_id: characters}; default: size of the b2b "
                                          "passages of the same question from --passages-dir")
    p.add_argument("--repeat", type=int, default=1, choices=range(1, 6), metavar="N", help="repetitions (1-5)")
    p.add_argument("--model", default=os.environ.get("OI_MODEL"), help="model name (default: $OI_MODEL)")
    p.add_argument("--base-url", default=os.environ.get("OI_MODEL_BASE_URL"),
                   help="OpenAI-compatible API base URL (default: $OI_MODEL_BASE_URL)")
    p.add_argument("--allow-external", action="store_true",
                   default=os.environ.get("OI_ALLOW_EXTERNAL_MODEL") == "1",
                   help="authorize sending the documents to an endpoint not listed in $OI_TRUSTED_MODEL_ENDPOINTS")
    p.add_argument("--max-output-tokens", type=int, help="output-token limit per request ($OI_MODEL_MAX_OUTPUT_TOKENS)")
    p.add_argument("--timeout", type=float, help="seconds per model request ($OI_MODEL_TIMEOUT)")
    p.add_argument("--budget-usd", type=float, help="hard cost limit for this run (needs prices, $OI_MODEL_PRICES)")
    p.add_argument("--max-input-chars", type=int, default=reading.DEFAULT_MAX_INPUT_CHARS,
                   help="refuse (never cut) a model call with more characters than this")
    p.add_argument("--no-strict-model", dest="strict_model", action="store_false",
                   help="accept a reported model name that differs from the requested one (recorded, not hidden)")
    p.add_argument("--dry-run", action="store_true", help="load and check inputs, report sizes; contact no model")
    return p


def _fail(message: str, code: int) -> int:
    print(message, file=sys.stderr)
    return code


def _questions(path: str, subset: str | None) -> list[dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    questions = [{"id": q["id"], "question": q["question"]} for q in data.get("questions", [])
                 if isinstance(q, dict) and q.get("id") and q.get("question")]
    if subset:
        wanted = [s.strip() for s in subset.split(",") if s.strip()]
        questions = [q for q in questions if q["id"] in wanted]
        missing = set(wanted) - {q["id"] for q in questions}
        if missing:
            raise ValueError(f"unknown question ids: {', '.join(sorted(missing))}")
    if not questions:
        raise ValueError("no questions")
    return questions


def _passages(directory: str | None, question_id: str) -> list[dict]:
    if not directory:
        raise ValueError("--passages-dir is required for b2b (and for the b2c budget unless --budget-chars is given)")
    path = Path(directory) / f"A0-{question_id}-top20.json"
    if not path.is_file():
        raise ValueError(f"{path} is missing")
    records = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(records, list):
        raise ValueError(f"{path}: expected a list of passages")
    return reading.passages_from_e8a(records)


def _markdown(result: dict) -> str:
    lines = [f"# Bedingung {result['condition']}, Wiederholung {result['repetition']}", ""]
    for a in result["answers"]:
        lines += [f"## {a['question_id']}", "", a["answer_markdown"], "", "Belege:", ""]
        for e in a["evidence"]:
            check = e.get("check", {})
            lines.append(f"- {e['id']} {e['doc_id']} S. {e['page']} [{e.get('speaker')}] – Zitat {check.get('status')}"
                         + (f" (gefunden S. {check.get('found_page')})" if check.get("status") == "wrong_page" else "")
                         + f": \"{e['quote'][:300]}\"")
        c = a.get("checks", {})
        lines += ["", f"Prüfung: {c.get('verified')}/{c.get('evidence')} Zitate gefunden; Zahlen ohne Beleg: "
                      f"{', '.join(c.get('unsupported_numbers') or []) or 'keine'}", ""]
        if a.get("not_answerable"):
            lines += ["Nicht beantwortbar laut Modell:"] + [f"- {x}" for x in a["not_answerable"]] + [""]
    lines += ["Hinweis: Eine gefundene Zitatstelle zeigt, dass die Seite diesen Text enthält. Sie zeigt nicht, dass "
              "die Aussage daraus folgt oder wahr ist. Semantische Stützung und unabhängige Bestätigung sind nicht "
              "bewertet."]
    return "\n".join(lines)


def main(argv) -> int:
    args = build_parser().parse_args(argv)
    if not args.actor.strip():
        return _fail("--actor must name the local operator", USAGE)
    out = Path(args.out)
    if out.exists():
        return _fail(f"--out {out} already exists; give a new directory", USAGE)
    try:
        manifest = read_manifest(Path(args.manifest))
        questions = _questions(args.questions, args.question_ids)
        prompts = reading.Prompts.load(args.prompts)
        documents = load_documents(Path(args.pdf_dir), manifest)
    except (PageExtractionError, reading.ResearchError, ValueError, OSError, json.JSONDecodeError) as error:
        return _fail(f"Inputs: {error}", USAGE)
    by_id = {d.doc_id: d for d in documents}
    sizes = {d.doc_id: {"pages": len(d.pages), "characters": d.characters, "sha256": d.sha256} for d in documents}
    total = sum(s["characters"] for s in sizes.values())
    config = None
    if not args.dry_run:
        try:
            config = ModelConfig.from_env(model=args.model, base_url=args.base_url,
                                          max_output_tokens=args.max_output_tokens, timeout=args.timeout)
        except ModelError as error:
            return _fail(f"Model configuration: {error}", USAGE)
        if not config.is_trusted:
            if not args.allow_external:
                return _fail(f"Not sent: {config.base_url} is not listed in OI_TRUSTED_MODEL_ENDPOINTS; re-run with "
                             "--allow-external if the sources permit external processing", USAGE)
            if manifest.get("external_processing_permitted") is not True:
                return _fail("Not sent: the manifest does not state external_processing_permitted: true for its "
                             "sources (ADR-039)", USAGE)
        if args.budget_usd is not None and config.price_input_per_mtok is None:
            return _fail("--budget-usd needs prices (OI_MODEL_PRICES or OI_MODEL_PRICE_*_PER_MTOK)", USAGE)
    print(f"{len(documents)} document(s), {sum(s['pages'] for s in sizes.values())} pages, {total:,} characters; "
          f"condition {args.condition}, {len(questions)} question(s), {args.repeat} repetition(s)", file=sys.stderr)
    if args.dry_run:
        for doc_id, s in sizes.items():
            print(f"  {doc_id}: {s['pages']} pages, {s['characters']:,} characters, {s['sha256'][:16]}...")
        print("No model was contacted.", file=sys.stderr)
        return OK

    out.mkdir(parents=True, mode=0o700)
    context = {"format": "open-intelligence-research-run/v1", "created_at": reading.now(), "actor": args.actor,
               "condition": args.condition, "repetitions": args.repeat, "questions": questions,
               "documents": sizes, "total_characters": total, "pdftotext": documents[0].tool,
               "manifest": {"path": str(args.manifest), "source_release": manifest.get("source_release"),
                            "external_processing_permitted": manifest.get("external_processing_permitted")},
               "prompts": prompts.digests, "model": config.describe(),
               "disclosure": {"external_transmission": not config.is_trusted,
                              "basis": "endpoint listed in OI_TRUSTED_MODEL_ENDPOINTS" if config.is_trusted
                              else "external service; authorized by the operator (--allow-external); sources are "
                                   "official works whose terms permit processing (manifest)"},
               "budget_usd": args.budget_usd, "max_input_chars": args.max_input_chars,
               "strict_model": args.strict_model, "runs": []}
    model = (MODEL_FACTORY or OpenAICompatibleModel)(config)
    journal = reading.Journal(config, Budget(args.budget_usd), args.max_input_chars, args.strict_model)
    failure = None
    for repetition in range(1, args.repeat + 1):
        before = len(journal.calls)
        result = {"format": "open-intelligence-research-result/v1", "condition": args.condition,
                  "repetition": repetition, "started_at": reading.now(), "answers": [], "details": {}}
        try:
            if args.condition == "b1":
                data = reading.condition_b1(documents, questions, model, prompts, journal)
                result["answers"] = [reading.verify_answer(a, by_id) for a in data["answers"]]
                result["details"] = {"central_statements": data["central_statements"], "input_chars": data["input_chars"]}
            elif args.condition == "b2a":
                data = reading.condition_b2a(documents, questions, model, prompts, journal)
                result["answers"] = [reading.verify_answer(a, by_id) for a in data["answers"]]
                result["details"] = {"document_summaries": data["document_summaries"],
                                     "synthesis_input_chars": data["input_chars"]}
            else:
                budgets = json.loads(Path(args.budget_chars).read_text(encoding="utf-8")) if args.budget_chars else {}
                for question in questions:
                    if args.condition == "b2b":
                        passages = _passages(args.passages_dir, question["id"])
                    else:
                        budget = budgets.get(question["id"]) if budgets else \
                            sum(len(p["text"]) for p in _passages(args.passages_dir, question["id"]))
                        passages = reading.select_pages_bm25(question["question"], documents, int(budget))
                    data = reading.condition_passages(args.condition, question, passages, model, prompts, journal)
                    result["answers"].append(reading.verify_answer(data["answer"], by_id, passages))
                    result["details"][question["id"]] = {
                        "passages": [{k: v for k, v in p.items() if k != "text"} for p in passages],
                        "passage_characters": sum(len(p["text"]) for p in passages), "input_chars": data["input_chars"]}
        except (reading.ResearchError, ModelError, ValueError, OSError) as error:
            kind = getattr(error, "kind", type(error).__name__)
            result["error"] = {"kind": kind, "message": str(error)}
            failure = f"{args.condition} r{repetition}: {kind}: {error}"
        result["calls"] = [c.__dict__ for c in journal.calls[before:]]
        result["finished_at"] = reading.now()
        directory = out / f"{args.condition}-r{repetition}"
        directory.mkdir(mode=0o700)
        (directory / "result.json").write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        (directory / "answers.md").write_text(_markdown(result), encoding="utf-8")
        context["runs"].append({"repetition": repetition, "directory": str(directory), "error": result.get("error")})
        summary = ", ".join(f"{a['question_id']}: {a['checks']['verified']}/{a['checks']['evidence']} Zitate"
                            for a in result["answers"])
        print(f"  r{repetition}: {summary or 'no answers'}" + (f"; error: {failure}" if result.get("error") else ""),
              file=sys.stderr)
        if failure:
            break
    context["usage"] = journal.summary()
    (out / "run-context.json").write_text(json.dumps(context, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    usage = context["usage"]
    print(f"Written: {out}. {usage['requests']} model request(s), {usage['prompt_tokens']:,} input and "
          f"{usage['completion_tokens']:,} output tokens"
          + (f", about {usage['cost_usd']:.4f} USD" if usage["cost_usd"] is not None else "") + ".", file=sys.stderr)
    return FAILED if failure else OK
