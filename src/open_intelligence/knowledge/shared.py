"""The claims other workspaces shared with this one (C2.1, ADR-076): a controlled live view, never a copy.

A workspace (for example the common private library, an ordinary private workspace) sees here the claims that
other workspaces shared with it, each bound to one evidence state and one purpose. Nothing is stored in this
workspace and nothing in the sharing one: every call reads the share and the claim where they are.

What every read checks, each time, for each share:

- the share itself, read from the sharing workspace: addressed to this workspace, not revoked;
- the evidence state: the claim still has the state that was shared;
- the claim, in the sharing workspace, with that workspace's own context: usable now (evidenced, decided, not
  superseded, text not hidden, the permissions of its sources as they are now, blocks there and in the public
  area);
- the protection levels: both workspaces have one now; the strictest of the sharing workspace's level now, its
  level when it shared and this workspace's level goes with the claim (``protection``);
- this workspace's own blocks: a claim that rests on an original blocked here is not shown here.

**The checks come last.** Content is read first. Then the sharing workspace is asked again whether the claim
may still be given out and gives the same, and the shares addressed to this workspace are read again
(``_settled``); nothing is read after that. Whatever is no longer shared, no longer usable or newly blocked
then is not in the answer: a revocation, a block or a new decision that comes while the answer is put together
leaves nothing of the claim in it (the error C1.4 had with releases).

A share that does not give content is still listed, with its state and without content: ``revoked``,
``changed`` (to be shared again) or ``unavailable``. That a share exists is something the sharing workspace
told this one; why a claim is unavailable is not said. A share that cannot be read at all (its workspace
unreadable or gone) is not listed.

Sharing is not searching and not publishing: a research release (C1.4) lets a person's view read, a share lets
one workspace use one claim, a publication is step F. None includes another.
"""

from __future__ import annotations

from contextvars import ContextVar
import sqlite3

from open_intelligence.cases.store import CaseError
from open_intelligence.core.foundation import Operation
from open_intelligence.data import shares as share_records, sqlite_schema
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import PROTECTION_LEVELS, ScopeContext, ScopeError, read_protection
from open_intelligence.knowledge.store import UID_PATTERN, KnowledgeError, KnowledgeStore, note_read

UNREADABLE = (StoreError, KnowledgeError, CaseError, ScopeError, sqlite_schema.Behind, sqlite3.Error, OSError)
ACTIVE, REVOKED, CHANGED, UNAVAILABLE = "active", "revoked", "changed", "unavailable"


def _strictest(*levels: str) -> str:
    return max(levels, key=PROTECTION_LEVELS.index)


def _record(workspace, row: dict) -> dict:
    """What is shown of a share whatever its state: who shared what for, when; never content."""
    return {"share": row["uid"], "status": REVOKED if row["revoked_at"] is not None else None,
            "source": workspace.label, "source_id": workspace.workspace_id, "purpose": row["purpose"],
            "shared_by": row["created_by"], "shared_at": row["created_at"], "revoked_at": row["revoked_at"],
            "revoked_by": row["revoked_by"], "claim": None, "evidence": [], "protection": None}


# The shares being read in this thread or task. A claim may rest on a share whose claim rests on a share …
# (ADR-077); a chain that comes back to a share it is already reading is no basis for anything: that share is
# unavailable (fail closed), and the reading ends.
_READING: ContextVar[frozenset] = ContextVar("shares_being_read", default=frozenset())


def _content(ctx: ScopeContext, authority, workspace, row: dict) -> dict:
    """The state and, if active, the content of one share, read in the sharing workspace (read-only there)."""
    if row["uid"] in _READING.get():
        return {"status": UNAVAILABLE}
    token = _READING.set(_READING.get() | {row["uid"]})
    try:
        return _read_content(ctx, authority, workspace, row)
    finally:
        _READING.reset(token)


def _read_content(ctx: ScopeContext, authority, workspace, row: dict) -> dict:
    own, source = ctx.protection, read_protection(ctx.root / "workspaces" / workspace.workspace_id)
    if own is None or source is None or row["source_protection"] not in PROTECTION_LEVELS:
        return {"status": UNAVAILABLE}  # nothing leaves a workspace without a protection level
    with sqlite_schema.reading_only():
        other = ScopeContext.workspace(ctx.root, workspace.workspace_id, rules=ctx.rules,
                                       public_providers=ctx.public_providers)
        found = KnowledgeStore(other, authority, read_only=True).shared_content(
            row["uid"], target=ctx.scope.split(":", 1)[1])
    if found["status"] != ACTIVE:
        return {"status": found["status"] if found["status"] in (REVOKED, CHANGED) else UNAVAILABLE}
    if ctx.blocked_among(found["sources"]):   # this workspace's blocks, read now and by key (#198, 4.3)
        return {"status": UNAVAILABLE}  # blocked in this workspace: the strictest rule holds (ADR-036)
    inherited = found.get("inherited_protection")
    if inherited is not None and inherited not in PROTECTION_LEVELS:
        return {"status": UNAVAILABLE}
    return {"status": ACTIVE, "claim": found["claim"], "evidence": found["evidence"],
            "protection": _strictest(own, source, row["source_protection"], *([inherited] if inherited else [])),
            "_sources": set(found["sources"]), "_inherited": inherited}


def received(ctx: ScopeContext, authority, only=None, *, purposes: bool = True) -> list[dict]:
    """Every share addressed to this workspace, oldest first per sharing workspace: ``share`` (its uid),
    ``status``, ``source`` (label of the sharing workspace), ``purpose``, who shared and when; and for an
    ``active`` one the ``claim`` (uid, uid of its evidence state, text, kind, rendering, checks), its
    ``evidence`` (quote, page, document name) and the ``protection`` level that goes with it. Showing quotes
    of another workspace's sources needs ``Operation.REFERENCE``. ``only``: just the shares with these uids
    (asked by their key, with the same checks). The purpose is given as it may be shown (``_shown_purposes``);
    ``purposes`` false: not asked (for a caller that uses only the uids)."""
    authority.require(Operation.REFERENCE)
    items = _view(ctx, authority, None if only is None else set(only))
    return _shown_purposes(ctx, authority, items) if purposes else items


def _shown_purposes(ctx: ScopeContext, authority, items: list[dict]) -> list[dict]:
    """``items`` with the purpose of a share ``[gesperrt]`` while it repeats wording hidden in the workspace that
    shared it or in this one, or while that cannot be checked now (Paket 9, owner decision 7: the purpose is a
    field typed beside the content; ``articles.field_obstacles``). Hidden wording is hidden everywhere (Paket 8),
    also when it was hidden after the share was made. Reads only, in each workspace by its own context, as
    ``_read_content`` does; nothing is recorded, the share itself is not changed, and what may be used is still
    decided by ``standing`` alone."""
    from open_intelligence.knowledge.articles import HIDDEN, Articles, field_obstacles   # it imports this module
    hidden: set[int] = set()
    by_workspace: dict = {}
    for index, item in enumerate(items):
        if isinstance(item.get("purpose"), str) and item["purpose"].strip():
            for workspace_id in (item["source_id"], None):      # where it was shared from, and here
                by_workspace.setdefault(workspace_id, []).append(index)
    for workspace_id, indexes in by_workspace.items():
        try:
            with sqlite_schema.reading_only():
                where = ctx if workspace_id is None else ScopeContext.workspace(
                    ctx.root, workspace_id, rules=ctx.rules, public_providers=ctx.public_providers)
                knowledge = KnowledgeStore(where, authority, read_only=True)
                texts = Articles(knowledge)._hidden_texts(record=False) \
                    if knowledge.path.is_file() and not knowledge.path.is_symlink() else None
                hidden |= {index for index in indexes
                           if field_obstacles({"it": items[index]["purpose"]}, texts, own=False)}
        except UNREADABLE:
            hidden |= set(indexes)      # cannot be checked now: not shown, never passed
    return [{**item, "purpose": HIDDEN} if index in hidden else item for index, item in enumerate(items)]


def _view(ctx: ScopeContext, authority, only=None) -> list[dict]:
    """The one reading behind ``received``, ``standing`` and ``wording``: every share addressed to this
    workspace (``only``: among these uids), each checked as the module says, the checks last."""
    if not ctx.is_private:
        return []
    note_read(ctx.root / "workspaces")      # an answer that rests on other workspaces
    ctx.blocked_among(())   # block data that cannot be read gives no view at all (fail closed), whatever is shared
    read = []
    for workspace, row in ctx.shares_received(only):   # ``only``: asked by the uids (#198, 4.3)
        if only is not None and row["uid"] not in only:
            continue
        found = {"status": REVOKED} if row["revoked_at"] is not None else None
        if found is None:
            try:
                found = _content(ctx, authority, workspace, row)
            except UNREADABLE:
                found = {"status": UNAVAILABLE}
        read.append((workspace, row, found))
    return _settled(ctx, authority, read, only)


def _settled(ctx: ScopeContext, authority, read: list[tuple], only=None) -> list[dict]:
    """The last checks, after which nothing is read. Content that was read is given out only if **all** of
    them still hold; otherwise the share is listed without content.

    1. **The sharing workspace, asked again** (``_content`` once more, with this workspace's blocks and both
       protection levels as they are now): the share still stands, the claim is still usable there (its
       evidence, the decisions on it, blocks there and in the public area, its sources' permissions), and what
       it gives is exactly what was read. A block, a rejecting decision, a successor or a deletion that came
       while the answer was put together is seen here.
    2. **The share records, read again** (``ScopeContext.shares_received``): a record that is gone is dropped;
       one that is revoked gives nothing; one that differs from the record the content was read under in
       anything the authorization rests on (``shares.AUTHORIZING``) gives nothing. What is shown of a share
       (purpose, who, when, the sharing workspace's name) is what this last reading says.
    3. **This workspace's blocks and both protection levels, read again** after the loop of 1: a claim that
       rests on an original blocked here meanwhile, or whose workspaces lost a level, gives nothing; the
       level that goes with a claim is the strictest of the levels as they are at this reading.

    The content is read twice per active share (once to have it, once in 1 to confirm it), never a third
    time: 2 and 3 read records, manifests and blocks only."""
    ctx.blocked_among(())   # as in ``_view``: unreadable block data raises here, it is not one share's state
    confirmed = []
    for workspace, row, found in read:
        if found["status"] == ACTIVE:
            try:
                again = _content(ctx, authority, workspace, row)
            except UNREADABLE:
                again = {"status": UNAVAILABLE}
            if again != found:
                found = {"status": again["status"] if again["status"] != ACTIVE else UNAVAILABLE}
        confirmed.append((workspace, row, found))
    # 2. and 3.: the final readings. They are cheap (records, two manifests per share, the blocks of this
    # workspace) and read no content; nothing is read after them.
    last = {record["uid"]: (workspace, record) for workspace, record in ctx.shares_received(only)}
    own = ctx.protection
    blocked_now = ctx.blocked_among({sha for _, _, found in confirmed if found["status"] == ACTIVE
                                     for sha in found["_sources"]})
    settled = []
    for workspace, row, found in confirmed:
        if row["uid"] not in last:
            continue
        workspace_now, record = last[row["uid"]]
        item = _record(workspace_now, record)
        if item["status"] is None:  # not revoked
            same = (workspace_now.workspace_id == workspace.workspace_id
                    and all(record[field] == row[field] for field in share_records.AUTHORIZING))
            source = read_protection(ctx.root / "workspaces" / workspace.workspace_id)
            if found["status"] == ACTIVE and (own is None or source is None or found["_sources"] & blocked_now):
                found = {"status": UNAVAILABLE}  # a level lost, or blocked here, while the checks ran
            if found["status"] == ACTIVE and same:
                item.update(status=ACTIVE, claim=found["claim"], evidence=found["evidence"],
                            protection=_strictest(own, source, record["source_protection"],
                                                  *([found["_inherited"]] if found["_inherited"] else [])))
            else:
                item["status"] = found["status"] if found["status"] in (CHANGED, UNAVAILABLE) and same \
                    else UNAVAILABLE
        settled.append(item)
    return settled


def standing(ctx: ScopeContext, authority, uids) -> dict[str, dict]:
    """Whether each of these shares may be used in this workspace **now**: per uid ``status`` (``active``,
    ``revoked``, ``changed``, ``unavailable``; ``unavailable`` also for a uid that is no share addressed to
    this workspace or cannot be read), and for an active one the uid of the shared evidence state
    (``state_uid``), the uid of the claim (``claim_uid``) and the protection level that goes with it.

    This is the **only** answer to „is this share usable“, for everything built on a share in this workspace
    (an article passage, a claim of its own, an approval, an export; C2.2, ADR-077). It is the same reading
    as ``received`` with the same checks in the same order, asked at every use; nothing of it is kept. It
    gives no text and no quote, so it needs no permission to pass excerpts on."""
    wanted = {uid for uid in uids if isinstance(uid, str) and UID_PATTERN.fullmatch(uid)}
    found = {uid: {"status": UNAVAILABLE, "state_uid": None, "claim_uid": None, "protection": None,
                   "source": None, "source_id": None, "known": False} for uid in uids}
    if not wanted:
        return found
    try:
        items = _view(ctx, authority, wanted)
    except UNREADABLE:  # the share records themselves cannot be read: nothing is usable (fail closed)
        return found
    for item in items:
        active = item["status"] == ACTIVE
        found[item["share"]] = {"status": item["status"], "known": True, "source": item["source"],
                                "source_id": item["source_id"],
                                "state_uid": item["claim"]["state_uid"] if active else None,
                                "claim_uid": item["claim"]["uid"] if active else None,
                                "protection": item["protection"] if active else None}
    return found


def wording(ctx: ScopeContext, authority, uids) -> list[tuple[str, str]]:
    """(uid, text) of what the active shares among ``uids`` say in their own words: the claim's text and its
    quotes. For one purpose only: refusing to **store** a passage that repeats them (``Articles``), so that
    nothing of another workspace's wording is copied into this one. Never given out."""
    wanted = {uid for uid in uids if isinstance(uid, str) and UID_PATTERN.fullmatch(uid)}
    texts = []
    for item in (_view(ctx, authority, wanted) if wanted else []):
        if item["status"] == ACTIVE:
            texts.append((item["share"], item["claim"]["text"] or ""))
            texts += [(item["share"], e["quote"]) for e in item["evidence"] if e.get("quote")]
    return texts


def get(ctx: ScopeContext, authority, share_uid: str) -> dict:
    """One share addressed to this workspace, as ``received`` gives it; ``KnowledgeError`` if there is none
    (the same for „never shared“, „shared with another workspace“ and „its workspace cannot be read“)."""
    if isinstance(share_uid, str) and UID_PATTERN.fullmatch(share_uid):
        for item in received(ctx, authority):
            if item["share"] == share_uid:
                return item
    raise KnowledgeError("no such share for this workspace")
