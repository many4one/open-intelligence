"""Written statements of public Bundestag hearings (scripted pages and PDFs, no network)."""

import json
import textwrap
import urllib.parse

import pytest

from open_intelligence.acquisition import bundestag_hearings as bh
from open_intelligence.cases import cli as case_cli
from open_intelligence.cases.store import CaseStore
from open_intelligence.cli_common import context
from open_intelligence.data.scope import WorkspaceRegistry

BASE = "https://www.bundestag.de"
HEARING = BASE + "/ausschuesse/a07_finanzen/wp21_a07_Anhoerungen/1151338-1151338"
ARCHIVE = BASE + "/dokumente/textarchiv/2025/kw49-pa-finanzen-standort-1127356"


def _links(heading, items):
    return (f'<div class="bt-artikel__aside-section"><h2 class="bt-artikel__aside-section-title">{heading}</h2>'
            '<ul class="bt-linkliste">' + "".join(
                f'<li><a href="{href}"><span class="a-link__label"> {label} <span> (Dokument, Link öffnet ein '
                'neues Fenster) </span></span></a></li>' for href, label in items) + "</ul></div>")


def _drs(number, kind, title):
    period, n = number.split("/")
    return (f'<a href="https://dserver.bundestag.de/btd/{period}/{int(n) // 100:03d}/{period}{int(n):05d}.pdf">'
            f"{number} - {kind}: {title} PDF | 1 MB — Status: 11.02.2026</a>")


PAGE = ("<html><head><title>Anhörung zum Altersvorsorgereformgesetz</title><meta name=\"date\" content=\"16.03.2026\"/>"
        "<script>var x = '<h2>Stellungnahmen</h2>';</script></head><body>"
        "<h1 class=\"bt-artikel__title\"><span>Anhörung zum Altersvorsorge­reformgesetz</span></h1>"
        "<p>Zeit: Montag, 16. März 2026, 14 bis 15.30 Uhr</p><p>Öffentliche Anhörung des Finanzausschusses. "
        "Grundlage war der Entwurf (" + _drs("21/4088", "Gesetzentwurf", "Altersvorsorgereformgesetz") + ") und ein Antrag ("
        + _drs("21/2830", "Antrag", "ETF-Sparplan") + ").</p>"
        + _links("Tagesordnung", [("/resource/blob/1151978/TO.pdf", "TO Altersvorsorgereformgesetz")])
        + _links("Protokolle", [("/resource/blob/1194942/26-Sitzung-16-03-2026.pdf",
                                 "Wortprotokoll der 26. Sitzung am 16. März 2026")])
        + _links("Sachverständigenliste", [("/resource/blob/1151952/SV-Liste.pdf", "SV-Liste Altersvorsorgereformgesetz")])
        + _links("Stellungnahmen", [("/resource/blob/1155598/DGB.pdf", "Deutscher Gewerkschaftsbund (DGB)"),
                                    ("/resource/blob/1155596/vzbv.pdf", "Verbraucherzentrale Bundesverband e. V."),
                                    ("/resource/blob/1155599/Entwurf.pdf", "Nicht-PDF-Antwort")])
        + "<p>Ein Entwurf als Link: <a href=\"/resource/blob/1111111/Referentenentwurf.pdf\">Entwurf</a></p>"
        + "</body></html>").encode()

ARCHIVE_PAGE = ("<html><head><meta name=\"date\" content=\"01.12.2025\"/></head><body>"
                "<h1><span>Verbesserte Finanzierungs­bedingungen</span></h1><p>Anhörung des Finanzausschusses.</p>"
                + _links("Tagesordnung", [("/resource/blob/1127676/TO.pdf", "TO Standortfördergesetz")])
                + _links("Protokolle", [("/resource/blob/1146052/15-Sitzung.pdf",
                                         "Wortprotokoll der 15. Sitzung am 01.12.2025")])
                + _links("Stellungnahmen", [("/resource/blob/1128406/01-Anzinger.pdf", "Prof. Dr. Anzinger"),
                                            ("/resource/blob/1128324/03-BVI.pdf", "BVI")])
                + _links("Tagesordnung", [("/resource/blob/1135496/TO.pdf", "TO BRUBEG")])
                + _links("Protokolle", [("/resource/blob/1156422/19-Sitzung.pdf",
                                         "Wortprotokoll der 19. Sitzung am 12.01.2026")])
                + _links("Stellungnahmen", [("/resource/blob/1135734/07-vdp.pdf", "vdp")])
                + "</body></html>").encode()


def pdf(text: str) -> bytes:
    """A minimal one-page PDF that pdftotext reads."""
    lines = [part.replace("(", "").replace(")", "") for line in text.split("\n")
             for part in textwrap.wrap(line, 70) or [""]]
    stream = "BT /F1 10 Tf 40 800 Td 12 TL " + " ".join(f"({line}) '" for line in lines) + " ET"
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
               "/Resources << /Font << /F1 5 0 R >> >> >>",
               f"<< /Length {len(stream.encode('latin-1'))} >>\nstream\n{stream}\nendstream",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    return out + f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()


SHARED = ("Der Deckel fuer die Effektivkosten des Standarddepots ist mit eineinhalb Prozent deutlich zu hoch "
          "und sollte auf hoechstens ein halbes Prozent im Jahr gesenkt werden damit die Ertraege bei den Sparern "
          "ankommen und nicht bei den Vertrieben der Anbieter")
DGB_TEXT = ("Der Deutsche Gewerkschaftsbund lehnt den Entwurf ab und fordert ein hoeheres Niveau der gesetzlichen "
            "Rente mit einer Ergaenzung durch Betriebsrenten statt einer staatlich gefoerderten privaten Vorsorge")


class FakeResponse:
    def __init__(self, status, body, content_type):
        self.status, self._body = status, body
        self.headers = {"content-type": content_type, "content-length": str(len(body))}

    def read(self, size):
        chunk, self._body = self._body[:size], self._body[size:]
        return chunk

    def close(self):
        pass


class Server:
    def __init__(self):
        self.urls = []

    def __call__(self, url, headers, timeout):
        self.urls.append(url)
        path = urllib.parse.urlsplit(url).path
        if url == HEARING:
            return FakeResponse(200, PAGE, "text/html;charset=UTF-8")
        if path.endswith("DGB.pdf"):
            return FakeResponse(200, pdf(DGB_TEXT), "application/pdf")
        if path.endswith("vzbv.pdf"):
            return FakeResponse(200, pdf("Stellungnahme des vzbv\n" + SHARED), "application/pdf")
        if path.endswith("Entwurf.pdf"):
            return FakeResponse(200, b"<html>kein PDF</html>", "text/html")
        raise AssertionError(f"unexpected request: {url}")


@pytest.fixture
def server(monkeypatch):
    server = Server()
    monkeypatch.setattr(case_cli, "TRANSPORT", server)
    return server


@pytest.fixture
def root(tmp_path):
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("fall", actor="tester", purpose="test")
    return root


def cli(root, *argv):
    return case_cli.main([*argv, "--actor", "tester", "--store", str(root), "--workspace", "fall"])


def test_a_hearing_page_names_date_committee_printed_matters_and_its_documents():
    hearing = bh.parse(PAGE, HEARING)
    assert (hearing.title, hearing.date, hearing.committee) == ("Anhörung zum Altersvorsorgereformgesetz",
                                                               "2026-03-16", "Finanzausschuss")
    assert [p["number"] for p in hearing.printed_matters] == ["21/4088", "21/2830"]
    assert hearing.printed_matters[0]["label"] == "21/4088 - Gesetzentwurf: Altersvorsorgereformgesetz"
    assert hearing.basis_needs_text  # two printed matters: the statement's text shows which it addresses
    kinds = {d["label"]: d["kind"] for d in hearing.documents}
    assert kinds["TO Altersvorsorgereformgesetz"] == "agenda" and kinds["SV-Liste Altersvorsorgereformgesetz"] == "experts"
    assert kinds["Wortprotokoll der 26. Sitzung am 16. März 2026"] == "record"
    # statements only from the list headed "Stellungnahmen": not the draft linked in the text, not the script
    assert [d["label"] for d in hearing.statements] == ["Deutscher Gewerkschaftsbund (DGB)",
                                                         "Verbraucherzentrale Bundesverband e. V.", "Nicht-PDF-Antwort"]
    assert kinds["Entwurf"] == "other"


def test_a_page_with_two_hearings_keeps_them_apart():
    hearing = bh.parse(ARCHIVE_PAGE, ARCHIVE)
    assert hearing.committee == "Finanzausschuss" and hearing.title == "Verbesserte Finanzierungsbedingungen"
    assert hearing.groups == [{"topic": "Standortfördergesetz", "date": "2025-12-01"},
                              {"topic": "BRUBEG", "date": "2026-01-12"}]
    found = {d.title: d.metadata for d in bh.HearingConnector(None).discovered(hearing)}
    assert found["vdp"]["hearing_date"] == "2026-01-12" and found["vdp"]["hearing_topic"] == "BRUBEG"
    assert found["BVI"]["hearing_date"] == "2025-12-01" and found["BVI"]["hearings_on_page"] == 2


def test_only_bundestag_pages_are_read():
    with pytest.raises(ValueError):
        bh.parse(PAGE, "https://example.org/ausschuesse/a07/1")
    with pytest.raises(ValueError):
        bh.parse(b"<html><body><h1>Leer</h1></body></html>", BASE + "/ausschuesse/a07_finanzen/x/1")


def test_statements_are_stored_proposed_and_matched_once(root, server, capsys):
    assert cli(root, "create", "f", "--title", "Altersvorsorge") == 0
    assert cli(root, "hearing", "f", "--match-only") == 0
    assert "no hearing statements" in capsys.readouterr().out
    # a register statement the case already has: the same text as the vzbv paper
    original = root / "vzbv-register.txt"
    original.write_text("Stellungnahme des vzbv\n" + SHARED, encoding="utf-8")
    from open_intelligence.data.original_store import OperatorAuthority
    from open_intelligence.core.foundation import Operation
    from open_intelligence.acquisition.common import private_file_restrictions
    from open_intelligence.data.original_store import OriginalRecord
    store = CaseStore(context(root, "fall"))
    keeper = OperatorAuthority("tester", "open-source-research",
                               frozenset({Operation.READ, Operation.PERSIST, Operation.PROCESS}), "test")
    put = store.ctx.originals().put(OriginalRecord(original.read_bytes(), "local-file", "file", "vzbv", "file:vzbv",
                                                   "file:vzbv", "2026-11-23T00:00:00+00:00", "text/plain", 200, {}),
                                    restrictions=private_file_restrictions(), authority=keeper)
    assert cli(root, "add", "f", put.retrieval.sha256, "--role", "source", "--label", "vzbv: Registerpapier") == 0
    capsys.readouterr()

    assert cli(root, "hearing", "f", HEARING) != 0  # the non-PDF answer is a problem, the rest is stored
    out = capsys.readouterr()
    assert ("1 hearing(s) on the page, 3 statement(s); 3 agenda, record or list of experts and 1 other link(s) "
            "not collected") in out.out
    assert "several printed matters on the page (21/4088, 21/2830)" in out.out
    assert "Nicht-PDF-Antwort" in out.err and "not a PDF" in out.err
    assert not any(u.endswith(("TO.pdf", "SV-Liste.pdf", "26-Sitzung-16-03-2026.pdf", "Referentenentwurf.pdf"))
                   for u in server.urls)
    members = [m for m in store.members("f") if m.found_by.get("method") == "bundestag-hearing"]
    assert sorted(m.label for m in members) == [
        "Deutscher Gewerkschaftsbund (DGB): Stellungnahme zur Anhörung am 2026-03-16 (Altersvorsorgereformgesetz)",
        "Verbraucherzentrale Bundesverband e. V.: Stellungnahme zur Anhörung am 2026-03-16 (Altersvorsorgereformgesetz)"]
    dgb = next(m for m in members if "DGB" in m.label)
    assert dgb.role == "source" and dgb.status == "proposed" and dgb.link == BASE + "/resource/blob/1155598/DGB.pdf"
    assert dgb.found_by["committee"] == "Finanzausschuss" and dgb.found_by["printed_matters"] == ["21/4088", "21/2830"]
    assert "Volltext nicht weitergeben" in dgb.note
    verdicts = {r["label"].split(":")[0]: r["verdict"] for r in json.loads(_json(root, capsys))}
    assert verdicts == {"Deutscher Gewerkschaftsbund (DGB)": "new to the case",
                        "Verbraucherzentrale Bundesverband e. V.": "already in the case"}

    # a second run: nothing downloaded again, nothing stored or added twice
    fetched = len(server.urls)
    cli(root, "hearing", "f", HEARING)
    out = capsys.readouterr().out
    assert "0 original(s) stored; added as proposed: nothing new; already in the case: 2" in out
    assert server.urls[fetched:] == [HEARING, BASE + "/resource/blob/1155599/Entwurf.pdf"]
    assert len([m for m in store.members("f") if m.found_by.get("method") == "bundestag-hearing"]) == 2


def _json(root, capsys):
    assert cli(root, "hearing", "f", "--match-only", "--json") == 0
    return capsys.readouterr().out


def test_stored_statements_carry_the_terms_and_permit_external_processing(root, server, capsys):
    assert cli(root, "create", "f", "--title", "Altersvorsorge") == 0
    cli(root, "hearing", "f", HEARING)
    from open_intelligence.core.foundation import Operation
    from open_intelligence.data.original_store import OperatorAuthority
    store = CaseStore(context(root, "fall")).ctx.originals()
    reader = OperatorAuthority("tester", "open-source-research", frozenset({Operation.READ}), "test")
    [record] = [r for r in store.list(authority=reader) if r.record_id.endswith("/1155598")]
    assert record.provider == "bundestag-anhoerung" and "§ 44b UrhG" in record.metadata["terms"]
    assert record.metadata["version"] == "blob:1155598" and record.metadata["committee"] == "Finanzausschuss"
    # the website does not forbid external AI processing: permitted at the source (ADR-066), still opt-in per run
    assert Operation.EXTERNAL_PROCESS in bh.restrictions().allowed_operations
    assert Operation.EXTERNAL_PROCESS in record.restrictions.allowed_operations
    assert record.metadata["external_ai"]["checks"]["imprint of bundestag.de"]["checked"] == "2026-11-23"
