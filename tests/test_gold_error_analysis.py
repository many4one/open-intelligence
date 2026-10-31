"""Error analysis of a finished gold measurement (scripts/gold_error_analysis.py)."""

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("gold_error_analysis", ROOT / "scripts/gold_error_analysis.py")
analysis = importlib.util.module_from_spec(spec)
spec.loader.exec_module(analysis)


def span(sid, speaker, relevance, ranks, chunk_id, **extra):
    return {"span_id": sid, "speaker": speaker, "relevance": relevance, "doc_id": "20/1", "question_ids": ["q1"],
            "chunks": [chunk_id], "chunk": extra.get("chunk", "single"), "context": "not_needed",
            "speaker_cue_in_chunk": extra.get("cue", True), "doc_type_misleads": extra.get("misleads", False),
            "doc_type_role": "government",
            "ranks": {m: {"lenient": r, "strict": r} for m, r in ranks.items()}}


def results(spans, metric):
    return {"metrics": {"q1": {m: {"10": metric} for m in ("words-any", "semantic")}}, "spans": spans}


METRIC = {"recall_rel2": [1, 2], "recall_rel1": [2, 3], "fact_recall": [2, 3], "required_facts_met": [1, 1]}


def test_outcomes_speakers_origin_and_label_effect():
    spans = [span("G1", "government", 2, {"words-any": 3, "semantic": None}, "c1"),
             span("G2", "questioners", 1, {"words-any": None, "semantic": 1}, "c2", cue=False, misleads=True),
             span("G3", "government", 2, {"words-any": 30, "semantic": None}, "c3", chunk="split"),
             span("G4", "government", 2, {"words-any": None, "semantic": None}, "c4")]
    rankings = {"q1": {"words-any": [{"chunk_id": "x", "sha256": "other", "title": "Andere Drucksache"},
                                     {"chunk_id": "y", "sha256": "own", "title": "t"},
                                     {"chunk_id": "c1", "sha256": "own", "title": "t"}],
                       "semantic": [{"chunk_id": "c2", "sha256": "own", "title": "t"}]}}
    earlier = results([{**s, "relevance": 2} for s in spans] + [span("G9", "government", 1, {}, "c9")],
                      {**METRIC, "recall_rel2": [1, 4]})
    text = analysis.analyse(results(spans, METRIC), rankings, {"own": "20/1"}, earlier)
    assert "| q1 | words-any | 1/4 -> 1/2 |" in text                       # the denominator change is shown
    assert "no longer counted: G9" in text and "2 -> 1: 1" in text
    assert "| words-any | 1 | 1 | 2 |" in text and "| semantic | 1 | 0 | 3 |" in text
    assert "Only words-any: G1." in text and "Only semantic: G2." in text
    assert "| government | 3 | 3/0/0 | 1 | 0 | 1 |" in text
    assert "G2 (questioners, questions q1, semantic 1)" in text              # a claim at the top of a list
    assert "quote split over two chunks: 1 spans, 0 found (G3)" in text
    assert "| q1 | words-any | 2/3 | 1 | Andere Drucksache (1) |" in text  # other documents counted, not judged
    assert "in no ranking of any mode (top 50): 1 of 3: G4 (20/1)" in text and "G3 (30)" in text
    assert "| 3 | Ds 20/1 **G1** | – |" in text


def test_command_line(tmp_path, capsys):
    (tmp_path / "results.json").write_text(json.dumps(results([span("G1", "government", 2, {"words-any": 1}, "c1")],
                                                              METRIC)))
    (tmp_path / "documents.json").write_text(json.dumps({"documents": [{"doc_id": "20/1",
                                                                        "text_original": {"sha256": "own"}}]}))
    (tmp_path / "r.json").write_text(json.dumps({"rankings": {"q1": {"words-any": [
        {"chunk_id": "c1", "sha256": "own", "title": "t"}]}}}))
    assert analysis.main(["--results", str(tmp_path / "results.json"), "--documents", str(tmp_path / "documents.json"),
                          "--rankings", str(tmp_path / "r.json")]) == 0
    assert "| 1 | Ds 20/1 **G1** |" in capsys.readouterr().out
