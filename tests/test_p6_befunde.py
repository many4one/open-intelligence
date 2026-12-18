"""Paket 6 (#207), findings of the review of 18.12.2026.

1. The status form preselects no move (a placeholder „bitte wählen“, required), and a purpose or a case typed for
   an approval is never dropped while another move is made: the Redaktion passes them on and the shared rule
   (``Articles.set_status``) refuses them on a move that is no approval.
2. The editor of a version whose title alone is hidden says so and names the way (a new title line), instead of
   an empty note about hidden passages.
3. ``claim_fingerprint`` counts the ended replacements only once one is recorded, so a claim index built before
   the step to 18 stays current while nothing was ended.
4. The list of articles shows the title as the article page does (owner decision of 18.12.2026): the real title,
   ``[gesperrt]`` only when the title itself carries hidden wording.
"""

from __future__ import annotations

import re
import sqlite3

import pytest

from open_intelligence.cli_common import context
from open_intelligence.knowledge import store as knowledge_store
from open_intelligence.knowledge.articles import HIDDEN, Articles
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore

from test_articles import PURPOSE, approve, articles, knowledge, no_network, review_all_ok, rules  # noqa: F401
from test_knowledge import AUTHORITY
from test_p6_hilfsmittel import BODY, _shown, c  # noqa: F401 - fixture
from test_p6_rueckweg import REASON, _old_store, _store
from test_redaktion import client, post, root  # noqa: F401 - fixture
from test_redaktion_library import shown

SECRET = "Der Vorstand hat die Rückstellung für das Verfahren um vierzig Millionen Euro erhöht."


# == 1. the status form ===============================================================================================

def _select(page: str, slug: str = "a") -> str:
    form = page.split(f'action="/artikel/{slug}/status"')[1].split("</form>")[0]
    return re.search(r'<select id="to" name="to"[^>]*>.*?</select>', form, re.S).group(0)


def _in_review(articles):
    articles.create("a", title="A", actor="jutta")
    articles.save("a", BODY, actor="jutta")
    articles.set_status("a", "in_review", actor="jutta")


def test_the_status_form_preselects_no_move(c, articles):
    _in_review(articles)
    for status in ("in_review", "approved"):
        if status == "approved":
            review_all_ok(articles, "a")
            approve(articles, "a")
        assert articles.version("a")["status"] == status
        select = _select(c.get("/artikel/a").text)
        assert re.search(r"<select [^>]*\brequired\b", select), status
        options = re.findall(r"<option[^>]*>", select)
        assert options[0] == '<option value="" selected disabled>', status
        assert sum("selected" in o for o in options) == 1, status   # only the placeholder
        assert "bitte wählen" in select


def test_a_purpose_typed_for_another_move_is_refused_and_nothing_changes(c, articles):
    _in_review(articles)
    review_all_ok(articles, "a")
    approve(articles, "a")
    before = articles.version("a")
    assert before["status"] == "approved" and articles.approval("a")["holds"]
    for fields in ({"purpose": "Weitergabe an X", "case": ""}, {"purpose": "", "case": "fall"}):
        response = post(c, "/artikel/a/status", c.get("/artikel/a").text, to="draft", basis_version="1", note="",
                        **fields)
        assert "Nur eine Freigabe nennt einen Zweck oder einen Fall." in _shown(response)
        after = articles.version("a")
        assert after["status"] == "approved" and after["approvals"] == before["approvals"]
        assert articles.approval("a")["holds"]
    # the shared rule itself
    with pytest.raises(KnowledgeError, match="only an approval states a purpose or a case"):
        articles.set_status("a", "draft", actor="jutta", purpose="Weitergabe an X")
    # without a purpose the move is made, as before
    response = post(c, "/artikel/a/status", c.get("/artikel/a").text, to="draft", basis_version="1", note="",
                    purpose="", case="")
    assert "Entwurf" in _shown(response) and articles.version("a")["status"] == "draft"


def test_a_status_form_without_a_move_is_refused(c, articles):
    _in_review(articles)
    page = c.get("/artikel/a").text
    for fields in ({}, {"to": ""}):
        response = post(c, "/artikel/a/status", page, basis_version="1", note="", purpose="", case="", **fields)
        assert "Bitte den neuen Status wählen." in _shown(response)
        assert articles.version("a")["status"] == "in_review"


# == 2. the editor of a version whose title alone is hidden ==========================================================

def test_the_editor_names_a_hidden_title_and_the_way_and_no_empty_passage_note(root):
    store = KnowledgeStore(context(root, "fall"), AUTHORITY)
    secret = store.add_claim(SECRET, kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    articles = Articles(store)
    articles.create("ohne", title=SECRET, actor="jutta")
    articles.save("ohne", "Ein eigener Absatz in eigenen Worten.\n", actor="jutta")
    articles.create("mit", title="Mit", actor="jutta")
    articles.save("mit", f"# Mit\n\n{SECRET}\n\nEin eigener Absatz.\n", actor="jutta")
    store.block("claim", secret, reason="privacy", actor="jutta")
    version = articles.version("ohne")
    assert version["protected"] == "the title is hidden" and not version["hidden_passages"]
    page = client(root).get("/artikel/ohne/bearbeiten").text
    assert "Gesperrt: Passage" not in page
    assert "Der Titel von Version 1 ist gesperrt" in page and "neuen Titelzeile „# …“" in page
    assert SECRET not in page
    # a version with a hidden passage keeps its note naming the passage
    page = client(root).get("/artikel/mit/bearbeiten").text
    assert "Gesperrt: Passage 2." in page and "Der Titel von Version" not in page


# == 3. the claim fingerprint and the step to 18 ======================================================================

def test_the_claim_fingerprint_stays_over_the_step_to_18_until_a_replacement_is_ended(root, monkeypatch):
    with monkeypatch.context() as held:
        held.setattr(knowledge_store, "SCHEMA_VERSION", 17)
        claim, successor = _old_store(root, 17, monkeypatch)
        before = _store(root).claim_fingerprint()
    knowledge = _store(root)
    report = knowledge.migrate()
    assert (report["from"], report["to"]) == (17, 18)
    with sqlite3.connect(knowledge.path) as db:
        assert db.execute("SELECT count(*) FROM supersession_ends").fetchone()[0] == 0
    assert knowledge.claim_fingerprint() == before          # nothing ended: an index built before stays current
    knowledge.end_supersession(claim, successor, reason=REASON, actor="jutta")
    ended = knowledge.claim_fingerprint()
    assert ended != before
    # the recorded end itself counts, not only the new evidence state it gives the claim
    with monkeypatch.context() as held:
        held.setattr(knowledge_store, "_ends_kept", lambda: False)
        assert knowledge.claim_fingerprint() != ended


# == 4. the title in the list of articles =============================================================================

def test_the_list_shows_the_title_of_a_version_without_heading_as_the_article_page(root):
    store = KnowledgeStore(context(root, "fall"), AUTHORITY)
    secret = store.add_claim(SECRET, kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    articles = Articles(store)
    articles.create("bericht", title="Bericht", actor="jutta")
    articles.save("bericht", f"{SECRET}\n\nEin eigener Absatz.\n", actor="jutta")
    articles.create("geheim", title=SECRET, actor="jutta")
    articles.save("geheim", "Ein eigener Absatz in eigenen Worten.\n", actor="jutta")
    store.block("claim", secret, reason="privacy", actor="jutta")
    assert not any(p["kind"] == "title" for p in articles.passages("bericht"))
    rows = {row["slug"]: row for row in articles.articles()}
    page = articles.version("bericht")
    assert page["hidden_passages"] and page["title"] == "Bericht"
    assert rows["bericht"]["title"] == page["title"] == "Bericht" and rows["bericht"]["protected"]
    assert rows["geheim"]["title"] == HIDDEN == articles.version("geheim")["title"]
    listing = client(root).get("/artikel").text
    assert "Bericht" in shown(listing) and SECRET not in listing
    article_page = client(root).get("/artikel/bericht").text
    assert "<h1>Bericht" in article_page


def test_the_list_hides_the_title_where_the_article_page_hides_it(root):
    """The list takes the title the article page shows (``_shown``), not only a check of the title's own words: a
    heading that cites a hidden claim, and hidden wording that runs across passages, give [gesperrt] in both."""
    store = KnowledgeStore(context(root, "fall"), AUTHORITY)
    secret = store.add_claim(SECRET, kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    articles = Articles(store)
    articles.create("zitiert", title="Zitiert", actor="jutta")
    articles.save("zitiert", f"# Harmloser Titel [[A{secret}]]\n\nEin eigener Absatz.\n", actor="jutta")
    first, rest = SECRET.split(" um ")
    articles.create("verteilt", title="Verteilt", actor="jutta")
    articles.save("verteilt", f"# Bericht\n\n{first}\n\num {rest}\n", actor="jutta")
    store.block("claim", secret, reason="privacy", actor="jutta")
    rows = {row["slug"]: row for row in articles.articles()}
    for slug in ("zitiert", "verteilt"):
        assert rows[slug]["title"] == articles.version(slug)["title"] == HIDDEN, slug
    listing = client(root).get("/artikel").text
    assert "Harmloser Titel" not in listing and SECRET not in listing
