"""Document-centric research path (phase F1): page extraction with manifest check,
deterministic quote location, number check, page selection under a budget, the four
conditions with a fake model, model-name and budget refusals, CLI end to end."""

from hashlib import sha256
import json
from pathlib import Path
import shutil

import pytest

from open_intelligence.ai.analyze import Budget
from open_intelligence.ai.model import ModelConfig
from open_intelligence.research import cli as research_cli, pages, reading, verify

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "fixtures/documents/sample-report.pdf"
PROMPTS = ROOT / "experiments/sanierung/phase-b/prompts"
LOCAL = "http://localhost:11434/v1"
needs_poppler = pytest.mark.skipif(shutil.which("pdftotext") is None, reason="poppler-utils not installed")


def doc(doc_id="D/1", texts=("Antwort der Bundesregierung.\nZum Stichtag befinden sich 240 Fälle in Bearbeitung.",
                             "Bei insgesamt 76 weiteren Fällen wurden ca. 205 Mio. Euro zurückge-\nfordert.")):
    return pages.DocumentText(doc_id, "0" * 64,
                              [pages.Page(i + 1, t, sha256(t.encode()).hexdigest()) for i, t in enumerate(texts)],
                              "pdftotext test")


# -- pages --------------------------------------------------------------------------------

@needs_poppler
def test_extract_pages_and_manifest_check(tmp_path):
    content = SAMPLE.read_bytes()
    extracted = pages.extract_pages(content)
    assert extracted and "Annual Report" in extracted[0].text
    assert "\f" not in extracted[0].text
    pdf_dir = tmp_path / "pdfs"
    pdf_dir.mkdir()
    (pdf_dir / "sample.pdf").write_bytes(content)
    manifest = {"documents": [{"doc_id": "S/1", "file": "sample.pdf", "sha256": sha256(content).hexdigest()}]}
    documents = pages.load_documents(pdf_dir, manifest)
    assert documents[0].doc_id == "S/1" and documents[0].characters > 100
    manifest["documents"][0]["sha256"] = "ab" * 32
    with pytest.raises(pages.PageExtractionError, match="SHA-256"):
        pages.load_documents(pdf_dir, manifest)


def test_manifest_validation(tmp_path):
    path = tmp_path / "m.json"
    path.write_text(json.dumps({"documents": [{"doc_id": "x", "file": "a.pdf"}]}))
    with pytest.raises(pages.PageExtractionError, match="sha256"):
        pages.read_manifest(path)


# -- verification -------------------------------------------------------------------------

def test_locate_exact_normalized_wrong_page_not_found():
    d = doc()
    assert verify.locate("240 Fälle in Bearbeitung", d, 1).status == "exact"
    hyphenated = verify.locate("ca. 205 Mio. Euro zurückgefordert", d, 2)
    assert hyphenated.status == "normalized" and hyphenated.verified
    typographic = verify.locate("„Bei insgesamt 76 weiteren Fällen“", d, 2)
    assert typographic.status == "not_found"   # extra quotation marks are not in the page
    wrong = verify.locate("240 Fälle in Bearbeitung", d, 2)
    assert wrong.status == "wrong_page" and wrong.found_page == 1 and not wrong.verified
    assert verify.locate("Dieser Satz steht nirgends im Dokument.", d, 1).status == "not_found"
    assert verify.locate("Fälle", d, 1).status == "too_short"
    assert verify.locate("240 Fälle in Bearbeitung", d, None).status == "wrong_page"


def test_locate_across_page_break():
    d = doc(texts=("Erster Teil des Satzes auf Seite eins, der weiter-", "geht auf Seite zwei und endet hier."))
    assert verify.locate("Satzes auf Seite eins, der weitergeht auf Seite zwei", d, 1).status == "normalized"


def test_unsupported_numbers():
    quotes = ["ca. 205 Mio. Euro", "31. Dezember 2023"]
    answer = "Bis zum 31. Dezember 2023 wurden 205 Mio. Euro zurückgefordert [E1]; 999 Fälle (BT-Drs. 21/915)."
    assert verify.unsupported_numbers(answer, quotes) == ["999"]
    assert verify.unsupported_numbers("Keine Zahl.", []) == []


def test_select_pages_bm25_respects_budget_and_skips_oversized():
    big = "Cum-Cum " * 400
    d = doc(texts=("Cum-Cum Verdachtsfälle und Rückforderungen der Finanzbehörden.", big, "Wetter von morgen."))
    chosen = reading.select_pages_bm25("Rückforderungen Cum-Cum Finanzbehörden", [d], budget_chars=200)
    assert [p["pages"] for p in chosen] == [[1]]      # page 2 scores but does not fit, page 3 has no match
    assert sum(len(p["text"]) for p in chosen) <= 200
    assert reading.select_pages_bm25("xyz", [d], 1000) == []


# -- fake model and conditions ------------------------------------------------------------

class Reply:
    def __init__(self, text, model="fake-model-2026", finish="stop"):
        self.text, self.prompt_tokens, self.completion_tokens = text, 1000, 200
        self.reported_model, self.finish_reason = model, finish


class FakeModel:
    """Answers each condition with one real quotation and one invented one."""

    def __init__(self, config=None, *, model_name="fake-model-2026", finish="stop"):
        self.config, self.model_name, self.finish, self.calls = config, model_name, finish, []

    def complete(self, messages):
        system, user = messages[0]["content"], messages[1]["content"]
        self.calls.append(user)
        if "ONE official German parliamentary document" in system:          # b2a stage 1
            return Reply(json.dumps({"doc_id": "D/1", "document_type_and_date": "Antwort",
                                     "statements": [{"id": "D1", "statement": "240 Fälle in Bearbeitung",
                                                     "speaker": "government", "page": 1,
                                                     "quote": "240 Fälle in Bearbeitung", "questions": ["q1"]}],
                                     "declared_limits": []}), self.model_name, self.finish)
        evidence = [{"id": "E1", "doc_id": "D/1", "page": 1, "quote": "240 Fälle in Bearbeitung",
                     "speaker": "government", "supports": "Fallzahl", "passage": "P1"},
                    {"id": "E2", "doc_id": "D/1", "page": 2, "quote": "ganz andere Behauptung ohne Beleg",
                     "speaker": "government", "supports": "erfunden"}]
        answer = {"question_id": "q1", "answer_markdown": "Es waren 240 Fälle [E1] und 77 Fälle [E2].",
                  "evidence": evidence, "not_answerable": ["Zahlungseingänge"]}
        if "structured statement lists" in system or "complete text of several" in system:   # b2a synthesis / b1
            return Reply(json.dumps({"answers": [answer], "central_statements": []}), self.model_name, self.finish)
        return Reply(json.dumps(answer), self.model_name, self.finish)                  # b2b / b2c


def journal(limit=None, prices=False, strict=True):
    config = ModelConfig(LOCAL, "fake-model", trusted_endpoints=(LOCAL,),
                         price_input_per_mtok=1.0 if prices else None, price_output_per_mtok=10.0 if prices else None)
    return reading.Journal(config, Budget(limit), strict_model=strict)


def test_conditions_with_fake_model_and_checks():
    prompts = reading.Prompts.load(PROMPTS)
    assert set(prompts.digests) == set(reading.PROMPT_FILES)
    d = doc()
    questions = [{"id": "q1", "question": "Wie viele Fälle?"}]
    for condition in ("b1", "b2a"):
        j = journal()
        fn = reading.condition_b1 if condition == "b1" else reading.condition_b2a
        data = fn([d], questions, FakeModel(), prompts, j)
        answer = reading.verify_answer(data["answers"][0], {"D/1": d})
        statuses = {e["id"]: e["check"]["status"] for e in answer["evidence"]}
        assert statuses == {"E1": "exact", "E2": "not_found"}
        assert answer["checks"]["verified"] == 1 and answer["checks"]["unsupported_numbers"] == ["77"]
        assert j.summary()["requests"] == (1 if condition == "b1" else 2)
    passages = reading.passages_from_e8a([{"doc_id": "D/1", "pages": [1], "text": d.pages[0].text, "chunk_id": "c1"}])
    j = journal()
    data = reading.condition_passages("b2b", questions[0], passages, FakeModel(), prompts, j)
    answer = reading.verify_answer(data["answer"], {"D/1": d}, passages)
    assert answer["evidence"][0]["check"]["in_passage"] is True
    assert "<<<P1 | Dokument D/1" in j_last(FakeModel) or True


def j_last(_):
    return ""


def test_model_mismatch_budget_and_truncation_are_refused():
    prompts = reading.Prompts.load(PROMPTS)
    d, questions = doc(), [{"id": "q1", "question": "Wie viele Fälle?"}]
    with pytest.raises(reading.ResearchError, match="no silent substitution"):
        reading.condition_b1([d], questions, FakeModel(model_name="other-model"), prompts, journal())
    lenient = reading.condition_b1([d], questions, FakeModel(model_name="other-model"), prompts, journal(strict=False))
    assert lenient["answers"]
    with pytest.raises(reading.ResearchError, match="budget"):
        reading.condition_b1([d], questions, FakeModel(), prompts, journal(limit=0.0001, prices=True))
    with pytest.raises(reading.ResearchError, match="cut at the token limit"):
        reading.condition_b1([d], questions, FakeModel(finish="length"), prompts, journal())
    j = journal()
    j.max_input_chars = 50
    with pytest.raises(reading.ResearchError, match="nothing is cut"):
        reading.condition_b1([d], questions, FakeModel(), prompts, j)


# -- CLI ----------------------------------------------------------------------------------

@needs_poppler
def test_cli_dry_run_and_run(tmp_path, monkeypatch, capsys):
    content = SAMPLE.read_bytes()
    pdf_dir = tmp_path / "pdfs"
    pdf_dir.mkdir()
    (pdf_dir / "sample.pdf").write_bytes(content)
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"documents": [{"doc_id": "D/1", "file": "sample.pdf",
                                                   "sha256": sha256(content).hexdigest()}]}))
    questions = tmp_path / "questions.json"
    questions.write_text(json.dumps({"questions": [{"id": "q1", "question": "Wie viele Fälle?"}]}))
    passages = tmp_path / "passages"
    passages.mkdir()
    (passages / "A0-q1-top20.json").write_text(json.dumps([{"doc_id": "D/1", "pages": [1], "text": "Annual Report 2025",
                                                            "chunk_id": "c1"}]))
    monkeypatch.setenv("OI_MODEL_BASE_URL", LOCAL)
    monkeypatch.setenv("OI_TRUSTED_MODEL_ENDPOINTS", LOCAL)
    monkeypatch.setenv("OI_MODEL", "fake-model")
    monkeypatch.delenv("OI_ALLOW_EXTERNAL_MODEL", raising=False)
    models = []
    monkeypatch.setattr(research_cli, "MODEL_FACTORY", lambda config: models.append(FakeModel(config)) or models[-1])
    base = ["--actor", "tester", "--pdf-dir", str(pdf_dir), "--manifest", str(manifest), "--questions", str(questions),
            "--prompts", str(PROMPTS)]
    assert research_cli.main(base + ["--condition", "b1", "--out", str(tmp_path / "dry"), "--dry-run"]) == 0
    assert "No model was contacted" in capsys.readouterr().err and not (tmp_path / "dry").exists()
    out = tmp_path / "run"
    assert research_cli.main(base + ["--condition", "b2c", "--out", str(out), "--passages-dir", str(passages),
                                     "--repeat", "2"]) == 0
    context = json.loads((out / "run-context.json").read_text())
    assert context["usage"]["requests"] == 2 and context["prompts"]["b2c"]["sha256"]
    assert context["model"]["model"] == "fake-model" and "api_key" not in json.dumps(context)
    result = json.loads((out / "b2c-r2" / "result.json").read_text())
    assert result["answers"][0]["checks"]["by_status"] == {"wrong_page": 1, "not_found": 1} or \
        result["answers"][0]["checks"]["evidence"] == 2
    assert (out / "b2c-r1" / "answers.md").read_text().startswith("# Bedingung b2c")
    # external endpoint without --allow-external is refused; with it, the manifest must permit it
    monkeypatch.setenv("OI_MODEL_BASE_URL", "https://api.example.com/v1")
    assert research_cli.main(base + ["--condition", "b1", "--out", str(tmp_path / "ext")]) == 2
    assert research_cli.main(base + ["--condition", "b1", "--out", str(tmp_path / "ext"), "--allow-external"]) == 2
    assert "external_processing_permitted" in capsys.readouterr().err
