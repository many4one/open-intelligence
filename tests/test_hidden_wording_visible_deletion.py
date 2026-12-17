"""The deletion erases a wording also where a stored text shows it with markup (#207, Paket 2c, part 2): the text
is read as the page shows it, the place found there is traced back to the stored text and erased there; what lies
around the wording stays. Where a place cannot be traced back, the whole value is erased."""

from __future__ import annotations

import random
import unicodedata

import pytest

from open_intelligence.knowledge import erasure
from open_intelligence.knowledge.erasure import DELETED, ShownWordings, mapped_norm
from open_intelligence.knowledge.store import wording_norm

from test_export import QUOTE, no_network, root, rules, setup  # noqa: F401 (fixtures)
from test_hidden_wording_edges import _save
from test_hidden_wording_visible import SECRET, SHOWN, UMLAUT

SHOWN_MORE = {**SHOWN, "a mark with a shown text": "Frau Beispiel [[S1|schuldet dem Verband]] 4711 Euro",
              "decomposed": unicodedata.normalize("NFD", "Frau Beispiel schuldet dem Verband 4711 Euro")}


def _visible(text):
    return SECRET.casefold() in wording_norm(text)


@pytest.mark.parametrize("way", sorted(SHOWN_MORE))
def test_the_deletion_erases_a_wording_written_with_markup(setup, way):
    s = setup
    number = s["knowledge"].add_claim(SECRET + ".", kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    _save(s, "Vorher. " + SHOWN_MORE[way] + ". Nachher.")
    s["knowledge"].block("claim", number, reason="privacy", actor="jutta", delete=True)
    body = s["articles"].version("w")["body"]
    assert not _visible(body) and DELETED in body
    assert "Vorher." in body and "Nachher." in body
    assert not any(SECRET.casefold() in wording_norm(p["text"]) for p in s["articles"].passages("w"))


def test_the_deletion_of_a_quote_erases_it_in_bold(setup):
    s = setup
    claim = s["knowledge"].add_claim("Eine Aussage zur Forderung des Verbands.", kind="quellenaussage",
                                     rendering="sinngemaess", actor="jutta")
    number = s["knowledge"].add_quote(claim, sha256=s["statement"].sha256, quote=QUOTE, actor="jutta")["evidence"]
    words = QUOTE.split()
    _save(s, " ".join(words[:2] + [f"**{words[2]}**"] + words[3:]) + ", heißt es.")
    s["knowledge"].block("evidence", number, reason="privacy", actor="jutta", delete=True)
    assert QUOTE.casefold() not in wording_norm(s["articles"].version("w")["body"])


def test_after_the_deletion_the_passage_shows_nothing_of_the_wording(setup):
    s = setup
    number = s["knowledge"].add_claim(SECRET + ".", kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    _save(s, SHOWN["bold"] + ".")
    s["knowledge"].block("claim", number, reason="privacy", actor="jutta", delete=True)
    shown, passages = s["articles"].shown("w")
    assert not _visible(shown["body"] or "") and not any(_visible(p["text"] or "") for p in passages)


# -- the tracing back ------------------------------------------------------------------------------------------

def test_what_lies_around_the_wording_stays():
    erased = ShownWordings([SECRET]).sub(DELETED, "Er sagt: Frau **Beispiel** schuldet dem Verband 4711 Euro, ja.")
    assert erased == f"Er sagt: {DELETED}, ja."
    assert ShownWordings([SECRET]).sub(DELETED, f"**{SECRET}**") == f"**{DELETED}**"


def test_an_umlaut_decomposed_in_the_text_is_erased_whole():
    text = "Hier: " + unicodedata.normalize("NFD", UMLAUT) + "."
    erased = ShownWordings([UMLAUT]).sub(DELETED, text)
    assert erased == f"Hier: {DELETED}." and "̈" not in erased


def test_a_short_wording_is_not_erased_and_a_text_without_it_is_not_changed():
    assert ShownWordings(["Kurz und klein."]).sub(DELETED, "Kurz und **klein**.") == "Kurz und **klein**."
    assert not ShownWordings(["Kurz und klein."])
    text = "Eine **ganz** andere Aussage über den Verband."
    assert ShownWordings([SECRET]).sub(DELETED, text) is text


def test_a_place_that_cannot_be_traced_back_erases_the_whole_value(monkeypatch):
    monkeypatch.setattr(erasure, "mapped_norm", lambda text, **fold: ("x", [(0, 1)]))
    assert ShownWordings([SECRET]).sub(DELETED, f"Vorher **{SECRET}** nachher") == DELETED
    assert ShownWordings([SECRET]).sub(DELETED, "nichts davon") == "nichts davon"


def test_the_traced_form_is_the_form_compared_for_many_texts():
    pieces = ["a", "Ä", "Ä", "ß", "ﬁ", " ", "\n", "*", "**", "_", "~~", "`", "\\*", "[x](y)", "[[A1|z]]",
              "[r][1]", "snake_case", "­", "\x00", "가", "가", "́", "!", "(", ")", "["]
    rng = random.Random(207)
    for _ in range(3000):
        text = "".join(rng.choice(pieces) for _ in range(rng.randint(0, 14)))
        normalized, places = mapped_norm(text)
        assert normalized == wording_norm(text), repr(text)
        assert mapped_norm(text, fold=erasure._case_keys)[0] == erasure.erasure_norm(text), repr(text)
        assert len(places) == len(normalized)
        assert all(0 <= start < end <= len(text) for start, end in places)


def test_the_patterns_of_a_deletion_include_the_shown_form():
    found = erasure.patterns([SECRET + "."])
    assert any(isinstance(p, ShownWordings) for p in found)
    assert erasure.erase_text(found, SHOWN["bold"] + ".") == DELETED


def test_the_core_of_a_wording_written_with_markup_is_erased_where_its_full_stop_is_missing():
    erased = ShownWordings([SECRET + "."]).sub(DELETED, "**Frau** Beispiel schuldet dem Verband 4711 Euro, sagt er.")
    assert erased == f"**{DELETED}, sagt er." and SECRET.casefold() not in wording_norm(erased)


def test_an_underscore_after_a_decomposed_umlaut_is_read_as_after_the_composed_one(setup):
    """The reading found: a mark was looked for before the umlaut was composed (NFC first now)."""
    wording = "Die Prü_fung ergab schwere Mängel im Haus"
    stored = unicodedata.normalize("NFD", wording)
    assert wording_norm(stored) == wording_norm(wording)
    assert ShownWordings([wording]).sub(DELETED, "Er: " + stored + ".") == f"Er: {DELETED}."


def test_the_deletion_takes_letter_case_as_before_and_never_reads_ss_for_sharp_s():
    assert ShownWordings(["Straße und Maß sind groß"]).sub(DELETED, "STRASSE UND **MASS** SIND GROSS") == \
        "STRASSE UND **MASS** SIND GROSS"
    assert ShownWordings(["Straße und Maß sind groß"]).sub(DELETED, "Vorher STRAẞE UND **MAẞ** SIND GROẞ nachher") \
        == f"Vorher {DELETED} nachher"


def test_many_places_in_a_long_text_are_all_erased():
    """Every place, and without a run time that grows out of bounds (CPU time, so a busy machine does not count;
    the bound only catches a blow-up, the one-pass rebuild is not timed here)."""
    import time
    text = ("**Frau** Beispiel schuldet dem Verband 4711 Euro. " * 20000)
    start = time.process_time()
    erased = ShownWordings([SECRET + "."]).sub(DELETED, text)
    assert erased.count(DELETED) == 20000
    assert SECRET.casefold() not in wording_norm(erased)
    assert time.process_time() - start < 10.0
