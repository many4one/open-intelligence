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
from open_intelligence.documents.embeddings import checked_profile, model_matches

FORMAT_VERSION = 2   # 2: embedding vectors (added to version-1 indexes on open)
MAX_QUERY_CHARS = 500
MAX_TERMS = 32

# Each format step is a list of statements, applied by ``_initialize`` inside one write transaction that
# also reads the version (#171): a script with its own BEGIN/COMMIT would let two connections both see an
# old version and both create the same tables.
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
"""

# Version 2: one embedding model per index and one normalized float32 vector per chunk.
# Vectors are derived from chunks and disappear with them (re-processing, deletion).
EMBEDDING_SCHEMA = """
CREATE TABLE embedding_model (singleton INTEGER PRIMARY KEY CHECK (singleton = 1), model TEXT NOT NULL,
    digest TEXT NOT NULL, dimensions INTEGER NOT NULL, description TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE embeddings (chunk INTEGER PRIMARY KEY REFERENCES chunks(id) ON DELETE CASCADE, vector BLOB NOT NULL);
"""


def _statements(script: str) -> list[str]:
    """The complete SQL statements of a script (a trigger body with inner semicolons stays one statement)."""
    statements, current = [], ""
    for line in script.splitlines(keepends=True):
        current += line
        if sqlite3.complete_statement(current):
            statements.append(current.strip())
            current = ""
    if current.strip():
        raise ValueError("incomplete statement in the document index schema")
    return statements


# (version reached, statements) in order; every step runs in the same transaction as the version check.
STEPS = ((1, _statements(SCHEMA)), (2, _statements(EMBEDDING_SCHEMA)))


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
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        db = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        try:
            db.execute("PRAGMA foreign_keys=ON")
            # Deleted rows are overwritten in the database file itself, not left in free pages (#163;
            # copies outside the file are not reached).
            db.execute("PRAGMA secure_delete=ON")
            db.execute("PRAGMA synchronous=FULL")
            if db.execute("PRAGMA user_version").fetchone()[0] != FORMAT_VERSION:
                self._initialize(db)
            row = db.execute("SELECT scope FROM partition WHERE singleton = 1").fetchone()
            if row is None or row[0] != self.scope:
                raise scopes.ScopeError("this document index belongs to another scope")
            yield db
        finally:
            db.close()

    def _initialize(self, db) -> None:
        """Create or upgrade the schema in one write transaction that reads the version itself (#171).

        Concurrent openers (two background jobs, a job and a page) wait for the write lock; the one that gets it
        second reads the finished version and changes nothing. A failure rolls everything back, so no
        half-created schema remains and the next open starts again from the stored version."""
        db.execute("BEGIN IMMEDIATE")
        try:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > FORMAT_VERSION or version < 0:
                raise ValueError("unsupported document index format")
            for reached, statements in STEPS:
                if version < reached:
                    for statement in statements:
                        db.execute(statement)
                    if reached == 1:
                        db.execute("INSERT INTO partition VALUES (1, ?)", (self.scope,))
                    db.execute(f"PRAGMA user_version = {int(reached)}")
                    version = reached
            db.execute("COMMIT")
        except BaseException:
            db.execute("ROLLBACK")
            raise

    # -- writing -----------------------------------------------------------------------
    def current(self, sha256_hex: str) -> dict | None:
        if not self.exists():
            return None
        with self._db() as db:
            row = db.execute("SELECT processing_digest, status, chunk_count, warnings FROM documents WHERE sha256 = ?",
                             (sha256_hex,)).fetchone()
        return None if row is None else {"processing_digest": row[0], "status": row[1], "chunk_count": row[2],
                                         "warnings": json.loads(row[3])}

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
            if documents:
                # FTS5 keeps deleted entries in its segments until they are merged: merge them now, so the
                # removed text is gone from the full-text tables too (secure_delete overwrites the freed pages).
                db.execute("INSERT INTO chunks_fts(chunks_fts) VALUES ('optimize')")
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

    def vectors(self, provider: str | None = None) -> tuple[list[int], list[bytes]]:
        if not self.exists():
            return [], []
        sql = "SELECT e.chunk, e.vector FROM embeddings e"
        params: list = []
        if provider:
            sql += (" JOIN chunks c ON c.id = e.chunk WHERE EXISTS (SELECT 1 FROM captures p "
                    "WHERE p.sha256 = c.sha256 AND p.provider = ?)")
            params.append(provider)
        with self._db() as db:
            rows = db.execute(sql + " ORDER BY e.chunk", params).fetchall()
        return [r[0] for r in rows], [r[1] for r in rows]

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
