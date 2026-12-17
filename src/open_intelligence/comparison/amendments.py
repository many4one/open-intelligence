"""Amending instructions (Änderungen) of amending Artikel, and the amended provisions
(geänderte Vorschriften, e.g. "BGB § 356b") they target. Terms as in CONTEXT.md.

Format-specific parsing of the instruction language of German Mantelgesetze, labelled as
such; no model:

- An instruction is a top-level number ("3.") outside quotation marks („…“), counted 1, 2, 3 …
  within its Artikel; numbered lists inside quoted new text are not instructions. Page headers
  between the number and its text are skipped.
- Its target is read from its head (the text up to the first colon or full stop outside
  quotes): the inserted § for "Nach § 356b wird der folgende § 356c eingefügt", every § of
  "In den §§ 491 und 492 …", an Artikel of a law that is itself divided into Artikel (EGBGB),
  split by the §§ its lettered sub-items name, or an Anlage. Instructions on the table of
  contents, headings or without a recognisable target go to "Sonstige Änderungen" of their
  law: nothing is dropped or guessed.
- The amended law is named by the Artikel title ("Änderung des Bürgerlichen Gesetzbuchs");
  ``ABBREVIATIONS`` is a maintained table of common German law abbreviations (knowledge
  about law names, not about any document), extended as needed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import re

from open_intelligence.comparison import structure as structure_mod

VERSION = "amendments-v1"

# (pattern on the law's name, as in an Artikel title or a citation, nominative name, abbreviation)
ABBREVIATIONS = [
    (r"einführungsgesetz(?:es)? zum bürgerlichen gesetzbuche?s?", "Einführungsgesetz zum Bürgerlichen Gesetzbuche", "EGBGB"),
    (r"bürgerlichen? gesetzbuch(?:e?s)?", "Bürgerliches Gesetzbuch", "BGB"),
    (r"handelsgesetzbuch(?:e?s)?", "Handelsgesetzbuch", "HGB"),
    (r"kapitalanlagegesetzbuch(?:e?s)?", "Kapitalanlagegesetzbuch", "KAGB"),
    (r"kreditwesengesetz(?:es)?", "Kreditwesengesetz", "KWG"),
    (r"versicherungsvertragsgesetz(?:es)?", "Versicherungsvertragsgesetz", "VVG"),
    (r"versicherungsaufsichtsgesetz(?:es)?", "Versicherungsaufsichtsgesetz", "VAG"),
    (r"zahlungsdiensteaufsichtsgesetz(?:es)?", "Zahlungsdiensteaufsichtsgesetz", "ZAG"),
    (r"wertpapierhandelsgesetz(?:es)?", "Wertpapierhandelsgesetz", "WpHG"),
    (r"wertpapierinstitutsgesetz(?:es)?", "Wertpapierinstitutsgesetz", "WpIG"),
    (r"börsengesetz(?:es)?", "Börsengesetz", "BörsG"),
    (r"geldwäschegesetz(?:es)?", "Geldwäschegesetz", "GwG"),
    (r"finanzdienstleistungsaufsichtsgesetz(?:es)?", "Finanzdienstleistungsaufsichtsgesetz", "FinDAG"),
    (r"einkommensteuergesetz(?:es)?", "Einkommensteuergesetz", "EStG"),
    (r"körperschaftsteuergesetz(?:es)?", "Körperschaftsteuergesetz", "KStG"),
    (r"gewerbesteuergesetz(?:es)?", "Gewerbesteuergesetz", "GewStG"),
    (r"umsatzsteuergesetz(?:es)?", "Umsatzsteuergesetz", "UStG"),
    (r"investmentsteuergesetz(?:es)?", "Investmentsteuergesetz", "InvStG"),
    (r"abgabenordnung", "Abgabenordnung", "AO"),
    (r"altersvorsorgeverträge-zertifizierungsgesetz(?:es)?", "Altersvorsorgeverträge-Zertifizierungsgesetz", "AltZertG"),
    (r"betriebsrentengesetz(?:es)?", "Betriebsrentengesetz", "BetrAVG"),
    (r"energiewirtschaftsgesetz(?:es)?", "Energiewirtschaftsgesetz", "EnWG"),
    (r"erneuerbare-energien-gesetz(?:es)?", "Erneuerbare-Energien-Gesetz", "EEG"),
    (r"gewerbeordnung", "Gewerbeordnung", "GewO"),
    (r"preisangabenverordnung", "Preisangabenverordnung", "PAngV"),
    (r"unterlassungsklagengesetz(?:es)?", "Unterlassungsklagengesetz", "UKlaG"),
    (r"gesetz(?:es)? gegen den unlauteren wettbewerb", "Gesetz gegen den unlauteren Wettbewerb", "UWG"),
    (r"bundesdatenschutzgesetz(?:es)?", "Bundesdatenschutzgesetz", "BDSG"),
    (r"gesetz(?:es)? gegen wettbewerbsbeschränkungen", "Gesetz gegen Wettbewerbsbeschränkungen", "GWB"),
    (r"zivilprozessordnung", "Zivilprozessordnung", "ZPO"),
    (r"insolvenzordnung", "Insolvenzordnung", "InsO"),
    (r"aktiengesetz(?:es)?", "Aktiengesetz", "AktG"),
    (r"spruchverfahrensgesetz(?:es)?", "Spruchverfahrensgesetz", "SpruchG"),
    (r"börsenzulassungs-verordnung", "Börsenzulassungs-Verordnung", "BörsZulV"),
    (r"gesetz(?:es)? über elektronische wertpapiere", "Gesetz über elektronische Wertpapiere", "eWpG"),
    (r"vermögensanlagengesetz(?:es)?", "Vermögensanlagengesetz", "VermAnlG"),
    (r"wertpapierprospektgesetz(?:es)?", "Wertpapierprospektgesetz", "WpPG"),
    (r"wertpapiererwerbs- und übernahmegesetz(?:es)?", "Wertpapiererwerbs- und Übernahmegesetz", "WpÜG"),
    (r"kryptomärkteaufsichtsgesetz(?:es)?", "Kryptomärkteaufsichtsgesetz", "KMAG"),
    (r"pfandbriefgesetz(?:es)?", "Pfandbriefgesetz", "PfandBG"),
    (r"sanierungs- und abwicklungsgesetz(?:es)?", "Sanierungs- und Abwicklungsgesetz", "SAG"),
    (r"wirtschaftsprüferordnung", "Wirtschaftsprüferordnung", "WPO"),
    (r"finanzverwaltungsgesetz(?:es)?", "Finanzverwaltungsgesetz", "FVG"),
    (r"wertpapierdienstleistungs-verhaltens- und organisationsverordnung",
     "Wertpapierdienstleistungs-Verhaltens- und -Organisationsverordnung", "WpDVerOV"),
    (r"(?:fünften? )?vermögensbildungsgesetz(?:es)?", "Fünftes Vermögensbildungsgesetz", "5. VermBG"),
    (r"mindeststeuergesetz(?:es)?", "Mindeststeuergesetz", "MinStG"),
    (r"außensteuergesetz(?:es)?", "Außensteuergesetz", "AStG"),
    (r"einführungsgesetz(?:es)? zur abgabenordnung", "Einführungsgesetz zur Abgabenordnung", "EGAO"),
    (r"einführungsgesetz(?:es)? zum handelsgesetzbuche?s?", "Einführungsgesetz zum Handelsgesetzbuch", "EGHGB"),
    (r"einführungsgesetz(?:es)? zum aktiengesetz(?:es)?", "Einführungsgesetz zum Aktiengesetz", "EGAktG"),
    (r"gesetz(?:es)? betreffend die gesellschaften mit beschränkter haftung",
     "Gesetz betreffend die Gesellschaften mit beschränkter Haftung", "GmbHG"),
    (r"genossenschaftsgesetz(?:es)?", "Genossenschaftsgesetz", "GenG"),
    (r"publizitätsgesetz(?:es)?", "Publizitätsgesetz", "PublG"),
    (r"lieferkettensorgfaltspflichtengesetz(?:es)?", "Lieferkettensorgfaltspflichtengesetz", "LkSG"),
    (r"bundeshaushaltsordnung", "Bundeshaushaltsordnung", "BHO"),
    (r"telekommunikationsgesetz(?:es)?", "Telekommunikationsgesetz", "TKG"),
    (r"stabilisierungsfondsgesetz(?:es)?", "Stabilisierungsfondsgesetz", "StFG"),
    (r"justizverwaltungskostengesetz(?:es)?", "Justizverwaltungskostengesetz", "JVKostG"),
    (r"vertrauensdienstegesetz(?:es)?", "Vertrauensdienstegesetz", "VDG"),
    (r"onlinezugangsgesetz(?:es)?", "Onlinezugangsgesetz", "OZG"),
    (r"personalausweisgesetz(?:es)?", "Personalausweisgesetz", "PAuswG"),
    (r"passgesetz(?:es)?", "Passgesetz", "PassG"),
    (r"personenstandsgesetz(?:es)?", "Personenstandsgesetz", "PStG"),
]

_TITLE = re.compile(r"(?:Weitere |Folge)?[Ää]nderung(?:en)? (?:des|der) (.+)$")
# An instruction number; a page number can end up in front of it ("- 33 1.").
_NUMBER = re.compile(r"(?m)^[ \t\f]*(?:[-–][ \t]*\d+(?:[ \t]*[-–])?[ \t]+)?(\d+)([a-z]?)\.(?:[ \t]*$|[ \t]+(?=\S))")
# At a page start the extraction can glue the page number to the instruction number without a
# space ("\f-56." is page "- 5 -" and instruction 6.). Read only where it continues the counting.
_GLUED = re.compile(r"(?m)^\f[ \t]*[-–](\d+)\.[ \t]*$")
_NOTE = re.compile(r"\s*\[[^\]]*\]\s*$")
# The head of an instruction whose number the extraction lost: a paragraph after a closed quote.
_UNNUMBERED = re.compile(r"(?:“\.?|”\.?)[ \t]*\n[ \t]*\n[ \t]*(?=(?:§§?[ \t]*\d|Nach §|Vor §|In §|In den §§|Dem §|Die §§)[^\n]*"
                         r"\b(?:wird|werden)\b)")
_SUB = re.compile(r"(?m)^[ \t]*([a-z])\)[ \t]*$")
_REFERENCE = re.compile(r"(§§?)[ \t]*(\d+[a-z]?(?:[ \t]*(?:,|und|bis)[ \t]*\d+[a-z]?)*)|\bArtikel[ \t]+(\d+[a-z]?)"
                        r"|\bAnlagen?[ \t]+(\d+[a-z]?)")
_INSERTED = re.compile(r"(?:wird|werden)\s+(?:der|die)\s+folgenden?\s+(?:(§§?)|Artikel|Anlagen?)\s*"
                       r"(\d+[a-z]?(?:\s*(?:,|und)\s*\d+[a-z]?)*)\s+eingefügt")
_ELSEWHERE = re.compile(r"(?:Die|In der) (?:Inhaltsübersicht|Überschrift)|Die Angabe zu|Die Gliederung")
_HEADER = re.compile(r"[ \t]*(?:Drucksache \d+/\d+|Deutscher Bundestag[^\n]*|[-–][ \t]*\d+(?:[ \t]*[-–])?|Seite \d+(?: von \d+)?"
                     r"|Bearbeitungsstand:[^\n]*|Vorabfassung[^\n]*"
                     r"|Bundesgesetzblatt Jahrgang \d{4} Teil I{1,2} Nr\. \d+, ausgegeben zu Bonn am [^\n]*)[ \t]*")


@dataclass(frozen=True)
class Instruction:
    article: str | None   # Artikel of the bill
    number: str           # instruction number within the Artikel
    sub: str | None       # lettered sub-item, where an Artikel of the amended law is split by its §§
    law: str              # amended law, nominative
    abbreviation: str | None
    kind: str             # "§", "Artikel §", "Artikel", "Anlage" or "sonstige"
    target: str | None    # "356b", "247 § 6", "247", "4"; None for "sonstige"
    head: str
    start: int
    end: int
    number_inferred: bool = False  # the extracted text lost the number; inferred between its neighbours
    head_moved: bool = False       # the number stood ahead of its head; the head is the next one in order
    moved_from: tuple[int, int] | None = None  # where the moved number stands in the extracted text

    @property
    def law_key(self) -> str:
        return self.abbreviation or self.law

    @property
    def unit_key(self) -> str:
        return f"{self.law_key}|{_target_label(self.kind, self.target)}"


@dataclass
class Unit:
    key: str
    label: str
    law_key: str
    kind: str
    target: str | None
    instructions: list[Instruction] = field(default_factory=list)


def _target_label(kind: str, target: str | None) -> str:
    return {"§": f"§ {target}", "Artikel §": f"Artikel {target}", "Artikel": f"Artikel {target}",
            "Anlage": f"Anlage {target}"}.get(kind, "sonstige")


def law_of(title: str) -> tuple[str, str | None] | None:
    """(nominative name, abbreviation or None) of the law an amending Artikel title names."""
    # A note after the title ("[1.1.2027]", "[TnV]": planned entry into force) is not part of the name.
    match = _TITLE.match(_NOTE.sub("", " ".join(title.split())))
    if not match:
        return None
    named = re.sub(r"\b(und|oder) -(?=\w)", r"\1 ", match.group(1))  # "Verhaltens- und -Organisations…"
    for pattern, nominative, abbreviation in ABBREVIATIONS:
        if re.fullmatch(pattern, named, re.IGNORECASE):
            return nominative, abbreviation
    # the genitive is on the word that names the kind of law: the first one, or the last of
    # coordinated words ("des Gesetzes für …", "des Sanierungs- und Abwicklungsgesetzes")
    words = named.split(" ")
    for index, word in enumerate(words):
        if word.endswith("-") or (index and words[index - 1].endswith("-") and word in ("und", "oder", "sowie")):
            continue
        words[index] = re.sub(r"(gesetz|Gesetz)es$", r"\1", re.sub(r"(gesetzbuch)e?s$", r"\1", word))
        break
    return " ".join(words), None


def _quoted(text: str) -> list[bool]:
    """Per character: inside German quotation marks („…“, ‚…‘)."""
    inside, depth = [], 0
    for char in text:
        if char in "„‚":
            depth += 1
        inside.append(depth > 0)
        if char in "“‘" and depth:
            depth -= 1
    return inside


def _head(text: str, start: int, end: int, quoted: list[bool]) -> str:
    """The instruction's head: after the number (and page headers), up to the first colon or
    full stop at a line end, outside quotes."""
    lines, position = [], start
    for line in text[start:end].split("\n"):
        stripped = line.replace("\f", "").strip()
        if not lines and (not stripped or _HEADER.fullmatch(stripped)):
            position += len(line) + 1
            continue
        lines.append(line)
        if len(" ".join(lines)) > 700:
            break
    head = "\n".join(lines)
    for index, char in enumerate(head):
        absolute = position + index
        if absolute < len(quoted) and quoted[absolute]:
            continue
        if char == ":" or (char == "." and head[index + 1:index + 2] in ("\n", "")):
            return " ".join(head[:index + 1].split())
    return " ".join(head.split())[:300]


def _unquoted(head: str) -> str:
    """The head without quoted text, and without the amended law's date and last amendment
    ("vom 16. Juli 2007 (BGBl. …), das zuletzt durch Artikel 2 … geändert worden ist,")."""
    return _LAST_AMENDED.sub(" ", re.sub(r"„[^“]*“", "„…“", head))


def _numbers(group: str) -> list[str]:
    from open_intelligence.comparison.references import _numbers as numbers
    return numbers(group)


def is_elsewhere(head: str) -> bool:
    """Whether an instruction head is about the table of contents, a heading or the outline."""
    return bool(_ELSEWHERE.match(re.sub(r"^[a-z]{1,2}\)\s*", "", _unquoted(head))))


def _targets(head: str) -> list[tuple[str, str | None]]:
    """(kind, target) pairs an instruction head names."""
    plain = re.sub(r"^[a-z]{1,2}\)\s*", "", _unquoted(head))  # "b) In der Inhaltsübersicht …"
    if _ELSEWHERE.match(plain):
        return [("sonstige", None)]
    inserted = _INSERTED.search(plain)
    if inserted:
        kind = "§" if inserted.group(1) else ("Anlage" if "Anlage" in inserted.group(0) else "Artikel")
        return [(kind, n) for n in _numbers(inserted.group(2))]
    reference = _REFERENCE.search(plain)
    if not reference:
        return [("sonstige", None)]
    if reference.group(1):
        return [("§", n) for n in _numbers(reference.group(2))]
    if reference.group(3):
        return [("Artikel", reference.group(3))]
    return [("Anlage", reference.group(4))]


def read(text: str, parsed: structure_mod.Structure | None = None) -> list[Instruction]:
    """The amending instructions of every amending Artikel of a version (``parsed``: its structure,
    if already read)."""
    found = []
    for article in (parsed or structure_mod.parse(text)).articles:
        if not article.amending:
            continue
        law = law_of(article.title)
        if law is None:
            continue
        name, abbreviation = law
        # quotes never run across an Artikel: counted from its start (a „ left open before it is ignored)
        quoted = [False] * article.start + _quoted(text[article.start:article.end])
        numbers, last = [], 0
        candidates = sorted([(m.start(), m.group(1), m.group(2), m.end(), False)
                             for m in _NUMBER.finditer(text, article.start, article.end)]
                            + [(m.start(1), m.group(1), "", m.end(), True)
                               for m in _GLUED.finditer(text, article.start, article.end)])
        for start, digits, letter, end, glued in candidates:
            if quoted[start]:
                continue
            if glued:
                expected = str(last + 1)
                if not (len(digits) > len(expected) and digits.endswith(expected) and _is_head(text, end)):
                    continue
                start, digits = start + len(digits) - len(expected), expected  # the page number stays outside
            value = int(digits)
            # 1, 2, 3 … and inserted numbers such as "9a." after "9."
            if value == last + 1 or (letter and numbers and value == last):
                numbers.append((start, digits + letter, end, False))
                last = value
            elif value == last + 2 and numbers and not letter and _is_head(text, end):
                # The extraction lost number last + 1 (e.g. moved it into a quoted list). Its instruction is
                # the unnumbered head after a closed quote in between, if there is exactly one.
                lost = [m.end() for m in _UNNUMBERED.finditer(text, numbers[-1][2], start)
                        if not quoted[m.end()]]
                if len(lost) == 1:
                    numbers.append((lost[0], str(last + 1), lost[0], True))
                numbers.append((start, digits, end, False))
                last = value
            elif last + 3 <= value <= last + 6 and numbers and not letter and _is_head(text, end):
                # The extraction moved several numbers into the quoted new text of the instruction before
                # (BR-Drs. 206/26: "… gleich,\n\n2.\n\n3.\n\n1.\n\n…“"). Bridged only on that evidence:
                # every missing number stands inside a quote in between. Their instructions are the
                # unnumbered own heads in between, if there are exactly as many.
                missing = set(range(last + 1, value))
                # a moved number has no text of its own: the next line is another bare number
                moved = {int(m.group(1)) for m in _NUMBER.finditer(text, numbers[-1][2], start)
                         if quoted[m.start()] and not m.group(2)
                         and re.match(r"\s*\d+[a-z]?\.[ \t]*\n", text[m.end():m.end() + 40])}
                if not missing <= moved:
                    continue
                # the own heads in between, not the head of the instruction before
                heads = [h for h in _own_heads(text, numbers[-1][2], start, quoted)
                         if text[numbers[-1][2]:h].strip()]
                if len(heads) == len(missing):
                    numbers += [(head, str(number), head, True) for head, number in zip(heads, sorted(missing))]
                numbers.append((start, digits, end, False))
                last = value
        if not numbers:  # one unnumbered instruction, after "… wird wie folgt geändert:" or in the first sentence
            single = _single(text, article, quoted)
            if single:
                numbers = [(*single, False)]
        numbers = _move_heads(text, numbers, quoted, article.end)
        # An Artikel that amends one § only names it once: "§ 5 wird wie folgt geändert: 1. Absatz 1 …".
        paragraph = next((m.group(1) for m in _PARAGRAPH_HEAD.finditer(text, article.start, numbers[0][0])
                          if not quoted[m.start()]), None) if numbers else None
        previous = None
        for index, (start, number, body_start, inferred, moved, moved_from) in enumerate(numbers):
            end = numbers[index + 1][0] if index + 1 < len(numbers) else article.end
            head = _head(text, body_start, end, quoted)
            targets = _targets(head)
            if targets == [("sonstige", None)] and _RELATIVE_HEAD.match(re.sub(r"^[a-z]{1,2}\)\s*", "", _unquoted(head))):
                # "Absatz 1a Satz 2 wird …" names no §: the § of the Artikel, else of the instruction before
                if paragraph or previous:
                    targets = [("§", paragraph or previous)]
            previous = targets[0][1] if len(targets) == 1 and targets[0][0] == "§" else None
            if targets == [("Artikel", targets[0][1])]:
                found += _split_artikel(text, article.number, number, name, abbreviation, targets[0][1], head,
                                        start, end, quoted)
                continue
            for kind, target in targets:
                found.append(Instruction(article.number, number, None, name, abbreviation, kind, target, head,
                                         start, end, inferred, moved, moved_from))
    return found


# The first words of an instruction's own head: it names what it changes.
_OWN_HEAD = re.compile(r"(?:§§?[ \t]*\d|Nach (?:§|der Angabe|Abschnitt|Artikel|Teil|Kapitel|Anlage)|Vor (?:§|Abschnitt)"
                       r"|In (?:§|den §§|der Inhaltsübersicht|der Anlage|Abschnitt|Artikel|Anlage)|De[mn] §"
                       r"|Die (?:§§|Inhaltsübersicht|Anlage|Überschrift|Gliederung)|Der Anhang"
                       r"|(?:Anlage|Artikel|Abschnitt|Teil|Kapitel)[ \t]+\d)")
# A sub-item letter alone on the last line before a number (a page number can be glued to it).
_DANGLING = re.compile(r"(?m)^[ \t\f]*(?:[-–][ \t]*\d+(?:[ \t]*[-–])?[ \t]*)?[a-z]{1,2}\)[ \t]*\n\s*\Z")
# A sub-item after the first ("b)", "c)", "bb)"): an instruction's own sub-items start with "a)".
_LATER_SUB_ITEM = re.compile(r"(?:[b-z]|([b-z])\1)\)")
# The first words of a sub-item's text, which names no § of its own.
_RELATIVE = re.compile(r"(?:In (?:den )?(?:Absatz|Absätzen|Satz|Sätzen|Nummer|Nummern|Buchstabe|Buchstaben)\b"
                       r"|(?:Absatz|Satz|Nummer|Buchstabe)[ \t]+\d|Die (?:Absätze|Sätze|Nummern|Angabe|Wörter)\b"
                       r"|(?:Der|Die) bisherigen? |[a-z]{1,2}\)(?:\s|$))")


def _first_line(text: str, start: int, stop: int) -> str:
    """The first line with text between start and stop, page headers skipped."""
    for line in text[start:stop].split("\n"):
        stripped = line.replace("\f", "").strip()
        if stripped and not _HEADER.fullmatch(stripped):
            return stripped
    return ""


def _own_heads(text: str, start: int, stop: int, quoted: list[bool]) -> list[int]:
    """Starts of paragraphs outside quotes that begin an instruction's own head."""
    found = []
    for match in re.finditer(r"\n[ \t\f]*\n[ \t]*(?=\S)", text[start:stop]):
        position = start + match.end()
        if quoted[position] or not _OWN_HEAD.match(text, position):
            continue
        if re.search(r"\b(?:wird|werden)\b", " ".join(text[position:position + 400].split())):
            found.append(position)
    return found


def _ahead_of_sub_items(text: str, position: int) -> bool:
    """Whether the last line before a number (page headers skipped) is a lone sub-item letter or
    a head ending with a colon: the sub-items after the number belong to the instruction before."""
    for line in reversed(text[max(0, position - 400):position].split("\n")):
        stripped = line.replace("\f", "").strip()
        if not stripped or _HEADER.fullmatch(stripped):
            continue
        return bool(_DANGLING.fullmatch(stripped + "\n") or stripped.endswith(":"))
    return False


def _move_heads(text: str, numbers: list, quoted: list[bool], end: int) -> list:
    """Numbers that the extraction put ahead of their heads: before the last sub-item of the
    instruction before ("c) 2. In Absatz 3 … § 22 …") or in a row ("4. 5. § 246 … § 261 …").
    Such numbers get the next own heads in order; the sub-item text before them stays with the
    instruction before. Where there are not enough own heads, nothing is moved."""
    def stop(index):
        return numbers[index + 1][0] if index + 1 < len(numbers) else end

    result = [(*n, False, None) for n in numbers]
    if len(numbers) < 2:  # one unnumbered instruction: its sub-items are not out of place
        return result
    index = 0
    while index < len(numbers):
        first = _first_line(text, numbers[index][2], stop(index))
        # out of place: nothing before the next number, or a sub-item's text after a lone sub-item
        # letter ("c)", "-5e)") or after a head that announces sub-items ("… wird wie folgt geändert:")
        if first and not (_RELATIVE.match(first) and (_ahead_of_sub_items(text, numbers[index][0])
                                                       or _LATER_SUB_ITEM.match(first))):
            index += 1
            continue
        run = [index]
        while not _first_line(text, numbers[run[-1]][2], stop(run[-1])) and run[-1] + 1 < len(numbers):
            run.append(run[-1] + 1)
        heads = _own_heads(text, numbers[run[-1]][2], stop(run[-1]), quoted)
        if len(heads) >= len(run):
            for position, member in zip(heads, run):
                old_start, number, old_body, inferred = numbers[member]
                result[member] = (position, number, position, inferred, True, (old_start, old_body))
        index = run[-1] + 1
    return result


def _is_head(text: str, start: int) -> bool:
    """Whether the text after a number reads like an instruction ("§ 8 wird gestrichen.")."""
    return bool(re.search(r"\b(?:wird|werden)\b", " ".join(text[start:start + 400].split())))


_AS_FOLLOWS = re.compile(r"wird\s+wie\s+folgt\s+geändert:")
_PARAGRAPH_HEAD = re.compile(r"(?m)^[ \t\f]*§[ \t]*(\d+[a-z]?)[ \t]+wird[ \t]+wie[ \t]+folgt[ \t]+geändert:")
# The head of an instruction that names no § of its own, only a part of one.
_RELATIVE_HEAD = re.compile(r"(?:In\s+(?:den\s+)?)?(?:Absatz|Absätze|Satz|Sätze)\b")
_LAST_AMENDED = re.compile(r"\([^()]*\)|,\s*(?:das|die|der)\s+zuletzt\s+durch\s.*?geändert\s+worden\s+ist,|"
                           r"\s+vom\s+\d{1,2}\.\s+\w+\s+\d{4}", re.S)


def _single(text: str, article, quoted: list[bool]):
    """(start, "1", body start) of the single unnumbered instruction of an amending Artikel."""
    title_end = text.find("\n", text.find("\n", article.start) + 1) + 1  # after "Artikel N" and its title
    follows = next((m for m in _AS_FOLLOWS.finditer(text, title_end, article.end) if not quoted[m.start()]), None)
    if follows:
        return (follows.end(), "1", follows.end())
    return (title_end, "1", title_end) if title_end < article.end else None


def _split_artikel(text, bill_article, number, name, abbreviation, artikel, head, start, end, quoted):
    """An instruction on an Artikel of a law divided into Artikel (EGBGB): one entry per
    lettered sub-item, as "Artikel 247 § 6" when the sub-item names a §, else "Artikel 247"."""
    subs = [m for m in _SUB.finditer(text, start, end) if not quoted[m.start()]]
    if not subs:
        return [Instruction(bill_article, number, None, name, abbreviation, "Artikel", artikel, head, start, end)]
    entries = []
    for index, sub in enumerate(subs):
        sub_end = subs[index + 1].start() if index + 1 < len(subs) else end
        sub_head = _head(text, sub.end() + 1, sub_end, quoted)
        reference = re.match(r"(?:In\s+)?§[ \t]*(\d+[a-z]?)", _unquoted(sub_head))
        if reference:
            entries.append(Instruction(bill_article, number, sub.group(1), name, abbreviation, "Artikel §",
                                       f"{artikel} § {reference.group(1)}", sub_head, sub.start(), sub_end))
        else:
            entries.append(Instruction(bill_article, number, sub.group(1), name, abbreviation, "Artikel", artikel,
                                       sub_head, sub.start(), sub_end))
    return entries


def units(instructions: list[Instruction]) -> list[Unit]:
    """Amended provisions in order of first appearance, each with its instructions."""
    found: dict[str, Unit] = {}
    for instruction in instructions:
        key = instruction.unit_key
        if key not in found:
            label = (f"{instruction.law_key}: Sonstige Änderungen" if instruction.kind == "sonstige"
                     else f"{instruction.law_key} {_target_label(instruction.kind, instruction.target)}")
            found[key] = Unit(key, label, instruction.law_key, instruction.kind, instruction.target)
        found[key].instructions.append(instruction)
    return list(found.values())


def read_body(body: str, name: str, abbreviation: str | None, article: str | None = None) -> list[Instruction]:
    """Instructions in a quoted passage that a Maßgabe inserts or substitutes ("3. § 31 wird
    gestrichen. 4. Nach § 37 wird …"): numbered from wherever the passage starts, or one
    unnumbered instruction. Offsets are relative to ``body``."""
    quoted = _quoted(body)
    numbers, last = [], None
    for match in _NUMBER.finditer(body):
        if quoted[match.start()]:
            continue
        value = int(match.group(1))
        if last is None or value == last + 1 or (match.group(2) and value == last):
            numbers.append((match.start(), match.group(1) + match.group(2), match.end()))
            last = value
    if not numbers:
        numbers = [(0, "1", 0)]
    found = []
    for index, (start, number, body_start) in enumerate(numbers):
        end = numbers[index + 1][0] if index + 1 < len(numbers) else len(body)
        head = _head(body, body_start, end, quoted)
        for kind, target in _targets(head):
            found.append(Instruction(article, number, None, name, abbreviation, kind, target, head, start, end))
    return found
