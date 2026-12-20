"""The personal research view over several scopes (C1.4, docs/c1-plan.md §6): search in the originals and in the
usable claims of this scope, of the public area and, with a valid research release, of the other workspaces the
release names.

Rules, for every entry point (the Redaktion and the command line are adapters):

- **Without a valid release, no other workspace.** The releases are asked anew at every search
  (``ResearchReleases.valid_for``): for this person, naming this workspace, not revoked, not expired. A
  workspace no release names is not searched, not counted and not mentioned. They are asked **again
  immediately before anything is given out** (``_still_valid``): what a release permitted when the search
  began but no longer permits when it ends is not in the answer.
- **Each scope is asked with its own context and its own checks.** A workspace's originals are searched
  through its own library gate (``library.search``: its blocks and those of the public area, every copy's
  source rules), its claims through its own knowledge store (``usable_claims``: evidenced, decided, not
  superseded, text not hidden, permissions as they are now). Nothing is merged before these checks.
- **What a scope does not show now is nowhere:** no hit, no count, no facet, no topic, no snippet, title or
  metadata.
- **Reading only.** In another scope nothing is stored, created or migrated: its knowledge store is opened
  read-only (``KnowledgeStore(read_only=True)``), no schema is brought up to date
  (``sqlite_schema.reading_only``), its claim index is used as it is and never rebuilt from here. Nothing is
  copied into this scope either: results exist for the answer only.
- A scope that cannot be read now (a store behind its schema, damaged, unreadable) is reported as such, by
  the label the release names, and contributes nothing.

Not here: taking knowledge over into another workspace (C2) and publishing (step F).
"""

from __future__ import annotations

from dataclasses import dataclass, field
import sqlite3

from open_intelligence.cases.store import CaseError, CaseStore
from open_intelligence.core.foundation import Operation
from open_intelligence.data import sqlite_schema
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.releases import ResearchReleases
from open_intelligence.data.scope import PUBLIC, ScopeContext, ScopeError
from open_intelligence.documents.index import QueryError, fts_query
from open_intelligence.knowledge import library
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore

DOCUMENT_LIMIT = 50   # passages evaluated per scope
CLAIM_LIMIT = 200     # claims shown per scope
# Said with a scope that has more usable claims than it shows (Paket 13, wert-listen-1), in the words of the search in
# documents. Only usable claims lead to it: a search ends no earlier, so it says nothing of claims not shown.
MORE = "weitere Treffer möglich; die Suche enger fassen"
UNREADABLE = (StoreError, KnowledgeError, CaseError, ScopeError, sqlite_schema.Behind, sqlite3.Error, OSError)
# kept apart for whoever shows a result: which of the three kinds of scope a part is
OWN, PUBLIC_AREA, RELEASED = "own", "public", "released"


@dataclass
class Part:
    """One searched scope: this one, the public area, or a workspace a release names."""
    kind: str                       # OWN, PUBLIC_AREA or RELEASED
    label: str
    ctx: ScopeContext = field(repr=False)
    releases: list = field(default_factory=list)   # the releases that name it (RELEASED)
    problem: str = ""               # why it contributed nothing (a safe message)
    notes: list[str] = field(default_factory=list)

    @property
    def key(self) -> str:
        return self.ctx.scope


def parts(ctx: ScopeContext, *, person: str, now=None) -> list[Part]:
    """The scopes the research view of ``person``, opened in ``ctx``, searches now: ``ctx`` itself, the public
    area if ``ctx`` is a workspace, and the other workspaces of every valid release that names ``ctx``."""
    found = [Part(OWN, ctx.label, ctx)]
    if not ctx.is_private:
        return found
    found.append(Part(PUBLIC_AREA, "öffentlicher Bereich",
                      ScopeContext.public(ctx.root, rules=ctx.rules, public_providers=ctx.public_providers)))
    released: dict[str, Part] = {}
    workspace_id = ctx.scope.split(":", 1)[1]
    for release, others in ResearchReleases(ctx.root).valid_for(workspace_id, person, now=now):
        for workspace in others:
            part = released.get(workspace.workspace_id)
            if part is None:
                try:
                    other = ScopeContext.workspace(ctx.root, workspace.workspace_id, rules=ctx.rules,
                                                   public_providers=ctx.public_providers)
                except ScopeError:
                    continue
                part = released[workspace.workspace_id] = Part(RELEASED, workspace.label, other)
            part.releases.append(release)
    return found + sorted(released.values(), key=lambda p: p.label)


def _knowledge(part: Part, authority, gain_text: bool = True) -> KnowledgeStore:
    """The knowledge store of a part: read and write for the own scope (its own derived data may be brought up
    to date), read-only for every other. ``gain_text``: whether the store of the own scope may gain the text of
    an original that has no stored text version (``KnowledgeStore``; the Redaktion says no); a store that is
    only read never does."""
    return KnowledgeStore(part.ctx, authority, read_only=part.kind != OWN, gain_text=gain_text)


def _title(retrieval) -> str:
    meta = retrieval.metadata or {}
    return str(meta.get("title") or meta.get("original_filename") or retrieval.record_id)


def _cases_by_retrieval(ctx: ScopeContext) -> dict[str, list[dict]]:
    """Per stored copy (retrieval id) the cases of this scope it is a member of (name and title)."""
    store = CaseStore(ctx)
    found: dict[str, list[dict]] = {}
    if not store.path.exists():
        return found
    for case in store.list():
        for member in store.members(case["name"]):
            cases = found.setdefault(member.retrieval_id, [])
            if all(c["name"] != case["name"] for c in cases):
                cases.append({"name": case["name"], "title": case["title"]})
    return found


def documents(ctx: ScopeContext, authority, query: str, *, person: str, mode: str = "words",
              phrase: bool = False, encoder=None, limit: int = DOCUMENT_LIMIT, now=None) -> dict:
    """Hits in the originals of every scope of the view (``parts``), per scope best first. Per hit: scope,
    title, provider, date, the cases of its scope it belongs to, and its passages (snippet, pages). The public
    area is searched once, from this scope (its gate: this scope's blocks apply there too).

    Raises ``QueryError`` (a ``ValueError``) for a query that cannot be searched."""
    authority.require(Operation.REFERENCE)  # excerpts of sources are passed on to the person
    fts_query(query, phrase=phrase)  # an unusable query is an error of the request, not of a scope
    searched = parts(ctx, person=person, now=now)
    blocked_here = ctx.blocked_originals()
    results = []
    for part in searched:
        if part.kind == PUBLIC_AREA:
            continue  # searched with this scope, below its gate
        try:
            with sqlite_schema.reading_only() if part.kind != OWN else _nothing():
                knowledge = _knowledge(part, authority)
                # One search per partition, each below its own gate (``library.search_partitions``): a hit is
                # the copy of the partition it was found in, with that copy's metadata and address.
                found = library.search_partitions(knowledge, query, public=part.kind == OWN, phrase=phrase,
                                                  limit=limit, mode=mode, encoder=encoder)
                cases = _cases_by_retrieval(part.ctx)
                hits = []
                for hit in found:
                    # blocked in the scope the view is opened in (the strictest rule holds for what is
                    # combined, ADR-036): no result
                    if hit["sha256"] in blocked_here:
                        continue
                    retrieval = hit["retrieval"]
                    public = hit["scope"] == PUBLIC and part.ctx.is_private
                    copies = {c.retrieval_id for c in hit["store"].list(authority=authority, sha256=hit["sha256"])}
                    member_of = [case for rid in sorted(copies) for case in cases.get(rid, [])]
                    hits.append({"scope": PUBLIC_AREA if public else part.kind, "scope_key": hit["scope"],
                                 "scope_label": "öffentlicher Bereich" if public else part.label,
                                 "sha256": hit["sha256"], "title": _title(retrieval),
                                 "provider": retrieval.provider,
                                 "date": str((retrieval.metadata or {}).get("date") or ""),
                                 # an address of this Redaktion only for what this scope itself may open
                                 "retrieval_id": retrieval.retrieval_id if part.kind == OWN else None,
                                 "cases": [c for n, c in enumerate(member_of) if c not in member_of[:n]],
                                 "passages": [{"snippet": p["snippet"], "pages": p["pages"]}
                                              for p in hit["passages"]]})
                if any(hit["more"] or hit["incomplete"] for hit in found):
                    part.notes.append(MORE)
        except UNREADABLE:
            part.problem = "kann gerade nicht gelesen werden"
            continue
        results += hits
    searched, results = _still_valid(ctx, searched, results, person=person, now=now)
    return {"kind": "documents", "query": query, "mode": mode, "results": results,
            "parts": _report(searched, results), "facets": _facets("documents", results)}


def _still_valid(ctx: ScopeContext, searched: list[Part], results: list[dict], *, person: str,
                 now=None) -> tuple[list[Part], list[dict]]:
    """Asked immediately before anything of a search is given out: the releases, read anew. A workspace that no
    valid release names any more (revoked, expired, unreadable, the workspace without a protection level) is
    taken out, with every result it gave; it is then not counted and not named, as if it had never been
    searched. A workspace another valid release still names stays, under the releases that hold now. So a
    release that ends while a search runs gives nothing of that search."""
    valid = {part.key: part for part in parts(ctx, person=person, now=now)}
    kept = []
    for part in searched:
        if part.kind == RELEASED:
            if part.key not in valid:
                continue
            part.releases = valid[part.key].releases
        kept.append(part)
    keys = {part.key for part in kept}
    return kept, [result for result in results if result["scope_key"] in keys]


def _usable(knowledge: KnowledgeStore, part: Part, ids: list[int], blocked_here) -> list[dict]:
    """The claims among ``ids`` that are usable in their scope now and may be shown in this view. A claim of
    another scope that rests on an original blocked in the scope the view is opened in is none (the strictest
    rule holds for what is combined, ADR-036)."""
    return [claim for claim in knowledge.usable_claims(ids)
            if part.kind == OWN or not knowledge.claim_sources(claim["id"]) & blocked_here]


def _walk(knowledge: KnowledgeStore, part: Part, candidates: list[int], blocked_here, want: int, *,
          tell_more: bool = True) -> tuple[list[dict], bool]:
    """The first ``want`` claims among ``candidates`` (in their order) that ``_usable`` lets through, and whether
    there are more (Paket 13, wert-listen-1). With ``tell_more`` the walk goes on until a usable claim beyond
    ``want`` is found or the candidates end, so ``more`` is true only if a further claim **would be shown**: never
    because of claims that are not usable (no count and no hint of them, docs/c1-plan.md §6). Judged in portions of
    what is still needed, at most ``CLAIM_LIMIT``; a portion without a usable claim doubles the next one. There is
    no other limit: the walk ends only at the candidates' end, so a topic the view lists is always found
    (``topics``)."""
    goal = want + 1 if tell_more else want
    found, judged, step = [], 0, 1
    while judged < len(candidates) and len(found) < goal:
        size = min(CLAIM_LIMIT, max(goal - len(found), step))
        portion = candidates[judged:judged + size]
        judged += len(portion)
        usable = _usable(knowledge, part, portion, blocked_here)
        found += usable
        step = 1 if usable else min(2 * size, CLAIM_LIMIT)
    return found[:want], len(found) > want


def _topics(ctx: ScopeContext, authority, searched: list[Part], gain_text: bool = True) -> list[dict]:
    """Per scope of ``searched`` the topics that have at least one claim the search would show now
    (``_usable``): identity, title and the scope they were read in (``scope_key``). Not yet checked against
    the releases as they are at the end; whoever gives them out does that (``topics``, ``view``)."""
    blocked_here = ctx.blocked_originals()
    found = []
    for part in searched:
        try:
            with sqlite_schema.reading_only() if part.kind != OWN else _nothing():
                knowledge = _knowledge(part, authority, gain_text)
                if not knowledge.path.is_file():
                    continue
                listed = []
                for entry in knowledge.entries():
                    if entry["kind"] != "thema" or entry["hidden"]:
                        continue
                    # the same walk as the search, ending at the first claim it would show
                    if _walk(knowledge, part, _claims_of_topic(knowledge, entry["identity"]), blocked_here, 1,
                             tell_more=False)[0]:
                        listed.append({"identity": entry["identity"], "title": entry["title"],
                                       "scope_key": part.key})
        except UNREADABLE:
            continue
        found += listed
    return found


def _merged(listed: list[dict]) -> list[dict]:
    merged: dict[str, dict] = {}
    for topic in listed:
        merged.setdefault(topic["identity"], {"identity": topic["identity"], "title": topic["title"]})
    return sorted(merged.values(), key=lambda t: (t["title"].lower(), t["identity"]))


def topics(ctx: ScopeContext, authority, *, person: str, now=None, gain_text: bool = True) -> list[dict]:
    """The topics the view offers for the search in claims, one per identity (``thema:<name>``): the same
    topic in several scopes is one topic here. A topic is listed only if, in a scope of the view, it has at
    least one claim that the search would show now (``_usable``). A topic whose claims are all unchecked,
    rejected, blocked or resting on a source that is no longer permitted is not named, nor one that only has
    documents or cases: what a scope does not show contributes to no topic (docs/c1-plan.md §6), and choosing
    a listed topic always finds something."""
    searched = parts(ctx, person=person, now=now)
    _, found = _still_valid(ctx, searched, _topics(ctx, authority, searched, gain_text), person=person, now=now)
    return _merged(found)


def view(ctx: ScopeContext, authority, *, person: str, what: str | None = None, query: str = "",
         topic: str = "", mode: str = "words", phrase: bool = False, encoder=None, now=None,
         gain_text: bool = True) -> dict:
    """Everything one answer of the research view shows, on **one last reading of the releases**:

    - ``report``: the search (``documents`` for ``what == "documents"`` with a query, ``claims`` for
      ``what == "claims"`` with a query or a topic), or None;
    - ``topics``: the topics offered for the search in claims;
    - ``released``: the other workspaces the view may read now, each with the releases that name it
      (``Part``).

    The search and the topic list are read first; the releases are read **last**, and everything is then cut
    to what that reading names: results, their numbers and facets, the list of searched scopes, the topics.
    Nothing is read after it. So an answer never holds the results of a search that was checked a moment
    earlier next to a list of releases read a moment later: a release that ended while the answer was put
    together has left nothing in it. For every entry point that shows more than one of the three.

    ``gain_text``: whether the check of a claim of the **own** scope may gain the text of an original that has
    no stored text version (``KnowledgeStore``; false for the Redaktion, K3a #198 4.9). No other scope's ever is."""
    report = None
    if what == "documents" and (query or "").strip():
        report = documents(ctx, authority, query, person=person, mode=mode, phrase=phrase, encoder=encoder, now=now)
    elif what == "claims" and ((query or "").strip() or (topic or "").strip()):
        report = claims(ctx, authority, query, person=person, topic=topic, now=now, gain_text=gain_text)
    listed = _topics(ctx, authority, parts(ctx, person=person, now=now), gain_text)
    final = parts(ctx, person=person, now=now)  # the last reading; nothing below reads anything
    keys = {part.key for part in final}
    if report is not None:
        report = _cut(report, final)
    return {"report": report, "topics": _merged([t for t in listed if t["scope_key"] in keys]),
            "released": [part for part in final if part.kind == RELEASED]}


def _cut(report: dict, final: list[Part]) -> dict:
    """A finished report, cut to the scopes ``final`` names: results, facets and the list of searched scopes
    (with the releases that hold now)."""
    by_key = {part.key: part for part in final}
    results = [result for result in report["results"] if result["scope_key"] in by_key]
    searched = []
    for entry in report["parts"]:
        part = by_key.get(entry["key"])
        if part is None:
            continue
        searched.append({**entry, "results": sum(1 for r in results if r["scope_key"] == entry["key"]),
                         "releases": _release_lines(part)})
    return {**report, "results": results, "parts": searched, "facets": _facets(report["kind"], results)}


def _claims_of_topic(knowledge: KnowledgeStore, identity: str) -> list[int]:
    try:
        entry = knowledge.entry(identity)
    except KnowledgeError:
        return []
    if entry["hidden"] or entry["kind"] != "thema":
        return []
    return [int(link["from_id"]) for link in knowledge.links("entry", str(entry["id"]))
            if link["from_kind"] == "claim" and link["relation"] == "concerns"]


def _evidence(knowledge: KnowledgeStore, claim_id: int) -> list[dict]:
    """The active evidence of a claim that may be shown: quote, page and the document's name, or the finding
    of a Verlauf."""
    found = []
    for item in knowledge.evidence_view(claim_id, context_chars=0):
        if not item["active"] or item["hidden"]:
            continue
        if item["kind"] == "quote" and item["quote"] is not None:
            found.append({"kind": "quote", "direction": item["direction"], "quote": item["quote"],
                          "page": item["page"], "title": item.get("title") or "",
                          "status": item["quote_status"]})
        elif item["kind"] == "history" and item.get("ref") and item["ref"]["snapshot"] is not None:
            found.append({"kind": "history", "direction": item["direction"], "quote": None, "page": None,
                          "title": item.get("title") or "", "status": "history"})
    return found


def claims(ctx: ScopeContext, authority, query: str = "", *, person: str, topic: str = "",
           limit: int = CLAIM_LIMIT, now=None, gain_text: bool = True) -> dict:
    """Usable claims of every scope of the view that match ``query`` (through each scope's claim index) and,
    with ``topic`` (an identity ``thema:<name>``), are assigned to that topic in their scope. At least one of
    the two is needed. Per hit: scope, case, text, kind, the checks (``status``), the evidence with its place,
    and the topics it is assigned to.

    Every candidate is checked in its own scope now (``KnowledgeStore.usable_claims``); the index only
    proposes. The topic is applied before any limit, and the candidates are checked in their order until one
    usable claim more than ``limit`` is found or they end (``_walk``): at most ``limit`` hits per scope, and if more
    would be shown, that scope carries the sentence ``MORE``. Claims that are not usable never lead to it. This
    scope's own index is brought up to date first; another scope's index is used as it is, and a missing or
    outdated one is reported (``parts``).

    Raises ``QueryError`` (a ``ValueError``) for a query that cannot be searched."""
    authority.require(Operation.REFERENCE)  # claims come with the quotes they rest on
    query, topic = (query or "").strip(), (topic or "").strip()
    if not query and not topic:
        raise QueryError("a search in claims needs words or a topic")
    expression = fts_query(query) if query else None
    searched = parts(ctx, person=person, now=now)
    blocked_here = ctx.blocked_originals()
    results = []
    for part in searched:
        try:
            with sqlite_schema.reading_only() if part.kind != OWN else _nothing():
                knowledge = _knowledge(part, authority, gain_text)
                if not knowledge.path.is_file():
                    continue  # no knowledge in this scope: nothing to find, nothing to report
                ids = None
                if expression is not None:
                    state = knowledge.claim_index_state()
                    if part.kind == OWN and not state["current"]:
                        knowledge.rebuild_claim_index()
                        state = knowledge.claim_index_state()
                    if not state["built"]:
                        part.notes.append("kein Aussagenindex; in diesem Bereich aufbauen "
                                          "(knowledge claim-index)")
                        continue
                    if not state["current"]:
                        part.notes.append(f"Aussagenindex vom {state['meta'].get('built_at', '')[:10]} ist nicht "
                                          "aktuell; neuere Aussagen fehlen, bis er dort neu aufgebaut wird")
                    ids = part.ctx.claim_index().search(expression, -1)   # every candidate; judged in ``_walk``
                if topic:   # before any limit: a claim of the topic ranked low is still a candidate
                    of_topic = _claims_of_topic(knowledge, topic)
                    assigned = set(of_topic)
                    ids = of_topic if ids is None else [i for i in ids if i in assigned]
                shown, more = _walk(knowledge, part, list(dict.fromkeys(ids)), blocked_here, limit)
                if more:
                    part.notes.append(MORE)
                cases = {c["name"]: c["title"] for c in CaseStore(part.ctx).list()} \
                    if CaseStore(part.ctx).path.exists() else {}
                hits = []
                for claim in shown:
                    status = claim["status"]
                    hits.append({
                        "scope": part.kind, "scope_key": part.key, "scope_label": part.label,
                        "claim": claim["id"] if part.kind == OWN else None, "number": claim["id"],
                        "text": claim["text"], "kind": status["effective_kind"],
                        "case": claim["case_name"], "case_title": cases.get(claim["case_name"], ""),
                        "status": {k: status[k] for k in ("support", "corroboration", "quote", "finding",
                                                          "wording", "decided_by_wording")},
                        "evidence": _evidence(knowledge, claim["id"]),
                        "topics": [{"identity": t["entry"]["identity"], "title": t["entry"]["title"]}
                                   for t in knowledge.topics_of("claim", str(claim["id"]))]})
        except UNREADABLE:
            part.problem = "kann gerade nicht gelesen werden"
            continue
        results += hits
    searched, results = _still_valid(ctx, searched, results, person=person, now=now)
    return {"kind": "claims", "query": query, "topic": topic, "results": results,
            "parts": _report(searched, results), "facets": _facets("claims", results)}


class _nothing:
    def __enter__(self):
        return None

    def __exit__(self, *error):
        return False


def _count(results: list[dict], values) -> list[dict]:
    """How many shown results carry each value, most first. Counted from what is shown, never from an index."""
    counts: dict[str, int] = {}
    for result in results:
        for value in dict.fromkeys(values(result)):
            counts[value] = counts.get(value, 0) + 1
    return [{"value": value, "count": count} for value, count in sorted(counts.items(), key=lambda i: (-i[1], i[0]))]


def _facets(kind: str, results: list[dict]) -> dict:
    """The facets of a report of this kind, counted from the results it shows."""
    facets = {"scope": _count(results, lambda r: [r["scope_label"]])}
    if kind == "claims":
        facets["case"] = _count(results, lambda r: [f"{r['scope_label']}: {r['case_title'] or r['case']}"]
                                if r["case"] else [])
        facets["topic"] = _count(results, lambda r: [t["title"] for t in r["topics"]])
    return facets


def _release_lines(part: Part) -> list[dict]:
    return [{"release_id": r.release_id, "purpose": r.purpose, "valid_until": r.valid_until} for r in part.releases]


def _report(searched: list[Part], results: list[dict]) -> list[dict]:
    """What was searched, for the page: every scope of the view by its label, how many results it gave, and
    what limits them. A scope outside the view is not in this list."""
    return [{"kind": part.kind, "key": part.key, "label": part.label, "problem": part.problem,
             "notes": part.notes, "results": sum(1 for r in results if r["scope_key"] == part.key),
             "releases": _release_lines(part)} for part in searched]
