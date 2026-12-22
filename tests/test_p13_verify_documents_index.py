"""#207 Paket 13, stage D (owner decision of 20.12.2026): ``knowledge verify`` checks the content of the document index
(``PRAGMA integrity_check`` of ``documents.sqlite3``) only with ``--documents-index`` and says so in one German line
without it; ``originals verify`` never checks it and points to ``knowledge verify --documents-index`` (with the same
``--workspace``). What reading the catalog finds stays found by default: a header that is no database, a file cut
short, an interrupted write (restored), another program writing it, a link in its place. Synthetic stores only
(built by ``test_p12_wholeness.build``); every child process has its own time limit (K4 §5.3)."""

import json
from pathlib import Path
import time

import pytest

from open_intelligence.cli_common import INTEGRITY, OK, PARTIAL, context
from open_intelligence.data import store_check
from open_intelligence.knowledge.store import KnowledgeStore

from test_p12_wholeness import (EVERYTHING, _end, _hold, build, built, clean, damage, knowledge,  # noqa: F401
                                originals, own, root)

NOTE = "Der Dokumentindex (documents.sqlite3) wurde nicht auf Schäden geprüft, nur ob er sich lesen lässt"
WAY_WORKSPACE = "„knowledge verify --documents-index“ (mit demselben --workspace) prüft ihn mit."
WAY_PUBLIC = "„knowledge verify --documents-index“ prüft ihn mit."
OPTION = ("--documents-index",)


def test_without_the_option_one_german_line_says_the_index_was_not_checked_and_how(root, capsys):
    code, out, err = knowledge(root, capsys, "fall")
    assert code == OK and "keine Probleme" in out, out
    lines = [line for line in out.splitlines() if "Dokumentindex" in line]
    assert lines == [f"  Hinweis: {NOTE}; bei vielen Dokumenten dauert diese Prüfung Minuten. {WAY_WORKSPACE}"], out
    clean(root, out, err)
    code, out, err = originals(root, capsys, "fall")
    assert code == OK and [line for line in out.splitlines() if "Dokumentindex" in line] == \
        [f"NOTE    {NOTE}; bei vielen Dokumenten dauert diese Prüfung Minuten. {WAY_WORKSPACE}"], out
    clean(root, out, err)


def test_the_public_area_names_the_workspaces_index_only_when_one_has_one(root, capsys):
    code, out, _ = knowledge(root, capsys)
    assert code == OK and "Der Dokumentindex (documents.sqlite3, auch der der Arbeitsbereiche) wurde nicht" in out
    assert WAY_PUBLIC in out and "--workspace" not in out.split("Dokumentindex", 1)[1], out
    (own(root) / "documents.sqlite3").unlink()
    code, out, _ = knowledge(root, capsys)
    assert code == OK and f"Hinweis: {NOTE}" in out and "Arbeitsbereiche" not in out, out
    (root / "documents.sqlite3").unlink()
    code, out, _ = knowledge(root, capsys)
    assert code == OK and "Dokumentindex" not in out, out          # no document index anywhere: nothing to say


def test_only_the_workspaces_index_left_out_is_named_as_theirs(root, capsys):
    (root / "documents.sqlite3").unlink()
    code, out, _ = knowledge(root, capsys)
    assert code == OK and "Der Dokumentindex (documents.sqlite3 der Arbeitsbereiche) wurde nicht" in out, out


def test_with_the_option_the_content_is_checked_and_nothing_is_said_about_leaving_it_out(root, capsys):
    for workspace in ((), ("fall",)):
        code, out, err = knowledge(root, capsys, *workspace, options=OPTION)
        assert code == OK and "keine Probleme" in out and "Dokumentindex" not in out, out
        clean(root, out, err)
    report = KnowledgeStore(context(root, "fall"), EVERYTHING).verify_store(documents_index=True)
    assert report["not_checked"] == [] and report["problems"] == []


@pytest.mark.parametrize("kind", ["page", "index", "fts"])
@pytest.mark.parametrize("workspace", [("fall",), ()])
def test_damage_inside_the_index_is_found_with_the_option_only(root, capsys, kind, workspace):
    path = (own(root) if workspace else root) / "documents.sqlite3"
    damage(path, kind)
    code, out, err = knowledge(root, capsys, *workspace)
    assert code == OK and "is damaged" not in out and f"Hinweis: {NOTE[:30]}" in out, out
    code, out, err = knowledge(root, capsys, *workspace, options=OPTION)
    assert code == INTEGRITY and "database documents.sqlite3" in out and "is damaged" in out, out
    assert "Dokumentindex" not in out
    clean(root, out, err)
    code, out, err = originals(root, capsys, *workspace)
    assert code == OK and "DAMAGED" not in out and "knowledge verify --documents-index" in out, out


def test_the_public_area_with_the_option_finds_damage_in_a_workspaces_index(root, capsys):
    damage(own(root) / "documents.sqlite3", "page")
    assert knowledge(root, capsys)[0] == OK
    code, out, err = knowledge(root, capsys, options=OPTION)
    assert code == INTEGRITY and "database documents.sqlite3 of the workspace " in out and "is damaged" in out, out
    clean(root, out, err)


@pytest.mark.parametrize("kind", ["header", "cut"])
def test_a_header_or_a_cut_file_is_found_without_the_option(root, capsys, kind):
    path = own(root) / "documents.sqlite3"
    damage(path, kind)
    code, out, err = knowledge(root, capsys, "fall")
    assert code == INTEGRITY and "database documents.sqlite3 is damaged" in out, out
    clean(root, out, err)
    code, out, err = originals(root, capsys, "fall")
    assert code == INTEGRITY and "DAMAGED  database documents.sqlite3 is damaged" in out, out
    clean(root, out, err)


def test_a_link_in_the_place_of_the_index_is_found_without_the_option(root, capsys, tmp_path):
    path = own(root) / "documents.sqlite3"
    path.unlink()
    path.symlink_to(tmp_path / "elsewhere.sqlite3")
    code, out, _ = knowledge(root, capsys, "fall")
    assert code == INTEGRITY and "database documents.sqlite3 is damaged: not a regular file" in out, out


def test_an_interrupted_write_is_restored_without_the_option(root, capsys):
    path = own(root) / "documents.sqlite3"
    damage(path, "interrupted")
    code, out, err = knowledge(root, capsys, "fall")
    assert code == OK and "database documents.sqlite3: a write was interrupted" in out and "restored" in out, out
    assert not Path(f"{path}-journal").exists() and store_check.examine(path) is None
    clean(root, out, err)


@pytest.mark.parametrize("options", [(), OPTION])
def test_another_program_writing_the_index_is_found_and_nothing_waits(root, capsys, options):
    held = _hold(own(root) / "documents.sqlite3", "exclusive")
    try:
        started = time.monotonic()
        code, out, err = knowledge(root, capsys, "fall", options=options)
        assert time.monotonic() - started < 4
        assert code == PARTIAL and "database documents.sqlite3 was not checked: another program writes it now" in out
        clean(root, out, err)
    finally:
        _end(held)


def test_the_json_report_carries_the_line_and_the_examination_reads_the_catalog_only(root, capsys):
    knowledge_main = knowledge.__globals__["knowledge_cli"].main
    code = knowledge_main(["verify", "--actor", "jutta", "--store", str(root), "--workspace", "fall", "--json"])
    report = json.loads(capsys.readouterr().out)
    assert code == OK and len(report["not_checked"]) == 1 and report["not_checked"][0].startswith(NOTE)
    path = own(root) / "documents.sqlite3"
    damage(path, "page")
    assert store_check.examine(path, content=False) is None
    assert store_check.examine(path).state == store_check.DAMAGED


def test_the_line_names_no_path_and_no_other_database_is_left_out(root, capsys, monkeypatch):
    seen = []
    real = store_check.examine

    def watching(path, **kw):
        seen.append((Path(path).name, kw.get("content", True)))
        return real(path, **kw)
    monkeypatch.setattr(store_check, "examine", watching)
    knowledge(root, capsys)
    assert {name for name, content in seen if not content} == {"documents.sqlite3"}
    assert {name for name, content in seen if content} == set(store_check.FILES) - {"documents.sqlite3"}
    line = store_check.documents_not_checked(context(root, "fall"), ["", "workspace 12345678"])
    assert str(root) not in line and "/" not in line.replace("--documents-index", "")


def test_an_interrupted_write_of_a_damaged_index_is_restored_and_its_pages_stay_unchecked(root, capsys):
    """Restoring examines the index again the same way: by its catalog only, without the option."""
    path = own(root) / "documents.sqlite3"
    damage(path, "page")
    damage(path, "interrupted")
    code, out, _ = knowledge(root, capsys, "fall")
    assert code == OK and "database documents.sqlite3: a write was interrupted" in out and "restored" in out, out
    assert "is damaged" not in out and f"Hinweis: {NOTE[:30]}" in out
    code, out, _ = knowledge(root, capsys, "fall", options=OPTION)
    assert code == INTEGRITY and "database documents.sqlite3 is damaged" in out, out
