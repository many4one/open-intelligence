"""#207 Paket 12, Teil B: ``knowledge verify`` compares the whole structure of every database of its partition with
the recorded catalog shipped in the package (owner decisions 1 and 2 of 19.12.2026, variant B).

- The catalog (``data/schema_catalog.json``) is what the steps of every schema make for a fresh store, public area
  and workspace alike; this file holds it so (``scripts/make_schema_catalog.py`` writes it).
- Every trigger and index is compared exactly, every table after normalising its white space, the tables SQLite
  keeps for a full-text index by their presence only. An object that is missing, changed or not of the schema is
  one line with the file, the kind and the name (for the knowledge database as before: "trigger X is missing").
- A database of an older schema version is not compared (a note); one of a newer version than the program knows is
  a problem. A database named as damaged or not checked is not compared.

Synthetic stores only."""

import importlib.util
import json
from pathlib import Path
import re
import shutil
import sqlite3

import pytest

from open_intelligence.cli_common import INTEGRITY, OK, PARTIAL, context
from open_intelligence.data import store_check
from open_intelligence.knowledge.store import KnowledgeStore

from test_p12_wholeness import build, clean, damage, knowledge, own
from test_redaktion_library import EVERYTHING

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "make_schema_catalog.py"


def _script():
    spec = importlib.util.spec_from_file_location("make_schema_catalog", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("p12s") / "store"
    build(root, documents=2, claims=4)
    return root


@pytest.fixture
def root(built, tmp_path):
    copy = tmp_path / "store"
    shutil.copytree(built, copy)
    return copy


def shipped() -> dict:
    from importlib.resources import files
    return json.loads(files("open_intelligence.data").joinpath(store_check.CATALOG).read_text())


def write(path: Path, *statements: str) -> None:
    """Change the schema of a database as a person with a SQLite shell could (never as the program does)."""
    db = sqlite3.connect(path, isolation_level=None)
    try:
        for statement in statements:
            db.execute(statement)
    finally:
        db.close()


def first(name: str, kind: str, *, named=lambda obj: True) -> tuple[str, str, str]:
    """(name, table, text) of the first object of this kind in the catalog of this database."""
    objects = store_check.catalog()[name]["objects"]
    return next((obj, table, sql) for (k, obj), (table, sql) in sorted(objects.items())
                if k == kind and sql and named(obj))


# -- the catalog --------------------------------------------------------------------------------------------------

def test_the_shipped_catalog_is_what_the_steps_make_for_a_fresh_store(tmp_path):
    """If this fails after a change of a schema: ``python scripts/make_schema_catalog.py
    src/open_intelligence/data/schema_catalog.json`` and commit the file with the change."""
    fresh = _script().fresh_catalog(tmp_path)["databases"]
    recorded = shipped()["databases"]
    assert sorted(fresh) == sorted(recorded) == sorted(store_check.FILES)
    for name in store_check.FILES:
        assert fresh[name]["version"] == recorded[name]["version"], name
        made = {(k, o): (t, s) for k, o, t, s in fresh[name]["objects"]}
        kept = {(k, o): (t, s) for k, o, t, s in recorded[name]["objects"]}
        assert sorted(made) == sorted(kept), name
        shadows = store_check._shadows(kept)
        for key, value in kept.items():          # the text of a full-text index's own tables is SQLite's
            if not (key[0] == "table" and key[1] in shadows):
                assert made[key] == value, (name, key)


def test_the_catalog_knows_todays_schema_versions():
    from open_intelligence.cases import store as case_store
    from open_intelligence.data import claim_index, original_store
    from open_intelligence.documents import index
    from open_intelligence.graph import store as graph_store
    from open_intelligence.knowledge import store as knowledge_store
    versions = {name: entry["version"] for name, entry in store_check.catalog().items()}
    assert versions == {"wissen.sqlite3": knowledge_store.SCHEMA_VERSION, "cases.sqlite3": case_store.SCHEMA_VERSION,
                        "index.sqlite3": original_store.FORMAT_VERSION, "documents.sqlite3": index.FORMAT_VERSION,
                        "graph.sqlite3": graph_store.FORMAT_VERSION,
                        "aussagenindex.sqlite3": claim_index.FORMAT_VERSION}


def test_a_whole_store_has_its_structure_in_every_area(root, capsys):
    for workspace in ((), ("fall",)):
        code, out, err = knowledge(root, capsys, *workspace)
        assert code == OK and "keine Probleme" in out, out
        assert "structure" not in out
    for workspace in (None, "fall"):
        ctx = context(root, workspace)
        for name in store_check.FILES:
            assert store_check.structure(Path(ctx.directory) / name) == ([], []), (workspace, name)


# -- what is found, in every database -----------------------------------------------------------------------------

def _prefix(name: str) -> str:
    return "" if name == "wissen.sqlite3" else f"database {name}: "


INDEXED = [name for name in store_check.FILES
           if any(k == "index" and sql for (k, _), (_, sql) in store_check.catalog()[name]["objects"].items())]


def test_the_databases_without_an_index_of_their_own_have_only_those_of_their_keys():
    """The others have only the indexes SQLite makes for a key (no text; compared by presence and table)."""
    assert set(store_check.FILES) - set(INDEXED) == {"cases.sqlite3", "aussagenindex.sqlite3"}


@pytest.mark.parametrize("name", INDEXED)
def test_a_missing_or_changed_index_of_any_database_is_named(root, capsys, name):
    path = own(root) / name
    index, table, sql = first(name, "index")
    write(path, f"DROP INDEX {index}")
    code, out, err = knowledge(root, capsys, "fall")
    assert code == PARTIAL and f"{_prefix(name)}index {index} is missing" in out, out
    clean(root, out, err)
    write(path, sql + (" AND 1" if " WHERE " in sql else " WHERE 1"))       # another index of the same name
    code, out, _ = knowledge(root, capsys, "fall")
    assert code == PARTIAL and f"{_prefix(name)}index {index} is changed" in out, out
    assert sql not in out                         # names, never schema texts


@pytest.mark.parametrize("name", store_check.FILES)
def test_a_changed_table_and_an_object_not_of_the_schema_are_named(root, capsys, name):
    path = own(root) / name
    table, _, _ = first(name, "table", named=lambda obj: not obj.startswith("sqlite_")
                        and obj not in store_check._shadows(store_check.catalog()[name]["objects"])
                        and "VIRTUAL" not in (store_check.catalog()[name]["objects"][("table", obj)][1] or ""))
    write(path, f"ALTER TABLE {table} ADD COLUMN untergeschoben TEXT", "CREATE TABLE nebenbei (x)",
          f"CREATE INDEX nebenbei_x ON nebenbei (x)")
    code, out, err = knowledge(root, capsys, "fall")
    assert code == PARTIAL, out
    for line in (f"table {table} is changed", "table nebenbei is not of this schema",
                 "index nebenbei_x is not of this schema"):
        assert f"{_prefix(name)}{line}" in out, (line, out)
    assert "untergeschoben" not in out
    clean(root, out, err)


@pytest.mark.parametrize("name", ["wissen.sqlite3", "documents.sqlite3"])
def test_a_missing_or_changed_trigger_is_named_with_the_words_of_the_erasure_check(root, capsys, name):
    from open_intelligence.knowledge import erasure
    path = own(root) / name
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as db:
        skip = set(erasure.triggers(db)) if name == "wissen.sqlite3" else set()
    trigger, table, sql = first(name, "trigger", named=lambda obj: obj not in skip)
    write(path, f"DROP TRIGGER {trigger}")
    code, out, err = knowledge(root, capsys, "fall")
    assert code == PARTIAL and f"  {_prefix(name)}trigger {trigger} is missing" in out, out
    changed = re.sub(r"\bBEGIN\b", "BEGIN SELECT 1;", sql, count=1)       # the same trigger, one more statement
    assert changed != sql
    write(path, changed)
    code, out, _ = knowledge(root, capsys, "fall")
    assert code == PARTIAL and f"{_prefix(name)}trigger {trigger} is changed" in out, out
    clean(root, out, err)


def test_an_erasure_trigger_is_named_once(root, capsys):
    from open_intelligence.knowledge import erasure
    path = own(root) / "wissen.sqlite3"
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as db:
        trigger = sorted(erasure.triggers(db))[0]
    write(path, f"DROP TRIGGER {trigger}")
    code, out, _ = knowledge(root, capsys, "fall")
    assert code == PARTIAL and out.count(f"trigger {trigger} is missing") == 1, out


# -- what is not a finding ----------------------------------------------------------------------------------------

def test_only_the_spelling_of_a_table_and_the_text_of_a_full_text_indexs_own_tables_do_not_count():
    entry = store_check.catalog()["documents.sqlite3"]
    objects = dict(entry["objects"])
    table, _, sql = first("documents.sqlite3", "table", named=lambda obj: not obj.startswith("chunks_fts"))
    objects[("table", table)] = (objects[("table", table)][0], sql.replace(", ", ",\n    ").replace("(", " ( ", 1))
    shadow = sorted(store_check._shadows(entry["objects"]) & {o for _, o in entry["objects"]})[0]
    objects[("table", shadow)] = (shadow, objects[("table", shadow)][1] + " -- another SQLite")
    assert store_check.compare("documents.sqlite3", entry["version"], objects) == ([], [])
    objects[("table", table)] = (table, sql.replace(" NOT NULL", "", 1) if " NOT NULL" in sql else sql + " x")
    del objects[("table", shadow)]
    assert sorted(store_check.compare("documents.sqlite3", entry["version"], objects)[0]) == sorted([
        f"table {shadow} is missing", f"table {table} is changed"])


def test_the_statistics_of_analyze_are_a_named_harmless_variant(root, capsys):
    write(own(root) / "cases.sqlite3", "ANALYZE")
    code, out, _ = knowledge(root, capsys, "fall")
    assert code == OK and "keine Probleme" in out, out


def test_an_older_schema_version_is_a_note_and_a_newer_one_a_problem(root, capsys):
    path = own(root) / "index.sqlite3"
    write(path, "PRAGMA user_version = 1")
    code, out, _ = knowledge(root, capsys, "fall")
    assert code == OK and "keine Probleme" in out, out
    assert "Hinweis: database index.sqlite3: schema version 1 is older than today's (2); its structure was not " \
           "compared" in out, out
    write(path, "PRAGMA user_version = 99")
    code, out, _ = knowledge(root, capsys, "fall")
    assert code == PARTIAL and "database index.sqlite3: schema version 99 is newer than this program knows (2)" in out


def test_a_database_named_as_damaged_is_not_compared(root, capsys):
    path = own(root) / "graph.sqlite3"
    damage(path, "header")
    code, out, _ = knowledge(root, capsys, "fall")
    assert code == INTEGRITY and "database graph.sqlite3 is damaged" in out
    assert "graph.sqlite3: " not in out.replace("database graph.sqlite3 is damaged", ""), out


def test_the_structure_of_a_workspace_is_its_own_verify(root, capsys):
    """The public area checks the workspaces for wholeness only (owner decision 13); each workspace compares its
    own structure, and a workspace does not compare the public area's."""
    index, _, _ = first("graph.sqlite3", "index")
    write(own(root) / "graph.sqlite3", f"DROP INDEX {index}")
    write(root / "wissen.sqlite3", "CREATE TABLE nebenbei (x)")
    code, out, _ = knowledge(root, capsys)
    assert code == PARTIAL and "table nebenbei is not of this schema" in out and index not in out, out
    code, out, _ = knowledge(root, capsys, "fall")
    assert code == PARTIAL and f"database graph.sqlite3: index {index} is missing" in out and "nebenbei" not in out


def test_the_report_of_the_store_carries_the_structure(root):
    write(own(root) / "cases.sqlite3", "CREATE INDEX cases_nebenbei ON cases (name)")
    report = KnowledgeStore(context(root, "fall"), EVERYTHING).verify_store()
    assert report["problems"] == ["database cases.sqlite3: index cases_nebenbei is not of this schema"]
    assert not report["damaged"] and not report["unsettled"]


def test_a_database_whose_structure_cannot_be_read_now_is_one_line(root, monkeypatch):
    from open_intelligence.data import sqlite_schema
    path = own(root) / "graph.sqlite3"

    def busy(*_, **__):
        error = sqlite3.OperationalError(f"database is locked: {path}")
        error.sqlite_errorname = "SQLITE_BUSY"
        raise error
    monkeypatch.setattr(sqlite_schema, "open_read_only", busy)
    assert store_check.structure(path) == (["database graph.sqlite3: its structure was not compared (SQLITE_BUSY)"],
                                           [])


def test_an_index_of_originals_from_before_the_workspaces_is_a_named_harmless_variant(tmp_path):
    import schema_children
    root = tmp_path / "alt"
    root.mkdir()
    schema_children.prepare(root, "originals", True)
    path = schema_children.path_of(root, "originals", True)
    schema_children.open_store(root, "originals", True)                     # brought to today's version
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as db:
        sql = db.execute("SELECT sql FROM sqlite_master WHERE name = 'retrievals'").fetchone()[0]
    assert "DEFAULT 'unclassified'" in sql
    assert store_check.structure(path) == ([], [])
    entry = store_check.catalog()["index.sqlite3"]
    objects = dict(entry["objects"])
    objects[("table", "retrievals")] = ("retrievals", sql.replace("DEFAULT 'unclassified'", "DEFAULT 'public'"))
    assert store_check.compare("index.sqlite3", entry["version"], objects)[0] == ["table retrievals is changed"]


@pytest.mark.parametrize("kind", ["index", "trigger"])
def test_an_index_or_a_trigger_is_compared_exactly_white_space_included(root, capsys, kind):
    """ALTER TABLE never touches the text of an index or a trigger: another spelling is another object."""
    name = "documents.sqlite3"
    obj, _, sql = first(name, kind)
    write(own(root) / name, f"DROP {kind.upper()} {obj}", sql.replace(" ON ", "  ON ", 1))
    code, out, _ = knowledge(root, capsys, "fall")
    assert code == PARTIAL and f"database {name}: {kind} {obj} is changed" in out, out
