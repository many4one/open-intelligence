"""Local full-text index (SQLite FTS5, BM25) of extracted chunks, one per scope partition.

``documents.sqlite3`` lives in the partition directory (store root or workspace) and
records its scope when created; opening it with another scope fails. A document is
keyed by the SHA-256 of its original; every retrieval (capture) of those bytes is kept
with its provider and record, as in the graph store. Everything here is derived from
stored originals and can be rebuilt; nothing replaces or changes an original.

The index itself grants nothing: callers check the current authorization of every
capture before showing a result (see ``documents.service``).
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3
import time

from open_intelligence.data import scope as scopes, sqlite_schema
from open_intelligence.documents.embeddings import checked_profile, model_matches

FORMAT_VERSION = 3   # 2: embedding vectors; 3: runs of Docling that were ended (both added to older indexes on open)
MAX_QUERY_CHARS = 500
MAX_TERMS = 32

# Schema scripts run inside the one write transaction of ``data.sqlite_schema.upgrade`` (#169): no BEGIN or COMMIT here.
SCHEMA = """
CREATE TABLE partition (singleton INTEGER PRIMARY KEY CHECK (singleton = 1), scope TEXT NOT NULL);
CREATE TABLE documents (
    sha256 TEXT PRIMARY KEY CHECK (length(sha256) = 64), content_type TEXT, format TEXT NOT NULL,
    engine TEXT NOT NULL, engine_version TEXT NOT NULL, status TEXT NOT NULL, warnings TEXT NOT NULL,
    byte_basis TEXT NOT NULL, pages INTEGER, configuration TEXT NOT NULL, processing_digest TEXT NOT NULL,
    chunk_count INTEGER NOT NULL, processed_at TEXT NOT NULL, duration_seconds REAL);
CREATE TABLE captures (
    sha256 TEXT NOT NULL REFERENCES documents(sha256) ON DELETE CASCADE, retrieval_id TEXT NOT NULL,
    provider TEXT NOT NULL, record_kind TEXT NOT NULL, record_id TEXT NOT NULL,
    PRIMARY KEY (sha256, retrieval_id));
CREATE TABLE chunks (
    id INTEGER PRIMARY KEY, chunk_id TEXT NOT NULL UNIQUE,
    sha256 TEXT NOT NULL REFERENCES documents(sha256) ON DELETE CASCADE,
    sequence INTEGER NOT NULL, text TEXT NOT NULL, headings TEXT NOT NULL, heading_path TEXT NOT NULL,
    pages TEXT NOT NULL, kinds TEXT NOT NULL, text_start INTEGER, text_end INTEGER,
    byte_start INTEGER, byte_end INTEGER);
CREATE INDEX chunks_document ON chunks(sha256, sequence);
CREATE INDEX captures_retrieval ON captures(retrieval_id);
CREATE VIRTUAL TABLE chunks_fts USING fts5(text, heading_path, content='chunks', content_rowid='id',
    tokenize='unicode61 remove_diacritics 2');
CREATE TRIGGER chunks_insert AFTER INSERT ON chunks BEGIN
    INSERT INTO chunks_fts(rowid, text, heading_path) VALUES (new.id, new.text, new.heading_path); END;
CREATE TRIGGER chunks_delete AFTER DELETE ON chunks BEGIN
    INSERT INTO chunks_fts(chunks_fts, rowid, text, heading_path) VALUES ('delete', old.id, old.text, old.heading_path); END;
PRAGMA user_version = 1;
"""

# Version 2: one embedding model per index and one normalized float32 vector per chunk.
# Vectors are derived from chunks and disappear with them (re-processing, deletion).
EMBEDDING_SCHEMA = """
CREATE TABLE embedding_model (singleton INTEGER PRIMARY KEY CHECK (singleton = 1), model TEXT NOT NULL,
    digest TEXT NOT NULL, dimensions INTEGER NOT NULL, description TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE embeddings (chunk INTEGER PRIMARY KEY REFERENCES chunks(id) ON DELETE CASCADE, vector BLOB NOT NULL);
PRAGMA user_version = 2;
"""

# Version 3 (K3a, #198, F6): a run of the extraction that its protection ended or refused
# (``documents.docling_run.DoclingAborted``): the original, the retrieval it was processed for, the reason as a
# code of a fixed set and its one figure. Nothing the run or the original wrote. It is kept so that the reason
# survives a restart, and it leaves an earlier index of the same original as it was; a later successful run
# removes it, and so does the deletion of the retrieval.
# The fixed codes a run of Docling can end with (``documents.docling_run``, ``documents.extract``), worded in
# German in ``knowledge.texts.INDEX_FAILURES``. The table takes these and nothing else, also when written to
# directly (a CHECK): no free text, nothing of a document. A new code needs a new version of this index.
ABORT_CODES = ("time_limit", "cpu_limit", "memory_budget", "temp_limit", "file_limit", "output_limit",
               "output_invalid", "docling_failed", "signal", "output_held", "watch_lost", "limits_not_set",
               "isolation_unavailable", "memory_unreadable", "no_store", "docling_unavailable", "memory_exhausted")
ABORT_SCHEMA = """
CREATE TABLE aborted (
    sha256 TEXT NOT NULL CHECK (length(sha256) = 64), retrieval_id TEXT NOT NULL,
    engine TEXT NOT NULL CHECK (engine = 'docling'),
    code TEXT NOT NULL CHECK (code IN (%s)),
    number REAL CHECK (number IS NULL OR typeof(number) IN ('integer', 'real')),
    aborted_at TEXT NOT NULL, PRIMARY KEY (sha256, retrieval_id));
PRAGMA user_version = 3;
""" % ", ".join(f"'{code}'" for code in ABORT_CODES)
# The table as SQLite keeps it. An index of version 3 whose table is another one (the weaker CHECK of the
# unreleased state before the correction, R5) is refused on opening, as an unknown format is: never written to.
ABORT_TABLE = ABORT_SCHEMA.strip().split(";")[0]

# Removing what the index holds of an original (Paket 11 of #207; ADR-080, content contract). The full-text table
# overwrites the entries of a deleted row in its own segments at once (FTS5 'secure-delete'), so a removal needs no
# rewrite of the whole full-text index ('optimize'), which held every reader and writer of a large index for
# minutes. A new index has it from its creation. An index made before has deleted entries in its segments that
# were never merged; it is converted once: 'secure-delete' on and one 'optimize', in one transaction, as a
# reported step of the first removal (``make_secure``), never on opening. Without that one 'optimize' the old
# entries would stay in the file and come back as phantom hits (measured, Paket 11 preparation).
SECURE = "SELECT 1 FROM chunks_fts_config WHERE k = 'secure-delete' AND v = 1"
SECURE_ON = "INSERT INTO chunks_fts(chunks_fts, rank) VALUES ('secure-delete', 1)"
# The chunks of an original go in small transactions, each ending after about STEP_SECONDS, with a pause of
# PAUSE_SECONDS between them, so a removal never holds the file for long; the rows that say the original is
# indexed (its captures, its document row, its aborted runs) go last, in one transaction. Until then a stopped
# removal is found again through them and finished (by the deletion journal or ``rebuild-index``).
# FTS5 knows 'secure-delete' from SQLite 3.42.0 on; an older SQLite answers the setting with an error. Checked
# before an index is made or converted, with a message that names the need (review of part A, finding B3): such a
# library makes no document index and removes nothing from an older one (the deletion stays open).
SECURE_SINCE = (3, 42, 0)


def sqlite_version() -> tuple:
    return sqlite3.sqlite_version_info


def _secure_needed() -> None:
    if tuple(sqlite_version()) < SECURE_SINCE:
        raise RuntimeError("the document index needs SQLite 3.42 or newer (FTS5 'secure-delete'); this Python uses "
                           f"SQLite {'.'.join(map(str, sqlite_version()))}. Nothing was made or removed")


# How a step of a removal (``_step``) shares the file (Paket 12, wait step; review of Paket 11, finding B2). In the
# rollback journal a COMMIT first stops new readers (PENDING) and then waits until every read already running has
# ended; at 100,000 documents one search reads for seconds, so every reader waited that long behind each commit,
# and the commit itself failed after the 5 s timeout ("database is locked"; measured, p12w-100k). A step's COMMIT
# therefore waits only COMMIT_WAITS[attempt] (the last value repeats) for the reads in progress; if they have not
# ended by then, the step is rolled back (that lets the readers in at once), PAUSE_SECONDS pass and it runs again.
# So no reader waits behind a removal much longer than the largest of COMMIT_WAITS plus one commit's writing (and,
# for a refused commit, its rollback). The writing is not bounded here: a step of STEP_SECONDS writes a few MB; at
# 100,000 documents the longest windows give at least about 0.25 s (0.4 s under heavy load) for it, not measured
# directly, and other programs writing to the same disk made it 1.6 s and 15 s (second review of the wait step);
# the first write into a freshly cloned file (an APFS copy) costs about 1.6 to 4 s once, for any writer of the
# file (p12w-100k/korrektur). The
# pause is longer than the 100 ms between two tries of SQLite's busy handler, so a reader or writer waiting for the
# file gets it in a pause (with a shorter one, a reader slept through the gaps between refused commits and waited
# for all of them; measured in test_p12_wartezeit). A step whose write lock or commit was refused for
# GIVE_UP_SECONDS fails as before ("database is locked"): the deletion stays open and is finished later.
STEP_SECONDS = 0.1
PAUSE_SECONDS = 0.12
COMMIT_WAITS = (0.25, 0.5, 1.0)
GIVE_UP_SECONDS = 120
TIMEOUT_SECONDS = 5         # how long any statement of this index waits for a lock (SQLite's busy timeout)


# Function words dropped from any-term queries (otherwise "und", "the", ... match almost
# every chunk). All-terms queries and quoted phrases keep every word.
STOPWORDS = frozenset("""
aber alle als also am an auch auf aus bei beim bis da damit dann das dass dem den denen der des die dies diese
dieser dieses doch dort du durch ein eine einem einen einer eines er es für hat haben hatte hier ich ihr im in
ist ja kann man mit nach nicht noch nur ob oder ohne sein seit sich sie sind so solche über um und uns unter
vom von vor war waren was welche welchen welcher welches wer werden wie wir wird wo zu zum zur zwischen
a about an and are as at be by for from has have how in into is it its of on or that the their this to was
were what which who why will with
""".split())


class QueryError(ValueError):
    """A search query that cannot be used (empty or too long)."""


def fts_query(text: str, *, phrase: bool = False, any_term: bool = False) -> str:
    """A safe FTS5 expression: every term or "quoted phrase" becomes a literal string, so
    user input can never inject FTS5 operators, column filters or syntax errors. Terms are
    combined with AND (``any_term``: OR, ranked by BM25). Unbalanced quotes are treated as
    ordinary characters."""
    text = (text or "").strip()
    if not text:
        raise QueryError("empty search query")
    if len(text) > MAX_QUERY_CHARS:
        raise QueryError(f"search query longer than {MAX_QUERY_CHARS} characters")
    if phrase:
        parts = [text.replace('"', " ")]
    else:
        parts = []
        for quoted, bare in re.findall(r'"([^"]+)"|(\S+)', text):
            part = (quoted or bare).replace('"', " ").strip()
            if part:
                parts.append(part)
    parts = [" ".join(p.split()) for p in parts if re.search(r"\w", p)]
    if not parts:
        raise QueryError("search query contains no words")
    if any_term and not phrase:
        content = [p for p in parts if " " in p or p.strip("?!.,;:()").lower() not in STOPWORDS]
        parts = content or parts
    if len(parts) > MAX_TERMS:
        raise QueryError(f"search query has more than {MAX_TERMS} terms")
    return (" OR " if any_term else " ").join('"' + p.replace('"', '""') + '"' for p in parts)


@dataclass
class Hit:
    chunk_id: str
    sha256: str
    score: float
    snippet: str
    text: str
    headings: list
    pages: list
    kinds: list
    text_start: int | None
    text_end: int | None
    byte_range: list | None
    document: dict
    captures: list


def _lead(text: str, size: int = 240) -> str:
    """The start of a chunk as its snippet (semantic matches have no highlighted terms)."""
    text = " ".join(text.split())
    return text if len(text) <= size else text[:size].rsplit(" ", 1)[0] + " …"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class DocumentIndex:
    FILENAME = "documents.sqlite3"

    def __init__(self, directory, *, scope: str):
        self.scope = scopes.validate(scope)
        self.path = Path(directory) / self.FILENAME

    def exists(self) -> bool:
        return self.path.is_file()

    @contextmanager
    def _db(self, *, create: bool = False):
        if self.path.is_symlink():
            raise scopes.ScopeError("the document index must not be a symbolic link")
        if not self.path.exists() and not create:
            raise FileNotFoundError("no document index in this scope yet")
        if not self.path.exists():
            _secure_needed()            # a new index is made secure from the start: only with a SQLite that can do it
        for folder in scopes.new_folders(self.path.parent):
            folder.mkdir(mode=0o700, exist_ok=True)
        db = sqlite3.connect(self.path, timeout=TIMEOUT_SECONDS, isolation_level=None)
        try:
            db.execute("PRAGMA foreign_keys=ON")
            # Deleted rows are overwritten in the database file itself, not left in free pages (#163;
            # copies outside the file are not reached).
            db.execute("PRAGMA secure_delete=ON")
            db.execute("PRAGMA synchronous=FULL")
            # Created or brought up to date in one write transaction, the version read again inside it, so
            # several openers at once do each step exactly once (#169). The scope is validated (public or
            # private:<32 hex>), so it is safe inside the script.
            sqlite_schema.upgrade(db, FORMAT_VERSION, {
                0: SCHEMA.replace("PRAGMA user_version = 1;", f"INSERT INTO partition VALUES (1, '{self.scope}');\n"
                                                              f"{SECURE_ON};\n"   # a new index: secure from the start
                                                              "PRAGMA user_version = 1;"),
                1: EMBEDDING_SCHEMA, 2: ABORT_SCHEMA},
                unknown=lambda version: ValueError("unsupported document index format"))
            table = db.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'aborted'").fetchone()
            if table is None or table[0] != ABORT_TABLE:
                raise ValueError("unsupported document index format")
            row = db.execute("SELECT scope FROM partition WHERE singleton = 1").fetchone()
            if row is None or row[0] != self.scope:
                raise scopes.ScopeError("this document index belongs to another scope")
            yield db
        finally:
            db.close()

    # -- writing -----------------------------------------------------------------------
    def current(self, sha256_hex: str) -> dict | None:
        if not self.exists():
            return None
        with self._db() as db:
            row = db.execute("SELECT processing_digest, status, chunk_count, warnings FROM documents WHERE sha256 = ?",
                             (sha256_hex,)).fetchone()
        return None if row is None else {"processing_digest": row[0], "status": row[1], "chunk_count": row[2],
                                         "warnings": json.loads(row[3])}

    def aborted(self, sha256_hex: str) -> dict | None:
        """The last run for this original that its protection ended or refused, after the last successful one:
        {"code", "number", "engine", "aborted_at"}; None if there is none."""
        if not self.exists():
            return None
        with self._db() as db:
            row = db.execute("SELECT code, number, engine, aborted_at FROM aborted WHERE sha256 = ? "
                             "ORDER BY aborted_at DESC LIMIT 1", (sha256_hex,)).fetchone()
        return None if row is None else {"code": row[0], "number": row[1], "engine": row[2], "aborted_at": row[3]}

    def record_abort(self, sha256_hex: str, *, retrieval_id: str, engine: str, code: str,
                     number: int | float | None) -> None:
        """Keep that a run for this original was ended or refused (``ABORT_SCHEMA``); its index, if it has one,
        stays as it was. Only a code of ``ABORT_CODES`` and a number are kept."""
        if code not in ABORT_CODES or not (number is None or (isinstance(number, (int, float))
                                                              and not isinstance(number, bool))):
            raise ValueError("an abort is kept only as one of the fixed codes and a number")
        with self._db(create=True) as db:
            db.execute("INSERT OR REPLACE INTO aborted VALUES (?,?,?,?,?,?)",
                       (sha256_hex, retrieval_id, engine, code, number, _now()))

    def aborted_retrievals(self) -> list[tuple[str, str]]:
        """(sha256, retrieval_id) of every kept abort (``rebuild`` checks that their originals are still there)."""
        if not self.exists():
            return []
        with self._db() as db:
            return [tuple(row) for row in db.execute("SELECT sha256, retrieval_id FROM aborted ORDER BY 1, 2")]

    def add_capture(self, sha256_hex: str, capture: dict) -> bool:
        with self._db() as db:
            return db.execute("INSERT OR IGNORE INTO captures VALUES (?,?,?,?,?)",
                              (sha256_hex, capture["retrieval_id"], capture["provider"], capture["record_kind"],
                               capture["record_id"])).rowcount == 1

    def replace(self, sha256_hex: str, *, document: dict, chunks: list, capture: dict) -> None:
        """Atomically replace the derived data of one original (no duplicates on repeat)."""
        with self._db(create=True) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                known = [r[0] for r in db.execute("SELECT retrieval_id FROM captures WHERE sha256 = ?", (sha256_hex,))]
                kept = db.execute("SELECT retrieval_id, provider, record_kind, record_id FROM captures "
                                  "WHERE sha256 = ?", (sha256_hex,)).fetchall()
                db.execute("DELETE FROM chunks WHERE sha256 = ?", (sha256_hex,))
                db.execute("DELETE FROM documents WHERE sha256 = ?", (sha256_hex,))
                db.execute("DELETE FROM aborted WHERE sha256 = ?", (sha256_hex,))   # this run was not ended
                db.execute("INSERT INTO documents VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                           (sha256_hex, document["content_type"], document["format"], document["engine"],
                            document["engine_version"], document["status"], json.dumps(document["warnings"]),
                            document["byte_basis"], document["pages"], json.dumps(document["configuration"],
                                                                                   sort_keys=True),
                            document["processing_digest"], len(chunks), _now(), document.get("duration_seconds")))
                for row in kept:
                    db.execute("INSERT INTO captures VALUES (?,?,?,?,?)", (sha256_hex, *row))
                if capture["retrieval_id"] not in known:
                    db.execute("INSERT INTO captures VALUES (?,?,?,?,?)",
                               (sha256_hex, capture["retrieval_id"], capture["provider"], capture["record_kind"],
                                capture["record_id"]))
                for c in chunks:
                    db.execute("INSERT INTO chunks (chunk_id, sha256, sequence, text, headings, heading_path, pages, "
                               "kinds, text_start, text_end, byte_start, byte_end) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                               (c.chunk_id, sha256_hex, c.sequence, c.text, json.dumps(list(c.headings)),
                                " > ".join(c.headings), json.dumps(list(c.pages)), json.dumps(list(c.kinds)),
                                c.text_start, c.text_end, *(c.byte_range or (None, None))))
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise

    def secure(self) -> bool:
        """Whether a removal overwrites the full-text entries of what it removes at once (``SECURE``): from the
        creation of the index, or since its one conversion (``make_secure``)."""
        if not self.exists():
            return True
        with self._db() as db:
            return db.execute(SECURE).fetchone() is not None

    def make_secure(self) -> bool:
        """The one conversion of an index made before Paket 11: 'secure-delete' on and one 'optimize', in one write
        transaction, so the entries deleted before are merged out of the file. As long as an index is not
        converted, no indexed original is removed from it (``remove_capture``, ``remove_documents`` call this first
        when they remove one, and report it). It takes as long as one rewrite of the whole full-text index (about
        three minutes at 100,000 documents); the caller holds the exclusive deletion lock (it is a step of a
        deletion). Returns whether it converted the index now."""
        if not self.exists():
            return False
        with self._db() as db:
            return self._make_secure(db)

    @staticmethod
    def _make_secure(db) -> bool:
        if db.execute(SECURE).fetchone() is not None:
            return False
        _secure_needed()
        db.execute("BEGIN IMMEDIATE")       # (run twice by two removals at once, it would only cost the time again)
        try:
            db.execute(SECURE_ON)
            db.execute("INSERT INTO chunks_fts(chunks_fts) VALUES ('optimize')")
            db.execute("COMMIT")
        except BaseException:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        return True

    @staticmethod
    def _indexed(db, sha256s) -> bool:
        """Whether any of these originals has a document row here: then its text is or was in the full-text table,
        and the index is converted before anything of it is removed. An index that holds none of them is left as
        it is (a public deletion does not convert every workspace's index)."""
        return any(db.execute("SELECT 1 FROM documents WHERE sha256 = ?", (sha,)).fetchone() for sha in sha256s)

    @staticmethod
    def _step(db, work):
        """Run ``work()`` in one write transaction (BEGIN IMMEDIATE) whose COMMIT shuts readers out only briefly (see
        ``COMMIT_WAITS``): a commit that the reads in progress hold up longer is rolled back and the whole step runs
        again after ``PAUSE_SECONDS``, as is a write lock another writer holds longer than ``TIMEOUT_SECONDS``. Gives
        up with SQLite's error once ``GIVE_UP_SECONDS`` have passed. ``work`` must do the same whenever it runs again
        (a rolled-back step left nothing behind). Returns what the committed ``work()`` returned."""
        attempt, first = 0, None
        while True:
            begun = committing = False
            try:
                db.execute("BEGIN IMMEDIATE")
                begun = True
                result = work()
                committing = True
                db.execute(f"PRAGMA busy_timeout = {round(COMMIT_WAITS[min(attempt, len(COMMIT_WAITS) - 1)] * 1000)}")
                try:
                    db.execute("COMMIT")
                finally:
                    db.execute(f"PRAGMA busy_timeout = {TIMEOUT_SECONDS * 1000}")
                return result
            except sqlite3.OperationalError as error:
                if db.in_transaction:
                    db.execute("ROLLBACK")      # also ends the PENDING lock a refused commit keeps
                # Only a refused write lock or commit runs again; any other error (also a lock a statement of
                # ``work`` could not get) is raised as before.
                if getattr(error, "sqlite_errorcode", None) != sqlite3.SQLITE_BUSY or (begun and not committing):
                    raise
                first = time.monotonic() if first is None else first
                if time.monotonic() - first >= GIVE_UP_SECONDS:
                    raise
                attempt += 1
                time.sleep(PAUSE_SECONDS)       # the readers (and a waiting writer) get the file now
            except BaseException:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise

    @staticmethod
    def _remove_chunks(db, sha256_hex: str) -> int:
        """Every chunk of one original (its full-text entries and vectors with it), in steps (``_step``) of about
        ``STEP_SECONDS`` each. Only on a secure index (``SECURE``): there a deleted row leaves nothing behind."""
        if db.execute(SECURE).fetchone() is None and \
                db.execute("SELECT 1 FROM chunks WHERE sha256 = ? LIMIT 1", (sha256_hex,)).fetchone():
            raise RuntimeError("the document index is not converted; nothing is removed from it before")
        removed = 0
        # The pages a step changes stay in memory until its COMMIT instead of being written out early once they
        # outgrow the page cache: writing out early takes the exclusive lock, and from then on no reader of the file
        # gets in until the step ends (one row of a large full-text index on a cold cache can take seconds; review
        # of part A, finding B2). A step changes few pages, so its memory stays small.
        db.execute("PRAGMA cache_spill = OFF")

        def some_rows():        # at least one row per transaction, then until the step's time is up
            began, count = time.monotonic(), 0
            while True:
                row = db.execute("SELECT id FROM chunks WHERE sha256 = ? LIMIT 1", (sha256_hex,)).fetchone()
                if row is None:
                    return count, True
                count += db.execute("DELETE FROM chunks WHERE id = ?", (row[0],)).rowcount
                if time.monotonic() - began >= STEP_SECONDS:
                    return count, False
        while True:
            count, done = DocumentIndex._step(db, some_rows)
            removed += count
            if done:
                return removed
            time.sleep(PAUSE_SECONDS)   # whoever waits for the file gets it now

    def remove_capture(self, retrieval_id: str) -> dict:
        """Forget one retrieval; a document with no remaining capture is removed with its chunks (chunks first,
        in small transactions; then the capture, its aborted runs and the document row in one). ``converted``:
        whether this call converted the index first (``make_secure``)."""
        if not self.exists():
            return {"captures": 0, "documents": 0, "converted": False}
        with self._db() as db:
            # The documents this retrieval alone holds. Their chunks go first: while the capture is still there a
            # stopped removal is found again by the same retrieval.
            alone = [r[0] for r in db.execute(
                "SELECT DISTINCT sha256 FROM captures c WHERE retrieval_id = ? AND NOT EXISTS (SELECT 1 FROM captures "
                "o WHERE o.sha256 = c.sha256 AND o.retrieval_id <> c.retrieval_id) ORDER BY sha256", (retrieval_id,))]
            converted = self._make_secure(db) if self._indexed(db, alone) else False
            for sha in alone:
                self._remove_chunks(db, sha)

            def rows():
                removed = db.execute("DELETE FROM captures WHERE retrieval_id = ?", (retrieval_id,)).rowcount
                db.execute("DELETE FROM aborted WHERE retrieval_id = ?", (retrieval_id,))
                documents = 0
                for sha in alone:
                    # The whole row goes even if a capture came meanwhile (only possible for a writer without the
                    # deletion lock): its chunks are gone, so it must not stay as an indexed document.
                    documents += db.execute("DELETE FROM documents WHERE sha256 = ?", (sha,)).rowcount
                return removed, documents
            removed, documents = self._step(db, rows)       # one transaction, its commit as short as a step's
        return {"captures": removed, "documents": documents, "converted": converted}

    def remove_documents(self, sha256s) -> dict:
        """Forget originals whole, whatever retrieval holds them: their chunks (full-text entries and vectors
        with them) in small transactions, then per original its aborted runs, captures and document row in one.
        ``converted``: whether this call converted the index first (``make_secure``). The caller holds the
        exclusive deletion lock."""
        shas = sorted(set(sha256s))
        if not self.exists():
            return {"documents": 0, "captures": 0, "chunks": 0, "converted": False}
        documents = captures = chunks = 0
        with self._db() as db:
            converted = self._make_secure(db) if self._indexed(db, shas) else False
            for sha in shas:
                chunks += self._remove_chunks(db, sha)

                def rows(sha=sha):
                    db.execute("DELETE FROM aborted WHERE sha256 = ?", (sha,))
                    return (db.execute("DELETE FROM captures WHERE sha256 = ?", (sha,)).rowcount,
                            db.execute("DELETE FROM documents WHERE sha256 = ?", (sha,)).rowcount)
                gone = self._step(db, rows)     # one transaction per original, its commit as short as a step's
                captures, documents = captures + gone[0], documents + gone[1]
        return {"documents": documents, "captures": captures, "chunks": chunks, "converted": converted}

    def holds_any(self, sha256s) -> list[str]:
        """Which of these originals the index still holds anything of (a document row, a capture, a chunk or an
        aborted run), asked by key."""
        if not self.exists():
            return []
        found = []
        with self._db() as db:
            for sha in sorted(set(sha256s)):
                if any(db.execute(f"SELECT 1 FROM {table} WHERE sha256 = ? LIMIT 1", (sha,)).fetchone()
                       for table in ("documents", "captures", "chunks", "aborted")):
                    found.append(sha)
        return found

    def rebuild_fts(self) -> str:
        with self._db() as db:
            db.execute("INSERT INTO chunks_fts(chunks_fts) VALUES ('rebuild')")
            db.execute("INSERT INTO chunks_fts(chunks_fts) VALUES ('integrity-check')")
        return "ok"

    # -- reading -----------------------------------------------------------------------
    def documents(self) -> list[dict]:
        if not self.exists():
            return []
        with self._db() as db:
            rows = db.execute("SELECT sha256, content_type, format, engine, engine_version, status, warnings, "
                              "byte_basis, pages, configuration, processing_digest, chunk_count, processed_at, "
                              "duration_seconds FROM documents ORDER BY processed_at, sha256").fetchall()
            captures = {}
            for sha, rid, provider, kind, record in db.execute(
                    "SELECT sha256, retrieval_id, provider, record_kind, record_id FROM captures ORDER BY retrieval_id"):
                captures.setdefault(sha, []).append({"retrieval_id": rid, "provider": provider,
                                                     "record_kind": kind, "record_id": record})
        keys = ("sha256", "content_type", "format", "engine", "engine_version", "status", "warnings", "byte_basis",
                "pages", "configuration", "processing_digest", "chunk_count", "processed_at", "duration_seconds")
        out = []
        for row in rows:
            item = dict(zip(keys, row))
            item["warnings"], item["configuration"] = json.loads(item["warnings"]), json.loads(item["configuration"])
            item["captures"] = captures.get(item["sha256"], [])
            out.append(item)
        return out

    def chunks(self, sha256_hex: str) -> list[dict]:
        with self._db() as db:
            return [{"chunk_id": r[0], "sequence": r[1], "text": r[2], "headings": json.loads(r[3]),
                     "pages": json.loads(r[4]), "kinds": json.loads(r[5])}
                    for r in db.execute("SELECT chunk_id, sequence, text, headings, pages, kinds FROM chunks "
                                        "WHERE sha256 = ? ORDER BY sequence", (sha256_hex,))]

    def chunk_locations(self, sha256_hex: str) -> list[dict]:
        """Every chunk of one document with its stored text and byte ranges (None if absent)."""
        if not self.exists():
            return []
        with self._db() as db:
            return [{"chunk_id": r[0], "sequence": r[1], "text": r[2], "text_start": r[3], "text_end": r[4],
                     "byte_start": r[5], "byte_end": r[6]}
                    for r in db.execute("SELECT chunk_id, sequence, text, text_start, text_end, byte_start, byte_end "
                                        "FROM chunks WHERE sha256 = ? ORDER BY sequence", (sha256_hex,))]

    def chunk_window(self, chunk_id: str, *, around: int = 1) -> dict | None:
        """One chunk with all stored location fields and its ``around`` neighbours in the
        same document (``previous`` / ``next``, in sequence order); None if unknown."""
        if not self.exists():
            return None
        columns = ("chunk_id", "sha256", "sequence", "text", "headings", "pages", "kinds", "text_start", "text_end",
                   "byte_start", "byte_end")
        select = "SELECT " + ", ".join(columns) + " FROM chunks "

        def row(r):
            item = dict(zip(columns, r))
            for key in ("headings", "pages", "kinds"):
                item[key] = json.loads(item[key])
            return item

        with self._db() as db:
            found = db.execute(select + "WHERE chunk_id = ?", (chunk_id,)).fetchone()
            if found is None:
                return None
            chunk = row(found)
            near = [row(r) for r in db.execute(select + "WHERE sha256 = ? AND sequence BETWEEN ? AND ? ORDER BY sequence",
                                               (chunk["sha256"], chunk["sequence"] - around, chunk["sequence"] + around))]
        document = next((d for d in self.documents() if d["sha256"] == chunk["sha256"]), {})
        return {"chunk": chunk, "document": document,
                "previous": [c for c in near if c["sequence"] < chunk["sequence"]],
                "next": [c for c in near if c["sequence"] > chunk["sequence"]]}

    def search(self, expression: str, *, limit: int, provider: str | None = None, offset: int = 0,
               only=None, without=()) -> list[Hit]:
        """BM25-ranked chunks for a safe ``fts_query`` expression (most relevant first);
        ``offset`` pages through the same deterministic order. ``only``: rank the chunks of these originals
        (SHA-256) alone; ``without``: leave these out. Both act in the query, before ``limit``."""
        if not self.exists() or (only is not None and not only):
            return []
        sql = ("SELECT c.chunk_id, c.sha256, bm25(chunks_fts, 1.0, 0.5), "
               "snippet(chunks_fts, 0, '[', ']', ' … ', 18), c.text, c.headings, c.pages, c.kinds, "
               "c.text_start, c.text_end, c.byte_start, c.byte_end "
               "FROM chunks_fts JOIN chunks c ON c.id = chunks_fts.rowid WHERE chunks_fts MATCH ?")
        params: list = [expression]
        if provider:
            sql += " AND EXISTS (SELECT 1 FROM captures p WHERE p.sha256 = c.sha256 AND p.provider = ?)"
            params.append(provider)
        for members, test in ((only, "IN"), (without or None, "NOT IN")):
            if members is not None:
                sql += f" AND c.sha256 {test} ({', '.join('?' * len(members))})"
                params += sorted(members)
        sql += " ORDER BY bm25(chunks_fts, 1.0, 0.5), c.sha256, c.sequence LIMIT ? OFFSET ?"
        params += [limit, offset]
        with self._db() as db:
            try:
                rows = db.execute(sql, params).fetchall()
            except sqlite3.OperationalError:
                raise QueryError("the search query could not be processed") from None
        return self._hits(rows)

    def _hits(self, rows) -> list[Hit]:
        documents = {d["sha256"]: d for d in self.documents()}
        hits = []
        for r in rows:
            document = documents.get(r[1], {})
            hits.append(Hit(r[0], r[1], r[2], r[3], r[4], json.loads(r[5]), json.loads(r[6]), json.loads(r[7]),
                            r[8], r[9], [r[10], r[11]] if r[10] is not None else None,
                            {k: document.get(k) for k in ("format", "engine", "engine_version", "status",
                                                           "byte_basis", "content_type")},
                            document.get("captures", [])))
        return hits

    # -- embeddings --------------------------------------------------------------------
    def embedding_model(self) -> dict | None:
        if not self.exists():
            return None
        with self._db() as db:
            row = db.execute("SELECT model, digest, dimensions, description, created_at FROM embedding_model").fetchone()
            vectors = db.execute("SELECT count(*) FROM embeddings").fetchone()[0]
            chunks = db.execute("SELECT count(*) FROM chunks").fetchone()[0]
        if row is None:
            return {"model": None, "vectors": vectors, "chunks": chunks}
        return {"model": row[0], "digest": row[1], "dimensions": row[2], "description": json.loads(row[3]),
                "created_at": row[4], "vectors": vectors, "chunks": chunks}

    def use_embedding_model(self, info: dict, *, replace: bool = False) -> dict:
        """Keep file identity in ``digest`` and profile identity in the description.

        A matching legacy description is read without migration. Different or incomplete
        profiles require explicit replacement, which discards all old vectors atomically.
        """
        profile = checked_profile(info)
        if profile is None:
            raise ValueError("the embedding model profile is incomplete or inconsistent")
        with self._db(create=True) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT model, digest, dimensions, description FROM embedding_model").fetchone()
            matches = row is not None and model_matches(self._model_record(row), info)
            if row is not None and not matches:
                if not replace:
                    db.execute("ROLLBACK")
                    raise ValueError("this index holds vectors of another embedding model; use --replace to "
                                     "recompute them with the new model")
                db.execute("DELETE FROM embeddings")
            if not matches:
                db.execute("DELETE FROM embedding_model")
                description = {**info, "files_digest": info["digest"], "profile_digest": profile}
                db.execute("INSERT INTO embedding_model VALUES (1,?,?,?,?,?)",
                           (info["model"], info["digest"], info["dimensions"],
                            json.dumps(description, sort_keys=True), _now()))
            db.execute("COMMIT")
        return {}

    @staticmethod
    def _model_record(row) -> dict:
        return {"model": row[0], "digest": row[1], "dimensions": row[2], "description": json.loads(row[3])}

    def chunks_without_vectors(self, limit: int) -> list[tuple[int, str, str, str, str]]:
        """(row id, source sha256, heading path, text, chunk id) of chunks without a vector yet."""
        with self._db() as db:
            return db.execute("SELECT c.id, c.sha256, c.heading_path, c.text, c.chunk_id FROM chunks c "
                              "LEFT JOIN embeddings e ON e.chunk = c.id WHERE e.chunk IS NULL "
                              "ORDER BY c.sha256, c.sequence LIMIT ?", (limit,)).fetchall()

    def add_vectors(self, rows: list[tuple], *, model: dict) -> int:
        """Store vectors for the rows of ``chunks_without_vectors`` - (row, vector) with row the
        tuple it returned. A vector is stored only if that row id still holds the same chunk
        (chunk id, heading path, text): a chunk replaced meanwhile, whose row id SQLite may give
        to another chunk, is skipped."""
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT model, digest, dimensions, description FROM embedding_model").fetchone()
            if row is None or not model_matches(self._model_record(row), model):
                db.execute("ROLLBACK")
                raise ValueError("the embedding model of this index changed during the run")
            added = sum(db.execute("INSERT OR REPLACE INTO embeddings SELECT id, ? FROM chunks WHERE id = ? "
                                   "AND chunk_id = ? AND heading_path = ? AND text = ?",
                                   (vector, row[0], row[4], row[2], row[3])).rowcount for row, vector in rows)
            db.execute("COMMIT")
        return added

    def vectors(self, provider: str | None = None) -> tuple[list[int], list[bytes], list[str]]:
        """(chunk row ids, vectors, SHA-256 of each chunk's original), so that a caller can leave originals
        out before it ranks."""
        if not self.exists():
            return [], [], []
        sql = "SELECT e.chunk, e.vector, c.sha256 FROM embeddings e JOIN chunks c ON c.id = e.chunk"
        params: list = []
        if provider:
            sql += " WHERE EXISTS (SELECT 1 FROM captures p WHERE p.sha256 = c.sha256 AND p.provider = ?)"
            params.append(provider)
        with self._db() as db:
            rows = db.execute(sql + " ORDER BY e.chunk", params).fetchall()
        return [r[0] for r in rows], [r[1] for r in rows], [r[2] for r in rows]

    def vector_gaps(self) -> dict[str, int]:
        """Per original (SHA-256) the number of its chunks that have no vector yet."""
        if not self.exists():
            return {}
        with self._db() as db:
            return dict(db.execute("SELECT c.sha256, count(*) FROM chunks c LEFT JOIN embeddings e ON e.chunk = c.id "
                                   "WHERE e.chunk IS NULL GROUP BY c.sha256").fetchall())

    def hits_for(self, row_ids: list[int], scores: list[float]) -> list[Hit]:
        """Hits for chunk row ids in the given order, with the given scores."""
        if not row_ids:
            return []
        with self._db() as db:
            rows = {r[0]: r[1:] for r in db.execute(
                "SELECT id, chunk_id, sha256, text, headings, pages, kinds, text_start, text_end, byte_start, byte_end "
                f"FROM chunks WHERE id IN ({','.join('?' * len(row_ids))})", row_ids)}
        out = []
        for row_id, score in zip(row_ids, scores):
            if row_id in rows:
                r = rows[row_id]
                out.append((r[0], r[1], score, _lead(r[2]), r[2], *r[3:]))
        return self._hits(out)
