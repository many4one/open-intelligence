"""Paket 11 (#207), part B: the deletion of a text version reaches the document index.

- A deleted text version takes its original's rows out of the scope's document index at once, after its commit;
  a deletion in the public area also out of every workspace's index (with or without a knowledge database there)
  and the workspace's own text files of that original (owner decision 3 of 19.12.2026).
- ``originals delete`` takes an original whole out of the index of a scope where no copy backs it, whatever capture
  holds it there; a workspace deleting its copy while the public area holds the same file is one such case
  (decision 4).
- What a stopped or failed run left, and what deletions before Paket 11 left, is reported once by
  ``knowledge verify`` (numbers only), removed by ``originals purge-derived --confirm`` and by
  ``documents rebuild-index``.
- The deletion of a text version sweeps ended stagings of outputs too (decision 6).
- wert-listen-10: the deletion asks only about the affected text versions; the public database is opened once.

Afterwards the marker word is in no byte of any document index (with its journal) in these small cases, in no hit,
chunk or text file, also after ``rebuild-index`` and ``rebuild-index --reprocess``. For the bytes that is no promise
for every file: unused page space is a limit at file level until ``knowledge compact`` (ADR-080 section 5, E1 of
Paket 13). Synthetic data only, no network.
"""

from __future__ import annotations

import json
import sqlite3

import pytest

from open_intelligence.acquisition import cli as acquisition_cli, deletion
from open_intelligence.cli_common import context
from open_intelligence.data import blocks, output, scope as scopes
from open_intelligence.data.original_store import OriginalRecord, StoreError
from open_intelligence.acquisition.common import LOCAL_FILE, private_file_restrictions, public_restrictions
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.documents import service
from open_intelligence.documents.index import DocumentIndex
from open_intelligence.knowledge import cli as knowledge_cli, erasure
from open_intelligence.knowledge.store import KnowledgeStore

from test_p11_index_removal import (AUTHORITY, HTML, NONE, WORD, checked, documents, file_bytes, marked,  # noqa: F401
                                    older_indexes, process, root, store)


def put_bytes(root, data: bytes, workspace=None, name="other.html"):
    record = OriginalRecord(data, "sec" if workspace is None else LOCAL_FILE, "document", name,
                            f"https://example.test/{name}", f"https://example.test/{name}",
                            "2026-12-19T10:00:00+00:00", "text/html", 200, {})
    restrictions = public_restrictions() if workspace is None else private_file_restrictions()
    return context(root, workspace).originals().put(record, restrictions=restrictions, authority=AUTHORITY).retrieval


OTHER_HTML = b"<html><body><h1>Andere</h1><p>Ein anderes Dokument ohne Markierung.</p></body></html>"


def knowledge(root, workspace=None) -> KnowledgeStore:
    return KnowledgeStore(context(root, workspace), AUTHORITY)


def text_version(root, original, workspace=None) -> int:
    store_ = knowledge(root, workspace)
    store_.prepare_text(original.sha256, actor="tester")
    return store_.text_versions_of(original.sha256)[0]["id"]


def delete(root, version, workspace=None) -> dict:
    return knowledge(root, workspace).block("text_version", version, reason="privacy", actor="tester", delete=True)


def index_path(root, workspace=None):
    return context(root, workspace).document_index().path


def texts(root, workspace=None) -> list:
    folder = context(root, workspace).directory / "wissen" / "texte"
    return sorted(p for p in folder.iterdir()) if folder.is_dir() else []


def nowhere(root, workspaces=(None, "alpha", "beta")) -> None:
    """The marker word in no byte of any index that exists (in these small cases; ADR-080 section 5), and in no text
    file of any scope."""
    for workspace in workspaces:
        path = index_path(root, workspace)
        if path.exists():
            assert marked(path) == NONE, workspace
            checked(path)
        for path in texts(root, workspace):
            assert WORD.encode() not in path.read_bytes(), (workspace, path.name)


def problems(root, workspace=None) -> list[str]:
    return knowledge(root, workspace).verify_store()["problems"]


def leftovers(found) -> list[str]:
    return [p for p in found if "deleted" in p and ("document index" in p or "text file" in p)]


def purge(root, *extra) -> int:
    return acquisition_cli.main(["originals", "purge-derived", "--confirm", "--actor", "tester", "--store", str(root),
                                 *extra])


@pytest.fixture
def three(root):
    """A public original indexed in the public area, in alpha (which has a knowledge database and its own text
    file of it) and in beta (no knowledge database)."""
    WorkspaceRegistry(root).create("beta", actor="tester", purpose="open-source-research", protection="standard")
    original = store(root)
    for workspace in (None, "alpha", "beta"):
        assert process(root, original.retrieval_id, workspace).status == "indexed"
        assert marked(index_path(root, workspace))["hits"]
    text_version(root, original, "alpha")
    assert texts(root, "alpha") and not (context(root, "beta").directory / "wissen.sqlite3").exists()
    return original


# -- the deletion itself -----------------------------------------------------------------------------------------

@pytest.mark.parametrize("older", [False, True], ids=["new-index", "older-index"])
def test_a_public_deletion_takes_the_text_out_of_every_index_and_the_workspace_text_files(root, three, older):
    if older:
        for workspace in (None, "alpha", "beta"):        # indexes made before Paket 11 (converted on the way)
            ctx = context(root, workspace)
            path = ctx.document_index().path
            db = sqlite3.connect(path, isolation_level=None)
            db.execute("DELETE FROM chunks_fts_config WHERE k = 'secure-delete'")
            db.close()
            assert not ctx.document_index().secure()
    other = put_bytes(root, OTHER_HTML, "alpha")         # alpha's own other document stays
    assert process(root, other.retrieval_id, "alpha").status == "indexed"
    result = delete(root, text_version(root, three))
    assert "unfinished" not in result
    assert sorted(result.get("document_index_converted", [])) == (
        sorted(context(root, w).label for w in (None, "alpha", "beta")) if older else [])
    for workspace in (None, "alpha", "beta"):
        assert DocumentIndex(context(root, workspace).directory, scope=context(root, workspace).scope).holds_any(
            [three.sha256]) == []
    assert texts(root, "alpha") == [] and texts(root, None) == []
    nowhere(root)
    assert [d["sha256"] for d in context(root, "alpha").document_index().documents()] == [other.sha256]
    for workspace in (None, "alpha", "beta"):
        assert leftovers(problems(root, workspace)) == []


def test_after_rebuild_and_reprocessing_the_text_stays_out(root, three):
    delete(root, text_version(root, three))
    for workspace in (None, "alpha", "beta"):
        assert documents(root, "rebuild-index", workspace=workspace) == 0
        assert documents(root, "rebuild-index", "--reprocess", workspace=workspace) == 0
    nowhere(root)


def test_a_workspace_deletion_takes_the_text_out_of_its_own_index_and_leaves_the_public_one(root, three):
    version = knowledge(root, "alpha").text_versions_of(three.sha256)[0]["id"]
    result = delete(root, version, "alpha")
    assert "unfinished" not in result
    assert context(root, "alpha").document_index().holds_any([three.sha256]) == []
    assert marked(index_path(root, "alpha")) == NONE and texts(root, "alpha") == []
    for workspace in (None, "beta"):                      # not deleted there
        assert context(root, workspace).document_index().holds_any([three.sha256]) == [three.sha256]


def test_a_workspace_without_knowledge_database_deletes_nothing_by_itself_and_reports_nothing(root, three):
    assert leftovers(problems(root, "beta")) == []
    assert context(root, "beta").document_index().holds_any([three.sha256]) == [three.sha256]


def test_a_text_file_that_another_original_of_the_workspace_names_stays(root):
    """The same text, gained from another document of the workspace: its file stays while that one is not
    deleted; the public original's rows go."""
    public = store(root)
    assert process(root, public.retrieval_id, "alpha").status == "indexed"
    own = text_version(root, public, "alpha")
    ctx = context(root, "alpha")
    twin = put_bytes(root, HTML.replace(b"<h1>", b"<h1 >"), "alpha", "zwilling.html")
    twin_version = text_version(root, twin, "alpha")
    rows = {v["id"]: v["sha256"] for v in knowledge(root, "alpha").text_versions_of(public.sha256)
            + knowledge(root, "alpha").text_versions_of(twin.sha256)}
    assert rows[own] == rows[twin_version]               # one text file for both
    delete(root, text_version(root, public))
    assert [p.name for p in texts(root, "alpha")] == [f"{rows[own]}.txt"]
    assert knowledge(root, "alpha").texts_deleted_in_public({public.sha256}) == []


def test_the_command_line_says_what_is_unfinished_without_wording_or_path(root, three, monkeypatch, capsys):
    version = text_version(root, three)

    def fails(self, sha256s):
        raise OSError("disk full")
    monkeypatch.setattr(DocumentIndex, "remove_documents", fails)
    capsys.readouterr()
    code = knowledge_cli.main(["block", "text_version", str(version), "--reason", "privacy", "--delete",
                               "--actor", "tester", "--store", str(root)])
    out = capsys.readouterr().out
    assert code == 0                                      # the deletion itself is committed
    assert "Noch nicht abgeschlossen" in out and "purge-derived --confirm" in out and out.count("OSError") == 3
    assert WORD not in out and str(root) not in out and three.sha256[:12] not in out


# -- reported and finished ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("fails", ["index", "texts", "both"])
def test_a_failed_removal_is_in_the_result_reported_by_verify_and_finished_by_purge_derived(root, three, monkeypatch,
                                                                                        fails, capsys):
    version = text_version(root, three)
    with monkeypatch.context() as patched:
        if fails in ("index", "both"):
            patched.setattr(DocumentIndex, "remove_documents", lambda *a, **k: (_ for _ in ()).throw(OSError("x")))
        if fails in ("texts", "both"):
            patched.setattr(KnowledgeStore, "remove_texts_deleted_in_public",
                            lambda *a, **k: (_ for _ in ()).throw(OSError("x")))
        result = delete(root, version)
    assert result["mode"] == "deleted" and len(result["unfinished"]) == (3 if fails != "texts" else 1)
    found = {w: leftovers(problems(root, w)) for w in (None, "alpha", "beta")}
    if fails == "texts":
        assert found == {None: [], "alpha": [found["alpha"][0]], "beta": []} and "1 text file" in found["alpha"][0]
    else:
        # the index step comes first in a scope: when it fails, alpha's text file is not reached either
        assert {w: len(found[w]) for w in found} == {None: 1, "alpha": 2, "beta": 1}
    for line in sum(found.values(), []):
        assert three.sha256[:12] not in line and str(root) not in line and "purge-derived --confirm" in line
    capsys.readouterr()
    assert purge(root) == 0
    out = capsys.readouterr().out
    assert "removed what was still held of deleted text versions" in out and WORD not in out
    for workspace in (None, "alpha", "beta"):
        assert leftovers(problems(root, workspace)) == []
    nowhere(root)
    assert purge(root) == acquisition_cli.NOTHING          # nothing left: no second report


def test_leftovers_of_deletions_before_paket_11_are_reported_once_and_removed(root, three, monkeypatch, capsys):
    """A deletion as it was before Paket 11 (nothing outside the knowledge database): after the update verify
    reports what it left once, purge-derived removes it."""
    monkeypatch.setattr(KnowledgeStore, "_remove_derived_of", lambda self, original, swept: ([], [], []))
    delete(root, text_version(root, three))
    monkeypatch.undo()
    assert all(marked(index_path(root, w))["hits"] for w in (None, "alpha", "beta"))
    assert [len(leftovers(problems(root, w))) for w in (None, "alpha", "beta")] == [1, 2, 1]
    assert purge(root) == 0
    assert [leftovers(problems(root, w)) for w in (None, "alpha", "beta")] == [[], [], []]
    nowhere(root)


@pytest.mark.parametrize("workspace", [None, "alpha", "beta"], ids=["public", "alpha", "beta"])
def test_rebuild_index_removes_what_a_deletion_left_in_the_index(root, three, monkeypatch, capsys, workspace):
    monkeypatch.setattr(KnowledgeStore, "_remove_derived_of", lambda self, original, swept: ([], [], []))
    delete(root, text_version(root, three))
    monkeypatch.undo()
    held = []
    real = DocumentIndex.remove_documents

    def watched(self, sha256s):
        held.append(scopes.holds_deletion_lock(root, exclusive=True))
        return real(self, sha256s)
    monkeypatch.setattr(DocumentIndex, "remove_documents", watched)
    capsys.readouterr()
    assert documents(root, "rebuild-index", "--json", workspace=workspace) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["removed_documents"] == 1 and held == [True]
    assert marked(index_path(root, workspace)) == NONE
    found = leftovers(problems(root, workspace))
    assert not any("document index" in p for p in found)        # a text file of alpha is the knowledge layer's


def test_block_data_that_cannot_be_read_is_said_by_verify_and_refuses_the_removal(root, three, monkeypatch):
    def unreadable(directory):
        raise StoreError("store_unavailable", "the blocks cannot be read reliably (test)")
    monkeypatch.setattr(blocks, "deleted_in", unreadable)
    found = problems(root, "beta")
    assert any("cannot be told" in p for p in found)
    with scopes.deletion_lock(root, exclusive=True), pytest.raises(StoreError):
        erasure.remove_deleted_leftovers(context(root, "beta"), AUTHORITY)
    assert context(root, "beta").document_index().holds_any([three.sha256]) == [three.sha256]   # nothing removed


def test_leftovers_are_removed_only_under_the_exclusive_deletion_lock(root, three):
    with pytest.raises(erasure.ErasureRefused):
        erasure.remove_deleted_leftovers(context(root, "alpha"), AUTHORITY)
    with scopes.deletion_lock(root, exclusive=False), pytest.raises(erasure.ErasureRefused):
        erasure.remove_deleted(context(root, "alpha"), AUTHORITY, index_originals=[three.sha256])
    with pytest.raises(Exception, match="exclusive deletion lock"):
        knowledge(root, "alpha").remove_texts_deleted_in_public({three.sha256})
    assert context(root, "alpha").document_index().holds_any([three.sha256]) == [three.sha256] and texts(root, "alpha")


def test_the_originals_with_a_deleted_text_version_are_read_both_ways(root, three):
    version = text_version(root, three)
    knowledge(root).block("text_version", version, reason="privacy", actor="tester")      # blocked, not deleted
    assert blocks.deleted_in(root) == set()
    delete(root, version)
    assert blocks.deleted_in(root) == {three.sha256}
    assert blocks.deleted_for(context(root, "beta")) == {three.sha256}
    db = sqlite3.connect(root / "wissen.sqlite3", isolation_level=None)
    db.execute("PRAGMA foreign_keys=OFF")
    db.execute("INSERT INTO blocks (target_kind, target_id, mode, reason, at, actor) VALUES ('text_version', 999, "
               "'deleted', 'privacy', 'x', 'x')")                              # names a text version not there
    db.close()
    with pytest.raises(StoreError, match="cannot be read reliably"):
        blocks.deleted_in(root)


# -- originals delete: not backed means the whole original goes ---------------------------------------------------

def test_a_workspace_deleting_its_copy_takes_the_original_out_of_its_index_although_the_public_area_holds_it(root):
    public = store(root)
    ctx = context(root, "alpha")
    record = OriginalRecord(HTML, LOCAL_FILE, "document", "doc.html", "https://example.test/doc.html",
                            "https://example.test/doc.html", "2026-12-19T10:00:00+00:00", "text/html", 200, {})
    own = ctx.originals().put(record, restrictions=private_file_restrictions(), authority=AUTHORITY).retrieval
    assert own.sha256 == public.sha256
    assert process(root, public.retrieval_id, "alpha").status == "indexed"
    assert process(root, own.retrieval_id, "alpha").status == "capture_added"
    assert {c["retrieval_id"] for c in ctx.document_index().documents()[0]["captures"]} == {public.retrieval_id,
                                                                                           own.retrieval_id}
    done = deletion.delete_original(ctx, AUTHORITY, own.retrieval_id, actor="tester")
    assert done.complete and done.scopes[0].still_stored is False
    assert done.scopes[0].document_index["documents"] == 1
    assert ctx.document_index().holds_any([own.sha256]) == [] and marked(index_path(root, "alpha")) == NONE


def test_a_copy_that_no_longer_permits_does_not_keep_the_original_in_the_index(root, monkeypatch):
    first = store(root)
    second = put_bytes(root, HTML, None, "doc2.html")
    assert process(root, first.retrieval_id).status == "indexed"
    assert process(root, second.retrieval_id).status == "capture_added"
    real = deletion._backing_copies
    monkeypatch.setattr(deletion, "_backing_copies", lambda *a, **k: [c for c in real(*a, **k)
                                                                      if c != second.retrieval_id])
    done = deletion.delete_original(context(root, None), AUTHORITY, first.retrieval_id, actor="tester")
    assert done.complete and done.scopes[0].still_stored is False
    assert context(root, None).document_index().holds_any([first.sha256]) == []
    assert marked(index_path(root)) == NONE


def test_a_backing_copy_keeps_the_original_in_the_index(root):
    first = store(root)
    second = put_bytes(root, HTML, None, "doc2.html")
    assert process(root, first.retrieval_id).status == "indexed"
    assert process(root, second.retrieval_id).status == "capture_added"
    done = deletion.delete_original(context(root, None), AUTHORITY, first.retrieval_id, actor="tester")
    assert done.complete and done.scopes[0].still_stored is True
    [kept] = context(root, None).document_index().documents()
    assert [c["retrieval_id"] for c in kept["captures"]] == [second.retrieval_id]


def test_a_public_original_deletion_with_text_versions_leaves_no_text_in_any_workspace(root, three):
    text_version(root, three)
    done = deletion.delete_original(context(root, None), AUTHORITY, three.retrieval_id, actor="tester")
    assert done.complete, done.as_dict()
    nowhere(root)
    for workspace in (None, "alpha", "beta"):
        assert leftovers(problems(root, workspace)) == []


# -- staging of outputs (decision 6) ------------------------------------------------------------------------------

def ended(ctx, text: str):
    import fcntl
    import os
    stage = output.Staging(ctx)
    (stage.path / "index.html").write_text(text, encoding="utf-8")
    fcntl.flock(stage._lock, fcntl.LOCK_UN)
    os.close(stage._lock)
    stage._lock = None
    return stage


def staged(root) -> list:
    folder = root / output.STAGING
    return sorted(p.name for p in folder.iterdir()) if folder.is_dir() else []


def test_the_deletion_of_a_text_version_sweeps_ended_stagings(root, three):
    stage = ended(context(root, "alpha"), f"<p>{WORD}</p>")
    assert any(stage.uid in name for name in staged(root))
    result = delete(root, text_version(root, three))
    assert "unfinished" not in result and not any(stage.uid in name for name in staged(root))


def test_a_running_staging_is_left_and_said(root, three):
    stage = output.Staging(context(root, "alpha"))
    try:
        result = delete(root, text_version(root, three))
        assert any("running since before this deletion" in item for item in result["unfinished"])
        assert any(stage.uid in name for name in staged(root))
    finally:
        stage.discard()


def test_a_deletion_within_the_deletion_of_an_original_leaves_the_sweep_to_it(root, three, monkeypatch):
    calls = []
    real = output.remove_for_deletion
    monkeypatch.setattr(output, "remove_for_deletion", lambda r: calls.append(r) or real(r))
    text_version(root, three)
    deletion.delete_original(context(root, None), AUTHORITY, three.retrieval_id, actor="tester")
    assert len(calls) == 1                                # once, by the deletion of the original


# -- wert-listen-10 -----------------------------------------------------------------------------------------------

def opened(monkeypatch, root) -> list:
    count = []
    real = blocks._opened

    def counting(directory):
        if str(directory) == str(root):
            count.append(1)
        return real(directory)
    monkeypatch.setattr(blocks, "_opened", counting)
    return count


def many(root, n: int, start: int = 0) -> list:
    made = []
    for i in range(start, start + n):
        made.append(put_bytes(root, HTML.replace(b"Bericht", f"Bericht {i}".encode()), "alpha", f"d{i}.html"))
        text_version(root, made[-1], "alpha")
    return made


def test_a_deletion_in_a_workspace_opens_the_public_database_a_fixed_number_of_times(root, monkeypatch):
    store(root)
    knowledge(root).prepare_text(store(root).sha256, actor="tester")     # the public area has a knowledge database
    counts = {}
    for n in (3, 9):
        made = many(root, 3) if n == 3 else many(root, 6, start=10)
        version = knowledge(root, "alpha").text_versions_of(made[0].sha256)[0]["id"]
        count = opened(monkeypatch, root)
        delete(root, version, "alpha")
        monkeypatch.undo()
        counts[n] = len(count)
    assert counts[3] == counts[9] and counts[3] <= 5


def old_prune(store_: KnowledgeStore, original: str):
    """The selection of ``prune`` before Paket 11, as reference: every row asked, then filtered by the original."""
    with store_._db() as db:
        versions = [dict(r) for r in db.execute("SELECT * FROM text_versions ORDER BY id")
                    if store_._block(db, "text_version", r["id"]) != "deleted"]
        refs = [dict(r) for r in db.execute("SELECT * FROM history_refs ORDER BY id")
                if store_._block(db, "history_ref", r["id"]) != "deleted"]
    versions = [v["id"] for v in versions if v["original_sha256"] == original]
    refs = [r["id"] for r in refs if any(i["sha256"] == original for i in json.loads(r["inputs"]))]
    return versions, refs


def test_prune_of_one_original_selects_what_the_old_prune_selected_and_asks_only_about_its_rows(root, monkeypatch):
    made = many(root, 4)
    second = knowledge(root, "alpha")
    second.block("text_version", second.text_versions_of(made[1].sha256)[0]["id"], reason="privacy", actor="tester")
    asked = []
    real = KnowledgeStore._block

    def counting(self, db, kind, target):
        asked.append((kind, target))
        return real(self, db, kind, target)
    for item in made:
        expected = old_prune(knowledge(root, "alpha"), item.sha256)
        monkeypatch.setattr(KnowledgeStore, "_block", counting)
        asked.clear()
        found = knowledge(root, "alpha").prune(actor="tester", original=item.sha256, withdrawn=True)
        monkeypatch.undo()
        assert ([f["id"] for f in found if f["kind"] == "text_version"],
                [f["id"] for f in found if f["kind"] == "history_ref"]) == expected
        assert [kind for kind, _ in asked] == ["text_version"]            # its own row, nothing else


# -- finding B1 of the review of part A: the removal of a kept abort in rebuild-index ----------------------------

def test_rebuild_index_removes_a_kept_abort_of_a_gone_retrieval_under_the_exclusive_deletion_lock(root, monkeypatch):
    from open_intelligence.documents import index as index_module
    original = store(root)
    assert process(root, original.retrieval_id).status == "indexed"
    index = context(root, None).document_index()
    index.record_abort(original.sha256, retrieval_id="f" * 32, engine="docling", code=sorted(index_module.ABORT_CODES)[0],
                       number=1)                                       # a run of a retrieval that is gone
    held = []
    real = DocumentIndex.remove_capture

    def watched(self, retrieval_id):
        held.append((retrieval_id, scopes.holds_deletion_lock(root, exclusive=True)))
        return real(self, retrieval_id)
    monkeypatch.setattr(DocumentIndex, "remove_capture", watched)
    assert documents(root, "rebuild-index") == 0
    assert held == [("f" * 32, True)]
    assert index.aborted_retrievals() == [] and index.holds_any([original.sha256]) == [original.sha256]


# -- finding B3 of the review of part A: SQLite older than 3.46.1 -------------------------------------------------

def test_an_sqlite_without_secure_delete_makes_no_index_and_converts_none_and_says_why(tmp_path, monkeypatch):
    from open_intelligence.documents import index as index_module
    from test_p11_index_removal import older_index, put, sha
    older = older_index(tmp_path / "alt")
    put(older, 1, marked=True)
    monkeypatch.setattr(index_module, "sqlite_version", lambda: (3, 40, 1))
    with pytest.raises(RuntimeError, match=r"SQLite 3\.46\.1 or newer.*3\.40\.1"):
        put(DocumentIndex(tmp_path / "neu", scope="public"), 1)
    assert not (tmp_path / "neu" / DocumentIndex.FILENAME).exists()
    with pytest.raises(RuntimeError, match=r"SQLite 3\.46\.1 or newer"):
        older.remove_documents([sha(1)])
    assert older.holds_any([sha(1)]) == [sha(1)] and not older.secure()      # nothing removed, not converted
    monkeypatch.setattr(index_module, "sqlite_version", lambda: (3, 46, 1))
    assert older.remove_documents([sha(1)])["converted"] is True and marked(older.path) == NONE


@pytest.mark.parametrize("index", ["blocks_target", "text_versions_original"])
def test_an_index_of_the_blocks_that_reads_as_empty_refuses_the_finder(root, three, index):
    import k3a_silent_faults as faults
    delete(root, text_version(root, three))
    assert blocks.deleted_in(root) == {three.sha256}
    faults.emptied(root / "wissen.sqlite3", index, faults.INDEX_LEAF)
    if index == "blocks_target":                       # the finder reads the blocks through this index
        with pytest.raises(StoreError, match="cannot be read reliably"):
            blocks.deleted_in(root)
    else:
        assert blocks.deleted_in(root) == {three.sha256}
    assert any("cannot be told" in p for p in problems(root, "beta")) == (index == "blocks_target")


def test_the_deletion_of_an_original_finishes_what_its_text_version_deletion_left(root, three, monkeypatch):
    """Within ``originals delete`` the knowledge step deletes the text versions; if their own removal from the
    indexes did not run, the deletion's step "document index of deleted text versions" does it in each scope."""
    text_version(root, three)
    monkeypatch.setattr(KnowledgeStore, "_remove_derived_of", lambda self, original, swept: ([], [], []))
    done = deletion.delete_original(context(root, None), AUTHORITY, three.retrieval_id, actor="tester")
    assert done.complete, done.as_dict()
    monkeypatch.undo()
    nowhere(root)
    for workspace in (None, "alpha", "beta"):
        assert leftovers(problems(root, workspace)) == []


def test_each_step_of_a_removal_keeps_its_pages_until_its_commit(tmp_path, monkeypatch):
    """Finding B2 of the review of part A: the removing connection does not write pages out early (which would
    shut readers out for the rest of the step)."""
    from contextlib import contextmanager
    from test_p11_index_removal import put, sha
    index = DocumentIndex(tmp_path, scope="public")
    put(index, 1, marked=True)
    sent = []
    real = DocumentIndex._db

    @contextmanager
    def traced(self, **options):
        with real(self, **options) as db:
            db.set_trace_callback(sent.append)
            yield db
    monkeypatch.setattr(DocumentIndex, "_db", traced)
    index.remove_documents([sha(1)])
    first_begin = sent.index("BEGIN IMMEDIATE")
    assert "PRAGMA cache_spill = OFF" in sent[:first_begin]


def test_a_workspace_whose_own_copy_backs_the_original_loses_what_the_public_deletion_of_its_text_reaches(
        root, three, monkeypatch):
    """alpha holds its own copy of the public bytes (it backs the original there); the deletion of the public
    original deletes the public text version, and that reaches alpha's index and text file (decision 3), also when
    the removal at the commit did not run: the deletion's own step does it."""
    own = put_bytes(root, HTML, "alpha", "doc.html")
    assert own.sha256 == three.sha256
    assert process(root, own.retrieval_id, "alpha").status == "capture_added"
    text_version(root, three)
    monkeypatch.setattr(KnowledgeStore, "_remove_derived_of", lambda self, original, swept: ([], [], []))
    done = deletion.delete_original(context(root, None), AUTHORITY, three.retrieval_id, actor="tester")
    monkeypatch.undo()
    assert done.complete, done.as_dict()
    alpha = next(s for s in done.scopes if s.scope == context(root, "alpha").label)
    assert alpha.still_stored is True and alpha.deleted_text == {"documents": 1, "texts": 1, "converted": False,
                                                                "cleaned": False}
    nowhere(root)
