"""K3a, N-1 (#201), counter-check: the shared reading of marks (``cases.report.token_kind``) in a complete case report.

A real Auswertungspaket with a report is built (``cases package --report``), and the paragraph of every variant is
compared, as it stands on the start page (web version) and on the page that is printed as the PDF, with what it must
be. Normal links and valid marks are shown as before the correction; text that only looks like a mark stays text; an
unclosed mark before a link is a link (it was a mark of its first word before); what the reader cannot resolve stops
the build with the line, and nothing is written.
"""

import json
import re

import pytest

from test_case_package import REPORT, case, fake_pdf, no_network, package, root, write_report  # noqa: F401 - fixtures

S1_PRINT = "https://www.lobbyregister.bundestag.de/sg1.pdf"
T1_PRINT = "https://dserver.bundestag.de/btd/21/1.pdf"

# (paragraph of the report, as shown on the web page, as printed; ``ANCHOR`` stands for an anchor on the excerpt page)
SHOWN = {
    "normal links": (
        "Siehe [Link](https://example.org/x), [Quellen](quellen.html) und [**fett** verlinkt](https://example.org/y).",
        'Siehe <a href="https://example.org/x">Link</a>, <a href="quellen.html">Quellen</a> und '
        '<a href="https://example.org/y"><strong>fett</strong> verlinkt</a>.',
        'Siehe <a href="https://example.org/x">Link</a>, Quellen und '
        '<a href="https://example.org/y"><strong>fett</strong> verlinkt</a>.'),
    "valid marks": (
        'Erst [[S1]], dann [[S1|Stellungnahme]], [[T1|Gesetzentwurf]] und [[S1 > "Wir schlagen vor"]].',
        'Erst <a href="text-S1.html">S1</a>, dann <a href="text-S1.html">Stellungnahme</a>, '
        '<a href="text-T1.html">Gesetzentwurf</a> und <a href="text-S1.html#ANCHOR">„Wir schlagen vor“</a>.',
        f'Erst <a href="{S1_PRINT}">S1</a>, dann <a href="{S1_PRINT}">Stellungnahme</a>, '
        f'<a href="{T1_PRINT}">Gesetzentwurf</a> und <a href="{S1_PRINT}">„Wir schlagen vor“</a>.'),
    "marks in code": (
        "Schreibweise `[[S1]]` und `[[S1|Text]]` im Code.",
        "Schreibweise <code>[[S1]]</code> und <code>[[S1|Text]]</code> im Code.",
        "Schreibweise <code>[[S1]]</code> und <code>[[S1|Text]]</code> im Code."),
    "an open pair of brackets": (
        "Ein Text mit [[ offener Klammer ohne Ende.",
        "Ein Text mit [[ offener Klammer ohne Ende.", "Ein Text mit [[ offener Klammer ohne Ende."),
    "single brackets": (
        "Liste [S1] und [1] sowie [ [S1] ] und a[0].",
        "Liste [S1] und [1] sowie [ [S1] ] und a[0].", "Liste [S1] und [1] sowie [ [S1] ] und a[0]."),
    "a link whose label begins with a bracket": (
        "Siehe [[Anlage] Bericht](https://example.org/a) dazu.",
        "Siehe [[Anlage] Bericht](https://example.org/a) dazu.",
        "Siehe [[Anlage] Bericht](https://example.org/a) dazu."),
    "an open mark before a link": (
        "Vor [[S1 | Text [Quelle](https://example.org/q) danach.",
        'Vor <a href="https://example.org/q">[S1 | Text [Quelle</a> danach.',
        'Vor <a href="https://example.org/q">[S1 | Text [Quelle</a> danach.'),
    "a mark with a link in its text": (
        "Mit [[S1|Text [Quelle](https://example.org/q)]] danach.",
        'Mit <a href="text-S1.html">Text [Quelle](https://example.org/q)</a> danach.',
        f'Mit <a href="{S1_PRINT}">Text [Quelle](https://example.org/q)</a> danach.'),
}
# The marks the base report has; every variant adds its own.
BASE_MARKS = 5
ADDED_MARKS = {"valid marks": 4, "a mark with a link in its text": 1}


def section(page: str) -> str:
    found = re.search(r'<h2 id="gegenprobe">Gegenprobe</h2><p>(.*?)</p>', page, re.S)
    return re.sub(r"#c\d+", "#ANCHOR", found.group(1)) if found else ""


def build(root, tmp_path, text):
    out = tmp_path / "paket"
    report = write_report(tmp_path, REPORT + f"\n\n## Gegenprobe\n\n{text}\n")
    return package(root, out, "--confirm-report-origin", "--report", report), out


@pytest.mark.parametrize("name", SHOWN)
def test_the_report_shows_links_marks_and_mark_like_text_as_they_must_be(root, case, tmp_path, fake_pdf, name):
    text, web, printed = SHOWN[name]
    code, out = build(root, tmp_path, text)
    assert code == 0
    assert section((out / "index.html").read_text()) == web
    assert section((out / "auswertung-druck.html").read_text()) == printed
    [pdf_page] = fake_pdf                                  # the page the PDF is printed from
    assert section(pdf_page) == printed
    [report] = json.loads((out / "freigabe.json").read_text())["reports"]
    assert report["marks"] == BASE_MARKS + ADDED_MARKS.get(name, 0) and len(report["quotes"]) == 3


@pytest.mark.parametrize("text, message", [
    ("Fußnote [[1]](https://example.org/fn) im Text.", "bericht.md, line 27: unknown mark [[1]]"),
    ("| Fundstelle | Ziel |\n|---|---|\n| [[1]](https://example.org/fn) | x |", "bericht.md, line 29: unknown mark [[1]]"),
    ("Hier [[A1]] und [[G:0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d]].", "cites claims or shares of the knowledge layer"),
    ("Schreibweise `[[A1|Text]]` im Code.", "cites claims or shares of the knowledge layer"),
])
def test_what_the_report_cannot_resolve_stops_the_build_with_the_line(root, case, tmp_path, fake_pdf, capsys,
                                                                     text, message):
    code, out = build(root, tmp_path, text)
    assert code != 0 and message in capsys.readouterr().err
    assert not out.exists() and fake_pdf == []
