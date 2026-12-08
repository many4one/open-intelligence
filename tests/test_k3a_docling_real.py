"""K3a (#198), finding F6, with the real Docling: it runs in its protected child (macOS ``sandbox-exec``, Linux
seccomp), gives there exactly the blocks it gives in a process of its own, and a real run past a limit is ended
and leaves nothing in the store.

Runs only where the optional ``documents`` group is installed and local models are configured
(``OI_DOCLING_ARTIFACTS``): in the Docling workflow of the CI (Linux) and on a Mac with its own environment.
Elsewhere skipped, and a skipped test proves nothing. The stand-in tests of every limit are in
``test_k3a_docling_limits``."""

import os
from pathlib import Path

import pytest

from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.documents import docling_run, extract as extract_module, source_text
from open_intelligence.documents.extract import ExtractionConfig, docling_version, extract

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures/documents"
pytestmark = pytest.mark.skipif(not docling_version() or not os.environ.get("OI_DOCLING_ARTIFACTS"),
                                reason="Docling (group 'documents') and local models (OI_DOCLING_ARTIFACTS) needed")


def blocks(result):
    return [(b.kind, b.text, b.level, b.page, b.rows) for b in result.blocks]


@pytest.fixture
def store(tmp_path):
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("alpha", actor="tester", purpose="open-source-research", protection="standard")
    return root


def left(store: Path) -> list[str]:
    folder = store / "ausgaben"
    return sorted(p.name for p in folder.iterdir()) if folder.is_dir() else []


@pytest.mark.parametrize("name", ["sample-report.pdf", "sample-report.docx", "hyphenated-pages.pdf"])
def test_real_docling_gives_the_same_blocks_in_its_protected_child_as_in_a_process_of_its_own(name, store):
    data, fmt = (FIXTURES / name).read_bytes(), name.rsplit(".", 1)[1]
    protected = extract(data, None, name, config=ExtractionConfig(store=str(store)))
    assert protected.aborted is None and protected.status == "ok", protected.warnings
    assert source_text.protection_level() in (source_text.MACOS_SANDBOX, source_text.LINUX_SECCOMP)
    here = extract_module._docling_here(data, fmt, name, ExtractionConfig(
        docling_artifacts=os.environ["OI_DOCLING_ARTIFACTS"], device="cpu", threads=docling_run.THREADS), None)
    assert blocks(protected) == blocks(here) and protected.pages == here.pages and protected.blocks
    assert protected.engine_version == docling_version() and protected.device == ("cpu" if fmt == "pdf" else None)
    assert left(store) == []


def test_real_docling_past_a_small_memory_budget_is_ended_and_leaves_nothing(store, monkeypatch):
    """The watch ends it after it passed the budget (no hard limit); nothing of the run is used."""
    monkeypatch.setattr(docling_run, "MEMORY_BUDGET_BYTES", 200 * 1024 * 1024)
    result = extract((FIXTURES / "sample-report.pdf").read_bytes(), None, "sample-report.pdf",
                     config=ExtractionConfig(store=str(store)))
    assert result.aborted == {"code": "memory_budget", "number": 200} and result.blocks == []
    assert left(store) == []


def test_real_docling_past_its_time_limit_is_ended_and_leaves_nothing(store, monkeypatch):
    monkeypatch.setattr(docling_run, "TIME_LIMIT_SECONDS", 0.5)
    result = extract((FIXTURES / "sample-report.pdf").read_bytes(), None, "sample-report.pdf",
                     config=ExtractionConfig(store=str(store)))
    assert result.aborted == {"code": "time_limit", "number": 0.5} and result.blocks == []
    assert left(store) == []
