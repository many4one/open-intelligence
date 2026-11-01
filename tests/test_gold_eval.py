"""Gold-standard evaluation helper (scripts/evaluate_gold.py): matching ladder, chunk
coverage, failure classification, validation of the versioned gold files, and an
end-to-end measurement on a small store. No network, no models."""

import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).parent))
from test_documents import no_network, process, root, store  # noqa: E402,F401 (fixtures)
from gold_fixture import reviewed_copy  # noqa: E402

spec = importlib.util.spec_from_file_location("evaluate_gold", ROOT / "scripts/evaluate_gold.py")
gold = importlib.util.module_from_spec(spec)
sys.modules["evaluate_gold"] = gold          # dataclasses look the module up while it executes
spec.loader.exec_module(gold)
spec = importlib.util.spec_from_file_location("compare_search", ROOT / "scripts/compare_search.py")
compare_search = importlib.util.module_from_spec(spec)
spec.loader.exec_module(compare_search)


def test_ladder_levels_and_no_silent_repair():
    text = "Bei insgesamt 76 weiteren Fällen wurden\nbislang „205 Mio. Euro“ zurückgefordert. 15 genossen-\nschaftliche Kredit-\nDie Antwort wurde übermittelt.\ninstitute sowie Cum/Cum-\nGestaltungen."
    assert gold.find("insgesamt 76", text)[0] == "L0"
    level, start, end = gold.find('Fällen wurden bislang "205 Mio. Euro" zurückgefordert', text)
    assert level == "L1" and text[start:end].startswith("Fällen") and text[start:end].endswith("zurückgefordert")
    assert gold.find("15 genossenschaftliche", text)[0] == "L2"          # line-break hyphenation joined
    assert gold.find("Cum/Cum-Gestaltungen", text)[0] == "L2"            # break after the hyphen removed
    assert gold.find("Kreditinstitute sowie", text) is None              # a page footer is never removed
    assert gold.find("nicht im Text", text) is None


def test_numbers_are_not_cut_and_table_cells_are_found_in_their_table():
    text = ("Es gibt 253 Fälle.\nKalenderjahr Anzahl der Fälle\n2001 \u2002\u200214\n2002 \u2002\u20021\n253\n"
            "Institut 1 229 900 000,00\nInstitut 12 182 000,00")
    assert gold.find("2001 1", text) is None                                  # would cut 14
    assert gold.find("2002 1", text)[0] == "L1"
    start = gold.find("253", text, after="Kalenderjahr Anzahl der Fälle")[1]
    assert text[start - 1] == "\n" and start > text.index("Kalenderjahr")    # the total, not "253 Fälle"
    assert gold.find("253", text, after="fehlende Überschrift") is None
    assert gold.find("Institut 1 182 000,00", text) is None
    assert gold.find("Institut 1 229 900 000,00", text)[0] == "L0"


def test_required_facts_proposals_take_the_assessor_precedence():
    q = {"required_facts_proposals": {"claude": [["F-a"]], "chatgpt": [["F-b"], ["F-c"]]}}
    assert gold.required_facts(q) == ("chatgpt", q["required_facts_proposals"])
    assert gold.required_facts({"required_facts": [["F-a"]]}) == ("claude", {"claude": [["F-a"]]})
    assert gold.required_facts({"id": "x"}) == (None, {})


def test_pages_given_by_assessors_are_collected_for_comparison():
    span = {"span_id": "G40", "proposed_by": "chatgpt", "pdf_pages": [5]}
    adjudications = [{"span_id": "G40", "assessor": "owner", "field": "pdf_pages", "value": [4, 5]},
                     {"span_id": "G40", "assessor": "chatgpt", "field": "relevance", "value": 2},
                     {"span_id": "G1", "assessor": "chatgpt", "field": "pdf_pages", "value": [1]}]
    assert gold.proposed_pages(span, adjudications) == {"chatgpt": [5], "owner": [4, 5]}
    assert gold.proposed_pages({"span_id": "G1", "pdf_pages": None}, []) == {}


def test_l3_removes_running_headers_at_page_breaks_only():
    pages = ["Drucksache 21/915\nDeutscher Bundestag – 21. Wahlperiode\nAntwort\n"
             "Seite eins endet mit Kapitalertragsteuer\n\n",
             "Drucksache 21/915\n\n–2–\n\nDeutscher Bundestag – 21. Wahlperiode\n\nin Höhe von 5 Mio. Euro. Fußzeile\n\n",
             "Deutscher Bundestag – 21. Wahlperiode\n\n–3–\n\nDrucksache 21/915\n\nin Höhe von ca. 226,7 Mio. Euro.\n",
             "Drucksache 21/915\n\n–4–\n\nDeutscher Bundestag – 21. Wahlperiode\n\nLetzte Seite."]
    text = "\f".join(pages)
    assert gold.find("Fußzeile Deutscher Bundestag – 21. Wahlperiode –3– Drucksache 21/915 in Höhe", text)[0] == "L1"
    hit = gold.find("Kapitalertragsteuer in Höhe von 5 Mio. Euro", text)
    assert hit[0] == "L3" and "–2–" in text[hit[1]:hit[2]]
    assert gold.find("Fußzeile in Höhe von ca. 226,7 Mio. Euro", text)[0] == "L3"
    assert gold.find("Seite eins endet mit Kapitalertragsteuer in Höhe", text)[0] == "L3"
    assert all(start > len(pages[0]) for start, _ in gold.running_headers(text))     # first page untouched
    assert gold.find("Kapitalertragsteuer Drucksache 21/915 in Höhe", text) is None   # nothing left half-removed
    assert gold.find("in Höhe von 5 Mio. Euro. in Höhe", text) is None               # page text stays
    assert gold.running_headers("ohne Seitenwechsel") == []


def test_unverified_quotes_get_a_diagnosis_not_a_correction():
    d = gold.diagnose("Bei insgesamt 81 weiteren Fällen wurden", "Text: Bei insgesamt 81 weiteren\nFall wurden.")
    assert d["leading_words_found"] == 4 and d["of_words"] == 6 and d["pdf_text_from_match"].startswith("Bei insgesamt")
    assert gold.diagnose("fehlt ganz", "Text") == {"leading_words_found": 0, "of_words": 2}


def test_covering_chunks_single_split_missing():
    chunks = [{"chunk_id": "a", "text": "Erster Satz. In den"}, {"chunk_id": "b", "text": "Vergleichsperioden 75 Prozent."},
              {"chunk_id": "c", "text": "Anderes."}]
    assert gold.covering("Erster Satz.", chunks) == ([["a"]], "L0")
    assert gold.covering("In den Vergleichsperioden 75 Prozent.", chunks)[0] == [["a", "b"]]
    assert gold.covering("fehlt", chunks) == ([], None)


def test_classification_takes_the_first_failing_stage():
    base = {"pdf": "verified", "rendition": "L1", "extraction": "L1", "chunk": "single", "context": "lost",
            "speaker_cue_in_chunk": False, "doc_type_misleads": True, "ranks": {"m": {"lenient": 12, "strict": 12}}}
    assert gold.classify(base, "m", 10) == {"outcome": "ranking", "risks": ["context_loss", "speaker_cue_missing",
                                                                            "doc_type_speaker_mismatch"]}
    assert gold.classify(base, "m", 20)["outcome"] == "hit"
    assert gold.classify({**base, "ranks": {"m": {"lenient": None, "strict": None}}}, "m", 20)["outcome"] == "retrieval"
    assert gold.classify({**base, "rendition": None}, "m", 20)["outcome"] == "source_rendition"
    assert gold.classify({**base, "pdf": "unverified"}, "m", 20)["outcome"] == "unverified"


def test_repository_gold_files_are_valid_and_layers_separate():
    directory = ROOT / "eval/gold/v1"
    assert gold.validate(directory) == []
    assert gold.main(["validate", "--gold", str(directory)]) == 0           # files match MANIFEST.sha256
    candidates = gold.load_jsonl(directory / "candidates.jsonl")
    assert {c["status"] for c in candidates} <= {"candidate", "rejected"}  # confirmed copies live in gold.jsonl
    assert {c["proposed_by"] for c in candidates if int(c["span_id"][1:]) <= 33} == {"claude"}
    assert {c["proposed_by"] for c in candidates if int(c["span_id"][1:]) > 33} == {"chatgpt"}
    assert len({c["span_id"] for c in candidates}) == len(candidates)
    confirmed = gold.load_jsonl(directory / "gold.jsonl")
    owner_status = {a["span_id"]: a["value"] for a in gold.load_jsonl(directory / "adjudications.jsonl")
                    if a["assessor"] == "owner" and a["field"] == "status"}
    assert {g["span_id"] for g in confirmed} == {s for s, v in owner_status.items() if v == "confirmed"}
    assert all(g["status"] == "confirmed" for g in confirmed)               # nothing confirmed without the owner
    assert all(a["final"] is False for a in gold.load_jsonl(directory / "adjudications.jsonl") if a["assessor"] != "owner")
    schema = json.loads((directory / "schema.json").read_text())
    span = schema["$defs"]["span"]["properties"]
    assert tuple(span["speaker"]["properties"]["role"]["enum"]) == gold.ROLES
    assert tuple(span["number_semantics"]["items"]["properties"]["kind"]["enum"]) == gold.NUMBER_KINDS
    assert tuple(span["number_semantics"]["items"]["properties"]["flags"]["items"]["enum"]) == gold.NUMBER_FLAGS
    owner = [a for a in gold.load_jsonl(directory / "adjudications.jsonl") if a["assessor"] == "owner"]
    assert owner and all(a["final"] for a in owner)                        # owner decisions are final, others not


def test_validation_rejects_unconfirmed_gold_and_unknown_values(tmp_path):
    directory = tmp_path / "gold"
    shutil.copytree(ROOT / "eval/gold/v1", directory)
    record = gold.load_jsonl(directory / "candidates.jsonl")[0]
    (directory / "gold.jsonl").write_text(json.dumps({**record, "speaker": {"role": "chatbot"}}) + "\n")
    problems = gold.validate(directory)
    assert any("only confirmed" in p for p in problems) and any("speaker.role" in p for p in problems)
    assert gold.main(["validate", "--gold", str(directory)]) == 1


def test_measure_end_to_end_on_a_small_store(root, tmp_path, capsys):
    text = ("Antwort der Bundesregierung\nV o r b e m e r k u n g  d e r  F r a g e s t e l l e r\n"
            "Der geschätzte Schaden beläuft sich auf 28,5 Mrd. Euro.\n"
            "Zum Stichtag 31. Dezember 2024 befinden sich 253 Cum/Cum-Verdachtsfälle in Bearbeitung.\n"
            "Bei insgesamt 81 weiteren Fällen wurden 226,7 Mio. Euro zurückgefordert.")
    original = store(root, None, json.dumps({"id": "1", "text": text}).encode(), provider="dip", name="1",
                     content_type="application/json")
    assert process(root, original.retrieval_id).status == "indexed"
    directory = tmp_path / "gold"
    directory.mkdir()
    (directory / "questions.json").write_text(json.dumps({"questions": [
        {"id": "q1", "question": "Cum/Cum Verdachtsfälle zurückgefordert", "required_facts": [["F-new"]]},
        {"id": "q2", "question": "unauffindbar", "required_facts": [["F-new"]]}]}))
    (directory / "documents.json").write_text(json.dumps({"documents": [
        {"doc_id": "21/1", "dip_id": "1", "type": "Antwort", "text_original": {"retrieval_id": original.retrieval_id,
                                                                              "sha256": original.sha256}}]}))
    span = {"status": "candidate", "question_ids": ["q1"], "doc_id": "21/1", "dip_id": "1", "stichtag": None,
            "number_semantics": [], "supersedes": [], "superseded_by": [], "needs_context": False, "context_anchors": []}
    rows = [{**span, "question_ids": ["q1", "q2"], "span_id": "G1", "fact_id": "F-new", "quote": "Bei insgesamt 81 weiteren Fällen",
             "speaker": {"role": "government"}, "needs_context": True, "context_anchors": ["Cum/Cum", "31. Dezember 2024"]},
            {**span, "span_id": "G2", "fact_id": "C-claim", "quote": "Schaden beläuft sich auf 28,5 Mrd. Euro",
             "speaker": {"role": "questioners"}}]
    (directory / "candidates.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (directory / "gold.jsonl").write_text("")
    (directory / "adjudications.jsonl").write_text("".join(json.dumps({"span_id": "G1", "assessor": a, "field": "relevance",
                                                                       "value": v, "final": False}) + "\n"
                                                           for a, v in (("claude", 1), ("chatgpt", 2))))
    sealed(directory)
    rankings = tmp_path / "rankings.json"
    assert compare_search.main(["--store", str(root), "--questions", str(directory / "questions.json"),
                                "--out", str(rankings), "--limit", "50"]) == 0
    out = tmp_path / "out"
    assert gold.main(["measure", "--store", str(root), "--gold", str(directory), "--rankings", str(rankings),
                      "--out", str(out)]) == 0
    result = json.loads((out / "results.json").read_text())
    by_id = {r["span_id"]: r for r in result["spans"]}
    assert result["basis"].startswith("PROVISIONAL")
    assert by_id["G1"]["rendition"] == "L0" and by_id["G1"]["chunk"] == "single" and by_id["G1"]["context"] == "in_chunk"
    assert by_id["G2"]["doc_type_misleads"] is True and by_id["G2"]["speaker_cue_in_chunk"] is True
    shared = by_id["G1"]
    assert shared["ranks"]["words-any"]["lenient"] is None  # legacy restore field stays unchanged
    assert shared["ranks_by_question"]["q1"]["words-any"]["lenient"] == 1
    assert shared["ranks_by_question"]["q2"] == shared["ranks"]
    assert shared["classification_by_question"]["q1"]["words-any"]["10"]["outcome"] == "hit"
    assert shared["classification_by_question"]["q2"]["words-any"]["10"]["outcome"] == "retrieval"
    assert result["inputs"]["rankings"][0]["sha256"] == hashlib.sha256(rankings.read_bytes()).hexdigest()
    assert by_id["G1"]["relevance"] == 2 and by_id["G1"]["relevance_by"] == "chatgpt"   # chatgpt before claude
    assert by_id["G2"]["relevance_by"] is None and by_id["G2"]["relevance"] is None     # unassessed: not counted
    assert result["summary"]["unassessed"] == 1 and result["metrics"]["q1"]["words-any"]["10"]["unassessed_spans"] == 1
    assert result["metrics"]["q1"]["words-any"]["10"]["answer_coverage"] is True
    assert result["metrics"]["q2"]["words-any"]["10"]["answer_coverage"] is False
    assert result["summary"]["spans"] == 2 and result["summary"]["span_question_pairs"] == 3
    assert result["pipeline"]["documents"]["21/1"]["rechunk_identical_text"] is True
    report = (out / "report.md").read_text()
    assert "PROVISIONAL" in report and "lower bound" in report and "| G1 |" in report
    assert "| 2 chatgpt (claude 1) |" in report
    assert "| G1 | q1 |" in report and "| G1 | q2 |" in report
    assert "| G1 | q1, q2 |" not in report
    # A verified shared span must have separate hit/miss outcomes, independent of the
    # legacy last-question fields. This fixture does not need a real PDF or known gold question.
    shared["pdf"] = "verified"
    report = gold.render(result, [{"id": "q1", "question": "one"}, {"id": "q2", "question": "two"}])
    lines = [line for line in report.splitlines() if line.startswith("| G1 |")]
    assert "words-any 1" in lines[0] and "words-any: hit" in lines[0]
    assert "words-any >50" in lines[1] and "words-any: retrieval" in lines[1]
    del shared["ranks_by_question"]
    historical = gold.render(result, [])
    assert all("unknown" in line for line in historical.splitlines() if line.startswith("| G1 |"))
    diagnostics = json.loads(rankings.read_text())["diagnostics"]
    assert diagnostics["index_before_search"] == diagnostics["index_after_search"]
    assert diagnostics["queries"]["q1"]["words-any"]["candidate_union_count"] == 1
    repeated = tmp_path / "rankings-repeated.json"
    assert compare_search.main(["--store", str(root), "--questions", str(directory / "questions.json"),
                                "--out", str(repeated), "--limit", "50"]) == 0
    original_ranking, repeated_ranking = json.loads(rankings.read_text()), json.loads(repeated.read_text())
    original_ranking.pop("timing")
    repeated_ranking.pop("timing")
    assert original_ranking == repeated_ranking
    # Reversing the questions must change only the legacy last-question rank view.
    questions = json.loads((directory / "questions.json").read_text())
    questions["questions"].reverse()
    (directory / "questions.json").write_text(json.dumps(questions))
    sealed(directory)
    second = tmp_path / "second"
    assert gold.main(["measure", "--store", str(root), "--gold", str(directory), "--rankings", str(rankings),
                      "--out", str(second)]) == 0
    reversed_result = json.loads((second / "results.json").read_text())
    assert reversed_result["metrics"] == result["metrics"]
    reversed_shared = next(r for r in reversed_result["spans"] if r["span_id"] == "G1")
    assert reversed_shared["classification_by_question"] == shared["classification_by_question"]
    assert reversed_shared["ranks"]["words-any"]["lenient"] == 1



# -- review follow-up (PR #51): regression tests ---------------------------------------------------

def test_numbers_with_thousands_and_decimal_separators_are_not_cut():
    text = ("Insgesamt 1.253 Fälle; 2,5 Mio. Euro; 1.185,5 Mio.; Institut 1 229 900 000,00\n"
            "Stand 31. Dezember 2024 253\nFälle. Wert in Mio. Euro\n1.185 264 2.628\nEnde")
    assert gold.find("253 Fälle;", text) is None                      # "1.253": thousands separator before
    assert gold.find("5 Mio. Euro", text) is None                     # "2,5": decimal separator before
    assert gold.find("1.185", text)[1] == text.index("1.185 264")     # not the "1.185" of "1.185,5"
    assert gold.find("900 000,00", text) is None                      # inside "229 900 000,00"
    assert gold.find("Institut 1 229", text) is None                  # would cut "229 900 000,00"
    assert gold.find("Institut 1 229 900 000,00", text)[0] == "L0"
    start = gold.find("253", text)[1]                                 # a four-digit year is no thousands group
    assert text[start - 5:start] == "2024 "
    assert gold.find("1.185 264 2.628", text)[0] == "L0"
    assert gold.whole_numbers("253", "a 253", 2, 5) is True        # "a" is no number
    assert gold.whole_numbers("253", "12 253", 3, 6) is False       # narrow no-break space groups


def test_repeated_table_captions_bound_the_table_and_ambiguous_cells_are_reported():
    caption = "Finanzielle Rückstellungen nach Instituten"
    text = (f"Einleitung: Institut 9 15 043 417,00 im Text.\n{caption}\nInstitut 1 229 900 000,00\n"
            f"Institut 8 7 446 037,00\n{caption}\nInstitut 9 15 043 417,00\nInstitut 10 942 053,00\n"
            f"Andere Tabelle\nInstitut 1 229 900 000,00")
    second = text.index(caption, text.index(caption) + 1)
    assert gold.find("Institut 9 15 043 417,00", text, after=caption)[1] > second   # the continued table
    assert gold.find("Institut 9 15 043 417,00", text)[1] < text.index(caption)     # without caption: the first
    level, hits = gold.find_all("Institut 1 229 900 000,00", text, after=caption)
    assert level == "L0" and len(hits) == 2          # both within TABLE_WINDOW of a caption: reported, not resolved
    assert gold.find_all("Institut 8 7 446 037,00", text, after=caption)[1] == [
        (text.index("Institut 8"), text.index("Institut 8") + len("Institut 8 7 446 037,00"))]
    assert gold.find("Institut 10 942 053,00", text, after="Keine Überschrift") is None


def test_covering_assigns_table_cells_and_ambiguous_quotes_to_the_right_chunks():
    caption = "Finanzielle Rückstellungen nach Instituten"
    chunks = [{"chunk_id": "a", "text": f"Text Institut 9 15 043 417,00 und mehr.\n{caption}\nInstitut 1 229 900 000,00"},
              {"chunk_id": "b", "text": f"{caption}\nInstitut 9"},
              {"chunk_id": "c", "text": "15 043 417,00\nSektor Öffentlich-rechtlich Genossenschaftlich"},
              {"chunk_id": "d", "text": "Sektor Öffentlich-rechtlich Genossenschaftlich\nWert"}]
    assert gold.covering("Institut 9 15 043 417,00", chunks, caption) == ([["b", "c"]], "L1")   # not chunk a
    assert gold.covering("Institut 1 229 900 000,00", chunks, caption) == ([["a"]], "L0")
    runs, _ = gold.covering("Sektor Öffentlich-rechtlich Genossenschaftlich", chunks)
    assert runs == [["c"], ["d"]]                                        # every match, in document order


def test_span_ranks_need_every_part_of_a_split_span_for_strict():
    position = {"a": 3, "b": 12, "d": 7}
    assert gold.span_ranks([["a", "b"]], position) == {"lenient": 3, "strict": 12}
    assert gold.span_ranks([["a", "c"]], position) == {"lenient": 3, "strict": None}   # part c not retrieved
    assert gold.span_ranks([["a", "c"], ["d"]], position) == {"lenient": 3, "strict": 7}
    assert gold.span_ranks([], position) == {"lenient": None, "strict": None}


def _row(span_id, relevance, chunks, *, fact=None, table=None, mode="m"):
    return {"span_id": span_id, "fact_id": fact or "F-" + span_id, "table_id": table, "relevance": relevance,
            "chunk_runs": [chunks] if chunks else [], "ranks": {mode: gold.span_ranks([chunks] if chunks else [],
                                                                                        {"c1": 1, "c2": 2, "c3": 3})}}


def test_precision_counts_only_chunks_of_positively_relevant_spans():
    question = {"id": "q", "required_facts_proposals": {"chatgpt": [["F-G1"]]}}
    rows = [_row("G1", 2, ["c1"]), _row("G2", 0, ["c2"]), _row("G3", None, ["c3"])]
    m = gold.question_metrics(question, rows, ["c1", "c2", "c3", "x"], set(), "m", 4)
    assert m["precision_lower_bound"] == [1, 4]              # c2 (relevance 0) and c3 (unassessed) do not count
    assert m["recall_rel1"] == [1, 1] and m["unassessed_spans"] == 1 and m["answer_coverage"] is True
    rows = [_row("G1", 0, ["c1"]), _row("G4", 1, ["c1"])]    # the same chunk holds a relevant span: it counts
    assert gold.question_metrics(question, rows, ["c1"], set(), "m", 1)["precision_lower_bound"] == [1, 1]


def test_stale_figures_use_both_supersession_directions_within_the_question():
    spans = [{"span_id": "G2", "superseded_by": ["G4"], "supersedes": []},
             {"span_id": "G4", "superseded_by": [], "supersedes": ["G2"]},
             {"span_id": "G14", "superseded_by": [], "supersedes": ["G2"]},      # recorded on one side only
             {"span_id": "G15", "superseded_by": ["G13"], "supersedes": []}]
    pairs = gold.supersession(spans)
    assert pairs == {("G2", "G4"), ("G2", "G14"), ("G15", "G13")}
    question = {"id": "q"}
    old, new = _row("G2", 2, ["c1"]), _row("G4", 2, [])        # the older figure is retrieved, the newer not
    assert gold.question_metrics(question, [old, new], ["c1"], pairs, "m", 1)["stale_figure_only"] == ["G2"]
    assert gold.question_metrics(question, [old], ["c1"], pairs, "m", 1)["stale_figure_only"] == []   # newer elsewhere
    newer_found = _row("G4", 2, ["c2"])
    assert gold.question_metrics(question, [old, newer_found], ["c1", "c2"], pairs, "m", 2)["stale_figure_only"] == []
    assert gold.question_metrics(question, [_row("G15", 2, ["c1"]), _row("G13", 2, [])], ["c1"], pairs, "m",
                                 1)["stale_figure_only"] == ["G15"]


def sealed(directory):
    """Schema and manifest for a small gold directory, as a reviewed change would add them."""
    shutil.copy(ROOT / "eval/gold/v1/schema.json", directory / "schema.json")
    assert gold.main(["validate", "--gold", str(directory), "--write-manifest"]) == 0


def _gold_copy(tmp_path):
    """The gold files in the state the owner reviewed (before finalization), to change in tests."""
    return reviewed_copy(tmp_path, "reviewed")


def _write(directory, name, records):
    (directory / name).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")


def _owner(span_id, field, value):
    return {"span_id": span_id, "assessor": "owner", "field": field, "value": value, "final": True}


def test_validation_enforces_the_schema_and_the_separation_of_layers(tmp_path):
    directory = _gold_copy(tmp_path)
    candidates = gold.load_jsonl(directory / "candidates.jsonl")
    adjudications = gold.load_jsonl(directory / "adjudications.jsonl")
    first = candidates[0]

    def problems(candidates=candidates, adjudications=adjudications, confirmed=()):
        _write(directory, "candidates.jsonl", candidates)
        _write(directory, "adjudications.jsonl", adjudications)
        _write(directory, "gold.jsonl", list(confirmed))
        return gold.validate(directory)

    assert problems() == []
    assert any("not unique" in p for p in problems(candidates + [first]))
    assert any("confirmed spans belong in gold.jsonl only" in p for p in problems([{**first, "status": "confirmed"}]
                                                                                  + candidates[1:]))
    chatgpt = next(a for a in adjudications if a["assessor"] == "chatgpt")
    assert any("final must be true for owner decisions and only for them" in p
               for p in problems(adjudications=adjudications + [{**chatgpt, "final": True}]))
    assert any("final must be true" in p for p in problems(adjudications=adjudications + [
        {**_owner("G1", "speaker", {"role": "government"}), "final": False}]))
    assert any("unknown assessor" in p for p in problems(adjudications=adjudications + [{**chatgpt, "assessor": "gpt"}]))
    for bad in (3, "2", True, None, 1.0):
        assert any("relevance must be 0, 1 or 2" in p for p in problems(adjudications=adjudications + [
            {"span_id": "G1", "assessor": "claude", "field": "relevance", "value": bad, "final": False}]))
    assert any("more than one relevance by chatgpt" in p for p in problems(adjudications=adjudications + [
        {"span_id": "G1", "assessor": "chatgpt", "field": "relevance", "value": 1, "final": False}]))
    assert any("conflicting owner decisions" in p for p in problems(adjudications=adjudications + [
        _owner("G2", "relevance", 1)]))
    # an owner revision counts only when it names what it replaces (review 30.10.); the earlier line stays
    earlier = next(a for a in adjudications if a["assessor"] == "owner" and a["span_id"] == "G2"
                   and a["field"] == "relevance")
    revised = {**_owner("G2", "relevance", 1), "replaces": gold.replaced_identity(earlier), "at": "2026-10-30"}
    assert problems(adjudications=adjudications + [revised]) == []
    assert any("conflicting owner decisions" in p for p in problems(adjudications=adjudications + [
        {**revised, "replaces": {**revised["replaces"], "value": 1}}]))              # names the wrong value
    # review 31.10.: the earlier line is identified completely - changing its date or source breaks it
    for change in ({"at": "1900-01-01"}, {"source": "anderswo"}, {"source": ...}):
        moved = [{k: v for k, v in {**a, **change}.items() if v is not ...} if a is earlier else a
                 for a in adjudications]                                           # ... removes the source
        assert any("conflicting owner decisions" in p for p in problems(adjudications=moved + [revised])), change
    assert any("repeated" in p for p in problems(adjudications=adjudications + [_owner("G2", "relevance", 2)]))
    assert any("only owner decisions replace" in p for p in problems(adjudications=adjudications + [
        {**chatgpt, "replaces": {"value": 1, "at": "2026-10-28", "source": None}}]))
    assert any("question_ids differs from the owner's final decision" in p for p in problems(adjudications=adjudications + [
        _owner(first["span_id"], "question_ids", ["de-1", "de-3", "de-4"])]))
    assert any("dip_id" in p for p in problems([{**first, "dip_id": "0"}] + candidates[1:]))
    assert any("pdf_pages must be page numbers" in p for p in problems(adjudications=adjudications + [
        {"span_id": "G1", "assessor": "chatgpt", "field": "pdf_pages", "value": [0], "final": False}]))


def test_validation_of_gold_records_and_owner_confirmations(tmp_path):
    directory = _gold_copy(tmp_path)
    candidates = gold.load_jsonl(directory / "candidates.jsonl")
    adjudications = gold.load_jsonl(directory / "adjudications.jsonl")
    first = candidates[0]
    _write(directory, "gold.jsonl", [{**first, "status": "confirmed"}])
    assert any("no final owner decision 'status: confirmed'" in p for p in gold.validate(directory))
    _write(directory, "adjudications.jsonl", adjudications + [_owner(first["span_id"], "status", "confirmed")])
    assert gold.validate(directory) == []
    _write(directory, "gold.jsonl", [{**first, "status": "confirmed", "quote": first["quote"] + " (geändert)"}])
    assert any("quote differs from the candidate" in p for p in gold.validate(directory))
    _write(directory, "gold.jsonl", [])
    assert any("confirmed by the owner but missing" in p for p in gold.validate(directory))
    _write(directory, "gold.jsonl", [{**first, "span_id": "G999", "status": "confirmed"}])
    assert any("G999: not a candidate" in p for p in gold.validate(directory))
    _write(directory, "gold.jsonl", [])
    _write(directory, "adjudications.jsonl", adjudications + [_owner(first["span_id"], "status", "rejected")])
    assert any("rejected by the owner but status 'candidate'" in p for p in gold.validate(directory))


def test_validation_of_supersession_references(tmp_path):
    directory = _gold_copy(tmp_path)
    candidates = {c["span_id"]: c for c in gold.load_jsonl(directory / "candidates.jsonl")}
    notes = []
    assert gold.validate(directory, notes) == [] and notes == [
        "candidates.jsonl: supersession G14 > G2 is recorded in one direction only (no common question, "
        "not used in any metric)"]

    def with_changes(**changed):
        _write(directory, "candidates.jsonl", [{**c, **changed.get(sid, {})} for sid, c in candidates.items()])
        return gold.validate(directory)

    assert any("G4 > G2 is recorded in one direction only" in p for p in with_changes(G4={"supersedes": []}))
    assert any("refers to an unknown span" in p for p in with_changes(G4={"supersedes": ["G2", "G9999"]}))
    assert any("G1: supersedes itself" in p for p in with_changes(G1={"supersedes": ["G1"], "superseded_by": ["G1"]}))
    assert any("supersede each other" in p for p in with_changes(G2={"supersedes": ["G4"], "superseded_by": ["G4"]},
                                                                  G4={"supersedes": ["G2"], "superseded_by": ["G2"]}))


def test_partial_finalization_keeps_the_population_and_says_so(tmp_path):
    directory = _gold_copy(tmp_path)
    candidates = gold.load_jsonl(directory / "candidates.jsonl")
    adjudications = gold.load_jsonl(directory / "adjudications.jsonl")
    spans, basis, done = gold.evaluation_set(directory)
    assert len(spans) == len(candidates) and basis.startswith("PROVISIONAL") and done == set()
    picked = candidates[:3]
    _write(directory, "gold.jsonl", [{**c, "status": "confirmed"} for c in picked])
    _write(directory, "adjudications.jsonl", adjudications + [_owner(c["span_id"], "status", "confirmed") for c in picked])
    assert gold.validate(directory) == []
    spans, basis, done = gold.evaluation_set(directory)
    assert [s["span_id"] for s in spans] == [c["span_id"] for c in candidates]          # population unchanged
    assert basis == f"PARTIAL: 3 of {len(candidates)} spans confirmed by the owner, the others are provisional candidates"
    assert done == {c["span_id"] for c in picked} and spans[0]["status"] == "confirmed"
    rejected = candidates[5]["span_id"]
    _write(directory, "candidates.jsonl", [{**c, "status": "rejected"} if c["span_id"] == rejected else c
                                           for c in candidates])
    assert rejected not in {s["span_id"] for s in gold.evaluation_set(directory)[0]}    # only rejection removes a span
    _write(directory, "candidates.jsonl", candidates)
    _write(directory, "gold.jsonl", [{**c, "status": "confirmed"} for c in candidates])
    assert gold.evaluation_set(directory)[1] == "gold (owner-adjudicated)"


def test_owner_relevance_takes_precedence_in_the_measurement(root, tmp_path):
    text = "Antwort der Bundesregierung\nBei insgesamt 81 weiteren Fällen wurden 226,7 Mio. Euro zurückgefordert."
    original = store(root, None, json.dumps({"id": "1", "text": text}).encode(), provider="dip", name="1",
                     content_type="application/json")
    assert process(root, original.retrieval_id).status == "indexed"
    directory = tmp_path / "gold"
    directory.mkdir()
    (directory / "questions.json").write_text(json.dumps({"questions": [{"id": "q1", "question": "zurückgefordert",
                                                                          "required_facts": [["F-a"]]}]}))
    (directory / "documents.json").write_text(json.dumps({"documents": [
        {"doc_id": "21/1", "dip_id": "1", "type": "Antwort", "text_original": {"retrieval_id": original.retrieval_id,
                                                                              "sha256": original.sha256}}]}))
    span = {"span_id": "G1", "status": "candidate", "question_ids": ["q1"], "fact_id": "F-a", "doc_id": "21/1",
            "dip_id": "1", "quote": "Bei insgesamt 81 weiteren Fällen", "speaker": {"role": "government"},
            "stichtag": None, "number_semantics": [], "supersedes": [], "superseded_by": [], "needs_context": False,
            "context_anchors": []}
    _write(directory, "candidates.jsonl", [span])
    (directory / "gold.jsonl").write_text("")
    _write(directory, "adjudications.jsonl", [
        {"span_id": "G1", "assessor": "claude", "field": "relevance", "value": 2, "final": False},
        {"span_id": "G1", "assessor": "chatgpt", "field": "relevance", "value": 2, "final": False},
        _owner("G1", "relevance", 0)])
    sealed(directory)
    rankings = tmp_path / "rankings.json"
    assert compare_search.main(["--store", str(root), "--questions", str(directory / "questions.json"),
                                "--out", str(rankings), "--limit", "50"]) == 0
    out = tmp_path / "out"
    assert gold.main(["measure", "--store", str(root), "--gold", str(directory), "--rankings", str(rankings),
                      "--out", str(out)]) == 0
    result = json.loads((out / "results.json").read_text())
    row = result["spans"][0]
    assert (row["relevance"], row["relevance_by"]) == (0, "owner") and row["ranks"]["words-any"]["lenient"] == 1
    m = result["metrics"]["q1"]["words-any"]["10"]
    assert m["recall_rel1"] == [0, 0] and m["precision_lower_bound"][0] == 0     # owner 0 overrides chatgpt/claude 2
    assert "| 0 owner (chatgpt 2, claude 2) |" in (out / "report.md").read_text()


# -- second review follow-up (PR #51): fail closed on inputs, schema, ambiguity ------------------

def small_gold(root, tmp_path):
    """A one-document store, a sealed gold directory for it and full-text rankings."""
    text = "Antwort der Bundesregierung\nBei insgesamt 81 weiteren Fällen wurden 226,7 Mio. Euro zurückgefordert."
    original = store(root, None, json.dumps({"id": "1", "text": text}).encode(), provider="dip", name="1",
                     content_type="application/json")
    assert process(root, original.retrieval_id).status == "indexed"
    directory = tmp_path / "gold"
    directory.mkdir()
    (directory / "questions.json").write_text(json.dumps({"questions": [{"id": "q1", "question": "zurückgefordert",
                                                                          "required_facts": [["F-a"]]}]}))
    (directory / "documents.json").write_text(json.dumps({"documents": [
        {"doc_id": "21/1", "dip_id": "1", "type": "Antwort", "text_original": {"retrieval_id": original.retrieval_id,
                                                                              "sha256": original.sha256}}]}))
    _write(directory, "candidates.jsonl", [
        {"span_id": "G1", "status": "candidate", "question_ids": ["q1"], "fact_id": "F-a", "doc_id": "21/1",
         "dip_id": "1", "quote": "Bei insgesamt 81 weiteren Fällen", "speaker": {"role": "government"},
         "stichtag": None, "number_semantics": [], "supersedes": [], "superseded_by": [], "needs_context": False,
         "context_anchors": []}])
    (directory / "gold.jsonl").write_text("")
    _write(directory, "adjudications.jsonl", [{"span_id": "G1", "assessor": "chatgpt", "field": "relevance",
                                               "value": 2, "final": False}])
    sealed(directory)
    rankings = tmp_path / "rankings.json"
    assert compare_search.main(["--store", str(root), "--questions", str(directory / "questions.json"),
                                "--out", str(rankings), "--limit", "50"]) == 0
    return directory, rankings


def _measure(root, directory, out, *rankings, modes=None):
    return gold.main(["measure", "--store", str(root), "--gold", str(directory), "--out", str(out)]
                     + [x for r in rankings for x in ("--rankings", str(r))] + (["--modes", modes] if modes else []))


def test_failed_or_missing_ranking_modes_fail_the_measurement(root, tmp_path, monkeypatch, capsys):
    directory, rankings = small_gold(root, tmp_path)
    assert _measure(root, directory, tmp_path / "ok", rankings) == 0
    data = json.loads(rankings.read_text())
    broken = tmp_path / "broken.json"
    broken.write_text(json.dumps({**data, "rankings": {"q1": {**data["rankings"]["q1"],
                                                              "words-all": {"error": "query syntax"}}}}))
    assert _measure(root, directory, tmp_path / "a", broken) == 2               # an error entry is not a ranking
    assert "q1 words-all failed (query syntax)" in capsys.readouterr().err
    assert _measure(root, directory, tmp_path / "b", rankings, modes="words-all,words-any,semantic,hybrid") == 2
    assert "q1: expected mode semantic not in the rankings" in capsys.readouterr().err
    assert _measure(root, directory, tmp_path / "c") == 2                       # no rankings at all
    for changed in ({"q1": {"words-any": data["rankings"]["q1"]["words-any"]}},          # a mode missing
                    {**data["rankings"], "q9": data["rankings"]["q1"]},                    # unexpected question
                    {"q1": {**data["rankings"]["q1"], "words-any": data["rankings"]["q1"]["words-any"] * 2}}):
        broken.write_text(json.dumps({**data, "rankings": changed}))
        assert _measure(root, directory, tmp_path / "d", broken) == 2
    assert _measure(root, directory, tmp_path / "e", rankings, rankings) == 2  # the same modes twice
    from open_intelligence.documents.index import QueryError

    def refuse(*args, **kw):
        raise QueryError("query syntax")
    monkeypatch.setattr(compare_search.service, "search", refuse)
    assert compare_search.main(["--store", str(root), "--questions", str(directory / "questions.json"),
                                "--out", str(tmp_path / "failed.json")]) == 1           # written, but not passing
    assert json.loads((tmp_path / "failed.json").read_text())["rankings"]["q1"]["words-all"] == {"error": "query syntax"}


def test_changed_labels_without_a_new_manifest_are_refused(root, tmp_path, capsys):
    directory, rankings = small_gold(root, tmp_path)
    record = gold.load_jsonl(directory / "candidates.jsonl")[0]
    _write(directory, "candidates.jsonl", [{**record, "note": "changed after the review"}])   # still valid
    assert gold.validate(directory) == []
    assert gold.manifest_problems(directory) == [
        f"{directory}: candidates.jsonl changed (MANIFEST.sha256 does not match the files; run validate "
        f"--write-manifest after a reviewed change)"]
    assert _measure(root, directory, tmp_path / "out", rankings) == 2
    assert gold.main(["validate", "--gold", str(directory)]) == 1
    (directory / "MANIFEST.sha256").unlink()
    assert gold.manifest_problems(directory) == [f"{directory}: MANIFEST.sha256 missing"]
    assert gold.main(["validate", "--gold", str(directory)]) == 1


def test_a_corpus_copy_with_other_text_originals_is_refused(root, tmp_path, capsys):
    directory, rankings = small_gold(root, tmp_path)
    documents = json.loads((directory / "documents.json").read_text())
    documents["documents"][0]["text_original"]["sha256"] = "0" * 64
    (directory / "documents.json").write_text(json.dumps(documents))
    sealed(directory)
    assert _measure(root, directory, tmp_path / "out", rankings) == 2
    assert "text originals differ from documents.json: 21/1" in capsys.readouterr().err


def test_schema_types_are_validated_without_exceptions(tmp_path):
    directory = _gold_copy(tmp_path)
    candidates = gold.load_jsonl(directory / "candidates.jsonl")
    first = candidates[0]

    def problems(*changed, lines=()):
        (directory / "candidates.jsonl").write_text(
            "".join(json.dumps(c, ensure_ascii=False) + "\n" for c in list(changed) + candidates[1:]) + "".join(lines))
        return gold.validate(directory)

    item = {"value": "253", "kind": "other"}
    cases = {"number_semantics[0].value: expected string": {**first, "number_semantics": [{**item, "value": 253}]},
             "number_semantics[0].approximate: expected boolean": {**first, "number_semantics": [{**item,
                                                                                                "approximate": "ja"}]},
             "number_semantics[0].flags: expected array": {**first, "number_semantics": [{**item, "flags": "x"}]},
             "number_semantics[0].kind": {**first, "number_semantics": [{"value": "1", "kind": "guess"}]},
             "stichtag '2024-13'": {**first, "stichtag": "2024-13"},
             "stichtag: expected string or null": {**first, "stichtag": 2024},
             "pdf_pages must be page numbers": {**first, "pdf_pages": [0]},
             "pdf_pages[0]: expected integer": {**first, "pdf_pages": [True]},
             "question_ids: fewer than 1 items": {**first, "question_ids": []},
             "speaker: expected object": {**first, "speaker": "government"},
             "table: missing id": {**first, "table": {"caption": "x"}},
             "span_id": {**first, "span_id": "X1"}}
    for expected, record in cases.items():
        found = problems(record)
        assert any(expected in p for p in found), (expected, found)
    assert any("line 103: not valid JSON" in p for p in problems(first, lines=["{broken\n"]))
    assert any("not a JSON object" in p for p in problems(first, lines=["[1, 2]\n"]))
    assert problems(first) == [] and gold.validate(directory) == []


def test_supersession_cycles_of_any_length_are_found():
    assert gold.cycles({("G1", "G2"), ("G2", "G3"), ("G3", "G1")}) == [["G1", "G2", "G3"]]
    assert gold.cycles({("G1", "G1")}) == [["G1"]]
    assert gold.cycles({("G2", "G4"), ("G4", "G2")}) == [["G2", "G4"]]
    assert gold.cycles({("G1", "G2"), ("G2", "G3"), ("G1", "G3")}) == []          # a chain, no cycle


def test_validation_reports_a_three_span_supersession_cycle(tmp_path):
    directory = _gold_copy(tmp_path)
    candidates = {c["span_id"]: c for c in gold.load_jsonl(directory / "candidates.jsonl")}
    changed = {"G1": {"supersedes": ["G3"], "superseded_by": ["G2"]}, "G2": {"supersedes": ["G1"], "superseded_by": ["G3"]},
               "G3": {"supersedes": ["G2"], "superseded_by": ["G1"]}}
    _write(directory, "candidates.jsonl", [{**c, **changed.get(sid, {})} for sid, c in candidates.items()])
    assert any("G1/G2/G3: supersede each other (cycle)" in p for p in gold.validate(directory))


def test_matches_must_end_in_the_table_and_count_at_every_ladder_level():
    caption = "Kalenderjahr Anzahl"
    text = f"{caption}\n2001 1\n{caption}\n2002 2"
    window_end = text.index(caption, 1)
    assert gold.find("2001 1 Kalenderjahr", text, after=caption) is None          # crosses into the next table
    assert gold.find("2002 2", text, after=caption)[1] > window_end
    text = "Die Kredit-\ninstitute melden. Später: die Kreditinstitute melden."
    level, hits = gold.find_all("Kreditinstitute melden", text)
    assert level == "L0" and len(hits) == 2                                        # the L2-only match counts too
    assert gold.find("Kreditinstitute melden", text)[1] == text.index("Kredit-")   # first in the text


def test_ambiguous_spans_get_a_conservative_count_and_tables_are_units_per_document():
    question = {"id": "q", "required_facts_proposals": {"owner": [["F-G1"]]}}
    rows = [{**_row("G1", 2, ["c1"]), "ambiguous": True}, _row("G2", 1, ["c3"])]
    m = gold.question_metrics(question, rows, ["c1", "c2"], set(), "m", 2)
    assert m["recall_rel2"] == [1, 1] and m["precision_lower_bound"] == [1, 2] and m["ambiguous_spans"] == ["G1"]
    assert m["conservative"] == {"recall_rel2": [0, 1], "recall_rel1": [0, 2], "fact_recall": [0, 2],
                                 "required_facts_met": [0, 1], "answer_coverage": False,
                                 "precision_lower_bound": [0, 2]}
    cells = [{**_row("G5", 2, ["c1"], table="T-1"), "doc_id": "21/1"}, {**_row("G6", 2, [], table="T-1"),
                                                                          "doc_id": "21/2"}]
    assert gold.question_metrics(question, cells, ["c1"], set(), "m", 1)["recall_rel2"] == [1, 2]


def test_pdfs_without_an_md5_from_dip_do_not_pass():
    good = {"status": "acquired", "md5_matches_dip": True, "pdf_md5": "1" * 32, "dip_pdf_md5": "1" * 32,
            "pdf_sha256": "2" * 64}
    acquired = [{"doc_id": "a", **good},
                {"doc_id": "b", "status": "acquired", "md5_matches_dip": None},
                {"doc_id": "c", "status": "acquired", "md5_matches_dip": False},
                {"doc_id": "d", "status": "missing"},
                {"doc_id": "e", **good, "dip_pdf_md5": None},             # the flag alone is not enough
                {"doc_id": "f", **good, "pdf_sha256": None}]
    assert gold.pdf_failures(acquired) == ["b", "c", "d", "e", "f"]


def test_ranking_files_need_supported_metadata():
    questions = [{"id": "q1"}]
    good = {"model": None, "rankings": {"q1": {"words-all": [], "words-any": [{"chunk_id": "a"}]}}}
    assert gold.ranking_problems([good], questions, gold.FULL_TEXT_MODES) == []
    assert gold.ranking_problems([{**good, "model": "qwen"}], questions, gold.FULL_TEXT_MODES) == [
        "rankings file 1: unsupported model metadata"]
    assert gold.ranking_problems([{**good, "rankings": {"q1": {"words-all": [], "words-any": [{"id": "a"}]}}}],
                                 questions, gold.FULL_TEXT_MODES) == ["rankings file 1: q1 words-any has entries "
                                                                      "without chunk id"]
    assert "rankings file 1: q1 unknown mode 'bm25'" in gold.ranking_problems(
        [{**good, "rankings": {"q1": {**good["rankings"]["q1"], "bm25": []}}}], questions, gold.FULL_TEXT_MODES)


def consistent_report(directory):
    """verification.jsonl, pdfs.json and results.json as one gold-evaluation run writes them."""
    spans, basis, _ = gold.evaluation_set(directory)
    docs = [d["doc_id"] for d in json.loads((directory / "documents.json").read_text(encoding="utf-8"))["documents"]]
    pdfs = {"format": gold.FORMAT, "basis": basis, "gold_manifest": gold.manifest(directory),
            "documents": [{"doc_id": d, "status": "acquired", "md5_matches_dip": True, "pdf_sha256": f"{i + 1:064x}",
                           "pdf_md5": f"{i + 1:032x}", "dip_pdf_md5": f"{i + 1:032x}"} for i, d in enumerate(docs)]}
    sha = {a["doc_id"]: a["pdf_sha256"] for a in pdfs["documents"]}
    adjudications = gold.load_jsonl(directory / "adjudications.jsonl")
    records = [{"span_id": s["span_id"], "doc_id": s["doc_id"], "pdf_sha256": sha[s["doc_id"]], "status": "verified",
                "input_sha256": gold.verification_input(s, adjudications)} for s in spans]
    originals = {d["doc_id"]: d["text_original"] for d in
                 json.loads((directory / "documents.json").read_text(encoding="utf-8"))["documents"]}
    results = {"format": gold.FORMAT, "basis": basis, "gold_manifest": gold.manifest(directory),
               "inputs": {"corpus_sha256": next(iter(originals.values()))["corpus"]["sha256"]},
               "pipeline": {"documents": {d: {"sha256_matches": True, "text_sha256": originals[d]["sha256"],
                                              "retrieval_id": originals[d]["retrieval_id"]} for d in docs}}}
    return records, pdfs, results


def test_a_run_report_is_accepted_only_for_these_gold_files_corpus_and_pdfs(tmp_path):
    directory = _gold_copy(tmp_path)
    records, pdfs, results = consistent_report(directory)
    assert gold.report_problems(directory, records, pdfs, results) == []
    cases = {
        "other gold files": lambda r, p, m: m["gold_manifest"].update({"candidates.jsonl": "0" * 64}),
        "other corpus": lambda r, p, m: m["pipeline"]["documents"]["20/14011"].update(sha256_matches=False),
        "PDF without DIP's MD5": lambda r, p, m: p["documents"][1].update(md5_matches_dip=None),
        "PDF missing": lambda r, p, m: p["documents"].pop(),
        "result from another PDF file": lambda r, p, m: r[0].update(pdf_sha256="f" * 64),
        "result without PDF (before 30.10)": lambda r, p, m: r[0].pop("pdf_sha256"),
        "result for another document": lambda r, p, m: r[0].update(doc_id="21/915"),
        "span missing": lambda r, p, m: r.pop(),
        "span twice": lambda r, p, m: r.append(dict(r[0])),
        "other basis": lambda r, p, m: m.update(basis="PARTIAL: 1 of 102 spans confirmed by the owner"),
    }
    for name, change in cases.items():
        records, pdfs, results = consistent_report(directory)
        change(records, pdfs, results)
        assert gold.report_problems(directory, records, pdfs, results), name
    folder = tmp_path / "run"
    (folder / "run-1").mkdir(parents=True)
    records, pdfs, results = consistent_report(directory)
    (folder / "verification.jsonl").write_text("".join(json.dumps(r) + "\n" for r in records))
    (folder / "pdfs.json").write_text(json.dumps(pdfs))
    (folder / "run-1/results.json").write_text(json.dumps(results))
    assert gold.main(["check-report", "--gold", str(directory), "--dir", str(folder)]) == 0
    (folder / "pdfs.json").write_text(json.dumps({**pdfs, "documents": pdfs["documents"][1:]}))
    assert gold.main(["check-report", "--gold", str(directory), "--dir", str(folder)]) == 1


def test_a_verification_made_for_another_quote_or_pdf_is_not_accepted(tmp_path):
    """Review 30.10.: a changed quote with the old verification, a copied manifest, missing
    PDF hashes on both sides and contradicting MD5 values must all be refused."""
    directory = tmp_path / "gold"
    shutil.copytree(ROOT / "eval/gold/v1", directory)
    records, pdfs, results = consistent_report(directory)
    first = gold.evaluation_set(directory)[0][0]
    for name in ("candidates.jsonl", "gold.jsonl"):          # provisional or finalized: change every copy
        lines = gold.load_jsonl(directory / name)
        changed = [{**r, "quote": r["quote"] + " (geändert)"} if r["span_id"] == first["span_id"] else r
                   for r in lines]
        (directory / name).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in changed),
                                      encoding="utf-8")
    assert gold.evaluation_set(directory)[0][0]["quote"].endswith("(geändert)")
    results["gold_manifest"] = gold.manifest(directory)                      # manifest copied, verification old
    pdfs["gold_manifest"] = gold.manifest(directory)
    problems = gold.report_problems(directory, records, pdfs, results)
    assert any(first["span_id"] in p and "quote" in p for p in problems), problems
    records, pdfs, results = consistent_report(ROOT / "eval/gold/v1")
    for a in pdfs["documents"]:
        a["pdf_sha256"] = None
    for r in records:
        r["pdf_sha256"] = None
    assert any("PDF SHA-256" in p for p in gold.report_problems(ROOT / "eval/gold/v1", records, pdfs, results))
    records, pdfs, results = consistent_report(ROOT / "eval/gold/v1")
    pdfs["documents"][0]["dip_pdf_md5"] = "0" * 32                           # flag says equal, values differ
    problems = gold.report_problems(ROOT / "eval/gold/v1", records, pdfs, results)
    assert any(pdfs["documents"][0]["doc_id"] in p and "MD5" in p for p in problems), problems
    assert gold.pdf_failures(pdfs["documents"]) == [pdfs["documents"][0]["doc_id"]]
    records, pdfs, results = consistent_report(ROOT / "eval/gold/v1")
    pdfs.pop("gold_manifest")                                               # verification of unknown gold files
    assert gold.report_problems(ROOT / "eval/gold/v1", records, pdfs, results)


def test_a_report_is_bound_to_the_text_originals_and_the_corpus_it_measured(tmp_path):
    """Review 30.10. (#58): a changed text-original SHA-256 in documents.json with the two
    manifests copied into the report and the old measurement kept must be refused; the flag
    sha256_matches alone is no evidence."""
    directory = tmp_path / "gold"
    shutil.copytree(ROOT / "eval/gold/v1", directory)
    records, pdfs, results = consistent_report(directory)
    assert gold.report_problems(directory, records, pdfs, results) == []      # positive control
    documents = json.loads((directory / "documents.json").read_text(encoding="utf-8"))
    documents["documents"][0]["text_original"]["sha256"] = "e" * 64
    (directory / "documents.json").write_text(json.dumps(documents, ensure_ascii=False, indent=1), encoding="utf-8")
    results["gold_manifest"] = pdfs["gold_manifest"] = gold.manifest(directory)
    problems = gold.report_problems(directory, records, pdfs, results)
    assert any("text original" in p and documents["documents"][0]["doc_id"] in p for p in problems), problems
    for change in (lambda m: m["pipeline"]["documents"]["21/915"].pop("text_sha256"),
                   lambda m: m["pipeline"]["documents"]["21/915"].update(retrieval_id="0" * 32),
                   lambda m: m["inputs"].update(corpus_sha256="1" * 64),
                   lambda m: m["inputs"].pop("corpus_sha256")):
        records, pdfs, results = consistent_report(ROOT / "eval/gold/v1")
        change(results)
        assert gold.report_problems(ROOT / "eval/gold/v1", records, pdfs, results)
