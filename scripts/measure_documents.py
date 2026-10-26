"""Measure local extraction of PDFs/DOCX files: wall time, peak memory, pages, blocks, chunks.

Each file runs in its own child process so peak resident memory (ru_maxrss) belongs
to that extraction alone. Prints a Markdown table. CPU only, offline (models from
OI_DOCLING_ARTIFACTS).

    python scripts/measure_documents.py FILE... [--ocr]
"""

import json
import os
from pathlib import Path
import platform
import subprocess
import sys

CHILD = r"""
import json, sys, time, resource
from pathlib import Path
from open_intelligence.documents.extract import ExtractionConfig, extract
from open_intelligence.documents.chunking import ChunkConfig, chunk
path, ocr = Path(sys.argv[1]), sys.argv[2] == "1"
data = path.read_bytes()
started = time.monotonic()
result = extract(data, None, path.name, config=ExtractionConfig(ocr=ocr))
extracted = time.monotonic() - started
chunks = chunk(result.blocks, source_sha256="0" * 64, config=ChunkConfig(), processing_digest="measure")
print(json.dumps({"file": path.name, "bytes": len(data), "status": result.status, "engine": result.engine,
                  "version": result.engine_version, "pages": result.pages, "blocks": len(result.blocks),
                  "tables": sum(1 for b in result.blocks if b.kind == "table"), "chunks": len(chunks),
                  "seconds": round(extracted, 2), "warnings": result.warnings[:3],
                  "peak_mib": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (2 ** 20 if sys.platform == "darwin" else 1024), 1)}))
"""


def main(argv):
    ocr = "--ocr" in argv
    files = [Path(a) for a in argv if a != "--ocr"]
    rows = []
    for path in files:
        done = subprocess.run([sys.executable, "-c", CHILD, str(path), "1" if ocr else "0"],
                              capture_output=True, text=True, timeout=1800)
        try:
            row = json.loads(done.stdout.strip().splitlines()[-1])
        except (IndexError, ValueError):
            row = {"file": path.name, "status": f"error (exit {done.returncode})", "warnings": [done.stderr[-300:]]}
        row.setdefault("peak_mib", None)  # peak resident memory of that child process (MiB; Linux KiB, macOS bytes)
        rows.append(row)
    print(f"CPU: {platform.processor() or platform.machine()}, {os.cpu_count()} cores; Python {platform.python_version()}; "
          f"OCR {'on' if ocr else 'off'}\n")
    print("| file | size | engine | status | pages | blocks | tables | chunks | seconds | peak RSS (MiB) |")
    print("| --- | ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |")
    for r in rows:
        print(f"| {r['file']} | {r.get('bytes', 0):,} | {r.get('engine', '')} {r.get('version', '')} | {r['status']} | "
              f"{r.get('pages')} | {r.get('blocks')} | {r.get('tables')} | {r.get('chunks')} | {r.get('seconds')} | "
              f"{r['peak_mib']} |")
    for r in rows:
        if r.get("warnings"):
            print(f"\n- {r['file']}: " + "; ".join(map(str, r["warnings"])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
