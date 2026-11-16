"""``open-intelligence bench``: compare local and API models on the same documents.

  bench hardware                       facts about this machine and the model sizes that fit
  bench models [--check]               the model catalogue; --check asks the installed runtimes
  bench corpus [--pdf-dir DIR]         the test corpus, verified; with PDFs: digests compared
  bench check-model --model KEY        local model: version, output constraint, speed, memory (tiny request)
  bench estimate ...                   what a run would send and cost; contacts no model
  bench run ...                        run a test and store the result
  bench show RUN                       statements with their quotation checks
  bench score RUN [RUN ...]            quality metrics against the reference set
  bench compare RUN_A RUN_B            two runs side by side
  bench additions RUN                  verified statements the reference set does not contain
  bench report RUN [--to FILE]         one Markdown report of a run: checks, coverage, additions, operation
  bench rate RUN STATEMENT RATING      record a manual rating (correct, partly, incorrect, unsupported)
  bench ui                             local web interface (Streamlit, 127.0.0.1 only)

A local model never needs a network connection. An API model needs --allow-external,
--max-cost-usd and --confirm SEND; the text that leaves the machine is named before it is sent.
Exit codes: 0 done, 2 usage/configuration/refused, 3 completed with a failed request, 4 failed.
"""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

from open_intelligence.bench import adapters, catalog, corpus as corpus_module, hardware, metrics, pipeline, reference
from open_intelligence.research.model import ResearchError

OK, USAGE, PARTIAL, FAILED = 0, 2, 3, 4
DEFAULT_CORPUS = "eval/bench/corpus/bt-cum-8-v1"
DEFAULT_REFERENCE = "eval/bench/reference-v1/reference.jsonl"
DEFAULT_QUESTIONS = "eval/gold/v2-draft/questions.json"
DEFAULT_OUT = "work/bench"
TRANSPORT = None       # tests: replaces the HTTP transport of the adapters
HARDWARE_RUN = None    # tests: replaces the system commands of the hardware probe


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="open-intelligence bench", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)

    def common(s, *, out=True):
        s.add_argument("--corpus", default=DEFAULT_CORPUS, help=f"corpus directory (default {DEFAULT_CORPUS})")
        s.add_argument("--models", help="model catalogue (default: the built-in models.json)")
        if out:
            s.add_argument("--out", default=DEFAULT_OUT, help=f"result directory (default {DEFAULT_OUT}, git-ignored)")
        s.add_argument("--json", action="store_true", help="print JSON")

    s = sub.add_parser("hardware", help="machine facts and fitting model sizes")
    s.add_argument("--models")
    s.add_argument("--json", action="store_true")

    s = sub.add_parser("models", help="list the model catalogue")
    s.add_argument("--models")
    s.add_argument("--check", action="store_true", help="ask installed local runtimes for the real model data (no API)")
    s.add_argument("--memory-gb", type=float, help="unified memory to plan for (default: this machine)")
    s.add_argument("--json", action="store_true")

    s = sub.add_parser("corpus", help="show and verify the test corpus")
    s.add_argument("--corpus", default=DEFAULT_CORPUS)
    s.add_argument("--pdf-dir", help="directory with the original PDFs: compare their SHA-256 with the corpus")
    s.add_argument("--json", action="store_true")

    s = sub.add_parser("build-corpus", help="build a new corpus version from SHA-256-verified PDFs (needs poppler)")
    s.add_argument("--pdf-dir", required=True)
    s.add_argument("--pdf-manifest", required=True)
    s.add_argument("--page-hashes", help="registered page-text hashes that the build must reproduce")
    s.add_argument("--id", required=True, help="corpus id, e.g. bt-cum-8-v1")
    s.add_argument("--to", required=True, help="new, empty directory")

    s = sub.add_parser("build-reference", help="resolve the statement catalogue against the corpus text")
    s.add_argument("--corpus", default=DEFAULT_CORPUS)
    s.add_argument("--catalogue", default="eval/gold/v2-draft/aussagenkatalog.jsonl")
    s.add_argument("--to", required=True)

    for name, text in (("estimate", "size and cost of a run; contacts no model"), ("run", "run a test")):
        s = sub.add_parser(name, help=text)
        common(s, out=name == "run")
        s.add_argument("--model", required=True, help="model key from 'bench models'")
        s.add_argument("--method", required=True, choices=pipeline.METHODS)
        s.add_argument("--doc", action="append", help="document id, repeatable; 'all' (default for questions)")
        s.add_argument("--question", help="question id from the questions file")
        s.add_argument("--ask", help="a question of your own (instead of --question)")
        s.add_argument("--questions", default=DEFAULT_QUESTIONS)
        s.add_argument("--allow-holdout", action="store_true", help="accept questions marked as holdout")
        s.add_argument("--budget-chars", type=int, default=30000, help="qa-pages: characters of page text (default 30000)")
        s.add_argument("--max-output-tokens", type=int, help="output limit per request (default: the model entry)")
        s.add_argument("--context-window", type=int, help="override the context window of the model entry")
        s.add_argument("--think", help="Ollama: hidden reasoning off/on or low/medium/high (default: the model entry)")
        s.add_argument("--format-mode", choices=("schema", "json", "none"),
                       help="Ollama output constraint (default: the model entry)")
        if name == "run":
            s.add_argument("--passages", help="qa-passages: JSON file with retrieval passages")
            s.add_argument("--from-run", action="append", help="qa-structured: stored analysis run to reuse, repeatable")
            s.add_argument("--repeat", type=int, default=1, help="repeat the test N times (reproducibility)")
            s.add_argument("--allow-external", action="store_true",
                           help="authorize sending document text to an API model")
            s.add_argument("--max-cost-usd", type=float, help="cost limit of this run (required for API models)")
            s.add_argument("--total-limit-usd", type=float, default=pipeline.DEFAULT_TOTAL_LIMIT_USD,
                           help="limit over all bench runs in --out (default 5)")
            s.add_argument("--prices-confirmed", action="store_true",
                           help="you checked the catalogue prices of this model on the provider's page")
            s.add_argument("--confirm", help="API models: the word SEND")

    s = sub.add_parser("check-model", help="probe a local model with a tiny request")
    s.add_argument("--model", required=True)
    s.add_argument("--models")
    s.add_argument("--context-window", type=int)
    s.add_argument("--think")
    s.add_argument("--json", action="store_true")

    for name, text in (("additions", "verified statements outside the reference set"),
                       ("report", "Markdown report of one run")):
        s = sub.add_parser(name, help=text)
        s.add_argument("run")
        s.add_argument("--out", default=DEFAULT_OUT)
        s.add_argument("--reference", default=DEFAULT_REFERENCE)
        s.add_argument("--questions", default=DEFAULT_QUESTIONS)
        if name == "report":
            s.add_argument("--to", help="write the report to this file instead of printing it")
        else:
            s.add_argument("--json", action="store_true")

    s = sub.add_parser("show", help="show a stored run")
    s.add_argument("run")
    s.add_argument("--out", default=DEFAULT_OUT)
    s.add_argument("--json", action="store_true")

    s = sub.add_parser("score", help="metrics of one or more runs")
    s.add_argument("runs", nargs="+")
    s.add_argument("--out", default=DEFAULT_OUT)
    s.add_argument("--reference", default=DEFAULT_REFERENCE)
    s.add_argument("--questions", default=DEFAULT_QUESTIONS)
    s.add_argument("--json", action="store_true")

    s = sub.add_parser("compare", help="two runs side by side")
    s.add_argument("run_a")
    s.add_argument("run_b")
    s.add_argument("--out", default=DEFAULT_OUT)
    s.add_argument("--reference", default=DEFAULT_REFERENCE)
    s.add_argument("--questions", default=DEFAULT_QUESTIONS)
    s.add_argument("--json", action="store_true")

    s = sub.add_parser("rate", help="record a manual rating of one model statement")
    s.add_argument("run")
    s.add_argument("statement")
    s.add_argument("rating", choices=metrics.RATINGS)
    s.add_argument("--note", default="")
    s.add_argument("--important-addition", action="store_true",
                   help="the statement is important and missing from the reference set")
    s.add_argument("--by", default=os.environ.get("USER", "reviewer"))
    s.add_argument("--out", default=DEFAULT_OUT)

    s = sub.add_parser("ui", help="start the local web interface")
    s.add_argument("--out", default=DEFAULT_OUT)
    s.add_argument("--corpus", default=DEFAULT_CORPUS)
    s.add_argument("--port", type=int, default=8502)
    return p


# -- helpers -------------------------------------------------------------------------------
def find_run(out: Path, name: str) -> Path:
    path = Path(name)
    if path.is_file():
        return path
    matches = sorted(p for p in (Path(out) / "runs").glob("*.json") if p.name.startswith(path.name))
    if len(matches) != 1:
        raise ResearchError("input", f"run '{name}': {len(matches)} matches in {Path(out) / 'runs'}")
    return matches[0]


def load_run(out: Path, name: str) -> dict:
    record = json.loads(find_run(out, name).read_text(encoding="utf-8"))
    if record.get("format") != pipeline.RUN_FORMAT:
        raise ResearchError("input", f"{name} is not a bench run")
    return record


def list_runs(out: Path) -> list[dict]:
    runs = []
    for path in sorted((Path(out) / "runs").glob("*.json"), reverse=True):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if record.get("format") == pipeline.RUN_FORMAT:
            runs.append(record)
    return runs


def load_questions(path: Path) -> list[dict]:
    if not Path(path).is_file():
        return []
    return json.loads(Path(path).read_text(encoding="utf-8")).get("questions") or []


def pick_question(args) -> dict:
    if args.ask:
        return {"id": "custom", "question": " ".join(args.ask.split())}
    if not args.question:
        raise ResearchError("config", "a question method needs --question ID or --ask TEXT")
    question = next((q for q in load_questions(args.questions) if q["id"] == args.question), None)
    if question is None:
        raise ResearchError("config", f"question {args.question} is not in {args.questions}")
    if "holdout" in str(question.get("set", "")).lower() and not args.allow_holdout:
        raise ResearchError("config", f"{args.question} is a holdout question: measure it once per frozen setup, "
                                      "not while tuning (--allow-holdout)")
    return question


def pick_entry(args) -> adapters.ModelEntry:
    entries = catalog.load(Path(args.models) if args.models else None)
    if args.model not in entries:
        raise ResearchError("config", f"model {args.model} is not in the catalogue; see 'bench models'")
    entry = entries[args.model]
    changes = {}
    if getattr(args, "context_window", None):
        changes["context_window"] = args.context_window
    if getattr(args, "format_mode", None):
        changes["format_mode"] = args.format_mode
    think = getattr(args, "think", None)
    if think is not None:
        changes["think"] = {"off": False, "false": False, "on": True, "true": True}.get(think.lower(), think.lower())
    return adapters.ModelEntry(**{**entry.__dict__, **changes}) if changes else entry


def pick_docs(args, corpus) -> list[str]:
    wanted = args.doc or (["all"] if args.method in pipeline.QA_METHODS else None)
    if not wanted:
        raise ResearchError("config", "an analysis needs --doc ID (or --doc all)")
    if "all" in wanted:
        return [d.doc_id for d in corpus.documents]
    unknown = [d for d in wanted if corpus.get(d) is None]
    if unknown:
        raise ResearchError("config", f"not in the corpus: {', '.join(unknown)}")
    return wanted


def _gb(value) -> str:
    return "–" if value is None else f"{value:.1f} GB"


def _table(rows: list[list], header: list[str]) -> str:
    rows = [[("–" if c is None else str(c)) for c in row] for row in rows]
    widths = [max(len(header[i]), *(len(r[i]) for r in rows)) if rows else len(header[i]) for i in range(len(header))]
    line = lambda cells: "  ".join(c.ljust(w) for c, w in zip(cells, widths)).rstrip()   # noqa: E731
    return "\n".join([line(header), line(["-" * w for w in widths])] + [line(r) for r in rows])


# -- commands ------------------------------------------------------------------------------
def cmd_hardware(args) -> int:
    facts = hardware.probe(**({} if HARDWARE_RUN is None else {"run": HARDWARE_RUN}))
    entries = catalog.load(Path(args.models) if args.models else None)
    advice = None
    if facts["unified_memory_gb"]:
        advice = catalog.recommend(entries, facts["unified_memory_gb"], facts["free_disk_gb"])
    if args.json:
        print(json.dumps({"hardware": facts, "recommendation": advice}, indent=1, ensure_ascii=False))
        return OK
    print("Measured on this machine:")
    for label, key in (("System", "system"), ("OS version", "os_version"), ("Chip", "chip"), ("GPU", "gpu"),
                       ("GPU cores", "gpu_cores"), ("Metal", "metal"), ("Unified memory (GB)", "unified_memory_gb"),
                       ("Available memory now (GB)", "available_memory_gb"), ("Free disk (GB)", "free_disk_gb"),
                       ("GPU memory limit (MB, 0 = default)", "gpu_memory_limit_mb")):
        print(f"  {label:<36} {facts.get(key) if facts.get(key) is not None else 'not reported'}")
    for name, version in facts["runtimes"].items():
        print(f"  runtime {name:<28} {version or 'not installed'}")
    if not facts["apple_silicon"]:
        print("\nThis is not an Apple Silicon Mac: the figures above describe this machine, not the target Mac.")
    if advice:
        print(f"\nEstimate: about {advice['usable_for_model_gb']} GB usable for a model ({advice['rule']}).")
        rows = [[tier, (m or {}).get("model"), (m or {}).get("context_window"), _gb((m or {}).get("estimated_memory_gb")),
                 _gb((m or {}).get("download_gb")), (m or {}).get("long_documents"), (m or {}).get("basis")]
                for tier, m in advice["tiers"].items()]
        print(_table(rows, ["tier", "model", "context", "memory (est.)", "download", "long documents", "data"]))
        print("Sizes marked 'unverified' are not confirmed by the vendor page; nothing is downloaded by this command.")
    return OK


def cmd_models(args) -> int:
    entries = catalog.load(Path(args.models) if args.models else None)
    memory = args.memory_gb
    if memory is None:
        memory = hardware.probe(**({} if HARDWARE_RUN is None else {"run": HARDWARE_RUN}))["unified_memory_gb"]
    usable = catalog.usable_memory_gb(memory) if memory else None
    rows, data = [], []
    for entry in entries.values():
        need = catalog.memory_estimate_gb(entry)
        item = {**entry.describe(), "tier": entry.info.get("tier"), "download_gb": entry.info.get("download_gb"),
                "quantization": entry.info.get("quantization"), "estimated_memory_gb": need,
                "fits": None if need is None or usable is None else need <= usable, "basis": entry.info.get("basis"),
                "notes": entry.info.get("notes")}
        if args.check and entry.location == "local" and entry.adapter != "mock":
            try:
                item["installed"] = adapters.create(entry, transport=TRANSPORT).identify()
            except ResearchError as error:
                item["installed"] = {"error": f"{error.kind}: {error}"}
        data.append(item)
        price = "–" if not entry.prices else f"{entry.prices['input']}/{entry.prices['output']}" + \
            ("" if entry.prices_verified else " (unverified)")
        installed = item.get("installed") or {}
        rows.append([entry.key, entry.location, entry.model, entry.info.get("tier"), entry.context_window,
                     _gb(entry.info.get("download_gb")), _gb(need),
                     "–" if item["fits"] is None else "yes" if item["fits"] else "NO", price,
                     installed.get("quantization") or installed.get("error", "")[:40] if args.check else ""])
    if args.json:
        print(json.dumps({"planned_for_memory_gb": memory, "usable_gb": usable, "models": data}, indent=1, ensure_ascii=False))
        return OK
    print(_table(rows, ["key", "runs", "model", "tier", "context", "download", "memory (est.)", "fits", "USD in/out per Mtok",
                        "installed" if args.check else ""]))
    print(f"\nMemory planned for: {memory or 'unknown'} GB unified memory, about {usable or '?'} GB usable for a model. "
          "Estimates, not measurements; 'bench models --check' reads real sizes from Ollama.")
    return OK


def cmd_corpus(args) -> int:
    corpus = corpus_module.load(Path(args.corpus))
    pdfs = corpus_module.verify_pdfs(corpus, Path(args.pdf_dir)) if args.pdf_dir else None
    if args.json:
        print(json.dumps({**corpus.describe(), "totals": corpus.manifest["totals"], "pdfs": pdfs,
                          "documents": [{k: d.entry[k] for k in ("doc_id", "pdf_sha256", "text_sha256", "text_bytes")}
                                        | {"pages": len(d.entry["pages"])} for d in corpus.documents]}, indent=1))
        return OK
    status = {p["doc_id"]: p["status"] for p in pdfs or []}
    print(f"Corpus {corpus.manifest['corpus_id']} ({corpus.manifest['representation']}, {corpus.manifest['tool']}): "
          "all text files and pages match corpus.json")
    print(_table([[d.doc_id, len(d.entry["pages"]), d.entry["text_chars"], d.entry["text_sha256"][:16],
                   d.entry["pdf_sha256"][:16], status.get(d.doc_id, "not checked"),
                   "yes" if d.external_processing_permitted else "NO"] for d in corpus.documents],
                 ["document", "pages", "characters", "text SHA-256", "PDF SHA-256", "PDF file", "external allowed"]))
    return OK if not pdfs or all(p["status"] == "match" for p in pdfs) else FAILED


def cmd_build_corpus(args) -> int:
    data = corpus_module.build(Path(args.pdf_dir), Path(args.pdf_manifest), Path(args.to), corpus_id=args.id,
                               page_hashes=Path(args.page_hashes) if args.page_hashes else None)
    print(f"Wrote {args.to}: {data['totals']}")
    return OK


def cmd_build_reference(args) -> int:
    corpus = corpus_module.load(Path(args.corpus))
    items = reference.build(Path(args.catalogue), corpus)
    print(json.dumps(reference.write(items, corpus, Path(args.to), sha256(Path(args.catalogue).read_bytes()).hexdigest()),
                     indent=1, ensure_ascii=False))
    return OK


def _estimate(args, entry, corpus, doc_ids) -> dict:
    return pipeline.estimate(entry, corpus, args.method, doc_ids, budget_chars=args.budget_chars,
                             max_output_tokens=args.max_output_tokens)


def _print_estimate(e: dict):
    print(f"Model {e['model']} ({'API: text leaves this machine' if e['external_transmission'] else 'local'}), "
          f"method {e['method']}, documents {', '.join(e['documents'])}")
    print(f"  {e['requests']} request(s), {e['input_chars']:,} characters, about {e['estimated_input_tokens']:,} input tokens; "
          f"largest request {e['largest_request_chars']:,} characters")
    print(f"  context window {e['context_window'] or 'unknown'}: "
          + ("fits" if e["fits_context_window"] else "DOES NOT FIT (use analysis-structured, qa-pages or a larger window)"))
    if e["estimated_memory_gb"] is not None:
        print(f"  estimated memory of the loaded model: {e['estimated_memory_gb']} GB")
    if e["worst_case_usd"] is not None:
        print(f"  cost: expected about {e['expected_usd']:.4f} USD, worst case {e['worst_case_usd']:.4f} USD"
              + ("" if e["prices_verified"] else " (prices NOT verified)"))
    else:
        print("  cost: none (local model)")


def cmd_estimate(args) -> int:
    corpus = corpus_module.load(Path(args.corpus))
    entry = pick_entry(args)
    if args.method in pipeline.QA_METHODS and not args.ask and args.question:
        pick_question(args)
    result = _estimate(args, entry, corpus, pick_docs(args, corpus))
    if args.json:
        print(json.dumps(result, indent=1))
    else:
        _print_estimate(result)
    return OK


def cmd_run(args) -> int:
    corpus = corpus_module.load(Path(args.corpus))
    entry = pick_entry(args)
    doc_ids = pick_docs(args, corpus)
    question = pick_question(args) if args.method in pipeline.QA_METHODS else None
    plan = _estimate(args, entry, corpus, doc_ids)
    out = Path(args.out)
    if entry.location == "api":
        print("EXTERNAL TRANSMISSION: the text of these documents would be sent to "
              f"{entry.describe()['endpoint_host']} (model {entry.model}).", file=sys.stderr)
        _print_estimate(plan)
        if args.confirm != "SEND":
            raise ResearchError("config", "nothing was sent. An API run needs --allow-external, --max-cost-usd and "
                                          "--confirm SEND")
        if args.max_cost_usd is not None and plan["worst_case_usd"] * args.repeat > args.max_cost_usd:
            raise ResearchError("budget", f"worst case {plan['worst_case_usd'] * args.repeat:.4f} USD exceeds "
                                          f"--max-cost-usd {args.max_cost_usd}; nothing was sent")
    adapter = adapters.create(entry, allow_external=args.allow_external,
                              local_only=os.environ.get("OI_BENCH_LOCAL_ONLY") == "1", transport=TRANSPORT)
    passages = pipeline.load_passages(Path(args.passages), question["id"]) if args.passages else None
    analyses = [load_run(out, name) for name in args.from_run or []]
    records, code = [], OK
    for repeat in range(args.repeat):
        targets = doc_ids if args.method in pipeline.ANALYSIS_METHODS else [None]
        for target in targets:
            label = (target or question["id"]).replace("/", "-")
            session = pipeline.Session(adapter, out, run_id=pipeline.new_run_id(args.method, entry, label),
                                       max_cost_usd=args.max_cost_usd, total_limit_usd=args.total_limit_usd,
                                       max_output_tokens=args.max_output_tokens,
                                       allow_unverified_prices=args.prices_confirmed)
            if target is not None:
                record = pipeline.run_analysis(session, corpus, target, method=args.method)
            else:
                record = pipeline.run_qa(session, corpus, question, method=args.method, doc_ids=doc_ids,
                                         budget_chars=args.budget_chars, passages=passages, analyses=analyses)
            records.append(record)
            if record["status"] != "completed":
                code = PARTIAL
                if record["error"]["kind"] in ("budget", "auth", "config", "model_mismatch", "unavailable", "not_found"):
                    break
            if not args.json:
                print(summary_line(record))
        else:
            continue
        break
    if args.json:
        print(json.dumps([{"run_id": r["run_id"], "status": r["status"], "checks": r["checks"], "usage": r["usage"],
                           "error": r["error"]} for r in records], indent=1, ensure_ascii=False))
    elif records:
        print(f"\nStored in {out / 'runs'}. Next: bench show {records[-1]['run_id'][:20]}…  |  bench score RUN")
    return code if any(r["status"] == "completed" for r in records) or code == OK else FAILED


def summary_line(record: dict) -> str:
    checks, usage = record.get("checks") or {}, record.get("usage") or {}
    kinds = metrics.quotation_checks(record.get("output") or {})["by_kind"]
    split = ", ".join(f"{kind} {c['verified']}/{c['items']}" for kind, c in kinds.items())
    text = (f"{record['run_id']}: {record['status']}; {checks.get('items', 0)} items, {checks.get('valid', 0)} verified "
            f"quotations ({split}), {checks.get('not_found', 0)} not found, {checks.get('wrong_page', 0)} wrong page; "
            f"{usage.get('seconds')} s, {usage.get('prompt_tokens')}/{usage.get('completion_tokens')} tokens, "
            f"{usage.get('cost_usd', 0):.4f} USD")
    if record.get("error"):
        text += f"\n  error: {record['error']['kind']}: {record['error']['message']}"
    return text


def cmd_show(args) -> int:
    record = load_run(Path(args.out), args.run)
    if args.json:
        print(json.dumps(record, indent=1, ensure_ascii=False))
        return OK
    output = record.get("output") or {}
    print(summary_line(record))
    print(f"Model {record['model']['model']} ({record['model']['location']}), method {record['method']}, "
          f"external transmission: {'YES' if record['disclosure']['external_transmission'] else 'no'}")
    if record.get("question"):
        print(f"\nQuestion: {record['question']['text']}\nAnswer: {output.get('answer')}\nGaps: {output.get('gaps')}")
    else:
        print(f"\nSummary: {output.get('summary')}")
    for s in output.get("statements") or []:
        e = s["evidence"]
        place = f"{e['doc_id']} p. {e['found_page']}, bytes {e['byte_start']}–{e['byte_end']}" if e["valid"] else "NO VALID SOURCE"
        print(f"\n[{s['id']}] {s['text']}\n    {s['category']} | {s['speaker']} | uncertainty: {s['uncertainty']}"
              f"\n    quotation {e['status'].upper()} ({place}): \"{s['quote'][:300]}\"")
        for extra in s.get("supporting_quotes", []):
            evidence = extra["evidence"]
            print(f"    supporting segment {extra['segment_id']}: valid={evidence['valid']}, "
                  f"{evidence['status']}, page {evidence['found_page']}, "
                  f"bytes {evidence['byte_start']}–{evidence['byte_end']}: {extra['quote'][:300]}")
    for kind, label in (("entities", "entity"), ("relations", "relation")):
        for item in output.get(kind) or []:
            e = item["evidence"]
            name = item["name"] if kind == "entities" else f"{item['subject']} – {item['predicate']} – {item['object']}"
            place = f"p. {e['found_page']}, bytes {e['byte_start']}–{e['byte_end']}" if e["valid"] else "NO VALID SOURCE"
            print(f"\n[{label}] {name}\n    quotation {e['status'].upper()} ({place}): \"{item['quote'][:300]}\"")
    print("\nA verified quotation shows that the document contains the text. It does not show that the statement "
          "follows from it or is true.")
    return OK


def _score(args, name: str) -> dict:
    record = load_run(Path(args.out), name)
    ratings = metrics.load_ratings(Path(args.out) / "ratings.jsonl", record["run_id"])
    return metrics.score(record, metrics.load_reference(Path(args.reference)), ratings=ratings,
                         questions=load_questions(args.questions))


def print_score(s: dict):
    q, c, f, a, o = s["source_quality"], s["coverage"], s["factual_quality"], s["analytical"], s["operation"]
    print(f"\n{s['run_id']}  [{s['model']}, {s['location']}, {s['method']}]  status {s['status']}")
    d = s["dimensions"]
    kinds = ", ".join(f"{k} {v['verified']}/{v['items']}" for k, v in d["quotation_verification"]["by_kind"].items())
    print(f"  Quotes:    all kinds {d['quotation_verification']['all']['verified']}/{d['quotation_verification']['all']['items']} "
          f"verified ({kinds}); summary numbers without verified quote: "
          f"{', '.join(d['quotation_verification']['summary']['numbers_without_verified_quote']) or '–'}")
    print(f"  Sources:   {q['quotation_verified']}/{q['statements']} statement quotations verified ({q['verbatim_exact']} character-identical incl. line breaks), "
          f"{q['invented_or_not_found']} not found, {q['wrong_page']} wrong page, {q['wrong_document']} wrong document, "
          f"{q['byte_offsets_resolved']} with byte offsets")
    print(f"  Reference: {c['covered']}/{c['reference_statements']} covered, {c['covered_jointly']} covered jointly by "
          f"atomic statements, {c['evidence_only']} passage found but "
          f"number missing, {c['missed']} missed; {c['outside_reference']} verified statements outside the reference")
    print(f"  Facts:     {f['status']}" + (f" ({f['correct']} correct, {f['partly']} partly, {f['incorrect']} incorrect, "
                                           f"{f['unsupported']} unsupported)" if f["rated"] else ""))
    print(f"  Analysis:  tables {a['tables']['covered']}/{a['tables']['reference_statements']}, numbers "
          f"{a['numbers']['numbers_stated_correctly']}/{a['numbers']['reference_with_numbers']}, caveats marked "
          f"{a['uncertainty']['marked_uncertain_by_model']}/{a['uncertainty']['reference_statements_with_caveat_found']}, "
          f"speaker {a['speaker']['matching']}/{a['speaker']['compared']}, {a['contradictions_reported']} contradictions")
    if s["attribution"]:
        t = s["attribution"]
        print(f"  Question:  of {t['needed_statements']} needed statements {t['used']} used, {t['provided_not_used']} "
              f"provided but not used (model), {t['not_provided']} not provided (retrieval); must groups "
              f"{t['must_groups']['used']}/{t['must_groups']['total']}")
    memory = (o["memory"] or {}).get("loaded_bytes")
    print(f"  Operation: {o['seconds']} s, {o['prompt_tokens']} in ({o['input_tokens_per_second']} tokens/s) / "
          f"{o['completion_tokens']} out tokens, {o['output_tokens_per_second']} tokens/s, memory {'–' if not memory else f'{memory / 1024 ** 3:.1f} GB'}, "
          f"{(o['cost_usd'] or 0):.4f} USD")


def cmd_score(args) -> int:
    scores = [_score(args, name) for name in args.runs]
    repeat = None
    if len(scores) > 1 and len({(s["model"], s["method"], tuple(s["documents"])) for s in scores}) == 1:
        repeat = metrics.reproducibility([load_run(Path(args.out), n) for n in args.runs],
                                         metrics.load_reference(Path(args.reference)))
    if args.json:
        print(json.dumps({"scores": scores, "reproducibility": repeat}, indent=1, ensure_ascii=False))
        return OK
    for s in scores:
        print_score(s)
    if repeat:
        print(f"\nReproducibility over {repeat['runs']} runs: covered reference statements overlap "
              f"{repeat['covered_reference_jaccard']}, cited places overlap {repeat['cited_places_jaccard']}, "
              f"identical replies: {repeat['identical_raw_replies']}")
    print("\nCoverage is a deterministic proxy (passage cited and numbers stated). Factual correctness needs 'bench rate'.")
    return OK


def cmd_compare(args) -> int:
    result = metrics.compare(_score(args, args.run_a), _score(args, args.run_b))
    if args.json:
        print(json.dumps(result, indent=1, ensure_ascii=False))
        return OK
    print(f"A: {result['a']['run_id']} ({result['a']['model']}, {result['a']['method']})\n"
          f"B: {result['b']['run_id']} ({result['b']['model']}, {result['b']['method']})")
    if not result["comparable"]:
        print("NOTE: the runs cover different documents; the figures are not directly comparable.")
    print(_table([[r["metric"], r["a"], r["b"]] for r in result["table"]], ["metric", "A", "B"]))
    for label, key in (("covered only by A", "only_a"), ("covered only by B", "only_b"), ("covered by neither", "neither")):
        print(f"{label}: {', '.join(result[key]) or '–'}")
    return OK


def cmd_rate(args) -> int:
    record = load_run(Path(args.out), args.run)
    known = {s["id"] for s in (record.get("output") or {}).get("statements") or []}
    if args.statement not in known:
        raise ResearchError("input", f"statement {args.statement} is not in run {record['run_id']}")
    add_rating(Path(args.out), record["run_id"], args.statement, args.rating, args.note, args.by,
               important_addition=args.important_addition)
    print(f"Recorded: {record['run_id']} {args.statement} = {args.rating}")
    return OK


def add_rating(out: Path, run_id: str, statement_id: str, rating: str, note: str, by: str, *,
               important_addition: bool = False):
    from datetime import datetime, timezone
    path = Path(out) / "ratings.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"run_id": run_id, "statement_id": statement_id, "rating": rating, "note": note,
                                 "important_addition": important_addition, "by": by, "at": datetime.now(timezone.utc).isoformat()}, ensure_ascii=False) + "\n")


PROBE_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["antwort", "zahl"],
                "properties": {"antwort": {"type": "string"}, "zahl": {"type": "integer"}}}
PROBE_SYSTEM = ('Gib genau ein JSON-Objekt zurück und sonst nichts: {"antwort": "ein kurzer Satz", "zahl": 3}. '
                '"zahl" ist die gefragte Zahl als Ganzzahl.')
PROBE_USER = "Ein Dokument hat die PDF-Seiten 1, 2 und 3. Wie viele Seiten hat es?"


def cmd_check_model(args) -> int:
    """Three tiny requests (one per output constraint) to a local model. Shows what the installed
    runtime reports and which constraint yields the JSON object; never used for API models."""
    entry = pick_entry(args)
    if entry.location != "local":
        raise ResearchError("config", "check-model is for local models; an API model is checked by a released run")
    result = {"model": entry.key, "context_window": entry.context_window, "think": entry.think, "modes": {}}
    first = adapters.create(entry, transport=TRANSPORT)
    result["identity"] = first.identify()
    for mode in ("schema", "json", "none"):
        adapter = adapters.create(adapters.ModelEntry(**{**entry.__dict__, "format_mode": mode}), transport=TRANSPORT)
        adapter.response_schema = PROBE_SCHEMA
        item = {"ok": False}
        try:
            reply = adapter.complete([{"role": "system", "content": PROBE_SYSTEM}, {"role": "user", "content": PROBE_USER}],
                                     max_output_tokens=800)
            timings = (adapter.last_attempts[-1].get("response") or {}).get("timings") or {}
            item.update(seconds=reply.seconds, prompt_tokens=reply.prompt_tokens, completion_tokens=reply.completion_tokens,
                        finish_reason=reply.finish_reason, load_seconds=timings.get("load_duration"),
                        output_tokens_per_second=round(reply.completion_tokens / timings["eval_duration"], 1)
                        if timings.get("eval_duration") and reply.completion_tokens else None,
                        hidden_reasoning_chars=len((adapter.last_attempts[-1]["response"] or {}).get("thinking") or ""))
            try:
                data = json.loads(reply.text.strip().removeprefix("```json").removesuffix("```").strip())
                item["ok"] = isinstance(data, dict) and set(data) == {"antwort", "zahl"} and data["zahl"] == 3
                item["reply"] = reply.text[:200]
            except ValueError:
                item["reply"] = reply.text[:200]
        except ResearchError as error:
            item["error"] = f"{error.kind}: {error}"
        except Exception as error:      # UnknownOutcome: the runtime did not answer
            item["error"] = f"{type(error).__name__}: {error}"
        result["modes"][mode] = item
    result["memory"] = first.memory()
    result["recommended_format_mode"] = next((m for m in ("schema", "json", "none") if result["modes"][m]["ok"]), None)
    if args.json:
        print(json.dumps(result, indent=1, ensure_ascii=False))
        return OK if result["recommended_format_mode"] else FAILED
    identity = result["identity"]
    print(f"{entry.model} on Ollama {identity.get('runtime_version')}: {identity.get('parameter_size')}, "
          f"{identity.get('quantization')}, {(identity.get('size_bytes') or 0) / 1024 ** 3:.1f} GB on disk, native context "
          f"{identity.get('native_context_length')}, digest {str(identity.get('digest'))[:12]}")
    print(_table([[m, "yes" if i["ok"] else "NO", i.get("seconds"), i.get("completion_tokens"), i.get("output_tokens_per_second"),
                   i.get("hidden_reasoning_chars"), (i.get("error") or i.get("reply") or "")[:70]]
                  for m, i in result["modes"].items()],
                 ["format mode", "valid JSON", "seconds", "output tokens", "tokens/s", "reasoning chars", "reply or error"]))
    memory = result["memory"] or {}
    if memory.get("loaded_bytes"):
        share = (memory.get("gpu_bytes") or 0) / memory["loaded_bytes"]
        print(f"Loaded with a context window of {entry.context_window}: {memory['loaded_bytes'] / 1024 ** 3:.1f} GB, "
              f"{share:.0%} on the GPU" + ("" if share > 0.99 else "  <- partly on the CPU: reduce --context-window"))
    if result["recommended_format_mode"] is None:
        print("No mode returned the JSON object. Check 'ollama --version' and the model, then try --think low.")
        return FAILED
    print(f"Use: --format-mode {result['recommended_format_mode']}"
          + ("  (this is the catalogue default)" if result["recommended_format_mode"] == entry.format_mode else ""))
    return OK


def _additions(args) -> tuple[dict, dict, list[dict]]:
    record = load_run(Path(args.out), args.run)
    score = _score(args, args.run)
    outside = set(score["coverage"]["outside_reference_ids"])
    return record, score, [s for s in (record.get("output") or {}).get("statements") or [] if s["id"] in outside]


def cmd_additions(args) -> int:
    record, score, items = _additions(args)
    if args.json:
        print(json.dumps([{k: s[k] for k in ("id", "text", "category", "speaker", "numbers", "quote")}
                          | {"page": s["evidence"]["found_page"], "doc_id": s["evidence"]["doc_id"]} for s in items],
                         indent=1, ensure_ascii=False))
        return OK
    print(f"{record['run_id']}: {len(items)} statement(s) with a verified quotation that no reference statement covers.\n"
          "They may be important additions, minor details or errors. Decide each one:\n"
          f"  bench rate {record['run_id'][:24]} ID correct --important-addition")
    for s in items:
        print(f"\n[{s['id']}] {s['text']}\n    {s['evidence']['doc_id']} p. {s['evidence']['found_page']} | {s['category']} | "
              f"{s['speaker']}\n    \"{s['quote'][:300]}\"")
    return OK


def cmd_report(args) -> int:
    record, score, additions = _additions(args)
    q, c, f, a, o = (score[k] for k in ("source_quality", "coverage", "factual_quality", "analytical", "operation"))
    qv, cr = score["dimensions"]["quotation_verification"], score["dimensions"]["content_recognition"]
    identity, memory = record.get("model_identity") or {}, (o.get("memory") or {})
    reference = {r["id"]: r for r in metrics.load_reference(Path(args.reference))}
    lines = [f"# Lauf {record['run_id']}", "",
             f"- Modell: `{record['model']['model']}` ({record['model']['location']}), {identity.get('parameter_size') or ''} "
             f"{identity.get('quantization') or ''}, Laufzeit {identity.get('runtime') or ''} {identity.get('runtime_version') or ''}",
             f"- Einstellungen: Kontextfenster {record['model']['context_window']}, Reasoning `{record['model'].get('think')}`, "
             f"Ausgabezwang `{record['model'].get('format_mode')}`, Temperatur {record['model']['temperature']}",
             f"- Verfahren: {record['method']}; Dokumente: {', '.join(score['documents'])}; Status: **{record['status']}**"
             + (f" ({record['error']['kind']}: {record['error']['message']})" if record.get("error") else ""),
             f"- Externe Übertragung: {'JA' if record['disclosure']['external_transmission'] else 'nein'}", "",
             "Vier Prüfungen, getrennt ausgewiesen; keine ersetzt eine andere.", "",
             "## 1. Zitatverifikation (Quelle, deterministisch)", "",
             "| Art | geprüft | verifiziert | nicht gefunden | falsche Seite | falsches Dokument | ohne Zitat | mit Byte-Bereich |",
             "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    labels = {"statements": "Aussagen", "entities": "Entitäten", "relations": "Relationen", "all": "**alle**"}
    for kind, counts in [*qv["by_kind"].items(), ("all", qv["all"])]:
        lines.append(f"| {labels[kind]} | {counts['items']} | {counts['verified']} | {counts['not_found']} | {counts['wrong_page']} "
                     f"| {counts['wrong_document']} | {counts['no_or_too_short_quote']} | {counts['byte_offsets_resolved']} |")
    lines += ["", f"- {q['quotation_verified']} von {q['statements']} Zitaten von Aussagen im Dokument auf der genannten Seite gefunden",
              "- Zahlen oder Daten einer Aussage, die nicht im eigenen Zitat stehen (Hinweis zur Durchsicht): "
              + ("; ".join(f"{x['id']}: Zahlen {', '.join(x['numbers_not_in_quote']) or '–'}, Daten "
                           f"{', '.join(x['dates_not_in_quote']) or '–'}" for x in q["numbers_not_in_own_quote"]) or "keine"),
              f"- Zahlen der Zusammenfassung ohne verifiziertes Zitat: "
              f"{len(qv['summary']['numbers_without_verified_quote'])} von {qv['summary']['numbers']} "
              f"({', '.join(qv['summary']['numbers_without_verified_quote']) or '–'}); die Zusammenfassung ist freier Modelltext", "",
              "## 2. Inhaltliche Erkennung (gegen den Referenzsatz, nur berührte Referenzaussagen)", "",
              f"- Fundstelle zitiert bei {cr['passage_found']} Referenzaussagen ({cr['passages_cited']} von {cr['passages_total']} "
              f"ihrer Belegstellen); alle Zahlen genannt bei {cr['figures_complete']} (davon {cr['figures_complete_jointly']} "
              f"gemeinsam durch atomare Aussagen), unvollständig bei {cr['figures_incomplete']}",
              f"- Sprecher richtig {cr['speaker_matching']}/{cr['speaker_compared']}, Vorbehalte markiert "
              f"{cr['caveat_marked']}/{cr['caveat_needed']}", "",
              "## 3. Vollständigkeit gegen den eingefrorenen Referenzsatz (Näherung)", "",
              f"- {c['covered']} von {c['reference_statements']} Referenzaussagen abgedeckt, {c['covered_jointly']} gemeinsam "
              f"abgedeckt, {c['evidence_only']} Fundstelle zitiert aber Zahl fehlt, {c['missed']} verfehlt",
              f"- Tabellen {a['tables']['covered'] + a['tables']['covered_jointly']}/{a['tables']['reference_statements']}",
              "- Der Referenzsatz ist selbst unvollständig: eval/bench/reference-v1/LIMITATIONS.md", ""]
    lines += ["| Referenz | Status | Modellaussagen | Belegstellen | fehlende Zahlen | Referenzaussage |",
              "| --- | --- | --- | --- | --- | --- |"]
    for row in c["rows"]:
        text = reference.get(row["reference_id"], {}).get("statement", "").replace("|", "/")
        lines.append(f"| {row['reference_id']} | {row['status']} | {', '.join(row['model_statements']) or '–'} | "
                     f"{row['passages_cited']}/{row['passages_total']} | {', '.join(row['numbers_missing']) or '–'} | {text[:160]} |")
    lines += ["", f"## Aussagen außerhalb des Referenzsatzes ({len(additions)})", "",
              "Verifiziertes Zitat, aber keine Referenzaussage dazu. Mögliche wichtige Ergänzung, Nebensache oder Fehler: "
              "bitte einzeln bewerten.", ""]
    for s in additions:
        lines.append(f"- **{s['id']}** (S. {s['evidence']['found_page']}, {s['category']}, {s['speaker']}): {s['text']}  \n"
                     f"  Zitat: „{s['quote'][:300]}“")
    lines += ["", "## 4. Faktische Korrektheit (nur manuelle Bewertung)", "", f"- {f['status']}"
              + (f": {f['correct']} korrekt, {f['partly']} teilweise, {f['incorrect']} falsch, {f['unsupported']} nicht belegt"
                 if f["rated"] else ""),
              f"- als wichtige Ergänzung markiert: {', '.join(c['important_additions']) or '–'}",
              "- semantische Stützung: " + ", ".join(f"{k} {v}" for k, v in
                                                    score["dimensions"]["factual_correctness"]["semantic_support"].items()), "",
              "## Betrieb", "",
              f"- {o['seconds']} s gesamt; Laden {o['model_load_seconds'] or '–'} s; Eingabe {o['prompt_tokens']} Tokens "
              f"({o['input_tokens_per_second'] or '–'} Tokens/s); Ausgabe {o['completion_tokens']} Tokens "
              f"({o['output_tokens_per_second'] or '–'} Tokens/s, einschließlich verstecktem Reasoning)",
              f"- verstecktes Reasoning: {o['hidden_reasoning_chars'] or 0} Zeichen",
              f"- Speicher des geladenen Modells: "
              + ("nicht gemeldet" if not memory.get("loaded_bytes") else
                 f"{memory['loaded_bytes'] / 1024 ** 3:.1f} GB, davon {(memory.get('gpu_bytes') or 0) / 1024 ** 3:.1f} GB auf der GPU"),
              f"- Kosten: {(o['cost_usd'] or 0):.4f} USD; Schemaprobleme: {o['schema_problems']}", "",
              "Ein gefundenes Zitat zeigt nur, dass der Text im Dokument steht. Ob die Aussage daraus folgt und stimmt, "
              "zeigt erst die manuelle Bewertung.", ""]
    if record.get("segmentation"):
        extras = [q for s in record["output"]["statements"] for q in s.get("supporting_quotes", [])]
        lines += ["## Segmentierung", "", f"- {len(record['segmentation']['segments'])} Segmente; "
                  f"{record['usage']['requests']} Modellaufrufe; {record['segmentation']['version']}",
                  f"- Zusätzliche Belege: {sum(q['evidence']['valid'] for q in extras)}/{len(extras)} zugeordnet.",
                  "- Zusatzbelege verändern die Phase-1-Metriken nicht; Details in bench show --json.", ""]
    text = "\n".join(lines)
    if args.to:
        Path(args.to).write_text(text, encoding="utf-8")
        print(f"Wrote {args.to}")
    else:
        print(text)
    return OK


def cmd_ui(args) -> int:
    import importlib.util
    import subprocess
    if importlib.util.find_spec("streamlit") is None:
        print("Streamlit is not installed. Start with:\n  uv run --with streamlit==1.50.0 open-intelligence bench ui",
              file=sys.stderr)
        return USAGE
    app = Path(__file__).with_name("app.py")
    env = {**os.environ, "OI_BENCH_OUT": str(Path(args.out).resolve()), "OI_BENCH_CORPUS": str(Path(args.corpus).resolve())}
    return subprocess.call([sys.executable, "-m", "streamlit", "run", str(app), "--server.address", "127.0.0.1",
                            "--server.port", str(args.port), "--browser.gatherUsageStats", "false"], env=env)


COMMANDS = {"hardware": cmd_hardware, "models": cmd_models, "corpus": cmd_corpus, "build-corpus": cmd_build_corpus,
            "build-reference": cmd_build_reference, "estimate": cmd_estimate, "run": cmd_run, "show": cmd_show,
            "score": cmd_score, "compare": cmd_compare, "rate": cmd_rate, "ui": cmd_ui,
            "check-model": cmd_check_model, "additions": cmd_additions, "report": cmd_report}


def main(argv) -> int:
    args = build_parser().parse_args(argv)
    try:
        return COMMANDS[args.command](args)
    except ResearchError as error:
        print(f"{error.kind}: {error}", file=sys.stderr)
        return USAGE
    except (corpus_module.CorpusError, reference.ReferenceError, FileNotFoundError) as error:
        print(f"error: {error}", file=sys.stderr)
        return USAGE
