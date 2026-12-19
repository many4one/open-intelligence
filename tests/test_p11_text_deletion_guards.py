"""Paket 11 (#207), part C: the findings of the review of part B.

- V1: a text file a workspace shares between text versions of two originals (the same text) stays only while a text
  version that is not deleted *for the workspace* names it. A text version whose original's text the public area
  deleted holds nothing, whichever deletion comes second (the public one or the workspace's own).
- V2: every condition of the deletion of a text version that decides whether something is reported or refused has a
  test: a folder of text versions that is a symbolic link, a workspace that is not valid, cannot be opened, or
  workspaces that cannot be listed, a sweep of the stagings that fails, block data whose index or table is
  damaged, and ``rebuild-index`` on block data that cannot be read.

Synthetic data only, no network.
"""

from __future__ import annotations

import sqlite3

import pytest

from open_intelligence.cli_common import context
from open_intelligence.data import blocks, output, scope as scopes
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.documents import service
from open_intelligence.documents.chunking import ChunkConfig
from open_intelligence.documents.extract import ExtractionConfig

import k3a_silent_faults as faults
from test_p11_index_removal import AUTHORITY, HTML, NONE, WORD, documents, marked, process, root, store  # noqa: F401
from test_p11_text_deletion import (delete, index_path, knowledge, leftovers, nowhere, problems, put_bytes, texts,
                                    text_version, three)  # noqa: F401

TWIN = HTML.replace(b"<h1>", b"<h1 >")      # other bytes, the same text


def words_in(paths) -> list[bool]:
    return [WORD.encode() in path.read_bytes() for path in paths]


# -- V1: twins whose text is deleted for the workspace hold nothing ------------------------------------------------

def test_two_public_twins_deleted_one_after_the_other_leave_no_text_file(root):
    first, second = store(root), put_bytes(root, TWIN, None, "zwilling.html")
    text_version(root, first, "alpha"), text_version(root, second, "alpha")
    assert len(texts(root, "alpha")) == 1                       # one file for both
    assert "unfinished" not in delete(root, text_version(root, first))
    assert len(texts(root, "alpha")) == 1                       # rightly kept: the second is not deleted yet
    result = delete(root, text_version(root, second))
    assert "unfinished" not in result
    assert texts(root, "alpha") == [], "the workspace's text file stays although both originals are deleted"
    assert leftovers(problems(root, "alpha")) == []
    nowhere(root, (None, "alpha"))


def test_a_workspace_deleting_its_twin_after_the_public_deletion_leaves_no_text_file(root):
    public = store(root)
    own = put_bytes(root, TWIN, "alpha", "zwilling.html")
    text_version(root, public, "alpha")
    own_version = text_version(root, own, "alpha")
    delete(root, text_version(root, public))
    assert len(texts(root, "alpha")) == 1                       # rightly kept: alpha's own twin is not deleted
    result = delete(root, own_version, "alpha")
    assert "unfinished" not in result
    assert texts(root, "alpha") == [], "the workspace's text file stays although its text is deleted for alpha"
    assert leftovers(problems(root, "alpha")) == []
    nowhere(root, (None, "alpha"))


def test_a_twin_the_public_area_only_blocked_still_keeps_the_file(root):
    """The counterpart: a block without a deletion in the public area is no deletion; the file stays."""
    public = store(root)
    own = put_bytes(root, TWIN, "alpha", "zwilling.html")
    text_version(root, public, "alpha")
    own_version = text_version(root, own, "alpha")
    knowledge(root).block("text_version", text_version(root, public), reason="privacy", actor="tester")
    delete(root, own_version, "alpha")
    assert len(texts(root, "alpha")) == 1


# -- V2: what is reported, not skipped quietly ----------------------------------------------------------------------

def test_a_folder_of_text_versions_that_is_a_symbolic_link_is_not_followed(root, three, tmp_path):
    folder = context(root, "alpha").directory / "wissen" / "texte"
    outside = tmp_path / "anderswo"
    folder.rename(outside)
    folder.symlink_to(outside, target_is_directory=True)
    kept = sorted(outside.iterdir())
    assert kept
    result = delete(root, text_version(root, three))
    assert sorted(outside.iterdir()) == kept, "a file outside the store was removed through the link"
    assert any(item.startswith("workspace alpha") and "KnowledgeError" in item for item in result["unfinished"])
    for item in result["unfinished"]:
        assert str(root) not in item and str(tmp_path) not in item and WORD not in item


def test_a_workspace_folder_that_is_no_valid_workspace_is_named(root, three):
    (root / "workspaces" / "kaputt").mkdir()
    result = delete(root, text_version(root, three))
    assert any("workspaces/kaputt" in item and "not a valid workspace" in item for item in result["unfinished"])


def test_a_workspace_that_cannot_be_opened_is_named(root, three, monkeypatch):
    real = scopes.ScopeContext.workspace.__func__

    def opening(cls, root_, workspace_id, **kwargs):
        if workspace_id == WorkspaceRegistry(root).resolve("beta").workspace_id:
            raise scopes.ScopeError("simulated")
        return real(cls, root_, workspace_id, **kwargs)
    monkeypatch.setattr(scopes.ScopeContext, "workspace", classmethod(opening))
    result = delete(root, text_version(root, three))
    assert any(item.startswith("workspace beta: cannot be opened") for item in result["unfinished"])
    assert context(root, "alpha").document_index().holds_any([three.sha256]) == []     # the others are reached


def test_workspaces_that_cannot_be_listed_are_named(root, three, monkeypatch):
    def listing(self):
        raise OSError("simulated")
    monkeypatch.setattr(WorkspaceRegistry, "list", listing)
    result = delete(root, text_version(root, three))
    assert any(item.startswith("the workspaces cannot be listed") for item in result["unfinished"])
    assert context(root, None).document_index().holds_any([three.sha256]) == []


def test_a_sweep_of_the_stagings_that_fails_is_named(root, three, monkeypatch):
    def failing(root_):
        raise OSError("simulated")
    monkeypatch.setattr(output, "remove_for_deletion", failing)
    result = delete(root, text_version(root, three))
    assert any("staging of outputs could not be swept" in item for item in result["unfinished"])


def _two_blocks(root, original, workspace=None):
    """A deleted text version and, of a second original, a text version that is only blocked."""
    other = put_bytes(root, b"<html><body><p>Ein zweites Dokument.</p></body></html>", workspace, "zwei.html")
    delete(root, text_version(root, original, workspace), workspace)
    knowledge(root, workspace).block("text_version", text_version(root, other, workspace), reason="privacy",
                                     actor="tester")
    return other


def test_a_bare_block_that_names_a_missing_text_version_refuses_the_reading_of_deletions(root):
    original = store(root)
    _two_blocks(root, original)
    assert blocks.deleted_in(root) == {original.sha256}
    db = sqlite3.connect(root / "wissen.sqlite3", isolation_level=None)
    db.execute("PRAGMA foreign_keys=OFF")
    db.execute("INSERT INTO blocks (target_kind, target_id, mode, reason, at, actor) VALUES ('text_version', 999, "
               "'blocked', 'privacy', 'x', 'x')")                     # blocked, not deleted, of nothing that is there
    db.close()
    with pytest.raises(StoreError, match="cannot be read reliably"):
        blocks.deleted_in(root)


def test_an_index_of_the_blocks_that_lacks_a_bare_block_refuses_the_reading_of_deletions(root):
    """The index lacks the entry of the block that is not a deletion: the deleted originals read the same both
    ways, only the count of the blocks differs; that alone refuses."""
    original = store(root)
    _two_blocks(root, original)
    faults.lacking(root / "wissen.sqlite3", "blocks_target", "blocks", "target_kind, target_id", "mode = 'blocked'")
    with pytest.raises(StoreError, match="cannot be read reliably"):
        blocks.deleted_in(root)


def test_rebuild_index_fails_on_block_data_that_cannot_be_read(root, three, monkeypatch, capsys):
    def unreadable(ctx):
        raise StoreError("store_unavailable", "the blocks cannot be read reliably (test)")
    monkeypatch.setattr(blocks, "deleted_for", unreadable)
    with pytest.raises(StoreError):
        service.rebuild(context(root, "beta"), authority=AUTHORITY, reprocess=False, extraction=ExtractionConfig(),
                        chunking=ChunkConfig())
    assert documents(root, "rebuild-index", workspace="beta") != 0
    capsys.readouterr()
    assert context(root, "beta").document_index().holds_any([three.sha256]) == [three.sha256]
    assert marked(index_path(root, "beta"))["hits"]
