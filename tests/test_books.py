"""Book projects (ADR-082, 1.1.2027): which texts belong into a book, in which order, and what is still missing.

B1 a person keeps the outline, and a page left open undoes nothing; B2 „Kapitel schreiben“ makes a text that stays off the site and is
nobody's own words; B3 how far a chapter is comes from its article; B4 hidden wording is neither kept nor shown; B5 a file nobody
wrote here is no book and is not written over; B6 the texts one after the other, to read and to print; B7 a person picks
articles and proposes chapters, for the book alone or with a web version, and a Claude session researches them."""

import html
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import threading
import time

import pytest

from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.knowledge import books, flowown
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.books import Books
from open_intelligence.knowledge.flowcheck import Checks
from open_intelligence.knowledge.lesung import ReadingError
from open_intelligence.knowledge.lesung_ablage import Orders
from open_intelligence.knowledge.store import KnowledgeError
from open_intelligence.redaktion.app import Config, create_app

from fixed_rules import FixedRules
from test_asking import a  # noqa: F401
from test_flow_article import MINE, t  # noqa: F401
from test_flow_build import DRAFT, b, store  # noqa: F401
from test_flow_export import released
from test_flow_filing import articles, beside, export, z  # noqa: F401
from test_flow_notes import n  # noqa: F401
from test_lesung import OPEN, RULES, SECRET, entries, reading, s  # noqa: F401
from test_lesung_redaktion import d, hide_quote  # noqa: F401
from test_redaktion import BASE, TOKEN, client, post

BOOK = {"titel": "Neue Gaskraftwerke nur für Dunkelflauten?", "untertitel": "Ein Gesetz und seine Folgen", "leitfrage": "Wer zahlt?"}
ONE = {"titel": "Wer mitgeredet hat", "worum": "Wünsche und Beschluss", "notiz": "Zahlen fehlen", "seiten": "12", "nummer": "ja", "web": "nein"}


def shelf(z) -> Books:
    return Books(articles(z), beside(z))


def page(z, book, more="") -> str:
    found = z["c"].get(f"/buecher/{book}{more}")
    assert found.status_code == 200, found.text
    return html.unescape(found.text)


def send(z, book, was, stand=None, **given):
    stand = shelf(z).shown(book)["stand"] if stand is None else stand
    return post(z["c"], f"/buecher/{book}", z["c"].get("/buecher").text, was=was, stand=str(stand), **given)


def made(z, *titles, **more) -> str:
    """A book with these chapters, in this order."""
    book = shelf(z).create(actor="jutta", **BOOK)
    for title in titles:
        there = shelf(z).shown(book)
        shelf(z).add(book, there["stand"], after=there["kapitel"][-1]["id"] if there["kapitel"] else "", actor="jutta",
                     **{**ONE, "titel": title, **more})
    return book


def chapters(z, book) -> list[dict]:
    return shelf(z).shown(book)["kapitel"]


def connected(z, slug="kosten") -> str:
    book = made(z, "Kosten")
    shelf(z).connect(book, shelf(z).shown(book)["stand"], chapters(z, book)[0]["id"], slug, actor="jutta")
    return book


def file_of(z, book):
    return shelf(z).folder / f"{book}.json"


# -- B1 ---------------------------------------------------------------------------------------------------------------------

def test_b1_a_book_and_its_chapters_are_kept_and_listed(z):
    assert "Noch kein Buch" in z["c"].get("/buecher").text
    answer = post(z["c"], "/buecher", z["c"].get("/buecher").text, **BOOK)
    assert answer.status_code == 303
    book = answer.headers["location"].split("?")[0].rsplit("/", 1)[1]
    for given in ({**ONE, "titel": "Einleitung", "nummer": "nein"}, ONE):
        there = chapters(z, book)
        assert send(z, book, "neu", nach=there[-1]["id"] if there else "", **given).status_code == 303
    assert [(one["nr"], one["titel"], one["stand"]) for one in chapters(z, book)] == [
        ("", "Einleitung", "geplant"), ("1", ONE["titel"], "geplant")]
    shown = page(z, book)
    assert all(words in shown for words in (*BOOK.values(), ONE["worum"], ONE["notiz"], "etwa 12 Seiten"))
    listed = html.unescape(z["c"].get("/buecher").text)
    assert BOOK["titel"] in listed and "<td>2</td><td>0</td>" in listed
    nav = listed.split('<nav class="leiste"')[1].split("</nav>")[0]
    assert '<a href="/buecher" aria-current="page">Buchprojekte</a>' in nav


def test_b1_chapters_move_change_and_go_and_no_text_goes_with_them(z):
    book = made(z, "A", "B", "C")
    first, second, third = (one["id"] for one in chapters(z, book))

    def order():
        return [one["titel"] for one in chapters(z, book)]
    assert send(z, book, "hoch", kapitel=third).status_code == 303 and order() == ["A", "C", "B"]
    assert send(z, book, "runter", kapitel=first).status_code == 303 and order() == ["C", "A", "B"]
    assert send(z, book, "hoch", kapitel=third).status_code == 400 and send(z, book, "runter", kapitel=second).status_code == 400
    assert send(z, book, "neu", nach="", **{**ONE, "titel": "Vorn"}).status_code == 303 and order() == ["Vorn", "C", "A", "B"]
    assert send(z, book, "aendern", kapitel=first, **{**ONE, "titel": "Anders", "seiten": ""}).status_code == 303
    assert chapters(z, book)[2] | {"titel": "Anders", "seiten": "", "id": first} == chapters(z, book)[2]
    assert send(z, book, "verbinden", kapitel=first, text="kosten").status_code == 303
    before = articles(z).version("kosten")["sha256"]
    assert send(z, book, "heraus", kapitel=first).status_code == 303 and order() == ["Vorn", "C", "B"]
    assert articles(z).version("kosten")["sha256"] == before


@pytest.mark.parametrize("was, given", [
    ("angaben", {**BOOK, "titel": "Spät"}), ("neu", {**ONE, "nach": ""}), ("aendern", ONE), ("hoch", {}), ("runter", {}), ("heraus", {}),
    ("verbinden", {"text": "kosten"}), ("loesen", {}), ("schreiben", {})])
def test_b1_a_page_left_open_changes_nothing(z, was, given):
    book = made(z, "A", "B", "C")
    old, middle = shelf(z).shown(book)["stand"], chapters(z, book)[1]["id"]
    shelf(z).change(book, old, actor="anna", **{**BOOK, "leitfrage": "Neu?"})
    before, known = file_of(z, book).read_bytes(), len(articles(z).articles())
    answer = send(z, book, was, stand=old, kapitel=middle, **given)
    assert answer.status_code == 400 and "inzwischen geändert" in answer.text
    if "notiz" in given:        # what was typed is handed back
        assert given["notiz"] in answer.text and given["worum"] in html.unescape(answer.text)
    assert file_of(z, book).read_bytes() == before and len(articles(z).articles()) == known


def test_b1_a_change_waits_for_the_one_under_way_and_is_then_refused(z):
    """Two windows at once: the second reads the book only when the first has kept it."""
    book, answers = made(z, "A"), []
    store = shelf(z)

    def second():
        try:
            store.change(book, 2, actor="anna", **{**BOOK, "titel": "Zweites Fenster"})
            answers.append("saved")
        except KnowledgeError as error:
            answers.append(str(error))
    other = threading.Thread(target=second)
    with store._alone():
        other.start()
        other.join(0.3)
        first = store._read(book)
        store._write({**first, "titel": "Erstes Fenster"}, actor="jutta")
    other.join(30)
    assert answers == [books.CHANGED] and store.shown(book)["titel"] == "Erstes Fenster"


@pytest.mark.parametrize("given", [
    {"titel": ""}, {"titel": "x" * 151}, {"titel": "a [[A1]]"}, {"titel": "a\u200bb"}, {"worum": "x" * 1001}, {"notiz": "{{1}}"},
    {"notiz": "[gesperrt]"}, {"seiten": "0"}, {"seiten": "viele"}, {"nummer": "vielleicht"}, {"web": "vielleicht"}])
def test_b1_what_is_no_chapter_is_refused(z, given):
    book = made(z, "A")
    before = file_of(z, book).read_bytes()
    assert send(z, book, "neu", nach="", **{**ONE, **given}).status_code == 400
    assert send(z, book, "aendern", kapitel=chapters(z, book)[0]["id"], **{**ONE, **given}).status_code == 400
    assert file_of(z, book).read_bytes() == before


def test_b1_a_title_twice_an_unknown_book_or_chapter_and_an_unknown_button_are_refused(z):
    book = made(z, "A")
    assert "gibt es schon" in post(z["c"], "/buecher", z["c"].get("/buecher").text, **{**BOOK, "titel": BOOK["titel"].upper()}).text
    for wrong in ("0" * 32, "..%2F..", "x"):
        assert z["c"].get(f"/buecher/{wrong}").status_code in (400, 404)
    other = shelf(z).create(actor="jutta", titel="Zwei")
    assert "gibt es schon" in send(z, other, "angaben", **BOOK).text
    assert send(z, book, "angaben", **{**BOOK, "leitfrage": "Und jetzt?"}).status_code == 303      # its own title is no other book's
    assert send(z, book, "hoch", kapitel="0" * 32).status_code == 400 and send(z, book, "sonstwas").status_code == 400
    assert z["c"].post(f"/buecher/{book}", data={"was": "heraus", "csrf": "0" * 64}, headers={"Origin": BASE}).status_code == 403


def test_b1_a_book_belongs_to_one_workspace(z):
    public = create_app(Config(str(z["root"]), None, "jutta", TOKEN))
    assert shelf(z).folder.parent.name == "buecher" and shelf(z).folder.name == z["ctx"].directory.name
    with pytest.MonkeyPatch.context() as patch:
        from open_intelligence import cli_common
        from open_intelligence.data.scope import ScopeContext
        patch.setattr(cli_common, "context", lambda store, workspace: ScopeContext.public(z["root"], rules=RULES))
        answer = client(z["root"], app=public).get("/buecher")
    assert answer.status_code == 400 and "nur in einem Arbeitsbereich" in answer.text


# -- B2 ---------------------------------------------------------------------------------------------------------------------

def test_b2_a_new_text_has_only_its_heading_and_its_address(z):
    book = made(z, "Wer mitgeredet hat: Übung für „Große“")
    answer = send(z, book, "schreiben", kapitel=chapters(z, book)[0]["id"])
    slug = "wer-mitgeredet-hat-uebung-fuer-grosse"
    assert answer.status_code == 303 and answer.headers["location"].startswith(f"/fliesstext/{slug}?")
    assert articles(z).article(slug)["kind"] == "kapitel"
    version = articles(z).version(slug)
    assert version["title"] == "Buch: Wer mitgeredet hat: Übung für „Große“" and version["status"] == "draft"
    assert version["body"] == f"# {version['title']}\n\n## Angaben für Suchmaschinen\n\n- Adresse: {slug}\n"
    one = chapters(z, book)[0]
    assert (one["stand"], one["slug"], one["nur_buch"], one["warnen"]) == ("ohne_text", slug, True, False)
    assert "noch ohne Text" in page(z, book) and "nur im Buch" in page(z, book)
    assert send(z, book, "schreiben", kapitel=one["id"]).status_code == 400        # it has one already


def test_b2_a_name_that_is_taken_gets_a_number_and_buch_is_not_doubled(z):
    book = made(z, "Kosten", "Buch: Kosten", "F1", "Ein Wort " * 15)
    for one in chapters(z, book):
        shelf(z).write(book, shelf(z).shown(book)["stand"], one["id"], actor="jutta")
    slugs = [one["slug"] for one in chapters(z, book)]
    assert slugs[:3] == ["kosten-2", "kosten-3", "kapitel-f1"] and len(slugs[3]) <= 64
    assert [one["text"] for one in chapters(z, book)][:2] == ["Buch: Kosten"] * 2


def test_b2_the_heading_is_not_the_authors_and_a_session_may_put_another_one_there(b):  # noqa: F811
    """What the program wrote must not count as her own words: a draft with another title and address would be refused for losing them."""
    book = made(b, "Arbeitstitel")
    slug = shelf(b).write(book, shelf(b).shown(book)["stand"], chapters(b, book)[0]["id"], actor="jutta")
    assert articles(b).own_text(slug) == frozenset() and articles(b).version(slug)["tools"] == books.TOOLS
    body = store(b, None, DRAFT.replace("# Neu", "# Buch: Ganz anders"), slug=slug, basis=1)
    assert body.startswith("# Buch: Ganz anders\n") and chapters(b, book)[0]["stand"] == "entwurf"


def test_b2_what_she_writes_in_a_new_chapter_is_hers(z):
    book = made(z, "Arbeitstitel")
    slug = shelf(z).write(book, shelf(z).shown(book)["stand"], chapters(z, book)[0]["id"], actor="jutta")
    articles(z).save(slug, f"# Buch: Arbeitstitel\n\n{MINE}\n", actor="jutta")
    assert flowown.own_places(articles(z).version(slug)["body"], articles(z).own_text(slug)) == [MINE]


def test_b2_the_page_warns_when_buch_is_gone_from_the_title(z):
    book = made(z, "Kosten")
    slug = shelf(z).write(book, shelf(z).shown(book)["stand"], chapters(z, book)[0]["id"], actor="jutta")
    assert "fehlt „Buch:“" not in page(z, book)
    articles(z).save(slug, "# Kosten ohne Zusatz\n\nEin Satz.\n", actor="jutta")
    assert "fehlt „Buch:“ am Anfang" in page(z, book) and chapters(z, book)[0]["warnen"]
    articles(z).save(slug, "#  buch : Kosten\n\nEin Satz.\n", actor="jutta")      # as denkgut.eu reads it
    assert not chapters(z, book)[0]["warnen"]
    assert "Artikel für die Website" in page(z, _other(z)) and "fehlt „Buch:“ am Anfang" not in page(z, _other(z))


def _other(z) -> str:
    """A second book with an article written for the site."""
    there = [one["id"] for one in shelf(z).all()[0] if one["titel"] == "Zweites"]
    if there:
        return there[0]
    book = shelf(z).create(actor="jutta", titel="Zweites")
    shelf(z).add(book, 1, actor="jutta", **ONE)
    shelf(z).connect(book, 2, chapters(z, book)[0]["id"], "kosten", actor="jutta")
    return book


def test_b2_a_text_is_taken_once_let_go_again_and_has_to_be_a_flowing_one(z):
    book = connected(z)
    shelf(z).add(book, shelf(z).shown(book)["stand"], actor="jutta", **ONE)
    planned, taken = chapters(z, book)
    assert "gehört schon zu einem Kapitel" in send(z, book, "verbinden", kapitel=planned["id"], text="kosten").text
    assert '<option value="kosten">' not in page(z, book)
    articles(z).create("alt", title="Alt", actor="jutta")
    assert "ist keiner" in send(z, book, "verbinden", kapitel=planned["id"], text="alt").text
    assert send(z, book, "verbinden", kapitel=planned["id"], text="").status_code == 400
    assert send(z, book, "loesen", kapitel=taken["id"]).status_code == 303
    assert [one["stand"] for one in chapters(z, book)] == ["geplant", "geplant"] and articles(z).version("kosten")
    assert '<option value="kosten">' in page(z, book)


# -- B3 ---------------------------------------------------------------------------------------------------------------------

def test_b3_a_chapter_goes_from_draft_to_released_and_on(z, tmp_path):
    book = connected(z)
    assert chapters(z, book)[0]["stand"] == "entwurf" and "keine Gegenprüfung" in page(z, book)
    released(z)
    one = chapters(z, book)[0]
    assert (one["stand"], one["paket"]) == ("freigegeben", None) and shelf(z).all()[0][0]["freigegeben"] == 1
    export(z, tmp_path / "paket")
    number = one["fassung"]
    assert chapters(z, book)[0]["paket"]["fassung"] == number and f"mit Fassung {number}" in page(z, book)
    text = articles(z).version("kosten")["body"]
    articles(z).save("kosten", text.replace("Der erste Satz der KI.", f"Der erste Satz der KI. {MINE}"), actor="jutta")
    one = chapters(z, book)[0]
    assert (one["stand"], one["fassung"], one["freigabe"]) == ("entwurf", number + 1, {"fassung": number, "stand": "freigegeben"})
    assert f"Freigegeben ist Fassung {number}." in page(z, book) and shelf(z).all()[0][0]["freigegeben"] == 0
    articles(z).set_status("kosten", "withdrawn", actor="jutta", note="überholt")
    assert chapters(z, book)[0]["stand"] == "zurueckgezogen"


@pytest.mark.parametrize("answer, stand", [
    ({"holds": False, "unasked": None}, "gilt_nicht"), ({"holds": False, "unasked": "cannot be asked"}, "nicht_pruefbar")])
def test_b3_a_release_that_does_not_hold_is_never_shown_as_one(z, monkeypatch, answer, stand):
    book = connected(z)
    released(z)
    monkeypatch.setattr(Articles, "approval", lambda self, *args, **more: answer)
    assert chapters(z, book)[0]["stand"] == stand and shelf(z).all()[0][0]["freigegeben"] == 0
    assert books_words(stand) in page(z, book)


def books_words(stand: str) -> str:
    from open_intelligence.redaktion.books import WORDS
    return WORDS[stand][0]


def test_b3_every_state_has_its_words():
    from open_intelligence.redaktion.books import WORDS
    assert set(WORDS) == {books.PLANNED, books.EMPTY, books.DRAFT, books.RELEASED, books.WITHDRAWN, books.LAPSED, books.UNCHECKED, books.LOST}


def test_b3_the_reading_before_a_release_is_told(z, monkeypatch):
    book = connected(z)
    monkeypatch.setattr(Checks, "shown", lambda self, slug, version: {"am": "2026-12-31T10:00:00+00:00", "stellen": 9, "neu": 2, "offen": [{}]})
    shown = page(z, book)
    assert "Gegenprüfung vom 31.12.2026: 1 offen, 2 Stellen seitdem neu" in " ".join(shown.split())


def test_b3_an_article_that_cannot_be_read_leaves_the_page(z, monkeypatch):
    book = connected(z)
    monkeypatch.setattr(Articles, "_raw_version", lambda self, *args: (_ for _ in ()).throw(KnowledgeError("defekt")))
    assert chapters(z, book)[0]["stand"] == "nicht_pruefbar"
    data = json.loads(file_of(z, book).read_text())
    data["kapitel"][0]["artikel"] = "f" * 32
    file_of(z, book).write_text(json.dumps(data))
    assert chapters(z, book)[0]["stand"] == "text_fehlt"
    assert "nicht mehr da" in page(z, book, "/lesen") and "noch keinen Text" not in page(z, book, "/lesen")


def test_b3_a_busy_database_is_said_as_one(z, monkeypatch):
    connected(z)
    monkeypatch.setattr(Articles, "_raw_version", lambda self, *args: (_ for _ in ()).throw(sqlite3.OperationalError("database is locked")))
    with pytest.raises(sqlite3.OperationalError):
        shelf(z).all()


# -- B4 ---------------------------------------------------------------------------------------------------------------------

def test_b4_hidden_wording_is_not_kept(z):
    book = made(z, "A")
    hide_quote(z, "letter", SECRET)
    before = file_of(z, book).read_bytes()
    for name in ("titel", "worum", "notiz"):
        for was, more in (("neu", {"nach": ""}), ("aendern", {"kapitel": chapters(z, book)[0]["id"]})):
            answer = send(z, book, was, **{**ONE, name: f"Dazu: {SECRET}", **more})
            assert answer.status_code == 400 and "gesperrten Wortlaut" in answer.text, (was, name)
    for name in BOOK:
        assert "gesperrten Wortlaut" in send(z, book, "angaben", **{**BOOK, name: SECRET}).text, name
        assert "gesperrten Wortlaut" in post(z["c"], "/buecher", z["c"].get("/buecher").text, **{**BOOK, name: f"X {SECRET}"}).text, name
    assert file_of(z, book).read_bytes() == before and len(shelf(z).all()[0]) == 1


def test_b4_what_is_hidden_later_is_covered_everywhere_and_saving_does_not_lose_it(z):
    book = shelf(z).create(actor="jutta", titel=f"Buch {SECRET}", untertitel=f"U {SECRET}", leitfrage=f"L {SECRET}")
    shelf(z).add(book, 1, actor="jutta", **{**ONE, "titel": f"T {SECRET}", "worum": f"W {SECRET}", "notiz": f"N {SECRET}"})
    assert SECRET in page(z, book)
    hide_quote(z, "letter", SECRET)
    for place in ("", "/lesen", "/lesen?ansicht=druck"):
        assert SECRET not in page(z, book, place) and "[gesperrt]" in page(z, book, place)
    assert SECRET not in html.unescape(z["c"].get("/buecher").text)
    one = chapters(z, book)[0]
    assert send(z, book, "aendern", kapitel=one["id"], **{name: one[name] for name in ("titel", "worum", "notiz", "seiten")}, nummer="nein", web="nein").status_code == 303
    kept = json.loads(file_of(z, book).read_text())["kapitel"][0]
    assert (kept["titel"], kept["worum"], kept["notiz"], kept["nummer"]) == (f"T {SECRET}", f"W {SECRET}", f"N {SECRET}", "nein")
    assert send(z, book, "schreiben", kapitel=one["id"]).status_code == 400       # no text with a hidden heading


def test_b4_the_title_of_an_article_that_is_hidden_now_is_covered(z):
    book = made(z, "Kosten")
    slug = shelf(z).write(book, shelf(z).shown(book)["stand"], chapters(z, book)[0]["id"], actor="jutta")
    articles(z).save(slug, f"# Buch: {SECRET}\n\nEin Satz.\n", actor="jutta")
    assert SECRET in page(z, book)
    hide_quote(z, "letter", SECRET)
    one = chapters(z, book)[0]
    assert (one["text"], one["nur_buch"], one["warnen"]) == ("[gesperrt]", None, False)
    assert all(SECRET not in page(z, book, place) for place in ("", "/lesen", "/lesen?ansicht=druck"))


def test_b4_a_text_that_cannot_be_checked_now_tells_nothing_of_itself(z, monkeypatch):
    book = connected(z)
    monkeypatch.setattr(books, "not_asked", lambda reason: True)
    one = chapters(z, book)[0]
    assert (one["stand"], one["text"], one["fassung"]) == ("nicht_pruefbar", "[gesperrt]", None)


def permission_ends(z, monkeypatch):
    """The source of ``letter`` may not be used any more, and nobody has recorded that yet."""
    from open_intelligence import cli_common
    from open_intelligence.core.foundation import SourceRestrictions
    from open_intelligence.data.scope import ScopeContext
    shut = FixedRules({"dip": OPEN, "ministerium": OPEN, "lobbyregister": SourceRestrictions(OPEN.purpose, frozenset()), "anhoerung": OPEN})
    monkeypatch.setattr(cli_common, "context", lambda store, workspace: ScopeContext.workspace(z["root"], "fall", rules=shut))


@pytest.mark.parametrize("first", ["/buecher", "", "/lesen", "/lesen?ansicht=druck"])
def test_b4_a_permission_that_ended_is_noticed_by_the_first_page_opened(z, monkeypatch, first):
    """The title repeats a quote without citing it, and the text is offered for another chapter too."""
    z["k"].add_verbatim_claim(sha256=z["letter"].sha256, quote=SECRET, actor="jutta", case="f")
    book = made(z, "Kosten", "Geplant")
    slug = shelf(z).write(book, shelf(z).shown(book)["stand"], chapters(z, book)[0]["id"], actor="jutta")
    articles(z).save(slug, f"# Buch: {SECRET}\n\nEin Satz.\n", actor="jutta")
    shelf(z).change(book, shelf(z).shown(book)["stand"], actor="jutta", **{**BOOK, "titel": f"Buch {SECRET}"})
    assert SECRET in page(z, book)
    permission_ends(z, monkeypatch)
    address = first if first == "/buecher" else f"/buecher/{book}{first}"
    shown = html.unescape(z["c"].get(address).text)
    assert SECRET not in shown and "[gesperrt]" in shown


def test_b4_the_texts_on_offer_are_covered_by_the_first_call(z, monkeypatch):
    z["k"].add_verbatim_claim(sha256=z["letter"].sha256, quote=SECRET, actor="jutta", case="f")
    articles(z).create("anderer", title=SECRET, actor="jutta", flow="feuilleton", body=f"# {SECRET}\n\nText.\n", tools="x")
    permission_ends(z, monkeypatch)
    from open_intelligence.redaktion.app import _stores
    texts = Articles(_stores(Config(str(z["root"]), "fall", "jutta", TOKEN))[2])
    assert {"slug": "anderer", "title": "[gesperrt]"} in texts.flowing()


@pytest.mark.parametrize("later", [False, True])
def test_b4_a_release_whose_source_is_closed_is_not_shown_as_one(z, monkeypatch, later):
    """Also the earlier release under a new draft."""
    z["k"].add_verbatim_claim(sha256=z["letter"].sha256, quote=SECRET, actor="jutta", case="f")
    body = articles(z).version("kosten")["body"]
    articles(z).save("kosten", body.replace("Der erste Satz der KI.", f"Der erste Satz der KI. {SECRET}."), actor="jutta")
    book = connected(z)
    released(z)
    number = chapters(z, book)[0]["fassung"]
    assert chapters(z, book)[0]["stand"] == "freigegeben"
    if later:
        articles(z).save("kosten", body, actor="jutta")
    permission_ends(z, monkeypatch)
    if later:
        assert f"Die Freigabe von Fassung {number} gilt nicht mehr." in page(z, book)
    else:
        assert "<td>1</td><td>0</td>" in z["c"].get("/buecher").text
        assert "Freigabe gilt nicht mehr" in page(z, book)


# -- B5 ---------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("damage", [
    lambda data: "kein json", lambda data: json.dumps([]), lambda data: json.dumps({**data, "stand": "1"}),
    lambda data: json.dumps({**data, "titel": ""}), lambda data: json.dumps({**data, "kapitel": [{"id": "x"}]}),
    lambda data: json.dumps({**data, "kapitel": data["kapitel"] * 2}),
    lambda data: json.dumps({**data, "kapitel": [{**data["kapitel"][0], "seiten": "viele"}]})])
def test_b5_a_damaged_file_is_said_and_left_as_it_is(z, damage):
    book = made(z, "A")
    file_of(z, book).write_text(damage(json.loads(file_of(z, book).read_text())))
    before = file_of(z, book).read_bytes()
    assert "nicht lesbar" in z["c"].get("/buecher").text
    assert z["c"].get(f"/buecher/{book}").status_code == 400
    assert post(z["c"], f"/buecher/{book}", z["c"].get("/buecher").text, was="angaben", stand="2", **BOOK).status_code == 400
    assert file_of(z, book).read_bytes() == before


def test_b5_a_link_in_place_of_the_folder_is_not_followed(z, tmp_path):
    book = made(z, "A")
    folder = shelf(z).folder
    folder.rename(tmp_path / "anderswo")
    folder.symlink_to(tmp_path / "anderswo")
    assert shelf(z).all() == ([], 0) and z["c"].get(f"/buecher/{book}").status_code == 400
    with pytest.raises(KnowledgeError, match="nicht benutzbar"):
        shelf(z).create(actor="jutta", titel="Neu")


def test_b5_a_text_made_before_the_book_could_not_be_kept_is_named(z, monkeypatch):
    book = made(z, "Neu hier")
    with monkeypatch.context() as patch:
        patch.setattr(Orders, "_write", staticmethod(lambda *args, **more: (_ for _ in ()).throw(OSError("voll"))))
        answer = send(z, book, "schreiben", kapitel=chapters(z, book)[0]["id"])
    assert answer.status_code == 400 and "„neu-hier“ ist angelegt" in html.unescape(answer.text)
    assert send(z, book, "verbinden", kapitel=chapters(z, book)[0]["id"], text="neu-hier").status_code == 303


CHILD = """
import os, sys
sys.path[:0] = [sys.argv[1]]
from pathlib import Path
from open_intelligence.data.scope import ScopeContext
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.books import Books
from open_intelligence.knowledge.lesung_ablage import Orders
from open_intelligence.knowledge.store import KnowledgeStore
from test_flow_export import AUTH
from test_lesung import RULES
_, _, root, beside, book, moment = sys.argv
real = Orders._write
def ended(path, data, *, new):
    print("holds", flush=True)
    sys.stdin.readline()                # the other process waits for the lock by now
    if moment == "after":
        real(path, data, new=new)
    os._exit(9)
Orders._write = staticmethod(ended)
Books(Articles(KnowledgeStore(ScopeContext.workspace(Path(root), "fall", rules=RULES), AUTH)), Path(beside)).change(
    book, 2, actor="kind", titel="Vom Kind")
"""


@pytest.mark.parametrize("moment, title, said", [("before", "Vom Zweiten", "saved"), ("after", "Vom Kind", books.CHANGED)])
def test_b5_a_process_that_ends_around_its_write_leaves_a_whole_book_and_no_lock(z, moment, title, said):
    """A second writer waits meanwhile: it goes on when the first is gone and sees what that one kept."""
    book, answers = made(z, "A"), []
    child = subprocess.Popen([sys.executable, "-c", CHILD, str(Path(__file__).parent), str(z["root"]), str(beside(z)), book, moment],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

    def second():
        try:
            shelf(z).change(book, 2, actor="anna", titel="Vom Zweiten")
            answers.append("saved")
        except KnowledgeError as error:
            answers.append(str(error))
    try:
        assert child.stdout.readline() == "holds\n"
        other = threading.Thread(target=second)
        other.start()
        other.join(0.3)
        assert other.is_alive() and not answers         # it waits
        child.stdin.write("\n")
        child.stdin.flush()
        assert child.wait(120) == 9
        other.join(120)
    finally:
        child.kill()
        child.communicate()
    assert answers == [said] and shelf(z).shown(book)["titel"] == title


# -- B6 ---------------------------------------------------------------------------------------------------------------------

def test_b6_the_texts_stand_in_the_order_of_the_book(z):
    book = made(z, "Zweites zuerst", "Kosten", "Geplantes")
    first, second, _ = chapters(z, book)
    slug = shelf(z).write(book, shelf(z).shown(book)["stand"], first["id"], actor="jutta")
    articles(z).save(slug, "# Buch: Der Anfang\n\nEin Satz vom Anfang.\n", actor="jutta")
    shelf(z).connect(book, shelf(z).shown(book)["stand"], second["id"], "kosten", actor="jutta")
    assert "Alle Texte am Stück lesen" in page(z, book)
    assert all(re.search(r'href="/fliesstext/kosten">(<strong>)?Text bearbeiten<', page(z, book, place)) for place in ("", "/lesen", "/lesen?ansicht=druck"))
    for place in ("/lesen", "/lesen?ansicht=druck"):
        shown = page(z, book, place)
        body = shown.split("<article")[1]
        assert body.index("1. Der Anfang</h2>") < body.index("Ein Satz vom Anfang.") < body.index("2. Kosten</h2>") \
            < body.index("Der erste Satz der KI.") < body.index("3. Geplantes</h2>") < body.index("noch keinen Text")
        assert "Buch: Der Anfang" not in body and "Keine freigegebene Ausgabe" in shown and "Arbeitsentwurf" in body
        assert "<td>Verband</td>" in body and "Angaben für Suchmaschinen" not in body


def test_b6_a_chapter_is_printed_as_its_article_is(z):
    book = connected(z)

    def text(shown: str) -> list[str]:
        return re.findall(r"<(?:p|li|td|blockquote)>.*?</(?:p|li|td|blockquote)>", shown.split('<article class="druck">')[1])
    alone = text(html.unescape(z["c"].get("/fliesstext/kosten?ansicht=druck").text))
    assert alone and [line for line in text(page(z, book, "/lesen?ansicht=druck")) if line in alone] == alone


def test_b6_hidden_places_are_covered_and_a_text_that_cannot_be_shown_leaves_the_others(z, monkeypatch):
    book = connected(z)
    articles(z).save("kosten", f"# Kosten\n\n{MINE}\n\nDort steht: {SECRET}.\n", actor="jutta")
    assert SECRET in page(z, book, "/lesen")
    hide_quote(z, "letter", SECRET)
    for place in ("/lesen", "/lesen?ansicht=druck"):
        assert SECRET not in page(z, book, place) and MINE in page(z, book, place) and "ausgeblendet" in page(z, book, place)
    from open_intelligence.redaktion import books as pages
    monkeypatch.setattr(pages, "flow_of", lambda *args: (_ for _ in ()).throw(KnowledgeError("defekt")))
    assert "lässt sich gerade nicht zeigen" in page(z, book, "/lesen")


# -- B7: what comes in, and what is still to be researched -----------------------------------------------------------------------

def asked(z, book, at=0, **more):
    return send(z, book, "recherche", kapitel=chapters(z, book)[at]["id"], fall="f", **more)


def orders_of(z) -> list[dict]:
    """The orders for an article; the store of the tests holds another one."""
    return [order for order in z["orders"].all()[0] if order["artikel"]]


def of_article(z, slug) -> dict:
    return z["orders"].for_article(slug)[0]


def session(z, slug, text) -> str:
    """What a Claude session does with the order for ``slug``: fetch it, and hand in the text."""
    order = of_article(z, slug)["id"]
    given = z["orders"].hand_out(order)
    r = reading(z)
    z["orders"].deliver(order, r, entries(r, z), text, stand="1.1.2027", tools="Claude", version=articles(z).version(slug)["number"])
    return given


def test_b7_articles_there_are_come_into_the_book_at_the_chosen_place(z):
    for slug, title in (("eins", "Eins"), ("zwei", "Buch: " + "Zwei " * 40)):
        articles(z).create(slug, title=title, actor="jutta", flow="feuilleton", body=f"# {title}\n\nText.\n", tools="x")
    book = made(z, "Vorn", "Hinten")
    first = chapters(z, book)[0]["id"]
    shown = page(z, book)
    assert all(f'type="checkbox" name="text" value="{slug}"' in shown for slug in ("eins", "zwei", "kosten"))
    assert send(z, book, "aufnehmen", nach=first, text=["kosten", "zwei", "kosten"]).status_code == 303
    there = chapters(z, book)
    assert [one["slug"] for one in there] == ["", "kosten", "zwei", ""] and there[1]["titel"] == "Kosten"
    assert there[2]["titel"].startswith("Zwei Zwei") and len(there[2]["titel"]) <= 150 and there[2]["titel"].endswith("…")
    assert 'value="kosten"' not in page(z, book)
    before = file_of(z, book).read_bytes()
    assert send(z, book, "aufnehmen", nach="", text=["eins", "kosten"]).status_code == 400        # all or none
    assert send(z, book, "aufnehmen", nach="").status_code == 400
    assert file_of(z, book).read_bytes() == before


def test_b7_an_article_with_a_hidden_title_is_not_taken(z):
    articles(z).create("eins", title=SECRET, actor="jutta", flow="feuilleton", body=f"# {SECRET}\n\nText.\n", tools="x")
    hide_quote(z, "letter", SECRET)
    book = made(z)
    assert send(z, book, "aufnehmen", nach="", text="eins").status_code == 400 and chapters(z, book) == []


def test_b7_a_chapter_goes_to_any_place_at_once(z):
    book = made(z, "A", "B", "C", "D")
    a, _, c, d = (one["id"] for one in chapters(z, book))
    for chapter, after, order in ((d, "", "DABC"), (d, c, "ABCD"), (a, c, "BCAD")):
        assert send(z, book, "stelle", kapitel=chapter, nach=after).status_code == 303
        assert "".join(one["titel"] for one in chapters(z, book)) == order
    before = file_of(z, book).read_bytes()
    assert send(z, book, "stelle", kapitel=a, nach=a).status_code == 400 and file_of(z, book).read_bytes() == before


def test_b7_a_proposed_chapter_is_researched_written_and_taken(z):
    """From the proposal to the text in the book, with what a session hands in."""
    book = shelf(z).create(actor="jutta", **BOOK)
    answer = send(z, book, "neu", nach="", recherche="ja", fall="f", **{**ONE, "titel": "Wer zahlt"})
    assert answer.status_code == 303
    one = chapters(z, book)[0]
    assert (one["slug"], one["text"], one["stand"], one["auftrag"]["stand"]) == ("wer-zahlt", "Buch: Wer zahlt", "ohne_text", "abgelegt")
    assert "liegt im Briefkasten" in page(z, book) and "Recherchieren lassen</button>" not in page(z, book)
    given = session(z, "wer-zahlt", "# Buch: Wer am Ende zahlt\n\nDer Verband wollte das {{nr 3}}.\n\n> {{3}}\n")
    assert all(words in given for words in ("Recherchiere und schreibe dieses Buchkapitel: „Wer zahlt“", *BOOK.values(), ONE["worum"], ONE["notiz"])
               if words != BOOK["untertitel"])
    place = f"/fliesstext/wer-zahlt/nachtrag/{of_article(z, 'wer-zahlt')['id']}"
    assert chapters(z, book)[0]["stand"] == "ohne_text" and place in page(z, book)          # nothing changed before her yes
    assert post(z["c"], f"{place}/uebernehmen", z["c"].get(place).text, ergebnis="1").status_code == 303
    one = chapters(z, book)[0]
    assert (one["stand"], one["text"], one["auftrag"], one["warnen"]) == ("entwurf", "Buch: Wer am Ende zahlt", None, False)
    assert "Der Verband wollte das" in page(z, book, "/lesen")


def test_b7_with_a_web_version_there_are_two_texts_and_two_orders(z):
    book = shelf(z).create(actor="jutta", **BOOK)
    assert send(z, book, "neu", nach="", recherche="ja", fall="f", **{**ONE, "web": "ja"}).status_code == 303
    one = chapters(z, book)[0]
    web = one["webfassung"]
    assert (one["text"], web["text"]) == ("Buch: Wer mitgeredet hat", "Wer mitgeredet hat") and one["slug"] != web["slug"]
    assert [articles(z).article(slug)["kind"] for slug in (one["slug"], web["slug"])] == ["kapitel", "artikel"]
    asked_for = of_article(z, web["slug"])["frage"]
    assert "die Webfassung dieses Buchkapitels" in asked_for and one["slug"] not in asked_for and "nicht mit „Buch:“" in asked_for
    assert "Buch: " not in page(z, book, "/lesen").split("<article")[1]
    assert 'href="/fliesstext/' + web["slug"] in page(z, book) and f'href="/fliesstext/{web["slug"]}"' not in page(z, book, "/lesen")
    assert shelf(z).all()[0][0]["freigegeben"] == 0
    assert "löse sie zuerst" in html.unescape(send(z, book, "aendern", kapitel=one["id"], **ONE).text)
    assert send(z, book, "loesen", kapitel=one["id"], welcher="webtext").status_code == 303
    assert send(z, book, "aendern", kapitel=one["id"], **ONE).status_code == 303
    one = chapters(z, book)[0]
    assert one["webfassung"] is None and one["slug"] and articles(z).version(web["slug"])
    for was, more in (("schreiben", {}), ("recherche", {"fall": "f"}), ("verbinden", {"text": web["slug"]})):       # only for the book
        assert "nur fürs Buch" in html.unescape(send(z, book, was, kapitel=one["id"], welcher="webtext", **more).text)
    assert send(z, book, "schreiben", kapitel=one["id"], welcher="sonstwas").status_code == 400


def test_b7_a_web_version_called_buch_is_said(z):
    book = made(z, "Kosten", web="ja")
    articles(z).create("eins", title="Buch: Eins", actor="jutta", flow="feuilleton", body="# Buch: Eins\n\nText.\n", tools="x")
    one = chapters(z, book)[0]["id"]
    assert send(z, book, "verbinden", kapitel=one, welcher="webtext", text="eins").status_code == 303
    assert "steht im Titel" in page(z, book)
    assert "gehört schon zu einem Kapitel" in html.unescape(send(z, book, "verbinden", kapitel=one, text="eins").text)


def test_b7_a_written_chapter_is_researched_for_what_is_missing(z):
    book = connected(z)
    one = chapters(z, book)[0]["id"]
    assert send(z, book, "aendern", kapitel=one, **{**ONE, "notiz": ""}).status_code == 303
    assert "trage unter „Was fehlt noch?“ ein" in html.unescape(asked(z, book).text) and orders_of(z) == []
    assert send(z, book, "aendern", kapitel=one, **ONE).status_code == 303
    assert "Fehlendes recherchieren lassen" in page(z, book)
    assert asked(z, book).status_code == 303
    assert of_article(z, "kosten")["frage"].startswith("Ergänze dieses Buchkapitel um das, was noch fehlt")
    assert "schon ein Auftrag" in html.unescape(asked(z, book).text) and len(orders_of(z)) == 1
    assert articles(z).version("kosten")["number"] == chapters(z, book)[0]["fassung"]
    z["orders"].withdraw(of_article(z, "kosten")["id"], actor="jutta")
    assert asked(z, book).status_code == 303 and len(orders_of(z)) == 2
    z["orders"].withdraw(chapters(z, book)[0]["auftrag"]["id"], actor="jutta")
    released(z)
    assert "solange der Text ein Entwurf ist" in html.unescape(asked(z, book).text)


def test_b7_a_text_that_went_on_is_told_to_be_put_in_anew(z):
    book = connected(z)
    assert asked(z, book).status_code == 303
    session(z, "kosten", z["orders"].packed("kosten")[1].text)
    assert chapters(z, book)[0]["auftrag"]["stand"] == "angeboten"
    articles(z).save("kosten", articles(z).version("kosten")["body"].replace("Der erste Satz der KI.", MINE), actor="jutta")
    assert chapters(z, book)[0]["auftrag"]["stand"] == "ueberholt" and "seitdem geändert" in page(z, book)


@pytest.mark.parametrize("why", ["hidden", "level", "case"])
def test_b7_an_order_that_may_not_go_out_leaves_no_text_behind(z, why):
    book = made(z, "Kosten", notiz=f"Dazu {SECRET}", web="ja")
    if why == "hidden":
        hide_quote(z, "letter", SECRET)
    if why == "level":
        WorkspaceRegistry(z["root"]).set_protection("fall", "keine_externe_ki", actor="jutta")
        assert "Recherchieren lassen</button>" not in page(z, book) and "lässt keine externe KI zu" in page(z, book)
    known, before = len(articles(z).articles()), file_of(z, book).read_bytes()
    for which in books.TEXTS:
        answer = send(z, book, "recherche", kapitel=chapters(z, book)[0]["id"], welcher=which, fall="keiner" if why == "case" else "f")
        assert answer.status_code in (400, 404) and SECRET not in answer.text
    assert len(articles(z).articles()) == known and orders_of(z) == [] and file_of(z, book).read_bytes() == before


def deleted(z) -> None:
    """The original behind SECRET is blocked and then gone for good: nobody can compare its words any more."""
    from open_intelligence.acquisition.deletion import delete_original
    from test_lesung import CONSENT
    hide_quote(z, "letter", SECRET)
    assert delete_original(z["ctx"], CONSENT, z["letter"].retrieval_id, actor="jutta").complete
    time.sleep(1.1)         # the times are kept to the second


@pytest.mark.parametrize("where", ["chapter", "book", "taken"])
def test_b7_words_from_before_a_deletion_go_to_nobody_until_they_were_read_again(z, where):
    if where == "taken":
        articles(z).create("alt", title=SECRET, actor="jutta", flow="feuilleton", body=f"# {SECRET}\n\nText.\n", tools="x")
    book = made(z, "Kosten", notiz=f"Dazu {SECRET}" if where == "chapter" else "Zahlen")
    if where == "book":
        shelf(z).change(book, shelf(z).shown(book)["stand"], actor="jutta", titel="B", leitfrage=SECRET)
    deleted(z)
    if where == "taken":    # the heading comes into the book after the deletion, and is older
        assert send(z, book, "aufnehmen", nach="", text="alt").status_code == 303
        assert send(z, book, "loesen", kapitel=chapters(z, book)[0]["id"]).status_code == 303
    elif where == "book":
        assert send(z, book, "aendern", kapitel=chapters(z, book)[0]["id"], gelesen="ja", **ONE).status_code == 303
    else:
        assert send(z, book, "angaben", gelesen="ja", **BOOK).status_code == 303
    one, known = chapters(z, book)[0], len(articles(z).articles())

    def refused(was="recherche") -> bool:
        answer = send(z, book, was, kapitel=one["id"], fall="f")
        return answer.status_code == 400 and "noch einmal gelesen" in html.unescape(answer.text)
    assert refused() and orders_of(z) == [] and len(articles(z).articles()) == known
    assert where == "book" or refused("schreiben")          # its heading would be as new to everybody who asks later
    if where == "book":
        assert send(z, book, "angaben", **BOOK).status_code == 303 and refused()        # changed is not read
        assert send(z, book, "angaben", gelesen="ja", **BOOK).status_code == 303
    else:
        assert send(z, book, "aendern", kapitel=one["id"], **ONE).status_code == 303 and refused()
        assert send(z, book, "aendern", kapitel=one["id"], gelesen="ja", **ONE).status_code == 303
        if where == "taken":
            assert refused()            # the words of the book are as old
            assert send(z, book, "angaben", gelesen="ja", **BOOK).status_code == 303
    assert asked(z, book).status_code == 303 and SECRET not in z["orders"].hand_out(orders_of(z)[0]["id"])


def test_b7_an_old_note_does_not_go_out_beside_a_newer_text(z):
    book = made(z, "Kosten", notiz=f"Dazu {SECRET}")
    deleted(z)
    articles(z).create("neu", title="Neu", actor="jutta", flow="feuilleton", body="# Neu\n\nText.\n", tools="x")
    one = chapters(z, book)[0]["id"]
    assert send(z, book, "verbinden", kapitel=one, text="neu").status_code == 303
    assert send(z, book, "angaben", gelesen="ja", **BOOK).status_code == 303
    assert "noch einmal gelesen" in html.unescape(asked(z, book).text) and orders_of(z) == []
    assert send(z, book, "aendern", kapitel=one, gelesen="ja", **ONE).status_code == 303 and asked(z, book).status_code == 303


def test_b7_the_name_of_an_older_text_does_not_go_out_in_the_order_for_its_web_version(z):
    """It was made of an earlier title, and reading the chapter again does not show it."""
    book = made(z, SECRET, web="ja")
    one = chapters(z, book)[0]["id"]
    assert send(z, book, "schreiben", kapitel=one).status_code == 303
    slug = chapters(z, book)[0]["slug"]
    deleted(z)
    assert send(z, book, "aendern", kapitel=one, gelesen="ja", **{**ONE, "web": "ja"}).status_code == 303
    assert send(z, book, "angaben", gelesen="ja", **BOOK).status_code == 303
    assert asked(z, book, welcher="webtext").status_code == 303
    assert slug.startswith("erika") and slug not in z["orders"].hand_out(orders_of(z)[0]["id"])


def test_b7_covered_words_cannot_have_been_read_again(z):
    book = made(z, "Kosten", notiz=f"Dazu {SECRET}")
    shelf(z).change(book, shelf(z).shown(book)["stand"], actor="jutta", titel="B", leitfrage=SECRET)
    hide_quote(z, "letter", SECRET)
    one, before = chapters(z, book)[0], file_of(z, book).read_bytes()
    assert one["notiz"] == "[gesperrt]"
    for answer in (send(z, book, "aendern", kapitel=one["id"], gelesen="ja", **{**ONE, "notiz": "[gesperrt]"}),
                   send(z, book, "angaben", gelesen="ja", titel="B", leitfrage="[gesperrt]")):
        assert answer.status_code == 400 and "nicht gelesen haben" in html.unescape(answer.text)
    assert file_of(z, book).read_bytes() == before
    assert send(z, book, "aendern", kapitel=one["id"], gelesen="ja", **ONE).status_code == 303


def test_b7_no_order_is_left_behind_when_the_book_cannot_be_kept_and_no_text_when_the_order_cannot(z, monkeypatch):
    book = made(z, "Neu hier")
    with monkeypatch.context() as patch:
        patch.setattr(Books, "_write", lambda self, *args, **more: (_ for _ in ()).throw(KnowledgeError("voll")))
        answer = asked(z, book)
    assert "„neu-hier“ ist angelegt" in html.unescape(answer.text) and orders_of(z) == []
    assert send(z, book, "verbinden", kapitel=chapters(z, book)[0]["id"], text="neu-hier").status_code == 303
    shelf(z).add(book, shelf(z).shown(book)["stand"], actor="jutta", **ONE)
    with monkeypatch.context() as patch:
        patch.setattr(Orders, "place", lambda self, *args, **more: (_ for _ in ()).throw(ReadingError("voll")))
        assert asked(z, book).status_code == 400
    one = chapters(z, book)[0]
    assert one["slug"] == "wer-mitgeredet-hat" and one["stand"] == "ohne_text" and orders_of(z) == []
    assert asked(z, book).status_code == 303 and [order["artikel"] for order in orders_of(z)] == ["wer-mitgeredet-hat"]


def test_b7_a_text_that_is_gone_or_a_busy_store_is_said(z, monkeypatch):
    book = connected(z)
    data = json.loads(file_of(z, book).read_text())
    data["kapitel"][0]["artikel"] = "f" * 32
    file_of(z, book).write_text(json.dumps(data))
    assert "nicht mehr da" in html.unescape(asked(z, book).text)
    monkeypatch.setattr(Articles, "create", lambda self, *args, **more: (_ for _ in ()).throw(sqlite3.OperationalError("database is locked")))
    answer = send(z, book, "neu", nach="", recherche="ja", fall="f", **ONE)
    assert answer.status_code == 303 and "gerade beschäftigt" in html.unescape(z["c"].get(answer.headers["location"]).text)
    assert len(chapters(z, book)) == 2


def test_b7_a_refused_order_keeps_the_new_chapter_and_says_so(z):
    book = shelf(z).create(actor="jutta", **BOOK)
    answer = send(z, book, "neu", nach="", recherche="ja", fall="", **ONE)
    assert answer.status_code == 303 and chapters(z, book)[0]["stand"] == "geplant" and orders_of(z) == []
    assert "Kapitel eingetragen. Der Rechercheauftrag ließ sich nicht ablegen" in html.unescape(z["c"].get(answer.headers["location"]).text)


def test_b7_the_longest_chapter_fits_into_an_order(z):
    book = shelf(z).create(actor="jutta", titel="t" * 150, leitfrage="l" * 400)
    most = {"titel": "kapitel " * 18 + "kapite", "worum": "w" * 1000, "notiz": "n" * 2000, "seiten": "", "nummer": "ja", "web": "ja"}
    assert send(z, book, "neu", nach="", recherche="ja", fall="f", **most).status_code == 303
    assert len(orders_of(z)) == 2


def test_b7_only_the_folder_not_synced_is_still_kept(z, monkeypatch):
    from open_intelligence.knowledge import lesung_ablage
    book = made(z, "A")
    monkeypatch.setattr(lesung_ablage, "fsync_directory", lambda path: (_ for _ in ()).throw(OSError("voll")))
    assert send(z, book, "angaben", **{**BOOK, "titel": "Neu"}).status_code == 303 and shelf(z).shown(book)["titel"] == "Neu"


# -- the requests of these pages for the table of ``test_k3a_text_reuse`` (no request gains the text of an original) ------

def requests_of_the_books() -> list[tuple]:
    """(route, special, what makes (address, form) in that test's world, marks) for every route of ``redaktion.books``."""
    def book(w) -> tuple[str, str]:
        """A book with a planned chapter and one whose text cites a quote of a stored text version: (its address, the planned one)."""
        from open_intelligence import cli_common
        from open_intelligence.knowledge import lesung_ablage
        from open_intelligence.knowledge.store import KnowledgeStore
        from test_flow_export import AUTH
        knowledge = KnowledgeStore(cli_common.context(w.root, "fall"), AUTH)
        texts = Articles(knowledge)
        claim = knowledge.add_verbatim_claim(sha256=w.official.sha256, quote="Kostendeckel im Standarddepot", actor="jutta")["claim"]
        texts.create("mit-zitat", title="Buch: Kosten", actor="jutta", kind="kapitel", flow="feuilleton", tools="Claude",
                     body=f"# Buch: Kosten\n\nDas steht dort.\n\n> [[A{claim}]]\n")
        there = Books(texts, lesung_ablage.beside(w.root).parent)
        made = there.create(actor="jutta", **BOOK)
        there.add(made, 1, actor="jutta", **ONE)
        there.connect(made, 2, there.shown(made)["kapitel"][0]["id"], "mit-zitat", actor="jutta")
        there.add(made, 3, actor="jutta", **ONE)
        return f"/buecher/{made}", there.shown(made)["kapitel"][0]["id"]

    def written(w):
        address, chapter = book(w)
        return address, {"was": "schreiben", "stand": "4", "kapitel": chapter}
    return [(route, "", made, []) for route, made in (
        ("GET /buecher", lambda w: (book(w) and "/buecher", None)),
        ("POST /buecher", lambda w: ("/buecher", BOOK)),
        ("GET /buecher/{id}", lambda w: (book(w)[0], None)),
        ("POST /buecher/{id}", written),
        ("GET /buecher/{id}/ausgabe", lambda w: (f"{book(w)[0]}/ausgabe", None)),
        ("GET /buecher/{id}/lesen", lambda w: (f"{book(w)[0]}/lesen?ansicht=druck", None)))]
