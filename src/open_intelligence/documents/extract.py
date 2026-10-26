"""Extraction of a stored original into normalized structured text (blocks).

Routing (by content type and magic bytes):

- HTML, XML, plain text and JSON: the existing deterministic preparation
  (``ai.document.prepare``). Every block keeps the byte range of the original its text
  was mapped from (basis ``mapped``). HTML headings (h1-h6) and table rows/cells are
  recovered from the original's element byte spans.
- PDF, DOCX, PPTX, XLSX: Docling, an optional local dependency (group ``documents``).
  Blocks keep headings, paragraphs, tables and page numbers, but no original byte
  ranges: Docling text is extracted text, not a verified original location.
- Anything else (ZIP archives, images, unknown binaries): unsupported, reported as such.

No location produced here is a *verified* original-byte location. Exact quotation
verification remains ``ai.evidence``; a page number is a page reference only.

Docling runs offline: models must already be installed locally
(``OI_DOCLING_ARTIFACTS``); Hugging Face downloads are disabled before Docling is
imported, and remote services are off. OCR for scanned PDFs runs only when enabled
explicitly (``ocr=True``), with local models, never as a silent fallback.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import html
from importlib import metadata
import io
import os
from pathlib import Path
import re
import zipfile

from open_intelligence.ai.document import PreparedText, detect_mode, prepare

EXTRACTOR_VERSION = "documents-extract/v1"
DOCLING_FORMATS = ("pdf", "docx", "pptx", "xlsx")
MAX_PAGES = 2000


@dataclass(frozen=True)
class Block:
    """One structural unit of the extracted text."""
    kind: str                       # heading | paragraph | table | list_item | caption
    text: str
    level: int | None = None        # heading level (1 = top)
    page: int | None = None         # page reference (Docling); None if the format has no pages
    rows: tuple[tuple[str, ...], ...] | None = None   # table cells, first row = header if present
    byte_range: tuple[int, int] | None = None         # original bytes the text was mapped from


@dataclass
class Extraction:
    format: str                     # html | xml | plain | pdf | docx | pptx | xlsx | unsupported
    engine: str                     # deterministic-prepare | docling | none
    engine_version: str
    status: str                     # ok | partial | failed | unsupported
    blocks: list[Block] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    byte_basis: str = "none"        # mapped (deterministic byte map) | none (no original byte ranges)
    pages: int | None = None


@dataclass(frozen=True)
class ExtractionConfig:
    ocr: bool = False
    docling_artifacts: str | None = None   # local model directory; None = OI_DOCLING_ARTIFACTS

    def describe(self) -> dict:
        return {"ocr": self.ocr}


# -- routing -------------------------------------------------------------------------

def detect_format(content: bytes, content_type: str | None, name: str | None = None) -> str:
    kind = (content_type or "").split(";")[0].strip().lower()
    suffix = Path(name or "").suffix.lower()
    if content.startswith(b"%PDF-") or kind == "application/pdf":
        return "pdf"
    if content.startswith(b"PK\x03\x04"):
        try:
            names = set(zipfile.ZipFile(io.BytesIO(content)).namelist())
        except zipfile.BadZipFile:
            return "unsupported"
        if "word/document.xml" in names:
            return "docx"
        if "ppt/presentation.xml" in names:
            return "pptx"
        if "xl/workbook.xml" in names:
            return "xlsx"
        return "unsupported"   # other archives (bulk data, case-law ZIPs) hold several originals
    if kind.startswith("image/") or suffix in (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".gif"):
        return "unsupported"
    if b"\x00" in content[:4096]:
        return "unsupported"   # binary
    if kind in ("application/json",) or suffix == ".json" or content.lstrip()[:1] in (b"{", b"["):
        return "plain"
    return detect_mode(content, content_type)


def extract(content: bytes, content_type: str | None, name: str | None = None, *,
            config: ExtractionConfig = ExtractionConfig(), docling=None) -> Extraction:
    """``docling`` replaces the Docling converter factory (tests)."""
    fmt = detect_format(content, content_type, name)
    if fmt in ("html", "xml", "plain"):
        return _deterministic(content, content_type, fmt)
    if fmt in DOCLING_FORMATS:
        return _docling(content, fmt, name, config, docling)
    return Extraction("unsupported", "none", EXTRACTOR_VERSION, "unsupported",
                      warnings=["format not supported for text extraction (e.g. archive, image or binary); "
                                "archives are processed through the originals they contain"])


# -- deterministic (HTML / XML / text) -------------------------------------------------

_HEADING = re.compile(r"<h([1-6])\b[^>]*>", re.I)
_ROW = re.compile(r"<tr\b[^>]*>", re.I)
_CELL = re.compile(r"<t[dh]\b[^>]*>", re.I)


def _element_spans(decoded: str, opener: re.Pattern, tag_of) -> list[tuple[int, int, object]]:
    """(start, end, data) character spans of elements opened by ``opener``."""
    lowered, spans = decoded.lower(), []
    for match in opener.finditer(decoded):
        tag = tag_of(match)
        close = lowered.find(f"</{tag}", match.end())
        spans.append((match.start(), close if close >= 0 else len(decoded), match))
    return spans


def _deterministic(content: bytes, content_type: str | None, fmt: str) -> Extraction:
    try:
        prepared = prepare(content, content_type, mode="plain" if fmt == "plain" else fmt)
    except (ValueError, LookupError, UnicodeDecodeError):
        return Extraction(fmt, "deterministic-prepare", EXTRACTOR_VERSION, "failed",
                          warnings=["the original could not be decoded as text"])
    result = Extraction(fmt, "deterministic-prepare", EXTRACTOR_VERSION, "ok", byte_basis="mapped")
    if not prepared.text:
        result.status = "partial"
        result.warnings.append("no text found in the original")
        return result
    headings, rows = [], []
    if fmt == "html":
        decoded = content.decode(prepared.encoding, errors="replace")
        byte_of = _char_to_byte(decoded, prepared.encoding)
        headings = [(byte_of(s), byte_of(e), int(m.group(1)))
                    for s, e, m in _element_spans(decoded, _HEADING, lambda m: "h" + m.group(1))]
        rows = [(byte_of(s), byte_of(e)) for s, e, _ in _element_spans(decoded, _ROW, lambda m: "tr")]
    result.blocks = _blocks_from_lines(prepared, headings, rows)
    return result


def _char_to_byte(decoded: str, encoding: str):
    if encoding.replace("_", "-") not in ("utf-8", "utf8"):
        return lambda index: index
    offsets, total = [0], 0
    for char in decoded:
        total += len(char.encode("utf-8"))
        offsets.append(total)
    return lambda index: offsets[index]


def _blocks_from_lines(prepared: PreparedText, headings, rows) -> list[Block]:
    """Lines of the prepared text become blocks; lines inside an HTML heading element
    become headings, consecutive lines inside one table row become a table row."""
    text, blocks = prepared.text, []
    table: list[tuple[str, ...]] = []
    table_range: list[int] = []
    current_row: list[str] = []
    row_span = None

    def inside(spans, byte):
        return next((span for span in spans if span[0] <= byte < span[1]), None)

    def flush_row():
        nonlocal current_row, row_span
        if current_row:
            table.append(tuple(current_row))
        current_row, row_span = [], None

    def flush_table():
        flush_row()
        if table:
            rendered = "\n".join(" | ".join(cells) for cells in table)
            blocks.append(Block("table", rendered, rows=tuple(table), byte_range=(table_range[0], table_range[1])))
        table.clear()
        table_range.clear()

    position = 0
    for line in text.split("\n"):
        start, end = position, position + len(line)
        position = end + 1
        if not line.strip():
            continue
        byte_start, byte_end = prepared.byte_range(start, end)
        row = inside(rows, byte_start)
        if row is not None:
            if row_span is not None and row != row_span:
                flush_row()
            row_span = row
            current_row.append(line.strip())
            table_range[:] = [table_range[0] if table_range else byte_start, byte_end]
            continue
        flush_table()
        heading = inside(headings, byte_start)
        if heading is not None:
            blocks.append(Block("heading", line.strip(), level=heading[2], byte_range=(byte_start, byte_end)))
        else:
            blocks.append(Block("paragraph", line.strip(), byte_range=(byte_start, byte_end)))
    flush_table()
    return blocks


# -- Docling (PDF / DOCX / PPTX / XLSX) ------------------------------------------------------

def docling_version() -> str | None:
    try:
        return metadata.version("docling")
    except metadata.PackageNotFoundError:
        return None


def _offline_environment():
    """Docling and its model libraries must not download anything during processing."""
    for name in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "HF_DATASETS_OFFLINE"):
        os.environ[name] = "1"


def default_converter(fmt: str, config: ExtractionConfig):
    """A local Docling converter for ``fmt``; raises RuntimeError with a safe message."""
    _offline_environment()
    try:
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import PdfPipelineOptions
        from docling.document_converter import DocumentConverter, PdfFormatOption
    except ImportError:
        raise RuntimeError("Docling is not installed (optional dependency group 'documents')") from None
    formats = {"pdf": InputFormat.PDF, "docx": InputFormat.DOCX, "pptx": InputFormat.PPTX, "xlsx": InputFormat.XLSX}
    options = {}
    if fmt == "pdf":
        artifacts = config.docling_artifacts or os.environ.get("OI_DOCLING_ARTIFACTS")
        if not artifacts or not Path(artifacts).is_dir():
            raise RuntimeError("PDF extraction needs local Docling models: set OI_DOCLING_ARTIFACTS to the "
                               "directory filled by 'docling-tools models download' (nothing is downloaded "
                               "automatically)")
        pipeline = PdfPipelineOptions(artifacts_path=artifacts, do_ocr=config.ocr, do_table_structure=True,
                                      enable_remote_services=False)
        if config.ocr:
            from docling.datamodel.pipeline_options import EasyOcrOptions
            pipeline.ocr_options = EasyOcrOptions(download_enabled=False,
                                                  model_storage_directory=str(Path(artifacts) / "EasyOcr"))
        options[InputFormat.PDF] = PdfFormatOption(pipeline_options=pipeline)
    return DocumentConverter(allowed_formats=[formats[fmt]], format_options=options)


def _docling(content: bytes, fmt: str, name: str | None, config: ExtractionConfig, factory) -> Extraction:
    version = docling_version() or ("test" if factory else "not installed")
    result = Extraction(fmt, "docling", version, "failed")
    try:
        converter = (factory or default_converter)(fmt, config)
    except RuntimeError as error:
        result.status = "unsupported"
        result.warnings.append(str(error))
        return result
    try:
        from docling.datamodel.base_models import DocumentStream
        source = DocumentStream(name=Path(name or f"original.{fmt}").name or f"original.{fmt}",
                                stream=io.BytesIO(content))
    except ImportError:
        source = io.BytesIO(content)   # test converters accept a stream
    try:
        converted = converter.convert(source, raises_on_error=False, max_num_pages=MAX_PAGES)
    except Exception as error:  # noqa: BLE001 - Docling and its backends raise many types; none may escape
        result.warnings.append(f"Docling conversion failed ({type(error).__name__})")
        return result
    status = str(getattr(getattr(converted, "status", None), "value", getattr(converted, "status", ""))).lower()
    for error in getattr(converted, "errors", None) or []:
        result.warnings.append(f"Docling: {getattr(error, 'error_message', error)}"[:300])
    document = getattr(converted, "document", None)
    if document is None or status in ("failure", "skipped"):
        result.warnings.append(f"Docling status {status or 'unknown'}")
        return result
    result.blocks = list(_docling_blocks(document))
    pages = getattr(document, "pages", None)
    result.pages = len(pages) or None if pages is not None else None   # formats without pages: None
    result.status = "partial" if status == "partial_success" else "ok"
    if not result.blocks:
        result.status = "partial"
        result.warnings.append("no text found" + ("" if config.ocr else "; scanned PDFs need OCR (--ocr)"))
    return result


_SKIP_LABELS = {"page_header", "page_footer", "picture"}
_KINDS = {"title": "heading", "section_header": "heading", "list_item": "list_item", "caption": "caption",
          "table": "table"}


def _docling_blocks(document):
    for item, depth in document.iterate_items():
        label = str(getattr(getattr(item, "label", None), "value", getattr(item, "label", ""))).lower()
        if label in _SKIP_LABELS:
            continue
        kind = _KINDS.get(label, "paragraph")
        provenance = getattr(item, "prov", None) or []
        page = getattr(provenance[0], "page_no", None) if provenance else None
        if kind == "table":
            rows = _table_rows(item, document)
            if rows:
                yield Block("table", "\n".join(" | ".join(r) for r in rows), page=page, rows=rows)
            continue
        text = " ".join(str(getattr(item, "text", "") or "").split())
        if not text:
            continue
        level = None
        if kind == "heading":
            level = 1 if label == "title" else (getattr(item, "level", None) or depth or 1)
        yield Block(kind, html.unescape(text), level=level, page=page)


def _table_rows(item, document) -> tuple[tuple[str, ...], ...]:
    data = getattr(item, "data", None)
    grid = getattr(data, "grid", None) if data is not None else None
    if not grid:
        return ()
    return tuple(tuple(" ".join(str(getattr(cell, "text", "") or "").split()) for cell in row) for row in grid)
