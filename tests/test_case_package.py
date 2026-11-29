"""Auswertungspaket, web version (#120, slice 1): pages, excerpts of statements, official originals,
the list of sources and the release note."""

import hashlib
import json
import os
from pathlib import Path
import re
import socket
import sqlite3

import pytest

from open_intelligence.acquisition.common import public_restrictions
from open_intelligence.cases import cli as case_cli
from open_intelligence.cases.store import CaseStore
from open_intelligence.cli_common import context
from open_intelligence.comparison import run as comparison
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import OperatorAuthority, OriginalRecord
from open_intelligence.data.scope import WorkspaceRegistry

AUTHORITY = OperatorAuthority("tester", "open-source-research",
                              frozenset({Operation.READ, Operation.PERSIST, Operation.PROCESS}), "test")
SHARED = ("in der Praxis ergeben sich einzelne Fragen im Zusammenhang mit der Abwicklung von Aktiengeschäften "
          "die vor dem Ausschüttungstermin abgeschlossen aber erst danach erfüllt werden")
# the far ends of the statement carry markers that no excerpt may reach
FAR_BEFORE = "Anfangsmarke des Dokuments. " + "Einleitender Absatz über die Geschichte des Verbands und seine Mitglieder. " * 20
FAR_AFTER = "Schlussbemerkung zu ganz anderen Themen der Bankenaufsicht und der Einlagensicherung. " * 20 + "Endmarke des Dokuments."


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        pytest.fail("the package tried to reach the network")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


def put(root, content: bytes, name, provider, content_type="text/plain"):
    record = OriginalRecord(content, provider, "document", name, f"https://example.test/{name}",
                            f"https://example.test/{name}", "2026-11-17T10:00:00+00:00", content_type, 200, {})
    return context(root, None).originals().put(record, restrictions=public_restrictions(),
                                                authority=AUTHORITY).retrieval


@pytest.fixture
def case(root, tmp_path):
    statement = FAR_BEFORE + "Wir schlagen vor: " + SHARED + ". " + FAR_AFTER
    letter = put(root, statement.encode(), "stellungnahme.txt", "lobbyregister")
    law = put(root, ("Begründung. " + SHARED.replace("ergeben", "haben") + ". Ende.").encode(), "drucksache.txt", "dip")
    order = tmp_path / "order.json"
    order.write_text(json.dumps({"format": comparison.ORDER_FORMAT, "title": "Fall Paket", "settings": {"min_tokens": 8},
                                 "sources": [{"label": "Verband: Stellungnahme", "sha256": letter.sha256,
                                              "date": "2026-01-10", "note": "Kann urheberrechtlich geschützt sein.",
                                              "link": "https://www.lobbyregister.bundestag.de/sg1.pdf"}],
                                 "targets": [{"label": "Gesetzentwurf, BT-Drs. 21/1", "sha256": law.sha256,
                                              "date": "2026-02-01", "link": "https://dserver.bundestag.de/btd/21/1.pdf"}]}))
    assert cli(root, "import", "f", str(order)) == 0
    return {"statement": statement, "letter": letter, "law": law}


@pytest.fixture
def root(tmp_path):
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("fall", actor="tester", purpose="test", protection="standard")
    return root


def cli(root, *argv):
    return case_cli.main([*argv, "--actor", "tester", "--store", str(root), "--workspace", "fall"])


def package(root, out, *extra):
    return cli(root, "package", "f", "--out", str(out), "--recipient", "Finanzwende",
               "--purpose", "Hilfestellung zur Recherche", *extra)


def test_the_web_version_shows_statements_as_excerpts_and_official_documents_in_full(root, case, tmp_path):
    out = tmp_path / "paket"
    assert package(root, out) == 0
    pages = {p.name: p.read_text() for p in out.glob("*.html")}
    # the statement: only the passage with some context, linked to the register
    excerpt = pages["text-S1.html"]
    assert SHARED[:60] in excerpt and "Wir schlagen vor" in excerpt
    assert "Anfangsmarke" not in excerpt and "Endmarke" not in excerpt
    assert "https://www.lobbyregister.bundestag.de/sg1.pdf" in excerpt and case["letter"].sha256 in excerpt
    assert "Kann urheberrechtlich geschützt sein." in excerpt
    # every jump from a pair page lands on an anchor of the excerpt page
    pair = next(text for name, text in pages.items() if name.startswith("paar-"))
    anchors = re.findall(r'href="text-S1\.html#(c\d+)"', pair)
    assert anchors and all(f'id="{a}"' in excerpt for a in anchors)
    # the official document: full text page and the original itself
    assert "Begründung." in pages["text-T1.html"] and "Ende." in pages["text-T1.html"]
    [original] = (out / "originale").iterdir()
    assert hashlib.sha256(original.read_bytes()).hexdigest() == case["law"].sha256
    assert f'href="originale/{original.name}"' in pages["quellen.html"]
    # no statement text in full anywhere in the package, and no register entry
    everything = "".join(p.read_text(errors="ignore") for p in out.rglob("*") if p.is_file())
    assert "Anfangsmarke" not in everything and "Endmarke" not in everything
    assert all("noindex" in text for text in pages.values())


def test_the_release_note_names_recipient_purpose_actor_and_every_document(root, case, tmp_path):
    out = tmp_path / "paket"
    assert package(root, out) == 0
    note = json.loads((out / "freigabe.json").read_text())
    assert note["recipient"] == "Finanzwende" and note["purpose"] == "Hilfestellung zur Recherche"
    assert note["actor"] == "tester" and note["case"] == "f"
    docs = {d["key"]: d for d in note["documents"]}
    assert docs["S1"]["included"] == "Ausschnitte" and docs["S1"]["sha256"] == case["letter"].sha256
    assert docs["T1"]["included"] == "vollständig" and docs["T1"]["file"].startswith("originale/")
    # every file of the package is listed with its checksum
    files = {f["path"]: f["sha256"] for f in note["files"]}
    assert files["index.html"] == hashlib.sha256((out / "index.html").read_bytes()).hexdigest()
    assert "Finanzwende" in (out / "freigabe.html").read_text()
    index = (out / "index.html").read_text()
    assert 'href="quellen.html"' in index and 'href="freigabe.html"' in index
    assert 'href="abdeckung.html"' in index and "Quellenabdeckung" in (out / "abdeckung.html").read_text()
    assert set(note["coverage"]) == {"organisations", "searches", "cut_off"}
    # and the release is recorded in the case
    [release] = CaseStore(context(root, "fall")).releases("f")
    assert release["recipient"] == "Finanzwende" and release["manifest_sha256"] == note["manifest_sha256"]


def test_a_statement_with_permission_is_shown_in_full_and_the_permission_is_named(root, case, tmp_path):
    out = tmp_path / "paket"
    assert package(root, out, "--full-text", "S1=Erlaubnis des Verbands per E-Mail vom 21.11.2026") == 0
    assert "Endmarke" in (out / "text-S1.html").read_text()
    docs = {d["key"]: d for d in json.loads((out / "freigabe.json").read_text())["documents"]}
    assert docs["S1"]["included"] == "vollständig" and "Erlaubnis des Verbands" in docs["S1"]["permission"]
    # the statement goes in as its text, never as the stored register entry
    assert docs["S1"]["file"].endswith(".txt")


def test_a_package_needs_recipient_purpose_and_an_empty_folder(root, case, tmp_path, capsys):
    out = tmp_path / "paket"
    assert cli(root, "package", "f", "--out", str(out), "--recipient", "", "--purpose", "x") != 0
    assert not out.exists()
    out.mkdir()
    (out / "alt.txt").write_text("x")
    assert package(root, out) != 0
    assert package(root, tmp_path / "neu", "--full-text", "S9=gibt es nicht") != 0


def test_version_3_database_gains_the_releases_table(root, case):
    path = context(root, "fall").directory / "cases.sqlite3"
    with sqlite3.connect(path) as db:
        db.execute("DROP TABLE releases")
        db.execute("PRAGMA user_version = 3")
    assert CaseStore(context(root, "fall")).releases("f") == []
    with sqlite3.connect(path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 9


# --- reports (slices 2 and 3) ---------------------------------------------------------------

REPORT = """---
Autorin: Test Person
Stand: 20.11.2026
Hilfsmittel: Claude (Anthropic) bei Recherche und Formulierung
Geprüft durch: Test Person
---

# Was der Verband wollte

## Worum es geht

Der Verband schrieb [[S1 > "Wir schlagen vor: in der Praxis ergeben sich"]], und der
[[T1|Gesetzentwurf]] übernahm **fast** alles. Am Anfang stand [[S1 > "Anfangsmarke des Dokuments"]].

### Einzelheiten

- erste Forderung, siehe [[S1]]
- zweite Forderung mit [Link](https://example.org/x)

| Forderung | Ergebnis |
|---|---|
| [[S1 > "Wir schlagen vor"|Vorschlag]] | übernommen |
"""


def write_report(tmp_path, text=REPORT, name="bericht.md"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return str(path)


@pytest.fixture
def fake_pdf(monkeypatch):
    from open_intelligence.cases import report
    printed = []

    def fake(page, pdf, chrome=None, timeout=180, *, scratch):
        # K1 (work package 7): the browser works in the staging, beside what goes out, never in it
        assert scratch.parent == page.parent.parent and scratch.parent.name != "inhalt" and page.parent.name == "inhalt"
        scratch.mkdir(parents=True, exist_ok=True)
        (scratch / "History").write_text("what the browser kept of the page")
        printed.append(page.read_text())
        pdf.write_bytes(b"%PDF-1.7 fake")
        return True
    monkeypatch.setattr(report, "print_pdf", fake)
    return printed


# K1 (review of checkpoint 2, remaining condition 1): a package with reports needs the operator's express
# confirmation of their origin, so the calls below give --confirm-report-origin; what they test is unchanged.
def test_the_report_is_the_start_page_and_its_marks_lead_into_the_case(root, case, tmp_path, fake_pdf):
    out = tmp_path / "paket"
    assert package(root, out, "--confirm-report-origin", "--report", write_report(tmp_path)) == 0
    start = (out / "index.html").read_text()
    assert "Was der Verband wollte" in start and "Test Person" in start and "Claude (Anthropic)" in start
    assert 'href="#worum-es-geht"' in start and "<strong>fast</strong>" in start
    assert "Wie dieser Bericht entstanden ist" in start and 'href="auswertung.pdf"' in start
    # a quoted passage links to its anchor on the excerpt page, also where no wording is shared
    anchors = re.findall(r'href="text-S1\.html#(c\d+)"', start)
    excerpt = (out / "text-S1.html").read_text()
    assert len(set(anchors)) == 2 and all(f'id="{a}"' in excerpt for a in anchors)
    assert "Anfangsmarke" in excerpt and "Endmarke" not in excerpt
    assert 'href="text-T1.html"' in start and ">Vorschlag</a>" in start
    # the case overview moved; every page leads back to it
    assert (out / "uebersicht.html").exists() and 'href="uebersicht.html"' in excerpt
    # the PDF: printed from the print version, which links only to the official sources
    [printed] = fake_pdf
    assert "https://www.lobbyregister.bundestag.de/sg1.pdf" in printed and "text-S1.html" not in printed
    assert "Finanzwende" in printed and (out / "auswertung.pdf").read_bytes().startswith(b"%PDF")
    note = json.loads((out / "freigabe.json").read_text())
    [item] = note["reports"]
    assert item["pdf"] == "auswertung.pdf" and item["marks"] == 5 and len(item["quotes"]) == 3
    quote = item["quotes"][0]
    assert case["statement"].encode()[quote["byte_start"]:quote["byte_end"]].decode().startswith("Wir schlagen vor")
    assert "auswertung.pdf" in {f["path"] for f in note["files"]}


def test_a_second_report_gets_its_own_page_and_pdf(root, case, tmp_path, fake_pdf):
    long = REPORT.replace("---\n\n#", "Kurzname: langfassung\n---\n\n#").replace("Was der Verband wollte", "Langfassung")
    out = tmp_path / "paket"
    assert package(root, out, "--confirm-report-origin", "--report", write_report(tmp_path),
                   "--report", write_report(tmp_path, long, "lang.md")) == 0
    assert "Langfassung" in (out / "langfassung.html").read_text() and (out / "langfassung.pdf").exists()
    assert 'href="langfassung.html"' in (out / "index.html").read_text()


def test_without_chrome_the_print_version_is_offered(root, case, tmp_path, monkeypatch):
    from open_intelligence.cases import report
    monkeypatch.setattr(report, "find_chrome", lambda: None)
    out = tmp_path / "paket"
    assert package(root, out, "--confirm-report-origin", "--report", write_report(tmp_path)) == 0
    assert not (out / "auswertung.pdf").exists() and 'href="auswertung-druck.html"' in (out / "index.html").read_text()


@pytest.mark.parametrize("change, message", [
    (("[[S1]]", "[[S9]]"), "unknown mark [[S9]]"),
    (('"Anfangsmarke des Dokuments"', '"Anfangsmarke der Urkunde"'), "quote not found verbatim in S1"),
    (("Geprüft durch: Test Person\n", ""), "required fact missing at the top: Geprüft durch"),
    (("https://example.org/x", "javascript:alert(1)"), "link target not allowed"),
])
def test_a_report_with_an_unchecked_mark_or_missing_fact_stops_the_build(root, case, tmp_path, fake_pdf,
                                                                         capsys, change, message):
    out = tmp_path / "paket"
    assert package(root, out, "--confirm-report-origin", "--report", write_report(tmp_path, REPORT.replace(*change))) != 0
    assert message in capsys.readouterr().err and not out.exists()


def test_quotes_tolerate_line_breaks_and_hyphenation_of_pdf_text():
    from open_intelligence.documents.source_text import quote_pattern as _quote_pattern
    assert _quote_pattern("erforderliche Anpassungen unterblieben").search("erforderliche Anpas-\nsungen\n unterblieben")
    assert not _quote_pattern("Anpassungen erfolgt").search("Anpassungen unterblieben")
    assert _quote_pattern("untere Einkommensgruppen").search("untere Einkommens\x02gruppen")
    assert _quote_pattern("sollte erhalten bleiben").search("sollte erhal\u00adten bleiben")


def test_marks_name_amended_provisions_and_link_their_page():
    from open_intelligence.cases.report import Marks
    record = {"history": {"chains": [], "amended": {"versions": ["T1", "T2"], "chains": [
        {"id": "A7", "label": "MinStG § 87", "steps": [{"state": "erste Fassung"}, {"state": "geändert"}]}]}}}
    docs = [{"key": "T2", "link": "https://dserver.bundestag.de/btd/21/2.pdf", "text": "x", "sha256": "0" * 64}]
    target = Marks(record, docs).resolve("MinStG  §87", "test")
    assert target.web == "geaendert-A7.html" and target.print == "https://dserver.bundestag.de/btd/21/2.pdf"


def test_a_wrapped_line_starting_with_a_year_stays_in_its_paragraph():
    from open_intelligence.cases.report import parse
    report = parse(("---\nAutorin: A\nStand: 1\nHilfsmittel: keine\nGeprüft durch: A\n---\n# T\n\n"
                    "Papiere von September 2024 bis März\n2026. Die Kurzfassung folgt.\n\n- a\n- b\n\n"
                    "Text\n1. erster Punkt\n").encode(), "r.md")
    kinds = [b[0] for b in report.blocks]
    assert kinds == ["p", "ul", "p", "ol"] and "2026. Die Kurzfassung" in report.blocks[0][1]


def test_the_review_sentences_say_what_the_machine_checked_and_whether_a_person_did():
    from open_intelligence.cases.report import quote_check_note, reviewed
    unchecked = {"Geprüft durch": "noch nicht geprüft (Probelauf)"}
    assert not reviewed(unchecked) and reviewed({"Geprüft durch": "Test Person"})
    note = quote_check_note(unchecked)
    assert "Jedes markierte Zitat" in note and "noch nicht geprüft" in note and "geprüft geprüft" not in note
    assert "hat Test Person beurteilt" in quote_check_note({"Geprüft durch": "Test Person"})


def test_page_names_of_a_package_already_handed_out_are_kept():
    from open_intelligence.cases.package import keep_page_names

    def chain(cid, unit, start, end):
        return {"id": cid, "unit": unit, "label": unit, "steps": [{"state": "erste Fassung",
                "instructions": [{"start": start, "end": end}]}]}
    previous = {"history": {"chains": [], "amended": {"chains": [
        chain("A1", "MinStG|§ 18", 0, 10), chain("A2", "FVG|sonstige", 20, 30), chain("A3", "AO|§ 122", 40, 50)]}}}
    record = {"history": {"chains": [], "amended": {"chains": [
        chain("A1", "MinStG|§ 18", 0, 10), chain("A2", "AO|§ 122", 40, 50), chain("A3", "FVG|§ 5", 15, 32),
        chain("A4", "EStG|§ 4j", 60, 70)]}}}
    kept = keep_page_names(record, previous)
    ids = {c["unit"]: c["id"] for c in record["history"]["amended"]["chains"]}
    assert ids == {"MinStG|§ 18": "A1", "AO|§ 122": "A3", "FVG|§ 5": "A4", "EStG|§ 4j": "A5"}
    assert kept == {"kept": 2, "new": 2, "moved": {"A2": "A4"}}  # FVG|sonstige now lives in FVG § 5


def test_a_reused_paragraph_number_keeps_two_pages():
    """§ 1 „Förderung“ is struck in T2 and a new § 1 „Gebühren“ comes in with T3: two
    Vorschriften with the same number, each keeps its own page."""
    from open_intelligence.cases.package import keep_page_names

    def step(state, title=None, start=0):
        return {"state": state} if title is None else {"state": state, "article": None, "number": "1",
                                                       "title": title, "start": start, "end": start + 9}
    def history(versions, foerderung, gebuehren, other):
        return {"history": {"versions": versions, "chains": [
            {"id": foerderung, "steps": [step("erste Fassung", "Förderung"), step("gestrichen")]
             + [None] * (len(versions) - 2)},
            {"id": gebuehren, "steps": [None, None, step("neu", "Gebühren", 40)] + [None] * (len(versions) - 3)},
            {"id": other, "steps": [step("erste Fassung", "Zweck", 20) | {"number": "2"}]
             + [step("unverändert", "Zweck", 20) | {"number": "2"}] * (len(versions) - 1)}]}}

    previous = history(["T1", "T2", "T3"], "V1", "V3", "V2")
    record = history(["T1", "T2", "T3", "T4"], "V1", "V2", "V3")  # a later version, ids numbered anew
    record["history"]["chains"][1]["steps"][3] = step("unverändert", "Gebühren", 40)
    kept = keep_page_names(record, previous)
    ids = [c["id"] for c in record["history"]["chains"]]
    assert ids == ["V1", "V3", "V2"]  # Förderung, Gebühren and § 2 each on their old page
    assert len(set(ids)) == len(ids)
    assert kept == {"kept": 3, "new": 0, "moved": {}}


def test_old_page_names_are_never_given_out_twice():
    """Even when two chains cannot be told apart by number and first version, each old page
    name goes to at most one of them; the other gets a new name."""
    from open_intelligence.cases.package import keep_page_names
    same = {"steps": [{"state": "erste Fassung", "article": None, "number": "1", "start": 0, "end": 5}]}
    previous = {"history": {"versions": ["T1"], "chains": [same | {"id": "V1"}]}}
    record = {"history": {"versions": ["T1"], "chains": [same | {"id": "V1"}, same | {"id": "V2"}]}}
    kept = keep_page_names(record, previous)
    assert [c["id"] for c in record["history"]["chains"]] == ["V1", "V2"]
    assert kept == {"kept": 1, "new": 1, "moved": {}}


def test_wide_tables_are_not_cut_off_in_print():
    from open_intelligence.cases.report import REPORT_STYLE
    printed = REPORT_STYLE.split("@media print", 1)[1]
    assert ".scroll{overflow:visible}" in printed and "font-size:9pt" in printed


def _case_with(root, tmp_path, provider, metadata=None):
    statement = FAR_BEFORE + "Wir schlagen vor: " + SHARED + ". " + FAR_AFTER
    record = OriginalRecord(statement.encode(), provider, "hearing-statement", "anhoerung/1",
                            "https://www.bundestag.de/resource/blob/1/X.pdf", "https://www.bundestag.de/resource/blob/1/X.pdf",
                            "2026-11-23T10:00:00+00:00", "text/plain", 200, metadata or {})
    # hearing statements are not public sources: they live in the case's workspace
    letter = context(root, "fall").originals().put(record, restrictions=public_restrictions(),
                                                   authority=AUTHORITY).retrieval
    law = put(root, ("Begründung. " + SHARED.replace("ergeben", "haben") + ". Ende.").encode(), "drucksache.txt", "dip")
    order = tmp_path / "order.json"
    order.write_text(json.dumps({"format": comparison.ORDER_FORMAT, "title": "Fall Anhörung", "settings": {"min_tokens": 8},
                                 "sources": [{"label": "DGB: Stellungnahme zur Anhörung", "sha256": letter.sha256,
                                              "date": "2026-03-16"}],
                                 "targets": [{"label": "Gesetzentwurf, BT-Drs. 21/1", "sha256": law.sha256,
                                              "date": "2026-04-01"}]}))
    assert cli(root, "import", "f", str(order)) == 0


def test_a_hearing_statement_is_never_exported_in_full(root, tmp_path, capsys):
    _case_with(root, tmp_path, "bundestag-anhoerung")
    refused = tmp_path / "mit-volltext"
    assert package(root, refused, "--full-text", "S1=Erlaubnis liegt vor") != 0
    assert "not allowed for this source" in capsys.readouterr().err and not refused.exists()
    out = tmp_path / "paket"
    assert package(root, out) == 0
    everything = "".join(p.read_text(errors="ignore") for p in out.rglob("*") if p.is_file())
    assert SHARED[:60] in everything                       # the compared passage is shown
    assert "Anfangsmarke" not in everything and "Endmarke" not in everything   # the rest of the text is not
    docs = {d["key"]: d for d in json.loads((out / "freigabe.json").read_text())["documents"]}
    assert docs["S1"]["included"] == "Ausschnitte" and "file" not in docs["S1"]


def test_an_original_marked_not_for_full_disclosure_is_refused_for_any_provider(root, tmp_path, capsys):
    _case_with(root, tmp_path, "lobbyregister", {"full_text_disclosure": False})
    assert package(root, tmp_path / "paket", "--full-text", "S1=Erlaubnis liegt vor") != 0
    assert "marked as not to be passed on in full" in capsys.readouterr().err



@pytest.mark.parametrize("url", ["https://www.bundestag.de/resource/blob/1155598/stellungnahme-dgb.pdf",
                                 "https://www.bundesfinanzministerium.de/Content/DE/Gesetzestexte/x/stellungnahme.pdf"])
def test_a_protected_statement_imported_by_hand_keeps_its_full_text_ban(root, tmp_path, capsys, url):
    """A hearing or consultation statement downloaded by hand and imported with --public-url keeps the
    source's full-text ban: it is marked full_text_disclosure: false and --full-text is refused."""
    from open_intelligence.acquisition import cli as acquisition_cli
    statement = tmp_path / "stellungnahme.txt"
    statement.write_text(FAR_BEFORE + "Wir schlagen vor: " + SHARED + ". " + FAR_AFTER)
    assert acquisition_cli.main(["originals", "import", str(statement), "--public-url", url, "--json", "--actor",
                                 "tester", "--store", str(root), "--workspace", "fall"]) == 0
    stored = json.loads(capsys.readouterr().out)
    assert stored["provider"] == "local-file" and stored["metadata"]["full_text_disclosure"] is False
    law = put(root, ("Begründung. " + SHARED.replace("ergeben", "haben") + ". Ende.").encode(), "drucksache.txt", "dip")
    order = tmp_path / "order.json"
    order.write_text(json.dumps({"format": comparison.ORDER_FORMAT, "title": "Fall Handimport", "settings": {"min_tokens": 8},
                                 "sources": [{"label": "Stellungnahme (von Hand)", "sha256": stored["sha256"],
                                              "date": "2026-03-16"}],
                                 "targets": [{"label": "Gesetzentwurf, BT-Drs. 21/1", "sha256": law.sha256,
                                              "date": "2026-04-01"}]}))
    assert cli(root, "import", "f", str(order)) == 0
    refused = tmp_path / "mit-volltext"
    assert package(root, refused, "--full-text", "S1=Erlaubnis liegt vor") != 0
    assert "marked as not to be passed on in full" in capsys.readouterr().err and not refused.exists()
    out = tmp_path / "paket"
    assert package(root, out) == 0
    everything = "".join(p.read_text(errors="ignore") for p in out.rglob("*") if p.is_file())
    assert "Anfangsmarke" not in everything and "Endmarke" not in everything


def test_an_other_public_download_has_no_full_text_ban(root, tmp_path, capsys):
    from open_intelligence.acquisition import cli as acquisition_cli
    paper = tmp_path / "paper.txt"
    paper.write_text("Positionspapier")
    assert acquisition_cli.main(["originals", "import", str(paper), "--public-url", "https://example.org/paper.pdf",
                                 "--json", "--actor", "tester", "--store", str(root), "--workspace", "fall"]) == 0
    assert "full_text_disclosure" not in json.loads(capsys.readouterr().out)["metadata"]

def test_a_marked_official_original_is_exported_as_excerpts_only(root, tmp_path):
    """An official source (DIP) whose stored original is marked full_text_disclosure: false gets no
    original file and no full text page, even without --full-text."""
    statement = put(root, ("Wir schlagen vor: " + SHARED + ".").encode(), "stellungnahme.txt", "lobbyregister")
    law_text = FAR_BEFORE + "Begründung. " + SHARED.replace("ergeben", "haben") + ". " + FAR_AFTER
    record = OriginalRecord(law_text.encode(), "dip", "document", "drucksache-markiert", "https://dserver.bundestag.de/x.pdf",
                            "https://dserver.bundestag.de/x.pdf", "2026-11-23T10:00:00+00:00", "text/plain", 200,
                            {"full_text_disclosure": False})
    law = context(root, None).originals().put(record, restrictions=public_restrictions(), authority=AUTHORITY).retrieval
    order = tmp_path / "order.json"
    order.write_text(json.dumps({"format": comparison.ORDER_FORMAT, "title": "Fall markiert", "settings": {"min_tokens": 8},
                                 "sources": [{"label": "Verband: Stellungnahme", "sha256": statement.sha256,
                                              "date": "2026-01-10"}],
                                 "targets": [{"label": "Gesetzentwurf, BT-Drs. 21/9", "sha256": law.sha256,
                                              "date": "2026-02-01"}]}))
    assert cli(root, "import", "f", str(order)) == 0
    out = tmp_path / "paket"
    assert package(root, out) == 0
    docs = {d["key"]: d for d in json.loads((out / "freigabe.json").read_text())["documents"]}
    assert docs["T1"]["provider"] == "dip" and docs["T1"]["included"] == "Ausschnitte" and "file" not in docs["T1"]
    assert not (out / "originale").exists() or not any((out / "originale").iterdir())
    everything = "".join(p.read_text(errors="ignore") for p in out.rglob("*") if p.is_file())
    assert SHARED.replace("ergeben", "haben")[:50] in everything        # the compared passage is shown
    assert "Anfangsmarke" not in everything and "Endmarke" not in everything   # no full text page
    # an explicit --full-text stays refused
    assert package(root, tmp_path / "voll", "--full-text", "T1=Erlaubnis") != 0


def test_a_ban_on_an_older_copy_of_the_same_bytes_holds_for_every_copy(root, tmp_path, capsys):
    """The same original stored twice: the older copy is marked not to be passed on in full, the newer
    one is not. The ban holds for both (Weitergabe: the strictest copy decides)."""
    statement = put(root, ("Wir schlagen vor: " + SHARED + ".").encode(), "stellungnahme.txt", "lobbyregister")
    law_text = FAR_BEFORE + "Begründung. " + SHARED.replace("ergeben", "haben") + ". " + FAR_AFTER
    for retrieved_at, metadata in (("2026-11-01T10:00:00+00:00", {"full_text_disclosure": False}),
                                   ("2026-11-23T10:00:00+00:00", {})):
        record = OriginalRecord(law_text.encode(), "dip", "document", "drucksache-zweimal", "https://dserver.bundestag.de/y.pdf",
                                "https://dserver.bundestag.de/y.pdf", retrieved_at, "text/plain", 200, metadata)
        law = context(root, None).originals().put(record, restrictions=public_restrictions(), authority=AUTHORITY).retrieval
    order = tmp_path / "order.json"
    order.write_text(json.dumps({"format": comparison.ORDER_FORMAT, "title": "Fall zweimal", "settings": {"min_tokens": 8},
                                 "sources": [{"label": "Verband: Stellungnahme", "sha256": statement.sha256,
                                              "date": "2026-01-10"}],
                                 "targets": [{"label": "Gesetzentwurf, BT-Drs. 21/9", "sha256": law.sha256,
                                              "date": "2026-02-01"}]}))
    assert cli(root, "import", "f", str(order)) == 0
    assert package(root, tmp_path / "mit-volltext", "--full-text", "T1=Erlaubnis liegt vor") != 0
    assert "marked as not to be passed on in full" in capsys.readouterr().err
    out = tmp_path / "paket"
    assert package(root, out) == 0
    docs = {d["key"]: d for d in json.loads((out / "freigabe.json").read_text())["documents"]}
    assert docs["T1"]["included"] == "Ausschnitte" and "file" not in docs["T1"]


@pytest.mark.parametrize("provider, metadata", [
    ("bundestag-anhoerung", {}),                                                       # the source's terms
    ("lobbyregister", {"full_text_disclosure": False}),                                # a stored mark
    ("local-file", {"public_url": "https://www.bundestag.de/resource/blob/1/X.pdf"}),  # the website's current rule,
])                                                                                     # no mark stored (older import)
def test_a_permission_never_overrides_a_stored_or_current_ban(root, tmp_path, capsys, provider, metadata):
    _case_with(root, tmp_path, provider, metadata)
    refused = tmp_path / "mit-volltext"
    assert package(root, refused, "--full-text", "S1=Erlaubnis liegt vor") != 0
    assert "not allowed for this source" in capsys.readouterr().err and not refused.exists()
    out = tmp_path / "paket"
    assert package(root, out) == 0
    docs = {d["key"]: d for d in json.loads((out / "freigabe.json").read_text())["documents"]}
    assert docs["S1"]["included"] == "Ausschnitte" and "file" not in docs["S1"] and "permission" not in docs["S1"]


# -- K1, work package 7: where Chrome works when a report is printed (Anhang D) ---------------------

def test_what_the_browser_keeps_of_a_report_is_neither_in_the_package_nor_left_in_the_store(root, case, tmp_path,
                                                                                         fake_pdf):
    """The stand-in for Chrome leaves a file in its working directory, as Chrome leaves its history. It lies
    in the staging beside the content (checked there), so it is no part of the package and goes with the
    staging."""
    from open_intelligence.data import output
    out = tmp_path / "paket"
    assert package(root, out, "--confirm-report-origin", "--report", write_report(tmp_path)) == 0
    assert fake_pdf and not any(p.name in ("History", "chrome", "profil") for p in out.rglob("*"))
    staging = root / output.STAGING
    assert not staging.exists() or not any(p.is_dir() for p in staging.iterdir())
    assert not list(root.rglob("History"))


def _chrome_call(monkeypatch, outcome):
    """Replace the start of Chrome; returns the list of (command, environment, what TMPDIR pointed to)."""
    import subprocess
    from open_intelligence.cases import report
    calls = []

    def run(command, **options):
        environment = options["env"]
        calls.append((command, environment, os.path.realpath(environment["TMPDIR"])))
        if isinstance(outcome, BaseException):
            raise outcome
        target = next(a.split("=", 1)[1] for a in command if a.startswith("--print-to-pdf="))
        Path(target).write_bytes(outcome)
        return subprocess.CompletedProcess(command, 0, b"", b"")
    monkeypatch.setattr(report.subprocess, "run", run)
    return calls


@pytest.mark.parametrize("outcome", ["printed", "nothing usable", "timeout", "cannot start"])
def test_chrome_works_only_in_the_scratch_directory_also_when_it_fails(tmp_path, monkeypatch, outcome):
    """Profile, disk cache, crash data, Chrome's own configuration and its temporary files lie in the scratch
    directory of the staging; requests of the page are pointed at a closed local port; the short link to the
    temporary directory is removed whatever happens; the system's temporary directory gets nothing."""
    import subprocess
    import tempfile
    from open_intelligence.cases import report
    result = {"printed": b"%PDF-1.7", "nothing usable": b"<html>",
              "timeout": subprocess.TimeoutExpired("chrome", 1), "cannot start": OSError(8, "Exec format error")}[outcome]
    calls = _chrome_call(monkeypatch, result)
    scratch, page = tmp_path / "ablage" / "chrome", tmp_path / "ablage" / "inhalt" / "seite.html"
    page.parent.mkdir(parents=True)
    page.write_text("<p>Bericht</p>")
    links_before = {p.name for p in Path("/tmp").glob("oi-*")}
    system_before = set(os.listdir(tempfile.gettempdir()))
    made = report.print_pdf(page, page.with_suffix(".pdf"), chrome="/usr/bin/chrome-stand-in", scratch=scratch)
    assert made is (outcome == "printed")
    [(command, environment, temporary)] = calls
    inside = os.path.realpath(scratch)
    for flag in ("--user-data-dir=", "--disk-cache-dir=", "--crash-dumps-dir="):
        value = next(a.split("=", 1)[1] for a in command if a.startswith(flag))
        assert os.path.realpath(value).startswith(inside + os.sep), flag
    assert temporary.startswith(inside + os.sep) and len(environment["TMPDIR"]) < 30      # short: a socket lies there
    assert os.path.realpath(environment["XDG_CONFIG_HOME"]).startswith(inside + os.sep)
    assert os.path.realpath(environment["XDG_CACHE_HOME"]).startswith(inside + os.sep)
    proxy = next(a for a in command if a.startswith("--proxy-server=http://127.0.0.1:"))
    assert "--proxy-bypass-list=<-loopback>" in command and int(proxy.rsplit(":", 1)[1]) > 1023
    assert "--disable-background-networking" in command and "--disable-breakpad" in command
    assert {p.name for p in Path("/tmp").glob("oi-*")} == links_before, "the link is removed"
    assert set(os.listdir(tempfile.gettempdir())) - system_before <= {p.name for p in Path("/tmp").glob("oi-*")}


def test_a_real_chrome_prints_without_leaving_anything_outside_the_scratch_directory(tmp_path):
    """With the Chrome of this machine, if it has one (the MacBook acceptance; skipped elsewhere). The page
    names an image on the network; the PDF is made all the same."""
    from open_intelligence.cases import report
    if not report.find_chrome():
        pytest.skip("no Chrome on this machine")
    scratch, page = tmp_path / "ablage" / "chrome", tmp_path / "ablage" / "inhalt" / "seite.html"
    page.parent.mkdir(parents=True)
    page.write_text('<!doctype html><title>Bericht</title><h1>Bericht</h1><img src="http://192.0.2.1/pixel.png">')
    before = {p.name for p in Path("/tmp").glob("oi-*")} | {p.name for p in Path("/tmp").glob("*org.chromium*")}
    assert report.print_pdf(page, page.with_suffix(".pdf"), scratch=scratch, timeout=120)
    assert page.with_suffix(".pdf").read_bytes().startswith(b"%PDF") and (scratch / "profil").is_dir()
    after = {p.name for p in Path("/tmp").glob("oi-*")} | {p.name for p in Path("/tmp").glob("*org.chromium*")}
    assert after == before


# -- final review of K1 (``3cbdc84``), point 1: whose link it is ------------------------------------

def _print(tmp_path, **options):
    from open_intelligence.cases import report
    scratch, page = tmp_path / "ablage" / "chrome", tmp_path / "ablage" / "inhalt" / "seite.html"
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text("<p>Bericht</p>")
    return report.print_pdf(page, page.with_suffix(".pdf"), chrome="/usr/bin/chrome-stand-in", scratch=scratch,
                            **options)


def _names(monkeypatch, *names):
    """The random names ``print_pdf`` draws for its link, in order."""
    from open_intelligence.cases import report
    drawn = list(names)
    monkeypatch.setattr(report.secrets, "token_hex", lambda size=8: drawn.pop(0))


def test_a_link_of_someone_else_at_the_drawn_name_is_left_alone_and_another_name_is_taken(tmp_path, monkeypatch):
    """On ``3cbdc84`` a name that was taken made the print fail, and the link standing there, which this code
    had not made, was removed afterwards."""
    elsewhere = tmp_path / "fremd"
    elsewhere.mkdir()
    foreign = Path("/tmp/oi-aaaaaaaaaaaaaaaa")
    foreign.unlink(missing_ok=True)
    os.symlink(elsewhere, foreign)
    try:
        _names(monkeypatch, "aaaaaaaaaaaaaaaa", "bbbbbbbbbbbbbbbb")
        calls = _chrome_call(monkeypatch, b"%PDF-1.7")
        assert _print(tmp_path) is True
        assert foreign.is_symlink() and os.readlink(foreign) == str(elsewhere), "the foreign link stands as it was"
        [(command, environment, temporary)] = calls
        assert environment["TMPDIR"] == "/tmp/oi-bbbbbbbbbbbbbbbb" and not Path("/tmp/oi-bbbbbbbbbbbbbbbb").exists()
        assert list(elsewhere.iterdir()) == []
    finally:
        foreign.unlink(missing_ok=True)


def test_without_a_free_name_nothing_is_printed_and_nothing_is_removed(tmp_path, monkeypatch):
    taken = [Path(f"/tmp/oi-{letter * 16}") for letter in "cde"]
    for link in taken:
        link.unlink(missing_ok=True)
        os.symlink(tmp_path, link)
    try:
        _names(monkeypatch, "c" * 16, "d" * 16, "e" * 16)
        calls = _chrome_call(monkeypatch, b"%PDF-1.7")
        assert _print(tmp_path) is False and calls == []       # Chrome is not started without its own link
        assert all(link.is_symlink() and os.readlink(link) == str(tmp_path) for link in taken)
    finally:
        for link in taken:
            link.unlink(missing_ok=True)


def test_a_link_that_was_replaced_meanwhile_is_not_removed(tmp_path, monkeypatch):
    """Someone replaces the link while Chrome runs: what stands there afterwards is not this code's."""
    import subprocess
    from open_intelligence.cases import report
    other = tmp_path / "anderes"
    other.mkdir()
    _names(monkeypatch, "f" * 16)
    link = Path("/tmp/oi-" + "f" * 16)
    link.unlink(missing_ok=True)

    def run(command, **options):
        link.unlink()
        os.symlink(other, link)
        target = next(a.split("=", 1)[1] for a in command if a.startswith("--print-to-pdf="))
        Path(target).write_bytes(b"%PDF-1.7")
        return subprocess.CompletedProcess(command, 0, b"", b"")
    monkeypatch.setattr(report.subprocess, "run", run)
    try:
        assert _print(tmp_path) is True
        assert link.is_symlink() and os.readlink(link) == str(other)
    finally:
        link.unlink(missing_ok=True)


def test_an_error_while_the_link_is_removed_does_not_change_the_result(tmp_path, monkeypatch):
    """The PDF is made; removing the link fails. The result stands, and the link is left (it holds nothing)."""
    _names(monkeypatch, "9" * 16)
    link = Path("/tmp/oi-" + "9" * 16)
    link.unlink(missing_ok=True)
    _chrome_call(monkeypatch, b"%PDF-1.7")
    real = os.unlink

    def unlink(path, *more, **options):
        if str(path) == str(link):
            raise PermissionError(1, "Operation not permitted")
        return real(path, *more, **options)
    monkeypatch.setattr(os, "unlink", unlink)
    try:
        assert _print(tmp_path) is True
        assert link.is_symlink()
    finally:
        monkeypatch.setattr(os, "unlink", real)
        link.unlink(missing_ok=True)


# -- final review of K1, point 2: where the requests of the page go ---------------------------------

def test_the_port_the_page_is_pointed_at_refuses_and_cannot_be_taken_while_chrome_runs(tmp_path, monkeypatch):
    """On ``3cbdc84`` the requests went to port 9 of this machine, on the assumption that nothing listens
    there; a process that did received the addresses the page names. Now the port is one this call holds
    without listening: a connection is refused and nobody else can listen on it while Chrome runs."""
    import subprocess
    from open_intelligence.cases import report
    seen = {}

    def run(command, **options):
        port = int(next(a for a in command if a.startswith("--proxy-server=")).rsplit(":", 1)[1])
        seen["port"] = port
        probe = socket.socket()
        probe.settimeout(2)
        seen["connect"] = probe.connect_ex(("127.0.0.1", port))
        probe.close()
        other = socket.socket()
        try:
            other.bind(("127.0.0.1", port))
            other.listen(1)
            seen["taken"] = True
        except OSError:
            seen["taken"] = False
        finally:
            other.close()
        target = next(a.split("=", 1)[1] for a in command if a.startswith("--print-to-pdf="))
        Path(target).write_bytes(b"%PDF-1.7")
        return subprocess.CompletedProcess(command, 0, b"", b"")
    monkeypatch.setattr(report.subprocess, "run", run)
    assert _print(tmp_path) is True
    assert seen["port"] != 9 and seen["connect"] != 0, "a connection to the port is refused"
    assert seen["taken"] is False, "no other process can listen on the port meanwhile"
    free = socket.socket()                                      # afterwards the port is given back
    free.bind(("127.0.0.1", seen["port"]))
    free.close()
