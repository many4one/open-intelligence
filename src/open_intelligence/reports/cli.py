"""``report``: answer a research question from stored, processed documents in a cited report.

    open-intelligence report "QUESTION" --actor NAME [--workspace W] [--mode auto|hybrid|semantic|words]
                             [--limit N] [--provider P] [--model M] [--base-url URL] [--allow-external]
                             [--draft [--no-support-check]] [--original-only] [--out-dir NEW_DIR]
                             [--dry-run] [--json]
    open-intelligence report --prune --actor NAME [--workspace W]

The model is any OpenAI-compatible endpoint (``OI_MODEL_BASE_URL``, ``OI_MODEL``): a local
server on the Mac (Ollama, LM Studio, llama.cpp) or a rented GPU running vLLM. Text is
sent only to endpoints listed in ``OI_TRUSTED_MODEL_ENDPOINTS``, or with
``--allow-external`` where the sources' restrictions permit external processing.
By default only statements whose quotation was found and which the model judged supported
are used, and only report text that passes the citation, number and text checks is
published (see ``pipeline``); ``--draft`` relaxes the first rule and labels the result.
The report (Markdown, HTML, JSON with full provenance) is written into this scope's
``reports`` directory, where ``--prune`` (and ``originals delete``) removes reports whose
originals are gone or no longer permitted; ``--out-dir`` exports to a new directory that is
not pruned. Exit codes as in ``cli_common``.
"""

from __future__ import annotations

import argparse
import contextlib
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys

from open_intelligence.acquisition.common import LOCAL_FILE
from open_intelligence.acquisition.sources import TERMS
from open_intelligence.ai import model as model_module
from open_intelligence.ai import support
from open_intelligence.ai.model import ModelConfig, ModelError, ModelGuard, guarded
from open_intelligence.cli_common import FAILED, NOTHING, OK, PARTIAL, USAGE, add_common, context, operator_authority
from open_intelligence.core.foundation import Operation
from open_intelligence.data import output, protection
from open_intelligence.data.original_store import StoreError
from open_intelligence.documents.device import DEVICES, DeviceError, resolve
from open_intelligence.documents.embeddings import ENV_MODEL, Encoder, ModelError as EmbeddingError
from open_intelligence.documents.index import QueryError
from open_intelligence.data.scope import ScopeError, deletion_lock
from open_intelligence.reports import pipeline, render, store as reports

MODEL_FACTORY = None   # tests: callable(config) -> model with .complete(messages) and .config
ENCODER = None         # tests: callable(directory, **options) -> encoder


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="open-intelligence report",
                                description="Write a cited report from stored documents with a language model")
    p.add_argument("question", nargs="?", help="the research question")
    p.add_argument("--prune", action="store_true",
                   help="delete stored reports of this scope whose originals are gone or no longer permitted")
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
    p.add_argument("--draft", action="store_true",
                   help="draft: also use statements whose support is uncertain or not checked (labelled as such)")
    p.add_argument("--no-support-check", dest="support_check", action="store_false",
                   help="skip the model checks of statements and report text (only with --draft)")
    p.add_argument("--original-only", action="store_true",
                   help="use only quotations confirmed in the original bytes (excludes PDF/DOCX/JSON extraction)")
    p.add_argument("--max-output-tokens", type=int, help="output-token limit per request ($OI_MODEL_MAX_OUTPUT_TOKENS)")
    p.add_argument("--timeout", type=float, help="seconds per model request ($OI_MODEL_TIMEOUT, default 120)")
    p.add_argument("--model-dir", help=f"local embedding model for hybrid/semantic search (default: ${ENV_MODEL})")
    p.add_argument("--device", choices=DEVICES, help="processor for the embedding model (default auto)")
    p.add_argument("--out-dir", help="export the report into this new directory (must not exist; not pruned)")
    p.add_argument("--dry-run", action="store_true", help="find and list the passages; contact no model")
    p.add_argument("--json", action="store_true", help="print the JSON record instead of the Markdown report")
    return p


def _fail(message: str, code: int) -> int:
    print(message, file=sys.stderr)
    return code


def _slug(text: str) -> str:
    slug = re.sub(r"[^a-z0-9äöüß]+", "-", text.lower()).strip("-")
    return slug[:50].strip("-") or "bericht"


def _write(directory: Path, record: dict, *, only_record: bool = False, staged: bool = False) -> dict:
    """Write into a directory that this call creates: no existing path, no symbolic link,
    files created exclusively with mode 0600. ``staged``: into the (empty) staging of an output instead."""
    if not staged:
        if os.path.lexists(directory):
            raise OSError(f"{directory} already exists; choose a new directory")
        if not directory.parent.is_dir():
            raise OSError(f"{directory.parent} is not a directory")
        directory.mkdir(mode=0o700)
    # The record first, rendered pages after it: a folder left by a stopped process always holds the record
    # ``reports.prune`` checks.
    files = [("report.json", lambda: json.dumps(record, indent=1, ensure_ascii=False) + "\n")]
    if not only_record:
        files += [("report.md", lambda: render.markdown(record)), ("report.html", lambda: render.to_html(record))]
    paths = {}
    for name, make in files:
        content = make()
        path = directory / name
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(content)
        paths[name] = str(path)
    return paths


def _reports_dir(ctx) -> Path:
    base = reports.directory(ctx)
    if base.is_symlink():
        raise OSError(f"{base} is a symbolic link; refusing to write reports there")
    base.mkdir(mode=0o700, exist_ok=True)
    if base.is_symlink() or not base.is_dir():
        raise OSError(f"{base} is not a directory")
    return base


def _prune(args) -> int:
    try:
        ctx = context(args.store, args.workspace)
    except ScopeError as error:
        return _fail(f"Scope: {error}", USAGE)
    result = reports.prune(ctx, args.actor)
    for name, reasons in result["removed"]:
        print(f"Removed report {name}: {', '.join(reasons)}")
    for name, reason in result["skipped"]:
        print(f"Not checked: {name}: {reason}", file=sys.stderr)
    print(f"{len(result['removed'])} report(s) removed, {result['kept']} kept.")
    return PARTIAL if result["skipped"] else OK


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
    """See ``_run``; whatever staging it made for an export is removed when it ends, whatever happens."""
    with contextlib.ExitStack() as exits:
        return _run(argv, exits)


def _run(argv, exits) -> int:
    args = build_parser().parse_args(argv)
    if not args.actor.strip():
        return _fail("--actor must name the local operator", USAGE)
    if args.prune:
        if args.question:
            return _fail("--prune takes no question", USAGE)
        return _prune(args)
    if not args.question or not args.question.strip():
        return _fail("a research question is required (or --prune)", USAGE)
    if not args.support_check and not args.draft:
        return _fail("--no-support-check only with --draft: a report without the support and text checks is a "
                     "draft", USAGE)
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
    if args.out_dir and os.path.lexists(args.out_dir):
        return _fail(f"--out-dir {args.out_dir} already exists; give a new directory", USAGE)
    external, endpoint_kind = False, None
    try:
        ctx = context(args.store, args.workspace)
        # An export is an output: its staging is made before anything is collected (E-3), so that an original
        # deleted while the report is made refuses its release, and one deleted before is gone from the search.
        stage = exits.enter_context(output.staging(ctx)) if args.out_dir and not args.dry_run else None
        if config is not None:
            # The class of the endpoint is derived once, as the decision derives it (a registered local runtime
            # of this workspace is local, a listed endpoint is trusted, everything else external). The check
            # for --allow-external, what is collected, the record and the guard all use this one answer.
            endpoint_kind = model_module.endpoint_kind(ctx, config.base_url)
            external = endpoint_kind == protection.Endpoint.EXTERNAL.value
            if external and not args.allow_external:
                return _fail(f"Not sent: {config.base_url} is not listed in OI_TRUSTED_MODEL_ENDPOINTS and is no "
                             "registered local model runtime of this workspace, so it counts as an external "
                             "service and passages would leave your trust boundary. List your own model server "
                             "(local or rented GPU) in OI_TRUSTED_MODEL_ENDPOINTS, or re-run with "
                             "--allow-external if that is intended.", USAGE)
            # the level of the workspace against that class, before anything is collected
            protection.require_level(ctx, protection.Endpoint(endpoint_kind))
        mode, match, encoder = _encoder(args, args.mode)
        # The identity of the deletion identifier before the first read that enters the run (E-1 point 4): if an
        # original is deleted from here on, the proof of this run is not recorded.
        since = output.begin(ctx) if config is not None and not args.dry_run else None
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

    # One guard for the run (ADR-079; only the connection, E4): every request, also to a listed endpoint and
    # also a repeated one, is decided for its bytes and its endpoint. What a request may hold is every
    # passage that was collected, cited later or not: the originals of all of them are the subject.
    guard = ModelGuard(ctx, authority, protection.originals_subject(sorted({p.sha256 for p in passages})),
                       since=since, purpose="research report")
    try:
        guard.examine(config.base_url)
    except StoreError as error:
        return _fail(f"Not sent: {error.detail or error.code}", USAGE)
    model = guarded(config, guard, MODEL_FACTORY)
    usage = {"requests": 0, "prompt_tokens": 0, "completion_tokens": 0}
    progress = (lambda message: print("  " + message, file=sys.stderr)) if not args.json else (lambda m: None)
    started = datetime.now(timezone.utc)
    findings, problems = pipeline.extract_findings(args.question, passages, model, language="de", usage=usage,
                                                   progress=progress)
    pipeline.verify_quotes(findings, passages, ctx, authority)
    diagnostics: list = []
    if args.support_check:
        problems += pipeline.assess_support(findings, passages, model, usage=usage, progress=progress,
                                            diagnostics=diagnostics)
    chosen = pipeline.usable(findings, draft=args.draft, original_only=args.original_only)
    report = {"title": f"Recherchebericht: {args.question}", "model_title": "", "summary": [], "sections": [],
              "model_open_questions": [], "finish_reason": None}
    quarantine, issues, failure = [], [], None
    if not chosen:
        found = sum(f["evidence"]["found"] for f in findings)
        supported = sum(f["semantic_support"]["status"] == "supported" for f in findings)
        failure = (f"No usable statements: {len(findings)} extracted, {found} with a found quotation, "
                   f"{supported} judged supported" + (f"; problems: {'; '.join(problems)}" if problems else "")
                   + (". A draft (--draft) may use uncertain or unchecked statements" if not args.draft else "")
                   + ". No report text written", NOTHING if not problems else FAILED)
    else:
        progress("writing the report")
        try:
            raw = pipeline.compose(args.question, chosen, passages, model, language="de", usage=usage)
        except ModelError as error:
            problems.append(f"report text: model error ({error.kind})")
            failure = (f"Report text: model error ({error.kind}): {error}. No report text written", FAILED)
        else:
            progress("checking the report text")
            report, quarantine, issues, text_problems = pipeline.gate(
                args.question, raw, chosen, model, usage=usage, check_text=args.support_check, progress=progress,
                diagnostics=diagnostics, passages=passages)
            problems += text_problems
            if not (report["summary"] or report["sections"]):
                failure = (f"No report text passed the checks ({len(quarantine)} block(s) withheld)"
                           + (f"; problems: {'; '.join(problems)}" if problems else ""), NOTHING)
    published = failure is None
    try:
        proof = guard.finish()       # the durable proof of what this run sent (digests and decisions only)
    except StoreError as error:
        # Without its proof this is no report (ADR-079, section 12): nothing is written and nothing exported.
        # A request that is out cannot be called back, so it is said how many went out.
        sent = guard.sent()
        return _fail(f"The proof of this run could not be recorded: {error.detail or error.code}. "
                     f"{sent['answered'] + sent['unknown']} request(s) of this run may have reached the endpoint "
                     f"({sent['answered']} answered, {sent['unknown']} without a known outcome). No report was "
                     "written and nothing was exported.", FAILED)
    run_proof = None if proof is None else {
        "run": proof["run"], "proof_sha256": proof["proof_sha256"], "requests": len(proof["requests"]),
        "endpoint_classes": proof["endpoint_classes"], "unknown_transmissions": proof["unknown_transmissions"],
        "synthetic": proof["synthetic"], "local_verification": proof["local_verification"]}
    record = {
        "format": "open-intelligence-report/v2", "question": args.question, "created_at": started.isoformat(),
        "duration_seconds": round((datetime.now(timezone.utc) - started).total_seconds(), 1),
        "mode": "draft" if args.draft else "verified", "original_only": args.original_only,
        "published": published, "export": bool(args.out_dir),
        "scope": ctx.scope, "actor": args.actor, "search": search, "model": config.describe(),
        "prompt_versions": {"extract": pipeline.EXTRACT_VERSION, "compose": pipeline.COMPOSE_VERSION,
                            "support": support.PROMPT_VERSION if args.support_check else "not run",
                            "text_check": pipeline.TEXT_CHECK_VERSION if args.support_check else "not run"},
        "disclosure": {"external_transmission": external, "endpoint_class": endpoint_kind,
                       "basis": model_module.ENDPOINT_TRUST[endpoint_kind],
                       "run_proof": run_proof},
        "usage": usage, "report": report, "quarantine": quarantine, "issues": issues, "problems": problems,
        "passages": [{**p.__dict__} for p in passages], "findings": findings,
        "used_findings": [f["id"] for f in chosen], "diagnostics": diagnostics,
        "source_restrictions": sorted({json.dumps(p.source.get("restrictions"), sort_keys=True) for p in passages}),
        "limitations": ["Preliminary research report based on single sources; statements are not independently "
                        "corroborated.",
                        "Semantic support and the text check are model judgments, not proof.",
                        "Quotations from PDF/DOCX/JSON are found in the extracted text only, not in the original "
                        "bytes.",
                        "Only processed documents of this scope (and public documents) were searched."]}
    name = started.strftime("%Y%m%dT%H%M%SZ") + "-" + _slug(args.question)
    try:
        directory = Path(args.out_dir) if args.out_dir else _reports_dir(ctx) / name
        with deletion_lock(ctx.root, exclusive=False):  # no deletion between this check and the write (#163)
            if reports._check(ctx, record, args.actor):
                return _fail("an original the report used was deleted or restricted while it was written; "
                             "nothing was written", FAILED)
            if args.out_dir:
                staged = _write(stage.path, record, only_record=not published, staged=True)
            else:
                paths = _write(directory, record, only_record=not published)
        if args.out_dir:
            # An output to third parties (ADR-079): made in the staging, decided for exactly its files, moved by
            # the writer. Every original a collected passage came from counts, also of passages no statement of
            # the report cites: the record that goes out holds them all. Released after the deletion lock above
            # is left: the release takes the target lock and then the deletion lock itself (#192, 5.3).
            stage.release(authority, protection.originals_subject([p.sha256 for p in passages]),
                          protection.Output.THIRD_PARTY, "report export", directory)
            paths = {file: str(directory / file) for file in staged}
    except StoreError as error:
        return _fail(f"Could not write the report: {error}", FAILED)
    except OSError as error:
        return _fail(f"Could not write the report: {error}", FAILED)
    if args.out_dir:
        print(f"Exported to {directory}. Exports are outside the store and are NOT removed when an original is "
              "deleted or its restrictions narrow; delete them yourself then.", file=sys.stderr)
    if not published:
        message, code = failure
        return _fail(f"{message}; only the record {paths['report.json']} was written (passages, checks, model "
                     "disclosure).", code)
    if args.json:
        print(json.dumps({**record, "files": paths}, indent=1, ensure_ascii=False))
    else:
        print(render.markdown(record))
        print(f"Written: {paths['report.html']} (also .md, .json). {usage['requests']} model request(s), "
              f"{usage['prompt_tokens']:,} input and {usage['completion_tokens']:,} output tokens.", file=sys.stderr)
    return PARTIAL if problems else OK
