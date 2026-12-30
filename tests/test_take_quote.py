"""„In meinen Text übernehmen“ (ADR-083, point 6): a quote of a result goes into a flowing text of a person, locked.

B1 the quote comes from the stored original and stands locked in the text; B2 nothing hidden gets into a text this
way, and nothing is left behind by a refusal; B3 the text goes on from the version the person saw; B4 the quote
stands only between the parts of the text, never inside one or in the part on what was checked."""

import html
import re

import pytest

from open_intelligence.knowledge import articles as articles_module
from open_intelligence.knowledge.articles import Articles, quote_places, with_quote
from open_intelligence.knowledge.flowtext import LIMITS
from open_intelligence.knowledge.lesung import ReadingError
from open_intelligence.knowledge.lesung_ansicht import View
from open_intelligence.knowledge.store import KnowledgeStore

from test_lesung import CONSENT, SECRET, add, s  # noqa: F401
from test_lesung_redaktion import DEMAND, d, deliver, hide_quote, view  # noqa: F401
from test_redaktion import post
from test_redaktion_library import shown

BODY = f"# Mein Text\n\nErster Absatz.\n\n## Kosten\n\nZweiter Absatz.\n\n{LIMITS}\n\n- **Zitat:** Geprüft.\n"
TAKE = "In meinen Text übernehmen"


@pytest.fixture
def t(d):  # noqa: F811
    d["order"] = deliver(d)
    d["base"] = f"/auftraege/{d['order']}"
    d["texts"] = Articles(KnowledgeStore(d["ctx"], CONSENT))
    d["texts"].create("mein-text", title="Mein Text", actor="jutta", flow="bericht", body=BODY)
    return d


def body(t, slug="mein-text") -> str:
    return t["texts"].shown(slug)[0]["body"]


def after(text: str, start: str) -> int:
    return next(p["position"] for p in quote_places(text) if p["text"].startswith(start))


def take(t, nr=3, start="Erster", slug="mein-text", basis="1", **more):
    address = f"{t['base']}/nr/{nr}/uebernehmen"
    page = t["c"].get(f"{address}?ergebnis=1").text
    return post(t["c"], address, page if 'name="csrf"' in page else t["c"].get(t["base"]).text, **{
        "ergebnis": "1", "text": slug, "basis_version": basis, "stelle": str(after(BODY, start)), **more})


# -- a person takes a quote -------------------------------------------------------------------------------------------

def test_b1_a_quote_goes_locked_into_the_text_at_the_chosen_place(t):
    page = t["c"].get(f"{t['base']}/nr/3/uebernehmen?ergebnis=1")
    assert page.status_code == 200 and DEMAND in shown(page.text) and "Mein Text" in shown(page.text)
    answer = take(t)
    assert answer.status_code == 303, answer.text
    place = answer.headers["location"]
    assert place.startswith("/fliesstext/mein-text?ok=") and place.endswith("#zitat-1")
    claim = int(re.search(r"\[\[A(\d+)\]\]", body(t))[1])
    assert body(t) == BODY.replace("Erster Absatz.\n", f"Erster Absatz.\n\n> [[A{claim}]]\n")
    assert t["texts"].shown("mein-text")[0]["number"] == 2 and body(t).count("[[A") == 1
    kept = t["k"].claim(claim)
    assert kept["rendering"] == "woertlich" and DEMAND in kept["text"]
    page = t["c"].get(place.split("#")[0]).text
    assert 'id="zitat-1"' in page and DEMAND in html.unescape(page)
    assert t["texts"].shown("mein-text", 1)[0]["body"] == BODY


def test_every_page_with_a_quote_offers_it(t):
    offered = f'href="{t["base"]}/nr/3/uebernehmen?ergebnis=1"'
    for page in ("", "?ansicht=zeit", "?ansicht=beteiligte", "/nr/3"):
        assert offered in t["c"].get(t["base"] + page).text, page
    assert f'{t["base"]}/nr/1/uebernehmen' in t["c"].get(f"{t['base']}?ansicht=regeln").text
    assert "/uebernehmen" not in t["c"].get(f"{t['base']}?ansicht=luecken").text


def test_the_same_quote_twice_rests_on_one_claim(t):
    assert take(t).status_code == 303
    again = take(t, start="Mein Text", basis="2")
    assert again.status_code == 303 and again.headers["location"].endswith("#zitat-1")
    assert len(set(re.findall(r"\[\[A\d+\]\]", body(t)))) == 1 and body(t).count("[[A") == 2
    assert len(t["k"].claims()) == 1


def test_the_place_after_the_new_quote_is_named_by_its_number(t):
    take(t)
    text = body(t)
    answer = take(t, nr=1, basis="2", stelle=str(after(text, "Zweiter")))
    assert answer.headers["location"].endswith("#zitat-2")


def test_a_person_chooses_between_several_texts_and_the_last_saved_comes_first(t):
    t["texts"].create("zweiter", title="Zweiter Text", actor="jutta", flow="essay", body="# Zweiter Text\n\nNur hier.\n")
    t["texts"].create("gewoehnlich", title="Gewöhnlicher Artikel", actor="jutta")
    address = f"{t['base']}/nr/3/uebernehmen?ergebnis=1"
    page = shown(t["c"].get(address).text)
    assert "Nur hier." in page and "Erster Absatz." not in page and "Mein Text" in page
    assert "Gewöhnlicher Artikel" not in page
    assert "Erster Absatz." in shown(t["c"].get(f"{address}&text=mein-text").text)
    t["texts"].save("mein-text", BODY.replace("Erster", "Neuer"), actor="jutta")
    assert "Neuer Absatz." in shown(t["c"].get(address).text)


def test_without_a_text_the_page_says_how_to_make_one(d):  # noqa: F811
    base = f"/auftraege/{deliver(d)}"
    page = d["c"].get(f"{base}/nr/3/uebernehmen?ergebnis=1")
    assert page.status_code == 200 and "noch keinen Text" in shown(page.text)
    assert f'href="{base}?ergebnis=1#weiterschreiben"' in page.text and 'name="stelle"' not in page.text
    assert 'id="weiterschreiben"' in d["c"].get(base).text


# -- what is refused --------------------------------------------------------------------------------------------------

def nothing_happened(t, answer) -> None:
    assert answer.status_code == 400, answer.text
    assert t["texts"].shown("mein-text")[0]["number"] == 1 and body(t) == BODY and t["k"].claims() == []


def test_b3_a_text_that_was_changed_meanwhile_stays_as_it_is(t):
    t["texts"].save("mein-text", BODY + "\nNeu.\n", actor="jutta")
    answer = take(t)
    assert answer.status_code == 400 and "neuere Version" in answer.text
    assert "[[A" not in body(t) and t["k"].claims() == []


def test_a_form_sent_twice_takes_the_quote_once(t):
    assert (take(t).status_code, take(t).status_code) == (303, 400)
    assert body(t).count("[[A") == 1


@pytest.mark.parametrize("nr", [5, 6, 99])
def test_an_entry_without_a_quote_gives_none(t, nr):
    assert t["c"].get(f"{t['base']}/nr/{nr}/uebernehmen?ergebnis=1").status_code == 400
    nothing_happened(t, take(t, nr=nr))


def test_b4_only_an_offered_place_is_taken(t):
    limits = len(articles_module.read(BODY)[1])
    for place in ("0", "99", str(limits), str(limits - 1), "", "x"):
        nothing_happened(t, take(t, stelle=place))


def test_only_a_flowing_text_takes_a_quote(t):
    t["texts"].create("gewoehnlich", title="Artikel", actor="jutta")
    t["texts"].save("gewoehnlich", "# Artikel\n\nErster Absatz.\n", actor="jutta")
    for slug in ("gewoehnlich", "gibt-es-nicht"):
        nothing_happened(t, take(t, slug=slug))
        assert t["c"].get(f"{t['base']}/nr/3/uebernehmen?ergebnis=1&text={slug}").status_code == 400


def test_b2_a_quote_hidden_meanwhile_is_neither_shown_nor_taken(t):
    page = t["c"].get(t["base"]).text
    hide_quote(t, "letter", DEMAND)
    before = len(t["k"].claims())
    address = f"{t['base']}/nr/3/uebernehmen"
    gone = t["c"].get(f"{address}?ergebnis=1")
    assert gone.status_code == 400 and DEMAND not in shown(gone.text)
    answer = post(t["c"], address, page, ergebnis="1", text="mein-text", basis_version="1", stelle="2")
    assert answer.status_code == 400 and DEMAND not in shown(answer.text)
    assert body(t) == BODY and len(t["k"].claims()) == before


def test_b2_a_source_whose_name_may_not_be_shown_gives_no_quote(t, monkeypatch):
    v = view(t, t["order"])
    asked = v._repeats
    monkeypatch.setattr(v, "_repeats", lambda text: "Dokument letter" in text or asked(text))
    monkeypatch.setattr(v, "_origin", lambda e: "Dokument letter")
    with pytest.raises(ReadingError, match="Quelle"):
        v.into_text(3, "mein-text", after(BODY, "Erster"), actor="jutta", basis=1)
    assert body(t) == BODY and t["k"].claims() == []


def test_a_text_with_a_hidden_place_takes_nothing_until_it_is_mended(t):
    """What stands there as [gesperrt] would be saved in place of the words."""
    take(t)
    t["k"].block("evidence", t["k"].evidence(1)[0]["id"], reason="privacy", actor="jutta")
    page = t["c"].get(f"{t['base']}/nr/1/uebernehmen?ergebnis=1")
    assert page.status_code == 200 and "gesperrt" in shown(page.text) and 'name="stelle"' not in page.text
    before = len(t["k"].claims())
    refused = take(t, nr=1, basis="2")
    assert refused.status_code == 400 and "gesperrt" in refused.text
    assert t["texts"].shown("mein-text")[0]["number"] == 2 and len(t["k"].claims()) == before


def refuses(t, nr=1, basis="2", why="") -> None:
    """The page offers no place and says why, the form is refused, and no claim is left behind."""
    before, text = len(t["k"].claims()), body(t)
    page = t["c"].get(f"{t['base']}/nr/{nr}/uebernehmen?ergebnis=1")
    assert page.status_code == 200 and 'name="stelle"' not in page.text and why in shown(page.text)
    answer = take(t, nr=nr, basis=basis)
    assert answer.status_code == 400 and why in shown(answer.text)
    assert len(t["k"].claims()) == before and body(t) == text


def test_b2_a_text_with_a_quote_that_no_longer_holds_takes_none_and_leaves_no_claim(t):
    take(t)
    t["k"].add_quote(1, sha256=t["letter"].sha256, quote="Der Musterverband (MV) nimmt Stellung.", actor="jutta",
                     direction="contradicts")
    refuses(t, why="nicht verwendbar")


def test_b2_a_text_of_which_only_the_tools_entry_is_hidden_takes_none(t):
    t["texts"].save("mein-text", BODY, actor="jutta", tools=SECRET)
    hide_quote(t, "letter", SECRET)
    refuses(t, why="gesperrte Stelle")


def test_b2_words_hidden_as_a_quote_of_another_document_are_nowhere_shown_or_taken(t):
    again = add(t, "zweitbrief", f"Auch wir schreiben: {DEMAND} Mehr nicht.\n")
    t["zweitbrief"] = again
    page = t["c"].get(t["base"]).text
    hide_quote(t, "zweitbrief", DEMAND)
    before = len(t["k"].claims())
    for address in (t["base"], f"{t['base']}?ansicht=zeit", f"{t['base']}/nr/3", f"{t['base']}/nr/3/uebernehmen?ergebnis=1"):
        assert DEMAND not in html.unescape(t["c"].get(address).text), address
    answer = post(t["c"], f"{t['base']}/nr/3/uebernehmen", page, ergebnis="1", text="mein-text", basis_version="1",
                  stelle="2")
    assert answer.status_code == 400 and len(t["k"].claims()) == before and body(t) == BODY


def test_a_claim_no_text_can_cite_does_not_stand_in_the_way(t):
    claim = t["k"].add_verbatim_claim(sha256=t["letter"].sha256, quote=DEMAND, actor="jutta", case="f")["claim"]
    t["k"].add_quote(claim, sha256=t["letter"].sha256, quote="Der Musterverband (MV) nimmt Stellung.", actor="jutta")
    t["k"].assess(claim, decision="confirmed", note="belegt", actor="jutta", state=3)
    assert take(t).status_code == 303 and f"[[A{claim}]]" not in body(t)


def test_an_open_proposal_is_named_before_it_is_lost(t, monkeypatch):
    address = f"{t['base']}/nr/3/uebernehmen?ergebnis=1"
    assert "wartet noch ein Vorschlag" not in shown(t["c"].get(address).text)
    monkeypatch.setattr(Articles, "open_drafts", lambda self, slug: [7])
    page = shown(t["c"].get(address).text)
    assert "wartet noch ein Vorschlag" in page and "Zitat einfügen" in page


def test_b2_the_choice_shows_the_words_of_a_quote_and_no_hidden_title(t):
    take(t)
    address = f"{t['base']}/nr/1/uebernehmen?ergebnis=1"
    assert "Zitat: Laut " in shown(t["c"].get(address).text)
    t["texts"].create("geheim", title=SECRET, actor="jutta", flow="bericht", body=f"# {SECRET}\n\nMehr.\n")
    hide_quote(t, "letter", SECRET)
    for page in (t["c"].get(address).text, t["c"].get(f"{address}&text=mein-text").text):
        assert SECRET not in html.unescape(page) and "[gesperrt] (geheim)" in shown(page)


# -- the places of a text -----------------------------------------------------------------------------------------------

def texts_of(text: str) -> list[str]:
    return [p["text"] for p in quote_places(text)]


def test_b4_a_quote_stands_between_the_parts_of_a_text():
    text = ("# T\n\nAbsatz\nin zwei Zeilen.\n\n- eins\n- zwei\n\n| a | b |\n|---|---|\n| 1 | 2 |\n| 3 | 4 |\n\n"
            "> [[A1]]\n\n## H\n1. x\n2. y\nEnde.\n")
    assert texts_of(text) == ["T", "Absatz in zwei Zeilen.", "zwei", "3 | 4", "[[A1]]", "H", "Ende."]
    for place in quote_places(text):
        made = with_quote(text, place["position"], 7)
        old, new = articles_module.read(text)[1], articles_module.read(made)[1]
        assert [p["text"] for p in new] == [*(p["text"] for p in old[:place["position"]]), "[[A7]]",
                                            *(p["text"] for p in old[place["position"]:])]
        assert new[place["position"]]["kind"] == "quote" and articles_module.flow_problems(made) == []
        assert made.replace("> [[A7]]", "").split() == text.split()


def test_b4_the_part_on_what_was_checked_takes_no_quote():
    assert texts_of(BODY) == ["Mein Text", "Erster Absatz.", "Kosten", "Zweiter Absatz."]
    assert texts_of(f"# T\n\nEins.\n\n**{LIMITS.lstrip('# ')}**\n\nMehr.\n") == ["T", "Eins."]


def test_b4_after_the_part_on_what_was_checked_a_person_goes_on():
    assert texts_of(BODY + "\n### Mehr dazu\n\nNoch darin.\n\n## Fazit\n\nMeins.\n")[-3:] == [
        "Zweiter Absatz.", "Fazit", "Meins."]


def test_a_text_without_a_place_says_so(t):
    t["texts"].create("nur-das", title="x", actor="jutta", flow="bericht", body=f"# {LIMITS.lstrip('# ')}\n\nMehr.\n")
    page = shown(t["c"].get(f"{t['base']}/nr/3/uebernehmen?ergebnis=1&text=nur-das").text)
    assert "gibt es keine Stelle" in page and "gesperrt" not in page


@pytest.mark.parametrize("line", ["- — Anna Muster, 2026-12-01", "1. — Anna Muster, 2026-12-01",
                                  "### — Anna Muster, 2026-12-01"])
def test_b4_a_speaker_in_a_list_or_a_heading_keeps_the_words_too(line):
    assert "Wir bleiben." not in texts_of(f"# T\n\nWir bleiben.\n\n{line}\n\nEnde.\n")


def test_b4_a_quote_never_comes_between_words_and_the_person_who_said_them():
    text = "# T\n\nWir bleiben dabei.\n\n— Anna Muster, 2026-12-01\n\nEnde.\n"
    assert texts_of(text) == ["T", "— Anna Muster, 2026-12-01", "Ende."]


def test_a_place_that_is_none_is_refused():
    with pytest.raises(ValueError):
        with_quote(BODY, 6, 1)


def test_b4_a_locked_quote_keeps_the_line_that_says_who_said_it():
    assert texts_of("# T\n\n> [[A1]]\n\n— Anna Muster, 2026-12-01\n\nEnde.\n") == [
        "T", "— Anna Muster, 2026-12-01", "Ende."]


def test_b4_a_speaker_whose_words_follow_belongs_to_nothing_before():
    assert "Eins." in texts_of("# T\n\nEins.\n\n— Anna Muster, 2026-12-01: Wir bleiben.\n\nEnde.\n")


@pytest.mark.parametrize("part, places", [
    (f"**{LIMITS.lstrip('# ')}**\nMehr dazu.\n\nNoch.\n", ["T", "Eins."]),
    (f"Davor.\n**{LIMITS.lstrip('# ')}**\n\nNoch.\n", ["T", "Eins."]),
    (f"- {LIMITS.lstrip('# ')}\n- zwei\n\nWeiter.\n", ["T", "Eins.", "zwei", "Weiter."])])
def test_b4_the_part_on_what_was_checked_is_the_one_a_rewrite_leaves_alone(part, places):
    assert texts_of(f"# T\n\nEins.\n\n{part}") == places
