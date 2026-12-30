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

Since schema 16 (identity of text versions, ``test_k3a_schema16``) the step to 15 is no longer the last one. What
is said here about the step to 15 itself (nine indexes, nothing else) is shown with the store held at 15
(``held_at_15``); where 15 stood for "the current version", ``SCHEMA_VERSION`` stands now, and the one opening
then makes both steps. What the step to 16 changes on purpose (the table ``text_versions`` and its trigger
``text_versions_never_replaced``, six new columns that are NULL) is left out of the comparisons of "nothing
changed" here by ``kept`` and ``unchanged_but_16``; that it changes nothing else is the subject of
``test_k3a_schema16``.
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
from open_intelligence.knowledge.store import SCHEMA_VERSION, KnowledgeError, KnowledgeStore, table_digests
from protection_fixtures import AUTHORITY
from test_k3a_query_plans import KNOWLEDGE_DATABASE, LIBRARY, WORKSPACE, Store, build

SCOPES = (WORKSPACE, LIBRARY, "public")
# The nine lookups that get an index with schema 15 (#198 section 3): (table, columns of the index in order).
INDEXES = {("blocks", ("target_kind", "target_id")), ("text_releases", ("claim",)),
           ("verifications", ("evidence",)), ("claims", ("supersedes",)),
           ("text_versions", ("original_sha256",)), ("article_events", ("version",)),
           ("collection_events", ("version",)), ("shares", ("claim",)), ("claims", ("case_name",))}
SPAWN = multiprocessing.get_context("spawn")


# The trigger of ``text_versions`` whose wording follows the unique key, as it was up to schema 15 (copied from a
# database of commit 028ff8a). The current code words it with the key of schema 16 already when it makes the
# earlier steps; a store that is to stand for one made before gets the earlier wording back.
NEVER_REPLACED_BEFORE_16 = (
    "CREATE TRIGGER text_versions_never_replaced BEFORE INSERT ON text_versions WHEN EXISTS (SELECT 1 FROM "
    "text_versions WHERE id = NEW.id) OR EXISTS (SELECT 1 FROM text_versions WHERE sha256 = NEW.sha256 AND "
    "original_sha256 = NEW.original_sha256 AND pointer = NEW.pointer) OR EXISTS (SELECT 1 FROM text_versions WHERE "
    "uid = NEW.uid)\nBEGIN SELECT RAISE(ABORT, 'a stored row is never replaced'); END")
CHANGED_BY_16 = {("table", "text_versions"), ("trigger", "text_versions_never_replaced")}
# What the second part of the step to 16 adds (the table of failed text extractions; ``test_k3a_text_failures``).
TABLES_ADDED_BY_16 = {"text_failures"}
ADDED_BY_16 = {("table", "text_failures"), ("index", "sqlite_autoindex_text_failures_1"),
               ("trigger", "text_failures_not_beside_a_text_version"), ("trigger", "text_failures_key_kept"),
               ("trigger", "text_versions_end_failure")}

# What the step to 17 adds (#204: the marks of wordings; ``test_wording_marks``): two tables derived from the
# texts, their indexes and the triggers that keep them true. ``table_digests`` leaves the two tables out.
ADDED_BY_17 = {("table", "wording_marks"), ("table", "wording_marks_procedure"),
               ("index", "sqlite_autoindex_wording_marks_1"), ("index", "wording_marks_mark"),
               ("index", "wording_marks_pending"),
               ("trigger", "claims_mark_new"), ("trigger", "claims_mark_changed"), ("trigger", "claims_mark_gone"),
               ("trigger", "evidence_mark_new"), ("trigger", "evidence_mark_changed"),
               ("trigger", "evidence_mark_gone")}
# What the step to 18 adds (#207, owner decision 5: ended replacements; ``test_p6_rueckweg``): one table, empty after
# the step, with its unique keys and triggers.
TABLES_ADDED_BY_18 = {"supersession_ends"}
ADDED_BY_18 = {("table", "supersession_ends"), ("index", "sqlite_autoindex_supersession_ends_1"),
               ("index", "supersession_ends_uid"), ("trigger", "supersession_ends_uid_checked"),
               ("trigger", "supersession_ends_never_replaced"), ("trigger", "supersession_ends_uid_given"),
               ("trigger", "supersession_ends_uid_kept"), ("trigger", "supersession_ends_of_a_correction"),
               ("trigger", "supersession_ends_fixed"), ("trigger", "supersession_ends_kept")}


@contextmanager
def held_at(version: int):
    """Within this block the knowledge store makes and expects this schema version: every step of the product code
    up to it runs, none after it, and a text version is written with the columns it had before schema 16."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(knowledge_store, "SCHEMA_VERSION", version)
        patch.setattr(knowledge_store, "DIAGNOSTIC_COLUMNS", ())
        yield


def held_at_14():
    """Within this block the knowledge store makes and expects schema version 14: every step of the product code
    up to 14 runs, none after it."""
    return held_at(14)


def held_at_15():
    """The same for 15: the step to 15 runs, the step to 16 does not."""
    return held_at(15)


def as_before_16(path) -> None:
    """Give a database made by the current code with the version held back the trigger wording of its time."""
    with sqlite3.connect(path) as db:
        if db.execute("SELECT sql FROM sqlite_master WHERE name = 'text_versions_never_replaced'").fetchone()[0] \
                != NEVER_REPLACED_BEFORE_16:
            db.execute("DROP TRIGGER text_versions_never_replaced")
            db.execute(NEVER_REPLACED_BEFORE_16)


def unchanged_but_16(entries: set) -> set:
    """The entries of a schema catalogue without the two the step to 16 words anew and without those it adds."""
    return {entry for entry in entries if (entry[0], entry[1]) not in CHANGED_BY_16 | ADDED_BY_16 | ADDED_BY_17 | ADDED_BY_18}


def kept(path, rows_before: dict) -> bool:
    """Whether every table still has every row with every value and uid it had (``rows_before``: ``rows_of``),
    looked at in the columns it had then; columns a later step added are not compared."""
    now = table_digests(path, {name: table["columns"] for name, table in rows_before.items()})["tables"]
    added = {name: now.pop(name) for name in TABLES_ADDED_BY_16 | TABLES_ADDED_BY_18
             if name in now and name not in rows_before}
    return set(now) == set(rows_before) and all(table["rows"] == 0 for table in added.values()) and all(
        (now[name]["rows"], now[name]["content"], now[name]["uids"]) == (table["rows"], table["content"], table["uids"])
        for name, table in rows_before.items())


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
    (table, columns in order); as a list, so one that exists twice is seen. The tables the step to 17 adds are
    not looked at: their indexes are that step's own (``ADDED_BY_17``)."""
    db = sqlite_schema.open_read_only(path)
    try:
        found = []
        for (table,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall():
            if ("table", table) in ADDED_BY_17:
                continue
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
    for scope in SCOPES:
        as_before_16(path_of(Store(root, made), scope))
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
    with held_at_15():                                # the step to 15 alone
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
        open_in_its_own_scope(old, scope)             # opened again: nothing to do, nothing changes
        assert catalogue(path) == after and rows_of(path) == rows_before
    # and on to the current version: an upgraded database has the schema of one the current code made from nothing
    open_in_its_own_scope(old, scope)
    assert version_of(path) == SCHEMA_VERSION and version_of(path_of(fresh, scope)) == SCHEMA_VERSION
    assert catalogue(path) == catalogue(path_of(fresh, scope))
    assert unchanged_but_16(catalogue(path)) == unchanged_but_16(after), "a later step changed more than its own"
    assert sorted(made_indexes(path)) == with_the_nine(indexes_before) and kept(path, rows_before)


# -- knowledge migrate, knowledge verify ----------------------------------------------------------------

@pytest.mark.parametrize("scope", SCOPES)
def test_t2_migrate_reports_the_step_and_that_nothing_was_lost(old, scope):
    path = path_of(old, scope)
    rows_before = rows_of(path)
    report = old.knowledge(scope).migrate()
    assert (report["from"], report["to"], report["problems"]) == (14, SCHEMA_VERSION, [])
    assert report["rows"] == sum(table["rows"] for table in rows_before.values()) and kept(path, rows_before)
    again = old.knowledge(scope).migrate()
    assert (again["from"], again["to"], again["problems"]) == (SCHEMA_VERSION, SCHEMA_VERSION, [])


def test_t2_the_command_line_migrates_a_workspace_and_says_that_nothing_was_lost(old, capsys):
    code = knowledge_cli.main(["migrate", "--actor", "tester", "--store", str(old.root), "--workspace", WORKSPACE])
    printed = capsys.readouterr().out
    assert code == 0 and f"Schema 14 → {SCHEMA_VERSION}" in printed and "nichts verloren" in printed
    assert version_of(path_of(old, WORKSPACE)) == SCHEMA_VERSION
    assert version_of(path_of(old, LIBRARY)) == 14, "one step per scope: another workspace is not migrated with it"


def test_t2_verify_finds_no_problem_after_the_step_and_the_erasure_of_k2_works_as_before(old, capsys):
    indexes_before = made_indexes(path_of(old, WORKSPACE))
    for scope in SCOPES:
        assert old.knowledge(scope).migrate()["to"] == SCHEMA_VERSION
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
    assert version_of(path) == SCHEMA_VERSION
    after, rows_before = catalogue(path), rows_of(path)
    with sqlite3.connect(path) as db:
        erasure.install(db)
    assert version_of(path) == 14 and catalogue(path) == after
    with pytest.raises(KnowledgeError, match="not at the current schema version"):   # fail closed in between
        KnowledgeStore(old.ctx(WORKSPACE), AUTHORITY, read_only=True).claims()
    assert old.knowledge(WORKSPACE).verify_store()["problems"] == []     # opens it in its own scope
    assert version_of(path) == SCHEMA_VERSION and catalogue(path) == after and rows_of(path) == rows_before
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
        assert version_of(path) == SCHEMA_VERSION
        assert unchanged_but_16(of_type(catalogue(path), "table", "trigger")) \
            == unchanged_but_16(of_type(catalogue_before, "table", "trigger"))
        assert kept(path, rows_before)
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
    open_in_its_own_scope(old, "public")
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
