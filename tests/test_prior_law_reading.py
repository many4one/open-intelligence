"""What the law said before, in a reading, in the tray and in the Redaktion (ADR-083, addendum of 31.12.2026).

V1 a rule names the earlier wording with a quote of the earlier law, or why there is none, never both, and old results stay
as they are; V2 earlier law is quoted there and nowhere else; V3 what is blocked, deleted or closed to Claude stays so for
earlier law; V4 the tray holds places, no words; V5 a quote taken over is that of the old text, also where the new one has
the same words; V6 a note of an article never gets the other text of an address unnoticed."""

import pytest

from open_intelligence.acquisition.deletion import delete_original
from open_intelligence.cases import prior_law
from open_intelligence.cases.store import CaseStore, FoundBy
from open_intelligence.data.original_store import OriginalRecord
from open_intelligence.knowledge import flowbuild, flownotes, flowtext, lesung_ablage, lesung_ansicht, lesung_frage
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.lesung import COVER, ReadingError, Repeats
from open_intelligence.knowledge.store import TEXT_PREPARE, KnowledgeStore
from open_intelligence.redaktion import lesung_cli
from test_lesung import CONSENT, NO_EXTERNAL, OPEN, add, changed, cite, entries, full, of, reading, runs, s  # noqa: F401
from test_lesung_redaktion import d, deliver, files, pages, view  # noqa: F401
from test_redaktion import post
from test_redaktion_library import shown

PAGE = "https://www.gesetze-im-internet.de/mustg/__1.html"
COPY = f"https://web.archive.org/web/20251001120000/{PAGE}"
WORDS = "Die Kosten dürfen höchstens 2,0 Prozent betragen."
SAME = "Erlaubt sind inländische Fonds."
SECRET = "Diese Randnotiz nennt Erika Muster mit Anschrift."
OLD = f"§ 1 Kosten\n{WORDS}\n§ 2 Fonds\n{SAME}\nStand vor der Änderung.\n{SECRET}\n"
RULE = "Die Kosten dürfen höchstens 1,0 Prozent betragen."


def earlier(s, text=OLD, url=COPY, *, law="MustG § 1", restrictions=OPEN):
    page = prior_law.page_of(url)
    record = OriginalRecord(text.encode(), "dip", "document", page.asked, page.asked, page.asked, "2026-11-20T10:00:00+00:00",
                            "text/plain", 200, {"title": "§ 1 MustG - Einzelnorm"})
    kept = s["ctx"].originals().put(record, restrictions=restrictions, authority=CONSENT).retrieval
    s["k"].stored_text(kept.sha256, "", TEXT_PREPARE)
    recht = prior_law.as_found(law, page, fetched="2026-11-20T10:00:00")
    CaseStore(s["ctx"]).add("f", kept.sha256, role="hint", label=prior_law.label(recht), authority=CONSENT, actor="jutta",
                            found_by=FoundBy.of("manual", recht=recht), link=page.link)
    return kept


@pytest.fixture
def v(d):  # noqa: F811
    d["old"] = earlier(d)
    return d


def with_old(r, v, **more) -> list[dict]:
    """Rule 1 with its earlier wording; rule 2 stands word for word in the old text and in the new one."""
    return changed(changed(entries(r, v), 1, bisher=cite(r, v["old"], WORDS), **more), 2, bisher=cite(r, v["old"], SAME))


def missing(r, v, art) -> dict:
    return {"neu": lambda: {"art": art, **cite(r, v["law"], RULE)}, "kein_gesetz": lambda: {"art": art, **cite(r, v["draft"], SAME)},
            "woanders": lambda: {"art": art, **cite(r, v["old"], SAME)},
            "nicht_gefunden": lambda: {"art": art, "gesucht": "Kosten, Prozent, Deckel"}}[art]()


ARTS = ("neu", "kein_gesetz", "woanders", "nicht_gefunden")


def hide(v, quote=SECRET, original="old"):
    claim = v["k"].add_verbatim_claim(sha256=v[original].sha256, quote=quote, actor="jutta")["claim"]
    v["k"].block("evidence", v["k"].evidence(claim)[0]["id"], reason="privacy", actor="jutta")


# -- handing out ---------------------------------------------------------------------------------------------------------

def test_the_session_finds_and_reads_earlier_law_by_its_own_key(v):
    r = reading(v)
    d = of(r, v["old"])
    assert (d.key, d.role, d.date) == ("R1", "recht", "")
    assert "| R1 | Bisheriges Recht | " in r.listing() and "MustG § 1, archivierte Fassung vom 01.10.2025" in r.listing()
    assert WORDS in r.read([d.kennung]) and "2,0" in r.search(["2,0 Prozent"], role="recht")
    assert r.search(["1,0 Prozent"], role="recht").startswith("0 Stellen")
    assert r.last_versions() == {of(r, v["law"]).kennung}
    assert v["old"].sha256 in {sha for proof in runs(v) for q in proof["requests"] for sha in q["originals"]}


def test_v3_earlier_law_closed_to_claude_is_counted_and_not_named(d):
    closed = earlier(d, "Geheimer alter Wortlaut des Gesetzes.\n", restrictions=NO_EXTERNAL)
    r = reading(d)
    assert closed.sha256 not in {x.sha256 for x in r.documents.values()} and "R1" in r.not_permitted
    assert closed.sha256[:12] not in r.listing() and "MustG" not in r.listing()


STATE = "Neugefasst durch Bek. v. 2.1.2002 I 42, 2909; zuletzt geändert durch Art. 1 G v. 1.2.2026 I Nr. 7"


def test_v3_the_state_of_a_law_is_read_from_the_text_that_may_be_shown_now(d):
    d["old"] = earlier(d, f"Stand:\n\n{STATE}\n\n{OLD}")
    order = deliver(d, with_old(reading(d), d))
    assert f"Stand laut Seite: {STATE}" in reading(d).listing() and STATE in shown(card(d, order))
    hide(d, "zuletzt geändert durch Art. 1 G v. 1.2.2026 I Nr. 7")
    assert "Stand laut Seite" not in reading(d).listing()
    said = shown(card(d, order)) + d["c"].get("/fall/f").text
    assert WORDS in said and "Art. 1 G" not in said and "laut dieser Fassung" not in said


def test_v3_a_state_hidden_as_a_quote_of_another_document_is_not_shown(d):
    d["old"] = earlier(d, f"Stand:\n\n{STATE}\n\n{OLD}")
    order = deliver(d, with_old(reading(d), d))
    d["other"] = add(d, "other", f"Anderes Papier. {STATE} Ende des Papiers.\n")
    hide(d, STATE, "other")
    assert WORDS in shown(card(d, order)) and "Art. 1 G" not in shown(card(d, order))


def test_v3_blocked_earlier_law_is_counted_as_blocked_and_not_offered(v):
    v["k"].block("text_version", v["k"].text_versions_of(v["old"].sha256)[0]["id"], reason="privacy", actor="jutta")
    assert prior_law.offered(v["ctx"], "f", authority=CONSENT) == {} and "R1" in prior_law.documents(v["ctx"], "f")
    r = reading(v)
    assert r.blocked == ["R1"] and "MustG" not in r.listing() and "Gesperrt und nicht gelesen: 1" in r.listing()


def test_v3_a_short_wording_hidden_in_earlier_law_is_not_repeated(v):
    assert not Repeats(v["k"], "f")("Sie heißt Erika Muster.")
    hide(v, "Erika Muster")
    assert Repeats(v["k"], "f")("Sie heißt Erika Muster.")


def test_v3_a_hidden_quote_of_earlier_law_is_covered_and_cannot_be_quoted(v):
    e = changed(entries(reading(v), v), 1, bisher=cite(reading(v), v["old"], SECRET))
    assert reading(v).problems(e) == []
    hide(v)
    r = reading(v)
    assert "Erika Muster" not in r.read([of(r, v["old"]).kennung]) and COVER in of(r, v["old"]).text
    assert any("bisher" in p for p in r.problems(e))
    assert Repeats(v["k"], "f")(SECRET)


# -- the check -----------------------------------------------------------------------------------------------------------

def test_v1_a_rule_with_its_earlier_wording_or_the_reason_for_none_holds(v):
    r = reading(v)
    assert r.problems(entries(r, v)) == [] and r.problems(with_old(r, v)) == []
    for art in ARTS:
        assert r.problems(changed(entries(r, v), 1, bisher_fehlt=missing(r, v, art))) == [], art


@pytest.mark.parametrize("change", [
    lambda r, v: {"bisher": cite(r, v["old"], WORDS), "bisher_fehlt": missing(r, v, "neu")},
    lambda r, v: {"bisher": {**cite(r, v["old"], WORDS), "zitat": "Die Kosten dürfen höchstens 3,0 Prozent betragen."}},
    lambda r, v: {"bisher": cite(r, v["draft"], SAME)}, lambda r, v: {"bisher": cite(r, v["letter"], "Der Musterverband (MV)")},
    lambda r, v: {"bisher": {**cite(r, v["old"], WORDS), "gesetz": "MustG"}}, lambda r, v: {"bisher": "2,0 Prozent"},
    lambda r, v: {"bisher": {}}, lambda r, v: {"bisher_fehlt": {}}, lambda r, v: {"bisher_fehlt": {"art": ["neu"]}},
    lambda r, v: {"bisher_fehlt": {"art": "neu"}}, lambda r, v: {"bisher_fehlt": {"art": "kein_gesetz"}},
    lambda r, v: {"bisher_fehlt": {"art": "kein_gesetz", "gesucht": "Kosten"}},
    lambda r, v: {"bisher_fehlt": {**missing(r, v, "woanders"), "art": "kein_gesetz"}},
    lambda r, v: {"bisher_fehlt": {**missing(r, v, "neu"), "art": "woanders"}},
    lambda r, v: {"bisher_fehlt": {"art": "kein_gesetz", **cite(r, v["letter"], "Der Musterverband (MV)")}},
    lambda r, v: {"bisher_fehlt": {"art": "nicht_gefunden", "gesucht": " "}},
    lambda r, v: {"bisher_fehlt": {"art": "nicht_gefunden", "gesucht": "a [[S1]]"}},
    lambda r, v: {"bisher_fehlt": {"art": "unbekannt", "gesucht": "Kosten"}},
    lambda r, v: {"bisher_fehlt": {"art": "nicht_gefunden", "gesucht": "Kosten", "zitat": "Worte"}},
    lambda r, v: {"bisher_fehlt": {**missing(r, v, "neu"), "gesucht": "x"}}])
def test_v1_anything_else_is_a_fault(v, change):
    r = reading(v)
    assert r.problems(changed(entries(r, v), 1, **change(r, v)))


def test_v2_earlier_law_is_quoted_nowhere_else(v):
    r = reading(v)
    old = cite(r, v["old"], SAME)
    for nr in (1, 3):
        assert any("isherige" in p or "Fassung" in p for p in r.problems(changed(entries(r, v), nr, **old)))
    assert any("erstmals" in p for p in r.problems(changed(entries(r, v), 2, erstmals=old)))
    assert any("gehört nicht" in p for p in r.problems(changed(entries(r, v), 3, bisher=old)))


def test_an_answer_rests_on_the_earlier_law_it_cites_and_on_all_of_it_when_nothing_was_found(v):
    other = earlier(v, "§ 9 Anderes Gesetz\nGanz andere Worte stehen hier im alten Recht.\n", COPY.replace("__1", "__9"))
    r = reading(v)
    shas = lambda docs: {x.sha256 for x in docs}  # noqa: E731
    assert not {v["old"].sha256, other.sha256} & shas(r.rested(entries(r, v)))
    assert shas(r.cited(with_old(r, v))) >= {v["old"].sha256} and other.sha256 not in shas(r.rested(with_old(r, v)))
    where = changed(entries(r, v), 1, bisher_fehlt=missing(r, v, "woanders"))
    assert v["old"].sha256 in shas(r.cited(where)) & shas(r.rested(where))
    none = changed(entries(r, v), 1, bisher_fehlt=missing(r, v, "nicht_gefunden"))
    assert {v["old"].sha256, other.sha256} <= shas(r.rested(none)) and v["old"].sha256 not in shas(r.cited(none))


def test_the_check_asks_when_the_new_rule_stands_in_the_earlier_law(v):
    r = reading(v)
    assert "Nr. 2: Die neue Regel steht wörtlich schon im bisherigen Recht" in r.check(with_old(r, v))[1]
    assert "Nr. 1: Die neue" not in r.check(with_old(r, v))[1]


def test_a_rule_that_only_moved_is_no_question(v):
    r = reading(v)
    assert "Nr. 2: Die neue Regel" not in r.check(changed(entries(r, v), 2, bisher_fehlt=missing(r, v, "woanders")))[1]


def test_the_check_asks_when_nothing_was_found_and_the_case_holds_earlier_law(d):
    asks = "Nr. 1: Im Fall liegt bisheriges Recht"
    none = lambda r: r.check(changed(entries(r, d), 1, bisher_fehlt=missing(r, d, "nicht_gefunden")))[1]  # noqa: E731
    assert asks not in none(reading(d))
    closed = earlier(d, "Geheimer alter Wortlaut des Gesetzes.\n", restrictions=NO_EXTERNAL)
    said = none(reading(d))
    assert asks in said and closed.sha256[:12] not in said and "MustG" not in said and asks not in reading(d).check(entries(reading(d), d))[1]


def test_the_report_says_that_it_leaves_it_out(v):
    r = reading(v)
    assert "Bisher und neu" in full(r, with_old(r, v)) and "Bisher und neu" not in full(r, entries(r, v))


# -- the tray ------------------------------------------------------------------------------------------------------------

def test_v4_the_tray_holds_no_words_of_the_earlier_law(v):
    deliver(v, with_old(reading(v), v))
    for art in ("neu", "kein_gesetz", "woanders"):
        deliver(v, changed(entries(reading(v), v), 1, bisher_fehlt=missing(reading(v), v, art)))
    kept = files(v)
    assert '"bisher"' in kept and "bisher_fehlt" in kept and "zitat\"" not in kept
    assert WORDS not in kept and SAME not in kept and "2,0 Prozent" not in kept


@pytest.mark.parametrize("change", [
    lambda e: e["bisher"].update(zitat="Worte"), lambda e: e["bisher"].pop("start"), lambda e: e.update(bisher="x"),
    lambda e: e.update(bisher_fehlt={"art": "nicht_gefunden", "gesucht": "x"}),
    lambda e: e.update(bisher=None, bisher_fehlt={"art": "neu"}), lambda e: e.update(bisher=None, bisher_fehlt={"art": "x"}),
    lambda e: e.update(bisher=None, bisher_fehlt={"art": "nicht_gefunden", "gesucht": "x", "zitat": "Worte"}),
    lambda e: e.update(bisher=None, bisher_fehlt={**e["bisher"], "art": "neu", "zitat": "Worte"})])
def test_v4_a_changed_result_is_refused(v, change):
    order = deliver(v, with_old(reading(v), v))
    kept = v["orders"].result(order)["eintraege"]
    assert lesung_ablage._well_formed(kept)
    change(next(e for e in kept if e["nr"] == 1))
    assert not lesung_ablage._well_formed(kept)


# -- the pages -----------------------------------------------------------------------------------------------------------

def card(v, order, **params) -> str:
    query = "&".join(["ansicht=bisher", *(f"{k}={x}" for k, x in params.items())])
    answer = v["c"].get(f"/auftraege/{order}?{query}")
    assert answer.status_code == 200, answer.text
    return answer.text


def test_the_card_shows_old_and_new_wording_with_the_text_each_is_from(v):
    page = card(v, deliver(v, with_old(reading(v), v)))
    said = " ".join(shown(page).split())
    old, new = said.index(WORDS), said.index(RULE)
    assert said.index("Bisher", said.index("§ 1")) < old < new < said.index("Was es bedeutet")
    assert "archivierte Fassung vom 01.10.2025" in said and COPY in page and "Text von gesetze-im-internet.de, nicht die amtliche Verkündung." in said
    assert "Erklärung der KI, kein Wortlaut" in said and "Mehr darf es nicht kosten." in said
    assert "teil=bisher" in page and "/textfassung/" in page


SENTENCES = {"neu": "Diese Vorschrift ist neu.", "kein_gesetz": "Bisher gab es dazu kein Gesetz.",
             "woanders": "Das stand bisher an anderer Stelle.", "nicht_gefunden": "Die alte Fassung liegt nicht vor."}


@pytest.mark.parametrize("art", ARTS)
def test_the_card_says_one_sentence_where_there_is_no_earlier_wording(v, art):
    said = shown(card(v, deliver(v, changed(entries(reading(v), v), 1, bisher_fehlt=missing(reading(v), v, art)))))
    first = said[:said.index("Nur inländische Fonds")]          # the card of rule 2 follows, whose result says nothing of it
    assert [key for key, sentence in SENTENCES.items() if sentence in first] == [art]
    assert ("Kosten, Prozent, Deckel" in first) == (art == "nicht_gefunden") == ("So war es bei der Recherche" in first)
    assert ("Das ist die Einschätzung der KI" in first) == (art != "nicht_gefunden")
    assert "Das bisherige Recht ist hier nicht erfasst." in said and "nicht erfasst" not in first


def test_v1_an_old_result_stays_readable_and_says_that_it_does_not_tell(v):
    order = deliver(v)
    assert shown(card(v, order)).count("Das bisherige Recht ist hier nicht erfasst.") == 2
    assert not any(sentence in shown(card(v, order)) for sentence in SENTENCES.values())
    assert "Bisheriges Recht" not in shown(v["c"].get(f"/auftraege/{order}?ansicht=regeln").text)


def hidden_rule(v, order):
    said = " ".join(shown(card(v, order)).split()) + pages(v, order)
    assert "Mehr darf es nicht kosten." not in said and WORDS not in said
    assert 1 not in view(v, order).by
    with pytest.raises(ReadingError):
        view(v, order).quoted(1, "bisher")


@pytest.mark.parametrize("how", ["quote", "text", "deleted", "elsewhere"])
def test_v3_what_is_blocked_in_the_earlier_law_takes_its_rule_off_the_pages(v, how):
    order = deliver(v, with_old(reading(v), v))
    assert 1 in view(v, order).by
    if how == "quote":
        hide(v, WORDS)
    elif how == "text":
        v["k"].block("text_version", v["k"].text_versions_of(v["old"].sha256)[0]["id"], reason="privacy", actor="jutta")
    elif how == "deleted":
        assert delete_original(v["ctx"], CONSENT, v["old"].retrieval_id, actor="jutta").complete
    else:                                                   # the same words, hidden as a quote of another document
        v["other"] = add(v, "other", f"Anderes Papier. {WORDS} Ende des Papiers.\n")
        hide(v, WORDS, "other")
    hidden_rule(v, order)


def test_v3_the_quote_that_shows_a_law_was_missing_is_looked_at_too(v):
    order = deliver(v, changed(entries(reading(v), v), 1, bisher_fehlt=missing(reading(v), v, "woanders")))
    hide(v, SAME)
    assert 1 not in view(v, order).by


def test_v3_search_words_that_repeat_hidden_wording_take_the_entry_off_the_page(v):
    said = {"art": "nicht_gefunden", "gesucht": SECRET}
    order = deliver(v, changed(entries(reading(v), v), 1, bisher_fehlt=said))
    assert 1 in view(v, order).by
    hide(v)
    assert 1 not in view(v, order).by and "Erika Muster" not in card(v, order)


def as_other(v, name, role, **more):
    """The document counts as something else in the case from now on."""
    cases = CaseStore(v["ctx"])
    [member] = [m for m in cases.members("f") if m.sha256 == v[name].sha256]
    cases.remove("f", member.id, reason="Versuch", actor="jutta", authority=CONSENT)
    cases.add("f", member.sha256, role=role, label="Umgestuft", authority=CONSENT, actor="jutta", link=PAGE,
              found_by=FoundBy.of("manual", **more))


RECHT = {"recht": {"gesetz": "MustG § 1", "archiv": "2025-10-01", "abgerufen": "2026-11-20"}}


@pytest.mark.parametrize("name, gone, stays", [("law", {1, 2}, {3, 4}), ("draft", {2}, {1, 3, 4}), ("letter", {3, 4}, {1, 2})])
def test_v2_what_became_earlier_law_is_shown_as_no_rule_and_no_statement(v, name, gone, stays):
    order = deliver(v)
    as_other(v, name, "hint", **RECHT)
    now = view(v, order)
    assert not gone & set(now.by) and stays <= set(now.by)


@pytest.mark.parametrize("art, name, role, more", [("bisher", "old", "target", {"date": "2025-01-01"}), ("woanders", "old", "source", {}),
                                                   ("neu", "law", "hint", RECHT), ("kein_gesetz", "draft", "hint", RECHT)])
def test_v2_what_shows_the_law_before_must_still_count_as_that(v, art, name, role, more):
    said = {"bisher": cite(reading(v), v["old"], WORDS)} if art == "bisher" else {"bisher_fehlt": missing(reading(v), v, art)}
    order = deliver(v, changed(entries(reading(v), v), 1, **said))
    assert 1 in view(v, order).by
    as_other(v, name, role, **more)
    assert 1 not in view(v, order).by


def test_earlier_law_taken_out_of_the_case_takes_its_rule_off_the_pages(v):
    order = deliver(v, with_old(reading(v), v))
    [member] = [m for m in CaseStore(v["ctx"]).members("f") if m.recht]
    CaseStore(v["ctx"]).remove("f", member.id, reason="Versuch", actor="jutta", authority=CONSENT)
    hidden_rule(v, order)


# -- into the text of a person --------------------------------------------------------------------------------------------

def test_v5_the_quote_taken_over_is_that_of_the_old_text(v):
    order = deliver(v, with_old(reading(v), v))
    texts = Articles(KnowledgeStore(v["ctx"], CONSENT))
    texts.create("mein-text", title="Mein Text", actor="jutta", flow="bericht",
                 body=f"# Mein Text\n\nErster Absatz.\n\n{flowtext.LIMITS}\n\n- **Zitat:** Geprüft.\n")
    base = f"/auftraege/{order}/nr/2/uebernehmen"
    page = v["c"].get(f"{base}?ergebnis=1&teil=bisher").text
    assert "archivierte Fassung vom 01.10.2025" in shown(page) and 'name="teil" value="bisher"' in page
    place = lesung_ansicht.articles.quote_places(texts.shown("mein-text")[0]["body"])[0]["position"]
    given = {"ergebnis": "1", "text": "mein-text", "stelle": str(place)}
    assert post(v["c"], base, page, teil="bisher", basis_version="1", **given).status_code == 303
    assert post(v["c"], base, page, basis_version="2", **given).status_code == 303
    k = v["k"]
    made = {k.rests_on([c["id"]])[c["id"]]["originals"][0]: c for c in k.claims() if SAME in c["text"]}
    assert set(made) == {v["old"].sha256, v["law"].sha256}
    assert "(archivierte Fassung vom 01.10.2025)" in made[v["old"].sha256]["text"] and not made[v["old"].sha256]["case_name"]
    assert view(v, order).locked(2, actor="jutta", part="bisher") == made[v["old"].sha256]["id"]        # used again
    assert view(v, order).locked(2, actor="jutta") == made[v["law"].sha256]["id"]
    assert v["c"].get(f"{base}?ergebnis=1&teil=quatsch").status_code == 400
    assert v["c"].get(base.replace("/nr/2/", "/nr/3/") + "?ergebnis=1&teil=bisher").status_code == 400


# -- a short question ----------------------------------------------------------------------------------------------------

def test_v3_a_question_sends_the_old_wording_only_if_the_earlier_law_may_go_out(v):
    shown_now = view(v, deliver(v, with_old(reading(v), v)))
    question, old = "Was kosteten 2,0 Prozent und wie ist es bei den Kosten?", v["old"].sha256
    chosen = lesung_frage.choose(shown_now, question, lambda sha: True)
    assert 1 in {e["nr"] for e in chosen}
    sent = lesung_frage._as_sent(shown_now, shown_now.by[1])
    assert sent["bisher"]["zitat"] == WORDS and "MustG § 1" in sent["bisher"]["dokument"]
    assert not {1, 2} & {e["nr"] for e in lesung_frage.choose(shown_now, question, lambda sha: sha != old)}
    assert "bisher" not in lesung_frage._as_sent(view(v, deliver(v)), entries(reading(v), v)[0])


def answer_page(v, made) -> str:
    """The page of a follow-up whose answer names rule 1 (kept as ``lesung_frage.ask`` keeps one; no model is asked)."""
    order = deliver(v, made)
    v["orders"].keep_followup(order, {
        "frage": "Wie war es?", "von": "jutta", "ergebnis": 1, "antwort": [{"text": "Früher war mehr erlaubt.", "nr": [1]}], "offen": "",
        "gesendet": 1, "von_eintraegen": 6, "beruht_auf": {"1": [1]}, "modell": "m", "konfiguration": {}, "nachweis": "0" * 32,
        "prompt_sha256": "0" * 64, "token": {"input": 1, "output": 1}, "kosten_usd": 0.1, "ort": "external", "unbeantwortet": 0})
    return f"/auftraege/{order}/nachfrage/1"


def test_v5_an_answer_shows_the_old_and_the_new_wording_apart_each_with_its_button(v):
    place = answer_page(v, with_old(reading(v), v))
    Articles(KnowledgeStore(v["ctx"], CONSENT)).create("mein-text", title="T", actor="jutta", flow="bericht",
                                                       body=f"# T\n\nEin Absatz.\n\n{flowtext.LIMITS}\n\n- **Zitat:** Geprüft.\n")
    for query in ("", "?text=mein-text"):
        page = v["c"].get(place + query).text
        said, base = shown(page), place.removesuffix("/nachfrage/1") + "/nr/1/uebernehmen?ergebnis=1"
        assert said.index("Bisher", said.index("Zitate dazu")) < said.index(WORDS) < said.index("Neu", said.index(WORDS)) < said.index(RULE)
        base += "&amp;text=mein-text" if query else ""
        old, new = page.index(f'href="{base}&amp;teil=bisher"'), page.index(f'href="{base}"')
        assert page.index(WORDS) < old < page.index(RULE) < new and "archivierte Fassung vom 01.10.2025" in said
    hide(v, WORDS)
    assert WORDS not in v["c"].get(place).text and "Früher war mehr erlaubt." not in v["c"].get(place).text


@pytest.mark.parametrize("art", ARTS)
def test_v1_an_answer_shows_why_there_is_no_earlier_wording(v, art):
    page = v["c"].get(answer_page(v, changed(entries(reading(v), v), 1, bisher_fehlt=missing(reading(v), v, art)))).text
    assert SENTENCES[art] in shown(page) and ("teil=bisher" in page) == (art != "nicht_gefunden")


def test_an_answer_with_a_rule_that_tells_nothing_of_before_stays_as_it_was(v):
    page = v["c"].get(answer_page(v, None)).text
    assert RULE in page and "teil=bisher" not in page and "<h3>" not in page and "nicht erfasst" not in page


def test_the_instruction_explains_every_part_of_the_earlier_law_that_is_sent(v):
    sent = set()
    for change in ({"bisher": cite(reading(v), v["old"], WORDS)}, *({"bisher_fehlt": missing(reading(v), v, art)} for art in ARTS)):
        now = view(v, deliver(v, changed(entries(reading(v), v), 1, **change)))
        sent |= set(lesung_frage._as_sent(now, now.by[1])["bisher"])
    assert sent == {"satz", "zitat", "dokument", "gesucht"} and "Das Feld bisher" in lesung_frage.SYSTEM
    explained = lesung_frage.SYSTEM.split("Das Feld bisher", 1)[1]
    assert all(name in explained for name in sent)


def test_the_instruction_calls_new_only_what_a_rule_with_earlier_law_says(v):
    now = view(v, deliver(v, with_old(reading(v), v)))
    assert "bisher" not in lesung_frage._as_sent(now, now.by[3])          # the words of a party go out too, and are no new law
    said = lesung_frage.SYSTEM
    assert "Bei einer Regel mit dem Feld bisher ist das zitat außerhalb von bisher der neue oder vorgeschlagene Text" in said
    assert said.count("außerhalb von bisher") == 1 and "Steht ein hinweis dabei, gilt der hinweis." in said
    assert "Dass eine alte Fassung nicht vorliegt, heißt nicht, dass es kein Gesetz gab." in said
    assert "Geht es um beides, sagst du bei jedem Satz klar, ob er das bisherige oder das neue Recht meint." in said


FORMER = "Neu vorgeschlagen, steht nicht mehr in der letzten gelesenen Fassung"


def test_a_rule_only_an_earlier_version_held_is_not_called_new(v):
    proposed = "Die Kosten dürfen höchstens 1,5 Prozent betragen."
    r = reading(v)
    former = cite(r, v["draft"], proposed)
    made = changed(with_old(r, v, **former, erstmals=former), 5, ergebnis="herausgenommen")
    place = answer_page(v, made)
    answer = v["c"].get(place).text
    own = card(v, place.split("/")[2]).split('id="nr-1"')[1].split('id="nr-2"')[0]
    for page in (answer, own):
        assert proposed in shown(page) and f"<h3>{FORMER}</h3>" in page and "<h3>Neu</h3>" not in page
    now = card(v, deliver(v, with_old(r, v)))
    assert "<h3>Neu</h3>" in now and FORMER not in now


def test_v3_that_nothing_was_found_rests_on_every_earlier_law(v):
    shown_now = view(v, deliver(v, changed(entries(reading(v), v), 1, bisher_fehlt=missing(reading(v), v, "nicht_gefunden"))))
    assert v["old"].sha256 in lesung_frage._originals(shown_now, shown_now.by[1], lesung_frage._held(shown_now))
    [member] = [m for m in CaseStore(v["ctx"]).members("f") if m.recht]
    CaseStore(v["ctx"]).remove("f", member.id, reason="Versuch", actor="jutta", authority=CONSENT)
    held = lesung_frage._held(shown_now)
    assert v["old"].sha256 in lesung_frage._originals(shown_now, shown_now.by[1], held)
    assert v["old"].sha256 not in lesung_frage._originals(shown_now, shown_now.by[2], held)


def test_v3_an_entry_about_what_is_missing_rests_on_the_earlier_law_too(v):
    shown_now = view(v, deliver(v))
    assert shown_now.by[6]["typ"] == "fehlen"
    assert v["old"].sha256 in lesung_frage._originals(shown_now, shown_now.by[6], lesung_frage._held(shown_now))
    assert 6 not in {e["nr"] for e in lesung_frage.choose(shown_now, "Nr. 6", lambda sha: sha != v["old"].sha256)}


def test_v3_earlier_law_rejected_since_the_question_counts_still(v):
    shown_now = view(v, deliver(v, changed(entries(reading(v), v), 1, bisher_fehlt=missing(reading(v), v, "nicht_gefunden"))))
    [member] = [m for m in CaseStore(v["ctx"]).members("f") if m.recht]
    CaseStore(v["ctx"]).review("f", [member.id], "rejected", actor="jutta")
    held = lesung_frage._held(shown_now)
    assert v["old"].sha256 in held["earlier"] & lesung_frage._originals(shown_now, shown_now.by[1], held)
    assert v["old"].sha256 in lesung_frage._originals(shown_now, shown_now.by[6], held)


# -- the notes of an article -----------------------------------------------------------------------------------------------

@pytest.fixture
def noted(d):  # noqa: F811
    """An article whose note names the page of the law: stored twice under this address, before and after the change."""
    d["old"] = earlier(d, url=PAGE)
    text = f"§ 1 Kosten\n{RULE}\n§ 2 Fonds\n{SAME}\nStand nach der Änderung.\n"
    d["new"] = d["ctx"].originals().put(
        OriginalRecord(text.encode(), "dip", "document", PAGE, PAGE, PAGE, "2026-12-20T10:00:00+00:00", "text/plain", 200, {}),
        restrictions=OPEN, authority=CONSENT).retrieval
    Articles(d["k"]).create("kosten", title="Kosten", actor="jutta", flow="bericht", body=(
        f"# Kosten\n\nEs gilt ein Deckel.[1]({PAGE})\n\n## Quellen\n\n1. [MustG]({PAGE})\n\n{flowtext.LIMITS}\n\n- **Zitat:** Geprüft.\n"))
    return d


def look(d, quote, **more):
    notes = flownotes.Notes(KnowledgeStore(d["ctx"], CONSENT), "kosten")
    return notes.look_up(flownotes.items_of([{"nummer": 1, "zitat": quote, **more}]), actor="jutta")[0]


def kennung(d, name) -> str:
    return f"{d[name].sha256[:12]}-{d['k'].text_versions_of(d[name].sha256)[0]['sha256'][:12]}"


def test_v6_words_that_stand_in_both_texts_need_the_text_named(noted):
    item = look(noted, SAME)
    assert "mehreren gespeicherten Fassungen" in item.said
    assert kennung(noted, "old") in item.said and kennung(noted, "new") in item.said
    for name in ("old", "new"):
        item = look(noted, SAME, kennung=kennung(noted, name))
        assert not item.said and item.document.sha256 == noted[name].sha256
        assert ("bisheriges Recht" in item.remark) == (name == "old")
    assert "kennung" in look(noted, SAME, kennung="0" * 12 + "-" + "0" * 12).said


@pytest.mark.parametrize("name", ["old", "new"])
@pytest.mark.parametrize("wide", [False, True])
def test_v6_words_hidden_in_one_of_the_texts_name_none(noted, name, wide):
    """Whichever of the two is read first (by its digest): one of the two names is behind the other."""
    hide(noted, SAME if wide else "inländische Fonds", name)
    said = look(noted, "inländische Fonds").said
    assert said.startswith("nicht prüfbar") and kennung(noted, "old") not in said and kennung(noted, "new") not in said


@pytest.mark.parametrize("name", ["old", "new"])
def test_v6_an_article_is_built_with_the_text_that_was_named(noted, name):
    def build(**more):
        plan = flowbuild.plan_of({"quellen": [{"kuerzel": "g", "name": "MustG", "adresse": PAGE}],
                                  "zitate": [{"marke": "fonds", "quelle": "g", "zitat": SAME, **more}]})
        made = flowbuild.Build(KnowledgeStore(noted["ctx"], CONSENT), "neu", "# Neu\n\nNur inländische.{fonds}\n", plan)
        made.look(actor="jutta")
        return made
    assert "mehreren gespeicherten Fassungen" in "".join(build().problems)
    made = build(kennung=kennung(noted, name))
    assert made.problems == []
    made.save(basis=None, actor="jutta", tools="Claude")
    k = noted["k"]
    assert [k.rests_on([c["id"]])[c["id"]]["originals"] for c in k.claims() if SAME in c["text"]] == [[noted[name].sha256]]


def test_v6_words_of_the_old_text_alone_are_said_to_be_old(noted):
    assert "bisheriges Recht, Fassung abgerufen am 20.11.2026" in look(noted, WORDS).remark
    item = look(noted, RULE)
    assert not item.said and not item.remark and item.document.sha256 == noted["new"].sha256


def closed_text(noted, name):
    k = noted["k"]
    k.block("text_version", k.text_versions_of(noted[name].sha256)[0]["id"], reason="privacy", actor="jutta")


UNCHECKED = "1 weitere Fassung nicht prüfbar"


def test_v6_a_text_that_cannot_be_checked_is_said_and_not_whether_it_holds_the_words(noted):
    assert UNCHECKED not in look(noted, RULE).remark
    new = kennung(noted, "new")
    closed_text(noted, "old")
    both, one = look(noted, SAME), look(noted, RULE)            # the old text holds the first of the two only
    assert not both.said and both.document.sha256 == noted["new"].sha256 and both.remark == one.remark == UNCHECKED
    assert UNCHECKED in look(noted, "Diese Worte stehen nirgends.").said
    assert look(noted, SAME, kennung=new).remark == ""        # somebody said which text is meant


def test_v6_several_texts_that_cannot_be_checked_are_counted_in_plain_german(noted):
    text = "§ 1 Kosten\nEine dritte Fassung derselben Seite.\n"
    noted["third"] = noted["ctx"].originals().put(
        OriginalRecord(text.encode(), "dip", "document", PAGE, PAGE, PAGE, "2026-12-22T10:00:00+00:00", "text/plain", 200, {}),
        restrictions=OPEN, authority=CONSENT).retrieval
    look(noted, RULE)                                           # makes the text versions
    closed_text(noted, "old")
    closed_text(noted, "third")
    assert look(noted, RULE).remark == "2 weitere Fassungen nicht prüfbar"
    assert "(2 weitere Fassungen nicht prüfbar)" in look(noted, "Diese Worte stehen nirgends.").said


def test_v6_a_new_text_that_cannot_be_checked_is_said_beside_the_old_one(noted):
    look(noted, SAME)                                           # makes the text version of the new one
    closed_text(noted, "new")
    remark = look(noted, SAME).remark
    assert "bisheriges Recht" in remark and UNCHECKED in remark


def test_v6_which_text_is_meant_is_asked_before_whether_one_may_be_passed_on(noted, monkeypatch):
    monkeypatch.setattr(flownotes.Notes, "_not_passable", lambda self, sha: "no")
    assert "mehreren gespeicherten Fassungen" in look(noted, SAME).said
    assert look(noted, RULE).said == "die Quelle darf nicht weitergegeben werden"


def test_the_command_looks_in_earlier_law_only(v, capsys):
    common = ["--case", "f", "--extern-erlauben", "--store", str(v["root"]), "--workspace", "fall", "--actor", "jutta"]
    assert lesung_cli.main(["suchen", "Fonds", "--rolle", "recht", *common]) == 0
    out = capsys.readouterr().out
    assert "| R1 |" in out and "| T" not in out
