"""K3a (#198 section 4.3), step 3.1: the last three single checks ask by key, and the stand-in is no answer.

The decision about an output (``data.protection``) and the warnings of a processing run (``documents.service``,
after a run that was indexed and after one that failed) ask for the blocks of their one original. Held here
directly: none of them reads the set of all blocked originals any more, and the effort of the decision does not
grow with the holdings.
"""

import shutil
import sqlite3
import uuid

import pytest

from open_intelligence.data import blocks, protection
from open_intelligence.data.protection import Output, originals_subject
from open_intelligence.data.scope import ScopeContext
from open_intelligence.knowledge.store import KnowledgeStore
from k3a_plans import counting
from protection_fixtures import AUTHORITY as DECIDING, PURPOSE
from test_k3a_blocked_warnings import HARMLESS, SECRET, block, failing, partial, process, root, two  # noqa: F401
from test_k3a_query_plans import (ADDED, AUTHORITY, LIBRARY, WORKSPACE, grown, prepared, prepared_grown,  # noqa: F401
                                  store)

needs_pdftotext = pytest.mark.skipif(not shutil.which("pdftotext"), reason="the text version of a PDF needs pdftotext")


@pytest.fixture
def no_whole_set(monkeypatch):
    def whole_set(self):
        raise AssertionError("a single check read the set of all blocked originals")
    monkeypatch.setattr(ScopeContext, "blocked_originals", whole_set)


@needs_pdftotext
@pytest.mark.parametrize("docling", [partial, failing], ids=["indexed", "failed"])
def test_the_warnings_of_a_run_ask_for_the_blocks_of_their_original_alone(root, two, monkeypatch, docling):  # noqa: F811
    from open_intelligence.cli_common import context
    from open_intelligence.documents import service
    from open_intelligence.documents.chunking import ChunkConfig
    from open_intelligence.documents.extract import ExtractionConfig
    blocked, shown = two
    # Paket 11 (#207, owner approval of 19.12.2026, decision 8): a blocked original is no longer processed, so the
    # block is set while the original is extracted (a block alone does not stop the run it meets)
    knowledge = KnowledgeStore(context(root, "alpha"), AUTHORITY)
    knowledge.prepare_text(blocked.sha256, actor="tester")
    [version] = knowledge.text_versions_of(blocked.sha256)
    inner = docling(SECRET)

    def blocking(fmt, config):
        converter = inner(fmt, config)

        class Blocking:
            def convert(self, source, **kwargs):
                knowledge.block("text_version", version["id"], reason="privacy", actor="tester")
                return converter.convert(source, **kwargs)
        return Blocking()

    def whole_set(self):
        raise AssertionError("a single check read the set of all blocked originals")
    monkeypatch.setattr(ScopeContext, "blocked_originals", whole_set)
    outcomes = [service.process(context(root, "alpha"), retrieval.retrieval_id, authority=AUTHORITY,
                                extraction=ExtractionConfig(), chunking=ChunkConfig(), docling=extracting)
                for retrieval, extracting in ((blocked, blocking), (shown, docling(HARMLESS)))]
    assert blocked.sha256 in context(root, "alpha").blocked_among([blocked.sha256])
    assert outcomes[0].warnings == [service.WARNINGS_WITHHELD]
    assert any(HARMLESS in warning for warning in outcomes[1].warnings)


def _decide(ctx, sha256s, way):
    return protection.decide_output(ctx, DECIDING, originals_subject(sha256s), way, PURPOSE,
                                    files=(("seite.html", "0" * 64, 5),), target="/x/ziel",
                                    operation=uuid.uuid4().hex)


@pytest.mark.parametrize("way", list(Output))
def test_the_decision_asks_for_the_blocks_of_its_originals_alone(store, no_whole_set, way):  # noqa: F811
    ctx = store.ctx(WORKSPACE)
    for key in ("own_blocked", "public_blocked"):
        with pytest.raises(protection.StoreError) as refused:
            _decide(ctx, [store.made[key]["sha256"]], way)
        assert "is blocked here" in str(refused.value)


def test_the_effort_of_the_decision_does_not_grow_with_the_holdings(store, grown, monkeypatch):  # noqa: F811
    """As T3b for the other single checks: the same refusal for the same blocked original takes no more steps in
    the knowledge databases of a store with ``ADDED`` more originals, text versions and claims (and the same blocks)."""
    steps = []
    for holdings in (store, grown):
        ctx = holdings.ctx(WORKSPACE)
        with counting(monkeypatch, holdings.root, "wissen.sqlite3") as counted:
            with pytest.raises(protection.StoreError) as refused:
                _decide(ctx, [holdings.made["public_blocked"]["sha256"]], Output.THIRD_PARTY)
        assert "is blocked here" in str(refused.value)
        steps.append(sum(counted.values()))      # the workspaces of the two stores have ids of their own
    assert steps[0] > 0 and steps[1] - steps[0] < ADDED, f"steps of SQLite grow with the holdings: {steps}"


def test_a_row_that_carries_the_stand_in_for_no_original_is_never_an_answer(store):  # noqa: F811
    """Asked for no original, the statement asks for ``NO_ORIGINAL``. A hand-made text version that carries
    exactly that value and is blocked must not come back as an answer: nothing was asked, nothing is blocked."""
    public = store.ctx("public")
    db = sqlite3.connect(public.directory / blocks.KNOWLEDGE_DATABASE)
    try:
        db.execute("PRAGMA foreign_keys=OFF")
        changed = db.execute("UPDATE text_versions SET original_sha256 = ? WHERE original_sha256 = ?",
                             (blocks.NO_ORIGINAL, store.made["public_blocked"]["sha256"])).rowcount
        db.commit()
    finally:
        db.close()
    assert changed >= 1 and blocks.NO_ORIGINAL in public.blocked_originals()       # the row is there and blocked
    for ctx in (public, store.ctx(WORKSPACE), store.ctx(LIBRARY)):
        assert ctx.blocked_among([]) == frozenset()
    for scope in ("public", WORKSPACE):
        knowledge = KnowledgeStore(store.ctx(scope), AUTHORITY)
        with knowledge._db() as connection:
            assert knowledge._blocked_among(connection, []) == set()
