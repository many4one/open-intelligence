"""Model bench: corpus integrity, quotation checks with byte offsets, the adapters (no network,
no model), the pipeline with scripted replies, cost control, metrics, CLI and the web page."""

import json
from pathlib import Path
import shutil

import pytest

from open_intelligence.bench import adapters, catalog, cli, corpus as corpus_module, hardware, metrics, pipeline
from open_intelligence.bench import reference as reference_module, schema, validate
from open_intelligence.research.model import ResearchError

ROOT = Path(__file__).resolve().parents[1]
CORPUS_DIR = ROOT / "eval/bench/corpus/bt-cum-8-v1"
REFERENCE = ROOT / "eval/bench/reference-v1/reference.jsonl"
QUOTE = ("Zum Stichtag befinden sich 380 Cum/Ex-Verdachtsfälle in Bearbeitung mit einem Volumen nicht "
         "anrechenbarer/erstatteter Kapitalertragsteuer inklusive Solidaritätszuschlag in Höhe von ca. 3,8 Mrd. Euro.")
SECRET = "sk-test-SECRET-123"


@pytest.fixture(scope="module")
def corpus():
    return corpus_module.load(CORPUS_DIR)


@pytest.fixture(scope="module")
def reference():
    return metrics.load_reference(REFERENCE)


def statement(**changes):
    base = {"id": "A1", "text": "Zum 31.12.2023 waren 380 Cum/Ex-Verdachtsfälle mit ca. 3,8 Mrd. Euro in Bearbeitung.",
            "category": "reported_figure", "speaker": "government", "entities": [{"name": "BMF", "type": "authority"}],
            "numbers": [{"value": "380", "unit": "Fälle", "meaning": "in Bearbeitung"}], "dates": ["31. Dezember 2023"],
            "page": 1, "quote": QUOTE, "uncertainty": "estimate", "uncertainty_note": "ca."}
    return {**base, **changes}


def analysis_reply(*statements):
    return json.dumps({"summary": "Kurzfassung.", "statements": list(statements), "entities": [], "relations": [],
                       "contradictions": []}, ensure_ascii=False)


def mock_entry(**changes):
    return adapters.ModelEntry(**{"key": "m", "adapter": "mock", "model": "m", "location": "local",
                                  "context_window": 200000, **changes})


def session_for(tmp_path, reply, **entry):
    adapter = adapters.MockAdapter(mock_entry(**entry), reply)
    return pipeline.Session(adapter, tmp_path, run_id=pipeline.new_run_id("t", adapter.entry, "x")), adapter


# -- corpus --------------------------------------------------------------------------------
def test_corpus_is_the_registered_eight_documents(corpus):
    assert corpus.manifest["totals"] == {"documents": 8, "pages": 61, "text_chars": 187158, "text_bytes": 190102}
    manifest = json.loads((ROOT / "experiments/sanierung/phase-b/v1.1/inputs/pdf-manifest.json").read_text())
    assert {d.doc_id: d.entry["pdf_sha256"] for d in corpus.documents} == \
        {d["doc_id"]: d["sha256"] for d in manifest["documents"]}
    registered = json.loads((ROOT / "experiments/sanierung/phase-b/v1.1/owner-run/page-text-sha256.json").read_text())
    assert {d.doc_id: [p["sha256"] for p in d.entry["pages"]] for d in corpus.documents} == registered["page_text_sha256"]


def test_page_ranges_are_byte_exact(corpus):
    doc = corpus.get("21/915")
    data = (CORPUS_DIR / doc.entry["text_file"]).read_bytes()
    for page in doc.entry["pages"]:
        assert data[page["byte_start"]:page["byte_end"]].decode() == doc.pages.page(page["number"]).text
    assert doc.byte_offset(len(doc.text)) == len(data) and doc.page_of_char(doc.entry["pages"][3]["char_start"]) == 4


def test_a_changed_text_file_is_refused(tmp_path):
    shutil.copytree(CORPUS_DIR, tmp_path / "c")
    target = tmp_path / "c/text/20-12988.txt"
    target.write_bytes(target.read_bytes().replace(b"380", b"381", 1))
    with pytest.raises(corpus_module.CorpusError, match="SHA-256 differs"):
        corpus_module.load(tmp_path / "c")


def test_build_never_overwrites(tmp_path):
    (tmp_path / "x").mkdir()
    (tmp_path / "x/file").write_text("x")
    with pytest.raises(corpus_module.CorpusError, match="never overwritten"):
        corpus_module.build(tmp_path, tmp_path / "m.json", tmp_path / "x", corpus_id="c")


# -- quotation checks ----------------------------------------------------------------------
def test_verified_quote_resolves_to_bytes_of_the_text_file(corpus):
    found = validate.check_quote(corpus, "20/12988", QUOTE, 1)
    assert found["valid"] and found["status"] in ("normalized", "loose") and found["found_page"] == 1
    data = (CORPUS_DIR / "text/20-12988.txt").read_bytes()
    original = data[found["byte_start"]:found["byte_end"]].decode()
    assert validate.loose_map(original)[0] == validate.loose_map(QUOTE)[0]
    assert original.startswith("Zum Stichtag") and original.endswith("Mrd. Euro.")
    assert found["text_sha256"] == corpus.get("20/12988").entry["text_sha256"] and found["offset_status"] == "resolved"


def test_invented_and_misplaced_quotes_are_never_valid(corpus):
    invented = validate.check_quote(corpus, "20/12988", "Zum Stichtag befinden sich 999 Cum/Ex-Verdachtsfälle in Bearbeitung.", 1)
    assert invented["status"] == "not_found" and not invented["valid"] and invented["byte_start"] is None
    wrong_page = validate.check_quote(corpus, "20/12988", QUOTE, 2)
    assert wrong_page["status"] == "wrong_page" and not wrong_page["valid"] and wrong_page["found_page"] == 1
    wrong_doc = validate.check_quote(corpus, "21/226", QUOTE, 1)
    assert wrong_doc["status"] == "wrong_document" and wrong_doc["found_in"] == ["20/12988"] and not wrong_doc["valid"]
    assert validate.check_quote(corpus, "99/1", QUOTE, 1)["status"] == "wrong_document"
    assert validate.check_quote(corpus, "99/1", "Das steht in keinem der Dokumente, ganz sicher.", 1)["status"] == "unknown_document"
    assert validate.check_quote(corpus, "20/12988", "", 1)["status"] == "no_quote"
    assert validate.check_quote(corpus, "20/12988", "380", 1)["status"] == "too_short"


def test_claimed_offsets_are_compared_not_trusted(corpus):
    output = schema.normalize_analysis(json.loads(analysis_reply(statement(byte_start=1, byte_end=5))))
    validate.validate_output(output, corpus, default_doc="20/12988")
    evidence = output["statements"][0]["evidence"]
    assert evidence["claimed_offsets"] == "mismatch" and evidence["byte_start"] != 1 and evidence["valid"]


def test_quote_outside_the_provided_context_is_marked(corpus):
    output = schema.normalize_analysis(json.loads(analysis_reply(statement())))
    counts = validate.validate_output(output, corpus, default_doc="20/12988",
                                      context=[{"doc_id": "20/12988", "char_start": 0, "char_end": 50}])
    assert counts["outside_context"] == 1 and output["statements"][0]["evidence"]["in_context"] is False


def test_reference_set_matches_the_corpus(corpus, reference, tmp_path):
    rebuilt = reference_module.build(ROOT / "eval/gold/v2-draft/aussagenkatalog.jsonl", corpus)
    assert rebuilt == reference and len(reference) == 62
    for item in reference:
        for evidence in item["evidence"]:
            if evidence["char_start"] is not None:
                doc = corpus.get(evidence["doc_id"])
                assert validate.loose_map(doc.text[evidence["char_start"]:evidence["char_end"]])[0] == \
                    validate.loose_map(evidence["quote"])[0]


# -- schema --------------------------------------------------------------------------------
def test_normalization_keeps_the_schema_and_counts_problems():
    data = {"summary": "s", "statements": [statement(category="Nonsense", speaker=None, page="S. 3"), "junk",
                                           statement(id="A1", quote=None), {"text": ""}],
            "entities": [{"name": "BaFin", "type": "authority", "quote": "x"}, {"type": "person"}],
            "relations": [{"subject": "a", "predicate": "b"}], "contradictions": [{"description": "d", "statement_ids": ["A1", "ZZ"]}]}
    out = schema.normalize_analysis(data)
    first, second = out["statements"]
    assert (first["category"], first["speaker"], first["page"]) == ("other", "unknown", 3)
    assert second["id"] != "A1" and second["quote"] == "" and out["relations"] == []
    assert len(out["entities"]) == 1 and out["contradictions"][0]["statement_ids"] == ["A1"]
    assert any("no quotation" in p for p in out["schema_problems"]) and any("not an object" in p for p in out["schema_problems"])
    assert schema.normalize_analysis("text")["schema_problems"] == ["reply is not a JSON object"]
    assert set(schema.ANALYSIS_SCHEMA["properties"]["statements"]["items"]["required"]) >= {"id", "text", "page", "quote", "uncertainty"}


# -- adapters ------------------------------------------------------------------------------
class FakeOllama:
    def __init__(self, content="{}", prompt_tokens=900, show=None):
        self.calls, self.content, self.prompt_tokens, self.show = [], content, prompt_tokens, show or {}

    def __call__(self, method, url, body, timeout):
        self.calls.append((method, url, None if body is None else json.loads(body)))
        path = url.split("11434", 1)[1]
        if path == "/api/chat":
            return 200, json.dumps({"model": "qwen3:14b", "message": {"content": self.content}, "done_reason": "stop",
                                    "prompt_eval_count": self.prompt_tokens, "eval_count": 100,
                                    "eval_duration": 4_000_000_000, "load_duration": 1_000_000_000}).encode()
        if path == "/api/show":
            return 200, json.dumps({"details": {"parameter_size": "14.8B", "quantization_level": "Q4_K_M", "family": "qwen3"},
                                    "model_info": {"qwen3.context_length": 40960}, **self.show}).encode()
        if path == "/api/tags":
            return 200, json.dumps({"models": [{"name": "qwen3:14b", "digest": "abc", "size": 9_300_000_000}]}).encode()
        if path == "/api/ps":
            return 200, json.dumps({"models": [{"name": "qwen3:14b", "size": 15_000_000_000, "size_vram": 15_000_000_000}]}).encode()
        return 200, json.dumps({"version": "0.99"}).encode()


def ollama_entry(**changes):
    return adapters.ModelEntry(**{"key": "q", "adapter": "ollama", "model": "qwen3:14b", "location": "local",
                                  "context_window": 32768, "think": False, **changes})


def test_ollama_request_sets_context_schema_and_reads_usage():
    fake = FakeOllama(content='{"summary": "x"}')
    adapter = adapters.OllamaAdapter(ollama_entry(), transport=fake)
    adapter.response_schema = schema.ANALYSIS_SCHEMA
    reply = adapter.complete([{"role": "user", "content": "hi"}], max_output_tokens=500)
    body = fake.calls[-1][2]
    assert body["options"] == {"num_predict": 500, "num_ctx": 32768, "temperature": 0.0, "seed": 7}
    assert body["format"] == schema.ANALYSIS_SCHEMA and body["think"] is False and body["stream"] is False
    assert (reply.prompt_tokens, reply.completion_tokens, reply.reported_model) == (900, 100, "qwen3:14b")
    assert adapter.last_attempts[0]["response"]["timings"]["eval_duration"] == 4.0
    identity = adapter.identify()
    assert identity["quantization"] == "Q4_K_M" and identity["digest"] == "abc" and identity["native_context_length"] == 40960
    assert adapter.memory()["loaded_bytes"] == 15_000_000_000
    assert all("127.0.0.1" in url for _, url, _ in fake.calls)


def test_ollama_refuses_everything_that_is_not_local():
    with pytest.raises(ResearchError, match="only talks to this machine"):
        adapters.OllamaAdapter(ollama_entry(base_url="http://gpu-box.example:11434"))
    with pytest.raises(ResearchError, match="cloud model"):
        adapters.OllamaAdapter(ollama_entry(model="qwen3-coder:480b-cloud"))
    remote = adapters.OllamaAdapter(ollama_entry(), transport=FakeOllama(show={"remote_host": "https://ollama.com"}))
    with pytest.raises(ResearchError, match="served remotely"):
        remote.identify()


def test_ollama_reports_a_full_context_window_as_truncation():
    adapter = adapters.OllamaAdapter(ollama_entry(context_window=4096), transport=FakeOllama(prompt_tokens=4096))
    with pytest.raises(ResearchError) as error:
        adapter.complete([{"role": "user", "content": "x"}], max_output_tokens=100)
    assert error.value.kind == "input_truncated_by_server"


def api_entry(**changes):
    return adapters.ModelEntry(**{"key": "gpt", "adapter": "openai", "model": "gpt-5.1", "location": "api",
                                  "base_url": "https://api.openai.com/v1", "api_key_env": "OI_MODEL_API_KEY",
                                  "reasoning_effort": "none", "temperature": None, "context_window": 400000,
                                  "prices": {"input": 1.25, "output": 10.0}, "prices_verified": True, **changes})


class FakeAPI:
    def __init__(self, content):
        self.content, self.requests = content, []

    def __call__(self, url, body, headers, timeout):
        self.requests.append((url, json.loads(body), dict(headers)))
        return 200, {}, json.dumps({"model": "gpt-5.1-2025-11-13", "choices": [{"message": {"content": self.content},
                                                                                "finish_reason": "stop"}],
                                    "usage": {"prompt_tokens": 2000, "completion_tokens": 300}}).encode()


def test_api_model_needs_explicit_release_and_a_key():
    env = {"OI_MODEL_API_KEY": SECRET}
    with pytest.raises(ResearchError, match="--allow-external"):
        adapters.create(api_entry(), env=env)
    with pytest.raises(ResearchError, match="local-only"):
        adapters.create(api_entry(), allow_external=True, local_only=True, env=env)
    with pytest.raises(ResearchError, match="it is not set"):
        adapters.create(api_entry(), allow_external=True, env={})
    with pytest.raises(ResearchError, match="not this machine"):
        adapters.create(api_entry(location="local"), env=env)
    adapter = adapters.create(api_entry(), allow_external=True, env=env, transport=FakeAPI("{}"))
    assert SECRET not in json.dumps(adapter.describe()) and adapter.describe()["authenticated"] in (True, False)


def test_local_openai_compatible_server_needs_no_release():
    entry = adapters.ModelEntry(key="l", adapter="openai", model="local-model", location="local",
                                base_url="http://127.0.0.1:8080/v1", token_parameter="max_tokens", accept_reported="exact")
    adapter = adapters.create(entry, env={})
    assert adapter.location == "local" and adapter.model.config.is_trusted


# -- pipeline ------------------------------------------------------------------------------
def test_full_analysis_checks_every_quotation(tmp_path, corpus):
    invented = statement(id="A2", text="Es gab 999 Fälle.", quote="Es gab 999 Fälle, sagt das Dokument angeblich.")
    session, adapter = session_for(tmp_path, lambda m: analysis_reply(statement(), invented))
    record = pipeline.run_analysis(session, corpus, "20/12988")
    assert record["status"] == "completed" and record["checks"]["valid"] == 1 and record["checks"]["not_found"] == 1
    good, bad = record["output"]["statements"]
    assert good["evidence"]["valid"] and good["evidence"]["byte_start"] > 0 and good["semantic_support"] == "not_assessed"
    assert not bad["evidence"]["valid"] and bad["evidence"]["byte_start"] is None
    assert record["disclosure"]["external_transmission"] is False and record["usage"]["cost_usd"] == 0.0
    user = adapter.requests[0][-1]["content"]
    assert "=== Dokument 20/12988 | PDF-Seite 2 |" in user and corpus.get("20/12988").pages.page(2).text.rstrip() in user
    stored = json.loads((tmp_path / "runs" / f"{record['run_id']}.json").read_text())
    assert stored["output"] == record["output"] and stored["documents"][0]["text_sha256"]
    assert json.loads((tmp_path / "ledger" / f"{record['run_id']}.json").read_text())["status"] == "closed"


def test_document_larger_than_the_window_is_refused_not_cut(tmp_path, corpus):
    session, adapter = session_for(tmp_path, lambda m: analysis_reply(), context_window=12000, max_output_tokens=4000)
    record = pipeline.run_analysis(session, corpus, "21/915")
    assert record["status"] == "failed" and record["error"]["kind"] == "too_large" and adapter.requests == []


def test_structured_analysis_covers_every_page_once(tmp_path, corpus):
    session, adapter = session_for(tmp_path, lambda m: analysis_reply(statement(quote="x" * 30)),
                                   context_window=12000, max_output_tokens=4000)
    record = pipeline.run_analysis(session, corpus, "21/915", method="analysis-structured")
    groups = record["context"]["parts"]
    assert len(groups) > 1 and [n for g in groups for n in g] == list(range(1, 20)) and len(adapter.requests) == len(groups)
    assert [s["id"] for s in record["output"]["statements"]][:2] == ["T1-A1", "T2-A1"]
    for request in adapter.requests:
        assert len(request[0]["content"]) + len(request[1]["content"]) <= 8000 * catalog.CHARS_PER_TOKEN


def answer_reply(*statements):
    return json.dumps({"answer": "380 Fälle.", "answerable": "partly", "statements": list(statements), "gaps": ""},
                      ensure_ascii=False)


QUESTION = {"id": "de-3", "question": "Was sagen die Bundestagsdokumente zum Ausmaß der Cum-Ex- und Cum-Cum-Skandale?"}


def test_qa_records_the_provided_context(tmp_path, corpus):
    reply = lambda m: answer_reply(statement(doc_id="20/12988"))   # noqa: E731
    session, _ = session_for(tmp_path, reply)
    full = pipeline.run_qa(session, corpus, QUESTION, method="qa-full")
    assert len(full["context"]["ranges"]) == 8 and full["output"]["statements"][0]["evidence"]["in_context"] is True
    session, adapter = session_for(tmp_path, reply)
    pages = pipeline.run_qa(session, corpus, QUESTION, method="qa-pages", budget_chars=9000)
    assert pages["context"]["chars"] <= 9000 + 200 * len(pages["context"]["pages"]) and pages["context"]["pages"]
    assert "Frage (de-3)" in adapter.requests[0][-1]["content"]
    session, _ = session_for(tmp_path, reply)
    page_two = corpus.get("21/548").pages.page(2).text
    passages = [{"pid": "P1", "doc_id": "21/548", "pages": [2], "text": page_two[200:1500]}]
    given = pipeline.run_qa(session, corpus, QUESTION, method="qa-passages", passages=passages)
    assert given["context"]["ranges"][0]["resolved"] == "text"
    assert given["output"]["statements"][0]["evidence"]["in_context"] is False      # verified, but was not provided


def test_structured_qa_answers_from_verified_statements_only(tmp_path, corpus):
    invented = statement(id="A2", quote="Diesen Satz gibt es im Dokument nicht, er ist frei erfunden.")

    def reply(messages):
        if "Dokumentkennung" in messages[0]["content"]:
            return answer_reply(statement(doc_id="20/12988"))
        return analysis_reply(statement(), invented)
    session, adapter = session_for(tmp_path, reply)
    record = pipeline.run_qa(session, corpus, QUESTION, method="qa-structured", doc_ids=["20/12988"])
    final = adapter.requests[-1][-1]["content"]
    assert len(adapter.requests) == 2 and QUOTE in final and "frei erfunden" not in final
    assert record["context"]["stage1"][0]["statements"] == 2 and len(record["context"]["ranges"]) == 1


# -- cost control --------------------------------------------------------------------------
def api_session(tmp_path, monkeypatch, fake, **kwargs):
    monkeypatch.setenv("OI_MODEL_API_KEY", SECRET)
    adapter = adapters.create(api_entry(**kwargs.pop("entry", {})), allow_external=True, transport=fake)
    return pipeline.Session(adapter, tmp_path, run_id=pipeline.new_run_id("t", adapter.entry, "x"), **kwargs)


def test_api_run_needs_a_limit_and_verified_prices(tmp_path, monkeypatch):
    fake = FakeAPI("{}")
    with pytest.raises(ResearchError, match="--max-cost-usd"):
        api_session(tmp_path, monkeypatch, fake)
    with pytest.raises(ResearchError, match="--prices-confirmed"):
        api_session(tmp_path, monkeypatch, fake, max_cost_usd=1.0, entry={"prices_verified": False})
    with pytest.raises(ResearchError, match="needs prices"):
        api_session(tmp_path, monkeypatch, fake, max_cost_usd=1.0, entry={"prices": None})
    assert fake.requests == []


def test_api_run_is_charged_and_the_key_stays_out_of_every_file(tmp_path, monkeypatch, corpus):
    fake = FakeAPI(analysis_reply(statement()))
    session = api_session(tmp_path, monkeypatch, fake, max_cost_usd=0.5)
    record = pipeline.run_analysis(session, corpus, "20/12988")
    assert record["status"] == "completed" and record["disclosure"]["external_transmission"] is True
    assert record["disclosure"]["endpoint_host"] == "api.openai.com" and record["disclosure"]["characters_sent"] > 4000
    assert record["usage"]["cost_usd"] == pytest.approx((2000 * 1.25 + 300 * 10.0) / 1e6)
    assert fake.requests[0][2]["Authorization"] == "Bearer " + SECRET and fake.requests[0][1]["reasoning_effort"] == "none"
    assert record["model_identity"]["pinned_reported_model"] is None or "gpt-5.1" in str(record["model_identity"])
    for path in tmp_path.rglob("*"):
        if path.is_file():
            assert SECRET not in path.read_text(encoding="utf-8")


def test_limit_stops_before_sending(tmp_path, monkeypatch, corpus):
    fake = FakeAPI(analysis_reply(statement()))
    session = api_session(tmp_path, monkeypatch, fake, max_cost_usd=0.01)
    record = pipeline.run_analysis(session, corpus, "20/12988")
    assert record["status"] == "failed" and record["error"]["kind"] == "budget" and fake.requests == []


def test_total_limit_counts_earlier_runs(tmp_path, monkeypatch, corpus):
    fake = FakeAPI(analysis_reply(statement()))
    first = api_session(tmp_path, monkeypatch, fake, max_cost_usd=0.2, total_limit_usd=0.2)
    pipeline.run_analysis(first, corpus, "20/12988")
    second = api_session(tmp_path, monkeypatch, fake, max_cost_usd=0.2, total_limit_usd=0.0056)
    record = pipeline.run_analysis(second, corpus, "20/12988") if second else None
    assert record["error"]["kind"] == "budget" and len(fake.requests) == 1


def test_restricted_document_is_not_sent_to_an_api(tmp_path, monkeypatch):
    shutil.copytree(CORPUS_DIR, tmp_path / "c")
    data = json.loads((tmp_path / "c/corpus.json").read_text())
    data["documents"][0]["permitted_operations"] = ["read", "process"]
    (tmp_path / "c/corpus.json").write_text(json.dumps(data))
    fake = FakeAPI(analysis_reply(statement()))
    session = api_session(tmp_path / "out", monkeypatch, fake, max_cost_usd=0.5)
    with pytest.raises(ResearchError, match="do not permit external processing"):
        pipeline.run_analysis(session, corpus_module.load(tmp_path / "c"), "20/12988")
    assert fake.requests == []


def test_estimate_contacts_nothing(corpus):
    plan = pipeline.estimate(api_entry(), corpus, "analysis-full", [d.doc_id for d in corpus.documents])
    assert plan["requests"] == 8 and plan["external_transmission"] and 0 < plan["expected_usd"] < plan["worst_case_usd"] < 2
    local = pipeline.estimate(ollama_entry(context_window=16384), corpus, "analysis-full", ["21/915"])
    assert local["worst_case_usd"] is None and local["fits_context_window"] is False
    assert pipeline.estimate(ollama_entry(context_window=16384), corpus, "analysis-structured", ["21/915"])["requests"] > 1


# -- metrics -------------------------------------------------------------------------------
def scored(tmp_path, corpus, reference, reply, **kwargs):
    session, _ = session_for(tmp_path, reply)
    record = pipeline.run_analysis(session, corpus, "20/12988", **kwargs)
    return record, metrics.score(record, reference)


def test_score_separates_sources_coverage_and_ratings(tmp_path, corpus, reference):
    no_number = statement(id="A2", text="Es gibt Verdachtsfälle in Bearbeitung.", numbers=[])
    invented = statement(id="A3", text="Es gab 999 Fälle.", quote="Es gab 999 Fälle, sagt das Dokument angeblich.")
    record, score = scored(tmp_path, corpus, reference, lambda m: analysis_reply(statement(), invented))
    assert score["source_quality"]["quotation_verified"] == 1 and score["source_quality"]["invented_or_not_found"] == 1
    rows = {r["reference_id"]: r for r in score["coverage"]["rows"]}
    assert rows["S01"]["status"] == "covered" and rows["S01"]["speaker_matches"] and rows["S02"]["status"] == "missed"
    assert score["coverage"]["reference_statements"] == 6 and score["factual_quality"]["status"].startswith("not_rated")
    _, weaker = scored(tmp_path, corpus, reference, lambda m: analysis_reply(no_number))
    assert {r["reference_id"]: r["status"] for r in weaker["coverage"]["rows"]}["S01"] == "evidence_only"
    cli.add_rating(tmp_path, record["run_id"], "A1", "correct", "", "t")
    cli.add_rating(tmp_path, record["run_id"], "A3", "incorrect", "", "t")
    rated = metrics.score(record, reference, ratings=metrics.load_ratings(tmp_path / "ratings.jsonl", record["run_id"]))
    assert rated["factual_quality"]["correct"] == 1 and rated["factual_quality"]["incorrect"] == 1
    comparison = metrics.compare(score, weaker)
    assert comparison["only_a"] == ["S01"] and comparison["comparable"]


def test_an_invented_quote_never_counts_as_coverage(tmp_path, corpus, reference):
    fake = statement(quote="380 Cum/Ex-Verdachtsfälle sind laut Dokument mit 3,8 Mrd. Euro in Bearbeitung gewesen.")
    _, score = scored(tmp_path, corpus, reference, lambda m: analysis_reply(fake))
    assert score["coverage"]["covered"] == 0 and score["source_quality"]["unbelegt"] == 1



# -- scoring dimensions (phase 1) --------------------------------------------------------------
Q54 = ("Nach Angaben der Bundesanstalt für Finanzdienstleistungsaufsicht (Bafin) haben 54 Institute eine Beteiligung "
       "an Cum/Cum-Gestaltungen bejaht bzw. wurden als solche gewertet.")
Q_SECTORS = "Anzahl 21 16 17"
Q_INSURERS = ("Zudem haben 18 Versicherer in der aktuellen Cum/Cum-Abfrage eine Beteiligung an Cum/Cum-Gestaltungen "
              "angegeben. Auf den Geschäftsbereich Wertpapieraufsicht entfallen insgesamt 3 Meldungen.")


def full_reply(statements=(), entities=(), relations=(), summary="Kurzfassung."):
    return json.dumps({"summary": summary, "statements": list(statements), "entities": list(entities),
                       "relations": list(relations), "contradictions": []}, ensure_ascii=False)


def atomic(sid, text, quote, page=2, numbers=()):
    return statement(id=sid, text=text, quote=quote, page=page, dates=[], uncertainty="hedged",
                     numbers=[{"value": n, "unit": "", "meaning": ""} for n in numbers])


def test_quotation_counts_use_one_rule_for_every_kind(tmp_path, corpus, reference, capsys):
    entities = [{"name": "BMF", "type": "authority", "role": "", "page": 2,
                 "quote": "Die Bekämpfung von Cum/Ex- und Cum/Cum-Gestaltungen hat für das Bundesministerium der Finanzen "
                          "höchste Priorität."},
                {"name": "BaFin", "type": "authority", "role": "", "page": 2,
                 "quote": "Die BaFin hat am 15. Dezember 2025 eine erneute Abfrage zu Cum-Cum-Geschäften gestartet."}]
    relations = [{"subject": "BaFin", "predicate": "startet", "object": "Abfrage", "page": 2,
                  "quote": "Die BaFin hat am 15. Dezember 2025 eine erneute Abfrage gestartet."}]
    session, _ = session_for(tmp_path, lambda m: full_reply([atomic("A1", "54 Institute bejahten.", Q54)], entities, relations))
    record = pipeline.run_analysis(session, corpus, "21/7322")
    qv = metrics.score(record, reference)["dimensions"]["quotation_verification"]
    assert (qv["all"]["items"], qv["all"]["verified"]) == (record["checks"]["items"], record["checks"]["valid"]) == (4, 2)
    assert {k: (v["items"], v["verified"], v["not_found"]) for k, v in qv["by_kind"].items()} == \
        {"statements": (1, 1, 0), "entities": (2, 1, 1), "relations": (1, 0, 1)}
    assert bench("show", record["run_id"], "--out", tmp_path) == 0
    shown = capsys.readouterr().out
    assert "statements 1/1, entities 1/2, relations 0/1" in shown and "[relation] BaFin – startet" in shown
    assert bench("report", record["run_id"], "--out", tmp_path, "--to", tmp_path / "r.md") == 0
    report = (tmp_path / "r.md").read_text()
    assert "| Entitäten | 2 | 1 | 1 |" in report and "| **alle** | 4 | 2 | 2 |" in report


def test_dates_field_never_supports_a_number_and_dates_are_checked(tmp_path, corpus, reference):
    a1 = atomic("A1", "In der BaFin-Abfrage 2025 haben 54 Institute (Drucksache 21/7322) eine Beteiligung bejaht.", Q54)
    a1["dates"] = ["15. Dezember 2025", "März 2026"]
    session, _ = session_for(tmp_path, lambda m: full_reply([a1]))
    score = metrics.score(pipeline.run_analysis(session, corpus, "21/7322"), reference)
    flagged = score["source_quality"]["numbers_not_in_own_quote"]
    assert flagged == [{"id": "A1", "numbers_not_in_quote": ["2025"], "dates_not_in_quote": ["15", "2025", "2026"]}]
    assert score["dimensions"]["quotation_verification"]["statement_anchors_not_in_quote"] == flagged


def test_atomic_statements_cover_a_reference_statement_jointly(tmp_path, corpus, reference):
    parts = [atomic("A1", "54 Institute bejahten eine Beteiligung.", Q54, numbers=["54"]),
             atomic("A2", "Davon 21 öffentlich-rechtlich, 16 genossenschaftlich, 17 privat-rechtlich.", Q_SECTORS),
             atomic("A3", "Zudem 18 Versicherer und 3 Meldungen der Wertpapieraufsicht.", Q_INSURERS)]
    session, _ = session_for(tmp_path, lambda m: full_reply(parts))
    score = metrics.score(pipeline.run_analysis(session, corpus, "21/7322"), reference)
    row = next(r for r in score["coverage"]["rows"] if r["reference_id"] == "S33")
    assert row["status"] == "covered_jointly" and row["model_statements"] == ["A1", "A2", "A3"]
    assert row["passages_cited"] == 3 and row["passages_total"] == 4 and row["numbers_missing"] == []
    assert score["coverage"]["covered_jointly"] == 1 and score["coverage"]["covered"] == 0
    cr = score["dimensions"]["content_recognition"]
    assert cr["figures_complete_jointly"] == 1 and cr["caveat_marked"] == cr["caveat_needed"] == 1
    assert score["dimensions"]["factual_correctness"]["status"].startswith("not_rated")
    assert score["dimensions"]["factual_correctness"]["semantic_support"] == {"not_assessed": 3}
    session, _ = session_for(tmp_path, lambda m: full_reply(parts[:1]))
    alone = metrics.score(pipeline.run_analysis(session, corpus, "21/7322"), reference)
    row = next(r for r in alone["coverage"]["rows"] if r["reference_id"] == "S33")
    assert row["status"] == "evidence_only" and row["numbers_missing"] == ["16", "17", "18", "21", "3"]
    assert metrics.compare(score, alone)["only_a"] == ["S33"]


def test_summary_figures_need_a_verified_quotation(tmp_path, corpus, reference):
    reply = full_reply([statement()], summary="380 Verdachtsfälle mit ca. 3,8 Mrd. Euro; dazu 999 Mio. Euro.")
    session, _ = session_for(tmp_path, lambda m: reply)
    summary = metrics.score(pipeline.run_analysis(session, corpus, "20/12988"), reference)["dimensions"][
        "quotation_verification"]["summary"]
    assert summary["numbers"] == 3 and summary["numbers_without_verified_quote"] == ["999"]


def test_reference_v1_is_frozen():
    from hashlib import sha256
    assert sha256(REFERENCE.read_bytes()).hexdigest() == \
        "2f31110952b718882f9d024502c7ff0a6957be09fe210a20fd624958352ff114", \
        "reference-v1 is the frozen comparison basis; build a new version instead of editing it"
    assert (REFERENCE.parent / "LIMITATIONS.md").is_file()

def test_attribution_tells_retrieval_loss_from_model_loss(tmp_path, corpus, reference):
    questions = cli.load_questions(ROOT / "eval/gold/v2-draft/questions.json")
    reply = lambda m: answer_reply(statement(doc_id="20/12988"))   # noqa: E731
    session, _ = session_for(tmp_path, reply)
    full = metrics.score(pipeline.run_qa(session, corpus, QUESTION, method="qa-full"), reference, questions=questions)
    t = full["attribution"]
    assert t["not_provided"] == 0 and t["used"] == 1 and t["provided_not_used"] == t["needed_statements"] - 1
    session, _ = session_for(tmp_path, lambda m: answer_reply())
    passages = [{"pid": "P1", "doc_id": "21/226", "pages": [1], "text": corpus.get("21/226").pages.page(1).text[:800]}]
    narrow = metrics.score(pipeline.run_qa(session, corpus, QUESTION, method="qa-passages", passages=passages),
                           reference, questions=questions)
    assert narrow["attribution"]["used"] == 0 and narrow["attribution"]["not_provided"] == narrow["attribution"]["needed_statements"]
    assert narrow["attribution"]["must_groups"]["not_provided"] == narrow["attribution"]["must_groups"]["total"] > 0


def test_reproducibility_of_repeats(tmp_path, corpus, reference):
    a, _ = scored(tmp_path, corpus, reference, lambda m: analysis_reply(statement()))
    b, _ = scored(tmp_path, corpus, reference, lambda m: analysis_reply(statement()))
    c, _ = scored(tmp_path, corpus, reference, lambda m: analysis_reply())
    assert metrics.reproducibility([a, b], reference)["covered_reference_jaccard"] == 1.0
    assert metrics.reproducibility([a, b], reference)["identical_raw_replies"] is True
    assert metrics.reproducibility([a, c], reference)["covered_reference_jaccard"] == 0.0


# -- hardware and catalogue ----------------------------------------------------------------
def test_hardware_probe_reads_a_mac(tmp_path):
    answers = {"sw_vers": "27.1", "machdep.cpu.brand_string": "Apple M6", "hw.memsize": str(32 * 1024 ** 3),
               "iogpu.wired_limit_mb": "0", "vm_stat": "Mach Virtual Memory Statistics: (page size of 16384 bytes)\n"
               "Pages free:  100000.\nPages inactive:  200000.\n", "ollama": "ollama version is 0.30.1",
               "system_profiler": json.dumps({"SPDisplaysDataType": [{"sppci_model": "Apple M6", "sppci_cores": "10",
                                                                      "spdisplays_mtlgpufamilysupport": "spdisplays_metal4"}]})}

    def run(command):
        return next((v for k, v in answers.items() if k in " ".join(command)), None)
    facts = hardware.probe(run=run, system="Darwin", home=str(tmp_path))
    assert facts["chip"] == "Apple M6" and facts["unified_memory_gb"] == 32.0 and facts["metal"] == "spdisplays_metal4"
    assert facts["available_memory_gb"] == 4.6 and facts["runtimes"]["ollama"] and facts["runtimes"]["mlx-lm"] is None


def test_catalogue_and_recommendation_by_memory():
    entries = catalog.load()
    assert entries["gpt-5.1"].prices_verified and not entries["gpt-5.5"].prices_verified
    assert all(e.location == "local" for e in entries.values() if e.adapter == "ollama")
    small, large = catalog.recommend(entries, 16), catalog.recommend(entries, 32)
    assert small["tiers"]["small"]["model"] == "qwen3:4b" and small["tiers"]["large"] is None
    assert large["tiers"]["medium"]["model"] == "gpt-oss:20b" and large["tiers"]["medium"]["context_window"] == 32768
    for tier in large["tiers"].values():
        assert tier is None or tier["estimated_memory_gb"] <= large["usable_for_model_gb"]
    assert catalog.memory_estimate_gb(entries["qwen3-14b"], 32768) > catalog.memory_estimate_gb(entries["qwen3-14b"], 16384)


# -- command line and web page -------------------------------------------------------------
def bench(*args):
    return cli.main([str(a) for a in args])


def test_cli_run_show_score_compare(tmp_path, capsys):
    out = tmp_path / "out"
    assert bench("run", "--model", "mock", "--method", "analysis-full", "--doc", "20/12988", "--out", out) == 0
    assert bench("run", "--model", "mock-faulty", "--method", "analysis-full", "--doc", "20/12988", "--out", out) == 0
    good, faulty = sorted(p.name for p in (out / "runs").iterdir() if "faulty" not in p.name)[0], \
        next(p.name for p in (out / "runs").iterdir() if "faulty" in p.name)
    capsys.readouterr()
    assert bench("show", faulty, "--out", out) == 0
    shown = capsys.readouterr().out
    assert "NOT_FOUND (NO VALID SOURCE)" in shown and "WRONG_PAGE" in shown and "bytes" in shown
    assert bench("score", good, faulty, "--out", out, "--json") == 0
    scores = json.loads(capsys.readouterr().out)["scores"]
    assert scores[1]["source_quality"]["invented_or_not_found"] == scores[0]["source_quality"]["invented_or_not_found"] + 1
    assert bench("compare", good, faulty, "--out", out) == 0 and "erfundene Zitate" in capsys.readouterr().out
    assert bench("rate", good, "A1", "correct", "--out", out) == 0
    assert bench("run", "--model", "mock", "--method", "qa-structured", "--question", "de-4", "--doc", "20/12988",
                 "--out", out, "--json") == 0
    assert json.loads(capsys.readouterr().out.split("\n", 1)[1])[0]["checks"]["valid"] >= 1


def test_cli_refuses_api_runs_without_release(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OI_MODEL_API_KEY", SECRET)
    fake = FakeAPI(analysis_reply(statement()))
    monkeypatch.setattr(cli, "TRANSPORT", fake)
    base = ("run", "--model", "gpt-5.1", "--method", "analysis-full", "--doc", "20/12988", "--out", tmp_path)
    assert bench(*base) == 2 and "EXTERNAL TRANSMISSION" in capsys.readouterr().err
    assert bench(*base, "--confirm", "SEND") == 2 and "--allow-external" in capsys.readouterr().err
    assert bench(*base, "--confirm", "SEND", "--allow-external") == 2 and "--max-cost-usd" in capsys.readouterr().err
    assert bench(*base, "--confirm", "SEND", "--allow-external", "--max-cost-usd", "0.01") == 2
    monkeypatch.setenv("OI_BENCH_LOCAL_ONLY", "1")
    assert bench(*base, "--confirm", "SEND", "--allow-external", "--max-cost-usd", "1") == 2
    assert fake.requests == [] and SECRET not in capsys.readouterr().err
    monkeypatch.delenv("OI_BENCH_LOCAL_ONLY")
    assert bench(*base, "--confirm", "SEND", "--allow-external", "--max-cost-usd", "1") == 0 and len(fake.requests) == 1
    assert bench("run", "--model", "gpt-5.5", "--method", "analysis-full", "--doc", "20/12988", "--out", tmp_path,
                 "--confirm", "SEND", "--allow-external", "--max-cost-usd", "1") == 2
    assert "--prices-confirmed" in capsys.readouterr().err and len(fake.requests) == 1


def test_cli_guards_and_reports(tmp_path, capsys):
    assert bench("run", "--model", "mock", "--method", "qa-full", "--question", "H1", "--out", tmp_path) == 2
    assert "holdout" in capsys.readouterr().err
    assert bench("estimate", "--model", "qwen3-14b", "--method", "analysis-full", "--doc", "21/915", "--json") == 0
    assert json.loads(capsys.readouterr().out)["worst_case_usd"] is None
    assert bench("corpus", "--json") == 0 and json.loads(capsys.readouterr().out)["totals"]["pages"] == 61
    assert bench("models", "--memory-gb", "32") == 0 and "qwen3:14b" in capsys.readouterr().out
    assert bench("hardware", "--json") == 0 and "hardware" in json.loads(capsys.readouterr().out)
    assert bench("run", "--model", "nope", "--method", "analysis-full", "--doc", "20/12988") == 2


def test_web_page_renders_and_runs_a_mock_test(tmp_path, monkeypatch):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest
    monkeypatch.chdir(ROOT)
    monkeypatch.setenv("OI_BENCH_OUT", str(tmp_path))
    app = AppTest.from_file(str(ROOT / "src/open_intelligence/bench/app.py"), default_timeout=60).run()
    assert not app.exception and app.header[0].value == "Test starten"
    app.selectbox(key="model").set_value("mock-faulty").run()
    app.button(key="start").click().run()
    assert not app.exception and len(list((tmp_path / "runs").iterdir())) == 1
    app.sidebar.radio(key="view").set_value("Ergebnis und Belege").run()
    assert not app.exception and any("NICHT im Dokument" in d.value.to_string() for d in app.dataframe)
    app.sidebar.radio(key="view").set_value("Referenzsatz").run()
    assert not app.exception


# -- reasoning models (gpt-oss) and reports --------------------------------------------------
class FakeReasoner(FakeOllama):
    """Honours the JSON constraint only without a schema; puts reasoning into ``thinking``."""

    def __call__(self, method, url, body, timeout):
        if url.endswith("/api/chat"):
            self.calls.append((method, url, json.loads(body)))
            sent = json.loads(body)
            content = "" if isinstance(sent.get("format"), dict) else '{"antwort": "Drei Seiten.", "zahl": 3}'
            return 200, json.dumps({"model": "gpt-oss:20b", "message": {"content": content, "thinking": "Count pages."},
                                    "done_reason": "stop", "prompt_eval_count": 60, "eval_count": 40,
                                    "eval_duration": 1_000_000_000, "prompt_eval_duration": 500_000_000}).encode()
        return super().__call__(method, url, body, timeout)


def test_catalogue_has_gpt_oss_within_32_gb():
    entry = catalog.load()["gpt-oss-20b"]
    assert (entry.model, entry.think, entry.context_window) == ("gpt-oss:20b", "low", 49152)
    assert catalog.memory_estimate_gb(entry) <= catalog.usable_memory_gb(32)
    assert entry.context_window >= 24500 + entry.max_output_tokens       # the longest document plus reasoning and output


def test_ollama_think_level_and_format_modes():
    fake = FakeReasoner()
    adapter = adapters.OllamaAdapter(ollama_entry(model="gpt-oss:20b", think="low", format_mode="none"), transport=fake)
    adapter.response_schema = schema.ANALYSIS_SCHEMA
    adapter.complete([{"role": "user", "content": "x"}], max_output_tokens=100)
    assert fake.calls[-1][2]["think"] == "low" and "format" not in fake.calls[-1][2]
    assert adapter.last_attempts[0]["response"]["thinking"] == "Count pages."
    strict = adapters.OllamaAdapter(ollama_entry(model="gpt-oss:20b", think="low"), transport=fake)
    strict.response_schema = schema.ANALYSIS_SCHEMA
    with pytest.raises(ResearchError, match="no answer text"):
        strict.complete([{"role": "user", "content": "x"}], max_output_tokens=100)


def test_check_model_finds_the_working_output_constraint(monkeypatch, capsys):
    monkeypatch.setattr(cli, "TRANSPORT", FakeReasoner())
    assert bench("check-model", "--model", "gpt-oss-20b", "--json") == 0
    result = json.loads(capsys.readouterr().out)
    assert result["recommended_format_mode"] == "json" and not result["modes"]["schema"]["ok"]
    assert result["modes"]["json"]["output_tokens_per_second"] == 40.0 and result["memory"] is None
    assert bench("check-model", "--model", "gpt-5.1") == 2


def test_additions_and_report_name_what_the_reference_lacks(tmp_path, capsys, corpus):
    extra = statement(id="A2", text="Die Antwort wurde mit Schreiben vom 12. September 2024 übermittelt.", numbers=[],
                      quote="Die Antwort wurde namens der Bundesregierung mit Schreiben des Bundesministeriums der "
                            "Finanzen vom 12. September 2024 übermittelt.")
    session, _ = session_for(tmp_path, lambda m: analysis_reply(statement(), extra))
    record = pipeline.run_analysis(session, corpus, "20/12988")
    assert bench("additions", record["run_id"], "--out", tmp_path, "--json") == 0
    assert [s["id"] for s in json.loads(capsys.readouterr().out)] == ["A2"]
    assert bench("rate", record["run_id"], "A2", "correct", "--important-addition", "--out", tmp_path) == 0
    capsys.readouterr()
    assert bench("report", record["run_id"], "--out", tmp_path, "--to", tmp_path / "r.md") == 0
    report = (tmp_path / "r.md").read_text()
    assert "| S01 | covered | A1 |" in report and "**A2**" in report and "als wichtige Ergänzung markiert: A2" in report
    assert "2 von 2 Zitaten" in report and "Externe Übertragung: nein" in report
