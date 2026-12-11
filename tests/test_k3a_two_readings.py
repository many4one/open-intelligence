"""K3a (#198 section 4.3), step 3.1, after „Prüfauftrag 4“: every question about blocks is read twice.

A key lookup trusts two indexes: ``text_versions(original_sha256)`` and ``blocks(target_kind, target_id)``. An
index that is formally sound but lacks an entry made it answer „not blocked“ for a blocked original, with no
error (found by the examination of partly damaged block data; the second index was a weakness before step 3.1
as well). ``data.blocks`` now answers each question by the indexes **and** by the tables alone
(``COUNTER_READINGS``), in one state of the database, and refuses where the two differ.

Held here:

- a block behind a damaged index, a damaged table or a damaged unique key is never answered „free“: at the
  central readings and at every way that shows, gives out or newly stores something (decision about an output,
  model request, access to the original and its text, claims, shares, the library, the Redaktion, new text
  versions);
- a store that is not damaged answers as before;
- the counter-readings use no index (their plans, and their answers on a database whose indexes are gone);
- both readings see one state of the database;
- their effort follows the number of blocks and nothing else; other whole-table passes are still found.
"""

import shutil
import sqlite3
import uuid

import pytest

import k3a_silent_faults as faults
from k3a_plans import Statement, counting
from open_intelligence.cases.store import CaseStore
from open_intelligence.data import blocks, protection
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.protection import ModelEndpoint, Output, originals_subject
from open_intelligence.documents import source_text
from open_intelligence.knowledge import library, shared
from open_intelligence.knowledge.store import KnowledgeError
from open_intelligence.redaktion import topics
from protection_fixtures import PURPOSE, WITH_CONSENT, workspace_id
from test_k3a_query_plans import (ADDED, AUTHORITY, CHECKS, EVERY_ONE, EVERY_SECOND, KNOWLEDGE_DATABASE,  # noqa: F401
                                  LARGE, LIBRARY, SCENES, WORKSPACE, Store, build, counter_reading, grown, prepared,
                                  prepared_grown, steps_of, store, whole_tables)
from test_k3a_schema16 import both_forms, root  # noqa: F401

REFUSALS = (StoreError, KnowledgeError, source_text.OriginalError, sqlite3.DatabaseError)
ENDPOINT = ModelEndpoint("https://api.example.test/v1", ("203.0.113.7",))
FILES = (("seite.html", "0" * 64, 5),)


def database(s: Store, scope: str):
    return s.ctx(scope).directory / KNOWLEDGE_DATABASE


# -- the faults: each leaves a database that opens and answers ------------------------------------------------

# (the fault, given the database and the id of the blocked text version in it)
FAULTS = {
    "text_versions_original lacks the entry of the blocked text version":
        lambda path, version: faults.lacking(path, "text_versions_original", "text_versions", "original_sha256",
                                             f"id = {version}"),
    "blocks_target lacks the entry of the block":
        lambda path, version: faults.lacking(path, "blocks_target", "blocks", "target_kind, target_id",
                                             f"target_kind = 'text_version' AND target_id = {version}"),
    "blocks_target names another text version for the block (as many entries as blocks)":
        lambda path, version: faults.misnaming(path, "blocks_target", "blocks", "target_kind, id"),
    "text_versions_original reads as empty":
        lambda path, version: faults.emptied(path, "text_versions_original", faults.INDEX_LEAF),
    "blocks_target reads as empty":
        lambda path, version: faults.emptied(path, "blocks_target", faults.INDEX_LEAF),
    "the table blocks reads as empty, its index still names the block":
        lambda path, version: faults.emptied(path, "blocks", faults.TABLE_LEAF),
    "the table text_versions reads as empty, its indexes still name the text version":
        lambda path, version: faults.emptied(path, "text_versions", faults.TABLE_LEAF),
}
# Where the block is, and who asks: (the scope whose database is damaged, the asking scope, the original).
PLACES = {
    "own block": (WORKSPACE, WORKSPACE, "own_blocked"),
    "public block, asked from the workspace": ("public", WORKSPACE, "public_blocked"),
    "public block, asked in the public area": ("public", "public", "public_blocked"),
}
FREE = {"own block": "own_free", "public block, asked from the workspace": "public_free",
        "public block, asked in the public area": "public_free"}


def damaged(s: Store, fault: str, place: str) -> None:
    where, _, key = PLACES[place]
    FAULTS[fault](database(s, where), s.made[key][where]["text_version"])


# -- the questions: each says whether it opened something (showed, permitted, listed, stored) ------------------

def _decision(way):
    def asked(s, scope, item):
        permit = protection.decide_output(s.ctx(scope), AUTHORITY, originals_subject([item["sha256"]]), way, PURPOSE,
                                          files=FILES, target="/x/ziel", operation=uuid.uuid4().hex)
        protection.withdraw(permit)
        return True
    return asked


def _model_request(s, scope, item):
    protection.examine_model_request(s.ctx(scope), WITH_CONSENT, originals_subject([item["sha256"]]), ENDPOINT, env={})
    return True


def _share_standing(s, scope, item):
    uid = item["share"]["uid"]
    return shared.standing(s.ctx(LIBRARY), AUTHORITY, [uid])[uid]["status"] == "active"


def _share_content(s, scope, item):
    found = s.knowledge(scope).shared_content(item["share"]["uid"], target=workspace_id(s.root, LIBRARY))
    return found["status"] == "active"


def _documents_of_a_topic(s, scope, item, monkeypatch=None):
    found = topics._documents(s.ctx(scope), None, s.knowledge(scope), [item["sha256"]])
    return any(document["retrieval"].sha256 == item["sha256"] for document in found)


def _new_text_version(s, scope, item):
    """The library workspace has no text version of this public original: ``prepare_text`` would store one."""
    made = s.knowledge(LIBRARY).prepare_text(item["sha256"], actor="tester")
    return made is not None


QUESTIONS = {
    "single check": lambda s, scope, item: not s.ctx(scope).original_blocked(item["sha256"]),
    "several by key": lambda s, scope, item: item["sha256"] not in s.ctx(scope).blocked_among(
        [item["sha256"], s.made["own_free"]["sha256"], s.made["public_free"]["sha256"]]),
    "the whole set": lambda s, scope, item: item["sha256"] not in s.ctx(scope).blocked_originals(),
    "decision, internal": _decision(Output.INTERNAL),
    "decision, third party": _decision(Output.THIRD_PARTY),
    "model request": _model_request,
    "the original": lambda s, scope, item: bool(s.knowledge(scope).read_original(item["retrieval_id"])[1]),
    "the original as text": lambda s, scope, item: bool(
        source_text.read_permitted(s.ctx(scope), AUTHORITY, item["sha256"])[1]),
    "the text version": lambda s, scope, item: bool(s.knowledge(scope).read_text(item[scope]["text_version"])),
    "the block of the text version": lambda s, scope, item: s.knowledge(scope).text_version(
        item[scope]["text_version"])["blocked"] is None,
    "claim usable": lambda s, scope, item: s.knowledge(scope).status(item[scope]["claim"])["usable"],
    "claim listed as usable": lambda s, scope, item: bool(s.knowledge(scope).usable_claims([item[scope]["claim"]])),
    "claim rests on the original": lambda s, scope, item: bool(
        s.knowledge(scope).rests_on([item[scope]["claim"]])[item[scope]["claim"]]["originals"]),
    "share, seen by its target": _share_standing,
    "share, content for its target": _share_content,
    "library": lambda s, scope, item: library.of_sha(s.knowledge(scope), item["sha256"]) is not None,
    "documents of a topic (Redaktion)": _documents_of_a_topic,
    "new text version": _new_text_version,
}
ONLY_FROM_THE_WORKSPACE = {"share, seen by its target", "share, content for its target"}
ONLY_FOR_PUBLIC_ORIGINALS = {"new text version"}
# Refused for a free original as well, for a reason that has nothing to do with blocks (the original of a
# workspace is an internal upload: nothing of it goes to a third party or to an external model).
CLOSED_FOR_OWN_ORIGINALS_ANYWAY = {"decision, third party", "model request"}


def questions(place: str) -> list[str]:
    _, scope, key = PLACES[place]
    return [name for name in QUESTIONS
            if (scope == WORKSPACE or name not in ONLY_FROM_THE_WORKSPACE)
            and (key.startswith("public") or name not in ONLY_FOR_PUBLIC_ORIGINALS)]


# A table of text versions that reads as empty: code of the store that reads a row of it for another purpose
# fails on the missing row before it ever asks for a block. That is a failure and shows nothing; it is not one
# of the refusals a reading of the blocks gives.
BROKEN_ROWS = (TypeError, KeyError, IndexError)


def opened(s: Store, question: str, scope: str, item: dict, monkeypatch, fault: str = "") -> bool:
    monkeypatch.setattr(topics, "_described", lambda *given, **named: {})   # the description needs no documents index
    try:
        return bool(QUESTIONS[question](s, scope, item))
    except REFUSALS:
        return False
    except BROKEN_ROWS:
        if "the table text_versions" not in fault:
            raise
        return False


def text_versions_of(s: Store, scope: str, sha256: str) -> int:
    db = sqlite3.connect(database(s, scope))
    try:
        return db.execute("SELECT count(*) FROM text_versions WHERE original_sha256 = ?", (sha256,)).fetchone()[0]
    finally:
        db.close()


@pytest.mark.parametrize("place", list(PLACES))
def test_on_a_sound_store_every_question_is_closed_for_the_blocked_original_and_open_for_a_free_one(
        store, monkeypatch, place):  # noqa: F811
    """What the questions are worth: without any fault each one is closed behind the block and open beside it
    (but for the two that refuse a workspace's own original for another reason)."""
    _, scope, key = PLACES[place]
    for question in questions(place):
        assert not opened(store, question, scope, store.made[key], monkeypatch), f"{question}: open behind a block"
        if FREE[place] == "own_free" and question in CLOSED_FOR_OWN_ORIGINALS_ANYWAY:
            continue
        assert opened(store, question, scope, store.made[FREE[place]], monkeypatch), f"{question}: closed without one"


@pytest.mark.parametrize("place", list(PLACES))
@pytest.mark.parametrize("fault", list(FAULTS))
def test_a_block_behind_a_fault_that_sqlite_does_not_report_is_never_answered_free(
        store, monkeypatch, fault, place):  # noqa: F811
    """The finding of „Prüfauftrag 4“ and the older weakness at ``blocks_target``: with an index that lacks the
    entry (or reads as empty), and with a table that reads as empty while its index still names the block, no
    way shows, permits, lists or stores anything of the blocked original."""
    _, scope, key = PLACES[place]
    damaged(store, fault, place)
    before = text_versions_of(store, LIBRARY, store.made[key]["sha256"]) if key.startswith("public") else None
    open_ones = [question for question in questions(place)
                 if opened(store, question, scope, store.made[key], monkeypatch, fault)]
    assert open_ones == [], f"{fault}, {place}: open behind a block: {open_ones}"
    if before is not None:      # no readable text version of a publicly blocked original was stored
        assert text_versions_of(store, LIBRARY, store.made[key]["sha256"]) == before == 0


@pytest.mark.parametrize("place", list(PLACES))
@pytest.mark.parametrize("fault", list(FAULTS))
def test_the_central_readings_refuse_a_store_whose_two_readings_differ(store, fault, place):  # noqa: F811
    """How a difference is treated: it is damage, and the question is refused as for block data that cannot be
    read (``store_unavailable``). Neither „blocked“ nor „free“ is answered by a store that contradicts itself,
    also for an original the fault does not concern, and when nothing is asked."""
    _, scope, key = PLACES[place]
    damaged(store, fault, place)
    ctx = store.ctx(scope)
    whole = "the table" in fault            # a table that reads as empty contradicts its index for every question
    for asked in ([store.made[key]["sha256"]], [store.made[key]["sha256"], store.made[FREE[place]]["sha256"]]):
        with pytest.raises(StoreError) as refused:
            ctx.blocked_among(asked)
        assert refused.value.code == "store_unavailable"
    if whole or ("blocks_target" in fault and ("lacks" in fault or "reads as empty" in fault)):
        # the index of the blocks counts another number than the table holds: refused whatever is asked
        for reading in (ctx.blocked_originals, lambda: ctx.blocked_among([]),
                        lambda: ctx.blocked_among([store.made[FREE[place]]["sha256"]])):
            with pytest.raises(StoreError) as refused:
                reading()
            assert refused.value.code == "store_unavailable"
    elif "names another" in fault:
        # As many entries as blocks, each naming another text version: the whole set differs and is refused. A
        # question for nothing, or for an original neither reading names, has two equal answers and is given.
        with pytest.raises(StoreError) as refused:
            ctx.blocked_originals()
        assert refused.value.code == "store_unavailable"
        assert ctx.blocked_among([]) == frozenset()
    else:           # the whole set is not read through the index on the originals: both of its readings agree
        assert store.made[key]["sha256"] in ctx.blocked_originals()
        assert ctx.blocked_among([store.made[FREE[place]]["sha256"]]) == frozenset() == ctx.blocked_among([])
    assert "sqlite" not in str(refused.value).lower() and str(store.root) not in str(refused.value)


@pytest.mark.parametrize("place", ["own block", "public block, asked in the public area"])
@pytest.mark.parametrize("fault", [name for name in FAULTS if "text_versions" not in name])
def test_the_block_of_one_target_is_refused_where_its_two_readings_differ(store, fault, place):  # noqa: F811
    """The same for the lookup of a single target (``mode_of``, behind every claim, piece of evidence and text
    version): a block that only one of the two readings finds is not answered, neither as blocked nor as free."""
    where, _, key = PLACES[place]
    version = store.made[key][where]["text_version"]
    damaged(store, fault, place)
    db = opened_db(store, where)
    try:
        # (a row the index names and the table does not hold: SQLite itself reports the damage)
        with pytest.raises((StoreError, sqlite3.DatabaseError)) as refused:
            blocks.mode_of(db, "text_version", version)
        assert getattr(refused.value, "code", "store_unavailable") == "store_unavailable" and not db.in_transaction
        assert isinstance(refused.value, StoreError) or "the table blocks" in fault
    finally:
        db.close()


def test_the_misnaming_index_has_as_many_entries_as_there_are_blocks(store):  # noqa: F811
    """What the fault „names another text version“ is: the count of the index agrees with the table, and the
    index reading of the whole set names another original than the block is on. Only the comparison of the two
    answers finds it."""
    path, sha256 = database(store, WORKSPACE), store.made["own_blocked"]["sha256"]
    damaged(store, "blocks_target names another text version for the block (as many entries as blocks)", "own block")
    db = sqlite3.connect(path, isolation_level=None)
    try:
        by_table = [row[0] for row in db.execute(blocks.ORIGINALS_BY_TABLE)]
        assert db.execute(blocks.COUNTED).fetchone()[0] == len(by_table) == 1 and by_table == [sha256]
        assert {row[0] for row in db.execute(blocks.BLOCKED_ORIGINALS)} not in ({sha256}, set())
        for reading in (blocks.every, lambda d: blocks.among(d, [sha256])):
            with pytest.raises(StoreError, match="disagree") as refused:
                reading(db)
            assert refused.value.code == "store_unavailable"
    finally:
        db.close()


@pytest.mark.parametrize("scope, key", [(WORKSPACE, "own_blocked"), ("public", "public_blocked")])
def test_the_knowledge_store_reads_twice_in_its_own_connection_too(store, scope, key):  # noqa: F811
    """The knowledge store asks for the blocks of its scope in the connection it has open (a block set in its
    open transaction counts at once). There as well the key lookup is not the only reading."""
    sha256 = store.made[key]["sha256"]
    knowledge = store.knowledge(scope)
    with knowledge._db() as db:
        assert knowledge._blocked_among(db, [sha256, store.made["own_free"]["sha256"]]) == {sha256}
    FAULTS["text_versions_original lacks the entry of the blocked text version"](
        database(store, scope), store.made[key][scope]["text_version"])
    knowledge = store.knowledge(scope)
    with knowledge._db() as db:
        with pytest.raises(StoreError) as refused:
            knowledge._blocked_among(db, [sha256])
        assert refused.value.code == "store_unavailable"


def test_the_knowledge_store_of_a_workspace_adds_the_public_blocks_to_its_own(store):  # noqa: F811
    """Asked for an original blocked in the workspace and one blocked in the public area at once: both are
    found. The public area is asked also when the workspace's own database already named a block."""
    own, public = store.made["own_blocked"]["sha256"], store.made["public_blocked"]["sha256"]
    knowledge = store.knowledge(WORKSPACE)
    with knowledge._db() as db:
        assert knowledge._blocked_among(db, [own, public, store.made["own_free"]["sha256"]]) == {own, public}
        assert knowledge._blocked_among(db, [public]) == {public} and knowledge._blocked_among(db, [own]) == {own}


@pytest.mark.parametrize("scope", [WORKSPACE, "public"])
def test_an_index_of_the_originals_that_cannot_be_read_refuses_also_when_nothing_is_asked(store, scope):  # noqa: F811
    """Asked for no original, the index reading still asks the index on ``text_versions(original_sha256)`` (for
    the stand-in ``NO_ORIGINAL``): an index that cannot be read refuses then as for any original."""
    faults.unreadable(database(store, scope), "text_versions_original")
    for asked in ([], [store.made["own_free"]["sha256"]]):
        with pytest.raises(StoreError) as refused:
            store.ctx(scope).blocked_among(asked)
        assert refused.value.code == "store_unavailable"


@pytest.mark.parametrize("asked_for", ["no original", "an original without a text version there"])
@pytest.mark.parametrize("scope", [WORKSPACE, LIBRARY])
def test_a_public_block_index_that_cannot_be_read_refuses_also_when_no_original_of_it_is_asked(
        store, scope, asked_for):  # noqa: F811
    """The public area's index of the blocks cannot be read. A key lookup for no original, or for one that has
    no text version in the public area, never touched it and answered; the full reading before step 3.1
    refused. It refuses again: the index is read at every question."""
    faults.unreadable(database(store, "public"), "blocks_target")
    asked = [] if asked_for == "no original" else [store.made["own_free"]["sha256"]]
    with pytest.raises(StoreError) as refused:
        store.ctx(scope).blocked_among(asked)
    assert refused.value.code == "store_unavailable"
    if asked_for == "no original":      # a case without an original: its facts are complete and name none
        cases = CaseStore(store.ctx(scope))
        cases.create("leer", title="Ohne Original", actor="tester")
        subject = cases.output_subject("leer")
        subject.made_from()
        assert len(subject.facts(store.ctx(scope), AUTHORITY).originals) == 0
    else:
        subject = originals_subject(asked)
    for way in Output:
        with pytest.raises(protection.StoreError, match="cannot be read"):
            protection.decide_output(store.ctx(scope), AUTHORITY, subject, way, PURPOSE, files=FILES,
                                     target="/x/ziel", operation=uuid.uuid4().hex)


# -- the functions themselves, on the database of a store ------------------------------------------------------

def opened_db(s: Store, scope: str, factory=sqlite3.Connection):
    return sqlite3.connect(database(s, scope), isolation_level=None, factory=factory)


def test_both_readings_give_the_blocks_of_a_sound_database(store):  # noqa: F811
    made = store.made
    for scope, key in ((WORKSPACE, "own"), ("public", "public")):
        db = opened_db(store, scope)
        try:
            blocked, free = made[f"{key}_blocked"], made[f"{key}_free"]
            assert blocks.every(db) == {blocked["sha256"]}
            assert blocks.among(db, [blocked["sha256"], free["sha256"], "0" * 64]) == {blocked["sha256"]}
            assert blocks.among(db, [free["sha256"]]) == set() == blocks.among(db, [])
            assert blocks.mode_of(db, "text_version", blocked[scope]["text_version"]) == "blocked"
            assert blocks.mode_of(db, "text_version", free[scope]["text_version"]) is None
            assert blocks.mode_of(db, "claim", free[scope]["claim"]) is None
            assert blocks.twin_blocked(db, free[scope]["text_version"]) is False
            assert blocks.twin_blocked(db, blocked[scope]["text_version"]) is False     # itself is no twin
            assert not db.in_transaction
        finally:
            db.close()


def test_the_latest_block_of_a_target_gives_its_mode_in_both_readings(store):  # noqa: F811
    version = store.made["own_blocked"][WORKSPACE]["text_version"]
    db = opened_db(store, WORKSPACE)
    try:
        db.execute("INSERT INTO blocks (target_kind, target_id, mode, reason, at, actor) "
                   "SELECT target_kind, target_id, 'deleted', reason, at, actor FROM blocks WHERE target_id = ?",
                   (version,))
        assert blocks.mode_of(db, "text_version", version) == "deleted"
    finally:
        db.close()


def test_a_block_that_names_a_text_version_the_table_does_not_hold_is_refused(store):  # noqa: F811
    """Missing data a block refers to: which original it blocks cannot be said, so nothing is answered."""
    db = opened_db(store, WORKSPACE)
    try:
        db.execute("PRAGMA foreign_keys=OFF")
        db.execute("INSERT INTO blocks (target_kind, target_id, mode, reason, at, actor) "
                   "SELECT target_kind, 987654, mode, reason, at, actor FROM blocks LIMIT 1")
        for reading in (lambda: blocks.every(db), lambda: blocks.among(db, []),
                        lambda: blocks.among(db, [store.made["own_free"]["sha256"]])):
            with pytest.raises(StoreError, match="not there") as refused:
                reading()
            assert refused.value.code == "store_unavailable"
    finally:
        db.close()
    with pytest.raises(StoreError):
        store.ctx(WORKSPACE).original_blocked(store.made["own_free"]["sha256"])


@pytest.mark.parametrize("fault", [name for name in FAULTS if "table" not in name])
def test_the_counter_readings_find_the_block_whatever_the_indexes_say(store, fault):  # noqa: F811
    """Independence, by the answers: the three counter-readings give the same rows on a database whose index
    lacks the entry or reads as empty, and on one that has neither index any more."""
    path, version = database(store, WORKSPACE), store.made["own_blocked"][WORKSPACE]["text_version"]

    def answers():
        db = sqlite3.connect(path)
        try:
            return (sorted(db.execute(blocks.ORIGINALS_BY_TABLE).fetchall()),
                    db.execute(blocks.MODE_BY_TABLE, ("text_version", version)).fetchall(),
                    db.execute(blocks.TWIN_BY_TABLE, (version,)).fetchall())
        finally:
            db.close()
    sound = answers()
    assert sound[0] == [(store.made["own_blocked"]["sha256"],)] and sound[1] == [("blocked",)]
    FAULTS[fault](path, version)
    assert answers() == sound
    db = sqlite3.connect(path)
    db.execute("DROP INDEX blocks_target")
    db.execute("DROP INDEX text_versions_original")
    db.commit()
    db.close()
    assert answers() == sound


@pytest.mark.parametrize("statement", blocks.COUNTER_READINGS)
def test_the_plan_of_a_counter_reading_names_no_index(store, statement):  # noqa: F811
    """Independence, by the plans: every table is gone through row by row or reached by its rowid; no index of
    the schema, no index of a unique key, none built for the statement."""
    assert "blocks" in statement and statement.count("NOT INDEXED") == statement.count("blocks") + statement.count(
        "text_versions"), "every table a counter-reading names is named NOT INDEXED"
    parameters = {blocks.ORIGINALS_BY_TABLE: (), blocks.MODE_BY_TABLE: ("text_version", 1),
                  blocks.TWIN_BY_TABLE: (1,), blocks.ROWS_BY_TABLE: ()}[statement]
    for scope in (WORKSPACE, "public"):
        db = sqlite3.connect(database(store, scope))
        try:
            plan = [row[3] for row in db.execute("EXPLAIN QUERY PLAN " + statement, parameters)]
        finally:
            db.close()
        steps = [line for line in plan if line.startswith(("SCAN", "SEARCH"))]
        assert steps and any(line.split()[:2] in (["SCAN", "b"], ["SCAN", "blocks"]) for line in steps), plan
        for line in steps:
            by_rowid = "USING INTEGER PRIMARY KEY (rowid=?)" in line
            assert by_rowid or (line.startswith("SCAN") and "INDEX" not in line), plan
            assert "AUTOMATIC" not in line and "sqlite_autoindex" not in line, plan
        assert not any(name in line for line in plan for name in ("blocks_target", "text_versions_original")), plan


def test_the_index_readings_are_the_ones_that_use_the_indexes(store):  # noqa: F811
    """The other half: what the counter-readings are compared with does go through the indexes in question."""
    db = sqlite3.connect(database(store, WORKSPACE))
    try:
        def plan(sql, parameters=()):
            return " | ".join(row[3] for row in db.execute("EXPLAIN QUERY PLAN " + sql, parameters))
        [(among, given)] = blocks.asked(["0" * 64])
        assert "text_versions_original" in plan(among, given) and "blocks_target" in plan(among, given)
        assert "blocks_target" in plan(blocks.MODE, ("text_version", 1))
        assert "blocks_target" in plan(blocks.COUNTED) and "blocks_target" in plan(blocks.BLOCKED_ORIGINALS)
        twin = plan(blocks.TWIN, (1,))
        assert "sqlite_autoindex_text_versions" in twin and "blocks_target" in twin
    finally:
        db.close()


# -- one state of the database for both readings ---------------------------------------------------------------

class Interrupted(sqlite3.Connection):
    """Runs ``between`` once, immediately before the first counter-reading."""
    between = None

    def execute(self, sql, parameters=(), /):
        if self.between is not None and sql in blocks.COUNTER_READINGS:
            between, self.between = self.between, None
            between()
        return super().execute(sql, parameters)


def test_a_block_committed_between_the_two_readings_does_not_come_between_them(store):  # noqa: F811
    """Another connection blocks the text version of the asked original after the index reading and before the
    counter-reading. Both readings belong to one read transaction: the other connection waits (or its commit
    is not seen), the two readings agree, and the answer is the one of the state both saw."""
    free = store.made["own_free"]
    outcome = []

    def another_connection_blocks_it():
        other = sqlite3.connect(database(store, WORKSPACE), timeout=0, isolation_level=None)
        try:
            other.execute("INSERT INTO blocks (target_kind, target_id, mode, reason, at, actor) "
                          "SELECT target_kind, ?, mode, reason, at, actor FROM blocks LIMIT 1",
                          (free[WORKSPACE]["text_version"],))
            outcome.append("committed")
        except sqlite3.OperationalError:
            outcome.append("held off")
        finally:
            other.close()
    for reading, sound in ((lambda db: blocks.among(db, [free["sha256"]]), set()),
                           (lambda db: blocks.mode_of(db, "text_version", free[WORKSPACE]["text_version"]), None),
                           (blocks.every, {store.made["own_blocked"]["sha256"]})):
        db = opened_db(store, WORKSPACE, Interrupted)
        try:
            db.between = another_connection_blocks_it
            assert reading(db) == sound and db.between is None and not db.in_transaction
        finally:
            db.close()
    assert outcome and set(outcome) <= {"held off", "committed"}
    if "committed" in outcome:              # a journal that lets the writer through: the block holds afterwards
        assert store.ctx(WORKSPACE).original_blocked(free["sha256"])


def test_inside_a_transaction_of_the_caller_the_readings_leave_it_as_it_is(store):  # noqa: F811
    """The knowledge store asks inside its own write transaction: a block set there counts at once in both
    readings, and the transaction is still open and can still be rolled back afterwards."""
    free = store.made["own_free"]
    db = opened_db(store, WORKSPACE)
    try:
        db.execute("BEGIN IMMEDIATE")
        db.execute("INSERT INTO blocks (target_kind, target_id, mode, reason, at, actor) "
                   "SELECT target_kind, ?, mode, reason, at, actor FROM blocks LIMIT 1",
                   (free[WORKSPACE]["text_version"],))
        assert blocks.among(db, [free["sha256"]]) == {free["sha256"]}
        assert blocks.mode_of(db, "text_version", free[WORKSPACE]["text_version"]) == "blocked"
        assert db.in_transaction
        db.execute("ROLLBACK")
        assert blocks.among(db, [free["sha256"]]) == set() and not db.in_transaction
    finally:
        db.close()


def test_a_reading_that_fails_leaves_no_transaction_open(store):  # noqa: F811
    faults.emptied(database(store, WORKSPACE), "blocks", faults.TABLE_LEAF)
    db = opened_db(store, WORKSPACE)
    try:
        with pytest.raises(StoreError):
            blocks.among(db, [store.made["own_blocked"]["sha256"]])
        assert not db.in_transaction
    finally:
        db.close()


def test_a_reading_that_fails_inside_a_transaction_of_the_caller_leaves_that_transaction_open(store):  # noqa: F811
    """Damage SQLite itself reports (a row the index names and the table does not hold): the reading fails, and
    the caller's transaction is still its own to end."""
    version = store.made["own_blocked"][WORKSPACE]["text_version"]
    faults.emptied(database(store, WORKSPACE), "blocks", faults.TABLE_LEAF)
    db = opened_db(store, WORKSPACE)
    try:
        db.execute("BEGIN")
        with pytest.raises(sqlite3.DatabaseError):
            blocks.mode_of(db, "text_version", version)
        assert db.in_transaction
        db.execute("ROLLBACK")
        assert not db.in_transaction
    finally:
        db.close()


# -- the twin: another text version of the same original with the same text -------------------------------------

@pytest.mark.parametrize("delete", [False, True], ids=["blocked", "deleted"])
def test_the_twin_of_a_blocked_text_version_stays_closed_when_the_unique_key_lacks_it(root, delete):  # noqa: F811
    """Two text versions of one original with the same text. One is blocked or deleted; the other is found
    blocked through the unique key of ``text_versions``. With that key's index reading as empty the lookup
    finds no twin; the counter-reading does, the two differ, and the text is not read through the other row."""
    made = both_forms(root)
    made.knowledge.block("text_version", made.new, reason="privacy", actor="jutta", delete=delete)
    assert made.knowledge.text_version(made.old)["blocked"] == "blocked"
    with pytest.raises(KnowledgeError, match="blocked"):
        made.knowledge.read_text(made.old)
    path = made.knowledge.path
    db = sqlite3.connect(path)
    try:
        assert db.execute(blocks.TWIN, (made.old,)).fetchone() is not None
    finally:
        db.close()
    faults.emptied(path, faults.key_of(path, "text_versions"), faults.INDEX_LEAF)
    db = sqlite3.connect(path, isolation_level=None)
    try:
        assert db.execute(blocks.TWIN, (made.old,)).fetchone() is None, "the fault does not hide the twin"
        assert db.execute(blocks.TWIN_BY_TABLE, (made.old,)).fetchone() is not None
        with pytest.raises(StoreError) as refused:
            blocks.twin_blocked(db, made.old)
        assert refused.value.code == "store_unavailable"
    finally:
        db.close()
    for way in (lambda: made.knowledge.read_text(made.old), lambda: made.knowledge.text_version(made.old)):
        with pytest.raises(REFUSALS):
            way()


def test_a_twin_the_indexes_name_and_the_table_of_blocks_does_not_is_refused(root):  # noqa: F811
    """The other direction: the table of the blocks reads as empty while its index still names the block of the
    twin. The lookup by the indexes finds the twin blocked, the counter-reading finds nothing; refused."""
    made = both_forms(root)
    made.knowledge.block("text_version", made.new, reason="privacy", actor="jutta")
    path = made.knowledge.path
    faults.emptied(path, "blocks", faults.TABLE_LEAF)
    db = sqlite3.connect(path, isolation_level=None)
    try:
        assert db.execute(blocks.TWIN, (made.old,)).fetchone() is not None
        assert db.execute(blocks.TWIN_BY_TABLE, (made.old,)).fetchone() is None
        with pytest.raises(StoreError) as refused:
            blocks.twin_blocked(db, made.old)
        assert refused.value.code == "store_unavailable" and not db.in_transaction
    finally:
        db.close()
    with pytest.raises(REFUSALS):
        made.knowledge.read_text(made.old)


@pytest.mark.parametrize("delete", [False, True], ids=["blocked", "deleted"])
def test_the_twin_stays_closed_when_the_row_of_the_blocked_text_version_is_gone(root, delete):  # noqa: F811
    """Missing data a block refers to, at the twin lookup (found by the independent review of ``c3e4d9a``): the
    row of the blocked or deleted text version is gone from ``text_versions``, table and indexes alike, and its
    block is still there. Whether the remaining text version is its twin cannot be said any more: both lookups
    find no twin and agree, and the text was read. Refused, as the key lookup of the same database refuses."""
    made = both_forms(root)
    made.knowledge.block("text_version", made.new, reason="privacy", actor="jutta", delete=delete)
    db = sqlite3.connect(made.knowledge.path, isolation_level=None)
    try:
        db.execute("PRAGMA foreign_keys=OFF")
        for (trigger,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'trigger' "
                                     "AND tbl_name = 'text_versions'").fetchall():
            db.execute(f"DROP TRIGGER {trigger}")
        assert db.execute("DELETE FROM text_versions WHERE id = ?", (made.new,)).rowcount == 1
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert db.execute(blocks.TWIN, (made.old,)).fetchone() is None
        assert db.execute(blocks.TWIN_BY_TABLE, (made.old,)).fetchall() == [(None,)]
        with pytest.raises(StoreError, match="not there") as refused:
            blocks.twin_blocked(db, made.old)
        assert refused.value.code == "store_unavailable" and not db.in_transaction
    finally:
        db.close()
    for way in (lambda: made.knowledge.read_text(made.old), lambda: made.knowledge.text_version(made.old),
                lambda: made.knowledge.text_versions_of(made.page.sha256)):
        with pytest.raises(StoreError) as refused:
            way()
        assert refused.value.code == "store_unavailable"


def test_only_a_text_version_of_the_same_original_with_the_same_text_is_a_twin(root):  # noqa: F811
    """Both conditions of the twin, in both readings: a blocked text version of the same original with another
    text, and one with the same text of another original, are no twins. A sound store is not refused for them."""
    made = both_forms(root)
    db = sqlite3.connect(made.knowledge.path, isolation_level=None)
    try:
        db.execute("PRAGMA foreign_keys=OFF")
        columns = [row[1] for row in db.execute("PRAGMA table_info(text_versions)")]
        row = dict(zip(columns, db.execute("SELECT * FROM text_versions WHERE id = ?", (made.old,)).fetchone()))
        others = {}
        for name, change in (("another text", {"sha256": "1" * 64}),
                             ("another original", {"original_sha256": "2" * 64})):
            copy = {**row, **change, "id": None}
            if "uid" in copy:
                copy["uid"] = None
            others[name] = db.execute(f"INSERT INTO text_versions ({', '.join(copy)}) VALUES "
                                      f"({', '.join('?' * len(copy))})", list(copy.values())).lastrowid
    finally:
        db.close()
    for other in others.values():
        made.knowledge.block("text_version", other, reason="privacy", actor="jutta")
    db = sqlite3.connect(made.knowledge.path, isolation_level=None)
    try:
        assert db.execute("SELECT count(*) FROM blocks WHERE target_kind = 'text_version'").fetchone()[0] == 2
        for version in (made.old, made.new):
            assert db.execute(blocks.TWIN, (version,)).fetchone() is None
            assert db.execute(blocks.TWIN_BY_TABLE, (version,)).fetchall() == []
            assert blocks.twin_blocked(db, version) is False
    finally:
        db.close()
    assert made.knowledge.text_version(made.old)["blocked"] is None


def test_a_block_of_another_kind_with_the_number_of_the_twin_is_no_block_of_the_twin(root):  # noqa: F811
    """Only a block of a text version closes its twin, in both readings: a block of a claim that happens to
    carry the number of the other text version does not (the numbers of the kinds are counted apart)."""
    made = both_forms(root)
    made.knowledge.block("text_version", made.new, reason="privacy", actor="jutta")
    db = sqlite3.connect(made.knowledge.path, isolation_level=None)
    try:
        for (trigger,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'trigger' "
                                     "AND tbl_name = 'blocks'").fetchall():
            db.execute(f"DROP TRIGGER {trigger}")
        assert blocks.twin_blocked(db, made.old) is True
        assert db.execute("UPDATE blocks SET target_kind = 'claim' WHERE target_kind = 'text_version' "
                          "AND target_id = ?", (made.new,)).rowcount == 1
        assert db.execute(blocks.TWIN, (made.old,)).fetchone() is None
        assert db.execute(blocks.TWIN_BY_TABLE, (made.old,)).fetchall() == []
        assert blocks.twin_blocked(db, made.old) is False
    finally:
        db.close()


def test_a_text_version_without_a_blocked_twin_has_none_in_both_readings(root):  # noqa: F811
    made = both_forms(root)
    db = sqlite3.connect(made.knowledge.path, isolation_level=None)
    try:
        assert blocks.twin_blocked(db, made.old) is False and blocks.twin_blocked(db, made.new) is False
    finally:
        db.close()
    assert made.knowledge.text_version(made.old)["blocked"] is None and made.knowledge.read_text(made.old)


# -- the effort: by the number of blocks, and by nothing else ---------------------------------------------------

@pytest.fixture(scope="module")
def with_more_blocks(tmp_path_factory, prepared_grown):  # noqa: F811
    """The grown store twice more, the same holdings: with the text version of every second added original
    blocked, and of every one. {how many: (root, made)}."""
    stores = {}
    for name, blocked in (("zwoelf", EVERY_SECOND), ("vierundzwanzig", EVERY_ONE)):
        made_root = tmp_path_factory.mktemp(f"k3a-sperren-{name}") / "store"
        stores[blocked] = (made_root, build(made_root, ADDED, blocked))
    return stores


def blocks_in(s: Store) -> int:
    count = 0
    for scope in (WORKSPACE, "public"):
        db = sqlite3.connect(database(s, scope))
        try:
            count += db.execute("SELECT count(*) FROM blocks").fetchone()[0]
        finally:
            db.close()
    return count


SINGLE = [(check, scene) for check, (_, scenes) in CHECKS.items() for scene in scenes]


@pytest.mark.parametrize("check, scene", SINGLE, ids=[f"{check}:{scene}" for check, scene in SINGLE])
def test_the_effort_of_a_single_check_grows_by_the_same_amount_for_every_further_block(
        grown, with_more_blocks, tmp_path, monkeypatch, check, scene):  # noqa: F811
    """What the counter-readings cost: with the same originals, text versions, claims and shares, twelve more
    blocks and twelve more again add the same number of steps each time (a pass over the blocks, and nothing
    that grows faster), in every knowledge database the check reads."""
    stores = [grown]
    for blocked in (EVERY_SECOND, EVERY_ONE):
        template, made = with_more_blocks[blocked]
        copy = tmp_path / blocked.replace(" ", "-")
        shutil.copytree(template, copy)
        stores.append(Store(copy, made))
    assert [blocks_in(s) for s in stores] == [2, 2 + ADDED // 2, 2 + ADDED]
    none, some, every = (steps_of(monkeypatch, s, check, scene) for s in stores)
    assert none.keys() == some.keys() == every.keys()
    for name in none:
        first, second = some[name] - none[name], every[name] - some[name]
        assert first == second >= 0, f"{check}, {scene}, {name}: steps with 2, 14 and 26 blocks: " \
                                     f"{none[name]}, {some[name]}, {every[name]}"


def test_the_effort_of_both_readings_is_the_same_whatever_else_the_store_holds(store, grown, monkeypatch):  # noqa: F811
    """With the same blocks, ``ADDED`` more originals, text versions, claims and shares do not add to a key
    lookup, to the lookup of one target or to the twin lookup, counter-reading included: fewer steps than one
    for every added holding in each database (the bound of T3b), where a pass takes several for each."""
    counted = []
    for holdings in (store, grown):
        made = holdings.made
        with counting(monkeypatch, holdings.root, KNOWLEDGE_DATABASE) as steps:
            ctx = holdings.ctx(WORKSPACE)
            assert ctx.blocked_among([made["own_blocked"]["sha256"], made["public_free"]["sha256"]]) == {
                made["own_blocked"]["sha256"]}
            assert ctx.original_blocked(made["public_blocked"]["sha256"]) and ctx.blocked_among([]) == frozenset()
            db = opened_db(holdings, WORKSPACE)
            try:
                assert blocks.mode_of(db, "text_version", made["own_blocked"][WORKSPACE]["text_version"]) == "blocked"
                assert blocks.twin_blocked(db, made["own_free"][WORKSPACE]["text_version"]) is False
            finally:
                db.close()
        counted.append(sorted(steps.values()))
    assert len(counted[0]) == len(counted[1]) and min(counted[0]) > 0
    assert all(large - small < ADDED for small, large in zip(*counted)), f"steps (plain, grown store): {counted}"


# -- the exception of the plan tests is narrow -------------------------------------------------------------------

def _statement(sql: str, *plan: str) -> Statement:
    return Statement(KNOWLEDGE_DATABASE, sql, plan)


def test_only_the_named_counter_readings_may_go_through_the_blocks_and_through_nothing_else():
    """``whole_tables`` of the plan tests still reports every other pass: the table ``blocks`` in a statement
    that is not word for word a counter-reading, and any other large table in a counter-reading itself."""
    assert whole_tables([_statement(blocks.MODE_BY_TABLE, "SCAN blocks")]) == []
    assert whole_tables([_statement(blocks.ORIGINALS_BY_TABLE, "SCAN b",
                                    "SEARCH t USING INTEGER PRIMARY KEY (rowid=?)")]) == []
    # the same statement, were it to go through the text versions as well
    [found] = whole_tables([_statement(blocks.ORIGINALS_BY_TABLE, "SCAN b", "SCAN t")])
    assert "text_versions (large)" in found and "blocks (large)" not in found
    # a pass over the blocks by any other statement, also one that differs from a counter-reading by a word
    for sql in ("SELECT mode FROM blocks WHERE target_id = ?", blocks.MODE_BY_TABLE + " ",
                blocks.ORIGINALS_BY_TABLE.replace("'text_version'", "'claim'"),
                "SELECT count(*) FROM blocks NOT INDEXED"):
        [found] = whole_tables([_statement(sql, "SCAN blocks" if " b " not in sql else "SCAN b")])
        assert "blocks (large)" in found
    # and every other large table, in any statement
    for table in LARGE:
        if table != "blocks":
            [found] = whole_tables([_statement(f"SELECT 1 FROM {table}", f"SCAN {table}")])
            assert f"{table} (large)" in found
    assert not counter_reading(_statement(blocks.MODE_BY_TABLE, "SCAN blocks"), "text_versions")


def test_the_counter_readings_are_sent_by_the_single_checks_and_only_they_pass_the_blocks(
        store, monkeypatch):  # noqa: F811
    """On the product itself: a single check that asks for a block sends a counter-reading, and its only pass
    over a large table is that one over ``blocks``."""
    from k3a_plans import recording
    with recording(monkeypatch, store.root) as log:
        assert store.ctx(WORKSPACE).original_blocked(store.made["public_blocked"]["sha256"])
        assert store.knowledge(WORKSPACE).status(store.made["own_blocked"][WORKSPACE]["claim"])["usable"] is False
    passing = [(statement.sql, table) for statement in log for table, _ in statement.full_passes() if table in LARGE]
    assert passing and {table for _, table in passing} == {"blocks"}
    assert {sql for sql, _ in passing} <= set(blocks.COUNTER_READINGS)
    assert blocks.ORIGINALS_BY_TABLE in {sql for sql, _ in passing}
    assert whole_tables(log) == []
