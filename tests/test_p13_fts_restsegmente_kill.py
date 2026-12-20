"""#207 Paket 13, correction 1: a removal that drops consumed segments (``DocumentIndex._drop_consumed``) ended hard
(SIGKILL) before and after each of its commits and in the middle of dropping, while a second process writes to the
same index (K4 section 5.3).

Every case: the file stays whole (SQLite's and FTS5's checks), the writer never fails, the removal stays open (the
index still holds the original) until its last commit, and the next run finishes it; afterwards no row of the
full-text table (no page, no key) and no chunk holds a word of the removed originals, and no consumed segment does.

Not asserted here: the bytes of the whole file. With a second process writing, SQLite's own rebalancing of its pages
leaves old copies of cells in the unused space of a page, where 'secure_delete' does not reach (finding E1 of the
review of stage E, also on d644ddd; decided by the owner on 20.12.2026: a limit at file level, ADR-080 section 5,
removed by ``knowledge compact``). The tests without a writer
(test_p13_fts_restsegmente.py) do look at every byte. Each child has a time limit. Synthetic data only."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import time

import pytest

from test_p13_fts_restsegmente import GONE, KEPT, TARGETS, connect, consumed_with_words, filled, key_leaks
from test_p13_fts_trennschluessel import sha, whole
from test_p13_fts_trennschluessel_kill import LIMIT, WRITER, environment

REMOVER = r"""
import os, signal, sys
from contextlib import contextmanager
from open_intelligence.documents import index as m
directory, nth, when = sys.argv[1], int(sys.argv[2]), sys.argv[3]
targets = sys.argv[4:]
m.STEP_SECONDS = 0.0          # one chunk and one portion per transaction: as many commits as possible
m.PAUSE_SECONDS = 0.01
m._DROP_PORTION = 16
count, drops = [0], [0]

class Connection:
    def __init__(self, db):
        self._db = db
    def __getattr__(self, name):
        return getattr(self._db, name)
    def execute(self, sql, *args):
        if sql.startswith("DELETE FROM main.chunks_fts_data WHERE id IN"):
            result = self._db.execute(sql, *args)
            drops[0] += 1
            if drops[0] == nth and when == "drop":
                os.kill(os.getpid(), signal.SIGKILL)     # in the middle of dropping, before the step's COMMIT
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
print("COMMITS", count[0], "DROPS", drops[0], flush=True)
"""


def prepared(directory: Path):
    """The index of ``filled`` with its merge still running; from then on no write merges a bit more of it
    ('automerge' 0) or finishes it (a level of 'crisismerge' segments is merged whole; at 500 the writer does not
    reach it in a run), so that every run of the removal makes the same commits, the writer beside it or not."""
    index = filled(directory)
    db = connect(index.path)
    try:
        db.execute("INSERT INTO chunks_fts(chunks_fts, rank) VALUES ('automerge', 0)")
        db.execute("INSERT INTO chunks_fts(chunks_fts, rank) VALUES ('crisismerge', 500)")
    finally:
        db.close()
    return index


def live(path: Path, words: list[str]) -> list[str]:
    """The words that a row of the full-text table (a page or a key) or of the chunks still holds."""
    db = sqlite3.connect(path)
    try:
        return [w for w in words if any(db.execute(sql, (w.encode(),)).fetchone()[0] for sql in (
            "SELECT count(*) FROM chunks_fts_data WHERE instr(block, ?)",
            "SELECT count(*) FROM chunks_fts_idx WHERE instr(term, ?)",
            "SELECT count(*) FROM chunks WHERE instr(CAST(text || heading_path AS BLOB), ?)"))]
    finally:
        db.close()


def remove(directory: Path, nth: int, when: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-c", REMOVER, str(directory), str(nth), when, *TARGETS],
                          capture_output=True, text=True, timeout=LIMIT, env=environment())


def counted(tmp_path: Path) -> tuple[int, int]:
    """How many commits and drop statements the whole removal makes (a run that is not ended)."""
    directory = tmp_path / "zaehlen"
    prepared(directory)
    done = remove(directory, 0, "never")
    assert done.returncode == 0, done.stderr
    words = done.stdout.split()
    return int(words[1]), int(words[3])


COMMITS = 3 * (4 + 2) + 18  # per original: one per chunk, one that finds none left, the rows; 18 more that only drop
DROPS = 10                  # statements that delete pages of consumed segments (16 a statement)
CASES = [(nth, when) for nth in range(1, COMMITS + 1) for when in ("before", "after")] + \
        [(nth, "drop") for nth in (1, 5, DROPS)]


def test_the_cases_reach_every_commit_and_drops_of_a_removal(tmp_path):
    commits, drops = counted(tmp_path)
    assert commits == COMMITS and drops == DROPS


@pytest.mark.parametrize("nth, when", CASES, ids=[f"{n}-{w}" for n, w in CASES])
def test_a_removal_ended_anywhere_while_another_process_writes_is_open_and_finished_by_the_next_run(
        tmp_path, nth, when):
    directory = tmp_path / "index"
    index = prepared(directory)
    assert consumed_with_words(index.path, GONE)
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
        assert done.returncode == -9, (done.returncode, done.stdout, done.stderr)     # ended there, not before
        time.sleep(0.05)
    finally:
        stop.touch()
        out, err = writer.communicate(timeout=LIMIT)
    report = json.loads(out)
    assert writer.returncode == 0 and report["errors"] == [] and report["written"] > 0, (report, err)
    whole(index.path)
    finished = nth == COMMITS and when == "after"
    assert bool(index.holds_any(TARGETS)) is not finished   # until its last commit the removal is open, and says so
    index.remove_documents(TARGETS)
    assert index.holds_any(TARGETS) == []
    assert consumed_with_words(index.path, GONE) == [] and live(index.path, GONE) == []
    assert key_leaks(index.path) == []
    whole(index.path)
    kept = {d["sha256"] for d in index.documents()}
    assert {sha(n) for n in range(4, 12)} <= kept and sha(report["last"]) in kept   # the others, the writer's too
    assert KEPT
    shutil.rmtree(directory)
