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

from contextvars import ContextVar
import ctypes
import json
import os
import re
import resource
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

# What /bin/sh does in the child before it becomes pdftotext: the CPU limit (soft, then hard) and, where an
# address space limit is given, that one. A limit that cannot be set ends the child (fail closed).
_LIMITED = ('ulimit -S -t "$1" && ulimit -H -t "$2" || exit 125; '
            '[ "$3" = - ] || ulimit -v "$3" || exit 125; shift 3; exec "$@"')
_LIMITS_NOT_SET = 125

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


# The same return codes as codes of a failed extraction (``ExtractionFailed``). What return code 3 means is taken
# from the manual and not confirmed by a run with a real PDF.
_FAILED_CODES = {1: "pdf_not_opened", 3: "pdf_text_not_permitted"}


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


class _RUsage(ctypes.Structure):                       # rusage_info_v2 of macOS (libproc)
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


def _end(child, grace: float) -> None:
    """End the child and its process group and wait for the child: SIGTERM, then after ``grace`` seconds (at
    once if the child has ended already) SIGKILL for whatever of the group is left."""
    for number in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(child.pid, number)
        except (ProcessLookupError, PermissionError):    # nobody left (macOS: only a child not yet waited for)
            pass
        if number == signal.SIGTERM and child.returncode is None:
            try:
                child.wait(grace)
            except subprocess.TimeoutExpired:
                pass
    child.kill()                                         # by its process id, should it have left its group
    child.wait()


def _pdf_text(name: str, content: bytes) -> bytearray:
    """The bytes ``pdftotext`` writes for the PDF ``content``, or ``OriginalError`` that names the reason.

    The PDF goes to the child on standard input: no copy of a possibly confidential original is written to a
    temporary file outside its workspace (C1.0c). The child runs in a process group of its own, within limits
    (the module values above, read here): text and standard error it may write, wall time, CPU time
    (``RLIMIT_CPU``), and memory. Memory is **watched**: this process looks at what the child holds every
    ``MEMORY_WATCH_INTERVAL`` seconds and ends it once that is more than ``MEMORY_BUDGET_BYTES``. That is an
    end after the fact and no hard limit; nothing bounds what the child holds by then. A look that gets no
    answer while the child runs ends it as well: an unwatched child is not taken for one that holds nothing. Under Linux the system
    itself also refuses address space beyond ``ADDRESS_SPACE_LIMIT_BYTES`` (``RLIMIT_AS``); macOS enforces no
    such limit, the watch is all there is. The watch sees the child, not processes the child starts.

    Fail closed: a limit passed, an exception here, or a return code other than 0 ends the whole process group
    (SIGTERM, then SIGKILL), the child is waited for, and nothing of the text it wrote is returned. A message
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
    inherited = resource.getrlimit(resource.RLIMIT_CPU)[1]
    cpu_hard = max(1, int(CPU_LIMIT_SECONDS)) + 5        # past the soft limit the system kills (Linux)
    if inherited != resource.RLIM_INFINITY:
        cpu_hard = min(cpu_hard, inherited)
    cpu = min(max(1, int(CPU_LIMIT_SECONDS)), cpu_hard)
    space = str(ADDRESS_SPACE_LIMIT_BYTES // 1024) if sys.platform == "linux" else "-"
    child = subprocess.Popen(["/bin/sh", "-c", _LIMITED, "sh", str(cpu), str(cpu_hard), space,
                              program, "-enc", "UTF-8", "-", "-"],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0,
                             process_group=0)
    text, complaints = bytearray(), Diagnostics()
    text_done, complaints_done, too_much = threading.Event(), threading.Event(), threading.Event()
    workers = [threading.Thread(target=_feed, args=(child.stdin, content), daemon=True),
               threading.Thread(target=_drain, args=(child.stdout, max_text, text, text_done, too_much), daemon=True),
               threading.Thread(target=_count, args=(child.stderr, complaints, complaints_done), daemon=True)]
    reason, advice, good = None, "", False
    code, number = None, None        # the reason as a code and its one figure (``ExtractionFailed``)
    try:
        for worker in workers:
            worker.start()
        deadline = time.monotonic() + time_limit
        while child.poll() is None:
            if too_much.is_set():
                break
            held = _memory_of(child.pid)
            if held is None:
                # No answer is not "no memory held". Either the child has ended since the last look (then its
                # return code decides, below), or it runs and nobody can see what it holds: that is the end.
                if child.poll() is not None:
                    break
                reason, code = "is running, but the memory it holds could not be read, so it was no longer watched", \
                    "watch_lost"
            elif held > budget:
                reason = f"held more memory than the memory budget of {budget // MIB} MiB"
                code, number = "memory_budget", budget // MIB
            elif time.monotonic() >= deadline:
                reason = f"ran longer than the time limit of {time_limit:g} s"
                code, number = "time_limit", time_limit
            if reason:
                break
            if text_done.is_set():                       # its output is closed: it is about to end
                try:
                    child.wait(interval)
                except subprocess.TimeoutExpired:
                    pass
            else:
                text_done.wait(interval)                 # woken at once when the output ends or is too much
        if reason is None and child.returncode is not None:
            workers[1].join(grace)                       # the rest of what it wrote
        if too_much.is_set():
            reason = f"wrote more text than the limit of {max_text // MIB} MiB"
            code, number = "text_limit", max_text // MIB
        elif reason is None and not text_done.is_set():
            reason, code = "ended, but its output did not (a process it started holds it)", "output_held"
        elif reason is None and child.returncode == -signal.SIGXCPU:
            reason = f"used more CPU time than the CPU limit of {cpu} s"
            code, number = "cpu_limit", cpu
        elif reason is None and child.returncode == _LIMITS_NOT_SET:
            reason, code = "was not started: the limits of the child process could not be set", "limits_not_set"
        elif reason is None and child.returncode < 0:
            reason = f"was ended by signal {-child.returncode}"
            code, number = "signal", -child.returncode
        elif reason is None and child.returncode != 0:
            reason, advice = _FAILED.get(child.returncode, _FAILED[None])
            reason = reason.format(child.returncode)
            code, number = _FAILED_CODES.get(child.returncode, "pdftotext_failed"), child.returncode
        good = reason is None
    finally:
        if not good:
            _end(child, grace)
        for worker in workers:
            worker.join(grace)
        for stream in (child.stdin, child.stdout, child.stderr):
            try:
                stream.close()
            except OSError:
                pass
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
    if found.sha256 in ctx.blocked_originals():  # the knowledge layer's blocks: here or in the public area
        raise OriginalError(f"the text of original {found.sha256[:12]} is blocked here")
    copies = ctx.permitted_copies(found.sha256, operations, authority=authority)
    holder, retrieval = max(copies, key=lambda copy: copy[1].retrieved_at)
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
