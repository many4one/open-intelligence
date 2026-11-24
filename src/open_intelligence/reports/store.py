"""Stored reports and their revocation (ADR-040).

A report contains passages, quotations and model text derived from originals. It stays in
the scope's ``reports`` directory only while every original it used is still stored and
still permits what producing the report required. ``prune`` re-checks each stored report
against the current restrictions and deletes the whole report folder when one check fails.
Reports exported with ``--out-dir`` are outside the store and are not pruned.
"""

from __future__ import annotations

import json
from pathlib import Path
import shutil

from open_intelligence.cli_common import operator_authority
from open_intelligence.core.foundation import Operation
from open_intelligence.data.scope import ScopeContext, WorkspaceRegistry
from open_intelligence.documents.service import _Authorizer

REQUIRED = (Operation.READ, Operation.REFERENCE, Operation.PROCESS, Operation.PERSIST)


def directory(ctx: ScopeContext) -> Path:
    return ctx.directory / "reports"


def _check(ctx: ScopeContext, record: dict, actor: str) -> list[str]:
    operations = REQUIRED + ((Operation.EXTERNAL_PROCESS,)
                             if (record.get("disclosure") or {}).get("external_transmission") else ())
    authorizer = _Authorizer(ctx, operator_authority(actor, operations), operations)
    reasons = []
    passages = record.get("passages")
    if not isinstance(passages, list) or not passages:
        return ["no recorded passages"]
    for passage in passages:
        sha, captures = passage.get("sha256"), passage.get("captures")
        if not isinstance(sha, str) or not isinstance(captures, list):
            reasons.append("invalid passage record")
            continue
        reasons += authorizer.problems(sha, captures)
    return sorted(set(reasons))


def prune(ctx: ScopeContext, actor: str) -> dict:
    """Delete this scope's stored reports whose originals are gone or no longer permitted.
    Returns {"kept": n, "removed": [(folder name, reasons)], "skipped": [(name, reason)]}."""
    result = {"kept": 0, "removed": [], "skipped": []}
    base = directory(ctx)
    if base.is_symlink():
        result["skipped"].append((str(base), "reports directory is a symbolic link"))
        return result
    if not base.is_dir():
        return result
    for folder in sorted(base.iterdir()):
        if folder.is_symlink() or not folder.is_dir():
            result["skipped"].append((folder.name, "not a report folder"))
            continue
        path = folder / "report.json"
        try:
            if path.is_symlink():
                raise ValueError("report.json is a symbolic link")
            record = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(record, dict):
                raise ValueError("not a report record")
        except (OSError, ValueError) as error:
            result["skipped"].append((folder.name, f"unreadable report record ({error.__class__.__name__})"))
            continue
        reasons = _check(ctx, record, actor)
        if reasons:
            shutil.rmtree(folder)
            result["removed"].append((folder.name, reasons))
        else:
            result["kept"] += 1
    return result


def prune_after_delete(ctx: ScopeContext, actor: str) -> dict:
    """After an original was deleted: prune this scope and, for the public area, every
    workspace (workspace reports may use public documents)."""
    from open_intelligence.acquisition import sources
    contexts = [ctx]
    if not ctx.is_private:
        workspaces, _ = WorkspaceRegistry(ctx.root).list()
        contexts += [ScopeContext.workspace(ctx.root, w.workspace_id, rules=ctx.rules,
                                                public_providers=sources.PUBLIC_PROVIDERS)
                     for w in workspaces]
    total = {"kept": 0, "removed": [], "skipped": []}
    for scope_ctx in contexts:
        part = prune(scope_ctx, actor)
        total["kept"] += part["kept"]
        total["removed"] += [(f"{scope_ctx.label}/{name}", reasons) for name, reasons in part["removed"]]
        total["skipped"] += [(f"{scope_ctx.label}/{name}", reason) for name, reason in part["skipped"]]
    return total
