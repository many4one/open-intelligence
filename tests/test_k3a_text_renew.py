"""K3a (#198), sub-package „Reparatur und Erneuerung“, D1: ``knowledge text check`` and ``knowledge text renew``.

- **check** gains today's text of every text version that counts now (``KnowledgeStore._chosen``: the one made
  last of the original, the field and today's form) and says whether it is the stored one. It only reads: no
  text version, no row of ``text_failures``, no file, no write transaction; and it never shows text.
- **renew** makes today's text version by explicit order: first what is stored and what would be made (counts
  only), then, confirmed, the new row. The older rows, their files and every piece of evidence stay as they
  are; identical text shares the content-addressed file; what was looked at is checked again under the locks.
"""

import json
import os
from types import SimpleNamespace

import pytest

from fixed_rules import FixedRules
from open_intelligence import cli_common
from open_intelligence.acquisition.common import LOCAL_FILE, RESEARCH_PURPOSE, private_file_restrictions
from open_intelligence.cli_common import context
from open_intelligence.core.foundation import Operation, SourceRestrictions, digest
from open_intelligence.data.original_store import OriginalRecord
from open_intelligence.data.scope import ScopeContext, WorkspaceRegistry
from open_intelligence.documents import source_text
from open_intelligence.knowledge import cli as knowledge_cli, texts
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore, table_digests
from test_k3a_schema16 import PLAIN, evidence_row, older_quote, put_html, row_of
from test_k3a_text_reuse import (DAMAGES, Extractions, Writes, a_claim, damage, ids_of, knowledge_of, later_version,
                                 rows_of, state_of, text_files)
from test_knowledge import AUTHORITY, QUOTE, STATEMENT, put
from test_redaktion_library import EVERYTHING

LATER_TOOL = "open-intelligence 99.0 (later)"
SECOND = "Zweites Papier des Verbands: Die Verwaltungskosten sollen jedes Jahr veröffentlicht werden."
LOST_QUOTE = "die Positivliste um Aktienfonds zu erweitern"       # not in the text of the later tool
FIELD = "Erster Teil der Akte: Der Verband fordert einen Kostendeckel für alle Depots im Land."
ANNEX = "Anhang der Akte: Die Verwaltungskosten sollen jedes Jahr vollständig veröffentlicht werden."


@pytest.fixture
def root(tmp_path):
    root = tmp_path / "store"
    for name in ("fall", "anderer"):
        WorkspaceRegistry(root).create(name, actor="jutta", purpose="test", protection="standard")
    return root


# -- helpers ---------------------------------------------------------------------------------------------------

def later_tool(monkeypatch, change=lambda text: text.replace("Positivliste", "Liste")) -> None:
    """Today's tool is a later one: it names another version of itself and gives another text of the same form."""
    real = source_text.text_of

    def text_of(retrieval, content, pointer=None):
        text, representation = real(retrieval, content, pointer)
        return change(text), representation
    monkeypatch.setattr(source_text, "text_of", text_of)
    monkeypatch.setattr(texts, "software_version", lambda: LATER_TOOL)


def todays(text: str = STATEMENT) -> str:
    return text.replace("Positivliste", "Liste")


def stored_version(root, text: str = STATEMENT, name: str = "stellungnahme.txt") -> SimpleNamespace:
    original = put(root, text, name)
    knowledge = knowledge_of(root)
    version = knowledge.prepare_text(original.sha256, actor="jutta")
    return SimpleNamespace(knowledge=knowledge, original=original, sha=original.sha256, version=version,
                           id=version["id"], path=knowledge._text_path(version["sha256"]))


def json_original(root):
    content = json.dumps({"text": FIELD, "anhang": ANNEX}, ensure_ascii=False).encode("utf-8")
    record = OriginalRecord(content, LOCAL_FILE, "document", "akte.json", "https://example.test/akte.json",
                            "https://example.test/akte.json", "2026-12-06T10:00:00+00:00", "application/json", 200,
                            {})
    return context(root, "fall").originals().put(record, restrictions=private_file_restrictions(),
                                                 authority=EVERYTHING).retrieval


def check(knowledge, sha256: str | None = None) -> list[dict]:
    order = getattr(knowledge, "check_texts", None)
    assert order is not None, "the knowledge store cannot compare its text versions with today's extraction"
    return order(sha256)


def renew(knowledge, sha256: str, **more) -> dict:
    order = getattr(knowledge, "renew_text", None)
    assert order is not None, "the knowledge store has no explicit order that makes today's text version"
    return order(sha256, actor="jutta", **more)


def failures(knowledge) -> list[dict]:
    with knowledge._db() as db:
        return [dict(row) for row in db.execute("SELECT * FROM text_failures ORDER BY id")]


def kept(knowledge) -> tuple:
    return table_digests(knowledge.path), text_files(knowledge), failures(knowledge)


def evidence_rows(knowledge) -> list[dict]:
    with knowledge._db() as db:
        return [dict(row) for row in db.execute("SELECT * FROM evidence ORDER BY id")]


def run(root, *arguments) -> int:
    return knowledge_cli.main([*arguments, "--workspace", "fall", "--actor", "jutta", "--store", str(root)])


def one(found: list[dict]) -> dict:
    assert len(found) == 1, found
    return found[0]


# -- check: read only ------------------------------------------------------------------------------------------

def test_check_says_identical_and_writes_nothing(root, monkeypatch):
    made = stored_version(root)
    before = kept(made.knowledge)
    seen = Extractions(monkeypatch)
    writes = Writes(monkeypatch, seen)
    found = one(check(made.knowledge, made.sha))
    assert (found["state"], found["text_version"], found["original"]) == ("identical", made.id, made.sha)
    assert found["file"] == "ok"
    assert len(seen.extract) == 1 and writes.begun == [] and kept(made.knowledge) == before


def test_check_says_how_a_text_differs_without_showing_or_storing_it(root, monkeypatch):
    made = stored_version(root)
    before = kept(made.knowledge)
    later_tool(monkeypatch)
    seen = Extractions(monkeypatch)
    writes = Writes(monkeypatch, seen)
    found = one(check(made.knowledge, made.sha))
    assert found["state"] == "differs"
    assert (found["chars"], found["chars_now"]) == (len(STATEMENT), len(todays()))
    assert (found["tool_version"], found["tool_version_now"]) == (made.version["tool_version"], LATER_TOOL)
    assert "Liste um" not in json.dumps(found, ensure_ascii=False) and "text" not in found
    assert writes.begun == [] and kept(made.knowledge) == before
    assert ids_of(made.knowledge, made.sha) == [made.id]


@pytest.mark.parametrize("error, code", [
    (source_text.ExtractionFailed("pdftotext passed its time limit", "time_limit", 300), "time_limit"),
    (OSError(5, "Input/output error: /geheim/pfad"), "other")], ids=["a known reason", "an error of the system"])
def test_check_names_the_reason_code_of_a_text_that_cannot_be_gained_and_keeps_no_failure(root, monkeypatch, error,
                                                                                         code):
    made = stored_version(root)
    before = kept(made.knowledge)

    def fails(*args, **kwargs):
        raise error
    monkeypatch.setattr(texts, "extract", fails)
    found = one(check(made.knowledge, made.sha))
    assert (found["state"], found["reason"]) == ("not_gained", code)
    assert "/geheim/pfad" not in json.dumps(found) and "time limit" not in json.dumps(found)
    assert kept(made.knowledge) == before and failures(made.knowledge) == []


@pytest.mark.parametrize("delete", [False, True], ids=["blocked", "deleted"])
def test_check_does_not_gain_the_text_of_a_blocked_text_version(root, monkeypatch, delete):
    made = stored_version(root)
    made.knowledge.block("text_version", made.id, reason="privacy", actor="jutta", delete=delete)
    before = kept(made.knowledge)
    seen = Extractions(monkeypatch)
    found = one(check(made.knowledge, made.sha))
    assert (found["state"], found["reason"], found["text_version"]) == ("not_checked", "blocked", made.id)
    assert found["file"] is None                         # the file of a blocked text version is not read
    assert seen.extract == [] and kept(made.knowledge) == before


@pytest.mark.parametrize("gone", ["its permission was withdrawn", "it was deleted"])
def test_check_does_not_gain_the_text_of_an_original_that_may_not_be_read(root, monkeypatch, gone):
    rules = FixedRules()
    original = put(root, STATEMENT, "stellungnahme.txt")
    knowledge = KnowledgeStore(ScopeContext.workspace(root, "fall", rules=rules), EVERYTHING)
    version = knowledge.prepare_text(original.sha256, actor="jutta")
    if gone == "its permission was withdrawn":
        rules.table[LOCAL_FILE] = SourceRestrictions(RESEARCH_PURPOSE, frozenset({Operation.READ}))  # not PERSIST
    else:
        context(root, "fall").originals().delete(original.retrieval_id, authority=AUTHORITY)
    before = table_digests(knowledge.path)
    seen = Extractions(monkeypatch)
    writes = Writes(monkeypatch, seen)
    found = one(check(knowledge, original.sha256))
    assert (found["state"], found["reason"], found["text_version"]) == ("not_checked", "not_permitted",
                                                                        version["id"])
    assert seen.extract == [] and writes.begun == [] and table_digests(knowledge.path) == before


@pytest.mark.parametrize("how", DAMAGES)
def test_check_reports_a_damaged_file_and_leaves_it(root, tmp_path, how):
    made = stored_version(root)
    damage(made.path, how, tmp_path)
    file, before = state_of(made.path), table_digests(made.knowledge.path)
    found = one(check(made.knowledge, made.sha))
    assert found["state"] == "identical"                 # today's text against the SHA-256 the row names
    assert found["file"] == {"missing": "missing", "a link": "link", "another SHA-256": "mismatch"}[how]
    assert state_of(made.path) == file and table_digests(made.knowledge.path) == before


def test_check_looks_at_the_text_version_that_counts_of_every_field_and_at_no_other(root, monkeypatch):
    """Of several text versions of one key the one made last; of an HTML original today's form, not the older
    page source; of a JSON original every field that has a text version."""
    plain = stored_version(root)
    last = later_version(plain.knowledge, plain.version, STATEMENT + " Nachtrag.")
    page = older_quote(root, put_html(root, PLAIN.encode()))                    # only the older form is stored
    record = json_original(root)
    knowledge = plain.knowledge
    annex = knowledge.prepare_text(record.sha256, actor="jutta", pointer="/anhang")
    default = knowledge.prepare_text(record.sha256, actor="jutta")
    before = kept(knowledge)
    everything = check(knowledge)
    by_key = {(f["original"], f["pointer"]): f for f in everything}
    assert len(everything) == len(by_key) == 4
    assert by_key[plain.sha, ""]["text_version"] == last["id"] and by_key[plain.sha, ""]["state"] == "differs"
    assert (by_key[page.page.sha256, ""]["state"], by_key[page.page.sha256, ""]["text_version"]) == ("no_current", None)
    assert (by_key[record.sha256, ""]["text_version"], by_key[record.sha256, ""]["state"]) \
        == (default["id"], "identical")
    assert (by_key[record.sha256, "/anhang"]["text_version"], by_key[record.sha256, "/anhang"]["state"]) \
        == (annex["id"], "identical")
    assert [f["text_version"] for f in check(knowledge, record.sha256[:16])] == [default["id"], annex["id"]]
    assert kept(knowledge) == before
    with pytest.raises(KnowledgeError, match="no text version"):
        check(knowledge, "f" * 64)


def test_check_in_a_scope_without_a_knowledge_database_makes_none(root):
    knowledge = knowledge_of(root, "anderer")
    assert check(knowledge) == [] and not knowledge.path.exists()


def test_the_check_command_shows_states_and_never_text(root, capsys, monkeypatch):
    made = stored_version(root)
    other = stored_version(root, SECOND, "zweites.txt")
    other.path.unlink()
    assert run(root, "text", "check", made.sha) == cli_common.OK
    assert f"T{made.id}" in capsys.readouterr().out
    assert run(root, "text", "check", "--all") == cli_common.PARTIAL            # a file is missing
    shown = capsys.readouterr().out
    assert f"knowledge text repair {other.id}" in shown and f"T{made.id}" in shown
    later_tool(monkeypatch)
    before = kept(made.knowledge)
    assert run(root, "text", "check", "--all") == cli_common.PARTIAL
    shown = capsys.readouterr()
    assert "weicht ab" in shown.out and LATER_TOOL in shown.out and f"knowledge text renew {made.sha}" in shown.out
    for content in (STATEMENT[:20], SECOND[:20], "Liste um", str(root)):
        assert content not in shown.out + shown.err
    assert run(root, "text", "check", "--all", "--json") == cli_common.PARTIAL
    assert {f["state"] for f in json.loads(capsys.readouterr().out)} == {"differs", "identical"}
    assert kept(made.knowledge) == before
    assert run(root, "text", "check") == cli_common.USAGE                       # an original or --all
    assert run(root, "text", "check", made.sha, "--all") == cli_common.USAGE


# -- renew: first what would be made, then, confirmed, the new text version -----------------------------------

def quoted(made) -> SimpleNamespace:
    """Three quotes on the stored text version: one that stands in the later tool's text too, one that does not,
    and one whose evidence is blocked (not active)."""
    knowledge = made.knowledge
    claim = a_claim(knowledge)
    kept_quote = knowledge.add_quote(claim, sha256=made.sha, quote=QUOTE, actor="jutta")
    lost = knowledge.add_quote(claim, sha256=made.sha, quote=LOST_QUOTE, actor="jutta")
    blocked = knowledge.add_quote(claim, sha256=made.sha, quote="Der Verband fordert", actor="jutta")
    assert [q["status"] for q in (kept_quote, lost, blocked)] == ["verified"] * 3
    knowledge.block("evidence", blocked["evidence"], reason="other", actor="jutta")
    return SimpleNamespace(claim=claim, kept=kept_quote["evidence"], lost=lost["evidence"])


def test_renew_without_confirmation_shows_counts_and_writes_nothing(root, monkeypatch):
    made = stored_version(root)
    quoted(made)
    later_tool(monkeypatch)
    before = kept(made.knowledge)
    seen = Extractions(monkeypatch)
    writes = Writes(monkeypatch, seen)
    preview = renew(made.knowledge, made.sha)
    assert preview["state"] == "preview" and preview["current"] == made.id
    assert preview["then"] == {"text_version": made.id, "representation": source_text.PAGE_SOURCE, "tool": "utf-8",
                               "tool_version": made.version["tool_version"], "chars": len(STATEMENT)}
    assert preview["now"] == {"representation": source_text.PAGE_SOURCE, "tool": "utf-8", "tool_version": LATER_TOOL,
                              "chars": len(todays()), "sha256": digest(todays().encode("utf-8"))}
    assert preview["quotes"] == {"active": 2, "verbatim_in_new": 1}
    told = json.dumps(preview, ensure_ascii=False)
    for wording in (QUOTE, LOST_QUOTE, "Liste um", STATEMENT[:20]):
        assert wording not in told
    assert writes.begun == [] and kept(made.knowledge) == before and ids_of(made.knowledge, made.sha) == [made.id]


def test_renew_confirmed_makes_todays_text_version_and_leaves_every_older_row_and_quote(root, monkeypatch):
    made = stored_version(root)
    quotes = quoted(made)
    knowledge = made.knowledge
    later_tool(monkeypatch)
    old_row, evidence, old_file = row_of(knowledge, made.id), evidence_rows(knowledge), made.path.read_bytes()
    result = renew(knowledge, made.sha, confirmed=True)
    assert result["state"] == "renewed" and result["quotes"] == {"active": 2, "verbatim_in_new": 1}
    new = row_of(knowledge, result["text_version"])
    assert ids_of(knowledge, made.sha) == [made.id, new["id"]] and new["id"] > made.id
    assert (new["representation"], new["tool"], new["tool_version"], new["chars"], new["created_by"]) \
        == (old_row["representation"], "utf-8", LATER_TOOL, len(todays()), "jutta")
    assert new["sha256"] == digest(todays().encode("utf-8"))
    assert knowledge._text_path(new["sha256"]).read_bytes() == todays().encode("utf-8")
    # the older text version: its row, its file and its tool as they were
    assert row_of(knowledge, made.id) == old_row and made.path.read_bytes() == old_file
    # every piece of evidence still rests on its own text version, and verifies there
    assert evidence_rows(knowledge) == evidence
    assert {e["text_version"] for e in evidence if e["kind"] == "quote"} == {made.id}
    checked = {v["evidence"]: v["result"] for v in knowledge.verify(quotes.claim, actor="jutta")}
    assert checked[quotes.kept] == "ok" and checked[quotes.lost] == "ok"
    # which one counts now: the one made last of the original, the field and today's form
    assert knowledge.prepare_text(made.sha, actor="jutta")["id"] == new["id"]
    added = knowledge.add_quote(a_claim(knowledge, "Noch eine."), sha256=made.sha, quote="die Liste um Aktienfonds",
                                actor="jutta")
    assert (added["status"], added["text_version"]) == ("verified", new["id"])
    assert knowledge.verify_store()["problems"] == []
    assert renew(knowledge, made.sha, confirmed=True)["state"] == "nothing_to_do"


def test_renew_of_an_identical_text_has_nothing_to_do_and_writes_nothing(root, monkeypatch):
    made = stored_version(root)
    before = kept(made.knowledge)
    seen = Extractions(monkeypatch)
    writes = Writes(monkeypatch, seen)
    for confirmed in (False, True):
        result = renew(made.knowledge, made.sha, confirmed=confirmed)
        assert result["state"] == "nothing_to_do" and result["current"] == made.id
    assert writes.begun == [] and kept(made.knowledge) == before and ids_of(made.knowledge, made.sha) == [made.id]


def test_renew_shares_the_file_when_another_text_version_names_the_same_text(root, monkeypatch):
    """An HTML original: the older page source (text P), the text version of today's form an earlier tool made
    (another text), and today's tool gives P again. The new row names the file the page source names; no file
    is made and none is written."""
    made = older_quote(root, put_html(root, PLAIN.encode()))
    knowledge, sha = made.knowledge, made.page.sha256
    with pytest.MonkeyPatch.context() as earlier:
        later_tool(earlier, lambda text: text + " Zusatz des früheren Werkzeugs.")
        current = knowledge.prepare_text(sha, actor="jutta")
    assert current["representation"] == source_text.HTML_TEXT
    assert current["sha256"] != row_of(knowledge, made.old)["sha256"]
    shared = knowledge._text_path(row_of(knowledge, made.old)["sha256"])
    files, inode = sorted(os.listdir(knowledge.texts)), os.stat(shared).st_ino
    result = renew(knowledge, sha, confirmed=True)
    new = row_of(knowledge, result["text_version"])
    assert result["state"] == "renewed" and new["sha256"] == row_of(knowledge, made.old)["sha256"]
    assert new["representation"] == source_text.HTML_TEXT and new["id"] > current["id"]
    assert sorted(os.listdir(knowledge.texts)) == files and os.stat(shared).st_ino == inode
    assert evidence_row(knowledge, made.evidence)["text_version"] == made.old
    assert knowledge.prepare_text(sha, actor="jutta")["id"] == new["id"]


def test_renew_makes_no_second_row_for_the_text_of_an_earlier_text_version_of_the_same_key(root):
    """Two text versions of one key; today's tool gives the text of the earlier one. A row of that text and key
    exists and is never replaced, and the one made last keeps counting: nothing is written, and that is said."""
    made = stored_version(root)
    last = later_version(made.knowledge, made.version, STATEMENT + " Nachtrag.")
    before = kept(made.knowledge)
    result = renew(made.knowledge, made.sha, confirmed=True)
    assert (result["state"], result["current"], result["earlier"]) == ("earlier", last["id"], made.id)
    assert kept(made.knowledge) == before


def test_renew_refuses_when_the_text_versions_changed_since_the_preview(root, monkeypatch):
    made = stored_version(root)
    later_tool(monkeypatch)
    real = texts.extract

    def extract_and_another_appears(*args, **kwargs):
        found = real(*args, **kwargs)
        later_version(knowledge_of(root), made.version, STATEMENT + " Von einem anderen Lauf.")
        return found
    monkeypatch.setattr(texts, "extract", extract_and_another_appears)
    with pytest.raises(KnowledgeError, match="changed since"):
        renew(made.knowledge, made.sha, confirmed=True)
    rows = rows_of(made.knowledge, made.sha)
    assert len(rows) == 2 and digest(todays().encode("utf-8")) not in {r["sha256"] for r in rows}
    assert digest(todays().encode("utf-8")) + ".txt" not in os.listdir(made.knowledge.texts)


MEANWHILE = {
    "a text version of the original is blocked": lambda root, made: knowledge_of(root).block(
        "text_version", made.id, reason="privacy", actor="jutta"),
    "a text version of the original is deleted": lambda root, made: knowledge_of(root).block(
        "text_version", made.id, reason="privacy", actor="jutta", delete=True),
    "the original is deleted": lambda root, made: context(root, "fall").originals().delete(
        made.original.retrieval_id, authority=AUTHORITY),
}


@pytest.mark.parametrize("what", MEANWHILE)
def test_renew_decides_again_under_the_locks_before_it_writes(root, monkeypatch, what):
    made = stored_version(root)
    later_tool(monkeypatch)
    real = texts.extract

    def extract_and_change(*args, **kwargs):
        found = real(*args, **kwargs)
        MEANWHILE[what](root, made)
        return found
    monkeypatch.setattr(texts, "extract", extract_and_change)
    with pytest.raises(KnowledgeError):
        renew(made.knowledge, made.sha, confirmed=True)
    assert ids_of(made.knowledge, made.sha) == [made.id]
    assert digest(todays().encode("utf-8")) + ".txt" not in os.listdir(made.knowledge.texts)


@pytest.mark.parametrize("delete", [False, True], ids=["blocked", "deleted"])
def test_renew_makes_nothing_beside_a_blocked_or_deleted_text_version(root, monkeypatch, delete):
    made = stored_version(root)
    made.knowledge.block("text_version", made.id, reason="privacy", actor="jutta", delete=delete)
    later_tool(monkeypatch)
    before = kept(made.knowledge)
    seen = Extractions(monkeypatch)
    with pytest.raises(KnowledgeError, match="blocked"):
        renew(made.knowledge, made.sha, confirmed=True)
    assert seen.extract == [] and kept(made.knowledge) == before


def test_renew_of_a_text_that_cannot_be_gained_writes_nothing_and_keeps_no_failure(root, monkeypatch):
    made = stored_version(root)
    before = kept(made.knowledge)

    def fails(*args, **kwargs):
        raise source_text.ExtractionFailed("pdftotext passed its time limit", "time_limit", 300)
    monkeypatch.setattr(texts, "extract", fails)
    with pytest.raises(KnowledgeError, match="time_limit"):
        renew(made.knowledge, made.sha, confirmed=True)
    assert kept(made.knowledge) == before and failures(made.knowledge) == []


def test_renew_needs_a_text_version_of_todays_form_and_names_the_way_to_make_the_first(root):
    """Without a stored text version of today's form there is nothing to renew: making the first one is
    ``knowledge text prepare`` (which also keeps why none could be made)."""
    original = put(root, STATEMENT, "stellungnahme.txt")
    knowledge = knowledge_of(root)
    with pytest.raises(KnowledgeError, match="knowledge text prepare"):
        renew(knowledge, original.sha256, confirmed=True)
    assert ids_of(knowledge, original.sha256) == []


def test_renew_of_an_identical_text_with_a_damaged_file_names_the_repair(root):
    made = stored_version(root)
    made.path.unlink()
    result = renew(made.knowledge, made.sha, confirmed=True)
    assert (result["state"], result["file"]) == ("nothing_to_do", "missing")
    assert not made.path.exists() and ids_of(made.knowledge, made.sha) == [made.id]


def test_the_renew_command_writes_only_with_yes_and_never_shows_text(root, capsys, monkeypatch):
    made = stored_version(root)
    quoted(made)
    later_tool(monkeypatch)
    before = kept(made.knowledge)
    assert run(root, "text", "renew", made.sha) == cli_common.OK
    shown = capsys.readouterr()
    assert "--yes" in shown.out and "Nichts geschrieben" in shown.out and f"T{made.id}" in shown.out
    assert LATER_TOOL in shown.out and "2" in shown.out
    assert kept(made.knowledge) == before, "the preview wrote something"
    assert run(root, "text", "renew", made.sha, "--yes") == cli_common.OK
    shown_after = capsys.readouterr()
    new = ids_of(made.knowledge, made.sha)[-1]
    assert new != made.id and f"T{new}" in shown_after.out
    for content in (STATEMENT[:20], QUOTE, LOST_QUOTE, "Liste um", str(root)):
        assert content not in shown.out + shown.err + shown_after.out + shown_after.err
    assert run(root, "text", "renew", made.sha, "--yes") == cli_common.OK
    assert "nichts zu tun" in capsys.readouterr().out and ids_of(made.knowledge, made.sha) == [made.id, new]


def test_the_renew_command_takes_the_field_of_a_json_original(root, capsys, monkeypatch):
    record = json_original(root)
    knowledge = knowledge_of(root)
    annex = knowledge.prepare_text(record.sha256, actor="jutta", pointer="/anhang")
    default = knowledge.prepare_text(record.sha256, actor="jutta")
    later_tool(monkeypatch, lambda text: text.replace("Anhang", "Anlage"))
    assert run(root, "text", "renew", record.sha256, "--pointer", "/anhang", "--yes") == cli_common.OK
    rows = rows_of(knowledge, record.sha256)
    assert [(r["id"], r["pointer"]) for r in rows[:2]] == [(annex["id"], "/anhang"), (default["id"], "")]
    assert len(rows) == 3 and rows[2]["pointer"] == "/anhang" and rows[2]["representation"] == "JSON field /anhang"
    assert ANNEX[:12] not in capsys.readouterr().out
