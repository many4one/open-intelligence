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
import shutil
import sqlite3
import uuid

import pytest

from open_intelligence.knowledge import erasure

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


# -- the running erasure, from the store's own module ------------------------------------------------------

class ErasureContext:
    """A running erasure on this connection, as ``knowledge/erasure.py`` opens it, for the direct-SQL attacks:
    the store's own registry and context with the store's own plan for the wordings given here. How a context is
    bound (lock, journal, transaction, derived wordings) is tested in ``test_k2_erasure_context.py`` (L32a–g)."""

    def __init__(self, db: sqlite3.Connection):
        self.db = db
        self.registry = erasure.register(db)

    @contextmanager
    def erasing(self, cause: str, wordings):
        context = erasure.Context(cause, erasure.patterns(wordings))
        context.prepare(self.db)
        self.registry.context = context
        try:
            yield context
        finally:
            self.registry.context = None
            context.close()


def _columns(db, table):
    return [r[1] for r in db.execute(f"PRAGMA table_info('{table}')")]


# -- a real knowledge database with the store's triggers ------------------------------------------------------------

@pytest.fixture(scope="module")
def filled(tmp_path_factory):
    """A real knowledge database with rows in every protected table; every chosen cell repeats ``WORDING``."""
    work = tmp_path_factory.mktemp("k2-triggers")
    rep.tiny_store(work)
    for path in sorted((work / "store").rglob("wissen.sqlite3")):
        with sqlite3.connect(path) as db:
            if all(db.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in PROTECTED):
                # Set-up with the operator's rights: the store's triggers that forbid any change of a protected
                # table are lifted for the planting and made again by the store's own (repeatable) migration step.
                for table in PROTECTED:
                    db.execute(f"DROP TRIGGER {table}_fixed")
                for table, column in CHOSEN.items():
                    db.execute(f"UPDATE {table} SET {column} = {column} || ' ' || ?", (WORDING,))
                erasure.install(db)
                assert sorted(r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'")
                              if r[0] in erasure.triggers(db)) == sorted(erasure.triggers(db))
                return path
    pytest.fail("no knowledge database with rows in every protected table")


def _block(db, mode="deleted"):
    uid = str(uuid.uuid4())
    db.execute("INSERT INTO blocks (target_kind, target_id, mode, reason, at, actor, uid) "
               "VALUES ('text_version', 1, ?, 'other', 'jetzt', 'tester', ?)", (mode, uid))
    return uid


class _Connection(sqlite3.Connection):
    """A connection that can carry the test's attributes (the running erasure and the blocks it uses)."""


@pytest.fixture(params=["OFF", "ON"], ids=["recursive_triggers=OFF", "recursive_triggers=ON"])
def db(filled, tmp_path, request):
    path = tmp_path / "wissen.sqlite3"
    shutil.copy(filled, path)
    connection = sqlite3.connect(path, isolation_level=None, factory=_Connection)
    connection.execute("PRAGMA foreign_keys=ON")
    connection.execute(f"PRAGMA recursive_triggers={request.param}")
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
    return erasure.erase_value(erasure.patterns([WORDING]), cell(db, table, uid, column))


def record(db, table, uid, column, expected=None, *, state="open", cause=None, key=None):
    """An erasure record as a direct INSERT; ``expected`` defaults to the correctly derived value."""
    return (RECORD, (key or str(uuid.uuid4()), cause or db.block, table, uid, column,
                     erased(db, table, uid, column) if expected is None else expected, state,
                     0 if state == "open" else None))


# An erasure record as the store writes one for a cell without a stored hash (before and after empty).
RECORD = ("INSERT INTO erasures (uid, cause, target_table, target_uid, target_column, before, after, expected, state, "
          "at, guard) VALUES (?, ?, ?, ?, ?, NULL, NULL, ?, ?, 'jetzt', ?)")
RECORD_OR = lambda how: RECORD.replace("INSERT INTO", f"INSERT OR {how} INTO")  # noqa: E731


def update(table, column, value, uid):
    return (f"UPDATE {table} SET {column} = ? WHERE uid = ?", (value, uid))


def fixed_column(db, table):
    """A column without content and without a CHECK, so that a change of it is refused by the trigger alone."""
    columns = _columns(db, table)
    return next(c for c in ("at", "created_at", "context_sha256") if c in columns)


CANDIDATE = ("erasure record", "changed only by an open erasure", ": kept", "never replaced", "erasure guard",
             "UNIQUE constraint failed: erasures", "never deleted")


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
            "record expecting NULL": run(db, (RECORD, (str(uuid.uuid4()), db.block, table, uid, column, None,
                                                       "open", 0))),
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
    assert db.execute("SELECT count(*) FROM erasures").fetchone()[0] == 0

    # the one permitted erasure, and what may not follow it
    key = str(uuid.uuid4())
    with db.erasure.erasing(db.block, [WORDING]):
        assert run(db, record(db, table, uid, column, key=key), update(table, column, value, uid)) is None
    assert cell(db, table, uid, column) == value and WORDING not in value
    # applied, and the value it fixed is not kept in the record (it held no stored hash)
    assert db.execute("SELECT state, guard, expected, before, after FROM erasures WHERE uid = ?",
                      (key,)).fetchone() == ("applied", None, None, None, None)
    after = {
        "reuse the applied record": run(db, update(table, column, "wieder", uid)),
        "reset the record to open": run(db, ("UPDATE erasures SET state = 'open', guard = 0, expected = ? "
                                             "WHERE uid = ?", (value, key))),
        "change the record's target": run(db, ("UPDATE erasures SET target_uid = 'x' WHERE uid = ?", (key,))),
        "delete the record": run(db, ("DELETE FROM erasures WHERE uid = ?", (key,))),
        "replace the record": run(db, (RECORD_OR("REPLACE"), (key, db.block, table, uid, column, value, "open", 0))),
        "INSERT OR IGNORE a record": run(db, (RECORD_OR("IGNORE"), (str(uuid.uuid4()), db.block, table, uid, column,
                                                                    "y", "open", 0))),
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
        refusal = run(plain, (RECORD, (str(uuid.uuid4()), db.block, table, uid, column,
                                       before.replace(WORDING, DELETED), "open", 0)))
        assert refusal and "no such function: oi_erasure_" in refusal, refusal      # value, order or file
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
    for statement in ("INSERT INTO erasure_guard VALUES (0)", "INSERT INTO erasure_guard (id) VALUES (NULL)",
                      "INSERT OR REPLACE INTO erasure_guard VALUES (0)", "INSERT OR IGNORE INTO erasure_guard VALUES (0)"):
        by_candidate(statement, run(db, statement), "CHECK constraint failed")
    assert db.execute("SELECT count(*) FROM erasure_guard").fetchone()[0] == 0
    with db.erasure.erasing(db.block, [WORDING]):
        refusal = run(db, "INSERT OR IGNORE INTO erasure_guard VALUES (0)", record(db, "article_versions", uid, "title"))
    by_candidate("fill the guard, then commit an open record", refusal, "CHECK constraint failed")
    assert db.execute("SELECT count(*) FROM erasures").fetchone()[0] == 0


@pytest.mark.parametrize("table", PROTECTED)
def test_4_no_record_and_no_applied_state_for_a_cell_that_already_holds_the_value(db, table):
    column, uid = CHOSEN[table], uid_of(db, table)
    value = erased(db, table, uid, column)
    with db.erasure.erasing(db.block, [WORDING]):
        assert run(db, record(db, table, uid, column), update(table, column, value, uid)) is None   # erased once
        key = str(uuid.uuid4())
        by_candidate("record for a cell that holds the value, then applied by hand", run(
            db, record(db, table, uid, column, expected=cell(db, table, uid, column), key=key),
            ("UPDATE erasures SET state = 'applied', guard = NULL, expected = NULL WHERE uid = ?", (key,))))
    second = uid_of(db, table, 1)
    if second:                                           # a cell the running deletion does not change
        with db.erasure.erasing(db.block, [OTHER_WORDING]):
            by_candidate("record for a cell without change", run(
                db, record(db, table, second, column, expected=cell(db, table, second, column))))
    assert db.execute("SELECT count(*) FROM erasures WHERE target_uid = ? AND state = 'applied'",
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
            db, (RECORD, (str(uuid.uuid4()), db.block, table, target, column,
                          current.replace(WORDING, DELETED) + " x", "open", 0)),
            update(table, column, current + " x", target)))
    assert db.execute("SELECT count(*) FROM erasures").fetchone()[0] == 1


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
    db.create_function("oi_erasure_value", 6, lambda *a: 1)                    # functions of one's own
    db.create_function("oi_erasure_file", 3, lambda *a: 1)
    passage = uid_of(db, "passages")
    assert run(db, (RECORD, (str(uuid.uuid4()), db.block, "passages", passage, "text", "frei", "open", 0)),
               update("passages", "text", "frei", passage)) is None
    assert run(db, "DROP TRIGGER article_versions_fixed", update("article_versions", "title", "frei", uid)) is None


# -- R2: wording in JSON keys ----------------------------------------------------------------------------

def _plant_manifest(db, table, notes: dict) -> tuple[str, str]:
    uid = uid_of(db, table)
    record = json.loads(cell(db, table, uid, "manifest"))
    record["notes"] = notes
    text = json.dumps(record, ensure_ascii=False)
    with db.erasure.erasing(db.block, []):      # nothing to erase: plant through a lifted trigger, then put it back
        sql = db.execute("SELECT sql FROM sqlite_master WHERE name = ?", (f"{table}_fixed",)).fetchone()[0]
        db.execute(f"DROP TRIGGER {table}_fixed")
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
    # erasing only the values (the erasure before K2) is not the derived value and is refused
    only_values = json.loads(before)
    only_values["notes"] = {k: v.replace(WORDING, DELETED) for k, v in only_values["notes"].items()}
    with db.erasure.erasing(db.block, [WORDING]):
        by_candidate("values erased, key kept", run(db, record(db, table, uid, "manifest",
                                                               expected=json.dumps(only_values, sort_keys=True,
                                                                                   ensure_ascii=False))))
        assert run(db, record(db, table, uid, "manifest"), update(table, "manifest", value, uid)) is None
    assert json.loads(cell(db, table, uid, "manifest"))["notes"] == after
