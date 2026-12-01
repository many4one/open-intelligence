"""``analyze-original``: AI analysis of a stored original, with verified quotations
and an optional model-based semantic-support check.

Scope: without ``--workspace`` the original must be in the public area and the result
is saved in ``<store>/analyses``. With ``--workspace`` the original may be in that
workspace or in the public area; the result is always saved in the workspace's
``analyses`` directory and records its scope and the input's restrictions, so it never
carries fewer restrictions than its input.

Exit codes: 0 analyzed, 2 usage/configuration/permission, 3 partial (some excerpts
failed), 4 failed (model unavailable or nothing analyzed), 5 integrity failure.
Prompts, document text and the API key are never logged.
"""

import argparse
from collections import Counter
import contextlib
import copy
import json
import os
from pathlib import Path
import sys
import uuid

from open_intelligence.ai import analyze as engine
from open_intelligence.ai import model as model_module
from open_intelligence.ai import support
from open_intelligence.ai.document import chunks, prepare
from open_intelligence.ai.model import (ModelConfig, ModelError, ModelGuard, OpenAICompatibleModel, guarded,
                                        parse_prices)
from open_intelligence.cli_common import (
    FAILED, INTEGRITY, OK, PARTIAL, USAGE, add_common, context, operator_authority,
)
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import deletion_lock, fsync_directory
from open_intelligence.data import output, protection
from open_intelligence.data.scope import ScopeError

FORMAT = "open-intelligence/analysis/v3"
MODEL_FACTORY = OpenAICompatibleModel  # replaced in tests
ENDPOINT_TRUST = model_module.ENDPOINT_TRUST      # one wording for every command (ADR-079, section 5)


def build_parser():
    p = argparse.ArgumentParser(prog="open-intelligence analyze-original",
                                description="Analyze a stored original with a configurable OpenAI-compatible model")
    p.add_argument("id", help="retrieval id from 'originals list' (at least 6 characters)")
    p.add_argument("--model", default=os.environ.get("OI_MODEL"), help="model name (default: $OI_MODEL)")
    p.add_argument("--base-url", default=os.environ.get("OI_MODEL_BASE_URL"),
                   help="OpenAI-compatible API base URL (default: $OI_MODEL_BASE_URL)")
    p.add_argument("--allow-external", action="store_true",
                   default=os.environ.get("OI_ALLOW_EXTERNAL_MODEL") == "1",
                   help="authorize sending document text to an endpoint that is not listed in "
                        "$OI_TRUSTED_MODEL_ENDPOINTS ($OI_ALLOW_EXTERNAL_MODEL=1)")
    add_common(p, json=False)
    p.add_argument("--max-chunks", type=int, default=4, metavar="N", help="excerpts to analyze in this run (default 4)")
    p.add_argument("--start-chunk", type=int, default=1, metavar="K", help="first excerpt, 1-based (default 1)")
    p.add_argument("--resume", action="store_true",
                   help="continue the latest analysis of this original with the same model and settings: "
                        "analyze the next missing or failed excerpts")
    p.add_argument("--chunk-chars", type=int, default=20000, metavar="C", help="characters per excerpt (default 20000)")
    p.add_argument("--assess-support", action="store_true",
                   help="ask a model whether each cited passage supports its finding (extra requests)")
    p.add_argument("--support-model", help="model for the support check (default: --model)")
    p.add_argument("--max-support-checks", type=int, default=40, metavar="N",
                   help="most findings to assess in this run (default 40; 5 per request)")
    p.add_argument("--max-output-tokens", type=int, help="output-token limit per request ($OI_MODEL_MAX_OUTPUT_TOKENS)")
    p.add_argument("--timeout", type=float, help="seconds per model request ($OI_MODEL_TIMEOUT, default 120)")
    p.add_argument("--budget-usd", type=float, help="stop this run before exceeding this estimated cost "
                                                    "(needs model prices, see OI_MODEL_PRICES)")
    p.add_argument("--json", action="store_true", help="print the JSON result instead of the report")
    p.add_argument("--all", action="store_true", help="list every finding in the report")
    p.add_argument("--dry-run", action="store_true",
                   help="verify and prepare the original, show what would be sent; contact no model")
    return p


def _fail(message, code):
    print(message, file=sys.stderr)
    return code


def _short(text, limit=220):
    text = " ".join((text or "").split())
    return text if len(text) <= limit else text[:limit - 3] + "..."


def describe(finding) -> str:
    c = finding["content"]
    if finding["type"] == "entity":
        text = f"{c['name']} ({c['entity_type']})"
    elif finding["type"] == "relationship":
        text = f"{c['subject']} -[{c['predicate']}]-> {c['object']}"
    else:
        text = c["statement"] + (f" [date: {c['date']}]" if c.get("date") else "")
    attributes = c.get("attributes") or {}
    if attributes:
        text += "; " + ", ".join(f"{k}={v}" for k, v in attributes.items())
    return text


def summarize(findings) -> dict:
    support_counts = Counter(f["semantic_support"]["status"] for f in findings if f["evidence"]["verified"])
    return {"findings": len(findings), "by_type": dict(Counter(f["type"] for f in findings)),
            "verified_quotations": sum(1 for f in findings if f["evidence"]["verified"]),
            "unverified": sum(1 for f in findings if not f["evidence"]["verified"]),
            "semantic_support_of_verified": {k: support_counts.get(k, 0) for k in
                                             ("supported", "unsupported", "uncertain", "not_assessed")}}


def report_text(record, show_all=False) -> str:
    s, m, cov, f = record["source"], record["model"], record["coverage"], record["findings"]
    summary, usage = record["summary"], record["usage"]
    verified = [x for x in f if x["evidence"]["verified"]]
    rejected = [x for x in f if not x["evidence"]["verified"]]
    exact = sum(1 for x in verified if x["evidence"]["status"] == "exact_in_original")
    by_support = {k: [x for x in verified if x["semantic_support"]["status"] == k]
                  for k in ("supported", "unsupported", "uncertain", "not_assessed")}

    def cost(part):
        return f", est. {part['estimated_cost_usd']:.4f} USD" if part.get("estimated_cost_usd") is not None else ""

    lines = [f"Analysis {record['analysis_id']} (run {len(record['runs'])})",
             f"Source: {s['provider']} {s['record_kind']} {s['record_id']} - retrieval {s['retrieval_id'][:12]}, "
             f"{s['byte_length']:,} bytes, SHA-256 {s['sha256']} (verified before analysis)",
             f"Model: {m['model']} at {m['endpoint_host']} - {record['disclosure']['endpoint_trust']}",
             f"Coverage: {len(cov['excerpts_analyzed'])} of {cov['excerpts_total']} excerpts = "
             f"{cov['coverage_percent']}% of {cov['text_characters']:,} characters"
             + ("" if cov["complete"] else f" - NOT the whole document; missing excerpts: "
                f"{_ranges(cov['excerpts_missing'])} (continue with --resume)"),
             f"Quotations: {len(verified)} verified ({exact} verbatim, {len(verified) - exact} after text "
             f"normalization), {len(rejected)} not found",
             "Semantic support of verified findings (model judgment, not proof): "
             + ", ".join(f"{k} {v}" for k, v in summary["semantic_support_of_verified"].items())
             + (f" - assessed by {record['support_model']}" if record.get("support_model") else ""),
             f"Usage: extraction {usage['extraction']['prompt_tokens']:,} in / "
             f"{usage['extraction']['completion_tokens']:,} out tokens{cost(usage['extraction'])}; "
             f"support check {usage['support']['prompt_tokens']:,} in / {usage['support']['completion_tokens']:,} out"
             f"{cost(usage['support'])}"
             + (f"; total est. {usage['total_estimated_cost_usd']:.4f} USD (all runs)"
                if usage.get("total_estimated_cost_usd") is not None else "; no cost estimate (prices not configured)"),
             "A verified quotation shows the source contains that text. Whether the finding follows from it is the",
             "separate support status; neither establishes that the statement is true.", ""]
    failed = [c for c in record["excerpts"].values() if c["status"] != "analyzed"]
    for c in failed:
        lines.append(f"Excerpt {c['chunk']} failed: {c.get('error')}")
    limit = None if show_all else 25
    sections = (("SUPPORTED (quotation verified; model judged the passage supports the finding)", by_support["supported"]),
                ("UNSUPPORTED (quotation exists, but the model judged it does NOT support the finding)",
                 by_support["unsupported"]),
                ("UNCERTAIN (quotation exists; support unclear)", by_support["uncertain"]),
                ("QUOTATION VERIFIED, SUPPORT NOT ASSESSED", by_support["not_assessed"]))
    for title, items in sections:
        if not items:
            continue
        lines.append(title + ":")
        for x in items[:limit]:
            e, sup = x["evidence"], x["semantic_support"]
            lines.append(f"  [{x['id']} {x['type']}] {_short(describe(x))}")
            lines.append(f"      \"{_short(x['quote'], 260)}\"  bytes {e['byte_start']}-{e['byte_end']}, "
                         f"{'verbatim' if e['status'] == 'exact_in_original' else 'after normalization'}")
            if sup.get("reason") and sup["status"] != "not_assessed":
                lines.append(f"      support: {_short(sup['reason'], 200)}")
        if limit and len(items) > limit:
            lines.append(f"  ... {len(items) - limit} more (use --all or the JSON result)")
    lines.append("NOT VERIFIED (quotation not found in the original; unverified AI output):")
    for x in rejected[:limit]:
        lines.append(f"  [{x['id']} {x['type']}] {_short(describe(x))}")
        lines.append(f"      proposed quote: \"{_short(x['quote'], 200)}\"")
    if not rejected:
        lines.append("  none")
    return "\n".join(lines)


def _ranges(numbers):
    parts, start = [], None
    for index, n in enumerate(numbers):
        if start is None:
            start = n
        if index + 1 == len(numbers) or numbers[index + 1] != n + 1:
            parts.append(str(start) if start == n else f"{start}-{n}")
            start = None
    return ", ".join(parts) or "none"


def _save(path: Path, record: dict, ctx=None, retrieval=None, authority=None) -> bool:
    """Write the analysis record; False (nothing written) if its original was deleted meanwhile. The check and
    the atomic write hold the shared deletion lock, so no deletion runs in between (#163)."""
    with deletion_lock(ctx.root, exclusive=False) if ctx is not None else contextlib.nullcontext():
        if ctx is not None and not ctx.holds(retrieval.retrieval_id, authority=authority):
            return False
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        temp = path.parent / f".{path.name}.{uuid.uuid4().hex}.tmp"
        temp.write_text(json.dumps(record, indent=2, ensure_ascii=False))
        os.chmod(temp, 0o600)
        os.replace(temp, path)
        fsync_directory(path.parent)
    return True


def _latest_session(directory: Path, key: dict, scope: str):
    """Latest resumable analysis in this scope's own directory. Files from before scopes
    (no ``scope``) are resumable only in the public area."""
    best = None
    for path in directory.glob("*.json") if directory.is_dir() else ():
        if path.is_symlink():
            continue
        try:
            record = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        if record.get("scope", "public") != scope:
            continue
        if record.get("format") == FORMAT and record.get("resume_key") == key:
            if best is None or record["updated_at"] > best[1]["updated_at"]:
                best = (path, record)
    return best


def _zero():
    return {"prompt_tokens": 0, "completion_tokens": 0, "requests": 0}


def _price_table(*configs) -> dict:
    """Prices per model: OI_MODEL_PRICES plus explicit per-run prices of the configured models."""
    prices = parse_prices(os.environ.get("OI_MODEL_PRICES"))
    for config in configs:
        if config is not None and config.price_input_per_mtok is not None:
            prices[config.model] = (config.price_input_per_mtok, config.price_output_per_mtok)
    return prices


def _totals(part: dict, prices: dict) -> dict:
    """Cumulative tokens and cost of one usage part (extraction or support) across all runs,
    computed per model. The cost is None if any model used has no configured price."""
    by_model = part["by_model"]
    total = {k: sum(m[k] for m in by_model.values()) for k in ("prompt_tokens", "completion_tokens", "requests")}
    costs = {}
    for model, counts in by_model.items():
        if model in prices:
            low, high = prices[model]
            costs[model] = round((counts["prompt_tokens"] * low + counts["completion_tokens"] * high) / 1_000_000, 6)
            counts["estimated_cost_usd"] = costs[model]
        else:
            counts["estimated_cost_usd"] = None
    priced = by_model and all(model in prices for model in by_model)
    return {**total, "estimated_cost_usd": round(sum(costs.values()), 6) if priced else None,
            "by_model": by_model}


def main(argv) -> int:
    args = build_parser().parse_args(argv)
    if not args.actor.strip():
        return _fail("--actor must name the local operator", USAGE)
    if (not 0 <= args.max_chunks <= 200 or args.start_chunk < 1 or not 2000 <= args.chunk_chars <= 400_000
            or not 0 <= args.max_support_checks <= 1000):
        return _fail("invalid --max-chunks, --start-chunk, --chunk-chars or --max-support-checks", USAGE)
    operations = {Operation.READ, Operation.PROCESS, Operation.PERSIST}
    if args.allow_external:
        operations.add(Operation.EXTERNAL_PROCESS)
    authority = operator_authority(args.actor, operations)
    try:
        config = ModelConfig.from_env(model=args.model, base_url=args.base_url,
                                      max_output_tokens=args.max_output_tokens, timeout=args.timeout)
        support_config = None
        if args.assess_support:
            support_config = ModelConfig.from_env(model=args.support_model or config.model, base_url=config.base_url,
                                                  max_output_tokens=args.max_output_tokens, timeout=args.timeout)
    except ModelError as error:
        if not args.dry_run:
            return _fail(f"Model configuration: {error}", USAGE)
        config = support_config = None
    if args.budget_usd is not None and config is not None and config.price_input_per_mtok is None:
        return _fail("--budget-usd needs model prices (OI_MODEL_PRICES or OI_MODEL_PRICE_*_PER_MTOK)", USAGE)
    try:
        ctx = context(args.store, args.workspace)
    except ScopeError as error:
        return _fail(f"Workspace: {error}", USAGE)
    try:
        # The identity of the deletion identifier before the first read that enters the run (E-1 point 4, A2 of
        # #192): if an original is deleted from here on, the proof of this run is not recorded.
        since = output.begin(ctx) if config is not None and not args.dry_run else None
        store, retrieval = ctx.find_original(args.id, authority=authority)
        retrieval, content = store.read(retrieval.retrieval_id, authority=authority)
        store.check(retrieval, Operation.PROCESS, authority=authority)
        guard, endpoint_kind = None, None
        if config is not None and not args.dry_run:
            # One guard for the run (ADR-079): every request, also to a listed endpoint and also a repeated
            # one, is decided for its bytes and its endpoint. Asked here once before the work begins, so a
            # refusal comes before anything is prepared; this permits nothing.
            guard = ModelGuard(ctx, authority, protection.originals_subject([retrieval.sha256]), since=since,
                               purpose="analysis of a stored original")
            for asked in {c.base_url for c in (config, support_config) if c is not None}:
                if (model_module.endpoint_kind(ctx, asked) == protection.Endpoint.EXTERNAL.value
                        and not args.allow_external):
                    return _fail(f"Not sent: {asked} is not listed in OI_TRUSTED_MODEL_ENDPOINTS and is no "
                                 "registered local model runtime of this workspace, so it counts as an external "
                                 "service and document text would leave your trust boundary. Re-run with "
                                 "--allow-external (or OI_ALLOW_EXTERNAL_MODEL=1) if that is intended, or list "
                                 "your own model server in OI_TRUSTED_MODEL_ENDPOINTS.", USAGE)
                guard.examine(asked)
            endpoint_kind = model_module.endpoint_kind(ctx, config.base_url)
    except StoreError as error:
        if error.code == "integrity_failed":
            return _fail("Stored original failed SHA-256 verification; not analyzed.", INTEGRITY)
        if error.code == "protection" and "external-process" in str(error.detail):
            return _fail("Not sent: the source restrictions of this original do not permit external model "
                         f"processing ({error.detail}).", USAGE)
        if error.code == "protection":
            return _fail(f"Not sent: {error.detail}", USAGE)
        if error.code == "restricted" and "external" in str(error):
            return _fail("Not sent: the source restrictions of this original do not permit external model "
                         "processing.", USAGE)
        return _fail(f"Store: {error}", USAGE)
    try:
        prepared = prepare(content, retrieval.content_type)
    except (ValueError, LookupError, UnicodeDecodeError):
        return _fail("The original could not be converted to text (unsupported encoding or binary format).", USAGE)
    ranges = chunks(prepared.text, args.chunk_chars) if prepared.text else []

    if args.dry_run:
        chosen = ranges[args.start_chunk - 1:args.start_chunk - 1 + args.max_chunks]
        sent = sum(end - start for start, end in chosen)
        plan = {"retrieval_id": retrieval.retrieval_id, "sha256": retrieval.sha256, "integrity": "verified",
                "byte_length": retrieval.byte_length, "preparation": prepared.method, "mode": prepared.mode,
                "encoding": prepared.encoding, "text_characters": len(prepared.text),
                "excerpts_total": len(ranges), "excerpts_selected": list(range(args.start_chunk,
                                                                                args.start_chunk + len(chosen))),
                "characters_to_send": sent,
                "coverage_percent": round(100 * sent / len(prepared.text), 1) if prepared.text else 0.0,
                "model": config.describe() if config else None,
                "external": None if config is None else (
                    model_module.endpoint_kind(ctx, config.base_url) == protection.Endpoint.EXTERNAL.value)}
        print(json.dumps(plan, indent=2) if args.json else "\n".join(f"{k}: {v}" for k, v in plan.items()))
        return OK

    directory = ctx.analyses_dir
    key = {"retrieval_id": retrieval.retrieval_id, "sha256": retrieval.sha256, "model": config.model,
           "base_url": config.base_url.rstrip("/"), "chunk_chars": args.chunk_chars,
           "prompt_version": engine.PROMPT_VERSION}
    previous = _latest_session(directory, key, ctx.scope) if args.resume else None
    source_scope = {"scope": retrieval.scope,
                    "restrictions": retrieval.describe()["restrictions"]}
    ended = None
    if previous:
        path, record = previous
        # What a run saved before its proof stands under "provisional" and is no result (ADR-079, section 12):
        # a continuation starts from what earlier runs proved and takes nothing of it up. The excerpts of that
        # run are open again, its assessments are gone.
        ended = record.pop("provisional", None)
        record["scope"] = ctx.scope  # from before scopes: only resumable in public, from a public original
        record["source"].update(source_scope)
        done = set(record["coverage"]["excerpts_analyzed"])
        todo = [i for i in range(len(ranges)) if i + 1 not in done][:args.max_chunks]
    else:
        analysis_id = uuid.uuid4().hex
        path = directory / f"{analysis_id}.json"
        todo = list(range(args.start_chunk - 1, min(len(ranges), args.start_chunk - 1 + args.max_chunks)))
        if ranges and args.start_chunk > len(ranges):
            return _fail(f"--start-chunk must be between 1 and {len(ranges)}", USAGE)
        record = {
            "format": FORMAT, "analysis_id": analysis_id, "resume_key": key,
            # The result belongs to the scope it was produced in, never a weaker one than its input.
            "scope": ctx.scope,
            "source": {**{k: v for k, v in retrieval.describe().items() if k in (
                "retrieval_id", "sha256", "byte_length", "provider", "record_kind", "record_id", "source_url",
                "retrieved_at", "content_type")}, **source_scope, "integrity": "sha256 verified before every run"},
            "model": {**config.describe(), "prompt_version": engine.PROMPT_VERSION, "reported_models": []},
            "support_model": None,
            "disclosure": {"external_transmission": endpoint_kind == protection.Endpoint.EXTERNAL.value,
                           "endpoint_class": endpoint_kind,
                           "endpoint_trust": ENDPOINT_TRUST[endpoint_kind],
                           "requests": 0, "characters_sent": 0},
            "preparation": {"method": prepared.method, "mode": prepared.mode, "encoding": prepared.encoding,
                            "transformations": list(prepared.transformations)},
            "excerpts": {}, "findings": [], "runs": [],
            "usage": {"extraction": {**_zero(), "by_model": {}}, "support": {**_zero(), "by_model": {}}},
            "limitations": ["Quotation verification establishes source integrity only.",
                            "Semantic support, where assessed, is a model judgment on the cited passage, not proof.",
                            "Findings are what the source reports, not verified facts; no independent corroboration."]}
    if isinstance(ended, dict):
        # The process of that run ended before the proof: what it sent is recorded nowhere. Its saved state
        # shows the excerpts that were answered, not the requests that were written; so the number of
        # requests that may have reached the endpoint is said to be unknown, not counted.
        record["runs"].append({"started_at": ended.get("started_at"), "state": "ended without proof",
                               "requests_sent": "unknown",
                               "note": "this run ended before its proof was recorded; nothing of it is kept. "
                                       "How many of its requests reached the endpoint is not known"})
        print("An earlier run of this analysis ended before its proof was recorded. Nothing of it is kept; how "
              "many of its requests reached the endpoint is not known. Its excerpts are analysed again.",
              file=sys.stderr)
    # ``proven``: the analysis as the runs before this one proved it. Until this run has its proof, that is
    # what the file says at its top level; what this run brings is written under "provisional" only.
    proven = copy.deepcopy(record)
    run = {"started_at": engine.now(), "actor": authority.actor, "excerpts_requested": [i + 1 for i in todo]}
    record["runs"].append(run)
    budget = engine.Budget(args.budget_usd)

    def derive(state):
        state["coverage"] = engine.coverage(prepared, ranges, state["excerpts"], args.chunk_chars)
        state["summary"] = summarize(state["findings"])
        prices = _price_table(config, support_config)
        for part in ("extraction", "support"):
            state["usage"][part] = _totals(state["usage"][part], prices)
        state["usage"]["total_estimated_cost_usd"] = (
            None if any(state["usage"][p]["estimated_cost_usd"] is None and state["usage"][p]["by_model"]
                        for p in ("extraction", "support"))
            else round(sum(state["usage"][p]["estimated_cost_usd"] or 0 for p in ("extraction", "support")), 6))
        state["updated_at"] = engine.now()
        return state

    def persist(final=None):
        """Save the analysis. During the run (``final`` is None): the proven state, with the state of this run
        marked as provisional and not proven beside it. At the end: ``final`` alone."""
        derive(record)
        if final is None:
            final = {**derive(proven), "provisional": {
                "state": "provisional: not proven. The run that brought this has no proof yet; nothing of it "
                         "is a result of the analysis",
                "requests_sent": "unknown until the proof of the run is recorded",
                "started_at": run["started_at"], "record": record}}
        if not _save(path, final, ctx, retrieval, authority):
            deleted.append(True)

    deleted = []

    def on_excerpt(report):
        record["excerpts"][str(report["chunk"])] = report
        record["disclosure"]["requests"] += 1
        record["disclosure"]["characters_sent"] += report["text_end"] - report["text_start"]
        if report.get("reported_model") and report["reported_model"] not in record["model"]["reported_models"]:
            record["model"]["reported_models"].append(report["reported_model"])
        persist()  # progress survives a later failure

    progress = (lambda message: None) if args.json else (lambda message: print("  " + message, file=sys.stderr))
    if not args.json:
        print(f"Original {retrieval.retrieval_id[:12]} verified (SHA-256 {retrieval.sha256}). Model {config.model} "
              f"at {config.host} ({ENDPOINT_TRUST[endpoint_kind]})"
              + (f"; continuing analysis {record['analysis_id'][:12]}" if previous else "") + ".", file=sys.stderr)
    label = f"{retrieval.provider} {retrieval.record_kind} {retrieval.record_id}"

    def model_for(model_config):
        """The model of this run: every request goes through the guard (decided for its bytes and endpoint)."""
        return guarded(model_config, guard, None if MODEL_FACTORY is OpenAICompatibleModel else MODEL_FACTORY)
    run["stop_reason"] = engine.run_excerpts(
        content, prepared, retrieval.content_type, model_for(config), config, label=label, ranges=ranges,
        indices=todo, budget=budget, findings=record["findings"],
        usage=record["usage"]["extraction"]["by_model"].setdefault(config.model, _zero()),
        on_excerpt=on_excerpt, progress=progress)
    if support_config is not None and args.max_support_checks:
        record["support_model"] = support_config.model
        counter = record["usage"]["support"]["by_model"].setdefault(support_config.model, _zero())
        before = counter["requests"]
        run["support"] = support.assess(record["findings"], prepared.text, model_for(support_config),
                                        support_config, limit=args.max_support_checks, budget=budget,
                                        usage=counter, progress=progress)
        record["disclosure"]["requests"] += counter["requests"] - before
    run["finished_at"] = engine.now()
    try:
        proof = guard.finish()       # the durable proof of what this run sent (digests and decisions only)
    except StoreError as error:
        # Without its proof this is no analysed run (ADR-079, section 12): what the requests of this run
        # brought is not kept as a result, the excerpts of this run stay open, and the record says how many
        # requests went out. A request that is out cannot be called back, so that is said, not hidden.
        # Everything this run changed is discarded, also what it assessed of findings of earlier runs: the
        # file gets the proven state again, with a note of this run.
        sent = guard.sent()
        run.update(proof=None, state="no proof", requests_sent=sent,
                   proof_error=str(error.detail or error.code)[:300])
        proven["runs"].append(run)
        for number in sorted({str(i + 1) for i in todo} & set(record["excerpts"])):
            proven["excerpts"][number] = {
                "chunk": int(number), "status": "no proof",
                "error": "the proof of the run that analysed this excerpt could not be recorded"}
        persist(derive(proven))
        print(f"The proof of this run could not be recorded: {error.detail or error.code}. "
              f"{sent['answered'] + sent['unknown']} request(s) of this run may have reached the endpoint "
              f"({sent['answered']} answered, {sent['unknown']} without a known outcome). Nothing of this run is "
              "kept as a result; the excerpts stay open.", file=sys.stderr)
        return FAILED
    run["state"] = "proven" if proof is not None else "nothing sent"
    run["proof"] = None if proof is None else {
        "run": proof["run"], "proof_sha256": proof["proof_sha256"], "requests": len(proof["requests"]),
        "endpoint_classes": proof["endpoint_classes"], "external": proof["external"],
        "unknown_transmissions": proof["unknown_transmissions"], "synthetic": proof["synthetic"],
        "local_verification": proof["local_verification"]}
    persist(record)
    if deleted:
        print("The original was deleted while it was analysed; the analysis result was not kept.", file=sys.stderr)
        return FAILED
    if args.json:
        print(json.dumps(record, indent=2, ensure_ascii=False))
    else:
        print(report_text(record, show_all=args.all))
        print(f"\nSaved: {path}")
    this_run = [record["excerpts"][str(i + 1)] for i in todo if str(i + 1) in record["excerpts"]]
    if todo and not any(r["status"] == "analyzed" for r in this_run):
        errors = "; ".join(r.get("error", "") for r in this_run) or run["stop_reason"]
        print(f"Analysis failed: {errors}", file=sys.stderr)
        return FAILED
    if not todo and previous:
        print("All excerpts were already analyzed." if record["coverage"]["complete"] else "Nothing selected.",
              file=sys.stderr)
    return PARTIAL if any(r["status"] != "analyzed" for r in this_run) else OK
