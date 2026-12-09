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

import html
import itertools
import json
import random
import re

import pytest

from open_intelligence.cases.report import mark_spans
from open_intelligence.knowledge import articles as articles_module, marks as marks_module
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


TITLE_MARKS = {"an invented quote": f'[[S1 > "{FAKE}"]]', "a real quote": f'[[S1 > "{OTHER}"]]',
               "a real quote with a shown text": f'[[S1 > "{OTHER}"|so der Verband]]', "a document": "[[S1]]",
               "a Vorschrift": "[[§ 1]]", "a quote over two words of the title": f'[[S1 > "{OTHER}"]] und mehr'}


def with_title_mark(s, mark: str) -> str:
    title, _, rest = s["body"].partition("\n")
    assert title.startswith("# ")
    return f"{title} {mark}\n{rest}"


@pytest.mark.parametrize("name", TITLE_MARKS)
def test_a_source_mark_in_the_title_is_refused_when_the_article_is_saved(setup, name):  # noqa: F811
    """A title is shown as plain text and carries no note, so the page cannot show what a mark there cites: a
    source mark in the title is refused, a real quote like an invented one, and nothing is taken out silently."""
    s = setup
    before = s["articles"].version("bericht")
    with pytest.raises(KnowledgeError, match=r"passage 1: a source mark in the title") as refused:
        s["articles"].save("bericht", with_title_mark(s, TITLE_MARKS[name]), actor="jutta")
    assert FAKE not in str(refused.value) and OTHER not in str(refused.value)
    assert s["articles"].version("bericht")["sha256"] == before["sha256"]


@pytest.mark.parametrize("name", ["an invented quote", "a real quote", "a document"])
def test_a_stored_version_with_a_source_mark_in_the_title_is_not_approved(setup, tmp_path, monkeypatch, name):  # noqa: F811
    """A version stored before the rule (the rule is switched off while it is saved) has a problem."""
    s = setup
    with monkeypatch.context() as earlier:
        earlier.setattr(articles_module, "title_marks", lambda text: [], raising=False)
        s["articles"].save("bericht", with_title_mark(s, TITLE_MARKS[name]), actor="jutta")
    assert TITLE_MARKS[name] in s["articles"].version("bericht")["body"]              # kept as written
    problems = [p for p in s["articles"].problems("bericht") if p["code"] == "malformed_mark"]
    assert [p["position"] for p in problems] == [1] and "source mark in the title" in problems[0]["problem"]
    with pytest.raises(KnowledgeError, match="cannot approve"):
        review_and_approve(s)
    with pytest.raises((KnowledgeError, ExportError)):
        s["exporter"].export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    nothing_released(s, tmp_path)


@pytest.mark.parametrize("name", ["a real quote", "a document", "a Vorschrift"])
def test_an_approval_given_before_the_rule_does_not_carry_an_export_of_a_title_with_a_source_mark(
        setup, tmp_path, monkeypatch, name):  # noqa: F811
    """Saved, approved and exported once while the rule was off (the mark is real, so every check passed); with the
    rule the approval no longer holds and no further export is made. The stored text is not changed."""
    s = setup
    with monkeypatch.context() as earlier:
        earlier.setattr(articles_module, "title_marks", lambda text: [], raising=False)
        s["articles"].save("bericht", with_title_mark(s, TITLE_MARKS[name]), actor="jutta")
        review_and_approve(s)
        s["exporter"].export("bericht", tmp_path / "frueher", purpose=PURPOSE, actor="jutta")
    body = s["articles"].version("bericht")["body"]
    preflight = s["exporter"].preflight("bericht", purpose=PURPOSE)
    assert any("source mark in the title" in o or "problem" in o for o in preflight["obstacles"]), preflight["obstacles"]
    with pytest.raises((KnowledgeError, ExportError)):
        s["exporter"].export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    assert not (tmp_path / "out").exists()
    assert s["articles"].version("bericht")["body"] == body and TITLE_MARKS[name] in body


def test_a_title_without_a_source_mark_is_saved_as_before(setup):  # noqa: F811
    s = setup
    title, _, rest = s["body"].partition("\n")
    s["articles"].save("bericht", f"{title} [eckig] und `[S1]` sowie a[0]\n{rest}", actor="jutta")
    assert not [p for p in s["articles"].problems("bericht") if p["code"] == "malformed_mark"]


# -- the checks against the page itself, over many composed texts ----------------------------------------------------

PIECES = ["[[", "]]", "[", "]", "|", "`", "\n", "\n\n", " ", "S1", 'S1 > "x y"', "S1 > „x“", "§ 1", "a", "b c",
          "[l](https://e.org/u)", "(https://e.org/u)", "> ", "- ", "  - ", "1. ", "## ", "| ", " | ", " |",
          "\n|---|---|\n", " {: .einordnung}", "*", "**", '"', "<b>", "&amp;"]
LISTED = ['x [[S1 > "x\ny"]] z', "[a [[S1|](https://e.org/u) [[S1]] ]]", "`a\n[[S1]] b`", "- a [[S1\n  - b]] c",
          "| a | b |\n|---|---|\n| x `y | [[S1]] z` |", "> a [[S1 >\n> „x“]]", "## h [[§ 1]]\n\np [[S1|t\nu]]",
          "[[S1]]\n[[S1 ]]\n[[ S1]]", '[[S1 > "x y"]] [[S1 > "x  y"]] [[S1 > „x y“]]', "a [[S1]](https://e.org/u)"]


def shown_on_the_page(s, raw, shown, body: str) -> set[str]:
    """The source marks the page of ``body`` shows, read from the page itself: a preview names each with a note
    of its own, ``<spec> (nicht geprüft)``."""
    page = s["exporter"]._page(raw, {**shown, "body": "# T\n\n" + body}, {
        "claims": [], "marks": {}, "sources": [], "approval": None,
        "review_state": {"total": 0, "valid": 0, "open": 0}}, preview=True)
    notes = re.findall(r'<li id="beleg-\d+">(.*?) <strong>\(nicht geprüft\)</strong></li>', page, re.S)
    return {html.unescape(note) for note in notes}


def test_the_checks_read_exactly_the_source_marks_the_page_shows(setup):  # noqa: F811
    """Over composed texts (all of up to three pieces, random ones of up to twelve, and listed ones): what
    ``marks.specs`` gives is what the page shows as a source mark. A text the article refuses (a malformed mark)
    is shown with that mark as plain text, so there the page may show fewer, never more."""
    s = setup
    raw = s["articles"]._raw_version("bericht", None)
    shown, _ = s["articles"].output_subject("bericht", raw["number"], purpose=None).shown()
    bodies = ["".join(parts) for n in range(1, 4) for parts in itertools.product(PIECES, repeat=n)
              if "[[" in parts]
    rng = random.Random(201)
    bodies += ["".join(rng.choice(PIECES + ["[[", "]]", "[[", "]]"]) for _ in range(rng.randint(2, 12)))
               for _ in range(6000)] + LISTED
    # and texts made of whole marks and what may stand between and around them
    whole = ["[[S1]]", '[[S1 > "x y"]]', '[[S1 > "x\ny"]]', "[[S1|t]]", "[[§ 1]]", "[[S1 > „x“|t\nu]]", "[[S1 ]]"]
    between = [" ", "\n", "\n\n", " a ", "`", " | ", "\n- ", "\n> ", "[l](https://e.org/u)", "[a ", "](https://e.org/u)",
               "\n| a | b |\n|---|---|\n| ", " {: .einordnung}", "\n## "]
    bodies += ["".join(rng.choice(whole) if i % 2 else rng.choice(between) for i in range(rng.randint(2, 9)))
               for _ in range(6000)]
    equal = with_marks = 0
    for body in bodies:
        checked = set(marks_module.specs("# T\n\n" + body))
        page = shown_on_the_page(s, raw, shown, body)
        assert page <= checked, f"the page shows a source mark the checks do not read: {body!r}"
        if not any(p["malformed_marks"] for p in articles_module.read("# T\n\n" + body)[1]):
            assert page == checked, f"the checks read a source mark the page does not show: {body!r}"
            equal += 1
            with_marks += bool(page)
    assert equal > 3000 and with_marks > 2000, (len(bodies), equal, with_marks)


# -- gaps the second independent re-check found with its own mutations -----------------------------------------------

def test_the_last_guard_holds_for_every_kind_of_source_mark_and_for_an_empty_preflight(setup):  # noqa: F811
    """A document, a quote and a Vorschrift: each alone missing from what the preflight verified refuses the page,
    and so does a preflight that verified no mark at all."""
    s = setup
    review_and_approve(s)
    check = s["exporter"].preflight("bericht", purpose=PURPOSE)
    raw = check["version"]
    shown, _ = s["articles"].output_subject("bericht", raw["number"], purpose=PURPOSE).shown()
    kinds = {entry["kind"] for entry in check["marks"].values()}
    assert kinds == {"document", "quote", "provision"}
    for missing in check["marks"]:
        rest = {spec: entry for spec, entry in check["marks"].items() if spec != missing}
        with pytest.raises(ExportError, match="1 source mark.*not checked"):
            s["exporter"]._page(raw, shown, {**check, "marks": rest}, preview=False)
    with pytest.raises(ExportError, match=f"{len(check['marks'])} source mark.*not checked"):
        s["exporter"]._page(raw, shown, {**check, "marks": {}}, preview=False)


def test_an_approval_that_did_not_bind_a_mark_does_not_carry_an_export_with_it(setup, tmp_path, monkeypatch):  # noqa: F811
    """An approval given with the earlier reading bound only the marks that reading saw. A real quote over a line
    break is read now and resolves, but it was not bound: the approval must be given again, nothing is exported."""
    s = setup
    save(s, embedded("a line break inside the quote", OTHER))
    with monkeypatch.context() as earlier:
        earlier.setattr(marks_module, "specs", line_by_line)
        review_and_approve(s)
    bound = s["articles"].approval("bericht")["approvals"][0]["binding"]["marks"]
    assert f'S1 > "{OTHER}"' not in bound
    obstacles = s["exporter"].preflight("bericht", purpose=PURPOSE)["obstacles"]
    assert any("not bound at approval" in o for o in obstacles), obstacles
    with pytest.raises((KnowledgeError, ExportError)):
        s["exporter"].export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    nothing_released(s, tmp_path)


def test_the_checks_read_the_title_too_so_an_invented_quote_there_is_never_approved(setup, monkeypatch):  # noqa: F811
    """A second line behind the title rule: were the rule not there (switched off here), the checks still read the
    title as a part of the text, and an invented quote in it stops the approval."""
    s = setup
    monkeypatch.setattr(articles_module, "title_marks", lambda text: [], raising=False)
    body = with_title_mark(s, TITLE_MARKS["an invented quote"])
    assert f'S1 > "{FAKE}"' in marks_module.specs(body)
    s["articles"].save("bericht", body, actor="jutta")
    with pytest.raises(KnowledgeError, match="cannot approve"):
        review_and_approve(s)


# -- the stored title, wherever it comes from (third independent re-check, B-1) ---------------------------------------

def body_without_heading(s) -> str:
    title, _, rest = s["body"].partition("\n")
    assert title.startswith("# ")
    return rest.lstrip("\n")


STORED_TITLE_MARKS = {**TITLE_MARKS, "a quote in a code span": f'`[[S1 > "{FAKE}"]]`',
                      "behind a link that takes a [[": LINK + f' [[S1 > "{FAKE}"]] ]]'}


@pytest.mark.parametrize("name", STORED_TITLE_MARKS)
def test_an_article_is_not_created_with_a_source_mark_in_its_title(setup, name):  # noqa: F811
    s = setup
    with pytest.raises(KnowledgeError, match="a source mark in the title") as refused:
        s["articles"].create("zwei", title=f"Bericht {STORED_TITLE_MARKS[name]}", actor="jutta")
    assert FAKE not in str(refused.value) and OTHER not in str(refused.value)
    assert "zwei" not in [a["slug"] for a in s["articles"].articles()]


@pytest.mark.parametrize("name", STORED_TITLE_MARKS)
def test_a_title_given_beside_the_body_is_refused_with_a_source_mark(setup, name):  # noqa: F811
    """``save(title=…)`` with a body that has no heading: the title of the version is the one given."""
    s = setup
    before = s["articles"].version("bericht")["sha256"]
    with pytest.raises(KnowledgeError, match="a source mark in the title"):
        s["articles"].save("bericht", body_without_heading(s), actor="jutta",
                           title=f"Bericht {STORED_TITLE_MARKS[name]}")
    assert s["articles"].version("bericht")["sha256"] == before


@pytest.mark.parametrize("name", ["an invented quote", "a real quote", "a document"])
def test_an_imported_file_with_a_source_mark_in_its_title_line_is_refused(setup, name):  # noqa: F811
    s = setup
    text = f"---\nTitel: Bericht {TITLE_MARKS[name]}\n---\n\n{body_without_heading(s)}"
    with pytest.raises(KnowledgeError, match="a source mark in the title"):
        s["articles"].import_markdown(text.encode(), name="bericht.md", slug="drei", actor="jutta")
    assert "drei" not in [a["slug"] for a in s["articles"].articles()]


def stored_title(s, monkeypatch, mark: str, body: str, approve: bool):
    """An article whose stored title holds ``mark`` and whose body does not: saved while the rule was off."""
    with monkeypatch.context() as earlier:
        earlier.setattr(articles_module, "title_marks", lambda text: [], raising=False)
        s["articles"].create("zwei", title=f"Bericht {mark}", actor="jutta")
        s["articles"].save("zwei", body, actor="jutta")
        if approve:
            review_and_approve(s, slug="zwei", case="f")
    assert mark in s["articles"].version("zwei")["title"]


@pytest.mark.parametrize("name", ["an invented quote", "a real quote", "a document", "a quote in a code span"])
@pytest.mark.parametrize("body", ["no heading", "a heading that is only a label"])
def test_a_stored_title_with_a_source_mark_is_a_problem_and_nothing_is_released(setup, tmp_path, monkeypatch,  # noqa: F811
                                                                                 name, body):
    """The title of a version that does not come from its body (the article's title, or the body's heading is
    empty): the rule holds for the title as stored and shown. An approval given before does not carry an export;
    the last guard of the page refuses too; the stored title and body are not changed."""
    s = setup
    text = body_without_heading(s) if body == "no heading" else "# {: .einordnung}\n\n" + body_without_heading(s)
    stored_title(s, monkeypatch, STORED_TITLE_MARKS[name], text, approve=True)
    version = s["articles"].version("zwei")
    problems = [p for p in s["articles"].problems("zwei") if p["code"] == "malformed_mark"]
    assert len(problems) == 1 and "source mark in the title" in problems[0]["problem"]
    assert not any(a["holds"] for a in s["articles"].approval("zwei")["approvals"])
    assert s["exporter"].preflight("zwei", purpose=PURPOSE)["obstacles"]
    with pytest.raises((KnowledgeError, ExportError)):
        s["exporter"].export("zwei", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    assert not (tmp_path / "out").exists() and s["exporter"].exports("zwei") == []
    after = s["articles"].version("zwei")
    assert (after["title"], after["sha256"]) == (version["title"], version["sha256"])


def test_the_last_guard_refuses_a_released_page_with_a_source_mark_in_its_title(setup):  # noqa: F811
    s = setup
    review_and_approve(s)
    check = s["exporter"].preflight("bericht", purpose=PURPOSE)
    raw = check["version"]
    shown, _ = s["articles"].output_subject("bericht", raw["number"], purpose=PURPOSE).shown()
    s["exporter"]._page(raw, shown, check, preview=False)
    with pytest.raises(ExportError, match="source mark in the title") as refused:
        s["exporter"]._page(raw, {**shown, "title": f'Bericht [[S1 > "{FAKE}"]]'}, check, preview=False)
    assert FAKE not in str(refused.value)
    working = {**check, "review_state": {"total": 0, "valid": 0, "open": 0}}
    assert "Bericht [[S1" in s["exporter"]._page(raw, {**shown, "title": f'Bericht [[S1 > "{FAKE}"]]'}, working,
                                                 preview=True)   # a preview shows the article as it stands


# -- the German wording of the Redaktion ------------------------------------------------------------------------------

def test_the_redaktion_says_the_title_rule_and_the_last_guard_in_german(setup):  # noqa: F811
    from open_intelligence.redaktion.messages import german
    s = setup
    with pytest.raises(KnowledgeError) as refused:
        s["articles"].save("bericht", with_title_mark(s, TITLE_MARKS["a real quote"]), actor="jutta")
    told = german(str(refused.value))
    assert told.startswith("Passage 1: Im Titel steht eine Quellenmarke.") and "a source mark" not in told
    with pytest.raises(KnowledgeError) as refused:
        s["articles"].create("zwei", title=f"Bericht {TITLE_MARKS['a real quote']}", actor="jutta")
    assert german(str(refused.value)).startswith("Im Titel steht eine Quellenmarke.")
    guard = german("the page would show 2 source mark(s) not checked by the preflight (a quote or a document that "
                   "was not verified)")
    assert guard.startswith("Die Seite würde 2 Quellenmarke(n) zeigen") and "preflight" not in guard


# -- fourth re-check (B-1a and its test gaps) -------------------------------------------------------------------------

BROKEN_TITLES = {"a line break before the quote": f'Bericht [[S1 >\n"{FAKE}"]]',
                 "a line break inside the quote": 'Bericht [[S1 > "frei erfundener\nWortlaut"]]',
                 "a line break in a document mark": "Bericht [[S1\n]]",
                 "a line break and a carriage return": f'Bericht [[S1 >\r\n"{FAKE}"]]'}


@pytest.mark.parametrize("name", BROKEN_TITLES)
def test_a_line_break_inside_a_mark_of_the_title_does_not_pass_the_rule(setup, tmp_path, monkeypatch, name):  # noqa: F811
    """A page shows a line break of a title as a space, so the title is read with its white space joined."""
    s = setup
    title = BROKEN_TITLES[name]
    assert articles_module.title_marks(title) != []
    with pytest.raises(KnowledgeError, match="a source mark in the title"):
        s["articles"].create("zwei", title=title, actor="jutta")
    with pytest.raises(KnowledgeError, match="a source mark in the title"):
        s["articles"].save("bericht", body_without_heading(s), actor="jutta", title=title)
    # stored before the rule: a problem, and nothing is released
    with monkeypatch.context() as earlier:
        earlier.setattr(articles_module, "title_marks", lambda text: [], raising=False)
        s["articles"].create("zwei", title=title, actor="jutta")
        s["articles"].save("zwei", body_without_heading(s), actor="jutta")
    assert [p["code"] for p in s["articles"].problems("zwei")].count("malformed_mark") == 1
    with pytest.raises((KnowledgeError, ExportError)):
        review_and_approve(s, slug="zwei", case="f")
        s["exporter"].export("zwei", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    assert not (tmp_path / "out").exists()


def test_the_title_problem_is_that_of_the_version_and_stands_beside_other_malformed_marks(setup, monkeypatch):  # noqa: F811
    s = setup
    mark = TITLE_MARKS["a real quote"]
    with monkeypatch.context() as earlier:
        earlier.setattr(articles_module, "title_marks", lambda text: [], raising=False)
        earlier.setattr(articles_module, "malformed_marks", lambda text: [], raising=False)
        # the article's own title holds a mark, the version's title (its heading) does not
        s["articles"].create("zwei", title=f"Bericht {mark}", actor="jutta")
        s["articles"].save("zwei", s["body"], actor="jutta")
        # the article's title is clean, the version's title (given beside the body) holds a mark, and a passage
        # of the body holds another malformed mark
        s["articles"].create("drei", title="Bericht", actor="jutta")
        s["articles"].save("drei", body_without_heading(s) + "\nOffen [[S1 bleibt. {: .einordnung}\n", actor="jutta",
                           title=f"Bericht {mark}")
    assert not [p for p in s["articles"].problems("zwei") if p["code"] == "malformed_mark"]
    found = [p for p in s["articles"].problems("drei") if p["code"] == "malformed_mark"]
    assert sorted("title" in p["problem"] for p in found) == [False, True]
    assert [p["position"] for p in found if "title" in p["problem"]] == [None]


def test_a_title_problem_without_a_passage_is_told_in_german_and_without_none(setup, monkeypatch):  # noqa: F811
    from open_intelligence.redaktion.messages import german
    s = setup
    stored_title(s, monkeypatch, TITLE_MARKS["a real quote"], body_without_heading(s), approve=False)
    [problem] = [p for p in s["articles"].problems("zwei") if p["code"] == "malformed_mark"]
    assert german(problem["problem"]).startswith("fehlerhafte Marke: Im Titel steht eine Quellenmarke.")
    with pytest.raises(KnowledgeError) as refused:
        review_and_approve(s, slug="zwei", case="f")
    assert "None" not in str(refused.value) and "None" not in german(str(refused.value))
    assert "Im Titel steht eine Quellenmarke" in german(str(refused.value))
    obstacles = s["exporter"].preflight("zwei", purpose=PURPOSE)["obstacles"]
    assert obstacles and not any("None" in o for o in obstacles)
    assert german("the page would show a source mark in the title (a title is shown as plain text and carries no "
                  "note: cite the source in the text)").startswith("Die Seite würde im Titel eine Quellenmarke zeigen")
