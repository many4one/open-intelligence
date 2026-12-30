"""Durable local store for retrieved source originals.

Layout: ``index.sqlite3`` (metadata) plus content-addressed files
``objects/<aa>/<bb>/<sha256>``. Identical bytes are stored once; every
retrieval keeps its own metadata row, so repeated downloads stay traceable.
Paths are derived only from validated SHA-256 hex, never from remote content.

Authorization comes from the local operator (``OperatorAuthority``). Stored
metadata, including source restrictions, can only narrow access, never grant it.
The current trusted restrictions of a source (ADR-067) come from the ``SourceRules``
the store is built with; the store applies them on every read, check and deletion,
so no caller can leave them out.
There is no automatic expiry. Deletion removes the logical record and, when no
other retrieval references the bytes, the object file; physical erasure on the
storage medium is not guaranteed.

Scope (format 2): each store directory is one partition with a fixed scope, recorded
when it is created (``open_intelligence.data.scope``). Opening it with another scope
fails. Every row carries its scope and every query filters on it. A PUBLIC partition
only accepts providers from the trusted public-source list given by the caller.
Stores of format 1 are upgraded in place: the scope column is added and every
existing retrieval becomes ``unclassified``. Unclassified retrievals are invisible to
normal operations until the operator classifies them (``classify_public``); bytes and
metadata are kept unchanged.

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
from typing import Protocol
import uuid

from open_intelligence.core.foundation import Operation, SourceRestrictions, nonempty
from open_intelligence.data import scope as scopes, sqlite_busy, sqlite_schema

FORMAT_VERSION = 2
# Provider of a file the operator imports into a private workspace (``acquisition.common``): never a public
# source. The protection decision reads it here, so ``data/`` needs nothing from the modules above it.
LOCAL_FILE = "local-file"
DEFAULT_MAX_BYTES = 64 * 1024 * 1024
MAX_METADATA_BYTES = 256 * 1024
_HEX = re.compile(r"^[0-9a-f]{64}$")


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
    scope: str

    def describe(self) -> dict:
        return {"retrieval_id": self.retrieval_id, "sha256": self.sha256,
                "byte_length": self.byte_length, "provider": self.provider,
                "record_kind": self.record_kind, "record_id": self.record_id,
                "source_url": self.source_url, "final_url": self.final_url,
                "retrieved_at": self.retrieved_at, "stored_at": self.stored_at,
                "content_type": self.content_type, "http_status": self.http_status,
                "restrictions": {"purpose": self.restrictions.purpose,
                                 "allowed_operations": sorted(o.value for o in self.restrictions.allowed_operations)},
                "metadata": self.metadata, "stored_by": self.actor, "purpose": self.purpose,
                "scope": self.scope}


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


_SCOPE_CHECK = ("CHECK (scope = 'public' OR scope = 'unclassified' OR "
                "(scope GLOB 'private:*' AND length(scope) = 40))")
_V2_TABLES = """
    CREATE TABLE partition (
        singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
        scope TEXT NOT NULL, created_at TEXT NOT NULL, upgraded_from INTEGER);
    CREATE TABLE scope_events (
        event_id TEXT PRIMARY KEY, retrieval_id TEXT NOT NULL, from_scope TEXT NOT NULL,
        to_scope TEXT NOT NULL, actor TEXT NOT NULL, purpose TEXT NOT NULL, basis TEXT NOT NULL,
        at TEXT NOT NULL);
"""


@dataclass(frozen=True)
class Disclosure:
    """Whether an original may be passed on in full (Weitergabe), and why.
    ``full``: in full (an official source, no prohibition). ``barred``: never in full, not even with
    the operator's permission (the source's terms or a mark on the stored original). Neither: excerpts,
    unless the operator records a permission for the compared text."""
    full: bool
    barred: bool
    reason: str

    def __post_init__(self):
        if self.full and self.barred:
            raise ValueError("an original cannot be both passed on in full and barred from it")


class SourceRules(Protocol):
    """The rules of the sources, given to the store from outside (the store knows no providers)."""

    def current(self, retrieval: StoredRetrieval) -> SourceRestrictions | None:
        """The current trusted restrictions of the retrieval's source (None = none configured).
        They apply in addition to the stored ones; neither grants anything."""

    def disclosure(self, retrieval: StoredRetrieval) -> Disclosure:
        """What the source and the stored retrieval say about passing the original on in full."""


class _CreateOnly:
    """Rules of a store that is only created, never read (a new workspace partition)."""

    def current(self, retrieval: StoredRetrieval) -> SourceRestrictions | None:
        raise StoreError("no_rules", "this store was opened without source rules")

    def disclosure(self, retrieval: StoredRetrieval) -> Disclosure:
        raise StoreError("no_rules", "this store was opened without source rules")


CREATE_ONLY = _CreateOnly()


class OriginalStore:
    def __init__(self, directory, *, scope: str, rules: SourceRules, public_providers=frozenset(),
                 max_bytes: int = DEFAULT_MAX_BYTES, now=_now):
        self.directory = Path(directory)
        self.rules = rules
        try:
            self.scope = scopes.validate(scope)
        except scopes.ScopeError:
            raise StoreError("invalid_scope", "a store needs an explicit, valid scope") from None
        if scopes.is_private(self.scope) and self.directory.name != self.scope[8:]:
            raise StoreError("scope_mismatch", "a workspace store must live in its workspace directory")
        self.public_providers = frozenset(public_providers)
        self.index = self.directory / "index.sqlite3"
        self.objects = self.directory / "objects"
        self.max_bytes = max_bytes
        self._now = now

    # -- infrastructure -------------------------------------------------
    def exists(self) -> bool:
        """Whether this store holds anything yet (its index was created). Callers ask this, never for files."""
        return self.index.exists()

    def has_bytes(self, digest: str) -> bool:
        """Whether the bytes with this SHA-256 are stored here (an object file). Says nothing about permission;
        for checks that must fail closed once an original is gone (the proof of a model run, K2)."""
        try:
            path = self._object_path(digest)
        except StoreError:
            return False
        return path.is_file() and not path.is_symlink()

    def absence_proven(self, sha256: str, *, deletion_recorded: bool = False) -> bool:
        """Whether this partition proves that it does not store these bytes (#207, Paket 3). Proof is a readable
        index that names no retrieval of them while no object file of them is stored, and that is not an index
        created anew beside object files it does not know (an empty index over stored files), unless the journal
        of deletions names a deletion of these bytes (``deletion_recorded``: then the stored files are left over
        from it). A partition that was never created (no index and no ``objects/`` folder: both are created
        together) stores nothing. Every fault proves nothing: a missing index beside the ``objects/`` folder, an
        unreadable index or folder, a path that is a symbolic link."""
        try:
            if any(path.is_symlink() for path in (self.directory, self.index, self.objects)):
                return False
            if not self.index.exists():
                return not self.objects.exists()
            if self.has_bytes(sha256):
                return False
            with self._db() as db:
                if db.execute("SELECT 1 FROM retrievals WHERE sha256 = ? LIMIT 1", (sha256,)).fetchone():
                    return False
                known = db.execute("SELECT 1 FROM retrievals LIMIT 1").fetchone() is not None
            return known or deletion_recorded or not self._any_object_file()
        except (StoreError, OSError, sqlite3.Error):
            return False

    def _any_object_file(self) -> bool:
        """Whether ``objects/`` holds any file; a folder that cannot be read raises (and so proves nothing)."""
        def fail(error):
            raise error
        if not self.objects.is_dir():
            return False
        return any(files for _, _, files in os.walk(self.objects, onerror=fail))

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
            new_store = self.scope == scopes.PUBLIC and not self.directory.exists()
            for folder in scopes.new_folders(self.directory):
                folder.mkdir(mode=0o700, exist_ok=True)
            self.objects.mkdir(mode=0o700, exist_ok=True)
            if new_store:              # the store's root is created now: its first deletion identifier (E-3)
                scopes.initialize_deletion_identity(self.directory)

    @contextmanager
    def _db(self, *, create=False):
        self._check_directory(create)
        connection = None
        try:
            connection = sqlite3.connect(self.index, timeout=5, isolation_level=None)
            connection.execute("PRAGMA foreign_keys=ON")
            # Deleted rows are overwritten in the database file itself, not left in free pages (#163;
            # copies outside the file are not reached).
            connection.execute("PRAGMA secure_delete=ON")
            connection.execute("PRAGMA synchronous=FULL")
            # Created or migrated in one write transaction, the version read again inside it, so several
            # openers at once do it exactly once (#169).
            steps = {1: self._upgrade_v1}
            if create:
                steps[0] = f"""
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
                        actor TEXT NOT NULL, purpose TEXT NOT NULL,
                        scope TEXT NOT NULL {_SCOPE_CHECK});
                    CREATE INDEX retrievals_record ON retrievals(provider, record_kind, record_id);
                    CREATE INDEX retrievals_object ON retrievals(sha256);
                    {_V2_TABLES}
                    INSERT INTO partition VALUES (1, '{self.scope}', '{self._stamp()}', NULL);
                    PRAGMA user_version = 2;
                """
            elif sqlite_schema.version(connection) == 0 and sqlite_schema.settled_version(connection) == 0:
                # An empty file is no store. It may be one that another opener is creating right now: the
                # version was looked at again once that opener's transaction was over, and it still is empty.
                raise StoreError("missing_store", "no store at this location")
            sqlite_schema.upgrade(connection, FORMAT_VERSION, steps,
                                  unknown=lambda version: StoreError("unsupported_format"))
            row = connection.execute("SELECT scope FROM partition WHERE singleton = 1").fetchone()
            if row is None or row[0] != self.scope:
                raise StoreError("scope_mismatch", "this store directory belongs to another scope")
            yield connection
        except sqlite3.DatabaseError as error:
            raise StoreError("store_unavailable", type(error).__name__) from None
        finally:
            if connection is not None:
                connection.close()

    def _upgrade_v1(self, connection):
        """Format 1 had no scopes. Add them without touching bytes or metadata; every
        existing retrieval becomes ``unclassified`` (never silently public)."""
        if self.scope != scopes.PUBLIC:
            raise StoreError("scope_mismatch", "a store from before scopes can only be opened as the public root")
        for statement in sqlite_schema.statements(f"""
            ALTER TABLE retrievals ADD COLUMN scope TEXT NOT NULL DEFAULT 'unclassified' {_SCOPE_CHECK};
            {_V2_TABLES}
            INSERT INTO partition VALUES (1, 'public', '{self._stamp()}', 1);
            PRAGMA user_version = 2;
        """):
            connection.execute(statement)

    def _stamp(self) -> str:
        """Timestamp for use inside a schema script (the scope itself is validated)."""
        return str(self._now()).replace("'", "''")

    def initialize(self):
        """Create the partition (and record its scope) if it does not exist yet."""
        with self._db(create=True):
            pass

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
        for folder in scopes.new_folders(path.parent):
            folder.mkdir(mode=0o700, exist_ok=True)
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
            # The file's entry, then the entries of its two folders down from ``objects/`` (datenschicht-1, owner
            # decision 5 of 19.12.2026): a new original keeps its path after a power failure, also where this
            # write made the folders. Every level, every time: a folder made by a run that stopped before its
            # synchronisation is made durable now, before any metadata names the bytes.
            for folder in (path.parent, path.parent.parent, self.objects):
                self._fsync_dir(folder)
        finally:
            if temp.exists():
                temp.unlink()
        return False, repaired

    @staticmethod
    def _row_to_retrieval(row) -> StoredRetrieval:
        (rid, digest, length, provider, kind, record_id, source_url, final_url, retrieved_at,
         stored_at, content_type, http_status, restrictions, metadata, actor, purpose, scope) = row
        try:
            return StoredRetrieval(rid, digest, length, provider, kind, record_id, source_url, final_url,
                                   retrieved_at, stored_at, content_type, http_status,
                                   _restrictions(restrictions), json.loads(metadata), actor, purpose, scope)
        except (ValueError, KeyError, TypeError):
            raise StoreError("corrupt_metadata", f"retrieval {rid}") from None

    _SELECT = ("SELECT r.retrieval_id, r.sha256, o.byte_length, r.provider, r.record_kind, r.record_id, "
               "r.source_url, r.final_url, r.retrieved_at, r.stored_at, r.content_type, r.http_status, "
               "r.restrictions, r.metadata, r.actor, r.purpose, r.scope "
               "FROM retrievals r JOIN objects o USING (sha256)")

    def _permitted(self, retrieval: StoredRetrieval, authority: OperatorAuthority, operation: Operation):
        """Stored and current trusted restrictions both apply; neither grants anything."""
        for restriction in (retrieval.restrictions, self.rules.current(retrieval)):
            if restriction is not None and not restriction.permits(authority.purpose, operation):
                raise StoreError("restricted", f"source restrictions do not permit {operation.value} "
                                               f"for purpose '{authority.purpose}'")

    # -- public operations ----------------------------------------------
    def put(self, record: OriginalRecord, *, restrictions: SourceRestrictions,
            authority: OperatorAuthority) -> PutResult:
        authority.require(Operation.PERSIST)
        if not isinstance(restrictions, SourceRestrictions) or not restrictions.permits(authority.purpose, Operation.PERSIST):
            raise StoreError("restricted", "source restrictions do not permit storage for this purpose")
        if self.scope == scopes.PUBLIC and record.provider not in self.public_providers:
            raise StoreError("not_public_source", f"provider '{record.provider}' is not a trusted public "
                                                  "source; store it in a workspace instead")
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
            rid, stored_at = uuid.uuid4().hex, self._now()
            # The bytes are made durable under the store's write lock, so remove_unreferenced (same lock) can
            # never remove a file that this retrieval is about to reference (#166).
            db.execute("BEGIN IMMEDIATE")
            try:
                already, repaired = self._write_object(record.content, digest)
            except BaseException:
                db.execute("ROLLBACK")
                raise
            try:
                db.execute("INSERT OR IGNORE INTO objects(sha256, byte_length, first_stored_at) VALUES (?,?,?)",
                           (digest, len(record.content), stored_at))
                db.execute("INSERT INTO retrievals (retrieval_id, sha256, provider, record_kind, record_id, "
                           "source_url, final_url, retrieved_at, stored_at, content_type, http_status, "
                           "restrictions, metadata, actor, purpose, scope) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                           (rid, digest, record.provider, record.record_kind, record.record_id, record.source_url,
                            record.final_url, record.retrieved_at, stored_at, record.content_type,
                            record.http_status, _restrictions_json(restrictions), metadata,
                            authority.actor, authority.purpose, self.scope))
                db.execute("COMMIT")  # durable commit point (synchronous=FULL)
            except BaseException:
                # No row refers to the bytes just written: they go again, so no object file is left that no
                # command finds (B-25). Bytes that were stored before for another retrieval stay.
                if db.in_transaction:
                    db.execute("ROLLBACK")
                if not already:
                    try:
                        self.remove_unreferenced(digest)
                    except (StoreError, OSError, sqlite3.Error):
                        pass                       # left for ``orphans`` and ``originals verify`` to report
                raise
            sqlite_busy.changed()   # only records (never raises): the retrieval is committed (#198 4.11)
            row = db.execute(self._SELECT + " WHERE r.retrieval_id = ?", (rid,)).fetchone()
        return PutResult(self._row_to_retrieval(row), already and not repaired, repaired)

    def resolve(self, prefix: str, *, authority: OperatorAuthority) -> StoredRetrieval:
        authority.require(Operation.READ)
        if not re.fullmatch(r"[0-9a-f]{6,32}", prefix or ""):
            raise StoreError("invalid_id", "use at least 6 hex characters of a retrieval id")
        # GLOB, not LIKE: GLOB compares bytes as the primary key does, so SQLite searches the key for the prefix
        # instead of reading every retrieval (LIKE ignores case). The prefix was checked above: lower-case hex,
        # no GLOB character; ids are lower-case uuid4 hex.
        with self._db() as db:
            rows = db.execute(self._SELECT + " WHERE r.scope = ? AND r.retrieval_id GLOB ? LIMIT 2",
                              (self.scope, prefix + "*")).fetchall()
            legacy = not rows and db.execute("SELECT 1 FROM retrievals WHERE scope = 'unclassified' AND "
                                             "retrieval_id GLOB ? LIMIT 1", (prefix + "*",)).fetchone()
        if legacy:
            raise StoreError("unclassified", "this retrieval was stored before scopes existed and is not "
                                             "classified yet; see 'originals legacy-list'")
        if not rows:
            raise StoreError("not_found", "no stored retrieval with this id")
        if len(rows) > 1:
            raise StoreError("ambiguous_id", "id prefix matches more than one retrieval")
        return self._row_to_retrieval(rows[0])

    def list(self, *, authority: OperatorAuthority, provider: str | None = None,
             sha256: str | None = None) -> list[StoredRetrieval]:
        """Retrievals of this partition, optionally only those of one provider or of one original
        (exact SHA-256, answered from the index on it)."""
        authority.require(Operation.READ)
        if sha256 is not None and provider:
            raise ValueError("list by provider or by SHA-256, not both")
        with self._db() as db:
            if sha256 is not None:
                if not _HEX.match(sha256):
                    raise StoreError("invalid_digest", "a SHA-256 needs 64 lower-case hex digits")
                rows = db.execute(self._SELECT + " WHERE r.scope = ? AND r.sha256 = ? "
                                  "ORDER BY r.stored_at, r.retrieval_id", (self.scope, sha256)).fetchall()
            elif provider:
                rows = db.execute(self._SELECT + " WHERE r.scope = ? AND r.provider = ? "
                                  "ORDER BY r.stored_at, r.retrieval_id", (self.scope, provider)).fetchall()
            else:
                rows = db.execute(self._SELECT + " WHERE r.scope = ? ORDER BY r.stored_at, r.retrieval_id",
                                  (self.scope,)).fetchall()
        return [self._row_to_retrieval(row) for row in rows]

    def latest(self, provider: str, record_kind: str, record_id: str, *,
               authority: OperatorAuthority) -> StoredRetrieval | None:
        authority.require(Operation.READ)
        with self._db(create=True) as db:
            row = db.execute(self._SELECT + " WHERE r.scope=? AND r.provider=? AND r.record_kind=? AND "
                             "r.record_id=? ORDER BY r.retrieved_at DESC LIMIT 1",
                             (self.scope, provider, record_kind, record_id)).fetchone()
        return self._row_to_retrieval(row) if row else None

    def digests_of(self, provider: str, record_id: str, *, authority: OperatorAuthority) -> list[str]:
        """The SHA-256 of everything stored of one document of a source in this partition: every version and every
        kind of it (its PDF, full text, metadata). Each kind of the provider is reached through the index on
        (provider, record_kind, record_id), so the effort does not grow with the holdings."""
        authority.require(Operation.READ)
        with self._db() as db:
            return [row[0] for row in db.execute(
                "WITH RECURSIVE kinds(kind) AS (SELECT min(record_kind) FROM retrievals WHERE provider = :provider "
                "UNION ALL SELECT (SELECT min(record_kind) FROM retrievals WHERE provider = :provider "
                "AND record_kind > kind) FROM kinds WHERE kind IS NOT NULL) "
                "SELECT DISTINCT r.sha256 FROM kinds CROSS JOIN retrievals r ON r.provider = :provider "
                "AND r.record_kind = kind AND r.record_id = :record WHERE r.scope = :scope",
                {"provider": provider, "record": record_id, "scope": self.scope})]

    def stored_addresses(self, *, authority: OperatorAuthority):
        """(sha256, provider, record kind, content type, retrieved at, its web addresses as stored: requested, served
        from, the official one a source names, passed through) of every retrieval of this partition. Reads the whole
        partition once: there is no index on an address."""
        authority.require(Operation.READ)
        with self._db() as db:
            for *row, one, two, official, passed in db.execute(
                    "SELECT sha256, provider, record_kind, content_type, retrieved_at, source_url, final_url, "
                    "json_extract(metadata, '$.official_link'), json_extract(metadata, '$.redirects') FROM retrievals "
                    "WHERE scope = ?", (self.scope,)):
                trail = json.loads(passed) if isinstance(passed, str) and passed.startswith("[") else ()
                yield (*row, tuple(url for url in dict.fromkeys((one, two, official, *trail)) if isinstance(url, str)))

    def copies_of(self, sha256s, *, authority: OperatorAuthority) -> dict[str, list[StoredRetrieval]]:
        """Per SHA-256 its retrievals in this partition (``list`` for many, over one connection, by the index)."""
        authority.require(Operation.READ)
        found: dict[str, list[StoredRetrieval]] = {}
        with self._db() as db:
            for digest in sorted(set(sha256s)):
                rows = db.execute(self._SELECT + " WHERE r.scope = ? AND r.sha256 = ? ORDER BY r.stored_at, "
                                  "r.retrieval_id", (self.scope, digest)).fetchall()
                if rows:
                    found[digest] = [self._row_to_retrieval(row) for row in rows]
        return found

    def read(self, retrieval_id: str, *, authority: OperatorAuthority) -> tuple[StoredRetrieval, bytes]:
        retrieval = self.resolve(retrieval_id, authority=authority)
        self._permitted(retrieval, authority, Operation.READ)
        return retrieval, self._read_object(retrieval.sha256, retrieval.byte_length)

    def check(self, retrieval: StoredRetrieval, operation: Operation, *, authority: OperatorAuthority,
              configured: bool = False):
        """Raise unless the operator and both stored and current restrictions permit ``operation``.
        With ``configured``, also refuse a source for which no current restrictions are configured."""
        authority.require(operation)
        if configured and self.rules.current(retrieval) is None:
            raise StoreError("restricted", f"no trusted restrictions configured for provider '{retrieval.provider}'")
        self._permitted(retrieval, authority, operation)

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

    def orphans(self) -> list[str]:
        """Object files no retrieval of this partition references (left by a write that failed after the bytes
        were made durable, or by a deletion that stopped before removing them), and leftover temporary files of
        writes (``.tmp-*``). Paths relative to the partition; reported by ``originals verify`` (B-25)."""
        if not self.objects.is_dir():
            return []
        with self._db(create=True) as db:
            referenced = {row[0] for row in db.execute("SELECT DISTINCT sha256 FROM retrievals")}
        found = []
        for path in sorted(self.objects.rglob("*")):
            if path.is_file() and (path.name.startswith(".tmp-") or path.name not in referenced):
                found.append(str(path.relative_to(self.directory)))
        return found

    def delete(self, retrieval_id: str, *, authority: OperatorAuthority) -> bool:
        """Delete one retrieval record; returns True if the object file was removed too."""
        authority.require(Operation.DELETE)
        retrieval = self.resolve(retrieval_id, authority=authority)
        self._permitted(retrieval, authority, Operation.DELETE)
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM retrievals WHERE retrieval_id = ? AND scope = ?",
                       (retrieval.retrieval_id, self.scope))
            remaining = db.execute("SELECT count(*) FROM retrievals WHERE sha256 = ?",
                                   (retrieval.sha256,)).fetchone()[0]
            if not remaining:
                db.execute("DELETE FROM objects WHERE sha256 = ?", (retrieval.sha256,))
            db.execute("COMMIT")
        if not remaining:
            self.remove_unreferenced(retrieval.sha256)
            return True
        return False

    def remove_unreferenced(self, sha256: str) -> bool:
        """Remove the object file of ``sha256`` if no retrieval of this partition references it any more.
        ``delete`` commits before it removes the file, so a failure or a stopped process can leave the file
        behind; calling this again (``acquisition/deletion.py`` does on every run) finishes it. Returns True
        if no file of it is left."""
        path = self._object_path(sha256)
        with self._db() as db:
            # Checked and removed under the store's write lock, the lock under which ``put`` writes the bytes
            # and their reference: a retrieval stored meanwhile keeps its file (#166).
            db.execute("BEGIN IMMEDIATE")
            try:
                if db.execute("SELECT 1 FROM retrievals WHERE sha256 = ?", (sha256,)).fetchone():
                    db.execute("ROLLBACK")
                    return False
                if path.is_symlink():
                    raise StoreError("integrity_failed", "the object file is a symbolic link; not removed")
                if path.is_file():
                    path.unlink()
                if path.parent.is_dir():
                    # always: also a removal of an earlier run whose synchronisation failed is durable now (R3)
                    self._fsync_dir(path.parent)
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise
        return not path.exists()

    # -- data stored before scopes existed -------------------------------
    def unclassified_count(self) -> int:
        if self.scope != scopes.PUBLIC or not self.index.exists():
            return 0
        with self._db() as db:
            return db.execute("SELECT count(*) FROM retrievals WHERE scope = 'unclassified'").fetchone()[0]

    def legacy_list(self, *, authority: OperatorAuthority) -> list[StoredRetrieval]:
        """Retrievals stored before scopes existed (public root only)."""
        authority.require(Operation.READ)
        if self.scope != scopes.PUBLIC:
            raise StoreError("scope_mismatch", "data from before scopes exists only in the public root")
        with self._db() as db:
            rows = db.execute(self._SELECT + " WHERE r.scope = 'unclassified' ORDER BY r.stored_at, "
                              "r.retrieval_id").fetchall()
        return [self._row_to_retrieval(row) for row in rows]

    def classification_problem(self, retrieval: StoredRetrieval, trusted: SourceRestrictions | None) -> str | None:
        """Why an unclassified retrieval may not become PUBLIC (None = it may)."""
        if retrieval.scope != scopes.UNCLASSIFIED:
            return "not unclassified"
        if retrieval.provider not in self.public_providers:
            return f"provider '{retrieval.provider}' is not a trusted public source"
        if trusted is None or retrieval.restrictions != trusted:
            return "stored restrictions differ from the current trusted restrictions of this public source"
        try:
            self._read_object(retrieval.sha256, retrieval.byte_length)
        except StoreError as error:
            return f"integrity check failed ({error.code})"
        return None

    def classify_public(self, retrieval_id: str, *, authority: OperatorAuthority,
                        trusted: SourceRestrictions | None, basis: str) -> StoredRetrieval:
        """Explicit, recorded operator decision: one unclassified retrieval becomes PUBLIC.
        Only bytes, metadata and restrictions that already qualify are accepted; nothing is rewritten."""
        authority.require(Operation.PERSIST)
        if self.scope != scopes.PUBLIC:
            raise StoreError("scope_mismatch", "only the public root holds data from before scopes")
        if not nonempty(basis):
            raise StoreError("invalid_record", "a classification needs a stated basis")
        with self._db() as db:
            row = db.execute(self._SELECT + " WHERE r.scope = 'unclassified' AND r.retrieval_id = ?",
                             (retrieval_id,)).fetchone()
        if row is None:
            raise StoreError("not_found", "no unclassified retrieval with this id")
        retrieval = self._row_to_retrieval(row)
        problem = self.classification_problem(retrieval, trusted)
        if problem:
            raise StoreError("not_classifiable", problem)
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            changed = db.execute("UPDATE retrievals SET scope = 'public' WHERE retrieval_id = ? "
                                 "AND scope = 'unclassified'", (retrieval_id,)).rowcount
            if changed != 1:
                db.execute("ROLLBACK")
                raise StoreError("not_found", "retrieval changed concurrently")
            db.execute("INSERT INTO scope_events VALUES (?,?,?,?,?,?,?,?)",
                       (uuid.uuid4().hex, retrieval_id, scopes.UNCLASSIFIED, scopes.PUBLIC, authority.actor,
                        authority.purpose, basis, self._now()))
            db.execute("COMMIT")
        return self.resolve(retrieval_id, authority=authority)

    def scope_events(self) -> list[dict]:
        with self._db() as db:
            return [dict(zip(("event_id", "retrieval_id", "from_scope", "to_scope", "actor", "purpose", "basis",
                              "at"), row)) for row in db.execute("SELECT * FROM scope_events ORDER BY at")]
