"""The library of one scope (C1.2): the originals stored in it as a person may see them now, and the full-text
search in them.

One gate for every entry point (the Redaktion today, a command or a web API later). An original is shown,
with its text, its passages and the forms that quote it, only if

- it is stored in this scope's own partition (a workspace's library never lists another workspace; the public
  area has its own library), or, for a single page, in a partition this scope may read;
- the operator and the stored and current source rules permit reading, processing and keeping derived text
  now (the knowledge layer's ``READ_OPERATIONS``) for **every copy of the same bytes in that partition**;
- its text is not blocked or deleted in the knowledge layer of this scope or of the public area it reads
  (``data.blocks`` through ``ScopeContext``, the one place that reads the blocks for every module).

Why every copy: what the library shows of a document is derived from its bytes (text version, passages,
quotes), not from one retrieval, and derived content keeps the strictest restrictions of what it comes from
(ADR-036; docs/plan.md „Beschränkungen gelten für alles Abgeleitete“). Partitions are decided separately
(ADR-059, docs/documents.md): the same bytes in a workspace and in the public area are different
acquisitions. The knowledge store reads by the same rule (``ScopeContext.permitted_copies``), and so do the
search (per index record) and the cases. ``visible`` is that one decision for a stored copy; the list, a
single page, the stored original, the search and the forms all ask it.

What does not pass is not listed, not counted, offers no filter value and is no search result. Nothing here
writes; no model is called.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import StoreError
from open_intelligence.documents import service
from open_intelligence.knowledge.store import READ_OPERATIONS, KnowledgeStore

NOT_HERE = "this original is not stored here or may not be read now"
SEARCH_LIMIT = 200  # passages a search evaluates, best first


@dataclass
class Found:
    """The hits of a library search by SHA-256 of the original (best first; per hit rank, snippet, pages and
    headings), and how complete they are: ``more`` if as many passages were found as are evaluated at most
    (there may be further ones), ``incomplete`` if the search stopped before it had looked at every matching
    passage (its scan limit; further documents may match)."""
    hits: dict[str, list[dict]] = field(default_factory=dict)
    more: bool = False
    incomplete: bool = False


def visible(knowledge: KnowledgeStore, store, copies: list, blocked) -> bool:
    """The gate: ``copies`` are all retrievals of one original (the same bytes) in ``store``."""
    if not copies or copies[0].sha256 in blocked:
        return False
    try:
        for retrieval in copies:
            for operation in READ_OPERATIONS:
                store.check(retrieval, operation, authority=knowledge.authority)
    except StoreError:
        return False
    return True


def shown_copies(knowledge: KnowledgeStore, copies) -> list:
    """Of ``copies`` (copies of one original's bytes with ``store``, ``scope`` and ``retrieval``, e.g. the
    ``EarlierCopy`` of an import) those a person may be told of now: the gate passes for every copy of these
    bytes in their partition. What does not pass is not named (#207, Paket 6)."""
    if not copies:
        return []
    blocked = knowledge.ctx.blocked_among([copies[0].retrieval.sha256])   # by key (#198, 4.3)
    passes: dict[str, bool] = {}
    for copy in copies:
        if copy.scope not in passes:
            try:
                same = copy.store.list(authority=knowledge.authority, sha256=copy.retrieval.sha256)
            except StoreError:
                same = []
            passes[copy.scope] = visible(knowledge, copy.store, same, blocked)
    return [copy for copy in copies if passes[copy.scope]]


def _own(knowledge: KnowledgeStore) -> tuple[object, list, set[str]]:
    """(own store, its retrievals that pass the gate newest first, SHA-256 of the originals that do not)."""
    store = knowledge.ctx.originals()
    if not store.exists():
        return store, [], set()
    blocked = knowledge.blocked_originals()
    copies: dict[str, list] = {}
    for retrieval in store.list(authority=knowledge.authority):
        copies.setdefault(retrieval.sha256, []).append(retrieval)
    shown, hidden = [], set()
    for sha256, same in copies.items():
        if visible(knowledge, store, same, blocked):
            shown += same
        else:
            hidden.add(sha256)
    return store, sorted(shown, key=lambda r: (r.stored_at, r.retrieval_id), reverse=True), hidden


def originals(knowledge: KnowledgeStore) -> list[tuple[object, object]]:
    """(store, retrieval) of every original of this scope's own partition that passes the gate, newest first."""
    store, shown, _ = _own(knowledge)
    return [(store, retrieval) for retrieval in shown]


def original(knowledge: KnowledgeStore, retrieval_id: str) -> tuple[object, object]:
    """(store, retrieval) of one original in a partition this scope may read (its own or the public area), if
    it passes the gate; otherwise ``StoreError("not_found")``, the same for „not stored“, „another workspace“,
    „not permitted“ and „blocked“, so the answer tells nothing about what exists."""
    try:
        store, retrieval = knowledge.ctx.find_original(retrieval_id, authority=knowledge.authority)
        copies = store.list(authority=knowledge.authority, sha256=retrieval.sha256)
    except StoreError:
        raise StoreError("not_found", NOT_HERE) from None
    if not visible(knowledge, store, copies, knowledge.ctx.blocked_among([retrieval.sha256])):   # by key
        raise StoreError("not_found", NOT_HERE)
    return store, retrieval


def of_sha(knowledge: KnowledgeStore, sha256: str, blocked=None) -> tuple[object, object] | None:
    """(store, newest retrieval) of the original with these bytes in a partition this scope may read (its own
    first, then the public area), if it passes the gate there; None otherwise, whatever the reason. For lists
    that name originals by SHA-256 (the documents of a topic, C1.3)."""
    blocked = knowledge.ctx.blocked_among([sha256]) if blocked is None else blocked   # by key (#198, 4.3)
    for store in knowledge.ctx.readable():
        try:
            copies = store.list(authority=knowledge.authority, sha256=sha256) if store.exists() else []
        except StoreError:
            continue
        if visible(knowledge, store, copies, blocked):
            return store, max(copies, key=lambda r: (r.stored_at, r.retrieval_id))
    return None


def _gated(knowledge: KnowledgeStore, store) -> tuple[dict[str, object], set[str]]:
    """Of one partition: (per SHA-256 the newest retrieval of every original that passes the gate there,
    SHA-256 of the originals that do not). Decided with this scope's authority and its blocks."""
    if not store.exists():
        return {}, set()
    blocked = knowledge.blocked_originals()
    copies: dict[str, list] = {}
    for retrieval in store.list(authority=knowledge.authority):
        copies.setdefault(retrieval.sha256, []).append(retrieval)
    shown, hidden = {}, set()
    for sha256, same in copies.items():
        if visible(knowledge, store, same, blocked):
            shown[sha256] = max(same, key=lambda r: (r.stored_at, r.retrieval_id))
        else:
            hidden.add(sha256)
    return shown, hidden


def _hits(report: dict) -> dict[str, list[dict]]:
    found: dict[str, list[dict]] = {}
    for result in report["results"]:
        found.setdefault(result["source_sha256"], []).append(
            {"rank": result["rank"], "snippet": result["snippet"], "pages": result["pages"],
             "headings": result["headings"]})
    return found


def search(knowledge: KnowledgeStore, query: str, *, only=None, phrase: bool = False,
           limit: int = SEARCH_LIMIT) -> Found:
    """Full-text hits in this scope's own originals. ``only``: search in these originals (SHA-256) alone; the
    restriction is applied before ``limit``, so a filter or a single document's page searches what it names
    and is not crowded out by better passages elsewhere. Originals that do not pass the gate are no results.
    Showing excerpts needs the operator's permission to pass them on (``Operation.REFERENCE``), as every search
    does. Raises ``QueryError`` (a ``ValueError``) for a query that cannot be searched."""
    knowledge.authority.require(Operation.REFERENCE)
    _, shown, hidden = _own(knowledge)
    wanted = {retrieval.sha256 for retrieval in shown}
    if only is not None:
        wanted &= set(only)
    report = service.search(knowledge.ctx, query, authority=knowledge.authority, phrase=phrase, limit=limit,
                            own_only=True, only=wanted, excluded=frozenset(hidden))
    return Found(hits=_hits(report), more=len(report["results"]) >= limit,
                 incomplete=bool(report["coverage"]["scan_limit_reached"]))


def search_partitions(knowledge: KnowledgeStore, query: str, *, public: bool = False, phrase: bool = False,
                      limit: int = SEARCH_LIMIT, mode: str = "words", encoder=None) -> list[dict]:
    """Hits per partition this scope reads (the research view, C1.4): its own, and with ``public`` the public
    area a workspace reads. One search **per partition**, each restricted to the originals that pass the gate
    **in that partition**; a hit is the copy of the partition whose index it was found in and of no other:

    ``{"scope", "store", "retrieval", "sha256", "passages", "more", "incomplete"}``, the partitions in order,
    best first within each. ``retrieval`` is the newest copy of these bytes in that partition (every copy of
    the partition passed the gate), so the metadata and the address shown are those of the copy that was
    searched and permitted. Identical bytes in two partitions are two hits, or one, or none, each on its own.

    ``mode``: ``words``, ``semantic`` or ``hybrid`` (these need ``encoder`` and embedded indexes)."""
    knowledge.authority.require(Operation.REFERENCE)
    found = []
    for store in knowledge.ctx.readable()[:2 if public else 1]:
        shown, hidden = _gated(knowledge, store)
        if not shown:
            continue
        report = service.search(knowledge.ctx, query, authority=knowledge.authority, phrase=phrase, limit=limit,
                                partition=store.scope, only=set(shown), excluded=frozenset(hidden), mode=mode,
                                encoder=encoder)
        more = len(report["results"]) >= limit
        incomplete = bool(report["coverage"]["scan_limit_reached"])
        for sha256, passages in _hits(report).items():
            found.append({"scope": store.scope, "store": store, "retrieval": shown[sha256], "sha256": sha256,
                          "passages": passages, "more": more, "incomplete": incomplete})
    return found
