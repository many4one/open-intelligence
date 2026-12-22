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
from test_redaktion import BASE, TOKEN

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
    # 120 s: with Docling installed the PDF is read by it, which takes 15-17 s alone on a 3-core runner
    # (owner approval of 22.12.2026); the test checks that the upload ends with a text version, not how fast.
    shown, _ = finish(c, upload(c, c.get("/quellen").text, "bericht.pdf", PDF.read_bytes(), titel="Bericht"),
                      wait=120.0)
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
    # no upload in the public area; its library and filter form are there since C1.2
    assert "nur in einen Arbeitsbereich" in page and 'enctype="multipart/form-data"' not in page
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


# -- review of PR #167: current protection, index states, one form read, resuming, calendar dates --------------

from open_intelligence.acquisition.imports import ImportRefused, import_original  # noqa: E402
from open_intelligence.documents import service as documents_service  # noqa: E402
from open_intelligence.documents.extract import Block, Extraction  # noqa: E402
import threading  # noqa: E402


def test_the_document_page_shows_the_external_ai_decision_that_applies_now(root, data):
    c = client(root)
    shown, location = finish(c, upload(c, c.get("/quellen").text, "frei.txt", b"Ein Papier mit Erlaubnis.",
                                       adresse="https://example.org/frei.txt", extern="ja"))
    assert "Externe KI</th><td>erlaubt" in shown.text
    WorkspaceRegistry(root).set_protection("fall", "keine_externe_ki", actor="jutta")
    page = c.get(location.split("?")[0]).text
    assert "Externe KI</th><td>nicht erlaubt" in page and "Schutzstufe „keine externe KI“" in page
    # stored at import, still recorded: the stored permission is shown as such, never as the decision
    assert "Beim Aufnehmen erlaubt" in page


def _extracted(status, warnings=(), text="Ein Abschnitt aus dem Dokument."):
    def fake(content, content_type, name, *, config, docling=None):
        blocks = [Block(kind="paragraph", text=text)] if text else []
        return Extraction("plain", "test", "1", status, blocks, list(warnings))
    return fake


@pytest.mark.parametrize("status,warnings,text,shown", [
    ("ok", (), "Ein Abschnitt.", "indexiert"),
    ("partial", ("Seite 3 nicht lesbar",), "Ein Abschnitt.", "teilweise indexiert"),
    ("failed", ("Datei beschädigt",), "", "Indexierung fehlgeschlagen"),
    ("unsupported", ("PDF needs Docling",), "", "Format nicht unterstützt"),
    ("ok", (), "", "Indexierung fehlgeschlagen"),  # an entry without any section is no successful index
])
def test_the_index_state_is_told_apart(root, data, monkeypatch, status, warnings, text, shown):
    monkeypatch.setattr(documents_service, "extract", _extracted(status, warnings, text))
    c = client(root)
    page, _ = finish(c, upload(c, c.get("/quellen").text, "d.txt", b"Ein Dokument fur den Index."))
    state = page.text.split("<p>Suche:")[1].split("</p>")[0]
    assert shown in state, state
    for warning in warnings:
        assert warning in state
    assert shown in c.get("/quellen").text


def test_not_yet_processed_and_running_are_shown(root, data, monkeypatch):
    c = client(root)
    file = root.parent / "cli.txt"
    file.write_text("Eine Datei, nur über die Kommandozeile aufgenommen.")
    assert acquisition_cli.main(["originals", "import", str(file), "--workspace", "fall", "--actor", "jutta",
                                 "--store", str(root)]) == 0
    [r] = [r for r in stored(root) if r.record_id == "cli.txt"]
    page = c.get(f"/quelle/{r.retrieval_id}").text
    assert "noch nicht verarbeitet" in page and "Noch keine Textfassung" in page
    assert "noch nicht verarbeitet" in c.get("/quellen").text
    gate, real = threading.Event(), documents_service.process
    monkeypatch.setattr(documents_service, "process", lambda *a, **k: (gate.wait(10), real(*a, **k))[1])
    response = upload(c, c.get("/quellen").text, "langsam.txt", b"Ein Dokument, das lange braucht.")
    [slow] = [r for r in stored(root) if r.record_id == "langsam.txt"]
    assert "Verarbeitung läuft" in c.get(f"/quelle/{slow.retrieval_id}").text
    assert "Verarbeitung läuft" in c.get("/quellen").text
    gate.set()
    finish(c, response)


def test_missing_processing_is_caught_up_on_the_document_page(root, data):
    c = client(root)
    file = root.parent / "spaeter.txt"
    file.write_text("Gutachten. " + STATEMENT)
    acquisition_cli.main(["originals", "import", str(file), "--workspace", "fall", "--actor", "jutta",
                          "--store", str(root)])
    [r] = [r for r in stored(root) if r.record_id == "spaeter.txt"]
    page = c.get(f"/quelle/{r.retrieval_id}").text
    assert f'action="/quelle/{r.retrieval_id}/verarbeiten"' in page
    response = c.post(f"/quelle/{r.retrieval_id}/verarbeiten", data={"csrf": csrf(page)}, headers={"Origin": BASE})
    shown, _ = finish(c, response)
    assert "Textfassung T" in shown.text and "Abschnitte im Suchindex" in shown.text
    assert f'action="/quelle/{r.retrieval_id}/verarbeiten"' not in shown.text  # nothing is missing any more


def test_a_text_version_without_index_is_completed(root, data):
    c = client(root)
    file = root.parent / "halb.txt"
    file.write_text("Gutachten. " + STATEMENT)
    acquisition_cli.main(["originals", "import", str(file), "--workspace", "fall", "--actor", "jutta",
                          "--store", str(root)])
    [r] = [r for r in stored(root) if r.record_id == "halb.txt"]
    KnowledgeStore(context(root, "fall"), AUTHORITY).prepare_text(r.sha256, actor="jutta")
    page = c.get(f"/quelle/{r.retrieval_id}").text
    assert "Textfassung T" in page and "noch nicht verarbeitet" in page
    shown, _ = finish(c, c.post(f"/quelle/{r.retrieval_id}/verarbeiten", data={"csrf": csrf(page)},
                                headers={"Origin": BASE}))
    assert len(KnowledgeStore(context(root, "fall"), AUTHORITY).text_versions_of(r.sha256)) == 1  # not twice
    assert "Abschnitte im Suchindex" in shown.text


def test_a_failed_case_assignment_says_what_was_stored_and_still_processes(root, data):
    c = client(root)
    page = c.get("/quellen").text
    content = ("Gutachten. " + STATEMENT).encode()
    finish(c, upload(c, page, "eins.txt", content, fall="altersvorsorge"))
    again = upload(c, page, "zwei.txt", content, fall="altersvorsorge")  # the same bytes: already a member
    assert again.status_code == 400
    assert "gespeichert" in again.text and "nicht dem Fall zugeordnet" in again.text
    [r] = [r for r in stored(root) if r.record_id == "zwei.txt"]
    assert f"/quelle/{r.retrieval_id}" in again.text
    deadline = time.monotonic() + 10
    while "Verarbeitung läuft" in c.get(f"/quelle/{r.retrieval_id}").text and time.monotonic() < deadline:
        time.sleep(0.05)
    assert "Abschnitte im Suchindex" in c.get(f"/quelle/{r.retrieval_id}").text  # processing was started


def test_a_job_that_cannot_start_says_the_file_is_stored(root, data, monkeypatch):
    c = client(root)
    page = c.get("/quellen").text

    def full(*args, **kwargs):
        raise RuntimeError("zu viele laufende Prüfungen")
    monkeypatch.setattr(c.app.state.jobs, "start", full)
    refused = upload(c, page, "voll.txt", b"Ein Dokument, als die Auftraege voll waren.")
    [r] = [r for r in stored(root) if r.record_id == "voll.txt"]
    assert refused.status_code == 400 and "gespeichert" in refused.text and f"/quelle/{r.retrieval_id}" in refused.text
    assert "noch nicht verarbeitet" in c.get(f"/quelle/{r.retrieval_id}").text


def test_after_a_restart_the_document_page_tells_what_is_missing(root, data, monkeypatch):
    c = client(root)
    gate, held = threading.Event(), threading.Event()

    def hold(*a, **k):
        held.set()
        gate.wait(10)
    monkeypatch.setattr(documents_service, "process", hold)
    monkeypatch.setattr(KnowledgeStore, "prepare_text", hold)
    response = upload(c, c.get("/quellen").text, "neustart.txt", ("Gutachten. " + STATEMENT).encode())
    # the job must be inside the held step before the real functions come back (#171: otherwise it may run
    # the real processing meanwhile, and the page rightly shows a text version)
    assert held.wait(10)
    monkeypatch.undo()
    restarted = client(root)  # a new Redaktion: the job is gone
    old_job = restarted.get(response.headers["location"])
    assert old_job.status_code == 400 and "/quellen" in old_job.text
    [r] = [r for r in stored(root) if r.record_id == "neustart.txt"]
    page = restarted.get(f"/quelle/{r.retrieval_id}").text
    assert "Noch keine Textfassung" in page and "noch nicht verarbeitet" in page
    assert f'action="/quelle/{r.retrieval_id}/verarbeiten"' in page
    gate.set()
    finish(c, response)  # the first Redaktion's job ends here, not in a later test


def _multipart(name, content, csrf_token):
    boundary = "grenze1234567890"
    head = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"csrf\"\r\n\r\n{csrf_token}\r\n"
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"datei\"; filename=\"{name}\"\r\n"
            "Content-Type: application/octet-stream\r\n\r\n").encode()
    return boundary, head, content, f"\r\n--{boundary}--\r\n".encode()


def test_the_form_is_read_once_and_an_upload_without_length_works(root, data, monkeypatch):
    c = client(root)
    page = c.get("/quellen").text
    parsed, real = [], redaktion_app.MultiPartParser.parse

    async def counting(self):
        parsed.append(1)
        return await real(self)
    monkeypatch.setattr(redaktion_app.MultiPartParser, "parse", counting)
    boundary, *parts = _multipart("ohne-laenge.txt", ("Gutachten. " + STATEMENT).encode(), csrf(page))
    response = c.post("/quellen", content=iter(parts), headers={
        "Origin": BASE, "Content-Type": f"multipart/form-data; boundary={boundary}"})  # chunked, no length
    assert parsed == [1]  # the guard's form is the handler's form
    finish(c, response)
    assert "ohne-laenge.txt" in {r.record_id for r in stored(root)}


def test_an_oversized_stream_without_length_is_refused(root, data, monkeypatch):
    c = client(root)
    page = c.get("/quellen").text
    monkeypatch.setattr(redaktion_app, "MAX_BODY_BYTES", 4096)
    boundary, head, _, tail = _multipart("strom.txt", b"", csrf(page))
    refused = c.post("/quellen", content=iter([head] + [b"x" * 1024] * 20 + [tail]), headers={
        "Origin": BASE, "Content-Type": f"multipart/form-data; boundary={boundary}"})
    assert refused.status_code == 413
    assert "strom.txt" not in {r.record_id for r in stored(root)}


def test_several_uploads_at_the_same_time(root, data):
    app = redaktion_app.create_app(redaktion_app.Config(str(root), "fall", "jutta", TOKEN))
    first = client(root, app=app)  # the one session of this start, shared by the parallel requests
    page = first.get("/quellen").text
    results = {}

    def send(n):
        from starlette.testclient import TestClient
        own = TestClient(app, base_url=BASE, follow_redirects=False, cookies=dict(first.cookies))
        results[n] = upload(own, page, f"parallel-{n}.txt", f"Dokument Nummer {n}. {STATEMENT}".encode())
    threads = [threading.Thread(target=send, args=(n,)) for n in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    for n in range(4):
        finish(first, results[n])
    by_name = {r.record_id: r for r in stored(root)}
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    for n in range(4):
        r = by_name[f"parallel-{n}.txt"]
        assert len(knowledge.text_versions_of(r.sha256)) == 1
        assert context(root, "fall").document_index().current(r.sha256)["chunk_count"] > 0


@pytest.mark.parametrize("date", ["2026", "2026-11", "2026-11-20", "2024-02-29"])
def test_calendar_dates_are_taken(root, date):
    done = import_original(context(root, "fall"), AUTHORITY, content=f"Text {date}".encode(), name="d.txt",
                           date=date)
    assert done.metadata["date"] == date


@pytest.mark.parametrize("date", ["2026-13", "2026-00", "2026-02-30", "2026-04-31", "2025-02-29", "2026-11-00",
                                  "0000", "2026-1", "20. Nov."])
def test_impossible_dates_are_refused(root, date):
    with pytest.raises(ImportRefused) as refused:
        import_original(context(root, "fall"), AUTHORITY, content=b"Text", name="d.txt", date=date)
    assert refused.value.code == "description"
    assert stored(root) == [] or "d.txt" not in {r.record_id for r in stored(root)}


def test_every_form_handler_takes_the_form_the_guard_checked(root):
    app = redaktion_app.create_app(redaktion_app.Config(str(root), "fall", "jutta", TOKEN))
    posts = [r for r in app.routes if "POST" in (getattr(r, "methods", None) or ())]
    assert posts and all(getattr(r.endpoint, "guarded", False) for r in posts), \
        [r.path for r in posts if not getattr(r.endpoint, "guarded", False)]
