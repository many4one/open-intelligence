"""K3a, N-1 (#201), after the independent re-check of the counter-checks (finding W1 and its test gaps).

W1: since the correction of N-1 every ``[`` before the ``|`` of a mark made the mark malformed, also in the quote
of a source mark (``[[S1 > "Positivliste [um] Aktienfonds"]]``). A quote is verbatim and has no substitute, so a
passage of an original with a square bracket (an insertion, an omission, a footnote sign) could not be cited at
all; before N-1 it could. Malformed is only what the readers would read differently: a mark that begins with a
third bracket (``[[[A1]]``, ``[[ [A1]]``) and ``[[`` anywhere inside a mark. A single ``[`` after the first
character of a source mark is text of that mark. (When this was written the checks still read source marks line
by line and the pages per paragraph, so the two did not read them with one reader; that was the next finding and
is corrected and tested in ``test_k3a_source_marks.py``: since then both ask ``marks.source_mark``.)

The gaps: an open ``[[`` before a later token, marks in a table checked in each cell as the page shows it, and the
last guard of a released page for shares (that one in ``test_k3a_share_marks.py``).
"""

import json
import re

import pytest

from open_intelligence.cases.store import FoundBy
from open_intelligence.knowledge import articles as articles_module
from open_intelligence.knowledge.export import Exporter
from open_intelligence.knowledge.store import KnowledgeError
from test_export import AUTHORITY, PURPOSE, review_and_approve, rules, root, setup, store_original  # noqa: F401

BRACKETS = ("Der Verband schreibt: Die Positivliste [um] Aktienfonds ist zu erweitern [vgl. Anlage 2 und die "
            "Fußnote [3 dazu.")
QUOTES = ["Positivliste [um] Aktienfonds", "erweitern [vgl. Anlage 2", "Fußnote [3 dazu", "[um] Aktienfonds"]


@pytest.fixture
def bracketed(setup):  # noqa: F811
    """The article of ``setup`` and a second statement (S2) whose text holds square brackets."""
    s = setup
    paper = store_original(s["ctx"], BRACKETS, "klammern.txt")
    s["cases"].add("f", paper.sha256, role="source", label="Verband: Papier mit Klammern", authority=AUTHORITY,
                   actor="jutta", found_by=FoundBy.of("manual"))
    return s


def with_mark(s, mark, label="quellenaussage"):
    return s["body"] + f"\nDort steht es {mark}. {{: .{label}}}\n"


@pytest.mark.parametrize("quote", QUOTES)
def test_a_quote_with_a_square_bracket_is_saved_verified_shown_and_exported(bracketed, tmp_path, quote):
    s = bracketed
    mark = f'[[S2 > "{quote}"]]'
    assert articles_module.malformed_marks(mark) == []
    s["articles"].save("bericht", with_mark(s, mark), actor="jutta")
    assert {p["code"] for p in s["articles"].problems("bericht")} == {"not_reviewed"}   # nothing about a mark
    assert f"„{quote}“" in Exporter(s["articles"]).preview_html("bericht")
    review_and_approve(s)
    assert s["exporter"].preflight("bericht", purpose=PURPOSE)["obstacles"] == []
    s["exporter"].export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    manifest = json.loads((tmp_path / "out" / "manifest.json").read_text())
    assert manifest["marks"][f'S2 > "{quote}"']["chars"]                   # found in the stored text: verified
    assert f"„{quote}“" in (tmp_path / "out" / "index.html").read_text()


def test_a_bracket_in_a_quote_refers_to_no_claim(bracketed):
    """What looks like a claim number inside the quote of a source mark is text: no reader takes it for a claim."""
    s = bracketed
    mark = f'[[S2 > "Fußnote [3 dazu"]] und [[S1 > "siehe [A{s["claim"]}] dort"]]'
    assert articles_module.malformed_marks(mark) == []
    s["articles"].save("bericht", with_mark(s, mark), actor="jutta")
    passage = s["articles"].passages("bericht")[-1]
    assert passage["claims"] == [] and passage["shares"] == []
    before = s["articles"].passages("bericht")
    assert sum(len(p["claims"]) for p in before) == 1                      # the one claim of the article, as before
    assert "„Fußnote [3 dazu“" in Exporter(s["articles"]).preview_html("bericht")


@pytest.mark.parametrize("mark", ["[[[A{n}]]", "[[ [A{n}]]", "[[[S1]]", '[[S1 > "a [[S1]] b"]]', "[[A{n} [x]]",
                                  "[[A{n}[x]|Text]]", '[[S1 > "a [[A{n}]]', "[[\t[S1]]"])
def test_a_third_bracket_or_a_mark_in_a_mark_is_still_refused(bracketed, mark):
    s = bracketed
    mark = mark.replace("{n}", str(s["claim"]))
    assert articles_module.malformed_marks(mark) != []
    with pytest.raises(KnowledgeError, match="mark"):
        s["articles"].save("bericht", with_mark(s, mark), actor="jutta")


@pytest.mark.parametrize("text", ["[[A{n} ] offen und `code` danach", "[[A{n}] siehe [Quelle](https://example.org/q)",
                                  "[[A{n} offen, dann [[S1]] geschlossen"])
def test_an_open_mark_before_a_later_code_span_link_or_mark_is_refused(bracketed, text):
    s = bracketed
    text = text.replace("{n}", str(s["claim"]))
    assert articles_module.malformed_marks(text) != []
    with pytest.raises(KnowledgeError, match="mark"):
        s["articles"].save("bericht", s["body"] + f"\n{text}. {{: .einordnung}}\n", actor="jutta")


def test_marks_in_a_table_are_checked_in_each_cell_as_the_page_shows_it(bracketed):
    """The page shows every cell on its own, so the checks read every cell on its own and never the joined line.
    (A ``|`` inside ``[[…]]`` does not end a cell, ``cases.report._cells``, so a mark itself is never cut by the
    border of a cell; a code span is.) Two rows that the joined line and the cells read differently:

    - a backtick in the cell before and ```[[A1]]``` in a cell: in the cell a mark inside a code span (refused);
      the joined line would close the code span at the border and read a plain claim mark;
    - a code span cut by the border around a claim mark: in its cell a plain claim mark (accepted, cited, shown
      with its note); the joined line would read ``[[`` inside a code span and refuse the row."""
    s = bracketed
    n, head = s["claim"], "\n| Wer | Was |\n|---|---|\n"
    cells_only = f"| x `y | `[[A{n}]]` z |"
    joined_only = f"| a `x | [[A{n}]] y` |"
    assert articles_module.malformed_marks(" | ".join(["x `y", f"`[[A{n}]]` z"])) == []          # the joined lines
    assert articles_module.malformed_marks(" | ".join(["a `x", f"[[A{n}]] y`"])) != []
    with pytest.raises(KnowledgeError, match=r"passage \d+: .*code span"):
        s["articles"].save("bericht", s["body"] + head + cells_only + "\n", actor="jutta")
    s["articles"].save("bericht", s["body"] + head + joined_only + "\n", actor="jutta")
    row = s["articles"].passages("bericht")[-1]
    assert row["kind"] == "table_row" and row["claims"] == [n]
    page = Exporter(s["articles"]).preview_html("bericht")
    assert re.search(r"<td>\s*<sup><a href=\"#beleg-\d+\">\[\d+\]</a></sup> y`\s*</td>", page), "the claim's note"
