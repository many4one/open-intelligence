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
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import unicodedata
import uuid

from open_intelligence.data import content_contract as contract
from open_intelligence.data import protection, sqlite_busy
from open_intelligence.data.scope import deletion_identity, holds_deletion_lock
from open_intelligence.documents import source_text
from open_intelligence.documents.quote_match import Matcher, case_key
from open_intelligence.knowledge import hash_rules

DELETED = "[gelöscht]"
MIN_REUSE_CHARS = 20
# The marks of wordings and the core of a wording (#207, Paket 2b): a wording of at least ``MIN_REUSE_CHARS``
# characters is also repeated where its core stands, the wording without the quotation marks and sentence
# punctuation at its two ends (``Frau X schuldet … Euro.`` in ``…, Frau X schuldet … Euro, sagt er``), if that core
# has at least ``MARK_CHARS`` characters. Only quotation marks and sentence punctuation are taken off, nothing
# inside the wording and no other sign (§ and % stay). The length is measured on the whole wording, as before, so
# no wording protected before drops out; the whole wording is compared as before as well.
MARK_CHARS = 16
EDGE = ".,;:!?…\"'„“”‚‘’»«›‹"


def wording_core(wording: str) -> str:
    """The wording without quotation marks, sentence punctuation and white space at its two ends."""
    return wording.strip(EDGE + " \t\n\r\f\v")


def repeats(wording: str, text: str) -> bool:
    """Whether ``text`` repeats ``wording`` (both compared as they are given: callers pass both normalized the same
    way): the whole wording, or its core (``wording_core``), from ``MIN_REUSE_CHARS`` on."""
    if len(wording) < MIN_REUSE_CHARS:
        return False
    if wording in text:
        return True
    core = wording_core(wording)
    return len(core) >= MARK_CHARS and core in text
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


# Erasure records of fields of files (the proofs of model runs, E-2): records of the database, bound to an order.
FILES = ("model-run-proof", "model-run-proof-v1")
FILES_SQL = "('model-run-proof', 'model-run-proof-v1')"
# The order a record of a file belongs to: planned, of the record's cause and run, naming the record's field with
# its commitment (v2) or new digest (v1), and the file on disk already holding the order's new bytes.
_FILE_RECORD = ("SELECT 1 FROM erasure_orders o WHERE o.uid = {r}.erasure_order AND o.state = 'planned' "
                "AND o.cause = {r}.cause AND o.run = {r}.target_uid "
                "AND o.kind = (CASE {r}.target_table WHEN 'model-run-proof' THEN 'v2' ELSE 'v1' END) "
                "AND json_extract(o.fields, '$.\"' || {r}.target_column || '\"') IS {r}.expected "
                "AND {r}.before IS (CASE o.kind WHEN 'v2' THEN o.core_sha256 ELSE o.old_sha256 END) "
                "AND {r}.after IS (CASE o.kind WHEN 'v2' THEN o.core_sha256 ELSE o.new_sha256 END)")
# Only in triggers of INSERT and of the orders: SQLite resolves a function when it compiles a trigger, and the
# update triggers of ``erasures`` are compiled into every update of a protected row.
_FILE_HOLDS = " AND oi_erasure_file(o.kind, o.run, o.new_sha256) IS 1"
# The last completed order of a run (the one no completed order names as predecessor).
_LAST_DONE = ("SELECT o.uid FROM erasure_orders o WHERE o.run = NEW.run AND o.state = 'done' AND NOT EXISTS "
              "(SELECT 1 FROM erasure_orders s WHERE s.predecessor = o.uid AND s.state = 'done')")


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
        "guard INTEGER REFERENCES erasure_guard(id) DEFERRABLE INITIALLY DEFERRED, erasure_order TEXT, "
        "CHECK ((state = 'open') = (guard IS NOT NULL)), CHECK (state = 'applied' OR expected IS NOT NULL), "
        f"CHECK (state = 'open' OR (expected IS NULL) = (target_table NOT IN {FILES_SQL})), "
        f"CHECK ((erasure_order IS NOT NULL) = (target_table IN {FILES_SQL})))",
        "CREATE TABLE erasure_orders (uid TEXT PRIMARY KEY, cause TEXT NOT NULL, run TEXT NOT NULL, "
        "kind TEXT NOT NULL CHECK (kind IN ('v2', 'v1')), core_sha256 TEXT, fields TEXT NOT NULL, "
        "old_sha256 TEXT NOT NULL, new_sha256 TEXT NOT NULL, predecessor TEXT, intermediate TEXT NOT NULL, "
        "identity TEXT, state TEXT NOT NULL CHECK (state IN ('planned', 'done', 'abandoned')), at TEXT NOT NULL, "
        "CHECK ((kind = 'v2') = (core_sha256 IS NOT NULL)), CHECK ((kind = 'v1') = (identity IS NOT NULL)))",
        "CREATE UNIQUE INDEX erasure_orders_one_planned ON erasure_orders (run) WHERE state = 'planned'",
        "CREATE UNIQUE INDEX erasure_orders_one_successor ON erasure_orders (predecessor) "
        "WHERE state != 'abandoned' AND predecessor IS NOT NULL",
        "CREATE UNIQUE INDEX erasure_orders_one_first ON erasure_orders (run) "
        "WHERE state != 'abandoned' AND predecessor IS NULL",
        "CREATE UNIQUE INDEX erasures_one_open ON erasures (target_table, target_uid, target_column) "
        "WHERE state = 'open'",
        "CREATE INDEX erasures_target ON erasures (target_table, target_uid)",
        "CREATE TRIGGER erasure_guard_empty BEFORE INSERT ON erasure_guard "
        "BEGIN SELECT RAISE(ABORT, 'erasure guard: never filled'); END",
        f"CREATE TRIGGER erasures_admitted BEFORE INSERT ON erasures "
        f"WHEN NEW.state IS NOT 'open' OR NEW.guard IS NOT 0 OR NEW.expected IS NULL "
        f"OR (SELECT mode FROM blocks WHERE uid = NEW.cause) IS NOT 'deleted' "
        f"OR CASE WHEN NEW.target_table IN {FILES_SQL} THEN NOT EXISTS ({_FILE_RECORD.format(r='NEW')}{_FILE_HOLDS}) "
        f"ELSE NEW.erasure_order IS NOT NULL OR {cell} NOT IN ({known}) "
        f"OR (CASE {cell} {current} END) IS NEW.expected "
        f"OR (CASE WHEN {cell} IN ({hashed}) THEN NEW.before IS NOT (CASE {cell} {current} END) "
        f"OR NEW.after IS NOT NEW.expected ELSE NEW.before IS NOT NULL OR NEW.after IS NOT NULL END) "
        f"OR oi_erasure_value(NEW.cause, NEW.target_table, NEW.target_uid, NEW.target_column, "
        f"(CASE {cell} {current} END), NEW.expected) IS NOT 1 END "
        f"BEGIN SELECT RAISE(ABORT, 'erasure record: only for the running erasure of its cause, with the derived "
        f"value'); END",
        "CREATE TRIGGER erasures_never_replaced BEFORE INSERT ON erasures "
        "WHEN EXISTS (SELECT 1 FROM erasures WHERE uid = NEW.uid) "
        "BEGIN SELECT RAISE(ABORT, 'erasure record: never replaced'); END",
        "CREATE TRIGGER erasures_kept BEFORE DELETE ON erasures BEGIN SELECT RAISE(ABORT, 'erasure record: kept'); END",
        f"CREATE TRIGGER erasures_fixed BEFORE UPDATE ON erasures "
        f"WHEN NOT (OLD.state = 'open' AND NEW.state = 'applied' AND NEW.guard IS NULL "
        f"AND NEW.uid = OLD.uid AND NEW.cause = OLD.cause AND NEW.target_table = OLD.target_table "
        f"AND NEW.target_uid = OLD.target_uid AND NEW.target_column = OLD.target_column "
        f"AND NEW.before IS OLD.before AND NEW.after IS OLD.after AND NEW.at = OLD.at "
        f"AND NEW.erasure_order IS OLD.erasure_order "
        f"AND CASE WHEN OLD.target_table IN {FILES_SQL} THEN NEW.expected IS OLD.expected "
        f"AND EXISTS ({_FILE_RECORD.format(r='OLD')}) "
        f"ELSE NEW.expected IS NULL AND CASE OLD.target_table || '.' || OLD.target_column {holds} ELSE 0 END END) "
        f"BEGIN SELECT RAISE(ABORT, 'erasure record: changes only from open to applied, with the cell erased'); END",
        # the orders of erasures of files (E-2 of ADR-080): a chain per run, bound to the running erasure
        f"CREATE TRIGGER erasure_orders_admitted BEFORE INSERT ON erasure_orders "
        f"WHEN NEW.state IS NOT 'planned' OR (SELECT mode FROM blocks WHERE uid = NEW.cause) IS NOT 'deleted' "
        f"OR NEW.predecessor IS NOT ({_LAST_DONE}) "
        f"OR (NEW.predecessor IS NOT NULL AND NEW.old_sha256 IS NOT "
        f"(SELECT new_sha256 FROM erasure_orders WHERE uid = NEW.predecessor)) "
        f"OR oi_erasure_order(NEW.cause, NEW.run, NEW.kind, NEW.old_sha256, NEW.new_sha256, NEW.fields) IS NOT 1 "
        f"BEGIN SELECT RAISE(ABORT, 'erasure order: only for the running erasure of its cause, after the last "
        f"order of its run'); END",
        "CREATE TRIGGER erasure_orders_never_replaced BEFORE INSERT ON erasure_orders "
        "WHEN EXISTS (SELECT 1 FROM erasure_orders WHERE uid = NEW.uid) "
        "BEGIN SELECT RAISE(ABORT, 'erasure order: never replaced'); END",
        "CREATE TRIGGER erasure_orders_kept BEFORE DELETE ON erasure_orders "
        "BEGIN SELECT RAISE(ABORT, 'erasure order: kept'); END",
        "CREATE TRIGGER erasure_orders_fixed BEFORE UPDATE ON erasure_orders "
        "WHEN NOT (NEW.uid = OLD.uid AND NEW.cause = OLD.cause AND NEW.run = OLD.run AND NEW.kind = OLD.kind "
        "AND NEW.core_sha256 IS OLD.core_sha256 AND NEW.fields = OLD.fields AND NEW.old_sha256 = OLD.old_sha256 "
        "AND NEW.new_sha256 = OLD.new_sha256 AND NEW.predecessor IS OLD.predecessor "
        "AND NEW.intermediate = OLD.intermediate AND NEW.identity IS OLD.identity AND NEW.at = OLD.at "
        "AND OLD.state = 'planned' AND ((NEW.state = 'done' AND (SELECT count(*) FROM erasures WHERE "
        "erasure_order = OLD.uid AND state = 'applied') = (SELECT count(*) FROM json_each(OLD.fields)) "
        "AND oi_erasure_file(OLD.kind, OLD.run, OLD.new_sha256) IS 1) "
        "OR (NEW.state = 'abandoned' AND (oi_erasure_file(OLD.kind, OLD.run, OLD.old_sha256) IS 1 "
        "OR oi_erasure_file(OLD.kind, OLD.run, 'damaged') IS 1)))) "
        "BEGIN SELECT RAISE(ABORT, 'erasure order: changes only from planned to done (every field recorded) or to "
        "abandoned (the file unchanged or damaged)'); END",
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
    """Schema version 13 to 14 (K2): the erasure records and their triggers (``make_triggers``), and the version
    14. The step can run again; it sets the version back to 14, and the later steps follow at the next opening
    (the tests of those steps rely on that)."""
    make_triggers(db)
    db.execute("PRAGMA user_version = 14")


def make_triggers(db) -> None:
    """The erasure records and their triggers as ``schema`` makes them for this database, without touching the
    schema version (#207 Paket 12). The triggers that kept a collection table and a guarded table before are
    replaced by these (stricter, but erasable); it can run again."""
    names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type IN ('table', 'trigger', 'index')")}
    # every trigger of the schema is made again as it must be (the collection tables' own ``_fixed`` too)
    for name in sorted(set(triggers(db)) | {f"{t}_fixed" for t in PROTECTED}):
        if name in names:
            db.execute(f"DROP TRIGGER {name}")
    names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type IN ('table', 'trigger', 'index')")}
    for statement in schema(db):
        name = re.match(r"CREATE (?:UNIQUE )?(?:TABLE|INDEX|TRIGGER) (\w+)", statement).group(1)
        if name not in names:
            db.execute(statement)


# What a page does not show of Markdown (#207, Paket 2c; owner decision of 17.12.2026): the address of a link or
# an image beside its text (an address without brackets or line breaks, so a text of many unclosed links is read in
# one pass; a link whose address holds a bracket counts as written, address included), the mark of a claim,
# share or source beside its shown text (``[[A7|shown text]]``), a backslash before a character it escapes,
# emphasis, strike-through and code marks. An underscore counts as a mark only at the edge of a word, as Markdown
# reads it ("snake_case" keeps its own).
_LINK = re.compile(r"!?\[([^\[\]]*)\]\([^()\n]*\)")
_REFERENCE_LINK = re.compile(r"\[([^\[\]]+)\]\[[^\[\]]*\]")
_SHOWN_MARK = re.compile(r"\[\[[^\[\]|]*\|([^\[\]]*)\]\]")
_ESCAPE = re.compile(r"\\([\\`*_{}\[\]()#+\-.!~|>])")
_MARKUP = re.compile(r"\*+|~~|`+|(?<!\w)_+|(?<!_)_+(?!\w)")   # a run of underscores is tried once


def visible_text(text: str, *, addresses: bool = False) -> str:
    """``text`` as a page shows it, for comparing wordings: links and images by their text, marks with a shown
    text by that text, escapes resolved, emphasis, strike-through and code marks left out, Unicode in its composed
    form (NFC: a decomposed umlaut is the umlaut). Invisible characters and compatibility forms stay as they are
    (owner decision of 17.12.2026). ``addresses``: links and marks are kept as written (the address of a link goes
    out with an export, so a wording in it counts too: ``text_norm``)."""
    text = unicodedata.normalize("NFC", text or "")    # first, so a mark sees a letter as one character
    if not addresses:
        text = _LINK.sub(r"\1", text)
        text = _REFERENCE_LINK.sub(r"\1", text)
        text = _SHOWN_MARK.sub(r"\1", text)
    text = _ESCAPE.sub(r"\1", text)
    return unicodedata.normalize("NFC", _MARKUP.sub("", text))


# Between the two forms of a text (``text_norm``): a character no normalized wording holds, so no wording is found
# across the two.
_FORMS_APART = "\x00"


def _collapsed(text: str) -> str:
    return " ".join(text.replace(_FORMS_APART, " ").split()).casefold()


def wording_norm(text: str) -> str:
    """A hidden or shared wording as it is compared and marked (``articles._norm``): as the page shows it
    (``visible_text``), white space collapsed, case folded."""
    return _collapsed(visible_text(text))


def text_norm(text: str) -> str:
    """A text that is asked whether it repeats a wording (an article, a passage, a claim that is cited, a comment):
    as the page shows it and, where it differs, also with its links and marks as written, the two forms kept
    apart (``_FORMS_APART``). A wording counts as repeated if either form holds it, so nothing that was found
    before Paket 2c is overlooked now (a wording in the address of a link goes out with the export)."""
    shown, written = wording_norm(text), _collapsed(visible_text(text, addresses=True))
    return shown if shown == written else f"{shown} {_FORMS_APART} {written}"


# -- the deletion of a wording written with markup (#207, Paket 2c, part 2) -------------------------------------
#
# The deletion erases a wording also where a stored text shows it with markup (``**Frau** X …``, a link, a mark with
# a shown text, an escape, a decomposed umlaut): the text is read as the page shows it (``wording_norm``), each of
# its characters keeping the place it came from, the wording is found there, and the place it came from is erased.
# What lies around the wording (an opening ``**`` before it, the address of a link after its text) stays.

def _keep(chars: list, pattern: re.Pattern, group: int | None) -> list:
    """``chars`` (character, start, end) with every match of ``pattern`` replaced by its ``group`` (None: by nothing)."""
    text = "".join(c for c, _, _ in chars)
    out, last = [], 0
    for found in pattern.finditer(text):
        out += chars[last:found.start()]
        if group is not None:
            out += chars[found.start(group):found.end(group)]
        last = found.end()
    return out + chars[last:]


_CLUSTER = 32     # the longest run of characters composed together here; a longer one is erased whole


def _composed(chars: list) -> list:
    """``chars`` in Unicode NFC, each composed character keeping the places of the characters it was made of: a
    character joins the run before it when NFC composes it with that run, else it begins a new run."""
    out, run, normal = [], [], ""

    def close():
        if run:
            start, end = run[0][1], run[-1][2]
            out.extend((c, start, end) for c in normal)
    for item in chars:
        if run and len(run) < _CLUSTER:
            joined = unicodedata.normalize("NFC", normal + item[0])
            if joined != normal + item[0]:
                run.append(item)
                normal = joined
                continue
        close()
        run, normal = [item], unicodedata.normalize("NFC", item[0])
    close()
    return out


def mapped_norm(text: str, *, fold=str.casefold) -> tuple[str, list[tuple[int, int]]]:
    """``text`` as ``wording_norm`` gives it (``fold``: how a character's case is folded) and, for each of its
    characters, the place (start, end) in ``text`` it comes from."""
    chars = _composed([(c, i, i + 1) for i, c in enumerate(text or "")])
    for pattern in (_LINK, _REFERENCE_LINK, _SHOWN_MARK):
        chars = _keep(chars, pattern, 1)
    chars = _keep(chars, _ESCAPE, 1)
    chars = _composed(_keep(chars, _MARKUP, None))
    collapsed, space = [], None
    for c, start, end in chars:
        if c == _FORMS_APART or c.isspace():
            space = space or (" ", start, end)
            continue
        if space and collapsed:
            collapsed.append(space)
        space = None
        collapsed.extend((f, start, end) for f in fold(c))
    return "".join(c for c, _, _ in collapsed), [(start, end) for _, start, end in collapsed]


def erasure_norm(text: str) -> str:
    """A text as the deletion compares it as the page shows it: ``visible_text``, white space collapsed, and letter
    case as ``re.IGNORECASE`` takes it (``quote_match.case_key``: ß stays ß, never ss, as for the wording as written)."""
    return "".join(case_key(c) for c in " ".join(visible_text(text).replace(_FORMS_APART, " ").split()))


def _case_keys(char: str) -> str:
    return case_key(char)


class ShownWordings:
    """The deleted wordings as a page shows them, for the deletion (``patterns``): ``sub`` erases each place of a
    stored text that shows one of them (the whole normalized wording, or its core from ``MARK_CHARS`` on) with
    whatever markup, as ``Matcher.sub`` does for the wording as written. Where the place cannot be traced back to
    the stored text, the whole value is erased: nothing of the wording stays."""

    def __init__(self, wordings):
        needles = set()
        for wording in wordings:
            normalized = erasure_norm(wording)
            if len(normalized) >= MIN_REUSE_CHARS:
                needles.add(normalized)
                core = wording_core(normalized)
                if core != normalized and len(core) >= MARK_CHARS:
                    needles.add(core)
        self.needles = sorted(needles, key=len, reverse=True)

    def __bool__(self) -> bool:
        return bool(self.needles)

    def sub(self, replacement: str, text: str) -> str:
        if not self.needles or not text:
            return text
        compared = erasure_norm(text)           # the quick look first: most stored texts hold none of them
        if not any(needle in compared for needle in self.needles):
            return text
        normalized, places = mapped_norm(text, fold=_case_keys)
        if normalized != compared:
            return replacement
        spans = []
        for needle in self.needles:
            at = normalized.find(needle)
            while at >= 0:
                spans.append((places[at][0], places[at + len(needle) - 1][1]))
                at = normalized.find(needle, at + 1)
        if not spans:
            return text
        merged = []
        for start, end in sorted(spans):
            if merged and start <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
            else:
                merged.append((start, end))
        pieces, last = [], 0
        for start, end in merged:
            pieces += [text[last:start], replacement]
            last = end
        return "".join(pieces) + text[last:]


# -- the deleted wordings and how a value is erased -------------------------------------------------------

def patterns(wordings) -> list:
    """The patterns a deletion erases: each wording of at least ``MIN_REUSE_CHARS`` characters (white space
    collapsed), with white space and line-end hyphens tolerated, in any case (as before K2). A wording has no
    upper length here: whatever was stored is erased. Each is a matcher of ``source_text.quote_pattern`` with
    the case rule of ``re.IGNORECASE`` (K3a: the same places as the regular expression used before)."""
    out = []
    for wording in sorted({" ".join((w or "").split()) for w in wordings}):
        if len(wording) >= MIN_REUSE_CHARS:
            out.append(source_text.quote_pattern(wording, ignorecase=True))
            core = wording_core(wording)
            if core != wording and len(core) >= MARK_CHARS:     # its core as well (#207, Paket 2b)
                out.append(source_text.quote_pattern(core, ignorecase=True))
    shown = ShownWordings(wordings)       # and as a page shows it, with whatever markup (#207, Paket 2c)
    return out + ([shown] if shown else [])


def erase_text(found: list[Matcher], value: str) -> str:
    for pattern in found:
        value = pattern.sub(DELETED, value)
    return value


def erase_keys(found: list[Matcher], mapping: dict) -> dict:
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


def erase_value(found: list[Matcher], value):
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

    def __init__(self, db: sqlite3.Connection, directory=None):
        self.db = db
        self.directory = directory               # the scope's directory: where the proofs of its runs are
        self.context: Context | None = None
        db.create_function("oi_erasure_value", 6, self.value, deterministic=False)
        db.create_function("oi_erasure_order", 6, self.order, deterministic=False)
        db.create_function("oi_erasure_file", 3, self.file, deterministic=False)

    def order(self, cause, run, kind, old, new, fields) -> int:
        """1 if the running erasure of ``cause`` planned exactly this order (L32 as for records)."""
        context = self.context
        if context is None or not context.open or cause != context.cause or not self.db.in_transaction:
            return 0
        return 1 if context.orders.get((run, kind)) == (old, new, fields) else 0

    def file(self, kind, run, sha256) -> int:
        """1 if the file an order of ``kind`` changes (v2: the texts, v1: the core) holds bytes with this SHA-256
        now; with ``'damaged'``: if it is gone (v2) or holds the fixed bytes of a damaged v1 core."""
        if self.directory is None or not isinstance(run, str) or not _RUN.fullmatch(run):
            return 0
        path = proof_file(self.directory, kind, run)
        if sha256 == "damaged":
            if kind == "v2":
                return 0 if os.path.lexists(path) else 1
            return 1 if _sha_of(path) == hashlib.sha256(damaged_v1(run)).hexdigest() else 0
        return 1 if _sha_of(path) == sha256 else 0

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


def register(db: sqlite3.Connection, directory=None) -> Registry:
    """Register the functions on this write connection (once); ``directory``: the scope's directory.
    ``unregister`` when the connection closes."""
    registry = _REGISTRIES.get(id(db))
    if registry is None or registry.db is not db:
        registry = _REGISTRIES[id(db)] = Registry(db, directory)
    return registry


def unregister(db: sqlite3.Connection) -> None:
    registry = _REGISTRIES.pop(id(db), None)
    if registry is not None:
        registry.context = None


class Context:
    """One running erasure on one connection: its cause, the patterns of its wordings (in memory only) and the
    cells it plans to change. Closed when the transaction ends; then it answers nothing."""

    def __init__(self, cause: str, found: list[Matcher]):
        self.cause = cause
        self._found = found
        self.plan: dict[tuple[str, str, str], tuple] = {}
        self.orders: dict[tuple[str, str], tuple] = {}         # (run, kind) -> (old, new, fields) planned here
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
        self.orders = {}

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
                if count:      # only records (never raises): this deletion changed another database (4.11)
                    sqlite_busy.changed(erasure=True)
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


# -- the proofs of model runs (E-1 and E-2; #192 6.3 to 6.5 with supplement A) ------------------------------------
#
# A field of a proof that holds deleted wording is erased **whole**: its text becomes ``DELETED`` and its random
# value is removed (v2), or every text of a v1 core becomes ``DELETED`` (v1, which is no proof afterwards). So the
# new bytes follow from the file and the order alone, deterministically, without the deleted wording: a lost
# intermediate file is derived again after the commit (A3), when the wording is no longer in the store. Which
# file and which fields a deletion touches is decided in the erasure context, from its wordings.

_RUN = re.compile(r"[0-9a-f]{32}")
_HEX = re.compile(r"[0-9a-f]{32}|[0-9a-f]{64}")


def runs_directory(directory) -> Path:
    return Path(directory) / protection.RUNS


def proof_file(directory, kind: str, run: str) -> Path:
    """The file an order of ``kind`` changes: the texts of a v2 proof, the core of a v1 proof."""
    runs = runs_directory(directory)
    return runs / (f"{run}{protection.TEXTS}" if kind == "v2" else f"{run}.json")


def _sha_of(path) -> str | None:
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    except OSError:
        return None
    with os.fdopen(fd, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def _dump(value) -> bytes:
    return (json.dumps(value, indent=1, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")


def erased_texts(texts: bytes, fields) -> bytes:
    """The texts of a v2 proof with these fields erased whole (deterministic)."""
    record = json.loads(texts.decode("utf-8"))
    for field in fields:
        record["fields"][field] = {"text": DELETED, "zufall": None}
    return _dump(record)


def erased_v1(core: bytes, order: str | None) -> bytes:
    """A v1 core erased under ``order`` (deterministic): every text but identifiers and digests is ``DELETED``,
    the format says it was erased and names the order. It is no proof any more."""
    def inside(value, key=None):
        if isinstance(value, dict):
            return {k: inside(v, k) for k, v in value.items()}
        if isinstance(value, list):
            return [inside(v) for v in value]
        if isinstance(value, str) and key not in ("run", "scope") and not _HEX.fullmatch(value):
            return DELETED
        return value
    record = inside(json.loads(core.decode("utf-8")))
    return _dump({**record, "format": protection.RUN_FORMAT_V1_ERASED, "auftrag": order})


def damaged_v1(run: str) -> bytes:
    """What a damaged v1 core is overwritten with when its erasure cannot be finished from its order."""
    return _dump({"format": protection.RUN_FORMAT_V1_ERASED, "run": run, "inhalt": "nicht wiederherstellbar"})


def _write_new(path: Path, data: bytes) -> None:
    """Create ``path`` exclusively with ``data``; synchronise it and its directory."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    _sync(path.parent)


def _sync(directory) -> None:
    fd = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _last_done(db, run: str):
    rows = _rows(db, "SELECT o.uid, o.new_sha256 FROM erasure_orders o WHERE o.run = ? AND o.state = 'done' AND NOT "
                     "EXISTS (SELECT 1 FROM erasure_orders s WHERE s.predecessor = o.uid AND s.state = 'done')", (run,))
    return rows[0] if rows else None


def _plan_run_proofs(context, db, directory, at: str) -> list[str]:
    """Steps 1 and 2 of 6.4 and 6.5, inside the running erasure: for every proof of the scope whose texts (v2) or
    core (v1) hold one of the deleted wordings, the erased bytes are written as an intermediate file (synchronised
    with its directory) and the order is inserted in this transaction, bound to the running erasure. Returns the
    uids of the orders."""
    runs = runs_directory(directory)
    if not runs.is_dir():
        return []
    made = []
    for path in sorted(runs.glob("*.json")):
        run = path.name.split(".", 1)[0]
        if not _RUN.fullmatch(run) or path.name not in (f"{run}.json", f"{run}{protection.TEXTS}") \
                or path.is_symlink() or not path.is_file():
            continue
        if db.execute("SELECT 1 FROM erasure_orders WHERE run = ? AND state = 'planned'", (run,)).fetchone():
            raise ErasureRefused(f"an erasure of the proof of run {run} is not finished; it is finished first")
        data = path.read_bytes()
        try:
            record = json.loads(data.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            continue                      # no proof and no texts; a damaged file is the deletion's other steps'
        last = _last_done(db, run)
        uid = str(uuid.uuid4())
        if path.name.endswith(protection.TEXTS):
            core_path = runs / f"{run}.json"
            if not core_path.is_file():
                continue                  # texts without a core are no proof; ``complete_run_proofs`` removes them
            try:
                core = json.loads(core_path.read_bytes().decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                continue
            if not isinstance(core, dict) or core.get("format") != protection.RUN_FORMAT:
                continue
            commitments = {protection._get(core, p)["feld"]: protection._get(core, p)["festlegung"]
                           for p in protection._free_paths(core) if protection._get(core, p) is not None}
            hit = sorted(f for f, entry in record.get("fields", {}).items()
                         if isinstance(entry, dict) and isinstance(entry.get("text"), str)
                         and context.erase(entry["text"]) != entry["text"] and f in commitments)
            if not hit:
                continue
            new = erased_texts(data, hit)
            fields = json.dumps({f: commitments[f] for f in hit}, sort_keys=True)
            kind, intermediate = "v2", f"{run}.texte.{uid}.neu"
            core_sha, identity = hashlib.sha256(core_path.read_bytes()).hexdigest(), None
        else:
            if not isinstance(record, dict) or record.get("format") not in (protection.RUN_FORMAT_V1,
                                                                            protection.RUN_FORMAT_V1_ERASED):
                continue
            text = data.decode("utf-8")
            if context.erase(text) == text:
                continue
            new = erased_v1(data, uid)
            fields = json.dumps({"core": hashlib.sha256(new).hexdigest()}, sort_keys=True)
            info = os.stat(path)
            identity = json.dumps({"device": info.st_dev, "inode": info.st_ino, "names": info.st_nlink,
                                   "size": info.st_size, "changed": info.st_mtime_ns}, sort_keys=True)
            kind, intermediate, core_sha = "v1", f"{run}{protection.V1_ERASED}{uid}", None
        old, new_sha = hashlib.sha256(data).hexdigest(), hashlib.sha256(new).hexdigest()
        if last is not None and last["new_sha256"] != old:
            raise ErasureRefused(f"the proof of run {run} was changed after its last erasure; it is not erased on "
                                 "top of that (knowledge verify reports it)")
        _write_new(runs / intermediate, new)                      # step 1 (A3: file and directory synchronised)
        context.orders[(run, kind)] = (old, new_sha, fields)
        db.execute("INSERT INTO erasure_orders (uid, cause, run, kind, core_sha256, fields, old_sha256, new_sha256, "
                   "predecessor, intermediate, identity, state, at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, "
                   "'planned', ?)", (uid, context.cause, run, kind, core_sha, fields, old, new_sha,
                                     last["uid"] if last else None, intermediate, identity, at))
        made.append(uid)
    return made


def _replace_in_place(path: Path, data: bytes) -> None:
    """Overwrite a v1 core where it is (same inode, all names kept): truncate, write, synchronise."""
    fd = os.open(path, os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        os.ftruncate(fd, 0)
        view = memoryview(data)
        while view:
            view = view[os.write(fd, view):]
        os.fsync(fd)
    finally:
        os.close(fd)


def complete_run_proofs(db, directory, at: str) -> list[str]:
    """Steps 3 to 5 of 6.4 and 6.5 for every planned order, and the states of an interrupted erasure (the tables
    of 6.4 and 6.5 with A3 and A4). Only under the exclusive deletion lock. Returns what was found damaged.
    Afterwards: texts without a core and intermediate files without a planned order are removed, and every mark
    of a used proof holds the run's id only."""
    runs = runs_directory(directory)
    damaged = []
    for order in _rows(db, "SELECT * FROM erasure_orders WHERE state = 'planned' ORDER BY rowid"):
        run, kind = order["run"], order["kind"]
        path, inter = proof_file(directory, kind, run), runs / order["intermediate"]
        fields = json.loads(order["fields"])
        now = _sha_of(path)
        if now == order["old_sha256"] and kind == "v2":
            if _sha_of(inter) != order["new_sha256"]:                 # lost after the commit (A3): derive again
                inter.unlink(missing_ok=True)
                again = erased_texts(path.read_bytes(), sorted(fields))
                if hashlib.sha256(again).hexdigest() == order["new_sha256"]:
                    _write_new(inter, again)
            if _sha_of(inter) == order["new_sha256"]:
                os.replace(inter, path)                                # step 3
                _sync(runs)
                now = order["new_sha256"]
        elif kind == "v1" and now != order["new_sha256"]:
            info = os.stat(path) if path.is_file() else None
            saved = json.loads(order["identity"])
            same = info is not None and (info.st_dev, info.st_ino) == (saved["device"], saved["inode"])
            if _sha_of(inter) != order["new_sha256"] and now == order["old_sha256"]:      # A3/A4: derive again
                inter.unlink(missing_ok=True)
                again = erased_v1(path.read_bytes(), order["uid"])
                if hashlib.sha256(again).hexdigest() == order["new_sha256"]:
                    _write_new(inter, again)
            if same and _sha_of(inter) == order["new_sha256"]:
                _replace_in_place(path, inter.read_bytes())            # step 3: in place, also a half-written core
                now = _sha_of(path)
        if now == order["new_sha256"]:                                 # step 4
            db.execute("BEGIN IMMEDIATE")
            try:
                for field, expected in sorted(fields.items()):
                    db.execute("INSERT INTO erasures (uid, cause, target_table, target_uid, target_column, before, "
                               "after, expected, state, at, guard, erasure_order) VALUES (?, ?, ?, ?, ?, ?, ?, ?, "
                               "'open', ?, 0, ?)",
                               (str(uuid.uuid4()), order["cause"], FILES[0] if kind == "v2" else FILES[1], run,
                                field, order["core_sha256"] if kind == "v2" else order["old_sha256"],
                                order["core_sha256"] if kind == "v2" else order["new_sha256"], expected, at,
                                order["uid"]))
                db.execute("UPDATE erasures SET state = 'applied', guard = NULL WHERE erasure_order = ? AND "
                           "state = 'open'", (order["uid"],))
                db.execute("UPDATE erasure_orders SET state = 'done' WHERE uid = ?", (order["uid"],))
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise
            sqlite_busy.changed(erasure=True)      # only records (never raises): steps 3 and 4 are done (4.11)
            if inter.exists() or inter.is_symlink():                   # step 5
                inter.unlink()
            _sync(runs)
            continue
        # neither the old nor the new bytes, and nothing to finish from: damaged or manipulated (no record)
        damaged.append(f"the proof of run {run} is damaged; its erasure cannot be finished and it is no proof")
        if kind == "v2":
            path.unlink(missing_ok=True)
        elif path.is_file():
            _replace_in_place(path, damaged_v1(run))
        inter.unlink(missing_ok=True)
        _sync(runs)
        db.execute("BEGIN IMMEDIATE")
        try:
            db.execute("UPDATE erasure_orders SET state = 'abandoned' WHERE uid = ?", (order["uid"],))
            db.execute("COMMIT")
        except BaseException:
            db.execute("ROLLBACK")
            raise
        sqlite_busy.changed(erasure=True)          # only records (never raises): the damaged proof is gone (4.11)
    if runs.is_dir():
        planned = {r[0] for r in db.execute("SELECT intermediate FROM erasure_orders WHERE state = 'planned'")}
        for path in sorted(runs.iterdir()):
            name = path.name
            run = name.split(".", 1)[0]
            intermediate = (name.startswith(f"{run}.texte.") and name.endswith(".neu")) \
                or name.startswith(f"{run}{protection.V1_ERASED}")
            if intermediate and name not in planned and (path.is_file() or path.is_symlink()):
                path.unlink()                                          # never adopted (A4), no proof
        _sync(runs)
    return damaged


def _names_original(record, sha256: str) -> bool:
    return isinstance(record, dict) and isinstance(record.get("originals"), list) and sha256 in record["originals"]


def mark_deleted(runs: Path, run: str) -> bool:
    """The mark ``<run>.geloescht`` (D3): this run named an original that was deleted, so it is no proof, for good,
    also when the same original is imported again later (``read_run`` refuses every run with the mark). It holds the
    run's id and nothing else. Created exclusively and kept (file and directory synchronised); one that stands
    already is kept as it is. Returns whether it was made now."""
    path = runs / f"{run}{protection.DELETED_ORIGINAL}"
    made = True
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    except FileExistsError:
        made = False                  # its existence is the mark; whatever it holds, it stays
    else:
        with os.fdopen(fd, "wb") as handle:
            handle.write((json.dumps({"run": run}) + "\n").encode())
            handle.flush()
            os.fsync(handle.fileno())
    fd = os.open(runs, os.O_RDONLY)   # kept before the proof is erased (the erasure has its own steps)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    return made


def _cores(runs: Path):
    """Every core of a run in ``runs`` that can be read: (run, record), v1, erased v1 and v2 alike."""
    for path in sorted(runs.iterdir()):
        run = path.name.split(".", 1)[0]
        if path.name != f"{run}.json" or not _RUN.fullmatch(run) or path.is_symlink() or not path.is_file():
            continue
        try:
            record = json.loads(path.read_bytes().decode("utf-8"))
        except (OSError, ValueError, UnicodeDecodeError):
            continue
        if isinstance(record, dict):
            yield run, record


def clean_run_proofs(directory, sha256: str | None) -> list[str]:
    """What a deletion of the original ``sha256`` does to the proofs of model runs of a scope, without the
    knowledge layer (only under the exclusive deletion lock):

    - A run that processed the deleted original gets the mark ``<run>.geloescht`` first (``mark_deleted``): from
      then on it is no proof, for good, whatever stands beside it, also after the same original is imported again
      (review of 90a5263). Then its proof is erased **whole**: every text of a v2 proof becomes ``DELETED``
      without its random value, a v1 core is overwritten in place in the erased v1 format (same inode, every name
      kept). Its core of v2 stays as it was: digests and decisions only. No order and no record in a database.
    - **A run with the mark is erased whole, whatever original is deleted now and whether or not its original is
      stored again** (``sha256`` None: only those): the mark binds the erasure, a new import of the same original
      during an open deletion does not stop or undo it (owner's decision on ``_backed``, review of 894aa96).
    - Texts without a core are removed (left by a run whose proof was not recorded).
    - Every mark of a used proof holds the run's id only (before K2 it held the operator's name); the mark stays.
    Returns the runs whose proofs were erased whole."""
    runs = runs_directory(directory)
    if not runs.is_dir() or runs.is_symlink():
        return []
    for run, record in _cores(runs):           # the marks first: a stop after them leaves no proof standing
        if sha256 is not None and _names_original(record, sha256):
            mark_deleted(runs, run)

    def due(run, record) -> bool:             # named the deleted original, or marked by an earlier deletion
        return (runs / f"{run}{protection.DELETED_ORIGINAL}").exists() or \
            (sha256 is not None and _names_original(record, sha256))
    erased = []
    for path in sorted(runs.iterdir()):
        name = path.name
        run = name.split(".", 1)[0]
        if not _RUN.fullmatch(run) or path.is_symlink() or not path.is_file():
            continue
        if name == f"{run}{protection.TEXTS}":
            core = runs / f"{run}.json"
            if not core.is_file():
                path.unlink()
                continue
            try:
                record = json.loads(core.read_bytes().decode("utf-8"))
                texts = path.read_bytes()
                fields = sorted(json.loads(texts.decode("utf-8"))["fields"])
            except (ValueError, UnicodeDecodeError, KeyError, TypeError):
                continue
            if due(run, record):
                new = erased_texts(texts, fields)
                if new != texts:
                    temp = runs / f"{run}.texte.{secrets.token_hex(16)}.neu"
                    _write_new(temp, new)
                    os.replace(temp, path)
                    erased.append(run)
        elif name == f"{run}.json" or (name.endswith(".unfertig") and os.stat(path).st_nlink == 1):
            # a core, or the unfinished file of an attempt that never got the core's name (one name of its own;
            # a companion with two names is the core's and is erased with it, in place)
            try:
                data = path.read_bytes()
                record = json.loads(data.decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                continue
            if isinstance(record, dict) and record.get("format") in (protection.RUN_FORMAT_V1,
                                                                     protection.RUN_FORMAT_V1_ERASED) \
                    and due(run, record):
                new = erased_v1(data, None)
                if new != data:
                    _replace_in_place(path, new)
                    erased.append(run)
        elif name == f"{run}.verwendet":
            canonical = (json.dumps({"run": run}) + "\n").encode()
            if path.read_bytes() != canonical:                     # the mark stays; only its note goes
                temp = runs / f".{run}.verwendet.{secrets.token_hex(8)}.neu"
                _write_new(temp, canonical)
                os.replace(temp, path)
    _sync(runs)                    # also when nothing was left to change: earlier removals are made durable (R3)
    return erased


class Ledger(protection.ErasureLedger):
    """The answer of the knowledge layer to ``read_run`` (``protection.ErasureLedger``): read from the erasure
    orders and records of ``wissen.sqlite3``."""

    def __init__(self, store):
        self.store = store

    def _orders(self, run: str) -> list[dict]:
        if not self.store.path.is_file():
            return []
        with self.store._db() as db:
            return _rows(db, "SELECT * FROM erasure_orders WHERE run = ? ORDER BY rowid", (run,))

    def has_orders(self, run: str) -> bool:
        return bool(self._orders(run))

    def covers(self, ctx) -> bool:
        return Path(self.store.ctx.directory).resolve() == Path(ctx.directory).resolve()

    def planned(self, run: str) -> bool:
        return any(o["state"] == "planned" for o in self._orders(run))

    def chain(self, run: str) -> list[dict]:
        done = {o["uid"]: o for o in self._orders(run) if o["state"] == "done" and o["kind"] == "v2"}
        chain, previous = [], None
        while True:
            following = [o for o in done.values() if o["predecessor"] == previous]
            if len(following) != 1:
                break
            previous = following[0]["uid"]
            chain.append(following[0])
        if len(chain) != len(done):
            return []                                  # not one gapless chain: nothing is confirmed
        return [{"uid": o["uid"], "predecessor": o["predecessor"], "core_sha256": o["core_sha256"],
                 "old_sha256": o["old_sha256"], "new_sha256": o["new_sha256"], "fields": json.loads(o["fields"])}
                for o in chain]


def check_run_proofs(db, ctx) -> list[str]:
    """What ``knowledge verify`` reports about the erasures of proofs of model runs: an erasure not finished, and a
    file that is not the one its last completed order names (changed after its erasure). A proof of a run over an
    original that is deleted was erased whole by that deletion (D3) and is no proof; it is not reported."""
    directory = ctx.directory
    problems = []
    for run, kind in db.execute("SELECT DISTINCT run, kind FROM erasure_orders").fetchall():
        orders = _rows(db, "SELECT * FROM erasure_orders WHERE run = ? AND kind = ? ORDER BY rowid", (run, kind))
        if any(o["state"] == "planned" for o in orders):
            problems.append(f"the erasure of the proof of run {run} is not finished")
            continue
        last = _last_done(db, run)
        if last is not None and _sha_of(proof_file(directory, kind, run)) != last["new_sha256"] \
                and not _over_a_deleted_original(ctx, run):
            problems.append(f"the proof of run {run} was changed after its erasure (or is gone)")
    return problems


def unmarked_over_deleted(ctx) -> dict[str, list[str]]:
    """Runs of this scope whose core names an original no partition of the scope holds any more, without the mark
    of D3 (``<run>.geloescht``): left by a deletion before K2, or by one that stopped before its marks. {run: the
    originals missing}. Held means what ``read_run`` takes as held: the bytes in a partition the scope reads."""
    runs = runs_directory(ctx.directory)
    holders = [h for h in ctx.readable() if h.exists()]
    if not runs.is_dir() or runs.is_symlink():
        return {}
    found = {}
    for run, record in _cores(runs):
        originals = record.get("originals")
        if (runs / f"{run}{protection.DELETED_ORIGINAL}").exists() or not isinstance(originals, list):
            continue
        missing = [sha for sha in originals if isinstance(sha, str) and not any(h.has_bytes(sha) for h in holders)]
        if missing:
            found[run] = missing
    return found


def unmarked_problems(ctx) -> list[str]:
    """What ``knowledge verify`` reports of ``unmarked_over_deleted`` (also for a scope without a knowledge database)."""
    return [f"the proof of run {run} names a deleted original but is not marked as no proof yet (D3; "
            "'originals purge-derived --confirm' finishes it)" for run in unmarked_over_deleted(ctx)]


# -- what derived data still holds of a deleted text version (Paket 11 of #207) ----------------------------------------
#
# When a text version is deleted, its text is gone: the original's rows in the scope's document index go with it
# and, for a deletion in the public area, the rows in every workspace's document index and the workspace's own text
# files of that original (owner decision 3 of 19.12.2026), at once, after the commit of the deletion
# (``KnowledgeStore._block_rows``). What a stopped or failed run left, and what deletions before Paket 11 left, is
# found here by key (the originals with a deleted text version, read both ways from the block data, then looked up
# one by one), reported by ``knowledge verify`` and removed by ``originals purge-derived --confirm`` and by
# ``documents rebuild-index``. Nothing of an original is named in a message (Paket 8: hidden means hidden).

def deleted_leftovers(ctx, authority, *, texts: bool = True) -> dict:
    """What this scope still holds of originals whose text is deleted for it (``blocks.deleted_for``): ``index``,
    the originals its document index holds anything of; ``texts``, for a workspace, the names of its own text
    files of originals whose text version the public area deleted. Block data that cannot be read raises
    (``StoreError``: fail closed)."""
    from open_intelligence.data import blocks
    public = blocks.deleted_in(ctx.root) if ctx.is_private else set()
    deleted = blocks.deleted_in(ctx.directory) | public
    held = ctx.document_index().holds_any(deleted) if deleted else []
    files = _knowledge(ctx, authority).texts_deleted_in_public(public) if texts and public and \
        (ctx.directory / "wissen.sqlite3").is_file() else []
    return {"index": held, "texts": files}


def _knowledge(ctx, authority):
    from open_intelligence.knowledge.store import KnowledgeStore
    return KnowledgeStore(ctx, authority)


def leftover_problems(ctx, authority) -> list[str]:
    """What ``knowledge verify`` reports of ``deleted_leftovers`` (also for a scope without a knowledge database):
    numbers only, never an original."""
    from open_intelligence.data.original_store import StoreError
    try:
        found = deleted_leftovers(ctx, authority)
    except (StoreError, OSError, sqlite3.Error) as error:
        return [f"whether the document index still holds the text of a deleted text version cannot be told: the "
                f"block data or the index cannot be read ({type(error).__name__})"]
    problems = []
    if found["index"]:
        problems.append(f"unfinished deletion: the document index still holds {len(found['index'])} original(s) "
                        "whose text version is deleted ('originals purge-derived --confirm' finishes it)")
    if found["texts"]:
        problems.append(f"unfinished deletion: {len(found['texts'])} text file(s) of originals whose text version the "
                        "public area deleted are still stored here ('originals purge-derived --confirm' finishes it)")
    return problems


def remove_deleted(ctx, authority, *, index_originals, text_originals=()) -> dict:
    """Remove from this scope what derived data holds of these originals: their rows in the document index
    (``DocumentIndex.remove_documents``) and, for a workspace, its own text files of ``text_originals`` (originals
    whose text version the public area deleted; ``KnowledgeStore.remove_texts_deleted_in_public``). Only under the
    exclusive deletion lock. Returns the numbers removed and whether the index was converted or cleaned once on the
    way (Paket 11; the keys of earlier removals, Paket 13)."""
    if not holds_deletion_lock(ctx.root, exclusive=True):
        raise ErasureRefused("what is left of a deleted text version is removed only under the exclusive deletion "
                             "lock")
    done = {"documents": 0, "texts": 0, "converted": False, "cleaned": False}
    held = ctx.document_index().holds_any(index_originals) if index_originals else []
    if held:            # an index that holds none of them is not written to (nor converted)
        removed = ctx.document_index().remove_documents(held)
        done["documents"], done["converted"] = removed["documents"], removed["converted"]
        done["cleaned"] = removed["cleaned"]
    if text_originals and ctx.is_private and (ctx.directory / "wissen.sqlite3").is_file():
        done["texts"] = len(_knowledge(ctx, authority).remove_texts_deleted_in_public(
            set(text_originals)))
    return done


def remove_deleted_leftovers(ctx, authority, *, texts: bool = True) -> dict:
    """Find (``deleted_leftovers``) and remove (``remove_deleted``) what this scope still holds of deleted text
    versions. Only under the exclusive deletion lock."""
    if not holds_deletion_lock(ctx.root, exclusive=True):
        raise ErasureRefused("what is left of a deleted text version is removed only under the exclusive deletion "
                             "lock")
    from open_intelligence.data import blocks
    found = deleted_leftovers(ctx, authority, texts=texts)
    public = blocks.deleted_in(ctx.root) if found["texts"] and ctx.is_private else set()
    return remove_deleted(ctx, authority, index_originals=found["index"], text_originals=public)


def mark_over_deleted(ctx) -> list[str]:
    """Give every run ``unmarked_over_deleted`` finds its mark and erase its proof whole, as the deletion of that
    original does (``clean_run_proofs``). Only under the exclusive deletion lock. Returns what was done."""
    if not holds_deletion_lock(ctx.root, exclusive=True):
        raise ErasureRefused("proofs over deleted originals are marked only under the exclusive deletion lock")
    done = []
    for run, missing in unmarked_over_deleted(ctx).items():
        for sha in missing:
            clean_run_proofs(ctx.directory, sha)
        done.append(f"the proof of run {run} named a deleted original; it was marked and erased and is no proof any "
                     "more")
    return done


def _over_a_deleted_original(ctx, run: str) -> bool:
    """Whether the core of this run names an original whose bytes no partition of the scope holds any more."""
    try:
        core = json.loads((runs_directory(ctx.directory) / f"{run}.json").read_bytes().decode("utf-8"))
        originals = core["originals"]
    except (OSError, ValueError, UnicodeDecodeError, KeyError, TypeError):
        return False
    return not all(isinstance(sha, str) and any(h.exists() and h.has_bytes(sha) for h in ctx.readable())
                   for sha in originals)
