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


def _squeeze(text):
    """Text without whitespace, hyphens, dashes and quotation marks: Docling replaces typographic characters by
    plain ones and joins lines, pdftotext keeps both. What remains must be equal."""
    return re.sub(r"[\s\u00ad\-\u2010-\u2015\u2212\"'\u2018-\u201f]", "", text)


def _page_texts(path):
    done = subprocess.run(["pdftotext", "-raw", str(path), "-"], capture_output=True, timeout=60, check=True)
    return [_squeeze(page) for page in done.stdout.decode("utf-8").split("\f")[:-1]]


@pytest.mark.skipif(not shutil.which("pdftotext"), reason="pdftotext (poppler) reads the pages independently")
@pytest.mark.parametrize("name, running_head", [
    ("sample-report.pdf", ()),
    ("hyphenated-pages.pdf", ("Report 99/1 \u2013 1 \u2013 Example Parliament", "Example Parliament \u2013 2 \u2013 Report 99/1")),
])
def test_real_pdf_text_is_complete_on_its_page_and_whole_in_the_chunks(name, running_head):
    """What citing needs from a PDF, whatever way a Docling version cuts the blocks: no text of a page is lost
    or doubled, a block lies on the page it names, words are whole, and the chunks carry exactly the blocks.
    The number of blocks and their kinds are not fixed."""
    path = FIXTURES / name
    result = extract(path.read_bytes(), "application/pdf", name)
    assert result.status == "ok", result.warnings
    pages = _page_texts(path)
    assert result.pages == len(pages)
    pieces = {n: [] for n in range(1, len(pages) + 1)}
    for block in result.blocks:
        assert "\u00ad" not in block.text
        assert block.rows or block.text == " ".join(block.text.split())
        assert block.page in pieces
        for piece in ([cell for row in block.rows for cell in row if cell] if block.rows else [block.text]):
            pieces[block.page].append(_squeeze(piece))
    # 1. nothing invented, nothing on a wrong page: a block is on its page; only a paragraph that continues
    #    over the page break may end on the next page (a block names its first page only: known limit)
    for number, texts in pieces.items():
        following = pages[number] if number < len(pages) else ""
        for text in texts:
            if text in pages[number - 1]:
                continue
            cut = next((n for n in range(len(text), 0, -1) if pages[number - 1].endswith(text[:n])), 0)
            assert cut and text[cut:] in following, f"page {number}: {text[:80]!r} is not on its page"
    # 2. nothing lost and nothing doubled: all blocks together are the text of the pages without the running head
    expected = "".join(pages)
    for part in running_head:
        assert _squeeze(part) in expected
        expected = expected.replace(_squeeze(part), "", 1)
    carried = "".join(text for number in pieces for text in pieces[number])
    assert sorted(carried) == sorted(expected), "the blocks do not carry exactly the text of the pages"
    assert len({b.text for b in result.blocks if len(b.text) >= 20}) == sum(1 for b in result.blocks if len(b.text) >= 20)
    # 3. the chunks carry every block once, with the pages and headings of their blocks
    chunks = chunk(result.blocks, source_sha256="0" * 64, config=ChunkConfig(), processing_digest="real")
    extracted_text = "\n".join(b.text for b in result.blocks)
    for piece in chunks:
        if piece.text_start is not None:
            assert extracted_text[piece.text_start:piece.text_end] == piece.text
        assert set(piece.pages) <= {b.page for b in result.blocks if _squeeze(b.text)[:40] in _squeeze(piece.text)
                                    or b.kind == "table"}
        assert all(any(h == b.text for b in result.blocks if b.kind == "heading") for h in piece.headings)
    body = [b for b in result.blocks if b.kind != "heading"]
    in_chunks = "".join(_squeeze(c.text) for c in chunks)
    assert all(_squeeze(cell) in in_chunks for b in body for cell in ([c for r in b.rows for c in r] if b.rows else [b.text]))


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
