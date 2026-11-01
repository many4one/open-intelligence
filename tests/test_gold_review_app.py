"""The page "Gold-Standard prüfen" in Streamlit's app test (only where Streamlit is
installed: workflow gold-review.yml). The repository is a copy with a local bare
repository as "origin", so that "In GitHub sichern" never reaches GitHub."""

import html
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from gold_fixture import reviewed_copy  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "src/open_intelligence/review/app.py"


def git(path, *args):
    return subprocess.run(["git", "-C", str(path), *args], check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path, monkeypatch):
    pytest.importorskip("streamlit")
    work, bare = tmp_path / "repo", tmp_path / "origin.git"
    reviewed_copy(tmp_path, "repo")                                   # the state the owner reviewed
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(bare)], check=True)
    subprocess.run(["git", "init", "-q", "-b", "feat/gold-review-codespaces", str(work)], check=True)
    for key, value in (("user.name", "Owner"), ("user.email", "owner@example.test")):
        git(work, "config", key, value)
    git(work, "add", "eval", "scripts")
    git(work, "commit", "-q", "-m", "gold")
    git(work, "remote", "add", "origin", str(bare))
    git(work, "push", "-q", "origin", "feat/gold-review-codespaces")
    monkeypatch.setenv("OI_REVIEW_STORE", "")
    monkeypatch.setenv("OI_REVIEW_GOLD", str(work / "eval/gold/v1"))
    monkeypatch.setenv("OI_GOLD_DECISIONS", str(work / "eval/gold-review/decisions.jsonl"))
    monkeypatch.setenv("OI_GOLD_REVIEW_BRANCH", "gold-review/owner")
    monkeypatch.setenv("OI_REVIEW_DIR", str(tmp_path / "review"))
    return work, bare


def start():
    from streamlit.testing.v1 import AppTest
    app = AppTest.from_file(str(APP), default_timeout=60).run()
    assert not app.exception, app.exception
    return app


def by_label(elements, label):
    return next(e for e in elements if e.label == label)


def jump(app, span_id):
    by_label(app.text_input, "Gehe zu").input(span_id).run()
    assert not app.exception, app.exception
    return app


def test_the_page_shows_progress_without_counting_owner_lines_as_confirmed(repo):
    app = start()
    assert any(t.value == "Gold-Standard prüfen" for t in app.title)
    metrics = {m.label: m.value for m in app.metric}
    assert metrics["Gesamt"] == "102" and metrics["Offen"] == "102" and metrics["Bestätigt (Entwurf)"] == "0"
    assert any("40 Zeilen zu 38 Stellen" in c.value and "keine bestätigten Belege" in c.value for c in app.caption)
    assert any("Noch keine Entscheidungen" in m.value for m in app.markdown)
    assert any("PDF-Prüfergebnisse nicht geladen" in w.value for w in app.warning)


def test_a_decision_is_saved_and_shown_again_after_a_restart(repo):
    work, _ = repo
    app = jump(start(), "G66")
    assert any("Sektor Öffentlich-rechtlich" in c.value for c in app.code)
    by_label(app.radio, "Status").set_value("confirmed")
    by_label(app.radio, "Relevanz für die Frage").set_value(2)
    by_label(app.text_area, "Kommentar (optional)").input("Kopfzeile beider Tabellen")
    by_label(app.button, "Entscheidung speichern").click().run()
    assert not app.exception and any("nur im Codespace" in s.value for s in app.success)
    lines = (work / "eval/gold-review/decisions.jsonl").read_text().splitlines()
    assert [json.loads(x)["field"] for x in lines] == ["status", "relevance", "comment"]
    again = jump(start(), "G66")                                        # a new session: restart of the page
    assert by_label(again.radio, "Status").value == "confirmed" and by_label(again.radio, "Relevanz für die Frage").value == 2
    assert again.dataframe and any("Nur im Codespace gespeichert" in m.value for m in again.markdown)
    assert {m.label: m.value for m in again.metric}["Bestätigt (Entwurf)"] == "1"


def test_changing_a_final_owner_decision_needs_the_checkbox(repo):
    app = jump(start(), "G2")
    assert by_label(app.radio, "Relevanz für die Frage").value == 2                   # prefilled from the owner's decision
    assert any("verbindlichen Entscheidung in adjudications.jsonl" in c.value for c in app.caption)
    by_label(app.radio, "Relevanz für die Frage").set_value(1)
    by_label(app.button, "Entscheidung speichern").click().run()
    assert any("verbindlichen Owner-Entscheidung" in e.value for e in app.error)
    by_label(app.radio, "Relevanz für die Frage").set_value(1)
    next(c for c in app.checkbox if c.label.startswith("Ich ändere bewusst")).check()
    by_label(app.button, "Entscheidung speichern").click().run()
    assert any(s.value.startswith("Gespeichert: relevance") for s in app.success)


def test_backup_to_the_review_branch_only_after_the_remote_shows_it(repo):
    work, bare = repo
    app = jump(start(), "G5")
    by_label(app.radio, "Status").set_value("rejected")
    by_label(app.button, "Entscheidung speichern").click().run()
    by_label(app.button, "In GitHub sichern").click().run()
    assert not app.exception and any(s.value.startswith("In GitHub gesichert: Commit") for s in app.success)
    assert "rejected" in git(bare, "show", "gold-review/owner:eval/gold-review/decisions.jsonl")
    assert git(work, "branch", "--show-current") == "feat/gold-review-codespaces"
    assert any("In GitHub gesichert" in m.value for m in start().markdown)


def test_corrected_wording_and_table_cells_are_shown(repo):
    app = jump(start(), "G53")
    assert any("Ursprünglicher Wortlaut" in c.value for c in app.caption)
    app = jump(app, "G85")
    assert any(t for t in app.table)                                     # table id, caption, row and value


def test_changed_gold_files_make_the_page_read_only(repo):
    work, _ = repo
    path = work / "eval/gold/v1/candidates.jsonl"
    path.write_text(path.read_text(encoding="utf-8").replace("Cum", "Kum", 1), encoding="utf-8")
    app = start()
    assert any("nur Ansicht" in e.value for e in app.error)
    assert by_label(app.button, "Entscheidung speichern").disabled


def test_writing_needs_the_pages_own_origin(repo, monkeypatch):
    from open_intelligence.review import gold_page

    class Context:
        headers = {"Origin": "https://evil.example"}
    monkeypatch.setattr(gold_page.st, "context", Context())
    monkeypatch.setenv("OI_REVIEW_ALLOWED_ORIGINS", "http://127.0.0.1:8501,https://owner-8501.app.github.dev")
    allowed, message = gold_page.write_allowed()
    assert not allowed and "fremder Herkunft (https://evil.example)" in message
    Context.headers = {"Origin": "https://owner-8501.app.github.dev"}
    assert gold_page.write_allowed() == (True, "Herkunft https://owner-8501.app.github.dev ist konfiguriert")
    Context.headers = {}                                                 # no browser: nothing to check
    assert gold_page.write_allowed() == (True, "keine Origin-Angabe (kein Browser)")


def test_the_codespaces_forwarding_origin_may_write_and_a_blocked_origin_is_not_called_a_gold_error(repo, monkeypatch):
    from open_intelligence.review import gold_page

    class Context:
        headers = {"Origin": "https://localhost:8501", "X-Forwarded-Host": "owner-8501.app.github.dev"}
    monkeypatch.setattr(gold_page.st, "context", Context())
    monkeypatch.setenv("OI_REVIEW_ALLOWED_ORIGINS", "http://127.0.0.1:8501,https://owner-8501.app.github.dev")
    monkeypatch.setenv("OI_REVIEW_PROXY_ORIGINS", "https://localhost:8501")
    monkeypatch.setenv("OI_REVIEW_FORWARDED_HOST", "owner-8501.app.github.dev")
    app = jump(start(), "G5")
    assert not app.error and not by_label(app.button, "Entscheidung speichern").disabled
    by_label(app.radio, "Status").set_value("confirmed")
    by_label(app.button, "Entscheidung speichern").click().run()
    assert any(s.value.startswith("Gespeichert: status") for s in app.success)
    Context.headers = {"Origin": "https://evil.example"}
    app = start()
    errors = [e.value for e in app.error]
    assert any("fremder Herkunft (https://evil.example)" in e for e in errors)
    assert not any("Gold-Dateien sind ungültig" in e for e in errors)          # the gold files are fine
    assert by_label(app.button, "Entscheidung speichern").disabled


def test_relevance_and_status_are_written_out_and_explained(repo):
    app = jump(start(), "G1")
    relevance = by_label(app.radio, "Relevanz für die Frage")
    assert relevance.options == ["— noch nicht entschieden —", "2 – beantwortet die Frage direkt",
                                 "1 – relevant, aber nur mit Kontext oder teilweise",
                                 "0 – nicht relevant oder falsch zugeordnet"]
    assert by_label(app.radio, "Status").options == ["— noch nicht entschieden —", "Bestätigen", "Ablehnen",
                                                     "Zur Nachprüfung"]


def test_page_breaks_and_page_edges_are_drawn_without_changing_the_text(repo):
    from open_intelligence.review import gold_page
    m = {"offset": 100, "start": 110, "end": 120, "before": "0123456789", "match": "ABCDEFGHIJ", "after": "klmnopqrst"}
    marks = [{"kind": "edge", "start": 115, "end": 125, "page": 1, "edge": "bottom", "identified": False, "text": "x"},
             {"kind": "break", "position": 125, "after_page": 1}]
    out = gold_page.context_html(m, marks)
    assert "Seitenwechsel im PDF: Ende Seite 1 · Beginn Seite 2" in out
    assert "Seitenfuß S. 1, nicht als Seitenartefakt nachgewiesen" in out and out.count("<mark>") == 2
    shown = re.sub(r"<div style='border-top[^>]*>.*?</div>|<sup[^>]*>.*?</sup>|<[^>]+>", "", out)
    assert html.unescape(shown) == "0123456789ABCDEFGHIJklmnopqrst"           # the DIP text itself, unchanged
    assert gold_page.context_html(m, []) == ("<div style='white-space:pre-wrap'>0123456789<mark>ABCDEFGHIJ</mark>"
                                             "klmnopqrst</div>")
    assert gold_page.match_label({"match_class": "MATCH_WITH_PAGE_ARTIFACTS"}).endswith("(MATCH_WITH_PAGE_ARTIFACTS)")
    assert gold_page.match_label({"status": "verified"}) == "nicht vorhanden (Prüfergebnis vor dem 30.10.)"


def test_a_decision_on_a_changed_span_is_shown_as_to_be_reviewed_again(repo):
    work, _ = repo
    app = jump(start(), "G5")
    by_label(app.radio, "Status").set_value("confirmed")
    by_label(app.button, "Entscheidung speichern").click().run()
    directory = work / "eval/gold/v1"
    lines = (directory / "candidates.jsonl").read_text(encoding="utf-8").splitlines()
    for n, line in enumerate(lines):
        record = json.loads(line)
        if record["span_id"] == "G5":
            record["quote"] += " (geändert)"
            lines[n] = json.dumps(record, ensure_ascii=False)
    (directory / "candidates.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    from open_intelligence.review import gold as g
    ev = g.evaluator(work)
    (directory / "MANIFEST.sha256").write_text("".join(f"{h}  {n}\n" for n, h in ev.manifest(directory).items()))
    again = jump(start(), "G5")
    metrics = {m.label: m.value for m in again.metric}
    assert metrics["Erneut prüfen"] == "1" and metrics["Bestätigt (Entwurf)"] == "0"
    assert any("erneut prüfen" in w.value for w in again.warning)
    by_label(again.radio, "Status").set_value("confirmed")                   # the same value, confirmed again
    by_label(again.button, "Entscheidung speichern").click().run()
    assert any(s.value.startswith("Gespeichert: status") for s in again.success)
    assert {m.label: m.value for m in start().metric}["Erneut prüfen"] == "0"


def test_a_conflicting_pdf_location_is_labelled_and_names_every_page(repo):
    from open_intelligence.review import gold_page
    v = {"verification": {"status": "verified", "level": "L1", "localization": "conflicting",
                          "candidate_pages": [[1], [2]]}, "pdf_ambiguous": False, "pages_verified": None}
    assert gold_page.location_label(v) == "WIDERSPRÜCHLICH: Lesarten nennen die Seiten [[1], [2]] – keine Fundstelle gewählt"
    assert gold_page.wording_label(v["verification"]).startswith("vorhanden (L1)")       # wording kept separately
