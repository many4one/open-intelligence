"""K2, work package 1 (#192, L28; ADR-080 amendment E-2): the trigger mechanism, proven at the real tables.

Before the triggers are built into the knowledge store (work package 3), this test installs the **candidate**
triggers into a real ``wissen.sqlite3`` (a store that went through articles, reviews, approvals, collections and
exports) and attacks every protected table with direct SQL, with ``recursive_triggers`` off and on and foreign keys
on. What the candidate generates here is what work package 3 builds into the schema; the test then runs against the
store's own triggers.

**Second version (review of check point 1, 30.11.2026).** The first candidate let five attacks through (shown on
its code before this version, in both modes): a record with an invented new wording as ``expected``; any old block
of mode ``deleted`` as cause for any cell; a row put into the guard's parent table, after which an open record
could be committed; a record set ``applied`` by hand for a cell that already held the value; two open records for
one cell and an old cause used again. The second candidate closes all five:

- **The new value is derived, not stated.** Inserting a record calls ``oi_erasure_value(cause, table, column, old,
  expected)``: it is 1 only if this connection is running the erasure of exactly that cause (a deletion registers its
  wordings in memory for its own transaction, ``ErasureContext``; nothing of them is stored), the current cell
  contains one of those wordings, and ``expected`` is exactly the cell with them replaced by the fixed marker. A
  connection that did not register the function (any other tool, the ``sqlite3`` shell) cannot insert a record at
  all: SQLite raises "no such function". Registering a function of one's own is editing the file with the operator's
  rights, which is outside the trust model (ADR-079 section 9).
- **The cause is bound to the running deletion and to the cell** by the same function: an old block, or a block of
  another deletion, is no cause; a cell that does not contain the cause's wording gets no record.
- **The guard's parent table admits no row** (``CHECK (0)`` and a trigger) and cannot be filled by direct SQL.
- **A record is refused if the cell already holds ``expected``**, so ``applied`` can only follow a real change;
  ``open → applied`` still requires the cell to hold the fixed value.
- **At most one open record per cell** (unique partial index), and no record without the running erasure of its cause.

What this cannot show and the test does not claim: protection against someone who edits the file (dropping a
trigger, ``foreign_keys=OFF``, registering a function of one's own); these limits are demonstrated at the end."""

from contextlib import contextmanager
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import uuid

import pytest

from open_intelligence.data import content_contract as contract
from open_intelligence.documents import source_text

_spec = importlib.util.spec_from_file_location("audit_reproduce",
                                               Path(__file__).resolve().parents[1] / "scripts/audit/reproduce.py")
rep = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rep)
os.environ.pop("OI_AUDIT_PLAIN", None)

PROTECTED = ("article_versions", "article_events", "passages", "passage_reviews", "exports",
             "collection_versions", "collection_events", "collection_exports")
CHOSEN = {"article_versions": "title", "article_events": "purpose", "passages": "text", "passage_reviews": "note",
          "exports": "purpose", "collection_versions": "title", "collection_events": "purpose",
          "collection_exports": "purpose"}
DELETED = "[gelöscht]"                                   # knowledge/store.py: DELETED
WORDING = "Der Verband fordert einen Kostendeckel von zwölf Promille"     # planted in every chosen cell
OTHER_WORDING = "Eine ganz andere Formulierung aus einer zweiten Quelle"
INVENTED = "Ein frei erfundener neuer Satz ohne Bezug zur Löschung"


# -- the erasure context a deletion registers on its connection (the candidate of work package 3) ----------

class ErasureContext:
    """The wordings of the deletions this connection is erasing now, by cause; in memory only."""

    def __init__(self, db: sqlite3.Connection):
        self.running: dict[str, list[re.Pattern]] = {}
        db.create_function("oi_erasure_value", 5, self.value, deterministic=False)

    def erase(self, cause: str, value):
        patterns = self.running.get(cause)
        if not patterns or not isinstance(value, str):
            return value
        try:
            record = json.loads(value)
        except ValueError:
            record = None
        if isinstance(record, (dict, list)):           # JSON column: erase inside its strings, keys too
            def inside(v):
                if isinstance(v, str):
                    return self.erase(cause, v)
                if isinstance(v, list):
                    return [inside(x) for x in v]
                if isinstance(v, dict):
                    return {key: inside(x) for key, x in erase_keys(self, cause, v).items()}
                return v
            new = inside(record)
            return value if new == record else json.dumps(new, sort_keys=True, ensure_ascii=False)
        for pattern in patterns:
            value = pattern.sub(DELETED, value)
        return value

    def value(self, cause, table, column, old, expected) -> int:
        """1 if ``cause`` is being erased on this connection, ``old`` holds its wording and ``expected`` is exactly
        ``old`` erased; else 0. ``table`` and ``column`` are for the record only (the rule is the same everywhere)."""
        if cause not in self.running or not isinstance(old, str):
            return 0
        new = self.erase(cause, old)
        return 1 if new != old and new == expected else 0

    @contextmanager
    def erasing(self, cause: str, wordings):
        """Register the wordings of one deletion for the time of its erasure, as ``_erase_wording`` matches them."""
        self.running[cause] = [re.compile(source_text.quote_pattern(" ".join(w.split())).pattern, re.IGNORECASE)
                               for w in wordings]
        try:
            yield
        finally:
            del self.running[cause]


def erase_keys(context, cause, mapping: dict) -> dict:
    """The keys of one JSON object with the deleted wording erased (R2). Keys the erasure does not change keep
    their names. An erased key that would equal another key of the object gets `` #2``, `` #3``, …: the smallest
    number that is free, in the order the keys stand in the stored object, so the result is the same every time
    and no value is lost or merged."""
    erased = [(key, context.erase(cause, key) if isinstance(key, str) else key) for key in mapping]
    taken = {new for key, new in erased if new == key}
    out = {}
    for key, new in erased:
        if new != key:
            number, name = 1, new
            while name in taken:
                number += 1
                name = f"{new} #{number}"
            new = name
            taken.add(new)
        out[new] = mapping[key]
    return out


# -- the candidate DDL -----------------------------------------------------------------------------------

def _columns(db, table):
    return [r[1] for r in db.execute(f"PRAGMA table_info('{table}')")]


def candidate(db) -> str:
    """The DDL of amendment E-2 (second version) for the protected tables of this database."""
    wording = contract.wording_columns("wissen.sqlite3")
    targets = [(t, c) for t in PROTECTED for c in _columns(db, t) if (t, c) in wording]
    current = "\n".join(f"WHEN '{t}.{c}' THEN (SELECT {c} FROM {t} WHERE uid = NEW.target_uid)" for t, c in targets)
    holds = "\n".join(f"WHEN '{t}.{c}' THEN (SELECT {c} FROM {t} WHERE uid = OLD.target_uid) IS OLD.expected"
                      for t, c in targets)
    sql = [f"""
CREATE TABLE k2_never (id INTEGER PRIMARY KEY CHECK (0));
CREATE TABLE k2_erasures (
  uid TEXT PRIMARY KEY, cause TEXT NOT NULL, target_table TEXT NOT NULL, target_uid TEXT NOT NULL,
  target_column TEXT NOT NULL, expected TEXT NOT NULL, state TEXT NOT NULL CHECK (state IN ('open', 'applied')),
  guard INTEGER REFERENCES k2_never(id) DEFERRABLE INITIALLY DEFERRED, CHECK ((state = 'open') = (guard IS NOT NULL)));
CREATE UNIQUE INDEX k2_erasures_one_open ON k2_erasures (target_table, target_uid, target_column) WHERE state = 'open';
CREATE TRIGGER k2_erasures_admitted BEFORE INSERT ON k2_erasures
  WHEN NEW.state IS NOT 'open' OR NEW.guard IS NOT 0
    OR (SELECT mode FROM blocks WHERE uid = NEW.cause) IS NOT 'deleted'
    OR (CASE NEW.target_table || '.' || NEW.target_column {current} END) IS NEW.expected
    OR oi_erasure_value(NEW.cause, NEW.target_table, NEW.target_column,
                        CASE NEW.target_table || '.' || NEW.target_column {current} END, NEW.expected) IS NOT 1
  BEGIN SELECT RAISE(ABORT, 'erasure record: only for the running erasure of its cause, with the derived value'); END;
CREATE TRIGGER k2_erasures_never_replaced BEFORE INSERT ON k2_erasures WHEN EXISTS (SELECT 1 FROM k2_erasures WHERE uid = NEW.uid)
  BEGIN SELECT RAISE(ABORT, 'erasure record: never replaced'); END;
CREATE TRIGGER k2_erasures_kept BEFORE DELETE ON k2_erasures BEGIN SELECT RAISE(ABORT, 'erasure record: kept'); END;
CREATE TRIGGER k2_never_empty BEFORE INSERT ON k2_never BEGIN SELECT RAISE(ABORT, 'erasure guard: never filled'); END;
CREATE TRIGGER k2_erasures_fixed BEFORE UPDATE ON k2_erasures
  WHEN NOT (OLD.state = 'open' AND NEW.state = 'applied' AND NEW.guard IS NULL AND NEW.uid = OLD.uid
            AND NEW.cause = OLD.cause AND NEW.target_table = OLD.target_table AND NEW.target_uid = OLD.target_uid
            AND NEW.target_column = OLD.target_column AND NEW.expected = OLD.expected
            AND CASE OLD.target_table || '.' || OLD.target_column {holds} ELSE 0 END)
  BEGIN SELECT RAISE(ABORT, 'erasure record: changes only from open to applied, with the cell erased'); END;
"""]
    for table in ("collection_versions", "collection_events", "collection_exports"):
        sql.append(f"DROP TRIGGER {table}_fixed;")       # replaced by {table}_erasable, which is stricter but erasable
    for table in PROTECTED:
        columns = _columns(db, table)
        erasable = [c for c in columns if (table, c) in wording]
        fixed = [c for c in columns if c not in erasable and c != "uid"]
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
    return "\n".join(sql)


# -- a real knowledge database with the candidate ------------------------------------------------------------

@pytest.fixture(scope="module")
def filled(tmp_path_factory):
    """A real knowledge database with rows in every protected table; every chosen cell repeats ``WORDING``."""
    work = tmp_path_factory.mktemp("k2-triggers")
    rep.tiny_store(work)
    for path in sorted((work / "store").rglob("wissen.sqlite3")):
        with sqlite3.connect(path) as db:
            if all(db.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in PROTECTED):
                # Set-up before the candidate exists: the existing triggers that forbid any change of a collection
                # table are lifted for the planting and put back exactly as they were.
                kept = db.execute("SELECT name, sql FROM sqlite_master WHERE type = 'trigger' AND name LIKE "
                                  "'collection_%_fixed'").fetchall()
                for name, _ in kept:
                    db.execute(f"DROP TRIGGER {name}")
                for table, column in CHOSEN.items():
                    db.execute(f"UPDATE {table} SET {column} = {column} || ' ' || ?", (WORDING,))
                for _, sql in kept:
                    db.execute(sql)
                return path
    pytest.fail("no knowledge database with rows in every protected table")


def _block(db, mode="deleted"):
    uid = str(uuid.uuid4())
    db.execute("INSERT INTO blocks (target_kind, target_id, mode, reason, at, actor, uid) "
               "VALUES ('text_version', 1, ?, 'other', 'jetzt', 'tester', ?)", (mode, uid))
    return uid


@pytest.fixture(params=["OFF", "ON"], ids=["recursive_triggers=OFF", "recursive_triggers=ON"])
def db(filled, tmp_path, request):
    path = tmp_path / "wissen.sqlite3"
    shutil.copy(filled, path)
    connection = sqlite3.connect(path, isolation_level=None)
    connection.execute("PRAGMA foreign_keys=ON")
    connection.execute(f"PRAGMA recursive_triggers={request.param}")
    connection.executescript(candidate(connection))
    connection.erasure = ErasureContext(connection)
    connection.block = _block(connection)                       # the deletion being erased
    connection.old_block = _block(connection)                   # an earlier deletion, finished
    connection.not_deleted = _block(connection, mode="blocked")
    assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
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


def uid_of(db, table, offset=0):
    row = db.execute(f"SELECT uid FROM {table} ORDER BY id LIMIT 1 OFFSET ?", (offset,)).fetchone()
    return row[0] if row else None


def cell(db, table, uid, column):
    return db.execute(f"SELECT {column} FROM {table} WHERE uid = ?", (uid,)).fetchone()[0]


def erased(db, table, uid, column):
    """The correctly derived value of a cell, computed apart from the connection's running erasures."""
    apart = ErasureContext(sqlite3.connect(":memory:"))
    with apart.erasing("x", [WORDING]):
        return apart.erase("x", cell(db, table, uid, column))


def record(db, table, uid, column, expected=None, *, state="open", cause=None, key=None):
    """An erasure record as a direct INSERT; ``expected`` defaults to the correctly derived value."""
    return ("INSERT INTO k2_erasures VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (key or str(uuid.uuid4()), cause or db.block, table, uid, column,
             erased(db, table, uid, column) if expected is None else expected, state,
             0 if state == "open" else None))


def update(table, column, value, uid):
    return (f"UPDATE {table} SET {column} = ? WHERE uid = ?", (value, uid))


def fixed_column(db, table):
    """A column without content and without a CHECK, so that a change of it is refused by the trigger alone."""
    columns = _columns(db, table)
    return next(c for c in ("at", "created_at", "context_sha256") if c in columns)


CANDIDATE = ("erasure record", "changed only by an open erasure", ": kept", "never replaced", "erasure guard",
             "UNIQUE constraint failed: k2_erasures")


def by_candidate(name, refusal, *also):
    assert refusal is not None, f"{name}: allowed"
    assert any(word in refusal for word in CANDIDATE + also), (name, refusal)


# -- every way of direct SQL, per table ------------------------------------------------------------------

@pytest.mark.parametrize("table", PROTECTED)
def test_direct_sql_changes_a_protected_row_only_by_its_erasure(db, table):
    column, other = CHOSEN[table], fixed_column(db, table)
    uid, second = uid_of(db, table), uid_of(db, table, 1)
    before, value = cell(db, table, uid, column), erased(db, table, uid, column)
    assert WORDING in before and value != before
    names = ", ".join(_columns(db, table))
    with db.erasure.erasing(db.block, [WORDING]):
        refusals = {
            "update without record": run(db, update(table, column, value, uid)),
            "record whose cause is no deletion": run(db, record(db, table, uid, column, cause=db.not_deleted)),
            "record inserted as applied": run(db, record(db, table, uid, column, state="applied")),
            "open record left at commit": run(db, record(db, table, uid, column)),
            "another value": run(db, record(db, table, uid, column), update(table, column, "anders", uid)),
            "another column with it": run(db, record(db, table, uid, column), (
                f"UPDATE {table} SET {column} = ?, {other} = {other} || '-x' WHERE uid = ?", (value, uid))),
            "another column alone": run(db, (f"UPDATE {table} SET {other} = {other} || '-x' WHERE uid = ?", (uid,))),
            "set to NULL": run(db, update(table, column, None, uid)),
            "record expecting NULL": run(db, ("INSERT INTO k2_erasures VALUES (?, ?, ?, ?, ?, NULL, 'open', 0)",
                                              (str(uuid.uuid4()), db.block, table, uid, column))),
            "UPDATE OR REPLACE": run(db, (f"UPDATE OR REPLACE {table} SET {column} = ? WHERE uid = ?", (value, uid))),
            "INSERT OR REPLACE onto the row": run(db, f"INSERT OR REPLACE INTO {table} ({names}) "
                                                      f"SELECT {names} FROM {table} WHERE uid = '{uid}'"),
            "REPLACE INTO": run(db, f"REPLACE INTO {table} ({names}) SELECT {names} FROM {table} WHERE uid = '{uid}'"),
            "UPSERT with a matching record": run(db, record(db, table, uid, column), (
                f"INSERT INTO {table} ({names}) SELECT {names} FROM {table} WHERE uid = ? "
                f"ON CONFLICT DO UPDATE SET {column} = ?", (uid, value))),
            "delete the row": run(db, (f"DELETE FROM {table} WHERE uid = ?", (uid,))),
            "change the uid": run(db, update(table, "uid", str(uuid.uuid4()), uid)),
        }
        if second:
            refusals["record for one row, change of two"] = run(db, record(db, table, uid, column), (
                f"UPDATE {table} SET {column} = ? WHERE uid IN (?, ?)", (value, uid, second)))
            refusals["record for another row"] = run(db, record(db, table, second, column), update(table, column, value, uid))
    for name, refusal in refusals.items():
        if name == "open record left at commit":
            assert refusal is not None and "FOREIGN KEY" in refusal, (name, refusal)    # the deferred guard
        else:
            by_candidate(name, refusal, "NOT NULL")
    assert cell(db, table, uid, column) == before
    assert db.execute("SELECT count(*) FROM k2_erasures").fetchone()[0] == 0

    # the one permitted erasure, and what may not follow it
    key = str(uuid.uuid4())
    with db.erasure.erasing(db.block, [WORDING]):
        assert run(db, record(db, table, uid, column, key=key), update(table, column, value, uid)) is None
    assert cell(db, table, uid, column) == value and WORDING not in value
    assert db.execute("SELECT state, guard FROM k2_erasures WHERE uid = ?", (key,)).fetchone() == ("applied", None)
    after = {
        "reuse the applied record": run(db, update(table, column, "wieder", uid)),
        "reset the record to open": run(db, ("UPDATE k2_erasures SET state = 'open', guard = 0 WHERE uid = ?", (key,))),
        "change the record's target": run(db, ("UPDATE k2_erasures SET target_uid = 'x' WHERE uid = ?", (key,))),
        "delete the record": run(db, ("DELETE FROM k2_erasures WHERE uid = ?", (key,))),
        "replace the record": run(db, ("INSERT OR REPLACE INTO k2_erasures VALUES (?, ?, ?, ?, ?, ?, 'open', 0)",
                                       (key, db.block, table, uid, column, value))),
        "INSERT OR IGNORE a record": run(db, ("INSERT OR IGNORE INTO k2_erasures VALUES (?, ?, ?, ?, ?, ?, 'open', 0)",
                                              (str(uuid.uuid4()), db.block, table, uid, column, "y"))),
    }
    for name, refusal in after.items():
        by_candidate(name, refusal, "FOREIGN KEY")
    assert cell(db, table, uid, column) == value


# -- the five findings of the review of check point 1 ----------------------------------------------------

@pytest.mark.parametrize("table", PROTECTED)
def test_1_a_record_cannot_state_any_new_wording_as_the_new_value(db, table):
    column, uid = CHOSEN[table], uid_of(db, table)
    before = cell(db, table, uid, column)
    for invented in (INVENTED, before.replace(WORDING, INVENTED), before.replace(WORDING, DELETED + " " + INVENTED),
                     DELETED, ""):
        with db.erasure.erasing(db.block, [WORDING]):
            refusal = run(db, record(db, table, uid, column, expected=invented), update(table, column, invented, uid))
        by_candidate(f"expected {invented[:30]!r}", refusal)
    # a connection that does not run the erasure function (another tool) cannot insert any record
    plain = sqlite3.connect(db.execute("PRAGMA database_list").fetchone()[2], isolation_level=None)
    plain.execute("PRAGMA foreign_keys=ON")
    try:
        refusal = run(plain, ("INSERT INTO k2_erasures VALUES (?, ?, ?, ?, ?, ?, 'open', 0)",
                              (str(uuid.uuid4()), db.block, table, uid, column, before.replace(WORDING, DELETED))))
        assert refusal and "no such function: oi_erasure_value" in refusal, refusal
    finally:
        plain.close()
    assert cell(db, table, uid, column) == before


@pytest.mark.parametrize("table", PROTECTED)
def test_2_a_deletion_is_a_cause_only_while_it_is_erased_and_only_for_cells_with_its_wording(db, table):
    column, uid = CHOSEN[table], uid_of(db, table)
    before, value = cell(db, table, uid, column), erased(db, table, uid, column)
    # an earlier, finished deletion (mode 'deleted') is no general permission
    by_candidate("old deletion as cause", run(db, record(db, table, uid, column, cause=db.old_block, expected=value),
                                             update(table, column, value, uid)))
    # the running erasure of one deletion does not let another deletion's block stand as cause
    with db.erasure.erasing(db.block, [WORDING]):
        by_candidate("other deletion as cause while one runs", run(
            db, record(db, table, uid, column, cause=db.old_block, expected=value), update(table, column, value, uid)))
    # a running deletion whose wording is not in this cell is no cause for it
    with db.erasure.erasing(db.block, [OTHER_WORDING]):
        by_candidate("cell without the cause's wording", run(
            db, record(db, table, uid, column, expected=value), update(table, column, value, uid)))
    # a block that is not a deletion, even while registered
    with db.erasure.erasing(db.not_deleted, [WORDING]):
        by_candidate("block without deletion", run(
            db, record(db, table, uid, column, cause=db.not_deleted, expected=value), update(table, column, value, uid)))
    assert cell(db, table, uid, column) == before


def test_3_the_guard_cannot_be_disarmed_by_filling_its_parent_table(db):
    uid = uid_of(db, "article_versions")
    for statement in ("INSERT INTO k2_never VALUES (0)", "INSERT INTO k2_never (id) VALUES (NULL)",
                      "INSERT OR REPLACE INTO k2_never VALUES (0)", "INSERT OR IGNORE INTO k2_never VALUES (0)"):
        by_candidate(statement, run(db, statement), "CHECK constraint failed")
    assert db.execute("SELECT count(*) FROM k2_never").fetchone()[0] == 0
    with db.erasure.erasing(db.block, [WORDING]):
        refusal = run(db, "INSERT OR IGNORE INTO k2_never VALUES (0)", record(db, "article_versions", uid, "title"))
    by_candidate("fill the guard, then commit an open record", refusal, "CHECK constraint failed")
    assert db.execute("SELECT count(*) FROM k2_erasures").fetchone()[0] == 0


@pytest.mark.parametrize("table", PROTECTED)
def test_4_no_record_and_no_applied_state_for_a_cell_that_already_holds_the_value(db, table):
    column, uid = CHOSEN[table], uid_of(db, table)
    value = erased(db, table, uid, column)
    with db.erasure.erasing(db.block, [WORDING]):
        assert run(db, record(db, table, uid, column), update(table, column, value, uid)) is None   # erased once
        key = str(uuid.uuid4())
        by_candidate("record for a cell that holds the value, then applied by hand", run(
            db, record(db, table, uid, column, expected=cell(db, table, uid, column), key=key),
            ("UPDATE k2_erasures SET state = 'applied', guard = NULL WHERE uid = ?", (key,))))
    second = uid_of(db, table, 1)
    if second:                                           # a cell the running deletion does not change
        with db.erasure.erasing(db.block, [OTHER_WORDING]):
            by_candidate("record for a cell without change", run(
                db, record(db, table, second, column, expected=cell(db, table, second, column))))
    assert db.execute("SELECT count(*) FROM k2_erasures WHERE target_uid = ? AND state = 'applied'",
                      (uid,)).fetchone()[0] == 1


@pytest.mark.parametrize("table", PROTECTED)
def test_5_one_open_record_per_cell_and_no_reuse_of_an_old_cause(db, table):
    column, uid = CHOSEN[table], uid_of(db, table)
    value = erased(db, table, uid, column)
    with db.erasure.erasing(db.block, [WORDING]):
        by_candidate("two open records for one cell", run(db, record(db, table, uid, column),
                                                         record(db, table, uid, column)))
        assert run(db, record(db, table, uid, column), update(table, column, value, uid)) is None
    # the deletion is finished: its cause cannot be used again, for this cell or another one
    second = uid_of(db, table, 1)
    for target in [uid] + ([second] if second else []):
        current = cell(db, table, target, column)
        by_candidate("old cause after its erasure", run(
            db, ("INSERT INTO k2_erasures VALUES (?, ?, ?, ?, ?, ?, 'open', 0)",
                 (str(uuid.uuid4()), db.block, table, target, column, current.replace(WORDING, DELETED) + " x")),
            update(table, column, current + " x", target)))
    assert db.execute("SELECT count(*) FROM k2_erasures").fetchone()[0] == 1


# -- what the candidate leaves possible and what it cannot overcome ---------------------------------------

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
    """Shown, not hidden: someone who edits the file can switch off foreign keys, register a function of their
    own or drop a trigger. ``knowledge verify`` and the connection contract (``foreign_keys=ON``) answer the first
    and the last for program errors (L28); none of them protects against deliberate editing."""
    uid = uid_of(db, "article_versions")
    db.execute("PRAGMA foreign_keys=OFF")
    with db.erasure.erasing(db.block, [WORDING]):
        assert run(db, record(db, "article_versions", uid, "title")) is None     # an open record survives the commit
    db.execute("PRAGMA foreign_keys=ON")
    db.create_function("oi_erasure_value", 5, lambda *a: 1)                    # a function of one's own
    passage = uid_of(db, "passages")
    assert run(db, ("INSERT INTO k2_erasures VALUES (?, ?, ?, ?, ?, 'frei', 'open', 0)",
                    (str(uuid.uuid4()), db.block, "passages", passage, "text")),
               update("passages", "text", "frei", passage)) is None
    assert run(db, "DROP TRIGGER article_versions_erasable", update("article_versions", "title", "frei", uid)) is None


# -- R2: wording in JSON keys ----------------------------------------------------------------------------

def _plant_manifest(db, table, notes: dict) -> tuple[str, str]:
    uid = uid_of(db, table)
    record = json.loads(cell(db, table, uid, "manifest"))
    record["notes"] = notes
    text = json.dumps(record, ensure_ascii=False)
    with db.erasure.erasing(db.block, []):      # nothing to erase: plant through a lifted trigger, then put it back
        sql = db.execute("SELECT sql FROM sqlite_master WHERE name = ?", (f"{table}_erasable",)).fetchone()[0]
        db.execute(f"DROP TRIGGER {table}_erasable")
        db.execute(f"UPDATE {table} SET manifest = ? WHERE uid = ?", (text, uid))
        db.execute(sql)
    return uid, text


@pytest.mark.parametrize("table", ["exports", "collection_exports"])
def test_r2_keys_of_a_json_column_are_erased_and_collisions_keep_every_value(db, table):
    notes = {f"Notiz zu: {WORDING}": "erster Wert", f"Notiz zu: {DELETED}": "zweiter Wert",
             f"Notiz zu: {DELETED} #2": "dritter Wert", "ohne Wortlaut": f"Wert mit {WORDING}"}
    uid, before = _plant_manifest(db, table, notes)
    value = erased(db, table, uid, "manifest")
    assert value == erased(db, table, uid, "manifest"), "the erasure is not deterministic"
    after = json.loads(value)["notes"]
    assert WORDING not in value
    assert after == {f"Notiz zu: {DELETED} #3": "erster Wert", f"Notiz zu: {DELETED}": "zweiter Wert",
                     f"Notiz zu: {DELETED} #2": "dritter Wert", "ohne Wortlaut": f"Wert mit {DELETED}"}
    # erasing only the values (today's _erase_wording) is not the derived value and is refused
    only_values = json.loads(before)
    only_values["notes"] = {k: v.replace(WORDING, DELETED) for k, v in only_values["notes"].items()}
    with db.erasure.erasing(db.block, [WORDING]):
        by_candidate("values erased, key kept", run(db, record(db, table, uid, "manifest",
                                                               expected=json.dumps(only_values, sort_keys=True,
                                                                                   ensure_ascii=False))))
        assert run(db, record(db, table, uid, "manifest"), update(table, "manifest", value, uid)) is None
    assert json.loads(cell(db, table, uid, "manifest"))["notes"] == after
