"""K3a (#198): what a person is told when a text version is missing or the text of a PDF could not be gained
(sections 4.8 to 4.10; conditions of check point 2).

- **The claim page** tells two states of a quote on an older HTML text version apart: today's text version is
  not stored („Derzeit nicht prüfbar – aktuelle Textfassung fehlt.“), or it is stored and does not hold the quote
  („Neu zu belegen.“). The request gains no text and writes none for either.
- **A missing text version** (``TextMissing`` and the messages that carry it) names the concrete way to make it:
  the job „Text gewinnen“, started with „Textfassung und Suchindex nachholen“ on the page of the document, and
  ``knowledge text prepare`` with the SHA-256 on the command line.
- **The PDF child process** (``documents/source_text.py``): every reason it gives has a German form that says what
  the person can do; a failed ``pdftotext`` is told by its return code and never as "scanned".

The German sentences are asserted literally, each produced by a real request of the Redaktion (Starlette's test
client) or, for the reasons of the child process, by a real run against a program in the place of ``pdftotext``
(``test_k3a_child_process``). No message repeats a quote, standard error or anything of a document."""

import html
import os
import re
import signal

import pytest

from open_intelligence import cli_common
from open_intelligence.documents import source_text
from open_intelligence.knowledge import cli as knowledge_cli
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.collections import Collections
from open_intelligence.knowledge.store import KnowledgeError
from open_intelligence.redaktion.messages import german
from protection_fixtures import AUTHORITY
from test_k3a_child_process import GOOD_TEXT, MIB, STDERR_MARK, TEXT_MARK, scene  # noqa: F401 - ``scene``: fixture
from test_k3a_text_reuse import (CASE, HEAD_ONLY, PAGE, PURPOSE, SECOND_QUOTE, STATUS, Extractions, before_k3a,
                                 forget_todays_text, html_claim, knowledge_of, prepared, redaktion,  # noqa: F401
                                 root, rows_of, send, text_files, world)  # noqa: F401 - fixtures of that module

MISSING = "Derzeit nicht prüfbar – aktuelle Textfassung fehlt."
RECHECK = "Neu zu belegen."
BUTTON = "Textfassung und Suchindex nachholen"


def way(sha256: str, where: str = "workspace fall") -> str:
    """The German sentence for a text version that is not stored, with the way to make it."""
    return (f"Vom Dokument (Original {sha256[:12]}) ist in {where} noch keine Textfassung gespeichert, und hier "
            f"wird keine erzeugt. Sie entsteht im Auftrag „Text gewinnen“: auf der Seite des Dokuments (unter "
            f"„Quellen“) „{BUTTON}“ wählen; auf der Kommandozeile: knowledge text prepare {sha256}. Danach "
            f"erneut versuchen.")


def told(answer) -> str:
    """The message of the error page, as a person reads it."""
    found = re.search(r'<p class="fehler" role="alert">(.*?)</p>', answer.text, re.S)
    assert found, f"no error page ({answer.status_code})"
    return html.unescape(found.group(1))


def readable(page: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", page))


# -- the claim page: today's text version is missing, or the quote is to be given anew ---------------------

@pytest.mark.parametrize("content, quote, after", [(PAGE, "Der Verband fordert", "verified"),
                                                   (HEAD_ONLY, "Verband fordert Abschaffung", "recheck")],
                         ids=["the quote is in today's text", "the quote is not in today's text"])
def test_the_claim_page_says_that_todays_text_version_is_missing_and_gains_none(root, tmp_path, monkeypatch,
                                                                                content, quote, after):
    """A quote on an older HTML text version; today's text version is not stored. The page says so and names
    the way; the request gains no text and stores neither a text version nor a text file. After the job „Text
    gewinnen“ the page says „Neu zu belegen.“ if today's text does not hold the quote, and nothing if it does."""
    made = html_claim(root, todays=False, content=content, quote=quote, confirmed=False)
    world = type("World", (), {"root": root})
    app, client = redaktion(world, tmp_path)
    seen = Extractions(monkeypatch, app)
    assert ("open_intelligence.documents.source_text", "text_of") in seen.held_by
    rows, files = rows_of(made.knowledge, made.page.sha256), text_files(made.knowledge)

    shown = readable(client.get(f"/aussage/{made.claim}").text)
    assert MISSING in shown and RECHECK not in shown
    assert way(made.page.sha256) in shown
    assert quote not in way(made.page.sha256)
    assert seen.extract == []
    assert rows_of(made.knowledge, made.page.sha256) == rows and text_files(made.knowledge) == files
    page = client.get(f"/aussage/{made.claim}").text
    assert f'<a href="/quelle/{made.page.retrieval_id}">' in page       # the way to the page of the document

    answer = send(app, client, "POST", f"/quelle/{made.page.retrieval_id}/verarbeiten")   # the job, as a person
    assert answer.status_code == 303 and answer.headers["location"].startswith("/quellen/auftrag/")
    seen.finish()
    assert {where for where, _ in seen.extract} == {"job"}
    assert len(rows_of(made.knowledge, made.page.sha256)) == len(rows) + 1
    seen.forget()
    shown = readable(client.get(f"/aussage/{made.claim}").text)
    assert MISSING not in shown and seen.extract == []
    assert made.knowledge.status(made.claim)["quote"] == after
    if after == "recheck":
        assert RECHECK in shown and "nicht im heutigen Text des Originals" in shown
    else:
        assert RECHECK not in shown and "Heutige Prüfung nicht möglich" not in shown


# -- the claim page: the explanation in parentheses is German, whatever keeps today's check from running ------

TODAY_RECHECK = ("Neu zu belegen. Das Zitat steht nur in der früheren Textfassung, nicht im heutigen Text des "
                 "Originals. Es bleibt dort nachprüfbar, ist aber für eine neue Veröffentlichung nicht verwendbar, "
                 "bis es aus der aktuellen Textfassung neu belegt ist.")
TODAY_UNAVAILABLE = ("Heutige Prüfung nicht möglich: Ob das Zitat im heutigen Text des Originals steht, ließ sich "
                     "nicht feststellen. Es bleibt in seiner früheren Textfassung nachprüfbar, ist aber nicht "
                     "verwendbar, bis die Prüfung wieder möglich ist.")
RECHECK_DETAIL = "Das Zitat steht nicht im heutigen Text des Originals, nur in seiner früheren Textfassung."
# what is done to the store first -> the explanation in parentheses, with the number of today's text version
TODAY_DETAILS = {
    "the text file of today's text version is missing":
        "Grund: Die Textdatei der Textfassung {} fehlt oder ist keine reguläre Datei.",
    "the text file of today's text version is a link":
        "Grund: Die Textdatei der Textfassung {} fehlt oder ist keine reguläre Datei.",
    "the text file of today's text version has another SHA-256":
        "Grund: Die Textdatei der Textfassung {} stimmt nicht mit ihrem SHA-256 überein.",
    "the bytes of the original are missing": "Grund: Die gespeicherten Bytes des Originals fehlen.",
    "the bytes of the original are not the stored ones":
        "Grund: Die gespeicherten Bytes des Originals stimmen nicht mit dem aufgezeichneten SHA-256 überein.",
}


def warnings_of(page: str) -> list[str]:
    """Every warning paragraph of a page, as a person reads it."""
    return [" ".join(readable(found).split()) for found in re.findall(r'<p class="fehler">(.*?)</p>', page, re.S)]


def test_the_claim_page_explains_in_german_why_a_quote_is_to_be_given_anew(root, tmp_path):
    """„Neu zu belegen.“: today's text version is stored and does not hold the quote."""
    made = html_claim(root, todays=True, content=HEAD_ONLY, quote="Verband fordert Abschaffung", confirmed=False)
    app, client = redaktion(type("World", (), {"root": root}), tmp_path)
    page = client.get(f"/aussage/{made.claim}").text
    assert f"{TODAY_RECHECK} ({RECHECK_DETAIL})" in warnings_of(page)
    assert "the quote" not in page and "today's" not in html.unescape(page)


@pytest.mark.parametrize("what", list(TODAY_DETAILS))
def test_the_claim_page_explains_in_german_why_todays_check_is_not_possible(root, tmp_path, what):
    """„Heutige Prüfung nicht möglich“: today's text version is stored, and its file or the original is not
    readable as stored. The reason in parentheses is German; the request changes nothing."""
    from test_k3a_text_reuse import damage
    made = html_claim(root, todays=True)
    todays = rows_of(made.knowledge, made.page.sha256)[-1]
    text_file = made.knowledge._text_path(todays["sha256"])
    stored_bytes = cli_common.context(root, None).originals()._object_path(made.page.sha256)
    if "text file" in what:
        damage(text_file, {"missing": "missing", "a link": "a link"}.get(what.rsplit(" is ")[-1], "another SHA-256"),
               tmp_path)
    elif what.endswith("are missing"):
        stored_bytes.unlink()
    else:
        stored_bytes.chmod(0o600)
        stored_bytes.write_bytes(b"<p>Etwas anderes.</p>")
    app, client = redaktion(type("World", (), {"root": root}), tmp_path)
    rows = rows_of(made.knowledge, made.page.sha256)
    page = client.get(f"/aussage/{made.claim}").text
    assert f"{TODAY_UNAVAILABLE} ({TODAY_DETAILS[what].format(todays['id'])})" in warnings_of(page)
    shown = html.unescape(page)
    assert "today's" not in shown and "Error" not in shown and "the text of" not in shown
    assert rows_of(made.knowledge, made.page.sha256) == rows


def test_other_reasons_of_todays_check_have_a_german_form():
    """Reasons no request is made for here (source rules of the original withdrawn, the originals' store not
    readable, an error nobody foresaw): worded from the message as ``_recheck`` gives it. An unknown error keeps
    its type and its own words; it is never dropped."""
    def said(error: str) -> str:
        return german(f"today's check is not possible ({error})")
    assert said("StoreError: restricted: source restrictions do not permit persist-derived for purpose "
                "'research'") == "Grund: Die Quellregeln dieses Originals erlauben das nicht (persist-derived)."
    assert said("StoreError: store_unavailable: OperationalError") == \
        "Grund: Der Speicher der Originale ist derzeit nicht lesbar."
    assert said("OriginalError: the text of original 0123456789ab is blocked here") == \
        "Grund: Der Text von Original 0123456789ab ist hier gesperrt."
    assert said("KnowledgeError: text version 7 of this original is blocked") == \
        "Grund: Die Textfassung 7 dieses Originals ist gesperrt."
    assert said("OperationalError: disk I/O error") == "Grund: Fehler vom Typ OperationalError: disk I/O error"
    assert said("RecursionError: ") == "Grund: Fehler vom Typ RecursionError"


# -- a missing text version names the way to the job --------------------------------------------------------

def test_a_quote_of_a_document_without_a_text_version_names_the_job_and_links_to_its_page(world, tmp_path):
    """``TextMissing`` itself: a verbatim claim from a document of which no text version is stored."""
    app, client = redaktion(world, tmp_path)
    answer = send(app, client, "POST", f"/quelle/{world.fresh.retrieval_id}/woertlich",
                  {"quote": SECOND_QUOTE, "fall": CASE})
    assert answer.status_code == 400
    assert told(answer) == way(world.fresh.sha256)
    assert f'<a href="/quelle/{world.fresh.retrieval_id}">' in answer.text
    assert f"dort „{BUTTON}“" in readable(answer.text)
    # the page the link leads to offers the job under exactly this name
    assert f'<button type="submit">{BUTTON}</button>' in client.get(f"/quelle/{world.fresh.retrieval_id}").text


def test_todays_check_of_an_older_quote_names_the_job(world, tmp_path):
    """„today's check is not possible (TextMissing: …)“, as the claim page shows it."""
    app, client = redaktion(world, tmp_path)
    before_k3a(world, None)
    shown = readable(client.get(f"/aussage/{world.html}").text)
    assert f"{MISSING} ({way(world.page.sha256)}" in shown


def test_a_quote_mark_of_a_document_without_a_text_version_names_the_job(world, tmp_path):
    """„[[…]]: document … cannot be read now: no text version …“, the obstacle of an approval."""
    app, client = redaktion(world, tmp_path)
    answer = send(app, client, "POST", "/artikel/neu/status", STATUS)
    assert answer.status_code == 400
    assert told(answer) == (f'Freigabe nicht möglich: [[{world.s2} > "{SECOND_QUOTE}"]]: Dokument {world.s2}: '
                            + way(world.fresh.sha256))
    assert f'<a href="/quelle/{world.fresh.retrieval_id}">' in answer.text


def test_a_vorschrift_mark_of_a_case_without_its_text_versions_names_the_job(world, tmp_path):
    """„[[…]]: the Verlauf of case … cannot be computed: no text version …“."""
    app, client = redaktion(world, tmp_path)
    answer = send(app, client, "POST", "/artikel/verlauf/status", STATUS)
    assert answer.status_code == 400
    message = told(answer)
    missing = next(o for o in (world.fresh, world.v1, world.v2) if o.sha256[:12] in message)
    assert message == (f"Freigabe nicht möglich: [[§ 1]]: Der Verlauf des Falls {CASE} lässt sich nicht berechnen: "
                       + way(missing.sha256))
    assert f'<a href="/quelle/{missing.retrieval_id}">' in answer.text


def test_an_approval_refused_for_a_claim_on_an_older_html_text_version_names_the_job(world, tmp_path):
    """The article ``seite`` cites a claim whose quote rests on an older HTML text version, and today's text
    version is not stored: the claim is not usable, and the refusal says how to make it usable."""
    app, client = redaktion(world, tmp_path)
    before_k3a(world, None)
    answer = send(app, client, "POST", "/artikel/seite/status", {"to": "approved", "purpose": PURPOSE,
                                                                 "basis_version": "1"})
    assert answer.status_code == 400
    assert told(answer) == (f"Freigabe nicht möglich: 1 Hindernisse, z. B. Passage 2: A{world.html} nicht verwendbar "
                            "(Stützung bestätigt, Zitat derzeit nicht prüfbar, Verlaufsbefund kein Beleg): "
                            + way(world.page.sha256))
    assert f'<a href="/quelle/{world.page.retrieval_id}">' in answer.text


def test_the_last_check_of_an_approval_names_the_command_for_the_missing_text_version(world, capsys):
    """On the command line the text of today's check is gained (4.9), so the claim is usable there; the last
    check inside the write transaction gains none (4.8) and refuses. The refusal names ``knowledge text
    prepare`` with the SHA-256; after that command the same approval is stored."""
    knowledge = knowledge_of(world.root)
    forget_todays_text(knowledge, world.page.sha256)
    with pytest.raises(KnowledgeError) as refused:
        Articles(knowledge).set_status("seite", "approved", actor="anna", purpose=PURPOSE)
    message = str(refused.value)
    assert message.startswith(f"cannot approve: claim A{world.html} is not usable now: no text version of original "
                              f"{world.page.sha256[:12]} ")
    assert message.endswith(f"'knowledge text prepare {world.page.sha256}'")
    assert german(message) == (f"Keine Freigabe: Aussage A{world.html} ist jetzt nicht verwendbar: "
                               + way(world.page.sha256))
    with pytest.raises(KnowledgeError) as refused:
        Collections(Articles(knowledge)).approve("netz", purpose=PURPOSE, actor="anna")
    assert str(refused.value).endswith(f"'knowledge text prepare {world.page.sha256}'")
    assert german(str(refused.value)) == (f"Keine Freigabe: Teil 1 (webseite, Fassung 1): Aussage A{world.html} ist "
                                          "jetzt nicht verwendbar: " + way(world.page.sha256))
    common = ["--workspace", "fall", "--actor", "anna", "--store", str(world.root)]
    capsys.readouterr()
    assert knowledge_cli.main(["text", "prepare", world.page.sha256, *common]) == cli_common.OK
    Articles(knowledge_of(world.root)).set_status("seite", "approved", actor="anna", purpose=PURPOSE)


def test_a_missing_text_version_of_a_json_field_names_the_field_in_the_command(root):
    from test_k3a_text_reuse import as_the_redaktion, json_original
    original = json_original(root)
    claim = knowledge_of(root).add_claim("Etwas.", kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    with pytest.raises(KnowledgeError) as refused:
        as_the_redaktion(root).add_quote(claim, sha256=original.sha256, pointer="/anhang", quote="Anhang der Akte",
                                         actor="jutta")
    assert str(refused.value).endswith(f"'knowledge text prepare {original.sha256} --pointer /anhang'")
    assert f"knowledge text prepare {original.sha256} --pointer /anhang. Danach" in german(str(refused.value))


# -- the reasons of the PDF child process, in German --------------------------------------------------------

AGAIN = f"Bitte erneut versuchen („{BUTTON}“ auf der Seite des Dokuments)"
PARTS = "Bitte das Dokument in kleineren Teilen aufnehmen."
NOT_OPENED = ("Die Datei lässt sich nicht als PDF öffnen: Sie ist beschädigt, unvollständig oder mit einem Kennwort "
              "geschützt. Es wurde kein Text gewonnen. Bitte die Datei prüfen oder neu beschaffen; eine OCR-Fassung "
              "hilft hier nicht.")
NOT_PERMITTED = "Das PDF erlaubt das Entnehmen von Text nicht. Es wurde kein Text gewonnen."
FAILED = ("pdftotext meldet einen Fehler (Code {}), zum Beispiel ein PDF ohne Seiten. Es wurde kein Text gewonnen.")
TIME = ("Die Textgewinnung aus dem PDF dauerte länger als die Zeitgrenze von {} s und wurde abgebrochen. Es wurde "
        f"kein Text gewonnen. {AGAIN}; gelingt es wieder nicht, das Dokument in kleineren Teilen aufnehmen.")
TEXT_LIMIT = ("Das PDF ergibt mehr Text, als die Grenze von {} MiB zulässt; die Textgewinnung wurde abgebrochen. Es "
              f"wurde kein Text gewonnen. {PARTS}")
CPU = ("Die Textgewinnung aus dem PDF brauchte mehr Rechenzeit als die Grenze von {} s und wurde beendet. Es wurde "
       f"kein Text gewonnen. {PARTS}")
MEMORY = ("Die Textgewinnung aus dem PDF belegte mehr Arbeitsspeicher als das Budget von {} MiB und wurde "
          f"abgebrochen. Es wurde kein Text gewonnen. {PARTS}")
UNWATCHED = ("Der Arbeitsspeicher der Textgewinnung ließ sich nicht mehr überwachen; sie wurde deshalb abgebrochen. "
             f"Es wurde kein Text gewonnen. {AGAIN}.")
SIGNAL = ("Die Textgewinnung (pdftotext) wurde von außen beendet (Signal {}). Es wurde kein Text gewonnen. "
          f"{AGAIN}; gelingt es wieder nicht, die Datei prüfen.")
OUTPUT = ("Die Textgewinnung (pdftotext) ist beendet, ihre Ausgabe aber nicht: Ein Prozess, den sie gestartet hat, "
          f"hält sie offen. Es wurde kein Text gewonnen. {AGAIN}; gelingt es wieder nicht, die Installation von "
          "pdftotext (Poppler) prüfen.")
LIMITS = ("Die Textgewinnung wurde nicht gestartet, weil sich ihre Grenzen (Rechenzeit, Speicher) auf diesem Rechner "
          "nicht setzen ließen. Es wurde kein Text gewonnen. Das liegt an der Einrichtung des Rechners, nicht an der "
          "Datei; bitte die Einrichtung prüfen.")
NO_WATCH = ("Auf diesem Rechner lässt sich nicht lesen, wie viel Arbeitsspeicher ein Prozess belegt; pdftotext liefe "
            "unüberwacht und wurde deshalb nicht gestartet. Es wurde kein Text gewonnen. Das liegt an der "
            "Einrichtung des Rechners, nicht an der Datei; bitte die Einrichtung prüfen.")
NOT_INSTALLED = ("pdftotext (Poppler) ist auf diesem Rechner nicht installiert. Es wurde kein Text gewonnen. Bitte "
                 f"Poppler installieren und danach auf der Seite des Dokuments „{BUTTON}“ wählen.")
NO_TEXT_LAYER = ("Das PDF hat keine verwertbare Textebene, zum Beispiel weil es ein gescanntes Dokument ist. Es wurde "
                 "kein Text gewonnen. Bitte eine Fassung mit Textebene (OCR-Fassung) aufnehmen und daraus zitieren.")


def unreadable_once_written(scene, monkeypatch) -> None:
    """The memory of the child cannot be read once it has written its text (this process's own still can)."""
    import time
    real = source_text._memory_of

    def memory_of(pid: int):
        if pid == os.getpid():
            return real(pid)
        deadline = time.monotonic() + 20
        while scene.stand_in.event("written") is None and time.monotonic() < deadline:
            time.sleep(0.01)
        return None
    monkeypatch.setattr(source_text, "_memory_of", memory_of)


# (what the child does, what the test changes first, the German sentence)
REASONS = {
    "return code 1": ({"text": GOOD_TEXT, "exit": 1}, None, NOT_OPENED),
    "return code 3": ({"text": GOOD_TEXT, "exit": 3}, None, NOT_PERMITTED),
    "return code 99": ({"text": GOOD_TEXT, "exit": 99}, None, FAILED.format(99)),
    "return code 2": ({"exit": 2}, None, FAILED.format(2)),
    "time limit": ({"text": GOOD_TEXT, "ignore_sigterm": True, "stay": True},
                   lambda s, m: m.setattr(source_text, "TIME_LIMIT_SECONDS", 1.0), TIME.format(1)),
    "text limit": ({"stdout_bytes": 3 * MIB},
                   lambda s, m: m.setattr(source_text, "MAX_TEXT_BYTES", 2 * MIB), TEXT_LIMIT.format(2)),
    "CPU limit": ({"text": GOOD_TEXT, "die_by": int(signal.SIGXCPU)}, None, CPU.format(300)),
    "memory budget": ({"text": GOOD_TEXT, "stay": True},
                      lambda s, m: m.setattr(source_text, "MEMORY_BUDGET_BYTES", 0), MEMORY.format(0)),
    "memory could not be read": ({"text": GOOD_TEXT, "stay": True}, unreadable_once_written, UNWATCHED),
    "ended by a signal": ({"text": GOOD_TEXT, "die_by": int(signal.SIGKILL)}, None,
                          SIGNAL.format(int(signal.SIGKILL))),
    "limits could not be set": ({"exit": 125}, None, LIMITS),
    "memory cannot be read on this system": ({"text": GOOD_TEXT},
                                             lambda s, m: m.setattr(source_text, "_memory_of", lambda pid: None),
                                             NO_WATCH),
    "pdftotext is not installed": ({"text": GOOD_TEXT},
                                   lambda s, m: m.setattr(source_text.shutil, "which", lambda name: None),
                                   NOT_INSTALLED),
    "no text layer": ({"text": "\f\f"}, None, NO_TEXT_LAYER),
}


@pytest.mark.parametrize("reason", list(REASONS))
def test_every_reason_of_the_pdf_child_process_has_a_german_form(scene, monkeypatch, reason):  # noqa: F811
    """The message of a real run that ends for this reason, and its German form: it says what happened, that no
    text was gained, and what the person can do. Neither repeats standard error or the text the child wrote."""
    behaviour, change, wording = REASONS[reason]
    sha256 = scene.pdf()
    scene.stand_in.install(**behaviour)
    if change is not None:
        change(scene, monkeypatch)
    outcome = scene.attempt(sha256)
    assert "refused" in outcome, outcome
    english = outcome["refused"]
    assert english.startswith(f"no text for {sha256[:12]}: ")
    assert german(english) == f"Original {sha256[:12]}: {wording}", english
    for message in (english, german(english)):
        assert STDERR_MARK not in message and TEXT_MARK not in message
    assert scene.knowledge.text_versions_of(sha256) == []


def test_an_output_that_does_not_end_has_a_german_form():
    """The one reason no run is made for here (a process the child started holds its output: T8 shows the run)."""
    english = ("no text for 0123456789ab: abcdef012345: pdftotext ended, but its output did not (a process it "
               "started holds it); nothing of its text is used")
    assert german(english) == f"Original 0123456789ab: {OUTPUT}"


def test_the_command_line_says_what_a_failed_pdftotext_means(scene):  # noqa: F811
    """The English messages of a return code other than 0: what it means and what to do, never "scanned"."""
    sha256 = scene.pdf()
    said = {}
    for code in (1, 3, 99):
        scene.stand_in.install(text=GOOD_TEXT, exit=code)
        said[code] = scene.attempt(sha256)["refused"]
        assert f"(return code {code})" in said[code] and "nothing of its text is used" in said[code]
        assert "scanned" not in said[code] and STDERR_MARK not in said[code]
    assert "could not open the file as a PDF" in said[1] and "damaged, incomplete or protected by a password" in said[1]
    assert "an OCR text of it does not help" in said[1]
    assert "does not permit" in said[3]
    assert "for example a PDF without pages" in said[99]


@pytest.mark.parametrize("reason", ["return code 1", "time limit"])
def test_the_redaktion_shows_the_reason_in_german_after_the_job(scene, tmp_path, monkeypatch, reason):  # noqa: F811
    """A person starts the job „Text gewinnen“ for a PDF; ``pdftotext`` fails. The page of the job leads back to
    the page of the document, which says in German why there is no text version and what to do, and goes on
    saying so when it is opened again."""
    behaviour, change, wording = REASONS[reason]
    sha256 = scene.pdf()
    [retrieval] = scene.ctx.originals().list(authority=AUTHORITY, sha256=sha256)
    scene.stand_in.install(**behaviour)
    if change is not None:
        change(scene, monkeypatch)
    app, client = redaktion(type("World", (), {"root": scene.root}), tmp_path)
    seen = Extractions(monkeypatch, app)
    started = send(app, client, "POST", f"/quelle/{retrieval.retrieval_id}/verarbeiten")
    assert started.status_code == 303
    seen.finish()
    done = client.get(started.headers["location"])
    assert done.status_code == 303 and done.headers["location"].startswith(f"/quelle/{retrieval.retrieval_id}?ok=")
    expected = f"Original {sha256[:12]}: {wording}"
    after = readable(client.get(done.headers["location"]).text)
    assert f"keine Textfassung: {expected}" in after                    # the message of the job
    again = readable(client.get(f"/quelle/{retrieval.retrieval_id}").text)
    assert f"Noch keine Textfassung. Letzter Versuch: {expected}" in again
    assert "gescannt" not in again and STDERR_MARK not in after + again and TEXT_MARK not in after + again
    assert scene.knowledge.text_versions_of(sha256) == []


def test_the_page_of_a_document_without_a_text_version_does_not_say_it_is_scanned(world, tmp_path):
    """No attempt is known: the page names no cause it does not know."""
    app, client = redaktion(world, tmp_path)
    shown = readable(client.get(f"/quelle/{world.fresh.retrieval_id}").text)
    assert "Noch keine Textfassung." in shown and "Letzter Versuch" not in shown
    assert "Bei einem gescannten PDF ohne Textebene entsteht keine" not in shown
    assert "Ohne Textfassung lässt sich ein Zitat nicht prüfen." in shown
