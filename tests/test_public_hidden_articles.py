"""Articles, collections and the quote marks of an article are asked for wording hidden in the public area as for the
wording hidden in their own workspace (25.12.2026). Until then only the own workspace was asked, so a sentence blocked
in the public area could be saved, approved and exported. One source answers for all (``articles.HiddenWordings``)."""

import sqlite3

import pytest

from open_intelligence.data.original_store import StoreError
from open_intelligence.knowledge import articles as articles_module, marks, store as knowledge_store
from open_intelligence.knowledge.collections import Collections
from open_intelligence.knowledge.export import ExportError
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from open_intelligence.redaktion.messages import german
from test_export import (AUTHORITY, PURPOSE, QUOTE, no_network, review_and_approve, root, rules, setup,  # noqa: F401
                         store_original)
from test_knowledge import STATEMENT
from test_p9_hostile_article import H, WAYS, carries, refused

THERE = "of the public area"
MARKED = "Positivliste um Aktienfonds"         # the quote mark of the article of ``setup``


def there(s) -> KnowledgeStore:
    return KnowledgeStore(s["public"], AUTHORITY)


def hide_there(s, wording=H) -> int:
    k = there(s)
    claim = k.add_claim(wording, kind="hypothese", rendering="interpretation", actor="jutta")
    k.block("claim", claim, reason="privacy", actor="jutta")
    return claim


def hide_quote_there(s, quote, target="evidence") -> int:
    """``quote`` of the statement hidden in the public area, which holds the same document."""
    store_original(s["public"], STATEMENT, "dieselbe-stellungnahme.txt", provider="sec")
    k = there(s)
    claim = k.add_claim("Eine öffentliche Aussage dazu.", kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    evidence = k.add_quote(claim, sha256=s["statement"].sha256, quote=quote, actor="jutta")["evidence"]
    k.block(target, evidence if target == "evidence" else claim, reason="privacy", actor="jutta")
    return evidence


def with_text(s, text):
    return s["body"] + f"\n{text} {{: .einordnung}}\n"


def collection(s, title="Sammlung"):
    made = Collections(s["articles"])
    made.create("sammlung", title=title, kind="dossier", actor="jutta")
    made.save("sammlung", [("bericht", None)], actor="jutta")
    return made


def damage(s, how) -> None:
    path = s["public"].directory / "wissen.sqlite3"
    if how == "no database":
        path.write_bytes(b"keine Datenbank" * 100)
        return
    if how == "link":
        path.rename(path.with_suffix(".weg"))
        path.symlink_to(path.with_suffix(".fehlt"))
        return
    with sqlite3.connect(path) as db:
        db.execute({"older version": f"PRAGMA user_version = {knowledge_store.SCHEMA_VERSION - 1}",
                    "marks open": "UPDATE wording_marks SET mark = NULL",
                    "marks missing": "DELETE FROM wording_marks"}[how])


# -- where it is typed -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("field", ["passage", "across passages", "title", "tools"])
def test_nothing_is_saved_that_repeats_it(setup, field):
    s = setup
    hide_there(s)
    halves = H[:H.index("Vermerk")].strip(), H[H.index("Vermerk"):]
    body = with_text(s, H) if field == "passage" else s["body"]
    if field == "title":
        body = s["body"].split("\n", 2)[2]
    if field == "across passages":      # one wording over a heading and the passage under it
        body = s["body"] + f"\n## {halves[0]}\n\n{halves[1]} {{: .einordnung}}\n"
    with pytest.raises(KnowledgeError) as error:
        s["articles"].save("bericht", body, actor="jutta", tools=H if field == "tools" else "",
                           **({"title": H} if field == "title" else {}))
    assert H not in str(error.value) and s["articles"].version("bericht")["number"] == 1
    if field != "title":
        assert f"repeats the wording of hidden claim A1 {THERE}" in str(error.value)
        assert "gesperrten Aussage A1 des öffentlichen Bereichs" in german(str(error.value))


@pytest.mark.parametrize("way", sorted(WAYS))
@pytest.mark.parametrize("field", ["passage", "title", "tools"])
def test_what_was_saved_before_it_was_hidden_reaches_no_way_out(setup, tmp_path, way, field):
    s = setup
    body = with_text(s, H) if field == "passage" else s["body"].replace("# Kostendeckel", f"# {H}") \
        if field == "title" else s["body"]
    s["articles"].save("bericht", body, actor="jutta", tools=H if field == "tools" else "")
    assert carries(WAYS[way](s, tmp_path)) != []                  # nothing is hidden yet
    hide_there(s)
    again = tmp_path / "danach"
    again.mkdir()
    if way == "C":          # the collection is there already: only its export is asked again
        made = Collections(s["articles"])
        assert refused(lambda: made.export("sammlung", again / "c", purpose=PURPOSE, actor="jutta"))
        assert not (again / "c").exists()
        return
    assert carries(WAYS[way](s, again)) == []


# -- approval --------------------------------------------------------------------------------------------------------

def test_an_approval_is_refused_and_one_given_before_lapses(setup, tmp_path):
    s = setup
    s["articles"].save("bericht", with_text(s, H), actor="jutta")
    review_and_approve(s)
    assert s["articles"].approval("bericht")["holds"]
    s["exporter"].export("bericht", tmp_path / "vorher", purpose=PURPOSE, actor="jutta")
    hide_there(s)
    assert not s["articles"].approval("bericht")["holds"]
    [export] = s["exporter"].exports("bericht")
    assert not export["holds"]
    assert refused(lambda: s["exporter"].export("bericht", tmp_path / "nachher", purpose=PURPOSE, actor="jutta"))
    assert not (tmp_path / "nachher").exists()


def test_the_purpose_of_an_approval_is_asked(setup):
    s = setup
    review_and_approve(s, purpose="Zweck eins")
    hide_there(s)
    with pytest.raises(KnowledgeError) as error:
        s["articles"].set_status("bericht", "approved", actor="anna", purpose=H)
    assert str(error.value) == f"cannot approve: the purpose repeats the wording of hidden claim A1 {THERE}"
    assert s["articles"].approval("bericht")["holds"]            # the other purpose is not touched


def test_a_label_of_a_case_document_holds_the_export(setup, tmp_path):
    s = setup
    review_and_approve(s)
    s["exporter"].export("bericht", tmp_path / "vorher", purpose=PURPOSE, actor="jutta")
    label = "Verband: Stellungnahme"
    hide_there(s, label)
    with pytest.raises(ExportError) as error:
        s["exporter"].export("bericht", tmp_path / "nachher", purpose=PURPOSE, actor="jutta")
    assert THERE in str(error.value) and label not in str(error.value)


# -- a block set while the output is made ----------------------------------------------------------------------------

@pytest.mark.parametrize("what", ["article", "collection"])
def test_wording_hidden_there_while_the_output_is_made_refuses_it(setup, tmp_path, monkeypatch, what):
    s = setup
    s["articles"].save("bericht", with_text(s, H), actor="jutta")
    review_and_approve(s)
    maker = s["exporter"] if what == "article" else collection(s)
    if what == "collection":
        maker.approve("sammlung", purpose=PURPOSE, actor="anna")
    real = type(maker).preflight

    def late(self, *given, **named):
        made = real(self, *given, **named)
        hide_there(s)
        return made
    monkeypatch.setattr(type(maker), "preflight", late)
    out = tmp_path / "aus"
    with pytest.raises((KnowledgeError, ExportError, StoreError)):
        maker.export("bericht" if what == "article" else "sammlung", out, purpose=PURPOSE, actor="jutta")
    assert not out.exists() and maker.exports() == []


# -- a cited claim and a quote mark ----------------------------------------------------------------------------------

def test_the_text_of_a_cited_claim_is_asked(setup):
    s = setup
    hide_there(s, s["knowledge"].claim(s["claim"])["text"])
    [problem] = [p for p in s["articles"].problems("bericht") if p["code"] == "claim_repeats_hidden"]
    assert f"its text repeats the wording of hidden claim A1 {THERE}" in problem["problem"]
    assert german(problem["problem"]).startswith("Die zitierte Aussage A1 gibt gesperrten Wortlaut weiter: ihr Text "
                                                 "wiederholt den Wortlaut der gesperrten Aussage A1 des öffentlichen")
    with pytest.raises(KnowledgeError):
        review_and_approve(s)


@pytest.mark.parametrize("target", ["evidence", "claim"])
def test_the_place_of_a_quote_of_a_cited_claim_is_asked(setup, target):
    s = setup
    assert not [p for p in s["articles"].problems("bericht") if p["code"] == "claim_repeats_hidden"]
    evidence = hide_quote_there(s, QUOTE, target)
    [problem] = [p for p in s["articles"].problems("bericht") if p["code"] == "claim_repeats_hidden"]
    assert f"lies within or holds the quote of hidden evidence {evidence} {THERE}" in problem["problem"]
    assert "des gesperrten Belegs 1 des öffentlichen Bereichs" in german(problem["problem"])


HOLDS_THE_MARK = "festzulegen und die Positivliste um Aktienfonds"      # no passage repeats these words as a whole


def test_the_place_of_a_quote_mark_is_asked_at_approval_and_at_export(setup, tmp_path):
    s = setup
    review_and_approve(s)
    hide_quote_there(s, HOLDS_THE_MARK)
    assert s["articles"].problems("bericht") == []               # only the place of the mark tells it
    with pytest.raises(ExportError) as error:
        s["exporter"].export("bericht", tmp_path / "aus", purpose=PURPOSE, actor="jutta")
    [said] = [o for o in error.value.obstacles if "the quoted place is" in o]
    assert said.endswith(f"the quote of hidden evidence 1 {THERE}") and MARKED not in said
    assert german(said).endswith("an der Stelle des gesperrten Belegs 1 des öffentlichen Bereichs.")
    with pytest.raises(KnowledgeError, match="cannot approve: .*the quoted place is, lies within or holds the quote of "
                                             f"hidden evidence 1 {THERE}"):
        s["articles"].set_status("bericht", "approved", actor="anna", purpose="Ein zweiter Zweck")


def test_a_quote_mark_hidden_there_while_the_export_is_made_refuses_it(setup, tmp_path, monkeypatch):
    s = setup
    review_and_approve(s)
    real = type(s["exporter"]).preflight

    def late(self, *given, **named):
        check = real(self, *given, **named)
        assert check["obstacles"] == []
        hide_quote_there(s, HOLDS_THE_MARK)
        return check
    monkeypatch.setattr(type(s["exporter"]), "preflight", late)
    with pytest.raises(ExportError, match=f"the quoted place is.*{THERE}"):
        s["exporter"].export("bericht", tmp_path / "aus", purpose=PURPOSE, actor="jutta")
    assert not (tmp_path / "aus").exists() and s["exporter"].exports("bericht") == []


def test_a_quote_mark_that_cannot_be_asked_there_is_an_obstacle(setup):
    s = setup
    review_and_approve(s)
    check = s["exporter"].preflight("bericht", purpose=PURPOSE)
    assert marks.hidden_places(s["knowledge"], check["marks"]) == []
    hide_there(s)
    damage(s, "older version")
    [said] = marks.hidden_places(s["knowledge"], check["marks"])
    assert said == f"the text {articles_module.PUBLIC_OTHER_VERSION}"


def test_the_same_words_in_another_original_are_not_the_hidden_place(setup):
    """For quotes the place counts, there as here; and an open quote there hides nothing."""
    s = setup
    review_and_approve(s)
    elsewhere = store_original(s["public"], f"Ein anderes Papier. {QUOTE} Ende.", "anderes.txt", provider="sec")
    store_original(s["public"], STATEMENT, "dieselbe-stellungnahme.txt", provider="sec")
    k = there(s)
    claim = k.add_claim("Eine öffentliche Aussage dazu.", kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    hidden = k.add_quote(claim, sha256=elsewhere.sha256, quote=QUOTE, actor="jutta")["evidence"]
    k.add_quote(claim, sha256=s["statement"].sha256, quote=QUOTE, actor="jutta")
    k.block("evidence", hidden, reason="privacy", actor="jutta")
    assert s["knowledge"].hands_on_hidden(s["claim"], s["articles"]._hidden_texts(record=False)) is None
    assert s["articles"].approval("bericht")["holds"]


# -- the two areas are told apart ------------------------------------------------------------------------------------

def test_the_same_number_in_both_areas_is_told_apart(setup):
    """A1 is the cited claim here and a hidden one there with the same text: its own number does not excuse it."""
    s = setup
    number = hide_there(s, s["knowledge"].claim(s["claim"])["text"])
    assert number == s["claim"] == 1
    texts = s["articles"]._hidden_texts(record=False)
    assert s["knowledge"].hands_on_hidden(1, texts) == f"its text repeats the wording of hidden claim A1 {THERE}"


def test_both_areas_are_named_the_own_one_first(setup):
    s = setup
    hide_there(s)
    k = s["knowledge"]
    own = k.add_claim(H, kind="hypothese", rendering="interpretation", actor="jutta")
    k.block("claim", own, reason="privacy", actor="jutta")
    texts = s["articles"]._hidden_texts(record=False)
    assert [what for what, _ in texts.within(articles_module._text(H))] == [
        f"the wording of hidden claim A{own}", f"the wording of hidden claim A1 {THERE}"]
    assert articles_module.field_obstacles({"the title": H}, texts) == [
        f"the title repeats the wording of hidden claim A{own}", f"the title repeats the wording of hidden claim A1 {THERE}"]


def test_an_article_of_the_public_area_asks_its_own_wordings_once(setup):
    s = setup
    hide_there(s)
    texts = articles_module.Articles(there(s))._hidden_texts(record=False)
    assert [what for what, _ in texts.within(articles_module._text(H))] == ["the wording of hidden claim A1"]


# -- collections -----------------------------------------------------------------------------------------------------

def test_the_title_and_the_purpose_of_a_collection_are_asked(setup, tmp_path):
    s = setup
    review_and_approve(s)
    made = collection(s, title=H)
    made.approve("sammlung", purpose=PURPOSE, actor="anna")
    assert made.approval("sammlung")["holds"]
    hide_there(s)
    assert made.version("sammlung")["title"] == "[gesperrt]"
    with pytest.raises((KnowledgeError, ExportError)):
        made.export("sammlung", tmp_path / "aus", purpose=PURPOSE, actor="jutta")
    assert not (tmp_path / "aus").exists()
    with pytest.raises(KnowledgeError, match=THERE):
        made.create("zweite", title=H, kind="dossier", actor="jutta")


def test_the_purpose_of_an_approved_collection_lapses(setup):
    s = setup
    review_and_approve(s, purpose=H)
    made = collection(s)
    made.approve("sammlung", purpose=H, actor="anna")
    hide_there(s)
    approval = made.approval("sammlung")
    assert not approval["holds"] and approval["approvals"][0]["purpose"] == "[gesperrt]" and H not in str(approval)


# -- what cannot be asked there now ----------------------------------------------------------------------------------

@pytest.mark.parametrize("how", ["older version", "no database", "link", "marks open"])
def test_what_cannot_be_asked_there_now_is_never_passed(setup, tmp_path, how):
    s = setup
    review_and_approve(s)
    made = collection(s, title="Sammlung zur Reform der Altersvorsorge")
    made.approve("sammlung", purpose=PURPOSE, actor="anna")
    hide_there(s)
    damage(s, how)
    for act in (lambda: s["articles"].restore("bericht", 1, actor="jutta"),
                lambda: s["articles"].save("bericht", with_text(s, "Ein ganz neuer Satz, lang genug zum Suchen."),
                                           actor="jutta"),
                lambda: s["articles"].set_status("bericht", "approved", actor="anna", purpose="Ein zweiter Zweck"),
                lambda: s["exporter"].preview_html("bericht"), lambda: s["articles"].export_markdown("bericht"),
                lambda: s["exporter"].export("bericht", tmp_path / "a", purpose=PURPOSE, actor="jutta"),
                lambda: made.export("sammlung", tmp_path / "c", purpose=PURPOSE, actor="jutta")):
        with pytest.raises((StoreError, KnowledgeError, ExportError)) as error:
            act()
        assert str(s["public"].root) not in str(error.value)
    assert not (tmp_path / "a").exists() and not (tmp_path / "c").exists()
    assert s["articles"]._raw_version("bericht")["number"] == 1
    with pytest.raises(articles_module.PublicUnchecked) as error:
        s["articles"]._hidden_texts(record=False).within(articles_module._text(H))
    said = german(str(error.value))
    assert said.startswith("Der Text: ") and "öffentlichen Bereich gesperrt" in said
    assert ("ohne --workspace" in said and "knowledge migrate" in said) == (how in ("older version", "marks open"))


@pytest.mark.parametrize("how", ["older version", "marks open"])
def test_what_is_shown_keeps_its_page_and_says_why_nothing_of_the_text_is_on_it(setup, how):
    """A database that is damaged closes every page already, by the block rule of the originals."""
    s = setup
    review_and_approve(s)
    made = collection(s, title="Sammlung zur Reform der Altersvorsorge")
    hide_there(s)
    damage(s, how)
    # an empty form would look like a loss, so there is none
    version, passages = s["articles"].shown("bericht")
    assert version["body"] is None and version["title"] == "[gesperrt]"
    assert all(p["text"] is None for p in passages) and articles_module.not_asked(version["protected"])
    assert "nicht auf Wortlaut prüfbar" in german(version["protected"])
    assert "Der Text" in german(str(pytest.raises(KnowledgeError, s["articles"].editable, "bericht").value))
    assert s["articles"].articles()[0]["protected"] and not s["articles"].approval("bericht")["holds"]
    assert not s["exporter"].exports("bericht")
    assert made.collections()[0]["title"] == "[gesperrt]"
    assert s["articles"].problems("bericht")[0]["code"] == "protected"


def test_a_withdrawal_works_while_the_public_area_cannot_be_asked(setup):
    s = setup
    review_and_approve(s)
    made = collection(s, title="Sammlung zur Reform der Altersvorsorge")
    made.approve("sammlung", purpose=PURPOSE, actor="anna")
    hide_there(s)
    damage(s, "older version")
    assert made.withdraw("sammlung", note="doch nicht", actor="anna")["status"] == "withdrawn"
    assert s["articles"].set_status("bericht", "withdrawn", actor="anna", note="doch nicht")["status"] == "withdrawn"


def test_a_note_is_refused_and_a_comment_hidden_while_it_cannot_be_asked(setup):
    s = setup
    long = "Eine Anmerkung zum Text, lang genug für eine Suche."
    s["articles"].comment("bericht", long, actor="anna")
    hide_there(s)
    assert s["articles"].comments("bericht")[0]["text"] == long
    damage(s, "older version")
    assert s["articles"].comments("bericht")[0]["text"] is None
    with pytest.raises(KnowledgeError) as error:
        s["articles"].comment("bericht", long + " Noch eine.", actor="anna")
    assert str(error.value) == f"the text {articles_module.PUBLIC_OTHER_VERSION}"


def test_a_comment_that_repeats_it_is_refused_and_an_earlier_one_hidden(setup):
    s = setup
    s["articles"].comment("bericht", H, actor="anna")
    hide_there(s)
    assert s["articles"].comments("bericht")[0]["text"] is None
    with pytest.raises(KnowledgeError, match=f"repeats the wording of hidden claim A1 {THERE}; write it without"):
        s["articles"].comment("bericht", H, actor="anna")


def test_the_preview_does_not_show_the_text_of_a_cited_claim_that_repeats_it(setup):
    s = setup
    text = s["knowledge"].claim(s["claim"])["text"]
    assert text in s["exporter"].preview_html("bericht")
    hide_there(s, text)
    page = s["exporter"].preview_html("bericht")
    assert text not in page and "[gesperrt]" in page


@pytest.mark.parametrize("what", ["short", "open"])
def test_a_wording_there_without_its_mark_that_is_not_hidden_holds_nothing(setup, tmp_path, what):
    """Only a hidden wording could be overlooked; one too short to be searched never is searched."""
    s = setup
    k = there(s)
    claim = k.add_claim("Kurzes Wort" if what == "short" else H, kind="hypothese", rendering="interpretation",
                        actor="jutta")
    if what == "short":
        k.block("claim", claim, reason="privacy", actor="jutta")
    damage(s, "marks missing")
    review_and_approve(s)
    s["exporter"].export("bericht", tmp_path / "a", purpose=PURPOSE, actor="jutta")
    assert articles_module.public_marks_obstacles(s["ctx"], AUTHORITY) == []


@pytest.mark.parametrize("target", ["evidence", "claim"])
def test_a_hidden_quote_there_without_its_mark_is_an_obstacle(setup, target):
    s = setup
    hide_quote_there(s, QUOTE, target)
    assert articles_module.public_marks_obstacles(s["ctx"], AUTHORITY) == []
    with sqlite3.connect(s["public"].directory / "wissen.sqlite3") as db:
        db.execute("DELETE FROM wording_marks WHERE kind = 'quote'")
    assert articles_module.public_marks_obstacles(s["ctx"], AUTHORITY) == [
        f"the case {articles_module.PUBLIC_MARKS_WANTING}"]


@pytest.mark.parametrize("where", ["", f" {THERE}"])
def test_a_place_that_cannot_be_compared_is_said_so_in_german(where):
    cause = "(its wording cannot be read from its text now: the place cannot be compared)"
    for said in (german(f"its quote (evidence 2) is, lies within or holds the quote of hidden evidence 1{where} {cause}"),
                 german(f"[[S1 > …]]: the quoted place is, lies within or holds the quote of hidden evidence 1{where} "
                        f"{cause}")):
        assert "lässt sich nicht mit der Stelle des gesperrten Belegs 1" in said and "steht an der Stelle" not in said
        assert ("öffentlichen Bereichs" in said) == bool(where)


@pytest.mark.parametrize("act", ["approve", "export", "approve collection", "export collection"])
def test_a_wording_there_without_its_mark_stops_every_approval_and_output(setup, tmp_path, act):
    s = setup
    review_and_approve(s)
    made = collection(s)
    if act != "approve collection":
        made.approve("sammlung", purpose=PURPOSE, actor="anna")
    hide_there(s)
    damage(s, "marks missing")
    with pytest.raises((KnowledgeError, ExportError)) as error:
        {"approve": lambda: s["articles"].set_status("bericht", "approved", actor="anna", purpose="Ein zweiter Zweck"),
         "export": lambda: s["exporter"].export("bericht", tmp_path / "a", purpose=PURPOSE, actor="jutta"),
         "approve collection": lambda: made.approve("sammlung", purpose=PURPOSE, actor="anna"),
         "export collection": lambda: made.export("sammlung", tmp_path / "a", purpose=PURPOSE, actor="jutta"),
         }[act]()
    assert articles_module.PUBLIC_MARKS_WANTING in str(error.value) and not (tmp_path / "a").exists()
    first = error.value.obstacles[0] if isinstance(error.value, ExportError) else str(error.value)
    assert "knowledge migrate" in german(first) and "cannot be checked" not in german(first)


# -- what stays as it was --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("public", ["no knowledge", "nothing hidden"])
def test_without_anything_hidden_there_everything_goes_as_before(setup, tmp_path, public):
    s = setup
    if public == "nothing hidden":
        k = there(s)
        k.add_claim(H, kind="hypothese", rendering="interpretation", actor="jutta")
    s["articles"].save("bericht", with_text(s, H), actor="jutta")
    assert carries(WAYS["C"](s, tmp_path)) != []
    s["exporter"].export("bericht", tmp_path / "aus", purpose=PURPOSE, actor="jutta")
    assert s["exporter"].exports("bericht")[0]["holds"]
    assert (s["public"].directory / "wissen.sqlite3").exists() == (public != "no knowledge")


def test_nothing_is_written_in_the_public_area(setup, tmp_path):
    s = setup
    hide_quote_there(s, MARKED)
    before = (s["public"].directory / "wissen.sqlite3").read_bytes()
    for way in sorted(WAYS):
        WAYS[way](s, tmp_path)
    s["articles"].problems("bericht")
    assert (s["public"].directory / "wissen.sqlite3").read_bytes() == before


def test_what_a_draft_uses_is_counted_by_the_claims_of_the_workspace_only(setup):
    """``repeated_claims`` gives numbers of this workspace; a public number would name another claim."""
    s = setup
    hide_there(s)
    assert s["articles"]._hidden_texts(record=False).repeated_claims(articles_module._text(H)) == set()


def test_the_public_area_is_opened_once_for_one_reading(setup, monkeypatch):
    s = setup
    hide_there(s)
    opened = []
    real = articles_module._public_knowledge
    monkeypatch.setattr(articles_module, "_public_knowledge", lambda *given: opened.append(1) or real(*given))
    texts = s["articles"]._hidden_texts(record=False)
    for wording in (H, QUOTE, STATEMENT):
        texts.within(articles_module._text(wording))
    assert opened == [1]


# -- each condition on its own ---------------------------------------------------------------------------------------

def test_marks_made_another_way_there_are_an_obstacle_of_an_output(setup):
    s = setup
    there(s).add_claim("Ein offener Satz, der lang genug ist.", kind="hypothese", rendering="interpretation", actor="jutta")
    assert articles_module.public_marks_obstacles(s["ctx"], AUTHORITY) == []
    damage(s, "marks open")
    assert articles_module.public_marks_obstacles(s["ctx"], AUTHORITY) == [
        f"the case {articles_module.PUBLIC_MARKS_WANTING}"]


def test_a_claim_there_hidden_through_its_evidence_and_without_its_mark_is_an_obstacle(setup):
    s = setup
    hide_quote_there(s, QUOTE)              # the claim is not blocked itself; its text counts as hidden with its evidence
    with sqlite3.connect(s["public"].directory / "wissen.sqlite3") as db:
        db.execute("DELETE FROM wording_marks WHERE kind = 'claim'")
    assert articles_module.public_marks_obstacles(s["ctx"], AUTHORITY) == [
        f"the case {articles_module.PUBLIC_MARKS_WANTING}"]


def test_saving_while_it_cannot_be_asked_says_so_and_blames_no_passage(setup):
    s = setup
    hide_there(s)
    damage(s, "older version")
    with pytest.raises(KnowledgeError) as error:
        s["articles"].save("bericht", with_text(s, "Ein neuer Satz, lang genug zum Suchen."), actor="jutta")
    assert str(error.value) == f"the text {articles_module.PUBLIC_OTHER_VERSION}"


def test_a_title_beside_the_text_that_is_hidden_there_is_not_shown(setup):
    s = setup
    s["articles"].save("bericht", s["body"].split("\n", 2)[2], actor="jutta", title=H)
    assert s["articles"].version("bericht")["title"] == H
    hide_there(s)
    version = s["articles"].version("bericht")
    assert version["title"] == "[gesperrt]" and version["protected"] == "the title is hidden"


@pytest.mark.parametrize("what", ["its text", "its quote"])
def test_a_claim_is_not_handed_on_while_its_text_or_its_quote_cannot_be_asked(setup, what):
    """A text without a quote, and a quote with a text too short to be searched: each is asked on its own."""
    s = setup
    k = s["knowledge"]
    if what == "its text":
        claim = k.add_claim("Eine Aussage ohne Beleg, lang genug.", kind="hypothese", rendering="interpretation",
                            actor="jutta")
    else:
        claim = k.add_claim("Kurze Aussage", kind="quellenaussage", rendering="sinngemaess", actor="jutta")
        k.add_quote(claim, sha256=s["statement"].sha256, quote=QUOTE, actor="jutta")
    hide_there(s)
    assert k.hands_on_hidden(claim, s["articles"]._hidden_texts(record=False)) is None
    damage(s, "older version")
    assert k.hands_on_hidden(claim, s["articles"]._hidden_texts(record=False)) == \
        f"its text {articles_module.PUBLIC_OTHER_VERSION}"


def test_what_could_not_be_asked_once_is_not_asked_again_by_the_same_reading(setup):
    """One call gives one answer, also when the public area can be read again a moment later."""
    s = setup
    hide_there(s)
    texts = s["articles"]._hidden_texts(record=False)
    path = s["public"].directory / "wissen.sqlite3"
    damage(s, "older version")
    assert articles_module.not_asked(texts.reason(articles_module._text(H)))
    with sqlite3.connect(path) as db:
        db.execute(f"PRAGMA user_version = {knowledge_store.SCHEMA_VERSION}")
    assert articles_module.not_asked(texts.reason(articles_module._text(QUOTE)))
    assert s["articles"]._hidden_texts(record=False).reason(articles_module._text(QUOTE)) is None


# -- hidden is one thing, not to be asked now another ------------------------------------------------------------------

@pytest.mark.parametrize("own", [False, True])
def test_the_preview_does_not_show_the_text_of_an_unusable_claim_that_repeats_it(setup, own):
    s = setup
    k = s["knowledge"]
    text = "Eine noch nicht geprüfte Aussage, die ein Entwurf schon nennt."
    claim = k.add_claim(text, kind="hypothese", rendering="interpretation", actor="jutta")
    s["articles"].save("bericht", with_text(s, f"Dazu mehr [[A{claim}]]. {{: .einordnung}}"), actor="jutta")
    assert text in s["exporter"].preview_html("bericht")
    if own:
        k.block("claim", k.add_claim(text, kind="hypothese", rendering="interpretation", actor="jutta"),
                reason="privacy", actor="jutta")
    else:
        hide_there(s, text)
    page = s["exporter"].preview_html("bericht")
    assert text not in page and f"Aussage A{claim}: [gesperrt]" in page


def test_no_title_is_replaced_by_its_placeholder(setup):
    """The form shows ``[gesperrt]`` where a title cannot be checked now; saving it back keeps the title."""
    s = setup
    review_and_approve(s)
    title = "Sammlung zur Reform der Altersvorsorge"
    made = collection(s, title=title)
    hide_there(s)
    damage(s, "older version")
    for basis in (1, None):
        with pytest.raises(KnowledgeError, match="stands as \\[gesperrt\\]") as error:
            made.save("sammlung", [("bericht", 1)], title=made.version("sammlung")["title"], basis=basis, actor="jutta")
    assert "Bitte den Titel selbst eingeben" in german(str(error.value))
    assert len(made.versions("sammlung")) == 1 and made._stored_title(made._version("sammlung")) == title
    with sqlite3.connect(s["public"].directory / "wissen.sqlite3") as db:
        db.execute(f"PRAGMA user_version = {knowledge_store.SCHEMA_VERSION}")
    s["articles"].create("leer", title="Bericht ohne Fassung, lang genug", actor="jutta")
    assert s["articles"].editable("leer")[2] == "# Bericht ohne Fassung, lang genug\n\n"
    damage(s, "older version")
    with pytest.raises(KnowledgeError) as error:
        s["articles"].editable("leer")
    assert str(error.value) == f"the title {articles_module.PUBLIC_OTHER_VERSION}"


def test_a_collection_is_not_created_under_the_placeholder(setup):
    with pytest.raises(KnowledgeError, match="stands as"):
        Collections(setup["articles"]).create("neu", title="[gesperrt]", kind="dossier", actor="jutta")


def test_an_approval_the_workspace_itself_ended_is_not_said_to_be_uncheckable(setup):
    s = setup
    a = s["articles"]
    own = "Ein eigener Satz, den der Arbeitsbereich später sperrt."
    a.save("bericht", with_text(s, own), actor="jutta")
    review_and_approve(s)
    k = s["knowledge"]
    k.block("claim", k.add_claim(own, kind="hypothese", rendering="interpretation", actor="jutta"), reason="privacy",
            actor="jutta")
    hide_there(s)
    damage(s, "older version")
    version, passages = a.shown("bericht")
    assert [p["hidden"].startswith("repeats the wording of hidden claim") for p in passages if p["hidden"]].count(True) == 1
    approval = a.approval("bericht")
    assert not approval["holds"] and approval["unasked"] is None


def test_a_purpose_is_not_named_while_the_shares_cannot_be_read():
    assert articles_module.names_purpose([articles_module.SHARES_UNREADABLE])
    assert articles_module.names_purpose(["the title of the collection and the purpose cannot be checked"])
    assert not articles_module.names_purpose(["the title of the collection repeats something"])


def test_the_empty_form_of_a_hidden_title_stays_open(setup):
    s = setup
    s["articles"].create("leer", title=H, actor="jutta")
    hide_there(s)
    assert s["articles"].editable("leer")[2] == "# [gesperrt]\n\n"


def test_what_cannot_be_checked_is_not_said_to_be_hidden(setup):
    s = setup
    a = s["articles"]
    a.create("leer", title="Bericht ohne Fassung, lang genug", actor="jutta")
    a.save("bericht", with_text(s, "Noch ein Satz, lang genug zum Suchen."), actor="jutta")
    hide_there(s)
    damage(s, "older version")
    why = articles_module.PUBLIC_OTHER_VERSION
    long = max(p["position"] for p in a.passages("bericht") if articles_module.not_asked(p["hidden"]))
    for act, said in ((lambda: a.create("neu", title="Ein ganz neuer Titel, lang genug", actor="jutta"), f"the title {why}"),
                      (lambda: a.save("leer", "Kurz\n", actor="jutta"), f"the text {why}"),
                      (lambda: a.restore("bericht", 1, actor="jutta"), f"the text {why}"),
                      (lambda: a.propose("bericht", long, "Ein anderer Satz, lang genug.", actor="jutta"),
                       f"the text {why}"),
                      (lambda: a.review("bericht", long, asserts_fact=False, basis="keine_tatsache", actor="anna", result="ok"), f"the text {why}")):
        with pytest.raises(KnowledgeError) as error:
            act()
        assert str(error.value) == said and "nicht auf Wortlaut prüfbar" in german(said)


def test_what_is_hidden_there_is_said_in_german(setup):
    s = setup
    a = s["articles"]
    a.save("bericht", with_text(s, H), actor="jutta")
    [position] = [p["position"] for p in a.passages("bericht") if p["text"] and H in p["text"]]
    hide_there(s)
    for act in (lambda: a.propose("bericht", position, "Ein anderer Satz, lang genug.", actor="jutta"),
                lambda: a.review("bericht", position, asserts_fact=False, basis="keine_tatsache", actor="anna", result="ok"),
                lambda: a.restore("bericht", 2, actor="jutta"),
                lambda: a.comment("bericht", H, actor="jutta")):
        with pytest.raises(KnowledgeError) as error:
            act()
        said = german(str(error.value))
        assert "wiederholt den Wortlaut der gesperrten Aussage A1 des öffentlichen Bereichs" in said \
            or said == "Version 2 lässt sich nicht wiederherstellen: 1 Passagen gesperrt"
        assert "repeats" not in said and "hidden" not in said


def test_an_approval_that_cannot_be_checked_is_not_said_to_have_ended(setup, tmp_path):
    s = setup
    purpose = "Weitergabe an den Verband im Herbst"
    review_and_approve(s)
    s["articles"].set_status("bericht", "approved", actor="anna", purpose=purpose)
    s["exporter"].export("bericht", tmp_path / "aus", purpose=purpose, actor="jutta")
    made = collection(s, title="Sammlung zur Reform der Altersvorsorge")
    made.approve("sammlung", purpose=purpose, actor="anna")
    assert s["articles"].approval("bericht")["unasked"] is None and s["exporter"].exports("bericht")[0]["holds"]
    hide_there(s)
    damage(s, "older version")
    why = articles_module.PUBLIC_OTHER_VERSION
    [row] = s["exporter"].exports("bericht")
    assert not row["holds"] and row["purpose"] == "[gesperrt]" and f"the text {why}" in row["affected"]
    assert "the approval for this purpose no longer holds" not in row["affected"]
    assert s["articles"].approval("bericht")["unasked"] == made.approval("sammlung")["unasked"] == why
    assert s["articles"].articles()[0]["latest"]["unasked"] and made.collections()[0]["latest"]["unasked"]
    # what no message names either: the purpose that could not be checked
    assert not any(purpose in o for o in made.preflight("sammlung", purpose=purpose)["obstacles"])


def test_an_approval_that_cannot_be_told_now_is_not_said_to_be_missing(setup, tmp_path):
    s = setup
    review_and_approve(s)
    made = collection(s)
    made.approve("sammlung", purpose=PURPOSE, actor="anna")
    hide_there(s)
    damage(s, "older version")
    why = f"the text {articles_module.PUBLIC_OTHER_VERSION}"
    obstacles = s["exporter"].preflight("bericht", purpose=PURPOSE)["obstacles"]
    assert why in obstacles and not any("not approved" in o or "approve again" in o for o in obstacles)
    [label] = [o for o in obstacles if o.startswith("the label of case document ")]
    assert "case correct" not in label and "nicht auf Wortlaut prüfbar" in german(label)
    problems = [p["problem"] for p in made.problems("sammlung", purpose=PURPOSE)]
    assert why in problems and not any("not approved" in p for p in problems)
    for act in (lambda: s["exporter"].export("bericht", tmp_path / "a", purpose=PURPOSE, actor="jutta"),
                lambda: made.export("sammlung", tmp_path / "b", purpose=PURPOSE, actor="jutta")):
        with pytest.raises((ExportError, StoreError)):
            act()
    assert not (tmp_path / "a").exists() and not (tmp_path / "b").exists()
