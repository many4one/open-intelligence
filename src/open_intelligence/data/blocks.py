"""Which originals are blocked for a scope: the one reading of the knowledge layer's blocks, for every module.

A block is set in the knowledge database of a scope (``wissen.sqlite3``, table ``blocks``, written only by
``knowledge.store.KnowledgeStore.block``): the text of an original is blocked or deleted there (source
withdrawn, privacy, legal requirement …). Whoever shows anything of an original asks here, through
``ScopeContext.blocked_originals``: the knowledge store itself, the library, the search of the documents
module, the review interface. The reading lives below all of them, so none needs another to know the blocks,
and there is no second list of them anywhere.

Which blocks hold for a scope:

- its own: a workspace's block holds in that workspace only;
- those of the public area, for every workspace: a workspace reads the public area's originals, so what the
  public area has blocked is blocked for the workspace too (named by the bytes, SHA-256).

Fail closed: a knowledge database that exists but cannot be read reliably (damaged, locked, its block tables
missing) raises ``StoreError("store_unavailable")``. Nobody goes on as if nothing were blocked. No knowledge
database, or one without a schema yet, has no blocks. Reading is read-only: nothing is created or migrated.
"""

from __future__ import annotations

from pathlib import Path
import sqlite3

from open_intelligence.data.original_store import StoreError

KNOWLEDGE_DATABASE = "wissen.sqlite3"
# The originals a knowledge database blocks. The knowledge store runs the same statement in its own connection,
# so a block set in a transaction that is still open counts there at once.
BLOCKED_ORIGINALS = ("SELECT DISTINCT t.original_sha256 FROM text_versions t JOIN blocks b "
                     "ON b.target_kind = 'text_version' AND b.target_id = t.id")


def blocked_in(directory) -> set[str]:
    """SHA-256 of the originals of which a text version is blocked or deleted in the knowledge database of the
    partition stored in ``directory``."""
    path = Path(directory) / KNOWLEDGE_DATABASE
    if not path.is_file():
        return set()
    try:
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            if db.execute("PRAGMA user_version").fetchone()[0] == 0 and not db.execute(
                    "SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
                return set()  # created but still empty: nothing can be blocked in it
            return {row[0] for row in db.execute(BLOCKED_ORIGINALS)}
        finally:
            db.close()
    except sqlite3.Error as error:
        raise StoreError("store_unavailable", f"the blocks of {path.parent.name or 'this scope'} cannot be read "
                                              f"({type(error).__name__})") from None


def blocked_originals(ctx) -> frozenset[str]:
    """SHA-256 of every original that is blocked for the scope ``ctx``: in its own knowledge database, or in
    that of the public area it reads. Read anew at every call, so a block holds at once."""
    found = blocked_in(ctx.directory)
    if ctx.is_private:
        found |= blocked_in(ctx.root)
    return frozenset(found)
