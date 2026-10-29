"""Comparability of evaluation variants (M0): identical snapshots, complete vectors,
ranking comparison. Indexes are built with the normal pipeline; no model, no network."""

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

PAGE = ("<html><body><h1>Bericht</h1>" + "".join(
    f"<h2>Teil {i}</h2><p>" + f"Absatz {i} über Vergaben und Rückforderungen. " * 30 + "</p>" for i in range(4))
    + "</body></html>").encode()


@pytest.fixture
def index(root):
    retrieval = store(root, None, PAGE, name="bericht.html")
    assert process(root, retrieval.retrieval_id).status == "indexed"
    return root / "documents.sqlite3"


def embed_all(path, dimensions=4, skip=0):
    """Fake profile vectors directly in the index (what an embedding run leaves behind)."""
    index = DocumentIndex(path.parent, scope="public")
    index.use_embedding_model({"model": "fake", "digest": "f" * 64, "dimensions": dimensions})
    rows = index.chunks_without_vectors(10_000)[skip:]
    index.add_vectors([(row_id, pack([1.0] + [0.5] * (dimensions - 1))) for row_id, *_ in rows], digest="f" * 64)
    return len(rows)


def copy(path, tmp_path, name):
    target = tmp_path / name / "documents.sqlite3"
    target.parent.mkdir()
    shutil.copy(path, target)
    return target


def test_copies_of_one_snapshot_are_comparable_when_vectors_are_complete(index, tmp_path):
    variant = copy(index, tmp_path, "variant")
    assert embed_all(variant) > 3
    report = comparable.verify(index, variant, limit=50, modes=["semantic"], commit="abc", dimensions=4)
    assert report["ok"] and report["baseline"]["chunks_digest"] == report["candidate"]["chunks_digest"]
    vectors = next(c for c in report["checks"] if c["check"] == "candidate_vectors_complete")["candidate"]
    assert vectors["vectors"] == vectors["chunks"] and vectors["vectors_digest"]
    assert report["retrieval"]["rrf_k"] == 60 and len(report["retrieval"]["digest"]) == 64
    assert comparable.coverage(variant)["vectors_digest"] == comparable.coverage(copy(variant, tmp_path, "again"))[
        "vectors_digest"]                                         # digest over the stored bytes, stable


def test_changed_chunks_and_incomplete_or_wrong_vectors_are_detected(index, tmp_path):
    changed = copy(index, tmp_path, "changed")
    with sqlite3.connect(changed) as db:
        db.execute("UPDATE chunks SET text = text || ' x' WHERE sequence = 0")
    embed_all(changed)
    report = comparable.verify(index, changed)
    assert not report["ok"] and [c["check"] for c in report["checks"] if not c["equal"]] == ["chunks_digest"]

    partial = copy(index, tmp_path, "partial")
    embed_all(partial, skip=1)
    vectors = comparable.coverage(partial)
    assert not vectors["complete"] and vectors["missing"] == 1
    assert not comparable.coverage(partial, dimensions=8)["complete"]          # wrong profile dimension

    broken = copy(index, tmp_path, "broken")
    embed_all(broken)
    with sqlite3.connect(broken) as db:
        db.execute("UPDATE embeddings SET vector = ? WHERE chunk = (SELECT min(chunk) FROM embeddings)",
                   (b"\0" * 16,))                              # not normalized
    assert comparable.coverage(broken)["not_normalized"] == 1
    assert comparable.coverage(index)["complete"] is False                      # no vectors at all


def test_rankings_compare_order_and_top_k(tmp_path):
    saved = {"rankings": {"q1": {"semantic": [{"chunk_id": c} for c in "abcd"]}}}
    assert comparable.compare_rankings(saved, saved)["identical"]
    swapped = {"rankings": {"q1": {"semantic": [{"chunk_id": c} for c in "abdc"]}}}
    result = comparable.compare_rankings(saved, swapped, k=3)
    assert not result["identical"]
    assert result["rankings"]["q1/semantic"]["first_difference"] == 3
    assert result["rankings"]["q1/semantic"]["top3_overlap"] == 2
    empty = {"rankings": {"q1": {"words-all": [], "semantic": [{"chunk_id": "a", "scores": {"cosine": 0.5}}]}}}
    drift = {"rankings": {"q1": {"words-all": [], "semantic": [{"chunk_id": "a", "scores": {"cosine": 0.5000004}}]}}}
    result = comparable.compare_rankings(empty, drift)
    assert result["identical"] and result["rankings"]["q1/words-all"]["identical"]       # two empty lists agree
    assert abs(result["rankings"]["q1/semantic"]["max_score_difference"] - 4e-7) < 1e-9
    assert not comparable.compare_rankings({"rankings": {}}, {"rankings": {}})["identical"]   # nothing compared


def test_command_line_exit_codes(index, tmp_path, capsys):
    variant = copy(index, tmp_path, "variant")
    assert cli.main(["coverage", str(variant)]) == 1
    embed_all(variant)
    out = tmp_path / "report.json"
    assert cli.main(["verify-comparable", "--baseline", str(index), "--candidate", str(variant),
                     "--out", str(out), "--dimensions", "4"]) == 0 and out.is_file()
    assert cli.main(["snapshot", str(tmp_path / "missing.sqlite3")]) == 2
