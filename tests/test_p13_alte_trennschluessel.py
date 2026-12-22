"""#207 Paket 13, owner decision of 20.12.2026: separator keys of removed words that removals before the cleaning of
every step (stage E) left in a document index are cleaned up once, automatically, as a reported step of the next
removal of an indexed original, under the exclusive deletion lock, like the conversion of Paket 11
(``DocumentIndex._clean_old_separators``). In steps (each about STEP_SECONDS, a pause between), killed anywhere it
starts again at the next removal; a page that does not look as FTS5 writes it makes it derive the full-text table
again ('rebuild'). A new index, and one derived again by 'rebuild', need none.

An index "from before" is made here with today's code: its removal runs with the cleaning of every step switched off
(as on the code before stage E) and without the mark of the one cleanup. Synthetic data only, no network."""

from __future__ import annotations

import json
import sqlite3

import pytest

from open_intelligence.documents import index as index_module
from open_intelligence.documents.index import DocumentIndex

from test_p13_fts_trennschluessel import (GONE, KEPT, compacted_holds, keys_of, leaks, outside_unused_space, put,
                                          sha, small_pages, stale, whole)


def marked(path) -> bool:
    db = sqlite3.connect(path)
    try:
        return db.execute(index_module.CLEANED).fetchone() is not None
    finally:
        db.close()


def unmark(path) -> None:
    db = sqlite3.connect(path, isolation_level=None)
    try:
        db.execute("PRAGMA secure_delete=ON")
        db.execute("DELETE FROM chunks_fts_config WHERE k = 'oi-separators'")
    finally:
        db.close()


def removed_before(index: DocumentIndex, shas, monkeypatch) -> None:
    """A removal as before stage E: no key replaced, no consumed segment dropped."""
    with monkeypatch.context() as patch:
        patch.setattr(DocumentIndex, "_clean_separators", staticmethod(lambda db, gone: 0))
        patch.setattr(DocumentIndex, "_drop_consumed", staticmethod(lambda db: False))
        patch.setattr(DocumentIndex, "_clean_old_separators", staticmethod(lambda db: False))
        index.remove_documents(shas)


def from_before(tmp_path, monkeypatch, scope: str = "public") -> DocumentIndex:
    """Eleven originals; 1, 2 and 3 (with words found nowhere else) removed the old way: their words stay as keys."""
    index = DocumentIndex(tmp_path, scope=scope)
    put(index, 11, KEPT[:20])
    small_pages(index.path)
    for n in range(4, 11):
        put(index, n, KEPT[(n - 4) * 30:(n - 3) * 30] if n < 10 else KEPT)
    for n in (1, 2, 3):
        put(index, n, GONE[(n - 1) * 80:n * 80])
    put(index, 12, KEPT[100:130])
    unmark(index.path)
    removed_before(index, [sha(1), sha(2), sha(3)], monkeypatch)
    assert stale(index.path) and leaks(index.path, GONE), "the old removal left no key: the test proves nothing"
    assert not marked(index.path)
    return index


@pytest.mark.parametrize("scope", ["public", "private:" + "cd" * 16], ids=["public", "workspace"])
@pytest.mark.parametrize("how", ["remove_documents", "remove_capture"])
def test_the_next_removal_cleans_the_old_keys_once_and_says_so(tmp_path, monkeypatch, scope, how):
    index = from_before(tmp_path, monkeypatch, scope)
    done = index.remove_documents([sha(12)]) if how == "remove_documents" else index.remove_capture("r12")
    assert done["cleaned"] is True and done["documents"] == 1
    assert stale(index.path) == [] and leaks(index.path, GONE) == [] and keys_of(index.path, GONE) == []
    assert outside_unused_space(index.path, GONE) == []
    assert compacted_holds(index.path, GONE) == []
    assert marked(index.path)
    whole(index.path)
    assert {h.sha256 for h in index.search(f'"{KEPT[55]}"', limit=50)} and \
        not index.search(f'"{GONE[5]}"', limit=50)
    put(index, 13, KEPT[200:230])
    again = index.remove_documents([sha(13)])
    assert again["cleaned"] is False                      # once only


def test_a_new_index_and_one_derived_again_need_no_cleanup(tmp_path, monkeypatch):
    index = DocumentIndex(tmp_path, scope="public")
    put(index, 4, KEPT[:30])
    assert marked(index.path)
    assert index.remove_documents([sha(4)])["cleaned"] is False
    old = from_before(tmp_path / "alt", monkeypatch)
    old.rebuild_fts()                                     # 'rebuild': the table holds no key of a removal
    assert marked(old.path) and stale(old.path) == []
    assert old.remove_documents([sha(12)])["cleaned"] is False


def test_an_index_that_holds_none_of_the_removed_is_left_as_it_is(tmp_path, monkeypatch):
    index = from_before(tmp_path, monkeypatch)
    assert index.remove_documents([sha(99)]) == {"documents": 0, "captures": 0, "chunks": 0, "converted": False,
                                                 "cleaned": False}
    assert not marked(index.path) and stale(index.path)


def test_it_goes_in_steps_with_a_pause_and_a_short_hold(tmp_path, monkeypatch):
    index = from_before(tmp_path, monkeypatch)
    monkeypatch.setattr(index_module, "STEP_SECONDS", 0.0)
    monkeypatch.setattr(index_module, "_CLEAN_PORTION", 2)
    steps, pauses = [], []
    real_step = DocumentIndex._step

    def counting(db, work):
        steps.append(work.__name__)
        return real_step(db, work)
    monkeypatch.setattr(DocumentIndex, "_step", staticmethod(counting))
    monkeypatch.setattr(index_module.time, "sleep", lambda seconds: pauses.append(seconds))
    keys = len(index_module_keys(index.path))
    assert index.remove_documents([sha(12)])["cleaned"] is True
    portions = steps.count("portion")
    assert portions >= keys // 2 > 3                      # two keys per step, never all in one
    assert pauses.count(index_module.PAUSE_SECONDS) >= portions - 1
    assert stale(index.path) == [] and leaks(index.path, GONE) == [] and marked(index.path)
    whole(index.path)


def index_module_keys(path) -> list:
    db = sqlite3.connect(path)
    try:
        return db.execute("SELECT segid, term FROM chunks_fts_idx").fetchall()
    finally:
        db.close()


def test_stopped_in_the_middle_it_is_not_marked_and_the_next_removal_finishes_it(tmp_path, monkeypatch):
    index = from_before(tmp_path, monkeypatch)
    monkeypatch.setattr(index_module, "STEP_SECONDS", 0.0)
    monkeypatch.setattr(index_module, "_CLEAN_PORTION", 2)
    monkeypatch.setattr(index_module, "PAUSE_SECONDS", 0.0)    # the pause is tested above; here only the steps
    calls = [0]
    real_first = DocumentIndex._first_term

    def failing(db, segment, page):
        calls[0] += 1
        if calls[0] == 9:
            raise OSError("disk full")
        return real_first(db, segment, page)
    monkeypatch.setattr(DocumentIndex, "_first_term", staticmethod(failing))
    with pytest.raises(OSError):
        index.remove_documents([sha(12)])
    assert not marked(index.path) and index.holds_any([sha(12)]) == [sha(12)]   # nothing of sha 12 removed yet
    whole(index.path)
    monkeypatch.setattr(DocumentIndex, "_first_term", staticmethod(real_first))
    assert index.remove_documents([sha(12)])["cleaned"] is True
    assert stale(index.path) == [] and leaks(index.path, GONE) == [] and marked(index.path)
    assert index.holds_any([sha(12)]) == []
    whole(index.path)


@pytest.mark.parametrize("odd", ["missing", "smaller", "taken"])
def test_a_page_not_as_fts5_writes_it_falls_back_to_one_rebuild(tmp_path, monkeypatch, odd):
    index = from_before(tmp_path, monkeypatch)
    statements = []
    real_step = DocumentIndex._step

    traced = []

    def watching(db, work):                                # what the cleanup's own steps run
        db.set_trace_callback(traced.append if work.__name__ == "portion" else None)
        try:
            return real_step(db, work) if statements.append(work.__name__) or True else None
        finally:
            db.set_trace_callback(None)
    if odd == "missing":            # a page that is gone and was not dropped by a merge
        monkeypatch.setattr(DocumentIndex, "_first_term", staticmethod(lambda db, segment, page: None))
        monkeypatch.setattr(DocumentIndex, "_trimmed", staticmethod(lambda db, segment, page: False))
    elif odd == "smaller":          # a first term that sorts before its key
        monkeypatch.setattr(DocumentIndex, "_first_term", staticmethod(lambda db, segment, page: b"0"))
    else:                           # a first term that is a key of its segment already
        monkeypatch.setattr(DocumentIndex, "_first_term", staticmethod(lambda db, segment, page: db.execute(
            "SELECT max(term) FROM main.chunks_fts_idx WHERE segid = ?", (segment,)).fetchone()[0]))
    monkeypatch.setattr(DocumentIndex, "_step", staticmethod(watching))
    done = index.remove_documents([sha(12)])
    assert done["cleaned"] is True and marked(index.path)
    assert statements.count("portion") == 1               # the first odd key: one rebuild, and done
    rebuilds = [n for n, sql in enumerate(traced) if "VALUES ('rebuild')" in sql]
    assert len(rebuilds) == 1                             # derived again by the cleanup, not worked around
    changed = [sql for sql in traced[:rebuilds[0]] if sql.startswith(("UPDATE main.chunks_fts_idx",
                                                                       "DELETE FROM main.chunks_fts_idx"))]
    if odd == "taken":                                    # only the UPDATE that found its term taken came first
        assert len(changed) == 1 and changed[0].startswith("UPDATE")
    else:                                                 # the first key looked at: nothing changed before
        assert changed == []
    monkeypatch.undo()
    assert stale(index.path) == [] and leaks(index.path, GONE) == [] and outside_unused_space(index.path, GONE) == []
    assert compacted_holds(index.path, GONE) == []
    whole(index.path)
    assert {h.sha256 for h in index.search(f'"{KEPT[55]}"', limit=50)}


def test_the_old_consumed_segments_go_with_the_cleanup(tmp_path, monkeypatch):
    """Consumed segments an earlier removal left hold words of the removed originals; the next removal drops them (its
    steps do, as every removal's)."""
    from test_p13_fts_restsegmente import GONE as WORDS, TARGETS, filled
    index = filled(tmp_path)
    unmark(index.path)
    removed_before(index, TARGETS, monkeypatch)
    assert outside_unused_space(index.path, WORDS), "no consumed segment holds a removed word: the test proves nothing"
    assert index.remove_documents([sha(4)])["cleaned"] is True
    assert outside_unused_space(index.path, WORDS) == [] and leaks(index.path, WORDS) == []
    assert compacted_holds(index.path, WORDS) == []
    whole(index.path)


def test_a_key_of_a_page_a_merge_dropped_that_an_old_removal_left_goes(tmp_path, monkeypatch):
    """The construction of stage E (an incremental merge drops pages from the front of a segment and FTS5 keeps their
    keys), removed the old way: the cleanup deletes those keys, without a rewrite of the whole table."""
    from test_p13_fts_trennschluessel import separators
    index = DocumentIndex(tmp_path, scope="public")
    put(index, 11, KEPT[:20])
    small_pages(index.path)
    db = sqlite3.connect(index.path, isolation_level=None)
    try:
        db.execute("PRAGMA secure_delete=ON")
        db.execute("INSERT INTO chunks_fts(chunks_fts, rank) VALUES ('automerge', 0)")
    finally:
        db.close()
    for n in range(4, 11):
        put(index, n, KEPT[(n - 4) * 30:(n - 3) * 30] if n < 10 else KEPT)
    for n in (1, 2, 3):
        put(index, n, GONE[(n - 1) * 80:n * 80])
    db = sqlite3.connect(index.path, isolation_level=None)
    try:
        db.execute("PRAGMA secure_delete=ON")
        db.execute("INSERT INTO chunks_fts(chunks_fts, rank) VALUES ('merge', 4)")     # one step of a merge
    finally:
        db.close()
    unmark(index.path)
    removed_before(index, [sha(1), sha(2), sha(3)], monkeypatch)
    dropped = {k for _, k, first in separators(index.path) if first is None and k[1:].decode() in GONE}
    assert dropped, "no dropped page has a key of a removed word: the test proves nothing"
    rebuilds = []
    real_step = DocumentIndex._step

    def watching(db, work):
        before = db.execute("SELECT count(*) FROM chunks_fts_data").fetchone()[0]
        result = real_step(db, work)
        if work.__name__ == "portion":
            rebuilds.append(db.execute("SELECT count(*) FROM chunks_fts_data").fetchone()[0] != before)
        return result
    monkeypatch.setattr(DocumentIndex, "_step", staticmethod(watching))
    assert index.remove_documents([sha(4)])["cleaned"] is True       # words of its own only beside the old keys
    assert not any(rebuilds)                                   # no rewrite of the whole table
    assert not {k for _, k, _ in separators(index.path)} & dropped
    assert leaks(index.path, GONE) == [] and stale(index.path) == []
    whole(index.path)


def test_a_capture_whose_documents_another_retrieval_keeps_does_not_clean(tmp_path, monkeypatch):
    """Only a removal that takes an indexed original out cleans: forgetting one of two captures of a document is no
    such removal (as for the conversion of Paket 11)."""
    index = from_before(tmp_path, monkeypatch)
    index.add_capture(sha(12), {"retrieval_id": "r12b", "provider": "local-file", "record_kind": "file",
                                "record_id": "copy.txt"})
    assert index.remove_capture("r12") == {"captures": 1, "documents": 0, "converted": False, "cleaned": False}
    assert not marked(index.path)
    assert index.remove_capture("r12b")["cleaned"] is True and marked(index.path)


# -- what each way says --------------------------------------------------------------------------------------

def _unmark_all(root, workspaces):
    from open_intelligence.cli_common import context
    for workspace in workspaces:
        path = context(root, workspace).document_index().path
        if path.exists():
            unmark(path)


def test_originals_delete_says_once_per_index_that_it_was_cleaned(tmp_path, capsys):
    from open_intelligence.acquisition import cli as acquisition_cli
    from test_p11_index_removal import WORD, process, store
    from open_intelligence.data.scope import WorkspaceRegistry
    root = tmp_path / "store"
    root.mkdir()
    WorkspaceRegistry(root).create("alpha", actor="tester", purpose="open-source-research", protection="standard")
    original = store(root)
    for workspace in (None, "alpha"):
        assert process(root, original.retrieval_id, workspace).status == "indexed"
    _unmark_all(root, (None, "alpha"))
    capsys.readouterr()
    assert acquisition_cli.main(["originals", "delete", original.retrieval_id, "--confirm", "--actor", "tester",
                                 "--store", str(root)]) == 0
    out = capsys.readouterr().out
    assert out.count("the document index was cleaned once") == 2 and "public: the document index was cleaned" in out
    assert str(root) not in out and WORD not in out


def test_deleting_a_text_version_says_it_in_german_in_the_command_and_the_redaktion(tmp_path):
    from open_intelligence.knowledge.labels import CLEANED_NOTE, deletion_notes
    from test_p11_index_removal import process, store
    from test_p11_text_deletion import delete, text_version
    from open_intelligence.cli_common import context
    from open_intelligence.data.scope import WorkspaceRegistry
    root = tmp_path / "store"
    root.mkdir()
    WorkspaceRegistry(root).create("alpha", actor="tester", purpose="open-source-research", protection="standard")
    original = store(root)
    for workspace in (None, "alpha"):
        assert process(root, original.retrieval_id, workspace).status == "indexed"
    _unmark_all(root, (None, "alpha"))
    result = delete(root, text_version(root, original))
    assert sorted(result["document_index_cleaned"]) == sorted(context(root, w).label for w in (None, "alpha"))
    notes = deletion_notes(result)
    assert CLEANED_NOTE.format(", ".join(result["document_index_cleaned"])) in notes
    assert all(str(root) not in note for note in notes)
    assert "Der Dokumentindex von" in CLEANED_NOTE and "einmal bereinigt" in CLEANED_NOTE


def test_rebuild_index_of_an_index_not_yet_converted_says_it_was_cleaned(tmp_path, capsys, monkeypatch):
    from open_intelligence.documents import cli as documents_cli
    from test_p11_index_removal import documents, older_indexes, stale as stale_original
    from open_intelligence.data.scope import WorkspaceRegistry
    root = tmp_path / "store"
    root.mkdir()
    WorkspaceRegistry(root).create("alpha", actor="tester", purpose="open-source-research", protection="standard")
    older_indexes(root)                     # before Paket 11: not converted, so 'rebuild' sets no mark
    stale_original(root, monkeypatch)
    capsys.readouterr()
    assert documents(root, "rebuild-index") == 0
    out = capsys.readouterr().out
    assert documents_cli.CLEANED in out and str(root) not in out
    assert documents(root, "rebuild-index") == 0
    assert documents_cli.CLEANED not in capsys.readouterr().out          # once only


def test_rebuild_index_says_it_when_it_removes_what_a_text_deletion_left(tmp_path, capsys, monkeypatch):
    """The other way rebuild-index removes: an original whose text version is deleted and whose removal from the index
    did not run."""
    from open_intelligence.documents import cli as documents_cli
    from open_intelligence.knowledge.store import KnowledgeStore
    from test_p11_index_removal import documents, older_indexes, process, store
    from test_p11_text_deletion import delete, text_version
    from open_intelligence.data.scope import WorkspaceRegistry
    root = tmp_path / "store"
    root.mkdir()
    WorkspaceRegistry(root).create("alpha", actor="tester", purpose="open-source-research", protection="standard")
    older_indexes(root)
    original = store(root)
    assert process(root, original.retrieval_id).status == "indexed"
    with monkeypatch.context() as patched:
        patched.setattr(KnowledgeStore, "_remove_derived_of", lambda self, original, swept: ([], [], []))
        delete(root, text_version(root, original))
    capsys.readouterr()
    assert documents(root, "rebuild-index", "--json") == 0
    report = json.loads(capsys.readouterr().out)
    assert report["removed_documents"] == 1 and report["removed_captures"] == 0 and report["index_cleaned"] is True

