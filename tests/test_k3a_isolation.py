"""K3a (#198), sub-package Kindprozessschutz: the child process that reads a PDF is started isolated, is never
started without isolation, and its process group is ended before the child is waited for, after a good run too.

What is proven here, and by what:

- **macOS, the profile** (``macos-sandbox``): counter-proofs with a stand-in, each its own test. The stand-in is
  the interpreter of this test run, started through the interface the product starts pdftotext through
  (``source_text._child_command``) with the interpreter in the place of the program: the profile then permits
  this one program, as it permits the resolved pdftotext for the product. The one thing a test adds is the folder
  of the interpreter as readable (``also_readable``), because it lies in the home folder; the product never
  passes it (``test_macos_the_product_starts_pdftotext_under_exactly_this_profile``). Every counter-proof runs
  the same stand-in twice, without isolation (it does the thing) and under the profile (it is refused), so it is
  the profile that is proven and not the stand-in. Test data are harmless: a file made for the test in a new
  folder of the home folder and removed again, a temporary store, a port this test listens on, one ``fork``.
- **The order of ending** (no signal to an id that was given back): the calls are recorded where they are made
  (``os.killpg``, ``os.kill``, ``os.waitpid``, ``Popen.poll``, ``Popen.wait``), in real runs. The way of macOS
  (kernel queue) runs for real on macOS. The way of Linux (``waitid`` with WNOWAIT) runs for real on Linux; **on
  macOS it runs against a double of** ``os.waitid`` (the function is missing there), which shows the order of the
  calls and nothing about Linux.
- **Linux, the filter** (``linux-seccomp``): the tests marked ``LINUX`` run only there and are skipped elsewhere;
  a skipped test proves nothing. What does run everywhere is the filter as a program: its instructions are
  executed here by a small interpreter for the system calls in question, on both architectures. That proves the
  logic of the filter, **not** that a Linux kernel takes it or that pdftotext works under it.

Every child runs within the limits of the product (``_LIMITED``), ends itself after ``LIFETIME`` seconds
whatever happens, and none starts more than one process."""

import errno
import json
import os
from pathlib import Path
import select
import shutil
import signal
import socket
import sqlite3
import struct
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace

import pytest

from open_intelligence.documents import source_text
from open_intelligence.knowledge import texts
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from open_intelligence.redaktion.messages import german
from protection_fixtures import AUTHORITY
from test_k3a_child_process import BOUND, GOOD_TEXT, LIFETIME, left_behind, scene  # noqa: F401 - ``scene``: fixture
from test_k3a_real_poppler import GOOD, pdf, store, text_page  # noqa: F401 - ``store``: fixture
from test_k3a_schema16 import held_at_16  # noqa: F401 - fixture

MACOS = pytest.mark.skipif(sys.platform != "darwin",
                           reason="Kindprozessschutz: das Profil von sandbox-exec gibt es nur unter macOS")
LINUX = pytest.mark.skipif(sys.platform != "linux",
                           reason="Kindprozessschutz: der seccomp-Filter gilt und wird geprüft unter Linux; dieses "
                                  "System ist keines (kein Nachweis hier)")
REAL = pytest.mark.skipif(shutil.which("pdftotext") is None, reason="pdftotext (Poppler) is not installed")
INTERPRETER = os.path.realpath(sys.executable)          # the program itself, not the link of the environment
ITS_FOLDER = os.path.realpath(sys.base_prefix)
CODE = "isolation_unavailable"
SENTENCE = ("Die Textgewinnung wurde nicht gestartet, weil sich pdftotext auf diesem Rechner nicht abgeschottet "
            "starten ließ; ohne diesen Schutz wird kein PDF gelesen. Es wurde kein Text gewonnen. Das liegt an der "
            "Einrichtung des Rechners, nicht an der Datei; bitte die Einrichtung prüfen.")

# The stand-in: does the one thing named by its first argument and says on standard output whether the system
# let it. ``__ACTION__`` is replaced by that thing.
PROBE = r'''
import json, os, signal, socket, sys, threading
signal.alarm(__LIFETIME__)                      # ends this process whatever happens
try:
    __ACTION__
    result = {"done": True}
except OSError as error:
    result = {"done": False, "error": type(error).__name__, "errno": error.errno}
sys.stdout.write(json.dumps(result) + "\n")
sys.stdout.flush()
'''
ACTIONS = {
    "read": "open(sys.argv[1], 'rb').read(1)",
    "list": "os.listdir(sys.argv[1])",
    "write": "open(sys.argv[1], 'w').write('x')",
    "connect": "socket.create_connection(('127.0.0.1', int(sys.argv[1])), 5).close()",
    # exactly one process, which ends at once
    "fork": "pid = os.fork()\n    if pid == 0:\n        os._exit(0)\n    os.waitpid(pid, 0)",
    "spawn": "os.waitpid(os.posix_spawn(sys.argv[1], [sys.argv[1]], {}), 0)",
    # on success this process is the other program from here on: it prints its argument and ends
    "exec": "os.execv(sys.argv[1], [sys.argv[1], 'ein anderes Programm'])",
    "leave": "os.setpgid(0, int(sys.argv[1]))\n    os.setsid()",
    "session": "os.setsid()",
    "thread": "t = threading.Thread(target=lambda: None)\n    t.start()\n    t.join()",
    # Linux: the raw system call clone3 (435 on both architectures) with a size the kernel refuses anyway
    "clone3": "import ctypes\n    libc = ctypes.CDLL(None, use_errno=True)\n"
              "    if libc.syscall(435, 0, 0) == -1:\n        raise OSError(ctypes.get_errno(), 'clone3')",
    "nothing": "pass",
}


def words(action: str, *arguments: str, protected: bool, profile_alone: bool = False) -> list[str]:
    """The words that start the stand-in for ``action`` the way the product starts pdftotext: under the limits,
    and isolated or (``protected`` False) in the mode of the tests without isolation. ``profile_alone``: without
    the limit of processes, the second layer under the profile, so that a refusal is the profile's."""
    code = PROBE.replace("__LIFETIME__", str(LIFETIME)).replace("__ACTION__", ACTIONS[action])
    own = ["-I", "-S", "-c", code, *arguments]
    build = getattr(source_text, "_child_command", None)
    if build is None:
        # The starting point ``da91192`` has no such interface: there the child is started under its limits and
        # nothing else, protected or not. Only so that the tests below fail there at their own assertion.
        return ["/bin/sh", "-c", source_text._LIMITED, "sh", "20", "25", "-", INTERPRETER, *own]
    if protected:
        made = build(INTERPRETER, own, also_readable=(ITS_FOLDER,))[0]
        if profile_alone:
            assert made[:3] == ["/bin/sh", "-c", source_text._LIMITED] and made[7] == "1", made[:8]
            made[7] = "-"
        return made
    with source_text.unprotected_for_tests():
        return build(INTERPRETER, own)[0]


def attempt(action: str, *arguments: str, protected: bool, profile_alone: bool = False) -> dict:
    """Run the stand-in once, as the leader of a process group of its own as the product's child is; what it
    said, with its return code and its output."""
    done = subprocess.run(words(action, *arguments, protected=protected, profile_alone=profile_alone), input=b"",
                          capture_output=True, timeout=60, process_group=0, check=False)
    out = done.stdout.decode("utf-8", errors="replace")
    said = next((json.loads(line) for line in out.splitlines() if line.startswith("{")), {})
    return {**said, "returncode": done.returncode, "out": out}


def refused_only_under_the_profile(action: str, *arguments: str, profile_alone: bool = False) -> None:
    free = attempt(action, *arguments, protected=False)
    assert free.get("done") is True, f"the stand-in could not do it even without isolation: {free}"
    held = attempt(action, *arguments, protected=True, profile_alone=profile_alone)
    assert held.get("done") is False, f"under the profile the stand-in was not refused: {held}"
    assert held["error"] == "PermissionError", held


# -- macOS: what the profile refuses ---------------------------------------------------------------------------------

@pytest.fixture
def in_the_home_folder():
    """A new folder in the home folder with one harmless file, made for this test and removed after it. No file
    that was there before is read."""
    try:
        folder = Path(tempfile.mkdtemp(prefix=".k3a-kindprozessschutz-", dir=Path.home()))
    except OSError:
        pytest.skip("the home folder cannot be written; the counter-proof needs a file of its own there")
    try:
        (folder / "harmlos.txt").write_text("harmlose Testdaten", encoding="utf-8")
        yield folder
    finally:
        shutil.rmtree(folder, ignore_errors=True)


@MACOS
def test_macos_the_stand_in_runs_under_the_profile_at_all():
    """The premise of every counter-proof: under the profile the stand-in starts, reads its input and answers.
    A refusal below is then a refusal of the one thing asked, not a stand-in that never ran."""
    assert attempt("nothing", protected=True) == {"done": True, "returncode": 0, "out": '{"done": true}\n'}
    assert getattr(source_text, "protection_level", lambda: None)() == "macos-sandbox"


@MACOS
def test_macos_no_file_of_the_home_folder_is_read(in_the_home_folder):
    refused_only_under_the_profile("read", str(in_the_home_folder / "harmlos.txt"))
    refused_only_under_the_profile("list", str(in_the_home_folder))


@REAL
@MACOS
def test_macos_no_file_of_a_workspace_is_read(store):  # noqa: F811
    """Another place the child has no business in: a store with a workspace and an original in it. Neither a
    folder of it is listed nor a file of it read, though the user of this process may do both."""
    store.put(GOOD)
    files = sorted(p for p in store.root.rglob("*") if p.is_file() and p.stat().st_size)
    assert files, "the store of the test holds no file"
    refused_only_under_the_profile("read", str(files[0]))
    refused_only_under_the_profile("list", str(store.ctx.directory))
    refused_only_under_the_profile("list", str(store.root))


@MACOS
def test_macos_no_file_is_written_anywhere(tmp_path, in_the_home_folder):
    for number, folder in enumerate((tmp_path, in_the_home_folder, Path(tempfile.gettempdir()))):
        target = folder / f"k3a-kindprozessschutz-{os.getpid()}-{number}.txt"
        try:
            free = attempt("write", str(target), protected=False)
            assert free.get("done") is True and target.read_text() == "x", free
            target.unlink()
            held = attempt("write", str(target), protected=True)
            assert held.get("done") is False and held["error"] == "PermissionError", held
            assert not target.exists(), "under the profile a file was written"
        finally:
            target.unlink(missing_ok=True)


@MACOS
def test_macos_no_network_connection_is_opened():
    """To a port of this machine that this test itself listens on; nothing leaves the machine."""
    with socket.socket() as listening:
        listening.bind(("127.0.0.1", 0))
        listening.listen(2)
        refused_only_under_the_profile("connect", str(listening.getsockname()[1]))


@MACOS
def test_macos_no_new_process_is_started():
    """``fork`` (one process that ends at once) and ``posix_spawn``, which starts a program without ``fork``.
    Shown for the profile alone, without the limit of processes that lies under it (that one is refused with
    another error and has its own test below), and then as the product starts its child, with both."""
    refused_only_under_the_profile("fork", profile_alone=True)
    refused_only_under_the_profile("spawn", "/usr/bin/true", profile_alone=True)
    for action, arguments in (("fork", ()), ("spawn", ("/usr/bin/true",))):
        both = attempt(action, *arguments, protected=True)
        assert both.get("done") is False and both["error"] in ("PermissionError", "BlockingIOError"), both


@MACOS
def test_macos_no_other_program_is_executed():
    """The child may become the one program the profile names, and no other."""
    free = attempt("exec", "/bin/echo", protected=False)
    assert free["returncode"] == 0 and free["out"] == "ein anderes Programm\n", free
    held = attempt("exec", "/bin/echo", protected=True)
    assert held.get("done") is False and held["error"] == "PermissionError", held
    assert "ein anderes Programm" not in held["out"]


@MACOS
def test_macos_the_limit_of_processes_refuses_a_fork_without_the_profile():
    """The second layer, shown without the first: the limit of one process alone (no profile) lets the child
    start, and refuses its ``fork`` with EAGAIN. Without the limit the same ``fork`` succeeds."""
    assert "_child_command" in vars(source_text), "there is no limit of processes at the starting point"
    code = PROBE.replace("__LIFETIME__", str(LIFETIME)).replace("__ACTION__", ACTIONS["fork"])
    results = {}
    for processes in ("-", "1"):
        done = subprocess.run(["/bin/sh", "-c", source_text._LIMITED, "sh", "20", "25", "-", processes, INTERPRETER,
                               "-I", "-S", "-c", code], input=b"", capture_output=True, timeout=60, check=False)
        results[processes] = (done.returncode, json.loads(done.stdout))
    assert results["-"] == (0, {"done": True}), results
    assert results["1"] == (0, {"done": False, "error": "BlockingIOError", "errno": errno.EAGAIN}), results
    with source_text.unprotected_for_tests():
        assert source_text._isolation(INTERPRETER)[2] == "-"       # stand-ins of the tests start processes
    assert source_text._isolation(INTERPRETER)[2] == "1"


@MACOS
def test_macos_the_profile_does_not_keep_the_child_from_leaving_its_group_which_is_a_known_gap():
    """**Not a protection, a gap that is written down.** The order asks that leaving the process group fails
    under the profile. It does not: ``sandbox-exec`` refuses neither ``setpgid`` (into the group of this test,
    same session) nor the ``setsid`` that is possible after it; the profile language has no rule for them. If a
    later macOS refuses them, this test fails, and the documentation is to be corrected.

    What makes the gap harmless is tested next: the child cannot start a process, so nothing but itself can leave,
    and it is ended by its process id."""
    free = attempt("leave", str(os.getpgrp()), protected=False)
    held = attempt("leave", str(os.getpgrp()), protected=True)
    assert free.get("done") is True and held.get("done") is True, (free, held)
    # A leader of a group cannot make a session, protected or not: that is the system's rule, not the profile's.
    assert attempt("session", protected=True)["error"] == "PermissionError"
    assert attempt("session", protected=False)["error"] == "PermissionError"


@MACOS
def test_macos_a_child_that_left_its_group_is_still_ended_by_its_process_id():
    assert "_EXIT_WATCH" in vars(source_text), "the starting point ends a child another way"
    code = ("import os, signal, sys, time\n"
            f"signal.alarm({LIFETIME})\n"
            "signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
            "os.setpgid(0, int(sys.argv[1]))\n"
            "sys.stdout.write('gegangen %d\\n' % os.getpgrp())\nsys.stdout.flush()\n"
            "while True:\n    time.sleep(1)\n")
    command = source_text._child_command(INTERPRETER, ["-I", "-S", "-c", code, str(os.getpgrp())],
                                         also_readable=(ITS_FOLDER,))[0]
    child = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, process_group=0)
    try:
        assert child.stdout.readline().decode().strip() == f"gegangen {os.getpgrp()}"    # it is in our group now
        ended = source_text._EXIT_WATCH(child.pid)
        try:
            began = time.monotonic()
            source_text._end(child, ended, 0.2)
        finally:
            ended.close()
        assert child.returncode == -signal.SIGKILL and time.monotonic() - began < BOUND
        assert left_behind(child.pid) is None
    finally:
        child.stdout.close()
        if child.returncode is None:
            child.kill()
            child.wait()


# -- macOS: the product itself ---------------------------------------------------------------------------------------

class Starts:
    """Every start of a process through ``subprocess.Popen`` while this is in place: the words and the child."""

    def __init__(self, monkeypatch):
        self.made = []
        real = subprocess.Popen

        def start(args, **options):
            child = real(args, **options)
            self.made.append(SimpleNamespace(words=list(args), child=child, pid=child.pid))
            return child
        monkeypatch.setattr(source_text.subprocess, "Popen", start)


@MACOS
@REAL
def test_macos_the_product_starts_pdftotext_under_exactly_this_profile(monkeypatch):
    """The profile the product hands to ``sandbox-exec``, word for word: one program may be executed (the file
    pdftotext resolves to), files are read in two folders of Homebrew and nowhere else, nothing is written, no
    network, no process. No folder of a test is in it (``also_readable`` is not passed by the product). And under
    it the real program gives the text it gives unprotected."""
    assert "_sandbox_profile" in vars(source_text), "at the starting point pdftotext is started without a profile"
    program = shutil.which("pdftotext")
    resolved = os.path.realpath(program)
    expected = ("(version 1)\n(deny default)\n(deny process-fork)\n(deny network*)\n(deny file-write*)\n"
                f'(allow process-exec (literal "{resolved}"))\n'
                '(allow file-read-data (literal "/"))\n'
                f'(allow file-read* (literal "{program}") (literal "{resolved}") (subpath "/opt/homebrew/Cellar") '
                '(subpath "/opt/homebrew/opt"))\n')
    unprotected = subprocess.run([program, "-enc", "UTF-8", "-", "-"], input=GOOD, capture_output=True, timeout=60)
    starts = Starts(monkeypatch)
    text = source_text._pdf_text("abc", GOOD)
    [start] = starts.made
    assert start.words[:3] == ["/bin/sh", "-c", source_text._LIMITED]
    assert start.words[-8:] == ["/usr/bin/sandbox-exec", "-p", expected, program, "-enc", "UTF-8", "-", "-"]
    assert start.words[7] == "1"                                # the limit of processes, the second layer
    assert bytes(text) == unprotected.stdout and b"Seite 3, Zeile 11" in text
    assert source_text.protection_level() == "macos-sandbox"
    assert str(Path.home()) not in expected and tempfile.gettempdir() not in expected


@MACOS
def test_macos_a_path_is_written_into_the_profile_as_a_string_and_not_as_profile():
    assert "_quoted" in vars(source_text), "at the starting point there is no profile"
    assert source_text._quoted('/a "b"\\c') == '"/a \\"b\\"\\\\c"'
    for path in ("", "/a\nb", "/a\x00b", "/a\x7fb"):
        with pytest.raises(source_text._NoIsolation):
            source_text._quoted(path)
    profile = source_text._sandbox_profile('/tmp/x") (allow default) ("')
    assert "(allow default)" not in profile.replace('\\") (allow default) (\\"', "")


# -- without isolation nothing is read -------------------------------------------------------------------------------

def unavailable(monkeypatch, tmp_path, how: str) -> None:
    """Make the isolation unavailable in one of the ways it can be."""
    if how == "no sandbox-exec":
        monkeypatch.setattr(source_text, "_SANDBOX_EXEC", str(tmp_path / "gibt-es-nicht"), raising=False)
    elif how == "sandbox-exec is gone when the child starts":
        # there at the look before the start, gone at the start: the shell cannot become it
        real_isfile = os.path.isfile
        monkeypatch.setattr(source_text, "_SANDBOX_EXEC", str(tmp_path / "gibt-es-nicht"), raising=False)
        monkeypatch.setattr(source_text.os.path, "isfile",
                            lambda path: path == str(tmp_path / "gibt-es-nicht") or real_isfile(path))
        monkeypatch.setattr(source_text.os, "access", lambda path, mode, _real=os.access:
                            path == str(tmp_path / "gibt-es-nicht") or _real(path, mode))
    elif how == "the profile is not taken":
        monkeypatch.setattr(source_text, "_sandbox_profile",
                            lambda program, also_readable=(): "(version 1)(kein Profil", raising=False)
    elif how == "a path that cannot be written into a profile":
        folder = tmp_path / "mit\nZeilenende"
        folder.mkdir()
        shutil.copy(shutil.which("pdftotext"), folder / "pdftotext")
        monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{os.environ['PATH']}")
    elif how == "another system":
        monkeypatch.setattr(source_text.sys, "platform", "sunos5")
    elif how == "Linux on another architecture":
        monkeypatch.setattr(source_text.sys, "platform", "linux")
        monkeypatch.setattr(source_text, "_machine", lambda: "riscv64", raising=False)
    else:
        raise AssertionError(how)


WAYS = ["no sandbox-exec", "sandbox-exec is gone when the child starts", "the profile is not taken",
        "a path that cannot be written into a profile", "another system", "Linux on another architecture"]
STARTED = {"sandbox-exec is gone when the child starts", "the profile is not taken"}   # refused by the start itself
ONLY_MACOS = {"no sandbox-exec", "sandbox-exec is gone when the child starts", "the profile is not taken",
              "a path that cannot be written into a profile"}


@REAL
@pytest.mark.parametrize("how", WAYS)
def test_without_isolation_no_text_is_gained_and_nothing_runs_unprotected(monkeypatch, tmp_path, how):
    """Each way the isolation can be missing: the extraction is refused with the one code, an intact PDF gives no
    text, and pdftotext did not run unprotected in its place (where a child was started at all, it ended with the
    return code of the failed isolation and wrote no text). At the starting point the same PDF is simply read."""
    if how in ONLY_MACOS and sys.platform != "darwin":
        pytest.skip("this way of being without isolation exists under macOS only")
    unavailable(monkeypatch, tmp_path, how)
    starts = Starts(monkeypatch)
    with pytest.raises(source_text.OriginalError) as refused:
        source_text._pdf_text("abc", GOOD)
    assert getattr(refused.value, "code", None) == CODE and refused.value.number is None
    assert str(refused.value) == ("abc: pdftotext was not started: the child process could not be isolated on this "
                                  "system; nothing of its text is used")
    assert len(starts.made) == (1 if how in STARTED else 0), [s.words for s in starts.made]
    for start in starts.made:
        assert start.child.returncode in (65, 126, 127), start.child.returncode
    assert source_text.protection_level() is None or how in STARTED


@REAL
@MACOS
def test_the_refusal_reads_in_german_is_kept_as_its_code_and_names_no_path(store, monkeypatch, tmp_path):  # noqa: F811
    """Through the knowledge store, as a person meets it: the German sentence of the Redaktion and the command
    line, the reason kept as the code alone, no text version; and neither the message nor the row holds a path,
    the profile or anything a program wrote."""
    unavailable(monkeypatch, tmp_path, "the profile is not taken")
    original = store.put(GOOD)
    with pytest.raises(KnowledgeError) as refused:
        store.knowledge.prepare_text(original.sha256, actor="jutta")
    english = str(refused.value)
    assert german(english) == f"Original {original.sha256[:12]}: {SENTENCE}"
    assert store.knowledge.text_versions_of(original.sha256) == []
    db = sqlite3.connect(store.knowledge.path)
    try:
        db.row_factory = sqlite3.Row
        [row] = [dict(r) for r in db.execute("SELECT * FROM text_failures")]
    finally:
        db.close()
    assert (row["code"], row["number"], row["tool"]) == (CODE, None, "pdftotext")
    assert texts.failure_note(row) == SENTENCE
    for said in (english, german(english), json.dumps(row, ensure_ascii=False)):
        for forbidden in ("/usr", "/opt", "/private", "/Users", "sandbox", "kein Profil", "version 1", str(tmp_path)):
            assert forbidden not in said.replace("pdftotext version", ""), (forbidden, said)


def test_the_code_has_its_sentence_and_an_unknown_code_keeps_the_general_one():
    assert texts.FAILURES.get(CODE) == SENTENCE
    assert texts.failure_note({"code": CODE, "number": None}) == SENTENCE
    assert texts.failure_note({"code": "a_code_of_a_later_version"}) == texts.FAILURE_UNKNOWN
    failed = getattr(source_text, "ExtractionFailed")("x", CODE)
    assert texts.failure_of(failed) == (CODE, None)


@REAL
@pytest.mark.usefixtures("held_at_16")       # about the step to 16 alone; the step to 17 does not run (#204)
def test_a_database_with_the_set_of_codes_before_this_package_takes_the_new_code_once_it_is_opened(store):  # noqa: F811
    """The set of codes is a CHECK of the table ``text_failures``. A knowledge database that reached version 16
    with the set of ``da91192`` (without this code) gets today's table when its workspace is opened for writing,
    with the rows it held; the schema version stays 16."""
    from open_intelligence.knowledge import store as knowledge_store
    assert knowledge_store.SCHEMA_VERSION == 16
    original = store.put(b"%PDF-1.7\n" + b"kein PDF, nur Text. " * 50)
    with pytest.raises(KnowledgeError):
        store.knowledge.prepare_text(original.sha256, actor="jutta")
    path = store.knowledge.path
    insert = ("INSERT INTO text_failures (original_sha256, pointer, representation, code, number, tool, "
              f"tool_version, at, actor) VALUES ('{'ab' * 32}', '', '{source_text.PDF_TEXT}', '{CODE}', NULL, "
              "'pdftotext', 'pdftotext version 26.11.0', '2026-12-06T10:00:00+00:00', 'jutta')")
    db = sqlite3.connect(path)
    try:
        today = db.execute("SELECT sql FROM sqlite_master WHERE name = 'text_failures'").fetchone()[0]
        assert f"'{CODE}', " in today, "the table of failed extractions does not know the code"
        triggers = [r[0] for r in db.execute("SELECT sql FROM sqlite_master WHERE type = 'trigger' AND "
                                             "(tbl_name = 'text_failures' OR sql LIKE '%text_failures%')")]
        with db:
            db.execute("CREATE TABLE beiseite AS SELECT * FROM text_failures")
            db.execute("DROP TABLE text_failures")
            db.execute(today.replace(f"'{CODE}', ", ""))
            db.execute("INSERT INTO text_failures SELECT * FROM beiseite")
            db.execute("DROP TABLE beiseite")
            for trigger in triggers:
                if db.execute("SELECT 1 FROM sqlite_master WHERE sql = ?", (trigger,)).fetchone() is None:
                    db.execute(trigger)
        with pytest.raises(sqlite3.IntegrityError):              # the premise: the earlier table refuses the code
            db.execute(insert)
        db.rollback()
        before = db.execute("SELECT * FROM text_failures").fetchall()
    finally:
        db.close()
    assert len(before) == 1
    again = KnowledgeStore(store.ctx, AUTHORITY)
    with again._db() as db:
        db.execute(insert)
    db = sqlite3.connect(path)
    try:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 16
        assert db.execute("SELECT sql FROM sqlite_master WHERE name = 'text_failures'").fetchone()[0] == today
        rows = db.execute("SELECT * FROM text_failures ORDER BY id").fetchall()
    finally:
        db.close()
    assert rows[:1] == before and [r[4] for r in rows] == ["pdf_not_opened", CODE]


# -- the mode of the tests without isolation ------------------------------------------------------------------------

def test_the_mode_without_isolation_is_reached_from_a_test_only(monkeypatch):
    """No environment variable switches the isolation off (the module reads none), and the switch itself refuses
    outside a run of pytest. Inside it the level says what it is, in every thread."""
    assert "unprotected_for_tests" in vars(source_text), "there is no isolation at the starting point"
    code = Path(source_text.__file__).read_text(encoding="utf-8")
    assert "getenv" not in code and "os.environ[" not in code and "os.environ." not in code
    assert code.count("os.environ") == code.count("os.environb") == 1      # the launcher hands its own on
    expected = {"darwin": "macos-sandbox", "linux": "linux-seccomp"}.get(sys.platform)
    for name in ("OPEN_INTELLIGENCE_NO_ISOLATION", "OI_UNPROTECTED", "K3A_TEST_MODE", "PYTEST_CURRENT_TEST"):
        monkeypatch.setenv(name, "1")
    assert source_text.protection_level() == expected
    seen = []
    with source_text.unprotected_for_tests():
        assert source_text.protection_level() == "none-test-mode"
        with source_text.unprotected_for_tests():
            worker = threading.Thread(target=lambda: seen.append(source_text.protection_level()))
            worker.start()
            worker.join()
        assert source_text.protection_level() == "none-test-mode"
    assert seen == ["none-test-mode"] and source_text.protection_level() == expected
    monkeypatch.delitem(sys.modules, "pytest")
    with pytest.raises(RuntimeError, match="in tests only"):
        with source_text.unprotected_for_tests():
            raise AssertionError("the isolation was switched off outside a test run")
    assert source_text.protection_level() == expected


# -- the order of ending: the group first, then the wait ------------------------------------------------------------

class Ended:
    """Tells, without waiting for a process, whether it has ended (a kernel queue of its own): what the double
    of ``os.waitid`` answers with on macOS."""

    def __init__(self):
        self.queues = {}

    def has(self, pid: int) -> bool:
        if pid not in self.queues:
            queue = select.kqueue()
            watch = select.kevent(pid, select.KQ_FILTER_PROC, select.KQ_EV_ADD, select.KQ_NOTE_EXIT)
            self.queues[pid] = [queue, bool(queue.control([watch], 1, 0))]
        entry = self.queues[pid]
        entry[1] = entry[1] or bool(entry[0].control(None, 1, 0))
        return entry[1]

    def close(self):
        for queue, _ in self.queues.values():
            queue.close()


class Order:
    """Records, in the order they are made, the calls that signal a process or a group and the calls that wait
    for a process (or may), and for each signal whether its target still held its process id."""

    def __init__(self, monkeypatch, way: str):
        self.log = []
        for name in ("poll", "wait"):                       # of the class, before ``Starts`` puts a function there
            def method(child, *args, _name=name, _real=getattr(subprocess.Popen, name), **options):
                self.log.append((_name, child.pid, None, None))
                return _real(child, *args, **options)
            monkeypatch.setattr(subprocess.Popen, name, method)
        self.starts = Starts(monkeypatch)
        real = {name: getattr(os, name) for name in ("killpg", "kill", "waitpid")}

        def holds(pid: int) -> bool:
            try:
                real["kill"](pid, 0)         # answers for a process that runs or has ended and is not waited for
            except ProcessLookupError:
                return False
            except PermissionError:
                pass
            return True

        def killpg(pid, number):
            self.log.append(("killpg", pid, int(number), holds(pid)))
            return real["killpg"](pid, number)

        def kill(pid, number):
            self.log.append(("kill", pid, int(number), holds(pid)))
            return real["kill"](pid, number)

        def waitpid(pid, options):
            self.log.append(("waitpid", pid, options, None))
            return real["waitpid"](pid, options)
        for name, double in (("killpg", killpg), ("kill", kill), ("waitpid", waitpid)):
            monkeypatch.setattr(os, name, double)
        self.ended = None
        if way == "waitid":
            assert "_WaitidExit" in vars(source_text), "at the starting point nothing looks without waiting"
            monkeypatch.setattr(source_text, "_EXIT_WATCH", source_text._WaitidExit)
            if hasattr(os, "waitid"):                       # Linux: the real call, recorded
                real_waitid = os.waitid

                def waitid(kind, pid, options):
                    self.log.append(("waitid", pid, options, None))
                    return real_waitid(kind, pid, options)
            else:                                           # macOS: a double; the order is shown, Linux is not
                self.ended = Ended()

                def waitid(kind, pid, options):
                    assert kind == os.P_PID
                    self.log.append(("waitid", pid, options, None))
                    return SimpleNamespace(si_pid=pid) if self.ended.has(pid) else None
            monkeypatch.setattr(os, "waitid", waitid, raising=False)
        else:
            assert sys.platform == "darwin"

    def close(self):
        if self.ended is not None:
            self.ended.close()

    def check(self, *, asked_first: bool) -> None:
        """The one rule: every signal comes before the first call that waits for the child or could, every
        signal met a process id that was still held, and the group was killed. ``asked_first``: SIGTERM came
        before SIGKILL."""
        [start] = self.starts.made
        mine = [entry for entry in self.log if entry[1] == start.pid]
        signals = [i for i, entry in enumerate(mine) if entry[0] in ("kill", "killpg")]
        waits = [i for i, entry in enumerate(mine) if entry[0] in ("waitpid", "poll", "wait")]
        assert waits, "nobody waited for the child"
        assert ("killpg", start.pid, int(signal.SIGKILL), True) in mine, f"the group was not ended: {mine}"
        assert max(signals) < min(waits), f"a signal after (or a wait before) the child was waited for: {mine}"
        assert all(mine[i][3] for i in signals), f"a signal went to an id that was no longer held: {mine}"
        sent = [(mine[i][0], mine[i][2]) for i in signals]
        if asked_first:
            assert sent[0] == ("killpg", int(signal.SIGTERM)), sent
        else:
            assert int(signal.SIGTERM) not in [number for _, number in sent], sent
        for entry in mine:
            if entry[0] == "waitid":
                assert entry[2] & os.WNOWAIT and entry[2] & os.WEXITED, "a look that waits for the child"
        assert left_behind(start.pid) is None


def way_names():
    return [pytest.param("kqueue", marks=MACOS, id="macOS: kernel queue, real"),
            pytest.param("waitid", id="Linux: waitid with WNOWAIT (on macOS against a double of os.waitid)")]


@pytest.fixture(params=way_names())
def order(request, monkeypatch):
    made = Order(monkeypatch, request.param)
    try:
        yield made
    finally:
        made.close()


@REAL
def test_order_after_a_good_run_of_the_real_pdftotext_the_group_is_ended_before_the_child_is_waited_for(order):
    """At the starting point nothing is signalled after a good run, and ``poll`` waits for the child first."""
    text = source_text._pdf_text("abc", GOOD)
    assert b"Seite 1, Zeile 0" in text
    order.check(asked_first=False)


@REAL
def test_order_after_a_failed_run_of_the_real_pdftotext(order):
    """Return code 1. At the starting point ``poll`` has waited for the child before its group is signalled:
    the signal goes to an id that was given back."""
    with pytest.raises(source_text.OriginalError, match="return code 1"):
        source_text._pdf_text("abc", GOOD[:len(GOOD) // 2])
    order.check(asked_first=False)


def test_order_when_a_limit_ends_a_child_that_ignores_sigterm(order, scene, monkeypatch):  # noqa: F811
    """The child runs past the time limit and ignores SIGTERM: asked first, then killed, then waited for."""
    monkeypatch.setattr(source_text, "TIME_LIMIT_SECONDS", 1.0)
    monkeypatch.setattr(source_text, "TERM_GRACE_SECONDS", 0.5)
    scene.stand_in.install(text=GOOD_TEXT, ignore_sigterm=True, stay=True)
    with pytest.raises(source_text.OriginalError, match="time limit"):
        source_text._pdf_text("abc", b"%PDF-1.7 x")
    assert scene.stand_in.event("sigterm") is not None
    order.check(asked_first=True)


def test_order_after_a_good_run_whose_child_left_a_process_behind(order, scene):  # noqa: F811
    """Only possible without isolation (the stand-in starts a process of its group that holds none of the pipes
    and ignores SIGTERM, writes its text and ends with 0). The text is returned, and before that the group is
    ended: the process is gone. At the starting point it lives on until its own alarm ends it."""
    scene.stand_in.install(text=GOOD_TEXT, descendant=True)
    began = time.monotonic()
    text = source_text._pdf_text("abc", b"%PDF-1.7 x")
    assert text.decode() == GOOD_TEXT and time.monotonic() - began < BOUND
    descendant = next(n for n in scene.stand_in.notes() if n.get("role") == "descendant")
    assert descendant["pgid"] == scene.stand_in.child()["pgid"]
    assert left_behind(descendant["pid"], within=2.0) is None, "a process the child started outlived a good run"
    order.check(asked_first=False)


def test_a_good_run_through_the_knowledge_store_leaves_no_process_of_the_child(scene):  # noqa: F811
    sha256 = scene.pdf()
    scene.stand_in.install(text=GOOD_TEXT, descendant=True)
    outcome = scene.attempt(sha256)
    descendant = next(n for n in scene.stand_in.notes() if n.get("role") == "descendant")
    assert "version" in outcome and scene.knowledge.read_text(outcome["version"]["id"]) == GOOD_TEXT
    assert left_behind(descendant["pid"], within=2.0) is None, "a process the child started outlived a good run"
    assert left_behind(scene.stand_in.child()["pid"]) is None


def test_output_a_started_process_still_holds_is_refused_as_before_and_the_process_is_ended(scene, monkeypatch):  # noqa: F811
    """Kept from before: the child ends with 0 while a process it started holds its output open. That the output
    did not end is judged **before** the group is ended (afterwards it always ends), so the text is refused and
    not taken as whole; the process is gone afterwards."""
    monkeypatch.setattr(source_text, "TERM_GRACE_SECONDS", 0.5)
    report = scene.stand_in.report
    script = scene.stand_in.script
    script.write_text(
        "import json, os, signal, sys, time\n"
        f"signal.alarm({LIFETIME})\n"
        "sys.stdin.buffer.read()\n"
        "pid = os.fork()\n"                               # one process: it keeps standard output and stays
        "if pid == 0:\n"
        "    signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
        f"    open({str(report)!r}, 'a').write(json.dumps({{'role': 'descendant', 'pid': os.getpid()}}) + '\\n')\n"
        "    while True:\n        time.sleep(1)\n"
        f"while 'descendant' not in open({str(report)!r}).read():\n    time.sleep(0.01)\n"
        f"os.write(1, {GOOD_TEXT!r}.encode())\n"
        "os._exit(0)\n", encoding="utf-8")
    report.write_text("", encoding="utf-8")
    program = scene.stand_in.bin / "pdftotext"
    program.write_text(f'#!/bin/sh\nexec "{sys.executable}" -S "{script}" "$@"\n', encoding="utf-8")
    program.chmod(0o700)
    with pytest.raises(source_text.OriginalError) as refused:
        source_text._pdf_text("abc", b"%PDF-1.7 x")
    assert getattr(refused.value, "code", None) == "output_held", str(refused.value)
    [descendant] = scene.stand_in.notes()
    assert left_behind(descendant["pid"], within=2.0) is None


def test_the_look_of_linux_asks_without_waiting_and_remembers(monkeypatch):
    """``_WaitidExit`` alone, against a double: it asks with WEXITED, WNOWAIT and WNOHANG for the one process,
    waits no longer than it is told, and does not ask again once the end was seen. (The double says nothing
    about Linux.)"""
    watch = getattr(source_text, "_WaitidExit", None)
    assert watch is not None, "at the starting point nothing looks without waiting"
    asked, answers = [], [None, None, SimpleNamespace(si_pid=4711)]

    def waitid(kind, pid, options):
        asked.append((kind, pid, options))
        return answers.pop(0) if answers else SimpleNamespace(si_pid=pid)
    monkeypatch.setattr(os, "waitid", waitid, raising=False)
    look = watch(4711)
    assert look.seen(0) is False and len(asked) == 1
    began = time.monotonic()
    assert look.seen(5) is True and time.monotonic() - began < 2 and len(asked) == 3
    assert look.seen(0) is True and len(asked) == 3
    assert set(asked) == {(os.P_PID, 4711, os.WEXITED | os.WNOWAIT | os.WNOHANG)}


# -- Linux: the filter as a program (runs everywhere; proves its logic, not a kernel) -------------------------------

ALLOW, KILL, EPERM, ENOSYS = 0x7FFF0000, 0x80000000, 0x00050000 | 1, 0x00050000 | 38
# From the headers of Linux (asm/unistd_64.h, asm-generic/unistd.h, linux/audit.h), written down a second time.
NUMBERS = {"x86_64": (0xC000003E, {"read": 0, "write": 1, "mmap": 9, "clone": 56, "fork": 57, "vfork": 58,
                                   "execve": 59, "exit_group": 231, "openat": 257, "setpgid": 109, "setsid": 112,
                                   "execveat": 322, "clone3": 435, "socket": 41}),
           "aarch64": (0xC00000B7, {"read": 63, "write": 64, "mmap": 222, "clone": 220, "execve": 221,
                                    "exit_group": 94, "openat": 56, "setpgid": 154, "setsid": 157, "execveat": 281,
                                    "clone3": 435, "socket": 198})}
POINTERS = (0x7F12_3456_7890, 0x7F12_3456_9000, 0x5555_0000_1000)


def launcher() -> dict:
    code = getattr(source_text, "_SECCOMP_LAUNCHER", None)
    assert code is not None, "there is no filter at the starting point"
    names = {"__name__": "k3a_launcher"}
    exec(compile(code, "launcher", "exec"), names)      # its definitions only: nothing runs under this name
    return names


def decide(code: bytes, number: int, architecture: int, arguments=(0, 0, 0, 0, 0, 0)) -> int:
    """What the filter answers for one system call: its instructions executed as the kernel would (the five
    instructions the filter uses; any other is an error of the test)."""
    data = struct.pack("<iIQ6Q", number, architecture, 0, *arguments)
    program = [struct.unpack("=HBBI", code[i:i + 8]) for i in range(0, len(code), 8)]
    at, held = 0, 0
    for _ in range(len(program)):
        operation, yes, no, value = program[at]
        if operation == 0x06:
            return value
        if operation == 0x20:
            held, at = struct.unpack_from("<I", data, value)[0], at + 1
        else:
            met = {0x15: held == value, 0x45: bool(held & value), 0x35: held >= value}[operation]
            at += 1 + (yes if met else no)
        assert at < len(program), "the filter runs past its end"
    raise AssertionError("the filter does not end")


@pytest.mark.parametrize("machine", ["x86_64", "aarch64"])
def test_filter_decides_each_system_call_as_documented(machine):
    names = launcher()
    architecture, number = NUMBERS[machine]
    assert names["ARCH"][machine][0] == architecture
    assert names["ARCH"][machine][1] == {name: n for name, n in number.items() if name in names["ARCH"][machine][1]}
    assert set(names["ARCH"][machine][1]) == set(number) - {"read", "write", "mmap", "exit_group", "openat", "socket"}
    code = names["filter_of"](machine, *POINTERS)
    assert len(code) % 8 == 0 and len(code) // 8 < 100

    def answer(name, *arguments):
        return decide(code, number[name], architecture, (*arguments, *[0] * (6 - len(arguments))))
    # a new process, whichever way: refused; clone3 so that the C library falls back to clone
    assert answer("clone", 0x11) == EPERM                        # what fork is made of (SIGCHLD)
    assert answer("clone", 0x4111) == EPERM                      # what vfork is made of
    assert answer("clone3") == ENOSYS
    for name in ("fork", "vfork"):
        if name in number:
            assert answer(name) == EPERM
    assert answer("clone", 0x3D0F00) == ALLOW                    # a thread of the same process
    # another program: only the launcher's own call, known by all three addresses in full
    assert answer("execve", *POINTERS) == ALLOW
    for position in range(3):
        for bit in (0, 31, 32, 46):
            changed = list(POINTERS)
            changed[position] ^= 1 << bit
            assert answer("execve", *changed) == EPERM, (position, bit)
    assert answer("execve") == EPERM and answer("execveat") == EPERM
    # leaving the process group
    assert answer("setsid") == EPERM and answer("setpgid") == EPERM
    # everything else is allowed: this is no isolation of files or of the network
    for name in ("read", "write", "mmap", "openat", "exit_group", "socket"):
        assert answer(name) == ALLOW
    # another architecture, and the x32 numbers: killed before any number is looked at
    other = NUMBERS["aarch64" if machine == "x86_64" else "x86_64"][0]
    assert decide(code, number["read"], other) == KILL
    assert decide(code, number["read"], 0x40000003) == KILL      # i386
    assert decide(code, number["read"] | 0x40000000, architecture) == KILL
    assert decide(code, number["clone"] | 0x40000000, architecture) == KILL


def test_filter_a_machine_that_is_not_in_the_table_gets_no_filter_and_the_program_is_not_started():
    """In the launcher itself: no table, no filter (KeyError). And run for real, on a machine it does not know
    (this one, unless it is Linux on one of the two architectures): it ends with its own return code and the
    program is not started."""
    names = launcher()
    for machine in ("riscv64", "arm64", "i686", "armv7l", "s390x", ""):
        with pytest.raises(KeyError):
            names["filter_of"](machine, *POINTERS)
    assert source_text._SECCOMP_MACHINES == tuple(names["ARCH"]) == ("x86_64", "aarch64")
    if sys.platform == "linux" and os.uname().machine in names["ARCH"]:
        return
    done = subprocess.run([sys.executable, "-I", "-S", "-c", source_text._SECCOMP_LAUNCHER, "/bin/echo", "gestartet"],
                          capture_output=True, timeout=60, check=False)
    assert (done.returncode, done.stdout) == (124, b"") and source_text._NOT_ISOLATED == 124


# -- Linux: the filter in a kernel (these run under Linux only) ------------------------------------------------------

@LINUX
def test_linux_the_stand_in_runs_under_the_filter_at_all():
    assert attempt("nothing", protected=True) == {"done": True, "returncode": 0, "out": '{"done": true}\n'}
    assert attempt("thread", protected=True).get("done") is True          # a thread is no new process
    assert source_text.protection_level() == "linux-seccomp"


@LINUX
@pytest.mark.parametrize("action, arguments, number", [("fork", (), errno.EPERM), ("exec", ("/bin/echo",), errno.EPERM),
                                                       ("session", (), errno.EPERM), ("clone3", (), errno.ENOSYS)],
                         ids=["fork", "exec of another program", "setsid", "clone3"])
def test_linux_the_filter_stops(action, arguments, number):
    """A stand-in that forks once, becomes another program, leaves its session or calls ``clone3`` is refused
    under the filter, with the error the filter answers with. ``fork`` and the other program succeed without it."""
    if action in ("fork", "exec"):
        free = attempt(action, *arguments, protected=False)
        assert free.get("done") is True or free["out"] == "ein anderes Programm\n", free
    held = attempt(action, *arguments, protected=True)
    assert held.get("done") is False and held["errno"] == number, held
    assert "ein anderes Programm" not in held["out"]


@LINUX
@REAL
def test_linux_the_real_pdftotext_reads_a_pdf_under_the_filter(monkeypatch):
    program = shutil.which("pdftotext")
    unprotected = subprocess.run([program, "-enc", "UTF-8", "-", "-"], input=GOOD, capture_output=True, timeout=60)
    starts = Starts(monkeypatch)
    text = source_text._pdf_text("abc", GOOD)
    [start] = starts.made
    assert start.words[-10:-5] == [sys.executable, "-I", "-S", "-c", source_text._SECCOMP_LAUNCHER]
    assert start.words[-5:] == [program, "-enc", "UTF-8", "-", "-"]
    assert bytes(text) == unprotected.stdout and b"Seite 3, Zeile 11" in text
    with pytest.raises(source_text.ExtractionFailed) as refused:
        source_text._pdf_text("abc", GOOD[:len(GOOD) // 2])
    assert refused.value.code == "pdf_not_opened"                 # its own return code still arrives


@LINUX
def test_linux_a_program_that_cannot_be_started_under_the_filter_is_a_refusal(monkeypatch, tmp_path):
    """The launcher could not become the program (here: there is none at that path): its own return code, and
    the one code of a missing isolation, not a message about the PDF."""
    missing = tmp_path / "bin" / "pdftotext"
    monkeypatch.setattr(source_text.shutil, "which", lambda name: str(missing))
    with pytest.raises(source_text.ExtractionFailed) as refused:
        source_text._pdf_text("abc", GOOD)
    assert refused.value.code == CODE
