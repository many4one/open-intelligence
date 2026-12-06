"""What a person is told when a database of the store is busy, by what the call had changed by then (K3a, #198 4.11).

Another process or thread may hold a database for longer than a connection waits. SQLite then gives up with
``SQLITE_BUSY`` or ``SQLITE_LOCKED``. Nothing here changes a lock, a time limit, a transaction, the order of the
writes or a deletion; this module only decides what may truthfully be said afterwards, and that depends on what
the failing call had **actually changed** by then, in any database or file of the store. A call ends in one of
five states:

1. ``NOTHING`` – no content changed (the failure came before the call's first effective change, or inside a
   transaction that was then rolled back): ``NOTHING_STORED``, the only message that invites a plain repetition;
2. ``SAVED`` – content was stored, a later step failed: ``STORED``, never „nichts gespeichert“;
3. ``PARTLY_DELETED`` – a deletion changed something (an erasure of its wording in another database, a removed
   text file, a new deletion identifier, a step of the erasure of a proof) and has not finished: ``PARTLY_DELETED``.
   After an erasure it is never said that nothing changed;
4. ``UNKNOWN`` – it is not known what happened: a ``COMMIT`` failed and the database did not confirm that its
   transaction was undone, a ``ROLLBACK`` failed (a busy error whose ``__context__`` is busy as well), a busy error
   came inside the steps of the erasure of a proof (``unclear``: its file steps are not recorded one by one), or
   nobody recorded for this call: ``UNCERTAIN``, with no word about what is stored. It wins over every other state;
5. ``DONE`` – the call ended without an error: ``COMPLETED`` (not shown as a busy message; the entry point
   answers as it always did).

So the call itself remembers what it changed, for as long as it runs: an entry point (a request of the Redaktion,
a background job, a ``knowledge`` command) opens ``call()``; the stores report each effective change to it. Only
**effective** changes count: a database row inserted, changed or deleted and committed, or a file of the store
written, replaced or removed. An empty transaction is not counted (``KnowledgeStore._transaction`` counts a
``COMMIT`` only when ``total_changes`` of its connection grew inside it). The recording sites:

- ``KnowledgeStore._transaction`` (``committed``, ``commit_failed``, ``commit_undone``);
- ``KnowledgeStore._put_text`` after the text file is renamed into place; ``_block_rows`` and
  ``_remove_unneeded_texts`` after a text file is removed; ``_delete_object`` after the new deletion identifier is
  written (``deletion_started``) and once the deletion has finished (``deletion_finished``);
  ``complete_run_proofs`` around the erasure of proofs (``unclear``);
- ``OriginalStore.put`` once the retrieval is committed; ``CaseStore._insert_member`` once the member row is
  inserted;
- ``erasure.Context.erase_elsewhere`` after each other database committed changed rows, and
  ``erasure.complete_run_proofs`` after each order is recorded as done or abandoned.

**Derived state is not counted** (owner's decision): a schema upgrade (``sqlite_schema.upgrade``), the claim index
and the search index of documents are rebuilt from the stored content and say nothing about what a person stored.
(A deletion's erasure in the search index is a step of the deletion and is counted as such.)

Every recording function is safe: it never raises, whatever goes wrong while recording (no record, a damaged
record), so no new error can follow a ``COMMIT``. The record lives in a ``ContextVar`` that each call sets for
itself: a thread started outside a call (a background job) has none until its own ``call()``, so requests and jobs
never count for each other.

Only an error that *is* busy gets one of these messages: ``sqlite3.OperationalError`` whose primary result code
is ``SQLITE_BUSY`` or ``SQLITE_LOCKED``. Every other database error (damaged, read-only, I/O, full) stays the
error it is; ``message`` returns ``None`` for it.

Limit: only the stores named above record. What another store changes in the same call (the entity store, a
report, a journal entry of the deletion of an original, the files of ``data.scope``) is not recorded; the entry
points that use this module call none of them besides a deletion's erasure (recorded) and the deletion of an
original (``originals delete``, which reports its own steps and is no entry point of this module).
"""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
import sqlite3

# The five states of a call.
NOTHING, SAVED, PARTLY_DELETED, UNKNOWN, DONE = "nothing", "saved", "partly_deleted", "unknown", "done"

# The wording of #198 section 4.11 and of its sub-package „Änderungserfassung“, shown as it is by every entry point.
NOTHING_STORED = "Der Speicher ist gerade belegt; nichts wurde gespeichert, bitte erneut versuchen"
STORED = ("Gespeichert; ein Folgeschritt konnte nicht ausgeführt werden (Speicher belegt). Bitte den Stand prüfen "
          "und den Folgeschritt erneut auslösen")
PARTLY_DELETED_TEXT = ("Löschung teilweise durchgeführt, Abschluss ausstehend (Speicher belegt). Bitte dieselbe "
                       "Löschung erneut auslösen: sie setzt fort, was fehlt; meldet sie dann, es sei schon gelöscht, "
                       "ist die Löschung abgeschlossen")
UNCERTAIN = "Ergebnis ungewiss; bitte den Stand prüfen"
COMPLETED = "Auftrag vollständig abgeschlossen"
MESSAGES = {NOTHING: NOTHING_STORED, SAVED: STORED, PARTLY_DELETED: PARTLY_DELETED_TEXT, UNKNOWN: UNCERTAIN,
            DONE: COMPLETED}

_PRIMARY_BUSY = (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED)
_TOLD = "_open_intelligence_busy"   # attribute of an error: the state of the call it ended


@dataclass
class _Call:
    changes: int = 0          # effective changes of this call (rows committed, files written or removed)
    erasing: bool = False     # a deletion of this call changed something and has not finished
    unconfirmed: int = 0      # failed COMMITs whose transaction was not confirmed as undone
    unclear: bool = False     # a busy error came where the changes are not recorded one by one
    state: str | None = None  # how the call ended, once it has (one of the five states; None: another error)


_CALL: ContextVar[_Call | None] = ContextVar("sqlite_busy_call", default=None)


def is_busy(error: BaseException) -> bool:
    """Whether ``error`` says that a database was busy: by its primary result code (the low byte of
    ``sqlite_errorcode``, so extended codes such as ``SQLITE_BUSY_SNAPSHOT`` count), never by its wording."""
    code = getattr(error, "sqlite_errorcode", None)
    return isinstance(error, sqlite3.OperationalError) and isinstance(code, int) and code & 0xFF in _PRIMARY_BUSY


@contextmanager
def call():
    """One call of an entry point; yields its record. A busy error that ends it is marked with the state of this
    call at this moment, so the message stays true wherever the error is shown later (a job's error is shown by a
    later request, which has changed nothing itself). A call inside another one records on its own and hands its
    record on when it ends."""
    record = _Call()
    token = _CALL.set(record)
    try:
        yield record
        record.state = DONE
    except sqlite3.OperationalError as error:
        if is_busy(error):
            if not hasattr(error, _TOLD):
                setattr(error, _TOLD, _state(record, error))
            record.state = getattr(error, _TOLD)
        raise
    finally:
        _CALL.reset(token)
        outer = _CALL.get()
        if outer is not None:
            outer.changes += record.changes
            outer.erasing = outer.erasing or record.erasing
            outer.unconfirmed += record.unconfirmed
            outer.unclear = outer.unclear or record.unclear


def _record(change) -> None:
    """Apply ``change`` to the record of the running call; never raises (recording is no error source)."""
    try:
        record = _CALL.get()
        if record is not None:
            change(record)
    except Exception:  # noqa: BLE001 - a record that cannot be kept changes nothing of what the call did
        pass


def changed(*, erasure: bool = False) -> None:
    """The running call made an effective change outside ``KnowledgeStore._transaction``: a committed row of
    another database, or a file of the store written, replaced or removed. ``erasure``: the change is a step of a
    deletion (until ``deletion_finished``, a busy error is worded ``PARTLY_DELETED``)."""
    def note(record):
        record.changes += 1
        record.erasing = record.erasing or erasure
    _record(note)


def committed(*, changes: bool = True) -> None:
    """A write transaction of the running call was committed; ``changes``: whether it changed a row (an empty
    transaction is no change)."""
    if changes:
        changed()


def commit_failed() -> None:
    """A ``COMMIT`` of the running call failed. Until ``commit_undone`` it is not known how its transaction ended."""
    def note(record):
        record.unconfirmed += 1
    _record(note)


def commit_undone() -> None:
    """The transaction of the ``COMMIT`` that just failed was rolled back, and the database confirmed it."""
    def note(record):
        record.unconfirmed -= 1
    _record(note)


def deletion_started() -> None:
    """A deletion of the running call wrote its new deletion identifier: from now on it has changed something."""
    changed(erasure=True)


def deletion_finished() -> None:
    """The deletion of the running call has finished every step (and what earlier deletions left unfinished)."""
    def note(record):
        record.erasing = False
    _record(note)


@contextmanager
def unclear():
    """Steps whose changes are not recorded one by one (files changed before and after their transactions): a
    busy error that comes out of them leaves the result of the call uncertain. Only records; the error is
    raised as it is."""
    try:
        yield
    except sqlite3.OperationalError as error:
        if is_busy(error):
            def note(record):
                record.unclear = True
            _record(note)
        raise


def _rollback_failed(error: BaseException) -> bool:
    """A busy error raised while another busy error was handled: a ``ROLLBACK`` (or another step of the handling)
    failed, so it is not known how the transaction ended."""
    context = error.__context__
    return context is not None and is_busy(context)


def _state(record: _Call | None, error: BaseException | None = None) -> str:
    if record is None or record.unconfirmed or record.unclear or (error is not None and _rollback_failed(error)):
        return UNKNOWN
    if record.erasing:
        return PARTLY_DELETED
    return SAVED if record.changes else NOTHING


def state(error: BaseException) -> str | None:
    """The state a busy ``error`` leaves the call in that it ended (or the running call, if it has not ended
    yet); ``None`` for every other error. Outside any call nobody recorded, so the result is uncertain."""
    if not is_busy(error):
        return None
    try:
        return getattr(error, _TOLD, None) or _state(_CALL.get(), error)
    except Exception:  # noqa: BLE001 - a damaged record says nothing certain
        return UNKNOWN


def message(error: BaseException) -> str | None:
    """What to tell the person about ``error``: the message of its state if it is a busy error, ``None`` for
    every other error."""
    told = state(error)
    return None if told is None else MESSAGES[told]
