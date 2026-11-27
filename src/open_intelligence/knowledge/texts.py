"""Text versions: the text a piece of evidence is checked against, stored for good.

The text of an original is produced the way cases compare it (``documents.source_text.text_of``): a JSON
field, ``pdftotext`` for a PDF, the deterministic HTML text extraction for HTML, else the UTF-8 text. For a PDF the
result depends on the installed Poppler version, so the text itself is kept (ADR-068): a quote check
against a stored text version can always be repeated, even when the tool is gone or has changed.
Re-extracting with today's tool shows whether the text would still come out the same.
"""

from __future__ import annotations

from functools import lru_cache
from importlib import metadata
import subprocess

from open_intelligence.ai.document import HTML_TEXT_REVISION
from open_intelligence.documents import source_text


@lru_cache(maxsize=1)
def pdftotext_version() -> str:
    """The installed pdftotext version line, e.g. "pdftotext version 25.02.0"; "unknown" if absent."""
    try:
        done = subprocess.run(["pdftotext", "-v"], capture_output=True, timeout=30, check=False)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return "unknown"
    lines = (done.stderr or done.stdout).decode("utf-8", errors="replace").splitlines()
    return lines[0].strip() if lines else "unknown"


def software_version() -> str:
    try:
        return f"open-intelligence {metadata.version('open-intelligence')}"
    except metadata.PackageNotFoundError:
        return "open-intelligence (version unknown)"


def extract(retrieval, content: bytes, pointer: str | None) -> dict:
    """{text, representation, tool, tool_version} of a stored original, as cases compare it."""
    text, representation = source_text.text_of(retrieval, content, pointer or None)
    if representation.startswith("pdftotext"):
        tool, version = "pdftotext", pdftotext_version()
    elif representation.startswith("JSON field"):
        tool, version = "json-pointer", software_version()
    elif representation == source_text.HTML_TEXT:
        tool, version = "html-text-extraction", f"{software_version()}, HTML text extraction revision " \
                                                f"{HTML_TEXT_REVISION}"
    else:
        tool, version = "utf-8", software_version()
    return {"text": text, "representation": representation, "tool": tool, "tool_version": version}


def page_of(text: str, start: int) -> int | None:
    """Page number of a character offset in a text whose pages are separated by form feeds."""
    return text.count("\f", 0, start) + 1 if "\f" in text else None
