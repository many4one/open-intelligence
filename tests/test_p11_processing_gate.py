"""Paket 11 (#207), part C: processing refuses a blocked or deleted original (owner decision 8 of 17.12.2026, built
as decided on 19.12.2026).

An original whose text version is blocked or deleted in the knowledge layer (in the scope itself or, for a
workspace, in the public area) is processed only with a recorded permission; none can be recorded yet, so it is not
processed at all. ``documents process``, ``documents rebuild-index --reprocess`` and the job of the Redaktion all go
through ``service.process``:

- it asks once at the start, under the shared deletion lock (fail closed: block data that cannot be read refuses);
- at each of its three write gates (a capture added to an unchanged index, an aborted run kept, the index written)
  it asks again under the shared deletion lock only if the deletion identity changed since the start, so a deletion
  during the extraction leaves nothing behind; a block alone does not change the identity and does not stop the one
  run it meets (its row is written and withheld where it is read), the next run is refused;
- where the deletion identity cannot be read, every gate asks again.

Messages carry no wording and no path. The Redaktion's job: ``test_p11_redaktion_deletion``. Synthetic data only,
no network.
"""

from __future__ import annotations

import json

import pytest

from open_intelligence.cli_common import context
from open_intelligence.data import scope as scopes
from open_intelligence.documents import service
from open_intelligence.documents.chunking import ChunkConfig
from open_intelligence.documents.extract import ExtractionConfig
from open_intelligence.knowledge.store import KnowledgeStore

from test_p11_index_removal import AUTHORITY, NONE, WORD, documents, marked, process, root, store  # noqa: F401
from test_p11_text_deletion import OTHER_HTML, put_bytes


def another(root, workspace=None):
    """An original with other bytes than ``store`` makes."""
    return put_bytes(root, OTHER_HTML, workspace)


def knowledge(root, workspace=None) -> KnowledgeStore:
    return KnowledgeStore(context(root, workspace), AUTHORITY)


def text_version(root, original, workspace=None) -> int:
    store_ = knowledge(root, workspace)
    store_.prepare_text(original.sha256, actor="tester")
    return store_.text_versions_of(original.sha256)[0]["id"]


def block(root, version, workspace=None, *, delete: bool) -> dict:
    return knowledge(root, workspace).block("text_version", version, reason="privacy", actor="tester", delete=delete)


def rows(root, workspace=None) -> list[str]:
    index = context(root, workspace).document_index()
    return [d["sha256"] for d in index.documents()] if index.exists() else []


def aborts(root, original, workspace=None):
    index = context(root, workspace).document_index()
    return index.aborted(original.sha256) if index.exists() else None


def clean(outcome, root) -> None:
    """A refusal names neither wording nor a path."""
    said = json.dumps(outcome.__dict__)
    assert WORD not in said and str(root) not in said


def during_extraction(monkeypatch, action, *, aborted: bool = False):
    """Run ``action`` while the original is extracted (after the start check, before the write gates); with
    ``aborted`` the run ends as one ended by its protection (its abort is kept at the second gate)."""
    real = service.extract

    def extracting(*args, **kwargs):
        action()
        result = real(*args, **kwargs)
        if aborted:
            result.aborted, result.engine = {"code": "time_limit", "number": 1}, "docling"
        return result
    monkeypatch.setattr(service, "extract", extracting)


# -- the check at the start --------------------------------------------------------------------------------------

@pytest.mark.parametrize("delete", [False, True], ids=["blocked", "deleted"])
@pytest.mark.parametrize("where", ["public", "alpha"])
def test_a_blocked_or_deleted_original_is_not_processed(root, where, delete):
    workspace = None if where == "public" else "alpha"
    original = store(root, workspace)
    block(root, text_version(root, original, workspace), workspace, delete=delete)
    outcome = process(root, original.retrieval_id, workspace)
    assert outcome.status == "refused" and outcome.message == service.BLOCKED_HERE
    assert outcome.chunks == 0 and outcome.warnings == []
    assert rows(root, workspace) == [] and aborts(root, original, workspace) is None
    clean(outcome, root)
    forced = process(root, original.retrieval_id, workspace, force=True)
    assert forced.status == "refused" and rows(root, workspace) == []


@pytest.mark.parametrize("delete", [False, True], ids=["blocked", "deleted"])
def test_a_workspace_does_not_process_an_original_the_public_area_blocked(root, delete):
    """Also a workspace's own copy of the same bytes: what the public area blocked is blocked in every workspace."""
    original = store(root)
    own = store(root, "alpha")
    assert own.sha256 == original.sha256
    block(root, text_version(root, original), delete=delete)
    for rid in (original.retrieval_id, own.retrieval_id):
        outcome = process(root, rid, "alpha")
        assert outcome.status == "refused" and outcome.message == service.BLOCKED_HERE
    assert rows(root, "alpha") == []
    if (context(root, "alpha").document_index().path).exists():
        assert marked(context(root, "alpha").document_index().path) == NONE


def test_the_command_line_refuses_it_and_says_so_without_wording(root, capsys):
    original = store(root, "alpha")
    other = another(root)
    block(root, text_version(root, original, "alpha"), "alpha", delete=True)
    code = documents(root, "process", original.retrieval_id, "--json", workspace="alpha")
    out = capsys.readouterr().out
    assert code != 0 and json.loads(out)[0]["status"] == "refused" and WORD not in out and str(root) not in out
    assert documents(root, "process", other.retrieval_id, workspace="alpha") == 0      # another one still is
    capsys.readouterr()
    assert rows(root, "alpha") == [other.sha256]


def test_an_index_capture_is_not_added_for_a_blocked_original(root):
    """The bytes are indexed under one capture; once blocked, no further capture of the same bytes is added."""
    first = store(root, "alpha")
    assert process(root, first.retrieval_id, "alpha").status == "indexed"
    version = text_version(root, first, "alpha")
    block(root, version, "alpha", delete=False)
    second = store(root, "alpha")
    assert second.retrieval_id != first.retrieval_id
    outcome = process(root, second.retrieval_id, "alpha")
    assert outcome.status == "refused"
    [row] = context(root, "alpha").document_index().documents()
    assert [c["retrieval_id"] for c in row["captures"]] == [first.retrieval_id]


def test_block_data_that_cannot_be_read_refuses_processing(root):
    original = store(root, "alpha")
    text_version(root, original, "alpha")
    database = context(root, "alpha").directory / "wissen.sqlite3"
    database.write_bytes(b"this is no database " * 300)
    outcome = process(root, original.retrieval_id, "alpha")
    assert outcome.status == "refused" and outcome.message == service.BLOCKS_UNREADABLE
    assert rows(root, "alpha") == []
    clean(outcome, root)


def test_rebuild_with_reprocessing_does_not_index_a_blocked_original_again(root, capsys):
    original, other = store(root, "alpha"), another(root)
    for rid in (original.retrieval_id, other.retrieval_id):
        assert process(root, rid, "alpha").status == "indexed"
    block(root, text_version(root, original, "alpha"), "alpha", delete=False)
    report = service.rebuild(context(root, "alpha"), authority=AUTHORITY, reprocess=True,
                             extraction=ExtractionConfig(), chunking=ChunkConfig())
    by_id = {o["retrieval_id"]: o["status"] for o in report["reprocessed"]}
    assert by_id == {original.retrieval_id: "refused", other.retrieval_id: "indexed"}
    assert WORD not in json.dumps(report["reprocessed"]) and str(root) not in json.dumps(report["reprocessed"])


def test_rebuild_with_reprocessing_after_a_deletion_leaves_no_word(root, capsys):
    original = store(root)
    for workspace in (None, "alpha"):
        assert process(root, original.retrieval_id, workspace).status == "indexed"
    block(root, text_version(root, original), delete=True)
    for workspace in (None, "alpha"):
        assert documents(root, "rebuild-index", "--reprocess", workspace=workspace) == 0
        assert documents(root, "process", original.retrieval_id, "--force", workspace=workspace) != 0
        assert rows(root, workspace) == []
        assert marked(context(root, workspace).document_index().path) == NONE
    capsys.readouterr()


# -- the write gates: asked again where a deletion ran meanwhile ----------------------------------------------------

def test_a_deletion_during_the_extraction_leaves_nothing_in_the_index(root, monkeypatch):
    original = store(root)
    version = text_version(root, original)
    during_extraction(monkeypatch, lambda: block(root, version, delete=True))
    outcome = process(root, original.retrieval_id)
    assert outcome.status == "refused" and outcome.message == service.BLOCKED_MEANWHILE
    assert rows(root) == [] and aborts(root, original) is None
    index = context(root, None).document_index()
    assert not index.exists() or marked(index.path) == NONE
    clean(outcome, root)


def test_a_deletion_during_an_aborted_run_keeps_no_abort(root, monkeypatch):
    original = store(root, "alpha")
    version = text_version(root, original, "alpha")
    during_extraction(monkeypatch, lambda: block(root, version, "alpha", delete=True), aborted=True)
    outcome = process(root, original.retrieval_id, "alpha")
    assert outcome.status == "refused" and outcome.message == service.BLOCKED_MEANWHILE
    assert aborts(root, original, "alpha") is None


def test_an_aborted_run_of_a_free_original_is_still_kept(root, monkeypatch):
    """The counterpart: without a block, the gate lets the abort through as before."""
    original = store(root, "alpha")
    during_extraction(monkeypatch, lambda: None, aborted=True)
    assert process(root, original.retrieval_id, "alpha").status == "failed"
    assert aborts(root, original, "alpha") is not None


def test_a_deletion_before_a_capture_is_added_adds_none(root, monkeypatch):
    """The path without an extraction: the bytes are indexed, another capture would be added. A deletion between
    the start and that write (here while the index is asked for its current row) is seen at the gate."""
    first = store(root, "alpha")
    assert process(root, first.retrieval_id, "alpha").status == "indexed"
    version = text_version(root, first, "alpha")
    second = store(root, "alpha")
    from open_intelligence.documents.index import DocumentIndex
    real = DocumentIndex.current

    def current(self, sha256_hex):
        found = real(self, sha256_hex)
        monkeypatch.setattr(DocumentIndex, "current", real)
        block(root, version, "alpha", delete=True)
        return found
    monkeypatch.setattr(DocumentIndex, "current", current)
    outcome = process(root, second.retrieval_id, "alpha")
    assert outcome.status == "refused" and outcome.message == service.BLOCKED_MEANWHILE
    assert rows(root, "alpha") == []        # the deletion took the earlier row; nothing was added


def test_another_deletion_meanwhile_does_not_stop_a_free_original(root, monkeypatch):
    """The identity changed (a deletion of another original's text ran), but this original is free: indexed."""
    original, other = store(root, "alpha"), another(root)
    version = text_version(root, other)
    during_extraction(monkeypatch, lambda: block(root, version, delete=True))
    assert process(root, original.retrieval_id, "alpha").status == "indexed"


def test_a_block_alone_during_the_extraction_does_not_stop_that_run_but_the_next(root, monkeypatch):
    """A block without a deletion leaves the identity as it was: this one run writes its row, which every reader
    withholds; the next run is refused (the limit named in the plan)."""
    original = store(root, "alpha")
    version = text_version(root, original, "alpha")
    during_extraction(monkeypatch, lambda: block(root, version, "alpha", delete=False))
    assert process(root, original.retrieval_id, "alpha").status == "indexed"
    monkeypatch.undo()
    again = process(root, original.retrieval_id, "alpha", force=True)
    assert again.status == "refused" and again.message == service.BLOCKED_HERE


def test_without_a_readable_deletion_identity_every_gate_asks_again(root, monkeypatch):
    """Where the identity cannot be read, a block set during the extraction is seen at the gate (fail closed)."""
    original = store(root, "alpha")
    version = text_version(root, original, "alpha")
    monkeypatch.setattr(service, "deletion_identity", lambda root: (_ for _ in ()).throw(scopes.ScopeError("x")))
    during_extraction(monkeypatch, lambda: block(root, version, "alpha", delete=False))
    outcome = process(root, original.retrieval_id, "alpha")
    assert outcome.status == "refused" and outcome.message == service.BLOCKED_MEANWHILE
    assert rows(root, "alpha") == []


def test_the_identity_is_compared_not_only_read(root, monkeypatch):
    """A changed identity makes the gate ask again: one that changes on every read lets a bare block during the
    extraction refuse the run (it would not with the same identity, see above)."""
    original = store(root, "alpha")
    version = text_version(root, original, "alpha")
    counter = iter(range(10 ** 6))
    monkeypatch.setattr(service, "deletion_identity", lambda root: ("x", 0, next(counter)))
    during_extraction(monkeypatch, lambda: block(root, version, "alpha", delete=False))
    assert process(root, original.retrieval_id, "alpha").status == "refused"



# -- the start: the identity and the first check in one hold of the shared lock (correction 1, finding C1) ------

def test_a_deletion_half_done_at_the_start_is_seen(root, monkeypatch):
    """A deletion has written its new identity but not yet its block when processing starts. The start reads the
    identity and checks the blocks in one hold of the shared lock, so it waits for the deletion and refuses; were
    the identity read outside that hold, the gates would see an unchanged identity and write a deleted original."""
    import threading
    from open_intelligence.knowledge import store as knowledge_store
    original = store(root, "alpha")
    version = text_version(root, original, "alpha")
    renewed, checked = threading.Event(), threading.Event()
    real_renew = knowledge_store.scopes.renew_deletion_identity

    def renew(*args, **kwargs):
        value = real_renew(*args, **kwargs)
        renewed.set()
        checked.wait(2.0)                    # holds the deletion between its new identity and its block
        return value
    monkeypatch.setattr(knowledge_store.scopes, "renew_deletion_identity", renew)
    worker = threading.Thread(target=lambda: block(root, version, "alpha", delete=True), daemon=True)
    worker.start()
    assert renewed.wait(10)
    real_refusal = service._refusal

    def refusal(*args, **kwargs):
        result = real_refusal(*args, **kwargs)
        checked.set()
        return result
    monkeypatch.setattr(service, "_refusal", refusal)
    real_extract = service.extract

    def extracting(*args, **kwargs):
        worker.join(20)                      # the deletion is complete before anything is written
        return real_extract(*args, **kwargs)
    monkeypatch.setattr(service, "extract", extracting)
    outcome = process(root, original.retrieval_id, "alpha")
    worker.join(20)
    assert not worker.is_alive()
    assert outcome.status == "refused" and rows(root, "alpha") == [], outcome


def test_a_deletion_right_after_the_start_hold_is_seen(root, monkeypatch):
    """A deletion just before the second hold of the shared lock changes the identity read at the start, so the
    gate asks again and refuses."""
    original = store(root, "alpha")
    version = text_version(root, original, "alpha")
    real, calls = service.deletion_lock, []

    def lock(*args, **kwargs):
        calls.append(1)
        if len(calls) == 2:
            block(root, version, "alpha", delete=True)
        return real(*args, **kwargs)
    monkeypatch.setattr(service, "deletion_lock", lock)
    outcome = process(root, original.retrieval_id, "alpha")
    assert len(calls) >= 2
    assert outcome.status == "refused" and rows(root, "alpha") == []


def test_a_deletion_right_when_the_start_hold_ends_is_seen(root, monkeypatch):
    """A deletion runs the moment the start hold of the shared lock is released, before anything else of the run
    (correction 2, finding K1-1). The identity must have been read inside that hold: read after it, it would
    already be the new identity, the first check would have found no block, and the gates would not ask again."""
    from contextlib import contextmanager
    original = store(root, "alpha")
    version = text_version(root, original, "alpha")
    real, calls = service.deletion_lock, []

    @contextmanager
    def lock(*args, **kwargs):
        calls.append(1)
        first = len(calls) == 1
        with real(*args, **kwargs):
            yield
        if first:
            block(root, version, "alpha", delete=True)
    monkeypatch.setattr(service, "deletion_lock", lock)
    outcome = process(root, original.retrieval_id, "alpha")
    assert len(calls) >= 2
    assert outcome.status == "refused" and rows(root, "alpha") == [], outcome
