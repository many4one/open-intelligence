"""K3a (#198), sub-package „failed text extraction“: the table ``text_failures``, second part of schema step 16.

**The problem.** Why the job „Text gewinnen“ made no text version of a document was known only to the process
that ran the job: the Redaktion showed the reason while it remembered the job, and not at all once it had been
started again. ``knowledge text list`` never showed it.

**The decision** (conditions of the owner, numbered as in the order):

1. a table of its own, made by a further part of the step to 16 that can run on a database at 15, on one that has
   the first part already, and again after the erasure step of K2 set the version back; nothing of it in
   ``text_versions``;
2. only a reason code of a fixed set and structured values (the one figure of the code, tool, tool version, time,
   actor); no content, no standard error, no path; CHECKs hold the set;
3. one row for an original, a field and the representation that was tried;
4. protection, workspace and access limits as for text versions;
5. one write logic for the Redaktion and the command line (in the knowledge store);
6. a success ends the failure; an older failure never makes a newer success look failed; a failed further attempt
   does not devalue a text version;
7. the deletion of the original takes the rows with it, also when it is interrupted and started again;
8. an error while the reason is kept neither fakes success nor makes a wrong state; the extraction's own error
   reaches the caller;
9. the German sentence follows from the code (one table); a code that is not known gets a general sentence;
10. the reason is still shown after the Redaktion was started again, on the page of the document and by
    ``knowledge text list`` / ``text prepare``; ``knowledge verify`` checks the table.

The child process is the stand-in of ``test_k3a_child_process`` with limits lowered for the test; nothing here
changes a limit, the watch or the end of a child. ``output_held`` and ``limits_not_set`` are not reached by a
run here (the stand-in holds none of the caller's pipes, and a limit that cannot be set is not provoked); they are
covered as codes of the table only."""

from contextlib import contextmanager
import json
import logging
import multiprocessing
import os
import resource
import signal
import sqlite3
from types import SimpleNamespace

import pytest

import k3a_schema16_children
from open_intelligence import cli_common
from open_intelligence.acquisition import deletion
from open_intelligence.acquisition.common import LOCAL_FILE, private_file_restrictions, public_restrictions
from open_intelligence.acquisition.deletion import delete_original, purge_pending
from open_intelligence.cli_common import context
from open_intelligence.data import content_contract, sqlite_schema
from open_intelligence.data.original_store import OriginalRecord
from open_intelligence.documents import source_text
from open_intelligence.knowledge import cli as knowledge_cli, erasure, store as knowledge_store, texts
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore, TextMissing, table_digests
from open_intelligence.redaktion.messages import german
from test_k3a_child_process import GOOD_TEXT, STDERR_MARK, TEXT_MARK, scene, unreadable_for_others  # noqa: F401
from test_k3a_diagnostics import wait_for
from test_k3a_real_poppler import readable
from test_k3a_schema16 import (assert_migrated, catalogue, dump, fresh, held_at_15, held_at_16,  # noqa: F401
                                migrate, old,
                               prepared_at_15, put_html, put_text, root, version_of)
from test_k3a_text_reuse import as_the_redaktion, knowledge_of, redaktion, rows_of, send
from test_redaktion_library import EVERYTHING

SPAWN = multiprocessing.get_context("spawn")
MIB = 1024 * 1024
COLUMNS = ["id", "original_sha256", "pointer", "representation", "code", "number", "tool", "tool_version", "at",
           "actor"]
# everything the second part of the step adds to the schema
ADDED = {("table", "text_failures"), ("index", "sqlite_autoindex_text_failures_1"),
         ("trigger", "text_failures_not_beside_a_text_version"), ("trigger", "text_failures_key_kept"),
         ("trigger", "text_versions_end_failure")}
CODES = {"pdf_not_opened", "pdf_password", "pdf_text_not_permitted", "pdftotext_failed", "time_limit", "text_limit", "cpu_limit",
         "memory_budget", "watch_lost", "signal", "output_held", "limits_not_set", "isolation_unavailable",
         "memory_unreadable", "pdftotext_missing", "no_text_layer", "no_json_text", "text_not_decodable", "other"}
# An original that is no text: the bytes are not UTF-8. A sentence of it stands before and after the bad bytes.
CONTENT_MARK = "VERTRAULICH-K3A-ORIGINAL"
NO_TEXT = f"{CONTENT_MARK} Anfang ".encode() + b"\xff\xfe\xfa\xfb" + f" Ende {CONTENT_MARK}".encode()
JSON_TEXT = "Der Verband fordert einen Kostendeckel von einem Prozent für alle Depots im Land."
NOT_OPENED = "Die Datei lässt sich nicht als PDF öffnen"


# -- helpers ---------------------------------------------------------------------------------------------------

def put(root, content: bytes, name: str, content_type: str, workspace: str | None = "fall"):
    """An original: in a workspace as a person's upload, in the public area as a connector stores it."""
    record = OriginalRecord(content, "sec" if workspace is None else LOCAL_FILE, "document", name,
                            f"https://example.test/{name}", f"https://example.test/{name}",
                            "2026-12-06T10:00:00+00:00", content_type, 200, {})
    restrictions = public_restrictions() if workspace is None else private_file_restrictions()
    return context(root, workspace).originals().put(record, restrictions=restrictions,
                                                    authority=EVERYTHING).retrieval


def no_text(root, workspace: str | None = "fall", name: str = "kein-text.txt"):
    return put(root, NO_TEXT, name, "text/plain", workspace)


def json_original(root, workspace: str | None = "fall"):
    return put(root, json.dumps({"text": JSON_TEXT, "leer": ""}).encode(), "drucksache.json", "application/json",
               workspace)


def refused(knowledge, sha256: str, pointer: str = "") -> KnowledgeError:
    """``prepare_text`` fails; the error."""
    with pytest.raises(KnowledgeError) as failed:
        knowledge.prepare_text(sha256, actor="jutta", pointer=pointer)
    assert not isinstance(failed.value, TextMissing)
    return failed.value


def failures_of(knowledge, sha256: str) -> list[dict]:
    """What the store shows of the failed text extractions of an original (the product's own reading)."""
    reader = getattr(knowledge, "text_failures_of", None)
    assert reader is not None, "the knowledge store keeps nothing of a text extraction that failed"
    return reader(sha256)


def stored(path) -> list[dict]:
    """Every row of ``text_failures`` in the database file, whatever a reading rule would hide."""
    db = sqlite_schema.open_read_only(path)
    try:
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        assert "text_failures" in tables, "the knowledge database has no table for failed text extractions"
        cursor = db.execute("SELECT * FROM text_failures ORDER BY id")
        names = [c[0] for c in cursor.description]
        return [dict(zip(names, row)) for row in cursor.fetchall()]
    finally:
        db.close()


def note_of(failure: dict) -> str:
    worded = getattr(texts, "failure_note", None)
    assert worded is not None, "no German sentence is derived from the code of a failed text extraction"
    return worded(failure)


def one(found: list[dict]) -> dict:
    assert len(found) == 1, f"exactly one failed extraction is expected for the key, found {found}"
    return found[0]


@contextmanager
def held_at_part_1():
    """Within this block the step to 16 has its first part only (the table ``text_versions`` of schema 16), as in
    commit 0cad697: a database made here is at version 16 without the table of failed extractions."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(knowledge_store, "SCHEMA_16", (knowledge_store._text_versions_16,))
        patch.setattr(knowledge_store, "_SCHEMA_16_PROBES", (), raising=False)
        yield


@pytest.fixture
def part_1(root):
    """A store whose knowledge database is at version 16 with the first part of the step only, and holds a text
    version with a confirmed quote."""
    page = put_text(root, JSON_TEXT, "papier.txt")
    with held_at_part_1():
        knowledge = knowledge_of(root)
        claim = knowledge.add_claim_with_quote("Der Verband fordert einen Deckel.", kind="quellenaussage",
                                               rendering="sinngemaess", actor="jutta", sha256=page.sha256,
                                               quote="einen Kostendeckel von einem Prozent")["claim"]
    path = knowledge.path
    assert version_of(path) == 16
    assert not {e for e in catalogue(path) if (e[0], e[1]) in ADDED}, "the store to start from has the second part"
    return SimpleNamespace(root=root, ctx=context(root, "fall"), path=path, page=page, claim=claim)


# -- 1: the table, and the step that makes it ------------------------------------------------------------------

def test_1_a_new_database_has_the_table_and_text_versions_has_nothing_of_it(fresh):
    found = catalogue(fresh)
    assert {(e[0], e[1]) for e in found} >= ADDED, "a new knowledge database lacks the table of failed extractions"
    db = sqlite_schema.open_read_only(fresh)
    try:
        assert [r[1] for r in db.execute("PRAGMA table_info(text_failures)")] == COLUMNS
        versions = [r[1] for r in db.execute("PRAGMA table_info(text_versions)")]
        unique = [[r[2] for r in db.execute(f'PRAGMA index_info("{name}")')]
                  for _, name, is_unique, *_ in db.execute("PRAGMA index_list(text_failures)") if is_unique]
    finally:
        db.close()
    assert unique == [["original_sha256", "pointer", "representation"]]
    assert not {"code", "number", "failed", "failure", "reason"} & set(versions), \
        "text_versions holds a column of a failed extraction"
    assert len(versions) == 19, "text_versions changed with this part of the step"
    assert stored(fresh) == []


@pytest.mark.usefixtures("held_at_16")       # about the step to 16 alone; the step to 17 does not run (#204)
def test_1_a_database_at_15_is_migrated_to_the_schema_of_a_new_one_with_every_row(old, fresh):
    before, digests = dump(old.path), table_digests(old.path)
    migrate(old)
    assert catalogue(old.path) == catalogue(fresh), "a migrated database and a new one differ in their schema"
    assert {(e[0], e[1]) for e in catalogue(old.path)} >= ADDED
    assert_migrated(old, before, digests)
    assert stored(old.path) == []
    assert knowledge_of(old.root).verify_store()["problems"] == []


@pytest.mark.usefixtures("held_at_16")       # about the step to 16 alone; the step to 17 does not run (#204)
def test_1_a_database_at_16_with_the_first_part_only_gets_the_second_when_it_is_opened(part_1, fresh):
    before, digests = dump(part_1.path), table_digests(part_1.path)
    knowledge = knowledge_of(part_1.root)
    with knowledge._db():
        pass
    assert version_of(part_1.path) == 16
    assert {(e[0], e[1]) for e in catalogue(part_1.path)} >= ADDED and catalogue(part_1.path) == catalogue(fresh), \
        "a database that reached 16 with the first part of the step does not get the second"
    after = dump(part_1.path)
    assert after.pop("text_failures")[1] == [] and after == before, "a row changed"
    now = table_digests(part_1.path)
    assert {name: (t["rows"], t["content"], t["uids"]) for name, t in now["tables"].items() if name in digests["tables"]} \
        == {name: (t["rows"], t["content"], t["uids"]) for name, t in digests["tables"].items()}
    assert knowledge.evidence(part_1.claim)[0]["quote_status"] == "verified"
    assert knowledge.verify_store()["problems"] == []
    db = sqlite_schema.open_read_only(part_1.path)
    try:
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
    finally:
        db.close()
    with knowledge._db():           # opened again: nothing to do
        pass
    assert catalogue(part_1.path) == catalogue(fresh) and dump(part_1.path)["text_failures"][1] == []


@pytest.mark.usefixtures("held_at_16")       # about the step to 16 alone; the step to 17 does not run (#204)
def test_1_whoever_only_reads_a_database_without_the_second_part_refuses_it_and_changes_nothing(part_1):
    before = part_1.path.read_bytes()
    with pytest.raises(KnowledgeError, match="not at the current schema version"):
        KnowledgeStore(part_1.ctx, EVERYTHING, read_only=True).claims()
    with sqlite_schema.reading_only():
        with pytest.raises(sqlite_schema.Behind):
            knowledge_of(part_1.root).claims()
    assert part_1.path.read_bytes() == before and version_of(part_1.path) == 16
    assert not {e for e in catalogue(part_1.path) if (e[0], e[1]) in ADDED}


@pytest.mark.usefixtures("held_at_16")       # about the step to 16 alone; the step to 17 does not run (#204)
def test_1_the_step_runs_again_after_the_erasure_step_set_the_version_back_and_keeps_the_rows(root, fresh):
    original = no_text(root)
    knowledge = knowledge_of(root)
    refused(knowledge, original.sha256)
    rows, schema = stored(knowledge.path), catalogue(knowledge.path)
    assert len(rows) == 1 and schema == catalogue(fresh)
    for _ in range(2):
        with sqlite3.connect(knowledge.path) as db:
            erasure.install(db)
        assert version_of(knowledge.path) == 14
        assert knowledge_of(root).verify_store()["problems"] == []
        assert version_of(knowledge.path) == 16 and catalogue(knowledge.path) == schema
        assert stored(knowledge.path) == rows, "the repeated step changed a row of the table"


@pytest.mark.usefixtures("held_at_16")       # about the step to 16 alone; the step to 17 does not run (#204)
def test_1_a_table_of_an_earlier_set_of_codes_is_made_anew_with_its_rows(root, fresh):
    """The set of codes is closed by a CHECK and can grow: a table whose wording differs from today's is made
    anew by the part of the step, with every row it held."""
    original = no_text(root)
    knowledge = knowledge_of(root)
    refused(knowledge, original.sha256)
    rows = stored(knowledge.path)
    assert len(rows) == 1
    wording = next(e[3] for e in catalogue(knowledge.path) if e[1] == "text_failures")
    earlier = wording.replace("'pdf_not_opened', ", "")
    assert earlier != wording
    with sqlite3.connect(knowledge.path) as db:
        db.execute("CREATE TABLE beiseite AS SELECT * FROM text_failures")
        db.execute("DROP TABLE text_failures")
        db.execute(earlier)
        db.execute("INSERT INTO text_failures SELECT * FROM beiseite")
        db.execute("DROP TABLE beiseite")
        erasure.install(db)                         # the version back to 14: the steps run at the next opening
    assert catalogue(knowledge.path) != catalogue(fresh)
    assert knowledge_of(root).verify_store()["problems"] == []
    assert catalogue(knowledge.path) == catalogue(fresh) and stored(knowledge.path) == rows


class Stopped(Exception):
    """Not an error of SQLite: the process stops here."""


@pytest.mark.parametrize("start", ["at 15", "at 16 with the first part"])
@pytest.mark.usefixtures("held_at_16")       # about the step to 16 alone; the step to 17 does not run (#204)
def test_1_an_error_at_any_statement_rolls_the_step_back_and_the_next_run_ends_correctly(request, fresh, start):
    made = request.getfixturevalue("old" if start == "at 15" else "part_1")
    before, schema, version = dump(made.path), catalogue(made.path), version_of(made.path)
    real, stopped_at, number = sqlite3.connect, [], 0
    while True:
        number += 1
        seen = {"statements": 0, "stopped": None}

        class Watched(sqlite3.Connection):
            def execute(self, sql, *parameters):
                if self.in_transaction and seen["stopped"] is None:
                    seen["statements"] += 1
                    if seen["statements"] == number:
                        seen["stopped"] = " ".join(sql.split())[:60]
                        raise Stopped(seen["stopped"])
                return super().execute(sql, *parameters)

        def connect(database, *args, **kwargs):
            if str(database) == str(made.path):
                kwargs.setdefault("factory", Watched)
            return real(database, *args, **kwargs)
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(sqlite3, "connect", connect)
            try:
                with knowledge_of(made.root)._db():
                    pass
            except Stopped:
                pass
        if seen["stopped"] is None:
            break
        stopped_at.append(seen["stopped"])
        assert version_of(made.path) == version and catalogue(made.path) == schema and dump(made.path) == before, \
            f"interrupted at {seen['stopped']!r}: something of the step stayed"
        assert number < 200
    assert any(s.startswith("CREATE TABLE text_failures") for s in stopped_at), \
        f"the step never made the table of failed extractions: {stopped_at}"
    assert any(s.startswith("CREATE TRIGGER text_versions_end_failure") for s in stopped_at)
    assert stopped_at[-1].startswith("COMMIT")
    assert catalogue(made.path) == catalogue(fresh)


@pytest.mark.parametrize("marker", ["CREATE TABLE text_failures", "CREATE TRIGGER text_versions_end_failure", "COMMIT"])
@pytest.mark.parametrize("start", ["at 15", "at 16 with the first part"])
@pytest.mark.usefixtures("held_at_16")       # about the step to 16 alone; the step to 17 does not run (#204)
def test_1_a_process_killed_in_the_step_leaves_a_database_the_next_run_migrates(request, fresh, start, marker):
    made = request.getfixturevalue("old" if start == "at 15" else "part_1")
    before, version = dump(made.path), version_of(made.path)
    process = SPAWN.Process(target=k3a_schema16_children.killed_at, args=(str(made.root), "fall", marker))
    process.start()
    process.join(120)
    assert process.exitcode == -signal.SIGKILL, \
        f"the process was not killed before {marker!r} (exit code {process.exitcode}): the step never ran it"
    assert dump(made.path) == before and version_of(made.path) == version
    knowledge = knowledge_of(made.root)
    assert knowledge.verify_store()["problems"] == []
    assert {(e[0], e[1]) for e in catalogue(made.path)} >= ADDED and catalogue(made.path) == catalogue(fresh)
    now = dump(made.path)
    assert now.pop("text_failures")[1] == []
    if start != "at 15":
        assert now == before
    assert not list(made.path.parent.glob("wissen.sqlite3-journal"))


# -- 2: codes and structured values only -----------------------------------------------------------------------

def test_2_every_column_is_classified_and_none_is_free_text_of_a_message():
    found = content_contract.COLUMNS["wissen.sqlite3"].get("text_failures")
    assert found is not None, "the content contract does not know the table of failed extractions"
    assert list(found) == COLUMNS
    assert {c: cls for c, cls in found.items() if cls != content_contract.NONE} \
        == {"pointer": content_contract.CONTENT, "actor": content_contract.WORDING}, \
        "as in text_versions: the field is content of the original, the operator's name is wording"


def test_2_the_database_takes_only_the_codes_and_forms_that_are_documented(root):
    original = no_text(root)
    knowledge = knowledge_of(root)
    refused(knowledge, original.sha256)
    row = one(stored(knowledge.path))
    assert set(getattr(texts, "FAILURES", {})) == CODES, "the set of codes differs from the documented one"
    sha = "a" * 64
    good = (sha, "", source_text.PDF_TEXT, "time_limit", 300, "pdftotext", "pdftotext version 1", row["at"], "jutta")
    insert = ("INSERT INTO text_failures (original_sha256, pointer, representation, code, number, tool, tool_version, "
              "at, actor) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)")
    bad = {"a code that is not of the set": (3, "Syntax Error (17): Illegal character"),
           "a sentence as the code": (3, "the PDF is damaged"),
           "text as the number": (4, "Illegal character"),
           "a tool that is not known": (5, "/usr/local/bin/pdftotext"),
           "an original that is no SHA-256": (0, "/Users/jutta/gutachten.pdf"),
           "a representation that is not known": (2, "Syntax Error: free text"),
           "a time that is none": (7, "gestern, als das PDF kaputt war"),
           "a tool version longer than a version": (6, "x" * 201),
           "no code": (3, None), "no actor": (8, None)}
    with knowledge._db() as db:
        for what, (place, value) in bad.items():
            values = list(good)
            values[place] = value
            with pytest.raises(sqlite3.IntegrityError):
                db.execute(insert, values)
                pytest.fail(f"the table took {what}")
        db.execute("BEGIN")
        db.execute(insert, good)                                  # and what is documented is taken
        db.execute(insert, ("b" * 64, "/dokument/text", "JSON field /dokument/text", "no_json_text", None,
                            "json-pointer", "open-intelligence 1", row["at"], "jutta"))
        with pytest.raises(sqlite3.IntegrityError):               # one row per original, field and representation
            db.execute(insert, good)
        with pytest.raises(sqlite3.IntegrityError, match="key"):
            db.execute("UPDATE text_failures SET pointer = '/anders' WHERE original_sha256 = ?", (sha,))
        db.execute("ROLLBACK")
    assert stored(knowledge.path) == [row]


def cause(scene, monkeypatch, name: str) -> tuple[str, str, object]:
    """Arrange one cause of a failed extraction of a PDF; (SHA-256 of the original, code, number expected)."""
    sha256 = scene.pdf()
    install = scene.stand_in.install
    if name == "return code 1":
        install(text=GOOD_TEXT, exit=1)
        return sha256, "pdf_not_opened", 1
    if name == "return code 3":
        install(text=GOOD_TEXT, exit=3)
        return sha256, "pdf_text_not_permitted", 3
    if name == "return code 99":
        install(text=GOOD_TEXT, exit=99)
        return sha256, "pdftotext_failed", 99
    if name == "limits not set":
        install(text=GOOD_TEXT, exit=125)                # what the shell answers when a limit cannot be set
        return sha256, "limits_not_set", None
    if name == "signal":
        install(text=GOOD_TEXT, die_by=int(signal.SIGKILL))
        return sha256, "signal", int(signal.SIGKILL)
    if name == "time limit":
        monkeypatch.setattr(source_text, "TIME_LIMIT_SECONDS", 0.5)
        install(text=GOOD_TEXT, stay=True)
        return sha256, "time_limit", 0.5
    if name == "text limit":
        monkeypatch.setattr(source_text, "MAX_TEXT_BYTES", 2 * MIB)
        install(text=GOOD_TEXT, stdout_bytes=3 * MIB)
        return sha256, "text_limit", 2
    if name == "cpu limit":
        if resource.getrlimit(resource.RLIMIT_CPU)[0] != resource.RLIM_INFINITY:
            pytest.skip("this process has a CPU limit itself; a limit set for the child cannot be told from it")
        monkeypatch.setattr(source_text, "CPU_LIMIT_SECONDS", 1)
        install(text=GOOD_TEXT, burn=True)
        return sha256, "cpu_limit", 1
    if name == "memory budget":
        monkeypatch.setattr(source_text, "MEMORY_BUDGET_BYTES", 48 * MIB)
        install(text=GOOD_TEXT, hold_mib=256, stay=True)
        return sha256, "memory_budget", 48
    if name == "watch lost":
        unreadable_for_others(monkeypatch)
        install(text=GOOD_TEXT, stay=True)
        return sha256, "watch_lost", None
    if name == "memory unreadable":
        monkeypatch.setattr(source_text, "_memory_of", lambda pid: None)
        install(text=GOOD_TEXT)
        return sha256, "memory_unreadable", None
    if name == "pdftotext missing":
        install(text=GOOD_TEXT)                          # (asked for its version, the stand-in still answers)
        monkeypatch.setattr(source_text.shutil, "which", lambda program: None)
        return sha256, "pdftotext_missing", None
    assert name == "no text layer"
    install(text="\f\f")
    return sha256, "no_text_layer", None


CAUSES = ["return code 1", "return code 3", "return code 99", "limits not set", "signal", "time limit", "text limit",
          "cpu limit", "memory budget", "watch lost", "memory unreadable", "pdftotext missing", "no text layer"]


@pytest.mark.parametrize("name", CAUSES)
def test_9_every_cause_of_a_failed_pdf_extraction_is_kept_as_its_code(scene, monkeypatch, name):
    sha256, code, number = cause(scene, monkeypatch, name)
    outcome = scene.attempt(sha256)
    assert "refused" in outcome and outcome["seconds"] < 20, outcome
    row = one(failures_of(scene.knowledge, sha256))
    assert (row["code"], row["number"]) == (code, number)
    assert (row["original_sha256"], row["pointer"], row["representation"]) == (sha256, "", source_text.PDF_TEXT)
    assert row["tool"] == "pdftotext" and row["actor"] == "tester" and row["at"].startswith("20")
    assert row["tool_version"] == "pdftotext version 0.0.0 (K3a stand-in)"
    # the sentence of the code is the sentence the failing call was told (one table for both)
    sentence = note_of(row)
    assert sentence in german(outcome["refused"]), (sentence, german(outcome["refused"]))
    assert "Es wurde kein Text gewonnen" in sentence and "{" not in sentence and "?" not in sentence
    for shown in (json.dumps(row), sentence, outcome["refused"]):
        assert STDERR_MARK not in shown and TEXT_MARK not in shown and "Illegal character" not in shown
        assert str(scene.root) not in shown and str(scene.stand_in.bin) not in shown
    assert scene.knowledge.text_versions_of(sha256) == []


def test_9_the_other_forms_have_their_codes_and_an_unforeseen_error_the_general_one(root, monkeypatch):
    knowledge = knowledge_of(root)
    document = json_original(root)
    error = refused(knowledge, document.sha256, "/leer")
    row = one(failures_of(knowledge, document.sha256))
    assert (row["code"], row["number"], row["pointer"], row["representation"], row["tool"]) \
        == ("no_json_text", None, "/leer", "JSON field /leer", "json-pointer")
    assert getattr(error, "failure", None) == {"code": "no_json_text", "number": None, "recorded": True}
    broken = no_text(root)
    told = str(refused(knowledge, broken.sha256))
    row = one(failures_of(knowledge, broken.sha256))
    assert (row["code"], row["representation"], row["tool"]) == ("text_not_decodable", source_text.PAGE_SOURCE, "utf-8")
    assert "0xff" not in told and "position" not in told, "the message repeats a byte of the original and its place"
    # an error nobody foresaw: kept as "other", worded generally, nothing of its own words kept
    other = put_text(root, "Ein Text, dessen Gewinnung an etwas Unvorhergesehenem scheitert.", "anders.txt")

    def fails(*args, **kwargs):
        raise OSError(5, f"{CONTENT_MARK} Input/output error", "/Users/jutta/geheim/pfad")
    monkeypatch.setattr(texts, "extract", fails)
    refused(knowledge, other.sha256)
    row = one(failures_of(knowledge, other.sha256))
    assert (row["code"], row["number"]) == ("other", None)
    assert CONTENT_MARK.encode() not in knowledge.path.read_bytes() and b"geheim/pfad" not in knowledge.path.read_bytes()


def test_9_the_german_sentence_follows_from_the_code_and_an_unknown_code_gets_a_general_one():
    table = getattr(texts, "FAILURES", None)
    assert table is not None and set(table) == CODES, "there is no table of the codes and their sentences"
    sentences = {code: note_of({"code": code, "number": 7}) for code in CODES}
    assert len(set(sentences.values())) == len(CODES), "two codes read alike"
    for code, sentence in sentences.items():
        assert "kein Text gewonnen" in sentence and "{" not in sentence, (code, sentence)
    assert "Zeitgrenze von 0.5 s" in note_of({"code": "time_limit", "number": 0.5})
    assert "Zeitgrenze von 300 s" in note_of({"code": "time_limit", "number": 300})
    assert "Signal 9" in note_of({"code": "signal", "number": 9})
    unknown = note_of({"code": "later_code_of_another_version", "number": 3})
    assert "nicht bekannt" in unknown and "kein Text gewonnen" in unknown
    assert "later_code" not in unknown and unknown not in sentences.values()
    assert note_of({"code": None}) == unknown and note_of({}) == unknown


# -- 3, 6: the key, success after failure, failure after success -----------------------------------------------

def test_3_one_row_for_an_original_a_field_and_the_representation_that_was_tried(root):
    knowledge = knowledge_of(root)
    document = json_original(root)
    for pointer in ("/leer", "/fehlt", "/leer"):
        refused(knowledge, document.sha256, pointer)
    rows = failures_of(knowledge, document.sha256)
    assert [(r["pointer"], r["representation"], r["code"]) for r in rows] \
        == [("/fehlt", "JSON field /fehlt", "no_json_text"), ("/leer", "JSON field /leer", "no_json_text")]
    assert rows == stored(knowledge.path) or sorted(r["id"] for r in rows) == [r["id"] for r in stored(knowledge.path)]
    # the field that has a text gets its text version; the failures of the other fields stay what they are
    made = knowledge.prepare_text(document.sha256, actor="jutta")
    assert made["representation"] == "JSON field /text" and made["pointer"] == ""
    assert [r["pointer"] for r in failures_of(knowledge, document.sha256)] == ["/fehlt", "/leer"]


def test_6_a_later_success_ends_the_failure_and_a_later_failure_replaces_the_earlier_one(scene):
    sha256 = scene.pdf()
    scene.stand_in.install(text=GOOD_TEXT, exit=1)
    assert "refused" in scene.attempt(sha256)
    first = one(failures_of(scene.knowledge, sha256))
    scene.stand_in.install(text=GOOD_TEXT, exit=99)
    assert "refused" in scene.attempt(sha256)
    second = one(failures_of(scene.knowledge, sha256))
    assert (first["code"], second["code"], second["number"]) == ("pdf_not_opened", "pdftotext_failed", 99)
    assert second["at"] >= first["at"] and len(stored(scene.knowledge.path)) == 1
    scene.stand_in.install(text=GOOD_TEXT)
    outcome = scene.attempt(sha256)
    assert "version" in outcome, outcome
    assert failures_of(scene.knowledge, sha256) == [] and stored(scene.knowledge.path) == [], \
        "a text version was made and the document still counts as failed"
    assert [v["id"] for v in scene.knowledge.text_versions_of(sha256)] == [outcome["version"]["id"]]
    assert scene.knowledge.verify_store()["problems"] == []


def test_6_the_text_version_ends_the_failure_in_its_own_transaction(root):
    """Whoever writes the text version: its INSERT removes the failure of its key, and only of its key."""
    knowledge = knowledge_of(root)
    document = json_original(root)
    refused(knowledge, document.sha256, "/leer")
    refused(knowledge, document.sha256, "/fehlt")
    with knowledge._db() as db:
        db.execute("BEGIN")
        db.execute("INSERT INTO text_versions (sha256, original_sha256, retrieval_id, pointer, representation, tool, "
                   "tool_version, chars, created_at, created_by) VALUES (?, ?, ?, '/leer', 'JSON field /leer', "
                   "'json-pointer', 'x', 1, '2026-12-06T10:00:00+00:00', 'jutta')",
                   ("c" * 64, document.sha256, document.retrieval_id))
        left = [r["pointer"] for r in db.execute("SELECT pointer FROM text_failures")]
        db.execute("ROLLBACK")
        assert left == ["/fehlt"], "the failure of a key outlives the text version of that key in its transaction"
        assert sorted(r["pointer"] for r in db.execute("SELECT pointer FROM text_failures")) == ["/fehlt", "/leer"]


def extraction_that(monkeypatch, first):
    """The next extraction first does ``first()`` (with the real extraction in place), then goes on as it would."""
    real = texts.extract

    def extract(*args, **kwargs):
        monkeypatch.setattr(texts, "extract", real)
        first()
        return real(*args, **kwargs)
    monkeypatch.setattr(texts, "extract", extract)


def test_6_an_attempt_that_fails_after_another_one_succeeded_is_not_kept(scene, monkeypatch):
    """Two attempts at once, the failing one ends last: the text version stands, and no failure beside it."""
    sha256 = scene.pdf()
    scene.stand_in.install(text=GOOD_TEXT)
    made = {}

    def the_other_attempt_succeeds():
        made["version"] = KnowledgeStore(scene.ctx, scene.knowledge.authority).prepare_text(sha256, actor="tester")
        scene.stand_in.install(text=GOOD_TEXT, exit=1)          # and this one will fail
    extraction_that(monkeypatch, the_other_attempt_succeeds)
    with pytest.raises(KnowledgeError, match="return code 1") as failed:
        scene.knowledge.prepare_text(sha256, actor="tester")
    assert getattr(failed.value, "failure", None) == {"code": "pdf_not_opened", "number": 1, "recorded": False}, \
        "the failed attempt was recorded although a text version of the key is stored"
    assert stored(scene.knowledge.path) == [] and failures_of(scene.knowledge, sha256) == []
    [version] = scene.knowledge.text_versions_of(sha256)
    assert version["id"] == made["version"]["id"] and scene.knowledge.read_text(version["id"]).startswith(TEXT_MARK)
    assert scene.knowledge.prepare_text(sha256, actor="tester")["id"] == version["id"]
    assert scene.knowledge.verify_store()["problems"] == []
    # and the database itself refuses a failure beside a text version of its key
    with scene.knowledge._db() as db:
        with pytest.raises(sqlite3.IntegrityError, match="text version"):
            db.execute("INSERT INTO text_failures (original_sha256, pointer, representation, code, tool, tool_version, "
                       "at, actor) VALUES (?, '', ?, 'time_limit', 'pdftotext', 'x', '2026-12-06T10:00:00+00:00', 'x')",
                       (sha256, source_text.PDF_TEXT))


def test_6_an_attempt_that_succeeds_after_another_one_failed_ends_the_failure(scene, monkeypatch):
    """Two attempts at once, the failing one ends first: its failure is kept until the other one stores its text."""
    sha256 = scene.pdf()
    scene.stand_in.install(text=GOOD_TEXT, exit=1)
    seen = {}

    def the_other_attempt_fails():
        other = KnowledgeStore(scene.ctx, scene.knowledge.authority)
        with pytest.raises(KnowledgeError, match="return code 1"):
            other.prepare_text(sha256, actor="tester")
        seen["between"] = failures_of(other, sha256)
        scene.stand_in.install(text=GOOD_TEXT)                  # and this one will succeed
    extraction_that(monkeypatch, the_other_attempt_fails)
    version = scene.knowledge.prepare_text(sha256, actor="tester")
    assert [r["code"] for r in seen["between"]] == ["pdf_not_opened"]
    assert stored(scene.knowledge.path) == [] and failures_of(scene.knowledge, sha256) == []
    assert [v["id"] for v in scene.knowledge.text_versions_of(sha256)] == [version["id"]]


def test_6_a_failed_attempt_at_another_form_does_not_devalue_an_existing_text_version(root, monkeypatch):
    """An HTML original with its older page-source text version and a confirmed quote; today's form fails. The
    older text version, its quote and the claim stay what they were; the failure is the one of today's form."""
    from test_k3a_schema16 import PLAIN, older_quote
    made = older_quote(root, put_html(root, PLAIN.encode()))
    knowledge = made.knowledge
    before = rows_of(knowledge, made.page.sha256)
    usable = knowledge.status(made.claim)

    def fails(*args, **kwargs):
        raise OSError("unforeseen")
    monkeypatch.setattr(texts, "extract", fails)
    refused(knowledge, made.page.sha256)
    monkeypatch.undo()
    row = one(failures_of(knowledge, made.page.sha256))
    assert (row["representation"], row["code"]) == (source_text.HTML_TEXT, "other")
    assert rows_of(knowledge, made.page.sha256) == before
    assert [v["id"] for v in knowledge.text_versions_of(made.page.sha256)] == [made.old]
    assert knowledge.read_text(made.old) == PLAIN
    assert knowledge.evidence(made.claim)[0]["quote_status"] == "verified"
    assert {k: v for k, v in knowledge.status(made.claim).items() if k in ("quote", "support", "state")} \
        == {k: v for k, v in usable.items() if k in ("quote", "support", "state")}
    today = knowledge.prepare_text(made.page.sha256, actor="jutta")       # and the next attempt succeeds
    assert today["representation"] == source_text.HTML_TEXT and failures_of(knowledge, made.page.sha256) == []


# -- 8: an error while the reason is kept ----------------------------------------------------------------------

@pytest.mark.parametrize("error", [sqlite3.OperationalError("database is locked"), OSError(28, "No space left"),
                                   RuntimeError("unforeseen")], ids=["busy", "os error", "unforeseen"])
def test_8_an_error_while_the_reason_is_kept_leaves_the_extractions_own_error_and_no_wrong_state(scene, error):
    sha256 = scene.pdf()
    scene.stand_in.install(text=GOOD_TEXT, exit=1)
    with scene.knowledge._db():
        pass
    assert stored(scene.knowledge.path) == []
    before = dump(scene.knowledge.path)
    real, hit = sqlite3.connect, []

    class Failing(sqlite3.Connection):
        def execute(self, sql, *parameters):
            if "INSERT INTO text_failures" in sql:
                hit.append(sql)
                raise error
            return super().execute(sql, *parameters)

    def connect(database, *args, **kwargs):
        kwargs.setdefault("factory", Failing)
        return real(database, *args, **kwargs)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(sqlite3, "connect", connect)
        with pytest.raises(KnowledgeError, match="return code 1") as failed:
            scene.knowledge.prepare_text(sha256, actor="tester")
    assert hit, "the reason of the failed extraction was never written"
    assert getattr(failed.value, "failure", None) == {"code": "pdf_not_opened", "number": 1, "recorded": False}
    assert NOT_OPENED in german(str(failed.value))
    assert dump(scene.knowledge.path) == before, "something was stored although the reason could not be kept"
    assert scene.knowledge.text_versions_of(sha256) == [] and failures_of(scene.knowledge, sha256) == []
    assert scene.knowledge.verify_store()["problems"] == []
    assert "refused" in scene.attempt(sha256)                    # the store works on: now the reason is kept
    assert one(failures_of(scene.knowledge, sha256))["code"] == "pdf_not_opened"


# -- 4: protection, workspace, access --------------------------------------------------------------------------

def test_4_a_failure_is_kept_in_the_scope_that_tried_and_nowhere_else(root):
    """An original of the public area, tried by one workspace: the reason is in that workspace's knowledge
    database. The public area and the other workspace know nothing of it, and a store that only reads writes none."""
    original = no_text(root, workspace=None)
    fall, anderer, public = knowledge_of(root), knowledge_of(root, "anderer"), knowledge_of(root, None)
    reader = KnowledgeStore(context(root, "anderer"), EVERYTHING, read_only=True)
    with anderer._db():
        pass
    with pytest.raises(KnowledgeError):
        reader.prepare_text(original.sha256, actor="jutta")      # only reading: nothing is gained, nothing kept
    refused(as_the_redaktion(root), original.sha256)             # the store of the Redaktion's job, workspace fall
    assert [r["code"] for r in failures_of(fall, original.sha256)] == ["text_not_decodable"]
    assert failures_of(anderer, original.sha256) == [] and failures_of(reader, original.sha256) == []
    assert stored(anderer.path) == []
    assert not public.path.exists(), "the public area got a knowledge database from a workspace's attempt"
    assert [r["code"] for r in failures_of(KnowledgeStore(context(root, "fall"), EVERYTHING, read_only=True),
                                           original.sha256)] == ["text_not_decodable"]


def test_4_while_the_text_of_the_original_is_blocked_no_failure_is_shown_or_written(root):
    knowledge = knowledge_of(root)
    document = json_original(root)
    version = knowledge.prepare_text(document.sha256, actor="jutta")
    refused(knowledge, document.sha256, "/leer")
    assert len(failures_of(knowledge, document.sha256)) == 1
    knowledge.block("text_version", version["id"], reason="privacy", actor="jutta")
    assert failures_of(knowledge, document.sha256) == [], "a failure of a blocked original is shown"
    with pytest.raises(KnowledgeError, match="blocked"):
        knowledge.prepare_text(document.sha256, actor="jutta", pointer="/fehlt")
    assert [r["pointer"] for r in stored(knowledge.path)] == ["/leer"], "a failure of a blocked original was written"


def test_4_a_block_set_while_the_text_is_tried_keeps_the_failure_from_being_written(root, monkeypatch):
    knowledge = knowledge_of(root)
    document = json_original(root)
    version = knowledge.prepare_text(document.sha256, actor="jutta")
    extraction_that(monkeypatch, lambda: knowledge_of(root).block("text_version", version["id"], reason="privacy",
                                                                  actor="jutta", delete=True))
    error = refused(knowledge, document.sha256, "/leer")
    assert getattr(error, "failure", None) == {"code": "no_json_text", "number": None, "recorded": False}
    assert stored(knowledge.path) == []


def test_4_a_block_of_the_public_area_hides_the_failure_in_the_workspace(root):
    document = json_original(root, workspace=None)
    knowledge, public = knowledge_of(root), knowledge_of(root, None)
    refused(knowledge, document.sha256, "/leer")
    assert len(failures_of(knowledge, document.sha256)) == 1
    own = public.prepare_text(document.sha256, actor="jutta")
    public.block("text_version", own["id"], reason="privacy", actor="jutta")
    assert failures_of(knowledge, document.sha256) == []
    with pytest.raises(KnowledgeError, match="blocked"):
        knowledge.prepare_text(document.sha256, actor="jutta", pointer="/fehlt")
    assert [r["pointer"] for r in stored(knowledge.path)] == ["/leer"]


def test_4_a_failure_is_not_shown_once_the_original_may_no_longer_be_read(root, monkeypatch):
    original = no_text(root)
    knowledge = knowledge_of(root)
    refused(knowledge, original.sha256)
    assert len(failures_of(knowledge, original.sha256)) == 1
    monkeypatch.setattr(KnowledgeStore, "_permission",
                        lambda self, sha256, cache=None: ("withdrawn", "not permitted any more (restricted)"))
    assert failures_of(knowledge, original.sha256) == []
    problems = knowledge.verify_store()["problems"]
    assert any("failed text extraction" in p and original.sha256[:12] in p for p in problems), problems
    assert knowledge.prune(actor="jutta", apply=True) == []
    assert stored(knowledge.path) == [], "'knowledge prune --apply' leaves the row of an original that is withdrawn"
    assert knowledge.verify_store()["problems"] == []


# -- 7: the deletion of the original ---------------------------------------------------------------------------

def test_7_deleting_the_original_removes_its_failures_in_every_scope_that_tried(root):
    original = no_text(root, workspace=None)
    kept = put(root, NO_TEXT + b" bleibt", "bleibt.txt", "text/plain")
    other = put(root, NO_TEXT + b" anderes", "anderes.txt", "text/plain", None)
    stores = [knowledge_of(root), knowledge_of(root, "anderer")]
    for knowledge in stores:
        refused(knowledge, original.sha256)
        refused(knowledge, other.sha256)
    refused(stores[0], kept.sha256)
    result = delete_original(context(root, None), EVERYTHING, original.retrieval_id, actor="jutta")
    assert result.complete, [s.errors for s in result.scopes]
    for knowledge in stores:
        left = stored(knowledge.path)
        assert original.sha256 not in {r["original_sha256"] for r in left}, \
            f"the failed extraction of a deleted original is still stored in {knowledge.ctx.label}"
        assert other.sha256 in {r["original_sha256"] for r in left}, "the row of another original went as well"
        assert knowledge.verify_store()["problems"] == [] and knowledge.unfinished_deletions() == []
        assert original.sha256.encode() not in knowledge.path.read_bytes()
    assert [r["original_sha256"] for r in failures_of(stores[0], kept.sha256)] == [kept.sha256]
    assert deletion.pending(root) == []


def test_7_a_deletion_that_is_interrupted_and_started_again_removes_the_failures(root, monkeypatch):
    original = no_text(root)
    knowledge = knowledge_of(root)
    refused(knowledge, original.sha256)
    assert len(stored(knowledge.path)) == 1
    # interrupted before the knowledge step of the scope: the process stops (no error a step would record)
    with pytest.MonkeyPatch.context() as patch:
        def stops(*args, **kwargs):
            raise KeyboardInterrupt
        patch.setattr(deletion, "_knowledge", stops)
        with pytest.raises(KeyboardInterrupt):
            delete_original(context(root, "fall"), EVERYTHING, original.retrieval_id, actor="jutta")
    assert [e["retrieval_id"] for e in deletion.pending(root)] == [original.retrieval_id]
    assert len(stored(knowledge.path)) == 1
    assert failures_of(knowledge, original.sha256) == [], "the failure of an original that is gone is still shown"
    # a second interruption: the knowledge step fails after its text versions and before anything else
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(KnowledgeStore, "_remove_unneeded_texts",
                      lambda self, **kwargs: (_ for _ in ()).throw(OSError("the folder cannot be read")))
        results = purge_pending(context(root, "fall"), EVERYTHING, actor="jutta")
    assert not all(r.complete for r in results) and deletion.pending(root) != []
    results = purge_pending(context(root, "fall"), EVERYTHING, actor="jutta")
    assert all(r.complete for r in results), [s.errors for r in results for s in r.scopes]
    assert stored(knowledge.path) == [], "the failed extraction of a deleted original is still stored"
    assert deletion.pending(root) == []
    assert knowledge.verify_store()["problems"] == [] and knowledge.unfinished_deletions() == []
    # the same bytes stored again are a new original: nothing of the earlier attempt comes back
    again = no_text(root)
    assert again.sha256 == original.sha256 and failures_of(knowledge, again.sha256) == []


def test_7_an_attempt_that_fails_while_its_original_is_deleted_keeps_nothing(root, monkeypatch):
    original = no_text(root)
    knowledge = knowledge_of(root)
    extraction_that(monkeypatch, lambda: delete_original(context(root, "fall"), EVERYTHING, original.retrieval_id,
                                                         actor="jutta"))
    error = refused(knowledge, original.sha256)
    assert getattr(error, "failure", None) == {"code": "text_not_decodable", "number": None, "recorded": False}
    assert stored(knowledge.path) == [] and knowledge.verify_store()["problems"] == []


def test_7_a_copy_that_backs_the_original_keeps_the_failure_as_it_keeps_every_derived_item(root):
    """The same bytes are stored in the public area and in a workspace: deleting the public copy leaves the
    workspace its own, and with it what the workspace derived from these bytes (the rule of the deletion)."""
    public, own = no_text(root, workspace=None), no_text(root)
    assert public.sha256 == own.sha256
    fall, anderer = knowledge_of(root), knowledge_of(root, "anderer")
    refused(fall, own.sha256)
    refused(anderer, public.sha256)
    result = delete_original(context(root, None), EVERYTHING, public.retrieval_id, actor="jutta")
    assert result.complete, [s.errors for s in result.scopes]
    assert [r["code"] for r in failures_of(fall, own.sha256)] == ["text_not_decodable"]
    assert stored(anderer.path) == [], "the workspace without a copy of its own keeps the failure"
    assert fall.verify_store()["problems"] == [] and anderer.verify_store()["problems"] == []


# -- 10: verify ------------------------------------------------------------------------------------------------

def test_10_verify_reports_a_row_without_its_original_and_a_failure_beside_a_text_version(root):
    knowledge = knowledge_of(root)
    document = json_original(root)
    version = knowledge.prepare_text(document.sha256, actor="jutta")
    refused(knowledge, document.sha256, "/leer")
    assert knowledge.verify_store()["problems"] == []
    insert = ("INSERT INTO text_failures (original_sha256, pointer, representation, code, tool, tool_version, at, "
              "actor) VALUES (?, ?, ?, 'no_json_text', 'json-pointer', 'x', '2026-12-06T10:00:00+00:00', 'jutta')")
    with sqlite3.connect(knowledge.path) as db:
        assert db.execute("SELECT count(*) FROM text_failures").fetchone()[0] == 1
        db.execute(insert, ("d" * 64, "", "JSON field /text"))                 # an original nobody stores
        db.execute("DROP TRIGGER text_failures_not_beside_a_text_version")     # with the operator's rights
        db.execute(insert, (document.sha256, "", "JSON field /text"))          # beside the text version
    problems = knowledge.verify_store()["problems"]
    assert len(problems) == 3, problems
    assert problems[2] == "trigger text_failures_not_beside_a_text_version is missing", problems
    assert any("dddddddddddd" in p and "no longer stored" in p for p in problems), problems
    assert any(document.sha256[:12] in p and "a text version of the same" in p for p in problems), problems
    assert all(JSON_TEXT[:20] not in p and str(root) not in p for p in problems)
    assert [v["id"] for v in knowledge.text_versions_of(document.sha256)] == [version["id"]]


# -- 5, 10: one write logic; the Redaktion after a restart; the command line ------------------------------------

def run(*arguments) -> int:
    return knowledge_cli.main([*arguments])


def test_5_10_the_reason_outlives_the_redaktion_and_reads_the_same_on_the_command_line(scene, tmp_path, capsys,
                                                                                       caplog):
    caplog.set_level(logging.DEBUG)
    sha256 = scene.pdf()
    original = scene.ctx.originals().list(authority=scene.knowledge.authority, sha256=sha256)[0]
    scene.stand_in.install(text=GOOD_TEXT, exit=1)
    app, client = redaktion(SimpleNamespace(root=scene.root), tmp_path)
    answer = send(app, client, "POST", f"/quelle/{original.retrieval_id}/verarbeiten")          # the job
    assert answer.status_code == 303
    job_page = readable(wait_for(app, client, answer.headers["location"], original))
    by_the_job = one(stored(scene.knowledge.path))
    assert (by_the_job["code"], by_the_job["number"], by_the_job["actor"]) == ("pdf_not_opened", 1, "jutta")
    sentence = note_of(by_the_job)
    assert sentence.startswith(NOT_OPENED)
    page = readable(client.get(f"/quelle/{original.retrieval_id}").text)
    assert "Noch keine Textfassung" in page and sentence in page
    # the Redaktion is started again: it remembers no job, and the reason is still there
    app, client = redaktion(SimpleNamespace(root=scene.root), tmp_path)
    assert app.state.jobs.last(f"quelle:{original.retrieval_id}") is None
    again = readable(client.get(f"/quelle/{original.retrieval_id}").text)
    assert f"Noch keine Textfassung. Letzter Versuch: Original {sha256[:12]}: {sentence}" in again, \
        "after a restart of the Redaktion the page of the document names no reason"
    # the command line: the list shows the stored reason; a failing attempt words its own from the same table
    arguments = (sha256, "--workspace", "fall", "--actor", "tester", "--store", str(scene.root))
    assert run("text", "list", *arguments) == cli_common.OK
    listed = capsys.readouterr()
    assert sentence in listed.out and "kein Text (pdftotext (reading order))" in listed.out
    scene.stand_in.install(text=GOOD_TEXT, exit=99)
    assert run("text", "prepare", *arguments) == cli_common.USAGE
    failed = capsys.readouterr()
    by_the_command = one(stored(scene.knowledge.path))
    assert note_of(by_the_command) in failed.err and "Code 99" in failed.err and "return code 99" in failed.err
    # one write logic: the row of the command is the row of the job, with another reason and another actor
    assert {k: by_the_command[k] for k in ("id", "original_sha256", "pointer", "representation", "tool",
                                           "tool_version")} \
        == {k: by_the_job[k] for k in ("id", "original_sha256", "pointer", "representation", "tool", "tool_version")}
    assert (by_the_command["code"], by_the_command["number"], by_the_command["actor"]) == ("pdftotext_failed", 99,
                                                                                         "tester")
    assert "Code 99" in readable(client.get(f"/quelle/{original.retrieval_id}").text)
    # a success: the page and the list name no failure any more
    scene.stand_in.install(text=GOOD_TEXT)
    assert run("text", "prepare", *arguments) == cli_common.OK
    done = capsys.readouterr()
    assert "bereit" in done.out and "kein Text" not in done.out and done.err == ""
    after = readable(client.get(f"/quelle/{original.retrieval_id}").text)
    assert "Letzter Versuch" not in after and "Noch keine Textfassung" not in after
    # nothing the child wrote, nothing of its text and no path of this machine anywhere
    for shown in (job_page, page, again, after, listed.out, listed.err, failed.out, failed.err, done.out,
                  caplog.text, json.dumps(by_the_job), json.dumps(by_the_command)):
        assert STDERR_MARK not in shown and "Illegal character" not in shown
        assert str(scene.stand_in.bin) not in shown and str(tmp_path) not in shown.replace(str(scene.root), "")


def test_2_nothing_of_standard_error_of_the_text_or_of_a_path_is_kept_with_a_failure(scene, tmp_path):
    sha256 = scene.pdf()
    scene.stand_in.install(text=GOOD_TEXT, exit=1, stderr_bytes=200_000)
    assert "refused" in scene.attempt(sha256)
    row = one(stored(scene.knowledge.path))
    assert row["code"] == "pdf_not_opened"
    held = []
    for path in sorted(scene.root.rglob("*")):
        if path.is_file() and not path.is_symlink():
            data = path.read_bytes()
            held += [f"{path.name}: {mark}" for mark in (STDERR_MARK, TEXT_MARK, str(tmp_path))
                     if mark.encode() in data and not (mark == str(tmp_path) and path.suffix == ".json")]
    assert held == [], "what the child wrote, or a path of this machine, is kept in the store"
    assert all(isinstance(row[c], (str, int, float, type(None))) for c in COLUMNS)
    assert len(json.dumps(row)) < 600
    assert os.sep not in "".join(str(row[c]) for c in ("code", "tool", "tool_version", "at", "actor", "pointer"))
