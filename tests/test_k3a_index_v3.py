"""K3a (#198), F6: version 3 of the document index (table ``aborted``), tested on its own, independent of
``FORMAT_VERSION``: every version number here is written out.

What version 3 adds and nothing else: one table for runs of the extraction that their protection ended or refused.
It is reached from version 1 and from version 2 by the one write transaction of ``sqlite_schema.upgrade`` (#169);
documents, captures, chunks, the full-text table and embeddings stay as they were, byte for byte in their rows and
in what a search finds. A reader that must not change a partition (``reading_only``) is refused at version 2 and
changes nothing; a failed step leaves version 2 as it was; a later version is refused. That an **older** program
refuses a version-3 index is the other side and is no test of this program: see the counter-check of F6."""

import json
import sqlite3

import pytest

from open_intelligence.data import sqlite_schema
from open_intelligence.documents import index as index_module
from open_intelligence.documents.index import DocumentIndex

from schema_children import _plain
from test_document_index_init import open_while_locked, opened, tables, version

SCOPE = "public"
SHA = "d" * 64
V3_TABLES = {"aborted"}
BEFORE_V3 = {"partition", "documents", "captures", "chunks", "chunks_fts", "chunks_insert", "chunks_delete",
             "embedding_model", "embeddings"}


def version_2_with_content(tmp_path):
    """A version-2 index as an index of that format has it: one document, a capture, two chunks in the full-text
    table, an embedding model and one vector."""
    path = tmp_path / DocumentIndex.FILENAME
    db = sqlite3.connect(path, isolation_level=None)
    for statement in _plain(index_module.SCHEMA):
        db.execute(statement)
    db.execute("INSERT INTO partition VALUES (1, ?)", (SCOPE,))
    db.execute("PRAGMA user_version = 1")
    for statement in _plain(index_module.EMBEDDING_SCHEMA):
        db.execute(statement)
    assert db.execute("PRAGMA user_version").fetchone()[0] == 2
    db.execute("INSERT INTO documents VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
               (SHA, "application/pdf", "pdf", "docling", "2.154.0", "ok", "[]", "none", 2, "{}", "x", 2, "now", 1.0))
    db.execute("INSERT INTO captures VALUES (?,?,?,?,?)", (SHA, "r1", "local-file", "file", "a.pdf"))
    for sequence, text in enumerate(["Kostendeckel der Altersvorsorge", "Stellungnahme der Verbände"]):
        db.execute("INSERT INTO chunks (chunk_id, sha256, sequence, text, headings, heading_path, pages, kinds) "
                   "VALUES (?,?,?,?,?,?,?,?)", (f"c{sequence}", SHA, sequence, text, "[]", "", "[1]", '["paragraph"]'))
    db.execute("INSERT INTO embedding_model VALUES (1, 'm', 'dg', 2, 'd', 'now')")
    db.execute("INSERT INTO embeddings VALUES (1, ?)", (b"\x00" * 8,))
    db.close()
    return path


def rows(path) -> dict:
    with sqlite3.connect(path) as db:
        return {table: db.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall()
                for table in ("partition", "documents", "captures", "chunks", "embedding_model", "embeddings")}


def test_version_2_becomes_version_3_and_keeps_every_row_and_every_hit(tmp_path):
    path = version_2_with_content(tmp_path)
    before, names = rows(path), tables(path)
    opened(tmp_path)
    assert version(path) == 3
    assert tables(path) - names == V3_TABLES and names <= tables(path) and rows(path) == before
    index = DocumentIndex(tmp_path, scope=SCOPE)
    assert [hit.chunk_id for hit in index.search('"Altersvorsorge"', limit=5)] == ["c0"]
    assert index.current(SHA)["chunk_count"] == 2 and index.aborted(SHA) is None
    with sqlite3.connect(path) as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        db.execute("INSERT INTO chunks_fts(chunks_fts) VALUES ('integrity-check')")


def test_version_1_becomes_version_3_in_one_transaction_with_both_steps(tmp_path):
    path = tmp_path / DocumentIndex.FILENAME

    def version_1(db):
        for statement in _plain(index_module.SCHEMA):
            db.execute(statement)
        db.execute("INSERT INTO partition VALUES (1, ?)", (SCOPE,))
        db.execute("PRAGMA user_version = 1")
    assert open_while_locked(tmp_path, version_1) == []          # several openers: each step runs once
    assert version(path) == 3 and BEFORE_V3 | V3_TABLES <= tables(path)


def test_parallel_openers_upgrade_a_version_2_index_once(tmp_path):
    path = version_2_with_content(tmp_path)
    before = rows(path)
    assert open_while_locked(tmp_path, lambda db: None) == []
    assert version(path) == 3 and rows(path) == before


def test_a_version_3_index_is_opened_without_any_write(tmp_path):
    """Regression test: already green before F6 (at 9f0e233 the index of the current version was opened without
    a write as well); it holds that this stays so with version 3, and is no red proof of F6."""
    path = version_2_with_content(tmp_path)
    opened(tmp_path)
    data = path.read_bytes()
    opened(tmp_path)
    DocumentIndex(tmp_path, scope=SCOPE).documents()
    assert path.read_bytes() == data


def test_a_reader_that_must_not_change_a_partition_leaves_version_2_as_it_is(tmp_path):
    path = version_2_with_content(tmp_path)
    data = path.read_bytes()
    with sqlite_schema.reading_only(), pytest.raises(sqlite_schema.Behind):
        DocumentIndex(tmp_path, scope=SCOPE).documents()
    assert path.read_bytes() == data and version(path) == 2


def test_a_failed_step_to_version_3_leaves_version_2_as_it_was(tmp_path, monkeypatch):
    path = version_2_with_content(tmp_path)
    before, names = rows(path), tables(path)
    monkeypatch.setattr(index_module, "ABORT_SCHEMA", index_module.ABORT_SCHEMA.replace(
        "PRAGMA user_version = 3;", "CREATE TABLE aborted (x);\nPRAGMA user_version = 3;"))
    with pytest.raises(sqlite3.OperationalError):
        opened(tmp_path)
    assert version(path) == 2 and tables(path) == names and rows(path) == before
    monkeypatch.undo()
    opened(tmp_path)
    assert version(path) == 3 and rows(path) == before


def test_a_later_version_is_refused_and_not_changed(tmp_path):
    """Regression test: already green before F6 (at 9f0e233 a version above the current one was refused as
    well); it holds that this stays so with version 3, and is no red proof of F6."""
    path = version_2_with_content(tmp_path)
    with sqlite3.connect(path) as db:
        db.execute("PRAGMA user_version = 4")
    data = path.read_bytes()
    with pytest.raises(ValueError, match="unsupported document index format"):
        opened(tmp_path)
    assert path.read_bytes() == data


def test_what_version_3_holds_is_a_code_and_a_figure_and_nothing_else(tmp_path):
    path = version_2_with_content(tmp_path)
    index = DocumentIndex(tmp_path, scope=SCOPE)
    index.record_abort(SHA, retrieval_id="r1", engine="docling", code="time_limit", number=1800.0)
    with sqlite3.connect(path) as db:
        columns = [r[1] for r in db.execute("PRAGMA table_info(aborted)")]
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("INSERT INTO aborted VALUES (?,?,?,?,?,?)", (SHA, "r2", "docling", "Text des Dokuments", None, "x"))
    assert columns == ["sha256", "retrieval_id", "engine", "code", "number", "aborted_at"]
    assert index.aborted(SHA)["code"] == "time_limit" and json.loads(json.dumps(index.aborted(SHA)))


def schema(directory) -> set:
    """Every table, index, trigger and view of the index as SQLite stores it (``sqlite_master``), the CHECK rules
    included."""
    with sqlite3.connect(directory / DocumentIndex.FILENAME) as db:
        return set(db.execute("SELECT type, name, tbl_name, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"))


def test_a_new_index_is_created_at_version_3_with_the_same_schema_as_a_migrated_one(tmp_path):
    new, old = tmp_path / "neu", tmp_path / "alt"
    new.mkdir()
    old.mkdir()
    opened(new)                                    # created anew
    version_2_with_content(old)
    opened(old)                                    # migrated from version 2
    assert version(new / DocumentIndex.FILENAME) == 3
    assert schema(new) == schema(old) and ("table", "aborted", "aborted") in {row[:3] for row in schema(new)}


# -- correction after the independent review (finding 4): only the fixed codes -------------------------------------------

def test_the_table_of_aborts_takes_only_the_fixed_codes_and_a_number_also_written_directly(tmp_path):
    """Finding 4: free text never stands in ``aborted.code`` or ``aborted.number``, also not through a direct
    write to the database: the database itself refuses it (a CHECK), and ``record_abort`` refuses it before."""
    from open_intelligence.knowledge import texts
    path = version_2_with_content(tmp_path)
    index = DocumentIndex(tmp_path, scope=SCOPE)
    index.record_abort(SHA, retrieval_id="r1", engine="docling", code="docling_failed", number=1)
    with sqlite3.connect(path) as db:
        for code, number in (("text des dokuments: geheim", None), ("time_limit_x", None), ("", None),
                             ("time_limit", "Text des Dokuments"), ("time_limit", b"\x00")):
            with pytest.raises(sqlite3.IntegrityError):
                db.execute("INSERT INTO aborted VALUES (?,?,?,?,?,?)", (SHA, "r9", "docling", code, number, "x"))
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("INSERT INTO aborted VALUES (?,?,?,?,?,?)", (SHA, "r9", "freitext", "time_limit", 1, "x"))
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("UPDATE aborted SET code = 'text des dokuments' WHERE retrieval_id = 'r1'")
    with pytest.raises((ValueError, sqlite3.IntegrityError)):
        index.record_abort(SHA, retrieval_id="r2", engine="docling", code="text des dokuments", number=None)
    assert set(index_module.ABORT_CODES) == set(texts.INDEX_FAILURES)


# -- second correction round (R5): an index of version 3 with the earlier, weaker table of aborts --------------------

# The table of aborts as code between 603e78f and 2e30349 (never released) made it at version 3: a code checked only
# in its first character, any engine, any number.
WEAKER_ABORTED = """CREATE TABLE aborted (
    sha256 TEXT NOT NULL CHECK (length(sha256) = 64), retrieval_id TEXT NOT NULL, engine TEXT NOT NULL,
    code TEXT NOT NULL CHECK (code GLOB '[a-z_]*' AND length(code) BETWEEN 1 AND 40), number REAL,
    aborted_at TEXT NOT NULL, PRIMARY KEY (sha256, retrieval_id))"""


def test_a_version_3_index_with_the_earlier_weaker_table_of_aborts_is_refused_and_not_changed(tmp_path):
    """R5: version 3 stays the version (it exists only in unreleased stores of development and measurement); an
    index of that version whose table of aborts is not the one of this program (the weaker CHECK before the
    correction) is refused on opening, as an unknown format is, and nothing of it is changed."""
    path = version_2_with_content(tmp_path)
    with sqlite3.connect(path) as db:
        db.execute(WEAKER_ABORTED)
        db.execute("PRAGMA user_version = 3")
        db.execute("INSERT INTO aborted VALUES (?,?,?,?,?,?)", (SHA, "r1", "docling", "text des dokuments", None, "x"))
    data = path.read_bytes()
    with pytest.raises(ValueError, match="unsupported document index format"):
        opened(tmp_path)
    with pytest.raises(ValueError, match="unsupported document index format"):
        DocumentIndex(tmp_path, scope=SCOPE).aborted(SHA)
    assert path.read_bytes() == data and version(path) == 3
    fresh = tmp_path / "neu"
    fresh.mkdir()
    opened(fresh)                                   # one of this program opens as before
    DocumentIndex(fresh, scope=SCOPE).documents()
