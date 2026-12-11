"""Docling in a child process, within limits, isolated (K3a, #198, F6).

Docling reads originals that may be damaged, very large or made to cost much; before F6 it ran in the calling
process (in the Redaktion: in the server itself) without any limit. Now every run of Docling for a product path
goes through ``run`` here, and ``run`` uses the protection pdftotext has had since K3a, not one of its own:

- the child is started by ``source_text._child_command`` and run by ``source_text._run_child``: limits set by
  /bin/sh before the program starts (CPU time, under Linux address space, under macOS the number of processes),
  isolated (``source_text._isolation``: macOS ``sandbox-exec``, Linux seccomp; **without isolation no run**,
  ``isolation_unavailable``), a process group of its own that is ended as a whole, the original on standard
  input, standard output limited, standard error only counted, memory and wall time watched;
- its temporary folder is a staging of the store (``data.output.staging``, ADR-079): a folder inside the store,
  locked while this process lives, removed after the run whatever happened, removed by the next staging or by a
  deletion if a process ended without removing it. The child gets it as ``TMPDIR`` and working folder; under
  macOS its profile lets it write nowhere else;
- one run of Docling at a time per store (an exclusive lock, ``LOCK``, for the command line and the Redaktion
  alike); a second one waits.

What the limits are and how each is held (the values below are read at every start, so tests can set them):

========================  =================================  =========================================
limit                     macOS                              Linux
========================  =================================  =========================================
wall time                 watched by this process            the same
CPU time                  ``RLIMIT_CPU`` (system, hard)      the same
memory                    **watched only** (physical         watched (resident set) **and** the
                          footprint, every 10 ms); ended     address space ``RLIMIT_AS`` (system,
                          after the budget is passed;        hard); neither bounds the memory held
                          **no hard limit**                  hard (that would need cgroups)
threads                   set (``THREADS``), not enforced;   the same
                          the CPU limit bounds their sum
other processes           refused by the profile and         refused by the seccomp filter
                          ``ulimit -u 1``
one file it writes        ``RLIMIT_FSIZE`` (hard)            the same
its temporary folder      watched (``TEMP_BYTES``; a size    watched (the same); **writing elsewhere
                          that cannot be checked is past     is not refused** (seccomp is no file
                          it), looked at once more after     isolation)
                          the child ended; writing
                          elsewhere refused by the profile
network                   refused by the profile             not refused (offline settings only)
its output                ``OUTPUT_BYTES``, read limited     the same
this process killed       the child ends through its         the same
                          lifeline (``docling_child``); a
                          subverted child could ignore it,
                          then the CPU limit holds
========================  =================================  =========================================

Fail closed: whatever ends a run early, a return code other than 0 (the worker ends with a fixed code and no
output when a conversion gives no result, ``docling_child.outcome``; ``code_of_exit``), a temporary folder past
its limit when the child has ended, or an output that is not the exact form of ``parsed`` (status ok or partial
only), gives ``DoclingAborted`` with a fixed code and a figure, and **nothing** of what the child wrote is used:
no block, no page, no warning. Its message never holds anything the child or the original wrote.
"""

from __future__ import annotations

from contextlib import contextmanager
import json
import os
from pathlib import Path
import signal
import sys
import time

from open_intelligence.data import output, scope
from open_intelligence.documents import source_text

MIB = source_text.MIB
GIB = 1024 * MIB
# The values are provisional (decision of 7.12.2026); they rest on runs of Docling 2.154.0 on one MacBook (M6,
# 12 cores, 32 GiB) and on the Linux runner of the CI, and are to be fixed after measurements with large real
# documents on both systems.
# Wall time of one run. Measured on macOS without limits: 2000 synthetic text pages 1024 s.
TIME_LIMIT_SECONDS = 1800.0
# Threads Docling and its libraries are set to (``num_threads``, OMP, MKL, OpenBLAS, Accelerate). Set, not enforced.
THREADS = 4
# CPU time (``RLIMIT_CPU``), whole seconds: as much as ``THREADS`` threads use in the wall time.
CPU_LIMIT_SECONDS = THREADS * 1800
# Memory the child may hold before it is ended (macOS: physical footprint; Linux: resident set). Measured on
# macOS (M6, 32 GiB) in the protected child: a real Bundestag paper of 352 pages 15.9 GiB (twice; 16.25 GiB before
# F6, in process), 2000 synthetic pages 10.1 GiB, 302 real pages 6.8 GiB. Decision of 7.12.2026: 24 GiB, about half
# again the largest measured. Watched, **not a hard limit** (see the table above).
MEMORY_BUDGET_BYTES = 24 * GIB
# Linux only: the hard limit of the address space (``RLIMIT_AS``). PyTorch reserves much more address space than
# it holds, so this lies far above the budget and protects only roughly. To be measured under Linux.
ADDRESS_SPACE_BYTES = 64 * GIB
# Its temporary folder, all files together (watched every ``TEMP_WATCH_INTERVAL`` s), and any one file it writes
# (``RLIMIT_FSIZE``, hard). Docling wrote nothing there in the runs measured (an empty folder of PyTorch).
TEMP_BYTES = 2 * GIB
FILE_BYTES = 1 * GIB
TEMP_WATCH_INTERVAL = 0.5
# What the child may write on standard output: the blocks as JSON.
OUTPUT_BYTES = 256 * MIB
LOCK = ".docling.lock"
# What the interpreter runs; tests put a stand-in here (it is started the same way, under the same protection).
WORKER = ["-I", "-m", "open_intelligence.documents.docling_child"]

_KINDS = ("heading", "paragraph", "table", "list_item", "caption")
# The statuses of a result. Every other end of a conversion is no result: the worker ends without output
# (``docling_child.outcome``), and an output with another status is not an extraction (``output_invalid``).
_STATUSES = ("ok", "partial")
MAX_WARNINGS, MAX_WARNING = 50, 300


def capped(warnings: list[str]) -> list[str]:
    """``warnings`` as an extraction may hold them: all of them up to ``MAX_WARNINGS``; beyond, the first
    ``MAX_WARNINGS`` - 1 and one sentence that names how many are left out and how many there were (P2). Docling
    gives one warning for every page that failed; only the number of single warnings is bounded here, never the
    status, the pages or the blocks of the result. The worker and a stand-in of the tests both end with it
    (``extract._docling_here``)."""
    if len(warnings) <= MAX_WARNINGS:
        return list(warnings)
    kept = MAX_WARNINGS - 1
    return [*warnings[:kept], f"{len(warnings) - kept} further warnings are not shown here "
                              f"({len(warnings)} warnings in all)"]


class DoclingAborted(Exception):
    """A run of Docling that was ended or refused; nothing of it is used. ``code`` is one word of a fixed set
    (worded in German in ``knowledge.texts.INDEX_FAILURES``), ``number`` its one figure or None. The message holds
    neither the original's content nor anything the child wrote."""

    def __init__(self, message: str, code: str, number: int | float | None = None):
        super().__init__(message)
        self.code, self.number = code, number


class _Store:
    """What ``data.output.staging`` needs of a store: its root."""

    def __init__(self, root):
        self.root = root


def _reads(artifacts: str | None) -> tuple[str, ...]:
    """The folders the child reads (macOS profile): the interpreter and its library, this environment, the
    folder this package lies in, and the models."""
    import open_intelligence
    package = os.path.dirname(os.path.dirname(os.path.abspath(open_intelligence.__file__)))
    folders = [sys.base_prefix, sys.prefix, package, *([artifacts] if artifacts else [])]
    return tuple(dict.fromkeys(os.path.realpath(folder) for folder in folders))


def _environment(temp: str, threads: int) -> dict:
    """The child's whole environment: nothing of this process's is passed on but what is named here."""
    count = str(threads)
    return {"TMPDIR": temp, "HOME": temp, "XDG_CACHE_HOME": temp, "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8",
            "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8",
            "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "HF_DATASETS_OFFLINE": "1",
            "HF_HUB_DISABLE_TELEMETRY": "1", "HF_HUB_DISABLE_PROGRESS_BARS": "1", "TQDM_DISABLE": "1",
            "OMP_NUM_THREADS": count, "MKL_NUM_THREADS": count, "OPENBLAS_NUM_THREADS": count,
            "VECLIB_MAXIMUM_THREADS": count, "NUMEXPR_NUM_THREADS": count}


def _size(folder: str) -> int | None:
    """Bytes of every file under ``folder``, links not followed; None if that cannot be checked completely: any
    error of the walk (a folder that cannot be read, ``chmod 000``, or any other) makes it unchecked, and an
    unchecked size counts as past the limit (R1). Only an entry that is gone between listing and looking at it
    counts nothing: the child's libraries remove their temporary files while it runs."""
    total, pending = 0, [folder]
    while pending:
        try:
            entries = list(os.scandir(pending.pop()))
        except FileNotFoundError:
            continue
        except OSError:
            return None
        for entry in entries:
            try:
                if entry.is_dir(follow_symlinks=False):
                    pending.append(entry.path)
                else:
                    info = entry.stat(follow_symlinks=False)
                    total += max(info.st_size, info.st_blocks * 512)
            except FileNotFoundError:
                continue
            except OSError:
                return None
    return total


def _temp_watch(folder: str, limit: int, every: float):
    after = [0.0]

    def look():
        now = time.monotonic()
        if now < after[0]:
            return None
        after[0] = now + every
        size = _size(folder)
        if size is None:
            return "left its temporary folder so that its size cannot be checked", "temp_limit", limit // MIB
        if size > limit:
            return f"wrote more than {limit // MIB} MiB into its temporary folder", "temp_limit", limit // MIB
        return None
    return look


@contextmanager
def _temporary(store):
    """The child's temporary folder: a staging of the store (K1, R12: never the system's temporary folder),
    removed afterwards whatever happened, under the lock that lets one run of Docling at a time work in the store
    (``scope._locked``, the lock files of the store; a second run waits). The system gives the lock back when
    this process ends, whatever way. Without a store Docling is not started (``no_store``)."""
    if store is None:
        raise DoclingAborted("Docling was not started: no store was given to work in", "no_store")
    with scope._locked(Path(store) / LOCK), output.staging(_Store(store)) as stage:
        yield str(stage.path)


def run(content: bytes, fmt: str, name: str | None, *, ocr: bool, artifacts: str | None, store=None) -> dict:
    """What Docling gave for ``content`` (``parsed``), from a child within the limits above, or
    ``DoclingAborted``. ``store``: the root of the store whose staging the child works in and whose lock it holds
    (every product path gives one; without one Docling is not started)."""
    if source_text._memory_of(os.getpid()) is None:
        raise DoclingAborted("Docling was not started: the memory a process holds cannot be read on this system, so "
                             "it would run unwatched", "memory_unreadable")
    threads = max(1, int(THREADS))
    request = json.dumps({"format": fmt, "name": name, "ocr": bool(ocr), "artifacts": artifacts}).encode() + b"\n"
    with _temporary(store) as temp:
        temp = os.path.realpath(temp)
        # The lifeline (``docling_child``): the child keeps the read end, only this process the write end, so the
        # child ends as soon as this process ends, also when it is killed and cannot end the child itself.
        lifeline, held = os.pipe()
        try:
            try:
                command, level, cpu = source_text._child_command(
                    sys.executable, [*WORKER, str(threads), str(int(FILE_BYTES)), str(lifeline)], _reads(artifacts),
                    cpu_seconds=int(CPU_LIMIT_SECONDS), address_space=int(ADDRESS_SPACE_BYTES), writable=temp)
            except source_text._NoIsolation:
                raise DoclingAborted(f"Docling {source_text._UNISOLATED}; nothing of it is used",
                                     "isolation_unavailable") from None
            ran = source_text._run_child(
                command, level, cpu, request + content, max_out=int(OUTPUT_BYTES), time_limit=TIME_LIMIT_SECONDS,
                budget=int(MEMORY_BUDGET_BYTES), interval=source_text.MEMORY_WATCH_INTERVAL,
                grace=source_text.TERM_GRACE_SECONDS, overrun="output_limit", output="output",
                env=_environment(temp, threads), cwd=temp,
                watch=_temp_watch(temp, int(TEMP_BYTES), TEMP_WATCH_INTERVAL), pass_fds=(lifeline,))
        finally:
            os.close(lifeline)
            os.close(held)
        if ran.reason is None:
            # The last look into its folder, after it ended and before anything of it is taken: the watch looks
            # only every ``TEMP_WATCH_INTERVAL`` s, a child may fill the folder and end between two looks.
            over = _temp_watch(temp, int(TEMP_BYTES), 0.0)()
            if over is not None:
                ran.reason, ran.code, ran.number = over
    reason, code, number = ran.reason, ran.code, ran.number
    if code == "signal" and number == signal.SIGXFSZ:
        reason = f"wrote a file larger than the limit of {int(FILE_BYTES) // MIB} MiB"
        code, number = "file_limit", int(FILE_BYTES) // MIB
    elif reason is None and ran.returncode != 0:
        code, number = code_of_exit(ran.returncode)
        reason = f"failed (return code {ran.returncode})"
    if reason is None:
        result = parsed(ran.out)       # read only up to ``OUTPUT_BYTES`` (``_run_child``)
        if result is None:
            reason, code = "wrote an output that is not an extraction", "output_invalid"
    if reason:
        raise DoclingAborted(f"Docling {reason}; nothing of it is used", code, number)
    return result


def code_of_exit(returncode: int) -> tuple[str, int | None]:
    """The fixed code (and its figure) of a worker that ended with ``returncode`` without a result."""
    from open_intelligence.documents import docling_child
    if returncode == docling_child.UNAVAILABLE:
        return "docling_unavailable", None
    if returncode == docling_child.MEMORY_EXHAUSTED:
        return "memory_exhausted", None
    return "docling_failed", returncode


def _whole(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def parsed(data: bytes) -> dict | None:
    """The child's output if it is exactly an extraction, else None. An extraction is one JSON object with
    ``status`` (one of ``_STATUSES``), ``pages`` (a whole number or null), ``warnings`` (at most ``MAX_WARNINGS``
    strings of at most ``MAX_WARNING`` characters) and ``blocks``: a list of [kind, text, level, page, rows] with a
    kind of ``_KINDS``, a text, a level and a page that are whole numbers or null, and rows that are null or lists
    of lists of strings. Nothing else, nothing more. What bounds its size is ``OUTPUT_BYTES`` while it is read;
    what parsing it costs this process is not bounded beyond that (measured: ``docs/documents.md``)."""
    try:
        value = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        return None
    if not isinstance(value, dict) or set(value) != {"status", "pages", "warnings", "blocks"}:
        return None
    if value["status"] not in _STATUSES or not (value["pages"] is None or _whole(value["pages"])):
        return None
    warnings, blocks = value["warnings"], value["blocks"]
    if not (isinstance(warnings, list) and len(warnings) <= MAX_WARNINGS
            and all(isinstance(w, str) and len(w) <= MAX_WARNING for w in warnings)):
        return None
    if not isinstance(blocks, list):
        return None
    for block in blocks:
        if not (isinstance(block, list) and len(block) == 5):
            return None
        kind, text, level, page, rows = block
        if kind not in _KINDS or not isinstance(text, str) or not (level is None or _whole(level)) \
                or not (page is None or _whole(page)):
            return None
        if rows is not None and not (isinstance(rows, list) and all(
                isinstance(row, list) and all(isinstance(cell, str) for cell in row) for row in rows)):
            return None
    return value
