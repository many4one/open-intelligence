"""Measure local extraction of PDFs/DOCX files: wall time, peak memory, pages, blocks, chunks.

Each file runs in its own child process so peak resident memory (ru_maxrss) belongs
to that extraction alone. Docling runs in a child of that process within its limits
(K3a F6, ``documents.docling_run``): its memory is the larger of the two peaks
(``RUSAGE_SELF``, ``RUSAGE_CHILDREN``), and the highest value the memory watch of the
product saw is reported as well, under Linux with the child's peak address space
(``VmPeak``, what ``RLIMIT_AS`` limits). Prints a Markdown table. CPU only, offline
(models from OI_DOCLING_ARTIFACTS).

    python scripts/measure_documents.py FILE... [--ocr]
"""

import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

CHILD = r"""
import json, os, sys, time, resource
from pathlib import Path
from open_intelligence.documents import source_text
from open_intelligence.documents.extract import ExtractionConfig, extract
from open_intelligence.documents.chunking import ChunkConfig, chunk
seen = {"held": 0, "space": 0}
watch = source_text._memory_of
def watched(pid):   # what the product's watch sees of Docling's child, and (Linux) its peak address space
    held = watch(pid)
    if held and pid != os.getpid():
        seen["held"] = max(seen["held"], held)
        try:
            with open(f"/proc/{pid}/status") as status:
                peak = next(int(line.split()[1]) * 1024 for line in status if line.startswith("VmPeak:"))
            seen["space"] = max(seen["space"], peak)
        except (OSError, StopIteration, ValueError, IndexError):
            pass
    return held
source_text._memory_of = watched
path, ocr, store = Path(sys.argv[1]), sys.argv[2] == "1", sys.argv[3]
data = path.read_bytes()
started = time.monotonic()
result = extract(data, None, path.name, config=ExtractionConfig(ocr=ocr, store=store))
extracted = time.monotonic() - started
chunks = chunk(result.blocks, source_sha256="0" * 64, config=ChunkConfig(), processing_digest="measure")
print(json.dumps({"file": path.name, "bytes": len(data), "status": result.status, "engine": result.engine,
                  "version": result.engine_version, "pages": result.pages, "blocks": len(result.blocks),
                  "tables": sum(1 for b in result.blocks if b.kind == "table"), "chunks": len(chunks),
                  "seconds": round(extracted, 2), "warnings": result.warnings[:3],
                  "peak_mib": round(max(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                                        resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)
                                    / (2 ** 20 if sys.platform == "darwin" else 1024), 1),
                  "child_mib": round(seen["held"] / 2 ** 20, 1) or None,
                  "child_space_mib": round(seen["space"] / 2 ** 20, 1) or None}))
"""


def main(argv):
    ocr = "--ocr" in argv
    files = [Path(a) for a in argv if a != "--ocr"]
    rows = []
    # Docling works only in a store (its staging, K1); the measurement uses a throwaway store of its own.
    from open_intelligence.data.scope import WorkspaceRegistry
    work = tempfile.TemporaryDirectory(prefix="oi-measure-")
    store = Path(work.name) / "store"
    WorkspaceRegistry(store).create("messung", actor="measure", purpose="open-source-research", protection="standard")
    for path in files:
        done = subprocess.run([sys.executable, "-c", CHILD, str(path), "1" if ocr else "0", str(store)],
                              capture_output=True, text=True, timeout=1800)
        try:
            row = json.loads(done.stdout.strip().splitlines()[-1])
        except (IndexError, ValueError):
            row = {"file": path.name, "status": f"error (exit {done.returncode})", "warnings": [done.stderr[-300:]]}
        row.setdefault("peak_mib", None)  # peak resident memory of that child process (MiB; Linux KiB, macOS bytes)
        rows.append(row)
    print(f"CPU: {platform.processor() or platform.machine()}, {os.cpu_count()} cores; Python {platform.python_version()}; "
          f"OCR {'on' if ocr else 'off'}\n")
    print("| file | size | engine | status | pages | blocks | tables | chunks | seconds | peak RSS (MiB) "
          "| Docling child, watched (MiB) | its peak address space (MiB, Linux) |")
    print("| --- | ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for r in rows:
        print(f"| {r['file']} | {r.get('bytes', 0):,} | {r.get('engine', '')} {r.get('version', '')} | {r['status']} | "
              f"{r.get('pages')} | {r.get('blocks')} | {r.get('tables')} | {r.get('chunks')} | {r.get('seconds')} | "
              f"{r['peak_mib']} | {r.get('child_mib')} | {r.get('child_space_mib')} |")
    for r in rows:
        if r.get("warnings"):
            print(f"\n- {r['file']}: " + "; ".join(map(str, r["warnings"])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
