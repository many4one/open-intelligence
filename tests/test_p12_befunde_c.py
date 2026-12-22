"""#207 Paket 12: what the review of Teil C found (p12-befunde-C.md W1, K1 to K4), each held by a test.

- W1: a store whose path holds ``#``, ``?`` or ``%``: every read-only connection opens the store's own file (the URI
  is built from the escaped absolute path), so damage and an interrupted write refuse every check, a block for a
  legal reason is seen, and no file is made beside the store.
- K1: a database that cannot be opened for lack of permission refuses the check before an output to third parties
  with its own line.
- K2: a way that catches the refusal of its check and releases anyway is still checked in the release.
- K3: the FtM export refused by the check ends with exit 4, as every other way out.
- K4: the Redaktion's sentences name the public area, send damage to the backup and a marks table that cannot be
  read to ``knowledge verify``.

Synthetic stores only, network refused by the suite's guard; every child process has its own time limit."""

import os
from pathlib import Path
import shutil
import sqlite3

import pytest

from open_intelligence import cli_common
from open_intelligence.data import blocks, claim_index, output, protection, sqlite_schema, store_check
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.protection import Output
from open_intelligence.knowledge import cli as knowledge_cli
from open_intelligence.knowledge.store import KnowledgeStore
from open_intelligence.redaktion.messages import german

from test_k1_regressions import rep
from test_p12_passing_on import (ACTOR, LIBRARY, article, built, ftm, made, own, root, stale,  # noqa: F401
                                 without_a_mark)
from test_p12_wholeness import interrupt
from test_shared_use import library

ODD = ["a#b", "a?b", "a%41b", "a b"]


def _beside(folder: Path) -> list[str]:
    return sorted(p.name for p in folder.iterdir())


def _odd_store(built, tmp_path, name) -> Path:   # noqa: F811
    copy = tmp_path / name / "store"
    shutil.copytree(built[0], copy)
    return copy


# -- W1: the read-only URI ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("name", ODD)
def test_a_read_only_connection_opens_the_file_itself_whatever_its_folder_is_called(tmp_path, name):
    folder = tmp_path / name
    folder.mkdir()
    path = folder / "x.sqlite3"
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE t (v)")
    db.execute("INSERT INTO t VALUES ('da')")
    db.commit()
    db.close()
    before = _beside(tmp_path)
    reading = sqlite_schema.open_read_only(path)
    try:
        assert reading.execute("SELECT v FROM t").fetchall() == [("da",)]
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            reading.execute("INSERT INTO t VALUES ('neu')")
    finally:
        reading.close()
    assert _beside(tmp_path) == before and _beside(folder) == ["x.sqlite3"]


@pytest.mark.parametrize("name", ODD)
def test_damage_and_an_interrupted_write_are_found_whatever_the_folder_is_called(tmp_path, name):
    folder = tmp_path / name
    folder.mkdir()
    for file in ("kaputt.sqlite3", "offen.sqlite3"):
        db = sqlite3.connect(folder / file)
        db.execute("CREATE TABLE t (v)")
        db.execute("CREATE INDEX t_v ON t (v)")
        db.executemany("INSERT INTO t VALUES (?)", [(f"zeile {i}",) for i in range(200)])
        db.commit()
        db.close()
    stale(folder / "kaputt.sqlite3")
    interrupt(folder / "offen.sqlite3")
    journal = Path(f"{folder / 'offen.sqlite3'}-journal").read_bytes()
    before = _beside(tmp_path)
    assert store_check.examine(folder / "kaputt.sqlite3").state == store_check.DAMAGED
    assert store_check.examine(folder / "offen.sqlite3").state == store_check.INTERRUPTED
    assert Path(f"{folder / 'offen.sqlite3'}-journal").read_bytes() == journal
    assert _beside(tmp_path) == before


@pytest.mark.parametrize("name", ["x#y", "x?y", "x%41y"])
def test_every_check_of_a_store_under_such_a_folder_sees_its_own_databases(built, made, tmp_path, name):  # noqa: F811
    root = _odd_store(built, tmp_path, name)
    before = _beside(tmp_path)
    # the stale index: the check before an output refuses, and so does the article export
    path = own(root) / "wissen.sqlite3"
    stale(path)
    out = tmp_path / name / "aus"
    code, said = article(root, made, out)
    assert code != 0 and "database wissen.sqlite3 is damaged" in said and not os.path.lexists(out), said
    assert knowledge_cli.main(["verify", "--actor", ACTOR, "--store", str(root), "--workspace", LIBRARY]) \
        == cli_common.INTEGRITY
    assert _beside(tmp_path) == before, "a file was made beside the store"


@pytest.mark.parametrize("name", ["x#y", "x?y"])
def test_an_interrupted_write_under_such_a_folder_refuses_and_is_not_rolled_back_by_the_export(built, made, tmp_path,
                                                                                               name):  # noqa: F811
    root = _odd_store(built, tmp_path, name)
    before = _beside(tmp_path)
    path = own(root) / "wissen.sqlite3"
    interrupt(path)
    journal = Path(f"{path}-journal").read_bytes()
    out = tmp_path / name / "aus"
    code, said = article(root, made, out)
    assert code != 0 and "a write was interrupted" in said and not os.path.lexists(out), said
    assert Path(f"{path}-journal").read_bytes() == journal
    assert _beside(tmp_path) == before


def test_a_block_for_a_legal_reason_is_seen_under_such_a_folder(built, tmp_path):  # noqa: F811
    barred = {}
    for name in ("plain", "x#y", "x?y"):
        root = _odd_store(built, tmp_path, name)
        knowledge, _ = library(root)
        knowledge.block("claim", 1, reason="legal_requirement", actor=ACTOR)
        ctx = cli_common.context(str(root), LIBRARY)
        db = sqlite3.connect(own(root) / "wissen.sqlite3")
        try:
            shas = {row[0] for row in db.execute("SELECT DISTINCT original_sha256 FROM text_versions")}
        finally:
            db.close()
        barred[name] = blocks.passing_on_barred(ctx, shas)
    assert barred["plain"] and set(barred["plain"].values()) == {"legal_requirement"}
    assert barred["x#y"] == barred["x?y"] == barred["plain"]
    assert not (tmp_path / "x").exists()


def test_a_read_only_knowledge_store_and_claim_index_read_their_own_file_under_such_a_folder(built, tmp_path):  # noqa: F811
    root = _odd_store(built, tmp_path, "x#y")
    before = _beside(tmp_path)
    ctx = cli_common.context(str(root), LIBRARY)
    with KnowledgeStore(ctx, rep.AUTH, read_only=True)._db() as db:
        assert db.execute("SELECT count(*) FROM claims").fetchone()[0] > 0
    index = claim_index.ClaimIndex(tmp_path / "x#y" / "index", scope="public")
    with index._db(write=True):
        pass
    with index._db() as db:
        assert db.execute("SELECT 1").fetchone() == (1,)
    assert _beside(tmp_path) == before


# -- K1: a database that cannot be opened --------------------------------------------------------------------------

@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root opens a file of mode 000")
@pytest.mark.parametrize("public", [False, True])
def test_a_database_that_cannot_be_opened_refuses_the_output_with_its_own_line(root, made, tmp_path, public):  # noqa: F811
    path = (root if public else own(root)) / "wissen.sqlite3"
    path.chmod(0)
    try:
        with pytest.raises(StoreError) as refused:
            store_check.before_passing_on(cli_common.context(str(root), LIBRARY))
        place = " of the public area" if public else ""
        assert refused.value.code == "store_unavailable"
        assert f"database wissen.sqlite3{place} cannot be opened (no permission?); nothing is put out" \
            in refused.value.detail
        out = tmp_path / "aus"
        code, said = article(root, made, out)
        assert code != 0 and "cannot be opened (no permission?)" in said and not os.path.lexists(out), said
    finally:
        path.chmod(0o600)


# -- K2: the fallback checks even after a refusal that was caught ------------------------------------------------

def test_a_release_after_a_caught_refusal_of_the_check_is_checked_again(root, made, tmp_path):  # noqa: F811
    stale(own(root) / "cases.sqlite3")
    ctx = cli_common.context(str(root), LIBRARY)
    out = tmp_path / "aus.txt"
    with output.staging(ctx) as stage:
        with pytest.raises(StoreError):
            stage.check_whole()
        assert not stage.whole
        (stage.path / out.name).write_text("Ein eigener Satz ohne Quelle.")
        with pytest.raises(StoreError) as refused:
            stage.release(rep.AUTH, protection.originals_subject([made["law_sha256"]]), Output.THIRD_PARTY,
                          "Weitergabe", out, single=out.name)
    assert "cases.sqlite3 is damaged" in refused.value.detail
    assert not os.path.lexists(out)


# -- K3: the FtM export's exit code --------------------------------------------------------------------------------

@pytest.mark.parametrize("damage", ["stale", "marks"])
def test_the_ftm_export_refused_by_the_check_ends_with_exit_4(root, made, tmp_path, damage):  # noqa: F811
    if damage == "stale":
        stale(own(root) / "graph.sqlite3")
    else:
        without_a_mark(root)
    out = tmp_path / "aus"
    code, said = ftm(root, made, out)
    assert code == cli_common.FAILED, said
    assert not os.path.lexists(out)


# -- K4: the Redaktion's sentences ---------------------------------------------------------------------------------

def _german(state, where="", name="wissen.sqlite3"):
    return german("store_unavailable: " + store_check.refusal(store_check.Finding(name, state, ("x",), 1, where)))


@pytest.mark.parametrize("state", [store_check.DAMAGED, store_check.INTERRUPTED, store_check.UNREADABLE,
                                   store_check.BUSY])
def test_the_sentences_of_the_refusals_name_the_public_area(state):
    own_line, public = _german(state), _german(state, "public area")
    assert "wissen.sqlite3" in own_line and "des öffentlichen Bereichs" not in own_line
    assert "wissen.sqlite3 des öffentlichen Bereichs" in public
    assert own_line != public and "nichts weitergegeben" in own_line and "nichts weitergegeben" in public


def test_damage_points_to_the_backup_and_only_an_interrupted_write_to_its_restoring():
    damaged, interrupted = _german(store_check.DAMAGED), _german(store_check.INTERRUPTED)
    assert "Sicherung" in damaged and "wieder her" not in damaged and "beschädigt" in damaged
    assert "wieder her" in interrupted and "Sicherung" not in interrupted
    assert "fehlende Rechte" in _german(store_check.UNREADABLE)
    assert "anderen Programm" in _german(store_check.BUSY)


def test_marks_that_cannot_be_read_do_not_point_to_knowledge_migrate():
    unreadable = german("store_unavailable: the marks of the wordings cannot be read (SQLITE_ERROR); "
                        "nothing is put out")
    missing = german("store_unavailable: the marks of the wordings of claims are not complete ('knowledge migrate' "
                     "makes them anew); nothing is put out")
    assert unreadable.startswith("Die Marken des Wortlauts sind nicht lesbar") and "migrate" not in unreadable
    assert "knowledge verify" in unreadable
    assert missing.startswith("Die Marken des Wortlauts sind nicht vollständig") and "knowledge migrate" in missing
    assert german("store_unavailable: OperationalError") == "Der Speicher der Originale ist derzeit nicht lesbar."
