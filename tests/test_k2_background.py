"""K2, work package 2 (#192, 4.6; ADR-080 6.3): derived writes under the shared deletion lock.

- L11: a rebuild of the claim index waits for a running deletion, so it never writes erased wording back.
- N5: the checks a preflight records are written under the lock; a check of evidence whose original was deleted
  meanwhile is not recorded (its detail could repeat the wording).
"""

import threading

import pytest

from open_intelligence import cli_common
from open_intelligence.acquisition.deletion import delete_original
from open_intelligence.acquisition.imports import import_original
from open_intelligence.core.foundation import Operation
from open_intelligence.data.scope import WorkspaceRegistry, deletion_lock
from open_intelligence.knowledge.store import KnowledgeStore

ACTOR = "tester"
AUTH = cli_common.operator_authority(ACTOR, {Operation.READ, Operation.PROCESS, Operation.PERSIST,
                                             Operation.REFERENCE, Operation.DELETE})
MARKER = "Der Verband fordert einen Kostendeckel von zwölf Promille"


@pytest.fixture
def ctx(tmp_path):
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("alpha", actor=ACTOR, purpose="K2", protection="standard")
    return cli_common.context(str(root), "alpha")


def waits_for_a_deletion(root, work) -> bool:
    finished, errors = threading.Event(), []

    def run():
        try:
            work()
        except Exception as error:   # noqa: BLE001 - reported below
            errors.append(error)
        finally:
            finished.set()
    with deletion_lock(root, exclusive=True):
        worker = threading.Thread(target=run)
        worker.start()
        meanwhile = finished.wait(1.0)
    worker.join(30)
    assert errors == []
    return not meanwhile


def test_l11_a_rebuild_of_the_claim_index_waits_for_a_running_deletion(ctx):
    made = import_original(ctx, AUTH, content=f"Stellungnahme. {MARKER}. Ende.".encode(), name="q.txt",
                           public_url="https://www.bundestag.de/q").retrieval
    knowledge = KnowledgeStore(ctx, AUTH)
    knowledge.add_verbatim_claim(sha256=made.sha256, quote=MARKER, actor=ACTOR)
    assert waits_for_a_deletion(ctx.root, knowledge.rebuild_claim_index)


def test_l11_after_a_deletion_the_rebuilt_index_holds_no_wording(ctx):
    made = import_original(ctx, AUTH, content=f"Stellungnahme. {MARKER}. Ende.".encode(), name="q.txt",
                           public_url="https://www.bundestag.de/q").retrieval
    knowledge = KnowledgeStore(ctx, AUTH)
    knowledge.add_verbatim_claim(sha256=made.sha256, quote=MARKER, actor=ACTOR)
    knowledge.rebuild_claim_index()
    delete_original(ctx, AUTH, made.retrieval_id, actor=ACTOR)
    KnowledgeStore(ctx, AUTH).rebuild_claim_index()
    index = ctx.claim_index().path
    assert not index.exists() or MARKER.encode() not in index.read_bytes()


def test_n5_a_check_of_evidence_whose_original_was_deleted_meanwhile_is_not_recorded(ctx, monkeypatch):
    made = import_original(ctx, AUTH, content=f"Stellungnahme. {MARKER}. Ende.".encode(), name="q.txt",
                           public_url="https://www.bundestag.de/q").retrieval
    knowledge = KnowledgeStore(ctx, AUTH)
    claim = knowledge.add_verbatim_claim(sha256=made.sha256, quote=MARKER, actor=ACTOR)["claim"]
    real = KnowledgeStore._verify_quote

    def check_then_delete(self, row):    # the original is deleted between the check and its record
        outcome = real(self, row)
        delete_original(ctx, AUTH, made.retrieval_id, actor=ACTOR)
        return outcome[0], f"{outcome[1]} {MARKER}"
    monkeypatch.setattr(KnowledgeStore, "_verify_quote", check_then_delete)
    outcomes = knowledge.verify(claim, actor=ACTOR)
    assert [o["result"] for o in outcomes] == ["unavailable"]
    with knowledge._db() as db:
        assert db.execute("SELECT count(*) FROM verifications").fetchone()[0] == 0
    assert MARKER.encode() not in (ctx.directory / "wissen.sqlite3").read_bytes()
