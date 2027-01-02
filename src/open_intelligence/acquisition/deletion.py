"""Deleting a stored original and cleaning what was derived from it, in every scope that could use it.

Not everything a person wrote about the source is deleted: a claim in a person's own words stays (its repeated
quoted wording is erased, and it is hidden until a person releases its text). Deleting such claims too is
planned in the security strand (docs/plan.md); ``KEPT`` says so in every result.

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
cleaned. Since journal format 2 it also holds **the decision on backing copies**, taken when the deletion
begins, under the exclusive lock and before the bytes are removed: per affected scope the retrieval ids of the
permitted copies that back the original then (``backing``). Every run of the deletion, also a later one, keeps
content only on a copy named there that still permits it; a copy stored after that decision never backs it, and
a scope without a valid decision (an entry written before format 2, or damaged) is cleaned as not backed. A deletion that stops halfway (an error, or the process ends) therefore stays pending, and
``purge_pending`` (``originals purge-derived --confirm``) finishes it, also after a restart.

Every store is tried, and every failure is reported, never swallowed: ``errors`` lists
what could not be cleaned (unreadable store, invalid workspace folder), and the command line ends with a
failure code then. ``purge_derived`` can be run again for the same original; a second run changes nothing
that was already cleaned.

Three levels are kept apart: the logical deletion of the original (``OriginalStore.delete``), the cleanup of
derived content (this module), and physical destruction, which goes no further than SQLite ``secure_delete``
in the database files. Not reached (stated in every result, ``NOT_COVERED``): what was written outside the
store, copies outside the database files, and content already sent to an external model provider.

Deletions, their cleanups and every write of derived content are serialized across processes by one lock
(``data.scope.deletion_lock``): a deletion holds it exclusively; a write (indexing, a text version, a graph
import, an analysis or a report) holds it shared while it checks that its original is still stored and
commits. So no write can store anything of an original whose deletion ran, also if it stops halfway: what
it wrote before its commit belongs to an original that was still stored, and a later deletion cleans it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sqlite3

from open_intelligence.core.foundation import Operation
from open_intelligence.data import addresses
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import (ScopeContext, ScopeError, WorkspaceRegistry, deletion_lock, fsync_directory,
                                         new_folders,
                                         renew_deletion_identity, validate)

KEPT = ("claims a person wrote in their own words on it: quoted wording erased, hidden until a person releases "
        "their text, but a paraphrase stays stored (deleting them is planned, docs/plan.md security strand)",)
KEPT_RESERVATION = ("the address in the case's list of fetched addresses, and a stored reservation against AI for it "
                    "(a record of its own)")
LIFTED_RESERVATION = ("this was a stored reservation against AI: documents from its address may from now on be given to "
                      "an external model, unless another rule forbids it")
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
    temporaries: list = field(default_factory=list)
    run_proofs: list = field(default_factory=list)      # proofs found damaged (reported; no proof any more)
    # what derived data still held of deleted text versions and was removed now (Paket 11): the originals taken
    # from the document index, the workspace's text files of originals the public area deleted
    deleted_text: dict = field(default_factory=dict)
    decision: str = "recorded"          # the decision on backing copies this run used (journal format 2)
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
    kept: tuple = KEPT

    @property
    def complete(self) -> bool:
        return not self.errors and not any(s.errors for s in self.scopes)

    def as_dict(self) -> dict:
        return {"retrieval_id": self.retrieval_id, "sha256": self.sha256, "bytes_removed": self.bytes_removed,
                "complete": self.complete, "scopes": [s.as_dict() for s in self.scopes], "errors": self.errors,
                "kept": list(self.kept), "not_covered": list(self.not_covered)}


def _affected(ctx: ScopeContext, scope: str, result: Deletion) -> list[ScopeContext]:
    """The scope the original was stored in and, for the public area, every workspace (they read it). A
    workspace that cannot be opened is an error of this deletion, never skipped quietly."""
    if scope != "public":
        return [ctx]
    from open_intelligence.acquisition import sources
    contexts = [ScopeContext.public(ctx.root, rules=ctx.rules, public_providers=sources.PUBLIC_PROVIDERS)]
    workspaces, invalid = WorkspaceRegistry(ctx.root).list()
    for name in invalid:
        result.errors.append(f"workspaces/{name[:40]}: not a valid workspace, its derived data was not checked")
    for workspace in workspaces:
        try:
            contexts.append(ScopeContext.workspace(ctx.root, workspace.workspace_id, rules=ctx.rules,
                                                   public_providers=sources.PUBLIC_PROVIDERS))
        except Exception as error:  # noqa: BLE001 - reported, never skipped
            result.errors.append(f"workspace {workspace.label}: {error.__class__.__name__}: {error}")
    return contexts


JOURNAL_FORMAT = 2       # a journal entry with the decision on backing copies (``backing``)
NO_DECISION = ("no decision on backing copies recorded (an entry written before journal format 2, or damaged): "
               "cleaned as not backed")


def _backed(scope_ctx: ScopeContext, authority, sha256: str, retrieval_id: str, deleted_scope: str,
            recorded: list[str] | None) -> bool:
    """Whether a copy the deletion recorded when it began (``recorded``: the retrieval ids its journal entry names
    for this scope) still backs derived content here: it is still stored and still permits it now. A copy stored
    later never counts, and a copy that lost its permission no longer does. ``None`` (no valid decision) is never
    a permission to keep: not backed. The store is read in every case, so one that cannot be read is an error of
    this step (the deletion stays pending), never passed over."""
    now = _backing_copies(scope_ctx, authority, sha256, retrieval_id, deleted_scope)
    return recorded is not None and any(copy in recorded for copy in now)


def _backing_copies(scope_ctx: ScopeContext, authority, sha256: str, retrieval_id: str,
                    deleted_scope: str) -> list[str]:
    """The retrieval ids of the other stored copies of the bytes that back derived content in this scope now: in
    the scope's own partition, or (for an original deleted from the public area) also in the public area. A copy
    must be permitted for reading, processing and keeping by the store's own check (``OriginalStore.check``: the
    operator's authority, the copy's stored restrictions and the source's current rules)."""
    found = []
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
                    store.check(copy, operation, authority=authority, configured=True)
            except StoreError:
                continue
            found.append(copy.retrieval_id)
    return sorted(found)


def _decide_backing(ctx: ScopeContext, authority, retrieval) -> dict[str, list[str]]:
    """The decision on backing copies, taken when a deletion begins (under its exclusive lock, before its journal
    entry is written and before anything is deleted): per affected scope the copies that back the original now.
    A copy stored later is not in it, whatever runs concurrently. A scope for which it cannot be taken (a store
    that cannot be read, a workspace that cannot be opened) gets none: it is cleaned as not backed, never kept."""
    probe = Deletion(retrieval.retrieval_id, retrieval.sha256, None)
    decision = {}
    for scope_ctx in _affected(ctx, ctx.scope, probe):
        try:
            decision[scope_ctx.scope] = _backing_copies(scope_ctx, authority, retrieval.sha256,
                                                        retrieval.retrieval_id, ctx.scope)
        except Exception:  # noqa: BLE001 - no decision for this scope: not backed (its cleanup reports the store)
            continue
    return decision


def _recorded(entry: dict, scope: str) -> list[str] | None:
    """The copies the journal entry names for ``scope``, or None if it holds no valid decision for it."""
    backing = entry.get("backing")
    if entry.get("format") != JOURNAL_FORMAT or not isinstance(backing, dict):
        return None
    copies = backing.get(scope)
    if not isinstance(copies, list) or not all(isinstance(c, str) and _RETRIEVAL_ID.match(c) for c in copies):
        return None
    return copies


def _step(cleanup, what: str, action):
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
    fsync_directory(base)          # always: the removals of this and of an earlier run are durable (R3)
    if unreadable:
        raise ValueError(f"analysis files not checked: {', '.join(unreadable)}")
    return removed


def _temporaries(scope_ctx: ScopeContext) -> list[str]:
    """Remove the temporary files that writes of analyses and reports left when their process ended (R8 of K1,
    B-25). Only under the exclusive deletion lock: every such write holds the lock shared, so none runs now and
    every temporary file is a leftover. Each directory is synchronised after a removal."""
    from open_intelligence.reports import store as reports
    removed = []
    places = [(scope_ctx.analyses_dir, ".*.tmp")]
    base = reports.directory(scope_ctx)
    if base.is_dir() and not base.is_symlink():
        places += [(folder, ".report.json.*.tmp") for folder in sorted(base.iterdir())
                   if folder.is_dir() and not folder.is_symlink()]
    for folder, pattern in places:
        if folder.is_symlink() or not folder.is_dir():
            continue
        gone = []
        for path in sorted(folder.glob(pattern)):
            path.unlink()
            gone.append(path.name)
        fsync_directory(folder)    # always: also what an earlier run removed without a durable entry (R3)
        removed += [f"{folder.name}/{name}" for name in gone]
    return removed


def _case_members(scope_ctx: ScopeContext, sha256: str) -> list[str]:
    """The cases of this scope that name the original as a member (case metadata: label, note, address)."""
    path = scope_ctx.directory / "cases.sqlite3"
    if not path.is_file():
        return []
    from open_intelligence.data.sqlite_schema import open_read_only
    db = open_read_only(path)
    try:
        return sorted({r[0] for r in db.execute("SELECT case_name FROM members WHERE sha256 = ?", (sha256,))})
    finally:
        db.close()


def _case_removal_reasons(scope_ctx: ScopeContext, sha256: str) -> int:
    from open_intelligence.cases.store import CaseStore
    return CaseStore(scope_ctx).forget_removal_reasons(sha256)


def _knowledge(scope_ctx: ScopeContext, authority, actor: str, sha256: str) -> list:
    if not (scope_ctx.directory / "wissen.sqlite3").is_file():
        return []
    from open_intelligence.knowledge.store import KnowledgeStore
    return KnowledgeStore(scope_ctx, authority).prune(actor=actor, apply=True, original=sha256, withdrawn=True,
                                                      temporaries=True)


def _run_proofs(scope_ctx: ScopeContext, authority, sha256: str) -> list[str]:
    """Erasures of proofs the knowledge step began are finished first (#192 6.4, 6.5); then every proof of a run
    over the deleted original is erased whole and is no proof any more (``erasure.clean_run_proofs``). Returns
    what was found damaged and the runs whose proofs were erased whole."""
    from open_intelligence.knowledge import erasure
    found = []
    if (scope_ctx.directory / "wissen.sqlite3").is_file():
        from open_intelligence.knowledge.store import KnowledgeStore
        found += KnowledgeStore(scope_ctx, authority).complete_run_proofs()
    found += [f"the proof of run {run} named the deleted original; it was erased and is no proof any more"
              for run in erasure.clean_run_proofs(scope_ctx.directory, sha256)]
    return found


def _marked_run_proofs(scope_ctx: ScopeContext) -> list[str]:
    """Erase whole the proofs that carry the mark of D3, and nothing else (``erasure.clean_run_proofs`` without an
    original)."""
    from open_intelligence.knowledge import erasure
    return erasure.clean_run_proofs(scope_ctx.directory, None)


def _claim_index(scope_ctx: ScopeContext) -> None:
    """Every run: also when the index is gone already, ``clear`` synchronises its directory, so a removal of an
    earlier run whose synchronisation failed is durable before the step counts (R3)."""
    index = scope_ctx.claim_index()
    if index.path.parent.is_dir():
        index.clear()


def _document_index(scope_ctx: ScopeContext, sha256: str, retrieval_id: str, backed: bool | None) -> dict:
    """The deleted capture goes; where no copy backs the original here (``backed`` is False), then whatever the
    index still holds of it, under any other capture (Paket 11, decision 4)."""
    index = scope_ctx.document_index()
    done = index.remove_capture(retrieval_id)
    if backed is False and index.holds_any([sha256]):
        more = index.remove_documents([sha256])
        done = {"captures": done["captures"] + more["captures"], "documents": done["documents"] + more["documents"],
                "converted": done["converted"] or more["converted"], "cleaned": done["cleaned"] or more["cleaned"]}
    return done


def _deleted_text(scope_ctx: ScopeContext, authority) -> dict:
    """What this scope still holds of deleted text versions, removed (``erasure.remove_deleted_leftovers``); an
    empty dict when there was nothing."""
    from open_intelligence.knowledge import erasure
    done = erasure.remove_deleted_leftovers(scope_ctx, authority)
    return done if done["documents"] or done["texts"] or done["converted"] or done["cleaned"] else {}


def _graph(scope_ctx: ScopeContext, sha256: str, retrieval_id: str, backed: bool) -> dict:
    if not scope_ctx.graph_path.is_file():
        return {}
    from open_intelligence.graph.store import EntityStore
    return EntityStore(scope_ctx.graph_path, scope=scope_ctx.scope).forget_capture(sha256, retrieval_id,
                                                                                   revoke=not backed)


def _reports(scope_ctx: ScopeContext, cleanup: ScopeCleanup, actor: str, sha256: str, retrieval_id: str) -> list[str]:
    from open_intelligence.reports import store as reports
    part = reports.prune(scope_ctx, actor, sha256=sha256, deleted=retrieval_id)
    base = reports.directory(scope_ctx)
    if base.is_dir() and not base.is_symlink():
        fsync_directory(base)      # a report folder removed now or by an earlier run stays removed (R3)
    for name, reason in part["skipped"]:
        cleanup.errors.append(f"report {name} not checked: {reason}")
    return [name for name, _ in part["removed"]]


def _clean(scope_ctx: ScopeContext, authority, actor: str, sha256: str, retrieval_id: str,
           deleted_scope: str, recorded: list[str] | None) -> ScopeCleanup:
    """Every store of one scope, each step on its own; whatever fails is in ``errors``."""
    cleanup = ScopeCleanup(scope_ctx.label)
    if recorded is None:
        cleanup.decision = NO_DECISION
    backed = _step(cleanup, "original store", lambda: _backed(scope_ctx, authority, sha256, retrieval_id,
                                                              deleted_scope, recorded))
    cleanup.still_stored = bool(backed)
    # Not backed here: the original goes from this scope's document index whole, whatever capture holds it there
    # (a copy that no longer permits it, or, in a workspace, the public area's copy: a public copy never backs a
    # workspace's deletion; Paket 11, owner decision 4 of 19.12.2026). Backed, or not yet known: only this capture.
    cleanup.document_index = _step(cleanup, "document index",
                                   lambda: _document_index(scope_ctx, sha256, retrieval_id, backed)) or {}
    if backed is None:  # whether a copy backs it is unknown: nothing else is decided, the deletion stays pending
        return cleanup
    cleanup.case_members = _step(cleanup, "case members", lambda: _case_members(scope_ctx, sha256)) or []
    if not backed:
        # the reasons of removal notes are free text about the original (C1.3); the notes stay as tombstones
        _step(cleanup, "case removal notes", lambda: _case_removal_reasons(scope_ctx, sha256))
    if not backed:
        cleanup.knowledge = _step(cleanup, "knowledge", lambda: _knowledge(scope_ctx, authority, actor, sha256)) or []
        # The proofs of model runs: an erasure the knowledge step began is finished (also after a stop), texts
        # without a core and intermediate files without an order go (#192 6.4, 6.5)
        cleanup.run_proofs = _step(cleanup, "proofs of model runs",
                                   lambda: _run_proofs(scope_ctx, authority, sha256)) or []
        # The claim index is emptied by the block itself; a run that stopped while emptying it would never empty
        # it again (the text versions are deleted already, so no block runs). So every run empties it (L1).
        _step(cleanup, "claim index", lambda: _claim_index(scope_ctx))
    else:
        # A copy backs the original (one stored before the deletion, or the same bytes imported again while it was
        # open): derived data stays. Proofs an earlier run of this deletion marked (``<run>.geloescht``) are still
        # erased whole: the mark binds the erasure, a new import does not stop or undo it (review of 894aa96).
        cleanup.run_proofs = _step(cleanup, "proofs of model runs", lambda: [
            f"the proof of run {run} carried the mark of D3; it was erased and is no proof any more"
            for run in _marked_run_proofs(scope_ctx)]) or []
    # The text versions the knowledge step deleted, here or (for a workspace) in the public area before it: whatever
    # the document index or the workspace's text files still hold of them goes, also where a copy backs the original
    # here (a public deletion of its text reaches every workspace, owner decision 3 of 19.12.2026; Paket 11).
    cleanup.deleted_text = _step(cleanup, "document index of deleted text versions",
                                 lambda: _deleted_text(scope_ctx, authority)) or {}
    cleanup.graph = _step(cleanup, "entity store", lambda: _graph(scope_ctx, sha256, retrieval_id, backed)) or {}
    cleanup.reports = _step(cleanup, "reports", lambda: _reports(scope_ctx, cleanup, actor, sha256,
                                                                 retrieval_id)) or []
    if not backed:
        cleanup.analyses = _step(cleanup, "analyses", lambda: _analyses(scope_ctx, sha256)) or []
    cleanup.temporaries = _step(cleanup, "temporary files", lambda: _temporaries(scope_ctx)) or []
    return cleanup


def _purge(ctx: ScopeContext, authority, entry: dict, actor: str, bytes_removed: bool | None) -> Deletion:
    """Finish the deletion recorded in ``entry`` (retrieval id, SHA-256, scope of ``ctx``)."""
    retrieval_id, sha256, scope = entry["retrieval_id"], entry["sha256"], entry["scope"]
    result = Deletion(retrieval_id, sha256, bytes_removed)
    present = _step(result, "original store", lambda: ctx.holds(retrieval_id, authority=authority))
    if present is None:  # unknown whether it is still stored: nothing is cleaned, the entry stays pending
        return result
    if present:
        # The retrieval is still stored (its deletion failed or never ran; every deletion holds the exclusive
        # lock, so none is running now): its derived data rests on it and is not touched; the entry goes.
        _settle(ctx.root, retrieval_id)
        result.errors.append(f"retrieval {retrieval_id[:12]} is still stored in {ctx.label}; it was not deleted, so "
                             "nothing derived from it was removed")
        return result
    # The bytes themselves: OriginalStore.delete commits before it removes the file; finish that here.
    gone = _step(result, "original store file", lambda: ctx.originals().remove_unreferenced(sha256))
    if result.bytes_removed is None and gone is not None:
        result.bytes_removed = bool(gone)
    try:
        contexts = _affected(ctx, scope, result)
    except Exception as error:  # noqa: BLE001 - not knowing the affected scopes is itself an error to show
        result.errors.append(f"affected workspaces unknown: {error.__class__.__name__}: {error}")
        contexts = [ctx]
    if gone is not None:
        _step(result, "journal", lambda: _mark(ctx.root, retrieval_id, "original store file"))
    for scope_ctx in contexts:
        cleanup = _clean(scope_ctx, authority, actor, sha256, retrieval_id, scope, _recorded(entry, scope_ctx.scope))
        result.scopes.append(cleanup)
        if not cleanup.errors:   # every step of this scope ran and proved its result: recorded as done
            _step(result, "journal", lambda: _mark(ctx.root, retrieval_id, f"scope {scope_ctx.scope}"))
    # The staging of outputs (#192, 5.4): every ended staging goes; a running one was made before this deletion,
    # its release refuses, and the deletion is complete only once it has ended and is gone.
    if _step(result, "staging of outputs", lambda: _staging(ctx.root)) is not None:
        _step(result, "journal", lambda: _mark(ctx.root, retrieval_id, "staging of outputs"))
    # A file of a kind the content contract does not know may hold anything; it is not checked by any step, so
    # the deletion is not complete while one exists (L22). It is named, never removed.
    if _step(result, "files of an unknown kind", lambda: _unknown_files(ctx.root)) is not None:
        _step(result, "journal", lambda: _mark(ctx.root, retrieval_id, "files of an unknown kind"))
    if result.complete:
        _step(result, "journal", lambda: _settle(ctx.root, retrieval_id))
    return result


def _unknown_files(root) -> list[str]:
    from open_intelligence.data import content_contract
    unknown = content_contract.unclassified_files(root)
    if unknown:
        listed = ", ".join(unknown[:5]) + (f" and {len(unknown) - 5} more" if len(unknown) > 5 else "")
        raise RuntimeError(f"not checked: {len(unknown)} file(s) of a kind the content contract does not know "
                           f"({listed}); look at them, remove or classify them, then run purge-derived")
    return []


def _staging(root) -> list[str]:
    from open_intelligence.data import output
    swept = output.remove_for_deletion(root)
    problems = [f"running output {uid} (made before this deletion; run purge-derived once it has ended)"
                for uid in swept.running] + [f"{path}: {reason}" for path, reason in swept.left]
    if problems:
        raise RuntimeError("; ".join(problems))
    return swept.removed


def purge_derived(ctx: ScopeContext, authority, *, retrieval_id: str, actor: str,
                  sha256: str | None = None) -> Deletion:
    """Finish one pending deletion of this context's partition. It must be in the journal (written before the
    original was deleted) with this retrieval id, scope and, if given, SHA-256: the cleanup is never run for
    ids someone typed. Repeatable until it is complete; serialized with every other deletion."""
    for operation in PURGE_OPERATIONS:  # the caller's authority decides; it is never widened here
        authority.require(operation)
    with deletion_lock(ctx.root, exclusive=True):
        entry = next((e for e in pending(ctx.root) if e.get("retrieval_id") == retrieval_id), None)
        if entry is not None:
            _renew(ctx.root, [entry])           # continuing this deletion: a new identifier, in its entry first
        return _purge_one(ctx, authority, retrieval_id=retrieval_id, actor=actor, sha256=sha256)


def _purge_one(ctx: ScopeContext, authority, *, retrieval_id: str, actor: str, sha256: str | None) -> Deletion:
    entry = next((e for e in pending(ctx.root) if e.get("retrieval_id") == retrieval_id), None)
    if entry is None:
        raise StoreError("not_pending", f"no pending deletion of retrieval {str(retrieval_id)[:12]} in the journal")
    if entry["scope"] != ctx.scope:
        raise StoreError("not_pending", f"the pending deletion of {retrieval_id[:12]} belongs to another scope; "
                                        "give its --workspace")
    if sha256 is not None and sha256 != entry["sha256"]:
        raise StoreError("not_pending", "the SHA-256 does not match the pending deletion")
    return _purge(ctx, authority, entry, actor, None)


# -- the journal of deletions not yet cleaned completely ---------------------------------------

def _journal(root) -> Path:
    path = Path(root) / "deletions"
    if path.is_symlink():
        raise StoreError("journal", "the deletions journal must not be a symbolic link")
    return path


_RETRIEVAL_ID = re.compile(r"^[0-9a-f]{32}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def _fsync_dir(directory: Path) -> None:
    fd = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _record(ctx: ScopeContext, retrieval, actor: str, identifier: str, backing: dict[str, list[str]]) -> dict:
    """Write the journal entry durably before anything is deleted (no content: ids, scope, time, actor, the
    new deletion identifier, the steps done so far, and the decision on backing copies: scope ids and retrieval
    ids only): the file and its directory entry are synced, so the entry survives a crash right after the
    deletion."""
    directory = _journal(ctx.root)
    for folder in new_folders(directory):
        folder.mkdir(mode=0o700, exist_ok=True)
    entry = {"retrieval_id": retrieval.retrieval_id, "sha256": retrieval.sha256, "scope": ctx.scope,
             "at": datetime.now(timezone.utc).isoformat(), "actor": actor, "identifier": identifier, "steps": [],
             "format": JOURNAL_FORMAT, "backing": backing}
    _write_entry(directory, entry)
    return entry


def _write_entry(directory: Path, entry: dict) -> None:
    temp = directory / f".{entry['retrieval_id']}.{os.getpid()}.tmp"
    try:
        with open(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as handle:
            json.dump(entry, handle)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, directory / f"{entry['retrieval_id']}.json")
    finally:
        temp.unlink(missing_ok=True)
    _fsync_dir(directory)


def _renew(root, entries: list[dict]) -> str:
    """A new deletion identifier for deletions that are continued (E-3, L32b of #192): written into each of their
    journal entries first, then into the identifier's file, as a deletion does when it begins. So the entry of an
    open deletion always names the identifier the run that continues it wrote; a run stopped in between leaves
    entries naming an identifier that was never written, and the next run writes yet another new one into all
    of them. Only under the exclusive deletion lock."""
    import secrets
    identifier = secrets.token_hex(16)
    directory = _journal(root)
    for entry in entries:
        current = _valid(directory / f"{entry['retrieval_id']}.json")
        _write_entry(directory, {**current, "identifier": identifier})
    renew_deletion_identity(root, identifier)
    return identifier


def _mark(root, retrieval_id: str, step: str) -> None:
    """Record in the journal entry that ``step`` ran and proved its result (ADR-080 section 1). Only steps whose
    files are removed and synchronised, or whose transaction has committed, are marked. A later run still checks
    every step again; the marks say what was done, they never let a step be skipped."""
    path = _journal(root) / f"{retrieval_id}.json"
    entry = _valid(path)
    if step not in entry["steps"]:
        entry["steps"] = [*entry["steps"], step]
        _write_entry(path.parent, entry)


def _settle(root, retrieval_id: str) -> None:
    """Remove a journal entry (only under the exclusive deletion lock, so no running deletion loses its own)."""
    path = _journal(root) / f"{retrieval_id}.json"
    if path.is_symlink():
        raise StoreError("journal", f"journal entry {path.name} is a symbolic link; not removed")
    if not path.is_file():
        if path.parent.is_dir():
            _fsync_dir(path.parent)
        return
    entry = _valid(path)
    path.unlink()
    try:
        _fsync_dir(path.parent)
    except OSError as failed:
        # The removal of the entry is not known to be durable. Every step was proven before (only a complete
        # deletion is settled), so no content is at stake, but the deletion is not reported complete: the entry
        # is written back the way every entry is written (file and folder synchronised), the deletion stays
        # pending, and the next run checks every step again and settles it (R3, review of check point 2).
        try:
            _write_entry(path.parent, entry)
        except OSError as again:
            raise OSError(failed.errno, f"the journal entry {path.name} was removed, its removal could not be "
                          f"made durable ({failed.strerror}), and putting it back failed too ({again.strerror}). "
                          "Every step of this deletion was proven before; if the entry appears again after a "
                          "restart, 'purge-derived' settles it") from None
        raise


def pending(root) -> list[dict]:
    """Deletions whose derived data is not completely cleaned yet (an unreadable entry is reported too)."""
    directory = _journal(root)
    found = []
    for path in sorted(directory.glob("*.json")) if directory.is_dir() else []:
        try:
            entry = _valid(path)
        except (OSError, ValueError, ScopeError) as error:
            entry = {"unreadable": f"{path.name} ({error})"}
        found.append(entry)
    return found


def _valid(path: Path) -> dict:
    """A journal entry as written by ``_record``, or ValueError: a regular file named after its retrieval id,
    a canonical retrieval id and SHA-256, a valid scope, text for time and actor, nothing else."""
    if path.is_symlink() or not path.is_file():
        raise ValueError("not a regular file")
    entry = json.loads(path.read_text(encoding="utf-8"))
    base = {"retrieval_id", "sha256", "scope", "at", "actor"}
    if not isinstance(entry, dict) or not base <= set(entry) <= base | {"identifier", "steps", "format", "backing"}:
        raise ValueError("not a journal entry")
    if not all(isinstance(entry[k], str) for k in base | ({"identifier"} & set(entry))):
        raise ValueError("fields must be text")
    entry.setdefault("steps", [])           # an entry written before K2 has none
    if not isinstance(entry["steps"], list) or not all(isinstance(s, str) for s in entry["steps"]):
        raise ValueError("steps must be a list of text")
    if not _RETRIEVAL_ID.match(entry["retrieval_id"]) or path.name != f"{entry['retrieval_id']}.json":
        raise ValueError("retrieval id is not canonical or does not match the file name")
    if not _SHA256.match(entry["sha256"]):
        raise ValueError("SHA-256 is not canonical")
    validate(entry["scope"])
    return entry


def _context(ctx: ScopeContext, scope: str) -> ScopeContext:
    from open_intelligence.acquisition import sources
    if scope == "public":
        return ScopeContext.public(ctx.root, rules=ctx.rules, public_providers=sources.PUBLIC_PROVIDERS)
    if not scope.startswith("private:"):
        raise ValueError(f"unknown scope {scope!r}")
    return ScopeContext.workspace(ctx.root, scope.split(":", 1)[1], rules=ctx.rules,
                                  public_providers=sources.PUBLIC_PROVIDERS)


def purge_pending(ctx: ScopeContext, authority, *, actor: str) -> list[Deletion]:
    """Finish every pending deletion of this store (after an error or a stopped process); repeatable. One
    entry that fails stays pending and is reported; the others are still finished."""
    for operation in PURGE_OPERATIONS:
        authority.require(operation)
    with deletion_lock(ctx.root, exclusive=True):
        entries = [e for e in pending(ctx.root) if "unreadable" not in e]
        if entries:
            _renew(ctx.root, entries)           # continuing deletions: a new identifier, in their entries first
        results = _purge_all(ctx, authority, actor)
        finished = _finish_knowledge_deletions(ctx, authority)
        return results + ([finished] if finished.errors or finished.scopes else [])


def _finish_knowledge_deletions(ctx: ScopeContext, authority) -> Deletion:
    """Deletions of knowledge objects have no journal entry (D1, P3-R1): what one left unfinished after its commit
    (an erasure of a proof, a text file, the claim index) is found in each scope's database and finished here, in
    every scope of the store. So are proofs of runs over deleted originals that have no mark yet (D3). Reported as
    one result; nothing to do gives none."""
    from open_intelligence.knowledge import erasure
    from open_intelligence.knowledge.store import KnowledgeStore
    result = Deletion("knowledge objects", "-", None)
    contexts = _affected(ctx, "public", result)
    for scope_ctx in contexts:
        cleanup = ScopeCleanup(scope_ctx.label)
        # A proof of a run over an original deleted before its mark existed (before K2, or a stop before the
        # marks): marked and erased whole now, so a new import of the same original makes it no proof again (D3).
        found = _step(cleanup, "proofs of model runs over deleted originals",
                      lambda: erasure.mark_over_deleted(scope_ctx)) or []
        if (scope_ctx.directory / "wissen.sqlite3").is_file():
            found += _step(cleanup, "unfinished deletions of knowledge objects",
                           lambda: KnowledgeStore(scope_ctx, authority).finish_deletions()) or []
        # What a deletion of a text version left in the document index (and a workspace's text files): in every
        # scope, with or without a knowledge database there (a public deletion reaches every workspace; Paket 11),
        # also what deletions before Paket 11 left.
        cleanup.deleted_text = _step(cleanup, "document index of deleted text versions",
                                     lambda: _deleted_text(scope_ctx, authority)) or {}
        if found or cleanup.errors or cleanup.deleted_text:
            cleanup.knowledge = found
            result.scopes.append(cleanup)
    return result


def _purge_all(ctx: ScopeContext, authority, actor: str) -> list[Deletion]:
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
        try:
            results.append(_purge(scope_ctx, authority, entry, actor, None))
        except Exception as error:  # noqa: BLE001 - this entry stays pending; the others still run
            failed = Deletion(entry["retrieval_id"], entry["sha256"], None)
            failed.errors.append(f"{error.__class__.__name__}: {error}")
            results.append(failed)
    return results


def delete_original(ctx: ScopeContext, authority, retrieval_id: str, *, actor: str) -> Deletion:
    """Delete one retrieval of this context's own partition and clean what was derived from it (see module)."""
    for operation in PURGE_OPERATIONS:  # checked before anything is deleted, so no deletion stops halfway
        authority.require(operation)
    with deletion_lock(ctx.root, exclusive=True):  # no other deletion, cleanup or derived write runs meanwhile
        return _delete(ctx, authority, retrieval_id, actor)


def _delete(ctx: ScopeContext, authority, retrieval_id: str, actor: str) -> Deletion:
    store = ctx.originals()
    retrieval = store.resolve(retrieval_id, authority=authority)
    import secrets
    identifier = secrets.token_hex(16)
    # The decision on backing copies, before the entry and before anything is deleted: what backs the original now.
    # It is written with the entry and binds every later run; a copy stored after it never backs the original.
    backing = _decide_backing(ctx, authority, retrieval)
    entry = _record(ctx, retrieval, actor, identifier, backing)  # pending from here on, until every scope is cleaned
    # A new deletion identifier before the first deleting step (E-3): every output or model run that began
    # before this deletion fails its comparison from now on, whether or not it touched this original.
    renew_deletion_identity(ctx.root, identifier)
    try:
        removed = store.delete(retrieval.retrieval_id, authority=authority)
    except BaseException as error:
        if not isinstance(error, Exception):  # the process is stopping: the journal entry finishes it later
            raise
        try:
            still = ctx.holds(retrieval.retrieval_id, authority=authority)
        except Exception as check:  # noqa: BLE001 - unclear whether it was deleted: report both, keep the entry
            unclear = Deletion(retrieval.retrieval_id, retrieval.sha256, None)
            unclear.errors += [f"deleting the original: {error.__class__.__name__}: {error}",
                               f"checking whether it is still stored: {check.__class__.__name__}: {check}"]
            return unclear
        if still:  # nothing deleted, nothing pending
            _settle(ctx.root, retrieval.retrieval_id)
            raise
        removed = None  # the record is gone, the file may not be: _purge removes it again or reports why not
    result = _purge(ctx, authority, entry, actor, removed)
    if retrieval.provider == addresses.PROVIDER:
        result.kept += (KEPT_RESERVATION if retrieval.record_kind == addresses.DOCUMENT else LIFTED_RESERVATION,)
    return result
