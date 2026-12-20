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
- Embedding (semantic search) reads only chunks of this scope's own index and only of
  originals that still permit READ and PROCESS; semantic and hybrid results pass the
  same disclosure check as full-text results.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field, replace
import hashlib
import json
import time

from open_intelligence.core.foundation import Operation
from open_intelligence.data import blocks
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import ScopeContext, ScopeError, deletion_identity, deletion_lock, holds_deletion_lock
from open_intelligence.documents.chunking import CHUNKER_VERSION, ChunkConfig, chunk, digest
from open_intelligence.documents.embeddings import document_text, model_matches, pack, similarities
from open_intelligence.documents.extract import EXTRACTOR_VERSION, ExtractionConfig, docling_version, extract
from open_intelligence.documents.index import DocumentIndex, fts_query, secure_delete_refusal

PROCESS = (Operation.READ, Operation.PROCESS)
SCAN_LIMIT = 2000   # ranked rows examined per index and search
MAX_SQL_SET = 500   # originals named in one query (``only``, blocked); a larger set is applied while paging
DISCLOSE = (Operation.READ, Operation.REFERENCE)


def own_index(ctx: ScopeContext) -> DocumentIndex:
    return ctx.document_index()


def readable_indexes(ctx: ScopeContext) -> list[tuple[str, DocumentIndex]]:
    """This scope's index first; a workspace also reads the public index."""
    return ctx.readable_document_indexes()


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
    device: str | None = None


def _capture(retrieval) -> dict:
    return {"retrieval_id": retrieval.retrieval_id, "provider": retrieval.provider,
            "record_kind": retrieval.record_kind, "record_id": retrieval.record_id}


DELETED_MEANWHILE = "the original was deleted while it was processed; nothing of it was kept"
# Owner decision 8 of 17.12.2026, built in Paket 11 of #207: an original whose text version is blocked or deleted
# in the knowledge layer (here or, for a workspace, in the public area) is processed only with a recorded permission.
# No such permission can be recorded yet, so it is not processed at all. The messages carry no wording and no path.
BLOCKED_HERE = ("the original is blocked or deleted here; it is not processed (decision 8: only with a recorded "
                "permission, and none can be recorded yet)")
BLOCKED_MEANWHILE = "the original was blocked or deleted while it was processed; nothing of it was kept"
BLOCKS_UNREADABLE = "the blocks of this original cannot be read now; it is not processed (fail closed)"


def _identity(ctx: ScopeContext):
    """The deletion identity now (``data.scope.deletion_identity``), read under the deletion lock; None where the
    store has none or it cannot be read: then every write gate asks for the blocks again (fail closed)."""
    try:
        return deletion_identity(ctx.root)
    except ScopeError:
        return None


def _refusal(ctx: ScopeContext, sha256_hex: str, since, *, meanwhile: str) -> str | None:
    """Decision 8 at a gate of ``process``, under the deletion lock the caller holds: the reason why nothing of
    this original may be written now, or None. At the start (``since`` is ``...``) the blocks are always asked; at
    a write gate only if the deletion identity changed since the start (a deletion ran meanwhile, or the identity
    cannot be read). A block alone does not change the identity: a block set during an extraction does not stop
    that one run (its row is written and withheld where it is read, as before); the next run is refused. Block
    data that cannot be read refuses (fail closed)."""
    if since is not ... and since is not None and _identity(ctx) == since:
        return None
    try:
        blocked = ctx.original_blocked(sha256_hex)
    except StoreError:
        return BLOCKS_UNREADABLE
    return (BLOCKED_HERE if since is ... else meanwhile) if blocked else None


# What stands in the place of the warnings of an extraction where its original may not be shown now (K3a, A10).
# A warning is derived from the original: Docling's own messages are kept, shortened, and may repeat its text.
WARNINGS_WITHHELD = "warnings withheld: the original may not be shown now (blocked or no longer permitted)"


def _shown_warnings(warnings: list, withheld) -> list:
    """The warnings of an extraction as a caller may show them: as they are, or one fixed note where ``withheld()``
    says that the original may not be shown now. No warnings stay no warnings. A decision that cannot be made
    (blocks or store unreadable, ``StoreError``) withholds. ``withheld`` is an existing decision, never a rule of
    its own: the blocks of the knowledge layer (``ScopeContext.original_blocked``, ``data.blocks``, for every
    module) for a run of ``process``, whose authority is one for processing; for the status report
    ``_shown_document`` calls it only for a row already withheld by the search's decision (``_decision``)."""
    if not warnings:
        return warnings
    try:
        return [WARNINGS_WITHHELD] if withheld() else warnings
    except StoreError:
        return [WARNINGS_WITHHELD]


def _shown_document(document: dict, hidden: bool, blocked: bool = False) -> dict:
    """A row of the index as the status report shows it. Where ``hidden`` (the search's decision for the index
    record, ``_decision``, which withholds a record it cannot decide) says that the original may not be shown now,
    its warnings give way to one fixed note (``_shown_warnings``) and every capture is shown without its names
    (``blocks.without_names``: the record id, for an imported file its file name, is None); nothing else of the row
    changes, and nothing stored changes. A row that may be shown is returned as it is. ``blocked`` (the original is
    blocked here, owner decision Q1): the row is marked so (``blocks.BLOCKED_FIELD``)."""
    if not hidden:
        return document
    return {**document, "warnings": _shown_warnings(document["warnings"], lambda: True),
            "captures": [blocks.without_names(capture) for capture in document["captures"]],
            **({blocks.BLOCKED_FIELD: True} if blocked else {})}


def _decision(authorizer, document: dict) -> list[str]:
    """The search's decision for one index record (``_Authorizer.problems``) for the status report. A decision
    that cannot be made (unreadable block data or store, ``StoreError``) is a problem of this record, named by
    its code: the record is withheld and listed as not permitted (fail closed), and the report goes on."""
    try:
        return authorizer.problems(document["sha256"], document["captures"])
    except StoreError as error:
        return [error.code]


STALE_BLOCKED = "(blocked original)"


def stale_name(item: dict) -> str:
    """How the text of ``documents status`` names an entry of ``stale_or_not_permitted``: by the first sixteen hex
    digits of its SHA-256, a blocked original by ``STALE_BLOCKED`` (owner decision 6 of 18.12.2026, #207 Paket 8;
    its document line, an inventory line, keeps its SHA-256 for the operator)."""
    return STALE_BLOCKED if "blocked" in item["problems"] else f"{item['sha256'][:16]}..."


def process(ctx: ScopeContext, retrieval_id: str, *, authority, extraction: ExtractionConfig,
            chunking: ChunkConfig, force: bool = False, docling=None) -> ProcessOutcome:
    try:
        holder, retrieval = ctx.find_original(retrieval_id, authority=authority)
        for operation in PROCESS:
            holder.check(retrieval, operation, authority=authority, configured=True)
        retrieval, content = holder.read(retrieval.retrieval_id, authority=authority)
    except StoreError as error:
        return ProcessOutcome(retrieval_id, "refused", str(error))
    with deletion_lock(ctx.root, exclusive=False):  # decision 8: checked once at the start (fail closed)
        since = _identity(ctx)
        refusal = _refusal(ctx, retrieval.sha256, ..., meanwhile=BLOCKED_HERE)
    if refusal:
        return ProcessOutcome(retrieval.retrieval_id, "refused", refusal, sha256=retrieval.sha256)
    index, configuration = own_index(ctx), processing_digest(extraction, chunking)
    previous = index.current(retrieval.sha256)
    if previous and previous["processing_digest"] == configuration and previous["status"] in ("ok", "partial") \
            and not force:
        with deletion_lock(ctx.root, exclusive=False):  # no deletion between this check and the write (#163)
            if not ctx.holds(retrieval.retrieval_id, authority=authority):
                return ProcessOutcome(retrieval.retrieval_id, "refused", DELETED_MEANWHILE)
            refusal = _refusal(ctx, retrieval.sha256, since, meanwhile=BLOCKED_MEANWHILE)
            if refusal:
                return ProcessOutcome(retrieval.retrieval_id, "refused", refusal, sha256=retrieval.sha256)
            added = index.add_capture(retrieval.sha256, _capture(retrieval))
        return ProcessOutcome(retrieval.retrieval_id, "capture_added" if added else "unchanged", sha256=retrieval.sha256,
                              chunks=previous["chunk_count"])
    if previous and previous["chunk_count"]:
        # Processing it again deletes its earlier chunks from the full-text table, which needs SQLite 3.46.1:
        # refused at once, not after a long extraction (``DocumentIndex.replace`` checks it again, bindingly).
        refusal = secure_delete_refusal()
        if refusal:
            return ProcessOutcome(retrieval.retrieval_id, "refused", refusal, sha256=retrieval.sha256)
    started = time.monotonic()
    try:
        # Docling works in a staging of this store and one run at a time per store (``docling_run``).
        result = extract(content, retrieval.content_type, retrieval.record_id,
                         config=replace(extraction, store=str(ctx.root)), docling=docling)
    except StoreError as error:            # no staging while a deletion of an original is not finished
        return ProcessOutcome(retrieval.retrieval_id, "refused", str(error))
    seconds = round(time.monotonic() - started, 3)
    if result.aborted is not None:
        # Ended or refused by its protection (K3a, F6): nothing of the run is used, an earlier index of this
        # original stays as it was, and the reason is kept so that it survives a restart.
        with deletion_lock(ctx.root, exclusive=False):  # nothing of a deleted original is written (#163)
            if not ctx.holds(retrieval.retrieval_id, authority=authority):
                return ProcessOutcome(retrieval.retrieval_id, "refused", DELETED_MEANWHILE)
            refusal = _refusal(ctx, retrieval.sha256, since, meanwhile=BLOCKED_MEANWHILE)
            if refusal:
                return ProcessOutcome(retrieval.retrieval_id, "refused", refusal, sha256=retrieval.sha256)
            index.record_abort(retrieval.sha256, retrieval_id=retrieval.retrieval_id, engine=result.engine,
                               code=result.aborted["code"], number=result.aborted["number"])
        shown = _shown_warnings(result.warnings, lambda: ctx.original_blocked(retrieval.sha256))
        return ProcessOutcome(retrieval.retrieval_id, "failed", "; ".join(shown), retrieval.sha256,
                              result.format, result.engine, 0, shown, seconds, result.device)
    pieces = chunk(result.blocks, source_sha256=retrieval.sha256, config=chunking, processing_digest=configuration)
    seconds = round(time.monotonic() - started, 3)
    with deletion_lock(ctx.root, exclusive=False):  # no deletion between this check and the commit (#163)
        if not ctx.holds(retrieval.retrieval_id, authority=authority):
            return ProcessOutcome(retrieval.retrieval_id, "refused", DELETED_MEANWHILE)
        refusal = _refusal(ctx, retrieval.sha256, since, meanwhile=BLOCKED_MEANWHILE)
        if refusal:
            return ProcessOutcome(retrieval.retrieval_id, "refused", refusal, sha256=retrieval.sha256)
        index.replace(retrieval.sha256, capture=_capture(retrieval), chunks=pieces, document={
            "content_type": retrieval.content_type, "format": result.format, "engine": result.engine,
            "engine_version": result.engine_version, "status": result.status, "warnings": result.warnings,
            "byte_basis": result.byte_basis, "pages": result.pages, "processing_digest": configuration,
            "configuration": {"extractor": EXTRACTOR_VERSION, "extraction": extraction.describe(),
                              **chunking.describe(), **({"device": result.device} if result.device else {})},
            "duration_seconds": seconds})
    status = {"ok": "indexed", "partial": "indexed"}.get(result.status, result.status)
    # What is returned is shown (command line, Redaktion): no warning of an original that may not be shown (A10).
    # The index keeps the warnings with the row, as it keeps the chunks; both are withheld where they are read.
    shown = _shown_warnings(result.warnings, lambda: ctx.original_blocked(retrieval.sha256))
    return ProcessOutcome(retrieval.retrieval_id, status, "; ".join(shown), retrieval.sha256, result.format,
                          result.engine, len(pieces), shown, seconds, result.device)


class _Authorizer:
    """Current disclosure (or processing) decision per index record (cached for one run).

    The cache key is the original's SHA-256 *and* the exact capture set of the record:
    the same bytes can be indexed in a workspace and in the public area with different
    captures and restrictions, and one decision must never stand in for the other."""

    def __init__(self, ctx: ScopeContext, authority, operations=DISCLOSE, *, blocked=None):
        self.ctx, self.authority, self.cache, self.operations = ctx, authority, {}, operations
        # ``blocked``: the blocks as one search read them at its start. Without it they are read at every
        # decision, so an authorizer that lives long (a review session) never works with old blocks.
        self.blocked = blocked

    def problems(self, sha256_hex: str, captures: list) -> list[str]:
        # a search gives the blocks it read at its start; a single decision asks for this original by its key
        blocked = (sha256_hex in self.blocked if self.blocked is not None
                   else self.ctx.original_blocked(sha256_hex))
        if blocked:  # blocked in the knowledge layer: no rule of a source lets it out
            return ["blocked"]
        key = (sha256_hex, json.dumps(captures, sort_keys=True, default=str))
        if key in self.cache:
            return self.cache[key]
        problems = [] if captures else ["no recorded capture"]
        holders = {}
        for capture in captures:
            rid = capture.get("retrieval_id")
            try:
                if not isinstance(rid, str) or len(rid) != 32:
                    raise StoreError("not_found", "invalid capture reference")
                holder, retrieval = self.ctx.find_original(rid, authority=self.authority)
                if retrieval.retrieval_id != rid or retrieval.sha256 != sha256_hex:
                    raise StoreError("not_found", "retrieval does not hold this original")
                holders[holder.scope] = holder
            except StoreError as error:
                problems.append(error.code)
        # Every stored copy of these bytes in each partition the record's captures come from, not only the
        # indexed ones: a copy stored later, and not yet indexed, that forbids withholds the record too (the
        # strictest copy of a partition decides, ADR-036; ``ScopeContext.copies_permit``, as in the library).
        for holder in holders.values():
            try:
                copies = holder.list(authority=self.authority, sha256=sha256_hex)
                self.ctx.copies_permit(holder, copies, self.operations, authority=self.authority, configured=True)
            except StoreError as error:
                problems.append(error.code)
        self.cache[key] = problems
        return problems


MODES = ("words", "semantic", "hybrid")
RRF_K = 60            # reciprocal rank fusion constant (Cormack et al. 2009)
CANDIDATES = 50       # per ranking, before fusion


def _ranked_words(ctx, authorizer, expression, provider, limit, counts) -> list[tuple[str, object]]:
    hits, seen = [], set()
    for scope, index in counts["indexes"]:
        # Page through the ranking until ``limit`` permitted results are found, so withheld
        # results ranked higher cannot push permitted ones out; bounded by SCAN_LIMIT rows.
        taken = scanned = 0
        batch = max(3 * limit, 30)
        only, excluded = counts["only"], counts["excluded"]
        while taken < limit and scanned < SCAN_LIMIT:
            page = index.search(expression, limit=min(batch, SCAN_LIMIT - scanned), provider=provider,
                                offset=scanned, only=only if only is not None and len(only) <= MAX_SQL_SET else None,
                                without=excluded if len(excluded) <= MAX_SQL_SET else ())
            scanned += len(page)
            for hit in page:
                key = (hit.sha256, hit.chunk_id)
                if key in seen or hit.sha256 in excluded or (only is not None and hit.sha256 not in only):
                    continue  # no result, and not counted, not even as withheld
                if authorizer.problems(hit.sha256, hit.captures):
                    counts["withheld"].add(key)
                    continue
                seen.add(key)
                hits.append((scope, hit))
                taken += 1
            if len(page) < batch:
                break
        if taken < limit and scanned >= SCAN_LIMIT:
            counts["scan_limited"].append(scope)
    # BM25 scores from two indexes are not strictly comparable (different corpus statistics);
    # results are merged by score and the index each result comes from is shown.
    hits.sort(key=lambda item: (item[1].score, item[1].sha256, item[1].chunk_id))
    return hits[:limit]


def _ranked_semantic(ctx, authorizer, query, encoder, provider, limit, counts) -> list[tuple[str, object]]:
    """Cosine similarity with the query; scores of indexes embedded with the same model are
    comparable, indexes embedded with another model (or not at all) are reported."""
    vector, hits, seen = encoder.encode_query(query), [], set()
    if counts.get("diagnostics"):
        counts["query_vector_sha256"] = hashlib.sha256(pack(vector)).hexdigest()
    for scope, index in counts["indexes"]:
        model = index.embedding_model()
        if model is None:
            continue
        if not model_matches(model, encoder.info):
            counts["indexes_without_vectors"].append(scope)
            continue
        only, excluded = counts["only"], counts["excluded"]

        def searched(sha256: str) -> bool:
            return sha256 not in excluded and (only is None or sha256 in only)
        # Statistics and ranking over the documents this search may show and was asked for: an excluded
        # (blocked) or unselected original is counted nowhere and takes no place before the scan limit.
        counts["chunks_without_vectors"] += sum(n for sha256, n in index.vector_gaps().items() if searched(sha256))
        ids, blobs, owners = index.vectors(provider)
        kept = [position for position, sha256 in enumerate(owners) if searched(sha256)]
        ids, blobs = [ids[position] for position in kept], [blobs[position] for position in kept]
        order = sorted(zip(similarities(vector, blobs), ids), key=lambda x: (-x[0], x[1]))
        # Authorize down the ranking until ``limit`` permitted results are found, as in the
        # full-text ranking: withheld results never push permitted ones out. Bounded by
        # SCAN_LIMIT examined rows per index; reaching the bound is reported in coverage.
        taken = scanned = 0
        batch_size = max(3 * limit, 30)
        while taken < limit and scanned < min(len(order), SCAN_LIMIT):
            batch = order[scanned:min(scanned + batch_size, SCAN_LIMIT)]
            scanned += len(batch)
            for hit in index.hits_for([i for _, i in batch], [score for score, _ in batch]):
                key = (hit.sha256, hit.chunk_id)
                if key in seen or hit.sha256 in counts["excluded"] or (
                        counts["only"] is not None and hit.sha256 not in counts["only"]):
                    continue
                if authorizer.problems(hit.sha256, hit.captures):
                    counts["withheld"].add(key)
                    continue
                seen.add(key)
                hits.append((scope, hit))
                taken += 1
        if taken < limit and scanned >= SCAN_LIMIT and len(order) > SCAN_LIMIT:
            counts["scan_limited"].append(scope)
    hits.sort(key=lambda item: (-item[1].score, item[1].sha256, item[1].chunk_id))
    return hits[:limit]


SEARCH_ATTEMPTS = 2  # a search whose protection changed while it ran is run once more, then given up


def search(ctx: ScopeContext, query: str, **options) -> dict:
    """Authorized results (see ``_search_once``), computed entirely under one protection state.

    Blocks, source rules and deletions may change while a search runs. Its report (results, scores and ranks,
    coverage counts, diagnostics) is only returned if, checked again at its end, nothing it was computed from
    changed: the blocks read anew are the same, and every original it returns or lists as a candidate is still
    permitted. Otherwise the whole search runs again; if the protection changed again, it stops with
    ``StoreError("changed")`` rather than return anything computed from a state that no longer holds."""
    for _ in range(SEARCH_ATTEMPTS):
        report = _search_once(ctx, query, **options)
        if report is not None:
            return report
    raise StoreError("changed", "the protection of the searched originals changed while searching; search again")


def _search_once(ctx: ScopeContext, query: str, *, authority, phrase: bool = False, provider: str | None = None,
                 limit: int = 10, mode: str = "words", match: str = "all", encoder=None,
                 diagnostics: bool = False, own_only: bool = False, excluded: frozenset = frozenset(),
                 only=None, partition: str | None = None) -> dict | None:
    """Authorized results; raises ``QueryError`` for unusable queries.

    Originals blocked in the knowledge layer (``ScopeContext.blocked_originals``: this scope's blocks and those
    of the public area it reads) are never results, in any mode, for any caller: they are left out while ranking, so they take no place and appear in no count, snippet or
    diagnostic. ``own_only``: search this scope's own index only (a workspace's library, C1.2), not also the
    public one. ``only``: search in these originals (SHA-256) alone, before ``limit`` is applied.
    ``excluded``: further originals that are no result here (a caller's own gate), treated like blocked ones.
    ``partition``: search the index of this one partition only (among those this scope reads), so that
    ``only`` and ``excluded`` are a decision about the copies of that partition and of no other.

    - ``words``: BM25 full-text ranking (``match`` all terms, or any term ranked by BM25).
    - ``semantic``: cosine similarity of embeddings (needs ``encoder`` and embedded indexes).
    - ``hybrid``: reciprocal rank fusion of BM25 (any term) and semantic rankings.
    """
    if mode not in MODES or match not in ("all", "any"):
        raise ValueError("mode: words, semantic or hybrid; match: all or any")
    if mode != "words" and encoder is None:
        raise ValueError(f"{mode} search needs a local embedding model")
    blocked = ctx.blocked_originals()  # read now, for this search (``data.blocks``: own scope and public area)
    authorizer = _Authorizer(ctx, authority, blocked=blocked)
    indexes = readable_indexes(ctx)[:1] if own_only else readable_indexes(ctx)
    if partition is not None:  # one partition this scope reads, by its scope name (the public area for a workspace)
        indexes = [(scope, index) for scope, index in readable_indexes(ctx) if scope == partition]
    counts = {"withheld": set(), "indexes_without_vectors": [], "chunks_without_vectors": 0, "scan_limited": [],
              "diagnostics": diagnostics, "indexes": indexes, "excluded": blocked | frozenset(excluded),
              "only": None if only is None else frozenset(only)}
    expression = fts_query(query, phrase=phrase, any_term=(match == "any" or mode == "hybrid"))
    scores: dict = {}
    pools = {}
    if mode == "words":
        ranked = _ranked_words(ctx, authorizer, expression, provider, limit, counts)
        pools["bm25"] = ranked
        for _, hit in ranked:
            scores[hit.chunk_id] = {"bm25": round(-hit.score, 6)}
    elif mode == "semantic":
        ranked = _ranked_semantic(ctx, authorizer, query, encoder, provider, limit, counts)
        pools["cosine"] = ranked
        for _, hit in ranked:
            scores[hit.chunk_id] = {"cosine": round(hit.score, 6)}
    else:
        words = _ranked_words(ctx, authorizer, expression, provider, CANDIDATES, counts)
        semantic = _ranked_semantic(ctx, authorizer, query, encoder, provider, CANDIDATES, counts)
        pools = {"bm25": words, "cosine": semantic}
        fused: dict = {}
        for name, ranking in (("bm25", words), ("cosine", semantic)):
            for rank, (scope, hit) in enumerate(ranking, 1):
                entry = fused.setdefault(hit.chunk_id, {"scope": scope, "hit": hit, "rrf": 0.0, "detail": {}})
                entry["rrf"] += 1.0 / (RRF_K + rank)
                entry["detail"][name] = round(-hit.score if name == "bm25" else hit.score, 6)
                entry["detail"][name + "_rank"] = rank
        order = sorted(fused.values(), key=lambda e: (-e["rrf"], e["hit"].sha256, e["hit"].chunk_id))[:limit]
        ranked = [(e["scope"], e["hit"]) for e in order]
        for e in order:
            scores[e["hit"].chunk_id] = {"rrf": round(e["rrf"], 6), **e["detail"]}
    indexed, unusable = 0, {"failed": 0, "unsupported": 0}
    for _, index in indexes:
        for d in index.documents():
            if d["sha256"] in counts["excluded"] or (counts["only"] is not None and d["sha256"] not in counts["only"]):
                continue
            indexed += d["status"] in ("ok", "partial")
            if d["status"] in unusable:
                unusable[d["status"]] += 1
    results = []
    for rank, (scope, hit) in enumerate(ranked, 1):
        score = scores[hit.chunk_id]
        results.append({
            "rank": rank, "score": score.get("rrf", score.get("cosine", score.get("bm25"))), "scores": score,
            "index_scope": scope, "snippet": hit.snippet,
            "text": hit.text, "headings": hit.headings, "pages": hit.pages, "kinds": hit.kinds,
            "chunk_id": hit.chunk_id, "source_sha256": hit.sha256, "sources": hit.captures,
            "extraction": hit.document,
            "location": {"extracted_text": [hit.text_start, hit.text_end] if hit.text_start is not None else None,
                         "pages": hit.pages,
                         "original_bytes": hit.byte_range,
                         "original_bytes_basis": "mapped from the deterministic text preparation; not a verified "
                                                 "quotation location" if hit.byte_range else None}})
    limitations = ["Only processed originals are searchable; run 'documents process' for new originals.",
                   "A match shows where the text occurs; it does not establish that a statement is true."]
    if mode != "words":
        limitations.append("Semantic similarity ranks passages for reading; it is not evidence that a passage "
                           "supports a statement.")
    report = {"query": query, "mode": mode, "fts_expression": expression, "scope": ctx.scope, "results": results,
              "coverage": {"indexed_documents": indexed, "not_extractable_documents": unusable,
                           "withheld_results": len(counts["withheld"]),
                           # indexes whose first SCAN_LIMIT ranked rows did not hold `limit` permitted results
                           "scan_limit_reached": sorted(set(counts["scan_limited"])),
                           "searched_indexes": [scope for scope, index in indexes if index.exists()]},
              "limitations": limitations}
    if mode != "words":
        report["embedding_model"] = {k: encoder.info.get(k) for k in ("model", "revision", "digest", "dimensions")}
        report["coverage"]["indexes_without_vectors_of_this_model"] = sorted(set(counts["indexes_without_vectors"]))
        report["coverage"]["chunks_without_vectors"] = counts["chunks_without_vectors"]
    if diagnostics:
        # Only authorized candidates from this very search; never rerun the encoder or
        # expose withheld identities. Raw scores retain differences hidden by display rounding.
        candidates = {name: [{"rank": i, "chunk_id": hit.chunk_id, "sha256": hit.sha256,
                              "index_scope": scope, "score": -hit.score if name == "bm25" else hit.score}
                             for i, (scope, hit) in enumerate(pool, 1)] for name, pool in pools.items()}
        returned = {hit.chunk_id for _, hit in ranked}
        union = {hit.chunk_id for pool in pools.values() for _, hit in pool}
        report["diagnostics"] = {
            "parameters": {"limit": limit, "mode": mode, "match": "any" if mode == "hybrid" else match,
                           "phrase": phrase, "provider": provider, "candidates_per_ranking":
                           CANDIDATES if mode == "hybrid" else limit, "scan_limit_per_index": SCAN_LIMIT,
                           "rrf_k": RRF_K if mode == "hybrid" else None},
            "candidates": candidates, "candidate_union_count": len(union),
            "query_vector_sha256": counts.get("query_vector_sha256"),
            "not_returned_after_fusion": sorted(union - returned) if mode == "hybrid" else [],
            "tie_breaks": {"words_index": "score, source_sha256, chunk sequence",
                           "semantic_index": "descending cosine, SQLite row id",
                           "merged_rankings": "score, source_sha256, chunk_id",
                           "fusion": "descending RRF, source_sha256, chunk_id"}}
    # Checked again immediately before returning, with the blocks read now and a new authorizer without cache:
    # if a block, a withdrawn permission or a deletion happened while this search ran, nothing computed here is
    # returned (``search`` runs it again), so no count, rank, score or diagnostic can rest on an original that is
    # no longer shown.
    blocked_now = ctx.blocked_originals()
    final = _Authorizer(ctx, authority, blocked=blocked_now)
    if blocked_now != blocked or any(final.problems(hit.sha256, hit.captures)
                                     for pool in (ranked, *pools.values()) for _, hit in pool):
        return None
    return report


def embed(ctx: ScopeContext, *, authority, encoder, replace: bool = False, batch: int = 64,
          progress=None) -> dict:
    """Compute missing vectors of this scope's own index with ``encoder``. Only chunks whose
    original still permits READ and PROCESS are embedded; the others are skipped and counted."""
    index = own_index(ctx)
    if not index.exists():
        return {"scope": ctx.scope, "embedded": 0, "skipped_not_permitted": 0, "model": encoder.info}
    model = dict(encoder.info)  # profile of this embedding run, also checked inside the write transaction
    index.use_embedding_model(model, replace=replace)
    authorizer = _Authorizer(ctx, authority, PROCESS)
    captures = {d["sha256"]: d["captures"] for d in index.documents()}
    embedded = skipped = 0
    refused: set = set()
    started = time.monotonic()
    while True:
        rows = [r for r in index.chunks_without_vectors(batch + len(refused)) if r[0] not in refused][:batch]
        if not rows:
            break
        allowed = []
        for row in rows:
            row_id, sha, heading_path, text = row[:4]
            if authorizer.problems(sha, captures.get(sha, [])):
                refused.add(row_id)
                skipped += 1
            else:
                allowed.append((row, document_text(heading_path, text)))
        if allowed:
            vectors = encoder.encode_documents([text for _, text in allowed])
            embedded += index.add_vectors([(row, pack(v)) for (row, _), v in zip(allowed, vectors)],
                                          model=model)
            if progress:
                progress(embedded)
    return {"scope": ctx.scope, "embedded": embedded, "skipped_not_permitted": skipped,
            "seconds": round(time.monotonic() - started, 3), "model": encoder.info,
            "index": index.embedding_model()}


def status(ctx: ScopeContext, *, authority) -> dict:
    index, authorizer = own_index(ctx), _Authorizer(ctx, authority)
    documents = index.documents()
    # One decision per record (the search's), for the STALE list and for what of the record is shown.
    decided = [(d, _decision(authorizer, d)) for d in documents]
    stale = [{"sha256": d["sha256"], "problems": problems} for d, problems in decided if problems]
    # The report is shown as it is (``documents status``, also as JSON): no warning of an original that may not
    # be shown now (A10), and no record id of its captures, which for an imported file is its file name (Paket 8);
    # the document stays listed, with its SHA-256, retrieval ids, status and counts.
    documents = [_shown_document(d, bool(problems), "blocked" in problems) for d, problems in decided]
    by_status: dict = {}
    for d in documents:
        by_status[d["status"]] = by_status.get(d["status"], 0) + 1
    try:
        originals = len(ctx.originals().list(authority=authority)) if ctx.originals().exists() else 0
    except StoreError:
        originals = 0
    import os
    return {"scope": ctx.scope, "index": str(index.path), "index_exists": index.exists(),
            "documents": len(documents), "by_status": by_status, "chunks": sum(d["chunk_count"] for d in documents),
            "originals_in_scope": originals, "stale_or_not_permitted": stale,
            "docling": {"installed": docling_version(), "models_configured": bool(os.environ.get("OI_DOCLING_ARTIFACTS"))},
            "embeddings": index.embedding_model(),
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
    # What the index still holds of an original whose text version is deleted (here or, for a workspace, in the
    # public area): removed whole, also what a stopped deletion or one before Paket 11 left (Paket 11 of #207).
    with _deleting(ctx):
        deleted = blocks.deleted_for(ctx)           # block data that cannot be read refuses (fail closed)
        held = index.holds_any(deleted) if deleted else []
        removed = index.remove_documents(held) if held else {"documents": 0, "converted": False, "cleaned": False}
    removed_documents += removed["documents"]
    converted, cleaned = removed["converted"], removed["cleaned"]
    for document in index.documents():
        for capture in document["captures"]:
            try:
                holder, retrieval = ctx.find_original(capture["retrieval_id"], authority=authority)
                if retrieval.sha256 != document["sha256"]:
                    raise StoreError("not_found", "retrieval does not hold this original")
                for operation in PROCESS:
                    holder.check(retrieval, operation, authority=authority, configured=True)
            except StoreError:
                with _deleting(ctx):
                    removed = index.remove_capture(capture["retrieval_id"])
                removed_captures += removed["captures"]
                removed_documents += removed["documents"]
                converted = converted or removed["converted"]
                cleaned = cleaned or removed["cleaned"]
    # A kept abort of a retrieval that is gone or no longer permitted goes as its captures go (K2 before keeping).
    for sha256_hex, retrieval_id in index.aborted_retrievals():
        try:
            holder, retrieval = ctx.find_original(retrieval_id, authority=authority)
            if retrieval.sha256 != sha256_hex:
                raise StoreError("not_found", "retrieval does not hold this original")
            for operation in PROCESS:
                holder.check(retrieval, operation, authority=authority, configured=True)
        except StoreError:
            with _deleting(ctx):
                removed = index.remove_capture(retrieval_id)
                converted, cleaned = converted or removed["converted"], cleaned or removed["cleaned"]
    reprocessed = []
    if reprocess:
        for document in index.documents():
            capture = document["captures"][0]
            reprocessed.append(process(ctx, capture["retrieval_id"], authority=authority, extraction=extraction,
                                       chunking=chunking, force=True, docling=docling))
    return {"scope": ctx.scope, "removed_captures": removed_captures, "removed_documents": removed_documents,
            "reprocessed": [o.__dict__ for o in reprocessed], "fts": index.rebuild_fts(),
            "embeddings": index.embedding_model(), "index_converted": converted, "index_cleaned": cleaned}


@contextmanager
def _deleting(ctx: ScopeContext):
    """A removal from the index is a step of a deletion: it holds the exclusive deletion lock (Paket 11), so no
    write of the same original runs between its small transactions, and the one conversion of an older index
    (``DocumentIndex.make_secure``) runs under it. Taken here unless this thread holds it already; a thread that
    holds it only shared cannot take it (that would wait for itself) and is refused."""
    if holds_deletion_lock(ctx.root, exclusive=True):
        yield
        return
    if holds_deletion_lock(ctx.root):
        raise RuntimeError("a removal from the document index needs the exclusive deletion lock")
    with deletion_lock(ctx.root, exclusive=True):
        yield
