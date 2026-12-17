"""Structure of one version (Fassung) of a German law: Artikel, Vorschriften and Begründung.

Format-specific parsing of German statute texts as Bundestag and Bundesrat printed matter
gives them (after PDF text extraction), labelled as such: no model, no document-specific
rules. Terms as in CONTEXT.md.

- A **Vorschrift** is a § inside an Artikel (or inside a law without Artikel). Its heading is
  a line holding only ``§ 12`` (also ``§12``, ``§ 5a``), followed by its title. A line that
  starts with ``§ 28 Absatz 4 …`` is a reference in running text, not a heading.
- **Tables of contents** (``Inhaltsübersicht``) repeat the headings. A table ends where the
  numbering starts again (``§ 87`` then ``§ 1``); its entries are skipped. A run of Artikel
  headings with nothing but their titles, after which the numbering starts again, is a table
  too, also when the extraction lost the ``Inhaltsübersicht`` line.
- An **amending Artikel** (title ``Änderung …`` or "wird wie folgt geändert" at its start)
  changes another law; it stays one block. Its §§ belong to the amended law.
- The **law text** ends at a line holding only ``Begründung``. The Begründung is split at
  ``Zu Artikel …`` and ``Zu § …`` headings and ends before attached statements (Nationaler
  Normenkontrollrat, Bundesrat, Gegenäußerung).

Offsets are character offsets into the text as compared; ``as_dict`` adds UTF-8 byte offsets.
"""

from __future__ import annotations

from dataclasses import dataclass
import re

from open_intelligence.documents import reuse

VERSION = "structure-v1"

_ARTICLE = re.compile(r"(?m)^[ \t]*Artikel[ \t]+(\d+[a-z]?)[ \t]*$")
# A page number can end up in front of the heading ("- 16 § 15" in extracted text).
_PROVISION = re.compile(r"(?m)^[ \t]*(?:[-–][ \t]*\d+(?:[ \t]*[-–])?[ \t]*)?(?P<head>§[ \t]*(\d+[a-z]?))[ \t]*$")
# Annexes (Anlagen) follow the last § of a law: "Anlage 3 (zu § 23 Absatz 1)", the reference
# also on the next line, or "Anlage (zu § 5)" for a single one. A bare "Anlage" line is a
# wrapped title or a table cell unless a "(zu …)" follows.
_ANNEX = re.compile(r"(?m)^[ \t]*(?:[-–][ \t]*\d+(?:[ \t]*[-–])?[ \t]*)?Anlage(?:[ \t]+(\d+[a-z]?))?"
                    r"(?:[ \t]+(\(zu [^)\n]*\)))?[ \t]*$")
_ANNEX_REFERENCE = re.compile(r"[ \t]*\(zu [^)\n]*\)[ \t]*")
# Headings of the law's divisions between two §§ belong to neither.
_DIVISION = re.compile(r"(?m)^[ \t]*(?:[-–][ \t]*\d+(?:[ \t]*[-–])?[ \t]*)?"
                       r"(?:Teil|Kapitel|Abschnitt|Unterabschnitt|Titel)[ \t]+\d+[a-z]?[ \t]*$")
_TOC = re.compile(r"(?m)^[ \t]*Inhaltsübersicht[ \t]*$")
# Longest distance between two entries of a table of Artikel (heading and title only).
_TOC_ENTRY = 300
_BEGRUENDUNG = re.compile(r"(?m)^[ \t]*Begründung[ \t]*$")
_EXPLANATION = re.compile(r"(?m)^[ \t]*Zu (?:Artikel[ \t]+(\d+[a-z]?)|§[ \t]*(\d+[a-z]?))\b[^\n]*$")
_ATTACHMENT = re.compile(r"(?m)^[ \t]*(?:Stellungnahme des Nationalen Normenkontrollrates|Stellungnahme des "
                         r"Bundesrates|Gegenäußerung der Bundesregierung)\b")
_AMENDING_TITLE = re.compile(r"^(?:Weitere |Folge)?[Ää]nderung")
_AMENDING_TEXT = re.compile(r"\b(?:wird|werden) wie folgt geändert\b")
# A heading's title never starts like a reference continued from the line before.
_NOT_A_TITLE = re.compile(r"^(?:Absatz|Abs\.|Satz|Nummer|Nr\.|Buchstabe|und|oder|bis|sowie|in|der|des|gilt)\b"
                          r"|^[a-zäöü0-9(„\"]")


@dataclass(frozen=True)
class Provision:
    """A Vorschrift (``kind`` "vorschrift", number "12") or an annex of the law (``kind``
    "anlage", number "Anlage 3"); both are units whose history is followed."""
    article: str | None
    number: str
    title: str
    start: int
    end: int
    kind: str = "vorschrift"


@dataclass(frozen=True)
class Article:
    number: str | None
    title: str
    start: int
    end: int
    amending: bool
    provisions: tuple[Provision, ...]
    annexes: tuple[Provision, ...] = ()


@dataclass(frozen=True)
class Explanation:
    """A section of the Begründung: for an Artikel (``number`` None) or for one of its §§."""
    article: str | None
    number: str | None
    heading: str
    start: int
    end: int


@dataclass(frozen=True)
class Structure:
    articles: tuple[Article, ...]
    explanations: tuple[Explanation, ...]
    law_end: int

    def provisions(self) -> list[Provision]:
        return [p for a in self.articles for p in a.provisions]

    def units(self) -> list[Provision]:
        """Vorschriften and annexes, in text order per Artikel."""
        return [u for a in self.articles for u in (*a.provisions, *a.annexes)]

    def as_dict(self, text: str) -> dict:
        def span(item) -> dict:
            return {"start": item.start, "end": item.end, "byte_start": reuse.byte_offset(text, item.start),
                    "byte_end": reuse.byte_offset(text, item.end)}
        return {"method": VERSION, "law_end": self.law_end,
                "articles": [{"number": a.number, "title": a.title, "amending": a.amending, **span(a),
                              "provisions": [{"article": p.article, "number": p.number, "title": p.title, **span(p)}
                                             for p in a.provisions],
                              "annexes": [{"article": p.article, "number": p.number, "title": p.title, **span(p)}
                                          for p in a.annexes]} for a in self.articles],
                "explanations": [{"article": e.article, "number": e.number, "heading": e.heading, **span(e)}
                                 for e in self.explanations]}


def _key(number: str) -> tuple[int, str]:
    match = re.fullmatch(r"(\d+)([a-z]?)", number)
    return (int(match.group(1)), match.group(2))


# A title line is unfinished when it ends in a hyphen, comma, article or preposition, or in an
# inflected adjective after an article ("für einen unvollständigen" / "Funktionsnachweis").
_TITLE_CONTINUES = re.compile(r"(?:[-,;]|\b(?:und|zur|zum|der|des|die|für|über|von|sowie|im|in|mit|bei|auf|an)"
                              r"|\b(?:einen|einer|eines|einem|der|die|das|dem|den)(?: \w+)? \w+en)$")


def _title(text: str, after: int) -> str | None:
    """The heading's title: the next non-empty line, continued while it is visibly unfinished
    (hyphen, comma, trailing article or preposition), or None when it reads as running text."""
    title = ""
    for line in text[after:after + 600].split("\n"):
        line = line.strip()
        if not line or line == "*":
            if title and not _TITLE_CONTINUES.search(title):
                break
            continue
        if not title:
            if _NOT_A_TITLE.search(line):
                return None
            title = line
        elif line.startswith("(") or _PROVISION.fullmatch(line):
            break
        else:
            title = title[:-1] + line if title.endswith("-") else f"{title} {line}"
        if not _TITLE_CONTINUES.search(title) or len(title) > 250:
            break
    return title or None


_CONTINUES = re.compile(r"(?:-|\b(?:und|zur|zum|der|des|für|über|von|sowie|im|in|mit|bei|auf))$")
# An amending title ("Änderung der Verordnung über …") wraps onto lines that do not start its body.
_AMENDING_HEAD = re.compile(r"(?:Weitere |Folge)?[Ää]nderung(?:en)? (?:des|der) ")
_BODY_START = re.compile(r"(?:(?:Das|Die|Der|Dem|Den|In|Im|Nach|Vor|Für|Artikel|Anlage)\b|[§„(\d])")


def _article_title(text: str, after: int, end: int) -> str:
    """An Artikel's title: its first line, continued while that line is visibly unfinished
    (hyphen, trailing article or preposition) or the next line is a short title in
    parentheses, as titles of new laws wrap. Never a sentence of the body."""
    title = []
    for line in text[after:end].split("\n"):
        line = line.strip()
        if not line:
            if title:
                break
            continue
        if title and not (_CONTINUES.search(title[-1]) or (line.startswith("(") and line.endswith(")"))
                          or (_AMENDING_HEAD.match(title[0]) and not _BODY_START.match(line))):
            break
        if _TOC.fullmatch(line) or _PROVISION.fullmatch(line) or line.endswith((".", ":")):
            break
        title.append(line)
        if len(title) == 4:
            break
    joined = " ".join(title)
    # a word split at the line end is joined, a hyphen before "und"/"oder" ("Wertpapiererwerbs- und") is kept
    return re.sub(r"(\w)- (?!(?:und|oder|sowie|bzw\.)\b)(\w)", r"\1\2", joined) if joined else ""


def _headings(text: str, end: int) -> list[tuple[int, str, str | None]]:
    events = [(m.start(), "toc", None) for m in _TOC.finditer(text, 0, end)]
    events += [(m.start(), "article", m.group(1)) for m in _ARTICLE.finditer(text, 0, end)]
    events += [(m.start("head"), "provision", m.group(2)) for m in _PROVISION.finditer(text, 0, end)]
    return sorted(events)


def _law_end(text: str) -> int:
    first = min([m.start() for m in (_ARTICLE.search(text), _PROVISION.search(text)) if m] or [0])
    begruendung = _BEGRUENDUNG.search(text, first)
    return begruendung.start() if begruendung else len(text)


def _articles(text: str, law_end: int) -> list[Article]:
    found: list[dict] = []  # body Artikel with their accepted § headings
    article_toc = provision_toc = False
    article_toc_last = provision_toc_last = None
    implicit: dict | None = None  # law without Artikel
    for position, kind, number in _headings(text, law_end):
        current = found[-1] if found else implicit
        if kind == "toc":
            if not found:
                article_toc, article_toc_last = True, None
            provision_toc, provision_toc_last = True, None
            continue
        line_end = text.index("\n", position) + 1 if "\n" in text[position:law_end] else law_end
        if kind == "article":
            if article_toc:
                if article_toc_last is None or _key(number) > _key(article_toc_last):
                    article_toc_last = number
                    continue
                article_toc = False  # the numbering starts again: the body begins
            if (len(found) > 1 and number == found[0]["number"]
                    and all(b["start"] - a["start"] < _TOC_ENTRY for a, b in zip(found, found[1:]))):
                # A table of Artikel whose "Inhaltsübersicht" line was not recognised (the extraction
                # glued it to another line): headings only, then the numbering starts again.
                found = []
            if found and _key(number) <= _key(found[-1]["number"]):
                continue
            next_heading = min([m.start() for m in (_ARTICLE.search(text, line_end, law_end),) if m] or [law_end])
            found.append({"number": number, "start": position, "title": _article_title(text, line_end, next_heading),
                          "provisions": []})
            provision_toc, provision_toc_last = False, None
            continue
        # a § heading
        if provision_toc:
            if provision_toc_last is None or _key(number) > _key(provision_toc_last):
                provision_toc_last = number
                continue
            provision_toc = False
        title = _title(text, line_end)
        if title is None:
            continue
        if current is None:
            if found:
                continue
            implicit = current = {"number": None, "start": position, "title": "", "provisions": []}
        accepted = current["provisions"]
        if accepted and _key(number) <= _key(accepted[-1]["number"]):
            continue
        accepted.append({"number": number, "start": position, "title": title})
    articles = found or ([implicit] if implicit else [])
    # Annexes: after the last § of an enacting Artikel, or (as in drafts) after the closing
    # Artikel, where they still belong to the law of the last enacting Artikel before them.
    for index, article in enumerate(articles):
        article["end"] = articles[index + 1]["start"] if index + 1 < len(articles) else law_end
        head = text[article["start"]:min(article["end"], article["start"] + 1500)]
        article["amending"] = bool(_AMENDING_TITLE.search(article["title"]) or _AMENDING_TEXT.search(head))
        article["annexes"] = []
    owner = None
    for article in articles:
        if article["amending"]:
            continue
        accepted = article["provisions"]
        found_annexes = _annexes(text, accepted[-1]["start"] if accepted else article["start"], article["end"])
        spans = [(start, number, title, found_annexes[i + 1][0] if i + 1 < len(found_annexes) else article["end"],
                  reference) for i, (start, number, title, reference) in enumerate(found_annexes)]
        if accepted:
            owner = article
            article["annex_start"] = spans[0][0] if spans else article["end"]
        if spans and owner is not None:
            # "Anlage (zu § 16)" belongs to a law only if that law has a § 16
            numbers = {p["number"] for p in owner["provisions"]}
            owner["annexes"] += [span[:4] for span in spans if not (cited := _ANNEX_PARAGRAPH.match(span[4] or ""))
                                 or cited.group(1) in numbers]
    result = []
    for article in articles:
        end, amending, accepted = article["end"], article["amending"], article["provisions"]
        last_end = article.get("annex_start", end)

        def provision_end(i: int) -> int:
            stop = accepted[i + 1]["start"] if i + 1 < len(accepted) else last_end
            for division in _DIVISION.finditer(text, accepted[i]["start"], stop):
                if _title(text, division.end() + 1) is not None:  # a heading, not a wrapped reference
                    return division.start()
            return stop

        provisions = () if amending else tuple(
            Provision(article["number"], p["number"], p["title"], p["start"], provision_end(i))
            for i, p in enumerate(accepted))
        annex_units = tuple(Provision(article["number"], number, title, start, stop, "anlage")
                            for start, number, title, stop in article["annexes"])
        result.append(Article(article["number"], article["title"], article["start"], end, amending, provisions,
                              annex_units))
    return result


_ANNEX_PARAGRAPH = re.compile(r"\(zu (?:den )?§§?[ \t]*(\d+[a-z]?)")


def _annexes(text: str, after: int, end: int) -> list[tuple[int, str, str, str | None]]:
    """(start, "Anlage N", title) of the annexes between the last § heading and ``end``:
    numbered ones in rising order, an unnumbered one only with its "(zu …)" reference."""
    found, last = [], None
    for match in _ANNEX.finditer(text, text.find("\n", after) + 1, end):
        number, reference = match.group(1), match.group(2)
        line_end = match.end() + 1
        following = text[line_end:line_end + 200].lstrip(" \t\n")
        if not reference and _ANNEX_REFERENCE.match(following):
            reference = following[:following.find(")") + 1]
            line_end = text.index(")", line_end) + 2
        if number is None and (reference is None or found):
            continue
        if reference and re.match(r"\(zu (?:den )?Artikeln?\b", reference):
            continue  # an annex of a law an Artikel amends ("Anlage 4 (zu Artikel 247 § 2)" of the EGBGB)
        if number is not None and last is not None and _key(number) <= _key(last):
            continue
        found.append((match.start(), f"Anlage {number}" if number else "Anlage", _title(text, line_end) or "",
                      reference))
        last = number
    return found


def _explanations(text: str, start: int) -> list[Explanation]:
    attachment = _ATTACHMENT.search(text, start)
    end = attachment.start() if attachment else len(text)
    headings = list(_EXPLANATION.finditer(text, start, end))
    found, article = [], None
    for index, match in enumerate(headings):
        if match.group(1):
            article = match.group(1)
            stop = next((h.start() for h in headings[index + 1:] if h.group(1)), end)
            found.append(Explanation(article, None, match.group(0).strip(), match.start(), stop))
        else:
            stop = headings[index + 1].start() if index + 1 < len(headings) else end
            found.append(Explanation(article, match.group(2), match.group(0).strip(), match.start(), stop))
    return found


def parse(text: str, *, law_text: bool = True) -> Structure:
    """The structure of one version. ``law_text=False`` (a committee report such as a
    Beschlussempfehlung, whose synopsis is not a version) reads only Begründung sections."""
    law_end = _law_end(text) if law_text else 0
    articles = _articles(text, law_end) if law_text else []
    return Structure(tuple(articles), tuple(_explanations(text, law_end)), law_end)
