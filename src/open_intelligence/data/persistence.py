"""Bounded single-user SQLite original storage; no analytical history replay.

Only trusted local policy inputs grant access. See the implementation report for
the process-interruption failure model, limits and physical deletion caveats.
"""

from contextlib import contextmanager
from dataclasses import dataclass
import errno
import json
from pathlib import Path
import sqlite3
import time

from open_intelligence.core.foundation import (
    ExecutionContext, Operation, SourceRestrictions, SourceVersion,
    TestAuthorization, digest, local_component, nonempty,
)
from open_intelligence.data.local_sources import CapturedSource
from open_intelligence.runtime.definition import PolicySnapshot
from open_intelligence.runtime.records import encode, value

COMPONENT = local_component("local-original-storage", __file__)
CONFIGURATION = (("profile", "local-originals/sqlite-v1"),)
MAX_ORIGINAL = 65536
MAX_METADATA = 16384
MAX_OPERATIONS = 100
MAX_RESERVED = 4 * 1024 * 1024
MAX_PAGES = 4096  # 16 MiB database; rollback journal has a separate bounded cost.
RETENTION_SECONDS = 7 * 24 * 60 * 60


class StorageFailure(Exception):
    """Safe static codes, including uncertain acknowledgement; no SQL/path leaks."""
    def __init__(self, code):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class PersistedOriginal:
    captured: CapturedSource
    metadata: dict


def _boundary(name):
    """Real publication-boundary fault seam, patched only by controlled tests."""


def _authorize(version, context, policy, operation):
    if (not isinstance(version, SourceVersion) or not version.valid()
            or not isinstance(context, ExecutionContext) or not context.valid()
            or context.component != COMPONENT or context.configuration != CONFIGURATION
            or not isinstance(policy, PolicySnapshot)
            or operation != Operation.DELETE and not policy.retain_provenance
            or not isinstance(policy.authorization, TestAuthorization)
            or not policy.authorization.permits(context, operation, version)
            or not isinstance(policy.restrictions, tuple) or len(policy.restrictions) != 1
            or not isinstance(policy.restrictions[0], SourceRestrictions)
            or not policy.restrictions[0].permits(context.purpose, operation)
            or operation == Operation.READ and not policy.present_locally):
        raise StorageFailure("denied")


class LocalOriginalStore:
    """One trusted local directory, one writer, bounded originals and intents.

    Constructing this object does no IO. Every public operation authorizes before
    opening the database. Returned metadata is descriptive history, never grants.
    """
    def __init__(self, directory: Path, *, clock=time.time):
        self.directory = Path(directory)
        self.path = self.directory / "originals.sqlite3"
        self.clock = clock

    @contextmanager
    def _open(self, *, create=False):
        connection = None
        try:
            if self.directory.is_symlink() or self.path.is_symlink():
                raise StorageFailure("unsupported_path")
            if not self.path.exists() and not create:
                raise StorageFailure("missing")
            if create:
                self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            connection = sqlite3.connect(self.path, timeout=0, isolation_level=None)
            revision = connection.execute("PRAGMA user_version").fetchone()[0]
            if revision != 1 and not (revision == 0 and create):
                raise StorageFailure("unsupported_format")
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA synchronous=FULL")
            connection.execute("PRAGMA cache_size=-16")
            connection.execute("PRAGMA temp_store=MEMORY")
            if connection.execute("PRAGMA journal_mode").fetchone()[0] != "delete":
                raise StorageFailure("unsupported_journal")
            if connection.execute("PRAGMA page_size").fetchone()[0] != 4096:
                raise StorageFailure("unsupported_page_size")
            if connection.execute(f"PRAGMA max_page_count={MAX_PAGES}").fetchone()[0] > MAX_PAGES:
                raise StorageFailure("limit")
            if revision == 0 and create:
                connection.executescript("""
                    BEGIN IMMEDIATE;
                    CREATE TABLE originals (
                        id INTEGER PRIMARY KEY, version_key TEXT UNIQUE NOT NULL,
                        content BLOB NOT NULL CHECK(length(content)<=65536));
                    CREATE TABLE operations (
                        identity TEXT PRIMARY KEY, version_key TEXT NOT NULL,
                        metadata BLOB NOT NULL CHECK(length(metadata)<=16384),
                        fingerprint TEXT NOT NULL, reserved INTEGER NOT NULL,
                        expires INTEGER NOT NULL, committed INTEGER NOT NULL DEFAULT 0,
                        original_id INTEGER REFERENCES originals(id), committed_at INTEGER);
                    PRAGMA user_version=1;
                """)
                _boundary("before_schema_commit")
                connection.execute("COMMIT")
            elif revision != 1:
                raise StorageFailure("unsupported_format")
            yield connection
        except sqlite3.Error as error:
            code = error.sqlite_errorcode & 255
            raise StorageFailure({sqlite3.SQLITE_FULL: "disk_full",
                sqlite3.SQLITE_BUSY: "busy", sqlite3.SQLITE_LOCKED: "busy",
                sqlite3.SQLITE_CORRUPT: "corrupt", sqlite3.SQLITE_NOTADB: "corrupt",
                sqlite3.SQLITE_READONLY: "inaccessible_store", sqlite3.SQLITE_CANTOPEN: "inaccessible_store",
                sqlite3.SQLITE_IOERR: "io_failure"}.get(code, "invalid_store")) from None
        except OSError as error:
            raise StorageFailure("disk_full" if error.errno == errno.ENOSPC else "io_failure") from None
        finally:
            if connection is not None:
                connection.close()  # Rolls back an uncommitted transaction.

    @staticmethod
    def _row(db, identity, version, context, operation):
        row = db.execute("SELECT version_key,metadata,fingerprint,reserved,expires,"
                         "committed,original_id,committed_at FROM operations WHERE identity=?",
                         (identity,)).fetchone()
        if row is None:
            raise StorageFailure("missing")
        key, raw, fingerprint, reserved, expires, committed, original_id, committed_at = row
        try:
            if len(raw) > MAX_METADATA or digest(raw) != fingerprint:
                raise ValueError()
            metadata = json.loads(raw)
            if metadata["format"] != "local-originals/v1":
                raise StorageFailure("unsupported_format")
            if (key != digest(encode(version)) or metadata["version"] != value(version)
                    or metadata["operation_id"] != identity):
                raise StorageFailure("conflict")
            restrictions = metadata["restrictions"]
            restriction = SourceRestrictions(restrictions["purpose"],
                frozenset(Operation(op) for op in restrictions["allowed_operations"]))
            if not restriction.permits(context.purpose, operation):
                raise StorageFailure("denied")
            if (reserved != version.byte_length + len(raw)
                    or metadata["expires"] != expires or committed not in (0, 1)
                    or bool(committed) != (original_id is not None)
                    or bool(committed) != (committed_at is not None)
                    or committed and not metadata["captured_at"] <= committed_at < expires):
                raise ValueError()
            metadata["committed_at"] = committed_at
            return metadata, committed, original_id
        except (ValueError, KeyError, TypeError):
            raise StorageFailure("corrupt_metadata") from None

    @staticmethod
    def _original(db, original_id, version):
        row = db.execute("SELECT version_key,content FROM originals WHERE id=?",
                         (original_id,)).fetchone()
        if row is None:
            raise StorageFailure("missing_original")
        key, content = row
        if (key != digest(encode(version)) or not isinstance(content, bytes)
                or len(content) != version.byte_length or digest(content) != version.sha256):
            raise StorageFailure("corrupt_original")
        return content

    def status(self, identity, version, *, context, policy):
        """Reconcile uncertain acknowledgement; verify committed bytes as on read."""
        try:
            self.get(identity, version, context=context, policy=policy)
        except StorageFailure as error:
            if error.code in {"missing", "incomplete"}:
                return error.code
            raise
        return "committed"

    def get(self, identity, version, *, context, policy):
        _authorize(version, context, policy, Operation.READ)
        with self._open() as db:
            db.execute("BEGIN")  # One consistent metadata/original snapshot.
            metadata, committed, original_id = self._row(db, identity, version, context, Operation.READ)
            if int(self.clock()) >= metadata["expires"]:
                raise StorageFailure("expired")
            if not committed:
                raise StorageFailure("incomplete")
            content = self._original(db, original_id, version)
            return PersistedOriginal(CapturedSource(version, content, metadata["capture_locator"]), metadata)

    def put(self, identity, captured, *, capture_context, captured_at, restrictions,
            provenance, limitations, context, policy):
        if not isinstance(captured, CapturedSource):
            raise StorageFailure("invalid_capture")
        version = captured.version
        _authorize(version, context, policy, Operation.PERSIST)
        if (not nonempty(identity) or len(identity) > 256
                or not isinstance(captured.original, bytes)
                or len(captured.original) != version.byte_length
                or digest(captured.original) != version.sha256
                or not isinstance(capture_context, ExecutionContext) or not capture_context.valid()
                or not isinstance(restrictions, SourceRestrictions)
                or not restrictions.permits(context.purpose, Operation.PERSIST)
                or capture_context.purpose != context.purpose
                or not nonempty(captured.resolved_path)
                or type(captured_at) is not int or not 0 <= int(self.clock()) - captured_at < RETENTION_SECONDS
                or not isinstance(provenance, dict) or not provenance
                or not all(nonempty(k) and nonempty(v) for k, v in provenance.items())
                or not isinstance(limitations, tuple) or not limitations
                or not all(nonempty(v) for v in limitations)):
            raise StorageFailure("invalid_capture")
        metadata = {"format": "local-originals/v1", "operation_id": identity,
            "version": version, "capture_locator": captured.resolved_path,
            "capture_context": capture_context, "captured_at": captured_at,
            "restrictions": restrictions, "provenance": provenance, "limitations": limitations,
            "commit_context": context, "authorization_ref": value(policy.authorization),
            "authority_context": {"actor": policy.authorization.actor,
                "basis": policy.authorization.basis, "purpose": policy.authorization.purpose,
                "decision": "trusted local policy authorized persistence and provenance retention"},
            "expires": captured_at + RETENTION_SECONDS}
        raw = encode(metadata)
        reserved = len(raw) + version.byte_length
        if len(raw) > MAX_METADATA or version.byte_length > MAX_ORIGINAL:
            raise StorageFailure("limit")
        key, fingerprint = digest(encode(version)), digest(raw)
        with self._open(create=True) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT fingerprint FROM operations WHERE identity=?", (identity,)).fetchone()
            if row is not None:
                if row[0] != fingerprint:
                    raise StorageFailure("conflict")
                _, committed, original_id = self._row(db, identity, version, context, Operation.PERSIST)
                if committed:
                    self._original(db, original_id, version)
                    return identity
            else:
                count, used = db.execute("SELECT count(*),coalesce(sum(reserved),0) FROM operations").fetchone()
                if count >= MAX_OPERATIONS or used + reserved > MAX_RESERVED:
                    raise StorageFailure("limit")
                db.execute("INSERT INTO operations(identity,version_key,metadata,fingerprint,reserved,expires) "
                           "VALUES(?,?,?,?,?,?)", (identity, key, raw, fingerprint, reserved, metadata["expires"]))
            _boundary("before_intent_commit")
            db.execute("COMMIT")  # Durable intent/reservation, never a readable original.
            _boundary("intent_committed")
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT id FROM originals WHERE version_key=?", (key,)).fetchone()
            if row is None:
                original_id = db.execute("INSERT INTO originals(version_key,content) VALUES(?,zeroblob(?))",
                                         (key, version.byte_length)).lastrowid
                with db.blobopen("originals", "content", original_id) as blob:
                    for start in range(0, version.byte_length, 16384):
                        blob.write(captured.original[start:start + 16384])
                        _boundary("original_chunk")
            else:
                original_id = row[0]
            self._original(db, original_id, version)
            _boundary("before_reference")
            committed_at = int(self.clock())
            if committed_at >= metadata["expires"]:
                raise StorageFailure("expired")
            db.execute("UPDATE operations SET committed=1,original_id=?,committed_at=? WHERE identity=?",
                       (original_id, committed_at, identity))
            _boundary("before_commit")
            try:
                db.execute("COMMIT")  # Publication boundary: original plus reference.
                _boundary("after_commit")
            except (sqlite3.Error, OSError):
                raise StorageFailure("commit_uncertain") from None
        return identity

    def delete(self, identity, version, *, context, policy):
        """Explicit authorized cleanup, including expired/incomplete intents.

        Deletes active logical copies; SQLite free pages/media may retain bytes.
        No permanent audit identifiers, automatic eviction or backup is created.
        """
        _authorize(version, context, policy, Operation.DELETE)
        with self._open() as db:
            db.execute("BEGIN IMMEDIATE")
            _, _, original_id = self._row(db, identity, version, context, Operation.DELETE)
            db.execute("DELETE FROM operations WHERE identity=?", (identity,))
            if original_id is not None:
                db.execute("DELETE FROM originals WHERE id=? AND NOT EXISTS "
                           "(SELECT 1 FROM operations WHERE original_id=?)", (original_id, original_id))
            db.execute("COMMIT")
