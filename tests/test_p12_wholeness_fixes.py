"""#207 Paket 12: what the review of Teil A found (p12-befunde-A.md, B1, B2, K1 to K4), each held by a test.

- Restoring an interrupted write rolls it back and changes nothing else: no store brings the database to a newer
  schema while a check restores it (B1), least of all the public area's from a workspace.
- The further checks of a workspace do not run while its document index is held by another program (B2); a public
  database whose interrupted write cannot be restored is named as the public area's (B2); a workspace folder that
  is a link is named as not checked by the public area's verify (K3).
- A file that cannot be opened for lack of permission is "not checked", not "damaged" (K2).
- An error of any type in the further checks is one line, never a traceback (K1), and no line carries the store's
  place in any spelling (K4).

Synthetic stores only; every child process has its own time limit (K4 §5.3)."""

import os
from pathlib import Path
import shutil
import sqlite3
import time

import pytest

from open_intelligence.cli_common import OK, PARTIAL, context
from open_intelligence.data import sqlite_schema, store_check
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.knowledge import store as knowledge_store
from open_intelligence.knowledge.store import KnowledgeStore

from test_p12_wholeness import (ACTOR, _end, _hold, build, clean, damage, interrupt, knowledge, originals,  # noqa: F401
                                own)
from test_p12_wholeness_versions import FUNCTIONS, SCRIPTS
from test_redaktion_library import EVERYTHING


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("p12f") / "store"
    build(root, documents=2, claims=4)
    return root


@pytest.fixture
def root(built, tmp_path):
    copy = tmp_path / "store"
    shutil.copytree(built, copy)
    return copy


def version_of(path: Path) -> int:
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        return db.execute("PRAGMA user_version").fetchone()[0]
    finally:
        db.close()


def public_knowledge_at(tmp_path: Path, version: int) -> tuple[Path, Path]:
    """A store with the workspace ``fall`` whose public knowledge database an earlier program left at ``version``."""
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("fall", actor=ACTOR, purpose="test", protection="standard")
    public = context(root, None)
    path = root / "wissen.sqlite3"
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
            knowledge_store.erasure.register(db, public.directory)
        FUNCTIONS[step](db)
    db.execute("COMMIT")
    db.close()
    return root, path


# -- B1: restoring is not updating --------------------------------------------------------------------------------

@pytest.mark.parametrize("command", ["knowledge", "originals"])
@pytest.mark.parametrize("version", [5, 12])
def test_restoring_the_public_knowledge_database_from_a_workspace_does_not_migrate_it(tmp_path, capsys, version,
                                                                                      command):
    root, path = public_knowledge_at(tmp_path, version)
    interrupt(path)
    run = knowledge if command == "knowledge" else originals
    code, out, err = run(root, capsys, "fall")
    clean(root, out, err)
    assert "database wissen.sqlite3 of the public area: a write was interrupted" in out, out
    assert "the last saved state is restored" in out
    assert not Path(f"{path}-journal").exists() and store_check.examine(path) is None
    assert version_of(path) == version, "a check brought the public area's database to a newer schema"


def test_restoring_an_own_document_index_does_not_convert_it(root):
    """The document index's own opening converts an index of an earlier format; restoring does not."""
    path = own(root) / "documents.sqlite3"
    db = sqlite3.connect(path, isolation_level=None)
    db.execute("PRAGMA user_version = 2")
    db.close()
    interrupt(path)
    ctx = context(root, "fall")
    report = store_check.examine_scope(ctx, knowledge_store.database_opener(ctx, EVERYTHING))
    assert [f.name for f in report.restored] == ["documents.sqlite3"] and not report.findings
    assert version_of(path) == 2


# -- B2: what the further checks read, and where a finding lies ---------------------------------------------------

def test_the_further_checks_do_not_wait_for_a_document_index_another_program_writes(root, capsys):
    """A deleted text version makes the further checks read the document index: while another program holds it,
    they do not run (they would wait for it), and the command answers at once."""
    ctx = context(root, "fall")
    path = ctx.directory / "wissen.sqlite3"
    version = sqlite3.connect(f"file:{path}?mode=ro", uri=True).execute(
        "SELECT id FROM text_versions").fetchone()[0]
    KnowledgeStore(ctx, EVERYTHING).block("text_version", version, reason="privacy", actor=ACTOR, delete=True)
    held = _hold(ctx.directory / "documents.sqlite3", "exclusive")
    try:
        started = time.monotonic()
        code, out, err = knowledge(root, capsys, "fall")
        took = time.monotonic() - started
    finally:
        _end(held)
    assert code == PARTIAL and took < 4, (took, out)
    assert "the further checks did not run: they read database documents.sqlite3" in out, out
    clean(root, out, err)


@pytest.mark.parametrize("name", store_check.PUBLIC_READ)
def test_a_public_database_that_cannot_be_restored_is_named_as_the_public_areas(root, capsys, monkeypatch, name):
    from contextlib import contextmanager

    @contextmanager
    def refusing(*_):
        raise knowledge_store.KnowledgeError("this store cannot be opened now")
        yield
    monkeypatch.setattr(knowledge_store, "database_opener", lambda ctx, authority: refusing)
    damage(root / name, "interrupted")
    for run in (knowledge, originals):
        code, out, err = run(root, capsys, "fall")
        assert code == PARTIAL, out
        assert f"database {name} of the public area: a write was interrupted" in out and "not restored" in out, out
        assert f"database {name}: a write was interrupted" not in out
        clean(root, out, err)


def test_the_public_area_names_a_workspace_folder_that_is_a_link(root, capsys, tmp_path):
    folder = own(root)
    short = folder.name[:8]
    elsewhere = tmp_path / "elsewhere"
    folder.rename(elsewhere)
    folder.symlink_to(elsewhere, target_is_directory=True)
    damage(elsewhere / "cases.sqlite3", "header")
    for run in (knowledge, originals):
        code, out, err = run(root, capsys)
        assert code != OK, out
        assert f"the workspace {short} was not checked: its folder is a link" in out, out
        assert "cases.sqlite3" not in out          # not followed
        clean(root, out, err)
    assert knowledge(root, capsys)[0] == PARTIAL


# -- K2: no permission is not damage ------------------------------------------------------------------------------

@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root opens a file without permission")
def test_a_database_that_cannot_be_opened_for_lack_of_permission_is_not_checked_not_damaged(root, capsys):
    path = own(root) / "graph.sqlite3"
    before = path.read_bytes()
    path.chmod(0)
    try:
        assert store_check.examine(path).state == store_check.UNREADABLE
        for run in (knowledge, originals):
            code, out, err = run(root, capsys, "fall")
            assert code == PARTIAL, out
            assert "database graph.sqlite3 was not checked: it cannot be opened" in out and "no permission?" in out
            assert "is damaged" not in out and "backup" not in out, out
            clean(root, out, err)
    finally:
        path.chmod(0o644)
    assert path.read_bytes() == before


def test_a_file_that_cannot_be_examined_for_lack_of_permission_is_not_checked_not_damaged(root, monkeypatch):
    path = own(root) / "graph.sqlite3"
    real = os.lstat

    def refusing(target, *args, **kwargs):
        if Path(target) == path:
            raise PermissionError(13, "Permission denied", str(target))
        return real(target, *args, **kwargs)
    monkeypatch.setattr(store_check.os, "lstat", refusing)
    found = store_check.examine(path)
    assert found.state == store_check.UNREADABLE and "PermissionError" in found.line()
    assert str(root) not in found.line()


# -- K1 and K4: one line, never a traceback, never the store's place ---------------------------------------------

def test_a_document_index_of_an_unknown_format_ends_in_one_line_not_a_traceback(root, capsys):
    ctx = context(root, "fall")
    path = ctx.directory / "wissen.sqlite3"
    version = sqlite3.connect(f"file:{path}?mode=ro", uri=True).execute(
        "SELECT id FROM text_versions").fetchone()[0]
    KnowledgeStore(ctx, EVERYTHING).block("text_version", version, reason="privacy", actor=ACTOR, delete=True)
    db = sqlite3.connect(ctx.directory / "documents.sqlite3", isolation_level=None)
    db.execute("PRAGMA user_version = 99")
    db.close()
    code, out, err = knowledge(root, capsys, "fall")         # raised before: a traceback
    assert code == PARTIAL, out
    assert "not every check ran: ValueError" in out, out
    clean(root, out, err)


def test_no_spelling_of_the_stores_place_reaches_a_line(root, capsys, monkeypatch, tmp_path):
    link = tmp_path / "durch-link"
    link.symlink_to(root, target_is_directory=True)
    resolved = os.path.realpath(root)

    def failing(self, db):
        raise sqlite3.DatabaseError(f"cannot read {resolved}/workspaces/x/wissen.sqlite3 and {resolved} "
                                    f"and /somewhere/else/entirely.sqlite3")
    monkeypatch.setattr(KnowledgeStore, "_takeover_problems", failing)
    code, out, err = knowledge(link, capsys, "fall")
    assert code == PARTIAL, out
    assert "not every check ran: DatabaseError: cannot read workspaces/x/wissen.sqlite3 and and " \
           "entirely.sqlite3" in out, out
    assert resolved not in out and str(link) not in out and "/somewhere" not in out
    clean(root, out, err)
