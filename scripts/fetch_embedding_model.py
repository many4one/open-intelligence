"""Download an embedding model once into a local directory (the only network step).

    uv run --group embeddings python scripts/fetch_embedding_model.py [MODEL] DIR [--revision REV]

MODEL defaults to the chosen model (Qwen/Qwen3-Embedding-0.6B), REV to the commit that was
evaluated for a known model (a commit prefix is resolved against the repository history),
otherwise to "main". Resolves the revision to a full commit, downloads only what sentence-transformers needs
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

from open_intelligence.documents.embeddings import (
    DEFAULT_MODEL, KNOWN_MODELS, MANIFEST, file_digest, manifest_digest,
)

SKIP = ("onnx/*", "openvino/*", "coreml/*", "*.onnx", "*.h5", "*.msgpack", "*.ot", "*.pt", "*.gguf", "*.tflite",
        "*.mlmodel", "imgs/*", "*.png", "*.jpg")


def resolve_revision(api, model: str, revision: str) -> str:
    """A full commit for a branch, tag, full commit or unambiguous commit prefix."""
    if all(c in "0123456789abcdef" for c in revision) and 7 <= len(revision) < 40:
        matches = {c.commit_id for c in api.list_repo_commits(model) if c.commit_id.startswith(revision)}
        if len(matches) != 1:
            raise SystemExit(f"commit prefix {revision} matches {len(matches)} commits of {model}")
        return matches.pop()
    return revision


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("target", nargs="+", metavar="[MODEL] DIR",
                        help=f"Hugging Face model id (default {DEFAULT_MODEL}) and the target directory")
    parser.add_argument("--revision", help="branch, tag or commit (default: the evaluated commit of a known "
                                           "model, else main)")
    parser.add_argument("--query-prefix")
    parser.add_argument("--document-prefix")
    args = parser.parse_args(argv)
    if len(args.target) > 2:
        parser.error("give at most a model and a directory")
    args.model, args.directory = (args.target if len(args.target) == 2 else [DEFAULT_MODEL, args.target[0]])
    args.directory = Path(args.directory)
    spec = KNOWN_MODELS.get(args.model)
    from huggingface_hub import HfApi, snapshot_download

    api = HfApi()
    revision = resolve_revision(api, args.model, args.revision or (spec.revision if spec and spec.revision else "main"))
    info = api.model_info(args.model, revision=revision, files_metadata=False)
    commit, names = info.sha, [s.rfilename for s in info.siblings or []]
    skip = list(SKIP) + (["*.bin"] if any(n.endswith(".safetensors") for n in names) else [])
    snapshot_download(args.model, revision=commit, local_dir=args.directory, ignore_patterns=skip)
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
