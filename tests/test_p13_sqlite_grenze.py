"""The document index needs SQLite 3.46.1 (owner decision of 20.12.2026, Weg A).

FTS5 'secure-delete' of SQLite up to 3.46.0 damages the full-text index when it deletes rows from an index of several
segments (fixed in 3.46.1). Below 3.46.1 no document index is made, none is converted or cleaned, and nothing is removed
from one, also not from an index made with a newer SQLite; the file stays as it was and a deletion stays open.
Reading and searching still work (from 3.42 on; FTS5 before 3.42 cannot read an index from which anything was removed,
see docs/documents.md). With 3.46.1 everything runs.
"""
from __future__ import annotations

import pytest

from open_intelligence.acquisition import deletion
from open_intelligence.cli_common import context
from open_intelligence.documents import index as index_module
from open_intelligence.documents.index import DocumentIndex

from test_p11_index_removal import (AUTHORITY, NONE, WORD, checked, file_bytes, marked, older_index, process, put,
                                    root, sha, store)  # noqa: F401  (root is a fixture)

REFUSED = r"SQLite 3\.46\.1 or newer.*can damage the index.*3\.46\.0\. Nothing was made or removed"


def old(monkeypatch):
    monkeypatch.setattr(index_module, "sqlite_version", lambda: (3, 46, 0))


def fixed(monkeypatch):
    monkeypatch.setattr(index_module, "sqlite_version", lambda: (3, 46, 1))


def several(index: DocumentIndex) -> None:
    for n in range(2, 8):
        put(index, n)
    put(index, 1, marked=True)


def test_no_index_is_made_below_3_46_1_and_one_is_with_it(tmp_path, monkeypatch):
    old(monkeypatch)
    with pytest.raises(RuntimeError, match=REFUSED):
        put(DocumentIndex(tmp_path / "neu", scope="public"), 1)
    assert not (tmp_path / "neu" / DocumentIndex.FILENAME).exists()
    fixed(monkeypatch)
    index = DocumentIndex(tmp_path / "neu", scope="public")
    put(index, 1)
    assert index.secure() and index.current(sha(1))["chunk_count"] == 6


def test_an_older_index_is_not_converted_below_3_46_1_and_is_with_it(tmp_path, monkeypatch):
    index = older_index(tmp_path)
    several(index)
    before = file_bytes(index.path)
    old(monkeypatch)
    for remove in (lambda: index.remove_documents([sha(1)]), lambda: index.remove_capture("r1"),
                   lambda: index.make_secure()):
        with pytest.raises(RuntimeError, match=REFUSED):
            remove()
        assert file_bytes(index.path) == before
    assert not index.secure() and index.holds_any([sha(1)]) == [sha(1)]
    assert len(index.search(f'"{WORD}"', limit=10)) == 6           # reading still works
    fixed(monkeypatch)
    assert index.remove_documents([sha(1)])["converted"] is True
    assert marked(index.path) == NONE
    checked(index.path)


@pytest.mark.parametrize("how", ["remove_documents", "remove_capture"])
def test_nothing_is_removed_below_3_46_1_from_an_index_made_with_a_newer_sqlite(tmp_path, monkeypatch, how):
    index = DocumentIndex(tmp_path, scope="public")
    several(index)
    assert index.secure()
    before = file_bytes(index.path)
    old(monkeypatch)

    def remove():
        return index.remove_documents([sha(1)]) if how == "remove_documents" else index.remove_capture("r1")
    with pytest.raises(RuntimeError, match=REFUSED):
        remove()
    assert file_bytes(index.path) == before and index.holds_any([sha(1)]) == [sha(1)]
    fixed(monkeypatch)
    assert remove()["documents"] == 1
    assert index.holds_any([sha(1)]) == [] and marked(index.path) == NONE
    checked(index.path)


def test_an_original_is_not_indexed_again_below_3_46_1(tmp_path, monkeypatch):
    """Processing an original again deletes its earlier chunks from the full-text table."""
    index = DocumentIndex(tmp_path, scope="public")
    several(index)
    before = file_bytes(index.path)
    old(monkeypatch)
    with pytest.raises(RuntimeError, match=REFUSED):
        put(index, 1, version="b")
    assert file_bytes(index.path) == before
    put(index, 8)                                   # a new original deletes nothing: it is added
    assert index.current(sha(8))["chunk_count"] == 6
    fixed(monkeypatch)
    put(index, 1, version="b")
    assert marked(index.path) == NONE
    checked(index.path)


def test_a_deletion_below_3_46_1_stays_open_and_is_finished_with_it(root, monkeypatch):
    original = store(root)
    assert process(root, original.retrieval_id).status == "indexed"
    index = context(root, None).document_index()
    before = file_bytes(index.path)
    old(monkeypatch)
    done = deletion.delete_original(context(root, None), AUTHORITY, original.retrieval_id, actor="tester")
    assert not done.complete
    errors = [e for scope in done.as_dict()["scopes"] for e in scope["errors"]]
    assert any(e.startswith("document index: RuntimeError: the document index needs SQLite 3.46.1") for e in errors)
    assert [e["retrieval_id"] for e in deletion.pending(root)] == [original.retrieval_id]
    assert index.holds_any([original.sha256]) == [original.sha256] and file_bytes(index.path) == before
    fixed(monkeypatch)
    finished = deletion.purge_pending(context(root, None), AUTHORITY, actor="tester")
    assert all(d.complete for d in finished), [d.as_dict() for d in finished]
    assert deletion.pending(root) == [] and index.holds_any([original.sha256]) == []
    assert marked(index.path) == NONE
    checked(index.path)


@pytest.mark.parametrize("step", ["_remove_chunks", "_clean_old_separators"])
def test_every_step_that_writes_the_full_text_table_refuses_below_3_46_1_by_itself(tmp_path, monkeypatch, step):
    """The removal and the one cleanup check the version themselves, not only through the conversion before them."""
    index = DocumentIndex(tmp_path, scope="public")
    several(index)
    with index._db() as db:
        db.execute("DELETE FROM chunks_fts_config WHERE k = 'oi-separators'")     # the cleanup would be due
    before = file_bytes(index.path)
    old(monkeypatch)
    with index._db() as db, pytest.raises(RuntimeError, match=REFUSED):
        if step == "_remove_chunks":
            DocumentIndex._remove_chunks(db, sha(1))
        else:
            DocumentIndex._clean_old_separators(db)
    assert file_bytes(index.path) == before


def test_an_indexed_original_processed_again_below_3_46_1_is_refused_before_its_extraction(root, monkeypatch):
    """Review F3: the refusal comes at once, as an outcome, not after a long extraction."""
    from open_intelligence.documents import service
    original = store(root)
    assert process(root, original.retrieval_id).status == "indexed"
    index = context(root, None).document_index()
    before = file_bytes(index.path)
    old(monkeypatch)
    extract = service.extract

    def not_reached(*args, **kwargs):
        raise AssertionError("extracted although the index refuses")
    monkeypatch.setattr(service, "extract", not_reached)
    refused = process(root, original.retrieval_id, force=True)
    assert refused.status == "refused" and "SQLite 3.46.1 or newer" in refused.message
    assert file_bytes(index.path) == before
    fixed(monkeypatch)
    monkeypatch.setattr(service, "extract", extract)
    assert process(root, original.retrieval_id, force=True).status == "indexed"
    checked(index.path)


def test_an_original_with_only_a_kept_abort_is_not_removed_below_3_46_1_either(tmp_path, monkeypatch):
    """Review F2, accepted and documented: the refusal covers every removal, also one that deletes no row of the
    full-text table."""
    index = DocumentIndex(tmp_path, scope="public")
    several(index)
    index.record_abort(sha(9), retrieval_id="r9", engine="docling", code="time_limit", number=60)
    assert index.holds_any([sha(9)]) == [sha(9)]
    before = file_bytes(index.path)
    old(monkeypatch)
    with pytest.raises(RuntimeError, match=REFUSED):
        index.remove_documents([sha(9)])
    assert file_bytes(index.path) == before and index.holds_any([sha(9)]) == [sha(9)]
    fixed(monkeypatch)
    index.remove_documents([sha(9)])
    assert index.holds_any([sha(9)]) == []
    checked(index.path)
