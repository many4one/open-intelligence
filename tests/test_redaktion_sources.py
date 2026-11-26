"""C1.1: importing documents in the Redaktion (page „Quellen“) through the same import core as the command line,
the text version and search index as a background job, and releasing a hidden claim's text."""

import json
from pathlib import Path
import shutil
import tempfile
import time

import pytest

from open_intelligence.acquisition import cli as acquisition_cli, common as acq_common
from open_intelligence.cases.store import CaseStore
from open_intelligence.cli_common import context
from open_intelligence.core.foundation import Operation
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.knowledge.store import KnowledgeStore
from open_intelligence.redaktion import app as redaktion_app
from test_knowledge import AUTHORITY, QUOTE, STATEMENT
from test_redaktion import client, csrf, data, root  # noqa: F401 - fixtures
from test_redaktion import BASE

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "documents"
PDF = FIXTURES / "sample-report.pdf"


def upload(c, page, name, content, **fields):
    return c.post("/quellen", data={"csrf": csrf(page), **fields}, files={"datei": (name, content)},
                  headers={"Origin": BASE})


def finish(c, response, wait=20.0):
    """Follow the import job to its end, as the self-refreshing page does; returns the document page."""
    assert response.status_code == 303 and "/quellen/auftrag/" in response.headers["location"], response.text
    location = response.headers["location"]
    deadline = time.monotonic() + wait
    while True:
        page = c.get(location)
        if page.status_code == 303:
            return c.get(page.headers["location"]), page.headers["location"]
        assert 'http-equiv="refresh"' in page.text and time.monotonic() < deadline, page.text
        time.sleep(0.05)


def stored(root, workspace="fall"):
    return context(root, workspace).originals().list(authority=AUTHORITY)


def test_a_document_is_imported_with_its_description_and_gets_text_and_index(root, data):
    c = client(root)
    page = c.get("/quellen").text
    assert 'enctype="multipart/form-data"' in page
    response = upload(c, page, "gutachten.txt", ("Gutachten. " + STATEMENT).encode(), titel="Gutachten zur Reform",
                      verfasser="Institut X", datum="2026-11-20", fall="altersvorsorge")
    shown, location = finish(c, response)
    assert "Aufgenommen" in location and "Textfassung bereit" in shown.text
    assert "Gutachten zur Reform" in shown.text and "Institut X" in shown.text and "2026-11-20" in shown.text
    assert "internes Dokument" in shown.text and "nicht erlaubt" in shown.text  # internal, no external AI
    assert "Textfassung T" in shown.text and "Abschnitte im Suchindex" in shown.text
    [r] = [r for r in stored(root) if r.record_id == "gutachten.txt"]
    assert r.metadata["title"] == "Gutachten zur Reform" and r.content_type == "text/plain"
    assert Operation.EXTERNAL_PROCESS not in r.restrictions.allowed_operations
    # it is a confirmed document of the case: a quote from it is verified in the existing claim form
    member = [m for m in CaseStore(context(root, "fall")).members("altersvorsorge") if m.sha256 == r.sha256]
    assert member and member[0].status == "confirmed" and member[0].label == "Gutachten zur Reform"
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    claim = knowledge.add_claim("Das Gutachten nennt einen Kostendeckel.", kind="quellenaussage",
                                rendering="sinngemaess", actor="jutta", case="altersvorsorge")
    assert knowledge.add_quote(claim, sha256=r.sha256, quote=QUOTE, actor="jutta")["status"] == "verified"
    listing = c.get("/quellen").text
    assert "Gutachten zur Reform" in listing and "/textfassung/" in listing


@pytest.mark.skipif(not shutil.which("pdftotext"), reason="pdftotext (Poppler) is not installed")
def test_a_pdf_gets_a_text_version_with_its_pages(root, data):
    c = client(root)
    shown, _ = finish(c, upload(c, c.get("/quellen").text, "bericht.pdf", PDF.read_bytes(), titel="Bericht"))
    [r] = [r for r in stored(root) if r.record_id == "bericht.pdf"]
    assert r.content_type == "application/pdf"
    [version] = KnowledgeStore(context(root, "fall"), AUTHORITY).text_versions_of(r.sha256)
    assert version["tool"] == "pdftotext" and version["pages"]
    assert f"/textfassung/{version['id']}" in shown.text


def test_the_type_is_decided_from_the_content_and_unquotable_kinds_are_refused(root, data):
    c = client(root)
    page = c.get("/quellen").text
    finish(c, upload(c, page, "tarnung.pdf", STATEMENT.encode()))  # a text file named .pdf
    [r] = [r for r in stored(root) if r.record_id == "tarnung.pdf"]
    assert r.content_type == "text/plain"
    before = len(stored(root))
    for name, content in (("bericht.docx", (FIXTURES / "sample-report.docx").read_bytes()),
                          ("daten.json", json.dumps({"text": STATEMENT}).encode()),
                          ("bild.txt", b"\x89PNG\r\n\x1a\n\x00\x00binary")):
        refused = upload(c, page, name, content)
        assert refused.status_code == 400 and "Diese Art von Datei wird hier nicht aufgenommen" in refused.text, name
    assert len(stored(root)) == before  # nothing was stored


def test_external_ai_follows_the_import_core(root, data, monkeypatch):
    c = client(root)
    page = c.get("/quellen").text
    address = "https://ec.europa.eu/info/law/consultation.pdf"
    finish(c, upload(c, page, "a.txt", b"Ein offentliches Papier, erste Fassung.", adresse=address))
    finish(c, upload(c, page, "b.txt", b"Ein offentliches Papier, zweite Fassung.", adresse=address, extern="ja"))
    by_name = {r.record_id: r for r in stored(root)}
    assert Operation.EXTERNAL_PROCESS not in by_name["a.txt"].restrictions.allowed_operations  # an address alone
    assert Operation.EXTERNAL_PROCESS in by_name["b.txt"].restrictions.allowed_operations
    monkeypatch.setitem(acq_common.SITE_CHECKS, "verbot.example", acq_common.TermsCheck(
        "Nutzungsbedingungen verbot.example", "2026-11-26", "Vorbehalt", prohibition="„Keine KI.“"))
    refused = upload(c, page, "c.txt", b"Text von einer Seite mit Verbot.", adresse="https://verbot.example/c",
                     extern="ja")
    assert refused.status_code == 400 and "verbietet die Verarbeitung durch KI" in refused.text
    assert "c.txt" not in {r.record_id for r in stored(root)}


def test_a_strict_workspace_refuses_external_ai_and_the_public_area_refuses_imports(root, data):
    WorkspaceRegistry(root).create("streng", actor="jutta", purpose="test", protection="keine_externe_ki")
    strict = client(root, workspace="streng")
    page = strict.get("/quellen").text
    assert "In diesem Bereich nicht möglich" in page
    refused = upload(strict, page, "x.txt", b"Interner Vermerk ohne Freigabe.", extern="ja")
    assert refused.status_code == 400 and "schließt externe KI aus" in refused.text
    public = client(root, workspace=None)
    page = public.get("/quellen").text
    assert "nur in einen Arbeitsbereich" in page and "<form" not in page.split("<main")[-1].split("</main>")[0]
    refused = upload(public, public.get("/artikel").text, "y.txt", b"Ein Text fur den offentlichen Bereich.")
    assert refused.status_code == 400 and "nie in den öffentlichen Bereich" in refused.text


def test_an_oversized_upload_is_refused_before_it_is_read(root, data, monkeypatch):
    c = client(root)
    page = c.get("/quellen").text
    monkeypatch.setattr(redaktion_app, "MAX_BODY_BYTES", 4096)
    refused = upload(c, page, "gross.txt", b"x" * 10_000)
    assert refused.status_code == 413
    assert "gross.txt" not in {r.record_id for r in stored(root)}


def test_an_upload_never_lands_in_a_temporary_file_outside_the_workspace(root, data, monkeypatch, tmp_path):
    spool = tmp_path / "systemtemp"
    spool.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(spool))
    c = client(root)
    finish(c, upload(c, c.get("/quellen").text, "gross.txt", (STATEMENT + "\n").encode() * 30_000))  # ~4 MB
    assert list(spool.iterdir()) == []


def test_the_upload_needs_the_session_and_its_form_token(root, data):
    c = client(root)
    refused = c.post("/quellen", data={"csrf": "falsch"}, files={"datei": ("a.txt", b"Text")}, headers={"Origin": BASE})
    assert refused.status_code == 403
    assert client(root, login=False).get("/quellen").status_code == 403


def test_the_command_line_takes_the_same_description(root, tmp_path, capsys):
    file = tmp_path / "studie.txt"
    file.write_text(STATEMENT)
    assert acquisition_cli.main(["originals", "import", str(file), "--title", "Studie", "--author", "Verband",
                                 "--date", "2026-11", "--workspace", "fall", "--json", "--actor", "jutta",
                                 "--store", str(root)]) == 0
    metadata = json.loads(capsys.readouterr().out)["metadata"]
    assert (metadata["title"], metadata["author"], metadata["date"]) == ("Studie", "Verband", "2026-11")
    assert acquisition_cli.main(["originals", "import", str(file), "--date", "20. Nov.", "--workspace", "fall",
                                 "--actor", "jutta", "--store", str(root)]) != 0


def test_a_hidden_claims_text_is_released_in_the_redaktion_with_a_reason(root, data):
    c = client(root)
    context(root, "fall").originals().delete(data["statement"].retrieval_id, authority=AUTHORITY)
    page = c.get(f"/aussage/{data['claim']}").text
    assert "Text freigeben" in page
    refused = c.post(f"/aussage/{data['claim']}/freigeben", data={"csrf": csrf(page), "note": "eigene Worte"},
                     headers={"Origin": BASE})
    assert refused.status_code == 400 and "ausdrücklich bestätigen" in refused.text
    done = c.post(f"/aussage/{data['claim']}/freigeben",
                  data={"csrf": csrf(page), "note": "eigene Worte", "bestaetigt": "ja"}, headers={"Origin": BASE})
    assert done.status_code == 303
    knowledge = data["knowledge"]
    assert knowledge.claim(data["claim"])["text"] is not None and not knowledge.status(data["claim"])["usable"]
    with knowledge._db() as db:
        assert tuple(db.execute("SELECT note, actor FROM text_releases").fetchone()) == ("eigene Worte", "jutta")
