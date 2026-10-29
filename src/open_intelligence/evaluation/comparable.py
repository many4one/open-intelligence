"""Comparability of evaluation variants (plan docs/plans/model-evaluation.md, step M0).

An evaluation variant is a copy of the document index of one frozen snapshot, with the
vectors of one embedding profile. Before variants are compared, this module proves from
the index files themselves:

- the same chunks (ids, positions, text digests, headings, pages, kinds, text and byte
  ranges) and the same documents and captures, i.e. nothing was re-extracted or
  re-chunked;
- complete vector coverage: every chunk has exactly one vector, of the profile's
  dimension, finite and normalized; no vector without a chunk;
- digests of the shared inputs (questions, gold manifest) and of the retrieval
  parameters, so that a report states exactly what was compared.

Indexes are opened read-only. Vector digests are computed over the canonically stored
bytes (float32 little-endian, ordered by chunk id), never over an API response.
"""

from __future__ import annotations

from array import array
from hashlib import sha256
import json
import math
from pathlib import Path
import sqlite3
import sys

FORMAT = "open-intelligence/evaluation-comparability/v1"
NORM_TOLERANCE = 1e-5          # float32 L2 normalization


class ComparabilityError(Exception):
    pass


def canonical(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def digest(value) -> str:
    return sha256(canonical(value).encode()).hexdigest()


def file_sha256(path) -> str:
    h = sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _open(path) -> sqlite3.Connection:
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ComparabilityError(f"index not found (or a symbolic link): {path}")
    return sqlite3.connect(f"file:{path.resolve()}?mode=ro", uri=True)


def snapshot(path) -> dict:
    """Digests of everything that extraction and chunking produced in one index."""
    with _open(path) as db:
        chunks = [[r[0], r[1], r[2], sha256(r[3].encode()).hexdigest(), *r[4:]] for r in db.execute(
            "SELECT chunk_id, sha256, sequence, text, heading_path, headings, pages, kinds, text_start, text_end, "
            "byte_start, byte_end FROM chunks ORDER BY chunk_id")]
        documents = [list(r) for r in db.execute("SELECT * FROM documents ORDER BY sha256")]
        captures = [list(r) for r in db.execute("SELECT * FROM captures ORDER BY sha256, retrieval_id")]
        scope = db.execute("SELECT scope FROM partition").fetchone()
    return {"chunks": len(chunks), "documents": len(documents), "captures": len(captures),
            "scope": scope[0] if scope else None, "chunks_digest": digest(chunks),
            "documents_digest": digest(documents), "captures_digest": digest(captures)}


def _floats(blob: bytes) -> array:
    values = array("f")
    values.frombytes(blob)
    if sys.byteorder != "little":
        values.byteswap()
    return values


def coverage(path, *, dimensions: int | None = None) -> dict:
    """Vector coverage of one index: model, counts, problems and the vector digest."""
    with _open(path) as db:
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        if "embeddings" not in tables:
            return {"model": None, "complete": False, "problem": "index has no embedding tables"}
        model = db.execute("SELECT model, digest, dimensions, description FROM embedding_model").fetchone()
        chunks = db.execute("SELECT count(*) FROM chunks").fetchone()[0]
        missing = db.execute("SELECT count(*) FROM chunks c LEFT JOIN embeddings e ON e.chunk = c.id "
                             "WHERE e.chunk IS NULL").fetchone()[0]
        orphans = db.execute("SELECT count(*) FROM embeddings e LEFT JOIN chunks c ON c.id = e.chunk "
                             "WHERE c.id IS NULL").fetchone()[0]
        rows = db.execute("SELECT c.chunk_id, e.vector FROM embeddings e JOIN chunks c ON c.id = e.chunk "
                          "ORDER BY c.chunk_id").fetchall()
    expected = dimensions or (model[2] if model else None)
    h, wrong, non_finite, bad_norm = sha256(), 0, 0, 0
    for chunk_id, blob in rows:
        h.update(chunk_id.encode() + b"\0" + blob)
        if expected is None or len(blob) != 4 * expected:
            wrong += 1
            continue
        values = _floats(blob)
        if not all(math.isfinite(x) for x in values):
            non_finite += 1
            continue
        if abs(math.sqrt(sum(x * x for x in values)) - 1.0) > NORM_TOLERANCE:
            bad_norm += 1
    result = {"model": model[0] if model else None, "model_digest": model[1] if model else None,
              "dimensions": expected, "chunks": chunks, "vectors": len(rows), "missing": missing,
              "orphans": orphans, "wrong_dimensions": wrong, "non_finite": non_finite, "not_normalized": bad_norm,
              "vectors_digest": h.hexdigest() if rows else None}
    result["complete"] = bool(model) and bool(chunks) and not (missing or orphans or wrong or non_finite or bad_norm)
    if model and dimensions is not None and model[2] != dimensions:
        result["complete"], result["problem"] = False, f"index model has {model[2]} dimensions, expected {dimensions}"
    return result


def retrieval_parameters(*, limit: int, modes, commit: str | None) -> dict:
    """The retrieval settings that define a comparison (taken from the code, not typed in)."""
    from open_intelligence.documents import service
    from open_intelligence.documents.index import STOPWORDS
    params = {"modes": sorted(modes), "limit": limit, "rrf_k": service.RRF_K, "candidates": service.CANDIDATES,
              "scan_limit": service.SCAN_LIMIT, "stopwords_sha256": digest(sorted(STOPWORDS)), "code_commit": commit}
    return {**params, "digest": digest(params)}


def verify(baseline, candidate, *, questions=None, gold=None, limit: int = 50, modes=(), commit=None,
           dimensions: int | None = None) -> dict:
    """Comparability report of a candidate index against the baseline index (``ok`` only
    if the snapshots are identical and the candidate's vectors are complete)."""
    base, cand = snapshot(baseline), snapshot(candidate)
    checks = [{"check": key, "baseline": base[key], "candidate": cand[key], "equal": base[key] == cand[key]}
              for key in ("scope", "documents", "captures", "chunks", "documents_digest", "captures_digest",
                          "chunks_digest")]
    vectors = coverage(candidate, dimensions=dimensions)
    checks.append({"check": "candidate_vectors_complete", "candidate": vectors, "equal": vectors["complete"]})
    shared = {}
    if questions:
        shared["questions_sha256"] = file_sha256(questions)
    if gold:
        manifest = Path(gold) / "MANIFEST.sha256"
        shared["gold_manifest_sha256"] = file_sha256(manifest) if manifest.is_file() else None
        if shared["gold_manifest_sha256"] is None:
            checks.append({"check": "gold_manifest", "candidate": None, "equal": False})
    report = {"format": FORMAT, "baseline": {"path": Path(baseline).name, **base},
              "candidate": {"path": Path(candidate).name, **cand}, "shared_inputs": shared,
              "retrieval": retrieval_parameters(limit=limit, modes=modes, commit=commit), "checks": checks}
    report["ok"] = all(c["equal"] for c in checks)
    return report


def _score(entry: dict):
    scores = entry.get("scores") or {}
    for key in ("rrf", "cosine", "bm25"):
        if isinstance(scores.get(key), (int, float)):
            return float(scores[key])
    return None


def compare_rankings(saved: dict, recomputed: dict, *, k: int = 10) -> dict:
    """Rankings of ``scripts/compare_search.py`` output files, per question and mode:
    identical order, the overlap of the top ``k``, and the largest score difference of
    chunks present in both (to tell floating-point differences from real changes).
    Two empty rankings are identical; the files as a whole must hold at least one result."""
    out, identical, results = {}, True, 0
    questions = sorted(set(saved.get("rankings", {})) | set(recomputed.get("rankings", {})))
    for qid in questions:
        a, b = saved.get("rankings", {}).get(qid, {}), recomputed.get("rankings", {}).get(qid, {})
        for mode in sorted(set(a) | set(b)):
            rows_a = [r for r in a.get(mode) or [] if isinstance(r, dict)]
            rows_b = [r for r in b.get(mode) or [] if isinstance(r, dict)]
            ids_a, ids_b = [r["chunk_id"] for r in rows_a], [r["chunk_id"] for r in rows_b]
            results += len(ids_a)
            same = ids_a == ids_b and isinstance(a.get(mode), list) and isinstance(b.get(mode), list)
            identical &= same
            score_b = {r["chunk_id"]: _score(r) for r in rows_b}
            deltas = [abs(_score(r) - score_b[r["chunk_id"]]) for r in rows_a
                      if r["chunk_id"] in score_b and _score(r) is not None and score_b[r["chunk_id"]] is not None]
            out[f"{qid}/{mode}"] = {"identical": same, "length": [len(ids_a), len(ids_b)],
                                    f"top{k}_same_set": set(ids_a[:k]) == set(ids_b[:k]),
                                    f"top{k}_overlap": len(set(ids_a[:k]) & set(ids_b[:k])),
                                    "first_difference": next((i + 1 for i, (x, y) in enumerate(zip(ids_a, ids_b))
                                                              if x != y), None),
                                    "max_score_difference": max(deltas) if deltas else None}
    return {"identical": identical and results > 0, "rankings": out}
