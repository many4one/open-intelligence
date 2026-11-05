"""``answer``: read original PDFs with a language model and answer research questions with
checked quotations (experimental; the runner of phase B, method v1.1).

    open-intelligence answer --run-config FILE --pdf-dir DIR --out NEW_DIR --actor NAME
                             [--mode dry-run|probe|run] [--passages-dir DIR]
                             [--ledger-id ID] [--prior-ledgers DIR] [--ledger-adjustments FILE]
                             [--check-endpoint] [--allow-external] [--allow-holdout]

Everything that defines the experiment comes from the run configuration (model, request
parameters, prices, total budget, conditions, repetitions, prompt files, questions, manifest);
it is recorded with its SHA-256. Only the endpoint and the key come from the environment
(``OI_MODEL_BASE_URL``, ``OI_MODEL_API_KEY``; ``OI_TRUSTED_MODEL_ENDPOINTS`` for a local server).

- ``dry-run``: loads and checks every input, plans every request with its size and worst-case
  cost, writes ``plan.json``/``plan.md``; contacts no model. ``--check-endpoint`` adds the free
  ``GET /models/<name>`` metadata request (no model invocation).
- ``probe``: exactly one minimal chat request with the registered parameters; checks the
  reported model name, the parameters, the usage report and the JSON reply.
- ``run``: the probe request, then every condition, repetition by repetition, under one cost
  ledger. A fatal error (budget, model mismatch, changed parameters, authentication, server-side
  truncation) stops before the next request; other errors are recorded for that condition.

Exit codes as in ``cli_common``.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import sys
import uuid

from open_intelligence.ai.model import ModelError, parse_trusted_endpoints
from open_intelligence.cli_common import FAILED, OK, PARTIAL, USAGE
from open_intelligence.research import reading, verify
from open_intelligence.research.budget import BudgetError, Ledger, Prices, prior_spent
from open_intelligence.research.model import ExperimentModel, ModelSpec, ResearchError, endpoint_check
from open_intelligence.research.pages import PageExtractionError, load_documents, read_manifest

MODEL_TRANSPORT = None   # tests: replaces the HTTP transport of the model adapter
ENDPOINT_OPENER = None   # tests: replaces urlopen for --check-endpoint
MODES = ("dry-run", "probe", "run")
REALISTIC = {"chars_per_token": 3.3, "answer_tokens": 2500, "multi_answer_tokens": 7000, "extract_tokens": 2500,
             "probe_tokens": 10}


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="open-intelligence answer",
                                description="Answer research questions by reading original PDFs with a language "
                                            "model; every quotation is checked against the page text (experimental)")
    p.add_argument("--actor", required=True, help="name of the local operator, recorded in the run context")
    p.add_argument("--run-config", required=True, help="JSON run configuration (model, prices, budget, conditions)")
    p.add_argument("--pdf-dir", required=True, help="directory with the original PDFs named in the manifest")
    p.add_argument("--out", required=True, help="new output directory (must not exist)")
    p.add_argument("--mode", choices=MODES, default="dry-run", help="dry-run (default), probe or run")
    p.add_argument("--passages-dir", help="directory with A0-<question>-top20.json (E8a output), for b2b and b2c")
    p.add_argument("--ledger-id", default=os.environ.get("OI_LEDGER_ID") or None,
                   help="identifier of this run's cost ledger (default: a new UUID)")
    p.add_argument("--prior-ledgers", help="directory with the cost ledgers of earlier runs (carried over)")
    p.add_argument("--ledger-adjustments", help="owner's spend entries for ledgers that were not closed")
    p.add_argument("--check-endpoint", action="store_true",
                   help="dry-run: also send the free GET /models/<name> request to the endpoint (no model call)")
    p.add_argument("--allow-external", action="store_true",
                   help="authorize sending the documents to an endpoint not listed in $OI_TRUSTED_MODEL_ENDPOINTS")
    p.add_argument("--allow-holdout", action="store_true", help="accept questions marked as holdout")
    p.add_argument("--expected-page-hashes", help="JSON {doc_id: [page text SHA-256, ...]}; stop if the extracted "
                                                  "page texts differ (other poppler version, other PDF)")
    p.add_argument("--source-commit", help="the reviewed commit this run executes (recorded; required for paid "
                                           "external runs)")
    p.add_argument("--write-page-hashes", help="dry-run: write the page text SHA-256 of this extraction to FILE")
    return p


def _fail(message: str, code: int) -> int:
    print(message, file=sys.stderr)
    return code


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = data if isinstance(data, str) else json.dumps(data, indent=1, ensure_ascii=False) + "\n"
    path.write_text(text, encoding="utf-8")


def load_config(path: Path) -> tuple[dict, str]:
    raw = Path(path).read_bytes()
    config = json.loads(raw)
    if config.get("format") != "open-intelligence-research-config/v1":
        raise ResearchError("config", "unknown run-configuration format")
    unknown = [c for c in config.get("conditions", []) if c not in reading.CONDITIONS]
    if not config.get("conditions") or unknown:
        raise ResearchError("config", f"conditions must be a non-empty subset of {', '.join(reading.CONDITIONS)}"
                                      + (f"; unknown: {', '.join(unknown)}" if unknown else ""))
    reps = config.get("repetitions")
    if not isinstance(reps, int) or not 1 <= reps <= 5:
        raise ResearchError("config", "repetitions must be 1 to 5")
    limits = config.get("max_output_tokens") or {}
    needed = {"probe"} | set(config["conditions"]) | ({"b2a_extract"} if set(config["conditions"]) & set(reading.B2A) else set())
    missing = sorted(k for k in needed if not isinstance(limits.get(k), int) or limits[k] < 1)
    if missing:
        raise ResearchError("config", f"max_output_tokens missing for {', '.join(missing)}")
    from hashlib import sha256
    return config, sha256(raw).hexdigest()


def load_questions(path: Path, allow_holdout: bool) -> list[dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    questions = []
    for q in data.get("questions", []):
        if not isinstance(q, dict) or not q.get("id") or not q.get("question"):
            continue
        if "holdout" in str(q.get("set", "")).lower() and not allow_holdout:
            raise ResearchError("config", f"question {q['id']} is a holdout question; holdout questions are measured "
                                          "once per frozen variant and need --allow-holdout")
        questions.append({"id": q["id"], "question": q["question"]})   # nothing else reaches the model
    if not questions:
        raise ResearchError("config", "no questions")
    return questions


def load_passages(directory: str | None, question_id: str) -> list[dict]:
    if not directory:
        raise ResearchError("config", "--passages-dir is required for b2b and b2c")
    path = Path(directory) / f"A0-{question_id}-top20.json"
    if not path.is_file():
        raise ResearchError("config", f"{path} is missing")
    records = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(records, list):
        raise ResearchError("config", f"{path}: expected a list of passages")
    return reading.passages_from_e8a(records)


# -- planning ------------------------------------------------------------------------------

def plan(config: dict, prompts: reading.Prompts, documents, questions, passages: dict, selection: dict,
         ledger: Ledger) -> dict:
    """Every request of the run with its size, its worst case and a rough realistic estimate."""
    limits, calls = config["max_output_tokens"], []
    corpus_chars = len(reading.corpus(documents))

    def add(label, key, chars, *, realistic_out, synthesis_tokens=None):
        if synthesis_tokens is not None:     # a synthesis input is only known after stage 1
            worst = ledger.cost(synthesis_tokens + ledger.overhead_tokens, limits[key])
            realistic_in = synthesis_tokens / 3
        else:
            worst = ledger.worst_case(chars, limits[key])
            realistic_in = chars / REALISTIC["chars_per_token"]
        calls.append({"label": label, "budget_key": key, "input_chars": chars, "max_output_tokens": limits[key],
                      "worst_case_usd": round(worst, 6), "realistic_usd": round(ledger.cost(realistic_in, realistic_out), 6)})

    add("probe", "probe", len(prompts.system("probe")) + 40, realistic_out=REALISTIC["probe_tokens"])
    for rep in range(1, config["repetitions"] + 1):
        stage1 = False
        for condition in config["conditions"]:
            if condition == "b1":
                add(f"b1-r{rep}", "b1", corpus_chars + len(prompts.system("b1")) + 600,
                    realistic_out=REALISTIC["multi_answer_tokens"])
            elif condition == "b1q":
                for q in questions:
                    add(f"b1q-r{rep}-{q['id']}", "b1q", corpus_chars + len(prompts.system("b1q")) + 300,
                        realistic_out=REALISTIC["answer_tokens"])
            elif condition in ("b2b", "b2c"):
                for q in questions:
                    chosen = passages[q["id"]] if condition == "b2b" else selection[q["id"]]
                    add(f"{condition}-r{rep}-{q['id']}", condition,
                        len(reading.render_passages(chosen)) + len(prompts.system("passages")) + 300,
                        realistic_out=REALISTIC["answer_tokens"])
            else:
                if not stage1:
                    stage1 = True
                    for d in documents:
                        add(f"b2a_extract-r{rep}-{d.doc_id}", "b2a_extract",
                            len(reading.render_document(d)) + len(prompts.system("b2a_extract")) + 600,
                            realistic_out=REALISTIC["extract_tokens"])
                bound = limits["b2a_extract"] * len(documents)
                if condition == "b2a":
                    add(f"b2a-r{rep}", "b2a", 0, synthesis_tokens=bound, realistic_out=REALISTIC["multi_answer_tokens"])
                else:
                    for q in questions:
                        add(f"{condition}-r{rep}-{q['id']}", condition, 0, synthesis_tokens=bound,
                            realistic_out=REALISTIC["answer_tokens"])
    return {"calls": calls, "requests": len(calls),
            "worst_case_usd": round(sum(c["worst_case_usd"] for c in calls), 4),
            "realistic_usd": round(sum(c["realistic_usd"] for c in calls), 4),
            "largest_request_chars": max(c["input_chars"] for c in calls),
            "assumptions": {"worst_case": f"input characters / {ledger.worst_chars_per_token} tokens + "
                                          f"{ledger.overhead_tokens}, full max_output_tokens, no cache discount; a "
                                          "synthesis input is bounded by the stage-1 output limits",
                            "realistic": REALISTIC}}


def b2c_selection(config, documents, questions, passages) -> dict:
    params = config.get("b2c") or {}
    out = {}
    for q in questions:
        budget = sum(len(p["text"]) for p in passages[q["id"]])
        out[q["id"]] = reading.select_pages_bm25(q["question"], documents, budget, k1=float(params.get("k1", 1.2)),
                                                 b=float(params.get("b", 0.75)))
    return out


def plan_markdown(p: dict, ledger: Ledger, selection: dict, endpoint: dict | None) -> str:
    lines = ["# Phase B plan (no model contacted)", "",
             f"Requests: {p['requests']}; worst case {p['worst_case_usd']:.4f} USD; rough realistic estimate "
             f"{p['realistic_usd']:.4f} USD; limit {ledger.total_usd} USD, carried over {ledger.prior_spent_usd:.4f} USD.",
             f"Largest request: {p['largest_request_chars']:,} characters.", "",
             "| request | max output tokens | input characters | worst case USD |", "| --- | ---: | ---: | ---: |"]
    lines += [f"| {c['label']} | {c['max_output_tokens']} | {c['input_chars']:,} | {c['worst_case_usd']:.4f} |"
              for c in p["calls"]]
    lines += ["", "B2c page selection (frozen page BM25, budget = b2b characters):", ""]
    for qid, pages in selection.items():
        lines.append(f"- {qid}: " + ", ".join(f"{x['doc_id']} p{x['pages'][0]}" for x in pages)
                     + f" ({sum(len(x['text']) for x in pages):,} characters)")
    if endpoint is not None:
        lines += ["", "Endpoint metadata check (GET /models/<name>, free, no model call): "
                      + json.dumps({k: endpoint.get(k) for k in ('status', 'id', 'owned_by', 'known',
                                                                  'endpoint_is_openai', 'error')})]
    return "\n".join(lines) + "\n"


# -- results ---------------------------------------------------------------------------------

def _markdown(result: dict) -> str:
    lines = [f"# {result['condition']}, Wiederholung {result['repetition']}", ""]
    if result.get("error"):
        lines += [f"Fehler: {result['error']['kind']}: {result['error']['message']}", ""]
    for a in result.get("answers", []):
        lines += [f"## {a['question_id']}", "", a["answer_markdown"], "", "Belege:", ""]
        for e in a["evidence"]:
            c = e.get("check", {})
            lines.append(f"- {e['id']} {e['doc_id']} S. {e['page']} ({e.get('speaker')}) – Zitat {c.get('status')}"
                         + (f" (gefunden S. {c.get('found_page')})" if c.get("status") == "wrong_page" else "")
                         + (f", Referenz {c.get('ref')}" if c.get("ref") else "") + f": \"{e['quote'][:300]}\"")
        c = a.get("checks", {})
        lines += ["", f"Prüfung: {c.get('verified')}/{c.get('evidence')} Zitate auf der angegebenen Seite gefunden; "
                      f"Zahlen ohne geprüftes Zitat: {', '.join(c.get('unsupported_numbers') or []) or 'keine'}", ""]
    lines += ["Eine gefundene Zitatstelle zeigt nur, dass die Seite diesen Text enthält, nicht, dass die Aussage "
              "daraus folgt oder wahr ist. Semantische Stützung und Bestätigung sind nicht bewertet."]
    return "\n".join(lines) + "\n"


def summary_markdown(results: list[dict], ledger: Ledger, model: ExperimentModel) -> str:
    lines = ["# Phase B run summary (automatic checks only)", "",
             f"Reported model: {model.pinned_model}; spent {ledger.spent_usd:.4f} USD (full input price; carried over "
             f"{ledger.prior_spent_usd:.4f} USD; limit {ledger.total_usd} USD).", "",
             "| condition | rep | question | evidence | verified | wrong page | not found | numbers w/o quote | note |",
             "| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | --- |"]
    for r in results:
        if r.get("error") and not r.get("answers"):
            lines.append(f"| {r['condition']} | {r['repetition']} | – | – | – | – | – | – | {r['error']['kind']} |")
        for a in r.get("answers", []):
            c = a["checks"]
            note = ""
            if "evidence_on_unverified_statements" in c:
                note = f"evidence on unverified statements: {c['evidence_on_unverified_statements']}"
            lines.append(f"| {r['condition']} | {r['repetition']} | {a['question_id']} | {c['evidence']} | {c['verified']} | "
                         f"{c['wrong_page']} | {c['by_status'].get('not_found', 0)} | {len(c['unsupported_numbers'])} | {note} |")
    return "\n".join(lines) + "\n"


def main(argv) -> int:
    args = build_parser().parse_args(argv)
    if not args.actor.strip():
        return _fail("--actor must name the local operator", USAGE)
    out = Path(args.out)
    if out.exists():
        return _fail(f"--out {out} already exists; give a new directory", USAGE)
    config_path = Path(args.run_config)
    try:
        config, config_sha = load_config(config_path)
        base = config_path.parent
        manifest = read_manifest(base / config["manifest"])
        questions = load_questions(base / config["questions"], args.allow_holdout)
        prompts = reading.Prompts.load(base, config["prompts"])
        spec = ModelSpec.from_config(config["model"])
        prices = Prices.from_config(config.get("prices_usd_per_mtok"))
        documents = load_documents(Path(args.pdf_dir), manifest)
        needs_passages = {"b2b", "b2c"} & set(config["conditions"])
        passages = {q["id"]: load_passages(args.passages_dir, q["id"]) for q in questions} if needs_passages else {}
        selection = b2c_selection(config, documents, questions, passages) if "b2c" in config["conditions"] else {}
        prior = prior_spent(Path(args.prior_ledgers) if args.prior_ledgers else None,
                            Path(args.ledger_adjustments) if args.ledger_adjustments else None)
    except (PageExtractionError, ResearchError, BudgetError, ValueError, KeyError, OSError, json.JSONDecodeError) as error:
        return _fail(f"Inputs: {error}", USAGE)
    by_id = {d.doc_id: d for d in documents}
    page_hashes = {d.doc_id: [p.sha256 for p in d.pages] for d in documents}
    if args.expected_page_hashes:
        try:
            expected = json.loads(Path(args.expected_page_hashes).read_text(encoding="utf-8"))["page_text_sha256"]
        except (OSError, ValueError, KeyError) as error:
            return _fail(f"--expected-page-hashes: {error}", USAGE)
        differing = sorted(d for d in set(expected) | set(page_hashes) if expected.get(d) != page_hashes.get(d))
        if differing:
            return _fail("Inputs: the extracted page texts differ from the reference for "
                         + ", ".join(differing) + f" ({documents[0].tool}); use the reference extraction environment "
                         "(Ubuntu 24.04, poppler-utils 24.02) and nothing is sent", USAGE)
    if args.write_page_hashes:
        if args.mode != "dry-run":
            return _fail("--write-page-hashes only in dry-run mode", USAGE)
    base_url = os.environ.get("OI_MODEL_BASE_URL", "")
    api_key = os.environ.get("OI_MODEL_API_KEY") or None
    try:
        trusted = parse_trusted_endpoints(os.environ.get("OI_TRUSTED_MODEL_ENDPOINTS"))
    except ModelError as error:
        return _fail(f"OI_TRUSTED_MODEL_ENDPOINTS: {error}", USAGE)
    out.mkdir(parents=True, mode=0o700)
    ledger_id = args.ledger_id or str(uuid.uuid4())
    budget = config.get("budget") or {}
    try:
        ledger = Ledger(out / "budget-ledger.json", ledger_id=ledger_id, prices=prices, total_usd=budget.get("total_usd"),
                        prior_spent_usd=prior["spent_usd"], worst_chars_per_token=float(budget.get("worst_chars_per_token", 2.0)))
    except BudgetError as error:
        return _fail(f"Budget: {error}", USAGE)
    the_plan = plan(config, prompts, documents, questions, passages, selection, ledger)
    context = {"format": "open-intelligence-research-run/v2", "created_at": reading.now(), "actor": args.actor,
               "mode": args.mode, "ledger_id": ledger_id, "github_run": os.environ.get("GITHUB_RUN_ID"),
               "run_config": {"path": str(config_path), "sha256": config_sha, "content": config},
               "questions": questions, "prompts": prompts.digests,
               "documents": {d.doc_id: {"pages": len(d.pages), "characters": d.characters, "pdf_sha256": d.sha256,
                                        "page_sha256": [p.sha256 for p in d.pages]} for d in documents},
               "pdftotext": documents[0].tool, "manifest_source_release": manifest.get("source_release"),
               "source_commit": args.source_commit,
               "page_hashes_checked_against": args.expected_page_hashes,
               "b2c_selection": {q: [{k: v for k, v in p.items() if k != "text"} for p in pages]
                                 for q, pages in selection.items()},
               "prior_ledgers": prior, "plan": {k: v for k, v in the_plan.items() if k != "calls"}}
    print(f"{len(documents)} document(s), {sum(len(d.pages) for d in documents)} pages, "
          f"{sum(d.characters for d in documents):,} characters; {the_plan['requests']} request(s) planned, worst case "
          f"{the_plan['worst_case_usd']:.4f} USD, realistic about {the_plan['realistic_usd']:.4f} USD; "
          f"limit {ledger.total_usd} USD, earlier runs {ledger.prior_spent_usd:.4f} USD", file=sys.stderr)

    if args.mode == "dry-run":
        endpoint = None
        if args.check_endpoint:
            if not base_url:
                return _fail("--check-endpoint needs OI_MODEL_BASE_URL", USAGE)
            endpoint = endpoint_check(base_url, api_key, spec.name, opener=ENDPOINT_OPENER)
            context["endpoint_check"] = endpoint
        if args.write_page_hashes:
            _write(Path(args.write_page_hashes), {"format": "open-intelligence-page-hashes/v1",
                                                  "extraction": documents[0].tool, "page_text_sha256": page_hashes})
        _write(out / "plan.json", the_plan)
        _write(out / "plan.md", plan_markdown(the_plan, ledger, selection, endpoint))
        ledger.close("closed")
        _write(out / "run-context.json", context)
        print(f"Written: {out}. No model was contacted"
              + ("; endpoint metadata checked (free)." if endpoint else "."), file=sys.stderr)
        return OK

    if not base_url:
        return _fail("OI_MODEL_BASE_URL is not set", USAGE)
    try:
        model = ExperimentModel(spec, base_url=base_url, api_key=api_key, trusted_endpoints=trusted,
                                **({"transport": MODEL_TRANSPORT} if MODEL_TRANSPORT else {}))
    except ModelError as error:
        return _fail(f"Model configuration: {error}", USAGE)
    external = not model.config.is_trusted
    if external:
        if not args.allow_external:
            return _fail(f"Not sent: the endpoint is not listed in OI_TRUSTED_MODEL_ENDPOINTS; re-run with "
                         "--allow-external if the sources permit external processing", USAGE)
        required = (config.get("external_processing") or {}).get("required_operation", "external-process")
        refused = [d["doc_id"] for d in manifest["documents"] if required not in (d.get("permitted_operations") or [])]
        if refused:
            return _fail(f"Not sent: the stored restrictions of {', '.join(refused)} do not permit {required} (ADR-039)",
                         USAGE)
        if prices is None:
            return _fail("Not sent: an external endpoint needs prices and a total budget in the run configuration", USAGE)
        if not (args.source_commit and re.fullmatch(r"[0-9a-f]{40}", args.source_commit)) or not args.expected_page_hashes:
            return _fail("Not sent: a paid run needs --source-commit (the full SHA of the reviewed commit) and "
                         "--expected-page-hashes", USAGE)
    context.update(model=model.describe(), disclosure={
        "external_transmission": external,
        "basis": "endpoint listed in OI_TRUSTED_MODEL_ENDPOINTS" if not external else
        "external service; authorized by the operator (--allow-external); every document's stored restrictions "
        "permit external processing (manifest permitted_operations)",
        "sent": "page texts of the manifest documents, archived passages of E8a, prompts and questions of the run "
                "configuration"})
    if args.mode == "run" and ledger.remaining_usd is not None:
        first = sum(c["worst_case_usd"] for c in the_plan["calls"] if c["label"] == "probe" or "-r1" in c["label"])
        if first > ledger.remaining_usd:
            return _fail(f"Not started: the worst case of the probe and one full repetition ({first:.4f} USD) exceeds "
                         f"the remaining budget ({ledger.remaining_usd:.4f} USD)", USAGE)
        context["worst_case_first_repetition_usd"] = round(first, 4)
    runner = reading.Runner(model, ledger, prompts, max_output_tokens=config["max_output_tokens"],
                            max_input_chars=int(config.get("max_input_chars", 1_200_000)), calls_dir=out / "calls")
    status, fatal, results = "completed", None, []

    # probe: the first request of every paid mode
    probe = {"started_at": reading.now()}
    try:
        data = runner.request("probe", "probe", prompts.system("probe"), "Gib jetzt das JSON-Objekt aus.")
        probe.update(ok=data.get("ok") is True, reply=data, reported_model=model.pinned_model,
                     call=runner.calls[-1])
        if not probe["ok"]:
            raise ResearchError("invalid_response", "the probe did not return {\"ok\": true}")
    except ResearchError as error:
        probe.update(ok=False, error={"kind": error.kind, "message": str(error)},
                     call=runner.calls[-1] if runner.calls else None)
        fatal = error
    _write(out / "probe.json", probe)

    if args.mode == "run" and fatal is None:
        disabled: set = set()
        for rep in range(1, config["repetitions"] + 1):
            summaries, stage1_error = None, None
            for condition in config["conditions"]:
                if fatal is not None:
                    break
                result = {"format": "open-intelligence-research-result/v2", "condition": condition,
                          "repetition": rep, "started_at": reading.now(), "answers": [], "details": {}}
                try:
                    if condition in disabled:
                        raise ResearchError("disabled", f"{condition} failed deterministically in an earlier repetition")
                    if condition == "b1":
                        data = reading.run_b1(runner, documents, questions, f"b1-r{rep}")
                        result["answers"] = [reading.verify_answer(a, by_id) for a in data["answers"]]
                        central = data["central_statements"]
                        for c in central:
                            doc = by_id.get(str(c.get("doc_id")))
                            c["check"] = (verify.locate(str(c.get("quote") or ""), doc, verify.page_number(c.get("page")))
                                          .as_dict() if doc else {"status": "unknown_document", "verified": False})
                        result["details"]["central_statements"] = central
                    elif condition == "b1q":
                        for q in questions:
                            result["answers"].append(reading.verify_answer(
                                reading.run_b1q(runner, documents, q, f"b1q-r{rep}-{q['id']}"), by_id))
                    elif condition in ("b2b", "b2c"):
                        for q in questions:
                            chosen = passages[q["id"]] if condition == "b2b" else selection[q["id"]]
                            answer = reading.run_passages(runner, condition, chosen, q, f"{condition}-r{rep}-{q['id']}")
                            result["answers"].append(reading.verify_answer(answer, by_id, passages=chosen))
                            result["details"][q["id"]] = {"passage_characters": sum(len(p["text"]) for p in chosen),
                                                          "passages": [{k: v for k, v in p.items() if k != "text"}
                                                                       for p in chosen]}
                    else:
                        if summaries is None and stage1_error is None:
                            try:
                                summaries = reading.run_b2a_stage1(runner, documents, questions, f"b2a_extract-r{rep}")
                                _write(out / "results" / f"b2a-stage1-r{rep}" / "summaries.json",
                                       {"repetition": rep, "checks": reading.stage1_checks(summaries),
                                        "summaries": summaries})
                            except ResearchError as error:
                                stage1_error = error
                        if stage1_error is not None:
                            raise ResearchError(stage1_error.kind, f"stage 1 failed: {stage1_error}")
                        index = reading.statement_index(summaries)
                        result["details"]["stage1"] = reading.stage1_checks(summaries)
                        if condition == "b2a":
                            answers, used = reading.run_b2a_synthesis(runner, summaries, questions, condition="b2a",
                                                                      label=f"b2a-r{rep}")
                            result["answers"] = [reading.verify_answer(a, by_id, statements=index) for a in answers]
                            result["details"]["statements_given"] = used
                        else:
                            for q in questions:
                                answer, used = reading.run_b2a_synthesis(runner, summaries, [q], condition=condition,
                                                                         label=f"{condition}-r{rep}-{q['id']}")
                                result["answers"].append(reading.verify_answer(answer, by_id, statements=index))
                                result["details"]["statements_given"] = used
                except ResearchError as error:
                    result["error"] = {"kind": error.kind, "message": str(error)}
                    if error.fatal:
                        fatal = error
                    elif error.kind in ("too_large", "bad_request"):
                        disabled.add(condition)
                result["finished_at"] = reading.now()
                results.append(result)
                directory = out / "results" / f"{condition}-r{rep}"
                _write(directory / "result.json", result)
                _write(directory / "answers.md", _markdown(result))
                print(f"  {condition} r{rep}: " + (", ".join(f"{a['question_id']} {a['checks']['verified']}/"
                                                             f"{a['checks']['evidence']}" for a in result["answers"])
                                                  or "no answers")
                      + (f"; {result['error']['kind']}" if result.get("error") else "")
                      + f"; spent {ledger.spent_usd:.4f} USD", file=sys.stderr)
            if fatal is not None:
                break
    if fatal is not None:
        status = f"stopped: {fatal.kind}"
    elif any(r.get("error") for r in results):
        status = "completed with errors"
    ledger.close("closed")
    context.update(status=status, fatal=None if fatal is None else {"kind": fatal.kind, "message": str(fatal)},
                   pinned_reported_model=model.pinned_model, calls=runner.calls,
                   ledger={k: v for k, v in ledger.as_dict().items() if k != "entries"},
                   finished_at=reading.now())
    _write(out / "run-context.json", context)
    if args.mode == "run":
        _write(out / "summary.md", summary_markdown(results, ledger, model))
    print(f"Written: {out}. Status: {status}. {len(runner.calls)} request(s), spent {ledger.spent_usd:.4f} USD "
          f"(limit {ledger.total_usd}, earlier runs {ledger.prior_spent_usd:.4f}).", file=sys.stderr)
    if fatal is not None:
        return FAILED
    return PARTIAL if status != "completed" else OK
