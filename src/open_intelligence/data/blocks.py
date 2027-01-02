"""Which originals are blocked for a scope: the one place that reads the knowledge layer's blocks, for every module.

A block is set in the knowledge database of a scope (``wissen.sqlite3``, table ``blocks``, written only by
``knowledge.store.KnowledgeStore.block``): the text of an original is blocked or deleted there (source
withdrawn, privacy, legal requirement …). Whoever shows anything of an original asks here: for given originals
by their key (``ScopeContext.blocked_among``, ``original_blocked``: every single check), for all of them where
the holdings are listed or searched (``ScopeContext.blocked_originals``). The knowledge store itself, the
library, the search of the documents module and the review interface all do. The reading lives below all of
them, so none needs another to know the blocks, and there is no second list of them anywhere.

Which blocks hold for a scope:

- its own: a workspace's block holds in that workspace only;
- those of the public area, for every workspace: a workspace reads the public area's originals, so what the
  public area has blocked is blocked for the workspace too (named by the bytes, SHA-256).

Fail closed: a knowledge database that exists but cannot be read reliably (damaged, locked, its block tables
missing), or anything at its path that is not a regular file (a directory, a dangling or looping link) or cannot
be examined, raises ``StoreError("store_unavailable")``. Nobody goes on as if nothing were blocked. Nothing at
the path, or a database without a schema yet, has no blocks. Reading is read-only: nothing is created or migrated.

Two readings, one answer (K3a, #198 section 4.3, after the finding of „Prüfauftrag 4“): every question about
blocks is answered twice in the same state of the database (``_one_state``), and both answers must be the same.

- The **index reading** asks as the question is put: the text versions of an original by the index on
  ``text_versions(original_sha256)``, their blocks by the index on ``blocks(target_kind, target_id)``, a twin by
  the unique key of ``text_versions``. Its effort follows what is asked for.
- The **counter-reading** (``COUNTER_READINGS``) uses no index at all: it goes through every row of the table
  ``blocks`` and reaches a text version by its rowid alone (``NOT INDEXED`` on every table it names). An index
  that lacks an entry, or holds one too many, cannot change what it finds. Its effort follows the number of
  blocks, never the number of originals, text versions or claims.

A block that either reading finds stays in force: where the two differ, the block data is damaged, and the
question is refused with ``StoreError("store_unavailable")``, so nothing is shown or given out, and nobody is
told „blocked“ or „free“ by a store that contradicts itself. The same refusal meets a block that names a text
version the table does not hold (asked for originals, for all of them or for a twin), and, where originals are
asked for, an index that counts another number of blocks of text versions than the table. What is compared is
what the question concerns: a difference that touches neither the asked originals or target nor that count is
not looked for. What neither reading can see: a block that is gone from the table and from the index alike (see
``docs/audits/k3a-zurueckgestellt.md``, Prüfauftrag 4).
"""

from __future__ import annotations

from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import sqlite3
import threading

from open_intelligence.data import sqlite_schema
from open_intelligence.data.original_store import StoreError

KNOWLEDGE_DATABASE = "wissen.sqlite3"
# The originals a knowledge database blocks. The knowledge store asks in its own connection (``among``,
# ``mode_of``), so a block set in a transaction that is still open counts there at once.
BLOCKED_ORIGINALS = ("SELECT DISTINCT t.original_sha256 FROM text_versions t JOIN blocks b "
                     "ON b.target_kind = 'text_version' AND b.target_id = t.id")
# The same for given originals: the text versions of each are found by the index on ``original_sha256``, their
# blocks by the index on ``blocks(target_kind, target_id)``. An original with several blocked text versions is
# given once per version; whoever asks collects a set.
BLOCKED_AMONG = ("SELECT t.original_sha256 FROM text_versions t WHERE t.original_sha256 IN ({marks}) "
                 "AND EXISTS (SELECT 1 FROM blocks b WHERE b.target_kind = 'text_version' AND b.target_id = t.id)")
# The originals of which a text version is deleted (Paket 11 of #207): their text is gone, so nothing derived from
# it may stay (the document index of the scope, and of every workspace for a deletion in the public area). Found
# by the index on ``blocks(target_kind, target_id)`` for every block of a text version and the text version by its
# rowid: the effort follows the number of blocks, not the holdings. A text version once deleted is never blocked
# again (``KnowledgeStore._block_rows`` refuses), so a row with mode 'deleted' is its latest.
DELETED_ORIGINALS = ("SELECT DISTINCT t.original_sha256 FROM blocks b JOIN text_versions t ON t.id = b.target_id "
                     "WHERE b.target_kind = 'text_version' AND b.mode = 'deleted'")
PORTION = 500  # SHA-256 per statement
NO_ORIGINAL = ""  # no SHA-256: asked for when nothing is asked, so the block data is still opened and read
# The block of one target (the latest row), and whether another text version of the same original with the same
# text (the same content-addressed file, another representation; schema 16) is blocked or deleted: by the index
# on ``blocks(target_kind, target_id)`` and by the unique key of ``text_versions``.
MODE = "SELECT mode FROM blocks WHERE target_kind = ? AND target_id = ? ORDER BY id DESC LIMIT 1"
TWIN = ("SELECT 1 FROM text_versions o WHERE o.sha256 = (SELECT sha256 FROM text_versions WHERE id = ?1) "
        "AND o.original_sha256 = (SELECT original_sha256 FROM text_versions WHERE id = ?1) AND o.id != ?1 "
        "AND EXISTS (SELECT 1 FROM blocks b WHERE b.target_kind = 'text_version' AND b.target_id = o.id) "
        "LIMIT 1")
# How many blocks of text versions there are, counted as the planner likes (in the index, where there is one).
COUNTED = "SELECT count(*) FROM blocks WHERE target_kind = 'text_version'"

# The counter-readings: the same questions without any index. Every table is named ``NOT INDEXED``, so SQLite
# may go through its rows or reach one by its rowid, and nothing else; the blocks come first (the left side of
# a ``LEFT JOIN``; ``CROSS JOIN`` keeps the order as written). The first gives the original of every block of a
# text version, one row per block, and NULL for a block whose text version is not in the table.
ORIGINALS_BY_TABLE = ("SELECT t.original_sha256 FROM blocks b NOT INDEXED LEFT JOIN text_versions t NOT INDEXED "
                      "ON t.id = b.target_id WHERE b.target_kind = 'text_version'")
MODE_BY_TABLE = ("SELECT mode FROM blocks NOT INDEXED WHERE target_kind = ? AND target_id = ? "
                 "ORDER BY id DESC LIMIT 1")
# The third gives the id of every blocked twin of a text version, and NULL for every block whose text version is
# not in the table: whether that one was a twin cannot be said any more.
TWIN_BY_TABLE = ("SELECT o.id FROM blocks b NOT INDEXED LEFT JOIN text_versions o NOT INDEXED ON o.id = b.target_id "
                 "WHERE b.target_kind = 'text_version' AND (o.id IS NULL OR (o.id != ?1 "
                 "AND o.sha256 = (SELECT sha256 FROM text_versions NOT INDEXED WHERE id = ?1) "
                 "AND o.original_sha256 = (SELECT original_sha256 FROM text_versions NOT INDEXED WHERE id = ?1)))")
# The only statements of the package that may go through the whole table ``blocks`` (the tests of the query
# plans allow it for exactly these, and for no other table).
# The fourth is the counter-reading of a ``Reading`` (several questions in one state of the database): every
# block once, each with its text version where it is one, oldest first. What the three above find per question
# is taken from these rows. ``OWN_BY_TABLE`` gives the text and the original of the text version a twin is asked
# for, by its rowid.
ROWS_BY_TABLE = ("SELECT b.target_kind, b.target_id, b.mode, t.id, t.original_sha256, t.sha256 "
                 "FROM blocks b NOT INDEXED LEFT JOIN text_versions t NOT INDEXED "
                 "ON t.id = b.target_id AND b.target_kind = 'text_version' ORDER BY b.id")
OWN_BY_TABLE = "SELECT sha256, original_sha256 FROM text_versions NOT INDEXED WHERE id = ?"
COUNTER_READINGS = (ORIGINALS_BY_TABLE, MODE_BY_TABLE, TWIN_BY_TABLE, ROWS_BY_TABLE)
_SAVEPOINT = "open_intelligence_block_reading"


def _unreliable(what: str) -> StoreError:
    return StoreError("store_unavailable", f"the blocks cannot be read reliably ({what})")


@contextmanager
def _one_state(db):
    """Both readings of one question see the same state of the database: a savepoint around them. Outside a
    transaction it holds one read transaction for the two (no commit of another connection comes between them);
    inside the caller's transaction it is nested and leaves that transaction as it is."""
    inside = db.in_transaction
    db.execute(f"SAVEPOINT {_SAVEPOINT}")
    try:
        yield
    except BaseException:
        try:
            db.execute(f"RELEASE {_SAVEPOINT}")
        except sqlite3.Error:
            # After damage SQLite has reported, it does not release (that would be a commit). Nothing was
            # written since the savepoint: the read transaction it began is ended, the caller's own is kept.
            try:
                db.execute(f"ROLLBACK TO {_SAVEPOINT}" if inside else "ROLLBACK")
            except sqlite3.Error:
                pass                  # the first failure is the one to report
        raise
    else:
        try:
            db.execute(f"RELEASE {_SAVEPOINT}")
        except sqlite3.Error:
            # Damage that SQLite reported to a question whose failure the caller took (a ``Reading`` serves
            # several): the state cannot be left in order, so what was read in it does not count. As above,
            # the read transaction is ended and the failure is reported.
            try:
                db.execute(f"ROLLBACK TO {_SAVEPOINT}" if inside else "ROLLBACK")
            except sqlite3.Error:
                pass
            raise


def _by_table(db) -> set[str]:
    """The originals of every block of a text version, read from the tables alone. Refuses a block whose text
    version is not there, and an index that counts another number of such blocks than the table holds."""
    rows = [row[0] for row in db.execute(ORIGINALS_BY_TABLE)]
    if None in rows:
        raise _unreliable("a block names a text version that is not there")
    if db.execute(COUNTED).fetchone()[0] != len(rows):
        raise _unreliable("the index of the blocks and their table disagree")
    return set(rows)


class Reading:
    """Several block questions in **one** state of a knowledge database (K3a, #198 section 4.4): made by
    ``reading(db)``, passed where the connection is passed, and asked through ``among``, ``every``, ``mode_of``
    and ``twin_blocked`` like a connection. Every question is still read both ways and refused where the two
    differ. The index reading is asked per question, as always; the counter-reading goes through the table
    ``blocks`` once (``ROWS_BY_TABLE``) and serves every question of this reading, because all of them see the
    state of the one transaction the reading holds open.

    Nothing is kept beyond that state. The rows are read again when this connection has changed the database
    since they were read (a block set in the caller's own transaction counts at once). A question after the
    reading was closed, or after the transaction it holds was ended, is refused: no answer comes from rows of
    an earlier state. The reading holds a read transaction for as long as it is open (no commit of another
    connection is seen, and in a rollback journal none is made, until it closes): keep it short.

    Every other attribute is the connection's, so the reading is used where a connection is expected."""

    def __init__(self, db):
        self._db, self._rows, self._changes, self._open, self._beside = db, None, None, True, {}
        self._stack = ExitStack()

    def __getattr__(self, name):
        return getattr(self._db, name)

    def _close(self) -> None:
        self._open, self._rows = False, None
        self._stack.close()

    def _table(self) -> dict:
        """The rows of ``ROWS_BY_TABLE`` in the state this reading holds, sorted for the questions."""
        if not self._open or not self._db.in_transaction:
            raise _unreliable("the state they were read in has ended")
        if self._rows is None or self._changes != self._db.total_changes:
            modes, versions, twins, missing, deleted = {}, 0, {}, False, set()
            for kind, target, mode, version, original, text in self._db.execute(ROWS_BY_TABLE):
                modes[kind, target] = mode                  # oldest first: the latest block of a target stays
                if kind == "text_version":
                    versions += 1
                    missing = missing or version is None
                    twins.setdefault((text, original), set()).add(version)
                    if mode == "deleted":
                        deleted.add(original)
            self._rows = {"modes": modes, "versions": versions, "twins": twins, "missing": missing,
                          "deleted": deleted, "originals": {original for _, original in twins},
                          "counted": self._db.execute(COUNTED).fetchone()[0]}
            self._changes = self._db.total_changes
        return self._rows

    def _originals(self) -> set[str]:
        """As ``_by_table``: the originals of every block of a text version, from the rows of this reading."""
        table = self._table()
        if table["missing"]:
            raise _unreliable("a block names a text version that is not there")
        if table["counted"] != table["versions"]:
            raise _unreliable("the index of the blocks and their table disagree")
        return table["originals"]

    def _among(self, wanted: set) -> set[str]:
        by_table = self._originals() & wanted
        by_index = {row[0] for sql, parameters in asked(wanted) for row in self._db.execute(sql, parameters)} & wanted
        if by_index != by_table:
            raise _unreliable("the index of the text versions and the tables disagree")
        return by_index

    def _every(self) -> set[str]:
        by_table = self._originals()
        by_index = {row[0] for row in self._db.execute(BLOCKED_ORIGINALS)}
        if by_index != by_table:
            raise _unreliable("the index of the blocks and the tables disagree")
        return by_index

    def _deleted(self) -> set[str]:
        table = self._table()
        if table["missing"]:
            raise _unreliable("a block names a text version that is not there")
        if table["counted"] != table["versions"]:
            raise _unreliable("the index of the blocks and their table disagree")
        by_index = {row[0] for row in self._db.execute(DELETED_ORIGINALS)}
        if by_index != table["deleted"]:
            raise _unreliable("the index of the blocks and the tables disagree")
        return by_index

    def _mode_of(self, kind: str, target) -> str | None:
        by_table = self._table()["modes"].get((kind, _number(target)))
        by_index = self._db.execute(MODE, (kind, target)).fetchone()
        if (by_index and by_index[0]) != by_table:
            raise _unreliable("the index of the blocks and their table disagree")
        return by_table

    def _twin_blocked(self, text_version) -> bool:
        table = self._table()
        if table["missing"]:
            raise _unreliable("a block names a text version that is not there")
        own = self._db.execute(OWN_BY_TABLE, (text_version,)).fetchone()
        by_table = own is not None and bool(table["twins"].get((own[0], own[1]), set()) - {_number(text_version)})
        by_index = self._db.execute(TWIN, (text_version,)).fetchone() is not None
        if by_index != by_table:
            raise _unreliable("the key of the text versions and the tables disagree")
        return by_index

    def _among_beside(self, directory, wanted: set) -> set[str]:
        """``blocked_among_in`` for another partition's knowledge database (a workspace asks the public area):
        opened once and read in one state of its own for as long as this reading is open."""
        path = Path(directory) / KNOWLEDGE_DATABASE
        if not self._open:
            raise _unreliable("the state they were read in has ended")
        try:
            if directory not in self._beside:
                other = self._stack.enter_context(_opened(directory))
                self._beside[directory] = other and self._stack.enter_context(reading(other))
            other = self._beside[directory]
            return set() if other is None else among(other, wanted)
        except sqlite3.Error as error:
            raise StoreError("store_unavailable", f"{_unavailable(path)} ({type(error).__name__})") from None


def _number(target):
    """The id of a target as the column ``target_id`` holds it (an integer; SQLite compares the text of a number
    as that number). Anything else is in no row of the table."""
    if isinstance(target, str) and target.isascii() and target.strip().lstrip("+-").isdigit():
        try:
            return int(target)
        except ValueError:
            return target
    return target


@contextmanager
def reading(db):
    """A ``Reading`` of the knowledge database ``db`` is open on, in one state of it (``_one_state``: a read
    transaction of its own, or nested in the caller's). Closed at the end: it answers nothing afterwards."""
    with _one_state(db):
        held = Reading(db)
        try:
            yield held
        finally:
            held._close()


def among(db, sha256s) -> set[str]:
    """Which of these originals are blocked in the knowledge database ``db`` is open on: by their key, and by
    the counter-reading; refused where the two differ (module docstring). Also for no original at all, so
    block data that cannot be read refuses then too (ADR-079, fail closed)."""
    wanted = set(sha256s)
    if isinstance(db, Reading):
        return db._among(wanted)
    with _one_state(db):
        by_index = {row[0] for sql, parameters in asked(wanted) for row in db.execute(sql, parameters)} & wanted
        by_table = _by_table(db) & wanted
    if by_index != by_table:
        raise _unreliable("the index of the text versions and the tables disagree")
    return by_index


def every(db) -> set[str]:
    """Every original the knowledge database ``db`` is open on blocks, read both ways as in ``among``."""
    if isinstance(db, Reading):
        return db._every()
    with _one_state(db):
        by_index = {row[0] for row in db.execute(BLOCKED_ORIGINALS)}
        by_table = _by_table(db)
    if by_index != by_table:
        raise _unreliable("the index of the blocks and the tables disagree")
    return by_index


def deleted(db) -> set[str]:
    """The originals of which a text version is deleted in the knowledge database ``db`` is open on (Paket 11):
    by the index of the blocks, and by the counter-reading of all blocks (``ROWS_BY_TABLE``); refused where the
    two differ, and where a block names a text version that is not there (fail closed)."""
    if isinstance(db, Reading):
        return db._deleted()
    with reading(db) as read:
        return read._deleted()


def mode_of(db, kind: str, target) -> str | None:
    """The mode of the block on one target (``blocked`` or ``deleted``) in ``db``, or None: by the index and by
    the table; refused where the two differ."""
    if isinstance(db, Reading):
        return db._mode_of(kind, target)
    with _one_state(db):
        by_index = db.execute(MODE, (kind, target)).fetchone()
        by_table = db.execute(MODE_BY_TABLE, (kind, target)).fetchone()
    by_index, by_table = by_index and by_index[0], by_table and by_table[0]
    if by_index != by_table:
        raise _unreliable("the index of the blocks and their table disagree")
    return by_index


def twin_blocked(db, text_version) -> bool:
    """Whether another text version of the same original with the same text is blocked or deleted in ``db``: by
    the unique key of ``text_versions`` and the index of the blocks, and by the tables alone; refused where the
    two differ, and where a block names a text version the table does not hold (it may have been the twin)."""
    if isinstance(db, Reading):
        return db._twin_blocked(text_version)
    with _one_state(db):
        by_index = db.execute(TWIN, (text_version,)).fetchone() is not None
        twins = [row[0] for row in db.execute(TWIN_BY_TABLE, (text_version,))]
    if None in twins:
        raise _unreliable("a block names a text version that is not there")
    by_table = bool(twins)
    if by_index != by_table:
        raise _unreliable("the key of the text versions and the tables disagree")
    return by_index


def _unavailable(path: Path) -> str:
    return f"the blocks of {path.parent.name or 'this scope'} cannot be read"


_kept = threading.local()       # ``.open``: {path: ((device, inode), connection nobody uses)}, inside ``opened_together``


@contextmanager
def opened_together():
    """Inside this block, in this thread, ``_opened`` hands the open connection to another partition's knowledge database
    on instead of opening it for every question (a new connection reads the whole schema first). Only the opening is
    saved, as with ``KnowledgeStore.reading_together``: every question is asked of the database when it is asked, nothing
    read is kept and no lock is held between two questions. The path is examined each time as before, and a connection is
    handed on only while the same file stands there; never after an error or with a transaction open."""
    if getattr(_kept, "open", None) is not None:
        yield
        return
    _kept.open = held = {}
    try:
        yield
    finally:
        _kept.open = None
        for _, db in held.values():
            db.close()


@contextmanager
def _connected(path: Path):
    """A connection to ``path`` for reading only: the one kept (``opened_together``), or a new one."""
    kept = getattr(_kept, "open", None)
    if kept is None:
        db = sqlite_schema.open_read_only(path)
        try:
            yield db
        finally:
            db.close()
        return
    there = os.stat(path)
    file, db = kept.pop(path, (None, None))
    if db is not None and file != (there.st_dev, there.st_ino):
        db.close()
        db = None
    if db is None:
        db = sqlite_schema.open_read_only(path)
    done = False
    try:
        yield db
        done = True
    finally:
        if done and not db.in_transaction and path not in kept and getattr(_kept, "open", None) is kept:
            kept[path] = (there.st_dev, there.st_ino), db
        else:
            db.close()


@contextmanager
def _opened(directory):
    """The knowledge database of the partition stored in ``directory``, open for reading only, or None where
    there is none or it has no schema yet (nothing can be blocked in it); the one way this module opens it
    (fail closed, see above)."""
    path = Path(directory) / KNOWLEDGE_DATABASE
    try:
        # Only "nothing there at all" means no blocks. Anything else at this path that is not a readable regular
        # file (a directory, a link to nothing or to itself, a path that cannot be examined) may hide blocks
        # that exist: fail closed, as for a damaged database.
        try:
            os.lstat(path)
        except FileNotFoundError:
            yield None
            return
        if not path.is_file():
            raise StoreError("store_unavailable", f"{_unavailable(path)} (not a regular file)")
    except OSError as error:
        raise StoreError("store_unavailable", f"{_unavailable(path)} ({type(error).__name__})") from None
    try:
        with _connected(path) as db:
            if db.execute("PRAGMA user_version").fetchone()[0] == 0 and not db.execute(
                    "SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
                yield None   # created but still empty
            else:
                yield db
    except sqlite3.Error as error:
        raise StoreError("store_unavailable", f"{_unavailable(path)} ({type(error).__name__})") from None


def _read(directory, reading) -> set[str]:
    """What ``reading`` (``among`` or ``every``, given the open connection) finds in the knowledge database of
    the partition stored in ``directory``."""
    with _opened(directory) as db:
        return set() if db is None else reading(db)


def blocked_among_beside(db, directory, sha256s) -> set[str]:
    """``blocked_among_in(directory, sha256s)``, asked while ``db`` is read: inside a ``Reading`` the other
    database is opened once and read in one state of its own for all questions of that reading."""
    wanted = set(sha256s)
    return db._among_beside(directory, wanted) if isinstance(db, Reading) else blocked_among_in(directory, wanted)


def blocked_in(directory) -> set[str]:
    """SHA-256 of the originals of which a text version is blocked or deleted in the knowledge database of the
    partition stored in ``directory``: all of them, for whoever lists or filters the holdings."""
    return _read(directory, every)


def deleted_in(directory) -> set[str]:
    """``deleted`` for the knowledge database of the partition stored in ``directory`` (none there: none)."""
    return _read(directory, deleted)


def deleted_for(ctx) -> set[str]:
    """The originals whose text is deleted for the scope ``ctx``: a text version of them is deleted in its own
    knowledge database or, for a workspace, in the public area's (a public deletion reaches every workspace,
    owner decision 3 of 19.12.2026). Block data that cannot be read refuses (fail closed)."""
    found = deleted_in(ctx.directory)
    if ctx.is_private:
        found |= deleted_in(ctx.root)
    return found


def among_statements(sha256s) -> list[tuple]:
    """``BLOCKED_AMONG`` for these SHA-256, in portions SQLite takes as parameters of one statement."""
    wanted = sorted(set(sha256s))
    return [(BLOCKED_AMONG.format(marks=",".join("?" * len(part))), part)
            for part in (wanted[at:at + PORTION] for at in range(0, len(wanted), PORTION))]


def asked(sha256s) -> list[tuple]:
    """The statements that answer for these originals; for none, one that asks for no original, so the block
    data is still opened and asked, and a statement that fails there refuses as it would for any original
    (ADR-079, fail closed). What a key lookup does not touch it does not notice: ``among`` reads the tables
    beside it."""
    return among_statements(sha256s) or among_statements([NO_ORIGINAL])


def blocked_among_in(directory, sha256s) -> set[str]:
    """Which of these originals are blocked in the knowledge database of the partition stored in ``directory``:
    asked by their key (the index on ``text_versions(original_sha256)``, then the blocks of those text versions
    alone) and read once more from the tables (``among``), so the effort follows the number asked for and the
    number of blocks, not the holdings (K3a, #198 section 4.3). The block data is opened and must be readable
    also when nothing is asked: a decision that reads no original still fails closed on block data that cannot
    be read, as with the full reading (ADR-079)."""
    wanted = set(sha256s)
    return _read(directory, lambda db: among(db, wanted))   # only what was asked: never the stand-in for nothing


def blocked_among(ctx, sha256s) -> frozenset[str]:
    """Which of these originals are blocked for the scope ``ctx`` (its own blocks and, for a workspace, the public
    area's), asked by their key. The single check „is this original blocked“ is the same question for one."""
    wanted = set(sha256s)
    found = blocked_among_in(ctx.directory, wanted)
    if ctx.is_private:
        found |= blocked_among_in(ctx.root, wanted)
    return frozenset(found)


# The reasons of a block on a claim, a piece of evidence or a history reference that forbid passing on the whole
# originals it rests on (#207, Paket 2d, r3-wege-5; owner decision of 17.12.2026, refining decision 2): a case
# package, a copy for third parties, pages made of originals and a request to a model outside this machine take
# whole documents, which cannot be cut (the stored original stays unchanged), so such a document does not go out
# on these ways at all. Not among them: privacy, other and editorial withdrawal (their block keeps its scope for
# the knowledge layer: the blocked place goes out on no way, the document as such does).
PASSING_ON_BARRED_BY = frozenset({"legal_requirement", "permission_revoked", "terms_changed", "source_withdrawn"})
RESTING = ("claim", "evidence", "history_ref")      # the targets that rest on originals without being one
RESTING_BY_INDEX = ("SELECT target_kind, target_id, reason FROM blocks INDEXED BY blocks_target "
                    "WHERE target_kind IN ('claim', 'evidence', 'history_ref')")


def _rests_on(db, kind, target) -> set[str]:
    """The originals a blocked claim, piece of evidence or history reference rests on, each row reached by its key;
    a row the block names that is not there refuses (the block data contradicts itself)."""
    def evidence_sources(row):
        if row["kind"] == "quote":
            version = db.execute("SELECT original_sha256 FROM text_versions WHERE id = ?",
                                 (row["text_version"],)).fetchone()
            if version is None:
                raise _unreliable("blocked evidence names a text version that is not there")
            return {version[0]}
        return reference_sources(row["history_ref"])

    def reference_sources(ref):
        found = db.execute("SELECT inputs FROM history_refs WHERE id = ?", (ref,)).fetchone()
        if found is None:
            raise _unreliable("a block names a history reference that is not there")
        try:
            return {item["sha256"] for item in json.loads(found[0])}
        except (TypeError, ValueError, KeyError):
            raise _unreliable("the inputs of a blocked history reference cannot be read") from None

    db.row_factory = sqlite3.Row
    if kind == "history_ref":
        return reference_sources(target)
    if kind == "evidence":
        row = db.execute("SELECT kind, text_version, history_ref FROM evidence WHERE id = ?", (target,)).fetchone()
        if row is None:
            raise _unreliable("a block names evidence that is not there")
        return evidence_sources(row)
    if db.execute("SELECT 1 FROM claims WHERE id = ?", (target,)).fetchone() is None:
        raise _unreliable("a block names a claim that is not there")
    found = set()
    for row in db.execute("SELECT kind, text_version, history_ref FROM evidence WHERE claim = ?", (target,)):
        found |= evidence_sources(row)
    return found


def rests_on(db, kind, target) -> set[str]:
    """The originals a claim, a piece of evidence or a history reference rests on (``_rests_on``), for a caller
    that holds the knowledge database open: what a block of it reaches as a whole document (``ways``)."""
    return _rests_on(db, kind, target)


# What a block reaches, said when it is made (#207, Paket 6, r3-wege-5): one answer for the command line and the
# Redaktion, from the same rules the outputs ask (``protection._sources``). The codes name ways, never content:
#   place            the blocked claim, quote or history comparison itself: shown, cited in articles, exported,
#                    shared (the knowledge layer's rule for blocked content)
#   document_text    the text of the document (a blocked text version) and every quote from it
#   case_package, third_party_copy, external_model
#                    the whole document in a case package, in a copy or pages for third parties, in a request to a
#                    model outside this machine (``whole``)
#   own_use          the whole document in an output for one's own use and in a request to a model on this machine
#   rest_of_document the other places of the same document, in other claims and in articles
# ``hint`` names the step that also closes the open ways of the document: blocking its text version.
# ``unread`` names the ways that cannot be told now, because the block data cannot be read (the outputs refuse
# them meanwhile, ADR-079).
WHOLE_WAYS = ("case_package", "third_party_copy", "external_model")


def ways(kind: str, reason: str, *, on_documents: bool, barred: bool = False, text_blocked: bool = False,
         unread: bool = False) -> dict:
    """{"blocked": [codes], "open": [codes], "unread": [codes], "hint": code or None} for a block of ``kind`` for
    ``reason``; ``on_documents``: the target rests on at least one original (``rests_on``; not asked for a text
    version, whose block is one of its document). The state of those originals after the block, as the outputs
    ask it (``KnowledgeStore._ways``): ``barred``, each of them may not be passed on as a whole
    (``passing_on_barred``) or has a blocked text version; ``text_blocked``, each has a blocked text version
    (``blocked_among``; given only with ``barred``); ``unread``, the block data could not be read. A way of a
    document is said closed only when it is closed for each document the target rests on."""
    if kind == "text_version":
        return {"blocked": ["document_text", *WHOLE_WAYS, "own_use"], "open": [], "unread": [], "hint": None}
    if kind not in RESTING or not on_documents:
        return {"blocked": ["place"], "open": [], "unread": [], "hint": None}
    if unread:
        closed = [*WHOLE_WAYS] if reason in PASSING_ON_BARRED_BY else []
        rest = [way for way in (*WHOLE_WAYS, "rest_of_document", "own_use") if way not in closed]
        return {"blocked": ["place", *closed], "open": [], "unread": rest, "hint": None}
    whole = reason in PASSING_ON_BARRED_BY or barred
    found = {"blocked": ["place"] + (["document_text"] if text_blocked else []), "open": [], "unread": []}
    found["blocked" if whole else "open"].extend(WHOLE_WAYS)
    found["blocked" if text_blocked else "open"].extend(["rest_of_document", "own_use"])
    return {**found, "hint": None if whole else "block_text_version"}


def _barred(db, wanted, reasons=PASSING_ON_BARRED_BY) -> dict[str, str]:
    """{SHA-256: reason} among ``wanted`` in the knowledge database ``db`` is open on, read both ways: the blocks
    of claims, evidence and history references by the index, and once more from the table alone
    (``ROWS_BY_TABLE``, a counter-reading of the module); refused where the two name other targets. Only blocks for
    one of ``reasons`` count (None: for any reason)."""
    with _one_state(db):
        by_index = [tuple(row) for row in db.execute(RESTING_BY_INDEX)]
        by_table = sorted((row[0], row[1]) for row in db.execute(ROWS_BY_TABLE) if row[0] in RESTING)
        if sorted((kind, target) for kind, target, _ in by_index) != by_table:
            raise _unreliable("the index of the blocks and their table disagree")
        found: dict[str, str] = {}
        for kind, target, reason in by_index:
            if reasons is None or reason in reasons:
                for sha in _rests_on(db, kind, target) & wanted:
                    found.setdefault(sha, reason)
        return found


def passing_on_barred(ctx, sha256s) -> dict[str, str]:
    """{SHA-256: reason} of these originals that may not be passed on as a whole for the scope ``ctx``: a claim, a
    piece of evidence or a history reference resting on them is blocked or deleted for a reason in
    ``PASSING_ON_BARRED_BY``, in its own knowledge database or, for a workspace, the public area's. The effort
    follows the number of blocks, not the holdings. Block data that cannot be read, or whose two readings differ,
    refuses (fail closed). Names reason codes only."""
    wanted = set(sha256s)
    found: dict[str, str] = {}
    for directory in [ctx.directory] + ([ctx.root] if ctx.is_private else []):
        try:
            with _opened(directory) as db:
                if db is not None:
                    for sha, reason in _barred(db, wanted).items():
                        found.setdefault(sha, reason)
        except sqlite3.Error as error:
            raise StoreError("store_unavailable", f"{_unavailable(Path(directory) / KNOWLEDGE_DATABASE)} "
                                                  f"({type(error).__name__})") from None
    return found


def touched_in(directory, sha256s) -> set[str]:
    """Which of these originals the partition stored in ``directory`` has blocked or deleted the text of, or of which
    it has blocked or deleted a claim, a quote or a history reference, for whatever reason: what a workspace keeps to
    itself when it is fetched again (``cases.destination``). Block data that cannot be read refuses."""
    wanted = set(sha256s)
    return blocked_among_in(directory, wanted) | _read(directory, lambda db: set(_barred(db, wanted, None)))


def barring_subject(ctx, sha256: str) -> str:
    """What a refusal of ``passing_on_barred`` names in place of the original ``sha256`` (owner decision 6 of
    18.12.2026, #207 Paket 8): the blocked claim by its number ("claim 3"; a blocked piece of evidence by the claim
    it belongs to), a blocked history reference by its number, each "of the public area" when the block is the
    public area's. Never an identifier of the original. Where the block data cannot be read now, or names nothing
    that rests on it any more: "a claim or quote" (the refusal itself was decided before)."""
    for directory in [ctx.directory] + ([ctx.root] if ctx.is_private else []):
        where = " of the public area" if ctx.is_private and directory == ctx.root else ""
        try:
            with _opened(directory) as db:
                if db is None:
                    continue
                for kind, target, reason in [tuple(row) for row in db.execute(RESTING_BY_INDEX)]:
                    if reason not in PASSING_ON_BARRED_BY or sha256 not in _rests_on(db, kind, target):
                        continue
                    if kind == "history_ref":
                        return f"history reference {target}{where}"
                    if kind == "evidence":
                        row = db.execute("SELECT claim FROM evidence WHERE id = ?", (target,)).fetchone()
                        target = row[0]
                    return f"claim {target}{where}"
        except (sqlite3.Error, StoreError, OSError):
            break
    return "a claim or quote"


def blocked_originals(ctx) -> frozenset[str]:
    """SHA-256 of every original that is blocked for the scope ``ctx``: in its own knowledge database, or in
    that of the public area it reads. Read anew at every call, so a block holds at once."""
    found = blocked_in(ctx.directory)
    if ctx.is_private:
        found |= blocked_in(ctx.root)
    return frozenset(found)


# What of an original is withheld where it may not be shown now (Paket 8, owner decision 6 of 18.12.2026): its
# names (the record id, for an imported file its file name; the addresses, for an imported file ``local-file:`` and
# its name; the metadata that names or describes it: original file name, title, author, date, the stated public
# address, who imported it, the site and the details of its checks) give way, in every view and output; they stay
# stored. What is no name stays here: retrieval id, SHA-256, length, kind, times, restrictions, and the metadata
# that states a rule for the original (``GOVERNANCE_METADATA``). Whether an identifier of a hidden original may be
# shown elsewhere (in a refusal, an output that leaves the store) follows the rule in ``data/protection``, not this
# list.
NAMING_FIELDS = ("record_id", "source_url", "final_url")
METADATA_WITHHELD = {"withheld": "names withheld: the original may not be shown now; of its metadata only its "
                                 "rules are shown"}
# The metadata that states a rule for the original, not a name of it: an allow-list, since connectors and imports
# write free fields (a key added later is withheld until it is named here). Per key: None keeps a plain value (text,
# yes/no, number) as it is; a tuple keeps those fields of a dict value whose values are plain; a dict is shown in
# place of a dict value, fixed. ``external_ai`` keeps its decision, not its site(s), the check of the site, its reason
# or what was not checked (they name the site). ``full_text_ban`` says only that it applies: its source and reason
# name the site (``full_text_disclosure`` false stays beside it).
BAN_APPLIES = {"applies": True}
GOVERNANCE_METADATA = {
    "external_ai": ("permitted", "opt_in", "rule", "website_permits"),
    "full_text_disclosure": None,
    "full_text_ban": BAN_APPLIES,
    "workspace_protection": None,
    "terms": None,
}


def _plain(value) -> bool:
    return value is None or isinstance(value, (str, bool, int, float))


def governance_metadata(metadata) -> dict:
    """Of ``metadata`` (stored with a retrieval) what ``GOVERNANCE_METADATA`` keeps; anything else is left out,
    also a kept key whose value is not of the kind named there."""
    if not isinstance(metadata, dict):
        return {}
    kept = {}
    for key, fields in GOVERNANCE_METADATA.items():
        if key not in metadata:
            continue
        value = metadata[key]
        if fields is None and _plain(value):
            kept[key] = value
        elif isinstance(fields, dict) and isinstance(value, dict):
            kept[key] = dict(fields)
        elif isinstance(fields, tuple) and isinstance(value, dict):
            kept[key] = {name: value[name] for name in fields if name in value and _plain(value[name])}
    return kept


def without_names(row: dict) -> dict:
    """``row`` (a description of a retrieval, ``StoredRetrieval.describe``, or a capture of an index record) as
    it is shown where its original may not be shown now: each of ``NAMING_FIELDS`` it holds is None, its metadata
    (if it holds any) is the fixed note ``METADATA_WITHHELD`` with the rules it states (``governance_metadata``);
    nothing else changes, nothing stored changes. The one rule for every view: ``documents status`` and
    ``originals list``/``show`` use it."""
    shown = {**row, **{key: None for key in NAMING_FIELDS if key in row}}
    if "metadata" in row:
        shown["metadata"] = {**METADATA_WITHHELD, **governance_metadata(row["metadata"])}
    return shown


# What a line of ``originals list`` and ``legacy-list`` prints in place of a withheld record name: "blocked" only
# where the block data said so; where it could not be read, every name is withheld and nothing is said about blocks.
NAME_WITHHELD = "(name withheld: blocked)"
# Owner decision Q1 (Paket 8): an inventory row (``originals list``/``show``/``verify``, ``documents status``) of an
# original blocked here is marked as blocked: in JSON by this field (true; absent otherwise, so an output without
# blocks stays as it was), in a text line by ``BLOCKED_SUFFIX`` at its end.
BLOCKED_FIELD = "blocked"
BLOCKED_SUFFIX = "  (blocked)"
NAME_WITHHELD_OPEN = "(name withheld)"


def described_listing(ctx, retrievals) -> tuple[list[dict], str]:
    """The descriptions of ``retrievals`` (stored retrievals the scope ``ctx`` reads) as ``originals list`` and
    ``originals show`` give them: a retrieval whose original is blocked for ``ctx`` (``ctx.blocked_among``: its own
    blocks and the public area's) without its names (``without_names``). Unreadable block data withholds the names
    of all of them (fail closed); a description without anything blocked is the stored one, unchanged. With the
    label a text line prints in place of a withheld name (``NAME_WITHHELD``, or ``NAME_WITHHELD_OPEN`` while the
    block data cannot be read)."""
    retrievals = list(retrievals)
    try:
        blocked = ctx.blocked_among([r.sha256 for r in retrievals]) if retrievals else frozenset()
    except StoreError:
        blocked = None
    rows = [r.describe() if blocked is not None and r.sha256 not in blocked else without_names(r.describe())
            for r in retrievals]
    # owner decision Q1 (Paket 8): the row of an original proven blocked is marked so (``"blocked": true``); a row
    # of an original that is not blocked, or whose block data cannot be read, has no such field and stays as stored
    for row, retrieval in zip(rows, retrievals):
        if blocked is not None and retrieval.sha256 in blocked:
            row[BLOCKED_FIELD] = True
    return rows, NAME_WITHHELD if blocked is not None else NAME_WITHHELD_OPEN


def described(ctx, retrievals) -> list[dict]:
    """``described_listing`` without the label."""
    return described_listing(ctx, retrievals)[0]
