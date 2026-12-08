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
    tool, version = tool_of(representation)
    return {"text": text, "representation": representation, "tool": tool, "tool_version": version,
            "diagnostics": diagnostics}


TOOLS = ("pdftotext", "json-pointer", "html-text-extraction", "utf-8")


def tool_of(representation: str) -> tuple[str, str]:
    """(tool, tool version) that gains a text of this representation today (one of ``TOOLS``)."""
    if representation.startswith("pdftotext"):
        return "pdftotext", pdftotext_version()
    if representation.startswith("JSON field"):
        return "json-pointer", software_version()
    if representation == source_text.HTML_TEXT:
        return "html-text-extraction", f"{software_version()}, HTML text extraction revision {HTML_TEXT_REVISION}"
    return "utf-8", software_version()


# -- a text extraction that failed (schema 16, table ``text_failures``) ---------------------------------------
#
# The reason of a failed extraction is one code of this closed set, and the German sentence a person reads is
# derived from the code here, for the Redaktion and the command line alike (``redaktion/messages.py`` words the
# message of a running call with the same sentences). ``{n}`` stands for the one figure a code has: the limit that
# was passed, the return code, the signal. Nothing here repeats what an original or a child process wrote.
#
# To add a code: add it here with its sentence, raise it where the cause is known
# (``source_text.ExtractionFailed``), and the table's CHECK follows (``knowledge.store.TEXT_FAILURES_16`` is
# made from this set; ``_text_failures_16`` makes the table anew with its rows when its wording differs).
TEXT_JOB = "Textfassung und Suchindex nachholen"
_AGAIN = "Bitte erneut versuchen („" + TEXT_JOB + "“ auf der Seite des Dokuments)"
_PARTS = "Bitte das Dokument in kleineren Teilen aufnehmen."
_SETUP = "Das liegt an der Einrichtung des Rechners, nicht an der Datei; bitte die Einrichtung prüfen."
FAILURE_OTHER = "other"
NO_TEXT_LAYER = "Keine extrahierbare Textebene gefunden."
FAILURES = {
    # pdftotext ended with return code 1: error opening the PDF
    "pdf_not_opened":
        "Die Datei lässt sich nicht als PDF öffnen: Sie ist beschädigt, unvollständig oder mit einem Kennwort "
        "geschützt. Es wurde kein Text gewonnen. Bitte die Datei prüfen oder neu beschaffen; eine OCR-Fassung hilft "
        "hier nicht.",
    # return code 1, and pdftotext wrote the fixed phrase of a password (``source_text.PASSWORD_PHRASE``)
    "pdf_password":
        "pdftotext meldet, dass das PDF mit einem Kennwort geschützt ist; ohne das Kennwort lässt es sich nicht "
        "öffnen. Es wurde kein Text gewonnen. Bitte eine Fassung des Dokuments aufnehmen, die sich ohne Kennwort "
        "öffnen lässt.",
    # return code 3: error related to PDF permissions (by the manual; not confirmed by a run with a real PDF)
    "pdf_text_not_permitted": "Das PDF erlaubt das Entnehmen von Text nicht. Es wurde kein Text gewonnen.",
    # any other return code; {n}: the return code
    "pdftotext_failed":
        "pdftotext meldet einen Fehler (Code {n}), zum Beispiel ein PDF ohne Seiten. Es wurde kein Text gewonnen.",
    # {n}: the wall time limit in seconds
    "time_limit":
        "Die Textgewinnung aus dem PDF dauerte länger als die Zeitgrenze von {n} s und wurde abgebrochen. Es wurde "
        "kein Text gewonnen. " + _AGAIN + "; gelingt es wieder nicht, das Dokument in kleineren Teilen aufnehmen.",
    # {n}: the limit of the text output in MiB
    "text_limit":
        "Das PDF ergibt mehr Text, als die Grenze von {n} MiB zulässt; die Textgewinnung wurde abgebrochen. Es wurde "
        "kein Text gewonnen. " + _PARTS,
    # {n}: the CPU limit in seconds
    "cpu_limit":
        "Die Textgewinnung aus dem PDF brauchte mehr Rechenzeit als die Grenze von {n} s und wurde beendet. Es wurde "
        "kein Text gewonnen. " + _PARTS,
    # {n}: the memory budget in MiB (watched, not a hard limit)
    "memory_budget":
        "Die Textgewinnung aus dem PDF belegte mehr Arbeitsspeicher als das Budget von {n} MiB und wurde abgebrochen. "
        "Es wurde kein Text gewonnen. " + _PARTS,
    # the watch got no answer while the child ran
    "watch_lost":
        "Der Arbeitsspeicher der Textgewinnung ließ sich nicht mehr überwachen; sie wurde deshalb abgebrochen. Es wurde "
        "kein Text gewonnen. " + _AGAIN + ".",
    # {n}: the signal that ended the child
    "signal":
        "Die Textgewinnung (pdftotext) wurde von außen beendet (Signal {n}). Es wurde kein Text gewonnen. " + _AGAIN
        + "; gelingt es wieder nicht, die Datei prüfen.",
    "output_held":
        "Die Textgewinnung (pdftotext) ist beendet, ihre Ausgabe aber nicht: Ein Prozess, den sie gestartet hat, hält "
        "sie offen. Es wurde kein Text gewonnen. " + _AGAIN + "; gelingt es wieder nicht, die Installation von "
        "pdftotext (Poppler) prüfen.",
    "limits_not_set":
        "Die Textgewinnung wurde nicht gestartet, weil sich ihre Grenzen (Rechenzeit, Speicher) auf diesem Rechner "
        "nicht setzen ließen. Es wurde kein Text gewonnen. " + _SETUP,
    # the child could not be started isolated (``source_text._isolation``): no mechanism on this system, or it
    # was not applied; no unprotected run stands in for it
    "isolation_unavailable":
        "Die Textgewinnung wurde nicht gestartet, weil sich pdftotext auf diesem Rechner nicht abgeschottet starten "
        "ließ; ohne diesen Schutz wird kein PDF gelesen. Es wurde kein Text gewonnen. " + _SETUP,
    "memory_unreadable":
        "Auf diesem Rechner lässt sich nicht lesen, wie viel Arbeitsspeicher ein Prozess belegt; pdftotext liefe "
        "unüberwacht und wurde deshalb nicht gestartet. Es wurde kein Text gewonnen. " + _SETUP,
    "pdftotext_missing":
        "pdftotext (Poppler) ist auf diesem Rechner nicht installiert. Es wurde kein Text gewonnen. Bitte Poppler "
        "installieren und danach auf der Seite des Dokuments „" + TEXT_JOB + "“ wählen.",
    # pdftotext ended with 0 and gave no character that is not white space; why is not known and not guessed
    "no_text_layer":
        NO_TEXT_LAYER + " Es wurde kein Text gewonnen. Zum Zitieren wird eine Fassung des Dokuments gebraucht, aus "
        "der sich Text entnehmen lässt.",
    # a JSON original without a text at the field asked for
    "no_json_text": "Im JSON-Dokument steht an der genannten Stelle kein Text. Es wurde kein Text gewonnen.",
    # an HTML or plain-text original whose bytes are not text in its character encoding
    "text_not_decodable":
        "Die Datei lässt sich nicht als Text in ihrer Zeichenkodierung lesen. Es wurde kein Text gewonnen.",
    # every cause without a code of its own (an error nobody foresaw)
    FAILURE_OTHER: "Die Textgewinnung ist fehlgeschlagen; der Grund ist nicht näher erfasst. Es wurde kein Text "
                   "gewonnen. " + _AGAIN + ".",
}
FAILURE_CODES = tuple(FAILURES)
# For a code this version of the program does not know (a row written by a later one): no guess.
FAILURE_UNKNOWN = ("Die Textgewinnung ist fehlgeschlagen; der gespeicherte Grund ist dieser Programmversion nicht "
                   "bekannt. Es wurde kein Text gewonnen.")


# -- a run for the search index that its protection ended or refused (K3a, #198, F6; index table ``aborted``) -------
#
# Docling prepares an original for the search; it runs in a child within limits (``documents.docling_run``). When
# that child is ended or not started, the reason is one code of this set and a person reads the sentence derived
# from it here, with the same ``{n}``. Nothing here repeats what the original or the child wrote. What it costs is
# search hits, never a text version or evidence: those come from pdftotext.
_INDEX = "Die Aufbereitung für die Suche (Docling) "
_INDEX_KEPT = (" Aus diesem Lauf wurde nichts in den Suchindex übernommen; ein früherer Suchindex des Dokuments "
               "bleibt unverändert.")
INDEX_FAILURES = {
    "time_limit": _INDEX + "dauerte länger als die Zeitgrenze von {n} s und wurde abgebrochen." + _INDEX_KEPT
    + " " + _PARTS,
    "cpu_limit": _INDEX + "brauchte mehr Rechenzeit als die Grenze von {n} s und wurde beendet." + _INDEX_KEPT
    + " " + _PARTS,
    # {n}: the budget in MiB; watched, not a hard limit
    "memory_budget": _INDEX + "belegte mehr Arbeitsspeicher als das Budget von {n} MiB und wurde abgebrochen."
    + _INDEX_KEPT + " " + _PARTS,
    # also when the size of the folder could not be checked completely (a folder made unreadable): unchecked is over
    "temp_limit": _INDEX + "schrieb mehr als {n} MiB in ihren temporären Ordner oder ließ ihn so zurück, dass sich "
    "seine Größe nicht vollständig prüfen ließ, und wurde abgebrochen." + _INDEX_KEPT
    + " " + _PARTS,
    "file_limit": _INDEX + "schrieb eine Datei, die größer als die Grenze von {n} MiB ist, und wurde beendet."
    + _INDEX_KEPT + " " + _PARTS,
    "output_limit": _INDEX + "lieferte mehr als {n} MiB Ergebnis und wurde abgebrochen." + _INDEX_KEPT + " " + _PARTS,
    "output_invalid": _INDEX + "lieferte kein gültiges Ergebnis; es wurde verworfen." + _INDEX_KEPT + " " + _AGAIN
    + ".",
    # {n}: the return code of the child
    "docling_failed": _INDEX + "endete mit einem Fehler (Code {n}), zum Beispiel bei einer beschädigten Datei."
    + _INDEX_KEPT + " " + _AGAIN + "; gelingt es wieder nicht, die Datei prüfen.",
    "signal": _INDEX + "wurde von außen beendet (Signal {n})." + _INDEX_KEPT + " " + _AGAIN + ".",
    "output_held": _INDEX + "ist beendet, ihre Ausgabe aber nicht: Ein Prozess, den sie gestartet hat, hält sie offen."
    + _INDEX_KEPT + " " + _AGAIN + ".",
    "watch_lost": "Der Arbeitsspeicher der Aufbereitung für die Suche (Docling) ließ sich nicht mehr überwachen; sie "
    "wurde deshalb abgebrochen." + _INDEX_KEPT + " " + _AGAIN + ".",
    # also when the memory guard of the worker could not be switched on (``docling_child._memory_guard``)
    "limits_not_set": _INDEX + "wurde nicht ausgeführt, weil sich ihre Grenzen oder ihre Überwachung des "
    "Arbeitsspeichers auf diesem Rechner nicht einrichten ließen." + _INDEX_KEPT + " " + _SETUP,
    "isolation_unavailable": _INDEX + "wurde nicht gestartet, weil sie sich auf diesem Rechner nicht abgeschottet "
    "starten ließ; ohne diesen Schutz läuft Docling nicht." + _INDEX_KEPT + " " + _SETUP,
    "memory_unreadable": _INDEX + "wurde nicht gestartet: Auf diesem Rechner lässt sich nicht lesen, wie viel "
    "Arbeitsspeicher ein Prozess belegt, sie liefe also unüberwacht." + _INDEX_KEPT + " " + _SETUP,
    "no_store": _INDEX + "wurde nicht gestartet, weil kein Speicher angegeben war, in dem sie arbeiten kann."
    + _INDEX_KEPT,
    "docling_unavailable": _INDEX + "wurde nicht ausgeführt: Docling oder seine lokalen Modelle "
    "(OI_DOCLING_ARTIFACTS) sind nicht verfügbar." + _INDEX_KEPT + " " + _SETUP,
    # macOS and Linux: any memory error in the worker, also one Docling would catch (``docling_child._memory_guard``)
    "memory_exhausted": _INDEX + "bekam nicht genug Arbeitsspeicher und wurde abgebrochen." + _INDEX_KEPT + " "
    + _PARTS,
}
INDEX_FAILURE_UNKNOWN = (_INDEX + "wurde abgebrochen; der gespeicherte Grund ist dieser Programmversion nicht bekannt."
                         + _INDEX_KEPT)


def index_failure_note(aborted: dict) -> str:
    """The German sentence for a run for the search index that was ended or refused (``aborted`` of the
    document index, or ``code`` and ``number`` alone), derived from its code."""
    wording = INDEX_FAILURES.get(aborted.get("code"))
    if wording is None:
        return INDEX_FAILURE_UNKNOWN
    number = aborted.get("number")
    return wording.replace("{n}", f"{number:g}" if isinstance(number, (int, float)) else "?")


# What ``knowledge text repair`` says when the file of a text version cannot be written again: today's tool gives
# another text of the original than the stored one, or none. Fixed; the reason follows as a code, never as text.
NOT_RESTORABLE = "Nicht exakt wiederherstellbar."


def failure_of(error: BaseException) -> tuple[str, int | float | None]:
    """(code, number) of the error that ended a text extraction: what ``source_text.ExtractionFailed`` names, a
    text that cannot be decoded, else ``FAILURE_OTHER``. Read from the type and the fields of the error, never
    from its message."""
    code, number = getattr(error, "code", None), getattr(error, "number", None)
    if isinstance(error, source_text.ExtractionFailed) and code in FAILURES:
        return code, number if isinstance(number, (int, float)) and not isinstance(number, bool) else None
    if isinstance(error, UnicodeDecodeError):
        return "text_not_decodable", None
    return FAILURE_OTHER, None


def failure_note(failure: dict) -> str:
    """The German sentence for a failed text extraction (a row of ``text_failures``, or ``code`` and ``number``
    alone), derived from its code; a general sentence for a code not known here."""
    wording = FAILURES.get(failure.get("code"))
    if wording is None:
        return FAILURE_UNKNOWN
    number = failure.get("number")
    return wording.replace("{n}", f"{number:g}" if isinstance(number, (int, float)) else "?")


def page_of(text: str, start: int) -> int | None:
    """Page number of a character offset in a text whose pages are separated by form feeds: one more than the
    form feeds before it. That is right for a text in which every page ends with a form feed (pdftotext) and for
    one in which form feeds stand between pages, so it never had the error ``pages_of`` corrects, and the page
    stored with a piece of evidence is not affected by that correction."""
    return text.count("\f", 0, start) + 1 if "\f" in text else None


def pages_of(text: str) -> int | None:
    """The number of pages of a text whose pages are divided by form feeds; None for a text without a form feed
    (nothing is known about its pages).

    pdftotext **ends** every page with a form feed, the last one too. So a form feed at the very end of the text
    ends the last page and begins no further one; text after the last form feed is a page of its own (a page whose
    end was not written, or a text in which form feeds stand between pages). A page may be empty: every form feed
    ends one.

    This is the value stored as ``text_versions.pages`` from this correction on. Before it the column held one
    more for every text that ends with a form feed, which is every text of pdftotext (three pages were stored as
    four). Rows are never rewritten, so the column of an older row keeps that value, and nothing tells an older
    row from a newer one. Therefore **nothing shown to a person reads the column**: what is shown is counted from
    the stored text itself (``page_statistics``), which is right for rows of either time."""
    if "\f" not in text:
        return None
    return text.count("\f") + (0 if text.endswith("\f") else 1)


def page_statistics(text: str, representation: str) -> dict | None:
    """{pages, with_text, without_text} of a text version read by pdftotext, counted from its text by the rule of
    ``pages_of``; a page is ``with_text`` when it holds a character that is not white space. None where that is
    not reliable, which is shown as „unbekannt“: a text of another representation (no PDF, or an earlier way of
    reading one), and a pdftotext text without any form feed (pages are expected there and none is marked).

    **A hint, not a proof of completeness.** It counts the pages the text shows. pdftotext can leave out a page
    without any message (B-21: a page tree that names fewer pages than it has), and then that page is missing
    here too. A page without text is not said to be scanned: it may be an image, empty, or not readable."""
    if representation != source_text.PDF_TEXT or "\f" not in text:
        return None
    pages = text.split("\f")
    if pages[-1] == "":
        pages.pop()
    with_text = sum(1 for page in pages if page.strip())
    return {"pages": len(pages), "with_text": with_text, "without_text": len(pages) - with_text}


PAGES_UNKNOWN = "Seiten: unbekannt (für diese Textfassung nicht verlässlich feststellbar)."


def page_note(statistics: dict | None) -> str:
    """The German sentence for ``page_statistics``: the three numbers and that they are a hint, or „unbekannt“."""
    if statistics is None:
        return PAGES_UNKNOWN
    return (f"Seiten laut Textfassung: {statistics['pages']}, davon {statistics['with_text']} mit Text, "
            f"{statistics['without_text']} ohne Text. Hinweis aus den Seitenenden des gewonnenen Texts, kein Nachweis "
            "der Vollständigkeit: Eine Seite kann fehlen, ohne dass pdftotext etwas meldet.")
