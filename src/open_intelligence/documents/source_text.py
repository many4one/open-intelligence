"""The text of a stored original, and where a quote stands in such a text.

One module for every caller that reads an original as text: cases, comparison orders, the knowledge layer
(text versions, quote evidence, source marks) and later the Redaktion's own import (C1.1). It holds three
things and nothing else:

- ``find_by_sha``: the stored retrieval of an original in a partition the scope context may read;
- ``text_of``: its text as cases compare it (a JSON field, ``pdftotext`` for a PDF, the deterministic HTML
  text extraction for HTML, else the UTF-8 text); ``form_of`` says which of these it is without gaining it;
- ``quote_pattern``: a quote as it may appear in such a text (white space and line-end hyphens tolerated;
  in the HTML text extraction only the spacing between words, and never across a block boundary). What it
  returns is the matcher of ``documents/quote_match.py``, which finds the places in time that does not explode
  with hyphens in the quote.

The HTML text extraction is the existing deterministic preparation (``ai.document.prepare`` with
``html_text=True``): markup removed, entities decoded, what the markup marks as not displayed left out,
blocks separated by an empty line. It reads the markup only; it is not the page as a browser shows it (no
style sheets, no scripts, nothing loaded). Until C1.1 the text of an HTML original was its page source
(``PAGE_SOURCE``); text versions made then stay as they are, and ``superseded`` says which they are.

``quote_pattern`` finds characters in an extracted **text**. It is not the byte-level check of
``ai/evidence.py``, which looks a quote up in the stored **original's bytes** at given byte offsets; the two
verify different things and are kept apart (C1.0e). Neither shows that a claim follows from the quote.
"""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
import ctypes
import errno
import json
import os
import re
import resource
import select
import shutil
import signal
import subprocess
import sys
import threading
import time

from open_intelligence.ai.document import prepare
from open_intelligence.core.foundation import Operation
from open_intelligence.documents.quote_match import Matcher

HTML_TEXT = "deterministic HTML text extraction (markup removed, entities decoded, content the markup hides " \
            "left out, blocks separated by an empty line; style sheets and scripts not evaluated)"
PAGE_SOURCE = "UTF-8 text of the original"
PDF_TEXT = "pdftotext (reading order)"


FULL_SHA256 = re.compile(r"[0-9a-f]{64}")

# -- the limits of the child process that reads a PDF (K3a, #198, 4.10) ------------------------------------------------
# Each value is read when a child is started. Passing one of them is an error: the child and its process group
# are ended and nothing of its text is used. The defaults rest on runs of pdftotext 26.11 on one MacBook with
# synthetic text PDFs (the PDFs of the repository's test data are 2 KiB each and say nothing about a budget);
# they are no measurement of real originals.
MIB = 1024 * 1024
# Text the child may write. As large as the largest original the store takes (64 MiB): a text PDF of 20,000 pages
# gave 95 MiB of text, about 4.7 KiB a page, so this is room for some 13,000 such pages.
MAX_TEXT_BYTES = 64 * MIB
# Standard error is never shown, stored or logged, and since B-21 none of it is held either: its lines are
# counted by class as they come (``Diagnostics``). Up to this much of it the counts are taken as whole; a child
# that wrote more is read to its end all the same, and its counts are lower bounds ("at least").
MAX_STDERR_BYTES = 64 * 1024
# Wall time, as before K3a. The slowest run measured (60,000 pages, 72 MiB) took 18 s.
TIME_LIMIT_SECONDS = 300.0
# CPU time (``RLIMIT_CPU``), whole seconds. The same as the time limit: pdftotext works in one thread, so this
# refuses nothing the time limit allows. It is held by the system, also when this process no longer watches.
CPU_LIMIT_SECONDS = 300
# Memory the child may hold (macOS: its physical footprint; Linux: its resident set), watched by this process
# (``MEMORY_WATCH_INTERVAL``). pdftotext holds its whole input and more: about three times the size of the
# PDF was measured, 346 MiB for the PDF of 72 MiB. The budget is about three times what was measured for an
# original of the largest size the store takes.
MEMORY_BUDGET_BYTES = 1024 * MIB
# Seconds between two looks at the child's memory. A look is one system call; at this interval the watch cost
# less than could be measured in the wall time of an extraction. The watch ends the child **after** it passed
# the budget: how much memory the child holds by then is not bounded by anything here.
MEMORY_WATCH_INTERVAL = 0.01
# Linux only: the hard limit of the child's address space (``RLIMIT_AS``), which the system itself enforces.
# Address space is more than memory held (program, libraries, reserve of the allocator), so it lies above the
# budget of the watch. Not measured on Linux yet.
ADDRESS_SPACE_LIMIT_BYTES = 2048 * MIB
# Seconds a child that is asked to end (SIGTERM) has before it is killed (SIGKILL).
TERM_GRACE_SECONDS = 2.0

# What /bin/sh does in the child before it becomes pdftotext: the CPU limit (soft, then hard), where an address
# space limit is given, that one, and where a number of processes is given, that one (``_isolation``). A limit
# that cannot be set ends the child (fail closed).
_LIMITED = ('ulimit -S -t "$1" && ulimit -H -t "$2" || exit 125; '
            '[ "$3" = - ] || ulimit -v "$3" || exit 125; '
            '[ "$4" = - ] || ulimit -u "$4" || exit 125; shift 4; exec "$@"')
_LIMITS_NOT_SET = 125

# -- the protection of the child process (K3a, #198, sub-package Kindprozessschutz) ---------------------------------
# pdftotext reads files that may have been made to subvert it. Besides the limits above it is therefore started
# isolated, and **without isolation it is not started at all** (``isolation_unavailable``; there is no fallback
# to an unprotected run). One place decides how: ``_isolation``. It answers with the protection level, a fixed
# name, and the words that are put before the program so that it starts isolated. To replace the mechanism of a
# platform, replace its branch there; nothing else in this module knows how the isolation is made.
#
# - ``macos-sandbox``: ``sandbox-exec`` with the profile of ``_sandbox_profile`` (deny by default: no file is
#   written, no network, no new process, no other program; files are read only where pdftotext itself lies).
#   The limits of this protection: Apple marks ``sandbox-exec`` as deprecated, so a later macOS may be without it
#   (then no PDF is read); the protection is exactly what the profile says and no more; macOS has no hard memory
#   limit, the watch stays all there is; and the profile does **not** keep the child from leaving its process
#   group (measured: ``setpgid`` and ``setsid`` are not refused). That leaves nothing behind, because the child
#   cannot start a process and is itself ended by its process id (``_end``).
# - ``linux-seccomp``: a seccomp filter the child puts on itself before it becomes pdftotext
#   (``_SECCOMP_LAUNCHER``): no new process, no other program, no leaving of the process group. It is **no**
#   isolation of the file system or the network: the child can read and write what the user can, and open
#   connections. Something like Landlock is a prerequisite before this runs productively under Linux; it is not
#   built. **Never run on the machine it was written on** (macOS): proven only by the tests that run under Linux.
# - ``none-test-mode``: no isolation, for tests whose stand-in for pdftotext has to do what the isolation
#   forbids (start a process). Reached only through ``unprotected_for_tests``.
MACOS_SANDBOX, LINUX_SECCOMP, NO_ISOLATION = "macos-sandbox", "linux-seccomp", "none-test-mode"
_SANDBOX_EXEC = "/usr/bin/sandbox-exec"
# Where the profile lets the child read files, besides the program itself: the two folders of Homebrew in which
# pdftotext and the libraries it loads lie (``/opt/homebrew/opt/NAME/lib`` are the names they are loaded by, links
# into ``Cellar``). Measured with pdftotext 26.11 on macOS 27: with these and the root folder's entry 158 PDFs
# (system documentation and damaged synthetic ones) gave byte for byte the text, the return code and the
# standard error of an unprotected run; without either folder the program does not start. The system's own
# libraries need no rule (they come from the shared cache). A pdftotext installed elsewhere does not start under
# this profile, and that is a refusal, not a reason to widen it.
_SANDBOX_READABLE = ("/opt/homebrew/Cellar", "/opt/homebrew/opt")
# Return codes that say the isolation was not applied, or nothing ran under it: of ``sandbox-exec`` itself (64
# usage, 65 the profile was not taken, 71 the program could not be started under it), of the launcher under Linux
# (``_NOT_ISOLATED``), and of /bin/sh when it could not start the next program (126, 127). pdftotext names none
# of them as its own (1, 2, 3, 99). (Not told apart: a file in the place of ``sandbox-exec`` that is executable
# and no program. The shell of macOS answers that with 1, which reads as a PDF that could not be opened. No text
# is gained then either, and nothing ran.)
_NOT_ISOLATED = 124
_REFUSED_BY = {MACOS_SANDBOX: (64, 65, 71, 126, 127), LINUX_SECCOMP: (_NOT_ISOLATED, 126, 127)}
# The machines the seccomp filter knows the system calls of. Any other is refused.
_SECCOMP_MACHINES = ("x86_64", "aarch64")
# Linux: what the child runs (``python -I -S -c``) to become pdftotext under a seccomp filter. It is a text and
# not a module because it runs in the child, before the program, and needs nothing of this package; the one
# library it loads is the C library of the system (``prctl``, ``execve``), and no content of a document passes
# through it. The filter, in the order it decides:
#   1. another architecture than the one of the table, or a call number of the x32 interface: the process is
#      killed (the numbers below would mean other calls there);
#   2. ``clone3``: answered with ENOSYS. Its flags lie in memory, where a filter cannot look; the C library then
#      falls back to ``clone``;
#   3. ``clone``: allowed with CLONE_THREAD (a thread of the same process), refused otherwise (a new process);
#   4. ``execve``: allowed for the one call the launcher itself makes, known by the addresses of its three
#      arguments, refused otherwise. **A hurdle, not a wall:** a subverted program could put a path at the same
#      addresses. A program started that way would still be under this filter and these limits;
#   5. ``fork``, ``vfork`` (where the architecture has them), ``execveat``, ``setsid``, ``setpgid``: refused.
# Everything else is allowed. Whatever fails here ends the child with ``_NOT_ISOLATED``: pdftotext is not started.
_SECCOMP_LAUNCHER = r'''
import ctypes, os, platform, struct, sys

ARCH = {"x86_64": (0xC000003E, {"clone": 56, "fork": 57, "vfork": 58, "execve": 59, "setpgid": 109, "setsid": 112,
                                "execveat": 322, "clone3": 435}),
        "aarch64": (0xC00000B7, {"clone": 220, "execve": 221, "setpgid": 154, "setsid": 157, "execveat": 281,
                                 "clone3": 435})}
ALLOW, KILL, ERRNO = 0x7FFF0000, 0x80000000, 0x00050000
EPERM, ENOSYS, CLONE_THREAD = 1, 38, 0x00010000
LOAD, EQUAL, ANY_BIT, AT_LEAST, RETURN = 0x20, 0x15, 0x45, 0x35, 0x06
NUMBER, ARCHITECTURE, ARGUMENTS = 0, 4, 16            # offsets in struct seccomp_data (little-endian machines)


def filter_of(machine, path, argv, envp):
    # The filter as bytes of struct sock_filter; KeyError for a machine that is not in the table.
    arch, number = ARCH[machine]
    out = []

    def add(code, yes, no, value):
        out.append(struct.pack("=HBBI", code, yes, no, value & 0xFFFFFFFF))
    add(LOAD, 0, 0, ARCHITECTURE), add(EQUAL, 1, 0, arch), add(RETURN, 0, 0, KILL)
    add(LOAD, 0, 0, NUMBER), add(AT_LEAST, 0, 1, 0x40000000), add(RETURN, 0, 0, KILL)
    add(EQUAL, 0, 1, number["clone3"]), add(RETURN, 0, 0, ERRNO | ENOSYS)
    add(EQUAL, 0, 4, number["clone"]), add(LOAD, 0, 0, ARGUMENTS), add(ANY_BIT, 0, 1, CLONE_THREAD)
    add(RETURN, 0, 0, ALLOW), add(RETURN, 0, 0, ERRNO | EPERM)
    words = [(ARGUMENTS + 8 * i + 4 * half, (pointer >> (32 * half)) & 0xFFFFFFFF)
             for i, pointer in enumerate((path, argv, envp)) for half in (0, 1)]
    add(EQUAL, 0, 2 * len(words) + 2, number["execve"])
    for i, (offset, value) in enumerate(words):
        add(LOAD, 0, 0, offset), add(EQUAL, 0, 2 * (len(words) - i) - 1, value)
    add(RETURN, 0, 0, ALLOW), add(RETURN, 0, 0, ERRNO | EPERM)
    for name in ("fork", "vfork", "execveat", "setsid", "setpgid"):
        if name in number:
            add(EQUAL, 0, 1, number[name]), add(RETURN, 0, 0, ERRNO | EPERM)
    add(RETURN, 0, 0, ALLOW)
    return b"".join(out)


def main(words):
    try:
        path = ctypes.create_string_buffer(os.fsencode(words[0]))
        argv = (ctypes.c_char_p * (len(words) + 1))(*[os.fsencode(word) for word in words], None)
        pairs = [name + b"=" + value for name, value in os.environb.items()]
        envp = (ctypes.c_char_p * (len(pairs) + 1))(*pairs, None)
        code = filter_of(platform.machine(), ctypes.addressof(path), ctypes.addressof(argv), ctypes.addressof(envp))
        held = ctypes.create_string_buffer(code, len(code))

        class Program(ctypes.Structure):               # struct sock_fprog
            _fields_ = [("length", ctypes.c_ushort), ("filter", ctypes.c_void_p)]
        program = Program(len(code) // 8, ctypes.addressof(held))
        libc = ctypes.CDLL(None, use_errno=True)
        libc.prctl.argtypes = [ctypes.c_int] + [ctypes.c_ulong] * 4
        libc.execve.argtypes = [ctypes.c_void_p] * 3
        if libc.prctl(38, 1, 0, 0, 0) != 0:            # PR_SET_NO_NEW_PRIVS
            raise OSError("no_new_privs")
        if libc.prctl(22, 2, ctypes.addressof(program), 0, 0) != 0:     # PR_SET_SECCOMP, SECCOMP_MODE_FILTER
            raise OSError("seccomp")
        libc.execve(ctypes.addressof(path), ctypes.addressof(argv), ctypes.addressof(envp))
    except BaseException:
        pass
    os._exit(124)                                      # the filter is not on, or the program did not start


if __name__ == "__main__":
    main(sys.argv[1:])
'''
# Seconds between two looks at whether the child has ended, where the system cannot wake this process for it
# (Linux, ``_WaitidExit``), and seconds an end that was noticed another way may take until it is seen here.
_EXIT_POLL = 0.002
_EXIT_SETTLE = 0.5

# What a return code of pdftotext other than 0 means, as its manual gives them (1: error opening the PDF,
# 3: error related to PDF permissions; 2 is an error opening the output file, 99 any other error), and what the
# person can do: (reason, advice after the message). The message follows from the return code: standard error is
# never repeated. A damaged file is told from one protected by a password only where pdftotext said so in the one
# fixed phrase this module knows (``PASSWORD_PHRASE``, ``_PASSWORD``); without it the general message of return
# code 1 stays. None of them is a PDF without text, which pdftotext reads without error (``text_of``).
_FAILED = {1: ("could not open the file as a PDF (return code {}): it is damaged, incomplete or protected by a "
               "password", ". Check the file or get it again; an OCR text of it does not help"),
           3: ("was not allowed to take text from the PDF (return code {}): the PDF does not permit it", ""),
           None: ("failed (return code {}), for example a PDF without pages", "")}


# Return code 1 **and** a line of standard error that begins with ``PASSWORD_PHRASE`` (``Diagnostics.password``):
# the PDF needs a password to be opened. A statement of the child process, as every diagnostic is.
_PASSWORD = ("could not open the PDF without its password (return code {}): it reports that the PDF is protected "
             "by a password", ". Get a version of the document that opens without a password")


# What is said when the child cannot be isolated: before a start, or by the return code of the start itself.
_UNISOLATED = "was not started: the child process could not be isolated on this system"

# The same return codes as codes of a failed extraction (``ExtractionFailed``). What return code 3 means is taken
# from the manual and not confirmed by a run with a real PDF.
_FAILED_CODES = {1: "pdf_not_opened", 3: "pdf_text_not_permitted"}


# The refusal for the text of a blocked original names no identifier of it (decision 6, #207 Paket 8); the
# caller names what the operator asked for (a member, a document of a comparison, a text version).
TEXT_BLOCKED = "the text of this original is blocked here"


class OriginalError(ValueError):
    """A stored original that is not found here, or has no text in the form asked for."""


class ExtractionFailed(OriginalError):
    """No text was gained from an original, for a reason this module knows. The message is what it always was;
    ``code`` names the reason as one word of a fixed set (worded and listed in ``knowledge.texts.FAILURES``) and
    ``number`` the one figure that belongs to it (the limit that was passed, the return code, the signal), or
    None. Neither holds anything the original or the child process wrote."""

    def __init__(self, message: str, code: str, number: int | float | None = None):
        super().__init__(message)
        self.code, self.number = code, number


def resolve_pointer(data, pointer: str):
    """RFC 6901 JSON pointer; ``None`` when the path does not exist."""
    for raw in pointer.split("/")[1:]:
        part = raw.replace("~1", "/").replace("~0", "~")
        if isinstance(data, dict) and part in data:
            data = data[part]
        elif isinstance(data, list) and part.isdigit() and int(part) < len(data):
            data = data[int(part)]
        else:
            return None
    return data


def form_of(retrieval, content: bytes, pointer: str | None = None) -> tuple[str, str]:
    """(form, representation) of the text ``text_of`` gains from a stored original, decided **without gaining
    it**: ``json`` (the content type says JSON, or a pointer is given), then ``pdf`` (the content type says so
    **or the bytes begin as a PDF**), then ``html``, else ``plain`` (the UTF-8 text as it is).

    The one decision for two callers that must never part ways (K3a, #198 4.8): ``text_of``, which gains the
    text in this form, and the knowledge store, which chooses the stored text version of an original by the
    representation its text would have today (``KnowledgeStore.stored_text``)."""
    kind = (retrieval.content_type or "").lower()
    if "json" in kind or pointer:
        return "json", f"JSON field {pointer or '/text'}"
    if "pdf" in kind or content[:5] == b"%PDF-":
        return "pdf", PDF_TEXT
    if "html" in kind:
        return "html", HTML_TEXT
    return "plain", PAGE_SOURCE


def text_of(retrieval, content: bytes, pointer: str | None = None) -> tuple[str, str]:
    """(text, representation) of a stored original. JSON: the string at ``pointer``
    (default ``/text``, the DIP full-text field); PDF: ``pdftotext`` in reading order
    (``-layout`` interleaves two-column pages), pages separated by form feeds, run as a child
    process within limits (``_pdf_text``); anything else: UTF-8; HTML: the deterministic HTML
    text extraction (``HTML_TEXT``). Which of them it is, ``form_of`` decides."""
    form, representation = form_of(retrieval, content, pointer)
    if form == "json":
        pointer = pointer or "/text"
        try:
            value = resolve_pointer(json.loads(content), pointer)
        except ValueError:
            value = None
        if not isinstance(value, str) or not value.strip():
            raise ExtractionFailed(f"{retrieval.retrieval_id[:12]}: no text at JSON pointer {pointer}",
                                   "no_json_text")
        return value, representation
    if form == "pdf":
        text = _pdf_text(retrieval.retrieval_id[:12], content).decode("utf-8", errors="replace")
        # Refused only when there is no character at all that is not white space (form feeds, the page ends of
        # pdftotext, are white space). Why there is none is not known here (pages that are images, pages without
        # content, fonts that could not be read) and is not guessed. A PDF with little text has a text version,
        # and so has one of which only some pages gave text (``knowledge.texts.page_statistics`` shows them).
        if not text.strip():
            raise ExtractionFailed(f"{retrieval.retrieval_id[:12]}: no extractable text layer found in the PDF "
                                   "(pdftotext gave no character of text)", "no_text_layer")
        return text, representation
    if form == "html":
        return prepare(content, retrieval.content_type, mode="html", html_text=True, byte_map=False).text, \
            representation
    return content.decode("utf-8"), representation


class _NoIsolation(Exception):
    """The child cannot be isolated here, so it is not started."""


_unprotected = 0          # how many blocks of ``unprotected_for_tests`` are open in this process
_unprotected_lock = threading.Lock()


@contextmanager
def unprotected_for_tests():
    """Inside this block ``_pdf_text`` starts its child **without isolation** (level ``none-test-mode``), within
    its limits as always, in every thread of this process (the Redaktion reads in threads of its own). For tests
    whose stand-in for pdftotext must do what the isolation forbids. It is switched here and nowhere else: no
    environment variable, no file and no argument turns the isolation off, and outside a run of pytest this
    refuses. Nothing marks a text version as made this way (there is no column for the level), which is one more
    reason the product must never reach it."""
    global _unprotected
    if "pytest" not in sys.modules:
        raise RuntimeError("the isolation of the child process is switched off in tests only")
    with _unprotected_lock:
        _unprotected += 1
    try:
        yield
    finally:
        with _unprotected_lock:
            _unprotected -= 1


def _machine() -> str:
    return os.uname().machine


def _quoted(path: str) -> str:
    """``path`` as a string of a sandbox profile; a path with a control character is refused."""
    if not path or any(ord(character) < 32 or ord(character) == 127 for character in path):
        raise _NoIsolation
    return '"' + path.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _sandbox_profile(program: str, also_readable: tuple[str, ...] = (), *, writable: str | None = None) -> str:
    """The profile ``sandbox-exec`` starts ``program`` under. Everything is denied that is not allowed here:

    - become one program: the file ``program`` resolves to, and no other (``process-exec``);
    - read files: the entry of the root folder (without it the program ends at once), ``program`` as it is named
      and as it resolves, and the folders of ``_SANDBOX_READABLE``. No home folder, no workspace, no store: the PDF
      comes on standard input and the text leaves on standard output, both open before the profile applies.

    Nothing else: no file is written, no network, no new process. ``also_readable`` is for tests, which name
    the folder of their own interpreter there; ``_pdf_text`` never passes it.

    ``writable`` (the Docling child, ``documents.docling_run``, F6): one folder the child may read and write in,
    its own temporary folder, and what an interpreter needs of the system besides: the values of the system
    (``sysctl-read``), the fonts of the system (read), the random devices and ``/dev/null``. Still no network, no
    new process, no other program, and no file written anywhere else. Without it the profile is the one above,
    to the byte."""
    real = os.path.realpath(program)
    reads = "".join(f" (subpath {_quoted(folder)})" for folder in (*_SANDBOX_READABLE, *also_readable))
    profile = ("(version 1)\n(deny default)\n(deny process-fork)\n(deny network*)\n(deny file-write*)\n"
               f"(allow process-exec (literal {_quoted(real)}))\n"
               '(allow file-read-data (literal "/"))\n'
               f"(allow file-read* (literal {_quoted(program)}) (literal {_quoted(real)}){reads})\n")
    if writable is None:
        return profile
    return profile + (f"(allow file-read* file-write* (subpath {_quoted(writable)}))\n"
                      "(allow sysctl-read)\n"
                      '(allow file-read* (subpath "/System/Library/Fonts") (subpath "/Library/Fonts"))\n'
                      '(allow file-read* (literal "/dev/urandom") (literal "/dev/random") (literal "/dev/null"))\n'
                      '(allow file-write-data (literal "/dev/null"))\n')


def _isolation(program: str, also_readable: tuple[str, ...] = (), *, writable: str | None = None) \
        -> tuple[str, list[str], str]:
    """How ``program`` is started isolated on this system: (protection level, the words put before the program,
    the number of processes of the user up to which the child may start one, or "-" for no such limit).
    ``_NoIsolation`` where there is no way: an unprotected start is never the answer (``unprotected_for_tests``
    aside).

    The one interface of the isolation; the section at the head of this module says what each level protects and
    what it does not. ``writable``: see ``_sandbox_profile`` (macOS); under Linux the filter is the same for every
    child, and nothing keeps it from writing elsewhere (the limit named at the head of this module)."""
    if _unprotected:
        return NO_ISOLATION, [], "-"
    if sys.platform == "darwin":
        if not (os.path.isfile(_SANDBOX_EXEC) and os.access(_SANDBOX_EXEC, os.X_OK)):
            raise _NoIsolation
        # A second layer under the profile: with a limit of one process no ``fork`` of the child succeeds
        # (macOS counts the processes of the user). It does not stand in the way of the start, which only
        # replaces the program of this one process (measured with pdftotext 26.11).
        profile = _sandbox_profile(program, also_readable) if writable is None else \
            _sandbox_profile(program, also_readable, writable=writable)
        return MACOS_SANDBOX, [_SANDBOX_EXEC, "-p", profile], "1"
    if sys.platform == "linux":
        if _machine() not in _SECCOMP_MACHINES or not sys.executable:
            raise _NoIsolation
        return LINUX_SECCOMP, [sys.executable, "-I", "-S", "-c", _SECCOMP_LAUNCHER], "-"
    raise _NoIsolation


def protection_level() -> str | None:
    """The protection level a PDF is read with on this system now (``MACOS_SANDBOX``, ``LINUX_SECCOMP``;
    ``NO_ISOLATION`` inside ``unprotected_for_tests``), or None: no isolation, so no PDF is read. It names the
    mechanism that would be used; whether it can be applied shows only when a child is started."""
    try:
        return _isolation(shutil.which("pdftotext") or "pdftotext")[0]
    except _NoIsolation:
        return None


def _child_command(program: str, arguments: list[str], also_readable: tuple[str, ...] = (), *,
                   cpu_seconds: int | None = None, address_space: int | None = None, writable: str | None = None) \
        -> tuple[list[str], str, int]:
    """(words, protection level, CPU limit in seconds) to start ``program`` with ``arguments`` as the child that
    reads a PDF: /bin/sh sets the limits (``_LIMITED``) and then becomes the program, isolated (``_isolation``).
    ``_NoIsolation`` if it cannot be isolated. ``cpu_seconds`` and ``address_space`` (bytes, Linux) stand for
    ``CPU_LIMIT_SECONDS`` and ``ADDRESS_SPACE_LIMIT_BYTES`` where another child has limits of its own (Docling,
    ``documents.docling_run``); ``writable`` goes to ``_isolation``."""
    if writable is None:
        level, isolated, processes = _isolation(program, also_readable)
    else:
        level, isolated, processes = _isolation(program, also_readable, writable=writable)
    limit = CPU_LIMIT_SECONDS if cpu_seconds is None else cpu_seconds
    inherited = resource.getrlimit(resource.RLIMIT_CPU)[1]
    cpu_hard = max(1, int(limit)) + 5        # past the soft limit the system kills (Linux)
    if inherited != resource.RLIM_INFINITY:
        cpu_hard = min(cpu_hard, inherited)
    cpu = min(max(1, int(limit)), cpu_hard)
    space_bytes = ADDRESS_SPACE_LIMIT_BYTES if address_space is None else address_space
    space = str(space_bytes // 1024) if sys.platform == "linux" else "-"
    return (["/bin/sh", "-c", _LIMITED, "sh", str(cpu), str(cpu_hard), space, processes, *isolated,
             program, *arguments], level, cpu)


class _KqueueExit:
    """Sees that a child has ended **without waiting for it** (macOS; ``os.waitid`` is missing there): the
    system reports the end through a kernel queue. The child stays as it ended (a zombie), so its process id and
    the id of its process group stay taken until ``_end`` has signalled the group and waits for the child."""

    def __init__(self, pid: int):
        self._queue, self._seen = select.kqueue(), False
        watch = select.kevent(pid, select.KQ_FILTER_PROC, select.KQ_EV_ADD | select.KQ_EV_ONESHOT,
                              select.KQ_NOTE_EXIT)
        try:
            self._take(self._queue.control([watch], 1, 0))
        except OSError:
            self._queue.close()
            raise

    def _take(self, events) -> None:
        for event in events:
            # ESRCH: it had ended before the watch began. Nobody waited for it, so it is this child, ended.
            if event.flags & select.KQ_EV_ERROR and event.data != errno.ESRCH:
                raise OSError(event.data, os.strerror(event.data))
            self._seen = True

    def seen(self, timeout: float) -> bool:
        """Whether the child has ended; waits up to ``timeout`` seconds for it."""
        if not self._seen:
            self._take(self._queue.control(None, 1, max(0.0, timeout)))
        return self._seen

    def close(self) -> None:
        self._queue.close()


class _WaitidExit:
    """Sees that a child has ended **without waiting for it** (Linux): ``waitid`` with WNOWAIT leaves the child
    as it ended, so its process id stays taken (see ``_KqueueExit``). Asked every ``_EXIT_POLL`` seconds."""

    def __init__(self, pid: int):
        self._pid, self._seen = pid, False

    def seen(self, timeout: float) -> bool:
        """Whether the child has ended; waits up to ``timeout`` seconds for it."""
        deadline = time.monotonic() + max(0.0, timeout)
        while not self._seen:
            self._seen = os.waitid(os.P_PID, self._pid, os.WEXITED | os.WNOWAIT | os.WNOHANG) is not None
            left = deadline - time.monotonic()
            if self._seen or left <= 0:
                break
            time.sleep(min(_EXIT_POLL, left))
        return self._seen

    def close(self) -> None:
        pass


_EXIT_WATCH = _KqueueExit if sys.platform == "darwin" else _WaitidExit


class _RUsage(ctypes.Structure):                      # rusage_info_v2 of macOS (libproc)
    _fields_ = [("ri_uuid", ctypes.c_uint8 * 16)] + [(name, ctypes.c_uint64) for name in (
        "ri_user_time", "ri_system_time", "ri_pkg_idle_wkups", "ri_interrupt_wkups", "ri_pageins",
        "ri_wired_size", "ri_resident_size", "ri_phys_footprint", "ri_proc_start_abstime",
        "ri_proc_exit_abstime", "ri_child_user_time", "ri_child_system_time", "ri_child_pkg_idle_wkups",
        "ri_child_interrupt_wkups", "ri_child_pageins", "ri_child_elapsed_abstime", "ri_diskio_bytesread",
        "ri_diskio_byteswritten")]


try:
    # The system's own library, by its fixed path: the one call ``proc_pid_rusage``, nothing else is loaded.
    _LIBPROC = ctypes.CDLL("/usr/lib/libproc.dylib") if sys.platform == "darwin" else None
except OSError:
    _LIBPROC = None


def _memory_of(pid: int) -> int | None:
    """Bytes of memory process ``pid`` holds now: its physical footprint on macOS (what the system counts
    against it, compressed pages included), its resident set on Linux. None if that cannot be read (the
    process is gone, or this system offers neither way)."""
    if _LIBPROC is not None:
        info = _RUsage()
        return int(info.ri_phys_footprint) if _LIBPROC.proc_pid_rusage(pid, 2, ctypes.byref(info)) == 0 else None
    try:
        with open(f"/proc/{pid}/statm", encoding="ascii") as statm:
            return int(statm.read().split()[1]) * os.sysconf("SC_PAGE_SIZE")
    except (OSError, ValueError, IndexError):
        return None


def _feed(stream, content: bytes) -> None:
    """Write ``content`` to the child's standard input and close it. A child that stops reading is no error
    here: its return code says what became of it."""
    try:
        rest = memoryview(content)
        while rest:
            rest = rest[stream.write(rest):]
        stream.close()
    except (OSError, ValueError):
        pass


def _drain(stream, limit: int, kept: bytearray, done: threading.Event, overrun: threading.Event | None = None):
    """Read ``stream`` to its end and keep at most ``limit`` bytes of it in ``kept``. What comes beyond is
    dropped as it comes; with ``overrun``, reading stops there instead and the event is set."""
    try:
        while block := stream.read(65536):
            room = limit - len(kept)
            kept += block[:room]
            if len(block) > room and overrun is not None:
                overrun.set()
                return
    except (OSError, ValueError):
        pass
    finally:
        done.set()


# -- what the parser reported (finding B-21) ---------------------------------------------------------------------------
# The classes a line of pdftotext's standard error is counted in, by how the line begins (Poppler writes
# "Syntax Error (1234): …", "Syntax Warning: …", "Internal Error: …"). Every other line that is not empty counts
# as ``other`` ("Command Line Error", "I/O Error", anything a later version writes).
DIAGNOSTIC_CLASSES = (("syntax_errors", b"Syntax Error"), ("internal_errors", b"Internal Error"),
                      ("syntax_warnings", b"Syntax Warning"))
# The one line whose meaning is read beyond its class: what Poppler writes when a PDF cannot be opened without a
# password (verified with pdftotext 26.11 and a PDF encrypted with a user password; return code 1 with it). Fixed
# and compared from the beginning of a line; a version of Poppler that words it otherwise is not recognised, and
# the general message of the return code stays.
PASSWORD_PHRASE = b"Command Line Error: Incorrect password"
# Bytes of a line that are looked at; nothing more of a line is ever held. As many as the phrase has.
_LINE_HEAD = len(PASSWORD_PHRASE)


class Diagnostics:
    """Counts the lines a child wrote to standard error, by class, while they are read. Nothing of the stream
    is kept: of each line only its first ``_LINE_HEAD`` bytes are held until the line ends, to tell its class,
    and then dropped. The text of standard error is therefore never stored, shown or logged, here or by a caller.
    Besides the counts there is one yes or no, ``password``: a line began with ``PASSWORD_PHRASE``. Nothing of
    that line is kept either; it is counted in its class (``other``) like every line.

    What this gives is **a statement of the child process, not the result of a check**. The child decides what
    it writes: a damaged PDF can lose text without any line here (measured: a page tree that names fewer pages
    than it has), lines can come without any loss (an unknown operator), their number says nothing about how
    much is missing, and a program that was subverted writes what it likes. So:

    - no line counted is **not** a proof that the text is complete;
    - a line counted marks the text as possibly incomplete, and nothing here can say by how much;
    - where nothing was observed (a text version made before schema 16, an original that is not a PDF, a text
      gained by other code than ``_pdf_text``) nothing is known, and that is a third state, never "no errors"."""

    def __init__(self) -> None:
        self.counts = {name: 0 for name, _ in DIAGNOSTIC_CLASSES} | {"other": 0}
        self.size = 0                 # bytes read
        self.ended = False            # the stream was read to its end
        self.password = False         # a line began with ``PASSWORD_PHRASE``
        self._head = bytearray()

    def _line(self) -> None:
        head = bytes(self._head).strip()
        self._head.clear()
        if head.startswith(PASSWORD_PHRASE):
            self.password = True
        if head:
            self.counts[next((name for name, begins in DIAGNOSTIC_CLASSES if head.startswith(begins)), "other")] += 1

    def feed(self, block: bytes) -> None:
        self.size += len(block)
        start = 0
        while True:
            end = block.find(b"\n", start)
            part = block[start:len(block) if end < 0 else end]
            if not self._head:
                part = part.lstrip(b" \t\r")
            self._head += part[:_LINE_HEAD - len(self._head)]
            if end < 0:
                return
            self._line()
            start = end + 1

    def end(self) -> None:
        self._line()                  # a last line without a line end
        self.ended = True

    def result(self, limit: int) -> dict:
        """The counts by class, and ``complete``: the stream was read to its end and was no longer than ``limit``
        bytes. Without ``complete`` the counts are lower bounds."""
        return {**self.counts, "complete": self.ended and self.size <= limit}


# Where ``_pdf_text`` leaves what it counted, for the one caller that asked (``observed``). Not an argument and
# not a return value: ``text_of`` and ``_pdf_text`` keep the form every caller and every test knows.
_OBSERVER: ContextVar[dict | None] = ContextVar("pdf_text_diagnostics", default=None)


def observed(retrieval, content: bytes, pointer: str | None = None) -> tuple[str, str, dict | None]:
    """``text_of``, and with it what the parser reported while this text was gained: the dictionary of
    ``Diagnostics.result`` for a PDF read by ``_pdf_text``, None where nothing was observed (every other form;
    see ``Diagnostics`` for what it does and does not show)."""
    report: dict = {}
    token = _OBSERVER.set(report)
    try:
        text, representation = text_of(retrieval, content, pointer)
    finally:
        _OBSERVER.reset(token)
    return text, representation, (dict(report) or None)


def _count(stream, found: Diagnostics, done: threading.Event) -> None:
    """Read the child's standard error to its end and count its lines (``Diagnostics``); nothing is kept."""
    try:
        while block := stream.read(65536):
            found.feed(block)
        found.end()
    except (OSError, ValueError):
        pass
    finally:
        done.set()


def _end(child, ended, grace: float) -> None:
    """End the process group of the child, then wait for the child, **in that order and never the other way**.

    A signal goes to a process id or a process group only while the child has not been waited for: until then
    its process id is taken (whether it runs or has ended, a zombie), and so is the id of its group, which no
    other process can get. Once it is waited for both ids are free for anybody, so nothing is signalled after
    that; and nothing here or in ``_pdf_text`` waits for the child, or asks ``Popen`` whether it ended, before
    this. ``ended`` (``_EXIT_WATCH``) tells that it ended without waiting for it; None if that could not be set up.

    A child that still runs is asked first (SIGTERM to its group) and has ``grace`` seconds. Then, and at once
    for a child that has ended already (after a good run too), SIGKILL goes to whatever is left of the group, and
    to the child by its process id, should it have left its group."""
    def gone(timeout: float) -> bool:
        try:
            return ended is not None and ended.seen(timeout)
        except OSError:
            return False

    def send(to, number) -> None:
        try:
            to(child.pid, number)
        except (ProcessLookupError, PermissionError):    # nobody left (macOS: only a child not yet waited for)
            pass
    if ended is not None and not gone(0):
        send(os.killpg, signal.SIGTERM)
        gone(grace)
    send(os.killpg, signal.SIGKILL)
    send(os.kill, signal.SIGKILL)
    child.wait()                                         # only now are its ids given back


class _Ran:
    """What one run of a child gave (``_run_child``): what it wrote (``out``), what it wrote to standard error,
    counted (``complaints``), its return code, and the reason it failed, as ``ExtractionFailed`` names one
    (``reason``, ``code``, ``number``), or None where this run found none: then the return code is the caller's
    to read (``_pdf_text`` reads that of pdftotext, ``documents.docling_run`` that of its worker)."""
    __slots__ = ("out", "complaints", "returncode", "reason", "code", "number")

    def __init__(self, out, complaints, returncode, reason, code, number):
        self.out, self.complaints, self.returncode = out, complaints, returncode
        self.reason, self.code, self.number = reason, code, number


def _run_child(command: list[str], level: str, cpu: int, content: bytes, *, max_out: int, time_limit: float,
               budget: int, interval: float, grace: float, overrun: str, output: str = "text", env=None, cwd=None,
               watch=None, pass_fds: tuple[int, ...] = ()) -> _Ran:
    """Run ``command`` (made by ``_child_command``) as a child within its limits and fail closed; the one way a
    child of this program that reads an original runs (pdftotext, ``_pdf_text``; Docling,
    ``documents.docling_run``). What ``_pdf_text`` says of its child holds for every one: ``content`` goes in on
    standard input, at most ``max_out`` bytes of standard output are kept (more: ended, code ``overrun``),
    standard error is only counted, the memory it holds is watched every ``interval`` seconds against ``budget``
    (an end after the fact, no hard limit), the wall time against ``time_limit``, and the whole process group is
    ended before the child is waited for (``_end``), after a good run as well. ``watch``, where given, is asked
    in every round while the child runs and answers None or (reason, code, number) to end it (Docling: the size
    of its temporary folder). ``env`` and ``cwd`` are those of the child (None: this process's); ``pass_fds``
    are descriptors the child keeps (Docling: the read end of its lifeline, ``docling_run``)."""
    where = {key: value for key, value in (("env", env), ("cwd", cwd), ("pass_fds", pass_fds or None))
             if value is not None}
    child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             bufsize=0, process_group=0, **where)
    text, complaints = bytearray(), Diagnostics()
    text_done, complaints_done, too_much = threading.Event(), threading.Event(), threading.Event()
    workers = [threading.Thread(target=_feed, args=(child.stdin, content), daemon=True),
               threading.Thread(target=_drain, args=(child.stdout, max_out, text, text_done, too_much), daemon=True),
               threading.Thread(target=_count, args=(child.stderr, complaints, complaints_done), daemon=True)]
    reason = None
    code, number = None, None        # the reason as a code and its one figure (``ExtractionFailed``)
    ended, output_ended = None, False
    try:
        # From here to ``_end`` nothing waits for the child or asks ``Popen`` about it (``poll``, ``wait``): its
        # end is seen through ``ended``, which leaves its process id taken.
        ended = _EXIT_WATCH(child.pid)
        for worker in workers:
            worker.start()
        deadline = time.monotonic() + time_limit
        while not ended.seen(0):
            if too_much.is_set():
                break
            held = _memory_of(child.pid)
            if held is None:
                # No answer is not "no memory held". Either the child has ended since the last look (then its
                # return code decides, below), or it runs and nobody can see what it holds: that is the end.
                if ended.seen(_EXIT_SETTLE):
                    break
                reason, code = "is running, but the memory it holds could not be read, so it was no longer watched", \
                    "watch_lost"
            elif held > budget:
                reason = f"held more memory than the memory budget of {budget // MIB} MiB"
                code, number = "memory_budget", budget // MIB
            elif time.monotonic() >= deadline:
                reason = f"ran longer than the time limit of {time_limit:g} s"
                code, number = "time_limit", time_limit
            elif watch is not None and (found := watch()) is not None:
                reason, code, number = found
            if reason:
                break
            if text_done.is_set():                       # its output is closed: it is about to end
                ended.seen(interval)
            else:
                text_done.wait(interval)                 # woken at once when the output ends or is too much
        if reason is None and not too_much.is_set():
            workers[1].join(grace)                       # the rest of what it wrote
        # Asked before the group is ended: after that the output ends in any case, also where a process the
        # child started held it.
        output_ended = text_done.is_set()
    finally:
        _end(child, ended, grace)
        if ended is not None:
            ended.close()
        for worker in workers:
            worker.join(grace)
        for stream in (child.stdin, child.stdout, child.stderr):
            try:
                stream.close()
            except OSError:
                pass
    if too_much.is_set():
        reason = f"wrote more {output} than the limit of {max_out // MIB} MiB"
        code, number = overrun, max_out // MIB
    elif reason is None and not output_ended:
        reason, code = "ended, but its output did not (a process it started holds it)", "output_held"
    elif reason is None and child.returncode == -signal.SIGXCPU:
        reason = f"used more CPU time than the CPU limit of {cpu} s"
        code, number = "cpu_limit", cpu
    elif reason is None and child.returncode == _LIMITS_NOT_SET:
        reason, code = "was not started: the limits of the child process could not be set", "limits_not_set"
    elif reason is None and child.returncode in _REFUSED_BY.get(level, ()):
        reason, code = _UNISOLATED, "isolation_unavailable"
    elif reason is None and child.returncode < 0:
        reason = f"was ended by signal {-child.returncode}"
        code, number = "signal", -child.returncode
    return _Ran(text, complaints, child.returncode, reason, code, number)


def _pdf_text(name: str, content: bytes) -> bytearray:
    """The bytes ``pdftotext`` writes for the PDF ``content``, or ``OriginalError`` that names the reason.

    The PDF goes to the child on standard input: no copy of a possibly confidential original is written to a
    temporary file outside its workspace (C1.0c). The child is started isolated (``_isolation``; where that is
    not possible it is not started: ``isolation_unavailable``) and runs in a process group of its own, within limits
    (the module values above, read here): text and standard error it may write, wall time, CPU time
    (``RLIMIT_CPU``), and memory. Memory is **watched**: this process looks at what the child holds every
    ``MEMORY_WATCH_INTERVAL`` seconds and ends it once that is more than ``MEMORY_BUDGET_BYTES``. That is an
    end after the fact and no hard limit; nothing bounds what the child holds by then. A look that gets no
    answer while the child runs ends it as well: an unwatched child is not taken for one that holds nothing. Under Linux the system
    itself also refuses address space beyond ``ADDRESS_SPACE_LIMIT_BYTES`` (``RLIMIT_AS``); macOS enforces no
    such limit, the watch is all there is. The watch sees the child, not processes the child starts; it is the
    isolation that keeps the child from starting any.

    Fail closed: a limit passed, an exception here, or a return code other than 0 ends the whole process group
    (SIGTERM, then SIGKILL), the child is waited for, and nothing of the text it wrote is returned. The group is
    ended after a good run as well, before the text is returned, so nothing the child started outlives the call;
    and always the group first, then the wait (``_end``). A message
    never repeats what the child wrote to standard error; for a return code other than 0 it says what that code
    means (``_FAILED``; return code 1 with the fixed phrase of a password: ``_PASSWORD``).

    Return code 0 is not "read without error": pdftotext answers a PDF that is damaged inside with 0 and the
    text it could still read (B-21). The lines it wrote to standard error are counted by class while they are
    read (``Diagnostics``: never kept, and a statement of the child, not a check) and handed to the caller that
    asked for them (``observed``). They refuse nothing here."""
    program = shutil.which("pdftotext")
    if program is None:
        raise ExtractionFailed("pdftotext (Poppler) is not installed", "pdftotext_missing")
    max_text, max_stderr, time_limit = MAX_TEXT_BYTES, MAX_STDERR_BYTES, TIME_LIMIT_SECONDS
    budget, interval, grace = MEMORY_BUDGET_BYTES, MEMORY_WATCH_INTERVAL, TERM_GRACE_SECONDS
    if _memory_of(os.getpid()) is None:
        raise ExtractionFailed(f"{name}: the memory a process holds cannot be read on this system, so pdftotext "
                               "would run unwatched; it was not started", "memory_unreadable")
    try:
        command, level, cpu = _child_command(program, ["-enc", "UTF-8", "-", "-"])
    except _NoIsolation:
        raise ExtractionFailed(f"{name}: pdftotext {_UNISOLATED}; nothing of its text is used",
                               "isolation_unavailable") from None
    ran = _run_child(command, level, cpu, content, max_out=max_text, time_limit=time_limit, budget=budget,
                     interval=interval, grace=grace, overrun="text_limit")
    text, complaints = ran.out, ran.complaints
    reason, code, number, advice = ran.reason, ran.code, ran.number, ""
    if reason is None and ran.returncode != 0:
        reason, advice = _FAILED.get(ran.returncode, _FAILED[None])
        reason = reason.format(ran.returncode)
        code, number = _FAILED_CODES.get(ran.returncode, "pdftotext_failed"), ran.returncode
    if code == _FAILED_CODES[1] and complaints.password:
        # Decided here, after standard error was read to its end (the workers are joined). Without the phrase,
        # or with a stream that was not read to it, the general message of return code 1 stays.
        reason, advice = _PASSWORD[0].format(number), _PASSWORD[1]
        code = "pdf_password"
    if reason:
        raise ExtractionFailed(f"{name}: pdftotext {reason}; nothing of its text is used{advice}", code, number)
    report = _OBSERVER.get()
    if report is not None:
        report.update(complaints.result(max_stderr))
    return text


def superseded(representation: str, content_type: str | None) -> bool:
    """Whether a text version was made the way that is no longer used for its original: the page source of
    an HTML original, before the HTML text extraction was its text version. Such a version and every quote in
    it stay reproducible as they are; a new quote is checked in the extracted text (a text version of its own),
    and an old quote that is not found there is to be quoted again before a new publication (``recheck``)."""
    return representation == PAGE_SOURCE and "html" in (content_type or "").lower()


def find_by_sha(ctx, authority, digest: str):
    """(store, retrieval) of the newest stored retrieval whose SHA-256 starts with ``digest``
    in a partition this context may read; several different originals are an error.

    A full SHA-256 (64 lower-case hex digits) is asked of each partition by its index
    (``OriginalStore.list(sha256=…)``); a prefix is compared with every retrieval of the partition."""
    full = isinstance(digest, str) and FULL_SHA256.fullmatch(digest) is not None
    hits = [(store, r) for store in ctx.readable() if store.exists()
            for r in (store.list(authority=authority, sha256=digest) if full else store.list(authority=authority))
            if r.sha256.startswith(digest)]
    if not hits:
        raise OriginalError(f"no stored original with SHA-256 {digest}… in {ctx.label}")
    if len({r.sha256 for _, r in hits}) > 1:
        raise OriginalError(f"SHA-256 prefix {digest} matches several originals; give more characters")
    return max(hits, key=lambda hit: hit[1].retrieved_at)


def read_permitted(ctx, authority, digest: str, operations=(Operation.READ,)):
    """(retrieval, bytes) of the original whose SHA-256 starts with ``digest``, read through a copy this
    scope may use now: the newest copy among the partitions in which every copy of the bytes permits
    ``operations`` (``ScopeContext.permitted_copies``: the strictest copy of a partition decides, partitions
    are decided separately). An original blocked for this scope in the knowledge layer is not read: case
    texts and comparisons use nothing of it. Raises ``OriginalError`` if it is not stored or blocked,
    ``StoreError`` if it is stored but may not be read so."""
    _, found = find_by_sha(ctx, authority, digest)
    if ctx.original_blocked(found.sha256):  # the knowledge layer's blocks: here or in the public area
        raise OriginalError(TEXT_BLOCKED)
    copies = ctx.permitted_copies(found.sha256, operations, authority=authority)
    holder, retrieval = max(copies, key=lambda copy: copy[1].retrieved_at)
    return holder.read(retrieval.retrieval_id, authority=authority)


def read_named(ctx, authority, retrieval_id: str, operations=(Operation.READ,)):
    """(retrieval, bytes) of the stored retrieval ``retrieval_id`` (a prefix) names, read **through that
    retrieval**, with the refusals of ``read_permitted``: an original blocked for this scope in the knowledge
    layer (here or in the public area) is not read (``OriginalError``; unreadable block data raises
    ``StoreError``), nor one of which a copy of the same bytes in the retrieval's own partition does not permit
    ``operations`` (``ScopeContext.permitted_copies``: the strictest copy of a partition decides; ``StoreError``).
    For a caller that names one retrieval rather than an original (the pair comparison of
    ``scripts/text_reuse.py``) and reports what that retrieval records."""
    holder, retrieval = ctx.find_original(retrieval_id, authority=authority)
    if ctx.original_blocked(retrieval.sha256):  # the knowledge layer's blocks: here or in the public area
        raise OriginalError(TEXT_BLOCKED)    # the caller named the retrieval; nothing of the original is said
    copies = ctx.permitted_copies(retrieval.sha256, operations, authority=authority)
    if not any(store.scope == holder.scope for store, _ in copies):
        from open_intelligence.data.original_store import StoreError
        raise StoreError("restricted", "a stored copy of this original in the partition of this retrieval does not "
                         "permit this use")
    return holder.read(retrieval.retrieval_id, authority=authority)


def quote_pattern(quote: str, representation: str = "", *, ignorecase: bool = False) -> Matcher:
    """The quote as it may appear in text extracted from a PDF: any run of white space between
    words, and a word may be split at a line end by a hyphen, a soft hyphen (U+00AD) or the control
    character U+0002 that some register texts carry in its place.

    In the HTML text extraction (``representation`` ``HTML_TEXT``) a page has no line-end hyphens and
    its white space is already collapsed: between two words stands exactly one space or one line break
    (``<br>``), never the empty line between two blocks, and a word may only carry soft hyphens. So a quote
    is found there only as one contiguous passage of one block.

    ``ignorecase``: upper and lower case do not count, by the rule of ``re.IGNORECASE`` (the erasure).

    Returns a ``quote_match.Matcher``: ``search``, ``finditer``, ``fullmatch`` and ``sub`` as of a compiled
    regular expression with these rules, with the same places and spans (why, and how long it takes, is said
    there). No length of the quote is refused here: stored quotes, quotes in articles and deleted wordings are
    matched whatever their length; the limit for a newly entered quote is the knowledge store's."""
    return Matcher(quote, html=representation == HTML_TEXT, ignorecase=ignorecase)
