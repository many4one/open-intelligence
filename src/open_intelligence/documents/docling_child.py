"""The child process that runs Docling (K3a, #198, F6). Started only by ``documents.docling_run``, as

    python -I -m open_intelligence.documents.docling_child THREADS FILE_BYTES LIFELINE

under the limits and the isolation of ``documents.source_text`` (``_child_command``, ``_run_child``). It reads on
standard input one line of JSON (format, name, OCR, folder of the models) and then the bytes of the original,
and writes on standard output one JSON object: the extraction (status, pages, blocks, warnings), as
``docling_run.parsed`` checks it, but only if it is a result (status ok or partial). Every other end of the
conversion (an error, a failure Docling reported, Docling or its models not usable, memory that could not be had)
ends this process with a fixed code and without any output (``outcome``, ``_memory_guard``). Nothing else reaches standard output: what Docling or a library prints goes to
standard error, which the parent only counts and never keeps or shows.

Before it reads anything of the original it sets two limits on itself that the parent cannot set through the
shell in the same way on every system: the size of any one file it writes (``RLIMIT_FSIZE``, soft and hard, so
it cannot be raised again), with the signal for passing it put back to its default (Python ignores it, and a
write would only fail): a file past the limit ends the process, and the parent reads that from the signal. A
limit (or the memory guard, ``_memory_guard``) that cannot be set ends it with ``LIMITS_NOT_SET`` before anything is read. It writes no file of its own;
what Docling and its libraries write goes to the temporary folder the parent gave it (``TMPDIR``, also its
working folder), which under macOS is the only folder its profile lets it write in.

``LIFELINE`` is a descriptor the parent passed on: the read end of a pipe whose write end only the parent holds.
When the parent ends, whatever way (also killed), the pipe ends, and a thread of this process ends it
(``LIFELINE_ENDED``), not only its CPU limit. The thread needs Python's interpreter lock: native code that holds
it delays the end for as long (measured with real Docling: 0.13–0.24 s after the kill). A child that was
subverted could ignore it; then the CPU limit stays.

Docling runs on the CPU here, with ``THREADS`` threads: the Apple GPU (MPS) is not reachable under the profile
of macOS (measured: PyTorch reports no MPS device there), and the CPU is the reference anyway.
"""

from __future__ import annotations

import json
import os
import resource
import signal
import sys
import threading

LIMITS_NOT_SET = 125          # as ``source_text._LIMITS_NOT_SET``: the parent reads it as limits_not_set
MAX_HEADER = 64 * 1024        # the line of JSON before the original
LIFELINE_ENDED = 70           # the parent is gone: the run ends, nothing is written
# No result (``outcome``): the parent turns these into fixed codes (``docling_run.code_of_exit``), never into an
# index of the original. Docling catches many errors itself and reports them as a status; each is a technical
# failure of this run, not a result. Apart from the codes the isolation answers with when it refuses
# (``source_text._REFUSED_BY``: macOS 64, 65, 71, 126, 127; Linux 124, 126, 127) and from those above.
CONVERSION_FAILED = 80        # the conversion raised, or Docling reported a failure (``docling_failed``)
UNAVAILABLE = 81              # Docling or its models could not be used here (``docling_unavailable``)
MEMORY_EXHAUSTED = 82         # memory could not be had (macOS and Linux; Linux also ``RLIMIT_AS``), even if caught
RESULTS = ("ok", "partial")   # the only statuses whose blocks are written


def outcome(result) -> int | None:
    """None if ``result`` is a result (its status is ok or partial), else the code this process ends with."""
    if result.status in RESULTS:
        return None
    return UNAVAILABLE if result.status == "unsupported" else CONVERSION_FAILED


def _exhausted(error) -> bool:
    return isinstance(error, MemoryError) or (isinstance(error, RuntimeError)
                                              and "can't allocate memory" in str(error))


def _memory_guard() -> None:
    """End this process with ``MEMORY_EXHAUSTED`` the moment memory cannot be had: Python's ``MemoryError`` and
    PyTorch's error for a failed allocation, observed when they are raised (``sys.monitoring``), also where
    Docling then catches them and would only report a page as failed. Other errors go on as before."""
    monitoring = sys.monitoring
    tool = monitoring.OPTIMIZER_ID
    monitoring.use_tool_id(tool, "open-intelligence-memory")

    def raised(code, offset, error):
        if _exhausted(error):
            os._exit(MEMORY_EXHAUSTED)
    monitoring.register_callback(tool, monitoring.events.RAISE, raised)
    monitoring.set_events(tool, monitoring.events.RAISE)


def _watch_lifeline(fd: int) -> None:
    def watch():
        try:
            while os.read(fd, 1):
                pass
        except OSError:
            pass
        os._exit(LIFELINE_ENDED)
    threading.Thread(target=watch, daemon=True).start()


def _limits(threads: str, file_bytes: str, *_) -> int:
    count, size = int(threads), int(file_bytes)
    if count < 1 or size < 1:
        raise ValueError("limits must be positive")
    resource.setrlimit(resource.RLIMIT_FSIZE, (size, size))
    signal.signal(signal.SIGXFSZ, signal.SIG_DFL)
    return count


def main(arguments: list[str]) -> None:
    try:
        threads = _limits(*arguments[:2])
        _watch_lifeline(int(arguments[2]))
        _memory_guard()
    except (TypeError, ValueError, OSError, IndexError):
        os._exit(LIMITS_NOT_SET)
    out = os.fdopen(os.dup(1), "w", encoding="utf-8")      # the one way to the parent's standard output
    os.dup2(2, 1)                                         # whatever is printed goes to standard error
    sys.stdout = sys.stderr
    request = json.loads(sys.stdin.buffer.readline(MAX_HEADER))
    content = sys.stdin.buffer.read()
    from open_intelligence.documents import extract
    config = extract.ExtractionConfig(ocr=request["ocr"] is True, docling_artifacts=request["artifacts"],
                                      device="cpu", threads=threads)
    result = extract._docling_here(content, request["format"], request["name"], config, None)
    ended = outcome(result)
    if ended is not None:
        os._exit(ended)              # no output: nothing of this run can be taken for a result
    out.write(json.dumps({
        "status": result.status, "pages": result.pages, "warnings": result.warnings,
        "blocks": [[block.kind, block.text, block.level, block.page,
                    None if block.rows is None else [list(row) for row in block.rows]] for block in result.blocks]},
        ensure_ascii=False))
    out.flush()


if __name__ == "__main__":
    main(sys.argv[1:])
