"""Text is deleted: a source that lost its last note goes with it, and the notes are numbered anew (ADR-082)."""

import html
import urllib.parse

import pytest

from open_intelligence.knowledge import flowown

from test_asking import a  # noqa: F401
from test_flow_article import HERE, body, saved, t  # noqa: F401
from test_flow_notes import FIRST, LAW, PAPER, h, hanging, n  # noqa: F401
from test_lesung import s  # noqa: F401
from test_lesung_redaktion import d  # noqa: F401

A, B, C = "https://example.org/a", "https://example.org/b", "https://example.org/c"
TEXT = (f"# T\n\nEins.[1]({A}) Zwei.[2]({B})[3]({C}) Wieder eins.[1]({A})\n\n## Quellen\n\n1. [Erste]({A}) [[A7]]\n2. [Zweite]({B})\n"
        f"3. [Dritte]({C}) [[A8]] [[A9]]\n")


def tidied(body, *earlier, basis=None):
    found = flowown.tidied(body, basis or [TEXT, *earlier][-1], [TEXT, *earlier])
    return found.body, [line.label for line in found.gone], found.anew


def test_the_source_of_a_deleted_sentence_goes_and_the_rest_moves_up():
    cut = TEXT.replace(f"Eins.[1]({A}) ", "").replace(f" Wieder eins.[1]({A})", "")
    now, gone, anew = tidied(cut)
    assert gone == ["Erste"] and anew
    assert now == (f"# T\n\nZwei.[1]({B})[2]({C})\n\n## Quellen\n\n1. [Zweite]({B})\n2. [Dritte]({C}) [[A8]] [[A9]]\n")
    assert tidied(now) == (now, [], False)


def test_a_source_with_another_note_stays():
    cut = TEXT.replace(f"Eins.[1]({A}) ", "")
    assert tidied(cut) == (cut, [], False)


def test_the_numbers_follow_the_text_and_every_line_keeps_its_quotes():
    cut = TEXT.replace(f"[2]({B})", "").replace(f"Eins.[1]({A}) ", "", 1)
    now, _, _ = tidied(cut)
    assert f"Zwei.[1]({C}) Wieder eins.[2]({A})" in now
    assert [(line.number, line.label, line.claims) for line in flowown.source_lines(now)] == [(1, "Dritte", (8, 9)), (2, "Erste", (7,))]


def test_a_source_no_sentence_ever_named_stays():
    more = TEXT + "4. [Gerade notiert](https://example.org/neu)\n"
    assert tidied(more) == (more, [], False)


def test_a_line_taken_out_by_hand_closes_the_gap_too():
    cut = TEXT.replace(f"[2]({B})", "").replace(f"2. [Zweite]({B})\n", "")
    now, gone, anew = tidied(cut)
    assert gone == [] and anew and f"Zwei.[2]({C})" in now and f"2. [Dritte]({C}) [[A8]] [[A9]]" in now


def test_no_number_changes_where_one_does_not_say_which_source_is_meant():
    cut = TEXT.replace(f"[2]({B})", "")
    for unsure in (cut + "4. Ein Buch ohne Adresse\n", cut + f"3. [Noch eine Dritte]({LAW})\n"):
        now, gone, anew = tidied(unsure)
        assert gone == ["Zweite"] and not anew and f"3. [Dritte]({C}) [[A8]] [[A9]]" in now
    lost = cut.replace("Zwei.", f"Zwei.[2]({LAW})").replace(f"2. [Zweite]({B})\n", "")      # a note whose source is not in the list
    assert tidied(lost, lost) == (lost, [], False)
    year = cut.replace("Eins.", f"Im Jahr [2026]({LAW}).", 1)       # a link whose words are a year is no note
    assert f"[2026]({LAW})" in tidied(year)[0]


def test_a_source_the_text_leads_to_in_another_way_stays():
    wrong = TEXT.replace(f"[2]({B})", f"[9]({B})")
    assert tidied(wrong, wrong) == (wrong, [], False)                       # as the number was wrong before
    for words in (f"[das Gesetz]({B})", f" Siehe {B}."):
        named = TEXT.replace(f"[2]({B})", words)
        assert tidied(named) == (named, [], False)


def test_a_sentence_put_in_again_leads_to_its_own_source_with_its_quotes():
    cut = tidied(TEXT.replace(f"Eins.[1]({A}) ", "").replace(f" Wieder eins.[1]({A})", ""))[0]
    found = flowown.tidied(cut.replace("\n\n## Quellen", f" Eins.[1]({A})\n\n## Quellen"), cut, [TEXT, cut])
    assert [line.label for line in found.back] == ["Erste"] and f"Zwei.[1]({B})[2]({C}) Eins.[3]({A})" in found.body
    assert found.body.endswith(f"2. [Dritte]({C}) [[A8]] [[A9]]\n3. [Erste]({A}) [[A7]]\n")
    moved = cut.replace("\n\n## Quellen", f" Noch einmal.[3]({C})\n\n## Quellen")        # its source has number 2 by now
    assert f"Noch einmal.[2]({C})" in tidied(moved, cut)[0]


def test_sources_come_back_into_a_text_that_has_none_left():
    for cut in ("# T\n\nNichts.\n\n## Quellen\n", "# T\n\nNichts.\n"):
        found = flowown.tidied(cut.replace("Nichts.", f"Zwei.[2]({B})[3]({C})"), cut, [TEXT, cut])
        assert [(line.number, line.label, line.claims) for line in flowown.source_lines(found.body)] == [(1, "Zweite", ()), (2, "Dritte", (8, 9))]
        assert f"Zwei.[1]({B})[2]({C})" in found.body


def test_a_source_taken_out_by_hand_does_not_come_back():
    cut = TEXT.replace(f"2. [Zweite]({B})\n", "")
    assert tidied(cut)[0] == cut == tidied(cut, cut)[0]


def test_a_new_link_that_was_never_a_source_changes_nothing():
    for number in (3, 2026):
        text = TEXT.replace("Zwei.", f"Der Rat hat [{number}](https://example.org/rat) Mitglieder. Zwei.").replace(f"Eins.[1]({A}) ", "").replace(
            f" Wieder eins.[1]({A})", "")
        assert f"[{number}](https://example.org/rat)" in tidied(text)[0]


def test_words_between_the_sources_stay_with_their_source():
    cut = TEXT.replace(f"Eins.[1]({A}) ", "").replace(f" Wieder eins.[1]({A})", "")
    under = cut.replace("2. [Zweite]", "   Seite 4\n2. [Zweite]").replace("3. [Dritte]", "   Seite 9\n3. [Dritte]")
    assert tidied(under) == (under, [], False)
    heads = cut.replace("1. [Erste]", "**Gesetze**\n\n1. [Erste]").replace("3. [Dritte]", "\n**Presse**\n\n3. [Dritte]")
    assert tidied(heads) == (heads.replace(f"1. [Erste]({A}) [[A7]]\n", ""), ["Erste"], False)
    last = TEXT.replace(f"[3]({C})", "") + "   Seite 7\n"
    assert tidied(last) == (last, [], False)


def test_words_under_the_last_source_stay_there_when_another_comes_back():
    text = TEXT.replace(f"[3]({C})", "").replace(f"3. [Dritte]({C}) [[A8]] [[A9]]\n", "   Seite 7\n")
    cut = text.replace(f"Eins.[1]({A}) ", "").replace(f" Wieder eins.[1]({A})", "").replace(f"1. [Erste]({A}) [[A7]]\n", "")
    found = flowown.tidied(cut.replace("Zwei.", f"Eins.[1]({A}) Zwei."), cut, [text, cut]).body
    assert found.endswith(f"2. [Zweite]({B})\n   Seite 7\n3. [Erste]({A}) [[A7]]\n") and f"Eins.[3]({A}) Zwei.[2]({B})" in found


def test_a_source_comes_back_into_the_list_where_a_heading_follows_at_once():
    cut = f"# T\n\nZwei.[1]({B})\n\n## Quellen\n\n1. [Zweite]({B})\n## Weiter\nText.\n"
    found = flowown.tidied(cut.replace("Zwei.", f"Eins.[1]({A}) Zwei."), cut, [TEXT, cut]).body
    assert found.endswith(f"1. [Erste]({A}) [[A7]]\n2. [Zweite]({B})\n## Weiter\nText.\n") and f"Eins.[1]({A}) Zwei.[2]({B})" in found


def test_two_sources_with_one_address_come_back_as_they_were():
    text = f"# T\n\nEins.[1]({A}) Zwei.[2]({A}) Drei.[3]({C})\n\n## Quellen\n\n1. [Seite 4]({A}) [[A7]]\n2. [Seite 9]({A}) [[A8]]\n3. [Dritte]({C})\n"
    cut = f"# T\n\nDrei.[1]({C})\n\n## Quellen\n\n1. [Dritte]({C})\n"
    one = flowown.tidied(cut.replace("Drei.", f"Eins.[1]({A}) Drei."), cut, [text, cut])
    assert [(line.label, line.claims) for line in one.back] == [("Seite 4", (7,))]
    assert flowown.tidied(cut.replace("Drei.", f"Eins.[1]({A}) Zwei.[2]({A}) Drei."), cut, [text, cut]).body == text


def test_a_new_note_that_could_mean_two_sources_is_refused():
    twice = TEXT.replace(f"[Zweite]({B})", f"[Zweite]({A})").replace(f"[2]({B})", f"[2]({A})")
    with pytest.raises(flowown.SourceChanged, match="new note 3"):
        tidied(twice.replace("Zwei.", f"Neu.[3]({A}) Zwei."), twice)
    same = TEXT + f"2. [Auch zwei]({LAW})\n"
    with pytest.raises(flowown.SourceChanged, match="new note 1"):
        tidied(same.replace("Zwei.", f"Neu.[1]({LAW}) Zwei."), same)


def test_nothing_is_numbered_anew_beside_a_line_that_cannot_be_read_or_a_number_said_twice():
    cut = TEXT.replace(f"[2]({B})", "")
    for more in ("\n4. Ein Buch ohne Adresse\n", f"4. [Vierte]({LAW})\n4. [Auch vier]({PAPER})\n"):
        now, gone, anew = tidied(cut + more)
        assert gone == ["Zweite"] and not anew and now.endswith(more) and f"3. [Dritte]({C})" in now


def test_a_source_without_a_note_taken_out_just_now_does_not_come_back():
    basis = TEXT + f"4. [Vierte]({LAW})\n"
    now = TEXT.replace("Zwei.", f"Neu.[4]({LAW}) Zwei.")
    assert flowown.tidied(now, basis, [basis]).back == ()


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


def test_a_sentence_cut_saved_and_put_in_again_keeps_its_source(h):  # noqa: F811
    before, first = hanging(h), f"Der Deckel ist niedrig.[1]({LAW}#page=2)"
    text = flowown.without_quotes(body(h))
    assert first in text
    saved(h, text_0=text.replace(first, "Rest."))
    response = saved(h, text_0=flowown.without_quotes(body(h)).replace("Rest.", first))
    assert "1 frühere Quelle steht wieder im Verzeichnis" in answer(response)
    assert hanging(h) == before and first in body(h)


def test_choosing_a_licence_saves_no_new_version(h):  # noqa: F811
    h["texts"].save("kosten", body(h).replace(f"[1]({LAW}#page=2)", ""), actor="jutta")
    number = h["texts"].version("kosten")["number"]
    assert "Lizenz gespeichert" in answer(saved(h, lizenz="cc-by")) and h["texts"].version("kosten")["number"] == number


def test_an_unchanged_text_with_hidden_words_is_no_refused_save(h):  # noqa: F811
    words = "Ganz andere Worte stehen in diesem Papier."
    claim = h["k"].add_verbatim_claim(sha256=h["anderes"].sha256, quote=words, actor="jutta")["claim"]
    h["texts"].save("kosten", body(h).replace(f"Das endet bald.[3]({LAW}#page=3)", f"\n\n{words}[3]({LAW}#page=3)"), actor="jutta")
    h["k"].block("evidence", h["k"].evidence(claim)[0]["id"], reason="privacy", actor="jutta")
    assert "nichts zu speichern" in answer(saved(h)) and "Lizenz gespeichert" in answer(saved(h, lizenz="cc-by"))


def test_a_source_that_comes_back_with_a_blocked_quote_says_what_to_do(h):  # noqa: F811
    first, quote = f"Der Deckel ist niedrig.[1]({LAW}#page=2)", hanging(h)[1][0]
    saved(h, text_0=flowown.without_quotes(body(h)).replace(first, "Rest."))
    h["k"].block("evidence", h["k"].evidence(quote)[0]["id"], reason="privacy", actor="jutta")
    refused = saved(h, text_0=flowown.without_quotes(body(h)).replace("Rest.", first))
    page = html.unescape(refused.text)
    assert refused.status_code == 400 and "Nimm die Fußnote aus dem Satz" in page and FIRST not in page
    without = flowown.without_quotes(body(h)).replace("Rest.", "Der Deckel ist niedrig.")
    assert "Gespeichert als Fassung" in answer(saved(h, text_0=without))
