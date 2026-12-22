"""Paket 9 (#207), Korrektur 2, the article world and the reports of a case: what the check of Korrektur 1 found open.

- D7 (owner decision 7): quotation marks of the text around a mark with a shown text are read as a reader sees
  them, past emphasis, strike-through and white space, and with more text or more marks inside them
  (``cases.report.shown_quote_problems``), in a passage and in a report;
- each double quotation mark of ``QUOTATION_MARKS`` on its own, a mark quoted only after it, a part of the quote cut
  inside a word at its end;
- the German form of the label of a Vorschrift in a message;
- a mark no check reads as a place is named ``[[…]]`` in a message, never with its wording (owner decision 17)."""

import json

import pytest

from open_intelligence.cases import report as report_mod
from open_intelligence.knowledge import articles as articles_module, marks as marks_module
from open_intelligence.knowledge.articles import malformed_marks
from open_intelligence.knowledge.export import ExportError
from open_intelligence.knowledge.store import KnowledgeError
from open_intelligence.redaktion.messages import german
from test_export import PURPOSE, no_network, review_and_approve, root, rules, setup  # noqa: F401
from test_p9_hostile_article import H, hide

REAL = "Positivliste um Aktienfonds"           # a quote the statement S1 holds
FAKE = "frei erfundener Wortlaut"


def add(s, line: str):
    return s["articles"].save("bericht", s["body"] + f"\n{line}\n", actor="jutta")


def quote_problem(text: str) -> bool:
    return any(f.endswith(report_mod.SHOWN_QUOTE) for f in malformed_marks(text))


def renderer(source_text=f"Die {REAL}."):
    marks = report_mod.Marks({}, [{"key": "S1", "sha256": "0" * 64, "text": source_text, "label": "Stellungnahme"}])
    item = report_mod.Report(source="bericht.md", title="T", name="t", meta={}, blocks=[], raw=b"")
    return report_mod.Renderer(item, marks, "web")


# -- quotation marks around a mark, past what a reader does not see ----------------------------------------------------

AROUND_REFUSED = [
    f"„**[[S1|{FAKE}]]**“",                                     # strong emphasis between
    f"„*[[S1|{FAKE}]]*“",                                       # emphasis between
    f"„_[[S1|{FAKE}]]_“",
    f"„~~[[S1|{FAKE}]]~~“",                                     # strike-through between
    f"„ [[S1|{FAKE}]] “",                                       # white space between
    f"„ ** [[S1|{FAKE}]] ** “",
    "„[[S1|frei erfundener]] [[S1|Wortlaut]]“",                 # two marks in one pair
    f"„frei erfundener [[S1|Wortlaut]]“",                       # more text in the pair
    f"„[[S1|frei erfundener]] Wortlaut“",
    f"„frei erfundener [[S1|Wortlaut]]",                        # an opening mark without a partner
    f'„Positivliste um [[S1 > "{REAL}"|Aktien]]“',               # the whole cut inside a word of the quote
    f'„[[S1 > "{REAL}"|Positivliste]] [[S1|{FAKE}]]“',            # one of two marks without a quote
    f"„[[S1]] [[S1|{FAKE}]]“",                                   # a mark without a shown text beside it
    # the strict rule of 19.12.2026: a quotation mark anywhere is enough, where it stands is not read
    f'„{REAL}“ [[S1 > "{REAL}"|so der Verband]]',                  # the mark after the pair
    f"[[S1|{FAKE}]]“ und weiter",                                 # quoted only after the mark (X10)
    f"[[S1|{FAKE}]] „und weiter",                                 # opened only after the mark
    f"„Zitat“ [[S1|{FAKE}]] „Zitat“",                             # between two pairs, in none
    f"`„` [[S1|{FAKE}]] `“`",                                    # quotation marks in code spans count too
]


@pytest.mark.parametrize("text", AROUND_REFUSED)
def test_quotation_marks_around_a_mark_past_what_a_reader_does_not_see_are_refused(setup, text):
    assert quote_problem(f"Er schrieb {text}.")
    with pytest.raises(KnowledgeError) as refused_:
        add(setup, f"Er schrieb {text}. {{: .einordnung}}")
    assert "erfunden" not in str(refused_.value) and "Wortlaut" not in str(refused_.value)


@pytest.mark.parametrize("text", [
    f'„**[[S1 > "{REAL}"|{REAL}]]**“',                            # emphasis around the quote itself
    f'„ [[S1 > "{REAL}"|{REAL}]] “',
    f'„_[[S1 > "{REAL}"|{REAL}]]_“', f'„~~[[S1 > "{REAL}"|{REAL}]]~~“',
    f'„[[S1 > "Positivliste um"]] [[S1 > "{REAL}"|Aktienfonds]]“',  # a mark without a shown text shows its quote
    f'„[Positivliste](https://example.org/q) um [[S1 > "{REAL}"|Aktienfonds]]“',
    f'„Positivliste [[S1 > "{REAL}"|um Aktienfonds]]“',            # the text in the pair is part of the quote
    f'„*Positivliste* um [[S1 > "{REAL}"|Aktienfonds]]“',
    f'„[[S1 > "{REAL}"|Positivliste]] [[S1 > "{REAL}"|um Aktienfonds]]“',
    f"„Zitat [[S1]] und mehr“",                                   # no shown text: not asked (README limit)
    # text outside the marks is not read by the strict rule of 19.12.2026 (README limit)
    f'„{FAKE} [[S1 > "{REAL}"|Positivliste]]“',
    f'„[[S1]] [[S1 > "{REAL}"|Positivliste]]“',
    f'„[frei erfunden](https://example.org/q) [[S1 > "{REAL}"|Positivliste]]“',
    f'„`frei erfunden` [[S1 > "{REAL}"|Positivliste]]“',
])
def test_what_stands_outside_quotation_marks_or_is_the_quote_is_kept(text):
    assert not quote_problem(f"Er schrieb {text}.")


def test_a_passage_quoted_around_its_mark_exports_as_before(setup, tmp_path):
    s = setup
    add(s, f'Sie nennt es „Positivliste [[S1 > "{REAL}"|um Aktienfonds]]“. {{: .quellenaussage}}')
    review_and_approve(s)
    s["exporter"].export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    assert "„Positivliste um Aktienfonds" in (tmp_path / "out" / "index.html").read_text(encoding="utf-8")


def test_emphasis_between_quotation_and_mark_stored_before_the_rule_lapses_and_is_not_exported(setup, monkeypatch,
                                                                                               tmp_path):
    s = setup
    with monkeypatch.context() as m:
        m.setattr(articles_module, "shown_quote_problems", lambda *args: set())
        add(s, f"Er schrieb „**[[S1|{FAKE}]]**“. {{: .einordnung}}")
        review_and_approve(s)
        assert s["articles"].approval("bericht")["holds"] is True
    assert s["articles"].approval("bericht")["holds"] is False
    with pytest.raises((KnowledgeError, ExportError)):
        s["exporter"].export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("text", [f"Er schrieb {t}." for t in AROUND_REFUSED])
def test_a_report_refuses_what_a_passage_refuses(text):
    with pytest.raises(report_mod.ReportError) as refused_:
        renderer().inline(text, 7)
    assert str(refused_.value).startswith("bericht.md, line 7: [[S1") and "erfunden" not in str(refused_.value)


def test_a_report_keeps_a_quote_in_quotation_marks_with_emphasis():
    html = renderer().inline(f'Er schrieb „**[[S1 > "{REAL}"|{REAL}]]**“.', 7)
    assert REAL in html


# -- each double quotation mark on its own -----------------------------------------------------------------------------

# written out here, not taken from the module: a sign taken out of ``QUOTATION_MARKS`` must make a test fail
SIGNS = ('"\u00ab\u00bb\u201c\u201d\u201e\u201f\u275d\u275e\u2760\u2e42\u301d\u301e\u301f\uff02'
         '\U0001f676\U0001f677\U0001f678')


@pytest.mark.parametrize("sign", list(SIGNS), ids=[f"U+{ord(c):04X}" for c in SIGNS])
def test_each_quotation_mark_on_its_own_is_read(sign):
    assert quote_problem(f"Siehe [[S1|{sign}{FAKE}{sign}]].")                 # in the shown text
    assert quote_problem(f"Siehe {sign}[[S1|{FAKE}]]{sign}.")                 # around the mark
    assert quote_problem(f"Siehe [[S1|{FAKE}{sign}]].")                       # one alone in the shown text
    assert quote_problem(f"Ein {sign} weit vorn. Siehe [[S1|{FAKE}]].")        # one alone anywhere in the passage
    assert not quote_problem(f"Ein Text weit vorn. Siehe [[S1|{FAKE}]].")
    assert not quote_problem(f'Siehe [[S1 > "{REAL}"|{sign}Positivliste{sign}]].')
    assert not quote_problem(f'Siehe {sign}[[S1 > "{REAL}"|{REAL}]]{sign}.')


def test_the_set_of_quotation_marks_is_the_one_the_readme_names():
    assert report_mod.QUOTATION_MARKS == frozenset(SIGNS)


# -- a part of the quote cut inside a word (X15) -----------------------------------------------------------------------

@pytest.mark.parametrize("shown", ["„Positivliste um Aktien“", "„liste um Aktienfonds“", "„sitivliste“"])
def test_a_part_of_the_quote_cut_inside_a_word_at_either_end_is_refused(shown):
    assert quote_problem(f'Siehe [[S1 > "{REAL}"|{shown}]].')


@pytest.mark.parametrize("shown", ["„Positivliste um“", "„um Aktienfonds“", f"„{REAL}“"])
def test_a_part_of_the_quote_from_word_to_word_is_kept(shown):
    assert not quote_problem(f'Siehe [[S1 > "{REAL}"|{shown}]].')


# -- the German form of the label of a Vorschrift (X8) -----------------------------------------------------------------

def test_the_label_of_a_vorschrift_is_named_in_german(setup, monkeypatch):
    s = setup
    review_and_approve(s)
    hide(s)
    original = marks_module.resolve

    def a_vorschrift(knowledge, body, case):
        found, obstacles = original(knowledge, body, case)
        provision = next(e for e in found.values() if e["kind"] == "provision")
        return {"§ 1": {**provision, "label": f"§ 1 {H}"}}, obstacles
    monkeypatch.setattr(marks_module, "resolve", a_vorschrift)
    obstacles = s["exporter"].preflight("bericht", purpose=PURPOSE)["obstacles"]
    named = [o for o in obstacles if o.startswith("the label of the Vorschrift [[§ 1]] repeats")]
    assert named and all(german(o).startswith("Die Bezeichnung der Vorschrift [[§ 1]] ") for o in named)
    assert H not in json.dumps([german(o) for o in obstacles], ensure_ascii=False)


@pytest.mark.parametrize("hidden_first", [True, False])
def test_two_vorschriften_named_alike_in_messages_keep_their_own_labels(setup, monkeypatch, hidden_first):
    """Two Vorschrift marks a message names ``[[…]]`` (no place form): each label is still checked."""
    s = setup
    review_and_approve(s)
    hide(s)
    original = marks_module.resolve

    def two(knowledge, body, case):
        found, obstacles = original(knowledge, body, case)
        provision = next(e for e in found.values() if e["kind"] == "provision")
        labels = [f"Vorschrift {H}", "Vorschrift ohne Verborgenes"]
        labels = labels if hidden_first else labels[::-1]
        return {"Erste Vorschrift": {**provision, "label": labels[0]},
                "Zweite Vorschrift": {**provision, "label": labels[1]}}, obstacles
    monkeypatch.setattr(marks_module, "resolve", two)
    obstacles = s["exporter"].preflight("bericht", purpose=PURPOSE)["obstacles"]
    name = "the label of the Vorschrift [[…]]" + ("" if hidden_first else " (2)")
    named = [o for o in obstacles if o.startswith(f"{name} repeats")]
    assert named and "Erste" not in json.dumps(obstacles) and H not in json.dumps(obstacles, ensure_ascii=False)
    assert all(german(o).startswith(f"Die Bezeichnung der Vorschrift {name[28:]} ") for o in named)


# -- a mark no check reads as a place is named [[…]] -------------------------------------------------------------------

@pytest.mark.parametrize("spec, place", [
    (f"S1 „{FAKE}“", "[[…]]"), (f'S1 "{FAKE}"', "[[…]]"), (FAKE, "[[…]]"), ("S1 frei", "[[…]]"),
    ("MinStG § 87", "[[MinStG § 87]]"), ("§ 1", "[[§ 1]]"), ("§ 3 Abs. 2 KAGB", "[[§ 3 Abs. 2 KAGB]]"),
    ("S1", "[[S1]]"), ("MinStG", "[[MinStG]]"), ("§ " + "x" * 40 + " 1", "[[…]]"),
    ("§ frei erfundener Wortlaut", "[[…]]"), ("Absatz 3 frei erfunden", "[[…]]"), ("Anlage 3", "[[Anlage 3]]"),
    ("Anlage frei erfunden", "[[…]]"),
])
def test_a_mark_is_named_by_its_place_or_as_dots(spec, place):
    assert report_mod.mark_place(spec) == place


@pytest.mark.parametrize("mark", [f"[[S1 „{FAKE}“]]", f'[[S1 "{FAKE}"]]', f"[[{FAKE}]]"])
def test_an_unknown_mark_is_refused_without_its_wording(setup, mark):
    s = setup
    add(s, f"Es heißt {mark}. {{: .einordnung}}")
    _, obstacles = marks_module.resolve(s["knowledge"], s["articles"]._raw_version("bericht", None)["body"], "f")
    assert any(o.startswith("[[…]]: unknown mark") for o in obstacles) and "erfunden" not in json.dumps(obstacles)
    with pytest.raises(report_mod.ReportError) as refused_:
        renderer().inline(f"Es heißt {mark}.", 2)
    assert "unknown mark [[…]]" in str(refused_.value) and "erfunden" not in str(refused_.value)
