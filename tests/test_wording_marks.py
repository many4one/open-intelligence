"""#204 (ADR-081): hidden wordings are found from the text that is checked, by a stored fingerprint.

Every claim text and every quote stores a mark of the first ``MARK_CHARS`` (16) normalized characters of its core,
the wording without quotation marks and sentence punctuation at its ends (#207, Paket 2b; before: the first
``MIN_REUSE_CHARS`` characters of the whole wording) (``wording_marks``). ``HiddenWordings.within(text)`` takes the claims and quotes whose mark is the fingerprint of
a place in the text as candidates and decides only on them, by the rules that held before. Iterating the same
object reads every claim and quote as before; it is the reference here.

Held here:

- the fingerprint follows the comparison of wordings (white space, case, the bound of 20 characters);
- every way a text is written, changed, emptied or migrated leaves a true mark or none;
- ``within`` gives exactly what the reading of everything gives, on stores with blocks of claims, of evidence
  and of text versions, and on generated stores;
- a mark that is not computed, or marks of another procedure, refuse the question and never answer „nothing“;
  the next opening for writing makes them good.
"""

import random
import sqlite3

import pytest

from open_intelligence.cli_common import context
from open_intelligence.data.original_store import StoreError
from open_intelligence.knowledge import store as knowledge_store
from open_intelligence.knowledge.articles import Articles, _norm
from open_intelligence.knowledge.store import (MARK_PROCEDURE, MARK_SHORT, MIN_REUSE_CHARS, KnowledgeError,
                                              KnowledgeStore, marks_within, wording_mark, wording_norm)
from open_intelligence.knowledge.erasure import MARK_CHARS
from test_k3a_redaktion import root  # noqa: F401
from test_knowledge import AUTHORITY, put

SECRET = "Der Vorstand hat die Rückstellung für das Verfahren um vierzig Millionen Euro erhöht."
OTHER = "Die Aufsicht hat dem Institut eine Frist von sechs Wochen für die Nachbesserung gesetzt."
SOURCE = ("Protokoll der Sitzung. Der Verband fordert, den Kostendeckel im Standarddepot auf einen Prozentpunkt "
          "festzulegen und jährlich zu prüfen. Die Kammer lehnt eine Deckelung der Abschlusskosten ausdrücklich ab. "
          "Ende des Protokolls.")
QUOTE = "den Kostendeckel im Standarddepot auf einen Prozentpunkt festzulegen"
QUOTE_2 = "Die Kammer lehnt eine Deckelung der Abschlusskosten ausdrücklich ab"


def knowledge(root, **options) -> KnowledgeStore:
    return KnowledgeStore(context(root, "fall"), AUTHORITY, **options)


def claim(store, words: str) -> int:
    return store.add_claim(words, kind="quellenaussage", rendering="sinngemaess", actor="jutta")


def marks(store) -> dict:
    with sqlite3.connect(f"file:{store.path}?mode=ro", uri=True) as db:
        return {(kind, number): mark for kind, number, mark in db.execute("SELECT kind, id, mark FROM wording_marks")}


def texts_of(store) -> dict:
    with sqlite3.connect(f"file:{store.path}?mode=ro", uri=True) as db:
        found = {("claim", number): text for number, text in db.execute("SELECT id, text FROM claims")}
        found.update({("quote", number): quote for number, quote in
                      db.execute("SELECT id, quote FROM evidence WHERE kind = 'quote'")})
    return found


def directly(store, sql: str, *values) -> None:
    """A statement on the database as something outside ``KnowledgeStore`` would make it (no mark is computed)."""
    db = sqlite3.connect(store.path, isolation_level=None)
    try:
        db.execute(sql, values)
    finally:
        db.close()


def reference(wordings, normalized: str) -> list:
    """What reading every claim and quote gives for a text: the hidden wordings it contains."""
    return [item for item in list(wordings) if item[1] in normalized]


@pytest.fixture
def filled(root):
    """Claims and quotes, some hidden in each way there is: a blocked claim, a blocked piece of evidence, a
    blocked text version (which hides the quotes on it), and claims and quotes that are not hidden."""
    store = knowledge(root)
    first, second = put(root, SOURCE, "protokoll.txt"), put(root, "Zweites Papier. " + SOURCE, "zweites.txt")
    ids = {"secret": claim(store, SECRET), "other": claim(store, OTHER),
           "short": claim(store, "Zu kurz."), "quoted": claim(store, "Der Verband will eine Obergrenze der Kosten."),
           "second": claim(store, "Die Kammer ist gegen eine Obergrenze der Kosten.")}
    ids["quote"] = store.add_quote(ids["quoted"], sha256=first.sha256, quote=QUOTE, actor="jutta")["evidence"]
    ids["quote_2"] = store.add_quote(ids["second"], sha256=first.sha256, quote=QUOTE_2, actor="jutta")["evidence"]
    ids["quote_3"] = store.add_quote(ids["second"], sha256=second.sha256, quote=QUOTE, actor="jutta")["evidence"]
    store.block("claim", ids["secret"], reason="privacy", actor="jutta")
    store.block("evidence", ids["quote_2"], reason="privacy", actor="jutta")
    with store._db() as db:
        version = db.execute("SELECT text_version FROM evidence WHERE id = ?", (ids["quote_3"],)).fetchone()[0]
    store.block("text_version", version, reason="privacy", actor="jutta")
    return ids


PROBES = [SECRET, OTHER, QUOTE, QUOTE_2, f"Vorab. {SECRET} Danach.", SECRET.upper(), SECRET.replace(" ", "\n  "),
          SECRET[:MIN_REUSE_CHARS - 1], SECRET[5:], SECRET[:40], f"{QUOTE_2} und {SECRET}", f"{OTHER} {QUOTE}",
          "Ein Absatz in eigenen Worten, der nichts wiederholt.", "", "kurz", SOURCE, f"{SOURCE} {SECRET} {OTHER}",
          "Die Kammer ist gegen eine Obergrenze der Kosten.", "Davor: die kammer  ist GEGEN eine Obergrenze der Kosten."]


# -- the fingerprint ------------------------------------------------------------------------------------

def test_the_mark_follows_the_comparison_of_wordings():
    assert wording_norm("  Ein   TEXT\nmit Umbruch ") == _norm("  Ein   TEXT\nmit Umbruch ") == "ein text mit umbruch"
    assert wording_mark(SECRET) == wording_mark(SECRET.upper()) == wording_mark("  " + SECRET.replace(" ", "\n\t"))
    assert wording_mark(SECRET) != wording_mark(OTHER) and wording_mark(SECRET) >= 0


@pytest.mark.parametrize("length, short", [(MIN_REUSE_CHARS - 1, True), (MIN_REUSE_CHARS, False),
                                           (MIN_REUSE_CHARS + 1, False)])
def test_a_text_below_the_bound_has_the_mark_of_a_short_text(length, short):
    text = ("abcdefghij" * 5)[:length]
    assert (wording_mark(text) == MARK_SHORT) is short
    assert wording_mark(" a  b ") == MARK_SHORT and wording_mark("") == MARK_SHORT and wording_mark(None) == MARK_SHORT


def test_a_wording_is_in_a_text_only_if_the_mark_of_its_beginning_is_among_the_marks_of_the_text():
    for probe in PROBES:
        normalized = _norm(probe)
        for wording in (SECRET, OTHER, QUOTE, QUOTE_2):
            if _norm(wording) in normalized:
                assert wording_mark(wording) in marks_within(normalized)
    assert marks_within(_norm("kurz")) == set() and marks_within("") == set()
    assert len(marks_within("x" * MARK_CHARS)) == 1 and len(marks_within("x" * (MARK_CHARS - 1))) == 0


# -- the table is true to the texts ---------------------------------------------------------------------

def test_every_claim_text_and_quote_has_its_mark(root, filled):
    store = knowledge(root)
    found, texts = marks(store), texts_of(store)
    assert set(found) == {key for key, text in texts.items() if text}
    assert all(found[key] == wording_mark(texts[key]) for key in found)
    assert found[("claim", filled["short"])] == MARK_SHORT and found[("quote", filled["quote"])] >= 0


def test_a_text_emptied_or_deleted_has_no_mark(root, filled):
    store = knowledge(root)
    store.block("claim", filled["other"], reason="privacy", actor="jutta", delete=True)
    found = marks(store)
    assert ("claim", filled["other"]) not in found, "the mark of a deleted wording stayed"
    store.block("claim", filled["quoted"], reason="privacy", actor="jutta", delete=True)
    found = marks(store)
    assert ("claim", filled["quoted"]) not in found and ("quote", filled["quote"]) not in found
    directly(store, "UPDATE evidence SET quote = '' WHERE id = ?", filled["quote_2"])
    assert ("quote", filled["quote_2"]) not in marks(store)


def test_a_text_changed_from_outside_has_no_computed_mark_until_the_next_opening_for_writing(root, filled):
    store = knowledge(root)
    directly(store, "UPDATE claims SET text = ? WHERE id = ?", OTHER + " Nachtrag.", filled["short"])
    assert marks(store)[("claim", filled["short"])] is None
    with store._db():
        pass
    assert marks(store)[("claim", filled["short"])] == wording_mark(OTHER)


def test_a_row_written_from_outside_gets_its_mark_at_the_next_opening(root, filled):
    store = knowledge(root)
    directly(store, "INSERT INTO claims (text, kind, origin, case_name, created_at, created_by, rendering) "
                    "SELECT ?, kind, origin, case_name, created_at, created_by, rendering FROM claims WHERE id = ?",
             "Eine von außen geschriebene Aussage mit genug Zeichen.", filled["other"])
    assert None in marks(store).values()
    with store._db():
        pass
    found, texts = marks(store), texts_of(store)
    assert None not in found.values() and all(found[key] == wording_mark(texts[key]) for key in found)


def test_marks_of_another_procedure_are_made_anew(root, filled):
    store = knowledge(root)
    before = marks(store)
    directly(store, "UPDATE wording_marks SET mark = 7 WHERE mark >= 0")
    directly(store, "UPDATE wording_marks_procedure SET procedure = 'eine andere'")
    with store._db() as db:
        assert db.execute("SELECT procedure FROM wording_marks_procedure").fetchone()[0] == MARK_PROCEDURE
    assert marks(store) == before


def test_a_database_of_schema_16_gets_a_mark_for_every_text(root, monkeypatch):
    with monkeypatch.context() as held:
        held.setattr(knowledge_store, "SCHEMA_VERSION", 16)
        store = knowledge(root)
        original = put(root, SOURCE, "protokoll.txt")
        numbers = [claim(store, SECRET), claim(store, "Zu kurz."), claim(store, OTHER)]
        store.add_quote(numbers[2], sha256=original.sha256, quote=QUOTE, actor="jutta")
        store.block("claim", numbers[0], reason="privacy", actor="jutta")
        Articles(store).create("alt", title="Alt", actor="jutta")
        with pytest.raises(KnowledgeError, match="repeats"):      # the reading of everything works as it did
            Articles(store).save("alt", f"# Alt\n\n{SECRET}\n", actor="jutta")
        with sqlite3.connect(store.path) as db:
            assert db.execute("PRAGMA user_version").fetchone()[0] == 16
            assert db.execute("SELECT 1 FROM sqlite_master WHERE name = 'wording_marks'").fetchone() is None
    report = knowledge(root).migrate()
    assert report["problems"] == [] and (report["from"], report["to"]) == (16, knowledge_store.SCHEMA_VERSION)
    store = knowledge(root)
    found, texts = marks(store), texts_of(store)
    assert set(found) == {key for key, text in texts.items() if text} and len(found) == 4
    assert all(found[key] == wording_mark(texts[key]) for key in found)
    with pytest.raises(KnowledgeError, match="repeats"):
        Articles(store).save("alt", f"# Alt\n\n{SECRET}\n", actor="jutta")


# -- the same answer as the reading of everything ------------------------------------------------------

@pytest.mark.parametrize("record", [True, False])
def test_within_gives_what_the_reading_of_everything_gives(root, filled, record):
    articles = Articles(knowledge(root))
    whole = list(articles._hidden_texts(record=record))
    # the blocked claim, the blocked quote, the quote on the blocked text version, and the text of the claim
    # that rested on hidden evidence (hidden until a person releases it)
    assert {what for what, _ in whole} == {f"the wording of hidden claim A{filled['secret']}",
                                          f"the wording of hidden claim A{filled['second']}",
                                          f"the quote of hidden evidence {filled['quote_2']}",
                                          f"the quote of hidden evidence {filled['quote_3']}"}
    for probe in PROBES:
        normalized = _norm(probe)
        assert articles._hidden_texts(record=record).within(normalized) == reference(whole, normalized), probe


def test_one_object_decides_once_and_answers_every_text(root, filled):
    wordings = Articles(knowledge(root))._hidden_texts()
    whole = list(wordings)
    for probe in PROBES + PROBES:
        assert wordings.within(_norm(probe)) == reference(whole, _norm(probe))


def test_a_block_set_after_the_texts_were_written_is_found(root, filled):
    store = knowledge(root)
    articles = Articles(store)
    assert articles._hidden_texts().within(_norm(OTHER)) == []
    store.block("claim", filled["other"], reason="privacy", actor="jutta")
    assert articles._hidden_texts().within(_norm(f"Davor. {OTHER}")) == [
        (f"the wording of hidden claim A{filled['other']}", _norm(OTHER))]


def test_a_store_that_is_only_read_answers_the_same(root, filled):
    whole = list(Articles(knowledge(root))._hidden_texts())
    reader = Articles(knowledge(root, read_only=True))
    for probe in PROBES:
        assert reader._hidden_texts(record=False).within(_norm(probe)) == reference(whole, _norm(probe))


@pytest.mark.parametrize("seed", range(6))
def test_generated_stores_give_the_same_answer_both_ways(root, seed):
    """Texts built from few words, so that beginnings repeat, wordings contain one another and many candidates
    are not hidden; a random part of the claims is blocked."""
    rng = random.Random(seed)
    words = ["der", "Verband", "fordert", "eine", "Grenze", "für", "Kosten", "und", "die", "Kammer", "lehnt", "ab"]
    store = knowledge(root)
    sentences = [" ".join(rng.choice(words) for _ in range(rng.randint(2, 9))) for _ in range(60)]
    numbers = [claim(store, sentence.capitalize() + ".") for sentence in sentences]
    for number in rng.sample(numbers, 20):
        store.block("claim", number, reason="privacy", actor="jutta")
    articles = Articles(store)
    whole = list(articles._hidden_texts())
    assert whole, "the generated store hides nothing"
    hits = 0
    for _ in range(40):
        pieces = [rng.choice(sentences).capitalize() + "." if rng.random() < 0.6
                  else " ".join(rng.choice(words) for _ in range(rng.randint(1, 12))) for _ in range(rng.randint(1, 5))]
        probe = _norm((" " if rng.random() < 0.8 else "\n\n").join(pieces))
        expected = reference(whole, probe)
        hits += bool(expected)
        assert articles._hidden_texts().within(probe) == expected, probe
    assert hits, "no probe repeated a hidden wording"


# -- a mark that cannot be relied on refuses ----------------------------------------------------------

def test_a_reader_refuses_while_a_mark_is_not_computed(root, filled):
    store = knowledge(root)
    directly(store, "UPDATE wording_marks SET mark = NULL WHERE kind = 'claim' AND id = ?", filled["secret"])
    reader = Articles(knowledge(root, read_only=True))
    with pytest.raises(StoreError) as refused:
        reader._hidden_texts(record=False).within(_norm(SECRET))
    assert refused.value.code == "store_unavailable"
    with pytest.raises(StoreError):          # also for a text that repeats nothing: „nothing“ is not known
        reader._hidden_texts(record=False).within(_norm("Ein Absatz in eigenen Worten, der nichts wiederholt."))
    assert reader._hidden_texts(record=False).within("kurz") == []     # no place a wording could begin at


def test_a_reader_refuses_marks_of_another_procedure(root, filled):
    store = knowledge(root)
    directly(store, "UPDATE wording_marks_procedure SET procedure = 'eine andere'")
    with pytest.raises(StoreError) as refused:
        Articles(knowledge(root, read_only=True))._hidden_texts(record=False).within(_norm(SECRET))
    assert refused.value.code == "store_unavailable"
    directly(store, "DELETE FROM wording_marks_procedure")
    with pytest.raises(StoreError):
        Articles(knowledge(root, read_only=True))._hidden_texts(record=False).within(_norm(SECRET))


def test_a_writer_makes_the_marks_good_and_finds_the_hidden_wording(root, filled):
    store = knowledge(root)
    directly(store, "UPDATE wording_marks SET mark = NULL")
    articles = Articles(knowledge(root))
    assert articles._hidden_texts().within(_norm(SECRET)) == [
        (f"the wording of hidden claim A{filled['secret']}", _norm(SECRET))]
    articles.create("neu", title="Neu", actor="jutta")
    with pytest.raises(KnowledgeError, match="repeats"):
        articles.save("neu", f"# Neu\n\n{SECRET}\n", actor="jutta")


def test_a_wrong_mark_would_hide_nothing_which_is_why_the_table_follows_every_change(root, filled):
    """What the triggers are for: with a mark that belongs to another text the wording is not a candidate."""
    store = knowledge(root)
    directly(store, "UPDATE wording_marks SET mark = ? WHERE kind = 'claim' AND id = ?",
             wording_mark(OTHER), filled["secret"])
    assert Articles(store)._hidden_texts().within(_norm(SECRET)) == []
    directly(store, "UPDATE claims SET text = text WHERE id = ?", filled["secret"])    # any write of the text
    assert Articles(knowledge(root))._hidden_texts().within(_norm(SECRET)) != []


# -- the list of articles shows a page ------------------------------------------------------------------

def test_a_page_of_articles_is_a_slice_of_all_articles(root, filled):
    articles = Articles(knowledge(root))
    for number in range(7):
        kind = "dossier" if number % 3 == 0 else "artikel"
        articles.create(f"text-{number}", title=f"Text {number}", actor="jutta", kind=kind)
        if number != 4:
            articles.save(f"text-{number}", f"# Text {number}\n\nEin Absatz in eigenen Worten, Nummer {number}.\n",
                          actor="jutta")
    everything = articles.articles()
    assert len(everything) == 7
    for size in (1, 3, 7, 50):
        pages = -(-7 // size)
        seen = []
        for page in range(1, pages + 1):
            listed = articles.articles_page(page=page, size=size)
            assert (listed["total"], listed["page"], listed["pages"]) == (7, page, pages)
            seen += listed["rows"]
        assert seen == everything
    assert articles.articles_page(page=99, size=3)["page"] == 3 and articles.articles_page(page=0, size=3)["page"] == 1
    dossiers = articles.articles_page(page=1, size=50, kind="dossier")
    assert dossiers["rows"] == [a for a in everything if a["kind"] == "dossier"] and dossiers["total"] == 3
    assert articles.articles_page(page=1, size=2, kind="dossier")["pages"] == 2
    assert Articles(knowledge(root)).articles_page(page=1, size=50, kind="notiz") == {
        "rows": [], "total": 0, "page": 1, "pages": 1}


def test_the_redaktion_lists_articles_and_dossiers_by_pages(root, tmp_path, monkeypatch):
    from open_intelligence.redaktion import writing
    from test_k3a_redaktion import redaktion, text
    articles = Articles(knowledge(root))
    for number in range(5):
        articles.create(f"text-{number}", title=f"Text {number}", actor="jutta",
                        kind="dossier" if number < 3 else "artikel")
    monkeypatch.setattr(writing, "PAGE_SIZE", 2)
    _, client = redaktion(root, tmp_path)
    first = client.get("/artikel")
    assert first.status_code == 200 and "5 Artikel · Seite 1 von 3" in text(first.text)
    assert 'href="/artikel?seite=2"' in first.text and "vorige Seite" not in first.text
    assert "Text 0" in first.text and "Text 1" in first.text and "Text 2" not in first.text
    last = client.get("/artikel?seite=3")
    assert "Seite 3 von 3" in text(last.text) and "Text 4" in last.text and "nächste Seite" not in last.text
    assert 'href="/artikel?seite=2"' in last.text
    dossiers = client.get("/dossiers?seite=2")
    assert "3 Dossiers · Seite 2 von 2" in text(dossiers.text) and "Text 2" in dossiers.text
    assert 'href="/dossiers?seite=1"' in dossiers.text and "Text 3" not in dossiers.text
    monkeypatch.setattr(writing, "PAGE_SIZE", 50)
    whole = client.get("/artikel")
    assert "Seite 1 von" not in text(whole.text) and all(f"Text {n}" in whole.text for n in range(5))


# -- the check on request and the repair ----------------------------------------------------------------

def test_verify_names_a_mark_that_is_not_its_texts_and_migrate_makes_the_marks_anew(root, filled):
    store = knowledge(root)
    assert store.verify_store()["problems"] == []
    before = marks(store)
    directly(store, "UPDATE wording_marks SET mark = ? WHERE kind = 'claim' AND id = ?",
             wording_mark(OTHER), filled["secret"])
    directly(store, "DELETE FROM wording_marks WHERE kind = 'quote' AND id = ?", filled["quote_3"])
    directly(store, "INSERT INTO wording_marks (kind, id, mark) VALUES ('claim', 99999, 5)")
    problems = knowledge(root).verify_store()["problems"]
    assert problems == sorted([
        f"claim {filled['secret']}: the mark of its wording is wrong ('knowledge migrate' makes the marks anew)",
        f"quote {filled['quote_3']}: the mark of its wording is missing ('knowledge migrate' makes the marks anew)",
        "claim 99999: a mark without its text ('knowledge migrate' makes the marks anew)"])
    assert not any(word in " ".join(problems) for word in ("Vorstand", "Kostendeckel", "Kammer"))
    report = knowledge(root).migrate()
    assert report["problems"] == [] and marks(store) == before
    assert knowledge(root).verify_store()["problems"] == []


# -- the deletion of an original takes the marks of its wording along ----------------------------------

def test_after_the_deletion_of_an_original_no_mark_of_its_wording_is_left(root):
    from open_intelligence.acquisition.deletion import delete_original
    from test_redaktion_library import EVERYTHING
    store = KnowledgeStore(context(root, "fall"), EVERYTHING)
    original = put(root, SOURCE, "protokoll.txt")
    own = store.add_claim("Der Verband will eine Obergrenze der Kosten.", kind="quellenaussage",
                          rendering="sinngemaess", actor="jutta")
    copied = store.add_claim(f"Im Protokoll steht: {QUOTE}.", kind="quellenaussage", rendering="sinngemaess",
                             actor="jutta")
    quote = store.add_quote(own, sha256=original.sha256, quote=QUOTE, actor="jutta")["evidence"]
    gone = {wording_mark(QUOTE), wording_mark(f"Im Protokoll steht: {QUOTE}.")}
    assert gone <= set(marks(store).values())
    delete_original(context(root, "fall"), EVERYTHING, original.retrieval_id, actor="jutta")
    store = KnowledgeStore(context(root, "fall"), EVERYTHING)
    found, texts = marks(store), texts_of(store)
    assert ("quote", quote) not in found and not texts[("quote", quote)]
    assert QUOTE not in (texts[("claim", copied)] or "")
    assert None not in found.values() and all(found[key] == wording_mark(texts[key]) for key in found)
    assert set(found) == {key for key, text in texts.items() if text}
    assert wording_mark(QUOTE) not in found.values()
    assert store.verify_store()["problems"] == []


# -- many wordings that begin alike -----------------------------------------------------------------------

def test_wordings_that_begin_alike_are_compared_first_and_only_a_repeated_one_is_brought_up_to_date(root, monkeypatch):
    store = knowledge(root)
    begin = "Die Bundesregierung wird aufgefordert, "
    numbers = [store.add_claim(f"{begin}den Punkt {n} der Liste umzusetzen.", kind="quellenaussage",
                               rendering="sinngemaess", actor="jutta") for n in range(40)]
    store.block("claim", numbers[7], reason="other", actor="jutta")
    swept = []
    real = KnowledgeStore._sweep
    monkeypatch.setattr(KnowledgeStore, "_sweep", lambda self, ids, *a, **k: (swept.append(list(ids)), real(self, ids, *a, **k))[1])
    text = wording_norm(f"Im Antrag heißt es: {begin}den Punkt 7 der Liste umzusetzen. Und weiter: "
                        f"{begin}den Punkt 9 der Liste umzusetzen. Sonst nichts, nur: {begin}etwas anderes zu tun.")
    wordings = Articles(knowledge(root))._hidden_texts()
    assert len(wordings._candidates(text)) == 40
    assert wordings.within(text) == [(f"the wording of hidden claim A{numbers[7]}",
                                      wording_norm(f"{begin}den Punkt 7 der Liste umzusetzen."))]
    assert swept == [[numbers[7], numbers[9]]]
    assert wordings.within(text) == [item for item in wordings if item[1] in text] and len(swept) == 2


# -- what is brought up to date, and when -------------------------------------------------------------------

def withdrawn_later(root):
    """(store, claim, its text, its quote): a claim with a quote whose original may no longer be kept; nothing
    was read since, so nothing is recorded yet."""
    from fixed_rules import FixedRules
    from open_intelligence.acquisition.common import LOCAL_FILE, RESEARCH_PURPOSE
    from open_intelligence.core.foundation import Operation, SourceRestrictions
    from open_intelligence.data.scope import ScopeContext
    rules = FixedRules()
    store = KnowledgeStore(ScopeContext.workspace(root, "fall", rules=rules), AUTHORITY)
    original = put(root, SOURCE, "protokoll.txt")
    words = "Der Verband will die Kosten im Standarddepot begrenzen und jedes Jahr prüfen lassen."
    number = claim(store, words)
    store.add_quote(number, sha256=original.sha256, quote=QUOTE, actor="jutta")
    rules.table[LOCAL_FILE] = SourceRestrictions(RESEARCH_PURPOSE, frozenset({Operation.READ}))
    return store, number, words


def recorded(store) -> int:
    with sqlite3.connect(f"file:{store.path}?mode=ro", uri=True) as db:
        return db.execute("SELECT COUNT(*) FROM invalidations").fetchone()[0]


def test_a_repeated_wording_is_brought_up_to_date_before_it_is_decided(root):
    store, number, words = withdrawn_later(root)
    text = wording_norm(f"Ein Satz davor. {words} Und im Protokoll: {QUOTE}. Ein Satz danach.")
    assert recorded(store) == 0
    found = Articles(store)._hidden_texts().within(text)
    assert [what for what, _ in found] == [f"the wording of hidden claim A{number}", "the quote of hidden evidence 1"]
    assert recorded(store) == 1, "the withdrawal of the evidence was not recorded"


def test_reading_only_decides_from_what_is_stored_and_records_nothing(root):
    store, number, words = withdrawn_later(root)
    text = wording_norm(f"Ein Satz davor. {words} Und im Protokoll: {QUOTE}. Ein Satz danach.")
    wordings = Articles(store)._hidden_texts(record=False)
    assert wordings.within(text) == reference(Articles(store)._hidden_texts(record=False), text)
    assert recorded(store) == 0


def test_a_long_text_is_searched_in_all_its_places(root, filled):
    """More places than one question to the database takes: a hidden wording is found wherever it stands."""
    rng = random.Random(19)
    words = "Bericht Ausschuss Anhörung Vorlage Entwurf Frist Beschluss Antrag Kosten Zulage Depot Rente".split()
    wordings = Articles(knowledge(root))._hidden_texts()
    hidden = sorted({text for _, text in wordings})
    assert len(hidden) >= 3
    for run in range(6):
        parts = []
        for wording in hidden:
            parts.append(" ".join(rng.choice(words) + str(rng.randint(0, 999)) for _ in range(400)))
            parts.append(wording)
        text = wording_norm(" ".join(parts))
        assert len(marks_within(text)) > 5000
        fresh = Articles(knowledge(root))._hidden_texts()
        assert sorted(found for _, found in fresh.within(text)) == hidden, run
