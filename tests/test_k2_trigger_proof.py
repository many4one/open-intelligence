"""K2, work package 1 (#192, L28; ADR-080 amendment E-2): the trigger mechanism, proven at the real tables.

Before the triggers are built into the knowledge store (work package 3), this test installs the **candidate**
triggers of amendment E-2 into a real ``wissen.sqlite3`` (a store that went through articles, reviews, approvals,
collections and exports) and attacks every protected table with direct SQL: every way the prototypes of #192
listed (fourth version, 4.2), with ``recursive_triggers`` off and on. What the candidate generates here is what
work package 3 builds into the schema; the test then runs against the store's own triggers.

The candidate, per protected table and wording column (``data/content_contract.py``):
- ``<t>_erasable``: BEFORE UPDATE; a change of a wording column needs an open record of exactly that table, row
  (``uid``), column and new value; any other column may not change (the ``uid`` only from NULL, as
  ``<t>_uid_given`` sets it);
- ``<t>_erased``: AFTER UPDATE; sets the record ``applied``;
- ``<t>_kept``: BEFORE DELETE; the existing ``<t>_never_replaced`` guards against REPLACE.
The record table ``k2_erasures``: inserted only ``open`` with a block of mode ``deleted`` as cause; changes only
``open → applied`` with the target cell holding the fixed value; never deleted, never replaced; a deferred foreign
key to an empty table makes a commit with an open record fail.

What this cannot show and the test does not claim: protection against someone who edits the file (dropping a
trigger, ``foreign_keys=OFF``); both are demonstrated as limits at the end."""

import importlib.util
import os
from pathlib import Path
import shutil
import sqlite3
import uuid

import pytest

from open_intelligence.data import content_contract as contract

_spec = importlib.util.spec_from_file_location("audit_reproduce",
                                               Path(__file__).resolve().parents[1] / "scripts/audit/reproduce.py")
rep = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rep)
os.environ.pop("OI_AUDIT_PLAIN", None)

PROTECTED = ("article_versions", "article_events", "passages", "passage_reviews", "exports",
             "collection_versions", "collection_events", "collection_exports")
X = "[gelöscht]"


def _columns(db, table):
    return [r[1] for r in db.execute(f"PRAGMA table_info('{table}')")]


def candidate(db) -> str:
    """The DDL of amendment E-2 for the protected tables of this database."""
    wording = contract.wording_columns("wissen.sqlite3")
    targets = []
    sql = ["""
CREATE TABLE k2_never (id INTEGER PRIMARY KEY);
CREATE TABLE k2_erasures (
  uid TEXT PRIMARY KEY, cause TEXT NOT NULL, target_table TEXT NOT NULL, target_uid TEXT NOT NULL,
  target_column TEXT NOT NULL, expected TEXT NOT NULL, state TEXT NOT NULL CHECK (state IN ('open', 'applied')),
  guard INTEGER REFERENCES k2_never(id) DEFERRABLE INITIALLY DEFERRED, CHECK ((state = 'open') = (guard IS NOT NULL)));
CREATE TRIGGER k2_erasures_cause BEFORE INSERT ON k2_erasures
  WHEN NEW.state IS NOT 'open' OR (SELECT mode FROM blocks WHERE uid = NEW.cause) IS NOT 'deleted'
  BEGIN SELECT RAISE(ABORT, 'erasure record: inserted open, with a deletion as cause'); END;
CREATE TRIGGER k2_erasures_never_replaced BEFORE INSERT ON k2_erasures WHEN EXISTS (SELECT 1 FROM k2_erasures WHERE uid = NEW.uid)
  BEGIN SELECT RAISE(ABORT, 'erasure record: never replaced'); END;
CREATE TRIGGER k2_erasures_kept BEFORE DELETE ON k2_erasures BEGIN SELECT RAISE(ABORT, 'erasure record: kept'); END;
"""]
    for table in PROTECTED:
        columns = _columns(db, table)
        erasable = [c for c in columns if (table, c) in wording]
        fixed = [c for c in columns if c not in erasable and c != "uid"]
        targets += [(table, c) for c in erasable]
        changed_fixed = " OR ".join(f"NEW.{c} IS NOT OLD.{c}" for c in fixed)
        unrecorded = " OR ".join(
            f"(NEW.{c} IS NOT OLD.{c} AND NOT EXISTS (SELECT 1 FROM k2_erasures WHERE state = 'open' AND "
            f"target_table = '{table}' AND target_uid = OLD.uid AND target_column = '{c}' AND expected IS NEW.{c}))"
            for c in erasable)
        applied = "\n".join(
            f"UPDATE k2_erasures SET state = 'applied', guard = NULL WHERE state = 'open' AND target_table = '{table}' "
            f"AND target_uid = OLD.uid AND target_column = '{c}' AND expected IS NEW.{c} AND NEW.{c} IS NOT OLD.{c};"
            for c in erasable)
        sql.append(f"""
CREATE TRIGGER {table}_erasable BEFORE UPDATE ON {table}
  WHEN ({changed_fixed}) OR (OLD.uid IS NOT NULL AND NEW.uid IS NOT OLD.uid) OR {unrecorded}
  BEGIN SELECT RAISE(ABORT, '{table}: changed only by an open erasure record, to its fixed value'); END;
CREATE TRIGGER {table}_erased AFTER UPDATE ON {table} BEGIN {applied} END;
DROP TRIGGER IF EXISTS {table}_kept;
CREATE TRIGGER {table}_kept BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT, '{table}: kept'); END;""")
    for table in ("collection_versions", "collection_events", "collection_exports"):
        sql.insert(1, f"DROP TRIGGER {table}_fixed;")     # replaced by {table}_erasable, which is stricter but erasable
    holds = "\n".join(f"WHEN '{t}.{c}' THEN (SELECT {c} FROM {t} WHERE uid = OLD.target_uid) IS OLD.expected"
                      for t, c in targets)
    sql.append(f"""
CREATE TRIGGER k2_erasures_fixed BEFORE UPDATE ON k2_erasures
  WHEN NOT (OLD.state = 'open' AND NEW.state = 'applied' AND NEW.guard IS NULL AND NEW.uid = OLD.uid
            AND NEW.cause = OLD.cause AND NEW.target_table = OLD.target_table AND NEW.target_uid = OLD.target_uid
            AND NEW.target_column = OLD.target_column AND NEW.expected = OLD.expected
            AND CASE OLD.target_table || '.' || OLD.target_column {holds} ELSE 0 END)
  BEGIN SELECT RAISE(ABORT, 'erasure record: changes only from open to applied, with the cell erased'); END;""")
    return "\n".join(sql)


@pytest.fixture(scope="module")
def filled(tmp_path_factory):
    """A real knowledge database with rows in every protected table."""
    work = tmp_path_factory.mktemp("k2-triggers")
    rep.tiny_store(work)
    for path in sorted((work / "store").rglob("wissen.sqlite3")):
        with sqlite3.connect(path) as db:
            if all(db.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in PROTECTED):
                return path
    pytest.fail("no knowledge database with rows in every protected table")


@pytest.fixture
def db(filled, tmp_path):
    path = tmp_path / "wissen.sqlite3"
    shutil.copy(filled, path)
    connection = sqlite3.connect(path, isolation_level=None)
    connection.execute("PRAGMA foreign_keys=ON")
    connection.executescript(candidate(connection))
    block = str(uuid.uuid4())
    connection.execute("INSERT INTO blocks (target_kind, target_id, mode, reason, at, actor, uid) "
                       "VALUES ('text_version', 1, 'deleted', 'other', 'jetzt', 'tester', ?)", (block,))
    connection.execute("INSERT INTO blocks (target_kind, target_id, mode, reason, at, actor, uid) "
                       "VALUES ('text_version', 2, 'blocked', 'other', 'jetzt', 'tester', ?)", (str(uuid.uuid4()),))
    connection.block = block
    yield connection
    connection.close()


def run(db, *statements) -> str | None:
    """Run in one transaction; None if committed, else the refusal."""
    try:
        db.execute("BEGIN IMMEDIATE")
        for statement in statements:
            db.execute(*statement) if isinstance(statement, tuple) else db.execute(statement)
        db.execute("COMMIT")
        return None
    except sqlite3.DatabaseError as error:
        if db.in_transaction:
            db.execute("ROLLBACK")
        return str(error)


def a_row(db, table):
    return db.execute(f"SELECT * FROM {table} ORDER BY id LIMIT 2").fetchall()


def erasable_column(table):
    wording = contract.wording_columns("wissen.sqlite3")
    preferred = {"article_versions": "title", "article_events": "purpose", "passages": "text",
                 "passage_reviews": "note", "exports": "purpose", "collection_versions": "title",
                 "collection_events": "purpose", "collection_exports": "purpose"}[table]
    assert (table, preferred) in wording
    return preferred


def fixed_column(db, table):
    """A column without content and without a CHECK, so that a change of it is refused by the trigger alone."""
    columns = _columns(db, table)
    return next(c for c in ("at", "created_at", "context_sha256") if c in columns)


def record(db, table, uid, column, expected=X, *, state="open", cause=None, key=None):
    return ("INSERT INTO k2_erasures VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (key or str(uuid.uuid4()), cause or db.block, table, uid, column, expected, state,
             0 if state == "open" else None))


def uid_of(db, table, offset=0):
    return db.execute(f"SELECT uid FROM {table} ORDER BY id LIMIT 1 OFFSET ?", (offset,)).fetchone()[0]


def cell(db, table, uid, column):
    return db.execute(f"SELECT {column} FROM {table} WHERE uid = ?", (uid,)).fetchone()[0]


@pytest.mark.parametrize("recursive", ["OFF", "ON"])
@pytest.mark.parametrize("table", PROTECTED)
def test_direct_sql_changes_a_protected_row_only_by_an_open_erasure(db, table, recursive):
    db.execute(f"PRAGMA recursive_triggers={recursive}")
    column, other = erasable_column(table), fixed_column(db, table)
    uid, second = uid_of(db, table), uid_of(db, table, 1) if db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] > 1 else None
    before = cell(db, table, uid, column)
    names = ", ".join(_columns(db, table))
    refusals = {
        "update without record": run(db, (f"UPDATE {table} SET {column} = ? WHERE uid = ?", (X, uid))),
        "record whose cause is no deletion": run(db, record(db, table, uid, column, cause=db.execute(
            "SELECT uid FROM blocks WHERE mode = 'blocked'").fetchone()[0])),
        "record inserted as applied": run(db, record(db, table, uid, column, state="applied")),
        "open record left at commit": run(db, record(db, table, uid, column)),
        "another value": run(db, record(db, table, uid, column), (f"UPDATE {table} SET {column} = 'anders' WHERE uid = ?", (uid,))),
        "another column with it": run(db, record(db, table, uid, column),
                                      (f"UPDATE {table} SET {column} = ?, {other} = {other} || '-geändert' WHERE uid = ?", (X, uid))),
        "another column alone": run(db, (f"UPDATE {table} SET {other} = {other} || '-geändert' WHERE uid = ?", (uid,))),
        "set to NULL": run(db, (f"UPDATE {table} SET {column} = NULL WHERE uid = ?", (uid,))),
        "record expecting NULL": run(db, record(db, table, uid, column, expected=None), (f"UPDATE {table} SET {column} = NULL WHERE uid = ?", (uid,))),
        "UPDATE OR REPLACE": run(db, (f"UPDATE OR REPLACE {table} SET {column} = ? WHERE uid = ?", (X, uid))),
        "INSERT OR REPLACE onto the row": run(db, f"INSERT OR REPLACE INTO {table} ({names}) SELECT {names} FROM {table} WHERE uid = '{uid}'"),
        "REPLACE INTO": run(db, f"REPLACE INTO {table} ({names}) SELECT {names} FROM {table} WHERE uid = '{uid}'"),
        "UPSERT with a matching record": run(db, record(db, table, uid, column),
                                             f"INSERT INTO {table} ({names}) SELECT {names} FROM {table} WHERE uid = '{uid}' "
                                             f"ON CONFLICT DO UPDATE SET {column} = '{X}'"),
        "delete the row": run(db, (f"DELETE FROM {table} WHERE uid = ?", (uid,))),
        "change the uid": run(db, (f"UPDATE {table} SET uid = ? WHERE uid = ?", (str(uuid.uuid4()), uid))),
    }
    if second:
        refusals["record for one row, change of two"] = run(db, record(db, table, uid, column), (
            f"UPDATE {table} SET {column} = ? WHERE uid IN (?, ?)", (X, uid, second)))
        refusals["record for another row"] = run(db, record(db, table, second, column), (
            f"UPDATE {table} SET {column} = ? WHERE uid = ?", (X, uid)))
    allowed = [name for name, refusal in refusals.items() if refusal is None]
    assert allowed == [], f"{table}: allowed without a fitting erasure: {allowed}"
    candidate_words = ("erasure record", "changed only by an open erasure", ": kept", "never replaced")
    for name, refusal in refusals.items():
        if name == "open record left at commit":
            assert "FOREIGN KEY" in refusal, (name, refusal)          # the deferred guard, at the commit
        elif name in ("set to NULL", "record expecting NULL"):
            assert "NOT NULL" in refusal or any(w in refusal for w in candidate_words), (name, refusal)
        else:
            assert any(word in refusal for word in candidate_words), (name, refusal)
    assert cell(db, table, uid, column) == before
    assert db.execute("SELECT count(*) FROM k2_erasures").fetchone()[0] == 0

    # the one permitted erasure, and what may not follow it
    key = str(uuid.uuid4())
    assert run(db, record(db, table, uid, column, key=key), (f"UPDATE {table} SET {column} = ? WHERE uid = ?", (X, uid))) is None
    assert cell(db, table, uid, column) == X
    assert db.execute("SELECT state, guard FROM k2_erasures WHERE uid = ?", (key,)).fetchone() == ("applied", None)
    after = {
        "reuse the applied record": run(db, (f"UPDATE {table} SET {column} = 'wieder' WHERE uid = ?", (uid,))),
        "reset the record to open": run(db, ("UPDATE k2_erasures SET state = 'open', guard = 0 WHERE uid = ?", (key,))),
        "change the record's target": run(db, ("UPDATE k2_erasures SET target_uid = 'x' WHERE uid = ?", (key,))),
        "delete the record": run(db, ("DELETE FROM k2_erasures WHERE uid = ?", (key,))),
        "replace the record": run(db, record(db, table, uid, column, key=key)),
        "INSERT OR REPLACE the record": run(db, ("INSERT OR REPLACE INTO k2_erasures VALUES (?, ?, ?, ?, ?, ?, 'open', 0)",
                                                 (key, db.block, table, uid, column, X))),
        "INSERT OR IGNORE the record": run(db, ("INSERT OR IGNORE INTO k2_erasures VALUES (?, ?, ?, ?, ?, ?, 'open', 0)",
                                                (str(uuid.uuid4()), db.block, table, uid, column, "y"))),
    }
    if second:
        other_key = str(uuid.uuid4())
        after["applied by hand without the change"] = run(db, record(db, table, second, column, key=other_key), (
            "UPDATE k2_erasures SET state = 'applied', guard = NULL WHERE uid = ?", (other_key,)))
    assert [name for name, refusal in after.items() if refusal is None] == []
    for name, refusal in after.items():
        assert any(word in refusal for word in ("erasure record", "changed only by an open erasure", "FOREIGN KEY")), (name, refusal)
    assert cell(db, table, uid, column) == X


def test_a_row_inserted_without_uid_still_gets_one(db):
    """``<t>_uid_given`` assigns the uid by an UPDATE after the insert; the candidate lets exactly that through."""
    names = [c for c in _columns(db, "collection_events") if c not in ("id", "uid")]
    listed = ", ".join(names)
    assert run(db, f"INSERT INTO collection_events ({listed}) SELECT {listed} FROM collection_events LIMIT 1") is None
    assert db.execute("SELECT uid FROM collection_events ORDER BY id DESC LIMIT 1").fetchone()[0]


def test_parents_of_protected_rows_cannot_take_them_along(db):
    """The knowledge schema has no ON DELETE or ON UPDATE action; a parent of a protected row cannot be deleted
    or re-keyed while the row exists (foreign keys), so no cascade reaches a protected table."""
    schema = " ".join(r[0] for r in db.execute("SELECT sql FROM sqlite_master WHERE sql IS NOT NULL"))
    assert "ON DELETE" not in schema.upper() and "ON UPDATE" not in schema.upper()
    for parent in ("articles", "collections"):
        assert run(db, f"DELETE FROM {parent}") is not None
        assert run(db, f"UPDATE {parent} SET id = id + 1000") is not None


def test_the_limits_the_triggers_cannot_overcome(db):
    """Shown, not hidden: without foreign keys an open record survives the commit, and a dropped trigger stops
    nothing. ``knowledge verify`` and the connection contract (``foreign_keys=ON``) answer these (L28)."""
    uid = uid_of(db, "article_versions")
    db.execute("PRAGMA foreign_keys=OFF")
    assert run(db, record(db, "article_versions", uid, "title")) is None
    db.execute("PRAGMA foreign_keys=ON")
    assert run(db, "DROP TRIGGER article_versions_erasable",
               ("UPDATE article_versions SET title = 'frei' WHERE uid = ?", (uid,))) is None
