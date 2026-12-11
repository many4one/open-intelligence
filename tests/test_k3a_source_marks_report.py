"""K3a, N-1 (#201), second re-check: the report of an Auswertungspaket shows no quote it did not verify.

The report has one reading of its marks by construction: the renderer resolves every mark token it shows while it
shows it (``cases.report.Renderer._token`` → ``Marks.resolve``), and a quote that is not verbatim in the document
stops the build. So the gap of the article export (checks that read line by line, pages that read per paragraph)
does not exist here. These tests hold that for the two ways the gap was shown with.
"""

import json

import pytest

from test_case_package import REPORT, case, fake_pdf, no_network, package, root, write_report  # noqa: F401 - fixtures

REAL = "in der Praxis ergeben sich"          # in S1, cited by no mark of the base report
FAKE = "frei erfundener Wortlaut"
LINK = "[a [[S1|](https://example.org/q)"
FORMS = {
    "a line break inside the quote": 'Dort heißt es [[S1 > "{first}\n{rest}"]] im Text.',
    "behind a link that takes a [[": "Dort " + LINK + ' [[S1 > "{q}"]] ]] im Text.',
    "a line break before the quote": 'Dort heißt es [[S1 >\n"{q}"]] im Text.',
}


def build(root, tmp_path, name, quote):
    first, _, rest = quote.partition(" ")
    text = FORMS[name].format(q=quote, first=first, rest=rest)
    out = tmp_path / "paket"
    report = write_report(tmp_path, REPORT + f"\n\n## Gegenprobe\n\n{text}\n")
    return package(root, out, "--confirm-report-origin", "--report", report), out


@pytest.mark.parametrize("name", FORMS)
def test_an_invented_quote_stops_the_build_of_the_report_however_it_is_written(root, case, tmp_path, fake_pdf,
                                                                               capsys, name):
    code, out = build(root, tmp_path, name, FAKE)
    assert code != 0 and "quote not found verbatim in S1" in capsys.readouterr().err
    assert not out.exists() and fake_pdf == []


@pytest.mark.parametrize("name", FORMS)
def test_a_real_quote_is_verified_shown_and_recorded_however_it_is_written(root, case, tmp_path, fake_pdf, name):
    code, out = build(root, tmp_path, name, REAL)
    assert code == 0
    assert f"„{REAL}“</a>" in (out / "index.html").read_text()
    [report] = json.loads((out / "freigabe.json").read_text())["reports"]
    assert REAL in [q["text"] for q in report["quotes"]] and len(report["quotes"]) == 4


# -- the title of the report: shown as plain text, so it carries no mark (independent re-check of 338affc) -----------

TITLE_MARKS = {"an invented quote": f'[[S1 > "{FAKE}"]]', "a real quote": f'[[S1 > "{REAL}"]]',
               "a real quote with a shown text": f'[[S1 > "{REAL}"|so der Verband]]', "a document": "[[S1]]",
               "a document with a shown text": "[[T1|Gesetzentwurf]]"}


@pytest.mark.parametrize("name", TITLE_MARKS)
def test_a_mark_in_the_title_of_the_report_stops_the_build(root, case, tmp_path, fake_pdf, capsys, name):
    """Before, the title was shown with the mark as written and never resolved: a quote there was not verified."""
    assert "# Was der Verband wollte\n" in REPORT
    text = REPORT.replace("# Was der Verband wollte\n", f"# Was der Verband wollte {TITLE_MARKS[name]}\n", 1)
    out = tmp_path / "paket"
    code = package(root, out, "--confirm-report-origin", "--report", write_report(tmp_path, text))
    err = capsys.readouterr().err
    assert code != 0 and "bericht.md, line 8: a mark in the title" in err
    assert FAKE not in err and REAL not in err
    assert not out.exists() and fake_pdf == []


def test_a_title_of_the_report_with_brackets_that_are_no_mark_is_built_as_before(root, case, tmp_path, fake_pdf):
    text = REPORT.replace("# Was der Verband wollte\n", "# Was der Verband [2026] wollte und a[0]\n", 1)
    out = tmp_path / "paket"
    assert package(root, out, "--confirm-report-origin", "--report", write_report(tmp_path, text)) == 0
    assert "Was der Verband [2026] wollte und a[0]" in (out / "index.html").read_text()


@pytest.mark.parametrize("title", ['`[[S1 > "{q}"]]`', "[a [[S1|](https://example.org/q) [[S1 > \"{q}\"]] ]]",
                                   "`[[S1]]`"])
def test_a_mark_in_the_title_of_the_report_is_read_as_the_plain_text_it_is_shown_as(root, case, tmp_path, fake_pdf,
                                                                                    capsys, title):
    """A title is never read by tokens, so a code span or a link around a mark does not hide it there."""
    text = REPORT.replace("# Was der Verband wollte\n", "# Was der Verband wollte " + title.replace("{q}", FAKE) + "\n", 1)
    out = tmp_path / "paket"
    code = package(root, out, "--confirm-report-origin", "--report", write_report(tmp_path, text))
    err = capsys.readouterr().err
    assert code != 0 and "bericht.md, line 8: a mark in the title" in err and FAKE not in err
    assert not out.exists() and fake_pdf == []
