"""A small, versioned text corpus with byte offsets that lead back to the original PDFs.

Text representation ``poppler-layout-pages/v1``: for each document, the ``pdftotext -layout``
text of every PDF page (form feeds removed, exactly as ``research.pages`` reads it), joined
with one form feed (U+000C) between pages and encoded as UTF-8. Byte offsets of quotations
refer to this file. ``corpus.json`` binds every text file to the SHA-256 of its PDF, records
the SHA-256 of the text and of every page text, and the byte and character range of every
page, so an offset leads to a page of an identified PDF. The PDF bytes themselves are not
part of the corpus; they are official works that stay unaltered in the release they came from.

The texts are machine-made derivations. Offsets are positions in this representation, never
positions in the PDF file.
"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass, field
from hashlib import sha256
import json
from pathlib import Path

from open_intelligence.research.pages import DocumentText, Page, load_documents, read_manifest

FORMAT = "open-intelligence/bench-corpus/v1"
REPRESENTATION = "poppler-layout-pages/v1"
PAGE_SEPARATOR = "\f"


class CorpusError(Exception):
    pass


def _digest(data: bytes) -> str:
    return sha256(data).hexdigest()


@dataclass
class CorpusDocument:
    doc_id: str
    text: str
    entry: dict                       # the document's record in corpus.json
    pages: DocumentText               # page view used by the quotation checker
    _char_bytes: list[int] = field(default_factory=list, repr=False)

    def __post_init__(self):
        offsets, total = [0], 0
        for char in self.text:
            code = ord(char)
            total += 1 if code < 0x80 else 2 if code < 0x800 else 3 if code < 0x10000 else 4
            offsets.append(total)
        self._char_bytes = offsets

    def byte_offset(self, char_index: int) -> int:
        return self._char_bytes[char_index]

    def page_of_char(self, char_index: int) -> int:
        starts = [p["char_start"] for p in self.entry["pages"]]
        return self.entry["pages"][max(0, bisect_right(starts, char_index) - 1)]["number"]

    def page_char_range(self, number: int) -> tuple[int, int] | None:
        for page in self.entry["pages"]:
            if page["number"] == number:
                return page["char_start"], page["char_end"]
        return None

    def page_byte_range(self, number: int) -> tuple[int, int] | None:
        for page in self.entry["pages"]:
            if page["number"] == number:
                return page["byte_start"], page["byte_end"]
        return None

    @property
    def external_processing_permitted(self) -> bool:
        return "external-process" in (self.entry.get("permitted_operations") or [])


@dataclass
class Corpus:
    directory: Path
    manifest: dict
    documents: list[CorpusDocument]
    manifest_sha256: str

    def get(self, doc_id: str) -> CorpusDocument | None:
        return next((d for d in self.documents if d.doc_id == doc_id), None)

    def describe(self) -> dict:
        return {"corpus_id": self.manifest["corpus_id"], "representation": self.manifest["representation"],
                "tool": self.manifest.get("tool"), "manifest_sha256": self.manifest_sha256}


def document_entry(doc: DocumentText, source: dict) -> tuple[dict, str]:
    """corpus.json record and text for one document read by ``research.pages``."""
    text = PAGE_SEPARATOR.join(p.text for p in doc.pages)
    pages, chars, octets = [], 0, 0
    for index, page in enumerate(doc.pages):
        size = len(page.text.encode("utf-8"))
        pages.append({"number": page.number, "char_start": chars, "char_end": chars + len(page.text),
                      "byte_start": octets, "byte_end": octets + size, "sha256": page.sha256})
        chars += len(page.text) + (1 if index < len(doc.pages) - 1 else 0)
        octets += size + (1 if index < len(doc.pages) - 1 else 0)
    encoded = text.encode("utf-8")
    stem = Path(source["file"]).stem
    return ({"doc_id": doc.doc_id, "text_file": f"text/{stem}.txt", "text_sha256": _digest(encoded),
             "text_bytes": len(encoded), "text_chars": len(text), "pdf_file": source["file"],
             "pdf_sha256": doc.sha256, "pdf_bytes": source.get("bytes"), "pdf_url": source.get("pdf_url"),
             "permitted_operations": source.get("permitted_operations") or [], "pages": pages}, text)


def build(pdf_dir: Path, pdf_manifest: Path, out_dir: Path, *, corpus_id: str, page_hashes: Path | None = None) -> dict:
    """Read the SHA-256-verified PDFs page by page and write text files and corpus.json.

    ``page_hashes`` (``open-intelligence-page-hashes/v1``) is an earlier registration of the
    page texts; a difference stops the build, because another Poppler version would silently
    produce another representation. An existing corpus directory is never overwritten."""
    out_dir = Path(out_dir)
    if out_dir.exists() and any(out_dir.iterdir()):
        raise CorpusError(f"{out_dir} is not empty; a corpus version is never overwritten")
    manifest = read_manifest(pdf_manifest)
    documents = load_documents(pdf_dir, manifest)
    registered = None
    if page_hashes is not None:
        registered = json.loads(Path(page_hashes).read_text(encoding="utf-8"))["page_text_sha256"]
    entries, texts = [], {}
    for doc, source in zip(documents, manifest["documents"]):
        if registered is not None and registered.get(doc.doc_id) != [p.sha256 for p in doc.pages]:
            raise CorpusError(f"{doc.doc_id}: page texts differ from the registered page hashes "
                              f"({doc.tool}); use the Poppler version of the registration")
        entry, text = document_entry(doc, source)
        entries.append(entry)
        texts[entry["text_file"]] = text
    data = {"format": FORMAT, "corpus_id": corpus_id, "representation": REPRESENTATION,
            "representation_rule": "pdftotext -layout -enc UTF-8 per PDF page, form feeds removed, pages joined "
                                   "with one U+000C, UTF-8; byte offsets refer to the text file",
            "tool": documents[0].tool, "page_separator": "U+000C", "encoding": "utf-8",
            "source": {k: manifest.get(k) for k in ("source_release", "asset", "asset_sha256", "source_terms")},
            "pdf_manifest_sha256": _digest(Path(pdf_manifest).read_bytes()),
            "page_hash_registration": None if page_hashes is None else _digest(Path(page_hashes).read_bytes()),
            "totals": {"documents": len(entries), "pages": sum(len(e["pages"]) for e in entries),
                       "text_chars": sum(e["text_chars"] for e in entries),
                       "text_bytes": sum(e["text_bytes"] for e in entries)},
            "documents": entries}
    (out_dir / "text").mkdir(parents=True, exist_ok=True)
    for name, text in texts.items():
        (out_dir / name).write_bytes(text.encode("utf-8"))
    (out_dir / "corpus.json").write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return data


def load(directory: Path) -> Corpus:
    """Load a corpus; every text file and every page is checked against corpus.json."""
    directory = Path(directory)
    path = directory / "corpus.json"
    if not path.is_file():
        raise CorpusError(f"{path} not found")
    raw = path.read_bytes()
    manifest = json.loads(raw)
    if manifest.get("format") != FORMAT or manifest.get("representation") != REPRESENTATION:
        raise CorpusError("unknown corpus format or text representation")
    documents = []
    for entry in manifest["documents"]:
        data = (directory / entry["text_file"]).read_bytes()
        if _digest(data) != entry["text_sha256"]:
            raise CorpusError(f"{entry['text_file']}: SHA-256 differs from corpus.json; the text was changed")
        text = data.decode("utf-8")
        pages = []
        for page in entry["pages"]:
            part = text[page["char_start"]:page["char_end"]]
            if _digest(part.encode("utf-8")) != page["sha256"] \
                    or data[page["byte_start"]:page["byte_end"]] != part.encode("utf-8"):
                raise CorpusError(f"{entry['doc_id']} page {page['number']}: page range or hash is inconsistent")
            pages.append(Page(page["number"], part, page["sha256"]))
        view = DocumentText(entry["doc_id"], entry["pdf_sha256"], pages, manifest.get("tool") or "", entry.get("pdf_url"))
        documents.append(CorpusDocument(entry["doc_id"], text, entry, view))
    return Corpus(directory, manifest, documents, _digest(raw))


def verify_pdfs(corpus: Corpus, pdf_dir: Path) -> list[dict]:
    """Compare PDFs in ``pdf_dir`` with the digests of the corpus (the link text -> original)."""
    results = []
    for doc in corpus.documents:
        path = Path(pdf_dir) / doc.entry["pdf_file"]
        if not path.is_file():
            results.append({"doc_id": doc.doc_id, "status": "missing"})
            continue
        ok = _digest(path.read_bytes()) == doc.entry["pdf_sha256"]
        results.append({"doc_id": doc.doc_id, "status": "match" if ok else "DIFFERENT"})
    return results
