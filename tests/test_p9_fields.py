"""Paket 9 (#207), the one rule for the fields beside the text of an article (owner decisions 7 and 17; plan steps
4, 5, 6 and 9): a title given beside the text, the tools entry, the purpose of an approval or an export, the title
and purpose of a collection, the labels a released page names, and what is typed into a case.

What a field may not do: repeat hidden wording, repeat the wording of a share the text cites or rests on, and, when a
person typed it, hold ``[[`` (also with invisible characters between). Each is asked where the field is typed, where
a version is judged, and at every way out, the last time inside the transaction that records an export. Messages name
the field, never the wording. The hostile cases per way out are in ``test_p9_hostile_article``."""

import json
import sqlite3

import pytest

from open_intelligence.cases.store import CaseError, CaseStore
from open_intelligence.data.original_store import StoreError
from open_intelligence.knowledge import articles as articles_module, marks, shared
from open_intelligence.knowledge.articles import (FIELD_MARK, FIELD_UNCHECKED, HIDDEN, SHARES_UNREADABLE,
                                                  HiddenWordings, field_obstacles, plain_field_obstacles)
from open_intelligence.knowledge.collections import Collections
from open_intelligence.knowledge.export import ExportError, Exporter, _verlauf_labels
from open_intelligence.knowledge.store import KnowledgeError
from open_intelligence.redaktion.messages import german
from test_export import AUTHORITY, PURPOSE, no_network, review_and_approve, root, rules, setup  # noqa: F401
from test_p9_hostile_article import H, INVISIBLE, files, hide, labelled

BODY_WITHOUT_HEADING = lambda s: s["body"].split("\n", 2)[2]   # noqa: E731 - the body; its title given beside it


def no_wording(messages) -> bool:
    text = json.dumps(messages, ensure_ascii=False)
    return H not in text and H[:40] not in text


# -- the leaf functions ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("invisible", INVISIBLE)
def test_an_invisible_character_between_two_brackets_still_opens_a_mark(invisible):
    assert marks.opens_mark(f"Titel [{invisible}[S1]]") and marks.seen(f"a[{invisible}[b") == "a[[b"


@pytest.mark.parametrize("text", ["Titel [ [S1]]", "Titel \uff3b\uff3bS1]]", "Titel \u27e6S1\u27e7", "", None,
                                  "Liste [um] Fonds"])
def test_what_a_reader_does_not_see_as_two_brackets_opens_nothing(text):
    assert not marks.opens_mark(text)


def test_seen_is_only_for_brackets_and_keeps_every_other_character():
    assert marks.seen("Fu\u0308r\u00a0Fonds") == "Für\u00a0Fonds"     # NFC; a no-break space is no format char


# -- the one rule, on its own ------------------------------------------------------------------------------------------

def test_the_rule_names_the_field_and_the_claim_never_the_wording(setup):
    s = setup
    claim = hide(s)
    texts = s["articles"]._hidden_texts(record=False)
    found = field_obstacles({"the tools entry": f"Claude; {H}", "the purpose": "Weitergabe [[A1]]",
                             "the title": ""}, texts)
    assert found == [f"the purpose {FIELD_MARK}", f"the tools entry repeats the wording of hidden claim A{claim}"]
    assert no_wording(found)


def test_brackets_count_only_in_a_field_a_person_typed(setup):
    texts = setup["articles"]._hidden_texts(record=False)
    assert field_obstacles({"a": "x [[S1]]"}, texts, own=False) == []
    assert field_obstacles({"a": "x [[S1]]", "b": "y [[S1]]"}, texts, own={"b"}) == [f"b {FIELD_MARK}"]


def test_a_field_that_repeats_the_wording_of_a_share_is_refused_and_one_that_cannot_be_read_is_not_passed(setup):
    texts = setup["articles"]._hidden_texts(record=False)
    wording = "Eine geteilte Aussage aus einem anderen Arbeitsbereich mit genug Zeichen."
    assert field_obstacles({"the purpose": f"Zweck: {wording}"}, texts, lambda: [("u1", wording)]) == \
        ["the purpose repeats the wording of the shared claim of share u1"]

    def unreadable():
        raise shared.UNREADABLE[0]("broken")
    assert field_obstacles({"the purpose": "Zweck"}, texts, unreadable) == [SHARES_UNREADABLE]


def test_a_field_that_cannot_be_checked_now_is_refused_never_passed(setup, monkeypatch):
    texts = setup["articles"]._hidden_texts(record=False)

    def incomplete(self, normalized):
        raise StoreError("store_unavailable", "the marks of the wordings are not complete")
    monkeypatch.setattr(HiddenWordings, "look_up", incomplete)
    assert field_obstacles({"the title": "Bericht", "the tools entry": "Claude"}, texts) == \
        [f"the title and the tools entry {FIELD_UNCHECKED}"]
    assert plain_field_obstacles(setup["ctx"], AUTHORITY, {"it": "Ein Bericht"}, own=False) == \
        [f"it {FIELD_UNCHECKED}"]


# -- the title given beside the text -----------------------------------------------------------------------------------

@pytest.mark.parametrize("title", ["Titel [[A1]]", "Titel [\u200b[S1]] x", "Titel [[ offen"])
def test_brackets_in_a_title_beside_the_text_are_refused_at_create_and_save(setup, title):
    s = setup
    with pytest.raises(KnowledgeError, match=r"the title holds \[\["):
        s["articles"].create("zweiter", title=title, actor="jutta")
    with pytest.raises(KnowledgeError, match=r"the title holds \[\["):
        s["articles"].save("bericht", BODY_WITHOUT_HEADING(s), actor="jutta", title=title)
    assert s["articles"].version("bericht")["number"] == 1


def test_a_source_mark_in_a_title_beside_the_text_is_still_named_by_the_title_rule_first(setup):
    with pytest.raises(KnowledgeError, match="a source mark in the title"):
        setup["articles"].create("zweiter", title='Titel [[S1 > "Zitat"]]', actor="jutta")


def test_a_heading_with_a_claim_mark_is_a_passage_and_keeps_the_rules_of_a_passage(setup):
    s = setup
    body = f"# Titel [[A{s['claim']}]]\n\n" + BODY_WITHOUT_HEADING(s)
    assert s["articles"].save("bericht", body, actor="jutta")["title"] == f"Titel [[A{s['claim']}]]"
    made = s["articles"].import_markdown(body.encode(), name="t.md", slug="importiert", actor="jutta")
    assert made["title"] == f"Titel [[A{s['claim']}]]"
    assert not [p for p in s["articles"].problems("bericht") if p["code"] == "malformed_mark"]


@pytest.mark.parametrize("facts", ["Titel: Titel [[A1]]\n", f"Hilfsmittel: {H}\n", "Hilfsmittel: Claude [\u2060[S1]]\n"])
def test_a_file_whose_fields_are_refused_leaves_no_article_behind(setup, facts):
    s = setup
    hide(s)
    raw = f"---\n{facts}---\n\n{BODY_WITHOUT_HEADING(s)}".encode()
    with pytest.raises(KnowledgeError) as refused:
        s["articles"].import_markdown(raw, name="t.md", slug="importiert", actor="jutta")
    assert no_wording(str(refused.value))
    with pytest.raises(KnowledgeError, match="no article importiert"):
        s["articles"].article("importiert")


def test_a_title_beside_the_text_that_repeats_the_wording_of_a_cited_share_is_refused(setup, monkeypatch):
    s = setup
    wording = "Die geteilte Aussage über die Positivliste der Fonds hat genug Zeichen."
    monkeypatch.setattr(articles_module.Articles, "_shares_of", lambda self, passages: ["u1"])
    monkeypatch.setattr(shared, "wording", lambda ctx, authority, uids: [("u1", wording)])
    with pytest.raises(KnowledgeError, match="the title repeats the wording of the shared claim of share u1"):
        s["articles"].save("bericht", BODY_WITHOUT_HEADING(s), actor="jutta", title=f"Titel: {wording}")


# -- the tools entry ---------------------------------------------------------------------------------------------------

def test_tools_that_repeat_hidden_wording_or_hold_brackets_are_refused(setup):
    s = setup
    claim = hide(s)
    with pytest.raises(KnowledgeError) as refused:
        s["articles"].save("bericht", s["body"], actor="jutta", tools=f"Claude; {H}")
    assert str(refused.value) == f"the tools entry repeats the wording of hidden claim A{claim}"
    with pytest.raises(KnowledgeError, match=r"the tools entry holds \[\["):
        s["articles"].save("bericht", s["body"], actor="jutta", tools="Claude [\ufeff[S1]]")
    assert s["articles"].version("bericht")["number"] == 1


def test_tools_hidden_after_they_were_saved_are_shown_as_gesperrt_and_end_the_approval(setup, tmp_path):
    s = setup
    s["articles"].save("bericht", s["body"], actor="jutta", tools=f"Claude; {H}")
    review_and_approve(s)
    assert s["articles"].approval("bericht")["holds"]
    hide(s)
    version = s["articles"].version("bericht")
    assert version["tools"] == HIDDEN and version["protected"] == "the tools entry is hidden"
    assert {p["code"] for p in s["articles"].problems("bericht")} == {"protected"}
    assert not s["articles"].approval("bericht")["holds"]
    assert f"Hilfsmittel: {HIDDEN}" in s["articles"].export_markdown("bericht")
    preview = s["exporter"].preview_html("bericht")
    assert H not in preview and f"mit Hilfe von {HIDDEN}" in preview
    with pytest.raises(ExportError) as refused:
        s["exporter"].export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    assert no_wording(refused.value.obstacles) and not (tmp_path / "out").exists()


def test_brackets_in_tools_stored_before_the_rule_are_a_malformed_mark(setup, tmp_path, monkeypatch):
    s = setup
    with monkeypatch.context() as before:      # a version saved and approved before the rule
        before.setattr(marks, "opens_mark", lambda text: False)
        s["articles"].save("bericht", s["body"], actor="jutta", tools="Claude [\u00ad[S1]]")
        review_and_approve(s)
        assert s["articles"].approval("bericht")["holds"]
    problems = s["articles"].problems("bericht")
    assert [p["code"] for p in problems] == ["malformed_mark"] and "the tools entry holds [[" in problems[0]["problem"]
    assert not s["articles"].approval("bericht")["holds"]
    with pytest.raises(ExportError):
        s["exporter"].export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    assert german(problems[0]["problem"]).startswith("fehlerhafte Marke: Die Angabe der Hilfsmittel enthält [[")


def test_the_page_takes_the_tools_from_what_the_subject_shows(setup, monkeypatch):
    """A block set on the tools while the preview is made: the decision refuses (nothing leaves)."""
    s = setup
    s["articles"].save("bericht", s["body"], actor="jutta", tools=f"Claude; {H}")
    from open_intelligence.knowledge import subjects
    original = subjects.ArticleVersionSubject.shown

    def shown_then_hidden(self):
        made = original(self)
        hide(s)
        return made
    monkeypatch.setattr(subjects.ArticleVersionSubject, "shown", shown_then_hidden)
    with pytest.raises(KnowledgeError) as refused:
        s["exporter"].preview_html("bericht")
    assert "the tools entry of version 2 of bericht was hidden while the output was made" in str(refused.value)
    assert no_wording(str(refused.value))


# -- the purpose -------------------------------------------------------------------------------------------------------

def test_a_purpose_that_repeats_hidden_wording_or_holds_brackets_is_not_approved(setup):
    s = setup
    claim = hide(s)
    review_and_approve(s)
    for purpose, message in ((f"Weitergabe: {H}", f"the purpose repeats the wording of hidden claim A{claim}"),
                             ("Weitergabe [[A1]]", f"the purpose {FIELD_MARK}")):
        with pytest.raises(KnowledgeError) as refused:
            s["articles"].set_status("bericht", "approved", actor="anna", purpose=purpose)
        assert str(refused.value) == f"cannot approve: {message}"


def test_an_approval_whose_purpose_is_hidden_later_lapses_and_is_listed_as_gesperrt(setup, tmp_path):
    s = setup
    purpose = f"Weitergabe: {H}"
    review_and_approve(s, purpose=purpose)
    s["exporter"].export("bericht", tmp_path / "frueher", purpose=purpose, actor="jutta")
    hide(s)
    approval = s["articles"].approval("bericht")
    assert [(a["purpose"], a["holds"]) for a in approval["approvals"]] == [(HIDDEN, False)]
    assert not approval["holds"]
    [row] = s["exporter"].exports("bericht")
    assert row["purpose"] == HIDDEN and not row["holds"]
    check = s["exporter"].preflight("bericht", purpose=purpose)
    assert check["obstacles"] and no_wording(check["obstacles"])
    with pytest.raises(ExportError) as refused:
        s["exporter"].export("bericht", tmp_path / "out", purpose=purpose, actor="jutta")
    assert no_wording(refused.value.obstacles)


def test_a_purpose_hidden_while_the_export_is_made_is_refused_by_the_last_check(setup, tmp_path, monkeypatch):
    s = setup
    purpose = f"Weitergabe: {H}"
    review_and_approve(s, purpose=purpose)
    original = Exporter.preflight

    def preflight_then_hidden(self, *args, **kwargs):
        check = original(self, *args, **kwargs)
        hide(s)
        return check
    monkeypatch.setattr(Exporter, "preflight", preflight_then_hidden)
    with pytest.raises(ExportError) as refused:
        s["exporter"].export("bericht", tmp_path / "out", purpose=purpose, actor="jutta")
    assert any(o.startswith("the purpose repeats") for o in refused.value.obstacles)
    assert not (tmp_path / "out").exists() and s["exporter"].exports("bericht") == []


# -- the labels of the case in the article export ----------------------------------------------------------------------

def test_a_case_label_that_repeats_hidden_wording_holds_the_export_until_it_is_corrected(root, rules, tmp_path):
    s = labelled(root, rules, f"Verband: {H}")
    review_and_approve(s)
    hide(s)
    check = s["exporter"].preflight("bericht", purpose=PURPOSE)
    assert any(o.startswith("the label of case document S1 repeats") and o.endswith("correct it with 'case correct'")
               for o in check["obstacles"])
    assert no_wording(check["obstacles"])
    member = next(m for m in s["cases"].members("f") if m.role == "source")
    s["cases"].correct("f", member=member.id, label="Verband: Stellungnahme", actor="jutta", authority=AUTHORITY)
    out = tmp_path / "out"
    s["exporter"].export("bericht", out, purpose=PURPOSE, actor="jutta")
    assert H not in json.dumps({k: v.decode() for k, v in files(out).items() if k.endswith((".html", ".json"))})


def test_brackets_count_in_a_label_a_person_typed_not_in_one_a_source_gave(root, rules):
    s = labelled(root, rules, "Verband [[Anlage]] Stellungnahme")
    member = next(m for m in s["cases"].members("f") if m.role == "source")
    # a label a source gave: a connector's Fundweg (``labelled`` adds by hand, which counts as typed by a person,
    # ``CaseStore.typed_label``, Korrektur 4)
    db = sqlite3.connect(s["cases"].path)
    try:
        db.execute("UPDATE members SET found_by = ? WHERE id = ?", (json.dumps({"method": "lobbyregister"}), member.id))
        db.commit()
    finally:
        db.close()
    review_and_approve(s)
    assert s["exporter"].preflight("bericht", purpose=PURPOSE)["obstacles"] == []
    with pytest.raises(CaseError, match=r"nothing corrected: the label of member \d+ holds \[\["):
        s["cases"].correct("f", member=member.id, label="Verband [\u200b[Anlage]]", actor="jutta",
                           authority=AUTHORITY)
    # a label a person typed before the rule: held to every rule of a field at the export
    db = sqlite3.connect(s["cases"].path)
    try:
        found_by = json.loads(db.execute("SELECT found_by FROM members WHERE id = ?", (member.id,)).fetchone()[0])
        db.execute("UPDATE members SET found_by = ? WHERE id = ?",
                   (json.dumps({**found_by, "label_origin": "person"}), member.id))
        db.commit()
    finally:
        db.close()
    assert any(o.startswith("the label of case document S1 holds [[")
               for o in s["exporter"].preflight("bericht", purpose=PURPOSE)["obstacles"])


def test_a_case_label_hidden_while_the_export_is_made_is_refused_by_the_last_check(root, rules, tmp_path, monkeypatch):
    s = labelled(root, rules, f"Verband: {H}")
    review_and_approve(s)
    original = Exporter.preflight

    def preflight_then_hidden(self, *args, **kwargs):
        check = original(self, *args, **kwargs)
        hide(s)
        return check
    monkeypatch.setattr(Exporter, "preflight", preflight_then_hidden)
    with pytest.raises(ExportError) as refused:
        s["exporter"].export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    assert any(o.startswith("the label of case document S1 repeats") for o in refused.value.obstacles)
    assert no_wording(refused.value.obstacles) and not (tmp_path / "out").exists()


def test_a_verlauf_label_that_repeats_hidden_wording_is_printed_neutrally_and_the_snapshot_stays(setup):
    s = setup
    snapshot = {"version": {"label": f"Fassung {H}"}, "step": {"state": "neu"}}
    ref = {"label": f"§ 1 {H}", "unit": "art1|§1", "key": "provisions|art1|§1", "version_kind": "gesetzentwurf",
           "version_sha256": "ab" * 32, "snapshot": snapshot}
    texts = s["articles"]._hidden_texts(record=False)
    assert _verlauf_labels(ref, texts) == (f"§ 1 {H}", f"Fassung {H}")       # nothing hidden: as stored
    hide(s)
    texts = s["articles"]._hidden_texts(record=False)
    assert _verlauf_labels(ref, texts) == ("art1|§1", "gesetzentwurf")
    assert _verlauf_labels({**ref, "version_kind": None}, texts)[1] == f"Fassung {'ab' * 6}"
    assert ref["snapshot"] == snapshot and ref["label"] == f"§ 1 {H}"


# -- collections -------------------------------------------------------------------------------------------------------

def test_the_title_and_purpose_of_a_collection_follow_the_rule(setup):
    s = setup
    claim = hide(s)
    review_and_approve(s)
    collections = Collections(s["articles"])
    for title in (f"Sammlung {H}", "Sammlung [\u200c[S1]]"):
        with pytest.raises(KnowledgeError, match="the title of the collection"):
            collections.create("sammlung", title=title, kind="dossier", actor="jutta")
    collections.create("sammlung", title="Sammlung", kind="dossier", actor="jutta")
    with pytest.raises(KnowledgeError, match=f"the title of the collection repeats the wording of hidden claim A{claim}"):
        collections.save("sammlung", [("bericht", None)], actor="jutta", title=f"Sammlung {H}")
    collections.save("sammlung", [("bericht", None)], actor="jutta")
    with pytest.raises(KnowledgeError, match=r"cannot approve: the purpose holds \[\["):
        collections.approve("sammlung", purpose="Weitergabe [[A1]]", actor="anna")


def test_a_collection_title_hidden_later_is_shown_as_gesperrt_and_nothing_of_it_leaves(setup, tmp_path, monkeypatch):
    s = setup
    review_and_approve(s)
    collections = Collections(s["articles"])
    collections.create("sammlung", title=f"Sammlung {H}", kind="dossier", actor="jutta")
    collections.save("sammlung", [("bericht", None)], actor="jutta")
    collections.approve("sammlung", purpose=PURPOSE, actor="anna")
    hide(s)
    assert collections.version("sammlung")["title"] == HIDDEN
    assert [row["title"] for row in collections.collections()] == [HIDDEN]
    check = collections.preflight("sammlung", purpose=PURPOSE)
    assert any(o.startswith("the title of the collection repeats") for o in check["obstacles"])
    with pytest.raises(ExportError) as refused:
        collections.export("sammlung", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    assert no_wording(refused.value.obstacles) and not (tmp_path / "out").exists()
    # saving again without a new title keeps the stored one, which is refused: the person gives a new title
    with pytest.raises(KnowledgeError, match="the title of the collection repeats"):
        collections.save("sammlung", [("bericht", None)], actor="jutta", title=None)


def test_a_collection_title_hidden_while_it_is_exported_is_refused_inside_the_transaction(setup, tmp_path, monkeypatch):
    s = setup
    review_and_approve(s)
    collections = Collections(s["articles"])
    collections.create("sammlung", title=f"Sammlung {H}", kind="dossier", actor="jutta")
    collections.save("sammlung", [("bericht", None)], actor="jutta")
    collections.approve("sammlung", purpose=PURPOSE, actor="anna")
    original = Collections.preflight

    def preflight_then_hidden(self, *args, **kwargs):
        check = original(self, *args, **kwargs)
        hide(s)
        return check
    monkeypatch.setattr(Collections, "preflight", preflight_then_hidden)
    with pytest.raises(ExportError) as refused:
        collections.export("sammlung", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    assert any(o.startswith("the title of the collection repeats") for o in refused.value.obstacles)
    assert collections.exports("sammlung") == [] and not (tmp_path / "out").exists()


def test_a_collection_purpose_hidden_later_lapses_and_is_listed_as_gesperrt(setup, tmp_path):
    s = setup
    purpose = f"Weitergabe: {H}"
    review_and_approve(s, purpose=purpose)
    collections = Collections(s["articles"])
    collections.create("sammlung", title="Sammlung", kind="dossier", actor="jutta")
    collections.save("sammlung", [("bericht", None)], actor="jutta")
    collections.approve("sammlung", purpose=purpose, actor="anna")
    collections.export("sammlung", tmp_path / "frueher", purpose=purpose, actor="jutta")
    hide(s)
    assert [(a["purpose"], a["holds"]) for a in collections.approval("sammlung")["approvals"]] == [(HIDDEN, False)]
    [row] = collections.exports("sammlung")
    assert row["purpose"] == HIDDEN and not row["holds"]


# -- what is typed into a case -----------------------------------------------------------------------------------------

def test_case_correct_refuses_hidden_wording_and_brackets_and_what_cannot_be_checked(setup, monkeypatch):
    s = setup
    claim = hide(s)
    cases = s["cases"]
    with pytest.raises(CaseError) as refused:
        cases.correct("f", title=f"Fall {H}", actor="jutta", authority=AUTHORITY)
    assert str(refused.value) == f"nothing corrected: the title of the case repeats the wording of hidden claim A{claim}"
    with pytest.raises(CaseError, match=r"the question of the case holds \[\["):
        cases.correct("f", question="Wer [[A1]]?", actor="jutta", authority=AUTHORITY)

    def incomplete(self, normalized):
        raise StoreError("store_unavailable", "the marks of the wordings are not complete")
    monkeypatch.setattr(HiddenWordings, "look_up", incomplete)
    with pytest.raises(CaseError, match="cannot be checked against hidden wording now"):
        cases.correct("f", title="Fall", actor="jutta", authority=AUTHORITY)
    assert cases.get("f")["title"] == "F"


# -- the released page (owner decision 17) -----------------------------------------------------------------------------

def test_a_released_page_whose_title_is_no_passage_does_not_claim_it_was_reviewed_as_one(setup, tmp_path):
    s = setup
    s["articles"].save("bericht", BODY_WITHOUT_HEADING(s), actor="jutta", title="Kostendeckel")
    review_and_approve(s)
    out = tmp_path / "out"
    s["exporter"].export("bericht", out, purpose=PURPOSE, actor="jutta")
    page = (out / "index.html").read_text(encoding="utf-8")
    assert "<h1>Kostendeckel</h1>" in page
    assert "auch Titel und Überschriften" not in page
    assert "der Titel steht neben dem Text und wurde auf gesperrten Wortlaut geprüft, nicht als Passage" in page


def test_a_released_page_whose_title_is_a_passage_says_so_as_before(setup, tmp_path):
    s = setup
    review_and_approve(s)
    out = tmp_path / "out"
    s["exporter"].export("bericht", out, purpose=PURPOSE, actor="jutta")
    assert "Jede Passage, auch Titel und Überschriften, wurde" in (out / "index.html").read_text(encoding="utf-8")


# -- German ------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("message, wording", [
    (f"the title {FIELD_MARK}", "Der Titel enthält [["),
    ("the tools entry repeats the wording of hidden claim A5", "Die Angabe der Hilfsmittel wiederholt den Wortlaut der "
                                                               "gesperrten Aussage A5."),
    ("cannot approve: the purpose repeats the quote of hidden evidence 3", "Freigabe nicht möglich: Der Zweck "
                                                                            "wiederholt das Zitat des gesperrten Belegs 3."),
    ("the title of the collection repeats the wording of the shared claim of share u1",
     "Der Titel der Sammlung wiederholt den Wortlaut der geteilten Aussage (Teilung u1)"),
    ("the label of case document S1 repeats the wording of hidden claim A2; correct it with 'case correct'",
     "Die Bezeichnung des Falldokuments S1 wiederholt den Wortlaut der gesperrten Aussage A2. Bitte die Bezeichnung"),
    (f"the title and the tools entry {FIELD_UNCHECKED}", "Der Titel und die Angabe der Hilfsmittel: derzeit nicht"),
    ("the purpose repeats the wording of hidden claim A1 (version 2 of bericht)",
     "Version 2 von bericht: Der Zweck wiederholt"),
    ("the tools entry of version 2 of bericht was hidden while the output was made; make it again",
     "Die Angabe der Hilfsmittel von Version 2 von bericht wurde gesperrt"),
    (SHARES_UNREADABLE, "Die an diesen Bereich gerichteten Teilungen sind derzeit nicht lesbar"),
])
def test_the_redaktion_says_it_in_german(message, wording):
    assert german(message).startswith(wording)


def _verlauf_with_fassung(s, fassung):
    """A usable claim on a Verlauf finding taken while the case label of T2 was ``fassung``; the label is put back
    afterwards (``case correct``), the stored snapshot keeps the label of that moment."""
    k, cases = s["knowledge"], s["cases"]
    t2 = next(m for m in cases.members("f") if m.sha256 == s["t2"].sha256)
    cases.correct("f", member=t2.id, label=fassung, actor="jutta", authority=AUTHORITY)
    claim = k.add_claim("Der Beschluss lässt § 1 unverändert.", kind="tatsache", rendering="sinngemaess",
                        actor="jutta", case="f")
    k.add_history(claim, designation="§ 1", version="T2", actor="jutta")
    k.assess(claim, decision="confirmed", note="geprüft", actor="anna", state=k.status(claim)["state"])
    cases.correct("f", member=t2.id, label="gesetzesbeschluss", actor="jutta", authority=AUTHORITY)
    s["articles"].save("bericht", s["body"] + f"\nDer Beschluss lässt § 1 unverändert [[A{claim}]]. {{: .tatsache}}\n",
                       actor="jutta")
    return claim


def test_the_fassung_of_a_verlauf_finding_that_repeats_hidden_wording_is_printed_neutrally(setup, tmp_path):
    s = setup
    claim = _verlauf_with_fassung(s, f"Beschluss {H}")
    assert s["knowledge"].status(claim)["usable"]
    review_and_approve(s)
    hide(s)
    out = tmp_path / "out"
    s["exporter"].export("bericht", out, purpose=PURPOSE, actor="jutta")
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    [item] = [e for c in manifest["claims"] if c["id"] == claim for e in c["evidence"] if e["kind"] == "history"]
    assert item["fassung"] == "gesetzesbeschluss"
    assert H not in json.dumps({k: v.decode() for k, v in files(out).items() if k.endswith((".html", ".json"))})
    [evidence] = [e for e in s["knowledge"].evidence(claim) if e["kind"] == "history"]
    ref = s["knowledge"].history_ref(evidence["history_ref"])
    assert ref["snapshot"]["version"]["label"] == f"Beschluss {H}"       # the stored snapshot is not changed


def test_a_verlauf_fassung_hidden_while_the_export_is_made_is_refused_by_the_last_check(setup, tmp_path, monkeypatch):
    s = setup
    _verlauf_with_fassung(s, f"Beschluss {H}")
    review_and_approve(s)
    original = Exporter.preflight

    def preflight_then_hidden(self, *args, **kwargs):
        check = original(self, *args, **kwargs)
        hide(s)
        return check
    monkeypatch.setattr(Exporter, "preflight", preflight_then_hidden)
    with pytest.raises(ExportError) as refused:
        s["exporter"].export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    assert any(o.startswith("the Fassung of Verlauf finding") for o in refused.value.obstacles)
    assert no_wording(refused.value.obstacles) and not (tmp_path / "out").exists()


# -- each layer on its own -----------------------------------------------------------------------------------------------

def test_the_preflight_names_a_hidden_purpose_itself(setup):
    s = setup
    purpose = f"Weitergabe: {H}"
    review_and_approve(s, purpose=purpose)
    hide(s)
    obstacles = s["exporter"].preflight("bericht", purpose=purpose)["obstacles"]
    assert obstacles[0].startswith("the purpose repeats the wording of hidden claim") and no_wording(obstacles)


def test_the_label_of_a_vorschrift_a_mark_names_is_checked(setup, monkeypatch):
    s = setup
    review_and_approve(s)
    hide(s)
    original = marks.resolve

    def resolved_with_a_hidden_label(knowledge, body, case):
        found, obstacles = original(knowledge, body, case)
        return {spec: ({**entry, "label": f"§ 1 {H}"} if entry["kind"] == "provision" else entry)
                for spec, entry in found.items()}, obstacles
    monkeypatch.setattr(marks, "resolve", resolved_with_a_hidden_label)
    obstacles = s["exporter"].preflight("bericht", purpose=PURPOSE)["obstacles"]
    assert any(o.startswith("the label of the Vorschrift [[§ 1]] repeats") for o in obstacles)
    assert no_wording(obstacles)


def test_the_protection_decision_refuses_hidden_tools_and_purpose_on_its_own(setup, tmp_path, monkeypatch):
    """The decision of a released export asks the fields itself (``subjects``), also when the export's own checks
    were passed by (here switched off), so nothing with a hidden field leaves."""
    s = setup
    purpose = f"Weitergabe: {H}"
    s["articles"].save("bericht", s["body"], actor="jutta", tools=f"Claude; {H}")
    review_and_approve(s, purpose=purpose)
    from open_intelligence.knowledge import export as export_module
    monkeypatch.setattr(export_module, "field_obstacles", lambda *args, **kwargs: [])
    original = Exporter.preflight

    def preflight_then_hidden(self, *args, **kwargs):
        check = original(self, *args, **kwargs)
        hide(s)
        return check
    monkeypatch.setattr(Exporter, "preflight", preflight_then_hidden)
    with pytest.raises(ExportError) as refused:
        s["exporter"].export("bericht", tmp_path / "out", purpose=purpose, actor="jutta")
    text = " ".join(refused.value.obstacles)
    assert "the tools entry repeats" in text and "the purpose repeats" in text and no_wording(text)
    assert not (tmp_path / "out").exists() and s["exporter"].exports("bericht") == []


def test_the_protection_decision_refuses_a_hidden_collection_title_on_its_own(setup, tmp_path, monkeypatch):
    s = setup
    review_and_approve(s)
    collections = Collections(s["articles"])
    collections.create("sammlung", title=f"Sammlung {H}", kind="dossier", actor="jutta")
    collections.save("sammlung", [("bericht", None)], actor="jutta")
    collections.approve("sammlung", purpose=PURPOSE, actor="anna")
    hide(s)
    monkeypatch.setattr(Collections, "_field_obstacles", lambda self, *args, **kwargs: [])
    with pytest.raises(ExportError) as refused:
        collections.export("sammlung", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    assert any("the title of the collection repeats" in o for o in refused.value.obstacles)
    assert collections.exports("sammlung") == [] and not (tmp_path / "out").exists()


def test_only_the_approval_whose_purpose_is_hidden_lapses(setup):
    s = setup
    review_and_approve(s, purpose=f"Weitergabe: {H}")
    s["articles"].set_status("bericht", "approved", actor="anna", purpose=PURPOSE)
    hide(s)
    approval = s["articles"].approval("bericht")
    assert [(a["purpose"], a["holds"]) for a in approval["approvals"]] == [(HIDDEN, False), (PURPOSE, True)]
    assert approval["holds"]


def test_a_collection_without_a_version_is_listed_with_its_title_as_it_may_be_shown(setup):
    s = setup
    collections = Collections(s["articles"])
    collections.create("sammlung", title=f"Sammlung {H}", kind="dossier", actor="jutta")
    hide(s)
    assert [row["title"] for row in collections.collections()] == [HIDDEN]


def test_the_last_check_of_a_collection_export_refuses_on_its_own(setup, tmp_path, monkeypatch):
    """The check inside the transaction that records a collection export, with the protection decision's own
    question switched off: a title hidden after the preflight stops it."""
    s = setup
    review_and_approve(s)
    collections = Collections(s["articles"])
    collections.create("sammlung", title=f"Sammlung {H}", kind="dossier", actor="jutta")
    collections.save("sammlung", [("bericht", None)], actor="jutta")
    collections.approve("sammlung", purpose=PURPOSE, actor="anna")
    from open_intelligence.knowledge import subjects
    monkeypatch.setattr(subjects, "field_obstacles", lambda *args, **kwargs: [])
    original = Collections.preflight

    def preflight_then_hidden(self, *args, **kwargs):
        check = original(self, *args, **kwargs)
        hide(s)
        return check
    monkeypatch.setattr(Collections, "preflight", preflight_then_hidden)
    with pytest.raises(ExportError) as refused:
        collections.export("sammlung", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    assert refused.value.obstacles[0].startswith("the title of the collection repeats")
    assert collections.exports("sammlung") == [] and not (tmp_path / "out").exists()


def test_brackets_in_a_label_added_by_hand_hold_the_export(root, rules):
    """Korrektur 4 (one definition, ``CaseStore.typed_label``): a label added by hand (``case add``) is typed by a
    person, so ``[[`` in it holds the export, as in one a person corrected."""
    s = labelled(root, rules, "Verband [[Anlage]] Stellungnahme")
    review_and_approve(s)
    obstacles = s["exporter"].preflight("bericht", purpose=PURPOSE)["obstacles"]
    assert any(o.startswith("the label of case document S1 holds [[") for o in obstacles)
    assert "Verband" not in json.dumps(obstacles)
