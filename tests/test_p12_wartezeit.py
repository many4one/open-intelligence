"""Paket 12, wait step (#207; review of Paket 11, finding B2): a removal from the document index shuts readers out
only briefly.

In the rollback journal a COMMIT stops new readers and then waits for every read already running. A step of a
removal therefore waits only ``COMMIT_WAITS[attempt]`` for the reads in progress; if they go on longer, the step is
rolled back (the readers get in at once), and after ``PAUSE_SECONDS`` it runs again. A write lock another writer
holds is waited for in the same way; after ``GIVE_UP_SECONDS`` the removal fails as before ("database is locked")
and stays open. Each test holds the file from a second connection of the same index in a thread. Synthetic data.
"""

from __future__ import annotations

from contextlib import contextmanager
import sqlite3
import threading
import time

import pytest

from open_intelligence.documents import index as index_module
from open_intelligence.documents.index import DocumentIndex

from test_p11_index_removal import NONE, checked, marked, put, sha

REMOVER = "p12-remover"


def holding(index, *, write: bool, seconds: float):
    """A thread that holds the file from its own connection: a read in progress (an open cursor) or the write lock
    (BEGIN IMMEDIATE), for ``seconds``. Returns the thread (started once the lock is held) and an event that ends
    the hold early."""
    held, release = threading.Event(), threading.Event()

    def hold():
        with index._db() as db:
            if write:
                db.execute("BEGIN IMMEDIATE")
            cursor = db.execute("SELECT id FROM chunks")
            cursor.fetchone()
            held.set()
            release.wait(seconds)
            cursor.close()
            if write:
                db.execute("ROLLBACK")
    thread = threading.Thread(target=hold, daemon=True)
    thread.start()
    assert held.wait(10)
    return thread, release


def removing(index, how: str = "documents"):
    """The removal in its own thread; returns the thread and a dict that gets its result or error and duration."""
    outcome = {}

    def run():
        began = time.monotonic()
        try:
            outcome["result"] = index.remove_documents([sha(1)]) if how == "documents" else index.remove_capture("r1")
        except Exception as error:       # noqa: BLE001 - the test looks at it
            outcome["error"] = error
        outcome["seconds"] = time.monotonic() - began
    thread = threading.Thread(target=run, name=REMOVER, daemon=True)
    thread.start()
    return thread, outcome


@pytest.fixture
def traced(monkeypatch):
    """The statements the removing thread's connection sends, in order (failed ones too; without the ones SQLite
    runs inside them, which the trace marks with "--")."""
    sent = []
    real = DocumentIndex._db

    @contextmanager
    def tracing(self, **options):
        with real(self, **options) as db:
            if threading.current_thread().name == REMOVER:
                db.set_trace_callback(lambda statement: statement.startswith("--") or sent.append(statement))
            yield db
    monkeypatch.setattr(DocumentIndex, "_db", tracing)
    return sent


def test_a_long_read_does_not_hold_other_readers_up_behind_a_removal(tmp_path, monkeypatch):
    """A read in progress for 12 s: the removal's commit waits for it at most ``COMMIT_WAITS``, then lets the
    readers in again; a reader by key never waits as long as the long read (before: as long as it). The
    readers may wait 30 s here instead of 5 s: one that gave up would hide that it was held up."""
    monkeypatch.setattr("open_intelligence.documents.index.TIMEOUT_SECONDS", 30)
    index = DocumentIndex(tmp_path, scope="public")
    put(index, 1, chunks=30, marked=True)
    put(index, 2)
    holder, release = holding(index, write=False, seconds=12.0)
    waits, stop = [], threading.Event()

    def read():
        while not stop.is_set():
            began = time.monotonic()
            assert index.current(sha(2))["chunk_count"] == 6
            waits.append(time.monotonic() - began)
            time.sleep(0.01)
    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    remover, outcome = removing(index)
    remover.join(30)
    holder.join(10)
    stop.set()
    reader.join(10)
    assert "error" not in outcome and outcome["result"]["chunks"] == 30
    assert outcome["seconds"] >= 10           # it could only commit once the long read had ended
    assert max(waits) < 4.0, max(waits)       # COMMIT_WAITS end at 1 s; before, a reader waited the whole 12 s
    assert marked(index.path) == NONE
    checked(index.path)


def test_a_refused_commit_is_rolled_back_and_the_step_runs_again_with_a_longer_wait(tmp_path, traced):
    """The read goes on until the removal has sent its third COMMIT, not for a fixed time: on a slow machine the
    removal reaches its first COMMIT late, and a read of fixed length ended during the second wait."""
    index = DocumentIndex(tmp_path, scope="public")
    put(index, 1, chunks=8, marked=True)
    holder, release = holding(index, write=False, seconds=60.0)
    remover, outcome = removing(index)
    deadline = time.monotonic() + 30
    while traced.count("COMMIT") < 3 and remover.is_alive() and time.monotonic() < deadline:
        time.sleep(0.01)
    release.set()
    remover.join(30)
    holder.join(10)
    assert "error" not in outcome and outcome["result"]["chunks"] == 8
    commits = [i for i, statement in enumerate(traced) if statement == "COMMIT"]
    waits = [int(traced[i - 1].rsplit(" ", 1)[1]) for i in commits]
    assert all(traced[i - 1].startswith("PRAGMA busy_timeout = ") for i in commits)
    assert all(traced[i + 1] == "PRAGMA busy_timeout = 5000" for i in commits)     # the lock wait is back
    assert waits[:3] == [250, 500, 1000] and set(waits[3:]) <= {1000, 250}         # refused while the read went on
    refused = [i for i in commits if traced[i + 2:i + 3] == ["ROLLBACK"]]
    assert len(refused) >= 2 and all(traced[i + 3] == "BEGIN IMMEDIATE" for i in refused)
    assert marked(index.path) == NONE
    checked(index.path)


@pytest.mark.parametrize("how", ["documents", "capture"])
def test_every_commit_of_a_removal_waits_only_briefly_also_the_last(tmp_path, traced, how):
    """The chunks' steps and the last transaction (captures, aborted runs, document row) alike."""
    index = DocumentIndex(tmp_path, scope="public")
    put(index, 1, chunks=6, marked=True)
    remover, outcome = removing(index, how)
    remover.join(30)
    assert "error" not in outcome
    commits = [i for i, statement in enumerate(traced) if statement == "COMMIT"]
    assert len(commits) == 2           # one step of chunks, then the rows that find the original
    assert all(traced[i - 1] == "PRAGMA busy_timeout = 250" and traced[i + 1] == "PRAGMA busy_timeout = 5000"
               for i in commits)
    assert traced.count("BEGIN IMMEDIATE") == 2
    assert index.holds_any([sha(1)]) == [] and marked(index.path) == NONE


def test_a_write_lock_held_longer_than_the_timeout_is_waited_for_again(tmp_path, monkeypatch):
    monkeypatch.setattr(index_module, "TIMEOUT_SECONDS", 0.2)
    index = DocumentIndex(tmp_path, scope="public")
    put(index, 1, chunks=6, marked=True)
    holder, release = holding(index, write=True, seconds=1.0)
    remover, outcome = removing(index)
    remover.join(30)
    holder.join(10)
    assert "error" not in outcome and outcome["result"]["documents"] == 1
    assert outcome["seconds"] >= 0.7
    assert index.holds_any([sha(1)]) == [] and marked(index.path) == NONE


@pytest.mark.parametrize("write", [True, False], ids=["write-lock", "read-in-progress"])
def test_a_removal_that_cannot_get_the_file_gives_up_and_stays_open(tmp_path, monkeypatch, traced, write):
    monkeypatch.setattr(index_module, "TIMEOUT_SECONDS", 0.1)
    monkeypatch.setattr(index_module, "GIVE_UP_SECONDS", 0.6)
    index = DocumentIndex(tmp_path, scope="public")
    put(index, 1, chunks=6, marked=True)
    put(index, 2)
    # The file is held until the removal has ended, so it can only end by giving up, however slow the machine.
    holder, release = holding(index, write=write, seconds=60.0)
    remover, outcome = removing(index)
    remover.join(30)
    assert not remover.is_alive()
    release.set()
    holder.join(10)
    assert isinstance(outcome.get("error"), sqlite3.OperationalError), outcome
    assert "locked" in str(outcome["error"])
    if write:
        assert outcome["seconds"] < 3.0
    else:
        # It gives up at the first refused commit once GIVE_UP_SECONDS have passed since the first refusal: the
        # second commit (after 0.25 s, a pause and 0.5 s) or at the latest the third (it alone waits 1.0 s); every
        # refused commit is rolled back. Counted, not timed: a slow machine takes longer for the steps in between.
        commits = [i for i, statement in enumerate(traced) if statement == "COMMIT"]
        assert 2 <= len(commits) <= 3, traced
        assert [traced[i - 1] for i in commits] == [f"PRAGMA busy_timeout = {ms}" for ms in (250, 500, 1000)][:len(commits)]
        assert all(traced[i + 1:i + 3] == ["PRAGMA busy_timeout = 100.0", "ROLLBACK"] for i in commits), traced
    assert index.holds_any([sha(1), sha(2)]) == [sha(1), sha(2)]          # still found, so finished later
    assert index.remove_documents([sha(1)])["documents"] == 1
    assert index.holds_any([sha(1), sha(2)]) == [sha(2)] and marked(index.path) == NONE
    checked(index.path)


def busy_error() -> sqlite3.OperationalError:
    error = sqlite3.OperationalError("database is locked")
    error.sqlite_errorcode = sqlite3.SQLITE_BUSY
    return error


@pytest.mark.parametrize("error", [busy_error, lambda: sqlite3.OperationalError("no such table: x")],
                         ids=["busy-inside-the-step", "other"])
def test_an_error_inside_a_step_is_raised_at_once_and_rolled_back(tmp_path, monkeypatch, error):
    """Only a refused write lock or commit runs a step again; an error of the step's own statements does not."""
    monkeypatch.setattr(index_module, "GIVE_UP_SECONDS", 1.0)
    index = DocumentIndex(tmp_path, scope="public")
    put(index, 1, chunks=3)
    calls = []

    def work():
        calls.append(1)
        db.execute("DELETE FROM chunks WHERE sha256 = ?", (sha(1),))
        raise error()
    with index._db() as db:
        with pytest.raises(sqlite3.OperationalError):
            DocumentIndex._step(db, work)
        assert not db.in_transaction
    assert calls == [1] and len(index.chunks(sha(1))) == 3


def test_the_pause_between_steps_is_longer_than_a_try_of_sqlites_busy_handler():
    """SQLite's busy handler tries again every 100 ms at most; a pause longer than that lets a waiting reader or
    writer in (with 0.02 s the reader of the first test slept through the gaps and waited 2.2 s). The waits of a
    commit grow and end at 1 s (a reader waits behind a removal at most about that long plus the writing of one
    commit, which this test does not bound)."""
    assert index_module.PAUSE_SECONDS > 0.1
    assert list(index_module.COMMIT_WAITS) == sorted(index_module.COMMIT_WAITS)
    assert index_module.COMMIT_WAITS[0] <= 0.25 and index_module.COMMIT_WAITS[-1] <= 1.0
