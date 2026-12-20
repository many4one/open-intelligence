"""#207 Paket 13, owner decision of 20.12.2026: the one cleanup of the keys earlier removals left, ended hard (SIGKILL)
before and after each of its commits while a second process writes to the same index (K4 section 5.3).

Every case: the file stays whole (SQLite's and FTS5's checks), the writer never fails, the mark of the cleanup is
set only by its last commit (a cleanup that is ended starts again at the next removal), and the next removal leaves
no stale key and no key of a removed word. Each child has a time limit. Synthetic data only."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

import pytest

from test_p13_alte_trennschluessel import from_before, marked
from test_p13_fts_trennschluessel import GONE, leaks, sha, stale, whole
from test_p13_fts_trennschluessel_kill import LIMIT, WRITER, environment

REMOVER = r"""
import os, signal, sys
from contextlib import contextmanager
from open_intelligence.documents import index as m
directory, nth, when = sys.argv[1], int(sys.argv[2]), sys.argv[3]
m.STEP_SECONDS = 0.0
m.PAUSE_SECONDS = 0.01
m._CLEAN_PORTION = 3          # a few keys per step: many commits of the cleanup
count, cleanup, mark = [0], [0], [False]

class Connection:
    def __init__(self, db):
        self._db = db
    def __getattr__(self, name):
        return getattr(self._db, name)
    def execute(self, sql, *args):
        if sql == m.CLEANED_ON:
            mark[0] = True
        if sql != "COMMIT":
            return self._db.execute(sql, *args)
        count[0] += 1
        if (count[0] == nth and when == "before") or (mark[0] and when == "mark-before"):
            os.kill(os.getpid(), signal.SIGKILL)
        result = self._db.execute(sql, *args)
        if (count[0] == nth and when == "after") or (mark[0] and when == "mark-after"):
            os.kill(os.getpid(), signal.SIGKILL)
        return result

real = m.DocumentIndex._db
@contextmanager
def watched(self, **options):
    with real(self, **options) as db:
        yield Connection(db)
m.DocumentIndex._db = watched
real_clean = m.DocumentIndex._clean_old_separators
def counting(db):
    result = real_clean(db)
    cleanup[0] = count[0]
    return result
m.DocumentIndex._clean_old_separators = staticmethod(counting)
done = m.DocumentIndex(directory, scope="public").remove_documents([m_sha for m_sha in sys.argv[4:]])
print("COMMITS", count[0], "CLEANUP", cleanup[0], "CLEANED", done["cleaned"], flush=True)
"""


def index_of(directory: Path):
    from open_intelligence.documents.index import DocumentIndex
    return DocumentIndex(directory, scope="public")


def remove(directory: Path, nth: int, when: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-c", REMOVER, str(directory), str(nth), when, sha(12)],
                          capture_output=True, text=True, timeout=LIMIT, env=environment())


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    patch = pytest.MonkeyPatch()
    try:
        directory = tmp_path_factory.mktemp("alt") / "index"
        from_before(directory, patch)
    finally:
        patch.undo()
    counting = directory.parent / "zaehlen"
    shutil.copytree(directory, counting)
    done = remove(counting, 0, "never")
    assert done.returncode == 0, done.stderr
    words = done.stdout.split()
    assert words[5] == "True"
    return directory, int(words[3])


CASES = [(nth, when) for nth in range(1, 13) for when in ("before", "after")] + [(0, "mark-before"), (0, "mark-after")]


def test_the_cases_lie_within_the_cleanup(built):
    """Without a writer the cleanup takes more commits than the cases reach; with one it takes at least as many."""
    _, commits = built
    assert commits > max(nth for nth, _ in CASES)
    assert "mark-before" in dict((w, n) for n, w in CASES)


@pytest.mark.parametrize("nth, when", CASES, ids=[f"{n}-{w}" for n, w in CASES])
def test_the_cleanup_ended_anywhere_while_another_process_writes_is_finished_by_the_next_removal(built, tmp_path, nth,
                                                                                                 when):
    source, commits = built
    directory = tmp_path / "index"
    shutil.copytree(source, directory)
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
        assert done.returncode == -9, (done.returncode, done.stderr)
        time.sleep(0.05)
    finally:
        stop.touch()
        out, err = writer.communicate(timeout=LIMIT)
    report = json.loads(out)
    assert writer.returncode == 0 and report["errors"] == [] and report["written"] > 0, (report, err)
    path = directory / "documents.sqlite3"
    whole(path)
    if when == "mark-after":                # ended right after the commit that marks it: done, nothing stale
        assert marked(path) and stale(path) == [] and leaks(path, GONE) == []
        assert index_of(directory).remove_documents([sha(12)])["cleaned"] is False
    else:                                   # ended before its last commit: not marked, so the next removal cleans
        assert not marked(path)
        assert index_of(directory).remove_documents([sha(12)])["cleaned"] is True
    index = index_of(directory)
    assert index.holds_any([sha(12)]) == [] and marked(path)
    assert stale(path) == [] and leaks(path, GONE) == []
    whole(path)
    assert sha(report["last"]) in {d["sha256"] for d in index.documents()}
