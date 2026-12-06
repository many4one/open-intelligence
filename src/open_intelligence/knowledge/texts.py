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


# The columns of a text version that say what the parser reported while its text was gained (schema 16, finding
# B-21): four counts by class, whether standard error was read whole, and the mark that follows from them. All
# NULL: nothing is known. Numbers only; no column takes text.
DIAGNOSTIC_COUNTS = {"syntax_errors": "diag_syntax_errors", "internal_errors": "diag_internal_errors",
                     "syntax_warnings": "diag_syntax_warnings", "other": "diag_other"}
DIAGNOSTIC_COLUMNS = (*DIAGNOSTIC_COUNTS.values(), "diag_complete", "possibly_incomplete")
DIAGNOSTICS_NONE, DIAGNOSTICS_FOUND, DIAGNOSTICS_UNKNOWN = "none", "found", "unknown"


def diagnostic_values(diagnostics: dict | None) -> dict:
    """The six columns of a text version for what ``source_text.observed`` returned: every one NULL where nothing
    was observed, else the counts, ``diag_complete`` and ``possibly_incomplete`` (1 exactly when a line was
    counted or standard error was not read whole)."""
    if diagnostics is None:
        return dict.fromkeys(DIAGNOSTIC_COLUMNS)
    counts = {column: int(diagnostics[name]) for name, column in DIAGNOSTIC_COUNTS.items()}
    complete = 1 if diagnostics["complete"] else 0
    return {**counts, "diag_complete": complete, "possibly_incomplete": int(sum(counts.values()) > 0 or not complete)}


def diagnostics_of(version: dict) -> dict:
    """What a text version says about the reading of its original, as one of three states that are never merged:

    - ``none``: the parser reported nothing (no proof that the text is complete);
    - ``found``: it reported something, or its messages were not read whole: the text is possibly incomplete,
      and by how much cannot be told; ``total`` lines, of them ``errors`` (Syntax Error, Internal Error);
      ``at_least``: the counts are lower bounds;
    - ``unknown``: nothing was recorded (a text version from before schema 16, an original that is not a PDF).
      That is not "no errors".

    The counts are what the child process wrote, not the result of a check (``source_text.Diagnostics``)."""
    values = [version.get(column) for column in DIAGNOSTIC_COLUMNS]
    if any(value is None for value in values):
        return {"state": DIAGNOSTICS_UNKNOWN, "possibly_incomplete": None}
    counts = {name: version[column] for name, column in DIAGNOSTIC_COUNTS.items()}
    total = sum(counts.values())
    if not version["possibly_incomplete"]:
        return {"state": DIAGNOSTICS_NONE, "possibly_incomplete": False}
    return {"state": DIAGNOSTICS_FOUND, "possibly_incomplete": True, "total": total, **counts,
            "errors": counts["syntax_errors"] + counts["internal_errors"], "at_least": not version["diag_complete"]}


def diagnostics_note(version: dict, *, every_state: bool = False) -> str | None:
    """The German sentence about the reading of a text version's original. By default only where the text is
    possibly incomplete (``found``), so pages are not cluttered; with ``every_state`` also for the two other
    states, each in its own words: neither says that the text is complete, and "nothing recorded" never reads
    as "no errors"."""
    found = diagnostics_of(version)
    if found["state"] == DIAGNOSTICS_FOUND:
        if not found["total"]:
            return ("Die Meldungen von pdftotext wurden nicht vollständig gelesen; der Text kann unvollständig sein "
                    "(Umfang nicht feststellbar).")
        only_errors = found["errors"] == found["total"]
        number = found["errors"] if only_errors else found["total"]
        word = "Fehler" if only_errors else ("Meldung" if number == 1 else "Meldungen")
        return (f"pdftotext meldete beim Lesen {'mindestens ' if found['at_least'] else ''}{number} {word}; der Text "
                "kann unvollständig sein (Umfang nicht feststellbar).")
    if not every_state:
        return None
    if found["state"] == DIAGNOSTICS_NONE:
        return "pdftotext meldete keine Fehler; das ist kein Nachweis der Vollständigkeit."
    return ("Meldungen des Leseprogramms sind für diese Textfassung nicht erfasst; das sagt nichts über Fehler oder "
            "Vollständigkeit.")


def extract(retrieval, content: bytes, pointer: str | None) -> dict:
    """{text, representation, tool, tool_version, diagnostics} of a stored original, as cases compare it.
    ``diagnostics``: what the parser reported while the text was gained (``source_text.observed``), None where
    nothing was observed."""
    text, representation, diagnostics = source_text.observed(retrieval, content, pointer or None)
    if representation.startswith("pdftotext"):
        tool, version = "pdftotext", pdftotext_version()
    elif representation.startswith("JSON field"):
        tool, version = "json-pointer", software_version()
    elif representation == source_text.HTML_TEXT:
        tool, version = "html-text-extraction", f"{software_version()}, HTML text extraction revision " \
                                                f"{HTML_TEXT_REVISION}"
    else:
        tool, version = "utf-8", software_version()
    return {"text": text, "representation": representation, "tool": tool, "tool_version": version,
            "diagnostics": diagnostics}


def page_of(text: str, start: int) -> int | None:
    """Page number of a character offset in a text whose pages are separated by form feeds."""
    return text.count("\f", 0, start) + 1 if "\f" in text else None
