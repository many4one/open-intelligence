"""Faults of a knowledge database at a chosen moment, for the tests of K3a (T9, #198 section 4.11).

A test wraps ``sqlite3.connect`` (``watch``): every connection the code under test opens to **one** database
file is a ``sqlite3.Connection`` whose ``execute`` asks a ``Plan`` first. The plan counts the write transactions
of the code (``BEGIN IMMEDIATE`` … ``COMMIT``) over all connections and threads and raises its error once, at
the place the test names:

- ``at_begin=n``: the n-th ``BEGIN IMMEDIATE`` itself fails (the transaction never begins);
- ``in_transaction=n``: the first statement after the n-th ``BEGIN IMMEDIATE`` fails (inside the transaction);
- ``after_commit=n``: the first statement that reads or writes after the n-th successful ``COMMIT`` fails
  (``0``: the first statement that reads or writes at all, before any transaction of the code);
- ``at_commit=n``: the n-th ``COMMIT`` itself fails and is not carried out. With ``rollback_too`` the
  ``ROLLBACK`` that follows fails as well (the one place where the error is raised twice): the code under test
  then has no answer from the database about how its transaction ended. Closing the connection ends it.
  ``rollback_too`` works after every other place as well: the first ``ROLLBACK`` after the fault fails too;
- ``at_statement=pattern`` (a regular expression, matched at the start of the statement, case ignored): the
  first statement that matches fails; with ``when``, only once ``when()`` is true (for example once another
  plan has ``seen`` a statement, or once a file is gone). ``when`` alone: the first statement that reads or
  writes once ``when()`` is true.

A plan records every statement it saw (``seen``, white space collapsed), with or without an error.

The error is what SQLite gives through Python: the class, the message and ``sqlite_errorcode`` /
``sqlite_errorname`` (the **extended** result code, as ``sqlite3`` reports it since Python 3.11). Nothing of the
code under test is replaced: its statements, transactions and rollbacks run as they are.

A plan without an error only records, and may shorten the time a connection waits for a lock (``wait``), so a
test with a **real** lock held by another connection does not wait the five seconds of the stores."""

from __future__ import annotations

import re
import sqlite3
import threading

BUSY = (5, "SQLITE_BUSY", "database is locked")
LOCKED = (6, "SQLITE_LOCKED", "database table is locked")
BUSY_SNAPSHOT = (517, "SQLITE_BUSY_SNAPSHOT", "database is locked")
BUSY_TIMEOUT = (773, "SQLITE_BUSY_TIMEOUT", "database is locked")
LOCKED_SHAREDCACHE = (262, "SQLITE_LOCKED_SHAREDCACHE", "database table is locked")
CORRUPT = (11, "SQLITE_CORRUPT", "database disk image is malformed")
READONLY = (8, "SQLITE_READONLY", "attempt to write a readonly database")
IOERR = (10, "SQLITE_IOERR", "disk I/O error")
FULL = (13, "SQLITE_FULL", "database or disk is full")
# Not busy, although its text is the text of ``SQLITE_BUSY``: what counts is the result code, never the wording.
ERROR_WORDED_AS_LOCKED = (1, "SQLITE_ERROR", "database is locked")

_TOUCHES = re.compile(r"^\s*(SELECT|INSERT|UPDATE|DELETE|WITH|BEGIN)\b", re.I)


def error_of(fault: tuple) -> sqlite3.Error:
    """The exception ``sqlite3`` raises for a result code: ``DatabaseError`` for a damaged file,
    ``OperationalError`` for everything else used here."""
    code, name, message = fault
    error = (sqlite3.DatabaseError if code == CORRUPT[0] else sqlite3.OperationalError)(message)
    error.sqlite_errorcode, error.sqlite_errorname = code, name
    return error


class Plan:
    def __init__(self, path, fault: tuple | None = None, *, at_begin: int | None = None,
                 in_transaction: int | None = None, after_commit: int | None = None, at_commit: int | None = None,
                 rollback_too: bool = False, wait: float | None = None, at_statement: str | None = None,
                 when=None):
        self.path, self.fault, self.wait = str(path), fault, wait
        self.at_begin, self.in_transaction, self.after_commit = at_begin, in_transaction, after_commit
        self.at_commit, self.rollback_too = at_commit, rollback_too
        self.begun = self.committed = self.rolled_back = 0
        self.at_statement = re.compile(at_statement, re.I) if at_statement is not None else None
        self.when = when
        self.seen: list[str] = []            # every statement carried out, white space collapsed
        self.raised: list[str] = []          # the statements the fault was raised at (two only with rollback_too)
        self.threads: list[str] = []         # the thread it was raised in
        self._armed = fault is not None and after_commit == 0
        self._lock = threading.RLock()       # reentrant: ``when`` may ask this plan what it saw

    def concerns(self, database) -> bool:
        return self.path in str(database)

    def saw(self, pattern: str) -> bool:
        """Whether a statement that matches ``pattern`` (at its start, case ignored) was carried out."""
        found = re.compile(pattern, re.I)
        with self._lock:
            return any(found.match(sql) for sql in self.seen)

    def _fail(self, sql: str):
        self._armed = False
        self.raised.append(" ".join(sql.split())[:80])
        self.threads.append(threading.current_thread().name)
        raise error_of(self.fault)

    def before(self, sql: str) -> None:
        with self._lock:
            if self.fault is None:
                return
            word = sql.lstrip().upper()
            if self.raised:
                if self.rollback_too and len(self.raised) == 1 and word.startswith("ROLLBACK"):
                    self._fail(sql)
                return
            if word.startswith("COMMIT") and self.at_commit == self.committed + 1:
                self._fail(sql)
            if word.startswith("BEGIN IMMEDIATE") and self.at_begin == self.begun + 1:
                self._fail(sql)
            if self._armed and _TOUCHES.match(sql):
                self._fail(sql)
            if self.at_statement is not None or self.when is not None:
                if (self.at_statement or _TOUCHES).match(sql) and (self.when is None or self.when()):
                    self._fail(sql)

    def after(self, sql: str) -> None:
        with self._lock:
            self.seen.append(" ".join(sql.split()))
            word = sql.lstrip().upper()
            if word.startswith("BEGIN IMMEDIATE"):
                self.begun += 1
                self._armed = self._armed or (self.fault is not None and not self.raised
                                              and self.in_transaction == self.begun)
            elif word.startswith("COMMIT"):
                self.committed += 1
                self._armed = self._armed or (self.fault is not None and not self.raised
                                              and self.after_commit == self.committed)
            elif word.startswith("ROLLBACK"):
                self.rolled_back += 1


def watch(monkeypatch, plan: Plan) -> Plan:
    """From now on every connection to the database of ``plan`` asks it before each statement."""
    real = sqlite3.connect

    class Watched(sqlite3.Connection):
        def execute(self, sql, *parameters):
            plan.before(sql)
            result = super().execute(sql, *parameters)
            plan.after(sql)
            return result

    def connect(database, *args, **kwargs):
        if plan.concerns(database):
            kwargs.setdefault("factory", Watched)
            if plan.wait is not None and "timeout" in kwargs:
                kwargs["timeout"] = plan.wait
        return real(database, *args, **kwargs)
    monkeypatch.setattr(sqlite3, "connect", connect)
    return plan
