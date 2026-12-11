"""K3a (#198), sub-package „PDF-Diagnostik“: what is said about a PDF and its text version, and what is not.

1. **A PDF protected by a password** has a failure code of its own (``pdf_password``). It is told by return code 1
   **and** the one fixed phrase Poppler writes for it at the beginning of a line of standard error
   (``source_text.PASSWORD_PHRASE``). Standard error is still never held: the counter keeps a yes or no. Without
   the phrase the general message of return code 1 stays.
2. **A database at version 16 with the earlier set of codes** (the set is a CHECK of ``text_failures``) gets
   today's wording when it is opened for writing; whoever only reads refuses it; the question asked at every
   opening is one look into the schema table.
3. **The number of pages** of a pdftotext text was stored one too high (pdftotext ends every page with a form
   feed, also the last). New text versions store the right number (``texts.pages_of``); an older row keeps its
   value, and nothing shown reads the column. The page of a quote (``texts.page_of``) never had the error: the
   tests here hold that the page stored with a piece of evidence is what it was.
4. **Page statistics as a hint**: pages, pages with text, pages without text, counted from the stored text; shown
   on the page of the text version, on the page of the document and by ``knowledge text list``; „unbekannt“ where
   not reliable. Never a proof of completeness (B-21), never "scanned".
5. **No rule of 100 characters**: a PDF is refused as having no text layer only when its text has no character
   that is not white space; the sentence is „Keine extrahierbare Textebene gefunden.“ and guesses no cause.

Tests named ``real`` run the installed ``pdftotext`` on small PDFs built here and are skipped where it is not
installed. The others use a program in its place that writes what the test hands it. Either way the child runs
within the limits of ``source_text._pdf_text``; no test starts a process of its own."""

import hashlib
import os
import re
import shutil
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from open_intelligence import cli_common
from open_intelligence.data import sqlite_schema
from open_intelligence.documents import source_text
from open_intelligence.knowledge import cli as knowledge_cli, store as knowledge_store, texts
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from open_intelligence.redaktion.messages import german
from test_k3a_diagnostics import Store, garbled, one_page_less_counted
from test_k3a_real_poppler import IMAGE_ONLY, LINE, pdf, readable, text_page
from test_k3a_schema16 import catalogue, dump, fresh, held_at_16, put_html, root, version_of  # noqa: F401
from test_k3a_text_failures import no_text, refused, stored
from test_k3a_text_reuse import knowledge_of, redaktion, rows_of
from test_redaktion_library import EVERYTHING

REAL = pytest.mark.skipif(shutil.which("pdftotext") is None,
                          reason="pdftotext (Poppler) is not installed: what the real program does with these PDFs "
                                 "is checked only where it is")
SECRET = "GEHEIM-PDF-DIAGNOSTIK"
PHRASE = "Command Line Error: Incorrect password"       # as Poppler 26.11 writes it; the product's own constant
PASSWORD = ("pdftotext meldet, dass das PDF mit einem Kennwort geschützt ist; ohne das Kennwort lässt es sich nicht "
            "öffnen. Es wurde kein Text gewonnen. Bitte eine Fassung des Dokuments aufnehmen, die sich ohne Kennwort "
            "öffnen lässt.")
NOT_OPENED = "Die Datei lässt sich nicht als PDF öffnen: Sie ist beschädigt, unvollständig oder mit einem Kennwort"
NO_TEXT_LAYER = "Keine extrahierbare Textebene gefunden."
NO_TEXT_LAYER_WHOLE = (NO_TEXT_LAYER + " Es wurde kein Text gewonnen. Zum Zitieren wird eine Fassung des Dokuments "
                       "gebraucht, aus der sich Text entnehmen lässt.")
UNKNOWN = "Seiten: unbekannt"
HINT = "kein Nachweis der Vollständigkeit"


def note(pages: int, with_text: int, without_text: int) -> str:
    return f"Seiten laut Textfassung: {pages}, davon {with_text} mit Text, {without_text} ohne Text."


def function(module, name: str):
    found = getattr(module, name, None)
    assert found is not None, f"{module.__name__} has no {name}"
    return found


# -- a program in the place of pdftotext ----------------------------------------------------------------------------

PROGRAM = r'''
import signal, sys
if "-v" in sys.argv[1:]:
    sys.stderr.write("pdftotext version 0.0.0 (stand-in of the PDF diagnostics)\n")
    sys.exit(0)
signal.alarm(40)                              # ends this process whatever happens
folder = __FOLDER__
with open(folder + "/stderr", "rb") as lines:
    sys.stderr.buffer.write(lines.read())
sys.stderr.buffer.flush()
sys.stdin.buffer.read()
with open(folder + "/stdout", "rb") as text:
    sys.stdout.buffer.write(text.read())
sys.stdout.buffer.flush()
with open(folder + "/code", encoding="ascii") as code:
    sys.exit(int(code.read()))
'''


class StandIn(Store):
    """A store, and a program in the place of ``pdftotext`` that writes what a test hands it and ends with the
    return code the test names."""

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

    def reads(self, text: str = "", stderr: str = "", code: int = 0):
        """Store one more PDF original that the stand-in answers with this text, standard error and return code."""
        (self.folder / "stderr").write_bytes(stderr.encode("utf-8"))
        (self.folder / "stdout").write_bytes(text.encode("utf-8"))
        (self.folder / "code").write_text(str(code), encoding="ascii")
        self.number += 1
        return self.put(b"%PDF-1.7\n" + f"% PDF-Diagnostik, Original {self.number}\n".encode() * 40,
                        name=f"gutachten-{self.number}.pdf")


@pytest.fixture
def stand_in(tmp_path, monkeypatch):
    texts.pdftotext_version.cache_clear()
    try:
        with source_text.unprotected_for_tests():       # the stand-in is a script: it does not start isolated
            yield StandIn(tmp_path, monkeypatch)
    finally:
        texts.pdftotext_version.cache_clear()


@pytest.fixture
def real(tmp_path):
    texts.pdftotext_version.cache_clear()       # the version of the installed program, not of a stand-in before
    try:
        yield Store(tmp_path)
    finally:
        texts.pdftotext_version.cache_clear()


def failure_of(made, original) -> tuple[KnowledgeError, dict]:
    """``prepare_text`` fails: the error and the one row kept for the original."""
    error = refused(made.knowledge, original.sha256)
    [row] = stored(made.knowledge.path)
    assert row["original_sha256"] == original.sha256
    return error, row


def shown(made, tmp_path, address: str) -> str:
    _, client = redaktion(SimpleNamespace(root=made.root), tmp_path)
    answer = client.get(address)
    assert answer.status_code == 200, (address, answer.status_code)
    return readable(answer.text)


def listed(made, original, capsys) -> str:
    capsys.readouterr()
    assert knowledge_cli.main(["text", "list", original.sha256, "--workspace", "fall", "--actor", "jutta",
                               "--store", str(made.root)]) == cli_common.OK
    return capsys.readouterr().out


# -- 1: a PDF protected by a password -------------------------------------------------------------------------------

PAD = bytes.fromhex("28BF4E5E4E758A4164004E56FFFA01082E2E00B6D0683E802F0CA9FE6453697A")


def rc4(key: bytes, data: bytes) -> bytes:
    state, j = list(range(256)), 0
    for i in range(256):
        j = (j + state[i] + key[i % len(key)]) & 255
        state[i], state[j] = state[j], state[i]
    out, i, j = bytearray(), 0, 0
    for byte in data:
        i = (i + 1) & 255
        j = (j + state[i]) & 255
        state[i], state[j] = state[j], state[i]
        out.append(byte ^ state[(state[i] + state[j]) & 255])
    return bytes(out)


def encrypted(user: bytes, owner: bytes = b"owner") -> bytes:
    """A PDF 1.4 of one page of text, encrypted by the standard security handler of PDF 1.1 (/V 1 /R 2: RC4 with
    a key of 40 bits, made here with the standard library alone) with this user password; every permission is
    given. With an empty user password every reader opens it; with another one it opens only with the password.
    Format-specific on purpose: just enough for ``pdftotext`` to meet a real encrypted file."""
    objects = {1: b"<< /Type /Catalog /Pages 2 0 R >>", 2: b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               3: b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 5 0 R >> >> "
                  b"/Contents 4 0 R >>",
               5: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"}
    file_id, permissions = hashlib.md5(b"k3a").digest(), -4
    padded_user, padded_owner = (user + PAD)[:32], (owner + PAD)[:32]
    owner_entry = rc4(hashlib.md5(padded_owner).digest()[:5], padded_user)
    key = hashlib.md5(padded_user + owner_entry + (permissions & 0xFFFFFFFF).to_bytes(4, "little")
                      + file_id).digest()[:5]
    user_entry = rc4(key, PAD)
    content = rc4(hashlib.md5(key + (4).to_bytes(3, "little") + b"\0\0").digest()[:10], text_page(1))
    objects[4] = f"<< /Length {len(content)} >>\nstream\n".encode() + content + b"\nendstream"
    objects[6] = (f"<< /Filter /Standard /V 1 /R 2 /O <{owner_entry.hex()}> /U <{user_entry.hex()}> "
                  f"/P {permissions} >>").encode()
    out, offsets = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"), {}
    for number in sorted(objects):
        offsets[number] = len(out)
        out += f"{number} 0 obj\n".encode() + objects[number] + b"\nendobj\n"
    start = len(out)
    out += b"xref\n0 7\n0000000000 65535 f \n" + b"".join(f"{offsets[n]:010d} 00000 n \n".encode()
                                                          for n in range(1, 7))
    out += (f"trailer\n<< /Size 7 /Root 1 0 R /ID [<{file_id.hex()}> <{file_id.hex()}>] /Encrypt 6 0 R >>\n"
            f"startxref\n{start}\n%%EOF\n").encode()
    return bytes(out)


def test_1_the_counter_keeps_a_yes_or_no_for_the_password_phrase_and_nothing_of_the_line():
    assert function(source_text, "PASSWORD_PHRASE") == PHRASE.encode()
    data = (f"Syntax Error (12): {SECRET}\n{PHRASE}\n{SECRET} noch eine Zeile\n").encode()
    for size in (1, 2, 5, 37, 38, 39, 64, len(data)):
        found = source_text.Diagnostics()
        for start in range(0, len(data), size):
            found.feed(data[start:start + size])
        found.end()
        assert found.password is True, size
        # counted in its class like every line; the result that is stored has no new field
        assert found.result(source_text.MAX_STDERR_BYTES) == {"syntax_errors": 1, "internal_errors": 0,
                                                              "syntax_warnings": 0, "other": 2, "complete": True}
        held = [value for value in vars(found).values() if isinstance(value, (bytes, bytearray, str))]
        assert all(len(value) <= len(PHRASE) for value in held)
        assert {type(value) for value in vars(found).values()} <= {bool, int, dict, bytearray}      # no text is held
    assert source_text._LINE_HEAD == len(PHRASE), "more of a line is held than the phrase needs"


@pytest.mark.parametrize("stderr", [f"{SECRET}: {PHRASE}\n",                                # not at the beginning
                                    "Command Line Error: Incorrect\n password\n",            # in two lines
                                    "Command Line Error: incorrect password\n",              # another wording
                                    f"Syntax Error (3): {SECRET}\n", ""])
def test_1_the_phrase_counts_only_whole_and_at_the_beginning_of_a_line(stderr):
    found = source_text.Diagnostics()
    found.feed(stderr.encode())
    found.end()
    assert function(found, "password") is False


def test_1_the_phrase_is_seen_after_leading_blanks_and_without_a_line_end():
    for stderr in (f"  {PHRASE}", f"{PHRASE}\r\n", f"{PHRASE} (weiteres)\n"):
        found = source_text.Diagnostics()
        found.feed(stderr.encode())
        found.end()
        assert function(found, "password") is True, stderr


def test_1_return_code_1_with_the_phrase_is_a_pdf_protected_by_a_password(stand_in, tmp_path, capsys, caplog):
    original = stand_in.reads(text=f"{SECRET} Teiltext", stderr=f"{PHRASE}\nSyntax Error (1): {SECRET}\n", code=1)
    error, row = failure_of(stand_in, original)
    english = str(error)
    assert (row["code"], row["number"]) == ("pdf_password", 1)
    assert error.failure == {"code": "pdf_password", "number": 1, "recorded": True}
    assert "could not open the PDF without its password (return code 1)" in english
    assert "nothing of its text is used" in english
    assert german(english) == f"Original {original.sha256[:12]}: {PASSWORD}"
    assert texts.failure_note(row) == PASSWORD
    # nothing of standard error or of the text, anywhere a person or a file could meet it
    said = listed(stand_in, original, capsys)
    page = shown(stand_in, tmp_path, f"/quelle/{original.retrieval_id}")
    assert PASSWORD in said and PASSWORD in page
    for where in (english, german(english), said, page, caplog.text, repr(row)):
        assert SECRET not in where and "Incorrect password" not in where and "Command Line" not in where
    assert stand_in.knowledge.text_versions_of(original.sha256) == []
    data = SECRET.encode()
    assert [str(p) for p in Path(stand_in.root).rglob("*") if p.is_file() and data in p.read_bytes()] == []


@pytest.mark.parametrize("stderr, code, expected", [
    (f"Syntax Error (1): {SECRET}\n", 1, "pdf_not_opened"),             # no phrase: the general message stays
    ("", 1, "pdf_not_opened"),
    (f"{SECRET} {PHRASE}\n", 1, "pdf_not_opened"),                      # not at the beginning of a line
    (f"{PHRASE}\n", 99, "pdftotext_failed"),                            # the phrase alone decides nothing
    (f"{PHRASE}\n", 3, "pdf_text_not_permitted")])
def test_1_without_the_phrase_or_with_another_return_code_the_message_of_the_code_stays(stand_in, stderr, code,
                                                                                          expected):
    assert "pdf_password" in texts.FAILURES, "there is no code for a PDF protected by a password"
    original = stand_in.reads(text="Teiltext", stderr=stderr, code=code)
    error, row = failure_of(stand_in, original)
    assert (row["code"], row["number"]) == (expected, code)
    if expected == "pdf_not_opened":
        assert NOT_OPENED in german(str(error))


def test_1_the_phrase_with_return_code_0_refuses_nothing(stand_in):
    assert "pdf_password" in texts.FAILURES
    original = stand_in.reads(text="Ein Text, der gelesen wurde.\f", stderr=f"{PHRASE}\n", code=0)
    version = stand_in.knowledge.prepare_text(original.sha256, actor="jutta")
    assert version["chars"] == 29 and version["diag_other"] == 1 and version["possibly_incomplete"] == 1


@REAL
def test_1_real_a_pdf_that_needs_a_password_is_told_as_such(real, tmp_path):
    """The premise, on the installed program: an encrypted PDF whose user password is not empty ends with return
    code 1, and a line of its standard error begins with the phrase (seen by the counter; nothing else of it is
    read)."""
    original = real.put(encrypted(b"geheim"))
    error, row = failure_of(real, original)
    assert (row["code"], row["number"], row["tool"]) == ("pdf_password", 1, "pdftotext")
    assert german(str(error)) == f"Original {original.sha256[:12]}: {PASSWORD}"
    assert "Incorrect" not in str(error)
    page = shown(real, tmp_path, f"/quelle/{original.retrieval_id}")
    assert f"Noch keine Textfassung. Letzter Versuch: Original {original.sha256[:12]}: {PASSWORD}" in page


@REAL
def test_1_real_an_encrypted_pdf_that_opens_without_a_password_is_read(real):
    """The same file with an empty user password: no password is needed, the text is read. Not a failure, and
    nothing here says "protected"."""
    original = real.put(encrypted(b""))
    version = real.knowledge.prepare_text(original.sha256, actor="jutta")
    assert LINE.format(1, 0) in real.text(version) and stored(real.knowledge.path) == []


@REAL
def test_1_real_a_damaged_pdf_is_not_told_as_protected_by_a_password(real):
    assert "pdf_password" in texts.FAILURES
    whole = pdf([text_page(1), text_page(2)])
    original = real.put(whole[:len(whole) // 2])
    error, row = failure_of(real, original)
    assert row["code"] == "pdf_not_opened" and NOT_OPENED in german(str(error))


# -- 2: a database at 16 with the earlier set of codes ---------------------------------------------------------------

# The CHECK of the codes as every database had it that reached 16 before this package (commit 9d39305).
EARLIER_CODES = ("CHECK (code IN ('pdf_not_opened', 'pdf_text_not_permitted', 'pdftotext_failed', 'time_limit', "
                 "'text_limit', 'cpu_limit', 'memory_budget', 'watch_lost', 'signal', 'output_held', 'limits_not_set', "
                 "'memory_unreadable', 'pdftotext_missing', 'no_text_layer', 'no_json_text', 'text_not_decodable', "
                 "'other'))")
NEW_ROW = ("INSERT INTO text_failures (original_sha256, pointer, representation, code, number, tool, tool_version, "
           f"at, actor) VALUES ('{'ab' * 32}', '', '{source_text.PDF_TEXT}', 'pdf_password', 1, 'pdftotext', "
           "'pdftotext version 26.11.0', '2026-12-06T10:00:00+00:00', 'jutta')")


@pytest.fixture
def earlier(root):  # noqa: F811
    """A store whose knowledge database is at version 16 with ``text_failures`` in the wording of the earlier set
    of codes, its triggers, and one row."""
    original = no_text(root)
    knowledge = knowledge_of(root)
    refused(knowledge, original.sha256)
    path = knowledge.path
    wording = next(e[3] for e in catalogue(path) if e[0] == "table" and e[1] == "text_failures")
    before = re.sub(r"CHECK \(code IN \([^)]*\)\)", EARLIER_CODES, wording)
    assert before.count(EARLIER_CODES) == 1 and "pdf_password" not in before
    db = sqlite3.connect(path)
    try:
        with db:
            db.execute("CREATE TABLE beiseite AS SELECT * FROM text_failures")
            db.execute("DROP TABLE text_failures")
            db.execute(before)
            db.execute("INSERT INTO text_failures SELECT * FROM beiseite")
            db.execute("DROP TABLE beiseite")
            for statement in sqlite_schema.statements(knowledge_store.TEXT_FAILURES_16_AROUND):
                name = re.match(r"\s*CREATE TRIGGER (\w+)", statement).group(1)
                if db.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (name,)).fetchone() is None:
                    db.execute(statement)
        with pytest.raises(sqlite3.IntegrityError):             # the premise: this table refuses the new code
            db.execute(NEW_ROW)
        db.rollback()
    finally:
        db.close()
    rows = stored(path)
    assert version_of(path) == 16 and len(rows) == 1
    return SimpleNamespace(root=root, path=path, rows=rows, original=original)


@pytest.mark.usefixtures("held_at_16")       # about the step to 16 alone; the step to 17 does not run (#204)
def test_2_a_database_at_16_with_the_earlier_codes_gets_todays_wording_when_opened_and_keeps_its_rows(earlier, fresh):  # noqa: F811
    before = dump(earlier.path)
    knowledge = knowledge_of(earlier.root)
    with knowledge._db() as db:
        db.execute(NEW_ROW)                                    # the new code can be recorded
    assert version_of(earlier.path) == 16
    assert catalogue(earlier.path) == catalogue(fresh), "the table of failed extractions kept its earlier wording"
    assert stored(earlier.path)[:1] == earlier.rows
    assert [r["code"] for r in stored(earlier.path)] == ["text_not_decodable", "pdf_password"]
    after = dump(earlier.path)
    after["text_failures"] = (after["text_failures"][0], after["text_failures"][1][:1])
    assert after == before, "a row of another table, or the row the table held, changed"
    db = sqlite_schema.open_read_only(earlier.path)
    try:
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
    finally:
        db.close()


@pytest.mark.usefixtures("held_at_16")       # about the step to 16 alone; the step to 17 does not run (#204)
def test_2_whoever_only_reads_a_database_with_the_earlier_codes_refuses_it_and_changes_nothing(earlier):
    before = earlier.path.read_bytes()
    with pytest.raises(KnowledgeError, match="not at the current schema version"):
        KnowledgeStore(cli_common.context(str(earlier.root), "fall"), EVERYTHING, read_only=True).claims()
    with sqlite_schema.reading_only():
        with pytest.raises(sqlite_schema.Behind):
            knowledge_of(earlier.root).claims()
    assert earlier.path.read_bytes() == before


@pytest.mark.usefixtures("held_at_16")       # about the step to 16 alone; the step to 17 does not run (#204)
def test_2_opened_again_nothing_is_done_and_whoever_only_reads_is_served(earlier, fresh):  # noqa: F811
    knowledge = knowledge_of(earlier.root)
    with knowledge._db():
        pass
    assert catalogue(earlier.path) == catalogue(fresh)
    once = earlier.path.read_bytes()
    for _ in range(2):
        with knowledge._db() as db:
            assert knowledge_store._lacks_of_16(db) is False
    assert earlier.path.read_bytes() == once, "a database in today's wording was written when it was opened again"
    assert stored(earlier.path) == earlier.rows
    assert KnowledgeStore(cli_common.context(str(earlier.root), "fall"), EVERYTHING, read_only=True).claims() == []


class Stopped(Exception):
    """Not an error of SQLite: the process stops here."""


@pytest.mark.usefixtures("held_at_16")       # about the step to 16 alone; the step to 17 does not run (#204)
def test_2_an_error_at_any_statement_rolls_the_rebuild_back_and_the_next_run_ends_correctly(earlier, fresh):  # noqa: F811
    before, schema = dump(earlier.path), catalogue(earlier.path)
    real_connect, stopped_at, number = sqlite3.connect, [], 0
    while True:
        number += 1
        seen = {"statements": 0, "stopped": None}

        class Watched(sqlite3.Connection):
            def execute(self, sql, *parameters):
                if self.in_transaction and seen["stopped"] is None:
                    seen["statements"] += 1
                    if seen["statements"] == number:
                        seen["stopped"] = " ".join(sql.split())[:60]
                        raise Stopped(seen["stopped"])
                return super().execute(sql, *parameters)

        def connect(database, *args, **kwargs):
            if str(database) == str(earlier.path):
                kwargs.setdefault("factory", Watched)
            return real_connect(database, *args, **kwargs)
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(sqlite3, "connect", connect)
            try:
                with knowledge_of(earlier.root)._db():
                    pass
            except Stopped:
                pass
        if seen["stopped"] is None:
            break
        stopped_at.append(seen["stopped"])
        assert version_of(earlier.path) == 16 and catalogue(earlier.path) == schema \
            and dump(earlier.path) == before, f"interrupted at {seen['stopped']!r}: something of the rebuild stayed"
        assert number < 200
    assert any(s.startswith("DROP TABLE text_failures") for s in stopped_at), \
        f"the table of the earlier codes was never made anew: {stopped_at}"
    assert stopped_at[-1].startswith("COMMIT")
    assert catalogue(earlier.path) == catalogue(fresh) and stored(earlier.path) == earlier.rows


def test_2_the_question_asked_at_every_opening_is_one_look_into_the_schema_table(fresh):  # noqa: F811
    """Its cost does not depend on what is stored: no statement reads a table of the store."""
    db = sqlite_schema.open_read_only(fresh)
    try:
        asked = []
        db.set_trace_callback(asked.append)
        assert knowledge_store._lacks_of_16(db) is False
        db.set_trace_callback(None)
    finally:
        db.close()
    assert len(asked) == 1 and "FROM sqlite_master" in asked[0] and "'text_failures'" in asked[0], asked
    assert not re.search(r"FROM\s+text_", asked[0])


# -- 3: the number of pages ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("text, pages", [
    ("Eine Seite\f", 1),                           # pdftotext: every page ends with a form feed
    ("Eins\fZwei\fDrei\f", 3),
    ("Eins\f\fDrei\f", 3),                         # an empty page in the middle
    ("\fZwei\f", 2),                               # an empty first page
    ("Eins\f\f", 2),                               # an empty last page
    ("\f", 1), ("\f\f\f", 3),                      # pages without any text
    ("Eins\fZwei", 2),                             # text after the last form feed: a page whose end was not written
    ("Eins\fZw", 2),                               # partial text of a damaged PDF, return code 0
    ("Seite eins\fSeite zwei: Text", 2),           # form feeds between pages
    ("Kein Seitenende", None), ("", None)])
def test_3_the_number_of_pages_of_a_text(text, pages):
    assert function(texts, "pages_of")(text) == pages


@pytest.mark.parametrize("text", ["Eine Seite\f", "Eins\fZwei\fDrei\f", "Eins\f\fDrei\f", "\fZwei\f", "Eins\fZwei",
                                  "Seite eins\fSeite zwei: Text"])
def test_3_the_page_of_a_place_is_what_it_was_and_never_beyond_the_number_of_pages(text):
    """``page_of`` had no such error: the page of a character is one more than the form feeds before it. Holds
    before and after this package; with the corrected count no character lies on a page beyond the last."""
    found = [texts.page_of(text, offset) for offset, character in enumerate(text) if character != "\f"]
    assert found == [text.count("\f", 0, offset) + 1 for offset, character in enumerate(text) if character != "\f"]
    assert found[0] == 1 + (text[0] == "\f")
    assert max(found) == function(texts, "pages_of")(text)


def test_3_the_page_of_a_quote_is_none_without_form_feeds_as_before():
    assert texts.page_of("Kein Seitenende", 5) is None


def test_3_a_new_text_version_stores_the_number_of_pages_its_text_has(stand_in):
    made = {text: stand_in.knowledge.prepare_text(stand_in.reads(text=text).sha256, actor="jutta")["pages"]
            for text in ("Eine Seite.\f", "Eins.\fZwei.\fDrei.\f", "Eins.\f\fDrei.\f", "Eins.\fZw", "Ohne Seitenende.")}
    assert made == {"Eine Seite.\f": 1, "Eins.\fZwei.\fDrei.\f": 3, "Eins.\f\fDrei.\f": 3, "Eins.\fZw": 2,
                    "Ohne Seitenende.": None}


def test_3_a_text_gained_for_one_use_and_not_stored_carries_the_same_number(stand_in):
    original = stand_in.reads(text="Eins.\fZwei.\fDrei.\f")
    version, text = stand_in.knowledge.stored_text(original.sha256, purpose=knowledge_store.TEXT_MARK)
    assert version["id"] is None and text.count("\f") == 3 and version["pages"] == 3


@REAL
@pytest.mark.parametrize("pages", [1, 3])
def test_3_real_the_stored_number_is_the_number_of_pages_of_the_pdf(real, pages):
    original = real.put(pdf([text_page(number) for number in range(1, pages + 1)]))
    version = real.knowledge.prepare_text(original.sha256, actor="jutta")
    assert real.text(version).count("\f") == pages and real.text(version).endswith("\f")     # the premise
    assert version["pages"] == pages, f"a PDF of {pages} page(s) is stored as one of {version['pages']}"


@REAL
def test_3_real_the_page_of_a_quote_is_the_page_it_stands_on(real):
    """Evidence stores the page of its quote. It was right before the correction of the count and is the same
    after it: first page, last page, and the page after one without text."""
    knowledge = real.knowledge
    whole = real.put(pdf([text_page(1), text_page(2), text_page(3)]))
    gap = real.put(pdf([text_page(1), None, text_page(3)]), name="luecke.pdf")
    claim = knowledge.add_claim("Das Dokument hat eine Textebene.", kind="quellenaussage", rendering="sinngemaess",
                                actor="jutta")
    found = {(name, page): knowledge.add_quote(claim, sha256=original.sha256, quote=LINE.format(page, 5),
                                               actor="jutta")["page"]
             for name, original, numbers in (("whole", whole, (1, 2, 3)), ("gap", gap, (1, 3))) for page in numbers}
    assert found == {("whole", 1): 1, ("whole", 2): 2, ("whole", 3): 3, ("gap", 1): 1, ("gap", 3): 3}
    assert [e["page"] for e in knowledge.evidence(claim)] == [1, 2, 3, 1, 3]


def as_before_the_correction(text: str):
    return text.count("\f") + 1 if "\f" in text else None


def test_3_a_row_made_before_the_correction_keeps_its_number_and_is_shown_by_its_text(stand_in, tmp_path, capsys,
                                                                                        monkeypatch):
    """An older row holds one page too many. It is never rewritten; what a person sees is counted from the text.
    The page of its evidence is what it was."""
    original = stand_in.reads(text="Eins: erste Seite.\fZwei: zweite Seite.\fDrei: dritte Seite.\f")
    knowledge = stand_in.knowledge
    with pytest.MonkeyPatch.context() as before:
        before.setattr(texts, "pages_of", as_before_the_correction, raising=False)
        version = knowledge.prepare_text(original.sha256, actor="jutta")
        claim = knowledge.add_claim("Drei Seiten.", kind="quellenaussage", rendering="sinngemaess", actor="jutta")
        assert knowledge.add_quote(claim, sha256=original.sha256, quote="dritte Seite", actor="jutta")["page"] == 3
    assert version["pages"] == 4                                    # as every row of a PDF was stored
    again = knowledge.prepare_text(original.sha256, actor="jutta")      # the stored one is taken, none is made
    assert again["id"] == version["id"] and again["pages"] == 4
    assert [(r["id"], r["pages"]) for r in rows_of(knowledge, original.sha256)] == [(version["id"], 4)]
    assert [e["page"] for e in knowledge.evidence(claim)] == [3]
    assert knowledge.add_quote(claim, sha256=original.sha256, quote="zweite Seite", actor="jutta")["page"] == 2
    assert function(knowledge, "page_statistics")(version["id"]) == {"pages": 3, "with_text": 3, "without_text": 0}
    for where in (shown(stand_in, tmp_path, f"/quelle/{original.retrieval_id}"),
                  shown(stand_in, tmp_path, f"/textfassung/{version['id']}"), listed(stand_in, original, capsys)):
        assert note(3, 3, 0) in where and "4 Seiten" not in where and "Seiten laut Textfassung: 4" not in where


# -- 4: page statistics, a hint --------------------------------------------------------------------------------------

@pytest.mark.parametrize("text, expected", [
    ("Eins\fZwei\fDrei\f", (3, 3, 0)),
    ("Eins\f\fDrei\f", (3, 2, 1)),
    ("Eins\f \n\t\fDrei\f", (3, 2, 1)),            # a page of white space has no text
    ("\f\f\fVier\f\f", (5, 1, 4)),
    ("Eins\fZw", (2, 2, 0)),
    ("Eins\f\n", (2, 1, 1)),
    ("X\f", (1, 1, 0))])
def test_4_the_statistics_of_a_pdftotext_text(text, expected):
    found = function(texts, "page_statistics")(text, source_text.PDF_TEXT)
    assert (found["pages"], found["with_text"], found["without_text"]) == expected
    assert found["pages"] == texts.pages_of(text) == found["with_text"] + found["without_text"]


@pytest.mark.parametrize("text, representation", [
    ("Eins\fZwei\f", source_text.PAGE_SOURCE),               # no PDF
    ("Eins\fZwei\f", source_text.HTML_TEXT),
    ("Eins\fZwei\f", "JSON field /text"),
    ("Eins\fZwei\f", "pdftotext -layout"),                  # another way of reading a PDF than today's
    ("Ein PDF-Text ohne Seitenende", source_text.PDF_TEXT),  # pages are expected and none is marked
    ("", source_text.PDF_TEXT)])
def test_4_where_the_statistics_are_not_reliable_they_are_unknown(text, representation):
    assert function(texts, "page_statistics")(text, representation) is None


def test_4_the_sentence_says_it_is_a_hint_and_never_that_a_page_is_scanned():
    worded = function(texts, "page_note")
    known = worded({"pages": 12, "with_text": 1, "without_text": 11})
    assert known.startswith(note(12, 1, 11)) and "Hinweis" in known and HINT in known
    assert "ohne dass pdftotext etwas meldet" in known
    unknown = worded(None)
    assert unknown.startswith(UNKNOWN) and "0" not in unknown
    for sentence in (known, unknown):
        assert "scan" not in sentence.lower() and "vollständig gelesen" not in sentence


def test_4_shown_on_both_pages_and_by_the_command_line(stand_in, tmp_path, capsys):
    original = stand_in.reads(text="\f\fDrei: die einzige Seite mit Text.\f\f")
    version = stand_in.knowledge.prepare_text(original.sha256, actor="jutta")
    for where in (shown(stand_in, tmp_path, f"/quelle/{original.retrieval_id}"),
                  shown(stand_in, tmp_path, f"/textfassung/{version['id']}"), listed(stand_in, original, capsys)):
        assert note(4, 1, 3) in where and HINT in where and UNKNOWN not in where
        assert "gescannt" not in where


def test_4_unknown_for_a_text_that_is_no_pdf_and_for_a_pdf_text_without_a_page_end(stand_in, tmp_path, capsys):
    html = put_html(stand_in.root, b"<html><body><p>Der Verband fordert einen Kostendeckel von einem Prozent "
                                   b"f\xc3\xbcr alle Depots im Land.</p></body></html>")
    unmarked = stand_in.reads(text="Ein PDF-Text ohne jedes Seitenende.")
    for original in (html, unmarked):
        version = stand_in.knowledge.prepare_text(original.sha256, actor="jutta")
        assert function(stand_in.knowledge, "page_statistics")(version["id"]) is None
        for where in (shown(stand_in, tmp_path, f"/quelle/{original.retrieval_id}"),
                      shown(stand_in, tmp_path, f"/textfassung/{version['id']}"), listed(stand_in, original, capsys)):
            assert UNKNOWN in where and "Seiten laut Textfassung" not in where


def test_4_unknown_and_no_error_where_the_text_cannot_be_read_now(stand_in, capsys, monkeypatch):
    original = stand_in.reads(text="Eins.\fZwei.\f")
    knowledge = stand_in.knowledge
    version = knowledge.prepare_text(original.sha256, actor="jutta")
    statistics = function(knowledge, "page_statistics")
    assert statistics(version["id"]) == {"pages": 2, "with_text": 2, "without_text": 0}
    assert statistics(version["id"] + 1000) is None                                # no such text version
    path = knowledge._text_path(version["sha256"])
    kept = path.read_bytes()
    path.write_bytes(b"Eins.\fZwei.\fDrei.\f")                                     # not the text the row names
    assert statistics(version["id"]) is None
    assert UNKNOWN in listed(stand_in, original, capsys)
    path.write_bytes(kept)
    monkeypatch.setattr(knowledge, "_permission", lambda sha256, cache=None: ("withdrawn", "not permitted any more"))
    assert statistics(version["id"]) is None                                       # the original may not be read


@REAL
def test_4_real_a_page_lost_without_a_message_is_missing_in_the_statistics_too(real):
    """Why the numbers are a hint (B-21): a page tree that names one page less than it has loses the page without
    any message, and the statistics count the pages of the text, not of the PDF."""
    original = real.put(one_page_less_counted(), name="eine-seite-weniger.pdf")
    version = real.knowledge.prepare_text(original.sha256, actor="jutta")
    assert version["possibly_incomplete"] == 0
    assert function(real.knowledge, "page_statistics")(version["id"]) == {"pages": 3, "with_text": 3,
                                                                          "without_text": 0}
    assert version["pages"] == 3


# -- 5: no rule of 100 characters -------------------------------------------------------------------------------------

@pytest.mark.parametrize("text", ["", "\f", "\f\f\f", " \n\t\f \r\n\f", "  \f"],
                         ids=["nothing", "one empty page", "three empty pages", "white space only",
                              "no-break and em space only"])
def test_5_a_text_without_any_character_that_is_not_white_space_is_refused(stand_in, text):
    original = stand_in.reads(text=text)
    error, row = failure_of(stand_in, original)
    english = str(error)
    assert (row["code"], row["number"]) == ("no_text_layer", None)
    assert german(english) == f"Original {original.sha256[:12]}: {NO_TEXT_LAYER_WHOLE}"
    assert "no extractable text layer found" in english
    assert "scan" not in english.lower() and "OCR" not in english and "gescannt" not in german(english)
    assert stand_in.knowledge.text_versions_of(original.sha256) == []


@pytest.mark.parametrize("text, chars, expected", [
    ("Wort\f", 5, (1, 1, 0)),                                   # one word
    ("x", 1, None),                                             # one character, no page end
    ("\f\f\f\f\fNur diese Seite hat Text.\f\f\f\f\f\f\f", 37, (12, 1, 11)),
    ("9\f\f", 3, (2, 1, 1))])
def test_5_a_text_with_any_character_gets_a_text_version_however_short(stand_in, text, chars, expected):
    original = stand_in.reads(text=text)
    version = stand_in.knowledge.prepare_text(original.sha256, actor="jutta")
    assert version["chars"] == chars and stand_in.text(version) == text
    found = function(stand_in.knowledge, "page_statistics")(version["id"])
    assert (found and (found["pages"], found["with_text"], found["without_text"])) == expected
    assert stored(stand_in.knowledge.path) == []


@REAL
@pytest.mark.parametrize("name, content", [
    ("a page without content", pdf([None])),
    ("three pages that are an image only", pdf([IMAGE_ONLY] * 3)),
    ("a page whose text is blanks only", pdf([b"BT /F1 11 Tf 50 780 Td (     ) Tj ET"]))],
    ids=["no content", "image only", "blanks only"])
def test_5_real_a_pdf_without_any_text_is_refused_with_the_fixed_sentence(real, tmp_path, name, content):
    original = real.put(content)
    error, row = failure_of(real, original)
    assert row["code"] == "no_text_layer"
    assert german(str(error)) == f"Original {original.sha256[:12]}: {NO_TEXT_LAYER_WHOLE}"
    page = shown(real, tmp_path, f"/quelle/{original.retrieval_id}")
    assert NO_TEXT_LAYER in page and "gescannt" not in page and "scanned" not in str(error)


@REAL
def test_5_real_one_word_gets_a_text_version(real, tmp_path):
    original = real.put(pdf([b"BT /F1 11 Tf 50 780 Td (Kurz.) Tj ET"]))
    version = real.knowledge.prepare_text(original.sha256, actor="jutta")
    assert real.text(version).strip() == "Kurz." and version["pages"] == 1
    claim = real.knowledge.add_claim("Kurz.", kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    assert real.knowledge.add_quote(claim, sha256=original.sha256, quote="Kurz.", actor="jutta")["status"] == "verified"
    assert note(1, 1, 0) in shown(real, tmp_path, f"/quelle/{original.retrieval_id}")


@REAL
def test_5_real_of_many_pages_only_one_has_text_and_the_statistics_show_it(real, tmp_path, capsys):
    content = pdf([None] * 4 + [IMAGE_ONLY] * 3 + [b"BT /F1 11 Tf 50 780 Td (Nur hier steht Text.) Tj ET"]
                  + [IMAGE_ONLY] * 4)
    original = real.put(content)
    version = real.knowledge.prepare_text(original.sha256, actor="jutta")
    assert version["pages"] == 12 and version["possibly_incomplete"] == 0
    assert real.knowledge.page_statistics(version["id"]) == {"pages": 12, "with_text": 1, "without_text": 11}
    claim = real.knowledge.add_claim("Text.", kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    assert real.knowledge.add_quote(claim, sha256=original.sha256, quote="Nur hier steht Text.",
                                    actor="jutta")["page"] == 8
    for where in (shown(real, tmp_path, f"/quelle/{original.retrieval_id}"),
                  shown(real, tmp_path, f"/textfassung/{version['id']}"), listed(real, original, capsys)):
        assert note(12, 1, 11) in where and HINT in where and "gescannt" not in where


def font_missing(pages: int = 8) -> bytes:
    """Every page names its font by an object the file does not have (same length; nothing else changes)."""
    content = pdf([text_page(number) for number in range(1, pages + 1)])
    font = f"/F1 {3 + 2 * pages} 0 R".encode()
    missing = f"/F1 {90 + pages} 0 R".encode()
    assert content.count(font) == pages and len(font) == len(missing)
    return content.replace(font, missing)


@REAL
def test_5_real_a_pdf_whose_font_is_missing_is_not_told_as_scanned(real, tmp_path):
    """Measured before this package: pdftotext ends with 0, writes its complaints and no character of text, and
    the document was told as "scanned". It has a text layer nobody could read; the sentence claims no cause."""
    original = real.put(font_missing())
    error, row = failure_of(real, original)
    assert row["code"] == "no_text_layer"
    german_sentence = german(str(error))
    assert german_sentence == f"Original {original.sha256[:12]}: {NO_TEXT_LAYER_WHOLE}"
    page = shown(real, tmp_path, f"/quelle/{original.retrieval_id}")
    for where in (str(error), german_sentence, page):
        assert "scan" not in where.lower() and "OCR" not in where and "Syntax" not in where


@REAL
def test_5_real_a_damaged_pdf_with_part_of_its_text_is_stored_marked_and_counted(real, tmp_path, capsys):
    """Return code 0 and part of the text (B-21): stored, marked as possibly incomplete by what the parser
    reported, and the statistics shown beside the mark."""
    original = real.put(garbled(), name="beschaedigt.pdf")
    version = real.knowledge.prepare_text(original.sha256, actor="jutta")
    text = real.text(version)
    assert LINE.format(1, 0) in text and LINE.format(2, 29) not in text and LINE.format(4, 29) in text
    assert version["possibly_incomplete"] == 1 and version["pages"] == 4
    found = real.knowledge.page_statistics(version["id"])
    assert found["pages"] == 4 and found["with_text"] + found["without_text"] == 4 and found["with_text"] >= 3
    for where in (shown(real, tmp_path, f"/quelle/{original.retrieval_id}"), listed(real, original, capsys)):
        assert note(4, found["with_text"], found["without_text"]) in where and HINT in where
        assert "der Text kann unvollständig sein" in where


def test_5_no_sentence_of_a_failure_and_no_page_claims_a_scan():
    """„Gescannt“ is a cause nobody proved. No German sentence of a failure, no English message of the PDF
    extraction and neither page of a text version says it."""
    for code, sentence in texts.FAILURES.items():
        assert "scan" not in sentence.lower(), code
    assert texts.FAILURES["no_text_layer"].startswith(NO_TEXT_LAYER + " ")
    templates = Path(knowledge_store.__file__).parents[1] / "redaktion" / "templates"
    for name in ("source.html.j2", "text.html.j2"):
        assert "scan" not in (templates / name).read_text(encoding="utf-8").lower(), name
    module = Path(source_text.__file__).read_text(encoding="utf-8")
    assert "(scanned?)" not in module and "< 100" not in module
