"""What a person is told when a database of the store is busy, by the moment of the failure (K3a, #198 4.11).

Another process or thread may hold a database for longer than a connection waits. SQLite then gives up with
``SQLITE_BUSY`` or ``SQLITE_LOCKED``. Nothing here changes a lock, a time limit or a transaction; this module only
decides what may truthfully be said afterwards, and that depends on what the failing call had stored by then:

- nothing committed yet (the failure came before the call's write transaction, or inside one that was then rolled
  back): ``NOTHING_STORED``;
- a transaction of the call was committed before (the failure came in a later step, or inside a later
  transaction, of which only that one is rolled back): ``STORED``, never „nichts gespeichert“;
- a ``COMMIT`` failed and the database did not confirm that its transaction was undone, or nobody counted for this
  call: ``UNCERTAIN``, with no word about what is stored.

So the call itself remembers what it committed, for as long as it runs: an entry point (a request of the Redaktion,
a background job, a command) opens ``call()``, the knowledge store counts each successful ``COMMIT`` of
``KnowledgeStore._transaction`` in it, and ``message`` reads the count. The record is never kept beyond the call
and never used for a decision; it only words a failure.

Only an error that *is* busy gets one of these messages: ``sqlite3.OperationalError`` whose primary result code
is ``SQLITE_BUSY`` or ``SQLITE_LOCKED``. Every other database error (damaged, read-only, I/O, full) stays the
error it is; ``message`` returns ``None`` for it.

Limit: the count covers the transactions of the knowledge store only. What another store (cases, originals,
search index, graph), a schema upgrade or an erasure commits in the same call is not counted.
"""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
import sqlite3

# The wording of #198 section 4.11, shown as it is by every entry point.
NOTHING_STORED = "Der Speicher ist gerade belegt; nichts wurde gespeichert, bitte erneut versuchen"
STORED = ("Gespeichert; ein Folgeschritt konnte nicht ausgeführt werden (Speicher belegt). Bitte den Stand prüfen "
          "und den Folgeschritt erneut auslösen")
UNCERTAIN = "Ergebnis ungewiss; bitte den Stand prüfen"

_PRIMARY_BUSY = (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED)
_TOLD = "_open_intelligence_busy"   # attribute of an error: what the call it ended has to say about it


@dataclass
class _Call:
    commits: int = 0        # successful COMMITs of this call
    unconfirmed: int = 0    # failed COMMITs whose transaction was not confirmed as undone


_CALL: ContextVar[_Call | None] = ContextVar("sqlite_busy_call", default=None)


def is_busy(error: BaseException) -> bool:
    """Whether ``error`` says that a database was busy: by its primary result code (the low byte of
    ``sqlite_errorcode``, so extended codes such as ``SQLITE_BUSY_SNAPSHOT`` count), never by its wording."""
    code = getattr(error, "sqlite_errorcode", None)
    return isinstance(error, sqlite3.OperationalError) and isinstance(code, int) and code & 0xFF in _PRIMARY_BUSY


@contextmanager
def call():
    """One call of an entry point. A busy error that ends it is marked with what this call has to say about it,
    at this moment, so the message stays true wherever the error is shown later (a job's error is shown by a
    later request, which has stored nothing itself). A call inside another one counts on its own and hands its
    counts on when it ends."""
    record = _Call()
    token = _CALL.set(record)
    try:
        yield
    except sqlite3.OperationalError as error:
        if is_busy(error) and not hasattr(error, _TOLD):
            setattr(error, _TOLD, _worded(record))
        raise
    finally:
        _CALL.reset(token)
        outer = _CALL.get()
        if outer is not None:
            outer.commits += record.commits
            outer.unconfirmed += record.unconfirmed


def committed() -> None:
    """A write transaction of the running call was committed."""
    record = _CALL.get()
    if record is not None:
        record.commits += 1


def commit_failed() -> None:
    """A ``COMMIT`` of the running call failed. Until ``commit_undone`` it is not known how its transaction ended."""
    record = _CALL.get()
    if record is not None:
        record.unconfirmed += 1


def commit_undone() -> None:
    """The transaction of the ``COMMIT`` that just failed was rolled back, and the database confirmed it."""
    record = _CALL.get()
    if record is not None:
        record.unconfirmed -= 1


def _worded(record: _Call | None) -> str:
    if record is None or record.unconfirmed:
        return UNCERTAIN
    return STORED if record.commits else NOTHING_STORED


def message(error: BaseException) -> str | None:
    """What to tell the person about ``error``: one of the three messages if it is a busy error, ``None`` for
    every other error. Outside any call nobody counted, so the result is uncertain."""
    if not is_busy(error):
        return None
    return getattr(error, _TOLD, None) or _worded(_CALL.get())
