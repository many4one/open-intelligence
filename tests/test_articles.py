"""Articles (B3, ADR-068): versions, passages, passage reviews bound to text, evidence states and
context, comments, comparison and restoring, status, import and export, protection against reusing
blocked claims."""

import json
import socket
import sqlite3

import pytest

from fixed_rules import FixedRules
from open_intelligence.acquisition.common import LOCAL_FILE, RESEARCH_PURPOSE
from open_intelligence.cli_common import context
from open_intelligence.core.foundation import Operation, SourceRestrictions
from open_intelligence.data.scope import ScopeContext, WorkspaceRegistry
from open_intelligence.knowledge import cli as knowledge_cli
from open_intelligence.knowledge.articles import Articles, read
from open_intelligence.knowledge.store import SCHEMA, KnowledgeError, KnowledgeStore
from test_knowledge import AUTHORITY, QUOTE, STATEMENT, put

CLAIM_TEXT = "Der Verband fordert einen Kostendeckel von einem Prozentpunkt im Standarddepot."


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
    WorkspaceRegistry(root).create("fall", actor="tester", purpose="test")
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
    claim = knowledge.add_claim(text, kind="quellenaussage", actor="tester")
    evidence = knowledge.add_quote(claim, sha256=original.sha256, quote=quote, actor="tester")
    knowledge.assess(claim, decision="confirmed", note="belegt", actor="tester", state=2)
    assert knowledge.status(claim)["usable"]
    return claim, evidence, original


def body(claim, extra=""):
    return (f"# Altersvorsorge\n\n## Forderungen\n\nDer Verband verlangte einen niedrigen Deckel [[A{claim}]]. "
            f"{{: .quellenaussage}}\n\nDas war eine deutliche Ansage. {{: .einordnung}}\n{extra}")


def review_all_ok(articles, slug, knowledge):
    for p in articles.passages(slug):
        cited = bool(p["claims"])
        articles.review(slug, p["position"], asserts_fact=cited, basis="belegt" if cited else "keine_tatsache",
                        result="ok", actor="tester")


# -- reading passages -------------------------------------------------------------------------------

def test_passages_are_paragraphs_items_rows_and_quotes_with_labels_sections_and_claims():
    title, passages = read("# Titel\n\nEinleitung. {: .ueberleitung}\n\n## Teil A\n\n- erster Punkt [[A3]] {: .tatsache}\n"
                           "- zweiter Punkt {: .meinung}\n\n| Spalte | Wert |\n|---|---|\n| a | 1 {: .tatsache} |\n\n"
                           "> Ein Zitat {: .quellenaussage}\n\n### Unterteil\n\nOhne Kennzeichnung.\n")
    assert title == "Titel"
    assert [(p["kind"], p["label"], p["section"]) for p in passages] == [
        ("paragraph", "ueberleitung", ""), ("list_item", "tatsache", "Teil A"), ("list_item", "meinung", "Teil A"),
        ("table_row", "tatsache", "Teil A"), ("quote", "quellenaussage", "Teil A"),
        ("paragraph", None, "Teil A / Unterteil")]
    assert passages[1]["claims"] == [3] and passages[1]["text"] == "erster Punkt [[A3]]"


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
        assert db.execute("PRAGMA user_version").fetchone()[0] == 2
    Articles(knowledge).create("neu", title="Neu", actor="tester")


# -- reviews ----------------------------------------------------------------------------------------

def test_a_factual_assertion_needs_evidence_whatever_its_label(articles, knowledge, root):
    claim, _, _ = usable_claim(knowledge, root)
    articles.create("a", title="A", actor="tester")
    articles.save("a", body(claim) + "\nDer Deckel lag bei 1,5 Prozent. {: .meinung}\n", actor="tester")
    with pytest.raises(KnowledgeError, match="belegt or allgemein_bekannt"):
        articles.review("a", 3, asserts_fact=True, basis="keine_tatsache", result="ok", actor="tester")
    relabelled = articles.review("a", 3, asserts_fact=True, basis="allgemein_bekannt", result="ok", actor="tester")
    assert relabelled == {"review": relabelled["review"], "result": "change", "finding": "relabelled_fact"}
    with pytest.raises(KnowledgeError, match="cited claim"):
        articles.review("a", 2, asserts_fact=True, basis="belegt", result="ok", actor="tester")
    with pytest.raises(KnowledgeError, match="labelled quellenaussage"):
        articles.review("a", 1, asserts_fact=False, basis="keine_tatsache", result="ok", actor="tester")
    articles.review("a", 1, asserts_fact=True, basis="belegt", result="ok", actor="tester")
    articles.review("a", 2, asserts_fact=False, basis="keine_tatsache", result="ok", actor="tester")
    assert articles.problems("a") == [{"position": 3, "problem": "change requested: relabelled_fact"}]


def test_an_unlabelled_passage_cannot_pass(articles, knowledge, root):
    articles.create("a", title="A", actor="tester")
    articles.save("a", "# A\n\nOhne Kennzeichnung.\n", actor="tester")
    with pytest.raises(KnowledgeError, match="label the passage"):
        articles.review("a", 1, asserts_fact=False, basis="keine_tatsache", result="ok", actor="tester")
    assert articles.problems("a")[0]["problem"] == "no label"


def test_a_review_holds_for_unchanged_text_context_and_evidence_and_lapses_otherwise(articles, knowledge, root):
    claim, _, original = usable_claim(knowledge, root)
    articles.create("a", title="A", actor="tester")
    articles.save("a", body(claim) + "\n## Anderes\n\nWeiter. {: .ueberleitung}\n", actor="tester")
    review_all_ok(articles, "a", knowledge)
    assert articles.problems("a") == []
    # Next version: only the other section changes, so passages 1 and 2 keep their reviews.
    articles.save("a", body(claim) + "\n## Anderes\n\nWeiter so. {: .ueberleitung}\n", actor="tester")
    assert [p["position"] for p in articles.problems("a")] == [3]
    # A neighbour in the same section changes: passage 1 is unchanged but its context is not.
    articles.save("a", body(claim).replace("deutliche", "klare") + "\n## Anderes\n\nWeiter so. {: .ueberleitung}\n",
                  actor="tester")
    lapsed = {p["position"]: p["problem"] for p in articles.problems("a")}
    assert lapsed[1] == "review lapsed (context or evidence changed)" and 2 in lapsed
    review_all_ok(articles, "a", knowledge)
    assert articles.problems("a") == []
    # The cited claim gets new evidence: same text, same context, new evidence state.
    knowledge.add_quote(claim, sha256=original.sha256, quote="Positivliste um Aktienfonds", actor="tester",
                        direction="context")
    knowledge.assess(claim, decision="confirmed", note="erneut", actor="tester", state=3)
    assert [p["position"] for p in articles.problems("a")] == [1]


def test_approval_needs_a_clean_version_and_is_rechecked_later(articles, knowledge, root):
    claim, _, _ = usable_claim(knowledge, root)
    articles.create("a", title="A", actor="tester")
    articles.save("a", body(claim), actor="tester")
    with pytest.raises(KnowledgeError, match="cannot become approved"):
        articles.set_status("a", "approved", actor="tester")
    articles.set_status("a", "in_review", actor="tester")
    with pytest.raises(KnowledgeError, match="cannot approve"):
        articles.set_status("a", "approved", actor="tester")
    review_all_ok(articles, "a", knowledge)
    assert articles.set_status("a", "approved", actor="tester", note="fachlich geprüft")["status"] == "approved"
    assert articles.approval("a")["holds"]
    knowledge.block("claim", claim, reason="editorial_withdrawal", actor="tester")
    approval = articles.approval("a")
    assert approval["status"] == "approved" and not approval["holds"]
    with pytest.raises(KnowledgeError, match="needs a note"):
        articles.set_status("a", "withdrawn", actor="tester")
    assert articles.set_status("a", "withdrawn", actor="tester", note="Aussage gesperrt")["status"] == "withdrawn"


def test_a_new_version_starts_as_draft(articles, knowledge, root):
    articles.create("a", title="A", actor="tester")
    articles.save("a", "# A\n\nText. {: .ueberleitung}\n", actor="tester")
    articles.set_status("a", "in_review", actor="tester")
    assert articles.save("a", "# A\n\nText, neu. {: .ueberleitung}\n", actor="tester")["status"] == "draft"
    assert articles.save("a", "# A\n\nText, neu. {: .ueberleitung}\n", actor="tester")["unchanged"]


# -- protection against reuse -----------------------------------------------------------------------

def test_blocked_or_withdrawn_claims_cannot_be_cited_or_repeated(articles, knowledge, root, rules):
    claim, _, _ = usable_claim(knowledge, root)
    other, _, _ = usable_claim(knowledge, root, text="Der Verband lehnte die Positivliste in dieser Form ab.",
                               quote="die Positivliste um Aktienfonds zu erweitern")
    articles.create("a", title="A", actor="tester")
    articles.save("a", body(claim), actor="tester")
    knowledge.block("claim", other, reason="privacy", actor="tester")
    with pytest.raises(KnowledgeError, match=f"A{other} is claim blocked"):
        articles.save("a", body(other), actor="tester")
    with pytest.raises(KnowledgeError, match=f"wording of hidden claim A{other}"):
        articles.save("a", body(claim, "\nDer Verband lehnte die Positivliste in dieser Form ab. {: .tatsache}\n"),
                      actor="tester")
    # A source withdrawn later: its claim and its quote may not be reused either.
    rules.table[LOCAL_FILE] = SourceRestrictions(RESEARCH_PURPOSE, frozenset({Operation.READ}))
    with pytest.raises(KnowledgeError, match="may not be used"):
        articles.save("a", body(claim) + "\nNoch einmal. {: .ueberleitung}\n", actor="tester")
    with pytest.raises(KnowledgeError, match="quote of hidden evidence"):
        articles.save("a", f"# A\n\nWörtlich: {QUOTE}. {{: .quellenaussage}}\n", actor="tester")


def test_an_old_version_that_repeats_now_hidden_content_is_not_shown_exported_or_restored(articles, knowledge, root):
    claim, _, _ = usable_claim(knowledge, root)
    articles.create("a", title="A", actor="tester")
    articles.save("a", f"# A\n\n{CLAIM_TEXT} {{: .quellenaussage}}\n", actor="tester")
    articles.save("a", "# A\n\nNeu gefasst. {: .ueberleitung}\n", actor="tester")
    knowledge.block("claim", claim, reason="legal_requirement", actor="tester")
    old = articles.version("a", 1)
    assert old["body"] is None and "hidden claim" in old["protected"]
    assert articles.passages("a", 1)[0]["text"] is None
    with pytest.raises(KnowledgeError, match="cannot be exported"):
        articles.export_markdown("a", 1)
    with pytest.raises(KnowledgeError, match="cannot be restored"):
        articles.restore("a", 1, actor="tester")
    assert "Neu gefasst" in articles.export_markdown("a")


# -- import, export, comments, comparison, restoring, proposals -------------------------------------

def test_markdown_from_an_assistant_is_imported_unchanged_and_exported_for_editing(articles, knowledge, root, tmp_path):
    source = tmp_path / "entwurf.md"
    raw = ("---\nAutorin: Jutta\nStand: 24.11.2026\nHilfsmittel: Claude (Anthropic)\nGeprüft durch: noch nicht geprüft\n"
           "---\n\n# Kostendeckel\n\nDer Deckel sinkt. {: .tatsache}\n\nGut so. {: .meinung}\n").encode()
    source.write_bytes(raw)
    version = articles.import_markdown(source.read_bytes(), name=source.name, slug="deckel", actor="tester")
    assert source.read_bytes() == raw
    assert (version["origin"], version["tools"], version["title"]) == ("imported", "Claude (Anthropic)", "Kostendeckel")
    assert version["source_name"] == "entwurf.md" and len(version["source_sha256"]) == 64
    assert [p["label"] for p in articles.passages("deckel")] == ["tatsache", "meinung"]
    articles.comment("deckel", "Quelle für den Deckel fehlt", actor="tester", position=1)
    exported = articles.export_markdown("deckel")
    assert exported.startswith("---\nTitel: Kostendeckel\n") and "Hilfsmittel: Claude (Anthropic)" in exported
    assert "Der Deckel sinkt. {: .tatsache}" in exported and "Quelle für den Deckel fehlt" not in exported
    assert "Quelle für den Deckel fehlt" in articles.export_markdown("deckel", with_comments=True)
    again = articles.import_markdown(exported.encode(), name="export.md", slug="deckel", actor="tester")
    assert again["unchanged"] and again["number"] == 1


def test_comments_can_be_resolved(articles):
    articles.create("a", title="A", actor="tester")
    articles.save("a", "# A\n\nText. {: .ueberleitung}\n", actor="tester")
    comment = articles.comment("a", "Zu lang", actor="anna", position=1)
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
    assert diff[0] == {"op": "changed", "old": 2, "new": 2, "words": [{"op": "replace", "old": "alt.", "new": "neu."}]}
    assert diff[1] == {"op": "added", "new": 3, "text": "Dritter."}
    restored = articles.restore("a", 1, actor="tester")
    assert (restored["number"], restored["origin"]) == (3, "restored")
    assert articles.version("a", 3)["body"] == articles.version("a", 1)["body"]
    assert [v["number"] for v in articles.versions("a")] == [1, 2, 3]


def test_a_proposal_changes_nothing_until_a_person_adopts_it(articles, knowledge):
    articles.create("a", title="A", actor="tester")
    articles.save("a", "# A\n\nEin sehr langer und umständlicher Satz. {: .ueberleitung}\n\nRest. {: .ueberleitung}\n",
                  actor="tester")
    proposal = articles.propose("a", 1, "Ein kurzer Satz. {: .ueberleitung}", actor="anna")
    assert articles.version("a")["number"] == 1
    adopted = articles.decide(proposal, adopt=True, actor="tester")
    latest = articles.version("a")
    assert latest["id"] == adopted["version"] and latest["origin"] == "proposal"
    assert latest["body"] == "# A\n\nEin kurzer Satz. {: .ueberleitung}\n\nRest. {: .ueberleitung}\n"
    stale = articles.propose("a", 2, "Anders. {: .ueberleitung}", actor="anna")
    articles.save("a", latest["body"] + "\nNeu. {: .ueberleitung}\n", actor="tester")
    with pytest.raises(KnowledgeError, match="propose again"):
        articles.decide(stale, adopt=True, actor="tester")
    assert articles.decide(stale, adopt=False, actor="tester")["decision"] == "rejected"
    run = knowledge.propose({"provider": "ollama", "model": "qwen3.6:27b", "external": False}, [], actor="tester")
    assert articles.propose("a", 1, "Vom Modell. {: .ueberleitung}", actor="tester", model_run=run["run"])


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
    code, out = run("article", "review", "notiz", "1", "--asserts-fact", "--basis", "allgemein_bekannt",
                    "--result", "ok")
    assert code == 0
    assert run("article", "review", "notiz", "2", "--basis", "keine_tatsache", "--result", "ok")[0] == 0
    assert run("article", "status", "notiz", "in_review")[0] == 0
    code, out = run("article", "status", "notiz", "approved", "--note", "geprüft")
    assert code == 0 and out["status"] == "approved"
    target = tmp_path / "export.md"
    assert knowledge_cli.main(["article", "export", "notiz", "--out", str(target), *args]) == 0
    assert "Status: approved" in target.read_text() and "Hilfsmittel: ChatGPT" in target.read_text()
