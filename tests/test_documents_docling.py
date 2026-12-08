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
from open_intelligence.documents.extract import ExtractionConfig, _docling_here, docling_version, extract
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


@pytest.fixture
def in_store(tmp_path):
    """K3a, F6: Docling runs only in a store (its staging, K1 R12); a test store of its own."""
    from open_intelligence.data.scope import WorkspaceRegistry
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("docling", actor="tester", purpose="open-source-research", protection="standard")
    return ExtractionConfig(store=str(root))


def test_real_pdf_headings_table_and_pages(in_store):
    result = extract((FIXTURES / "sample-report.pdf").read_bytes(), "application/pdf", "sample-report.pdf",
                     config=in_store)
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


def test_real_docx_headings_and_table(in_store):
    result = extract((FIXTURES / "sample-report.docx").read_bytes(), None, "sample-report.docx", config=in_store)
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
def test_real_pdf_text_is_complete_in_order_on_its_page_and_whole_in_the_chunks(name, running_heads, in_store):
    """What citing needs from a PDF, whatever way a Docling version cuts the blocks: the blocks carry the text
    of the pages completely, once, in reading order and on the page they name; words are whole; the chunks
    carry the blocks in the same order. The number of blocks and their kinds are not fixed.

    The comparison (``reading_order.reading_faults``) walks through the page text of pdftotext with one cursor;
    ``test_reading_order.py`` shows that passages in another order, twice, missing or on a wrong page fail."""
    path = FIXTURES / name
    result = extract(path.read_bytes(), "application/pdf", name, config=in_store)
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


def test_real_pdf_words_split_by_a_soft_hyphen_are_whole_and_the_running_head_is_left_out(in_store):
    result = extract((FIXTURES / "hyphenated-pages.pdf").read_bytes(), "application/pdf", "hyphenated-pages.pdf",
                     config=in_store)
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


# -- K1, work package 7: Office formats, also broken ones (examination in Anhang D) ----------------

WORD = "GEHEIMWORT-K1-PROBE"


def _office(fmt: str) -> bytes:
    import io
    target = io.BytesIO()
    if fmt == "docx":
        from docx import Document
        document = Document()
        document.add_heading("Vermerk", 1)
        document.add_paragraph(f"Vertraulicher Absatz {WORD}.")
        document.save(target)
    elif fmt == "xlsx":
        from openpyxl import Workbook
        book = Workbook()
        book.active["A1"], book.active["B1"] = "Posten", WORD
        book.save(target)
    else:
        from pptx import Presentation
        deck = Presentation()
        slide = deck.slides.add_slide(deck.slide_layouts[1])
        slide.shapes.title.text, slide.placeholders[1].text = "Folie", f"Punkt {WORD}"
        deck.save(target)
    return target.getvalue()


def _broken(data: bytes, how: str) -> bytes:
    import io
    import zipfile
    if how == "truncated":
        return data[:len(data) // 2]
    if how == "bad xml":   # the part with the text is no XML any more; the word stands in it as a tag name
        source, target = zipfile.ZipFile(io.BytesIO(data)), io.BytesIO()
        with zipfile.ZipFile(target, "w") as out:
            for item in source.infolist():
                body = source.read(item.filename)
                if item.filename in ("word/document.xml", "xl/worksheets/sheet1.xml", "ppt/slides/slide1.xml"):
                    body = body[:len(body) // 2] + f"<{WORD} kaputt".encode()
                out.writestr(item, body)
        return target.getvalue()
    return data


@pytest.mark.parametrize("fmt", ["docx", "xlsx", "pptx"])
@pytest.mark.parametrize("how", ["whole", "truncated", "bad xml"])
def test_office_files_are_read_offline_without_files_elsewhere_and_errors_name_no_content(fmt, how, tmp_path,
                                                                                         monkeypatch, capfd, in_store):
    """No connection (the fixture of this module), nothing new in the temporary directory, and what a failed
    conversion reports (warnings of the extraction, and what Docling prints) holds nothing of the document.

    K3a F6: Docling runs in its protected child, where the patches of this test do not reach. So the rules of K1
    are checked here as **behaviour of the program code**: Docling's code is run in this process
    (``_docling_here``, exactly what the child runs) under the fixture and the watched temporary directory, as
    before F6. That is no proof of an isolation of the child: what the system itself refuses (macOS: network and
    writing outside its folder; Linux: neither) is tested apart, in ``test_k3a_docling_limits``
    (``test_the_child_can_neither_connect_nor_write_outside_its_folder``, an expected failure under Linux).
    Then the same file goes the product's way, through the protected child in a store: nothing of the document
    in what it reports, nothing left in the store."""
    import tempfile
    data = _broken(_office(fmt), how)                  # made before the temporary directory is watched
    watched = tmp_path / "tmp"
    watched.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(watched))
    monkeypatch.setenv("TMPDIR", str(watched))
    result = _docling_here(data, fmt, f"vermerk.{fmt}", ExtractionConfig(), None)   # Docling's code, in this process
    printed = capfd.readouterr()
    assert list(watched.iterdir()) == [], "a file was left in the temporary directory"
    assert not any(WORD in warning for warning in result.warnings)
    assert WORD not in printed.out and WORD not in printed.err
    if how == "whole":
        assert result.status == "ok" and any(WORD in block.text for block in result.blocks)
    else:
        assert result.status in ("failed", "unsupported", "partial") and not any(WORD in b.text for b in result.blocks)
    protected = extract(data, None, name=f"vermerk.{fmt}", config=in_store)   # the product's way: the child
    printed = capfd.readouterr()
    assert not any(WORD in warning for warning in protected.warnings)
    assert WORD not in printed.out and WORD not in printed.err
    assert list(watched.iterdir()) == []
    staging = Path(in_store.store) / "ausgaben"
    assert not staging.is_dir() or [p for p in staging.iterdir() if p.is_dir()] == [], "the child's folder was left"
    if how == "whole":
        assert protected.status == "ok" and [b.text for b in protected.blocks] == [b.text for b in result.blocks]
    else:
        assert protected.status in ("failed", "unsupported", "partial")
        assert not any(WORD in b.text for b in protected.blocks)
