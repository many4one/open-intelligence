"""Finalization of the gold standard from the owner's review decisions (scripts/finalize_gold.py):
complete or nothing, no filling in, history kept, deterministic, validated before writing."""

import importlib.util
import json
from pathlib import Path
import shutil
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from open_intelligence.review import gold as review  # noqa: E402
sys.path.insert(0, str(Path(__file__).parent))
from gold_fixture import reviewed_copy  # noqa: E402

spec = importlib.util.spec_from_file_location("finalize_gold", ROOT / "scripts/finalize_gold.py")
finalize = importlib.util.module_from_spec(spec)
spec.loader.exec_module(finalize)
REJECT = ("G9", "G10", "G34")                                   # spans that carry no required fact


def copy(tmp_path, name="repo"):
    return reviewed_copy(tmp_path, name)                         # the state the owner reviewed


def decide(directory, path, *, skip=(), review_again=(), reject=REJECT):
    gold = review.GoldSet.load(directory)
    store = review.DecisionStore(path)
    owner = {s: review.owner_decisions(gold, s) for s in gold.ids()}
    for sid in gold.ids():
        if sid in skip:
            continue
        status = "needs_review" if sid in review_again else "rejected" if sid in reject else "confirmed"
        relevance = 0 if sid in reject else owner[sid].get("relevance", 1)
        store.add(gold, sid, status=status, relevance=relevance, comment="geprüft" if sid == "G1" else "")
    store.add(gold, "G2", relevance=1, acknowledge_owner_change=True)        # revises the owner's 2 of 28.10.
    return path.read_text(encoding="utf-8")


def test_a_complete_review_is_applied_by_the_rules_and_validates(tmp_path):
    directory = copy(tmp_path)
    text = decide(directory, tmp_path / "decisions.jsonl")
    before = {n: (directory / n).read_bytes() for n in ("adjudications.jsonl", "questions.json", "documents.json")}
    plan = finalize.plan(directory, text, "gold-review/owner@test")
    assert plan["problems"] == [] and plan["counts"] == {"confirmed": 99, "rejected": 3, "needs_review": 0,
                                                         "undecided": 0}
    assert plan["revisions"] == [{"span_id": "G2", "field": "relevance", "from": 2, "to": 1}]
    assert finalize.apply(plan, directory) == []
    ev = plan["ev"]
    gold_lines = ev.load_jsonl(directory / "gold.jsonl")
    assert len(gold_lines) == 99 and all(g["status"] == "confirmed" for g in gold_lines)
    rejected = [c["span_id"] for c in ev.load_jsonl(directory / "candidates.jsonl") if c["status"] == "rejected"]
    assert rejected == list(REJECT)
    after = (directory / "adjudications.jsonl").read_bytes()
    assert after.startswith(before["adjudications.jsonl"])                     # earlier lines kept unchanged
    added = [json.loads(x) for x in after[len(before["adjudications.jsonl"]):].decode().splitlines()]
    g2 = [a for a in added if a["span_id"] == "G2" and a["field"] == "relevance"]
    assert g2[0]["value"] == 1 and g2[0]["replaces"]["value"] == 2 and g2[0]["source"].startswith("gold-review/owner@test")
    assert next(a for a in added if a["span_id"] == "G1")["reason"] == "geprüft"
    assert (directory / "questions.json").read_bytes() == before["questions.json"]
    assert ev.validate(directory) == [] and ev.manifest_problems(directory) == []
    spans, basis, done = ev.evaluation_set(directory)
    assert basis == "gold (owner-adjudicated)" and len(spans) == 99
    # applying the same decisions again is refused: they were made on the gold files before
    again = finalize.plan(directory, text, "gold-review/owner@test")
    assert any("made on other gold files" in p for p in again["problems"])


def test_finalization_is_deterministic(tmp_path):
    first, second = copy(tmp_path, "a"), copy(tmp_path, "b")
    text = decide(first, tmp_path / "decisions.jsonl")
    for directory in (first, second):
        assert finalize.apply(finalize.plan(directory, text, "gold-review/owner@test"), directory) == []
    for name in ("adjudications.jsonl", "candidates.jsonl", "gold.jsonl", "MANIFEST.sha256"):
        assert (first / name).read_bytes() == (second / name).read_bytes(), name


def test_missing_or_contradicting_decisions_stop_without_filling_in(tmp_path):
    directory = copy(tmp_path)
    plan = finalize.plan(directory, decide(directory, tmp_path / "d1.jsonl", skip=("G5",), review_again=("G6",)),
                         "src")
    assert "G5: no final status (no decision)" in plan["problems"] and "G5: no relevance" in plan["problems"]
    assert "G6: no final status (needs_review)" in plan["problems"]
    lines = [json.loads(x) for x in decide(directory, tmp_path / "d2.jsonl").splitlines()]
    for r in lines:
        if r["span_id"] == "G9" and r["field"] == "relevance":
            r["value"] = 2                                                    # rejected with relevance 2
    plan = finalize.plan(directory, "".join(json.dumps(r) + "\n" for r in lines), "src")
    assert "G9: rejected but relevance 2 (contradiction)" in plan["problems"]
    for r in lines:                          # a correct record that does not help the question: allowed
        if r["span_id"] == "G1" and r["field"] == "relevance":
            r["value"] = 0
    assert not any(p.startswith("G1:") for p in finalize.plan(
        directory, "".join(json.dumps(r) + "\n" for r in lines), "src")["problems"])
    for r in lines:
        if r["span_id"] == "G2" and r["field"] == "relevance" and r["changes_owner_decision"]:
            r["changes_owner_decision"] = None                                # an unacknowledged change
    assert any("without acknowledgement" in p for p in finalize.plan(
        directory, "".join(json.dumps(r) + "\n" for r in lines), "src")["problems"])
    before = (directory / "gold.jsonl").read_bytes()
    assert finalize.main(["--gold", str(directory), "--decisions", str(tmp_path / "d1.jsonl"), "--source", "src",
                          "--write"]) == 1
    assert (directory / "gold.jsonl").read_bytes() == before                   # nothing written


def test_rejecting_the_only_span_of_a_required_fact_is_not_written(tmp_path):
    directory = copy(tmp_path)
    text = decide(directory, tmp_path / "decisions.jsonl", reject=REJECT + ("G28", "G33"))   # C-spengel-28.5
    plan = finalize.plan(directory, text, "src")
    assert plan["problems"] == []
    before = {n: (directory / n).read_bytes() for n in ("adjudications.jsonl", "candidates.jsonl", "gold.jsonl")}
    problems = finalize.apply(plan, directory)
    assert any("required fact C-spengel-28.5 (owner) has no span" in p for p in problems)
    assert {n: (directory / n).read_bytes() for n in before} == before        # the originals are untouched


def test_decisions_on_other_gold_files_are_refused(tmp_path):
    directory = copy(tmp_path)
    text = decide(directory, tmp_path / "decisions.jsonl")
    notes = json.loads((directory / "questions.json").read_text(encoding="utf-8"))
    (directory / "questions.json").write_text(json.dumps(notes, ensure_ascii=False, indent=2), encoding="utf-8")
    ev = review.evaluator(directory.parents[2])
    (directory / "MANIFEST.sha256").write_text("".join(f"{h}  {n}\n" for n, h in ev.manifest(directory).items()))
    plan = finalize.plan(directory, text, "src")
    assert plan["problems"] and all("made on other gold files" in p for p in plan["problems"])
    with pytest.raises(finalize.FinalizeError):
        finalize.plan(directory, text + "kein json\n", "src")
