"""Real CPU-only Docling run on the committed PDF and DOCX fixtures.

Runs only where the optional ``documents`` group is installed and local models are
configured (``OI_DOCLING_ARTIFACTS``); the Docling CI workflow does that. Elsewhere the
tests are skipped. No network access is allowed during conversion.
"""

import os
from pathlib import Path
import re
import shutil
import socket
import subprocess

import pytest

from open_intelligence.documents.chunking import ChunkConfig, chunk
from open_intelligence.documents.extract import ExtractionConfig, docling_version, extract
from reading_order import carried_in_order, pieces, reading_faults, squeeze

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


def _page_texts(path):
    done = subprocess.run(["pdftotext", "-raw", str(path), "-"], capture_output=True, timeout=60, check=True)
    return done.stdout.decode("utf-8").split("\f")[:-1]


@pytest.mark.skipif(not shutil.which("pdftotext"), reason="pdftotext (poppler) reads the pages independently")
@pytest.mark.parametrize("name, running_heads", [
    ("sample-report.pdf", {}),
    ("hyphenated-pages.pdf", {1: "Report 99/1 \u2013 1 \u2013 Example Parliament",
                              2: "Example Parliament \u2013 2 \u2013 Report 99/1"}),
])
def test_real_pdf_text_is_complete_in_order_on_its_page_and_whole_in_the_chunks(name, running_heads):
    """What citing needs from a PDF, whatever way a Docling version cuts the blocks: the blocks carry the text
    of the pages completely, once, in reading order and on the page they name; words are whole; the chunks
    carry the blocks in the same order. The number of blocks and their kinds are not fixed.

    The comparison (``reading_order.reading_faults``) walks through the page text of pdftotext with one cursor;
    ``test_reading_order.py`` shows that passages in another order, twice, missing or on a wrong page fail."""
    path = FIXTURES / name
    result = extract(path.read_bytes(), "application/pdf", name)
    assert result.status == "ok", result.warnings
    pages = _page_texts(path)
    assert result.pages == len(pages)
    for block in result.blocks:
        assert "\u00ad" not in block.text
        assert block.rows or block.text == " ".join(block.text.split())
    # 1. complete, once, in order, each block on the page it names (a paragraph may end on the next page)
    assert reading_faults(result.blocks, pages, running_heads) == []
    # 2. the chunks carry every block that is not a heading once and in the same order, at the positions they
    #    name, with pages and headings that their blocks have
    chunks = chunk(result.blocks, source_sha256="0" * 64, config=ChunkConfig(), processing_digest="real")
    assert [c.sequence for c in chunks] == list(range(len(chunks)))
    extracted_text = "\n".join(b.text for b in result.blocks)
    starts = [c.text_start for c in chunks if c.text_start is not None]
    assert starts == sorted(starts) and len(set(starts)) == len(starts)
    for piece in chunks:
        if piece.text_start is not None:
            assert extracted_text[piece.text_start:piece.text_end] == piece.text
        assert all(any(h == b.text for b in result.blocks if b.kind == "heading") for h in piece.headings)
    body = [text for b in result.blocks if b.kind != "heading" for text in pieces(b)]
    assert carried_in_order(body, "".join(squeeze(c.text) for c in chunks)) == []
    texts, pages_carried, at, offset = [squeeze(c.text) for c in chunks], [set() for _ in chunks], 0, 0
    for block in result.blocks:   # each block lies in one chunk, found by walking through the chunks in order
        for text in ([] if block.kind == "heading" else pieces(block)):
            while at < len(chunks) and texts[at].find(squeeze(text), offset) < 0:
                at, offset = at + 1, 0
            assert at < len(chunks), f"{text[:50]!r} is in no chunk at its place"
            offset = texts[at].find(squeeze(text), offset) + len(squeeze(text))
            pages_carried[at].add(block.page)
    for piece, carried in zip(chunks, pages_carried, strict=True):   # a chunk names exactly the pages of its blocks
        assert set(piece.pages) == carried, (piece.sequence, piece.pages, carried)


def test_real_pdf_words_split_by_a_soft_hyphen_are_whole_and_the_running_head_is_left_out():
    result = extract((FIXTURES / "hyphenated-pages.pdf").read_bytes(), "application/pdf", "hyphenated-pages.pdf")
    text = " ".join(b.text for b in result.blocks)
    for word in ("compelling reasons", "the parliament once", "The services were", "were represented by the", "construction project"):
        assert word in text, word
    assert "Report 99/1" not in text and "Example Parliament" not in text
    assert not any(re.fullmatch(r"\W*\d\W*", b.text) for b in result.blocks)   # no page number as a block
    headings = [(b.text, b.page) for b in result.blocks if b.kind == "heading"]
    assert headings == [("Budget Oversight Report", 1), ("1 Legal Basis", 1), ("2 Meetings", 1), ("3 Findings", 2)]
    # the paragraph that continues on page 2 is found from its first page, and its end is not lost
    assert "answered the questions of the members on the budget of the coming year in detail." in text
    chunks = chunk(result.blocks, source_sha256="0" * 64, config=ChunkConfig(), processing_digest="real")
    assert [c.pages for c in chunks if "3 Findings" in c.headings] == [(2,)]


def test_ocr_is_off_unless_requested():
    assert ExtractionConfig().ocr is False
