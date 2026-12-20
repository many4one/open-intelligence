"""#207 Paket 13, finding E1, way B (owner decision of 20.12.2026): ``knowledge compact`` writes every database of the
scope anew (``VACUUM``), so that no piece of deleted text stays in the unused space of its pages, which
``secure_delete`` does not reach; every deletion says so in one German sentence until then.

What is proved here: a piece of a removed original that the document index's own removal left in the free space of
the file (found by a byte search over the file, reproduced with the index's own functions), and pieces put in the
unused gap of a page of every database, are nowhere after the compaction, in no file of the store (no rollback
journal, no WAL left); every row, row id and full-text entry is the same before and after; it refuses, changing
nothing, while the deletion lock is held, a deletion is open, another program writes, or the free space is too small;
an interrupted write of its own partition is restored first. Synthetic stores only; every child process has its own
time limit (K4 §5.3)."""

from __future__ import annotations

import contextlib
import json
import os
from pathlib import Path
import random
import shutil
import signal
import sqlite3
import struct
import subprocess
import sys

import pytest

from open_intelligence.cli_common import FAILED, INTEGRITY, OK, PARTIAL, context
from open_intelligence.data import compaction, scope as scopes, store_check
from open_intelligence.documents import index as index_module
from open_intelligence.documents.index import DocumentIndex
from open_intelligence.knowledge import cli as knowledge_cli, labels

from test_p11_index_removal import Piece, document, sha
from test_p12_wholeness import ACTOR, LIMIT, _end, _hold, build, clean, digest, interrupt, own

MARK = b"zqverdichtetzq"


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("p13v") / "store"
    build(root, documents=4, claims=10)
    return root


@pytest.fixture
def root(built, tmp_path):
    copy = tmp_path / "store"
    shutil.copytree(built, copy)
    return copy


def compact(root, capsys, *workspace, options=()):
    code = knowledge_cli.main(["compact", "--actor", ACTOR, "--store", str(root),
                               *(("--workspace", *workspace) if workspace else ()), *options])
    said = capsys.readouterr()
    return code, said.out, said.err


def databases(root: Path) -> list[Path]:
    """Every database file of the store: the public area's and every workspace's."""
    found = [root / name for name in store_check.FILES if (root / name).exists()]
    found += [own(root) / name for name in store_check.FILES if (own(root) / name).exists()]
    return found


def anywhere(root: Path, mark: bytes = MARK) -> list[str]:
    """Every file under ``root`` whose bytes hold ``mark`` (its name relative to ``root``)."""
    return sorted(str(p.relative_to(root)) for p in root.rglob("*")
                  if p.is_file() and not p.is_symlink() and mark in p.read_bytes())


def side_files(root: Path) -> list[str]:
    """Rollback journals, WAL and shared-memory files left anywhere under ``root``."""
    return sorted(str(p.relative_to(root)) for p in root.rglob("*")
                  if p.name.endswith(("-journal", "-wal", "-shm")))


def plant(path: Path, mark: bytes = MARK) -> int:
    """E1 as it is left in a file, constructed: ``mark`` written into the unused gap of a leaf page (between its cell
    pointers and its cell content), where a page rebuilt by SQLite keeps old bytes. No row holds it; SQLite's check
    does not look there. Returns the page number."""
    data = bytearray(path.read_bytes())
    size = struct.unpack(">H", data[16:18])[0] or 65536
    for number in range(2, len(data) // size + 1):
        base = (number - 1) * size
        kind = data[base]
        if kind not in (10, 13):
            continue
        cells = struct.unpack(">H", data[base + 3:base + 5])[0]
        start = struct.unpack(">H", data[base + 5:base + 7])[0] or 65536
        end_of_pointers = 8 + 2 * cells
        if start - end_of_pointers >= len(mark) + 8:
            at = base + end_of_pointers + 4
            data[at:at + len(mark)] = mark
            path.write_bytes(bytes(data))
            return number
    raise AssertionError(f"no leaf page of {path.name} has a gap")


def contents(path: Path) -> dict:
    """Every row of every table that is stored, with its row id where it has one (the full-text index's own tables
    included), read only."""
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        found = {}
        for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND sql NOT LIKE "
                                  "'CREATE VIRTUAL TABLE%' ORDER BY name").fetchall():
            quoted = '"' + name.replace('"', '""') + '"'
            try:
                rows = db.execute(f"SELECT rowid, * FROM {quoted} ORDER BY rowid").fetchall()
            except sqlite3.OperationalError:            # WITHOUT ROWID
                rows = sorted(db.execute(f"SELECT * FROM {quoted}").fetchall(), key=repr)
            found[name] = rows
        return found
    finally:
        db.close()


def whole(path: Path) -> None:
    db = sqlite3.connect(path, isolation_level=None)
    try:
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        for (name,) in db.execute("SELECT name FROM sqlite_master WHERE sql LIKE 'CREATE VIRTUAL TABLE%fts5%'"):
            db.execute(f"INSERT INTO \"{name}\"(\"{name}\", rank) VALUES ('integrity-check', 1)")
    finally:
        db.close()


# -- E1 reproduced with the document index's own removal -----------------------------------------------------------

SEEDS = [41, 48, 62] + list(range(200))       # the first three leave a piece on SQLite 3.53.1


def removed_with_a_piece_left(directory: Path, monkeypatch) -> tuple[DocumentIndex, list[bytes]]:
    """Originals of random length put into an index and half of them removed with ``remove_documents`` (secure_delete
    and FTS5 secure-delete on): SQLite moves cells of rows still there when it rebuilds a page and leaves their old
    copies below the new cell content; a row removed later is overwritten where it is then, not where it was. Returns
    the index and the markers of removed originals still found in the file's bytes."""
    monkeypatch.setattr(index_module, "PAUSE_SECONDS", 0)
    for seed in SEEDS:
        rnd = random.Random(seed)
        place = directory / f"s{seed}"
        index = DocumentIndex(place, scope="public")
        for n in range(1, 301):
            index.replace(sha(n), document=document(1),
                          chunks=[Piece(f"{n}-0", 0, f"zqm{n:05d}q " + "x" * rnd.randint(300, 1500))],
                          capture={"retrieval_id": f"r{n}", "provider": "local-file", "record_kind": "file",
                                   "record_id": f"f{n}.txt"})
        gone = rnd.sample(range(1, 301), 150)
        for n in gone:
            index.remove_documents([sha(n)])
        data = index.path.read_bytes()
        left = [f"zqm{n:05d}q".encode() for n in gone if f"zqm{n:05d}q".encode() in data]
        if left:
            return index, left
        shutil.rmtree(place)
    raise AssertionError("no seed left a piece in the free space: E1 not reproduced on this SQLite")


def test_a_removal_from_the_document_index_can_leave_a_piece_that_compaction_removes(root, tmp_path, monkeypatch,
                                                                                    capsys):
    index, left = removed_with_a_piece_left(tmp_path / "e1", monkeypatch)
    assert index.search(f'"{left[0].decode()}"', limit=5) == []          # no row and no search finds it
    with sqlite3.connect(index.path) as db:
        assert db.execute("SELECT count(*) FROM chunks WHERE instr(text, ?)", (left[0].decode(),)).fetchone()[0] == 0
    target = root / "documents.sqlite3"
    target.unlink()
    shutil.copyfile(index.path, target)               # the index with the piece as the public area's
    before = contents(target)
    assert left[0] in target.read_bytes()
    code, out, err = compact(root, capsys)
    assert code == OK, out
    clean(root, out, err)
    assert all(anywhere(root, mark) == [] for mark in left) and side_files(root) == []
    assert contents(target) == before
    whole(target)


# -- every database of the scope --------------------------------------------------------------------------------

def test_compaction_leaves_nothing_in_the_free_space_of_any_database_and_changes_no_row(root, capsys):
    paths = databases(root)
    assert sorted({p.name for p in paths}) == sorted(store_check.FILES)
    before = {p: contents(p) for p in paths}
    for path in paths:
        plant(path)
        whole(path)                                    # the check does not see it
    assert len(anywhere(root)) == len(paths)
    sizes = {p: p.stat().st_size for p in paths}
    code, out, err = compact(root, capsys)
    assert code == OK, out
    clean(root, out, err)
    assert anywhere(root) == [] and side_files(root) == []
    for path in paths:
        assert contents(path) == before[path], path.name            # every row, with its row id
        whole(path)
        assert path.stat().st_size <= sizes[path]
    lines = [line.strip() for line in out.splitlines()]
    for name in store_check.FILES:
        assert any(line.startswith(f"{name}: verdichtet, ") for line in lines), name
        assert any(line.startswith(f"{name} (Arbeitsbereich ") and ": verdichtet, " in line for line in lines), name
    assert lines[-1] == compaction.DONE
    assert lines[-1].startswith("Im freien Platz dieser Dateien steht nichts Gelöschtes mehr.")
    assert "auch das beim Verdichten gelöschte Rücksetzjournal" in lines[-1]      # this run's journal is not reached


def test_search_answers_the_same_after_compaction(root, capsys):
    ctx = context(root, None)
    asked = ['"Abschnitt"', '"Dokuments"', '"wort"']
    before = [[(h.sha256, h.chunk_id) for h in ctx.document_index().search(q, limit=50)] for q in asked]
    assert all(before)
    assert compact(root, capsys)[0] == OK
    assert [[(h.sha256, h.chunk_id) for h in ctx.document_index().search(q, limit=50)] for q in asked] == before


def test_a_workspace_compacts_its_own_databases_only(root, capsys):
    public, private = [p for p in databases(root) if p.parent == root], [p for p in databases(root) if p.parent != root]
    for path in public + private:
        plant(path)
    code, out, err = compact(root, capsys, "fall")
    assert code == OK, out
    clean(root, out, err)
    assert all(MARK in p.read_bytes() for p in public)
    assert all(MARK not in p.read_bytes() for p in private)
    assert "Arbeitsbereich" not in out                  # its own partition: no place named


def test_json_reports_size_and_time_per_database(root, capsys):
    code, out, _ = compact(root, capsys, options=("--json",))
    assert code == OK
    report = json.loads(out)
    assert report["complete"] is True and report["refused"] == "" and len(report["databases"]) == 12
    for entry in report["databases"]:
        assert entry["state"] == compaction.COMPACTED and entry["before"] >= entry["after"] > 0
        assert entry["seconds"] >= 0 and entry["where"] in ("", f"workspace {own(root).name[:8]}")
        assert entry["rewritten"] is True
    assert str(root) not in out


# -- refusals: nothing is changed --------------------------------------------------------------------------------

def snapshot(root: Path) -> dict:
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*.sqlite3")}


class _TooLong(Exception):
    pass


@contextlib.contextmanager
def time_limit(seconds: int):
    """A test step that would wait (a lock taken with waiting) ends after ``seconds`` (K4 §5.3)."""
    def ended(signum, frame):
        raise _TooLong(f"more than {seconds} s")
    earlier = signal.signal(signal.SIGALRM, ended)
    signal.alarm(seconds)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, earlier)


def test_refused_while_the_deletion_lock_is_held(root, capsys):
    before = snapshot(root)
    for exclusive in (False, True):
        with scopes.deletion_lock(root, exclusive=exclusive), time_limit(LIMIT):
            code, out, err = compact(root, capsys)
        assert code == FAILED and "eine Löschung oder ein Schreiben abgeleiteter Daten läuft gerade" in out
        clean(root, out, err)
    assert snapshot(root) == before


def test_refused_while_a_deletion_is_open(root, capsys, monkeypatch):
    from open_intelligence.acquisition import deletion
    monkeypatch.setattr(deletion, "pending", lambda store: [{"deletion": "x"}, {"unreadable": "y"}])
    before = snapshot(root)
    code, out, err = compact(root, capsys)
    assert code == FAILED and "2 Löschung(en) sind offen" in out and "originals purge-derived --confirm" in out
    clean(root, out, err)
    assert snapshot(root) == before


@pytest.mark.parametrize("name", store_check.FILES)
def test_refused_while_another_program_writes_any_database(root, capsys, name):
    before = snapshot(root)
    held = _hold(own(root) / name, "exclusive")
    try:
        code, out, err = compact(root, capsys)
    finally:
        _end(held)
    assert code == FAILED and f"Datenbank {name} (Arbeitsbereich " in out and "ein anderes Programm schreibt" in out
    clean(root, out, err)
    assert snapshot(root) == before


def test_refused_with_too_little_free_space(root, capsys, monkeypatch):
    real = shutil.disk_usage

    def little(path):
        usage = real(path)
        return type(usage)(usage.total, usage.used, 1024 * 1024)
    monkeypatch.setattr(compaction.shutil, "disk_usage", little)
    before = snapshot(root)
    code, out, err = compact(root, capsys)
    assert code == PARTIAL and "nicht genug freier Platz: gebraucht etwa" in out and "frei 1.0 MB" in out
    assert "nicht verdichtet (abgebrochen nach dem Fehler davor)" in out
    assert "nichts Gelöschtes mehr" not in out and compaction.DONE not in out     # said only when all are compacted
    clean(root, out, err)
    assert snapshot(root) == before


def test_the_free_space_wanted_counts_the_journal_and_the_temporary_copy(tmp_path, monkeypatch):
    path = tmp_path / "x.sqlite3"
    path.write_bytes(b"\0" * (10 * 1024 * 1024))
    monkeypatch.setenv("SQLITE_TMPDIR", str(tmp_path))      # one device: both
    real = shutil.disk_usage
    want = 2 * (10 * 1024 * 1024 + compaction.MARGIN)
    for free, refused in ((want - 1, True), (want, False)):
        monkeypatch.setattr(compaction.shutil, "disk_usage",
                            lambda p, free=free: type(real(p))(real(p).total, real(p).used, free))
        assert bool(compaction.space_wanting(path)) is refused


def test_an_interrupted_write_of_its_own_is_restored_first_one_of_a_workspace_refuses(root, capsys):
    interrupt(root / "wissen.sqlite3")
    code, out, err = compact(root, capsys, "fall")
    assert code == OK, out                              # the workspace reads the public area but compacts its own
    interrupt(own(root) / "cases.sqlite3")
    before = snapshot(root)
    code, out, err = compact(root, capsys)
    assert code == FAILED and "ein Schreiben wurde unterbrochen" in out and "knowledge verify --workspace" in out
    assert snapshot(root) == before                     # the public area's own hot journal is not touched either
    assert (root / "wissen.sqlite3-journal").exists()
    code, out, err = compact(root, capsys, "fall")
    assert code == OK and "Wiederhergestellt (ein Schreiben war unterbrochen): cases.sqlite3" in out
    clean(root, out, err)
    code, out, err = compact(root, capsys)
    assert code == OK and "Wiederhergestellt (ein Schreiben war unterbrochen): wissen.sqlite3" in out
    assert side_files(root) == []


def test_an_interrupted_write_that_cannot_be_restored_refuses(root, capsys, monkeypatch):
    interrupt(root / "cases.sqlite3")
    monkeypatch.setattr(compaction.store_check, "restore",
                        lambda opener, where, directory, scope, name, content: store_check.Finding(
                            name, store_check.INTERRUPTED, (), 0, where))
    before = snapshot(root)
    code, out, err = compact(root, capsys)
    assert code == FAILED and "cases.sqlite3: ein Schreiben wurde unterbrochen und ließ sich nicht zurücksetzen" in out
    clean(root, out, err)
    assert snapshot(root) == before and (root / "cases.sqlite3-journal").exists()


def test_a_count_that_differs_afterwards_or_a_finding_of_the_check_is_named(root, capsys, monkeypatch):
    real = compaction.counts
    calls = []

    def changed(db):
        found = real(db)
        calls.append(1)
        if len(calls) == 2:
            found = dict(found, **{next(iter(found)): -1})
        return found
    monkeypatch.setattr(compaction, "counts", changed)
    code, out, _ = compact(root, capsys)
    assert code == INTEGRITY and "ist danach eine andere" in out and "ohne dass ein anderes Programm geschrieben" in out
    assert compaction.DONE not in out
    monkeypatch.undo()
    real_check = compaction.store_check.LIMIT
    monkeypatch.setattr(compaction, "_checked", lambda db: ["row 1 missing from index x"])
    code, out, _ = compact(root, capsys)
    assert code == INTEGRITY and "die Prüfung danach (integrity_check) fand etwas" in out
    assert compaction.DONE not in out
    assert real_check == store_check.LIMIT


def test_a_write_by_another_program_between_counting_and_vacuum_is_no_damage(root, capsys, monkeypatch):
    """Finding A4 of the final review: counting before and VACUUM cannot be one transaction. A program that writes the
    database between them (here: one row) changes the count without any damage. SQLite reports that write
    (``PRAGMA data_version``): exit 3 with its own sentence, not 5; the databases after it are not run."""
    real = compaction.counts
    calls = []

    def counted(db):
        found = real(db)
        calls.append(1)
        if len(calls) == 1:                                   # another program writes, after the counting
            path = db.execute("PRAGMA database_list").fetchall()[0][2]
            other = sqlite3.connect(path, isolation_level=None)
            try:
                other.execute("CREATE TABLE zz_fremd (x)")
                other.execute("INSERT INTO zz_fremd VALUES (1)")
            finally:
                other.close()
        return found
    monkeypatch.setattr(compaction, "counts", counted)
    code, out, err = compact(root, capsys)
    assert code == PARTIAL, out
    first = next(line for line in out.splitlines() if line.strip().split(":")[0] in store_check.FILES)
    assert "verdichtet, während ein anderes Programm sie schrieb" in first and "nicht vergleichbar" in first
    assert "nicht verdichtet (abgebrochen nach dem Fehler davor)" in out
    assert "beschädigt" not in out and "ist danach eine andere" not in out and compaction.DONE not in out
    clean(root, out, err)


def test_a_finding_of_the_check_stays_damage_also_when_another_program_wrote(root, capsys, monkeypatch):
    real = compaction.counts
    calls = []

    def counted(db):
        found = real(db)
        calls.append(1)
        if len(calls) == 1:
            path = db.execute("PRAGMA database_list").fetchall()[0][2]
            other = sqlite3.connect(path, isolation_level=None)
            try:
                other.execute("CREATE TABLE zz_fremd (x)")
            finally:
                other.close()
        return found
    monkeypatch.setattr(compaction, "counts", counted)
    monkeypatch.setattr(compaction, "_checked", lambda db: ["row 1 missing from index x"])
    code, out, _ = compact(root, capsys)
    assert code == INTEGRITY and "die Prüfung danach (integrity_check) fand etwas" in out


def grow(path: Path, megabytes: int = 2) -> None:
    """Free pages at the end of a database (a table filled and dropped): ``VACUUM`` makes the file smaller, so the size
    said after it shows that the file was written anew. No row changes."""
    db = sqlite3.connect(path, isolation_level=None)
    try:
        db.execute("CREATE TABLE zz_frei (x)")
        db.execute("INSERT INTO zz_frei VALUES (zeroblob(?))", (megabytes * 1024 * 1024,))
        db.execute("DROP TABLE zz_frei")
    finally:
        db.close()


def test_a_failure_after_the_vacuum_is_said_as_compacted_and_not_checked(root, capsys, monkeypatch):
    """Finding N1 of the final review's correction 1: a step after the VACUUM that fails (here: another program holds
    the file when the check runs) is said as compacted and not checked, never as "nichts geändert"; exit 3
    (provisionally, question 6), no closing line, the databases after it are not run. The size after is the file's
    size after the VACUUM, smaller than before (final review K2-3); the JSON says the file was written anew (K2-4)."""
    first_file = root / store_check.FILES[0]
    grow(first_file)
    grown = first_file.stat().st_size
    real = compaction._checked

    def held(db):
        path = db.execute("PRAGMA database_list").fetchall()[0][2]
        other = sqlite3.connect(path, isolation_level=None, timeout=0)
        try:
            other.execute("BEGIN EXCLUSIVE")
            db.execute("PRAGMA busy_timeout = 0")
            return real(db)
        finally:
            other.close()
    monkeypatch.setattr(compaction, "_checked", held)
    code, out, err = compact(root, capsys)
    assert code == PARTIAL, out
    first = next(line for line in out.splitlines() if line.strip().split(":")[0] in store_check.FILES)
    assert ("verdichtet, doch die Prüfung danach ließ sich nicht ausführen (ein anderes Programm benutzt die Datei); "
            "nicht geprüft. „knowledge verify --documents-index“ prüft ihren Aufbau, die Zahl der Zeilen vorher kennt "
            "es nicht (") in first, first
    assert first.strip().startswith(store_check.FILES[0] + ":")
    after = first_file.stat().st_size
    assert after < grown and compaction._size(after) != compaction._size(grown)
    assert f"({compaction._size(grown)} → {compaction._size(after)}, " in first, first
    assert "nichts geändert" not in out and "beschädigt" not in out
    assert "nicht verdichtet (abgebrochen nach dem Fehler davor)" in out and compaction.DONE not in out
    clean(root, out, err)
    grow(first_file)
    code, out, err = compact(root, capsys, options=("--json",))
    assert code == PARTIAL, out
    entry = json.loads(out)["databases"][0]
    assert entry["name"] == store_check.FILES[0] and entry["state"] == compaction.REFUSED
    assert entry["rewritten"] is True and "nicht geprüft" in entry["detail"]
    assert all(e["rewritten"] is False for e in json.loads(out)["databases"][1:])


# Final review K2-1/K2-2: the VACUUM itself fails because another program holds the file (a write transaction begun,
# ``BEGIN IMMEDIATE``): nothing is written, so the line says "nichts geändert", never "nicht geprüft", for every
# database of both partitions, also ``index.sqlite3``, whose store passes SQLite's "busy" on inside its own error.
TARGETS = [(public, name) for public in (True, False) for name in store_check.FILES]


@pytest.mark.parametrize("public,name", TARGETS, ids=[f"{'public' if p else 'workspace'}-{n}" for p, n in TARGETS])
def test_a_vacuum_another_program_holds_off_changes_nothing(root, capsys, monkeypatch, public, name):
    target = (root if public else own(root)) / name
    assert target.exists()
    where = "" if public else f"workspace {own(root).name[:8]}"
    monkeypatch.setattr(compaction, "BUSY_MS", 50)
    real = compaction.counts
    holders = []

    def counted(db):
        found = real(db)
        path = Path(db.execute("PRAGMA database_list").fetchall()[0][2])
        if not holders and path.resolve() == target.resolve():     # counted before the VACUUM: now it is held
            other = sqlite3.connect(path, isolation_level=None, timeout=0)
            other.execute("BEGIN IMMEDIATE")
            holders.append(other)
        return found
    monkeypatch.setattr(compaction, "counts", counted)
    before = digest(target)
    try:
        code, out, err = compact(root, capsys, options=("--json",))
    finally:
        for other in holders:
            other.close()
    assert holders, "the database was not reached"
    assert code == PARTIAL, out
    entry = next(e for e in json.loads(out)["databases"] if e["name"] == name and e["where"] == where)
    assert entry["state"] == compaction.REFUSED and entry["rewritten"] is False
    assert entry["detail"] == "nicht verdichtet: ein anderes Programm benutzt die Datei; nichts geändert", entry
    assert digest(target) == before
    clean(root, out, err)
    holders.clear()                                                # the same without --json
    try:
        code, out, err = compact(root, capsys)
    finally:
        for other in holders:
            other.close()
    line = next(line.strip() for line in out.splitlines()
                if line.strip().startswith(compaction._place(name, where) + ":"))
    assert line.endswith(": nicht verdichtet: ein anderes Programm benutzt die Datei; nichts geändert"), line
    assert code == PARTIAL and "nicht geprüft" not in out and compaction.DONE not in out
    assert digest(target) == before
    clean(root, out, err)


def test_any_other_failure_after_the_vacuum_is_said_as_not_checked_too(root, capsys, monkeypatch):
    real = compaction.counts
    calls = []

    def counted(db):
        calls.append(1)
        if len(calls) == 2:                                   # the counting after the VACUUM
            raise RuntimeError("after")
        return real(db)
    monkeypatch.setattr(compaction, "counts", counted)
    code, out, err = compact(root, capsys)
    assert code == PARTIAL, out
    assert "verdichtet, doch die Prüfung danach ließ sich nicht ausführen (RuntimeError); nicht geprüft" in out
    assert "nichts geändert" not in out and compaction.DONE not in out
    monkeypatch.undo()
    calls.clear()

    def before_it(db):                                        # a failure before the VACUUM: nothing changed
        raise RuntimeError("before")
    monkeypatch.setattr(compaction, "counts", before_it)
    code, out, err = compact(root, capsys)
    assert code == PARTIAL and "nicht verdichtet (RuntimeError); nichts geändert" in out and "nicht geprüft" not in out
    clean(root, out, err)


def test_an_error_of_sqlite_after_the_vacuum_is_said_as_not_checked(root, capsys, monkeypatch):
    """The same for SQLite's own error, raised after the VACUUM of a database whose connection passes it on as it is
    (``documents.sqlite3``); the databases before it are compacted."""
    real = compaction.counts
    seen = {}

    def counted(db):
        name = Path(db.execute("PRAGMA database_list").fetchall()[0][2]).name
        seen[name] = seen.get(name, 0) + 1
        if name == "documents.sqlite3" and seen[name] == 2:
            raise sqlite3.OperationalError("disk I/O error")
        return real(db)
    monkeypatch.setattr(compaction, "counts", counted)
    code, out, err = compact(root, capsys)
    assert code == PARTIAL, out
    line = next(line for line in out.splitlines() if line.strip().startswith("documents.sqlite3:"))
    assert "verdichtet, doch die Prüfung danach ließ sich nicht ausführen (OperationalError); nicht geprüft" in line
    assert "nichts geändert" not in out and compaction.DONE not in out
    clean(root, out, err)


def _first_entry(out: str) -> dict:
    entries = json.loads(out)["databases"]
    assert entries[0]["name"] == store_check.FILES[0], entries
    assert all(e["rewritten"] is False and e["state"] == compaction.NOT_RUN for e in entries[1:]), entries
    return entries[0]


def test_a_file_written_anew_but_refused_says_rewritten_in_json(root, capsys, monkeypatch):
    """Final review K3-1 and K3-3: when the VACUUM ran but the check after it found something, a count differed, or
    another program wrote meanwhile, the state is "refused", yet the JSON says the file was written anew
    (``rewritten`` true), in each of the three cases. The sentence for a differing count names, in full, what
    ``knowledge verify --documents-index`` can still do."""
    real = compaction.counts
    calls, first_table = [], []

    def changed(db):
        found = real(db)
        calls.append(1)
        if len(calls) == 2:                                   # the counting after the first VACUUM
            first_table.append(next(iter(found)))
            found = dict(found, **{first_table[0]: -1})
        return found
    monkeypatch.setattr(compaction, "counts", changed)
    code, out, err = compact(root, capsys, options=("--json",))
    assert code == INTEGRITY, out
    entry = _first_entry(out)
    assert entry["state"] == compaction.REFUSED and entry["rewritten"] is True, entry
    assert entry["detail"] == (
        f"verdichtet, aber die Zahl der Zeilen von {first_table[0]} ist danach eine andere, ohne dass ein anderes "
        "Programm geschrieben hat; „knowledge verify --documents-index“ prüft ihren Aufbau, die Zahl der Zeilen "
        "vorher kennt es nicht"), entry
    clean(root, out, err)
    calls.clear()
    first_table.clear()
    code, out, err = compact(root, capsys)                    # the same sentence in the plain output
    line = next(line.strip() for line in out.splitlines() if line.strip().startswith(store_check.FILES[0] + ":"))
    assert code == INTEGRITY and line.endswith(
        f"verdichtet, aber die Zahl der Zeilen von {first_table[0]} ist danach eine andere, ohne dass ein anderes "
        "Programm geschrieben hat; „knowledge verify --documents-index“ prüft ihren Aufbau, die Zahl der Zeilen "
        "vorher kennt es nicht"), line
    assert "prüft sie" not in out
    clean(root, out, err)
    monkeypatch.undo()

    monkeypatch.setattr(compaction, "_checked", lambda db: ["row 1 missing from index x"])
    code, out, err = compact(root, capsys, options=("--json",))
    assert code == INTEGRITY, out
    entry = _first_entry(out)
    assert entry["state"] == compaction.REFUSED and entry["rewritten"] is True, entry
    assert "die Prüfung danach (integrity_check) fand etwas" in entry["detail"], entry
    clean(root, out, err)
    monkeypatch.undo()

    real = compaction.counts
    calls.clear()

    def written(db):
        found = real(db)
        calls.append(1)
        if len(calls) == 1:                                   # another program writes, after the counting
            path = db.execute("PRAGMA database_list").fetchall()[0][2]
            other = sqlite3.connect(path, isolation_level=None)
            try:
                other.execute("CREATE TABLE zz_fremd_json (x)")
                other.execute("INSERT INTO zz_fremd_json VALUES (1)")
            finally:
                other.close()
        return found
    monkeypatch.setattr(compaction, "counts", written)
    code, out, err = compact(root, capsys, options=("--json",))
    assert code == PARTIAL, out
    entry = _first_entry(out)
    assert entry["state"] == compaction.REFUSED and entry["rewritten"] is True, entry
    assert entry["detail"].startswith(compaction.WRITTEN_MEANWHILE), entry
    clean(root, out, err)


def test_an_error_of_sqlite_before_the_vacuum_that_is_not_busy_is_not_called_busy(root, capsys, monkeypatch):
    """Final review K3-2: SQLite's own error before or in the VACUUM that is not "busy" (here: the VACUUM interrupted
    at once by a progress handler, ``SQLITE_INTERRUPT``, on the documents database made larger first) names that
    error, says nothing changed, never another program; the file keeps its bytes."""
    target = root / "documents.sqlite3"
    grow(target)
    before = digest(target)
    real = compaction.counts
    seen = {}

    def counted(db):
        found = real(db)
        name = Path(db.execute("PRAGMA database_list").fetchall()[0][2]).name
        seen[name] = seen.get(name, 0) + 1
        if name == "documents.sqlite3" and seen[name] == 1:   # counted before the VACUUM: interrupt what follows
            db.set_progress_handler(lambda: 1, 1)
        return found
    monkeypatch.setattr(compaction, "counts", counted)
    code, out, err = compact(root, capsys, options=("--json",))
    assert code == PARTIAL, out
    entry = next(e for e in json.loads(out)["databases"] if e["name"] == "documents.sqlite3" and e["where"] == "")
    assert entry["state"] == compaction.REFUSED and entry["rewritten"] is False, entry
    assert entry["detail"] == "nicht verdichtet (SQLITE_INTERRUPT); nichts geändert", entry
    assert "ein anderes Programm" not in entry["detail"] and "nicht geprüft" not in out
    assert digest(target) == before
    clean(root, out, err)
    seen.clear()
    code, out, err = compact(root, capsys)                    # the same without --json
    line = next(line.strip() for line in out.splitlines() if line.strip().startswith("documents.sqlite3:"))
    assert line.endswith(": nicht verdichtet (SQLITE_INTERRUPT); nichts geändert"), line
    assert code == PARTIAL and "ein anderes Programm" not in out and compaction.DONE not in out
    assert digest(target) == before
    clean(root, out, err)


def test_without_another_write_the_version_stays_through_the_own_vacuum(tmp_path):
    """``PRAGMA data_version`` is not changed by the connection's own VACUUM, only by another connection's commit."""
    path = tmp_path / "v.sqlite3"
    db = sqlite3.connect(path, isolation_level=None)
    try:
        db.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT)")
        db.execute("INSERT INTO t (v) VALUES ('a')")
        seen = compaction._version(db)
        db.execute("VACUUM")
        assert compaction._version(db) == seen
        other = sqlite3.connect(path, isolation_level=None)
        try:
            other.execute("INSERT INTO t (v) VALUES ('b')")
        finally:
            other.close()
        assert compaction._version(db) != seen
    finally:
        db.close()


def test_a_database_at_an_older_format_is_not_brought_up_to_date(root, capsys):
    """Compaction never migrates (``sqlite_schema.reading_only``): a database behind its store's format is left as it
    is, and so is every database after it."""
    path = root / "documents.sqlite3"
    db = sqlite3.connect(path, isolation_level=None)
    try:
        current = db.execute("PRAGMA user_version").fetchone()[0]
        db.execute(f"PRAGMA user_version = {current - 1}")
    finally:
        db.close()
    before = snapshot(root)
    code, out, err = compact(root, capsys)
    assert code == PARTIAL and "documents.sqlite3: nicht verdichtet: die Datenbank hat ein älteres Format" in out
    clean(root, out, err)
    assert snapshot(root)["documents.sqlite3"] == before["documents.sqlite3"]


# -- row ids ------------------------------------------------------------------------------------------------------

def test_vacuum_numbers_only_a_table_without_integer_primary_key_and_index_anew_and_such_a_table_refuses(tmp_path):
    """Why ``renumbered`` exists: plain VACUUM keeps the row ids of a table with an INTEGER PRIMARY KEY or with any
    index, and numbers those of a table with neither anew. None of the stores has such a table with gaps."""
    path = tmp_path / "r.sqlite3"
    db = sqlite3.connect(path, isolation_level=None)
    try:
        db.execute("CREATE TABLE plain (v TEXT)")
        db.execute("CREATE TABLE keyed (id INTEGER PRIMARY KEY, v TEXT)")
        db.execute("CREATE TABLE indexed (v TEXT)")
        db.execute("CREATE INDEX indexed_v ON indexed (v)")
        db.execute("CREATE TABLE text_key (k TEXT PRIMARY KEY, v TEXT)")
        db.execute("CREATE TABLE no_rowid (k TEXT PRIMARY KEY, v TEXT) WITHOUT ROWID")
        db.execute("CREATE TABLE counted (id INTEGER PRIMARY KEY AUTOINCREMENT, v TEXT)")
        for table in ("plain", "keyed", "indexed", "text_key", "counted"):
            for i in range(1, 7):
                db.execute(f"INSERT INTO {table} (rowid, v) VALUES (?, ?)" if table != "text_key" else
                           "INSERT INTO text_key (rowid, k, v) VALUES (?, ?, ?)",
                           (i, f"v{i}") if table != "text_key" else (i, f"k{i}", f"v{i}"))
            db.execute(f"DELETE FROM {table} WHERE rowid IN (2, 4)")
        db.execute("INSERT INTO no_rowid VALUES ('a', 'b')")
        assert compaction.renumbered(db) == ["plain"]           # text_key has an index (its primary key's)
        ids = {t: [r[0] for r in db.execute(f"SELECT rowid FROM {t} ORDER BY rowid")]
               for t in ("plain", "keyed", "indexed", "text_key", "counted")}
        db.execute("VACUUM")
        after = {t: [r[0] for r in db.execute(f"SELECT rowid FROM {t} ORDER BY rowid")] for t in ids}
        assert after["plain"] == [1, 2, 3, 4] != ids["plain"]
        assert {t: after[t] for t in ids if t != "plain"} == {t: ids[t] for t in ids if t != "plain"}
        assert compaction.renumbered(db) == []                    # 1..n now
    finally:
        db.close()


def test_a_row_id_of_zero_or_below_counts_as_numbered_anew(tmp_path):
    """Finding A5 of the final review: row ids {-1, 2} have count 2 and highest 2, yet VACUUM makes them {1, 2}."""
    path = tmp_path / "n.sqlite3"
    db = sqlite3.connect(path, isolation_level=None)
    try:
        for name, ids in (("negative", (-1, 2)), ("zero", (0, 2)), ("gap", (1, 3)), ("plain", (1, 2))):
            db.execute(f"CREATE TABLE {name} (v TEXT)")
            for i in ids:
                db.execute(f"INSERT INTO {name} (rowid, v) VALUES (?, 'x')", (i,))
        assert compaction.renumbered(db) == ["gap", "negative", "zero"]
        db.execute("VACUUM")
        assert [r[0] for r in db.execute("SELECT rowid FROM negative ORDER BY rowid")] == [1, 2]
    finally:
        db.close()


def test_no_table_of_any_store_would_be_numbered_anew(root):
    for path in databases(root):
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name <> "
                                      "'sqlite_sequence' AND sql NOT LIKE 'CREATE VIRTUAL TABLE%'").fetchall():
                quoted = '"' + name.replace('"', '""') + '"'
                keyed = [c for c in db.execute(f"PRAGMA table_xinfo({quoted})") if c[5]]
                indexed = db.execute(f"PRAGMA index_list({quoted})").fetchall()
                assert indexed or (len(keyed) == 1 and str(keyed[0][2]).upper() == "INTEGER"), (path.name, name)
        finally:
            db.close()


def test_a_table_that_would_be_numbered_anew_refuses_its_database(root, capsys, monkeypatch):
    monkeypatch.setattr(compaction, "renumbered", lambda db: ["plain"])
    before = snapshot(root)
    code, out, err = compact(root, capsys)
    assert code == PARTIAL and "die Tabelle(n) plain bekämen neue Zeilennummern" in out
    assert snapshot(root) == before


# -- the sentence every deletion adds ------------------------------------------------------------------------------

def test_the_sentence_names_the_command_and_is_german():
    assert "knowledge compact" in compaction.FREE_SPACE and "freien Platz" in compaction.FREE_SPACE
    assert compaction.FREE_SPACE in labels.deletion_notes({"kind": "text_version", "mode": "deleted"})
    assert compaction.FREE_SPACE not in labels.deletion_notes({"kind": "claim", "mode": "blocked"})


def test_help_is_german(capsys):
    with pytest.raises(SystemExit):
        knowledge_cli.main(["compact", "--help"])
    out = capsys.readouterr().out
    assert "Schreibt jede Datenbank" in out


def test_no_new_connection_outside_the_stores():
    source = Path(compaction.__file__).read_text()
    assert "sqlite3.connect" not in source


def test_messages_name_no_path(root, capsys):
    code, out, err = compact(root, capsys)
    assert code == OK
    clean(root, out, err)
    assert os.sep + "workspaces" not in out
