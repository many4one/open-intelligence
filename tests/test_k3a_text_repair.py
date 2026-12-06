"""K3a (#198), sub-package „Reparatur und Erneuerung“, B1: the file of a stored text version is written again
only by the explicit order ``knowledge text repair``.

- **No silent repair.** Gaining a text whose content-addressed file a stored text version names already, with
  that file missing or damaged, no longer writes the file (``KnowledgeStore._write_text``). A text no row names
  gets its file as before.
- **The order.** ``KnowledgeStore.repair_text`` gains the text from the stored original with today's tool and
  writes the file only if the text has exactly the SHA-256 the text version names. The row of the text version
  and every other row stay as they are. Otherwise nothing is written: „Nicht exakt wiederherstellbar.“
- **The rule, not the tool.** In every test of a refusal the tool of today would give exactly the stored text,
  so only the protection rule keeps the text from coming back: a text version that is blocked, deleted, the
  twin of a blocked or deleted one, blocked by the public area, without its original, or in a store with an
  open deletion; each decided before the extraction and again under the locks before the write.
"""

from datetime import datetime
import json
import os
from types import SimpleNamespace

import pytest

from fixed_rules import FixedRules
from open_intelligence import cli_common
from open_intelligence.acquisition.common import LOCAL_FILE, RESEARCH_PURPOSE, private_file_restrictions
from open_intelligence.acquisition.deletion import delete_original
from open_intelligence.cli_common import context
from open_intelligence.core.foundation import Operation, SourceRestrictions, digest
from open_intelligence.data.original_store import OriginalRecord, StoreError
from open_intelligence.data.scope import ScopeContext, WorkspaceRegistry
from open_intelligence.documents import source_text
from open_intelligence.knowledge import cli as knowledge_cli, texts
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore, table_digests
from test_k3a_schema16 import PLAIN, both_forms, older_quote, put_html, row_of
from test_k3a_text_reuse import (DAMAGES, Extractions, Writes, changed_tool, damage, ids_of, knowledge_of,
                                 state_of, text_files)
from test_knowledge import AUTHORITY, STATEMENT, put
from test_redaktion_library import EVERYTHING

NOT_RESTORABLE = "Nicht exakt wiederherstellbar."
FIELD = "Der Verband fordert einen Kostendeckel von einem Prozent für alle Depots im Land."
REFUSED = (KnowledgeError, StoreError, source_text.OriginalError)


@pytest.fixture
def root(tmp_path):
    root = tmp_path / "store"
    for name in ("fall", "anderer"):
        WorkspaceRegistry(root).create(name, actor="jutta", purpose="test", protection="standard")
    return root


# -- helpers ---------------------------------------------------------------------------------------------------

def json_original(root, name: str, extra: dict | None = None):
    """A JSON original with the text ``FIELD``; two of them with different ``extra`` are two originals with the
    same text, so their text versions name one content-addressed file."""
    content = json.dumps({"text": FIELD, **(extra or {})}, ensure_ascii=False).encode("utf-8")
    record = OriginalRecord(content, LOCAL_FILE, "document", name, f"https://example.test/{name}",
                            f"https://example.test/{name}", "2026-12-06T10:00:00+00:00", "application/json", 200, {})
    return context(root, "fall").originals().put(record, restrictions=private_file_restrictions(),
                                                 authority=EVERYTHING).retrieval


def repair(knowledge, version: int) -> dict:
    order = getattr(knowledge, "repair_text", None)
    assert order is not None, "the knowledge store has no explicit repair of the file of a text version"
    return order(version, actor="jutta")


def failures(knowledge) -> list[dict]:
    with knowledge._db() as db:
        return [dict(row) for row in db.execute("SELECT * FROM text_failures ORDER BY id")]


def kept(knowledge) -> tuple:
    """Everything a refused or failed repair must leave as it is: every row of the database, every file of the
    folder of text versions (temporary ones too)."""
    return table_digests(knowledge.path), text_files(knowledge), failures(knowledge)


def stored_version(root, workspace: str | None = "fall") -> SimpleNamespace:
    """A plain-text original with its stored text version; ``path`` is the file of that version."""
    original = put(root, STATEMENT, "stellungnahme.txt", workspace)
    knowledge = knowledge_of(root)
    version = knowledge.prepare_text(original.sha256, actor="jutta")
    return SimpleNamespace(knowledge=knowledge, original=original, version=version, id=version["id"],
                           path=knowledge._text_path(version["sha256"]))


def refused_and_nothing_written(made, monkeypatch, match: str | None = None) -> None:
    """The repair of ``made`` is refused although today's tool gives exactly the stored text; no text is gained,
    and the database and the folder of text versions stay as they are."""
    before, file = kept(made.knowledge), state_of(made.path)
    seen = Extractions(monkeypatch)
    with pytest.raises(REFUSED, match=match) as refusal:
        repair(made.knowledge, made.id)
    assert NOT_RESTORABLE not in str(refusal.value), "a refusal by a protection rule is not a failed restoration"
    assert seen.extract == [], "the text was gained although the protection decision refuses the repair"
    assert kept(made.knowledge) == before and state_of(made.path) == file


def run(root, *arguments) -> int:
    return knowledge_cli.main([*arguments, "--workspace", "fall", "--actor", "jutta", "--store", str(root)])


# -- the silent repair is stopped ------------------------------------------------------------------------------

@pytest.mark.parametrize("how", DAMAGES)
def test_gaining_the_same_text_for_another_original_does_not_write_the_file_of_a_stored_text_version_again(
        root, tmp_path, how):
    """Two originals with the same text name one file. The file of the first one's text version is damaged; making
    the text version of the second one gained the same text and wrote the file again in silence."""
    first, second = json_original(root, "erste.json"), json_original(root, "zweite.json", {"nummer": 2})
    knowledge = knowledge_of(root)
    version = knowledge.prepare_text(first.sha256, actor="jutta")
    path = knowledge._text_path(version["sha256"])
    damage(path, how, tmp_path)
    before, rows, files = state_of(path), table_digests(knowledge.path), sorted(os.listdir(knowledge.texts))
    with pytest.raises(KnowledgeError, match=f"knowledge text repair {version['id']}"):
        knowledge.prepare_text(second.sha256, actor="jutta")
    assert state_of(path) == before, "the file of a stored text version was written again without the order"
    assert ids_of(knowledge, second.sha256) == [] and table_digests(knowledge.path) == rows
    assert sorted(os.listdir(knowledge.texts)) == files                  # no temporary file stays
    # after the explicit order the second text version is made and shares the file
    assert repair(knowledge, version["id"])["state"] == "repaired"
    other = knowledge.prepare_text(second.sha256, actor="jutta")
    assert other["sha256"] == version["sha256"] and sorted(os.listdir(knowledge.texts)) == [path.name]


def test_gaining_the_same_text_in_another_form_does_not_write_the_file_of_the_older_text_version_again(root):
    """One original, an older text version of another form with the same text (schema 16: one file for both)."""
    made = older_quote(root, put_html(root, PLAIN.encode()))
    knowledge = made.knowledge
    path = knowledge._text_path(row_of(knowledge, made.old)["sha256"])
    path.unlink()
    with pytest.raises(KnowledgeError, match=f"knowledge text repair {made.old}"):
        knowledge.prepare_text(made.page.sha256, actor="jutta")
    assert not path.exists() and ids_of(knowledge, made.page.sha256) == [made.old]


def test_a_text_no_text_version_names_gets_its_file_as_before(root):
    """Holds today and must keep holding: a new text version, a leftover file of a write that never committed
    (other bytes, no row), and an intact file that is not touched."""
    original = put(root, STATEMENT, "stellungnahme.txt")
    knowledge = knowledge_of(root)
    sha = digest(STATEMENT.encode("utf-8"))
    path = knowledge._text_path(sha)
    path.parent.mkdir(parents=True)
    path.write_bytes(b"Rest eines abgebrochenen Schreibens")          # no row names it
    version = knowledge.prepare_text(original.sha256, actor="jutta")
    assert version["sha256"] == sha and path.read_bytes() == STATEMENT.encode("utf-8")
    inode = os.stat(path).st_ino
    knowledge._write_text(STATEMENT, sha)                               # intact: nothing is written
    assert os.stat(path).st_ino == inode and knowledge.read_text(version["id"]) == STATEMENT


def test_a_file_only_deleted_text_versions_name_is_made_for_a_new_text_version_of_another_original(root):
    """Holds today and must keep holding: the file of a deleted text version was removed on purpose and is no
    damage. Another original with the same text gets its text version; the deleted one stays unreadable."""
    first, second = json_original(root, "erste.json"), json_original(root, "zweite.json", {"nummer": 2})
    knowledge = knowledge_of(root)
    gone = knowledge.prepare_text(first.sha256, actor="jutta")
    knowledge.block("text_version", gone["id"], reason="privacy", actor="jutta", delete=True)
    path = knowledge._text_path(gone["sha256"])
    assert not path.exists()
    made = knowledge.prepare_text(second.sha256, actor="jutta")
    assert made["sha256"] == gone["sha256"] and path.is_file()
    with pytest.raises(KnowledgeError, match="deleted"):
        knowledge.read_text(gone["id"])


# -- the order: written only if today's text is exactly the stored one ----------------------------------------

@pytest.mark.parametrize("how", DAMAGES)
def test_repair_writes_the_file_again_and_changes_no_row(root, tmp_path, how):
    made = stored_version(root)
    damage(made.path, how, tmp_path)
    rows, row = table_digests(made.knowledge.path), row_of(made.knowledge, made.id)
    assert made.knowledge.verify_store()["problems"] != []
    result = repair(made.knowledge, made.id)
    assert result["state"] == "repaired" and result["text_version"] == made.id
    assert result["by"] == "jutta" and datetime.fromisoformat(result["at"])
    assert made.path.is_file() and not made.path.is_symlink()
    assert digest(made.path.read_bytes()) == made.version["sha256"]
    assert oct(os.stat(made.path).st_mode & 0o777) == "0o600"
    assert row_of(made.knowledge, made.id) == row and table_digests(made.knowledge.path) == rows, \
        "the repair changed a row; id, uid, tool, tool version, time and diagnostics of a text version are fixed"
    assert sorted(os.listdir(made.knowledge.texts)) == [made.path.name]
    assert made.knowledge.verify_store()["problems"] == [] and made.knowledge.read_text(made.id) == STATEMENT
    if how == "a link":                                  # the link went, what it pointed at is not touched
        assert (tmp_path / "anderswo.txt").read_bytes() == STATEMENT.encode("utf-8")


def test_repair_of_an_intact_file_gains_nothing_and_writes_nothing(root, monkeypatch):
    made = stored_version(root)
    before, inode = kept(made.knowledge), os.stat(made.path).st_ino
    seen = Extractions(monkeypatch)
    writes = Writes(monkeypatch, seen)
    assert repair(made.knowledge, made.id)["state"] == "intact"
    assert seen.extract == [] and writes.begun == []
    assert kept(made.knowledge) == before and os.stat(made.path).st_ino == inode


@pytest.mark.parametrize("how", DAMAGES)
def test_a_text_that_differs_today_is_not_written(root, tmp_path, monkeypatch, how):
    """The tool has changed: its text of the original is another one. Nothing is written, and the state of the
    file stays what it was (also a file with other bytes is not replaced by today's text)."""
    made = stored_version(root)
    damage(made.path, how, tmp_path)
    before, file = kept(made.knowledge), state_of(made.path)
    changed_tool(monkeypatch)
    with pytest.raises(KnowledgeError) as failed:
        repair(made.knowledge, made.id)
    assert getattr(failed.value, "wording", None) == NOT_RESTORABLE
    assert "Neu gewonnen" not in str(failed.value) and STATEMENT[:20] not in str(failed.value)
    assert kept(made.knowledge) == before and state_of(made.path) == file
    assert digest(("Neu gewonnen: " + STATEMENT).encode("utf-8")) + ".txt" not in os.listdir(made.knowledge.texts)


@pytest.mark.parametrize("error", [source_text.ExtractionFailed("pdftotext passed its time limit", "time_limit", 300),
                                   OSError(5, "Input/output error: /geheim/pfad"), ValueError("unerwartet")],
                         ids=["a known reason", "an error of the system", "an error nobody foresaw"])
def test_a_text_that_cannot_be_gained_today_is_not_written_and_no_failure_is_kept(root, monkeypatch, error):
    """A failed repair is no failed text extraction of the document: a text version of the key is stored, so
    nothing is written to ``text_failures`` (its trigger would refuse the row anyway)."""
    made = stored_version(root)
    made.path.unlink()
    before = kept(made.knowledge)

    def fails(*args, **kwargs):
        raise error
    monkeypatch.setattr(texts, "extract", fails)
    with pytest.raises(KnowledgeError) as failed:
        repair(made.knowledge, made.id)
    assert getattr(failed.value, "wording", None) == NOT_RESTORABLE
    assert "/geheim/pfad" not in str(failed.value) and "unerwartet" not in str(failed.value)
    assert kept(made.knowledge) == before and failures(made.knowledge) == [] and not made.path.exists()


def test_repair_names_a_text_version_that_exists_and_a_store_that_is_only_read_repairs_nothing(root):
    made = stored_version(root)
    made.path.unlink()
    with pytest.raises(KnowledgeError, match="no text version 99"):
        repair(made.knowledge, 99)
    with pytest.raises(KnowledgeError, match="only read"):
        repair(KnowledgeStore(context(root, "fall"), EVERYTHING, read_only=True), made.id)
    assert not made.path.exists()


def test_nothing_but_the_order_repairs(root, monkeypatch):
    """Every other use of the damaged text version reports it and leaves the file as it is."""
    made = stored_version(root)
    made.path.unlink()
    knowledge = made.knowledge
    for use in (lambda: knowledge.prepare_text(made.original.sha256, actor="jutta"),
                lambda: knowledge.stored_text(made.original.sha256),
                lambda: knowledge.read_text(made.id)):
        with pytest.raises(KnowledgeError, match=f"text version {made.id}"):
            use()
    assert knowledge.reextract(made.id)["same"] is True
    assert len(knowledge.verify_store()["problems"]) == 1
    assert not made.path.exists() and os.listdir(knowledge.texts) == []


# -- the proof obligation: the rule keeps a deleted or blocked wording from coming back ------------------------

def test_a_blocked_text_version_is_not_repaired(root, monkeypatch):
    made = stored_version(root)
    made.knowledge.block("text_version", made.id, reason="privacy", actor="jutta")
    made.path.unlink()
    refused_and_nothing_written(made, monkeypatch, "blocked")
    assert not made.path.exists()


def test_a_deleted_text_version_is_not_repaired(root, monkeypatch):
    """The deletion removed the file. Today's tool would give exactly that text from the original, which is still
    stored: the repair would be the way back, and the rule refuses it."""
    made = stored_version(root)
    made.knowledge.block("text_version", made.id, reason="privacy", actor="jutta", delete=True)
    assert not made.path.exists()
    todays = source_text.text_of(made.original, STATEMENT.encode("utf-8"))[0]
    assert digest(todays.encode("utf-8")) == made.version["sha256"]     # the tool alone would restore the wording
    refused_and_nothing_written(made, monkeypatch, "deleted")
    assert not made.path.exists() and made.knowledge.unfinished_deletions() == []


@pytest.mark.parametrize("delete", [False, True], ids=["blocked", "deleted"])
def test_the_twin_of_a_blocked_or_deleted_text_version_is_not_repaired(root, monkeypatch, delete):
    """Two text versions of one original with the same text (two forms, one file). One is blocked or deleted; the
    other is not blocked itself, and its repair would write the very content back."""
    made = both_forms(root)
    made.knowledge.block("text_version", made.new, reason="privacy", actor="jutta", delete=delete)
    assert made.file.is_file()                           # a non-deleted text version names it
    made.file.unlink()
    twin = SimpleNamespace(knowledge=made.knowledge, id=made.old, path=made.file)
    refused_and_nothing_written(twin, monkeypatch, "blocked")
    assert not made.file.exists()


def test_a_text_version_the_public_area_blocked_is_not_repaired(root, monkeypatch):
    """The workspace's own text version of a public original is not blocked by a row of its own; the block of
    the public area holds for it."""
    made = stored_version(root, workspace=None)
    public = knowledge_of(root, None)
    public.block("text_version", public.prepare_text(made.original.sha256, actor="jutta")["id"], reason="privacy",
                 actor="jutta")
    made.path.unlink()
    refused_and_nothing_written(made, monkeypatch, "blocked")
    assert not made.path.exists()


@pytest.mark.parametrize("gone", ["the original store lost it", "it was deleted with what was derived from it"])
def test_a_text_version_of_a_deleted_original_is_not_repaired(root, monkeypatch, gone):
    made = stored_version(root)
    if gone == "the original store lost it":             # deleted, the derived content not yet cleaned
        context(root, "fall").originals().delete(made.original.retrieval_id, authority=AUTHORITY)
        made.path.unlink()
    else:
        assert delete_original(context(root, "fall"), EVERYTHING, made.original.retrieval_id, actor="jutta").complete
        assert made.knowledge.text_version(made.id)["blocked"] == "deleted"
    refused_and_nothing_written(made, monkeypatch)
    assert not made.path.exists()


def test_a_text_version_whose_original_may_no_longer_be_read_is_not_repaired(root, monkeypatch):
    rules = FixedRules()
    original = put(root, STATEMENT, "stellungnahme.txt")
    knowledge = KnowledgeStore(ScopeContext.workspace(root, "fall", rules=rules), EVERYTHING)
    version = knowledge.prepare_text(original.sha256, actor="jutta")
    path = knowledge._text_path(version["sha256"])
    path.unlink()
    rules.table[LOCAL_FILE] = SourceRestrictions(RESEARCH_PURPOSE, frozenset({Operation.READ}))  # not PERSIST
    refused_and_nothing_written(SimpleNamespace(knowledge=knowledge, id=version["id"], path=path), monkeypatch)
    assert not path.exists()


def open_deletion(root) -> None:
    """A deletion of an original of this store that is not finished: an entry in its journal."""
    journal = root / "deletions"
    journal.mkdir(exist_ok=True)
    (journal / f"{'a' * 32}.json").write_text("{}", encoding="utf-8")


def test_nothing_is_repaired_while_a_deletion_of_the_store_is_open(root, monkeypatch):
    """An open journal entry means that derived content of a deleted original may still be waiting for its
    removal. No file of a text version is written until that deletion is finished."""
    made = stored_version(root)
    made.path.unlink()
    open_deletion(root)
    refused_and_nothing_written(made, monkeypatch, "deletion")
    assert not made.path.exists()
    (root / "deletions" / f"{'a' * 32}.json").unlink()
    assert repair(made.knowledge, made.id)["state"] == "repaired"


MEANWHILE = {
    "the text version is blocked": lambda root, made: knowledge_of(root).block(
        "text_version", made.id, reason="privacy", actor="jutta"),
    "the text version is deleted": lambda root, made: knowledge_of(root).block(
        "text_version", made.id, reason="privacy", actor="jutta", delete=True),
    "the original is deleted": lambda root, made: context(root, "fall").originals().delete(
        made.original.retrieval_id, authority=AUTHORITY),
    "the original is deleted with what was derived from it": lambda root, made: delete_original(
        context(root, "fall"), EVERYTHING, made.original.retrieval_id, actor="jutta"),
    "a deletion of the store is open": lambda root, made: open_deletion(root),
}


@pytest.mark.parametrize("what", MEANWHILE)
def test_the_decision_is_taken_again_under_the_locks_before_the_file_is_written(root, monkeypatch, what):
    """The protection state changes after the repair has looked and while it gains the text. The text it gained
    is exactly the stored one; the second decision, under the deletion lock and the write lock, refuses."""
    made = stored_version(root)
    made.path.unlink()
    real, gained = texts.extract, []

    def extract_and_change(*args, **kwargs):
        found = real(*args, **kwargs)
        MEANWHILE[what](root, made)
        gained.append(digest(found["text"].encode("utf-8")))
        return found
    monkeypatch.setattr(texts, "extract", extract_and_change)
    with pytest.raises(REFUSED) as refusal:
        repair(made.knowledge, made.id)
    assert gained == [made.version["sha256"]], "the test must reach the second decision with the stored text"
    assert NOT_RESTORABLE not in str(refusal.value)
    assert not made.path.exists() and os.listdir(made.knowledge.texts) == []


def test_a_block_of_the_public_area_set_meanwhile_stops_the_repair(root, monkeypatch):
    made = stored_version(root, workspace=None)
    made.path.unlink()
    real = texts.extract

    def extract_and_block(*args, **kwargs):
        found = real(*args, **kwargs)
        with pytest.MonkeyPatch.context() as plain:
            plain.setattr(texts, "extract", real)
            public = knowledge_of(root, None)
            public.block("text_version", public.prepare_text(made.original.sha256, actor="jutta")["id"],
                         reason="privacy", actor="jutta")
        return found
    monkeypatch.setattr(texts, "extract", extract_and_block)
    with pytest.raises(REFUSED, match="blocked"):
        repair(made.knowledge, made.id)
    assert not made.path.exists()


# -- the command line -------------------------------------------------------------------------------------------

def test_knowledge_verify_reports_the_damaged_file_and_names_the_order(root, capsys):
    made = stored_version(root)
    made.path.unlink()
    [problem] = made.knowledge.verify_store()["problems"]
    assert f"text version {made.id} " in problem and "is missing" in problem
    assert f"knowledge text repair {made.id}" in problem
    assert run(root, "verify") == cli_common.PARTIAL
    assert f"knowledge text repair {made.id}" in capsys.readouterr().out and not made.path.exists()


def test_the_command_repairs_and_says_what_was_done_by_whom_and_when(root, capsys):
    made = stored_version(root)
    made.path.unlink()
    rows = table_digests(made.knowledge.path)
    assert run(root, "text", "repair", str(made.id)) == cli_common.OK
    shown = capsys.readouterr()
    assert f"T{made.id}" in shown.out and "jutta" in shown.out and "wiederhergestellt" in shown.out
    assert STATEMENT[:20] not in shown.out + shown.err and str(root) not in shown.out + shown.err
    assert made.knowledge.read_text(made.id) == STATEMENT and table_digests(made.knowledge.path) == rows
    assert run(root, "text", "repair", str(made.id)) == cli_common.OK          # intact now: nothing to do
    assert "nichts zu tun" in capsys.readouterr().out
    assert run(root, "text", "repair", str(made.id), "--json") == cli_common.OK
    assert json.loads(capsys.readouterr().out)["state"] == "intact"


def test_the_command_says_not_exactly_restorable_and_ends_with_an_error_code(root, capsys, monkeypatch):
    made = stored_version(root)
    made.path.unlink()
    before = kept(made.knowledge)
    changed_tool(monkeypatch)
    code = run(root, "text", "repair", str(made.id))
    shown = capsys.readouterr()
    assert code not in (cli_common.OK, cli_common.PARTIAL) and NOT_RESTORABLE in shown.err
    assert "Neu gewonnen" not in shown.out + shown.err and STATEMENT[:20] not in shown.out + shown.err
    assert str(root) not in shown.out + shown.err
    assert kept(made.knowledge) == before and not made.path.exists()


def test_the_command_refuses_a_blocked_text_version_with_the_reason(root, capsys):
    made = stored_version(root)
    made.knowledge.block("text_version", made.id, reason="privacy", actor="jutta", delete=True)
    assert run(root, "text", "repair", str(made.id)) == cli_common.USAGE
    shown = capsys.readouterr()
    assert "deleted" in shown.err and NOT_RESTORABLE not in shown.err and not made.path.exists()
