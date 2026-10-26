"""Download an embedding model once into a local directory (the only network step).

    uv run --group embeddings python scripts/fetch_embedding_model.py MODEL DIR [--revision REV]

Resolves the revision to a commit, downloads only what sentence-transformers needs
(safetensors weights when available; no ONNX/OpenVINO/other-framework copies) and writes
``oi-embedding.json`` with the model, commit, prompts and the size and SHA-256 of every
file. ``documents embed`` and semantic search then load the directory offline and
identify the model by the digest of that file list. Prompts come from
``KNOWN_MODELS``; other models need --query-prefix/--document-prefix (default: none).
Set HF_TOKEN only for models that require a Hugging Face login; it is not stored.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

from open_intelligence.documents.embeddings import KNOWN_MODELS, MANIFEST, file_digest, manifest_digest

SKIP = ("onnx/*", "openvino/*", "coreml/*", "*.onnx", "*.h5", "*.msgpack", "*.ot", "*.pt", "*.gguf", "*.tflite",
        "*.mlmodel", "imgs/*", "*.png", "*.jpg")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("model", help="Hugging Face model id, e.g. BAAI/bge-m3")
    parser.add_argument("directory", type=Path)
    parser.add_argument("--revision", default="main", help="branch, tag or commit (resolved to a commit)")
    parser.add_argument("--query-prefix")
    parser.add_argument("--document-prefix")
    args = parser.parse_args(argv)
    from huggingface_hub import HfApi, snapshot_download

    info = HfApi().model_info(args.model, revision=args.revision, files_metadata=False)
    commit, names = info.sha, [s.rfilename for s in info.siblings or []]
    skip = list(SKIP) + (["*.bin"] if any(n.endswith(".safetensors") for n in names) else [])
    snapshot_download(args.model, revision=commit, local_dir=args.directory, ignore_patterns=skip)
    spec = KNOWN_MODELS.get(args.model)
    files = {}
    for path in sorted(p for p in args.directory.rglob("*") if p.is_file()):
        relative = path.relative_to(args.directory).as_posix()
        if relative.startswith(".cache/") or relative == MANIFEST:
            continue
        files[relative] = {"size": path.stat().st_size, "sha256": file_digest(path)}
    manifest = {"model": args.model, "revision": commit,
                "query_prefix": args.query_prefix if args.query_prefix is not None else
                (spec.query_prefix if spec else ""),
                "document_prefix": args.document_prefix if args.document_prefix is not None else
                (spec.document_prefix if spec else ""),
                "license": getattr(info.card_data, "license", None),
                "fetched_at": datetime.now(timezone.utc).isoformat(), "files": files}
    (args.directory / MANIFEST).write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    size = sum(f["size"] for f in files.values())
    print(f"{args.model} @ {commit}: {len(files)} file(s), {size / 2**20:.0f} MiB, "
          f"digest {manifest_digest(files)[:16]}, licence {manifest['license']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
