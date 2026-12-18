"""The way back from a corrected version (#207, owner decision 5, accepted 17.12.2026, details of 18.12.2026).

A corrected version (a claim with ``supersedes``) still replaces the old claim at once, with a warning first. The
one way back is a person's explicitly recorded decision (``KnowledgeStore.end_supersession``: who, when, a reason
of a fixed list, never free text), kept in the table ``supersession_ends`` of schema 18: append-only, one row per
pair. Rejecting, blocking or deleting the successor never ends a replacement. Ending one gives the old claim a new
evidence state, so its earlier review decisions and the approvals of articles citing it do not come back by
themselves; the successor keeps everything it has. The command line and the Redaktion are thin adapters over the
store. Messages name identifiers only, never wording."""

from __future__ import annotations

import re
import sqlite3

import pytest

from open_intelligence.cli_common import context
from open_intelligence.data.claim_index import ClaimIndex
from open_intelligence.knowledge import cli as knowledge_cli
from open_intelligence.knowledge import labels
from open_intelligence.knowledge import store as knowledge_store
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.store import (SUPERSESSION_END_REASONS, KnowledgeError, KnowledgeStore,
                                               table_digests)
from open_intelligence.redaktion.messages import german

from test_articles import approve, body, review_all_ok
from test_knowledge import AUTHORITY, QUOTE, STATEMENT, _v4_database, no_network, put  # noqa: F401 (fixture)
from test_redaktion import client, data, post, root  # noqa: F401 (fixtures)

REASON = "korrektur_irrtuemlich"
WORDING = "Der Verband fordert einen Kostendeckel von einem Prozentpunkt."


def _store(root):
    return KnowledgeStore(context(root, "fall"), AUTHORITY)


def _usable(knowledge, root, text=WORDING):
    original = put(root, STATEMENT, f"s-{abs(hash(text))}.txt")
    claim = knowledge.add_claim(text, kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    knowledge.add_quote(claim, sha256=original.sha256, quote=QUOTE, actor="jutta")
    knowledge.assess(claim, decision="confirmed", note="belegt", actor="jutta", state=2)
    assert knowledge.status(claim)["usable"]
    return claim


def _corrected(knowledge, claim, text="Versehentlich als Korrektur angelegt."):
    return knowledge.add_claim(text, kind="quellenaussage", rendering="sinngemaess", actor="jutta", supersedes=claim)


def _rows(knowledge, sql="SELECT claim, successor, reason, actor FROM supersession_ends ORDER BY id"):
    with sqlite3.connect(knowledge.path) as db:
        return db.execute(sql).fetchall()


def _cli(root, *argv):
    return knowledge_cli.main([*argv, "--store", str(root), "--workspace", "fall", "--actor", "jutta"])


# -- the schema step 18 -------------------------------------------------------------------------------------------

def test_a_store_made_now_is_at_18_with_the_table_its_index_and_triggers(root):
    knowledge = _store(root)
    knowledge.add_claim("Eine Aussage.", kind="hypothese", rendering="sinngemaess", actor="jutta")
    assert knowledge_store.SCHEMA_VERSION == 18
    with sqlite3.connect(knowledge.path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 18
        names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE tbl_name = 'supersession_ends'")}
    assert {"supersession_ends", "supersession_ends_uid", "sqlite_autoindex_supersession_ends_1",
            "supersession_ends_of_a_correction", "supersession_ends_fixed", "supersession_ends_kept",
            "supersession_ends_never_replaced", "supersession_ends_uid_given"} <= names


def _old_store(root, version, monkeypatch):
    """A knowledge database written by the product code held at ``version`` (as the tests of the earlier steps hold
    it), with a usable claim, a corrected version of it and an unrelated claim."""
    with monkeypatch.context() as held:
        held.setattr(knowledge_store, "SCHEMA_VERSION", version)
        if version < 16:
            held.setattr(knowledge_store, "DIAGNOSTIC_COLUMNS", ())
        knowledge = _store(root)
        claim = _usable(knowledge, root)
        successor = _corrected(knowledge, claim)
        knowledge.add_claim("Eine andere Aussage.", kind="hypothese", rendering="sinngemaess", actor="jutta")
        with sqlite3.connect(knowledge.path) as db:
            assert db.execute("PRAGMA user_version").fetchone()[0] == version
            assert db.execute("SELECT 1 FROM sqlite_master WHERE name = 'supersession_ends'").fetchone() is None
    return claim, successor


@pytest.mark.parametrize("version", [10, 11, 12, 13, 14, 15, 16, 17])
def test_the_step_to_18_migrates_a_database_of_each_accepted_earlier_version(root, monkeypatch, version):
    claim, successor = _old_store(root, version, monkeypatch)
    knowledge = _store(root)
    before = table_digests(knowledge.path)
    report = knowledge.migrate()
    assert (report["from"], report["to"], report["problems"]) == (version, 18, [])
    after = table_digests(knowledge.path, {t: v["columns"] for t, v in before["tables"].items()})
    for name, old in before["tables"].items():
        assert (old["rows"], old["content"], old["uids"]) == tuple(
            after["tables"][name][k] for k in ("rows", "content", "uids")), name
    assert after["tables"]["supersession_ends"]["rows"] == 0
    # the replacement made before the step stands, and can be ended now
    assert knowledge.status(claim)["superseded_by"] == [successor]
    knowledge.end_supersession(claim, successor, reason=REASON, actor="jutta")
    assert knowledge.status(claim)["superseded_by"] == []
    again = _store(root).migrate()
    assert (again["from"], again["to"], again["problems"]) == (18, 18, [])


@pytest.mark.parametrize("version", [1, 2, 3, 4, 5, 6, 7, 8, 9])
def test_the_step_to_18_migrates_a_database_of_each_earlier_version_made_by_its_steps(root, monkeypatch, version):
    """Versions before 10: the database made by the product's own steps up to ``version``, with a claim and a
    corrected version of it written directly (the writers of today write tables those versions lack)."""
    path = _store(root).path
    if version < 8:     # the scripts of the steps 0 -> 7, one after the other (the step from 0 goes to 8 at once)
        scripts = (knowledge_store.SCHEMA, knowledge_store.ARTICLE_SCHEMA, knowledge_store.EXPORT_SCHEMA,
                   knowledge_store.BINDING_SCHEMA, knowledge_store.UID_SCHEMA, knowledge_store.RENDERING_SCHEMA,
                   knowledge_store.RELEASE_NOTE_SCHEMA)
        path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(path)
        db.executescript("BEGIN;" + "".join(scripts[:version]) + "COMMIT;")
        db.close()
    else:
        with monkeypatch.context() as held:
            held.setattr(knowledge_store, "SCHEMA_VERSION", version)
            with _store(root)._db():
                pass
    with sqlite3.connect(path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == version
        for number, supersedes in ((1, None), (2, 1)):
            db.execute("INSERT INTO claims (id, text, kind, origin, supersedes, created_at, created_by) VALUES "
                       "(?, 'Alt.', 'hypothese', 'person', ?, '2026-12-01', 'jutta')", (number, supersedes))
            db.execute("INSERT INTO evidence_states (claim, number, digest, evidence, reason, created_at) VALUES "
                       "(?, 1, 'x', '[]', 'claim created', '2026-12-01')", (number,))
    before = table_digests(path)
    report = _store(root).migrate()
    assert (report["from"], report["to"], report["problems"]) == (version, 18, [])
    after = table_digests(path, {t: v["columns"] for t, v in before["tables"].items()})
    assert all((before["tables"][t]["rows"], before["tables"][t]["content"])
               == (after["tables"][t]["rows"], after["tables"][t]["content"]) for t in before["tables"])
    knowledge = _store(root)
    assert knowledge.status(1)["superseded_by"] == [2]
    knowledge.end_supersession(1, 2, reason=REASON, actor="jutta")
    assert knowledge.status(1)["superseded_by"] == [] and [s["number"] for s in knowledge.states(1)] == [1, 2]


def test_the_step_to_18_migrates_a_database_of_version_4(root):
    path = _v4_database(context(root, "fall"))
    before = table_digests(path)
    report = _store(root).migrate()
    assert (report["from"], report["to"], report["problems"]) == (4, 18, [])
    after = table_digests(path, {t: v["columns"] for t, v in before["tables"].items()})
    assert all((before["tables"][t]["rows"], before["tables"][t]["content"])
               == (after["tables"][t]["rows"], after["tables"][t]["content"]) for t in before["tables"])
    assert "supersession_ends" in after["tables"]


def test_the_step_can_run_again_over_a_database_that_has_the_table_and_keeps_every_row(root):
    knowledge = _store(root)
    claim = _usable(knowledge, root)
    successor = _corrected(knowledge, claim)
    knowledge.end_supersession(claim, successor, reason=REASON, actor="jutta")
    before = table_digests(knowledge.path)
    with sqlite3.connect(knowledge.path) as db:     # as ``erasure.install`` leaves it, or a restored older number
        db.execute("PRAGMA user_version = 14")
    report = _store(root).migrate()
    assert (report["from"], report["to"], report["problems"]) == (14, 18, [])
    assert table_digests(knowledge.path) == {**before, "version": 18}
    assert _store(root).status(claim)["superseded_by"] == []


def test_a_store_that_only_reads_refuses_a_database_at_17_and_changes_nothing(root, monkeypatch):
    _old_store(root, 17, monkeypatch)
    path = _store(root).path
    before = path.read_bytes()
    with pytest.raises(KnowledgeError, match="not at the current schema version"):
        KnowledgeStore(context(root, "fall"), AUTHORITY, read_only=True).claims()
    assert path.read_bytes() == before


# -- append-only --------------------------------------------------------------------------------------------------

@pytest.fixture
def ended(root):
    knowledge = _store(root)
    claim = _usable(knowledge, root)
    successor = _corrected(knowledge, claim)
    other = knowledge.add_claim("Unabhängig.", kind="hypothese", rendering="sinngemaess", actor="jutta")
    record = knowledge.end_supersession(claim, successor, reason=REASON, actor="jutta")
    return {"knowledge": knowledge, "claim": claim, "successor": successor, "other": other, "record": record}


@pytest.mark.parametrize("change", [
    "UPDATE supersession_ends SET reason = 'korrektur_verworfen'", "UPDATE supersession_ends SET claim = claim + 2",
    "UPDATE supersession_ends SET successor = successor + 1", "UPDATE supersession_ends SET at = 'gestern'",
    "UPDATE supersession_ends SET id = id + 7", "UPDATE supersession_ends SET uid = NULL",
    "DELETE FROM supersession_ends"])
def test_an_ended_replacement_is_never_changed_or_deleted(ended, change):
    before = _rows(ended["knowledge"], "SELECT * FROM supersession_ends")
    with sqlite3.connect(ended["knowledge"].path) as db, pytest.raises(sqlite3.DatabaseError):
        db.execute(change)
    assert _rows(ended["knowledge"], "SELECT * FROM supersession_ends") == before


def test_a_pair_is_ended_once_and_only_a_real_correction_is_ended_in_the_database_too(ended):
    k = ended["knowledge"]
    insert = "INSERT INTO supersession_ends (claim, successor, reason, at, actor) VALUES (?, ?, ?, 'jetzt', 'jutta')"
    new = k.add_claim("Noch eine Korrektur.", kind="hypothese", rendering="sinngemaess", actor="jutta",
                      supersedes=ended["claim"])
    with sqlite3.connect(k.path, isolation_level=None) as db:
        for values, message in (((ended["claim"], ended["successor"], REASON), "never replaced"),
                                ((ended["other"], ended["successor"], REASON), "corrected version"),
                                ((ended["claim"], ended["other"], REASON), "corrected version"),
                                ((ended["successor"], ended["claim"], REASON), "corrected version")):
            with pytest.raises(sqlite3.DatabaseError, match=message):
                db.execute(insert, values)
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            db.execute(insert, (ended["claim"], new, "freier Text als Grund"))
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            db.execute(insert, (ended["claim"], new, "  "))
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            db.execute(insert.replace("'jutta'", "'  '"), (ended["claim"], new, REASON))
    assert len(_rows(k)) == 1


def test_migrate_reports_an_ended_replacement_without_a_valid_uid(ended):
    k = ended["knowledge"]
    with sqlite3.connect(k.path) as db:     # damaged from outside: the triggers that keep the uid removed first
        db.execute("DROP TRIGGER supersession_ends_uid_kept")
        db.execute("UPDATE supersession_ends SET uid = 'keine-kennung'")
    assert "table supersession_ends: 0 rows without uid, 1 invalid" in _store(k.ctx.root).migrate()["problems"]


def test_the_name_of_the_person_stays_erasable_with_a_deletion(root):
    """The person's name is wording (E-4): the trigger that keeps the row leaves it to the erasure."""
    knowledge = _store(root)
    name = "Frau Beispiel aus der Redaktion Nord"
    claim = _usable(knowledge, root)
    successor = _corrected(knowledge, claim)
    knowledge.end_supersession(claim, successor, reason=REASON, actor=name)
    named = knowledge.add_claim(name, kind="hypothese", rendering="sinngemaess", actor="jutta")
    knowledge.block("claim", named, reason="privacy", actor="jutta", delete=True)
    assert _rows(knowledge) == [(claim, successor, REASON, knowledge_store.DELETED)]
    assert knowledge.verify_store()["problems"] == []


# -- the decision and its refusals --------------------------------------------------------------------------------

def test_ending_records_who_when_and_why_and_the_claim_is_no_longer_superseded(ended):
    k, claim, successor = ended["knowledge"], ended["claim"], ended["successor"]
    record = ended["record"]
    assert (record["claim"], record["successor"], record["reason"], record["actor"]) == (claim, successor, REASON,
                                                                                         "jutta")
    assert knowledge_store.UID_PATTERN.fullmatch(record["uid"]) and record["at"]
    assert k.status(claim)["superseded_by"] == []
    [end] = k.supersession_ends(claim)
    assert end == {"id": 1, "uid": record["uid"], "claim": claim, "successor": successor, "reason": REASON,
                   "at": record["at"], "actor": "jutta"}
    assert k.supersession_ends(successor) == [end]
    assert k.supersession_ends(ended["other"]) == []


def test_the_old_claim_gets_a_new_state_and_its_earlier_decision_does_not_come_back(ended):
    k, claim = ended["knowledge"], ended["claim"]
    states = k.states(claim)
    assert [s["number"] for s in states] == [1, 2, 3] and states[-1]["reason"] == f"replacement by claim " \
                                                                                  f"{ended['successor']} ended"
    assert states[-1]["evidence"] == states[-2]["evidence"]      # the evidence is the same, the state is new
    status = k.status(claim)
    assert status["state"] == 3 and status["support"] == "review_again" and not status["usable"]
    assert status["needs_decision"]
    k.assess(claim, decision="confirmed", note="wieder geprüft", actor="jutta", state=3)
    assert k.status(claim)["usable"]


def test_a_later_reading_gives_no_further_state(ended):
    """The state digest holds the ended replacement, so nothing that asks for a new state later makes one."""
    k, claim = ended["knowledge"], ended["claim"]
    k.verify(claim, actor="jutta")
    k.status(claim)
    assert [s["number"] for s in k.states(claim)] == [1, 2, 3]


def test_the_successor_keeps_everything_it_has(root):
    knowledge = _store(root)
    claim = _usable(knowledge, root)
    successor = _corrected(knowledge, claim)
    knowledge.assess(successor, decision="rejected", note="Versehen", actor="jutta", state=1)
    before = (knowledge.status(successor), knowledge.states(successor), knowledge.assessments(successor),
              knowledge.claim(successor))
    knowledge.end_supersession(claim, successor, reason="korrektur_verworfen", actor="jutta")
    assert (knowledge.status(successor), knowledge.states(successor), knowledge.assessments(successor),
            knowledge.claim(successor)) == before
    assert knowledge.claim(successor)["supersedes"] == claim


def test_another_corrected_version_still_replaces_the_claim(root):
    knowledge = _store(root)
    claim = _usable(knowledge, root)
    first, second = _corrected(knowledge, claim), _corrected(knowledge, claim, "Zweite Korrektur.")
    knowledge.end_supersession(claim, first, reason=REASON, actor="jutta")
    status = knowledge.status(claim)
    assert status["superseded_by"] == [second] and not status["usable"]


def test_a_correction_names_only_a_successor_that_replaces_the_claim_now(ended):
    k, claim = ended["knowledge"], ended["claim"]
    with pytest.raises(KnowledgeError, match="was ended; a correction names a claim that replaces this one now"):
        k.assess(claim, decision="corrected", note="x", actor="jutta", state=3, replacement=ended["successor"])
    new = _corrected(k, claim, "Die richtige Korrektur.")
    k.assess(claim, decision="corrected", note="x", actor="jutta", state=3, replacement=new)


@pytest.mark.parametrize("pair, message", [
    ("other-successor", "is no corrected version of claim"), ("successor-claim", "is no corrected version of claim"),
    ("claim-other", "is no corrected version of claim"), ("claim-99", "no claim 99"), ("99-successor", "no claim 99")])
def test_only_the_replacement_of_a_claim_by_its_corrected_version_is_ended(root, pair, message):
    knowledge = _store(root)
    claim = _usable(knowledge, root)
    successor = _corrected(knowledge, claim)
    other = knowledge.add_claim("Unabhängig.", kind="hypothese", rendering="sinngemaess", actor="jutta")
    names = {"claim": claim, "successor": successor, "other": other, "99": 99}
    old, new = (names[part] for part in pair.split("-"))
    states = knowledge.states(claim)
    with pytest.raises(KnowledgeError, match=message):
        knowledge.end_supersession(old, new, reason=REASON, actor="jutta")
    assert _rows(knowledge) == [] and knowledge.states(claim) == states
    assert knowledge.status(claim)["superseded_by"] == [successor]


def test_a_pair_is_ended_once(ended):
    k = ended["knowledge"]
    with pytest.raises(KnowledgeError, match="was ended already"):
        k.end_supersession(ended["claim"], ended["successor"], reason="korrektur_verworfen", actor="jutta")
    assert len(_rows(k)) == 1 and [s["number"] for s in k.states(ended["claim"])] == [1, 2, 3]


@pytest.mark.parametrize("reason", ["", "sonstiges", "Die Korrektur war falsch", "KORREKTUR_IRRTUEMLICH", None])
def test_the_reason_is_a_code_of_the_fixed_list(root, reason):
    knowledge = _store(root)
    claim = _usable(knowledge, root)
    successor = _corrected(knowledge, claim)
    with pytest.raises(KnowledgeError, match="must be one of"):
        knowledge.end_supersession(claim, successor, reason=reason, actor="jutta")
    assert _rows(knowledge) == []


def test_every_reason_has_a_german_name_and_no_free_text_column_exists():
    assert set(labels.SUPERSESSION_END_REASONS) == set(SUPERSESSION_END_REASONS)
    from open_intelligence.data import content_contract
    assert content_contract.COLUMNS["wissen.sqlite3"]["supersession_ends"] == {
        "id": "o", "uid": "o", "claim": "o", "successor": "o", "reason": "o", "at": "o", "actor": "w"}


@pytest.mark.parametrize("actor", ["", "   "])
def test_someone_must_be_named(root, actor):
    knowledge = _store(root)
    claim = _usable(knowledge, root)
    successor = _corrected(knowledge, claim)
    with pytest.raises(KnowledgeError, match="who ends the replacement"):
        knowledge.end_supersession(claim, successor, reason=REASON, actor=actor)
    assert _rows(knowledge) == []


@pytest.mark.parametrize("delete", [False, True])
def test_a_blocked_or_deleted_old_claim_is_not_brought_back(root, delete):
    knowledge = _store(root)
    claim = _usable(knowledge, root)
    successor = _corrected(knowledge, claim)
    knowledge.block("claim", claim, reason="privacy", actor="jutta", delete=delete)
    with pytest.raises(KnowledgeError, match="is blocked"):
        knowledge.end_supersession(claim, successor, reason=REASON, actor="jutta")
    assert _rows(knowledge) == [] and knowledge.status(claim)["superseded_by"] == [successor]


def test_an_old_claim_whose_text_is_hidden_is_not_brought_back(root):
    knowledge = _store(root)
    claim = _usable(knowledge, root)
    successor = _corrected(knowledge, claim)
    [evidence] = [e["id"] for e in knowledge.evidence(claim)]
    knowledge.block("evidence", evidence, reason="privacy", actor="jutta")
    with pytest.raises(KnowledgeError, match="is protected"):
        knowledge.end_supersession(claim, successor, reason=REASON, actor="jutta")
    assert _rows(knowledge) == []


@pytest.mark.parametrize("what", ["rejected", "blocked", "deleted"])
def test_nothing_ends_a_replacement_by_itself(root, what):
    knowledge = _store(root)
    claim = _usable(knowledge, root)
    successor = _corrected(knowledge, claim)
    if what == "rejected":
        knowledge.assess(successor, decision="rejected", note="Versehen", actor="jutta", state=1)
    else:
        knowledge.block("claim", successor, reason="editorial_withdrawal", actor="jutta", delete=what == "deleted")
    status = knowledge.status(claim)
    assert status["superseded_by"] == [successor] and not status["usable"]
    assert _rows(knowledge) == [] and knowledge.supersession_ends(claim) == []


def test_a_blocked_successor_may_still_be_ended_by_a_person(root):
    knowledge = _store(root)
    claim = _usable(knowledge, root)
    successor = _corrected(knowledge, claim)
    knowledge.block("claim", successor, reason="editorial_withdrawal", actor="jutta", delete=True)
    knowledge.end_supersession(claim, successor, reason=REASON, actor="jutta")
    assert knowledge.status(claim)["superseded_by"] == []


def test_the_claim_index_is_built_again(root, monkeypatch):
    knowledge = _store(root)
    claim = _usable(knowledge, root)
    successor = _corrected(knowledge, claim)
    cleared = []
    monkeypatch.setattr(ClaimIndex, "clear", lambda self: cleared.append(self.scope))
    knowledge.end_supersession(claim, successor, reason=REASON, actor="jutta")
    assert cleared == [knowledge.ctx.scope]


def test_a_refused_ending_leaves_the_claim_index(root, monkeypatch):
    knowledge = _store(root)
    claim = _usable(knowledge, root)
    cleared = []
    monkeypatch.setattr(ClaimIndex, "clear", lambda self: cleared.append(self.scope))
    with pytest.raises(KnowledgeError):
        knowledge.end_supersession(claim, claim, reason=REASON, actor="jutta")
    assert cleared == []


def test_the_lookup_of_the_successors_goes_by_indexes(ended):
    with sqlite3.connect(ended["knowledge"].path) as db:
        plan = " ".join(r[3] for r in db.execute(
            "EXPLAIN QUERY PLAN SELECT c.id FROM claims c WHERE c.supersedes = ? AND NOT EXISTS (SELECT 1 FROM "
            "supersession_ends e WHERE e.claim = c.supersedes AND e.successor = c.id) ORDER BY c.id", (1,)))
    assert "claims_supersedes" in plan and "sqlite_autoindex_supersession_ends_1" in plan
    assert "SCAN" not in plan
    with sqlite3.connect(ended["knowledge"].path) as db:
        plan = " ".join(r[3] for r in db.execute(
            "EXPLAIN QUERY PLAN SELECT id, uid, claim, successor, reason, at, actor FROM supersession_ends WHERE claim "
            "= ? UNION SELECT id, uid, claim, successor, reason, at, actor FROM supersession_ends WHERE claim = "
            "(SELECT supersedes FROM claims WHERE id = ?) AND successor = ? ORDER BY id", (1, 1, 1)))
    assert "sqlite_autoindex_supersession_ends_1" in plan and "SCAN supersession_ends" not in plan


# -- articles: an approval does not come back by itself -------------------------------------------------------------

def test_an_article_approval_lapses_with_the_replacement_and_does_not_come_back_with_its_end(root):
    knowledge = _store(root)
    articles = Articles(knowledge)
    claim = _usable(knowledge, root)
    articles.create("bericht", title="Bericht", actor="jutta")
    articles.save("bericht", body(claim), actor="jutta")
    review_all_ok(articles, "bericht")
    approve(articles, "bericht")
    assert articles.approval("bericht")["holds"]
    successor = _corrected(knowledge, claim)
    assert not articles.approval("bericht")["holds"]
    knowledge.end_supersession(claim, successor, reason=REASON, actor="jutta")
    approval = articles.approval("bericht")
    assert not approval["holds"]
    [problem] = [p for p in approval["problems"] if p.get("code") == "claim_unusable"]
    assert problem["superseded_by"] == [] and problem["support"] == "review_again"
    # a person confirms the claim anew: the reviews of the passages were made for its earlier state and lapse
    knowledge.assess(claim, decision="confirmed", note="wieder geprüft", actor="jutta", state=3)
    approval = articles.approval("bericht")
    assert not approval["holds"] and any("review lapsed" in p["problem"] for p in approval["problems"])


# -- the command line ---------------------------------------------------------------------------------------------

def test_the_command_line_ends_a_replacement_and_says_so_without_wording(root, capsys):
    knowledge = _store(root)
    claim = _usable(knowledge, root)
    successor = _corrected(knowledge, claim)
    capsys.readouterr()
    assert _cli(root, "claim", "end-supersession", "--claim", str(claim), "--successor", str(successor),
                "--reason", "korrektur_verworfen") == 0
    out = capsys.readouterr().out
    assert f"Ersetzung beendet: A{successor} ersetzt A{claim} nicht mehr" in out and "Belegstand 3" in out
    assert "neu zu prüfen" in out and WORDING not in out and QUOTE not in out
    assert _rows(knowledge) == [(claim, successor, "korrektur_verworfen", "jutta")]
    assert _cli(root, "show", str(claim)) == 0
    shown = capsys.readouterr().out
    assert f"Ersetzung von A{claim} durch A{successor} beendet am" in shown
    assert "von jutta: Korrektur verworfen, die frühere Fassung gilt" in shown and "ersetzt durch" not in shown


def test_the_command_line_refuses_what_the_store_refuses(root, capsys):
    knowledge = _store(root)
    claim = _usable(knowledge, root)
    other = knowledge.add_claim("Unabhängig.", kind="hypothese", rendering="sinngemaess", actor="jutta")
    assert _cli(root, "claim", "end-supersession", "--claim", str(claim), "--successor", str(other),
                "--reason", REASON) != 0
    assert "no corrected version" in capsys.readouterr().err
    with pytest.raises(SystemExit):     # argparse: a reason outside the list
        _cli(root, "claim", "end-supersession", "--claim", str(claim), "--successor", str(other),
             "--reason", "irgendwas")
    assert _rows(knowledge) == []


def test_the_command_line_names_the_way_back_after_a_corrected_version(root, capsys):
    knowledge = _store(root)
    claim = knowledge.add_claim("Alt.", kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    assert _cli(root, "claim", "add", "--text", "Neu.", "--kind", "quellenaussage", "--rendering", "sinngemaess",
                "--supersedes", str(claim)) == 0
    out = capsys.readouterr().out
    assert "lässt sich nicht rückgängig machen" not in out
    assert "Ersetzung beenden" in out and "festgehaltene Entscheidung" in out


def test_the_command_is_in_the_parser_with_the_fixed_reasons():
    parser = knowledge_cli.build_parser()
    args = parser.parse_args(["claim", "end-supersession", "--claim", "1", "--successor", "2", "--reason", REASON,
                              "--actor", "jutta"])
    assert (args.claim, args.successor, args.reason) == (1, 2, REASON)
    claim = next(a for a in parser._actions if a.dest == "action").choices["claim"]
    command = next(a for a in claim._actions if a.dest == "what").choices["end-supersession"]
    [reason] = [a for a in command._actions if a.dest == "reason"]
    assert tuple(reason.choices) == SUPERSESSION_END_REASONS and reason.required


# -- the Redaktion ------------------------------------------------------------------------------------------------

def _redaktion_corrected(root, data):
    claim = data["claim"]
    data["knowledge"].assess(claim, decision="confirmed", note="belegt", actor="jutta", state=2)
    successor = data["knowledge"].add_claim("Neue Fassung.", kind="quellenaussage", rendering="sinngemaess",
                                            actor="jutta", case="altersvorsorge", supersedes=claim)
    return claim, successor


def _form(page):
    form = page[page.index('action="/aussage/'):]
    return form[:form.index("</form>")]


def test_the_page_of_a_replaced_claim_offers_the_way_back_with_fixed_reasons(root, data):
    claim, successor = _redaktion_corrected(root, data)
    page = client(root).get(f"/aussage/{claim}").text
    start = page.index("<summary>Ersetzung beenden</summary>")
    form = page[start:page.index("</form>", start)]
    assert f'action="/aussage/{claim}/ersetzung-beenden"' in form and 'name="csrf"' in form
    assert f'<option value="{successor}">A{successor}</option>' in form
    assert all(f'<option value="{code}">{name}</option>' in form
               for code, name in labels.SUPERSESSION_END_REASONS.items())
    assert 'type="checkbox" name="bestaetigt" value="ja" required' in form
    assert "textarea" not in form and 'type="text"' not in form       # no free text
    assert "Ersetzung beenden" not in client(root).get(f"/aussage/{successor}").text.split("<h2>Prüfung")[0]


def test_the_redaktion_ends_a_replacement_only_with_the_confirmation_and_its_token(root, data):
    claim, successor = _redaktion_corrected(root, data)
    c = client(root)
    page = c.get(f"/aussage/{claim}").text
    path = f"/aussage/{claim}/ersetzung-beenden"
    assert post(c, path, page, nachfolger=str(successor), grund=REASON).status_code == 400
    assert c.post(path, data={"csrf": "falsch", "nachfolger": str(successor), "grund": REASON, "bestaetigt": "ja"},
                  headers={"Origin": "http://testserver"}).status_code in (400, 403)
    assert post(c, path, page, nachfolger=str(successor), grund="frei", bestaetigt="ja").status_code == 400
    assert _rows(data["knowledge"]) == []
    done = post(c, path, page, nachfolger=str(successor), grund="korrektur_verworfen", bestaetigt="ja")
    assert done.status_code == 303 and done.headers["location"].startswith(f"/aussage/{claim}?ok=")
    shown = c.get(done.headers["location"]).text
    assert f"Ersetzung beendet: A{successor} ersetzt A{claim} nicht mehr" in shown
    assert "Ersetzt durch" not in shown and "<summary>Ersetzung beenden</summary>" not in shown
    assert f"Ersetzung von A{claim} durch A{successor} beendet am" in shown
    assert "Korrektur verworfen, die frühere Fassung gilt" in shown
    # the replacement choice of „korrigiert“ no longer offers the ended successor
    assert f'<option value="{successor}">A{successor}</option>' not in shown
    assert f"Ersetzung von A{claim} durch A{successor} beendet am" in c.get(f"/aussage/{successor}").text
    assert _rows(data["knowledge"]) == [(claim, successor, "korrektur_verworfen", "jutta")]
    again = post(c, path, shown, nachfolger=str(successor), grund=REASON, bestaetigt="ja")
    assert again.status_code == 400 and "schon beendet" in again.text


def test_the_redaktion_names_the_way_back_before_and_after_a_corrected_version(root, data):
    c = client(root)
    page = c.get(f"/aussage/{data['claim']}").text
    form = page[page.index("Korrigierte Fassung anlegen"):]
    form = form[:form.index("</form>")]
    assert "festgehaltene Entscheidung" in form and "Ersetzung beenden" in form
    made = post(c, "/fall/altersvorsorge/aussage", page, text="Neue Fassung.", kind="quellenaussage",
                rendering="sinngemaess", supersedes=str(data["claim"]))
    shown = c.get(made.headers["location"]).text
    assert "lässt sich nicht rückgängig machen" not in shown and "Ersetzung beenden" in shown


def test_the_refusals_are_said_in_german():
    assert german("claim 5 is no corrected version of claim 3; only the replacement of a claim by its corrected "
                  "version can be ended") == ("A5 ist keine korrigierte Fassung von A3; beenden lässt sich nur die "
                                              "Ersetzung durch eine korrigierte Fassung.")
    assert german("the replacement of claim 3 by claim 5 was ended already") == \
        "Die Ersetzung von A3 durch A5 ist schon beendet."
    assert german(f"the reason of ending a replacement must be one of {', '.join(SUPERSESSION_END_REASONS)}") == \
        "Bitte einen Grund aus der Liste wählen."


def test_the_texts_no_longer_say_that_a_replacement_cannot_be_undone():
    for text in (labels.supersede_warning(3), labels.superseded_now(3, 4)):
        assert "lässt sich nicht rückgängig machen" not in text
        assert "Ersetzung beenden" in text and re.search(r"festgehaltene Entscheidung", text)
    assert "nicht wieder verwendbar" in labels.supersede_warning(3)    # the successor's fate still ends nothing


def test_the_redaktion_refuses_an_ending_without_a_reason_and_stores_nothing(root, data):
    """The form has no default reason: a request without ``grund`` is refused (#207, review of the way back)."""
    claim, successor = _redaktion_corrected(root, data)
    c = client(root)
    page = c.get(f"/aussage/{claim}").text
    response = post(c, f"/aussage/{claim}/ersetzung-beenden", page, nachfolger=str(successor), bestaetigt="ja")
    assert response.status_code == 400
    assert _rows(data["knowledge"]) == []


def test_the_successor_keeps_its_state_also_when_read_again_later(root):
    """Only the old claim gets a new state; later readings and changes of the successor count the ended pair not as
    one of its own."""
    knowledge = _store(root)
    claim = _usable(knowledge, root)
    successor = _corrected(knowledge, claim)
    before = [s["number"] for s in knowledge.states(successor)]
    knowledge.end_supersession(claim, successor, reason=REASON, actor="jutta")
    knowledge.verify(successor, actor="jutta")
    knowledge.status(successor)
    knowledge.add_quote(successor, sha256=put(root, STATEMENT, "s-nachfolger.txt").sha256, quote=QUOTE, actor="jutta")
    knowledge.status(successor)
    after = [s["number"] for s in knowledge.states(successor)]
    assert after[:len(before)] == before and len(after) == len(before) + 1      # the new quote alone
