"""#207 Paket 13, E1 way B: ``knowledge compact`` ended hard (SIGKILL) before, during and after the ``VACUUM`` of each
database (its one commit) while a second process writes to the same store (K4 §5.3).

"before": right before the counting that precedes the VACUUM. "during": inside SQLite's writing back of the database,
the part that changes the file: SQLite's own system call for writing (its unix VFS lets a program replace it,
``xSetSystemCall``) is passed through the child from the counting before the VACUUM on; the first write to the
database file is made, and the child ends itself right after it. SQLite writes the database only after the rollback
journal's header is written and synced, so the child leaves a hot journal and a database written in part, on any
machine speed (a watching thread used before could miss the moment on a slow runner, or take the writer's own
journal of ``wissen.sqlite3`` for the VACUUM's, and the writer could roll the journal back before the test looked).
The child records that the journal's header came first, pauses the writer (SIGSTOP) and ends itself; the test sees
the hot journal, and for ``wissen.sqlite3``, the database the writer writes, ``knowledge verify`` restores it while
the writer is still paused; then the writer goes on. "after": after its commit, before the check.

Every case: every database is whole afterwards (``knowledge verify`` restores an interrupted write; SQLite's and
FTS5's checks), every row is what it was, every entry the writer reports committed is there, and the next
compaction removes what lies in the free space and leaves no journal. Every child has a time limit. Synthetic
stores only."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time

import pytest

from open_intelligence.cli_common import OK
from open_intelligence.data import store_check
from open_intelligence.knowledge import cli as knowledge_cli

from test_p12_wholeness import ACTOR, build, own
from test_p13_fts_trennschluessel_kill import environment
from test_p13_verdichten import MARK, anywhere, contents, databases, plant, side_files, whole

LIMIT = 60          # seconds a child may take

COMPACTOR = r"""
import ctypes, json, os, signal, sqlite3, sys
from open_intelligence.data import compaction
from open_intelligence.knowledge import cli
import threading, time
store, nth, when = sys.argv[1], int(sys.argv[2]), sys.argv[3]
delay = float(sys.argv[4]) if len(sys.argv) > 4 else 0.0
calls, began = [0], [0.0]
MAGIC = bytes([0xd9, 0xd5, 0x05, 0xf9, 0x20, 0xa1, 0x63, 0xd7])      # SQLite's rollback journal header
real = compaction.counts
kept = []


class Vfs(ctypes.Structure):                                  # sqlite3_vfs, version 3 (SQLite's public interface)
    _fields_ = [("iVersion", ctypes.c_int), ("szOsFile", ctypes.c_int), ("mxPathname", ctypes.c_int),
                ("pNext", ctypes.c_void_p), ("zName", ctypes.c_char_p), ("pAppData", ctypes.c_void_p)] + [
        (name, ctypes.c_void_p) for name in (
            "xOpen", "xDelete", "xAccess", "xFullPathname", "xDlOpen", "xDlError", "xDlSym", "xDlClose",
            "xRandomness", "xSleep", "xCurrentTime", "xGetLastError", "xCurrentTimeInt64", "xSetSystemCall",
            "xGetSystemCall", "xNextSystemCall")]


def stopped(pid):
    # whether the process ``pid`` is stopped (its state "T")
    try:
        with open(f"/proc/{pid}/stat") as f:
            return f.read().rsplit(")", 1)[1].split()[0] == "T"
    except FileNotFoundError:
        import subprocess
        return subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True,
                              text=True).stdout.strip().startswith("T")


def arm(database, writer, said):
    # From now on every write SQLite makes in this process passes here (its unix VFS's "pwrite", "pwrite64" or
    # "write", replaced through xSetSystemCall). The VFS is reached through a connection: CPython's connection object
    # keeps ``sqlite3 *db`` first after its header, SQLite's ``struct sqlite3`` keeps ``pVfs`` first.
    probe = sqlite3.connect(":memory:")
    handle = ctypes.c_void_p.from_address(id(probe) + object.__basicsize__).value
    vfs = ctypes.cast(ctypes.c_void_p.from_address(handle).value, ctypes.POINTER(Vfs))
    assert vfs.contents.zName == b"unix" and vfs.contents.iVersion >= 3, vfs.contents.zName
    put = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.POINTER(Vfs), ctypes.c_char_p, ctypes.c_void_p)(
        vfs.contents.xSetSystemCall)
    get = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.POINTER(Vfs), ctypes.c_char_p)(vfs.contents.xGetSystemCall)
    target, journal, header = os.stat(database), database + "-journal", [False]

    def one(fd, buf, count, offset, write):
        mine = os.fstat(fd)
        if (mine.st_dev, mine.st_ino) == (target.st_dev, target.st_ino):
            done = write()
            if done > 0:                    # the database written in part: the writer paused, this process ended
                with open(said, "w") as f:
                    json.dump({"header": header[0], "offset": offset, "bytes": done}, f)
                    f.flush()
                    os.fsync(f.fileno())
                os.kill(writer, signal.SIGSTOP)
                limit = time.monotonic() + 20
                while not stopped(writer) and time.monotonic() < limit:
                    time.sleep(0.001)
                os.kill(os.getpid(), signal.SIGKILL)
            return done
        if offset == 0 and count >= 8 and ctypes.string_at(buf, 8) == MAGIC:
            try:
                theirs = os.stat(journal)
            except OSError:
                theirs = None
            if theirs is not None and (theirs.st_dev, theirs.st_ino) == (mine.st_dev, mine.st_ino):
                header[0] = True            # the journal's header, written before the database is
        return write()

    positioned = ctypes.CFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int64)
    plain = ctypes.CFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, ctypes.c_void_p, ctypes.c_size_t)
    replaced = []
    for name in ("pwrite", "pwrite64", "write"):
        address = get(vfs, name.encode())
        if not address:
            continue
        if name == "write":
            original = plain(address)
            hook = plain(lambda fd, buf, count, o=original: one(fd, buf, count, os.lseek(fd, 0, os.SEEK_CUR),
                                                                  lambda: o(fd, buf, count)))
        else:
            original = positioned(address)
            hook = positioned(lambda fd, buf, count, offset, o=original: one(fd, buf, count, offset,
                                                                             lambda: o(fd, buf, count, offset)))
        assert put(vfs, name.encode(), ctypes.cast(hook, ctypes.c_void_p)) == 0, name
        kept.extend((probe, original, hook))
        replaced.append(name)
    assert replaced


def counted(db):
    calls[0] += 1
    if when == "timer" and calls[0] == 2 * nth - 1:            # a kill from outside, ``delay`` s into the VACUUM
        threading.Timer(delay, lambda: os.kill(os.getpid(), signal.SIGKILL)).start()
    if when == "time" and calls[0] == 2 * nth:                 # how long the VACUUM took (counting run)
        print("VACUUM", time.monotonic() - began[0], flush=True)
    if when == "before" and calls[0] == 2 * nth - 1:           # before the VACUUM of database nth
        os.kill(os.getpid(), signal.SIGKILL)
    found = real(db)
    if when == "during" and calls[0] == 2 * nth - 1:           # inside the VACUUM's writing back of this database
        arm(db.execute("PRAGMA database_list").fetchall()[0][2], int(sys.argv[5]), sys.argv[6])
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
    with a hot journal (looked at while the writer is paused, before anything restores it; "during" only)."""
    root = tmp_path / "store"
    shutil.copytree(built, root)
    paths = databases(root)
    before = {p: contents(p) for p in paths}
    stop, said = tmp_path / "stop", tmp_path / "abbruch.json"
    writer = subprocess.Popen([sys.executable, "-c", WRITER, str(root), str(stop),
                               str(Path(__file__).resolve().parent)],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=environment())
    hot = False
    try:
        deadline = time.monotonic() + LIMIT
        while not (root / "writer-started").exists():
            assert writer.poll() is None and time.monotonic() < deadline, writer.stderr.read() if writer.poll() else ""
            time.sleep(0.01)
        for attempt in range(8):        # the writer may hold a database just when all are examined: then again
            done = subprocess.run([sys.executable, "-c", COMPACTOR, str(root), str(nth), when, "0", str(writer.pid),
                                   str(said)], capture_output=True, text=True, timeout=LIMIT, env=environment())
            if done.returncode != 0 or "ein anderes Programm" not in done.stdout:
                break
            time.sleep(0.07)
        assert done.returncode == -9, (done.returncode, done.stdout, done.stderr)
        if when == "during":
            # ended right after its first write to the database, after the journal's header: the writer is paused
            written = json.loads(said.read_text())
            assert written["header"] and written["bytes"] > 0, written
            found = store_check.examine(paths[nth - 1], where="", content=False)
            hot = found is not None and found.state == store_check.INTERRUPTED
            if hot and paths[nth - 1] == root / "wissen.sqlite3":
                # the database the writer writes: its next opening would roll the journal back itself, so the
                # public area's verify restores it while the writer is still paused (it holds no lock of it: the
                # compaction held the exclusive one when the writer was paused)
                code, verified = knowledge(root, "verify")
                assert store_check.examine(paths[nth - 1], where="", content=False) is None, verified
    finally:
        stop.touch()
        writer.send_signal(signal.SIGCONT)
        out, err = writer.communicate(timeout=LIMIT)
    report = json.loads(out)
    assert writer.returncode == 0 and report["written"], (report, err)
    (root / "writer-started").unlink()
    return root, paths, before, report, hot


@pytest.mark.parametrize("nth, when", CASES, ids=[f"{n}-{w}" for n, w in CASES])
def test_compaction_ended_anywhere_while_another_process_writes_leaves_every_database_whole(built, tmp_path, nth,
                                                                                          when):
    root, paths, before, report, hot = ended(built, tmp_path, nth, when)
    if when == "during":            # it ended while SQLite wrote this database back
        assert hot, "it did not end inside the writing back (no hot journal)"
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


# -- a kill at a counted place of the writing back (a hot journal) ---------------------------------------------------

# The classes of COMPACTOR, but every write to the database file of the ``nth`` database is counted from the counting
# that precedes its VACUUM on. ``at`` 0: the number of writes is printed; otherwise the process ends itself right after
# write number ``at``. No clock is involved, so the place is the same on a machine of any speed.
COUNTED = COMPACTOR[:COMPACTOR.index("def stopped(pid)")] + r"""
at, writes = int(sys.argv[4]), [0]


def arm(database):
    probe = sqlite3.connect(":memory:")                        # how the VFS is reached: see COMPACTOR
    handle = ctypes.c_void_p.from_address(id(probe) + object.__basicsize__).value
    vfs = ctypes.cast(ctypes.c_void_p.from_address(handle).value, ctypes.POINTER(Vfs))
    assert vfs.contents.zName == b"unix" and vfs.contents.iVersion >= 3, vfs.contents.zName
    put = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.POINTER(Vfs), ctypes.c_char_p, ctypes.c_void_p)(
        vfs.contents.xSetSystemCall)
    get = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.POINTER(Vfs), ctypes.c_char_p)(vfs.contents.xGetSystemCall)
    target = os.stat(database)

    def one(fd, done):
        mine = os.fstat(fd)
        if done > 0 and (mine.st_dev, mine.st_ino) == (target.st_dev, target.st_ino):
            writes[0] += 1
            if writes[0] == at:
                os.kill(os.getpid(), signal.SIGKILL)
        return done

    positioned = ctypes.CFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int64)
    plain = ctypes.CFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, ctypes.c_void_p, ctypes.c_size_t)
    replaced = []
    for name, shape in (("pwrite", positioned), ("pwrite64", positioned), ("write", plain)):
        address = get(vfs, name.encode())
        if not address:
            continue
        original = shape(address)
        hook = shape(lambda fd, *rest, o=original: one(fd, o(fd, *rest)))
        assert put(vfs, name.encode(), ctypes.cast(hook, ctypes.c_void_p)) == 0, name
        kept.extend((probe, original, hook))
        replaced.append(name)
    assert replaced


def counted(db):
    calls[0] += 1
    found = real(db)
    if calls[0] == 2 * nth - 1:
        arm(db.execute("PRAGMA database_list").fetchall()[0][2])
    if calls[0] == 2 * nth:
        print("WRITES", writes[0], flush=True)
    return found
compaction.counts = counted
print("CODE", cli.main(["compact", "--actor", "jutta", "--store", store]), flush=True)
"""


@pytest.fixture(scope="module")
def large(tmp_path_factory):
    """A store whose document index is large enough that writing it back takes many writes."""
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
    done = subprocess.run([sys.executable, "-c", COUNTED, str(counting), str(nth), "counted", "0"],
                          capture_output=True, text=True, timeout=LIMIT, env=environment())
    total = int(next(line.split()[1] for line in done.stdout.splitlines() if line.startswith("WRITES")))
    assert total >= 100, total
    before = contents(large / "documents.sqlite3")
    seen = []
    for share in (0.3, 0.4, 0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95):
        root = tmp_path / f"s{share}"
        shutil.copytree(large, root)
        done = subprocess.run([sys.executable, "-c", COUNTED, str(root), str(nth), "counted", str(int(total * share))],
                              capture_output=True, text=True, timeout=LIMIT, env=environment())
        path = root / "documents.sqlite3"
        found = store_check.examine(path, where="", content=False)
        seen.append((share, done.returncode, found.state if found else None))
        assert seen[-1][1:] == (-9, store_check.INTERRUPTED), (seen, done.stdout, done.stderr)
        code, said = knowledge(root, "verify")
        assert store_check.examine(path, where="", content=True) is None, said
        assert contents(path) == before
        whole(path)
        code, said = knowledge(root, "compact")
        assert said.strip().endswith(f"CODE {OK}"), said
        assert MARK not in path.read_bytes() and side_files(root) == []
    assert any(state == store_check.INTERRUPTED for _, _, state in seen), seen   # a hot journal at least once

