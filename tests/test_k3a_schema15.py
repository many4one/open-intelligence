"""K3a (#198, version 2.1), acceptance test T2 (section 4.2, decision E-1): the schema step 14 → 15 of the
knowledge database.

The step adds the nine indexes of #198 section 3 („B-05, Indizes“) and nothing else: no table, no column, no
trigger and no row changes. ``knowledge migrate`` reports that nothing was lost, ``knowledge verify`` finds no
problem (also after the erasure step of K2 was run again, which sets the version back to 14), two processes
that open the database at the same moment make the step once, and whoever only reads a database that is still
at 14 refuses it and changes nothing (E-1): a read-only store, the shares of a workspace that is not migrated,
and the research over several workspaces.

The store at schema 14 is made by the product code itself, with the version held back while it is built
(``held_at_14``); no database file is kept in the repository. On the starting point ``e65bf29`` that store is
the current one, and every test here fails at its assertion about the step.
"""

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import hashlib
import multiprocessing
import shutil
import sqlite3

import pytest

import schema_children
from open_intelligence.acquisition.deletion import delete_original
from open_intelligence.cli_common import OK
from open_intelligence.data import sqlite_schema
from open_intelligence.data.releases import ResearchReleases
from open_intelligence.knowledge import cli as knowledge_cli, erasure, research, shared, store as knowledge_store
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore, table_digests
from protection_fixtures import AUTHORITY
from test_k3a_query_plans import KNOWLEDGE_DATABASE, LIBRARY, WORKSPACE, Store, build

SCOPES = (WORKSPACE, LIBRARY, "public")
# The nine lookups that get an index with schema 15 (#198 section 3): (table, columns of the index in order).
INDEXES = {("blocks", ("target_kind", "target_id")), ("text_releases", ("claim",)),
           ("verifications", ("evidence",)), ("claims", ("supersedes",)),
           ("text_versions", ("original_sha256",)), ("article_events", ("version",)),
           ("collection_events", ("version",)), ("shares", ("claim",)), ("claims", ("case_name",))}
SPAWN = multiprocessing.get_context("spawn")


@contextmanager
def held_at_14():
    """Within this block the knowledge store makes and expects schema version 14: every step of the product code
    up to 14 runs, none after it."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(knowledge_store, "SCHEMA_VERSION", 14)
        yield


def path_of(store: Store, scope: str):
    return store.ctx(scope).directory / KNOWLEDGE_DATABASE


def version_of(path) -> int:
    db = sqlite_schema.open_read_only(path)
    try:
        return sqlite_schema.version(db)
    finally:
        db.close()


def catalogue(path) -> set:
    """Everything the schema catalogue of a database holds: (type, name, table, statement)."""
    db = sqlite_schema.open_read_only(path)
    try:
        return set(db.execute("SELECT type, name, tbl_name, sql FROM sqlite_master").fetchall())
    finally:
        db.close()


def of_type(entries: set, *types: str) -> set:
    return {entry for entry in entries if entry[0] in types}


def made_indexes(path) -> list:
    """The indexes of a database that a ``CREATE INDEX`` made and that are neither unique nor partial, as
    (table, columns in order); as a list, so one that exists twice is seen."""
    db = sqlite_schema.open_read_only(path)
    try:
        found = []
        for (table,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall():
            for _, name, unique, origin, partial in db.execute(f'PRAGMA index_list("{table}")').fetchall():
                if origin == "c" and not unique and not partial:
                    found.append((table, tuple(r[2] for r in db.execute(f'PRAGMA index_info("{name}")'))))
        return found
    finally:
        db.close()


def with_the_nine(indexes_before: list) -> list:
    """The indexes a database has after the step: those it had, and each of the nine once."""
    return sorted([*indexes_before, *INDEXES])


def rows_of(path) -> dict:
    """Per table its columns, the number of rows, and the digests of every value and every uid."""
    return table_digests(path)["tables"]


def snapshot(directory) -> dict:
    """Every file below a directory with its content hash: what a reader must leave exactly as it was."""
    return {str(p.relative_to(directory)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(directory.rglob("*")) if p.is_file() and p.name != ".deletion.lock"}


def open_in_its_own_scope(store: Store, scope: str) -> None:
    """Open the knowledge database as every command and every request of its own scope does."""
    with store.knowledge(scope)._db():
        pass


@pytest.fixture(scope="module")
def prepared_at_14(tmp_path_factory):
    """The store of ``test_k3a_query_plans.build`` with every knowledge database at schema 14, a topic and a
    claim index of the workspace, and a research release over the two workspaces."""
    root = tmp_path_factory.mktemp("k3a-schema-14") / "store"
    with held_at_14():
        made = build(root)
        knowledge = KnowledgeStore(Store(root, made).ctx(WORKSPACE), AUTHORITY)
        topic = knowledge.add_topic("kostendeckel", title="Kostendeckel", actor="tester")
        knowledge.assign(topic, "claim", str(made["own_free"][WORKSPACE]["claim"]), actor="tester")
        knowledge.rebuild_claim_index()
    until = (datetime.now(timezone.utc) + timedelta(days=30)).date().isoformat()
    ResearchReleases(root).create([WORKSPACE, LIBRARY], purpose="Vergleich der Positionen zum Kostendeckel",
                                  valid_until=until, actor="tester", person="tester")
    return root, made


@pytest.fixture
def old(tmp_path, prepared_at_14) -> Store:
    """A copy of the store whose knowledge databases are at schema 14."""
    template, made = prepared_at_14
    root = tmp_path / "store"
    shutil.copytree(template, root)
    store = Store(root, made)
    assert [version_of(path_of(store, scope)) for scope in SCOPES] == [14, 14, 14]
    return store


@pytest.fixture(scope="module")
def fresh(tmp_path_factory) -> Store:
    """The same store made by the current code from nothing (only read here)."""
    root = tmp_path_factory.mktemp("k3a-schema-neu") / "store"
    return Store(root, build(root))


# -- the step: nine indexes, nothing else --------------------------------------------------------------

@pytest.mark.parametrize("scope", SCOPES)
def test_t2_the_step_to_15_adds_the_nine_indexes_and_changes_no_table_no_trigger_and_no_row(old, fresh, scope):
    path = path_of(old, scope)
    before, rows_before, indexes_before = catalogue(path), rows_of(path), made_indexes(path)
    open_in_its_own_scope(old, scope)
    after = catalogue(path)
    assert not set(indexes_before) & INDEXES, "none of the nine lookups has an index at schema 14"
    added = sorted(set(made_indexes(path)) - set(indexes_before))
    assert added == sorted(INDEXES), "the step makes exactly the nine indexes of #198 section 3"
    assert sorted(made_indexes(path)) == with_the_nine(indexes_before), "an index is gone, or exists twice"
    assert before - after == set(), "the step removed or changed an entry of the schema"
    assert {entry[0] for entry in after - before} == {"index"} and len(after - before) == len(INDEXES)
    assert of_type(after, "table", "trigger", "view") == of_type(before, "table", "trigger", "view")
    assert rows_of(path) == rows_before, "the step changed a column, a row, a value or a uid"
    assert version_of(path) == 15
    # an upgraded database has the schema of one the current code made from nothing
    assert after == catalogue(path_of(fresh, scope)) and version_of(path_of(fresh, scope)) == 15
    open_in_its_own_scope(old, scope)                 # opened again: nothing to do, nothing changes
    assert catalogue(path) == after and rows_of(path) == rows_before


# -- knowledge migrate, knowledge verify ----------------------------------------------------------------

@pytest.mark.parametrize("scope", SCOPES)
def test_t2_migrate_reports_the_step_and_that_nothing_was_lost(old, scope):
    path = path_of(old, scope)
    rows_before = rows_of(path)
    report = old.knowledge(scope).migrate()
    assert (report["from"], report["to"], report["problems"]) == (14, 15, [])
    assert report["rows"] == sum(table["rows"] for table in rows_before.values()) and rows_of(path) == rows_before
    again = old.knowledge(scope).migrate()
    assert (again["from"], again["to"], again["problems"]) == (15, 15, [])


def test_t2_the_command_line_migrates_a_workspace_and_says_that_nothing_was_lost(old, capsys):
    code = knowledge_cli.main(["migrate", "--actor", "tester", "--store", str(old.root), "--workspace", WORKSPACE])
    printed = capsys.readouterr().out
    assert code == 0 and "Schema 14 → 15" in printed and "nichts verloren" in printed
    assert version_of(path_of(old, WORKSPACE)) == 15
    assert version_of(path_of(old, LIBRARY)) == 14, "one step per scope: another workspace is not migrated with it"


def test_t2_verify_finds_no_problem_after_the_step_and_the_erasure_of_k2_works_as_before(old, capsys):
    indexes_before = made_indexes(path_of(old, WORKSPACE))
    for scope in SCOPES:
        assert old.knowledge(scope).migrate()["to"] == 15
        assert old.knowledge(scope).verify_store()["problems"] == [], scope
    code = knowledge_cli.main(["verify", "--actor", "tester", "--store", str(old.root), "--workspace", WORKSPACE])
    assert code == OK and "keine Probleme" in capsys.readouterr().out
    # K2 after the step: an original is deleted completely, and the check of the erasure records finds nothing
    item = old.made["own_free"]
    assert old.knowledge(WORKSPACE).status(item[WORKSPACE]["claim"])["usable"] is True
    result = delete_original(old.ctx(WORKSPACE), AUTHORITY, item["retrieval_id"], actor="tester")
    assert result.complete
    assert old.knowledge(WORKSPACE).status(item[WORKSPACE]["claim"])["usable"] is False
    assert old.knowledge(WORKSPACE).unfinished_deletions() == []
    assert old.knowledge(WORKSPACE).verify_store()["problems"] == []
    assert sorted(made_indexes(path_of(old, WORKSPACE))) == with_the_nine(indexes_before)


def test_t2_after_the_erasure_step_is_run_again_the_index_step_follows_and_changes_nothing(old):
    """``erasure.install`` is the repeatable step 13 → 14 (K2: it makes the triggers again as they must be) and
    leaves the version at 14. The step to 15 follows it at the next opening, on a database that has the
    indexes already."""
    path = path_of(old, WORKSPACE)
    indexes_before = made_indexes(path)
    open_in_its_own_scope(old, WORKSPACE)
    assert version_of(path) == 15
    after, rows_before = catalogue(path), rows_of(path)
    with sqlite3.connect(path) as db:
        erasure.install(db)
    assert version_of(path) == 14 and catalogue(path) == after
    with pytest.raises(KnowledgeError, match="not at the current schema version"):   # fail closed in between
        KnowledgeStore(old.ctx(WORKSPACE), AUTHORITY, read_only=True).claims()
    assert old.knowledge(WORKSPACE).verify_store()["problems"] == []     # opens it in its own scope
    assert version_of(path) == 15 and catalogue(path) == after and rows_of(path) == rows_before
    assert sorted(made_indexes(path)) == with_the_nine(indexes_before)


# -- two processes at the same moment --------------------------------------------------------------------

PROCESSES, ROUNDS = 2, 4


def test_t2_two_processes_that_open_the_database_at_the_same_moment_make_the_step_once(tmp_path, prepared_at_14):
    template, _ = prepared_at_14
    tasks, before = [], {}
    for attempt in range(ROUNDS):
        root = tmp_path / f"store-{attempt}"
        shutil.copytree(template, root)
        tasks.append((root, "knowledge", False))      # ``schema_children``: the knowledge store of ``fall``
        path = schema_children.path_of(root, "knowledge", False)
        assert version_of(path) == 14
        before[root] = (catalogue(path), rows_of(path), made_indexes(path))
    barrier, results = SPAWN.Barrier(PROCESSES), SPAWN.Queue()
    processes = [SPAWN.Process(target=schema_children.child, args=(tasks, barrier, results))
                 for _ in range(PROCESSES)]
    for process in processes:
        process.start()
    errors = [error for _ in processes for error in results.get(timeout=180)]
    for process in processes:
        process.join(30)
        assert process.exitcode == 0
    assert errors == []
    for root, kind, legacy in tasks:
        path = schema_children.path_of(root, kind, legacy)
        catalogue_before, rows_before, indexes_before = before[root]
        assert sorted(made_indexes(path)) == with_the_nine(indexes_before), "the nine indexes, each once"
        assert version_of(path) == 15
        assert of_type(catalogue(path), "table", "trigger") == of_type(catalogue_before, "table", "trigger")
        assert rows_of(path) == rows_before
        with sqlite3.connect(path) as db:
            assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert KnowledgeStore(schema_children._ctx(root, legacy, kind), AUTHORITY).verify_store()["problems"] == []


# -- E-1: whoever only reads a database at 14 refuses it and changes nothing ------------------------------

def test_t2_a_read_only_store_at_14_refuses_and_changes_nothing(old):
    directory = old.ctx(WORKSPACE).directory
    before = snapshot(directory)
    reader = KnowledgeStore(old.ctx(WORKSPACE), AUTHORITY, read_only=True)
    for read in (reader.claims, lambda: reader.status(old.made["own_free"][WORKSPACE]["claim"]),
                 lambda: reader.share_record(old.made["own_free"]["share"]["id"])):
        with pytest.raises(KnowledgeError, match="not at the current schema version"):
            read()
    assert snapshot(directory) == before and version_of(path_of(old, WORKSPACE)) == 14
    open_in_its_own_scope(old, WORKSPACE)             # the one step, in its own scope
    assert [claim["id"] for claim in reader.claims()]


def test_t2_a_share_of_a_workspace_that_is_not_migrated_is_unavailable_until_it_is(old):
    uid = old.made["own_free"]["share"]["uid"]
    directory = old.ctx(WORKSPACE).directory
    before = snapshot(directory)
    found = shared.standing(old.ctx(LIBRARY), AUTHORITY, [uid])[uid]
    assert (found["known"], found["status"], found["claim_uid"]) == (True, "unavailable", None)
    [item] = [i for i in shared.received(old.ctx(LIBRARY), AUTHORITY) if i["share"] == uid]
    assert (item["status"], item["claim"], item["evidence"]) == ("unavailable", None, [])
    assert snapshot(directory) == before, "reading a share changed the workspace that gave it"
    open_in_its_own_scope(old, WORKSPACE)
    assert shared.standing(old.ctx(LIBRARY), AUTHORITY, [uid])[uid]["status"] == "active"


@pytest.mark.parametrize("search", [{"query": "Kostendeckel"}, {"topic": "thema:kostendeckel"}])
def test_t2_the_research_over_several_workspaces_gives_nothing_of_one_that_is_not_migrated(old, search):
    """By words (the candidates of the claim index are each asked of the read-only store, which refuses) and by
    a topic (read in the database itself, which refuses as well): nothing of that workspace is shown."""
    def asked():
        report = research.claims(old.ctx(LIBRARY), AUTHORITY, search.get("query", ""), person="tester",
                                 topic=search.get("topic", ""))
        return next(p for p in report["parts"] if p["label"] == WORKSPACE), [
            r for r in report["results"] if r["scope_label"] == WORKSPACE]

    directory = old.ctx(WORKSPACE).directory
    before = snapshot(directory)
    part, results = asked()
    assert (part["results"], results) == (0, [])
    assert snapshot(directory) == before, "the research changed a workspace it only reads"
    open_in_its_own_scope(old, WORKSPACE)
    part, results = asked()
    assert not part["problem"] and part["results"] > 0 and len(results) == part["results"]
