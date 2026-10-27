"""Real CPU-only Docling run on the committed PDF and DOCX fixtures.

Runs only where the optional ``documents`` group is installed and local models are
configured (``OI_DOCLING_ARTIFACTS``); the Docling CI workflow does that. Elsewhere the
tests are skipped. No network access is allowed during conversion.
"""

import os
from pathlib import Path
import socket

import pytest

from open_intelligence.documents.chunking import ChunkConfig, chunk
from open_intelligence.documents.extract import ExtractionConfig, docling_version, extract

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures/documents"
pytestmark = pytest.mark.skipif(not docling_version() or not os.environ.get("OI_DOCLING_ARTIFACTS"),
                                reason="Docling (group 'documents') and local models (OI_DOCLING_ARTIFACTS) needed")


def block_connections(monkeypatch, message):
    """Creating a socket is harmless (libraries probe IPv6 at import); connecting or
    resolving names is what would reach the network."""
    def refuse(*args, **kwargs):
        pytest.fail(message)
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    block_connections(monkeypatch, "Docling tried to open a network connection")


def test_real_pdf_headings_table_and_pages():
    result = extract((FIXTURES / "sample-report.pdf").read_bytes(), "application/pdf", "sample-report.pdf")
    assert result.engine == "docling" and result.status == "ok", result.warnings
    assert result.pages == 2 and result.byte_basis == "none"
    headings = [b.text for b in result.blocks if b.kind == "heading"]
    assert any("Shareholders" in h for h in headings) and any("Ownership" in h for h in headings)
    tables = [b for b in result.blocks if b.kind == "table"]
    assert tables and tables[0].page == 2
    assert any("Mueller Beteiligungen GmbH" in " ".join(row) for row in tables[0].rows)
    text = " ".join(b.text for b in result.blocks)
    assert "12 million euro" in text and "main risk" in text
    chunks = chunk(result.blocks, source_sha256="0" * 64, config=ChunkConfig(), processing_digest="real")
    assert any(c.kinds == ("table",) and 2 in c.pages for c in chunks)


def test_real_docx_headings_and_table():
    result = extract((FIXTURES / "sample-report.docx").read_bytes(), None, "sample-report.docx")
    assert result.engine == "docling" and result.status == "ok", result.warnings
    assert result.pages is None   # a DOCX has no pages
    headings = [(b.text, b.level) for b in result.blocks if b.kind == "heading"]
    assert [h for h, _ in headings][:3] == ["Annual Report 2025", "Business Overview", "Shareholders"]
    (table,) = [b for b in result.blocks if b.kind == "table"]
    assert table.rows[0] == ("Shareholder", "Share") and len(table.rows) == 3


def test_ocr_is_off_unless_requested():
    assert ExtractionConfig().ocr is False
