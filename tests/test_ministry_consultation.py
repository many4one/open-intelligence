"""Statements from a ministry's consultation of associations (scripted pages and PDFs, no network)."""

import json
from pathlib import Path
import sys
import urllib.parse

import pytest

from open_intelligence.acquisition import ministry_consultation as mc, robots, sources
from open_intelligence.cases import cli as case_cli, consultations
from open_intelligence.cases.store import CaseStore
from open_intelligence.cli_common import context
from open_intelligence.data.scope import WorkspaceRegistry

sys.path.insert(0, str(Path(__file__).parent))
from test_bundestag_hearings import SHARED, FakeResponse, pdf  # noqa: E402

BMF = "https://www.bundesfinanzministerium.de"
FOLDER = "/Content/DE/Gesetzestexte/Gesetze_Gesetzesvorhaben/Abteilungen/Abteilung_IV/21_Legislaturperiode/2025-12-01-AVRG"
PAGE_URL = BMF + FOLDER + "/0-Gesetz.html"
BMF_ROBOTS = b"User-agent: *\nDisallow: */SiteGlobals\nDisallow: */Content/FR\nCrawl-delay: 180\n"


def _panel(title, links):
    return ('<div class="bmf-akkordeon-panel"><a class="bmf-akkordeon-panelButton" aria-controls="p1" '
            f'href="#p1">{title}</a></div><div class="bmf-akkordeon-panelText collapse"><ul>'
            + "".join(f'<li><a href="{href}" title="x">{label} <span class="postfix"> [pdf, 556KB]</span></a></li>'
                      for href, label in links) + "</ul></div>")


def page(version="4"):
    return ('<html><head><script>var s = "<h2>Stellungnahmen</h2>";</script></head><body>'
            '<h1 class="sr-only">Navigation</h1><a href="/Web/DE/Home/home.html">Start</a>'
            '<h1 class="isFirstInSlot"><span>Entwurf eines Gesetzes zur Reform der geförderten Alters&shy;vorsorge'
            '</span></h1><p class="heading">(Altersvorsorgereformgesetz)</p>'
            '<ul class="doc-data law"><li><span class="value">01.12.2025</span></li></ul>'
            + _panel("Referentenentwurf", [(FOLDER + "/1-Referentenentwurf.pdf?__blob=publicationFile&v=2",
                                            "Referentenentwurf eines Gesetzes zur Reform")])
            + _panel("Stellungnahmen zum Referentenentwurf", [
                (FOLDER + "/Stellungnahmen/Anschreiben.pdf?__blob=publicationFile&v=2",
                 "Anschreiben an die Verbände und Fachkreise"),
                (FOLDER + f"/Stellungnahmen/Stellungnahme-vzbv.pdf?__blob=publicationFile&v={version}",
                 "Stellungnahme des Verbraucherzentrale Bundesverbands (vzbv)"),
                (FOLDER + "/Stellungnahmen/Stellungnahme-gdv.pdf?__blob=publicationFile&v=3",
                 "Stellungnahme des Gesamtverbandes der Deutschen Versicherungswirtschaft e. V. (GDV)"),
                (FOLDER + "/Stellungnahmen/Brief-Schwintowski.pdf?__blob=publicationFile&v=3",
                 "Brief an Anette Wagner, BMF, von Prof. Dr. Hans-Peter Schwintowski"),
                ("https://example.org/fremd.pdf", "Stellungnahme auf fremder Seite")])
            + _panel("Regierungsentwurf", [(FOLDER + "/2-Regierungsentwurf.pdf?__blob=publicationFile&v=1",
                                            "Regierungsentwurf eines Gesetzes zur Reform")])
            + "</body></html>").encode()


GDV_TEXT = ("Die Versicherungswirtschaft begruesst die Garantien im Altersvorsorgedepot und schlaegt vor die "
            "Beitragsgarantie von achtzig Prozent als Wahlmoeglichkeit fuer alle Vertraege beizubehalten")


class Server:
    def __init__(self, robots_txt=BMF_ROBOTS, version="4"):
        self.urls, self.robots_txt, self.version = [], robots_txt, version
        self.robots = {}   # robots.txt of another host: its text, None (missing) or an HTTP status served instead
        self.moved = {}    # address -> the address it redirects to (301)

    def __call__(self, url, headers, timeout):
        self.urls.append(url)
        parts = urllib.parse.urlsplit(url)
        path = parts.path
        if path == "/robots.txt":
            text = self.robots.get(parts.hostname, self.robots_txt)
            if text is None:
                return FakeResponse(404, b"not found", "text/plain")
            if isinstance(text, int):
                return FakeResponse(text, b"", "text/plain")
            return FakeResponse(200, text, "text/plain")
        if url in self.moved:
            moved = FakeResponse(301, b"", "text/html")
            moved.headers["location"] = self.moved[url]
            return moved
        if url == PAGE_URL:
            return FakeResponse(200, page(self.version), "text/html;charset=UTF-8")
        if path.endswith("Stellungnahme-vzbv.pdf"):
            return FakeResponse(200, pdf("Stellungnahme des vzbv\n" + SHARED), "application/pdf")
        if path.endswith("Stellungnahme-gdv.pdf"):
            return FakeResponse(200, pdf(GDV_TEXT), "application/pdf")
        if path.endswith("Brief-Schwintowski.pdf"):
            return FakeResponse(200, b"<html>Wartung</html>", "text/html")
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


def test_the_page_names_bill_ministry_draft_date_and_its_documents():
    found = mc.parse(page(), PAGE_URL)
    assert found.title == "Entwurf eines Gesetzes zur Reform der geförderten Altersvorsorge (Altersvorsorgereformgesetz)"
    assert (found.ministry_short, found.ministry, found.draft_date) == ("BMF", "Bundesministerium der Finanzen",
                                                                      "2025-12-01")
    kinds = [(d["section"], d["kind"]) for d in found.documents]
    assert kinds == [("Referentenentwurf", "draft"),
                     ("Stellungnahmen zum Referentenentwurf", "cover letter"),
                     ("Stellungnahmen zum Referentenentwurf", "statement"),
                     ("Stellungnahmen zum Referentenentwurf", "statement"),
                     ("Stellungnahmen zum Referentenentwurf", "statement"),
                     ("Regierungsentwurf", "draft")]          # the link to another site is not listed
    assert [d["author"] for d in found.statements] == [
        "Verbraucherzentrale Bundesverbands (vzbv)", "Gesamtverbandes der Deutschen Versicherungswirtschaft e. V. (GDV)",
        "Prof. Dr. Hans-Peter Schwintowski"]
    assert found.statements[0]["version"] == "4" and found.statements[0]["path"].endswith("Stellungnahme-vzbv.pdf")


def test_only_ministry_pages_over_https_are_read():
    with pytest.raises(ValueError):
        mc.parse(page(), "https://example.org" + FOLDER + "/0-Gesetz.html")
    with pytest.raises(ValueError):
        mc.parse(page(), "http://www.bundesfinanzministerium.de" + FOLDER + "/0-Gesetz.html")
    with pytest.raises(ValueError):
        mc.parse(b"<html><body><h1>Leer</h1></body></html>", PAGE_URL)
    assert mc.knows(PAGE_URL) and mc.knows("https://bmas.de/x") and not mc.knows("https://example.org/x")


def test_robots_rules_follow_rfc_9309():
    text = ("User-agent: Clewwa-Bot\nDisallow: /\n\n"
            "User-agent: *\nDisallow: */SiteGlobals\nDisallow: /*?*\nAllow: */static/releases/\n"
            "Disallow: /*.json$\nCrawl-delay: 180\n")
    rules = robots.parse(text, "OpenIntelligence")
    assert rules.crawl_delay == 180
    assert rules.allows("https://www.bmas.de/DE/Service/seite.html")
    assert not rules.allows("https://www.bmas.de/SharedDocs/Downloads/x.pdf?__blob=publicationFile&v=2")
    assert not rules.allows("https://www.bmas.de/DE/SiteGlobals/Forms/suche.html")
    assert rules.allows("https://www.bmas.de/x/static/releases/a.js?v=1")        # longer Allow wins
    assert not rules.allows("https://www.bmas.de/a.json") and rules.allows("https://www.bmas.de/a.json.html")
    mine = robots.parse("User-agent: openintelligence\nDisallow: /privat\n\nUser-agent: *\nDisallow: /\n",
                        "OpenIntelligence")
    assert mine.allows("https://x.de/oeffentlich") and not mine.allows("https://x.de/privat/a")
    assert robots.Rules().allows("https://x.de/a") and not robots.Rules(unreachable=True).allows("https://x.de/a")


def _register_paper(root, store):
    from open_intelligence.acquisition.common import private_file_restrictions
    from open_intelligence.core.foundation import Operation
    from open_intelligence.data.original_store import OperatorAuthority, OriginalRecord
    keeper = OperatorAuthority("tester", "open-source-research",
                               frozenset({Operation.READ, Operation.PERSIST, Operation.PROCESS}), "test")
    body = ("Stellungnahme des vzbv\n" + SHARED).encode()
    return store.ctx.originals().put(OriginalRecord(body, "local-file", "file", "vzbv", "file:vzbv", "file:vzbv",
                                                    "2026-11-23T00:00:00+00:00", "text/plain", 200, {}),
                                     restrictions=private_file_restrictions(), authority=keeper).retrieval.sha256


def test_statements_are_stored_proposed_matched_and_not_fetched_twice(root, server, capsys):
    assert cli(root, "create", "f", "--title", "Altersvorsorge") == 0
    store = CaseStore(context(root, "fall"))
    assert cli(root, "add", "f", _register_paper(root, store), "--role", "source", "--label", "vzbv: Registerpapier") == 0
    capsys.readouterr()

    assert cli(root, "consultation", "f", PAGE_URL) != 0   # the letter that is no PDF is a problem; the rest is stored
    out = capsys.readouterr()
    assert "(BMF, draft 2025-12-01): 3 statement(s); not collected: 1 cover letter, 2 draft" in out.out
    assert "Schwintowski" in out.err and "not a PDF" in out.err
    assert server.urls[0] == BMF + "/robots.txt"
    assert not any(u.split("?")[0].endswith(("Anschreiben.pdf", "Referentenentwurf.pdf", "Regierungsentwurf.pdf"))
                   or "example.org" in u for u in server.urls)
    members = [m for m in store.members("f") if m.found_by.get("method") == "ministry-consultation"]
    assert sorted(m.label for m in members) == [
        "Gesamtverbandes der Deutschen Versicherungswirtschaft e. V. (GDV): Stellungnahme zum Referentenentwurf BMF "
        "vom 2025-12-01 (Entwurf eines Gesetzes zur Reform der geförderten Altersvorsorge (Altersvorsorgereformgesetz))",
        "Verbraucherzentrale Bundesverbands (vzbv): Stellungnahme zum Referentenentwurf BMF vom 2025-12-01 "
        "(Entwurf eines Gesetzes zur Reform der geförderten Altersvorsorge (Altersvorsorgereformgesetz))"]
    gdv = next(m for m in members if "GDV" in m.label)
    assert gdv.role == "source" and gdv.status == "proposed" and gdv.link.endswith("Stellungnahme-gdv.pdf?__blob="
                                                                                   "publicationFile&v=3")
    assert gdv.found_by["ministry"] == "Bundesministerium der Finanzen" and gdv.found_by["date"] == "2025-12-01"
    assert gdv.found_by["consultation_url"] == PAGE_URL and "Volltext nicht weitergeben" in gdv.note
    assert cli(root, "consultation", "f", "--match-only", "--json") == 0
    verdicts = {r["label"].split(":")[0]: r["verdict"] for r in json.loads(capsys.readouterr().out)}
    assert verdicts == {"Gesamtverbandes der Deutschen Versicherungswirtschaft e. V. (GDV)": "new to the case",
                        "Verbraucherzentrale Bundesverbands (vzbv)": "already in the case"}

    # a second run: robots.txt and the page, the failed letter again; nothing stored or added twice
    fetched = len(server.urls)
    cli(root, "consultation", "f", PAGE_URL)
    assert "0 original(s) stored; added as proposed: nothing new; already in the case: 2" in capsys.readouterr().out
    assert [u.split("?")[0].rsplit("/", 1)[-1] for u in server.urls[fetched:]] == [
        "robots.txt", "0-Gesetz.html", "Brief-Schwintowski.pdf"]
    # a new version on the ministry's site (v=5) is downloaded again
    server.version = "5"
    fetched = len(server.urls)
    cli(root, "consultation", "f", PAGE_URL)
    assert any("Stellungnahme-vzbv.pdf?__blob=publicationFile&v=5" in u for u in server.urls[fetched:])
    assert len([m for m in store.members("f") if m.found_by.get("method") == "ministry-consultation"]) == 2
    capsys.readouterr()
    assert cli(root, "coverage", "f") == 0
    out = capsys.readouterr().out
    assert ("Referentenentwurf (Verbändebeteiligung): 2 Stellungnahme(n) von 1 Seite(n) im Fall (case consultation; "
            "nicht abgerufene Seiten sind ungeprüft)") in out
    assert "Anhörungen im Bundestag: 0 Stellungnahme(n) von 0 Seite(n)" in out


def test_nothing_is_fetched_that_robots_txt_excludes(root, server, capsys):
    server.robots_txt = b"User-agent: *\nDisallow: /*?*\nCrawl-delay: 180\n"
    assert cli(root, "create", "f", "--title", "Altersvorsorge") == 0
    assert cli(root, "consultation", "f", PAGE_URL) == 0
    out = capsys.readouterr().out
    assert "3 statement(s) not fetched: the site's robots.txt excludes their download address" in out
    assert [u.rsplit("/", 1)[-1] for u in server.urls] == ["robots.txt", "0-Gesetz.html"]
    assert not CaseStore(context(root, "fall")).members("f")


def test_a_site_asking_for_a_longer_delay_is_not_read(root, server, capsys):
    server.robots_txt = b"User-agent: *\nCrawl-delay: 600\n"
    assert cli(root, "create", "f", "--title", "Altersvorsorge") == 0
    assert cli(root, "consultation", "f", PAGE_URL) != 0
    assert "asks for 600 s between requests" in capsys.readouterr().err
    assert [u.rsplit("/", 1)[-1] for u in server.urls] == ["robots.txt"]


def test_a_missing_robots_txt_allows_the_page(root, server, capsys):
    server.robots_txt = None
    assert cli(root, "create", "f", "--title", "Altersvorsorge") == 0
    cli(root, "consultation", "f", PAGE_URL)
    assert any(u.endswith("Stellungnahme-gdv.pdf?__blob=publicationFile&v=3") for u in server.urls)


GDV = BMF + FOLDER + "/Stellungnahmen/Stellungnahme-gdv.pdf?__blob=publicationFile&v=3"
MOVED_GDV = "https://www.bmjv.de/SharedDocs/Downloads/DE/Stellungnahmen/Stellungnahme-gdv.pdf?__blob=publicationFile&v=3"


@pytest.mark.parametrize("target_robots,problem", [
    (b"User-agent: *\nDisallow: /SharedDocs/\n", "robots.txt of the site excludes this address; nothing fetched"),
    (b"User-agent: *\nCrawl-delay: 600\n", "robots.txt asks for 600 s between requests"),
    (503, "robots.txt of the site is unreachable; nothing fetched"),
], ids=["excluded", "longer-delay", "unreachable"])
def test_a_redirect_target_is_requested_only_if_its_own_robots_txt_allows_it(root, server, capsys, target_robots,
                                                                            problem):
    """A statement linked on bundesfinanzministerium.de redirects to bmjv.de: the robots.txt of bmjv.de decides."""
    server.moved[GDV] = MOVED_GDV
    server.robots["www.bmjv.de"] = target_robots
    assert cli(root, "create", "f", "--title", "Altersvorsorge") == 0
    assert cli(root, "consultation", "f", PAGE_URL) != 0
    problems = [line for line in capsys.readouterr().err.splitlines() if "bmjv" in line]
    assert len(problems) == 1 and "Versicherungswirtschaft" in problems[0]
    assert f"redirected to www.bmjv.de: {problem}" in problems[0]
    assert "https://www.bmjv.de/robots.txt" in server.urls
    assert [u for u in server.urls if "bmjv.de" in u and not u.endswith("/robots.txt")] == []   # nothing else from there
    assert [m.label.split(":")[0] for m in CaseStore(context(root, "fall")).members("f")] == [
        "Verbraucherzentrale Bundesverbands (vzbv)"]                                 # the other statement is stored


def test_a_statement_redirected_to_an_allowed_address_is_stored_with_both_addresses(root, server, capsys):
    server.moved[GDV] = MOVED_GDV
    server.robots["www.bmjv.de"] = b"User-agent: *\nDisallow: /privat/\nCrawl-delay: 180\n"
    assert cli(root, "create", "f", "--title", "Altersvorsorge") == 0
    cli(root, "consultation", "f", PAGE_URL)
    at = server.urls.index(GDV)
    assert server.urls[at:at + 3] == [GDV, "https://www.bmjv.de/robots.txt", MOVED_GDV]
    assert "bmjv" not in capsys.readouterr().err
    from open_intelligence.core.foundation import Operation
    from open_intelligence.data.original_store import OperatorAuthority
    store = CaseStore(context(root, "fall"))
    reader = OperatorAuthority("tester", "open-source-research", frozenset({Operation.READ}), "test")
    [record] = [r for r in store.ctx.originals().list(authority=reader) if r.record_id.endswith("Stellungnahme-gdv.pdf")]
    assert (record.source_url, record.final_url, record.metadata["redirects"]) == (GDV, MOVED_GDV, [MOVED_GDV])
    assert any("(GDV)" in m.label for m in store.members("f"))


def test_a_page_redirected_to_an_excluded_address_is_not_read(root, server, capsys):
    moved = "https://www.bmjv.de/SharedDocs/Gesetzgebungsverfahren/DE/2025_Altersvorsorge.html"
    server.moved[PAGE_URL] = moved
    server.robots["www.bmjv.de"] = b"User-agent: *\nDisallow: /SharedDocs/\n"
    assert cli(root, "create", "f", "--title", "Altersvorsorge") == 0
    assert cli(root, "consultation", "f", PAGE_URL) != 0
    assert ("redirected to www.bmjv.de: robots.txt of the site excludes this address; nothing fetched"
            in capsys.readouterr().err)
    assert server.urls == [BMF + "/robots.txt", PAGE_URL, "https://www.bmjv.de/robots.txt"]


def test_stored_statements_carry_the_terms_and_are_never_passed_on_in_full(root, server, capsys):
    assert cli(root, "create", "f", "--title", "Altersvorsorge") == 0
    cli(root, "consultation", "f", PAGE_URL)
    from open_intelligence.core.foundation import Operation
    from open_intelligence.data.original_store import OperatorAuthority
    store = CaseStore(context(root, "fall")).ctx.originals()
    reader = OperatorAuthority("tester", "open-source-research", frozenset({Operation.READ}), "test")
    [record] = [r for r in store.list(authority=reader) if r.record_id.endswith("Stellungnahme-gdv.pdf")]
    assert record.provider == mc.PROVIDER and "§ 44b UrhG" in record.metadata["terms"]
    assert record.metadata["version"] == "v3" and record.metadata["full_text_disclosure"] is False
    assert record.metadata["ministry"] == "Bundesministerium der Finanzen"
    assert mc.PROVIDER in sources.NO_FULL_TEXT and mc.PROVIDER not in sources.PUBLIC_PROVIDERS
    # the BMF imprint was checked and forbids no AI processing: permitted for every BMF project (ADR-066)
    assert Operation.EXTERNAL_PROCESS in record.restrictions.allowed_operations
    decision = record.metadata["external_ai"]
    assert decision["permitted"] is True and decision["reason"] == "checked, no explicit prohibition"
    assert decision["checks"][mc.SITE_TERMS]["scope"].startswith("Impressum bundesfinanzministerium.de")
    assert mc.policy().min_interval >= 180


def test_without_url_the_ministry_pages_named_by_the_register_are_listed(root, monkeypatch, capsys):
    assert cli(root, "create", "f", "--title", "Altersvorsorge") == 0
    drafts = [{"project_page": PAGE_URL, "title": "Altersvorsorgereformgesetz", "ministry": "BMF", "date": "2025-12-01"},
              {"project_page": PAGE_URL, "title": "Altersvorsorgereformgesetz", "ministry": "BMF", "date": "2025-12-01"},
              {"project_page": "https://www.example.org/vorhaben.html", "title": "Anderes", "ministry": "X",
               "date": None}]
    monkeypatch.setattr(consultations, "stored_draft_bills", lambda cases, name, authority: drafts)
    assert cli(root, "consultation", "f") == 0
    out = capsys.readouterr().out
    assert out.count(PAGE_URL) == 1 and "(website not read by this connector)" in out
    assert "Collect with: open-intelligence case consultation f URL" in out


def test_a_timeline_page_gives_each_statement_its_date():
    """bmas.de: sections are timeline items, each statement has its own date before the link."""
    def item(title, body):
        return (f'<pp-timeline-item level="3"><div data-slot="pp-text-accordion"><p class="text">{title}</p></div>'
                f'<div data-slot="html-collection">{body}</div></pp-timeline-item>')
    html = ('<html><body><h1>Zweites Gesetz zur Stärkung der betrieblichen Altersversorgung</h1>'
            + item("Referentenentwurf", '<p><a href="/SharedDocs/Downloads/DE/ref.pdf?__blob=publicationFile&amp;v=2">'
                                        'Referentenentwurf ist veröffentlicht</a></p>')
            + item("Verbändebeteiligung (Stellungnahmen)",
                   '<ul><li>17.06.2025: <a href="/SharedDocs/Downloads/DE/aka.pdf?__blob=publicationFile&amp;v=4">'
                   'AKA&nbsp;[PDF,&#160;143KB]</a></li><li>Juli 2025: <a href="/SharedDocs/Downloads/DE/bfb.pdf?'
                   '__blob=publicationFile&amp;v=5">BFB [PDF, 1MB]</a></li></ul>')
            + item("Kabinettbeschluss (Regierungsentwurf)",
                   '<p><a href="/SharedDocs/Downloads/DE/kab.pdf?__blob=publicationFile&amp;v=1">Kabinettbeschluss '
                   'ist veröffentlicht</a></p>')
            + "</body></html>").encode()
    found = mc.parse(html, "https://www.bmas.de/DE/Service/Gesetze-und-Gesetzesvorhaben/zweites-gesetz.html")
    assert found.ministry_short == "BMAS" and found.draft_date is None
    assert [(d["kind"], d["author"], d["date"]) for d in found.documents] == [
        ("draft", "Referentenentwurf ist veröffentlicht", None), ("statement", "AKA", "2025-06-17"),
        ("statement", "BFB", None), ("draft", "Kabinettbeschluss ist veröffentlicht", None)]


def test_external_processing_follows_the_checked_imprint_of_the_website():
    """ADR-066: one check of a site's imprint or terms covers all its projects; an unchecked site is not
    permitted; an explicit prohibition takes exactly EXTERNAL_PROCESS away."""
    from open_intelligence.acquisition.common import TermsCheck, external_ai_decision, web_source_restrictions
    from open_intelligence.core.foundation import Operation
    assert web_source_restrictions(True).allowed_operations - web_source_restrictions(False).allowed_operations == {
        Operation.EXTERNAL_PROCESS}
    ok = TermsCheck("Impressum", "2026-11-23", "keine Regel zu KI")
    no = TermsCheck("Nutzungsbedingungen", "2026-11-23", "Vorbehalt", prohibition="„Keine Verarbeitung durch KI.“")
    assert external_ai_decision({"a": ok})["permitted"] is True
    assert external_ai_decision({"a": None})["reason"] == "not checked: a"
    assert external_ai_decision({"a": no})["reason"].startswith("the source forbids it: Nutzungsbedingungen")

    for project in ("2025-12-01-Altersvorsorgereformgesetz", "2026-07-21-FruehStRG", "2025-12-01-AVRG"):
        url = BMF + FOLDER.replace("2025-12-01-AVRG", project) + "/0-Gesetz.html"
        assert mc.external_ai(url)["permitted"] is True                    # every BMF project
    assert mc.external_ai("https://bundesfinanzministerium.de/x.html")["permitted"] is True
    unchecked = [h for h in mc.MINISTRIES if h not in mc.SITE_CHECKS]
    for host in unchecked:
        assert mc.external_ai(f"https://www.{host}/x.html")["reason"] == "not checked: " + mc.SITE_TERMS
    assert mc.PROVIDER in sources.NO_FULL_TEXT
