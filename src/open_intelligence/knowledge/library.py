"""The library of one scope (C1.2): the originals stored in it as a person may see them now, and the full-text
search in them.

One gate for every entry point (the Redaktion today, a command or a web API later): an original is in the
library only if

- it is stored in this scope's own partition (a workspace's library never lists another workspace; the public
  area has its own library), or, for a single page, in a partition this scope may read;
- the operator and its stored and current source rules permit reading, processing and keeping derived text
  now (the knowledge layer's ``READ_OPERATIONS``, checked for this very retrieval);
- none of its text versions is blocked or deleted here (``KnowledgeStore.blocked_originals``).

What does not pass is not listed, not counted, offers no filter value and is no search result: the search
passes the excluded originals to ``documents.service.search``, which leaves them out while ranking. Nothing
here writes; no model is called.
"""

from __future__ import annotations

from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import StoreError
from open_intelligence.documents import service
from open_intelligence.knowledge.store import READ_OPERATIONS, KnowledgeStore

NOT_HERE = "this original is not stored here or may not be read now"
SEARCH_LIMIT = 200  # passages a search evaluates, best first; more matching passages are not looked at


def _permitted(knowledge: KnowledgeStore, store, retrieval) -> bool:
    try:
        for operation in READ_OPERATIONS:
            store.check(retrieval, operation, authority=knowledge.authority)
    except StoreError:
        return False
    return True


def _own(knowledge: KnowledgeStore) -> tuple[object, list, set[str]]:
    """(own store, its retrievals that pass the gate newest first, SHA-256 of those that do not)."""
    store = knowledge.ctx.originals()
    if not store.exists():
        return store, [], set()
    blocked = knowledge.blocked_originals()
    visible, hidden = [], set(blocked)
    for retrieval in store.list(authority=knowledge.authority):
        if retrieval.sha256 not in blocked and _permitted(knowledge, store, retrieval):
            visible.append(retrieval)
        else:
            hidden.add(retrieval.sha256)
    # the same bytes stored twice: hidden if one of the copies is (a block names the bytes, not a retrieval)
    visible = [r for r in visible if r.sha256 not in hidden]
    return store, sorted(visible, key=lambda r: (r.stored_at, r.retrieval_id), reverse=True), hidden


def originals(knowledge: KnowledgeStore) -> list[tuple[object, object]]:
    """(store, retrieval) of every original of this scope's own partition that passes the gate, newest first."""
    store, visible, _ = _own(knowledge)
    return [(store, retrieval) for retrieval in visible]


def original(knowledge: KnowledgeStore, retrieval_id: str) -> tuple[object, object]:
    """(store, retrieval) of one original in a partition this scope may read (its own or the public area), if
    it passes the gate; otherwise ``StoreError("not_found")``, the same for „not stored“, „another workspace“,
    „not permitted“ and „blocked“, so the answer tells nothing about what exists."""
    try:
        store, retrieval = knowledge.ctx.find_original(retrieval_id, authority=knowledge.authority)
    except StoreError:
        raise StoreError("not_found", NOT_HERE) from None
    if retrieval.sha256 in knowledge.blocked_originals() or not _permitted(knowledge, store, retrieval):
        raise StoreError("not_found", NOT_HERE)
    return store, retrieval


def search(knowledge: KnowledgeStore, query: str, *, phrase: bool = False,
           limit: int = SEARCH_LIMIT) -> dict[str, list[dict]]:
    """Full-text hits in this scope's own originals, by SHA-256 of the original, best first: per hit the
    snippet, pages, headings and rank; at most ``limit`` passages in all. Showing excerpts needs the
    operator's permission to pass them on (``Operation.REFERENCE``), as every search does. Originals that
    do not pass the gate are no results. Raises ``QueryError`` (a ``ValueError``) for a query that cannot
    be searched."""
    knowledge.authority.require(Operation.REFERENCE)
    _, visible, hidden = _own(knowledge)
    shown = {retrieval.sha256 for retrieval in visible}
    report = service.search(knowledge.ctx, query, authority=knowledge.authority, phrase=phrase, limit=limit,
                            own_only=True, excluded=frozenset(hidden))
    hits: dict[str, list[dict]] = {}
    for result in report["results"]:
        if result["source_sha256"] in shown:  # an index entry whose original is gone is no result either
            hits.setdefault(result["source_sha256"], []).append(
                {"rank": result["rank"], "snippet": result["snippet"], "pages": result["pages"],
                 "headings": result["headings"]})
    return hits
