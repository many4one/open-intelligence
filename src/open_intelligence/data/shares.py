"""Which shares are addressed to a workspace: the one place that reads the knowledge layer's shares across
workspaces (C2.1, ADR-076), as ``data.blocks`` is the one place that reads its blocks.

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

from datetime import datetime
from pathlib import Path
import re
import sqlite3

from open_intelligence.data import sqlite_schema
from open_intelligence.data.scope import PROTECTION_LEVELS, ScopeError, WorkspaceRegistry

KNOWLEDGE_DATABASE = "wissen.sqlite3"
FIELDS = ("uid", "id", "claim", "state", "target", "purpose", "source_protection", "carried", "created_at",
          "created_by", "revoked_at", "revoked_by")
# What the authorization of a read rests on: a share read again later must be the same in all of these.
AUTHORIZING = ("uid", "id", "claim", "state", "target", "source_protection", "carried", "created_at", "created_by")


def addressed_to(root, workspace_id: str, uids=None) -> list[tuple[object, dict]]:
    """(sharing workspace, share record) of every share another workspace of this store addressed to
    ``workspace_id``, revoked ones included, in a stable order. With ``uids`` only the shares of these uids,
    asked by that key in every workspace (#198 section 4.3: the state of one share does not read all shares).
    The record holds what the share names (``FIELDS``: no content, and not the reason of a revocation, which is
    the sharing workspace's own note)."""
    registry = WorkspaceRegistry(root)
    found = []
    for workspace in registry.list()[0]:
        if workspace.workspace_id == workspace_id:
            continue
        try:
            path = registry.path(workspace.workspace_id) / KNOWLEDGE_DATABASE
            if path.is_symlink() or not path.is_file():
                continue
            db = sqlite_schema.open_read_only(path)
            try:
                db.row_factory = sqlite3.Row
                if not db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'shares'").fetchone():
                    continue
                if uids is None:
                    rows = [dict(row) for row in db.execute(
                        f"SELECT {', '.join(FIELDS)} FROM shares WHERE target = ? ORDER BY id", (workspace_id,))]
                else:
                    wanted = sorted({uid for uid in uids if isinstance(uid, str)})
                    rows = [dict(row) for at in range(0, len(wanted), 500) for row in db.execute(
                        f"SELECT {', '.join(FIELDS)} FROM shares WHERE uid IN "
                        # by the unique index on ``uid`` alone; ``_sound`` holds the target of every row
                        f"({','.join('?' * len(wanted[at:at + 500]))})", wanted[at:at + 500])]
            finally:
                db.close()
        except (sqlite3.Error, OSError, ScopeError):
            continue
        # asked by uid in portions: in the order of the full reading, and only once a row is known to be sound
        found += sorted(((workspace, row) for row in rows if _sound(row, workspace_id)), key=lambda item: item[1]["id"])
    return found


_UID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")


def _moment(value) -> bool:
    try:
        return isinstance(value, str) and datetime.fromisoformat(value).tzinfo is not None
    except ValueError:
        return False


def _sound(row: dict, workspace_id: str) -> bool:
    """Whether a stored row is a complete, well-formed share for this workspace. The table's own constraints
    guarantee this for every row the knowledge store wrote; a row that does not hold together (a damaged or
    hand-made table) is no share: it is not listed and gives nothing."""
    line = lambda value: isinstance(value, str) and bool(value.strip())  # noqa: E731
    number = lambda value: isinstance(value, int) and not isinstance(value, bool) and value > 0  # noqa: E731
    revoked = (row["revoked_at"], row["revoked_by"])
    return bool(
        isinstance(row["uid"], str) and _UID.fullmatch(row["uid"]) and row["target"] == workspace_id
        and number(row["id"]) and number(row["claim"]) and number(row["state"]) and line(row["purpose"])
        and row["source_protection"] in PROTECTION_LEVELS and row["carried"] in (0, 1)
        and not isinstance(row["carried"], bool) and _moment(row["created_at"]) and line(row["created_by"])
        and (revoked == (None, None) or (_moment(revoked[0]) and line(revoked[1]))))
