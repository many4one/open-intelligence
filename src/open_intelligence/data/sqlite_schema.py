"""Creating and upgrading a SQLite schema safely when several connections open the same file (#171).

Read before writing, a schema version is only a hint: another connection may be creating or upgrading the
same file at that moment. ``ensure`` therefore reads the version again once ``BEGIN IMMEDIATE`` holds the write
lock and applies only the steps still missing, in that one transaction, together with the new version. A
failure rolls everything back: no half-created schema, no version without its tables.

Statements run one by one through ``execute``, never through ``executescript``: ``executescript`` first commits
a pending transaction and then runs its statements outside of it, so it can neither join this transaction nor
re-read the version under its lock.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
import sqlite3

Statement = str | tuple[str, tuple]


def statements(script: str) -> list[str]:
    """The complete statements of a script; a trigger body with inner semicolons stays one statement."""
    found, current = [], ""
    for line in script.splitlines(keepends=True):
        current += line
        if sqlite3.complete_statement(current):
            found.append(current.strip())
            current = ""
    if any(line.strip() and not line.strip().startswith("--") for line in current.splitlines()):
        raise ValueError("a schema script ends in an incomplete statement")
    return found


def version_of(db: sqlite3.Connection) -> int:
    return db.execute("PRAGMA user_version").fetchone()[0]


def ensure(db: sqlite3.Connection, target: int, plan: Callable[[int], Iterable[Statement]]) -> None:
    """Bring ``db`` (a connection with ``isolation_level=None``) to ``target``.

    ``plan(version)`` returns the statements that lead from ``version`` to ``target`` (a statement may be
    ``(sql, parameters)``) or raises for a version it cannot or must not upgrade. It is only called with the
    version read under the write lock."""
    if version_of(db) == target:
        return
    db.execute("BEGIN IMMEDIATE")
    try:
        current = version_of(db)
        if current != target:
            for statement in plan(current):
                if isinstance(statement, tuple):
                    db.execute(*statement)
                else:
                    db.execute(statement)
            db.execute(f"PRAGMA user_version = {int(target)}")
        db.execute("COMMIT")
    except BaseException:
        if db.in_transaction:
            db.execute("ROLLBACK")
        raise
