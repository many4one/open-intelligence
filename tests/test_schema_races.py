"""#169: several threads that open the same SQLite database at once create or migrate it exactly once. The
schema version is read again inside the write transaction; no step runs twice; nobody fails. Processes:
``test_store_schema_processes``; the same with the write lock held from outside until every opener waits
(taken over from PR #172): ``test_store_schema_concurrency`` and ``test_document_index_init``."""

import sqlite3
import threading

import pytest

from open_intelligence.cli_common import context
from open_intelligence.data import sqlite_schema
from open_intelligence.data.original_store import StoreError
from schema_children import KINDS, LEGACY, check, open_store, prepare

CASES = [(kind, False) for kind in KINDS] + [(kind, True) for kind in LEGACY]
IDS = [f"{kind}-{'alt' if legacy else 'neu'}" for kind, legacy in CASES]


def together(count: int, action) -> list[str]:
    """Run ``action(n)`` in ``count`` threads released at the same moment; the failures as text."""
    barrier, errors = threading.Barrier(count), []

    def run(n):
        try:
            barrier.wait(30)
            action(n)
        except BaseException as error:  # noqa: BLE001 - every failure is reported
            errors.append(f"{type(error).__name__}: {error}")
    threads = [threading.Thread(target=run, args=(n,)) for n in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(60)
    assert not any(thread.is_alive() for thread in threads)  # everyone has ended: no opener hangs
    return errors


@pytest.mark.parametrize("kind,legacy", CASES, ids=IDS)
def test_threads_opening_the_same_database_at_once(tmp_path, kind, legacy):
    for attempt in range(8):
        root = tmp_path / f"store{attempt}"
        prepare(root, kind, legacy)
        assert together(6, lambda n: open_store(root, kind, legacy)) == []
        check(root, kind, legacy)
        open_store(root, kind, legacy)  # and again: nothing left to do, nothing changes
        check(root, kind, legacy)


# -- the procedure itself ---------------------------------------------------------------------------------

def _connect(path):
    return sqlite3.connect(path, timeout=10, isolation_level=None, check_same_thread=False)


def test_the_version_is_read_again_inside_the_write_transaction_and_no_step_runs_twice(tmp_path):
    path = tmp_path / "db.sqlite3"
    inside, go, runs = threading.Event(), threading.Event(), []

    def slow_step(db):
        runs.append("create")
        db.execute("CREATE TABLE things (id INTEGER PRIMARY KEY)")
        db.execute("PRAGMA user_version = 1")
        inside.set()
        go.wait(20)  # the other opener has read version 0 by now and waits for the write lock

    def second_step(db):
        runs.append("add")
        db.execute("ALTER TABLE things ADD COLUMN name TEXT")
        db.execute("PRAGMA user_version = 2")
    steps = {0: slow_step, 1: second_step}
    first, second = _connect(path), _connect(path)
    assert sqlite_schema.version(second) == 0  # the hint the second opener starts from
    errors = []

    def open_first():
        try:
            sqlite_schema.upgrade(first, 2, steps, unknown=ValueError)
        except BaseException as error:  # noqa: BLE001
            errors.append(error)

    def open_second():
        try:
            inside.wait(20)
            sqlite_schema.upgrade(second, 2, steps, unknown=ValueError)
        except BaseException as error:  # noqa: BLE001
            errors.append(error)
    threads = [threading.Thread(target=open_first), threading.Thread(target=open_second)]
    for thread in threads:
        thread.start()
    inside.wait(20)
    go.set()
    for thread in threads:
        thread.join(30)
    assert not any(thread.is_alive() for thread in threads)
    assert errors == [] and runs == ["create", "add"]  # each step once, by whoever held the lock
    assert sqlite_schema.version(second) == 2 and not first.in_transaction and not second.in_transaction
    first.close()
    second.close()


def test_a_failing_step_leaves_the_database_as_it_was_and_a_later_open_completes_it(tmp_path):
    db = _connect(tmp_path / "db.sqlite3")
    sqlite_schema.upgrade(db, 1, {0: "CREATE TABLE a (x);\nINSERT INTO a VALUES (1);\nPRAGMA user_version = 1;\n"},
                   unknown=ValueError)
    broken = {1: "ALTER TABLE a ADD COLUMN y;\nINSERT INTO no_such_table VALUES (1);\nPRAGMA user_version = 2;\n"}
    with pytest.raises(sqlite3.OperationalError):
        sqlite_schema.upgrade(db, 2, broken, unknown=ValueError)
    assert sqlite_schema.version(db) == 1 and not db.in_transaction
    assert [r[1] for r in db.execute("PRAGMA table_info(a)")] == ["x"]  # the half-done step is undone
    sqlite_schema.upgrade(db, 2, {1: "ALTER TABLE a ADD COLUMN y;\nPRAGMA user_version = 2;\n"}, unknown=ValueError)
    assert sqlite_schema.version(db) == 2 and db.execute("SELECT x, y FROM a").fetchall() == [(1, None)]
    db.close()


def test_an_unknown_version_and_a_step_that_does_not_advance_are_refused(tmp_path):
    db = _connect(tmp_path / "db.sqlite3")
    db.execute("PRAGMA user_version = 9")
    with pytest.raises(ValueError, match="9"):
        sqlite_schema.upgrade(db, 2, {0: "PRAGMA user_version = 2;\n"}, unknown=lambda v: ValueError(f"unknown {v}"))
    db.execute("PRAGMA user_version = 0")
    with pytest.raises(RuntimeError, match="did not raise"):
        sqlite_schema.upgrade(db, 2, {0: "CREATE TABLE a (x);\n"}, unknown=ValueError)
    assert sqlite_schema.version(db) == 0 and db.execute("SELECT count(*) FROM sqlite_master").fetchone()[0] == 0
    db.close()


@pytest.mark.parametrize("step,found", [("PRAGMA user_version = 1;\n", "did not raise"),  # lower: back from 2
                                        ("PRAGMA user_version = 5;\n", "beyond"),          # past the target
                                        ("CREATE TABLE b (x);\n", "did not raise")])        # unchanged
def test_every_step_must_raise_the_version_and_never_pass_the_target(tmp_path, step, found):
    db = _connect(tmp_path / "db.sqlite3")
    sqlite_schema.upgrade(db, 2, {0: "CREATE TABLE a (x);\nPRAGMA user_version = 2;\n"}, unknown=ValueError)
    with pytest.raises(RuntimeError, match=found):
        sqlite_schema.upgrade(db, 4, {2: step}, unknown=ValueError)
    assert sqlite_schema.version(db) == 2 and not db.in_transaction  # the step is undone, version included
    assert [r[0] for r in db.execute("SELECT name FROM sqlite_master")] == ["a"]
    sqlite_schema.upgrade(db, 4, {2: "PRAGMA user_version = 3;\n", 3: "PRAGMA user_version = 4;\n"}, unknown=ValueError)
    assert sqlite_schema.version(db) == 4
    db.close()


def test_schema_scripts_run_inside_one_transaction():
    """No schema constant carries its own BEGIN or COMMIT any more, and no store uses ``executescript``."""
    from pathlib import Path
    import open_intelligence
    package = Path(open_intelligence.__file__).parent
    stores = ["documents/index.py", "graph/store.py", "data/original_store.py", "cases/store.py",
              "knowledge/store.py"]
    for name in stores:
        source = (package / name).read_text()
        assert ".executescript(" not in source, name
        assert "BEGIN IMMEDIATE;" not in source and "\nCOMMIT;" not in source, name
        assert "sqlite_schema.upgrade(" in source, name


# -- readers while a store is created -----------------------------------------------------------------------

def test_a_reader_never_meets_a_half_created_original_store(tmp_path):
    for attempt in range(8):
        root = tmp_path / f"store{attempt}"
        prepare(root, "originals", False)
        store = context(root, None).originals()

        def action(n):
            if n % 2:
                with store._db(create=True):
                    pass
                return
            try:
                with store._db() as db:
                    assert db.execute("SELECT count(*) FROM partition").fetchone()[0] == 1
            except StoreError as error:
                assert error.code == "missing_store", error.code  # not there yet: never "unsupported" or broken
        assert together(6, action) == []
        check(root, "originals", False)


def test_an_empty_index_file_is_no_store_until_it_is_created(tmp_path):
    prepare(tmp_path / "store", "originals", False)
    store = context(tmp_path / "store", None).originals()
    store.index.parent.mkdir(parents=True, exist_ok=True)
    store.index.touch()
    with pytest.raises(StoreError) as refused:
        with store._db():
            pass
    assert refused.value.code == "missing_store"
    store.initialize()
    check(tmp_path / "store", "originals", False)
