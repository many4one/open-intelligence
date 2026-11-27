"""Which shares are addressed to a workspace: the one reading of the knowledge layer's shares across workspaces
(C2.1, ADR-076), as ``data.blocks`` is the one reading of its blocks.

A share is stored in the knowledge database of the workspace that shares (``wissen.sqlite3``, table ``shares``,
written only by ``knowledge.store.KnowledgeStore.share`` and ``revoke_share``). The workspace it names as its
target finds it here, through ``ScopeContext.shares_received``. This reading gives the **share records
addressed to that one workspace** and nothing else of any workspace: no claim, no text, no other table, no
share addressed to someone else. Content is read separately, per share, by the knowledge store of the sharing
workspace (``KnowledgeStore.shared_content``), which checks again what may be shown at that moment.

Reading only: a database is opened read-only and never created or migrated; one that has no ``shares`` table
(an older schema) has shared nothing. Fail closed without telling: a workspace whose database cannot be read
contributes no share, and it is not named, because naming it would say that it exists.
"""

from __future__ import annotations

from pathlib import Path
import sqlite3

from open_intelligence.data.scope import ScopeError, WorkspaceRegistry

KNOWLEDGE_DATABASE = "wissen.sqlite3"
FIELDS = ("uid", "id", "claim", "state", "target", "purpose", "source_protection", "carried", "created_at",
          "created_by", "revoked_at", "revoked_by")


def addressed_to(root, workspace_id: str) -> list[tuple[object, dict]]:
    """(sharing workspace, share record) of every share another workspace of this store addressed to
    ``workspace_id``, revoked ones included, in a stable order. The record holds what the share names (``FIELDS``:
    no content, and not the reason of a revocation, which is the sharing workspace's own note)."""
    registry = WorkspaceRegistry(root)
    found = []
    for workspace in registry.list()[0]:
        if workspace.workspace_id == workspace_id:
            continue
        try:
            path = registry.path(workspace.workspace_id) / KNOWLEDGE_DATABASE
            if path.is_symlink() or not path.is_file():
                continue
            db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
            try:
                db.row_factory = sqlite3.Row
                if not db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'shares'").fetchone():
                    continue
                rows = [dict(row) for row in db.execute(
                    f"SELECT {', '.join(FIELDS)} FROM shares WHERE target = ? ORDER BY id", (workspace_id,))]
            finally:
                db.close()
        except (sqlite3.Error, OSError, ScopeError):
            continue
        found += [(workspace, row) for row in rows if isinstance(row["uid"], str) and row["uid"]]
    return found
