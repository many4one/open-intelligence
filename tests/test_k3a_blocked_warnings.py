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

from open_intelligence.cli_common import context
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
    assert service.WARNINGS_WITHHELD in after                              # said, not silently left out
    assert blocked.sha256[:16] in after                                    # the document itself is still listed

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
    assert service.WARNINGS_WITHHELD in out

    monkeypatch.setattr(documents_cli, "DOCLING", partial(HARMLESS))
    code, out = run(root, "process", shown.retrieval_id, *(["--json"] if as_json else []), workspace="alpha",
                    capsys=capsys)
    assert code == 0 and HARMLESS in out, "the warning of an original that may be shown is gone"


def test_the_outcome_of_processing_carries_no_warning_of_a_blocked_original(root, two):  # noqa: F811
    blocked, shown = two
    block(root, blocked, delete=False)
    outcome = process(root, blocked, SECRET)
    assert SECRET not in json.dumps(outcome.__dict__), "the outcome carries a warning of a blocked original"
    assert outcome.warnings == [service.WARNINGS_WITHHELD] and outcome.message == service.WARNINGS_WITHHELD
    allowed = process(root, shown, HARMLESS)
    assert any(HARMLESS in w for w in allowed.warnings) and HARMLESS in allowed.message
