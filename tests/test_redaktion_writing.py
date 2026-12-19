"""The Redaktion, part two (B6, ADR-068): write and import articles, review passages, comments,
versions and restoring, status with purpose, preview, internal working copy and controlled export –
through the browser forms, with the same rules as the command line."""

import re
import time

import pytest
from starlette.testclient import TestClient

from open_intelligence.cases.store import CaseStore, FoundBy
from open_intelligence.cli_common import context
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.store import KnowledgeStore
from open_intelligence.redaktion.app import Config, create_app
from test_knowledge import AUTHORITY, QUOTE as QUOTE_TEXT, STATEMENT, put
from test_redaktion import BASE, TOKEN, csrf, data, post, root  # noqa: F401 - fixtures

BODY = ("# Kostendeckel\n\n## Forderungen\n\nDer Verband verlangte einen Deckel [[A{claim}]]. {{: .quellenaussage}}\n\n"
        "Das war deutlich. {{: .einordnung}}\n")


@pytest.fixture
def app(root, tmp_path):
    return create_app(Config(str(root), "fall", "jutta", TOKEN, export_dir=str(tmp_path / "exporte")))


@pytest.fixture
def c(app):
    client = TestClient(app, base_url=BASE, follow_redirects=False)
    assert client.get(f"/?token={TOKEN}").status_code == 303
    return client


@pytest.fixture
def public_claim(root):
    """A confirmed claim from a public original (which may be passed on)."""
    original = put(root, "Amtlich: " + STATEMENT, "amtlich.txt", None)
    CaseStore(context(root, "fall")).add("altersvorsorge", original.sha256, role="source", label="Amtlich",
                                         authority=AUTHORITY, actor="jutta", found_by=FoundBy.of("manual"))
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    claim = knowledge.add_claim("Der Verband fordert einen Kostendeckel.", kind="quellenaussage",
                                rendering="sinngemaess", actor="jutta",
                                case="altersvorsorge")
    knowledge.add_quote(claim, sha256=original.sha256, quote="Kostendeckel im Standarddepot", actor="jutta")
    knowledge.assess(claim, decision="confirmed", note="belegt", actor="jutta", state=2)
    return claim


def run_job(c, response, wait=10.0):
    """Follow a started preflight or export to its end, as the self-refreshing page does."""
    assert response.status_code == 303 and "/auftrag/" in response.headers["location"], response.text
    location = response.headers["location"]
    deadline = time.monotonic() + wait
    while True:
        page = c.get(location)
        if 'http-equiv="refresh"' not in page.text:
            return page
        assert time.monotonic() < deadline, "the job did not finish"
        time.sleep(0.02)


def write(c, slug, body, basis=""):
    page = c.get(f"/artikel/{slug}/bearbeiten").text
    return post(c, f"/artikel/{slug}/speichern", page, body=body, basis_version=basis)


def review_all(c, slug):
    articles_page = c.get(f"/artikel/{slug}").text
    count = len(re.findall(r'href="/artikel/' + slug + r'/passage/\d+"', articles_page))
    version = re.search(r"Version (\d+) ·", articles_page).group(1)
    for position in range(1, count + 1):
        page = c.get(f"/artikel/{slug}/passage/{position}").text
        label = re.search(r"Kennzeichnung: ([^<]+)</p>", page).group(1)
        fact = label in ("Tatsache", "Quellenaussage")
        cited = "/aussage/" in page.split("<h2>Zitierte Aussagen</h2>")[1].split("<h2>")[0]
        response = post(c, f"/artikel/{slug}/passage/{position}/pruefen", page, asserts_fact="ja" if fact else "nein",
                        basis="belegt" if cited else ("allgemein_bekannt" if fact else "keine_tatsache"),
                        result="ok", basis_version=version)
        assert response.status_code == 303, response.text


def test_write_save_and_conflicting_saves(c, data):
    page = c.get("/artikel").text
    assert post(c, "/artikel", page, title="Kostendeckel", slug="deckel", kind="artikel").status_code == 303
    assert "# Kostendeckel" in c.get("/artikel/deckel/bearbeiten").text
    saved = write(c, "deckel", "# Kostendeckel\n\nErster Satz. {: .ueberleitung}\n\nZweiter Satz. {: .fakt}\n")
    assert saved.status_code == 303 and "unbekannte Kennzeichnungen: fakt" in c.get(saved.headers["location"]).text
    stale = write(c, "deckel", "# Kostendeckel\n\nAnders. {: .ueberleitung}\n", basis="")
    assert stale.status_code == 400 and "aktuell ist Version 1; nichts wurde gespeichert" in stale.text
    assert write(c, "deckel", "# Kostendeckel\n\nAnders. {: .ueberleitung}\n", basis="1").status_code == 303
    assert "Version 2" in c.get("/artikel/deckel").text


def test_markdown_from_an_assistant_is_imported_through_the_form(c, data):
    raw = "---\nHilfsmittel: ChatGPT\n---\n# Entwurf\n\nEin Satz. {: .meinung}\n".encode()
    page = c.get("/artikel").text
    response = c.post("/artikel-import", data={"csrf": csrf(page), "slug": "entwurf", "tools": "", "kind": "notiz"},
                      files={"datei": ("entwurf.md", raw, "text/markdown")}, headers={"Origin": BASE})
    assert response.status_code == 303
    shown = c.get("/artikel/entwurf").text
    assert "Hilfsmittel: ChatGPT" in shown and "imported" in shown and "Ein Satz." in shown
    huge = c.post("/artikel-import", data={"csrf": csrf(page), "slug": "gross"},
                  files={"datei": ("gross.md", b"x" * 2_000_001, "text/markdown")}, headers={"Origin": BASE})
    assert huge.status_code == 400


def test_passages_are_reviewed_through_the_form_with_the_same_rules(c, data, public_claim):
    page = c.get("/artikel").text
    post(c, "/artikel", page, title="A", slug="a", kind="artikel")
    write(c, "a", BODY.format(claim=public_claim) + "\nDer Deckel lag bei 1,5 Prozent. {: .meinung}\n")
    page = c.get("/artikel/a/passage/5").text
    response = post(c, "/artikel/a/passage/5/pruefen", page, asserts_fact="ja", basis="allgemein_bekannt",
                    result="ok", basis_version="1")
    assert "gekennzeichnete Tatsache: belegen oder umformulieren" in c.get(response.headers["location"]).text
    refused = post(c, "/artikel/a/passage/3/pruefen", c.get("/artikel/a/passage/3").text, asserts_fact="nein",
                   basis="keine_tatsache", result="ok", basis_version="1")
    assert refused.status_code == 400 and "als Quellenaussage gekennzeichnet" in refused.text
    # asking for a change: the basis is not forced to fit, a note is enough
    sent_back = post(c, "/artikel/a/passage/4/pruefen", c.get("/artikel/a/passage/4").text, asserts_fact="ja",
                     basis="keine_tatsache", result="change", note="Beleg fehlt", basis_version="1")
    assert sent_back.status_code == 303
    write(c, "a", BODY.format(claim=public_claim), basis="1")
    stale = post(c, "/artikel/a/passage/3/pruefen", page, asserts_fact="ja", basis="belegt", result="ok",
                 basis_version="1")
    assert stale.status_code == 400 and "Seite zeigt Version 1, aktuell ist Version 2" in stale.text
    review_all(c, "a")
    assert "0 Hindernisse" in c.get("/artikel/a").text


def test_comments_are_added_resolved_and_kept_out_of_the_working_copy(c, data):
    page = c.get("/artikel").text
    post(c, "/artikel", page, title="A", slug="a", kind="artikel")
    write(c, "a", "# A\n\nText. {: .ueberleitung}\n")
    passage = c.get("/artikel/a/passage/2").text
    assert post(c, "/artikel/a/kommentar", passage, text="Zu knapp, Beleg fehlt", position="2",
                basis_version="1").status_code == 303
    shown = c.get("/artikel/a/passage/2").text
    assert "Zu knapp, Beleg fehlt" in shown
    comment = re.search(r'/kommentar/(\d+)/erledigt', shown).group(1)
    assert post(c, f"/kommentar/{comment}/erledigt", shown, back="/artikel/a/passage/2").status_code == 303
    assert "erledigt</span>" in c.get("/artikel/a/passage/2").text
    copy = c.get("/artikel/a/arbeitsfassung.md")
    assert "attachment" in copy.headers["content-disposition"] and "interne Arbeitsfassung" in copy.text
    assert "Zu knapp" not in copy.text and "Zu knapp" in c.get("/artikel/a/arbeitsfassung.md?kommentare=ja").text


def test_versions_are_compared_and_restored(c, data):
    page = c.get("/artikel").text
    post(c, "/artikel", page, title="A", slug="a", kind="artikel")
    write(c, "a", "# A\n\nDer Satz ist alt. {: .meinung}\n")
    write(c, "a", "# A\n\nDer Satz ist neu. {: .meinung}\n", basis="1")
    diff = c.get("/artikel/a/versionen?a=1&b=2").text
    assert "<del>alt.</del>" in diff and "<ins>neu.</ins>" in diff
    versions = c.get("/artikel/a/versionen").text
    assert post(c, "/artikel/a/wiederherstellen", versions, number="1", basis_version="2").status_code == 303
    assert "Der Satz ist alt." in c.get("/artikel/a").text and "Version 3" in c.get("/artikel/a").text
    assert c.get("/artikel/a/versionen?a=x&b=2").status_code == 400


def test_proposals_change_nothing_until_adopted(c, data):
    page = c.get("/artikel").text
    post(c, "/artikel", page, title="A", slug="a", kind="artikel")
    write(c, "a", "# A\n\nEin langer umständlicher Satz. {: .ueberleitung}\n")
    passage = c.get("/artikel/a/passage/2").text
    post(c, "/artikel/a/passage/2/vorschlag", passage, text="Ein kurzer Satz. {: .ueberleitung}", basis_version="1")
    article = c.get("/artikel/a").text
    assert "Ein langer umständlicher Satz." in article and "Offene Vorschläge" in article
    proposal = re.search(r"/vorschlag/(\d+)/uebernehmen", article).group(1)
    assert post(c, f"/vorschlag/{proposal}/uebernehmen", article, slug="a", basis_version="1").status_code == 303
    assert "Ein kurzer Satz." in c.get("/artikel/a").text
    assert post(c, f"/vorschlag/{proposal}/irgendwas", article, slug="a", basis_version="2").status_code == 400


def test_blocked_claims_cannot_be_written_into_an_article(c, data):
    data["knowledge"].block("claim", data["claim"], reason="privacy", actor="jutta")
    page = c.get("/artikel").text
    post(c, "/artikel", page, title="A", slug="a", kind="artikel")
    refused = write(c, "a", f"# A\n\nSiehe [[A{data['claim']}]]. {{: .quellenaussage}}\n")
    assert refused.status_code == 400 and "may not be used" in refused.text


def test_approval_needs_a_purpose_then_preview_and_controlled_export(c, data, public_claim, tmp_path):
    page = c.get("/artikel").text
    post(c, "/artikel", page, title="A", slug="a", kind="artikel")
    write(c, "a", BODY.format(claim=public_claim))
    review_all(c, "a")
    article = c.get("/artikel/a").text
    assert post(c, "/artikel/a/status", article, to="in_review", basis_version="1").status_code == 303
    assert post(c, "/artikel/a/status", article, to="approved", purpose="", basis_version="1").status_code == 400
    assert post(c, "/artikel/a/status", article, to="approved", purpose="Weitergabe an Finanzwende",
                basis_version="1").status_code == 303
    preview = c.get("/artikel/a/vorschau")
    assert "Vorschau – nicht freigegeben" in preview.text and 'href="/kern/kern.min.css"' in preview.text
    assert "4 von 4 Passagen gültig fachlich geprüft" in preview.text
    export = c.get("/artikel/a/export").text
    check = run_job(c, post(c, "/artikel/a/vorpruefung", export, purpose="Weitergabe an Finanzwende",
                            basis_version="1")).text
    assert "Keine Hindernisse" in check
    for bad in ("../ausbruch", "/tmp/x", ""):
        assert post(c, "/artikel/a/export", check, purpose="Weitergabe an Finanzwende", folder=bad,
                    basis_version="1").status_code == 400
    assert not (tmp_path / "ausbruch").exists()
    done = run_job(c, post(c, "/artikel/a/export", check, purpose="Weitergabe an Finanzwende", folder="a-erste",
                           basis_version="1"))
    assert done.status_code == 303 and "Export 1 geschrieben" in c.get(done.headers["location"]).text
    out = tmp_path / "exporte" / "a-erste"
    assert (out / "index.html").is_file() and (out / "manifest.json").is_file()
    assert "gilt</span>" in c.get("/artikel/a/export").text
    unknown = run_job(c, post(c, "/artikel/a/export", check, purpose="Veröffentlichung", folder="a-zweite",
                              basis_version="1"))
    assert unknown.status_code == 400 and "Kein Export" in unknown.text and "nicht für „Veröffentlichung“" in unknown.text
    assert not (tmp_path / "exporte" / "a-zweite").exists()


def test_the_export_shows_obstacles_and_writes_nothing(c, data, tmp_path):
    knowledge = data["knowledge"]
    knowledge.assess(data["claim"], decision="confirmed", note="ok", actor="jutta", state=2)
    page = c.get("/artikel").text
    post(c, "/artikel", page, title="A", slug="a", kind="artikel")
    write(c, "a", BODY.format(claim=data["claim"]))  # its source is an internal upload
    review_all(c, "a")
    article = c.get("/artikel/a").text
    post(c, "/artikel/a/status", article, to="in_review", basis_version="1")
    post(c, "/artikel/a/status", article, to="approved", purpose="Weitergabe", basis_version="1")
    check = run_job(c, post(c, "/artikel/a/vorpruefung", c.get("/artikel/a/export").text, purpose="Weitergabe",
                            basis_version="1")).text
    assert "kein Export möglich" in check and "interner Upload" in check and "Keine Hindernisse" not in check
    assert not (tmp_path / "exporte").exists() or not any((tmp_path / "exporte").iterdir())


def test_every_writing_form_needs_the_csrf_token(c, data):
    for path in ("/artikel", "/artikel-import", "/artikel/a/speichern", "/artikel/a/status", "/artikel/a/export",
                 "/artikel/a/vorpruefung",
                 "/kommentar/1/erledigt", "/vorschlag/1/uebernehmen"):
        assert c.post(path, data={"csrf": "0" * 64}, headers={"Origin": BASE}).status_code == 403
    assert Articles(KnowledgeStore(context(c.app.state.config.store, "fall"), AUTHORITY)).articles() == []


# -- three areas: navigation, work, context ---------------------------------------------------------

def test_every_page_has_the_navigation_with_planned_areas_marked_as_such(c, data):
    page = c.get("/artikel").text
    nav = page.split('<nav class="leiste"')[1].split("</nav>")[0]
    for working in ('href="/"', 'href="/faelle"', 'href="/quellen"', 'href="/pruefungen"', 'href="/artikel"',
                    'href="/dossiers"', 'href="/exporte"'):
        assert working in nav
    for planned in ("Wissensbibliothek", "Organisationen", "Buchprojekte"):
        assert re.search(rf'<span class="geplant" aria-disabled="true">{planned} <span class="geplant-hinweis">Phase C',
                         nav), planned
    assert 'href="/artikel" aria-current="page"' in nav
    assert 'href="/faelle" aria-current="page"' in c.get(f"/aussage/{data['claim']}").text


def test_the_original_passage_stands_beside_the_claim_and_decisions_in_the_context_area(c, data):
    data["knowledge"].assess(data["claim"], decision="confirmed", note="geprüft am Original", actor="jutta", state=2)
    page = c.get(f"/aussage/{data['claim']}").text
    main, aside = page.split('<aside class="kontext"')
    assert "geprüft am Original" in aside and "Phase C" in aside and "<mark>" not in aside
    assert "<mark>" in main and "/pruefen" in main  # C1.0d: the passage with context right at the claim


def test_overview_open_reviews_exports_and_dossiers(c, data):
    overview = c.get("/").text
    assert "<h1>Übersicht</h1>" in overview and ">1</a>" in overview  # one case
    reviews = c.get("/pruefungen").text
    assert f"/aussage/{data['claim']}" in reviews  # quote verified, support still open
    assert "Noch keine Exporte" in c.get("/exporte").text
    page = c.get("/artikel").text
    post(c, "/artikel", page, title="Dossier Altersvorsorge", slug="dossier-av", kind="dossier")
    post(c, "/artikel", page, title="Kurznotiz", slug="notiz", kind="notiz")
    dossiers = c.get("/dossiers").text
    assert "Dossier Altersvorsorge" in dossiers and "Kurznotiz" not in dossiers


# -- review of #152 ---------------------------------------------------------------------------------

def _approved(c, claim):
    page = c.get("/artikel").text
    post(c, "/artikel", page, title="A", slug="a", kind="artikel")
    write(c, "a", BODY.format(claim=claim))
    review_all(c, "a")
    article = c.get("/artikel/a").text
    post(c, "/artikel/a/status", article, to="in_review", basis_version="1")
    post(c, "/artikel/a/status", article, to="approved", purpose="Weitergabe", basis_version="1")
    return article


def test_a_stale_page_cannot_act_on_a_newer_version(c, data, public_claim):
    old_article = _approved(c, public_claim)
    old_passage = c.get("/artikel/a/passage/3").text
    old_export = c.get("/artikel/a/export").text
    write(c, "a", BODY.format(claim=public_claim) + "\nNachtrag. {: .ueberleitung}\n", basis="1")  # version 2
    for path, page, fields in (
            ("/artikel/a/kommentar", old_article, {"text": "zu Version 1 gemeint"}),
            ("/artikel/a/passage/3/vorschlag", old_passage, {"text": "Neu. {: .ueberleitung}"}),
            ("/artikel/a/status", old_article, {"to": "withdrawn", "note": "gilt für Version 1"}),
            ("/artikel/a/wiederherstellen", old_article, {"number": "1"}),  # as from a page showing version 1
            ("/artikel/a/vorpruefung", old_export, {"purpose": "Weitergabe"}),
            ("/artikel/a/export", old_export, {"purpose": "Weitergabe", "folder": "alt"})):
        response = post(c, path, page, basis_version="1", **fields)
        assert response.status_code == 400 and "Seite neu laden" in response.text, path
    articles = Articles(KnowledgeStore(context(c.app.state.config.store, "fall"), AUTHORITY))
    assert articles.comments("a") == [] and articles.proposals("a") == []
    assert articles.version("a")["status"] == "draft" and len(articles.versions("a")) == 2


def test_a_symbolic_link_cannot_lead_the_export_out_of_the_export_folder(c, data, public_claim, tmp_path):
    _approved(c, public_claim)
    outside = tmp_path / "draussen"
    outside.mkdir()
    (tmp_path / "exporte").mkdir(exist_ok=True)
    (tmp_path / "exporte" / "verweis").symlink_to(outside, target_is_directory=True)
    export = c.get("/artikel/a/export").text
    refused = post(c, "/artikel/a/export", export, purpose="Weitergabe", folder="verweis", basis_version="1")
    assert refused.status_code == 400 and "symbolischer Link" in refused.text
    assert list(outside.iterdir()) == []


def test_the_preflight_runs_only_as_a_protected_post(c, data, public_claim):
    _approved(c, public_claim)
    knowledge = KnowledgeStore(context(c.app.state.config.store, "fall"), AUTHORITY)
    checks_before = len(knowledge.evidence(public_claim)[0]["last_check"] or {})
    page = c.get("/artikel/a/export?zweck=Weitergabe").text  # a GET never runs it
    assert "Vorprüfung für" not in page
    assert knowledge.evidence(public_claim)[0]["last_check"] is None or checks_before
    export = c.get("/artikel/a/export").text
    assert c.post("/artikel/a/vorpruefung", data={"purpose": "Weitergabe", "basis_version": "1", "csrf": "0" * 64},
                  headers={"Origin": BASE}).status_code == 403
    assert knowledge.evidence(public_claim)[0]["last_check"] is None
    done = run_job(c, post(c, "/artikel/a/vorpruefung", export, purpose="Weitergabe", basis_version="1"))
    assert done.status_code == 200 and "Keine Hindernisse" in done.text
    assert knowledge.evidence(public_claim)[0]["last_check"]["method"] == "stored-text"


def test_the_status_history_shows_who_when_and_why(c, data):
    page = c.get("/artikel").text
    post(c, "/artikel", page, title="A", slug="a", kind="artikel")
    write(c, "a", "# A\n\nDer Satz ist alt. {: .meinung}\n")
    assert "Noch kein Statuswechsel" in c.get("/artikel/a/versionen").text
    article = c.get("/artikel/a").text
    assert post(c, "/artikel/a/status", article, to="in_review", note="Bitte <b>gegenlesen</b>",
                basis_version="1").status_code == 303
    history = c.get("/artikel/a/versionen").text
    assert "in fachlicher Prüfung" in history and "Bitte &lt;b&gt;gegenlesen&lt;/b&gt;" in history
    assert "<b>gegenlesen</b>" not in history


# -- C1.0a: what hindered work in the B7 acceptance --------------------------------------------------

def test_an_open_comment_stays_visible_and_resolvable_in_later_versions(c, data):
    page = c.get("/artikel").text
    post(c, "/artikel", page, title="A", slug="a", kind="artikel")
    write(c, "a", "# A\n\nDer Satz bleibt. {: .meinung}\n\nDer Satz geht. {: .meinung}\n")
    passage = c.get("/artikel/a/passage/2").text
    post(c, "/artikel/a/kommentar", passage, text="Quelle nachtragen?", position="2", basis_version="1")
    post(c, "/artikel/a/kommentar", c.get("/artikel/a/passage/3").text, text="Zu lang", position="3", basis_version="1")
    write(c, "a", "# A\n\nDer Satz bleibt. {: .meinung}\n\nDer Satz ist neu. {: .meinung}\n", basis="1")
    article = c.get("/artikel/a").text
    assert "Offen aus früheren Versionen" in article and "Quelle nachtragen?" in article and "Zu lang" in article
    assert "Wortlaut inzwischen geändert" in article  # passage 3 changed, passage 2 still stands
    here = c.get("/artikel/a/passage/2").text
    assert "Quelle nachtragen?" in here and "zu Version 1, Passage 2" in here
    assert "Zu lang" not in c.get("/artikel/a/passage/3").text
    comment = re.search(r'action="/kommentar/(\d+)/erledigt"', here).group(1)
    assert post(c, f"/kommentar/{comment}/erledigt", here, back="/artikel/a/passage/2").status_code == 303
    assert "Quelle nachtragen?" not in c.get("/artikel/a/passage/2").text


def test_obstacles_and_refusals_are_shown_in_german(c, data, public_claim):
    page = c.get("/artikel").text
    post(c, "/artikel", page, title="A", slug="a", kind="artikel")
    write(c, "a", "# A\n\nOhne Kennzeichnung.\n")
    article = c.get("/artikel/a").text
    assert "Hindernis: noch nicht geprüft" in article and "Hindernis: keine Kennzeichnung" in article
    assert "not reviewed" not in article and "no label" not in article
    refused = post(c, "/artikel/a/passage/2/pruefen", c.get("/artikel/a/passage/2").text, asserts_fact="ja",
                   basis="belegt", result="ok", basis_version="1")
    assert refused.status_code == 400 and "„belegt“ braucht mindestens eine zitierte Aussage" in refused.text


def test_a_refused_form_links_back_and_keeps_what_was_typed(c, data):
    page = c.get("/artikel").text
    post(c, "/artikel", page, title="A", slug="a", kind="artikel")
    write(c, "a", "# A\n\nErste Fassung. {: .meinung}\n")
    editor = c.get("/artikel/a/bearbeiten").text
    write(c, "a", "# A\n\nZweite Fassung. {: .meinung}\n", basis="1")
    stale = c.post("/artikel/a/speichern", data={"csrf": csrf(editor), "body": "Mein langer <b>Text</b>",
                                                 "basis_version": "1"},
                   headers={"Origin": BASE, "Referer": BASE + "/artikel/a/bearbeiten?ok=x"})
    assert stale.status_code == 400 and 'href="/artikel/a/bearbeiten">Zurück zur Seite' in stale.text
    assert "Mein langer &lt;b&gt;Text&lt;/b&gt;</textarea>" in stale.text and "<b>Text</b>" not in stale.text
    foreign = c.post("/artikel/a/speichern", data={"csrf": csrf(editor), "body": "x", "basis_version": "1"},
                     headers={"Origin": BASE, "Referer": "http://evil.example/artikel/a"})
    assert "Zurück zur Seite" not in foreign.text


def test_check_and_export_compute_the_preflight_once_and_show_progress(c, data, public_claim, tmp_path, monkeypatch):
    from open_intelligence.knowledge.export import Exporter
    _approved(c, public_claim)
    calls, original = [], Exporter.preflight

    def counted(self, *args, **kwargs):
        calls.append(kwargs.get("purpose"))
        return original(self, *args, **kwargs)
    monkeypatch.setattr(Exporter, "preflight", counted)
    export = c.get("/artikel/a/export").text
    assert "Prüfen und freigegebenen Export erzeugen" in export  # no preflight needed first
    done = run_job(c, post(c, "/artikel/a/export", export, purpose="Weitergabe", folder="einmal", basis_version="1"))
    assert done.status_code == 303 and calls == ["Weitergabe"]
    assert (tmp_path / "exporte" / "einmal" / "manifest.json").is_file()


def test_a_running_job_shows_its_step_and_refreshes(c, data):
    import threading
    release = threading.Event()

    def slow(progress):
        progress("Belege von A1 prüfen", 0, 2)
        release.wait(5)
        return {"obstacles": [], "sources": [], "claims": [], "marks": {}, "version": 1}
    page = c.get("/artikel").text
    post(c, "/artikel", page, title="A", slug="a", kind="artikel")
    write(c, "a", "# A\n\nText. {: .meinung}\n")
    job = c.app.state.jobs.start("preflight", "a", "Weitergabe", 1, slow)
    running = c.get(f"/artikel/a/auftrag/{job.id}").text
    assert 'http-equiv="refresh"' in running and "Belege von A1 prüfen (0 von 2)" in running
    try:
        again = c.app.state.jobs.start("export", "a", "Weitergabe", 1, slow)
    except RuntimeError as error:
        again = str(error)
    assert "läuft schon" in again
    release.set()
    while c.app.state.jobs.get(job.id).running:
        time.sleep(0.01)
    assert "Vorprüfung für „Weitergabe“" in c.get(f"/artikel/a/auftrag/{job.id}").text
    assert c.get("/artikel/b/auftrag/" + job.id).status_code == 400  # bound to its article


def test_the_current_title_is_shown_everywhere(c, data):
    page = c.get("/artikel").text
    post(c, "/artikel", page, title="Erster Titel", slug="a", kind="artikel")
    write(c, "a", "# Neuer Titel\n\nText. {: .meinung}\n")
    for path in ("/artikel", "/artikel/a", "/artikel/a/bearbeiten", "/artikel/a/versionen", "/artikel/a/export"):
        text = c.get(path).text
        assert "Neuer Titel" in text and "Erster Titel" not in text, path


def test_proposals_are_shown_on_their_passage_and_no_tools_reads_as_none(c, data):
    page = c.get("/artikel").text
    post(c, "/artikel", page, title="A", slug="a", kind="artikel")
    editor = c.get("/artikel/a/bearbeiten").text
    post(c, "/artikel/a/speichern", editor, body="# A\n\nAlt. {: .meinung}\n", tools="keine", basis_version="")
    passage = c.get("/artikel/a/passage/2").text
    post(c, "/artikel/a/passage/2/vorschlag", passage, text="Neu. {: .meinung}", basis_version="1")
    shown = c.get("/artikel/a/passage/2").text
    assert "Offener Vorschlag" in shown and "Neu. {: .meinung}" in shown and "/uebernehmen" in shown
    preview = c.get("/artikel/a/vorschau").text
    assert "ohne Hilfsmittel" in preview and "mit Hilfe von keine" not in preview


# -- C1.0c: protection level, blocking in the browser, affected passages ---------------------------

def _unset_protection(c):
    import json as _json
    from open_intelligence.data.scope import MANIFEST, WorkspaceRegistry
    registry = WorkspaceRegistry(c.app.state.config.store)
    path = registry.path(registry.resolve("fall").workspace_id) / MANIFEST
    data = _json.loads(path.read_text())
    data.pop("protection", None)
    path.write_text(_json.dumps(data))


def test_without_a_protection_level_nothing_is_exported_until_the_operator_sets_one(c, data, public_claim):
    _approved(c, public_claim)
    _unset_protection(c)
    overview = c.get("/").text
    assert "keine Schutzstufe festgelegt" in overview and "Schutzstufe: <strong>nicht festgelegt</strong>" in overview
    check = run_job(c, post(c, "/artikel/a/vorpruefung", c.get("/artikel/a/export").text, purpose="Weitergabe",
                            basis_version="1")).text
    assert "kein Export möglich" in check and "keine gültige Schutzstufe festgelegt" in check
    assert post(c, "/schutzstufe", overview, level="egal").status_code == 400
    assert post(c, "/schutzstufe", overview, level="keine_externe_ki").status_code == 303
    page = c.get("/").text
    assert "Schutzstufe: keine externe KI" in page and 'value="standard"' not in page  # only stricter is offered
    refused = post(c, "/schutzstufe", page, level="standard")
    assert refused.status_code == 400 and "nur verschärft" in refused.text
    check = run_job(c, post(c, "/artikel/a/vorpruefung", c.get("/artikel/a/export").text, purpose="Weitergabe",
                            basis_version="1")).text
    assert "Keine Hindernisse" in check  # a local released export is no external AI


def test_withdrawing_a_source_in_the_browser_marks_the_export_and_its_passages(c, data, public_claim):
    _approved(c, public_claim)
    export = c.get("/artikel/a/export").text
    assert run_job(c, post(c, "/artikel/a/export", export, purpose="Weitergabe", folder="vorher",
                           basis_version="1")).status_code == 303
    claim_page = c.get(f"/aussage/{public_claim}").text
    assert "Quelle zurückziehen: Textfassung" in claim_page
    version = re.search(r'name="kind" value="text_version"><input type="hidden" name="id" value="(\d+)"', claim_page)
    fields = {"kind": "text_version", "id": version.group(1), "claim": str(public_claim), "reason": "source_withdrawn"}
    unconfirmed = post(c, "/sperren", claim_page, delete="ja", **fields)
    assert unconfirmed.status_code == 400 and "ausdrücklich bestätigen" in unconfirmed.text
    done = post(c, "/sperren", claim_page, **fields)
    assert done.status_code == 303 and "Quelle zurückgezogen" in c.get(done.headers["location"]).text
    exports = c.get("/exporte").text
    assert "betroffen" in exports and f"Betroffene Passagen: 3 (A{public_claim})" in exports
    article = c.get("/artikel/a").text
    assert "Betroffene Exporte" in article and "Betroffen: Export 1 dieser Version" in article
    assert f'href="/artikel/a/passage/3">3</a> (A{public_claim})' in c.get("/artikel/a/export").text
    assert post(c, "/sperren", claim_page, kind="egal", id="1", claim=str(public_claim),
                reason="source_withdrawn").status_code == 400


def test_a_background_export_stops_when_the_level_is_removed_while_it_runs(c, data, public_claim, tmp_path,
                                                                          monkeypatch):
    from open_intelligence.knowledge.export import Exporter
    _approved(c, public_claim)
    original = Exporter.preflight

    def preflight_then_level_gone(self, *args, **kwargs):
        found = original(self, *args, **kwargs)  # passes with the level standard
        _unset_protection(c)                     # meanwhile the operator's level is gone
        return found
    monkeypatch.setattr(Exporter, "preflight", preflight_then_level_gone)
    done = run_job(c, post(c, "/artikel/a/export", c.get("/artikel/a/export").text, purpose="Weitergabe",
                           folder="waehrenddessen", basis_version="1"))
    assert done.status_code == 400 and "Kein Export" in done.text and "keine gültige Schutzstufe" in done.text
    assert not (tmp_path / "exporte" / "waehrenddessen").exists()
    assert "Noch keine." in c.get("/artikel/a/export").text


# -- C1.0d: review effort by kind of rendering --------------------------------------------------------

def test_a_verbatim_claim_is_made_in_the_browser_and_waits_for_no_one(c, data):
    import html
    case = c.get("/fall/altersvorsorge").text
    doc = html.unescape(re.search(r'<select id="vdoc" name="doc" required><option value=\'([^\']+)\'', case).group(1))
    made = post(c, "/fall/altersvorsorge/woertlich", case, doc=doc, quote=QUOTE_TEXT, kind="quellenaussage")
    assert made.status_code == 303
    claim = int(re.search(r"/aussage/(\d+)", made.headers["location"]).group(1))
    page = c.get(f"/aussage/{claim}").text
    assert "Wortlaut technisch geprüft" in page and "nicht nötig (wörtlich)" in page
    assert "Laut stellungnahme.txt: „" in page and "Verband &lt;b&gt;X&lt;/b&gt;" in page and "<b>X</b>" not in page
    assert f"/original/{data['statement'].retrieval_id}" in page and "<mark>" in page
    reviews = c.get("/pruefungen").text
    assert f"/aussage/{claim}\"" not in reviews and f"/aussage/{data['claim']}\"" in reviews
    # a quote that is not in the text gives no verbatim claim
    refused = post(c, "/fall/altersvorsorge/woertlich", case, doc=doc, quote="steht nirgends", kind="quellenaussage")
    assert refused.status_code == 400


def test_own_claims_state_their_rendering_and_more_research_is_listed_with_its_note(c, data, root):
    case = c.get("/fall/altersvorsorge").text
    assert post(c, "/fall/altersvorsorge/aussage", case, text="Ohne Angabe.", kind="tatsache").status_code == 400
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    with knowledge._db() as db:  # a claim from before C1.0d, stored without a rendering
        db.execute("UPDATE claims SET rendering = NULL WHERE id = ?", (data["claim"],))
    page = c.get(f"/aussage/{data['claim']}").text
    assert "Menschliche Prüfung nötig: Wiedergabe unbekannt" in page  # a claim from before C1.0d
    assert post(c, f"/aussage/{data['claim']}/pruefen", page, decision="research", note="Zweite Quelle suchen",
                state="2").status_code == 303
    reviews = c.get("/pruefungen").text
    assert "weitere Recherche verlangt" in reviews and "Zweite Quelle suchen" in reviews


def test_the_original_opens_as_plain_text_or_pdf_never_as_a_web_page(c, data, root):
    response = c.get(f"/original/{data['statement'].retrieval_id}")
    assert response.status_code == 200 and response.headers["content-type"].startswith("text/plain")
    assert response.headers["x-content-type-options"] == "nosniff"
    html_original = put(root, "<html><script>alert(1)</script></html>", "seite.html")
    shown = c.get(f"/original/{html_original.retrieval_id}")
    assert shown.headers["content-type"].startswith("text/plain")  # never rendered as HTML
    assert c.get("/original/000000000000").status_code == 400
    pdf = put(root, "%PDF-1.4 kein echtes PDF", "bericht.pdf")
    opened = c.get(f"/original/{pdf.retrieval_id}")
    assert opened.headers["content-type"] == "application/pdf"
    assert opened.headers["content-disposition"].startswith("inline")  # the browser shows it; #page=N jumps there
    assert "default-src 'none'" in opened.headers["content-security-policy"]


def test_take_over_and_joint_review_in_the_browser(c, data, public_claim):
    page = c.get("/artikel").text
    post(c, "/artikel", page, title="A", slug="a", kind="artikel")
    write(c, "a", "# A\n\n## Kosten\n\nZur Einordnung. {: .ueberleitung}\n")
    article = c.get("/artikel/a").text
    assert f'<option value="{public_claim}">A{public_claim}' in article
    taken = post(c, "/artikel/a/uebernehmen", article, claim=str(public_claim), after="3", basis_version="1")
    assert taken.status_code == 303 and "geprüft durch Übernahme" in c.get(taken.headers["location"]).text
    batch = c.get("/artikel/a/sammelpruefung").text
    assert 'name="p1"' in batch and 'name="p3"' in batch and "checked" not in batch  # nothing preset
    assert post(c, "/artikel/a/sammelpruefung", batch, basis_version="2").status_code == 400  # no decision
    done = post(c, "/artikel/a/sammelpruefung", batch, basis_version="2", p1="nein", p2="nein", p3="nein")
    assert done.status_code == 303
    assert "0 Hindernisse" in c.get("/artikel/a").text
