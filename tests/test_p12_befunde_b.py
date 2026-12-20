"""#207 Paket 12: what the review of Teil B found (p12-befunde-B.md K1 to K3), each held by a test.

- K1: a public area whose folder ``workspaces`` is itself a link: the public verify says that no workspace in it
  was checked (exit 3), instead of "keine Probleme".
- K2: every one of the five tables SQLite keeps for a full-text index is compared by its presence only, in both
  databases with a full-text index.
- K3: the structure comparison never waits for a writer.

Synthetic stores only; every child process has its own time limit (K4 §5.3)."""

import shutil
import time

import pytest

from open_intelligence.cli_common import OK, PARTIAL
from open_intelligence.data import store_check

from test_p12_wholeness import _end, _hold, build, clean, damage, knowledge, originals, own


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("p12bb") / "store"
    build(root, documents=2, claims=4)
    return root


@pytest.fixture
def root(built, tmp_path):
    copy = tmp_path / "store"
    shutil.copytree(built, copy)
    return copy


def test_a_workspaces_folder_that_is_a_link_is_named_and_not_whole(root, capsys, tmp_path):
    folder = own(root)
    damage(folder / "graph.sqlite3", "header")
    elsewhere = tmp_path / "anderswo"
    (root / "workspaces").rename(elsewhere)
    (root / "workspaces").symlink_to(elsewhere, target_is_directory=True)
    code, out, err = knowledge(root, capsys)
    assert code == PARTIAL, out
    assert "the folder of the workspaces was not checked: it is a link, which is not followed; no workspace in it " \
           "was checked" in out, out
    assert "keine Probleme" not in out and "graph.sqlite3" not in out
    clean(root, out, err)
    code, out, err = originals(root, capsys)
    assert code != OK and "the folder of the workspaces was not checked" in out, out
    clean(root, out, err)


def test_a_workspaces_folder_that_is_a_plain_folder_is_no_finding(root, capsys):
    code, out, _ = knowledge(root, capsys)
    assert code == OK and "folder of the workspaces" not in out, out


@pytest.mark.parametrize("name", store_check.FTS_FILES)
def test_every_table_of_a_full_text_index_is_compared_by_its_presence_only(name):
    entry = store_check.catalog()[name]
    virtual = [obj for (kind, obj), (_, sql) in entry["objects"].items()
               if kind == "table" and sql and sql.upper().startswith("CREATE VIRTUAL TABLE")]
    assert virtual
    shadows = [(table + suffix) for table in virtual for suffix in ("_data", "_idx", "_content", "_docsize", "_config")
               if ("table", table + suffix) in entry["objects"]]
    assert {s.rsplit("_", 1)[1] for s in shadows} >= {"data", "idx", "config"}
    for shadow in shadows:
        objects = dict(entry["objects"])
        objects[("table", shadow)] = (shadow, objects[("table", shadow)][1] + " -- written by another SQLite")
        assert store_check.compare(name, entry["version"], objects) == ([], []), shadow
        del objects[("table", shadow)]
        assert store_check.compare(name, entry["version"], objects)[0] == [f"table {shadow} is missing"], shadow


@pytest.mark.parametrize("suffix", ["_data", "_idx", "_content", "_docsize", "_config"])
def test_each_suffix_of_the_tables_of_a_full_text_index_is_known(suffix):
    assert store_check._shadows({("table", "x"): ("x", "CREATE VIRTUAL TABLE x USING fts5(a)")}) >= {"x" + suffix}


def test_the_structure_comparison_does_not_wait_for_a_writer(root):
    path = own(root) / "cases.sqlite3"
    held = _hold(path, "exclusive")
    try:
        started = time.monotonic()
        problems, notes = store_check.structure(path)
        took = time.monotonic() - started
    finally:
        _end(held)
    assert problems == ["database cases.sqlite3: its structure was not compared (SQLITE_BUSY)"], problems
    assert took < 1.0, took
