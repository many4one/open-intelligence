"""Review interface without Streamlit: reference resolution (search result / statement ->
chunk -> original), disclosure checks, append-only ratings, the deliberate export and the
demo data. The Streamlit app itself is smoke-tested only where Streamlit is installed."""

import hashlib
import importlib.util
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from test_documents import AUTHORITY, no_network, process, root, store  # noqa: E402,F401 (fixtures)

from open_intelligence.cli_common import context  # noqa: E402
from open_intelligence.review import __main__ as launcher  # noqa: E402
from open_intelligence.review.ratings import (DEFAULT_EXPORT_FIELDS, RatingError, RatingStore, export,  # noqa: E402
                                              preview)
from open_intelligence.review.sources import CLAIMS_FORMAT, ReviewData, ReviewError  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PAGE = ("<html><body><h1>Bericht</h1>" + "".join(
    f"<h2>Abschnitt {i}</h2><p>Absatz {i}: " + "Die Prüfung der Vergaben ergab keine Auffälligkeiten. " * 12 + "</p>"
    for i in range(1, 4)) + "<p>Die Mehrkosten betragen zusammen 412.000 Euro.</p></body></html>").encode()


@pytest.fixture
def indexed(root):
    retrieval = store(root, None, PAGE, name="bericht.html")
    assert process(root, retrieval.retrieval_id).status == "indexed"
    return retrieval


def claims_run(tmp_path, claims):
    runs = tmp_path / "review" / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    (runs / "claims.json").write_text(json.dumps({"format": CLAIMS_FORMAT, "demo": True, "claims": claims}))
    return runs


def test_search_result_resolves_to_chunk_with_neighbours_metadata_and_original(root, indexed):
    d = ReviewData(root, actor="tester")
    hits = d.search("Mehrkosten 412.000")["results"]
    assert len(hits) == 1
    view = d.chunk(hits[0]["chunk_id"])
    chunk, document = view["chunk"], view["document"]
    assert chunk["sha256"] == indexed.sha256 and "412.000 Euro" in chunk["text"]
    assert view["previous"] and not view["next"]                       # last chunk: a predecessor, no successor
    assert view["previous"][0]["sequence"] == chunk["sequence"] - 1
    assert chunk["byte_start"] is not None and document["byte_basis"] == "mapped"
    assert view["sources"][0]["retrieval_id"] == indexed.retrieval_id
    assert view["index_version"]["processing_digest"] == document["processing_digest"]
    original = d.original(indexed.retrieval_id)
    assert original["kind"] == "html" and original["content"] == PAGE and "412.000 Euro" in original["text"]
    assert "412.000 Euro" in d.extracted_text(indexed.sha256)


def test_statement_quote_is_checked_now_and_mapped_to_its_chunk(root, indexed, tmp_path):
    runs = claims_run(tmp_path, [
        {"id": "c1", "statement": "Mehrkosten", "quote": "Die Mehrkosten betragen zusammen 412.000 Euro.",
         "retrieval_id": indexed.retrieval_id, "fact_id": "F-1"},
        {"id": "c2", "statement": "falsch", "quote": "Die Mehrkosten betragen 1 Mio. Euro.",
         "retrieval_id": indexed.retrieval_id},
        {"id": "c3", "statement": "ohne Original", "quote": "irgendwas", "retrieval_id": "0" * 32}])
    d = ReviewData(root, actor="tester", runs_dir=runs)
    run = d.run("claims.json")
    assert run["kind"] == "claims" and run["demo"] is True
    # c3 names no stored original: it cannot be checked and is not shown, whatever the file's "demo" mark says
    good, wrong = run["claims"]
    assert run["withheld"] == 1
    assert good["evidence"]["verified"] and good["evidence"]["chunks"][0]["method"] == "original byte ranges overlap"
    assert "412.000 Euro" in d.chunk(good["evidence"]["chunks"][0]["chunk_id"])["chunk"]["text"]
    assert wrong["evidence"]["status"] == "not_found" and wrong["evidence"]["chunks"] == []


def test_missing_documents_runs_and_chunks_are_errors_not_substitutes(root, indexed, tmp_path):
    runs = claims_run(tmp_path, [])
    d = ReviewData(root, actor="tester", runs_dir=runs)
    with pytest.raises(ReviewError, match="not available"):
        d.original("0" * 32)
    with pytest.raises(ReviewError, match="invalid"):
        d.original("../../etc/passwd")
    with pytest.raises(ReviewError, match="not in the document index"):
        d.chunk("no-such-chunk")
    with pytest.raises(ReviewError, match="no saved run"):
        d.run("../claims.json")
    (runs / "link.json").symlink_to(runs / "claims.json")
    assert d.runs() == ["claims.json"]                                 # symbolic links are not offered
    with pytest.raises(ReviewError, match="store directory not found"):
        ReviewData(tmp_path / "missing")


def test_chunk_of_a_deleted_original_is_withheld(root, indexed):
    d = ReviewData(root, actor="tester")
    chunk_id = d.search("Mehrkosten")["results"][0]["chunk_id"]
    context(root, None).originals().delete(indexed.retrieval_id, authority=AUTHORITY)
    view = ReviewData(root, actor="tester").chunk(chunk_id)
    assert "chunk" not in view and view["withheld"] == ["not_found"]


def test_ratings_are_append_only_per_reviewer_and_survive_a_restart(tmp_path):
    target = {"run_id": "r1", "query_id": "q1", "fact_id": None, "document_id": "a" * 64, "chunk_id": "c1"}
    first = RatingStore(tmp_path).add(reviewer="owner", value="relevant", target=target, reason="passt")
    second = RatingStore(tmp_path).add(reviewer="owner", value="partial", target=target, flags=["evidence_missing"])
    other = RatingStore(tmp_path).add(reviewer="chatgpt", value="not_relevant", target=target)
    again = RatingStore(tmp_path)                                         # a new process reads the same file
    assert [r["rating_id"] for r in again.all()] == [first["rating_id"], second["rating_id"], other["rating_id"]]
    assert again.current(target, "owner")["value"] == "partial" and second["supersedes"] == first["rating_id"]
    assert again.current(target, "chatgpt")["value"] == "not_relevant" and other["supersedes"] is None
    assert len(again.history(target)) == 3 and again.history({**target, "chunk_id": "c2"}) == []
    for bad in ({"value": "great"}, {"reviewer": "a b"}, {"flags": ["unknown"]}, {"target": {}}):
        with pytest.raises(RatingError):
            RatingStore(tmp_path).add(**{"reviewer": "owner", "value": "relevant", "target": target, **bad})


def test_export_writes_only_chosen_fields_with_a_manifest(tmp_path):
    target = {"run_id": "r1", "query_id": "q1", "fact_id": "F-1", "document_id": "a" * 64, "chunk_id": "c1"}
    ratings = [RatingStore(tmp_path).add(reviewer="owner", value="relevant", target=target, reason="vertraulich")]
    assert "reason" not in DEFAULT_EXPORT_FIELDS
    directory = export(ratings, DEFAULT_EXPORT_FIELDS, tmp_path)
    assert directory.parent == tmp_path / "exports"
    data = (directory / "ratings.jsonl").read_bytes()
    manifest = json.loads((directory / "manifest.json").read_text())
    assert manifest["files"]["ratings.jsonl"]["sha256"] == hashlib.sha256(data).hexdigest()
    written = json.loads(data)
    assert set(written) == set(DEFAULT_EXPORT_FIELDS) and "vertraulich" not in data.decode()
    assert preview(ratings, ["value", "chunk_id"]) == [{"chunk_id": "c1", "value": "relevant"}]
    for fields in ([], ["text"], ["value", "content"]):
        with pytest.raises(RatingError):
            export(ratings, fields, tmp_path)
    with pytest.raises(RatingError):
        export([], ["value"], tmp_path)


def test_demo_data_is_built_with_the_normal_pipeline_and_labelled(tmp_path):
    spec = importlib.util.spec_from_file_location("review_demo", ROOT / "scripts/review_demo.py")
    demo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(demo)
    store_dir, review_dir = tmp_path / "store", tmp_path / "review"
    assert demo.main(["--store", str(store_dir), "--review-dir", str(review_dir)]) == 0
    assert demo.main(["--store", str(store_dir), "--review-dir", str(review_dir)]) == 0      # repeatable
    d = ReviewData(store_dir, workspace="review-demo", runs_dir=review_dir / "runs")
    run = d.run("demo-claims.json")
    assert run["demo"] and "DEMO" in run["label"]
    status = {c["id"]: c["evidence"]["status"] for c in run["claims"]}
    assert status["c4"] == "not_found" and all(status[c] != "not_found" for c in ("c1", "c2", "c3"))
    chunk_id = next(c for c in run["claims"] if c["id"] == "c1")["evidence"]["chunks"][0]["chunk_id"]
    view = d.chunk(chunk_id)
    assert view["previous"] and view["next"] and view["sources"][0]["provider"] == "local-file"
    assert d.overview()["documents"] == 2


def test_launcher_needs_streamlit_and_a_store(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(launcher.importlib.util, "find_spec", lambda name: None)
    assert launcher.main(["--store", str(tmp_path)]) == 2 and "uv run --with streamlit" in capsys.readouterr().err
    monkeypatch.setattr(launcher.importlib.util, "find_spec", lambda name: object())
    assert launcher.main(["--store", str(tmp_path / "missing")]) == 2
    calls = []
    monkeypatch.setattr(launcher.subprocess, "call", lambda command, env: calls.append((command, env)) or 0)
    assert launcher.main(["--store", str(tmp_path), "--review-dir", str(tmp_path / "r")]) == 0
    command, env = calls[0]
    assert command[command.index("--server.address") + 1] == "127.0.0.1"
    assert command[command.index("--browser.gatherUsageStats") + 1] == "false"
    assert env["OI_REVIEW_STORE"] == str(tmp_path.resolve())


def test_streamlit_app_renders_the_demo(tmp_path, monkeypatch):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest
    spec = importlib.util.spec_from_file_location("review_demo", ROOT / "scripts/review_demo.py")
    demo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(demo)
    demo.main(["--store", str(tmp_path / "store"), "--review-dir", str(tmp_path / "review")])
    monkeypatch.setenv("OI_REVIEW_STORE", str(tmp_path / "store"))
    monkeypatch.setenv("OI_REVIEW_WORKSPACE", "review-demo")
    monkeypatch.setenv("OI_REVIEW_DIR", str(tmp_path / "review"))
    app = AppTest.from_file(str(ROOT / "src/open_intelligence/review/app.py"), default_timeout=30).run()
    assert not app.exception
    next(r for r in app.radio if r.label == "Quelle").set_value("Gespeicherte Runs").run()
    assert not app.exception and any("DEMONSTRATIONSDATEN" in w.value for w in app.warning)
    chunk_buttons = [b for b in app.button if b.label.startswith("Chunk ")]
    chunk_buttons[0].click().run()
    assert not app.exception and any("Chunk" in h.value for h in app.subheader)
