"""Checks of the gold-evaluation workflow (.github/workflows/gold-eval.yml) that decide
whether a run may continue, reuse a previous index or publish its artifacts.

    python scripts/gold_eval_ci.py verify-corpus --documents eval/gold/v1/documents.json --file corpus.tar
    python scripts/gold_eval_ci.py provenance --store DIR --corpus-sha256 SHA --head-sha SHA --out FILE
    python scripts/gold_eval_ci.py check-reuse --previous DIR --store DIR --model-dir DIR --run-id ID
    python scripts/gold_eval_ci.py check-seed --seed-dir DIR --anchor eval/baselines/TAG.json --store DIR \
        --model-dir DIR --documents eval/gold/v1/documents.json --corpus-sha256 SHA --out REPORT.json
    python scripts/gold_eval_ci.py embed-exit --code N --elapsed SECONDS --limit SECONDS
    python scripts/gold_eval_ci.py determinism RESULTS_1 RESULTS_2 [--rankings-dir DIR]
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
- ``check-seed``: the frozen baseline index of the M0 release (PR #56) as the semantic
  index: release assets against the committed anchor, then corpus, every snapshot row
  (documents with processing configuration, captures, chunk ids and contents), the full
  model profile and the vectors (complete, well-formed, re-embedded sample). All checks
  are written to a report; the index is used only if every check passes.
- ``embed-exit``: exit 0 of ``documents embed`` or the stage time limit are expected;
  any other exit code fails the run.
- ``determinism``: the two measurements must be identical (apart from time and file names).
  With ``--rankings-dir`` the rankings files they recorded are read from there; each must
  have its recorded SHA-256, and their contents apart from the run's ``timing`` must agree
  (each run writes its own full-text rankings file, so the file digests alone differ).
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
    return problems + sample_problems(previous / INDEX, encoder, sample=sample, min_cosine=min_cosine)[0]


def sample_problems(path: Path, encoder, *, sample: int = SAMPLE, min_cosine: float = MIN_COSINE) -> tuple[list, list]:
    """(problems, cosines): ``sample`` chunks spread over the index, embedded again now with
    ``encoder`` and compared with their stored vectors."""
    from open_intelligence.documents.embeddings import document_text, pack

    with _connect(path) as db:
        rows = db.execute("SELECT c.chunk_id, c.heading_path, c.text, e.vector FROM embeddings e "
                          "JOIN chunks c ON c.id = e.chunk ORDER BY c.chunk_id").fetchall()
    picked = rows[::max(1, len(rows) // sample)][:sample] if rows else []
    problems, cosines = [], []
    if picked:
        fresh = encoder.encode_documents([document_text(heading, text) for _, heading, text, _ in picked])
        for (chunk_id, _, _, blob), vector in zip(picked, fresh):
            cosine = _cosine(_floats(blob), _floats(pack(vector)))
            cosines.append(round(cosine, 6))
            if cosine < min_cosine:
                problems.append(f"re-embedded chunk {chunk_id[:12]} differs from its saved vector "
                                f"(cosine {cosine:.4f} < {min_cosine})")
    return problems, cosines


# -- seed: the frozen baseline index of another PR (M0 release) -------------------------------

SEED_ASSETS = ("qwen-index.sqlite3", "oi-embedding.json", "manifest.json", "comparability.json", "coverage.json")
SNAPSHOT_TABLES = {"partition": "SELECT * FROM partition", "documents": "SELECT * FROM documents ORDER BY sha256",
                   "captures": "SELECT * FROM captures ORDER BY sha256, retrieval_id",
                   "chunks": "SELECT chunk_id, sha256, sequence, text, headings, heading_path, pages, kinds, text_start, "
                             "text_end, byte_start, byte_end FROM chunks ORDER BY chunk_id"}


def _rows_digest(rows) -> str:
    return hashlib.sha256(json.dumps(rows, separators=(",", ":"), default=str).encode()).hexdigest()


def search_index_diagnostics(path: Path) -> dict:
    """Read-only fingerprints for comparing searches, separate from release identity contracts.

    Include SQLite row ids (semantic ties), processing/capture rows, and exact vector bytes.
    No source contents or capture metadata are exported by these fingerprints.
    """
    if not path.is_file():
        return {"exists": False}
    with _connect(path) as db:
        db.execute("BEGIN")
        snapshots = {table: _rows_digest(db.execute(sql).fetchall()) for table, sql in SNAPSHOT_TABLES.items()}
        row_ids = _rows_digest(db.execute("SELECT id, chunk_id FROM chunks ORDER BY id").fetchall())
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        vectors = db.execute("SELECT e.chunk, c.chunk_id, e.vector FROM embeddings e LEFT JOIN chunks c "
                             "ON c.id = e.chunk ORDER BY e.chunk").fetchall() if "embeddings" in tables else []
        model = db.execute("SELECT model, digest, dimensions, description FROM embedding_model").fetchall() \
            if "embedding_model" in tables else []
    return {"exists": True, "snapshot_tables": snapshots, "chunk_row_ids": row_ids,
            "vectors": {"count": len(vectors), "sha256": _rows_digest(
                [(row, cid, hashlib.sha256(blob).hexdigest()) for row, cid, blob in vectors])},
            "model": [{"model": m, "digest": d, "dimensions": n, "description": json.loads(desc)}
                      for m, d, n, desc in model]}


def check_seed(seed_dir: Path, store: Path, encoder, *, anchor: dict, corpus_sha256: str, pinned_corpus_sha256: str,
               known_model=None, sample: int = SAMPLE, min_cosine: float = MIN_COSINE) -> dict:
    """Whether the frozen baseline index in ``seed_dir`` (release assets) may be used as the
    semantic index of the corpus copy in ``store``. Every check is recorded with what was
    expected and found; ``ok`` only if all pass. The anchor check is only the first: the
    corpus, every row of the extraction/chunking snapshot (documents with their processing
    configuration, captures, chunk ids and contents), the full model profile (model,
    revision, file digest, dimensions, prefixes, token limit, library, Python, device) and
    the vectors (complete, well-formed, a re-embedded sample) must match too."""
    from open_intelligence.documents.embeddings import manifest_digest

    seed_dir, checks = Path(seed_dir), []

    def check(name, ok, expected, found, detail=""):
        checks.append({"check": name, "ok": bool(ok), "expected": expected, "found": found, "detail": detail})

    index, model_manifest = seed_dir / "qwen-index.sqlite3", seed_dir / "oi-embedding.json"
    found = {n: file_sha256(seed_dir / n) if (seed_dir / n).is_file() else None for n in SEED_ASSETS}
    expected = {n: anchor["assets_sha256"].get(n) for n in SEED_ASSETS}
    check("release assets against the committed anchor", found == expected and None not in found.values(),
          expected, found)
    sums = seed_dir / "SHA256SUMS"
    check("SHA256SUMS against the anchor", sums.is_file() and file_sha256(sums) == anchor["sha256sums_sha256"],
          anchor["sha256sums_sha256"], file_sha256(sums) if sums.is_file() else None)
    check("corpus: anchor, gold files and downloaded corpus.tar",
          anchor["corpus"]["corpus_tar_sha256"] == pinned_corpus_sha256 == corpus_sha256,
          pinned_corpus_sha256, {"anchor": anchor["corpus"]["corpus_tar_sha256"], "corpus.tar": corpus_sha256})
    if not (index.is_file() and model_manifest.is_file()):
        return {"ok": False, "checks": checks}
    with _connect(index) as seed, _connect(Path(store) / INDEX) as copy:
        for table, sql in SNAPSHOT_TABLES.items():
            a, b = seed.execute(sql).fetchall(), copy.execute(sql).fetchall()
            check(f"snapshot table {table} (every row and column)", a == b, {"rows": len(b), "digest": _rows_digest(b)},
                  {"rows": len(a), "digest": _rows_digest(a)})
        config = "SELECT DISTINCT configuration, processing_digest, engine, engine_version FROM documents ORDER BY 1, 2, 3, 4"
        a, b = seed.execute(config).fetchall(), copy.execute(config).fetchall()
        check("processing configuration (configuration, processing digest, engine, version)", a == b,
              [list(r) for r in b], [list(r) for r in a])
        check("index schema version", seed.execute("PRAGMA user_version").fetchone() ==
              copy.execute("PRAGMA user_version").fetchone(), copy.execute("PRAGMA user_version").fetchone()[0],
              seed.execute("PRAGMA user_version").fetchone()[0])
        profiles = seed.execute("SELECT model, digest, dimensions, description FROM embedding_model").fetchall()
        chunks = seed.execute("SELECT count(*) FROM chunks").fetchone()[0]
        per_chunk = seed.execute("SELECT count(*) FROM chunks c LEFT JOIN embeddings e ON e.chunk = c.id "
                                 "GROUP BY c.id HAVING count(e.chunk) != 1").fetchall()
    check("exactly one embedding profile", len(profiles) == 1, 1, len(profiles))
    if len(profiles) != 1:
        return {"ok": False, "checks": checks}
    model, digest, dimensions, description = profiles[0]
    stored = json.loads(description)
    current = model_identity(encoder.info)
    check("full model profile of the stored vectors equals the current model",
          model_identity(stored) == current and (model, digest, dimensions) ==
          (current["model"], current["digest"], current["dimensions"]), current, model_identity(stored))
    release_files = manifest_digest(json.loads(model_manifest.read_text(encoding="utf-8"))["files"])
    check("model files: release manifest, current model directory, anchor",
          release_files == current["digest"] == anchor["model"]["files_digest"] == digest,
          anchor["model"]["files_digest"], {"release manifest": release_files, "current": current["digest"],
                                            "index": digest})
    check("model revision and dimensions against the anchor",
          stored.get("revision") == anchor["model"]["revision"] and stored.get("model") == anchor["model"]["name"]
          and dimensions == anchor["model"]["dimensions"],
          {k: anchor["model"][k] for k in ("name", "revision", "dimensions")},
          {"name": stored.get("model"), "revision": stored.get("revision"), "dimensions": dimensions})
    if known_model is not None:
        check("prefixes and revision as configured for this model (KNOWN_MODELS)",
              stored.get("query_prefix") == known_model.query_prefix
              and stored.get("document_prefix") == known_model.document_prefix
              and str(stored.get("revision", "")).startswith(known_model.revision or ""),
              {"query_prefix": known_model.query_prefix, "document_prefix": known_model.document_prefix,
               "revision": known_model.revision},
              {k: stored.get(k) for k in ("query_prefix", "document_prefix", "revision")})
    problems = vector_problems(index, int(dimensions))
    check("vectors: exactly one per chunk, dimensions, finite, normalized", not problems and not per_chunk,
          {"chunks": chunks}, {"chunks without exactly one vector": len(per_chunk), "problems": problems})
    resampled, cosines = sample_problems(index, encoder, sample=sample, min_cosine=min_cosine)
    check(f"{len(cosines)} chunks embedded again on this runner", cosines and not resampled,
          f"cosine >= {min_cosine}", cosines, "; ".join(resampled))
    return {"ok": all(c["ok"] for c in checks), "checks": checks,
            "seed": {"tag": anchor["tag"], "release_id": anchor["release_id"], "source_run": anchor["source_run"],
                     "source_commit": anchor["source_commit"], "anchor_sha256s": anchor["assets_sha256"]}}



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


RANKINGS_VOLATILE = ("timing",)   # what compare_search.py records about the run, not about the ranking


def comparable(result: dict, *, rankings_checked: bool = False) -> dict:
    """The measurement without what differs between two runs on the same inputs: the time
    and the rankings' file names. The rankings' file digests are left out only when the
    files themselves were compared (``rankings_checked``): each run writes its own full-text
    rankings file, whose ``timing`` makes the digest differ even when the rankings agree."""
    result = json.loads(json.dumps(result))
    result.pop("created_at", None)
    for r in (result.get("inputs") or {}).get("rankings") or []:
        r.pop("file", None)
        if rankings_checked:
            r.pop("sha256", None)
    return result


def rankings_content(result: dict, directory: Path) -> tuple[list, list[str]]:
    """The rankings a measurement used, read from ``directory`` by the file names it recorded:
    each file must have the SHA-256 recorded for it (it is the measured one). Returns the
    contents without the run's ``timing`` and the problems (missing file, other digest)."""
    contents, problems = [], []
    for entry in (result.get("inputs") or {}).get("rankings") or []:
        name, recorded = entry.get("file"), entry.get("sha256")
        path = Path(directory) / name if name and Path(name).name == name else None
        if path is None or not path.is_file():
            problems.append(f"rankings file {name!r} not found in {directory}")
            continue
        if not recorded or file_sha256(path) != recorded:
            problems.append(f"rankings file {name} is not the one the measurement recorded")
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        contents.append({k: v for k, v in data.items() if k not in RANKINGS_VOLATILE})
    return contents, problems


def determinism(a: dict, b: dict, *, rankings_dir: Path | None = None) -> list[str]:
    """Top-level parts in which two measurements differ (empty: identical). Without
    ``rankings_dir`` the rankings' file digests must be equal. With it, both measurements'
    rankings files are read from there, must be the recorded ones (SHA-256), and their
    contents apart from ``timing`` must be equal; a difference is reported as ``rankings``."""
    differ = set()
    if rankings_dir is not None:
        (ra, pa), (rb, pb) = rankings_content(a, rankings_dir), rankings_content(b, rankings_dir)
        if pa or pb or ra != rb:
            differ.add("rankings")
    a = comparable(a, rankings_checked=rankings_dir is not None)
    b = comparable(b, rankings_checked=rankings_dir is not None)
    return sorted(differ | {k for k in set(a) | set(b) if a.get(k) != b.get(k)})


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
    p = sub.add_parser("check-seed")
    p.add_argument("--seed-dir", required=True, help="the downloaded release assets")
    p.add_argument("--anchor", required=True, help="eval/baselines/<tag>.json")
    p.add_argument("--store", required=True)
    p.add_argument("--model-dir", required=True)
    p.add_argument("--documents", required=True, help="eval/gold/v1/documents.json (pinned corpus)")
    p.add_argument("--corpus-sha256", required=True)
    p.add_argument("--out", required=True)
    p = sub.add_parser("determinism")
    p.add_argument("results", nargs=2)
    p.add_argument("--rankings-dir", help="directory with the rankings files both measurements recorded")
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
    if args.command == "check-seed":
        from open_intelligence.documents.embeddings import KNOWN_MODELS, Encoder

        anchor = json.loads(Path(args.anchor).read_text(encoding="utf-8"))
        encoder = Encoder(args.model_dir, device="cpu")
        report = check_seed(Path(args.seed_dir), Path(args.store), encoder, anchor=anchor,
                            corpus_sha256=args.corpus_sha256, pinned_corpus_sha256=pinned_corpus(Path(args.documents)),
                            known_model=KNOWN_MODELS.get(encoder.info["model"]))
        Path(args.out).write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        for c in report["checks"]:
            print(f"seed check: {'PASS' if c['ok'] else 'FAIL'} - {c['check']}"
                  + ("" if c["ok"] else f" (expected {json.dumps(c['expected'], ensure_ascii=False)[:300]}, found "
                                        f"{json.dumps(c['found'], ensure_ascii=False)[:300]}) {c['detail']}"))
        print("seed: " + ("all checks passed, the frozen index is used" if report["ok"] else
                          "NOT used - see the failed checks"))
        return 0 if report["ok"] else 1
    if args.command == "embed-exit":
        outcome = embed_exit(args.code, args.elapsed, args.limit)
        print(f"embedding exit {args.code} after {args.elapsed:.0f} s: {outcome}")
        return 0 if outcome != "error" else 1
    if args.command == "determinism":
        a, b = (json.loads(Path(p).read_text(encoding="utf-8")) for p in args.results)
        differ = determinism(a, b, rankings_dir=Path(args.rankings_dir) if args.rankings_dir else None)
        print("determinism: identical results" if not differ else f"determinism: RESULTS DIFFER in {', '.join(differ)}")
        return 0 if not differ else 1
    findings = scan([Path(p) for p in args.paths], [os.environ.get(name, "") for name in args.secret_env])
    for file, kind in findings:
        print(f"credential check: {kind} in {file}", file=sys.stderr)
    print(f"credential check: {len(findings)} findings")
    return 0 if not findings else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
