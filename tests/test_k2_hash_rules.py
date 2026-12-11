"""K2, work package 3 (#192, 4.3, L6, L7, L28, N19; ADR-080 sections 2, 3 and 6.5): one hash rule per table.

Every stored hash is recomputed here by an implementation of its own (only ``hashlib`` and ``json``, after the
rules written in ADR-080 section 3 and ``knowledge/hash_rules.py``), before and after a deletion erased wording
from article versions, passages and a collection version: saving and erasing give the same hash for the same
content. An erased body gives a new version hash; an erased title alone leaves it and lapses the approvals through
the erasure record; an erased passage gives it a new text hash and its neighbours new context hashes; an erased
collection title gives a new collection hash. Every hash cell that changed has a record with the hash before and
after; ``knowledge verify`` recomputes them and finds a missing or changed trigger and an open record."""

import hashlib
import json
import sqlite3

import pytest

from open_intelligence import cli_common
from open_intelligence.acquisition.deletion import delete_original
from open_intelligence.acquisition.imports import import_original
from open_intelligence.core.foundation import Operation
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.knowledge import erasure
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.collections import Collections
from open_intelligence.knowledge.store import KnowledgeStore

ACTOR = "tester"
AUTH = cli_common.operator_authority(ACTOR, {Operation.READ, Operation.PROCESS, Operation.PERSIST,
                                             Operation.REFERENCE, Operation.DELETE})
MARKER = "Der Verband fordert einen Kostendeckel von zwölf Promille"
DELETED = "[gelöscht]"


# -- the reference implementation: hashlib and json only ---------------------------------------------------

def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _canonical(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def ref_version(body: str) -> str:
    return _sha(body)


def ref_text(kind, label, text) -> str:
    return _sha(_canonical([kind, label, text]))


def ref_context(title, kind, section, table_head, neighbours) -> str:
    return _sha(_canonical([None if kind == "title" else title, section, table_head, neighbours]))


def ref_collection(kind, title, parts) -> str:
    return _sha(json.dumps({"kind": kind, "title": title,
                            "parts": [[p["article_uid"], p["version"], p["sha256"]] for p in parts]},
                           sort_keys=True, ensure_ascii=False, separators=(",", ":")))


def recompute(path) -> list[str]:
    """Every stored hash of the knowledge database against the reference; the differences."""
    wrong = []
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    try:
        for v in db.execute("SELECT * FROM article_versions"):
            if v["sha256"] != ref_version(v["body"]):
                wrong.append(f"version {v['id']}")
            passages = {p["position"]: dict(p) for p in db.execute("SELECT * FROM passages WHERE version = ?",
                                                                     (v["id"],))}
            title = v["title"] if any(p["kind"] == "title" for p in passages.values()) else None
            for p in passages.values():
                if p["text_sha256"] != ref_text(p["kind"], p["label"], p["text"]):
                    wrong.append(f"passage {p['id']} text")
                neighbours = [passages[n]["text_sha256"] for n in json.loads(p["neighbours"])]
                if p["context_sha256"] != ref_context(title, p["kind"], p["section"], p["table_head"], neighbours):
                    wrong.append(f"passage {p['id']} context")
        for c in db.execute("SELECT v.*, c.kind FROM collection_versions v JOIN collections c ON c.id = v.collection"):
            if c["sha256"] != ref_collection(c["kind"], c["title"], json.loads(c["parts"])):
                wrong.append(f"collection version {c['id']}")
    finally:
        db.close()
    return wrong


# -- a store with every kind of hashed row, each repeating the wording ------------------------------------

@pytest.fixture
def made(tmp_path):
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("alpha", actor=ACTOR, purpose="K2", protection="standard")
    ctx = cli_common.context(str(root), "alpha")
    original = import_original(ctx, AUTH, content=f"Stellungnahme. {MARKER}. Ende.".encode(), name="quelle.txt",
                               public_url="https://www.bundestag.de/quelle").retrieval
    knowledge = KnowledgeStore(ctx, AUTH)
    knowledge.add_verbatim_claim(sha256=original.sha256, quote=MARKER, actor=ACTOR)
    articles = Articles(knowledge)
    articles.create("bericht", title="Bericht", actor=ACTOR)
    articles.save("bericht", "# Bericht zum Deckel\n\n## Abschnitt eins\n\nErster Absatz ohne Wortlaut. {: .einordnung}"
                             f"\n\nZweiter Absatz: {MARKER}. {{: .einordnung}}\n\nDritter Absatz ohne. "
                             "{: .einordnung}\n\nVierter Absatz weit weg. {: .einordnung}\n\nFünfter Absatz. "
                             "{: .einordnung}\n\n## Abschnitt zwei\n\n"
                             f"| Spalte | {MARKER} |\n|---|---|\n| eins | zwei |\n", actor=ACTOR)
    articles.create("titel", title="Titel", actor=ACTOR)        # no heading: the title stands only in the version
    articles.save("titel", "Ein Absatz ohne den Satz. {: .einordnung}\n", actor=ACTOR,
                  title=f"Titel: {MARKER}")
    for p in articles.passages("titel"):
        articles.review("titel", p["position"], asserts_fact=False, basis="keine_tatsache", result="ok", actor="anna")
    articles.set_status("titel", "in_review", actor=ACTOR)
    articles.set_status("titel", "approved", actor="anna", purpose="Weitergabe")
    collections = Collections(articles)
    collections.create("band", kind="dossier", title="Band", actor=ACTOR)
    collections.save("band", [("bericht", 1), ("titel", 1)], actor=ACTOR, title=f"Band: {MARKER}")
    return {"ctx": ctx, "original": original, "knowledge": knowledge, "articles": articles,
            "collections": collections}


def _rows(path, sql, params=()):
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in db.execute(sql, params)]
    finally:
        db.close()


def test_n19_every_stored_hash_follows_its_rule_when_saved_and_after_the_erasure(made):
    knowledge, path = made["knowledge"], made["knowledge"].path
    assert recompute(path) == []
    before = {r["uid"]: r for r in _rows(path, "SELECT uid, text_sha256, context_sha256, position, version "
                                               "FROM passages")}
    versions = {r["uid"]: r for r in _rows(path, "SELECT uid, sha256, title FROM article_versions")}
    assert delete_original(made["ctx"], AUTH, made["original"].retrieval_id, actor=ACTOR).complete
    assert MARKER.encode() not in path.read_bytes()
    assert recompute(path) == [], "a stored hash does not follow its rule after the erasure"
    assert knowledge.verify_store()["problems"] == []
    # every hash cell that changed has a record with the hash stored before and the one after
    records = _rows(path, "SELECT * FROM erasures")
    assert records and all(r["state"] == "applied" and r["expected"] is None for r in records)
    hashed = {(r["target_table"], r["target_uid"], r["target_column"]): r for r in records if r["after"]}
    after_passages = {r["uid"]: r for r in _rows(path, "SELECT uid, text_sha256, context_sha256 FROM passages")}
    for uid, old in before.items():
        for column in ("text_sha256", "context_sha256"):
            if after_passages[uid][column] != old[column]:
                record = hashed[("passages", uid, column)]
                assert (record["before"], record["after"]) == (old[column], after_passages[uid][column])
    for row in _rows(path, "SELECT uid, sha256 FROM article_versions"):
        if row["sha256"] != versions[row["uid"]]["sha256"]:
            assert hashed[("article_versions", row["uid"], "sha256")]["before"] == versions[row["uid"]]["sha256"]
    # no record of a cell without a stored hash keeps any value
    assert all(r["before"] is None and r["after"] is None for r in records
               if r["target_column"] not in ("sha256", "text_sha256", "context_sha256"))


def test_l6_a_title_alone_keeps_the_version_hash_and_lapses_the_approval(made):
    articles = made["articles"]
    before = articles.version("titel")
    assert [a["purpose"] for a in before["approvals"]] == ["Weitergabe"]
    assert delete_original(made["ctx"], AUTH, made["original"].retrieval_id, actor=ACTOR).complete
    after = articles.version("titel")
    assert after["sha256"] == before["sha256"] and MARKER not in after["title"] and DELETED in after["title"]
    assert after["approvals"] == [] and [a["purpose"] for a in after["lapsed_approvals"]] == ["Weitergabe"]
    [cause] = after["lapsed_approvals"][0]["erased_by"]
    assert _rows(made["knowledge"].path, "SELECT mode FROM blocks WHERE uid = ?", (cause,)) == [{"mode": "deleted"}]
    assert not articles.approval("titel")["approvals"]


def test_l6_an_erased_passage_changes_its_text_hash_and_its_neighbours_contexts_only(made):
    articles, path = made["articles"], made["knowledge"].path
    passages = {p["position"]: p for p in articles._raw_passages(articles._raw_version("bericht"))}
    hit = next(p for p in passages.values() if MARKER in p["text"] and p["kind"] == "paragraph")
    far = next(p for p in passages.values() if p["text"].startswith("Vierter Absatz"))
    assert delete_original(made["ctx"], AUTH, made["original"].retrieval_id, actor=ACTOR).complete
    now = {p["position"]: p for p in articles._raw_passages(articles._raw_version("bericht"))}
    assert now[hit["position"]]["text_sha256"] != hit["text_sha256"]
    for position in hit["neighbours"]:
        assert now[position]["context_sha256"] != passages[position]["context_sha256"]
        assert now[position]["text_sha256"] == passages[position]["text_sha256"]
    # the title heading of the version holds no wording here: a passage of another section stays as it was
    assert (now[far["position"]]["text_sha256"], now[far["position"]]["context_sha256"]) == \
        (far["text_sha256"], far["context_sha256"])
    # the table head was erased: its row's context changes with it (the head is part of the row's context)
    row = next(p for p in now.values() if p["kind"] == "table_row")
    assert DELETED in row["table_head"] and row["context_sha256"] != passages[row["position"]]["context_sha256"]
    assert recompute(path) == []


def test_l6_an_erased_collection_title_gives_a_new_hash_and_lapses_nothing_silently(made):
    collections, path = made["collections"], made["knowledge"].path
    before = collections.version("band")
    assert delete_original(made["ctx"], AUTH, made["original"].retrieval_id, actor=ACTOR).complete
    after = collections.version("band")
    assert DELETED in after["title"] and after["sha256"] != before["sha256"]
    assert MARKER not in json.dumps(after["parts"], ensure_ascii=False)
    assert after["sha256"] == ref_collection("dossier", after["title"], after["parts"])
    assert recompute(path) == []


# -- L7 and L28: what ``knowledge verify`` finds ------------------------------------------------------------

def test_l28_verify_finds_a_missing_or_changed_trigger_and_an_open_record(made):
    knowledge = made["knowledge"]
    assert delete_original(made["ctx"], AUTH, made["original"].retrieval_id, actor=ACTOR).complete
    assert knowledge.verify_store()["problems"] == []
    with sqlite3.connect(knowledge.path) as db:
        db.execute("DROP TRIGGER passages_fixed")
        db.execute("DROP TRIGGER exports_kept")
        db.execute("CREATE TRIGGER exports_kept BEFORE DELETE ON exports BEGIN SELECT 1; END")
    problems = knowledge.verify_store()["problems"]
    assert "trigger passages_fixed is missing" in problems and "trigger exports_kept is changed" in problems
    with sqlite3.connect(knowledge.path) as db:
        erasure.install(db)      # the repeatable migration step makes both again as they must be
    assert knowledge.verify_store()["problems"] == []
    with sqlite3.connect(knowledge.path) as db:
        db.execute("PRAGMA foreign_keys=OFF")              # with the operator's rights: an open record stays
        uid = db.execute("SELECT uid FROM article_versions LIMIT 1").fetchone()[0]
        cause = db.execute("SELECT uid FROM blocks WHERE mode = 'deleted' LIMIT 1").fetchone()[0]
        db.create_function("oi_erasure_value", 6, lambda *a: 1)          # functions of one's own
        db.create_function("oi_erasure_order", 6, lambda *a: 1)
        db.create_function("oi_erasure_file", 3, lambda *a: 1)
        db.execute("INSERT INTO erasures (uid, cause, target_table, target_uid, target_column, before, after, "
                   "expected, state, at, guard) VALUES ('x', ?, 'article_versions', ?, 'tools', NULL, NULL, 'frei', "
                   "'open', 'jetzt', 0)", (cause, uid))
    assert knowledge.verify_store()["problems"] == [f"open erasure record for article_versions {uid} tools"]


def test_l28_verify_finds_a_hash_that_does_not_follow_its_rule(made):
    knowledge = made["knowledge"]
    assert delete_original(made["ctx"], AUTH, made["original"].retrieval_id, actor=ACTOR).complete
    with sqlite3.connect(knowledge.path) as db:          # with the operator's rights, past the trigger
        db.execute("DROP TRIGGER article_versions_fixed")
        uid = db.execute("SELECT target_uid FROM erasures WHERE target_table = 'article_versions' AND "
                         "target_column = 'sha256'").fetchone()[0]
        db.execute("UPDATE article_versions SET sha256 = ? WHERE uid = ?", ("0" * 64, uid))
        erasure.install(db)
    problems = knowledge.verify_store()["problems"]
    assert f"article_versions {uid}: sha256 is not the hash its last erasure recorded" in problems
    assert f"article_versions {uid}: sha256 does not follow the table's hash rule" in problems


def test_l28_every_protected_and_guarded_table_has_its_triggers_and_every_connection_foreign_keys(made):
    knowledge = made["knowledge"]
    with knowledge._db() as db:
        names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'")}
        assert db.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    for table in erasure.PROTECTED:
        assert {f"{table}_fixed", f"{table}_erased", f"{table}_never_replaced"} <= names, table
        assert f"{table}_kept" in names, table
    for table in erasure.GUARDED:
        assert {f"{table}_fixed", f"{table}_erased", f"{table}_never_replaced", f"{table}_kept"} <= names, table
    assert {"erasures_admitted", "erasures_never_replaced", "erasures_kept", "erasures_fixed",
            "erasure_guard_empty"} <= names


# -- the migration 13 → 14 ---------------------------------------------------------------------------------------

def _as_version_13(path) -> None:
    """The database as schema 13 left it: no erasure records, the collection tables' own triggers, version 13."""
    from open_intelligence.knowledge.store import COLLECTION_SCHEMA
    from open_intelligence.data import sqlite_schema
    with sqlite3.connect(path) as db:
        for name in erasure.triggers(db):
            db.execute(f"DROP TRIGGER IF EXISTS {name}")
        db.execute("DROP TABLE erasures")
        db.execute("DROP TABLE erasure_guard")
        for statement in sqlite_schema.statements(COLLECTION_SCHEMA):
            if statement.startswith("CREATE TRIGGER"):
                db.execute(statement)
        db.execute("PRAGMA user_version = 13")


def test_the_migration_to_14_keeps_every_row_can_run_again_and_an_interruption_changes_nothing(made, monkeypatch):
    from open_intelligence.knowledge.store import SCHEMA_VERSION
    knowledge = made["knowledge"]
    _as_version_13(knowledge.path)
    before = knowledge.path.read_bytes()
    real = erasure.install

    def stopped(db):
        real(db)
        raise OSError("the process stops in the middle of the step")
    monkeypatch.setattr(erasure, "install", stopped)
    with pytest.raises(OSError):
        KnowledgeStore(made["ctx"], AUTH).migrate()
    monkeypatch.setattr(erasure, "install", real)
    assert knowledge.path.read_bytes() == before, "an interrupted migration changed the database"
    for _ in range(2):
        report = KnowledgeStore(made["ctx"], AUTH).migrate()
        assert (report["from"] in (13, SCHEMA_VERSION), report["to"], report["problems"]) == (True, SCHEMA_VERSION, [])
    assert KnowledgeStore(made["ctx"], AUTH).verify_store()["problems"] == []
    assert delete_original(made["ctx"], AUTH, made["original"].retrieval_id, actor=ACTOR).complete
    assert MARKER.encode() not in knowledge.path.read_bytes() and recompute(knowledge.path) == []


def test_knowledge_verify_on_the_command_line(made, capsys):
    from open_intelligence.knowledge import cli as knowledge_cli
    root, workspace = str(made["ctx"].root), "alpha"
    assert delete_original(made["ctx"], AUTH, made["original"].retrieval_id, actor=ACTOR).complete
    assert knowledge_cli.main(["verify", "--actor", ACTOR, "--store", root, "--workspace", workspace]) == 0
    assert "keine Probleme" in capsys.readouterr().out
    with sqlite3.connect(made["knowledge"].path) as db:
        db.execute("DROP TRIGGER passages_fixed")
    assert knowledge_cli.main(["verify", "--actor", ACTOR, "--store", root, "--workspace", workspace]) != 0
    assert "trigger passages_fixed is missing" in capsys.readouterr().out
