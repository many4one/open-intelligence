"""The child process that runs Docling (K3a, #198, F6). Started only by ``documents.docling_run``, as

    python -I -m open_intelligence.documents.docling_child THREADS FILE_BYTES LIFELINE

under the limits and the isolation of ``documents.source_text`` (``_child_command``, ``_run_child``). It reads on
standard input one line of JSON (format, name, OCR, folder of the models) and then the bytes of the original,
and writes on standard output one JSON object: the extraction (status, pages, blocks, warnings), as
``docling_run.parsed`` checks it. Nothing else reaches standard output: what Docling or a library prints goes to
standard error, which the parent only counts and never keeps or shows.

Before it reads anything of the original it sets two limits on itself that the parent cannot set through the
shell in the same way on every system: the size of any one file it writes (``RLIMIT_FSIZE``, soft and hard, so
it cannot be raised again), with the signal for passing it put back to its default (Python ignores it, and a
write would only fail): a file past the limit ends the process, and the parent reads that from the signal. A
limit that cannot be set ends it with ``LIMITS_NOT_SET`` before anything is read. It writes no file of its own;
what Docling and its libraries write goes to the temporary folder the parent gave it (``TMPDIR``, also its
working folder), which under macOS is the only folder its profile lets it write in.

``LIFELINE`` is a descriptor the parent passed on: the read end of a pipe whose write end only the parent holds.
When the parent ends, whatever way (also killed), the pipe ends, and so does this process (``LIFELINE_ENDED``),
at once and not only at its CPU limit. A child that was subverted could ignore it; then the CPU limit stays.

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
    out.write(json.dumps({
        "status": result.status, "pages": result.pages, "warnings": result.warnings,
        "blocks": [[block.kind, block.text, block.level, block.page,
                    None if block.rows is None else [list(row) for row in block.rows]] for block in result.blocks]},
        ensure_ascii=False))
    out.flush()


if __name__ == "__main__":
    main(sys.argv[1:])
