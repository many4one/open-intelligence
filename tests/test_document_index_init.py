"""#171 (taken over from PR #172): concurrent creation and upgrade of the document index (``documents.sqlite3``).

Two openers that both saw an old ``user_version`` used to create the same tables twice ("table partition
already exists", "table embedding_model already exists"). The version is now read inside the one write
transaction that creates or upgrades the schema. These tests hold the write lock from outside until every
opener has read the file and is waiting, so the old race is reproduced deterministically, not by chance.
"""

import sqlite3
import threading
import time

import pytest

from open_intelligence.documents import index as index_module
from open_intelligence.documents.index import FORMAT_VERSION, DocumentIndex

from schema_children import _plain
from test_redaktion import client, csrf, data, root  # noqa: F401 - fixtures
from test_redaktion_sources import finish, upload

SCOPE = "public"
OPENERS = 4


def opened(directory, scope=SCOPE):
    """Open (and so create or upgrade) the index, as every writing call does."""
    with DocumentIndex(directory, scope=scope)._db(create=True):
        pass


def tables(path) -> set[str]:
    with sqlite3.connect(path) as db:
        return {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type IN ('table', 'trigger')")}


def version(path) -> int:
    with sqlite3.connect(path) as db:
        return db.execute("PRAGMA user_version").fetchone()[0]


def open_while_locked(tmp_path, prepare) -> list[BaseException]:
    """Open the index from several threads while another connection holds the write lock; release it once
    all of them are waiting. Returns the errors the openers raised."""
    path = tmp_path / DocumentIndex.FILENAME
    holder = sqlite3.connect(path, isolation_level=None)
    prepare(holder)
    holder.execute("BEGIN IMMEDIATE")
    errors, started = [], threading.Barrier(OPENERS + 1)

    def opener():
        started.wait()
        try:
            opened(tmp_path)
        except BaseException as error:  # noqa: BLE001 - collected and asserted below
            errors.append(error)

    threads = [threading.Thread(target=opener) for _ in range(OPENERS)]
    for t in threads:
        t.start()
    started.wait()
    time.sleep(0.5)  # every opener has read the file and waits for the write lock (busy timeout is 5 s)
    holder.execute("ROLLBACK")
    holder.close()
    for t in threads:
        t.join(timeout=30)
    assert not any(t.is_alive() for t in threads)
    return errors


def test_parallel_openers_create_a_new_index_once(tmp_path):
    errors = open_while_locked(tmp_path, lambda db: None)
    assert errors == []
    path = tmp_path / DocumentIndex.FILENAME
    assert version(path) == FORMAT_VERSION
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT singleton, scope FROM partition").fetchall() == [(1, SCOPE)]
    assert {"partition", "documents", "captures", "chunks", "chunks_fts", "chunks_insert", "chunks_delete",
            "embedding_model", "embeddings"} <= tables(path)


def version_1(db):
    """The schema of format 1 with its partition row, as an index of that format has it."""
    for statement in _plain(index_module.SCHEMA):
        db.execute(statement)
    db.execute("INSERT INTO partition VALUES (1, ?)", (SCOPE,))
    db.execute("PRAGMA user_version = 1")


def broken_upgrade(monkeypatch):
    """The step to format 2 fails on its last statement (a table it has just created)."""
    monkeypatch.setattr(index_module, "EMBEDDING_SCHEMA", index_module.EMBEDDING_SCHEMA.replace(
        "PRAGMA user_version = 2;", "CREATE TABLE embeddings (x);\nPRAGMA user_version = 2;"))


def test_parallel_openers_upgrade_a_version_1_index_once(tmp_path):
    errors = open_while_locked(tmp_path, version_1)
    assert errors == []
    assert version(tmp_path / DocumentIndex.FILENAME) == FORMAT_VERSION
    assert {"embedding_model", "embeddings"} <= tables(tmp_path / DocumentIndex.FILENAME)


def test_readers_and_creators_in_parallel_on_a_new_index(tmp_path):
    """Pages read (``documents``, ``current``, ``search``) while a job creates the index: nobody fails, and
    every reader sees a complete, empty index."""
    path = tmp_path / DocumentIndex.FILENAME
    holder = sqlite3.connect(path, isolation_level=None)
    holder.execute("BEGIN IMMEDIATE")
    results, errors, started = [], [], threading.Barrier(7)
    index = DocumentIndex(tmp_path, scope=SCOPE)
    calls = [lambda: opened(tmp_path), lambda: opened(tmp_path), lambda: opened(tmp_path),
             index.documents, lambda: index.current("a" * 64), index.documents,
             lambda: index.search('"reform"', limit=5)]

    def run(call):
        started.wait()
        try:
            results.append(call())
        except BaseException as error:  # noqa: BLE001
            errors.append(error)

    threads = [threading.Thread(target=run, args=(call,)) for call in calls[:6]]
    for t in threads:
        t.start()
    started.wait()
    time.sleep(0.5)
    holder.execute("ROLLBACK")
    holder.close()
    for t in threads:
        t.join(timeout=30)
    assert not any(t.is_alive() for t in threads)
    assert errors == []
    assert [r for r in results if r not in (None, [])] == []
    assert calls[6]() == [] and version(path) == FORMAT_VERSION


def version_1_with_a_document(tmp_path):
    """A version-1 index holding one document with a capture, as an index of that format had it."""
    path = tmp_path / DocumentIndex.FILENAME
    db = sqlite3.connect(path, isolation_level=None)
    version_1(db)
    db.execute("INSERT INTO documents VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
               ("d" * 64, "text/plain", "text", "plain", "1", "ok", "[]", "bytes", None, "{}", "x", 0, "now", None))
    db.execute("INSERT INTO captures VALUES (?,?,?,?,?)", ("d" * 64, "r1", "local-file", "file", "a.txt"))
    db.close()
    return path


def test_parallel_upgrade_keeps_documents_and_captures(tmp_path):
    path = version_1_with_a_document(tmp_path)
    assert open_while_locked(tmp_path, lambda db: None) == []
    assert version(path) == FORMAT_VERSION
    assert [d["sha256"] for d in DocumentIndex(tmp_path, scope=SCOPE).documents()] == ["d" * 64]
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT retrieval_id FROM captures").fetchall() == [("r1",)]


def test_a_failed_upgrade_leaves_the_version_1_index_as_it_was(tmp_path, monkeypatch):
    path = version_1_with_a_document(tmp_path)
    before = tables(path)
    broken_upgrade(monkeypatch)
    with pytest.raises(sqlite3.OperationalError):
        opened(tmp_path)
    assert version(path) == 1 and tables(path) == before  # no embedding table without its version
    monkeypatch.undo()
    opened(tmp_path)
    assert version(path) == FORMAT_VERSION
    assert [d["sha256"] for d in DocumentIndex(tmp_path, scope=SCOPE).documents()] == ["d" * 64]


def test_a_failed_initialization_leaves_no_half_created_schema(tmp_path, monkeypatch):
    path = tmp_path / DocumentIndex.FILENAME
    broken_upgrade(monkeypatch)
    with pytest.raises(sqlite3.OperationalError):
        opened(tmp_path)
    # the first step is rolled back with the failing second one: nothing of either remains
    assert version(path) == 0 and tables(path) == set()
    monkeypatch.undo()
    opened(tmp_path)
    assert version(path) == FORMAT_VERSION


def test_an_index_of_another_scope_is_still_refused_after_a_concurrent_creation(tmp_path):
    assert open_while_locked(tmp_path, lambda db: None) == []
    with pytest.raises(Exception, match="another scope"):
        opened(tmp_path, scope="private:" + "a" * 32)


def test_many_threads_on_many_new_indexes(tmp_path):
    """Load test without the external lock: threads start together on fresh indexes, round after round."""
    for round_ in range(10):
        directory = tmp_path / str(round_)
        errors, start = [], threading.Barrier(8)

        def opener():
            start.wait()
            try:
                opened(directory)
            except BaseException as error:  # noqa: BLE001
                errors.append(error)

        threads = [threading.Thread(target=opener) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)
        assert not any(t.is_alive() for t in threads)
        assert errors == [], errors
        assert version(directory / DocumentIndex.FILENAME) == FORMAT_VERSION


def test_two_background_imports_in_parallel_both_get_text_and_index(root, data, monkeypatch):
    """The Redaktion case of #171: two uploads start two background jobs on a workspace whose index does not
    exist yet; both finish with a text version and search index. The jobs are held until both have started, so
    their processing (which creates the index) runs at the same time."""
    from open_intelligence.documents import service as documents_service
    real, together = documents_service.process, threading.Barrier(2, timeout=20)

    def process_together(*args, **kwargs):
        together.wait()
        return real(*args, **kwargs)
    monkeypatch.setattr(documents_service, "process", process_together)
    from open_intelligence.cli_common import context
    assert not (context(root, "fall").directory / DocumentIndex.FILENAME).exists()  # the jobs create it
    c = client(root)
    page = c.get("/quellen").text
    first = upload(c, page, "erstes.txt", b"Erstes Gutachten zur Reform der Altersvorsorge.", titel="Erstes")
    page = c.get("/quellen").text
    second = upload(c, page, "zweites.txt", b"Zweites Gutachten zur Reform der Altersvorsorge.", titel="Zweites")
    for response in (first, second):
        shown, location = finish(c, response)
        assert "Aufgenommen" in location, shown.text
        assert "Textfassung bereit" in shown.text and "Abschnitte im Suchindex" in shown.text, shown.text
        assert "nicht fertig" not in shown.text
