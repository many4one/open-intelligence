"""Report pipeline with a deterministic fake model: quotation, support and citation checks,
authorization and trust boundary, scope isolation, safe rendering."""

import json
from pathlib import Path
import re
import sys

import pytest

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
    judges weather statements unsupported, and writes a report with deliberate defects."""

    def __init__(self, config=None):
        self.config, self.calls = config, []

    def reply(self, text):
        return type("Reply", (), {"text": text, "prompt_tokens": 100, "completion_tokens": 50,
                                  "reported_model": "fake", "finish_reason": "stop"})()

    def complete(self, messages):
        system, user = messages[0]["content"], messages[1]["content"]
        self.calls.append(system[:40])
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
            for fid, statement in re.findall(r"  (F\d+)\.1: (.*)", user):
                verdicts.append({"id": f"{fid}.1", "verdict": "unsupported" if "Wetter" in statement else "supported",
                                 "reason": "test"})
            return self.reply(json.dumps({"verdicts": verdicts}))
        ids = re.findall(r"^(F\d+) \[", user, re.M)
        money = next(fid for fid, line in re.findall(r"^(F\d+) (\[.*)$", user, re.M) if "205" in line)
        return self.reply(json.dumps({
            "title": "Ergebnisse <b>Test</b>",
            "summary": [{"text": "Es wurden 205 Millionen Euro zurückgefordert.", "cites": [money]}],
            "sections": [{"heading": "Befunde", "paragraphs": [
                {"text": "Alle Belege zusammen.", "cites": ids},
                {"text": "Ohne Beleg.", "cites": []},
                {"text": "Es waren 999 Fälle.", "cites": [ids[0], "F99"]}]}],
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


def test_report_checks_quotes_support_citations_and_numbers(setup, capsys):
    root, models = setup
    code = run(root, "Rückforderung Kapitalertragsteuer Fälle Wetter Lobbying stablecoin")
    assert code == 0, capsys.readouterr().err
    folder, record = written(root)
    assert {p.name for p in folder.iterdir()} == {"report.md", "report.html", "report.json"}
    assert oct(folder.stat().st_mode & 0o777) == "0o700" and oct((folder / "report.json").stat().st_mode & 0o777) == "0o600"
    by_quote = {f["quote"]: f for f in record["findings"]}
    html_finding = next(f for f in record["findings"] if "205 Millionen" in f["quote"])
    assert html_finding["evidence"]["status"] == "exact_in_original" and html_finding["evidence"]["level"] == "original"
    assert html_finding["evidence"]["byte_start"] is not None
    json_finding = next(f for f in record["findings"] if "registrant" in f["quote"] or "Lobbying" in f["quote"])
    assert json_finding["evidence"]["status"] == "found_in_document_extraction"
    assert by_quote["Dieser Satz steht nirgends."]["evidence"]["status"] == "not_found"
    assert not any(f["passage"] == "P99" for f in record["findings"])                  # off-batch finding dropped
    weather = next(f for f in record["findings"] if "Wetter" in f["quote"])
    assert weather["semantic_support"]["status"] == "unsupported"
    cited = {c for b in record["report"]["summary"] for c in b["cites"]} | {
        c for s in record["report"]["sections"] for p in s["paragraphs"] for c in p["cites"]}
    usable = {f["id"] for f in pipeline.usable(record["findings"])}
    assert cited <= usable and weather["id"] not in cited and by_quote["Dieser Satz steht nirgends."]["id"] not in cited
    flags = [p["flags"] for p in record["report"]["sections"][0]["paragraphs"]]
    assert flags[1] == ["uncited"] and "numbers_not_in_cited_findings" in flags[2]
    assert record["report"]["summary"][0]["flags"] == []                               # 205 is in the cited quote
    assert any("F99" in i for i in record["issues"]) and any("999" in i for i in record["issues"])
    assert all(f["corroboration"]["status"] == "not_assessed" for f in record["findings"])
    assert record["model"]["endpoint_trusted"] and not record["disclosure"]["external_transmission"]
    assert record["usage"]["requests"] == len(models[0].calls) and "api_key" not in json.dumps(record["model"])


def test_rendering_escapes_source_text_and_shows_checks(setup):
    root, _ = setup
    run(root, "Lobbying stablecoin Rückforderung Kapitalertragsteuer")
    folder, record = written(root)
    page = (folder / "report.html").read_text()
    assert "<img src=x" not in page and "<b>Test</b>" not in page and "&lt;b&gt;Test&lt;/b&gt;" in page
    assert "Zitat wörtlich im Original" in page and "unabhängige Bestätigung nicht geprüft" in page
    assert "ohne gültigen Beleg" in page and "http" not in re.sub(r'href="https?://[^"]*"', "", page).split("<style>")[0]
    markdown = (folder / "report.md").read_text()
    assert markdown.startswith("# Ergebnisse") and "## Belege" in markdown and "[1]" in markdown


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
    private = store(root, "alpha", b"<p>Interne Kapitalertragsteuer-Recherche mit Zeugin.</p>", name="intern.html")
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
    assert run(root, "Kapitalertragsteuer") == 1 and "No usable findings" in capsys.readouterr().err


def test_helpers():
    assert pipeline.strip_reasoning("<think>a {b}</think>\n{\"x\": 1}") == '{"x": 1}'
    assert pipeline.locate("in  Höhe von – ca.", "Steuer in Höhe von - ca. 205") == (7, 24)
    assert pipeline.locate("fehlt", "Text") is None
    assert pipeline._numbers("28,5 Mrd. Euro, 2024 und 1.084.500 €") == {"285", "2024", "1084500"}
    record = {"report": {"summary": [{"cites": ["F2"]}], "sections": [{"paragraphs": [{"cites": ["F1", "F2"]}]}]}}
    assert render._numbering(record) == {"F2": 1, "F1": 2}
    assert render._safe_url("javascript:alert(1)") is None and render._safe_url("https://dip.bundestag.de/x")


def test_support_verdicts_without_component_suffix_are_accepted(setup):
    root, _ = setup

    class Short(FakeModel):
        def complete(self, messages):
            if "You check evidence" in messages[0]["content"]:
                ids = re.findall(r"  (F\d+)\.1: ", messages[1]["content"])
                return self.reply(json.dumps({"verdicts": [{"id": i, "verdict": "Supported", "reason": "x"}
                                                           for i in ids]}))
            return super().complete(messages)
    report_cli.MODEL_FACTORY = lambda config: Short(config)
    try:
        assert run(root, "Kapitalertragsteuer Rückforderung") == 0
    finally:
        report_cli.MODEL_FACTORY = None
    _, record = written(root)
    checked = [f for f in record["findings"] if f["evidence"]["verified"]]
    assert checked and all(f["semantic_support"]["status"] == "supported" for f in checked)


def test_missing_support_verdicts_are_reported(setup, monkeypatch):
    root, _ = setup

    class Silent(FakeModel):
        def complete(self, messages):
            if "You check evidence" in messages[0]["content"]:
                return self.reply(json.dumps({"verdicts": []}))
            return super().complete(messages)
    monkeypatch.setattr(report_cli, "MODEL_FACTORY", lambda config: Silent(config))
    assert run(root, "Kapitalertragsteuer Rückforderung") == 3                       # report written, partial
    _, record = written(root)
    assert any("no valid verdict" in p for p in record["problems"])
