"""Paket 9 (#207), Korrektur 1, the article world: what the checks of stages 1 to 4 found open.

- ``[[`` kept apart by invisible characters in the label of a link and right after the first bracket of a mark (the
  mutants m9 and m1 of the check of stage 4 survived every test);
- a shown text in quotation marks (owner decision 7, D7): every double quotation mark, one left without a partner, an
  empty pair, a part of the quote cut inside a word, and quotation marks right around a mark with a shown text;
- messages of a mark that holds ``>`` name its key, never what follows;
- the labels and the purpose of an export compared with the wording of the shares the version cites or rests on, in
  the preflight and in the last check; one label per Vorschrift mark;
- a purpose that may not be shown is named ``[gesperrt]`` by the protection decision of an article and a collection,
  and in a collection's approvals lapsed by an erasure; the last check of a collection export asks its fields first;
- every field beside the text against ``[[`` with each of five invisible characters, and hidden wording written with
  decomposed umlauts, Markdown inside or doubled spaces, on every way out of an article."""

import json
import unicodedata

import pytest

from open_intelligence.cases import report as report_mod
from open_intelligence.knowledge import articles as articles_module, collections as collections_module
from open_intelligence.knowledge import marks as marks_module, shared
from open_intelligence.knowledge.articles import HIDDEN, LINK_LABEL_MARK, malformed_marks
from open_intelligence.knowledge.collections import Collections
from open_intelligence.knowledge.export import ExportError, Exporter
from open_intelligence.knowledge.store import KnowledgeError
from test_export import AUTHORITY, PURPOSE, no_network, review_and_approve, root, rules, setup  # noqa: F401
from test_p9_hostile_article import H, INVISIBLE, WAYS, carries, hide, labelled, refused, way_collection

REAL = "Positivliste um Aktienfonds"           # a quote the statement S1 holds
SHARED_WORDING = "Die geteilte Aussage über die Positivliste der Fonds hat genug Zeichen."
VARIANTS = {   # hidden wording H as a person may type it again: the one rule compares them as H (Paket 2c)
    "decomposed umlauts": unicodedata.normalize("NFD", H),
    "markdown inside": H.replace("geheimen Vermerk", "**geheimen Vermerk**"),
    "doubled spaces": H.replace(" ", "  "),
}


def dump(x) -> str:
    return json.dumps(x, ensure_ascii=False, default=str)


def add(s, line: str):
    return s["articles"].save("bericht", s["body"] + f"\n{line}\n", actor="jutta")


def no_variant(outputs) -> bool:
    return carries(outputs) == [] and all(carries(outputs, v) == [] for v in VARIANTS.values())


# -- '[[' kept apart by invisible characters (mutants m9, m1) ---------------------------------------------------------

@pytest.mark.parametrize("invisible", INVISIBLE)
def test_a_link_label_with_invisible_characters_between_two_brackets_is_refused(setup, invisible):
    line = f"Dort [a [{invisible}[S1](https://example.org/q) hier. {{: .einordnung}}"
    assert LINK_LABEL_MARK in malformed_marks(line)
    with pytest.raises(KnowledgeError, match="label of a link"):
        add(setup, line)


@pytest.mark.parametrize("mark", ["[[\u200b[S1]]", f'[[\u200b[S1 > "{REAL}"]]', "[[\u00ad[S1|so]]"])
def test_an_invisible_character_after_the_first_two_brackets_is_a_third_bracket(setup, mark):
    assert "a mark inside a mark or with three brackets" in malformed_marks(f"Dort {mark} hier.")
    with pytest.raises(KnowledgeError) as refused_:
        add(setup, f"Dort {mark} hier. {{: .einordnung}}")
    assert REAL not in str(refused_.value) and "three brackets" in str(refused_.value)


# -- a shown text in quotation marks (D7) ------------------------------------------------------------------------------

REFUSED_MARKS = [
    "[[S1|\uff02frei erfundener Wortlaut\uff02]]",                # fullwidth
    "[[S1|\u201ffrei erfundener Wortlaut\u201d]]",                # ‟ … ”
    "[[S1|\u301dfrei erfundener Wortlaut\u301e]]",                # 〝 … 〞
    "[[S1|\u301dfrei erfundener Wortlaut\u301f]]",                # 〝 … 〟
    "[[S1|«frei erfundener Wortlaut»]]",
    "[[S1|\u275dfrei erfundener Wortlaut\u275e]]",                # ❝ … ❞
    "[[S1|„frei erfundener Wortlaut]]",                          # no closing mark
    "[[S1|frei erfundener Wortlaut“]]",                          # no opening mark
    "[[S1|„ “]]",                                                # an empty pair (mutant m8)
    f'[[S1 > "{REAL}"|„ “]]',
    f'[[S1 > "{REAL}"|„liste um Aktien“]]',                          # cut inside a word
    f'[[S1 > "{REAL}"|„Positivliste“ und „frei erfunden“]]',     # the second pair is outside
]


@pytest.mark.parametrize("mark", REFUSED_MARKS)
def test_a_shown_text_in_any_double_quotation_marks_outside_the_quote_is_refused(setup, mark):
    found = malformed_marks(f"Siehe {mark}.")
    assert any(f.endswith(report_mod.SHOWN_QUOTE) for f in found)
    with pytest.raises(KnowledgeError) as refused_:
        add(setup, f"Siehe {mark}. {{: .einordnung}}")
    assert "frei erfunden" not in str(refused_.value)


@pytest.mark.parametrize("text", ["„[[S1|frei erfundener Wortlaut]]“", "\u201e[[S1|Stellungnahme]]\u201c",
                                  "\"[[S1|frei erfunden]]\"", f'„[[S1 > "{REAL}"|so der Verband]]“'])
def test_quotation_marks_right_around_a_mark_with_a_shown_text_outside_its_quote_are_refused(setup, text):
    assert any(f.endswith(report_mod.SHOWN_QUOTE) for f in malformed_marks(f"Er schrieb {text}."))
    with pytest.raises(KnowledgeError):
        add(setup, f"Er schrieb {text}. {{: .einordnung}}")


@pytest.mark.parametrize("text", [
    f'„[[S1 > "{REAL}"|Positivliste um Aktienfonds]]“',      # the shown text is the quote
    "„[[S1]]“",                                             # no shown text: the page shows the label (README limit)
    "[[S1|‹Stellungnahme›]]", "[[S1|‚Stellungnahme‘]]",       # single quotation marks are not read (README limit)
    f'[[S1 > "{REAL}"|„Positivliste“]]', "[[S1|die Stellungnahme]]",
])
def test_what_is_no_shown_text_in_quotation_marks_outside_the_quote_is_kept(text):
    assert not any(f.endswith(report_mod.SHOWN_QUOTE) for f in malformed_marks(f"Er schrieb {text}."))


def test_a_report_refuses_quotation_marks_right_around_a_mark_as_a_passage_does():
    marks = report_mod.Marks({}, [{"key": "S1", "sha256": "0" * 64, "text": f"Die {REAL}.", "label": "Stellungnahme"}])
    item = report_mod.Report(source="bericht.md", title="T", name="t", meta={}, blocks=[], raw=b"")
    renderer = report_mod.Renderer(item, marks, "web")
    renderer.inline(f'Er schrieb „[[S1 > "{REAL}"|{REAL}]]“.', 4)
    for text in ("Er schrieb „[[S1|frei erfundener Wortlaut]]“.", "Er schrieb [[S1|\uff02frei erfunden\uff02]]."):
        with pytest.raises(report_mod.ReportError) as refused_:
            renderer.inline(text, 4)
        assert str(refused_.value).startswith("bericht.md, line 4: [[S1]]: ") and "frei" not in str(refused_.value)


# -- messages name the key of a mark that holds '>', never what follows ------------------------------------------------

@pytest.mark.parametrize("spec, place", [
    ("S1 > »frei erfundener Wortlaut«", "[[S1 > …]]"), ("S1 > 'frei erfundener Wortlaut'", "[[S1 > …]]"),
    ("S1 > frei erfundener Wortlaut", "[[S1 > …]]"), (' S1  >  "frei"', "[[S1 > …]]"),
    ("frei erfundener Wortlaut > S1", "[[… > …]]"), ("MinStG § 87", "[[MinStG § 87]]"), ("S1", "[[S1]]"),
])
def test_a_mark_that_holds_a_quote_sign_is_named_by_its_key(spec, place):
    assert report_mod.mark_place(spec) == place


def test_an_unknown_quote_mark_is_refused_without_its_wording(setup):
    s = setup
    add(s, "Es heißt [[S1 > »frei erfundener Wortlaut«]]. {: .quellenaussage}")
    _, obstacles = marks_module.resolve(s["knowledge"], s["articles"]._raw_version("bericht", None)["body"], "f")
    assert obstacles and "frei erfundener" not in dump(obstacles)
    assert any(o.startswith("[[S1 > …]]: unknown mark") for o in obstacles)
    problems = s["articles"].problems("bericht")
    assert "frei erfundener" not in dump(problems)


# -- labels and purpose against the wording of the shares the version cites or rests on --------------------------------

def _shares(monkeypatch, wording=SHARED_WORDING):
    monkeypatch.setattr(articles_module.Articles, "_shares_of", lambda self, passages: ["u1"] if passages else [])
    monkeypatch.setattr(shared, "wording", lambda ctx, authority, uids: [("u1", wording)])


def test_a_case_label_that_repeats_the_wording_of_a_share_holds_the_export(root, rules, tmp_path, monkeypatch):
    s = labelled(root, rules, f"Verband: {SHARED_WORDING}")
    review_and_approve(s)
    _shares(monkeypatch)
    obstacles = s["exporter"].preflight("bericht", purpose=PURPOSE)["obstacles"]
    assert "the label of case document S1 repeats the wording of the shared claim of share u1; correct it with " \
           "'case correct'" in obstacles
    with pytest.raises(ExportError):
        s["exporter"].export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    assert not (tmp_path / "out").exists()


def test_the_last_check_compares_the_labels_with_the_shares_read_then(root, rules, tmp_path, monkeypatch):
    s = labelled(root, rules, f"Verband: {SHARED_WORDING}")
    review_and_approve(s)
    monkeypatch.setattr(articles_module.Articles, "_shares_of", lambda self, passages: ["u1"] if passages else [])
    monkeypatch.setattr(shared, "wording", lambda ctx, authority, uids: [("u1", "Etwas ganz anderes mit genug Text.")])
    original = Exporter.preflight

    def preflight_then_shared(self, *args, **kwargs):
        check = original(self, *args, **kwargs)
        monkeypatch.setattr(shared, "wording", lambda ctx, authority, uids: [("u1", SHARED_WORDING)])
        return check
    monkeypatch.setattr(Exporter, "preflight", preflight_then_shared)
    with pytest.raises(ExportError) as refused_:
        s["exporter"].export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    assert any("the label of case document S1 repeats the wording of the shared claim of share u1" in o
               for o in refused_.value.obstacles)
    assert not (tmp_path / "out").exists() and s["exporter"].exports("bericht") == []


def test_a_purpose_that_repeats_the_wording_of_a_share_is_named_and_hidden_in_the_preflight(setup, monkeypatch):
    s = setup
    purpose = f"Weitergabe: {SHARED_WORDING}"
    review_and_approve(s, purpose=purpose)
    _shares(monkeypatch)
    obstacles = s["exporter"].preflight("bericht", purpose=purpose)["obstacles"]
    assert "the purpose repeats the wording of the shared claim of share u1" in obstacles


def test_every_vorschrift_a_mark_names_has_its_own_label_checked(setup, monkeypatch):
    s = setup
    review_and_approve(s)
    hide(s)
    original = marks_module.resolve

    def two_vorschriften(knowledge, body, case):
        found, obstacles = original(knowledge, body, case)
        provision = next(e for e in found.values() if e["kind"] == "provision")
        named = {spec: e for spec, e in found.items() if e["kind"] != "provision"}
        named["§ 1"] = {**provision, "label": f"§ 1 {H}"}          # the hidden one first …
        named["§ 9"] = {**provision, "label": "§ 9"}               # … and one without anything hidden after it
        return named, obstacles
    monkeypatch.setattr(marks_module, "resolve", two_vorschriften)
    obstacles = s["exporter"].preflight("bericht", purpose=PURPOSE)["obstacles"]
    assert any(o.startswith("the label of the Vorschrift [[§ 1]] repeats") for o in obstacles)
    assert H not in dump(obstacles)


# -- the collection: its fields against the shares, first in the last check, and its subject ----------------------------

def _collection(s, title="Sammlung", purpose=PURPOSE):
    review_and_approve(s, purpose=purpose)
    c = Collections(s["articles"])
    c.create("sammlung", title=title, kind="dossier", actor="jutta")
    c.save("sammlung", [("bericht", None)], actor="jutta")
    c.approve("sammlung", purpose=purpose, actor="anna")
    return c


def test_a_collection_title_that_repeats_the_wording_of_a_share_of_a_part_is_refused(setup, tmp_path, monkeypatch):
    s = setup
    c = _collection(s, title=f"Sammlung: {SHARED_WORDING}")
    _shares(monkeypatch)
    check = c.preflight("sammlung", purpose=PURPOSE)
    assert "the title of the collection repeats the wording of the shared claim of share u1" in check["obstacles"]
    with pytest.raises((ExportError, KnowledgeError)):
        c.export("sammlung", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    assert not (tmp_path / "out").exists()


def test_the_decision_on_a_collection_compares_its_title_with_the_shares_on_its_own(setup, tmp_path, monkeypatch):
    s = setup
    c = _collection(s, title=f"Sammlung: {SHARED_WORDING}")
    _shares(monkeypatch)
    monkeypatch.setattr(Collections, "_field_obstacles", lambda self, *args, **kwargs: [])
    with pytest.raises(ExportError) as refused_:
        c.export("sammlung", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    assert any("the title of the collection repeats the wording of the shared claim of share u1" in o
               for o in refused_.value.obstacles)
    assert c.exports("sammlung") == [] and not (tmp_path / "out").exists()


def test_the_last_check_of_a_collection_export_asks_its_fields_before_its_parts(setup, tmp_path, monkeypatch):
    """A purpose hidden while the export is made is named by no message of the last check."""
    s = setup
    purpose = f"Weitergabe: {H}"
    c = _collection(s, purpose=purpose)
    original = Collections.preflight

    def preflight_then_hidden(self, *args, **kwargs):
        check = original(self, *args, **kwargs)
        hide(s)
        return check
    monkeypatch.setattr(Collections, "preflight", preflight_then_hidden)
    monkeypatch.setattr(Collections, "_parts_now",
                        lambda self, version, p: f"part 1: the article version is not approved for {p!r} now")
    with pytest.raises(ExportError) as refused_:
        c.export("sammlung", tmp_path / "out", purpose=purpose, actor="jutta")
    assert H not in dump(refused_.value.obstacles) and "the purpose repeats" in dump(refused_.value.obstacles)


def test_the_decision_names_a_hidden_purpose_that_was_never_approved_as_gesperrt(setup):
    s = setup
    c = _collection(s)
    hide(s)
    purpose = f"Weitergabe: {H}"
    article = s["articles"].output_subject("bericht", purpose=purpose)
    article.shown()
    facts = article.facts(s["ctx"], AUTHORITY)
    assert f"version 1 of bericht is not approved for {HIDDEN!r}" in facts.obstacles and H not in dump(facts.obstacles)
    collection = c.output_subject("sammlung", purpose=purpose)
    collection.part(1).shown()
    facts = collection.facts(s["ctx"], AUTHORITY)
    assert f"the collection version is not approved for {HIDDEN!r}" in facts.obstacles
    assert H not in dump(facts.obstacles)


def test_an_approval_of_a_collection_lapsed_by_an_erasure_names_a_hidden_purpose_nowhere(setup, monkeypatch):
    """Mutant m3 of the check of stage 4: the mask of ``lapsed_approvals`` in ``Collections.version``."""
    s = setup
    purpose = f"Weitergabe: {H}"
    c = _collection(s, purpose=purpose)
    monkeypatch.setattr(collections_module.erasure, "erased_since",
                        lambda db, keys, since: [{"cause": "deletion", "at": "2026-12-18"}])
    assert [a["purpose"] for a in c.version("sammlung")["lapsed_approvals"]] == [purpose]
    hide(s)
    version = c.version("sammlung")
    assert [a["purpose"] for a in version["lapsed_approvals"]] == [HIDDEN]
    assert H not in dump({"version": version, "versions": c.versions("sammlung"), "approval": c.approval("sammlung")})


# -- '[[' with each of five invisible characters in every field beside the text ----------------------------------------

@pytest.mark.parametrize("way", sorted(WAYS))
@pytest.mark.parametrize("invisible", INVISIBLE)
def test_brackets_kept_apart_in_the_tools_are_refused_and_reach_no_way_out(setup, tmp_path, way, invisible):
    s = setup
    tools = f"Claude [{invisible}[S1]]"
    with pytest.raises(KnowledgeError, match="the tools entry holds \\[\\["):
        s["articles"].save("bericht", s["body"], actor="jutta", tools=tools)
    assert carries(WAYS[way](s, tmp_path), tools) == []


@pytest.mark.parametrize("invisible", INVISIBLE)
def test_brackets_kept_apart_in_a_title_beside_the_text_reach_no_collection(setup, tmp_path, invisible):
    s = setup
    title = f"Titel [{invisible}[S1]] x"
    with pytest.raises(KnowledgeError):
        s["articles"].save("bericht", s["body"].split("\n", 2)[2], actor="jutta", title=title)
    assert carries(way_collection(s, tmp_path), title) == []


@pytest.mark.parametrize("invisible", INVISIBLE)
def test_brackets_kept_apart_in_a_purpose_or_a_collection_field_are_refused(setup, invisible):
    s = setup
    field = f"Zweck [{invisible}[S1]]"
    with pytest.raises(KnowledgeError, match="the purpose holds \\[\\["):
        review_and_approve(s, purpose=field)
    review_and_approve(s)
    c = Collections(s["articles"])
    with pytest.raises(KnowledgeError, match="the title of the collection holds \\[\\["):
        c.create("sammlung", title=field, kind="dossier", actor="jutta")
    c.create("sammlung", title="Sammlung", kind="dossier", actor="jutta")
    with pytest.raises(KnowledgeError, match="the title of the collection holds \\[\\["):
        c.save("sammlung", [("bericht", None)], actor="jutta", title=field)
    c.save("sammlung", [("bericht", None)], actor="jutta")
    with pytest.raises(KnowledgeError, match="the purpose holds \\[\\["):
        c.approve("sammlung", purpose=field, actor="anna")


# -- hidden wording written otherwise, typed before it was hidden --------------------------------------------------------

@pytest.mark.parametrize("way", sorted(WAYS))
@pytest.mark.parametrize("variant", sorted(VARIANTS))
def test_hidden_wording_written_otherwise_in_the_tools_reaches_no_way_out(setup, tmp_path, way, variant):
    s = setup
    s["articles"].save("bericht", s["body"], actor="jutta", tools=VARIANTS[variant])
    hide(s)
    assert no_variant(WAYS[way](s, tmp_path))
    with pytest.raises(KnowledgeError):                 # and typed again now: refused where it is typed
        s["articles"].save("bericht", s["body"] + "\nNeu. {: .einordnung}\n", actor="jutta",
                           tools=VARIANTS[variant] + " ")


@pytest.mark.parametrize("way", ["E", "C"])
@pytest.mark.parametrize("variant", sorted(VARIANTS))
def test_hidden_wording_written_otherwise_as_a_purpose_reaches_no_way_out(setup, tmp_path, way, variant):
    s = setup
    purpose = f"Weitergabe: {VARIANTS[variant]}"
    review_and_approve(s, purpose=purpose)
    hide(s)
    assert s["articles"].approval("bericht")["holds"] is False
    assert no_variant(WAYS[way](s, tmp_path, purpose=purpose, approve=False))


@pytest.mark.parametrize("variant", sorted(VARIANTS))
def test_hidden_wording_written_otherwise_as_a_collection_title_reaches_no_collection(setup, tmp_path, variant):
    s = setup
    c = _collection(s, title=f"Sammlung: {VARIANTS[variant]}")
    hide(s)
    assert c.version("sammlung")["title"] == HIDDEN
    out = tmp_path / "c"
    assert refused(lambda: c.export("sammlung", out, purpose=PURPOSE, actor="jutta"))
    assert not out.exists()


def test_the_problems_of_a_collection_for_a_hidden_purpose_name_it_as_gesperrt(setup):
    s = setup
    c = _collection(s)
    hide(s)
    problems = c.problems("sammlung", purpose=f"Weitergabe: {H}")
    assert problems and H not in dump(problems)
    assert any(p["code"] == "part_other_purpose" and HIDDEN in p["problem"] for p in problems), problems
    assert c.problems("sammlung", purpose="Ein anderer Zweck")[0]["problem"].startswith(
        "the article version is not approved for 'Ein anderer Zweck'")
