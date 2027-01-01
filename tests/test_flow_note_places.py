"""A note that serves several sentences: the quote for the sentence a reader comes from stands first (ADR-082)."""

import html
import re

import pytest

from open_intelligence.knowledge import flowown
from open_intelligence.knowledge.flownotes import quote_for

from test_asking import a  # noqa: F401
from test_flow_article import HERE, body, t  # noqa: F401
from test_flow_notes import FIRST, LAW, TWICE, h, hanging, n  # noqa: F401
from test_lesung import s  # noqa: F401
from test_lesung_redaktion import d  # noqa: F401
from test_redaktion_library import shown

CHOSEN, UNCLEAR = "Die erste Stelle passt vermutlich", "nicht eindeutig"


def add(h, words: str) -> None:  # noqa: F811
    h["texts"].save("kosten", body(h).replace("## Quellen", words + "\n\n## Quellen"), actor="jutta")


def window(h, place="", way="fenster") -> str:  # noqa: F811
    answered = h["c"].get(f"{HERE}/zitat/1?fussnote={way}" + (f"&stelle={place}" if place != "" else ""))
    assert answered.status_code == 200
    return answered.text


def marked(page: str) -> list[str]:
    return [html.unescape(words) for words in re.findall(r"<mark>(.*?)</mark>", page, re.S)]


def test_as_many_quotes_as_sentences_stand_in_their_order():
    sentences, quotes = ["Er schlug etwas vor.", "Andere warnten davor."], ["zehn Prozent der Menge", "einer Verstärkung entgegenzuwirken"]
    assert [quote_for(at, sentences, quotes) for at in (0, 1)] == [0, 1]


def test_words_that_clearly_name_another_quote_make_the_order_no_answer():
    assert quote_for(0, ["Der Höchstwert wird gestrichen.", "Etwas anderes."], ["ganz andere Worte", "Höchstwert sollte gestrichen werden"]) is None


def test_with_other_numbers_the_words_decide_or_nothing_does():
    sentences = ["Zehn Zuschläge entfallen auf zwei.", "Es sind 99 Prozent der Leistung.", "Sein Argument war ein anderes."]
    quotes = ["Zehn der elf Zuschläge entfallen auf beide", "mehr als 99 Prozent der Leistung"]
    assert [quote_for(at, sentences, quotes) for at in range(3)] == [0, 1, None]
    assert quote_for(0, sentences, ["", ""]) is None        # what may not be shown says nothing


def test_the_places_of_a_note_are_sentences_and_rows_and_no_source():
    text = (f"# T\n\nEins.[1]({LAW}) Zwei.[2]({LAW}) Drei.[1]({LAW})\n\n| a | b |\n|---|---|\n| x[1]({LAW}) | y |\n\n"
            f"## Quellen\n\n1. [Gesetz]({LAW})\n")
    assert flowown.sentences_with(text, 1) == ["Eins.", "Drei.", "| x | y |"]


@pytest.mark.parametrize("way", ["fenster", "seite"])
def test_the_quote_for_the_sentence_stands_first(h, way):  # noqa: F811
    add(h, f"Er gilt für alle Verträge.[1]({LAW}#page=2)")
    assert marked(window(h, way=way)) == [FIRST, TWICE]                     # without a place: as before
    first, second = window(h, 1, way), window(h, 2, way)
    assert marked(first) == [FIRST, TWICE] and "Der Deckel ist niedrig." in shown(first)
    assert marked(second) == [TWICE, FIRST] and "Er gilt für alle Verträge." in shown(second)
    assert all(CHOSEN in shown(page) and "Weitere Stellen" in shown(page) for page in (first, second))


def test_where_it_is_not_clear_the_page_says_so(h):  # noqa: F811
    add(h, f"Etwas ganz Anderes.[1]({LAW}#page=2) Noch etwas.[1]({LAW}#page=2)")
    page = window(h, 2)
    assert marked(page) == [FIRST, TWICE] and UNCLEAR in shown(page) and CHOSEN not in shown(page)


def test_a_place_that_is_not_there_changes_nothing(h):  # noqa: F811
    add(h, f"Er gilt für alle Verträge.[1]({LAW}#page=2)")
    for place in (0, 3, 999):
        assert marked(window(h, place)) == [FIRST, TWICE] and CHOSEN not in shown(window(h, place))
    assert h["c"].get(f"{HERE}/zitat/1?fussnote=seite&stelle=x").status_code == 400


def test_the_reading_page_says_from_which_sentence_a_reader_comes(h):  # noqa: F811
    assert "stelle=" not in h["c"].get(f"{HERE}?ansicht=lesen").text        # one sentence: nothing to choose
    add(h, f"Er gilt für alle Verträge.[1]({LAW}#page=2)")
    page = h["c"].get(f"{HERE}?ansicht=lesen").text
    links = [html.unescape(link) for link in re.findall(r'href="([^"]*/zitat/1[^"]*)"', page)]
    assert links == [f"{HERE}/zitat/1?fussnote=seite{more}" for more in ("&stelle=1", "&stelle=2", "")]     # the last: its source
    assert marked(h["c"].get(links[1]).text) == [TWICE, FIRST]


def test_a_hidden_quote_stays_hidden_whichever_sentence_is_asked_for(h):  # noqa: F811
    add(h, f"Er gilt für alle Verträge.[1]({LAW}#page=2)")
    hidden = hanging(h)[1][1]
    h["k"].block("evidence", h["k"].evidence(hidden)[0]["id"], reason="privacy", actor="jutta")
    for place in (1, 2):
        assert TWICE not in window(h, place)


def test_a_note_in_the_title_is_a_place_too_though_the_reading_page_shows_the_title_elsewhere(h):  # noqa: F811
    note = f"[1]({LAW}#page=2)"
    h["texts"].save("kosten", body(h).replace("# Kosten", f"# Kosten{note}", 1).replace("## Quellen", f"Er gilt für alle Verträge.{note}\n\n## Quellen"),
                    actor="jutta")
    page = h["c"].get(f"{HERE}?ansicht=lesen").text
    assert re.findall(r"zitat/1\?fussnote=seite&(?:amp;)?stelle=(\d)", page) == ["2", "3"]
    assert "Er gilt für alle Verträge." in shown(window(h, 3, "seite"))


def test_a_proposal_shows_its_title_so_its_note_is_counted_there():
    from open_intelligence.redaktion.orders import _with_notes
    note, source = f"[1]({LAW})", f"\n## Quellen\n\n1. [Gesetz]({LAW})\n"
    text = f"# T{note}\n\nEins.{note}\n"
    inline, _ = _with_notes("kosten", {"noted": {1: (7, 8)}}, text + source, 3)
    assert re.findall(r"stelle=(\d)", str(inline(text))) == ["1", "2"]
