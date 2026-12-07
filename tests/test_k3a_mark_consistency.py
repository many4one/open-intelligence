"""K3a, N-1 (#201): saving, passage review, approval, preview, export, collection export and manifest recognize the
same claim references; rendering never makes a reference that the protection and approval checks did not see.

Before the correction two readers disagreed. The checks read claim marks with ``claim_marks`` (``[[A7]]``,
``[[A7|shown text]]``, no ``]`` in the shown text); the pages read every token of ``cases.report.token_spans`` that
begins with ``[[`` as a mark, a link whose label begins with ``[`` included, with white space stripped. A mark such
as ``[[A1|Text [Quelle](https://example.org/q)]]`` was saved without a claim, the passage was reviewed and approved
without one, and the released page carried the note of claim A1, with its full evidence when A1 was cited correctly
elsewhere in the article. The manifest did not name the reference.

Now every mark that both readers do not read alike is malformed (``articles.malformed_marks``, one function for
every way): a claim or share mark not in its exact form, a mark not closed on its line (also before a link), a mark
inside another mark or inside a code span. Saving, importing and proposing refuse it with a message; in a stored
version (saved before the correction) it is a problem, so the version cannot be approved, an approval given before
no longer holds, and the preflight of an export and of a collection export stops. The pages decide what a token is
with the same functions (``claim_mark``, ``share_mark``, ``cases.report.token_kind``), and a released page is
refused if it would show a claim the preflight did not check.
"""

import json
import re

import pytest

from open_intelligence.knowledge import articles as articles_module
from open_intelligence.knowledge.collections import Collections
from open_intelligence.knowledge.export import ExportError
from open_intelligence.knowledge.store import KnowledgeError
from test_export import PURPOSE, review_and_approve, rules, root, setup  # noqa: F401 - fixtures
from test_knowledge import QUOTE

LINK = "[Quelle](https://example.org/q)"

# The marks of the impact check of #201 that the two readers read differently. ``{n}`` is a claim number.
MALFORMED = {
    "closed, a link in the shown text": "[[A{n}|Text " + LINK + "]]",
    "closed, ] in the shown text": "[[A{n}|Text [x] mehr]]",
    "white space inside the brackets": "[[ A{n} ]]",
    "white space before |": "[[A{n} |Beleg]]",
    "open, | and a link after it": "[[A{n} | Text " + LINK,
    "open, a link after it": "[[A{n} Text " + LINK,
    "open, no link": "[[A{n} | Text ohne Ende",
    "a claim mark inside a source mark": "[[S1|siehe [[A{n}]]",
    "inside a code span": "`[[A{n}]]`",
    "three brackets": "[[[A{n}]]]",
}
# A source mark not cited elsewhere in the article, open before a link (the variant #201 left unchecked).
SOURCE_OPEN = "[[S2 | Text " + LINK
SHARE_MALFORMED = "[[ G:0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d]]"


def extra(s, mark: str) -> str:
    return s["body"] + f"\nZusatz mit Marke {mark} Ende. {{: .tatsache}}\n"


def other_claim(s, text="Der Verband lehnte die Positivliste ab, nicht zitiert."):
    k = s["knowledge"]
    claim = k.add_claim(text, kind="quellenaussage", rendering="sinngemaess", actor="jutta", case="f")
    k.add_quote(claim, sha256=s["statement"].sha256, quote=QUOTE, actor="jutta")
    k.assess(claim, decision="confirmed", note="ok", actor="anna", state=2)
    return claim


def notes(page: str) -> list[str]:
    return [re.sub(r"<[^>]+>", "", n).strip() for n in re.findall(r'<li id="beleg-\d+">(.*?)</li>', page, re.S)]


def footnote_of(page: str, sentence: str) -> list[str]:
    """The note numbers the paragraph that begins with ``sentence`` refers to."""
    paragraph = next(p for p in re.findall(r"<p>.*?</p>", page, re.S) if p.startswith(f"<p>{sentence}"))
    return re.findall(r'href="#beleg-(\d+)"', paragraph)


@pytest.fixture
def old_rules(monkeypatch):
    """The checks as they were before the correction: no mark is malformed. For saving and approving a version
    the way it could be stored before; undone by ``restore`` (or at the end of the test)."""
    monkeypatch.setattr(articles_module, "malformed_marks", lambda text: [], raising=False)
    return monkeypatch.undo


def make_collection(s):
    collections = Collections(s["articles"])
    collections.create("sammlung", title="Sammlung", actor="jutta", kind="dossier")
    collections.save("sammlung", [("bericht", s["articles"].version("bericht")["number"])], actor="jutta")
    return collections


# -- saving, importing, proposing refuse a malformed mark -------------------------------------------------------------

@pytest.mark.parametrize("name", MALFORMED)
def test_saving_importing_and_proposing_refuse_a_malformed_claim_mark(setup, name):
    s = setup
    a = s["articles"]
    mark = MALFORMED[name].format(n=s["claim"])
    body = extra(s, mark)
    before = [v["number"] for v in a.versions("bericht")]
    for attempt in (lambda: a.save("bericht", body, actor="jutta"),
                    lambda: a.import_markdown(body.encode(), name="b.md", slug="bericht-neu", actor="jutta"),
                    lambda: a.propose("bericht", 3, f"Neu {mark}. {{: .quellenaussage}}", actor="jutta")):
        with pytest.raises(KnowledgeError, match=r"passage \d+: .*mark") as refused:
            attempt()
        assert "[[A<number>]]" in str(refused.value)                # says how a claim is cited
    assert [v["number"] for v in a.versions("bericht")] == before
    assert a.proposals("bericht") == [] and "bericht-neu" not in [x["slug"] for x in a.articles()]


@pytest.mark.parametrize("mark", [SOURCE_OPEN, SHARE_MALFORMED], ids=["source mark open before a link", "share"])
def test_a_malformed_source_or_share_mark_is_refused_as_well(setup, mark):
    s = setup
    with pytest.raises(KnowledgeError, match=r"passage \d+: .*mark"):
        s["articles"].save("bericht", extra(s, mark), actor="jutta")


def test_a_malformed_mark_in_a_table_cell_or_a_list_item_is_refused(setup):
    s = setup
    for body in (s["body"] + "\n| Wer | Was |\n|---|---|\n| Verband | [[A1 | Text " + LINK + " |\n",
                 s["body"] + "\n- Punkt [[ A1 ]] {: .tatsache}\n"):
        with pytest.raises(KnowledgeError, match=r"passage \d+: .*mark"):
            s["articles"].save("bericht", body, actor="jutta")


def test_a_malformed_mark_of_a_blocked_or_missing_claim_is_refused_without_its_wording(setup):
    s = setup
    blocked = other_claim(s, "Gesperrter Wortlaut XYZ.")
    s["knowledge"].block("claim", blocked, reason="privacy", actor="jutta")
    for number in (blocked, 999):
        with pytest.raises(KnowledgeError) as refused:
            s["articles"].save("bericht", extra(s, f"[[A{number}|Text {LINK}]]"), actor="jutta")
        assert "Gesperrter Wortlaut" not in str(refused.value)


# -- the valid forms keep working, and pages and manifest name the same claims ----------------------------------------

VALID = {
    "plain": "[[A{n}]]",
    "with shown text": "[[A{n}|Beleg]]",
    "shown text with spaces": "[[A{n}|ein Beleg mit Worten]]",
    "a link beside it": "[[A{n}|Beleg]] und " + LINK,
    "a single [ in the shown text": "[[A{n}|Text [ offen]]",   # kept: only ] and [[ end or nest a mark
}


@pytest.mark.parametrize("name", VALID)
def test_a_valid_claim_mark_is_saved_approved_and_exported_and_the_page_matches_the_manifest(setup, tmp_path, name):
    s = setup
    a, ex = s["articles"], s["exporter"]
    second = other_claim(s)
    a.save("bericht", extra(s, VALID[name].format(n=second)), actor="jutta")
    assert a.passages("bericht")[-1]["claims"] == [second]
    preview = ex.preview_html("bericht")
    assert any("nicht zitiert" in n for n in notes(preview))
    review_and_approve(s)
    ex.export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    page = (tmp_path / "out" / "index.html").read_text()
    manifest = json.loads((tmp_path / "out" / "manifest.json").read_text())
    assert sorted(c["id"] for c in manifest["claims"]) == sorted([s["claim"], second])
    rendered = [n for n in notes(page) if n.startswith("Quellenaussage:")]
    assert len(rendered) == 2 and any("nicht zitiert" in n for n in rendered)
    assert footnote_of(page, "Zusatz mit Marke")                # the paragraph refers to its note


def test_a_valid_claim_mark_in_a_table_cell_and_in_a_list_item_still_counts(setup):
    s = setup
    a, ex = s["articles"], s["exporter"]
    second = other_claim(s)
    body = (s["body"] + f"\n- Punkt [[A{second}|Beleg]] {{: .tatsache}}\n\n| Wer | Was |\n|---|---|\n"
            f"| Verband | [[A{s['claim']}|Deckel]] |\n")
    a.save("bericht", body, actor="jutta")
    cited = [p["claims"] for p in a.passages("bericht") if p["claims"]]
    assert [second] in cited and [s["claim"]] in cited
    preview = ex.preview_html("bericht")
    assert sum(1 for n in notes(preview) if n.startswith("Quellenaussage:")) == 2
    assert "fehlerhafte Marke" not in preview


def test_the_source_marks_of_the_article_still_resolve_and_are_exported(setup, tmp_path):
    s = setup
    review_and_approve(s)
    s["exporter"].export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    page = (tmp_path / "out" / "index.html").read_text()
    assert f"„{QUOTE}“" in page and "„Positivliste um Aktienfonds“" in page and "Vorschrift § 1" in page


# -- a version stored before the correction, and an approval given before ---------------------------------------------

@pytest.mark.parametrize("name", MALFORMED)
def test_a_stored_version_with_a_malformed_mark_is_a_problem_and_cannot_be_approved(setup, old_rules, name):
    s = setup
    a = s["articles"]
    a.save("bericht", extra(s, MALFORMED[name].format(n=s["claim"])), actor="jutta")     # as it could be saved
    old_rules()
    problems = a.problems("bericht")
    assert any(p["code"] == "malformed_mark" for p in problems)
    with pytest.raises(KnowledgeError, match="cannot approve"):
        review_and_approve(s)


def test_the_note_of_a_claim_cited_correctly_elsewhere_is_not_lent_to_a_malformed_mark(setup, tmp_path, old_rules):
    """The case of #201: A1 is cited correctly in passage 3. Another passage, reviewed as common knowledge, holds
    the malformed mark ``[[A1|Text [Quelle](…)]]``. Before the correction it was approved and released, and its
    sentence carried the note of A1 with the full evidence, without any sign; nobody had judged whether A1
    supports that sentence."""
    s = setup
    a, ex = s["articles"], s["exporter"]
    a.save("bericht", extra(s, f"[[A{s['claim']}|Text {LINK}]]"), actor="jutta")
    review_and_approve(s)                                          # approved under the old checks
    collections = make_collection(s)
    collections.approve("sammlung", purpose=PURPOSE, actor="anna")  # and the collection with it
    old_rules()

    approval = a.approval("bericht")
    assert approval["holds"] is False and not approval["approvals"][0]["holds"]
    assert any(p["code"] == "malformed_mark" for p in approval["problems"])
    check = ex.preflight("bericht", purpose=PURPOSE)
    assert any("mark" in o for o in check["obstacles"])
    with pytest.raises(ExportError):
        ex.export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    assert not (tmp_path / "out").exists() or not any((tmp_path / "out").iterdir())
    with pytest.raises((ExportError, KnowledgeError)):
        collections.export("sammlung", tmp_path / "sammlung", purpose=PURPOSE, actor="jutta")
    assert not (tmp_path / "sammlung").exists() or not any((tmp_path / "sammlung").iterdir())

    preview = ex.preview_html("bericht")
    assert footnote_of(preview, "Zusatz mit Marke") == []          # no note for the malformed mark
    assert "fehlerhafte Marke" in preview
    assert sum(1 for n in notes(preview) if n.startswith("Quellenaussage:")) == 1


@pytest.mark.parametrize("kind", ["usable, not cited elsewhere", "without a decision", "blocked"])
def test_a_malformed_mark_of_another_claim_makes_no_note_in_the_preview(setup, old_rules, kind):
    s = setup
    k = s["knowledge"]
    if kind == "without a decision":
        claim = k.add_claim("Eine Aussage ohne Prüfentscheidung.", kind="quellenaussage", rendering="sinngemaess",
                            actor="jutta", case="f")
    else:
        claim = other_claim(s, "Gesperrter Wortlaut XYZ." if kind == "blocked" else "Nicht zitiert.")
    s["articles"].save("bericht", extra(s, f"[[A{claim}|Text {LINK}]]"), actor="jutta")
    if kind == "blocked":
        k.block("claim", claim, reason="privacy", actor="jutta")
    old_rules()
    preview = s["exporter"].preview_html("bericht")
    assert footnote_of(preview, "Zusatz mit Marke") == []
    assert not any(n.startswith(f"Aussage A{claim}") for n in notes(preview))
    assert "Gesperrter Wortlaut" not in preview


def test_a_malformed_mark_of_a_missing_claim_is_no_unhandled_error_in_the_preview(setup, old_rules):
    s = setup
    s["articles"].save("bericht", extra(s, f"[[A999|Text {LINK}]]"), actor="jutta")
    old_rules()
    preview = s["exporter"].preview_html("bericht")                 # before: KnowledgeError „no claim 999“
    assert "fehlerhafte Marke" in preview


def test_the_source_mark_variant_stored_before_is_a_problem_and_makes_no_source_note(setup, old_rules, tmp_path):
    s = setup
    s["articles"].save("bericht", extra(s, SOURCE_OPEN), actor="jutta")
    review_and_approve(s)
    old_rules()
    assert any(p["code"] == "malformed_mark" for p in s["articles"].problems("bericht"))
    with pytest.raises(ExportError):
        s["exporter"].export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    preview = s["exporter"].preview_html("bericht")
    assert footnote_of(preview, "Zusatz mit Marke") == []


# -- the last guard of a released page --------------------------------------------------------------------------------

def test_a_released_page_that_would_show_a_claim_the_preflight_did_not_check_is_refused(setup):
    s = setup
    a, ex = s["articles"], s["exporter"]
    review_and_approve(s)
    check = ex.preflight("bericht", purpose=PURPOSE)
    assert check["obstacles"] == []
    raw = check["version"]
    shown, _ = a.output_subject("bericht", raw["number"], purpose=PURPOSE).shown()
    with pytest.raises(ExportError, match="not checked"):
        ex._page(raw, shown, {**check, "claims": []}, preview=False)


def test_a_claim_blocked_after_the_approval_still_stops_the_export(setup, tmp_path):
    s = setup
    review_and_approve(s)
    s["knowledge"].block("claim", s["claim"], reason="privacy", actor="jutta")
    with pytest.raises(ExportError):
        s["exporter"].export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")


# -- the Redaktion says it in German ----------------------------------------------------------------------------------

@pytest.mark.parametrize("name", ["closed, a link in the shown text", "open, a link after it", "open, no link",
                                  "inside a code span", "a claim mark inside a source mark"])
def test_the_redaktion_names_a_malformed_mark_in_german(setup, old_rules, name):
    from open_intelligence.redaktion.messages import german
    s = setup
    mark = MALFORMED[name].format(n=s["claim"])
    old_rules()
    with pytest.raises(KnowledgeError) as refused:
        s["articles"].save("bericht", extra(s, mark), actor="jutta")
    said = german(str(refused.value))
    assert said.startswith("Passage ") and "Eine Aussage wird als [[A<Nummer>]]" in said
    assert "is not" not in said and "cited as" not in said


def test_the_problem_of_a_stored_malformed_mark_is_german(setup, old_rules):
    from open_intelligence.redaktion.messages import problem_text
    s = setup
    s["articles"].save("bericht", extra(s, f"[[ A{s['claim']} ]]"), actor="jutta")
    old_rules()
    (problem,) = [p for p in s["articles"].problems("bericht") if p["code"] == "malformed_mark"]
    said = problem_text(problem)
    assert said.startswith(f"fehlerhafte Marke: Die Aussagenmarke von A{s['claim']} hat nicht die genaue Form")


@pytest.mark.parametrize("text, said", [("`x[[0]]`", "In einem Code-Abschnitt steht [["),
                                        ("`[[S1]]`", "In einem Code-Abschnitt steht [["),
                                        ("Text [[ offen", "Eine Marke ist nicht mit ]] in derselben Zeile")])
def test_a_refused_double_bracket_says_how_to_write_it_as_text(setup, text, said):
    """Two ``[`` in a row always begin a mark, also in a code span, where no mark is meant (an index, the form of a
    mark itself). The message says so and how to write them as text, and that way is accepted (counter-check of
    #201)."""
    from open_intelligence.redaktion.messages import german
    s = setup
    with pytest.raises(KnowledgeError) as refused:
        s["articles"].save("bericht", extra(s, text), actor="jutta")
    english, german_ = str(refused.value), german(str(refused.value))
    assert "two [ in a row always begin a mark, also in a code span" in english and "write [ [" in english
    assert german_.startswith("Passage ") and said in german_
    assert "Zwei [ hintereinander beginnen immer eine Marke, auch in einem Code-Abschnitt" in german_
    assert "[ [ mit Leerzeichen" in german_
    s["articles"].save("bericht", extra(s, text.replace("[[", "[ [")), actor="jutta")   # the way it names


def test_the_message_states_the_rule_for_brackets_as_the_checks_apply_it_and_what_the_substitute_shows(setup):
    """The shown text may hold a single ``[`` (``[[A1|Text [ offen]]`` cites A1), never ``]`` or ``[[``; the message
    says exactly that. ``[ [`` is a limited substitute for ``[[``: the page shows ``[ [``, not ``[[`` (review of
    #201)."""
    from open_intelligence.redaktion.messages import german
    s = setup
    with pytest.raises(KnowledgeError) as refused:
        s["articles"].save("bericht", extra(s, f"[[A{s['claim']}|Text [x] mehr]]"), actor="jutta")
    english, german_ = str(refused.value), german(str(refused.value))
    assert "no ] and no [[ in the shown text (a single [ is kept)" in english and "no [ or ]" not in english
    assert "kein ] und kein [[ im angezeigten Text (ein einzelnes [ bleibt)" in german_
    assert "ohne [ oder ]" not in german_
    assert "the page then shows [ [, not [[" in english and "die Seite zeigt dann [ [, nicht [[" in german_
    s["articles"].save("bericht", extra(s, "`x[ [0]]`"), actor="jutta")
    assert "<code>x[ [0]]</code>" in s["exporter"].preview_html("bericht")


def test_a_link_whose_label_begins_with_a_bracket_is_a_link_for_every_renderer():
    """``token_kind`` is the one answer for the article pages and the case reports: an unclosed mark before a
    link is read as a link, never as a mark (the reports resolved it as a mark of its first word before)."""
    from open_intelligence.cases.report import token_kind, token_spans
    text = "Vor [[S1 Text " + LINK + "\nund [[S1|ok]] und `[[x]]`"
    kinds = [token_kind(text[a:b]) for a, b in token_spans(text)]
    assert kinds == ["link", "mark", "code"]
