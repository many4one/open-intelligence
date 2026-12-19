"""Paket 11 (#207), part B: the deletion of a public text version ended hard (SIGKILL) before and after each step
that writes outside the knowledge database (each commit of a document index, the removal of the workspace's text
files), while a second process writes to a workspace's document index (K4 section 5.3).

Every case: the deletion itself stands (it committed before), the index files stay whole, the writer never fails;
``knowledge verify`` names what is left (numbers only), ``originals purge-derived --confirm`` finishes it, and
afterwards the marker word is in no index and no text file, and verify reports nothing left. The deletion runs in a
child process with a time limit. Synthetic data only, no network.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import time

import pytest

from open_intelligence.acquisition import cli as acquisition_cli
from open_intelligence.cli_common import context
from open_intelligence.data import blocks
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.documents.index import DocumentIndex

from test_p11_index_removal import AUTHORITY, checked, marked, process, root, store  # noqa: F401
from test_p11_text_deletion import index_path, knowledge, leftovers, nowhere, problems, purge, text_version, texts

SOURCE = str(Path(__file__).resolve().parents[1] / "src")
LIMIT = 60          # seconds a child may take

DELETER = r"""
import os, signal, sys
from contextlib import contextmanager
from open_intelligence.cli_common import context
from open_intelligence.documents import index as m
from open_intelligence.knowledge.store import KnowledgeStore
sys.path.insert(0, sys.argv[5])
from test_p11_index_removal import AUTHORITY
root, version, nth, when = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
m.STEP_SECONDS = 0.0          # one chunk per transaction: as many commits as possible
m.PAUSE_SECONDS = 0.01
count = [0]

def step(where):
    count[0] += 1
    if count[0] == nth and when == where:
        os.kill(os.getpid(), signal.SIGKILL)

class Connection:
    def __init__(self, db):
        self._db = db
    def __getattr__(self, name):
        return getattr(self._db, name)
    def execute(self, sql, *args):
        if sql != "COMMIT":
            return self._db.execute(sql, *args)
        step("before")
        count[0] -= 1
        result = self._db.execute(sql, *args)
        count[0] += 1
        if count[0] == nth and when == "after":
            os.kill(os.getpid(), signal.SIGKILL)
        return result

real = m.DocumentIndex._db
@contextmanager
def watched(self, **options):
    with real(self, **options) as db:
        yield Connection(db)
m.DocumentIndex._db = watched
texts = KnowledgeStore.remove_texts_deleted_in_public
def removing(self, originals):
    step("before")
    count[0] -= 1
    done = texts(self, originals)
    count[0] += 1
    if count[0] == nth and when == "after":
        os.kill(os.getpid(), signal.SIGKILL)
    return done
KnowledgeStore.remove_texts_deleted_in_public = removing
result = KnowledgeStore(context(root, None), AUTHORITY).block("text_version", version, reason="privacy",
                                                              actor="tester", delete=True)
print("STEPS", count[0], flush=True)
"""

WRITER = r"""
import json, sqlite3, sys, time
from pathlib import Path
from open_intelligence.documents.index import DocumentIndex
sys.path.insert(0, sys.argv[4])
from test_p11_index_removal import put
directory, scope, stop = sys.argv[1], sys.argv[2], Path(sys.argv[3])
index = DocumentIndex(directory, scope=scope)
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


@pytest.fixture
def prepared(root):  # noqa: F811
    """A public original indexed in the public area, in alpha (with its own text file of it) and in beta (no
    knowledge database); its public text version, to be deleted."""
    WorkspaceRegistry(root).create("beta", actor="tester", purpose="open-source-research", protection="standard")
    original = store(root)
    for workspace in (None, "alpha", "beta"):
        assert process(root, original.retrieval_id, workspace).status == "indexed"
    text_version(root, original, "alpha")
    return original, text_version(root, original)


def delete(root, version: int, nth: int, when: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-c", DELETER, str(root), str(version), str(nth), when,
                           str(Path(__file__).resolve().parent)],
                          capture_output=True, text=True, timeout=LIMIT, env=environment())


STEPS = 13      # a whole run: 4 commits in each of the three indexes (two chunks, none left, the rows), 1 text removal


def test_the_cases_reach_every_step_of_the_deletion(root, prepared):  # noqa: F811
    _, version = prepared
    done = delete(root, version, 0, "never")
    assert done.returncode == 0, done.stderr
    assert int(done.stdout.split()[1]) == STEPS
    nowhere(root)


CASES = [(nth, when) for nth in range(1, STEPS + 1) for when in ("before", "after")]


@pytest.mark.parametrize("nth, when", CASES, ids=[f"{n}-{w}" for n, w in CASES])
def test_a_deletion_ended_at_any_step_while_another_process_writes_is_reported_and_finished(root, prepared,  # noqa: F811
                                                                                           tmp_path, nth, when):
    original, version = prepared
    alpha = context(root, "alpha")
    stop = tmp_path / "stop"
    writer = subprocess.Popen([sys.executable, "-c", WRITER, str(alpha.directory), alpha.scope, str(stop),
                               str(Path(__file__).resolve().parent)],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=environment())
    try:
        deadline = time.monotonic() + LIMIT
        while not (alpha.directory / "writer-started").exists():
            assert writer.poll() is None and time.monotonic() < deadline, writer.stderr.read() if writer.poll() else ""
            time.sleep(0.01)
        done = delete(root, version, nth, when)
        assert done.returncode == -9, (done.returncode, done.stderr)        # ended at that step, not before
        time.sleep(0.05)
    finally:
        stop.touch()
        out, err = writer.communicate(timeout=LIMIT)
    (alpha.directory / "writer-started").unlink()
    report = json.loads(out)
    assert writer.returncode == 0 and report["errors"] == [] and report["written"] > 0, (report, err)
    assert blocks.deleted_in(root) == {original.sha256}                       # the deletion itself stands
    for workspace in (None, "alpha", "beta"):
        checked(index_path(root, workspace))
    left = {w: leftovers(problems(root, w)) for w in (None, "alpha", "beta")}
    held = {w: context(root, w).document_index().holds_any([original.sha256]) for w in (None, "alpha", "beta")}
    for workspace in (None, "alpha", "beta"):           # what is left is said, and only what is left
        assert bool(held[workspace]) == any("document index" in p for p in left[workspace]), (workspace, left)
    assert bool(texts(root, "alpha")) == any("text file" in p for p in left["alpha"])
    last = nth == STEPS and when == "after"
    assert any(left.values()) != last                                         # ended before its end, unless last
    assert purge(root) == (acquisition_cli.NOTHING if last else 0)
    assert {w: leftovers(problems(root, w)) for w in (None, "alpha", "beta")} == {None: [], "alpha": [], "beta": []}
    nowhere(root)
    kept = {d["sha256"] for d in DocumentIndex(alpha.directory, scope=alpha.scope).documents()}
    assert f"{report['last']:064x}" in kept                                   # the writer's last document stays
