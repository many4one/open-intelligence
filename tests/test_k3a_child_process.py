"""K3a (audit II, finding B-19; implementation order #198 version 2.1, section 4.10): acceptance test T8, the limits
of the child process that reads a PDF. Regression tests: each was red on the starting point ``e65bf29`` (an
assertion or ``DID NOT RAISE``, never an import or set-up error), except the three that held there already and must
keep holding (a failed child gives no text; the original reaches the child on standard input only).

A test program stands in the place of ``pdftotext``: an executable of that name in a folder put first in ``PATH``,
so the real call of the production code starts it (``documents.source_text.text_of``, reached through
``KnowledgeStore.prepare_text`` on a real store with a stored PDF original). The program writes what it is and
what it sees (process id, process group, CPU limit, arguments, the bytes it got on standard input) into a report
file whose path is written into the program itself, not handed over in the environment, and it ends itself after
``LIFETIME`` seconds whatever happens, so no test can leave a process behind for long. A stand-in that takes
memory never takes more than the test names (a few hundred MiB).

The limits are module values of ``source_text`` that are read when the child is started; the tests of memory,
time and CPU lower them (``monkeypatch``).

**Memory** (decision E-B at checkpoint 1, 6.12.2026). Two tests, and neither stands in for the other:

- the **watch** (every system; on macOS it is all there is): the child's memory is looked at, and a child that
  holds more than the budget is ended after the fact. The test proves that, and it proves **no** hard limit and
  no bound of the memory the child holds before it is ended;
- the **hard limit under Linux** (``RLIMIT_AS``): the system itself refuses the memory. This test runs only on
  Linux and is skipped elsewhere with that reason; a skipped test proves nothing. On macOS no hard limit is
  enforced or claimed (``scripts/audit/child_memory_limit.py``).

**Open:** nothing of T8 is left as a placeholder. Not tested here: the limits against real ``pdftotext`` on large
real originals (the tests use the stand-in), and a child that leaves its process group.
"""

import hashlib
import json
import os
from pathlib import Path
import resource
import shutil
import signal
import sys
import tempfile
import threading
import time
import tracemalloc

import pytest

from open_intelligence import cli_common
from open_intelligence.acquisition.common import LOCAL_FILE, private_file_restrictions
from open_intelligence.data.original_store import DEFAULT_MAX_BYTES, OriginalRecord
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.documents import source_text
from open_intelligence.knowledge import texts
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from protection_fixtures import AUTHORITY

MIB = 1024 * 1024
LIFETIME = 40          # seconds after which the stand-in and its descendant end themselves, whatever happens
BOUND = 20.0           # seconds within which an extraction that must be ended has to be over (well below LIFETIME)
TEXT_MARK = "TEILTEXT-K3A"                 # stands in everything the stand-in writes to standard output
STDERR_MARK = "GEHEIM-K3A-STANDARDFEHLER"  # stands in everything it writes to standard error
GOOD_TEXT = f"{TEXT_MARK}: " + "Ein Dokument mit Textebene, wie pdftotext es in Lesereihenfolge ausgibt. " * 3

# The program that stands in for pdftotext. ``__CONFIG__`` is replaced by what one test wants of it.
STAND_IN = r'''
import hashlib, json, os, resource, signal, subprocess, sys, time

CONFIG = json.loads(__CONFIG__)


def note(**values):
    with open(CONFIG["report"], "a", encoding="utf-8") as report:
        report.write(json.dumps(values) + "\n")


def write(fd, block, amount):
    """Write ``amount`` bytes of ``block`` repeated; False as soon as nobody reads any more."""
    left = amount
    while left > 0:
        try:
            left -= os.write(fd, block[:left])
        except BrokenPipeError:
            return False
    return True


if "-v" in sys.argv[1:]:                      # ``texts.pdftotext_version``: the real program answers on stderr
    sys.stderr.write("pdftotext version 0.0.0 (K3a stand-in)\n")
    sys.exit(0)
signal.alarm(CONFIG["lifetime"])              # ends this process whatever happens (SIGALRM is not handled)
asked = []
if CONFIG.get("ignore_sigterm"):
    def asked_to_end(number, frame):
        if not asked:
            note(event="sigterm")
        asked.append(number)
    signal.signal(signal.SIGTERM, asked_to_end)
note(role="child", pid=os.getpid(), pgid=os.getpgrp(), cpu=list(resource.getrlimit(resource.RLIMIT_CPU)),
     argv=sys.argv[1:])
if CONFIG.get("descendant"):
    # A process of the same process group that holds none of the caller's pipes, ignores SIGTERM and ends itself.
    code = ("import json, os, signal, time\n"
            "signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
            f"signal.alarm({CONFIG['lifetime']})\n"
            f"open({CONFIG['report']!r}, 'a').write(json.dumps({{'role': 'descendant', 'pid': os.getpid(), "
            "'pgid': os.getpgrp()}) + '\\n')\n"
            "while True:\n    time.sleep(1)\n")
    subprocess.Popen([sys.executable, "-S", "-c", code], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL)
    waited = time.monotonic() + 10
    while '"descendant"' not in open(CONFIG["report"], encoding="utf-8").read() and time.monotonic() < waited:
        time.sleep(0.01)
unbroken = True
flood = CONFIG.get("stderr_bytes", 0)
if flood:                                     # before the input is read: the caller has to read while it writes
    unbroken = write(2, (CONFIG["stderr_mark"] + " " + "x" * 200 + "\n").encode() * 256, flood) and unbroken
else:                                         # one line, as the real program complains about a damaged PDF
    line = (CONFIG["stderr_mark"] + ": Syntax Error (17): Illegal character\n").encode()
    write(2, line, len(line))
received = sys.stdin.buffer.read()
note(event="input", bytes=len(received), sha256=hashlib.sha256(received).hexdigest())
text = CONFIG.get("text", "").encode("utf-8")
if text:
    unbroken = write(1, text, len(text)) and unbroken
much = CONFIG.get("stdout_bytes", 0)
if much:
    unbroken = write(1, (CONFIG["text_mark"] + " " + "y" * 200 + "\n").encode() * 256, much) and unbroken
note(event="written", unbroken=unbroken)
wanted = CONFIG.get("hold_mib", 0)
if wanted:                                    # never more than ``hold_mib``: the safety net of a memory test
    held, refused = [], False
    try:
        while len(held) * 8 < wanted:
            held.append(bytearray(8 * 2**20))  # zero-filled: every page is written
            time.sleep(0.02)
    except MemoryError:
        refused = True
    note(event="memory", held_mib=len(held) * 8, refused=refused)
    if refused:
        os._exit(3)
if CONFIG.get("burn"):
    while True:                               # CPU time until somebody ends this process (or the alarm does)
        pass
if CONFIG.get("stay"):
    while True:                               # does not end by itself (the alarm ends it at last)
        time.sleep(0.2)
if CONFIG.get("ignore_sigterm") and (asked or not unbroken):
    while True:                               # the caller wants this process gone; only SIGKILL ends it now
        time.sleep(0.2)
if CONFIG.get("die_by"):
    os.kill(os.getpid(), CONFIG["die_by"])
    time.sleep(5)
os._exit(CONFIG.get("exit", 0))
'''


class StandIn:
    """The test program in the place of ``pdftotext`` and what it reported."""

    def __init__(self, folder: Path):
        self.bin = folder / "bin"
        self.bin.mkdir()
        self.script, self.report = folder / "stand_in.py", folder / "bericht.jsonl"

    def install(self, **behaviour) -> None:
        """What the next extraction meets. ``text``: written to standard output; ``stdout_bytes``: that much more
        marked output; ``stderr_bytes``: that much marked output on standard error before the input is read;
        ``exit``: its return code; ``die_by``: the signal it ends itself with; ``descendant``: it starts a process
        of its group first; ``ignore_sigterm``: it does not end when asked to, and stays once the caller stopped
        reading or asked; ``hold_mib``: after its output it takes that much memory, 8 MiB every 20 ms, and never
        more (it reports how much it got and whether the system refused, and ends with 3 if it did); ``burn``:
        then it uses CPU time without end; ``stay``: then it sleeps without end."""
        config = {"report": str(self.report), "lifetime": LIFETIME, "text_mark": TEXT_MARK,
                  "stderr_mark": STDERR_MARK, **behaviour}
        self.script.write_text(STAND_IN.replace("__CONFIG__", repr(json.dumps(config))), encoding="utf-8")
        self.report.write_text("", encoding="utf-8")
        program = self.bin / "pdftotext"
        # ``exec``: the program is the process the caller started (same process id), not a child of a shell
        program.write_text(f'#!/bin/sh\nexec "{sys.executable}" -S "{self.script}" "$@"\n', encoding="utf-8")
        program.chmod(0o700)

    def notes(self) -> list[dict]:
        if not self.report.exists():
            return []
        return [json.loads(line) for line in self.report.read_text(encoding="utf-8").splitlines() if line.strip()]

    def child(self) -> dict:
        """What the stand-in reported of itself when the extraction started it."""
        found = [n for n in self.notes() if n.get("role") == "child"]
        assert len(found) == 1, f"the extraction did not start the stand-in for pdftotext exactly once: {found}"
        return found[0]

    def event(self, name: str) -> dict | None:
        return next((n for n in self.notes() if n.get("event") == name), None)

    def pids(self) -> list[int]:
        return [n["pid"] for n in self.notes() if "pid" in n]


class Scene:
    def __init__(self, folder: Path, temporary: Path):
        self.root = folder / "store"
        WorkspaceRegistry(self.root).create("fall", actor="tester", purpose="K3a", protection="standard")
        self.ctx = cli_common.context(str(self.root), "fall")
        self.temporary = temporary
        self.stand_in = StandIn(folder)
        self.knowledge = KnowledgeStore(self.ctx, AUTHORITY)

    def pdf(self, size: int = 2048) -> str:
        """Store a PDF original of ``size`` bytes (the stand-in never parses it); its SHA-256."""
        content = b"%PDF-1.7\n" + b"% K3a, ein Original ohne lesbaren Inhalt\n" * (size // 41 + 1)
        record = OriginalRecord(content[:size], LOCAL_FILE, "document", "gutachten.pdf",
                                "https://example.test/gutachten.pdf", "https://example.test/gutachten.pdf",
                                "2026-12-05T10:00:00+00:00", "application/pdf", 200, {})
        return self.ctx.originals().put(record, restrictions=private_file_restrictions(),
                                        authority=AUTHORITY).retrieval.sha256

    def attempt(self, sha256: str) -> dict:
        """One extraction through the knowledge store: ``refused`` (the message) or ``version``, and how long it
        took. Any other exception is the test's failure."""
        started = time.monotonic()
        try:
            outcome = {"version": self.knowledge.prepare_text(sha256, actor="tester")}
        except KnowledgeError as error:
            outcome = {"refused": str(error)}
        return {**outcome, "seconds": time.monotonic() - started}


@pytest.fixture
def scene(tmp_path, monkeypatch):
    temporary = tmp_path / "tmp"
    temporary.mkdir()
    monkeypatch.setenv("TMPDIR", str(temporary))        # a temporary file anybody made would lie here
    monkeypatch.setattr(tempfile, "tempdir", str(temporary))
    made = Scene(tmp_path, temporary)
    monkeypatch.setenv("PATH", f"{made.stand_in.bin}{os.pathsep}{os.environ.get('PATH', '')}")
    texts.pdftotext_version.cache_clear()               # the version of the stand-in, not of an installed Poppler
    try:
        with source_text.unprotected_for_tests():       # the stand-in is a script that starts processes and
            yield made                                  # writes a report: it does not start isolated
    finally:
        texts.pdftotext_version.cache_clear()
        for pid in made.stand_in.pids():                # whatever a failed guarantee left running
            try:
                os.kill(pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
            try:
                os.waitpid(pid, os.WNOHANG)
            except ChildProcessError:
                pass
        shutil.rmtree(made.root, ignore_errors=True)    # a text of 65 MiB accepted today does not stay on disk


def too_much_output() -> int:
    """More bytes of text than a limit can allow: more than the largest original the store takes
    (``DEFAULT_MAX_BYTES``, which is also the Redaktion's upload limit), and more than the limit itself where
    section 4.10 puts it (``MAX_TEXT_BYTES``; the order names it, not its module, so it is read if it is there
    and not needed if it is not)."""
    return max(DEFAULT_MAX_BYTES, getattr(source_text, "MAX_TEXT_BYTES", 0)) + MIB


def left_behind(pid: int, within: float = 0.0) -> str | None:
    """What is left of process ``pid``: None (ended and waited for), or what it still is. A process of somebody
    else (a descendant of the child) is given ``within`` seconds to be gone."""
    try:
        reaped, _ = os.waitpid(pid, os.WNOHANG)
    except ChildProcessError:
        pass                                             # no child of this process (any more): it was waited for
    else:
        return "still running" if reaped == 0 else "a zombie (ended, but nobody had waited for it)"
    deadline = time.monotonic() + within
    while True:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return None
        except PermissionError:
            pass
        if time.monotonic() >= deadline:
            return "still running"
        time.sleep(0.05)


def files_holding(folders, needle: str) -> list[str]:
    data = needle.encode()
    return sorted(str(p) for folder in folders for p in Path(folder).rglob("*")
                  if p.is_file() and not p.is_symlink() and data in p.read_bytes())


def assert_nothing_kept(scene, sha256: str, message: str) -> None:
    """After a refused extraction: no text version, no text file (finished or begun), nothing the child wrote in
    any file of the store, no temporary file, and the message does not repeat the child's standard error."""
    assert STDERR_MARK not in message and TEXT_MARK not in message, message
    texts_folder = scene.ctx.directory / "wissen" / "texte"
    assert not texts_folder.exists() or sorted(p.name for p in texts_folder.iterdir()) == []
    assert files_holding([scene.root, scene.temporary], TEXT_MARK) == [], "output of the child was kept"
    assert files_holding([scene.root, scene.temporary], STDERR_MARK) == [], "standard error of the child was kept"
    assert sorted(p.name for p in scene.temporary.iterdir()) == [], "a temporary file stays"
    assert scene.knowledge.text_versions_of(sha256) == []


# -- too much output ----------------------------------------------------------------------------------

def test_t8_more_output_than_the_limit_is_refused_and_nothing_of_it_is_kept(scene):
    """The child writes more text than any original may be large. The extraction is an error (fail closed), no
    part of the text is stored, the child is gone, and the message names no content. On ``e65bf29`` standard
    output is unlimited: the text is accepted and stored."""
    sha256 = scene.pdf()
    scene.stand_in.install(text=GOOD_TEXT, stdout_bytes=too_much_output())
    with pytest.raises(KnowledgeError) as refused:
        scene.knowledge.prepare_text(sha256, actor="tester")
    assert left_behind(scene.stand_in.child()["pid"]) is None
    assert_nothing_kept(scene, sha256, str(refused.value))


def test_t8_a_flood_on_standard_error_neither_blocks_the_extraction_nor_is_held_in_memory(scene):
    """The child writes 32 MiB to standard error **before** it reads its input (an original larger than a pipe
    takes), then a good text. The caller has to write the input while it reads both outputs, or the two wait for
    each other; and it keeps at most ``MAX_STDERR_BYTES`` of standard error, the rest is dropped as it comes
    (section 4.10). Measured as the peak of the memory Python holds during the call: less than half the flood.
    On ``e65bf29`` nothing blocks (``communicate``), but all of standard error is held (``capture_output``).

    Whether a flood on standard error alone makes the extraction an error is not laid down by the order ("the
    rest is dropped"); either answer passes here. Whatever the answer, nothing of standard error is kept."""
    flood = max(32 * MIB, 4 * getattr(source_text, "MAX_STDERR_BYTES", 0))
    sha256 = scene.pdf(size=MIB)
    scene.stand_in.install(text=GOOD_TEXT, stderr_bytes=flood)
    outcome = {}

    def extract():
        try:
            outcome.update(scene.attempt(sha256))
        except BaseException as error:  # noqa: BLE001 - reported below
            outcome["error"] = error
    tracing = tracemalloc.is_tracing()
    if not tracing:
        tracemalloc.start()
    tracemalloc.reset_peak()
    before = tracemalloc.get_traced_memory()[0]
    worker = threading.Thread(target=extract, daemon=True)
    worker.start()
    worker.join(BOUND)
    peak = tracemalloc.get_traced_memory()[1] - before
    if not tracing:
        tracemalloc.stop()
    assert not worker.is_alive(), "the extraction and its child wait for each other"
    assert "error" not in outcome, outcome
    child = scene.stand_in.child()
    assert peak < flood // 2, f"{peak // MIB} MiB held while the child wrote {flood // MIB} MiB to standard error"
    assert left_behind(child["pid"]) is None
    assert STDERR_MARK not in outcome.get("refused", "")
    assert files_holding([scene.root, scene.temporary], STDERR_MARK) == []
    assert sorted(p.name for p in scene.temporary.iterdir()) == []


# -- ending the child and what it started ---------------------------------------------------------------

def test_t8_the_child_runs_in_a_process_group_of_its_own(scene):
    """So that the child and whatever it starts can be ended together, without the caller's own group being
    signalled. On ``e65bf29`` the child is in the process group of the process that extracts."""
    sha256 = scene.pdf()
    scene.stand_in.install(text=GOOD_TEXT)
    outcome = scene.attempt(sha256)
    child = scene.stand_in.child()
    assert child["pgid"] != os.getpgrp(), "the child is in the process group of its caller"
    assert child["pgid"] == child["pid"], "the child does not lead a process group of its own"
    assert "version" in outcome, outcome         # a well-behaved child still gives a text version


def test_t8_no_process_the_child_started_survives_an_extraction_that_is_ended(scene):
    """The child starts a process of its own (same process group, none of the caller's pipes, SIGTERM ignored) and
    then writes more than the limit. Ending the extraction ends the whole process group, with SIGKILL where
    SIGTERM is not enough. On ``e65bf29`` nothing is ended: the output is taken, and the child's process lives on
    after the extraction is over."""
    sha256 = scene.pdf()
    scene.stand_in.install(text=GOOD_TEXT, descendant=True, stdout_bytes=too_much_output())
    outcome = scene.attempt(sha256)
    child = scene.stand_in.child()
    descendant = next(n for n in scene.stand_in.notes() if n.get("role") == "descendant")
    assert descendant["pgid"] == child["pgid"]   # (the set-up: it is what ending the group reaches)
    assert left_behind(descendant["pid"], within=2.0) is None, "a process the child started is still running"
    assert left_behind(child["pid"]) is None
    assert "refused" in outcome, "more output than the limit was accepted"
    assert outcome["seconds"] < BOUND
    assert_nothing_kept(scene, sha256, outcome["refused"])


def test_t8_a_child_that_ignores_sigterm_is_killed_and_waited_for(scene):
    """The child writes more than the limit, does not end when asked to (SIGTERM) and stays once its output is no
    longer read. The extraction still ends within a bound: the child is asked first (SIGTERM), then killed
    (SIGKILL) and waited for, so neither a process nor a zombie is left. On ``e65bf29`` the output is taken and
    nobody ends anything."""
    sha256 = scene.pdf()
    scene.stand_in.install(text=GOOD_TEXT, ignore_sigterm=True, stdout_bytes=too_much_output())
    outcome = scene.attempt(sha256)
    child = scene.stand_in.child()
    assert "refused" in outcome, "more output than the limit was accepted"
    assert outcome["seconds"] < BOUND, "the extraction waited for a child that does not end by itself"
    assert left_behind(child["pid"]) is None     # it stays for LIFETIME seconds unless it is killed
    assert scene.stand_in.event("sigterm") is not None, "the child was killed without being asked to end first"
    assert_nothing_kept(scene, sha256, outcome["refused"])


def test_t8_the_child_has_a_cpu_limit(scene):
    """The child sees a finite soft ``RLIMIT_CPU``, set for it and not inherited. On ``e65bf29`` it has the
    caller's, which is unlimited. (That the limit ends a child that burns CPU is tested below, with a limit the test
    lowers.)"""
    own = resource.getrlimit(resource.RLIMIT_CPU)[0]
    if own != resource.RLIM_INFINITY:
        pytest.skip("this process has a CPU limit itself; a limit set for the child cannot be told from it")
    sha256 = scene.pdf()
    scene.stand_in.install(text=GOOD_TEXT)
    outcome = scene.attempt(sha256)
    soft = scene.stand_in.child()["cpu"][0]
    assert soft != resource.RLIM_INFINITY, "the child has no CPU limit"
    assert 0 < soft < 24 * 3600
    assert "version" in outcome, outcome


# -- a child that fails ---------------------------------------------------------------------------------

@pytest.mark.parametrize("ending", [{"exit": 3}, {"die_by": int(signal.SIGXCPU)}, {"die_by": int(signal.SIGKILL)}],
                         ids=["return code 3", "ended by SIGXCPU (what a CPU limit does)", "ended by SIGKILL"])
def test_t8_a_child_that_fails_gives_no_text(scene, ending):
    """A return code other than 0 (also the end by a signal) is an error although the child wrote a usable text
    before: the part it wrote is neither stored nor used, no process and no file is left, and the message does
    not repeat standard error. Holds on ``e65bf29`` already and must keep holding with the new limits."""
    sha256 = scene.pdf()
    scene.stand_in.install(text=GOOD_TEXT, **ending)
    with pytest.raises(KnowledgeError) as refused:
        scene.knowledge.prepare_text(sha256, actor="tester")
    assert scene.stand_in.event("written") == {"event": "written", "unbroken": True}   # it did write its text
    assert left_behind(scene.stand_in.child()["pid"]) is None
    assert_nothing_kept(scene, sha256, str(refused.value))


def test_t8_the_message_names_the_reason_of_a_failed_child(scene):
    """"The message names the reason" (section 4.10): a child that failed is not reported as a PDF without a text
    layer. On ``e65bf29`` both read alike ("the PDF has no usable text layer (scanned?)"), so a crashed
    ``pdftotext`` sends the reader to look for an OCR text."""
    sha256 = scene.pdf()
    scene.stand_in.install(text=GOOD_TEXT, exit=3)
    failed = scene.attempt(sha256)
    scene.stand_in.install(text="\f\f")           # ends with 0 and gives no character of text
    scanned = scene.attempt(sha256)
    assert "refused" in failed and "refused" in scanned, (failed, scanned)
    assert failed["refused"] != scanned["refused"], "a failed child reads as a PDF without a text layer"
    assert STDERR_MARK not in failed["refused"] and STDERR_MARK not in scanned["refused"]


# -- what holds already ---------------------------------------------------------------------------------

def test_t8_the_original_reaches_the_child_on_standard_input_only(scene):
    """C1.0c, kept by section 4.10: the child gets the bytes of the original on standard input, no argument names
    a file, and no temporary file is made. Holds on ``e65bf29`` and must keep holding. (It also shows that the
    stand-in is what the extraction starts.)"""
    sha256 = scene.pdf(size=300_000)
    scene.stand_in.install(text=GOOD_TEXT)
    outcome = scene.attempt(sha256)
    child = scene.stand_in.child()
    assert child["argv"][-2:] == ["-", "-"] and not [a for a in child["argv"] if os.path.exists(a)], child["argv"]
    assert scene.stand_in.event("input") == {"event": "input", "bytes": 300_000, "sha256": sha256}
    assert sorted(p.name for p in scene.temporary.iterdir()) == []
    assert left_behind(child["pid"]) is None
    version = outcome["version"]
    assert (version["tool"], version["tool_version"]) == ("pdftotext", "pdftotext version 0.0.0 (K3a stand-in)")
    assert scene.knowledge.read_text(version["id"]) == GOOD_TEXT
    assert hashlib.sha256(GOOD_TEXT.encode()).hexdigest() == version["sha256"]


# -- limits a test lowers: memory, time, CPU -------------------------------------------------------------
# The limits are module values of ``source_text`` that are read when the child is started. On ``e65bf29`` they
# do not exist (``raising=False``), nothing reads them, and each of these tests fails at its own assertion: the
# child is not ended.

def test_t8_a_child_that_holds_more_memory_than_the_budget_is_noticed_and_ended(scene, monkeypatch):
    """The watch (decision E-B): the child writes a text, then takes memory beyond the budget and stays (itself
    never more than 256 MiB, the safety net of this test). The excess is noticed, the whole process group of the
    child is ended and waited for (also a process the child started that ignores SIGTERM), nothing of the
    unfinished result reaches the caller or is stored, and the message says in plain words that the memory budget
    was exceeded.

    This is an end after the fact. The test asserts **no** hard limit and nothing about how much memory the
    child held before it was ended: no such figure is a bound. On ``e65bf29`` nobody watches: the child stays
    with its memory until its own alarm ends it."""
    monkeypatch.setattr(source_text, "MEMORY_BUDGET_BYTES", 48 * MIB, raising=False)
    sha256 = scene.pdf()
    scene.stand_in.install(text=GOOD_TEXT, descendant=True, hold_mib=256, stay=True)
    outcome = scene.attempt(sha256)
    child = scene.stand_in.child()
    descendant = next(n for n in scene.stand_in.notes() if n.get("role") == "descendant")
    assert outcome["seconds"] < BOUND, "the child held more memory than the budget and nobody ended it"
    assert "refused" in outcome, outcome
    assert "memory budget" in outcome["refused"], outcome["refused"]
    assert scene.stand_in.event("written") == {"event": "written", "unbroken": True}   # a text was there to keep
    assert descendant["pgid"] == child["pgid"]
    assert left_behind(descendant["pid"], within=2.0) is None, "a process the child started is still running"
    assert left_behind(child["pid"]) is None
    assert_nothing_kept(scene, sha256, outcome["refused"])


def unreadable_for_others(monkeypatch, until=None) -> list[int]:
    """From now on the memory of every process but this one cannot be read (``source_text._memory_of`` gives
    None for it, as it does when the system refuses the answer); the check before the child is started (this
    process's own memory) goes on answering. ``until``: called with the process id before each such answer, to
    wait for something first. Returns the list of process ids asked about."""
    real, asked = source_text._memory_of, []

    def memory_of(pid: int):
        if pid == os.getpid():
            return real(pid)
        if until is not None:
            until(pid)
        asked.append(pid)
        return None
    monkeypatch.setattr(source_text, "_memory_of", memory_of)
    return asked


def test_t8_a_watch_that_fails_while_the_child_runs_ends_the_extraction(scene, monkeypatch):
    """The watch fails after the check before the start succeeded: the child runs, and what it holds can no
    longer be read. That is not "no memory held": the child is unwatched, so the extraction is ended, the whole
    process group is ended and waited for, nothing of the text the child wrote reaches the caller or is stored,
    and the message says that the memory could not be read. Red before the correction: an answer of None was
    taken as 0 bytes, and the child stayed unwatched until its own alarm ended it. (The answers fail from the
    moment the child has written its text, so that there is a text to discard.)"""
    def written(pid: int) -> None:
        deadline = time.monotonic() + BOUND
        while scene.stand_in.event("written") is None and time.monotonic() < deadline:
            time.sleep(0.01)
    asked = unreadable_for_others(monkeypatch, until=written)
    sha256 = scene.pdf()
    scene.stand_in.install(text=GOOD_TEXT, descendant=True, stay=True)
    outcome = scene.attempt(sha256)
    child = scene.stand_in.child()
    descendant = next(n for n in scene.stand_in.notes() if n.get("role") == "descendant")
    assert asked and set(asked) == {child["pid"]}, "the watch never asked about the child"
    assert outcome["seconds"] < BOUND, "the child ran on although its memory could not be read"
    assert "refused" in outcome, outcome
    assert "could not be read" in outcome["refused"] and "memory" in outcome["refused"], outcome["refused"]
    assert "memory budget" not in outcome["refused"]          # nobody saw it exceed anything
    assert scene.stand_in.event("written") == {"event": "written", "unbroken": True}   # a text was there to keep
    assert left_behind(descendant["pid"], within=2.0) is None, "a process the child started is still running"
    assert left_behind(child["pid"]) is None
    assert_nothing_kept(scene, sha256, outcome["refused"])


def test_t8_memory_that_cannot_be_read_because_the_child_has_ended_is_no_failure(scene, monkeypatch):
    """The other reason for no answer: the child has ended in the meantime (here every look waits until it has,
    and is then refused). Its text is complete and its return code 0: the extraction succeeds, as it does
    without the watch ever getting an answer."""
    def ended(pid: int) -> None:
        import subprocess
        deadline = time.monotonic() + BOUND
        while time.monotonic() < deadline:
            state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout
            if not state.strip() or state.strip().startswith("Z"):
                return
            time.sleep(0.01)
    asked = unreadable_for_others(monkeypatch, until=ended)
    sha256 = scene.pdf()
    scene.stand_in.install(text=GOOD_TEXT)
    outcome = scene.attempt(sha256)
    assert asked, "the watch never asked about the child"
    assert "version" in outcome, outcome
    assert hashlib.sha256(GOOD_TEXT.encode()).hexdigest() == outcome["version"]["sha256"]


@pytest.mark.skipif(sys.platform != "linux",
                    reason="K3a, Entscheidung E-B: die harte Speichergrenze (RLIMIT_AS) gilt und wird geprüft "
                           "unter Linux; dieses System ist keines (kein Nachweis hier)")
def test_t8_under_linux_the_system_refuses_memory_beyond_the_hard_limit(scene, monkeypatch):
    """Under Linux the child has a hard limit of its address space (``RLIMIT_AS``), and the **system** refuses
    memory beyond it: the child itself meets the refusal (``MemoryError``) below what it wanted; nobody had to
    end it. The budget of the watch is put out of reach here, so that it is the hard limit that is seen. The
    extraction fails, and nothing of the text the child wrote before is kept. (The child never asks for more
    than 384 MiB.) On ``e65bf29`` the child has no such limit and gets all it asks for."""
    monkeypatch.setattr(source_text, "ADDRESS_SPACE_LIMIT_BYTES", 256 * MIB, raising=False)
    monkeypatch.setattr(source_text, "MEMORY_BUDGET_BYTES", 4096 * MIB, raising=False)
    sha256 = scene.pdf()
    scene.stand_in.install(text=GOOD_TEXT, hold_mib=384)
    outcome = scene.attempt(sha256)
    child = scene.stand_in.child()
    memory = scene.stand_in.event("memory")
    assert memory is not None and memory["refused"], f"the system refused the child no memory: {memory}"
    assert memory["held_mib"] < 384
    assert "refused" in outcome, outcome
    assert "memory budget" not in outcome["refused"]          # the watch did not end it: the system refused
    assert left_behind(child["pid"]) is None
    assert_nothing_kept(scene, sha256, outcome["refused"])


def test_t8_a_child_that_runs_out_of_time_is_ended(scene, monkeypatch):
    """A child that does not end and ignores SIGTERM is ended at the time limit: asked first (SIGTERM), then
    killed (SIGKILL) and waited for. The text it wrote before is not kept, and the message names the time
    limit. On ``e65bf29`` the limit is the literal 300 s: the child stays until its own alarm ends it."""
    monkeypatch.setattr(source_text, "TIME_LIMIT_SECONDS", 1.0, raising=False)
    sha256 = scene.pdf()
    scene.stand_in.install(text=GOOD_TEXT, ignore_sigterm=True, stay=True)
    outcome = scene.attempt(sha256)
    child = scene.stand_in.child()
    assert outcome["seconds"] < BOUND, "the child ran past the time limit and nobody ended it"
    assert "refused" in outcome, outcome
    assert "time limit" in outcome["refused"], outcome["refused"]
    assert scene.stand_in.event("sigterm") is not None, "the child was killed without being asked to end first"
    assert left_behind(child["pid"]) is None
    assert_nothing_kept(scene, sha256, outcome["refused"])


def test_t8_a_child_that_burns_cpu_is_ended_by_the_cpu_limit(scene, monkeypatch):
    """A child that uses CPU time without end is ended by the CPU limit the system holds it to (``RLIMIT_CPU``;
    the time limit stays far away here). The text it wrote before is not kept, and the message names the CPU
    limit. On ``e65bf29`` the child has no CPU limit: it burns CPU until its own alarm ends it."""
    if resource.getrlimit(resource.RLIMIT_CPU)[0] != resource.RLIM_INFINITY:
        pytest.skip("this process has a CPU limit itself; a limit set for the child cannot be told from it")
    monkeypatch.setattr(source_text, "CPU_LIMIT_SECONDS", 1, raising=False)
    sha256 = scene.pdf()
    scene.stand_in.install(text=GOOD_TEXT, burn=True)
    outcome = scene.attempt(sha256)
    child = scene.stand_in.child()
    assert outcome["seconds"] < BOUND, "the child burned CPU past the limit and nothing ended it"
    assert child["cpu"][0] == 1
    assert "refused" in outcome, outcome
    assert "CPU" in outcome["refused"], outcome["refused"]
    assert left_behind(child["pid"]) is None
    assert_nothing_kept(scene, sha256, outcome["refused"])
