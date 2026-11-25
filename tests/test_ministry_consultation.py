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
    WorkspaceRegistry(root).create("fall", actor="tester", purpose="test", protection="standard")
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
    members = [m for m in store.members("f") if m.found_by.method == "ministry-consultation"]
    assert sorted(m.label for m in members) == [
        "Gesamtverbandes der Deutschen Versicherungswirtschaft e. V. (GDV): Stellungnahme zum Referentenentwurf BMF "
        "vom 2025-12-01 (Entwurf eines Gesetzes zur Reform der geförderten Altersvorsorge (Altersvorsorgereformgesetz))",
        "Verbraucherzentrale Bundesverbands (vzbv): Stellungnahme zum Referentenentwurf BMF vom 2025-12-01 "
        "(Entwurf eines Gesetzes zur Reform der geförderten Altersvorsorge (Altersvorsorgereformgesetz))"]
    gdv = next(m for m in members if "GDV" in m.label)
    assert gdv.role == "source" and gdv.status == "proposed" and gdv.link.endswith("Stellungnahme-gdv.pdf?__blob="
                                                                                   "publicationFile&v=3")
    assert gdv.found_by.get("ministry") == "Bundesministerium der Finanzen" and gdv.found_by.get("date") == "2025-12-01"
    assert gdv.found_by.get("consultation_url") == PAGE_URL and "Volltext nicht weitergeben" in gdv.note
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
    assert len([m for m in store.members("f") if m.found_by.method == "ministry-consultation"]) == 2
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
    # public website without a prohibition (the BMF imprint was checked): permitted (ADR-067)
    assert Operation.EXTERNAL_PROCESS in record.restrictions.allowed_operations
    decision = record.metadata["external_ai"]
    assert decision["permitted"] is True and decision["rule"] == "ADR-067" and "no explicit prohibition" in decision["reason"]
    assert decision["check"]["scope"].startswith("Impressum bundesfinanzministerium.de")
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


def test_external_processing_is_permitted_unless_the_website_forbids_it():
    """ADR-067: every public website is permitted without a check; a recorded prohibition takes exactly
    EXTERNAL_PROCESS away, also for the site's subdomains."""
    from open_intelligence.acquisition.common import (
        TermsCheck, external_ai_decision, external_ai_for_url, web_source_restrictions,
    )
    from open_intelligence.core.foundation import Operation
    assert web_source_restrictions(True).allowed_operations - web_source_restrictions(False).allowed_operations == {
        Operation.EXTERNAL_PROCESS}
    ok = TermsCheck("Impressum", "2026-11-23", "keine Regel zu KI")
    no = TermsCheck("Nutzungsbedingungen", "2026-11-23", "Vorbehalt", prohibition="„Keine Verarbeitung durch KI.“")
    assert external_ai_decision("a.example", ok)["permitted"] is True
    unchecked = external_ai_decision("a.example", None)
    assert unchecked["permitted"] is True and "not checked" in unchecked["reason"] and unchecked["check"] is None
    assert "imprint" in unchecked["not_checked"]
    forbidden = external_ai_decision("a.example", no)
    assert forbidden["permitted"] is False and forbidden["reason"].startswith("the website forbids it: Nutzungs")
    assert external_ai_for_url("https://sub.a.example/x.pdf", {"a.example": no})["permitted"] is False
    assert external_ai_for_url("https://other.example/x.pdf", {"a.example": no})["permitted"] is True

    for project in ("2025-12-01-Altersvorsorgereformgesetz", "2026-07-21-FruehStRG", "2025-12-01-AVRG"):
        url = BMF + FOLDER.replace("2025-12-01-AVRG", project) + "/0-Gesetz.html"
        assert mc.external_ai(url)["permitted"] is True                    # every BMF project
    assert mc.external_ai("https://bundesfinanzministerium.de/x.html")["check"]["scope"].startswith("Impressum")
    for host in mc.MINISTRIES:                                             # BMI and BMWE included, unchecked
        assert mc.external_ai(f"https://www.{host}/x.html")["permitted"] is True
    assert mc.external_ai("https://www.bmi.bund.de/x.html")["check"] is None
    assert mc.PROVIDER in sources.NO_FULL_TEXT


def test_both_addresses_of_a_redirect_decide():
    """A document requested at one address and served from another (bmj.de redirects to bmjv.de): a
    prohibition of either website forbids external processing, whichever way the redirect goes."""
    from open_intelligence.acquisition.common import TermsCheck, external_ai_for_url, external_ai_for_urls
    checks = {"bmjv.de": TermsCheck("Nutzungsbedingungen bmjv.de", "2026-11-24", "Vorbehalt",
                                    prohibition="„Keine Verarbeitung durch KI.“"),
              "bmj.de": TermsCheck("Impressum bmj.de", "2026-11-23", "keine Regel zu KI")}
    old, new = "https://www.bmj.de/SharedDocs/a.pdf", "https://www.bmjv.de/SharedDocs/a.pdf"
    for urls in ((old, new), (new, old)):
        decision = external_ai_for_urls(urls, checks)
        assert decision["permitted"] is False and decision["site"] == "bmjv.de"
        assert decision["reason"].startswith("the website forbids it: Nutzungsbedingungen bmjv.de")
        assert [s["site"] for s in decision["sites"]] == [external_ai_for_url(u)["site"] for u in urls]
    both = external_ai_for_urls((old, "https://bmj.de/SharedDocs/b.pdf"), checks)   # one website: its decision
    assert both == external_ai_for_url(old, checks) and both["permitted"] is True and "sites" not in both
    other = external_ai_for_urls((old, "https://www.bmi.bund.de/a.pdf"), checks)   # bmi.bund.de: not checked
    assert other["permitted"] is True
    assert other["reason"] == "public websites bmj.de, bmi.bund.de; no prohibition known for any of them"
    assert other["not_checked"].endswith("; the imprint and terms of bmi.bund.de")


MOVED = "https://www.bmjv.de/SharedDocs/Downloads/DE/Stellungnahme-vzbv.pdf"


class MovedServer(Server):
    """The download address of the vzbv statement redirects to another ministry's website."""

    def __call__(self, url, headers, timeout):
        if url.startswith(BMF) and "Stellungnahme-vzbv.pdf" in url:
            self.urls.append(url)
            moved = FakeResponse(301, b"", "text/html")
            moved.headers["location"] = MOVED
            return moved
        return super().__call__(url, headers, timeout)


def test_a_redirected_statement_records_the_decision_for_both_addresses(root, monkeypatch, capsys):
    """ADR-067: the decision stored with a statement covers the address it was requested at and the website
    that served it. A prohibition of that website takes EXTERNAL_PROCESS away from this statement only."""
    from open_intelligence.acquisition import common
    from open_intelligence.core.foundation import Operation
    from open_intelligence.data.original_store import OperatorAuthority
    monkeypatch.setattr(case_cli, "TRANSPORT", MovedServer())
    monkeypatch.setitem(common.SITE_CHECKS, "bmjv.de", common.TermsCheck(
        "Nutzungsbedingungen bmjv.de", "2026-11-24", "Vorbehalt", prohibition="„Keine Verarbeitung durch KI.“"))
    assert cli(root, "create", "f", "--title", "Altersvorsorge") == 0
    cli(root, "consultation", "f", PAGE_URL)
    out = capsys.readouterr().out
    assert "external AI processing: permitted at the source" in out          # the page's website
    assert "not permitted for 1 statement(s) fetched from another website" in out and "bmjv.de" in out
    reader = OperatorAuthority("tester", "open-source-research", frozenset({Operation.READ}), "test")
    stored = {r.record_id.rsplit("/", 1)[-1]: r
              for r in CaseStore(context(root, "fall")).ctx.originals().list(authority=reader)}
    moved, kept = stored["Stellungnahme-vzbv.pdf"], stored["Stellungnahme-gdv.pdf"]
    assert moved.source_url.startswith(BMF) and moved.final_url == MOVED
    assert Operation.EXTERNAL_PROCESS not in moved.restrictions.allowed_operations
    decision = moved.metadata["external_ai"]
    assert decision["permitted"] is False and decision["site"] == "bmjv.de"
    assert [s["site"] for s in decision["sites"]] == ["bundesfinanzministerium.de", "bmjv.de"]
    assert Operation.EXTERNAL_PROCESS in kept.restrictions.allowed_operations   # not redirected: unchanged
    assert kept.metadata["external_ai"]["permitted"] is True and "sites" not in kept.metadata["external_ai"]


def test_a_prohibition_of_a_parent_domain_wins_over_a_subdomain_check():
    """ADR-067: a prohibition covers the website's subdomains. A check of a subdomain that found no
    prohibition must not hide the prohibition of its parent domain."""
    from open_intelligence.acquisition.common import TermsCheck, external_ai_for_url, external_ai_for_urls
    forbidden = TermsCheck("Nutzungsbedingungen example.org", "2026-11-24", "Vorbehalt, auch für Subdomains",
                           prohibition="„Keine Verarbeitung durch KI.“")
    checks = {"example.org": forbidden,
              "files.example.org": TermsCheck("Impressum files.example.org", "2026-11-24", "kein Verbot gefunden")}
    for url in ("https://files.example.org/a.pdf", "https://cdn.files.example.org/a.pdf"):
        decision = external_ai_for_url(url, checks)
        assert decision["permitted"] is False and decision["check"]["scope"] == forbidden.scope
    redirected = external_ai_for_urls(("https://www.example.net/a.pdf", "https://files.example.org/a.pdf"), checks)
    assert redirected["permitted"] is False and redirected["check"]["scope"] == forbidden.scope
    # without a prohibition the nearest check is the one recorded
    del checks["example.org"]
    nearest = external_ai_for_url("https://files.example.org/a.pdf", checks)
    assert nearest["permitted"] is True and nearest["check"]["scope"] == "Impressum files.example.org"
