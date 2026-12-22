"""The claim index of one scope (C1.4): derived search data over the texts of the claims that were usable when
it was built. It can be rebuilt at any time from the knowledge database (docs/c1-plan.md §5) and holds nothing
that is not there.

What it is for: finding candidate claims for a query. What it is **not**: an answer to whether a claim may be
shown. Every candidate is checked again in the knowledge store of its scope at the moment of the search
(usable now, text not hidden); a claim that fails is no hit and is not counted. So a blocked source, a
withdrawn permission or a new decision takes effect without rebuilding.

It records the scope, the protection level at the time, tool and version, when it was built and a fingerprint
of the knowledge database it was built from; a search compares that fingerprint with the current one and
reports an index that is behind. It is removed whenever something is blocked or deleted in the knowledge
database (``KnowledgeStore.block``), so no deleted wording stays findable in it.

The SQL of this index lives here only; callers ask ``ScopeContext``-bound code (``KnowledgeStore``,
``knowledge.research``) and never name its file.
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import os
from pathlib import Path
import sqlite3

from open_intelligence.data import scope as scopes, sqlite_schema

FILENAME = "aussagenindex.sqlite3"
FORMAT_VERSION = 1
TOOL = "open-intelligence claim index"
SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE VIRTUAL TABLE claims_fts USING fts5(text, tokenize='unicode61 remove_diacritics 2');
PRAGMA user_version = 1;
"""


class ClaimIndex:
    def __init__(self, directory, *, scope: str):
        self.scope = scopes.validate(scope)
        self.path = Path(directory) / FILENAME

    def exists(self) -> bool:
        return self.path.is_file() and not self.path.is_symlink()

    @contextmanager
    def _db(self, *, write: bool = False):
        if self.path.is_symlink():
            raise scopes.ScopeError("the claim index must not be a symbolic link")
        if write:
            for folder in scopes.new_folders(self.path.parent):
                folder.mkdir(mode=0o700, exist_ok=True)
            db = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        else:
            if not self.path.is_file():
                raise FileNotFoundError("no claim index in this scope yet")
            db = sqlite3.connect(sqlite_schema.read_only_uri(self.path), uri=True, timeout=5, isolation_level=None)
        try:
            db.execute("PRAGMA secure_delete=ON")       # every connection, reading ones too (ADR-080 section 5)
            if write:
                sqlite_schema.upgrade(db, FORMAT_VERSION, {0: SCHEMA},
                                      unknown=lambda version: ValueError("unsupported claim index format"))
            elif sqlite_schema.version(db) != FORMAT_VERSION:
                raise ValueError("unsupported claim index format")
            yield db
        finally:
            db.close()

    def rebuild(self, claims: list[tuple[int, str]], *, fingerprint: str, protection: str | None) -> dict:
        """Replace the whole content by these (claim id, text) in one transaction; returns ``meta``."""
        meta = {"scope": self.scope, "protection": protection or "", "tool": TOOL, "version": str(FORMAT_VERSION),
                "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "fingerprint": fingerprint,
                "claims": str(len(claims))}
        with self._db(write=True) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                db.execute("DELETE FROM claims_fts")
                db.execute("DELETE FROM meta")
                db.executemany("INSERT INTO claims_fts (rowid, text) VALUES (?, ?)", claims)
                db.executemany("INSERT INTO meta VALUES (?, ?)", meta.items())
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise
        return meta

    def meta(self) -> dict | None:
        """What the index says about itself, or None if there is none (or it cannot be read as one of this
        scope)."""
        try:
            with self._db() as db:
                meta = dict(db.execute("SELECT key, value FROM meta").fetchall())
        except (FileNotFoundError, sqlite3.Error, ValueError):
            return None
        return meta if meta.get("scope") == self.scope else None

    def search(self, expression: str, limit: int) -> list[int]:
        """Ids of the claims whose indexed text matches the FTS5 expression (``documents.index.fts_query``),
        best first. Candidates only: the caller checks each in the knowledge store."""
        with self._db() as db:
            return [row[0] for row in db.execute(
                "SELECT rowid FROM claims_fts WHERE claims_fts MATCH ? ORDER BY bm25(claims_fts), rowid LIMIT ?",
                (expression, limit))]

    def ids(self) -> set[int]:
        """The ids of every claim whose text stands in the index (empty without an index)."""
        return set(self.texts())

    def texts(self) -> dict[int, str]:
        """Every claim's text as it stands in the index, by claim id (empty without an index)."""
        if not self.path.is_file():
            return {}
        with self._db() as db:
            return {row[0]: row[1] for row in db.execute("SELECT rowid, text FROM claims_fts")}

    def clear(self) -> None:
        """Remove the index (it is rebuilt from the knowledge database when it is next needed)."""
        if self.path.is_symlink():
            raise scopes.ScopeError("the claim index must not be a symbolic link")
        if self.path.is_file():
            try:  # overwritten in the file first (secure_delete), then the file goes
                with self._db(write=True) as db:
                    db.execute("DELETE FROM claims_fts")
                    db.execute("DELETE FROM meta")
                    db.execute("VACUUM")
            except (sqlite3.Error, ValueError):
                pass
        for path in (self.path, Path(f"{self.path}-journal"), Path(f"{self.path}-wal"), Path(f"{self.path}-shm")):
            try:
                os.remove(path)
            except FileNotFoundError:
                pass
        if self.path.parent.is_dir():   # always: also an earlier run's removal is durable now (K2, R3)
            scopes.fsync_directory(self.path.parent)
