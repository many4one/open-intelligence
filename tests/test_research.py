"""Research runner of phase B (method v1.1): page texts and manifest, quotation checks,
cost ledger, strict model identity and request parameters, the seven conditions with a fake
service, B2a statement checks, interleaved repetitions, budget stop, leak and holdout guards,
CLI modes. Every model call is faked; nothing leaves the machine."""

from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import socket

import pytest

from open_intelligence.research import budget, cli as research_cli, model as research_model, pages, reading, verify

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "fixtures/documents/sample-report.pdf"
V11 = ROOT / "experiments/sanierung/phase-b/v1.1"
LOCAL = "http://localhost:11434/v1"
needs_poppler = pytest.mark.skipif(shutil.which("pdftotext") is None, reason="poppler-utils not installed")


def doc(doc_id="D/1", texts=("Antwort der Bundesregierung.\nZum Stichtag befinden sich 240 Fälle in Bearbeitung.",
                             "Bei insgesamt 76 weiteren Fällen wurden ca. 205 Mio. Euro zurückge-\nfordert.")):
    return pages.DocumentText(doc_id, "0" * 64,
                              [pages.Page(i + 1, t, sha256(t.encode()).hexdigest()) for i, t in enumerate(texts)],
                              "pdftotext test")


# -- pages ---------------------------------------------------------------------------------

@needs_poppler
def test_extract_pages_and_manifest_check(tmp_path):
    content = SAMPLE.read_bytes()
    extracted = pages.extract_pages(content)
    assert extracted and "Annual Report" in extracted[0].text and "\f" not in extracted[0].text
    (tmp_path / "sample.pdf").write_bytes(content)
    manifest = {"documents": [{"doc_id": "S/1", "file": "sample.pdf", "sha256": sha256(content).hexdigest()}]}
    assert pages.load_documents(tmp_path, manifest)[0].characters > 100
    manifest["documents"][0]["sha256"] = "ab" * 32
    with pytest.raises(pages.PageExtractionError, match="SHA-256"):
        pages.load_documents(tmp_path, manifest)


# -- quotation checks ------------------------------------------------------------------------

def test_locate_levels():
    d = doc()
    assert verify.locate("240 Fälle in Bearbeitung", d, 1).status == "exact"
    syllable = verify.locate("ca. 205 Mio. Euro zurückgefordert", d, 2)
    assert syllable.status == "normalized" and syllable.verified
    assert verify.locate("„Bei insgesamt 76 weiteren Fällen“", d, 2).status == "not_found"
    wrong = verify.locate("240 Fälle in Bearbeitung", d, 2)
    assert wrong.status == "wrong_page" and wrong.found_page == 1 and not wrong.verified
    assert verify.locate("Dieser Satz steht nirgends im Dokument.", d, 1).status == "not_found"
    assert verify.locate("Fäl", d, 1).status == "too_short"


def test_locate_line_end_compounds_slashes_and_mixed_breaks():
    d = doc(texts=("Insbesondere zu Cum/\nCum-Gestaltungen gibt es Cum/Cum-\nGestaltungen und Kapitaler-\ntragsteuer.",))
    assert verify.locate("zu Cum/Cum-Gestaltungen gibt", d, 1).status == "normalized"          # slash at line end
    assert verify.locate("es Cum/Cum-Gestaltungen und", d, 1).status == "normalized"           # compound hyphen kept
    assert verify.locate("und Kapitalertragsteuer.", d, 1).status == "normalized"               # syllable hyphen dropped
    mixed = verify.locate("es Cum/Cum-Gestaltungen und Kapitalertragsteuer.", d, 1)
    assert mixed.status == "loose" and mixed.verified


def test_locate_across_page_break_with_running_header_and_footer():
    d = doc(texts=("Text oben.\nBei insgesamt 81 weiteren Fällen wurden bislang die Steuerverfahren abgeschlossen und Kapitalertragsteuer\n",
                   "Deutscher Bundestag – 21. Wahlperiode   –3–   Drucksache 21/915\n\n\n"
                   "in Höhe von ca. 226,7 Mio. Euro zurückgefordert."))
    found = verify.locate("die Steuerverfahren abgeschlossen und Kapitalertragsteuer in Höhe von ca. 226,7 Mio. Euro", d, 2)
    assert found.verified and found.page_break and found.removed_lines == (0, 1)
    assert verify.locate("die Steuerverfahren abgeschlossen und Kapitalertragsteuer in Höhe von ca. 999 Mio. Euro",
                         d, 2).status == "not_found"


def test_page_numbers_and_unsupported_numbers():
    assert [verify.page_number(v) for v in (3, "3", "S. 4", "2-3", 2.0, None, True)] == [3, 3, 4, 2, 2, None, None]
    answer = "Bis zum 31. Dezember 2023 wurden 205 Mio. Euro zurückgefordert [E1]; 999 Fälle (BT-Drs. 21/915)."
    assert verify.unsupported_numbers(answer, ["ca. 205 Mio. Euro", "31. Dezember 2023"]) == ["999"]


# -- cost ledger -----------------------------------------------------------------------------

PRICES = budget.Prices(1.25, 10.0, 0.125)


def test_ledger_worst_case_check_and_charges(tmp_path):
    ledger = budget.Ledger(tmp_path / "l.json", ledger_id="r1", prices=PRICES, total_usd=1.0)
    worst = ledger.worst_case(2000, 1000)
    assert worst == pytest.approx((1500 * 1.25 + 1000 * 10.0) / 1e6)
    ledger.check("a", 2000, 1000)
    ledger.charge("a", worst_case=worst, prompt_tokens=600, completion_tokens=100, cached_tokens=500)
    assert ledger.spent_usd == pytest.approx((600 * 1.25 + 100 * 10) / 1e6)       # full input price, no discount
    assert ledger.entries[-1]["with_cache_discount_usd"] < ledger.entries[-1]["charged_usd"]
    ledger.charge("b", worst_case=worst, outcome="unknown")                           # may be billed: worst case
    ledger.charge("c", worst_case=worst, outcome="failed_http")                       # HTTP error: not billed
    ledger.charge("d", worst_case=worst, prompt_tokens=None, completion_tokens=None)  # no usage: worst case
    assert ledger.spent_usd == pytest.approx((600 * 1.25 + 100 * 10) / 1e6 + 2 * worst)
    saved = json.loads((tmp_path / "l.json").read_text())
    assert saved["spent_usd"] == pytest.approx(ledger.spent_usd, abs=1e-6) and saved["status"] == "open"
    with pytest.raises(budget.BudgetError, match="nothing was sent"):
        ledger.check("e", 3_000_000, 16000)
    assert json.loads((tmp_path / "l.json").read_text())["entries"][-1]["event"] == "refused"


def test_prior_ledgers_carry_over_and_fail_closed(tmp_path):
    prior = tmp_path / "prior"
    budget.Ledger(prior / "a.json", ledger_id="run-a", prices=PRICES, total_usd=10.0)
    closed = budget.Ledger(prior / "b.json", ledger_id="run-b", prices=PRICES, total_usd=10.0)
    closed.charge("x", worst_case=0.5, outcome="unknown")
    closed.close()
    with pytest.raises(budget.BudgetError, match="run-a.*not closed"):
        budget.prior_spent(prior)
    adjustments = tmp_path / "adj.json"
    adjustments.write_text(json.dumps({"adjustments": [{"ledger_id": "run-a", "spent_usd": 0.25}]}))
    carried = budget.prior_spent(prior, adjustments)
    assert carried["spent_usd"] == pytest.approx(0.75)
    ledger = budget.Ledger(None, ledger_id="run-c", prices=PRICES, total_usd=1.0, prior_spent_usd=carried["spent_usd"])
    assert ledger.remaining_usd == pytest.approx(0.25)
    with pytest.raises(budget.BudgetError, match="already spent"):
        budget.Ledger(None, ledger_id="run-d", prices=PRICES, total_usd=0.5, prior_spent_usd=0.75)
    with pytest.raises(budget.BudgetError, match="needs a total"):
        budget.Ledger(None, ledger_id="x", prices=PRICES, total_usd=None)
    assert budget.Ledger(None, ledger_id="local", prices=None, total_usd=None).worst_case(10_000, 100) == 0.0


# -- fake OpenAI-compatible service ----------------------------------------------------------

def envelope(content, model="fake-model-2026-01-01", finish="stop", usage=True, prompt_tokens=None):
    body = {"model": model, "choices": [{"message": {"content": content}, "finish_reason": finish}],
            "system_fingerprint": "fp_test"}
    if usage:
        body["usage"] = {"prompt_tokens": prompt_tokens or 5000, "completion_tokens": 300,
                         "prompt_tokens_details": {"cached_tokens": 0},
                         "completion_tokens_details": {"reasoning_tokens": 0}}
    return json.dumps(body).encode()


class FakeService:
    """Answers every condition from the material it is sent: one real quotation (the first text
    line of the first page or passage) and one invented quotation per answer."""

    def __init__(self, model="fake-model-2026-01-01", broken=()):
        self.model, self.broken, self.requests = model, set(broken), []

    def __call__(self, url, body, headers, timeout):
        data = json.loads(body)
        self.requests.append(data)
        system, user = data["messages"][0]["content"], data["messages"][1]["content"]
        kind = self.kind(system, user)
        if kind in self.broken:
            return 200, {}, envelope("this is not JSON", self.model)
        return 200, {}, envelope(json.dumps(self.reply(kind, user)), self.model)

    @staticmethod
    def kind(system, user):
        if '{"ok": true}' in system:
            return "probe"
        if "ONE document" in system:
            return "extract"
        if "statement lists" in system:
            return "synthesis_multi" if "Forschungsfragen:" in user else "synthesis"
        if "text passages" in system:
            return "passages"
        return "b1" if '{"answers": [<answer>' in system else "b1q"

    @staticmethod
    def first_line(user, marker):
        match = re.search(marker, user)
        text = user[match.end():]
        return next(line.strip() for line in text.split("\n") if len(line.strip()) > 8)

    def answer(self, qid, doc_id, page, quote, extra=None):
        evidence = [{"id": "E1", "doc_id": doc_id, "page": page, "quote": quote, "speaker": "x", "supports": "y",
                     **(extra or {})},
                    {"id": "E2", "doc_id": doc_id, "page": page, "quote": "ganz andere Behauptung ohne Beleg",
                     "speaker": "x", "supports": "erfunden"}]
        return {"question_id": qid, "answer_markdown": "Antwort [E1] mit 77 Fällen [E2].", "evidence": evidence,
                "contradictions_or_time_states": [], "not_answerable": ["Zahlungseingänge"]}

    def reply(self, kind, user):
        if kind == "probe":
            return {"ok": True}
        header = re.search(r"=== Dokument (\S+) \| PDF-Seite (\d+)", user)
        if kind == "extract":
            quote = self.first_line(user, r"=== Dokument \S+ \| PDF-Seite 1 [^\n]*\n")
            return {"doc_id": header.group(1), "document_type_and_date": "Test",
                    "statements": [{"id": "D1", "statement": "echt", "speaker": "x", "page": 1, "quote": quote},
                                   {"id": "D2", "statement": "erfunden", "speaker": "x", "page": 1,
                                    "quote": "Dieser Satz steht nirgends im Dokument."}], "declared_limits": []}
        if kind.startswith("synthesis"):
            refs = re.findall(r"^- (\S+:D\d+) \| Sprecher: .*?\| Seite (\d+)\n.*?\n  Zitat: \"(.*)\"$", user, re.M)
            ref, page, quote = refs[0]
            qids = re.findall(r"^- (\S+): ", user.split("Forschungsfragen:")[1], re.M) if kind == "synthesis_multi" \
                else [re.search(r"Forschungsfrage (\S+):", user).group(1)]
            answers = [self.answer(q, ref.split(":")[0], int(page), quote, {"ref": ref}) for q in qids]
            return {"answers": answers} if kind == "synthesis_multi" else answers[0]
        if kind == "passages":
            passage = re.search(r"<<<(P\d+) \| Dokument (\S+) \| PDF-Seite\(n\) (\d+)", user)
            quote = self.first_line(user, r"<<<P1 [^\n]*\n")
            return self.answer(re.search(r"Forschungsfrage (\S+):", user).group(1), passage.group(2),
                               int(passage.group(3)), quote, {"passage": passage.group(1)})
        quote = self.first_line(user, r"=== Dokument \S+ \| PDF-Seite 1 [^\n]*\n")
        if kind == "b1":
            qids = re.findall(r"^- (\S+): ", user.split("Forschungsfragen:")[1], re.M)
            return {"answers": [self.answer(q, header.group(1), 1, quote) for q in qids], "central_statements": []}
        return self.answer(re.search(r"Forschungsfrage (\S+):", user).group(1), header.group(1), 1, quote)


SPEC = research_model.ModelSpec(name="fake-model", reasoning_effort="none")


def experiment_model(transport, spec=SPEC):
    return research_model.ExperimentModel(spec, base_url=LOCAL, api_key="sk-secret-test", trusted_endpoints=(LOCAL,),
                                          transport=transport, sleep=lambda s: None)


# -- model identity and parameters -----------------------------------------------------------

@pytest.mark.parametrize("reported, ok", [("fake-model", True), ("fake-model-2026-01-01", True),
                                          ("fake-model-chat-latest", False), ("fake-model-mini", False),
                                          ("other-model", False), (None, False), ("", False)])
def test_reported_model_must_be_exact_or_dated(reported, ok):
    def transport(url, body, headers, timeout):
        payload = json.loads(envelope('{"ok": true}', reported))
        if reported is None:
            payload.pop("model")
        return 200, {}, json.dumps(payload).encode()
    model = experiment_model(transport)
    if ok:
        assert model.complete([{"role": "user", "content": "x"}], max_output_tokens=10).text
    else:
        with pytest.raises(research_model.ResearchError) as error:
            model.complete([{"role": "user", "content": "x"}], max_output_tokens=10)
        assert error.value.kind == "model_mismatch" and error.value.fatal


def test_registered_parameters_are_sent_and_switch_within_run_stops():
    sent = []

    def transport(url, body, headers, timeout):
        sent.append(json.loads(body))
        return 200, {}, envelope('{"ok": true}', "fake-model-2026-01-01" if len(sent) == 1 else "fake-model-2026-02-01")
    model = experiment_model(transport)
    model.complete([{"role": "user", "content": "x"}], max_output_tokens=123)
    params = {k: v for k, v in sent[0].items() if k != "messages"}
    assert params == {"model": "fake-model", "max_completion_tokens": 123, "response_format": {"type": "json_object"},
                      "reasoning_effort": "none"}
    with pytest.raises(research_model.ResearchError, match="switched"):
        model.complete([{"role": "user", "content": "x"}], max_output_tokens=10)


def test_adapter_parameter_change_is_refused_and_network_failure_is_not_retried():
    calls = []

    def json_refused(url, body, headers, timeout):
        calls.append(json.loads(body))
        if len(calls) == 1:
            return 400, {}, b'{"error": {"message": "response_format json_object is not supported"}}'
        return 200, {}, envelope('{"ok": true}')
    model = experiment_model(json_refused)
    with pytest.raises(research_model.ResearchError) as error:
        model.complete([{"role": "user", "content": "x"}], max_output_tokens=10)
    # no adjustment and no second request: a 400 ends the request (the adapter would have dropped JSON mode)
    assert error.value.kind == "bad_request" and len(calls) == 1 and \
        [a["outcome"] for a in model.last_attempts] == ["failed_http"]

    timeouts = []

    def timeout(url, body, headers, t):
        timeouts.append(1)
        raise socket.timeout()
    model = experiment_model(timeout)
    with pytest.raises(research_model.UnknownOutcome):
        model.complete([{"role": "user", "content": "x"}], max_output_tokens=10)
    assert len(timeouts) == 1 and model.last_attempts[0]["outcome"] == "unknown"


def test_attempt_record_has_no_key_and_no_message_text():
    model = experiment_model(lambda *a: (200, {}, envelope('{"ok": true}')))
    model.complete([{"role": "system", "content": "geheimer Inhalt"}, {"role": "user", "content": "x"}],
                   max_output_tokens=10)
    dumped = json.dumps(model.last_attempts)
    assert "sk-secret-test" not in dumped and "geheimer Inhalt" not in dumped and '"sha256"' in dumped


def test_server_side_truncation_is_detected():
    model = experiment_model(lambda *a: (200, {}, envelope('{"ok": true}', prompt_tokens=4096)))
    reply = model.complete([{"role": "user", "content": "x"}], max_output_tokens=10)
    with pytest.raises(research_model.ResearchError) as error:
        model.check_input_kept(reply, 190_000)
    assert error.value.kind == "input_truncated_by_server"
    model.check_input_kept(reply, 12_000)


def test_endpoint_check_is_a_get_without_secret_in_result():
    class Response:
        status = 200

        def read(self, n):
            return b'{"id": "gpt-5.1", "object": "model", "owned_by": "system"}'

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    seen = []
    result = research_model.endpoint_check("https://api.openai.com/v1", "sk-secret", "gpt-5.1",
                                           opener=lambda request, timeout: seen.append(request) or Response())
    assert seen[0].get_method() == "GET" and seen[0].full_url.endswith("/models/gpt-5.1")
    assert result["known"] and result["endpoint_is_openai"] and not result["billed"] and "sk-secret" not in json.dumps(result)


# -- conditions with the shared runner -------------------------------------------------------

def make_runner(tmp_path, service, *, total=10.0):
    prompts = reading.Prompts.load(V11, json.loads((V11 / "run-config.json").read_text())["prompts"])
    ledger = budget.Ledger(tmp_path / "ledger.json", ledger_id="t", prices=PRICES, total_usd=total)
    limits = json.loads((V11 / "run-config.json").read_text())["max_output_tokens"]
    return reading.Runner(experiment_model(service), ledger, prompts, max_output_tokens=limits,
                          max_input_chars=1_200_000, calls_dir=tmp_path / "calls")


def test_b2a_statements_checked_refs_checked_and_verified_only_synthesis(tmp_path):
    service = FakeService()
    runner = make_runner(tmp_path, service)
    d = doc()
    questions = [{"id": "q1", "question": "Wie viele Fälle?"}]
    summaries = reading.run_b2a_stage1(runner, [d], questions, "x")
    statuses = {s["ref"]: s["check"]["status"] for s in summaries[0]["statements"]}
    assert statuses == {"D/1:D1": "exact", "D/1:D2": "not_found"}
    assert reading.stage1_checks(summaries)["not_verified"] == 1
    index = reading.statement_index(summaries)
    answer, used = reading.run_b2a_synthesis(runner, summaries, questions, condition="b2a_q", label="y")
    checked = reading.verify_answer(answer, {"D/1": d}, statements=index)
    assert used == 2 and checked["evidence"][0]["check"]["ref"] == "matches_statement"
    assert checked["evidence"][1]["check"]["ref"] == "unknown_ref"
    _, used = reading.run_b2a_synthesis(runner, summaries, questions, condition="b2a_qv", label="z")
    assert used == 1
    last_user = service.requests[-1]["messages"][1]["content"]
    assert "D/1:D1" in last_user and "D/1:D2" not in last_user and "nur Aussagen mit im Original gefundenem Zitat" in last_user


def test_empty_material_is_not_sent(tmp_path):
    service = FakeService()
    runner = make_runner(tmp_path, service)
    with pytest.raises(research_model.ResearchError) as error:
        reading.run_passages(runner, "b2c", [], {"id": "q1", "question": "?"}, "empty")
    assert error.value.kind == "no_material" and not error.value.fatal and service.requests == []


def test_quote_altered_from_statement_is_flagged():
    st = {"ref": "D/1:D1", "quote": "240 Fälle in Bearbeitung", "check": {"verified": True}}
    answer = {"question_id": "q", "answer_markdown": "", "evidence": [
        {"id": "E1", "doc_id": "D/1", "page": 1, "quote": "250 Fälle in Bearbeitung", "ref": "D/1:D1"}]}
    checked = reading.verify_answer(answer, {"D/1": doc()}, statements={"D/1:D1": st})
    assert checked["evidence"][0]["check"]["ref"] == "quote_differs_from_statement"


def test_budget_stop_sends_nothing_more(tmp_path):
    service = FakeService()
    runner = make_runner(tmp_path, service, total=0.085)   # worst case of one request ~0.081 USD
    question = {"id": "q1", "question": "Wie viele Fälle?"}
    passages = [{"pid": "P1", "doc_id": "D/1", "pages": [1], "text": doc().pages[0].text}]
    reading.run_passages(runner, "b2b", passages, question, "first")      # worst case ~0.08 fits
    before = len(service.requests)
    with pytest.raises(research_model.ResearchError) as error:
        reading.run_passages(runner, "b2b", passages, question, "second")
    assert error.value.kind == "budget" and error.value.fatal and len(service.requests) == before
    assert json.loads((tmp_path / "ledger.json").read_text())["entries"][-1]["event"] == "refused"


def test_prompts_share_core_and_contain_no_domain_hints():
    config = json.loads((V11 / "run-config.json").read_text())
    prompts = reading.Prompts.load(V11, config["prompts"])
    core = prompts.texts["core"].rstrip()
    for name in ("b1", "b1q", "passages", "b2a_extract", "b2a_synthesis", "b2a_synthesis_q"):
        assert prompts.system(name).startswith(core)
    text = " ".join(prompts.texts.values()).lower()
    for term in (r"\bcum\b", "cum-", "cum/", "bafin", "bundesregierung", "steuer", "drucksache", r"\bmrd\b",
                 "zurückgefordert", "fiskal", "doppelzählung", "warburg", "rückstellung"):
        assert not re.search(term, text), term


def test_inputs_contain_no_reference_knowledge_and_no_holdout():
    config = json.loads((V11 / "run-config.json").read_text())
    questions = json.loads((V11 / config["questions"]).read_text())
    assert [q["id"] for q in questions["questions"]] == ["de-1", "de-3", "de-4"]
    assert all(set(q) == {"id", "question"} for q in questions["questions"])
    for path in sorted((ROOT / "src/open_intelligence/research").glob("*.py")):
        source = path.read_text(encoding="utf-8")
        for forbidden in ("v2-draft", "aussagenkatalog", "eval/gold"):
            assert forbidden not in source, (path.name, forbidden)
    owner = (V11 / "owner-run/owner_run.sh").read_text()
    assert "v2-draft" not in owner and "aussagenkatalog" not in owner


def test_holdout_questions_are_refused(tmp_path):
    path = tmp_path / "q.json"
    path.write_text(json.dumps({"questions": [{"id": "H1", "question": "?", "set": "holdout (new)"},
                                              {"id": "q", "question": "?", "required_facts_proposals": {"x": 1}}]}))
    with pytest.raises(research_model.ResearchError, match="holdout"):
        research_cli.load_questions(path, False)
    assert research_cli.load_questions(path, True) == [{"id": "H1", "question": "?"}, {"id": "q", "question": "?"}]


def test_method_v11_files_match_their_checksums():
    for line in (V11 / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split(maxsplit=1)
        assert sha256((V11 / name.strip()).read_bytes()).hexdigest() == digest, name


# -- CLI end to end with the sample PDF ------------------------------------------------------

@pytest.fixture
def setup(tmp_path, monkeypatch):
    content = SAMPLE.read_bytes()
    pdfs = tmp_path / "pdfs"
    pdfs.mkdir()
    (pdfs / "sample.pdf").write_bytes(content)
    (tmp_path / "manifest.json").write_text(json.dumps({"documents": [
        {"doc_id": "D/1", "file": "sample.pdf", "sha256": sha256(content).hexdigest(),
         "permitted_operations": ["read", "process", "external-process"]}]}))
    (tmp_path / "questions.json").write_text(json.dumps({"questions": [
        {"id": "q1", "question": "Was steht im Annual Report zur Holding?"},
        {"id": "q2", "question": "Welche Anteile hält Mueller Beteiligungen?"}]}))
    passages = tmp_path / "passages"
    passages.mkdir()
    for q in ("q1", "q2"):
        (passages / f"A0-{q}-top20.json").write_text(json.dumps([{"doc_id": "D/1", "pages": [1], "chunk_id": "c",
                                                                  "text": "Annual Report 2025\nExample Holding AG " * 40}]))
    config = json.loads((V11 / "run-config.json").read_text())
    config.update(manifest=str(tmp_path / "manifest.json"), questions=str(tmp_path / "questions.json"),
                  repetitions=2, model={**config["model"], "name": "fake-model"},
                  prompts={k: str(V11 / v) for k, v in config["prompts"].items()})
    (tmp_path / "config.json").write_text(json.dumps(config))
    monkeypatch.setenv("OI_MODEL_BASE_URL", LOCAL)
    monkeypatch.setenv("OI_TRUSTED_MODEL_ENDPOINTS", LOCAL)
    monkeypatch.setenv("OI_MODEL_API_KEY", "sk-secret-test")
    service = FakeService()
    monkeypatch.setattr(research_cli, "MODEL_TRANSPORT", service)
    base = ["--actor", "tester", "--run-config", str(tmp_path / "config.json"), "--pdf-dir", str(pdfs),
            "--passages-dir", str(passages)]
    return tmp_path, base, service, config


@needs_poppler
def test_cli_dry_run_contacts_nothing(setup):
    tmp_path, base, service, _ = setup
    assert research_cli.main(base + ["--out", str(tmp_path / "dry")]) == 0
    assert service.requests == []
    plan = json.loads((tmp_path / "dry/plan.json").read_text())
    assert plan["calls"][0]["label"] == "probe" and plan["worst_case_usd"] > plan["realistic_usd"]
    b2b = [c for c in plan["calls"] if c["budget_key"] == "b2b"]
    b2c = [c for c in plan["calls"] if c["budget_key"] == "b2c"]
    assert len(b2b) == len(b2c) == 4
    assert json.loads((tmp_path / "dry/budget-ledger.json").read_text())["spent_usd"] == 0


@needs_poppler
def test_cli_run_interleaves_repetitions_under_one_ledger(setup):
    tmp_path, base, service, config = setup
    out = tmp_path / "run"
    assert research_cli.main(base + ["--out", str(out), "--mode", "run", "--ledger-id", "L1"]) == 0
    calls = json.loads((out / "run-context.json").read_text())["calls"]
    labels = [c["label"] for c in calls]
    assert labels[0] == "probe"
    first_r2 = next(i for i, label in enumerate(labels) if "-r2" in label)
    assert all("-r1" in label for label in labels[1:first_r2])                # repetition 1 complete before 2
    assert [label.split("-r")[0] for label in labels[1:first_r2] if not label.startswith("b2a_extract")][:3] == \
        ["b2b", "b2b", "b2c"]
    ledger = json.loads((out / "budget-ledger.json").read_text())
    assert ledger["status"] == "closed" and ledger["ledger_id"] == "L1"
    assert len([e for e in ledger["entries"] if e["event"] == "charge"]) == len(calls)
    result = json.loads((out / "results/b2a_qv-r1/result.json").read_text())
    assert result["details"]["stage1"]["not_verified"] == 1 and result["details"]["statements_given"] == 1
    for path in out.rglob("*"):
        if path.is_file():
            assert "sk-secret-test" not in path.read_text(encoding="utf-8", errors="replace"), path
    assert all(not json.loads((out / f"results/{c}-r{r}/result.json").read_text()).get("error")
               for c in config["conditions"] for r in (1, 2))
    summary = (out / "summary.md").read_text()
    assert "| b1q | 1 | q1 |" in summary


@needs_poppler
def test_cli_non_fatal_error_continues_fatal_error_stops(setup, monkeypatch):
    tmp_path, base, _, _ = setup
    broken = FakeService(broken={"passages"})
    monkeypatch.setattr(research_cli, "MODEL_TRANSPORT", broken)
    out = tmp_path / "broken"
    assert research_cli.main(base + ["--out", str(out), "--mode", "run"]) == 3
    assert json.loads((out / "results/b2b-r1/result.json").read_text())["error"]["kind"] == "invalid_response"
    assert (out / "results/b1-r2/result.json").exists()
    monkeypatch.setattr(research_cli, "MODEL_TRANSPORT", FakeService(model="other-model"))
    out = tmp_path / "mismatch"
    assert research_cli.main(base + ["--out", str(out), "--mode", "run"]) == 4
    assert not (out / "results").exists()
    assert json.loads((out / "probe.json").read_text())["error"]["kind"] == "model_mismatch"


@needs_poppler
def test_cli_probe_is_one_request(setup):
    tmp_path, base, service, _ = setup
    assert research_cli.main(base + ["--out", str(tmp_path / "probe"), "--mode", "probe"]) == 0
    assert len(service.requests) == 1
    probe = json.loads((tmp_path / "probe/probe.json").read_text())
    assert probe["ok"] and probe["reported_model"] == "fake-model-2026-01-01"


@needs_poppler
def test_cli_external_endpoint_needs_permission_and_budget_for_one_repetition(setup, monkeypatch):
    tmp_path, base, service, config = setup
    monkeypatch.setenv("OI_MODEL_BASE_URL", "https://api.example.com/v1")
    assert research_cli.main(base + ["--out", str(tmp_path / "e1"), "--mode", "probe"]) == 2
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    manifest["documents"][0]["permitted_operations"] = ["read", "process"]
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    assert research_cli.main(base + ["--out", str(tmp_path / "e2"), "--mode", "probe", "--allow-external"]) == 2
    assert service.requests == []
    manifest["documents"][0]["permitted_operations"].append("external-process")
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    assert research_cli.main(base + ["--out", str(tmp_path / "e3"), "--mode", "probe", "--allow-external"]) == 2
    hashes = tmp_path / "hashes.json"
    assert research_cli.main(base + ["--out", str(tmp_path / "h"), "--write-page-hashes", str(hashes)]) == 0
    paid = ["--allow-external", "--source-commit", "a" * 40, "--expected-page-hashes", str(hashes)]
    small = {**config, "budget": {**config["budget"], "total_usd": 0.5}}
    (tmp_path / "small.json").write_text(json.dumps(small))
    small_base = [a if a != str(tmp_path / "config.json") else str(tmp_path / "small.json") for a in base]
    assert research_cli.main(small_base + ["--out", str(tmp_path / "e4"), "--mode", "run"] + paid) == 2
    assert service.requests == []                                    # one repetition does not fit 0.5 USD
    assert research_cli.main(base + ["--out", str(tmp_path / "e5"), "--mode", "probe"] + paid) == 0
    assert len(service.requests) == 1
    context = json.loads((tmp_path / "e5/run-context.json").read_text())
    assert context["source_commit"] == "a" * 40 and context["disclosure"]["external_transmission"] is True


@needs_poppler
def test_local_model_without_prices_needs_no_budget(setup, monkeypatch):
    tmp_path, base, service, config = setup
    local = {**config, "prices_usd_per_mtok": None, "budget": {"total_usd": None},
             "model": {**config["model"], "accept_reported": "exact", "token_parameter": "max_tokens",
                       "reasoning_effort": None, "temperature": 0.0}}
    (tmp_path / "local.json").write_text(json.dumps(local))
    local_base = [a if a != str(tmp_path / "config.json") else str(tmp_path / "local.json") for a in base]
    monkeypatch.setattr(research_cli, "MODEL_TRANSPORT", FakeService(model="fake-model"))
    assert research_cli.main(local_base + ["--out", str(tmp_path / "local"), "--mode", "probe"]) == 0
    call = json.loads((tmp_path / "local/probe.json").read_text())["call"]
    assert call["reported_model"] == "fake-model"
    ledger = json.loads((tmp_path / "local/budget-ledger.json").read_text())
    assert ledger["total_limit_usd"] is None and ledger["spent_usd"] == 0
    attempt = json.loads(next((tmp_path / "local/calls").glob("0001-*.json")).read_text())["attempts"][0]
    assert attempt["parameters"]["max_tokens"] == 64 and attempt["parameters"]["temperature"] == 0.0
    assert "reasoning_effort" not in attempt["parameters"]



# -- hardening of 2026-11-05: no retry on HTTP errors, reservations, inputs, workflow, owner script -----

@pytest.mark.parametrize("status, body, kind, outcome", [
    (500, b'{"error": {"message": "server error"}}', "unavailable", "unknown"),
    (429, b'{"error": {"message": "limit", "code": "project_spend_limit_exceeded"}}', "rate_limited", "failed_http"),
    (400, b'{"error": {"message": "response_format json is not supported"}}', "bad_request", "failed_http"),
    (401, b'{"error": {"message": "bad key"}}', "auth", "failed_http")])
def test_every_http_error_ends_the_request_without_retry(status, body, kind, outcome):
    calls = []

    def transport(url, data, headers, timeout):
        calls.append(1)
        return status, {}, body
    model = experiment_model(transport)
    with pytest.raises(research_model.ResearchError) as error:
        model.complete([{"role": "user", "content": "x"}], max_output_tokens=10)
    assert error.value.kind == kind and len(calls) == 1
    assert model.last_attempts[0]["outcome"] == outcome
    if status == 429:
        assert model.last_attempts[0]["error_code"] == "project_spend_limit_exceeded" and error.value.fatal


def test_worst_case_is_reserved_in_the_ledger_file_while_the_request_runs(tmp_path):
    seen = {}

    def transport(url, data, headers, timeout):
        ledger = json.loads((tmp_path / "ledger.json").read_text())
        seen["during"] = (ledger["spent_usd"], ledger["entries"][-1]["event"])
        return 200, {}, envelope(json.dumps({"question_id": "q1", "answer_markdown": "", "evidence": []}))
    runner = make_runner(tmp_path, transport)
    reading.run_passages(runner, "b2b", [{"pid": "P1", "doc_id": "D/1", "pages": [1], "text": "Text " * 20}],
                         {"id": "q1", "question": "?"}, "r")
    after = json.loads((tmp_path / "ledger.json").read_text())
    worst = after["entries"][0]["worst_case_usd"]
    assert seen["during"] == (pytest.approx(worst, abs=1e-6), "reserved")       # a killed run leaves this bound
    assert after["spent_usd"] < worst and [e["event"] for e in after["entries"]] == ["reservation_released", "charge"]


def test_server_error_is_charged_at_worst_case_and_stops(tmp_path):
    runner = make_runner(tmp_path, lambda *a: (503, {}, b"{}"))
    with pytest.raises(research_model.ResearchError) as error:
        reading.run_passages(runner, "b2b", [{"pid": "P1", "doc_id": "D/1", "pages": [1], "text": "Text " * 20}],
                             {"id": "q1", "question": "?"}, "r")
    assert error.value.fatal
    ledger = json.loads((tmp_path / "ledger.json").read_text())
    assert ledger["spent_usd"] == pytest.approx(ledger["entries"][-1]["worst_case_usd"], abs=1e-6)


@needs_poppler
def test_page_text_reference_mismatch_stops_before_anything(setup):
    tmp_path, base, service, _ = setup
    hashes = tmp_path / "hashes.json"
    assert research_cli.main(base + ["--out", str(tmp_path / "h"), "--write-page-hashes", str(hashes)]) == 0
    data = json.loads(hashes.read_text())
    data["page_text_sha256"]["D/1"][0] = "0" * 64
    hashes.write_text(json.dumps(data))
    assert research_cli.main(base + ["--out", str(tmp_path / "x"), "--mode", "probe",
                                     "--expected-page-hashes", str(hashes)]) == 2
    assert service.requests == [] and not (tmp_path / "x").exists()


def test_reference_page_hashes_cover_the_manifest():
    reference = json.loads((V11 / "owner-run/page-text-sha256.json").read_text())
    manifest = json.loads((V11 / "inputs/pdf-manifest.json").read_text())
    assert {d["doc_id"]: d["pages"] for d in manifest["documents"]} == \
        {k: len(v) for k, v in reference["page_text_sha256"].items()}
    assert reference["extraction"] == "pdftotext 24.02.0 -layout"


def test_workflow_has_no_paid_path():
    workflow = (ROOT / ".github/workflows/research-phase-b.yml").read_text()
    for forbidden in ("--mode probe", "--mode run", "--mode \"$MODE\"", "probe-and-run", "run-phase-b-probe",
                      "--allow-external", "contents: write"):
        assert forbidden not in workflow, forbidden
    assert workflow.count("--mode dry-run") == 1


def test_owner_run_files_match_their_checksums():
    for line in (V11 / "owner-run/SHA256SUMS").read_text().splitlines():
        digest, name = line.split(maxsplit=1)
        assert sha256((V11 / "owner-run" / name.strip()).read_bytes()).hexdigest() == digest, name


@pytest.mark.parametrize("args, message", [
    (["probe", "abc"], "full 40-character SHA"),
    (["probe", "0" * 40], "not the reviewed"),
    (["run", "0" * 40], "usage"),
    (["run", "0" * 40, "phase-b-run-x"], "passed probe"),
    (["probe", "0" * 40, "--engine", "vm"], "usage")])
def test_owner_script_refuses_before_any_network(args, message):
    import subprocess
    script = V11 / "owner-run/owner_run.sh"
    env = {"PATH": "/usr/bin:/bin", "HOME": "/nonexistent"}       # no gh, no docker: guards come first
    run = subprocess.run(["bash", str(script), *args], cwd=ROOT, capture_output=True, text=True, env=env)
    assert run.returncode == 2 and message in run.stderr, run.stderr
