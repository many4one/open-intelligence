"""K3a (#198), sub-package „identity of text versions“: schema step 15 → 16 of the knowledge database, part A1.

**The problem (reproduced here through the product code).** An HTML original without markup has the same text as
its page source. Its older text version (representation: the page source, ``superseded``) and today's HTML text
extraction then have the same text SHA-256, and at schema 15 a text version was unique by (text SHA-256, original
SHA-256, field) only. So the job „Text gewinnen“ could never store today's text version: it found the older row,
reported success and returned it, and the Redaktion called the text missing for ever.

**The decision.** The representation is part of a text version's identity: (text SHA-256, original SHA-256, field,
representation). Text versions of different representations may name the same content-addressed text file. SQLite
cannot change a table's UNIQUE rule, so the step rebuilds ``text_versions`` inside the migration's one transaction.

What is tested:

- the reproduced case works, and the older row, its uid, its evidence and its matching rule are untouched;
- the migration of a schema-15 store that holds data (evidence with quotes and offsets, a blocked and a deleted
  text version, erasure records, text files shared by two originals, several text versions of one key, a superseded
  page-source version) changes no value of any row of any table;
- a migrated database has the schema of a freshly created one; foreign keys, triggers and indexes work;
- the step is rolled back when it is interrupted at any statement (an error raised there, and a process killed
  there), and a repeated run ends correctly; it can run again on a database that has the new shape (after the
  repeatable erasure step of K2 set the version back to 14);
- a store that is only read refuses a database at schema 15 and changes nothing (E-1);
- no protection decision is got around by a text version of another representation: older or newer row blocked or
  deleted, the original deleted, a block of the public area.

The store at schema 15 is made by the product code with the version held back (``held_at_15``), and the one
trigger that names the unique key is put back to the wording schema 15 had (``V15_NEVER_REPLACED``, copied from a
database of commit 028ff8a), so the migration starts from what a real store holds. No database file is kept in the
repository."""

from contextlib import contextmanager
import hashlib
import multiprocessing
import shutil
import signal
import sqlite3
import time
from types import SimpleNamespace

import pytest

import k3a_schema16_children
from open_intelligence.acquisition.common import LOCAL_FILE, private_file_restrictions, public_restrictions
from open_intelligence.acquisition.deletion import delete_original
from open_intelligence.cli_common import context
from open_intelligence.data import sqlite_schema
from open_intelligence.data.original_store import OriginalRecord
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.documents import source_text
from open_intelligence.knowledge import erasure, store as knowledge_store
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore, table_digests
from test_k3a_text_reuse import (a_claim, as_the_redaktion, knowledge_of, later_version, redaktion, rows_of, send,
                                 text_files)
from test_redaktion_library import EVERYTHING

SPAWN = multiprocessing.get_context("spawn")
# An HTML original without any markup: the HTML text extraction gives exactly its page source.
PLAIN = ("Der Verband fordert einen Kostendeckel von einem Prozent für alle Depots im Land und eine jährliche "
         "Veröffentlichung der Verwaltungskosten.")
OLD_QUOTE = "einen Kostendeckel von einem Prozent"
NEW_QUOTE = "eine jährliche Veröffentlichung der Verwaltungskosten"
OTHER = "Zweites Papier: Die Aufsicht soll die Kosten jedes Jahr prüfen und das Ergebnis veröffentlichen."
SECRET = "Die Kommission empfiehlt vertraulich einen Deckel von zwölf Promille"

OLD_COLUMNS = ["id", "sha256", "original_sha256", "retrieval_id", "pointer", "representation", "tool",
               "tool_version", "chars", "pages", "created_at", "created_by", "uid"]
# The table as schema 15 had it and as schema 16 makes it (white space collapsed), and the one trigger whose
# wording follows the unique key.
V15_TABLE = ("CREATE TABLE text_versions ( id INTEGER PRIMARY KEY, sha256 TEXT NOT NULL, original_sha256 TEXT NOT "
             "NULL, retrieval_id TEXT NOT NULL, pointer TEXT NOT NULL DEFAULT '', representation TEXT NOT NULL, tool "
             "TEXT NOT NULL, tool_version TEXT NOT NULL, chars INTEGER NOT NULL, pages INTEGER, created_at TEXT NOT "
             "NULL, created_by TEXT NOT NULL, uid TEXT, UNIQUE (sha256, original_sha256, pointer))")
V15_NEVER_REPLACED = (
    "CREATE TRIGGER text_versions_never_replaced BEFORE INSERT ON text_versions WHEN EXISTS (SELECT 1 FROM "
    "text_versions WHERE id = NEW.id) OR EXISTS (SELECT 1 FROM text_versions WHERE sha256 = NEW.sha256 AND "
    "original_sha256 = NEW.original_sha256 AND pointer = NEW.pointer) OR EXISTS (SELECT 1 FROM text_versions WHERE "
    "uid = NEW.uid)\nBEGIN SELECT RAISE(ABORT, 'a stored row is never replaced'); END")
V16_KEY = "UNIQUE (sha256, original_sha256, pointer, representation)"
V16_NEVER_REPLACED = V15_NEVER_REPLACED.replace("AND pointer = NEW.pointer)",
                                                "AND pointer = NEW.pointer AND representation = NEW.representation)")


def flat(sql: str | None) -> str | None:
    return " ".join(sql.split()) if sql is not None else None


def put_html(root, content: bytes, workspace: str | None = "fall", name: str = "seite.html"):
    """An HTML original: in a workspace as a person's upload, in the public area as a connector stores it."""
    record = OriginalRecord(content, "sec" if workspace is None else LOCAL_FILE, "document", name,
                            f"https://example.test/{name}", f"https://example.test/{name}",
                            "2026-11-24T10:00:00+00:00", "text/html", 200, {})
    restrictions = public_restrictions() if workspace is None else private_file_restrictions()
    return context(root, workspace).originals().put(record, restrictions=restrictions,
                                                    authority=EVERYTHING).retrieval


def put_text(root, text: str, name: str, workspace: str = "fall"):
    record = OriginalRecord(text.encode(), LOCAL_FILE, "document", name, f"https://example.test/{name}",
                            f"https://example.test/{name}", "2026-11-24T10:00:00+00:00", "text/plain", 200, {})
    return context(root, workspace).originals().put(record, restrictions=private_file_restrictions(),
                                                    authority=EVERYTHING).retrieval


def older_quote(root, page, *, quote: str = OLD_QUOTE, confirmed: bool = True) -> SimpleNamespace:
    """A claim whose quote rests on the **older** text version of an HTML original: its page source, as text
    versions of HTML were made before the HTML text extraction."""
    knowledge = knowledge_of(root)
    claim = a_claim(knowledge, "Der Verband fordert einen Kostendeckel.")
    with pytest.MonkeyPatch.context() as earlier:
        earlier.setattr(source_text, "text_of", lambda r, c, p=None: (c.decode("utf-8"), source_text.PAGE_SOURCE))
        added = knowledge.add_quote(claim, sha256=page.sha256, quote=quote, actor="jutta")
    assert added["status"] == "verified"
    assert knowledge.text_version(added["text_version"])["representation"] == source_text.PAGE_SOURCE
    if confirmed:
        knowledge.assess(claim, decision="confirmed", note="geprüft", actor="jutta",
                         state=knowledge.status(claim)["state"])
    return SimpleNamespace(knowledge=knowledge, claim=claim, page=page, evidence=added["evidence"],
                           old=added["text_version"])


def evidence_row(knowledge, evidence: int) -> dict:
    with knowledge._db() as db:
        return dict(db.execute("SELECT * FROM evidence WHERE id = ?", (evidence,)).fetchone())


def row_of(knowledge, version: int) -> dict:
    with knowledge._db() as db:
        return dict(db.execute("SELECT * FROM text_versions WHERE id = ?", (version,)).fetchone())


def both_forms(root, workspace: str | None = "fall") -> SimpleNamespace:
    """The reproduced case after it works: the older page-source version with its quote, and today's HTML text
    version of the same original with the same text, made by ``prepare_text`` (the job „Text gewinnen“)."""
    made = older_quote(root, put_html(root, PLAIN.encode(), workspace))
    today = made.knowledge.prepare_text(made.page.sha256, actor="jutta")
    assert today["representation"] == source_text.HTML_TEXT and today["id"] != made.old, \
        "today's text version of an HTML original whose page source has the same text is not made"
    made.new = today["id"]
    made.file = made.knowledge._text_path(today["sha256"])
    assert row_of(made.knowledge, made.old)["sha256"] == today["sha256"] and made.file.is_file()
    return made


# -- A1: the reproduced case ---------------------------------------------------------------------------------

def test_a1_the_job_makes_todays_text_version_beside_an_older_one_with_the_same_text(root):
    made = older_quote(root, put_html(root, PLAIN.encode()))
    knowledge, sha = made.knowledge, made.page.sha256
    old_row, old_evidence, files = row_of(knowledge, made.old), evidence_row(knowledge, made.evidence), \
        text_files(knowledge)
    assert hashlib.sha256(PLAIN.encode()).hexdigest() == old_row["sha256"], "the page source is the text"
    desk = as_the_redaktion(root)
    with pytest.raises(KnowledgeError, match="no text version"):     # the Redaktion gains nothing in a request
        desk.stored_text(sha, "", knowledge_store.TEXT_QUOTE)
    prepared = desk.prepare_text(sha, actor="jutta")                 # what the job „Text gewinnen“ calls
    assert prepared["representation"] == source_text.HTML_TEXT, \
        "prepare_text reports success and returns the older page-source version; today's is never stored"
    assert prepared["id"] != made.old and prepared["sha256"] == old_row["sha256"]
    assert (prepared["original_sha256"], prepared["pointer"]) == (old_row["original_sha256"], old_row["pointer"])
    # one content-addressed file for both text versions, unchanged
    assert text_files(knowledge) == files and len(files) == 1
    version, text = desk.stored_text(sha, "", knowledge_store.TEXT_QUOTE)
    assert (version["id"], text) == (prepared["id"], PLAIN)
    shown = {v["id"]: v["superseded"] for v in desk.text_versions_of(sha)}
    assert shown == {made.old: True, prepared["id"]: False}
    # a quote of the Redaktion lands on today's text version
    other = a_claim(desk, "Der Verband will die Kosten jedes Jahr veröffentlicht sehen.")
    added = desk.add_quote(other, sha256=sha, quote=NEW_QUOTE, actor="jutta")
    assert (added["status"], added["text_version"]) == ("verified", prepared["id"])
    # the older row, its uid, its evidence and its matching rule are untouched; its quote verifies in version 1
    assert {k: row_of(knowledge, made.old)[k] for k in OLD_COLUMNS} == {k: old_row[k] for k in OLD_COLUMNS}
    assert evidence_row(knowledge, made.evidence) == old_evidence
    assert knowledge._verify_quote(old_evidence) == (
        "ok", f"at characters {old_evidence['char_start']}–{old_evidence['char_end']} of text version {made.old}")
    [outcome] = knowledge.verify(made.claim, actor="jutta")
    assert (outcome["evidence"], outcome["result"]) == (made.evidence, "ok")
    assert knowledge.status(made.claim)["usable"]
    assert knowledge.verify_store()["problems"] == []
    # asked again, the job finds today's text version and makes no third one
    assert desk.prepare_text(sha, actor="jutta")["id"] == prepared["id"]
    assert [r["id"] for r in rows_of(knowledge, sha)] == [made.old, prepared["id"]]


def test_a1_in_the_redaktion_the_job_ends_the_missing_text_and_a_quote_can_be_entered(root, tmp_path):
    made = older_quote(root, put_html(root, PLAIN.encode()))
    app, client = redaktion(SimpleNamespace(root=root), tmp_path)
    page = f"/quelle/{made.page.retrieval_id}"
    answer = send(app, client, "POST", f"{page}/verarbeiten")
    assert answer.status_code == 303
    deadline = time.monotonic() + 30
    while app.state.jobs.running(f"quelle:{made.page.retrieval_id}") is not None:
        assert time.monotonic() < deadline, "the job did not end"
        time.sleep(0.02)
    versions = made.knowledge.text_versions_of(made.page.sha256)
    assert [v["superseded"] for v in versions] == [True, False], \
        "after the job „Text gewinnen“ the original still has only its older page-source text version"
    answer = send(app, client, "POST", f"{page}/beleg", {"aussage": str(made.claim), "quote": NEW_QUOTE,
                                                          "direction": "supports"})
    assert answer.status_code == 303, answer.text
    latest = made.knowledge.evidence(made.claim)[-1]
    assert (latest["quote_status"], latest["text_version"]) == ("verified", versions[1]["id"])


def test_a1_the_source_page_no_longer_promises_a_text_version_at_the_first_quote(root, tmp_path):
    made = older_quote(root, put_html(root, PLAIN.encode()))
    app, client = redaktion(SimpleNamespace(root=root), tmp_path)
    shown = client.get(f"/quelle/{made.page.retrieval_id}").text
    assert "entsteht beim ersten Zitat" not in shown, "the Redaktion gains no text at a quote (K3a, 4.9)"
    assert "Textfassung und Suchindex nachholen" in shown


def test_a1_text_versions_of_one_form_stay_unique_and_the_database_refuses_a_replacement(root):
    made = both_forms(root)
    knowledge = made.knowledge
    new = row_of(knowledge, made.new)
    columns = [c for c in OLD_COLUMNS if c not in ("id", "uid")]
    for verb in ("INSERT", "INSERT OR REPLACE", "INSERT OR IGNORE"):
        with knowledge._db() as db, pytest.raises(sqlite3.DatabaseError, match="never replaced"):
            db.execute(f"{verb} INTO text_versions ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))})",
                       [new[c] for c in columns])
    assert [r["id"] for r in rows_of(knowledge, made.page.sha256)] == [made.old, made.new]


# -- the store at schema 15 ----------------------------------------------------------------------------------

@contextmanager
def held_at_15():
    """Within this block the knowledge store makes and expects schema version 15: every step of the product code
    up to 15 runs, none after it, and a text version is written with the columns schema 15 had."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(knowledge_store, "SCHEMA_VERSION", 15)
        # a text version made at schema 15 has the columns of schema 15 and no others
        patch.setattr(knowledge_store, "DIAGNOSTIC_COLUMNS", (), raising=False)
        yield


@pytest.fixture
def held_at_16(monkeypatch):
    """For a test about the step to 16 alone: the knowledge store makes and expects schema version 16, and the step
    to 17 (#204, the marks of wordings) does not run. That step is the subject of ``test_wording_marks``; that a
    database of schema 14 reaches today's version is held in ``test_k3a_schema15``."""
    monkeypatch.setattr(knowledge_store, "SCHEMA_VERSION", 16)


# every test of this file is such a test
pytestmark = pytest.mark.usefixtures("held_at_16")



def version_of(path) -> int:
    db = sqlite_schema.open_read_only(path)
    try:
        return sqlite_schema.version(db)
    finally:
        db.close()


def catalogue(path) -> set:
    db = sqlite_schema.open_read_only(path)
    try:
        return set(db.execute("SELECT type, name, tbl_name, sql FROM sqlite_master").fetchall())
    finally:
        db.close()


def dump(path) -> dict:
    """Every row of every table, by table, in row order, with the names of the columns."""
    db = sqlite_schema.open_read_only(path)
    try:
        found = {}
        for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name").fetchall():
            cursor = db.execute(f'SELECT * FROM "{name}" ORDER BY rowid')
            found[name] = ([c[0] for c in cursor.description], cursor.fetchall())
        return found
    finally:
        db.close()


# What the second part of the step to 16 adds (the table of failed text extractions; ``test_k3a_text_failures``).
ADDED_BY_PART_2 = {("table", "text_failures"), ("index", "sqlite_autoindex_text_failures_1"),
                   ("trigger", "text_failures_not_beside_a_text_version"), ("trigger", "text_failures_key_kept"),
                   ("trigger", "text_versions_end_failure")}


def old_values(found: dict) -> dict:
    """``dump`` without the columns schema 16 adds to ``text_versions`` and without the table it adds (which a
    migration leaves empty)."""
    columns, rows = found["text_versions"]
    keep = [i for i, c in enumerate(columns) if c in OLD_COLUMNS]
    found = {**found, "text_versions": ([columns[i] for i in keep], [tuple(r[i] for i in keep) for r in rows])}
    assert found.pop("text_failures", ([], []))[1] == [], "a migration made a row in the table of failed extractions"
    return found


def snapshot(directory) -> dict:
    return {str(p.relative_to(directory)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(directory.rglob("*")) if p.is_file() and p.name != ".deletion.lock"}


def build_at_15(root) -> dict:
    """A workspace whose knowledge database is at schema 15 and holds what a store in use holds."""
    for name in ("fall", "anderer"):
        WorkspaceRegistry(root).create(name, actor="jutta", purpose="test", protection="standard")
    made = {}
    with held_at_15():
        # a superseded page-source version of an HTML original without markup, with a confirmed quote
        html = older_quote(root, put_html(root, PLAIN.encode()))
        knowledge = html.knowledge
        made["html"] = {"sha256": html.page.sha256, "claim": html.claim, "evidence": html.evidence, "old": html.old}
        # two originals with the same text: one content-addressed file for two text versions
        twin_a = put_text(root, OTHER, "papier.txt")
        twin_b = put_html(root, f"<p>{OTHER}</p>".encode(), name="papier.html")
        first = knowledge.prepare_text(twin_a.sha256, actor="jutta")
        second = knowledge.prepare_text(twin_b.sha256, actor="jutta")
        assert first["sha256"] == second["sha256"] and first["original_sha256"] != second["original_sha256"]
        claim = knowledge.add_claim_with_quote("Die Aufsicht soll die Kosten prüfen.", kind="quellenaussage",
                                               rendering="sinngemaess", actor="jutta", sha256=twin_a.sha256,
                                               quote="Die Aufsicht soll die Kosten jedes Jahr prüfen")["claim"]
        made["twins"] = {"a": first["id"], "b": second["id"], "sha256": first["sha256"], "claim": claim}
        # several text versions of one key (another version of the tool)
        made["later"] = later_version(knowledge, first, OTHER + " Nachtrag der späteren Werkzeugversion.")["id"]
        # a blocked text version
        blocked = put_text(root, "Gesperrtes Papier: " + OTHER, "gesperrt.txt")
        version = knowledge.prepare_text(blocked.sha256, actor="jutta")
        knowledge.block("text_version", version["id"], reason="privacy", actor="jutta")
        made["blocked"] = version["id"]
        # a deleted text version whose wording stood in an article: erasure records
        secret = put_text(root, f"Vermerk. {SECRET}. Ende.", "vermerk.txt")
        cited = knowledge.add_claim_with_quote("Die Kommission empfiehlt einen Deckel.", kind="quellenaussage",
                                               rendering="sinngemaess", actor="jutta", sha256=secret.sha256,
                                               quote=SECRET)
        articles = Articles(knowledge)
        articles.create("vermerk", title="Vermerk", actor="jutta")
        articles.save("vermerk", f"# Vermerk\n\nDort steht: „{SECRET}“. {{: .quellenaussage}}\n", actor="jutta")
        deleted = evidence_row(knowledge, cited["evidence"])["text_version"]
        knowledge.block("text_version", deleted, reason="privacy", actor="jutta", delete=True)
        made["deleted"] = deleted
        with knowledge._db() as db:
            assert db.execute("SELECT count(*) FROM erasures").fetchone()[0] > 0, "the fixture holds no erasure record"
            assert {r[0] for r in db.execute("SELECT mode FROM blocks")} == {"blocked", "deleted"}
            # the wording of schema 15 for the one trigger that follows the unique key
            stored = db.execute("SELECT sql FROM sqlite_master WHERE name = 'text_versions_never_replaced'").fetchone()[0]
            if stored != V15_NEVER_REPLACED:
                db.execute("DROP TRIGGER text_versions_never_replaced")
                db.execute(V15_NEVER_REPLACED)
            assert flat(db.execute("SELECT sql FROM sqlite_master WHERE name = 'text_versions'").fetchone()[0]) \
                == V15_TABLE
    path = knowledge.path
    assert version_of(path) == 15
    return made


@pytest.fixture(scope="module")
def prepared_at_15(tmp_path_factory):
    root = tmp_path_factory.mktemp("k3a-schema-15") / "store"
    return root, build_at_15(root)


@pytest.fixture
def old(tmp_path, prepared_at_15) -> SimpleNamespace:
    """A copy of the store whose knowledge database is at schema 15."""
    template, made = prepared_at_15
    root = tmp_path / "store"
    shutil.copytree(template, root)
    ctx = context(root, "fall")
    path = ctx.directory / "wissen.sqlite3"
    assert version_of(path) == 15
    return SimpleNamespace(root=root, ctx=ctx, path=path, made=made)


@pytest.fixture(scope="module")
def fresh(tmp_path_factory):
    """A knowledge database the current code made from nothing, at schema 16 (``held_at_16``; made once for the
    file, so the version is held here too)."""
    root = tmp_path_factory.mktemp("k3a-schema-neu") / "store"
    WorkspaceRegistry(root).create("fall", actor="jutta", purpose="test", protection="standard")
    knowledge = knowledge_of(root)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(knowledge_store, "SCHEMA_VERSION", 16)
        with knowledge._db():
            pass
    return knowledge.path


def migrate(old) -> KnowledgeStore:
    knowledge = knowledge_of(old.root)
    with knowledge._db():
        pass
    return knowledge


def assert_migrated(old, before: dict, digests: dict) -> None:
    """The database is at the current schema and holds every row with every value it held (``before``: the dump,
    ``digests``: ``table_digests``) and is whole."""
    assert version_of(old.path) == knowledge_store.SCHEMA_VERSION
    assert old_values(dump(old.path)) == before
    after = table_digests(old.path, {t: v["columns"] for t, v in digests["tables"].items()})
    for name, table in digests["tables"].items():
        now = after["tables"][name]
        assert (now["rows"], now["content"], now["uids"]) == (table["rows"], table["content"], table["uids"]), name
    db = sqlite_schema.open_read_only(old.path)
    try:
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
    finally:
        db.close()


# -- the migration keeps every value ---------------------------------------------------------------------------

def test_the_step_to_16_changes_no_value_of_any_row_of_any_table(old):
    before, digests, files = dump(old.path), table_digests(old.path), snapshot(old.ctx.directory / "wissen")
    assert before["text_versions"][0] == OLD_COLUMNS and len(before["text_versions"][1]) >= 6
    assert len(before["evidence"][1]) >= 2 and len(before["erasures"][1]) >= 1 and len(before["blocks"][1]) >= 2
    report = knowledge_of(old.root).migrate()
    assert knowledge_store.SCHEMA_VERSION == 16, "the schema step 16 does not exist"
    assert (report["from"], report["to"], report["problems"]) == (15, 16, [])
    assert_migrated(old, before, digests)
    assert snapshot(old.ctx.directory / "wissen") == files, "the migration touched a text file"
    # the columns the step adds are empty for every text version made before it: nothing is known about them
    columns, rows = dump(old.path)["text_versions"]
    added = [c for c in columns if c not in OLD_COLUMNS]
    assert added and all(row[columns.index(c)] is None for row in rows for c in added)
    again = knowledge_of(old.root).migrate()
    assert (again["from"], again["to"], again["problems"]) == (16, 16, [])
    assert_migrated(old, before, digests)


def test_after_the_step_every_historical_quote_verifies_at_the_same_span_in_the_same_text_version(old):
    made = old.made
    with held_at_15():
        knowledge = knowledge_of(old.root)
        rows = {e: evidence_row(knowledge, e) for e in (made["html"]["evidence"],)}
        checked = {e: knowledge._verify_quote(row) for e, row in rows.items()}
        uids = {v: row_of(knowledge, v)["uid"] for v in (made["html"]["old"], made["twins"]["a"], made["twins"]["b"],
                                                          made["later"], made["blocked"], made["deleted"])}
        usable = knowledge.status(made["html"]["claim"])["usable"]
    assert usable and all(result == "ok" for result, _ in checked.values())
    knowledge = migrate(old)
    assert version_of(old.path) == 16
    for evidence, row in rows.items():
        assert evidence_row(knowledge, evidence) == row
        assert knowledge._verify_quote(row) == checked[evidence]
    assert {v: row_of(knowledge, v)["uid"] for v in uids} == uids
    assert knowledge.status(made["html"]["claim"])["usable"]
    assert knowledge.text_version(made["blocked"])["blocked"] == "blocked"
    assert knowledge.text_version(made["deleted"])["blocked"] == "deleted"
    with pytest.raises(KnowledgeError, match="blocked"):
        knowledge.read_text(made["blocked"])
    assert knowledge.verify_store()["problems"] == []
    assert knowledge.unfinished_deletions() == []
    # of several text versions of one key the one made last still counts, and the shared file is still shared
    twins = made["twins"]
    assert knowledge.prepare_text(row_of(knowledge, twins["a"])["original_sha256"], actor="jutta")["id"] == made["later"]
    assert knowledge._text_users(twins["sha256"], twins["a"]) == [twins["b"]]
    # and now today's text version of the HTML original without markup can be made (A1)
    today = knowledge.prepare_text(made["html"]["sha256"], actor="jutta")
    assert today["representation"] == source_text.HTML_TEXT and today["id"] != made["html"]["old"]


# -- the schema: a migrated database is a fresh one --------------------------------------------------------------

def test_a_migrated_database_has_the_schema_of_a_fresh_one_and_only_the_identity_changed(old, fresh):
    before = catalogue(old.path)
    migrate(old)
    after = catalogue(old.path)
    assert version_of(old.path) == 16 and version_of(fresh) == 16
    assert after == catalogue(fresh), "a migrated database and a fresh one differ in their schema"
    gone, new = before - after, {e for e in after - before if (e[0], e[1]) not in ADDED_BY_PART_2}
    assert {(e[0], e[1]) for e in gone} == {("table", "text_versions"), ("trigger", "text_versions_never_replaced")}
    assert {(e[0], e[1]) for e in new} == {("table", "text_versions"), ("trigger", "text_versions_never_replaced")}
    table = flat(next(e[3] for e in new if e[0] == "table"))
    assert V16_KEY in table and "UNIQUE (sha256, original_sha256, pointer)" not in table
    assert table.startswith(V15_TABLE.removesuffix(" UNIQUE (sha256, original_sha256, pointer))")), \
        "the columns schema 15 had are no longer the first columns, in their order"
    assert next(e[3] for e in new if e[0] == "trigger") == V16_NEVER_REPLACED
    # everything on and around the table: its indexes (the lookup index of schema 15 too) and its four triggers
    names = {e[1] for e in after if e[2] == "text_versions"}
    assert names == {"text_versions", "sqlite_autoindex_text_versions_1", "text_versions_uid",
                     "text_versions_original", "text_versions_uid_checked", "text_versions_never_replaced",
                     "text_versions_uid_given", "text_versions_uid_kept",
                     "text_versions_end_failure"}        # the last: part 2 of the step
    db = sqlite_schema.open_read_only(old.path)
    try:
        assert [tuple(r[3:5]) for r in db.execute("PRAGMA foreign_key_list(evidence)") if r[2] == "text_versions"] \
            == [("text_version", "id")]
        unique = [[r[2] for r in db.execute(f'PRAGMA index_info("{name}")')]
                  for _, name, is_unique, *_ in db.execute("PRAGMA index_list(text_versions)") if is_unique]
        assert sorted(unique) == [["sha256", "original_sha256", "pointer", "representation"], ["uid"]]
    finally:
        db.close()


def test_after_the_step_foreign_keys_and_triggers_of_the_table_work(old):
    made = old.made
    knowledge = migrate(old)
    assert version_of(old.path) == 16
    row = row_of(knowledge, made["twins"]["a"])
    columns = [c for c in OLD_COLUMNS if c not in ("id", "uid")]
    marks = ", ".join("?" * len(columns))
    with knowledge._db() as db:
        # the foreign key of evidence: no evidence without its text version, no text version removed under evidence
        with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
            db.execute("DELETE FROM text_versions WHERE id = ?", (made["html"]["old"],))
        with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
            db.execute("UPDATE evidence SET text_version = 987654 WHERE id = ?", (made["html"]["evidence"],))
        # never replaced: by id, by the unique key, by uid; REPLACE and IGNORE are refused the same way
        for verb in ("INSERT", "INSERT OR REPLACE", "INSERT OR IGNORE"):
            with pytest.raises(sqlite3.DatabaseError, match="never replaced"):
                db.execute(f"{verb} INTO text_versions ({', '.join(columns)}) VALUES ({marks})",
                           [row[c] for c in columns])
            with pytest.raises(sqlite3.DatabaseError, match="never replaced"):
                db.execute(f"{verb} INTO text_versions (id, {', '.join(columns)}) VALUES (?, {marks})",
                           [row["id"], *[row[c] if c != "pointer" else "/anders" for c in columns]])
        with pytest.raises(sqlite3.DatabaseError, match="never replaced"):
            db.execute(f"INSERT INTO text_versions (uid, {', '.join(columns)}) VALUES (?, {marks})",
                       [row["uid"], *[row[c] if c != "pointer" else "/anders" for c in columns]])
        # a uid is given, checked and kept
        with pytest.raises(sqlite3.DatabaseError, match="uid must be"):
            db.execute(f"INSERT INTO text_versions (uid, {', '.join(columns)}) VALUES (?, {marks})",
                       ["kein-uid", *[row[c] if c != "pointer" else "/anders" for c in columns]])
        with pytest.raises(sqlite3.DatabaseError, match="uid never changes"):
            db.execute("UPDATE text_versions SET uid = ? WHERE id = ?", ("0" * 8 + "-0000-4000-8000-" + "0" * 12,
                                                                         row["id"]))
        db.execute("BEGIN")
        new = db.execute(f"INSERT INTO text_versions ({', '.join(columns)}) VALUES ({marks})",
                         [row[c] if c != "representation" else "eine andere Aufbereitung" for c in columns]).lastrowid
        given = db.execute("SELECT uid FROM text_versions WHERE id = ?", (new,)).fetchone()[0]
        db.execute("ROLLBACK")
        assert knowledge_store.UID_PATTERN.fullmatch(given)
        # K2: a protected historical row still changes only by an erasure record
        with pytest.raises(sqlite3.DatabaseError, match="changed only by an open erasure record"):
            db.execute("UPDATE article_versions SET body = 'anders'")
        with pytest.raises(sqlite3.DatabaseError, match="kept"):
            db.execute("DELETE FROM erasures")
    assert knowledge.verify_store()["problems"] == [] and erasure_problems(old.path) == []


def erasure_problems(path) -> list[str]:
    db = sqlite_schema.open_read_only(path)
    try:
        db.row_factory = sqlite3.Row
        return erasure.check(db)
    finally:
        db.close()


def test_the_step_can_run_again_after_the_erasure_step_of_k2_set_the_version_back(old):
    """``erasure.install`` (13 → 14) is repeatable and leaves the version at 14; the steps to 15 and to 16 follow
    at the next opening, on a database that has the indexes and the new shape already."""
    before, digests = dump(old.path), table_digests(old.path)
    migrate(old)
    assert version_of(old.path) == 16
    after = catalogue(old.path)
    values = dump(old.path)
    for _ in range(2):
        with sqlite3.connect(old.path) as db:
            erasure.install(db)
        assert version_of(old.path) == 14 and catalogue(old.path) == after
        with pytest.raises(KnowledgeError, match="not at the current schema version"):   # fail closed in between
            KnowledgeStore(old.ctx, EVERYTHING, read_only=True).claims()
        assert knowledge_of(old.root).verify_store()["problems"] == []     # opens it in its own scope
        assert version_of(old.path) == 16 and catalogue(old.path) == after and dump(old.path) == values
    assert_migrated(old, before, digests)
    assert {e[1] for e in after if e[0] == "index" and e[2] == "text_versions"} >= {"text_versions_original",
                                                                                   "text_versions_uid"}


# -- interrupted: an error at any statement, and a process killed ------------------------------------------------

class Stopped(Exception):
    """Not an error of SQLite: the process stops here."""


def stop_at(monkeypatch, path, number: int) -> dict:
    """From now on the ``number``-th statement of a write transaction on the database at ``path`` raises
    ``Stopped`` instead of running (``COMMIT`` counts). Returns what was seen: ``statements`` and ``stopped``."""
    real, seen = sqlite3.connect, {"statements": [], "stopped": None}

    class Watched(sqlite3.Connection):
        def execute(self, sql, *parameters):
            if self.in_transaction and seen["stopped"] is None:
                seen["statements"].append(" ".join(sql.split())[:70])
                if len(seen["statements"]) == number:
                    seen["stopped"] = seen["statements"][-1]
                    raise Stopped(seen["stopped"])
            return super().execute(sql, *parameters)

    def connect(database, *args, **kwargs):
        if str(database) == str(path):
            kwargs.setdefault("factory", Watched)
        return real(database, *args, **kwargs)
    monkeypatch.setattr(sqlite3, "connect", connect)
    return seen


def test_an_error_at_any_statement_of_the_step_rolls_it_back_and_the_next_run_ends_correctly(old):
    before, digests, schema = dump(old.path), table_digests(old.path), catalogue(old.path)
    stopped_at, number = [], 0
    while True:
        number += 1
        with pytest.MonkeyPatch.context() as patch:
            seen = stop_at(patch, old.path, number)
            try:
                with knowledge_of(old.root)._db():
                    pass
            except Stopped:
                pass
        if seen["stopped"] is None:
            break
        stopped_at.append(seen["stopped"])
        assert version_of(old.path) == 15, f"interrupted at {seen['stopped']!r}: the version moved"
        assert catalogue(old.path) == schema, f"interrupted at {seen['stopped']!r}: the schema changed"
        assert dump(old.path) == before, f"interrupted at {seen['stopped']!r}: a row changed"
        with held_at_15():       # the database is still a whole schema-15 database that the old code reads
            assert knowledge_of(old.root).status(old.made["html"]["claim"])["usable"]
        assert number < 200
    assert len(stopped_at) >= 8, f"the step was interrupted at {len(stopped_at)} statements only: {stopped_at}"
    assert any(s.startswith("DROP TABLE text_versions") for s in stopped_at)
    assert stopped_at[-1].startswith("COMMIT")
    assert_migrated(old, before, digests)        # the run that was not interrupted has made the step


KILL_AT = ["DROP TABLE text_versions", "CREATE UNIQUE INDEX text_versions_uid", "CREATE TRIGGER text_versions_uid_kept",
           "PRAGMA user_version = 16", "COMMIT"]


@pytest.mark.parametrize("marker", KILL_AT)
def test_a_process_killed_in_the_middle_of_the_step_leaves_a_database_the_next_run_migrates(old, fresh, marker):
    before, digests = dump(old.path), table_digests(old.path)
    process = SPAWN.Process(target=k3a_schema16_children.killed_at, args=(str(old.root), "fall", marker))
    process.start()
    process.join(120)
    assert process.exitcode == -signal.SIGKILL, \
        f"the process was not killed before {marker!r} (exit code {process.exitcode}): the step never ran it"
    # what the killed process left is rolled back by whoever opens the database next (SQLite's journal)
    assert dump(old.path) == before and version_of(old.path) == 15
    knowledge = migrate(old)
    assert_migrated(old, before, digests)
    assert catalogue(old.path) == catalogue(fresh)
    assert knowledge.verify_store()["problems"] == []
    assert not list(old.path.parent.glob("wissen.sqlite3-journal"))


# -- E-1: whoever only reads a database at 15 refuses it and changes nothing ---------------------------------

def test_a_read_only_store_at_15_refuses_and_changes_nothing(old):
    assert knowledge_store.SCHEMA_VERSION == 16
    before = snapshot(old.ctx.directory)
    reader = KnowledgeStore(old.ctx, EVERYTHING, read_only=True)
    for read in (reader.claims, lambda: reader.status(old.made["html"]["claim"]),
                 lambda: reader.text_versions_of(old.made["html"]["sha256"])):
        with pytest.raises(KnowledgeError, match="not at the current schema version"):
            read()
    assert snapshot(old.ctx.directory) == before and version_of(old.path) == 15
    migrate(old)                                      # the one step, in its own scope
    assert [claim["id"] for claim in reader.claims()]


# -- no protection decision is got around by another representation ----------------------------------------

def refused(knowledge, made, *, message: str = "blocked") -> None:
    """Nothing of the original's text can be read or made, through either text version, by either kind of store."""
    for store in (knowledge, as_the_redaktion(made.knowledge.ctx.root)):
        with pytest.raises(KnowledgeError, match=message):
            store.prepare_text(made.page.sha256, actor="jutta")
        with pytest.raises(KnowledgeError, match=message):
            store.stored_text(made.page.sha256, "", knowledge_store.TEXT_QUOTE)
        with pytest.raises(KnowledgeError, match=message):
            store.add_quote(made.claim, sha256=made.page.sha256, quote=NEW_QUOTE, actor="jutta")
        for version in [r["id"] for r in rows_of(made.knowledge, made.page.sha256)]:
            with pytest.raises(KnowledgeError):
                store.read_text(version)
    assert made.knowledge.status(made.claim)["usable"] is False
    assert all(e["quote"] is None for e in made.knowledge.evidence(made.claim))


@pytest.mark.parametrize("delete", [False, True], ids=["blocked", "deleted"])
def test_an_older_text_version_that_is_blocked_or_deleted_is_not_replaced_by_one_of_todays_form(root, delete):
    """Holds at schema 15 as well (a blocked text version blocks its original) and must keep holding: today's
    form would name the same file and make the same text readable again."""
    made = older_quote(root, put_html(root, PLAIN.encode()))
    knowledge = made.knowledge
    file = knowledge._text_path(row_of(knowledge, made.old)["sha256"])
    knowledge.block("text_version", made.old, reason="privacy", actor="jutta", delete=delete)
    assert file.is_file() is not delete
    refused(knowledge, made)
    assert [r["id"] for r in rows_of(knowledge, made.page.sha256)] == [made.old]
    assert file.is_file() is not delete, "the text file of a deleted text version was written again"
    assert knowledge.unfinished_deletions() == []


@pytest.mark.parametrize("which", ["old", "new"])
def test_blocking_either_of_two_text_versions_that_share_a_file_blocks_the_text_for_both(root, which):
    made = both_forms(root)
    knowledge = made.knowledge
    knowledge.block("text_version", getattr(made, which), reason="privacy", actor="jutta")
    refused(knowledge, made)
    assert made.page.sha256 in knowledge.blocked_originals()
    assert made.file.is_file(), "a block removes nothing"
    assert [r["id"] for r in rows_of(knowledge, made.page.sha256)] == [made.old, made.new]
    # the other row is not blocked itself, but it is the same content: it counts as blocked wherever one asks
    assert knowledge.text_versions_of(made.page.sha256) == []
    assert [knowledge.text_version(v)["blocked"] for v in (made.old, made.new)] == ["blocked", "blocked"]
    with knowledge._db() as db:
        assert [r["target_id"] for r in db.execute("SELECT target_id FROM blocks WHERE target_kind = 'text_version'")] \
            == [getattr(made, which)], "a block row was written for the other text version"
    assert knowledge.verify_store()["problems"] == []


@pytest.mark.parametrize("which", ["old", "new"])
def test_deleting_one_of_two_text_versions_that_share_a_file_keeps_the_file_for_the_other_and_reads_nothing(
        root, which):
    """The file stays exactly as long as a text version that is not deleted names it (ADR-080 section 1); the
    text is readable through neither, because a deleted text version blocks its original."""
    made = both_forms(root)
    knowledge = made.knowledge
    first, second = (made.old, made.new) if which == "old" else (made.new, made.old)
    knowledge.block("text_version", first, reason="privacy", actor="jutta", delete=True)
    assert made.file.is_file(), "the file went although a text version that is not deleted names it"
    assert knowledge._text_users(row_of(knowledge, first)["sha256"], first) == [second]
    assert knowledge._remove_unneeded_texts() == [] and made.file.is_file()
    refused(knowledge, made)
    assert knowledge.unfinished_deletions() == []
    assert [r["id"] for r in rows_of(knowledge, made.page.sha256)] == [made.old, made.new], "no third row is made"
    assert [knowledge.text_version(v)["blocked"] for v in (first, second)] == ["deleted", "blocked"]
    knowledge.block("text_version", second, reason="privacy", actor="jutta", delete=True)
    assert not made.file.exists(), "the file stays although only deleted text versions name it"
    assert knowledge.unfinished_deletions() == [] and knowledge.verify_store()["problems"] == []
    refused(knowledge, made)
    assert not made.file.exists()


def test_deleting_the_original_deletes_both_text_versions_and_their_one_file(root):
    made = both_forms(root)
    knowledge = made.knowledge
    result = delete_original(context(root, "fall"), EVERYTHING, made.page.retrieval_id, actor="jutta")
    assert result.complete
    assert not made.file.exists()
    assert [knowledge.text_version(v)["blocked"] for v in (made.old, made.new)] == ["deleted", "deleted"]
    assert knowledge.unfinished_deletions() == [] and knowledge.verify_store()["problems"] == []
    assert knowledge.status(made.claim)["usable"] is False
    assert PLAIN.encode() not in knowledge.path.read_bytes()
    assert text_files(knowledge) == {}
    # the same bytes imported again: a new original; nothing of the deleted text versions comes back
    assert knowledge.prune(actor="jutta") == []


def test_a_block_of_the_public_area_holds_for_both_text_versions_of_a_workspace(root):
    made = both_forms(root, workspace=None)             # an original of the public area, read by the workspace
    knowledge, public = made.knowledge, knowledge_of(root, None)
    own = public.prepare_text(made.page.sha256, actor="jutta")
    public.block("text_version", own["id"], reason="privacy", actor="jutta")
    refused(knowledge, made)
    assert [r["id"] for r in rows_of(knowledge, made.page.sha256)] == [made.old, made.new]
    assert knowledge.text_versions_of(made.page.sha256) == []
    assert [knowledge.text_version(v)["blocked"] for v in (made.old, made.new)] == ["blocked", "blocked"]


@pytest.mark.parametrize("delete", [False, True], ids=["blocked", "deleted"])
def test_a_block_set_while_the_text_is_gained_stops_the_new_text_version(root, monkeypatch, delete):
    """The older text version is blocked or deleted after ``prepare_text`` has read the original and before it
    stores: no row of today's form is made, and the file of a deleted text version is not written again."""
    from open_intelligence.knowledge import texts
    made = older_quote(root, put_html(root, PLAIN.encode()))
    knowledge = made.knowledge
    file = knowledge._text_path(row_of(knowledge, made.old)["sha256"])
    real = texts.extract

    def extract_and_block(*args, **kwargs):
        found = real(*args, **kwargs)
        knowledge_of(root).block("text_version", made.old, reason="privacy", actor="jutta", delete=delete)
        return found
    monkeypatch.setattr(texts, "extract", extract_and_block)
    with pytest.raises(KnowledgeError, match="blocked"):
        knowledge.prepare_text(made.page.sha256, actor="jutta")
    monkeypatch.setattr(texts, "extract", real)
    assert [r["id"] for r in rows_of(knowledge, made.page.sha256)] == [made.old], \
        "a text version of today's form was stored beside the blocked one"
    assert file.is_file() is not delete, "the text file of a deleted text version was written again"
    assert knowledge.unfinished_deletions() == []


@pytest.fixture
def root(tmp_path):
    root = tmp_path / "store"
    for name in ("fall", "anderer"):
        WorkspaceRegistry(root).create(name, actor="jutta", purpose="test", protection="standard")
    return root
