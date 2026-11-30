"""Shared set-up for the tests of the protection decision and the output writer (K1, ADR-079)."""

from dataclasses import replace
import json

from open_intelligence.acquisition.common import LOCAL_FILE, private_file_restrictions, public_restrictions
from open_intelligence.cli_common import context
from open_intelligence.core.foundation import Operation, SourceRestrictions
from open_intelligence.data.original_store import OperatorAuthority, OriginalRecord
from open_intelligence.data.scope import MANIFEST, WorkspaceRegistry

ALL = frozenset({Operation.READ, Operation.PERSIST, Operation.DELETE, Operation.PROCESS, Operation.REFERENCE})
AUTHORITY = OperatorAuthority("tester", "open-source-research", ALL, "test")
WITH_CONSENT = replace(AUTHORITY, operations=ALL | {Operation.EXTERNAL_PROCESS})
PURPOSE = "Weitergabe an die Redaktion"


def make_store(tmp_path):
    """A store with four workspaces: offen (standard), streng (keine_externe_ki), ohne (no level),
    unbekannt (a level this version does not know)."""
    root = tmp_path / "store"
    registry = WorkspaceRegistry(root)
    registry.create("offen", actor="tester", purpose="open-source-research", protection="standard")
    registry.create("streng", actor="tester", purpose="open-source-research", protection="keine_externe_ki")
    registry.create("ohne", actor="tester", purpose="open-source-research")
    unknown = registry.create("unbekannt", actor="tester", purpose="open-source-research", protection="standard")
    set_manifest(root, unknown.workspace_id, protection="streng_geheim")
    return root


def set_manifest(root, workspace_id, **values):
    path = WorkspaceRegistry(root).path(workspace_id) / MANIFEST
    data = json.loads(path.read_text())
    data.update(values)
    path.write_text(json.dumps(data))


def workspace_id(root, label):
    return WorkspaceRegistry(root).resolve(label).workspace_id


def original(root, workspace, content: bytes, *, name="doc.txt", provider="sec", public_url=None,
             restrictions=None, retrieved_at="2026-10-26T10:00:00+00:00"):
    """Store an original. ``provider`` LOCAL_FILE without ``public_url`` is an internal upload."""
    ctx = context(root, workspace)
    metadata = {"public_url": public_url} if public_url else {}
    record = OriginalRecord(content, provider, "document", name, f"https://example.test/{name}",
                            f"https://example.test/{name}", retrieved_at, "text/plain", 200, metadata)
    default = private_file_restrictions() if provider == LOCAL_FILE else public_restrictions()
    return ctx.originals().put(record, restrictions=restrictions or default, authority=AUTHORITY).retrieval


def without(*operations):
    """Rules of a public source that lack ``operations``."""
    return SourceRestrictions(public_restrictions().purpose,
                              frozenset(public_restrictions().allowed_operations) - set(operations))
