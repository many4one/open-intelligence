"""K3a, A10: the warnings of an extraction are derived from the original and may repeat its text (Docling's own
messages are kept, shortened). They are shown only where the original itself may be shown.

- ``documents status`` (text and ``--json``) shows no warning of an original whose text version is blocked or
  deleted in the knowledge layer; a fixed note stands in its place. The decision is the one the search and the
  ``STALE`` line of the same report use (``service._Authorizer``); there is no second rule.
- ``documents process`` shows no warning of such an original either, as text or as JSON.
- The warnings of an original that may be shown are printed as before.

Synthetic: two small stores of a test, Docling replaced by the stand-in of ``test_documents``, each warning with
an invented sentence. The text version (what a block names) is made with ``pdftotext``.
"""

import json
from pathlib import Path
import shutil

import pytest

from open_intelligence.acquisition.common import PRIVATE_FILE_OPERATIONS
from open_intelligence.cli_common import context
from open_intelligence.core.foundation import Operation, SourceRestrictions
from open_intelligence.data import blocks
from open_intelligence.data.original_store import StoreError
from open_intelligence.documents import cli as documents_cli, service
from open_intelligence.documents.chunking import ChunkConfig
from open_intelligence.documents.extract import ExtractionConfig
from open_intelligence.knowledge.store import KnowledgeStore
from test_documents import AUTHORITY, FakeDocument, FakeResult, Item, fake_docling, root, run, store  # noqa: F401

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures/documents"
BLOCKED_PDF, OPEN_PDF = (FIXTURES / "hyphenated-pages.pdf").read_bytes(), (FIXTURES / "sample-report.pdf").read_bytes()
pytestmark = pytest.mark.skipif(not shutil.which("pdftotext"), reason="the text version of a PDF needs pdftotext")

SECRET, HARMLESS = "Frau Beispiel schuldet 4711 Euro", "Herr Muster zahlte 815 Euro"


def partial(sentence):
    """What Docling returns for a document it read in part: one block, and an error that repeats text."""
    return fake_docling(FakeResult(FakeDocument([Item("text", "Seite eins war lesbar.")]), status="partial_success",
                                   errors=[type("E", (), {"error_message": f"page 2 failed near: {sentence}"})()]))


def process(root, retrieval, sentence):
    return service.process(context(root, "alpha"), retrieval.retrieval_id, authority=AUTHORITY,
                           extraction=ExtractionConfig(), chunking=ChunkConfig(), docling=partial(sentence))


def block(root, retrieval, *, delete):
    knowledge = KnowledgeStore(context(root, "alpha"), AUTHORITY)
    knowledge.prepare_text(retrieval.sha256, actor="tester")
    [version] = knowledge.text_versions_of(retrieval.sha256)
    knowledge.block("text_version", version["id"], reason="privacy", actor="tester", delete=delete)
    assert retrieval.sha256 in context(root, "alpha").blocked_originals()


@pytest.fixture
def two(root):  # noqa: F811
    """Two originals with a partial index and a warning each; ``blocked`` is blocked by the test."""
    blocked = store(root, "alpha", BLOCKED_PDF, name="gesperrt.pdf", content_type="application/pdf")
    shown = store(root, "alpha", OPEN_PDF, name="offen.pdf", content_type="application/pdf")
    return blocked, shown


@pytest.mark.parametrize("delete", [False, True], ids=["blocked", "deleted"])
@pytest.mark.parametrize("as_json", [False, True], ids=["text", "json"])
def test_the_status_shows_no_warning_of_a_blocked_original_and_those_of_the_others(root, two, capsys, delete,  # noqa: F811
                                                                                 as_json):
    blocked, shown = two
    first, second = process(root, blocked, SECRET), process(root, shown, HARMLESS)
    assert first.status == second.status == "indexed"
    assert any(SECRET in w for w in first.warnings) and any(HARMLESS in w for w in second.warnings)
    code, before = run(root, "status", *(["--json"] if as_json else []), workspace="alpha", capsys=capsys)
    assert code == 0 and SECRET in before and HARMLESS in before          # nothing is blocked yet: both are shown

    block(root, blocked, delete=delete)
    code, after = run(root, "status", *(["--json"] if as_json else []), workspace="alpha", capsys=capsys)
    assert code == 0
    assert SECRET not in after, "the status shows a warning of a blocked original"
    assert HARMLESS in after, "the warning of an original that may be shown is gone"
    if delete:
        # Paket 11 (#207, owner approval of 19.12.2026): the deletion of a text version takes its original out of
        # the document index, so it is no longer listed at all (nothing of it is left to withhold)
        assert blocked.sha256[:16] not in after
    else:
        assert service.WARNINGS_WITHHELD in after                          # said, not silently left out
        assert blocked.sha256[:16] in after                                # the document itself is still listed

    code, rebuilt = run(root, "rebuild-index", workspace="alpha", capsys=capsys)   # the index keeps the row
    code, later = run(root, "status", *(["--json"] if as_json else []), workspace="alpha", capsys=capsys)
    assert SECRET not in rebuilt and SECRET not in later and HARMLESS in later


def test_the_status_report_itself_withholds_the_warnings_for_every_caller(root, two):  # noqa: F811
    blocked, shown = two
    process(root, blocked, SECRET), process(root, shown, HARMLESS)
    block(root, blocked, delete=False)
    report = service.status(context(root, "alpha"), authority=AUTHORITY)
    detail = {d["sha256"]: d for d in report["documents_detail"]}
    assert SECRET not in json.dumps(report), "the status report carries a warning of a blocked original"
    assert detail[blocked.sha256]["warnings"] == [service.WARNINGS_WITHHELD]
    assert detail[blocked.sha256]["status"] == "partial" and detail[blocked.sha256]["chunk_count"] == 1
    assert any(HARMLESS in w for w in detail[shown.sha256]["warnings"])
    assert [s["sha256"] for s in report["stale_or_not_permitted"]] == [blocked.sha256]


@pytest.mark.parametrize("delete", [False, True], ids=["blocked", "deleted"])
@pytest.mark.parametrize("as_json", [False, True], ids=["text", "json"])
def test_processing_shows_no_warning_of_a_blocked_original(root, two, capsys, monkeypatch, delete, as_json):  # noqa: F811
    blocked, shown = two
    block(root, blocked, delete=delete)                                    # blocked before it was ever indexed
    monkeypatch.setattr(documents_cli, "DOCLING", partial(SECRET))
    _, out = run(root, "process", blocked.retrieval_id, *(["--json"] if as_json else []), workspace="alpha",
                 capsys=capsys)
    assert SECRET not in out, "processing shows a warning of a blocked original"
    # Paket 11 (#207, owner approval of 19.12.2026, decision 8): a blocked or deleted original is not processed at
    # all; the refusal is said, and nothing of it is extracted, so there is no warning to withhold
    assert "REFUSED" in out.upper() and service.BLOCKED_HERE in out

    monkeypatch.setattr(documents_cli, "DOCLING", partial(HARMLESS))
    code, out = run(root, "process", shown.retrieval_id, *(["--json"] if as_json else []), workspace="alpha",
                    capsys=capsys)
    assert code == 0 and HARMLESS in out, "the warning of an original that may be shown is gone"


def test_the_outcome_of_processing_carries_no_warning_of_a_blocked_original(root, two):  # noqa: F811
    blocked, shown = two
    block(root, blocked, delete=False)
    outcome = process(root, blocked, SECRET)
    assert SECRET not in json.dumps(outcome.__dict__), "the outcome carries a warning of a blocked original"
    # Paket 11 (#207, owner approval of 19.12.2026, decision 8): refused before anything is extracted
    assert outcome.status == "refused" and outcome.warnings == [] and outcome.message == service.BLOCKED_HERE
    allowed = process(root, shown, HARMLESS)
    assert any(HARMLESS in w for w in allowed.warnings) and HARMLESS in allowed.message


# -- after the independent review of d5ed4ec: the ways that no test held ---------------------------------------------

def failing(sentence):
    """A run of Docling that ends with an error whose text repeats text: no index, the reason is the outcome."""
    return fake_docling(error=RuntimeError(f"cannot read near: {sentence}"))


@pytest.mark.parametrize("as_json", [False, True], ids=["text", "json"])
def test_a_failed_run_shows_no_warning_of_a_blocked_original(root, two, capsys, monkeypatch, as_json):  # noqa: F811
    blocked, shown = two
    block(root, blocked, delete=False)
    monkeypatch.setattr(documents_cli, "DOCLING", failing(SECRET))
    code, out = run(root, "process", blocked.retrieval_id, *(["--json"] if as_json else []), workspace="alpha",
                    capsys=capsys)
    # Paket 11 (#207, owner approval of 19.12.2026, decision 8): refused before the run, so it cannot fail
    assert code == 4 and "REFUSED" in out.upper()
    assert SECRET not in out, "the message of a failed run shows a warning of a blocked original"
    assert service.BLOCKED_HERE in out
    monkeypatch.setattr(documents_cli, "DOCLING", failing(HARMLESS))
    code, out = run(root, "process", shown.retrieval_id, *(["--json"] if as_json else []), workspace="alpha",
                    capsys=capsys)
    assert code == 4 and HARMLESS in out, "the reason of a failed run of an original that may be shown is gone"


def test_the_outcome_of_a_failed_run_carries_no_warning_of_a_blocked_original(root, two):  # noqa: F811
    blocked, _ = two
    block(root, blocked, delete=False)
    outcome = service.process(context(root, "alpha"), blocked.retrieval_id, authority=AUTHORITY,
                              extraction=ExtractionConfig(), chunking=ChunkConfig(), docling=failing(SECRET))
    # Paket 11 (#207, owner approval of 19.12.2026, decision 8): refused before the run, nothing kept of it
    assert outcome.status == "refused" and SECRET not in json.dumps(outcome.__dict__)
    assert outcome.warnings == [] and outcome.message == service.BLOCKED_HERE
    assert context(root, "alpha").document_index().aborted(blocked.sha256) is None


def _no_table(path):
    """Block data that opens but cannot be read: a knowledge database without its ``blocks`` table."""
    import sqlite3
    db = sqlite3.connect(path)
    try:
        db.execute("CREATE TABLE IF NOT EXISTS text_versions (id INTEGER PRIMARY KEY, original_sha256 TEXT)")
        db.execute("DROP TABLE IF EXISTS blocks")
        db.execute("PRAGMA user_version = 1")
        db.commit()
    finally:
        db.close()


DAMAGE = {"damaged": lambda path: path.write_bytes(b"this is no database " * 300),
          "directory": lambda path: (path.unlink(missing_ok=True), path.mkdir()),
          "no-table": _no_table}


@pytest.mark.parametrize("damage", sorted(DAMAGE))
@pytest.mark.parametrize("where", ["own", "public"])
@pytest.mark.parametrize("docling", [partial, failing], ids=["indexed", "failed"])
def test_blocks_that_cannot_be_read_withhold_the_warnings(root, two, docling, where, damage):  # noqa: F811
    """The block data itself cannot be read when the outcome is made (the workspace's own or the public area's:
    a damaged file, a directory in its place, a database without the table): no warning is shown. The data is
    damaged while the original is extracted, so the run is not refused before."""
    _, shown = two
    ctx, inner = context(root, "alpha"), docling(SECRET)
    path = (ctx.directory if where == "own" else ctx.root) / blocks.KNOWLEDGE_DATABASE

    def damaging(fmt, config):
        converter = inner(fmt, config)

        class Damaging:
            def convert(self, source, **kwargs):
                DAMAGE[damage](path)
                return converter.convert(source, **kwargs)
        return Damaging()
    outcome = service.process(ctx, shown.retrieval_id, authority=AUTHORITY,
                              extraction=ExtractionConfig(), chunking=ChunkConfig(), docling=damaging)
    with pytest.raises(StoreError):                 # the fault is real: both readings of the blocks fail on it
        context(root, "alpha").original_blocked(shown.sha256)
    with pytest.raises(StoreError):
        context(root, "alpha").blocked_originals()
    assert SECRET not in json.dumps(outcome.__dict__), "warnings are shown although the blocks could not be read"
    assert outcome.warnings == [service.WARNINGS_WITHHELD]


def test_a_block_set_while_the_original_is_extracted_withholds_the_warnings(root, two):  # noqa: F811
    """The blocks are read when the outcome is made, not when the run begins."""
    blocked, _ = two
    inner = partial(SECRET)

    def docling(fmt, config):
        converter = inner(fmt, config)

        class Blocking:
            def convert(self, source, **kwargs):
                block(root, blocked, delete=False)
                return converter.convert(source, **kwargs)
        return Blocking()
    outcome = service.process(context(root, "alpha"), blocked.retrieval_id, authority=AUTHORITY,
                              extraction=ExtractionConfig(), chunking=ChunkConfig(), docling=docling)
    assert outcome.status == "indexed" and SECRET not in json.dumps(outcome.__dict__)


def test_the_index_keeps_the_warnings_and_no_warnings_stay_no_warnings(root, two):  # noqa: F811
    """Only what is shown changes: the row of the index is written as before; an extraction without warnings of a
    blocked original gets no note."""
    blocked, shown = two
    # Paket 11 (#207, owner approval of 19.12.2026, decision 8): a blocked original is no longer processed, so
    # the row is written before the block, and the extraction without warnings is blocked while it runs (a block
    # alone does not stop the run it meets)
    process(root, blocked, SECRET)
    block(root, blocked, delete=False)
    [row] = context(root, "alpha").document_index().documents()
    assert any(SECRET in w for w in row["warnings"]) and row["status"] == "partial"
    inner = fake_docling()

    def blocking(fmt, config):
        converter = inner(fmt, config)

        class Blocking:
            def convert(self, source, **kwargs):
                block(root, shown, delete=False)
                return converter.convert(source, **kwargs)
        return Blocking()
    clean = service.process(context(root, "alpha"), shown.retrieval_id, authority=AUTHORITY, force=True,
                            extraction=ExtractionConfig(), chunking=ChunkConfig(), docling=blocking)
    assert shown.sha256 in context(root, "alpha").blocked_originals()
    assert clean.status == "indexed" and clean.warnings == [] and clean.message == ""


def test_the_status_withholds_the_warnings_of_an_original_that_may_no_longer_be_shown(root, capsys):  # noqa: F811
    """Not blocked, but its rules do not permit referring to it: the decision of the search, as for ``STALE``."""
    quiet = SourceRestrictions("open-source-research", frozenset(PRIVATE_FILE_OPERATIONS - {Operation.REFERENCE}))
    original = store(root, "alpha", BLOCKED_PDF, name="still.pdf", content_type="application/pdf", restrictions=quiet)
    assert process(root, original, SECRET).status == "indexed"
    assert original.sha256 not in context(root, "alpha").blocked_originals()
    code, out = run(root, "status", workspace="alpha", capsys=capsys)
    assert code == 0 and SECRET not in out and service.WARNINGS_WITHHELD in out
