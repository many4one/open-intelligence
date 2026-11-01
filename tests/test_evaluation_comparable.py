"""Comparability of evaluation variants (M0): identical snapshots, complete vectors,
recorded inputs, ranking comparison. Indexes are built with the normal pipeline; no model,
no network."""

import json
from pathlib import Path
import shutil
import sqlite3
import sys

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from test_documents import no_network, process, root, store  # noqa: E402,F401 (fixtures)

from open_intelligence.documents.embeddings import pack  # noqa: E402
from open_intelligence.documents.index import DocumentIndex  # noqa: E402
from open_intelligence.evaluation import __main__ as cli, comparable  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PAGE = ("<html><body><h1>Bericht</h1>" + "".join(
    f"<h2>Teil {i}</h2><p>" + f"Absatz {i} über Vergaben und Rückforderungen. " * 30 + "</p>" for i in range(4))
    + "</body></html>").encode()


@pytest.fixture
def index(root):
    retrieval = store(root, None, PAGE, name="bericht.html")
    assert process(root, retrieval.retrieval_id).status == "indexed"
    return root / "documents.sqlite3"


@pytest.fixture
def inputs(tmp_path):
    """Questions and a gold directory with a manifest (contents do not matter here)."""
    questions = tmp_path / "questions.json"
    questions.write_text(json.dumps({"questions": [{"id": "q1", "question": "Vergaben"}]}))
    gold = tmp_path / "gold"
    gold.mkdir()
    (gold / "candidates.jsonl").write_text("{}\n")
    (gold / "MANIFEST.sha256").write_text(f"{comparable.file_sha256(gold / 'candidates.jsonl')}  candidates.jsonl\n")
    return {"baseline_role": "snapshot", "questions": questions, "gold": gold, "limit": 50,
            "modes": ["semantic", "hybrid"], "commit": "abc", "dimensions": 4}


def embed_all(path, dimensions=4, skip=0):
    """Fake profile vectors directly in the index (what an embedding run leaves behind)."""
    index = DocumentIndex(path.parent, scope="public")
    model = {"model": "fake", "digest": "f" * 64, "dimensions": dimensions, "revision": "0" * 40,
             "query_prefix": "", "document_prefix": "", "max_tokens": 1024}
    index.use_embedding_model(model)
    rows = index.chunks_without_vectors(10_000)[skip:]
    index.add_vectors([(row, pack([1.0] + [0.5] * (dimensions - 1))) for row in rows], model=model)
    return len(rows)


def copy(path, tmp_path, name):
    target = tmp_path / name / "documents.sqlite3"
    target.parent.mkdir()
    shutil.copy(path, target)
    return target


def test_copies_of_one_snapshot_are_comparable_when_vectors_are_complete(index, tmp_path, inputs):
    variant = copy(index, tmp_path, "variant")
    assert embed_all(variant) > 3
    recorded = comparable.record(index, variant, **inputs)
    assert recorded["snapshot_ok"] and "ok" not in recorded                 # a record is not a comparability gate
    report = comparable.verify(index, variant, **inputs, expect=recorded)
    assert report["ok"] and report["baseline"]["chunks_digest"] == report["candidate"]["chunks_digest"]
    assert report["candidate"]["scope"] == "public" and report["candidate"]["providers"] == ["sec"]
    vectors = next(c for c in report["checks"] if c["check"] == "candidate_vectors_complete")["candidate"]
    assert vectors["vectors"] == vectors["chunks"] and vectors["problems"] == []
    assert report["retrieval"]["rrf_k"] == 60 and "code_commit" not in report["retrieval"]
    assert comparable.coverage(variant)["vectors_digest"] == comparable.coverage(copy(variant, tmp_path, "again"))[
        "vectors_digest"]                                         # digest over the stored bytes, stable
    again = comparable.verify(index, variant, **{**inputs, "commit": "def"}, expect=report)
    assert again["ok"]                                            # another code commit, same comparison


def test_inputs_are_required_and_compared_with_the_recorded_ones(index, tmp_path, inputs):
    variant = copy(index, tmp_path, "variant")
    embed_all(variant)
    recorded = comparable.record(index, variant, **inputs)
    for missing in ("questions", "gold", "modes", "commit", "dimensions", "baseline_role"):
        with pytest.raises(comparable.ComparabilityError):
            comparable.verify(index, variant, **{**inputs, missing: None}, expect=recorded)
    with pytest.raises(comparable.ComparabilityError):
        comparable.verify(index, variant, **inputs, expect=None)              # no recorded baseline: no gate
    other = tmp_path / "other-questions.json"
    other.write_text(json.dumps({"questions": [{"id": "q1", "question": "anders"}]}))
    report = comparable.verify(index, variant, **{**inputs, "questions": other}, expect=recorded)
    assert not report["ok"] and [c["check"] for c in report["checks"] if not c["equal"]] == [
        "recorded_questions_sha256"]
    report = comparable.verify(index, variant, **{**inputs, "limit": 20}, expect=recorded)
    assert [c["check"] for c in report["checks"] if not c["equal"]] == ["recorded_retrieval_parameters"]
    assert not comparable.verify(index, variant, **inputs, expect={})["ok"]          # nothing recorded: fail closed
    # a report recorded for another snapshot is not accepted, even with matching questions and parameters
    other_snapshot = copy(index, tmp_path, "other-snapshot")
    with sqlite3.connect(other_snapshot) as db:
        db.execute("UPDATE chunks SET text = text || ' y' WHERE sequence = 1")
    foreign = comparable.record(other_snapshot, other_snapshot, **inputs)
    report = comparable.verify(index, variant, **inputs, expect=foreign)
    assert not report["ok"] and "recorded_baseline_chunks_digest" in [c["check"] for c in report["checks"]
                                                                       if not c["equal"]]


def test_changed_chunks_and_incomplete_or_wrong_vectors_are_detected(index, tmp_path, inputs):
    changed = copy(index, tmp_path, "changed")
    with sqlite3.connect(changed) as db:
        db.execute("UPDATE chunks SET text = text || ' x' WHERE sequence = 0")
    embed_all(changed)
    report = comparable.record(index, changed, **inputs)
    assert not report["snapshot_ok"] and [c["check"] for c in report["checks"] if not c["equal"]] == ["chunks_digest"]

    partial = copy(index, tmp_path, "partial")
    embed_all(partial, skip=1)
    vectors = comparable.coverage(partial)
    assert not vectors["complete"] and vectors["missing"] == 1 and vectors["vectors"] == vectors["chunks"] - 1
    assert not comparable.coverage(partial, dimensions=8)["complete"]          # wrong profile dimension

    broken = copy(index, tmp_path, "broken")
    embed_all(broken)
    with sqlite3.connect(broken) as db:
        db.execute("UPDATE embeddings SET vector = ? WHERE chunk = (SELECT min(chunk) FROM embeddings)",
                   (b"\0" * 16,))                              # not normalized
    assert comparable.coverage(broken)["not_normalized"] == 1
    assert comparable.coverage(index)["complete"] is False                      # no vectors, no profile


def test_an_embedded_baseline_must_have_complete_vectors_too(index, tmp_path, inputs):
    baseline, candidate = copy(index, tmp_path, "baseline"), copy(index, tmp_path, "candidate")
    embed_all(candidate)
    embedded = {**inputs, "baseline_role": "embedded", "baseline_dimensions": 4}
    recorded = comparable.record(baseline, candidate, **embedded)
    assert not recorded["snapshot_ok"] and [c["check"] for c in recorded["checks"] if not c["equal"]] == [
        "baseline_vectors_complete"]                                       # baseline without vectors
    report = comparable.verify(baseline, candidate, **embedded, expect=comparable.record(index, candidate, **inputs))
    assert not report["ok"]
    embed_all(baseline)
    # the recording of a baseline without vectors does not vouch for vectors added later
    assert not comparable.verify(baseline, candidate, **embedded, expect=recorded)["ok"]
    assert comparable.verify(baseline, candidate, **embedded,
                             expect=comparable.record(baseline, candidate, **embedded))["ok"]


def test_profile_metadata_must_be_single_and_readable(index, tmp_path):
    bad = copy(index, tmp_path, "bad")
    embed_all(bad)
    with sqlite3.connect(bad) as db:
        db.execute("UPDATE embedding_model SET description = 'not json'")
    assert "not valid JSON" in " ".join(comparable.coverage(bad)["problems"])
    with sqlite3.connect(bad) as db:
        db.execute("UPDATE embedding_model SET description = ?", (json.dumps({"model": "other", "dimensions": 4}),))
    assert "does not match" in " ".join(comparable.coverage(bad)["problems"])
    with sqlite3.connect(bad) as db:
        db.execute("DELETE FROM embedding_model")
    assert "0 embedding profiles" in " ".join(comparable.coverage(bad)["problems"])
    with sqlite3.connect(bad) as db:
        db.execute("DROP TABLE embedding_model")
    assert comparable.coverage(bad)["problems"] == ["index has no embedding tables"]


def test_rankings_compare_order_scores_top_k_and_coverage():
    row = lambda c, s=0.5: {"chunk_id": c, "scores": {"cosine": s}}     # noqa: E731
    saved = {"rankings": {"q1": {"semantic": [row(c) for c in "abcd"], "words-all": []}}}
    assert comparable.compare_rankings(saved, saved)["identical"]       # two empty rankings agree
    swapped = {"rankings": {"q1": {"semantic": [row(c) for c in "abdc"], "words-all": []}}}
    result = comparable.compare_rankings(saved, swapped, k=3)
    entry = result["rankings"]["q1/semantic"]
    assert not result["identical"] and not entry["order_identical"] and entry["first_difference"] == 3
    assert entry["top3_overlap"] == 2 and not entry["top3_same_set"]
    rescored = {"rankings": {"q1": {"semantic": [row("a", 0.5000004)] + [row(c) for c in "bcd"], "words-all": []}}}
    result = comparable.compare_rankings(saved, rescored)
    entry = result["rankings"]["q1/semantic"]
    assert entry["order_identical"] and not entry["scores_identical"] and not result["identical"]
    assert abs(entry["max_score_difference"] - 4e-7) < 1e-9
    assert comparable.compare_rankings(saved, rescored, score_tolerance=1e-6)["identical"]
    fewer = {"rankings": {"q1": {"semantic": [row(c) for c in "abcd"]}}}
    result = comparable.compare_rankings(saved, fewer)
    assert not result["identical"] and result["missing"] == ["q1/words-all missing or not a ranking in the recomputed file"]
    assert not comparable.compare_rankings(saved, {"rankings": {}})["identical"]
    assert not comparable.compare_rankings({"rankings": {}}, {"rankings": {}})["identical"]   # nothing compared


def test_command_line_exit_codes(index, tmp_path, inputs, capsys):
    variant = copy(index, tmp_path, "variant")
    assert cli.main(["coverage", str(variant)]) == 1
    embed_all(variant)
    out = tmp_path / "report.json"
    common = ["--baseline", str(index), "--candidate", str(variant), "--baseline-role", "snapshot", "--questions",
              str(inputs["questions"]), "--gold", str(inputs["gold"]), "--limit", "50", "--mode", "semantic",
              "--commit", "abc", "--dimensions", "4"]
    assert cli.main(["record-baseline", *common, "--out", str(out)]) == 0 and out.is_file()
    assert cli.main(["verify-comparable", *common, "--expect", str(out)]) == 0
    with pytest.raises(SystemExit):                                       # --expect is required for the gate
        cli.main(["verify-comparable", *common])
    with pytest.raises(SystemExit):                                       # required inputs
        cli.main(["verify-comparable", "--baseline", str(index), "--candidate", str(variant)])
    assert cli.main(["snapshot", str(tmp_path / "missing.sqlite3")]) == 2


def test_committed_anchor_lists_the_release_assets():
    anchor = json.loads((ROOT / "eval/baselines/eval-baseline-qwen-2026-10-29.json").read_text())
    assert anchor["release_id"] == 427664165 and anchor["source_run"] == 40800739979
    assert {"qwen-index.sqlite3", "rankings-semantic.json", "results.json", "oi-embedding.json"} <= set(
        anchor["assets_sha256"])
    assert all(len(v) == 64 for v in anchor["assets_sha256"].values())



# -- review of 2026-10-29 (head 8f842fd): scope, inputs, rankings, vectors ------------------------

def test_publication_needs_public_scope_and_allowed_providers(index, root, tmp_path):
    assert comparable.scope_problems(index, ("sec",)) == []    # the fixture stores a public "sec" capture
    assert comparable.scope_problems(index) == ["captures of providers outside dip, lda, neuris: sec"]
    assert comparable.scope_problems(index, ("dip",)) == ["captures of providers outside dip: sec"]
    from open_intelligence.data.scope import WorkspaceRegistry
    WorkspaceRegistry(root).create("private", actor="tester", purpose="open-source-research")
    retrieval = store(root, "private", PAGE, name="intern.html")
    assert process(root, retrieval.retrieval_id, "private").status == "indexed"
    private = next(p for p in root.rglob("documents.sqlite3") if p != index)
    assert "not public" in comparable.scope_problems(private)[0]
    assert cli.main(["public-scope", str(private)]) == 1 and cli.main(["public-scope", str(index), "--provider",
                                                                        "sec"]) == 0


def test_changed_gold_files_without_a_new_manifest_are_refused(index, tmp_path, inputs):
    variant = copy(index, tmp_path, "variant")
    embed_all(variant)
    recorded = comparable.record(index, variant, **inputs)
    (inputs["gold"] / "candidates.jsonl").write_text('{"changed": true}\n')     # manifest left as it was
    with pytest.raises(comparable.ComparabilityError, match="do not match MANIFEST.sha256: candidates.jsonl"):
        comparable.verify(index, variant, expect=recorded, **inputs)
    (inputs["gold"] / "extra.json").write_text("{}")
    with pytest.raises(comparable.ComparabilityError, match="extra.json"):
        comparable.gold_manifest_sha256(inputs["gold"])


def test_replaced_vectors_of_an_embedded_baseline_are_detected(index, tmp_path, inputs):
    baseline, variant = copy(index, tmp_path, "baseline"), copy(index, tmp_path, "variant")
    embed_all(baseline)
    embed_all(variant)
    embedded = {**inputs, "baseline_role": "embedded", "baseline_dimensions": 4}
    recorded = comparable.record(baseline, variant, **embedded)
    assert recorded["snapshot_ok"] and recorded["baseline_vectors"]["vectors_digest"]
    assert comparable.verify(baseline, variant, expect=recorded, **embedded)["ok"]
    with sqlite3.connect(baseline) as db:                  # other finite, normalized vectors, same chunks
        db.execute("UPDATE embeddings SET vector = ?", (pack([0.5, 1.0, 0.5, 0.5]),))
    report = comparable.verify(baseline, variant, expect=recorded, **embedded)
    assert not report["ok"] and not next(c for c in report["checks"] if c["check"] == "recorded_baseline_vectors")["equal"]


def test_the_implementation_is_fingerprinted_and_cross_code_comparisons_are_labelled(index, tmp_path, inputs):
    variant = copy(index, tmp_path, "variant")
    embed_all(variant)
    recorded = comparable.record(index, variant, **inputs)
    files = recorded["implementation"]["files"]
    assert set(files) == set(comparable.IMPLEMENTATION) and all(len(v) == 64 for v in files.values())
    assert comparable.verify(index, variant, expect=recorded, **inputs)["implementation_compared"]["same"] is True
    old = {k: v for k, v in recorded.items() if k != "implementation"}
    compared = comparable.verify(index, variant, expect={**old, "code_commit": "31621da"}, **inputs)
    assert compared["ok"] and compared["implementation_compared"]["same"] is None
    assert "across code versions (recorded with commit 31621da)" in compared["implementation_compared"]["note"]
    legacy = {k: v for k, v in old.items() if k != "code_commit"}
    legacy["retrieval"] = {**old["retrieval"], "code_commit": "31621da"}       # reports before the commit was split off
    assert comparable.verify(index, variant, expect=legacy, **inputs)["implementation_compared"]["recorded_commit"] == \
        "31621da"
    other = {**recorded, "implementation": {**recorded["implementation"], "digest": "0" * 64}}
    assert comparable.verify(index, variant, expect=other, **inputs)["implementation_compared"]["same"] is False


def _rankings(rows):
    return {"rankings": {"q1": {mode: [{"chunk_id": c, "scores": {key: s}} for c, s in items]
                                for mode, (key, items) in rows.items()}}}


SEMANTIC = [(c, 0.9 - i * 0.01) for i, c in enumerate("abcdefghijkl")]
HYBRID = [(c, 0.03 - i * 0.001) for i, c in enumerate("abcdefghijkl")]
BOUNDS = {"semantic": 0.005, "hybrid": 0.001}


def _gate(saved, recomputed, **kw):
    result = comparable.compare_rankings(saved, recomputed, questions=["q1"], modes=["semantic", "hybrid"],
                                         tolerances=BOUNDS, **kw)
    return comparable.gate(result), result


def test_ranking_gate_requires_complete_rankings_within_bounds():
    saved = _rankings({"semantic": ("cosine", SEMANTIC), "hybrid": ("rrf", HYBRID)})
    assert _gate(saved, saved)[0][0] == "PASS"
    reordered = _rankings({"semantic": ("cosine", SEMANTIC[:7] + [SEMANTIC[8], SEMANTIC[7]] + SEMANTIC[9:]),
                           "hybrid": ("rrf", HYBRID)})
    assert _gate(saved, reordered)[0][0] == "PASS-NOT-BIT-IDENTICAL"
    truncated = _rankings({"semantic": ("cosine", SEMANTIC[:10]), "hybrid": ("rrf", HYBRID)})   # same top 10
    (status, detail), _ = _gate(saved, truncated)
    assert status == "FAIL" and "lengths [12, 10]" in detail
    only_semantic = _rankings({"semantic": ("cosine", SEMANTIC)})
    assert _gate(only_semantic, only_semantic)[0][0] == "FAIL"           # hybrid missing in both files
    assert "q1/hybrid missing or not a ranking in the either file" in _gate(only_semantic, only_semantic)[1]["missing"]
    shifted = _rankings({"semantic": ("cosine", SEMANTIC), "hybrid": ("rrf", [(c, s + 0.002) for c, s in HYBRID])})
    (status, detail), _ = _gate(saved, shifted)
    assert status == "FAIL" and "hybrid: score difference" in detail     # hybrid scores are bounded too
    scoreless = {"rankings": {"q1": {"semantic": [{"chunk_id": c} for c, _ in SEMANTIC],
                                     "hybrid": saved["rankings"]["q1"]["hybrid"]}}}
    assert "q1/semantic: entries without a finite score in the recomputed file" in _gate(saved, scoreless)[1]["problems"]
    duplicate = _rankings({"semantic": ("cosine", SEMANTIC[:-1] + [SEMANTIC[0]]), "hybrid": ("rrf", HYBRID)})
    assert _gate(saved, duplicate)[0][0] == "FAIL"
    tail = _rankings({"semantic": ("cosine", SEMANTIC[:-1] + [("z", SEMANTIC[-1][1] + 0.001)]),
                      "hybrid": ("rrf", HYBRID)})                         # the last item swapped at the cut-off
    assert _gate(saved, tail)[0][0] == "PASS-NOT-BIT-IDENTICAL"
    early = _rankings({"semantic": ("cosine", [SEMANTIC[0]] + [("z", 0.6)] + SEMANTIC[2:]), "hybrid": ("rrf", HYBRID)})
    (status, detail), _ = _gate(saved, early)                             # "b" (0.89) vanished far above the cut-off
    assert status == "FAIL"


def test_ranking_gate_on_the_command_line(tmp_path):
    saved = _rankings({"semantic": ("cosine", SEMANTIC), "hybrid": ("rrf", HYBRID)})
    truncated = _rankings({"semantic": ("cosine", SEMANTIC[:10]), "hybrid": ("rrf", HYBRID)})
    (tmp_path / "a.json").write_text(json.dumps(saved))
    (tmp_path / "b.json").write_text(json.dumps(truncated))
    (tmp_path / "q.json").write_text(json.dumps({"questions": [{"id": "q1", "question": "x"}]}))
    args = ["compare-rankings", str(tmp_path / "a.json"), str(tmp_path / "a.json"), "--questions", str(tmp_path / "q.json"),
            "--mode", "semantic", "--mode", "hybrid", "--tolerance", "semantic=0.005", "--tolerance", "hybrid=0.001",
            "--gate"]
    assert cli.main(args) == 0
    args[2] = str(tmp_path / "b.json")
    assert cli.main(args) == 1
    assert cli.main(args[:-3] + ["--tolerance", "semantic", "--gate"]) == 2


def test_release_publication_is_protected_and_restore_is_read_only():
    freeze = (ROOT / ".github/workflows/eval-baseline-freeze.yml").read_text()
    restore = (ROOT / ".github/workflows/eval-baseline.yml").read_text()
    assert "pull_request" not in freeze and "workflow_dispatch:" in freeze
    assert "environment: evaluation-release" in freeze and "github.event.repository.default_branch" in freeze
    assert freeze.index("public-scope") < freeze.index("gh release create")
    assert freeze.index("verify-corpus") < freeze.index("gh release create")
    assert "contents: write" not in restore and "gh release create" not in restore
    assert "freeze-qwen-baseline" not in restore
    assert "--gate" in restore and "--tolerance hybrid=0.001" in restore and "--mode words-all" in restore
    assert "corpus_tar_sha256" in restore and "verify-corpus" in restore
    assert "--modes words-all,words-any,semantic,hybrid" in restore
