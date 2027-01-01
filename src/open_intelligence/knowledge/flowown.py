"""What of a flowing text is its author's own, and how it stays word for word when the text is written anew
(ADR-082, point 2; ADR-083, step 5).

**Whose a sentence is** is not asked of anybody and stored nowhere: it follows from the versions. A sentence that
first appears in a version a person saved in the Redaktion is hers (``authored``); one that first appears in the text a
session delivered, or in a new wording she adopted, is not. A sentence of the model she changed is hers from then on.

**How it stays:** ``pack`` takes it out of the text before a model or a session gets it, and leaves a mark
(``[[E1]]``) at its place; ``Packed.unpack`` puts the stored words back. A model can move such a place but cannot reach
its words, and an answer without one of the marks is refused. Tables and pictures go the same way, whoever made them,
and so do the numbered notes (``[12](https://…)`` as ``[[Q3]]``), so no web address passes through a model.

**The quotes of a note** stand as marks behind its line in the list of sources (``12. [Name](https://…) [[A340]]``;
``source_lines`` reads them). ``without_quotes`` takes them out before a person sees or edits the text, ``with_quotes``
puts them back when it is saved.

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
CLAIM = re.compile(r"\[\[A(\d{1,12})\]\]")
_ABBREVIATED = r"(?:\b\d{1,2}|\b[A-Za-zÄÖÜäöü]|\b(?:Nr|Abs|Art|bzw|ca|Dr|Prof|evtl|ggf|inkl|Mio|Mrd|sog|St|usw|vgl|Bd|Kap|Tab|Abb|Hrsg|Str|Tsd))\."
_END = re.compile(r"[.!?…]+[“”\"«»’')\]*_]*(?:\s?(?:\[\d{1,4}\]\([^()\s]*\)|\[\[A\d{1,12}\]\]),?)*(?=\s|$)")
_ITEM = re.compile(r"[ \t]*(?:[-*+]|\d{1,9}[.)])[ \t]+")
_REFERENCE = re.compile(NOTE.pattern + r"|\[\[A\d{1,12}\]\]|\(Nr\. \d+(?:, \d+)*\)|\{\{nr \d+\}\}")
_LOCKED = re.compile(r">\s*\[\[A\d{1,12}\]\]")
_WHOLE = re.compile(r"[ \t]*(?:>|\||!\[)|#{1,6}[ \t]")      # a line that is taken as a whole, never by sentences


class PackError(KnowledgeError):
    """A text that does not hold the marks it was given as it should."""


class SourceChanged(KnowledgeError):
    """A line of the list of sources that holds quotes was changed so that they cannot be put back safely."""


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


def listed(body: str | None, passages: list[dict]) -> set[int]:
    """The positions of the passages that stand in the part with the list of the sources (``body`` None: it is hidden)."""
    first, last = sources(body or "")
    return {p["position"] for p in passages if first <= p["start"] < last}


def without_sources(body: str | None) -> str | None:
    """``body`` without the part with the list of the sources: what a model reads of a text."""
    if body is None:
        return None
    first, last = sources(body)
    return body[:first] + body[last:]


def beside_sources(old: str, new: str) -> str | None:
    """What ``new`` holds beside the part with the list of the sources of ``old``, or None if that part does not stand in
    it word for word, with everything that hangs on it, or anything came to it. A text without a list has none to keep."""
    first, last = sources(old)
    kept = old[first:last].strip()
    if not kept:
        return new
    first, last = sources(new)
    return without_sources(new) if new[first:last].strip() == kept else None


@dataclass(frozen=True)
class SourceLine:
    """A line of the list of sources: its number, name and web address, and the claims whose quotes hang on it."""
    number: int
    label: str
    address: str
    claims: tuple[int, ...]
    start: int              # where the line begins and ends in the body, without the line break
    end: int


_SOURCE_LINE = re.compile(r"[^\S\n]*(\d{1,4})\. \[([^\[\]\n]+)\]\((https?://[^\s()<>\"]+)\)((?:[^\S\n]*\[\[A\d{1,12}\]\])*)[^\S\n]*")
_HANGING = re.compile(r"[^\S\n]*\[\[A(\d{1,12})\]\]")


def source_line(line: str, start: int = 0) -> SourceLine | None:
    """``line`` read as a line of the list of sources, or None: the one reader for the pages, the checks, the package
    and the command that hangs quotes on it."""
    found = _SOURCE_LINE.fullmatch(line)
    return SourceLine(int(found[1]), found[2], found[3], tuple(map(int, _HANGING.findall(found[4]))), start,
                      start + len(line)) if found else None


def _raw_source_lines(body: str) -> list[tuple[int, str]]:
    first, last = sources(body)
    found, at = [], first
    for line in body[first:last].split("\n"):
        found.append((at, line))
        at += len(line) + 1
    return found


def source_lines(body: str) -> list[SourceLine]:
    return [found for at, line in _raw_source_lines(body) if (found := source_line(line, at))]


_WEB = re.compile(r"(?i)https?://|(?<![\w./-])www\.")
_LINKED = re.compile(r"\]\((https?://[^\s()<>\"]+)\)")          # a link or a note, as ``flowblocks.LINK`` reads it
_ENDS = re.compile(r"[^\w.~/?#@:&=+%-]|(?i:https?://)")


def _addresses_in(line: str) -> list[str]:
    """Every web address in a line, however it stands there: that of a link or a note as it is. Where any other ends is not
    sure, so each way to read it is given: whole, up to each sign that is rare in an address and up to the next address in
    it, with and without the punctuation behind it. ``www.`` alone counts as an address."""
    found = dict.fromkeys(_LINKED.findall(line))
    line = _LINKED.sub("] ", line)
    for m in _WEB.finditer(line):
        raw = re.match(r"[^\s<>\"]*", line[m.start():])[0]
        raw = raw if raw[:4].casefold() == "http" else "https://" + raw
        for one in (raw, *(raw[:cut.start()] for cut in _ENDS.finditer(raw, 8))):
            found |= {one: None, re.sub(r"[^\w/=&+%-]+$", "", one): None}
    return list(found)


def other_addresses(body: str) -> list[tuple[int, str]]:
    """(where its line begins, address) of every web address of a text that stands on no line of a source: those of the
    numbered notes, of links in the text, and of lines in the list of sources that are written in another way."""
    listed, found, at = {line.start for line in source_lines(body)}, {}, 0
    for line in body.split("\n"):
        if at not in listed:
            found |= {(at, address): None for address in _addresses_in(line)}
        at += len(line) + 1
    return list(found)


def base_of(address: str) -> str:
    """A web address without the place in the document (``#page=5``)."""
    return address.partition("#")[0]


def without_marks(line: str) -> str:
    """The text of a line of a source without the quotes that hang on it."""
    return _HANGING.sub("", line)


def without_quotes(body: str) -> str:
    """``body`` without the marks on the lines of its list of sources."""
    for line in reversed(source_lines(body)):
        if line.claims:
            body = body[:line.start] + _HANGING.sub("", body[line.start:line.end]).rstrip() + body[line.end:]
    return body


def hung(body: str, claims: dict[int, list[int]]) -> str:
    """``body`` with these claims (by the place where a line begins) on its source lines, each once and behind those
    that hang there."""
    for line in reversed(source_lines(body)):
        added = [c for c in dict.fromkeys(claims.get(line.start, ())) if c not in line.claims]
        if added:
            body = body[:line.end].rstrip() + "".join(f" [[A{c}]]" for c in added) + body[line.end:]
    return body


def unhung(body: str, out: dict[int, set[int]]) -> str:
    """``body`` without these quotes (claims by the number of a source) on the lines of its list of sources. Refuses a
    quote that does not hang there: what a person sees and what is changed are the same."""
    lines = source_lines(body)
    there = {(line.number, claim) for line in lines for claim in line.claims}
    if missing := sorted({(number, claim) for number, claims in out.items() for claim in claims} - there):
        raise SourceChanged(f"claim A{missing[0][1]} does not hang on source {missing[0][0]}")
    for line in reversed(lines):
        kept = [claim for claim in line.claims if claim not in out.get(line.number, ())]
        if len(kept) < len(line.claims):
            body = body[:line.start] + _HANGING.sub("", body[line.start:line.end]).rstrip() \
                + "".join(f" [[A{claim}]]" for claim in kept) + body[line.end:]
    return body


def _pairs(before: list[SourceLine], now: list[SourceLine]) -> list[tuple[SourceLine, SourceLine]]:
    """Which line of ``now`` a line of ``before`` is, from the surest sign to the weakest; a line nothing tells apart from
    another has no pair. The page in an address (``#page=5``) belongs to it: several sources can name one document."""
    pairs, old, new = [], list(before), list(now)

    def alone(lines, key, value):
        return sum(key(line) == value for line in lines) == 1

    def by(key, may=lambda line, other: True):
        for line in list(old):
            other = next((n for n in new if key(n) == key(line)), None)
            if other and alone(before, key, key(line)) and alone(now, key, key(line)) and may(line, other):
                pairs.append((line, other))
                old.remove(line)
                new.remove(other)
    by(lambda n: (n.number, n.address, n.label))
    by(lambda n: (n.address, n.label))
    by(lambda n: n.address)
    # one of several with this address got another name
    by(lambda n: (n.number, n.address), lambda line, other: sum(n.address == line.address for n in old) == 1
       and sum(n.address == line.address for n in new) == 1)
    # another page at the same number and name (the name may give the page): only if neither address is that of another line, and no line of the document is open
    known, there = {n.address for n in before}, {n.address for n in now}

    def rest(lines, line):
        return sum(base_of(n.address) == base_of(line.address) for n in lines)
    by(lambda n: (n.number, base_of(n.address), re.sub(r"\d+", "", n.label)), lambda line, other: line.address not in there
       and other.address not in known and rest(old, line) == rest(new, line) == 1)
    return pairs


def with_quotes(old: str, new: str) -> tuple[str, list[SourceLine]]:
    """(``new`` with the quotes of the source lines of ``old`` back on their lines, the lines that are gone with their
    quotes). Which line is which: ``_pairs``. Refuses where a line was changed so that nobody can tell: a quote is never
    lost or moved to another source unnoticed."""
    before, now = source_lines(old), source_lines(new)
    pairs = _pairs(before, now)
    matched, known = {other.start for _, other in pairs}, {line.start for line, _ in pairs}
    gone = [line for line in before if line.claims and line.start not in known]
    first, last = sources(new)
    rest = [text for at, text in _raw_source_lines(new) if at not in matched] if first < last else []
    outside = {base_of(found.address) for text in (new[:first] + "\n" + new[last:]).split("\n") if (found := source_line(text))}
    for line in gone:
        if any(re.match(rf"\s*{line.number}[.)]\s", text) or base_of(line.address) in map(base_of, _addresses_in(text))
               for text in rest):
            raise SourceChanged(f"the line of source {line.number} holds {len(line.claims)} quotes and was changed so that "
                                "they cannot be put back")
        if base_of(line.address) in outside:        # the list ends at the next heading, whatever its level
            raise SourceChanged(f"the line of source {line.number} holds {len(line.claims)} quotes and stands outside the "
                                "list of sources now")
    return hung(new, {other.start: list(line.claims) for line, other in pairs}), gone


def cited(body: str) -> set[str]:
    """The web addresses the numbered notes of a text lead to, those of its list of sources not among them."""
    return {address for _, address in NOTE.findall(without_sources(body))}


@dataclass(frozen=True)
class Tidied:
    """What ``tidied`` made of a text: the sources it took out and put back, and whether numbers changed."""
    body: str
    gone: tuple[SourceLine, ...] = ()
    back: tuple[SourceLine, ...] = ()
    anew: bool = False


def tidied(body: str, basis: str, earlier: list[str]) -> Tidied:
    """``body`` with a list of sources that fits its notes. ``basis``: the text that was edited; ``earlier``: all versions, the
    first one first; all three with the quotes on the lines of the sources.

    A source goes if nothing in the text leads to it and a note did in an earlier version: its sentence was deleted. One that
    never had a note stays; somebody may just have written it down. So does one with words of its own on the next line.

    A note that is new in this text (a sentence put in again from an earlier version) is known by its address, as its number
    may be that of another source by now. If its source went in the meantime, the line comes back with its quotes.

    Where a number is missing in the list, or a source came back, all are numbered in the order of the text, each line with
    its quotes; those without a note come last. Nothing is numbered anew where a number does not say for certain which
    source is meant, or where other words stand between the sources."""
    body, back = _put_back(body, basis, earlier)
    lines = source_lines(body)
    at = {line.start for line in lines}
    rows = list(_rows(body))
    numbers, known = [line.number for line in lines], set(_notes(basis))
    alone = len(set(numbers)) == len(numbers)

    def own(m: re.Match) -> str:        # a new note with the number of another source gets that of its own
        mine = [line.number for line in lines if line.address == m[2]]
        if not mine or int(m[1]) in mine or (int(m[1]), m[2]) in known:
            return m[0]
        if len(mine) > 1 or numbers.count(mine[0]) > 1:
            raise SourceChanged(f"the new note {m[1]} does not say which source it means: its address or number is there more than once")
        return f"[{mine[0]}]({m[2]})"
    rows = [(start, row if start in at else NOTE.sub(own, row)) for start, row in rows]
    text = [row for start, row in rows if start not in at]
    found = [(int(number), address) for row in text for number, address in NOTE.findall(row)]
    notes, leads = [number for number, _ in found], {address for row in text for address in _addresses_in(row)}
    once = {address for one in earlier for address in cited(one)}
    end = sources(body)[1]
    under = {start for (start, _), (after, row) in zip(rows, rows[1:]) if start in at and after not in at and row.strip() and after < end}
    gone = [line for line in lines if line.number not in notes and line.address not in leads and line.address in once
            and line.start not in under]
    left = [line for line in lines if line not in gone]
    kept = {line.number: line.address for line in left}
    mixed = bool(under) or any(row.strip() and start not in at and lines[0].start < start < lines[-1].start for start, row in rows if lines)
    unread = any(start not in at and re.match(r"\s*\d+[.)]\s", row) for start, row in _raw_source_lines(body))
    sure = alone and not mixed and not unread and all(kept[n] == address if n in kept else n > len(left) for n, address in found)
    anew = sure and (bool(back) or sorted(kept) != list(range(1, len(left) + 1)))
    order = sorted(left, key=lambda line: notes.index(line.number) if line.number in notes else len(notes)) if anew else left
    new = {line.number: n for n, line in enumerate(order, 1)} if anew else {}
    places, out = iter(order), []
    for start, row in rows:
        if start not in at:
            out.append(NOTE.sub(lambda m: f"[{new.get(int(m[1]), m[1])}]({m[2]})", row))
        elif not anew:
            if all(line.start != start for line in gone):
                out.append(row)
        elif (line := next(places, None)) is not None:
            out.append(re.sub(r"\d+", str(new[line.number]), line_of(body, line.start), count=1))
    whole = "\n".join(out)
    return Tidied(whole, tuple(gone), tuple(back), anew and any(number != n for number, n in new.items()))


def _put_back(body: str, basis: str, earlier: list[str]) -> tuple[str, list[SourceLine]]:
    """(``body`` with the lines of the sources that new notes lead to and that went in an earlier version, these lines), as
    the latest version had them where number and address are those of the note, or else the address. They get numbers of
    their own, and the notes with them. A source taken out of this text just now does not come back."""
    here = {line.address for text in (body, basis) for line in source_lines(text)} | cited(basis)
    highest = max((int(m[1]) for _, row in _raw_source_lines(body) if (m := re.match(r"\s*(\d{1,4})[.)]\s", row))), default=0)
    once = [(line, line_of(text, line.start)) for text in reversed(earlier) for line in source_lines(text)]
    new: dict[tuple[int, str], int] = {}
    added: dict[tuple[str, str], str] = {}          # address and name: one source may have had several numbers
    for number, address in dict.fromkeys(_notes(body)):
        same = [] if address in here else [(line, row) for line, row in once if line.address == address]
        if not same:
            continue
        line, row = next((one for one in same if one[0].number == number), same[0])
        source = (address, line.label)
        if source not in added:
            added[source] = re.sub(r"\d+", str(highest + len(added) + 1), row, count=1)
        new[number, address] = source_line(added[source]).number
    if not added:
        return body, []
    listed, back = {line.start for line in source_lines(body)}, [source_line(row) for row in added.values()]
    body = "\n".join(row if start in listed else NOTE.sub(
        lambda m: f"[{new.get((int(m[1]), m[2]), m[1])}]({m[2]})", row) for start, row in _rows(body))
    lines, (first, last) = source_lines(body), sources(body)
    if not lines and first == last:
        return body.rstrip("\n") + f"\n\n{SOURCES}\n\n" + "\n".join(added.values()) + "\n", back
    end = (lines[-1].start if lines else first) + len(line_of(body, lines[-1].start if lines else first))
    while lines and end + 1 < last and line_of(body, end + 1).strip():     # words under the last source stay under it
        end += 1 + len(line_of(body, end + 1))
    return body[:end] + ("\n" if lines else "\n\n") + "\n".join(added.values()) + ("" if lines else "\n") + body[end:], back


def _notes(body: str) -> list[tuple[int, str]]:
    """(number, address) of every note in the text, not those in the lines of the sources."""
    listed = {line.start for line in source_lines(body)}
    return [(int(number), address) for start, row in _rows(body) if start not in listed for number, address in NOTE.findall(row)]


def _rows(body: str):
    """(where it begins, the line) of every line."""
    here = 0
    for row in body.split("\n"):
        yield here, row
        here += len(row) + 1


def line_of(body: str, start: int) -> str:
    """The whole line that begins there."""
    end = body.find("\n", start)
    return body[start:] if end < 0 else body[start:end]


def left_out(old: str, new: str, own: frozenset[str]) -> list[str]:
    """The sentences and headings of ``old`` that ``new`` does not hold in these words any more: changed or gone. Not the
    locked quotes and the list of sources (``flowtext.compare_rewrite`` says of these)."""
    now = {piece.key for run in _runs(_prose(new)) for piece in run}
    text = _prose(old)
    first, last = sources(text)
    text = text[:first] + text[last:]
    return [text[piece.start:piece.end] for run in _runs(text) for piece in run
            if piece.key not in now and piece.key not in own and not _LOCKED.fullmatch(piece.key)]


def notes_moved(old: str, new: str) -> list[tuple[str, bool]]:
    """(its words, whether that can be right) of every sentence that stands in both texts in the same words, with other notes in ``new``
    than in any place of ``old``. It can be right if it kept its own and got only notes that stood in the same paragraph, as one note for a
    whole paragraph does when the sentence that had it was cut. A sentence said twice may have the notes of both."""
    def noted(body: str) -> list[tuple[str, str, frozenset[str]]]:
        return [(_key(words, line), words, frozenset(number for number, _ in NOTE.findall(words))) for line, words in pieces(body)]
    before, beside = {}, {}
    for paragraph in re.split(r"\n{2,}", old):
        found = noted(paragraph)
        for key, _, notes in found:
            before.setdefault(key, set()).add(notes)
            beside.setdefault(key, set()).update(*(others for _, _, others in found))
    out = []
    for key, words, notes in noted(new):
        if key in before and notes not in before[key] and notes != frozenset().union(*before[key]):
            out.append((words, any(kept <= notes for kept in before[key]) and notes <= beside[key]))
    return out


def pieces(body: str) -> list[tuple[str, str]]:
    """(the sort of its line as in ``_Piece``, its words as they stand there) of every sentence, heading, table, picture and
    conversation of ``body``. Not the locked quotes, the heading of the list of the sources and its lines (``source_line``);
    what else is written there is text like any other."""
    (first, last), found = sources(body), []
    text = body[:first] + "\n".join(
        " " * len(line) if line.strip() == SOURCES or source_line(line) else line for line in body[first:last].split("\n")) + body[last:]
    for piece in (piece for run in _runs(text) for piece in run):
        words = text[piece.start:piece.end]
        if found and flowtext.LABEL.fullmatch(words):       # what a passage is marked as belongs to its last sentence
            found[-1] = (*found[-1][:2], piece.end)
        elif re.search(r"\w", CLAIM.sub("", words)):
            found.append((piece.line, piece.start, piece.end))
    return [(line, text[start:end]) for line, start, end in found]


def sentences_with(body: str, number: int) -> list[str]:
    """Per place of a note with this number in the text, in its order: the sentence it stands in (of a table the row),
    without its notes. Notes in the list of the sources do not count."""
    return [NOTE.sub("", line).strip() for sort, words in pieces(body) for line in (words.split("\n") if sort == "|" else [words])
            for note, _ in NOTE.findall(line) if int(note) == number]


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
