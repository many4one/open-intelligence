"""Paket 9 (#207), Korrektur 4, round 2: the quotation marks the page draws itself.

A source mark with a quote and no shown text (``[[S1 > "…"]]``) is shown as „…“ (``export``, ``report.Marks.resolve``).
When that quote itself holds a double quotation mark, the page shows it, and it may pair with the next one: the
verifier's probe ``[[S1 > "sagte „"]] [[S1|x]] [[S1 > "“ hieß"]]`` shows x between quotation marks. Such a mark counts
as a double quotation mark of the passage (strict rule of 19.12.2026): every mark with a shown text of its own beside
it must then show a part of its quote.

The two marks the page draws around every quote are not counted. Counting them would refuse ordinary reports that
stand on ``main`` (``test_case_package.REPORT``: ``[[S1 > "…"]], und der [[T1|Gesetzentwurf]]``), which an existing
test may not lose without the owner's approval; the invented text there stands outside the drawn marks, as text
outside the marks does (README, named limit; owner question)."""

import pytest

from open_intelligence.cases import report as report_mod
from open_intelligence.knowledge import articles as articles_module
from open_intelligence.knowledge.export import ExportError
from open_intelligence.knowledge.store import KnowledgeError
from test_export import PURPOSE, no_network, review_and_approve, root, rules, setup  # noqa: F401
from test_p9_korrektur2_artikel import FAKE, REAL, add, quote_problem, renderer
from test_p9_korrektur4 import refused_in_passage

DRAWN = [
    f'[[S1 > "sagte „"]] [[S1|{FAKE}]] [[S1 > "“ hieß"]]',        # the verifier's probe (sq.py)
    f'[[S1 > "sagte „"| ]] [[S1|{FAKE}]]',                       # shown text only white space: the quote is shown
    f'[[S1 > „Die „Positivliste“ um“]] und [[S1|{FAKE}]]',        # the typographic forms of the quote
    f'[[S1 > "Die „Positivliste“ um"]] laut [[S1|Stellungnahme]]',  # a false refusal, as „q“ [[S1|Stellungnahme]]
    f'[[S1|{FAKE}]] und [[S1 > "“ hieß"]]',                      # after the mark
    f'[[S1 > "Das 5\" Display"]] und [[S1|{FAKE}]]',               # an ASCII mark inside the quote
]


@pytest.mark.parametrize("text", DRAWN)
def test_a_shown_quote_with_a_quotation_mark_holds_every_mark_with_a_shown_text_in_a_passage(setup, text):
    assert report_mod.quotation_marks_seen(text) and quote_problem(text)
    message = refused_in_passage(setup, text)
    assert FAKE not in message and "sagte" not in message and "hieß" not in message


@pytest.mark.parametrize("text", DRAWN)
def test_a_shown_quote_with_a_quotation_mark_holds_every_mark_with_a_shown_text_in_a_report(text):
    with pytest.raises(report_mod.ReportError) as refused_:
        renderer().inline(text, 7)
    assert str(refused_.value).startswith("bericht.md, line 7: [[S1") and FAKE not in str(refused_.value)
    assert "sagte" not in str(refused_.value) and "Positivliste" not in str(refused_.value)


def test_a_mark_with_white_space_around_its_spec_is_read_as_the_page_reads_it():
    """A report strips the spec of a mark before it resolves it (``Marks.resolve``); so does the count."""
    text = f'[[ S1 > "sagte „" ]] [[S1|{FAKE}]]'
    assert report_mod.quotation_marks_seen(text)
    with pytest.raises(report_mod.ReportError):
        renderer().inline(text, 2)


def test_the_verifiers_bracketed_form_is_refused():
    """Quotes that end in „ or begin with “ put an invented text between drawn quotation marks (sq.py)."""
    marks = report_mod.Marks({}, [{"key": "S1", "sha256": "0" * 64, "text": "Er sagte „ja“ hieß es.",
                                   "label": "Stellungnahme"}])
    item = report_mod.Report(source="bericht.md", title="T", name="t", meta={}, blocks=[], raw=b"")
    text = f'[[S1 > "sagte „"]] [[S1|{FAKE}]] [[S1 > "“ hieß"]]'
    with pytest.raises(report_mod.ReportError):
        report_mod.Renderer(item, marks, "web").inline(text, 1)
    assert quote_problem(text)


@pytest.fixture
def quoting(monkeypatch):
    """The statement S1 of ``test_export.setup`` with a quotation in it (asked before ``setup``)."""
    import test_export
    monkeypatch.setattr(test_export, "STATEMENT", test_export.STATEMENT + " Er sagte „ja“ hieß es.")


@pytest.mark.parametrize("text", [DRAWN[0], DRAWN[1], f'[[S1 > „sagte „“]] und [[S1|{FAKE}]]'])
def test_such_a_version_stored_before_lapses_and_is_not_exported(quoting, setup, monkeypatch, tmp_path, text):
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


@pytest.mark.parametrize("text", [
    f'Er: [[S1 > "{REAL}"]] und [[S1|{FAKE}]]',                  # the drawn marks are not counted (named limit)
    f'[[S1 > "{REAL}"]] laut [[S1|Stellungnahme]]',               # so an ordinary report keeps working
    f'[[S1 > "{REAL}"| ]] und [[S1|{FAKE}]]',
    f'Er: [[S1 > "sagte „"]] und [[S1]].',                        # no shown text beside it: nothing asked
    f'[[S1 > "{REAL}"]] und [[S1 > "{REAL}"|Positivliste]].',    # a shown text that is part of its quote
    f'[[S1 > "{REAL}"|{REAL}]] und [[S1|Stellungnahme]].',       # a shown text replaces the drawn quote
    f"[[S1]] und [[S1|{FAKE}]].",                                # a document mark draws no quotation mark
    f'[[S1 > "Die „Positivliste“ um"|Positivliste]] und [[S1|{FAKE}]]',  # its shown text replaces the quote
    f"[[S1 > kein Zitat]] [[S1|{FAKE}]]",                         # no quote in the form of a quote: none drawn
])
def test_without_a_quotation_mark_on_the_page_beyond_the_drawn_ones_nothing_changes(text):
    assert not quote_problem(text)


def test_a_drawn_quote_beside_a_document_mark_with_a_shown_text_still_renders(setup):
    add(setup, f'Er: [[S1 > "{REAL}"]] und der [[S1|Gesetzentwurf]]. {{: .einordnung}}')
    renderer().inline(f'Er: [[S1 > "{REAL}"]] und der [[S1|Gesetzentwurf]].', 3)
