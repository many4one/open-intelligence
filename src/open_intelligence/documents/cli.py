"""``documents`` commands: process stored originals into a local full-text index and search it.

    open-intelligence documents process ID... | --all   [--workspace W] [--ocr] [--target-chars N]
    open-intelligence documents search QUERY            [--workspace W] [--phrase] [--provider P] [--limit N]
                                                        [--mode words|semantic|hybrid] [--match all|any] [--model-dir D]
    open-intelligence documents embed                   [--workspace W] [--model-dir D] [--replace]
    open-intelligence documents status                  [--workspace W]
    open-intelligence documents rebuild-index           [--workspace W] [--reprocess]

Semantic and hybrid search need the optional ``embeddings`` group and a local model
directory (``--model-dir`` or OI_EMBEDDING_MODEL); nothing is downloaded.

Processing reads originals only through the original store (READ and PROCESS must be
permitted) and writes the derived index of the current scope. Search shows only
results whose originals are still stored and currently permit READ and REFERENCE.
Exit codes as in ``cli_common``.
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys

from open_intelligence.acquisition.sources import TERMS
from open_intelligence.acquisition.common import LOCAL_FILE
from open_intelligence.cli_common import (
    FAILED, NOTHING, OK, PARTIAL, USAGE, add_common, context, operator_authority,
)
from open_intelligence.core.foundation import Operation
from open_intelligence.data import blocks
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import ScopeError
from open_intelligence.documents import service
from open_intelligence.documents.chunking import ChunkConfig
from open_intelligence.documents.device import DEVICES, ENV_DEVICE, DeviceError, resolve
from open_intelligence.documents.embeddings import ENV_MODEL, Encoder, ModelError
from open_intelligence.documents.extract import ExtractionConfig
from open_intelligence.documents.index import QueryError

COMMANDS = {"process": "extract and index stored originals of this scope",
            "search": "full-text (BM25), semantic or hybrid search in this scope's index (a workspace also "
                      "searches public)",
            "embed": "compute embedding vectors of this scope's chunks with a local model (semantic search)",
            "status": "processed documents, extraction status and stale entries",
            "rebuild-index": "remove entries of deleted or no longer permitted originals and rebuild the index"}
DOCLING = None  # replaced in tests
CONVERTED = ("The document index was converted once: from now on a removal overwrites the deleted search entries at "
             "once (secure-delete), and no removal rewrites the whole index any more.")
CLEANED = ("The document index was cleaned once: search keys holding words of removed originals, left by removals "
           "before, are gone (Paket 13).")
ENCODER = None  # replaced in tests: callable(model_dir) -> encoder


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="open-intelligence documents",
                                     description="Local document extraction and full-text search")
    sub = parser.add_subparsers(dest="action", required=True)
    for name, summary in COMMANDS.items():
        p = sub.add_parser(name, help=summary)
        add_common(p)
        if name in ("process", "rebuild-index"):
            p.add_argument("--target-chars", type=int, default=1500, metavar="N",
                           help="target chunk size in characters (default 1500; maximum is twice the target)")
            p.add_argument("--ocr", action="store_true",
                           help="enable local OCR for scanned PDFs (needs the local OCR models; off by default)")
        if name == "process":
            p.add_argument("ids", nargs="*", help="retrieval ids of stored originals")
            p.add_argument("--all", action="store_true", help="every original stored in this scope; in a workspace "
                           "also the public documents of its cases")
            p.add_argument("--force", action="store_true", help="re-extract even if already processed")
        elif name == "search":
            p.add_argument("query", help='search terms (all must occur); "quoted words" are phrases')
            p.add_argument("--phrase", action="store_true", help="treat the whole query as one phrase")
            p.add_argument("--provider", choices=tuple(TERMS) + (LOCAL_FILE,), help="only originals of this provider")
            p.add_argument("--limit", type=int, default=10, choices=range(1, 101), metavar="N",
                           help="results shown (default 10, max 100)")
            p.add_argument("--mode", choices=service.MODES, default="words",
                           help="words: BM25 full text (default); semantic: embedding similarity; "
                                "hybrid: both, fused by rank")
            p.add_argument("--match", choices=("all", "any"), default="all",
                           help="words mode: all terms must occur (default) or any term, ranked by BM25")
        if name in ("search", "embed"):
            p.add_argument("--model-dir", help=f"local embedding model directory (default: ${ENV_MODEL})")
        if name in ("process", "rebuild-index", "search", "embed"):
            p.add_argument("--device", choices=DEVICES,
                           help=f"processor for local models: auto (Apple GPU if it works, else CPU; default), "
                                f"cpu or mps (default: ${ENV_DEVICE} or auto)")
        if name == "embed":
            p.add_argument("--replace", action="store_true",
                           help="replace vectors of another model (all chunks are embedded again)")
            p.add_argument("--batch-size", type=int, default=16, choices=range(1, 257), metavar="N",
                           help="texts per model call (default 16)")
        elif name == "rebuild-index":
            p.add_argument("--reprocess", action="store_true", help="also re-extract every indexed original")
    return parser


def _encoder(args):
    directory = args.model_dir or os.environ.get(ENV_MODEL, "")
    device, _ = resolve(args.device)
    return (ENCODER or (lambda d, batch_size=16, device="cpu": Encoder(d, batch_size=batch_size, device=device)))(
        directory, batch_size=getattr(args, "batch_size", 16), device=device)


def _configs(args):
    chunking = ChunkConfig(target_chars=args.target_chars, max_chars=2 * args.target_chars)
    device, _ = resolve(args.device)
    return ExtractionConfig(ocr=args.ocr, device=device), chunking


def _print_process(outcomes, as_json):
    if as_json:
        print(json.dumps([o.__dict__ for o in outcomes], indent=2, ensure_ascii=False))
        return
    for o in outcomes:
        detail = {"indexed": f"{o.chunks} chunk(s) from {o.format} via {o.engine}"
                             f"{' on ' + o.device if o.device else ''} in {o.seconds}s",
                  "unchanged": f"already indexed with the same configuration ({o.chunks} chunk(s))",
                  "capture_added": "identical bytes already indexed; this retrieval recorded as another capture",
                  }.get(o.status, o.message)
        print(f"{o.status.upper():<13} {o.retrieval_id[:12]}  {detail}")
        for warning in o.warnings if o.status == "indexed" else []:
            print(f"    warning: {warning}")


def _print_search(report):
    c = report["coverage"]
    for r in report["results"]:
        source = r["sources"][0] if r["sources"] else {}
        where = []
        if r["headings"]:
            where.append(" > ".join(r["headings"]))
        if r["pages"]:
            where.append("page " + ", ".join(map(str, r["pages"])))
        print(f"{r['rank']:>2}. [{r['index_scope'] if r['index_scope'] == 'public' else 'workspace'}] "
              f"{source.get('provider')} {source.get('record_id')}  (retrieval {source.get('retrieval_id', '')[:12]}, "
              f"sha256 {r['source_sha256'][:16]}..., {', '.join(f'{k} {v}' for k, v in r['scores'].items())})")
        if where:
            print("    " + "; ".join(where))
        print("    " + " ".join(r["snippet"].split()))
    print(f"{len(report['results'])} result(s); {c['indexed_documents']} document(s) indexed in "
          f"{', '.join(c['searched_indexes']) or 'no index'}"
          + (f"; {c['withheld_results']} result(s) withheld (original deleted or not permitted)"
             if c["withheld_results"] else "")
          + (f"; not extractable: {c['not_extractable_documents']}" if any(c["not_extractable_documents"].values())
             else ""))
    if report["mode"] != "words":
        model = report["embedding_model"]
        print(f"Embedding model {model['model']} (revision {str(model['revision'])[:12]})"
              + (f"; not embedded with this model: {', '.join(c['indexes_without_vectors_of_this_model'])}"
                 if c["indexes_without_vectors_of_this_model"] else "")
              + (f"; {c['chunks_without_vectors']} chunk(s) without vectors - run 'documents embed'"
                 if c["chunks_without_vectors"] else ""))
        print("Similarity ranks passages for reading; it is not evidence that a passage supports a statement.")
    print("A match shows where text occurs in an extracted document; it does not establish that a statement is true.")


def _all(ctx, authority) -> list[str]:
    """Every original of this scope; for a workspace also the public documents of its cases (ADR-084)."""
    from open_intelligence.cases.store import CaseError, CaseStore
    own = [r.retrieval_id for r in ctx.originals().list(authority=authority)] if ctx.originals().exists() else []
    try:
        public = CaseStore(ctx).public_originals(authority=authority)
    except (CaseError, sqlite3.Error):
        raise StoreError("store_unavailable", "the cases of this workspace cannot be read; name the originals by id") \
            from None
    return own + [max(copies, key=lambda r: (r.stored_at, r.retrieval_id)).retrieval_id for copies in public.values()]


def main(argv) -> int:
    args = build_parser().parse_args(argv)
    if not args.actor.strip():
        print("--actor must name the local operator", file=sys.stderr)
        return USAGE
    try:
        ctx = context(args.store, args.workspace)
        if args.action == "process":
            if bool(args.ids) == bool(args.all):
                print("documents process needs retrieval ids or --all (not both)", file=sys.stderr)
                return USAGE
            authority = operator_authority(args.actor, service.PROCESS)
            extraction, chunking = _configs(args)
            ids = args.ids or _all(ctx, authority)
            outcomes = [service.process(ctx, rid, authority=authority, extraction=extraction, chunking=chunking,
                                        force=args.force, docling=DOCLING) for rid in ids]
            _print_process(outcomes, args.json)
            if not outcomes:
                print("No stored originals in this scope.", file=sys.stderr)
                return NOTHING
            good = [o for o in outcomes if o.status in ("indexed", "unchanged", "capture_added")]
            return OK if len(good) == len(outcomes) else PARTIAL if good else FAILED
        if args.action == "search":
            encoder = _encoder(args) if args.mode != "words" else None
            report = service.search(ctx, args.query, authority=operator_authority(args.actor, service.DISCLOSE),
                                    phrase=args.phrase, provider=args.provider, limit=args.limit, mode=args.mode,
                                    match=args.match, encoder=encoder)
            if args.json:
                print(json.dumps(report, indent=2, ensure_ascii=False))
            else:
                _print_search(report)
            return OK if report["results"] else NOTHING
        if args.action == "embed":
            report = service.embed(ctx, authority=operator_authority(args.actor, service.PROCESS),
                                   encoder=_encoder(args), replace=args.replace)
            if args.json:
                print(json.dumps(report, indent=2, ensure_ascii=False))
            else:
                state = report.get("index") or {}
                print(f"Embedded {report['embedded']} chunk(s) of {ctx.label} with {report['model']['model']} "
                      f"(revision {report['model']['revision'][:12]}, {report['model']['dimensions']} dimensions, "
                      f"on {report['model'].get('device', 'cpu')}, {report.get('seconds', 0)}s)"
                      f"; {state.get('vectors', 0)} of {state.get('chunks', 0)} chunk(s) have vectors"
                      + (f"; skipped {report['skipped_not_permitted']} chunk(s) of originals no longer permitted"
                         if report["skipped_not_permitted"] else ""))
            return OK if report["embedded"] or (report.get("index") or {}).get("chunks") else NOTHING
        if args.action == "status":
            report = service.status(ctx, authority=operator_authority(args.actor, (Operation.READ, Operation.REFERENCE)))
            if args.json:
                print(json.dumps(report, indent=2, ensure_ascii=False))
                return OK
            print(f"Index of {ctx.label}: {report['documents']} document(s), {report['chunks']} chunk(s); "
                  f"{report['originals_in_scope']} original(s) stored in this scope")
            print("  by status: " + (", ".join(f"{k} {v}" for k, v in sorted(report["by_status"].items())) or "none"))
            print(f"  Docling: {report['docling']['installed'] or 'not installed'}"
                  f"{'' if report['docling']['models_configured'] else '; PDF models not configured (OI_DOCLING_ARTIFACTS)'}")
            vectors = report["embeddings"] or {}
            print(f"  Embeddings: {vectors.get('model') or 'none'}"
                  + (f", {vectors['vectors']} of {vectors['chunks']} chunk(s) embedded" if vectors.get("model") else ""))
            for item in report["stale_or_not_permitted"]:
                print(f"  STALE {service.stale_name(item)}: {', '.join(item['problems'])} - run "
                      "'documents rebuild-index'")
            for d in report["documents_detail"]:
                if d["status"] not in ("ok",):
                    print(f"  {d['status'].upper()} {d['sha256'][:16]}... {d['format']}: {'; '.join(d['warnings'])}"
                          + (blocks.BLOCKED_SUFFIX if d.get(blocks.BLOCKED_FIELD) else ""))
            return OK
        extraction, chunking = _configs(args)
        report = service.rebuild(ctx, authority=operator_authority(args.actor, service.PROCESS),
                                 reprocess=args.reprocess, extraction=extraction, chunking=chunking, docling=DOCLING)
        if args.json:
            print(json.dumps(report, indent=2, ensure_ascii=False))
        else:
            print(f"Rebuilt index of {ctx.label}: removed {report['removed_captures']} capture(s) and "
                  f"{report['removed_documents']} document(s) whose originals are gone or no longer permitted; "
                  f"re-extracted {len(report['reprocessed'])}; full-text index {report['fts']}. Originals unchanged.")
            if report.get("index_converted"):
                print(CONVERTED)
            if report.get("index_cleaned"):
                print(CLEANED)
            if report["removed_captures"] or report["removed_documents"]:
                from open_intelligence.data.compaction import FREE_SPACE
                print(FREE_SPACE)       # E1 (#207 Paket 13): what it removed, until the store is compacted
        return OK
    except ModelError as error:
        print(f"Embedding model: {error}", file=sys.stderr)
        return USAGE
    except DeviceError as error:
        print(f"Device: {error}", file=sys.stderr)
        return USAGE
    except (ScopeError, QueryError) as error:
        print(f"{'Workspace' if isinstance(error, ScopeError) else 'Query'}: {error}", file=sys.stderr)
        return USAGE
    except StoreError as error:
        print(f"Store: {error}", file=sys.stderr)
        return USAGE
    except ValueError as error:
        print(f"Invalid option: {error}", file=sys.stderr)
        return USAGE
