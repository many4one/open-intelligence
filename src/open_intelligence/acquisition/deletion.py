"""Deleting a stored original together with everything derived from it, in every scope that could use it.

``delete_original`` removes one retrieval from the original store and then ``purge_derived`` cleans each
**affected scope**: the scope the original was stored in and, for an original of the public area, every
workspace (workspaces read the public area). In each affected scope it cleans every store that keeps
content derived from the original (ADR-040/061, docs/c1-plan.md „Rechtlich erforderliche Löschung“):

- the document index: the retrieval's capture, and the document with its chunks once no capture is left;
- the knowledge layer: text versions and history references resting on the original are blocked and
  deleted (text files, quotes, snapshots, review notes that may quote them; a tombstone stays);
- the entity store: the retrieval's capture, and every assertion derived from the original;
- stored reports and analysis results that used it.

Content is kept only where the same bytes are still stored as another retrieval this scope may read; the
result says so. Every store is tried, and every failure is reported, never swallowed: ``errors`` lists
what could not be cleaned (unreadable store, invalid workspace folder), and the command line ends with a
failure code then. ``purge_derived`` can be run again for the same original; a second run changes nothing
that was already cleaned.

Not reached (stated in every result, ``NOT_COVERED``): exported folders and case packages written outside
the store, and copies outside the database files (backups, Time Machine, file-system or SSD remnants).
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json

from open_intelligence.core.foundation import Operation
from open_intelligence.data.scope import ScopeContext, WorkspaceRegistry

NOT_COVERED = ("exported folders and case packages written outside the store (they are not under its control)",
               "copies outside the database files: backups, Time Machine, file-system and SSD remnants")
PURGE_OPERATIONS = (Operation.READ, Operation.PROCESS, Operation.PERSIST, Operation.DELETE)


@dataclass
class ScopeCleanup:
    """What was cleaned in one affected scope, what was kept and why, and what failed."""
    scope: str
    still_stored: bool = False          # the same bytes are still stored as another retrieval readable here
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


def _still_stored(ctx: ScopeContext, authority, sha256: str) -> bool:
    return any(store.exists() and store.list(authority=authority, sha256=sha256) for store in ctx.readable())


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


def _clean(scope_ctx: ScopeContext, authority, actor: str, sha256: str, retrieval_id: str) -> ScopeCleanup:
    cleanup = ScopeCleanup(scope_ctx.label)
    stored = _step(cleanup, "original store", lambda: _still_stored(scope_ctx, authority, sha256))
    cleanup.still_stored = bool(stored)
    if stored is None:  # whether the bytes are still here is unknown: delete nothing derived, report it
        return cleanup
    cleanup.document_index = _step(cleanup, "document index",
                                   lambda: scope_ctx.document_index().remove_capture(retrieval_id)) or {}
    if (scope_ctx.directory / "wissen.sqlite3").is_file():
        from open_intelligence.knowledge.store import KnowledgeStore
        cleanup.knowledge = _step(cleanup, "knowledge", lambda: KnowledgeStore(scope_ctx, authority).prune(
            actor=actor, apply=True, original=sha256)) or []
    if scope_ctx.graph_path.is_file():
        from open_intelligence.graph.store import EntityStore
        graph = EntityStore(scope_ctx.graph_path, scope=scope_ctx.scope)
        cleanup.graph = _step(cleanup, "entity store", lambda: graph.forget_capture(
            sha256, retrieval_id, revoke=not cleanup.still_stored)) or {}
    from open_intelligence.reports import store as reports

    def prune_reports():
        part = reports.prune(scope_ctx, actor)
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
    try:
        contexts = _affected(ctx, scope, result)
    except Exception as error:  # noqa: BLE001 - not knowing the affected scopes is itself an error to show
        result.errors.append(f"affected workspaces unknown: {error.__class__.__name__}: {error}")
        contexts = [ctx]
    for scope_ctx in contexts:
        result.scopes.append(_clean(scope_ctx, authority, actor, sha256, retrieval_id))
    return result


def delete_original(ctx: ScopeContext, authority, retrieval_id: str, *, actor: str) -> Deletion:
    """Delete one retrieval of this context's own partition and everything derived from it (see module)."""
    for operation in PURGE_OPERATIONS:  # checked before anything is deleted, so no deletion stops halfway
        authority.require(operation)
    store = ctx.originals()
    retrieval = store.resolve(retrieval_id, authority=authority)
    removed = store.delete(retrieval.retrieval_id, authority=authority)
    return purge_derived(ctx, authority, sha256=retrieval.sha256, retrieval_id=retrieval.retrieval_id,
                         scope=ctx.scope, actor=actor, bytes_removed=removed)
