"""Hidden wording is compared as the page shows it (#207, Paket 2c, detection; audit finding r2-1; owner decision of
17.12.2026): Markdown emphasis, strike-through, code marks, escapes and a link's address no longer hide a blocked
wording, nor does a decomposed umlaut (Unicode NFC). Invisible characters and ligatures still do (not chosen).
The marks of the earlier procedure refuse until a writer makes them anew."""

from __future__ import annotations

import sqlite3
import unicodedata

import pytest

from open_intelligence.data.original_store import StoreError
from open_intelligence.knowledge.articles import Articles, _norm, foreign_text_obstacles
from open_intelligence.knowledge.export import ExportError
from open_intelligence.knowledge.store import MARK_PROCEDURE, KnowledgeError, KnowledgeStore, visible_text

from test_export import AUTHORITY, PURPOSE, QUOTE, no_network, root, rules, setup  # noqa: F401 (fixtures)
from test_hidden_wording_edges import LABEL, _hide, _save

SECRET = "Frau Beispiel schuldet dem Verband 4711 Euro"
UMLAUT = "Die Gründe der Prüfung überzeugen den Verband nicht"
SHOWN = {
    "bold": "Frau Beispiel **schuldet** dem Verband 4711 Euro",
    "italic with underscores": "Frau Beispiel _schuldet dem Verband_ 4711 Euro",
    "italic with a star": "*Frau Beispiel schuldet* dem Verband 4711 Euro",
    "strike-through": "Frau Beispiel ~~schuldet~~ dem Verband 4711 Euro",
    "code": "Frau Beispiel schuldet dem `Verband` 4711 Euro",
    "a link": "Frau Beispiel [schuldet dem Verband](https://example.test/x) 4711 Euro",
    "a link with a title": "Frau [Beispiel schuldet](https://example.test/x \"Titel\") dem Verband 4711 Euro",
    "a reference link": "Frau Beispiel [schuldet dem Verband][1] 4711 Euro",
    "an escape": "Frau Beispiel schuldet dem Verband 4711 Euro\\!",
    "bold over the whole sentence": "**Frau Beispiel schuldet dem Verband 4711 Euro**",
}


@pytest.mark.parametrize("way", sorted(SHOWN))
def test_an_article_showing_a_blocked_wording_with_markup_is_not_saved(setup, way):
    _hide(setup, SECRET + ".")
    with pytest.raises(KnowledgeError, match="repeats"):
        _save(setup, SHOWN[way])


@pytest.mark.parametrize("way", sorted(SHOWN))
def test_a_report_for_a_package_showing_a_blocked_wording_with_markup_has_an_obstacle(setup, way):
    _hide(setup, SECRET + ".")
    found = foreign_text_obstacles(setup["ctx"], AUTHORITY, f"# Bericht\n\n{SHOWN[way]}\n")
    assert any("repeats" in f for f in found) and SECRET not in " ".join(found)


@pytest.mark.parametrize("stored, written", [("NFC", "NFD"), ("NFD", "NFC")])
def test_a_decomposed_umlaut_does_not_hide_a_blocked_wording(setup, stored, written):
    _hide(setup, unicodedata.normalize(stored, UMLAUT) + ".")
    with pytest.raises(KnowledgeError, match="repeats"):
        _save(setup, unicodedata.normalize(written, UMLAUT) + ".")


def test_a_blocked_wording_stored_with_markup_is_found_in_plain_writing(setup):
    _hide(setup, "Frau Beispiel **schuldet** dem Verband 4711 Euro.")
    with pytest.raises(KnowledgeError, match="repeats"):
        _save(setup, SECRET + ".")


def test_a_blocked_quote_shown_in_bold_in_an_article_is_found(setup):
    words = QUOTE.split()
    _hide(setup, QUOTE, quote=True)
    with pytest.raises(KnowledgeError, match="repeats"):
        _save(setup, " ".join(words[:2] + [f"**{words[2]}**"] + words[3:]))


def test_a_cited_claim_showing_a_blocked_wording_in_bold_stops_approval_and_export(setup):
    s = setup
    k = s["knowledge"]
    cited = k.add_claim("Laut Stellungnahme: " + SHOWN["bold"] + ".", kind="quellenaussage",
                        rendering="sinngemaess", actor="jutta", case="f")
    k.add_quote(cited, sha256=s["statement"].sha256, quote=QUOTE, actor="jutta")
    k.assess(cited, decision="confirmed", note="geprüft", actor="anna", state=2)
    s["articles"].create("w", title="T", actor="jutta")
    s["articles"].save("w", f"# T\n\nEigene Worte [[A{cited}]]. {{: .quellenaussage}}\n", actor="jutta")
    _hide(s, SECRET + ".")
    assert any(p["code"] == "claim_repeats_hidden" for p in s["articles"].problems("w"))
    with pytest.raises((ExportError, KnowledgeError)):
        s["exporter"].export("w", s["ctx"].directory.parent / "aus", purpose=PURPOSE, actor="jutta", case="f")


def test_a_comment_showing_a_blocked_wording_in_bold_is_refused(setup):
    s = setup
    _save(s, "Eigene Worte ohne Bezug.")
    _hide(s, SECRET + ".")
    with pytest.raises(KnowledgeError, match="repeats"):
        s["articles"].comment("w", SHOWN["bold"], actor="jutta")


# -- what stays as it is ------------------------------------------------------------------------------------

@pytest.mark.parametrize("plain", [SECRET + ".", "Eine ganz andere Aussage über den Verband und seine Mitglieder."])
def test_the_same_plain_text_gives_the_same_comparison_as_before(plain):
    assert _norm(plain) == " ".join(plain.split()).casefold()


def test_an_underscore_inside_a_word_is_no_markup():
    assert visible_text("Feld snake_case_name bleibt") == "Feld snake_case_name bleibt"


@pytest.mark.parametrize("invisible", ["­", "​", "﻿"], ids=["soft hyphen", "zero width", "bom"])
def test_an_invisible_character_still_hides_a_blocked_wording(setup, invisible):
    """Not chosen by the owner (17.12.2026): the README names this limit."""
    _hide(setup, SECRET + ".")
    _save(setup, "Frau Beispiel schul" + invisible + "det dem Verband 4711 Euro.")


def test_a_ligature_is_found_as_before_through_case_folding(setup):
    _hide(setup, "Der Verband findet die Regel nicht hilfreich.")
    with pytest.raises(KnowledgeError, match="repeats"):
        _save(setup, "Der Verband \ufb01ndet die Regel nicht hilfreich.")


def test_a_full_width_form_still_hides_a_blocked_wording(setup):
    """Compatibility forms (NFKC) were not chosen (17.12.2026)."""
    _hide(setup, SECRET + ".")
    _save(setup, "Frau Beispiel schuldet dem Verband \uff14\uff17\uff11\uff11 Euro.")


def test_marks_of_procedure_2_refuse_until_a_writer_makes_them_anew(setup):
    s = setup
    _hide(s, SECRET + ".")
    db = sqlite3.connect(s["knowledge"].path, isolation_level=None)
    try:
        db.execute("UPDATE wording_marks_procedure SET procedure = '2:sha256/8:whitespace-casefold:core:16:20:"
                   "unicode-x'")
    finally:
        db.close()
    text = _norm(SHOWN["bold"])
    reader = Articles(KnowledgeStore(s["ctx"], AUTHORITY, read_only=True))
    with pytest.raises(StoreError):
        reader._hidden_texts(record=False).within(text)
    writer = KnowledgeStore(s["ctx"], AUTHORITY)
    with writer._transaction():
        pass
    assert Articles(writer)._hidden_texts(record=False).within(text)
    with sqlite3.connect(s["knowledge"].path) as db:
        assert db.execute("SELECT procedure FROM wording_marks_procedure").fetchone()[0] == MARK_PROCEDURE
    assert MARK_PROCEDURE.startswith("3:")


def test_the_mark_of_a_wording_written_with_markup_is_the_mark_of_its_plain_form(setup):
    from open_intelligence.knowledge.store import wording_mark
    assert wording_mark(SHOWN["bold"]) == wording_mark(SECRET)
    assert wording_mark(unicodedata.normalize("NFD", UMLAUT)) == wording_mark(UMLAUT)


def test_escapes_inside_a_wording_do_not_hide_it(setup):
    _hide(setup, "Die Frist läuft bis zum 31.12.2026 (Stichtag) für alle Institute ab.")
    with pytest.raises(KnowledgeError, match="repeats"):
        _save(setup, "Die Frist läuft bis zum 31\\.12\\.2026 \\(Stichtag\\) für alle Institute ab.")


# -- after the reading: marks with a shown text, link addresses, the two forms of a text ----------------------

@pytest.mark.parametrize("mark", ["[[A{n}|schuldet dem Verband]]", "[[S1|schuldet dem Verband]]"])
def test_a_mark_with_a_shown_text_does_not_hide_a_blocked_wording(setup, mark):
    s = setup
    _hide(s, SECRET + ".")
    found = foreign_text_obstacles(s["ctx"], AUTHORITY,
                                   "# B\n\nFrau Beispiel " + mark.format(n=1) + " 4711 Euro.\n")
    assert any("repeats" in f for f in found)


def test_a_blocked_wording_in_the_address_of_a_link_is_still_found(setup):
    """The address goes out with an export: the written form of the text is compared too."""
    address = "https://example.test/verband/frau-beispiel-schuldet-4711-euro"
    _hide(setup, address)
    with pytest.raises(KnowledgeError, match="repeats"):
        _save(setup, f"Siehe [den Bericht]({address}).")


def test_a_link_counts_by_its_text_also_with_a_space_in_its_address_and_as_written_with_a_bracket():
    assert visible_text("[Frau Beispiel](https://example.test/a b) schuldet") == "Frau Beispiel schuldet"
    written = "[Frau Beispiel](https://example.test/a(b)) schuldet"
    assert visible_text(written) == written


def test_a_text_of_many_unclosed_links_is_read_in_one_pass():
    import time
    start = time.perf_counter()
    visible_text(("[a](x" * 8001)[:40000])
    assert time.perf_counter() - start < 0.02


def test_no_wording_is_found_across_the_two_forms_of_a_text():
    from open_intelligence.knowledge.erasure import repeats
    from open_intelligence.knowledge.store import text_norm, wording_norm
    text = "Ende des Textes [hier](https://example.test/x)"
    both = text_norm(text)
    assert wording_norm(text) in both and "https://example.test/x" in both
    assert not repeats(wording_norm("ende des textes hier ende des textes"), both)
    assert text_norm(SECRET) == wording_norm(SECRET)


def test_a_long_run_of_underscores_takes_no_time():
    import time
    start = time.perf_counter()
    visible_text("a" + "_" * 20000 + "b")
    assert time.perf_counter() - start < 0.2
