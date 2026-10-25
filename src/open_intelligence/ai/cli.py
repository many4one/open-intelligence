"""``analyze-original``: AI analysis of a stored original, with verified quotations.

Exit codes: 0 analyzed, 2 usage/configuration/permission, 3 partial (some excerpts
failed), 4 failed (model unavailable or nothing analyzed), 5 integrity failure.
Prompts, document text and the API key are never logged.
"""

import argparse
import json
import os
from pathlib import Path
import sys
import uuid

from open_intelligence.acquisition.cli import TRUSTED_RESTRICTIONS
from open_intelligence.acquisition.common import RESEARCH_PURPOSE
from open_intelligence.ai import analyze as engine
from open_intelligence.ai.document import prepare
from open_intelligence.ai.model import ModelConfig, ModelError, OpenAICompatibleModel
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import OperatorAuthority, OriginalStore, StoreError

OK, USAGE, PARTIAL, FAILED, INTEGRITY = 0, 2, 3, 4, 5
MODEL_FACTORY = OpenAICompatibleModel  # replaced in tests


def build_parser():
    p = argparse.ArgumentParser(prog="open-intelligence analyze-original",
                                description="Analyze a stored original with a configurable OpenAI-compatible model")
    p.add_argument("id", help="retrieval id from 'originals list' (at least 6 characters)")
    p.add_argument("--actor", required=True, help="local operator name (recorded; this is not authentication)")
    p.add_argument("--model", default=os.environ.get("OI_MODEL"), help="model name (default: $OI_MODEL)")
    p.add_argument("--base-url", default=os.environ.get("OI_MODEL_BASE_URL"),
                   help="OpenAI-compatible API base URL, e.g. https://api.example.com/v1 (default: $OI_MODEL_BASE_URL)")
    p.add_argument("--allow-external", action="store_true",
                   default=os.environ.get("OI_ALLOW_EXTERNAL_MODEL") == "1",
                   help="permit sending document text to a non-local model service ($OI_ALLOW_EXTERNAL_MODEL=1)")
    p.add_argument("--store", default=os.environ.get("OI_STORE", "open-intelligence-store"))
    p.add_argument("--max-chunks", type=int, default=4, metavar="N", help="excerpts to analyze (default 4)")
    p.add_argument("--start-chunk", type=int, default=1, metavar="K", help="first excerpt, 1-based (default 1)")
    p.add_argument("--chunk-chars", type=int, default=20000, metavar="C", help="characters per excerpt (default 20000)")
    p.add_argument("--max-output-tokens", type=int, help="output-token limit per request ($OI_MODEL_MAX_OUTPUT_TOKENS)")
    p.add_argument("--timeout", type=float, help="seconds per model request ($OI_MODEL_TIMEOUT, default 120)")
    p.add_argument("--budget-usd", type=float, help="stop before exceeding this estimated cost "
                                                    "(needs OI_MODEL_PRICE_INPUT_PER_MTOK / _OUTPUT_PER_MTOK)")
    p.add_argument("--output", help="write the JSON result here (default: <store>/analyses/<analysis id>.json)")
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


def report_text(record, show_all=False) -> str:
    s, m, cov, f = record["source"], record["model"], record["coverage"], record["findings"]
    verified = [x for x in f if x["evidence"]["verified"]]
    rejected = [x for x in f if not x["evidence"]["verified"]]
    exact = sum(1 for x in verified if x["evidence"]["status"] == "exact_in_original")
    lines = [f"Analysis {record['analysis_id']}",
             f"Source: {s['provider']} {s['record_kind']} {s['record_id']} - retrieval {s['retrieval_id'][:12]}, "
             f"{s['byte_length']:,} bytes, SHA-256 {s['sha256']} (verified before analysis)",
             f"Model: {m['model']} at {m['endpoint_host']}"
             + (" (local endpoint)" if m["endpoint_is_local"] else " (external service; sent with operator permission)"),
             f"Text: {cov['text_characters']:,} characters prepared ({record['preparation']['method']}); "
             f"excerpts {', '.join(map(str, cov['excerpts_analyzed'])) or 'none'} of {cov['excerpts_total']} analyzed "
             f"= {cov['coverage_percent']}% of the text"
             + ("" if cov["complete"] else " - NOT the whole document")
             + (f"; stopped: {cov['stop_reason']}" if cov["stop_reason"] != "completed" else ""),
             f"Findings: {len(verified)} with a verified quotation ({exact} verbatim, {len(verified) - exact} after "
             f"text normalization), {len(rejected)} not verified",
             "Semantic support: not assessed. A verified quotation only shows the source contains that text; "
             "it does not show that the finding follows from it or that it is true.", ""]
    failed = [c for c in record["excerpts"] if c["status"] != "analyzed"]
    for c in failed:
        lines.append(f"Excerpt {c['chunk']} failed: {c.get('error')}")
    limit = None if show_all else 40
    lines.append("VERIFIED QUOTATIONS (source integrity checked against the stored original):")
    for x in verified[:limit]:
        e = x["evidence"]
        lines.append(f"  [{x['id']} {x['type']}] {_short(describe(x))}")
        lines.append(f"      \"{_short(x['quote'], 300)}\"  bytes {e['byte_start']}-{e['byte_end']}, "
                     f"{'verbatim' if e['status'] == 'exact_in_original' else 'after normalization'}"
                     + (f", {e['occurrences']} occurrences" if e["occurrences"] > 1 else ""))
    if limit and len(verified) > limit:
        lines.append(f"  ... {len(verified) - limit} more (use --all or the JSON result)")
    lines.append("NOT VERIFIED (quotation not found in the original; treat as unverified AI output):")
    for x in rejected[:limit]:
        lines.append(f"  [{x['id']} {x['type']}] {_short(describe(x))}")
        lines.append(f"      proposed quote: \"{_short(x['quote'], 200)}\" - {x['evidence']['method']}")
    if not rejected:
        lines.append("  none")
    return "\n".join(lines)


def main(argv) -> int:
    args = build_parser().parse_args(argv)
    if not args.actor.strip():
        return _fail("--actor must name the local operator", USAGE)
    if not 1 <= args.max_chunks <= 200 or args.start_chunk < 1 or not 2000 <= args.chunk_chars <= 400_000:
        return _fail("invalid --max-chunks, --start-chunk or --chunk-chars", USAGE)
    operations = {Operation.READ, Operation.PROCESS, Operation.PERSIST}
    if args.allow_external:
        operations.add(Operation.EXTERNAL_PROCESS)
    authority = OperatorAuthority(args.actor.strip(), RESEARCH_PURPOSE, frozenset(operations),
                                  "explicit local CLI operator invocation (not authentication)")
    try:
        config = ModelConfig.from_env(model=args.model, base_url=args.base_url,
                                      max_output_tokens=args.max_output_tokens, timeout=args.timeout)
    except ModelError as error:
        if not args.dry_run:
            return _fail(f"Model configuration: {error}", USAGE)
        config = None
    if args.budget_usd is not None and config is not None and config.price_input_per_mtok is None:
        return _fail("--budget-usd needs OI_MODEL_PRICE_INPUT_PER_MTOK and OI_MODEL_PRICE_OUTPUT_PER_MTOK", USAGE)
    store = OriginalStore(args.store)
    try:
        retrieval = store.resolve(args.id, authority=authority)
        current = TRUSTED_RESTRICTIONS.get(retrieval.provider)
        retrieval, content = store.read(retrieval.retrieval_id, authority=authority, current=current)
        store.check(retrieval, Operation.PROCESS, authority=authority, current=current)
        if config is not None and not config.is_local and not args.dry_run:
            if not args.allow_external:
                return _fail(f"Not sent: {config.host} is an external model service. Document text would leave "
                             "this host. Re-run with --allow-external (or OI_ALLOW_EXTERNAL_MODEL=1) if that is "
                             "intended.", USAGE)
            store.check(retrieval, Operation.EXTERNAL_PROCESS, authority=authority, current=current)
    except StoreError as error:
        if error.code == "integrity_failed":
            return _fail("Stored original failed SHA-256 verification; not analyzed.", INTEGRITY)
        if error.code == "restricted" and "external" in str(error):
            return _fail("Not sent: the source restrictions of this original do not permit external model "
                         "processing.", USAGE)
        return _fail(f"Store: {error}", USAGE)
    try:
        prepared = prepare(content, retrieval.content_type)
    except (ValueError, LookupError, UnicodeDecodeError):
        return _fail("The original could not be converted to text (unsupported encoding or binary format).", USAGE)
    if args.dry_run:
        from open_intelligence.ai.document import chunks
        ranges = chunks(prepared.text, args.chunk_chars) if prepared.text else []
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
                "external": None if config is None else not config.is_local}
        print(json.dumps(plan, indent=2) if args.json else "\n".join(f"{k}: {v}" for k, v in plan.items()))
        return OK
    started = engine.now()
    label = f"{retrieval.provider} {retrieval.record_kind} {retrieval.record_id}"
    if not args.json:
        print(f"Original {retrieval.retrieval_id[:12]} verified (SHA-256 {retrieval.sha256}). "
              f"Sending excerpts to model {config.model} at {config.host}"
              + (" (external)" if not config.is_local else "") + " ...", file=sys.stderr)
    try:
        analysis, coverage = engine.analyze(
            content, prepared, retrieval.content_type, MODEL_FACTORY(config), config, label=label,
            chunk_chars=args.chunk_chars, start_chunk=args.start_chunk - 1, max_chunks=args.max_chunks,
            budget_usd=args.budget_usd,
            progress=(lambda message: None) if args.json else (lambda message: print("  " + message, file=sys.stderr)))
    except ValueError as error:
        return _fail(str(error), USAGE)
    analysis_id = uuid.uuid4().hex
    sent = [c for c in analysis.chunk_reports]
    record = {
        "format": "open-intelligence/analysis/v1", "analysis_id": analysis_id,
        "started_at": started, "finished_at": engine.now(), "actor": authority.actor,
        "source": {**{k: v for k, v in retrieval.describe().items() if k in (
            "retrieval_id", "sha256", "byte_length", "provider", "record_kind", "record_id", "source_url",
            "retrieved_at", "content_type")}, "integrity": "sha256 verified before analysis"},
        "model": {**config.describe(), "prompt_version": engine.PROMPT_VERSION,
                  "reported_models": sorted({c.get("reported_model") for c in sent if c.get("reported_model")})},
        "disclosure": {"external_transmission": not config.is_local,
                       "excerpts_sent": len(sent),
                       "characters_sent": sum(c["text_end"] - c["text_start"] for c in sent)},
        "preparation": {"method": prepared.method, "mode": prepared.mode, "encoding": prepared.encoding,
                        "transformations": list(prepared.transformations)},
        "coverage": coverage, "excerpts": analysis.chunk_reports, "usage": analysis.usage,
        "findings": analysis.findings,
        "summary": {"findings": len(analysis.findings),
                    "verified_quotations": sum(1 for f in analysis.findings if f["evidence"]["verified"]),
                    "unverified": sum(1 for f in analysis.findings if not f["evidence"]["verified"]),
                    "semantic_support_assessed": 0},
        "limitations": ["Quotation verification establishes source integrity only, not semantic support or truth.",
                        "Findings are AI proposals; statements are what the source reports, not verified facts."]
                       + ([] if coverage["complete"] else
                          [f"Only {coverage['coverage_percent']}% of the document text was analyzed."]),
    }
    output = Path(args.output) if args.output else Path(args.store) / "analyses" / f"{analysis_id}.json"
    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temp = output.parent / f".{output.name}.tmp"
    temp.write_text(json.dumps(record, indent=2, ensure_ascii=False))
    os.chmod(temp, 0o600)
    os.replace(temp, output)
    if args.json:
        print(json.dumps(record, indent=2, ensure_ascii=False))
    else:
        print(report_text(record, show_all=args.all))
        print(f"\nSaved: {output}")
    analyzed = coverage["excerpts_analyzed"]
    if not analyzed:
        errors = "; ".join(c.get("error", "") for c in analysis.chunk_reports) or coverage["stop_reason"]
        print(f"Analysis failed: {errors}", file=sys.stderr)
        return FAILED
    return PARTIAL if any(c["status"] != "analyzed" for c in analysis.chunk_reports) else OK
