"""Extraction of a stored original into normalized structured text (blocks).

Routing (by content type and magic bytes):

- HTML, XML and plain text: the existing deterministic preparation
  (``ai.document.prepare``). Every block keeps the byte range of the original its text
  was mapped from (basis ``mapped``). HTML headings (h1-h6) and table rows/cells are
  recovered from the original's element byte spans.
- JSON (API responses such as DIP full texts or register filings): string values are
  decoded and rendered as text, generically: short values as ``key.path: value`` lines,
  long or multi-line strings as paragraphs. Decoding changes the characters (escapes),
  so there are no original byte ranges (basis ``none``).
- PDF, DOCX, PPTX, XLSX: Docling, an optional local dependency (group ``documents``).
  Blocks keep headings, paragraphs, tables and page numbers, but no original byte
  ranges: Docling text is extracted text, not a verified original location. Docling
  runs in a child process within limits and isolated (``documents.docling_run``, K3a
  F6), never in this process; only a stand-in of the tests (``docling=``) runs here.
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
import json
import os
from pathlib import Path
import re
import sys
import zipfile

from open_intelligence.ai.document import PreparedText, detect_mode, prepare

EXTRACTOR_VERSION = "documents-extract/v2"   # v2: JSON rendered as decoded text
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
    format: str                     # html | xml | plain | json | pdf | docx | pptx | xlsx | unsupported
    engine: str                     # deterministic-prepare | deterministic-json | docling | none
    engine_version: str
    status: str                     # ok | partial | failed | unsupported
    blocks: list[Block] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    byte_basis: str = "none"        # mapped (deterministic byte map) | none (no original byte ranges)
    pages: int | None = None
    device: str | None = None       # processor of the PDF models (cpu | mps); None without models
    # A run of Docling that was ended or refused by its protection (``docling_run.DoclingAborted``): its code and
    # figure. Status ``failed`` and nothing of the run in the blocks; the caller keeps an earlier index.
    aborted: dict | None = None


@dataclass(frozen=True)
class ExtractionConfig:
    ocr: bool = False
    docling_artifacts: str | None = None   # local model directory; None = OI_DOCLING_ARTIFACTS
    device: str = "cpu"                     # resolved device (documents.device); recorded, not part of the digest
    # Neither is part of the digest: the threads of Docling (set in its child, ``docling_run.THREADS``; None: as
    # many as the machine has cores), and the root of the store whose staging and lock a run of Docling uses
    # (``documents.service.process`` gives it; without one Docling is not started: ``no_store``).
    threads: int | None = None
    store: str | None = None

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
        try:
            json.loads(content)
        except (ValueError, UnicodeDecodeError, RecursionError):
            return "plain"
        return "json"
    return detect_mode(content, content_type)


def extract(content: bytes, content_type: str | None, name: str | None = None, *,
            config: ExtractionConfig = ExtractionConfig(), docling=None) -> Extraction:
    """``docling`` replaces the Docling converter factory: a stand-in of the tests, which runs in this process
    and is refused outside a run of pytest. Without it Docling runs only in its protected child."""
    fmt = detect_format(content, content_type, name)
    if fmt == "json":
        return _json(content)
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


# -- JSON --------------------------------------------------------------------------------

JSON_LONG_TEXT = 300      # strings longer than this (or with line breaks) become paragraphs
JSON_FIELDS_PER_BLOCK = 40


def _json(content: bytes) -> Extraction:
    result = Extraction("json", "deterministic-json", EXTRACTOR_VERSION, "ok")
    result.warnings.append("JSON rendered as decoded text; locations refer to the extracted text, "
                           "not to original bytes")
    try:
        result.blocks = _json_blocks(json.loads(content))
    except (ValueError, UnicodeDecodeError, RecursionError):
        result.status = "failed"
        result.warnings = ["the original could not be decoded as JSON"]
        return result
    if not result.blocks:
        result.status = "partial"
        result.warnings.append("no text found in the original")
    return result


def _json_blocks(data) -> list[Block]:
    """Document order is kept: runs of short fields become one paragraph of
    ``path: value`` lines; a long or multi-line string becomes one paragraph per line."""
    blocks: list[Block] = []
    fields: list[str] = []

    def flush():
        for start in range(0, len(fields), JSON_FIELDS_PER_BLOCK):
            blocks.append(Block("paragraph", "\n".join(fields[start:start + JSON_FIELDS_PER_BLOCK])))
        fields.clear()

    def walk(value, path):
        if isinstance(value, dict):
            for key, item in value.items():
                walk(item, f"{path}.{key}" if path else str(key))
        elif isinstance(value, list):
            for position, item in enumerate(value):
                walk(item, f"{path}[{position}]")
        elif isinstance(value, str):
            text = value.strip()
            if not text:
                return
            if "\n" in text or len(text) > JSON_LONG_TEXT:
                flush()
                blocks.extend(Block("paragraph", line.strip()) for line in text.splitlines() if line.strip())
            else:
                fields.append(f"{path}: {' '.join(text.split())}")
        elif value is not None:
            fields.append(f"{path}: {json.dumps(value)}")

    walk(data, "")
    flush()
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
            raise RuntimeError(_NO_MODELS)
        pipeline = PdfPipelineOptions(artifacts_path=artifacts, do_ocr=config.ocr, do_table_structure=True,
                                      enable_remote_services=False)
        pipeline.accelerator_options = _accelerator(config.device, config.threads)
        if config.ocr:
            from docling.datamodel.pipeline_options import EasyOcrOptions
            pipeline.ocr_options = EasyOcrOptions(download_enabled=False,
                                                  model_storage_directory=str(Path(artifacts) / "EasyOcr"))
        options[InputFormat.PDF] = PdfFormatOption(pipeline_options=pipeline)
    return DocumentConverter(allowed_formats=[formats[fmt]], format_options=options)


def _accelerator(device: str, threads: int | None = None):
    """Docling accelerator options: the resolved device and ``threads`` threads (None: all CPU cores)."""
    try:
        from docling.datamodel.accelerator_options import AcceleratorDevice, AcceleratorOptions
    except ImportError:   # older Docling releases
        from docling.datamodel.pipeline_options import AcceleratorDevice, AcceleratorOptions
    return AcceleratorOptions(num_threads=threads or os.cpu_count() or 4,
                              device=AcceleratorDevice.MPS if device == "mps" else AcceleratorDevice.CPU)


def _docling(content: bytes, fmt: str, name: str | None, config: ExtractionConfig, factory) -> Extraction:
    """Docling for ``content``: a stand-in of the tests here (pytest only), else Docling in its child
    (``docling_run.run``). What is checked before a child is started (Docling installed, the models of a PDF
    there) answers as before with ``unsupported``, and is an abort as well (``docling_unavailable``): no result,
    so an earlier index of the original stays (``service.process``). A relative folder of models is the folder
    relative to this process, as before F6; the child, which works in its staging, gets it as an absolute path."""
    if factory is not None:
        if "pytest" not in sys.modules:
            raise RuntimeError("a stand-in for Docling runs in tests only; Docling itself runs in its protected child")
        return _stand_in(content, fmt, name, config, factory)
    from open_intelligence.documents import docling_run
    _offline_environment()      # as before F6: this process, too, never downloads models
    version = docling_version()
    result = Extraction(fmt, "docling", version or "not installed", "failed", device="cpu" if fmt == "pdf" else None)
    artifacts = config.docling_artifacts or os.environ.get("OI_DOCLING_ARTIFACTS")
    artifacts = os.path.abspath(artifacts) if artifacts else None
    if version is None:
        result.status = "unsupported"
        result.warnings.append("Docling is not installed (optional dependency group 'documents')")
        result.aborted = {"code": "docling_unavailable", "number": None}
        return result
    if fmt == "pdf" and (not artifacts or not Path(artifacts).is_dir()):
        result.status = "unsupported"
        result.warnings.append(_NO_MODELS)
        result.aborted = {"code": "docling_unavailable", "number": None}
        return result
    try:
        got = docling_run.run(content, fmt, name, ocr=config.ocr, artifacts=artifacts if fmt == "pdf" else None,
                              store=config.store)
    except docling_run.DoclingAborted as aborted:
        result.warnings.append(str(aborted))
        result.aborted = {"code": aborted.code, "number": aborted.number}
        return result
    result.status, result.pages, result.warnings = got["status"], got["pages"], list(got["warnings"])
    result.blocks = [Block(kind, text, level=level, page=page,
                           rows=None if rows is None else tuple(tuple(row) for row in rows))
                     for kind, text, level, page, rows in got["blocks"]]
    return result


def _stand_in(content: bytes, fmt: str, name: str | None, config: ExtractionConfig, factory) -> Extraction:
    """A stand-in of the tests, held to the rule of the protected worker (R4): only ok and partial are results;
    every other end is an abort with the fixed code the parent gives the worker's end (``docling_child.outcome``,
    ``docling_run.code_of_exit``); a memory error the conversion raised is ``memory_exhausted`` (``_docling_here``,
    by the worker's rule ``docling_child._exhausted``), and warnings are bounded the same way (``docling_run.capped``).
    Not passed through here: the child itself, so neither the memory guard for an error the stand-in catches,
    nor the check of the output (``docling_run.parsed``, ``OUTPUT_BYTES``), the limits, or the refusal of a staging
    while a deletion is open. A test with a stand-in shows what is done with a result or an abort, not the
    protection."""
    from open_intelligence.documents import docling_child, docling_run
    result = _docling_here(content, fmt, name, config, factory)
    ended = docling_child.outcome(result)
    if ended is not None and result.aborted is None:
        code, number = docling_run.code_of_exit(ended)
        result.aborted = {"code": code, "number": number}
    return result


_NO_MODELS = ("PDF extraction needs local Docling models: set OI_DOCLING_ARTIFACTS to the directory filled by "
              "'docling-tools models download' (nothing is downloaded automatically)")


def _docling_here(content: bytes, fmt: str, name: str | None, config: ExtractionConfig, factory) -> Extraction:
    """Docling in **this** process: in its child (``docling_child``), or a stand-in of the tests. What it reports
    as warnings is as before F6 (the type and the shortened text of an error, the messages of Docling); the
    reason a protected run was ended is a fixed code instead (``docling_run``)."""
    version = docling_version() or ("test" if factory else "not installed")
    result = Extraction(fmt, "docling", version, "failed", device=config.device if fmt == "pdf" else None)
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
        result.warnings.append(f"Docling conversion failed ({type(error).__name__}: {' '.join(str(error).split())[:200]})")
        from open_intelligence.documents.docling_child import _exhausted
        if _exhausted(error):           # in the worker the memory guard has ended the process before (R4)
            result.aborted = {"code": "memory_exhausted", "number": None}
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
    from open_intelligence.documents.docling_run import capped
    result.warnings = capped(result.warnings)      # the same rule in the worker and for a stand-in (P2)
    return result


_SKIP_LABELS = {"page_header", "page_footer", "picture"}
_KINDS = {"title": "heading", "section_header": "heading", "list_item": "list_item", "caption": "caption",
          "table": "table"}


# A soft hyphen (U+00AD) marks where a word may be broken; it shows only at the end of a line. Docling joins
# the lines of a block with a space and keeps the mark, so a word broken there arrives as "Grün\u00ad den".
# The mark and the line break behind it are dropped: the word is whole again, as it reads in the document.
_SOFT_HYPHEN = re.compile("\u00ad\\s*")
# A printed page number standing alone between dashes ("- 6 -") is part of the running head or foot, which is
# left out like page_header and page_footer; a layout model may label it as text. It is left out only where
# Docling places it in the top or bottom margin of its page (``_in_margin``). Without a position, or anywhere
# else on the page, it stays: content is never dropped on its wording alone.
_PAGE_NUMBER = re.compile(r"[-\u2010-\u2015\u2212]\s*\d{1,4}\s*[-\u2010-\u2015\u2212]")
_MARGIN = 0.10   # share of the page height at the top and at the bottom where running heads and feet stand


def _in_margin(provenance, document) -> bool | None:
    """Whether the box of an item lies wholly in the top or bottom margin of its page; ``None`` when Docling
    gives no usable position (no box, no page size, unknown origin of the coordinates)."""
    try:
        box = provenance.bbox
        height = float(document.pages[provenance.page_no].size.height)
        first, second = float(box.t), float(box.b)
        origin = str(getattr(box.coord_origin, "value", box.coord_origin)).upper()
    except (AttributeError, KeyError, IndexError, TypeError, ValueError):
        return None
    if not height > 0 or origin not in ("TOPLEFT", "BOTTOMLEFT") or min(first, second) < 0 or max(first, second) > height:
        return None
    upper, lower = min(first, second), max(first, second)   # distances from the top edge of the page
    if origin == "BOTTOMLEFT":
        upper, lower = height - lower, height - upper
    return lower <= height * _MARGIN or upper >= height * (1 - _MARGIN)


def _plain(text) -> str:
    return " ".join(_SOFT_HYPHEN.sub("", str(text or "")).split())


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
        text = _plain(getattr(item, "text", ""))
        if not text:
            continue
        if kind == "paragraph" and _PAGE_NUMBER.fullmatch(text) and provenance and _in_margin(provenance[0], document):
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
    return tuple(tuple(_plain(getattr(cell, "text", "")) for cell in row) for row in grid)
