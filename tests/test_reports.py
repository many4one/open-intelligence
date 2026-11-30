"""Report pipeline with a deterministic fake model: quotation levels, fail-closed support
gate, checked report text, drafts, revocation, safe export, trust boundary, scope isolation,
safe rendering."""

import json
from pathlib import Path
import re
import shutil
import sys

import pytest

from open_intelligence.cli_common import FAILED
from open_intelligence.core.foundation import Operation
from open_intelligence.reports import cli as report_cli, pipeline, render

sys.path.insert(0, str(Path(__file__).parent))
from test_documents import AUTHORITY, no_network, process, root, store  # noqa: E402,F401 (fixtures)

HTML = ("<html><body><h1>Antwort der Bundesregierung</h1>"
        "<p>Bei 76 Fällen wurde Kapitalertragsteuer in Höhe von 205 Millionen Euro zurückgefordert.</p>"
        "<p>Insgesamt befinden sich 240 Verdachtsfälle in Bearbeitung.</p></body></html>").encode()
LDA = json.dumps({"registrant": {"name": "Example Exchange Inc."},
                  "description": "Lobbying on digital asset market structure legislation.\n"
                                 "Payment <img src=x onerror=alert(1)> stablecoin bill."}).encode()
WEATHER = b"<p>Das Wetter bleibt morgen kalt und regnerisch.</p>"
LOCAL = "http://localhost:11434/v1"


class FakeModel:
    """Extracts the first sentence of each passage (plus a bogus and an off-batch finding),
    judges weather statements, a BaFin synthesis and a court-case heading unsupported, and
    writes a report with deliberate defects."""

    def __init__(self, config=None):
        self.config, self.calls, self.prompts = config, [], []

    def reply(self, text):
        return type("Reply", (), {"text": text, "prompt_tokens": 100, "completion_tokens": 50,
                                  "reported_model": "fake", "finish_reason": "stop"})()

    def complete(self, messages):
        system, user = messages[0]["content"], messages[1]["content"]
        self.calls.append(system[:40])
        self.prompts.append(user)
        if "answer a research question from source passages" in system:
            findings = []
            for pid, body in re.findall(r"<<<(P\d+) \|[^\n]*>>>\n(.*?)\n<<<END \1>>>", user, re.S):
                first = re.split(r"(?<=[.!?])\s", body.strip())[0]
                findings.append({"passage": pid, "statement": f"Aussage aus {pid}: {first}", "quote": first})
                findings.append({"passage": pid, "statement": "Erfunden", "quote": "Dieser Satz steht nirgends."})
            findings.append({"passage": "P99", "statement": "Fremd", "quote": "x"})
            return self.reply("<think>{ignored}</think>" + json.dumps({"findings": findings}))
        if "You check evidence" in system:
            verdicts = []
            for item, text in re.findall(r"  ([FBH]\d+)\.1: (.*)", user):
                bad = any(word in text for word in ("Wetter", "BaFin", "Bundesverfassungsgericht"))
                verdicts.append({"id": f"{item}.1", "verdict": "unsupported" if bad else "supported", "reason": "t"})
            return self.reply(json.dumps({"verdicts": verdicts}))
        ids = re.findall(r"^(F\d+) \[", user, re.M)
        money = next((fid for fid, line in re.findall(r"^(F\d+) (\[.*)$", user, re.M) if "205" in line), ids[0])
        return self.reply(json.dumps({
            "title": "Ergebnisse <b>Test</b>",
            "summary": [{"text": "Es wurden 205 Millionen Euro zurückgefordert.", "cites": [money]}],
            "sections": [{"heading": "Kapitalertragsteuer", "paragraphs": [
                {"text": "Insgesamt betrifft dies Kapitalertragsteuer.", "cites": ids},
                {"text": "Ohne Beleg.", "cites": []},
                {"text": "Es waren 999 Fälle.", "cites": [ids[0], "F99"]}]},
                {"heading": "Bundesverfassungsgerichtsverfahren", "paragraphs": [
                    {"text": "Die BaFin forderte Aufklärung.", "cites": [money]},
                    {"text": "Kapitalertragsteuer <b>in Höhe von 205 Millionen Euro</b>.", "cites": [money]}]}],
            "open_questions": ["Wer ist verantwortlich?"]}))


@pytest.fixture
def setup(root, monkeypatch):
    monkeypatch.setenv("OI_MODEL_BASE_URL", LOCAL)
    monkeypatch.setenv("OI_MODEL", "fake-27b")
    monkeypatch.setenv("OI_TRUSTED_MODEL_ENDPOINTS", LOCAL)
    monkeypatch.delenv("OI_EMBEDDING_MODEL", raising=False)
    models = []
    monkeypatch.setattr(report_cli, "MODEL_FACTORY", lambda config: models.append(FakeModel(config)) or models[-1])
    for content, name, kind in ((HTML, "antwort.html", "text/html"), (LDA, "filing.json", "application/json"),
                                (WEATHER, "wetter.html", "text/html")):
        assert process(root, store(root, None, content, name=name, content_type=kind).retrieval_id).status == "indexed"
    return root, models


def run(root, *argv, workspace=None):
    args = list(argv) + ["--actor", "tester", "--store", str(root)] + (["--workspace", workspace] if workspace else [])
    return report_cli.main(args)


def written(root, workspace=None):
    from open_intelligence.cli_common import context
    directory = context(root, workspace).directory / "reports"
    (folder,) = list(directory.iterdir())
    return folder, json.loads((folder / "report.json").read_text())


QUESTION = "Rückforderung Kapitalertragsteuer Fälle Wetter Lobbying stablecoin"
WITHHELD = ("Ohne Beleg", "999 Fälle", "BaFin", "Bundesverfassungsgerichtsverfahren", "Wer ist verantwortlich",
            "Ergebnisse", "Befunde")


def test_verified_report_publishes_only_checked_statements_and_text(setup, capsys):
    root, models = setup
    code = run(root, QUESTION)
    assert code == 0, capsys.readouterr().err
    folder, record = written(root)
    assert {p.name for p in folder.iterdir()} == {"report.md", "report.html", "report.json"}
    assert oct(folder.stat().st_mode & 0o777) == "0o700" and oct((folder / "report.json").stat().st_mode & 0o777) == "0o600"
    by_quote = {f["quote"]: f for f in record["findings"]}
    html_finding = next(f for f in record["findings"] if "205 Millionen" in f["quote"])
    assert html_finding["evidence"]["status"] == "exact_in_original" and html_finding["evidence"]["verified"]
    assert html_finding["evidence"]["byte_start"] is not None
    json_finding = next(f for f in record["findings"] if f["passage"] in
                        {p["pid"] for p in record["passages"] if p["source"]["record_id"] == "filing.json"})
    assert json_finding["evidence"]["status"] == "found_in_document_extraction"
    assert json_finding["evidence"]["found"] and not json_finding["evidence"]["verified"]
    assert by_quote["Dieser Satz steht nirgends."]["evidence"]["status"] == "not_found"
    assert not any(f["passage"] == "P99" for f in record["findings"])                  # off-batch finding dropped
    weather = next(f for f in record["findings"] if "Wetter" in f["quote"])
    assert weather["semantic_support"]["status"] == "unsupported"
    # only supported statements are used, and the writing model is told so (never "[checked]")
    assert set(record["used_findings"]) == {f["id"] for f in record["findings"]
                                            if f["evidence"]["found"] and f["semantic_support"]["status"] == "supported"}
    compose_prompt = models[0].prompts[next(i for i, c in enumerate(models[0].calls) if "write a research" in c)]
    assert "[checked]" not in compose_prompt and "[supported]" in compose_prompt
    assert "[uncertain]" not in compose_prompt and "[not checked]" not in compose_prompt
    cited = {c for b in record["report"]["summary"] for c in b["cites"]} | {
        c for s in record["report"]["sections"] for p in s["paragraphs"] for c in p["cites"]}
    assert cited <= set(record["used_findings"]) and weather["id"] not in cited
    # report text: deterministic title, checked headings, only text that passed every check
    assert record["report"]["title"] == f"Recherchebericht: {QUESTION}"
    assert record["report"]["model_title"] == "Ergebnisse <b>Test</b>"
    assert [s["heading"] for s in record["report"]["sections"]] == ["Kapitalertragsteuer", "Abschnitt 2"]
    published = json.dumps(record["report"]["summary"] + record["report"]["sections"], ensure_ascii=False)
    assert "Insgesamt betrifft dies" in published and "205 Millionen" in published and "in Höhe von" in published
    reasons = {q["text"]: q["reasons"] for q in record["quarantine"]}
    assert reasons["Ohne Beleg."] == ["kein gültiger Beleg"]
    assert any("999" in r for r in reasons["Es waren 999 Fälle."])
    assert reasons["Die BaFin forderte Aufklärung."] == ["Begriffe nicht in den zitierten Stellen: Aufklärung, BaFin"]
    assert any("F99" in i for i in record["issues"])
    for name in ("report.md", "report.html"):
        page = (folder / name).read_text()
        assert not [w for w in WITHHELD if w in page], name
        assert "Vorläufiger Recherchebericht auf Basis einzelner Quellen" in page and "ENTWURF" not in page
    assert record["mode"] == "verified" and record["published"] and not record["export"]
    assert all(f["corroboration"]["status"] == "not_assessed" for f in record["findings"])
    assert record["model"]["endpoint_trusted"] and not record["disclosure"]["external_transmission"]
    assert record["usage"]["requests"] == len(models[0].calls) and "api_key" not in json.dumps(record["model"])


def test_rendering_escapes_text_and_distinguishes_quotation_levels(setup):
    root, _ = setup
    run(root, QUESTION)
    folder, record = written(root)
    page = (folder / "report.html").read_text()
    assert "<img src=x" not in page and "<b>in Höhe" not in page and "&lt;b&gt;in Höhe von 205 Millionen Euro&lt;/b&gt;" in page
    assert '<span class="badge ok">Zitat wörtlich im Original</span>' in page
    assert ('<span class="badge mid">Zitat nur im extrahierten Text gefunden (nicht gegen Original geprüft)</span>'
            in page)
    assert "unabhängige Bestätigung nicht geprüft" in page
    assert "http" not in re.sub(r'href="https?://[^"]*"', "", page).split("<style>")[0]
    markdown = (folder / "report.md").read_text()
    assert markdown.startswith("# Recherchebericht: ") and "## Belege" in markdown and "[1]" in markdown


def test_original_only_excludes_extraction_matches(setup):
    root, _ = setup
    assert run(root, QUESTION, "--original-only") == 0
    _, record = written(root)
    used = {f["id"]: f for f in record["findings"] if f["id"] in record["used_findings"]}
    assert used and all(f["evidence"]["verified"] for f in used.values()) and record["original_only"]


def test_missing_verdicts_fail_closed_and_drafts_are_labelled(setup, monkeypatch, capsys):
    root, _ = setup

    class Silent(FakeModel):
        def complete(self, messages):
            if "You check evidence" in messages[0]["content"]:
                self.calls.append("check")
                return self.reply(json.dumps({"verdicts": []}))
            return super().complete(messages)
    models = []
    monkeypatch.setattr(report_cli, "MODEL_FACTORY", lambda config: models.append(Silent(config)) or models[-1])
    from open_intelligence.cli_common import context
    reports_dir = context(root, None).directory / "reports"
    assert run(root, QUESTION) == 4                                                    # verified: nothing usable
    err = capsys.readouterr().err
    assert "no valid verdict" in err and "No report text written" in err
    (folder,) = list(reports_dir.iterdir())                                            # record only, for audit
    assert [p.name for p in folder.iterdir()] == ["report.json"]
    record = json.loads((folder / "report.json").read_text())
    assert not record["published"] and record["used_findings"] == [] and record["report"]["summary"] == []
    assert record["diagnostics"][0]["error"] == "no matching verdict"
    assert "verdicts" in record["diagnostics"][0]["reply_start"]
    shutil.rmtree(folder)
    # a draft may use the unchecked statements, but its text is not checked either: nothing published
    assert run(root, QUESTION, "--draft") == 1
    (folder,) = list(reports_dir.iterdir())
    assert [p.name for p in folder.iterdir()] == ["report.json"]
    record = json.loads((folder / "report.json").read_text())
    assert record["mode"] == "draft" and not record["published"] and record["quarantine"]
    compose_prompt = next(p for p in models[-1].prompts if "FINDINGS:" in p)
    assert "[not checked]" in compose_prompt and "[checked]" not in compose_prompt


def test_draft_without_checks_is_marked_throughout(setup, capsys):
    root, models = setup
    assert run(root, QUESTION, "--no-support-check") == 2
    assert "only with --draft" in capsys.readouterr().err and models == []
    assert run(root, QUESTION, "--draft", "--no-support-check") == 0
    folder, record = written(root)
    markdown = (folder / "report.md").read_text()
    assert markdown.startswith("# ENTWURF – Recherchebericht") and "Text nicht geprüft" in markdown
    assert "Offene Fragen (Modellvorschlag, nicht geprüft)" in markdown and "Wer ist verantwortlich?" in markdown
    assert "## Nicht belegte Modellausgabe" in markdown and "Ohne Beleg." in markdown
    assert "## Bundesverfassungsgerichtsverfahren" not in markdown                      # unchecked heading: neutral
    assert not any("You check evidence" in c for c in models[0].calls)
    assert all(f["semantic_support"]["status"] == "not_assessed" for f in record["findings"])


def test_failed_support_check_writes_no_verified_report(setup, monkeypatch, capsys):
    root, _ = setup
    from open_intelligence.ai.model import ModelError

    class Broken(FakeModel):
        def complete(self, messages):
            if "You check evidence" in messages[0]["content"]:
                raise ModelError("unavailable", "server down")
            return super().complete(messages)
    monkeypatch.setattr(report_cli, "MODEL_FACTORY", lambda config: Broken(config))
    assert run(root, QUESTION) == 4
    assert "model error (unavailable)" in capsys.readouterr().err
    _, record = written(root)
    assert not record["published"] and record["diagnostics"][0]["error"] == "unavailable"


def test_reports_are_removed_when_originals_go_or_restrictions_narrow(root, monkeypatch, capsys):
    from open_intelligence.acquisition import cli as acquisition_cli, sources
    from open_intelligence.cli_common import context
    from open_intelligence.core.foundation import Operation, SourceRestrictions
    monkeypatch.setenv("OI_MODEL_BASE_URL", LOCAL)
    monkeypatch.setenv("OI_TRUSTED_MODEL_ENDPOINTS", LOCAL)
    monkeypatch.setenv("OI_MODEL", "fake-27b")
    monkeypatch.setattr(report_cli, "MODEL_FACTORY", lambda config: FakeModel(config))
    stored = store(root, None, HTML, name="antwort.html", content_type="text/html")
    process(root, stored.retrieval_id)
    reports_dir = context(root, None).directory / "reports"
    assert run(root, "Rückforderung Kapitalertragsteuer") == 0
    assert run(root, "Rückforderung Kapitalertragsteuer", workspace="alpha") == 0      # uses the public document
    alpha_dir = context(root, "alpha").directory / "reports"
    assert run(root, "x", "--prune") == 2
    assert run(root, "--prune") == 0 and len(list(reports_dir.iterdir())) == 1        # still permitted: kept
    narrowed = dict(sources.TRUSTED_RESTRICTIONS)
    narrowed["sec"] = SourceRestrictions("open-source-research", frozenset({Operation.READ, Operation.PROCESS}))
    monkeypatch.setattr(sources, "TRUSTED_RESTRICTIONS", narrowed)
    assert run(root, "--prune") == 0 and list(reports_dir.iterdir()) == []
    assert "1 report(s) removed" in capsys.readouterr().out
    monkeypatch.undo()
    code = acquisition_cli.main(["originals", "delete", stored.retrieval_id, "--confirm", "--actor", "t",
                                 "--store", str(root)])
    assert code == 0 and "stored report(s) that used it" in capsys.readouterr().out
    assert list(alpha_dir.iterdir()) == []                                              # workspace report removed too


def test_export_directory_must_be_new(setup, tmp_path, capsys):
    root, _ = setup
    existing = tmp_path / "existing"
    existing.mkdir()
    assert run(root, QUESTION, "--out-dir", str(existing)) == 2
    link = tmp_path / "link"
    link.symlink_to(tmp_path / "elsewhere")
    assert run(root, QUESTION, "--out-dir", str(link)) == 2 and not (tmp_path / "elsewhere").exists()
    target = tmp_path / "export"
    assert run(root, QUESTION, "--out-dir", str(target)) == 0
    assert "NOT removed" in capsys.readouterr().err
    assert sorted(p.name for p in target.iterdir()) == ["report.html", "report.json", "report.md"]
    assert all(oct(p.stat().st_mode & 0o777) == "0o600" for p in target.iterdir())
    assert json.loads((target / "report.json").read_text())["export"] is True


def test_symlinked_reports_directory_is_refused(setup, tmp_path, capsys):
    root, _ = setup
    from open_intelligence.cli_common import context
    target = tmp_path / "target"
    target.mkdir()
    (context(root, None).directory / "reports").symlink_to(target)
    assert run(root, QUESTION) == 4 and "symbolic link" in capsys.readouterr().err
    assert list(target.iterdir()) == []


def test_untrusted_endpoint_needs_explicit_permission(setup, monkeypatch, capsys):
    root, models = setup
    monkeypatch.setenv("OI_MODEL_BASE_URL", "https://gpu.example.org/v1")
    assert run(root, "Kapitalertragsteuer") == 2
    assert "OI_TRUSTED_MODEL_ENDPOINTS" in capsys.readouterr().err and models == []
    assert run(root, "Kapitalertragsteuer", "--allow-external") == 0                  # public sources permit it
    _, record = written(root)
    assert record["disclosure"]["external_transmission"] is True


def test_private_files_never_leave_without_permission(root, monkeypatch, capsys):
    monkeypatch.setenv("OI_MODEL_BASE_URL", "https://gpu.example.org/v1")
    monkeypatch.setenv("OI_MODEL", "big")
    models = []
    monkeypatch.setattr(report_cli, "MODEL_FACTORY", lambda config: models.append(FakeModel(config)) or models[-1])
    private = store(root, "alpha", b"<p>Vertrauliche Notiz zu Kapitalertragsteuer.</p>", name="notiz.html")
    process(root, private.retrieval_id, "alpha")
    code = run(root, "Kapitalertragsteuer", "--allow-external", workspace="alpha")
    assert code == 1 and "do not permit external processing" in capsys.readouterr().err
    assert models == [] or models[0].calls == []


def test_workspace_reports_use_own_and_public_documents_only(setup, capsys):
    root, _ = setup
    # K1 (ADR-079, owner's decision E2): a listed remote endpoint gets content only of originals that permit
    # external processing. Until then an internal file went to it unchecked; the file of this test is now
    # imported with that permission, so the test still shows what it is about: which workspace sees it.
    from open_intelligence.acquisition.imports import import_original
    from open_intelligence.cli_common import context as ctx_of
    private = import_original(ctx_of(root, "alpha"), AUTHORITY,
                              content=b"<p>Interne Kapitalertragsteuer-Recherche mit Zeugin.</p>", name="intern.html",
                              public_url="https://example.test/intern.html", allow_external=True).retrieval
    process(root, private.retrieval_id, "alpha")
    assert run(root, "Kapitalertragsteuer Zeugin", workspace="beta") == 0
    _, beta = written(root, "beta")
    assert all(p["source"]["record_id"] != "intern.html" for p in beta["passages"])
    assert run(root, "Kapitalertragsteuer Zeugin", workspace="alpha") == 0
    _, alpha = written(root, "alpha")
    assert any(p["source"]["record_id"] == "intern.html" for p in alpha["passages"])
    from open_intelligence.cli_common import context
    assert not (context(root, None).directory / "reports").exists()                    # nothing in public


def test_dry_run_contacts_no_model(setup, capsys):
    root, models = setup
    assert run(root, "Kapitalertragsteuer", "--dry-run") == 0
    out = capsys.readouterr().out
    assert "P1" in out and "No model was contacted" in out and models == []


def test_no_passages_and_no_usable_findings(setup, capsys, monkeypatch):
    root, _ = setup
    assert run(root, "Quantenchromodynamik") == 1
    class Empty(FakeModel):
        def complete(self, messages):
            return self.reply(json.dumps({"findings": []}))
    monkeypatch.setattr(report_cli, "MODEL_FACTORY", lambda config: Empty(config))
    assert run(root, "Kapitalertragsteuer") == 1 and "No usable statements" in capsys.readouterr().err
    _, record = written(root)
    assert record["findings"] == [] and not record["published"]


def test_helpers():
    assert pipeline.strip_reasoning("<think>a {b}</think>\n{\"x\": 1}") == '{"x": 1}'
    assert pipeline.locate("in  Höhe von – ca.", "Steuer in Höhe von - ca. 205") == (7, 24)
    assert pipeline.locate("fehlt", "Text") is None
    assert pipeline._numbers("28,5 Mrd. Euro, 2024 und 1.084.500 €") == {"285", "2024", "1084500"}
    assert pipeline.usable([{"evidence": {"found": True, "verified": False},
                             "semantic_support": {"status": "not_assessed"}}]) == []
    record = {"report": {"summary": [{"cites": ["F2"]}], "sections": [{"paragraphs": [{"cites": ["F1", "F2"]}]}]}}
    assert render._numbering(record) == {"F2": 1, "F1": 2}
    once = {"verified": True, "level": "original", "byte_start": 10, "byte_end": 24, "occurrences": 1}
    record = {"report": {"summary": [{"cites": ["F1", "F2", "F3"]}], "sections": []},
              "findings": [{"id": "F1", "quote": "Gleicher  Satz.", "passage": "P1", "evidence": once},
                           {"id": "F2", "quote": "Gleicher Satz.", "passage": "P2", "evidence": {**once, "byte_start": 40,
                                                                                               "byte_end": 54}},
                           {"id": "F3", "quote": "Gleicher Satz.", "passage": "P3", "evidence": once}],
              "passages": [{"pid": "P1", "sha256": "1" * 64,
                            "source": {"title": "BGH 1 StR", "provider": "caselaw", "record_id": "1"}},
                           {"pid": "P2", "sha256": "2" * 64,
                            "source": {"title": "BGH 1 StR", "provider": "caselaw", "record_id": "1"}},
                           {"pid": "P3", "sha256": "3" * 64, "source": {"title": "Anderes Dokument"}}]}
    numbers = render._numbering(record)       # F1/F2: HTML and XML of one decision - two files, two places
    assert numbers == {"F1": 1, "F2": 2, "F3": 3} and render._evidence(numbers) == [(1, "F1"), (2, "F2"), (3, "F3")]
    record["findings"][1]["passage"] = "P1"                                 # the same file and byte range: one place
    record["findings"][1]["evidence"] = once
    assert render._numbering(record) == {"F1": 1, "F2": 1, "F3": 2}
    assert render._safe_url("javascript:alert(1)") is None and render._safe_url("https://dip.bundestag.de/x")


def test_support_verdicts_without_suffix_and_in_lower_case_are_accepted(setup):
    root, _ = setup

    class Short(FakeModel):
        def complete(self, messages):
            if "You check evidence" in messages[0]["content"] and "FINDING F" in messages[1]["content"]:
                ids = re.findall(r"  (F\d+)\.1: ", messages[1]["content"])
                return self.reply(json.dumps({"verdicts": [{"id": i.lower(), "verdict": "Supported", "reason": "x"}
                                                           for i in ids]}))
            return super().complete(messages)
    report_cli.MODEL_FACTORY = lambda config: Short(config)
    try:
        assert run(root, "Kapitalertragsteuer Rückforderung") == 0
    finally:
        report_cli.MODEL_FACTORY = None
    _, record = written(root)
    checked = [f for f in record["findings"] if f["evidence"]["found"]]
    assert checked and all(f["semantic_support"]["status"] == "supported" for f in checked)


def test_gate_withholds_altered_dates_and_invented_attribution():
    finding = {"id": "F1", "quote": "Im Jahr 2024 wurden 205 Millionen Euro zurückgefordert.",
               "content": {"statement": "2024 wurden 205 Millionen Euro zurückgefordert."},
               "evidence": {"context": "Laut BMF: [[Im Jahr 2024 wurden 205 Millionen Euro zurückgefordert.]]"}}

    class Judge(FakeModel):
        def complete(self, messages):
            verdicts = [{"id": f"{i}.1", "verdict": "unsupported" if "keine" in t else "supported", "reason": "t"}
                        for i, t in re.findall(r"  ([BH]\d+)\.1: (.*)", messages[1]["content"])]
            return self.reply(json.dumps({"verdicts": verdicts}))
    raw = {"title": "x", "open_questions": [], "summary": [
        {"text": "2019 wurden 205 Millionen Euro zurückgefordert.", "cites": ["F1"]},
        {"text": "Die Ministerin ordnete die Rückforderung an.", "cites": ["F1"]},
        {"text": "2024 wurden keine 205 Millionen Euro zurückgefordert.", "cites": ["F1"]},
        {"text": "Die BaFin forderte 2024 205 Millionen Euro zurück.", "cites": ["F1"]},
        {"text": "Laut BMF wurden 2024 205 Millionen Euro zurückgefordert.", "cites": ["F1"]},
        {"text": "2024 wurden 205 Millionen Euro zurückgefordert.", "cites": ["F1"]}], "sections": []}
    report, quarantine, issues, problems = pipeline.gate("Frage", raw, [finding], Judge(), check_text=True,
                                                         usage={"requests": 0, "prompt_tokens": 0, "completion_tokens": 0})
    assert [b["text"] for b in report["summary"]] == ["Laut BMF wurden 2024 205 Millionen Euro zurückgefordert.",
                                                      "2024 wurden 205 Millionen Euro zurückgefordert."]
    assert {q["text"]: q["reasons"][0] for q in quarantine} == {
        "2019 wurden 205 Millionen Euro zurückgefordert.": "Zahlen nicht in den zitierten Belegen: 2019",
        "Die Ministerin ordnete die Rückforderung an.": "Begriffe nicht in den zitierten Stellen: Ministerin, Rückforderung",
        "2024 wurden keine 205 Millionen Euro zurückgefordert.": "Text von den zitierten Stellen nicht gestützt",
        "Die BaFin forderte 2024 205 Millionen Euro zurück.": "Begriffe nicht in den zitierten Stellen: BaFin"}
    assert report["title"] == "Recherchebericht: Frage" and not problems


def test_invented_actor_is_excluded_even_when_the_model_judges_it_supported(setup, monkeypatch):
    """The earlier real-model misattribution: a statement names an actor (here BaFin) that its
    quotation and context do not name, and a lenient model judges it supported."""
    root, _ = setup

    class Lenient(FakeModel):
        def complete(self, messages):
            system, user = messages[0]["content"], messages[1]["content"]
            if "answer a research question from source passages" in system:
                reply = json.loads(super().complete(messages).text.split("</think>")[1])
                for f in reply["findings"]:
                    if "205 Millionen" in f["quote"]:
                        f["statement"] = "Die BaFin forderte 205 Millionen Euro Kapitalertragsteuer zurück."
                return self.reply(json.dumps(reply))
            if "You check evidence" in system:
                self.calls.append(system[:40])
                self.prompts.append(user)
                ids = re.findall(r"  ([FBH]\d+\.\d+): ", user)
                return self.reply(json.dumps({"verdicts": [{"id": i, "verdict": "supported", "reason": "t"} for i in ids]}))
            return super().complete(messages)
    models = []
    monkeypatch.setattr(report_cli, "MODEL_FACTORY", lambda config: models.append(Lenient(config)) or models[-1])
    run(root, QUESTION)
    _, record = written(root)
    bafin = next(f for f in record["findings"] if "205 Millionen" in f["quote"])
    assert bafin["semantic_support"]["status"] == "supported"                           # the model was fooled
    assert bafin["term_check"]["status"] == "missing" and bafin["term_check"]["missing"] == ["BaFin"]
    assert bafin["id"] not in record["used_findings"]
    assert "BaFin" not in json.dumps(record["report"], ensure_ascii=False)
    judge = next(p for p in models[0].prompts if "COMPONENTS" in p)                     # ids listed explicitly
    assert re.search(r"exactly one verdict for each of these ids: F\d+\.1", judge)


def test_term_helpers():
    assert pipeline._terms("Die BaFin und das BMF prüften. BaFin-Abfrage zu Rückstellungen") == {
        "BaFin", "BMF", "Abfrage", "Rückstellungen"}
    text = "Erster Satz. Laut BMF wurden rund 200 Mio. Euro der Gelder zurückgefordert. Danach mehr. Ende."
    start = text.index("200 Mio")
    window = pipeline._local_context(text, start, text.index(" Danach"))
    assert window.startswith("Laut BMF") or window.startswith("Erster")
    assert pipeline._missing_terms("Die Bundesanstalt forderte 200 Mio. Euro zurück.", window) == ["Bundesanstalt"]
    assert pipeline._missing_terms("Laut BMF wurden Gelder zurückgefordert.", window) == []
    assert pipeline._terms("Es wurden 3,1 Milliarden Euro in fünf Jahren zurückgefordert.") == set()   # units
    passage = pipeline.Passage.__new__(pipeline.Passage)
    passage.source, passage.pages, passage.text = (
        {"title": "BGH, Urteil 1 StR 519/20", "provider": "neuris", "record_kind": "decision", "record_id": "K1"},
        [], "Der Angeklagte S. leistete Beihilfe.")
    evidence = pipeline._term_evidence(passage)
    assert pipeline._missing_terms("Laut BGH leistete der Angeklagte S. Beihilfe.", evidence) == []
    assert pipeline._missing_terms("Laut BaFin leistete der Angeklagte Beihilfe.", evidence) == ["BaFin"]


# -- evidence identity (review 30.10.) -------------------------------------------------------------

def _passage(pid, text, byte_range, sha="a" * 64):
    return pipeline.Passage(pid=pid, text=text, headings=[], pages=[], chunk_id=pid, sha256=sha, index_scope="public",
                            scores={}, extraction={"byte_basis": "mapped"},
                            location={"original_bytes": byte_range}, captures=[{"retrieval_id": "r"}])


def test_a_repeated_quotation_is_bound_to_the_passage_the_model_read(monkeypatch):
    """Two actors say the same sentence; the finding comes from the second passage. Its
    verified location must be the second occurrence, not the first one in the document."""
    from open_intelligence.ai.document import prepare
    from open_intelligence.ai.evidence import Verifier
    sentence = "Die Steuer wurde vollständig erstattet."
    content = (f"Ministerium A erklärt: {sentence}\nVerband B erklärt: {sentence}\n").encode()
    second = content.index(b"Verband B")
    monkeypatch.setattr(pipeline, "_verifier",
                        lambda ctx, passage, authority: Verifier(content, prepare(content, "text/plain"), "text/plain"))
    finding = {"passage": "P2", "quote": sentence, "content": {"statement": "B sagt, die Steuer sei erstattet."}}
    pipeline.verify_quotes([finding], [_passage("P2", content[second:].decode(), [second, len(content)])], None, None)
    evidence = finding["evidence"]
    assert evidence["verified"] and evidence["byte_start"] > second
    assert content[evidence["byte_start"]:evidence["byte_end"]].decode() == sentence
    # without a known location of the passage, a repeated quotation is found but has no single place
    finding = {"passage": "P2", "quote": sentence, "content": {"statement": "B sagt, die Steuer sei erstattet."}}
    pipeline.verify_quotes([finding], [_passage("P2", content[second:].decode(), None)], None, None)
    assert finding["evidence"]["found"] and not finding["evidence"]["verified"]
    assert finding["evidence"]["byte_start"] is None and "2" in finding["evidence"]["method"]


# -- footnotes: one footnote is one established place in the source (review 01.11.) -------------

SENTENCE = "Die Steuer wurde vollständig erstattet."


def _verified(monkeypatch, contents: dict, specs: list) -> dict:
    """Run check 1 (``verify_quotes``) on real ``Verifier`` instances and return a report
    record citing every finding once. ``contents``: sha -> (bytes, content type);
    ``specs``: (passage id, sha, (byte start, byte end) of the passage or None, source)."""
    from open_intelligence.ai.document import prepare
    from open_intelligence.ai.evidence import Verifier
    verifiers = {sha: Verifier(data, prepare(data, kind), kind) for sha, (data, kind) in contents.items()}
    monkeypatch.setattr(pipeline, "_verifier", lambda ctx, passage, authority: verifiers[passage.sha256])
    passages, findings = [], []
    for pid, sha, span, source in specs:
        data, _ = contents[sha]
        text = verifiers[sha].prepared.text if span is None else data[span[0]:span[1]].decode()
        passage = _passage(pid, text, list(span) if span else None, sha=sha)
        passage.source = source
        passages.append(passage)
        findings.append({"id": f"F{len(findings) + 1}", "passage": pid, "quote": SENTENCE,
                         "content": {"statement": "Die Steuer wurde erstattet."}})
    pipeline.verify_quotes(findings, passages, None, None)
    for f in findings:
        f["semantic_support"] = {"status": "supported"}
    return {"report": {"summary": [{"cites": [f["id"] for f in findings]}], "sections": []},
            "findings": findings, "passages": [{**p.__dict__} for p in passages]}


def _places(record):
    numbers = render._numbering(record)
    findings = {f["id"]: f for f in record["findings"]}
    passages = {p["pid"]: p for p in record["passages"]}
    return numbers, {n: render._place_line(fids, findings, passages) for n, fids in render._members(numbers).items()}


def test_same_wording_two_speakers_in_one_document_gets_two_footnotes(monkeypatch):
    content = f"Ministerium A erklärt: {SENTENCE}\nVerband B erklärt: {SENTENCE}\n".encode()
    second = content.index(b"Verband B")
    source = {"provider": "dip", "record_id": "1"}
    record = _verified(monkeypatch, {"a" * 64: (content, "text/plain")},
                       [("P1", "a" * 64, (0, second), source), ("P2", "a" * 64, (second, len(content)), source)])
    numbers, places = _places(record)
    assert numbers == {"F1": 1, "F2": 2}
    first, other = (f["evidence"] for f in record["findings"])
    assert first["byte_start"] < second <= other["byte_start"]
    assert places[1] == f"Fundstelle: Original-Bytes {first['byte_start']}–{first['byte_end']} (Datei SHA-256 {'a' * 16}…)"
    assert f"Original-Bytes {other['byte_start']}–{other['byte_end']}" in places[2]
    assert content[other["byte_start"]:other["byte_end"]].decode() == SENTENCE


def test_same_wording_same_established_place_gets_one_footnote(monkeypatch):
    content = f"Einleitung.\n{SENTENCE}\nSchluss.\n".encode()
    end = content.index(b"Schluss")
    record = _verified(monkeypatch, {"b" * 64: (content, "text/plain")},       # two overlapping chunks, one place
                       [("P1", "b" * 64, (0, end), {}), ("P2", "b" * 64, (12, len(content)), {})])
    numbers, places = _places(record)
    assert numbers == {"F1": 1, "F2": 1} and places[1].startswith("Fundstelle: Original-Bytes 12–")


def test_same_wording_in_different_documents_gets_two_footnotes(monkeypatch):
    one, two = f"Antwort: {SENTENCE}\n".encode(), f"Antrag: {SENTENCE}\n".encode()
    record = _verified(monkeypatch, {"c" * 64: (one, "text/plain"), "d" * 64: (two, "text/plain")},
                       [("P1", "c" * 64, (0, len(one)), {"provider": "dip", "record_id": "1"}),
                        ("P2", "d" * 64, (0, len(two)), {"provider": "dip", "record_id": "2"})])
    assert _places(record)[0] == {"F1": 1, "F2": 2}


def test_html_and_xml_of_one_source_are_shown_as_separate_places(monkeypatch):
    """Same source record, same wording, once in each file: not proof of the same passage.
    In the second case the sentence is in a different passage of the decision in each copy
    (the guiding principle in one, the reasons in the other) - merging would show the wrong
    one. Representations are therefore never merged; each footnote names its own place."""
    decision = {"provider": "caselaw", "record_id": "1-str-1"}
    for html_copy, xml_copy in (
            (f"<html><body><p>Gründe</p><p>{SENTENCE}</p></body></html>",
             f"<doc><gruende><p>{SENTENCE}</p></gruende></doc>"),
            (f"<html><body><h2>Leitsatz</h2><p>{SENTENCE}</p><h2>Gründe</h2><p>Andere Ausführungen.</p></body></html>",
             f"<doc><leitsatz><p>Kein solcher Satz.</p></leitsatz><gruende><p>{SENTENCE}</p></gruende></doc>")):
        record = _verified(monkeypatch, {"e" * 64: (html_copy.encode(), "text/html"),
                                         "f" * 64: (xml_copy.encode(), "application/xml")},
                           [("P1", "e" * 64, None, decision), ("P2", "f" * 64, None, decision)])
        assert [f["evidence"]["occurrences"] for f in record["findings"]] == [1, 1]
        assert all(f["evidence"]["verified"] for f in record["findings"])
        numbers, places = _places(record)
        assert numbers == {"F1": 1, "F2": 2}
        assert "e" * 16 in places[1] and "f" * 16 not in places[1] and "f" * 16 in places[2]


def test_html_and_xml_of_one_source_with_places_not_provably_equivalent_keep_separate_footnotes(monkeypatch):
    decision = {"provider": "caselaw", "record_id": "1-str-1"}
    html_copy = f"<html><body><p>{SENTENCE}</p></body></html>".encode()
    xml_copy = f"<doc><p>Leitsatz: {SENTENCE}</p><p>Gründe: {SENTENCE}</p></doc>".encode()   # twice in this copy
    second = xml_copy.index(b"<p>Gr")
    record = _verified(monkeypatch, {"e" * 64: (html_copy, "text/html"), "f" * 64: (xml_copy, "application/xml")},
                       [("P1", "e" * 64, None, decision), ("P2", "f" * 64, (second, len(xml_copy)), decision)])
    assert record["findings"][1]["evidence"]["verified"] and record["findings"][1]["evidence"]["occurrences"] == 2
    assert _places(record)[0] == {"F1": 1, "F2": 2}
    # not checkable: one copy only found in an extraction (no original bytes) - never merged with the other
    record["findings"][1]["evidence"] = {"found": True, "verified": False, "level": "extraction",
                                         "occurrences_in_passage": 1, "text_start": 0, "text_end": len(SENTENCE)}
    assert _places(record)[0] == {"F1": 1, "F2": 2}


def test_extracted_text_without_a_single_place_claims_no_position():
    text = f"{SENTENCE} Später heißt es erneut: {SENTENCE}"
    passages = []
    for pid in ("P1", "P2"):
        passage = _passage(pid, text, None, sha="9" * 64)
        passage.extraction = {"byte_basis": "none", "engine": "deterministic-json", "format": "json"}
        passages.append(passage)
    findings = [{"id": "F1", "passage": "P1", "quote": SENTENCE, "content": {"statement": "Die Steuer wurde erstattet."}},
                {"id": "F2", "passage": "P2", "quote": SENTENCE, "content": {"statement": "Die Steuer wurde erstattet."}}]
    pipeline.verify_quotes(findings, passages, None, None)
    for f in findings:
        e = f["evidence"]
        assert e["found"] and not e["verified"] and e["level"] == "extraction"
        assert e["occurrences_in_passage"] == 2 and e["byte_start"] is None and "no single position" in e["method"]
    record = {"report": {"summary": [{"cites": ["F1", "F2"]}], "sections": []}, "findings": findings,
              "passages": [{**p.__dict__} for p in passages]}
    numbers, places = _places(record)
    assert numbers == {"F1": 1, "F2": 2}
    assert all(line.startswith("Fundstelle: nicht eindeutig bestimmbar") for line in places.values())
    # the same text found once in an extracted passage: its position in that passage is named, not an original one
    findings[0]["evidence"].update(occurrences_in_passage=1)
    line = _places(record)[1][1]
    assert "im extrahierten Abschnitt" in line and "nicht gegen die Original-Bytes geprüft" in line


def test_rendering_names_the_place_and_leaves_the_record_unchanged(setup, capsys):
    import copy
    root, _ = setup
    assert run(root, QUESTION) == 0, capsys.readouterr().err
    folder, record = written(root)
    before = copy.deepcopy(record)
    md, page = render.markdown(record), render.to_html(record)
    assert record == before                                            # byte ranges and positions untouched
    money = next(f for f in record["findings"] if "205 Millionen" in f["quote"])
    place = f"Original-Bytes {money['evidence']['byte_start']}–{money['evidence']['byte_end']}"
    assert place in md and place in page and place in (folder / "report.md").read_text()


def test_original_quotation_twice_in_the_read_passage_claims_no_position(monkeypatch):
    content = f"Ministerium A erklärt: {SENTENCE}\nVerband B erklärt: {SENTENCE}\n".encode()
    record = _verified(monkeypatch, {"a" * 64: (content, "text/plain")},          # one passage holds both speakers
                       [("P1", "a" * 64, (0, len(content)), {"provider": "dip", "record_id": "1"})])
    e = record["findings"][0]["evidence"]
    assert (e["status"], e["level"], e["found"], e["verified"], e["byte_start"]) == \
        ("found_no_single_location", "passage", True, False, None)
    assert e["occurrences_in_passage"] == 2 and "2 times in the passage" in e["method"]
    numbers, places = _places(record)
    assert places[1].startswith("Fundstelle: nicht eindeutig bestimmbar")
    assert render.QUOTE_LABELS[e["status"]] != render.QUOTE_LABELS["not_found"]


def test_every_quotation_status_is_shown_the_same_way_in_markdown_html_and_json(setup, capsys, tmp_path):
    import html as html_lib
    root, _ = setup
    assert run(root, QUESTION) == 0, capsys.readouterr().err
    _, record = written(root)
    statuses = {"exact_in_original": dict(found=True, verified=True, level="original"),
                "found_in_extracted_text": dict(found=True, verified=True, level="original"),
                "found_in_document_extraction": dict(found=True, verified=False, level="extraction"),
                "found_no_single_location": dict(found=True, verified=False, level="passage", byte_start=None,
                                                 byte_end=None, method="found 2 times in the passage the model read"),
                "not_found": dict(found=False, verified=False, level=None)}
    findings = [f for f in record["findings"] if f["evidence"]["found"]][:len(statuses)]
    while len(findings) < len(statuses):
        findings.append(json.loads(json.dumps(findings[-1])) | {"id": f"F{900 + len(findings)}"})
    for f, (status, fields) in zip(findings, statuses.items()):
        f["evidence"].update(status=status, **fields)
    record["findings"] = [f for f in record["findings"] if f["id"] not in {x["id"] for x in findings}] + findings
    record["report"]["summary"] = [{"text": "Alle Status.", "cites": [f["id"] for f in findings]}]
    md, page = render.markdown(record), render.to_html(record)
    for status in statuses:
        label = render.QUOTE_LABELS[status]
        assert label in md and html_lib.escape(label) in page, status
    unlocated = next(f for f in findings if f["evidence"]["status"] == "found_no_single_location")
    assert "ohne eindeutige Stelle: 1" in md and "ohne eindeutige Stelle: 1" in page
    assert "Fundstelle: nicht eindeutig bestimmbar – found 2 times" in md
    assert not unlocated["evidence"]["verified"] and unlocated["evidence"]["found"]


def test_a_report_whose_original_is_deleted_while_it_is_written_is_not_stored(setup, monkeypatch, capsys):
    """#163/#166: the pipeline checks under the shared deletion lock that every original it used is still
    stored before it writes; a deletion that ran after the model answered keeps the report from being stored."""
    from open_intelligence.acquisition.deletion import delete_original
    from open_intelligence.cli_common import context
    from open_intelligence.data.original_store import OperatorAuthority
    root, _ = setup
    everything = OperatorAuthority("tester", "open-source-research", frozenset({
        Operation.READ, Operation.PROCESS, Operation.PERSIST, Operation.DELETE}), "test")
    used = [r for r in context(root, None).originals().list(authority=everything) if r.record_id == "antwort.html"]
    real = report_cli._reports_dir

    def delete_then_place(ctx):  # runs after the model answered, right before the report is written
        delete_original(context(root, None), everything, used[0].retrieval_id, actor="tester")
        return real(ctx)
    monkeypatch.setattr(report_cli, "_reports_dir", delete_then_place)
    assert run(root, QUESTION) == FAILED
    assert "nothing was written" in capsys.readouterr().err
    directory = context(root, None).directory / "reports"
    assert not directory.exists() or list(directory.iterdir()) == []


def test_a_stored_report_goes_when_its_original_is_deleted(setup):
    from open_intelligence.acquisition.deletion import delete_original
    from open_intelligence.cli_common import context
    from open_intelligence.data.original_store import OperatorAuthority
    root, _ = setup
    everything = OperatorAuthority("tester", "open-source-research", frozenset({
        Operation.READ, Operation.PROCESS, Operation.PERSIST, Operation.DELETE}), "test")
    assert run(root, QUESTION) == 0
    folder, record = written(root)
    used = {p["sha256"] for p in record["passages"]}
    original = next(r for r in context(root, None).originals().list(authority=everything) if r.sha256 in used)
    done = delete_original(context(root, None), everything, original.retrieval_id, actor="tester")
    assert done.complete and done.scopes[0].reports == [folder.name] and not folder.exists()
