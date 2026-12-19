"""Paket 9 (#207), Korrektur 5: a block quote under the strict rule (owner decision of 19.12.2026).

A page shows a block quote (a Markdown ``>`` passage) as a quotation, in an article and in a case report alike. So it
counts like a passage holding a double quotation mark: every source mark with a shown text of its own in it may only
show a part of its verified quote (``report._within``); a mark with a shown text and no quote (``[[S1|x]]``, a
Vorschrift) is refused there. A version stored before the rule lapses (``malformed_mark``) and is not exported; the
last guard of a released page reads a block quote the same way. Messages name the place only, also in German.

Outside a block quote nothing changes; inside one, marks without a shown text and shown texts that are part of their
quote are kept."""

import pytest

from open_intelligence.cases import report as report_mod
from open_intelligence.knowledge import articles as articles_module
from open_intelligence.knowledge.export import ExportError
from open_intelligence.knowledge.store import KnowledgeError
from open_intelligence.redaktion.messages import german
from test_export import PURPOSE, no_network, review_and_approve, root, rules, setup  # noqa: F401
from test_p9_korrektur2_artikel import FAKE, REAL, add, renderer

BLOCK = report_mod.SHOWN_QUOTE_BLOCK

REFUSED = [
    f"> [[S1|{FAKE}]]",                                   # the verifier's probe (p9vr4-2)
    f"> Er schrieb [[S1|{FAKE}]] und mehr.",
    f'> [[S1 > "{REAL}"|{FAKE}]]',                        # a shown text that is not part of its quote
    f'> [[S1 > "{REAL}"|Positivliste um Aktien]]',        # cut inside a word
    f"> Er sagte:\n> [[S1|{FAKE}]]",                      # over two lines: one block quote
    f"> [[MinStG § 87|{FAKE}]]",                          # a Vorschrift has no quote
    f"> [Link](https://example.org/q) [[S1|{FAKE}]]",
]

KEPT = [
    f'> [[S1 > "{REAL}"]]',                               # no shown text: the page shows the quote
    f'> [[S1 > "{REAL}"|Positivliste]]',                  # a part of its quote
    f'> [[S1 > "{REAL}"|*Positivliste* um Aktienfonds]]',  # emphasis is not seen
    "> Er sagte etwas, siehe [[S1]].",                    # a document mark without a shown text
    "> Ein Satz ohne Marke.",
]


def problems(text: str) -> list[str]:
    return [f for f in articles_module.malformed_marks(text, True) if f.endswith(BLOCK)]


def quoted_text(line: str) -> str:
    """The text of the block quote ``line`` as the reader of blocks gives it."""
    [block] = report_mod.markdown_blocks(line.split("\n"), 1)
    assert block[0] == "quote"
    return block[1]


# -- the rule on its own -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("line", REFUSED)
def test_a_block_quote_holds_every_mark_with_a_shown_text_to_its_quote(line):
    text = quoted_text(line)
    assert not report_mod.quotation_marks_seen(text)          # no double quotation mark: only the block quote asks
    assert report_mod.shown_quote_problems(text, True) and problems(text)
    assert not report_mod.shown_quote_problems(text) and not articles_module.malformed_marks(text)


@pytest.mark.parametrize("line", KEPT)
def test_a_block_quote_keeps_marks_without_a_shown_text_and_parts_of_the_quote(line):
    assert report_mod.shown_quote_problems(quoted_text(line), True) == set()


# -- an article --------------------------------------------------------------------------------------------------------

def refused_block(s, line: str) -> str:
    with pytest.raises(KnowledgeError) as refused_:
        add(s, f"{line} {{: .einordnung}}")
    message = str(refused_.value)
    assert BLOCK in message and "[[" in message
    assert "erfunden" not in message and "Positivliste" not in message and "Aktien" not in message
    return message


@pytest.mark.parametrize("line", REFUSED)
def test_an_article_refuses_such_a_block_quote(setup, line):
    refused_block(setup, line)


@pytest.mark.parametrize("line", KEPT)
def test_an_article_keeps_the_kept_block_quotes(setup, line):
    add(setup, f"{line} {{: .einordnung}}")
    assert not [p for p in setup["articles"].problems("bericht") if p["code"] == "malformed_mark"]


def test_the_same_mark_outside_a_block_quote_is_kept_as_before(setup, tmp_path):
    add(setup, f"Er schrieb [[S1|{FAKE}]] und mehr. {{: .einordnung}}")
    review_and_approve(setup)
    setup["exporter"].export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    assert FAKE in (tmp_path / "out" / "index.html").read_text(encoding="utf-8")


def test_a_kept_block_quote_is_exported(setup, tmp_path):
    add(setup, f'> [[S1 > "{REAL}"|Positivliste]] {{: .einordnung}}')
    review_and_approve(setup)
    setup["exporter"].export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    assert "<blockquote><p>Positivliste<sup>" in (tmp_path / "out" / "index.html").read_text(encoding="utf-8")


@pytest.mark.parametrize("line", [REFUSED[0], REFUSED[4]])
def test_a_version_stored_before_the_rule_lapses_and_is_not_exported(setup, monkeypatch, tmp_path, line):
    s = setup
    with monkeypatch.context() as m:
        m.setattr(articles_module, "shown_quote_problems", lambda *args: set())
        add(s, f"{line} {{: .einordnung}}")
        review_and_approve(s)
        assert s["articles"].approval("bericht")["holds"] is True
    found = [p for p in s["articles"].problems("bericht") if p["code"] == "malformed_mark"]
    assert found and all(FAKE not in p["problem"] for p in found)
    assert any(BLOCK in p["problem"] for p in found)
    assert s["articles"].approval("bericht")["holds"] is False
    with pytest.raises((KnowledgeError, ExportError)):
        s["exporter"].export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    assert not (tmp_path / "out").exists()


def test_the_last_guard_of_a_released_page_reads_a_block_quote_as_quoted(setup, monkeypatch, tmp_path):
    """Saving, the problems and the preflight all passed by (the articles' ``malformed_marks`` switched off): the
    export's own reading of the page still refuses the block quote, without its wording."""
    s = setup
    monkeypatch.setattr(articles_module, "malformed_marks", lambda *args: [])
    add(s, f"> [[S1|{FAKE}]] {{: .einordnung}}")
    review_and_approve(s)
    with pytest.raises(ExportError, match="malformed mark") as refused_:
        s["exporter"].export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    assert FAKE not in str(refused_.value)
    assert not (tmp_path / "out").exists()


# -- a case report -----------------------------------------------------------------------------------------------------

def report_of(text: str) -> report_mod.Report:
    return report_mod.Report(source="bericht.md", title="T", name="t", meta={},
                             blocks=report_mod.markdown_blocks(text.split("\n"), 10), raw=b"")


@pytest.mark.parametrize("line", [line for line in REFUSED if "MinStG" not in line])
def test_a_case_report_refuses_such_a_block_quote(line):
    marks = renderer().marks
    with pytest.raises(report_mod.ReportError) as refused_:
        report_mod.check(report_of(line), marks)
    message = str(refused_.value)
    assert message.startswith("bericht.md, line 10: [[S1") and message.endswith(BLOCK)
    assert FAKE not in message and "Positivliste" not in message


def test_a_mark_inside_the_brackets_of_a_link_in_a_block_quote_is_asked():
    """``token_spans`` reads the mark first, so the page shows it as a mark of the block quote, not in a link."""
    with pytest.raises(report_mod.ReportError, match=BLOCK):
        report_mod.check(report_of(f"> [Text [[S1|{FAKE}]]](https://example.org/q)"), renderer().marks)


@pytest.mark.parametrize("line", [line for line in KEPT])
def test_a_case_report_keeps_the_kept_block_quotes(line):
    report_mod.check(report_of(line), renderer(f"Er sagte, die {REAL} gelte.").marks)


def test_a_case_report_keeps_the_same_mark_outside_a_block_quote():
    report_mod.check(report_of(f"Er schrieb [[S1|{FAKE}]] und mehr."), renderer().marks)


# -- messages ----------------------------------------------------------------------------------------------------------

def test_the_message_names_the_place_never_the_wording_also_in_german():
    found = articles_module.malformed_marks(f'[[S1 > "{REAL}"|{FAKE}]]', True)
    assert found == [f"[[S1 > …]]: {BLOCK}"]
    assert german(found[0]) == ("[[S1 > …]]: Die Passage ist ein Blockzitat, und der angezeigte Text dieser Marke ist "
                                "nicht Teil ihres geprüften Zitats")
    assert articles_module.malformed_marks(f"[[S1|{FAKE}]]", True) == [f"[[S1]]: {BLOCK}"]
    # a block quote with a double quotation mark too: named once, as a block quote
    assert articles_module.malformed_marks(f"„Zitat“ [[S1|{FAKE}]]", True) == [f"[[S1]]: {BLOCK}"]


def test_a_refused_save_is_told_in_german(setup):
    message = refused_block(setup, f"> [[S1|{FAKE}]]")
    assert german(message).startswith("Passage ") and "Blockzitat" in german(message)
