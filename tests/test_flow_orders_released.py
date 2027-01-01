"""An order for a released article, and a quote taken over while its new version waits (ADR-083)."""

import urllib.parse

import pytest

from open_intelligence.knowledge.lesung import ReadingError

from test_asking import a  # noqa: F401
from test_flow_article import HERE, QUESTION, body, extended, ordered, t, write  # noqa: F401
from test_lesung import s  # noqa: F401
from test_lesung_redaktion import d  # noqa: F401
from test_redaktion import post


def release(t) -> None:  # noqa: F811
    number = t["texts"].version("kosten")["number"]
    assert post(t["c"], f"{HERE}/freigeben", t["c"].get(HERE).text, basis_version=str(number), lizenz="cc-by").status_code == 303


def test_a_released_article_gets_a_draft_of_the_same_words_for_its_order(t):  # noqa: F811
    write(t)
    release(t)
    number, words = t["texts"].version("kosten")["number"], body(t).split()
    placed = post(t["c"], "/auftraege", t["c"].get(HERE).text, fall="f", frage=QUESTION, artikel="kosten")
    assert "die freigegebene Fassung bleibt" in urllib.parse.unquote(placed.headers["location"])
    now = t["texts"].version("kosten")
    assert now["number"] == number + 1 and now["status"] == "draft" and body(t).split() == words
    assert t["texts"].version("kosten", number)["status"] == "approved"
    assert QUESTION in t["orders"].hand_out(t["orders"].for_article("kosten")[0]["id"])


def test_an_order_that_may_not_be_placed_makes_no_draft(t):  # noqa: F811
    write(t)
    release(t)
    number = t["texts"].version("kosten")["number"]
    with pytest.raises(ReadingError, match="Zeichen"):
        t["orders"].place("f", "", actor="jutta", article="kosten")
    assert t["texts"].version("kosten")["number"] == number


def test_an_order_for_a_withdrawn_article_is_refused_with_the_way_out(t):  # noqa: F811
    write(t)
    release(t)
    t["texts"].set_status("kosten", "withdrawn", actor="jutta", note="Versuch")
    with pytest.raises(ReadingError, match="Ändere und speichere ihn zuerst"):
        t["orders"].place("f", QUESTION, actor="jutta", article="kosten")
    assert t["orders"].for_article("kosten") == []


def test_taking_a_quote_over_warns_while_a_new_version_waits(t):  # noqa: F811
    write(t)
    order = ordered(t)
    place = f"/auftraege/{order}/nr/3/uebernehmen?ergebnis=1&text=kosten"
    extended(t, order)
    assert "wartet noch ein Vorschlag" in t["c"].get(place).text
    page = t["c"].get(f"{HERE}/nachtrag/{order}").text
    assert post(t["c"], f"{HERE}/nachtrag/{order}/uebernehmen", page, ergebnis="1").status_code == 303
    assert "wartet noch ein Vorschlag" not in t["c"].get(place).text
