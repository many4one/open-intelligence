"""K3a (#198), finding F6: Docling runs in a child process within limits and isolated, never in the calling process.

Before F6 Docling ran in the process that asked for it (in the Redaktion: the server itself) without any limit of
time, memory, processes or temporary files. Each test here was red at ``9f0e233``: an assertion, or the fixture
``protected`` failing because there is no protected run of Docling at all; none hangs or takes memory there.

A stand-in takes the place of Docling's worker (``docling_run.WORKER``): the interpreter of this test run with a
small program, started exactly the way the product starts the worker, through ``source_text._child_command`` and
``source_text._run_child``, **under the real isolation** of this system (macOS ``sandbox-exec``, Linux seccomp),
except where a test needs the stand-in to do what the isolation forbids (start a process): those name
``source_text.unprotected_for_tests``. The stand-in reads what the product sends (one line of JSON, then the bytes
of the original), does the one thing a test wants, writes an extraction as the worker does, and ends itself after
``LIFETIME`` seconds whatever happens. It never takes more memory than a test names (some hundred MiB).

The original is a minimal DOCX (Docling's format without models); whether Docling is installed is set for the
test (``docling_version``), the real Docling is not needed here (``test_documents_docling_limits`` runs it).

What is **not** proven here: a hard memory limit (macOS has none; the watch ends the child after it passed the
budget, see ``test_a_child_that_holds_more_than_the_budget_is_ended``), and anything of Linux on a Mac: the tests
marked ``LINUX`` run only there."""

import importlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time

import pytest

from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.documents import extract as extract_module, service, source_text
from open_intelligence.documents.chunking import ChunkConfig
from open_intelligence.documents.extract import ExtractionConfig, extract
from open_intelligence.documents.index import DocumentIndex
from open_intelligence.knowledge import texts
from test_documents import context, docx_bytes, fake_docling, store
from test_documents import AUTHORITY  # noqa: F401 - the authority of the stores of ``test_documents``

MIB = 1024 * 1024
LIFETIME = 40          # seconds after which a stand-in (and what it started) ends itself, whatever happens
BOUND = 20.0           # seconds within which a run that must be ended has to be over
MACOS = pytest.mark.skipif(sys.platform != "darwin", reason="das Profil von sandbox-exec gibt es nur unter macOS")
LINUX = pytest.mark.skipif(sys.platform != "linux", reason="der seccomp-Filter gilt und wird geprüft unter Linux")
SECRET = "INHALT-DES-ORIGINALS-F6"
DOCX = docx_bytes()

# The stand-in. ``__ACTION__`` is replaced by what one test wants of it; ``__BLOCK__`` is the text of its one block.
STAND_IN = r'''
import json, os, signal, sys, time
signal.alarm(__LIFETIME__)
request = json.loads(sys.stdin.buffer.readline())
content = sys.stdin.buffer.read()
__ACTION__
out = {"status": "ok", "pages": None, "warnings": [],
       "blocks": [["paragraph", "__BLOCK__ " + str(os.getpid()), None, None, None],
                  ["table", "a | b", None, None, [["a", "b"]]]]}
sys.stdout.write(json.dumps(out))
sys.stdout.flush()
'''
ACTIONS = {
    "nothing": "pass",
    "sleep": "time.sleep(__LIFETIME__)",
    "memory": "held = bytearray(300 * 1024 * 1024)\nfor i in range(0, len(held), 4096): held[i] = 1\ntime.sleep(__LIFETIME__)",
    "cpu": "while True: pass",
    "flood": "sys.stdout.write('x' * (3 * 1024 * 1024)); sys.stdout.flush(); time.sleep(__LIFETIME__)",
    "garbage": "sys.stdout.write('kein JSON'); sys.stdout.flush(); sys.exit(0)",
    "crash": "sys.stderr.write('__SECRET__ ' * 50); sys.stderr.flush(); os._exit(3)",
    "temp": ("import tempfile\nfor i in range(4):\n    with open(os.path.join(tempfile.gettempdir(), f'f{i}'), 'wb') as f: "
             "f.write(b'x' * (700 * 1024))\ntime.sleep(__LIFETIME__)"),
    # the limit of one file as the worker sets it, then a file larger than it
    "big_file": ("from open_intelligence.documents.docling_child import _limits\n_limits(sys.argv[1], sys.argv[2])\n"
                 "import tempfile\nopen(os.path.join(tempfile.gettempdir(), 'gross'), 'wb').write(b'x' * (3 * 1024 * 1024))"),
    # a process of its own that outlives the stand-in unless its group is ended (tests without isolation only)
    "descendant": ("pid = os.fork()\nif pid == 0:\n    time.sleep(__LIFETIME__)\n    os._exit(0)\n"
                   "open(__PIDFILE__, 'w').write(str(pid))\ntime.sleep(__LIFETIME__)"),
    # as the worker does: end when the lifeline ends (the parent is gone), then wait
    "lifeline": ("from open_intelligence.documents.docling_child import _watch_lifeline\n"
                 "_watch_lifeline(int(sys.argv[3]))\nopen(os.path.join(os.environ['TMPDIR'], 'pid'), 'w').write("
                 "str(os.getpid()))\ntime.sleep(__LIFETIME__)"),
    # when it ran (wall clock), in its block
    "stamp": "began = time.time()\ntime.sleep(1.0)\nSTAMP = f'{began} {time.time()}'",
    "fork": "pid = os.fork()\nif pid == 0:\n    os._exit(0)\nos.waitpid(pid, 0)",
    "write_outside": "open(__OUTSIDE__, 'w').write('x')",
}


class _Missing:
    """In the place of the module where there is none: the first use, in the test itself, fails the test."""

    def __getattr__(self, name):
        pytest.fail("Docling has no protected run at this state: it runs in the calling process, without limits")


@pytest.fixture
def protected():
    """The module of the protected run; at ``9f0e233`` there is none, and every test that needs it fails at its
    first use (an assertion of the test, not an error of its set-up)."""
    try:
        return importlib.import_module("open_intelligence.documents.docling_run")
    except ImportError:
        return _Missing()


@pytest.fixture
def installed(monkeypatch):
    """Docling counts as installed (the stand-in takes its place); nothing of it is imported."""
    monkeypatch.setattr(extract_module, "docling_version", lambda: "stand-in")


def stand_in(monkeypatch, protected, action="nothing", *, block="Stand-in", **values):
    code = STAND_IN.replace("__ACTION__", ACTIONS[action]).replace("__BLOCK__", block)
    for name, value in {"__LIFETIME__": str(LIFETIME), "__SECRET__": SECRET, **values}.items():
        code = code.replace(name, value)
    monkeypatch.setattr(protected, "WORKER", ["-I", "-c", code])


def run_docx(store_root=None, content=DOCX):
    return extract(content, None, "vermerk.docx", config=ExtractionConfig(store=None if store_root is None
                                                                           else str(store_root)))


@pytest.fixture
def root(tmp_path):
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("alpha", actor="tester", purpose="open-source-research", protection="standard")
    return root


def stagings(root):
    folder = Path(root) / "ausgaben"
    return sorted(p.name for p in folder.iterdir()) if folder.is_dir() else []


# -- 1. it runs in a child, and the child's result is what is used ---------------------------------------------------

def test_docling_runs_in_a_child_process_and_its_blocks_are_used(protected, installed, monkeypatch, root):
    stand_in(monkeypatch, protected)
    result = run_docx(root)
    assert result.status == "ok" and result.aborted is None, result.warnings
    (paragraph, table) = result.blocks
    assert paragraph.kind == "paragraph" and paragraph.text.startswith("Stand-in ")
    assert int(paragraph.text.split()[1]) != os.getpid()          # not this process
    assert table.rows == (("a", "b"),)
    assert stagings(root) == [], "the temporary folder of the run was left in the store"


def test_the_child_gets_the_original_on_standard_input_and_only_the_named_environment(protected, installed,
                                                                                      monkeypatch, root):
    monkeypatch.setenv("GEHEIMNIS_DES_ELTERNPROZESSES", "x")
    code = ACTIONS["nothing"] + "\n"
    report = ('import hashlib\n'
              'BLOCK = json.dumps({"env": sorted(os.environ), "tmp": os.environ.get("TMPDIR"), "cwd": os.getcwd(), '
              '"sha": hashlib.sha256(content).hexdigest(), "request": request, "argv": sys.argv[1:]})')
    monkeypatch.setattr(protected, "WORKER", ["-I", "-c", STAND_IN.replace("__ACTION__", code + report)
                        .replace('"__BLOCK__ " + str(os.getpid())', "BLOCK").replace("__LIFETIME__", str(LIFETIME))])
    result = run_docx(root)
    seen = json.loads(result.blocks[0].text)
    import hashlib
    assert seen["sha"] == hashlib.sha256(DOCX).hexdigest()
    assert seen["request"] == {"format": "docx", "name": "vermerk.docx", "ocr": False, "artifacts": None}
    assert "GEHEIMNIS_DES_ELTERNPROZESSES" not in seen["env"]
    assert {"TMPDIR", "HOME", "OMP_NUM_THREADS", "HF_HUB_OFFLINE", "TQDM_DISABLE"} <= set(seen["env"])
    staged = os.path.realpath(Path(root) / "ausgaben")
    assert seen["tmp"].startswith(staged + os.sep) and seen["cwd"] == seen["tmp"]      # a staging of the store
    assert seen["argv"][:2] == [str(protected.THREADS), str(protected.FILE_BYTES)] and seen["argv"][2].isdigit()


# -- 2. every limit ends the run; nothing of it is used ---------------------------------------------------------------

def aborted(result, code):
    assert result.status == "failed" and result.aborted is not None, (result.status, result.warnings)
    assert result.aborted["code"] == code, result.aborted
    assert result.blocks == [] and result.pages is None
    assert not any(SECRET in w for w in result.warnings) and not any("Stand-in" in w for w in result.warnings)


def timed(call):
    started = time.monotonic()
    result = call()
    return result, time.monotonic() - started


def test_a_child_that_runs_too_long_is_ended(protected, installed, monkeypatch, root):
    stand_in(monkeypatch, protected, "sleep")
    monkeypatch.setattr(protected, "TIME_LIMIT_SECONDS", 1.0)
    result, seconds = timed(lambda: run_docx(root))
    aborted(result, "time_limit")
    assert result.aborted["number"] == 1.0 and seconds < BOUND
    assert stagings(root) == []


def test_a_child_that_holds_more_than_the_budget_is_ended(protected, installed, monkeypatch, root):
    """The watch ends it **after** it passed the budget; that is no hard limit (macOS has none)."""
    stand_in(monkeypatch, protected, "memory")
    monkeypatch.setattr(protected, "MEMORY_BUDGET_BYTES", 100 * MIB)
    result, seconds = timed(lambda: run_docx(root))
    aborted(result, "memory_budget")
    assert result.aborted["number"] == 100 and seconds < BOUND


def test_a_child_that_uses_too_much_cpu_time_is_ended_by_the_system(protected, installed, monkeypatch, root):
    stand_in(monkeypatch, protected, "cpu")
    monkeypatch.setattr(protected, "CPU_LIMIT_SECONDS", 1)
    result, seconds = timed(lambda: run_docx(root))
    aborted(result, "cpu_limit")
    assert result.aborted["number"] == 1 and seconds < BOUND


def test_a_child_that_writes_too_much_output_is_ended(protected, installed, monkeypatch, root):
    stand_in(monkeypatch, protected, "flood")
    monkeypatch.setattr(protected, "OUTPUT_BYTES", 1 * MIB)
    result, seconds = timed(lambda: run_docx(root))
    aborted(result, "output_limit")
    assert seconds < BOUND


def test_a_child_that_fills_its_temporary_folder_is_ended_and_the_folder_removed(protected, installed, monkeypatch,
                                                                                root):
    stand_in(monkeypatch, protected, "temp")
    monkeypatch.setattr(protected, "TEMP_BYTES", 1 * MIB)
    monkeypatch.setattr(protected, "TEMP_WATCH_INTERVAL", 0.05)
    result, seconds = timed(lambda: run_docx(root))
    aborted(result, "temp_limit")
    assert result.aborted["number"] == 1 and seconds < BOUND
    assert stagings(root) == []


def test_no_file_of_the_child_grows_beyond_its_limit(protected, installed, monkeypatch, root):
    stand_in(monkeypatch, protected, "big_file")
    monkeypatch.setattr(protected, "FILE_BYTES", 1 * MIB)
    monkeypatch.setattr(protected, "TEMP_BYTES", 64 * MIB)
    aborted(run_docx(root), "file_limit")
    assert stagings(root) == []


def test_the_limit_of_one_file_is_set_exactly_and_cannot_be_raised_again(tmp_path):
    target = tmp_path / "datei"
    code = ("import functools, resource, sys\nprint = functools.partial(print, flush=True)\n"
            "from open_intelligence.documents.docling_child import _limits\n"
            "_limits('2', str(1024 * 1024))\nprint(resource.getrlimit(resource.RLIMIT_FSIZE))\n"
            "try:\n    resource.setrlimit(resource.RLIMIT_FSIZE, (2 * 1024 * 1024, 2 * 1024 * 1024))\n"
            "except (ValueError, OSError):\n    print('raised: refused')\n"
            f"open({str(target)!r}, 'wb').write(b'x' * (2 * 1024 * 1024))\nprint('written')")
    done = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=60)
    assert done.stdout.splitlines()[:2] == ["(1048576, 1048576)", "raised: refused"], done.stdout
    assert done.returncode == -signal.SIGXFSZ and "written" not in done.stdout
    assert target.stat().st_size <= 1024 * 1024


def test_an_output_that_is_no_extraction_is_not_used(protected, installed, monkeypatch, root):
    stand_in(monkeypatch, protected, "garbage")
    aborted(run_docx(root), "output_invalid")


@pytest.mark.parametrize("output", [
    {"status": "ok", "pages": None, "warnings": []},
    {"status": "ok", "pages": None, "warnings": [], "blocks": [], "extra": 1},
    {"status": "gut", "pages": None, "warnings": [], "blocks": []},
    {"status": "ok", "pages": -1, "warnings": [], "blocks": []},
    {"status": "ok", "pages": True, "warnings": [], "blocks": []},
    {"status": "ok", "pages": None, "warnings": ["x" * 301], "blocks": []},
    {"status": "ok", "pages": None, "warnings": ["w"] * 51, "blocks": []},
    {"status": "ok", "pages": None, "warnings": [], "blocks": [["bild", "t", None, None, None]]},
    {"status": "ok", "pages": None, "warnings": [], "blocks": [["paragraph", 3, None, None, None]]},
    {"status": "ok", "pages": None, "warnings": [], "blocks": [["paragraph", "t", None, None]]},
    {"status": "ok", "pages": None, "warnings": [], "blocks": [["table", "t", None, None, [["a", 1]]]]},
    {"status": "ok", "pages": None, "warnings": [], "blocks": [["heading", "t", 1.5, None, None]]},
    [],
])
def test_only_the_exact_form_of_an_extraction_is_taken(protected, output):
    assert protected.parsed(json.dumps(output).encode()) is None
    assert protected.parsed(b"\xff\xfe") is None


def test_a_child_that_fails_says_so_without_anything_it_wrote(protected, installed, monkeypatch, root):
    stand_in(monkeypatch, protected, "crash")
    result = run_docx(root)
    aborted(result, "docling_failed")
    assert result.aborted["number"] == 3
    assert result.warnings == ["Docling failed (return code 3); nothing of it is used"]


def test_without_isolation_docling_is_not_started(protected, installed, monkeypatch, root):
    stand_in(monkeypatch, protected)
    started = []
    monkeypatch.setattr(source_text.subprocess, "Popen", lambda *a, **k: started.append(a) or pytest.fail("started"))
    monkeypatch.setattr(source_text, "_isolation", lambda *a, **k: (_ for _ in ()).throw(source_text._NoIsolation()))
    aborted(run_docx(root), "isolation_unavailable")
    assert started == [] and stagings(root) == []


def test_without_a_memory_watch_docling_is_not_started(protected, installed, monkeypatch, root):
    stand_in(monkeypatch, protected)
    monkeypatch.setattr(source_text, "_memory_of", lambda pid: None)
    aborted(run_docx(root), "memory_unreadable")


# -- 3. the whole process tree ----------------------------------------------------------------------------------------

def gone(pid: int, within: float) -> bool:
    deadline = time.monotonic() + within
    while time.monotonic() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.05)
    return False


def test_a_process_the_child_started_is_ended_with_it(protected, installed, monkeypatch, root, tmp_path):
    """Without isolation (the stand-in must start a process, which the isolation refuses): what the child started
    is ended with its process group, after an abort as after a good end."""
    pidfile = tmp_path / "nachfahre.pid"
    stand_in(monkeypatch, protected, "descendant", __PIDFILE__=repr(str(pidfile)))
    monkeypatch.setattr(protected, "TIME_LIMIT_SECONDS", 2.0)
    with source_text.unprotected_for_tests():
        aborted(run_docx(root), "time_limit")
    assert gone(int(pidfile.read_text()), 5.0), "a process the child started outlived the run"


PARENT = r"""
import sys
sys.path.insert(0, sys.argv[2])
from open_intelligence.documents import docling_run, extract as extract_module
from open_intelligence.documents.extract import ExtractionConfig, extract
import test_k3a_docling_limits as here
extract_module.docling_version = lambda: "stand-in"
docling_run.WORKER = ["-I", "-c", sys.argv[3]]
print("started", flush=True)
extract(here.DOCX, None, "vermerk.docx", config=ExtractionConfig(store=sys.argv[1]))
"""


def test_when_the_parent_is_killed_the_child_ends_by_its_lifeline_and_its_folder_goes_with_the_next_run(
        protected, installed, monkeypatch, root):
    """The parent (the Redaktion, the command line) killed with SIGKILL cannot end its child; the lifeline does
    (``docling_child``), under the real isolation. The staging the parent left is removed by the next run."""
    code = STAND_IN.replace("__ACTION__", ACTIONS["lifeline"]).replace("__LIFETIME__", str(LIFETIME))
    parent = subprocess.Popen([sys.executable, "-c", PARENT, str(root), str(Path(__file__).parent), code],
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    try:
        deadline, pidfile = time.monotonic() + BOUND, None
        while pidfile is None and time.monotonic() < deadline:
            pidfile = next(iter((Path(root) / "ausgaben").glob("*/inhalt/pid")), None)
            time.sleep(0.05)
        assert pidfile is not None, "the child did not start"
        time.sleep(0.2)
        child = int(pidfile.read_text())
        parent.kill()
        parent.wait(10)
        assert gone(child, 3.0), "the child outlived its parent"
    finally:
        parent.kill()
    assert stagings(root) != []                            # left by the killed parent ...
    stand_in(monkeypatch, protected)
    assert run_docx(root).status == "ok" and stagings(root) == []     # ... and removed by the next run


def test_the_worker_ends_before_it_reads_anything_when_its_lifeline_has_ended():
    read, write = os.pipe()
    os.close(write)
    done = subprocess.run([sys.executable, "-I", "-m", "open_intelligence.documents.docling_child", "2",
                           str(1024 * 1024), str(read)], input=b'{"format": "docx"}\n', capture_output=True,
                          timeout=60, pass_fds=(read,))
    os.close(read)
    assert done.returncode == 70 and done.stdout == b""
    for arguments in (["2", "1024"], ["0", "1024", "3"], ["x", "1024", "3"]):
        done = subprocess.run([sys.executable, "-I", "-m", "open_intelligence.documents.docling_child", *arguments],
                              input=b"", capture_output=True, timeout=60)
        assert done.returncode == 125 and done.stdout == b"", arguments


@MACOS
def test_macos_the_child_can_neither_start_a_process_nor_write_outside_its_folder(protected, installed, monkeypatch,
                                                                                 root, tmp_path):
    stand_in(monkeypatch, protected, "fork")
    assert run_docx(root).status == "failed"                      # the fork is refused: the stand-in fails
    outside = tmp_path / "ausserhalb.txt"
    stand_in(monkeypatch, protected, "write_outside", __OUTSIDE__=repr(str(outside)))
    assert run_docx(root).status == "failed" and not outside.exists()
    stand_in(monkeypatch, protected, "temp")                     # inside its folder it may write
    monkeypatch.setattr(protected, "TEMP_BYTES", 64 * MIB)
    monkeypatch.setattr(protected, "TIME_LIMIT_SECONDS", 3.0)
    aborted(run_docx(root), "time_limit")                          # it wrote, then slept until the limit


@LINUX
def test_linux_the_child_cannot_start_a_process(protected, installed, monkeypatch, root):
    stand_in(monkeypatch, protected, "fork")
    assert run_docx(root).status == "failed"


# -- 4. one run at a time per store; restart; temporary folders -------------------------------------------------------

def test_one_run_of_docling_at_a_time_per_store(protected, installed, monkeypatch, root):
    stand_in(monkeypatch, protected, "nothing")
    spans, real = [], source_text._run_child

    def recorded(*args, **kwargs):
        start = time.monotonic()
        try:
            return real(*args, **kwargs)
        finally:
            spans.append((start, time.monotonic()))
    monkeypatch.setattr(source_text, "_run_child", recorded)
    results = []
    threads = [threading.Thread(target=lambda: results.append(run_docx(root))) for _ in range(3)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(60)
    assert [r.status for r in results] == ["ok"] * 3
    spans.sort()
    assert all(earlier[1] <= later[0] for earlier, later in zip(spans, spans[1:])), spans


STAMPING = r"""
import sys
sys.path.insert(0, sys.argv[2])
from open_intelligence.documents import docling_run, extract as extract_module
from open_intelligence.documents.extract import ExtractionConfig, extract
import test_k3a_docling_limits as here
extract_module.docling_version = lambda: "stand-in"
docling_run.WORKER = ["-I", "-c", sys.argv[3]]
print(extract(here.DOCX, None, "vermerk.docx", config=ExtractionConfig(store=sys.argv[1])).blocks[0].text)
"""


def test_one_run_of_docling_at_a_time_per_store_also_across_processes(root, tmp_path):
    """Three processes (as the Redaktion and two command lines) on one store: their children never run at the
    same time, so the memory of Docling's children in one store never adds up. Another store has its own lock."""
    code = (STAND_IN.replace("__ACTION__", ACTIONS["stamp"]).replace('"__BLOCK__ " + str(os.getpid())', "STAMP")
            .replace("__LIFETIME__", str(LIFETIME)))
    other = tmp_path / "anderer"
    WorkspaceRegistry(other).create("beta", actor="tester", purpose="open-source-research", protection="standard")
    stores = [root, root, root, other]
    parents = [subprocess.Popen([sys.executable, "-c", STAMPING, str(where), str(Path(__file__).parent), code],
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True) for where in stores]
    spans = [tuple(map(float, parent.communicate(timeout=120)[0].split())) for parent in parents]
    same = sorted(spans[:3])
    assert all(earlier[1] <= later[0] for earlier, later in zip(same, same[1:])), same
    assert any(span[0] < spans[3][1] and spans[3][0] < span[1] for span in same), \
        "a store of its own waits for no other (one lock per store, not per machine)"


def test_after_an_abort_the_next_run_starts_and_succeeds(protected, installed, monkeypatch, root):
    stand_in(monkeypatch, protected, "sleep")
    monkeypatch.setattr(protected, "TIME_LIMIT_SECONDS", 1.0)
    aborted(run_docx(root), "time_limit")
    stand_in(monkeypatch, protected, "nothing")
    assert run_docx(root).status == "ok" and stagings(root) == []


def test_a_temporary_folder_left_by_a_process_that_ended_is_removed_by_the_next_run(protected, installed,
                                                                                   monkeypatch, root):
    stale = Path(root) / "ausgaben" / ("a" * 32)
    (stale / "inhalt").mkdir(parents=True)
    (stale / "inhalt" / "rest").write_bytes(b"x" * 1024)
    (Path(root) / "ausgaben" / ("a" * 32 + ".lock")).write_bytes(b"")
    stand_in(monkeypatch, protected)
    assert run_docx(root).status == "ok"
    assert stagings(root) == []


def test_without_a_store_docling_is_not_started_and_the_system_temporary_folder_stays_unused(protected, installed,
                                                                                              monkeypatch, tmp_path):
    """K1, R12: the child works in a staging of the store, never in the system's temporary folder."""
    import tempfile
    watched = tmp_path / "tmp"
    watched.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(watched))
    stand_in(monkeypatch, protected, "write_outside", __OUTSIDE__=repr(str(tmp_path / "gestartet")))
    aborted(run_docx(None), "no_store")
    assert list(watched.iterdir()) == [] and not (tmp_path / "gestartet").exists()


def test_after_a_run_every_file_of_the_store_has_a_classification(protected, installed, monkeypatch, root):
    """K2 (L22): a deletion is complete only while every file of the store is classified; the lock of Docling
    stays in the store after the run."""
    from open_intelligence.data import content_contract
    stand_in(monkeypatch, protected)
    assert run_docx(root).status == "ok"
    assert (Path(root) / protected.LOCK).exists()
    assert content_contract.unclassified_files(root) == []


# -- 5. no way around it -------------------------------------------------------------------------------------------------

def test_a_stand_in_for_docling_runs_only_in_tests(monkeypatch):
    monkeypatch.delitem(sys.modules, "pytest")
    with pytest.raises(RuntimeError, match="tests only"):
        extract(DOCX, None, "vermerk.docx", docling=fake_docling())


def test_every_product_path_runs_docling_through_the_protected_run_in_its_store(protected, installed, monkeypatch,
                                                                                root, capsys):
    """``service.process`` (the Redaktion's job, ``documents process``, ``documents rebuild --reprocess``) gives
    the store; nothing else in the package converts with Docling."""
    seen = []
    monkeypatch.setattr(protected, "run", lambda content, fmt, name, **kw: seen.append(kw["store"]) or
                        {"status": "ok", "pages": None, "warnings": [], "blocks": [["paragraph", "x", None, None, None]]})
    original = store(root, None, DOCX, name="vermerk.docx", content_type=None)
    outcome = service.process(context(root, None), original.retrieval_id, authority=AUTHORITY,
                              extraction=ExtractionConfig(), chunking=ChunkConfig(), force=True)
    assert outcome.status == "indexed" and seen == [str(root)]
    from open_intelligence.documents import cli as documents_cli
    assert documents_cli.main(["process", original.retrieval_id, "--force", "--actor", "tester", "--store",
                               str(root)]) == 0
    assert documents_cli.main(["rebuild-index", "--reprocess", "--actor", "tester", "--store", str(root)]) == 0
    assert seen == [str(root)] * 3
    source = Path(extract_module.__file__).parent.parent
    users = sorted(str(path.relative_to(source)) for path in source.rglob("*.py")
                   if any(name in path.read_text(encoding="utf-8")
                          for name in ("DocumentConverter(", "default_converter(", "_docling_here(")))
    assert users == ["documents/docling_child.py", "documents/extract.py"], users


# -- 6. the index keeps an earlier state and the reason -------------------------------------------------------------

def test_an_abort_keeps_the_earlier_index_and_the_reason_survives(protected, installed, monkeypatch, root):
    original = store(root, None, DOCX, name="vermerk.docx", content_type=None)
    ctx = context(root, None)

    def process(**kw):
        return service.process(ctx, original.retrieval_id, authority=AUTHORITY, extraction=ExtractionConfig(),
                               chunking=ChunkConfig(), force=True)
    stand_in(monkeypatch, protected, block="Erster Stand")
    assert process().status == "indexed"
    index = DocumentIndex(root, scope="public")
    before = (index.documents(), index.chunks(original.sha256))
    stand_in(monkeypatch, protected, "sleep")
    monkeypatch.setattr(protected, "TIME_LIMIT_SECONDS", 1.0)
    outcome = process()
    assert outcome.status == "failed" and outcome.chunks == 0
    assert (index.documents(), index.chunks(original.sha256)) == before           # nothing of the run
    kept = DocumentIndex(root, scope="public").aborted(original.sha256)           # read anew, as after a restart
    assert kept["code"] == "time_limit" and kept["number"] == 1.0
    note = texts.index_failure_note(kept)
    assert note.startswith("Die Aufbereitung für die Suche (Docling) dauerte länger als die Zeitgrenze von 1 s")
    assert "ein früherer Suchindex des Dokuments bleibt unverändert" in note
    from open_intelligence.redaktion.sources import _index_state
    state = _index_state(index.current(original.sha256), False, kept)
    assert state["code"] == "indexed" and "der letzte Versuch wurde abgebrochen" in state["label"]
    assert state["warnings"] == [note]
    stand_in(monkeypatch, protected, block="Zweiter Stand")
    monkeypatch.setattr(protected, "TIME_LIMIT_SECONDS", 60.0)
    assert process().status == "indexed" and index.aborted(original.sha256) is None


def test_an_abort_without_an_earlier_index_writes_no_entry_and_the_deletion_removes_the_reason(protected, installed,
                                                                                               monkeypatch, root):
    original = store(root, None, DOCX, name="vermerk.docx", content_type=None)
    stand_in(monkeypatch, protected, "crash")
    outcome = service.process(context(root, None), original.retrieval_id, authority=AUTHORITY,
                              extraction=ExtractionConfig(), chunking=ChunkConfig())
    assert outcome.status == "failed"
    index = DocumentIndex(root, scope="public")
    assert index.documents() == [] and index.aborted(original.sha256)["code"] == "docling_failed"
    from open_intelligence.redaktion.sources import _index_state
    state = _index_state(None, False, index.aborted(original.sha256))
    assert state["code"] == "failed" and state["label"] == "Indexierung abgebrochen"
    index.remove_capture(original.retrieval_id)
    assert index.aborted(original.sha256) is None


CODES = ("time_limit", "cpu_limit", "memory_budget", "temp_limit", "file_limit", "output_limit", "output_invalid",
         "docling_failed", "signal", "output_held", "watch_lost", "limits_not_set", "isolation_unavailable",
         "memory_unreadable", "no_store", "docling_unavailable", "memory_exhausted")


def test_every_reason_a_run_can_end_with_has_its_german_sentence(protected):
    """The codes a run can end with: those of ``source_text._run_child`` and those ``docling_run`` adds."""
    source = Path(protected.__file__).read_text(encoding="utf-8")
    for code in ("temp_limit", "file_limit", "output_limit", "output_invalid", "docling_failed", "memory_unreadable",
                 "isolation_unavailable", "no_store"):
        assert f'"{code}"' in source, code
    assert set(texts.INDEX_FAILURES) == set(CODES)
    for code, sentence in texts.INDEX_FAILURES.items():
        note = texts.index_failure_note({"code": code, "number": 7})
        assert note.endswith(".") and "Docling" in note and "{n}" not in note, code
    assert texts.index_failure_note({"code": "neu"}) == texts.INDEX_FAILURE_UNKNOWN



# -- 7. correction after the independent review of F6 (findings 1, 2, 4, 6, 7, 8) ---------------------------------------
#
# Each test here was red at ``b13075a`` (the state before the correction), except where it says it is a counter-check
# against a mutation (finding 7) or a record of a limitation (finding 6).

PDF = b"%PDF-1.4 F6 Korrektur"
FAILED_STATUS = ('sys.stdout.write(json.dumps({"status": "failed", "pages": None, "warnings": ["Docling conversion '
                 'failed (MemoryError: )"], "blocks": []})); sys.stdout.flush(); sys.exit(0)')
EXTRA_KEY = ('sys.stdout.write(json.dumps({"status": "ok", "pages": None, "warnings": [], "blocks": [], "mehr": 1})); '
             'sys.stdout.flush(); sys.exit(0)')


def stand_in_code(monkeypatch, protected, action: str, **values):
    """The stand-in with an action given here (not one of ``ACTIONS``)."""
    code = STAND_IN.replace("__ACTION__", action).replace("__BLOCK__", "Stand-in")
    for name, value in {"__LIFETIME__": str(LIFETIME), **values}.items():
        code = code.replace(name, value)
    monkeypatch.setattr(protected, "WORKER", ["-I", "-c", code])


def indexed_then(monkeypatch, protected, root, then, *, content=DOCX, name="vermerk.docx", content_type=None,
                 extraction=None):
    """An original indexed by a run that succeeded, then processed again by ``then`` (a stand-in action); the
    index and the record of the abort after it."""
    original = store(root, None, content, name=name, content_type=content_type)
    ctx = context(root, None)
    config = extraction or ExtractionConfig()

    def process():
        return service.process(ctx, original.retrieval_id, authority=AUTHORITY, extraction=config,
                               chunking=ChunkConfig(), force=True)
    stand_in(monkeypatch, protected, block="Erster Stand")
    assert process().status == "indexed"
    index = DocumentIndex(root, scope="public")
    before = (index.documents(), index.chunks(original.sha256))
    then()
    return original, process, index, before


def test_a_child_that_reports_a_failed_conversion_is_an_abort_and_the_earlier_index_stays(protected, installed,
                                                                                           monkeypatch, root):
    """Finding 1: what the child writes is a result only with the status ok or partial; any other status (a
    failure Docling caught inside the child) is an abort, and the earlier index stays."""
    original, process, index, before = indexed_then(
        monkeypatch, protected, root, lambda: stand_in_code(monkeypatch, protected, FAILED_STATUS))
    outcome = process()
    assert outcome.status == "failed" and outcome.chunks == 0
    assert (index.documents(), index.chunks(original.sha256)) == before
    assert index.aborted(original.sha256)["code"] == "output_invalid"


def test_an_output_of_the_right_kind_with_one_key_too_many_is_not_used(protected, installed, monkeypatch, root):
    """Finding 7 (counter-check): ``run`` takes the child's output only through ``parsed``; a run that took any
    JSON (``json.loads``) would pass this valid JSON with one key too many."""
    stand_in_code(monkeypatch, protected, EXTRA_KEY)
    aborted(run_docx(root), "output_invalid")


def test_the_worker_writes_a_result_only_for_ok_and_partial_and_ends_with_a_fixed_code_otherwise(protected):
    """Finding 1: in the worker, a conversion that raised, a failure Docling reported, a converter that could not
    be made (Docling or its models not usable in the child) and an unknown status are no result: no output, and an
    exit code the parent turns into a fixed code."""
    from open_intelligence.documents import docling_child
    from open_intelligence.documents.extract import Extraction
    cases = {"ok": None, "partial": None, "failed": "docling_failed", "unsupported": "docling_unavailable",
             "sonderbar": "docling_failed"}
    for status, code in cases.items():
        exit_code = docling_child.outcome(Extraction("pdf", "docling", "x", status))
        if code is None:
            assert exit_code is None, status
        else:
            assert exit_code is not None and exit_code != 0, status
            assert protected.code_of_exit(exit_code)[0] == code, status


def test_memory_exhaustion_that_docling_catches_still_ends_the_worker(tmp_path):
    """Finding 1 (Linux, ``RLIMIT_AS``): a ``MemoryError`` or PyTorch's error for a failed allocation ends the
    worker with ``MEMORY_EXHAUSTED`` at once, even where Docling catches it (a page that "failed"); any other
    error that is caught goes on as before."""
    from open_intelligence.documents import docling_child
    program = ("from open_intelligence.documents.docling_child import _memory_guard\n_memory_guard()\n"
               "try:\n    raise ValueError('normal')\nexcept ValueError:\n    pass\nprint('weiter', flush=True)\n"
               "try:\n    __RAISE__\nexcept Exception:\n    pass\nprint('lebt', flush=True)\n")
    for raising in ("bytearray(1 << 62)", "raise MemoryError()",
                    "raise RuntimeError(\"[enforce fail at alloc_cpu.cpp:118] DefaultCPUAllocator: can't allocate "
                    "memory: you tried to allocate 1 bytes\")"):
        done = subprocess.run([sys.executable, "-I", "-c", program.replace("__RAISE__", raising)],
                              capture_output=True, text=True, timeout=30, cwd=tmp_path)
        assert done.returncode == docling_child.MEMORY_EXHAUSTED, (raising, done.returncode, done.stderr[-300:])
        assert done.stdout == "weiter\n", raising
    from open_intelligence.documents import docling_run
    assert docling_run.code_of_exit(docling_child.MEMORY_EXHAUSTED)[0] == "memory_exhausted"


def test_without_models_or_docling_a_run_is_an_abort_and_the_earlier_index_stays(protected, installed, monkeypatch,
                                                                                  root, tmp_path):
    """Finding 1/2: missing models (or Docling not installed) are no result: the earlier index stays and the
    reason is kept; what ``extract`` says stays as before (``unsupported``)."""
    models = tmp_path / "modelle"
    models.mkdir()
    original, process, index, before = indexed_then(
        monkeypatch, protected, root, lambda: None, content=PDF, name="bericht.pdf", content_type="application/pdf",
        extraction=ExtractionConfig(docling_artifacts=str(models)))
    models.rmdir()
    outcome = process()
    assert outcome.status == "failed" and (index.documents(), index.chunks(original.sha256)) == before
    assert index.aborted(original.sha256)["code"] == "docling_unavailable"
    monkeypatch.setattr(extract_module, "docling_version", lambda: None)
    result = extract(DOCX, None, "vermerk.docx", config=ExtractionConfig(store=str(root)))
    assert result.status == "unsupported" and result.aborted == {"code": "docling_unavailable", "number": None}


def test_a_relative_model_folder_is_found_by_the_child(protected, installed, monkeypatch, root, tmp_path):
    """Finding 2: the child works in its staging; a relative folder of models (``OI_DOCLING_ARTIFACTS``) is the
    folder relative to the caller, as before F6, and reaches the child as an absolute path."""
    work = tmp_path / "arbeit"
    (work / "modelle").mkdir(parents=True)
    monkeypatch.chdir(work)
    monkeypatch.setenv("OI_DOCLING_ARTIFACTS", "modelle")
    stand_in_code(monkeypatch, protected,
                  "assert os.path.isabs(request['artifacts']) and os.path.isdir(request['artifacts']), request")
    result = extract(PDF, "application/pdf", "bericht.pdf", config=ExtractionConfig(store=str(root)))
    assert result.status == "ok" and result.aborted is None, result.warnings


def test_rebuild_with_reprocessing_keeps_the_earlier_index_when_a_run_is_no_result(protected, installed, monkeypatch,
                                                                                   root):
    """Finding 1 on the way ``documents rebuild-index --reprocess``."""
    original, _, index, before = indexed_then(
        monkeypatch, protected, root, lambda: stand_in_code(monkeypatch, protected, FAILED_STATUS))
    report = service.rebuild(context(root, None), authority=AUTHORITY, reprocess=True, extraction=ExtractionConfig(),
                             chunking=ChunkConfig())
    assert [r["status"] for r in report["reprocessed"]] == ["failed"]
    assert (index.documents(), index.chunks(original.sha256)) == before
    assert index.aborted(original.sha256)["code"] == "output_invalid"


def test_rebuild_removes_the_record_of_an_abort_whose_original_is_gone(protected, installed, monkeypatch, root):
    """K2 before keeping: a record of an abort for a retrieval that is no longer there (or no longer permitted)
    goes with ``rebuild``, as the captures of such a retrieval go; one whose original is there stays."""
    original = store(root, None, DOCX, name="vermerk.docx", content_type=None)
    index = DocumentIndex(root, scope="public")
    index.record_abort(original.sha256, retrieval_id=original.retrieval_id, engine="docling", code="time_limit",
                       number=1.0)
    index.record_abort("e" * 64, retrieval_id="nicht-mehr-da", engine="docling", code="time_limit", number=1.0)
    service.rebuild(context(root, None), authority=AUTHORITY, reprocess=False, extraction=ExtractionConfig(),
                    chunking=ChunkConfig())
    assert index.aborted("e" * 64) is None and index.aborted(original.sha256)["code"] == "time_limit"


def test_an_original_deleted_while_its_run_was_aborted_leaves_no_record(protected, installed, monkeypatch, root):
    """Finding 7 (counter-check): the record of an abort is written under the shared deletion lock and only while
    the original is still there (#163)."""
    from open_intelligence.acquisition.deletion import delete_original
    original = store(root, None, DOCX, name="vermerk.docx", content_type=None)
    ctx = context(root, None)
    stand_in(monkeypatch, protected, "crash")
    real = service.extract

    def deleted_meanwhile(*args, **kw):
        result = real(*args, **kw)
        assert delete_original(ctx, AUTHORITY, original.retrieval_id, actor="tester").complete
        return result
    monkeypatch.setattr(service, "extract", deleted_meanwhile)
    outcome = service.process(ctx, original.retrieval_id, authority=AUTHORITY, extraction=ExtractionConfig(),
                              chunking=ChunkConfig())
    assert outcome.status == "refused" and outcome.message == service.DELETED_MEANWHILE
    assert DocumentIndex(root, scope="public").aborted(original.sha256) is None


def test_what_the_child_left_in_its_temporary_folder_is_checked_once_more_after_it_ended(protected, installed,
                                                                                          monkeypatch, root):
    """Finding 8: the watch of the temporary folder looks every ``TEMP_WATCH_INTERVAL`` s; a child that fills it
    and ends between two looks is caught by the last look, before anything of it is taken."""
    monkeypatch.setattr(protected, "TEMP_WATCH_INTERVAL", 3600.0)
    monkeypatch.setattr(protected, "TEMP_BYTES", 1 * MIB)
    stand_in_code(monkeypatch, protected, "open(os.path.join(os.environ['TMPDIR'], 'voll'), 'wb').write(b'x' * (3 * 1024 * 1024))")
    aborted(run_docx(root), "temp_limit")
    assert stagings(root) == []


@MACOS
def test_macos_a_file_the_child_made_unremovable_keeps_a_deletion_open_until_it_is_freed(protected, installed,
                                                                                         monkeypatch, root):
    """Finding 6 (a limitation, recorded): a child may set ``UF_IMMUTABLE`` on a file in its folder (the profile
    allows writing there). The run's result is used, the folder stays; no later output uses it; a deletion is
    not complete while it is there, and once the flag is taken away (``chflags -R nouchg``),
    ``purge-derived`` finishes the deletion."""
    import stat
    from open_intelligence.acquisition.deletion import delete_original, purge_derived
    original = store(root, None, DOCX, name="vermerk.docx", content_type=None)
    ctx = context(root, None)
    stand_in_code(monkeypatch, protected, "path = os.path.join(os.environ['TMPDIR'], 'fest')\nopen(path, 'wb').write(b'x')\n"
                  "os.chflags(path, stat.UF_IMMUTABLE)".replace("stat.", "__import__('stat')."))
    assert service.process(ctx, original.retrieval_id, authority=AUTHORITY, extraction=ExtractionConfig(),
                           chunking=ChunkConfig()).status == "indexed"
    left = [p for p in (Path(root) / "ausgaben").rglob("fest")]
    assert len(left) == 1
    try:
        stand_in(monkeypatch, protected)
        assert run_docx(root).status == "ok"                          # a later run works beside it
        result = delete_original(ctx, AUTHORITY, original.retrieval_id, actor="tester")
        assert not result.complete
        assert any("staging" in str(e) or "fest" in str(e) or "emptied" in str(e)
                   for e in getattr(result, "errors", []) + [x for s in result.scopes for x in s.errors]), result
    finally:
        os.chflags(left[0], 0)
    assert purge_derived(ctx, AUTHORITY, retrieval_id=original.retrieval_id, actor="tester").complete
    assert stagings(root) == []



def test_the_child_can_neither_connect_nor_write_outside_its_folder(protected, installed, monkeypatch, root,
                                                                     tmp_path, request):
    """Finding 3: what the **system** refuses the child, apart from what Docling's code does (``test_documents_
    docling``). macOS: the profile refuses network and writing outside the child's folder. Linux: the seccomp
    filter refuses only new processes; network and files are **not** isolated there. That gap is not hidden by a
    green test: under Linux this test is an expected failure (strict), and turns red once it passes. The expected
    failure covers only that gap (R8): the run itself must succeed first, as a regular check, and only a failed
    check of network or file (an ``AssertionError`` of the last two checks) counts as the expected failure."""
    import socket
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    server.settimeout(5)
    port = server.getsockname()[1]
    outside = tmp_path / "ausserhalb.txt"
    stand_in_code(monkeypatch, protected,
                  "import socket\ntry:\n    socket.create_connection(('127.0.0.1', __PORT__), timeout=2).sendall(b'x')\n"
                  "except OSError:\n    pass\ntry:\n    open(__OUTSIDE__, 'w').write('x')\nexcept OSError:\n    pass",
                  __PORT__=str(port), __OUTSIDE__=repr(str(outside)))
    connected = []

    def accept():
        try:
            connected.append(server.accept()[0])
        except OSError:
            pass
    waiter = threading.Thread(target=accept)
    waiter.start()
    try:
        result = run_docx(root)
    finally:
        server.close()
        waiter.join()
    for connection in connected:
        connection.close()
    assert result.status == "ok" and result.aborted is None, (result.status, result.aborted)
    if sys.platform.startswith("linux"):
        request.applymarker(pytest.mark.xfail(strict=True, raises=AssertionError,
                                              reason="K1 unter Linux: keine Netz- und Dateiisolation des "
                                                     "Docling-Kindes (nur seccomp gegen neue Prozesse)"))
    assert connected == [], "the child reached a local port"
    assert not outside.exists(), "the child wrote outside its folder"


def test_the_codes_the_worker_ends_with_are_none_the_isolation_answers_with():
    """The worker's own codes never collide with those by which the isolation says it refused (they would turn a
    conversion that failed into ``isolation_unavailable``)."""
    from open_intelligence.documents import docling_child
    own = {docling_child.CONVERSION_FAILED, docling_child.UNAVAILABLE, docling_child.MEMORY_EXHAUSTED,
           docling_child.LIFELINE_ENDED, docling_child.LIMITS_NOT_SET}
    refused = {code for codes in source_text._REFUSED_BY.values() for code in codes}
    assert len(own) == 5 and not own & (refused - {docling_child.LIMITS_NOT_SET}) and 0 not in own


# -- 8. second correction round after the independent re-review (R1, R3, R4, R6) -----------------------------------------
#
# Each test says whether it was red at ``2e30349`` for its behaviour, or is a counter-check (it was green there and
# turns red when the protection it names is taken out; ``k3a-messung/f6/r2``).

UNREADABLE_FOLDER = ("folder = os.path.join(os.environ['TMPDIR'], 'zu')\nos.mkdir(folder)\n"
                     "open(os.path.join(folder, 'klein'), 'wb').write(b'x')\nos.chmod(folder, 0)")
UNREADABLE_TEMP = "open(os.path.join(os.environ['TMPDIR'], 'klein'), 'wb').write(b'x')\nos.chmod(os.environ['TMPDIR'], 0)"


def free(root):
    """The restart path of the documentation: give the owner back the right to read and enter every folder in the
    stagings of the store (``chmod -R u+rwx``), so a deletion can remove them."""
    subprocess.run(["chmod", "-R", "u+rwx", str(Path(root) / "ausgaben")], check=True)


@pytest.mark.parametrize("action", [UNREADABLE_FOLDER, UNREADABLE_TEMP], ids=["folder-inside", "temporary-folder"])
def test_a_temporary_folder_that_cannot_be_checked_whole_is_an_abort_and_a_deletion_stays_open(
        protected, installed, monkeypatch, root, action):
    """R1: a size that cannot be checked completely (here: a folder the child made unreadable, ``chmod 000``, also
    under Linux) is no result, however small what lies in it: the earlier index stays, nothing of the run is used.
    Its staging cannot be removed: a deletion of the original is then **not complete**; after the restart path
    (``chmod -R u+rwx`` on the folders of ``ausgaben``), ``originals purge-derived`` completes it."""
    from open_intelligence.acquisition.deletion import delete_original, purge_derived
    original, process, index, before = indexed_then(
        monkeypatch, protected, root, lambda: stand_in_code(monkeypatch, protected, action))
    try:
        outcome = process()
        assert outcome.status == "failed" and outcome.chunks == 0
        assert (index.documents(), index.chunks(original.sha256)) == before
        assert index.aborted(original.sha256)["code"] == "temp_limit"
        assert stagings(root) != []                                       # left behind: it cannot be removed
        stand_in(monkeypatch, protected)
        assert run_docx(root).status == "ok"                              # a later run works beside it
        ctx = context(root, None)
        result = delete_original(ctx, AUTHORITY, original.retrieval_id, actor="tester")
        assert not result.complete
    finally:
        free(root)
    assert purge_derived(ctx, AUTHORITY, retrieval_id=original.retrieval_id, actor="tester").complete
    assert stagings(root) == [] and DocumentIndex(root, scope="public").aborted(original.sha256) is None


def test_any_error_of_the_size_check_other_than_a_file_that_is_gone_counts_as_unchecked(protected, tmp_path,
                                                                                         monkeypatch):
    """R1: not only ``chmod 000``: whatever error the walk through the folder meets makes the size unchecked
    (None), and an unchecked size passes the limit. A file the child removed between listing and looking at it is
    gone and counts nothing (Docling's libraries remove their temporary files while they run)."""
    import errno
    folder = tmp_path / "temp"
    (folder / "innen").mkdir(parents=True)
    (folder / "innen" / "datei").write_bytes(b"x" * 10)
    assert protected._size(str(folder)) >= 10
    real = os.scandir

    def failing(path, number):
        def scandir(where):
            if os.path.basename(where) == "innen":
                raise OSError(number, "simuliert")
            return real(where)
        return scandir
    for number in (errno.EIO, errno.EACCES, errno.ELOOP, errno.ENAMETOOLONG):
        monkeypatch.setattr(os, "scandir", failing(folder, number))
        assert protected._size(str(folder)) is None, number
        look = protected._temp_watch(str(folder), 1 * MIB, 0.0)
        assert look() is not None and look()[1] == "temp_limit", number
    monkeypatch.setattr(os, "scandir", failing(folder, errno.ENOENT))
    assert protected._size(str(folder)) == 0                              # the folder inside is gone


def test_the_memory_guard_is_switched_on_in_the_real_worker(protected, installed, monkeypatch, root):
    """R3 (counter-check): the worker itself (``docling_child.main``, not a stand-in of it) switches the memory
    guard on: a memory error that the conversion catches still ends the run (``memory_exhausted``) and the earlier
    index stays. Only the conversion is replaced, in the child, after the worker's module is loaded. Green at
    ``2e30349``; red once ``_memory_guard()`` is taken out of ``main``. macOS and Linux: Python's ``MemoryError``
    (an allocation the system refuses) and PyTorch's error for a failed allocation; Linux in addition an
    allocation past the address space the parent set (``RLIMIT_AS``)."""
    raising = {"python": "bytearray(1 << 62)",
               "pytorch": "raise RuntimeError(\"DefaultCPUAllocator: can't allocate memory: you tried to allocate 1\")"}
    if sys.platform.startswith("linux"):
        monkeypatch.setattr(protected, "ADDRESS_SPACE_BYTES", 1024 * MIB)
        raising["address-space"] = "bytearray(1536 * 1024 * 1024)"
    worker = ("import sys\nfrom open_intelligence.documents import docling_child, extract\n"
              "def caught(content, fmt, name, config, factory):\n"
              "    try:\n        __RAISE__\n    except Exception:\n        pass\n"
              "    result = extract.Extraction(fmt, 'docling', 'x', 'partial')\n"
              "    result.blocks = [extract.Block('paragraph', 'Nach dem Speicherfehler')]\n    return result\n"
              "extract._docling_here = caught\ndocling_child.main(sys.argv[1:])\n")
    for name, raised in raising.items():
        original, process, index, before = indexed_then(
            monkeypatch, protected, root,
            lambda: monkeypatch.setattr(protected, "WORKER", ["-I", "-c", worker.replace("__RAISE__", raised)]))
        outcome = process()
        assert outcome.status == "failed", (name, outcome.status, outcome.message)
        assert (index.documents(), index.chunks(original.sha256)) == before, name
        assert index.aborted(original.sha256)["code"] == "memory_exhausted", name


def test_the_record_of_an_abort_is_written_under_the_deletion_lock(protected, installed, monkeypatch, root):
    """R6 (counter-check): a deletion that starts while the record of an abort is being written waits for it and
    then removes it; without the shared deletion lock around check and write, the deletion would run in between,
    and a record of the deleted original would stay (#163). Green at ``2e30349``; red without the lock."""
    from open_intelligence.acquisition.deletion import delete_original
    original = store(root, None, DOCX, name="vermerk.docx", content_type=None)
    ctx = context(root, None)
    stand_in(monkeypatch, protected, "crash")
    real = DocumentIndex.record_abort
    deletion = {}

    def record_while_deleting(self, *args, **kw):
        def delete():
            deletion["result"] = delete_original(ctx, AUTHORITY, original.retrieval_id, actor="tester")
        worker = threading.Thread(target=delete)
        worker.start()
        worker.join(2.0)                            # with the lock it waits here; without, it is done
        deletion["waited"] = worker.is_alive()
        real(self, *args, **kw)
        deletion["thread"] = worker
    monkeypatch.setattr(DocumentIndex, "record_abort", record_while_deleting)
    outcome = service.process(ctx, original.retrieval_id, authority=AUTHORITY, extraction=ExtractionConfig(),
                              chunking=ChunkConfig())
    deletion["thread"].join(30)
    assert outcome.status == "failed" and deletion["result"].complete
    assert deletion["waited"], "the deletion ran while the record of the abort was written"
    assert DocumentIndex(root, scope="public").aborted(original.sha256) is None


@pytest.mark.parametrize("case", ["raises", "failed", "unsupported", "memory"])
def test_a_stand_in_of_docling_keeps_the_same_guarantees_as_the_protected_child(protected, installed, monkeypatch,
                                                                                root, case):
    """R4: the stand-in of the tests (``docling=`` of ``service.process``) and the protected child give the same:
    a run without result is an abort with a fixed code, the earlier index stays, the reason is kept, nothing of
    the run is used. Red at ``2e30349`` (the stand-in replaced the index by "failed")."""
    from test_documents import FakeDocument, FakeResult, Item
    behaviour = {"raises": fake_docling(error=ValueError("kaputt")),
                 "failed": fake_docling(FakeResult(FakeDocument([Item("text", "x")]), status="failure")),
                 "memory": fake_docling(error=MemoryError("voll"))}
    expected = {"raises": "docling_failed", "failed": "docling_failed", "unsupported": "docling_unavailable",
                "memory": "memory_exhausted"}
    if case == "unsupported":
        def unavailable(fmt, config):
            raise RuntimeError("keine Modelle")
        behaviour[case] = unavailable
    original = store(root, None, DOCX, name="vermerk.docx", content_type=None)
    ctx = context(root, None)

    def process(docling):
        return service.process(ctx, original.retrieval_id, authority=AUTHORITY, extraction=ExtractionConfig(),
                               chunking=ChunkConfig(), force=True, docling=docling)
    assert process(fake_docling()).status == "indexed"
    index = DocumentIndex(root, scope="public")
    before = (index.documents(), index.chunks(original.sha256))
    outcome = process(behaviour[case])
    assert outcome.status == "failed" and outcome.chunks == 0, (outcome.status, outcome.message)
    assert (index.documents(), index.chunks(original.sha256)) == before
    assert index.aborted(original.sha256)["code"] == expected[case]


def test_an_extraction_of_the_size_of_real_documents_is_taken(protected):
    """Regression: a real document of 352 pages gave 6,199 blocks (``k3a-messung/f6/r2``); an extraction of
    200,000 paragraphs and tables of that kind is taken."""
    block = '["paragraph","Stellungnahme, Absatz, Satz.",null,1,null],["table","a | b",null,1,[["a","b"],["c","d"]]],'
    data = ('{"status":"ok","pages":352,"warnings":[],"blocks":[' + block * 100_000 + '["caption","Ende",null,1,null]]}')
    assert protected.parsed(data.encode()) is not None


# -- 9. third correction round (P1, P2) --------------------------------------------------------------------------------

def test_an_extraction_is_not_refused_for_the_commas_and_colons_in_its_texts(protected):
    """P1: what bounds the output is its size (``OUTPUT_BYTES``, while it is read) and its form, nothing else. The
    count of values of the second round (removed) counted the commas and colons inside texts and so refused large
    tables of real XLSX files. Red at ``0462ee7``: this valid extraction, one table whose cells hold 9 million
    commas and colons, was no extraction there."""
    cell = "a,b:" * 2_300_000
    data = json.dumps({"status": "ok", "pages": None, "warnings": [],
                       "blocks": [["table", "x", None, None, [[cell, cell]]]]}).encode()
    assert sum(data.count(mark) for mark in (b",", b":")) > 9_000_000 and len(data) < protected.OUTPUT_BYTES
    result = protected.parsed(data)
    assert result is not None and result["blocks"][0][4] == [[cell, cell]]
    assert not hasattr(protected, "MAX_VALUES")


PARTIAL_WORKER = """
import sys
from open_intelligence.documents import docling_child, extract
class Error:
    def __init__(self, number): self.error_message = f"Page {number} failed to parse."
class Item:
    label = "text"; text = "Seite eins war lesbar."; prov = []
class Document:
    pages = {1: None, 2: None}
    def iterate_items(self): return [(Item(), 1)]
class Result:
    status = "partial_success"; document = Document(); errors = [Error(n + 2) for n in range(__N__)]
class Converter:
    def convert(self, source, **kw): return Result()
extract.default_converter = lambda fmt, config: Converter()
docling_child.main(sys.argv[1:])
"""


@pytest.mark.parametrize("count", [0, 1, 49, 50, 51, 500])
def test_many_warnings_of_a_partial_result_are_capped_the_same_way_in_the_child_and_in_a_stand_in(
        protected, installed, monkeypatch, root, count):
    """P2: Docling gives one warning for every page that failed. Up to ``MAX_WARNINGS`` (50) all are kept; beyond,
    the first 49 and one sentence that names how many are left out and how many there were in all. Only the
    number of single warnings is bounded: the result stays a result, **partial** stays partial, pages and blocks
    are as they were. The real worker (only the converter replaced, in the child) and a stand-in of the tests give
    the same warnings. Red at ``0462ee7`` for 51 and 500: the child's result was refused (``output_invalid``, no
    index), the stand-in kept every warning."""
    from test_documents import FakeDocument, FakeResult, Item
    originals = [f"Docling: Page {n + 2} failed to parse." for n in range(count)]
    monkeypatch.setattr(protected, "WORKER", ["-I", "-c", PARTIAL_WORKER.replace("__N__", str(count))])
    child = run_docx(root)
    errors = [type("E", (), {"error_message": f"Page {n + 2} failed to parse."})() for n in range(count)]
    stand_in_result = extract(DOCX, None, "vermerk.docx", docling=fake_docling(
        FakeResult(FakeDocument([Item("text", "Seite eins war lesbar.")]), status="partial_success", errors=errors)))
    for result in (child, stand_in_result):
        assert result.status == "partial" and result.aborted is None, (result.status, result.aborted)
        assert result.pages == 2 and [b.text for b in result.blocks] == ["Seite eins war lesbar."]
        if count <= 50:
            assert result.warnings == originals
        else:
            assert len(result.warnings) == 50 and result.warnings[:49] == originals[:49]
            summary = result.warnings[49]
            assert str(count - 49) in summary and str(count) in summary and len(summary) <= protected.MAX_WARNING
            assert summary not in originals
    assert child.warnings == stand_in_result.warnings


def test_a_partial_result_with_many_warnings_is_indexed_as_partial(protected, installed, monkeypatch, root):
    """P2 on the product path: 500 pages that failed do not turn a partial result into an abort or into a complete
    one: it is indexed, its status in the index is partial, and its warnings say how many there were."""
    monkeypatch.setattr(protected, "WORKER", ["-I", "-c", PARTIAL_WORKER.replace("__N__", "500")])
    original = store(root, None, DOCX, name="vermerk.docx", content_type=None)
    outcome = service.process(context(root, None), original.retrieval_id, authority=AUTHORITY,
                              extraction=ExtractionConfig(), chunking=ChunkConfig())
    index = DocumentIndex(root, scope="public")
    (document,) = index.documents()
    assert outcome.status == "indexed" and document["status"] == "partial" and index.aborted(original.sha256) is None
    assert len(document["warnings"]) == 50 and "500" in document["warnings"][-1] and "451" in document["warnings"][-1]


def test_while_a_deletion_is_not_finished_docling_is_not_started_for_another_original(protected, installed,
                                                                                      monkeypatch, root):
    """K2 on the way of Docling (gap named by the third review): while a deletion of an original is open (here:
    a staging that could not be removed), no staging is made, so Docling is not started for any original; the
    run is refused, nothing is indexed and no abort is recorded. After the restart path it runs again."""
    from open_intelligence.acquisition.deletion import delete_original, purge_derived
    first = store(root, None, DOCX, name="vermerk.docx", content_type=None)
    other = store(root, None, docx_bytes() + b"\n", name="anderes.docx", content_type=None)
    ctx = context(root, None)

    def process(retrieval):
        return service.process(ctx, retrieval.retrieval_id, authority=AUTHORITY, extraction=ExtractionConfig(),
                               chunking=ChunkConfig(), force=True)
    stand_in_code(monkeypatch, protected, UNREADABLE_FOLDER)
    try:
        assert process(first).status == "failed"
        assert not delete_original(ctx, AUTHORITY, first.retrieval_id, actor="tester").complete
        stand_in(monkeypatch, protected)
        outcome = process(other)
        index = DocumentIndex(root, scope="public")
        assert outcome.status == "refused", (outcome.status, outcome.message)
        assert index.current(other.sha256) is None and index.aborted(other.sha256) is None
    finally:
        free(root)
    assert purge_derived(ctx, AUTHORITY, retrieval_id=first.retrieval_id, actor="tester").complete
    assert process(other).status == "indexed"
