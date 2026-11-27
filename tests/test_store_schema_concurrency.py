"""#171 (taken over from PR #172), same class of fault in the other SQLite stores: the schema version must be
read under the write lock,
and creating or upgrading a schema must be one transaction.

Every test holds the write lock from another connection until all openers have read the old version and
wait, then releases it: without the fix the second opener creates the same tables again. A failure inside an
upgrade must leave the store exactly as it was.
"""

import sqlite3
import threading
import time

import pytest

from open_intelligence.cases.store import CaseStore
from open_intelligence.data.original_store import CREATE_ONLY, OriginalStore, StoreError
from open_intelligence.graph.store import EntityStore

from test_cases import root  # noqa: F401 - fixture
from open_intelligence.acquisition.common import public_restrictions
from test_scope import V1_GRAPH, legacy_store
from open_intelligence.cli_common import context

OPENERS = 4
PRIVATE = "private:" + "b" * 32


def hold_and_open(path, prepare, opener) -> list[BaseException]:
    """Let OPENERS threads run ``opener`` while another connection holds the write lock on ``path``; release
    it once all of them have started (they read the version and then wait). Returns their errors."""
    path.parent.mkdir(parents=True, exist_ok=True)
    holder = sqlite3.connect(path, isolation_level=None)
    prepare(holder)
    holder.execute("BEGIN IMMEDIATE")
    errors, started = [], threading.Barrier(OPENERS + 1)

    def run():
        started.wait()
        try:
            opener()
        except BaseException as error:  # noqa: BLE001 - asserted below
            errors.append(error)

    threads = [threading.Thread(target=run) for _ in range(OPENERS)]
    for t in threads:
        t.start()
    started.wait()
    time.sleep(0.5)  # all openers wait for the lock (busy timeout 5 s)
    holder.execute("ROLLBACK")
    holder.close()
    for t in threads:
        t.join(timeout=30)
    assert not any(t.is_alive() for t in threads)
    return errors


def version(path) -> int:
    with sqlite3.connect(path) as db:
        return db.execute("PRAGMA user_version").fetchone()[0]


def tables(path) -> set[str]:
    with sqlite3.connect(path) as db:
        return {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}


# -- original store ---------------------------------------------------------------------------------------

def test_original_store_is_created_once_by_parallel_openers(tmp_path):
    directory = tmp_path / "store"

    def opener():
        with OriginalStore(directory, scope="public", rules=CREATE_ONLY)._db(create=True):
            pass
    assert hold_and_open(directory / "index.sqlite3", lambda db: None, opener) == []
    assert version(directory / "index.sqlite3") == 2
    with sqlite3.connect(directory / "index.sqlite3") as db:
        assert [r[0] for r in db.execute("SELECT scope FROM partition")] == ["public"]


def test_original_store_format_1_is_upgraded_once_by_parallel_openers(tmp_path):
    directory = tmp_path / "legacy"
    legacy_store(directory, {})
    rids_before = tables(directory / "index.sqlite3")

    def opener():
        with OriginalStore(directory, scope="public", rules=CREATE_ONLY)._db():
            pass
    assert hold_and_open(directory / "index.sqlite3", lambda db: None, opener) == []
    assert version(directory / "index.sqlite3") == 2
    assert rids_before <= tables(directory / "index.sqlite3")


def dump(path) -> tuple:
    """The schema and every row of a database: what a refused migration must leave exactly as it was."""
    with sqlite3.connect(path) as db:
        schema = db.execute("SELECT type, name, sql FROM sqlite_master ORDER BY name").fetchall()
        rows = {name: db.execute(f'SELECT * FROM "{name}" ORDER BY rowid').fetchall()
                for kind, name, _ in schema if kind == "table"}
        return db.execute("PRAGMA user_version").fetchone()[0], schema, rows


def test_original_store_upgrade_that_fails_changes_nothing(tmp_path):
    # the directory is named like the workspace, so the store itself accepts the scope and the refusal
    # comes from the migration: format 1 belongs to the public root; a workspace must not take it
    directory = tmp_path / PRIVATE[8:]
    legacy_store(directory, {"brief": (b"alt", "sec", public_restrictions())})
    before = dump(directory / "index.sqlite3")
    assert before[0] == 1 and "partition" not in before[2] and len(before[2]["retrievals"]) == 1
    for create in (False, True, False):  # also for an opener that may create, and again afterwards
        with pytest.raises(StoreError) as refused:
            with OriginalStore(directory, scope=PRIVATE, rules=CREATE_ONLY)._db(create=create):
                pass
        assert refused.value.code == "scope_mismatch"
        assert dump(directory / "index.sqlite3") == before  # version 1, no scope column, every row as it was


def test_original_store_refuses_a_store_of_another_scope_after_a_concurrent_creation(tmp_path):
    directory = tmp_path / PRIVATE[8:]

    def opener():
        with OriginalStore(directory, scope=PRIVATE, rules=CREATE_ONLY)._db(create=True):
            pass
    assert hold_and_open(directory / "index.sqlite3", lambda db: None, opener) == []
    before = dump(directory / "index.sqlite3")
    other = tmp_path / "anderer"
    other.mkdir()
    (directory / "index.sqlite3").replace(other / "index.sqlite3")  # the file of one scope under another one
    with pytest.raises(StoreError) as refused:
        with OriginalStore(other, scope="public", rules=CREATE_ONLY)._db(create=True):
            pass
    assert refused.value.code == "scope_mismatch" and dump(other / "index.sqlite3") == before


# -- entity store -----------------------------------------------------------------------------------------

def test_entity_store_is_created_once_by_parallel_openers(tmp_path):
    path = tmp_path / "graph.sqlite3"

    def opener():
        with EntityStore(path, scope=PRIVATE)._db():
            pass
    assert hold_and_open(path, lambda db: None, opener) == []
    assert version(path) == 2
    with sqlite3.connect(path) as db:
        assert [r[0] for r in db.execute("SELECT scope FROM partition")] == [PRIVATE]


def test_entity_store_format_1_is_upgraded_once_and_keeps_its_rows(tmp_path):
    path = tmp_path / "graph.sqlite3"

    def prepare(db):
        db.executescript(V1_GRAPH)
        db.execute("INSERT INTO sources VALUES (?,?,?,?,?,?,?,?,?)",
                   ("a" * 64, "r1", "sec", "filing", "x", "https://example.test/x", "2026-10-01", None, None))

    def opener():
        with EntityStore(path, scope="public")._db():
            pass
    assert hold_and_open(path, prepare, opener) == []
    assert version(path) == 2
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT sha256, retrieval_id FROM source_captures").fetchall() == [("a" * 64, "r1")]


def test_entity_store_upgrade_that_fails_changes_nothing(tmp_path):
    path = tmp_path / "graph.sqlite3"
    with sqlite3.connect(path) as db:
        db.executescript(V1_GRAPH)
        db.execute("INSERT INTO sources VALUES (?,?,?,?,?,?,?,?,?)",
                   ("a" * 64, "r1", "sec", "filing", "x", "https://example.test/x", "2026-10-01", None, None))
    before = dump(path)
    with pytest.raises(Exception, match="another scope"):  # a format-1 graph belongs to the public root
        with EntityStore(path, scope=PRIVATE)._db():
            pass
    assert dump(path) == before and version(path) == 1 and "partition" not in tables(path)


def test_entity_store_refuses_a_graph_of_another_scope_after_a_concurrent_creation(tmp_path):
    path = tmp_path / "graph.sqlite3"

    def opener():
        with EntityStore(path, scope=PRIVATE)._db():
            pass
    assert hold_and_open(path, lambda db: None, opener) == []
    before = dump(path)
    with pytest.raises(Exception, match="another scope"):
        with EntityStore(path, scope="public")._db():
            pass
    assert dump(path) == before


# -- case store -------------------------------------------------------------------------------------------

def test_case_store_is_created_once_by_parallel_openers(root):
    ctx = context(root, "fall")
    store = CaseStore(ctx)
    store.path.unlink(missing_ok=True)

    def opener():
        with CaseStore(ctx)._db(create=True):
            pass
    assert hold_and_open(store.path, lambda db: None, opener) == []
    assert version(store.path) == 6


def test_case_store_is_migrated_once_by_parallel_openers_and_keeps_its_cases(root):
    ctx = context(root, "fall")
    store = CaseStore(ctx)
    store.create("alt", title="Alt", actor="tester")

    def version_2(db):  # as test_cases.test_version_2_database_gains_the_decisions_table builds one
        for table in ("assignments", "releases", "searches", "reviews"):
            db.execute(f"DROP TABLE {table}")
        db.execute("PRAGMA user_version = 2")

    def opener():
        with CaseStore(ctx)._db():
            pass
    assert hold_and_open(store.path, version_2, opener) == []
    assert version(store.path) == 6
    assert store.get("alt")["title"] == "Alt"


def test_a_failed_case_store_creation_leaves_no_half_created_schema(root, monkeypatch):
    from open_intelligence.cases import store as cases_store
    ctx = context(root, "fall")
    path = CaseStore(ctx).path
    path.unlink(missing_ok=True)
    monkeypatch.setattr(cases_store, "MIGRATIONS", {
        **cases_store.MIGRATIONS, 0: cases_store.SCHEMA + "CREATE TABLE cases (x);\n"})
    with pytest.raises(sqlite3.OperationalError):
        with CaseStore(ctx)._db(create=True):
            pass
    assert version(path) == 0 and tables(path) == set()
    monkeypatch.undo()
    with CaseStore(ctx)._db(create=True):
        pass
    assert version(path) == 6


V1_MEMBERS = """CREATE TABLE members (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_name TEXT NOT NULL REFERENCES cases(name) ON DELETE CASCADE,
    sha256 TEXT NOT NULL, retrieval_id TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('source', 'target', 'hint')), label TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '', link TEXT NOT NULL DEFAULT '', found_by TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('proposed', 'confirmed')),
    added_at TEXT NOT NULL, added_by TEXT NOT NULL,
    UNIQUE (case_name, sha256, role))"""


def test_a_stale_case_store_version_never_migrates_an_already_migrated_table_again(root):
    """An opener that read version 1 waits while another process migrates to 6 and adds a member with a JSON
    pointer. The waiting opener must not run the 1-to-2 rebuild on the migrated table: it would copy only the
    version-1 columns back and lose every pointer."""
    from open_intelligence.cases import store as cases_store
    ctx = context(root, "fall")
    path = CaseStore(ctx).path
    path.unlink(missing_ok=True)
    holder = sqlite3.connect(path, isolation_level=None)
    holder.execute(cases_store.CASES_TABLE)
    holder.execute(V1_MEMBERS)
    holder.execute("INSERT INTO cases (name, title, created_at, created_by) VALUES ('f', 'F', 'now', 't')")
    holder.execute("PRAGMA user_version = 1")
    holder.execute("BEGIN IMMEDIATE")
    errors, started = [], threading.Barrier(2)

    def stale_opener():
        started.wait()
        try:
            with CaseStore(ctx)._db():
                pass
        except BaseException as error:  # noqa: BLE001
            errors.append(error)

    thread = threading.Thread(target=stale_opener)
    thread.start()
    started.wait()
    time.sleep(0.5)  # the opener has read version 1 and waits for the write lock
    # meanwhile another process migrates to the current version and adds a member with a pointer
    holder.execute("ALTER TABLE members RENAME TO members_v1")
    holder.execute(cases_store.MEMBERS_TABLE)
    holder.execute("DROP TABLE members_v1")
    for table in (cases_store.ASSIGNMENTS_TABLE, cases_store.RELEASES_TABLE, cases_store.SEARCHES_TABLE,
                  cases_store.REVIEWS_TABLE):
        holder.execute(table)
    holder.execute("PRAGMA user_version = 6")
    holder.execute("INSERT INTO members (case_name, sha256, retrieval_id, role, label, found_by, status, added_at, "
                   "added_by, pointer) VALUES ('f', ?, 'r', 'source', 'S', '{}', 'confirmed', 'now', 't', "
                   "'/statements/0/text')", ("c" * 64,))
    holder.execute("COMMIT")
    holder.close()
    thread.join(timeout=30)
    assert not thread.is_alive()
    assert errors == []
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT pointer FROM members").fetchall() == [("/statements/0/text",)]
    assert version(path) == 6
