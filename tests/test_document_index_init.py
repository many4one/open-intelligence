"""#171: concurrent creation and upgrade of the document index (``documents.sqlite3``).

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


def test_parallel_openers_upgrade_a_version_1_index_once(tmp_path):
    def version_1(db):
        for statement in index_module.STEPS[0][1]:
            db.execute(statement)
        db.execute("INSERT INTO partition VALUES (1, ?)", (SCOPE,))
        db.execute("PRAGMA user_version = 1")

    errors = open_while_locked(tmp_path, version_1)
    assert errors == []
    assert version(tmp_path / DocumentIndex.FILENAME) == FORMAT_VERSION
    assert {"embedding_model", "embeddings"} <= tables(tmp_path / DocumentIndex.FILENAME)


def test_a_failed_initialization_leaves_no_half_created_schema(tmp_path, monkeypatch):
    path = tmp_path / DocumentIndex.FILENAME
    broken = (index_module.STEPS[0], (2, [*index_module.STEPS[1][1], "CREATE TABLE embeddings (x)"]))
    monkeypatch.setattr(index_module, "STEPS", broken)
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
        assert errors == [], errors
        assert version(directory / DocumentIndex.FILENAME) == FORMAT_VERSION


def test_two_background_imports_in_parallel_both_get_text_and_index(root, data):
    """The Redaktion case of #171: two uploads start two background jobs on a workspace whose index does not
    exist yet; both finish with a text version and search index."""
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
