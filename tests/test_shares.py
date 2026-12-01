"""C2.1 (ADR-076): sharing single claims with another workspace (the common private library), read live there.

A share is bound to one claim, one evidence state, one target workspace and one purpose; it is stored in the
workspace that shares and holds no content. The target reads the claim where it is, and every read checks the
share, the evidence state, the claim's usability, the protection levels and the blocks as they are then.
"""

import hashlib
import json
import sqlite3
import threading

import pytest

from open_intelligence.acquisition.deletion import delete_original
from open_intelligence.cli_common import context
from open_intelligence.core.foundation import Operation
from open_intelligence.data import shares as share_reader
from open_intelligence.data.original_store import OperatorAuthority, OriginalStore, StoreError
from open_intelligence.data.releases import ResearchReleases
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.knowledge import cli as knowledge_cli, research, shared
from open_intelligence.knowledge.store import SCHEMA_VERSION, UID_PATTERN, KnowledgeError, KnowledgeStore
from open_intelligence.redaktion.app import Config, create_app
from test_library_protection import block, refuse
from test_redaktion import TOKEN, client, post, root  # noqa: F401 - fixture
from test_redaktion_library import EVERYTHING, connector_original, indexed, shown
from test_research import FUTURE, QUOTES, filled, store_of

LIBRARY = "bibliothek"
PURPOSE = "Positionen zum Kostendeckel zusammenführen"
SECRET = "GEHEIME-NOTIZ nur im Quellbereich"


@pytest.fixture
def made(root):
    """Workspace ``fall`` with a usable claim (and things that are *not* shared), ``anderer`` likewise, and the
    library, an ordinary private workspace."""
    WorkspaceRegistry(root).create(LIBRARY, actor="jutta", purpose="gemeinsame Bibliothek", protection="standard")
    data = {name: filled(root, name) for name in ("fall", "anderer")}
    knowledge = store_of(root, "fall")
    data["private"] = knowledge.add_claim_with_quote(
        "Nicht geteilte Aussage zum Standarddepot.", kind="quellenaussage", rendering="sinngemaess", actor="jutta",
        sha256=data["fall"]["statement"].sha256, quote=QUOTES["fall"])["claim"]
    knowledge.assess(data["private"], decision="confirmed", note=SECRET, actor="jutta",
                     state=knowledge.status(data["private"])["state"])
    data["open"] = knowledge.add_claim("Ungeprüfte Einordnung.", kind="einordnung", rendering="interpretation",
                                       actor="jutta")
    return data


def share(root, claim, *, workspace="fall", target=LIBRARY, **options):
    [record] = store_of(root, workspace).share([claim], target, purpose=PURPOSE, actor="jutta", **options)
    return record


def received(root, workspace=LIBRARY, authority=EVERYTHING):
    return shared.received(context(root, workspace), authority)


def snapshot(directory):
    return {str(p.relative_to(directory)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(directory.rglob("*")) if p.is_file() and p.name != ".deletion.lock"}


def rows(path, statement):
    with sqlite3.connect(path) as db:
        return db.execute(statement).fetchall()


# -- sharing ---------------------------------------------------------------------------------------------------------

def test_a_usable_claim_is_shared_in_its_current_evidence_state_and_read_live_in_the_library(root, made):
    knowledge = store_of(root, "fall")
    claim = made["fall"]["claim"]
    state = knowledge.status(claim)
    record = share(root, claim)
    ids = {w.label: w.workspace_id for w in WorkspaceRegistry(root).list()[0]}
    assert record["status"] == "active" and record["target"] == ids[LIBRARY] and record["purpose"] == PURPOSE
    assert (record["claim"], record["state_number"], record["state_uid"]) == (claim, state["state"], state["state_uid"])
    assert record["created_by"] == "jutta" and record["created_at"] and UID_PATTERN.fullmatch(record["uid"])
    assert (record["source_protection"], record["carried"]) == ("standard", 0)
    [item] = received(root)
    assert item["status"] == "active" and item["share"] == record["uid"] and item["source"] == "fall"
    assert (item["purpose"], item["shared_by"]) == (PURPOSE, "jutta")
    assert item["claim"]["text"] == "Aussage aus fall: Position zum Kostendeckel."
    assert item["claim"]["uid"] == knowledge.claim(claim)["uid"] and item["claim"]["state_uid"] == state["state_uid"]
    assert item["claim"]["checks"]["support"] == "confirmed" and item["claim"]["checks"]["quote"] == "verified"
    [evidence] = item["evidence"]
    assert evidence["quote"] == QUOTES["fall"] and evidence["title"]
    assert item["protection"] == "standard"
    assert shared.get(context(root, LIBRARY), EVERYTHING, record["uid"]) == item
    # nothing was copied: the library's directory holds no knowledge database and no text of the claim
    library = context(root, LIBRARY).directory
    assert not (library / "wissen.sqlite3").exists()
    assert all(b"Kostendeckel" not in p.read_bytes() for p in library.rglob("*") if p.is_file())
    # the only thing stored is the share, in the workspace that shares, and it holds no content
    [stored] = rows(knowledge.path, "SELECT * FROM shares")
    assert "Kostendeckel" not in json.dumps(stored, ensure_ascii=False).replace(PURPOSE, "")


@pytest.mark.parametrize("which, message", [("open", "not usable"), ("unknown", "no claim"), ("blocked", "not usable"),
                                            ("superseded", "not usable"), ("rejected", "not usable")])
def test_a_claim_that_is_not_usable_is_not_shared(root, made, which, message):
    knowledge = store_of(root, "fall")
    claim = {"open": made["open"], "unknown": 999}.get(which, made["fall"]["claim"])
    if which == "blocked":
        knowledge.block("claim", claim, reason="privacy", actor="jutta")
    elif which == "superseded":
        knowledge.add_claim("Korrigierte Fassung.", kind="einordnung", rendering="interpretation", actor="jutta",
                            supersedes=claim)
    elif which == "rejected":
        knowledge.assess(claim, decision="rejected", note="falsch", actor="kollegin",
                         state=knowledge.status(claim)["state"])
    with pytest.raises(KnowledgeError, match=message):
        knowledge.share([claim], LIBRARY, purpose=PURPOSE, actor="jutta")
    assert rows(knowledge.path, "SELECT count(*) FROM shares") == [(0,)] and received(root) == []


@pytest.mark.parametrize("target, purpose, message", [
    ("fall", PURPOSE, "another workspace"), ("gibt-es-nicht", PURPOSE, "target workspace"),
    ("../x", PURPOSE, "target workspace"), (LIBRARY, " ", "purpose"), (LIBRARY, "zwei\nZeilen", "one line"),
    (LIBRARY, "x" * 501, "one line")])
def test_a_share_needs_another_existing_workspace_and_a_purpose(root, made, target, purpose, message):
    knowledge = store_of(root, "fall")
    with pytest.raises(KnowledgeError, match=message):
        knowledge.share([made["fall"]["claim"]], target, purpose=purpose, actor="jutta")
    assert rows(knowledge.path, "SELECT count(*) FROM shares") == [(0,)]


def test_several_claims_are_shared_each_on_its_own_or_none_and_never_a_whole_workspace(root, made):
    knowledge = store_of(root, "fall")
    with pytest.raises(KnowledgeError, match="never shared as a whole"):
        knowledge.share([], LIBRARY, purpose=PURPOSE, actor="jutta")
    with pytest.raises(KnowledgeError, match="not usable"):  # one of them is not usable: none is shared
        knowledge.share([made["fall"]["claim"], made["open"]], LIBRARY, purpose=PURPOSE, actor="jutta")
    assert rows(knowledge.path, "SELECT count(*) FROM shares") == [(0,)]
    both = knowledge.share([made["fall"]["claim"], made["private"], made["fall"]["claim"]], LIBRARY,
                           purpose=PURPOSE, actor="jutta")
    assert [r["claim"] for r in both] == [made["fall"]["claim"], made["private"]]
    assert len({r["uid"] for r in both}) == 2 and all(r["purpose"] == PURPOSE for r in both)
    with pytest.raises(KnowledgeError, match="already shared"):
        knowledge.share([made["private"]], LIBRARY, purpose="noch einmal", actor="jutta")
    assert len(received(root)) == 2


def test_the_public_area_shares_nothing_and_receives_nothing(root, made):
    public = KnowledgeStore(context(root, None), EVERYTHING)
    with pytest.raises(KnowledgeError, match="public area"):
        public.share([1], LIBRARY, purpose=PURPOSE, actor="jutta")
    assert shared.received(context(root, None), EVERYTHING) == [] and context(root, None).shares_received() == []


def test_sharing_and_reading_need_the_permission_to_pass_excerpts_on(root, made):
    reading = OperatorAuthority("jutta", "open-source-research", frozenset(
        {Operation.READ, Operation.PROCESS, Operation.PERSIST}), "test")
    with pytest.raises(StoreError):
        KnowledgeStore(context(root, "fall"), reading).share([made["fall"]["claim"]], LIBRARY, purpose=PURPOSE,
                                                             actor="jutta")
    share(root, made["fall"]["claim"])
    with pytest.raises(StoreError):
        received(root, authority=reading)


# -- nothing else of the sharing workspace ---------------------------------------------------------------------------

def test_the_library_sees_the_shared_claim_and_nothing_else_of_the_workspace(root, made):
    knowledge = store_of(root, "fall")
    topic = knowledge.entry("thema:kostendeckel")["id"]
    knowledge.contradict(made["fall"]["claim"], made["private"], actor="jutta", note=SECRET)
    record = share(root, made["fall"]["claim"])
    text = json.dumps(received(root), ensure_ascii=False)
    for hidden in ("Nicht geteilte Aussage", "Ungeprüfte Einordnung", SECRET, "reform-fall", "Reform (fall)",
                   "thema:kostendeckel", made["fall"]["statement"].retrieval_id, "geprüft"):
        assert hidden not in text, hidden
    assert topic and made["fall"]["statement"].sha256 not in text
    # a share is the only way in: no other claim, no share of another target, no guessed uid
    other = share(root, made["private"], target="anderer")
    assert [i["share"] for i in received(root)] == [record["uid"]]
    assert [i["share"] for i in received(root, "anderer")] == [other["uid"]]
    for guess in (other["uid"], "0" * 36, "", knowledge.claim(made["private"])["uid"]):
        with pytest.raises(KnowledgeError, match="no such share for this workspace"):
            shared.get(context(root, LIBRARY), EVERYTHING, guess)
    reader = KnowledgeStore(context(root, "fall"), EVERYTHING, read_only=True)
    ids = {w.label: w.workspace_id for w in WorkspaceRegistry(root).list()[0]}
    assert reader.shared_content(other["uid"], target=ids[LIBRARY]) == {"status": "unknown"}
    assert reader.shared_content("0" * 36, target=ids[LIBRARY]) == {"status": "unknown"}
    assert reader.shared_content(record["uid"], target=ids[LIBRARY])["status"] == "active"
    # the low-level reading gives records addressed to the workspace and no content
    for _, row in share_reader.addressed_to(root, ids[LIBRARY]):
        assert set(row) == set(share_reader.FIELDS)
        assert "Kostendeckel" not in json.dumps(row, ensure_ascii=False).replace(PURPOSE, "")


def test_reading_shares_stores_nothing_in_either_workspace(root, made, monkeypatch):
    share(root, made["fall"]["claim"])
    source, library = context(root, "fall").directory, context(root, LIBRARY).directory
    before = snapshot(source), snapshot(library)
    for _ in range(2):
        assert received(root)[0]["status"] == "active"
    assert (snapshot(source), snapshot(library)) == before
    # also when the read finds a withdrawn permission, which the sharing workspace itself would record
    refuse(monkeypatch, made["fall"]["statement"].retrieval_id)
    assert received(root)[0]["status"] == "unavailable"
    assert (snapshot(source), snapshot(library)) == before


def test_a_share_is_not_a_research_release_and_a_release_is_not_a_share(root, made):
    """Three separate authorizations: sharing opens no search, a release makes nothing shared."""
    share(root, made["fall"]["claim"])
    report = research.claims(context(root, LIBRARY), EVERYTHING, "Kostendeckel", person="jutta")
    assert report["results"] == [] and [p["kind"] for p in report["parts"]] == ["own", "public"]
    ResearchReleases(root).create(["anderer", LIBRARY], purpose="Suche", valid_until=FUTURE, actor="jutta")
    assert [i["source"] for i in received(root)] == ["fall"]
    assert len(research.claims(context(root, LIBRARY), EVERYTHING, "Kostendeckel", person="jutta")["results"]) == 1


# -- revocation and time ---------------------------------------------------------------------------------------------

def test_a_revocation_holds_at_the_next_read_and_is_recorded_for_good(root, made):
    record = share(root, made["fall"]["claim"])
    knowledge = store_of(root, "fall")
    with pytest.raises(KnowledgeError, match="reason"):
        knowledge.revoke_share(record["id"], reason=" ", actor="jutta")
    revoked = knowledge.revoke_share(record["uid"], reason="Zweck erfüllt", actor="kollegin")
    assert (revoked["status"], revoked["revoked_by"], revoked["revoked_reason"]) == ("revoked", "kollegin",
                                                                                      "Zweck erfüllt")
    [item] = received(root)
    assert item["status"] == "revoked" and item["claim"] is None and item["evidence"] == []
    assert "Kostendeckel" not in json.dumps(item, ensure_ascii=False).replace(PURPOSE, "")
    assert "Zweck erfüllt" not in json.dumps(item, ensure_ascii=False)  # the reason is the sharing workspace's note
    with pytest.raises(KnowledgeError, match="already revoked"):
        knowledge.revoke_share(record["id"], reason="noch einmal", actor="jutta")
    for statement in ("UPDATE shares SET revoked_at = NULL, revoked_by = NULL, revoked_reason = NULL",
                      "UPDATE shares SET target = '" + "0" * 32 + "'", "UPDATE shares SET claim = 2",
                      "UPDATE shares SET state = 1", "UPDATE shares SET created_by = 'x'", "DELETE FROM shares"):
        with pytest.raises(sqlite3.IntegrityError), sqlite3.connect(knowledge.path) as db:
            db.execute(statement)
    again = share(root, made["fall"]["claim"])  # shared anew: a new share
    assert again["uid"] != record["uid"] and [i["status"] for i in received(root)] == ["revoked", "active"]


@pytest.mark.parametrize("moment", ["while the content is read", "before the last reading"])
def test_a_revocation_during_a_read_leaves_nothing_of_the_claim_in_the_answer(root, made, monkeypatch, moment):
    """The order of reading and checking: content first, the share last. Whenever the revocation comes while an
    answer is put together, the answer holds no content of the claim."""
    record = share(root, made["fall"]["claim"])
    revoke = lambda: store_of(root, "fall").revoke_share(record["id"], reason="sofort", actor="jutta")  # noqa: E731
    done = []
    if moment == "while the content is read":
        real = KnowledgeStore.evidence_view

        def reading(self, *args, **kwargs):
            found = real(self, *args, **kwargs)  # the claim and its evidence were read
            if not done:
                done.append(True)
                revoke()
            return found
        monkeypatch.setattr(KnowledgeStore, "evidence_view", reading)
    else:
        real = shared._content

        def reading(*args, **kwargs):
            found = real(*args, **kwargs)  # one share was read and checked completely
            if not done:
                assert found["status"] == "active" and found["claim"]["text"]
                done.append(True)
                revoke()
            return found
        monkeypatch.setattr(shared, "_content", reading)
    [item] = received(root)
    assert done == [True] and item["status"] == "revoked" and item["claim"] is None and item["evidence"] == []
    assert "Kostendeckel" not in json.dumps(item, ensure_ascii=False).replace(PURPOSE, "")


def test_readers_and_a_revocation_at_the_same_time_never_give_content_after_the_revocation(root, made):
    record = share(root, made["fall"]["claim"])
    revoked, wrong, errors = threading.Event(), [], []

    def read():
        try:
            for _ in range(15):
                after = revoked.is_set()
                [item] = received(root)
                if after and item["status"] == "active":
                    wrong.append(item)
        except Exception as error:  # noqa: BLE001 - reported below
            errors.append(error)
    readers = [threading.Thread(target=read) for _ in range(4)]
    for reader in readers:
        reader.start()
    store_of(root, "fall").revoke_share(record["id"], reason="sofort", actor="jutta")
    revoked.set()
    for reader in readers:
        reader.join(60)
    assert errors == [] and wrong == [] and received(root)[0]["status"] == "revoked"


def test_a_changed_evidence_state_ends_the_share_until_the_claim_is_shared_again(root, made):
    record = share(root, made["fall"]["claim"])
    knowledge = store_of(root, "fall")
    claim = made["fall"]["claim"]
    knowledge.add_quote(claim, sha256=made["fall"]["statement"].sha256, quote="Standarddepot", actor="jutta",
                        direction="context")
    [item] = received(root)
    assert item["status"] == "changed" and item["claim"] is None and item["evidence"] == []
    assert knowledge.share_record(record["id"])["status"] == "changed"
    with pytest.raises(KnowledgeError, match="not usable"):  # the decision was for the old state
        knowledge.share([claim], LIBRARY, purpose=PURPOSE, actor="jutta")
    knowledge.assess(claim, decision="confirmed", note="erneut geprüft", actor="jutta",
                     state=knowledge.status(claim)["state"])
    again = share(root, claim)
    assert again["state_number"] > record["state_number"]
    assert [i["status"] for i in received(root)] == ["changed", "active"]


def test_a_new_decision_ends_the_use_without_changing_the_share(root, made):
    record = share(root, made["fall"]["claim"])
    knowledge = store_of(root, "fall")
    knowledge.assess(made["fall"]["claim"], decision="rejected", note="doch falsch", actor="kollegin",
                     state=knowledge.status(made["fall"]["claim"])["state"])
    [item] = received(root)
    assert item["status"] == "unavailable" and item["claim"] is None
    assert knowledge.share_record(record["id"])["status"] == "active"  # not revoked, and the same evidence state


# -- sources, blocks, deletion ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("change", ["block the original", "block in the library", "withdraw", "unreadable",
                                    "delete the original", "block the claim", "delete the claim"])
def test_what_happens_to_the_source_or_the_claim_ends_the_use_at_once(root, made, monkeypatch, change):
    record = share(root, made["fall"]["claim"])
    statement, knowledge = made["fall"]["statement"], store_of(root, "fall")
    assert received(root)[0]["status"] == "active"
    if change == "block the original":
        block(root, statement, "fall")
    elif change == "block in the library":  # the same bytes, blocked in the library itself
        same = indexed(root, connector_original(root, LIBRARY, name="papier-fall", title="Stellungnahme fall",
                                                text=statement and __import__("test_research").TEXTS["fall"]), LIBRARY)
        assert same.sha256 == statement.sha256
        block(root, same, LIBRARY)
    elif change == "withdraw":
        refuse(monkeypatch, statement.retrieval_id)
    elif change == "unreadable":
        real = OriginalStore.list
        monkeypatch.setattr(OriginalStore, "list", lambda self, **k: (_ for _ in ()).throw(
            StoreError("store_unavailable", "OperationalError")) if self.scope == context(root, "fall").scope
            else real(self, **k))
    elif change == "delete the original":
        delete_original(context(root, "fall"), EVERYTHING, statement.retrieval_id, actor="jutta")
    elif change == "block the claim":
        knowledge.block("claim", made["fall"]["claim"], reason="privacy", actor="jutta")
    else:
        knowledge.block("claim", made["fall"]["claim"], reason="privacy", actor="jutta", delete=True)
    [item] = received(root)
    # A block or deletion of the original in the sharing workspace also gives the claim a new evidence state
    # there: the share then reads "changed". Either way there is no content.
    expected = ("changed", "unavailable") if change in ("block the original", "delete the original") else (
        "unavailable",)
    assert item["status"] in expected and item["claim"] is None and item["evidence"] == []
    text = json.dumps(item, ensure_ascii=False).replace(PURPOSE, "")
    assert "Kostendeckel" not in text and "fordert" not in text
    if change == "delete the claim":  # what was written about the claim goes with it; the record stays
        assert rows(knowledge.path, "SELECT purpose, claim FROM shares") == [("[gelöscht]", made["fall"]["claim"])]
        assert received(root)[0]["purpose"] == "[gelöscht]"
    assert knowledge.share_record(record["id"])["uid"] == record["uid"]


# -- protection levels -----------------------------------------------------------------------------------------------

def test_a_stricter_level_goes_with_the_claim_only_by_explicit_decision(root, made):
    registry = WorkspaceRegistry(root)
    registry.set_protection("fall", "keine_externe_ki", actor="jutta")
    knowledge = store_of(root, "fall")
    with pytest.raises(KnowledgeError, match="less strict"):
        knowledge.share([made["fall"]["claim"]], LIBRARY, purpose=PURPOSE, actor="jutta")
    assert received(root) == []
    record = share(root, made["fall"]["claim"], carry=True)
    assert (record["source_protection"], record["carried"]) == ("keine_externe_ki", 1)
    assert received(root)[0]["protection"] == "keine_externe_ki"
    # the other way round nothing needs to be carried, and the stricter target level applies
    other = share(root, made["anderer"]["claim"], workspace="anderer", target="fall")
    assert other["carried"] == 0 and received(root, "fall")[0]["protection"] == "keine_externe_ki"


def test_the_strictest_level_now_applies_whatever_it_was_when_the_claim_was_shared(root, made):
    share(root, made["fall"]["claim"])
    assert received(root)[0]["protection"] == "standard"
    WorkspaceRegistry(root).set_protection("fall", "keine_externe_ki", actor="jutta")  # made stricter afterwards
    assert received(root)[0]["protection"] == "keine_externe_ki"


@pytest.mark.parametrize("which", ["fall", LIBRARY])
def test_without_a_protection_level_nothing_is_shared_or_shown(root, made, which):
    record = share(root, made["fall"]["claim"])
    manifest = context(root, which).directory / "workspace.json"
    data = json.loads(manifest.read_text())
    data.pop("protection")
    manifest.write_text(json.dumps(data))
    [item] = received(root)
    assert item["status"] == "unavailable" and item["claim"] is None and item["share"] == record["uid"]
    with pytest.raises(KnowledgeError, match="protection level"):
        store_of(root, "fall").share([made["private"]], LIBRARY, purpose=PURPOSE, actor="jutta")


# -- damaged, missing or unreadable share data -----------------------------------------------------------------------

@pytest.mark.parametrize("damage", ["database unreadable", "no shares table", "older schema", "workspace gone",
                                    "manifest unreadable", "symbolic link"])
def test_share_data_that_cannot_be_read_gives_nothing_and_names_nothing(root, made, damage, tmp_path):
    share(root, made["fall"]["claim"])
    share(root, made["anderer"]["claim"], workspace="anderer")
    directory = context(root, "fall").directory
    path = directory / "wissen.sqlite3"
    if damage == "database unreadable":
        path.write_bytes(b"kein SQLite " * 100)
    elif damage == "no shares table":
        with sqlite3.connect(path) as db:
            db.execute("DROP TRIGGER shares_kept")
            db.execute("DROP TABLE shares")
    elif damage == "older schema":
        with sqlite3.connect(path) as db:
            db.execute("PRAGMA user_version = 7")
    elif damage == "workspace gone":
        directory.rename(tmp_path / "weg")
    elif damage == "manifest unreadable":
        (directory / "workspace.json").write_text("{")
    else:
        moved = tmp_path / "wissen.sqlite3"
        path.rename(moved)
        path.symlink_to(moved)
    items = received(root)
    text = json.dumps(items, ensure_ascii=False)
    assert [i["source"] for i in items if i["status"] == "active"] == ["anderer"]
    assert "Aussage aus fall" not in text and "fordert einen" not in text
    if damage != "older schema":
        assert [i["source"] for i in items] == ["anderer"] and "fall" not in text.replace("Fall", "")
    else:  # the record can be read, the content is not given by a store that is behind its schema
        assert sorted((i["source"], i["status"]) for i in items) == [("anderer", "active"), ("fall", "unavailable")]


def test_a_share_row_written_past_the_rules_gives_no_content(root, made):
    """Rows put into the table by hand: for a claim that is not usable, for another evidence state, with a
    target that is no workspace. The read decides on what is true now, not on the row."""
    knowledge = store_of(root, "fall")
    ids = {w.label: w.workspace_id for w in WorkspaceRegistry(root).list()[0]}
    state_of = lambda claim: rows(knowledge.path, f"SELECT id FROM evidence_states WHERE claim = {claim} "  # noqa: E731
                                                  "ORDER BY number")
    insert = ("INSERT INTO shares (claim, state, target, purpose, source_protection, carried, created_at, created_by) "
              "VALUES (?, ?, ?, 'x', 'standard', 0, '2026-11-27T00:00:00+00:00', 'jutta')")
    with sqlite3.connect(knowledge.path) as db:
        db.execute(insert, (made["open"], state_of(made["open"])[-1][0], ids[LIBRARY]))            # not usable
        db.execute(insert, (made["fall"]["claim"], state_of(made["fall"]["claim"])[0][0], ids[LIBRARY]))  # old state
        for bad in ("kurz", "G" * 32, "../" + "a" * 29):
            with pytest.raises(sqlite3.IntegrityError):
                db.execute(insert, (made["private"], state_of(made["private"])[-1][0], bad))
        with pytest.raises(sqlite3.IntegrityError):
            db.execute(insert.replace("'standard'", "'offen'"), (made["private"], 1, ids[LIBRARY]))
    assert sorted(i["status"] for i in received(root)) == ["changed", "unavailable"]
    assert all(i["claim"] is None for i in received(root))


# -- schema, migration, uids -----------------------------------------------------------------------------------------

def test_a_database_of_the_previous_version_gains_the_shares_table_and_keeps_everything(root, made):
    knowledge = store_of(root, "fall")
    with sqlite3.connect(knowledge.path) as db:
        for name in ("shares_kept", "shares_fixed", "shares_uid_checked", "shares_never_replaced",
                     "shares_uid_given", "shares_uid_kept"):
            db.execute(f"DROP TRIGGER {name}")
        db.execute("DROP TABLE shares")
        db.execute("PRAGMA user_version = 7")
    from open_intelligence.knowledge.store import table_digests
    before = table_digests(knowledge.path)
    for _ in range(2):  # the migration, and again: nothing changes the second time
        report = store_of(root, "fall").migrate()
        assert report["problems"] == [] and report["to"] == SCHEMA_VERSION
        after = table_digests(knowledge.path, {t: v["columns"] for t, v in before["tables"].items()})
        for name, old in before["tables"].items():
            assert (old["rows"], old["content"], old["uids"]) == tuple(after["tables"][name][k] for k in (
                "rows", "content", "uids")), name
    assert rows(knowledge.path, "SELECT count(*) FROM shares") == [(0,)]
    assert share(root, made["fall"]["claim"])["status"] == "active" and received(root)[0]["status"] == "active"


def test_the_uid_of_a_share_and_what_it_names_are_stable_across_reopening_and_migration(root, made):
    record = share(root, made["fall"]["claim"])
    [first] = received(root)
    knowledge = store_of(root, "fall")
    for _ in range(2):
        assert KnowledgeStore(context(root, "fall"), EVERYTHING).migrate()["problems"] == []
    again = KnowledgeStore(context(root, "fall"), EVERYTHING).share_record(record["uid"])
    assert {k: again[k] for k in ("uid", "id", "claim_uid", "state_uid", "target")} == {
        k: record[k] for k in ("uid", "id", "claim_uid", "state_uid", "target")}
    assert received(root) == [first]
    assert (first["share"], first["claim"]["uid"], first["claim"]["state_uid"]) == (
        record["uid"], record["claim_uid"], record["state_uid"])
    for statement in ("UPDATE shares SET uid = 'anders'", "UPDATE shares SET uid = NULL",
                      f"INSERT OR REPLACE INTO shares (id, claim, state, target, purpose, source_protection, carried, "
                      f"created_at, created_by) VALUES ({record['id']}, 1, 1, '{record['target']}', 'x', 'standard', 0, "
                      "'x', 'x')"):
        with pytest.raises(sqlite3.IntegrityError), sqlite3.connect(knowledge.path) as db:
            db.execute(statement)
    assert knowledge.migrate()["problems"] == []


def test_a_new_database_is_created_at_the_current_version_with_the_shares_table(root):
    knowledge = store_of(root, "anderer")
    knowledge.entries()
    assert rows(knowledge.path, "PRAGMA user_version") == [(SCHEMA_VERSION,)]
    columns = {row[1] for row in rows(knowledge.path, "PRAGMA table_info(shares)")}
    assert {"uid", "claim", "state", "target", "purpose", "source_protection", "carried", "created_at", "created_by",
            "revoked_at", "revoked_by", "revoked_reason"} <= columns


# -- command line and Redaktion: the same rules ----------------------------------------------------------------------

def cli(root, *arguments, workspace="fall", actor="jutta"):
    return knowledge_cli.main([*arguments, "--actor", actor, "--store", str(root), "--workspace", workspace])


def test_the_command_line_shares_lists_revokes_and_shows_what_was_received(root, made, capsys):
    claim = str(made["fall"]["claim"])
    assert cli(root, "share", "add", str(made["open"]), "--to", LIBRARY, "--purpose", PURPOSE) == 2
    assert cli(root, "share", "add", claim, "--to", "gibt-es-nicht", "--purpose", PURPOSE) == 2
    assert cli(root, "share", "add", claim, "--to", LIBRARY, "--purpose", " ") == 2
    assert cli(root, "shared", workspace=LIBRARY) == 1
    capsys.readouterr()
    assert cli(root, "share", "add", claim, str(made["private"]), "--to", LIBRARY, "--purpose", PURPOSE) == 0
    assert "Nichts wurde kopiert" in capsys.readouterr().out
    assert cli(root, "share", "list", "--json") == 0
    listed = json.loads(capsys.readouterr().out)
    assert [r["status"] for r in listed] == ["active", "active"]
    assert cli(root, "shared", workspace=LIBRARY) == 0
    out = capsys.readouterr().out
    assert "aus fall (gültig)" in out and "Aussage aus fall" in out and "Beleg: " in out and SECRET not in out
    assert cli(root, "shared", workspace="anderer") == 1  # nothing was shared with that workspace
    assert "Aussage aus fall" not in capsys.readouterr().out
    assert cli(root, "share", "revoke", listed[0]["uid"], "--reason", "erledigt") == 0
    assert cli(root, "share", "revoke", str(listed[0]["id"]), "--reason", "erledigt") == 2
    capsys.readouterr()
    assert cli(root, "shared", workspace=LIBRARY, actor="kollegin") == 0
    out = capsys.readouterr().out
    assert "aus fall (widerrufen)" in out and out.count("Aussage aus fall") == 0
    assert "Nicht geteilte Aussage" in out  # the second share is still active


def test_the_redaktion_shares_a_claim_and_the_library_shows_it_until_it_is_revoked(root, made):
    c = client(root)
    claim = made["fall"]["claim"]
    page = c.get(f"/aussage/{claim}").text
    form = page.split("Mit einem anderen Arbeitsbereich teilen")[1].split("</form>")[0]
    assert "<option" not in form and "<select" not in form and f">{LIBRARY}<" not in page  # no list of workspaces
    for fields in ({"zweck": PURPOSE}, {"zielbereich": LIBRARY, "zweck": " "},
                   {"zielbereich": "gibt-es-nicht", "zweck": PURPOSE}, {"zielbereich": "fall", "zweck": PURPOSE}):
        assert post(c, f"/aussage/{claim}/teilen", page, **fields).status_code == 400
    assert post(c, f"/aussage/{made['open']}/teilen", page, zielbereich=LIBRARY, zweck=PURPOSE).status_code == 400
    assert rows(store_of(root, "fall").path, "SELECT count(*) FROM shares") == [(0,)]
    assert post(c, f"/aussage/{claim}/teilen", page, zielbereich=LIBRARY,
                zweck="Vergleich <b>fett</b>").status_code == 303
    page = c.get(f"/aussage/{claim}").text
    assert f"an <strong>{LIBRARY}</strong>" in page and "<b>fett</b>" not in page and "gültig" in shown(page)
    library = client(root, LIBRARY)
    seen = library.get("/geteilt").text
    text = shown(seen)
    assert "aus fall" in text and "Aussage aus fall: Position zum Kostendeckel." in text and "gültig" in text
    assert QUOTES["fall"] in text and "<b>fett</b>" not in seen and SECRET not in seen
    assert "Nicht geteilte Aussage" not in seen and "/aussage/" not in seen  # no address into the other workspace
    assert 'href="/geteilt"' in library.get("/").text  # in the navigation
    # a third workspace sees nothing; the sharing workspace itself received nothing
    assert "Mit diesem Arbeitsbereich ist nichts geteilt" in shown(client(root, "anderer").get("/geteilt").text)
    assert "Aussage aus fall" not in c.get("/geteilt").text
    [record] = store_of(root, "fall").shares(claim)
    assert post(c, f"/teilung/{record['id']}/widerrufen", page, grund=" ").status_code == 400
    assert post(c, f"/teilung/{record['id']}/widerrufen", page, grund="erledigt").status_code == 303
    seen = library.get("/geteilt").text
    assert "Teilung widerrufen" in shown(seen) and "Aussage aus fall" not in seen and QUOTES["fall"] not in seen
    assert "widerrufen" in shown(c.get(f"/aussage/{claim}").text)


def test_a_share_is_revoked_only_in_the_workspace_that_gave_it(root, made):
    record = share(root, made["fall"]["claim"])
    library = client(root, LIBRARY)
    token = library.get("/themen").text
    assert post(library, f"/teilung/{record['id']}/widerrufen", token, grund="x").status_code == 400
    other = client(root, "anderer")
    assert post(other, f"/teilung/{record['id']}/widerrufen", other.get("/themen").text, grund="x").status_code == 400
    assert store_of(root, "fall").share_record(record["id"])["status"] == "active"
    with pytest.raises(KnowledgeError):
        store_of(root, LIBRARY).revoke_share(record["uid"], reason="x", actor="jutta")


def test_the_forms_need_the_session_and_its_token_and_the_stricter_level_its_checkbox(root, made):
    claim = made["fall"]["claim"]
    assert client(root, login=False).get("/geteilt").status_code in (303, 401, 403)
    c = client(root)
    assert c.post(f"/aussage/{claim}/teilen", data={"zielbereich": LIBRARY, "zweck": PURPOSE,
                                                     "csrf": "falsch"}).status_code in (400, 403)
    WorkspaceRegistry(root).set_protection("fall", "keine_externe_ki", actor="jutta")
    page = c.get(f"/aussage/{claim}").text
    assert post(c, f"/aussage/{claim}/teilen", page, zielbereich=LIBRARY, zweck=PURPOSE).status_code == 400
    assert post(c, f"/aussage/{claim}/teilen", page, zielbereich=LIBRARY, zweck=PURPOSE,
                schutz_mitgeben="ja").status_code == 303
    assert "keine externe KI" in shown(client(root, LIBRARY).get("/geteilt").text)


def test_the_overview_no_longer_announces_what_exists(root, made):
    text = shown(client(root).get("/").text)
    assert "fallübergreifende Suche in bestätigten Erkenntnissen" not in text
    assert "allgemeiner Dokumentenimport" not in text and "Sammlungen" in text


def test_the_step_to_version_8_can_run_again_over_a_database_that_has_the_table(root, made):
    """Repeatable: the version number set back (as after a restored older number) with the table and a share in
    place. The step creates only what is missing; the share and every other row stay."""
    from open_intelligence.knowledge.store import table_digests
    record = share(root, made["fall"]["claim"])
    knowledge = store_of(root, "fall")
    for version in (7, 5):
        before = table_digests(knowledge.path)
        with sqlite3.connect(knowledge.path) as db:
            if version == 5:  # the columns the steps 5 -> 7 add
                db.execute("ALTER TABLE claims DROP COLUMN rendering")
                db.execute("ALTER TABLE claims DROP COLUMN attribution")
                db.execute("ALTER TABLE text_releases DROP COLUMN note")
                before = table_digests(knowledge.path)
            db.execute(f"PRAGMA user_version = {version}")
        report = store_of(root, "fall").migrate()
        assert (report["from"], report["to"], report["problems"]) == (version, SCHEMA_VERSION, [])
        after = table_digests(knowledge.path, {t: v["columns"] for t, v in before["tables"].items()})
        assert after["tables"]["shares"]["rows"] == 1
        for name, old in before["tables"].items():
            assert (old["rows"], old["content"], old["uids"]) == tuple(
                after["tables"][name][k] for k in ("rows", "content", "uids")), (version, name)
    assert store_of(root, "fall").share_record(record["uid"])["status"] in ("active", "unavailable", "changed")
    with pytest.raises(sqlite3.IntegrityError), sqlite3.connect(knowledge.path) as db:  # the triggers are there
        db.execute("DELETE FROM shares")


def test_a_block_set_in_the_library_while_it_reads_leaves_no_content(root, made, monkeypatch):
    share(root, made["fall"]["claim"])
    same = indexed(root, connector_original(root, LIBRARY, name="papier-fall", title="Stellungnahme fall",
                                            text=__import__("test_research").TEXTS["fall"]), LIBRARY)
    real, done = shared._content, []

    def reading(*args, **kwargs):
        found = real(*args, **kwargs)
        if not done:
            assert found["status"] == "active"
            done.append(True)
            block(root, same, LIBRARY)  # after the share was read and checked completely
        return found
    monkeypatch.setattr(shared, "_content", reading)
    [item] = received(root)
    assert done == [True] and item["status"] == "unavailable" and item["claim"] is None
    assert "_sources" not in item and "Kostendeckel" not in json.dumps(item, ensure_ascii=False).replace(PURPOSE, "")


def test_the_view_gives_no_internal_fields(root, made):
    share(root, made["fall"]["claim"])
    [item] = received(root)
    assert set(item) == {"share", "status", "source", "source_id", "purpose", "shared_by", "shared_at", "revoked_at",
                         "revoked_by", "claim", "evidence", "protection"}
    assert set(item["claim"]) == {"uid", "state_uid", "text", "kind", "rendering", "checks"}


# -- review of 196481f -----------------------------------------------------------------------------------------------
# 1. the sharing workspace is asked again at the end: nothing protected there meanwhile stays in the answer

def after_the_content_was_read(monkeypatch, act):
    """Run ``act`` once, right after one share was read and checked completely (its content is in hand)."""
    real, done = shared._content, []

    def reading(*args, **kwargs):
        found = real(*args, **kwargs)
        if not done:
            assert found["status"] == "active" and found["claim"]["text"]
            done.append(True)
            act()
        return found
    monkeypatch.setattr(shared, "_content", reading)
    return done


SOURCE_CHANGES = {
    "block of the original": lambda root, made: block(root, made["fall"]["statement"], "fall"),
    "block of the claim": lambda root, made: store_of(root, "fall").block(
        "claim", made["fall"]["claim"], reason="privacy", actor="jutta"),
    "deletion of the claim": lambda root, made: store_of(root, "fall").block(
        "claim", made["fall"]["claim"], reason="privacy", actor="jutta", delete=True),
    "block of the evidence": lambda root, made: store_of(root, "fall").block(
        "evidence", store_of(root, "fall").evidence(made["fall"]["claim"])[0]["id"], reason="privacy", actor="jutta"),
    "rejecting decision": lambda root, made: store_of(root, "fall").assess(
        made["fall"]["claim"], decision="rejected", note="doch falsch", actor="kollegin",
        state=store_of(root, "fall").status(made["fall"]["claim"])["state"]),
    "successor": lambda root, made: store_of(root, "fall").add_claim(
        "Korrigierte Fassung.", kind="einordnung", rendering="interpretation", actor="jutta",
        supersedes=made["fall"]["claim"]),
    "deletion of the original": lambda root, made: delete_original(
        context(root, "fall"), EVERYTHING, made["fall"]["statement"].retrieval_id, actor="jutta"),
    "revocation": lambda root, made: store_of(root, "fall").revoke_share(1, reason="sofort", actor="jutta"),
}


@pytest.mark.parametrize("change", list(SOURCE_CHANGES))
def test_what_the_sharing_workspace_protects_while_an_answer_is_put_together_is_not_in_the_answer(
        root, made, monkeypatch, change):
    share(root, made["fall"]["claim"])
    done = after_the_content_was_read(monkeypatch, lambda: SOURCE_CHANGES[change](root, made))
    [item] = received(root)
    assert done == [True] and item["status"] != "active", item
    assert item["claim"] is None and item["evidence"] == [] and item["protection"] is None
    text = json.dumps(item, ensure_ascii=False).replace(PURPOSE, "")
    assert "Kostendeckel" not in text and "fordert" not in text


@pytest.mark.parametrize("address", ["/geteilt"])
def test_the_page_and_the_command_show_nothing_that_was_protected_while_they_were_put_together(
        root, made, monkeypatch, capsys, address):
    share(root, made["fall"]["claim"])
    library = client(root, LIBRARY)
    assert QUOTES["fall"] in shown(library.get(address).text)
    done = after_the_content_was_read(monkeypatch, lambda: block(root, made["fall"]["statement"], "fall"))
    page = library.get(address).text
    assert done == [True] and "Aussage aus fall" not in page and QUOTES["fall"] not in page
    assert cli(root, "shared", workspace=LIBRARY) == 0
    out = capsys.readouterr().out
    assert "Aussage aus fall" not in out and QUOTES["fall"] not in out


def test_a_public_block_set_meanwhile_is_seen_by_the_last_check_too(root, made, monkeypatch):
    """The claim's source lies in the public area as well; the public area blocks it while the answer is put
    together. The sharing workspace reads the public area's blocks, so its last check sees it."""
    from test_knowledge import put
    record = share(root, made["fall"]["claim"])
    import test_research
    public = indexed(root, connector_original(root, "anderer", name="papier-fall", title="x",
                                              text=test_research.TEXTS["fall"]), "anderer")
    assert public.sha256 == made["fall"]["statement"].sha256 and put and record
    done = after_the_content_was_read(monkeypatch, lambda: KnowledgeStore(context(root, None), EVERYTHING).block(
        "text_version", _public_version(root, made), reason="source_withdrawn", actor="jutta"))
    [item] = received(root)
    assert done == [True] and item["status"] != "active" and item["claim"] is None


def _public_version(root, made):
    """A text version of the same bytes in the public area's knowledge database (to block there)."""
    from test_knowledge import put
    import test_research
    stored = put(root, test_research.TEXTS["fall"], "papier-fall.txt", None)
    assert stored.sha256 == made["fall"]["statement"].sha256
    return KnowledgeStore(context(root, None), EVERYTHING).prepare_text(stored.sha256, actor="jutta")["id"]


# 2. nothing is read after the last check of a share

def test_the_last_thing_shared_content_reads_is_the_share_itself(root, made, monkeypatch):
    record = share(root, made["fall"]["claim"])
    ids = {w.label: w.workspace_id for w in WorkspaceRegistry(root).list()[0]}
    reader = KnowledgeStore(context(root, "fall"), EVERYTHING, read_only=True)
    events = []
    real_db, real_state = KnowledgeStore._db, KnowledgeStore._share_state

    def logged_db(self):
        events.append("connection")
        return real_db(self)

    def logged_state(self, db, row):
        events.append("share checked")
        return real_state(self, db, row)
    monkeypatch.setattr(KnowledgeStore, "_db", logged_db)
    monkeypatch.setattr(KnowledgeStore, "_share_state", logged_state)
    found = reader.shared_content(record["uid"], target=ids[LIBRARY])
    assert found["status"] == "active" and found["claim"]["state_uid"] == record["state_uid"]
    assert events.count("share checked") == 2
    assert events[-2:] == ["connection", "share checked"], events[-6:]  # no connection after the last check


# 3. sharing checks usability under the write lock

@pytest.mark.parametrize("change", ["rejecting decision", "successor", "block of the claim"])
def test_a_claim_that_stops_being_usable_while_it_is_shared_is_not_shared(root, made, monkeypatch, change):
    """Between the first check and the write: a rejecting decision or a successor does not change the evidence
    state, so only a full check under the write lock sees it."""
    knowledge = store_of(root, "fall")
    claim = made["fall"]["claim"]
    state = knowledge.status(claim)["state"]
    real, done = KnowledgeStore.usable_claims, []

    def checked_first(self, ids=None):
        found = real(self, ids)
        if not done and ids == [claim]:
            done.append(True)
            SOURCE_CHANGES[change](root, made)
        return found
    monkeypatch.setattr(KnowledgeStore, "usable_claims", checked_first)
    with pytest.raises(KnowledgeError, match="not usable|blocked|protected"):
        knowledge.share([claim], LIBRARY, purpose=PURPOSE, actor="jutta")
    monkeypatch.setattr(KnowledgeStore, "usable_claims", real)
    assert done == [True] and rows(knowledge.path, "SELECT count(*) FROM shares") == [(0,)]
    if change != "block of the claim":
        assert store_of(root, "fall").status(claim)["state"] == state  # the evidence state did not change
    assert received(root) == []


def test_a_source_whose_permission_ends_while_its_claim_is_shared_is_not_shared(root, made, monkeypatch):
    knowledge = store_of(root, "fall")
    claim = made["fall"]["claim"]
    real, done = KnowledgeStore.usable_claims, []

    def checked_first(self, ids=None):
        found = real(self, ids)
        if not done and ids == [claim]:
            done.append(True)
            refuse(monkeypatch, made["fall"]["statement"].retrieval_id)
        return found
    monkeypatch.setattr(KnowledgeStore, "usable_claims", checked_first)
    with pytest.raises(KnowledgeError, match="not usable"):
        knowledge.share([claim], LIBRARY, purpose=PURPOSE, actor="jutta")
    assert done == [True] and rows(knowledge.path, "SELECT count(*) FROM shares") == [(0,)]


# 4. the share records read last are the ones that were authorized

def tamper(root, statement):
    """Change a stored share past the rules (the triggers that forbid it are removed first)."""
    path = store_of(root, "fall").path
    with sqlite3.connect(path) as db:
        for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'trigger' AND tbl_name = 'shares'"
                                  ).fetchall():
            db.execute(f"DROP TRIGGER {name}")
        db.execute(statement)


@pytest.mark.parametrize("statement, shown_purpose", [
    ("UPDATE shares SET state = (SELECT min(id) FROM evidence_states WHERE claim = shares.claim)", PURPOSE),
    ("UPDATE shares SET claim = (SELECT max(id) FROM claims)", PURPOSE),
    ("UPDATE shares SET source_protection = 'keine_externe_ki', carried = 1", PURPOSE),
    ("UPDATE shares SET created_by = 'jemand anderes'", PURPOSE),
    ("UPDATE shares SET created_at = '2020-01-01T00:00:00+00:00'", PURPOSE),
    ("UPDATE shares SET purpose = 'ein anderer Zweck'", "ein anderer Zweck"),
])
def test_a_share_record_that_differs_at_the_last_reading_gives_no_content(root, made, monkeypatch, statement,
                                                                           shown_purpose):
    """What was authorized is one record. If the record read last is not that record in everything the
    authorization rests on, there is no content; what is shown of the share is what the last reading says."""
    share(root, made["fall"]["claim"])
    done = after_the_content_was_read(monkeypatch, lambda: tamper(root, statement))
    [item] = received(root)
    assert done == [True] and item["purpose"] == shown_purpose
    if shown_purpose == PURPOSE:
        assert item["status"] != "active" and item["claim"] is None and item["evidence"] == []
    else:  # the purpose is no part of the authorization; it is shown as it reads now
        assert item["status"] == "active"


@pytest.mark.parametrize("statement", [
    "UPDATE shares SET uid = 'keine-uid'", "UPDATE shares SET uid = NULL", "UPDATE shares SET created_by = NULL",
    "UPDATE shares SET created_at = NULL", "UPDATE shares SET claim = 'eins'", "UPDATE shares SET state = NULL",
    "UPDATE shares SET source_protection = 'offen'", "UPDATE shares SET carried = 7", "UPDATE shares SET purpose = NULL",
    "UPDATE shares SET revoked_at = 'irgendwann'", "UPDATE shares SET revoked_by = 'jutta'",
    "UPDATE shares SET created_at = 'gestern'",
])
def test_an_incomplete_or_malformed_share_record_is_no_share(root, made, statement):
    share(root, made["fall"]["claim"])
    assert received(root)[0]["status"] == "active"
    path = store_of(root, "fall").path
    with sqlite3.connect(path) as db:  # a table without the constraints, holding the same row
        without_erasure_schema(db)     # K2: the erasure records' triggers name this table too
        for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'trigger' AND tbl_name = 'shares'"
                                  ).fetchall():
            db.execute(f"DROP TRIGGER {name}")
        db.execute("CREATE TABLE loose AS SELECT * FROM shares")
        db.execute("DROP TABLE shares")
        db.execute("ALTER TABLE loose RENAME TO shares")
        db.execute(statement)
    items = received(root)
    assert all(i["claim"] is None for i in items) and "Aussage aus fall" not in json.dumps(items, ensure_ascii=False)
    assert items == [] or items[0]["status"] != "active"


def without_erasure_schema(db) -> None:
    """The database as it was before schema version 14 (K2): no erasure records and none of their triggers. A test
    that builds an older database from a current one (or a table without its constraints) takes them out first,
    since they name the tables it drops or changes; the migration makes them again."""
    from open_intelligence.knowledge import erasure
    for name in erasure.triggers(db):
        db.execute(f"DROP TRIGGER IF EXISTS {name}")
    db.execute("DROP TABLE IF EXISTS erasures")
    db.execute("DROP TABLE IF EXISTS erasure_guard")


# -- review of 974dd7e: what is read after the second check of the sharing workspace --------------------------------

def during_the_second_check(monkeypatch, act):
    """Run ``act`` once, right after the sharing workspace was asked the **second** time for a share (the
    confirming read of ``_settled``): the last content check is over, only the final readings follow."""
    real, calls = shared._content, []

    def reading(*args, **kwargs):
        found = real(*args, **kwargs)
        calls.append(found["status"])
        if len(calls) == 2:
            assert calls == ["active", "active"]
            act()
        return found
    monkeypatch.setattr(shared, "_content", reading)
    return calls


def test_a_block_set_in_the_target_during_the_second_check_leaves_no_content(root, made, monkeypatch):
    share(root, made["fall"]["claim"])
    same = indexed(root, connector_original(root, LIBRARY, name="papier-fall", title="Stellungnahme fall",
                                            text=__import__("test_research").TEXTS["fall"]), LIBRARY)
    calls = during_the_second_check(monkeypatch, lambda: block(root, same, LIBRARY))
    [item] = received(root)
    assert len(calls) == 2 and item["status"] == "unavailable"
    assert item["claim"] is None and item["evidence"] == [] and item["protection"] is None
    assert "Kostendeckel" not in json.dumps(item, ensure_ascii=False).replace(PURPOSE, "")
    page = client(root, LIBRARY).get("/geteilt").text
    assert "Aussage aus fall" not in page and QUOTES["fall"] not in page


@pytest.mark.parametrize("which", ["fall", LIBRARY])
def test_a_protection_level_made_stricter_during_the_second_check_goes_with_the_claim(root, made, monkeypatch, which):
    share(root, made["fall"]["claim"])
    calls = during_the_second_check(
        monkeypatch, lambda: WorkspaceRegistry(root).set_protection(which, "keine_externe_ki", actor="jutta"))
    [item] = received(root)
    assert len(calls) == 2 and item["status"] == "active"
    assert item["protection"] == "keine_externe_ki"  # not the level read a moment earlier


@pytest.mark.parametrize("which", ["fall", LIBRARY])
def test_a_protection_level_lost_during_the_second_check_leaves_no_content(root, made, monkeypatch, which):
    share(root, made["fall"]["claim"])

    def lose():
        manifest = context(root, which).directory / "workspace.json"
        data = json.loads(manifest.read_text())
        data.pop("protection")
        manifest.write_text(json.dumps(data))
    calls = during_the_second_check(monkeypatch, lose)
    [item] = received(root)
    assert len(calls) == 2 and item["status"] == "unavailable" and item["claim"] is None and item["evidence"] == []


def test_the_final_readings_read_no_content_again(root, made, monkeypatch):
    """No third reading of content: per active share the sharing workspace is asked twice, never more."""
    share(root, made["fall"]["claim"])
    share(root, made["anderer"]["claim"], workspace="anderer")
    real, calls = KnowledgeStore.shared_content, []
    monkeypatch.setattr(KnowledgeStore, "shared_content",
                        lambda self, uid, **k: calls.append(uid) or real(self, uid, **k))
    assert [i["status"] for i in received(root)] == ["active", "active"]
    assert sorted(calls.count(uid) for uid in set(calls)) == [2, 2]


# sharing: the protection levels immediately before the share is stored

def test_a_level_made_stricter_while_a_claim_is_shared_needs_the_explicit_decision(root, made, monkeypatch):
    """Both levels were ``standard`` at the first check. While the claim is checked, this workspace is made
    stricter than the target: without the explicit decision nothing is shared, with it the share records the
    level as it is when it is stored."""
    knowledge = store_of(root, "fall")
    claim = made["fall"]["claim"]
    real, done = KnowledgeStore.usable_claims, []

    def checked_first(self, ids=None):
        found = real(self, ids)
        if not done and ids == [claim]:
            done.append(True)
            WorkspaceRegistry(root).set_protection("fall", "keine_externe_ki", actor="kollegin")
        return found
    monkeypatch.setattr(KnowledgeStore, "usable_claims", checked_first)
    with pytest.raises(KnowledgeError, match="less strict"):
        knowledge.share([claim], LIBRARY, purpose=PURPOSE, actor="jutta")
    assert done == [True] and rows(knowledge.path, "SELECT count(*) FROM shares") == [(0,)]
    record = share(root, claim, carry=True)
    assert (record["source_protection"], record["carried"]) == ("keine_externe_ki", 1)


def test_a_level_lost_while_a_claim_is_shared_stops_the_share(root, made, monkeypatch):
    knowledge = store_of(root, "fall")
    claim = made["fall"]["claim"]
    real, done = KnowledgeStore.usable_claims, []

    def checked_first(self, ids=None):
        found = real(self, ids)
        if not done and ids == [claim]:
            done.append(True)
            manifest = context(root, LIBRARY).directory / "workspace.json"
            data = json.loads(manifest.read_text())
            data.pop("protection")
            manifest.write_text(json.dumps(data))
        return found
    monkeypatch.setattr(KnowledgeStore, "usable_claims", checked_first)
    with pytest.raises(KnowledgeError, match="protection level"):
        knowledge.share([claim], LIBRARY, purpose=PURPOSE, actor="jutta")
    assert done == [True] and rows(knowledge.path, "SELECT count(*) FROM shares") == [(0,)]


def test_a_level_cannot_be_changed_between_the_last_check_and_the_stored_share(root, made, monkeypatch):
    """The share is stored while both workspaces' manifests are locked against a change of the level: a change
    waits until the share is stored (and then applies to every read), it never falls in between."""
    knowledge = store_of(root, "fall")
    claim = made["fall"]["claim"]
    real, seen = KnowledgeStore._status_now, {}

    real_store = KnowledgeStore._store_shares
    monkeypatch.setattr(KnowledgeStore, "_store_shares",
                        lambda self, *a: seen.update(storing=True) or real_store(self, *a))

    def under_the_lock(self, claim_id):  # here: inside the write transaction of ``share``, both manifests locked
        if seen.get("storing") and "thread" not in seen:
            thread = threading.Thread(target=lambda: WorkspaceRegistry(root).set_protection(
                "fall", "keine_externe_ki", actor="kollegin"))
            thread.start()
            thread.join(1.0)
            seen["thread"], seen["waited"] = thread, thread.is_alive()
        return real(self, claim_id)
    monkeypatch.setattr(KnowledgeStore, "_status_now", under_the_lock)
    record = knowledge.share([claim], LIBRARY, purpose=PURPOSE, actor="jutta")[0]
    seen["thread"].join(20)
    assert seen["waited"] and not seen["thread"].is_alive()
    assert record["source_protection"] == "standard" and record["carried"] == 0  # stored under the level it saw
    assert context(root, "fall").protection == "keine_externe_ki"                 # the change came right after
    assert received(root)[0]["protection"] == "keine_externe_ki"                  # and every read applies it
