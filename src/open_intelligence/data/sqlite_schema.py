"""Creating and migrating a SQLite database of the store, safe against several openers at once (#169).

Every store keeps its schema version in ``PRAGMA user_version``. The version read when a database is opened
is only a hint: another thread or process may be creating or migrating the same file at that moment. So
``upgrade`` runs the steps in one write transaction (``BEGIN IMMEDIATE``, which waits for the other writer),
reads the version **again inside it**, and runs only the steps still missing. A step therefore never runs
twice, and an interruption or a failing step leaves the database as it was (the version is part of the
transaction). ``executescript`` is never used for a schema: it would commit the transaction first.

This is the procedure the knowledge store has used since its first migration; every store uses it now.
"""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
import sqlite3

# Set while something only reads a partition that is not its own (the research view over several workspaces,
# C1.4): no store is created or migrated there. ``upgrade`` then raises ``Behind`` instead of changing anything.
_READING_ONLY: ContextVar[bool] = ContextVar("reading_only", default=False)


class Behind(RuntimeError):
    """A database is not at the current schema version and must not be changed here (``reading_only``)."""


def read_only_uri(path) -> str:
    """The URI that opens the database at ``path`` read only (``mode=ro``). The path is made absolute and escaped
    (``Path.as_uri``): a ``#``, ``?`` or ``%`` in a folder name would otherwise end the path inside the URI, so
    SQLite would open, and create, another file, read-write and empty (#207 Paket 12, p12-befunde-C W1)."""
    return Path(path).absolute().as_uri() + "?mode=ro"


def open_read_only(path, *, timeout: float = 5) -> sqlite3.Connection:
    """A connection that can only read the database at ``path`` (``mode=ro``): the one way to open a store's
    database outside its store class (ADR-080 section 5). It sets the same pragmas as every store connection
    (``secure_delete``, ``foreign_keys``), so no connection of the package differs in them; a test holds that
    every ``sqlite3.connect`` of the package goes through a store's own function or this one."""
    db = sqlite3.connect(read_only_uri(path), uri=True, timeout=timeout)
    try:
        db.execute("PRAGMA secure_delete=ON")
        db.execute("PRAGMA foreign_keys=ON")
    except BaseException:
        db.close()
        raise
    return db


@contextmanager
def reading_only():
    """Within this block (this thread or task), ``upgrade`` changes no database: one that is not at its target
    version raises ``Behind``. For reading a partition in which the reader must store nothing."""
    token = _READING_ONLY.set(True)
    try:
        yield
    finally:
        _READING_ONLY.reset(token)


def statements(script: str) -> list[str]:
    """The statements of a schema script one by one (trigger bodies included), so that they run inside a
    transaction the caller holds."""
    found, buffer = [], ""
    for line in script.splitlines(keepends=True):
        buffer += line
        if sqlite3.complete_statement(buffer):
            found.append(buffer)
            buffer = ""
    if any(line.strip() and not line.strip().startswith("--") for line in buffer.splitlines()):
        raise ValueError("a schema script ends in an incomplete statement")
    return found


def complete(db: sqlite3.Connection, lacking, parts) -> None:
    """Make what a database **at its target version** still lacks of its last step: for a step that got a
    further part after databases had reached its version. ``lacking(db)`` says whether something is missing (it
    must cost next to nothing: it is asked at every opening); ``parts`` are the functions of the step, each of
    which can run on a database that has it already.

    As ``upgrade``: one write transaction (``BEGIN IMMEDIATE``, which waits for another opener), asked again
    inside it, rolled back whole on any error. While only reading (``reading_only``) nothing is changed and
    ``Behind`` is raised."""
    if not lacking(db):
        return
    if _READING_ONLY.get():
        raise Behind("a database lacks a part of its schema version; it is not changed while only reading")
    db.execute("BEGIN IMMEDIATE")
    try:
        if lacking(db):     # asked again: whoever held the write lock before may have done the work
            for part in parts:
                part(db)
        db.execute("COMMIT")
    except BaseException:
        if db.in_transaction:
            db.execute("ROLLBACK")
        raise


def version(db: sqlite3.Connection) -> int:
    return db.execute("PRAGMA user_version").fetchone()[0]


def settled_version(db: sqlite3.Connection) -> int:
    """The version once no other opener is writing: waits for a creation or migration that is under way
    (for an opener that must not create the database itself and found it empty)."""
    db.execute("BEGIN IMMEDIATE")
    try:
        return version(db)
    finally:
        db.execute("ROLLBACK")


def upgrade(db: sqlite3.Connection, target: int, steps: dict, *, unknown) -> None:
    """Bring the database to version ``target``. ``steps``: per version, the script (statements ending in
    ``PRAGMA user_version = N``) or the function of the connection that leads on from it; ``unknown(version)``
    is the error for a version no step leads on from (also one newer than ``target``).

    Every step must raise the version and must not pass ``target``; a step that does not is an error, and
    everything done in this call is rolled back. So the version only ever grows, by steps that ran once.

    The connection must be in autocommit mode (``isolation_level=None``). Nothing is written, and no lock is
    taken, when the database already is at ``target``."""
    found = version(db)
    if found == target:
        return
    if _READING_ONLY.get():
        raise Behind(f"a database is at schema version {found}, not {target}; it is not changed while only reading")
    if found not in steps:
        raise unknown(found)
    db.execute("BEGIN IMMEDIATE")
    try:
        found = version(db)  # read again: whoever held the write lock before may have done the work
        while found != target:
            step = steps.get(found)
            if step is None:
                raise unknown(found)
            if callable(step):
                step(db)
            else:
                for statement in statements(step):
                    db.execute(statement)
            reached = version(db)
            if reached <= found:  # also a step that sets it back: the loop would never end, or run it again
                raise RuntimeError(f"the schema step from version {found} did not raise the version (now {reached})")
            if reached > target:
                raise RuntimeError(f"the schema step from version {found} went beyond the target {target} "
                                   f"(now {reached})")
            found = reached
        db.execute("COMMIT")
    except BaseException:
        if db.in_transaction:
            db.execute("ROLLBACK")
        raise
