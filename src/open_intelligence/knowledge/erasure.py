"""Recorded erasure of deleted wording in the knowledge database (ADR-080 sections 2, 3 and 6; amendment E-2;
K2 of #192 with supplement B, L32a–g).

**What is protected.** Versions, events, passages, reviews and recorded exports of articles and collections
(``PROTECTED``) never change, except that deleted wording is erased from them. Four further tables keep what they
name by triggers of their own (``GUARDED``); the operator's name in them is wording (E-4) and is erased the same
way. Every such change of one cell is bound to one **erasure record** (table ``erasures``): the cause (a block of
mode ``deleted``), the cell, the value the cell must become (``expected``), and for a cell that holds a stored hash
the hash before and after. Triggers refuse every other change, also by direct SQL; a record is inserted only
``open``, becomes ``applied`` only when its cell holds the value, is never changed otherwise, never deleted, never
replaced; a deferred foreign key to a table that can hold no row makes a commit fail while a record is open.

**The new value is derived, never stated.** A record is admitted only if ``oi_erasure_value`` answers 1 for it.
That function is registered on every write connection of the store (``register``); it answers 1 only while an
erasure context (``erasing``) is open on this connection, in this connection's transaction, for exactly this
cause, and only for a cell the context planned itself with exactly this old and this new value. The context takes
no wording from its caller: it derives the deleted wordings from the store (the quotes and texts the deletion
removes, the same as the erasure before K2) and computes every new value with the table's hash rule
(``hash_rules``). A connection without the function (any other tool, the ``sqlite3`` shell) cannot insert a record.

**The context is bound** (L32a–g): only while this thread holds the exclusive deletion lock of this store (a); for
a deletion of an original only while its journal entry is open, names the original the cause rests on, names the
deletion identifier that stands in the store and has not recorded this scope as done (b, e); the cause is the block
the context inserts itself in the same transaction, so a finished deletion can never be a cause again (e); only
inside one write transaction of the connection (d); one context per connection at a time (f); the wordings live
only in the context's memory and are dropped when it closes; the record stores no wording (after the change its
``expected`` is cleared; only a hash that was stored before stays, as ``before`` and ``after``) (g).

A deletion of a knowledge object by a person (``knowledge block --delete``, the Redaktion) is no deletion of an
original and has no journal entry: there the context is opened under the exclusive deletion lock that ``block``
takes itself, after a new deletion identifier, with the block it inserts as the cause (see ``KnowledgeStore.block``).

**Limit** (ADR-079 section 9): someone who edits the file with the operator's rights (drops a trigger, turns
``foreign_keys`` off, registers a function of their own) can change anything; ``knowledge verify`` reports missing
or changed triggers, open records and hashes that do not match their rule.
"""

from __future__ import annotations

from contextlib import contextmanager
import json
import re
import sqlite3
import uuid

from open_intelligence.data import content_contract as contract
from open_intelligence.data.scope import deletion_identity, holds_deletion_lock
from open_intelligence.documents import source_text
from open_intelligence.knowledge import hash_rules

DELETED = "[gelöscht]"
MIN_REUSE_CHARS = 20
DATABASE = "wissen.sqlite3"
# The columns the erasure erases: every column the content contract classifies as wording.
ERASED = frozenset(contract.wording_columns(DATABASE))
# The other databases of a scope and the columns erased in them, with the same wordings (no historical rows there:
# no records). The claim index is emptied and built again instead (``aussagenindex.sqlite3`` has no wording column).
ELSEWHERE = ("cases.sqlite3", "documents.sqlite3", "graph.sqlite3", "index.sqlite3")
ERASED_ELSEWHERE = {name: frozenset(contract.wording_columns(name)) for name in ELSEWHERE}

PROTECTED = ("article_versions", "article_events", "passages", "passage_reviews", "exports",
             "collection_versions", "collection_events", "collection_exports")
# The cells of a protected row that hold a hash computed from other cells of the row (or of its neighbours).
HASHES = {"article_versions": ("sha256",), "passages": ("text_sha256", "context_sha256"),
          "collection_versions": ("sha256",)}
# Tables whose own triggers keep what they name: the wording among those columns changes only with a record.
GUARDED = {"shares": ("created_by", "revoked_by"), "claim_bases": ("actor", "ended_by"),
           "basis_releases": ("actor",), "collections": ("created_by",)}


class ErasureRefused(RuntimeError):
    """An erasure context was asked for where none may be opened (a program error or a manipulated state)."""


# -- which cells change only with a record ------------------------------------------------------------------

def _columns(db, table: str) -> list[str]:
    return [r[1] for r in db.execute(f"PRAGMA table_info('{table}')")]


def _rows(db, sql: str, params=()) -> list[dict]:
    """Rows as dicts, whatever row factory the connection has."""
    cursor = db.execute(sql, params)
    names = [d[0] for d in cursor.description]
    return [dict(zip(names, row)) for row in cursor.fetchall()]


def recorded(db) -> dict[str, list[str]]:
    """Per table, the columns that change only with an erasure record: the wording and hash columns of every
    protected table, the wording columns that the triggers of a guarded table keep."""
    wording = ERASED
    out = {}
    for table in PROTECTED:
        columns = _columns(db, table)
        out[table] = [c for c in columns if (table, c) in wording or c in HASHES.get(table, ())]
    for table, kept in GUARDED.items():
        columns = _columns(db, table)
        out[table] = [c for c in kept if c in columns and (table, c) in wording]
    return out


# -- the schema: records, guard, triggers --------------------------------------------------------------------

def _unrecorded(table: str, column: str) -> str:
    return (f"(NEW.{column} IS NOT OLD.{column} AND NOT EXISTS (SELECT 1 FROM erasures WHERE state = 'open' AND "
            f"target_table = '{table}' AND target_uid = OLD.uid AND target_column = '{column}' AND "
            f"expected IS NEW.{column}))")


def _applied(table: str, columns: list[str]) -> str:
    return "\n".join(
        f"  UPDATE erasures SET state = 'applied', guard = NULL, expected = NULL WHERE state = 'open' AND "
        f"target_table = '{table}' AND target_uid = OLD.uid AND target_column = '{c}' AND expected IS NEW.{c} AND "
        f"NEW.{c} IS NOT OLD.{c};" for c in columns)


def _guarded_condition(table: str, columns: list[str]) -> tuple[str, str]:
    """The condition of a guarded table's own trigger, with its wording columns changeable by a record; and the
    trigger's message, unchanged."""
    u = {c: (_unrecorded(table, c) if c in columns else f"NEW.{c} IS NOT OLD.{c}") for c in GUARDED[table]}
    if table == "shares":
        return (f"NEW.id IS NOT OLD.id OR NEW.claim IS NOT OLD.claim OR NEW.state IS NOT OLD.state "
                f"OR NEW.target IS NOT OLD.target OR NEW.source_protection IS NOT OLD.source_protection "
                f"OR NEW.carried IS NOT OLD.carried OR NEW.created_at IS NOT OLD.created_at OR {u['created_by']} "
                f"OR (OLD.revoked_at IS NOT NULL AND (NEW.revoked_at IS NOT OLD.revoked_at OR {u['revoked_by']}))",
                "what a share names never changes, and a revocation is never taken back")
    if table == "claim_bases":
        return (f"NEW.id IS NOT OLD.id OR NEW.claim IS NOT OLD.claim OR NEW.share IS NOT OLD.share "
                f"OR NEW.state_uid IS NOT OLD.state_uid OR NEW.source IS NOT OLD.source OR NEW.at IS NOT OLD.at "
                f"OR {u['actor']} OR (OLD.ended_at IS NOT NULL AND (NEW.ended_at IS NOT OLD.ended_at "
                f"OR {u['ended_by']} OR NEW.level IS NOT OLD.level))",
                "what a basis names never changes, and its end is never taken back")
    if table == "basis_releases":
        return (f"NEW.id IS NOT OLD.id OR NEW.basis IS NOT OLD.basis OR NEW.claim IS NOT OLD.claim "
                f"OR NEW.state_uid IS NOT OLD.state_uid OR NEW.at IS NOT OLD.at OR {u['actor']}",
                "a decision after the end of a basis is never changed")
    return (f"NEW.id IS NOT OLD.id OR NEW.slug IS NOT OLD.slug OR NEW.kind IS NOT OLD.kind "
            f"OR NEW.created_at IS NOT OLD.created_at OR {u['created_by']}", "a collection keeps its name and kind")


def schema(db) -> list[str]:
    """The statements of the erasure schema for the tables as they are in ``db`` (deterministic: ``knowledge
    verify`` compares the triggers in the database with these)."""
    cells = recorded(db)
    targets = [(t, c) for t, columns in cells.items() for c in columns]
    current = " ".join(f"WHEN '{t}.{c}' THEN (SELECT {c} FROM {t} WHERE uid = NEW.target_uid)" for t, c in targets)
    holds = " ".join(f"WHEN '{t}.{c}' THEN (SELECT {c} FROM {t} WHERE uid = OLD.target_uid) IS OLD.expected"
                     for t, c in targets)
    known = ", ".join(f"'{t}.{c}'" for t, c in targets)
    hashed = ", ".join(f"'{t}.{c}'" for t, columns in HASHES.items() for c in columns)
    cell = "NEW.target_table || '.' || NEW.target_column"
    out = [
        "CREATE TABLE erasure_guard (id INTEGER PRIMARY KEY CHECK (0))",
        "CREATE TABLE erasures (uid TEXT PRIMARY KEY, cause TEXT NOT NULL, target_table TEXT NOT NULL, "
        "target_uid TEXT NOT NULL, target_column TEXT NOT NULL, before TEXT, after TEXT, expected TEXT, "
        "state TEXT NOT NULL CHECK (state IN ('open', 'applied')), at TEXT NOT NULL, "
        "guard INTEGER REFERENCES erasure_guard(id) DEFERRABLE INITIALLY DEFERRED, "
        "CHECK ((state = 'open') = (guard IS NOT NULL)), CHECK ((state = 'open') = (expected IS NOT NULL)))",
        "CREATE UNIQUE INDEX erasures_one_open ON erasures (target_table, target_uid, target_column) "
        "WHERE state = 'open'",
        "CREATE INDEX erasures_target ON erasures (target_table, target_uid)",
        "CREATE TRIGGER erasure_guard_empty BEFORE INSERT ON erasure_guard "
        "BEGIN SELECT RAISE(ABORT, 'erasure guard: never filled'); END",
        f"CREATE TRIGGER erasures_admitted BEFORE INSERT ON erasures "
        f"WHEN NEW.state IS NOT 'open' OR NEW.guard IS NOT 0 OR NEW.expected IS NULL "
        f"OR {cell} NOT IN ({known}) "
        f"OR (SELECT mode FROM blocks WHERE uid = NEW.cause) IS NOT 'deleted' "
        f"OR (CASE {cell} {current} END) IS NEW.expected "
        f"OR (CASE WHEN {cell} IN ({hashed}) THEN NEW.before IS NOT (CASE {cell} {current} END) "
        f"OR NEW.after IS NOT NEW.expected ELSE NEW.before IS NOT NULL OR NEW.after IS NOT NULL END) "
        f"OR oi_erasure_value(NEW.cause, NEW.target_table, NEW.target_uid, NEW.target_column, "
        f"(CASE {cell} {current} END), NEW.expected) IS NOT 1 "
        f"BEGIN SELECT RAISE(ABORT, 'erasure record: only for the running erasure of its cause, with the derived "
        f"value'); END",
        "CREATE TRIGGER erasures_never_replaced BEFORE INSERT ON erasures "
        "WHEN EXISTS (SELECT 1 FROM erasures WHERE uid = NEW.uid) "
        "BEGIN SELECT RAISE(ABORT, 'erasure record: never replaced'); END",
        "CREATE TRIGGER erasures_kept BEFORE DELETE ON erasures BEGIN SELECT RAISE(ABORT, 'erasure record: kept'); END",
        f"CREATE TRIGGER erasures_fixed BEFORE UPDATE ON erasures "
        f"WHEN NOT (OLD.state = 'open' AND NEW.state = 'applied' AND NEW.guard IS NULL AND NEW.expected IS NULL "
        f"AND NEW.uid = OLD.uid AND NEW.cause = OLD.cause AND NEW.target_table = OLD.target_table "
        f"AND NEW.target_uid = OLD.target_uid AND NEW.target_column = OLD.target_column "
        f"AND NEW.before IS OLD.before AND NEW.after IS OLD.after AND NEW.at = OLD.at "
        f"AND CASE OLD.target_table || '.' || OLD.target_column {holds} ELSE 0 END) "
        f"BEGIN SELECT RAISE(ABORT, 'erasure record: changes only from open to applied, with the cell erased'); END",
    ]
    for table in PROTECTED:
        columns = _columns(db, table)
        erasable = cells[table]
        fixed = [c for c in columns if c not in erasable and c != "uid"]
        changed = " OR ".join([f"NEW.{c} IS NOT OLD.{c}" for c in fixed]
                              + ["(OLD.uid IS NOT NULL AND NEW.uid IS NOT OLD.uid)"]
                              + [_unrecorded(table, c) for c in erasable])
        out += [f"CREATE TRIGGER {table}_fixed BEFORE UPDATE ON {table} WHEN {changed} "
                f"BEGIN SELECT RAISE(ABORT, '{table}: changed only by an open erasure record, to its fixed value'); "
                f"END",
                f"CREATE TRIGGER {table}_erased AFTER UPDATE ON {table} BEGIN\n{_applied(table, erasable)}\nEND"]
        if not table.startswith("collection_"):     # the collection tables keep their own (C2.3)
            out.append(f"CREATE TRIGGER {table}_kept BEFORE DELETE ON {table} "
                       f"BEGIN SELECT RAISE(ABORT, '{table}: kept'); END")
    for table in GUARDED:
        condition, message = _guarded_condition(table, cells[table])
        out.append(f"CREATE TRIGGER {table}_fixed BEFORE UPDATE ON {table} WHEN {condition} "
                   f"BEGIN SELECT RAISE(ABORT, '{message}'); END")
        if cells[table]:
            out.append(f"CREATE TRIGGER {table}_erased AFTER UPDATE ON {table} BEGIN\n"
                       f"{_applied(table, cells[table])}\nEND")
    return out


def triggers(db) -> dict[str, str]:
    """The triggers of the erasure schema by name, as ``schema`` makes them for this database."""
    found = {}
    for statement in schema(db):
        match = re.match(r"CREATE TRIGGER (\w+) ", statement)
        if match:
            found[match.group(1)] = statement
    return found


def install(db) -> None:
    """Schema version 13 to 14 (K2): the erasure records and their triggers. The triggers that kept a collection
    table and a guarded table before are replaced by these (stricter, but erasable); the step can run again."""
    names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type IN ('table', 'trigger', 'index')")}
    for name in sorted({*(f"{t}_fixed" for t in (*PROTECTED, *GUARDED)),
                        *(f"{t}_erased" for t in (*PROTECTED, *GUARDED)),
                        *(f"{t}_kept" for t in PROTECTED if not t.startswith("collection_"))}):
        if name in names:
            db.execute(f"DROP TRIGGER {name}")
    names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type IN ('table', 'trigger', 'index')")}
    for statement in schema(db):
        name = re.match(r"CREATE (?:UNIQUE )?(?:TABLE|INDEX|TRIGGER) (\w+)", statement).group(1)
        if name not in names:
            db.execute(statement)
    db.execute("PRAGMA user_version = 14")


# -- the deleted wordings and how a value is erased -------------------------------------------------------

def patterns(wordings) -> list[re.Pattern]:
    """The patterns a deletion erases: each wording of at least ``MIN_REUSE_CHARS`` characters (white space
    collapsed), with white space and line-end hyphens tolerated, in any case (as before K2)."""
    out = []
    for wording in sorted({" ".join((w or "").split()) for w in wordings}):
        if len(wording) >= MIN_REUSE_CHARS:
            out.append(re.compile(source_text.quote_pattern(wording).pattern, re.IGNORECASE))
    return out


def erase_text(found: list[re.Pattern], value: str) -> str:
    for pattern in found:
        value = pattern.sub(DELETED, value)
    return value


def erase_keys(found: list[re.Pattern], mapping: dict) -> dict:
    """The keys of one JSON object with the deleted wording erased (R2). Keys the erasure does not change keep
    their names. An erased key that would equal another key of the object gets `` #2``, `` #3``, …: the smallest
    number that is free, in the order the keys stand in the stored object, so the result is the same every time
    and no value is lost or merged."""
    erased = [(key, erase_text(found, key)) for key in mapping]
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


def _inside(found, value):
    if isinstance(value, str):
        return erase_text(found, value)
    if isinstance(value, list):
        return [_inside(found, v) for v in value]
    if isinstance(value, dict):
        return {k: _inside(found, v) for k, v in erase_keys(found, value).items()}
    return value


def erase_value(found: list[re.Pattern], value):
    """A stored value with the deleted wording replaced by ``DELETED``. A text that holds a JSON object or list
    is erased inside its strings and keys and written again as JSON (sorted keys, characters as they are), so it
    stays valid JSON; any other text directly. Other values are returned as they are."""
    if not found or not isinstance(value, str):
        return value
    stripped = value.lstrip()
    if stripped[:1] in ("{", "["):
        try:
            record = json.loads(value)
        except ValueError:
            record = None
        if isinstance(record, (dict, list)):
            new = _inside(found, record)
            return value if new == record else json.dumps(new, sort_keys=True, ensure_ascii=False)
    return erase_text(found, value)


def deleted_wordings(db, kind: str, target: int) -> list[str]:
    """What the deletion of this object removes and so erases everywhere, read from the store before it is
    removed: the quotes of the evidence resting on it; for a claim, its text and the quotes of all its evidence;
    for every verbatim claim resting on that evidence, the same (it is deleted with it). The same wordings the
    erasure took before K2 (``_forget`` and ``_delete_claim``); nothing comes from a caller."""
    column = {"evidence": "id", "text_version": "text_version", "history_ref": "history_ref", "claim": "claim"}.get(kind)
    evidence = [r[0] for r in db.execute(f"SELECT id FROM evidence WHERE {column} = ?", (target,))] if column else []

    def quotes(ids):
        return [r[0] for e in ids for r in [db.execute("SELECT quote FROM evidence WHERE id = ?", (e,)).fetchone()]
                if r and r[0]]

    def claim_wordings(claim):
        row = db.execute("SELECT text FROM claims WHERE id = ?", (claim,)).fetchone()
        return quotes([r[0] for r in db.execute("SELECT id FROM evidence WHERE claim = ?", (claim,))]) + \
            ([row[0]] if row and row[0] else [])
    found = quotes(evidence)
    if kind == "claim":
        found += claim_wordings(target)
    elif evidence:
        claims = sorted({r[0] for r in db.execute(
            f"SELECT claim FROM evidence WHERE id IN ({','.join('?' * len(evidence))})", evidence)})
        for claim in claims:
            if db.execute("SELECT 1 FROM claims WHERE id = ? AND rendering = 'woertlich' AND attribution IS NOT NULL",
                          (claim,)).fetchone():
                found += claim_wordings(claim)
    return found


# -- the registry on a connection and the context of one erasure ------------------------------------------

class Registry:
    """Registered on a write connection as ``oi_erasure_value``. Empty (every answer 0) unless an erasure
    context is open on this connection."""

    def __init__(self, db: sqlite3.Connection):
        self.db = db
        self.context: Context | None = None
        db.create_function("oi_erasure_value", 6, self.value, deterministic=False)

    def value(self, cause, table, uid, column, old, expected) -> int:
        context = self.context
        if context is None or not context.open or cause != context.cause or not self.db.in_transaction:
            return 0
        planned = context.plan.get((table, uid, column))
        if planned is None:
            return 0
        before, after = planned
        return 1 if before == old and after == expected and after != before else 0


_REGISTRIES: dict[int, Registry] = {}


def register(db: sqlite3.Connection) -> Registry:
    """Register the function on this write connection (once). ``unregister`` when the connection closes."""
    registry = _REGISTRIES.get(id(db))
    if registry is None or registry.db is not db:
        registry = _REGISTRIES[id(db)] = Registry(db)
    return registry


def unregister(db: sqlite3.Connection) -> None:
    registry = _REGISTRIES.pop(id(db), None)
    if registry is not None:
        registry.context = None


class Context:
    """One running erasure on one connection: its cause, the patterns of its wordings (in memory only) and the
    cells it plans to change. Closed when the transaction ends; then it answers nothing."""

    def __init__(self, cause: str, found: list[re.Pattern]):
        self.cause = cause
        self._found = found
        self.plan: dict[tuple[str, str, str], tuple] = {}
        self.open = True

    @property
    def wordings(self) -> int:
        return len(self._found)

    def erase(self, value):
        return erase_value(self._found if self.open else [], value)

    def close(self) -> None:
        self.open = False
        self._found = []
        self.plan = {}

    # -- applying it ----------------------------------------------------------------------------------

    def prepare(self, db) -> list[tuple]:
        """Plan the erasure from the database as it stands in this transaction: every wording column of the
        database (``content_contract``) with the deleted wording replaced, and the hash cells that change with it
        by their tables' rules. The cells that change only with a record are what ``oi_erasure_value`` admits
        (``plan``). Returns the changes per row: (table, rowid, uid, {column: (old, new)})."""
        if not self.open:
            raise ErasureRefused("this erasure has ended")
        self.plan = {}
        if not self._found:
            return []
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        cells = recorded(db)
        by_table: dict[str, list[str]] = {}
        for table, column in sorted(ERASED):
            if table in tables and column in _columns(db, table):
                by_table.setdefault(table, []).append(column)
        changes: list[tuple[str, int, str | None, dict]] = []      # (table, rowid, uid, {column: (old, new)})
        for table, columns in by_table.items():
            keyed = "uid" in _columns(db, table)
            for row in _rows(db, f"SELECT rowid AS r, {'uid' if keyed else 'NULL'} AS u, "
                                 f"{', '.join(columns)} FROM {table}"):
                changed = {}
                for column in columns:
                    new = self.erase(row[column])
                    if new != row[column]:
                        changed[column] = (row[column], new)
                if changed:
                    changes.append((table, row["r"], row["u"], changed))
        changes = self._with_hashes(db, changes)
        for table, _rowid, uid, changed in changes:
            for column, (old, new) in changed.items():
                if column in cells.get(table, ()):
                    self.plan[(table, uid, column)] = (old, new)
        return changes

    def apply(self, db, at: str) -> int:
        """Erase the deleted wording as ``prepare`` plans it: first one record per cell that changes only with a
        record (each admitted only for its planned value), then every changed row in one update. Returns the
        number of changed rows."""
        changes = self.prepare(db)
        for (table, uid, column), (old, new) in self.plan.items():
            hashed = column in HASHES.get(table, ())
            db.execute("INSERT INTO erasures (uid, cause, target_table, target_uid, target_column, before, after, "
                       "expected, state, at, guard) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'open', ?, 0)",
                       (str(uuid.uuid4()), self.cause, table, uid, column, old if hashed else None,
                        new if hashed else None, new, at))
        for table, rowid, _uid, changed in changes:
            db.execute(f"UPDATE {table} SET {', '.join(f'{c} = ?' for c in changed)} WHERE rowid = ?",
                       (*[new for _, new in changed.values()], rowid))
        return len(changes)

    def erase_elsewhere(self, scope_ctx) -> dict[str, int]:
        """Erase the same wordings from every wording column of the other databases of this scope (cases, document
        index, entity store, index of originals), each through its store's own connection and in one transaction
        of its own, committed before the knowledge database commits: if anything fails, the knowledge transaction
        rolls back, the deletion stays pending and the next run derives the wordings again. Returns the number of
        changed rows per database."""
        if not self.open:
            raise ErasureRefused("this erasure has ended")
        changed = {}
        if not self._found:
            return changed
        for name, opened in _other_connections(scope_ctx):
            with opened as db:
                db.execute("BEGIN IMMEDIATE")
                try:
                    count = 0
                    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
                    for table, column in sorted(ERASED_ELSEWHERE[name]):
                        if table not in tables or column not in _columns(db, table):
                            continue
                        for rowid, value in db.execute(f"SELECT rowid, {column} FROM {table}").fetchall():
                            new = self.erase(value)
                            if new != value:
                                db.execute(f"UPDATE {table} SET {column} = ? WHERE rowid = ?", (new, rowid))
                                count += 1
                    db.execute("COMMIT")
                except BaseException:
                    db.execute("ROLLBACK")
                    raise
            changed[name] = count
        return changed

    def _with_hashes(self, db, changes):
        """The hash cells that change with the wording, by each table's rule (ADR-080 section 3): a version's
        SHA-256 when its body changes (not when only its title does); a passage's text hash when its text
        changes and the context hash of every passage whose title, section, table head or neighbour's text hash
        changes; a collection version's SHA-256 when its title changes."""
        index = {(t, rowid): changed for t, rowid, _, changed in changes}
        uids = {(t, rowid): uid for t, rowid, uid, _ in changes}

        def add(table, rowid, uid, column, old, new):
            if new != old:
                key = (table, rowid)
                if key not in index:
                    index[key] = {}
                    uids[key] = uid
                index[key][column] = (old, new)
        for (table, rowid), changed in list(index.items()):
            if table == "article_versions" and "body" in changed:
                old = db.execute("SELECT sha256 FROM article_versions WHERE rowid = ?", (rowid,)).fetchone()[0]
                add(table, rowid, uids[(table, rowid)], "sha256", old, hash_rules.article_version(changed["body"][1]))
            if table == "collection_versions" and "title" in changed:
                row = db.execute("SELECT v.sha256, v.parts, c.kind FROM collection_versions v JOIN collections c "
                                 "ON c.id = v.collection WHERE v.rowid = ?", (rowid,)).fetchone()
                parts = index[(table, rowid)].get("parts", (None, row[1]))[1]
                add(table, rowid, uids[(table, rowid)], "sha256", row[0],
                    hash_rules.collection_version(row[2], changed["title"][1], json.loads(parts)))
        # passages, per version: their texts, sections and table heads as erased, then the hashes
        versions = {r[0] for (t, rowid) in index if t == "passages"
                    for r in [db.execute("SELECT version FROM passages WHERE rowid = ?", (rowid,)).fetchone()]}
        versions |= {rowid for (t, rowid), changed in index.items() if t == "article_versions" and "title" in changed}
        for version in sorted(versions):
            vrow = db.execute("SELECT rowid, title FROM article_versions WHERE id = ?", (version,)).fetchone()
            if vrow is None:
                continue
            rows = _rows(db, "SELECT rowid AS r, uid, position, kind, label, text, section, table_head, neighbours, "
                         "text_sha256, context_sha256 FROM passages WHERE version = ? ORDER BY position", (version,))
            has_title = any(r["kind"] == "title" for r in rows)
            vchanged = index.get(("article_versions", vrow[0]), {})
            title_old = vrow[1] if has_title else None
            title_new = vchanged.get("title", (vrow[1], vrow[1]))[1] if has_title else None
            new_text_hash, now = {}, {}
            for r in rows:
                changed = index.get(("passages", r["r"]), {})
                now[r["position"]] = {c: changed.get(c, (r[c], r[c]))[1] for c in ("text", "section", "table_head")}
                new_text_hash[r["position"]] = (hash_rules.passage_text(r["kind"], r["label"],
                                                                        now[r["position"]]["text"])
                                                if "text" in changed else r["text_sha256"])
            for r in rows:
                position = r["position"]
                neighbours = json.loads(r["neighbours"])
                add("passages", r["r"], r["uid"], "text_sha256", r["text_sha256"], new_text_hash[position])
                inputs_changed = (title_old != title_new and r["kind"] != "title") \
                    or now[position]["section"] != r["section"] or now[position]["table_head"] != r["table_head"] \
                    or any(new_text_hash.get(n) != next((x["text_sha256"] for x in rows if x["position"] == n), None)
                           for n in neighbours)
                if inputs_changed:
                    add("passages", r["r"], r["uid"], "context_sha256", r["context_sha256"],
                        hash_rules.passage_context(title_new, r["kind"], now[position]["section"],
                                                   now[position]["table_head"],
                                                   [new_text_hash[n] for n in neighbours if n in new_text_hash]))
        return [(t, rowid, uids[(t, rowid)], changed) for (t, rowid), changed in index.items() if changed]


def _other_connections(scope_ctx):
    """(database name, connection of its store) for each other database this scope has."""
    from open_intelligence.cases.store import CaseStore
    from open_intelligence.graph.store import EntityStore
    if (scope_ctx.directory / "cases.sqlite3").is_file():
        yield "cases.sqlite3", CaseStore(scope_ctx)._db()
    index = scope_ctx.document_index()
    if index.path.is_file():
        yield "documents.sqlite3", index._db()
    if scope_ctx.graph_path.is_file():
        yield "graph.sqlite3", EntityStore(scope_ctx.graph_path, scope=scope_ctx.scope)._db()
    originals = scope_ctx.originals()
    if originals.index.is_file():
        yield "index.sqlite3", originals._db()


def erased_since(db, targets, since: str) -> list[str]:
    """The causes (blocks of mode ``deleted``) of applied erasure records of these rows (``(table, uid)``) made at
    or after ``since``. An approval lapses through such a record (ADR-080 section 3): an erased title leaves the
    version's SHA-256 as it was, and the approval must not hold for a text a person has not looked at again."""
    causes = []
    for table, uid in targets:
        causes += [r[0] for r in db.execute("SELECT DISTINCT cause FROM erasures WHERE state = 'applied' AND "
                                            "target_table = ? AND target_uid = ? AND at >= ? ORDER BY cause",
                                            (table, uid, since))]
    return sorted(set(causes))


def _journal_binding(root, scope: str, original: str) -> None:
    """L32b and L32e: the deletion of ``original`` is open in the journal of this store, its entry names the
    deletion identifier that stands in the store now (the identifier this deletion, or the run continuing it,
    wrote), and it has not recorded this scope as done."""
    from open_intelligence.acquisition.deletion import pending
    entries = [e for e in pending(root) if e.get("sha256") == original]
    if not entries:
        raise ErasureRefused("no deletion of this original is open in the journal; nothing is erased for it")
    try:
        identifier = deletion_identity(root)[0]
    except Exception as error:  # noqa: BLE001 - a missing or invalid identifier refuses, whatever the reason
        raise ErasureRefused(f"the deletion identifier cannot be read ({error})") from None
    if not any(e.get("identifier") == identifier for e in entries):
        raise ErasureRefused("the deletion of this original did not write the deletion identifier that stands in "
                             "the store; nothing is erased for it")
    if all(f"scope {scope}" in e.get("steps", []) for e in entries if e.get("identifier") == identifier):
        raise ErasureRefused("the deletion of this original has finished this scope; nothing is erased again")


def _rests_on(db, kind: str, target: int, original: str) -> bool:
    if kind == "text_version":
        row = db.execute("SELECT original_sha256 FROM text_versions WHERE id = ?", (target,)).fetchone()
        return bool(row) and row[0] == original
    if kind == "history_ref":
        row = db.execute("SELECT inputs FROM history_refs WHERE id = ?", (target,)).fetchone()
        return bool(row) and any(i.get("sha256") == original for i in json.loads(row[0]))
    return False


@contextmanager
def erasing(db, *, root, scope: str, kind: str, target: int, reason: str, actor: str, at: str,
            original: str | None = None):
    """Open the erasure of one deletion on this connection, inside its write transaction: insert the block of
    mode ``deleted`` that is its cause, derive the deleted wordings from the store and yield the context. With
    ``original`` (the SHA-256 of a deleted original) it belongs to that deletion's journal entry (L32b, L32e);
    without, it is a deletion of a knowledge object by a person. Closed, and its wordings dropped, when the
    block ends, before the transaction commits (L32d, L32g)."""
    registry = _REGISTRIES.get(id(db))
    if registry is None or registry.db is not db:
        raise ErasureRefused("this connection cannot erase (no erasure function is registered on it)")
    if registry.context is not None:                                               # L32f
        raise ErasureRefused("an erasure is already running on this connection")
    if not holds_deletion_lock(root, exclusive=True):                              # L32a
        raise ErasureRefused("an erasure runs only while this thread holds the exclusive deletion lock of this store")
    if not db.in_transaction:                                                      # L32d
        raise ErasureRefused("an erasure runs only inside a write transaction")
    if original is not None:
        if not _rests_on(db, kind, target, original):
            raise ErasureRefused(f"{kind} {target} does not rest on the deleted original")
        _journal_binding(root, scope, original)                                    # L32b, L32e
    cursor = db.execute("INSERT INTO blocks (target_kind, target_id, mode, reason, at, actor) "
                        "VALUES (?, ?, 'deleted', ?, ?, ?)", (kind, target, reason, at, actor))
    cause = db.execute("SELECT uid FROM blocks WHERE rowid = ?", (cursor.lastrowid,)).fetchone()[0]
    context = Context(cause, patterns(deleted_wordings(db, kind, target)))         # L32c
    registry.context = context
    try:
        yield context
    finally:
        registry.context = None
        context.close()                                                            # L32g


# -- what ``knowledge verify`` checks --------------------------------------------------------------------------

def _rule_now(db, table: str, uid: str, column: str):
    """The hash a hash cell must hold by its table's rule, computed from the row as it stands (for a passage's
    context from the stored title, section, table head and its neighbours' stored text hashes)."""
    if table == "article_versions":
        return hash_rules.article_version(db.execute("SELECT body FROM article_versions WHERE uid = ?",
                                                     (uid,)).fetchone()[0])
    if table == "collection_versions":
        title, parts, kind = db.execute("SELECT v.title, v.parts, c.kind FROM collection_versions v JOIN collections c "
                                        "ON c.id = v.collection WHERE v.uid = ?", (uid,)).fetchone()
        return hash_rules.collection_version(kind, title, json.loads(parts))
    row = _rows(db, "SELECT version, kind, label, text, section, table_head, neighbours FROM passages WHERE uid = ?",
                (uid,))[0]
    if column == "text_sha256":
        return hash_rules.passage_text(row["kind"], row["label"], row["text"])
    hashes = dict(db.execute("SELECT position, text_sha256 FROM passages WHERE version = ?", (row["version"],)))
    has_title = db.execute("SELECT 1 FROM passages WHERE version = ? AND kind = 'title'", (row["version"],)).fetchone()
    title = db.execute("SELECT title FROM article_versions WHERE id = ?", (row["version"],)).fetchone()[0] \
        if has_title else None
    return hash_rules.passage_context(title, row["kind"], row["section"], row["table_head"],
                                      [hashes[n] for n in json.loads(row["neighbours"]) if n in hashes])


def check(db) -> list[str]:
    """What ``knowledge verify`` reports about the erasure records (ADR-080 section 2, amendment E-2): a trigger
    of the erasure schema that is missing or changed; foreign keys off on this connection; a row in the guard
    table; an open record outside a running erasure; a record whose cause is not a deletion; a hash cell whose
    value is not the ``after`` of its last record; an erased row whose hash does not follow its table's rule."""
    problems = []
    stored = dict(db.execute("SELECT name, sql FROM sqlite_master WHERE type = 'trigger'").fetchall())
    for name, sql in triggers(db).items():
        if name not in stored:
            problems.append(f"trigger {name} is missing")
        elif stored[name] != sql:
            problems.append(f"trigger {name} is changed")
    if db.execute("PRAGMA foreign_keys").fetchone()[0] != 1:
        problems.append("foreign keys are off on this connection")
    if db.execute("SELECT count(*) FROM erasure_guard").fetchone()[0]:
        problems.append("the guard table of the erasure records holds a row")
    registry = _REGISTRIES.get(id(db))
    if registry is None or registry.context is None:
        for table, uid, column in db.execute("SELECT target_table, target_uid, target_column FROM erasures "
                                             "WHERE state = 'open'"):
            problems.append(f"open erasure record for {table} {uid} {column}")
    for cause, in db.execute("SELECT DISTINCT e.cause FROM erasures e LEFT JOIN blocks b ON b.uid = e.cause "
                             "WHERE b.mode IS NOT 'deleted'"):
        problems.append(f"erasure records whose cause {cause} is not a deletion")
    for table, columns in HASHES.items():
        for column in columns:
            last = {}
            for uid, after in db.execute(
                    "SELECT target_uid, after FROM erasures WHERE state = 'applied' AND target_table = ? AND "
                    "target_column = ? ORDER BY at, rowid", (table, column)):
                last[uid] = after
            for uid, after in last.items():
                row = db.execute(f"SELECT {column} FROM {table} WHERE uid = ?", (uid,)).fetchone()
                if row is None:
                    problems.append(f"{table} {uid}: the erased row is missing")
                    continue
                if row[0] != after:
                    problems.append(f"{table} {uid}: {column} is not the hash its last erasure recorded")
                if _rule_now(db, table, uid, column) != row[0]:
                    problems.append(f"{table} {uid}: {column} does not follow the table's hash rule")
    erased_rows = db.execute("SELECT DISTINCT target_table, target_uid FROM erasures WHERE state = 'applied' AND "
                             "target_table IN ('article_versions', 'collection_versions')").fetchall()
    for table, uid in erased_rows:          # a version whose title alone was erased still follows its rule
        row = db.execute(f"SELECT sha256 FROM {table} WHERE uid = ?", (uid,)).fetchone()
        if row and _rule_now(db, table, uid, "sha256") != row[0]:
            problems.append(f"{table} {uid}: sha256 does not follow the table's hash rule")
    erased_passages = db.execute("SELECT DISTINCT target_uid FROM erasures WHERE state = 'applied' AND "
                                 "target_table = 'passages' AND target_column = 'text'").fetchall()
    for uid, in erased_passages:
        row = db.execute("SELECT text_sha256 FROM passages WHERE uid = ?", (uid,)).fetchone()
        if row and _rule_now(db, "passages", uid, "text_sha256") != row[0]:
            problems.append(f"passages {uid}: text_sha256 does not follow the table's hash rule")
    return sorted(set(problems))
