"""``report``: answer a research question from stored, processed documents in a cited report.

    open-intelligence report "QUESTION" --actor NAME [--workspace W] [--mode auto|hybrid|semantic|words]
                             [--limit N] [--provider P] [--model M] [--base-url URL] [--allow-external]
                             [--no-support-check] [--out-dir DIR] [--dry-run] [--json]

The model is any OpenAI-compatible endpoint (``OI_MODEL_BASE_URL``, ``OI_MODEL``): a local
server on the Mac (Ollama, LM Studio, llama.cpp) or a rented GPU running vLLM. Text is
sent only to endpoints listed in ``OI_TRUSTED_MODEL_ENDPOINTS``, or with
``--allow-external`` where the sources' restrictions permit external processing.
The report (Markdown, HTML, JSON with full provenance) is written into this scope's
``reports`` directory unless ``--out-dir`` is given. Exit codes as in ``cli_common``.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys

from open_intelligence.acquisition.common import LOCAL_FILE
from open_intelligence.acquisition.sources import TERMS
from open_intelligence.ai import support
from open_intelligence.ai.model import ModelConfig, ModelError, OpenAICompatibleModel
from open_intelligence.cli_common import FAILED, NOTHING, OK, PARTIAL, USAGE, add_common, context, operator_authority
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import ScopeError
from open_intelligence.documents.device import DEVICES, DeviceError, resolve
from open_intelligence.documents.embeddings import ENV_MODEL, Encoder, ModelError as EmbeddingError
from open_intelligence.documents.index import QueryError
from open_intelligence.reports import pipeline, render

MODEL_FACTORY = None   # tests: callable(config) -> model with .complete(messages) and .config
ENCODER = None         # tests: callable(directory, **options) -> encoder


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="open-intelligence report",
                                description="Write a cited report from stored documents with a language model")
    p.add_argument("question", help="the research question")
    add_common(p, json=False)
    p.add_argument("--mode", choices=("auto", "hybrid", "semantic", "words"), default="auto",
                   help="how passages are found: auto (hybrid with a local embedding model, else full text, "
                        "any term), hybrid, semantic or words")
    p.add_argument("--limit", type=int, default=20, choices=range(3, 61), metavar="N",
                   help="passages sent to the model (default 20, 3-60)")
    p.add_argument("--provider", choices=tuple(TERMS) + (LOCAL_FILE,), help="only originals of this provider")
    p.add_argument("--model", default=os.environ.get("OI_MODEL"), help="model name (default: $OI_MODEL)")
    p.add_argument("--base-url", default=os.environ.get("OI_MODEL_BASE_URL"),
                   help="OpenAI-compatible API base URL (default: $OI_MODEL_BASE_URL)")
    p.add_argument("--allow-external", action="store_true",
                   default=os.environ.get("OI_ALLOW_EXTERNAL_MODEL") == "1",
                   help="authorize sending passages to an endpoint not listed in $OI_TRUSTED_MODEL_ENDPOINTS")
    p.add_argument("--no-support-check", dest="support_check", action="store_false",
                   help="skip the model check whether each quotation supports its statement (faster)")
    p.add_argument("--max-output-tokens", type=int, help="output-token limit per request ($OI_MODEL_MAX_OUTPUT_TOKENS)")
    p.add_argument("--timeout", type=float, help="seconds per model request ($OI_MODEL_TIMEOUT, default 120)")
    p.add_argument("--model-dir", help=f"local embedding model for hybrid/semantic search (default: ${ENV_MODEL})")
    p.add_argument("--device", choices=DEVICES, help="processor for the embedding model (default auto)")
    p.add_argument("--out-dir", help="write the report here instead of the scope's reports directory")
    p.add_argument("--dry-run", action="store_true", help="find and list the passages; contact no model")
    p.add_argument("--json", action="store_true", help="print the JSON record instead of the Markdown report")
    return p


def _fail(message: str, code: int) -> int:
    print(message, file=sys.stderr)
    return code


def _slug(text: str) -> str:
    slug = re.sub(r"[^a-z0-9äöüß]+", "-", text.lower()).strip("-")
    return slug[:50].strip("-") or "bericht"


def _write(directory: Path, record: dict) -> dict:
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    paths = {}
    for name, content in (("report.md", render.markdown(record)), ("report.html", render.to_html(record)),
                          ("report.json", json.dumps(record, indent=1, ensure_ascii=False) + "\n")):
        path = directory / name
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(content)
        paths[name] = str(path)
    return paths


def _encoder(args, mode: str):
    directory = args.model_dir or os.environ.get(ENV_MODEL, "")
    if mode == "auto":
        if not directory:
            return "words", "any", None
        mode = "hybrid"
    if mode == "words":
        return "words", "any", None
    device, _ = resolve(args.device)
    factory = ENCODER or (lambda d, **options: Encoder(d, **options))
    return mode, "all", factory(directory, device=device)


def main(argv) -> int:
    args = build_parser().parse_args(argv)
    if not args.actor.strip():
        return _fail("--actor must name the local operator", USAGE)
    operations = {Operation.READ, Operation.REFERENCE, Operation.PROCESS, Operation.PERSIST}
    if args.allow_external:
        operations.add(Operation.EXTERNAL_PROCESS)
    authority = operator_authority(args.actor, operations)
    config = None
    if not args.dry_run:
        try:
            config = ModelConfig.from_env(model=args.model, base_url=args.base_url,
                                          max_output_tokens=args.max_output_tokens, timeout=args.timeout)
        except ModelError as error:
            return _fail(f"Model configuration: {error}", USAGE)
        if not config.is_trusted and not args.allow_external:
            return _fail(f"Not sent: {config.base_url} is not listed in OI_TRUSTED_MODEL_ENDPOINTS, so it counts "
                         "as an external service and passages would leave your trust boundary. List your own "
                         "model server (local or rented GPU) in OI_TRUSTED_MODEL_ENDPOINTS, or re-run with "
                         "--allow-external if that is intended.", USAGE)
    external = config is not None and not config.is_trusted
    try:
        ctx = context(args.store, args.workspace)
        mode, match, encoder = _encoder(args, args.mode)
        passages, search = pipeline.collect(ctx, args.question, authority=authority, mode=mode, match=match,
                                            limit=args.limit, provider=args.provider, encoder=encoder,
                                            external=external)
    except (ScopeError, QueryError, StoreError, ValueError, DeviceError, EmbeddingError) as error:
        return _fail(f"Search: {error}", USAGE)
    if search["not_sent_not_permitted"]:
        print(f"{search['not_sent_not_permitted']} passage(s) not sent: their originals do not permit "
              + ("external " if external else "") + "processing.", file=sys.stderr)
    if not passages:
        return _fail("No passages found for this question (run 'documents process' and, for semantic search, "
                     "'documents embed' first).", NOTHING)
    if args.dry_run:
        for p in passages:
            print(f"{p.pid:>4}  {p.label()[:110]}")
        print(f"{len(passages)} passage(s), {sum(len(p.text) for p in passages):,} characters would be sent "
              f"(search: {mode}). No model was contacted.")
        return OK

    model = (MODEL_FACTORY or OpenAICompatibleModel)(config)
    usage = {"requests": 0, "prompt_tokens": 0, "completion_tokens": 0}
    progress = (lambda message: print("  " + message, file=sys.stderr)) if not args.json else (lambda m: None)
    started = datetime.now(timezone.utc)
    findings, problems = pipeline.extract_findings(args.question, passages, model, language="de", usage=usage,
                                                   progress=progress)
    pipeline.verify_quotes(findings, passages, ctx, authority)
    if args.support_check:
        problems += pipeline.assess_support(findings, passages, model, usage=usage, progress=progress)
    chosen = pipeline.usable(findings)
    if not chosen:
        return _fail(f"No usable findings: {len(findings)} extracted, "
                     f"{sum(f['evidence']['verified'] for f in findings)} with a found quotation"
                     + (f"; problems: {'; '.join(problems)}" if problems else "") + ". No report written.",
                     NOTHING if not problems else FAILED)
    progress("writing the report")
    try:
        report, issues = pipeline.compose(args.question, chosen, passages, model, language="de", usage=usage)
    except ModelError as error:
        return _fail(f"Report text: model error ({error.kind}): {error}", FAILED)
    record = {
        "format": "open-intelligence-report/v1", "question": args.question, "created_at": started.isoformat(),
        "duration_seconds": round((datetime.now(timezone.utc) - started).total_seconds(), 1),
        "scope": ctx.scope, "actor": args.actor, "search": search, "model": config.describe(),
        "prompt_versions": {"extract": pipeline.EXTRACT_VERSION, "compose": pipeline.COMPOSE_VERSION,
                            "support": support.PROMPT_VERSION if args.support_check else "not run"},
        "disclosure": {"external_transmission": external,
                       "basis": "endpoint listed in OI_TRUSTED_MODEL_ENDPOINTS" if not external
                       else "external service; authorized by the operator (--allow-external)"},
        "usage": usage, "report": report, "issues": issues, "problems": problems,
        "passages": [{**p.__dict__} for p in passages], "findings": findings,
        "source_restrictions": sorted({json.dumps(p.source.get("restrictions"), sort_keys=True) for p in passages}),
        "limitations": ["Semantic support is a model judgment, not proof.",
                        "Independent corroboration is not assessed.",
                        "Quotations from PDF/DOCX/JSON are checked against the extracted text only.",
                        "Only processed documents of this scope (and public documents) were searched."]}
    directory = Path(args.out_dir) if args.out_dir else ctx.directory / "reports" / (
        started.strftime("%Y%m%dT%H%M%SZ") + "-" + _slug(args.question))
    try:
        paths = _write(directory, record)
    except OSError as error:
        return _fail(f"Could not write the report: {error}", FAILED)
    if args.json:
        print(json.dumps({**record, "files": paths}, indent=1, ensure_ascii=False))
    else:
        print(render.markdown(record))
        print(f"Written: {paths['report.html']} (also .md, .json). {usage['requests']} model request(s), "
              f"{usage['prompt_tokens']:,} input and {usage['completion_tokens']:,} output tokens.", file=sys.stderr)
    return PARTIAL if problems else OK
