"""Articles (B3, ADR-068): versions, passages (title, headings and table headers included), passage
reviews bound to text, context and evidence states, comments, comparison and restoring, status with
purpose-bound approval, import and internal export, protection of hidden claims on every reading path."""

import json
import socket
import sqlite3

import pytest

from open_intelligence.data import output  # K2: the deletion identity taken before a run

from fixed_rules import FixedRules
from open_intelligence.acquisition.common import LOCAL_FILE, RESEARCH_PURPOSE
from open_intelligence.core.foundation import Operation, SourceRestrictions
from open_intelligence.data.scope import ScopeContext, WorkspaceRegistry
from open_intelligence.knowledge import cli as knowledge_cli
from open_intelligence.knowledge.articles import Articles, read
from open_intelligence.knowledge.store import SCHEMA, SCHEMA_VERSION, KnowledgeError, KnowledgeStore
from test_knowledge import AUTHORITY, QUOTE, STATEMENT, put

CLAIM_TEXT = "Der Verband fordert einen Kostendeckel von einem Prozentpunkt im Standarddepot."
PURPOSE = "Weitergabe an Finanzwende"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        pytest.fail("articles tried to reach the network")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


@pytest.fixture
def root(tmp_path):
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("fall", actor="tester", purpose="test", protection="standard")
    return root


@pytest.fixture
def rules():
    return FixedRules()


@pytest.fixture
def knowledge(root, rules):
    return KnowledgeStore(ScopeContext.workspace(root, "fall", rules=rules), AUTHORITY)


@pytest.fixture
def articles(knowledge):
    return Articles(knowledge)


def usable_claim(knowledge, root, text=CLAIM_TEXT, quote=QUOTE):
    original = put(root, STATEMENT, f"s-{abs(hash(text))}.txt")
    claim = knowledge.add_claim(text, kind="quellenaussage", rendering="sinngemaess", actor="tester")
    evidence = knowledge.add_quote(claim, sha256=original.sha256, quote=quote, actor="tester")
    knowledge.assess(claim, decision="confirmed", note="belegt", actor="tester", state=2)
    assert knowledge.status(claim)["usable"]
    return claim, evidence, original


# Positions: 1 title, 2 heading, 3 claim paragraph, 4 assessment paragraph.
def body(claim, extra=""):
    return (f"# Altersvorsorge\n\n## Forderungen\n\nDer Verband verlangte einen niedrigen Deckel [[A{claim}]]. "
            f"{{: .quellenaussage}}\n\nDas war eine deutliche Ansage. {{: .einordnung}}\n{extra}")


def review_all_ok(articles, slug):
    for p in articles.passages(slug):
        cited = bool(p["claims"])
        articles.review(slug, p["position"], asserts_fact=cited, basis="belegt" if cited else "keine_tatsache",
                        result="ok", actor="tester")


def approve(articles, slug, purpose=PURPOSE):
    if articles.version(slug)["status"] == "draft":
        articles.set_status(slug, "in_review", actor="tester")
    return articles.set_status(slug, "approved", actor="tester", purpose=purpose)


# -- reading passages -------------------------------------------------------------------------------

def test_every_part_with_content_is_a_passage_with_its_context():
    title, passages = read("# Titel\n\nEinleitung. {: .ueberleitung}\n\n## Teil A\n\n- erster Punkt [[A3]] {: .tatsache}\n"
                           "- zweiter Punkt {: .meinung}\n\n| Posten | Betrag in Euro |\n|---|---|\n| a | 1 {: .tatsache} |\n\n"
                           "> Ein Zitat {: .quellenaussage}\n\n### Unterteil\n\nOhne Kennzeichnung.\n")
    assert title == "Titel"
    assert [(p["kind"], p["label"], p["section"]) for p in passages] == [
        ("title", None, ""), ("paragraph", "ueberleitung", "Titel"), ("heading", None, "Titel"),
        ("list_item", "tatsache", "Titel / Teil A"), ("list_item", "meinung", "Titel / Teil A"),
        ("table_head", None, "Titel / Teil A"), ("table_row", "tatsache", "Titel / Teil A"),
        ("quote", "quellenaussage", "Titel / Teil A"), ("heading", None, "Titel / Teil A"),
        ("paragraph", None, "Titel / Teil A / Unterteil")]
    assert passages[3]["claims"] == [3] and passages[3]["text"] == "erster Punkt [[A3]]"
    assert passages[6]["table_head"] == "Posten | Betrag in Euro" and passages[6]["neighbours"] == [6, 8]


# -- migration --------------------------------------------------------------------------------------

def test_a_b2_knowledge_database_is_migrated_and_keeps_its_claims(root, rules):
    ctx = ScopeContext.workspace(root, "fall", rules=rules)
    path = ctx.directory / "wissen.sqlite3"
    db = sqlite3.connect(path)
    db.executescript("BEGIN;" + SCHEMA + "COMMIT;")  # a database as B2 left it (version 1)
    db.execute("INSERT INTO claims (text, kind, origin, created_at, created_by) VALUES ('Alt.', 'hypothese', 'person', "
               "'2026-11-24', 'tester')")
    db.execute("INSERT INTO evidence_states (claim, number, digest, evidence, reason, created_at) VALUES "
               "(1, 1, 'x', '[]', 'claim created', '2026-11-24')")
    db.commit()
    db.close()
    knowledge = KnowledgeStore(ctx, AUTHORITY)
    assert knowledge.claim(1)["text"] == "Alt."
    with sqlite3.connect(path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
    Articles(knowledge).create("neu", title="Neu", actor="tester")


# -- reviews ----------------------------------------------------------------------------------------

def test_a_factual_assertion_needs_evidence_whatever_its_label(articles, knowledge, root):
    claim, _, _ = usable_claim(knowledge, root)
    articles.create("a", title="A", actor="tester")
    articles.save("a", body(claim) + "\nDer Deckel lag bei 1,5 Prozent. {: .meinung}\n\nDer Bund zahlt mehr. {: .tatsache}\n",
                  actor="tester")
    with pytest.raises(KnowledgeError, match="belegt or allgemein_bekannt"):
        articles.review("a", 3, asserts_fact=True, basis="keine_tatsache", result="ok", actor="tester")
    relabelled = articles.review("a", 5, asserts_fact=True, basis="keine_tatsache", result="ok", actor="tester")
    assert (relabelled["result"], relabelled["finding"]) == ("change", "relabelled_fact")
    with pytest.raises(KnowledgeError, match="cited claim"):
        articles.review("a", 6, asserts_fact=True, basis="belegt", result="ok", actor="tester")
    with pytest.raises(KnowledgeError, match="say what must change"):
        articles.review("a", 6, asserts_fact=True, basis="keine_tatsache", result="change", actor="tester")
    # asking for a change needs no fitting basis: the passage is not passed, only sent back
    sent_back = articles.review("a", 6, asserts_fact=True, basis="keine_tatsache", result="change",
                                note="Beleg fehlt", actor="tester")
    assert (sent_back["result"], sent_back["finding"]) == ("change", "")
    with pytest.raises(KnowledgeError, match="labelled quellenaussage"):
        articles.review("a", 3, asserts_fact=False, basis="keine_tatsache", result="ok", actor="tester")
    for position in (1, 2, 4):
        articles.review("a", position, asserts_fact=False, basis="keine_tatsache", result="ok", actor="tester")
    articles.review("a", 3, asserts_fact=True, basis="belegt", result="ok", actor="tester")
    assert [(p["position"], p["code"], p["finding"]) for p in articles.problems("a")] == [
        (5, "change_requested", "relabelled_fact"), (6, "change_requested", "")]


def test_an_unlabelled_body_passage_cannot_pass(articles):
    articles.create("a", title="A", actor="tester")
    articles.save("a", "# A\n\nOhne Kennzeichnung.\n", actor="tester")
    with pytest.raises(KnowledgeError, match="label the passage"):
        articles.review("a", 2, asserts_fact=False, basis="keine_tatsache", result="ok", actor="tester")
    assert {"position": 2, "code": "no_label", "problem": "no label"} in articles.problems("a")


def test_a_fact_in_a_heading_alone_blocks_approval_until_it_is_reviewed(articles):
    # Review of #149, finding 1: titles and headings are not exempt.
    articles.create("a", title="A", actor="tester")
    articles.save("a", "# Die Reform kostet den Bund fünf Milliarden Euro\n", actor="tester")
    articles.set_status("a", "in_review", actor="tester")
    assert articles.problems("a") == [{"position": 1, "code": "not_reviewed", "problem": "not reviewed"}]
    with pytest.raises(KnowledgeError, match="cannot approve"):
        articles.set_status("a", "approved", actor="tester", purpose=PURPOSE)
    articles.review("a", 1, asserts_fact=True, basis="allgemein_bekannt", result="ok", actor="tester")
    assert articles.set_status("a", "approved", actor="tester", purpose=PURPOSE)["status"] == "approved"


def test_a_review_holds_for_unchanged_text_context_and_evidence_and_lapses_otherwise(articles, knowledge, root):
    claim, _, original = usable_claim(knowledge, root)
    articles.create("a", title="A", actor="tester")
    articles.save("a", body(claim) + "\n## Anderes\n\nWeiter. {: .ueberleitung}\n", actor="tester")
    review_all_ok(articles, "a")
    assert articles.problems("a") == []
    # Only the other section changes: the passages of the first section keep their reviews.
    articles.save("a", body(claim) + "\n## Anderes\n\nWeiter so. {: .ueberleitung}\n", actor="tester")
    assert [p["position"] for p in articles.problems("a")] == [6]
    review_all_ok(articles, "a")
    # A neighbour in the same section changes: passage 3 is unchanged but its context is not.
    articles.save("a", body(claim).replace("deutliche", "klare") + "\n## Anderes\n\nWeiter so. {: .ueberleitung}\n",
                  actor="tester")
    assert {p["position"] for p in articles.problems("a")} == {3, 4}
    review_all_ok(articles, "a")
    # The cited claim gets new evidence: its own passage and the neighbours lapse, nothing else.
    knowledge.add_quote(claim, sha256=original.sha256, quote="Positivliste um Aktienfonds", actor="tester",
                        direction="context")
    knowledge.assess(claim, decision="confirmed", note="erneut", actor="tester", state=3)
    assert {p["position"] for p in articles.problems("a")} == {3, 4}


def test_a_changed_title_or_table_header_makes_the_reviews_under_it_lapse(articles):
    # Review of #149, finding 4: title, heading hierarchy and table header are context.
    table = ("# Kosten\n\n## Übersicht\n\n| Posten | Betrag in Euro |\n|---|---|\n| Zulage | 540 {: .tatsache} |\n"
             "| Verwaltung | 12 {: .tatsache} |\n\nDanach mehr. {: .ueberleitung}\n")
    articles.create("k", title="Kosten", actor="tester")
    articles.save("k", table, actor="tester")
    for p in articles.passages("k"):
        fact = p["kind"] == "table_row"
        articles.review("k", p["position"], asserts_fact=fact, basis="allgemein_bekannt" if fact else "keine_tatsache",
                        result="ok", actor="tester")
    assert articles.problems("k") == []
    articles.save("k", table.replace("Betrag in Euro", "Betrag in Millionen Euro"), actor="tester")
    lapsed = {p["position"]: p["problem"] for p in articles.problems("k")}
    assert set(lapsed) == {3, 4, 5}  # the header and both rows (row 4 has no other changed neighbour)
    assert lapsed[4] == "review lapsed (context or evidence changed)"
    review_all_ok_rows = [p for p in articles.passages("k")]
    for p in review_all_ok_rows:
        fact = p["kind"] == "table_row"
        articles.review("k", p["position"], asserts_fact=fact, basis="allgemein_bekannt" if fact else "keine_tatsache",
                        result="ok", actor="tester")
    articles.save("k", table.replace("Betrag in Euro", "Betrag in Millionen Euro").replace("# Kosten", "# Ausgaben"),
                  actor="tester")
    assert len(articles.problems("k")) == len(articles.passages("k"))  # a new title changes every context


# -- status and approval ----------------------------------------------------------------------------

def test_approval_is_for_one_version_and_a_stated_purpose_and_is_rechecked_later(articles, knowledge, root):
    claim, _, _ = usable_claim(knowledge, root)
    articles.create("a", title="A", actor="tester")
    articles.save("a", body(claim), actor="tester")
    with pytest.raises(KnowledgeError, match="cannot become approved"):
        articles.set_status("a", "approved", actor="tester", purpose=PURPOSE)
    articles.set_status("a", "in_review", actor="tester")
    with pytest.raises(KnowledgeError, match="cannot approve"):
        articles.set_status("a", "approved", actor="tester", purpose=PURPOSE)
    review_all_ok(articles, "a")
    with pytest.raises(KnowledgeError, match="states its purpose"):
        articles.set_status("a", "approved", actor="tester")
    approve(articles, "a")
    articles.set_status("a", "approved", actor="tester", purpose="Veröffentlichung")
    approval = articles.approval("a")
    assert approval["holds"] and [a["purpose"] for a in approval["approvals"]] == [PURPOSE, "Veröffentlichung"]
    assert all(a["version_sha256"] == approval["sha256"] and a["holds"] for a in approval["approvals"])
    with pytest.raises(KnowledgeError, match="already approved"):
        articles.set_status("a", "approved", actor="tester", purpose=PURPOSE)
    knowledge.block("claim", claim, reason="editorial_withdrawal", actor="tester")
    approval = articles.approval("a")
    assert approval["status"] == "approved" and not approval["holds"] and not approval["approvals"][0]["holds"]
    with pytest.raises(KnowledgeError, match="needs a note"):
        articles.set_status("a", "withdrawn", actor="tester")
    assert articles.set_status("a", "withdrawn", actor="tester", note="Aussage gesperrt")["status"] == "withdrawn"


def test_a_new_version_starts_as_draft_and_has_no_approval(articles):
    articles.create("a", title="A", actor="tester")
    articles.save("a", "# A\n\nText. {: .ueberleitung}\n", actor="tester")
    review_all_ok(articles, "a")
    approve(articles, "a")
    version = articles.save("a", "# A\n\nText, neu. {: .ueberleitung}\n", actor="tester")
    assert version["status"] == "draft" and version["approvals"] == []
    assert articles.save("a", "# A\n\nText, neu. {: .ueberleitung}\n", actor="tester")["unchanged"]
    assert articles.approval("a", 1)["approvals"][0]["purpose"] == PURPOSE


def test_the_internal_export_is_marked_as_no_release(articles):
    articles.create("a", title="A", actor="tester")
    articles.save("a", "# A\n\nText. {: .ueberleitung}\n", actor="tester")
    review_all_ok(articles, "a")
    approve(articles, "a")
    exported = articles.export_markdown("a")
    assert "Zweck: interne Arbeitsfassung (keine Freigabe, nicht zur Weitergabe)" in exported
    assert "Status: approved" in exported and PURPOSE not in exported


# -- protection against reuse -----------------------------------------------------------------------

def test_blocked_or_withdrawn_claims_cannot_be_cited_or_repeated(articles, knowledge, root, rules):
    claim, _, _ = usable_claim(knowledge, root)
    other, _, _ = usable_claim(knowledge, root, text="Der Verband lehnte die Positivliste in dieser Form ab.",
                               quote="die Positivliste um Aktienfonds zu erweitern")
    articles.create("a", title="A", actor="tester")
    articles.save("a", body(claim), actor="tester")
    knowledge.block("claim", other, reason="privacy", actor="tester")
    with pytest.raises(KnowledgeError, match=f"cites claim A{other}"):
        articles.save("a", body(other), actor="tester")
    with pytest.raises(KnowledgeError, match=f"wording of hidden claim A{other}"):
        articles.save("a", body(claim, "\nDer Verband lehnte die Positivliste in dieser Form ab. {: .tatsache}\n"),
                      actor="tester")
    with pytest.raises(KnowledgeError, match="cites claim A999"):
        articles.save("a", body(999), actor="tester")
    rules.table[LOCAL_FILE] = SourceRestrictions(RESEARCH_PURPOSE, frozenset({Operation.READ}))
    with pytest.raises(KnowledgeError, match="may not be used"):
        articles.save("a", body(claim) + "\nNoch einmal. {: .ueberleitung}\n", actor="tester")
    with pytest.raises(KnowledgeError, match="quote of hidden evidence"):
        articles.save("a", f"# A\n\nWörtlich: {QUOTE}. {{: .quellenaussage}}\n", actor="tester")


def test_a_paraphrase_citing_a_claim_blocked_later_is_not_disclosed_anywhere(articles, knowledge, root, capsys):
    # Review of #149, findings 2 and 3: the stored reference counts, not only the wording.
    claim, _, _ = usable_claim(knowledge, root)
    paraphrase = "Die Fondsbranche wollte, dass ein einziger Prozentpunkt als Obergrenze gilt"
    articles.create("a", title="A", actor="tester")
    articles.save("a", f"# A\n\n## Teil\n\n{paraphrase} [[A{claim}]]. {{: .quellenaussage}}\n\nWeiter. {{: .ueberleitung}}\n",
                  actor="tester")
    review_all_ok(articles, "a")
    articles.review("a", 3, asserts_fact=True, basis="belegt", result="ok", actor="tester",
                    note=f"geprüft: {paraphrase}")
    articles.comment("a", f"Besser: {paraphrase} laut Papier", actor="anna", position=3)
    articles.comment("a", f"Gesamt: {paraphrase}", actor="anna")
    articles.propose("a", 3, f"{paraphrase}, sagt der Verband [[A{claim}]]. {{: .quellenaussage}}", actor="anna")
    articles.set_status("a", "in_review", actor="tester", note=f"bitte prüfen: {paraphrase}")
    articles.save("a", "# A\n\n## Teil\n\nNeu gefasst. {: .ueberleitung}\n", actor="tester")
    knowledge.block("claim", claim, reason="legal_requirement", actor="tester", delete=True)

    version = articles.version("a", 1)
    assert paraphrase not in version["body"] and "[gesperrt] (Passage 3)" in version["body"]
    assert version["status_event"]["note"] is None and 3 in version["hidden_passages"]
    assert [p["text"] for p in articles.passages("a", 1)][2] is None
    assert articles.reviews("a", 1)[3]["note"] is None
    assert all(c["text"] is None for c in articles.comments("a", 1))
    assert articles.proposals("a")[0]["text"] is None
    assert paraphrase not in json.dumps(articles.diff("a", 1, 2), ensure_ascii=False)
    exported = articles.export_markdown("a", 1, with_comments=True)
    assert paraphrase not in exported and "Gesperrt: Passagen 3 ausgelassen" in exported
    with pytest.raises(KnowledgeError, match="cannot be restored"):
        articles.restore("a", 1, actor="tester")
    for argv in (["show", "a", "--version", "1"], ["passages", "a", "--version", "1"], ["comments", "a"],
                 ["proposals", "a"], ["diff", "a", "1", "2"], ["list"]):
        assert knowledge_cli.main(["article", *argv, "--actor", "tester", "--store", str(root), "--workspace", "fall",
                                   "--json"]) == 0
    assert paraphrase not in capsys.readouterr().out
    assert "Neu gefasst" in articles.export_markdown("a")


def test_an_old_version_that_repeats_now_hidden_wording_is_not_shown_exported_or_restored(articles, knowledge, root):
    claim, _, _ = usable_claim(knowledge, root)
    articles.create("a", title="A", actor="tester")
    articles.save("a", f"# A\n\n{CLAIM_TEXT} {{: .quellenaussage}}\n", actor="tester")
    articles.save("a", "# A\n\nNeu gefasst. {: .ueberleitung}\n", actor="tester")
    knowledge.block("claim", claim, reason="legal_requirement", actor="tester")
    old = articles.version("a", 1)
    assert CLAIM_TEXT not in old["body"] and "hidden claim" in old["hidden_passages"][2]
    assert articles.passages("a", 1)[1]["text"] is None
    assert CLAIM_TEXT not in articles.export_markdown("a", 1)
    with pytest.raises(KnowledgeError, match="cannot be restored"):
        articles.restore("a", 1, actor="tester")


def test_a_hidden_heading_does_not_show_through_the_context_of_other_passages(articles, knowledge, root):
    claim, _, _ = usable_claim(knowledge, root)
    articles.create("a", title="A", actor="tester")
    articles.save("a", f"# A\n\n## Der Verband will den Deckel [[A{claim}]]\n\nText. {{: .ueberleitung}}\n",
                  actor="tester")
    knowledge.block("claim", claim, reason="privacy", actor="tester")
    passages = articles.passages("a")
    assert passages[1]["text"] is None and passages[2]["section"] == "[gesperrt]"


# -- import, export, comments, comparison, restoring, proposals -------------------------------------

def test_markdown_from_an_assistant_is_imported_unchanged_and_exported_for_editing(articles, tmp_path):
    source = tmp_path / "entwurf.md"
    raw = ("---\nAutorin: Jutta\nStand: 24.11.2026\nHilfsmittel: Claude (Anthropic)\nGeprüft durch: noch nicht geprüft\n"
           "---\n\n# Kostendeckel\n\nDer Deckel sinkt. {: .tatsache}\n\nGut so. {: .meinung}\n").encode()
    source.write_bytes(raw)
    version = articles.import_markdown(source.read_bytes(), name=source.name, slug="deckel", actor="tester")
    assert source.read_bytes() == raw
    assert (version["origin"], version["tools"], version["title"]) == ("imported", "Claude (Anthropic)", "Kostendeckel")
    assert version["source_name"] == "entwurf.md" and len(version["source_sha256"]) == 64
    assert [p["label"] for p in articles.passages("deckel")] == [None, "tatsache", "meinung"]
    articles.comment("deckel", "Quelle für den Deckel fehlt", actor="tester", position=2)
    exported = articles.export_markdown("deckel")
    assert exported.startswith("---\nTitel: Kostendeckel\n") and "Hilfsmittel: Claude (Anthropic)" in exported
    assert "Der Deckel sinkt. {: .tatsache}" in exported and "Quelle für den Deckel fehlt" not in exported
    assert "Quelle für den Deckel fehlt" in articles.export_markdown("deckel", with_comments=True)
    again = articles.import_markdown(exported.encode(), name="export.md", slug="deckel", actor="tester")
    assert again["unchanged"] and again["number"] == 1


def test_comments_can_be_resolved(articles):
    articles.create("a", title="A", actor="tester")
    articles.save("a", "# A\n\nText. {: .ueberleitung}\n", actor="tester")
    comment = articles.comment("a", "Zu lang", actor="anna", position=2)
    articles.resolve(comment, actor="tester", note="gekürzt")
    with pytest.raises(KnowledgeError, match="already resolved"):
        articles.resolve(comment, actor="tester")
    with pytest.raises(KnowledgeError, match="no passage 9"):
        articles.comment("a", "x", actor="anna", position=9)
    assert articles.comments("a")[0]["resolved"]


def test_versions_are_compared_and_restored_as_a_new_version(articles):
    articles.create("a", title="A", actor="tester")
    articles.save("a", "# A\n\nErster Satz bleibt. {: .ueberleitung}\n\nZweiter Satz alt. {: .meinung}\n",
                  actor="tester")
    articles.save("a", "# A\n\nErster Satz bleibt. {: .ueberleitung}\n\nZweiter Satz neu. {: .meinung}\n\n"
                  "Dritter. {: .ueberleitung}\n", actor="tester")
    diff = articles.diff("a", 1, 2)
    assert diff[0] == {"op": "changed", "old": 3, "new": 3, "words": [{"op": "replace", "old": "alt.", "new": "neu."}]}
    assert diff[1] == {"op": "added", "new": 4, "text": "Dritter."}
    restored = articles.restore("a", 1, actor="tester")
    assert (restored["number"], restored["origin"]) == (3, "restored")
    assert articles.version("a", 3)["body"] == articles.version("a", 1)["body"]
    assert [v["number"] for v in articles.versions("a")] == [1, 2, 3]


def test_a_proposal_changes_nothing_until_a_person_adopts_it(articles, knowledge):
    articles.create("a", title="A", actor="tester")
    articles.save("a", "# A\n\nEin sehr langer und umständlicher Satz. {: .ueberleitung}\n\nRest. {: .ueberleitung}\n",
                  actor="tester")
    proposal = articles.propose("a", 2, "Ein kurzer Satz. {: .ueberleitung}", actor="anna")
    assert articles.version("a")["number"] == 1
    adopted = articles.decide(proposal, adopt=True, actor="tester")
    latest = articles.version("a")
    assert latest["id"] == adopted["version"] and latest["origin"] == "proposal"
    assert latest["body"] == "# A\n\nEin kurzer Satz. {: .ueberleitung}\n\nRest. {: .ueberleitung}\n"
    stale = articles.propose("a", 3, "Anders. {: .ueberleitung}", actor="anna")
    articles.save("a", latest["body"] + "\nNeu. {: .ueberleitung}\n", actor="tester")
    with pytest.raises(KnowledgeError, match="propose again"):
        articles.decide(stale, adopt=True, actor="tester")
    assert articles.decide(stale, adopt=False, actor="tester")["decision"] == "rejected"
    run = knowledge.propose({"provider": "ollama", "model": "qwen3.6:27b", "external": False}, [], actor="tester", since=output.begin(knowledge.ctx))
    assert articles.propose("a", 2, "Vom Modell. {: .ueberleitung}", actor="tester", model_run=run["run"])
    assert [p["origin"] for p in articles.proposals("a")] == ["person", "person", "model"]


# -- command line -----------------------------------------------------------------------------------

def test_the_command_line_imports_reviews_approves_and_exports(root, tmp_path, capsys):
    source = tmp_path / "text.md"
    source.write_text("# Notiz\n\nDie Reform beginnt 2027. {: .tatsache}\n\nÜberleitung. {: .ueberleitung}\n")
    args = ["--actor", "tester", "--store", str(root), "--workspace", "fall"]

    def run(*argv):
        code = knowledge_cli.main([*argv, *args, "--json"])
        return code, json.loads(capsys.readouterr().out or "null")
    code, out = run("article", "import", str(source), "--slug", "notiz", "--tools", "ChatGPT")
    assert code == 0 and out["number"] == 1
    assert run("article", "review", "notiz", "1", "--basis", "keine_tatsache", "--result", "ok")[0] == 0
    assert run("article", "review", "notiz", "2", "--asserts-fact", "--basis", "allgemein_bekannt",
               "--result", "ok")[0] == 0
    assert run("article", "review", "notiz", "3", "--basis", "keine_tatsache", "--result", "ok")[0] == 0
    assert run("article", "status", "notiz", "in_review")[0] == 0
    assert run("article", "status", "notiz", "approved")[0] == 2  # no purpose
    code, out = run("article", "status", "notiz", "approved", "--purpose", PURPOSE)
    assert code == 0 and out["status"] == "approved"
    code, out = run("article", "approval", "notiz")
    assert out["holds"] and out["approvals"][0]["purpose"] == PURPOSE
    target = tmp_path / "export.md"
    assert knowledge_cli.main(["article", "export", "notiz", "--out", str(target), *args]) == 0
    assert "Status: approved" in target.read_text() and "Hilfsmittel: ChatGPT" in target.read_text()
