"""C1.0d: review effort by kind of rendering (ADR-068 „Editorial review principle“, docs/c1-plan.md).

People judge what a claim makes of its sources; the machine checks wording, place, page and source.
Acceptance criteria (a)–(g) and (i) of C1.0d; (h) is measured in the browser.
"""

import sqlite3

import pytest

from open_intelligence.data import output  # K2: the deletion identity taken before a run

from fixed_rules import FixedRules
from open_intelligence.data.scope import ScopeContext, WorkspaceRegistry
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.store import SCHEMA_VERSION, KnowledgeError, KnowledgeStore, table_digests
from test_knowledge import AUTHORITY, QUOTE, STATEMENT, no_network, put  # noqa: F401 - fixture


@pytest.fixture
def root(tmp_path):
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("fall", actor="tester", purpose="test", protection="standard")
    WorkspaceRegistry(root).create("anderer", actor="tester", purpose="test", protection="standard")
    return root


@pytest.fixture
def store(root):
    return KnowledgeStore(ScopeContext.workspace(root, "fall", rules=FixedRules()), AUTHORITY)


def verbatim(store, root, quote=QUOTE, name="stellungnahme.txt"):
    original = put(root, STATEMENT, name)
    return store.add_verbatim_claim(sha256=original.sha256, quote=quote, actor="tester"), original


# -- (a) a verbatim claim is usable without a review of its wording -----------------------------------

def test_a_verbatim_claim_is_usable_without_a_review_and_only_as_long_as_its_quote_holds(store, root):
    made, original = verbatim(store, root)
    claim = store.claim(made["claim"])
    assert claim["attribution"].startswith("Laut ") and "stellungnahme.txt" in claim["attribution"]
    assert claim["text"] == f"{claim['attribution']}: „{QUOTE}“" and claim["rendering"] == "woertlich"
    status = store.status(made["claim"])
    assert status["wording"] == "technisch_geprueft" and status["support"] == "open" and status["usable"]
    assert status["kind"] == "quellenaussage" and not status["needs_person"]
    # its text version withdrawn: no longer usable
    store.block("text_version", store.evidence(made["claim"])[0]["text_version"], reason="source_withdrawn",
                actor="tester")
    assert not store.status(made["claim"])["usable"]


def test_a_second_piece_of_evidence_or_a_changed_text_ends_the_technical_check(store, root):
    made, original = verbatim(store, root)
    store.add_quote(made["claim"], sha256=original.sha256, quote="die Positivliste um Aktienfonds zu erweitern",
                    actor="tester")
    assert store.status(made["claim"])["wording"] == "zu_pruefen" and not store.status(made["claim"])["usable"]
    other, _ = verbatim(store, root, name="zweite.txt")
    with store._db() as db:  # a text that adds anything (changed from outside) is no verbatim rendering
        db.execute("UPDATE claims SET text = text || ' Das ist zu viel.' WHERE id = ?", (other["claim"],))
    assert store.status(other["claim"])["wording"] == "zu_pruefen" and not store.status(other["claim"])["usable"]


def test_a_persons_doubt_wins_over_the_technical_check(store, root):
    made, _ = verbatim(store, root)
    for decision in ("rejected", "uncertain", "research"):
        store.assess(made["claim"], decision=decision, note="Zweifel", actor="tester", state=2)
        assert not store.status(made["claim"])["usable"], decision
    store.assess(made["claim"], decision="confirmed", note="doch", actor="tester", state=2)
    assert store.status(made["claim"])["usable"]


def test_a_verbatim_claim_needs_a_quote_found_verbatim_and_is_never_a_fact(store, root):
    original = put(root, STATEMENT, "s.txt")
    with pytest.raises(KnowledgeError, match="verified quote"):
        store.add_verbatim_claim(sha256=original.sha256, quote="steht nicht im Text", actor="tester")
    with pytest.raises(KnowledgeError, match="never a fact"):
        store.add_verbatim_claim(sha256=original.sha256, quote=QUOTE, actor="tester", kind="tatsache")


# -- (b) everything else needs a person, however many quotes are verified ------------------------------

@pytest.mark.parametrize("rendering", [None, "sinngemaess", "zusammenfassung", "interpretation",
                                       "quellenuebergreifend"])
def test_a_paraphrase_summary_interpretation_or_unknown_rendering_needs_a_person(store, root, rendering):
    original = put(root, STATEMENT, "s.txt")
    claim = store.add_claim(f"Laut s.txt: „{QUOTE}“", kind="quellenaussage", actor="tester",
                            rendering=rendering or "sinngemaess")
    if rendering is None:  # a claim from before C1.0d, stored without a rendering
        with store._db() as db:
            db.execute("UPDATE claims SET rendering = NULL WHERE id = ?", (claim,))
    store.add_quote(claim, sha256=original.sha256, quote=QUOTE, actor="tester")
    status = store.status(claim)
    assert status["quote"] == "verified" and status["needs_person"] and not status["usable"]
    store.assess(claim, decision="confirmed", note="inhaltlich geprüft", actor="tester", state=2)
    assert store.status(claim)["usable"]


# -- (c) nobody types a verbatim claim; a change makes it a claim to judge -----------------------------

def test_a_verbatim_claim_cannot_be_written_by_a_person_or_a_model(store, root):
    with pytest.raises(KnowledgeError, match="add_verbatim_claim"):
        store.add_claim("Laut x: „y“", kind="quellenaussage", actor="tester", rendering="woertlich")
    original = put(root, "Amtlich: " + STATEMENT, "amtlich.txt", None)
    result = store.propose({"provider": "local", "model": "m", "external": False, "inputs": [original.sha256]},
                           [{"text": "Laut x: „y“", "kind": "quellenaussage", "rendering": "woertlich",
                             "evidence": [{"sha256": original.sha256, "quote": "Positivliste um Aktienfonds"}]}],
                           actor="tester", since=output.begin(store.ctx))
    assert result["outcome"] == "failed" and store.claims() == []
    made, _ = verbatim(store, root)
    with store._db() as db, pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE claims SET rendering = 'frei' WHERE id = ?", (made["claim"],))  # unknown: refused
    changed = store.add_claim("Der Verband will den Deckel bei einem Prozentpunkt.", kind="quellenaussage",
                              actor="tester", supersedes=made["claim"], rendering="sinngemaess")
    assert store.status(changed)["needs_person"]


# -- (d) the review view: passage with context, title, page, original ---------------------------------

def test_the_review_view_shows_passage_title_page_and_the_original(store, root):
    original = put(root, "Seite eins.\f" + STATEMENT, "mit-seiten.txt")
    made = store.add_verbatim_claim(sha256=original.sha256, quote=QUOTE, actor="tester")
    view = store.evidence_view(made["claim"], context_chars=20)[0]
    assert "mit-seiten.txt" in view["title"] and view["page"] == 2
    assert view["excerpt"]["quote"] == QUOTE and view["excerpt"]["before"].endswith("Verband fordert, ")
    assert view["original"] == {"retrieval_id": original.retrieval_id, "content_type": "text/plain", "page": 2}
    retrieval, content = store.read_original(original.retrieval_id)
    assert content.startswith(b"Seite eins.")


# -- (e) more research -----------------------------------------------------------------------------------

def test_asking_for_more_research_keeps_the_claim_unusable(store, root):
    original = put(root, STATEMENT, "s.txt")
    claim = store.add_claim("Der Verband fordert Aktienfonds.", kind="quellenaussage", actor="tester",
                            rendering="sinngemaess")
    store.add_quote(claim, sha256=original.sha256, quote=QUOTE, actor="tester")
    with pytest.raises(KnowledgeError):
        store.assess(claim, decision="research", note="  ", actor="tester", state=2)  # a note is required
    store.assess(claim, decision="research", note="Zweite Quelle suchen", actor="tester", state=2)
    status = store.status(claim)
    assert status["support"] == "research" and not status["usable"]


# -- (f) taking a confirmed claim over unchanged ----------------------------------------------------------

@pytest.fixture
def articles(store):
    return Articles(store)


def confirmed(store, root, text="Der Verband fordert einen Deckel.", name="s.txt"):
    original = put(root, STATEMENT, name)
    claim = store.add_claim(text, kind="quellenaussage", actor="tester", rendering="sinngemaess")
    store.add_quote(claim, sha256=original.sha256, quote=QUOTE, actor="tester")
    store.assess(claim, decision="confirmed", note="inhaltlich geprüft", actor="tester", state=2)
    return claim, original


def test_a_claim_taken_over_unchanged_needs_no_passage_review_until_something_changes(store, root, articles):
    claim, original = confirmed(store, root)
    articles.create("a", title="A", actor="tester")
    articles.save("a", "# A\n\n## Kosten\n\nEinleitung. {: .ueberleitung}\n", actor="tester")
    result = articles.take_over("a", claim, actor="tester", after=3)
    taken = result["position"]
    passage = next(p for p in articles.passages("a") if p["position"] == taken)
    assert passage["text"] == f"Der Verband fordert einen Deckel. [[A{claim}]]" and passage["label"] == "quellenaussage"
    assert articles.reviews("a")[taken]["finding"] == "uebernommen"
    assert not [p for p in articles.problems("a") if p["position"] == taken]
    # a verbatim claim is taken over just as well
    made, _ = verbatim(store, root, name="w.txt")
    articles.take_over("a", made["claim"], actor="tester")
    assert not [p for p in articles.problems("a") if p["position"] == len(articles.passages("a"))]
    body = articles.version("a")["body"]
    # (1) the text changed
    articles.save("a", body.replace("einen Deckel.", "einen sehr hohen Deckel."), actor="tester")
    assert any(p["position"] == taken and p["code"] == "not_reviewed" for p in articles.problems("a"))
    # (2) unchanged text, but a new evidence state of the claim
    articles.save("a", body, actor="tester")
    assert not [p for p in articles.problems("a") if p["position"] == taken]  # the old review holds again
    store.add_quote(claim, sha256=original.sha256, quote="die Positivliste um Aktienfonds zu erweitern", actor="tester")
    assert any(p["position"] == taken for p in articles.problems("a"))
    # (3) unchanged text and state, but a changed section (its heading)
    claim2, _ = confirmed(store, root, text="Der Verband will Aktienfonds.", name="t.txt")
    articles.take_over("a", claim2, actor="tester", after=2)
    position = next(p["position"] for p in articles.passages("a") if p["claims"] == [claim2])
    assert not [p for p in articles.problems("a") if p["position"] == position]
    # a new neighbour does not change what a claim taken over says: no new review
    claim3, _ = confirmed(store, root, text="Der Verband will Anleihen.", name="u.txt")
    articles.take_over("a", claim3, actor="tester", after=position)
    assert not [p for p in articles.problems("a") if p["position"] == position]
    changed = articles.version("a")["body"].replace("## Kosten", "## Rendite")
    articles.save("a", changed, actor="tester")
    assert any(p["position"] == position and p["code"] == "review_lapsed" for p in articles.problems("a"))


def test_only_a_usable_claim_without_marks_of_its_own_is_taken_over(store, root, articles):
    original = put(root, STATEMENT, "s.txt")
    open_claim = store.add_claim("Offen.", kind="quellenaussage", actor="tester", rendering="sinngemaess")
    store.add_quote(open_claim, sha256=original.sha256, quote=QUOTE, actor="tester")
    articles.create("a", title="A", actor="tester")
    with pytest.raises(KnowledgeError, match="not usable"):
        articles.take_over("a", open_claim, actor="tester")
    marked, _ = confirmed(store, root, text="Siehe auch [[A1]] dazu.", name="m.txt")
    with pytest.raises(KnowledgeError, match="marks or labels of its own"):
        articles.take_over("a", marked, actor="tester")


# -- (g) the joint review presets nothing ---------------------------------------------------------------

def test_the_joint_review_records_only_explicit_decisions_and_still_finds_a_relabelled_fact(store, root, articles):
    articles.create("a", title="A", actor="tester")
    articles.save("a", "# A\n\n## Kosten\n\nÜberleitung. {: .ueberleitung}\n\nDie Reform kostet 5 Mrd. {: .meinung}\n",
                  actor="tester")
    candidates = [p["position"] for p in articles.batch_candidates("a")]
    assert candidates == [1, 2, 3, 4]
    with pytest.raises(KnowledgeError, match="version"):
        articles.review_batch("a", {1: False}, actor="tester", basis_version=99)
    with pytest.raises(KnowledgeError, match="not open"):
        articles.review_batch("a", {9: False}, actor="tester", basis_version=1)
    result = articles.review_batch("a", {1: False, 2: False, 4: True}, actor="tester", basis_version=1)
    assert result == {"reviewed": [1, 2, 4], "open": [3]}  # passage 3 was not decided: it stays open
    problems = {p["position"]: p for p in articles.problems("a")}
    assert problems[3]["code"] == "not_reviewed"
    assert problems[4]["code"] == "change_requested" and problems[4]["finding"] == "relabelled_fact"
    assert 1 not in problems and 2 not in problems
    articles.set_status("a", "in_review", actor="tester")
    with pytest.raises(KnowledgeError, match="cannot approve"):
        articles.set_status("a", "approved", actor="tester", purpose="Weitergabe")


# -- migration: existing knowledge and reviews are kept -------------------------------------------------

def test_the_migration_to_v6_keeps_claims_reviews_and_their_usability(store, root, articles):
    claim, original = confirmed(store, root)
    open_claim = store.add_claim("Noch offen.", kind="quellenaussage", rendering="sinngemaess", actor="tester")
    store.add_quote(open_claim, sha256=original.sha256, quote=QUOTE, actor="tester")
    store.assess(open_claim, decision="uncertain", note="unklar", actor="tester", state=2)
    articles.create("a", title="A", actor="tester")
    articles.save("a", f"# A\n\nEigener Text [[A{claim}]]. {{: .quellenaussage}}\n", actor="tester")
    articles.review("a", 2, asserts_fact=True, basis="belegt", result="ok", actor="tester", note="geprüft")
    articles.comment("a", "Kommentar", actor="tester", position=2)
    articles.take_over("a", claim, actor="tester")
    store.link(("claim", str(claim)), "contradicts", ("claim", str(open_claim)), actor="tester")
    before = {c: store.status(c) for c in (claim, open_claim)}
    reviews = articles.reviews("a")
    path = store.path
    with sqlite3.connect(path) as db:  # the database as C1.0b left it (version 5)
        db.execute("ALTER TABLE claims DROP COLUMN rendering")
        db.execute("ALTER TABLE claims DROP COLUMN attribution")
        db.execute("ALTER TABLE text_releases DROP COLUMN note")  # added in v7 (C1.1)
        db.execute("PRAGMA user_version = 5")
    old = table_digests(path)
    report = KnowledgeStore(store.ctx, AUTHORITY).migrate()
    assert (report["from"], report["to"], report["problems"]) == (5, SCHEMA_VERSION, [])
    again = KnowledgeStore(store.ctx, AUTHORITY)
    after = {c: again.status(c) for c in (claim, open_claim)}
    assert after[claim]["usable"] and after[claim]["rendering"] is None and after[claim]["needs_person"]
    assert after[open_claim]["needs_person"] and not after[open_claim]["usable"]  # unknown: a person decides
    assert {k: before[claim][k] for k in ("support", "state", "quote")} == \
        {k: after[claim][k] for k in ("support", "state", "quote")}
    assert Articles(again).reviews("a") == reviews
    new = table_digests(path, {t: v["columns"] for t, v in old["tables"].items()})
    for table, before_table in old["tables"].items():  # every value and every uid of every table kept
        assert (before_table["rows"], before_table["content"], before_table["uids"]) == \
            (new["tables"][table]["rows"], new["tables"][table]["content"], new["tables"][table]["uids"]), table
    assert set(new["tables"]["claims"]["columns"]) - set(old["tables"]["claims"]["columns"]) == {"rendering",
                                                                                               "attribution"}



# -- review of #162: findings and their regression tests ------------------------------------------------

@pytest.mark.parametrize("text", ["1. Aufzählung als Aussage.", "- Punkt als Aussage.", "# Überschrift als Aussage.",
                                  "> Zitat als Aussage.", "Absatz eins.\n\nAbsatz zwei."])
def test_a_text_markdown_would_change_is_refused_before_anything_is_saved(store, root, articles, text):
    claim, _ = confirmed(store, root, text=text, name=f"{abs(hash(text))}.txt")
    articles.create("a", title="A", actor="tester")
    articles.save("a", "# A\n\nErster Absatz. {: .ueberleitung}\n", actor="tester")
    with pytest.raises(KnowledgeError, match="unchanged|several paragraphs"):
        articles.take_over("a", claim, actor="tester")
    assert articles.version("a")["number"] == 1  # no version was saved


def test_line_breaks_and_double_spaces_are_the_only_thing_written_differently(store, root, articles):
    claim, _ = confirmed(store, root, text="Der Verband  fordert\neinen Deckel.")
    articles.create("a", title="A", actor="tester")
    result = articles.take_over("a", claim, actor="tester")
    passage = next(p for p in articles.passages("a") if p["position"] == result["position"])
    assert passage["text"] == f"Der Verband fordert einen Deckel. [[A{claim}]]"
    assert " ".join(store.claim(claim)["text"].split()) == passage["text"].rsplit(" [[", 1)[0]


def test_a_contradicting_piece_of_evidence_sends_a_verbatim_claim_to_a_person(store, root):
    made, original = verbatim(store, root)
    assert store.status(made["claim"])["usable"]
    store.add_quote(made["claim"], sha256=original.sha256, quote="die Positivliste um Aktienfonds zu erweitern",
                    actor="tester", direction="contradicts")
    status = store.status(made["claim"])
    assert status["wording"] == "zu_pruefen" and status["needs_person"] and not status["usable"]
    assert status["kind"] == status["effective_kind"] == "quellenaussage"  # never a fact


def test_every_change_of_evidence_ends_an_earlier_confirmation(store, root):
    claim, original = confirmed(store, root)
    other = "die Positivliste um Aktienfonds zu erweitern"
    changes = [lambda: store.add_quote(claim, sha256=original.sha256, quote=other, actor="tester",
                                       direction="contradicts"),
               lambda: store.add_quote(claim, sha256=original.sha256, quote=other, actor="tester", direction="context"),
               lambda: store.add_quote(claim, sha256=original.sha256, quote="Der Verband fordert", actor="tester",
                                       replaces=[e for e in store.evidence(claim)
                                                 if e["direction"] == "supports" and e["active"]][0]["id"]),
               lambda: store.block("evidence", store.evidence(claim)[-1]["id"], reason="other", actor="tester")]
    for number, change in enumerate(changes, 1):
        state = store.status(claim)["state"]
        change()
        status = store.status(claim)
        assert status["state"] > state and status["support"] == "review_again" and not status["usable"]
        if number < len(changes):  # after a blocked piece of evidence the claim's text is protected: no re-confirm
            store.assess(claim, decision="confirmed", note="neu geprüft", actor="tester", state=status["state"])


def test_a_register_value_comes_only_from_a_register(store, root):
    original = put(root, STATEMENT, "s.txt")  # a local file, no register
    with pytest.raises(KnowledgeError, match="register value comes from a register"):
        store.add_verbatim_claim(sha256=original.sha256, quote=QUOTE, actor="tester", kind="registerangabe")


def test_a_blocked_or_withdrawn_original_is_not_shown(store, root):
    made, original = verbatim(store, root)
    assert store.read_original(original.retrieval_id)[1].startswith(STATEMENT[:20].encode())
    store.block("text_version", store.evidence(made["claim"])[0]["text_version"], reason="privacy", actor="tester")
    from open_intelligence.data.original_store import StoreError
    with pytest.raises(StoreError, match="blocked"):
        store.read_original(original.retrieval_id)
    other_ws = put(root, STATEMENT, "fremd.txt", "anderer")  # another workspace: never reachable
    with pytest.raises(StoreError):
        store.read_original(other_ws.retrieval_id)
