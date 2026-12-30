"""What of a flowing text is its author's own, and how it stays word for word when the text is written anew
(ADR-082, point 2; ADR-083, step 5).

**Whose a sentence is** is not asked of anybody and stored nowhere: it follows from the versions. A sentence that
first appears in a version a person saved in the Redaktion is hers (``authored``); one that first appears in the text a
session delivered, or in a new wording she adopted, is not. A sentence of the model she changed is hers from then on.

**How it stays:** ``pack`` takes it out of the text before a model or a session gets it, and leaves a mark
(``[[E1]]``) at its place; ``Packed.unpack`` puts the stored words back. A model can move such a place but cannot reach
its words, and an answer without one of the marks is refused. Tables and pictures go the same way, whoever made them,
and so do the numbered notes (``[12](https://…)`` as ``[[Q3]]``), so no web address passes through a model.

Pure functions on text; the versions are read by ``Articles.own_text``."""

from __future__ import annotations

from dataclasses import dataclass
import re

from open_intelligence.knowledge import flowtext
from open_intelligence.knowledge.store import KnowledgeError

NOTE = re.compile(r"\[(\d{1,4})\]\((https?://[^\s()<>\"]+)\)")
ADDRESS = re.compile(r"https?://[^\s()<>\"\]]+")
# whatever could be meant as an address, also where the pages here would not make a link of it
_ANY_ADDRESS = re.compile(r"(?i)(?:\b[a-z][a-z0-9+.-]*:)?//[^\s()<>\"\]]+|\bwww\.[^\s()<>\"\]]+|\b(?:[a-z0-9-]+\.)+[a-z]{2,}/[^\s()<>\"\]]*"
                          r"|(?<=\]\()[^()\s]+")
PICTURE = re.compile(r"!\[([^\[\]\n]*)\]\(bild:([a-z0-9][a-z0-9-]{0,80}\.(?:svg|png|jpg|webp))\)")
SOURCES = "## Quellen"          # the numbered list the notes belong to, at the end of a text
_MARK = re.compile(r"\[\[([EQ])(\d{1,5})\]\]")
_ABBREVIATED = r"(?:\b\d{1,2}|\b[A-Za-zÄÖÜäöü]|\b(?:Nr|Abs|Art|bzw|ca|Dr|Prof|evtl|ggf|inkl|Mio|Mrd|sog|St|usw|vgl|Bd|Kap|Tab|Abb|Hrsg|Str|Tsd))\."
_END = re.compile(r"[.!?…]+[“”\"«»’')\]*_]*(?:\s?(?:\[\d{1,4}\]\([^()\s]*\)|\[\[A\d{1,12}\]\]),?)*(?=\s|$)")
_ITEM = re.compile(r"[ \t]*(?:[-*+]|\d{1,9}[.)])[ \t]+")
_REFERENCE = re.compile(NOTE.pattern + r"|\[\[A\d{1,12}\]\]|\(Nr\. \d+(?:, \d+)*\)|\{\{nr \d+\}\}")
_LOCKED = re.compile(r">\s*\[\[A\d{1,12}\]\]")
_WHOLE = re.compile(r"[ \t]*(?:>|\||!\[)|#{1,6}[ \t]")      # a line that is taken as a whole, never by sentences


class PackError(KnowledgeError):
    """A text that does not hold the marks it was given as it should."""


@dataclass(frozen=True)
class _Piece:
    start: int
    end: int
    key: str                # its words, for comparing two versions
    line: str               # "" for a sentence, else the sort of the line(s): >, |, !, #


def _key(text: str, line: str = "") -> str:
    """The words of a piece, without the references beside them: whose they are does not change with a new footnote."""
    bare = NOTE.sub("", text) if line else _REFERENCE.sub("", text)
    return re.sub(r" (?=[.,;:!?…])", "", " ".join(bare.split())) or " ".join(text.split())


def _sentences(text: str, start: int, end: int) -> list[_Piece]:
    found, at = [], start
    for stop in _END.finditer(text, start, end):
        before = text[at:stop.end()]
        if stop.end() < end and re.search(_ABBREVIATED + r"$", before.rstrip()):
            continue
        found.append((at, stop.end()))
        at = stop.end()
    if text[at:end].strip():
        found.append((at, end))
    pieces = []
    for first, last in found:
        while first < last and text[first].isspace():
            first += 1
        while last > first and text[last - 1].isspace():
            last -= 1
        if first < last:
            pieces.append(_Piece(first, last, _key(text[first:last]), ""))
    return pieces


def _runs(body: str) -> list[list[_Piece]]:
    """The pieces of a text, one list per paragraph, list item, heading, quote, table or picture."""
    found, at, group, listed = [], 0, None, ""       # group: [start, end, sort of its lines]

    def close():
        nonlocal group
        if group:
            start, end, line = group
            found.append(_sentences(body, start, end) if not line else [_Piece(start, end, _key(body[start:end], line), line)])
        group = None
    for line in body.split("\n"):
        end = at + len(line)
        item = _ITEM.match(line)
        if item and item[0].strip()[0].isdigit() and int(re.match(r"\s*(\d+)", line)[1]) != 1 \
                and group is not None and not group[2] and listed != "1":
            item = None         # "… ab dem" / "25. Juni 2026 …" is one sentence (``orders.as_html`` reads it so)
        if not line.strip():
            close()
            listed = ""
        elif whole := _WHOLE.match(line):
            sort, listed = whole[0].strip()[0], ""
            if group is None or group[2] != sort or sort in "#!":
                close()
                group = [at, end, sort]
            group[1] = end
        elif item:
            close()
            listed = "1" if item[0].strip()[0].isdigit() else "-"
            group = [at + item.end(), end, ""]
        elif group is None or group[2]:
            close()
            group = [at, end, ""]
        else:
            group[1] = end
        at = end + 1
    close()
    return [run for run in found if run]


def _prose(body: str) -> str:
    """``body`` without the parts that are no writing: the fields for search engines and what was checked."""
    return flowtext.split_limits(flowtext.split_seo(body)[0])[0]


def authored(versions) -> frozenset[str]:
    """The words of every piece that is the author's own. ``versions``: (body, whether a person wrote it) from
    the first to the last."""
    seen, own = set(), set()
    for body, person in versions:
        now = {piece.key for run in _runs(_prose(body)) for piece in run}
        if person:
            own |= now - seen
        seen |= now
    return frozenset(own)


def _inside(text: str, words: str) -> tuple[int, int] | None:
    """Where the author's ``words`` stand in ``text``, a piece somebody else wrote around them."""
    beside = rf"(?:\s|{_REFERENCE.pattern})*"
    token = ["".join((beside if c in ".,;:!?…" else "") + re.escape(c) for c in word) for word in words.split()]
    found = re.search(r"(?<!\w)" + rf"(?:\s|{_REFERENCE.pattern})+".join(token) + r"(?!\w)", text)
    return found.span() if found else None


def _joined(body: str, piece: _Piece, own: frozenset[str]) -> list[tuple[int, int]]:
    """The author's words inside a piece that is not hers as a whole: a model wrote on in the same sentence. From three
    words on, for "Ja." stands in many sentences (``Packed.unpack`` refuses where shorter ones would be joined)."""
    found = []
    for words in own:
        if words.count(" ") >= 2 and re.search(rf"(?<!\w){re.escape(words)}(?!\w)", piece.key):
            at = None if piece.line else _inside(body[piece.start:piece.end], words)
            found.append((piece.start + at[0], piece.start + at[1]) if at else (piece.start, piece.end))
    merged = []
    for start, end in sorted(found):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


def _spans(body: str, own: frozenset[str]) -> list[tuple[int, int, bool, bool]]:
    """(start, end, whether it is a paragraph of its own, whether it is the author's) of what is taken out."""
    found, (first, last) = [], sources(body)
    for run in _runs(body[:first] + re.sub(r"[^\n]", " ", body[first:last]) + body[last:]):
        hers = [piece.key in own for piece in run]
        if run[0].line:
            mine = hers[0] or bool(_joined(body, run[0], own))
            if mine or run[0].line in "|!":
                found.append((run[0].start, run[0].end, True, mine))
            continue
        line_start = body.rfind("\n", 0, run[0].start) + 1
        alone = run[0].start == line_start        # not a list item: its sign stays outside
        if all(hers):
            found.append((run[0].start, run[-1].end, alone, True))
            continue
        for at, piece in enumerate(run):
            if not hers[at]:
                found += [(start, end, False, True) for start, end in _joined(body, piece, own)]
                continue
            if at and hers[at - 1]:
                found[-1] = (found[-1][0], piece.end, False, True)
            else:
                found.append((piece.start, piece.end, False, True))
    if first < last:
        found.append((first, first + len(body[first:last].rstrip()), True, False))
    return sorted(found)


def sources(body: str) -> tuple[int, int]:
    """Where the part with the list of the sources begins and ends; both the end of the text without one."""
    heads = [(m.start(), m[0].strip()) for m in re.finditer(r"(?m)^#{1,6}[ \t].*$", body)] + [(len(body), "")]
    return next(((at, heads[n + 1][0]) for n, (at, words) in reversed([*enumerate(heads)]) if words == SOURCES),
                (len(body), len(body)))


def left_out(old: str, new: str, own: frozenset[str]) -> list[str]:
    """The sentences and headings of ``old`` that ``new`` does not hold in these words any more: changed or gone. Not the
    locked quotes and the list of sources (``flowtext.compare_rewrite`` says of these)."""
    now = {piece.key for run in _runs(_prose(new)) for piece in run}
    text = _prose(old)
    first, last = sources(text)
    text = text[:first] + text[last:]
    return [text[piece.start:piece.end] for run in _runs(text) for piece in run
            if piece.key not in now and piece.key not in own and not _LOCKED.fullmatch(piece.key)]


def own_places(body: str, own: frozenset[str]) -> list[str]:
    """The places of ``body`` that are the author's own, in the order of the text."""
    prose = _prose(body)
    return [prose[start:end] for start, end, _, hers in _spans(prose, own)
            if hers and not _LOCKED.fullmatch(prose[start:end].strip())]        # a quote she put in is no writing of hers


@dataclass(frozen=True)
class Packed:
    """A text with marks for what must stay: ``text`` is what a model or a session gets."""
    text: str
    places: dict[str, tuple[str, bool, bool]]     # E1: (its words, a paragraph of its own?, the author's?)
    notes: dict[str, tuple[str, str]]             # Q1: (number, address)
    hers: frozenset[str] = frozenset()            # the words of the author's own pieces (``authored``)

    def own(self) -> dict[str, str]:
        """The words behind the marks, for whoever writes around them. A list of sources is only named."""
        return {name: SOURCES.removeprefix("## ") if words.startswith(SOURCES) else words
                for name, (words, _, _) in self.places.items()}

    def unpack(self, text: str) -> str:
        """``text`` with every mark replaced by the words it stands for. Refuses one that is missing, stands twice or
        is none of this text."""
        given = [m[1] + m[2] for m in _MARK.finditer(text)]
        for name in self.places:
            if given.count(name) != 1:
                raise PackError(f"the kept place {name} stands {given.count(name)} times in the new text, not once")
        if any(name not in self.places and name not in self.notes for name in given):
            raise PackError("the new text holds a mark that was not given")

        def back(match) -> str:
            name = match[1] + match[2]
            if name in self.notes:
                number, address = self.notes[name]
                return f"[{number}]({address})"
            words, alone, _ = self.places[name]
            return f"\n\n{words}\n\n" if alone else words
        lines = []
        for line in text.split("\n"):       # a sign before a mark that is a whole line of its own would double it
            only = re.fullmatch(r"[ \t]*(?:#{1,6}|>|[-*+])?[ \t]*(\[\[E(\d{1,5})\]\])[ \t]*", line)
            lines.append(only[1] if only and self.places.get(f"E{only[2]}", ("", False))[1] else line)
        whole = re.sub(r"\n{3,}", "\n\n", _MARK.sub(back, "\n".join(lines))).strip("\n")
        found = {piece.key for start, end, _, hers in _spans(whole, self.hers) if hers
                 for run in _runs(whole[start:end]) for piece in run}
        for name, (words, _, hers) in self.places.items():      # hers now, and still known as hers the next time
            if hers and any(piece.key not in found for run in _runs(words) for piece in run):
                raise PackError(f"the kept place {name} is joined to other words; it stands as a sentence of its own")
        return whole


def pack(body: str, own: frozenset[str]) -> Packed:
    """``body`` (without the fields for search engines and the part on what was checked) with marks for the
    author's own words, tables, pictures, the list of sources and the numbered notes."""
    if _MARK.search(body):
        raise PackError("the text holds a mark that belongs to the program ([[E1]], [[Q1]]); take it out first")
    out, places, notes, at = [], {}, {}, 0

    def noted(text: str) -> str:
        def mark(match) -> str:
            pair = (match[1], match[2])
            name = next((n for n, known in notes.items() if known == pair), None)
            if name is None:
                name = f"Q{len(notes) + 1}"
                notes[name] = pair
            return f"[[{name}]]"
        return NOTE.sub(mark, text)
    for start, end, alone, hers in _spans(body, own):
        name = f"E{len(places) + 1}"
        places[name] = (body[start:end], alone, hers)
        out += [noted(body[at:start]), f"[[{name}]]"]
        at = end
    return Packed("".join([*out, noted(body[at:])]), places, notes, own)


def new_addresses(old: str, new: str) -> set[str]:
    """Web addresses that stand in ``new`` and not in ``old``."""
    def found(text: str) -> set[str]:
        return {address.rstrip(".,;:!?").casefold() for address in _ANY_ADDRESS.findall(text)}
    return found(new) - found(old)
