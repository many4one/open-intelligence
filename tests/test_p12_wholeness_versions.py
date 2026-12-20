"""#207 Paket 12, Teil A: the check of wholeness raises no false alarm on any database an earlier version of the
program left (every schema version of the knowledge and case databases, the databases from before scopes and the
document index of format 2), neither before today's program opens (migrates) it nor after."""

import shutil
import sqlite3

import pytest

from open_intelligence.cli_common import context
from open_intelligence.data import sqlite_schema, store_check
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.cases import store as case_store
from open_intelligence.knowledge import store as knowledge_store

import schema_children

SCRIPTS = [knowledge_store.SCHEMA, knowledge_store.ARTICLE_SCHEMA, knowledge_store.EXPORT_SCHEMA,
           knowledge_store.BINDING_SCHEMA, knowledge_store.UID_SCHEMA, knowledge_store.RENDERING_SCHEMA,
           knowledge_store.RELEASE_NOTE_SCHEMA, knowledge_store.SHARE_SCHEMA]
FUNCTIONS = {8: knowledge_store._passages_gain_shares, 9: knowledge_store._claims_gain_bases,
             10: knowledge_store._bases_gain_level, 11: knowledge_store._bases_gain_releases,
             12: knowledge_store._collections, 13: knowledge_store.erasure.install,
             14: knowledge_store._lookup_indexes, 15: knowledge_store._schema_16, 16: knowledge_store._schema_17,
             17: knowledge_store._schema_18}


@pytest.fixture
def ctx(tmp_path):
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("fall", actor="tester", purpose="test", protection="standard")
    return context(root, "fall")


def test_the_steps_are_all_there():
    assert knowledge_store.SCHEMA_VERSION == 18 and set(FUNCTIONS) == set(range(8, 18))
    assert case_store.SCHEMA_VERSION == 9 and set(case_store.MIGRATIONS) >= set(range(1, 9))


@pytest.mark.parametrize("version", range(1, knowledge_store.SCHEMA_VERSION))
def test_every_earlier_knowledge_database_is_whole_before_and_after_it_is_migrated(ctx, version):
    path = ctx.directory / "wissen.sqlite3"
    db = sqlite3.connect(path, isolation_level=None)
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("BEGIN")
    for script in SCRIPTS[:min(version, 8)]:
        for statement in sqlite_schema.statements(script):
            db.execute(statement)
        if script is knowledge_store.SCHEMA:
            db.execute("INSERT INTO claims (text, kind, origin, created_at, created_by) VALUES "
                       "('Alt.', 'hypothese', 'person', '2026-11-24', 't')")
            db.execute("INSERT INTO evidence_states (claim, number, digest, evidence, reason, created_at) VALUES "
                       "(1, 1, 'x', '[]', 'claim created', '2026-11-24')")
    for step in range(8, version):
        if step == 13:
            knowledge_store.erasure.register(db, ctx.directory)
        FUNCTIONS[step](db)
    db.execute("COMMIT")
    assert sqlite_schema.version(db) == version
    db.close()
    assert store_check.examine(path) is None
    report = knowledge_store.KnowledgeStore(ctx, schema_children.AUTHORITY).verify_store()   # migrates it
    assert report["problems"] == [] and not report["damaged"] and not report["unsettled"], report
    assert store_check.examine(path) is None
    assert sqlite3.connect(path).execute("PRAGMA user_version").fetchone()[0] == knowledge_store.SCHEMA_VERSION


@pytest.mark.parametrize("version", range(1, case_store.SCHEMA_VERSION))
def test_every_earlier_case_database_is_whole_before_and_after_it_is_migrated(ctx, version):
    path = ctx.directory / "cases.sqlite3"
    db = sqlite3.connect(path, isolation_level=None)
    db.execute("BEGIN")
    for statement in sqlite_schema.statements(schema_children.CASES_V1):
        db.execute(statement)
    for step in range(1, version):
        migration = case_store.MIGRATIONS[step]
        if callable(migration):
            migration(db)
        else:
            for statement in sqlite_schema.statements(migration):
                db.execute(statement)
    db.execute("COMMIT")
    assert sqlite_schema.version(db) == version
    db.close()
    assert store_check.examine(path) is None
    with case_store.CaseStore(ctx)._db(create=True):
        pass
    assert store_check.examine(path) is None
    report = knowledge_store.KnowledgeStore(ctx, schema_children.AUTHORITY).verify_store()
    assert report["problems"] == [] and not report["damaged"], report


@pytest.mark.parametrize("kind", schema_children.LEGACY)
def test_every_database_from_before_scopes_is_whole_before_and_after_it_is_opened(tmp_path, kind):
    root = tmp_path / "store"
    root.mkdir()
    schema_children.prepare(root, kind, True)
    path = schema_children.path_of(root, kind, True)
    assert store_check.examine(path) is None
    schema_children.open_store(root, kind, True)
    assert store_check.examine(path) is None


def test_a_document_index_of_format_2_is_whole_before_and_after_it_is_opened(tmp_path):
    from open_intelligence.documents import index
    root = tmp_path / "store"
    root.mkdir()
    schema_children.prepare(root, "index", True)
    path = schema_children.path_of(root, "index", True)
    db = sqlite3.connect(path, isolation_level=None)
    for statement in sqlite_schema.statements(index.EMBEDDING_SCHEMA):
        db.execute(statement)
    assert sqlite_schema.version(db) == 2
    db.close()
    assert store_check.examine(path) is None
    schema_children.open_store(root, "index", True)
    assert store_check.examine(path) is None
