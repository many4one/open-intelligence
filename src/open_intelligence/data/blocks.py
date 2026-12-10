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

from contextlib import contextmanager
import os
from pathlib import Path
import sqlite3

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
COUNTER_READINGS = (ORIGINALS_BY_TABLE, MODE_BY_TABLE, TWIN_BY_TABLE)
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
        db.execute(f"RELEASE {_SAVEPOINT}")


def _by_table(db) -> set[str]:
    """The originals of every block of a text version, read from the tables alone. Refuses a block whose text
    version is not there, and an index that counts another number of such blocks than the table holds."""
    rows = [row[0] for row in db.execute(ORIGINALS_BY_TABLE)]
    if None in rows:
        raise _unreliable("a block names a text version that is not there")
    if db.execute(COUNTED).fetchone()[0] != len(rows):
        raise _unreliable("the index of the blocks and their table disagree")
    return set(rows)


def among(db, sha256s) -> set[str]:
    """Which of these originals are blocked in the knowledge database ``db`` is open on: by their key, and by
    the counter-reading; refused where the two differ (module docstring). Also for no original at all, so
    block data that cannot be read refuses then too (ADR-079, fail closed)."""
    wanted = set(sha256s)
    with _one_state(db):
        by_index = {row[0] for sql, parameters in asked(wanted) for row in db.execute(sql, parameters)} & wanted
        by_table = _by_table(db) & wanted
    if by_index != by_table:
        raise _unreliable("the index of the text versions and the tables disagree")
    return by_index


def every(db) -> set[str]:
    """Every original the knowledge database ``db`` is open on blocks, read both ways as in ``among``."""
    with _one_state(db):
        by_index = {row[0] for row in db.execute(BLOCKED_ORIGINALS)}
        by_table = _by_table(db)
    if by_index != by_table:
        raise _unreliable("the index of the blocks and the tables disagree")
    return by_index


def mode_of(db, kind: str, target) -> str | None:
    """The mode of the block on one target (``blocked`` or ``deleted``) in ``db``, or None: by the index and by
    the table; refused where the two differ."""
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
    with _one_state(db):
        by_index = db.execute(TWIN, (text_version,)).fetchone() is not None
        twins = [row[0] for row in db.execute(TWIN_BY_TABLE, (text_version,))]
    if None in twins:
        raise _unreliable("a block names a text version that is not there")
    by_table = bool(twins)
    if by_index != by_table:
        raise _unreliable("the key of the text versions and the tables disagree")
    return by_index


def _read(directory, reading) -> set[str]:
    """What ``reading`` (``among`` or ``every``, given the open connection) finds in the knowledge database of
    the partition stored in ``directory``; the one way this module opens it (fail closed, see above)."""
    path = Path(directory) / KNOWLEDGE_DATABASE
    unavailable = f"the blocks of {path.parent.name or 'this scope'} cannot be read"
    try:
        # Only "nothing there at all" means no blocks. Anything else at this path that is not a readable regular
        # file (a directory, a link to nothing or to itself, a path that cannot be examined) may hide blocks
        # that exist: fail closed, as for a damaged database.
        try:
            os.lstat(path)
        except FileNotFoundError:
            return set()
        if not path.is_file():
            raise StoreError("store_unavailable", f"{unavailable} (not a regular file)")
    except OSError as error:
        raise StoreError("store_unavailable", f"{unavailable} ({type(error).__name__})") from None
    try:
        db = sqlite_schema.open_read_only(path)
        try:
            if db.execute("PRAGMA user_version").fetchone()[0] == 0 and not db.execute(
                    "SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
                return set()  # created but still empty: nothing can be blocked in it
            return reading(db)
        finally:
            db.close()
    except sqlite3.Error as error:
        raise StoreError("store_unavailable", f"{unavailable} ({type(error).__name__})") from None


def blocked_in(directory) -> set[str]:
    """SHA-256 of the originals of which a text version is blocked or deleted in the knowledge database of the
    partition stored in ``directory``: all of them, for whoever lists or filters the holdings."""
    return _read(directory, every)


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


def blocked_originals(ctx) -> frozenset[str]:
    """SHA-256 of every original that is blocked for the scope ``ctx``: in its own knowledge database, or in
    that of the public area it reads. Read anew at every call, so a block holds at once."""
    found = blocked_in(ctx.directory)
    if ctx.is_private:
        found |= blocked_in(ctx.root)
    return frozenset(found)
