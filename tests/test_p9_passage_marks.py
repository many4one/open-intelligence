"""Paket 9 (#207), plan steps 8 and 10: what a passage may not show as it stands.

- ``[[`` in the label of a link (``articles.link_label_marks``) and ``[[`` kept apart only by invisible characters are
  refused: README promises that a passage cannot show ``[[`` unchanged. This file keeps the proof of the six ids of
  ``test_k3a_source_marks`` that read a mark behind such a link (changed with the owner's approval of 18.12.2026):
  with only the new rule switched off a stored version is not approved, loses an earlier approval and is not
  exported, alone or in a collection; with the problem check also switched off the preflight and the last guard
  refuse an invented quote behind the link without naming it; and the manifest and the page name the same marks.
- The last guard of a released page refuses a part with a malformed mark on its own.
- A shown text in quotation marks in a source mark must be part of the quote verified in the same mark (owner
  decision 7), in an article and in a case report; messages name the place of a quote (``[[S1 > …]]``), never its
  wording."""

import json
import re

import pytest

from open_intelligence.cases import report as report_mod
from open_intelligence.knowledge import articles as articles_module, marks as marks_module
from open_intelligence.knowledge.collections import Collections
from open_intelligence.knowledge.export import ExportError, Exporter
from open_intelligence.knowledge.store import KnowledgeError
from test_export import PURPOSE, review_and_approve, rules, root, setup  # noqa: F401 - fixtures
from test_k3a_source_marks import FAKE, LINK, OTHER, REAL, line_by_line, page_notes

BEHIND_LINK = 'Dort ' + LINK + ' [[S1 > "{q}"]] ]]. {{: .quellenaussage}}'
INVISIBLE = ["\u200b", "\u00ad", "\u2060", "\ufeff", "\u200c"]


def body(s, addition: str) -> str:
    return s["body"] + "\n" + addition + "\n"


def save(s, addition: str):
    return s["articles"].save("bericht", body(s, addition), actor="jutta")


def off(monkeypatch, name="link_label_marks"):
    monkeypatch.setattr(articles_module, name, lambda *args: [])


def collection_export(s, tmp_path, approve=True):
    c = Collections(s["articles"])
    c.create("mappe", title="Mappe", kind="dossier", actor="jutta")
    c.save("mappe", [("bericht", s["articles"].version("bericht")["number"])], actor="jutta")
    if approve:
        c.approve("mappe", purpose=PURPOSE, actor="anna")
    return lambda: c.export("mappe", tmp_path / "mappe", purpose=PURPOSE, actor="jutta")


# -- '[[' in the label of a link ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("quote", [OTHER, FAKE])
def test_a_link_whose_label_holds_a_mark_is_refused_without_its_wording(setup, quote):
    s = setup
    with pytest.raises(KnowledgeError, match=re.escape(articles_module.LINK_LABEL_MARK)) as refused:
        save(s, BEHIND_LINK.format(q=quote))
    assert quote not in str(refused.value)


def test_with_only_the_rule_switched_off_a_stored_version_is_not_approved(setup, monkeypatch, tmp_path):
    s = setup
    with monkeypatch.context() as m:
        off(m)
        save(s, BEHIND_LINK.format(q=OTHER))
    problems = s["articles"].problems("bericht")
    assert [p["code"] for p in problems if p["code"] == "malformed_mark"] == ["malformed_mark"]
    assert OTHER not in json.dumps(problems, ensure_ascii=False)
    with pytest.raises(KnowledgeError, match="cannot approve"):
        review_and_approve(s)
    with pytest.raises((KnowledgeError, ExportError)):
        s["exporter"].export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    assert not (tmp_path / "out").exists()


def test_with_only_the_rule_switched_off_an_earlier_approval_lapses_and_nothing_is_exported(setup, monkeypatch,
                                                                                             tmp_path):
    s = setup
    with monkeypatch.context() as m:
        off(m)
        save(s, BEHIND_LINK.format(q=OTHER))
        review_and_approve(s)
        assert s["articles"].approval("bericht")["holds"] is True
        export = collection_export(s, tmp_path)
    assert s["articles"].approval("bericht")["holds"] is False
    with pytest.raises((KnowledgeError, ExportError)):
        s["exporter"].export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    with pytest.raises((KnowledgeError, ExportError)):
        export()
    assert not (tmp_path / "out").exists() and not (tmp_path / "mappe").exists()
    assert s["exporter"].exports("bericht") == []


def test_with_the_problem_check_also_off_the_preflight_and_the_last_guard_refuse_an_invented_quote(setup, monkeypatch,
                                                                                                   tmp_path):
    s = setup
    off(monkeypatch)                                 # the rule and with it the problem it gives: both off
    save(s, BEHIND_LINK.format(q=FAKE))
    with pytest.raises(KnowledgeError, match="cannot approve") as refused:      # the preflight's reading of the mark
        review_and_approve(s)
    assert FAKE not in str(refused.value)
    monkeypatch.setattr(marks_module, "specs", line_by_line)                   # the preflight passed by as well
    review_and_approve(s)
    assert s["exporter"].preflight("bericht", purpose=PURPOSE)["obstacles"] == []
    with pytest.raises(ExportError, match="not checked") as guarded:
        s["exporter"].export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    assert FAKE not in str(guarded.value)
    with pytest.raises((ExportError, KnowledgeError), match="not checked"):
        collection_export(s, tmp_path)()
    assert not (tmp_path / "out").exists() and not (tmp_path / "mappe").exists()


def test_with_the_rule_off_the_manifest_and_the_page_name_the_same_marks(setup, monkeypatch, tmp_path):
    s = setup
    off(monkeypatch)
    save(s, BEHIND_LINK.format(q="auf einen Prozentpunkt festzulegen"))
    review_and_approve(s)
    s["exporter"].export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    page = (tmp_path / "out" / "index.html").read_text()
    manifest = json.loads((tmp_path / "out" / "manifest.json").read_text())
    quotes = sorted(e["quote"] for e in manifest["marks"].values() if e["kind"] == "quote")
    assert quotes == sorted([REAL, "auf einen Prozentpunkt festzulegen"])
    notes = page_notes(page)
    assert all(any(f"„{q}“" in note for note in notes) for q in quotes)
    assert set(manifest["marks"]) == set(marks_module.specs(s["articles"].version("bericht")["body"]))
    assert "nicht geprüft" not in page


def test_a_preview_shows_a_link_label_mark_stored_before_the_rule_as_malformed(setup, monkeypatch):
    s = setup
    with monkeypatch.context() as m:
        off(m)
        save(s, BEHIND_LINK.format(q=OTHER))
    preview = Exporter(s["articles"]).preview_html("bericht")
    assert "fehlerhafte Marke, nicht geprüft" in preview


# -- '[[' kept apart by invisible characters ---------------------------------------------------------------------------

@pytest.mark.parametrize("where", ["text", "code", "mark"])
@pytest.mark.parametrize("invisible", INVISIBLE)
def test_a_mark_kept_apart_by_invisible_characters_is_refused(setup, invisible, where):
    s = setup
    addition = {"text": f"Text [{invisible}[S1]] hier. {{: .einordnung}}",
                "code": f"Code `x[{invisible}[0]]` hier. {{: .einordnung}}",
                "mark": f"Text [[S1|so [{invisible}[ der Verband]] hier. {{: .einordnung}}"}[where]
    with pytest.raises(KnowledgeError, match="passage"):
        save(s, addition)


def test_a_text_with_single_brackets_and_invisible_characters_is_kept(setup):
    s = setup
    save(s, "Text [\u200b] und [ [ und \u200b[S1]] [[S1]] hier. {: .einordnung}")
    assert not [p for p in s["articles"].problems("bericht") if p["code"] == "malformed_mark"]


def test_the_last_guard_refuses_a_page_with_a_malformed_mark_on_its_own(setup, monkeypatch, tmp_path):
    """Saving, the problems and the preflight all passed by (``malformed_marks`` of the articles switched off): the
    released page is still refused, the article alone and in a collection; the message names no wording."""
    s = setup
    off(monkeypatch, "malformed_marks")
    save(s, "Text [\u200b[S1]] hier. {: .einordnung}")
    review_and_approve(s)
    assert s["exporter"].preflight("bericht", purpose=PURPOSE)["obstacles"] == []
    with pytest.raises(ExportError, match="malformed mark") as refused:
        s["exporter"].export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    assert "S1" not in str(refused.value)
    with pytest.raises((ExportError, KnowledgeError), match="malformed mark"):
        collection_export(s, tmp_path)()
    assert not (tmp_path / "out").exists() and not (tmp_path / "mappe").exists()
    assert "fehlerhafte Marke" not in Exporter(s["articles"]).preview_html("bericht")   # a preview is not guarded


# -- a shown text in quotation marks -----------------------------------------------------------------------------------

@pytest.mark.parametrize("mark", ['[[S1|Stellungnahme „Zukunft der Altersvorsorge“]]',
                                  '[[S1 > "' + REAL + '"|so „Kostendeckel“]]',
                                  '[[S1 > "' + REAL + '"|»' + REAL + ' und mehr«]]',
                                  '[[S1|"' + REAL + '"]]'])
def test_a_shown_text_in_quotation_marks_outside_the_quote_of_its_mark_is_refused(setup, mark):
    s = setup
    with pytest.raises(KnowledgeError, match="the shown text of this mark is not part of its verified quote") as refused:
        save(s, f"Dort heißt es {mark}. {{: .einordnung}}")
    assert "Zukunft" not in str(refused.value) and REAL not in str(refused.value)


@pytest.mark.parametrize("shown", ["„Positivliste“", "„" + REAL + "“", "so der Verband", "“um Aktienfonds”",
                                   "‚einfach‘ gesagt"])
def test_a_shown_text_in_quotation_marks_from_the_quote_of_its_mark_is_kept(setup, tmp_path, shown):
    s = setup
    save(s, f'Dort heißt es [[S1 > "{REAL}"|{shown}]]. {{: .quellenaussage}}')
    review_and_approve(s)
    s["exporter"].export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    assert (tmp_path / "out" / "index.html").is_file()


def test_a_shown_text_in_quotation_marks_stored_before_the_rule_lapses_its_approval(setup, monkeypatch, tmp_path):
    s = setup
    with monkeypatch.context() as m:
        m.setattr(articles_module, "shown_quote_problems", lambda *args: set())
        save(s, "Dort [[S1|Stellungnahme „Zukunft der Altersvorsorge“]]. {: .einordnung}")
        review_and_approve(s)
        assert s["articles"].approval("bericht")["holds"] is True
    assert s["articles"].approval("bericht")["holds"] is False
    with pytest.raises((KnowledgeError, ExportError)):
        s["exporter"].export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    assert not (tmp_path / "out").exists()


def test_a_report_refuses_a_shown_text_in_quotation_marks_outside_its_quote():
    marks = report_mod.Marks({}, [{"key": "S1", "sha256": "0" * 64, "text": "Die Positivliste um Aktienfonds.",
                                   "label": "Stellungnahme"}])
    item = report_mod.Report(source="bericht.md", title="T", name="t", meta={}, blocks=[], raw=b"")
    renderer = report_mod.Renderer(item, marks, "web")
    renderer.inline('[[S1 > "Positivliste um Aktienfonds"|„Positivliste“]]', 3)
    for token in ('[[S1|Stellungnahme „Zukunft der Altersvorsorge“]]',
                  '[[S1 > "Positivliste um Aktienfonds"|„frei erfunden“]]'):
        with pytest.raises(report_mod.ReportError) as refused:
            renderer.inline(token, 3)
        assert str(refused.value).startswith("bericht.md, line 3: [[S1") and "Zukunft" not in str(refused.value)
        assert "frei erfunden" not in str(refused.value)


def test_messages_name_the_place_of_a_quote_never_its_wording():
    assert report_mod.mark_place('S1 > "geheimer Wortlaut"') == "[[S1 > …]]"
    assert report_mod.mark_place("S1") == "[[S1]]" and report_mod.mark_place("MinStG § 87") == "[[MinStG § 87]]"
    marks = report_mod.Marks({}, [{"key": "S1", "sha256": "0" * 64, "text": "Anderer Text.", "label": "S"}])
    with pytest.raises(report_mod.ReportError) as refused:
        marks.resolve('S1 > "geheimer Wortlaut"', "bericht.md, line 2")
    assert "geheimer Wortlaut" not in str(refused.value) and "quote not found verbatim in S1" in str(refused.value)
    found = marks_module.differences({'S1 > "geheimer Wortlaut"': {"kind": "quote"}}, {})
    assert found == ["[[S1 > …]] no longer resolves"]


def test_an_obstacle_of_a_quote_mark_names_its_place_not_its_wording(setup):
    s = setup
    resolved, obstacles = marks_module.resolve(s["knowledge"], body(s, f'Dort [[S1 > "{FAKE}"]]. {{: .einordnung}}'),
                                               "f")
    assert obstacles == ["[[S1 > …]]: the quote is not in the text of S1"]
    _, obstacles = marks_module.resolve(s["knowledge"], body(s, f'Dort [[S9 > "{FAKE}"]]. {{: .einordnung}}'), "f")
    assert obstacles == ["[[S9 > …]]: case f has no confirmed document S9"]
