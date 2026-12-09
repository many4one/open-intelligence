"""K3a, N-1 (#201), after the independent re-check of the counter-checks (finding W1 and its test gaps).

W1: since the correction of N-1 every ``[`` before the ``|`` of a mark made the mark malformed, also in the quote
of a source mark (``[[S1 > "Positivliste [um] Aktienfonds"]]``). A quote is verbatim and has no substitute, so a
passage of an original with a square bracket (an insertion, an omission, a footnote sign) could not be cited at
all; before N-1 it could. Malformed is only what the readers would read differently: a mark that begins with a
third bracket (``[[[A1]]``, ``[[ [A1]]``) and ``[[`` anywhere inside a mark. A single ``[`` after the first
character of a source mark is text of that mark: the pages and the checks read source marks with one reader.

The gaps: an open ``[[`` before a later token, a mark cut by the border of a table cell, and the last guard of a
released page for shares (that one in ``test_k3a_share_marks.py``).
"""

import json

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


def test_a_mark_cut_by_the_border_of_a_table_cell_is_refused(bracketed):
    """The page shows every cell on its own: ``[[A1`` in one cell and ``Text]]`` in the next are no mark there, and
    read as one line they would be one for the checks."""
    s = bracketed
    table = f"\n| Wer | Was |\n|---|---|\n| Verband [[A{s['claim']} | Text]] |\n"
    with pytest.raises(KnowledgeError, match=r"passage \d+: .*mark"):
        s["articles"].save("bericht", s["body"] + table, actor="jutta")
    whole = f"\n| Wer | Was |\n|---|---|\n| Verband | Deckel [[A{s['claim']}]] |\n"
    s["articles"].save("bericht", s["body"] + whole, actor="jutta")        # a mark inside one cell counts
