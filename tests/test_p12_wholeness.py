"""#207 Paket 12, Teil A: the store can tell whether it is whole (owner decisions of 19.12.2026).

``knowledge verify`` and ``originals verify`` first examine every database the scope reads, read only
(``data/store_check.py``), before any store opens one: a damaged database is named with its file and not opened
(exit 5), an interrupted write is restored through the store's own connection and said so (a note, exit unchanged),
a database another program writes now is "not checked" without waiting (exit 3). Neither command ends in a
traceback. Synthetic stores only; every child process has its own time limit (K4 §5.3)."""

from dataclasses import dataclass
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import time

import pytest

from open_intelligence.acquisition import cli as acquisition_cli
from open_intelligence.acquisition.common import LOCAL_FILE, private_file_restrictions, public_restrictions
from open_intelligence.cli_common import INTEGRITY, OK, PARTIAL, context
from open_intelligence.data import store_check
from open_intelligence.data.original_store import OriginalRecord
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.knowledge import cli as knowledge_cli
from open_intelligence.knowledge.store import KnowledgeStore

from test_redaktion_library import EVERYTHING

ACTOR = "jutta"
LIMIT = 60          # seconds for any child process
SRC = str(Path(__file__).resolve().parents[1] / "src")
SENTENCES = [f"Der Verband Nummer {i} fordert einen Kostendeckel von {i} Prozent fuer Produkte." for i in range(40)]


@dataclass
class Chunk:
    chunk_id: str
    sequence: int
    text: str
    headings: tuple
    pages: tuple
    kinds: tuple
    text_start: int
    text_end: int
    byte_range: tuple


def build(root: Path, *, documents: int = 6, claims: int = 40) -> None:
    """A synthetic store with all six databases in the public area and in the workspace ``fall``: one original,
    its text version, claims, the claim index, a case, entities and a document index of several pages."""
    root.mkdir(parents=True, exist_ok=True)
    WorkspaceRegistry(root).create("fall", actor=ACTOR, purpose="test", protection="standard")
    from open_intelligence.cases.store import CaseStore
    from open_intelligence.graph.store import EntityStore, Identity, Source
    for workspace in (None, "fall"):
        ctx = context(root, workspace)
        record = OriginalRecord(json.dumps({"text": " ".join(SENTENCES)}).encode(),
                                "sec" if workspace is None else LOCAL_FILE, "document", "d.json",
                                "https://example.test/d", "https://example.test/d", "2026-12-06T10:00:00+00:00",
                                "application/json", 200, {})
        retrieval = ctx.originals().put(
            record, restrictions=public_restrictions() if workspace is None else private_file_restrictions(),
            authority=EVERYTHING).retrieval
        knowledge = KnowledgeStore(ctx, EVERYTHING)
        knowledge.prepare_text(retrieval.sha256, actor=ACTOR)
        for i in range(claims):
            knowledge.add_claim(f"Aussage {i} " + "lang " * 30, kind="hypothese", actor=ACTOR, rendering="sinngemaess")
        for sentence in SENTENCES:
            knowledge.add_verbatim_claim(sha256=retrieval.sha256, quote=sentence, actor=ACTOR)
        knowledge.rebuild_claim_index()
        cases = CaseStore(ctx)
        for i in range(30):
            cases.create(f"fall{i}", title=f"Fall {i} " + "titel " * 20, actor=ACTOR)
        graph = EntityStore(ctx.graph_path, scope=ctx.scope)
        with graph.transaction() as writing:
            writing.source(Source(retrieval.sha256, retrieval.retrieval_id, "sec", "document", "x",
                                  "https://example.test/d", "2026-12-06"))
            for i in range(200):
                writing.entity("Company", identity=Identity("lei", f"LEI{i:016d}"))
        index = ctx.document_index()
        for d in range(documents):
            sha = f"{d + 1:064x}"
            chunks = [Chunk(f"{sha[-16:]}-{s}", s, f"Abschnitt {s} des Dokuments {d} " + "wort " * 200, ("H",), (1,),
                            ("text",), 0, 10, (0, 10)) for s in range(20)]
            index.replace(sha, document={"content_type": "application/pdf", "format": "pdf", "engine": "synthetic",
                                         "engine_version": "0", "status": "ok", "warnings": [],
                                         "byte_basis": "original", "pages": 1, "configuration": {},
                                         "processing_digest": "x", "duration_seconds": 0.0},
                          chunks=chunks, capture={"retrieval_id": f"r{d}", "provider": "synthetic",
                                                  "record_kind": "doc", "record_id": f"rec{d}"})


# -- damage of one database file (on a copy; the stores never write like this) ---------------------------------

KINDS = ("page", "index", "fts", "header", "cut", "interrupted")
FTS = ("documents.sqlite3", "aussagenindex.sqlite3")


def _leaf_pages(path: Path, which: str) -> tuple[int, list[tuple[str, int]]]:
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        size = db.execute("PRAGMA page_size").fetchone()[0]
        rows = db.execute("SELECT d.name, d.pageno FROM dbstat d JOIN sqlite_schema s ON s.name = d.name "
                          f"WHERE d.pagetype = 'leaf' AND d.ncell > 0 AND d.pageno > 1 AND {which} "
                          "ORDER BY d.name, d.pageno").fetchall()
    finally:
        db.close()
    return size, rows


def interrupt(path: Path) -> None:
    """A write transaction of another program ended by SIGKILL in the middle: its pages already written to the file,
    its rollback journal left behind (hot)."""
    child = (f"import os, sqlite3\n"
             f"db = sqlite3.connect({str(path)!r}, isolation_level=None)\n"
             "db.execute('PRAGMA cache_size = 1')\n"        # the changed pages go to the file before COMMIT
             "db.execute('BEGIN IMMEDIATE')\n"
             "for (name,) in db.execute(\"SELECT name FROM sqlite_schema WHERE type = 'table' AND sql NOT LIKE "
             "'%VIRTUAL%' AND name NOT LIKE 'sqlite_%'\").fetchall():\n"
             "    try:\n        db.execute(f'DELETE FROM \"{name}\"')\n"
             "    except sqlite3.Error:\n        pass\n"
             "os.kill(os.getpid(), 9)\n")
    done = subprocess.run([sys.executable, "-c", child], timeout=LIMIT)
    assert done.returncode == -9
    assert Path(f"{path}-journal").stat().st_size > 0


def damage(path: Path, kind: str) -> None:
    if kind in ("page", "index"):
        which = "s.type = 'table' AND s.name NOT LIKE 'sqlite_%'" if kind == "page" else "s.type = 'index'"
        size, rows = _leaf_pages(path, which)
        assert rows, (path.name, kind)
        pages: dict[str, list[int]] = {}
        for name, number in rows:
            pages.setdefault(name, []).append(number)
        name = max(pages, key=lambda n: len(pages[n]))
        number = pages[name][len(pages[name]) // 2]
        with open(path, "r+b") as handle:
            handle.seek((number - 1) * size + 8)
            handle.write(b"\xa5" * (size - 8))
    elif kind == "fts":
        db = sqlite3.connect(path, isolation_level=None)
        try:
            table = db.execute("SELECT name FROM sqlite_schema WHERE name LIKE '%_fts_data'").fetchone()[0]
            row = db.execute(f"SELECT id FROM {table} WHERE id NOT IN (1, 10) ORDER BY id DESC LIMIT 1").fetchone()[0]
            db.execute(f"UPDATE {table} SET block = zeroblob(length(block)) WHERE id = ?", (row,))
        finally:
            db.close()
    elif kind == "header":
        with open(path, "r+b") as handle:
            handle.write(b"\x00" * 100)
    elif kind == "cut":
        os.truncate(path, os.path.getsize(path) // 2)
    else:
        interrupt(path)


# -- running the two commands --------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("p12") / "store"
    build(root)
    return root


@pytest.fixture
def root(built, tmp_path):
    copy = tmp_path / "store"
    shutil.copytree(built, copy)
    return copy


def own(root: Path) -> Path:
    """The folder of the workspace ``fall``."""
    registry = WorkspaceRegistry(root)
    return registry.path(registry.resolve("fall").workspace_id)


def knowledge(root, capsys, *workspace, options=()):
    code = knowledge_cli.main(["verify", "--actor", ACTOR, "--store", str(root),
                               *(("--workspace", *workspace) if workspace else ()), *options])
    said = capsys.readouterr()
    return code, said.out, said.err


def originals(root, capsys, *workspace):
    code = acquisition_cli.main(["originals", "verify", "--actor", ACTOR, "--store", str(root),
                                 *(("--workspace", *workspace) if workspace else ())])
    said = capsys.readouterr()
    return code, said.out, said.err


def clean(root, out, err):
    """No traceback and no path of the store in what a command said."""
    assert "Traceback" not in out + err
    assert str(root) not in out + err and str(root.resolve()) not in out + err


def digest(path: Path) -> bytes:
    import hashlib
    return hashlib.sha256(path.read_bytes()).digest()


def test_a_whole_store_is_whole_and_says_what_is_not_checked(root, capsys):
    for workspace in ((), ("fall",)):
        code, out, err = knowledge(root, capsys, *workspace)
        assert code == OK and "keine Probleme" in out, out
        assert "Inhaltsabgleich des Suchindex nicht geprüft" in out
        clean(root, out, err)
        code, out, err = originals(root, capsys, *workspace)
        assert code == OK and "1 ok, 0 failed" in out and "Inhaltsabgleich des Suchindex nicht geprüft" in out, out
        assert "DAMAGED" not in out and "NOT CHECKED" not in out
        clean(root, out, err)
    report = KnowledgeStore(context(root, "fall"), EVERYTHING).verify_store()
    assert report["problems"] == [] and not report["damaged"] and not report["unsettled"]
    assert report["notes"] == [store_check.FTS_CONTENT_NOTE]


MATRIX = [(name, kind) for name in store_check.FILES for kind in KINDS if kind != "fts" or name in FTS]


@pytest.mark.parametrize("name,kind", MATRIX)
def test_every_damage_of_every_database_is_named_with_its_file_and_nothing_is_repaired(root, capsys, name, kind):
    path = own(root) / name
    damage(path, kind)
    if kind == "interrupted":
        code, out, err = knowledge(root, capsys, "fall")
        assert code == OK and "keine Probleme" in out, out
        assert f"database {name}: a write was interrupted" in out and "the last saved state is restored" in out
        assert not Path(f"{path}-journal").exists() and store_check.examine(path) is None
        clean(root, out, err)
        return
    before = digest(path)
    # Damage inside the pages of the document index is found only on request (#207 Paket 13, stage D, owner
    # decision of 20.12.2026): without the option both commands say that it was not checked and end without it.
    inside = name == store_check.DOCUMENTS and kind in ("page", "index", "fts")
    if inside:
        code, out, err = knowledge(root, capsys, "fall")
        assert code == OK and "keine Probleme" in out and "--documents-index" in out, out
        clean(root, out, err)
        code, out, err = originals(root, capsys, "fall")
        assert code == OK and "DAMAGED" not in out and "NOTE    Der Dokumentindex" in out, out
        clean(root, out, err)
    code, out, err = knowledge(root, capsys, "fall", options=("--documents-index",) if inside else ())
    assert code == INTEGRITY, out
    assert f"database {name} is damaged" in out and "the way back is the last full backup" in out
    clean(root, out, err)
    if not inside:
        code, out, err = originals(root, capsys, "fall")
        assert code == INTEGRITY, out
        assert f"DAMAGED  database {name} is damaged" in out
        clean(root, out, err)
    assert digest(path) == before                 # named, never repaired or written
    report = KnowledgeStore(context(root, "fall"), EVERYTHING).verify_store(documents_index=inside)
    assert report["damaged"] and store_check.examine(path).line() in report["problems"], report["problems"]
    if name == "wissen.sqlite3":            # not opened: no further check runs
        assert report["problems"] == sorted([store_check.examine(path).line(), "the further checks did not run: "
                                             "they read database wissen.sqlite3 (see its line)"]), report["problems"]
    else:                                   # the further checks read a damaged one as before (fail closed)
        assert not any(p.startswith("the further checks did not run") for p in report["problems"])


@pytest.mark.parametrize("kind", ["interrupted", "page"])
@pytest.mark.parametrize("name", store_check.FILES)
def test_originals_verify_finds_it_too_and_restores_an_interrupted_write(root, capsys, name, kind):
    path = own(root) / name
    damage(path, kind)
    code, out, err = originals(root, capsys, "fall")
    clean(root, out, err)
    if kind == "page" and name == store_check.DOCUMENTS:   # its pages only on request (stage D, 20.12.2026)
        assert code == OK and "DAMAGED" not in out, out
        assert "„knowledge verify --documents-index“ (mit demselben --workspace) prüft ihn mit" in out, out
        return
    if kind == "page":
        assert code == INTEGRITY and f"database {name} is damaged" in out, out
        if name == "index.sqlite3":    # the index of originals is not opened
            assert "Verified no retrieval" in out
        return
    assert code == OK and f"NOTE    database {name}: a write was interrupted" in out and "restored" in out, out
    assert not Path(f"{path}-journal").exists() and store_check.examine(path) is None


def test_an_interrupted_write_is_restored_to_the_last_saved_state(root, capsys):
    """What the interrupted transaction deleted is there again; nothing of it remains."""
    path = own(root) / "cases.sqlite3"
    count = lambda: sqlite3.connect(f"file:{path}?mode=ro", uri=True).execute(  # noqa: E731
        "SELECT count(*) FROM cases").fetchone()[0]
    rows = count()
    assert rows == 30
    damage(path, "interrupted")
    assert knowledge(root, capsys, "fall")[0] == OK
    assert count() == rows


@pytest.mark.parametrize("name", store_check.PUBLIC_READ)
def test_a_workspace_checks_the_public_databases_it_reads_and_may_restore_them(root, capsys, name):
    path = root / name
    damage(path, "interrupted")
    code, out, err = knowledge(root, capsys, "fall")
    assert code == OK and f"database {name} of the public area: a write was interrupted" in out, out
    assert store_check.examine(path) is None
    damage(path, "header")
    for run in (knowledge, originals):
        code, out, err = run(root, capsys, "fall")
        assert code == INTEGRITY and f"database {name} of the public area is damaged" in out, out
        clean(root, out, err)
    assert "Verified 1 retrieval(s): 1 ok, 0 failed" in out       # its own index of originals is read all the same


@pytest.mark.parametrize("name", store_check.PUBLIC_READ)
def test_a_public_database_another_program_writes_holds_no_workspace_check(root, capsys, name):
    held = _hold(root / name, "exclusive")
    try:
        for run in (knowledge, originals):
            started = time.monotonic()
            code, out, err = run(root, capsys, "fall")
            assert time.monotonic() - started < 4
            assert code == PARTIAL and f"database {name} of the public area was not checked: another program " \
                                       "writes it now" in out, out
    finally:
        _end(held)


def test_a_workspace_does_not_check_public_databases_it_does_not_read(root, capsys):
    damage(root / "cases.sqlite3", "header")
    code, out, _ = knowledge(root, capsys, "fall")
    assert code == OK and "cases.sqlite3" not in out, out


@pytest.mark.parametrize("name", store_check.FILES)
def test_the_public_area_checks_every_workspace_but_restores_none(root, capsys, name):
    path = own(root) / name
    short = own(root).name[:8]
    damage(path, "interrupted")
    for run in (knowledge, originals):
        code, out, err = run(root, capsys)
        assert code == PARTIAL, out
        assert f"database {name} of the workspace {short}: a write was interrupted" in out, out
        assert f"'knowledge verify --workspace {short}' restores the last saved state" in out
        clean(root, out, err)
    assert Path(f"{path}-journal").exists() and store_check.examine(path).state == store_check.INTERRUPTED
    assert knowledge(root, capsys, "fall")[0] == OK                       # the workspace's own verify restores it
    damage(path, "header")
    code, out, _ = knowledge(root, capsys)
    assert code == INTEGRITY and f"database {name} of the workspace {short} is damaged" in out, out


def test_a_damaged_claim_index_is_not_also_an_unfinished_deletion(root, capsys):
    damage(own(root) / "aussagenindex.sqlite3", "header")
    code, out, _ = knowledge(root, capsys, "fall")
    assert code == INTEGRITY and "aussagenindex.sqlite3 is damaged" in out
    assert "claim index" not in out and "purge-derived" not in out, out


def test_an_interrupted_claim_index_is_restored_not_reported_as_unfinished_deletion(root, capsys):
    damage(own(root) / "aussagenindex.sqlite3", "interrupted")
    code, out, _ = knowledge(root, capsys, "fall")
    assert code == OK and "purge-derived" not in out, out


def _hold(path: Path, how: str) -> subprocess.Popen:
    """Another program that holds ``path``: ``exclusive`` (it writes its pages now) or ``reserved`` (it has begun a
    write, its journal exists but is not hot)."""
    child = (f"import sqlite3, sys, time\n"
             f"db = sqlite3.connect({str(path)!r}, isolation_level=None)\n"
             + ("db.execute('BEGIN EXCLUSIVE')\n" if how == "exclusive" else
                "db.execute('BEGIN IMMEDIATE')\n"
                "db.execute(\"CREATE TABLE IF NOT EXISTS held_by_another (x)\")\n")
             + "print('held', flush=True)\n"
             "time.sleep(60)\n")
    held = subprocess.Popen([sys.executable, "-c", child], stdout=subprocess.PIPE, text=True)
    assert held.stdout.readline().strip() == "held"
    return held


def _end(held: subprocess.Popen) -> None:
    held.kill()
    held.wait(timeout=LIMIT)


@pytest.mark.parametrize("name", store_check.FILES)
def test_a_database_another_program_writes_is_not_checked_and_nothing_waits(root, capsys, name):
    path = own(root) / name
    held = _hold(path, "exclusive")
    try:
        for run in (knowledge, originals):
            started = time.monotonic()
            code, out, err = run(root, capsys, "fall")
            took = time.monotonic() - started
            assert code == PARTIAL, out
            assert f"database {name} was not checked: another program writes it now; nothing restored" in out
            assert took < 4, took                  # the check does not wait; no store waits on what it named
            clean(root, out, err)
    finally:
        _end(held)
    assert knowledge(root, capsys, "fall")[0] == OK


def test_a_journal_that_is_not_hot_is_no_finding_and_is_left_alone(root, capsys):
    path = own(root) / "cases.sqlite3"
    journal = Path(f"{path}-journal")
    journal.write_bytes(b"")                       # left over, empty: not hot
    assert store_check.examine(path) is None and journal.exists()
    held = _hold(path, "reserved")                 # a writer that has begun: its journal is there, not hot
    try:
        assert journal.stat().st_size > 0
        assert store_check.examine(path) is None and journal.exists()
        code, out, _ = knowledge(root, capsys, "fall")
        assert code == OK and "cases.sqlite3" not in out, out
    finally:
        _end(held)


def test_a_link_or_a_folder_in_the_place_of_a_database_is_damage(root, capsys, tmp_path):
    path = own(root) / "graph.sqlite3"
    path.unlink()
    path.symlink_to(tmp_path / "elsewhere.sqlite3")
    assert store_check.examine(path).details == ("not a regular file",)
    code, out, _ = knowledge(root, capsys, "fall")
    assert code == INTEGRITY and "database graph.sqlite3 is damaged: not a regular file" in out, out
    path.unlink()
    path.mkdir()
    assert store_check.examine(path).state == store_check.DAMAGED


def test_a_write_that_cannot_be_restored_is_named_and_not_checked(root, capsys, monkeypatch):
    from open_intelligence.knowledge import store as knowledge_store
    from contextlib import contextmanager

    @contextmanager
    def refusing(*_):
        raise knowledge_store.KnowledgeError("this store cannot be opened now")
        yield
    monkeypatch.setattr(knowledge_store, "database_opener", lambda ctx, authority: refusing)
    path = own(root) / "graph.sqlite3"
    damage(path, "interrupted")
    code, out, _ = knowledge(root, capsys, "fall")
    assert code == PARTIAL and "database graph.sqlite3: a write was interrupted" in out and "not restored" in out
    code, out, _ = originals(root, capsys, "fall")
    assert code == PARTIAL and "NOT CHECKED" in out, out


def test_an_error_of_a_further_check_is_one_line_without_a_path(root, capsys, monkeypatch):
    def failing(self, db):
        raise sqlite3.DatabaseError(f"cannot read {self.ctx.root}/workspaces/x/wissen.sqlite3")
    monkeypatch.setattr(KnowledgeStore, "_takeover_problems", failing)
    code, out, err = knowledge(root, capsys, "fall")
    assert code == PARTIAL and "not every check ran: DatabaseError: cannot read workspaces/x/wissen.sqlite3" in out
    clean(root, out, err)


def test_without_full_text_checks_the_output_says_so(root, capsys, monkeypatch):
    monkeypatch.setattr(store_check, "FTS_CHECKED", False)
    code, out, _ = knowledge(root, capsys, "fall")
    assert code == OK and "older than 3.44: the search indexes of documents.sqlite3 and aussagenindex.sqlite3 were " \
                          "not checked" in out, out


def test_originals_verify_of_a_workspace_names_no_file_of_another_workspace(root, capsys):
    WorkspaceRegistry(root).create("anders", actor=ACTOR, purpose="test", protection="standard")
    other = WorkspaceRegistry(root).path(WorkspaceRegistry(root).resolve("anders").workspace_id)
    stray = other / "wissen" / "notiz.txt"
    stray.parent.mkdir(parents=True, exist_ok=True)
    stray.write_text("irgendetwas")
    code, out, _ = originals(root, capsys, "fall")
    assert code == OK and "UNKNOWN" not in out, out
    for workspace in (("anders",), ()):
        code, out, _ = originals(root, capsys, *workspace)
        assert f"UNKNOWN {stray.relative_to(root)}" in out, out
    mine = own(root) / "wissen" / "notiz.txt"
    mine.write_text("irgendetwas")
    (root / "fremd.bin").write_text("irgendetwas")
    code, out, _ = originals(root, capsys, "fall")
    assert code == INTEGRITY and f"UNKNOWN {mine.relative_to(root)}" in out and "UNKNOWN fremd.bin" in out
    assert f"UNKNOWN {stray.relative_to(root)}" not in out


def test_unreadable_block_data_has_its_own_sentence_in_the_redaktion():
    from open_intelligence.redaktion.messages import german
    for said in ("store_unavailable: the blocks of fall cannot be read (DatabaseError)",
                 "store_unavailable: the blocks cannot be read reliably (the key of the text versions and the tables "
                 "disagree)"):
        assert german(said).startswith("Die Sperrdaten (was hier gesperrt ist) sind derzeit nicht lesbar")
        assert "knowledge verify" in german(said)
    assert german("store_unavailable: OperationalError") == "Der Speicher der Originale ist derzeit nicht lesbar."


def test_a_database_that_is_not_made_yet_is_no_finding(root, capsys):
    for name in ("cases.sqlite3", "graph.sqlite3", "aussagenindex.sqlite3"):
        (own(root) / name).unlink()
        assert store_check.examine(own(root) / name) is None
    for run in (knowledge, originals):
        code, out, _ = run(root, capsys, "fall")
        assert code == OK and "DAMAGED" not in out and "is damaged" not in out, out
