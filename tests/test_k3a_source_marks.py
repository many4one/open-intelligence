"""K3a, N-1 (#201), second re-check: a source mark is on a released page only if this very mark was verified.

Before the correction the checks read source marks line by line in the raw body (``marks.specs`` with
``cases.report.mark_spans``), the pages read them per passage with the lines of a paragraph joined and with links
and code spans taken first (``token_spans``). A mark only the page read was shown with its quote and the note
„(nicht geprüft)“, also on a released page; approval, preflight and manifest did not know it. Two ways were shown:
a line break inside the mark, and a link that takes the first ``[[`` of a line.

Now the checks read the source marks as the pages do (one function for a token, the parts of the text the pages
show one by one), and a released page is refused if it would show a source mark the preflight did not verify: the
whole mark counts, the document's key and the wording of its quote, not the key alone.
"""

import json
import re

import pytest

from open_intelligence.cases.report import mark_spans
from open_intelligence.knowledge import marks as marks_module
from open_intelligence.knowledge.collections import Collections
from open_intelligence.knowledge.export import Exporter, ExportError
from open_intelligence.knowledge.store import KnowledgeError
from test_export import PURPOSE, review_and_approve, rules, root, setup  # noqa: F401 - fixtures

REAL = "Positivliste um Aktienfonds"          # in the statement S1 of ``setup``, and cited by its article
OTHER = "den Kostendeckel im Standarddepot"   # in S1 as well, cited by no mark of ``setup``
FAKE = "frei erfundener Wortlaut"             # nowhere in it
LINK = "[a [[S1|](https://example.org/q)"     # a link whose label takes a ``[[``


def article(s, addition: str) -> str:
    return s["body"] + "\n" + addition + "\n"


def save(s, addition):
    s["articles"].save("bericht", article(s, addition), actor="jutta")


def exported(s, tmp_path):
    review_and_approve(s)
    s["exporter"].export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    return ((tmp_path / "out" / "index.html").read_text(),
            json.loads((tmp_path / "out" / "manifest.json").read_text()))


def page_notes(page: str) -> list[str]:
    return [re.sub(r"<[^>]+>", "", note) for note in re.findall(r'<li id="beleg-\d+">(.*?)</li>', page, re.S)]


def nothing_released(s, tmp_path):
    assert not (tmp_path / "out").exists() and s["exporter"].exports("bericht") == []


# What a person may write around a mark. ``{q}`` is the quote; every form is one the article accepts.
EMBEDDINGS = {
    "one line": 'Dort heißt es [[S1 > "{q}"]]. {{: .quellenaussage}}',
    "a line break inside the quote": 'Dort heißt es [[S1 > "{first}\n{rest}"]]. {{: .quellenaussage}}',
    "a line break before the quote": 'Dort heißt es [[S1 >\n"{q}"]]. {{: .quellenaussage}}',
    "behind a link that takes a [[": 'Dort ' + LINK + ' [[S1 > "{q}"]] ]]. {{: .quellenaussage}}',
    "with a shown text": 'Dort heißt es [[S1 > "{q}"|so der Verband]]. {{: .quellenaussage}}',
    "a line break in the shown text": 'Dort heißt es [[S1 > "{q}"|so der\nVerband]]. {{: .quellenaussage}}',
    "in a list item": '- Punkt [[S1 > "{q}"]] {{: .quellenaussage}}',
    "in a list item over two lines": '- Punkt [[S1 > "{first}\n  {rest}"]] {{: .quellenaussage}}',
    "in a block quote over two lines": '> Dort [[S1 > "{first}\n> {rest}"]]. {{: .quellenaussage}}',
    "several spaces and a tab": 'Dort heißt es [[S1  >  "{first} \t {rest}"]]. {{: .quellenaussage}}',
    "typographic quotation marks": 'Dort heißt es [[S1 > „{q}“]]. {{: .quellenaussage}}',
}


def embedded(name: str, quote: str) -> str:
    first, _, rest = quote.partition(" ")
    return EMBEDDINGS[name].format(q=quote, first=first, rest=rest)


# -- the two ways that were shown ------------------------------------------------------------------------------------

@pytest.mark.parametrize("name", ["a line break inside the quote", "behind a link that takes a [["])
def test_an_invented_quote_only_the_page_read_is_not_approved_and_not_exported(setup, tmp_path, name):  # noqa: F811
    s = setup
    save(s, embedded(name, FAKE))
    with pytest.raises(KnowledgeError, match="cannot approve"):
        review_and_approve(s)
    assert s["articles"].version("bericht")["status"] != "approved"
    with pytest.raises((KnowledgeError, ExportError)):
        s["exporter"].export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    nothing_released(s, tmp_path)


# -- valid quotes stay, invented ones are refused, however they are embedded -----------------------------------------

@pytest.mark.parametrize("name", EMBEDDINGS)
def test_a_real_quote_is_verified_shown_and_in_the_manifest_however_it_is_embedded(setup, tmp_path, name):  # noqa: F811
    s = setup
    save(s, embedded(name, OTHER))
    page, manifest = exported(s, tmp_path)
    assert "nicht geprüft" not in page
    quotes = {entry["quote"]: entry for entry in manifest["marks"].values() if entry["kind"] == "quote"}
    assert set(quotes) == {REAL, OTHER} and quotes[OTHER]["chars"], "the manifest does not name the verified quote"
    assert any(f"„{OTHER}“" in note for note in page_notes(page))


@pytest.mark.parametrize("name", EMBEDDINGS)
def test_an_invented_quote_is_refused_however_it_is_embedded(setup, tmp_path, name):  # noqa: F811
    s = setup
    save(s, embedded(name, FAKE))
    with pytest.raises(KnowledgeError, match="cannot approve"):
        review_and_approve(s)
    with pytest.raises((KnowledgeError, ExportError)):
        s["exporter"].export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    nothing_released(s, tmp_path)


# -- one verified mark never vouches for another use of the same document --------------------------------------------

@pytest.mark.parametrize("name", ["a line break inside the quote", "behind a link that takes a [[", "one line"])
def test_a_verified_mark_of_a_document_does_not_cover_an_invented_quote_from_it(setup, tmp_path, name):  # noqa: F811
    """``setup`` cites ``[[S1]]`` and a real quote from S1, both verified; the invented quote names S1 too."""
    s = setup
    assert "[[S1]]" in s["body"] and f'[[S1 > "{REAL}"]]' in s["body"]
    save(s, embedded(name, FAKE))
    with pytest.raises(KnowledgeError, match="cannot approve"):
        review_and_approve(s)
    nothing_released(s, tmp_path)


def test_the_last_guard_counts_the_whole_mark_not_the_key_of_the_document(setup):  # noqa: F811
    s = setup
    review_and_approve(s)
    check = s["exporter"].preflight("bericht", purpose=PURPOSE)
    assert check["obstacles"] == [] and {"S1", f'S1 > "{REAL}"', "§ 1"} <= set(check["marks"])
    raw = check["version"]
    shown, _ = s["articles"].output_subject("bericht", raw["number"], purpose=PURPOSE).shown()
    s["exporter"]._page(raw, shown, check, preview=False)                  # all verified: the page is made
    only_key = {spec: entry for spec, entry in check["marks"].items() if spec != f'S1 > "{REAL}"'}
    assert "S1" in only_key
    with pytest.raises(ExportError, match="source mark.*not checked") as refused:
        s["exporter"]._page(raw, shown, {**check, "marks": only_key}, preview=False)
    assert REAL not in str(refused.value)                                  # the message repeats no wording


# -- manifest and page name the same source marks --------------------------------------------------------------------

def test_the_manifest_and_the_page_name_the_same_source_marks(setup, tmp_path):  # noqa: F811
    s = setup
    second = OTHER
    save(s, "\n\n".join([embedded("a line break inside the quote", second),
                         embedded("behind a link that takes a [[", "auf einen Prozentpunkt festzulegen"),
                         embedded("in a list item over two lines", "Der Verband fordert")]))
    page, manifest = exported(s, tmp_path)
    notes = page_notes(page)
    quotes = sorted(entry["quote"] for entry in manifest["marks"].values() if entry["kind"] == "quote")
    assert quotes == sorted([REAL, second, "auf einen Prozentpunkt festzulegen", "Der Verband fordert"])
    assert sorted(q for q in quotes if any(f"„{q}“" in note for note in notes)) == quotes   # each has its note
    # every note of a quote on the page is one the manifest names: no quote beside them
    shown_quotes = sorted(set(re.findall(r"„([^“]+)“", " ".join(n for n in notes if "Aussage" not in n))))
    claim_quote = [e["quote"] for c in manifest["claims"] for e in c["evidence"] if e["kind"] == "quote"]
    assert sorted(set(shown_quotes) - set(claim_quote)) == sorted(set(quotes) - set(claim_quote))
    assert set(manifest["marks"]) == set(marks_module.specs(s["articles"].version("bericht")["body"]))
    assert "nicht geprüft" not in page


# -- the last guard finds a preflight that was passed by -------------------------------------------------------------

def line_by_line(body: str) -> list[str]:
    """The reading of source marks before the correction: line by line in the raw text."""
    found = [body[start + 2:end - 2].partition("|")[0].strip() for start, end in mark_spans(body)]
    return list(dict.fromkeys(f for f in found if not re.fullmatch(r"A\d+", f) and not f.startswith("G:")))


@pytest.mark.parametrize("name", ["a line break inside the quote", "behind a link that takes a [["])
def test_a_preflight_that_did_not_see_a_mark_is_found_by_the_last_guard(setup, tmp_path, monkeypatch, name):  # noqa: F811
    """The checks read as before the correction (the mark is passed by); the page must still not be released."""
    s = setup
    save(s, embedded(name, FAKE))
    monkeypatch.setattr(marks_module, "specs", line_by_line)
    review_and_approve(s)                                                  # the old reading approves it
    assert s["exporter"].preflight("bericht", purpose=PURPOSE)["obstacles"] == []
    with pytest.raises(ExportError, match="source mark.*not checked") as refused:
        s["exporter"].export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    assert FAKE not in str(refused.value)
    nothing_released(s, tmp_path)
    collections = Collections(s["articles"])
    collections.create("mappe", title="Mappe", kind="dossier", actor="jutta")
    collections.save("mappe", [("bericht", s["articles"].version("bericht")["number"])], actor="jutta")
    collections.approve("mappe", purpose=PURPOSE, actor="anna")
    with pytest.raises((ExportError, KnowledgeError), match="not checked"):
        collections.export("mappe", tmp_path / "mappe", purpose=PURPOSE, actor="jutta")
    assert not (tmp_path / "mappe").exists()


def test_the_preview_still_names_a_mark_that_is_not_verified(setup):  # noqa: F811
    """A preview is a working output and shows the article as it stands, with the note; nothing is released."""
    s = setup
    save(s, embedded("a line break inside the quote", FAKE))
    assert "(nicht geprüft)" in Exporter(s["articles"]).preview_html("bericht")


@pytest.mark.parametrize("table", ['| Wer | Was |\n|---|---|\n| Verband | [[S1 > "{q}"]] |',
                                   '| Wer | Was |\n|---|---|\n| [[S1 > "{q}"]] | ' + LINK + ' x |',
                                   # a code span cut by the border: the joined line would take the mark as code
                                   '| Wer | Was |\n|---|---|\n| x `y | [[S1 > "{q}"]] z` |'])
def test_a_quote_in_a_table_cell_is_read_and_verified_as_the_page_shows_it(setup, table):  # noqa: F811
    """A cell is shown on its own; the checks read every cell on its own as well."""
    s = setup
    for quote, verified in ((OTHER, True), (FAKE, False)):
        body = article(s, table.format(q=quote))
        spec = f'S1 > "{quote}"'
        assert spec in marks_module.specs(body)
        resolved, obstacles = marks_module.resolve(s["knowledge"], body, "f")
        assert (spec in resolved) is verified and bool(obstacles) is not verified


# -- every part the page shows is read: title, headings, the head of a table (independent re-check of 338affc) -------

OUTSIDE_PARAGRAPHS = {
    "a heading": '## Abschnitt [[S1 > "{q}"]]\n\nText. {{: .einordnung}}',
    "the head of a table": '| Wer | [[S1 > "{q}"]] |\n|---|---|\n| Verband | x |',
}


@pytest.mark.parametrize("name", OUTSIDE_PARAGRAPHS)
def test_a_quote_in_a_heading_or_a_table_head_is_read_and_verified(setup, name):  # noqa: F811
    s = setup
    for quote, verified in ((OTHER, True), (FAKE, False)):
        body = article(s, OUTSIDE_PARAGRAPHS[name].format(q=quote))
        spec = f'S1 > "{quote}"'
        assert spec in marks_module.specs(body)
        resolved, obstacles = marks_module.resolve(s["knowledge"], body, "f")
        assert (spec in resolved) is verified and bool(obstacles) is not verified
    if name == "a heading":      # (a table needs labels of its own before it can be reviewed at all)
        save(s, OUTSIDE_PARAGRAPHS[name].format(q=FAKE))
        with pytest.raises(KnowledgeError, match="cannot approve"):
            review_and_approve(s)


def test_an_invented_quote_in_the_title_is_not_approved(setup, tmp_path):  # noqa: F811
    """The page shows the title as plain text, outside the last guard; the checks read it, so nothing is released."""
    s = setup
    title, _, rest = s["body"].partition("\n")
    assert title.startswith("# ")
    body = f'{title} [[S1 > "{FAKE}"]]\n{rest}'
    assert f'S1 > "{FAKE}"' in marks_module.specs(body)
    s["articles"].save("bericht", body, actor="jutta")
    with pytest.raises(KnowledgeError, match="cannot approve"):
        review_and_approve(s)
    with pytest.raises((KnowledgeError, ExportError)):
        s["exporter"].export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    nothing_released(s, tmp_path)
