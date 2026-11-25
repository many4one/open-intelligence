"""Deleting a stored original together with everything derived from it, in every scope that could use it.

``delete_original`` removes one retrieval from the original store and then ``purge_derived`` cleans each
**affected scope**: the scope the original was stored in and, for an original of the public area, every
workspace (workspaces read the public area). In each affected scope it cleans every store that keeps
content derived from the original (ADR-040/061, docs/c1-plan.md „Rechtlich erforderliche Löschung“):

- the document index: the retrieval's capture, and the document with its chunks once no capture is left;
- the knowledge layer: text versions and history references resting on the original are blocked and
  deleted (text files, quotes, snapshots, review notes that may quote them; a tombstone stays); every
  repetition of a deleted quote in claims, articles, comments, notes and export records is erased, and a
  verbatim claim resting on it is deleted with its source reference (``KnowledgeStore.block``);
- the entity store: the retrieval's capture, and every assertion derived from the original;
- stored reports and analysis results that used it.

Content is kept only where the same bytes are still stored as another retrieval that **backs** it: in the
scope's own partition (for a workspace's deletion only there, never by a public copy), or for an original
of the public area also another public retrieval; and that copy must permit reading, processing and keeping
it under its stored and current rules. Otherwise every derived item is deleted, whatever another copy
elsewhere permits. The result says per scope whether a copy backs it.

Before the original is deleted, a **journal entry** (``<store>/deletions/<retrieval id>.json``: retrieval id,
SHA-256, scope, time, actor; no content) is written, and it is removed only once every affected scope is
cleaned. A deletion that stops halfway (an error, or the process ends) therefore stays pending, and
``purge_pending`` (``originals purge-derived --confirm``) finishes it, also after a restart.

Every store is tried, and every failure is reported, never swallowed: ``errors`` lists
what could not be cleaned (unreadable store, invalid workspace folder), and the command line ends with a
failure code then. ``purge_derived`` can be run again for the same original; a second run changes nothing
that was already cleaned.

Three levels are kept apart: the logical deletion of the original (``OriginalStore.delete``), the cleanup of
derived content (this module), and physical destruction, which goes no further than SQLite ``secure_delete``
in the database files. Not reached (stated in every result, ``NOT_COVERED``): what was written outside the
store, copies outside the database files, and content already sent to an external model provider.

A write that runs while the original is deleted (indexing, a quote, a graph import, a report, an analysis)
checks after it has written and removes what it wrote, so a cleanup that ran in between is not undone.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3

from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import ScopeContext, WorkspaceRegistry

NOT_COVERED = ("exported folders, case packages, compare pages and report exports written outside the store "
               "(they are not under its control)",
               "copies outside the database files: backups, Time Machine, file-system and SSD remnants",
               "content already sent to an external model provider (it cannot be recalled)")
PURGE_OPERATIONS = (Operation.READ, Operation.PROCESS, Operation.PERSIST, Operation.DELETE)


@dataclass
class ScopeCleanup:
    """What was cleaned in one affected scope, what was kept and why, and what failed."""
    scope: str
    still_stored: bool = False          # another permitted copy of the same bytes backs the content here
    case_members: list = field(default_factory=list)  # cases naming the original: kept as case metadata
    document_index: dict = field(default_factory=dict)
    knowledge: list = field(default_factory=list)
    graph: dict = field(default_factory=dict)
    reports: list = field(default_factory=list)
    analyses: list = field(default_factory=list)
    errors: list = field(default_factory=list)

    def as_dict(self) -> dict:
        return dict(self.__dict__)


@dataclass
class Deletion:
    retrieval_id: str
    sha256: str
    bytes_removed: bool | None          # None: purge only (the original was deleted before)
    scopes: list = field(default_factory=list)
    errors: list = field(default_factory=list)  # failures outside one scope (e.g. an invalid workspace folder)
    not_covered: tuple = NOT_COVERED

    @property
    def complete(self) -> bool:
        return not self.errors and not any(s.errors for s in self.scopes)

    def as_dict(self) -> dict:
        return {"retrieval_id": self.retrieval_id, "sha256": self.sha256, "bytes_removed": self.bytes_removed,
                "complete": self.complete, "scopes": [s.as_dict() for s in self.scopes], "errors": self.errors,
                "not_covered": list(self.not_covered)}


def _affected(ctx: ScopeContext, scope: str, result: Deletion) -> list[ScopeContext]:
    """The scope the original was stored in and, for the public area, every workspace (they read it)."""
    if scope != "public":
        return [ctx]
    from open_intelligence.acquisition import sources
    contexts = [ScopeContext.public(ctx.root, rules=ctx.rules, public_providers=sources.PUBLIC_PROVIDERS)]
    workspaces, invalid = WorkspaceRegistry(ctx.root).list()
    for name in invalid:  # a folder that is not a valid workspace cannot be checked: say so
        result.errors.append(f"workspaces/{name[:40]}: not a valid workspace, its derived data was not checked")
    for workspace in workspaces:
        contexts.append(ScopeContext.workspace(ctx.root, workspace.workspace_id, rules=ctx.rules,
                                               public_providers=sources.PUBLIC_PROVIDERS))
    return contexts


def _backed(scope_ctx: ScopeContext, authority, sha256: str, retrieval_id: str, deleted_scope: str) -> bool:
    """Whether another stored copy of the bytes backs derived content in this scope: in the scope's own
    partition, or (for an original deleted from the public area) also in the public area; and it permits
    reading, processing and keeping under its stored and current rules."""
    stores = [scope_ctx.originals()]
    if deleted_scope == "public" and scope_ctx.is_private:
        stores += [s for s in scope_ctx.readable() if s.scope == "public"]
    for store in stores:
        if not store.exists():
            continue
        for copy in store.list(authority=authority, sha256=sha256):
            if copy.retrieval_id == retrieval_id:
                continue
            try:
                for operation in (Operation.READ, Operation.PROCESS, Operation.PERSIST):
                    store.check(copy, operation, authority=authority)
            except StoreError:
                continue
            return True
    return False


def _step(cleanup: ScopeCleanup, what: str, action):
    """Run one cleanup step; a failure is recorded, never swallowed, and the other steps still run."""
    try:
        return action()
    except Exception as error:  # noqa: BLE001 - every failure becomes a visible error of this deletion
        cleanup.errors.append(f"{what}: {error.__class__.__name__}: {error}")
        return None


def _analyses(ctx: ScopeContext, sha256: str) -> list[str]:
    """Delete this scope's stored analysis results of the original; an unreadable file is an error."""
    removed, unreadable = [], []
    base = ctx.analyses_dir
    if base.is_symlink():
        raise ValueError("the analyses directory is a symbolic link")
    if not base.is_dir():
        return removed
    for path in sorted(base.glob("*.json")):
        try:
            if path.is_symlink():
                raise ValueError("symbolic link")
            record = json.loads(path.read_text(encoding="utf-8"))
            source = record.get("source") if isinstance(record, dict) else None
        except (OSError, ValueError) as error:
            unreadable.append(f"{path.name} ({error.__class__.__name__})")
            continue
        if isinstance(source, dict) and source.get("sha256") == sha256:
            path.unlink()
            removed.append(path.name)
    if unreadable:
        raise ValueError(f"analysis files not checked: {', '.join(unreadable)}")
    return removed


def _present(ctx: ScopeContext, authority, retrieval_id: str, sha256: str) -> bool:
    store = ctx.originals()
    return store.exists() and any(r.retrieval_id == retrieval_id for r in store.list(
        authority=authority, sha256=sha256))


def _case_members(scope_ctx: ScopeContext, sha256: str) -> list[str]:
    """The cases of this scope that name the original as a member (case metadata: label, note, address)."""
    path = scope_ctx.directory / "cases.sqlite3"
    if not path.is_file():
        return []
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as db:
        return sorted({r[0] for r in db.execute("SELECT case_name FROM members WHERE sha256 = ?", (sha256,))})


def _clean(scope_ctx: ScopeContext, authority, actor: str, sha256: str, retrieval_id: str,
           deleted_scope: str) -> ScopeCleanup:
    cleanup = ScopeCleanup(scope_ctx.label)
    stored = _step(cleanup, "original store", lambda: _backed(scope_ctx, authority, sha256, retrieval_id,
                                                              deleted_scope))
    cleanup.still_stored = bool(stored)
    if stored is None:  # whether a copy backs it is unknown: the document index is still cleaned, the rest waits
        cleanup.document_index = _step(cleanup, "document index",
                                       lambda: scope_ctx.document_index().remove_capture(retrieval_id)) or {}
        return cleanup
    cleanup.case_members = _step(cleanup, "case members", lambda: _case_members(scope_ctx, sha256)) or []
    cleanup.document_index = _step(cleanup, "document index",
                                   lambda: scope_ctx.document_index().remove_capture(retrieval_id)) or {}
    if (scope_ctx.directory / "wissen.sqlite3").is_file():
        from open_intelligence.knowledge.store import KnowledgeStore
        if not cleanup.still_stored:
            cleanup.knowledge = _step(cleanup, "knowledge", lambda: KnowledgeStore(scope_ctx, authority).prune(
                actor=actor, apply=True, original=sha256, withdrawn=True)) or []
    if scope_ctx.graph_path.is_file():
        from open_intelligence.graph.store import EntityStore
        graph = EntityStore(scope_ctx.graph_path, scope=scope_ctx.scope)
        cleanup.graph = _step(cleanup, "entity store", lambda: graph.forget_capture(
            sha256, retrieval_id, revoke=not cleanup.still_stored)) or {}
    from open_intelligence.reports import store as reports

    def prune_reports():
        part = reports.prune(scope_ctx, actor, sha256=sha256)
        for name, reason in part["skipped"]:
            cleanup.errors.append(f"report {name} not checked: {reason}")
        return [name for name, _ in part["removed"]]
    cleanup.reports = _step(cleanup, "reports", prune_reports) or []
    if not cleanup.still_stored:
        cleanup.analyses = _step(cleanup, "analyses", lambda: _analyses(scope_ctx, sha256)) or []
    return cleanup


def purge_derived(ctx: ScopeContext, authority, *, sha256: str, retrieval_id: str, scope: str,
                  actor: str, bytes_removed: bool | None = None) -> Deletion:
    """Clean every affected scope of what was derived from the retrieval ``retrieval_id`` of ``sha256``,
    stored in ``scope``; see the module. Repeatable."""
    for operation in PURGE_OPERATIONS:  # the caller's authority decides; it is never widened here
        authority.require(operation)
    result = Deletion(retrieval_id, sha256, bytes_removed)
    if _present(ctx, authority, retrieval_id, sha256):
        # The retrieval is still stored (its deletion failed or never ran): its derived data rests on it
        # legitimately and is not touched; a journal entry for it is dropped.
        _settle(ctx.root, retrieval_id)
        result.errors.append(f"retrieval {retrieval_id[:12]} is still stored in {ctx.label}; it was not deleted, so "
                             "nothing derived from it was removed")
        return result
    try:
        contexts = _affected(ctx, scope, result)
    except Exception as error:  # noqa: BLE001 - not knowing the affected scopes is itself an error to show
        result.errors.append(f"affected workspaces unknown: {error.__class__.__name__}: {error}")
        contexts = [ctx]
    for scope_ctx in contexts:
        result.scopes.append(_clean(scope_ctx, authority, actor, sha256, retrieval_id, scope))
    if result.complete:
        _settle(ctx.root, retrieval_id)
    return result


# -- the journal of deletions not yet cleaned completely ---------------------------------------

def _journal(root) -> Path:
    path = Path(root) / "deletions"
    if path.is_symlink():
        raise StoreError("journal", "the deletions journal must not be a symbolic link")
    return path


def _record(ctx: ScopeContext, retrieval, actor: str) -> None:
    """Write the journal entry atomically before anything is deleted (no content: ids, scope, time, actor)."""
    directory = _journal(ctx.root)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    entry = {"retrieval_id": retrieval.retrieval_id, "sha256": retrieval.sha256, "scope": ctx.scope,
             "at": datetime.now(timezone.utc).isoformat(), "actor": actor}
    temp = directory / f".{retrieval.retrieval_id}.{os.getpid()}.tmp"
    with open(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as handle:
        json.dump(entry, handle)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temp, directory / f"{retrieval.retrieval_id}.json")


def _settle(root, retrieval_id: str) -> None:
    path = _journal(root) / f"{retrieval_id}.json"
    if path.is_file() and not path.is_symlink():
        path.unlink()


def pending(root) -> list[dict]:
    """Deletions whose derived data is not completely cleaned yet (an unreadable entry is reported too)."""
    directory = _journal(root)
    found = []
    for path in sorted(directory.glob("*.json")) if directory.is_dir() else []:
        try:
            entry = json.loads(path.read_text(encoding="utf-8"))
            if not (isinstance(entry, dict) and len(str(entry.get("retrieval_id", ""))) == 32
                    and len(str(entry.get("sha256", ""))) == 64 and isinstance(entry.get("scope"), str)):
                raise ValueError("incomplete entry")
        except (OSError, ValueError) as error:
            entry = {"unreadable": f"{path.name} ({error.__class__.__name__})"}
        found.append(entry)
    return found


def _context(ctx: ScopeContext, scope: str) -> ScopeContext:
    from open_intelligence.acquisition import sources
    if scope == "public":
        return ScopeContext.public(ctx.root, rules=ctx.rules, public_providers=sources.PUBLIC_PROVIDERS)
    if not scope.startswith("private:"):
        raise ValueError(f"unknown scope {scope!r}")
    return ScopeContext.workspace(ctx.root, scope.split(":", 1)[1], rules=ctx.rules,
                                  public_providers=sources.PUBLIC_PROVIDERS)


def purge_pending(ctx: ScopeContext, authority, *, actor: str) -> list[Deletion]:
    """Finish every pending deletion of this store (after an error or a stopped process); repeatable."""
    results = []
    for entry in pending(ctx.root):
        if "unreadable" in entry:
            failed = Deletion("?", "?", None)
            failed.errors.append(f"journal entry {entry['unreadable']} cannot be read; check it by hand")
            results.append(failed)
            continue
        try:
            scope_ctx = _context(ctx, entry["scope"])
        except Exception as error:  # noqa: BLE001 - a workspace that is gone or broken is reported
            failed = Deletion(entry["retrieval_id"], entry["sha256"], None)
            failed.errors.append(f"scope {entry['scope']}: {error.__class__.__name__}: {error}")
            results.append(failed)
            continue
        results.append(purge_derived(scope_ctx, authority, sha256=entry["sha256"],
                                     retrieval_id=entry["retrieval_id"], scope=entry["scope"], actor=actor))
    return results


def delete_original(ctx: ScopeContext, authority, retrieval_id: str, *, actor: str) -> Deletion:
    """Delete one retrieval of this context's own partition and everything derived from it (see module)."""
    for operation in PURGE_OPERATIONS:  # checked before anything is deleted, so no deletion stops halfway
        authority.require(operation)
    store = ctx.originals()
    retrieval = store.resolve(retrieval_id, authority=authority)
    _record(ctx, retrieval, actor)  # from here on the deletion is pending until every scope is cleaned
    try:
        removed = store.delete(retrieval.retrieval_id, authority=authority)
    except BaseException:
        if _present(ctx, authority, retrieval.retrieval_id, retrieval.sha256):  # nothing deleted, nothing pending
            _settle(ctx.root, retrieval.retrieval_id)
        raise
    return purge_derived(ctx, authority, sha256=retrieval.sha256, retrieval_id=retrieval.retrieval_id,
                         scope=ctx.scope, actor=actor, bytes_removed=removed)
