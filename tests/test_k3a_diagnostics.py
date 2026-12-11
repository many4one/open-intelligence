"""K3a (#198), finding B-21: a text that may be incomplete is marked.

``pdftotext`` answers a PDF that is damaged inside (with an intact trailer) with return code 0 and the text it
could still read; what it complains about goes to standard error. Since schema 16 every text version says what the
parser reported while its text was gained: the lines of standard error **counted by class** (Syntax Error, Internal
Error, Syntax Warning, other), whether standard error was read whole, and the mark „possibly incomplete“. The text
of standard error is never stored, shown or logged.

Three states that are never merged:

1. the parser reported nothing (**no** proof that the text is complete: a PDF whose page tree names one page less
   loses that page without any message, shown here with the real program);
2. it reported something: the text version is stored and can be used, and it stays marked as possibly incomplete on
   the page of the document, of the text version and of a claim that rests on it, on the command line, as a notice
   (not an obstacle) before the approval of an article and in the preflight, and in the manifest of an export;
3. nothing is recorded (NULL): every text version made before schema 16, and every original that is not a PDF.
   That never reads as „no errors“.

The first part runs the **installed** ``pdftotext`` on PDFs built here (skipped where it is not installed); the
second part puts a program in its place that writes chosen lines to standard error, for exact counts and for the
search for anything of standard error in the store, in messages and in logs."""

import json
import logging
import os
from pathlib import Path
import re
import shutil
import sqlite3
import sys
from types import SimpleNamespace

import pytest

from open_intelligence import cli_common
from open_intelligence.acquisition.common import LOCAL_FILE, private_file_restrictions, public_restrictions
from open_intelligence.data import sqlite_schema
from open_intelligence.data.original_store import OriginalRecord
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.documents import source_text
from open_intelligence.knowledge import cli as knowledge_cli, texts
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.export import Exporter
from open_intelligence.knowledge.store import KnowledgeStore
from test_k3a_real_poppler import pdf, readable, text_page
from test_k3a_schema16 import held_at_15, put_html, put_text, version_of
from test_k3a_text_reuse import redaktion, reviewed, send
from test_redaktion_library import EVERYTHING

REAL = pytest.mark.skipif(shutil.which("pdftotext") is None,
                          reason="pdftotext (Poppler) is not installed: what the real program reports about a damaged "
                                 "PDF is checked only where it is")
COLUMNS = ("diag_syntax_errors", "diag_internal_errors", "diag_syntax_warnings", "diag_other", "diag_complete",
           "possibly_incomplete")
MARKED = re.compile(r"pdftotext meldete beim Lesen (mindestens )?(\d+) (Fehler|Meldung|Meldungen); der Text kann "
                    r"unvollständig sein \(Umfang nicht feststellbar\)\.")
NOTHING_REPORTED = "pdftotext meldete keine Fehler; das ist kein Nachweis der Vollständigkeit."
NOT_RECORDED = "nicht erfasst"
PURPOSE = "Weitergabe an die Redaktion"


def state_of(version: dict) -> tuple:
    """The six values of a text version, in the order of ``COLUMNS`` (None for a column that does not exist)."""
    return tuple(version.get(column) for column in COLUMNS)


class Store:
    def __init__(self, folder):
        self.root = folder / "store"
        WorkspaceRegistry(self.root).create("fall", actor="jutta", purpose="K3a", protection="standard")
        self.ctx = cli_common.context(str(self.root), "fall")
        self.knowledge = KnowledgeStore(self.ctx, EVERYTHING)

    def put(self, content: bytes, *, public: bool = False, name: str = "gutachten.pdf"):
        """A PDF original: a person's upload in the workspace, or a document of the public area."""
        ctx = cli_common.context(str(self.root), None) if public else self.ctx
        record = OriginalRecord(content, "sec" if public else LOCAL_FILE, "document", name,
                                f"https://example.test/{name}", f"https://example.test/{name}",
                                "2026-12-06T10:00:00+00:00", "application/pdf", 200, {})
        return ctx.originals().put(record, restrictions=public_restrictions() if public
                                   else private_file_restrictions(), authority=EVERYTHING).retrieval

    def text(self, version: dict) -> str:
        return self.knowledge.read_text(version["id"])


# -- the real program -------------------------------------------------------------------------------------------

PAGES = [text_page(number, 30) for number in range(1, 5)]
INTACT = pdf(PAGES)


def garbled() -> bytes:
    """Compressed streams, 40 bytes in the middle of the stream of page 2 changed in place (no length changes)."""
    data = pdf(PAGES, compress=True)
    start, end = [(m.start(1), m.end(1)) for m in re.finditer(rb"stream\n(.*?)\nendstream", data, flags=re.S)][1]
    middle = start + (end - start) // 2
    return data[:middle] + bytes(byte ^ 0x5A for byte in data[middle:middle + 40]) + data[middle + 40:]


def one_reference_wrong() -> bytes:
    """Page 2 names its content by a generation that does not exist (same length; nothing else changes)."""
    assert INTACT.count(b"/Contents 6 0 R") == 1
    return INTACT.replace(b"/Contents 6 0 R", b"/Contents 6 1 R")


def one_page_less_counted() -> bytes:
    assert INTACT.count(b"/Count 4") == 1
    return INTACT.replace(b"/Count 4", b"/Count 3")


@pytest.fixture
def real(tmp_path):
    texts.pdftotext_version.cache_clear()       # the version of the installed program, not of a stand-in before
    try:
        made = Store(tmp_path)
        made.whole = made.knowledge.prepare_text(made.put(INTACT, name="ganz.pdf").sha256, actor="jutta")
        yield made
    finally:
        texts.pdftotext_version.cache_clear()


@REAL
def test_real_an_intact_pdf_is_recorded_as_read_without_a_message_which_proves_nothing(real):
    assert state_of(real.whole) == (0, 0, 0, 0, 1, 0), "state 1: counts of zero, read whole, not marked"
    assert real.whole["chars"] == len(real.text(real.whole)) and real.text(real.whole).count("\f") == 4
    assert texts.diagnostics_note(real.whole) is None, "no sentence on a page where nothing was reported"
    assert texts.diagnostics_note(real.whole, every_state=True) == NOTHING_REPORTED


@REAL
def test_real_a_pdf_damaged_inside_loses_text_and_is_stored_marked_with_its_syntax_errors(real):
    version = real.knowledge.prepare_text(real.put(garbled()).sha256, actor="jutta")
    assert version["chars"] < real.whole["chars"], "this damage loses text (return code 0 all the same)"
    syntax, internal, warnings, other, complete, marked = state_of(version)
    assert marked == 1, "a text version of a PDF that pdftotext complained about is stored without any mark"
    assert syntax >= 1 and (internal, warnings, other, complete) == (0, 0, 0, 1)
    note = MARKED.fullmatch(texts.diagnostics_note(version))
    assert note and (note.group(1), int(note.group(2)), note.group(3)) == (None, syntax, "Fehler")
    # stored and usable for research: a quote of what was read is verified in it
    line = "Seite 1, Zeile 3: Ein Dokument mit Textebene"
    claim = real.knowledge.add_claim_with_quote("Das Dokument hat eine Textebene.", kind="quellenaussage",
                                                rendering="sinngemaess", actor="jutta",
                                                sha256=version["original_sha256"], quote=line)
    assert real.knowledge.evidence(claim["claim"])[0]["quote_status"] == "verified"


@REAL
def test_real_text_is_lost_with_nothing_but_an_internal_error(real):
    version = real.knowledge.prepare_text(real.put(one_reference_wrong()).sha256, actor="jutta")
    assert version["chars"] < real.whole["chars"]
    assert state_of(version) == (0, 1, 0, 0, 1, 1), "one Internal Error, no Syntax Error, marked"
    assert MARKED.fullmatch(texts.diagnostics_note(version)).group(2, 3) == ("1", "Fehler")


@REAL
def test_real_a_message_without_any_loss_marks_the_text_and_refuses_nothing(real):
    pages = [PAGES[0], PAGES[1] + b"\nXYZ", PAGES[2], PAGES[3]]          # one operator pdftotext does not know
    version = real.knowledge.prepare_text(real.put(pdf(pages)).sha256, actor="jutta")
    assert real.text(version) == real.text(real.whole), "nothing is lost"
    assert state_of(version) == (1, 0, 0, 0, 1, 1), "marked all the same: the count says nothing about the extent"
    assert version["id"] and real.knowledge.text_versions_of(version["original_sha256"])[0]["id"] == version["id"]


@REAL
def test_real_a_page_is_lost_without_any_message_so_no_message_is_no_proof_of_completeness(real):
    version = real.knowledge.prepare_text(real.put(one_page_less_counted()).sha256, actor="jutta")
    assert real.text(version).count("\f") == 3 and "Seite 4, Zeile 0" not in real.text(version), "a page is lost"
    assert version["chars"] < real.whole["chars"]
    assert state_of(version) == (0, 0, 0, 0, 1, 0), "and the parser reported nothing"
    assert "kein Nachweis der Vollständigkeit" in texts.diagnostics_note(version, every_state=True)


@REAL
def test_real_more_standard_error_than_the_bound_is_counted_on_and_told_as_at_least(real):
    pages = [PAGES[0], PAGES[1] + b"\nXYZ" * 4000, PAGES[2], PAGES[3]]
    version = real.knowledge.prepare_text(real.put(pdf(pages)).sha256, actor="jutta")
    syntax, internal, warnings, other, complete, marked = state_of(version)
    assert (complete, marked) == (0, 1), "standard error was longer than the bound: the counts are lower bounds"
    assert syntax == 4000, "the lines are counted beyond the bound as well (nothing of them is held)"
    assert syntax * len("Syntax Error: Unknown operator 'XYZ'\n") > source_text.MAX_STDERR_BYTES
    note = MARKED.fullmatch(texts.diagnostics_note(version))
    assert (note.group(1), note.group(2)) == ("mindestens ", "4000")
    assert real.text(version) == real.text(real.whole)


@REAL
def test_real_a_pdf_text_version_made_before_schema_16_has_no_diagnostics_and_is_never_called_free_of_errors(
        tmp_path):
    texts.pdftotext_version.cache_clear()
    with held_at_15():
        made = Store(tmp_path)
        damaged = made.knowledge.prepare_text(made.put(garbled()).sha256, actor="jutta")
        intact = made.knowledge.prepare_text(made.put(INTACT, name="ganz.pdf").sha256, actor="jutta")
        assert version_of(made.knowledge.path) == 15
    texts.pdftotext_version.cache_clear()
    for earlier in (damaged, intact):
        version = made.knowledge.text_version(earlier["id"])              # opens and migrates the database
        assert version_of(made.knowledge.path) > 15
        assert {column: version.get(column, "no such column") for column in COLUMNS} == dict.fromkeys(COLUMNS), \
            "a text version made before the step is not recorded as 'nothing known'"
        assert texts.diagnostics_of(version)["state"] == "unknown"
        assert texts.diagnostics_note(version) is None
        told = texts.diagnostics_note(version, every_state=True)
        assert NOT_RECORDED in told and "keine Fehler" not in told
        # asked for again, the stored text version counts; it is not gained anew and not given a state
        again = made.knowledge.prepare_text(version["original_sha256"], actor="jutta")
        assert again["id"] == version["id"] and state_of(again) == (None,) * 6


# -- a program in the place of pdftotext: exact counts, and nothing of standard error anywhere ------------------

SECRET = "GEHEIM-B21-STANDARDFEHLER"
QUOTE = "Die Kommission empfiehlt einen Kostendeckel von einem Prozent"
TEXT = ("Gutachten zur Reform der Altersvorsorge. " + QUOTE + " für geförderte Produkte. Die Verwaltungskosten "
        "sollen jährlich veröffentlicht werden.\fSeite zwei des Gutachtens mit weiterem Text.")
# three Syntax Errors (with and without a position), two Internal Errors, one Syntax Warning, three other lines
# (one of them the last, without a line end); empty lines count as nothing
STDERR = (f"Syntax Error (4711): {SECRET} Illegal character\n"
          f"Syntax Error: {SECRET} Unterminated string\n"
          "\n"
          f"Internal Error: {SECRET} xref num 6 not found\n"
          f"Syntax Warning: {SECRET} Mismatch between font type and embedded font file\n"
          f"  Syntax Error (12): {SECRET} eingerückt\r\n"
          f"Command Line Error: {SECRET}\n"
          f"Internal Error (0): {SECRET}\n"
          "   \n"
          f"{SECRET} eine Zeile ohne Klasse\n"
          f"{SECRET} letzte Zeile ohne Zeilenende")
COUNTS = (3, 2, 1, 3)
PROGRAM = r'''
import sys
if "-v" in sys.argv[1:]:
    sys.stderr.write("pdftotext version 0.0.0 (B-21 stand-in)\n")
    sys.exit(0)
folder = __FOLDER__
with open(folder + "/stderr", "rb") as lines:
    sys.stderr.buffer.write(lines.read())
sys.stderr.buffer.flush()
sys.stdin.buffer.read()
with open(folder + "/stdout", "rb") as text:
    sys.stdout.buffer.write(text.read())
'''


class StandIn(Store):
    """A store, and a program in the place of ``pdftotext`` that writes what a test hands it."""

    def __init__(self, folder, monkeypatch):
        super().__init__(folder)
        self.folder = folder / "ersatz"
        (self.folder / "bin").mkdir(parents=True)
        script = self.folder / "ersatz.py"
        script.write_text(PROGRAM.replace("__FOLDER__", repr(str(self.folder))), encoding="utf-8")
        program = self.folder / "bin" / "pdftotext"
        program.write_text(f'#!/bin/sh\nexec "{sys.executable}" -S "{script}" "$@"\n', encoding="utf-8")
        program.chmod(0o700)
        monkeypatch.setenv("PATH", f"{self.folder / 'bin'}{os.pathsep}{os.environ.get('PATH', '')}")
        self.number = 0

    def reads(self, stderr: bytes | str = b"", text: str = TEXT, *, public: bool = False):
        """Store one more PDF original that the stand-in will read with this standard error and this text."""
        (self.folder / "stderr").write_bytes(stderr.encode("utf-8") if isinstance(stderr, str) else stderr)
        (self.folder / "stdout").write_bytes(text.encode("utf-8"))
        self.number += 1
        return self.put(b"%PDF-1.7\n" + f"% B-21, Original {self.number}\n".encode() * 40, public=public,
                        name=f"gutachten-{self.number}.pdf")


@pytest.fixture
def stand_in(tmp_path, monkeypatch):
    texts.pdftotext_version.cache_clear()
    try:
        with source_text.unprotected_for_tests():       # the stand-in is a script: it does not start isolated
            yield StandIn(tmp_path, monkeypatch)
    finally:
        texts.pdftotext_version.cache_clear()


def files_holding(folder, needle: str) -> list[str]:
    data = needle.encode()
    return sorted(str(p.relative_to(folder)) for p in Path(folder).rglob("*")
                  if p.is_file() and not p.is_symlink() and data in p.read_bytes())


def test_the_lines_of_standard_error_are_counted_by_class(stand_in):
    version = stand_in.knowledge.prepare_text(stand_in.reads(STDERR).sha256, actor="jutta")
    assert state_of(version) == (*COUNTS, 1, 1)
    assert version["tool"] == "pdftotext" and "B-21 stand-in" in version["tool_version"]
    assert version["representation"] == source_text.PDF_TEXT
    note = MARKED.fullmatch(texts.diagnostics_note(version))
    assert (note.group(1), note.group(2), note.group(3)) == (None, str(sum(COUNTS)), "Meldungen")
    found = texts.diagnostics_of(version)
    assert (found["state"], found["total"], found["errors"], found["at_least"]) == ("found", 9, 5, False)


def test_no_standard_error_is_state_one_and_one_line_is_enough_for_the_mark(stand_in):
    quiet = stand_in.knowledge.prepare_text(stand_in.reads(b"").sha256, actor="jutta")
    assert state_of(quiet) == (0, 0, 0, 0, 1, 0)
    assert texts.diagnostics_of(quiet)["state"] == "none"
    warned = stand_in.knowledge.prepare_text(stand_in.reads("Syntax Warning: nur eine Warnung\n").sha256,
                                             actor="jutta")
    assert state_of(warned) == (0, 0, 1, 0, 1, 1)
    assert MARKED.fullmatch(texts.diagnostics_note(warned)).group(2, 3) == ("1", "Meldung")
    empty_lines = stand_in.knowledge.prepare_text(stand_in.reads("\n \n\r\n").sha256, actor="jutta")
    assert state_of(empty_lines) == (0, 0, 0, 0, 1, 0), "lines without anything in them are no message"


def test_beyond_the_bound_the_count_goes_on_and_is_a_lower_bound(stand_in):
    line = f"Syntax Error (1): {SECRET} " + "x" * 60 + "\n"
    lines = source_text.MAX_STDERR_BYTES // len(line) + 500
    version = stand_in.knowledge.prepare_text(stand_in.reads(line * lines).sha256, actor="jutta")
    assert state_of(version) == (lines, 0, 0, 0, 0, 1)
    assert MARKED.fullmatch(texts.diagnostics_note(version)).group(1, 2) == ("mindestens ", str(lines))
    exactly = line * (source_text.MAX_STDERR_BYTES // len(line))          # within the bound: whole
    assert len(exactly) <= source_text.MAX_STDERR_BYTES
    within = stand_in.knowledge.prepare_text(stand_in.reads(exactly).sha256, actor="jutta")
    assert state_of(within) == (len(exactly) // len(line), 0, 0, 0, 1, 1)


def test_nothing_of_standard_error_reaches_the_store_a_message_or_a_log(stand_in, tmp_path, caplog, capsys):
    caplog.set_level(logging.DEBUG)
    original = stand_in.reads(STDERR)
    app, client = redaktion(SimpleNamespace(root=stand_in.root), tmp_path)
    answer = send(app, client, "POST", f"/quelle/{original.retrieval_id}/verarbeiten")       # the job
    assert answer.status_code == 303
    job_page = wait_for(app, client, answer.headers["location"], original)
    [version] = stand_in.knowledge.text_versions_of(original.sha256)
    assert state_of(version) == (*COUNTS, 1, 1), "the job „Text gewinnen“ recorded nothing of what the parser reported"
    pages = [job_page, client.get(f"/quelle/{original.retrieval_id}").text,
             client.get(f"/textfassung/{version['id']}").text]
    code = knowledge_cli.main(["text", "list", original.sha256, "--workspace", "fall", "--actor", "jutta",
                               "--store", str(stand_in.root), "--json"])
    printed = capsys.readouterr()
    assert code == cli_common.OK
    for shown in (*pages, printed.out, printed.err, caplog.text, json.dumps(version), repr(app.state.jobs.__dict__)):
        assert SECRET not in shown and "Illegal character" not in shown and "Unterminated" not in shown
    assert files_holding(stand_in.root, SECRET) == [], "standard error of the child was kept in the store"
    assert files_holding(tmp_path / "exporte", SECRET) == [] if (tmp_path / "exporte").exists() else True
    # the columns hold numbers and nothing else
    db = sqlite_schema.open_read_only(stand_in.knowledge.path)
    try:
        columns = {r[1]: r[2] for r in db.execute("PRAGMA table_info(text_versions)")}
        assert {columns.get(c) for c in COLUMNS} == {"INTEGER"}
        assert db.execute(f"SELECT {', '.join(f'typeof({c})' for c in COLUMNS)} FROM text_versions").fetchall() \
            == [("integer",) * 6]
    finally:
        db.close()


def wait_for(app, client, address: str, original) -> str:
    import time
    deadline = time.monotonic() + 30
    while app.state.jobs.running(f"quelle:{original.retrieval_id}") is not None:
        assert time.monotonic() < deadline, "the job did not end"
        time.sleep(0.02)
    return client.get(address).text


def test_the_database_takes_numbers_only_and_never_half_a_state(stand_in):
    version = stand_in.knowledge.prepare_text(stand_in.reads(STDERR).sha256, actor="jutta")
    with stand_in.knowledge._db() as db:
        present = [r[1] for r in db.execute("PRAGMA table_info(text_versions)")]
        assert set(COLUMNS) <= set(present), "text_versions has no columns for what the parser reported"
        for change in ("diag_other = 'Syntax Error: Text'", "diag_syntax_errors = NULL", "possibly_incomplete = 0",
                       "diag_complete = 2", "diag_internal_errors = -1", "diag_syntax_warnings = 1.5",
                       "possibly_incomplete = NULL", "diag_complete = 0, possibly_incomplete = 0"):
            with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
                db.execute(f"UPDATE text_versions SET {change} WHERE id = ?", (version["id"],))
        # every one NULL is a state of its own (nothing known), and it is allowed
        db.execute("BEGIN")
        db.execute(f"UPDATE text_versions SET {', '.join(f'{c} = NULL' for c in COLUMNS)} WHERE id = ?",
                   (version["id"],))
        db.execute("ROLLBACK")
    assert state_of(stand_in.knowledge.text_version(version["id"])) == (*COUNTS, 1, 1)


def test_an_original_that_is_not_a_pdf_has_no_diagnostics(stand_in):
    root = stand_in.root
    plain = stand_in.knowledge.prepare_text(put_text(root, TEXT, "gutachten.txt").sha256, actor="jutta")
    page = stand_in.knowledge.prepare_text(put_html(root, f"<p>{QUOTE}.</p>".encode()).sha256, actor="jutta")
    record = OriginalRecord(json.dumps({"text": TEXT}).encode(), LOCAL_FILE, "document", "akte.json",
                            "https://example.test/akte.json", "https://example.test/akte.json",
                            "2026-12-06T10:00:00+00:00", "application/json", 200, {})
    field = stand_in.knowledge.prepare_text(stand_in.ctx.originals().put(
        record, restrictions=private_file_restrictions(), authority=EVERYTHING).retrieval.sha256, actor="jutta")
    for version in (plain, page, field):
        assert {column: version.get(column, "no such column") for column in COLUMNS} == dict.fromkeys(COLUMNS)
        assert texts.diagnostics_of(version)["state"] == "unknown"
        assert "keine Fehler" not in texts.diagnostics_note(version, every_state=True)


def test_a_text_gained_for_one_use_and_not_stored_carries_what_was_reported(stand_in):
    from open_intelligence.knowledge.store import TEXT_MARK
    version, _ = stand_in.knowledge.stored_text(stand_in.reads(STDERR).sha256, "", TEXT_MARK)
    assert version["id"] is None and state_of(version) == (*COUNTS, 1, 1)


def test_the_counter_holds_nothing_of_a_line_and_counts_the_same_however_the_stream_is_cut():
    counter = getattr(source_text, "Diagnostics", None)
    assert counter is not None, "nothing counts the lines of standard error"
    data = STDERR.encode("utf-8")
    for size in (1, 2, 3, 7, 31, 32, 33, 64, 4096, len(data)):
        found = counter()
        for start in range(0, len(data), size):
            found.feed(data[start:start + size])
        found.end()
        result = found.result(source_text.MAX_STDERR_BYTES)
        assert (result["syntax_errors"], result["internal_errors"], result["syntax_warnings"], result["other"],
                result["complete"]) == (*COUNTS, True), size
        held = [value for value in vars(found).values() if isinstance(value, (bytes, bytearray, str))]
        assert all(len(value) <= 32 for value in held) and SECRET.encode() not in b"".join(bytes(v) for v in held)
    cut = counter()
    cut.feed(data)                                    # never ended: the stream was not read to its end
    assert cut.result(source_text.MAX_STDERR_BYTES)["complete"] is False
    long = counter()
    long.feed(b"Syntax Error: " + b"y" * 100_000 + b"\n")
    long.end()
    assert long.result(1000) == {"syntax_errors": 1, "internal_errors": 0, "syntax_warnings": 0, "other": 0,
                                 "complete": False}


# -- where the mark is seen ----------------------------------------------------------------------------------

@pytest.fixture
def marked(stand_in, tmp_path):
    """Three PDF originals of the public area, each with a confirmed claim that quotes it: ``damaged`` (the parser
    complained), ``quiet`` (it reported nothing) and ``earlier`` (its text version has no diagnostics, as one made
    before schema 16). An article cites the claim of ``damaged``, is reviewed and waits for its approval."""
    made = stand_in
    knowledge = made.knowledge
    made.items = {}
    for name, stderr in (("damaged", STDERR), ("quiet", b""), ("earlier", b"")):
        original = made.reads(stderr, TEXT + f" Anhang {name}.", public=True)
        version = knowledge.prepare_text(original.sha256, actor="jutta")
        if name == "earlier" and set(COLUMNS) <= set(version):
            with knowledge._db() as db:
                db.execute(f"UPDATE text_versions SET {', '.join(f'{c} = NULL' for c in COLUMNS)} WHERE id = ?",
                           (version["id"],))
        claim = knowledge.add_claim_with_quote(f"Die Kommission empfiehlt einen Kostendeckel ({name}).",
                                               kind="quellenaussage", rendering="sinngemaess", actor="jutta",
                                               sha256=original.sha256, quote=QUOTE)["claim"]
        knowledge.assess(claim, decision="confirmed", note="geprüft", actor="jutta",
                         state=knowledge.status(claim)["state"])
        assert knowledge.status(claim)["usable"]
        made.items[name] = SimpleNamespace(original=original, version=version["id"], claim=claim)
    made.articles = Articles(knowledge)
    for slug, name in (("bericht", "damaged"), ("ruhig", "quiet"), ("frueher", "earlier")):
        made.articles.create(slug, title=slug.capitalize(), actor="jutta")
        made.articles.save(slug, f"# {slug.capitalize()}\n\nDie Kommission empfiehlt einen Deckel "
                                 f"[[A{made.items[name].claim}]]. {{: .quellenaussage}}\n", actor="jutta")
        reviewed(made.articles, slug)
        made.articles.set_status(slug, "in_review", actor="jutta")
    made.app, made.client = redaktion(SimpleNamespace(root=made.root), tmp_path)
    return made


def page(made, address: str) -> str:
    answer = made.client.get(address)
    assert answer.status_code == 200, (address, answer.status_code)
    return readable(answer.text)


def test_the_page_of_the_document_says_that_the_text_may_be_incomplete(marked):
    shown = page(marked, f"/quelle/{marked.items['damaged'].original.retrieval_id}")
    assert "pdftotext meldete beim Lesen 9 Meldungen; der Text kann unvollständig sein (Umfang nicht feststellbar)." \
        in shown, "the page of a document whose text may be incomplete says nothing about it"
    # the two other states make no statement on this page: nothing reads as "complete" or "without errors"
    for name in ("quiet", "earlier"):
        other = page(marked, f"/quelle/{marked.items[name].original.retrieval_id}")
        assert "unvollständig" not in other and "keine Fehler" not in other and "vollständig geprüft" not in other


def test_the_page_of_the_text_version_names_each_of_the_three_states_in_its_own_words(marked):
    told = {name: page(marked, f"/textfassung/{item.version}") for name, item in marked.items.items()}
    assert MARKED.search(told["damaged"]), "the page of a text version that may be incomplete says nothing about it"
    assert NOTHING_REPORTED in told["quiet"] and not MARKED.search(told["quiet"])
    assert NOT_RECORDED in told["earlier"] and "keine Fehler" not in told["earlier"] \
        and not MARKED.search(told["earlier"])
    assert NOT_RECORDED not in told["quiet"] and NOT_RECORDED not in told["damaged"]


def test_the_page_of_a_claim_says_it_at_the_evidence_that_rests_on_such_a_text(marked):
    shown = page(marked, f"/aussage/{marked.items['damaged'].claim}")
    assert MARKED.search(shown), "the page of a claim whose evidence rests on a possibly incomplete text says nothing"
    for name in ("quiet", "earlier"):
        assert not MARKED.search(page(marked, f"/aussage/{marked.items[name].claim}"))


def test_the_command_line_lists_the_state_of_every_text_version(marked, capsys):
    told = {}
    for name, item in marked.items.items():
        assert knowledge_cli.main(["text", "list", item.original.sha256, "--workspace", "fall", "--actor", "jutta",
                                   "--store", str(marked.root)]) == cli_common.OK
        told[name] = capsys.readouterr().out
    assert MARKED.search(told["damaged"]), "'knowledge text list' says nothing about a possibly incomplete text"
    assert NOTHING_REPORTED in told["quiet"]
    assert NOT_RECORDED in told["earlier"] and "keine Fehler" not in told["earlier"]
    # 'text prepare' of a text version that is stored says the same, and the JSON output carries the numbers
    assert knowledge_cli.main(["text", "prepare", marked.items["damaged"].original.sha256, "--workspace", "fall",
                               "--actor", "jutta", "--store", str(marked.root)]) == cli_common.OK
    assert MARKED.search(capsys.readouterr().out)
    assert knowledge_cli.main(["text", "list", marked.items["damaged"].original.sha256, "--workspace", "fall",
                               "--actor", "jutta", "--store", str(marked.root), "--json"]) == cli_common.OK
    [listed] = json.loads(capsys.readouterr().out)
    assert state_of(listed) == (*COUNTS, 1, 1)


def test_before_the_approval_the_article_shows_a_notice_that_is_no_obstacle(marked, capsys):
    articles, item = marked.articles, marked.items["damaged"]
    assert articles.problems("bericht") == [], "the mark is a notice: it must not stand in the way of an approval"
    notices = getattr(articles, "notices", lambda slug: [])("bericht")
    assert [(n["code"], n["claim"], n["text_version"]) for n in notices] == \
        [("text_possibly_incomplete", item.claim, item.version)], \
        "nothing tells the person who approves the article that a source text may be incomplete"
    assert MARKED.search(notices[0]["note"]) and notices[0]["position"] == 2
    assert knowledge_cli.main(["article", "problems", "bericht", "--workspace", "fall", "--actor", "jutta",
                               "--store", str(marked.root)]) == cli_common.OK
    printed = capsys.readouterr().out
    assert "keine Hindernisse" in printed and re.search(rf"Hinweis: Passage 2: A{item.claim}\b.*unvollständig", printed)
    shown = page(marked, "/artikel/bericht")
    assert "0 Hindernisse vor der Freigabe" in shown
    assert re.search(rf"Hinweis.*A{item.claim}.*Textfassung T{item.version}.*kann unvollständig sein", shown, re.S)
    assert "nicht als vollständig geprüft" in shown
    # the approval is possible, knowingly; an article on a text without a message, or without a record, has no notice
    articles.set_status("bericht", "approved", actor="anna", purpose=PURPOSE)
    assert articles.approval("bericht")["holds"]
    for slug in ("ruhig", "frueher"):
        assert getattr(articles, "notices", lambda slug: [])(slug) == []
        assert "Hinweis" not in page(marked, f"/artikel/{slug}")


def test_the_preflight_and_the_manifest_of_an_export_record_the_notice(marked, tmp_path, capsys):
    articles, item = marked.articles, marked.items["damaged"]
    articles.set_status("bericht", "approved", actor="anna", purpose=PURPOSE)
    exporter = Exporter(articles)
    check = exporter.preflight("bericht", purpose=PURPOSE)
    assert check["obstacles"] == []
    assert [(n["code"], n["claim"]) for n in check.get("notices", [])] == [("text_possibly_incomplete", item.claim)], \
        "the preflight says nothing about a source text that may be incomplete"
    assert knowledge_cli.main(["article", "preflight", "bericht", "--purpose", PURPOSE, "--workspace", "fall",
                               "--actor", "jutta", "--store", str(marked.root)]) == cli_common.OK
    printed = capsys.readouterr().out
    assert "keine Hindernisse" in printed and re.search(rf"Hinweis: A{item.claim}\b.*unvollständig", printed)
    result = exporter.export("bericht", tmp_path / "export", purpose=PURPOSE, actor="jutta")
    manifest = json.loads((tmp_path / "export" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["preflight"]["result"] == "no obstacles"
    [noted] = manifest["preflight"].get("notices", [])
    version = marked.knowledge.text_version(item.version)
    assert (noted["code"], noted["claim_uid"], noted["text_version_uid"]) == \
        ("text_possibly_incomplete", marked.knowledge.claim(item.claim)["uid"], version["uid"])
    assert noted["diagnostics"] == {"syntax_errors": 3, "internal_errors": 2, "syntax_warnings": 1, "other": 3,
                                    "complete": True}
    assert "may be incomplete" in noted["problem"] and "no proof" in manifest["preflight"]["notices_mean"]
    [evidence] = manifest["claims"][0]["evidence"]
    assert evidence["text_version_uid"] == version["uid"] and evidence["possibly_incomplete"] is True
    assert SECRET not in json.dumps(manifest) and files_holding(tmp_path / "export", SECRET) == []
    assert result["manifest_sha256"]
    # an export of an article whose source text has no message, or no record, notes nothing; the two differ
    for slug, name, expected in (("ruhig", "quiet", False), ("frueher", "earlier", None)):
        articles.set_status(slug, "approved", actor="anna", purpose=PURPOSE)
        exporter.export(slug, tmp_path / slug, purpose=PURPOSE, actor="jutta")
        other = json.loads((tmp_path / slug / "manifest.json").read_text(encoding="utf-8"))
        assert other["preflight"].get("notices", "missing") == []
        assert other["claims"][0]["evidence"][0].get("possibly_incomplete", "missing") is expected


def test_the_page_of_the_export_shows_the_notice_of_the_preflight(marked, tmp_path):
    item = marked.items["damaged"]
    marked.articles.set_status("bericht", "approved", actor="anna", purpose=PURPOSE)
    answer = send(marked.app, marked.client, "POST", "/artikel/bericht/vorpruefung",
                  {"purpose": PURPOSE, "basis_version": "1"})
    assert answer.status_code == 303
    import time
    deadline = time.monotonic() + 30
    shown = ""
    while time.monotonic() < deadline:
        shown = readable(marked.client.get(answer.headers["location"], follow_redirects=True).text)
        if "Hindernisse" in shown:
            break
        time.sleep(0.05)
    assert "Keine Hindernisse" in shown, shown[-600:]
    assert re.search(rf"Hinweis.*A{item.claim}.*kann unvollständig sein", shown, re.S), \
        "the page of the preflight says nothing about a source text that may be incomplete"
