"""The child processes of the test of ``case correct`` ended dead at its commit while a second process writes
(``test_p9_case_correct``, K4 §5.3), importable by name so that a spawned process can run them: a spawned child
unpickles its target by module name, and the test module itself is not importable there on every platform."""

import contextlib
import os
import time

from open_intelligence.cases.store import CaseStore
from open_intelligence.cli_common import context, operator_authority
from open_intelligence.core.foundation import Operation

CHILD_LIMIT = 60        # seconds per child process
WRITES = 40


def child_writer(root, started, inside):
    """The second process: records ``WRITES`` searches one by one, each in its own transaction; after the first half
    it waits until the correction is inside its transaction, so the rest wait for its write lock."""
    store = CaseStore(context(root, "fall"))
    for number in range(WRITES):
        if number == WRITES // 2:
            started.set()
            inside.wait(CHILD_LIMIT)
        store.record_search("f", source="zweiter", query=f"q{number}", found=None, taken=0, actor="other")


def child_correct_and_die(root, when, started, inside):
    """``case correct`` of member 1, ended dead right before or right after its COMMIT."""
    real = CaseStore._db

    class Dying:
        def __init__(self, connection):
            self._connection = connection

        def execute(self, sql, *args):
            if sql == "COMMIT" and when == "before":
                os._exit(9)
            result = self._connection.execute(sql, *args)
            if sql == "BEGIN IMMEDIATE":
                inside.set()
                time.sleep(0.5)                 # the writer now waits for this transaction's lock
            if sql == "COMMIT":
                os._exit(9)
            return result

        def __getattr__(self, name):
            return getattr(self._connection, name)

    @contextlib.contextmanager
    def db(store, **kwargs):
        with real(store, **kwargs) as connection:
            yield Dying(connection)
    CaseStore._db = db
    started.wait(CHILD_LIMIT)
    CaseStore(context(root, "fall")).correct("f", member=1, label="Abgebrochen", actor="tester",
                                             authority=operator_authority("tester", {Operation.READ}))
