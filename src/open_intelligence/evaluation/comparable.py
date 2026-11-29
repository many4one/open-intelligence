"""Comparability of evaluation variants (plan docs/plans/model-evaluation.md, step M0).

An evaluation variant is a copy of the document index of one frozen snapshot, with the
vectors of one embedding profile. Before variants are compared, this module proves from
the index files themselves:

- the same chunks (ids, positions, text digests, headings, pages, kinds, text and byte
  ranges) and the same documents and captures, i.e. nothing was re-extracted or
  re-chunked;
- complete vector coverage: every chunk has exactly one vector, of the profile's
  dimension, finite and normalized; no vector without a chunk;
- digests of the shared inputs (questions, gold manifest - checked against the bytes of
  the gold files) and of the retrieval parameters, so that a report states exactly what
  was compared; a fingerprint of the implementation (search, evaluation, lock file) is
  reported separately, so that a comparison across code versions is labelled as such;
- public scope only, before anything is published;
- rankings: the full question/mode matrix, equal lengths, no duplicates, scores present;
  differences between runners are tolerated only within stated score bounds, in the same
  top-k set, and an item may drop out only at the cut-off of the other list.

Indexes are opened read-only. Vector digests are computed over the canonically stored
bytes (float32 little-endian, ordered by chunk id), never over an API response.
"""

from __future__ import annotations

from array import array
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sqlite3
import sys

FORMAT = "open-intelligence/evaluation-comparability/v1"
NORM_TOLERANCE = 1e-5          # float32 L2 normalization
PUBLIC_PROVIDERS = ("dip", "lda", "neuris")
# files whose code decides rankings and measurements (relative to the repository root)
IMPLEMENTATION = ("src/open_intelligence/documents/service.py", "src/open_intelligence/documents/index.py",
                  "src/open_intelligence/documents/embeddings.py", "src/open_intelligence/documents/chunking.py",
                  "src/open_intelligence/documents/extract.py", "src/open_intelligence/evaluation/comparable.py",
                  "scripts/compare_search.py", "scripts/evaluate_gold.py", "uv.lock")
REPOSITORY = Path(__file__).resolve().parents[3]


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
        providers = sorted({r[0] for r in db.execute("SELECT DISTINCT provider FROM captures")}, key=str)
    for provider in providers:
        _index_value(provider, _PROVIDER, "a provider name")
    if scope:
        _index_value(scope[0], _SCOPE, "a scope")
    return {"chunks": len(chunks), "documents": len(documents), "captures": len(captures),
            "scope": scope[0] if scope else None, "providers": providers, "chunks_digest": digest(chunks),
            "documents_digest": digest(documents), "captures_digest": digest(captures)}


def require_public(*indexes) -> None:
    """Refuse an index that is not the public area's. This tool reads index files named by their path and
    writes what it found without a protection decision (audit II, appendix D, way 19); that is acceptable for
    public corpora only. An index of a workspace is not evaluated here."""
    for path in indexes:
        scope = snapshot(path)["scope"]
        if scope != "public":
            raise ComparabilityError(f"{Path(path).name}: scope {scope!r}, not public; the evaluation takes "
                                     "indexes of the public area only")


_COMMIT = re.compile(r"[0-9a-fA-F]{1,40}")
_MODE = re.compile(r"[a-z][a-z-]{0,30}")
_HEX = re.compile(r"[0-9a-f]{8,128}")
_PROVIDER = re.compile(r"[a-z0-9][a-z0-9_-]{0,39}")
_SCOPE = re.compile(r"public|private:[0-9a-f]{32}")
_MODEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/:@+-]{0,119}")
_FORMAT = re.compile(r"[a-z0-9][a-z0-9./-]{0,59}")
_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,79}")
_FILE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")
NOT_SHOWN = "(not shown: not in the expected form)"


def shown(value, pattern: re.Pattern):
    """A value that comes from a file the operator handed in, as it may be repeated in a result: itself if it
    is None or a string of the expected form, else a fixed note. A result never repeats free text, a number
    where an identifier belongs, or a nested object taken from such a file. Whether the value **equals** what
    this run found is decided on the value itself, before this."""
    if value is None or (isinstance(value, str) and pattern.fullmatch(value)):
        return value
    return NOT_SHOWN


def _shown_vectors(value):
    """The recorded description of the baseline's vectors, reduced to its four known fields in their forms."""
    if value is None:
        return None
    if not isinstance(value, dict):
        return NOT_SHOWN
    dimensions = value.get("dimensions")
    return {"model": shown(value.get("model"), _MODEL), "model_digest": shown(value.get("model_digest"), _HEX),
            "dimensions": dimensions if isinstance(dimensions, int) and not isinstance(dimensions, bool) else
            (None if dimensions is None else NOT_SHOWN), "vectors_digest": shown(value.get("vectors_digest"), _HEX)}


_PROFILE_FORMS = {"model": _MODEL, "revision": _MODEL, "digest": _HEX, "files_digest": _HEX, "profile_digest": _HEX}
_PROFILE_NUMBERS = ("dimensions", "max_tokens")


def _shown_profile(description):
    """The embedding profile an index records, as it may be reported: the known fields in their forms. A
    field that holds free text (the prefixes put before queries and documents) is reported as the SHA-256 of
    its text, which is all a comparison needs; any other field is counted, not shown. Nothing a profile holds
    is copied into a result as wording."""
    if not isinstance(description, dict):
        return None
    reported = {key: shown(description[key], form) for key, form in _PROFILE_FORMS.items() if key in description}
    for key in _PROFILE_NUMBERS:
        if key in description:
            value = description[key]
            reported[key] = value if isinstance(value, int) and not isinstance(value, bool) else NOT_SHOWN
    for key in ("query_prefix", "document_prefix"):
        if key in description:
            value = description[key]
            reported[f"{key}_sha256"] = sha256(value.encode("utf-8")).hexdigest() if isinstance(value, str) \
                else NOT_SHOWN
    known = set(_PROFILE_FORMS) | set(_PROFILE_NUMBERS) | {"query_prefix", "document_prefix"}
    reported["other_fields"] = len(set(description) - known)
    return reported


def _file_name(path) -> str:
    name = Path(path).name
    return name if _FILE_NAME.fullmatch(name) else "(index)"


def _index_value(value, pattern: re.Pattern, what: str):
    """A name read from an index file. An index whose names are not of the expected form is not evaluated:
    what it holds there would otherwise be repeated in the result."""
    if value is not None and not (isinstance(value, str) and pattern.fullmatch(value)):
        raise ComparabilityError(f"the index holds {what} that is not of the expected form; it is not evaluated")
    return value


def check_run_parameters(*, commit, modes) -> None:
    """What the operator types and the result repeats: a commit is hexadecimal, a mode a short lower-case
    word. Nothing else is written into a result from the command line."""
    if not isinstance(commit, str) or not _COMMIT.fullmatch(commit):
        raise ComparabilityError("--commit is a hexadecimal commit id (up to 40 characters)")
    if not modes or any(not isinstance(mode, str) or not _MODE.fullmatch(mode) for mode in modes):
        raise ComparabilityError("--mode is a retrieval mode such as words, semantic or hybrid")


def scope_problems(path, providers=PUBLIC_PROVIDERS) -> list[str]:
    """An index that may be published: public scope, captures of allowed providers only."""
    snap = snapshot(path)
    problems = [] if snap["scope"] == "public" else [f"scope {snap['scope']!r}, not public"]
    other = sorted(set(snap["providers"]) - set(providers))
    if other:
        problems.append(f"captures of providers outside {', '.join(providers)}: {', '.join(other)}")
    if not snap["providers"]:
        problems.append("no captures")
    return problems


def gold_manifest_sha256(gold) -> str:
    """SHA-256 of the gold directory's MANIFEST.sha256 after checking that it lists exactly
    the files of the directory with their current digests (raises otherwise)."""
    gold = Path(gold)
    recorded = gold / "MANIFEST.sha256"
    if not recorded.is_file():
        raise ComparabilityError("gold manifest not found")
    listed = {}
    for line in recorded.read_text(encoding="utf-8").splitlines():
        if not line:
            continue
        value, _, name = line.partition("  ")
        if not (re.fullmatch(r"[0-9a-f]{64}", value) and name):
            raise ComparabilityError("gold manifest is malformed")
        listed[name] = value
    actual = {f.name: file_sha256(f) for f in sorted(gold.iterdir()) if f.is_file() and f.name != "MANIFEST.sha256"}
    differ = sorted(n for n in set(listed) | set(actual) if listed.get(n) != actual.get(n))
    if differ:
        raise ComparabilityError(f"gold files do not match MANIFEST.sha256: {', '.join(differ)}")
    return file_sha256(recorded)


def implementation(root=REPOSITORY) -> dict:
    """Digests of the files that decide rankings and measurements, and of their set."""
    files = {name: (file_sha256(Path(root) / name) if (Path(root) / name).is_file() else None)
             for name in IMPLEMENTATION}
    return {"files": files, "digest": digest(files)}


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
    if model:
        _index_value(model[0], _MODEL, "a model name")
        _index_value(model[1], _HEX, "a model digest")
    if description is not None and not (isinstance(description, dict) and all(
            isinstance(key, str) and _IDENTIFIER.fullmatch(key) and (
                value is None or isinstance(value, bool | int | float) or (isinstance(value, str) and len(value) <= 300))
            for key, value in description.items())):
        raise ComparabilityError("the index holds an embedding profile that is not of the expected form; it is not "
                                 "evaluated")
    return {"model": model[0] if model else None, "model_digest": model[1] if model else None,
            "model_description": _shown_profile(description), "dimensions": expected, "chunks": chunks, "vectors": len(rows),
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
    if not Path(questions).is_file():
        raise ComparabilityError("questions file not found")
    check_run_parameters(commit=commit, modes=modes)
    require_public(baseline, candidate)          # both indexes, before anything of them is reported
    manifest_sha256 = gold_manifest_sha256(gold)
    base, cand = snapshot(baseline), snapshot(candidate)
    checks = [{"check": key, "baseline": base[key], "candidate": cand[key], "equal": base[key] == cand[key]}
              for key in ("scope", "providers", "documents", "captures", "chunks", "documents_digest",
                          "captures_digest", "chunks_digest")]
    baseline_vectors = None
    if baseline_role == "embedded":           # two embedded indexes: the baseline's vectors must be complete too
        own = coverage(baseline, dimensions=baseline_dimensions)
        checks.append({"check": "baseline_vectors_complete", "baseline": own, "equal": own["complete"]})
        baseline_vectors = {k: own.get(k) for k in ("model", "model_digest", "dimensions", "vectors_digest")}
    vectors = coverage(candidate, dimensions=dimensions)
    checks.append({"check": "candidate_vectors_complete", "candidate": vectors, "equal": vectors["complete"]})
    return {"format": FORMAT, "baseline_role": baseline_role, "baseline": {"path": _file_name(baseline), **base},
            "candidate": {"path": _file_name(candidate), **cand}, "baseline_vectors": baseline_vectors,
            "shared_inputs": {"questions_sha256": file_sha256(questions), "gold_manifest_sha256": manifest_sha256},
            "retrieval": retrieval_parameters(limit=limit, modes=modes), "code_commit": commit,
            "implementation": implementation(), "checks": checks}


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
    # the recorded report must belong to this baseline snapshot, not just carry matching input hashes.
    # ``expect`` is a file the operator hands in: whether a recorded value equals what this run found is
    # decided on the value as it is; what the result *repeats* of it is only a value of the expected form
    # (``shown``), never free text or a nested object.
    report["checks"].append({"check": "recorded_report_format", "baseline": shown(expect.get("format"), _FORMAT),
                             "candidate": FORMAT, "equal": expect.get("format") == FORMAT})
    recorded_baseline = expect.get("baseline") if isinstance(expect.get("baseline"), dict) else {}
    for key in ("chunks_digest", "documents_digest", "captures_digest"):
        recorded = recorded_baseline.get(key)
        report["checks"].append({"check": f"recorded_baseline_{key}", "baseline": shown(recorded, _HEX),
                                 "candidate": report["baseline"][key], "equal": recorded == report["baseline"][key]})
    recorded_shared = expect.get("shared_inputs") if isinstance(expect.get("shared_inputs"), dict) else {}
    recorded_retrieval = expect.get("retrieval") if isinstance(expect.get("retrieval"), dict) else {}
    for key, value in report["shared_inputs"].items():
        report["checks"].append({"check": f"recorded_{key}", "baseline": shown(recorded_shared.get(key), _HEX),
                                 "candidate": value, "equal": recorded_shared.get(key) == value})
    recorded = recorded_retrieval.get("digest")
    if recorded is not None and "code_commit" in recorded_retrieval:     # reports before the commit was split off
        recorded = digest({k: v for k, v in recorded_retrieval.items() if k not in ("digest", "code_commit")})
    report["checks"].append({"check": "recorded_retrieval_parameters", "baseline": shown(recorded, _HEX),
                             "candidate": report["retrieval"]["digest"], "equal": recorded == report["retrieval"]["digest"]})
    if report["baseline_role"] == "embedded":     # the baseline's own vectors are the recorded ones
        report["checks"].append({"check": "recorded_baseline_vectors",
                                 "baseline": _shown_vectors(expect.get("baseline_vectors")),
                                 "candidate": report["baseline_vectors"],
                                 "equal": expect.get("baseline_vectors") == report["baseline_vectors"]})
    # reported, not gated: whether the recorded report was produced by the same implementation
    recorded_implementation = expect.get("implementation") if isinstance(expect.get("implementation"), dict) else {}
    recorded_code = recorded_implementation.get("digest")
    recorded_commit = expect.get("code_commit") or recorded_retrieval.get("code_commit")   # older reports
    same = recorded_code == report["implementation"]["digest"] if recorded_code else None
    report["implementation_compared"] = {
        "recorded": shown(recorded_code, _HEX), "recorded_commit": shown(recorded_commit, _COMMIT),
        "same": same,
        "note": ("same implementation" if same else
                 "implementation differs from the recorded one: a comparison across code versions" if recorded_code
                 else "the recorded report has no implementation fingerprint: compared across code versions "
                      f"(recorded with commit {shown(recorded_commit, _COMMIT)})")}
    report["kind"] = "comparability gate against the recorded baseline"
    report["ok"] = all(c["equal"] for c in report["checks"])
    return report


def _score(entry: dict):
    scores = entry.get("scores") or {}
    for key in ("rrf", "cosine", "bm25"):
        if isinstance(scores.get(key), (int, float)):
            return float(scores[key])
    return None


def compare_rankings(saved: dict, recomputed: dict, *, k: int = 10, score_tolerance: float = 0.0,
                     questions=None, modes=None, tolerances: dict | None = None) -> dict:
    """Rankings of ``scripts/compare_search.py`` output files, per question and mode, with
    separate answers: the same ids in the same order (``order_identical``), the same scores
    within ``score_tolerance`` (``scores_identical``; 0 = exact), equal length, the same
    top-``k`` set and overlap. ``questions``/``modes`` give the matrix that must be present
    in both files; a question or mode present in only one file, or in neither, is
    ``missing``. Entries without a chunk id or a finite score and duplicate ids are
    ``problems``. ``identical`` only if every ranking agrees in order and scores and nothing
    is missing or malformed. ``tolerances`` (mode -> score bound) feed ``gate``."""
    out, missing, problems, results = {}, [], [], 0
    a_all, b_all = saved.get("rankings") or {}, recomputed.get("rankings") or {}
    if not isinstance(a_all, dict) or not isinstance(b_all, dict):
        raise ComparabilityError("a rankings file holds no rankings by question")
    qids = sorted(set(a_all) | set(b_all) | set(questions or ()), key=str)
    names = list(qids) + [mode for per_question in (*a_all.values(), *b_all.values()) if isinstance(per_question, dict)
                          for mode in per_question] + list(modes or ()) + list(tolerances or ())
    if any(not isinstance(name, str) or not _IDENTIFIER.fullmatch(name) for name in names) or any(
            not isinstance(per_question, dict) for per_question in (*a_all.values(), *b_all.values())):
        # the result names questions and modes: only identifiers are repeated, never text from a file
        raise ComparabilityError("a rankings file names a question or a mode that is no identifier")
    for qid in qids:
        a, b = a_all.get(qid), b_all.get(qid)
        if a is None or b is None:
            missing.append(f"{qid} only in the {'recomputed' if a is None and b is not None else 'saved'} file"
                           if (a is None) != (b is None) else f"{qid} in neither file")
            continue
        for mode in sorted(set(a) | set(b) | set(modes or ())):
            if not isinstance(a.get(mode), list) or not isinstance(b.get(mode), list):
                where = ("either" if not isinstance(a.get(mode), list) and not isinstance(b.get(mode), list)
                         else "saved" if not isinstance(a.get(mode), list) else "recomputed")
                missing.append(f"{qid}/{mode} missing or not a ranking in the {where} file")
                continue
            rows_a, rows_b = a[mode], b[mode]
            malformed = False
            for name, rows in (("saved", rows_a), ("recomputed", rows_b)):
                ids = [r.get("chunk_id") if isinstance(r, dict) else None for r in rows]
                if not all(isinstance(i, str) and i for i in ids):
                    problems.append(f"{qid}/{mode}: entries without chunk id in the {name} file")
                    malformed = True
                elif len(set(ids)) != len(ids):
                    problems.append(f"{qid}/{mode}: duplicate chunk ids in the {name} file")
                    malformed = True
                elif not all(_score(r) is not None and math.isfinite(_score(r)) for r in rows):
                    problems.append(f"{qid}/{mode}: entries without a finite score in the {name} file")
                    malformed = True
            if malformed:
                continue
            ids_a, ids_b = [r["chunk_id"] for r in rows_a], [r["chunk_id"] for r in rows_b]
            results += len(ids_a)
            score_a = {r["chunk_id"]: _score(r) for r in rows_a}
            score_b = {r["chunk_id"]: _score(r) for r in rows_b}
            deltas = [abs(score_a[c] - score_b[c]) for c in ids_a if c in score_b]
            scores_same = ids_a == ids_b and all(d <= score_tolerance for d in deltas)
            bound = (tolerances or {}).get(mode)
            # an item may be absent from the other list only if it would sit at that list's cut-off
            boundary = all(score_a[c] <= min(score_b.values()) + bound for c in set(ids_a) - set(ids_b)) and \
                all(score_b[c] <= min(score_a.values()) + bound for c in set(ids_b) - set(ids_a)) \
                if bound is not None and ids_a and ids_b else set(ids_a) == set(ids_b)
            out[f"{qid}/{mode}"] = {"order_identical": ids_a == ids_b, "scores_identical": scores_same,
                                    "length": [len(ids_a), len(ids_b)], "length_equal": len(ids_a) == len(ids_b),
                                    f"top{k}_same_set": set(ids_a[:k]) == set(ids_b[:k]),
                                    f"top{k}_overlap": len(set(ids_a[:k]) & set(ids_b[:k])),
                                    "first_difference": next((i + 1 for i, (x, y) in enumerate(zip(ids_a, ids_b))
                                                              if x != y), None),
                                    "max_score_difference": max(deltas) if deltas else None,
                                    "score_bound": bound,
                                    "within_bound": bound is not None and all(d <= bound for d in deltas),
                                    "dropped_only_at_cut_off": boundary}
    identical = bool(out) and results > 0 and not missing and not problems and all(
        v["order_identical"] and v["scores_identical"] and v["length_equal"] for v in out.values())
    return {"identical": identical, "score_tolerance": score_tolerance, "tolerances": tolerances or {}, "k": k,
            "missing": missing, "problems": problems, "rankings": out}


def gate(result: dict) -> tuple[str, str]:
    """PASS (identical), PASS-NOT-BIT-IDENTICAL (owner decision 2026-10-29: the order may
    differ between runners if nothing is missing or malformed, every list has the same
    length, the top-k sets are the same, every score difference is within its mode's bound
    and items drop out only at the cut-off) or FAIL - with a one-line reason."""
    k, rankings = result.get("k", 10), result["rankings"]
    worst = max(((v["max_score_difference"] or 0) for v in rankings.values()), default=0)
    if result["identical"]:
        return "PASS", "identical (order and scores)"
    failed = (result["missing"] + result["problems"]
              + [f"{key}: lengths {v['length']}" for key, v in rankings.items() if not v["length_equal"]]
              + [f"{key}: top-{k} sets differ" for key, v in rankings.items() if not v[f"top{k}_same_set"]]
              + [f"{key}: score difference {v['max_score_difference']} above {v['score_bound']}"
                 for key, v in rankings.items() if not v["scores_identical"] and not v["within_bound"]]
              + [f"{key}: items missing before the cut-off" for key, v in rankings.items()
                 if not v["dropped_only_at_cut_off"]])
    if failed or not rankings:
        return "FAIL", "; ".join(failed[:5]) or "nothing compared"
    first = sorted(v["first_difference"] for v in rankings.values() if v["first_difference"])
    return "PASS-NOT-BIT-IDENTICAL", (f"same lengths and top-{k} sets; order differs from rank "
                                      f"{first[0] if first else '-'}; largest score difference {worst:.6f} "
                                      f"(bounds {', '.join(f'{m} {b}' for m, b in sorted(result['tolerances'].items()))})")
