"""What a person typed for a source of a book stays with it or is asked for again, and no source is printed twice or without
where it is found (ADR-082, addendum „Handing out a book“)."""

import sqlite3

import pytest

from open_intelligence.knowledge import bookexport, citations, flowown
from open_intelligence.knowledge.bookexport import Editions
from open_intelligence.knowledge.books import Books
from open_intelligence.knowledge.citations import Citations

from test_asking import a  # noqa: F401
from test_book_export import LAW, articles, cited, e, shelf  # noqa: F401
from test_books import z  # noqa: F401
from test_flow_article import t  # noqa: F401
from test_flow_export import linked, p  # noqa: F401
from test_lesung import s  # noqa: F401
from test_lesung_redaktion import d  # noqa: F401

SITE = "https://www.gesetze-im-internet.de/enwg_2005/"
OTHER, MINE = "https://e.org/a", "§ 11 Abs. 2 Satz 3"


def of(e, body, typed=None):  # noqa: F811
    notes, sources = Citations(articles(e), typed or {}).of([("k", body)])
    return notes["k"], sources


def asked(notes, sources) -> list[str]:
    feet = {"k": [{"nummer": 1, "ersetzt": [one["nummer"] for one in notes], "text": "x"}]}
    return bookexport._open({"k": notes}, feet, sources, [{"id": "k", "titel": "K"}])


def test_a_typed_place_stays_when_the_notes_are_numbered_anew(e):  # noqa: F811
    body = f"# T\n\nWeg.[1]({OTHER}) Anfang.\n\nDas Gesetz sagt es.[2]({LAW})\n\n## Quellen\n\n1. [A]({OTHER})\n2. [EnWG]({LAW})\n"
    notes, _ = of(e, body)
    typed = {citations.key_of(LAW): {"stellen": {notes[1]["ort"]: MINE}}}
    now = flowown.tidied(body.replace(f"Weg.[1]({OTHER}) ", ""), body, [body]).body
    [note], sources = of(e, now, typed)
    assert note["nummer"] == 1 and note["stelle"] == MINE and not any(one["lose"] for one in sources)


def test_a_typed_place_whose_sentence_changed_is_asked_for_again(e):  # noqa: F811
    body = f"# T\n\nDas Gesetz sagt es.[1]({LAW})\n\n## Quellen\n\n1. [EnWG]({LAW})\n"
    [note], _ = of(e, body)
    notes, sources = of(e, body.replace("sagt es", "sagt etwas anderes"), {citations.key_of(LAW): {"stellen": {note["ort"]: MINE}}})
    assert notes[0]["stelle"] != MINE and any("1 von dir eingetragene Angabe passt zu keiner" in one and MINE not in one for one in asked(notes, sources))


def test_a_typed_page_stays_when_another_quote_hangs_on_the_line(e, monkeypatch):  # noqa: F811
    monkeypatch.setattr(Citations, "_quote", lambda self, claim: {"claim": claim, "sha": "0" * 64, "pointer": "", "version": "v", "start": 0, "page": 3})
    monkeypatch.setattr(Citations, "_text", lambda self, quote: "")
    body = f"# T\n\nSatz.[1]({OTHER}.pdf#page=3)\n\n## Quellen\n\n1. [A, PDF-Seite 3]({OTHER}.pdf#page=3) [[A7]]\n"
    [note], _ = of(e, body)
    typed = {f"{OTHER}.pdf": {"stellen": {note["ort"]: "S. XI"}}}
    assert of(e, body.replace("[[A7]]", "[[A7]] [[A8]]"), typed)[0][0]["stelle"] == "S. XI"
    moved, sources = of(e, body.replace("[[A7]]", "[[A9]]"), typed)        # another quote instead: nobody said its page
    assert moved[0]["stelle"] != "S. XI" and sources[0]["lose"] == 1


def test_names_typed_for_a_file_that_now_has_two_are_asked_for_again(cited):  # noqa: F811
    typed = {OTHER: {"kurz": "BDI 2026", "voll": "BDI: Brief an den Minister", "stellen": {}}}
    notes, sources = cited(("Brief, Seite 2", OTHER, 0), ("Anlage zum Brief, Seite 9", OTHER, 0), typed=typed)
    assert any("2 von dir eingetragene Angaben" in one and "BDI 2026" not in one for one in asked(notes, sources))
    assert [key for one in sources for key in one["verwaist"]] == [OTHER]
    assert not any(one["lose"] for one in cited(("Brief, Seite 2", OTHER, 0), typed=typed)[1])


def test_a_law_cited_by_the_pages_of_its_paragraphs_is_one_source(cited):  # noqa: F811
    notes, sources = cited(("EnWG, § 11", f"{SITE}__11.html", 0), ("EnWG, § 12", f"{SITE}__12.html#x", 0),
                           ("BGB, § 1", "https://www.gesetze-im-internet.de/bgb/__1.html", 0))
    assert [one["kurz"] for one in sources] == ["BGB", "EnWG"]
    assert [one["text"] for one in notes] == ["EnWG, § 11.", "EnWG, § 12.", "BGB, § 1."]


@pytest.mark.parametrize("label, address, printed", [
    ("Verband X: Stellungnahme zu Drucksache 21/6279", "https://www.verband-x.de/stellungnahme", True),
    ("Verband X: Stellungnahme zu Drucksache 21/6279", "https://bundestag.de.example.org/a", True),
    ("Bundesrat: Drucksache 3/26", "https://www.bundesrat.de/SharedDocs/3-26.pdf", False),
    ("Studie zu Drucksache 21/1, ISBN 978-3-16-148410-0", "https://e.org/studie", False)])
def test_the_number_of_another_paper_does_not_take_the_address_away(cited, label, address, printed):  # noqa: F811
    assert cited((label, address, 0))[1][0]["gedruckt"] is printed


def test_every_paragraph_the_quotes_of_a_note_stand_in_is_named(e, monkeypatch):  # noqa: F811
    law = "§ 11 Eins\n(1) Erster.\n§ 12 Zwei\n(2) Zweiter.\n"
    monkeypatch.setattr(Citations, "_quote", lambda self, claim: {"claim": claim, "sha": "0" * 64, "pointer": "", "version": "v",
                                                                  "start": law.index("Erster" if claim == 7 else "Zweiter"), "page": None})
    monkeypatch.setattr(Citations, "_text", lambda self, quote: law)
    body = f"# T\n\nSatz.[1]({LAW})\n\n## Quellen\n\n1. [EnWG]({LAW}) [[A7]] [[A8]]\n"
    assert of(e, body)[0][0]["stelle"] == "§ 11 Abs. 1, § 12 Abs. 2"
    [note], _ = of(e, body.replace("[EnWG]", "[EnWG, § 11]"))
    assert note["stelle"] == "§ 11" and note["anders"] == "§ 12 Abs. 2"


def test_a_typed_place_says_when_a_quote_from_another_paragraph_comes(e, monkeypatch):  # noqa: F811
    law = "§ 11 Eins\n(1) Erster.\n§ 12 Zwei\n(2) Zweiter.\n"
    monkeypatch.setattr(Citations, "_quote", lambda self, claim: {"claim": claim, "sha": "0" * 64, "pointer": "", "version": "v",
                                                                  "start": law.index("Erster" if claim == 7 else "Zweiter"), "page": None})
    monkeypatch.setattr(Citations, "_text", lambda self, quote: law)
    body = f"# T\n\nSatz.[1]({LAW})\n\n## Quellen\n\n1. [EnWG]({LAW}) [[A7]]\n"
    key, own = citations.key_of(LAW), "§ 11 Abs. 1 Satz 1"
    [note], _ = of(e, body)
    now = body.replace("[[A7]]", "[[A7]] [[A8]]")
    [after], _ = of(e, now, {key: {"stellen": {note["ort"]: own}}})
    assert after["stelle"] == own and after["anders"] == "§ 12 Abs. 2"
    [read], _ = of(e, now, {key: {"stellen": {after["ort"]: own}}})       # typed again for both quotes: known
    assert read["anders"] == ""


@pytest.mark.parametrize("pages", [("__11.html", "__12.html"), ("", "")], ids=["page of each", "whole law"])
@pytest.mark.parametrize("one, two, places", [
    ("§ 11 EnWG - Einzelnorm", "§ 12 EnWG - Einzelnorm", ["EnWG, § 11.", "EnWG, § 12."]),
    ("Zu § 11 des EnWG allgemein", "Zu § 12 des EnWG allgemein", ["Zu § 11 des EnWG allgemein.", "Zu § 12 des EnWG allgemein."])])
def test_no_paragraph_is_printed_for_another(cited, one, two, places, pages):  # noqa: F811
    notes, _ = cited((one, SITE + pages[0], 0), (two, SITE + pages[1], 0))
    assert [note["text"] for note in notes] == places


def test_what_fell_away_is_dropped_when_the_source_is_saved(e):  # noqa: F811
    books, actor = shelf(e), {"actor": "jutta"}
    source = {"key": "https://e.org/x", "kurz_auto": "X", "voll_auto": "X"}
    stand = books._read(e["book"])["stand"]
    books.name_source(e["book"], stand, {**source, "key": "https://e.org/x 1"}, {}, link="auto", kurz="Alt", voll="Alt", **actor)
    books.name_source(e["book"], books._read(e["book"])["stand"], {**source, "verwaist": ["https://e.org/x 1"]}, {}, link="auto", kurz="Neu", voll="Neu", **actor)
    assert list(books._read(e["book"])["quellen"]) == ["https://e.org/x"]


def test_a_source_without_a_name_is_said(e):  # noqa: F811
    source = {"kurz": citations.NO_NAME, "voll": citations.NO_NAME, "eintrag": f"{citations.NO_NAME}.", "namen": [], "ohne_tag": False, "lose": 0}
    assert any("hat keinen Namen" in one for one in bookexport._open({}, {}, [source], []))


def test_a_busy_store_does_not_hide_the_orders_placed_before(e, monkeypatch):  # noqa: F811
    both = [{"id": "1", "titel": "A", "hoechstens": 1}, {"id": "2", "titel": "B", "hoechstens": 1}]
    monkeypatch.setattr(Editions, "shown", lambda self, book: {"buch": {"stand": 1, "kapitel": both}, "umfang": {"kapitel": both}})

    def shorten(self, book, stand, chapter, case, length, *, actor):
        if chapter == "2":
            raise sqlite3.OperationalError("database is locked")
        return "a", stand
    monkeypatch.setattr(Books, "shorten", shorten)
    placed, refused = Editions(shelf(e)).shorten(e["book"], 1, "f", actor="jutta")
    assert placed == 1 and len(refused) == 1 and "beschäftigt" in refused[0]
