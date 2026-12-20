"""Paket 12, wait step (#207): a removal from the document index ended hard (SIGKILL) where a step's commit was
refused, while a second process writes to the same index (K4 section 5.3).

In the child a read in progress (an open cursor of a second connection, started once the removal holds the write
lock) holds the first commit up past its short wait, so that commit is refused and the step rolled back. The child
ends itself right after the refused COMMIT (it still holds the lock that stops new readers, and its journal is on
disk), right before or right after that ROLLBACK. Every case: the file stays whole, the writer never fails, the removal run again finishes it, and the
marker word is nowhere in the file in these cases (a check of these cases, no promise for every file: pieces can
remain in the unused space of pages until the store is compacted, ADR-080 section 5). Each child has a time limit. Synthetic data only.
"""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

import pytest

from test_p11_index_kill import LIMIT, WRITER, environment, prepared
from test_p11_index_removal import NONE, checked, marked, sha

REMOVER = r"""
import os, signal, sys, threading
from contextlib import contextmanager
from open_intelligence.documents import index as m
directory, how, target, point = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
index = m.DocumentIndex(directory, scope="public")
held, rolled_back = threading.Event(), threading.Event()

def hold():                      # a read in progress until the removal rolled back once
    import traceback
    try:
        with index._db() as db:
            cursor = db.execute("SELECT id FROM chunks")
            cursor.fetchone()
            held.set()
            rolled_back.wait(20)
            cursor.close()
    except BaseException:
        traceback.print_exc()
        raise
seen = {"refused": 0}

class Connection:
    def __init__(self, db):
        self._db = db
    def __getattr__(self, name):
        return getattr(self._db, name)
    def execute(self, sql, *args):
        if sql == "ROLLBACK" and seen["refused"] == 1 and point == "rollback-before":
            os.kill(os.getpid(), signal.SIGKILL)
        try:
            result = self._db.execute(sql, *args)
            if sql == "BEGIN IMMEDIATE" and not held.is_set():
                # the read starts once the removal holds the write lock (so the writer cannot take it first and
                # wait for this read itself), and runs until the removal rolled back once
                threading.Thread(target=hold, daemon=True).start()
                if not held.wait(20):
                    sys.exit("the read was not held")
            return result
        except Exception:
            if sql == "COMMIT":
                seen["refused"] += 1
                if point == "refused-commit-after":
                    os.kill(os.getpid(), signal.SIGKILL)
            raise
        finally:
            if sql == "ROLLBACK" and seen["refused"] == 1:
                if point == "rollback-after":
                    os.kill(os.getpid(), signal.SIGKILL)
                rolled_back.set()

real = m.DocumentIndex._db
@contextmanager
def watched(self, **options):
    with real(self, **options) as db:
        yield Connection(db) if threading.current_thread() is threading.main_thread() else db
m.DocumentIndex._db = watched
done = index.remove_capture(target) if how == "capture" else index.remove_documents([target])
print("REFUSED", seen["refused"], flush=True)
"""

POINTS = ["refused-commit-after", "rollback-before", "rollback-after"]
CASES = [(how, point) for how in ("capture", "documents") for point in POINTS]


def remove(directory: Path, how: str, point: str) -> subprocess.CompletedProcess:
    target = "r1" if how == "capture" else sha(1)
    return subprocess.run([sys.executable, "-c", REMOVER, str(directory), how, target, point],
                          capture_output=True, text=True, timeout=LIMIT, env=environment())


@pytest.mark.parametrize("how", ["capture", "documents"])
def test_the_read_in_progress_refuses_the_first_commit(tmp_path, how):
    """Without an end: the child's first commit is refused once, and the removal still finishes."""
    directory = tmp_path / "index"
    index = prepared(directory, False)
    done = remove(directory, how, "never")
    assert done.returncode == 0, done.stderr
    assert done.stdout.split() == ["REFUSED", "1"]
    assert index.holds_any([sha(1)]) == [] and marked(index.path) == NONE
    checked(index.path)


@pytest.mark.parametrize("how, point", CASES, ids=[f"{h}-{p}" for h, p in CASES])
def test_a_removal_ended_at_a_refused_commit_while_another_process_writes_is_finished_by_the_next_run(
        tmp_path, how, point):
    directory = tmp_path / "index"
    index = prepared(directory, False)
    stop = tmp_path / "stop"
    writer = subprocess.Popen([sys.executable, "-c", WRITER, str(directory), str(stop),
                               str(Path(__file__).resolve().parent)],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=environment())
    try:
        deadline = time.monotonic() + LIMIT
        while not (directory / "writer-started").exists():
            assert writer.poll() is None and time.monotonic() < deadline, writer.stderr.read() if writer.poll() else ""
            time.sleep(0.01)
        done = remove(directory, how, point)
        assert done.returncode == -9, (done.returncode, done.stderr)        # ended there, not before
        time.sleep(0.05)
    finally:
        stop.touch()
        out, err = writer.communicate(timeout=LIMIT)
    report = json.loads(out)
    assert writer.returncode == 0 and report["errors"] == [] and report["written"] > 0, (report, err)
    checked(index.path)
    assert index.holds_any([sha(1)]) == [sha(1)]          # nothing of the refused step stayed; still found
    again = index.remove_capture("r1") if how == "capture" else index.remove_documents([sha(1)])
    assert again["documents"] == 1 and index.holds_any([sha(1)]) == []
    assert marked(index.path) == NONE
    checked(index.path)
    kept = {d["sha256"] for d in index.documents()}
    assert {sha(n) for n in range(2, 10)} <= kept and sha(report["last"]) in kept   # the others, the writer's too
    shutil.rmtree(directory)
