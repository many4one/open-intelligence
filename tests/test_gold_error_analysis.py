"""Error analysis of a finished gold measurement (scripts/gold_error_analysis.py).

The measurement is built here as ``evaluate_gold.py measure`` writes it, on a copy of the
real gold files, with rankings files whose hybrid list is the fusion of the two candidate
lists. The negative tests change one input at a time and expect a refusal (exit 2)."""

import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("gold_error_analysis", ROOT / "scripts/gold_error_analysis.py")
analysis = importlib.util.module_from_spec(spec)
spec.loader.exec_module(analysis)
ev = analysis.ev

OTHER = "e" * 64                      # a corpus document the gold standard does not assess
METRIC = {"recall_rel2": [1, 2], "recall_rel1": [2, 3], "fact_recall": [2, 3], "required_facts_met": [1, 1]}


def cid(name: str) -> str:
    return hashlib.sha256(name.encode()).hexdigest()[:40]


def hit(sha, chunk, title="t"):
    return {"chunk_id": chunk, "sha256": sha, "title": title}


def fuse(words, semantic, limit=50):
    """Reciprocal rank fusion as documents.service does it (independent of the script)."""
    scores = {}
    for ranked in (words[:50], semantic[:50]):
        for rank, h in enumerate(ranked, 1):
            entry = scores.setdefault((h["sha256"], h["chunk_id"]), {"rrf": 0.0, "hit": h})
            entry["rrf"] += 1.0 / (60 + rank)
    order = sorted(scores.items(), key=lambda x: (-x[1]["rrf"], x[0][0], x[0][1]))
    return [e["hit"] for _, e in order[:limit]]


class Case:
    """Gold copy, rankings files and a consistent results.json of one measurement."""

    def __init__(self, tmp_path, name="case"):
        self.dir = tmp_path / name
        self.gold = self.dir / "gold"
        shutil.copytree(ROOT / "eval/gold/v1", self.gold)
        self.docs = analysis._doc_shas(self.gold)
        self.questions = [q["id"] for q in json.loads((self.gold / "questions.json").read_text())["questions"]]
        self.spans = ev.evaluation_set(self.gold)[0]
        self.words, self.semantic = {"rankings": {}}, {"rankings": {}, "model": {"model": "m", "digest": "d"}}
        for q in self.questions:
            own = [s for s in self.spans if q in s["question_ids"]]
            filler = [hit(OTHER, cid(f"{q}-other-{i}"), "Andere Drucksache") for i in range(60)]
            # words-any: the first span at rank 1, then other documents; semantic: other documents
            # first, the second span at rank 3 and the first one again far down
            words = [hit(self.docs[own[0]["doc_id"]], cid(own[0]["span_id"]))] + filler[:49]
            semantic = filler[10:12] + [hit(self.docs[own[1]["doc_id"]], cid(own[1]["span_id"]))] + filler[12:59]
            self.words["rankings"][q] = {"words-all": [], "words-any": words}
            self.semantic["rankings"][q] = {"semantic": semantic, "hybrid": fuse(words, semantic)}
        self.write()

    def paths(self):
        return [self.dir / "rankings-words.json", self.dir / "rankings-semantic.json"]

    def write(self, keep_digests=False):
        """Rankings files and a results.json that, unless ``keep_digests``, names their SHA-256."""
        for path, data in zip(self.paths(), (self.words, self.semantic)):
            path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        if not keep_digests:
            self.results = self.measure()
        (self.dir / "results.json").write_text(json.dumps(self.results, ensure_ascii=False), encoding="utf-8")

    def measure(self):
        """Ranks as measure computes them: by chunk id, per question."""
        listed = json.loads((self.gold / "documents.json").read_text())["documents"]
        merged = analysis.rankings_by_question([self.words, self.semantic])
        rows = []
        for s in self.spans:
            row = {"span_id": s["span_id"], "fact_id": s["fact_id"], "doc_id": s["doc_id"],
                   "question_ids": s["question_ids"], "speaker": s["speaker"]["role"],
                   "relevance": 1 if s["speaker"]["role"] != "government" else 2,
                   "chunk_runs": [[cid(s["span_id"])]], "chunks": [cid(s["span_id"])], "chunk": "single",
                   "ambiguous": False, "context": "not_needed", "speaker_cue_in_chunk": True,
                   "doc_type_role": "government", "doc_type_misleads": s["speaker"]["role"] != "government"}
            for q in self.questions:
                if q in s["question_ids"]:
                    for mode, hits in merged[q].items():
                        position = {h["chunk_id"]: i + 1 for i, h in enumerate(hits[:50])}
                        row.setdefault("ranks", {})[mode] = ev.span_ranks(row["chunk_runs"], position)
                        row.setdefault("ranks_by_question", {}).setdefault(q, {})[mode] = row["ranks"][mode]
            rows.append(row)
        return {"format": ev.FORMAT, "basis": ev.evaluation_set(self.gold)[1], "gold_manifest": ev.manifest(self.gold),
                "inputs": {"corpus_sha256": listed[0]["text_original"]["corpus"]["sha256"],
                           "rankings": [{"file": p.name, "sha256": analysis.sha256_file(p)} for p in self.paths()]},
                "pipeline": {"processing_digest": "p" * 64, "chunker": "documents-chunker/v2",
                             "documents": {d["doc_id"]: {"sha256_matches": True,
                                                         "text_sha256": d["text_original"]["sha256"],
                                                         "retrieval_id": d["text_original"]["retrieval_id"]}
                                           for d in listed}},
                "metrics": {q: {m: {k: METRIC for k in ("5", "10", "20")}
                                for m in ("words-all", "words-any", "semantic", "hybrid")} for q in self.questions},
                "spans": rows}

    def args(self, *extra, rankings=None):
        paths = rankings if rankings is not None else self.paths()
        return (["--results", str(self.dir / "results.json"), "--gold", str(self.gold)]
                + [a for p in paths for a in ("--rankings", str(p))] + list(extra))


def run(case, capsys, *extra, rankings=None):
    code = analysis.main(case.args(*extra, rankings=rankings))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_consistent_inputs_are_analysed_with_relevance_classes_pool_and_shifts(tmp_path, capsys):
    case = Case(tmp_path)
    code, out, err = run(case, capsys, "--provenance", str(tmp_path / "prov.json"))
    assert code == 0, err
    first = {q: next(s for s in case.spans if q in s["question_ids"]) for q in case.questions}
    for label in ("relevance 2", "relevance >= 1", "relevance 0"):
        assert f"| {label} | hybrid |" in out                                 # each class reported apart
    assert "not in the returned list" in out and "not located in any chunk" in out
    assert "it does not show that the search could not find the span" in out
    assert all(f"- {q}: the hybrid list is exactly the RRF" in out for q in case.questions)
    # the first span: words-any rank 1, semantic beyond 50 -> RRF 1/61, pushed out of the hybrid top 5
    q = case.questions[0]
    assert f"| {first[q]['span_id']} | {q} |" in out and "| 0.01639 |" in out
    assert "not assessed: Andere Drucksache" in out                           # other documents: not judged
    assert "not relevant and not irrelevant" in out
    multi = [s["span_id"] for s in case.spans if len(s["question_ids"]) > 1]
    assert f"{len(case.spans) + len(multi)} pairs of {len(case.spans)} spans" in out
    record = json.loads((tmp_path / "prov.json").read_text())
    assert record["rankings"][0]["sha256"] == analysis.sha256_file(case.paths()[0])
    assert record["gold"]["manifest_sha256"] == analysis.sha256_file(case.gold / "MANIFEST.sha256")
    assert record["hybrid_fusion_reproduced"] == {q: True for q in case.questions}


def test_a_span_of_two_questions_is_counted_for_each_question(tmp_path, capsys):
    case = Case(tmp_path)
    head = {q: [s["span_id"] for s in case.spans if q in s["question_ids"]][:2] for q in case.questions}
    multi, q1, q2 = next((s, a, b) for s in case.spans if len(s["question_ids"]) > 1
                         for a, b in (s["question_ids"][:2], s["question_ids"][1::-1])
                         if s["span_id"] not in head[a] + head[b])
    case.words["rankings"][q1]["words-any"][5] = hit(case.docs[multi["doc_id"]], cid(multi["span_id"]))
    case.semantic["rankings"][q1]["hybrid"] = fuse(case.words["rankings"][q1]["words-any"],
                                                   case.semantic["rankings"][q1]["semantic"])
    case.write()
    code, out, err = run(case, capsys, "--k", "20")
    assert code == 0, err
    rel2 = [line for line in out.splitlines() if line.startswith("- in no returned list")][0]
    assert f"{multi['span_id']} ({q1}" not in rel2                       # found for one question ...
    row = next(r for r in case.results["spans"] if r["span_id"] == multi["span_id"])
    assert row["ranks_by_question"][q1]["words-any"]["lenient"] == 6
    assert row["ranks_by_question"][q2]["words-any"]["lenient"] is None   # ... not for the other


def changed(case, change):
    change(case)
    return case


NEGATIVE = {
    "gold file changed after the measurement": (
        lambda c: (c.gold / "questions.json").write_text((c.gold / "questions.json").read_text() + " "),
        "gold files"),
    "measurement made on other gold files": (
        lambda c: c.results["gold_manifest"].update({"gold.jsonl": "0" * 64}), "other gold files"),
    "other corpus": (lambda c: c.results["inputs"].update(corpus_sha256="1" * 64), "corpus of the run differs"),
    "other text original": (
        lambda c: next(iter(c.results["pipeline"]["documents"].values())).update(text_sha256="2" * 64),
        "text original of the run differs"),
    "rankings without recorded SHA-256 (older measurement)": (
        lambda c: [r.pop("sha256") for r in c.results["inputs"]["rankings"]], "does not record the SHA-256"),
    "span twice": (lambda c: c.results["spans"].append(copy.deepcopy(c.results["spans"][0])), "2 times"),
    "span missing": (lambda c: c.results["spans"].pop(), "spans of the gold files missing"),
    "mode missing in the measurement": (
        lambda c: c.results["metrics"][c.questions[0]].pop("semantic"), "lacks mode semantic"),
    "recorded ranks do not follow from the rankings": (
        lambda c: c.results["spans"][0]["ranks_by_question"][c.results["spans"][0]["question_ids"][0]].update(
            {"words-any": {"lenient": 2, "strict": 2}}), "do not follow from these rankings"),
    "no ranks per question": (
        lambda c: c.results["spans"][0].pop("ranks_by_question"), "no ranks per question"),
}


@pytest.mark.parametrize("name", NEGATIVE)
def test_inconsistent_measurement_is_refused(tmp_path, capsys, name):
    change, message = NEGATIVE[name]
    case = Case(tmp_path)
    change(case)
    case.write(keep_digests=True)
    code, out, err = run(case, capsys)
    assert code == 2 and out == "" and message in err, err


RANKINGS = {
    "rankings file changed after the measurement": (
        lambda c: c.words["rankings"][c.questions[0]]["words-any"].append(hit(OTHER, cid("late"))), True,
        "rankings files given here differ"),
    "duplicate chunk id in one list": (
        lambda c: c.words["rankings"][c.questions[0]]["words-any"].append(
            dict(c.words["rankings"][c.questions[0]]["words-any"][3])), False, "duplicate chunk ids"),
    "one chunk id for two documents": (
        lambda c: c.semantic["rankings"][c.questions[0]]["semantic"].append(
            hit("3" * 64, c.words["rankings"][c.questions[0]]["words-any"][5]["chunk_id"])), False,
        "stands for two documents"),
    "result without document SHA-256": (
        lambda c: c.words["rankings"][c.questions[0]]["words-any"][2].pop("sha256"), False,
        "has no document SHA-256"),
    "chunk id empty": (
        lambda c: c.words["rankings"][c.questions[0]]["words-any"][2].update(chunk_id=""), False,
        "without chunk id"),
    "mode failed in the rankings": (
        lambda c: c.semantic["rankings"][c.questions[1]].update(semantic={"error": "no vectors"}), False,
        "failed (no vectors)"),
}


@pytest.mark.parametrize("name", RANKINGS)
def test_inconsistent_rankings_are_refused(tmp_path, capsys, name):
    change, keep, message = RANKINGS[name]
    case = Case(tmp_path)
    change(case)
    case.write(keep_digests=keep)
    code, out, err = run(case, capsys)
    assert code == 2 and out == "" and message in err, err


def test_a_span_chunk_ranked_under_another_document_is_ambiguous_not_a_hit(tmp_path, capsys):
    case = Case(tmp_path)
    q = case.questions[0]
    own = case.words["rankings"][q]["words-any"][0]
    case.words["rankings"][q]["words-any"][0] = hit(OTHER, own["chunk_id"])        # same chunk id, other document
    case.semantic["rankings"][q]["hybrid"] = fuse(case.words["rankings"][q]["words-any"],
                                                  case.semantic["rankings"][q]["semantic"])
    case.write()                                       # measure (by chunk id only) would count it
    code, out, err = run(case, capsys)
    assert code == 2 and "assignment ambiguous" in err, err


def test_missing_rankings_file_and_invalid_parameters_are_refused(tmp_path, capsys):
    case = Case(tmp_path)
    code, out, err = run(case, capsys, rankings=case.paths()[:1])                 # semantic file missing
    assert code == 2 and "expected mode semantic not in the rankings" in err
    for extra in (["--k", "7"], ["--k", "0"], ["--earlier", str(case.dir / "results.json")]):
        with pytest.raises(SystemExit) as stop:
            analysis.main(case.args(*extra))
        assert stop.value.code == 2
    with pytest.raises(SystemExit):
        analysis.main(case.args(rankings=[case.paths()[0], case.paths()[0], case.paths()[1]]))
    capsys.readouterr()
    (case.dir / "results.json").write_text("{not json")
    code, out, err = run(case, capsys)
    assert code == 2 and "unreadable" in err


def earlier_case(tmp_path):
    case, before = Case(tmp_path), Case(tmp_path, "before")
    for row in before.results["spans"]:
        row["relevance"] = 2                                                    # labels before the review
    before.write(keep_digests=True)
    return case, before


def test_earlier_measurement_on_the_same_rankings_shows_the_label_effect(tmp_path, capsys):
    case, before = earlier_case(tmp_path)
    code, out, err = run(case, capsys, "--earlier", str(before.dir / "results.json"), "--earlier-gold",
                         str(before.gold), rankings=case.paths())
    assert code == 0, err
    assert "same rankings files (SHA-256 checked)" in out and "Relevance that counts, earlier -> now: 2 -> 1:" in out


COMPARISON = {
    "earlier on other rankings": (
        lambda b: b.results["inputs"]["rankings"][1].update(sha256="4" * 64), "other rankings files"),
    "earlier without rankings SHA-256": (
        lambda b: [r.pop("sha256") for r in b.results["inputs"]["rankings"]], "does not record the SHA-256"),
    "earlier on another corpus": (
        lambda b: b.results["inputs"].update(corpus_sha256="5" * 64), "corpus"),
    "earlier with another processing digest": (
        lambda b: b.results["pipeline"].update(processing_digest="6" * 64), "pipeline processing_digest"),
    "earlier gold files changed": (
        lambda b: (b.gold / "documents.json").write_text((b.gold / "documents.json").read_text() + " "),
        "earlier gold files"),
}


@pytest.mark.parametrize("name", COMPARISON)
def test_earlier_measurement_that_differs_in_more_than_labels_is_refused(tmp_path, capsys, name):
    change, message = COMPARISON[name]
    case, before = earlier_case(tmp_path)
    change(before)
    before.write(keep_digests=True)
    code, out, err = run(case, capsys, "--earlier", str(before.dir / "results.json"), "--earlier-gold",
                         str(before.gold), rankings=case.paths())
    assert code == 2 and out == "" and message in err, err


def test_earlier_gold_with_other_questions_is_not_a_label_comparison(tmp_path, capsys):
    case, before = earlier_case(tmp_path)
    path = before.gold / "questions.json"
    data = json.loads(path.read_text())
    data["questions"][0]["question"] += " (anders gefragt)"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    (before.gold / "MANIFEST.sha256").write_text("".join(f"{h}  {n}\n" for n, h in ev.manifest(before.gold).items()))
    assert ev.validate(before.gold) == [] and ev.manifest_problems(before.gold) == []
    before.results["gold_manifest"] = ev.manifest(before.gold)
    before.write(keep_digests=True)
    code, out, err = run(case, capsys, "--earlier", str(before.dir / "results.json"), "--earlier-gold",
                         str(before.gold), rankings=case.paths())
    assert code == 2 and "another questions.json" in err, err


def test_pool_is_not_claimed_when_the_hybrid_list_is_not_the_fusion_of_these_files(tmp_path, capsys):
    case = Case(tmp_path)
    q = case.questions[0]
    hybrid = case.semantic["rankings"][q]["hybrid"]
    hybrid[0], hybrid[1] = hybrid[1], hybrid[0]                   # e.g. semantic ranks of another computation
    case.write()
    code, out, err = run(case, capsys)
    assert code == 0, err
    assert f"- {q}: pool not determinable" in out


def test_source_role_confusion_is_named_for_a_claim_without_speaker_cue(tmp_path, capsys):
    case = Case(tmp_path)
    claim = next(r for r in case.results["spans"] if r["speaker"] == "questioners")
    q = claim["question_ids"][0]
    case.semantic["rankings"][q]["semantic"][0] = hit(case.docs[claim["doc_id"]], claim["chunk_runs"][0][0])
    case.semantic["rankings"][q]["hybrid"] = fuse(case.words["rankings"][q]["words-any"],
                                                  case.semantic["rankings"][q]["semantic"])
    case.write()
    next(r for r in case.results["spans"] if r["span_id"] == claim["span_id"])["speaker_cue_in_chunk"] = False
    case.write(keep_digests=True)
    code, out, err = run(case, capsys)
    assert code == 0, err
    assert "Source-role confusion possible" in out and f"{claim['span_id']} ({q}: questioners" in out
