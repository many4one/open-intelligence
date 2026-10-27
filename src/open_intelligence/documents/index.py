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

from open_intelligence.data import scope as scopes

FORMAT_VERSION = 1
MAX_QUERY_CHARS = 500
MAX_TERMS = 32

SCHEMA = """
BEGIN IMMEDIATE;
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
COMMIT;
"""


class QueryError(ValueError):
    """A search query that cannot be used (empty or too long)."""


def fts_query(text: str, *, phrase: bool = False) -> str:
    """A safe FTS5 expression: every term or "quoted phrase" becomes a literal string, so
    user input can never inject FTS5 operators, column filters or syntax errors. Terms are
    combined with AND. Unbalanced quotes are treated as ordinary characters."""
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
    if len(parts) > MAX_TERMS:
        raise QueryError(f"search query has more than {MAX_TERMS} terms")
    return " ".join('"' + p.replace('"', '""') + '"' for p in parts)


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
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        db = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA synchronous=FULL")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                # the scope is validated (public or private:<32 hex>), so it is safe inside the script
                db.executescript(SCHEMA.replace("PRAGMA user_version = 1;",
                                                f"INSERT INTO partition VALUES (1, '{self.scope}');\n"
                                                "PRAGMA user_version = 1;"))
            elif version != FORMAT_VERSION:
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
            row = db.execute("SELECT processing_digest, status, chunk_count FROM documents WHERE sha256 = ?",
                             (sha256_hex,)).fetchone()
        return None if row is None else {"processing_digest": row[0], "status": row[1], "chunk_count": row[2]}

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

    def remove_capture(self, retrieval_id: str) -> dict:
        """Forget one retrieval; a document with no remaining capture is removed with its chunks."""
        if not self.exists():
            return {"captures": 0, "documents": 0}
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            shas = [r[0] for r in db.execute("SELECT sha256 FROM captures WHERE retrieval_id = ?", (retrieval_id,))]
            removed = db.execute("DELETE FROM captures WHERE retrieval_id = ?", (retrieval_id,)).rowcount
            documents = 0
            for sha in shas:
                if not db.execute("SELECT 1 FROM captures WHERE sha256 = ?", (sha,)).fetchone():
                    db.execute("DELETE FROM chunks WHERE sha256 = ?", (sha,))
                    documents += db.execute("DELETE FROM documents WHERE sha256 = ?", (sha,)).rowcount
            db.execute("COMMIT")
        return {"captures": removed, "documents": documents}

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

    def search(self, expression: str, *, limit: int, provider: str | None = None, offset: int = 0) -> list[Hit]:
        """BM25-ranked chunks for a safe ``fts_query`` expression (most relevant first);
        ``offset`` pages through the same deterministic order."""
        if not self.exists():
            return []
        sql = ("SELECT c.chunk_id, c.sha256, bm25(chunks_fts, 1.0, 0.5), "
               "snippet(chunks_fts, 0, '[', ']', ' … ', 18), c.text, c.headings, c.pages, c.kinds, "
               "c.text_start, c.text_end, c.byte_start, c.byte_end "
               "FROM chunks_fts JOIN chunks c ON c.id = chunks_fts.rowid WHERE chunks_fts MATCH ?")
        params: list = [expression]
        if provider:
            sql += " AND EXISTS (SELECT 1 FROM captures p WHERE p.sha256 = c.sha256 AND p.provider = ?)"
            params.append(provider)
        sql += " ORDER BY bm25(chunks_fts, 1.0, 0.5), c.sha256, c.sequence LIMIT ? OFFSET ?"
        params += [limit, offset]
        documents = {d["sha256"]: d for d in self.documents()}
        with self._db() as db:
            try:
                rows = db.execute(sql, params).fetchall()
            except sqlite3.OperationalError:
                raise QueryError("the search query could not be processed") from None
        hits = []
        for r in rows:
            document = documents.get(r[1], {})
            hits.append(Hit(r[0], r[1], r[2], r[3], r[4], json.loads(r[5]), json.loads(r[6]), json.loads(r[7]),
                            r[8], r[9], [r[10], r[11]] if r[10] is not None else None,
                            {k: document.get(k) for k in ("format", "engine", "engine_version", "status",
                                                           "byte_basis", "content_type")},
                            document.get("captures", [])))
        return hits
