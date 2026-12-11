"""K3a (#198 section 4.4), step 3.2: ``statuses(ids)``, and the reading of the blocks it rests on.

``KnowledgeStore.statuses`` gives the status of many claims by one rule (``status(id)`` is
``statuses([id])[id]``). Its claims are read in portions, each in **one** state of the database
(``data.blocks.Reading``): every block question is still read by the indexes and by the tables and refused
where the two differ, as in step 3.1, but the pass through the table ``blocks`` is made once for the portion and
not once per question.

Held here:

- a reading answers every question as the single functions of step 3.1 do, on sound databases and on every
  fault of ``tests/test_k3a_two_readings.py``: the same answer, or a refusal where they refuse;
- nothing of a reading is used outside the state it was read in: not after it was closed, not after its
  transaction ended, not across a change of its own connection, not from one portion to the next;
- ``statuses`` is ``status`` for each claim: no ids, unknown ids, ids named twice, blocked content, shares,
  damaged block data;
- what a reading costs: one pass through the blocks per portion and database, whatever the number of claims.
"""

import sqlite3

import pytest

import k3a_silent_faults as faults
from k3a_plans import counting, recording
from open_intelligence.data import blocks
from open_intelligence.data.original_store import StoreError
from open_intelligence.knowledge import store as store_module
from open_intelligence.knowledge.store import KnowledgeError
from test_k3a_query_plans import (ADDED, KNOWLEDGE_DATABASE, LARGE, LIBRARY, WORKSPACE, Store, grown,  # noqa: F401
                                  prepared, prepared_grown, store, whole_tables)
from test_k3a_schema16 import both_forms, root  # noqa: F401
from test_k3a_two_readings import (BROKEN_ROWS, FAULTS, PLACES, REFUSALS, blocks_in, damaged, database,  # noqa: F401
                                   opened_db, with_more_blocks)

SCOPES = (WORKSPACE, "public", LIBRARY)
REFUSED = "refused"


def answer(question):
    """What a block question gives: its answer, or ``REFUSED`` (``store_unavailable``, or what SQLite reports)."""
    try:
        return question()
    except StoreError as error:
        assert error.code == "store_unavailable"
        return REFUSED
    except sqlite3.DatabaseError:
        return REFUSED


def targets(db) -> dict:
    """Everything a block question can be asked for in this database: originals, text versions, and every
    target that has a block or could have one."""
    versions = [row[0] for row in db.execute("SELECT id FROM text_versions")]
    originals = sorted({row[0] for row in db.execute("SELECT original_sha256 FROM text_versions")}) + ["0" * 64]
    marked = {(row[0], row[1]) for row in db.execute("SELECT target_kind, target_id FROM blocks")}
    for kind, table in (("claim", "claims"), ("evidence", "evidence"), ("text_version", "text_versions")):
        marked |= {(kind, row[0]) for row in db.execute(f"SELECT id FROM {table}")}
    return {"versions": versions + [10 ** 9], "originals": originals, "marked": sorted(marked) + [("entry", 10 ** 9)]}


def asked_singly(path, asked: dict) -> dict:
    """Every question of ``asked`` through the single functions of step 3.1, each on its own."""
    db = sqlite3.connect(path, isolation_level=None)
    try:
        return _answers(db, asked)
    finally:
        db.close()


def asked_in_one_reading(path, asked: dict) -> dict:
    """The same questions in one reading. A reading that cannot be closed in order (SQLite reported damage to
    one of its questions) fails as a whole: none of its answers counts."""
    db = sqlite3.connect(path, isolation_level=None)
    try:
        try:
            with blocks.reading(db) as reading:
                found = _answers(reading, asked)
        except sqlite3.DatabaseError:
            found = dict.fromkeys(found, REFUSED)
        assert not db.in_transaction
        return found
    finally:
        db.close()


def _answers(db, asked: dict) -> dict:
    found = {"every": answer(lambda: blocks.every(db)), "none": answer(lambda: blocks.among(db, [])),
             "all at once": answer(lambda: blocks.among(db, asked["originals"]))}
    for sha256 in asked["originals"]:
        found["among", sha256] = answer(lambda: blocks.among(db, [sha256]))
    for kind, target in asked["marked"]:
        found["mode", kind, target] = answer(lambda: blocks.mode_of(db, kind, target))
    for version in asked["versions"]:
        found["twin", version] = answer(lambda: blocks.twin_blocked(db, version))
    return found


def all_targets(path) -> dict:
    db = sqlite3.connect(path)
    try:
        return targets(db)
    finally:
        db.close()


# -- a reading answers as the single functions do ---------------------------------------------------------------

@pytest.mark.parametrize("scope", SCOPES)
def test_a_reading_answers_every_question_of_a_sound_database_as_the_single_functions_do(store, scope):  # noqa: F811
    path = database(store, scope)
    asked = all_targets(path)
    singly, together = asked_singly(path, asked), asked_in_one_reading(path, asked)
    assert REFUSED not in singly.values() and together == singly
    if scope != LIBRARY:
        assert singly["every"] and "blocked" in singly.values(), "the store of the test holds blocks"


@pytest.mark.parametrize("place", ["own block", "public block, asked in the public area"])
@pytest.mark.parametrize("fault", list(FAULTS))
def test_a_reading_answers_or_refuses_on_a_damaged_database_as_the_single_functions_do(store, fault, place):  # noqa: F811
    """The faults of step 3.1 (an index that lacks or misnames an entry, an index or a table that reads as
    empty): question by question, the reading gives the answer of the single function or refuses where that one
    refuses. Never an answer where the single function refuses, never another answer."""
    where = PLACES[place][0]
    path = database(store, where)
    asked = all_targets(path)
    sound = asked_singly(path, asked)
    damaged(store, fault, place)
    singly, together = asked_singly(path, asked), asked_in_one_reading(path, asked)
    assert REFUSED in singly.values(), "the fault is one the single functions notice"
    differing = {question: (singly[question], together[question]) for question in singly
                 if singly[question] != together[question]}
    if "the table blocks reads as empty" in fault:
        # SQLite itself reports this damage, and after that the reading cannot be closed in order: it fails as
        # a whole, also for the questions a single function still answers.
        assert set(together.values()) == {REFUSED}
    else:
        assert not differing, f"(single function, reading): {differing}"
    # and no question about the blocked text version or its original is answered „free“ by either
    version = store.made[PLACES[place][2]][where]["text_version"]
    sha256 = store.made[PLACES[place][2]]["sha256"]
    for question in (("mode", "text_version", version), ("among", sha256)):
        assert together[question] in (REFUSED, sound[question]) and sound[question]


def test_a_reading_refuses_a_block_whose_text_version_is_gone_as_the_single_functions_do(root):  # noqa: F811
    """The state of finding B1 of step 3.1: the row of a blocked text version is gone, its block is there."""
    made = both_forms(root)
    made.knowledge.block("text_version", made.new, reason="privacy", actor="jutta")
    asked = all_targets(made.knowledge.path)
    db = sqlite3.connect(made.knowledge.path, isolation_level=None)
    try:
        db.execute("PRAGMA foreign_keys=OFF")
        for (trigger,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'trigger' "
                                     "AND tbl_name = 'text_versions'").fetchall():
            db.execute(f"DROP TRIGGER {trigger}")
        assert db.execute("DELETE FROM text_versions WHERE id = ?", (made.new,)).rowcount == 1
    finally:
        db.close()
    singly, together = asked_singly(made.knowledge.path, asked), asked_in_one_reading(made.knowledge.path, asked)
    assert together == singly and singly["twin", made.old] == REFUSED and singly["every"] == REFUSED
    assert singly["mode", "text_version", made.new] == "blocked"


@pytest.mark.parametrize("delete", [False, True], ids=["blocked", "deleted"])
def test_a_reading_finds_the_twin_and_refuses_where_the_unique_key_lacks_it(root, delete):  # noqa: F811
    made = both_forms(root)
    made.knowledge.block("text_version", made.new, reason="privacy", actor="jutta", delete=delete)
    path = made.knowledge.path
    asked = all_targets(path)
    singly, together = asked_singly(path, asked), asked_in_one_reading(path, asked)
    assert together == singly and singly["twin", made.old] is True and singly["twin", made.new] is False
    faults.emptied(path, faults.key_of(path, "text_versions"), faults.INDEX_LEAF)
    singly, together = asked_singly(path, asked), asked_in_one_reading(path, asked)
    assert together == singly and singly["twin", made.old] == REFUSED


def test_a_reading_takes_the_latest_block_of_a_target_and_tells_the_kinds_apart(root):  # noqa: F811
    """Several blocks on one target (blocked, then deleted): the latest counts. A block of a claim with the
    number of a text version is no block of that text version, and none of its twin."""
    made = both_forms(root)
    made.knowledge.block("text_version", made.new, reason="privacy", actor="jutta")
    made.knowledge.block("text_version", made.new, reason="privacy", actor="jutta", delete=True)
    db = sqlite3.connect(made.knowledge.path, isolation_level=None)
    try:
        for (trigger,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'trigger' "
                                     "AND tbl_name = 'blocks'").fetchall():
            db.execute(f"DROP TRIGGER {trigger}")
        assert db.execute("SELECT count(*) FROM blocks WHERE target_id = ?", (made.new,)).fetchone()[0] == 2
        with blocks.reading(db) as reading:
            assert blocks.mode_of(reading, "text_version", made.new) == "deleted" == blocks.mode_of(
                db, "text_version", made.new)
            assert blocks.mode_of(reading, "text_version", str(made.new)) == "deleted"   # the text of the number
            assert blocks.mode_of(reading, "claim", made.new) is None and blocks.twin_blocked(reading, made.old)
        db.execute("UPDATE blocks SET target_kind = 'claim' WHERE target_kind = 'text_version'")
        with blocks.reading(db) as reading:
            assert blocks.mode_of(reading, "claim", made.new) == "deleted"
            assert blocks.mode_of(reading, "text_version", made.new) is None
            assert blocks.twin_blocked(reading, made.old) is False and blocks.every(reading) == set()
    finally:
        db.close()


# -- nothing of a reading outlives its state --------------------------------------------------------------------

def test_a_closed_reading_answers_nothing(store):  # noqa: F811
    made = store.made["own_blocked"]
    db = opened_db(store, WORKSPACE)
    try:
        with blocks.reading(db) as reading:
            assert blocks.among(reading, [made["sha256"]]) == {made["sha256"]}
        for question in (lambda: blocks.among(reading, [made["sha256"]]), lambda: blocks.every(reading),
                         lambda: blocks.mode_of(reading, "text_version", made[WORKSPACE]["text_version"]),
                         lambda: blocks.twin_blocked(reading, made[WORKSPACE]["text_version"]),
                         lambda: blocks.blocked_among_beside(reading, store.root, [made["sha256"]])):
            with pytest.raises(StoreError, match="has ended") as refused:
                question()
            assert refused.value.code == "store_unavailable"
        assert reading._rows is None and not db.in_transaction
    finally:
        db.close()


def test_a_reading_closed_inside_a_transaction_of_the_caller_answers_nothing(store):  # noqa: F811
    """The caller's transaction goes on after the reading; the reading's rows do not."""
    made = store.made["own_blocked"]
    db = opened_db(store, WORKSPACE)
    try:
        db.execute("BEGIN")
        with blocks.reading(db) as reading:
            assert blocks.every(reading) == {made["sha256"]}
        assert db.in_transaction and reading._rows is None
        for question in (lambda: blocks.every(reading), lambda: blocks.among(reading, []),
                         lambda: blocks.mode_of(reading, "text_version", made[WORKSPACE]["text_version"]),
                         lambda: blocks.twin_blocked(reading, made[WORKSPACE]["text_version"])):
            with pytest.raises(StoreError, match="has ended"):
                question()
        assert blocks.every(db) == {made["sha256"]}      # the connection itself answers as ever
        db.execute("ROLLBACK")
    finally:
        db.close()


def test_a_reading_whose_transaction_was_ended_answers_nothing(store):  # noqa: F811
    """The rows were read in a state that is over once the transaction is: no answer comes from them."""
    made = store.made["own_blocked"]
    db = opened_db(store, WORKSPACE)
    try:
        with pytest.raises(StoreError, match="has ended"):
            with blocks.reading(db) as reading:
                assert blocks.mode_of(reading, "text_version", made[WORKSPACE]["text_version"]) == "blocked"
                db.execute("ROLLBACK")
                blocks.mode_of(reading, "text_version", made[WORKSPACE]["text_version"])
        assert not db.in_transaction
    finally:
        db.close()


def test_a_block_the_same_connection_sets_during_a_reading_counts_at_once(store):  # noqa: F811
    """Inside a transaction of the caller: what this connection writes after the rows were read is read again."""
    free = store.made["own_free"]
    version = free[WORKSPACE]["text_version"]
    db = opened_db(store, WORKSPACE)
    try:
        db.execute("BEGIN IMMEDIATE")
        with blocks.reading(db) as reading:
            assert blocks.mode_of(reading, "text_version", version) is None
            assert blocks.among(reading, [free["sha256"]]) == set()
            db.execute("INSERT INTO blocks (target_kind, target_id, mode, reason, at, actor) "
                       "SELECT target_kind, ?, mode, reason, at, actor FROM blocks LIMIT 1", (version,))
            assert blocks.mode_of(reading, "text_version", version) == "blocked"
            assert blocks.among(reading, [free["sha256"]]) == {free["sha256"]}
        assert db.in_transaction, "the caller's transaction is left as it is"
        db.execute("ROLLBACK")
        assert blocks.mode_of(db, "text_version", version) is None
    finally:
        db.close()


def test_a_block_another_connection_sets_during_a_reading_is_in_no_answer_of_it_and_in_the_next(store):  # noqa: F811
    """One state for all questions of a reading: a block another connection tries to set meanwhile either waits
    for the reading (rollback journal: its commit is refused as busy) or is not seen; no question of the reading
    is answered from a mixture. The next reading sees what is committed then."""
    free = store.made["own_free"]
    version = free[WORKSPACE]["text_version"]
    db = opened_db(store, WORKSPACE)
    other = sqlite3.connect(database(store, WORKSPACE), timeout=0, isolation_level=None)
    insert = ("INSERT INTO blocks (target_kind, target_id, mode, reason, at, actor) "
              "SELECT target_kind, ?, mode, reason, at, actor FROM blocks LIMIT 1")
    try:
        with blocks.reading(db) as reading:
            assert blocks.among(reading, [free["sha256"]]) == set()
            try:
                other.execute(insert, (version,))
                committed = True
            except sqlite3.OperationalError as error:
                assert "locked" in str(error) or "busy" in str(error)
                committed = False
            assert blocks.mode_of(reading, "text_version", version) is None
            assert blocks.among(reading, [free["sha256"]]) == set() and blocks.every(reading) == {
                store.made["own_blocked"]["sha256"]}
        if not committed:
            other.execute(insert, (version,))      # the reading is closed: nothing holds the database any more
        with blocks.reading(db) as reading:
            assert blocks.mode_of(reading, "text_version", version) == "blocked"
            assert blocks.among(reading, [free["sha256"]]) == {free["sha256"]}
    finally:
        other.close()
        db.close()


def test_a_reading_that_fails_leaves_no_transaction_open(store):  # noqa: F811
    faults.unreadable(database(store, WORKSPACE), "blocks_target")
    db = opened_db(store, WORKSPACE)
    try:
        with pytest.raises((StoreError, sqlite3.DatabaseError)):
            with blocks.reading(db) as reading:
                blocks.every(reading)
        assert not db.in_transaction
    finally:
        db.close()


# -- the public area beside a workspace --------------------------------------------------------------------------

def test_inside_a_reading_the_public_area_is_opened_once_and_asked_both_ways(store, monkeypatch):  # noqa: F811
    public, own = store.made["public_blocked"]["sha256"], store.made["own_blocked"]["sha256"]
    db = opened_db(store, WORKSPACE)
    try:
        with recording(monkeypatch, store.root) as log:
            with blocks.reading(db) as reading:
                for _ in range(5):
                    assert blocks.blocked_among_beside(reading, store.root, [public, own]) == {public}
                    assert blocks.blocked_among_beside(reading, store.root, []) == set()
        sent = [statement.sql for statement in log if statement.database == KNOWLEDGE_DATABASE]
        assert sent.count(blocks.ROWS_BY_TABLE) == 1 and sent.count(blocks.COUNTED) == 1
        assert len([sql for sql in sent if "original_sha256 IN" in sql]) == 10, "the index is asked every time"
        # outside a reading it is the question of step 3.1
        assert blocks.blocked_among_beside(db, store.root, [public, own]) == {public} == blocks.blocked_among_in(
            store.root, [public, own])
    finally:
        db.close()


@pytest.mark.parametrize("fault", list(FAULTS))
def test_inside_a_reading_a_damaged_public_area_refuses_as_outside(store, fault):  # noqa: F811
    public = store.made["public_blocked"]["sha256"]
    damaged(store, fault, "public block, asked from the workspace")
    outside = answer(lambda: blocks.blocked_among_in(store.root, [public]))
    db = opened_db(store, WORKSPACE)
    try:
        with blocks.reading(db) as reading:
            inside = answer(lambda: blocks.blocked_among_beside(reading, store.root, [public]))
            nothing = answer(lambda: blocks.blocked_among_beside(reading, store.root, []))
    finally:
        db.close()
    assert inside == outside and inside in (REFUSED, {public})
    assert nothing == answer(lambda: blocks.blocked_among_in(store.root, []))


def test_inside_a_reading_a_public_area_that_cannot_be_opened_refuses_and_none_at_all_has_no_blocks(
        store, tmp_path):  # noqa: F811
    db = opened_db(store, WORKSPACE)
    try:
        with blocks.reading(db) as reading:
            assert blocks.blocked_among_beside(reading, tmp_path / "nichts", ["0" * 64]) == set()
        (store.root / KNOWLEDGE_DATABASE).unlink()
        (store.root / KNOWLEDGE_DATABASE).mkdir()
        with blocks.reading(db) as reading:
            for _ in range(2):
                with pytest.raises(StoreError) as refused:
                    blocks.blocked_among_beside(reading, store.root, [])
                assert refused.value.code == "store_unavailable" and str(store.root) not in str(refused.value)
    finally:
        db.close()


# -- the plans and the effort of a reading -----------------------------------------------------------------------

@pytest.mark.parametrize("statement, parameters", [(blocks.ROWS_BY_TABLE, ()), (blocks.OWN_BY_TABLE, (1,))])
def test_the_counter_reading_of_a_reading_names_no_index(store, statement, parameters):  # noqa: F811
    assert statement.count("NOT INDEXED") == statement.count("blocks") + statement.count("text_versions")
    for scope in (WORKSPACE, "public"):
        db = sqlite3.connect(database(store, scope))
        try:
            plan = [row[3] for row in db.execute("EXPLAIN QUERY PLAN " + statement, parameters)]
        finally:
            db.close()
        steps = [line for line in plan if line.startswith(("SCAN", "SEARCH"))]
        assert steps, plan
        for line in steps:
            by_rowid = "USING INTEGER PRIMARY KEY (rowid=?)" in line
            assert by_rowid or line.split()[:2] == ["SCAN", "b"], plan
            assert "INDEX" not in line.replace("INTEGER PRIMARY KEY", "") and "AUTOMATIC" not in line, plan
        assert not any("TEMP B-TREE" in line for line in plan), "the rows come in the order of the table"


def test_a_reading_goes_through_the_blocks_once_whatever_the_number_of_questions(store):  # noqa: F811
    class Counted(sqlite3.Connection):
        sent = None

        def execute(self, sql, parameters=(), /):
            self.sent.append(sql)
            return super().execute(sql, parameters)

    asked = all_targets(database(store, WORKSPACE))
    db = opened_db(store, WORKSPACE, Counted)
    db.sent = []
    try:
        with blocks.reading(db) as reading:
            for _ in range(3):
                _answers(reading, asked)
        assert db.sent.count(blocks.ROWS_BY_TABLE) == 1 == db.sent.count(blocks.COUNTED)
        assert not {blocks.ORIGINALS_BY_TABLE, blocks.MODE_BY_TABLE, blocks.TWIN_BY_TABLE} & set(db.sent)
        assert db.sent.count(blocks.MODE) == 3 * len(asked["marked"]), "the index reading is asked per question"
        assert db.sent.count(blocks.TWIN) == 3 * len(asked["versions"])
    finally:
        db.close()


# -- statuses: one rule with status ------------------------------------------------------------------------------

def claims_of(s: Store, scope: str) -> list[int]:
    db = sqlite3.connect(database(s, scope))
    try:
        return [row[0] for row in db.execute("SELECT id FROM claims ORDER BY id")]
    finally:
        db.close()


@pytest.mark.parametrize("scope", SCOPES)
def test_statuses_gives_for_every_claim_what_status_gives(store, scope):  # noqa: F811
    ids = claims_of(store, scope)
    singly = {claim: store.knowledge(scope).status(claim) for claim in ids}
    together = store.knowledge(scope).statuses(ids)
    assert together == singly and list(together) == ids
    if scope != LIBRARY:
        assert {status["usable"] for status in singly.values()} == {True, False}, "blocked and free claims"


def test_statuses_of_no_claim_of_unknown_ids_and_of_ids_named_twice(store):  # noqa: F811
    knowledge = store.knowledge(WORKSPACE)
    ids = claims_of(store, WORKSPACE)
    assert knowledge.statuses([]) == {} and knowledge.statuses(iter(())) == {}
    assert knowledge.statuses([10 ** 9, -1]) == {}
    found = knowledge.statuses([ids[1], 10 ** 9, ids[0], ids[1], ids[0]])
    assert list(found) == [ids[1], ids[0]] and found[ids[0]] == knowledge.status(ids[0])
    with pytest.raises(KnowledgeError, match="no claim"):
        knowledge.status(10 ** 9)
    with pytest.raises(KnowledgeError, match="no claim"):
        knowledge._status_now(10 ** 9)
    assert knowledge._status_now(ids[0]) == knowledge.status(ids[0])


def test_statuses_reads_the_block_data_also_for_no_claim(store):  # noqa: F811
    """Fail closed for the empty question too, as for one claim (the reading before every read asks the blocks)."""
    faults.unreadable(database(store, WORKSPACE), "blocks_target")
    for ids in ([], claims_of(store, WORKSPACE)[:1]):
        with pytest.raises(REFUSALS):
            store.knowledge(WORKSPACE).statuses(ids)


def test_statuses_and_the_lists_that_use_it_follow_a_block_at_the_next_call(store):  # noqa: F811
    """Nothing is kept between calls: a block set after one call holds in the next, for the same store object."""
    free = store.made["own_free"]
    claim, knowledge = free[WORKSPACE]["claim"], store.knowledge(WORKSPACE)
    assert knowledge.statuses([claim])[claim]["usable"] and [c["id"] for c in knowledge.usable_claims([claim])] == [claim]
    before = dict(vars(knowledge))
    store.knowledge(WORKSPACE).block("text_version", free[WORKSPACE]["text_version"], reason="privacy", actor="tester")
    assert not knowledge.statuses([claim])[claim]["usable"] and knowledge.usable_claims([claim]) == []
    assert claim not in {c["id"] for c in knowledge.usable_claims()}
    [listed] = [c for c in knowledge.claims() if c["id"] == claim]
    assert listed["text_hidden"] and listed["text"] is None
    # no attribute of the store holds a reading or anything read in one
    assert vars(knowledge).keys() == before.keys()
    assert not any(isinstance(value, blocks.Reading) for value in vars(knowledge).values())


def test_a_block_of_the_public_area_holds_in_the_statuses_of_a_workspace(store):  # noqa: F811
    free = store.made["public_free"]
    claim, knowledge = free[WORKSPACE]["claim"], store.knowledge(WORKSPACE)
    assert knowledge.statuses([claim])[claim]["usable"]
    store.knowledge("public").block("text_version", free["public"]["text_version"], reason="privacy", actor="tester")
    found = knowledge.statuses(claims_of(store, WORKSPACE))
    assert not found[claim]["usable"] and found == {c: store.knowledge(WORKSPACE).status(c) for c in found}


def test_statuses_follows_the_basis_of_a_claim_like_status(store):  # noqa: F811
    """Shares: a claim of the library on the basis of a share, while the share holds and after the shared claim
    lost its evidence to a block in the sharing workspace."""
    item = store.made["own_free"]
    library_store = store.knowledge(LIBRARY)
    made = library_store.add_claim("Eine eigene Einordnung auf Grundlage einer Teilung.", kind="einordnung",
                                   rendering="interpretation", actor="tester")
    library_store.add_basis(made, item["share"]["uid"], actor="tester")
    ids = claims_of(store, LIBRARY)
    before = store.knowledge(LIBRARY).statuses(ids)
    assert before == {claim: store.knowledge(LIBRARY).status(claim) for claim in ids}
    assert before[made]["basis"] == "ok" and before[made]["bases"]
    store.knowledge(WORKSPACE).block("text_version", item[WORKSPACE]["text_version"], reason="privacy", actor="tester")
    after = store.knowledge(LIBRARY).statuses(ids)
    assert after == {claim: store.knowledge(LIBRARY).status(claim) for claim in ids}
    assert after[made]["basis"] == "affected" and not after[made]["usable"]


# -- statuses on damaged block data ------------------------------------------------------------------------------

def outcome(question):
    try:
        return question()
    except REFUSALS:
        return REFUSED


@pytest.mark.parametrize("place", list(PLACES))
@pytest.mark.parametrize("fault", list(FAULTS))
def test_statuses_never_gives_a_claim_behind_a_hidden_block_as_usable(store, fault, place):  # noqa: F811
    """The faults of step 3.1, asked of the batch: the claim on the blocked original is not usable or the call is
    refused, alone and together with the free claims, in ``statuses``, ``usable_claims`` and ``claims``; and
    ``statuses`` is refused exactly where ``status`` of one of its claims is."""
    _, scope, key = PLACES[place]
    blocked = store.made[key][scope]["claim"]
    ids = claims_of(store, scope)
    damaged(store, fault, place)
    broken = BROKEN_ROWS if "the table text_versions" in fault else ()

    def asked(question):
        try:
            return outcome(question)
        except broken:
            return REFUSED

    for wanted in ([blocked], ids, list(reversed(ids))):
        found = asked(lambda: store.knowledge(scope).statuses(wanted))
        assert found == REFUSED or not found[blocked]["usable"], f"usable behind a block: {wanted}"
        singly = [asked(lambda: store.knowledge(scope).status(claim)) for claim in wanted]
        if found == REFUSED:
            assert REFUSED in singly, "statuses refuses where no single status does"
        else:
            assert found == dict(zip(wanted, singly))
        usable = asked(lambda: store.knowledge(scope).usable_claims(wanted))
        assert usable == REFUSED or blocked not in {claim["id"] for claim in usable}
    everything = asked(lambda: store.knowledge(scope).usable_claims())
    assert everything == REFUSED or blocked not in {claim["id"] for claim in everything}
    listed = asked(lambda: store.knowledge(scope).claims())
    assert listed == REFUSED or all(claim["text"] is None for claim in listed if claim["id"] == blocked)


def test_statuses_is_refused_as_a_whole_when_the_blocks_cannot_be_read_reliably(store):  # noqa: F811
    """No partial answer: with a block index that lacks an entry, the claims the fault does not touch are not
    answered either (the block data of the portion is one state, and it is not reliable)."""
    blocked = store.made["own_blocked"][WORKSPACE]
    faults.lacking(database(store, WORKSPACE), "blocks_target", "blocks", "target_kind, target_id",
                   f"target_kind = 'text_version' AND target_id = {blocked['text_version']}")
    with pytest.raises(StoreError) as refused:
        store.knowledge(WORKSPACE).statuses(claims_of(store, WORKSPACE))
    assert refused.value.code == "store_unavailable"
    for forbidden in (str(store.root), "SELECT", "Kostendeckel"):
        assert forbidden not in str(refused.value)


# -- portions: one state each, nothing carried over ---------------------------------------------------------------

def test_every_portion_is_read_in_a_state_of_its_own(store, monkeypatch):  # noqa: F811
    """With portions of one claim: a block committed after the first portion holds in the second (nothing of
    the first reading is used again), and both portions hold no transaction when they are done."""
    monkeypatch.setattr(store_module, "STATUS_PORTION", 1)
    free = store.made["own_free"]
    ids = claims_of(store, WORKSPACE)
    first = next(claim for claim in ids if claim != free[WORKSPACE]["claim"])
    knowledge = store.knowledge(WORKSPACE)
    rows, seen = knowledge._status_rows, []

    def watched(db, claim_id, present):
        assert isinstance(db, blocks.Reading) and db.in_transaction
        seen.append(db)
        return rows(db, claim_id, present)
    monkeypatch.setattr(knowledge, "_status_rows", watched)
    of = knowledge._status_of

    def then_block(claim_id, purpose, **read):
        if claim_id == first:    # the first portion is read and closed; now another store object blocks
            other = sqlite3.connect(database(store, WORKSPACE), timeout=0, isolation_level=None)
            try:
                other.execute("INSERT INTO blocks (target_kind, target_id, mode, reason, at, actor) "
                              "SELECT target_kind, ?, mode, reason, at, actor FROM blocks LIMIT 1",
                              (free[WORKSPACE]["text_version"],))
            finally:
                other.close()
        return of(claim_id, purpose, **read)
    monkeypatch.setattr(knowledge, "_status_of", then_block)
    found = knowledge._statuses_for([first, free[WORKSPACE]["claim"]], store_module.TEXT_RECHECK)
    assert len(seen) == 2 and seen[0] is not seen[1] and not seen[0]._open and not seen[1]._open
    assert found[free[WORKSPACE]["claim"]]["text_hidden"] and not found[free[WORKSPACE]["claim"]]["usable"]


def test_within_a_portion_a_writer_waits_and_after_the_call_nothing_is_held(store, monkeypatch):  # noqa: F811
    """The limit of the read transaction: while a portion is read, another connection cannot commit (rollback
    journal), so no block comes between two claims of the portion; when ``statuses`` returns, and when it is
    refused, the database is free at once."""
    ids = claims_of(store, WORKSPACE)
    knowledge = store.knowledge(WORKSPACE)
    rows, tried = knowledge._status_rows, []
    insert = ("INSERT INTO blocks (target_kind, target_id, mode, reason, at, actor) "
              "SELECT target_kind, ?, mode, reason, at, actor FROM blocks LIMIT 1")

    def write(target) -> bool:
        other = sqlite3.connect(database(store, WORKSPACE), timeout=0, isolation_level=None)
        try:
            other.execute(insert, (target,))
            return True
        except sqlite3.OperationalError:
            return False
        finally:
            other.close()

    def watched(db, claim_id, present):
        found = rows(db, claim_id, present)
        tried.append(write(10 ** 6 + claim_id))
        return found
    monkeypatch.setattr(knowledge, "_status_rows", watched)
    assert knowledge.statuses(ids).keys() == set(ids)
    assert tried and not any(tried), "a commit came between two claims of one portion"
    assert write(10 ** 6), "the database is still held after statuses returned"
    monkeypatch.setattr(knowledge, "_status_rows", rows)
    faults.lacking(database(store, WORKSPACE), "blocks_target", "blocks", "target_kind, target_id",
                   f"target_kind = 'text_version' AND target_id = {store.made['own_blocked'][WORKSPACE]['text_version']}")
    with pytest.raises(StoreError):
        knowledge.statuses(ids)
    assert write(10 ** 6 + 1), "the database is still held after statuses was refused"


# -- what statuses costs -------------------------------------------------------------------------------------------

def passes(log) -> dict:
    """{database: how often the counter-reading of a reading went through its blocks}."""
    found = {}
    for statement in log:
        if statement.sql == blocks.ROWS_BY_TABLE:
            found[statement.database] = found.get(statement.database, 0) + 1
    return found


def test_statuses_goes_through_the_blocks_once_per_portion_and_not_once_per_claim(store, grown, monkeypatch):  # noqa: F811
    """The counter-reading of the status rows: one pass per portion in the workspace's database and one in the
    public area's, for one claim and for all of them. (The reading before every read, ``_sweep``, asks the blocks
    once per call on its own, as before.)"""
    for holdings in (store, grown):
        ids = claims_of(holdings, WORKSPACE)
        counted = []
        for wanted in (ids[:1], ids):
            knowledge = holdings.knowledge(WORKSPACE)
            knowledge._sweep(wanted)
            with recording(monkeypatch, holdings.root) as log:
                assert knowledge._statuses_for(wanted, store_module.TEXT_RECHECK).keys() == set(wanted)
            counted.append(passes(log))
            assert whole_tables(log) == [], "no other large table is gone through"
            single = [s.sql for s in log if s.sql in (blocks.ORIGINALS_BY_TABLE, blocks.MODE_BY_TABLE,
                                                      blocks.TWIN_BY_TABLE)]
            assert not single, "a counter-reading per question inside the portion"
        assert len(ids) < store_module.STATUS_PORTION
        assert counted[0] == counted[1] and set(counted[0].values()) == {1} and len(counted[0]) == 2, counted
    monkeypatch.setattr(store_module, "STATUS_PORTION", 2)
    ids = claims_of(grown, WORKSPACE)
    knowledge = grown.knowledge(WORKSPACE)
    knowledge._sweep(ids)
    with recording(monkeypatch, grown.root) as log:
        knowledge._statuses_for(ids, store_module.TEXT_RECHECK)
    assert set(passes(log).values()) == {(len(ids) + 1) // 2}


def steps_of_statuses(monkeypatch, s: Store, ids, swept: bool = True) -> int:
    """The steps of SQLite for ``statuses(ids)``; ``swept=False``: for the status rows alone, without the
    reading before every read (``_sweep``, unchanged by this step, which asks the blocks on its own)."""
    knowledge = s.knowledge(WORKSPACE)
    if not swept:
        knowledge._sweep(ids)
    with counting(monkeypatch, s.root, KNOWLEDGE_DATABASE) as steps:
        found = knowledge.statuses(ids) if swept else knowledge._statuses_for(ids, store_module.TEXT_RECHECK)
    assert found.keys() == set(ids)
    return sum(steps.values())


def test_the_effort_of_statuses_grows_with_the_claims_asked_for_and_not_with_the_holdings(
        store, grown, monkeypatch):  # noqa: F811
    """Growing holdings, the same blocks: the four claims of the plain store cost the same in the store with
    ``ADDED`` more originals, text versions, claims and shares (the bound of T3b: fewer steps than one per added
    holding)."""
    ids = claims_of(store, WORKSPACE)
    assert set(ids) < set(claims_of(grown, WORKSPACE))
    small, large = steps_of_statuses(monkeypatch, store, ids), steps_of_statuses(monkeypatch, grown, ids)
    assert 0 <= large - small < ADDED, (small, large)


def test_the_effort_of_statuses_per_further_block_does_not_grow_with_the_number_of_claims(
        grown, with_more_blocks, tmp_path, monkeypatch):  # noqa: F811
    """Growing blocks, the same holdings: every further block adds the same number of steps to the status rows
    of one claim and of four (a pass per portion and database). Before, every block question of every claim
    paid for every block again. Counted for the status rows; the reading before every read is unchanged."""
    import shutil
    stores = [grown]
    for blocked in sorted(with_more_blocks, key=lambda name: len(with_more_blocks[name][1])):
        template, made = with_more_blocks[blocked]
        copy = tmp_path / blocked.replace(" ", "-")
        shutil.copytree(template, copy)
        stores.append(Store(copy, made))
    stores.sort(key=blocks_in)
    counted = [blocks_in(s) for s in stores]
    assert counted[0] < counted[1] < counted[2]
    four = [grown.made[key][WORKSPACE]["claim"] for key in ("own_blocked", "own_free", "public_blocked", "public_free")]
    per_block = {}
    for name, ids in (("one claim", four[1:2]), ("four claims", four)):
        steps = [steps_of_statuses(monkeypatch, s, ids, swept=False) for s in stores]
        first = (steps[1] - steps[0]) / (counted[1] - counted[0])
        second = (steps[2] - steps[1]) / (counted[2] - counted[1])
        assert first == second > 0, f"{name}: steps with {counted} blocks: {steps}"
        per_block[name] = first
    assert per_block["four claims"] == per_block["one claim"], per_block


# -- the entry points that list claims -----------------------------------------------------------------------------

def test_the_lists_of_claims_send_no_counter_reading_per_claim(grown, monkeypatch):  # noqa: F811
    """``claims()`` and ``usable_claims()`` of a workspace with ``ADDED`` more claims, once their evidence is up
    to date: a handful of passes through the blocks (per call and portion), far fewer than claims."""
    claims = len(claims_of(grown, WORKSPACE))
    assert claims > ADDED
    grown.knowledge(WORKSPACE).claims()     # the first reading records the new evidence states of the blocked ones
    for question in ("claims", "usable_claims"):
        with recording(monkeypatch, grown.root) as log:
            assert getattr(grown.knowledge(WORKSPACE), question)()
        sent = [s for s in log if any(table == "blocks" for table, _ in s.full_passes())]
        assert sent and len(sent) <= 8, f"{question}: {len(sent)} passes through the blocks for {claims} claims"
        assert {s.sql for s in sent} <= set(blocks.COUNTER_READINGS)
        # the list itself names every claim (one pass through ``claims``); nothing else is gone through
        assert {table for s in log for table, _ in s.full_passes() if table in LARGE} == {"blocks", "claims"}


# -- gaps the mutation run of step 3.2 left (10.12.2026) ----------------------------------------------------------

def _block_row(s: Store, scope: str, text_version: int) -> None:
    """A block of a text version written by another connection, past the store's own ``block`` (which would
    renew the evidence states itself)."""
    other = sqlite3.connect(database(s, scope), timeout=0, isolation_level=None)
    try:
        other.execute("INSERT INTO blocks (target_kind, target_id, mode, reason, at, actor) "
                      "VALUES ('text_version', ?, 'blocked', 'privacy', '2026-12-10T00:00:00+00:00', 'tester')",
                      (text_version,))
    finally:
        other.close()


def _states(s: Store, scope: str, claim: int) -> int:
    db = sqlite3.connect(database(s, scope))
    try:
        return db.execute("SELECT count(*) FROM evidence_states WHERE claim = ?", (claim,)).fetchone()[0]
    finally:
        db.close()


def test_inside_a_reading_the_block_of_a_text_version_also_asks_the_public_area(store):  # noqa: F811
    """``_block`` of a workspace's text version whose original the public area has blocked: the same answer
    inside a reading as outside one."""
    knowledge = store.knowledge(WORKSPACE)
    blocked, free = (store.made[key][WORKSPACE]["text_version"] for key in ("public_blocked", "public_free"))
    with knowledge._db() as db:
        outside = [knowledge._block(db, "text_version", target) for target in (blocked, free)]
    with knowledge._db() as connection, blocks.reading(connection) as db:
        inside = [knowledge._block(db, "text_version", target) for target in (blocked, free)]
    assert inside == outside == ["blocked", None]


def test_every_portion_of_claims_gets_its_new_evidence_state(store, monkeypatch):  # noqa: F811
    """With portions of one claim: two claims whose text versions were blocked past the store both get their
    new evidence state at the next reading, not only those of the first portion."""
    monkeypatch.setattr(store_module, "STATUS_PORTION", 1)
    claims = [store.made[key][WORKSPACE] for key in ("own_free", "public_free")]
    ids = sorted(item["claim"] for item in claims)
    before = [_states(store, WORKSPACE, claim) for claim in ids]
    for item in claims:
        _block_row(store, WORKSPACE, item["text_version"])
    store.knowledge(WORKSPACE)._sweep_blocks(ids)
    assert [_states(store, WORKSPACE, claim) for claim in ids] == [number + 1 for number in before]


@pytest.mark.parametrize("portion", [1, 2, 200])
def test_the_lists_name_every_claim_whatever_the_size_of_a_portion(store, monkeypatch, portion):  # noqa: F811
    ids = claims_of(store, WORKSPACE)
    assert len(ids) > 2
    whole = store.knowledge(WORKSPACE).claims()
    usable = store.knowledge(WORKSPACE).usable_claims()
    monkeypatch.setattr(store_module, "STATUS_PORTION", portion)
    knowledge = store.knowledge(WORKSPACE)
    assert [claim["id"] for claim in knowledge.claims()] == ids and knowledge.claims() == whole
    assert knowledge.usable_claims() == usable == knowledge.usable_claims(ids)
    assert knowledge.statuses(ids) == {claim: knowledge.status(claim) for claim in ids}


def test_usable_claims_are_exactly_the_claims_whose_status_is_usable(store):  # noqa: F811
    """Also a claim that is shown but not usable (no decision yet) is left out, and an unknown id is skipped."""
    knowledge = store.knowledge(WORKSPACE)
    open_claim = knowledge.add_claim("Eine Aussage ohne Beleg und ohne Entscheidung.", kind="einordnung",
                                     rendering="interpretation", actor="tester")
    ids = claims_of(store, WORKSPACE)
    statuses = knowledge.statuses(ids)
    [shown] = [claim for claim in knowledge.claims() if claim["id"] == open_claim]
    assert shown["text"] and not shown["hidden"] and not shown["text_hidden"] and not statuses[open_claim]["usable"]
    wanted = [claim for claim in ids if statuses[claim]["usable"]]
    assert wanted and len(wanted) < len(ids)
    for found in (knowledge.usable_claims(), knowledge.usable_claims(ids),
                  knowledge.usable_claims([10 ** 9, *ids, -1, *ids])):
        assert [claim["id"] for claim in found] == wanted
        assert all(claim["status"] == statuses[claim["id"]] and claim["text"] for claim in found)
    assert knowledge.usable_claims([]) == [] and knowledge.usable_claims([10 ** 9]) == []


def test_usable_claims_never_gives_a_hidden_row_whatever_the_status_read_after_it_says(store, monkeypatch):  # noqa: F811
    """The rows and the statuses are read in states of their own. A row read as hidden is left out on its own
    account, so a status read later cannot bring a row without its text into the answer."""
    knowledge = store.knowledge(WORKSPACE)
    ids = claims_of(store, WORKSPACE)
    hidden = {claim["id"] for claim in knowledge.claims() if claim["text_hidden"]}
    assert hidden and hidden != set(ids)
    statuses = knowledge.statuses

    def all_usable(asked):
        return {claim: {**status, "usable": True} for claim, status in statuses(asked).items()}
    monkeypatch.setattr(knowledge, "statuses", all_usable)
    for found in (knowledge.usable_claims(), knowledge.usable_claims(ids)):
        assert {claim["id"] for claim in found} == set(ids) - hidden
        assert all(claim["text"] is not None for claim in found)


def test_usable_claims_of_named_ids_brings_the_evidence_of_all_of_them_up_to_date_first(store, monkeypatch):  # noqa: F811
    """As before step 3.2: every named claim is swept (also one whose text is hidden) before a row is read."""
    knowledge = store.knowledge(WORKSPACE)
    ids = claims_of(store, WORKSPACE)
    events, sweep, row = [], knowledge._sweep, knowledge._claim_row
    monkeypatch.setattr(knowledge, "_sweep", lambda claims: (events.append(("sweep", list(claims))), sweep(claims))[1])
    monkeypatch.setattr(knowledge, "_claim_row",
                        lambda db, claim, present=None: (events.append(("row", claim)), row(db, claim, present))[1])
    knowledge.usable_claims([*ids, 10 ** 9, ids[0]])
    assert events[0] == ("sweep", [*ids, 10 ** 9])
    assert [claim for kind, claim in events if kind == "row"][:len(ids)] == ids
