"""A hidden sentence is recognized without the punctuation at its ends (#207, Paket 2b; audit finding r3-wege-1).

Before, the comparison asked whether the whole stored wording occurs, with its last full stop. A blocked claim
stored as a sentence therefore passed as soon as an article continued it with a comma, put it in quotation marks
or wrote it as a list item; the deletion erased it only where the full stop followed. Now a wording of at least 20
characters is also repeated where its core stands: the wording without quotation marks and sentence punctuation at
its two ends. The length is still measured on the whole wording, and the whole wording is compared as before.
"""

from __future__ import annotations

import pytest

from open_intelligence.knowledge.articles import foreign_text_obstacles
from open_intelligence.knowledge.erasure import repeats, wording_core
from open_intelligence.knowledge.export import ExportError
from open_intelligence.knowledge.store import KnowledgeError

from test_export import AUTHORITY, PURPOSE, QUOTE, no_network, root, rules, setup  # noqa: F401 (fixtures)

SECRET = "Frau Beispiel schuldet dem Verband 4711 Euro"
LABEL = " {: .meinung}"
WAYS = {
    "the same sentence": SECRET + ".",
    "continued with a comma": SECRET + ", sagt er.",
    "in quotation marks": "Er sagt: „" + SECRET + "“.",
    "a list item without a full stop": "- " + SECRET,
    "continued with a semicolon": SECRET + "; so steht es dort.",
    "in French quotation marks": "»" + SECRET + "«",
    "a heading": "## " + SECRET,
}


def _hide(s, wording, *, delete=False, quote=False):
    k = s["knowledge"]
    if quote:
        claim = k.add_claim("Eine Aussage zur Forderung des Verbands.", kind="quellenaussage",
                            rendering="sinngemaess", actor="jutta")
        number = k.add_quote(claim, sha256=s["statement"].sha256, quote=wording, actor="jutta")["evidence"]
        k.block("evidence", number, reason="privacy", actor="jutta", delete=delete)
        return number
    number = k.add_claim(wording, kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    k.block("claim", number, reason="privacy", actor="jutta", delete=delete)
    return number


def _save(s, body):
    s["articles"].create("w", title="T", actor="jutta")
    s["articles"].save("w", f"# T\n\n{body}{LABEL}\n", actor="jutta")


@pytest.mark.parametrize("way", sorted(WAYS))
def test_an_article_repeating_a_blocked_sentence_is_not_saved_however_it_is_punctuated(setup, way):
    _hide(setup, SECRET + ".")
    with pytest.raises(KnowledgeError, match="repeats"):
        _save(setup, WAYS[way])


@pytest.mark.parametrize("way", sorted(WAYS))
def test_a_report_for_a_package_repeating_a_blocked_sentence_has_an_obstacle(setup, way):
    _hide(setup, SECRET + ".")
    found = foreign_text_obstacles(setup["ctx"], AUTHORITY, f"# Bericht\n\n{WAYS[way]}\n")
    assert any("hidden claim" in reason for reason in found)


def test_a_blocked_sentence_that_begins_with_a_quotation_mark_is_found_without_it(setup):
    """The mark of a wording is made of its core: a wording stored with an opening quotation mark is a candidate
    for a text that leaves the mark out."""
    _hide(setup, "„" + SECRET + ".“")
    with pytest.raises(KnowledgeError, match="repeats"):
        _save(setup, "Sie sagte, " + SECRET + ", sei offen")


def test_a_blocked_quote_is_found_without_its_punctuation(setup):
    _hide(setup, QUOTE + ".", quote=True)
    with pytest.raises(KnowledgeError, match="repeats"):
        _save(setup, QUOTE + ", heißt es.")


def test_a_wording_of_exactly_twenty_characters_stays_protected_with_its_full_stop_and_without(setup):
    """The length is measured on the whole wording: one of 20 characters with its full stop (19 without) is
    protected as before, and also continued with a comma."""
    wording = "Er zahlte 9000 Euro."
    assert len(wording) == 20
    _hide(setup, wording)
    setup["articles"].create("w", title="T", actor="jutta")
    for body in (wording, "Er zahlte 9000 Euro, sagt sie."):
        with pytest.raises(KnowledgeError, match="repeats"):
            setup["articles"].save("w", f"# T\n\n{body}{LABEL}\n", actor="jutta")


def test_a_wording_shorter_than_twenty_characters_counts_neither_whole_nor_as_core(setup):
    _hide(setup, "Er zahlte 900 Euro.")         # 19 characters
    _save(setup, "Er zahlte 900 Euro, sagt sie.")


@pytest.mark.parametrize("way", ["the same sentence", "continued with a comma", "in quotation marks",
                                 "a list item without a full stop"])
def test_the_deletion_erases_the_sentence_however_it_is_punctuated(setup, way):
    s = setup
    number = s["knowledge"].add_claim(SECRET + ".", kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    _save(s, WAYS[way])
    s["knowledge"].block("claim", number, reason="privacy", actor="jutta", delete=True)
    body = s["articles"].version("w")["body"]
    assert SECRET.casefold() not in " ".join(body.split()).casefold()
    assert "[gelöscht]" in body


def test_the_deletion_of_a_quote_erases_it_continued_with_a_comma(setup):
    s = setup
    claim = s["knowledge"].add_claim("Eine Aussage zur Forderung des Verbands.", kind="quellenaussage",
                                     rendering="sinngemaess", actor="jutta")
    number = s["knowledge"].add_quote(claim, sha256=s["statement"].sha256, quote=QUOTE + ".",
                                      actor="jutta")["evidence"]
    _save(s, QUOTE + ", heißt es.")
    s["knowledge"].block("evidence", number, reason="privacy", actor="jutta", delete=True)
    assert QUOTE.casefold() not in " ".join(s["articles"].version("w")["body"].split()).casefold()


def test_only_quotation_marks_and_sentence_punctuation_are_taken_off_the_ends():
    assert wording_core("„Er sagt: das gilt.“") == "Er sagt: das gilt"
    assert wording_core("Die Quote beträgt 5 %") == "Die Quote beträgt 5 %"
    assert wording_core("§ 5 gilt nach Absatz 2 und § 6") == "§ 5 gilt nach Absatz 2 und § 6"
    assert wording_core("(Klammer) bleibt (stehen)") == "(Klammer) bleibt (stehen)"
    assert wording_core("Nichts, innen; wird: entfernt!") == "Nichts, innen; wird: entfernt"


def test_the_whole_wording_is_compared_as_before_and_its_core_only_from_sixteen_characters():
    assert repeats("ein satz der zwanzig zeichen hat.", "davor ein satz der zwanzig zeichen hat. danach")
    assert repeats("ein satz der zwanzig zeichen hat.", "davor ein satz der zwanzig zeichen hat, danach")
    assert not repeats("kurz, nur neunzehn.", "kurz, nur neunzehn. und mehr")         # 19: never
    assert repeats("„“.....kurzer kern.....„“", "„“.....kurzer kern.....„“")          # whole wording: as before
    assert not repeats("„“.....kurzer kern.....„“", "ein kurzer kern, sonst nichts")  # core of 11: not alone


def test_a_cited_claim_repeating_a_blocked_sentence_without_its_full_stop_stops_approval_and_export(setup):
    """Paket 2a with the rule of 2b: the cited claim's own text continues the blocked sentence with a comma."""
    s = setup
    k = s["knowledge"]
    cited = k.add_claim("Laut Stellungnahme gilt: " + SECRET + ", sagt er.", kind="quellenaussage",
                        rendering="sinngemaess", actor="jutta", case="f")
    k.add_quote(cited, sha256=s["statement"].sha256, quote=QUOTE, actor="jutta")
    k.assess(cited, decision="confirmed", note="geprüft", actor="anna", state=2)
    s["articles"].create("w", title="T", actor="jutta")
    s["articles"].save("w", f"# T\n\nEigene Worte zur Forderung [[A{cited}]]. {{: .quellenaussage}}\n",
                       actor="jutta")
    _hide(s, SECRET + ".")
    assert any(p["code"] == "claim_repeats_hidden" for p in s["articles"].problems("w"))
    with pytest.raises((ExportError, KnowledgeError)):
        s["exporter"].export("w", s["ctx"].directory.parent / "aus", purpose=PURPOSE, actor="jutta", case="f")


def test_marks_of_the_earlier_procedure_refuse_until_a_writer_makes_them_anew(setup):
    """A store whose marks were made by procedure 1 (the whole wording, 20 characters) answers no question about
    hidden wording while it is only read, and finds the core once it was opened for writing."""
    import sqlite3
    from open_intelligence.data.original_store import StoreError
    from open_intelligence.knowledge.articles import Articles, _norm
    from open_intelligence.knowledge.store import KnowledgeStore
    s = setup
    _hide(s, SECRET + ".")
    path = s["knowledge"].path
    db = sqlite3.connect(path, isolation_level=None)
    try:
        db.execute("UPDATE wording_marks_procedure SET procedure = '1:sha256/8:whitespace-casefold:20:unicode-x'")
    finally:
        db.close()
    text = _norm(SECRET + ", sagt er.")
    reader = Articles(KnowledgeStore(s["ctx"], AUTHORITY, read_only=True))
    with pytest.raises(StoreError):
        reader._hidden_texts(record=False).within(text)
    writer = KnowledgeStore(s["ctx"], AUTHORITY)
    with writer._transaction():
        pass
    assert Articles(writer)._hidden_texts(record=False).within(text)
