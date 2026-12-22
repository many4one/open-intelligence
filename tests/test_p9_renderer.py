"""Paket 9, step 1 (#207): one renderer for formatted text, and the passages an affected source mark hits.

``cases.report.inline_html`` is the one renderer of formatted text for the reports of a case and the article
pages. It gives what the two closures it replaces gave for every text without a NUL character (the old closure is
kept here as the reference). A NUL of the text is shown as U+FFFD and never stands for a token; the stored text
keeps it. ``export._passages_hit`` finds a source mark however the passage writes it."""

import html
import random
import re

import pytest

from open_intelligence.acquisition.common import LOCAL_FILE
from open_intelligence.cases import report
from open_intelligence.cases.report import Marks, Renderer, Report, emphasis, inline_html, replace_tokens
from open_intelligence.knowledge import articles as articles_module, marks as marks_module
from open_intelligence.knowledge.export import _passages_hit
from test_export import PURPOSE, no_network, review_and_approve, root, rules, setup  # noqa: F401 - fixtures


def old_inline(text: str, render_token) -> str:
    """The closure of ``Exporter._page`` and ``Renderer.inline`` before step 1, kept as the reference."""
    stash = []

    def keep(found):
        stash.append(render_token(found))
        return f"\x00{len(stash) - 1}\x00"
    escaped = html.escape(replace_tokens(text, keep), quote=False)
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
    escaped = emphasis(escaped)
    return re.sub(r"\x00(\d+)\x00", lambda m: stash[int(m.group(1))], escaped)


PIECES = ["[", "]", "[[", "]]", "|", "(", ")", "](", "`", "*", "**", "<", ">", "&", "\"", "'", "\n", " ", "  ",
          "https://e.test/a", "S1", "A7", " > ", "„", "“", "x", "Wort", "{: .einordnung}", "\u200b", "_", "#"]


def texts(count: int, seed: int):
    rng = random.Random(seed)
    for _ in range(count):
        yield "".join(rng.choice(PIECES) for _ in range(rng.randint(0, 24)))


def test_the_one_renderer_gives_what_the_old_closure_gave_for_every_text_without_nul():
    for text in list(texts(4000, 9)) + ["", "**a** *b* [[S1]] `c` [l](https://e.test) [[A1|x]]", "*[[S1]]*"]:
        calls_old, calls_new = [], []

        def old_token(t):
            calls_old.append(t)
            return f"<T{len(calls_old)}:{html.escape(t)}>"

        def new_token(t):
            calls_new.append(t)
            return f"<T{len(calls_new)}:{html.escape(t)}>"
        assert inline_html(text, new_token) == old_inline(text, old_token), repr(text)
        assert calls_new == calls_old          # the same tokens, in the same order


def test_a_report_renders_through_the_one_renderer():
    renderer = Renderer(Report("bericht.md", {}, "T", []), Marks({}, []), "web")
    text = "Ein **fetter** und *schräger* Satz mit `Code` und [Link](https://e.test/x)."
    assert renderer.inline(text, 3) == old_inline(text, lambda t: renderer._token(t, 3))


@pytest.mark.parametrize("text", ["a \x000\x00 b", "[Quelle](https://e.test/q) und \x000\x00", "\x00", "\x001\x00\x000"])
def test_a_nul_in_a_report_is_shown_as_a_replacement_character_and_stands_for_no_token(text):
    renderer = Renderer(Report("bericht.md", {}, "T", []), Marks({}, []), "web")
    shown = renderer.inline(text, 1)      # before step 1: IndexError, or the link shown twice
    assert "\x00" not in shown and shown.count("\ufffd") == text.count("\x00")
    assert shown.count("<a href") == text.count("](")


def test_a_nul_in_an_article_body_does_not_break_the_preview_and_stays_stored(setup):
    s = setup
    body = s["body"] + "\nText \x000\x00 hier [[S1]] und \x001\x00. {: .einordnung}\n"
    s["articles"].save("bericht", body, actor="jutta")
    page = s["exporter"].preview_html("bericht")       # before step 1: IndexError
    assert "\x00" not in page and "Text \ufffd0\ufffd hier" in page and "und \ufffd1\ufffd." in page
    assert s["articles"]._raw_version("bericht")["body"] == body.replace("\r\n", "\n")


def test_the_dead_remains_are_gone():
    assert not hasattr(Report("x", {}, "T", []), "quotes")
    assert [f for f in report.Target.__dataclass_fields__] == ["label", "web", "print"]


# -- the passages an affected source mark hits ----------------------------------------------------------------------

@pytest.mark.parametrize("form", ["[[S1]]", "[[S1|das Papier]]", "[[ S1 ]]", "[[ S1 |das Papier]]"])
def test_a_document_mark_hits_its_passage_however_it_is_written(form):
    body = f"# Kopf\n\nSiehe {form}. {{: .quellenaussage}}\n\nAnderes. {{: .einordnung}}\n"
    _, passages = articles_module.read(body)
    hit = _passages_hit(passages, set(), {"[[S1]]"}, set(), articles_module.passage_parts(body))
    assert [(p["position"], p["marks"]) for p in hit] == [(2, ["[[S1]]"])]


def test_a_quote_mark_with_doubled_spaces_hits_its_passage():
    body = '# Kopf\n\nSiehe [[S1 > "Positivliste um  Aktienfonds"]]. {: .quellenaussage}\n'
    [spec] = marks_module.specs(body)
    _, passages = articles_module.read(body)
    hit = _passages_hit(passages, set(), {f"[[{spec}]]"}, set(), articles_module.passage_parts(body))
    assert [p["position"] for p in hit] == [2]


def test_a_mark_named_with_other_white_space_hits_its_passage():
    """A quote is found whatever its white space (``quote_pattern``): a manifest that names the mark with single
    spaces still hits the passage that writes it with doubled ones, and the other way round."""
    for written, named in (("Positivliste um  Aktienfonds", "Positivliste um Aktienfonds"),
                           ("Positivliste um Aktienfonds", "Positivliste  um Aktienfonds")):
        body = f'# Kopf\n\nSiehe [[S1 > "{written}"]]. {{: .quellenaussage}}\n'
        _, passages = articles_module.read(body)
        mark = f'[[S1 > "{named}"]]'
        hit = _passages_hit(passages, set(), {mark}, set(), articles_module.passage_parts(body))
        assert [(p["position"], p["marks"]) for p in hit] == [(2, [mark])]


def test_an_article_page_renders_through_the_one_renderer(setup):
    s = setup
    s["articles"].save("bericht", s["body"] + "\nEin **fetter** und *schräger* Satz mit `Code`. {: .einordnung}\n",
                       actor="jutta")
    page = s["exporter"].preview_html("bericht")
    assert "Ein <strong>fetter</strong> und <em>schräger</em> Satz mit <code>Code</code>." in page


def test_a_mark_in_a_table_cell_is_read_cell_by_cell_and_a_hidden_passage_is_never_read():
    body = "# Kopf\n\n| Wer | Quelle |\n|---|---|\n| Verband | [[S1|Papier]] |\n\nDanach [[S1]]. {: .einordnung}\n"
    _, passages = articles_module.read(body)
    parts = articles_module.passage_parts(body)
    assert len(parts) == len(passages) and parts[2] == ["Verband", "[[S1|Papier]]"]
    hit = _passages_hit(passages, set(), {"[[S1]]"}, set(), parts)
    assert [p["position"] for p in hit] == [3, 4]
    hidden = [{**p, "text": None} if p["position"] == 3 else p for p in passages]
    assert [p["position"] for p in _passages_hit(hidden, set(), {"[[S1]]"}, set(), parts)] == [4]
    # what was found before stays found (the text as written), also without the parts
    assert [p["position"] for p in _passages_hit(passages, set(), {"[[S1]]"}, set())] == [4]


def test_an_export_names_the_passage_whose_document_mark_has_a_shown_text(setup, rules, tmp_path):
    s = setup
    body = s["body"].replace("In seiner Stellungnahme [[S1]] heißt es: [[S1 > \"Positivliste um Aktienfonds\"]]. ",
                             "Die Stellungnahme [[S1|des Verbands]] ist eindeutig. ")
    s["articles"].save("bericht", body, actor="jutta")
    review_and_approve(s)
    s["exporter"].export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    position = next(p["position"] for p in s["articles"].passages("bericht") if "[[S1|" in p["text"])
    del rules.table[LOCAL_FILE]          # no current rules known for the statement: it may not be passed on now
    [row] = s["exporter"].exports("bericht")
    assert not row["holds"]
    assert position in {p["position"] for p in row["passages"]}     # before step 1: not named
