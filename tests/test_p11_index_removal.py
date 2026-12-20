"""Paket 11 (#207), part A: removing an original from the document index.

The full-text table overwrites the entries of a deleted row at once (FTS5 'secure-delete'); a new index has it from
its creation, an older one is converted once, as a reported step of its first removal, never on opening. Chunks go
in small transactions, then the rows that say the original is indexed (captures, aborted runs, document row) in
one. A marker word of the removed original is nowhere in the bytes of the index file afterwards in these small cases,
also not after ``rebuild-index``, ``rebuild-index --reprocess`` or ``process --force``. That is no promise for every
file: SQLite can leave older copies of cells in unused page space when it rebuilds a page, which no deletion reaches
until ``knowledge compact`` (ADR-080 section 5, E1 of Paket 13; test_p13_verdichten). Synthetic data only, no
network.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import sqlite3

import pytest

from open_intelligence.acquisition import cli as acquisition_cli
from open_intelligence.acquisition.common import LOCAL_FILE, private_file_restrictions, public_restrictions
from open_intelligence.cli_common import context
from open_intelligence.core.foundation import Operation
from open_intelligence.data import scope as scopes, sqlite_schema
from open_intelligence.data.original_store import OperatorAuthority, OriginalRecord
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.documents import cli as documents_cli, index as index_module, service
from open_intelligence.documents.chunking import ChunkConfig
from open_intelligence.documents.extract import ExtractionConfig
from open_intelligence.documents.index import DocumentIndex

AUTHORITY = OperatorAuthority("tester", "open-source-research",
                              frozenset({Operation.READ, Operation.PERSIST, Operation.DELETE, Operation.PROCESS,
                                         Operation.REFERENCE}), "test")
MARKER = "qzvmarkierung"
TAIL = "4718205936"            # the end of the marker word: FTS5 keeps a term's prefix shared with its neighbour,
WORD = MARKER + TAIL           # never its end, so the end is what a byte search finds in the full-text segments
OTHER = "Kostendeckel der Altersvorsorge und Stellungnahme der Verbaende"


@dataclass
class Piece:
    chunk_id: str
    sequence: int
    text: str
    headings: tuple = ("Abschnitt",)
    pages: tuple = (1,)
    kinds: tuple = ("paragraph",)
    text_start: int | None = None
    text_end: int | None = None
    byte_range: tuple | None = None


def sha(n: int) -> str:
    return f"{n:064x}"


def document(chunks: int) -> dict:
    return {"content_type": "text/plain", "format": "text", "engine": "plain", "engine_version": "1", "status": "ok",
            "warnings": [], "byte_basis": "bytes", "pages": None, "configuration": {}, "processing_digest": "x",
            "duration_seconds": 0.0}


def put(index: DocumentIndex, n: int, *, chunks: int = 6, marked: bool = False, retrieval: str | None = None,
        version: str = "a") -> None:
    pieces = [Piece(f"{n}-{version}-{i}", i, f"{OTHER} {version} {i} " + (f"Text mit {WORD} Ende" if marked else
                                                                          "Text ohne Markierung"))
              for i in range(chunks)]
    index.replace(sha(n), document=document(chunks), chunks=pieces,
                  capture={"retrieval_id": retrieval or f"r{n}", "provider": "local-file", "record_kind": "file",
                           "record_id": f"f{n}.txt"})


def older_index(directory, scope: str = "public") -> DocumentIndex:
    """An index as one made before Paket 11 is: format 1 without 'secure-delete', brought to the current format
    by opening (which does not convert it)."""
    directory.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(directory / DocumentIndex.FILENAME, isolation_level=None)
    for statement in sqlite_schema.statements(index_module.SCHEMA):
        db.execute(statement)
    db.execute("INSERT INTO partition VALUES (1, ?)", (scope,))
    db.close()
    index = DocumentIndex(directory, scope=scope)
    assert index.documents() == [] and not index.secure()
    return index


def file_bytes(path) -> bytes:
    data = path.read_bytes()
    journal = path.with_name(path.name + "-journal")
    return data + (journal.read_bytes() if journal.exists() else b"")


def marked(path) -> dict:
    """Where the marker word still is: in the file bytes (whole or its end), as a full-text hit, as a chunk."""
    data = file_bytes(path)
    db = sqlite3.connect(path)
    try:
        hits = db.execute("SELECT count(*) FROM chunks_fts WHERE chunks_fts MATCH ?", (f'"{WORD}"',)).fetchone()[0]
        chunks = db.execute("SELECT count(*) FROM chunks WHERE text LIKE ?", (f"%{WORD}%",)).fetchone()[0]
    finally:
        db.close()
    return {"whole": data.count(WORD.encode()), "end": data.count(TAIL.encode()), "hits": hits, "chunks": chunks}


NONE = {"whole": 0, "end": 0, "hits": 0, "chunks": 0}


def checked(path) -> None:
    """The file and its full-text table are whole: SQLite's check and FTS5's check against the content (rank 1)."""
    db = sqlite3.connect(path, isolation_level=None)
    try:
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        db.execute("INSERT INTO chunks_fts(chunks_fts, rank) VALUES ('integrity-check', 1)")
    finally:
        db.close()


# -- secure from the start, converted once ----------------------------------------------------------------------

def test_a_new_index_overwrites_deleted_entries_from_its_creation(tmp_path):
    index = DocumentIndex(tmp_path, scope="public")
    put(index, 1, marked=True)
    assert index.secure() and index.make_secure() is False
    removed = index.remove_documents([sha(1)])
    assert removed == {"documents": 1, "captures": 1, "chunks": 6, "converted": False, "cleaned": False}
    assert marked(index.path) == NONE
    checked(index.path)


def test_an_older_index_is_not_converted_by_opening_or_reading(tmp_path):
    index = older_index(tmp_path)
    put(index, 1, marked=True)
    index.documents(), index.current(sha(1)), index.search(f'"{WORD}"', limit=5), index.chunks(sha(1))
    assert not index.secure()


@pytest.mark.parametrize("how", ["remove_documents", "remove_capture"])
def test_the_first_removal_converts_an_older_index_once_and_says_so(tmp_path, how):
    index = older_index(tmp_path)
    put(index, 1, marked=True)
    put(index, 2)
    put(index, 3)
    first = index.remove_documents([sha(2)]) if how == "remove_documents" else index.remove_capture("r2")
    assert first["converted"] is True and first["documents"] == 1 and index.secure()
    second = index.remove_documents([sha(3)]) if how == "remove_documents" else index.remove_capture("r3")
    assert second["converted"] is False and second["documents"] == 1
    assert [d["sha256"] for d in index.documents()] == [sha(1)]
    checked(index.path)


def test_text_replaced_before_the_conversion_leaves_no_phantom_and_no_bytes(tmp_path):
    """An older index keeps the entries of a replaced version in its segments; without the one 'optimize' of the
    conversion they would stay in the file and come back as phantom hits once 'secure-delete' is on."""
    index = older_index(tmp_path)
    for n in range(2, 12):
        put(index, n)
    put(index, 1, marked=True, version="a")
    put(index, 1, marked=True, version="b")      # processed again: the old entries stay in the segments
    for n in range(12, 16):
        put(index, n)
    assert marked(index.path)["hits"] == 6
    assert index.remove_documents([sha(1)])["converted"] is True
    assert marked(index.path) == NONE
    checked(index.path)
    assert len(index.search('"Altersvorsorge"', limit=100)) == 14 * 6   # the others are all still found


def test_an_original_processed_again_without_chunks_is_still_removed_from_a_converted_file(tmp_path):
    """Its earlier text may still be in the segments of an older index although no chunk holds it any more: a
    document row is enough for the conversion."""
    index = older_index(tmp_path)
    for n in range(2, 8):
        put(index, n)
    put(index, 1, marked=True)
    put(index, 1, chunks=0, version="b")
    assert marked(index.path)["end"]
    assert index.remove_documents([sha(1)]) == {"documents": 1, "captures": 1, "chunks": 0, "converted": True,
                                                "cleaned": True}
    assert marked(index.path) == NONE
    checked(index.path)


def test_an_older_index_that_holds_nothing_of_the_original_is_left_as_it_is(tmp_path):
    index = older_index(tmp_path)
    put(index, 2)
    index.record_abort(sha(1), retrieval_id="r1", engine="docling", code="time_limit", number=5)
    assert index.remove_documents([sha(1)])["converted"] is False and index.aborted(sha(1)) is None
    assert index.remove_capture("r9")["converted"] is False
    assert not index.secure() and index.current(sha(2))["chunk_count"] == 6


def test_until_the_conversion_succeeded_nothing_is_removed(tmp_path, monkeypatch):
    index = older_index(tmp_path)
    put(index, 1, marked=True)
    monkeypatch.setattr(index_module, "SECURE_ON", "INSERT INTO chunks_fts(chunks_fts, rank) VALUES ('kaputt', 1)")
    with pytest.raises(sqlite3.Error):
        index.remove_documents([sha(1)])
    with pytest.raises(sqlite3.Error):
        index.remove_capture("r1")
    monkeypatch.undo()
    assert not index.secure() and index.current(sha(1))["chunk_count"] == 6 and marked(index.path)["chunks"] == 6


def test_chunks_are_never_removed_from_an_index_that_is_not_converted(tmp_path):
    index = older_index(tmp_path)
    put(index, 1, marked=True)
    with index._db() as db, pytest.raises(RuntimeError, match="not converted"):
        DocumentIndex._remove_chunks(db, sha(1))
    assert marked(index.path)["chunks"] == 6


# -- what goes, what stays -----------------------------------------------------------------------------------------

def test_removing_an_original_takes_its_chunks_vectors_captures_aborts_and_row_and_nothing_else(tmp_path):
    index = DocumentIndex(tmp_path, scope="public")
    put(index, 1, marked=True)
    put(index, 2)
    index.add_capture(sha(1), {"retrieval_id": "r1b", "provider": "local-file", "record_kind": "file",
                               "record_id": "copy.txt"})
    index.record_abort(sha(1), retrieval_id="r1c", engine="docling", code="time_limit", number=5)
    with index._db() as db:
        db.execute("INSERT INTO embedding_model VALUES (1, 'm', 'd', 2, '{}', 'now')")
        db.execute("INSERT INTO embeddings SELECT id, x'0000803f00000000' FROM chunks")
    assert index.holds_any([sha(1), sha(2), sha(3)]) == [sha(1), sha(2)]
    removed = index.remove_documents([sha(1), sha(1)])
    assert removed == {"documents": 1, "captures": 2, "chunks": 6, "converted": False, "cleaned": False}
    assert index.holds_any([sha(1)]) == [] and index.aborted(sha(1)) is None
    with index._db() as db:
        assert db.execute("SELECT count(*) FROM embeddings").fetchone()[0] == 6     # those of the other original
    assert [d["sha256"] for d in index.documents()] == [sha(2)] and len(index.chunks(sha(2))) == 6
    assert marked(index.path) == NONE
    checked(index.path)


def test_a_capture_that_another_retrieval_shares_keeps_the_document(tmp_path):
    index = DocumentIndex(tmp_path, scope="public")
    put(index, 1, marked=True)
    index.add_capture(sha(1), {"retrieval_id": "r1b", "provider": "local-file", "record_kind": "file",
                               "record_id": "copy.txt"})
    assert index.remove_capture("r1") == {"captures": 1, "documents": 0, "converted": False, "cleaned": False}
    assert index.current(sha(1))["chunk_count"] == 6 and len(index.chunks(sha(1))) == 6
    assert index.remove_capture("r1b") == {"captures": 1, "documents": 1, "converted": False, "cleaned": False}
    assert index.holds_any([sha(1)]) == [] and marked(index.path) == NONE


def test_an_index_that_does_not_exist_is_not_created_by_a_removal(tmp_path):
    index = DocumentIndex(tmp_path / "nichts", scope="public")
    assert index.remove_documents([sha(1)]) == {"documents": 0, "captures": 0, "chunks": 0, "converted": False,
                                                "cleaned": False}
    assert index.remove_capture("r1")["documents"] == 0 and index.holds_any([sha(1)]) == []
    assert not index.exists() and index.make_secure() is False


# -- small transactions; the rows that find it go last -------------------------------------------------------------

def test_chunks_go_in_small_transactions_with_a_pause_between_them(tmp_path, monkeypatch):
    index = DocumentIndex(tmp_path, scope="public")
    put(index, 1, chunks=40, marked=True)
    pauses = []
    monkeypatch.setattr(index_module, "STEP_SECONDS", 0.0)       # one row per transaction
    monkeypatch.setattr(index_module.time, "sleep", lambda seconds: pauses.append(seconds))
    assert index.remove_documents([sha(1)])["chunks"] == 40
    assert len(pauses) == 40 and set(pauses) == {index_module.PAUSE_SECONDS}
    assert marked(index.path) == NONE


def test_a_step_ends_after_its_time(tmp_path, monkeypatch):
    """With the default limit, a transaction ends once its time is up (a slow clock: every read adds 0.03 s)."""
    index = DocumentIndex(tmp_path, scope="public")
    put(index, 1, chunks=30)
    now = [0.0]

    def clock():
        now[0] += 0.03
        return now[0]
    pauses = []
    monkeypatch.setattr(index_module.time, "monotonic", clock)
    monkeypatch.setattr(index_module.time, "sleep", lambda seconds: pauses.append(seconds))
    assert index.remove_documents([sha(1)])["chunks"] == 30
    assert 6 <= len(pauses) <= 15       # about four rows per transaction of 0.1 s


@pytest.mark.parametrize("how", ["remove_capture", "remove_documents"])
def test_a_removal_stopped_after_the_chunks_is_found_again_and_finished(tmp_path, monkeypatch, how):
    index = DocumentIndex(tmp_path, scope="public")
    put(index, 1, marked=True)
    put(index, 2)
    real = DocumentIndex._remove_chunks

    def stop(db, sha256_hex):
        real(db, sha256_hex)
        raise KeyboardInterrupt      # the process ends after the chunks went, before the rows that find it
    monkeypatch.setattr(DocumentIndex, "_remove_chunks", staticmethod(stop))
    with pytest.raises(KeyboardInterrupt):
        index.remove_capture("r1") if how == "remove_capture" else index.remove_documents([sha(1)])
    monkeypatch.undo()
    assert [c["retrieval_id"] for c in index.documents()[0]["captures"]] == ["r1"]   # still found by its capture
    assert index.holds_any([sha(1)]) == [sha(1)]
    done = index.remove_capture("r1") if how == "remove_capture" else index.remove_documents([sha(1)])
    assert done["documents"] == 1
    assert [d["sha256"] for d in index.documents()] == [sha(2)] and marked(index.path) == NONE
    checked(index.path)


# -- the commands: originals delete, rebuild-index, process ----------------------------------------------------------

HTML = (f"<html><body><h1>Bericht</h1><p>Die Stellungnahme nennt {WORD} als Beispiel.</p>"
        f"<h2>Weiter</h2><p>{OTHER} und {WORD} noch einmal.</p></body></html>").encode()


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setattr("socket.socket.connect", lambda *a, **k: pytest.fail("a test tried to reach the network"))
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("alpha", actor="tester", purpose="open-source-research", protection="standard")
    return root


def store(root, workspace=None):
    ctx = context(root, workspace)
    record = OriginalRecord(HTML, "sec" if workspace is None else LOCAL_FILE, "document", "doc.html",
                            "https://example.test/doc.html", "https://example.test/doc.html",
                            "2026-12-19T10:00:00+00:00", "text/html", 200, {})
    restrictions = public_restrictions() if workspace is None else private_file_restrictions()
    return ctx.originals().put(record, restrictions=restrictions, authority=AUTHORITY).retrieval


def process(root, rid, workspace=None, force=False):
    return service.process(context(root, workspace), rid, authority=AUTHORITY, extraction=ExtractionConfig(),
                           chunking=ChunkConfig(), force=force)


def documents(root, *argv, workspace=None):
    return documents_cli.main(list(argv) + ["--actor", "tester", "--store", str(root)]
                              + (["--workspace", workspace] if workspace else []))


def older_indexes(root):
    """The public index and alpha's as indexes made before Paket 11 have them (not converted)."""
    for workspace in (None, "alpha"):
        ctx = context(root, workspace)
        older_index(ctx.directory, ctx.scope)


def index_paths(root):
    return [context(root, w).document_index().path for w in (None, "alpha")]


@pytest.mark.parametrize("older", [True, False], ids=["older-index", "new-index"])
def test_originals_delete_leaves_no_marker_in_any_index_also_after_rebuild_and_reprocessing(root, capsys, older):
    if older:
        older_indexes(root)
    original = store(root)
    for workspace in (None, "alpha"):
        assert process(root, original.retrieval_id, workspace).status == "indexed"
        assert process(root, original.retrieval_id, workspace, force=True).status == "indexed"
    assert all(marked(path)["hits"] for path in index_paths(root))
    capsys.readouterr()
    assert acquisition_cli.main(["originals", "delete", original.retrieval_id, "--confirm", "--json", "--actor",
                                 "tester", "--store", str(root)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert [{k: s["document_index"][k] for k in ("captures", "documents", "converted")} for s in report["scopes"]] \
        == [{"captures": 1, "documents": 1, "converted": older}] * 2
    for path in index_paths(root):
        assert marked(path) == NONE
        checked(path)
    for workspace in (None, "alpha"):
        assert documents(root, "rebuild-index", workspace=workspace) == 0
        assert documents(root, "rebuild-index", "--reprocess", workspace=workspace) == 0
        assert process(root, original.retrieval_id, workspace, force=True).status == "refused"
    for path in index_paths(root):
        assert marked(path) == NONE
        checked(path)


def test_originals_delete_says_in_its_text_that_an_index_was_converted(root, capsys):
    older_indexes(root)
    original = store(root)
    assert process(root, original.retrieval_id).status == "indexed"
    capsys.readouterr()
    assert acquisition_cli.main(["originals", "delete", original.retrieval_id, "--confirm", "--actor", "tester",
                                 "--store", str(root)]) == 0
    out = capsys.readouterr().out
    assert out.count("the document index was converted once") == 1 and "public: the document index" in out
    assert str(root) not in out and WORD not in out


def stale(root, monkeypatch, workspace=None):
    """An indexed original whose cleanup failed in the index: rebuild-index is what removes it."""
    original = store(root, workspace)
    assert process(root, original.retrieval_id, workspace).status == "indexed"
    with monkeypatch.context() as patched:
        for name in ("remove_capture", "remove_documents"):
            patched.setattr(DocumentIndex, name, lambda *a, **k: (_ for _ in ()).throw(OSError("disk full")))
        assert acquisition_cli.main(["originals", "delete", original.retrieval_id, "--confirm", "--actor", "tester",
                                     "--store", str(root)] + (["--workspace", workspace] if workspace else [])) \
            == acquisition_cli.FAILED
    return original


@pytest.mark.parametrize("workspace", [None, "alpha"], ids=["public", "workspace"])
def test_rebuild_index_removes_under_the_exclusive_deletion_lock_and_reports_the_conversion(root, capsys,
                                                                                         monkeypatch, workspace):
    older_indexes(root)
    stale(root, monkeypatch, workspace)
    path = context(root, workspace).document_index().path
    assert marked(path)["hits"]
    held = []
    real = DocumentIndex.remove_capture

    def watched(self, retrieval_id):
        held.append(scopes.holds_deletion_lock(root, exclusive=True))
        return real(self, retrieval_id)
    monkeypatch.setattr(DocumentIndex, "remove_capture", watched)
    capsys.readouterr()
    assert documents(root, "rebuild-index", "--json", workspace=workspace) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["removed_documents"] == 1 and report["index_converted"] is True and held == [True]
    assert marked(path) == NONE
    checked(path)
    assert documents(root, "rebuild-index", workspace=workspace) == 0
    out = capsys.readouterr().out
    assert "converted" not in out and WORD not in out           # converted once only


def test_rebuild_index_says_in_its_text_that_the_index_was_converted(root, capsys, monkeypatch):
    older_indexes(root)
    stale(root, monkeypatch)
    capsys.readouterr()
    assert documents(root, "rebuild-index") == 0
    out = capsys.readouterr().out
    assert documents_cli.CONVERTED in out and str(root) not in out


def test_a_removal_in_rebuild_index_is_refused_while_this_thread_holds_the_lock_only_shared(root):
    ctx = context(root, None)
    with scopes.deletion_lock(root, exclusive=False), pytest.raises(RuntimeError, match="exclusive"):
        with service._deleting(ctx):
            pass
    with scopes.deletion_lock(root, exclusive=True):
        with service._deleting(ctx):        # held already: not taken twice (that would wait for itself)
            assert scopes.holds_deletion_lock(root, exclusive=True)
