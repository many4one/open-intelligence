"""Durable local store for retrieved source originals.

Layout: ``index.sqlite3`` (metadata) plus content-addressed files
``objects/<aa>/<bb>/<sha256>``. Identical bytes are stored once; every
retrieval keeps its own metadata row, so repeated downloads stay traceable.
Paths are derived only from validated SHA-256 hex, never from remote content.

Authorization comes from the local operator (``OperatorAuthority``). Stored
metadata, including source restrictions, can only narrow access, never grant it.
There is no automatic expiry. Deletion removes the logical record and, when no
other retrieval references the bytes, the object file; physical erasure on the
storage medium is not guaranteed.

The store knows nothing about provider schemas.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3
import uuid

from open_intelligence.core.foundation import Operation, SourceRestrictions, nonempty

FORMAT_VERSION = 1
DEFAULT_MAX_BYTES = 64 * 1024 * 1024
MAX_METADATA_BYTES = 256 * 1024
_HEX = re.compile(r"^[0-9a-f]{64}$")
_ID = re.compile(r"^[0-9a-f]{32}$")


class StoreError(Exception):
    """Static, safe failure codes (no SQL or path details)."""

    def __init__(self, code: str, detail: str = ""):
        self.code, self.detail = code, detail
        super().__init__(code if not detail else f"{code}: {detail}")


@dataclass(frozen=True)
class OperatorAuthority:
    """Local operator decision; never derived from remote content or stored metadata."""
    actor: str
    purpose: str
    operations: frozenset[Operation]
    basis: str

    def require(self, operation: Operation):
        if not (nonempty(self.actor) and nonempty(self.purpose) and nonempty(self.basis)
                and operation in self.operations):
            raise StoreError("denied", f"operator authority does not permit {operation.value}")


@dataclass(frozen=True)
class OriginalRecord:
    """Provider-independent description of one retrieved original."""
    content: bytes
    provider: str
    record_kind: str
    record_id: str
    source_url: str
    final_url: str
    retrieved_at: str
    content_type: str | None
    http_status: int | None
    metadata: dict


@dataclass(frozen=True)
class StoredRetrieval:
    retrieval_id: str
    sha256: str
    byte_length: int
    provider: str
    record_kind: str
    record_id: str
    source_url: str
    final_url: str
    retrieved_at: str
    stored_at: str
    content_type: str | None
    http_status: int | None
    restrictions: SourceRestrictions
    metadata: dict
    actor: str
    purpose: str

    def describe(self) -> dict:
        return {"retrieval_id": self.retrieval_id, "sha256": self.sha256,
                "byte_length": self.byte_length, "provider": self.provider,
                "record_kind": self.record_kind, "record_id": self.record_id,
                "source_url": self.source_url, "final_url": self.final_url,
                "retrieved_at": self.retrieved_at, "stored_at": self.stored_at,
                "content_type": self.content_type, "http_status": self.http_status,
                "restrictions": {"purpose": self.restrictions.purpose,
                                 "allowed_operations": sorted(o.value for o in self.restrictions.allowed_operations)},
                "metadata": self.metadata, "stored_by": self.actor, "purpose": self.purpose}


@dataclass(frozen=True)
class PutResult:
    retrieval: StoredRetrieval
    already_stored: bool  # identical bytes were already present and verified
    repaired: bool = False  # an existing object failed verification and was replaced


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _restrictions_json(r: SourceRestrictions) -> str:
    return json.dumps({"purpose": r.purpose, "allowed_operations": sorted(o.value for o in r.allowed_operations)},
                      sort_keys=True)


def _restrictions(raw: str) -> SourceRestrictions:
    data = json.loads(raw)
    return SourceRestrictions(data["purpose"], frozenset(Operation(o) for o in data["allowed_operations"]))


class OriginalStore:
    def __init__(self, directory, *, max_bytes: int = DEFAULT_MAX_BYTES, now=_now):
        self.directory = Path(directory)
        self.index = self.directory / "index.sqlite3"
        self.objects = self.directory / "objects"
        self.max_bytes = max_bytes
        self._now = now

    # -- infrastructure -------------------------------------------------
    def _object_path(self, digest: str) -> Path:
        if not _HEX.match(digest):
            raise StoreError("invalid_digest")
        return self.objects / digest[:2] / digest[2:4] / digest

    def _check_directory(self, create: bool):
        for path in (self.directory, self.index, self.objects):
            if path.is_symlink():
                raise StoreError("unsupported_path", "store paths must not be symbolic links")
        if not self.index.exists() and not create:
            raise StoreError("missing_store", "no store at this location")
        if create:
            self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            self.objects.mkdir(mode=0o700, exist_ok=True)

    @contextmanager
    def _db(self, *, create=False):
        self._check_directory(create)
        connection = None
        try:
            connection = sqlite3.connect(self.index, timeout=5, isolation_level=None)
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA synchronous=FULL")
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if version == 0 and create:
                connection.executescript("""
                    BEGIN IMMEDIATE;
                    CREATE TABLE objects (
                        sha256 TEXT PRIMARY KEY CHECK (length(sha256) = 64),
                        byte_length INTEGER NOT NULL CHECK (byte_length >= 0),
                        first_stored_at TEXT NOT NULL);
                    CREATE TABLE retrievals (
                        retrieval_id TEXT PRIMARY KEY,
                        sha256 TEXT NOT NULL REFERENCES objects(sha256),
                        provider TEXT NOT NULL, record_kind TEXT NOT NULL, record_id TEXT NOT NULL,
                        source_url TEXT NOT NULL, final_url TEXT NOT NULL,
                        retrieved_at TEXT NOT NULL, stored_at TEXT NOT NULL,
                        content_type TEXT, http_status INTEGER,
                        restrictions TEXT NOT NULL, metadata TEXT NOT NULL,
                        actor TEXT NOT NULL, purpose TEXT NOT NULL);
                    CREATE INDEX retrievals_record ON retrievals(provider, record_kind, record_id);
                    CREATE INDEX retrievals_object ON retrievals(sha256);
                    PRAGMA user_version = 1;
                    COMMIT;
                """)
            elif version != FORMAT_VERSION:
                raise StoreError("unsupported_format")
            yield connection
        except sqlite3.DatabaseError as error:
            raise StoreError("store_unavailable", type(error).__name__) from None
        finally:
            if connection is not None:
                connection.close()

    @staticmethod
    def _fsync_dir(path: Path):
        fd = os.open(path, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    def _read_object(self, digest: str, byte_length: int) -> bytes:
        path = self._object_path(digest)
        if path.is_symlink() or not path.is_file():
            raise StoreError("missing_original", "stored bytes are missing")
        content = path.read_bytes()
        if len(content) != byte_length or sha256(content).hexdigest() != digest:
            raise StoreError("integrity_failed", "stored bytes do not match the recorded SHA-256")
        return content

    def _write_object(self, content: bytes, digest: str) -> tuple[bool, bool]:
        """Return (already_present, repaired). Bytes are durable before any metadata refers to them."""
        path = self._object_path(digest)
        if path.is_file() and not path.is_symlink():
            try:
                self._read_object(digest, len(content))
                return True, False
            except StoreError:
                repaired = True
        else:
            repaired = False
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        temp = path.parent / f".tmp-{uuid.uuid4().hex}"
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            if sha256(temp.read_bytes()).hexdigest() != digest:
                raise StoreError("integrity_failed", "written bytes do not match")
            os.replace(temp, path)
            self._fsync_dir(path.parent)
        finally:
            if temp.exists():
                temp.unlink()
        return False, repaired

    @staticmethod
    def _row_to_retrieval(row) -> StoredRetrieval:
        (rid, digest, length, provider, kind, record_id, source_url, final_url, retrieved_at,
         stored_at, content_type, http_status, restrictions, metadata, actor, purpose) = row
        try:
            return StoredRetrieval(rid, digest, length, provider, kind, record_id, source_url, final_url,
                                   retrieved_at, stored_at, content_type, http_status,
                                   _restrictions(restrictions), json.loads(metadata), actor, purpose)
        except (ValueError, KeyError, TypeError):
            raise StoreError("corrupt_metadata", f"retrieval {rid}") from None

    _SELECT = ("SELECT r.retrieval_id, r.sha256, o.byte_length, r.provider, r.record_kind, r.record_id, "
               "r.source_url, r.final_url, r.retrieved_at, r.stored_at, r.content_type, r.http_status, "
               "r.restrictions, r.metadata, r.actor, r.purpose FROM retrievals r JOIN objects o USING (sha256)")

    def _permitted(self, retrieval: StoredRetrieval, authority: OperatorAuthority, operation: Operation,
                   current: SourceRestrictions | None):
        """Stored and current trusted restrictions both apply; neither grants anything."""
        for restriction in (retrieval.restrictions, current):
            if restriction is not None and not restriction.permits(authority.purpose, operation):
                raise StoreError("restricted", f"source restrictions do not permit {operation.value} "
                                               f"for purpose '{authority.purpose}'")

    # -- public operations ----------------------------------------------
    def put(self, record: OriginalRecord, *, restrictions: SourceRestrictions,
            authority: OperatorAuthority) -> PutResult:
        authority.require(Operation.PERSIST)
        if not isinstance(restrictions, SourceRestrictions) or not restrictions.permits(authority.purpose, Operation.PERSIST):
            raise StoreError("restricted", "source restrictions do not permit storage for this purpose")
        if not isinstance(record.content, bytes):
            raise StoreError("invalid_record", "content must be bytes")
        if len(record.content) > self.max_bytes:
            raise StoreError("too_large", f"{len(record.content)} bytes exceeds store limit {self.max_bytes}")
        for name in ("provider", "record_kind", "record_id", "source_url", "final_url", "retrieved_at"):
            value = getattr(record, name)
            if not nonempty(value) or len(value) > 2048:
                raise StoreError("invalid_record", f"missing or oversized {name}")
        metadata = json.dumps(record.metadata, sort_keys=True, ensure_ascii=True)
        if len(metadata) > MAX_METADATA_BYTES:
            raise StoreError("invalid_record", "metadata too large")
        digest = sha256(record.content).hexdigest()
        with self._db(create=True) as db:
            already, repaired = self._write_object(record.content, digest)
            rid, stored_at = uuid.uuid4().hex, self._now()
            db.execute("BEGIN IMMEDIATE")
            db.execute("INSERT OR IGNORE INTO objects(sha256, byte_length, first_stored_at) VALUES (?,?,?)",
                       (digest, len(record.content), stored_at))
            db.execute("INSERT INTO retrievals VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       (rid, digest, record.provider, record.record_kind, record.record_id, record.source_url,
                        record.final_url, record.retrieved_at, stored_at, record.content_type,
                        record.http_status, _restrictions_json(restrictions), metadata,
                        authority.actor, authority.purpose))
            db.execute("COMMIT")  # durable commit point (synchronous=FULL)
            row = db.execute(self._SELECT + " WHERE r.retrieval_id = ?", (rid,)).fetchone()
        return PutResult(self._row_to_retrieval(row), already and not repaired, repaired)

    def resolve(self, prefix: str, *, authority: OperatorAuthority) -> StoredRetrieval:
        authority.require(Operation.READ)
        if not re.fullmatch(r"[0-9a-f]{6,32}", prefix or ""):
            raise StoreError("invalid_id", "use at least 6 hex characters of a retrieval id")
        with self._db() as db:
            rows = db.execute(self._SELECT + " WHERE r.retrieval_id LIKE ? LIMIT 2", (prefix + "%",)).fetchall()
        if not rows:
            raise StoreError("not_found", "no stored retrieval with this id")
        if len(rows) > 1:
            raise StoreError("ambiguous_id", "id prefix matches more than one retrieval")
        return self._row_to_retrieval(rows[0])

    def list(self, *, authority: OperatorAuthority, provider: str | None = None) -> list[StoredRetrieval]:
        authority.require(Operation.READ)
        with self._db() as db:
            if provider:
                rows = db.execute(self._SELECT + " WHERE r.provider = ? ORDER BY r.stored_at, r.retrieval_id",
                                  (provider,)).fetchall()
            else:
                rows = db.execute(self._SELECT + " ORDER BY r.stored_at, r.retrieval_id").fetchall()
        return [self._row_to_retrieval(row) for row in rows]

    def latest(self, provider: str, record_kind: str, record_id: str, *,
               authority: OperatorAuthority) -> StoredRetrieval | None:
        authority.require(Operation.READ)
        with self._db(create=True) as db:
            row = db.execute(self._SELECT + " WHERE r.provider=? AND r.record_kind=? AND r.record_id=? "
                             "ORDER BY r.retrieved_at DESC LIMIT 1", (provider, record_kind, record_id)).fetchone()
        return self._row_to_retrieval(row) if row else None

    def read(self, retrieval_id: str, *, authority: OperatorAuthority,
             current: SourceRestrictions | None = None) -> tuple[StoredRetrieval, bytes]:
        retrieval = self.resolve(retrieval_id, authority=authority)
        self._permitted(retrieval, authority, Operation.READ, current)
        return retrieval, self._read_object(retrieval.sha256, retrieval.byte_length)

    def check(self, retrieval: StoredRetrieval, operation: Operation, *, authority: OperatorAuthority,
              current: SourceRestrictions | None = None):
        """Raise unless the operator and both stored and current restrictions permit ``operation``."""
        authority.require(operation)
        self._permitted(retrieval, authority, operation, current)

    def verify(self, *, authority: OperatorAuthority, retrieval_id: str | None = None) -> list[tuple[StoredRetrieval, str]]:
        """Return (retrieval, 'ok' | failure code) for one or all retrievals."""
        items = [self.resolve(retrieval_id, authority=authority)] if retrieval_id else self.list(authority=authority)
        results = []
        for item in items:
            try:
                self._read_object(item.sha256, item.byte_length)
                results.append((item, "ok"))
            except StoreError as error:
                results.append((item, error.code))
        return results

    def delete(self, retrieval_id: str, *, authority: OperatorAuthority,
               current: SourceRestrictions | None = None) -> bool:
        """Delete one retrieval record; returns True if the object file was removed too."""
        authority.require(Operation.DELETE)
        retrieval = self.resolve(retrieval_id, authority=authority)
        self._permitted(retrieval, authority, Operation.DELETE, current)
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM retrievals WHERE retrieval_id = ?", (retrieval.retrieval_id,))
            remaining = db.execute("SELECT count(*) FROM retrievals WHERE sha256 = ?",
                                   (retrieval.sha256,)).fetchone()[0]
            if not remaining:
                db.execute("DELETE FROM objects WHERE sha256 = ?", (retrieval.sha256,))
            db.execute("COMMIT")
        if not remaining:
            path = self._object_path(retrieval.sha256)
            if path.is_file() and not path.is_symlink():
                path.unlink()
            return True
        return False
