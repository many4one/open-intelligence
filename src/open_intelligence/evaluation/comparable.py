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
    """Digests of everything that extraction and chunking produced in one index, plus its
    scope and the providers of its captures (to check that nothing private is in it)."""
    with _open(path) as db:
        chunks = [[r[0], r[1], r[2], sha256(r[3].encode()).hexdigest(), *r[4:]] for r in db.execute(
            "SELECT chunk_id, sha256, sequence, text, heading_path, headings, pages, kinds, text_start, text_end, "
            "byte_start, byte_end FROM chunks ORDER BY chunk_id")]
        documents = [list(r) for r in db.execute("SELECT * FROM documents ORDER BY sha256")]
        captures = [list(r) for r in db.execute("SELECT * FROM captures ORDER BY sha256, retrieval_id")]
        scope = db.execute("SELECT scope FROM partition").fetchone()
        providers = sorted({r[0] for r in db.execute("SELECT DISTINCT provider FROM captures")})
    return {"chunks": len(chunks), "documents": len(documents), "captures": len(captures),
            "scope": scope[0] if scope else None, "providers": providers, "chunks_digest": digest(chunks),
            "documents_digest": digest(documents), "captures_digest": digest(captures)}


def _floats(blob: bytes) -> array:
    values = array("f")
    values.frombytes(blob)
    if sys.byteorder != "little":
        values.byteswap()
    return values


def coverage(path, *, dimensions: int | None = None) -> dict:
    """Vector coverage of one index. ``complete`` only if there is exactly one embedding
    profile with readable metadata, exactly one vector per chunk (``vectors == chunks``),
    none without a chunk, all of the profile's dimension, finite and normalized."""
    problems = []
    with _open(path) as db:
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        if not {"embeddings", "embedding_model"} <= tables:
            return {"model": None, "complete": False, "problems": ["index has no embedding tables"]}
        models = db.execute("SELECT model, digest, dimensions, description FROM embedding_model").fetchall()
        chunks = db.execute("SELECT count(*) FROM chunks").fetchone()[0]
        missing = db.execute("SELECT count(*) FROM chunks c LEFT JOIN embeddings e ON e.chunk = c.id "
                             "WHERE e.chunk IS NULL").fetchone()[0]
        orphans = db.execute("SELECT count(*) FROM embeddings e LEFT JOIN chunks c ON c.id = e.chunk "
                             "WHERE c.id IS NULL").fetchone()[0]
        per_chunk = db.execute("SELECT count(*) FROM (SELECT chunk FROM embeddings GROUP BY chunk "
                               "HAVING count(*) > 1)").fetchone()[0]
        rows = db.execute("SELECT c.chunk_id, e.vector FROM embeddings e JOIN chunks c ON c.id = e.chunk "
                          "ORDER BY c.chunk_id").fetchall()
    model = models[0] if len(models) == 1 else None
    if len(models) != 1:
        problems.append(f"{len(models)} embedding profiles in the index, expected exactly one")
    description = None
    if model:
        try:
            description = json.loads(model[3])
            if not isinstance(description, dict) or description.get("model") != model[0] or \
                    description.get("dimensions") != model[2]:
                problems.append("embedding profile metadata does not match its model or dimensions")
        except (TypeError, ValueError):
            problems.append("embedding profile metadata is not valid JSON")
        if dimensions is not None and model[2] != dimensions:
            problems.append(f"index profile has {model[2]} dimensions, expected {dimensions}")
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
    for name, count in (("chunks without a vector", missing), ("vectors without a chunk", orphans),
                        ("chunks with more than one vector", per_chunk), ("vectors of the wrong dimension", wrong),
                        ("vectors with non-finite values", non_finite), ("vectors not normalized", bad_norm)):
        if count:
            problems.append(f"{count} {name}")
    if not chunks:
        problems.append("index has no chunks")
    if len(rows) != chunks:
        problems.append(f"{len(rows)} vectors for {chunks} chunks")
    return {"model": model[0] if model else None, "model_digest": model[1] if model else None,
            "model_description": description, "dimensions": expected, "chunks": chunks, "vectors": len(rows),
            "missing": missing, "orphans": orphans, "duplicates": per_chunk, "wrong_dimensions": wrong,
            "non_finite": non_finite, "not_normalized": bad_norm, "vectors_digest": h.hexdigest() if rows else None,
            "problems": problems, "complete": not problems}


def retrieval_parameters(*, limit: int, modes) -> dict:
    """The retrieval settings that define a comparison (taken from the code, not typed in).
    The code commit is reported separately: it identifies a run, not the comparison."""
    from open_intelligence.documents import service
    from open_intelligence.documents.index import STOPWORDS
    params = {"modes": sorted(modes), "limit": limit, "rrf_k": service.RRF_K, "candidates": service.CANDIDATES,
              "scan_limit": service.SCAN_LIMIT, "stopwords_sha256": digest(sorted(STOPWORDS))}
    return {**params, "digest": digest(params)}


BASELINE_ROLES = ("snapshot", "embedded")


def _report(baseline, candidate, *, baseline_role, questions, gold, limit, modes, commit, dimensions,
            baseline_dimensions=None) -> dict:
    if baseline_role not in BASELINE_ROLES:
        raise ComparabilityError(f"baseline role must be one of {', '.join(BASELINE_ROLES)}")
    if not (questions and gold and modes and limit and commit and dimensions):
        raise ComparabilityError("questions, gold, modes, limit, commit and dimensions are all required")
    manifest = Path(gold) / "MANIFEST.sha256"
    if not Path(questions).is_file() or not manifest.is_file():
        raise ComparabilityError("questions file or gold manifest not found")
    base, cand = snapshot(baseline), snapshot(candidate)
    checks = [{"check": key, "baseline": base[key], "candidate": cand[key], "equal": base[key] == cand[key]}
              for key in ("scope", "providers", "documents", "captures", "chunks", "documents_digest",
                          "captures_digest", "chunks_digest")]
    if baseline_role == "embedded":           # two embedded indexes: the baseline's vectors must be complete too
        own = coverage(baseline, dimensions=baseline_dimensions)
        checks.append({"check": "baseline_vectors_complete", "baseline": own, "equal": own["complete"]})
    vectors = coverage(candidate, dimensions=dimensions)
    checks.append({"check": "candidate_vectors_complete", "candidate": vectors, "equal": vectors["complete"]})
    return {"format": FORMAT, "baseline_role": baseline_role, "baseline": {"path": Path(baseline).name, **base},
            "candidate": {"path": Path(candidate).name, **cand},
            "shared_inputs": {"questions_sha256": file_sha256(questions), "gold_manifest_sha256": file_sha256(manifest)},
            "retrieval": retrieval_parameters(limit=limit, modes=modes), "code_commit": commit, "checks": checks}


def record(baseline, candidate, **inputs) -> dict:
    """First record of a baseline: snapshot identity and complete vectors are checked, the
    questions, gold manifest and retrieval parameters are only *recorded* (there is nothing
    to compare them with yet). ``snapshot_ok`` - deliberately not ``ok``: this is not a
    comparability gate. Its output is the ``expect`` of later ``verify`` calls."""
    report = _report(baseline, candidate, **inputs)
    report["kind"] = "recorded: snapshot identity and vector coverage checked, inputs recorded, not compared"
    report["snapshot_ok"] = all(c["equal"] for c in report["checks"])
    return report


def verify(baseline, candidate, *, expect: dict, **inputs) -> dict:
    """Comparability gate of a candidate index against the baseline. Requires ``expect``,
    the report recorded for the baseline (``record``), which must belong to the same baseline
    snapshot (its chunk, document and capture digests): ``ok`` only if the snapshots are
    identical, the vectors are complete (the candidate's, and the baseline's too when it is
    an embedded index) and the questions, gold manifest and retrieval parameters are the
    recorded ones. Fails closed: missing inputs raise, missing recorded values fail."""
    if not isinstance(expect, dict):
        raise ComparabilityError("verify needs the report recorded for the baseline (--expect)")
    report = _report(baseline, candidate, **inputs)
    # the recorded report must belong to this baseline snapshot, not just carry matching input hashes
    report["checks"].append({"check": "recorded_report_format", "baseline": expect.get("format"), "candidate": FORMAT,
                             "equal": expect.get("format") == FORMAT})
    for key in ("chunks_digest", "documents_digest", "captures_digest"):
        recorded = (expect.get("baseline") or {}).get(key)
        report["checks"].append({"check": f"recorded_baseline_{key}", "baseline": recorded,
                                 "candidate": report["baseline"][key], "equal": recorded == report["baseline"][key]})
    recorded_shared, recorded_retrieval = expect.get("shared_inputs") or {}, expect.get("retrieval") or {}
    for key, value in report["shared_inputs"].items():
        report["checks"].append({"check": f"recorded_{key}", "baseline": recorded_shared.get(key), "candidate": value,
                                 "equal": recorded_shared.get(key) == value})
    recorded = recorded_retrieval.get("digest")
    if recorded is not None and "code_commit" in recorded_retrieval:     # reports before the commit was split off
        recorded = digest({k: v for k, v in recorded_retrieval.items() if k not in ("digest", "code_commit")})
    report["checks"].append({"check": "recorded_retrieval_parameters", "baseline": recorded,
                             "candidate": report["retrieval"]["digest"], "equal": recorded == report["retrieval"]["digest"]})
    report["kind"] = "comparability gate against the recorded baseline"
    report["ok"] = all(c["equal"] for c in report["checks"])
    return report


def _score(entry: dict):
    scores = entry.get("scores") or {}
    for key in ("rrf", "cosine", "bm25"):
        if isinstance(scores.get(key), (int, float)):
            return float(scores[key])
    return None


def compare_rankings(saved: dict, recomputed: dict, *, k: int = 10, score_tolerance: float = 0.0) -> dict:
    """Rankings of ``scripts/compare_search.py`` output files, per question and mode, with
    separate answers: the same ids in the same order (``order_identical``), the same scores
    within ``score_tolerance`` (``scores_identical``; 0 = exact), the same top-``k`` set and
    overlap. A question or mode present in only one file is ``missing``. ``identical`` only
    if every ranking agrees in order and scores and nothing is missing."""
    out, missing, results = {}, [], 0
    a_all, b_all = saved.get("rankings") or {}, recomputed.get("rankings") or {}
    for qid in sorted(set(a_all) | set(b_all)):
        a, b = a_all.get(qid), b_all.get(qid)
        if a is None or b is None:
            missing.append(f"{qid} only in the {'recomputed' if a is None else 'saved'} file")
            continue
        for mode in sorted(set(a) | set(b)):
            if not isinstance(a.get(mode), list) or not isinstance(b.get(mode), list):
                missing.append(f"{qid}/{mode} missing or not a ranking in the "
                               f"{'saved' if not isinstance(a.get(mode), list) else 'recomputed'} file")
                continue
            rows_a, rows_b = a[mode], b[mode]
            ids_a, ids_b = [r["chunk_id"] for r in rows_a], [r["chunk_id"] for r in rows_b]
            results += len(ids_a)
            score_b = {r["chunk_id"]: _score(r) for r in rows_b}
            deltas = [abs(_score(r) - score_b[r["chunk_id"]]) for r in rows_a
                      if r["chunk_id"] in score_b and _score(r) is not None and score_b[r["chunk_id"]] is not None]
            scores_same = ids_a == ids_b and len(deltas) == len(ids_a) and all(d <= score_tolerance for d in deltas)
            out[f"{qid}/{mode}"] = {"order_identical": ids_a == ids_b, "scores_identical": scores_same,
                                    "length": [len(ids_a), len(ids_b)],
                                    f"top{k}_same_set": set(ids_a[:k]) == set(ids_b[:k]),
                                    f"top{k}_overlap": len(set(ids_a[:k]) & set(ids_b[:k])),
                                    "first_difference": next((i + 1 for i, (x, y) in enumerate(zip(ids_a, ids_b))
                                                              if x != y), None),
                                    "max_score_difference": max(deltas) if deltas else None}
    identical = bool(out) and results > 0 and not missing and all(
        v["order_identical"] and v["scores_identical"] for v in out.values())
    return {"identical": identical, "score_tolerance": score_tolerance, "missing": missing, "rankings": out}
