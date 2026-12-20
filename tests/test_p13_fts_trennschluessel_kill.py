"""#207 Paket 13, stage E: a removal from the document index ended hard (SIGKILL) before and after each of its commits,
and in the middle of replacing separator keys, while a second process writes to the same index (K4 section 5.3).

Every case: the file stays whole (SQLite's and FTS5's checks), the writer never fails, what was committed has no
separator key of a removed word (each step replaces them before its COMMIT; a key that FTS5 itself leaves on the
first page of a segment an incremental merge of the writer has trimmed is no such key unless it is the beginning of
a removed word only), the removal stays open (the index
still holds the original) until it is run again, and the next run finishes it; afterwards no word of the removed
originals is in the bytes of the file in these cases (unused page space is a limit at file level until ``knowledge
compact``, ADR-080 section 5). Each child has a time limit. Synthetic data only."""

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

from test_p13_fts_trennschluessel import GONE, leaks, left_over, sha, stale, three_removed, whole

SOURCE = str(Path(index_module.__file__).resolve().parents[2])   # the package the tests import, for the children
LIMIT = 60          # seconds a child may take
TARGETS = [sha(1), sha(2), sha(3)]

REMOVER = r"""
import os, signal, sys
from contextlib import contextmanager
from open_intelligence.documents import index as m
directory, nth, when = sys.argv[1], int(sys.argv[2]), sys.argv[3]
targets = sys.argv[4:]
m.STEP_SECONDS = 0.0          # one chunk per transaction: as many commits as possible
m.PAUSE_SECONDS = 0.01
count, keys = [0], [0]

class Connection:
    def __init__(self, db):
        self._db = db
    def __getattr__(self, name):
        return getattr(self._db, name)
    def execute(self, sql, *args):
        if sql.startswith("UPDATE main.chunks_fts_idx"):
            result = self._db.execute(sql, *args)
            keys[0] += 1
            if keys[0] == nth and when == "key":
                os.kill(os.getpid(), signal.SIGKILL)     # in the middle of a step's keys, before its COMMIT
            return result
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
m.DocumentIndex(directory, scope="public").remove_documents(targets)
print("COMMITS", count[0], "KEYS", keys[0], flush=True)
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


def remove(directory: Path, nth: int, when: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-c", REMOVER, str(directory), str(nth), when, *TARGETS],
                          capture_output=True, text=True, timeout=LIMIT, env=environment())


def counted(tmp_path: Path) -> tuple[int, int]:
    """How many commits and replaced keys the whole removal makes (a run that is not ended, on a copy)."""
    directory = tmp_path / "zaehlen"
    three_removed(directory, "public")
    done = remove(directory, 0, "never")
    assert done.returncode == 0, done.stderr
    words = done.stdout.split()
    return int(words[1]), int(words[3])


COMMITS = 3 * (4 + 2)       # per original: one commit per chunk, one that finds none left, the rows that find it
CASES = [(nth, when) for nth in range(1, COMMITS + 1) for when in ("before", "after")] + \
        [(nth, "key") for nth in (1, 2)]


def test_the_cases_reach_every_commit_and_replaced_keys_of_a_removal(tmp_path):
    commits, keys = counted(tmp_path)
    assert commits == COMMITS and keys == 2


@pytest.mark.parametrize("nth, when", CASES, ids=[f"{n}-{w}" for n, w in CASES])
def test_a_removal_ended_anywhere_while_another_process_writes_leaves_no_key_and_is_finished_by_the_next_run(
        tmp_path, nth, when):
    directory = tmp_path / "index"
    index = three_removed(directory, "public")
    stop = tmp_path / "stop"
    writer = subprocess.Popen([sys.executable, "-c", WRITER, str(directory), str(stop),
                               str(Path(__file__).resolve().parent)],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=environment())
    try:
        deadline = time.monotonic() + LIMIT
        while not (directory / "writer-started").exists():
            assert writer.poll() is None and time.monotonic() < deadline, writer.stderr.read() if writer.poll() else ""
            time.sleep(0.01)
        done = remove(directory, nth, when)
        assert done.returncode == -9, (done.returncode, done.stderr)        # ended there, not before
        time.sleep(0.05)
    finally:
        stop.touch()
        out, err = writer.communicate(timeout=LIMIT)
    report = json.loads(out)
    assert writer.returncode == 0 and report["errors"] == [] and report["written"] > 0, (report, err)
    whole(index.path)
    assert leaks(index.path, GONE) == []                # nothing committed has such a key
    finished = nth == COMMITS and when == "after"
    assert bool(index.holds_any(TARGETS)) is not finished   # until its last commit the removal is open, and says so
    index.remove_documents(TARGETS)
    assert index.holds_any(TARGETS) == []
    assert leaks(index.path, GONE) == [] and left_over(index.path, GONE) == []
    whole(index.path)
    kept = {d["sha256"] for d in index.documents()}
    assert {sha(n) for n in range(4, 12)} <= kept and sha(report["last"]) in kept   # the others, the writer's too
    shutil.rmtree(directory)


def test_a_removal_that_ends_without_a_kill_leaves_nothing_either(tmp_path):
    index = three_removed(tmp_path / "index", "public")
    DocumentIndex(index.path.parent, scope="public").remove_documents(TARGETS)
    assert stale(index.path) == [] and leaks(index.path, GONE) == [] and left_over(index.path, GONE) == []
