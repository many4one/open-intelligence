"""Which originals are blocked for a scope: the one place that reads the knowledge layer's blocks, for every module.

A block is set in the knowledge database of a scope (``wissen.sqlite3``, table ``blocks``, written only by
``knowledge.store.KnowledgeStore.block``): the text of an original is blocked or deleted there (source
withdrawn, privacy, legal requirement …). Whoever shows anything of an original asks here: for given originals
by their key (``ScopeContext.blocked_among``, ``original_blocked``: every single check), for all of them where
the holdings are listed or searched (``ScopeContext.blocked_originals``). The knowledge store itself, the
library, the search of the documents module and the review interface all do. The reading lives below all of them, so none needs another to know the blocks,
and there is no second list of them anywhere.

Which blocks hold for a scope:

- its own: a workspace's block holds in that workspace only;
- those of the public area, for every workspace: a workspace reads the public area's originals, so what the
  public area has blocked is blocked for the workspace too (named by the bytes, SHA-256).

Fail closed: a knowledge database that exists but cannot be read reliably (damaged, locked, its block tables
missing), or anything at its path that is not a regular file (a directory, a dangling or looping link) or cannot
be examined, raises ``StoreError("store_unavailable")``. Nobody goes on as if nothing were blocked. Nothing at
the path, or a database without a schema yet, has no blocks. Reading is read-only: nothing is created or migrated.
"""

from __future__ import annotations

import os
from pathlib import Path
import sqlite3

from open_intelligence.data import sqlite_schema
from open_intelligence.data.original_store import StoreError

KNOWLEDGE_DATABASE = "wissen.sqlite3"
# The originals a knowledge database blocks. The knowledge store runs the same statement in its own connection,
# so a block set in a transaction that is still open counts there at once.
BLOCKED_ORIGINALS = ("SELECT DISTINCT t.original_sha256 FROM text_versions t JOIN blocks b "
                     "ON b.target_kind = 'text_version' AND b.target_id = t.id")
# The same for given originals: the text versions of each are found by the index on ``original_sha256``, their
# blocks by the index on ``blocks(target_kind, target_id)``. An original with several blocked text versions is
# given once per version; whoever asks collects a set.
BLOCKED_AMONG = ("SELECT t.original_sha256 FROM text_versions t WHERE t.original_sha256 IN ({marks}) "
                 "AND EXISTS (SELECT 1 FROM blocks b WHERE b.target_kind = 'text_version' AND b.target_id = t.id)")
PORTION = 500  # SHA-256 per statement
NO_ORIGINAL = ""  # no SHA-256: asked for when nothing is asked, so the block data is still opened and read


def _read(directory, statements) -> set[str]:
    """The first column of every row ``statements`` (``[(sql, parameters)]``) give in the knowledge database of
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
            return {row[0] for sql, parameters in statements for row in db.execute(sql, parameters)}
        finally:
            db.close()
    except sqlite3.Error as error:
        raise StoreError("store_unavailable", f"{unavailable} ({type(error).__name__})") from None


def blocked_in(directory) -> set[str]:
    """SHA-256 of the originals of which a text version is blocked or deleted in the knowledge database of the
    partition stored in ``directory``: all of them, for whoever lists or filters the holdings."""
    return _read(directory, [(BLOCKED_ORIGINALS, ())])


def among_statements(sha256s) -> list[tuple]:
    """``BLOCKED_AMONG`` for these SHA-256, in portions SQLite takes as parameters of one statement."""
    wanted = sorted(set(sha256s))
    return [(BLOCKED_AMONG.format(marks=",".join("?" * len(part))), part)
            for part in (wanted[at:at + PORTION] for at in range(0, len(wanted), PORTION))]


def asked(sha256s) -> list[tuple]:
    """The statements that answer for these originals; for none, one that asks for no original, so the block
    data is still opened and asked, and a statement that fails there refuses as it would for any original
    (ADR-079, fail closed). What a key lookup does not touch it does not notice: see ``docs/audits``."""
    return among_statements(sha256s) or among_statements([NO_ORIGINAL])


def blocked_among_in(directory, sha256s) -> set[str]:
    """Which of these originals are blocked in the knowledge database of the partition stored in ``directory``:
    asked by their key (the index on ``text_versions(original_sha256)``, then the blocks of those text versions
    alone), so the effort follows the number asked for and not the holdings (K3a, #198 section 4.3). The block
    data is opened and must be readable also when nothing is asked: a decision that reads no original still
    fails closed on block data that cannot be read, as with the full reading (ADR-079)."""
    wanted = set(sha256s)
    return _read(directory, asked(wanted)) & wanted   # only what was asked: never the stand-in for nothing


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
