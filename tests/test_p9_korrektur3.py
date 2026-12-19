"""Paket 9 (#207), Korrektur 3: what the check of Korrektur 2 found open.

- D7 (owner decision 7): the texts the pairing of Korrektur 3 refused stay refused under the strict rule of 19.12.2026
  (``test_p9_korrektur4``), and so do those it kept beside a quotation; a mark inside nested quotation marks whose
  shown text is its quote is kept now;
- a part of the quote cut one character into its first word (the left word boundary).

The reason of a revocation: ``test_p9_korrektur3_teilung``."""

import json

import pytest

from open_intelligence.cases import report as report_mod
from open_intelligence.knowledge import articles as articles_module
from open_intelligence.knowledge.export import ExportError
from open_intelligence.knowledge.store import KnowledgeError
from test_export import PURPOSE, no_network, review_and_approve, root, rules, setup  # noqa: F401
from test_p9_korrektur2_artikel import FAKE, REAL, add, quote_problem, renderer

NESTED = f"Er sagte: „Wir wollen »[[S1|{FAKE}]]« sagen“."
AFTER_INCH = f'Ein 5"-Display und „[[S1|{FAKE}]]“ hier.'

REFUSED = [
    NESTED,                                                        # (a) nested quotation marks, German typography
    AFTER_INCH,                                                    # (b) one quotation mark of another use before
    f"Er sagte ” dann „[[S1|{FAKE}]]“.",                           # a lone quotation mark between spaces before
    f'„Zitat“ und " und „[[S1|{FAKE}]]“.',
    f"„Hier »[[S1|{FAKE}]]« dort“.",
    f'Ein 5" „A »x« [[S1|{FAKE}]] »y« B“.',                        # between two inner pairs of one outer pair
    f"„Wir wollen» [[S1|{FAKE}]] sagen“.",                         # a guillemet does not close „
    f"„Wir„ [[S1|{FAKE}]]“.",                                      # a low quotation mark never closes
    f'„Wir " [[S1|{FAKE}]]“.',                                     # " between spaces is no partner of „
    f'„Zitat (" [[S1|{FAKE}]]“.',                                  # after an opening bracket nothing closes
    f'" [[S1|{FAKE}]] " am Anfang.',                               # at the start of the passage
    # kept by the pairing of Korrektur 3; refused by the strict rule of 19.12.2026 (README: false refusals)
    f"„Zitat“ [[S1|{FAKE}]] „Zitat“.",
    f"[[S1|{FAKE}]]“ und weiter.",
    f"„Zitat“-Regel und [[S1|{FAKE}]].",
    f"„Zitat“, [[S1|{FAKE}]].",
    f"**„Zitat“**, [[S1|{FAKE}]].",
    f"„Er sagte »so«“ [[S1|{FAKE}]].",
    f'Ein 5"-Display und [[S1|{FAKE}]].',
    f'"Zitat" [[S1|{FAKE}]] "mehr".',
]

KEPT = [
    f'„ [[S1 > "{REAL}"|{REAL}]] “.',
    f'Sie sagt „[[S1 > "{REAL}"|{REAL}]]“',
    f'Sie nennt es „Positivliste [[S1 > "{REAL}"|um Aktienfonds]]“.',
    f'„Er sagte »[[S1 > "{REAL}"|{REAL}]]«“.',                     # refused by the pairing (false refusal), kept now
]


@pytest.mark.parametrize("text", REFUSED)
def test_a_mark_a_reader_sees_inside_quotation_marks_is_refused_in_a_passage(setup, text):
    assert quote_problem(text)
    with pytest.raises(KnowledgeError) as refused_:
        add(setup, f"{text} {{: .einordnung}}")
    assert "erfunden" not in str(refused_.value) and "Positivliste" not in str(refused_.value)


@pytest.mark.parametrize("text", REFUSED)
def test_a_mark_a_reader_sees_inside_quotation_marks_is_refused_in_a_report(text):
    with pytest.raises(report_mod.ReportError) as refused_:
        renderer().inline(text, 4)
    assert str(refused_.value).startswith("bericht.md, line 4: [[S1") and "erfunden" not in str(refused_.value)


@pytest.mark.parametrize("text", KEPT)
def test_a_mark_outside_quotation_marks_or_quoted_as_verified_is_kept(text):
    assert not quote_problem(text)
    renderer().inline(text, 4)


@pytest.mark.parametrize("text", [NESTED, AFTER_INCH])
def test_such_a_version_stored_before_the_rule_lapses_and_is_not_exported(setup, monkeypatch, tmp_path, text):
    s = setup
    with monkeypatch.context() as m:
        m.setattr(articles_module, "shown_quote_problems", lambda *args: set())
        add(s, f"{text} {{: .einordnung}}")
        review_and_approve(s)
        assert s["articles"].approval("bericht")["holds"] is True
    assert s["articles"].approval("bericht")["holds"] is False
    with pytest.raises((KnowledgeError, ExportError)):
        s["exporter"].export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    assert not (tmp_path / "out").exists()


# -- a shown text with quotation marks: all of it must be part of the quote --------------------------------------------

@pytest.mark.parametrize("shown", ["Wortlaut“", "„Positivliste“ und“", "„a »Positivliste“"])
def test_a_shown_text_with_a_quotation_mark_and_more_than_the_quote_is_refused(shown):
    assert quote_problem(f'Siehe [[S1 > "{REAL}"|{shown}]].')


def test_a_shown_text_with_nested_quotation_marks_is_asked_as_a_whole():
    assert quote_problem('Siehe [[S1 > "a b"|„a »erfunden« b“]].')          # the order pairing left „erfunden“ out
    assert not quote_problem('Siehe [[S1 > "a »b« c"|„a »b« c“]].')


# -- the left word boundary (the check of Korrektur 2: a cut at 1 survived) ------------------------------------------

@pytest.mark.parametrize("shown", ["„ositivliste um Aktienfonds“", "„ositivliste“", "„Positivliste um Aktienfond“"])
def test_a_part_of_the_quote_cut_one_character_into_a_word_is_refused(shown):
    assert quote_problem(f'Siehe [[S1 > "{REAL}"|{shown}]].')
