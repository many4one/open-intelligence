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
from open_intelligence.data.scope import ScopeContext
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


def prune(ctx: ScopeContext, actor: str, *, sha256: str | None = None) -> dict:
    """Delete this scope's stored reports whose originals are gone or no longer permitted; with ``sha256`` only
    reports that used that original (after its deletion; other reports are not judged by it).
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
        if sha256 is not None and not any(isinstance(p, dict) and p.get("sha256") == sha256
                                          for p in record.get("passages") or []):
            result["kept"] += 1
            continue
        reasons = _check(ctx, record, actor)
        if reasons:
            shutil.rmtree(folder)
            result["removed"].append((folder.name, reasons))
        else:
            result["kept"] += 1
    return result
