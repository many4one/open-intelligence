"""Page texts of original PDFs with Poppler (``pdftotext``), one text per page.

The PDF bytes are never changed. Each page text carries its SHA-256; the document carries
the SHA-256 of the PDF, checked against the manifest before anything is read. No text is
shortened: a document with more than ``max_pages`` pages is refused, not cut.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

MAX_PAGES = 2000
_PAGES = re.compile(r"^Pages:\s+(\d+)", re.M)
_VERSION = re.compile(r"pdftotext version (\S+)")


class PageExtractionError(Exception):
    pass


@dataclass(frozen=True)
class Page:
    number: int           # 1-based PDF page
    text: str             # pdftotext output of this page, form feeds removed
    sha256: str


@dataclass
class DocumentText:
    doc_id: str
    sha256: str           # of the PDF bytes
    pages: list[Page]
    tool: str             # e.g. "pdftotext 25.03.0 -layout"
    source_url: str | None = None
    extra: dict = field(default_factory=dict)

    @property
    def characters(self) -> int:
        return sum(len(p.text) for p in self.pages)

    def page(self, number: int) -> Page | None:
        return next((p for p in self.pages if p.number == number), None)


def pdftotext_version() -> str | None:
    if not shutil.which("pdftotext"):
        return None
    run = subprocess.run(["pdftotext", "-v"], capture_output=True, text=True)
    found = _VERSION.search(run.stderr + run.stdout)
    return found.group(1) if found else "unknown"


def extract_pages(content: bytes, *, layout: bool = True, max_pages: int = MAX_PAGES) -> list[Page]:
    """All pages of a PDF as separate texts. Refuses (never truncates) oversized documents."""
    if not shutil.which("pdftotext") or not shutil.which("pdfinfo"):
        raise PageExtractionError("pdftotext/pdfinfo (poppler-utils) are required")
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "document.pdf"
        path.write_bytes(content)
        info = subprocess.run(["pdfinfo", str(path)], capture_output=True, text=True)
        found = _PAGES.search(info.stdout)
        if info.returncode != 0 or not found:
            raise PageExtractionError("pdfinfo could not read the document")
        count = int(found.group(1))
        if count < 1 or count > max_pages:
            raise PageExtractionError(f"document has {count} pages; the limit is {max_pages} and nothing is cut")
        pages = []
        for number in range(1, count + 1):
            args = ["pdftotext"] + (["-layout"] if layout else []) + ["-f", str(number), "-l", str(number),
                                                                       "-enc", "UTF-8", str(path), "-"]
            run = subprocess.run(args, capture_output=True)
            if run.returncode != 0:
                raise PageExtractionError(f"pdftotext failed on page {number}")
            text = run.stdout.decode("utf-8", errors="replace").replace("\f", "")
            pages.append(Page(number, text, sha256(text.encode("utf-8")).hexdigest()))
    return pages


def read_manifest(path: Path) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data.get("documents"), list) or not data["documents"]:
        raise PageExtractionError("manifest has no documents")
    for entry in data["documents"]:
        for key in ("doc_id", "file", "sha256"):
            if not isinstance(entry.get(key), str) or not entry[key]:
                raise PageExtractionError(f"manifest entry without {key}")
    return data


def load_documents(pdf_dir: Path, manifest: dict, *, layout: bool = True) -> list[DocumentText]:
    """Read every manifest document from ``pdf_dir``; a digest mismatch stops everything."""
    version = pdftotext_version()
    if version is None:
        raise PageExtractionError("pdftotext (poppler-utils) is required")
    documents = []
    for entry in manifest["documents"]:
        path = Path(pdf_dir) / Path(entry["file"]).name
        if not path.is_file():
            raise PageExtractionError(f"{entry['file']} is missing")
        content = path.read_bytes()
        digest = sha256(content).hexdigest()
        if digest != entry["sha256"].lower():
            raise PageExtractionError(f"{entry['file']}: SHA-256 {digest[:16]}... differs from the manifest "
                                      f"{entry['sha256'][:16]}...; the original is not the registered one")
        pages = extract_pages(content, layout=layout)
        if entry.get("pages") not in (None, len(pages)):
            raise PageExtractionError(f"{entry['file']}: {len(pages)} pages extracted, manifest says {entry['pages']}")
        documents.append(DocumentText(entry["doc_id"], digest, pages,
                                      f"pdftotext {version}" + (" -layout" if layout else ""),
                                      entry.get("pdf_url") or entry.get("source_url")))
    return documents
