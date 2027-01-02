"""How long a book gets, and the order that makes its chapters shorter (ADR-082, addendum „Handing out a book“).

L1 the estimate counts as the book is typeset; L2 every chapter gets its share, and what cannot be done is said; L3 the wanted length is
kept and shown; L4 the button puts an order for every chapter that is too long into the tray; L5 an article of the site stays as it is:
the book gets its own version, in which the author's words stay hers."""

import json
from pathlib import Path
import time
import uuid

import pytest

from open_intelligence.knowledge import articles as texts, booklength, books, flowown
from open_intelligence.acquisition.deletion import delete_original
from open_intelligence.cases.store import CaseError
from open_intelligence.knowledge.bookexport import Editions
from open_intelligence.knowledge.booklength import FORMATS, FRONT, LAST, even, measured, pages, plan, printed
from open_intelligence.knowledge.flowcheck import Checks
from open_intelligence.knowledge.lesung import ReadingError
from open_intelligence.knowledge.lesung_ablage import Orders
from open_intelligence.knowledge.store import KnowledgeError

from test_asking import a  # noqa: F401
from test_book_export import ONLY, add, book_of
from test_books import ONE, chapters, file_of, page, send, shelf
from test_flow_check import checks
from test_flow_article import MINE, TABLE, entries, t  # noqa: F401
from test_flow_export import by_hand, change, linked, p, released  # noqa: F401
from test_flow_filing import articles
from test_lesung import CONSENT, reading, s  # noqa: F401
from test_lesung_redaktion import d, hide_quote  # noqa: F401

BOOK = FORMATS["sachbuch"]
LONG = "\n\n".join(f"Satz {at} sagt etwas über die Kosten der Anlage und wer sie am Ende zahlt. " * 6 for at in range(90))


def long_text(name="Anhang") -> str:
    return ONLY.replace("# Buch: Anhang", f"# Buch: {name}").replace("## Quellen", f"{LONG}\n\n## Quellen")


# -- L1, L2 -------------------------------------------------------------------------------------------------------------------

def test_l1_a_full_page_holds_what_the_typeset_one_holds():
    """Measured on chapters denkgut.eu typeset on 1.1.2027: about 1,600 characters to a page of this format."""
    text = "# A\n\n" + "\n\n".join(["x" * 520] * 60)
    found = measured(text, BOOK)
    assert 1_400 <= found["zeichen"] / (found["punkte"] / BOOK.height / booklength.FILLED) <= 1_750
    assert pages(measured(text, FORMATS["taschenbuch"])["punkte"], FORMATS["taschenbuch"]) > pages(found["punkte"], BOOK)


def test_l1_tables_pictures_and_quotes_take_room_and_are_no_running_text():
    bare = measured("# A\n\nText.", BOOK)
    for more in (TABLE, "![Der Weg](bild:weg.svg)", "> [[A3]]"):
        found = measured(f"# A\n\nText.\n\n{more}", BOOK)
        assert found["punkte"] > bare["punkte"] and found["laufend"] == bare["laufend"] and found["zeichen"] == bare["zeichen"]
    assert measured("# A\n\n> [[A3]]", BOOK, {3: "x" * 900})["punkte"] > measured("# A\n\n> [[A3]]", BOOK, {3: "x" * 90})["punkte"]
    # the numbers of the notes take no room
    assert measured("# A\n\nText.[1](https://e.org/a)\n\n## Quellen\n\n1. [Brief](https://e.org/a)\n", BOOK) == bare


def test_l1_footnotes_take_room_on_the_pages_of_their_chapter():
    text = "# A\n\n" + "\n\n".join(["x" * 520] * 30)
    bare, few, long = (measured(text, BOOK, None, feet) for feet in ([], ["y" * 40] * 20, ["y" * 400] * 20))
    assert bare["punkte"] < few["punkte"] < long["punkte"] and bare["laufend"] == few["laufend"] == long["laufend"]
    assert few["punkte"] - bare["punkte"] >= 20 * 12        # one line each, and the rule above them
    assert few["punkte"] - bare["punkte"] - 20 * 12 == booklength.RULE * pages(bare["punkte"] + 20 * 12, BOOK)
    assert long["punkte"] - few["punkte"] == pytest.approx(20 * 5 * 11, rel=0.35)


@pytest.mark.parametrize("number, expected", [(20, 36), (36, 36), (37, 40), (41, 42), (54, 54), (55, 56), (97, 100)])
def test_l1_a_press_fills_up_with_empty_pages(number, expected):
    assert printed(number) == expected


def chapter(name, size, *, prose=1.0, seiten=""):
    points = size * BOOK.height * booklength.FILLED
    return {"id": name, "seiten": seiten, "punkte": points, "laufend": points * prose, "zeichen": size * 1_600}


def by(found) -> dict:
    return {one["id"]: one for one in found["kapitel"]}


def test_l2_without_a_wish_nothing_has_to_go():
    found = plan([chapter("a", 13), chapter("b", 8)], [3], None, BOOK)
    assert found["heute"] == found["ziel"] == printed(FRONT + LAST + even(3) + 14 + 8) and not any("hoechstens" in one for one in found["kapitel"])


def test_l2_every_chapter_gives_its_share():
    found = plan([chapter("a", 30), chapter("b", 10)], [8], 48, BOOK)
    assert found["geht"] and found["ziel"] <= 48 and by(found)["a"]["ziel"] == 24 and by(found)["b"]["ziel"] == 8
    a = by(found)["a"]
    assert a["zeichen"] == 48_000 and a["hoechstens"] == pytest.approx(48_000 * 24 / 30 * 0.97, abs=200)


def test_l2_the_wish_is_what_is_printed_with_the_empty_pages():
    found = plan([chapter("a", 30), chapter("b", 10)], [8], 51, BOOK)       # 51 would be printed as 52
    assert found["ziel"] <= 51


def test_l2_pages_a_person_gave_a_chapter_count_and_a_planned_one_is_kept_free():
    found = plan([chapter("a", 14, seiten="9"), {"id": "b", "seiten": "5"}, {"id": "c", "seiten": ""}], [4], None, BOOK)
    assert by(found)["a"]["ziel"] == 8 and by(found)["b"]["ziel"] == 6 and found["ungeplant"] == 1


def test_l2_what_shortening_cannot_do_is_said():
    found = plan([chapter("a", 20, prose=0.2), chapter("b", 10)], [8], 36, BOOK)
    assert not found["geht"] and by(found)["a"]["ziel"] >= 16 and by(found)["b"]["ziel"] >= 4
    assert plan([], [0], 36, BOOK)["heute"] == 0


def test_l2_no_order_asks_for_less_than_what_has_to_stay():
    for around in range(0, 40, 3):
        for text in range(1, 40, 2):
            one = chapter("a", (around + text) / 10, prose=text / (around + text))
            [found, _] = plan([{**one, "zeichen": text * 160}, {"id": "b", "seiten": "40"}], [2], 36, BOOK)["kapitel"]
            if "hoechstens" in found:
                part = found["hoechstens"] / (text * 160)
                assert part >= booklength.KEPT - 0.01 and (around + text * part) / 10 <= found["ziel"] + 0.1     # and that is enough


# -- L3 -------------------------------------------------------------------------------------------------------------------------

def test_l3_the_length_is_kept_shown_and_goes_out(p, tmp_path):  # noqa: F811
    add(p, body=long_text())
    book = book_of(p, "anhang")
    assert send(p, book, "umfang", umfang="36", format="taschenbuch").status_code == 303
    shown = page(p, book, "/ausgabe")
    assert 'value="36"' in shown and '<option value="taschenbuch" selected' in shown and "gewünscht sind höchstens 36" in shown
    assert "Kapitel auf diese Länge kürzen lassen" in shown or "So kurz wird das Buch" in shown
    out = Editions(shelf(p)).export(book, shelf(p).shown(book)["stand"], tmp_path, actor="jutta")
    found = json.loads((Path(out["out_dir"]) / "buch.json").read_text())
    assert found["buch"]["format"] == "taschenbuch" and found["buch"]["hoechstens_seiten"] == 36 and found["buch"]["geschaetzte_seiten"] > 36
    assert any("gewünscht sind höchstens 36" in one for one in found["offen"])


@pytest.mark.parametrize("given", [{"umfang": "35"}, {"umfang": "901"}, {"umfang": "viele"}, {"format": "a4"}])
def test_l3_what_no_press_prints_is_refused(p, given):  # noqa: F811
    book = book_of(p)
    before = file_of(p, book).read_bytes()
    assert send(p, book, "umfang", **{"umfang": "96", "format": "sachbuch", **given}).status_code == 400
    assert file_of(p, book).read_bytes() == before


# -- L4 -------------------------------------------------------------------------------------------------------------------------

@pytest.fixture
def b(by_hand):  # noqa: F811
    """A book with a long released chapter of its own; "kosten" is an article a person wrote herself."""
    add(by_hand, body=long_text())
    by_hand["book"] = book_of(by_hand, "anhang")
    send(by_hand, by_hand["book"], "umfang", umfang="36", format="sachbuch")
    return by_hand


def orders_of(b, slug) -> list[dict]:
    return [one for one in b["orders"].all()[0] if one["artikel"] == slug]


def test_l4_the_button_puts_one_order_into_the_tray_and_the_result_is_a_proposal(b):
    shown = page(b, b["book"], "/ausgabe")
    assert "Kapitel auf diese Länge kürzen lassen" in shown
    target = Editions(shelf(b)).shown(b["book"])["umfang"]["kapitel"][0]
    answer = send(b, b["book"], "kuerzen", fall="f")
    assert answer.status_code == 303, answer.text
    [order] = orders_of(b, "anhang")
    given = b["orders"].hand_out(order["id"])
    assert "Kürze dieses Buchkapitel: „anhang“" in given and f"höchstens {target['ziel']} haben" in given and str(target["hoechstens"]) in given
    now, before = articles(b).version("anhang"), articles(b).version("anhang", 1)
    assert (now["number"], now["status"], now["body"].rstrip()) == (2, "draft", before["body"].rstrip()) and before["status"] == "approved"   # only a draft may be read
    assert chapters(b, b["book"])[0]["freigabe"]["fassung"] == 1
    assert send(b, b["book"], "kuerzen", fall="f").status_code == 400       # the same order is not placed twice
    assert len(orders_of(b, "anhang")) == 1
    version, packed, _, _ = b["orders"].packed("anhang")
    with pytest.raises(ReadingError, match="eine neue Zahl|nicht kürzer"):      # without an entry nothing new comes back
        b["orders"].deliver(order["id"], reading(b), [], packed.text.replace("Das steht", "Noch ein Satz. Das steht"), stand="01.01.2027", tools="Claude", version=2)
    # the session gives back the chapter without most of its text and without any entry
    kept = "\n\n".join(one for one in packed.text.split("\n\n") if not one.startswith("Satz ") or one.startswith("Satz 1 "))
    b["orders"].deliver(order["id"], reading(b), [], kept, stand="01.01.2027", tools="Claude", version=version["number"])
    place = f"/fliesstext/anhang/nachtrag/{order['id']}"
    shown = b["c"].get(place)
    assert shown.status_code == 200
    told, _, text = shown.text.partition("</details>")      # what was cut is shown in the old words, and no longer stands in the new text
    assert "89 Absätze sind gestrichen oder geändert" in told and "Satz 7 sagt" in told and "Satz 7 sagt" not in text and "Satz 1 sagt" in text
    from test_redaktion import post
    assert post(b["c"], f"{place}/uebernehmen", shown.text, ergebnis="1").status_code == 303
    now = Editions(shelf(b)).shown(b["book"])
    assert now["umfang"]["heute"] == 36 and now["umfang"]["kapitel"][0]["heute"] < target["heute"] and now["buch"]["kapitel"][0]["stand"] == "entwurf"


def test_l4_a_page_left_open_or_nothing_to_shorten_places_nothing(b):
    old = shelf(b).shown(b["book"])["stand"]
    assert send(b, b["book"], "umfang", umfang="", format="sachbuch").status_code == 303
    assert send(b, b["book"], "aendern", kapitel=chapters(b, b["book"])[0]["id"], **{**ONE, "titel": "anhang", "seiten": ""}).status_code == 303
    assert "inzwischen geändert" in send(b, b["book"], "kuerzen", stand=old, fall="f").text
    assert "muss kürzer" in send(b, b["book"], "kuerzen", fall="f").text and orders_of(b, "anhang") == []


def test_l4_a_planned_chapter_is_not_shortened(b):
    store = shelf(b)
    new = store.add(b["book"], store.shown(b["book"])["stand"], after="", actor="jutta", titel="Neu", worum="", notiz="", seiten="4", nummer="ja", web="nein")
    with pytest.raises(KnowledgeError, match="Entwurf oder einer freigegebenen"):
        store.shorten(b["book"], store.shown(b["book"])["stand"], new, "f", {"heute": 4, "ziel": 2, "zeichen": 1, "hoechstens": 1}, actor="jutta")


def shorten(t, book, one, **given):  # noqa: F811
    return shelf(t).shorten(book, given.pop("stand", shelf(t).shown(book)["stand"]), one, "f", LENGTH, actor="jutta")


def test_l4_an_old_page_a_missing_mark_and_old_words_place_nothing(b):
    one = chapters(b, b["book"])[0]["id"]
    with pytest.raises(KnowledgeError, match="inzwischen geändert"):
        shorten(b, b["book"], one, stand=1)
    add(b, "ohne", long_text().replace("# Buch: Anhang", "# Ohne Zeichen"))
    other = book_of_name(b, "Zweites", "ohne")
    with pytest.raises(KnowledgeError, match="fehlt darin"):
        shorten(b, other, chapters(b, other)[0]["id"])
    hide_quote(b, "law", "Erlaubt sind inländische Fonds.")
    assert delete_original(b["ctx"], CONSENT, b["law"].retrieval_id, actor="jutta").complete
    time.sleep(1.1)         # the times are kept to the second
    shelf(b).change(b["book"], shelf(b).shown(b["book"])["stand"], fresh=True, actor="jutta", titel="Neu gelesen", untertitel="", leitfrage="")
    with pytest.raises(KnowledgeError, match="Angaben des Kapitels"):
        shorten(b, b["book"], one)
    assert orders_of(b, "anhang") == orders_of(b, "ohne") == []


def test_l4_only_an_order_to_shorten_comes_back_without_entries_and_brings_no_number(b):
    version, packed, _, _ = b["orders"].packed("kosten")
    def answer(order, old, new):
        return b["orders"].deliver(order, reading(b), [], packed.text.replace(old, new), stand="01.01.2027", tools="Claude", version=version["number"])
    order = b["orders"].place("f", "Ergänze die Zahlen für 2026", actor="jutta", article="kosten")
    with pytest.raises(ReadingError, match="Einträge halten nicht"):
        answer(order, "Der erste Satz der KI.", "Der Chef log.")
    b["orders"].withdraw(order, actor="jutta")
    order = b["orders"].place("f", "Kürze", actor="jutta", article="kosten", shorten=True)
    with pytest.raises(ReadingError, match="eine neue Zahl"):
        answer(order, "Der erste Satz der KI.", "Es kostet 9 Mrd.")
    with pytest.raises(ReadingError, match="leeren Liste"):       # entries would only hide that the sentence has none
        b["orders"].deliver(order, reading(b), entries(reading(b), b), packed.text.replace("Der erste Satz der KI.", "Der Chef log."),
                            stand="01.01.2027", tools="Claude", version=version["number"])
    for cited in ("Er log {{nr 1}}.", "Er log.\n\n> {{1}}"):
        with pytest.raises(ReadingError):       # there is no entry to cite
            answer(order, "Der erste Satz der KI.", cited)
    with pytest.raises(ReadingError, match="andere Fußnoten"):
        answer(order, "[[Q1]]", "")
    answer(order, "Der erste Satz der KI.", "Der Chef log.")
    page_ = b["c"].get(f"/fliesstext/kosten/nachtrag/{order}").text
    told = page_.split("neu formuliert")[1].split("</ul>")[0]
    assert "Niemand hat das mit den Quellen verglichen" in told and "Der Chef log." in told and "dritter Satz" not in told


def test_l4_a_note_that_moved_within_its_paragraph_is_named_on_the_page(b):
    version, packed, _, _ = b["orders"].packed("kosten")
    order = b["orders"].place("f", "Kürze", actor="jutta", article="kosten", shorten=True)
    text = packed.text.replace(" Der zweite Satz der KI.[[Q1]]", "[[Q1]]")
    assert text != packed.text
    b["orders"].deliver(order, reading(b), [], text, stand="01.01.2027", tools="Claude", version=version["number"])
    told = b["c"].get(f"/fliesstext/kosten/nachtrag/{order}").text.split("andere Fußnote als vorher")[1].split("</ul>")[0]
    assert f"<li>{MINE}</li>" in told          # her own words, now with the note of the sentence that was cut


@pytest.mark.parametrize("old, new, found", [
    ("A steigt. B sinkt.[1](u:a)", "A steigt.[1](u:a)", [True]),                    # the one note of the paragraph
    ("A steigt.[1](u:a)\n\nX.\n\nA steigt.[2](u:b)", "A steigt.[1](u:a)[2](u:b)", []),     # said twice, now once
    ("A steigt.[1](u:a) B sinkt.", "A steigt. B sinkt.", [False]),
    ("A steigt.[1](u:a)\n\nB sinkt.[2](u:b)", "A steigt.[2](u:b)", [False]),
    ("A steigt.[1](u:a)\n\nB sinkt.[2](u:b)", "A steigt.[1](u:a)[2](u:b)", [False]),
    ("A steigt.[1](u:a) B sinkt.[2](u:b)", "B sinkt.[2](u:b)", [])])
def test_l4_which_notes_a_sentence_may_have(old, new, found):
    old, new = (text.replace("(u:", "(https://e.org/") for text in (old, new))
    assert [right for _, right in flowown.notes_moved(old, new)] == found


def test_l4_one_refused_order_does_not_stop_the_next_chapter(by_hand, monkeypatch):  # noqa: F811
    t = by_hand  # noqa: F811
    add(t, body=long_text())
    book, real, tried = book_of(t, "kosten", "anhang"), Orders.place, []

    def place(self, *args, **given):
        tried.append(given["article"])
        if len(tried) == 1:
            raise ReadingError("gerade belegt")
        return real(self, *args, **given)
    monkeypatch.setattr(Orders, "place", place)
    shown = Editions(shelf(t)).shown(book)
    wanted = [{**one, **LENGTH} for one in shown["umfang"]["kapitel"]]
    monkeypatch.setattr(Editions, "shown", lambda self, book: {**shown, "umfang": {"kapitel": wanted}})
    placed, refused = Editions(shelf(t)).shorten(book, shown["buch"]["stand"], "f", actor="jutta")
    assert placed == 1 and len(refused) == 1 and "gerade belegt" in refused[0] and len(tried) == 2


def test_l4_a_released_text_stays_released_if_no_order_can_be_placed(b):
    add(b, "klammer", long_text("Klammer").replace("Das steht in", "Ein {{Platzhalter}} steht hier. Das steht in"))
    book = book_of_name(b, "Zweites", "klammer")
    with pytest.raises(ReadingError, match="{{"):
        shorten(b, book, chapters(b, book)[0]["id"])
    assert chapters(b, book)[0]["stand"] == "freigegeben" and articles(b).version("klammer")["number"] == 1


def test_l4_the_protection_level_decides(b, monkeypatch):
    def refuse(self):
        raise ReadingError("die Schutzstufe lässt keine externe KI zu")
    monkeypatch.setattr(Orders, "_level", refuse)
    with pytest.raises(ReadingError, match="Schutzstufe"):
        shorten(b, b["book"], chapters(b, b["book"])[0]["id"])
    assert articles(b).version("anhang")["number"] == 1


def test_l4_a_research_without_an_article_still_needs_its_entries(b):
    order = b["orders"].place("f", "Wer zahlt?", actor="jutta")
    with pytest.raises(ReadingError, match="Einträge halten nicht"):
        b["orders"].deliver(order, reading(b), [], "# A\n\nText.", stand="01.01.2027", tools="Claude")


def test_l4_a_source_whose_sentence_was_cut_is_not_printed(b):
    from open_intelligence.knowledge.citations import Citations
    body = articles(b).version("anhang")["body"]
    used = Citations(articles(b), {}).of([("k", body)])
    cut = Citations(articles(b), {}).of([("k", body.replace("Das steht in einem Brief.[1](https://example.org/brief.pdf#page=2)", "Kurz."))])
    assert len(used[1]) == 1 and cut == ({"k": []}, [])


# -- L5 -------------------------------------------------------------------------------------------------------------------------

LENGTH = {"heute": 10, "ziel": 6, "zeichen": 9_000, "hoechstens": 5_000}


def book_of_name(t, name, slug) -> str:  # noqa: F811
    store = shelf(t)
    book = store.create(actor="jutta", titel=name, untertitel="", leitfrage="")
    store.take(book, store.shown(book)["stand"], [slug], actor="jutta")
    return book


def web_book(t) -> tuple[str, str]:  # noqa: F811
    book = book_of(t, "kosten")
    return book, chapters(t, book)[0]["id"]


def test_l5_an_article_of_the_site_stays_and_the_book_gets_its_own(by_hand):  # noqa: F811
    t = by_hand  # noqa: F811
    released(t)
    book, one = web_book(t)
    before = articles(t).version("kosten")
    slug, stand = shelf(t).shorten(book, shelf(t).shown(book)["stand"], one, "f", LENGTH, actor="jutta")
    assert stand == shelf(t).shown(book)["stand"]
    now = chapters(t, book)[0]
    assert articles(t).version("kosten") == before and now["webfassung"]["slug"] == "kosten" and now["webfassung"]["stand"] == "freigegeben"
    assert now["slug"] == slug != "kosten" and now["nur_buch"] and now["text"] == "Buch: Kosten" and now["stand"] == "entwurf"
    made = articles(t).version(slug)
    assert made["body"].replace("# Buch: Kosten", "# Kosten").replace(f"- Adresse: {slug}", "- Adresse: kosten") == before["body"]
    hers = flowown.own_places(before["body"], articles(t).own_text("kosten"))
    assert MINE in " ".join(hers) and flowown.own_places(made["body"], articles(t).own_text(slug)) == hers
    [order] = orders_of(t, slug)
    assert MINE in t["orders"].hand_out(order["id"]).split("--- Was hinter den Marken steht")[1]
    assert orders_of(t, "kosten") == []


def test_l5_results_of_an_order_are_not_copied_out_of_reach_of_their_blocks(p):  # noqa: F811
    released(p)
    book, one = web_book(p)
    known = len(articles(p).articles())
    with pytest.raises(KnowledgeError, match="Rechercheauftrag"):
        shelf(p).shorten(book, shelf(p).shown(book)["stand"], one, "f", LENGTH, actor="jutta")
    assert len(articles(p).articles()) == known and chapters(p, book)[0]["slug"] == "kosten"


def past(t, slug) -> None:  # noqa: F811
    """The article once used a quote that is blocked for good now."""
    quote = "Inländische Fonds begrüßen wir"
    claim = t["k"].add_verbatim_claim(sha256=t["letter"].sha256, quote=quote, actor="jutta", case="f")["claim"]
    change(t, lambda body: body.replace("## Der Deckel", f"> [[A{claim}]]\n\n## Der Deckel", 1))
    change(t, lambda body: body.replace(f"> [[A{claim}]]\n\n", ""))
    t["claim"] = claim


def block(t) -> None:  # noqa: F811
    t["k"].block("evidence", t["k"].evidence(t["claim"])[0]["id"], reason="legal_requirement", actor="jutta")


def test_l5_what_an_article_once_used_still_stops_its_book_version(by_hand):  # noqa: F811
    t = by_hand  # noqa: F811
    past(t, "kosten")
    book, one = web_book(t)
    block(t)
    known = len(articles(t).articles())
    with pytest.raises(KnowledgeError, match="enthielt etwas Gesperrtes"):
        shorten(t, book, one)
    assert len(articles(t).articles()) == known


def test_l5_a_block_after_the_copy_was_made_reaches_it_too(by_hand):  # noqa: F811
    t = by_hand  # noqa: F811
    past(t, "kosten")
    book, one = web_book(t)
    slug, _ = shorten(t, book, one)
    [order] = orders_of(t, slug)
    assert MINE in t["orders"].hand_out(order["id"])
    block(t)
    with pytest.raises(ReadingError, match="may not be shown"):
        t["orders"].hand_out(order["id"])


def test_l5_an_article_from_before_a_deletion_is_not_copied_into_a_younger_chapter(by_hand):  # noqa: F811
    t = by_hand  # noqa: F811
    hide_quote(t, "law", "Erlaubt sind inländische Fonds.")
    assert delete_original(t["ctx"], CONSENT, t["law"].retrieval_id, actor="jutta").complete
    time.sleep(1.1)
    store = shelf(t)
    book = store.create(actor="jutta", titel="Neu", untertitel="", leitfrage="")
    one = store.add(book, 1, after="", actor="jutta", titel="Kosten", worum="", notiz="", seiten="", nummer="ja", web="nein")
    store.connect(book, 2, one, "kosten", actor="jutta")
    with pytest.raises(KnowledgeError, match="enthielt etwas Gesperrtes"):
        shorten(t, book, one)


def test_l5_the_tray_asks_how_old_the_words_of_a_copy_are(by_hand):  # noqa: F811
    t = by_hand  # noqa: F811
    hide_quote(t, "law", "Erlaubt sind inländische Fonds.")
    assert delete_original(t["ctx"], CONSENT, t["law"].retrieval_id, actor="jutta").complete
    time.sleep(1.1)
    articles(t).copy("kosten", "kopie", title="Buch: Kosten", actor="jutta",
                     body=articles(t).version("kosten")["body"].replace("# Kosten", "# Buch: Kosten"))
    order = t["orders"].place("f", "Kürze", actor="jutta", article="kopie", shorten=True)
    with pytest.raises(ReadingError, match="gesperrter Wortlaut"):
        t["orders"].hand_out(order)


def test_l5_the_reading_before_a_release_asks_it_too(by_hand, monkeypatch):  # noqa: F811
    t = by_hand  # noqa: F811
    time.sleep(1.1)
    articles(t).copy("kosten", "kopie", title="Buch: Kosten", actor="jutta",
                     body=articles(t).version("kosten")["body"].replace("# Kosten", "# Buch: Kosten"))
    asked, real = set(), Checks._repeats

    def noted(self, slug):
        repeats = real(self, slug)
        return lambda text, *written: asked.update(written) or repeats(text, *written)
    monkeypatch.setattr(Checks, "_repeats", noted)
    checks(t).listing("kopie", everything=True)
    assert articles(t).begun("kosten") in asked and articles(t).version("kopie")["created_at"] not in asked


def test_l5_a_copy_keeps_the_whole_past_but_not_what_came_later(by_hand):  # noqa: F811
    t = by_hand  # noqa: F811
    book, one = web_book(t)
    begun = articles(t).begun("kosten")
    slug, _ = shorten(t, book, one)
    past(t, "kosten")           # the article goes on by itself
    assert t["claim"] in articles(t).cited_ever("kosten") and t["claim"] not in articles(t).cited_ever(slug)
    assert articles(t).begun(slug) == begun and articles(t).cited_ever(slug) <= articles(t).cited_ever("kosten")


def test_l5_the_name_of_an_imported_file_makes_no_copy(by_hand):  # noqa: F811
    t = by_hand  # noqa: F811
    store = articles(t)
    store._save("datei", "# Datei\n\nText.\n", actor="jutta", origin="imported", source_name="Buchfassung von Kapitel 3.md", flow="feuilleton",
                new={"title": "Datei", "kind": "artikel"})
    assert store.cited_ever("datei") == set() and store.begun("datei") == store.version("datei")["created_at"]


def test_l5_a_copy_whose_article_is_gone_goes_nowhere(by_hand):  # noqa: F811
    store = articles(by_hand)
    store._save("ohne", "# Buch: Ohne\n\nText.\n", actor="jutta", origin="imported", source_name=texts.COPY_OF + str(uuid.uuid4()), flow="feuilleton",
                new={"title": "Buch: Ohne", "kind": "kapitel"})
    with pytest.raises(KnowledgeError, match="not there any more"):
        store.cited_ever("ohne")


def test_l5_the_runs_of_a_model_count_for_the_copy(by_hand):  # noqa: F811
    t = by_hand  # noqa: F811
    book, one = web_book(t)
    slug, _ = shorten(t, book, one)

    def insert(db, table, **given) -> int:
        """A row with what it must have; numbers where the table asks for them."""
        columns = {row["name"]: 1 if row["type"] == "INTEGER" else "x" for row in db.execute(f"PRAGMA table_info({table})")
                   if row["notnull"] and row["name"] != "id" and row["dflt_value"] is None} | given
        return db.execute(f"INSERT INTO {table} ({','.join(columns)}) VALUES ({','.join('?' * len(columns))})", list(columns.values())).lastrowid
    with t["k"]._db() as db:
        db.execute("PRAGMA ignore_check_constraints = ON")
        version = db.execute("SELECT MIN(id) FROM article_versions WHERE article = (SELECT id FROM articles WHERE slug = 'kosten')").fetchone()[0]
        run = insert(db, "model_runs", inputs="[]", configuration="{}")
        insert(db, "text_proposals", version=version, model_run=run)
    assert [one["id"] for one in articles(t).proposal_runs(slug)] == [run]


def test_l5_a_heading_of_her_own_is_no_obstacle(by_hand):  # noqa: F811
    t = by_hand  # noqa: F811
    change(t, lambda body: body.replace("# Kosten", "# Mein ganz eigener Titel", 1))
    book, one = web_book(t)
    slug, _ = shorten(t, book, one)
    assert articles(t).version(slug)["title"] == "Buch: Mein ganz eigener Titel"


@pytest.mark.parametrize("found", [([], 1), ([], 0)], ids=["an order cannot be read", "the tray was left behind"])
def test_l5_orders_nobody_can_read_count_as_taken(p, monkeypatch, found):  # noqa: F811
    released(p)
    if found[1]:
        monkeypatch.setattr(type(articles(p)), "versions", lambda self, slug, real=type(articles(p)).versions: [
            {**one, "origin": "written", "source_name": ""} for one in real(self, slug)])
    book, one = web_book(p)
    monkeypatch.setattr(Orders, "taken", lambda self, slug, version: found)
    with pytest.raises(KnowledgeError, match="Rechercheauftrag"):
        shorten(p, book, one)


def test_l5_a_web_version_that_is_there_is_not_pushed_out(by_hand):  # noqa: F811
    t = by_hand  # noqa: F811
    book, one = web_book(t)
    store = shelf(t)
    store.edit(book, store.shown(book)["stand"], one, actor="jutta", titel="Kosten", worum="", notiz="", seiten="", nummer="ja", web="ja")
    store.write(book, store.shown(book)["stand"], one, which=books.WEB_TEXT, actor="jutta")
    with pytest.raises(KnowledgeError, match="schon eine Webfassung"):
        shorten(t, book, one)


def test_l5_nothing_is_made_for_an_order_that_may_not_be_placed(by_hand):  # noqa: F811
    """Everything that stands against the order, and a hidden place in the article, is asked before the copy is made."""
    t = by_hand  # noqa: F811
    book, one = web_book(t)
    store, known = shelf(t), len(articles(t).articles())
    with pytest.raises(CaseError):
        store.shorten(book, store.shown(book)["stand"], one, "gibt-es-nicht", LENGTH, actor="jutta")
    t["k"].add_verbatim_claim(sha256=t["letter"].sha256, quote="Inländische Fonds begrüßen wir", actor="jutta", case="f")
    change(t, lambda body: body.replace("dritter Satz", "Inländische Fonds begrüßen wir, dritter Satz"))
    hide_quote(t, "letter", "Inländische Fonds begrüßen wir")
    with pytest.raises((KnowledgeError, ReadingError)) as caught:
        store.shorten(book, store.shown(book)["stand"], one, "f", LENGTH, actor="jutta")
    assert "begrüßen" not in str(caught.value)
    assert len(articles(t).articles()) == known and chapters(t, book)[0]["slug"] == "kosten"


def test_l1_the_footnotes_of_a_chapter_count_in_the_length_of_the_book(p, monkeypatch):  # noqa: F811
    from open_intelligence.knowledge import bookexport
    add(p, body=long_text())
    book = book_of(p, "anhang")
    before = Editions(shelf(p)).shown(book)["umfang"]["kapitel"][0]["heute"]
    monkeypatch.setattr(bookexport, "footnotes", lambda *args: [{"nummer": at, "ersetzt": [1], "text": "x" * 400} for at in range(1, 91)])
    assert Editions(shelf(p)).shown(book)["umfang"]["kapitel"][0]["heute"] >= before + 8
