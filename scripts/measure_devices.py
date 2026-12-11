"""Compare CPU and Apple GPU (MPS) for the local models: Docling PDF extraction and
embeddings. Each run is a separate child process, so time and peak memory belong to it.

    python scripts/measure_devices.py [--pdf FILE...] [--model-dir DIR...] [--store DIR] [--max-chunks N]

- PDFs are extracted on every usable device; the extracted text is compared between devices.
- Embeddings: the chunks of the store's public document index (at most --max-chunks) are
  embedded on every usable device; vectors are compared by cosine similarity.
The Apple GPU is measured only where a test computation on it works (``documents.device``). Since K3a F6
Docling runs in its protected child on the CPU whatever device is asked for (MPS is not reachable under its
macOS profile), and only in a store: the PDFs are extracted in a throwaway store of their own.
Prints Markdown. Offline: models must be local (OI_DOCLING_ARTIFACTS, --model-dir).
"""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

PROBE = r"""
import json
from open_intelligence.documents.device import mps_status
print(json.dumps(mps_status()))
"""

PDF = r"""
import json, resource, sys, time
from hashlib import sha256
from pathlib import Path
from open_intelligence.documents.chunking import ChunkConfig, chunk
from open_intelligence.documents.extract import ExtractionConfig, extract
path, device, store = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
started = time.monotonic()
result = extract(path.read_bytes(), None, path.name, config=ExtractionConfig(device=device, store=store))
seconds = time.monotonic() - started
pieces = chunk(result.blocks, source_sha256="0" * 64, config=ChunkConfig(), processing_digest="measure")
print(json.dumps({"status": result.status, "pages": result.pages, "chunks": len(pieces), "seconds": round(seconds, 2),
                  "text": sha256("\n".join(p.text for p in pieces).encode()).hexdigest(),
                  # Docling's child included (RUSAGE_CHILDREN), as in measure_documents.py
                  "peak_mib": round(max(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                                        resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)
                                    / (2 ** 20 if sys.platform == "darwin" else 1024), 1)}))
"""

EMBED = r"""
import json, resource, sqlite3, sys, time
import numpy
from open_intelligence.documents.embeddings import Encoder, document_text
model_dir, device, index, limit, out = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5]
db = sqlite3.connect(f"file:{index}?mode=ro", uri=True)
texts = [document_text(h, t) for h, t in db.execute("SELECT heading_path, text FROM chunks ORDER BY id LIMIT ?", (limit,))]
started = time.monotonic()
encoder = Encoder(model_dir, device=device)
loaded = time.monotonic() - started
started = time.monotonic()
vectors = numpy.asarray(encoder.encode_documents(texts), dtype="<f4")
seconds = time.monotonic() - started
numpy.save(out, vectors)
print(json.dumps({"model": encoder.info["model"], "chunks": len(texts), "load_seconds": round(loaded, 2),
                  "seconds": round(seconds, 2), "chunks_per_second": round(len(texts) / seconds, 2) if seconds else None,
                  "peak_mib": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (2 ** 20 if sys.platform == "darwin" else 1024), 1)}))
"""


def child(code: str, *args) -> dict:
    done = subprocess.run([sys.executable, "-c", code, *map(str, args)], capture_output=True, text=True, timeout=7200)
    try:
        return json.loads(done.stdout.strip().splitlines()[-1])
    except (IndexError, ValueError):
        return {"error": f"exit {done.returncode}: " + " ".join(done.stderr.split())[-300:]}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pdf", nargs="*", default=[], type=Path)
    parser.add_argument("--model-dir", nargs="*", default=[])
    parser.add_argument("--store", type=Path)
    parser.add_argument("--max-chunks", type=int, default=2000)
    args = parser.parse_args(argv)
    probe = child(PROBE)
    usable, reason = (bool(probe[0]), probe[1]) if isinstance(probe, list) else (False, probe.get("error"))
    devices = ["cpu"] + (["mps"] if usable else [])
    print(f"Machine: {platform.platform()}, {platform.machine()}, {os.cpu_count()} cores; Python "
          f"{platform.python_version()}")
    print(f"Apple GPU (MPS): {'usable' if usable else 'not usable'} – {reason}\n")
    if args.pdf:
        print("### Docling PDF extraction (OCR off)\n")
        print("| file | device | status | pages | chunks | seconds | peak RSS MiB | same text as CPU |")
        print("| --- | --- | --- | ---: | ---: | ---: | ---: | --- |")
        from open_intelligence.data.scope import WorkspaceRegistry
        work = tempfile.TemporaryDirectory(prefix="oi-measure-")
        store = Path(work.name) / "store"
        WorkspaceRegistry(store).create("messung", actor="measure", purpose="open-source-research",
                                        protection="standard")
        for path in args.pdf:
            reference = None
            for device in devices:
                r = child(PDF, path, device, store)
                if "error" in r:
                    print(f"| {path.name} | {device} | {r['error'][:120]} | | | | | |")
                    continue
                reference = reference or r["text"]
                print(f"| {path.name} | {device} | {r['status']} | {r['pages']} | {r['chunks']} | {r['seconds']} | "
                      f"{r['peak_mib']} | {'yes' if r['text'] == reference else 'no'} |")
        print()
    if args.model_dir and args.store:
        index = args.store / "documents.sqlite3"
        print("### Embeddings\n")
        print("| model | device | chunks | load s | embed s | chunks/s | peak RSS MiB | min cosine to CPU |")
        print("| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |")
        with tempfile.TemporaryDirectory() as tmp:
            for model_dir in args.model_dir:
                files = {}
                for device in devices:
                    out = Path(tmp) / (sha256(f"{model_dir}{device}".encode()).hexdigest()[:12] + ".npy")
                    r = child(EMBED, model_dir, device, index, args.max_chunks, out)
                    if "error" in r:
                        print(f"| {Path(model_dir).name} | {device} | {r['error'][:120]} | | | | | |")
                        continue
                    files[device] = out
                    similarity = "–"
                    if device != "cpu" and "cpu" in files:
                        import numpy
                        a, b = numpy.load(files["cpu"]), numpy.load(out)
                        similarity = f"{float((a * b).sum(axis=1).min()):.6f}"
                    print(f"| {r['model']} | {device} | {r['chunks']} | {r['load_seconds']} | {r['seconds']} | "
                          f"{r['chunks_per_second']} | {r['peak_mib']} | {similarity} |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
