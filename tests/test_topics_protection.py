"""Review of C1.3 (#178): the reasons of removed assignments and removed case members are protected like every
other free text; notes follow the full permission check of C1.2; the rules of assignments hold for every entry
point; a deleted case leaves no assignment that a new case of the same name would inherit."""

import sqlite3

import pytest

from open_intelligence.acquisition.deletion import delete_original
from open_intelligence.cases import cli as cases_cli
from open_intelligence.cases.store import CaseStore, FoundBy
from open_intelligence.cli_common import context
from open_intelligence.data.scope import ScopeContext, WorkspaceRegistry
from open_intelligence.knowledge import cli as knowledge_cli
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from test_knowledge import AUTHORITY, QUOTE, put
from test_library_protection import block, refuse
from test_redaktion import client, data, post, root  # noqa: F401 - fixtures
from test_redaktion_library import EVERYTHING, connector_original, indexed, shown

SECRET = "VERTRAULICHER-GRUND mit Wortlaut aus dem Papier"
NOTE = "VERTRAULICHE-NOTIZ zum Papier"


def store_of(root, workspace="fall"):
    return KnowledgeStore(context(root, workspace), EVERYTHING)


def removed_assignment(root, kind, ident, workspace="fall", name="rente"):
    """A topic to which ``ident`` was assigned (with a note) and removed again with a confidential reason."""
    knowledge = store_of(root, workspace)
    try:
        entry = knowledge.entry(f"thema:{name}")["id"]
    except KnowledgeError:
        entry = knowledge.add_topic(name, title="Rente", actor="jutta")
    link = knowledge.assign(entry, kind, ident, actor="jutta", note=NOTE)
    knowledge.unlink(link, reason=SECRET, actor="jutta")
    return entry


def texts(path, table, column) -> str:
    with sqlite3.connect(path) as db:
        return repr(db.execute(f"SELECT {column} FROM {table}").fetchall())


def paper(root, name="papier", workspace="fall"):
    return indexed(root, connector_original(root, workspace, name=name, title="Papier " + name,
                                            text=f"Das Papier {name} zur Rente."), workspace)


# -- 1. reasons of removals ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("change", ["block", "refuse"])
def test_the_reason_of_a_removed_assignment_is_hidden_with_its_original(root, data, monkeypatch, change):
    target = paper(root)
    entry = removed_assignment(root, "original", target.sha256)
    c = client(root)
    assert SECRET in shown(c.get(f"/eintrag/{entry}").text)
    block(root, target) if change == "block" else refuse(monkeypatch, target.retrieval_id)
    assert SECRET not in c.get(f"/eintrag/{entry}").text
    [removed] = store_of(root).entry_view(entry)["removed"]
    assert removed["reason"] is None and removed["hidden"]
    assert removed["actor"] == "jutta" and removed["kind"] == "original"  # who, when and what stay


def test_the_reason_of_a_removed_assignment_is_erased_with_its_original(root, data):
    target = paper(root)
    entry = removed_assignment(root, "original", target.sha256)
    knowledge = store_of(root)
    delete_original(context(root, "fall"), EVERYTHING, target.retrieval_id, actor="jutta")
    assert "VERTRAULICH" not in texts(knowledge.path, "link_removals", "reason")
    assert "VERTRAULICH" not in texts(knowledge.path, "links", "note")
    with sqlite3.connect(knowledge.path) as db:  # the tombstone stays: which link, who, when
        assert db.execute("SELECT count(*), min(actor) FROM link_removals").fetchone() == (1, "jutta")
        assert db.execute("SELECT from_id FROM links").fetchone()[0] == target.sha256
    assert "VERTRAULICH" not in client(root).get(f"/eintrag/{entry}").text


def test_reasons_and_notes_follow_a_claim_whose_evidence_is_blocked_or_deleted(root, data):
    """Indirectly: the claim quotes the original. Blocking the original's text hides the claim's text, and with it
    the notes and removal reasons of the claim's relationships; deleting the original erases them."""
    knowledge = store_of(root)
    entry = removed_assignment(root, "claim", str(data["claim"]))
    other = knowledge.add_claim("Eine zweite Aussage.", kind="einordnung", rendering="interpretation", actor="jutta")
    knowledge.contradict(data["claim"], other, actor="jutta", note=NOTE)
    c = client(root)
    assert SECRET in shown(c.get(f"/eintrag/{entry}").text) and NOTE in c.get(f"/aussage/{other}").text
    block(root, data["statement"])
    assert knowledge.claim(data["claim"])["text"] is None
    for address in (f"/eintrag/{entry}", f"/aussage/{other}", f"/aussage/{data['claim']}"):
        page = c.get(address).text
        assert "VERTRAULICH" not in page, address
    delete_original(context(root, "fall"), EVERYTHING, data["statement"].retrieval_id, actor="jutta")
    assert "VERTRAULICH" not in texts(knowledge.path, "link_removals", "reason")
    assert "VERTRAULICH" not in texts(knowledge.path, "links", "note")


def test_the_reason_of_a_removed_assignment_goes_with_a_deleted_claim_or_entry(root, data):
    knowledge = store_of(root)
    entry = removed_assignment(root, "claim", str(data["claim"]))
    knowledge.block("claim", data["claim"], reason="privacy", actor="jutta", delete=True)
    assert "VERTRAULICH" not in texts(knowledge.path, "link_removals", "reason")
    removed_assignment(root, "case", "altersvorsorge")
    knowledge.block("entry", entry, reason="privacy", actor="jutta", delete=True)
    assert "VERTRAULICH" not in texts(knowledge.path, "link_removals", "reason")


def test_deleted_wording_is_erased_from_removal_reasons_too(root, data):
    """A reason that repeats a quote word for word is treated like every other free text (``WORDING``)."""
    knowledge = store_of(root)
    entry = knowledge.add_topic("zitat", title="Zitat", actor="jutta")
    link = knowledge.assign(entry, "case", "altersvorsorge", actor="jutta")
    knowledge.unlink(link, reason=f"weil dort steht: {QUOTE}", actor="jutta")
    [evidence] = knowledge.evidence(data["claim"])
    knowledge.block("evidence", evidence["id"], reason="privacy", actor="jutta", delete=True)
    assert QUOTE not in texts(knowledge.path, "link_removals", "reason")


@pytest.mark.parametrize("change", ["block", "refuse"])
def test_the_reason_of_a_removed_case_member_is_hidden_with_its_original(root, data, monkeypatch, change):
    cases = CaseStore(context(root, "fall"))
    [member] = cases.members("altersvorsorge")
    cases.remove("altersvorsorge", member.id, reason=SECRET, actor="jutta", authority=EVERYTHING)
    c = client(root)
    assert SECRET in shown(c.get("/fall/altersvorsorge").text)
    block(root, data["statement"]) if change == "block" else refuse(monkeypatch, data["statement"].retrieval_id)
    assert SECRET not in c.get("/fall/altersvorsorge").text
    [note] = cases.removals("altersvorsorge", authority=EVERYTHING)
    assert note["reason"] is None and note["hidden"] and note["removed_by"] == "jutta" and note["role"] == "source"


def test_the_reason_of_a_removed_case_member_is_erased_with_its_original(root, data):
    cases = CaseStore(context(root, "fall"))
    [member] = cases.members("altersvorsorge")
    cases.remove("altersvorsorge", member.id, reason=SECRET, actor="jutta", authority=EVERYTHING)
    done = delete_original(context(root, "fall"), EVERYTHING, data["statement"].retrieval_id, actor="jutta")
    assert not done.errors
    assert "VERTRAULICH" not in texts(cases.path, "member_removals", "reason")
    with sqlite3.connect(cases.path) as db:  # tombstone metadata stays
        assert db.execute("SELECT sha256, role, removed_by FROM member_removals").fetchone() == (
            data["statement"].sha256, "source", "jutta")
    assert "VERTRAULICH" not in client(root).get("/fall/altersvorsorge").text


# -- 2. one protection check ------------------------------------------------------------------------------------------

def test_the_note_of_an_assignment_is_hidden_when_its_original_may_not_be_read_now(root, data, monkeypatch):
    target = paper(root)
    knowledge = store_of(root)
    entry = knowledge.add_topic("rente", title="Rente", actor="jutta")
    knowledge.assign(entry, "original", target.sha256, actor="jutta", note=NOTE)
    assert knowledge.links("entry", str(entry))[0]["note"] == NOTE
    refuse(monkeypatch, target.retrieval_id)  # not blocked: the source's rules no longer permit reading
    [link] = store_of(root).links("entry", str(entry))
    assert link["note"] is None and link["hidden"]
    [assignment] = store_of(root).entry_view(entry)["assignments"]
    assert assignment["note"] is None


def test_a_block_committed_after_the_check_still_refuses_the_assignment(root, data, monkeypatch):
    """The check before the transaction may be stale: inside the transaction the blocks are read again."""
    target = paper(root)
    knowledge = store_of(root)
    entry = knowledge.add_topic("rente", title="Rente", actor="jutta")
    block(root, target)
    monkeypatch.setattr(ScopeContext, "may_show", lambda self, *a, **k: True)  # the answer from before the block
    with pytest.raises(KnowledgeError):
        knowledge.assign(entry, "original", target.sha256, actor="jutta")
    assert knowledge.entry_view(entry)["assignments"] == []


# -- 3. the rules hold for every entry point --------------------------------------------------------------------------

def test_link_enforces_the_rules_of_assignments_whoever_calls_it(root, data, capsys):
    knowledge = store_of(root)
    target = paper(root)
    topic = knowledge.add_topic("rente", title="Rente", actor="jutta")
    sha, claim = target.sha256, str(data["claim"])
    for source, relation, goal in (
            (("original", sha), "concerns", ("entry", str(topic))),      # an original is part_of a topic
            (("claim", claim), "part_of", ("entry", str(topic))),        # a claim concerns it
            (("claim", claim), "mentions", ("entry", str(topic))),
            (("entry", str(topic)), "concerns", ("claim", claim)),       # a topic is the target, never the source
            (("history_ref", "1"), "concerns", ("entry", str(topic))),
            (("original", sha), "part_of", ("case", "altersvorsorge")),  # membership lives in the case store
            (("case", "altersvorsorge"), "part_of", ("original", sha))):
        with pytest.raises(KnowledgeError):
            knowledge.link(source, relation, goal, actor="jutta")
    assert knowledge.entry_view(topic)["assignments"] == []
    common = ["--actor", "jutta", "--store", str(root), "--workspace", "fall"]
    assert knowledge_cli.main(["link", f"original:{sha}", "concerns", "entry:thema:rente", *common]) != 0
    assert knowledge_cli.main(["link", f"original:{sha}", "part_of", "case:altersvorsorge", *common]) != 0
    assert knowledge_cli.main(["entry", "add", "--kind", "thema", "--identity", "thema:Kein Kurzname", "--title", "X",
                               *common]) != 0
    assert knowledge_cli.main(["entry", "add", "--kind", "organisation", "--identity", "thema:verband", "--title", "X",
                               *common]) != 0
    # the permitted way works from the command line as well, with the same result as in the Redaktion
    assert knowledge_cli.main(["link", f"original:{sha}", "part_of", "entry:thema:rente", *common]) == 0
    assert knowledge_cli.main(["link", f"original:{sha}", "part_of", "entry:thema:rente", *common]) != 0  # once
    assert knowledge.entry_view(topic)["originals"] == [sha]
    capsys.readouterr()


def test_nothing_is_related_to_or_removed_from_protected_entries_and_claims(root, data):
    knowledge = store_of(root)
    topic = knowledge.add_topic("rente", title="Rente", actor="jutta")
    link = knowledge.assign(topic, "claim", str(data["claim"]), actor="jutta")
    knowledge.block("claim", data["claim"], reason="privacy", actor="jutta")
    with pytest.raises(KnowledgeError):  # a blocked claim cannot be changed, also not by removing its relationships
        knowledge.unlink(link, reason="weg damit", actor="jutta")
    case_link = knowledge.assign(topic, "case", "altersvorsorge", actor="jutta")
    knowledge.block("entry", topic, reason="privacy", actor="jutta")
    for call in (lambda: knowledge.assign(topic, "case", "altersvorsorge", actor="jutta"),
                 lambda: knowledge.link(("case", "altersvorsorge"), "concerns", ("entry", str(topic)), actor="jutta"),
                 lambda: knowledge.unlink(case_link, reason="weg damit", actor="jutta")):
        with pytest.raises(KnowledgeError):
            call()
    common = ["--actor", "jutta", "--store", str(root), "--workspace", "fall"]
    assert knowledge_cli.main(["unlink", str(case_link), "--reason", "weg damit", *common]) != 0
    with sqlite3.connect(knowledge.path) as db:
        assert db.execute("SELECT count(*) FROM link_removals").fetchone()[0] == 0


# -- 4. a deleted case leaves nothing a new case of its name would inherit --------------------------------------------

def test_a_deleted_case_ends_its_assignments_and_a_new_case_of_the_name_starts_without_them(root, data, capsys):
    knowledge = store_of(root)
    topic = knowledge.add_topic("rente", title="Rente", actor="jutta")
    cases = CaseStore(context(root, "fall"))
    cases.create("kurz", title="Kurzer Fall", actor="jutta")
    knowledge.assign(topic, "case", "kurz", actor="jutta", note=NOTE)
    assert "kurz" in knowledge.entry_view(topic)["cases"]
    assert cases_cli.main(["delete", "kurz", "--workspace", "fall", "--store", str(root), "--actor", "jutta"]) == 0
    view = knowledge.entry_view(topic)
    assert view["cases"] == [] and view["assignments"] == []
    assert [(r["kind"], r["reason"]) for r in view["removed"]] == [("case", "case deleted")]
    cases.create("kurz", title="Ein ganz anderer Fall", actor="jutta")
    assert knowledge.entry_view(topic)["cases"] == [] and knowledge.topics_of("case", "kurz") == []
    c = client(root)
    listed = c.get(f"/eintrag/{topic}").text.split("<h2>Fälle</h2>")[1].split("<form")[0]  # the topic's cases
    assert "Ein ganz anderer Fall" not in listed and "Noch kein Fall" in listed
    knowledge.assign(topic, "case", "kurz", actor="jutta")  # an explicit new assignment is possible
    assert knowledge.entry_view(topic)["cases"] == ["kurz"]
    capsys.readouterr()


def test_an_assignment_older_than_its_case_is_not_shown(root, data):
    """Defence in depth: should a case vanish without the knowledge layer hearing of it (its database replaced),
    a relationship made before the present case existed does not attach to it, and one to a missing case is
    not shown."""
    knowledge = store_of(root)
    topic = knowledge.add_topic("rente", title="Rente", actor="jutta")
    cases = CaseStore(context(root, "fall"))
    cases.create("alt", title="Alter Fall", actor="jutta")
    knowledge.assign(topic, "case", "alt", actor="jutta")
    with sqlite3.connect(cases.path) as db:  # the case is gone behind the store's back
        db.execute("DELETE FROM cases WHERE name = 'alt'")
    assert knowledge.entry_view(topic)["cases"] == []
    with sqlite3.connect(cases.path) as db:  # and a later case takes the name
        db.execute("INSERT INTO cases (name, title, created_at, created_by) VALUES "
                   "('alt', 'Neuer Fall', '2099-01-01T00:00:00+00:00', 'jutta')")
    assert knowledge.entry_view(topic)["cases"] == [] and knowledge.topics_of("case", "alt") == []


# -- 5. public area and protected workspaces --------------------------------------------------------------------------

def test_a_public_block_hides_notes_and_reasons_in_every_workspace(root, data):
    public = indexed(root, put(root, "Ein öffentliches Papier zur Rente.", "oeffentlich.txt", workspace=None), None)
    knowledge = store_of(root)
    topic = knowledge.add_topic("rente", title="Rente", actor="jutta")
    link = knowledge.assign(topic, "original", public.sha256, actor="jutta", note=NOTE)
    c = client(root)
    assert "oeffentlich.txt" in shown(c.get(f"/eintrag/{topic}").text)  # a public original in a workspace's topic
    knowledge.unlink(link, reason=SECRET, actor="jutta")
    knowledge.assign(topic, "original", public.sha256, actor="jutta", note=NOTE)
    block(root, public, None)  # blocked in the public area
    page = c.get(f"/eintrag/{topic}").text
    assert "VERTRAULICH" not in page and "oeffentlich.txt" not in page
    with pytest.raises(KnowledgeError):
        store_of(root, "anderer").assign(store_of(root, "anderer").add_topic("x", title="X", actor="jutta"),
                                         "original", public.sha256, actor="jutta")


def test_the_public_area_and_a_protected_workspace_keep_their_own_topics(root, data):
    WorkspaceRegistry(root).create("geschuetzt", actor="jutta", purpose="test", protection="keine_externe_ki")
    target = paper(root, "intern", "geschuetzt")
    protected = store_of(root, "geschuetzt")
    topic = protected.add_topic("rente", title="Rente geschützt", actor="jutta")
    protected.assign(topic, "original", target.sha256, actor="jutta")
    public_store = KnowledgeStore(context(root, None), EVERYTHING)
    public_topic = public_store.add_topic("rente", title="Rente öffentlich", actor="jutta")
    c = client(root, workspace="geschuetzt")
    assert "Papier intern" in shown(c.get(f"/eintrag/{topic}").text)
    for other in (client(root), client(root, workspace=None)):
        assert "Rente geschützt" not in other.get("/themen").text
    with pytest.raises(KnowledgeError):  # an original of the protected workspace is not stored in the public area
        public_store.assign(public_topic, "original", target.sha256, actor="jutta")
    with pytest.raises(KnowledgeError):
        store_of(root).assign(store_of(root).add_topic("rente", title="R", actor="jutta"), "original", target.sha256,
                              actor="jutta")


# -- final edge cases: reasons written after a deletion, deletions running at the same time, cases through claims ----

import threading  # noqa: E402
import time  # noqa: E402

from open_intelligence.data.scope import deletion_lock  # noqa: E402


def stored(path, statement):
    with sqlite3.connect(path) as db:
        return db.execute(statement).fetchall()


def while_a_deletion_runs(root, call):
    """Start ``call`` in a thread while the deletion lock is held, as a running deletion holds it; returns (thread,
    release). The caller asserts that nothing was written, releases and joins."""
    lock = deletion_lock(root, exclusive=True)
    lock.__enter__()
    outcome = {}

    def run():
        try:
            outcome["result"] = call()
        except Exception as error:  # noqa: BLE001 - asserted by the caller
            outcome["error"] = error
    thread = threading.Thread(target=run)
    thread.start()
    time.sleep(0.4)
    return thread, outcome, lambda: lock.__exit__(None, None, None)


@pytest.mark.parametrize("change", ["delete", "block"])
def test_a_reason_given_after_the_original_is_gone_is_not_stored(root, data, change):
    """The cleanup of a deletion ran already: a removal made afterwards must not bring free text about the
    original back into the database."""
    target = paper(root)
    knowledge = store_of(root)
    entry = knowledge.add_topic("rente", title="Rente", actor="jutta")
    link = knowledge.assign(entry, "original", target.sha256, actor="jutta")
    if change == "delete":
        delete_original(context(root, "fall"), EVERYTHING, target.retrieval_id, actor="jutta")
    else:
        block(root, target)
    store_of(root).unlink(link, reason=SECRET, actor="jutta")
    assert "VERTRAULICH" not in texts(knowledge.path, "link_removals", "reason")
    assert stored(knowledge.path, "SELECT link, actor FROM link_removals") == [(link, "jutta")]  # removed, and noted
    assert store_of(root).entry_view(entry)["assignments"] == []


@pytest.mark.parametrize("change", ["delete", "block"])
def test_a_case_member_reason_given_after_the_original_is_gone_is_not_stored(root, data, change):
    cases = CaseStore(context(root, "fall"))
    [member] = cases.members("altersvorsorge")
    if change == "delete":
        delete_original(context(root, "fall"), EVERYTHING, data["statement"].retrieval_id, actor="jutta")
    else:
        block(root, data["statement"])
    cases.remove("altersvorsorge", member.id, reason=SECRET, actor="jutta", authority=EVERYTHING)
    assert "VERTRAULICH" not in texts(cases.path, "member_removals", "reason")
    assert stored(cases.path, "SELECT member_id, sha256, removed_by FROM member_removals") == [
        (member.id, data["statement"].sha256, "jutta")]
    assert cases.members("altersvorsorge") == []


def test_a_removal_waits_for_a_running_deletion(root, data):
    """A removal with an original takes the deletion lock: it runs before a deletion (whose cleanup then erases its
    reason) or after it (when the reason is not stored), never in between."""
    target = paper(root)
    knowledge = store_of(root)
    entry = knowledge.add_topic("rente", title="Rente", actor="jutta")
    link = knowledge.assign(entry, "original", target.sha256, actor="jutta")
    cases = CaseStore(context(root, "fall"))
    [member] = cases.members("altersvorsorge")
    for path, table, call in (
            (knowledge.path, "link_removals", lambda: store_of(root).unlink(link, reason=SECRET, actor="jutta")),
            (cases.path, "member_removals", lambda: cases.remove("altersvorsorge", member.id, reason=SECRET,
                                                                 actor="jutta", authority=EVERYTHING))):
        thread, outcome, release = while_a_deletion_runs(root, call)
        try:
            assert thread.is_alive() and stored(path, f"SELECT count(*) FROM {table}") == [(0,)]
        finally:
            release()
        thread.join(20)
        assert not thread.is_alive() and "error" not in outcome, outcome
        assert stored(path, f"SELECT count(*) FROM {table}") == [(1,)]


def test_an_assignment_made_while_its_case_is_deleted_leaves_no_active_relationship(root, data):
    knowledge = store_of(root)
    topic = knowledge.add_topic("rente", title="Rente", actor="jutta")
    cases = CaseStore(context(root, "fall"))
    cases.create("kurz", title="Kurzer Fall", actor="jutta")
    thread, outcome, release = while_a_deletion_runs(
        root, lambda: store_of(root).assign(topic, "case", "kurz", actor="jutta"))
    try:  # the deletion of the case, as ``CaseStore.delete`` does it under this lock
        assert thread.is_alive()
        knowledge.retire_case("kurz", actor="jutta")
        with sqlite3.connect(cases.path) as db:
            db.execute("DELETE FROM cases WHERE name = 'kurz'")
    finally:
        release()
    thread.join(20)
    assert isinstance(outcome.get("error"), KnowledgeError)  # the case is gone: nothing is assigned
    assert stored(knowledge.path, "SELECT count(*) FROM links WHERE from_kind = 'case' AND id NOT IN "
                                  "(SELECT link FROM link_removals)") == [(0,)]


def test_deleting_a_case_holds_the_deletion_lock(root, data):
    cases = CaseStore(context(root, "fall"))
    cases.create("kurz", title="Kurzer Fall", actor="jutta")
    thread, outcome, release = while_a_deletion_runs(
        root, lambda: cases.delete("kurz", authority=EVERYTHING, actor="jutta"))
    try:
        assert thread.is_alive() and cases.get("kurz")
    finally:
        release()
    thread.join(20)
    assert "error" not in outcome and "kurz" not in {c["name"] for c in cases.list()}


def test_a_stale_relationship_does_not_prevent_a_new_assignment(root, data):
    """A relationship to a case that vanished behind the store's back is stale. It must not make a new assignment
    to a later case of the name "already exist": it is ended with a note, then the new one is stored."""
    knowledge = store_of(root)
    topic = knowledge.add_topic("rente", title="Rente", actor="jutta")
    cases = CaseStore(context(root, "fall"))
    cases.create("alt", title="Alter Fall", actor="jutta")
    old = knowledge.assign(topic, "case", "alt", actor="jutta")
    with sqlite3.connect(cases.path) as db:
        db.execute("DELETE FROM cases WHERE name = 'alt'")
        db.execute("INSERT INTO cases (name, title, created_at, created_by) VALUES "
                   "('alt', 'Neuer Fall', '2099-01-01T00:00:00+00:00', 'jutta')")
    with sqlite3.connect(knowledge.path) as db:  # a relationship of the new case is later than the case
        new = knowledge.assign(topic, "case", "alt", actor="jutta")
        db.execute("UPDATE links SET at = '2099-01-02T00:00:00+00:00' WHERE id = ?", (new,))
    assert stored(knowledge.path, "SELECT link, reason FROM link_removals") == [(old, "case deleted")]
    assert knowledge.entry_view(topic)["cases"] == ["alt"]
    assert [a["link"] for a in knowledge.entry_view(topic)["assignments"]] == [new]


def test_a_new_case_of_the_name_inherits_nothing_even_within_the_same_second(root, data):
    """Delete and create again at once (the stored times have a resolution of one second): the relationships and
    claims of the deleted case are told from those of the new one by what existed when it was deleted."""
    knowledge = store_of(root)
    topic = knowledge.add_topic("rente", title="Rente", actor="jutta")
    knowledge.assign(topic, "claim", str(data["claim"]), actor="jutta")  # a claim of case altersvorsorge
    knowledge.assign(topic, "case", "altersvorsorge", actor="jutta")
    cases = CaseStore(context(root, "fall"))
    assert knowledge.entry_view(topic)["cases"] == ["altersvorsorge"]
    cases.delete("altersvorsorge", authority=EVERYTHING, actor="jutta")
    view = knowledge.entry_view(topic)
    assert view["cases"] == [] and [c["id"] for c in view["claims"]] == [data["claim"]]
    assert view["claims"][0]["case_present"] is False
    c = client(root)
    assert "0" in shown(c.get("/themen").text).split("Rente")[1].split()[4:8]  # no case counted for the topic
    cases.create("altersvorsorge", title="Ein ganz anderer Fall", actor="jutta")  # in the same second
    view = knowledge.entry_view(topic)
    assert view["cases"] == [] and view["claims"][0]["case_present"] is False
    page = c.get(f"/eintrag/{topic}").text
    listed = page.split("<h2>Fälle</h2>")[1].split("<form")[0]
    assert "Noch kein Fall" in listed and 'href="/fall/altersvorsorge"' not in page.split("<h2>Widersprüche</h2>")[0]
    # what is made for the new case belongs to it
    new_claim = knowledge.add_claim("Eine Aussage des neuen Falls.", kind="einordnung", rendering="interpretation",
                                    actor="jutta", case="altersvorsorge")
    knowledge.assign(topic, "claim", str(new_claim), actor="jutta")
    knowledge.assign(topic, "case", "altersvorsorge", actor="jutta")
    view = knowledge.entry_view(topic)
    assert view["cases"] == ["altersvorsorge"]
    assert {c["id"]: c["case_present"] for c in view["claims"]} == {data["claim"]: False, new_claim: True}
    # stored: one tombstone of the deleted case with what existed then, no content
    [(name, last_claim, last_link)] = stored(cases.path, "SELECT name, last_claim, last_link FROM case_deletions")
    assert name == "altersvorsorge" and last_claim >= data["claim"] and last_link >= 2


def test_a_case_database_of_the_previous_version_gains_the_table_of_deleted_cases(root, data):
    """A database written by the previous state of this step (version 7, without ``case_deletions``) is brought
    up to date when it is opened; nothing in it changes."""
    cases = CaseStore(context(root, "fall"))
    before = stored(cases.path, "SELECT name, title FROM cases")
    with sqlite3.connect(cases.path) as db:
        db.execute("DROP TABLE case_deletions")
        db.execute("PRAGMA user_version = 7")
    assert cases.deletions() == {}
    assert stored(cases.path, "PRAGMA user_version") == [(8,)]
    assert stored(cases.path, "SELECT name, title FROM cases") == before


def test_deleting_a_case_while_it_is_assigned_leaves_no_relationship_without_a_case(root, data):
    """The real deletion against real assignments, many times: whichever comes first, afterwards no active
    relationship names a case that is gone."""
    knowledge = store_of(root)
    cases = CaseStore(context(root, "fall"))
    topics = [knowledge.add_topic(f"thema-{n}", title=f"Thema {n}", actor="jutta") for n in range(4)]
    for round_ in range(15):
        name = f"kurz-{round_}"
        cases.create(name, title="Kurzer Fall", actor="jutta")
        errors = []

        def assign(topic, name=name, errors=errors):
            try:
                store_of(root).assign(topic, "case", name, actor="jutta")
            except KnowledgeError:
                pass  # the case was gone already
            except Exception as error:  # noqa: BLE001 - reported below
                errors.append(error)
        threads = [threading.Thread(target=assign, args=(topic,)) for topic in topics]
        for thread in threads[:2]:
            thread.start()
        deleter = threading.Thread(target=lambda name=name: cases.delete(name, authority=EVERYTHING, actor="jutta"))
        deleter.start()
        for thread in threads[2:]:
            thread.start()
        for thread in [*threads, deleter]:
            thread.join(30)
        assert errors == []
        assert stored(knowledge.path, "SELECT count(*) FROM links WHERE from_kind = 'case' AND id NOT IN "
                                      "(SELECT link FROM link_removals)") == [(0,)]
