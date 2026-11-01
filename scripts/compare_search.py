"""Run a set of research questions against a processed store with one embedding model
(or none) and record rankings and CPU cost, for comparing search methods.

    python scripts/compare_search.py --store DIR --questions FILE --out FILE [--model-dir DIR] [--limit 10]

Without --model-dir only full-text rankings are recorded (all terms; any term ranked by
BM25). With a model it first embeds the public index (timed), then records semantic and
hybrid rankings. Output: one JSON file (model, timing, corpus size, rankings with text).
This is an evaluation helper; it reads and writes only the given store.
"""

from __future__ import annotations

import argparse
import hashlib
from importlib.metadata import PackageNotFoundError, version
import json
import os
from pathlib import Path
import platform
import resource
import sqlite3
import sys
import time

from open_intelligence.cli_common import context
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import OperatorAuthority
from open_intelligence.documents import service
from open_intelligence.documents.device import resolve
from open_intelligence.documents.embeddings import Encoder, read_manifest
from open_intelligence.documents.index import DocumentIndex, QueryError

sys.path.insert(0, str(Path(__file__).resolve().parent))
from diagnose_query_embedding import cpu  # noqa: E402
from gold_eval_ci import search_index_diagnostics  # noqa: E402

AUTHORITY = OperatorAuthority("search-comparison", "open-source-research",
                              frozenset({Operation.READ, Operation.PROCESS, Operation.REFERENCE}), "evaluation")


def peak_mib() -> float:
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)


def runtime_diagnostics() -> dict:
    libraries = {}
    for package in ("torch", "sentence-transformers", "transformers", "numpy", "docling", "lxml"):
        try:
            libraries[package] = version(package)
        except PackageNotFoundError:
            libraries[package] = None
    runtime = {"python": platform.python_version(), "system": platform.system(), "release": platform.release(),
               "cpu": cpu(), "cpu_count": os.cpu_count(),
               "sqlite": sqlite3.sqlite_version, "libraries": libraries,
               "thread_environment": {key: os.environ.get(key) for key in
                                      ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS")}}
    torch = sys.modules.get("torch")
    if torch is not None:
        runtime["torch"] = {"num_threads": torch.get_num_threads(),
                            "num_interop_threads": torch.get_num_interop_threads(),
                            "mkldnn": bool(torch.backends.mkldnn.is_available()),
                            "deterministic_algorithms": torch.are_deterministic_algorithms_enabled()}
    return runtime


def describe_source(ctx, retrieval_id: str, cache: dict) -> dict:
    """Title, kind and URL of a stored retrieval (for reading the results)."""
    if retrieval_id not in cache:
        try:
            _, retrieval = ctx.find_original(retrieval_id, authority=AUTHORITY)
            meta = retrieval.metadata or {}
            cache[retrieval_id] = {"title": meta.get("title") or meta.get("document_title"),
                                   "record_kind": retrieval.record_kind, "url": retrieval.source_url}
        except Exception:  # noqa: BLE001 - descriptive only
            cache[retrieval_id] = {}
    return cache[retrieval_id]


def ranking(ctx, report: dict, cache: dict) -> list[dict]:
    out = []
    for r in report["results"]:
        source = r["sources"][0] if r["sources"] else {}
        out.append({"rank": r["rank"], "chunk_id": r["chunk_id"], "sha256": r["source_sha256"],
                    **describe_source(ctx, source.get("retrieval_id"), cache),
                    "provider": source.get("provider"), "record_id": source.get("record_id"),
                    "retrieval_id": source.get("retrieval_id"), "headings": r["headings"], "scores": r["scores"],
                    "text": r["text"]})
    return out


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--store", required=True)
    parser.add_argument("--questions", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--model-dir")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--device", default="auto", help="auto, cpu or mps")
    args = parser.parse_args(argv)
    ctx = context(args.store, None)
    questions = json.loads(args.questions.read_text(encoding="utf-8"))["questions"]
    index = DocumentIndex(ctx.directory, scope=ctx.scope)
    documents = index.documents()
    result = {"corpus": {"documents": len(documents), "chunks": sum(d["chunk_count"] for d in documents),
                         "providers": sorted({c["provider"] for d in documents for c in d["captures"]})},
              "model": None, "timing": {}, "rankings": {}}
    before = search_index_diagnostics(index.path)
    result["diagnostics"] = {"format": "search-diagnostics/v1", "queries": {},
                             "questions_sha256": hashlib.sha256(args.questions.read_bytes()).hexdigest(),
                             "index_before_embedding": before}
    modes = [("words-all", {"mode": "words"}), ("words-any", {"mode": "words", "match": "any"})]
    encoder = None
    if args.model_dir:
        started = time.monotonic()
        encoder = Encoder(args.model_dir, batch_size=args.batch_size, device=resolve(args.device)[0])
        result["timing"]["load_seconds"] = round(time.monotonic() - started, 2)
        result["timing"]["load_peak_mib"] = peak_mib()
        manifest = read_manifest(args.model_dir)
        result["model"] = {**encoder.info, "license": manifest.get("license"),
                           "size_mib": round(sum(f["size"] for f in manifest["files"].values()) / 2**20, 1)}
        started = time.monotonic()
        embedded = service.embed(ctx, authority=AUTHORITY, encoder=encoder, replace=True)
        seconds = time.monotonic() - started
        result["timing"].update({"embed_seconds": round(seconds, 1), "embedded_chunks": embedded["embedded"],
                                 "chunks_per_second": round(embedded["embedded"] / seconds, 2) if seconds else None,
                                 "embed_peak_mib": peak_mib()})
        result["diagnostics"]["embedding"] = {"replace": True, "embedded": embedded["embedded"],
                                               "skipped_not_permitted": embedded["skipped_not_permitted"]}
        modes = [("semantic", {"mode": "semantic"}), ("hybrid", {"mode": "hybrid"})]
    result["diagnostics"]["index_before_search"] = search_index_diagnostics(index.path)
    result["diagnostics"]["runtime"] = runtime_diagnostics()
    latencies, cache = [], {}
    for q in questions:
        result["rankings"][q["id"]] = {}
        result["diagnostics"]["queries"][q["id"]] = {}
        for name, options in modes:
            started = time.monotonic()
            try:
                report = service.search(ctx, q["question"], authority=AUTHORITY, limit=args.limit, encoder=encoder,
                                        diagnostics=True, **options)
            except QueryError as error:
                result["rankings"][q["id"]][name] = {"error": str(error)}
                continue
            latencies.append(time.monotonic() - started)
            result["rankings"][q["id"]][name] = ranking(ctx, report, cache)
            result["diagnostics"]["queries"][q["id"]][name] = {
                **report["diagnostics"], "coverage": report["coverage"], "fts_expression": report["fts_expression"]}
    result["diagnostics"]["index_after_search"] = search_index_diagnostics(index.path)
    result["timing"]["query_ms_mean"] = round(1000 * sum(latencies) / len(latencies), 1) if latencies else None
    result["timing"]["peak_mib"] = peak_mib()
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    name = result["model"]["model"] if result["model"] else "full text"
    print(f"{name}: {result['corpus']['chunks']} chunks, timing {json.dumps(result['timing'])}")
    failed = [f"{qid} {mode}" for qid, per in result["rankings"].items() for mode, ranked in per.items()
              if not isinstance(ranked, list)]
    if failed:                                    # written for inspection, but the run does not pass
        print(f"queries failed: {', '.join(failed)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
