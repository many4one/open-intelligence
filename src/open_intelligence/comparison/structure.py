"""Structure of one version (Fassung) of a German law: Artikel, Vorschriften and Begründung.

Format-specific parsing of German statute texts as Bundestag and Bundesrat printed matter
gives them (after PDF text extraction), labelled as such: no model, no document-specific
rules. Terms as in CONTEXT.md.

- A **Vorschrift** is a § inside an Artikel (or inside a law without Artikel). Its heading is
  a line holding only ``§ 12`` (also ``§12``, ``§ 5a``), followed by its title. A line that
  starts with ``§ 28 Absatz 4 …`` is a reference in running text, not a heading.
- **Tables of contents** (``Inhaltsübersicht``) repeat the headings. A table ends where the
  numbering starts again (``§ 87`` then ``§ 1``); its entries are skipped.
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
_PROVISION = re.compile(r"(?m)^[ \t]*(?:[-–][ \t]*\d+[ \t]*[-–]?[ \t]*)?(?P<head>§[ \t]*(\d+[a-z]?))[ \t]*$")
# Annexes (Anlagen) follow the last § of a law; they are not part of that §.
_ANNEX = re.compile(r"(?m)^[ \t]*Anlage(?:[ \t]+\d+[a-z]?)?(?:[ \t]+\(zu [^)\n]*\))?[ \t]*$")
# Headings of the law's divisions between two §§ belong to neither.
_DIVISION = re.compile(r"(?m)^[ \t]*(?:[-–][ \t]*\d+[ \t]*[-–]?[ \t]*)?"
                       r"(?:Teil|Kapitel|Abschnitt|Unterabschnitt|Titel)[ \t]+\d+[a-z]?[ \t]*$")
_TOC = re.compile(r"(?m)^[ \t]*Inhaltsübersicht[ \t]*$")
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
    article: str | None
    number: str
    title: str
    start: int
    end: int


@dataclass(frozen=True)
class Article:
    number: str | None
    title: str
    start: int
    end: int
    amending: bool
    provisions: tuple[Provision, ...]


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

    def as_dict(self, text: str) -> dict:
        def span(item) -> dict:
            return {"start": item.start, "end": item.end, "byte_start": reuse.byte_offset(text, item.start),
                    "byte_end": reuse.byte_offset(text, item.end)}
        return {"method": VERSION, "law_end": self.law_end,
                "articles": [{"number": a.number, "title": a.title, "amending": a.amending, **span(a),
                              "provisions": [{"article": p.article, "number": p.number, "title": p.title, **span(p)}
                                             for p in a.provisions]} for a in self.articles],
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
        if title and not (_CONTINUES.search(title[-1]) or (line.startswith("(") and line.endswith(")"))):
            break
        if _TOC.fullmatch(line) or _PROVISION.fullmatch(line) or line.endswith((".", ":")):
            break
        title.append(line)
        if len(title) == 4:
            break
    joined = " ".join(title)
    return re.sub(r"(\w)- (\w)", r"\1\2", joined) if joined else ""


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
    result = []
    for index, article in enumerate(articles):
        end = articles[index + 1]["start"] if index + 1 < len(articles) else law_end
        head = text[article["start"]:min(end, article["start"] + 1500)]
        amending = bool(_AMENDING_TITLE.search(article["title"]) or _AMENDING_TEXT.search(head))
        accepted = article["provisions"]
        if accepted:
            annex = _ANNEX.search(text, accepted[-1]["start"], end)
            last_end = annex.start() if annex else end
        def provision_end(i: int) -> int:
            stop = accepted[i + 1]["start"] if i + 1 < len(accepted) else last_end
            for division in _DIVISION.finditer(text, accepted[i]["start"], stop):
                if _title(text, division.end() + 1) is not None:  # a heading, not a wrapped reference
                    return division.start()
            return stop

        provisions = () if amending else tuple(
            Provision(article["number"], p["number"], p["title"], p["start"], provision_end(i))
            for i, p in enumerate(accepted))
        result.append(Article(article["number"], article["title"], article["start"], end, amending, provisions))
    return result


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
