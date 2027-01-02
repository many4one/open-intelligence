"""German wording of what the knowledge layer reports in English (C1.0a).

The stores keep their English messages (command line, logs, tests); the Redaktion shows them in German.
Obstacles of an article carry a ``code`` and are worded from it. Error messages and export obstacles are
matched against known forms; a message that matches none is shown unchanged, never dropped.
"""

from __future__ import annotations

import math
import re

from open_intelligence.data import sqlite_busy
from open_intelligence.knowledge import texts
from open_intelligence.knowledge.labels import TODAY, state_name

FINDINGS = {"relabelled_fact": "als Meinung, Hypothese oder Einordnung gekennzeichnete Tatsache: belegen oder "
                               "umformulieren"}
LABELS = {"tatsache": "Tatsache", "quellenaussage": "Quellenaussage", "hypothese": "Hypothese",
          "meinung": "Meinung", "einordnung": "Einordnung", "ueberleitung": "Überleitung"}


_state = state_name

# The job that makes the text version of a stored original, as the page of the document names it
# (``templates/source.html.j2``, ``sources.catch_up``). Every message that sends a person there uses this name.
TEXT_JOB = texts.TEXT_JOB      # „Textfassung und Suchindex nachholen“

# A quote on an older HTML text version (``status()["quote_today"]``), as the page of a claim says it. Two states
# are told apart there (K3a, #198 4.9): today's text version of the original is stored and does not hold the
# quote (``recheck``), or it is not stored, so nothing can be checked until the job „Text gewinnen“ has made it
# (``text_missing``; the page gains no text itself). Every other failure of today's check is worded as before.
# The explanation the page adds in parentheses (``detail``) is worded by ``german`` (``_FORMS``).
TODAY_PAGE = {"recheck": "Neu zu belegen." + TODAY["recheck"].removeprefix("Neu zu belegen:"),
              "text_missing": "Derzeit nicht prüfbar – aktuelle Textfassung fehlt.",
              "unavailable": TODAY["unavailable"]}


def today_text(today: dict) -> str:
    """What the page of a claim says about today's check of one older quote."""
    return TODAY_PAGE["text_missing" if today.get("text_missing") else today["state"]]


# What a repetition does after a busy database (``data.sqlite_busy``, #198 4.11), said for the requests whose
# repetition is not what the sentence of the state says by itself; keyed by the handler and the state. Checked
# against what a repetition does: an upload stores the bytes again as a further retrieval (``OriginalStore.put``
# makes one per call), an original is a member of a case in one role only once (``CaseStore._insert_member``),
# and a deletion repeated finishes what an earlier one left (``KnowledgeStore._delete_object`` first runs
# ``finish_deletions``) and then reports the object as deleted already.
BUSY_HINTS = {
    ("upload", sqlite_busy.SAVED):
        "Die Datei ist gespeichert. Bitte nicht erneut hochladen (das legte einen weiteren Abruf derselben Datei an), "
        "sondern auf ihrer Seite unter „Quellen“ nachholen, was fehlt: Zuordnung zum Fall, Textfassung und "
        "Suchindex.",
    ("add_to_case", sqlite_busy.SAVED):
        "Die Zuordnung zum Fall ist gespeichert; eine Wiederholung legt keine zweite an.",
    ("add_to_case", sqlite_busy.UNKNOWN):
        "Eine Wiederholung legt keine zweite Zuordnung an: ein Dokument steht in einem Fall in derselben Rolle nur "
        "einmal.",
    ("block_item", sqlite_busy.UNKNOWN):
        "Eine Löschung lässt sich gefahrlos erneut auslösen: sie setzt fort, was fehlt; meldet sie, es sei schon "
        "gelöscht, ist die Löschung abgeschlossen.",
}


def busy_text(handler: str, state: str) -> str:
    """What the Redaktion says about a busy database: the fixed sentence of the state, and for a request whose
    repetition differs from what that sentence says, what a repetition does (``BUSY_HINTS``)."""
    hint = BUSY_HINTS.get((handler, state))
    return sqlite_busy.MESSAGES[state] + (f". {hint}" if hint else "")


def problem_text(problem: dict) -> str:
    """One obstacle before approval, in German."""
    code = problem.get("code")
    if code == "not_reviewed":
        return "noch nicht geprüft"
    if code == "review_lapsed":
        return "Prüfung verfallen: Text, Kontext oder Belege haben sich geändert"
    if code == "no_label":
        return "keine Kennzeichnung ({: .tatsache} … am Ende)"
    if code == "claim_unusable":
        basis = ""
        if problem.get("basis") == "ended":
            basis = "; eine Grundlage wurde beendet, und noch hat keine Person entschieden, dass die Aussage ohne sie gilt"
        if problem.get("basis") == "affected":
            basis = "; ihre Grundlage, die Teilung " + ", ".join(problem.get("shares") or []) + \
                ", ist hier nicht mehr verwendbar"
        missing = f": {german(problem['text_missing'])}" if problem.get("text_missing") else ""
        successors = problem.get("superseded_by") or []
        replaced = f", ersetzt durch {', '.join(f'A{c}' for c in successors)}" if successors else ""
        return (f"A{problem['claim']} nicht verwendbar (Stützung {_state(problem['support'])}, Zitat "
                f"{_state(problem['quote'])}, Verlaufsbefund {_state(problem['finding'])}{replaced}{basis}){missing}")
    if code == "change_requested":
        finding = problem.get("finding")
        return "Änderung verlangt" + (f": {FINDINGS.get(finding, finding)}" if finding else "")
    if code == "share_unusable":
        why = {"revoked": "widerrufen", "changed": "im Quellbereich geändert, erneut zu teilen",
               "unavailable": "derzeit nicht verwendbar"}.get(problem.get("state"), "derzeit nicht verwendbar")
        return f"Teilung {problem.get('share', '')} ist hier nicht mehr verwendbar ({why})"
    if code == "hidden":
        return f"gesperrt: {german(problem.get('detail') or '')}"
    if code == "protected":
        return f"Inhalt gesperrt: {german(problem.get('detail') or '')}"
    if code == "no_version":
        return "noch keine Version"
    if code == "malformed_mark":
        return german(problem.get("problem", ""))
    return german(problem.get("problem", ""))


# The German forms for a text extraction that failed (K3a, #198 4.10). The sentences are those of the reason
# codes (``knowledge.texts.FAILURES``): the message of a running call and the reason stored for the document read
# the same. The second group of a pattern is the figure of the code.
_PDF = r"^(\S+): pdftotext "                       # "<id of the retrieval>: pdftotext <reason>…"


def _failed(code: str) -> str:
    return texts.FAILURES[code].replace("{n}", "\\2")


MARK_FORMS_DE = ("Eine Aussage wird als [[A<Nummer>]] oder [[A<Nummer>|angezeigter Text]] zitiert, eine Teilung als "
                 "[[G:<Kennung>]] oder [[G:<Kennung>|angezeigter Text]]: ohne Leerzeichen in den Klammern, kein ] und "
                 "kein [[ im angezeigten Text (ein einzelnes [ bleibt), mit ]] in derselben Zeile geschlossen, nicht "
                 "in einer anderen Marke oder einem Code-Abschnitt. Zwei [ hintereinander beginnen immer eine Marke, "
                 "auch in einem Code-Abschnitt; statt dessen [ [ mit Leerzeichen schreiben (die Seite zeigt dann [ [, "
                 "nicht [[)")

# The fields beside the text of an article as the one rule of Paket 9 names them (``articles.field_obstacles``), in
# German; several are joined with „and“. A name of no known form stays as it is.
_FIELD_NAMES: list[tuple[re.Pattern, str]] = [(re.compile(p), g) for p, g in (
    (r"^the title$", "der Titel"),
    (r"^the tools entry$", "die Angabe der Hilfsmittel"),
    (r"^the purpose$", "der Zweck"),
    (r"^the title of the collection$", "der Titel der Sammlung"),
    (r"^the label of case document (\S+)$", "die Bezeichnung des Falldokuments \\1"),
    (r"^the label of the Vorschrift (\[\[.+?\]\](?: \(\d+\))?)$", "die Bezeichnung der Vorschrift \\1"),
    (r"^the label of Verlauf finding (\d+) of claim A(\d+)$", "die Bezeichnung des Verlaufsbefunds \\1 von A\\2"),
    (r"^the Fassung of Verlauf finding (\d+) of claim A(\d+)$", "die Fassung des Verlaufsbefunds \\1 von A\\2"),
    (r"^the purpose of the share$", "der Zweck der Teilung"),
    (r"^the title of the case$", "der Titel des Falls"),
    (r"^the question of the case$", "die Frage des Falls"),
    (r"^the label of member (\d+)$", "die Bezeichnung des Dokuments \\1 im Fall"),
    (r"^the note of member (\d+)$", "die Notiz zum Dokument \\1 im Fall"),
    (r"^the link of member (\d+)$", "der Link des Dokuments \\1 im Fall"),
    (r"^the query of search (\d+)$", "die Suchanfrage \\1"),
    (r"^the note of search (\d+)$", "die Notiz zur Suche \\1"),
    (r"^the recipient$", "der Empfänger"),
    (r"^the hosting$", "der Ort der Veröffentlichung"),
    (r"^the reason for the full text of (\S+)$", "die Begründung für den vollen Text von \\1"),
    (r"^the link of ([ST]\d+)$", "der Link von \\1"),
    (r"^the text of report (\d+)$", "der Text des Berichts \\1"),
    (r"^the file name of report (\d+)$", "der Dateiname des Berichts \\1"),
    (r"^the file name or record id of ([ST]\d+)$", "der Dateiname oder die Kennung von \\1"),
    (r"^the case$", "der Fall"),
    (r"^the text of picture (\S+)$", "die Beschriftung des Bildes \\1"),
    (r"^the topic$", "das Thema"),
    (r"^the title of the dossier$", "der Titel des Dossiers"),
    (r"^the description of the dossier$", "die Beschreibung des Dossiers"),
    (r"^the link of the dossier$", "der Link des Dossiers"),
    (r"^the title of the book$", "der Titel des Buches"),
    (r"^the subtitle of the book$", "der Untertitel des Buches"),
    (r"^the heading of chapter (\d+) of the book$", "die Überschrift des \\1. Textes im Buch"),
    (r"^a note of chapter (\d+) of the book \(\d+\)$", "eine Fußnote des \\1. Textes im Buch"),
    (r"^source (\d+) of the book$", "die \\1. Quelle im Verzeichnis"),
    (r"^hint (\d+) of the book$", "der \\1. Hinweis zum Buch"),
    (r"^the text$", "der Text"),
    (r"^(\d+) more fields$", "\\1 weitere Angaben"),
    (r"^it$", "der Text"),
)]


def _field_name(name: str) -> str:
    """The German name of one or several fields (``the title and the tools entry``), first letter upper case."""
    found = []
    for part in name.split(" and "):
        match = next((m for m in (pattern.match(part) for pattern, _ in _FIELD_NAMES) if m), None)
        found.append(match.expand(dict(_FIELD_NAMES)[match.re]) if match else part)
    text = " und ".join(found)
    return text[:1].upper() + text[1:]


_ONE_FIELD = (r"(?:the title of the case|"
              r"the question of the case|"
              r"the label of member \d+|"
              r"the note of member \d+|"
              r"the link of member \d+|"
              r"the query of search \d+|"
              r"the note of search \d+|"
              r"the recipient|"
              r"the hosting|"
              r"the reason for the full text of \S+|"
              r"the link of [ST]\d+|"
              r"the text of report \d+|"
              r"the text of picture \S+|"
              r"the topic|the title of the dossier|the description of the dossier|the link of the dossier|"
              r"the (?:sub)?title of the book|the heading of chapter \d+ of the book|a note of chapter \d+ of the book \(\d+\)|"
              r"source \d+ of the book|hint \d+ of the book|"
              r"the file name of report \d+|the file name or record id of [ST]\d+|"
              r"the case|"
              r"the text|"
              r"\d+ more fields|"
              r"the title of the collection|the title|the tools entry|the purpose of the share|the purpose|"
              r"the label of case document \S+|"
              r"the label of the Vorschrift \[\[.+?\]\](?: \(\d+\))?|the label of Verlauf finding \d+ of claim A\d+|"
              r"the Fassung of Verlauf finding \d+ of claim A\d+)")
_FIELD = rf"({_ONE_FIELD}(?: and {_ONE_FIELD})*)"      # one or several fields as ``field_obstacles`` names them

# (pattern, German wording); groups are inserted with \1 … and state words translated afterwards.
def _passing_on_forms() -> list[tuple[str, str]]:
    """The refusals of the check before an output to third parties (``store_check.refusal``), one German sentence
    per state and place: the public area is named as such, damage points to the backup, not to a restoring
    (#207 Paket 12, p12-befunde-C K4)."""
    forms = []
    for english, german_place in (("", ""), (" of the public area", " des öffentlichen Bereichs")):
        head = rf"^store_unavailable: database (\S+\.sqlite3){re.escape(english)}"
        forms += [
            (head + r" is damaged; nothing is put out\b.*$",
             f"Die Datenbank \\1{german_place} ist beschädigt; deshalb wird nichts weitergegeben. Repariert wird nichts; "
             "der Weg zurück ist die letzte vollständige Sicherung. Auf der Kommandozeile zeigt „knowledge verify“, "
             "was gefunden wurde."),
            (head + r": a write was interrupted\b.*nothing is put out\b.*$",
             f"Ein Schreibvorgang in der Datenbank \\1{german_place} wurde unterbrochen (ein schreibendes Programm "
             "wurde beendet); deshalb wird nichts weitergegeben. Auf der Kommandozeile stellt „knowledge verify“ "
             "(mit demselben --workspace) den zuletzt gespeicherten Stand wieder her."),
            (head + r" cannot be opened \(no permission\?\); nothing is put out\b.*$",
             f"Die Datenbank \\1{german_place} lässt sich nicht öffnen (fehlende Rechte?); deshalb wird nichts "
             "weitergegeben. Bitte Eigentümer und Rechte der Dateien des Bestands prüfen."),
            (head + r": another program still writes it\b.*nothing is put out\b.*$",
             f"Die Datenbank \\1{german_place} wird noch von einem anderen Programm geschrieben; deshalb wird nichts "
             "weitergegeben. Bitte später noch einmal versuchen."),
            (head + r" cannot be checked \((\w+)\); nothing is put out\b.*$",
             f"Die Datenbank \\1{german_place} lässt sich nicht prüfen (\\2); deshalb wird nichts weitergegeben. Auf "
             "der Kommandozeile zeigt „knowledge verify“, was gefunden wurde."),
        ]
    return forms


_DISCARDED = "Der Lauf ist als fehlgeschlagen verzeichnet; kein Vorschlag wurde gespeichert."
_FORMS: list[tuple[re.Pattern, str]] = [(re.compile(p), g) for p, g in (
    # the one rule for the fields beside the text (Paket 9, ``articles.field_obstacles``): the field, never its wording
    (rf"^{_FIELD} holds \[\[ \(also with invisible characters between\), which a page would show as the opening "
     r"of a mark; write \[ \[ with a space$",
     "{field:1} enthält [[ (auch mit unsichtbaren Zeichen dazwischen), eine Seite zeigte das als Beginn einer Marke; "
     "statt dessen [ [ mit Leerzeichen schreiben"),
    (rf"^{_FIELD} repeats the wording of hidden claim A(\d+)$",
     "{field:1} wiederholt den Wortlaut der gesperrten Aussage A\\2."),
    (rf"^{_FIELD} repeats the quote of hidden evidence (\d+)$",
     "{field:1} wiederholt das Zitat des gesperrten Belegs \\2."),
    (rf"^{_FIELD} repeats the wording of hidden claim A(\d+) of the public area$",
     "{field:1} wiederholt den Wortlaut der gesperrten Aussage A\\2 des öffentlichen Bereichs."),
    (rf"^{_FIELD} repeats the quote of hidden evidence (\d+) of the public area$",
     "{field:1} wiederholt das Zitat des gesperrten Belegs \\2 des öffentlichen Bereichs."),
    (rf"^{_FIELD} cannot be checked against wording hidden in the public area now \((\w+)\); try again later$",
     "{field:1}: derzeit nicht auf Wortlaut prüfbar, der im öffentlichen Bereich gesperrt ist (\\2); nichts wurde "
     "entschieden. Bitte später erneut versuchen; bleibt es dabei, zeigt „knowledge verify“ ohne --workspace "
     "auf der Kommandozeile den Grund."),
    (rf"^{_FIELD} cannot be checked against wording hidden in the public area: the marks of its wordings are not "
     r"complete \(.+\)$",
     "{field:1}: nicht auf Wortlaut prüfbar, der im öffentlichen Bereich gesperrt ist, weil die Marken der Wortlaute "
     "dort nicht vollständig sind; nichts wurde entschieden. „knowledge migrate“ auf der Kommandozeile, ohne "
     "--workspace, legt sie neu an."),
    (rf"^{_FIELD} cannot be checked against wording hidden in the public area: its knowledge database is not at the "
     r"current version \(.+\)$",
     "{field:1}: nicht auf Wortlaut prüfbar, der im öffentlichen Bereich gesperrt ist, weil dessen Wissensdatenbank "
     "nicht auf dem heutigen Stand ist; nichts wurde entschieden. Eine ältere bringt „knowledge migrate“ auf der "
     "Kommandozeile, ohne --workspace, auf den heutigen Stand."),
    (rf"^{_FIELD} repeats the wording of the shared claim of share (\S+)$",
     "{field:1} wiederholt den Wortlaut der geteilten Aussage (Teilung \\2); bitte in eigenen Worten."),
    (rf"^{_FIELD} cannot be checked against hidden wording now \(the marks of the wordings are not complete\); "
     r"try again later$",
     "{field:1}: derzeit nicht auf gesperrten Wortlaut prüfbar (die Marken der Wortlaute sind nicht vollständig); "
     "nichts wurde entschieden. Bitte später erneut versuchen."),
    (r"^the shares addressed to this workspace cannot be read now, so the text cannot be checked against them$",
     "Die an diesen Bereich gerichteten Teilungen sind derzeit nicht lesbar; dagegen lässt sich nichts prüfen. "
     "Bitte später erneut versuchen."),
    (rf"^cannot approve: ({_FIELD} .+)$", "Freigabe nicht möglich: {any:1}"),
    (rf"^nothing shared: ({_FIELD} .+)$", "Nichts geteilt: {any:1}"),
    (r"^nothing shared: (the shares addressed to this workspace cannot be read now, so the text cannot be checked "
     r"against them)$", "Nichts geteilt: {any:1}"),
    (rf"^({_FIELD} .+); correct it with 'case correct'$",
     "{any:1} Bitte die Bezeichnung im Fall berichtigen (Kommandozeile: case correct)."),
    (rf"^({_FIELD} .+) \(version (\d+) of (\S+)\)$", "Version \\3 von \\4: {any:1}"),
    (r"^the tools entry of version (\d+) of (\S+) was hidden while the output was made; make it again$",
     "Die Angabe der Hilfsmittel von Version \\1 von \\2 wurde gesperrt, während die Ausgabe entstand. Bitte "
     "erneut erstellen."),
    (r"^the tools entry is hidden$", "die Angabe der Hilfsmittel ist gesperrt"),
    (r"^a passage that asserts a fact needs the basis belegt or allgemein_bekannt$",
     "Eine Passage, die eine Tatsache behauptet, braucht für „in Ordnung“ die Grundlage „belegt“ oder "
     "„allgemein bekannt“. Soll sie geändert werden, „ändern“ wählen."),
    (r"^a passage that asserts no fact has the basis keine_tatsache$",
     "Eine Passage ohne Tatsachenbehauptung hat die Grundlage „keine Tatsachenbehauptung“."),
    (r"^the passage is labelled (\w+) but said to assert no fact; change the label or the decision$",
     "Die Passage ist als {label:1} gekennzeichnet, soll aber keine Tatsache behaupten: Kennzeichnung oder "
     "Entscheidung ändern."),
    (r"^belegt needs at least one cited claim \(\[\[A…\]\]\) in the passage$",
     "„belegt“ braucht mindestens eine zitierte Aussage ([[A…]]) in der Passage."),
    (r"^cited claims not usable: (.+)$", "Zitierte Aussagen nicht verwendbar: \\1."),
    (r"^a new quote may have at most (\d+) characters; this one has (\d+)$",
     "Ein neues Zitat darf höchstens \\1 Zeichen haben; dieses hat \\2. Bitte eine kürzere Stelle zitieren oder "
     "das Zitat teilen."),
    # K3a (#198, 4.9): no text version is stored and this request or job makes none; the way to the job
    (r"^no text version of original (\w{12})(?:, field (\S+),)? is stored in (.+?) \(.+\); make it first: .*"
     r"'knowledge text prepare ([0-9a-f]{64}(?: --pointer \S+)?)'$",
     "Vom Dokument (Original \\1) ist in \\3 noch keine Textfassung gespeichert, und hier wird keine erzeugt. "
     "Sie entsteht im Auftrag „Text gewinnen“: auf der Seite des Dokuments (unter „Quellen“) „" + TEXT_JOB + "“ "
     "wählen; auf der Kommandozeile: knowledge text prepare \\4. Danach erneut versuchen."),
    (r"^today's check is not possible \(TextMissing: (.+)\)$", "{any:1}"),
    # The explanation of today's check of an older quote on the page of a claim (``_recheck``): the quote is not in
    # today's text, or the check could not run. The reason is worded from the message of the error where it has a
    # known form; an error nobody foresaw keeps its type and its own words.
    (r"^the quote is not in today's text of the original, only in its earlier text version$",
     "Das Zitat steht nicht im heutigen Text des Originals, nur in seiner früheren Textfassung."),
    (r"^today's check is not possible \((?:KnowledgeError|OriginalError|StoreError): (.+)\)$", "Grund: {any:1}"),
    (r"^today's check is not possible \((\w+): \)$", "Grund: Fehler vom Typ \\1"),
    (r"^today's check is not possible \((\w+): (.+)\)$", "Grund: Fehler vom Typ \\1: {any:2}"),
    (r"^the text of text version (\d+) is missing$",
     "Die Textdatei der Textfassung \\1 fehlt oder ist keine reguläre Datei."),
    (r"^the text of text version (\d+) does not match its SHA-256$",
     "Die Textdatei der Textfassung \\1 stimmt nicht mit ihrem SHA-256 überein."),
    (r"^text version (\d+) of this original is blocked$", "Die Textfassung \\1 dieses Originals ist gesperrt."),
    (r"^the text of this original is blocked here$", "Der Text dieses Originals ist hier gesperrt."),
    (r"^missing_original: stored bytes are missing$", "Die gespeicherten Bytes des Originals fehlen."),
    (r"^integrity_failed: stored bytes do not match the recorded SHA-256$",
     "Die gespeicherten Bytes des Originals stimmen nicht mit dem aufgezeichneten SHA-256 überein."),
    # the data that says what is blocked cannot be read (``data.blocks``, fail closed): its own sentence, not the one
    # of the originals' store (#207 Paket 12)
    (r"^store_unavailable: (the text cannot be checked against wording hidden in the public area.+)$", "{any:1}"),
    (r"^store_unavailable: the blocks (?:of .+? )?cannot be read\b.*$",
     "Die Sperrdaten (was hier gesperrt ist) sind derzeit nicht lesbar; deshalb wird nichts davon gezeigt oder "
     "weitergegeben. Auf der Kommandozeile zeigt „knowledge verify“, welche Datenbank betroffen ist."),
    # the marks of the wordings, and the check before an output to third parties (#207 Paket 12, owner decisions 7
    # and 8 of 19.12.2026): sentences of their own, not the one of the originals' store
    (r"^store_unavailable: the marks of the wordings (?:of .+? )?are not complete\b.*$",
     "Die Marken des Wortlauts sind nicht vollständig; ohne sie lässt sich verborgener Wortlaut nicht sicher finden, "
     "deshalb wird nichts freigegeben oder weitergegeben. Auf der Kommandozeile legt „knowledge migrate“ sie neu an."),
    # a marks table that cannot be read: „knowledge migrate“ cannot help there (it asks the marks first), the way is
    # to look at the database (p12-befunde-C K4)
    (r"^store_unavailable: the marks of the wordings (?:of .+? )?cannot be read\b.*$",
     "Die Marken des Wortlauts sind nicht lesbar; ohne sie lässt sich verborgener Wortlaut nicht sicher finden, "
     "deshalb wird nichts freigegeben oder weitergegeben. Auf der Kommandozeile zeigt „knowledge verify“, was der "
     "Datenbank fehlt; repariert wird nichts, der Weg zurück ist die letzte vollständige Sicherung."),
    *_passing_on_forms(),
    (r"^store_unavailable: database (\S+\.sqlite3)(?: of the (?:public area|workspace \w+))?[ :].*nothing is put out.*$",
     "Die Datenbank \\1 ist nicht in Ordnung oder wird gerade geschrieben; deshalb wird nichts weitergegeben. Auf der "
     "Kommandozeile zeigt „knowledge verify“, was gefunden wurde."),
    (r"^store_unavailable(?:: .*)?$", "Der Speicher der Originale ist derzeit nicht lesbar."),
    (r"^restricted: (source restrictions do not permit .+)$", "{any:1}"),
    # a claim that is not usable because today's text version of an older HTML quote is not stored
    (r"^cannot approve: (\d+) problems, e\.g\. passage (\S+): (claim A\d+ not usable \(.+\): no text version of "
     r"original .+)$", "Freigabe nicht möglich: \\1 Hindernisse, z. B. Passage \\2: {any:3}"),
    (r"^claim A(\d+) not usable \(support (\w+), quote (\w+), finding (\w+)(?:, [^)]*)?\): "
     r"(no text version of original .+)$",
     "A\\1 nicht verwendbar (Stützung {state:2}, Zitat {state:3}, Verlaufsbefund {state:4}): {any:5}"),
    (r"^cannot approve: claim A(\d+) is not usable now: (no text version of original .+)$",
     "Keine Freigabe: Aussage A\\1 ist jetzt nicht verwendbar: {any:2}"),
    (r"^claim A(\d+) is not usable now: (no text version of original .+)$",
     "Aussage A\\1 ist jetzt nicht verwendbar: {any:2}"),
    # K3a (#198, 4.10): why no text was gained from a PDF (``documents/source_text.py``), and what to do. The
    # reason is named, never what the child process wrote to standard error.
    (r"^no text for (\w{12}): (.+)$", "Original \\1: {any:2}"),
    (_PDF + r"could not open the file as a PDF \(return code 1\).*$", _failed("pdf_not_opened")),
    (_PDF + r"could not open the PDF without its password \(return code 1\).*$", _failed("pdf_password")),
    (_PDF + r"was not allowed to take text from the PDF \(return code 3\).*$", _failed("pdf_text_not_permitted")),
    (_PDF + r"failed \(return code (\d+)\).*$", _failed("pdftotext_failed")),
    (_PDF + r"ran longer than the time limit of (\S+) s; nothing of its text is used$", _failed("time_limit")),
    (_PDF + r"wrote more text than the limit of (\d+) MiB; nothing of its text is used$", _failed("text_limit")),
    (_PDF + r"used more CPU time than the CPU limit of (\d+) s; nothing of its text is used$", _failed("cpu_limit")),
    (_PDF + r"held more memory than the memory budget of (\d+) MiB; nothing of its text is used$",
     _failed("memory_budget")),
    (_PDF + r"is running, but the memory it holds could not be read, so it was no longer watched; nothing of its "
     r"text is used$", _failed("watch_lost")),
    (_PDF + r"was ended by signal (\d+); nothing of its text is used$", _failed("signal")),
    (_PDF + r"ended, but its output did not \(a process it started holds it\); nothing of its text is used$",
     _failed("output_held")),
    (_PDF + r"was not started: the limits of the child process could not be set; nothing of its text is used$",
     _failed("limits_not_set")),
    (_PDF + r"was not started: the child process could not be isolated on this system; nothing of its text is used$",
     _failed("isolation_unavailable")),
    (r"^(\S+): the memory a process holds cannot be read on this system, so pdftotext would run unwatched; it was "
     r"not started$", _failed("memory_unreadable")),
    (r"^pdftotext \(Poppler\) is not installed$", _failed("pdftotext_missing")),
    (r"^(\S+): no extractable text layer found in the PDF \(pdftotext gave no character of text\)$",
     _failed("no_text_layer")),
    (r"^\[\[(.+?)\]\]: document (\w+) cannot be read now: (no text version of original .+)$",
     "[[\\1]]: Dokument \\2: {any:3}"),
    (r"^\[\[(.+?)\]\]: the Verlauf of case (\S+) cannot be computed: (no text version of original .+)$",
     "[[\\1]]: Der Verlauf des Falls \\2 lässt sich nicht berechnen: {any:3}"),
    (r"^label the passage first .*$", "Zuerst die Passage kennzeichnen ({: .tatsache} … am Ende)."),
    (r"^say what must change \(note\)$", "Bei „ändern“ bitte in der Notiz sagen, was sich ändern soll."),
    (r"^passage (\d+) is hidden \((.+)\); write a new version without it$",
     "Passage \\1 ist gesperrt ({any:2}); eine neue Version ohne sie schreiben."),
    (r"^article (\S+) has no passage (\d+)$", "Artikel \\1 hat keine Passage \\2."),
    (r"^article (\S+) has no version (\d+)$", "Artikel \\1 hat keine Version \\2."),
    (r"^article (\S+) has no version$", "Artikel \\1 hat noch keine Version."),
    (r"^no article (\S+) in .+$", "Es gibt keinen Artikel \\1 in diesem Bereich."),
    (r"^an article (\S+) already exists$", "Einen Artikel \\1 gibt es schon."),
    (r"^claim (\d+) is already deleted$", "Aussage A\\1 ist schon gelöscht."),
    (r"^evidence (\d+) is already deleted$", "Beleg \\1 ist schon gelöscht."),
    (r"^text_version (\d+) is already deleted$", "Textfassung \\1 ist schon gelöscht."),
    (r"^history_ref (\d+) is already deleted$", "Verlaufsreferenz \\1 ist schon gelöscht."),
    (r"^entry (\d+) is already deleted$", "Eintrag \\1 ist schon gelöscht."),
    (r"^an article needs a title$", "Ein Artikel braucht einen Titel."),
    (r"^the title repeats hidden wording; choose another title$",
     "Der Titel wiederholt gesperrten Wortlaut. Bitte einen anderen Titel wählen."),
    (r"^an article version needs text$", "Eine Version braucht Text."),
    (r"^the article's title is hidden or repeats hidden wording with the text; begin the text with a new title "
     r"line '# …'$", "Der Titel des Artikels ist gesperrt oder ergibt mit dem Text gesperrten Wortlaut. Bitte den "
                     "Text mit einer neuen Titelzeile „# …“ beginnen."),
    (r"^article name: .*$", "Kurzname: Kleinbuchstaben, Ziffern und Bindestriche, höchstens 64 Zeichen."),
    (r"^the change was made on version (\S+), the article is now at version (\S+); look at the current version "
     r"first$", "Die Seite zeigt Version \\1, aktuell ist Version \\2; nichts wurde gespeichert. Text sichern, "
                "Seite neu laden und Änderungen übertragen."),
    (r"^the file is a working copy of version (\d+), the article is now at version (\S+); nothing was imported\. "
     r"Look at the newer version first; to import the file anyway, remove its line 'Version:'$",
     "Die Datei ist die Arbeitsfassung von Version \\1, aktuell ist Version \\2; nichts wurde importiert. Erst die "
     "neuere Version ansehen und Änderungen übertragen; wer die Datei trotzdem als neue Version will, entfernt im "
     "Kopf der Datei die Zeile „Version:“."),
    (r"^the status of version (\d+) changed meanwhile; look at it again$",
     "Der Status von Version \\1 hat sich inzwischen geändert; nichts wurde gespeichert. Seite neu laden."),
    (r"^kind of a claim must be one of .*$", "Bitte die Art der Aussage wählen."),
    (r"^say how the claim renders its source .*$",
     "Bitte angeben, wie die Aussage die Quelle wiedergibt (sinngemäß, Zusammenfassung, Interpretation oder "
     "quellenübergreifend); wörtliche Aussagen entstehen aus einem Zitat."),
    (r"^the facts block at the top is not closed with ---$", "Der Kopfblock oben ist nicht mit --- geschlossen."),
    (r"^(.+): not UTF-8 text$", "\\1 ist kein UTF-8-Text."),
    (r"^this version is already withdrawn$", "Diese Version ist schon zurückgezogen."),
    (r"^a withdrawal needs a note$", "Ein Rückzug braucht eine Begründung."),
    (r"^a version that is (\w+) cannot become (\w+); first (\w+)$",
     "Eine Version im Status „{status:1}“ kann nicht „{status:2}“ werden; zuerst „{status:3}“."),
    (r"^a version that is (\w+) cannot become (\w+); only a new version starts again as draft$",
     "Eine Version im Status „{status:1}“ kann nicht „{status:2}“ werden; weiter geht es nur mit einer neuen "
     "Version (Text oder Hilfsmittel ändern und speichern), sie beginnt als Entwurf."),
    (r"^a version that is (\w+) cannot become (\w+)$",
     "Eine Version im Status „{status:1}“ kann nicht „{status:2}“ werden."),
    (r"^an approval states its purpose.*$", "Eine Freigabe nennt ihren Zweck, z. B. „Weitergabe an …“."),
    (r"^this version is already approved for '(.+)'$", "Diese Version ist für „\\1“ schon freigegeben."),
    (r"^cannot approve: (\d+) problems, e\.g\. passage (\S+): (.+)$",
     "Freigabe nicht möglich: \\1 Hindernisse, z. B. Passage \\2: {problem:3}."),
    (r"^only an approval states a purpose or a case$", "Nur eine Freigabe nennt einen Zweck oder einen Fall."),
    (r"^status must be one of .*$", "Bitte den neuen Status wählen."),
    (r"^no comment (\d+)$", "Es gibt keinen Kommentar \\1."),
    (r"^comment (\d+) is already resolved$", "Kommentar \\1 ist schon erledigt."),
    (r"^the operator did not allow passing sources on \(REFERENCE\) for this run$",
     "Weitergabe von Quellen ist für diesen Lauf nicht erlaubt."),
    (r"^version (\d+) of (\S+) is not approved for '(.+)'$", "Fassung \\1 von „\\2“ ist nicht mehr für „\\3“ freigegeben."),
    (r"^version (\d+) is not approved for '(.+)'.*$", "Version \\1 ist nicht für „\\2“ freigegeben."),
    (r"^the approval of version (\d+) for '(.+)' no longer holds$",
     "Die Freigabe von Version \\1 für „\\2“ gilt nicht mehr."),
    (r"^the approval for this purpose no longer holds$", "Die Freigabe für diesen Zweck gilt nicht mehr."),
    (r"^the approval names another text than the stored version$",
     "Die Freigabe nennt einen anderen Text als die gespeicherte Version."),
    (r"^claim A(\d+) is no longer usable$", "A\\1 ist nicht mehr verwendbar."),
    (r"^claim A(\d+): evidence state (\d+) at export, now (\d+)$",
     "A\\1: Belegstand \\2 beim Export, jetzt \\3."),
    # a superseded claim: the obstacle names its successor (#207, Paket 6, r3-alltag-2)
    (r"^claim A(\d+) not usable \(support (\w+), quote (\w+), finding (\w+), superseded by (A\d+(?:, A\d+)*)\)$",
     "A\\1 nicht verwendbar (Stützung {state:2}, Zitat {state:3}, Verlaufsbefund {state:4}, ersetzt durch \\5)."),
    (r"^claim A(\d+) is not usable \(support (\w+), quote (\w+), finding (\w+)\)$",
     "A\\1 nicht verwendbar (Stützung {state:2}, Zitat {state:3}, Verlaufsbefund {state:4})."),
    (r"^claim A(\d+) not usable \(support (\w+), quote (\w+), finding (\w+)\)$",
     "A\\1 nicht verwendbar (Stützung {state:2}, Zitat {state:3}, Verlaufsbefund {state:4})."),
    (r"^claim A(\d+): evidence (\d+) (\w+) .*$", "A\\1: Beleg \\2 {state:3}."),
    (r"^the source marks were not bound to a case at approval; approve again$",
     "Die Quellenmarken waren bei der Freigabe an keinen Fall gebunden; erneut freigeben."),
    (r"^the approval is bound to case (\S+), not (\S+)$", "Die Freigabe gilt für Fall \\1, nicht für \\2."),
    (r"^changed: the protection of the searched originals changed while searching; search again$",
     "Während der Suche haben sich Sperren oder Quellregeln geändert; bitte erneut suchen."),
    (r"^.* this relationship already exists$", "Diese Zuordnung oder dieser Widerspruch besteht bereits."),
    (r"^a release needs a purpose .*$", "Eine Recherchefreigabe braucht einen Zweck (eine Zeile, höchstens 500 Zeichen)."),
    (r"^valid until: .*$", "Gültig bis: ein Datum angeben."),
    (r"^valid until must lie in the future$", "Gültig bis muss in der Zukunft liegen."),
    (r"^a release includes at least two workspaces$", "Eine Recherchefreigabe nennt mindestens zwei Arbeitsbereiche."),
    (r"^workspace (\S+) has no protection level; nothing leaves it$",
     "Der Arbeitsbereich \\1 hat keine Schutzstufe; aus ihm geht nichts hinaus."),
    (r"^workspace .*: no such workspace.*$", "Diesen Arbeitsbereich gibt es nicht."),
    (r"^revoking a release needs who revokes it and a reason .*$", "Ein Widerruf braucht einen Grund (eine Zeile)."),
    (r"^this release is already revoked$", "Diese Recherchefreigabe ist bereits widerrufen."),
    (r"^no such release$", "Diese Recherchefreigabe gibt es nicht."),
    (r"^a search in claims needs words or a topic$", "Für die Suche in Aussagen Suchwörter eingeben oder ein Thema wählen."),
    (r"^passage (\d+) cites share (\S+), which may not be used here now; only a valid share is cited$",
     "Passage \\1 nennt die Teilung \\2, die hier jetzt nicht verwendbar ist. Zitiert wird nur eine gültige Teilung."),
    # K3a, N-1 (#201): a mark the pages would read otherwise than the checks (``articles.malformed_marks``)
    (r"^passage (\d+): (.+?); a claim is cited as .*$", "Passage \\1: {any:2}. " + MARK_FORMS_DE + "."),
    (r"^malformed mark: (.+?) \(a claim is cited as .*\)$", "fehlerhafte Marke: {any:1}. " + MARK_FORMS_DE),
    (r"^a mark is not closed with \]\] on its line$", "Eine Marke ist nicht mit ]] in derselben Zeile geschlossen"),
    (r"^a mark is not closed before a link$", "Eine Marke ist vor einem Link nicht geschlossen"),
    (r"^a mark inside a mark or with three brackets$", "Eine Marke steht in einer anderen Marke oder hat drei Klammern"),
    (r"^the claim mark of A(\d+) is not in its exact form$", "Die Aussagenmarke von A\\1 hat nicht die genaue Form"),
    (r"^a share mark is not in its exact form$", "Eine Teilungsmarke hat nicht die genaue Form"),
    (r"^\[\[ inside a code span$", "In einem Code-Abschnitt steht [["),
    # Paket 9: what a passage may not show as it stands (``articles.malformed_marks``), never its wording
    (r"^\[\[ with invisible characters between the brackets \(a page shows \[\[ without a mark\)$",
     "Zwischen zwei [ stehen nur unsichtbare Zeichen; die Seite zeigte [[ ohne Marke"),
    (r"^\[\[ in the label of a link \(a page shows \[\[ without a mark\)$",
     "Die Beschriftung eines Links enthält [[; die Seite zeigte [[ ohne Marke"),
    (r"^(\[\[.+?\]\]): the passage holds quotation marks, and the shown text of this mark is not part of its "
     r"verified quote$",
     "\\1: Die Passage enthält Anführungszeichen, und der angezeigte Text dieser Marke ist nicht Teil ihres "
     "geprüften Zitats"),
    (r"^(\[\[.+?\]\]): the passage is a block quote, and the shown text of this mark is not part of its verified "
     r"quote$",
     "\\1: Die Passage ist ein Blockzitat, und der angezeigte Text dieser Marke ist nicht Teil ihres geprüften "
     "Zitats"),
    (r"^the page would show (\d+) part\(s\) with a malformed mark, which the checks do not read as the page shows it$",
     "Die Seite würde \\1 Stelle(n) mit einer fehlerhaften Marke zeigen, die die Prüfungen anders lesen als die "
     "Seite; keine Ausgabe."),
    (r"^a source mark in the title \(a title is shown as plain text and carries no note: cite the source in the text\)$",
     "Im Titel steht eine Quellenmarke. Ein Titel wird als reiner Text gezeigt und trägt keinen Beleg; die Quelle "
     "bitte im Text zitieren"),
    (r"^the page would show (\d+) source mark\(s\) not checked by the preflight \(a quote or a document that was not "
     r"verified\)$",
     "Die Seite würde \\1 Quellenmarke(n) zeigen, die die Prüfung vor der Ausgabe nicht geprüft hat (ein Zitat oder "
     "ein Dokument, das nicht geprüft wurde); keine Ausgabe."),
    (r"^the page would show a source mark in the title .*$",
     "Die Seite würde im Titel eine Quellenmarke zeigen; keine Ausgabe."),
    (r"^the page would show (.+), not checked by the preflight$",
     "Die Seite würde \\1 zeigen, ohne dass die Prüfung vor der Ausgabe sie geprüft hat; keine Ausgabe."),
    (r"^passage (\d+): a share is cited as .*$",
     "Passage \\1: Eine Teilung wird als [[G:<Kennung der Teilung>]] zitiert."),
    (r"^the text repeats the wording of the shared claim of share (\S+); .*$",
     "Der Text wiederholt den Wortlaut der geteilten Aussage (Teilung \\1). Eine Passage zu einer geteilten "
     "Aussage wird in eigenen Worten geschrieben; kopiert wird nichts."),
    (r"^collection name: .*$", "Kurzname: Kleinbuchstaben, Ziffern und Bindestriche, höchstens 64 Zeichen."),
    (r"^kind of a collection must be one of .*$", "Art der Sammlung: Dossier oder Buch."),
    (r"^a collection (\S+) already exists$", "Eine Sammlung \\1 gibt es bereits."),
    (r"^no collection (\S+) in .*$", "Die Sammlung \\1 gibt es in diesem Arbeitsbereich nicht."),
    (r"^collection (\S+) has no version(?: (\d+))?$", "Die Sammlung \\1 hat diese Fassung nicht."),
    (r"^a collection names at least one article version$", "Eine Sammlung nennt mindestens eine Artikelfassung."),
    (r"^part (\d+): article (\S+) is already in this collection; .*$",
     "Teil \\1: Der Artikel \\2 steht schon in dieser Sammlung. Ein Artikel steht höchstens einmal in einer Sammlung."),
    (r"^part (\d+): article (\S+) has no version$", "Teil \\1: Der Artikel \\2 hat noch keine Fassung."),
    (r"^nothing changed: the collection already has these parts in this order$",
     "Nichts geändert: Die Sammlung hat bereits diese Teile in dieser Reihenfolge."),
    (r"^the change was made on version (\S+), the collection is now at version (\d+); look at it again$",
     "Die Seite zeigt Fassung \\1, die Sammlung steht bei Fassung \\2. Bitte neu laden."),
    (r"^the collection changed meanwhile; look at it again$",
     "Die Sammlung hat sich inzwischen geändert. Bitte neu laden."),
    (r"^(the title of a collection|the purpose of an approval|the purpose of an export|the note of a withdrawal) "
     r"is one line of at most (\d+) characters$", "Diese Angabe ist eine Zeile mit höchstens \\2 Zeichen und darf nicht leer sein."),
    (r"^a withdrawn version is not approved again; save a new version$",
     "Eine zurückgezogene Fassung wird nicht erneut freigegeben. Bitte eine neue Fassung speichern."),
    (r"^cannot approve: (\d+) problems, e\.g\. part (\d+) \((\S+)\): (.*)$",
     "Keine Freigabe: \\1 Hindernisse, zum Beispiel Teil \\2 (\\3): {any:4}"),
    (r"^cannot approve: part (\d+) \((\S+), version (\d+)\): (.*)$",
     "Keine Freigabe: Teil \\1 (\\2, Fassung \\3): {any:4}"),
    (r"^the article version is (\w+), not approved$", "Die Artikelfassung ist nicht freigegeben."),
    (r"^the article version is not approved for '(.*)' \(approved for: (.*)\)$",
     "Die Artikelfassung ist nicht für „\\1“ freigegeben (freigegeben für: \\2)."),
    (r"^the article version is not approved for '(.*)' now$", "Die Artikelfassung ist jetzt nicht für „\\1“ freigegeben."),
    (r"^the article version is not there any more.*$", "Die Artikelfassung gibt es nicht mehr."),
    (r"^the article version is no longer the text that was (taken into the collection|exported)$",
     "Die Artikelfassung ist nicht mehr der Text, der in die Sammlung aufgenommen wurde."),
    (r"^the approval of the article version is for another text$",
     "Die Freigabe der Artikelfassung gilt für einen anderen Text."),
    (r"^the collection version is not approved for '(.*)'$", "Die Sammlung ist in dieser Fassung nicht für „\\1“ freigegeben."),
    (r"^(?:part (\d+) \((\S+)\): )?the protection level changed while the export was made .*$",
     "Die Schutzstufe hat sich während des Exports geändert. Es wurde nichts exportiert; bitte erneut exportieren."),
    (r"^nothing of this version may leave now .*$",
     "Von dieser Fassung darf jetzt nichts hinaus (keine Schutzstufe, oder eine zugrunde liegende Teilung ist "
     "nicht verwendbar)."),
    (r"^the protection level is stricter now \((\w+)\) than at export \((\w+)\)$",
     "Die Schutzstufe ist jetzt strenger (\\1) als beim Export (\\2)."),
    (r"^share (\S+): a stricter protection level than at export .*$",
     "Für die Teilung \\1 gilt jetzt eine strengere Schutzstufe als beim Export."),
    (r"^the approval of the collection for this purpose no longer holds$",
     "Die Freigabe der Sammlung für diesen Zweck gilt nicht mehr."),
    (r"^the status of the collection changed meanwhile; look at it again$",
     "Der Status der Sammlung hat sich inzwischen geändert. Bitte neu laden."),
    (r"^a basis names a share by its uid$", "Eine Grundlage nennt eine Teilung mit ihrer Kennung."),
    (r"^share (\S+) may not be used here now; only a valid share is a basis$",
     "Die Teilung \\1 ist hier jetzt nicht verwendbar. Grundlage wird nur eine gültige Teilung."),
    (r"^claim (\d+) already has share (\S+) as a basis$", "Aussage \\1 nennt die Teilung \\2 bereits als Grundlage."),
    (r"^claim (\d+) repeats the wording of the shared claim of share (\S+); .*$",
     "Aussage \\1 wiederholt den Wortlaut der geteilten Aussage (Teilung \\2). Eine eigene Einordnung auf "
     "Grundlage einer Teilung wird in eigenen Worten geschrieben; nichts wird übernommen."),
    (r"^claim (\d+) has no ended basis a decision is open for$",
     "Für Aussage \\1 ist keine Entscheidung über eine beendete Grundlage offen."),
    (r"^claim (\d+) does not stand on its own: .*$",
     "Aussage \\1 steht nicht für sich: Sie braucht eigene, geprüfte Belege und die Bestätigung einer Person "
     "für ihren jetzigen Belegstand."),
    (r"^claim (\d+) repeats the wording of the shared claim of share (\S+); it does not stand without it$",
     "Aussage \\1 wiederholt den Wortlaut der geteilten Aussage (Teilung \\2); sie gilt nicht ohne sie."),
    (r"^the corrected claim repeats the wording of the shared claim of share (\S+), .*$",
     "Die korrigierte Fassung wiederholt den Wortlaut der geteilten Aussage (Teilung \\1), auf der die "
     "korrigierte Aussage beruht oder beruhte. Sie wird in eigenen Worten geschrieben; nichts wird übernommen."),
    (r"^the protection level that goes with claim (\d+) through its basis became stricter meanwhile; .*$",
     "Die Schutzstufe, die über die Grundlage mit Aussage \\1 mitgeht, ist inzwischen strenger geworden. "
     "Bitte erneut teilen."),
    (r"^the reason for the decision .*$", "Die Entscheidung braucht eine Begründung (eine Zeile, höchstens 500 Zeichen)."),
    (r"^cannot approve: claim A(\d+) is not usable now.*$",
     "Keine Freigabe: Aussage A\\1 ist jetzt nicht verwendbar."),
    (r"^cannot approve: what the review of passage (\d+) rests on changed meanwhile.*$",
     "Keine Freigabe: Die Voraussetzungen der Prüfung von Passage \\1 haben sich inzwischen geändert "
     "(Belege, eine Teilung oder die Grundlage einer zitierten Aussage). Bitte erneut ansehen."),
    (r"^no basis (\d+) in .*$", "Diese Grundlage gibt es in diesem Arbeitsbereich nicht."),
    (r"^basis (\d+) is already ended$", "Diese Grundlage ist bereits beendet."),
    (r"^the reason for ending a basis .*$",
     "Das Beenden einer Grundlage braucht einen Grund (eine Zeile, höchstens 500 Zeichen)."),
    (r"^cited shares may not be used here now: (.*)$", "Zitierte Teilungen sind hier jetzt nicht verwendbar: \\1"),
    (r"^cannot approve: share (\S+) may not be used here now$",
     "Keine Freigabe: Die Teilung \\1 ist hier jetzt nicht verwendbar."),
    # the general form last, after every more specific one above
    (r"^cannot approve: (.+)$", "Freigabe nicht möglich: {any:1}"),
    (r"^share (\S+) may not be used here now(?: \((\w+)\))?$", "Die Teilung \\1 ist hier jetzt nicht verwendbar."),
    (r"^share (\S+) may no longer be used here \((\w+)\)$", "Die Teilung \\1 ist hier nicht mehr verwendbar."),
    (r"^share (\S+): another evidence state than at export$",
     "Die Teilung \\1 hat einen anderen Belegstand als beim Export."),
    (r"^external model processing is excluded for this version: .*$",
     "Externe KI ist für diese Fassung ausgeschlossen: Ihre Schutzstufe oder die einer geteilten Aussage, auf die "
     "sie sich stützt, lässt sie nicht zu."),
    (r"^belegt needs at least one cited claim .*$",
     "„belegt“ braucht mindestens eine zitierte Aussage ([[A…]]) oder geteilte Aussage ([[G:…]]) in der Passage."),
    (r"^claim (\d+) is not usable now; only a usable claim is shared$",
     "A\\1 ist jetzt nicht verwendbar; geteilt wird nur eine verwendbare Aussage."),
    (r"^target workspace: .*$", "Diesen Zielbereich gibt es nicht."),
    (r"^a claim is shared with another workspace, not with its own$",
     "Geteilt wird mit einem anderen Arbeitsbereich, nicht mit dem eigenen."),
    (r"^both workspaces need a protection level; nothing leaves a workspace without one$",
     "Beide Arbeitsbereiche brauchen eine Schutzstufe; ohne sie geht nichts aus einem Bereich hinaus."),
    (r"^workspace (\S+) is less strict .*$",
     "Der Zielbereich \\1 ist weniger streng als dieser Bereich. Zum Teilen ausdrücklich ankreuzen, dass die "
     "strengere Schutzstufe mit der Aussage mitgeht."),
    (r"^claim (\d+) is already shared with (\S+) in this evidence state$",
     "A\\1 ist in diesem Belegstand bereits mit \\2 geteilt."),
    (r"^the purpose of a share .*$", "Eine Teilung braucht einen Zweck (eine Zeile, höchstens 500 Zeichen)."),
    (r"^the reason of a revocation .*$", "Ein Widerruf braucht einen Grund (eine Zeile, höchstens 500 Zeichen)."),
    (r"^share (\d+) is already revoked$", "Diese Teilung ist bereits widerrufen."),
    (r"^no share .*$", "Diese Teilung gibt es in diesem Arbeitsbereich nicht."),
    (r"^the public area is read by every workspace; nothing of it is shared$",
     "Der öffentliche Bereich wird von jedem Arbeitsbereich gelesen; aus ihm wird nichts geteilt."),
    (r"^case deleted$", "Fall gelöscht"),
    (r"^entry (\S+) is blocked; .*$", "Eintrag \\1 ist gesperrt; seine Beziehungen lassen sich nicht ändern."),
    (r"^a topic takes .*; not .*$", "Einem Thema werden Dokumente (part_of), Aussagen und Fälle (concerns) zugeordnet, "
                                    "nichts anderes."),
    (r"^a topic is what things are assigned to, not what is assigned$",
     "Einem Thema wird etwas zugeordnet; ein Thema selbst wird nicht zugeordnet."),
    (r"^that an original belongs to a case is recorded in the case \(case add\), not as a relationship$",
     "Dass ein Dokument zu einem Fall gehört, steht im Fall (Fallmitglied), nicht in einer Beziehung."),
    (r"^a claim does not contradict itself$", "Eine Aussage widerspricht nicht sich selbst."),
    (r"^entry (\S+) is not a topic; only a topic takes assignments$",
     "Eintrag \\1 ist kein Thema; nur einem Thema wird etwas zugeordnet."),
    (r"^the short name of a topic has lower-case letters, digits and hyphens only .*$",
     "Der Kurzname eines Themas besteht nur aus Kleinbuchstaben, Ziffern und Bindestrichen (höchstens 63 Zeichen, "
     "nicht mit Bindestrich beginnend)."),
    (r"^this original may not be read here now; nothing is related to it$",
     "Dieses Original darf hier jetzt nicht gelesen werden; ihm wird nichts zugeordnet."),
    (r"^removing a member needs a reason$", "Ein Dokument wird nur mit Begründung aus einem Fall entfernt."),
    (r"^file missing: (.+)$", "Datei fehlt: \\1"),
    (r"^file changed: (.+)$", "Datei geändert: \\1"),
    (r"^file not in the manifest: (.+)$", "Datei nicht im Manifest: \\1"),
    (r"^(.+): the protection level is not set or unknown, so no (?:released export|output to third parties) is "
     r"allowed; .*$",
     "Vorprüfung abgebrochen: Für \\1 ist keine gültige Schutzstufe festgelegt (fehlt, unbekannt oder nicht "
     "lesbar). Ohne sie verlässt nichts den Bereich, also kein freigegebener Export. Die Stufe auf der Übersicht "
     "festlegen."),
    # the protection decision at the last moment (K1, ADR-079)
    (r"^(.+): the protection level is not set or unknown, so no internal working output is allowed; .*$",
     "Für \\1 ist keine gültige Schutzstufe festgelegt (fehlt, unbekannt oder nicht lesbar). Ohne sie verlässt "
     "nichts den Bereich, auch keine Vorschau und keine Arbeitsfassung. Die Stufe auf der Übersicht festlegen."),
    (r"^no preview: (.+)$", "Keine Vorschau: {any:1}"),
    (r"^no working copy: (.+)$", "Keine Arbeitsfassung: {any:1}"),
    (r"^an original it rests on is blocked here$", "Ein Original, auf dem es beruht, ist hier gesperrt."),
    (r"^original (\w{12}) comes from an internet address with a machine-readable reservation against AI or text and data "
     r"mining \(ADR-084\)$",
     "Original \\1 stammt von einer Internetadresse mit einem maschinenlesbaren Vorbehalt gegen KI oder Text- und "
     "Data-Mining. Eine externe KI bekommt es nicht."),
    (r"^its internet address carries a reservation against AI or text and data mining$",
     "Die Internetadresse trägt einen Vorbehalt gegen KI oder Text- und Data-Mining."),
    (r"^original (\w{12}) may not be used for this: (.+)$", "Original \\1 darf dafür nicht verwendet werden: {any:2}"),
    (r"^original (\w{12}) cannot be read now, so nothing of it may leave$",
     "Original \\1 ist derzeit nicht lesbar; nichts davon geht hinaus."),
    (r"^passage (\d+) of (\S+) was hidden while the output was made \((.+)\); make it again$",
     "Passage \\1 von \\2 wurde gesperrt, während die Ausgabe entstand ({any:3}). Bitte erneut erstellen."),
    (r"^a text of case (\S+) \(its title or question, a label, note or link of a member, or a search\) changed while "
     r"the output was made; make it again$",
     "Ein Text des Falls \\1 (Titel oder Frage, Bezeichnung, Notiz oder Link eines Dokuments oder eine Suche) wurde "
     "geändert, während die Ausgabe entstand. Bitte erneut erstellen."),
    (r"^the title of version (\d+) of (\S+) was hidden while the output was made; make it again$",
     "Der Titel von Version \\1 von \\2 wurde gesperrt, während die Ausgabe entstand. Bitte erneut erstellen."),
    (r"^the title of version (\d+) of (\S+) is hidden; a released export shows the title$",
     "Der Titel von Version \\1 von \\2 ist gesperrt; ein freigegebener Export zeigt den Titel."),
    (r"^nothing of version (\d+) of (\S+) may leave now \(no protection level, or a share it rests on may not be "
     r"used\)$",
     "Von Version \\1 von \\2 darf jetzt nichts hinaus (keine Schutzstufe, oder eine zugrunde liegende Teilung "
     "ist nicht verwendbar)."),
    (r"^(.+) \(protection level (\w+)\) lets nothing out into a synchronized folder \((.+)\)$",
     "\\1 (Schutzstufe \\2) gibt nichts in einen synchronisierten Ordner (\\3) aus."),
    (r"^(.+) exists; an output overwrites nothing \(give a new name(?: or an empty folder)?\)$",
     "\\1 gibt es schon. Eine Ausgabe überschreibt nichts; bitte einen neuen Namen wählen."),
    (r"^(.+) excludes external model processing \(protection level keine_externe_ki\).*$",
     "\\1 schließt externe KI-Verarbeitung aus (Schutzstufe „keine externe KI“), gleich was die Quellen erlauben."),
    (r"^source restrictions do not permit external-process for purpose '.+'$",
     "Die Quellregeln dieses Originals erlauben keine Verarbeitung durch externe KI."),
    (r"^source restrictions do not permit ([\w-]+) for purpose '.+'$",
     "Die Quellregeln dieses Originals erlauben das nicht (\\1)."),
    (r"^internal file: not permitted without an explicit opt-in$",
     "interne Datei: ohne ausdrückliche Erlaubnis nicht zugelassen"),
    (r"^internal file: explicit opt-in at import$", "interne Datei: beim Aufnehmen ausdrücklich erlaubt"),
    (r"^explicit opt-in at import; the website forbids nothing known$",
     "beim Aufnehmen ausdrücklich erlaubt; von der Website ist kein Verbot bekannt"),
    (r"^a stated address alone does not permit it; not permitted without an explicit opt-in$",
     "eine angegebene Adresse allein erlaubt es nicht; ohne ausdrückliche Erlaubnis nicht zugelassen"),
    (r"^the website forbids it: (.+)$", "die Website verbietet es: \\1"),
    (r"^public website; its imprint or terms were checked, no explicit prohibition$",
     "öffentliche Website; Impressum oder Nutzungsbedingungen geprüft, kein ausdrückliches Verbot"),
    (r"^public website; no prohibition known \(its imprint or terms were not checked\)$",
     "öffentliche Website; kein Verbot bekannt (Impressum und Nutzungsbedingungen nicht geprüft)"),
    (r"^the protection level can only be made stricter \((\w+) -> (\w+) refused\)$",
     "Die Schutzstufe kann nur verschärft werden („\\1“ → „\\2“ abgelehnt)."),
    (r"^passage (\d+) cites claim A(\d+), which does not exist and may not be used in an article$",
     "Passage \\1 zitiert A\\2; diese Aussage gibt es nicht"),
    (r"^a line stands as \[gesperrt\]: replace or delete it$",
     "An einer Stelle steht noch „[gesperrt]“. Bitte diese Zeile ersetzen oder löschen, dann noch einmal speichern."),
    (r"^cites claim A(\d+), which does not exist$", "zitiert A\\1, die es nicht gibt"),
    (r"^cites claim A(\d+) \((.+)\)$", "zitiert A\\1 ({any:2})"),
    (r"^rests on withdrawn or blocked evidence \(text not released\)$",
     "beruht auf einem zurückgezogenen oder gesperrten Beleg (Text nicht freigegeben)"),
    (r"^permission of a source not checkable$", "Berechtigung einer Quelle derzeit nicht prüfbar"),
    (r"^repeats the wording of hidden claim A(\d+)$", "wiederholt den Wortlaut der gesperrten Aussage A\\1"),
    (r"^repeats the quote of hidden evidence (\d+)$", "wiederholt das Zitat des gesperrten Belegs \\1"),
    (r"^repeats the wording of hidden claim A(\d+) of the public area$",
     "wiederholt den Wortlaut der gesperrten Aussage A\\1 des öffentlichen Bereichs"),
    (r"^repeats the quote of hidden evidence (\d+) of the public area$",
     "wiederholt das Zitat des gesperrten Belegs \\1 des öffentlichen Bereichs"),
    # what a passage, a cited or shared claim or a quote mark hands on (``KnowledgeStore.hands_on_hidden``)
    (r"^passage (\d+) is hidden \((repeats .+ of the public area)\)$", "Passage \\1 {any:2} und ist gesperrt."),
    (r"^version (\d+) cannot be restored: (.+)$", "Version \\1 lässt sich nicht wiederherstellen: {any:2}"),
    (r"^the (comment|resolution note) (repeats .+ of the public area); write it without that wording .*$",
     "Die Notiz {any:2}. Bitte ohne diesen Wortlaut schreiben und stattdessen die Nummer der Aussage oder des Belegs "
     "nennen."),
    (r"^the title of a collection stands as \[gesperrt\].*$",
     "„[gesperrt]“ steht nur an der Stelle des Titels und wird nicht gespeichert. Der Titel ist gesperrt oder lässt "
     "sich gerade nicht prüfen. Bitte den Titel selbst eingeben oder später noch einmal speichern."),
    (r"^passage (\d+) (repeats .+ of the public area) and may not be used in an article$",
     "Passage \\1 {any:2}; so wird sie nicht gespeichert. Bitte in eigenen Worten schreiben oder weglassen."),
    (r"^the quote of hidden evidence (\d+) of the public area$", "des gesperrten Belegs \\1 des öffentlichen Bereichs"),
    (r"^the quote of hidden evidence (\d+)$", "des gesperrten Belegs \\1"),
    (r"^its text (cannot be checked against wording hidden in the public area.+)$", "{any:1}"),
    (r"^its quote \(evidence (\d+)\) is, lies within or holds (the quote of hidden evidence \d+(?: of the public area)?) "
     r"\(.+ the place cannot be compared\)$",
     "ihr Zitat (Beleg \\1) lässt sich nicht mit der Stelle {any:2} vergleichen, dessen Wortlaut derzeit nicht lesbar ist"),
    (r"^\[\[(.+?)\]\]: the quoted place is, lies within or holds (the quote of hidden evidence \d+(?: of the public "
     r"area)?) \(.+ the place cannot be compared\)$",
     "[[\\1]]: Das Zitat lässt sich nicht mit der Stelle {any:2} vergleichen, dessen Wortlaut derzeit nicht lesbar ist."),
    # hidden only because the public area cannot be asked now (``articles.not_asked``)
    (r"^cannot be checked against wording hidden in the public area now \((\w+)\); try again later$",
     "derzeit nicht auf Wortlaut prüfbar, der im öffentlichen Bereich gesperrt ist (\\1); „knowledge verify“ ohne "
     "--workspace auf der Kommandozeile zeigt den Grund"),
    (r"^cannot be checked against wording hidden in the public area: the marks of its wordings are not complete \(.+\)$",
     "nicht auf Wortlaut prüfbar, der im öffentlichen Bereich gesperrt ist, weil die Marken der Wortlaute dort nicht "
     "vollständig sind; „knowledge migrate“ auf der Kommandozeile, ohne --workspace, legt sie neu an"),
    (r"^cannot be checked against wording hidden in the public area: its knowledge database is not at the current "
     r"version \(.+\)$",
     "nicht auf Wortlaut prüfbar, der im öffentlichen Bereich gesperrt ist, weil dessen Wissensdatenbank nicht auf dem "
     "heutigen Stand ist; „knowledge migrate“ auf der Kommandozeile, ohne --workspace, bringt eine ältere darauf"),
    (r"^version (\d+) (cannot be checked against wording hidden in the public area.+?)(?:; no preview|; it cannot be "
     r"exported)$", "Version \\1 ist {any:2}. Deshalb wird nichts ausgegeben."),
    (r"^its text (repeats .+)$", "ihr Text {any:1}"),
    (r"^its quote \(evidence (\d+)\) is, lies within or holds (.+)$",
     "ihr Zitat (Beleg \\1) steht an der Stelle {any:2}"),
    (r"^the cited claim A(\d+) hands on hidden wording: its text (cannot be checked against.+?)(?:; reword the claim or "
     r"lift the cause of the block)?$", "Die zitierte Aussage A\\1 ist {any:2}."),
    (r"^claim (\d+) hands on hidden wording \(its text (cannot be checked against.+)\); it is not shared$",
     "A\\1 ist {any:2}; sie wird nicht geteilt."),
    (r"^the cited claim A(\d+) hands on hidden wording: (.+); reword the claim or lift the cause of the block$",
     "Die zitierte Aussage A\\1 gibt gesperrten Wortlaut weiter: {any:2}. Bitte die Aussage neu fassen oder den "
     "Grund der Sperre beheben."),
    (r"^the cited claim A(\d+) hands on hidden wording: (.+)$",
     "Die zitierte Aussage A\\1 gibt gesperrten Wortlaut weiter: {any:2}."),
    (r"^claim (\d+) hands on hidden wording \((.+)\); it is not shared$",
     "A\\1 gibt gesperrten Wortlaut weiter ({any:2}); sie wird nicht geteilt."),
    (r"^\[\[(.+?)\]\]: the quoted place is, lies within or holds (.+)$",
     "[[\\1]]: Das Zitat steht an der Stelle {any:2}."),
    (r"^(\d+) passages hidden$", "\\1 Passagen gesperrt"),
    (r"^1 quotes of sources hidden$", "Ein Zitat einer Quelle ist gesperrt"),
    (r"^(\d+) quotes of sources hidden$", "\\1 Zitate von Quellen sind gesperrt"),
    (r"^the whole version is hidden$", "die ganze Version ist gesperrt"),
    (r"^the title is hidden$", "der Titel ist gesperrt"),
    (r"^claim (\d+) is protected \((.+)\); it cannot be changed or judged until its text is released$",
     "A\\1 ist geschützt ({any:2}); sie kann weder geändert noch geprüft werden, bis ihr Text freigegeben ist."),
    (r"^claim (\d+) is blocked \((.+)\); it cannot be changed or judged$",
     "A\\1 ist gesperrt ({any:2}); sie kann weder geändert noch geprüft werden."),
    # ending the replacement of a claim by its corrected version (owner decision 5, ``end_supersession``)
    (r"^claim (\d+) is no corrected version of claim (\d+); only the replacement of a claim by its corrected "
     r"version can be ended$",
     "A\\1 ist keine korrigierte Fassung von A\\2; beenden lässt sich nur die Ersetzung durch eine korrigierte "
     "Fassung."),
    (r"^the replacement of claim (\d+) by claim (\d+) was ended already$",
     "Die Ersetzung von A\\1 durch A\\2 ist schon beendet."),
    (r"^the reason of ending a replacement must be one of .*$", "Bitte einen Grund aus der Liste wählen."),
    (r"^the replacement of claim (\d+) by claim (\d+) was ended; a correction names a claim that replaces this "
     r"one now \(replacement\)$",
     "Die Ersetzung von A\\1 durch A\\2 ist beendet; „korrigiert“ nennt eine Aussage, die A\\1 jetzt ersetzt."),
    (r"^original (\w{12}) is no confirmed document of case (\S+)$",
     "Dieses Dokument ist nicht (mehr) bestätigtes Mitglied des Falls \\2."),
    (r"^a computed history reference needs a claim that belongs to a case$",
     "Ein Verlaufsbefund braucht eine Aussage, die zu einem Fall gehört."),
    (r"^passage (\S+): (.+)$", "Passage \\1: {problem:2}"),
    (r"^claim A(\d+): (.+)$", "A\\1: {any:2}"),
    (r"^original (\w{12}) is an internal upload without a public origin; passing it on is not settled$",
     "Original \\1 ist ein interner Upload ohne öffentliche Herkunft; eine Weitergabe ist nicht geklärt."),
    (r"^original (\w{12}) is no longer stored here$", "Original \\1 ist hier nicht mehr gespeichert."),
    (r"^original (\w{12}) may not be passed on: (.+)$", "Original \\1 darf nicht weitergegeben werden: \\2"),
    (r"^change requested: relabelled_fact$", "Änderung verlangt: " + FINDINGS["relabelled_fact"]),
    (r"^change requested$", "Änderung verlangt"),
    (r"^not reviewed$", "noch nicht geprüft"),
    (r"^no label$", "keine Kennzeichnung"),
    (r"^review lapsed .*$", "Prüfung verfallen: Text, Kontext oder Belege haben sich geändert"),
    # a flowing text with locked quotes (ADR-082): the rules of its body, its locked quotes, its hints
    (r"^a flowing text has exactly one title: .*$",
     "Ein Fließtext hat genau einen Titel: eine Überschrift der Ebene 1 („# …“) mit Text."),
    (r"^a flowing text cites a document only through a locked quote .*$",
     "Ein Fließtext zitiert ein Dokument nur über ein gesperrtes Zitat ([[A<Nummer>]] einer wörtlichen Aussage); "
     "eine Quellenmarke ist darin nicht möglich."),
    (r"^a locked quote is cited as \[\[A<number>\]\] alone: .*$",
     "Ein gesperrtes Zitat wird nur als [[A<Nummer>]] zitiert: sein Wortlaut kommt aus dem gespeicherten Original, "
     "ein angezeigter Text ist nicht möglich."),
    (r"^a flowing text cites no share .*$", "Ein Fließtext zitiert keine Teilung ([[G:…]])."),
    (r"^a block quote of a flowing text is one locked quote .*$",
     "Ein Blockzitat im Fließtext ist ein gesperrtes Zitat ([[A<Nummer>]] allein) oder ein Interviewzitat, das "
     "nichts zitiert und dessen letzte Zeile „— Name, JJJJ-MM-TT“ lautet."),
    # with its ending only: the bare sentence is the one of an ordinary article (``Articles._changed_since``)
    (r"^claim A(\d+) is not usable now; a flowing text cites only locked quotes$",
     "A\\1 ist derzeit nicht verwendbar; ein Fließtext zitiert nur gesperrte Zitate."),
    (r"^claim A(\d+) is no verbatim claim: .*$",
     "A\\1 ist keine wörtliche Aussage: nur ein Wort für Wort aus einem gespeicherten Original übernommenes Zitat "
     "ist ein gesperrtes Zitat."),
    (r"^claim A(\d+) does not rest on exactly one quote\b.*$", "A\\1 beruht nicht auf genau einem Zitat."),
    (r"^claim A(\d+) is not verbatim: .*$",
     "A\\1 ist nicht wörtlich belegt: das Zitat steht nicht mehr an der gespeicherten Stelle."),
    (r"^claim A(\d+) cannot be verified now\b.*$",
     "Das Zitat von A\\1 lässt sich jetzt nicht prüfen (Textfassung oder Original nicht lesbar, oder das Zitat "
     "ist gesperrt)."),
    (r"^the source of claim A(\d+) may not be passed on: (.+)$",
     "Die Quelle von A\\1 darf nicht weitergegeben werden: {any:2}"),
    # the list of sources and the quotes that hang on it (``knowledge.flownotes``, ``flowown.with_quotes``)
    (r"^claim A(\d+) is no quote from the document that source (\d+) names$",
     "Ein Zitat an der Quelle \\2 (A\\1) stammt nicht aus dem Dokument, zu dem diese Quelle führt."),
    (r"^the document of source (\d+) is blocked$",
     "Das Dokument hinter der Quelle \\1 ist gesperrt. Nimm die Quelle aus dem Text oder hebe die Sperre auf."),
    (r"^the document of source (\d+) may not be passed on: (.+)$",
     "Das Dokument hinter der Quelle \\1 darf nicht weitergegeben werden: {any:2}"),
    (r"^the document of the address (\S+) in the text is blocked$",
     "Im Text steht eine Internetadresse, deren Dokument gesperrt ist (\\1). Nimm sie heraus oder hebe die Sperre auf."),
    (r"^the document of the address (\S+) in the text may not be passed on: (.+)$",
     "Im Text steht eine Internetadresse, deren Dokument nicht weitergegeben werden darf (\\1): {any:2}"),
    (r"^the documents this text leads to cannot be checked now$",
     "Die Dokumente, auf die der Text verweist, lassen sich gerade nicht prüfen."),
    (r"^the line of source (\d+) holds (\d+) quotes and was changed so that they cannot be put back$",
     "An der Quelle \\1 hängen Zitate (\\2). Ihre Zeile ist so geändert, dass sie sich nicht mehr sicher zuordnen lassen. Lass "
     "Nummer und Adresse der Zeile stehen, oder nimm die Zeile ganz heraus."),
    (r"^the new note (\d+) does not say which source it means: .*$",
     "Bei der neuen Fußnote \\1 ist nicht klar, welche Quelle gemeint ist: Ihre Adresse oder Nummer steht mehrmals im "
     "Verzeichnis. Gib der Fußnote die Nummer ihrer Quelle, und jeder Quelle eine eigene Nummer."),
    (r"^claim A(\d+) does not hang on source (\d+)$",
     "Das Zitat hängt nicht mehr an Quelle \\2. Bitte lade die Seite neu."),
    (r"^the line of source (\d+) holds (\d+) quotes and stands outside the list of sources now$",
     "An der Quelle \\1 hängen Zitate (\\2), aber ihre Zeile steht nicht mehr im Quellenverzeichnis. Nach „## Quellen“ darf "
     "vor ihr keine andere Überschrift stehen."),
    (r"^(\d+) hints or proposals are not decided, e\.g\. (\d+); .*$",
     "\\1 Hinweise oder Vorschläge sind noch nicht entschieden (zum Beispiel Nr. \\2); bitte jeden übernehmen "
     "oder so lassen."),
    (r"^hint (\d+) proposes no new wording; it can only be left as it is$",
     "Hinweis \\1 schlägt keinen neuen Wortlaut vor; er lässt sich nur so lassen."),
    (r"^the passage of proposal (\d+) \(version (\d+)\) is not found unchanged in version (\d+); .*$",
     "Die Passage zu Vorschlag \\1 (Version \\2) steht in Version \\3 nicht mehr unverändert; er lässt sich "
     "nur so lassen."),
    (r"^(?:no review of a passage|no joint review): a flowing text .*$",
     "Ein Fließtext hat keine Prüfung einzelner Passagen."),
    (r"^(?:no preview: )?a flowing text \(ADR-082\) cannot be exported or previewed yet: .*$",
     "Ein Fließtext lässt sich noch nicht exportieren oder als Vorschau zeigen: die freigegebene Seite eines "
     "Artikels sagt, jede Passage sei einzeln geprüft, und das gilt für ihn nicht."),
    (r"^a quote of a source of this package is hidden now or its text changed$",
     "Ein Zitat aus einer Quelle dieses Pakets ist inzwischen gesperrt, oder sein Text hat sich geändert."),
    (r"^what this package shows beside its text repeats hidden wording or cannot be checked now$",
     "In den Quellenangaben oder Bildern dieses Pakets steht inzwischen gesperrter Wortlaut, oder das lässt sich gerade "
     "nicht prüfen."),
    (r"^what this package shows beside its text cannot be checked now$",
     "Die Quellenangaben und Bilder dieses Pakets lassen sich gerade nicht prüfen."),
    (r"^a source of this package is blocked now$", "Eine Quelle dieses Pakets ist inzwischen gesperrt."),
    (r"^a quote of a source of this package cannot be checked now$",
     "Ein Zitat aus einer Quelle dieses Pakets lässt sich gerade nicht prüfen."),
    (r"^a flowing text \(ADR-082\) cannot be part of a collection yet: .*$",
     "Ein Fließtext kann noch kein Teil einer Sammlung sein."),
    (r"^this article is a flowing text; .*$",
     "Dieser Artikel ist ein Fließtext; eine Version eines gewöhnlichen Artikels (eine importierte Datei, eine "
     "übernommene Aussage) kann nicht folgen."),
    (r"^this article has versions of an ordinary article; a flowing text is a new article$",
     "Dieser Artikel hat Versionen eines gewöhnlichen Artikels; ein Fließtext ist ein neuer Artikel."),
    # the draft of a flowing text for a model (ADR-082): what a writer or a checker reports, and why nothing was sent
    (r"^flowing draft \((?:writer|checker|styler)\): not sent: (.+)$",
     "Nichts wurde an das Modell gesendet: {reasons:1}"),
    (r"^article not read: (.+)$", "Der Artikel geht gerade an keine Claude-Sitzung: {reasons:1}"),     # ``flowcheck``
    (r"^flowing draft \((?:writer|checker|styler)\): not sent$", "Nichts wurde an das Modell gesendet."),
    # why the cost rule did not send an order (``knowledge.flowcost``), the missing key, the missing consent
    (r"^no price per million tokens is configured for the model, so the cost of this order cannot be bounded$",
     "Für das Modell ist kein Preis je Million Token eingerichtet; die Kosten lassen sich so nicht begrenzen. "
     "Trage die Preise mit scripts/claude-schluessel.sh ein."),
    (r"^an order to a model outside this machine needs an upper limit of its cost$",
     "Ein Auftrag an ein Modell außerhalb dieses Rechners braucht eine Obergrenze für seine Kosten (im Kommando: "
     "--hoechstens-usd BETRAG, zum Beispiel --hoechstens-usd 0,50)."),
    (r"^the upper limit of the cost of an order is an amount above zero$",
     "Die Obergrenze für die Kosten eines Auftrags ist ein Betrag über null (im Kommando: --hoechstens-usd "
     "BETRAG, zum Beispiel --hoechstens-usd 0,50)."),
    # the quotes of the order that rest on the original a refusal names (``flowroles._of_claims``)
    (r"^claims (A\d+): (original .+)$", "Zitat \\1: {any:2}"),
    (r"^claims (A\d+(?:, A\d+)+): (original .+)$", "Zitate \\1: {any:2}"),
    (r"^a first draft is already proposed \(proposal (\d+)\); adopt it or reject it before another one is "
     r"ordered$",
     "Für diesen Text liegt schon ein erster Entwurf als Vorschlag vor (Nummer \\1). Übernimm ihn oder lehne ihn "
     "ab; erst danach kann ein neuer bestellt werden."),
    # what a person meets on the command line of a flowing text (``redaktion.fliesstext_cli``)
    (r"^no proposal (\d+)$", "Es gibt keinen Vorschlag und keinen Hinweis mit der Nummer \\1."),
    (r"^proposal (\d+) is already decided$", "Vorschlag \\1 ist schon entschieden."),
    (r"^no claim (\d+) in .+$", "Es gibt keine Aussage A\\1 in diesem Bereich."),
    (r"^no case (\S+) in .+$", "Es gibt keinen Fall \\1 in diesem Bereich."),
    (r"^case (\S+) has no confirmed document (\S+)$", "Der Fall \\1 hat kein bestätigtes Dokument \\2."),
    (r"^the quote was not found verbatim in the stored text; a verbatim claim needs a verified quote$",
     "Das Zitat steht so nicht im gespeicherten Text. Eine wörtliche Aussage braucht ein Zitat, das Wort für "
     "Wort stimmt."),
    (r"^no such workspace; create it with 'workspace create'$", "Diesen Arbeitsbereich gibt es nicht."),
    (r"^a model name is required \(--model or OI_MODEL\)$", "Der Name des Modells fehlt."),
    (r"^no model endpoint configured \(--base-url or OI_MODEL_BASE_URL\)$", "Die Adresse des Modells fehlt."),
    (r"^(OI_MODEL\w*) must be a number$", "\\1 ist keine Zahl."),
    (r"^(.+): No such file or directory$", "Die Datei \\1 gibt es nicht."),
    (r"^(.+): the instruction is no UTF-8 text$", "Die Datei \\1 ist kein Text in UTF-8."),
    (r"^the order could cost up to (\d+)\.(\d+) USD \((\d+) requests of at most (\d+) input and (\d+) output tokens "
     r"each\), the limit is (\d+)\.(\d+) USD$",
     "Der Auftrag könnte bis zu \\1,\\2 US-Dollar kosten (höchstens \\3 Anfragen mit je höchstens \\4 Eingabe- und "
     "\\5 Ausgabe-Token); deine Obergrenze ist \\6,\\7 US-Dollar."),
    (r"^no key is configured for the model$",
     "Für das Modell ist kein Schlüssel hinterlegt. Trage ihn mit scripts/claude-schluessel.sh ein."),
    (r"^operator authority does not permit external-process$",
     "Deine Erlaubnis für diesen einen Auftrag fehlt: Das Modell läuft außerhalb dieses Rechners (im Kommando: "
     "--extern-erlauben)."),
    (r"^model error \(([a-z_]+)\)$", "der Zugang zum Modell meldet einen Fehler (\\1)."),
    (r"^flowing draft \((?:writer|checker|styler)\): the instruction has at most (\d+) characters$",
     "Die Anweisung an das Modell hat höchstens \\1 Zeichen."),
    (r"^flowing draft \((?:writer|checker|styler)\): claims are offered to the writer only$",
     "Zitate werden nur dem schreibenden Modell angeboten."),
    (r"^flowing draft \((?:writer|checker|styler)\): a model is named by its configuration$",
     "Das Modell ist nicht eingerichtet."),
    (r"^flowing draft \((?:writer|checker|styler)\): model error \(auth\)$",
     "Der Anbieter hat den Schlüssel nicht angenommen (auth). Trage ihn mit scripts/claude-schluessel.sh neu "
     "ein. Der Lauf ist als fehlgeschlagen verzeichnet; am Text wurde nichts geändert."),
    (r"^flowing draft \((?:writer|checker|styler)\): model error \(not_found\)$",
     "Der Anbieter kennt dieses Modell oder diese Adresse nicht (not_found). Prüfe den Namen des Modells mit "
     "scripts/claude-schluessel.sh. Der Lauf ist als fehlgeschlagen verzeichnet; am Text wurde nichts geändert."),
    (r"^flowing draft \((?:writer|checker|styler)\): model error \(truncated\)$",
     "Das Modell hat die erlaubte Länge seiner Antwort verbraucht, bevor es Text schrieb (truncated). Der Lauf "
     "ist als fehlgeschlagen verzeichnet; am Text wurde nichts geändert."),
    (r"^flowing draft \((?:writer|checker|styler)\): model error \(refused\)$",
     "Das Modell hat den Auftrag abgelehnt (refused). Der Lauf ist als fehlgeschlagen verzeichnet; am Text wurde "
     "nichts geändert."),
    (r"^flowing draft \((?:writer|checker|styler)\): model error \(([a-z_]+)\)$",
     "Das Modell hat nicht geantwortet oder einen Fehler gemeldet (\\1). Der Lauf ist als fehlgeschlagen "
     "verzeichnet; am Text wurde nichts geändert."),
    # why an answer was discarded (``flowroles``: W1 to W5, C1 to C4): the reason in words, the rule behind it
    (r"^flowing draft \((?:writer|checker|styler)\): the answer was refused \(W1: .*\)$",
     "Die Antwort des Modells wurde verworfen: Sie war leer oder zu lang (Regel W1). " + _DISCARDED),
    (r"^flowing draft \((?:writer|checker|styler)\): the answer was refused \(W2: .*\)$",
     "Die Antwort des Modells wurde verworfen: Sie bricht mitten im Text ab, weil die erlaubte Länge der Antwort "
     "erreicht war (Regel W2). " + _DISCARDED),
    (r"^flowing draft \((?:writer|checker|styler)\): the answer was refused \(W3: .*\)$",
     "Die Antwort des Modells wurde verworfen: Sie nennt ein Zitat, das dem Modell nicht angeboten war (Regel W3). "
     + _DISCARDED + " Du kannst es noch einmal versuchen."),
    (r"^flowing draft \((?:writer|checker|styler)\): the answer was refused \(W4: .*\)$",
     "Die Antwort des Modells wurde verworfen: Mit ihr würde der Text die Regeln eines Fließtexts verletzen, etwa "
     "durch eine zweite Überschrift der Ebene 1 oder durch eine Passage, die keine einzelne Passage ist "
     "(Regel W4). " + _DISCARDED),
    (r"^flowing draft \((?:writer|checker|styler)\): the answer was refused \(C1: .*\)$",
     "Die Antwort des Modells wurde verworfen: Sie hat nicht die verlangte Form einer Liste von Hinweisen "
     "(Regel C1). " + _DISCARDED + " Du kannst es noch einmal versuchen."),
    (r"^flowing draft \((?:writer|checker|styler)\): the answer was refused \(C2: .*\)$",
     "Die Antwort des Modells wurde verworfen: Sie enthält zu viele Hinweise oder einen Hinweis in falscher Form "
     "(Regel C2). " + _DISCARDED),
    (r"^flowing draft \((?:writer|checker|styler)\): the answer was refused \(C3: .*\)$",
     "Die Antwort des Modells wurde verworfen: Ein Hinweis nennt eine Passage, die es nicht gibt, eine unbekannte "
     "Art oder hat keine brauchbare Erklärung (Regel C3). " + _DISCARDED + " Du kannst es noch einmal versuchen."),
    (r"^flowing draft \((?:writer|checker|styler)\): the answer was refused \(C4: .*\)$",
     "Die Antwort des Modells wurde verworfen: Ein vorgeschlagener neuer Wortlaut ist kein Text (Regel C4). "
     + _DISCARDED),
    (r"^flowing draft \((?:writer|checker|styler)\): the answer was refused \(S1: .*\)$",
     "Die Antwort des Modells wurde verworfen: Es hat ein Zitat aus einem deiner Gespräche verändert oder jemandem neue "
     "Worte zugeschrieben (Regel S1). "
     + _DISCARDED),
    (r"^flowing draft \((?:writer|checker|styler)\): the answer was refused \(S2: .*\)$",
     "Die Antwort des Modells wurde verworfen: Eine Stelle, die du selbst geschrieben hast, eine Tabelle oder ein Bild "
     "fehlte darin oder stand doppelt (Regel S2). " + _DISCARDED + " Du kannst es noch einmal versuchen."),
    (r"^flowing draft \((?:writer|checker|styler)\): the answer was refused \(W5: .*\)$",
     "Die Antwort des Modells wurde verworfen: Sie ändert das Quellenverzeichnis (Regel W5). " + _DISCARDED),
    (r"^flowing draft \((?:writer|checker|styler)\): the answer was refused \(S3: .*\)$",
     "Die Antwort des Modells wurde verworfen: Sie nennt eine Internetadresse, die nicht in deinem Text stand (Regel S3). "
     + _DISCARDED),
    (r"^(?:flowing draft \(styler\): not sent: )?every sentence of this text is the author's own .*$",
     "Diesen Text hast du ganz selbst geschrieben. Er bleibt Wort für Wort stehen, deshalb gibt es nichts umzuschreiben."),
    (r"^(?:flowing draft \(styler\): not sent: )?the text holds a mark that belongs to the program .*$",
     "In deinem Text steht eine Marke wie [[E1]] oder [[Q1]]. Die braucht das Programm selbst. Nimm sie heraus."),
    (r"^the field (.+) has at most (\d+) characters$", r"Das Feld „\1“ hat höchstens \2 Zeichen."),
    (r"^the address of a page holds small letters, digits and hyphens only$",
     "Die Adresse der Seite besteht nur aus Kleinbuchstaben, Ziffern und Bindestrichen, zum Beispiel "
     "altersvorsorgedepot-2027."),
    (r"^proposal (\d+) was made from wording that is hidden now; it can only be rejected$",
     "Die Fassung \\1 entstand aus Wortlaut, der inzwischen gesperrt ist. Du kannst sie nur verwerfen."),
    (r"^OI_MODEL_PROVIDER must be one of: (.+)$", "Als Anbieter des Modells ist nur möglich: \\1."),
    (r"^plain HTTP is only allowed for .*$",
     "Die Adresse des Modells muss mit https beginnen; ohne Verschlüsselung geht es nur auf diesem Rechner."),
    (r"^what is hidden here has changed since the question was asked, or cannot be checked now; ask again$",
     "Inzwischen hat sich geändert, was hier gesperrt ist, oder es lässt sich gerade nicht prüfen. Stelle die Frage noch "
     "einmal."),
    (r"^follow-up question: stopped before a further request: (.+)$",
     "Eine Anfrage blieb ohne Antwort und wurde nicht wiederholt: {any:1}"),
    (r"^flowing draft \((?:writer|checker|styler)\): stopped before a further request: (.+)$",
     "Eine Anfrage blieb ohne Antwort und wurde nicht wiederholt: {reasons:1} Am Text wurde nichts geändert."),
    (r"^claim A(\d+)[ :,].*; only locked quotes go to a model with a draft$",
     "Das feste Zitat A\\1 ist zurzeit nicht verwendbar, etwa weil es inzwischen gesperrt ist."),
    (r"^claim A(\d+), which this text uses or used, may not be shown.*$",
     "Aussage A\\1 kommt in diesem Text oder einer früheren Version vor und darf nicht mehr gezeigt werden."),
    (r"^claim A(\d+) may not be sent: .*$", "Aussage A\\1 darf nicht gesendet werden, weil sie gesperrten Wortlaut enthält."),
    (r"^the evidence of claim A(\d+) changed while the request was made.*$",
     "Der Beleg von Aussage A\\1 hat sich inzwischen geändert."),
    (r"^a share claim A(\d+) rests on may not be used here now$",
     "Die Teilung, auf der Aussage A\\1 beruht, darf hier zurzeit nicht genutzt werden."),
    # a short question about a result of a reading (``knowledge.lesung_frage``)
    (r"^follow-up question: not sent: (.+)$", "Nichts wurde an das Modell gesendet: {any:1}"),
    (r"^no entry that may be sent holds a word of the question$",
     "Kein Eintrag, der gesendet werden darf, enthält ein Wort deiner Frage. Frage mit anderen Wörtern oder lege einen "
     "neuen Rechercheauftrag an."),
    (r"^follow-up question: model error \(auth\)$",
     "Der Anbieter hat den Schlüssel nicht angenommen (auth). Trage ihn mit scripts/claude-schluessel.sh neu ein und "
     "starte die Redaktion neu."),
    (r"^follow-up question: model error \(truncated\)$",
     "Das Modell hat die erlaubte Länge seiner Antwort verbraucht, bevor es etwas schrieb (truncated). Stelle eine "
     "engere Frage."),
    (r"^follow-up question: model error \((\w+)\)$",
     "Das Modell hat nicht geantwortet oder einen Fehler gemeldet (\\1). Es gibt keine Antwort."),
    (r"^follow-up question: the answer was refused \(Q1: .*\)$",
     "Die Antwort des Modells wurde verworfen: Sie war abgebrochen oder hatte nicht die verlangte Form (Regel Q1)."),
    (r"^follow-up question: the answer was refused \(Q2: .*\)$",
     "Die Antwort des Modells wurde verworfen: Ein Absatz stützte sich auf keinen der gesendeten Einträge (Regel Q2)."),
    (r"^follow-up question: the answer was refused \(Q3: .*\)$",
     "Die Antwort des Modells wurde verworfen: Sie enthielt eigene Anführungszeichen oder Marken. Zitate setzt nur das "
     "Programm (Regel Q3)."),
    (r"^follow-up question: the answer could not be kept$",
     "Das Modell hat geantwortet, aber die Antwort ließ sich nicht ablegen. Prüfe, ob auf der Festplatte Platz ist."),
    (r"^follow-up question: the proof of the run could not be recorded; .*$",
     "Der Nachweis der Anfrage ließ sich nicht speichern, deshalb wurde die Antwort nicht behalten. Vielleicht wurde "
     "inzwischen ein Dokument gelöscht."),
    (r"^the text is at version (\d+) now, the order was made for version (\d+); .*$",
     "Der Text hat inzwischen Version \\1, der Auftrag galt Version \\2. Sieh dir den Text noch einmal an."),
    (r"^a proposal for this text is still open \(proposal (\d+)\); .*$",
     "Zu diesem Text ist noch ein Vorschlag offen (Nummer \\1). Übernimm ihn oder lehne ihn ab, bevor du einen "
     "neuen bestellst."),
    (r"^flowing draft \((?:writer|checker|styler)\): the answer was refused \((\w+): .*\)$",
     "Die Antwort des Modells wurde verworfen (Regel \\1). " + _DISCARDED),
    (r"^flowing draft \((?:writer|checker|styler)\): the answer could not be stored$",
     "Die Antwort des Modells konnte nicht gespeichert werden; am Text wurde nichts geändert."),
    (r"^flowing draft \((?:writer|checker|styler)\): the answer was not stored; the run is recorded as failed$",
     "Die Antwort des Modells wurde nicht gespeichert (der Text wurde inzwischen geändert oder freigegeben, oder "
     "ein Vorschlag darf nicht gespeichert werden). Der Lauf ist als fehlgeschlagen verzeichnet."),
    (r"^flowing draft \((?:writer|checker|styler)\): whether the answer was stored is not certain; .*$",
     "Beim Speichern der Antwort des Modells trat ein Fehler auf. Ob der Lauf und seine Vorschläge gespeichert "
     "wurden, ist nicht sicher; bitte die Vorschläge am Text ansehen."),
    (r"^flowing draft \((?:writer|checker|styler)\): the proof of the run could not be recorded; .*$",
     "Der Nachweis des Modelllaufs konnte nicht geschrieben werden; von der Antwort wurde nichts behalten."),
    (r"^version (\d+) of (\S+): only the draft of a flowing text \(ADR-082\) goes to a model for writing and "
     r"checking$", "Nur der Entwurf eines Fließtexts geht zum Schreiben und Prüfen an ein Modell."),
    (r"^only the draft of a flowing text \(ADR-082\) goes to a model for writing and checking$",
     "Nur der Entwurf eines Fließtexts geht zum Schreiben und Prüfen an ein Modell."),
    (r"^version (\d+) of (\S+) is no draft now \(.*\); only a draft goes to a model$",
     "Version \\1 ist kein Entwurf mehr (freigegeben, zurückgezogen, oder es gibt eine neuere Version); nur ein "
     "Entwurf geht an ein Modell."),
    (r"^version (\d+) of (\S+) was not prepared for a request to a model$",
     "Version \\1 wurde nicht für eine Anfrage an ein Modell vorbereitet."),
    (r"^version (\d+) of (\S+) holds hidden wording \(.*\); nothing of it is sent to a model$",
     "Version \\1 enthält gesperrten Wortlaut (eine Passage, der Titel oder Wortlaut über Passagen hinweg); "
     "nichts davon wird an ein Modell gesendet."),
    (r"^version (\d+) of (\S+) breaks the rules of a flowing text; save it anew first$",
     "Version \\1 verletzt die Regeln eines Fließtexts; bitte zuerst neu speichern."),
    (r"^a first draft is written for a flowing text that holds its title only; .*$",
     "Ein erster Entwurf wird nur für einen Fließtext geschrieben, der allein aus seinem Titel besteht; bitte die "
     "Passage nennen, die neu geschrieben werden soll."),
    (r"^passage (\d+) belongs to the list of the sources; no model writes there$",
     "Passage \\1 gehört zum Quellenverzeichnis; dort schreibt keine KI."),
    (r"^passage (\S+) is hidden or no passage of version (\d+)$",
     "Passage \\1 ist gesperrt oder keine Passage von Version \\2."),
    (r"^this was resolved for a request to a model; nothing of it leaves as an output$",
     "Dieser Entwurf wurde für eine Anfrage an ein Modell bereitgestellt; er wird nicht ausgegeben."),
)]
STATUS = {"draft": "Entwurf", "in_review": "in fachlicher Prüfung", "approved": "freigegeben",
          "withdrawn": "zurückgezogen"}
_SLOT = re.compile(r"\{(label|status|state|problem|any|reasons|field):(\d)\}")


# Where the next reason begins in „a; b; c“ (``FlowModelSubject``; several of them hold a semicolon themselves).
_REASONS = re.compile(r"; (?=(?:version \d+ of \S+|nothing of version \d+|(?:the evidence of |a share )?claim A\d+)[ :,])")


def german(message: str) -> str:
    """``message`` in German if it has a known form; otherwise unchanged."""
    text = str(message).strip()
    for pattern, wording in _FORMS:
        match = pattern.match(text)
        if not match:
            continue

        def slot(m, match=match):
            kind, value = m.group(1), match.group(int(m.group(2)))
            if kind == "label":
                return LABELS.get(value, value)
            if kind == "status":
                return STATUS.get(value, value)
            if kind == "state":
                return _state(value)
            if kind == "reasons":
                return " ".join(dict.fromkeys(one if one[-1:] in ".!?" else f"{one}." for one in map(
                    german, _REASONS.split(value))))
            if kind == "field":
                return _field_name(value)
            return german(value)
        return _SLOT.sub(slot, match.expand(wording))
    return text


def german_list(messages) -> list[str]:
    return [german(m) for m in messages]


# -- the writer and the checker of a flowing text on the command line (``redaktion.fliesstext_cli``) ---------------

FLOW_ROLES = {"writer": "Schreiber", "checker": "Prüfer", "styler": "Neue Fassung"}
FLOW_ENDPOINTS = {"external": "außerhalb dieses Rechners", "administratively trusted": "als eigene Technik eingetragen",
                  "local": "lokal"}
FLOW_COST_UNKNOWN = "Kosten unbekannt"
# after a failed run without counts: the request may have been answered and billed, or never have arrived
FLOW_COST_NOT_REPORTED = (FLOW_COST_UNKNOWN + ": Zu diesem Lauf wurde kein Verbrauch gemeldet. Die Anfrage kann "
                          "trotzdem berechnet worden sein.")
FLOW_DECISIONS = {"adopted": "übernommen", "rejected": "abgelehnt"}


_USAGE_FORMS = [(re.compile(p), g) for p, g in (
    (r"^the following arguments are required: (.+)$", "Im Kommando fehlt: \\1."),
    (r"^one of the arguments (.+) is required$", "Im Kommando fehlt eine dieser Angaben: \\1."),
    (r"^unrecognized arguments: (.+)$", "Das gehört nicht in dieses Kommando: \\1. Jede Angabe wird ganz "
                                        "ausgeschrieben."),
    (r"^argument (\S+): invalid int value: '(.*)'$", "\\1 ist eine Zahl, nicht „\\2“."),
    (r"^argument (\S+): invalid _amount value: '(.*)'$", "\\1 ist ein Betrag in US-Dollar, zum Beispiel 0,50, "
                                                         "nicht „\\2“."),
    (r"^argument (\S+): ein Betrag .*$", "\\1 ist ein Betrag in US-Dollar, zum Beispiel 0,50."),
    (r"^argument (\S+): expected one argument$", "Nach \\1 fehlt die Angabe."),
    (r"^argument (\S+): not allowed with argument (\S+)$", "\\1 und \\2 gehen nicht zusammen."),
    (r"^argument (\S+): invalid choice: '(.*)' \(choose from (.+)\)$", "„\\2“ gibt es bei \\1 nicht; möglich "
                                                                       "ist: \\3."),
)]


def flow_usage(message: str) -> str:
    """What the command line of a flowing text says about a command it cannot read (the sentences of argparse);
    one it does not know is said as it is, after a German lead."""
    for pattern, wording in _USAGE_FORMS:
        match = pattern.match(message)
        if match:
            return match.expand(wording)
    return f"Das Kommando ist so nicht zu lesen ({message})."


def flow_decision_line(done: dict) -> str:
    """What deciding a proposal or a hint says (``Articles.decide``)."""
    said = f"Vorschlag {done['proposal']}: {FLOW_DECISIONS.get(done['decision'], done['decision'])}"
    return said + (". Der Text hat eine neue Version." if done.get("version") else ". Der Text bleibt, wie er ist.")


def usd(value) -> str:
    """An amount in US dollars with four decimals, as a German text."""
    return f"{value:.4f}".replace(".", ",")


def _usd_up(value) -> str:
    """An upper bound: rounded up, never down."""
    return usd(math.ceil(round(value * 10000, 6)) / 10000)


def flow_estimate_lines(result: dict) -> list[str]:
    """What an estimate of a writer's or a checker's order says (``flowroles`` with ``estimate_only``): to whom
    what would go, the upper bounds, and whether the order would be sent."""
    est, local = result["estimate"], result["endpoint"] == "local"
    priced = est["usd_max"] is not None
    one = f"höchstens {_usd_up(est['request_usd_max'])} US-Dollar" if priced else "keine Preise eingerichtet"
    whole = f"höchstens {_usd_up(est['usd_max'])} US-Dollar" if priced else "keine Preise eingerichtet"
    lines = [f"Schätzung ({FLOW_ROLES.get(result['role'], result['role'])}, Version {result['version']}). "
             "Gesendet wurde nichts.",
             f"Empfänger: {result['provider']}, Modell {result['model']}, {result['host']} "
             f"({FLOW_ENDPOINTS.get(result['endpoint'], result['endpoint'])}).",
             f"Inhalt: {result['quotes']} Zitate, {est['chars']} Zeichen (Auftragstext, Entwurf, Anweisung und "
             "Zitate).",
             f"Eine Anfrage: höchstens {est['input_tokens_max']} Eingabe- und {est['output_tokens_max']} "
             f"Ausgabe-Token, {one}.",
             f"Der ganze Auftrag: höchstens {est['requests_max']} Anfragen (nach einem Verbindungsfehler wird "
             f"wiederholt), {whole}."]
    if result["refusal"] and result["limit_usd"] is None and priced:
        # an estimate without a limit is the usual first step, not a failure: say what the order needs
        lines.append(f"Zum Senden nennst du eine Obergrenze, die mindestens so hoch ist wie {_usd_up(est['usd_max'])} "
                     "US-Dollar (im Kommando: --hoechstens-usd BETRAG statt --schaetzen).")
    elif result["refusal"]:
        lines.append("Der Auftrag würde nicht gesendet: " + german(result["refusal"]))
    elif local:
        lines.append("Das Modell läuft auf diesem Rechner; der Auftrag braucht keine Obergrenze und würde gesendet.")
    else:
        lines.append(f"Deine Obergrenze: {usd(result['limit_usd'])} US-Dollar. Der Auftrag würde gesendet.")
    return lines


def flow_cost_line(tokens: dict, cost_usd, estimate: dict | None = None) -> str:
    """What a run counted and cost; a count the endpoint did not report is said as unknown."""
    def count(value):
        return "unbekannt viele" if value is None else str(value)
    cost = FLOW_COST_UNKNOWN if cost_usd is None else f"Kosten {usd(cost_usd)} US-Dollar"
    if cost_usd is not None and estimate and estimate.get("usd_max") is not None:
        cost += f" (geschätzt waren höchstens {_usd_up(estimate['usd_max'])})"
    return f"Verbrauch: {count(tokens.get('input'))} Eingabe-Token, {count(tokens.get('output'))} Ausgabe-Token; {cost}."


def flow_run_lines(result: dict) -> list[str]:
    """What a run of a writer or a checker that stored its answer says."""
    made = result["proposals"]
    numbers = ", ".join(str(n) for n in made)
    if not made:
        first = f"Lauf {result['run']}: kein Hinweis."
    elif len(made) == 1:
        first = f"Lauf {result['run']}: 1 Vorschlag gespeichert (Nummer {numbers}). Am Text wurde nichts geändert."
    else:
        first = (f"Lauf {result['run']}: {len(made)} Vorschläge gespeichert (Nummern {numbers}). Am Text wurde "
                 "nichts geändert.")
    lines = [first, flow_cost_line(result["tokens"], result["cost_usd"], result["estimate"])]
    if result["unanswered"]:
        lines.append(f"{result['unanswered']} Anfrage(n) blieben ohne Antwort; sie können zusätzlich berechnet "
                     "worden sein.")
    counted = result["tokens"].get("input")
    if type(counted) is int and counted > result["estimate"]["input_tokens_max"]:
        lines.append("Achtung: Das Modell hat mehr Eingabe-Token gezählt als geschätzt.")
    return lines


FLOW_DECIDED = {"adopted": "übernommen", "rejected": "abgelehnt", None: "offen"}
FLOW_HINT_KINDS = {"abweichung": "Abweichung vom Zitat", "ohne_beleg": "ohne Beleg",
                   "rechtschreibung": "Rechtschreibung", "kritik": "Kritik"}


def flow_proposal_lines(proposals: list[dict], hints: list[dict]) -> list[str]:
    """The proposals and hints of a flowing text, each with its number, its passage and its decision. A hidden
    wording is not shown."""
    by_id = {h["id"]: h for h in hints}
    lines = []
    for row in proposals:
        state = FLOW_DECIDED.get(row.get("decision"), row.get("decision"))
        head = f"{row['id']} (Version {row['number']}, Passage {row['position']}, {state})"
        hint = by_id.get(row["id"])
        if row["hidden"]:
            lines.append(f"{'Hinweis' if hint else 'Vorschlag'} {head}: [gesperrt]")
        elif hint:
            lines.append(f"Hinweis {head}: {FLOW_HINT_KINDS.get(hint['kind'], hint['kind'])}: {hint['explanation']}")
            if (hint["replacement"] or "").strip():
                lines += ["  Neuer Wortlaut:"] + [f"  | {line}" for line in hint["replacement"].splitlines()]
            else:
                lines.append("  Ohne neuen Wortlaut: lässt sich nur ablehnen (so lassen).")
        else:
            lines += [f"Vorschlag {head}:"] + [f"  | {line}" for line in (row["text"] or "").splitlines()]
    return lines or ["Keine Vorschläge und keine Hinweise."]


FLOW_CHECK = {"teilweise": "Die Quelle trägt nur einen Teil", "nicht_getragen": "Die Quelle sagt das nicht",
              "ohne_beleg": "Es fehlt eine prüfbare Quelle"}


def flow_check_lines(check: dict | None, *, draft: bool, external: bool) -> list[str]:
    """What the page of an article says about its reading against the sources (``flowcheck.Checks.shown``). Only a draft can be
    read, and only where an external model may read it: otherwise nobody is sent to the session."""
    ask = " Sage in der Claude-Sitzung: „Prüf den Artikel gegen.“" if draft and external else ""
    if check is None:
        return [] if not external else ["Dieser Artikel ist noch nicht gegengeprüft." + (
            ask or " Das geht nur mit einem Entwurf. Ändere und speichere den Artikel, dann entsteht einer.")]

    def count(number: int) -> str:
        return "1 Stelle" if number == 1 else f"{number} Stellen"
    day, still = f"{check['am'][8:10]}.{check['am'][5:7]}.{check['am'][:4]}", len(check["offen"])
    if check["neu"]:
        line = f"Seit der Gegenprüfung am {day} {'ist' if check['neu'] == 1 else 'sind'} {count(check['neu'])} neu zu prüfen.{ask}"
        line += f" Aus der Gegenprüfung noch offen: {count(still)}." if still else ""
    else:
        line = f"Gegengeprüft am {day}: {count(check['stellen'])} gelesen, {count(still) if still else 'nichts'} offen."
    return [line, "Das hat eine KI gelesen. Es ersetzt dein Lesen nicht."]
