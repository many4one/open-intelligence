"""The two reports of a reading (ADR-083) as Markdown for ``case package --report``: the detailed one is made by
code from the checked entries alone; the Lesefassung is written by a session and only gets its quotes here.

Nothing is rendered unless every entry holds now (``Reading.problems``), so a source blocked since the reading stops
the report. In the package the Lesefassung is named first (``--report
lesefassung.md --report langfassung.md``): the first report becomes ``index.html``, and the numbers link to
``langfassung.html``. The package checks every quote mark once more and decides what may go out."""

from __future__ import annotations

from collections import Counter
from datetime import datetime
import re

from open_intelligence.cases.report import QUOTATION_MARKS
from open_intelligence.knowledge import flowtext, marks
from open_intelligence.knowledge.lesung import POSITIONS, QUOTED, QUOTING, Reading, ReadingError

GROUPS = (("hinein", "Später hineingekommen"), ("teilweise", "Teilweise oder der Sache nach hineingekommen"),
          ("schon", "Stand schon vorher oder am selben Tag in einer Fassung"),
          ("schonteil", "Stand zum Teil schon vorher oder am selben Tag in einer Fassung"), ("nicht", "Nicht hineingekommen"),
          ("heraus", "Wieder herausgenommen"), ("offen", "Nicht bewertbar"))
STANCE = {"forderung": "Forderung", "zustimmung": "Zustimmung", "ablehnung": "Ablehnung",
          "pruefbitte": "Prüfbitte", "hinweis": "Hinweis"}
# For a position that is no demand: whether the law goes its way, not what came in.
FOLLOWED = {"entspricht": "Das Gesetz entspricht dieser Position", "teilweise": "Das Gesetz entspricht ihr zum Teil",
            "nicht_uebernommen": "Das Gesetz folgt ihr nicht", "gegenlaeufig": "Das Gesetz regelt das Gegenteil",
            "herausgenommen": "Die Regel fiel wieder heraus", "nicht_feststellbar": "Nicht bewertbar"}
MARK = {"bestaetigt": "vom Prüfer nachgelesen", "berichtigt": "vom Prüfer berichtigt", "offen": "nicht nachgelesen"}
CITE = re.compile(r"\{\{(\d+)\}\}")
LINK = re.compile(r"\{\{nr (\d+)\}\}")
PLACE = re.compile(r">\s*\{\{(\d+)\}\}")            # a quote as a paragraph of its own
LINKS = re.compile(r"\{\{nr \d+\}\}(?: +\{\{nr \d+\}\})*")
NAME = "langfassung"


def _checked(reading: Reading, entries) -> dict[int, dict]:
    return reading.sound(entries)


def _quote(reading: Reading, item: dict) -> str:
    """The mark of a quote ``problems`` has just found verbatim, in the words that were found."""
    return f'[[{reading.document(item["kennung"]).key} > "{" ".join(item["zitat"].split())}"]]'


def _day(value: str) -> str:
    return ".".join(reversed(value.split("-"))) if value else "ohne Datum"


def _version(label: str) -> str:
    """The label without its date, and without signs that would be Markdown."""
    plain = label.translate({ord("|"): "/", ord("["): "(", ord("]"): ")", ord("`"): None, ord("*"): None})
    return re.sub(r"\s*\(\d{4}-\d\d-\d\d\)$", "", " ".join(plain.split()))


def _nr(number: int) -> str:
    return f"[Nr. {number}]({NAME}.html#nr-{number})"


def _party(e: dict) -> str:
    return "Verfasser unklar" if e["sprecher_beleg"] == "unklar" else e["sprecher"]


def _said(e: dict) -> str:
    """The party, and that the text itself does not show it where only the holdings name it."""
    return _party(e) + (" (laut Bezeichnung im Bestand)" if e["sprecher_beleg"] == "register" else "")


def _facts(stand: str, tools: str, name: str, by: dict) -> list[str]:
    """The head of a report. "Geprüft durch" begins with "noch nicht": the package then says that nobody has judged
    the content (``cases.report.reviewed``)."""
    seen = sum(e.get("pruefung", "offen") != "offen" for e in by.values())
    return ["---", "Autorin: Jutta", f"Stand: {stand}", f"Hilfsmittel: {tools}",
            f"Geprüft durch: noch nicht von einer Person; Zitate vom Programm, {seen} von {len(by)} Einträgen von einem "
            "KI-Prüfer nachgelesen", f"Kurzname: {name}", "---", ""]


def _is_day(stand: str) -> None:
    try:
        datetime.strptime(stand, "%d.%m.%Y")
    except ValueError:
        raise ReadingError("der Stand ist ein Datum TT.MM.JJJJ") from None


def _limits(reading: Reading, by: dict) -> list[str]:
    seen = sum(e.get("pruefung", "offen") != "offen" for e in by.values())
    return limits(reading.extent, seen, len(by), len(reading.cited(list(by.values()))))


def limits(extent: dict, seen: int, total: int, cited: int) -> list[str]:
    """What both reports, the pages and a text made from them must say of themselves, counted and not claimed
    (ADR-083, points 4 and 5). ``extent``: ``Reading.extent``."""
    late = ["- **Achtung:** Eine Fassung des Gesetzes, die später sein kann als die letzte gelesene, wurde nicht gelesen. "
            "Was hier als Gesetz und als Ergebnis steht, gilt nur für die letzte gelesene Fassung."] \
        if extent["spaetere_fassung"] else []
    return ["- **Zitat:** Das Programm hat geprüft, dass jeder zitierte Wortlaut im gespeicherten Dokument steht.",
            f"- **Inhalt:** Ob ein Zitat die Aussage trägt und ob eine Forderung dem Gesetz entspricht, ist die "
            f"Deutung einer KI. Ein zweiter KI-Durchgang hat {seen} von {total} Einträgen nachgelesen, eine Person "
            "keinen.",
            "- **Unabhängige Bestätigung:** nicht geprüft. Aussagen der Beteiligten sind Positionen, keine Tatsachen.",
            "- **Reihenfolge ist keine Ursache:** Entspricht das Gesetz einer Forderung, zeigt das nicht, wer die "
            "Änderung bewirkt hat.",
            f"- **Grundlage:** {extent['dokumente']} Dokumente standen zum Lesen bereit, {cited} "
            f"davon sind zitiert. Nicht gelesen wurden {extent['nicht_erlaubt']} Dokumente, die nicht an eine externe "
            f"KI gehen dürfen, {extent['gesperrt']} gesperrte und {extent['unlesbar']} ohne lesbaren Text. "
            f"Darunter sind {extent['fassungen']} Fassungen des Gesetzes. Angaben wie „zuerst in“ gelten nur unter den gelesenen "
            "Fassungen.", *late]


def detail(reading: Reading, entries, *, title: str, stand: str, tools: str, note: str = "") -> str:
    """The Detailauswertung: by time, by result, by party; every entry once with its quote, linked by number."""
    _is_day(stand)          # what is wrong with the call itself is said before anything of the texts is known
    for line in (title, note):      # ``note``: what a reader must know of this case (an earlier procedure among the versions)
        if any(sign in line for sign in ("[", "|", "`", "\n", "\r")) or QUOTING.search(line):
            raise ReadingError("Titel und Hinweis sind je eine Zeile ohne Marken und Anführungszeichen")
    by = _checked(reading, entries)
    rules = [e for e in by.values() if e["typ"] == "regelung"]
    positions = [e for e in by.values() if e["typ"] in POSITIONS]
    steps = [e for e in by.values() if e["typ"] == "vorgang"]
    compared: dict[int, list[dict]] = {}
    grouped: dict[str, list[dict]] = {key: [] for key, _ in GROUPS}
    for e in by.values():
        if e["typ"] == "abgleich":
            compared.setdefault(e["position_nr"], []).append(e)
            if by[e["position_nr"]]["art"] == "forderung":
                grouped[reading.group(e, by)].append(e)
    names = dict(GROUPS)
    out = [*_facts(stand, tools, NAME, by), f"# {title}", "", "## Wie diese Auswertung zu lesen ist", "",
           "Jeder Eintrag hat eine Nummer und ein wörtliches Zitat, das zum Original führt. Die Auswertung zeigt "
           "dieselben Einträge dreimal geordnet: nach Zeit, nach Ergebnis und nach Beteiligten.", "",
           *_limits(reading, by), "",
           "Ob eine Regel schon vor einer Forderung in einer Fassung stand, rechnet das Programm aus den Daten aus.", "",
           *([f"**Hinweis:** {note}", ""] if note else []),
           *(["Was vorher im Gesetz stand, zeigt die Redaktion unter „Bisher und neu“, nicht diese Auswertung.", ""]
             if any(e.get("bisher") or e.get("bisher_fehlt") for e in rules) else []),
           "## Überblick", "", "| Ergebnis der Forderungen | Anzahl |", "|---|---|",
           *(f"| {label} | {len(grouped[key])} |" for key, label in GROUPS), ""]

    out += ["## Nach Zeit", ""]
    versions = sorted((d for d in reading.documents.values() if d.role == "version"), key=lambda d: d.date)
    for i, d in enumerate(versions):
        until = versions[i + 1].date if i + 1 < len(versions) else "9999"
        out += [f"### {_day(d.date)}: {_version(d.label)}", "", f"Dokument: [[{d.key}]]", ""]
        new = [e for e in rules if e["erstmals"]["kennung"] == d.kennung]
        if new:
            out += ["Regeln, die unter den gelesenen Fassungen hier zum ersten Mal stehen:", ""]
            out += [f"- {e['vorschrift'] + ': ' if e.get('vorschrift') else ''}{e['aussage']} ({_nr(e['nr'])})"
                    for e in new] + [""]
        between = sorted((e for e in positions if d.date and d.date <= reading.date_of(e) < until), key=reading.date_of)
        if between:
            out += ["Am selben Tag oder danach äußerten sich:", "", "| Datum | Wer | Was | Nr. |", "|---|---|---|---|"]
            out += [f"| {_day(reading.date_of(e))} | {_said(e)} | {STANCE[e['art']]}: {e['aussage']} | {_nr(e['nr'])} |"
                    for e in between] + [""]
    start = next((d.date for d in versions if d.date), "9999")
    early = sorted((e for e in positions if reading.date_of(e) < start), key=reading.date_of)     # '' sorts first
    if early:
        out += ["### Vor der ersten Fassung oder ohne Datum", ""]
        out += [f"- {_day(reading.date_of(e))}, {_said(e)}: {e['aussage']} ({_nr(e['nr'])})" for e in early] + [""]

    out += ["## Nach Ergebnis", ""]
    for key, label in GROUPS:
        if not grouped[key]:
            continue
        out += [f"### {label}", "", "| Wer, wann | Forderung | Regel | Regel zuerst in |", "|---|---|---|---|"]
        for e in sorted(grouped[key], key=lambda e: (_party(by[e["position_nr"]]), e["nr"])):
            p, first = by[e["position_nr"]], ""
            if key not in ("nicht", "offen"):
                first = "; ".join(dict.fromkeys(_version(reading.document(by[n]["erstmals"]["kennung"]).label)
                                                for n in e["regelung_nrn"]))
            contrary = " (das Gesetz regelt das Gegenteil)" if e["ergebnis"] == "gegenlaeufig" else ""
            out.append(f"| {_said(p)}, {_day(reading.date_of(p))} | {p['aussage']} ({_nr(p['nr'])}){contrary} | "
                       f"{', '.join(_nr(n) for n in e['regelung_nrn']) or '–'} | {first or '–'} |")
        out.append("")

    out += ["## Was die letzte gelesene Fassung regelt" if reading.later_version_lost else "## Was das Gesetz regelt", ""]
    former = [e for e in rules if reading.former(e)]
    for e in [e for e in rules if e not in former] + former:
        if former and e is former[0]:
            out += ["## Was nur in einer früheren Fassung stand", ""]
        first = reading.document(e["erstmals"]["kennung"])
        out += [f"#### Nr. {e['nr']}", "", f"**{e['aussage']}**", "",
                f"*Wortlaut{_when(reading, e, former)}:* {_quote(reading, e)}" + (f" ({e['vorschrift']})" if e.get("vorschrift") else ""), ""]
        reason = by.get(e.get("begruendung_nr"))
        out += [f"*Amtliche Begründung:* {_quote(reading, reason)}" if reason else
                "*Amtliche Begründung:* nicht gefunden", ""]
        if e.get("bedeutung"):
            out += [f"*Bedeutung:* {e['bedeutung']}", ""]
        out += [f"*Zuerst in:* {_version(first.label)}, dort: {_quote(reading, e['erstmals'])}", "",
                f"*Prüfung:* {MARK[e.get('pruefung', 'offen')]}", ""]
    if steps:
        out += ["## Aus dem Verfahren", ""]
        for e in steps:
            out += [f"#### Nr. {e['nr']}", "", f"**{e['aussage']}**", "", _quote(reading, e), ""]

    out += ["## Nach Beteiligten", ""]
    parties: dict[str, list[dict]] = {}
    for e in positions:
        parties.setdefault(_party(e), []).append(e)
    for party in sorted(parties, key=str.casefold):
        out += [f"### {party}", ""]
        for e in sorted(parties[party], key=lambda e: (reading.date_of(e), e["nr"])):
            d = reading.document(e["kennung"])
            out += [f"#### Nr. {e['nr']}", "", f"**{STANCE[e['art']]}, {_day(reading.date_of(e))}: {e['aussage']}**", "",
                    f"{_quote(reading, e)} (Dokument [[{d.key}]]{', Anlage' if e.get('anlage') else ''})", ""]
            if e["sprecher_beleg"] == "register":
                out += ["*Der Text zeigt den Verfasser nicht; der Name steht in der Bezeichnung des Dokuments.*", ""]
            for c in compared.get(e["nr"], ()):
                label = names[reading.group(c, by)] + (", das Gesetz regelt das Gegenteil"
                                                       if c["ergebnis"] == "gegenlaeufig" else "") \
                    if e["art"] == "forderung" else FOLLOWED[c["ergebnis"]]
                linked = f" ({', '.join(_nr(n) for n in c['regelung_nrn'])})" if c["regelung_nrn"] else ""
                out += [f"*Ergebnis:* {label}{linked}. {c['aussage']}", ""]
            out += [f"*Prüfung:* {MARK[e.get('pruefung', 'offen')]}", ""]

    out += ["## Was nicht gefunden wurde", "",
            "Nicht gefunden heißt: Die Lesegänge fanden mit diesen Suchwörtern keine Stelle, die das beantwortet. Das "
            "Programm hat die Suche nicht wiederholt.", ""]
    missing = [e for e in by.values() if e["typ"] == "fehlen"]
    out += [f"- {e['aussage']} (gesucht: {e['gesucht']})" for e in missing] or ["Keine Lücke gemeldet."]
    return reading.hand_out("\n".join(out) + "\n", reading.rested(entries))


def _when(reading: Reading, e: dict, former: list) -> str:
    return f" in {_version(reading.document(e['kennung']).label)}" if e in former else ""


def bracketed(match, link) -> str:
    """Links side by side as one bracket, so a printed sentence reads on; inside a bracket of the text without one.
    ``link`` makes the text of one number."""
    links = ", ".join(link(int(number)) for number in LINK.findall(match[0]))
    before = match.string[match.string.rfind("\n", 0, match.start()) + 1:match.start()]
    return links if before.count("(") > before.count(")") else f"({links})"


def _links(match) -> str:
    return bracketed(match, _nr)


def allowed(text: str, entries) -> None:
    """Refuse a text of a session that sets quotes or marks of its own, or names an entry that is none."""
    if not text.startswith("# "):
        raise ReadingError("die Lesefassung beginnt mit ihrem Titel „# …“; die Angaben darüber setzt das Programm")
    if "[[" in text or marks.opens_mark(text) or QUOTING.search(text):
        raise ReadingError("die Lesefassung setzt Zitate nur als {{Nummer}} und enthält keine Anführungszeichen")
    given = {e["nr"]: e for e in entries if isinstance(e, dict) and type(e.get("nr")) is int} \
        if isinstance(entries, list) else {}
    for number in CITE.findall(text):
        if given.get(int(number), {}).get("typ") not in QUOTED:
            raise ReadingError(f"{{{{{number}}}}}: kein Eintrag mit Zitat")
    for number in LINK.findall(text):
        if given.get(int(number), {}).get("typ") not in QUOTED:
            raise ReadingError(f"{{{{nr {number}}}}}: kein Eintrag der Detailauswertung")
    if re.search(r"\{\{|\}\}", LINK.sub("", CITE.sub("", text))):
        raise ReadingError("eine Stelle {{…}} ist nicht lesbar")


# every sign that opens or closes a quote, also as a name of HTML; ' and ’ except inside a word
_SIGN = re.compile("[" + re.escape("".join(sorted(QUOTATION_MARKS | frozenset("‚‹›‘″「」『』")))) + r"]|(?<!\w)['’]|['’](?!\w)|&(?!amp;)#?\w+;|</?q\b")


def allowed_in_article(text: str, entries, spoken, before_text: str) -> None:
    """``allowed`` for a new version of an article (``lesung_ablage``): it keeps the quotation marks and the marks it
    had. New words in quotation marks are refused, also those of an entry: a quote is set with its number, so that it is
    locked and goes when its place is hidden. ``spoken``: the words in quotation marks in the text before,
    ``before_text``; a mark more than there (a pair across paragraphs, one alone, an unusual one) is refused too."""
    given = {e["nr"]: e for e in entries if isinstance(e, dict) and type(e.get("nr")) is int} \
        if isinstance(entries, list) else {}
    for number in [*CITE.findall(text), *LINK.findall(text)]:
        if given.get(int(number), {}).get("typ") not in QUOTED:
            raise ReadingError(f"Nummer {number}: kein Eintrag mit Zitat")
    if re.search(r"\{\{|\}\}", LINK.sub("", CITE.sub("", text))):
        raise ReadingError("eine Stelle {{…}} ist nicht lesbar")

    def flat(words: str) -> str:
        return re.sub(r"[\s\u00ad-]+", "", words).casefold()
    before = {flat(words) for words in spoken}
    more = Counter(_SIGN.findall(text)) - Counter(_SIGN.findall(before_text))
    across = re.sub(r"\n\s*\n", " ", text)        # a pair of marks may stand in two paragraphs
    before |= {flat(words) for words in flowtext.spoken(re.sub(r"\n\s*\n", " ", before_text))}
    if more or any(flat(words) not in before for words in (*flowtext.spoken(text), *flowtext.spoken(across))):
        raise ReadingError("neue Worte in Anführungszeichen; ein Zitat setzt du nur als eigenen Absatz „> {{Nummer}}“ "
                           "(auch ein Apostroph am Ende eines Worts zählt als Zeichen)")


def paragraphs(text: str) -> list[str]:
    return [b.strip("\n").rstrip() for b in re.split(r"\n[ \t]*\n", text.replace("\r\n", "\n")) if b.strip()]


def lesefassung(reading: Reading, entries, text: str, *, stand: str, tools: str) -> str:
    """The text of a session with its places filled: ``{{12}}`` becomes the verified quote of entry 12 and
    ``{{nr 12}}`` a link to it in the detailed report. A mark or quotation marks the session wrote itself are
    refused; the facts at the head and what the report must say of its limits are added here."""
    _is_day(stand)          # what is wrong with the call itself is said before anything of the texts is known
    allowed(text, entries)
    by = _checked(reading, entries)
    done = CITE.sub(lambda m: _quote(reading, by[int(m[1])]), LINKS.sub(_links, text))   # brackets of the text only
    done = "\n".join([*_facts(stand, tools, "lesefassung", by), done.rstrip(), "", "## Was geprüft ist und was nicht", "",
                      *_limits(reading, by)]) + "\n"
    return reading.hand_out(done, reading.rested(entries))
