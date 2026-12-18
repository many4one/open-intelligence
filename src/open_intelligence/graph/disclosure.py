"""Whether data derived from originals may be taken in, shown or exported by the graph (``show``, ``export-ftm``,
``import``, ``import-analysis``): one place, so every entry point asks the same questions.

Blocks of the knowledge layer (``ScopeContext.blocked_among``, here and, for a workspace, in the public area): a
blocked original is neither taken in nor disclosed. A refusal never names it, not even by digest or by part of it
(owner decision 6 of the simplification plan, 18.12.2026): only how many contributing originals are blocked, and
the command that removes what the graph took from them. A search whose matches all rest on blocked originals
answers as one that matches nothing, and so does a name given only by a blocked original (``matches``). Block data
that cannot be read raises (fail closed).

Disclosure is checked per contributing original, for every recorded capture of it, with the original store's
existing permission check: the operator authority must permit READ and REFERENCE, and both the restrictions stored
with the original and the current trusted restrictions of its provider must permit them for the operator's purpose.
"""

from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import ScopeContext
from open_intelligence.graph.store import EntityStore

DISCLOSE = (Operation.READ, Operation.REFERENCE)
# Said instead of a name: the person who blocked the text version knows the original, nobody else is told.
REVOKE_HINT = ("to show or export the rest, remove what the graph took from it with 'graph revoke-source' and the "
               "SHA-256 of the original whose text version was blocked")


def refuse_blocked(ctx: ScopeContext, sha256: str) -> None:
    """Refuse to take in an original blocked in the knowledge layer (it is not named)."""
    if ctx.original_blocked(sha256):
        raise StoreError("blocked", "the original is blocked in the knowledge layer; nothing of it is taken in")


def matches(ctx: ScopeContext, entities: list[dict], matched: dict) -> list[dict]:
    """The entities a search found that it may name as matches. ``matched`` (``EntityStore.find_matched``) says per
    entity what its match rests on: the originals of the matched name statements, or None for a match by entity id
    or identifier, which rests on the entity's own assertions. An entity stays a match only if one of these
    originals is not blocked here (one without assertions, matched by its id, rests on nothing blocked). So a name
    that only a blocked original gives matches nothing, even where other originals say other things about the
    entity, and a search whose matches all rest on blocked originals answers exactly as one that matches nothing
    (owner decision 6 of 18.12.2026, #207 Paket 8): nothing says that something blocked matched. One question to the
    block data for all of them; block data that cannot be read raises (fail closed). The rest is asked by
    ``problems`` as before."""
    def basis(entity):
        found = matched[entity["entity_id"]]
        return {a["source"]["sha256"] for a in entity["assertions"]} if found is None else set(found)
    bases = {entity["entity_id"]: basis(entity) for entity in entities}
    sources = set().union(*bases.values()) if bases else set()
    blocked = ctx.blocked_among(sources) if sources else frozenset()
    if not blocked:
        return entities
    return [entity for entity in entities
            if (matched[entity["entity_id"]] is None and not entity["assertions"])
            or bases[entity["entity_id"]] - blocked]


def search(ctx: ScopeContext, store: EntityStore, text: str) -> list[dict]:
    """The entities ``graph show`` names for ``text``: ``EntityStore.find`` without the matches ``matches`` leaves
    out."""
    matched = store.find_matched(text)
    return matches(ctx, [store.entity(i) for i in sorted(matched)], matched)


def shown_sources(store: EntityStore, entities: list[dict]) -> set[str]:
    """The originals everything ``graph show`` prints about these entities rests on: their assertions, those of
    their relationships and name candidates, and the originals that name each relationship's endpoints (the
    names printed beside a relationship)."""
    shas, endpoints = set(), set()
    for entity in entities:
        shas.update(a["source"]["sha256"] for a in entity["assertions"])
        for relationship in entity["relationships"]:
            shas.update(a["source"]["sha256"] for a in relationship["assertions"])
            endpoints.update((relationship["source"], relationship["target"]))
        shas.update(a["source"]["sha256"] for c in entity["name_candidates"]
                    for a in store.entity(c["entity_id"])["assertions"])
    return shas | store.name_sources(endpoints)


def problems(store: EntityStore, ctx: ScopeContext, authority, shas) -> list[str]:
    """Reasons why data derived from these originals may not be shown or exported (empty = permitted).
    Every capture of every original must be readable in this scope and permit disclosure."""
    known = {row[0]: row for row in store.dump()["sources"]}
    blocked = ctx.blocked_among(shas)       # by key, once; block data that cannot be read raises (fail closed)
    found = []
    if blocked:                             # not named: no digest, provider, record name or quote
        found.append(f"{len(blocked)} contributing original(s) blocked in the knowledge layer; {REVOKE_HINT}")
    for sha in sorted(set(shas) - blocked):
        row = known.get(sha)
        label = f"{row[2]} {row[4]} (sha256 {sha[:16]}...)" if row else f"sha256 {sha[:16]}..."
        captures = store.captures(sha) if row else []
        if not captures:
            found.append(f"{label}: source not recorded in the entity store")
            continue
        for retrieval_id, _ in captures:
            try:
                if not isinstance(retrieval_id, str) or len(retrieval_id) != 32:
                    raise StoreError("not_found", "invalid capture reference")
                holder, retrieval = ctx.find_original(retrieval_id, authority=authority)
                if retrieval.retrieval_id != retrieval_id or retrieval.sha256 != sha:
                    raise StoreError("not_found", "retrieval does not hold this original")
                for operation in DISCLOSE:
                    holder.check(retrieval, operation, authority=authority, configured=True)
            except StoreError as error:
                hint = {"not_found": "; the original is not stored in a scope readable here - run "
                                     "'graph revoke-source' if it was deleted",
                        "missing_store": "; the original is not stored here - run 'graph revoke-source'",
                        "unclassified": "; classify it with 'originals classify-public'"}.get(error.code, "")
                found.append(f"{label}: {error}{hint}")
    return found
