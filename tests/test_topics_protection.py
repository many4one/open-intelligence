"""Review of C1.3 (#178): the reasons of removed assignments and removed case members are protected like every
other free text; notes follow the full permission check of C1.2; the rules of assignments hold for every entry
point; a deleted case leaves no assignment that a new case of the same name would inherit."""

import sqlite3

import pytest

from open_intelligence.data import output  # K2: the deletion identity taken before a run

from model_runs import proven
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
    assert stored(cases.path, "PRAGMA user_version") == [(9,)]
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


# -- review of 720a917 -----------------------------------------------------------------------------------------------
# 1. current permissions at relationships (no block, the permission is withdrawn afterwards)

from open_intelligence.cases.store import CaseError  # noqa: E402
from open_intelligence.data.original_store import OriginalStore, StoreError  # noqa: E402
from test_knowledge import case_with_versions  # noqa: E402
from test_cases import LAW_V1, LAW_V2  # noqa: E402


def unreadable(monkeypatch):
    """The original stores cannot be read now (temporarily); returns the call that makes them readable again."""
    real = OriginalStore.list

    def broken(self, **kwargs):
        raise StoreError("store_unavailable", "OperationalError")
    monkeypatch.setattr(OriginalStore, "list", broken)
    return lambda: monkeypatch.setattr(OriginalStore, "list", real)


def contradicted(root, data):
    """The claim of the fixture (it quotes the statement) contradicts a second claim without evidence; only the
    second one is assigned to a topic. And the first one was assigned to another topic and removed again."""
    knowledge = store_of(root)
    removed = removed_assignment(root, "claim", str(data["claim"]))
    other = knowledge.add_claim("Eine zweite Aussage.", kind="einordnung", rendering="interpretation", actor="jutta")
    knowledge.contradict(data["claim"], other, actor="jutta", note=NOTE)
    topic = knowledge.add_topic("nur-eine", title="Nur eine", actor="jutta")
    knowledge.assign(topic, "claim", str(other), actor="jutta")
    return {"removed": removed, "other": other, "topic": topic}


VIEWS = {
    "links of the other claim": lambda root, made: repr(store_of(root).links("claim", str(made["other"]))),
    "contradictions": lambda root, made: repr(store_of(root).contradictions(made["other"])),
    "topic with one of the two": lambda root, made: repr(store_of(root).entry_view(made["topic"])),
    "removed assignment": lambda root, made: repr(store_of(root).entry_view(made["removed"])),
    "page of the other claim": lambda root, made: client(root).get(f"/aussage/{made['other']}").text,
    "page of the topic": lambda root, made: client(root).get(f"/eintrag/{made['topic']}").text,
    "page of the removal": lambda root, made: client(root).get(f"/eintrag/{made['removed']}").text,
}


@pytest.mark.parametrize("view", list(VIEWS))
@pytest.mark.parametrize("change", ["withdrawn", "unreadable"])
def test_notes_and_reasons_follow_the_current_permission_of_every_claim(root, data, monkeypatch, view, change):
    """No block is set and nobody looked at the claim since: the permission of the original it quotes is
    withdrawn (or cannot be checked now). Every view asks for the current permission of every claim of a
    relationship first, also of the one that is not on the page."""
    made = contradicted(root, data)
    assert "VERTRAULICH" in VIEWS[view](root, made)
    if change == "withdrawn":
        refuse(monkeypatch, data["statement"].retrieval_id)
    else:
        restore = unreadable(monkeypatch)
    assert "VERTRAULICH" not in VIEWS[view](root, made)
    if change == "unreadable":  # temporary: nothing was recorded, and it is shown again
        restore()
        assert stored(store_of(root).path, "SELECT count(*) FROM invalidations") == [(0,)]
        assert "VERTRAULICH" in VIEWS[view](root, made)


def test_a_withdrawn_and_an_uncheckable_permission_are_told_apart(root, data, monkeypatch):
    made = contradicted(root, data)
    restore = unreadable(monkeypatch)
    [link] = [x for x in store_of(root).links("claim", str(made["other"])) if x["relation"] == "contradicts"]
    [removed] = store_of(root).entry_view(made["removed"])["removed"]
    assert (link["note"], link["hidden"], link["uncheckable"]) == (None, True, True)
    assert (removed["reason"], removed["hidden"], removed["uncheckable"]) == (None, True, True)
    assert "derzeit nicht prüfbar" in shown(client(root).get(f"/eintrag/{made['removed']}").text)
    restore()
    refuse(monkeypatch, data["statement"].retrieval_id)
    [link] = [x for x in store_of(root).links("claim", str(made["other"])) if x["relation"] == "contradicts"]
    [removed] = store_of(root).entry_view(made["removed"])["removed"]
    assert (link["note"], link["hidden"], link["uncheckable"]) == (None, True, False)
    assert (removed["reason"], removed["hidden"], removed["uncheckable"]) == (None, True, False)
    assert "derzeit nicht prüfbar" not in shown(client(root).get(f"/eintrag/{made['removed']}").text)


def test_a_removal_is_refused_while_a_permission_cannot_be_checked_and_keeps_no_reason_once_it_is_withdrawn(
        root, data, monkeypatch):
    """Temporarily uncheckable: nothing is decided and nothing is lost, the removal is refused. Withdrawn for
    good: the removal is recorded without the typed reason."""
    target = paper(root)
    knowledge = store_of(root)
    entry = knowledge.add_topic("rente", title="Rente", actor="jutta")
    link = knowledge.assign(entry, "original", target.sha256, actor="jutta")
    cases = CaseStore(context(root, "fall"))
    [member] = cases.members("altersvorsorge")
    restore = unreadable(monkeypatch)
    with pytest.raises(KnowledgeError, match="cannot be checked now"):
        store_of(root).unlink(link, reason=SECRET, actor="jutta")
    with pytest.raises(CaseError, match="cannot be checked now"):
        cases.remove("altersvorsorge", member.id, reason=SECRET, actor="jutta", authority=EVERYTHING)
    assert stored(knowledge.path, "SELECT count(*) FROM link_removals") == [(0,)]
    assert stored(cases.path, "SELECT count(*) FROM member_removals") == [(0,)] and cases.members("altersvorsorge")
    restore()
    refuse(monkeypatch, target.retrieval_id, data["statement"].retrieval_id)
    store_of(root).unlink(link, reason=SECRET, actor="jutta")
    cases.remove("altersvorsorge", member.id, reason=SECRET, actor="jutta", authority=EVERYTHING)
    assert "VERTRAULICH" not in texts(knowledge.path, "link_removals", "reason")
    assert "VERTRAULICH" not in texts(cases.path, "member_removals", "reason")
    assert stored(knowledge.path, "SELECT count(*) FROM link_removals") == [(1,)]
    [note] = cases.removals("altersvorsorge", authority=EVERYTHING)
    assert note["hidden"] and note["uncheckable"] is False


def test_a_relationship_of_a_claim_whose_permission_was_withdrawn_is_not_removed_with_a_reason(
        root, data, monkeypatch):
    """``unlink`` looks at the current permission itself; it does not rely on an earlier reading."""
    knowledge = store_of(root)
    entry = knowledge.add_topic("rente", title="Rente", actor="jutta")
    link = knowledge.assign(entry, "claim", str(data["claim"]), actor="jutta")
    refuse(monkeypatch, data["statement"].retrieval_id)
    with pytest.raises(KnowledgeError, match="protected"):
        store_of(root).unlink(link, reason=SECRET, actor="jutta")
    assert stored(knowledge.path, "SELECT count(*) FROM link_removals") == [(0,)]


# 5. history references

def history_reference(root, data):
    """A claim with a computed Verlauf finding (history reference 1) of case ``f``, and another claim related to
    that reference with a note; that relationship was also made a second time and removed with a reason."""
    knowledge = store_of(root)
    t1, t2 = put(root, LAW_V1, "v1.txt"), put(root, LAW_V2, "v2.txt")
    case_with_versions(root, t1, t2)
    claim = knowledge.add_claim("Der Beschluss lässt § 1 unverändert.", kind="tatsache", rendering="sinngemaess",
                                actor="jutta", case="f")
    ref = knowledge.add_history(claim, designation="§ 1", version="T2", actor="jutta")["history_ref"]
    other = knowledge.add_claim("Eine Einordnung dazu.", kind="einordnung", rendering="interpretation", actor="jutta")
    removed = knowledge.link(("claim", str(other)), "mentions", ("history_ref", str(ref)), actor="jutta", note=NOTE)
    knowledge.unlink(removed, reason=SECRET, actor="jutta")
    knowledge.link(("claim", str(other)), "concerns", ("history_ref", str(ref)), actor="jutta", note=NOTE)
    return {"ref": ref, "other": other, "t2": t2, "claim": claim}


@pytest.mark.parametrize("change", ["block the reference", "block an original", "withdraw an original",
                                    "unreadable"])
def test_notes_of_relationships_of_a_history_reference_are_hidden_with_it(root, data, monkeypatch, change):
    made = history_reference(root, data)

    def seen():
        return repr(store_of(root).links("claim", str(made["other"]))) + repr(
            store_of(root).links("history_ref", str(made["ref"]))) + client(root).get(
                f"/aussage/{made['other']}").text
    assert NOTE in seen()
    if change == "block the reference":
        store_of(root).block("history_ref", made["ref"], reason="privacy", actor="jutta")
    elif change == "block an original":
        block(root, made["t2"])
    elif change == "withdraw an original":
        refuse(monkeypatch, made["t2"].retrieval_id)
    else:
        unreadable(monkeypatch)
    assert "VERTRAULICH" not in seen()
    [link] = store_of(root).links("claim", str(made["other"]))
    assert link["hidden"] and link["uncheckable"] is (change == "unreadable")
    if change != "unreadable":
        # nothing new is related to it, and a removal keeps no typed reason
        with pytest.raises(KnowledgeError):
            store_of(root).link(("claim", str(made["other"])), "supports", ("history_ref", str(made["ref"])),
                                actor="jutta", note=NOTE)
        store_of(root).unlink(link["id"], reason="NOCH-EIN-" + SECRET, actor="jutta")
        assert "NOCH-EIN" not in texts(store_of(root).path, "link_removals", "reason")


@pytest.mark.parametrize("change", ["delete the reference", "delete an original"])
def test_notes_and_reasons_of_a_history_reference_are_erased_with_it(root, data, change):
    made = history_reference(root, data)
    knowledge = store_of(root)
    assert "VERTRAULICH" in texts(knowledge.path, "links", "note") + texts(knowledge.path, "link_removals", "reason")
    if change == "delete the reference":
        knowledge.block("history_ref", made["ref"], reason="privacy", actor="jutta", delete=True)
    else:
        delete_original(context(root, "fall"), EVERYTHING, made["t2"].retrieval_id, actor="jutta")
    assert "VERTRAULICH" not in texts(knowledge.path, "links", "note")
    assert "VERTRAULICH" not in texts(knowledge.path, "link_removals", "reason")
    assert stored(knowledge.path, "SELECT count(*) FROM link_removals") == [(1,)]  # the tombstone stays


# 2. case membership

@pytest.mark.parametrize("change", ["block", "withdrawn", "deleted", "unreadable"])
@pytest.mark.parametrize("entry_point", ["store", "cli"])
def test_an_original_that_may_not_be_read_now_does_not_become_a_case_member(root, data, monkeypatch, capsys,
                                                                             change, entry_point):
    target = paper(root)
    cases = CaseStore(context(root, "fall"))
    if change == "block":
        block(root, target)
    elif change == "withdrawn":
        refuse(monkeypatch, target.retrieval_id)
    elif change == "deleted":
        delete_original(context(root, "fall"), EVERYTHING, target.retrieval_id, actor="jutta")
    else:
        unreadable(monkeypatch)
    before = stored(cases.path, "SELECT count(*) FROM members")
    if entry_point == "store":
        with pytest.raises((CaseError, StoreError, ValueError)):
            cases.add("altersvorsorge", target.sha256, role="hint", label="Papier", authority=EVERYTHING,
                      actor="jutta", found_by=FoundBy.of("manual"))
    else:
        assert cases_cli.main(["add", "altersvorsorge", target.sha256, "--role", "hint", "--label", "Papier",
                               "--store", str(root), "--workspace", "fall", "--actor", "jutta"]) != 0
    assert stored(cases.path, "SELECT count(*) FROM members") == before


def test_adding_a_case_member_waits_for_a_running_deletion(root, data):
    """The deletion lock is held from the check to the commit: a member is added before a deletion (which then
    reports and cleans the case) or not at all, never to an original that is just being deleted."""
    target = paper(root)
    cases = CaseStore(context(root, "fall"))
    thread, outcome, release = while_a_deletion_runs(root, lambda: cases.add(
        "altersvorsorge", target.sha256, role="hint", label="Papier", authority=EVERYTHING, actor="jutta",
        found_by=FoundBy.of("manual")))
    try:  # what a deletion does to the stored original while it holds the lock
        assert thread.is_alive() and len(cases.members("altersvorsorge")) == 1
        ctx = context(root, "fall")
        next(s for s in ctx.readable() if s.exists() and s.list(authority=EVERYTHING, sha256=target.sha256)).delete(
            target.retrieval_id, authority=EVERYTHING)
    finally:
        release()
    thread.join(20)
    assert "error" in outcome and len(cases.members("altersvorsorge")) == 1


# 3. the identity of a deleted and a new case of the same name

def test_claims_and_decisions_of_a_deleted_case_stay_but_are_not_those_of_a_new_case_of_the_name(root, data):
    knowledge = store_of(root)
    cases = CaseStore(context(root, "fall"))
    old = data["claim"]
    state = knowledge.status(old)["state"]
    knowledge.assess(old, decision="confirmed", note="geprüft", actor="jutta", state=state)
    cases.delete("altersvorsorge", authority=EVERYTHING, actor="jutta")
    cases.create("altersvorsorge", title="Ein ganz anderer Fall", actor="jutta")  # in the same second
    new = knowledge.add_claim("Eine Aussage des neuen Falls.", kind="einordnung", rendering="interpretation",
                              actor="jutta", case="altersvorsorge")
    # kept: the claim, its text, its evidence and the decision on it
    claim = store_of(root).claim(old)
    assert claim["text"] and [a["decision"] for a in store_of(root).assessments(old)] == ["confirmed"]
    assert stored(knowledge.path, f"SELECT case_name FROM claims WHERE id = {old}") == [("altersvorsorge",)]
    # but it is a claim of the former case, not of the case that exists now
    assert (claim["case_name"], claim["former_case"]) == ("", "altersvorsorge")
    assert [c["id"] for c in store_of(root).claims(case="altersvorsorge")] == [new]
    assert store_of(root).claim(new)["case_name"] == "altersvorsorge"
    c = client(root)
    page = c.get(f"/aussage/{old}").text
    assert 'href="/fall/altersvorsorge' not in page and 'action="/fall/altersvorsorge' not in page
    assert "früherer Fall altersvorsorge" in shown(page)
    case_page = c.get("/fall/altersvorsorge").text
    assert f'href="/aussage/{new}"' in case_page and f'href="/aussage/{old}"' not in case_page
    # changes of the old claim are not checked against, or computed from, the new case
    with pytest.raises(KnowledgeError, match="belongs to a case"):
        store_of(root).add_history(old, designation="§ 1", version="T2", actor="jutta")
    other = paper(root)  # no document of the new case: evidence of a claim without a case
    assert store_of(root).add_quote(old, sha256=other.sha256, quote="zur Rente", actor="jutta")["status"] == "verified"
    with pytest.raises(KnowledgeError, match="no confirmed document"):
        store_of(root).add_quote(new, sha256=other.sha256, quote="zur Rente", actor="jutta")


def test_a_claim_made_while_its_case_is_deleted_is_not_stored(root, data):
    cases = CaseStore(context(root, "fall"))
    cases.create("kurz", title="Kurzer Fall", actor="jutta")
    knowledge = store_of(root)
    calls = {
        "add_claim": lambda: store_of(root).add_claim("Text.", kind="einordnung", rendering="interpretation",
                                                      actor="jutta", case="kurz"),
        "propose": lambda: store_of(root).propose(run, [{"text": "Vorschlag.", "kind": "hypothese", "case": "kurz"}],
                                                  actor="jutta", since=output.begin(store_of(root).ctx)),
    }
    # K1 (ADR-079, way 15): proposals of a model are stored only with the proof of the run they came from
    run = proven(knowledge.ctx, knowledge.authority, {"provider": "lokal", "model": "m", "external": False},
                 [data["statement"].sha256], proposals=[{"text": "Vorschlag.", "kind": "hypothese"}])
    threads = {name: while_a_deletion_runs(root, call) for name, call in list(calls.items())[:1]}
    thread, outcome, release = threads["add_claim"]
    second = threading.Thread(target=lambda: outcome.setdefault("propose", calls["propose"]()))
    second.start()
    time.sleep(0.3)
    try:
        assert thread.is_alive() and second.is_alive()
        with sqlite3.connect(cases.path) as db:
            db.execute("DELETE FROM cases WHERE name = 'kurz'")
    finally:
        release()
    thread.join(20), second.join(20)
    assert isinstance(outcome.get("error"), KnowledgeError) and outcome["propose"]["outcome"] == "failed"
    assert stored(knowledge.path, "SELECT count(*) FROM claims WHERE case_name = 'kurz'") == [(0,)]


def test_deleting_a_case_while_claims_are_made_for_it_gives_a_new_case_none_of_them(root, data):
    """The real deletion against real claims, many times, the name taken again at once."""
    knowledge = store_of(root)
    cases = CaseStore(context(root, "fall"))
    for round_ in range(12):
        cases.create("kurz", title="Kurzer Fall", actor="jutta")
        errors = []

        def add(errors=errors):
            try:
                store_of(root).add_claim("Text.", kind="einordnung", rendering="interpretation", actor="jutta",
                                         case="kurz")
            except KnowledgeError:
                pass  # the case was gone already
            except Exception as error:  # noqa: BLE001 - reported below
                errors.append(error)
        threads = [threading.Thread(target=add) for _ in range(4)]
        deleter = threading.Thread(target=lambda: cases.delete("kurz", authority=EVERYTHING, actor="jutta"))
        for thread in (*threads[:2], deleter, *threads[2:]):
            thread.start()
        for thread in (*threads, deleter):
            thread.join(30)
        assert errors == []
        cases.create("kurz", title="Neuer Fall", actor="jutta")
        assert store_of(root).claims(case="kurz") == []
        cases.delete("kurz", authority=EVERYTHING, actor="jutta")
    assert knowledge.claims(case="kurz") == []


# 4. a failure in the middle of deleting a case

def test_an_interrupted_deletion_of_a_case_is_recognisable_and_is_finished_by_repeating_it(root, data, monkeypatch):
    knowledge = store_of(root)
    topic = knowledge.add_topic("rente", title="Rente", actor="jutta")
    link = knowledge.assign(topic, "case", "altersvorsorge", actor="jutta", note=NOTE)
    cases = CaseStore(context(root, "fall"))
    real = KnowledgeStore.retire_case

    def fails(self, name, *, actor):
        raise sqlite3.OperationalError("disk I/O error")
    monkeypatch.setattr(KnowledgeStore, "retire_case", fails)
    with pytest.raises(sqlite3.OperationalError):
        cases.delete("altersvorsorge", authority=EVERYTHING, actor="jutta")
    # The state in between is one state: the case is gone (with its members), its deletion is recorded as not
    # finished, and nothing shows the relationship that is not ended yet.
    assert "altersvorsorge" not in {c["name"] for c in cases.list()}
    assert stored(cases.path, "SELECT name, finished FROM case_deletions") == [("altersvorsorge", 0)]
    assert cases.unfinished_deletions() == ["altersvorsorge"]
    assert stored(knowledge.path, "SELECT count(*) FROM link_removals") == [(0,)]
    view = store_of(root).entry_view(topic)
    assert view["cases"] == [] and view["assignments"] == [] and NOTE not in repr(view)
    assert NOTE not in client(root).get(f"/eintrag/{topic}").text
    # repeating it finishes it, once
    monkeypatch.setattr(KnowledgeStore, "retire_case", real)
    assert cases.delete("altersvorsorge", authority=EVERYTHING, actor="jutta") == 0
    assert stored(knowledge.path, "SELECT link, reason FROM link_removals") == [(link, "case deleted")]
    assert NOTE not in texts(knowledge.path, "links", "note")
    assert stored(cases.path, "SELECT name, finished FROM case_deletions") == [("altersvorsorge", 1)]
    assert cases.unfinished_deletions() == []
    with pytest.raises(CaseError):
        cases.delete("altersvorsorge", authority=EVERYTHING, actor="jutta")


def test_a_new_case_of_the_name_finishes_an_interrupted_deletion_first(root, data, monkeypatch):
    """The name is not taken again over an unfinished deletion: creating the case finishes it, or fails."""
    knowledge = store_of(root)
    topic = knowledge.add_topic("rente", title="Rente", actor="jutta")
    link = knowledge.assign(topic, "case", "altersvorsorge", actor="jutta")
    cases = CaseStore(context(root, "fall"))
    real = KnowledgeStore.retire_case
    monkeypatch.setattr(KnowledgeStore, "retire_case",
                        lambda self, name, *, actor: (_ for _ in ()).throw(sqlite3.OperationalError("locked")))
    with pytest.raises(sqlite3.OperationalError):
        cases.delete("altersvorsorge", authority=EVERYTHING, actor="jutta")
    with pytest.raises(CaseError, match="not finished"):
        cases.create("altersvorsorge", title="Neuer Fall", actor="jutta")
    monkeypatch.setattr(KnowledgeStore, "retire_case", real)
    cases.delete("altersvorsorge", authority=EVERYTHING, actor="jutta")
    cases.create("altersvorsorge", title="Neuer Fall", actor="jutta")
    assert stored(knowledge.path, "SELECT link, reason FROM link_removals") == [(link, "case deleted")]
    assert store_of(root).entry_view(topic)["cases"] == []


# 6. migration of the case database

def test_a_case_database_of_version_6_is_brought_to_the_current_version_step_by_step(root, data):
    cases = CaseStore(context(root, "fall"))
    before = stored(cases.path, "SELECT id, case_name, sha256, role FROM members")
    with sqlite3.connect(cases.path) as db:
        db.execute("DROP TABLE member_removals")
        db.execute("DROP TABLE case_deletions")
        db.execute("PRAGMA user_version = 6")
    assert cases.deletions() == {} and cases.removals("altersvorsorge", authority=EVERYTHING) == []
    assert stored(cases.path, "PRAGMA user_version") == [(9,)]
    assert stored(cases.path, "SELECT id, case_name, sha256, role FROM members") == before
    tables = {name for (name,) in stored(cases.path, "SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {"member_removals", "case_deletions"} <= tables
    columns = {row[1] for row in stored(cases.path, "PRAGMA table_info(case_deletions)")}
    assert {"name", "deleted_at", "deleted_by", "last_claim", "last_link", "finished"} <= columns


def test_a_case_database_of_version_8_gains_the_state_of_its_deletions(root, data):
    """Version 8 (the previous state of this step) recorded deletions without ``finished``: each was complete."""
    cases = CaseStore(context(root, "fall"))
    with sqlite3.connect(cases.path) as db:
        db.execute("DROP TABLE case_deletions")
        db.execute("CREATE TABLE case_deletions (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, "
                   "deleted_at TEXT NOT NULL, deleted_by TEXT NOT NULL, last_claim INTEGER NOT NULL, "
                   "last_link INTEGER NOT NULL)")
        db.execute("INSERT INTO case_deletions (name, deleted_at, deleted_by, last_claim, last_link) VALUES "
                   "('alt', '2026-01-01T00:00:00+00:00', 'jutta', 3, 4)")
        db.execute("PRAGMA user_version = 8")
    assert cases.deletions() == {"alt": {"last_claim": 3, "last_link": 4}} and cases.unfinished_deletions() == []
    assert stored(cases.path, "PRAGMA user_version") == [(9,)]
    assert stored(cases.path, "SELECT name, finished FROM case_deletions") == [("alt", 1)]


def test_the_command_line_names_an_unfinished_deletion_and_finishes_it(root, data, monkeypatch, capsys):
    store_of(root).add_topic("rente", title="Rente", actor="jutta")
    real = KnowledgeStore.retire_case
    monkeypatch.setattr(KnowledgeStore, "retire_case",
                        lambda self, name, *, actor: (_ for _ in ()).throw(OSError("disk full")))
    common = ["--actor", "jutta", "--store", str(root), "--workspace", "fall"]
    assert cases_cli.main(["delete", "altersvorsorge", *common]) != 0
    capsys.readouterr()
    assert cases_cli.main(["list", *common]) == 0
    assert "altersvorsorge: deletion not finished" in capsys.readouterr().out
    monkeypatch.setattr(KnowledgeStore, "retire_case", real)
    assert cases_cli.main(["delete", "altersvorsorge", *common]) == 0
    capsys.readouterr()
    assert cases_cli.main(["list", *common]) == 0
    assert "not finished" not in capsys.readouterr().out


# -- review of 798a39d -----------------------------------------------------------------------------------------------
# 1. the retrieval that becomes a member is one of the permitted copies

from open_intelligence.cases import store as case_store_module  # noqa: E402
from open_intelligence.documents import source_text  # noqa: E402
from test_knowledge import LOCAL_FILE, OriginalRecord, private_file_restrictions, public_restrictions  # noqa: E402

SAME = "Dieselben Bytes liegen öffentlich und im Arbeitsbereich."


@pytest.mark.parametrize("refused", ["public", "private"])
def test_a_case_member_is_a_copy_this_scope_may_read_not_another_copy_of_the_bytes(root, data, monkeypatch, refused):
    """Identical bytes in the public area and in the workspace, only one of the copies may be read: the member
    names that copy, whichever is newer."""
    allowed = "private" if refused == "public" else "public"
    copies = {}
    for where, retrieved in ((allowed, "2026-11-24T10:00:00+00:00"), (refused, "2026-11-25T10:00:00+00:00")):
        workspace = "fall" if where == "private" else None  # the refused copy is the newest of all
        record = OriginalRecord(SAME.encode(), "sec" if workspace is None else LOCAL_FILE, "document", "gleich.txt",
                                "https://example.test/gleich.txt", "https://example.test/gleich.txt", retrieved,
                                "text/plain", 200, {})
        restrictions = public_restrictions() if workspace is None else private_file_restrictions()
        copies[where] = [context(root, workspace).originals().put(record, restrictions=restrictions,
                                                                  authority=AUTHORITY).retrieval]
    newest = source_text.find_by_sha(context(root, "fall"), EVERYTHING, copies[allowed][0].sha256)[1]
    assert newest.retrieval_id == copies[refused][0].retrieval_id  # what a choice by SHA-256 alone would take
    assert len({c.sha256 for group in copies.values() for c in group}) == 1
    refuse(monkeypatch, *[c.retrieval_id for c in copies[refused]])
    cases = CaseStore(context(root, "fall"))
    member = cases.add("altersvorsorge", copies[allowed][0].sha256, role="hint", label="Gleich", authority=EVERYTHING,
                       actor="jutta", found_by=FoundBy.of("manual"))
    assert member.retrieval_id in {c.retrieval_id for c in copies[allowed]}
    assert stored(cases.path, f"SELECT retrieval_id FROM members WHERE id = {member.id}") == [(member.retrieval_id,)]
    # and with no permitted copy left there is no member
    refuse(monkeypatch, *[c.retrieval_id for group in copies.values() for c in group])
    with pytest.raises(CaseError):
        cases.add("altersvorsorge", copies[allowed][0].sha256, role="source", label="Gleich", authority=EVERYTHING,
                  actor="jutta", found_by=FoundBy.of("manual"))


# 2. a case deleted and created again between the first check and the lock

def swapped_once(root, monkeypatch, target, name):
    """Before ``target.name`` runs the first time, case ``altersvorsorge`` is deleted and a new case of the name
    is created: what an operation prepared for the earlier case meets when it comes to store."""
    real = getattr(target, name)
    done = []

    def swapping(*args, **kwargs):
        if not done:
            done.append(True)
            cases = CaseStore(context(root, "fall"))
            cases.delete("altersvorsorge", authority=EVERYTHING, actor="jutta")
            cases.create("altersvorsorge", title="Ein ganz anderer Fall", actor="jutta")
        return real(*args, **kwargs)
    monkeypatch.setattr(target, name, swapping)


PREPARED = {
    "claim": lambda root, data: store_of(root).add_claim(
        "Für den früheren Fall.", kind="einordnung", rendering="interpretation", actor="jutta", case="altersvorsorge"),
    "claim with quote": lambda root, data: store_of(root).add_claim_with_quote(
        "Für den früheren Fall.", kind="quellenaussage", rendering="sinngemaess", actor="jutta",
        sha256=data["statement"].sha256, quote=QUOTE, case="altersvorsorge"),
    "verbatim claim": lambda root, data: store_of(root).add_verbatim_claim(
        sha256=data["statement"].sha256, quote=QUOTE, actor="jutta", case="altersvorsorge"),
    # K1 (ADR-079, way 15): a run that names an original is stored only with the proof of the run
    "proposal": lambda root, data: store_of(root).propose(
        proven(store_of(root).ctx, store_of(root).authority, {"provider": "lokal", "model": "m", "external": False},
               [data["statement"].sha256], proposals=[{"text": "Vorschlag.", "kind": "hypothese", "evidence": [
                   {"sha256": data["statement"].sha256, "quote": QUOTE}]}]),
        [{"text": "Vorschlag.", "kind": "hypothese", "case": "altersvorsorge",
          "evidence": [{"sha256": data["statement"].sha256, "quote": QUOTE}]}], actor="jutta", since=output.begin(store_of(root).ctx)),
    "relationship": lambda root, data: store_of(root).assign(data["topic"], "case", "altersvorsorge", actor="jutta"),
    "quote of a claim": lambda root, data: store_of(root).add_quote(
        data["claim"], sha256=data["statement"].sha256, quote=QUOTE, actor="jutta", direction="context"),
}


@pytest.mark.parametrize("operation", list(PREPARED))
def test_what_was_prepared_for_a_case_is_not_stored_for_a_new_case_of_the_name(root, data, monkeypatch, operation):
    knowledge = store_of(root)
    data["topic"] = knowledge.add_topic("rente", title="Rente", actor="jutta")
    counts = "SELECT (SELECT count(*) FROM claims), (SELECT count(*) FROM links), (SELECT count(*) FROM evidence)"
    before = stored(knowledge.path, counts)
    if operation == "proposal":
        # K2 (#192 6.8, E-1 point 5): ``propose`` holds the deletion lock from its first read to its commit, so a
        # case can be deleted only before that span: right after ``propose`` took which case exists (``_seen``)
        real_seen, done = KnowledgeStore._seen, []

        def seen_then_swapped(self, *cases):
            seen = real_seen(self, *cases)
            if not done:
                done.append(True)
                swapping = CaseStore(context(root, "fall"))
                swapping.delete("altersvorsorge", authority=EVERYTHING, actor="jutta")
                swapping.create("altersvorsorge", title="Ein ganz anderer Fall", actor="jutta")
            return seen
        monkeypatch.setattr(KnowledgeStore, "_seen", seen_then_swapped)
    else:
        swapped_once(root, monkeypatch, KnowledgeStore, "_transaction_for")
    try:
        outcome = PREPARED[operation](root, data)
    except KnowledgeError as error:
        outcome = error
    assert isinstance(outcome, KnowledgeError) or outcome.get("outcome") == "failed", outcome
    assert stored(knowledge.path, counts) == before
    assert store_of(root).claims(case="altersvorsorge") == []  # the new case has nothing


def test_a_member_prepared_for_a_case_is_not_added_to_a_new_case_of_the_name(root, data, monkeypatch):
    target = paper(root)
    cases = CaseStore(context(root, "fall"))
    real, done = case_store_module.deletion_lock, []

    def swapping(*args, **kwargs):
        if not done and not kwargs.get("exclusive"):
            done.append(True)
            cases.delete("altersvorsorge", authority=EVERYTHING, actor="jutta")
            cases.create("altersvorsorge", title="Ein ganz anderer Fall", actor="jutta")
        return real(*args, **kwargs)
    monkeypatch.setattr(case_store_module, "deletion_lock", swapping)
    with pytest.raises(CaseError, match="deleted and created again"):
        cases.add("altersvorsorge", target.sha256, role="hint", label="Papier", authority=EVERYTHING, actor="jutta",
                  found_by=FoundBy.of("manual"))
    assert cases.members("altersvorsorge") == []


# 3. one spelling of a numeric id

def test_a_claim_or_history_reference_has_one_id_however_it_is_written(root, data, capsys):
    knowledge = store_of(root)
    one = data["claim"]
    two = knowledge.add_claim("Eine zweite Aussage.", kind="einordnung", rendering="interpretation", actor="jutta")
    topic = knowledge.add_topic("rente", title="Rente", actor="jutta")
    with pytest.raises(KnowledgeError, match="itself"):
        knowledge.link(("claim", str(one)), "contradicts", ("claim", f"0{one}"), actor="jutta")
    with pytest.raises(KnowledgeError, match="itself"):
        knowledge.contradict(one, f"00{one}", actor="jutta")
    knowledge.contradict(one, two, actor="jutta")
    for first, second in ((f"0{one}", str(two)), (str(two), f"0{one}"), (f"00{one}", f"0{two}")):
        with pytest.raises(KnowledgeError, match="already exists"):
            knowledge.link(("claim", first), "contradicts", ("claim", second), actor="jutta")
    knowledge.assign(topic, "claim", f"0{one}", actor="jutta")
    with pytest.raises(KnowledgeError, match="already exists"):
        knowledge.assign(topic, "claim", str(one), actor="jutta")
    common = ["--actor", "jutta", "--store", str(root), "--workspace", "fall"]
    assert knowledge_cli.main(["link", f"claim:0{one}", "concerns", "entry:thema:rente", *common]) != 0
    assert knowledge_cli.main(["link", f"claim:0{two}", "contradicts", f"claim:{one}", *common]) != 0
    assert knowledge_cli.main(["link", f"claim:0{two}", "concerns", "entry:thema:rente", *common]) == 0
    assert knowledge_cli.main(["link", f"claim:{two}", "concerns", "entry:thema:rente", *common]) != 0
    for bad in ("１", "²", "+1", " 1", "1.0"):  # not a number as an id is written
        with pytest.raises(KnowledgeError):
            knowledge.link(("claim", bad), "concerns", ("entry", str(topic)), actor="jutta")
    assert stored(knowledge.path, "SELECT from_id, to_id FROM links WHERE from_kind = 'claim' ORDER BY id") == [
        (str(one), str(two)), (str(one), str(topic)), (str(two), str(topic))]
    assert [c["id"] for c in store_of(root).entry_view(topic)["claims"]] == [one, two]


def test_a_history_reference_is_named_by_its_number_only(root, data):
    made = history_reference(root, data)
    knowledge = store_of(root)
    with pytest.raises(KnowledgeError, match="already exists"):
        knowledge.link(("claim", f"0{made['other']}"), "concerns", ("history_ref", f"0{made['ref']}"), actor="jutta")
    assert stored(knowledge.path, "SELECT DISTINCT to_id FROM links WHERE to_kind = 'history_ref'") == [
        (str(made["ref"]),)]
