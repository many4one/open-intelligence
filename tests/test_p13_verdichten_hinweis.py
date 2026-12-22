"""#207 Paket 13, E1 way B (owner decision of 20.12.2026): every deletion's output, on the command line and in the
Redaktion, adds the one German sentence that pieces of the deleted text may remain in the free space of the database
files until the store is compacted, naming ``knowledge compact``. A block without deletion does not.
Synthetic stores only."""

from __future__ import annotations

import json
from urllib.parse import unquote

import pytest

from open_intelligence.acquisition import cli as acquisition_cli
from open_intelligence.cases import cli as cases_cli
from open_intelligence.cli_common import context
from open_intelligence.data.compaction import FREE_SPACE
from open_intelligence.documents.index import DocumentIndex
from open_intelligence.knowledge.store import KnowledgeStore

from test_k3a_change_recording import (_jobs_end, browser, command, post, prepared, world)  # noqa: F401  fixtures
from test_p11_index_removal import documents, process, root, store  # noqa: F401  (root: fixture)
from test_p11_text_deletion import delete, text_version


def said(capsys) -> str:
    captured = capsys.readouterr()
    return captured.out + captured.err


def test_originals_delete_says_it(root, capsys):
    original = store(root)
    assert process(root, original.retrieval_id).status == "indexed"
    capsys.readouterr()
    assert acquisition_cli.main(["originals", "delete", original.retrieval_id, "--confirm", "--actor", "tester",
                                 "--store", str(root)]) == 0
    out = said(capsys)
    assert out.count(FREE_SPACE) == 1 and str(root) not in out


def test_originals_purge_derived_says_it(root, capsys, monkeypatch):
    original = store(root)
    assert process(root, original.retrieval_id).status == "indexed"
    with monkeypatch.context() as patched:
        patched.setattr(DocumentIndex, "remove_capture", lambda *a, **k: (_ for _ in ()).throw(OSError("voll")))
        acquisition_cli.main(["originals", "delete", original.retrieval_id, "--confirm", "--actor", "tester",
                              "--store", str(root)])
    capsys.readouterr()
    assert acquisition_cli.main(["originals", "purge-derived", "--confirm", "--actor", "tester", "--store",
                                 str(root)]) == 0
    assert said(capsys).count(FREE_SPACE) == 1


def test_the_json_of_originals_delete_is_unchanged(root, capsys):
    original = store(root)
    capsys.readouterr()
    assert acquisition_cli.main(["originals", "delete", original.retrieval_id, "--confirm", "--json", "--actor",
                                 "tester", "--store", str(root)]) == 0
    out = said(capsys)
    assert FREE_SPACE not in out and json.loads(out)["complete"] is True


def test_rebuild_index_says_it_when_it_removes_and_not_otherwise(root, capsys, monkeypatch):
    original = store(root)
    assert process(root, original.retrieval_id).status == "indexed"
    capsys.readouterr()
    assert documents(root, "rebuild-index") == 0
    assert FREE_SPACE not in said(capsys)                        # nothing removed
    with monkeypatch.context() as patched:
        patched.setattr(KnowledgeStore, "_remove_derived_of", lambda self, original, swept: ([], [], []))
        delete(root, text_version(root, original))
    capsys.readouterr()
    assert documents(root, "rebuild-index") == 0
    assert said(capsys).count(FREE_SPACE) == 1


def test_knowledge_block_says_it_only_with_delete(world):
    blocked = command(world, "block", "claim", str(world.second), "--reason", "privacy")
    assert blocked.code == 0 and FREE_SPACE not in blocked.text
    deleted = command(world, "block", "claim", str(world.first), "--reason", "privacy", "--delete")
    assert deleted.code == 0 and deleted.text.count(" ".join(FREE_SPACE.split())) == 1


def test_knowledge_prune_says_it_only_when_it_deletes(world):
    from test_redaktion_library import EVERYTHING
    context(world.root, "fall").originals().delete(world.own.retrieval_id, authority=EVERYTHING)   # without cleanup
    listed = command(world, "prune")
    assert "nur aufgelistet" in listed.text and FREE_SPACE not in listed.text
    applied = command(world, "prune", "--apply")
    assert applied.code == 0 and applied.text.count(" ".join(FREE_SPACE.split())) == 1, applied.text
    again = command(world, "prune", "--apply")
    assert FREE_SPACE not in again.text                          # nothing deleted


@pytest.mark.parametrize("delete", [True, False], ids=["delete", "block"])
def test_the_redaktion_says_it_after_a_deletion_only(world, delete):
    client, csrf = browser(world)
    answer = post(client, csrf, "/sperren", kind="claim", id=str(world.first), claim=str(world.first),
                  reason="privacy", **({"delete": "ja", "confirm": "ja"} if delete else {}))
    assert answer.status_code == 303, answer.text
    message = unquote(answer.headers["location"].split("?ok=", 1)[1].split("&z=", 1)[0])
    assert (FREE_SPACE in message) is delete, message


def test_case_delete_says_it(world, capsys):
    ctx = context(world.root, "fall")
    assert ctx.directory.is_dir()
    capsys.readouterr()
    assert cases_cli.main(["delete", "c1", "--actor", "jutta", "--store", str(world.root), "--workspace", "fall"]) == 0
    out = said(capsys)
    assert out.count(FREE_SPACE) == 1 and str(world.root) not in out
