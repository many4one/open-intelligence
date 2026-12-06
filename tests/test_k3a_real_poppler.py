"""K3a (#198, 4.10): the German messages of the PDF text extraction, checked with the **installed** ``pdftotext``
(Poppler) and small PDFs that are really defective, not with the program that stands in for it elsewhere
(``test_k3a_child_process``, ``test_k3a_messages``).

The PDFs are built here, in memory, by ``pdf`` (no binary file in the repository). Each is stored as an original
and its text is asked for the two ways a person has: ``KnowledgeStore.prepare_text`` (``knowledge text prepare``)
and the job „Textfassung und Suchindex nachholen“ of the Redaktion. What is asserted is the German sentence a
person reads, literally, and that no text version is stored for a PDF that gave none.

What the installed program does with these files (Poppler 26.11 on macOS; return codes as its manual names them):

- bytes that only begin like a PDF, and a PDF cut off in the middle: return code 1;
- a PDF whose page tree has no page: return code 99;
- a page that is only an image (a scan) and a page without content: return code 0 and no text; today both are
  "no usable text layer" by the rule of fewer than 100 characters of text, which also catches an intact PDF
  with a very short text (``test_a_short_text_is_told_as_no_text_layer``: recorded as it is, not judged here);
- an intact text PDF: return code 0 and its text.

Skipped where ``pdftotext`` is not installed. Another version of Poppler may answer a defective file with another
return code; then the test that names the file fails and says which code came."""

import html
import re
import shutil
import subprocess
import zlib

import pytest

from open_intelligence import cli_common
from open_intelligence.acquisition.common import LOCAL_FILE, private_file_restrictions
from open_intelligence.data.original_store import OriginalRecord
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.documents import source_text
from open_intelligence.knowledge import texts
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from open_intelligence.redaktion.messages import german
from protection_fixtures import AUTHORITY
from test_k3a_messages import BUTTON, FAILED, NO_TEXT_LAYER, NOT_OPENED
from test_k3a_text_reuse import Extractions, redaktion, send

pytestmark = pytest.mark.skipif(shutil.which("pdftotext") is None,
                                reason="pdftotext (Poppler) is not installed: the German PDF messages are checked "
                                       "against the real program only where it is")

LINE = "Seite {}, Zeile {}: Ein Dokument mit Textebene, wie es in Lesereihenfolge steht."


def text_page(number: int, lines: int = 12) -> bytes:
    """The content stream of a page with ``lines`` lines of text."""
    return "\n".join(f"BT /F1 11 Tf 50 {780 - 14 * i} Td ({LINE.format(number, i)}) Tj ET"
                     for i in range(lines)).encode("latin-1")


IMAGE_ONLY = b"q 495 0 0 742 50 50 cm /Im0 Do Q"       # the page shows one image and has no text (a scan)


def pdf(pages: list[bytes | None], *, compress: bool = False) -> bytes:
    """A small PDF 1.4 with one page for every entry of ``pages``: its content stream, or None for a page without
    any content. Every page may use the font F1 (Helvetica) and the image Im0 (4 × 4 gray pixels). Format-specific
    on purpose: just enough of a PDF for ``pdftotext`` to read it without a complaint."""
    count = len(pages)
    font, image = 3 + 2 * count, 4 + 2 * count
    objects = {1: b"<< /Type /Catalog /Pages 2 0 R >>",
               2: f"<< /Type /Pages /Kids [{' '.join(f'{3 + 2 * i} 0 R' for i in range(count))}] "
                  f"/Count {count} >>".encode(),
               font: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"}

    def stream(data: bytes, more: str = "") -> bytes:
        if compress:
            data, more = zlib.compress(data), more + " /Filter /FlateDecode"
        return f"<< /Length {len(data)}{more} >>\nstream\n".encode() + data + b"\nendstream"
    for i, content in enumerate(pages):
        objects[3 + 2 * i] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 {font} 0 R >> "
            f"/XObject << /Im0 {image} 0 R >> >>" + (f" /Contents {4 + 2 * i} 0 R" if content is not None else "")
            + " >>").encode()
        objects[4 + 2 * i] = stream(content or b"")
    objects[image] = stream(bytes([255, 0, 0, 255] * 4), " /Type /XObject /Subtype /Image /Width 4 /Height 4 "
                                                         "/ColorSpace /DeviceGray /BitsPerComponent 8")
    out, offsets = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"), {}
    for number in sorted(objects):
        offsets[number] = len(out)
        out += f"{number} 0 obj\n".encode() + objects[number] + b"\nendobj\n"
    start, size = len(out), max(objects) + 1
    out += f"xref\n0 {size}\n".encode() + b"0000000000 65535 f \n"
    out += b"".join(f"{offsets[number]:010d} 00000 n \n".encode() for number in range(1, size))
    out += f"trailer\n<< /Size {size} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode()
    return bytes(out)


GOOD = pdf([text_page(1), text_page(2), text_page(3)])
# name -> (the bytes, the return code of the real pdftotext, the German sentence or None for a text version)
CASES = {
    "garbage with a %PDF header": (b"%PDF-1.7\n" + b"das ist kein PDF, nur Text. " * 200, 1, NOT_OPENED),
    "random bytes with a %PDF header": (b"%PDF-1.4\n" + bytes(range(256)) * 16, 1, NOT_OPENED),
    "a real PDF cut off in the middle": (GOOD[:len(GOOD) // 2], 1, NOT_OPENED),
    "a real PDF cut off in its first objects": (GOOD[:len(GOOD) // 20], 1, NOT_OPENED),
    "no pages": (pdf([]), 99, FAILED.format(99)),
    "a scanned page (image only)": (pdf([IMAGE_ONLY]), 0, NO_TEXT_LAYER),
    "three scanned pages (image only)": (pdf([IMAGE_ONLY] * 3), 0, NO_TEXT_LAYER),
    "a page without content": (pdf([None]), 0, NO_TEXT_LAYER),
    "an intact text PDF": (GOOD, 0, None),
    "an intact text PDF with compressed streams": (pdf([text_page(1), text_page(2)], compress=True), 0, None),
}
REFUSED = [name for name, (_, _, wording) in CASES.items() if wording is not None]
READ = [name for name, (_, _, wording) in CASES.items() if wording is None]


class Store:
    """A store with one workspace; PDFs are stored in it as a person's upload is."""

    def __init__(self, folder):
        self.root = folder / "store"
        WorkspaceRegistry(self.root).create("fall", actor="jutta", purpose="K3a", protection="standard")
        self.ctx = cli_common.context(str(self.root), "fall")
        self.knowledge = KnowledgeStore(self.ctx, AUTHORITY)

    def put(self, content: bytes):
        record = OriginalRecord(content, LOCAL_FILE, "document", "gutachten.pdf", "https://example.test/gutachten.pdf",
                                "https://example.test/gutachten.pdf", "2026-12-06T10:00:00+00:00", "application/pdf",
                                200, {})
        return self.ctx.originals().put(record, restrictions=private_file_restrictions(),
                                        authority=AUTHORITY).retrieval


@pytest.fixture
def store(tmp_path):
    assert "pdftotext" in (shutil.which("pdftotext") or "")
    texts.pdftotext_version.cache_clear()       # the version of the installed program, not of a stand-in before
    try:
        yield Store(tmp_path)
    finally:
        texts.pdftotext_version.cache_clear()


def readable(page: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", page))


@pytest.mark.parametrize("name", list(CASES))
def test_the_installed_pdftotext_answers_each_file_as_the_messages_assume(name):
    """The premise of the messages, shown on the program itself as ``_pdf_text`` calls it (the PDF on standard
    input, the text on standard output): its return code, and whether it wrote text."""
    content, code, wording = CASES[name]
    done = subprocess.run([shutil.which("pdftotext"), "-enc", "UTF-8", "-", "-"], input=content, capture_output=True,
                          timeout=60, check=False)
    assert done.returncode == code, f"{name}: return code {done.returncode}, the messages assume {code}"
    written = done.stdout.decode("utf-8", errors="replace").strip()
    if wording is None:
        assert LINE.format(1, 0) in written and len(written) >= 100
    else:
        assert written == "", f"{name}: the program wrote {len(written)} characters of text"


@pytest.mark.parametrize("name", REFUSED)
def test_prepare_text_says_in_german_why_a_defective_pdf_gave_no_text(store, name):
    content, code, wording = CASES[name]
    original = store.put(content)
    with pytest.raises(KnowledgeError) as refused:
        store.knowledge.prepare_text(original.sha256, actor="jutta")
    english = str(refused.value)
    assert english.startswith(f"no text for {original.sha256[:12]}: {original.retrieval_id[:12]}: ")
    if code:
        assert f"(return code {code})" in english and "nothing of its text is used" in english
        assert "scanned" not in english
    assert german(english) == f"Original {original.sha256[:12]}: {wording}"
    assert "Syntax" not in english + german(english)        # nothing of what pdftotext wrote to standard error
    assert store.knowledge.text_versions_of(original.sha256) == []


@pytest.mark.parametrize("name", REFUSED)
def test_the_job_of_the_redaktion_says_in_german_why_a_defective_pdf_gave_no_text(store, tmp_path, monkeypatch, name):
    """A person starts „Textfassung und Suchindex nachholen“ for the PDF. The page the job leads to and the page
    of the document, opened again, say why there is no text version."""
    content, _, wording = CASES[name]
    original = store.put(content)
    app, client = redaktion(store, tmp_path)
    seen = Extractions(monkeypatch, app)
    assert f'<button type="submit">{BUTTON}</button>' in client.get(f"/quelle/{original.retrieval_id}").text
    started = send(app, client, "POST", f"/quelle/{original.retrieval_id}/verarbeiten")
    assert started.status_code == 303
    seen.finish()
    done = client.get(started.headers["location"])
    assert done.status_code == 303 and done.headers["location"].startswith(f"/quelle/{original.retrieval_id}?ok=")
    expected = f"Original {original.sha256[:12]}: {wording}"
    after = readable(client.get(done.headers["location"]).text)
    assert f"keine Textfassung: {expected}" in after
    again = readable(client.get(f"/quelle/{original.retrieval_id}").text)
    assert f"Noch keine Textfassung. Letzter Versuch: {expected} Ohne Textfassung lässt sich ein Zitat nicht " \
           "prüfen." in again
    assert "Syntax" not in after + again and "return code" not in after + again
    assert store.knowledge.text_versions_of(original.sha256) == []


@pytest.mark.parametrize("name", READ)
def test_prepare_text_stores_the_text_of_an_intact_pdf(store, name):
    content, _, _ = CASES[name]
    original = store.put(content)
    version = store.knowledge.prepare_text(original.sha256, actor="jutta")
    text = store.knowledge.read_text(version["id"])
    pages = content.count(b"/Type /Page ")
    assert LINE.format(1, 0) in text and LINE.format(pages, 11) in text
    assert version["representation"] == source_text.PDF_TEXT and text.count("\f") == pages
    assert re.fullmatch(r"pdftotext version \d+\.\d+\.\d+", version["tool_version"]), version["tool_version"]


@pytest.mark.parametrize("name", READ)
def test_the_job_of_the_redaktion_stores_the_text_of_an_intact_pdf(store, tmp_path, monkeypatch, name):
    content, _, _ = CASES[name]
    original = store.put(content)
    app, client = redaktion(store, tmp_path)
    seen = Extractions(monkeypatch, app)
    started = send(app, client, "POST", f"/quelle/{original.retrieval_id}/verarbeiten")
    assert started.status_code == 303
    seen.finish()
    done = client.get(started.headers["location"])
    assert done.status_code == 303
    after = readable(client.get(done.headers["location"]).text)
    [version] = store.knowledge.text_versions_of(original.sha256)
    assert "keine Textfassung" not in after and "Noch keine Textfassung" not in after
    assert f"Textfassung T{version['id']}" in after and f"{version['chars']} Zeichen" in after
    assert LINE.format(1, 0) in store.knowledge.read_text(version["id"])


def test_a_short_text_is_told_as_no_text_layer(store):
    """Recorded, not judged (the rule of 100 characters is not changed here): an intact PDF whose one page has a
    real text layer of a few words is refused with the sentence for a scanned document."""
    content = pdf([b"BT /F1 11 Tf 50 780 Td (Kurz.) Tj ET"])
    done = subprocess.run([shutil.which("pdftotext"), "-enc", "UTF-8", "-", "-"], input=content, capture_output=True,
                          timeout=60, check=False)
    assert done.returncode == 0 and done.stdout.decode("utf-8").strip() == "Kurz."
    original = store.put(content)
    with pytest.raises(KnowledgeError) as refused:
        store.knowledge.prepare_text(original.sha256, actor="jutta")
    assert german(str(refused.value)) == f"Original {original.sha256[:12]}: {NO_TEXT_LAYER}"
