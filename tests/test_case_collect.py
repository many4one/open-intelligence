"""Collecting a case from DIP and the Lobbyregister (scripted responses, no network),
the markers on passages, and the case database migration."""

import json
import re
import sqlite3
import urllib.parse

import pytest

from open_intelligence.documents import source_text
from open_intelligence.acquisition import lobbyregister
from open_intelligence.cases import cli as case_cli, collect as case_collect
from open_intelligence.cases.store import CaseStore, FoundBy
from open_intelligence.cli_common import context
from open_intelligence.comparison import run as comparison
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import OperatorAuthority
from open_intelligence.data.scope import WorkspaceRegistry

READER = OperatorAuthority("tester", "open-source-research", frozenset({Operation.READ}), "test")


class FakeResponse:
    def __init__(self, status, body, headers):
        self.status, self._body = status, body
        self.headers = {k.lower(): v for k, v in headers.items()} | {"content-length": str(len(body))}

    def read(self, size):
        chunk, self._body = self._body[:size], self._body[size:]
        return chunk

    def close(self):
        pass

PROPOSAL = ("im Fall von durch die Übertragungsnetzbetreiber veranlassten netz- und systembedingten Maßnahmen "
            "sowie im Fall von regulatorisch vorgeschriebenen Schwarzstart- und Betriebsversuchen")
DRAFT = ("§ 12 Ausgleich. Die Übertragungsnetzbetreiber zahlen den Anlagenbetreibern die Vergütung für die Vorhaltung "
         "elektrischer Leistung monatlich aus und veröffentlichen die Höhe auf der Internetplattform.")
COMMITTEE = DRAFT + " Dies gilt auch " + PROPOSAL.replace("Übertragungsnetzbetreiber", "Netzbetreiber") + "."
STATEMENT = ("Wir schlagen vor, § 12 wie folgt zu ergänzen: Dies gilt auch " + PROPOSAL + ". Zur Begründung: "
             "Die Übertragungsnetzbetreiber zahlen den Anlagenbetreibern die Vergütung für die Vorhaltung elektrischer "
             "Leistung monatlich aus und veröffentlichen die Höhe auf der Internetplattform.")
MINISTRY = "https://www.bundeswirtschaftsministerium.de"
DRAFT_URL = MINISTRY + "/Redaktion/DE/Downloads/Gesetz/2026/entwurf.pdf?__blob=publicationFile&v=2"
LINKED = MINISTRY + "/Redaktion/DE/Downloads/Gesetz/2026/entwurf-volltext.pdf?__blob=publicationFile&v=3"
LINKED_PDFS = {LINKED: b"%PDF-1.4 linked draft",
               MINISTRY + "/Redaktion/DE/Downloads/Gesetz/2026/anlage.pdf": b"%PDF-1.4 annex"}


def drucksache(doc_id, number, publisher, date, title="Entwurf eines Gesetzes zur Sicherung der Versorgungssicherheit"):
    return {"id": doc_id, "dokumentnummer": number, "herausgeber": publisher, "datum": date, "titel": title,
            "drucksachetyp": "Gesetzentwurf", "aktualisiert": f"{date}T10:00:00+02:00", "fundstelle": {}}


def position(doc_id, number, name, chamber, date):
    return {"id": f"9{doc_id}", "vorgangsposition": name, "zuordnung": chamber, "datum": date,
            "fundstelle": {"dokumentart": "Drucksache", "dokumentnummer": number, "id": doc_id}}


DOCS = {"1": (drucksache("1", "293/26", "BR", "2026-05-15"), DRAFT),
        "2": (drucksache("2", "21/6998", "BT", "2026-07-08"), COMMITTEE),
        "3": (drucksache("3", "21/6563", "BT", "2026-06-18"), "Stellungnahme des Bundesrates und Gegenäußerung.")}
POSITIONS = [position("1", "293/26", "Gesetzentwurf", "BR", "2026-05-15"),
             position("3", "21/6563", "Unterrichtung über Stellungnahme des BR und Gegenäußerung der BRg", "BT",
                      "2026-06-18"),
             position("2", "21/6998", "Beschlussempfehlung und Bericht", "BT", "2026-07-08")]
PROCEDURE = {"id": "334922", "titel": "Gesetz zur Sicherung der Versorgungssicherheit Strom",
             "abstract": "Gesetz zur Sicherung (<strong>Strom-Versorgungssicherheits- und Kapazitätengesetz "
                         "</strong>&ndash; StromVKG) als Art. 1 der Vorlage"}


def entry(number, name, projects, statements):
    return {"registerNumber": number, "lobbyistIdentity": {"name": name},
            "registerEntryDetails": {"version": 3, "detailsPageUrl": f"https://www.lobbyregister.bundestag.de/{number}"},
            "accountDetails": {"lastUpdateDate": "2026-06-01T00:00:00"},
            "regulatoryProjects": {"regulatoryProjects": projects}, "statements": {"statements": statements},
            "sourceDate": "2026-11-17T10:00:00"}


ENTRIES = {
    # names the bill's printed matter, one statement with text, one without
    "R000001": entry("R000001", "Netz GmbH", [
        {"regulatoryProjectNumber": "RV0000001", "title": "Kapazitätsmarkt",
         "printedMatters": [{"printingNumber": "293/26"}],
         "draftBill": {"title": "Entwurf eines Gesetzes zur Sicherung", "publicationDate": "2026-04-27",
                       "leadingMinistries": [{"shortTitle": "BMWE", "url": "https://www.bmwk.de/home.html",
                                              "draftBillProjectUrl": MINISTRY + "/Artikel/entwurf.html",
                                              "draftBillDocumentUrl": DRAFT_URL},
                                             {"shortTitle": "XX", "url": MINISTRY + "/",
                                              "draftBillDocumentUrl": "https://elsewhere.example/entwurf.pdf"}]}},
        {"regulatoryProjectNumber": "RV0000002", "title": "Etwas anderes"}], [
        {"statementNumber": "SG1", "regulatoryProjectNumber": "RV0000001", "text": {"text": STATEMENT},
         "pdfUrl": "https://www.lobbyregister.bundestag.de/sg1.pdf",
         "recipientGroups": [{"sendingDate": "2026-06-09"}, {"sendingDate": "2026-06-01"}]},
        {"statementNumber": "SG2", "regulatoryProjectNumber": "RV0000001", "text": {}},
        {"statementNumber": "SG3", "regulatoryProjectNumber": "RV0000002", "text": {"text": "anderes Thema"}}]),
    # only the title of its project names the law
    "R000002": entry("R000002", "Verband", [{"regulatoryProjectNumber": "RV0000003",
                                             "title": "StromVKG umsetzen"}], []),
    # found by the search but about something else
    "R000003": entry("R000003", "Fremd", [{"regulatoryProjectNumber": "RV0000004", "title": "Wärmeplanung"}], []),
}
# names neither printed matter nor law, only the topic in its description; the same paper as SG1
TOPICAL = entry("R000004", "Gleichverband", [
    {"regulatoryProjectNumber": "RV0000005", "title": "Strommarkt",
     "description": "Wir setzen uns für mehr Versorgungssicherheit ein."},
    {"regulatoryProjectNumber": "RV0000006", "title": "Tabaksteuer",
     "description": "Auch die Versorgungssicherheit mit Tabak zählt."}], [
    {"statementNumber": "SG4", "regulatoryProjectNumber": "RV0000005", "text": {"text": STATEMENT},
     "recipientGroups": [{"sendingDate": "2026-06-02"}]},
    {"statementNumber": "SG5", "regulatoryProjectNumber": "RV0000005", "text": {"text": "Nachtrag zum Strommarkt."},
     "recipientGroups": [{"sendingDate": "2026-07-01"}]},
    {"statementNumber": "SG6", "regulatoryProjectNumber": "RV0000006", "text": {"text": "Zur Tabaksteuer."},
     "recipientGroups": [{"sendingDate": "2026-05-01"}]}])


class Server:
    """Answers by path and query, like the three official interfaces."""

    def __init__(self):
        self.urls = []
        self.draft_html = False

    def __call__(self, url, headers, timeout):
        self.urls.append(url)
        parts = urllib.parse.urlsplit(url)
        query = urllib.parse.parse_qs(parts.query)
        path = parts.path
        if parts.hostname == "search.dip.bundestag.de":
            assert headers.get("Authorization") == "ApiKey dip-test"
            if path.endswith("/vorgang/334922"):
                return self.json(PROCEDURE)
            if path.endswith("/vorgangsposition"):
                return self.json({"numFound": len(POSITIONS), "documents": POSITIONS})
            if path.endswith("/drucksache"):
                docs = [DOCS[i][0] for i in query["f.id"]]
                return self.json({"numFound": len(docs), "documents": docs})
            kind, doc_id = path.rsplit("/", 2)[-2:]
            if kind == "drucksache":
                return self.json(DOCS[doc_id][0])
            if kind == "drucksache-text":
                return self.json({**DOCS[doc_id][0], "text": DOCS[doc_id][1]})
        if parts.hostname == "api.lobbyregister.bundestag.de":
            assert headers.get("Authorization") == "ApiKey lobby-test"
            if path.endswith("/registerentries"):
                results = (list(ENTRIES.values()) if query["q"][0] in ("293/26", "StromVKG")
                           else [TOPICAL] if query["q"][0] == "Versorgungssicherheit" else [])
                return self.json({"results": results, "totalResultCount": len(results)})
            number = path.rsplit("/", 1)[-1]
            return self.json(TOPICAL if number == "R000004" else ENTRIES[number])
        if url == DRAFT_URL:
            if self.draft_html:  # a landing page instead of the PDF
                page = self.draft_html if isinstance(self.draft_html, bytes) else b"<!doctype html><title>RefE</title>"
                return FakeResponse(200, page, {"Content-Type": "text/html; charset=utf-8"})
            return FakeResponse(200, b"%PDF-1.4 draft", {"Content-Type": "application/pdf"})
        if url in LINKED_PDFS:
            return FakeResponse(200, LINKED_PDFS[url], {"Content-Type": "application/pdf"})
        raise AssertionError(f"unexpected request: {url}")

    @staticmethod
    def json(payload):
        return FakeResponse(200, json.dumps(payload).encode(), {"Content-Type": "application/json"})


@pytest.fixture
def server(monkeypatch):
    server = Server()
    monkeypatch.setattr(case_cli, "TRANSPORT", server)
    monkeypatch.setenv("DIP_API_KEY", "dip-test")
    monkeypatch.setenv("LOBBYREGISTER_API_KEY", "lobby-test")
    return server


@pytest.fixture
def root(tmp_path):
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("fall", actor="tester", purpose="test", protection="standard")
    return root


def cli(root, *argv):
    return case_cli.main([*argv, "--actor", "tester", "--store", str(root), "--workspace", "fall"])


# --- register structure -----------------------------------------------------------------------------------------

def test_regulatory_matches_prefer_printed_matter_and_fall_back_to_titles():
    matches = lobbyregister.regulatory_matches(ENTRIES["R000001"], printed_matters={"293/26"}, titles=("stromvkg",))
    assert [(m["number"], m["match"]) for m in matches] == [("RV0000001", "printed-matter")]
    titled = lobbyregister.regulatory_matches(ENTRIES["R000002"], printed_matters={"293/26"}, titles=("StromVKG",))
    assert [(m["number"], m["match"]) for m in titled] == [("RV0000003", "title")]
    assert lobbyregister.regulatory_matches(ENTRIES["R000003"], printed_matters={"293/26"}, titles=("StromVKG",)) == []


def test_a_topic_only_counts_when_nothing_stronger_matches():
    assert lobbyregister.regulatory_matches(TOPICAL, printed_matters={"293/26"}, titles=("StromVKG",)) == []
    found = lobbyregister.regulatory_matches(TOPICAL, printed_matters={"293/26"}, titles=("StromVKG",),
                                             topics=("versorgungssicherheit",))
    assert [f["match"] for f in found] == ["topic", "topic"]
    assert "versorgungssicherheit" in found[0]["evidence"]
    strong = lobbyregister.regulatory_matches(ENTRIES["R000001"], printed_matters={"293/26"},
                                              topics=("Kapazitätsmarkt",))
    assert [(m["number"], m["match"]) for m in strong] == [("RV0000001", "printed-matter")]


def test_statements_belong_to_their_projects():
    found = lobbyregister.statements_for(ENTRIES["R000001"], {"RV0000001"})
    assert [(i, s["statementNumber"]) for i, s in found] == [(0, "SG1"), (1, "SG2")]


def test_draft_bills_only_on_the_ministry_host_the_register_names():
    drafts = case_collect.draft_bills(ENTRIES["R000001"], {"RV0000001"})
    assert [d["url"] for d in drafts] == [DRAFT_URL]
    assert drafts[0]["date"] == "2026-04-27" and drafts[0]["ministry"] == "BMWE"


def test_law_terms_come_from_the_dip_abstract():
    assert case_collect.law_terms(PROCEDURE) == ("Strom-Versorgungssicherheits- und Kapazitätengesetz", "StromVKG")


# Titles and abstracts as DIP gives them (procedures 326693, 329543, 326804, 325529, 326699).
@pytest.mark.parametrize("procedure, expected", [
    ({"titel": "Gesetz zur Förderung privater Investitionen und des Finanzstandorts (Standortfördergesetz - StoFöG)",
      "abstract": "Förderung des Wirtschaftswachstums …"},
     ("Standortfördergesetz", "StoFöG")),
    ({"titel": "Gesetz zur Reform der steuerlich geförderten privaten Altersvorsorge (Altersvorsorgereformgesetz)",
      "abstract": "Schaffung eines effizienten Angebots …"},
     ("Altersvorsorgereformgesetz",)),
    ({"titel": "Gesetz zur Umsetzung der Richtlinie (EU) 2024/1619 … und zur Entlastung der Kreditinstitute von Bürokratie "
               "(Bankenrichtlinienumsetzungs- und Bürokratieentlastungsgesetz - BRUBEG)", "abstract": ""},
     ("Bankenrichtlinienumsetzungs- und Bürokratieentlastungsgesetz", "BRUBEG")),
    ({"titel": "Gesetz zur Umsetzung der Richtlinie (EU) 2023/2225 über Verbraucherkreditverträge",
      "abstract": "Umsetzung der EU-Verbraucherkreditrichtlinie …; Gesetz zur Aufsicht über Verbraucherkredite "
                  "(Absatzfinanzierungsaufsichtsgesetz – AbsFinAG)"},
     ("Absatzfinanzierungsaufsichtsgesetz", "AbsFinAG")),
    ({"titel": "Gesetz zur Umsetzung der Richtlinien (EU) 2025/1 und (EU) 2025/2 … für Versicherungsunternehmen "
               "(Versicherungs-Sanierungs-Abwicklungs-und-Aufsichtsänderungs-Gesetz - VSAAG)", "abstract": ""},
     ("Versicherungs-Sanierungs-Abwicklungs-und-Aufsichtsänderungs-Gesetz", "VSAAG")),
    ({"titel": "Gesetz zur Umsetzung der Richtlinie (EU) 2024/1174 … (EU) Nr. 806/2014 im Hinblick auf Eigenmittel",
      "abstract": "Änderung und Einfügung versch. §§ Sanierungs- und Abwicklungsgesetz"},
     ()),
])
def test_law_terms_come_from_the_dip_title_and_abstract(procedure, expected):
    assert case_collect.law_terms(procedure) == expected


# --- collect, confirm, compare ----------------------------------------------------------------------------------

def test_collect_proposes_versions_statements_and_entries_then_compares(root, tmp_path, server, capsys):
    assert cli(root, "create", "f", "--title", "StromVKG", "--anchor", "dip-vorgang:334922") == 0
    assert cli(root, "collect", "f", "--dip-vorgang", "334922") == 0
    out = capsys.readouterr().out
    assert "2 entries refer to the law" in out and "1 draft bill(s) named in the register, not downloaded" in out
    assert DRAFT_URL not in server.urls  # nothing from the ministry without --draft-bill
    members = CaseStore(context(root, "fall")).members("f")
    assert all(m.status == "proposed" for m in members)
    roles = {m.label: m.role for m in members}
    assert roles["Gesetzentwurf, BR-Drs. 293/26 (2026-05-15)"] == "target"
    assert roles["Beschlussempfehlung und Bericht, BT-Drs. 21/6998 (2026-07-08)"] == "target"
    assert roles["Unterrichtung über Stellungnahme des BR und Gegenäußerung der BRg, BT-Drs. 21/6563 (2026-06-18)"] \
        == "hint"
    statement = next(m for m in members if m.role == "source")
    assert statement.pointer == "/statements/statements/0/text/text"
    assert statement.found_by.get("date") == "2026-06-01" and statement.found_by.get("match") == "printed-matter"
    assert "SG2" in next(m.label for m in members if "kein Text" in m.label)
    assert not any("SG3" in m.label or "Fremd" in m.label for m in members)
    titled = next(m for m in members if "Verband" in m.label)
    assert titled.role == "hint" and titled.found_by.get("match") == "title"

    # a second run adds nothing and stores nothing new
    assert cli(root, "collect", "f", "--dip-vorgang", "334922") == 0
    assert "added as proposed: nothing new" in capsys.readouterr().out

    assert cli(root, "confirm", "f", "--role", "source", "--match", "title") != 0  # no such source: nothing named
    assert cli(root, "confirm", "f", "--role", "source") == 0
    assert cli(root, "confirm", "f", "--role", "target") == 0
    out_dir = tmp_path / "ansicht"
    assert cli(root, "compare", "f", "--out", str(out_dir)) == 0
    record = json.loads((out_dir / "ergebnis.json").read_text())
    later = [m for p in record["pairs"] for m in p["matches"] if m["new_vs_earlier"]]
    assert len(later) == 1 and later[0]["equal_tokens"] >= 15
    index = (out_dir / "index.html").read_text()
    assert "Wortlaut, der erst in einer späteren Fassung erscheint" in index and "Vorlage älter" in index
    pair = next(path for path in out_dir.glob("paar-S1-T2.html"))
    assert "neu gegenüber früheren Fassungen" in pair.read_text()


def test_a_topic_term_proposes_candidates_and_every_search_is_recorded(root, tmp_path, server, capsys):
    assert cli(root, "create", "f", "--title", "StromVKG") == 0
    assert cli(root, "collect", "f", "--dip-vorgang", "334922", "--topic-term", "Versorgungssicherheit") == 0
    cases = CaseStore(context(root, "fall"))
    candidate = next(m for m in cases.members("f") if "SG4" in m.label)
    assert candidate.role == "source" and candidate.status == "proposed" and candidate.found_by.get("match") == "topic"
    assert candidate.label == "Gleichverband: Stellungnahme 2026-06-02 (SG4)"  # the state is not in the name
    entry_hint = next(m for m in cases.members("f") if m.label == "Lobbyregister R000004: Gleichverband")
    assert entry_hint.found_by.get("match") == "topic"
    searches = {s["query"]: s for s in cases.searches("f")}
    assert set(searches) == {"21/6998", "293/26", "Strom-Versorgungssicherheits- und Kapazitätengesetz", "StromVKG",
                             "Versorgungssicherheit"}
    assert (searches["293/26"]["found"], searches["293/26"]["taken"]) == (3, 3)
    assert searches["Versorgungssicherheit"]["found"] == 1 and not any(s["note"] for s in searches.values())

    # only what the law's printed matter found is confirmed; the topic candidate stays to confirm
    assert cli(root, "confirm", "f", "--role", "source", "--match", "printed-matter") == 0
    capsys.readouterr()
    page = tmp_path / "abdeckung.html"
    assert cli(root, "coverage", "f", "--out", str(page)) == 0
    out = capsys.readouterr().out
    assert "Ausgewertet: 1" in out and "Zu bestätigen: 1" in out and "Ohne Stellungnahme zum Vorhaben: 1" in out
    assert "R000001  Netz GmbH  (printed-matter; 1 ausgewertet, 0 zu bestätigen, 0 verworfen, 1 ohne Text)" in out
    assert "'293/26': 3 Treffer, 3 angesehen" in out
    html = page.read_text()
    assert "Gleichverband" in html and "Netz GmbH" in html and STATEMENT[:40] not in html  # labels, no texts
    assert cli(root, "coverage", "f", "--json") == 0
    cov = json.loads(capsys.readouterr().out)
    [same] = cov["same_text"]  # SG1 and SG4 are the same paper under two register entries
    assert sorted(re.search(r"\((SG\d)\)", s["label"]).group(1) for s in same) == ["SG1", "SG4"]
    assert {r["name"]: r["group"] for r in cov["organisations"]} == {
        "Netz GmbH": "compared", "Gleichverband": "proposed", "Verband": "no_statement"}


def test_a_cut_off_search_is_reported_and_recorded(root, server, capsys):
    assert cli(root, "create", "f", "--title", "StromVKG") == 0
    assert cli(root, "collect", "f", "--dip-vorgang", "334922", "--max-entries", "1") == 0
    out = capsys.readouterr().out
    assert "Lobbyregister search '293/26': 3 hits, only 1 looked at (raise --max-entries)" in out
    cut = [s for s in CaseStore(context(root, "fall")).searches("f") if s["note"] == "cut off"]
    assert [(s["query"], s["found"], s["taken"]) for s in cut] == [("293/26", 3, 1), ("StromVKG", 3, 1)]
    assert cli(root, "coverage", "f") == 0
    assert "3 Treffer, 1 angesehen – abgeschnitten" in capsys.readouterr().out


def test_coverage_of_a_case_collected_before_searches_were_recorded(root, server, capsys):
    assert cli(root, "create", "f", "--title", "StromVKG") == 0
    assert cli(root, "coverage", "f") == 0
    out = capsys.readouterr().out
    assert "keine protokolliert" in out and "Anhörungen im Bundestag" in out


def test_collect_downloads_named_draft_bill_as_first_version(root, server, capsys):
    assert cli(root, "create", "f", "--title", "StromVKG") == 0
    assert cli(root, "collect", "f", "--dip-vorgang", "334922", "--draft-bill") == 0
    assert DRAFT_URL in server.urls and "elsewhere.example" not in " ".join(server.urls)
    cases = CaseStore(context(root, "fall"))
    draft = next(m for m in cases.members("f") if m.found_by.method == "lobbyregister-draft-bill")
    assert draft.role == "target" and draft.found_by.get("date") == "2026-04-27"
    assert cli(root, "confirm", "f", "--role", "target") == 0
    assert cli(root, "confirm", "f", "--role", "source") == 0
    order = cases.order("f", workspace="fall")
    assert [t["date"] for t in order["targets"]] == ["2026-04-27", "2026-05-15", "2026-07-08"]
    assert [t["kind"] for t in order["targets"]] == ["referentenentwurf", "gesetzentwurf", "beschlussempfehlung"]


def test_a_draft_bill_that_is_not_a_pdf_is_not_stored_or_added(root, server, capsys):
    server.draft_html = True
    assert cli(root, "create", "f", "--title", "StromVKG") == 0
    cli(root, "collect", "f", "--dip-vorgang", "334922", "--draft-bill")
    captured = capsys.readouterr()
    assert "not a PDF" in captured.out + captured.err
    members = CaseStore(context(root, "fall")).members("f")
    assert not any(m.found_by.method == "lobbyregister-draft-bill" for m in members)


def landing_page(*links):
    anchors = "".join(f'<a href="{href}">Download</a>' for href in links)
    return f"<!doctype html><html><body><nav><a href='/home.html'>Start</a></nav>{anchors}</body></html>".encode()


def draft_members(root):
    return [m for m in CaseStore(context(root, "fall")).members("f") if m.found_by.method == "lobbyregister-draft-bill"]


def test_a_landing_page_with_one_pdf_link_on_the_same_host_stores_the_pdf(root, server, capsys):
    # the register names the ministry's page, as BMJV does; the page links the PDF relatively
    server.draft_html = landing_page("entwurf-volltext.pdf?__blob=publicationFile&amp;v=3",
                                     "entwurf-volltext.pdf?__blob=publicationFile&amp;v=3#seite2")
    assert cli(root, "create", "f", "--title", "StromVKG") == 0
    assert cli(root, "collect", "f", "--dip-vorgang", "334922", "--draft-bill") == 0
    assert server.urls.count(LINKED) == 1
    [draft] = draft_members(root)
    assert draft.role == "target" and draft.link == LINKED
    assert DRAFT_URL in draft.found_by.get("detail") and "linked" in draft.found_by.get("detail")
    holder, retrieval = source_text.find_by_sha(context(root, "fall"), READER, draft.sha256)
    record, content = holder.read(retrieval.retrieval_id, authority=READER)
    assert content == LINKED_PDFS[LINKED] and retrieval.source_url == LINKED
    assert DRAFT_URL in record.metadata["redirects"]


@pytest.mark.parametrize("links, message", [
    ((), "no PDF link"),
    (("entwurf-volltext.pdf", "anlage.pdf"), "several PDF links"),
    (("https://elsewhere.example/entwurf.pdf",), "no PDF link"),  # never followed to another host
])
def test_a_landing_page_without_exactly_one_pdf_link_stores_nothing(root, server, capsys, links, message):
    server.draft_html = landing_page(*links)
    assert cli(root, "create", "f", "--title", "StromVKG") == 0
    cli(root, "collect", "f", "--dip-vorgang", "334922", "--draft-bill")
    captured = capsys.readouterr()
    output = captured.out + captured.err
    assert "not a PDF" in output and message in output
    if len(links) > 1:
        assert MINISTRY + "/Redaktion/DE/Downloads/Gesetz/2026/anlage.pdf" in output
    assert not any(url in LINKED_PDFS or "elsewhere" in url for url in server.urls)
    assert draft_members(root) == []


def test_draft_bill_from_stored_entries_without_register_requests(root, server, capsys):
    assert cli(root, "create", "f", "--title", "StromVKG") == 0
    assert cli(root, "collect", "f", "--dip-vorgang", "334922") == 0
    server.urls.clear()
    assert cli(root, "collect", "f", "--dip-vorgang", "334922", "--no-lobbyregister", "--draft-bill") == 0
    assert DRAFT_URL in server.urls
    assert not any("lobbyregister" in url for url in server.urls)
    members = CaseStore(context(root, "fall")).members("f")
    assert any(m.found_by.method == "lobbyregister-draft-bill" for m in members)


def test_a_failing_register_entry_does_not_end_the_collection(root, server, monkeypatch, capsys):
    original = Server.__call__

    def flaky(self, url, headers, timeout):
        if url.endswith("/registerentries/R000002"):
            raise TimeoutError("simulated slow register")
        return original(self, url, headers, timeout)
    monkeypatch.setattr(Server, "__call__", flaky)
    assert cli(root, "create", "f", "--title", "StromVKG") == 0
    assert cli(root, "collect", "f", "--dip-vorgang", "334922") == 3  # partial
    captured = capsys.readouterr()
    assert "Lobbyregister entry R000002" in captured.err
    labels = [m.label for m in CaseStore(context(root, "fall")).members("f")]
    assert any("Netz GmbH" in label for label in labels) and not any("Verband" in label for label in labels)


def test_collect_without_keys_is_a_usage_error(root, monkeypatch, capsys):
    monkeypatch.delenv("DIP_API_KEY", raising=False)
    assert cli(root, "create", "f", "--title", "T") == 0
    assert cli(root, "collect", "f", "--dip-vorgang", "334922") == 2
    assert "DIP_API_KEY" in capsys.readouterr().err


def test_delete_keeps_the_originals(root, server, capsys):
    assert cli(root, "create", "f", "--title", "T") == 0
    assert cli(root, "collect", "f", "--dip-vorgang", "334922", "--no-lobbyregister") == 0
    originals = context(root, "fall").originals()
    stored = len(originals.list(authority=READER))
    assert stored > 0
    assert cli(root, "delete", "f") == 0
    assert "stored originals are kept" in capsys.readouterr().out
    assert CaseStore(context(root, "fall")).list() == []
    assert len(originals.list(authority=READER)) == stored


# --- markers on passages ------------------------------------------------------------------------------------------

def test_new_wording_is_only_new_when_absent_from_earlier_versions():
    documents = [{"key": "S1", "role": "source", "text": STATEMENT},
                 {"key": "S2", "role": "source", "text": "Abweichend davon: " + DRAFT},
                 {"key": "T1", "role": "target", "text": DRAFT},
                 {"key": "T2", "role": "target", "text": COMMITTEE}]
    pairs = {(p["source"], p["target"]): p for p in comparison.compare(documents, min_tokens=8)}
    assert all(m["new_vs_earlier"] is None for m in pairs[("S1", "T1")]["matches"])
    flags = sorted(m["new_vs_earlier"] for m in pairs[("S1", "T2")]["matches"])
    assert flags == [False, True]  # the quoted draft sentence is old, the proposal is new
    assert pairs[("S1", "T2")]["summary"]["new_passages"] == 1
    shared = [m["sources_sharing"] for m in pairs[("S2", "T2")]["matches"]]
    assert shared == [2]  # the draft sentence is matched by both sources


def test_order_items_accept_pointer_and_date(tmp_path):
    path = tmp_path / "o.json"
    good = {"format": comparison.ORDER_FORMAT, "title": "T",
            "sources": [{"label": "S", "sha256": "a" * 64, "json_pointer": "/a/0", "date": "2026-01-02"}],
            "targets": [{"label": "T", "sha256": "b" * 64}]}
    path.write_text(json.dumps(good))
    assert comparison.load_order(path)["sources"][0]["json_pointer"] == "/a/0"
    for bad in ({"json_pointer": "a/0"}, {"date": "2.1.2026"}):
        path.write_text(json.dumps({**good, "sources": [{"label": "S", "sha256": "a" * 64, **bad}]}))
        with pytest.raises(comparison.OrderError):
            comparison.load_order(path)


def test_json_pointer_reads_one_field():
    class Retrieval:
        content_type = "application/json"
        retrieval_id = "0123456789abcdef"
    content = json.dumps({"statements": {"statements": [{"text": {"text": "erste"}}, {"text": {"text": "a/b"}}]}})
    assert source_text.text_of(Retrieval(), content.encode(), "/statements/statements/1/text/text")[0] == "a/b"
    with pytest.raises(source_text.OriginalError, match="no text"):
        source_text.text_of(Retrieval(), content.encode(), "/statements/statements/5/text/text")


# --- database migration ---------------------------------------------------------------------------------------------

def test_version_1_database_is_migrated_with_ids_and_values(root):
    path = context(root, "fall").directory / "cases.sqlite3"
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE cases (name TEXT PRIMARY KEY, title TEXT NOT NULL, question TEXT NOT NULL DEFAULT '',
            anchor TEXT NOT NULL DEFAULT '', min_tokens INTEGER, created_at TEXT NOT NULL, created_by TEXT NOT NULL);
        CREATE TABLE members (id INTEGER PRIMARY KEY AUTOINCREMENT, case_name TEXT NOT NULL REFERENCES cases(name)
            ON DELETE CASCADE, sha256 TEXT NOT NULL, retrieval_id TEXT NOT NULL, role TEXT NOT NULL CHECK (role IN
            ('source', 'target', 'hint')), label TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', link TEXT NOT NULL
            DEFAULT '', found_by TEXT NOT NULL, status TEXT NOT NULL CHECK (status IN ('proposed', 'confirmed')),
            added_at TEXT NOT NULL, added_by TEXT NOT NULL, UNIQUE (case_name, sha256, role));
        INSERT INTO cases VALUES ('alt', 'Alter Fall', '', '', 12, '2026-11-17T00:00:00+00:00', 'tester');
        INSERT INTO members VALUES (7, 'alt', 'ab', 'r1', 'source', 'Brief', '', '', '{"method": "manual"}',
            'confirmed', '2026-11-17T00:00:00+00:00', 'tester');
        PRAGMA user_version = 1;""")
    db.close()
    cases = CaseStore(context(root, "fall"))
    [member] = cases.members("alt")
    assert (member.id, member.label, member.pointer, member.status) == (7, "Brief", "", "confirmed")
    assert sqlite3.connect(path).execute("PRAGMA user_version").fetchone()[0] == 6


def test_a_draft_bill_of_another_law_is_a_hint_not_a_version(root, server, monkeypatch, capsys):
    # A register entry named the Rentenpaket II draft for the Altersvorsorgereform (pilot BdB)
    project = ENTRIES["R000001"]["regulatoryProjects"]["regulatoryProjects"][0]
    monkeypatch.setitem(project, "draftBill", {**project["draftBill"],
                        "title": "Entwurf eines Gesetzes zur Stabilisierung des Rentenniveaus und zum Aufbau eines "
                                 "Generationenkapitals für die gesetzliche Rentenversicherung"})
    assert cli(root, "create", "f", "--title", "StromVKG") == 0
    assert cli(root, "collect", "f", "--dip-vorgang", "334922", "--draft-bill") == 0
    [draft] = draft_members(root)
    assert draft.role == "hint" and "Titel" in draft.found_by.get("detail")
    assert cli(root, "confirm", "f", "--role", "target") == 0
    assert all(m.found_by.method != "lobbyregister-draft-bill"
               for m in CaseStore(context(root, "fall")).members("f") if m.role == "target")


def test_draft_titles_fit_the_procedure_by_a_shared_word():
    assert case_collect.title_fits("Entwurf eines Gesetzes zur Sicherung", PROCEDURE["titel"])
    assert not case_collect.title_fits(
        "Gesetz zur Stabilisierung des Rentenniveaus und zum Aufbau eines Generationenkapitals",
        "Gesetz zur Reform der steuerlich geförderten privaten Altersvorsorge (Altersvorsorgereformgesetz)")
    assert case_collect.title_fits("", PROCEDURE["titel"])  # no title: no evidence against it


def test_same_papers_are_grouped_and_a_part_of_a_longer_paper_is_named():
    from open_intelligence.cases import coverage
    joint = " ".join(f"Forderung {i} betrifft die Regel {i} des Entwurfs und ihre Begründung" for i in range(40))
    letter = " ".join(f"Anschreiben Absatz {i}: unser Verband bittet um Beachtung von Punkt {i}" for i in range(30))
    other = " ".join(f"Ein ganz anderes Papier über Wärme {i} und Netze {i} im Jahr" for i in range(40))
    groups, contained = coverage._same_text({1: joint, 2: joint + " Ende.", 3: letter + joint, 4: other})
    assert groups == [[1, 2]]                       # the same paper under two entries
    [(shorter, longer, share)] = contained          # the joint paper with a long cover letter
    assert shorter in (1, 2) and longer == 3 and share >= coverage.CONTAINED


def test_register_statements_are_reviewed_by_regulatory_project(root, tmp_path, server, capsys):
    assert cli(root, "create", "f", "--title", "StromVKG") == 0
    assert cli(root, "collect", "f", "--dip-vorgang", "334922", "--topic-term", "Versorgungssicherheit") == 0
    capsys.readouterr()
    cases = CaseStore(context(root, "fall"))
    ids = {m.found_by.get("statement"): m.id for m in cases.members("f") if m.found_by.get("statement")}

    # open groups first, each with organisation, title and papers
    assert cli(root, "projects", "f") == 0
    listed = capsys.readouterr().out
    assert "RV0000005" in listed and "Gleichverband" in listed and "Strommarkt" in listed
    assert "RV0000006" in listed and "RV0000001" in listed  # the law's own group is open as well

    # without --yes only a preview: the group with every paper and date, nothing changes
    assert cli(root, "project", "f", "RV0000005", "--confirm", "--except", "SG5") == 0
    out = capsys.readouterr().out
    assert "Organisation: Gleichverband (R000004)" in out and "Beschreibung (Selbstangabe): Wir setzen" in out
    assert "2026-06-02  SG4" in out and "2026-07-01  SG5" in out
    assert "Vorschau: 1 Papier(e) würden bestätigt: SG4" in out and "ausgenommen, bleiben wie sie sind: SG5 (offen)" in out
    assert "Nichts geändert" in out
    assert all(m.status == "proposed" for m in cases.members("f") if m.id in (ids["SG4"], ids["SG5"]))

    # confirmed with one paper excepted: SG4 is compared, SG5 stays open, the group stays open
    assert cli(root, "project", "f", "RV0000005", "--confirm", "--except", "SG5", "--yes",
               "--note", "betrifft das Gesetz") == 0
    assert "1 Papier(e) bestätigt: SG4" in capsys.readouterr().out
    status = {m.id: m.status for m in cases.members("f")}
    assert status[ids["SG4"]] == "confirmed" and status[ids["SG5"]] == "proposed"
    review = cases.reviews("f")[ids["SG4"]]
    assert (review["decision"], review["project"], review["note"], review["decided_by"]) == (
        "confirmed", "RV0000005", "betrifft das Gesetz", "tester")
    assert ids["SG5"] not in cases.reviews("f")

    # a project about another law is rejected as a whole and no longer open
    assert cli(root, "project", "f", "RV0000006", "--reject", "--yes") == 0
    assert "1 Papier(e) verworfen: SG6" in capsys.readouterr().out
    assert cases.reviews("f")[ids["SG6"]]["decision"] == "rejected"
    assert cli(root, "projects", "f") == 0
    listed = capsys.readouterr().out
    assert "RV0000006" not in listed and "RV0000005" in listed  # SG5 still open
    assert cli(root, "projects", "f", "--all") == 0
    assert "RV0000006" in capsys.readouterr().out

    # a repeated collection does not bring the rejected paper back
    assert cli(root, "collect", "f", "--dip-vorgang", "334922", "--topic-term", "Versorgungssicherheit") == 0
    capsys.readouterr()
    assert cases.reviews("f")[ids["SG6"]]["decision"] == "rejected"
    assert {m.id: m.status for m in cases.members("f")}[ids["SG6"]] == "proposed"

    # unknown papers and groups are errors; --except needs a decision
    assert cli(root, "project", "f", "RV0000005", "--reject", "--except", "SG9") != 0
    assert cli(root, "project", "f", "RV9999999") != 0
    assert cli(root, "project", "f", "RV0000005", "--except", "SG5") != 0
    capsys.readouterr()


def test_coverage_counts_rejected_papers_apart(root, server, capsys):
    assert cli(root, "create", "f", "--title", "StromVKG") == 0
    assert cli(root, "collect", "f", "--dip-vorgang", "334922", "--topic-term", "Versorgungssicherheit") == 0
    for project in ("RV0000005", "RV0000006"):
        assert cli(root, "project", "f", project, "--reject", "--yes") == 0
    capsys.readouterr()
    assert cli(root, "coverage", "f", "--json") == 0
    cov = json.loads(capsys.readouterr().out)
    gleich = next(r for r in cov["organisations"] if r["name"] == "Gleichverband")
    assert gleich["group"] == "rejected" and (gleich["proposed"], gleich["rejected"]) == (0, 3)
    assert cov["statements"]["rejected"] == 3


def test_a_member_without_a_project_field_is_grouped_by_its_detail():
    from open_intelligence.cases.projects import project_of
    def lobby(**fields):
        return FoundBy.of("lobbyregister", **fields)
    assert project_of(lobby(detail="RV0008823 Reform der steuerlich geförderten privaten Altersvorsorge")) == "RV0008823"
    assert project_of(lobby(project="RV0000001", detail="RV0000002 x")) == "RV0000001"
    assert project_of(lobby(detail="frei")) == ""


def test_an_old_candidate_label_is_compared_without_the_candidate_note(root, server, capsys):
    from open_intelligence.cases.store import CANDIDATE_SUFFIX
    assert cli(root, "create", "f", "--title", "StromVKG") == 0
    assert cli(root, "collect", "f", "--dip-vorgang", "334922", "--topic-term", "Versorgungssicherheit") == 0
    cases = CaseStore(context(root, "fall"))
    sg4 = next(m for m in cases.members("f") if m.found_by.get("statement") == "SG4")
    with sqlite3.connect(cases.path) as db:  # as a collection before this version labelled it
        db.execute("UPDATE members SET label = label || ? WHERE id = ?", (CANDIDATE_SUFFIX, sg4.id))
    assert cli(root, "project", "f", "RV0000005", "--confirm", "--yes") == 0
    assert cli(root, "confirm", "f", "--role", "target") == 0
    sources = cases.order("f", workspace=None)["sources"]
    assert [s["label"] for s in sources if "SG4" in s["label"]] == ["Gleichverband: Stellungnahme 2026-06-02 (SG4)"]


def test_a_stored_register_entry_that_is_not_json_ends_the_draft_bill_run_as_failed(root, server, capsys):
    """--draft-bill without the register reads the entries stored for the case; one that is not JSON
    ends the run with FAILED (4) and says which member, instead of a traceback."""
    from open_intelligence.acquisition.common import public_restrictions
    from open_intelligence.data.original_store import OriginalRecord
    keeper = OperatorAuthority("tester", "open-source-research", frozenset({Operation.READ, Operation.PERSIST}), "test")
    assert cli(root, "create", "f", "--title", "StromVKG") == 0
    assert cli(root, "collect", "f", "--dip-vorgang", "334922", "--no-lobbyregister") == 0
    cases = CaseStore(context(root, "fall"))
    record = OriginalRecord(b"<html>kein JSON</html>", "lobbyregister", "registerentry", "R9", "https://x.test/R9",
                            "https://x.test/R9", "2026-11-24T10:00:00+00:00", "text/html", 200, {})
    broken = context(root, None).originals().put(record, restrictions=public_restrictions(), authority=keeper)
    cases.add("f", broken.retrieval.sha256, role="hint", label="Lobbyregister R9: kaputt", authority=keeper,
              actor="tester", found_by=FoundBy.of("lobbyregister", register_number="R9"), status="proposed")
    capsys.readouterr()
    assert cli(root, "collect", "f", "--dip-vorgang", "334922", "--no-lobbyregister", "--draft-bill") == 4
    err = capsys.readouterr().err
    assert "Lobbyregister R9: kaputt" in err and "not valid JSON" in err and "Traceback" not in err
