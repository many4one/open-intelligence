"""Document extraction, chunking and full-text search, including scope isolation and
authorization. Docling is replaced by a small fake converter here; the real CPU-only
Docling run is ``tests/test_documents_docling.py`` (separate CI workflow)."""

from dataclasses import dataclass, field
from hashlib import sha256
import json
import socket
import sqlite3
import shutil
import zipfile
import io

import pytest

from open_intelligence.acquisition import sources
from open_intelligence.acquisition.common import LOCAL_FILE, private_file_restrictions, public_restrictions
from open_intelligence.cli_common import context
from open_intelligence.core.foundation import Operation, SourceRestrictions
from open_intelligence.data.original_store import OperatorAuthority, OriginalRecord
from open_intelligence.data.scope import ScopeError, WorkspaceRegistry
from open_intelligence.documents import cli as documents_cli, service
from open_intelligence.documents.chunking import ChunkConfig, chunk
from open_intelligence.documents.extract import Block, ExtractionConfig, default_converter, detect_format, extract
from open_intelligence.documents.index import DocumentIndex, QueryError, fts_query

AUTHORITY = OperatorAuthority("tester", "open-source-research",
                              frozenset({Operation.READ, Operation.PERSIST, Operation.DELETE, Operation.PROCESS,
                                         Operation.REFERENCE}), "test")
HTML = """<html><head><title>x</title><script>var secret = "hidden";</script></head><body>
<h1>Annual Report 2025</h1><p>Example Holding AG reported revenue of 12 million euro.</p>
<h2>Shareholders</h2><p>Mueller Beteiligungen GmbH holds 40 percent of the shares.</p>
<table><tr><th>Shareholder</th><th>Share</th></tr><tr><td>Mueller Beteiligungen GmbH</td><td>40 %</td></tr>
<tr><td>Schmidt Invest AG</td><td>60 %</td></tr></table>
<h2>Risks</h2><p>Interest rate changes remain the main risk.</p></body></html>""".encode()


# -- a fake Docling (same duck-typed surface as DoclingDocument / ConversionResult) ---------

@dataclass
class Box:
    """A bounding box as Docling gives it: ``t`` and ``b`` measured from ``coord_origin``."""
    t: float
    b: float
    coord_origin: str = "BOTTOMLEFT"


@dataclass
class Prov:
    page_no: int
    bbox: Box | None = None


@dataclass
class Page:
    height: float

    @property
    def size(self):
        return type("Size", (), {"height": self.height, "width": 595.0})()


@dataclass
class Cell:
    text: str


@dataclass
class Item:
    label: str
    text: str = ""
    page: int = 1
    level: int | None = None
    grid: list | None = None
    box: Box | None = None

    @property
    def prov(self):
        return [Prov(self.page, self.box)]

    @property
    def data(self):
        return type("Data", (), {"grid": [[Cell(c) for c in row] for row in self.grid]})() if self.grid else None


@dataclass
class FakeDocument:
    items: list
    pages: dict = field(default_factory=lambda: {1: None, 2: None})

    def iterate_items(self):
        return [(item, 1) for item in self.items]


@dataclass
class FakeResult:
    document: FakeDocument | None
    status: str = "success"
    errors: list = field(default_factory=list)


REPORT_ITEMS = [Item("title", "Annual Report 2025"), Item("section_header", "1 Business Overview", level=1),
                Item("text", "Example Holding AG reported revenue of 12 million euro in 2025."),
                Item("page_header", "Example Holding AG - confidential header"),
                Item("section_header", "2 Shareholders", level=1),
                Item("text", "Mueller Beteiligungen GmbH holds 40 percent of the shares."),
                Item("section_header", "3 Ownership Table", page=2, level=1),
                Item("caption", "Table 1: Shareholders", page=2),
                Item("table", page=2, grid=[["Shareholder", "Share"], ["Mueller Beteiligungen GmbH", "40 %"],
                                            ["Schmidt Invest AG", "60 %"]]),
                Item("text", "Interest rate changes remain the main risk.", page=2)]


def fake_docling(result=None, *, error=None, calls=None):
    class Converter:
        def convert(self, source, **kwargs):
            if calls is not None:
                calls.append(kwargs)
            if error:
                raise error
            return result or FakeResult(FakeDocument(list(REPORT_ITEMS)))
    return lambda fmt, config: Converter()


def docx_bytes():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", "<w:document/>")
    return buffer.getvalue()


# -- fixtures ------------------------------------------------------------------------------

@pytest.fixture
def root(tmp_path):
    root = tmp_path / "store"
    registry = WorkspaceRegistry(root)
    registry.create("alpha", actor="tester", purpose="open-source-research", protection="standard")
    registry.create("beta", actor="tester", purpose="open-source-research", protection="standard")
    return root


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
def no_network(monkeypatch):
    block_connections(monkeypatch, "document processing tried to reach the network")
    monkeypatch.setattr(documents_cli, "DOCLING", fake_docling())


def store(root, workspace, content, *, provider="sec", name="doc.html", content_type="text/html",
          restrictions=None):
    ctx = context(root, workspace)
    record = OriginalRecord(content, provider if workspace is None else LOCAL_FILE, "document", name,
                            f"https://example.test/{name}", f"https://example.test/{name}",
                            "2026-10-26T10:00:00+00:00", content_type, 200, {})
    default = public_restrictions() if workspace is None else private_file_restrictions()
    return ctx.originals().put(record, restrictions=restrictions or default, authority=AUTHORITY).retrieval


def run(root, *argv, workspace=None, capsys=None):
    args = list(argv) + ["--actor", "tester", "--store", str(root)] + (["--workspace", workspace] if workspace else [])
    code = documents_cli.main(args)
    out = capsys.readouterr().out if capsys else ""
    return code, out


def search(root, query, workspace=None, **kw):
    return service.search(context(root, workspace), query, authority=AUTHORITY, **kw)


def process(root, rid, workspace=None, **kw):
    return service.process(context(root, workspace), rid, authority=AUTHORITY, extraction=ExtractionConfig(),
                           chunking=ChunkConfig(), docling=fake_docling(), **kw)


# 1 / 2 -- PDF and DOCX through the Docling adapter --------------------------------------------

def test_pdf_extraction_keeps_headings_paragraphs_tables_and_pages():
    pdf = b"%PDF-1.4 synthetic"
    result = extract(pdf, "application/pdf", "report.pdf", docling=fake_docling())
    assert (result.format, result.engine, result.status, result.byte_basis, result.pages) == \
        ("pdf", "docling", "ok", "none", 2)
    kinds = [(b.kind, b.level, b.page) for b in result.blocks]
    assert kinds[0] == ("heading", 1, 1) and ("table", None, 2) in kinds and ("caption", None, 2) in kinds
    assert all("confidential header" not in b.text for b in result.blocks)  # page headers are not content
    table = next(b for b in result.blocks if b.kind == "table")
    assert table.rows[0] == ("Shareholder", "Share") and all(b.byte_range is None for b in result.blocks)


def _extracted(items):
    return extract(b"%PDF-1.4 synthetic", "application/pdf", "x.pdf",
                   docling=fake_docling(FakeResult(FakeDocument(items)))).blocks


def test_a_word_broken_by_a_soft_hyphen_at_a_line_end_is_whole_again():
    """Docling joins the lines of a block with a space and keeps the soft hyphen (U+00AD): the word would
    read "Grün\u00ad den" and be found by no search and no quote."""
    blocks = _extracted([
        Item("text", "aus zwingenden Grün\u00ad den des Geheimschutzes; die Wirt\u00ad\nschaftspläne"),
        Item("list_item", "der Haushaltsberatun\u00ad gen"),
        Item("section_header", "Haushaltsgrundsätzemodernisie\u00ad rungsgesetz", level=1),
        Item("table", grid=[["Dienst", "Stand"], ["BND", "vorzeitigen En\u00ad des der Wahlperiode"]]),
        Item("text", "Kosten\u00adstelle ohne Umbruch; Ende des Blocks mit Trennstrich: Abtei\u00ad")])
    assert [b.text for b in blocks[:3]] == ["aus zwingenden Gründen des Geheimschutzes; die Wirtschaftspläne",
                                           "der Haushaltsberatungen", "Haushaltsgrundsätzemodernisierungsgesetz"]
    assert blocks[3].rows[1] == ("BND", "vorzeitigen Endes der Wahlperiode") and "Endes" in blocks[3].text
    assert blocks[4].text == "Kostenstelle ohne Umbruch; Ende des Blocks mit Trennstrich: Abtei"
    assert not any("\u00ad" in b.text for b in blocks)


def test_a_real_hyphen_and_a_dash_stay_as_they_are():
    blocks = _extracted([Item("text", "Bund-Länder-Ausschuss - so der Bericht - und Ein- und Ausgaben")])
    assert blocks[0].text == "Bund-Länder-Ausschuss - so der Bericht - und Ein- und Ausgaben"


A4 = {n: Page(842.0) for n in range(1, 9)}
HEAD, FOOT, BODY = Box(t=778, b=769), Box(t=45, b=36), Box(t=500, b=491)   # as measured on Bundestag print 20/15000


def _around(number_item):
    """A paragraph that runs from page 5 to page 6, with ``number_item`` between its halves."""
    blocks = extract(b"%PDF-1.4 synthetic", "application/pdf", "x.pdf", docling=fake_docling(FakeResult(FakeDocument(
        [Item("text", "Der Absatz beginnt auf Seite fünf", page=5), number_item,
         Item("text", "und endet auf Seite sechs.", page=6)], pages=A4)))).blocks
    return [(b.text, b.page) for b in blocks]


WHOLE = [("Der Absatz beginnt auf Seite fünf", 5), ("und endet auf Seite sechs.", 6)]


@pytest.mark.parametrize("number", ["- 6 -", "\u2013 6 \u2013", "-12-", "\u2212 3 \u2212", "\u2014 1204 \u2014"])
@pytest.mark.parametrize("box", [HEAD, FOOT, Box(t=64, b=73, coord_origin="TOPLEFT"),
                                 Box(t=797, b=806, coord_origin="TOPLEFT")])
def test_a_page_number_between_dashes_in_the_margin_of_its_page_is_not_content(number, box):
    """A layout model may label the page number of the running head as text. It would stand in the middle of
    a paragraph that continues over the page, and add the next page to the chunk before it."""
    assert _around(Item("text", number, page=6, box=box)) == WHOLE


@pytest.mark.parametrize("box, why", [
    (BODY, "in the body of the page"),
    (Box(t=790, b=750), "reaches from the margin into the body"),
    (Box(t=100, b=60), "reaches from the body into the bottom margin"),
    (None, "Docling gives no box"),
    (Box(t=778, b=769, coord_origin="CENTER"), "unknown origin of the coordinates"),
    (Box(t=900, b=890), "box outside the page"),
    (Box(t=-5, b=-14), "box outside the page"),
])
def test_a_page_number_between_dashes_stays_wherever_its_place_is_not_surely_the_margin(box, why):
    """Content is never dropped on its wording alone: without a position, or with one that is not wholly in
    the top or bottom margin, the paragraph stays a block."""
    assert _around(Item("text", "- 6 -", page=6, box=box)) == [WHOLE[0], ("- 6 -", 6), WHOLE[1]], why


def test_a_page_number_stays_when_the_page_has_no_size():
    blocks = extract(b"%PDF-1.4 synthetic", "application/pdf", "x.pdf", docling=fake_docling(FakeResult(FakeDocument(
        [Item("text", "- 6 -", page=2, box=HEAD)])))).blocks   # pages without a size, as the other tests here
    assert [b.text for b in blocks] == ["- 6 -"]
    blocks = extract(b"%PDF-1.4 synthetic", "application/pdf", "x.pdf", docling=fake_docling(FakeResult(FakeDocument(
        [Item("text", "- 6 -", page=9, box=HEAD)], pages=A4)))).blocks   # a page the document does not list
    assert [b.text for b in blocks] == ["- 6 -"]


@pytest.mark.parametrize("text", ["- 6", "6 -", "6", "- 6 - Punkte", "- Kapitel 0414 -", "- 12345 -", "-5 °C bis -3 °C",
                                  "2 - 3"])
def test_text_in_the_margin_that_only_resembles_a_page_number_is_kept(text):
    blocks = _extracted_on_a4([Item("text", text, box=HEAD)])
    assert [b.text for b in blocks] == [text]


def test_a_page_number_in_the_margin_is_kept_as_heading_list_item_and_table_cell():
    blocks = _extracted_on_a4([Item("section_header", "- 6 -", level=1, box=HEAD), Item("list_item", "- 6 -", box=HEAD),
                               Item("table", grid=[["- 6 -", "x"]], box=HEAD)])
    assert [b.kind for b in blocks] == ["heading", "list_item", "table"] and blocks[2].rows == (("- 6 -", "x"),)


def _extracted_on_a4(items):
    return extract(b"%PDF-1.4 synthetic", "application/pdf", "x.pdf",
                   docling=fake_docling(FakeResult(FakeDocument(items, pages=A4)))).blocks


def test_docx_is_routed_to_docling_and_formats_are_detected():
    assert detect_format(docx_bytes(), None, "x.docx") == "docx"
    result = extract(docx_bytes(), None, "x.docx", docling=fake_docling())
    assert result.format == "docx" and result.engine == "docling" and result.blocks
    assert detect_format(b"%PDF-1.7", None) == "pdf"
    assert detect_format(b"PK\x03\x04garbage", None) == "unsupported"
    assert detect_format(b"\x89PNG\r\n\x1a\n\x00", "image/png") == "unsupported"
    assert detect_format(b'{"a": 1}', "application/json") == "json"
    assert detect_format(b'{"a": broken', "application/json") == "plain"


def test_without_docling_or_local_models_nothing_is_downloaded(monkeypatch):
    for name in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "OI_DOCLING_ARTIFACTS"):
        monkeypatch.delenv(name, raising=False)
    result = extract(b"%PDF-1.4", "application/pdf", "x.pdf")  # real default converter, no local models
    assert result.status == "unsupported" and result.engine == "docling"
    assert any("not installed" in w or "OI_DOCLING_ARTIFACTS" in w for w in result.warnings)
    import os
    assert os.environ["HF_HUB_OFFLINE"] == "1" and os.environ["TRANSFORMERS_OFFLINE"] == "1"


def test_pdf_needs_local_models_before_any_conversion(monkeypatch, tmp_path):
    import sys
    import types
    fake = types.ModuleType("docling")
    modules = {"docling": fake}
    for name, attrs in (("docling.datamodel", {}), ("docling.datamodel.base_models", {"InputFormat": types.SimpleNamespace(
            PDF="pdf", DOCX="docx", PPTX="pptx", XLSX="xlsx")}), ("docling.datamodel.pipeline_options",
            {"PdfPipelineOptions": lambda **kw: types.SimpleNamespace(**kw)}),
            ("docling.datamodel.accelerator_options", {
                "AcceleratorDevice": types.SimpleNamespace(CPU="cpu", MPS="mps"),
                "AcceleratorOptions": lambda **kw: kw}), ("docling.document_converter",
            {"DocumentConverter": lambda **kw: kw, "PdfFormatOption": lambda **kw: kw})):
        module = types.ModuleType(name)
        module.__dict__.update(attrs)
        modules[name] = module
    for name, module in modules.items():
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.delenv("OI_DOCLING_ARTIFACTS", raising=False)
    with pytest.raises(RuntimeError, match="OI_DOCLING_ARTIFACTS"):
        default_converter("pdf", ExtractionConfig())
    converter = default_converter("pdf", ExtractionConfig(docling_artifacts=str(tmp_path)))
    options = vars(converter["format_options"]["pdf"]["pipeline_options"])
    assert options["artifacts_path"] == str(tmp_path) and options["do_ocr"] is False
    assert options["enable_remote_services"] is False
    assert options["accelerator_options"]["device"] == "cpu" and options["accelerator_options"]["num_threads"] >= 1
    on_gpu = default_converter("pdf", ExtractionConfig(docling_artifacts=str(tmp_path), device="mps"))
    assert on_gpu["format_options"]["pdf"]["pipeline_options"].accelerator_options["device"] == "mps"
    assert default_converter("docx", ExtractionConfig())["format_options"] == {}  # DOCX needs no models


# 3 -- deterministic HTML / XML / text ------------------------------------------------------------

def test_html_structure_and_mapped_byte_ranges():
    result = extract(HTML, "text/html", "r.html")
    assert (result.engine, result.byte_basis, result.status) == ("deterministic-prepare", "mapped", "ok")
    headings = [(b.text, b.level) for b in result.blocks if b.kind == "heading"]
    assert headings == [("Annual Report 2025", 1), ("Shareholders", 2), ("Risks", 2)]
    (table,) = [b for b in result.blocks if b.kind == "table"]
    assert table.rows == (("Shareholder", "Share"), ("Mueller Beteiligungen GmbH", "40 %"), ("Schmidt Invest AG", "60 %"))
    assert all("hidden" not in b.text for b in result.blocks)  # scripts are not content
    for block in result.blocks:
        start, end = block.byte_range
        assert block.text.split(" | ")[0].split("\n")[0] in HTML[start:end].decode()


def test_xml_and_plain_text_use_the_existing_preparation():
    xml = b'<?xml version="1.0"?><root><name>Example AG</name><city>Berlin</city></root>'
    result = extract(xml, "application/xml")
    assert result.format == "xml" and [b.text for b in result.blocks] == ["Example AG", "Berlin"]
    text = extract("Zeile eins\nZeile zwei mit Müller".encode(), "text/plain")
    assert text.format == "plain" and text.blocks[1].text == "Zeile zwei mit Müller"
    start, end = text.blocks[1].byte_range
    assert "Zeile zwei mit Müller".encode() == "Zeile eins\nZeile zwei mit Müller".encode()[start:end]


# 4 -- chunking -----------------------------------------------------------------------------------

def test_chunks_follow_sections_keep_heading_ancestry_and_table_context():
    blocks = [Block("heading", "Report", level=1), Block("heading", "Owners", level=2),
              Block("paragraph", "Intro text."), Block("caption", "Table 1"),
              Block("table", "A | B\n1 | 2", rows=(("A", "B"), ("1", "2"))),
              Block("heading", "Risks", level=2), Block("paragraph", "Rates.")]
    chunks = chunk(blocks, source_sha256="a" * 64, config=ChunkConfig(), processing_digest="d")
    assert [(c.headings, c.kinds, c.text) for c in chunks] == [
        (("Report", "Owners"), ("paragraph",), "Intro text."),
        (("Report", "Owners"), ("caption", "table"), "Table 1\nA | B\n1 | 2"),
        (("Report", "Risks"), ("paragraph",), "Rates.")]


def test_long_sections_and_tables_are_split_with_header_repeated():
    long = " ".join(f"Sentence number {i} about the company." for i in range(200))
    rows = (("Name", "Share"),) + tuple((f"Holder {i}", f"{i} %") for i in range(300))
    table = Block("table", "\n".join(" | ".join(r) for r in rows), rows=rows)
    chunks = chunk([Block("paragraph", long), table], source_sha256="b" * 64,
                   config=ChunkConfig(target_chars=500, max_chars=1000), processing_digest="d")
    assert all(len(c.text) <= 1000 for c in chunks) and len(chunks) > 5
    table_chunks = [c for c in chunks if c.kinds == ("table",)]
    assert len(table_chunks) > 1 and all(c.text.startswith("Name | Share") for c in table_chunks)
    with pytest.raises(ValueError):
        ChunkConfig(target_chars=100)


def test_chunk_ids_are_stable_and_depend_on_content_and_configuration():
    blocks = extract(HTML, "text/html").blocks
    a = chunk(blocks, source_sha256="c" * 64, config=ChunkConfig(), processing_digest="d1")
    b = chunk(blocks, source_sha256="c" * 64, config=ChunkConfig(), processing_digest="d1")
    c = chunk(blocks, source_sha256="c" * 64, config=ChunkConfig(), processing_digest="d2")
    assert [x.chunk_id for x in a] == [x.chunk_id for x in b] and a[0].chunk_id != c[0].chunk_id


def extracted_text(blocks):
    """The documented coordinate system of chunk offsets: block texts joined by newlines."""
    return "\n".join(b.text for b in blocks)


def test_chunk_offsets_locate_exactly_the_emitted_text():
    long = "  ".join(f"Satz {i} mit  doppelten Leerzeichen\nund Umbruch." for i in range(120))
    rows = (("Name", "Anteil"),) + tuple((f"Halter {i}", f"{i} %") for i in range(200))
    blocks = [Block("heading", "Bericht", level=1), Block("paragraph", "Kurzer Absatz."),
              Block("paragraph", long), Block("caption", "Tabelle 1"),
              Block("table", "\n".join(" | ".join(r) for r in rows), rows=rows), Block("paragraph", "Ende.")]
    text = extracted_text(blocks)
    chunks = chunk(blocks, source_sha256="e" * 64, config=ChunkConfig(target_chars=400, max_chars=800),
                   processing_digest="d")
    located = [c for c in chunks if c.text_start is not None]
    assert len(located) > 5
    for c in located:
        assert text[c.text_start:c.text_end] == c.text, c.sequence
    pieces = [c for c in located if "Satz" in c.text]
    assert len(pieces) > 2 and len({(c.text_start, c.text_end) for c in pieces}) == len(pieces)
    assert all(a.text_end <= b.text_start for a, b in zip(pieces, pieces[1:]))     # in order, no overlap
    repeated = [c for c in chunks if c.kinds == ("table",) and c.text_start is None]
    assert repeated and all(c.text.startswith("Name | Anteil\n") for c in repeated)  # header repeated: no offsets


@pytest.mark.parametrize("rows", [
    (("Name", "Text"), ("a", "x" * 2000), ("b", "kurz")),                       # oversized cell
    (("H" * 900, "Kopf"), ("a", "1"), ("b", "2")),                                # header longer than max
    (("K" * 230, "Kopf"),) + tuple((f"r{i}", "y" * 150) for i in range(20)),      # header just over half of max
    (("Name", "Text"),) + tuple(("z", "w " * 300) for _ in range(5)),            # several oversized rows
])
def test_no_table_part_exceeds_the_maximum(rows):
    config = ChunkConfig(target_chars=250, max_chars=450)
    blocks = [Block("caption", "C" * 100), Block("table", "\n".join(" | ".join(r) for r in rows), rows=rows)]
    chunks = chunk(blocks, source_sha256="f" * 64, config=config, processing_digest="d")
    assert chunks and all(len(c.text) <= config.max_chars for c in chunks), [len(c.text) for c in chunks]
    text = extracted_text(blocks)
    assert all(text[c.text_start:c.text_end] == c.text for c in chunks if c.text_start is not None)
    content = "".join(c.text for c in chunks)
    assert all(cell[:50] in content for row in rows for cell in row)          # nothing is dropped


# 5 / 6 / 7 / 8 -- processing, ranking, queries, provenance ---------------------------------------------

def test_repeated_processing_creates_no_duplicates(root):
    r = store(root, None, HTML)
    first = process(root, r.retrieval_id)
    again = process(root, r.retrieval_id)
    forced = process(root, r.retrieval_id, force=True)
    other = store(root, None, HTML, name="copy.html")      # identical bytes, another retrieval
    copy = process(root, other.retrieval_id)
    assert (first.status, again.status, forced.status, copy.status) == ("indexed", "unchanged", "indexed",
                                                                        "capture_added")
    index = DocumentIndex(root, scope="public")
    (document,) = index.documents()
    assert document["chunk_count"] == first.chunks == len(index.chunks(r.sha256))
    assert {c["retrieval_id"] for c in document["captures"]} == {r.retrieval_id, other.retrieval_id}
    with sqlite3.connect(index.path) as db:
        assert db.execute("SELECT count(*) FROM chunks_fts").fetchone()[0] == first.chunks


def test_bm25_ranking_snippets_and_provenance(root):
    many = store(root, None, b"<p>Mueller Mueller Mueller holds shares. Mueller again.</p>", name="many.html")
    once = store(root, None, b"<p>A long text that mentions Mueller once among many other words about "
                             b"companies, markets, revenues and risks.</p>", name="once.html")
    store(root, None, b"<p>Nothing relevant here.</p>", name="none.html")
    for rid in (many.retrieval_id, once.retrieval_id):
        process(root, rid)
    report = search(root, "mueller")
    assert [r["sources"][0]["record_id"] for r in report["results"]] == ["many.html", "once.html"]
    best = report["results"][0]
    assert best["score"] > report["results"][1]["score"] and "[Mueller]" in best["snippet"]
    assert best["source_sha256"] == many.sha256 and best["sources"][0]["retrieval_id"] == many.retrieval_id
    assert best["extraction"]["engine"] == "deterministic-prepare" and best["location"]["original_bytes"]
    assert "not a verified" in best["location"]["original_bytes_basis"]
    assert report["coverage"]["indexed_documents"] == 2


@pytest.mark.parametrize("query", ['"', 'NEAR(a b)', '*', 'text:secret', "'; DROP TABLE chunks; --",
                                   '^Mueller', 'a OR', '"unbalanced phrase', 'heading_path:x', '-', '((('])
def test_malformed_or_hostile_queries_never_reach_fts5_as_syntax(root, query):
    r = store(root, None, HTML)
    process(root, r.retrieval_id)
    try:
        report = search(root, query)
    except QueryError:
        return
    assert isinstance(report["results"], list)
    assert DocumentIndex(root, scope="public").documents()  # nothing was dropped


def test_phrase_queries_and_query_limits(root):
    r = store(root, None, HTML)
    process(root, r.retrieval_id)
    assert search(root, '"Schmidt Invest"')["results"]
    assert search(root, "Invest Schmidt", phrase=True)["results"] == []
    assert search(root, "invest schmidt")["results"]              # all terms, any order
    assert fts_query('Mueller "40 percent"') == '"Mueller" "40 percent"'
    for bad in ("", "   ", "!!!", "x" * 501, " ".join(["w"] * 40)):
        with pytest.raises(QueryError):
            fts_query(bad)


def test_cli_process_search_status_and_exit_codes(root, capsys):
    r = store(root, "alpha", HTML)
    code, out = run(root, "process", r.retrieval_id, workspace="alpha", capsys=capsys)
    assert code == 0 and "INDEXED" in out
    code, out = run(root, "search", "Schmidt", "--json", workspace="alpha", capsys=capsys)
    report = json.loads(out)
    assert code == 0 and report["results"][0]["index_scope"].startswith("private:")
    code, out = run(root, "search", "nothingmatches", workspace="alpha", capsys=capsys)
    assert code == 1
    assert run(root, "search", "  ", workspace="alpha", capsys=capsys)[0] == 2
    assert run(root, "process", workspace="alpha", capsys=capsys)[0] == 2  # neither ids nor --all
    code, out = run(root, "status", "--json", workspace="alpha", capsys=capsys)
    assert code == 0 and json.loads(out)["by_status"] == {"ok": 1}


# 9 -- PUBLIC versus workspaces -----------------------------------------------------------------------

def test_scope_isolation_of_indexes_and_results(root):
    private = store(root, "alpha", b"<p>Confidential interview with the whistleblower.</p>", name="notes.html")
    public = store(root, None, b"<p>Public register entry of Example Holding.</p>", name="register.html")
    assert process(root, private.retrieval_id, "alpha").status == "indexed"
    assert process(root, public.retrieval_id).status == "indexed"
    assert search(root, "whistleblower")["results"] == []               # public never sees alpha
    assert search(root, "whistleblower", "beta")["results"] == []       # beta never sees alpha
    assert search(root, "whistleblower", "alpha")["results"]
    in_alpha = search(root, "register", "alpha")["results"]             # a workspace also reads public
    assert in_alpha and in_alpha[0]["index_scope"] == "public"
    # processing a public original in a workspace writes only the workspace index
    assert process(root, public.retrieval_id, "beta").status == "indexed"
    assert DocumentIndex(root, scope="public").documents()[0]["captures"] == [
        {"retrieval_id": public.retrieval_id, "provider": "sec", "record_kind": "document", "record_id": "register.html"}]
    assert search(root, "register", "beta")["results"][0]["index_scope"].startswith("private:")
    assert len(search(root, "register", "beta")["results"]) == 1         # no duplicate from the public index
    # beta cannot process alpha's original
    assert process(root, private.retrieval_id, "beta").status == "refused"


def test_copied_or_forged_indexes_disclose_nothing(root):
    private = store(root, "alpha", b"<p>Confidential interview with the whistleblower.</p>", name="notes.html")
    process(root, private.retrieval_id, "alpha")
    alpha = context(root, "alpha")
    shutil.copy(DocumentIndex(alpha.directory, scope=alpha.scope).path, root / "documents.sqlite3")
    with pytest.raises(ScopeError):
        search(root, "whistleblower")
    (root / "documents.sqlite3").unlink()
    # a forged public index row pointing at alpha's retrieval is withheld
    public = store(root, None, b"<p>Public whistleblower law text.</p>", name="law.html")
    process(root, public.retrieval_id)
    with sqlite3.connect(root / "documents.sqlite3") as db:
        db.execute("UPDATE captures SET retrieval_id = ?", (private.retrieval_id,))
    report = search(root, "whistleblower")
    assert report["results"] == [] and report["coverage"]["withheld_results"] == 1


def test_one_decision_never_stands_in_for_another_capture_set(root, monkeypatch):
    """Same bytes in a workspace and in the public area, with different captures and
    restrictions: each index record is authorized on its own captures, in both directions."""
    body = b"<p>Die Zeugin Frau Beispiel berichtete von Absprachen.</p>"
    public = store(root, None, body, name="register.html")
    private = store(root, "alpha", body, name="notiz.html")
    assert public.sha256 == private.sha256
    process(root, public.retrieval_id)
    alpha = context(root, "alpha")
    service.process(alpha, private.retrieval_id, authority=AUTHORITY, extraction=ExtractionConfig(),
                    chunking=ChunkConfig(target_chars=800, max_chars=1600), docling=fake_docling())  # other chunk ids
    narrowed = dict(sources.TRUSTED_RESTRICTIONS)
    narrowed["sec"] = SourceRestrictions("open-source-research", frozenset({Operation.READ, Operation.PROCESS}))
    monkeypatch.setattr(sources, "TRUSTED_RESTRICTIONS", narrowed)       # public capture: no REFERENCE any more
    report = search(root, "Zeugin", "alpha")
    assert [r["index_scope"] for r in report["results"]] == [alpha.scope]
    assert all(c["provider"] != "sec" for r in report["results"] for c in r["sources"])
    assert "register.html" not in json.dumps(report["results"]) and report["coverage"]["withheld_results"] == 1
    monkeypatch.undo()
    # the other direction: the workspace record is not permitted, the public one is
    beta = context(root, "beta")
    hidden = store(root, "beta", body, name="geheim.html", restrictions=SourceRestrictions(
        "open-source-research", frozenset({Operation.READ, Operation.PROCESS, Operation.PERSIST})))
    service.process(beta, hidden.retrieval_id, authority=AUTHORITY, extraction=ExtractionConfig(),
                    chunking=ChunkConfig(target_chars=800, max_chars=1600), docling=fake_docling())
    report = search(root, "Zeugin", "beta")
    assert [r["index_scope"] for r in report["results"]] == ["public"]
    assert "geheim.html" not in json.dumps(report["results"]) and report["coverage"]["withheld_results"] == 1


def test_withheld_top_results_do_not_push_permitted_results_out(root, monkeypatch):
    for i in range(40):                                   # many higher-ranked results that will be withheld
        process(root, store(root, None, f"<p>Zeugin Zeugin Zeugin Zeugin Nummer {i}.</p>".encode(),
                            name=f"hoch{i}.html").retrieval_id)
    for i in range(2):
        process(root, store(root, None, f"<p>Eine lange Notiz, die einmal die Zeugin nennt, Teil {i}, mit vielen "
                                        f"weiteren Wörtern über andere Dinge.</p>".encode(), provider="gleif",
                            name=f"niedrig{i}.html").retrieval_id)
    narrowed = dict(sources.TRUSTED_RESTRICTIONS)
    narrowed["sec"] = SourceRestrictions("open-source-research", frozenset({Operation.READ, Operation.PROCESS}))
    monkeypatch.setattr(sources, "TRUSTED_RESTRICTIONS", narrowed)
    report = search(root, "Zeugin", limit=2)
    assert sorted(r["sources"][0]["record_id"] for r in report["results"]) == ["niedrig0.html", "niedrig1.html"]
    assert report["coverage"]["withheld_results"] == 40 and report["coverage"]["scan_limit_reached"] == []
    monkeypatch.setattr(service, "SCAN_LIMIT", 10)       # bounded: the limit is reported, not hidden
    bounded = search(root, "Zeugin", limit=2)
    assert bounded["results"] == [] and bounded["coverage"]["scan_limit_reached"] == ["public"]


# 10 / 11 -- permission changes, deletion, revocation, rebuild ------------------------------------------

def test_narrowed_restrictions_withhold_results(root, monkeypatch):
    r = store(root, None, HTML)
    process(root, r.retrieval_id)
    assert search(root, "Mueller")["results"]
    narrowed = dict(sources.TRUSTED_RESTRICTIONS)
    narrowed["sec"] = SourceRestrictions("open-source-research", frozenset({Operation.READ, Operation.PROCESS}))
    monkeypatch.setattr(sources, "TRUSTED_RESTRICTIONS", narrowed)
    report = search(root, "Mueller")
    assert report["results"] == [] and report["coverage"]["withheld_results"] > 0
    assert "Mueller" not in json.dumps(report["results"])
    monkeypatch.undo()
    stored_narrow = store(root, None, b"<p>Narrow source about Mueller.</p>", name="narrow.html",
                          restrictions=SourceRestrictions("open-source-research",
                                                          frozenset({Operation.READ, Operation.PERSIST})))
    assert process(root, stored_narrow.retrieval_id).status == "refused"   # PROCESS not permitted


def test_deleted_originals_disappear_from_results_and_index(root, capsys):
    from open_intelligence.acquisition import cli as acquisition_cli
    r = store(root, None, HTML)
    process(root, r.retrieval_id)
    process(root, r.retrieval_id, "alpha")       # also indexed in a workspace
    code = acquisition_cli.main(["originals", "delete", r.retrieval_id, "--confirm", "--actor", "t",
                                 "--store", str(root)])
    assert code == 0 and "document index" in capsys.readouterr().out
    assert DocumentIndex(root, scope="public").documents() == []          # removed from the public index
    alpha = context(root, "alpha").document_index()
    assert alpha.documents() == []  # and from every workspace index that used it (#163), not only withheld
    report = search(root, "Mueller", "alpha")
    assert report["results"] == [] and report["coverage"]["withheld_results"] == 0
    code, out = run(root, "rebuild-index", "--json", workspace="alpha", capsys=capsys)
    assert code == 0 and json.loads(out)["removed_documents"] == 0  # nothing was left to clean
    alpha = context(root, "alpha")
    assert DocumentIndex(alpha.directory, scope=alpha.scope).documents() == []


def test_rebuild_reprocesses_without_touching_originals(root, capsys):
    r = store(root, None, HTML)
    process(root, r.retrieval_id)
    objects = {p: p.read_bytes() for p in (root / "objects").rglob("*") if p.is_file()}
    index = DocumentIndex(root, scope="public")
    with sqlite3.connect(index.path) as db:   # damage the full-text table
        db.execute("INSERT INTO chunks_fts(chunks_fts) VALUES ('delete-all')")
    assert search(root, "Mueller")["results"] == []
    code, out = run(root, "rebuild-index", "--reprocess", "--json", capsys=capsys)
    report = json.loads(out)
    assert code == 0 and report["fts"] == "ok" and report["reprocessed"][0]["status"] == "indexed"
    assert search(root, "Mueller")["results"]
    assert {p: p.read_bytes() for p in (root / "objects").rglob("*") if p.is_file()} == objects
    assert sha256(objects[next(iter(objects))]).hexdigest() == r.sha256


# 12 -- partial failures and unsupported formats --------------------------------------------------------

def test_unsupported_failed_and_partial_extractions_are_recorded(root, capsys, monkeypatch):
    archive = store(root, None, b"PK\x03\x04not a document", name="bulk.zip", content_type="application/zip")
    pdf = store(root, None, b"%PDF-1.4 synthetic", name="report.pdf", content_type="application/pdf")
    broken = store(root, None, b"%PDF-1.4 broken", name="broken.pdf", content_type="application/pdf")
    good = store(root, None, HTML, name="ok.html")
    assert process(root, archive.retrieval_id).status == "unsupported"
    calls = []
    monkeypatch.setattr(documents_cli, "DOCLING", fake_docling(calls=calls))
    assert run(root, "process", pdf.retrieval_id, good.retrieval_id, capsys=capsys)[0] == 0
    assert calls and calls[0]["raises_on_error"] is False
    monkeypatch.setattr(documents_cli, "DOCLING", fake_docling(error=MemoryError("boom")))
    code, out = run(root, "process", broken.retrieval_id, "--json", capsys=capsys)
    (outcome,) = json.loads(out)
    assert code == 4 and outcome["status"] == "failed" and "MemoryError" in outcome["message"]
    partial = FakeResult(FakeDocument([Item("text", "Only page one was readable.")]), status="partial_success",
                         errors=[type("E", (), {"error_message": "page 2: timeout"})()])
    result = extract(b"%PDF-1.4", "application/pdf", docling=fake_docling(partial))
    assert result.status == "partial" and any("page 2" in w for w in result.warnings)
    empty = extract(b"%PDF-1.4", "application/pdf", docling=fake_docling(FakeResult(FakeDocument([]))))
    assert empty.status == "partial" and any("--ocr" in w for w in empty.warnings)
    statuses = sorted((d["format"], d["status"]) for d in DocumentIndex(root, scope="public").documents())
    # K3a F6 (R4): a run of Docling without result is recorded as an abort, not as a "failed" document
    assert statuses == [("html", "ok"), ("pdf", "ok"), ("unsupported", "unsupported")]
    assert DocumentIndex(root, scope="public").aborted(broken.sha256)["code"] == "memory_exhausted"
    monkeypatch.setattr(documents_cli, "DOCLING", fake_docling())
    code, _ = run(root, "process", "--all", capsys=capsys)
    assert code == 3   # some originals cannot be extracted: partial success
