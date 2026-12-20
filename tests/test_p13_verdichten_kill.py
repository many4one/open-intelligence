"""#207 Paket 13, E1 way B: ``knowledge compact`` ended hard (SIGKILL) before, during and after the ``VACUUM`` of each
database (its one commit) while a second process writes to the same store (K4 §5.3).

"before": right before the counting that precedes the VACUUM. "during": while SQLite writes the database back, the
part that changes the file (a watching thread ends the process as soon as the database's rollback journal has its
header, which SQLite writes once the journal's pages are on disk and before it writes the database itself; a
progress handler cannot reach that part, it runs in one step of SQLite's machine). Every "during" case is
checked to have left that database with a hot journal, else it is tried again (the writer's own short journal of
``wissen.sqlite3`` can end it a moment before the VACUUM begins; on a very fast disk the thread can miss the moment
and the compaction ends normally). "after": after its commit, before the check.

Every case: every database is whole afterwards (``knowledge verify`` restores an interrupted write; SQLite's and
FTS5's checks), every row is what it was, every entry the writer reports committed is there, and the next
compaction removes what lies in the free space and leaves no journal. Every child has a time limit. Synthetic
stores only."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

import pytest

from open_intelligence.cli_common import OK, PARTIAL
from open_intelligence.data import store_check
from open_intelligence.knowledge import cli as knowledge_cli

from test_p12_wholeness import ACTOR, build, own
from test_p13_fts_trennschluessel_kill import environment
from test_p13_verdichten import MARK, anywhere, contents, databases, plant, side_files, whole

LIMIT = 60          # seconds a child may take

COMPACTOR = r"""
import os, signal, sys
from open_intelligence.data import compaction
from open_intelligence.knowledge import cli
import threading, time
store, nth, when = sys.argv[1], int(sys.argv[2]), sys.argv[3]
delay = float(sys.argv[4]) if len(sys.argv) > 4 else 0.0
calls, began = [0], [0.0]
MAGIC = bytes([0xd9, 0xd5, 0x05, 0xf9, 0x20, 0xa1, 0x63, 0xd7])      # SQLite's rollback journal header
real = compaction.counts

def counted(db):
    calls[0] += 1
    if when == "timer" and calls[0] == 2 * nth - 1:            # a kill from outside, ``delay`` s into the VACUUM
        threading.Timer(delay, lambda: os.kill(os.getpid(), signal.SIGKILL)).start()
    if when == "time" and calls[0] == 2 * nth:                 # how long the VACUUM took (counting run)
        print("VACUUM", time.monotonic() - began[0], flush=True)
    if when == "before" and calls[0] == 2 * nth - 1:           # before the VACUUM of database nth
        os.kill(os.getpid(), signal.SIGKILL)
    found = real(db)
    if when == "during" and calls[0] == 2 * nth - 1:           # while the VACUUM writes this database back
        journal = db.execute("PRAGMA database_list").fetchall()[0][2] + "-journal"
        def watch():
            limit = time.monotonic() + 50
            while time.monotonic() < limit:
                try:
                    with open(journal, "rb") as f:              # its header is written (and synced) last, just
                        if f.read(8) == MAGIC:                   # before the database itself is written
                            os.kill(os.getpid(), signal.SIGKILL)
                except OSError:
                    pass
        threading.Thread(target=watch, daemon=True).start()
    if calls[0] == 2 * nth - 1:
        began[0] = time.monotonic()
    if when == "after" and calls[0] == 2 * nth:                # after its commit, before the check
        os.kill(os.getpid(), signal.SIGKILL)
    return found
compaction.counts = counted
print("CODE", cli.main(["compact", "--actor", "jutta", "--store", store]), flush=True)
"""

WRITER = r"""
import json, sys, time
from pathlib import Path
from open_intelligence.cli_common import context
from open_intelligence.knowledge.store import KnowledgeStore
sys.path.insert(0, sys.argv[3])
from test_redaktion_library import EVERYTHING
store, stop = Path(sys.argv[1]), Path(sys.argv[2])
done, errors, n = [], [], 0
(store / "writer-started").touch()
while not stop.exists():
    n += 1
    try:
        done.append(KnowledgeStore(context(store, None), EVERYTHING).add_entry(
            kind="sonstiges", identity=f"sonstiges:schreiber-{n}", title=f"Schreiber {n}", actor="schreiber"))
    except Exception as error:      # a busy database is no failure here; it is counted
        errors.append(f"{type(error).__name__}: {error}"[:200])
    time.sleep(0.05)
print(json.dumps({"written": done, "errors": errors}), flush=True)
"""


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("p13vk") / "store"
    build(root, documents=4, claims=10)
    for path in databases(root):
        plant(path)
    return root


def the_writers(root: Path) -> list:
    import sqlite3
    db = sqlite3.connect(f"file:{root / 'wissen.sqlite3'}?mode=ro", uri=True)
    try:
        return [r[0] for r in db.execute("SELECT id FROM entries WHERE created_by = 'schreiber' ORDER BY id")]
    finally:
        db.close()


def knowledge(root: Path, *argv) -> tuple[int, str]:
    done = subprocess.run([sys.executable, "-c", "import sys\nfrom open_intelligence.knowledge import cli\n"
                           "print('CODE', cli.main(sys.argv[1:]))", *argv, "--actor", ACTOR, "--store", str(root)],
                          capture_output=True, text=True, timeout=LIMIT, env=environment())
    return done.returncode, done.stdout + done.stderr


DATABASES = 12
CASES = [(nth, when) for nth in range(1, DATABASES + 1) for when in ("before", "during", "after")]


def test_the_cases_reach_every_database(built):
    assert len(databases(built)) == DATABASES


def ended(built, tmp_path, nth, when) -> tuple:
    """One run: a fresh copy, the writer started, the compaction killed at the chosen point, the writer stopped.
    Returns the store, its databases, their rows before, the writer's report, and whether the nth database was left
    with a hot journal (looked at before anything restores it)."""
    root = tmp_path / "store"
    shutil.copytree(built, root)
    paths = databases(root)
    before = {p: contents(p) for p in paths}
    stop = tmp_path / "stop"
    writer = subprocess.Popen([sys.executable, "-c", WRITER, str(root), str(stop),
                               str(Path(__file__).resolve().parent)],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=environment())
    try:
        deadline = time.monotonic() + LIMIT
        while not (root / "writer-started").exists():
            assert writer.poll() is None and time.monotonic() < deadline, writer.stderr.read() if writer.poll() else ""
            time.sleep(0.01)
        for attempt in range(8):        # the writer may hold a database just when all are examined: then again
            done = subprocess.run([sys.executable, "-c", COMPACTOR, str(root), str(nth), when],
                                  capture_output=True, text=True, timeout=LIMIT, env=environment())
            if done.returncode != 0 or "ein anderes Programm" not in done.stdout:
                break
            time.sleep(0.07)
        # "during": the watching thread may miss the moment between the journal's header and its removal (a very
        # fast disk); the compaction then ends normally (0, or 3 when the writer wrote a database meanwhile, never
        # 5) and the case is tried again (finding N2 of the final review's correction 1). Every other ending is a
        # failure, and the case still needs a hot journal at last.
        missed = when == "during" and done.returncode == 0 and done.stdout.strip().split("\n")[-1] in (
            f"CODE {OK}", f"CODE {PARTIAL}")
        assert done.returncode == -9 or missed, (done.returncode, done.stdout, done.stderr)
    finally:
        stop.touch()
        out, err = writer.communicate(timeout=LIMIT)
    report = json.loads(out)
    assert writer.returncode == 0 and report["written"], (report, err)
    (root / "writer-started").unlink()
    found = store_check.examine(paths[nth - 1], where="", content=False)
    return (root, paths, before, report,
            not missed and found is not None and found.state == store_check.INTERRUPTED)


@pytest.mark.parametrize("nth, when", CASES, ids=[f"{n}-{w}" for n, w in CASES])
def test_compaction_ended_anywhere_while_another_process_writes_leaves_every_database_whole(built, tmp_path, nth,
                                                                                          when):
    for attempt in range(6 if when == "during" else 1):
        root, paths, before, report, hot = ended(built, tmp_path / f"a{attempt}", nth, when)
        if when != "during" or hot:
            break
    if when == "during":            # it ended while SQLite wrote this database back
        assert hot, "no attempt ended inside the writing back"
    # the way back: each partition's verify restores its own interrupted write
    for workspace in ((), ("--workspace", "fall")):
        knowledge(root, "verify", *workspace)
    for workspace in ((), ("--workspace", "fall")):
        code, said = knowledge(root, "verify", *workspace)
        assert said.strip().endswith(f"CODE {OK}"), said
    for path in paths:
        whole(path)
        if path != root / "wissen.sqlite3":
            assert contents(path) == before[path], path
    assert set(report["written"]) <= set(the_writers(root))       # nothing committed is lost
    code, said = knowledge(root, "compact")
    assert said.strip().endswith(f"CODE {OK}"), said
    assert anywhere(root) == [] and side_files(root) == []
    for path in paths:
        whole(path)
    assert not any(store_check.examine(p, where="", content=True) for p in paths)
    assert MARK not in b"".join(p.read_bytes() for p in paths)
    assert own(root).exists()


# -- a kill while the VACUUM writes the file back (a hot journal) --------------------------------------------------

@pytest.fixture(scope="module")
def large(tmp_path_factory):
    """A store whose document index takes long enough to be written back that a timer can end it in the middle."""
    from open_intelligence.cli_common import context
    from test_p12_wholeness import Chunk
    root = tmp_path_factory.mktemp("p13vg") / "store"
    build(root, documents=1, claims=2)
    index = context(root, None).document_index()
    for d in range(2, 160):
        sha = f"{d:064x}"
        chunks = [Chunk(f"{sha[-16:]}-{s}", s, f"Abschnitt {s} des Dokuments {d} " + f"wort{d}x{s} " * 300, ("H",),
                        (1,), ("text",), 0, 10, (0, 10)) for s in range(20)]
        index.replace(sha, document={"content_type": "application/pdf", "format": "pdf", "engine": "synthetic",
                                     "engine_version": "0", "status": "ok", "warnings": [], "byte_basis": "original",
                                     "pages": 1, "configuration": {}, "processing_digest": "x",
                                     "duration_seconds": 0.0},
                      chunks=chunks, capture={"retrieval_id": f"r{d}", "provider": "synthetic", "record_kind": "doc",
                                              "record_id": f"rec{d}"})
    plant(root / "documents.sqlite3")
    return root


def test_compaction_ended_while_it_writes_a_database_back_is_rolled_back_by_verify(large, tmp_path):
    names = [p.name if p.parent == large else None for p in databases(large)]
    nth = names.index("documents.sqlite3") + 1
    counting = tmp_path / "zaehlen"
    shutil.copytree(large, counting)
    done = subprocess.run([sys.executable, "-c", COMPACTOR, str(counting), str(nth), "time"],
                          capture_output=True, text=True, timeout=LIMIT, env=environment())
    took = float(next(line.split()[1] for line in done.stdout.splitlines() if line.startswith("VACUUM")))
    assert took > 0.01, took
    before = contents(large / "documents.sqlite3")
    seen = []
    for share in (0.3, 0.4, 0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95):
        root = tmp_path / f"s{share}"
        shutil.copytree(large, root)
        done = subprocess.run([sys.executable, "-c", COMPACTOR, str(root), str(nth), "timer", str(took * share)],
                              capture_output=True, text=True, timeout=LIMIT, env=environment())
        path = root / "documents.sqlite3"
        found = store_check.examine(path, where="", content=False)
        seen.append((share, done.returncode, found.state if found else None))
        code, said = knowledge(root, "verify")
        assert store_check.examine(path, where="", content=True) is None, said
        assert contents(path) == before
        whole(path)
        code, said = knowledge(root, "compact")
        assert said.strip().endswith(f"CODE {OK}"), said
        assert MARK not in path.read_bytes() and side_files(root) == []
    assert any(state == store_check.INTERRUPTED for _, _, state in seen), seen   # a hot journal at least once

