"""A claim shared with another workspace, and the purpose of an existing share, are asked for wording hidden in the
public area too (25.12.2026): when the share is made and at every reading of it, on both sides."""

import json
import sqlite3

import pytest

from open_intelligence.cases.store import CaseStore
from open_intelligence.cli_common import context
from open_intelligence.data.original_store import StoreError
from open_intelligence.knowledge import store as knowledge_store
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from open_intelligence.redaktion.messages import german
from test_case_package import put
from test_redaktion import client, root  # noqa: F401 - fixture
from test_redaktion_library import EVERYTHING
from test_research import QUOTES, TEXTS, store_of
from test_shares import LIBRARY, PURPOSE, made, received, share  # noqa: F401 - fixture

TEXT = "Nicht geteilte Aussage zum Standarddepot."          # the text of the claim ``made["private"]``
THERE = "of the public area"


def hide_there(root, wording=TEXT) -> int:
    k = KnowledgeStore(context(root, None), EVERYTHING)
    claim = k.add_claim(wording, kind="hypothese", rendering="interpretation", actor="jutta")
    k.block("claim", claim, reason="privacy", actor="jutta")
    return claim


def hide_quote_there(root, made) -> int:
    """The quote of the shared claim, hidden in the public area, which holds the same document."""
    sha = made["fall"]["statement"].sha256
    assert put(root, TEXTS["fall"].encode(), "stellungnahme.txt", "dip").sha256 == sha
    k = KnowledgeStore(context(root, None), EVERYTHING)
    claim = k.add_claim("Eine öffentliche Aussage dazu.", kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    evidence = k.add_quote(claim, sha256=sha, quote=QUOTES["fall"], actor="jutta")["evidence"]
    k.block("evidence", evidence, reason="privacy", actor="jutta")
    return evidence


def damage(root) -> None:
    with sqlite3.connect(context(root, None).directory / "wissen.sqlite3") as db:
        db.execute(f"PRAGMA user_version = {knowledge_store.SCHEMA_VERSION - 1}")


def shares(root) -> list:
    return store_of(root, "fall").shares()


def test_a_claim_whose_text_is_hidden_there_is_not_shared(root, made):
    hide_there(root)
    with pytest.raises(KnowledgeError) as error:
        share(root, made["private"])
    said = str(error.value)
    assert f"hands on hidden wording (its text repeats the wording of hidden claim A1 {THERE})" in said and TEXT not in said
    assert german(said).endswith("gibt gesperrten Wortlaut weiter (ihr Text wiederholt den Wortlaut der gesperrten Aussage "
                                 "A1 des öffentlichen Bereichs); sie wird nicht geteilt.")
    assert shares(root) == [] and received(root) == []


def test_a_claim_whose_quote_is_at_a_place_hidden_there_is_not_shared(root, made):
    evidence = hide_quote_there(root, made)
    with pytest.raises(KnowledgeError, match=f"holds the quote of hidden evidence {evidence} {THERE}"):
        share(root, made["private"])
    assert shares(root) == []


@pytest.mark.parametrize("what", ["text", "quote"])
def test_a_claim_shared_before_is_given_no_more(root, made, what):
    share(root, made["private"])
    [item] = received(root)
    assert item["status"] == "active" and item["claim"]["text"] == TEXT
    hide_there(root) if what == "text" else hide_quote_there(root, made)
    [item] = received(root)
    said = json.dumps(item, ensure_ascii=False, default=str)
    assert item["status"] == "unavailable" and TEXT not in said and QUOTES["fall"] not in said


def test_the_purpose_of_a_share_made_before_is_hidden_on_both_sides(root, made):
    share(root, made["private"])
    assert shares(root)[0]["purpose"] == received(root)[0]["purpose"] == PURPOSE
    hide_there(root, PURPOSE)
    assert shares(root)[0]["purpose"] == received(root)[0]["purpose"] == "[gesperrt]"
    assert received(root)[0]["status"] == "active"              # the claim itself is not touched


def test_while_the_public_area_cannot_be_asked_nothing_is_shared_or_given(root, made):
    share(root, made["private"])
    other = made["fall"]["claim"]
    hide_there(root, "Ein anderer gesperrter Satz, der hier nirgends steht.")
    assert received(root)[0]["status"] == "active"
    damage(root)
    with pytest.raises((KnowledgeError, StoreError)):
        share(root, other)
    [item] = received(root)
    assert item["status"] == "unavailable" and item["purpose"] == "[gesperrt]" and item["claim"] is None
    assert len(shares(root)) == 1 and shares(root)[0]["purpose"] == "[gesperrt]"


def test_a_claim_is_asked_there_under_the_lock_too(root, made, monkeypatch):
    """The purpose is asked before; the claim is asked once more where the share is stored."""
    real, asked = KnowledgeStore._share_purpose, []

    def late(self, purpose):
        real(self, purpose)
        asked.append(purpose)
        if len(asked) == 2:         # the second time right before the shares are stored
            hide_there(root)
    monkeypatch.setattr(KnowledgeStore, "_share_purpose", late)
    with pytest.raises(KnowledgeError, match="hands on hidden wording"):
        share(root, made["private"])
    assert shares(root) == []


def test_the_name_of_the_document_is_asked_too(root, made):
    title = "Stellungnahme von Frau Beispiel zum Entwurf"
    cases = CaseStore(context(root, "fall"))
    cases.correct("reform-fall", member=cases.members("reform-fall")[0].id, label=title, actor="jutta", authority=EVERYTHING)
    share(root, made["fall"]["claim"])
    assert received(root)[0]["evidence"][0]["title"] == title
    hide_there(root, title)
    [item] = received(root)
    assert item["status"] == "active" and item["evidence"][0]["title"] == "[gesperrt]"
    assert item["evidence"][0]["quote"] == QUOTES["fall"] and title not in json.dumps(item, ensure_ascii=False, default=str)


@pytest.mark.parametrize("area", ["fall", None])
def test_nothing_is_shared_while_a_hidden_wording_lacks_its_mark(root, made, area):
    if area is None:
        hide_there(root)
    else:
        k = store_of(root, "fall")
        k.block("claim", k.add_claim(TEXT, kind="hypothese", rendering="interpretation", actor="jutta"),
                reason="privacy", actor="jutta")
    with sqlite3.connect(context(root, area).directory / "wissen.sqlite3") as db:
        db.execute("DELETE FROM wording_marks")
    with pytest.raises((KnowledgeError, StoreError), match="marks of (its|the) wordings"):
        share(root, made["private"])
    assert shares(root) == []


@pytest.mark.parametrize("page", ["/", "/geteilt", "/pruefungen", "/artikel", "/artikel/bericht", "/sammlungen"])
def test_the_pages_of_the_redaktion_stay_open_while_the_public_area_cannot_be_asked(root, made, page):
    from open_intelligence.knowledge.articles import Articles
    secret = "Ein langer eigener Absatz im Text, der gesucht werden kann."
    articles = Articles(store_of(root, "fall"))
    articles.create("bericht", title="Bericht über die Reform der Altersvorsorge", actor="jutta")
    articles.save("bericht", f"# Bericht über die Reform der Altersvorsorge\n\n{secret} {{: .einordnung}}\n", actor="jutta")
    hide_there(root)
    c = client(root)
    assert c.get(page).status_code == 200
    damage(root)
    answer = c.get(page)
    assert answer.status_code == 200 and secret not in answer.text
    if page == "/artikel/bericht":
        assert "Der Text wird gerade nicht gezeigt" in answer.text and "knowledge migrate" in answer.text


def test_an_open_wording_there_changes_nothing(root, made):
    k = KnowledgeStore(context(root, None), EVERYTHING)
    k.add_claim(TEXT, kind="hypothese", rendering="interpretation", actor="jutta")
    share(root, made["private"])
    assert received(root)[0]["status"] == "active" and received(root)[0]["purpose"] == PURPOSE


def test_the_lists_say_that_an_approval_cannot_be_checked_now(root, made, capsys):
    from open_intelligence.knowledge.articles import Articles
    from open_intelligence.knowledge.collections import Collections
    articles = Articles(store_of(root, "fall"))
    articles.create("bericht", title="Bericht", actor="jutta")
    articles.save("bericht", "# Bericht\n\nEin eigener Satz, lang genug zum Suchen. {: .einordnung}\n", actor="jutta")
    for p in articles.passages("bericht"):
        articles.review("bericht", p["position"], asserts_fact=False, basis="keine_tatsache", actor="anna", result="ok")
    articles.set_status("bericht", "in_review", actor="jutta")
    articles.set_status("bericht", "approved", actor="anna", purpose="Weitergabe")
    collections = Collections(articles)
    collections.create("slg", title="Sammlung", kind="dossier", actor="jutta")
    collections.save("slg", [("bericht", 1)], actor="jutta")
    collections.approve("slg", purpose="Weitergabe", actor="anna")
    hide_there(root)
    c = client(root)
    pages = ("/", "/artikel", "/artikel/bericht", "/pruefungen", "/sammlungen", "/sammlung/slg")
    for page in pages:
        assert "gerade nicht prüfbar" not in c.get(page).text
    damage(root)
    for page in pages:
        said = c.get(page).text
        assert "gerade nicht prüfbar" in said and "gilt nicht mehr" not in said, page
    assert "/artikel/bericht/export" in c.get("/pruefungen").text
    # the command line says the same
    from open_intelligence.knowledge.cli import main
    for command in (["collection", "list"], ["collection", "approval", "slg"], ["article", "approval", "bericht"]):
        capsys.readouterr()
        main([*command, "--store", str(root), "--workspace", "fall", "--actor", "jutta"])
        said = capsys.readouterr().out
        assert "gerade nicht prüfbar" in said and "gilt nicht" not in said, said
    # what ended for sure is said to have ended
    articles.set_status("bericht", "withdrawn", actor="anna", note="doch nicht")
    for page in ("/sammlungen", "/sammlung/slg"):
        said = c.get(page).text
        assert "gerade nicht prüfbar" not in said and "gilt nicht mehr" in said, page


def test_the_page_of_a_collection_without_a_version_hides_its_title(root, made):
    from open_intelligence.knowledge.articles import Articles
    from open_intelligence.knowledge.collections import Collections
    title = "Sammlung ohne Fassung zur Altersvorsorge"
    Collections(Articles(store_of(root, "fall"))).create("slg", title=title, kind="dossier", actor="jutta")
    c = client(root)
    assert title in c.get("/sammlung/slg").text
    hide_there(root, title)
    page = c.get("/sammlung/slg")
    assert page.status_code == 200 and title not in page.text and "[gesperrt]" in page.text
