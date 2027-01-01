"""Text is deleted: a source that lost its last note goes with it, and the notes are numbered anew (ADR-082)."""

import html
import urllib.parse

from open_intelligence.knowledge import flowown

from test_asking import a  # noqa: F401
from test_flow_article import HERE, body, saved, t  # noqa: F401
from test_flow_notes import FIRST, LAW, PAPER, h, hanging, n  # noqa: F401
from test_lesung import s  # noqa: F401
from test_lesung_redaktion import d  # noqa: F401

A, B, C = "https://example.org/a", "https://example.org/b", "https://example.org/c"
TEXT = (f"# T\n\nEins.[1]({A}) Zwei.[2]({B})[3]({C}) Wieder eins.[1]({A})\n\n## Quellen\n\n1. [Erste]({A}) [[A7]]\n2. [Zweite]({B})\n"
        f"3. [Dritte]({C}) [[A8]] [[A9]]\n")


def test_the_source_of_a_deleted_sentence_goes_and_the_rest_moves_up():
    cut = TEXT.replace(f"Eins.[1]({A}) ", "").replace(f" Wieder eins.[1]({A})", "")
    now, gone, anew = flowown.tidied(cut, flowown.cited(TEXT))
    assert [line.label for line in gone] == ["Erste"] and anew
    assert now == (f"# T\n\nZwei.[1]({B})[2]({C})\n\n## Quellen\n\n1. [Zweite]({B})\n2. [Dritte]({C}) [[A8]] [[A9]]\n")
    assert flowown.tidied(now, flowown.cited(TEXT)) == (now, [], False)


def test_a_source_with_another_note_stays():
    cut = TEXT.replace(f"Eins.[1]({A}) ", "")
    assert flowown.tidied(cut, flowown.cited(TEXT)) == (cut, [], False)


def test_the_numbers_follow_the_text_and_every_line_keeps_its_quotes():
    cut = TEXT.replace(f"[2]({B})", "").replace(f"Eins.[1]({A}) ", "", 1)
    now, _, _ = flowown.tidied(cut, flowown.cited(TEXT))
    assert f"Zwei.[1]({C}) Wieder eins.[2]({A})" in now
    assert [(line.number, line.label, line.claims) for line in flowown.source_lines(now)] == [(1, "Dritte", (8, 9)), (2, "Erste", (7,))]


def test_a_source_no_sentence_ever_named_stays():
    more = TEXT + "4. [Gerade notiert](https://example.org/neu)\n"
    assert flowown.tidied(more, flowown.cited(TEXT)) == (more, [], False)


def test_a_line_taken_out_by_hand_closes_the_gap_too():
    cut = TEXT.replace(f"[2]({B})", "").replace(f"2. [Zweite]({B})\n", "")
    now, gone, anew = flowown.tidied(cut, flowown.cited(TEXT))
    assert gone == [] and anew and f"Zwei.[2]({C})" in now and f"2. [Dritte]({C}) [[A8]] [[A9]]" in now


def test_no_number_changes_where_one_does_not_say_which_source_is_meant():
    cut = TEXT.replace(f"[2]({B})", "")
    for unsure in (cut + "4. Ein Buch ohne Adresse\n", cut + f"3. [Noch eine Dritte]({LAW})\n"):
        now, gone, anew = flowown.tidied(unsure, flowown.cited(TEXT))
        assert [line.label for line in gone] == ["Zweite"] and not anew and f"3. [Dritte]({C}) [[A8]] [[A9]]" in now
    lost = cut.replace("Zwei.", f"Zwei.[2]({LAW})").replace(f"2. [Zweite]({B})\n", "")      # a note whose source is not in the list
    assert flowown.tidied(lost, flowown.cited(TEXT)) == (lost, [], False)
    year = cut.replace("Eins.", f"Im Jahr [2026]({LAW}).", 1)       # a link whose words are a year is no note
    assert f"[2026]({LAW})" in flowown.tidied(year, flowown.cited(TEXT))[0]


def test_a_source_a_note_with_a_wrong_number_leads_to_stays():
    wrong = TEXT.replace(f"[2]({B})", f"[9]({B})")
    assert flowown.tidied(wrong, flowown.cited(TEXT)) == (wrong, [], False)


def answer(response) -> str:
    return urllib.parse.unquote(response.headers["location"])


def test_saving_tidies_keeps_the_quotes_and_says_so(h):  # noqa: F811
    before = hanging(h)
    text = body(h).replace(f"[1]({LAW}#page=2)", "")
    response = saved(h, text_0=flowown.without_quotes(text))
    said = answer(response)
    assert "1 Quelle, auf die kein Satz mehr verweist, ist herausgenommen." in said and "neu nummeriert" in said
    assert hanging(h) == {1: before[2]} and f"niedrig.[1]({PAPER})" in body(h) and f"bald.[2]({LAW}#page=3)" in body(h)
    assert "4. " not in body(h).split("## Quellen")[1] and FIRST not in html.unescape(h["c"].get(f"{HERE}/zitat/1?fussnote=seite").text)


def test_saving_an_unchanged_text_tidies_what_was_deleted_before(h):  # noqa: F811
    h["texts"].save("kosten", body(h).replace(f"[1]({LAW}#page=2)", ""), actor="jutta")
    assert 1 in hanging(h) and "neu nummeriert" in answer(saved(h))
    assert f"niedrig.[1]({PAPER})" in body(h)
    assert "nichts zu speichern" in answer(saved(h))
