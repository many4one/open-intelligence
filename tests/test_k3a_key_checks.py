"""K3a (#198 section 4.3), work package 3, step 3.1: the blocks of given originals, asked by their key.

``ScopeContext.blocked_among`` (``data.blocks``) answers for the originals it is asked about what
``blocked_originals`` answers for all: the same blocks (the scope's own and, for a workspace, the public area's),
the same failing closed. The single checks of the knowledge layer use it (``test_k3a_query_plans.py`` holds that
their effort no longer grows with the holdings); here that the two readings never disagree, and that the shares
addressed to a workspace asked by uid are those of the full reading.
"""

import pytest

from open_intelligence.data import blocks
from open_intelligence.data.original_store import StoreError
from test_k3a_query_plans import (LIBRARY, WORKSPACE, grown, prepared, prepared_grown, store)  # noqa: F401 - fixtures

UNKNOWN = "0" * 64


def everything(s) -> list[str]:
    return sorted({item["sha256"] for item in s.made.values() if isinstance(item, dict) and "sha256" in item})


@pytest.mark.parametrize("scope", [WORKSPACE, "public", LIBRARY])
def test_asked_by_key_the_blocks_are_those_of_the_full_reading(store, scope):  # noqa: F811
    ctx, all_of_them = store.ctx(scope), everything(store)
    full = ctx.blocked_originals()
    assert ctx.blocked_among(all_of_them + [UNKNOWN]) == full & set(all_of_them)
    for sha256 in all_of_them + [UNKNOWN]:
        assert ctx.original_blocked(sha256) is (sha256 in full)
        assert ctx.blocked_among([sha256]) == ({sha256} & full)
    assert ctx.blocked_among([]) == frozenset() and ctx.blocked_among(iter(all_of_them)) == full & set(all_of_them)


def test_a_block_of_the_public_area_holds_for_a_workspace_and_a_workspace_block_only_there(store):  # noqa: F811
    own, public = store.made["own_blocked"]["sha256"], store.made["public_blocked"]["sha256"]
    assert store.ctx(WORKSPACE).blocked_among([own, public]) == {own, public}
    assert store.ctx("public").blocked_among([own, public]) == {public}
    assert store.ctx(LIBRARY).blocked_among([own, public]) == {public}


def test_many_originals_are_asked_in_portions_and_nothing_is_lost(store, monkeypatch):  # noqa: F811
    monkeypatch.setattr(blocks, "PORTION", 2)
    ctx, all_of_them = store.ctx(WORKSPACE), everything(store)
    assert len(blocks.among_statements(all_of_them)) == (len(all_of_them) + 1) // 2
    assert ctx.blocked_among(all_of_them) == ctx.blocked_originals() & set(all_of_them)


@pytest.mark.parametrize("where", ["own", "public"])
def test_block_data_that_cannot_be_read_fails_closed_for_a_single_original_too(store, where):  # noqa: F811
    ctx = store.ctx(WORKSPACE)
    database = (ctx.directory if where == "own" else ctx.root) / blocks.KNOWLEDGE_DATABASE
    database.write_bytes(b"this is no database " * 300)
    for ask in (lambda: ctx.original_blocked(store.made["own_free"]["sha256"]),
                lambda: ctx.blocked_among([UNKNOWN]), ctx.blocked_originals,
                lambda: ctx.show_state(store.made["own_free"]["sha256"], (), authority=None)):
        try:
            answer = ask()
        except StoreError as error:
            assert error.code == "store_unavailable"
        else:
            assert answer == "unavailable"      # ``show_state`` says so instead of raising


def test_the_shares_addressed_to_a_workspace_asked_by_uid_are_those_of_the_full_reading(store):  # noqa: F811
    ctx = store.ctx(LIBRARY)
    full = ctx.shares_received()
    assert full, "the set-up gives the library shares"
    uids = [record["uid"] for _, record in full]
    assert [(w.workspace_id, r) for w, r in ctx.shares_received(uids)] == [(w.workspace_id, r) for w, r in full]
    one = ctx.shares_received([uids[0]])
    assert [r["uid"] for _, r in one] == [uids[0]] and one[0][1] == full[0][1]
    assert ctx.shares_received([]) == [] and ctx.shares_received(["no-such-uid", None, 7]) == []
    assert store.ctx(WORKSPACE).shares_received(uids) == []       # addressed to the library, not to the giver


# == after the independent interim review of 678f476 ====================================================

def _damage(store, where):  # noqa: F811
    ctx = store.ctx(LIBRARY)
    ((ctx.directory if where == "own" else ctx.root) / blocks.KNOWLEDGE_DATABASE).write_bytes(b"no database " * 500)
    return ctx


@pytest.mark.parametrize("where", ["own", "public"])
def test_nothing_asked_still_fails_closed_on_block_data_that_cannot_be_read(store, where):  # noqa: F811
    """A decision about a subject without any original read the blocks before and was refused when they could
    not be read (ADR-079); asking by key for no original must not let it through."""
    ctx = _damage(store, where)
    for nothing in ([], (), set(), iter(())):
        with pytest.raises(StoreError) as refused:
            ctx.blocked_among(nothing)
        assert refused.value.code == "store_unavailable"


def test_the_knowledge_store_asked_for_nothing_reads_the_public_area_too(store):  # noqa: F811
    from open_intelligence.knowledge.store import KnowledgeStore
    from test_k3a_query_plans import AUTHORITY
    knowledge = KnowledgeStore(store.ctx(LIBRARY), AUTHORITY)
    with knowledge._db() as db:
        assert knowledge._blocked_among(db, []) == set()
    _damage(store, "public")
    with knowledge._db() as db, pytest.raises(StoreError):
        knowledge._blocked_among(db, [])
    with knowledge._db() as db, pytest.raises(StoreError):
        knowledge._block(db, "text_version", 10 ** 9)       # no such text version: the blocks are read all the same


def test_block_data_that_cannot_be_read_gives_no_view_of_the_shares(store):  # noqa: F811
    """As before the key-based reading: the view raises, it does not list the shares as unavailable or changed;
    ``standing`` knows none of them."""
    from open_intelligence.knowledge import shared
    from test_k3a_query_plans import AUTHORITY
    ctx = store.ctx(LIBRARY)
    uids = [item["share"] for item in shared.received(ctx, AUTHORITY)]
    assert uids
    _damage(store, "public")
    with pytest.raises(StoreError) as refused:
        shared.received(ctx, AUTHORITY)
    assert refused.value.code == "store_unavailable"
    with pytest.raises(StoreError):
        shared.wording(ctx, AUTHORITY, uids)
    standing = shared.standing(ctx, AUTHORITY, uids)
    assert {(item["status"], item["known"]) for item in standing.values()} == {("unavailable", False)}


# == after the independent re-check of d4d5678 ============================================================

def _without_table(path, table):
    import sqlite3
    db = sqlite3.connect(path)
    try:
        db.execute("PRAGMA foreign_keys=OFF")
        db.execute(f"DROP TABLE {table}")
        db.commit()
    finally:
        db.close()


@pytest.mark.parametrize("table", ["blocks", "text_versions"])
@pytest.mark.parametrize("where", ["own", "public"])
def test_nothing_asked_fails_closed_also_when_only_a_table_of_the_block_data_is_gone(store, where, table):  # noqa: F811
    """The database opens, so only a statement that reads the block data notices: asked for no original, one is
    still run (as the full reading ran one)."""
    ctx = store.ctx(LIBRARY)
    _without_table((ctx.directory if where == "own" else ctx.root) / blocks.KNOWLEDGE_DATABASE, table)
    for ask in ([], [UNKNOWN]):
        with pytest.raises(StoreError) as refused:
            ctx.blocked_among(ask)
        assert refused.value.code == "store_unavailable"


def test_the_knowledge_store_asked_for_nothing_reads_its_own_block_data_too(store):  # noqa: F811
    import sqlite3
    from open_intelligence.knowledge.store import KnowledgeStore
    from test_k3a_query_plans import AUTHORITY
    knowledge = KnowledgeStore(store.ctx("public"), AUTHORITY)
    with knowledge._db() as db:
        assert knowledge._blocked_among(db, []) == set()
        db.execute("PRAGMA foreign_keys=OFF")
        db.execute("ALTER TABLE text_versions RENAME TO gone")        # in this connection only, never committed
        with pytest.raises(sqlite3.Error):
            knowledge._blocked_among(db, [])
        db.rollback()


def test_the_stand_in_for_no_original_is_never_an_answer(store):  # noqa: F811
    assert blocks.NO_ORIGINAL not in store.ctx(LIBRARY).blocked_among([])
    assert store.ctx(LIBRARY).blocked_among([blocks.NO_ORIGINAL]) == frozenset()


def test_a_share_asked_by_uid_is_given_to_its_target_alone(store):  # noqa: F811
    """Asked by uid the statement no longer names the target; a third workspace that knows the uids still gets
    no record and no standing."""
    from open_intelligence.data.scope import WorkspaceRegistry
    from open_intelligence.knowledge import shared
    from test_k3a_query_plans import AUTHORITY
    uids = [record["uid"] for _, record in store.ctx(LIBRARY).shares_received()]
    assert uids
    WorkspaceRegistry(store.root).create("dritte", actor="tester", purpose="open-source-research")
    third = store.ctx("dritte")
    assert third.shares_received() == [] and third.shares_received(uids) == []
    assert {(item["status"], item["known"]) for item in shared.standing(third, AUTHORITY, uids).values()} == {
        ("unavailable", False)}


# == several shares asked by their uids (the test the interim review missed) ============================

def test_several_shares_asked_by_uid_take_the_same_effort_whatever_else_is_shared(store, grown, monkeypatch):  # noqa: F811
    """Asked for the shares of the set-up's claims, the store with ``ADDED`` more shares to the same workspace gives
    as many records and takes no more steps: the statement finds them by the unique index on ``uid`` and
    does not walk the shares addressed to the workspace (as SQLite planned it from three uids on, while the
    statement also named the target)."""
    from k3a_plans import counting
    from test_k3a_query_plans import ADDED
    steps, records = [], []
    for holdings in (store, grown):
        ctx = holdings.ctx(LIBRARY)
        uids = sorted(item["share"]["uid"] for item in holdings.made.values()
                      if isinstance(item, dict) and "share" in item)
        assert len(uids) >= 3
        with counting(monkeypatch, holdings.root, "wissen.sqlite3") as counted:
            found = ctx.shares_received(uids)
        steps.append(sum(counted.values()))
        records.append([record for _, record in found])
        assert sorted(record["uid"] for record in records[-1]) == uids
        assert [r for _, r in ctx.shares_received() if r["uid"] in uids] == records[-1]      # the full reading
    assert len(grown.ctx(LIBRARY).shares_received()) >= len(store.ctx(LIBRARY).shares_received()) + ADDED
    assert len(records[0]) == len(records[1])
    assert steps[1] - steps[0] < ADDED, f"steps grow with the shares of the workspace: {steps}"
