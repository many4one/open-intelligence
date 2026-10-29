"""Checks of the gold-evaluation workflow (.github/workflows/gold-eval.yml) that decide
whether a run may continue, reuse a previous index or publish its artifacts.

    python scripts/gold_eval_ci.py verify-corpus --documents eval/gold/v1/documents.json --file corpus.tar
    python scripts/gold_eval_ci.py provenance --store DIR --corpus-sha256 SHA --head-sha SHA --out FILE
    python scripts/gold_eval_ci.py check-reuse --previous DIR --store DIR --model-dir DIR --run-id ID
    python scripts/gold_eval_ci.py embed-exit --code N --elapsed SECONDS --limit SECONDS
    python scripts/gold_eval_ci.py determinism RESULTS_1 RESULTS_2
    python scripts/gold_eval_ci.py scan PATH... [--secret-env NAME ...]

- ``verify-corpus``: the downloaded corpus must have the SHA-256 that the gold files
  record for it (``documents.json``, protected by the gold manifest) - not merely the
  checksum list shipped in the same release, which could be replaced together with it.
- ``check-reuse``: a saved semantic index (``documents.sqlite3`` with ``provenance.json``)
  is taken over only if it was written by this workflow in this repository (run id as
  recorded by GitHub), indexes exactly the chunks of the current corpus copy (index
  identity: documents, processing digests, chunk ids, headings and texts), carries vectors
  of exactly the current model (full identity: model, revision, file digest, dimensions,
  prompts, token limit, library, Python, device), every vector is well-formed, and a
  sample of chunks re-embedded now gives the stored vectors. Otherwise embedding starts
  from scratch.
- ``embed-exit``: exit 0 of ``documents embed`` or the stage time limit are expected;
  any other exit code fails the run.
- ``determinism``: the two measurements must be identical (apart from time and file names).
- ``scan``: no credential may appear in an artifact or comment - the values of the given
  environment variables, credential headers, tokens, and URLs with credentials in their
  query. Findings name the file and the kind of finding, never the value.

Only the standard library is needed, except for ``check-reuse`` (the embeddings group).
"""

from __future__ import annotations

import argparse
from array import array
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import sys

FORMAT = "open-intelligence-gold-semantic-index/v1"
WORKFLOW = ".github/workflows/gold-eval.yml"
INDEX = "documents.sqlite3"
PROVENANCE = "provenance.json"
MODEL_IDENTITY = ("model", "revision", "digest", "dimensions", "query_prefix", "document_prefix", "max_tokens",
                  "library", "python", "device")
SAMPLE = 8                      # chunks re-embedded to check the restored vectors
MIN_COSINE = 0.99               # observed differences between CPU types are below 0.005
STAGE_EXITS = (124, 137)        # timeout(1): TERM, and KILL after --kill-after


# -- index identity ---------------------------------------------------------------------------

def _connect(path: Path) -> sqlite3.Connection:
    if not Path(path).is_file():
        raise FileNotFoundError(f"no index at {path}")
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


def index_identity(path: Path) -> dict:
    """What the vectors were computed from: scope, documents with processing digest, and
    every chunk (id, source, position, headings, SHA-256 of the text)."""
    with _connect(path) as db:
        scope = db.execute("SELECT scope FROM partition").fetchone()
        documents = db.execute("SELECT sha256, processing_digest FROM documents ORDER BY sha256").fetchall()
        chunks = [(cid, sha, seq, heading, hashlib.sha256(text.encode("utf-8")).hexdigest())
                  for cid, sha, seq, heading, text in
                  db.execute("SELECT chunk_id, sha256, sequence, heading_path, text FROM chunks ORDER BY chunk_id")]
    digest = hashlib.sha256(json.dumps([scope, documents, chunks], separators=(",", ":")).encode()).hexdigest()
    return {"scope": scope[0] if scope else None, "documents": len(documents), "chunks": len(chunks),
            "digest": digest}


def model_identity(info: dict | None) -> dict | None:
    return {k: info.get(k) for k in MODEL_IDENTITY} if info else None


def stored_model(path: Path) -> dict | None:
    """The full description of the model whose vectors the index holds (None: no vectors)."""
    with _connect(path) as db:
        try:
            row = db.execute("SELECT description FROM embedding_model").fetchone()
        except sqlite3.OperationalError:
            return None
    return json.loads(row[0]) if row else None


def vector_count(path: Path) -> int:
    with _connect(path) as db:
        try:
            return db.execute("SELECT count(*) FROM embeddings").fetchone()[0]
        except sqlite3.OperationalError:
            return 0


def _floats(blob: bytes) -> array:
    values = array("f", blob)
    if sys.byteorder != "little":
        values.byteswap()
    return values


def vector_problems(path: Path, dimensions: int) -> list[str]:
    """Every vector belongs to a chunk, has the model's dimensions, is finite and normalized."""
    problems = []
    with _connect(path) as db:
        orphans = db.execute("SELECT count(*) FROM embeddings e LEFT JOIN chunks c ON c.id = e.chunk "
                             "WHERE c.id IS NULL").fetchone()[0]
        if orphans:
            problems.append(f"{orphans} vectors belong to no chunk")
        bad = 0
        for (blob,) in db.execute("SELECT vector FROM embeddings"):
            if len(blob) != 4 * dimensions:
                bad += 1
                continue
            values = _floats(blob)
            norm = math.fsum(x * x for x in values)
            if not math.isfinite(norm) or abs(math.sqrt(norm) - 1) > 1e-3:
                bad += 1
        if bad:
            problems.append(f"{bad} vectors have wrong dimensions, are not finite or not normalized")
    return problems


def provenance(store: Path, *, corpus_sha256: str, head_sha: str, environ=os.environ) -> dict:
    """Where a saved index comes from and what it holds; saved next to it in the artifact."""
    path = Path(store) / INDEX
    return {"format": FORMAT, "repository": environ.get("GITHUB_REPOSITORY"), "workflow": WORKFLOW,
            "run_id": str(environ.get("GITHUB_RUN_ID", "")), "run_attempt": str(environ.get("GITHUB_RUN_ATTEMPT", "")),
            "head_sha": head_sha, "corpus_sha256": corpus_sha256, "index": index_identity(path),
            "model": model_identity(stored_model(path)), "vectors": vector_count(path)}


def _cosine(a: array, b: array) -> float:
    dot = math.fsum(x * y for x, y in zip(a, b))
    na, nb = math.sqrt(math.fsum(x * x for x in a)), math.sqrt(math.fsum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def check_reuse(previous: Path, store: Path, encoder, *, run_id: str, repository: str, corpus_sha256: str,
                sample: int = SAMPLE, min_cosine: float = MIN_COSINE) -> list[str]:
    """Reasons not to take over the saved index in ``previous`` for the corpus copy in
    ``store`` (empty list: it may be reused). ``encoder`` is the current model."""
    from open_intelligence.documents.embeddings import document_text, pack

    previous, store = Path(previous), Path(store)
    try:
        recorded = json.loads((previous / PROVENANCE).read_text(encoding="utf-8"))
        old, new = index_identity(previous / INDEX), index_identity(store / INDEX)
        model = stored_model(previous / INDEX)
    except (OSError, ValueError, sqlite3.Error) as error:
        return [f"saved index unreadable ({type(error).__name__})"]
    problems = []
    expected = {"format": FORMAT, "repository": repository, "workflow": WORKFLOW, "run_id": str(run_id),
                "corpus_sha256": corpus_sha256}
    for key, value in expected.items():
        if recorded.get(key) != value:
            problems.append(f"provenance: {key} is {recorded.get(key)!r}, expected {value!r}")
    if not (old == new == recorded.get("index")):
        problems.append("index identity differs: the saved index holds other chunks than this corpus copy")
    current = model_identity(encoder.info)
    if model is None or not (model_identity(model) == current == recorded.get("model")):
        problems.append("model identity differs: the saved vectors come from another model or configuration")
    count = vector_count(previous / INDEX)
    if recorded.get("vectors") != count:
        problems.append(f"provenance records {recorded.get('vectors')} vectors, the index holds {count}")
    if problems:
        return problems
    problems += vector_problems(previous / INDEX, int(current["dimensions"]))
    with _connect(previous / INDEX) as db:
        rows = db.execute("SELECT c.chunk_id, c.heading_path, c.text, e.vector FROM embeddings e "
                          "JOIN chunks c ON c.id = e.chunk ORDER BY c.chunk_id").fetchall()
    picked = rows[::max(1, len(rows) // sample)][:sample] if rows else []
    if picked:
        fresh = encoder.encode_documents([document_text(heading, text) for _, heading, text, _ in picked])
        for (chunk_id, _, _, blob), vector in zip(picked, fresh):
            cosine = _cosine(_floats(blob), _floats(pack(vector)))
            if cosine < min_cosine:
                problems.append(f"re-embedded chunk {chunk_id[:12]} differs from its saved vector "
                                f"(cosine {cosine:.4f} < {min_cosine})")
    return problems


# -- frozen corpus ------------------------------------------------------------------------------

def pinned_corpus(documents: Path) -> str:
    """The one corpus SHA-256 that every labelled document's text original refers to."""
    data = json.loads(Path(documents).read_text(encoding="utf-8"))
    digests = {((d.get("text_original") or {}).get("corpus") or {}).get("sha256") for d in data["documents"]}
    if len(digests) != 1 or not re.fullmatch(r"[0-9a-f]{64}", str(next(iter(digests)))):
        raise ValueError("documents.json must refer to exactly one corpus SHA-256")
    return digests.pop()


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


# -- run outcome ------------------------------------------------------------------------------

def embed_exit(code: int, elapsed: float, limit: float) -> str:
    """``complete``-or-progress (0), ``stage`` (the stage time limit ended the run) or ``error``."""
    if code == 0:
        return "ok"
    if code in STAGE_EXITS and elapsed >= limit - 1:
        return "stage"
    return "error"


def comparable(result: dict) -> dict:
    result = json.loads(json.dumps(result))
    result.pop("created_at", None)
    for r in (result.get("inputs") or {}).get("rankings") or []:
        r.pop("file", None)
    return result


def determinism(a: dict, b: dict) -> list[str]:
    """Top-level parts in which two measurements differ (empty: identical)."""
    a, b = comparable(a), comparable(b)
    return sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))


# -- secrets ------------------------------------------------------------------------------------

PATTERNS = {
    "credential header": re.compile(r"(?im)\b(proxy-authorization|authorization|x-api-key|api-key|cookie)\s*[:=]\s*\S"),
    "credential scheme": re.compile(r"\b(ApiKey|Bearer|Basic|Token)\s+[A-Za-z0-9._~+/=-]{16,}"),
    "GitHub token": re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})"),
    "OpenAI key": re.compile(r"\bsk-[A-Za-z0-9_-]{20,}"),
    "credential in URL": re.compile(r"(?i)\bhttps?://[^\s\"'<>]*[?&](api[_-]?key|apikey|access_token|token|key|sig|"
                                    r"signature|x-amz-signature|x-amz-credential|password|secret)="),
    "password in URL": re.compile(r"(?i)\bhttps?://[^\s/\"'<>:@]+:[^\s/\"'<>@]+@"),
}
MIN_SECRET = 8                  # shorter values would match ordinary text


def scan(paths: list[Path], secrets: list[str]) -> list[tuple[str, str]]:
    """(file, kind) of every finding in the files under ``paths``: a secret value anywhere
    (also in binary files), credential patterns in files that are text."""
    values = [s.encode() for s in secrets if s and len(s) >= MIN_SECRET]
    findings = []
    files = sorted(f for p in map(Path, paths) for f in ([p] if p.is_file() else p.rglob("*")) if f.is_file())
    for file in files:
        data = file.read_bytes()
        if any(v in data for v in values):
            findings.append((str(file), "secret value"))
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            continue
        findings += [(str(file), kind) for kind, pattern in PATTERNS.items() if pattern.search(text)]
    return findings


# -- command line -----------------------------------------------------------------------------

def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("verify-corpus")
    p.add_argument("--documents", required=True)
    p.add_argument("--file", required=True)
    p = sub.add_parser("provenance")
    p.add_argument("--store", required=True)
    p.add_argument("--corpus-sha256", required=True)
    p.add_argument("--head-sha", required=True)
    p.add_argument("--out", required=True)
    p = sub.add_parser("check-reuse")
    p.add_argument("--previous", required=True)
    p.add_argument("--store", required=True)
    p.add_argument("--model-dir", required=True)
    p.add_argument("--run-id", required=True, help="the run that uploaded the artifact, as reported by GitHub")
    p.add_argument("--corpus-sha256", required=True)
    p = sub.add_parser("embed-exit")
    p.add_argument("--code", type=int, required=True)
    p.add_argument("--elapsed", type=float, required=True)
    p.add_argument("--limit", type=float, required=True)
    p = sub.add_parser("determinism")
    p.add_argument("results", nargs=2)
    p = sub.add_parser("scan")
    p.add_argument("paths", nargs="+")
    p.add_argument("--secret-env", action="append", default=[], help="environment variable holding a secret")
    args = parser.parse_args(argv)

    if args.command == "verify-corpus":
        expected, actual = pinned_corpus(Path(args.documents)), file_sha256(Path(args.file))
        print(f"corpus: SHA-256 {actual[:16]}, {'as pinned' if actual == expected else 'NOT the pinned ' + expected[:16]}")
        return 0 if actual == expected else 1
    if args.command == "provenance":
        record = provenance(Path(args.store), corpus_sha256=args.corpus_sha256, head_sha=args.head_sha)
        Path(args.out).write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
        print(f"provenance: run {record['run_id']}, {record['vectors']} of {record['index']['chunks']} chunks "
              f"have vectors, index {record['index']['digest'][:16]}")
        return 0
    if args.command == "check-reuse":
        from open_intelligence.documents.embeddings import Encoder

        problems = check_reuse(Path(args.previous), Path(args.store), Encoder(args.model_dir, device="cpu"),
                               run_id=args.run_id, repository=os.environ.get("GITHUB_REPOSITORY", ""),
                               corpus_sha256=args.corpus_sha256)
        print("previous stage: " + ("reusable" if not problems else "not reused - " + "; ".join(problems)))
        return 0 if not problems else 1
    if args.command == "embed-exit":
        outcome = embed_exit(args.code, args.elapsed, args.limit)
        print(f"embedding exit {args.code} after {args.elapsed:.0f} s: {outcome}")
        return 0 if outcome != "error" else 1
    if args.command == "determinism":
        a, b = (json.loads(Path(p).read_text(encoding="utf-8")) for p in args.results)
        differ = determinism(a, b)
        print("determinism: identical results" if not differ else f"determinism: RESULTS DIFFER in {', '.join(differ)}")
        return 0 if not differ else 1
    findings = scan([Path(p) for p in args.paths], [os.environ.get(name, "") for name in args.secret_env])
    for file, kind in findings:
        print(f"credential check: {kind} in {file}", file=sys.stderr)
    print(f"credential check: {len(findings)} findings")
    return 0 if not findings else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
