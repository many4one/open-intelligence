"""Paket 11 (#207), part A: a removal from the document index ended hard (SIGKILL) before and after each of its
commits while a second process writes to the same index (K4 section 5.3).

Every case: the file stays whole (SQLite's and FTS5's checks), the writer never fails, and the removal run again
finds what is left and finishes it; afterwards the marker word is nowhere in the file in these cases (a check of
these cases, no promise for every file: pieces can remain in the unused space of pages until the store is
compacted, ADR-080 section 5). The removal runs in a child
process that ends itself at the chosen commit; each child has a time limit. Synthetic data only.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

import pytest

from open_intelligence.documents import index as index_module
from open_intelligence.documents.index import DocumentIndex

from test_p11_index_removal import NONE, checked, marked, older_index, put, sha

SOURCE = str(Path(index_module.__file__).resolve().parents[2])   # the package the tests import, for the children
CHUNKS = 4
LIMIT = 60          # seconds a child may take

REMOVER = r"""
import os, signal, sys
from contextlib import contextmanager
from open_intelligence.documents import index as m
directory, how, target, nth, when = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5]
m.STEP_SECONDS = 0.0          # one chunk per transaction: as many commits as possible
m.PAUSE_SECONDS = 0.01
count = [0]

class Connection:
    def __init__(self, db):
        self._db = db
    def __getattr__(self, name):
        return getattr(self._db, name)
    def execute(self, sql, *args):
        if sql != "COMMIT":
            return self._db.execute(sql, *args)
        count[0] += 1
        if count[0] == nth and when == "before":
            os.kill(os.getpid(), signal.SIGKILL)
        result = self._db.execute(sql, *args)
        if count[0] == nth and when == "after":
            os.kill(os.getpid(), signal.SIGKILL)
        return result

real = m.DocumentIndex._db
@contextmanager
def watched(self, **options):
    with real(self, **options) as db:
        yield Connection(db)
m.DocumentIndex._db = watched
index = m.DocumentIndex(directory, scope="public")
done = index.remove_capture(target) if how == "capture" else index.remove_documents([target])
print("COMMITS", count[0], flush=True)
"""

WRITER = r"""
import json, sqlite3, sys, time
from pathlib import Path
from open_intelligence.documents.index import DocumentIndex
sys.path.insert(0, sys.argv[3])
from test_p11_index_removal import put
directory, stop = sys.argv[1], Path(sys.argv[2])
index = DocumentIndex(directory, scope="public")
written, errors, n = 0, [], 100
Path(directory, "writer-started").touch()
while not stop.exists():
    try:
        put(index, n)
        written += 1
    except sqlite3.Error as error:
        errors.append(str(error))
    n += 1
    time.sleep(0.003)
print(json.dumps({"written": written, "errors": errors, "last": n - 1}), flush=True)
"""


def environment():
    env = dict(os.environ)
    env["PYTHONPATH"] = SOURCE + os.pathsep + env.get("PYTHONPATH", "")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def prepared(directory: Path, older: bool) -> DocumentIndex:
    index = older_index(directory) if older else DocumentIndex(directory, scope="public")
    for n in range(2, 8):
        put(index, n)
    put(index, 1, chunks=CHUNKS, marked=True)
    put(index, 1, chunks=CHUNKS, marked=True, version="b")    # its earlier text is in the segments too
    for n in range(8, 10):
        put(index, n)
    return index


def remove(directory: Path, how: str, nth: int, when: str) -> subprocess.CompletedProcess:
    target = "r1" if how == "capture" else sha(1)
    return subprocess.run([sys.executable, "-c", REMOVER, str(directory), how, target, str(nth), when],
                          capture_output=True, text=True, timeout=LIMIT, env=environment())


def commits(tmp_path: Path, older: bool, how: str) -> int:
    """How many commits the whole removal makes (a run that is not ended, on a copy)."""
    directory = tmp_path / f"zaehlen-{older}-{how}"
    prepared(directory, older)
    done = remove(directory, how, 0, "never")
    assert done.returncode == 0, done.stderr
    return int(done.stdout.split()[-1])


# old index: the conversion, the one cleanup of old separator keys (Paket 13, one step on this small index), one
# commit per chunk, one that finds none left, the rows that find it; new: neither conversion nor cleanup
CASES = [(older, how, nth, when) for older in (True, False) for how in ("capture", "documents")
         for nth in range(1, CHUNKS + 5 if older else CHUNKS + 3) for when in ("before", "after")]


def test_the_cases_reach_every_commit_of_a_removal(tmp_path):
    for older in (True, False):
        for how in ("capture", "documents"):
            assert commits(tmp_path, older, how) == CHUNKS + (4 if older else 2)


@pytest.mark.parametrize("older, how, nth, when", CASES,
                         ids=[f"{'older' if o else 'new'}-{h}-{n}-{w}" for o, h, n, w in CASES])
def test_a_removal_ended_at_any_commit_while_another_process_writes_is_finished_by_the_next_run(tmp_path, older,
                                                                                              how, nth, when):
    directory = tmp_path / "index"
    index = prepared(directory, older)
    stop = tmp_path / "stop"
    writer = subprocess.Popen([sys.executable, "-c", WRITER, str(directory), str(stop),
                               str(Path(__file__).resolve().parent)],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=environment())
    try:
        deadline = time.monotonic() + LIMIT
        while not (directory / "writer-started").exists():
            assert writer.poll() is None and time.monotonic() < deadline, writer.stderr.read() if writer.poll() else ""
            time.sleep(0.01)
        done = remove(directory, how, nth, when)
        assert done.returncode == -9, (done.returncode, done.stderr)        # ended at that commit, not before
        time.sleep(0.05)
    finally:
        stop.touch()
        out, err = writer.communicate(timeout=LIMIT)
    report = json.loads(out)
    assert writer.returncode == 0 and report["errors"] == [] and report["written"] > 0, (report, err)
    checked(index.path)
    again = index.remove_capture("r1") if how == "capture" else index.remove_documents([sha(1)])
    assert again["converted"] is False or (older and nth == 1 and when == "before")
    assert index.holds_any([sha(1)]) == [] and index.secure()
    assert marked(index.path) == NONE
    checked(index.path)
    kept = {d["sha256"] for d in index.documents()}
    assert {sha(n) for n in range(2, 10)} <= kept and sha(report["last"]) in kept   # the others, the writer's too
    shutil.rmtree(directory)
