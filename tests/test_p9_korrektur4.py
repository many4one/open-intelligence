"""Paket 9 (#207), Korrektur 4: the strict quote rule the owner decided on 19.12.2026 (D7, it replaces the pairing of
quotation marks of Korrekturen 2 and 3).

When a passage (or a part of a case report, ``Renderer.inline``) holds a double quotation mark anywhere, every source
mark with a shown text of its own may only show a part of the quote of the same mark; a mark with a shown text and no
quote is refused there. A shown text that holds a quotation mark itself is held to the same. Without any double
quotation mark nothing changes. Where the quotation marks stand and how they pair is not read.

- the forms the check of Korrektur 3 let through (VK3), refused in a passage, in a report and as a version stored
  before the rule;
- each condition of ``cases.report.shown_quote_problems``, ``quotation_marks_seen``, ``_within`` and ``_plain``;
- the named limits (README): text outside the marks, single quotation marks, a table cell on its own;
- messages name the place, never the wording, also in German."""

import pytest

from open_intelligence.cases import report as report_mod
from open_intelligence.knowledge import articles as articles_module
from open_intelligence.knowledge.export import ExportError
from open_intelligence.knowledge.store import KnowledgeError
from open_intelligence.redaktion.messages import german
from test_export import PURPOSE, no_network, review_and_approve, root, rules, setup  # noqa: F401
from test_p9_korrektur2_artikel import FAKE, REAL, add, quote_problem, renderer

# what the check of Korrektur 3 found let through (p9vk3-probes), each with a mark whose shown text has no quote
BYPASSES = [
    f'Er schrieb: „Das 5"-Display ist [[S1|{FAKE}]]“.',
    f'Er schrieb: "Das 5"-Display ist [[S1|{FAKE}]]".',
    f"Er schrieb: „Zitat”, [[S1|{FAKE}]]“.",
    f'Er schrieb: „Er nannte es Regel" [[S1|{FAKE}]]“.',
    f'„Das 24"-Modell und der [[S1|{FAKE}]]“ hier.',
    f"„Er sagte:“ [[S1|{FAKE}]]“.",
    f'„Das 5"\u2011Display [[S1|{FAKE}]]“.',
    f'„Das 5",[[S1|{FAKE}]]“.',
    f'„Positivliste" frei erfunden "[[S1 > "{REAL}"|{FAKE}]]“.',
]

# shown texts that paired as two partial quotes in Korrektur 3
SHOWN_BYPASSES = [
    f'Siehe [[S1 > "{REAL}"|„Positivliste" erfunden "Aktienfonds“]].',
    f'Siehe [[S1 > "{REAL}"|„Positivliste” frei erfunden “Aktienfonds“]].',
]


def refused_in_passage(s, text):
    with pytest.raises(KnowledgeError) as refused_:
        add(s, f"{text} {{: .einordnung}}")
    message = str(refused_.value)
    assert "erfunden" not in message and "Positivliste" not in message and "Display" not in message
    assert "[[S1" in message
    return message


@pytest.mark.parametrize("text", BYPASSES + SHOWN_BYPASSES)
def test_what_the_pairing_let_through_is_refused_in_a_passage(setup, text):
    assert quote_problem(text)
    refused_in_passage(setup, text)


@pytest.mark.parametrize("text", BYPASSES + SHOWN_BYPASSES)
def test_what_the_pairing_let_through_is_refused_in_a_report(text):
    with pytest.raises(report_mod.ReportError) as refused_:
        renderer().inline(text, 4)
    assert str(refused_.value).startswith("bericht.md, line 4: [[S1") and "erfunden" not in str(refused_.value)


@pytest.mark.parametrize("text", BYPASSES[:4] + SHOWN_BYPASSES[:1])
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


# -- the trigger: a double quotation mark anywhere ---------------------------------------------------------------------

@pytest.mark.parametrize("text", [
    f'" [[S1|{FAKE}]]',                                         # at the start
    f"[[S1|{FAKE}]] und weiter „",                               # at the end, after the mark
    f"Ein [Link „x“](https://example.org/q) und [[S1|{FAKE}]]",  # in the label of a link
    f'Ein [Link](https://example.org/q"x) und [[S1|{FAKE}]]',    # in the target of a link
    f"Ein `„x“` und [[S1|{FAKE}]]",                             # in a code span
    f"[[A1|„so“]] und [[S1|{FAKE}]]",                           # in the shown text of a claim mark
    f'[[S1 > "{REAL}"|„Positivliste“]] und [[S1|{FAKE}]]',       # in the shown text of another mark
    f"[[S1|{FAKE}“]]",                                          # in its own shown text
    f'[[S1 > "Die „Positivliste“"]] und [[S1|{FAKE}]]',          # in a quote the page shows (round 2)
])
def test_a_quotation_mark_anywhere_holds_every_mark_with_a_shown_text_to_its_quote(text):
    assert quote_problem(text)
    assert report_mod.quotation_marks_seen(text)


@pytest.mark.parametrize("text", [
    f"[[S1|{FAKE}]] ohne Anführungszeichen.",
    f'[[S1 > "{REAL}"]] und [[S1|{FAKE}]].',                    # the quote of a mark (before |) is not shown so
    f'[[S1 > "{REAL}"|so der Verband]].',
    f"‚Zitat‘ und ‹so› und 'so' [[S1|{FAKE}]].",                # single quotation marks are not read (README)
    f"″ 〃 ʺ [[S1|{FAKE}]].",                                     # look-alike signs are not read (README)
])
def test_without_a_double_quotation_mark_nothing_changes(text):
    assert not quote_problem(text)
    assert not report_mod.quotation_marks_seen(text)
    renderer().inline(text, 4)


def test_the_quote_inside_a_mark_is_not_read_as_a_quotation_mark_but_a_link_after_it_is():
    """``quotation_marks_seen`` reads the parts between the tokens, the shown text of a mark, links and code spans,
    and the text after the last token, each on its own."""
    assert not report_mod.quotation_marks_seen('[[S1 > "q"]] a [[S1 > "q"|b]] c')
    assert report_mod.quotation_marks_seen('[[S1 > "q"]] a "')                     # after the last token
    assert report_mod.quotation_marks_seen('" [[S1 > "q"]]')                       # before the first token
    assert report_mod.quotation_marks_seen('[[S1 > "q"]] " [[S1]]')                # between two tokens
    assert report_mod.quotation_marks_seen('[[S1]] [a"](https://e.org/x)')         # in a link
    assert not report_mod.quotation_marks_seen('[[S1]] [a](https://e.org/x)')


@pytest.mark.parametrize("text", [
    f'„[[S1 > "{REAL}"|{REAL}]]“',
    f'„[[S1 > "{REAL}"|Positivliste]] und [[S1 > "{REAL}"|um Aktienfonds]]“',
    f'„Er sagte »[[S1 > "{REAL}"|{REAL}]]«“',                    # nested: a false refusal of Korrektur 3, kept now
    f'„[[S1 > "{REAL}"|**Positivliste**]]“',                    # emphasis and the like are left out
    f'„[[S1 > "{REAL}"|„Positivliste“]]“',                      # quotation marks in the shown text are left out
    f'„[[S1 > "{REAL}"|  Positivliste   um  Aktienfonds ]]“',   # white space joined
    f"„Zitat [[S1]] und mehr“",                                  # no shown text: not asked
    f"„Zitat [[S1| ]] und mehr“",                                # only white space: no shown text
    "„Zitat“ und `ab|cd` und [a|bc](https://example.org/q)",      # a code span or link with | is no mark
    f'„[[S1 > "Die „Positivliste“ um Aktienfonds"|Positivliste um Aktienfonds]]“',   # quotation marks in the quote
])
def test_a_shown_text_that_is_part_of_its_quote_is_kept(text):
    assert not quote_problem(text)


@pytest.mark.parametrize("text", [
    f"„Zitat“ [[S1|{FAKE}]]",                                    # a document mark: no quote
    "„Zitat“ [[S1|Stellungnahme]]",
    f'„Zitat“ [[S1 > "{REAL}"|so der Verband]]',                 # more than the quote
    f'„Zitat“ [[S1 > "{REAL}"|Positivliste um Aktien]]',          # cut inside a word
    f'„Zitat“ [[S1 > "{REAL}"|ositivliste]]',
    f'„Zitat“ [[S1 > "{REAL}"|„“]]',                              # nothing but quotation marks
    f'„Zitat“ [[S1 > "{REAL}"|**]]',
])
def test_a_shown_text_that_is_not_part_of_its_quote_is_refused(text):
    assert quote_problem(text)


def test_a_vorschrift_with_a_shown_text_is_refused_in_a_report_with_quotation_marks():
    marks = report_mod.Marks({}, [{"key": "S1", "sha256": "0" * 64, "text": f"Die {REAL}.", "label": "S"}])
    item = report_mod.Report(source="bericht.md", title="T", name="t", meta={}, blocks=[], raw=b"")
    r = report_mod.Renderer(item, marks, "web")
    with pytest.raises(report_mod.ReportError) as refused_:
        r.inline("„Zitat“ und [[MinStG § 87|so das Gesetz]].", 2)
    assert str(refused_.value).startswith("bericht.md, line 2: [[MinStG § 87]]: ")
    assert "so das Gesetz" not in str(refused_.value)


def test_plain_leaves_out_emphasis_quotation_marks_and_joins_white_space():
    assert report_mod._plain(" „**a**  _b_ ~c~“ \u00ab d \u00bb ") == "a b c d"
    assert report_mod._plain('"x"') == "x" and report_mod._plain("\uff02x\U0001f677") == "x"


def test_within_compares_both_sides_plain_from_word_boundary_to_word_boundary():
    assert report_mod._within('S1 > "Die „Positivliste“ um"', "Positivliste um")
    assert report_mod._within('S1 > "a_b c"', "a_b")
    assert not report_mod._within("S1", "S1")                     # no quote: nothing is part of it
    assert not report_mod._within('S1 > "Positivliste"', "Positivlist")
    assert not report_mod._within('S1 > "Positivliste"', "ositivliste")


# -- named limits (README) ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("text", [
    f'„{FAKE} [[S1 > "{REAL}"|Positivliste]]“',                  # text outside the marks is not read
    f'„{FAKE} [[S1 > "{REAL}"]]“',                               # nor beside a mark without a shown text
    f'„Positivliste" frei erfunden "[[S1 > "{REAL}"|Aktienfonds]]“',
])
def test_text_outside_the_marks_is_not_read(text):
    assert not quote_problem(text)


def test_a_table_cell_is_read_on_its_own(setup):
    """The pages show each cell on its own; a quotation mark in one cell does not hold a mark in another."""
    s = setup
    add(s, f"| A | B |\n|---|---|\n| „Zitat“ | [[S1|{FAKE}]] |")
    refused_in_passage(s, f"| A | B |\n|---|---|\n| „Zitat“ [[S1|{FAKE}]] | x |")


# -- messages ----------------------------------------------------------------------------------------------------------

def test_the_message_names_the_place_never_the_wording_also_in_german(setup):
    message = refused_in_passage(setup, f'„Zitat“ [[S1 > "{REAL}"|{FAKE}]]')
    assert f"[[S1 > …]]: {report_mod.SHOWN_QUOTE}" in message
    found = [f for f in articles_module.malformed_marks(f'„Zitat“ [[S1 > "{REAL}"|{FAKE}]]')]
    assert found == [f"[[S1 > …]]: {report_mod.SHOWN_QUOTE}"]
    assert german(found[0]) == ("[[S1 > …]]: Die Passage enthält Anführungszeichen, und der angezeigte Text dieser "
                                "Marke ist nicht Teil ihres geprüften Zitats")
    assert articles_module.malformed_marks(f"„Zitat“ [[S1|{FAKE}]]") == [f"[[S1]]: {report_mod.SHOWN_QUOTE}"]


def test_only_marks_are_asked_not_a_code_span_or_a_link_with_a_bar():
    text = "„Zitat“ und `ab|cd` und [a|bc](https://example.org/q) [[S1|x]]"
    assert report_mod.shown_quote_problems(text) == {text.index("[[S1")}
    renderer().inline("„Zitat“ und `ab|cd` und [a|bc](https://example.org/q).", 4)
