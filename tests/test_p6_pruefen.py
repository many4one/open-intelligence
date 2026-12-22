"""Paket 6, „Beim Prüfen“ and „Wege statt Sackgassen“ (r3-alltag-5, r3-alltag-10).

r3-alltag-5: a passage that cites a shared claim (``[[G:<uid>]]``) is reviewed on a page that shows that claim:
its text, its evidence, the purpose and the state of the share, read anew through ``knowledge.shared`` at every
call (``Articles.shared_claims``), and with content only while the share holds. The page no longer says that the
passage cites nothing. Lists of affected exports name the share.

r3-alltag-10: an approved article whose approval no longer holds is on the work list („Offene Prüfungen“), with
the way to its exports; the list of articles shows the title the latest version may show (``_shown``), not
``[gesperrt]`` because some other passage is hidden.
"""

import json
import sqlite3

import pytest

from open_intelligence.cli_common import context
from open_intelligence.core.foundation import Operation
from open_intelligence.knowledge import cli as knowledge_cli
from open_intelligence.knowledge import shared
from open_intelligence.knowledge.articles import HIDDEN, Articles
from open_intelligence.knowledge.export import Exporter
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from open_intelligence.data.original_store import OperatorAuthority, StoreError
from test_redaktion import client, root  # noqa: F401 - fixture
from test_redaktion_library import shown
from test_research import QUOTES
from test_shared_use import RELEASE, approved, article, foreign, library, reviewed, revoke
from test_shares import LIBRARY, PURPOSE, made, share  # noqa: F401 - fixture
from test_knowledge import AUTHORITY

CLAIM_TEXT = "Aussage aus fall: Position zum Kostendeckel."
UNKNOWN = "00000000-0000-4000-8000-000000000000"


def context_column(page: str) -> str:
    """The column beside the passage („Zitierte Aussagen“, „Prüfung“ …), as text."""
    return shown(page.split("<h2>Zitierte Aussagen</h2>")[1].split("<h2>Prüfung</h2>")[0])


# == r3-alltag-5: the shared claims of a passage ======================================================================

def test_the_shared_claims_are_read_through_the_shared_view_with_content_only_while_the_share_holds(root, made):
    record = share(root, made["fall"]["claim"])
    knowledge, articles = library(root)
    [item] = articles.shared_claims([record["uid"]])
    assert item["share"] == record["uid"] and item["status"] == shared.ACTIVE
    assert item["claim"]["text"] == CLAIM_TEXT and item["evidence"][0]["quote"] == QUOTES["fall"]
    assert item["purpose"] == PURPOSE and item["source"] == "fall"
    # a uid that is no share addressed to this workspace: listed, unavailable, without content
    [known, unknown] = articles.shared_claims([record["uid"], UNKNOWN])
    assert known["status"] == shared.ACTIVE
    assert unknown == {"share": UNKNOWN, "status": shared.UNAVAILABLE, "claim": None, "evidence": [],
                       "source": None, "purpose": None, "protection": None}
    assert articles.shared_claims([]) == []
    revoke(root, record)
    [item] = articles.shared_claims([record["uid"]])   # read anew: nothing is kept between two calls
    assert item["status"] == shared.REVOKED and item["claim"] is None and item["evidence"] == []
    assert not foreign(str(item))


def test_showing_the_shared_claims_needs_the_permission_to_pass_excerpts_on(root, made):
    record = share(root, made["fall"]["claim"])
    reading = OperatorAuthority("jutta", "open-source-research",
                                frozenset({Operation.READ, Operation.PROCESS, Operation.PERSIST}), "test")
    articles = Articles(KnowledgeStore(context(root, LIBRARY), reading))
    with pytest.raises(StoreError, match="denied"):
        articles.shared_claims([record["uid"]])
    with pytest.raises(StoreError, match="denied"):
        articles.shared_claims(["1"])   # asked before anything else, also for a mark that is no uid
    assert articles.shared_claims([]) == []   # nothing asked, nothing read


def test_share_records_that_cannot_be_read_show_nothing(root, made, monkeypatch):
    record = share(root, made["fall"]["claim"])
    article(root, record["uid"])

    def unreadable(*args, **kwargs):
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(shared, "received", unreadable)
    _, articles = library(root)
    [item] = articles.shared_claims([record["uid"]])
    assert item["status"] == shared.UNAVAILABLE and item["claim"] is None and item["evidence"] == []
    column = context_column(client(root, LIBRARY).get("/artikel/notiz/passage/2").text)
    assert "derzeit nicht verwendbar" in column and CLAIM_TEXT not in column


def test_the_review_page_of_a_passage_shows_the_shared_claim_it_cites(root, made):
    record = share(root, made["fall"]["claim"])
    article(root, record["uid"])
    c = client(root, LIBRARY)
    column = context_column(c.get("/artikel/notiz/passage/2").text)
    assert CLAIM_TEXT in column and QUOTES["fall"] in column and PURPOSE in column
    assert record["uid"] in column and "Teilung gilt" in column
    assert "Keine." not in column
    # the title passage cites nothing: the sentence now names both kinds of mark
    title = context_column(c.get("/artikel/notiz/passage/1").text)
    assert "Keine." in title and "[[G:" in title


def test_the_editor_lists_the_shared_claims_of_the_text(root, made):
    record = share(root, made["fall"]["claim"])
    article(root, record["uid"])
    page = shown(client(root, LIBRARY).get("/artikel/notiz/bearbeiten").text.split("<h2>Belege dieses Textes</h2>")[1]
                 .split("<h2>")[0])
    assert CLAIM_TEXT in page and record["uid"] in page
    assert "zitiert noch keine" not in page


@pytest.mark.parametrize("ended", ["revoked", "changed"])
def test_a_share_that_no_longer_holds_shows_its_state_and_no_content(root, made, ended):
    from test_shared_use import store_of
    record = share(root, made["fall"]["claim"])
    article(root, record["uid"])
    c = client(root, LIBRARY)
    assert CLAIM_TEXT in context_column(c.get("/artikel/notiz/passage/2").text)   # read while it holds
    if ended == "revoked":
        revoke(root, record)
    else:
        store_of(root, "fall").add_quote(made["fall"]["claim"], sha256=made["fall"]["statement"].sha256,
                                         quote="Standarddepot", actor="jutta", direction="context")
    page = c.get("/artikel/notiz/passage/2").text
    column = context_column(page)
    assert record["uid"] in column and "Teilung gilt" not in column
    assert ("widerrufen" if ended == "revoked" else "erneut zu teilen") in column
    assert not foreign(page) and PURPOSE in column
    editor = c.get("/artikel/notiz/bearbeiten")
    assert editor.status_code != 200 or not foreign(editor.text)


def test_the_lists_of_affected_exports_name_the_share(root, made, tmp_path):
    record = share(root, made["fall"]["claim"])
    articles = approved(article(root, record["uid"]))
    Exporter(articles).export("notiz", tmp_path / "export", purpose=RELEASE, actor="jutta")
    revoke(root, record)
    c = client(root, LIBRARY)
    for address in ("/exporte", "/artikel/notiz/export", "/artikel/notiz"):
        page = shown(c.get(address).text)
        assert "2 ()" not in page, address
        assert f"G:{record['uid']}" in page, address
        assert not foreign(page), address


# == r3-alltag-10: the work list and the title in the list of articles ===============================================

SECRET = "Der Vorstand hat die Rückstellung für das Verfahren um vierzig Millionen Euro erhöht."


def test_the_list_of_articles_shows_the_title_when_only_another_passage_is_hidden(root):
    store = KnowledgeStore(context(root, "fall"), AUTHORITY)
    secret = store.add_claim(SECRET, kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    articles = Articles(store)
    articles.create("notiz", title="Notiz", actor="jutta")
    articles.save("notiz", f"# Notiz\n\n{SECRET}\n", actor="jutta")
    articles.create("geheim", title="Geheim", actor="jutta")
    articles.save("geheim", f"# {SECRET}\n\nEin eigener Absatz.\n", actor="jutta")
    assert not any(row["protected"] for row in articles.articles())
    store.block("claim", secret, reason="privacy", actor="jutta")
    rows = {row["slug"]: row for row in articles.articles()}
    assert rows["notiz"]["protected"] and rows["geheim"]["protected"]   # that something is hidden, not what
    assert articles.version("notiz")["protected"] and articles.version("notiz")["title"] == "Notiz"
    assert rows["notiz"]["title"] == "Notiz"          # as on the article page
    assert rows["geheim"]["title"] == HIDDEN          # the title passage itself is hidden: it stays hidden
    page = client(root).get("/artikel").text
    assert "Notiz" in shown(page) and "Teile gesperrt" in shown(page) and SECRET not in page


def command_line(root, *argv, capsys):
    """What ``knowledge article …`` gives on the command line: (its text, its JSON)."""
    args = ["--actor", "jutta", "--store", str(root), "--workspace", "fall"]
    assert knowledge_cli.main([*argv, *args]) == 0
    lines = capsys.readouterr().out
    assert knowledge_cli.main([*argv, *args, "--json"]) == 0
    return lines, json.loads(capsys.readouterr().out)


def test_a_title_without_heading_that_repeats_hidden_wording_stays_hidden_in_every_list(root, capsys):
    """No ``# `` heading: the version takes the article's stored title, which no passage carries. When that title
    repeats a wording that is then blocked, every list hides it (articles(), /artikel, ``article list``). A title
    in other words stays shown although a passage of the body is hidden: the list shows the title as the article
    page does (owner decision of 18.12.2026)."""
    store = KnowledgeStore(context(root, "fall"), AUTHORITY)
    secret = store.add_claim(SECRET, kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    articles = Articles(store)
    articles.create("ohne", title=SECRET, actor="jutta")
    articles.save("ohne", f"{SECRET}\n\nEin eigener Absatz.\n", actor="jutta")
    articles.create("anders", title="Eigene Worte", actor="jutta")
    articles.save("anders", f"{SECRET}\n\nEin eigener Absatz.\n", actor="jutta")
    assert not any(p["kind"] == "title" for p in articles.passages("ohne") + articles.passages("anders"))
    # nothing hidden yet: the titles are shown
    assert [row["title"] for row in articles.articles()] == [SECRET, "Eigene Worte"]
    store.block("claim", secret, reason="privacy", actor="jutta")
    rows = articles.articles()
    assert [row["title"] for row in rows] == [HIDDEN, "Eigene Worte"] and all(row["protected"] for row in rows)
    assert articles.version("anders")["title"] == "Eigene Worte"     # as on the article page
    page = client(root).get("/artikel").text
    assert "Teile gesperrt" in shown(page) and SECRET not in page
    lines, rows = command_line(root, "article", "list", capsys=capsys)
    assert lines.splitlines() == [f"ohne: {HIDDEN} (artikel, Version 1, draft)",
                                  "anders: Eigene Worte (artikel, Version 1, draft)"]
    assert [row["title"] for row in rows] == [HIDDEN, "Eigene Worte"]
    assert all(row["protected"] is True for row in rows)
    assert SECRET not in json.dumps(rows)


def test_a_version_title_that_is_no_passage_is_hidden_when_it_repeats_hidden_wording(root, capsys):
    """The title a version takes from the article (no heading) is not a passage, so no passage check hides it.
    ``_shown`` asks it as it asks a passage: on the article page, in the version and on the command line it is
    hidden while it repeats a hidden wording, and the version counts as protected (it cannot be restored)."""
    store = KnowledgeStore(context(root, "fall"), AUTHORITY)
    secret = store.add_claim(SECRET, kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    articles = Articles(store)
    articles.create("ohne", title=SECRET, actor="jutta")
    articles.save("ohne", "Ein eigener Absatz in eigenen Worten.\n", actor="jutta")
    articles.save("ohne", "Ein zweiter Absatz in eigenen Worten.\n", actor="jutta")
    assert articles.version("ohne")["title"] == SECRET and not articles.version("ohne")["protected"]
    store.block("claim", secret, reason="privacy", actor="jutta")
    version = articles.version("ohne")
    assert version["title"] == HIDDEN and version["protected"] and not version["hidden_passages"]
    assert version["body"] == "Ein zweiter Absatz in eigenen Worten.\n"    # the text itself stays shown
    assert all(v["title"] == HIDDEN for v in articles.versions("ohne"))
    page = client(root).get("/artikel/ohne").text
    assert "Ein zweiter Absatz in eigenen Worten." in shown(page) and SECRET not in page
    [row] = articles.articles()
    assert row["title"] == HIDDEN and row["protected"]
    lines, out = command_line(root, "article", "show", "ohne", capsys=capsys)
    assert SECRET not in lines + json.dumps(out) and out["title"] == HIDDEN
    with pytest.raises(KnowledgeError, match="cannot be restored"):
        articles.restore("ohne", 1, actor="jutta")


def test_an_approved_article_whose_approval_no_longer_holds_is_on_the_work_list(root, made, tmp_path):
    record = share(root, made["fall"]["claim"])
    articles = approved(article(root, record["uid"]))
    Exporter(articles).export("notiz", tmp_path / "export", purpose=RELEASE, actor="jutta")
    c = client(root, LIBRARY)
    assert "/artikel/notiz" not in c.get("/pruefungen").text.split("Artikel mit Hindernissen")[1]
    revoke(root, record)
    part = c.get("/pruefungen").text.split("Artikel mit Hindernissen")[1]
    assert 'href="/artikel/notiz"' in part and 'href="/artikel/notiz/export"' in part
    assert "Freigabe gilt nicht mehr" in shown(part) and "Kein Artikel" not in shown(part)
    [item] = articles.waiting()
    assert item["slug"] == "notiz" and item["lapsed"] is True and item["latest"]["status"] == "approved"


def test_the_work_list_still_lists_drafts_with_obstacles_and_nothing_else(root, made):
    record = share(root, made["fall"]["claim"])
    articles = article(root, record["uid"])
    [item] = articles.waiting()
    assert item["slug"] == "notiz" and item["lapsed"] is False and item["problems"] >= 1
    reviewed(articles)
    assert articles.waiting() == []
