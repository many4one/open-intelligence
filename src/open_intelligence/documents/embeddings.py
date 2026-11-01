"""Local text embeddings for semantic search (optional dependency group ``embeddings``).

An embedding model turns a text into a vector; texts with similar meaning get nearby
vectors, so a question can find passages that share no word with it (also across
languages). Everything runs locally, on the CPU or an Apple GPU (``documents.device``):

- A model is used only from a local directory prepared beforehand with
  ``scripts/fetch_embedding_model.py`` (the only network step, run explicitly). That
  script pins the model revision and writes ``oi-embedding.json`` with the size and
  SHA-256 of every file; the digest of that file list identifies the model in the index.
- Loading checks that every listed file is present with its recorded size and SHA-256
  (recomputed on every load), disables Hugging Face downloads, and never runs code from
  the model repository (``trust_remote_code=False``).
- Vectors are L2-normalized float32, so the dot product is the cosine similarity.

A similarity score ranks passages for reading; it is not evidence that a passage
supports a statement.
"""

from __future__ import annotations

from array import array
from dataclasses import dataclass
from hashlib import sha256
import json
import math
import os
import re
from pathlib import Path
import sys

MANIFEST = "oi-embedding.json"
MAX_TOKENS = 1024          # longer chunks are truncated by the model (bounded CPU time and memory)
ENV_MODEL = "OI_EMBEDDING_MODEL"


@dataclass(frozen=True)
class ModelSpec:
    """Prompts recommended by the model card (queries and documents are encoded differently)
    and, for evaluated models, the commit (or its unambiguous prefix) that was evaluated."""
    query_prefix: str = ""
    document_prefix: str = ""
    revision: str | None = None


# The default model, chosen by the owner after a small search comparison (PR #47: 10
# questions on DIP texts, court decisions and LDA filings, one assessor, two candidates
# timed out). There it ranked best and found English documents for German questions; this
# is an observation on that corpus, not a general quality ranking. Apache-2.0.
DEFAULT_MODEL = "Qwen/Qwen3-Embedding-0.6B"

# Candidates for German/English retrieval on the CPU (open licences, no remote code).
KNOWN_MODELS = {
    "Qwen/Qwen3-Embedding-0.6B": ModelSpec(
        query_prefix="Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery:",
        revision="97b0c614be"),
    "BAAI/bge-m3": ModelSpec(),
    "ibm-granite/granite-embedding-311m-multilingual-r2": ModelSpec(),
    "intfloat/multilingual-e5-small": ModelSpec(query_prefix="query: ", document_prefix="passage: ",
                                                revision="614241f622"),
}


class ModelError(RuntimeError):
    """The embedding model is missing, incomplete or cannot be loaded (safe message)."""


def file_digest(path: Path) -> str:
    h = sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def manifest_digest(files: dict) -> str:
    return sha256(json.dumps(files, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def read_manifest(directory, *, verify_hashes: bool = True) -> dict:
    """The manifest of a local model directory, checked against the files present: every
    listed file must exist inside the directory with its recorded size and SHA-256 (the
    hashes are recomputed; ``verify_hashes=False`` checks sizes only, for listings)."""
    directory = Path(directory or "")
    path = directory / MANIFEST
    if not str(directory) or not path.is_file():
        raise ModelError(f"no local embedding model: give --model-dir or set {ENV_MODEL} to a directory prepared "
                         "with scripts/fetch_embedding_model.py")
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
        files = manifest["files"]
        for name in ("model", "revision", "query_prefix", "document_prefix"):
            if not isinstance(manifest.get(name), str):
                raise KeyError(name)
        if not isinstance(files, dict) or not files:
            raise KeyError("files")
        for name, entry in files.items():
            if not (isinstance(name, str) and isinstance(entry, dict) and type(entry.get("size")) is int
                    and isinstance(entry.get("sha256"), str) and re.fullmatch(r"[0-9a-f]{64}", entry["sha256"])):
                raise KeyError(name)
    except (ValueError, KeyError, TypeError):
        raise ModelError(f"{MANIFEST} is not a valid model manifest") from None
    root = directory.resolve()
    for name, entry in sorted(files.items()):
        target = (directory / name).resolve()
        if root not in target.parents or not target.is_file() or target.stat().st_size != entry["size"]:
            raise ModelError(f"model file missing or changed: {name}")
        if verify_hashes and file_digest(target) != entry["sha256"]:
            raise ModelError(f"model file changed (SHA-256 differs from the manifest): {name}")
    manifest["digest"] = manifest_digest(files)
    return manifest


PROFILE = ("model", "revision", "files_digest", "dimensions", "query_prefix", "document_prefix", "max_tokens")
DOCUMENT_TEXT = "heading path, newline, text; normalized float32"     # what document_text and pack compute


def profile_digest(info: dict) -> str:
    """Identity of the vectors a model profile computes: the model files, revision,
    dimensions, the prefixes put before queries and documents, the token limit and how
    documents are turned into text. Device and library build are recorded, not part of it."""
    data = {k: info.get(k) for k in PROFILE}
    data["files_digest"] = info.get("files_digest", info.get("digest"))
    data["document_text"] = info.get("document_text", DOCUMENT_TEXT)
    return sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def checked_profile(info: dict) -> str | None:
    """A complete, consistent profile; derive legacy identities without rewriting them.

    ``digest`` retains its released meaning: SHA-256 of the model-file manifest.
    An incomplete description cannot prove that existing vectors are compatible.
    """
    if any(info.get(k) is None for k in PROFILE if k != "files_digest") or not info.get("digest"):
        return None
    if info.get("files_digest", info["digest"]) != info["digest"]:
        return None
    computed = profile_digest(info)
    return computed if info.get("profile_digest", computed) == computed else None


def model_matches(stored: dict, current: dict) -> bool:
    """Match both the index's file identity and its full stored vector profile."""
    profile = checked_profile(current)
    description = stored.get("description") or {}
    return (profile is not None and checked_profile(description) == profile
            and all(stored.get(k) == description.get(k) == current.get(k)
                    for k in ("model", "digest", "dimensions")))


def _offline_environment():
    for name in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "HF_DATASETS_OFFLINE"):
        os.environ[name] = "1"


class Encoder:
    """A local sentence-transformers model. Tests pass any object with ``info``,
    ``encode_documents`` and ``encode_query``."""

    def __init__(self, directory, *, batch_size: int = 16, device: str = "cpu"):
        """``device``: a resolved device (``documents.device.resolve``)."""
        self.manifest = read_manifest(directory)
        self.batch_size = batch_size
        _offline_environment()
        try:
            from sentence_transformers import SentenceTransformer
            from importlib.metadata import version
        except ImportError:
            raise ModelError("sentence-transformers is not installed: uv sync --group embeddings") from None
        try:
            self.model = SentenceTransformer(str(directory), device=device, trust_remote_code=False,
                                             local_files_only=True)
        except Exception as error:  # noqa: BLE001 - library errors vary; report safely
            raise ModelError(f"the embedding model could not be loaded ({type(error).__name__})") from None
        self.model.max_seq_length = min(self.model.max_seq_length or MAX_TOKENS, MAX_TOKENS)
        dimension_of = getattr(self.model, "get_embedding_dimension", None) or \
            self.model.get_sentence_embedding_dimension
        dimensions = dimension_of()
        self.info = {"model": self.manifest["model"], "revision": self.manifest["revision"],
                     "digest": self.manifest["digest"], "files_digest": self.manifest["digest"],
                     "dimensions": int(dimensions), "document_text": DOCUMENT_TEXT,
                     "query_prefix": self.manifest["query_prefix"],
                     "document_prefix": self.manifest["document_prefix"],
                     "max_tokens": self.model.max_seq_length, "device": device,
                     "library": "sentence-transformers " +
                     version("sentence-transformers"), "python": sys.version.split()[0]}
        self.info["profile_digest"] = profile_digest(self.info)

    def _encode(self, texts: list[str]):
        return self.model.encode(texts, batch_size=self.batch_size, normalize_embeddings=True,
                                 convert_to_numpy=True, show_progress_bar=False)

    def encode_documents(self, texts: list[str]):
        return self._encode([self.manifest["document_prefix"] + t for t in texts])

    def encode_query(self, text: str):
        return self._encode([self.manifest["query_prefix"] + text])[0]


def document_text(heading_path: str, text: str) -> str:
    """What is embedded for a chunk: its section headings, then its text."""
    return f"{heading_path}\n{text}" if heading_path else text


def pack(vector) -> bytes:
    """Normalized little-endian float32 bytes."""
    values = [float(x) for x in vector]
    norm = math.sqrt(sum(x * x for x in values)) or 1.0
    packed = array("f", (x / norm for x in values))
    if sys.byteorder != "little":
        packed.byteswap()
    return packed.tobytes()


def similarities(query, vectors: list[bytes]) -> list[float]:
    """Cosine similarity of the query with each stored (normalized) vector."""
    q = array("f", bytes(pack(query)))
    if sys.byteorder != "little":
        q.byteswap()
    if not vectors:
        return []
    try:
        import numpy
    except ImportError:
        out = []
        for blob in vectors:
            v = array("f", blob)
            if sys.byteorder != "little":
                v.byteswap()
            if len(v) != len(q):
                raise ValueError("vector dimensions differ from the query")
            out.append(sum(a * b for a, b in zip(q, v)))
        return out
    matrix = numpy.frombuffer(b"".join(vectors), dtype="<f4")
    if matrix.size != len(q) * len(vectors):
        raise ValueError("vector dimensions differ from the query")
    return (matrix.reshape(len(vectors), len(q)) @ numpy.asarray(q, dtype="<f4")).tolist()
