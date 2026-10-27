"""Processing, search, status and rebuild on top of the original store and the scopes.

Authorization:

- Processing reads an original only through the original store of a partition this
  scope may read (``ScopeContext.find_original``): the operator authority and both the
  stored and current trusted restrictions must permit READ and PROCESS. The derived
  chunks are written to this scope's own index (a workspace's processing of a public
  original stays in the workspace).
- Search shows a result only if every recorded capture of its original is still stored
  in a readable partition and currently permits READ and REFERENCE. Anything else is
  withheld and only counted, never shown. A workspace searches its own index and the
  public index, never another workspace.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import time

from open_intelligence.cli_common import current_restrictions
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import PUBLIC, ScopeContext
from open_intelligence.documents.chunking import CHUNKER_VERSION, ChunkConfig, chunk, digest
from open_intelligence.documents.extract import EXTRACTOR_VERSION, ExtractionConfig, docling_version, extract
from open_intelligence.documents.index import DocumentIndex, fts_query

PROCESS = (Operation.READ, Operation.PROCESS)
SCAN_LIMIT = 2000   # ranked rows examined per index and search
DISCLOSE = (Operation.READ, Operation.REFERENCE)


def own_index(ctx: ScopeContext) -> DocumentIndex:
    return DocumentIndex(ctx.directory, scope=ctx.scope)


def readable_indexes(ctx: ScopeContext) -> list[tuple[str, DocumentIndex]]:
    """This scope's index first; a workspace also reads the public index."""
    indexes = [(ctx.scope, own_index(ctx))]
    if ctx.is_private:
        indexes.append((PUBLIC, DocumentIndex(ctx.root, scope=PUBLIC)))
    return indexes


def processing_digest(extraction: ExtractionConfig, chunking: ChunkConfig) -> str:
    """Everything that determines the derived data apart from the original bytes."""
    return digest({"extractor": EXTRACTOR_VERSION, "chunker": CHUNKER_VERSION, "docling": docling_version(),
                   "extraction": extraction.describe(), "chunking": chunking.describe()})


@dataclass
class ProcessOutcome:
    retrieval_id: str
    status: str              # indexed | unchanged | capture_added | unsupported | failed | refused
    message: str = ""
    sha256: str | None = None
    format: str | None = None
    engine: str | None = None
    chunks: int = 0
    warnings: list = field(default_factory=list)
    seconds: float | None = None


def _capture(retrieval) -> dict:
    return {"retrieval_id": retrieval.retrieval_id, "provider": retrieval.provider,
            "record_kind": retrieval.record_kind, "record_id": retrieval.record_id}


def process(ctx: ScopeContext, retrieval_id: str, *, authority, extraction: ExtractionConfig,
            chunking: ChunkConfig, force: bool = False, docling=None) -> ProcessOutcome:
    try:
        holder, retrieval = ctx.find_original(retrieval_id, authority=authority)
        current = current_restrictions(retrieval)
        if current is None:
            raise StoreError("restricted", f"no trusted restrictions configured for provider '{retrieval.provider}'")
        for operation in PROCESS:
            holder.check(retrieval, operation, authority=authority, current=current)
        retrieval, content = holder.read(retrieval.retrieval_id, authority=authority, current=current)
    except StoreError as error:
        return ProcessOutcome(retrieval_id, "refused", str(error))
    index, configuration = own_index(ctx), processing_digest(extraction, chunking)
    previous = index.current(retrieval.sha256)
    if previous and previous["processing_digest"] == configuration and previous["status"] in ("ok", "partial") \
            and not force:
        added = index.add_capture(retrieval.sha256, _capture(retrieval))
        return ProcessOutcome(retrieval.retrieval_id, "capture_added" if added else "unchanged", sha256=retrieval.sha256,
                              chunks=previous["chunk_count"])
    started = time.monotonic()
    result = extract(content, retrieval.content_type, retrieval.record_id, config=extraction, docling=docling)
    pieces = chunk(result.blocks, source_sha256=retrieval.sha256, config=chunking, processing_digest=configuration)
    seconds = round(time.monotonic() - started, 3)
    index.replace(retrieval.sha256, capture=_capture(retrieval), chunks=pieces, document={
        "content_type": retrieval.content_type, "format": result.format, "engine": result.engine,
        "engine_version": result.engine_version, "status": result.status, "warnings": result.warnings,
        "byte_basis": result.byte_basis, "pages": result.pages, "processing_digest": configuration,
        "configuration": {"extractor": EXTRACTOR_VERSION, "extraction": extraction.describe(),
                          **chunking.describe()}, "duration_seconds": seconds})
    status = {"ok": "indexed", "partial": "indexed"}.get(result.status, result.status)
    return ProcessOutcome(retrieval.retrieval_id, status, "; ".join(result.warnings), retrieval.sha256, result.format,
                          result.engine, len(pieces), result.warnings, seconds)


class _Authorizer:
    """Current disclosure decision per index record (cached for one search).

    The cache key is the original's SHA-256 *and* the exact capture set of the record:
    the same bytes can be indexed in a workspace and in the public area with different
    captures and restrictions, and one decision must never stand in for the other."""

    def __init__(self, ctx: ScopeContext, authority):
        self.ctx, self.authority, self.cache = ctx, authority, {}

    def problems(self, sha256_hex: str, captures: list) -> list[str]:
        key = (sha256_hex, json.dumps(captures, sort_keys=True, default=str))
        if key in self.cache:
            return self.cache[key]
        problems = [] if captures else ["no recorded capture"]
        for capture in captures:
            rid = capture.get("retrieval_id")
            try:
                if not isinstance(rid, str) or len(rid) != 32:
                    raise StoreError("not_found", "invalid capture reference")
                holder, retrieval = self.ctx.find_original(rid, authority=self.authority)
                if retrieval.retrieval_id != rid or retrieval.sha256 != sha256_hex:
                    raise StoreError("not_found", "retrieval does not hold this original")
                current = current_restrictions(retrieval)
                if current is None:
                    raise StoreError("restricted", "no trusted restrictions configured")
                for operation in DISCLOSE:
                    holder.check(retrieval, operation, authority=self.authority, current=current)
            except StoreError as error:
                problems.append(error.code)
        self.cache[key] = problems
        return problems


def search(ctx: ScopeContext, query: str, *, authority, phrase: bool = False, provider: str | None = None,
           limit: int = 10) -> dict:
    """Authorized, BM25-ranked results; raises ``QueryError`` for unusable queries."""
    expression = fts_query(query, phrase=phrase)
    authorizer, hits, seen, scan_limited = _Authorizer(ctx, authority), [], set(), []
    withheld = indexed = 0
    unusable = {"failed": 0, "unsupported": 0}
    for scope, index in readable_indexes(ctx):
        documents = index.documents()
        indexed += sum(1 for d in documents if d["status"] in ("ok", "partial"))
        for d in documents:
            if d["status"] in unusable:
                unusable[d["status"]] += 1
        # Page through the ranking until ``limit`` permitted results are found, so withheld
        # results ranked higher cannot push permitted ones out; bounded by SCAN_LIMIT rows.
        taken = scanned = 0
        batch = max(3 * limit, 30)
        while taken < limit and scanned < SCAN_LIMIT:
            page = index.search(expression, limit=min(batch, SCAN_LIMIT - scanned), provider=provider,
                                offset=scanned)
            scanned += len(page)
            for hit in page:
                key = (hit.sha256, hit.chunk_id)
                if key in seen:
                    continue
                if authorizer.problems(hit.sha256, hit.captures):
                    withheld += 1
                    continue
                seen.add(key)
                hits.append((scope, hit))
                taken += 1
            if len(page) < batch:
                break
        if taken < limit and scanned >= SCAN_LIMIT:
            scan_limited.append(scope)
    # BM25 scores from two indexes are not strictly comparable (different corpus statistics);
    # results are merged by score and the index each result comes from is shown.
    hits.sort(key=lambda item: (item[1].score, item[1].sha256, item[1].chunk_id))
    results = []
    for rank, (scope, hit) in enumerate(hits[:limit], 1):
        results.append({
            "rank": rank, "score": round(-hit.score, 6), "index_scope": scope, "snippet": hit.snippet,
            "text": hit.text, "headings": hit.headings, "pages": hit.pages, "kinds": hit.kinds,
            "chunk_id": hit.chunk_id, "source_sha256": hit.sha256, "sources": hit.captures,
            "extraction": hit.document,
            "location": {"extracted_text": [hit.text_start, hit.text_end] if hit.text_start is not None else None,
                         "pages": hit.pages,
                         "original_bytes": hit.byte_range,
                         "original_bytes_basis": "mapped from the deterministic text preparation; not a verified "
                                                 "quotation location" if hit.byte_range else None}})
    return {"query": query, "fts_expression": expression, "scope": ctx.scope, "results": results,
            "coverage": {"indexed_documents": indexed, "not_extractable_documents": unusable,
                         "withheld_results": withheld,
                         # indexes whose first SCAN_LIMIT ranked rows did not hold `limit` permitted results
                         "scan_limit_reached": scan_limited,
                         "searched_indexes": [scope for scope, index in readable_indexes(ctx) if index.exists()]},
            "limitations": ["Only processed originals are searchable; run 'documents process' for new originals.",
                            "A match shows where the text occurs; it does not establish that a statement is true."]}


def status(ctx: ScopeContext, *, authority) -> dict:
    index, authorizer = own_index(ctx), _Authorizer(ctx, authority)
    documents = index.documents()
    stale = [{"sha256": d["sha256"], "problems": authorizer.problems(d["sha256"], d["captures"])}
             for d in documents if authorizer.problems(d["sha256"], d["captures"])]
    by_status: dict = {}
    for d in documents:
        by_status[d["status"]] = by_status.get(d["status"], 0) + 1
    try:
        originals = len(ctx.originals().list(authority=authority)) if ctx.originals().index.exists() else 0
    except StoreError:
        originals = 0
    import os
    return {"scope": ctx.scope, "index": str(index.path), "index_exists": index.exists(),
            "documents": len(documents), "by_status": by_status, "chunks": sum(d["chunk_count"] for d in documents),
            "originals_in_scope": originals, "stale_or_not_permitted": stale,
            "docling": {"installed": docling_version(), "models_configured": bool(os.environ.get("OI_DOCLING_ARTIFACTS"))},
            "documents_detail": documents}


def rebuild(ctx: ScopeContext, *, authority, reprocess: bool, extraction: ExtractionConfig,
            chunking: ChunkConfig, docling=None) -> dict:
    """Remove derived data whose originals are gone or no longer permitted, optionally
    re-extract everything, and rebuild the full-text index. Originals are only read."""
    index = own_index(ctx)
    if not index.exists():
        return {"scope": ctx.scope, "removed_captures": 0, "removed_documents": 0, "reprocessed": [], "fts": "no index"}
    index.rebuild_fts()   # first: re-derive the full-text table from the stored chunks
    removed_captures = removed_documents = 0
    for document in index.documents():
        for capture in document["captures"]:
            try:
                holder, retrieval = ctx.find_original(capture["retrieval_id"], authority=authority)
                if retrieval.sha256 != document["sha256"]:
                    raise StoreError("not_found", "retrieval does not hold this original")
                current = current_restrictions(retrieval)
                if current is None:
                    raise StoreError("restricted", "no trusted restrictions configured")
                for operation in PROCESS:
                    holder.check(retrieval, operation, authority=authority, current=current)
            except StoreError:
                removed = index.remove_capture(capture["retrieval_id"])
                removed_captures += removed["captures"]
                removed_documents += removed["documents"]
    reprocessed = []
    if reprocess:
        for document in index.documents():
            capture = document["captures"][0]
            reprocessed.append(process(ctx, capture["retrieval_id"], authority=authority, extraction=extraction,
                                       chunking=chunking, force=True, docling=docling))
    return {"scope": ctx.scope, "removed_captures": removed_captures, "removed_documents": removed_documents,
            "reprocessed": [o.__dict__ for o in reprocessed], "fts": index.rebuild_fts()}
