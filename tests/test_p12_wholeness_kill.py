"""#207 Paket 12, Teil A: the restoring of an interrupted write ended hard (SIGKILL) at every point, before and after
SQLite rolls the journal back, while a second process writes the same database (K4 §5.3). Afterwards the database
is whole, holds the state saved before the interruption and every row the second process committed, and no journal
is left. Every child process has its own time limit."""

import json
import os
from pathlib import Path
import select
import sqlite3
import subprocess
import sys
import time

import pytest

from open_intelligence.data import store_check

from test_p12_wholeness import build, interrupt, own

LIMIT = 60
TESTS = str(Path(__file__).resolve().parent)
SRC = str(Path(__file__).resolve().parents[1] / "src")
ENV = {**os.environ, "PYTHONPATH": os.pathsep.join([SRC, TESTS]), "PYTHONDONTWRITEBYTECODE": "1"}

# The child that verifies; at ``point`` it says "at", waits for the file ``go`` and ends itself with SIGKILL.
VERIFY = r"""
import os, sys, time, json
from contextlib import contextmanager
from open_intelligence.cli_common import context
from open_intelligence.data import store_check
from open_intelligence.knowledge import store as knowledge_store
from test_redaktion_library import EVERYTHING
root, point, go = sys.argv[1], sys.argv[2], sys.argv[3]

def die():
    print("at", flush=True)
    end = time.monotonic() + 60
    while not os.path.exists(go) and time.monotonic() < end:
        time.sleep(0.01)
    os.kill(os.getpid(), 9)

restore, opener = store_check.restore, knowledge_store.database_opener
if point == "before":                       # found interrupted, nothing rolled back yet
    store_check.restore = lambda *a, **k: die()
elif point == "inside":                     # rolled back by the store's connection, which is still open
    def holding(ctx, authority):
        real = opener(ctx, authority)
        @contextmanager
        def held(*a):
            with real(*a) as db:
                yield db
                die()
        return held
    knowledge_store.database_opener = holding
elif point == "between":                    # rolled back and closed, not examined again
    def again(*a, **k):
        store_check.examine = lambda *a, **k: die()
        return restore(*a, **k)
    store_check.restore = again
elif point == "after":                      # examined again, not yet reported
    def done(*a, **k):
        restore(*a, **k)
        die()
    store_check.restore = done
report = knowledge_store.KnowledgeStore(context(root, "fall"), EVERYTHING).verify_store()
print(json.dumps({k: report[k] for k in ("problems", "notes", "damaged", "unsettled")}), flush=True)
"""

# The second process: writes one row at a time through the store and says each one once it is committed.
WRITE = r"""
import os, sys, time
from open_intelligence.cli_common import context
from open_intelligence.knowledge.store import KnowledgeStore
from open_intelligence.cases.store import CaseStore
from test_redaktion_library import EVERYTHING
root, name, stop = sys.argv[1], sys.argv[2], sys.argv[3]
ctx = context(root, "fall")
i, end = 0, time.monotonic() + 60
while not os.path.exists(stop) and time.monotonic() < end:
    try:
        if name == "cases.sqlite3":
            CaseStore(ctx).create(f"neu{i}", title=f"Neu {i}", actor="jutta")
            print(f"neu{i}", flush=True)
        else:
            print(KnowledgeStore(ctx, EVERYTHING).add_claim(f"Neu {i}", kind="hypothese", actor="jutta",
                                                            rendering="sinngemaess"), flush=True)
    except Exception as error:      # a busy database: this row is not committed, the next one is tried
        print(f"skip {type(error).__name__}", file=sys.stderr, flush=True)
    i += 1
"""


def _line(process: subprocess.Popen, timeout: float = LIMIT) -> str:
    ready, _, _ = select.select([process.stdout], [], [], timeout)
    assert ready, "a child process said nothing within its time limit"
    return process.stdout.readline().strip()


def _rows(path: Path, name: str) -> set:
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        if name == "cases.sqlite3":
            return {r[0] for r in db.execute("SELECT name FROM cases")}
        return {str(r[0]) for r in db.execute("SELECT id FROM claims")}
    finally:
        db.close()


@pytest.mark.parametrize("point", ["before", "inside", "between", "after"])
@pytest.mark.parametrize("name", ["cases.sqlite3", "wissen.sqlite3"])
def test_the_restoring_ended_at_any_point_while_another_process_writes_leaves_a_whole_database(tmp_path, name, point):
    root = tmp_path / "store"
    build(root, documents=1, claims=5)
    path = own(root) / name
    saved = _rows(path, name)
    interrupt(path)
    go, stop = tmp_path / "go", tmp_path / "stop"
    verify = subprocess.Popen([sys.executable, "-c", VERIFY, str(root), point, str(go)], stdout=subprocess.PIPE,
                              text=True, env=ENV)
    writer = None
    try:
        assert _line(verify) == "at"
        writer = subprocess.Popen([sys.executable, "-c", WRITE, str(root), name, str(stop)], stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, text=True, env=ENV)
        written = [_line(writer), _line(writer)]          # the second process writes while the first is ended
        go.touch()
        assert verify.wait(timeout=LIMIT) == -9
        again = subprocess.run([sys.executable, "-c", VERIFY, str(root), "none", str(go)], capture_output=True,
                               text=True, env=ENV, timeout=LIMIT)
        assert again.returncode == 0, again.stderr
        report = json.loads(again.stdout.strip().splitlines()[-1])
        assert not report["damaged"], report
        written += [_line(writer), _line(writer)]
        stop.touch()
        out, _ = writer.communicate(timeout=LIMIT)
        written += [line for line in out.splitlines() if line.strip()]
    finally:
        for process in (verify, writer):
            if process is not None and process.poll() is None:
                process.kill()
                process.wait(timeout=LIMIT)
    assert not Path(f"{path}-journal").exists()
    assert store_check.examine(path) is None
    assert sqlite3.connect(f"file:{path}?mode=ro", uri=True).execute("PRAGMA integrity_check").fetchall() == [("ok",)]
    rows = _rows(path, name)
    assert saved <= rows                                   # the state saved before the interruption
    assert set(written) <= rows                            # every row the second process committed
    report = subprocess.run([sys.executable, "-c", VERIFY, str(root), "none", str(go)], capture_output=True,
                            text=True, env=ENV, timeout=LIMIT)
    assert json.loads(report.stdout.strip().splitlines()[-1]) == {"problems": [], "notes": [
        store_check.FTS_CONTENT_NOTE], "damaged": False, "unsettled": False}
