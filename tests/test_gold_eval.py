"""Gold-standard evaluation helper (scripts/evaluate_gold.py): matching ladder, chunk
coverage, failure classification, validation of the versioned gold files, and an
end-to-end measurement on a small store. No network, no models."""

import importlib.util
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).parent))
from test_documents import no_network, process, root, store  # noqa: E402,F401 (fixtures)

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
    assert gold.covering("Erster Satz.", chunks) == (["a"], "L0")
    assert gold.covering("In den Vergleichsperioden 75 Prozent.", chunks)[0] == ["a", "b"]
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
    assert all(c["status"] == "candidate" for c in candidates)
    assert {c["proposed_by"] for c in candidates if int(c["span_id"][1:]) <= 33} == {"claude"}
    assert {c["proposed_by"] for c in candidates if int(c["span_id"][1:]) > 33} == {"chatgpt"}
    assert len({c["span_id"] for c in candidates}) == len(candidates)
    assert gold.load_jsonl(directory / "gold.jsonl") == []                  # nothing confirmed without the owner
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
    assert any("only confirmed" in p for p in problems) and any("speaker role" in p for p in problems)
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
        {"id": "q1", "question": "Cum/Cum Verdachtsfälle zurückgefordert", "required_facts": [["F-new"]]}]}))
    (directory / "documents.json").write_text(json.dumps({"documents": [
        {"doc_id": "21/1", "dip_id": "1", "type": "Antwort", "text_original": {"retrieval_id": original.retrieval_id,
                                                                              "sha256": original.sha256}}]}))
    span = {"status": "candidate", "question_ids": ["q1"], "doc_id": "21/1", "dip_id": "1", "stichtag": None,
            "number_semantics": [], "supersedes": [], "superseded_by": [], "needs_context": False, "context_anchors": []}
    rows = [{**span, "span_id": "G1", "fact_id": "F-new", "quote": "Bei insgesamt 81 weiteren Fällen",
             "speaker": {"role": "government"}, "needs_context": True, "context_anchors": ["Cum/Cum", "31. Dezember 2024"]},
            {**span, "span_id": "G2", "fact_id": "C-claim", "quote": "Schaden beläuft sich auf 28,5 Mrd. Euro",
             "speaker": {"role": "questioners"}}]
    (directory / "candidates.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (directory / "gold.jsonl").write_text("")
    (directory / "adjudications.jsonl").write_text("".join(json.dumps({"span_id": "G1", "assessor": a, "field": "relevance",
                                                                       "value": v, "final": False}) + "\n"
                                                           for a, v in (("claude", 1), ("chatgpt", 2))))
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
    assert by_id["G1"]["ranks"]["words-any"]["lenient"] == 1
    assert by_id["G1"]["relevance"] == 2 and by_id["G1"]["relevance_by"] == "chatgpt"   # chatgpt before claude
    assert by_id["G2"]["relevance_by"] is None and by_id["G2"]["relevance"] == 1
    assert result["metrics"]["q1"]["words-any"]["10"]["answer_coverage"] is True
    assert result["pipeline"]["documents"]["21/1"]["rechunk_identical_text"] is True
    report = (out / "report.md").read_text()
    assert "PROVISIONAL" in report and "lower bound" in report and "| G1 |" in report
    assert "| 2 chatgpt (claude 1) |" in report
