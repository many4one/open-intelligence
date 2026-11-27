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

**The shares are read last.** Content is read first; then the shares addressed to this workspace are read
again, and whatever is no longer shared then is cut from the answer: a revocation that comes while the answer
is put together leaves nothing of the claim in it (the error C1.4 had with releases).

A share that does not give content is still listed, with its state and without content: ``revoked``,
``changed`` (to be shared again) or ``unavailable``. That a share exists is something the sharing workspace
told this one; why a claim is unavailable is not said. A share that cannot be read at all (its workspace
unreadable or gone) is not listed.

Sharing is not searching and not publishing: a research release (C1.4) lets a person's view read, a share lets
one workspace use one claim, a publication is step F. None includes another.
"""

from __future__ import annotations

import sqlite3

from open_intelligence.cases.store import CaseError
from open_intelligence.core.foundation import Operation
from open_intelligence.data import sqlite_schema
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import PROTECTION_LEVELS, ScopeContext, ScopeError, read_protection
from open_intelligence.knowledge.store import UID_PATTERN, KnowledgeError, KnowledgeStore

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


def _content(ctx: ScopeContext, authority, workspace, row: dict, blocked_here) -> dict:
    """The state and, if active, the content of one share, read in the sharing workspace (read-only there)."""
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
    if set(found["sources"]) & blocked_here:
        return {"status": UNAVAILABLE}  # blocked in this workspace: the strictest rule holds (ADR-036)
    return {"status": ACTIVE, "claim": found["claim"], "evidence": found["evidence"],
            "protection": _strictest(own, source, row["source_protection"]), "_sources": set(found["sources"])}


def received(ctx: ScopeContext, authority) -> list[dict]:
    """Every share addressed to this workspace, oldest first per sharing workspace: ``share`` (its uid),
    ``status``, ``source`` (label of the sharing workspace), ``purpose``, who shared and when; and for an
    ``active`` one the ``claim`` (uid, uid of its evidence state, text, kind, rendering, checks), its
    ``evidence`` (quote, page, document name) and the ``protection`` level that goes with it. Showing quotes
    of another workspace's sources needs ``Operation.REFERENCE``."""
    authority.require(Operation.REFERENCE)
    if not ctx.is_private:
        return []
    blocked_here = ctx.blocked_originals()
    items = []
    for workspace, row in ctx.shares_received():
        item = _record(workspace, row)
        if item["status"] is None:
            try:
                item.update(_content(ctx, authority, workspace, row, blocked_here))
            except UNREADABLE:
                item["status"] = UNAVAILABLE
        items.append(item)
    return _settled(ctx, items)


def _settled(ctx: ScopeContext, items: list[dict]) -> list[dict]:
    """The last reading: the shares addressed to this workspace, the protection levels and this workspace's
    blocks, as they are now. A share that is gone is dropped; one that is revoked now, whose workspaces lost
    their protection level, or whose claim rests on an original this workspace blocked meanwhile, keeps no
    content. Nothing is read after this. (Whether the claim is usable in its own workspace was decided when
    its content was read, within this same call.)"""
    now = {row["uid"]: (workspace, row) for workspace, row in ctx.shares_received()}
    own, blocked_here = ctx.protection, ctx.blocked_originals()
    settled = []
    for item in items:
        if item["share"] not in now:
            continue
        workspace, row = now[item["share"]]
        sources = item.pop("_sources", set())
        if row["revoked_at"] is not None:
            item = {**_record(workspace, row)}
        elif item["status"] == ACTIVE and (
                own is None or read_protection(ctx.root / "workspaces" / workspace.workspace_id) is None
                or sources & blocked_here):
            item = {**_record(workspace, row), "status": UNAVAILABLE}
        settled.append(item)
    return settled


def get(ctx: ScopeContext, authority, share_uid: str) -> dict:
    """One share addressed to this workspace, as ``received`` gives it; ``KnowledgeError`` if there is none
    (the same for „never shared“, „shared with another workspace“ and „its workspace cannot be read“)."""
    if isinstance(share_uid, str) and UID_PATTERN.fullmatch(share_uid):
        for item in received(ctx, authority):
            if item["share"] == share_uid:
                return item
    raise KnowledgeError("no such share for this workspace")
