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
# FTS5 knows 'secure-delete' from SQLite 3.42.0 on, but up to 3.46.0 deleting rows from an index of several segments
# in that mode damages the index (PRAGMA integrity_check: "malformed inverted index"; measured with the SQL of 34
# tests: 49 of 58 databases damaged with 3.45.1 to 3.46.0, none with 3.46.1, 3.47.0 or 3.55.0; fixed in 3.46.1,
# 2024-08-13). Owner decision of 20.12.2026: the document index needs 3.46.1. Checked before an index is made,
# converted, cleaned or anything is removed from it, also from an index made with a newer SQLite, with a message that
# names the need (review of part A, finding B3): an older library makes no document index, changes none and removes
# nothing from one (the deletion stays open). Reading and searching need no such version.
SECURE_SINCE = (3, 46, 1)

# Separator keys (#207 Paket 13, stage E; finding W3 of the review of the wait step). FTS5 keeps, for every leaf page of
# a segment, a separator key in ``chunks_fts_idx``: the shortest beginning of the page's first term that sorts after
# the page before. 'secure-delete' removes a deleted term from the page, but leaves that key as it is; a word that
# occurred only in removed chunks and stood first on a page stayed in plain text in the file (found at 100,000
# documents). So every step of a removal, before its COMMIT, writes what it deleted out to the segments ('flush'),
# finds the keys that may have stood for a removed term and puts the page's present first term in place of every key
# that is no longer its beginning (``_clean_separators``); the key of a page an incremental merge has dropped from the
# front of its segment (FTS5 keeps those too) goes. Inside the step's transaction: a stopped step leaves no
# such key behind, a committed one none either. Where a page does not look as FTS5 writes it, the step falls back to
# one 'rebuild' (the whole full-text table derived again from the chunks; slow on a large index, but it leaves no
# such key either).
# The terms of the removed rows come from FTS5's own tokenizer, in a database that lives in memory only.
# Consumed segments (correction 1 of Paket 13): an incremental merge copies its input segments into its output a few
# pages per write; an input it has taken over whole is marked empty in FTS5's structure record (first and last page
# 0), but its pages and keys stay in the file until that merge ends, which can be many writes later. 'secure-delete'
# overwrites a removed row in the output, where the merge put it; the copy in such a consumed input stayed, every
# word of it in plain text (also on the code before Paket 13). Nothing reads a consumed input (FTS5 skips a segment
# whose first page is 0, and deletes its pages itself when the merge ends), so every step of a removal deletes their
# pages and keys, a portion at a time (``_drop_consumed``), and a removal ends only when none is left: until then
# the original's document row is still there and the removal is open, like a stopped one.
# Keys left by removals before that change (owner decision of 20.12.2026, #207 Paket 13): an index whose removals ran
# without ``_clean_separators`` may still hold such keys, and consumed segments with removed text. It is cleaned once,
# like the conversion of Paket 11: as a reported step of its first removal of an indexed original, under the exclusive
# deletion lock, never on opening (``_clean_old_separators``). Every key is looked at, in the steps of a removal
# (``_step``: each about STEP_SECONDS, a pause between, so readers wait no longer than behind a removal); a key that
# is not the beginning of its page's present first term is replaced by that term, and a key of a page a merge has
# dropped goes. Consumed segments left before go with the steps of the removal itself (``_drop_consumed`` runs in
# every one). Where a page does not look as FTS5 writes it, the step derives the full-text table again ('rebuild'). The mark that it is done (``CLEANED``) is set in the transaction of
# its last step, so a cleanup that is killed starts again at the next removal; a new index has it from its creation,
# and 'rebuild' (``rebuild_fts``) sets it, since a table derived again holds no such key.
CLEANED = "SELECT 1 FROM chunks_fts_config WHERE k = 'oi-separators' AND v = 1"
CLEANED_ON = "INSERT OR REPLACE INTO chunks_fts_config (k, v) VALUES ('oi-separators', 1)"
_CLEAN_PORTION = 200                        # keys read in one statement of the one cleanup
TOKENIZE = "unicode61 remove_diacritics 2"
_TERMS = "oi_removed_terms"                 # the in-memory database a removal attaches
_SEGMENT_SHIFT = 37                         # FTS5: rowid of leaf (segid, pgno) in %_data = (segid << 37) + pgno
_STRUCTURE_ID = 10                          # FTS5: rowid of the structure record in %_data
_STRUCTURE_V2 = b"\xff\x00\x00\x01"        # FTS5: the mark of the second form of the structure record
_DROP_PORTION = 64                          # pages or keys of a consumed segment deleted in one statement

_DOCUMENT_COLUMNS = ("sha256, content_type, format, engine, engine_version, status, warnings, byte_basis, pages, "
                     "configuration, processing_digest, chunk_count, processed_at, duration_seconds")
_PORTION = 500   # SHA-256 named in one statement of ``documents_of``


def sqlite_version() -> tuple:
    return sqlite3.sqlite_version_info


def _varint(data: bytes, at: int) -> tuple[int, int]:
    """SQLite's varint (also FTS5's) at ``at``: its value and the position after it. IndexError past the end."""
    value = 0
    for _ in range(8):
        byte = data[at]
        at += 1
        value = (value << 7) | (byte & 0x7F)
        if not byte & 0x80:
            return value, at
    return (value << 8) | data[at], at + 1


def _secure_needed() -> None:
    if tuple(sqlite_version()) < SECURE_SINCE:
        raise RuntimeError("the document index needs SQLite 3.46.1 or newer (FTS5 'secure-delete': an older SQLite "
                           "can damage the index when it deletes from it); this Python uses "
                           f"SQLite {'.'.join(map(str, sqlite_version()))}. Nothing was made or removed")


def secure_delete_refusal() -> str | None:
    """Why this SQLite may not delete from the document index (``SECURE_SINCE``), or None. Lets a caller refuse
    early, before long work; the checks inside the index stay the binding ones."""
    try:
        _secure_needed()
    except RuntimeError as error:
        return str(error)
    return None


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
                                                              f"{CLEANED_ON};\n"  # and with no key of a removal before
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
                if db.execute("SELECT 1 FROM chunks WHERE sha256 = ? LIMIT 1", (sha256_hex,)).fetchone():
                    _secure_needed()    # its earlier chunks go from the full-text table: only with a safe SQLite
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
        _secure_needed()        # also for an index converted before: what follows removes from it
        if db.execute(SECURE).fetchone() is not None:
            return False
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
        ``STEP_SECONDS`` each. Only on a secure index (``SECURE``): there a deleted row is overwritten in its page.
        Older copies of cells that SQLite left in the unused space of a page when it rebuilt it are not reached
        (ADR-080 section 5, finding E1) until the store is compacted (``knowledge compact``)."""
        if db.execute(SECURE).fetchone() is None and \
                db.execute("SELECT 1 FROM chunks WHERE sha256 = ? LIMIT 1", (sha256_hex,)).fetchone():
            raise RuntimeError("the document index is not converted; nothing is removed from it before")
        _secure_needed()        # it writes to the full-text table ('flush', separator keys, consumed segments)
        removed = 0
        # The pages a step changes stay in memory until its COMMIT instead of being written out early once they
        # outgrow the page cache: writing out early takes the exclusive lock, and from then on no reader of the file
        # gets in until the step ends (one row of a large full-text index on a cold cache can take seconds; review
        # of part A, finding B2). A step changes few pages, so its memory stays small.
        db.execute("PRAGMA cache_spill = OFF")

        def some_rows():        # at least one row per transaction, then until the step's time is up
            began, gone = time.monotonic(), []
            while True:
                row = db.execute("SELECT id, text, heading_path FROM chunks WHERE sha256 = ? LIMIT 1",
                                 (sha256_hex,)).fetchone()
                if row is not None and db.execute("DELETE FROM chunks WHERE id = ?", (row[0],)).rowcount:
                    gone.append((row[1], row[2]))
                if row is None or time.monotonic() - began >= STEP_SECONDS:
                    # the separator keys of what the step removed, before its COMMIT (W3). The work of FTS5's
                    # 'secure-delete' moves from the COMMIT into the 'flush' here; the step commits as many rows as
                    # before. Then the copies in consumed segments; the removal is done only when none is left.
                    DocumentIndex._clean_separators(db, gone)
                    left = DocumentIndex._drop_consumed(db)
                    return len(gone), row is None and not left
        DocumentIndex._attach_terms(db)
        try:
            while True:
                count, done = DocumentIndex._step(db, some_rows)
                removed += count
                if done:
                    return removed
                time.sleep(PAUSE_SECONDS)   # whoever waits for the file gets it now
        finally:
            DocumentIndex._detach_terms(db)

    @staticmethod
    def _attach_terms(db) -> None:
        """An in-memory database with a contentless FTS5 table of the same tokenizer and its vocabulary: the terms
        of the rows a step removes, as FTS5 indexed them (``_clean_separators``). Outside any transaction."""
        db.execute(f"ATTACH DATABASE ':memory:' AS {_TERMS}")
        db.execute(f"CREATE VIRTUAL TABLE {_TERMS}.removed USING fts5(text, heading_path, content='', "
                   f"tokenize='{TOKENIZE}')")
        db.execute(f"CREATE VIRTUAL TABLE {_TERMS}.terms USING fts5vocab(removed, row)")

    @staticmethod
    def _detach_terms(db) -> None:
        if db.in_transaction:
            db.execute("ROLLBACK")
        db.execute(f"DETACH DATABASE {_TERMS}")

    @staticmethod
    def _clean_separators(db, gone) -> int:
        """Inside a step, after its rows (``gone``: their text and heading path) were deleted: no separator key of
        the full-text table may still be the beginning of a removed term unless it is the beginning of its page's
        present first term (see ``TOKENIZE``). -1: it fell back to 'rebuild'.

        Why it finds every such key: a key was written as the beginning of its page's first term T; FTS5 only
        changes it when the page goes empty. If T has been removed, the key is, in its segment, the greatest key
        not after T. So for every removed term and every segment that key is looked at; it is replaced when it is a
        beginning of the removed term (key and term carry the index's leading byte ``0``) and not of the page's
        present first term. The present first term itself is a valid key: it sorts after every term of the page
        before and not after the page's own terms. A key of a page that an incremental merge has already dropped
        from the front of its segment is read by nothing; it is deleted (``_trimmed``). Returned: keys replaced or
        deleted."""
        if not gone:
            return 0
        db.execute("INSERT INTO chunks_fts(chunks_fts) VALUES ('flush')")     # the deletions into the segments now
        db.executemany(f"INSERT INTO {_TERMS}.removed (text, heading_path) VALUES (?, ?)", gone)
        terms = [bytes(row[0]) for row in db.execute(
            f"SELECT CAST('0' || term AS BLOB) FROM {_TERMS}.terms ORDER BY 1")]
        db.execute(f"INSERT INTO {_TERMS}.removed (removed) VALUES ('delete-all')")
        if not terms:
            return 0
        segments, last = [], -1
        while (row := db.execute("SELECT segid FROM main.chunks_fts_idx WHERE segid > ? ORDER BY segid LIMIT 1",
                                 (last,)).fetchone()) is not None:
            last = row[0]
            segments.append(last)
        replaced = 0
        for segment in segments:
            keys = {}
            for term in terms:
                row = db.execute("SELECT term, pgno FROM main.chunks_fts_idx WHERE segid = ? AND term <= ? "
                                 "ORDER BY term DESC LIMIT 1", (segment, term)).fetchone()
                if row is not None and row[0] and term.startswith(bytes(row[0])):
                    keys[bytes(row[0])] = row[1]
            for key, pgno in keys.items():
                page = pgno >> 1                                            # pgno: page number << 1 | doclist flag
                first = DocumentIndex._first_term(db, segment, page)
                if first is None and DocumentIndex._trimmed(db, segment, page):
                    # a page an incremental merge has already taken over and dropped from the front of its segment:
                    # FTS5 starts every search in the segment at its first page that is left, so the key is read by
                    # nothing any more; it goes
                    db.execute("DELETE FROM main.chunks_fts_idx WHERE segid = ? AND term = ?", (segment, key))
                    replaced += 1
                    continue
                if first is None or first < key:
                    # not as FTS5 writes it: the table is derived again from the chunks that stay ('rebuild';
                    # 'optimize' would leave a table of one segment as it is)
                    db.execute("INSERT INTO chunks_fts(chunks_fts) VALUES ('rebuild')")
                    return -1
                if not first.startswith(key):
                    try:
                        db.execute("UPDATE main.chunks_fts_idx SET term = ? WHERE segid = ? AND term = ?",
                                   (first, segment, key))
                    except sqlite3.IntegrityError:          # the first term is a key already: not as FTS5 writes it
                        db.execute("INSERT INTO chunks_fts(chunks_fts) VALUES ('rebuild')")
                        return -1
                    replaced += 1
        return replaced

    @staticmethod
    def _consumed(db) -> list[int] | None:
        """The segments FTS5's structure record marks as consumed (first and last page 0: an incremental merge has
        taken them over whole and not yet ended) and that still have pages or keys in the file. None: the record does
        not look as FTS5 writes it (its form as SQLite's source describes it: a four-byte cookie, the mark of the
        second form if any, varints for the number of levels and segments and the write counter, the origin counter
        in the second form; per level the merge count and the number of its segments; per segment its id, first and
        last page, and five more varints in the second form)."""
        row = db.execute("SELECT block FROM main.chunks_fts_data WHERE id = ?", (_STRUCTURE_ID,)).fetchone()
        if row is None:
            return []
        block = row[0]
        if not isinstance(block, bytes) or len(block) < 4:
            return None
        try:
            at, second = 4, block[4:8] == _STRUCTURE_V2
            at += 4 if second else 0
            levels, at = _varint(block, at)
            total, at = _varint(block, at)
            _, at = _varint(block, at)
            if second:
                _, at = _varint(block, at)
            found, empty = 0, []
            for _ in range(levels):
                _, at = _varint(block, at)
                count, at = _varint(block, at)
                for _ in range(count):
                    segment, at = _varint(block, at)
                    first, at = _varint(block, at)
                    last, at = _varint(block, at)
                    for _ in range(5 if second else 0):
                        _, at = _varint(block, at)
                    found += 1
                    if first == 0 and last == 0:
                        empty.append(segment)
        except IndexError:
            return None
        if at != len(block) or found != total:
            return None
        return [segment for segment in empty if
                db.execute("SELECT 1 FROM main.chunks_fts_idx WHERE segid = ? LIMIT 1", (segment,)).fetchone() or
                db.execute("SELECT 1 FROM main.chunks_fts_data WHERE id BETWEEN ? AND ? LIMIT 1",
                           DocumentIndex._segment_ids(segment)).fetchone()]

    @staticmethod
    def _segment_ids(segment: int) -> tuple[int, int]:
        """The rowids in %_data of every page of ``segment`` (leaves and doclist indexes)."""
        return segment << _SEGMENT_SHIFT, ((segment + 1) << _SEGMENT_SHIFT) - 1

    @staticmethod
    def _drop_consumed(db) -> bool:
        """Inside a step: deletes the keys and pages of consumed segments (``_consumed``), a portion at a time, for
        about STEP_SECONDS (at least one portion). True: some are left for the next step. A record that does not look
        as FTS5 writes it makes the step derive the full-text table again ('rebuild'), which leaves no consumed
        segment."""
        segments = DocumentIndex._consumed(db)
        if segments is None:
            db.execute("INSERT INTO chunks_fts(chunks_fts) VALUES ('rebuild')")
            return False
        began = time.monotonic()
        for segment in segments:
            low, high = DocumentIndex._segment_ids(segment)
            for sql, values in (
                    ("DELETE FROM main.chunks_fts_idx WHERE segid = ? AND term IN (SELECT term FROM "
                     "main.chunks_fts_idx WHERE segid = ? LIMIT ?)", (segment, segment, _DROP_PORTION)),
                    ("DELETE FROM main.chunks_fts_data WHERE id IN (SELECT id FROM main.chunks_fts_data "
                     "WHERE id BETWEEN ? AND ? LIMIT ?)", (low, high, _DROP_PORTION))):
                while db.execute(sql, values).rowcount:
                    if time.monotonic() - began >= STEP_SECONDS:
                        return True
        return False

    @staticmethod
    def _trimmed(db, segment: int, page: int) -> bool:
        """Whether leaf ``page`` of ``segment`` is gone because it lies before the first leaf the segment still has
        (FTS5 drops the pages an incremental merge has consumed from the front of a segment and keeps their keys)."""
        base = segment << _SEGMENT_SHIFT
        if db.execute("SELECT 1 FROM main.chunks_fts_data WHERE id = ?", (base + page,)).fetchone() is not None:
            return False
        first = db.execute("SELECT min(id) FROM main.chunks_fts_data WHERE id BETWEEN ? AND ?",
                           (base, base + (1 << 31) - 1)).fetchone()[0]
        return first is not None and page < first - base

    @staticmethod
    def _first_term(db, segment: int, page: int) -> bytes | None:
        """The first term on leaf ``page`` of ``segment`` with the index's leading byte (FTS5's leaf format: two
        bytes offset of the first rowid, two bytes size of the leaf before its page index; the page index starts
        with the varint offset of the first term, which is stored whole as a varint length and its bytes). None if
        the page is missing or does not look so."""
        row = db.execute("SELECT block FROM main.chunks_fts_data WHERE id = ?",
                         ((segment << _SEGMENT_SHIFT) + page,)).fetchone()
        if row is None or not isinstance(row[0], bytes) or len(row[0]) < 4:
            return None
        block = row[0]
        leaf = int.from_bytes(block[2:4], "big")
        try:
            offset, _ = _varint(block, leaf)
            if not 4 <= offset < leaf:
                return None
            size, start = _varint(block, offset)
        except IndexError:
            return None
        if size == 0 or start + size > leaf:
            return None
        return block[start:start + size]

    @staticmethod
    def _clean_old_separators(db) -> bool:
        """The one cleanup of keys and consumed segments that removals before the cleaning of every step left (see
        ``CLEANED``). Returns whether it ran now. Every key of the full-text table is looked at once, in order of
        segment and key, in steps (``_step``); a step that is rolled back runs again from the same key. A key put in
        place of a stale one sorts after it (the page's first term after the removed one) and is looked at again
        later; then it is the beginning of its page's first term and stays."""
        _secure_needed()
        if db.execute(CLEANED).fetchone() is not None:
            return False
        db.execute("PRAGMA cache_spill = OFF")      # as in a removal: no exclusive lock before the COMMIT
        position = [(-1, b"")]                      # the last key looked at, after a committed step

        def portion():
            began, at = time.monotonic(), position[0]
            while True:
                rows = db.execute("SELECT segid, term, pgno FROM main.chunks_fts_idx WHERE (segid, term) > (?, ?) "
                                  "ORDER BY segid, term LIMIT ?", (*at, _CLEAN_PORTION)).fetchall()
                for segment, term, pgno in rows:
                    if at != position[0] and time.monotonic() - began >= STEP_SECONDS:
                        return at, False            # checked at every key (a page read can be slow), one key at least
                    key = bytes(term)
                    at = (segment, key)
                    if not key:
                        continue
                    page = pgno >> 1                                # pgno: page number << 1 | doclist flag
                    first = DocumentIndex._first_term(db, segment, page)
                    if first is None and DocumentIndex._trimmed(db, segment, page):
                        db.execute("DELETE FROM main.chunks_fts_idx WHERE segid = ? AND term = ?", (segment, key))
                        continue
                    if first is None or first < key:        # not as FTS5 writes it: derived again from the chunks
                        db.execute("INSERT INTO chunks_fts(chunks_fts) VALUES ('rebuild')")
                        db.execute(CLEANED_ON)
                        return at, True
                    if not first.startswith(key):
                        try:
                            db.execute("UPDATE main.chunks_fts_idx SET term = ? WHERE segid = ? AND term = ?",
                                       (first, segment, key))
                        except sqlite3.IntegrityError:      # the first term is a key already: not as FTS5 writes it
                            db.execute("INSERT INTO chunks_fts(chunks_fts) VALUES ('rebuild')")
                            db.execute(CLEANED_ON)
                            return at, True
                if len(rows) == _CLEAN_PORTION:
                    continue
                db.execute(CLEANED_ON)              # every key looked at: the mark, in the last step's transaction
                return at, True
        while True:
            at, done = DocumentIndex._step(db, portion)
            position[0] = at
            if done:
                return True
            time.sleep(PAUSE_SECONDS)       # whoever waits for the file gets it now

    def remove_capture(self, retrieval_id: str) -> dict:
        """Forget one retrieval; a document with no remaining capture is removed with its chunks (chunks first,
        in small transactions; then the capture, its aborted runs and the document row in one). ``converted``:
        whether this call converted the index first (``make_secure``)."""
        if not self.exists():
            return {"captures": 0, "documents": 0, "converted": False, "cleaned": False}
        with self._db() as db:
            # The documents this retrieval alone holds. Their chunks go first: while the capture is still there a
            # stopped removal is found again by the same retrieval.
            alone = [r[0] for r in db.execute(
                "SELECT DISTINCT sha256 FROM captures c WHERE retrieval_id = ? AND NOT EXISTS (SELECT 1 FROM captures "
                "o WHERE o.sha256 = c.sha256 AND o.retrieval_id <> c.retrieval_id) ORDER BY sha256", (retrieval_id,))]
            converted = self._make_secure(db) if self._indexed(db, alone) else False
            cleaned = self._clean_old_separators(db) if self._indexed(db, alone) else False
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
        return {"captures": removed, "documents": documents, "converted": converted, "cleaned": cleaned}

    def remove_documents(self, sha256s) -> dict:
        """Forget originals whole, whatever retrieval holds them: their chunks (full-text entries and vectors
        with them) in small transactions, then per original its aborted runs, captures and document row in one.
        ``converted``: whether this call converted the index first (``make_secure``). The caller holds the
        exclusive deletion lock."""
        shas = sorted(set(sha256s))
        if not self.exists():
            return {"documents": 0, "captures": 0, "chunks": 0, "converted": False, "cleaned": False}
        documents = captures = chunks = 0
        with self._db() as db:
            converted = self._make_secure(db) if self._indexed(db, shas) else False
            cleaned = self._clean_old_separators(db) if self._indexed(db, shas) else False
            for sha in shas:
                chunks += self._remove_chunks(db, sha)

                def rows(sha=sha):
                    db.execute("DELETE FROM aborted WHERE sha256 = ?", (sha,))
                    return (db.execute("DELETE FROM captures WHERE sha256 = ?", (sha,)).rowcount,
                            db.execute("DELETE FROM documents WHERE sha256 = ?", (sha,)).rowcount)
                gone = self._step(db, rows)     # one transaction per original, its commit as short as a step's
                captures, documents = captures + gone[0], documents + gone[1]
        return {"documents": documents, "captures": captures, "chunks": chunks, "converted": converted,
                "cleaned": cleaned}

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
            db.execute("BEGIN IMMEDIATE")
            try:
                db.execute("INSERT INTO chunks_fts(chunks_fts) VALUES ('rebuild')")
                if db.execute(SECURE).fetchone() is not None:   # a table derived again holds no key of a removal
                    db.execute(CLEANED_ON)
                db.execute("COMMIT")
            except BaseException:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise
            db.execute("INSERT INTO chunks_fts(chunks_fts) VALUES ('integrity-check')")
        return "ok"

    # -- reading -----------------------------------------------------------------------
    def documents(self) -> list[dict]:
        if not self.exists():
            return []
        with self._db() as db:
            rows = db.execute("SELECT " + _DOCUMENT_COLUMNS + " FROM documents ORDER BY processed_at, sha256").fetchall()
            captures = {}
            for sha, rid, provider, kind, record in db.execute(
                    "SELECT sha256, retrieval_id, provider, record_kind, record_id FROM captures ORDER BY retrieval_id"):
                captures.setdefault(sha, []).append({"retrieval_id": rid, "provider": provider,
                                                     "record_kind": kind, "record_id": record})
        return self._documents(rows, captures)

    def documents_of(self, sha256s) -> dict[str, dict]:
        """The rows of ``documents()`` for these originals alone, by SHA-256, read by key in portions (Paket 13,
        wert-listen-9: a search describes its hits without reading the whole table). Unknown ones are missing."""
        wanted = sorted(set(sha256s))
        if not wanted or not self.exists():
            return {}
        rows, captures = [], {}
        with self._db() as db:
            for start in range(0, len(wanted), _PORTION):
                portion = wanted[start:start + _PORTION]
                marks = ", ".join("?" * len(portion))
                rows += db.execute("SELECT " + _DOCUMENT_COLUMNS + f" FROM documents WHERE sha256 IN ({marks})",
                                   portion).fetchall()
                for sha, rid, provider, kind, record in db.execute(
                        "SELECT sha256, retrieval_id, provider, record_kind, record_id FROM captures "
                        f"WHERE sha256 IN ({marks}) ORDER BY retrieval_id", portion):
                    captures.setdefault(sha, []).append({"retrieval_id": rid, "provider": provider,
                                                         "record_kind": kind, "record_id": record})
        return {d["sha256"]: d for d in self._documents(rows, captures)}

    @staticmethod
    def _documents(rows, captures) -> list[dict]:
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
        document = self.documents_of([chunk["sha256"]]).get(chunk["sha256"], {})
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
        documents = self.documents_of(r[1] for r in rows)   # the rows of these hits alone (Paket 13, wert-listen-9)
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
