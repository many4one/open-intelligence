"""History of each Vorschrift across the versions (Fassungen) of a law, without a model.

Consecutive versions are compared Vorschrift by Vorschrift (structure from
``comparison.structure``). A Vorschrift of the later version is matched (Zuordnung) to one of
the earlier version by heading and shared wording; the number is only a hint, so a
renumbered Vorschrift keeps its history. Terms as in CONTEXT.md.

- **Zuordnung:** pairs are ranked by word similarity (plus the same title, plus the same
  number) and taken one-to-one, best first. A match is *certain* when the titles agree and at
  least half the wording is shared, or when 80 % is shared; otherwise it is a proposal a
  person confirms.
- **Split and merge:** a Vorschrift left without a match whose wording lies mostly (60 %)
  inside a matched one is shown as split from it (new) or merged into it (struck out),
  never silently assigned to either side.
- **Zustand:** unverändert when every word is the same, geändert when at least one differs
  (title included, number excluded); page headers, page numbers and hyphenation at line or
  page ends do not count. neu and gestrichen when there is no match.

Similarity and diffs are computed on words (``words``: case-folded, hyphens between letters and
hyphenation at line ends joined). A difference is classed by ``compare_words``: only spacing
between the same letters is an extraction artefact (no change), a listed spelling written apart or
together is a spelling change (redaktionell geändert), anything else is a change of wording.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from difflib import SequenceMatcher
from enum import StrEnum
import re

from open_intelligence.comparison import amendments, massgaben as massgaben_mod, structure as structure_mod
from open_intelligence.documents import reuse

VERSION = "history-v1"
MIN_SIMILARITY = 0.3
CERTAIN_WITH_TITLE = 0.5
CERTAIN_WITHOUT_TITLE = 0.8
PART_OF = 0.6


class State(StrEnum):
    """Zustand of a Vorschrift, Anlage or geänderte Vorschrift in a version (CONTEXT.md). The value
    is the German name, as shown and as written to the result."""
    FIRST = "erste Fassung"
    NEW = "neu"
    CHANGED = "geändert"
    EDITORIAL = "redaktionell geändert"  # only the spelling differs, by a rule below
    UNCHANGED = "unverändert"
    REMOVED = "gestrichen"                # a Vorschrift or Anlage only
    NEWLY_AMENDED = "neu geändert"        # a geänderte Vorschrift only
    AMENDMENT_DROPPED = "Änderung entfallen"  # a geänderte Vorschrift only: the version no longer amends it
    BY_MASSGABE = "durch Maßgabe geändert"


CHANGED_STATES = frozenset({State.CHANGED, State.EDITORIAL})
_ONLY_PROVISIONS = frozenset({State.NEW, State.REMOVED})
_ONLY_AMENDED = frozenset({State.NEWLY_AMENDED, State.AMENDMENT_DROPPED})

# Lines a page break adds in Bundestag and Bundesrat printed matter, ministry drafts and the
# Federal Law Gazette ("Bundesgesetzblatt Jahrgang 2026 Teil I Nr. 156, ausgegeben zu Bonn am …",
# "Seite 2 von 24").
GAZETTE_HEAD = r"Bundesgesetzblatt Jahrgang \d{4} Teil I{1,2} Nr\. \d+, ausgegeben zu Bonn am \d{1,2}\. [A-Za-zä]+ \d{4}"
_HEADER_PART = (r"(?:Drucksache \d+/\d+|Deutscher Bundestag|[-–][ \t]*\d+\.?(?:[ \t]*Wahlperiode)?(?:[ \t]*[-–])?"
                r"|Seite \d+(?: von \d+)?|Bearbeitungsstand:[^\n]*|Vorabfassung – wird durch die lektorierte Fassung ersetzt\."
                rf"|{GAZETTE_HEAD})")
# A run of spaces belongs to one place of each pattern only, so a long line that is no header is
# refused in linear time (Paket 5, abdeckung-3).
_HEADER = re.compile(rf"[ \t]*(?:{_HEADER_PART}[ \t]*)+")
_PAGE_PREFIX = re.compile(r"^[ \t]*[-–][ \t]*\d+(?:[ \t]*[-–])?[ \t]*(?=\S)")


@dataclass(frozen=True)
class Reading:
    """A version's text read once: its structure (Artikel, Vorschriften, Anlagen, Begründung) and
    the Änderungen of its amending Artikel."""
    structure: structure_mod.Structure
    instructions: tuple[amendments.Instruction, ...]


def read(text: str) -> Reading:
    """The reading of a version's text. A version holds its reading for its lifetime (``Version``),
    and a comparison run hands it to every step that needs it (history, Maßgaben, references, the
    stored result), so each text is read once; nothing is cached across runs."""
    parsed = structure_mod.parse(text)
    return Reading(parsed, tuple(amendments.read(text, parsed)))


@dataclass(frozen=True)
class Version:
    key: str
    kind: str
    date: str | None
    text: str
    sha256: str = ""
    # Read once when the version is made, unless the caller has already read its text.
    reading: Reading | None = field(default=None, repr=False, compare=False)

    def __post_init__(self):
        if self.reading is None:
            object.__setattr__(self, "reading", read(self.text))


def clean(segment: str) -> str:
    """The segment without the lines a page break inserts: header lines (also when a list
    letter such as "c)" stands between them), page numbers, and a page number merged into the
    first line ("- 23 9.")."""
    kept, in_header = [], False
    for line in segment.split("\n"):
        if "\f" in line:
            in_header, line = True, line.replace("\f", "")
        if _HEADER.fullmatch(line):
            continue
        if in_header:
            if not line.strip():
                continue
            stripped = _PAGE_PREFIX.sub("", line)
            in_header, line = stripped != line, stripped
        kept.append(line)
    return "\n".join(kept)


@dataclass
class _Provision:
    article: str | None
    number: str
    title: str
    start: int
    end: int
    norms: list[str]
    words: list
    kind: str = "vorschrift"
    body: str = ""  # the text without its heading line and page headers, as shown and compared

    def ref(self, version: str) -> dict:
        return {"version": version, "article": self.article, "number": self.number}


def _provisions(version: Version) -> list[_Provision]:
    found, text = [], version.text
    for p in version.reading.structure.units():
        newline = text.find("\n", p.start, p.end)
        body = clean(text[newline + 1 if newline >= 0 else p.end:p.end]).strip()  # without the heading line
        found_words = words(body)
        found.append(_Provision(p.article, p.number, p.title, p.start, p.end, [w.norm for w in found_words],
                                found_words, p.kind, body))
    return found


def _norm_title(title: str) -> str:
    return " ".join(t.norm for t in reuse.tokens(title))


def _compare(a: _Provision, b: _Provision) -> tuple[float, float, float] | None:
    """(similarity, share of a inside b, share of b inside a), or None when hardly related."""
    if not a.norms or not b.norms or a.kind != b.kind:  # a § is never matched to an annex
        return None
    shared = set(a.norms) & set(b.norms)
    if len(shared) < MIN_SIMILARITY * min(len(set(a.norms)), len(set(b.norms))):
        return None
    matcher = SequenceMatcher(None, a.norms, b.norms, autojunk=False)
    equal = sum(block.size for block in matcher.get_matching_blocks())
    return 2 * equal / (len(a.norms) + len(b.norms)), equal / len(a.norms), equal / len(b.norms)


# A word is letters and digits; a hyphen or soft hyphen between letters (also at a line end) and a
# hyphen at a line end before a lower-case letter join, as the text-reuse comparison reads them.
_WORD = re.compile(r"\w+(?:(?:(?<=[^\W\d_])[-\u00ad][ \t]*(?:\r?\n[ \t]*)*(?=[^\W\d_])"
                   r"|-[ \t]*(?:\r?\n[ \t]*)+(?=[a-zäöüß]))\w+)*")
_JOIN = re.compile(r"[-\u00ad][ \t]*(?:\r?\n[ \t]*)*")
_SHOWN_BREAK = re.compile(r"\u00ad[ \t]*(?:\r?\n[ \t]*)*|-[ \t]*(?:\r?\n[ \t]*)+")
# Words written apart or together, both printed in German law texts (Getrennt- und Zusammenschreibung
# that the spelling rules allow): such a difference is a spelling change. Any other difference that is
# only a space between the same letters ("Abga benordnung") comes from the text extraction.
_SPELLING = re.compile(r"zu grunde|auf grund|darauf folgend\w*|bereit zu stellen|zu gunsten|zu lasten|mit hilfe"
                       r"|an hand|in frage|zu folge|im stande|in stand")
_PEEL = 8  # tokens looked at from each end of a differing block


@dataclass(frozen=True)
class Word:
    norm: str   # case-folded, joined at hyphens between letters
    shown: str  # as printed, without line-break and soft hyphens
    start: int  # character offsets in the text the word was read from
    end: int
    spaced: bool = False  # only white space stands between this word and the one before


def words(text: str, start: int = 0) -> list[Word]:
    """The words of ``text`` from ``start`` on, as compared between versions and shown in a diff."""
    found, previous = [], None
    for m in _WORD.finditer(text, start):
        spaced = previous is not None and not text[previous:m.start()].strip()
        found.append(Word(_JOIN.sub("", m.group()).casefold(), _SHOWN_BREAK.sub("", m.group()), m.start(), m.end(),
                          spaced))
        previous = m.end()
    return found


def _joinable(words: list[str], spaced: list[bool], i1: int, i: int) -> bool:
    """Whether words i1 … i-1 consist of letters only and stand apart by white space only (no comma,
    no other sign between): only then can a space be an artefact of the extraction. Digits never are
    ("1 800 3 000" is not "18003000")."""
    return all(words[k].isalpha() for k in range(i1, i)) and all(spaced[k] for k in range(i1 + 1, i))


def _same_letters(a: list[str], b: list[str], i1, i2, j1, j2, a_spaced, b_spaced):
    """(i, j) of the shortest prefix of both blocks with the same letters, where the words of each
    side are separated by white space only, or None."""
    for i in range(i1 + 1, min(i2, i1 + _PEEL) + 1):
        if not _joinable(a, a_spaced, i1, i):
            break
        left = "".join(a[i1:i])
        for j in range(j1 + 1, min(j2, j1 + _PEEL) + 1):
            if not _joinable(b, b_spaced, j1, j):
                break
            right = "".join(b[j1:j])
            if right == left:
                return i, j
            if len(right) >= len(left):
                break
    return None


def _same_suffix(a, b, i1, i2, j1, j2, a_spaced, b_spaced):
    """(i, j) where the shortest suffix of both blocks with the same letters starts, or None."""
    def back(spaced):  # reversed: word k is "spaced" when it and the next word stand apart by white space
        return [False] + spaced[:0:-1]
    found = _same_letters(a[::-1], b[::-1], len(a) - i2, len(a) - i1, len(b) - j2, len(b) - j1,
                          back(a_spaced), back(b_spaced))
    return (len(a) - found[0], len(b) - found[1]) if found else None


def _spelling_or_extraction(a: list[str], b: list[str]) -> str:
    longer = a if len(a) > len(b) else b
    return "spelling" if _SPELLING.fullmatch(" ".join(longer)) else "extraction"


def compare_words(a: list[str], b: list[str], a_spaced: list[bool] | None = None,
                  b_spaced: list[bool] | None = None) -> list[tuple[str, int, int, int, int]]:
    """Opcodes over two lists of normalised words, each with a kind: ``equal``; ``extraction``
    (the same letters, only spaces differ: an artefact of the text extraction, no change);
    ``spelling`` (a spelling both forms of which are printed, see ``_SPELLING``); ``wording``
    (any other difference). A differing block is split so that a spacing difference next to a
    changed word stays apart from it ("Abga benordnung weiterhin" / "Abgabenordnung sofort").
    Words count as the same letters only where white space alone separates them (``a_spaced``,
    ``b_spaced`` per word, see ``Word.spaced``): "1, 2" is never "12"."""
    a_spaced = a_spaced if a_spaced is not None else [False] * len(a)
    b_spaced = b_spaced if b_spaced is not None else [False] * len(b)
    found = []
    for op, i1, i2, j1, j2 in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal":
            found.append(("equal", i1, i2, j1, j2))
            continue
        head, tail = [], []
        while i1 < i2 and j1 < j2 and (cut := _same_letters(a, b, i1, i2, j1, j2, a_spaced, b_spaced)):
            head.append((_spelling_or_extraction(a[i1:cut[0]], b[j1:cut[1]]), i1, cut[0], j1, cut[1]))
            i1, j1 = cut
        while i1 < i2 and j1 < j2 and (cut := _same_suffix(a, b, i1, i2, j1, j2, a_spaced, b_spaced)):
            tail.insert(0, (_spelling_or_extraction(a[cut[0]:i2], b[cut[1]:j2]), cut[0], i2, cut[1], j2))
            i2, j2 = cut
        found += head + ([("wording", i1, i2, j1, j2)] if i1 < i2 or j1 < j2 else []) + tail
    return found


@dataclass(frozen=True)
class Difference:
    """A difference between two versions' words that counts: changed wording, or (``spelling``) a
    spelling change. Extraction artefacts are never a Difference."""
    op: str   # replace, delete or insert
    old: str  # words as printed
    new: str
    spelling: bool = False

    def as_dict(self) -> dict:
        return {"op": self.op, "old": self.old, "new": self.new, **({"kind": "Schreibweise"} if self.spelling else {})}


def word_diff(a: list[Word], b: list[Word]) -> tuple[Difference, ...]:
    """The differences of two word lists that count (see ``compare_words``)."""
    op_names = {(True, True): "replace", (True, False): "delete", (False, True): "insert"}
    return tuple(Difference(op_names[(i2 > i1, j2 > j1)], " ".join(w.shown for w in a[i1:i2]),
                            " ".join(w.shown for w in b[j1:j2]), kind == "spelling")
                 for kind, i1, i2, j1, j2 in compare_words([w.norm for w in a], [w.norm for w in b],
                                                           [w.spaced for w in a], [w.spaced for w in b])
                 if kind in ("wording", "spelling"))


def state_of(diff: tuple[Difference, ...]) -> State:
    """unverändert without a difference, redaktionell geändert when only the spelling differs,
    otherwise (or when it cannot be told) geändert."""
    if not diff:
        return State.UNCHANGED
    return State.EDITORIAL if all(d.spelling for d in diff) else State.CHANGED


@dataclass(frozen=True)
class Segment:
    """A piece of a unit's text as shown in one version: ``text`` (unchanged, or an extraction
    artefact), ``wording`` or ``spelling`` (changed against the previous version), or
    ``removed`` / ``removed_spelling`` (words of the previous version that are gone)."""
    kind: str
    text: str


def marked(later: str, a: list[Word], b: list[Word]) -> tuple[Segment, ...]:
    """``later`` (whose words are ``b``) in segments against the previous words ``a``, by the same
    comparison that gives the Zustand (``compare_words``): changed wording and spelling marked,
    removed words kept, extraction artefacts (spacing between the same letters) not marked."""
    out, position = [], 0
    for kind, i1, i2, j1, j2 in compare_words([w.norm for w in a], [w.norm for w in b],
                                              [w.spaced for w in a], [w.spaced for w in b]):
        if j2 > j1:
            out.append(Segment("text", later[position:b[j1].start]))
        if kind in ("wording", "spelling") and i2 > i1:
            out.append(Segment("removed_spelling" if kind == "spelling" else "removed",
                               " ".join(w.shown for w in a[i1:i2])))
        if j2 > j1:
            out.append(Segment(kind if kind in ("wording", "spelling") else "text", later[b[j1].start:b[j2 - 1].end]))
            position = b[j2 - 1].end
    out.append(Segment("text", later[position:]))
    return tuple(out)


_LEAD_NUMBER = re.compile(r"\s*\d+[a-z]?\.")


def instruction_words(text: str, spans: list[dict], kind: str | None, target: str | None) -> tuple[str, list[Word]]:
    """The text of an amended provision's instructions as shown (page headers dropped, one block
    per instruction) and its words as compared: without the instruction number, without the
    leading designation of the § the unit already names ("§ 18 wird …"), and without an instruction
    number the extraction moved there from elsewhere (``blank``)."""
    parts, found, offset = [], [], 0
    for span in spans:
        raw = text[span["start"]:span["end"]]
        for blank_start, blank_end in span.get("blank", ()):
            a, b = blank_start - span["start"], blank_end - span["start"]
            raw = raw[:a] + " " * (b - a) + raw[b:]
        part = clean(raw).strip()
        skip = _LEAD_NUMBER.match(part).end() if span.get("sub") is None and _LEAD_NUMBER.match(part) else 0
        if kind == "§" and target and (designation := re.compile(rf"\s*§\s*{re.escape(target)}\b").match(part, skip)):
            skip = designation.end()
        part_words = words(part, skip)
        found += [Word(w.norm, w.shown, w.start + offset, w.end + offset, w.spaced and n > 0)
                  for n, w in enumerate(part_words)]
        parts.append(part)
        offset += len(part) + 2
    return "\n\n".join(parts), found


def _similarity(a: _Provision, b: _Provision) -> float:
    if not a.norms or not b.norms:
        return 0.0
    matcher = SequenceMatcher(None, a.norms, b.norms, autojunk=False)
    return 2 * sum(block.size for block in matcher.get_matching_blocks()) / (len(a.norms) + len(b.norms))


def _match(earlier: list[_Provision], later: list[_Provision], same: set = frozenset(),
           different: set = frozenset()):
    """One-to-one links (index a, index b, similarity, same title) and the comparisons.
    Pairs a person declared the same are linked first; pairs declared different never are."""
    compared, ranked = {}, []
    for i, a in enumerate(earlier):
        for j, b in enumerate(later):
            values = _compare(a, b)
            if values is None:
                continue
            compared[i, j] = values
            same_title = _norm_title(a.title) == _norm_title(b.title)
            if (i, j) not in different and (values[0] >= MIN_SIMILARITY
                                            or (same_title and values[0] >= MIN_SIMILARITY / 3)):
                score = values[0] + (0.2 if same_title else 0) + (0.05 if a.number == b.number else 0)
                ranked.append((score, i, j, values[0], same_title))
    links, used_a, used_b = [], set(), set()
    for i, j in sorted(same):
        if i not in used_a and j not in used_b:
            a, b = earlier[i], later[j]
            similarity = compared[i, j][0] if (i, j) in compared else _similarity(a, b)
            links.append((i, j, similarity, _norm_title(a.title) == _norm_title(b.title)))
            used_a.add(i)
            used_b.add(j)
    for _, i, j, similarity, same_title in sorted(ranked, key=lambda r: (-r[0], r[1], r[2])):
        if i not in used_a and j not in used_b:
            links.append((i, j, similarity, same_title))
            used_a.add(i)
            used_b.add(j)
    return links, compared


def _byte_offsets(text: str, positions: set[int]) -> dict[int, int]:
    offsets, previous, total = {}, 0, 0
    for position in sorted(positions):
        total += len(text[previous:position].encode("utf-8"))
        offsets[position], previous = total, position
    return offsets


def unit_key(article: str | None, number: str) -> str:
    """How a decision names a Vorschrift or annex: ``1/12``, ``1/Anlage 2``, ``/3`` without Artikel."""
    return f"{article or ''}/{number}"


def _decided(decisions, earlier: Version, later: Version, a_units: list[_Provision], b_units: list[_Provision]):
    """(pairs declared the same -> decision record, pairs declared different) between two versions."""
    a_index = {unit_key(p.article, p.number): i for i, p in enumerate(a_units)}
    b_index = {unit_key(p.article, p.number): j for j, p in enumerate(b_units)}
    same, different = {}, set()
    for d in decisions or ():
        if d["earlier"]["sha256"] != earlier.sha256 or d["later"]["sha256"] != later.sha256:
            continue
        pair = (a_index.get(d["earlier"]["unit"]), b_index.get(d["later"]["unit"]))
        if None in pair:
            continue  # the text no longer has this unit: the decision does not apply
        if d["decision"] == "same":
            same[pair] = d
        else:
            different.add(pair)
    return same, different


_ENACTING = re.compile(r"das\s+folgende\s+Gesetz\s+beschlossen")
_INSTRUCTIONS_ONLY = re.compile(r"mit\s+(?:den\s+)?(?:beigefügten|folgenden)\s+Maßgaben")
ONLY_MASSGABEN = "nur Maßgaben (Änderungen), kein Volltext"


def _unreadable(version: Version, units: list, others_have_units: bool) -> str | None:
    """Why a version cannot be read as a complete text of the law, or None. A Gesetzesbeschluss
    "mit beigefügten Maßgaben" holds only amending instructions to the bill; reading it as a
    version would report every Vorschrift as struck out."""
    head = version.text[:6000]
    if _INSTRUCTIONS_ONLY.search(head) and not _ENACTING.search(version.text):
        return ONLY_MASSGABEN
    if not units and others_have_units:
        return "keine Vorschrift erkannt"
    return None


# --- The history (Verlauf) as typed values ---------------------------------------------------
#
# ``History.as_dict`` writes the result format ``open-intelligence/comparison/v1`` (ergebnis.json)
# exactly as before the types existed: keys, their order and their presence are part of that format.


@dataclass(frozen=True)
class Ref:
    """A Vorschrift or Anlage named in one version."""
    version: str
    article: str | None
    number: str

    def as_dict(self) -> dict:
        return {"version": self.version, "article": self.article, "number": self.number}


@dataclass(frozen=True)
class Link:
    """The Zuordnung of a step to the step before it: proposed (``certain`` False) or certain,
    possibly by a person's decision."""
    source: Ref
    similarity: float
    same_title: bool
    certain: bool
    decided: dict | None = None  # {decision, by, at} of a person's confirmation

    def as_dict(self) -> dict:
        return {"from": self.source.as_dict(), "similarity": self.similarity, "same_title": self.same_title,
                "certain": self.certain, **({"decided": self.decided} if self.decided else {})}


@dataclass(frozen=True)
class Position:
    """Where a Vorschrift or Anlage stands in a version: character and byte offsets of the whole
    unit, heading line included."""
    kind: str  # "vorschrift" or "anlage"
    article: str | None
    number: str
    title: str
    start: int
    end: int
    byte_start: int
    byte_end: int

    def as_dict(self) -> dict:
        return {"kind": self.kind, "article": self.article, "number": self.number, "title": self.title,
                "start": self.start, "end": self.end, "byte_start": self.byte_start, "byte_end": self.byte_end}


@dataclass(frozen=True)
class Heading:
    """A Vorschrift or Anlage named by a version that has no text of its own (a Gesetzesbeschluss
    with Maßgaben): what the previous version calls it."""
    kind: str
    article: str | None
    number: str
    title: str

    def as_dict(self) -> dict:
        return {"kind": self.kind, "article": self.article, "number": self.number, "title": self.title}


@dataclass(frozen=True)
class Span:
    """One Änderung (or lettered sub-item) that amends a geänderte Vorschrift, in a version."""
    article: str | None
    number: str
    sub: str | None
    start: int
    end: int
    byte_start: int
    byte_end: int
    number_inferred: bool = False
    blank: tuple[tuple[int, int], ...] = ()  # an instruction number the extraction moved here

    def as_dict(self) -> dict:
        return {"article": self.article, "number": self.number, "sub": self.sub, "start": self.start, "end": self.end,
                **({"number_inferred": True} if self.number_inferred else {}),
                **({"blank": [list(b) for b in self.blank]} if self.blank else {}),
                "byte_start": self.byte_start, "byte_end": self.byte_end}


@dataclass(frozen=True)
class Step:
    """The Zustand of a chain's unit in one version, against the previous version. A Vorschrift or
    Anlage present in the version has a ``position``; a geänderte Vorschrift the version amends has
    its ``instructions``. A step of a Gesetzesbeschluss with Maßgaben has neither: it names the
    ``massgaben`` that change the unit, or is ``carried`` (adopted unchanged); a Vorschrift there
    keeps the ``heading`` of the previous version. Any other step without position or instructions
    is gestrichen or Änderung entfallen. ``diff`` is None where nothing was compared."""
    state: State
    position: Position | None = None
    instructions: tuple[Span, ...] = ()
    diff: tuple[Difference, ...] | None = None
    link: Link | None = None
    renumbered_from: str | None = None
    split_from: Ref | None = None
    merged_into: Ref | None = None
    heading: Heading | None = None
    massgaben: tuple[str, ...] | None = None  # numbers of the Maßgaben that change the unit
    carried: bool = False
    # The text as shown in this version (a Vorschrift without its heading line; the Änderungen of a
    # geänderte Vorschrift), marked against the previous version where ``compared``. Not written
    # to the result format, only shown.
    shown: tuple[Segment, ...] = field(default=(), compare=False, repr=False)
    compared: bool = False
    # A reading aid, not a Zustand: a geänderte Vorschrift amended again after a gap (neu geändert)
    # is marked against ``since``, the last version that amended it, instead of the previous one.
    since: str | None = None

    @property
    def present(self) -> bool:
        """Whether the unit stands in (or is amended by) this version."""
        return self.state not in (State.REMOVED, State.AMENDMENT_DROPPED)

    @property
    def by_massgabe(self) -> bool:
        """Whether the step is one of a Gesetzesbeschluss with Maßgaben (no text of its own)."""
        return self.massgaben is not None or self.carried

    def as_dict(self) -> dict:
        diff = {} if self.diff is None else {"diff": [d.as_dict() for d in self.diff]}
        if self.by_massgabe:
            return {**(self.heading.as_dict() if self.heading else {}), "state": str(self.state),
                    **({"massgaben": list(self.massgaben)} if self.massgaben is not None else {}),
                    **({"carried": True} if self.carried else {})}
        if self.position is not None:
            return {**self.position.as_dict(), "state": str(self.state), **diff,
                    **({"link": self.link.as_dict()} if self.link else {}),
                    **({"renumbered_from": self.renumbered_from} if self.renumbered_from else {}),
                    **({"split_from": self.split_from.as_dict()} if self.split_from else {})}
        if self.instructions:
            return {"state": str(self.state), "instructions": [i.as_dict() for i in self.instructions], **diff}
        return {"state": str(self.state), **({"merged_into": self.merged_into.as_dict()} if self.merged_into else {})}


@dataclass(frozen=True)
class Amended:
    """What a chain of a geänderte Vorschrift follows: the amended law and the unit in it."""
    unit: str      # "BGB|§ 356b"
    label: str     # "BGB § 356b"
    law_key: str
    kind: str      # "§", "Artikel §", "Artikel", "Anlage" or "sonstige"
    target: str | None


@dataclass(frozen=True)
class Chain:
    """The Verlauf of one Vorschrift, Anlage or geänderte Vorschrift: one step per version (None
    where the unit does not occur, before it appears or after it ended). A split starts a chain of
    its own (``split_from``); a merge ends one (``merged_into``); a chain never branches."""
    id: str
    steps: tuple[Step | None, ...]
    amended: Amended | None = None

    def __post_init__(self):
        wrong = _ONLY_PROVISIONS if self.amended else _ONLY_AMENDED
        for step in self.steps:
            if step and step.state in wrong:
                raise ValueError(f"chain {self.id}: {step.state} is no state of "
                                 f"{'a geänderte Vorschrift' if self.amended else 'a Vorschrift or Anlage'}")

    @property
    def kind(self) -> str:
        """"amended", or the kind of the Vorschrift or Anlage ("vorschrift", "anlage")."""
        if self.amended:
            return "amended"
        return next(s.position.kind for s in self.steps if s and s.position)

    def as_dict(self) -> dict:
        steps = [s.as_dict() if s else None for s in self.steps]
        if self.amended:
            a = self.amended
            return {"id": self.id, "unit": a.unit, "label": a.label, "law_key": a.law_key, "kind": a.kind,
                    "target": a.target, "steps": steps}
        return {"steps": steps, "id": self.id}


@dataclass(frozen=True)
class History:
    """The Verläufe of a law across its versions (earliest first): of its Vorschriften and Anlagen
    (``chains``) and of the geänderte Vorschriften of its amending Artikel (``amended``).
    ``versions`` are the keys of the versions read, a Gesetzesbeschluss with Maßgaben last;
    ``skipped`` the versions left out, with the reason; ``massgaben`` what the Maßgaben change."""
    versions: tuple[str, ...]
    chains: tuple[Chain, ...]
    amended: tuple[Chain, ...] = ()
    skipped: tuple[tuple[str, str], ...] = ()  # (version key, reason)
    massgaben: dict | None = None  # {method, version, items, unresolved} (massgaben.read)

    def as_dict(self) -> dict:
        return {"method": VERSION, "versions": list(self.versions),
                "skipped": [{"version": v, "reason": r} for v, r in self.skipped],
                "parameters": {"min_similarity": MIN_SIMILARITY, "certain_with_title": CERTAIN_WITH_TITLE,
                               "certain_without_title": CERTAIN_WITHOUT_TITLE, "part_of": PART_OF},
                "chains": [c.as_dict() for c in self.chains],
                **({"massgaben": self.massgaben} if self.massgaben is not None else {}),
                "amended": {"method": VERSION, "versions": list(self.versions),
                            "chains": [c.as_dict() for c in self.amended]}}

    def renamed(self, ids: dict[str, str]) -> History:
        """The same Verläufe with chain ids changed as ``ids`` says (old -> new)."""
        def rename(chains):
            return tuple(replace(c, id=ids.get(c.id, c.id)) for c in chains)
        return replace(self, chains=rename(self.chains), amended=rename(self.amended))

    def proposals(self) -> list[dict]:
        """What a person should decide: uncertain matches, splits and merges, step by step through
        the versions (T1 → T2 first), in chain order within a step. Each names both sides as
        {version, article, number, title}."""
        titles = {(self.versions[v], s.position.article, s.position.number): s.position.title
                  for chain in self.chains for v, s in enumerate(chain.steps) if s and s.position}

        def side(ref: Ref) -> dict:
            return {**ref.as_dict(), "title": titles.get((ref.version, ref.article, ref.number), "")}

        found = []
        for chain in self.chains:
            for v, step in enumerate(chain.steps):
                if not step:
                    continue
                here = Ref(self.versions[v], step.position.article if step.position else None,
                           step.position.number if step.position else None)
                if step.link and not step.link.certain:
                    found.append({"kind": "match", "earlier": side(step.link.source), "later": side(here),
                                  "similarity": step.link.similarity})
                if step.split_from:
                    found.append({"kind": "split", "earlier": side(step.split_from), "later": side(here)})
                if step.merged_into:
                    previous = chain.steps[v - 1].position
                    found.append({"kind": "merge", "earlier": side(Ref(self.versions[v - 1], previous.article,
                                                                       previous.number)),
                                  "later": side(step.merged_into)})
        return sorted(found, key=lambda p: self.versions.index(p["later"]["version"]))


def _position(p: _Provision, offsets: dict[int, int]) -> Position:
    return Position(p.kind, p.article, p.number, p.title, p.start, p.end, offsets[p.start], offsets[p.end])


def build(versions: list[Version], decisions=()) -> History:
    """The Verläufe of a law across its versions, in the order given (earliest first): Vorschriften
    and Anlagen matched by heading and wording, geänderte Vorschriften by law and number.
    ``decisions`` are a person's confirmations ("same") and rejections ("different") of matches,
    naming each side by the version's SHA-256 and ``unit_key``. Versions that are not a readable
    complete text are left out and listed under ``skipped``, except a Gesetzesbeschluss with
    Maßgaben after the last complete version: its Maßgaben become the last step of every Verlauf
    (G1b)."""
    kept, skipped, chains = _provision_chains(versions, decisions)
    amended = _amended_chains(kept)
    massgaben = None
    only_massgaben = {key for key, reason in skipped if reason == ONLY_MASSGABEN}
    last = next((v for v in reversed(versions) if v.key in only_massgaben), None)
    if last and kept and versions.index(last) > versions.index(kept[-1]):
        massgaben = _apply_massgaben(chains, amended, last, kept[-1], len(kept) + 1)
        kept, skipped = kept + [last], [s for s in skipped if s[0] != last.key]
    return History(tuple(v.key for v in kept),
                   tuple(Chain(f"V{number}", tuple(steps)) for number, steps in enumerate(chains, 1)),
                   tuple(Chain(f"A{number}", tuple(steps), unit) for number, (unit, steps) in enumerate(amended, 1)),
                   tuple(skipped), massgaben)


def _provision_chains(versions: list[Version], decisions) -> tuple[list[Version], list, list[list]]:
    """(versions kept, versions skipped with the reason, the steps of each chain of Vorschriften
    and Anlagen)."""
    all_parsed = [_provisions(v) for v in versions]
    # A version is readable when it has Vorschriften or amending instructions (G1b) like the others.
    has_units = [bool(units) or bool(v.reading.instructions) for v, units in zip(versions, all_parsed)]
    reasons = [_unreadable(v, [True] if has else [], any(has_units)) for v, has in zip(versions, has_units)]
    skipped = [(v.key, r) for v, r in zip(versions, reasons) if r]
    versions = [v for v, r in zip(versions, reasons) if not r]
    parsed = [units for units, r in zip(all_parsed, reasons) if not r]
    offsets = [_byte_offsets(v.text, {x for p in ps for x in (p.start, p.end)}) for v, ps in zip(versions, parsed)]
    count = len(versions)
    chains: list[list[Step | None]] = []  # the steps of each chain, filled version by version
    current: dict[int, list] = {}  # index of a provision in the previous version -> its chain
    for j, p in enumerate(parsed[0] if parsed else []):
        chain = [Step(State.FIRST, _position(p, offsets[0]), shown=(Segment("text", p.body),))] + [None] * (count - 1)
        chains.append(chain)
        current[j] = chain
    for v in range(1, count):
        earlier, later = parsed[v - 1], parsed[v]
        same, different = _decided(decisions, versions[v - 1], versions[v], earlier, later)
        links, compared = _match(earlier, later, set(same), different)
        linked_a = {i: (j, s, t) for i, j, s, t in links}
        linked_b = {j: i for i, j, _, _ in links}
        following: dict[int, list] = {}
        for i, (j, similarity, same_title) in sorted(linked_a.items()):
            a, b = earlier[i], later[j]
            certain = ((i, j) in same or (same_title and similarity >= CERTAIN_WITH_TITLE)
                       or similarity >= CERTAIN_WITHOUT_TITLE)
            link = Link(Ref(versions[v - 1].key, a.article, a.number), round(similarity, 3), same_title, certain,
                        {k: same[i, j][k] for k in ("decision", "by", "at")} if (i, j) in same else None)
            renumbered = None
            if (a.article, a.number) != (b.article, b.number):
                renumbered = a.number if a.article == b.article else f"Artikel {a.article} § {a.number}"
            diff = word_diff(a.words, b.words)
            chain = current[i]
            chain[v] = Step(state_of(diff), _position(b, offsets[v]), diff=diff, link=link, renumbered_from=renumbered,
                            shown=marked(b.body, a.words, b.words), compared=True)
            following[j] = chain
        for i, a in enumerate(earlier):
            if i in linked_a:
                continue
            into = max(((compared[i, j][1], j) for j in linked_b if (i, j) in compared), default=None)
            merged = (Ref(versions[v].key, later[into[1]].article, later[into[1]].number)
                      if into and into[0] >= PART_OF else None)
            current[i][v] = Step(State.REMOVED, merged_into=merged)
        for j, b in enumerate(later):
            if j in linked_b:
                continue
            source = max(((compared[i, j][2], i) for i in linked_a if (i, j) in compared), default=None)
            split = (Ref(versions[v - 1].key, earlier[source[1]].article, earlier[source[1]].number)
                     if source and source[0] >= PART_OF else None)
            chain = [None] * count
            chain[v] = Step(State.NEW, _position(b, offsets[v]), split_from=split, shown=(Segment("text", b.body),))
            chains.append(chain)
            following[j] = chain
        current = following
    return versions, skipped, chains


def _amended_units(version: Version) -> dict[str, dict]:
    """unit key -> {amended, instructions, words} for one version. The words compared are those
    of the unit's instructions without their numbers, so a renumbered instruction is no change."""
    found: dict[str, dict] = {}
    instructions = list(version.reading.instructions)
    moved = [i.moved_from for i in instructions if i.moved_from]
    for unit in amendments.units(instructions):
        spans = [{"article": i.article, "number": i.number, "sub": i.sub, "start": i.start, "end": i.end,
                  **({"number_inferred": True} if i.number_inferred else {}),
                  **({"blank": [list(m) for m in moved if i.start <= m[0] < i.end]}
                     if any(i.start <= m[0] < i.end for m in moved) else {})}
                 for i in unit.instructions]
        unit_text, unit_words = instruction_words(version.text, spans, unit.kind, unit.target)
        found[unit.key] = {"amended": Amended(unit.key, unit.label, unit.law_key, unit.kind, unit.target),
                           "instructions": spans, "words": unit_words, "text": unit_text}
    return found


def _amended_chains(versions: list[Version]) -> list[tuple[Amended, list]]:
    """The geänderte Vorschriften ("BGB § 356b") across the versions with the steps of each, matched
    by law and number (stable in the amended law). States: erste Fassung, neu geändert, geändert,
    redaktionell geändert (only the spelling differs), unverändert, Änderung entfallen (the version
    no longer amends it)."""
    per_version = [_amended_units(v) for v in versions]
    keys = list(dict.fromkeys(key for units in per_version for key in units))
    chains = []
    for key in keys:
        first = next(units[key] for units in per_version if key in units)
        steps, previous, last = [], None, None  # last: (version key, unit) that last amended it
        for index, (version, units) in enumerate(zip(versions, per_version)):
            unit = units.get(key)
            if unit is None:
                steps.append(Step(State.AMENDMENT_DROPPED) if previous is not None else None)
                previous = None
                continue
            offsets = _byte_offsets(version.text, {x for i in unit["instructions"] for x in (i["start"], i["end"])})
            spans = tuple(Span(i["article"], i["number"], i["sub"], i["start"], i["end"], offsets[i["start"]],
                               offsets[i["end"]], bool(i.get("number_inferred")),
                               tuple(tuple(b) for b in i.get("blank", ())))
                          for i in unit["instructions"])
            if previous is None:
                state, diff = (State.FIRST if index == 0 else State.NEWLY_AMENDED), ()
            else:
                diff = word_diff(previous["words"], unit["words"])
                state = state_of(diff)
            # The Zustand is always against the version before: after a gap it is neu geändert. As a
            # reading aid only, the text after a gap is marked against the last version that amended it.
            compared = previous is not None and state in CHANGED_STATES
            since = last[0] if previous is None and last is not None else None
            against = previous if compared else (last[1] if since else None)
            shown = (marked(unit["text"], against["words"], unit["words"]) if against
                     else (Segment("text", unit["text"]),))
            steps.append(Step(state, instructions=spans, diff=diff, shown=shown, compared=compared, since=since))
            previous, last = unit, (version.key, unit)
        chains.append((first["amended"], steps))
    return chains


def _apply_massgaben(chains: list[list], amended: list[tuple[Amended, list]], version: Version,
                     previous: Version, count: int) -> dict:
    """Add ``version`` (a Gesetzesbeschluss with Maßgaben) as the last step of every Verlauf:
    durch Maßgabe geändert where a Maßgabe names the unit, neu geändert for a geänderte Vorschrift a
    Maßgabe adds, otherwise unverändert (adopted unchanged, ``carried``). Returns what the Maßgaben
    change (``History.massgaben``)."""
    found = massgaben_mod.read(version.text, previous.reading)
    touched_units: dict[str, list[str]] = {}
    new_units: dict[str, list[str]] = {}
    touched_provisions: dict[tuple, list[str]] = {}
    for m in found:
        for key in m["units"]:
            touched_units.setdefault(key, []).append(m["number"])
        for key in m["new_units"]:
            new_units.setdefault(key, []).append(m["number"])
        for article, number in m["provisions"]:
            touched_provisions.setdefault((article, number), []).append(m["number"])
    for steps in chains:
        last = steps[-1]
        if not last or last.position is None:
            steps.append(None)
            continue
        p = last.position
        heading = Heading(p.kind, p.article, p.number, p.title)
        numbers = touched_provisions.get((p.article, p.number))
        steps.append(Step(State.BY_MASSGABE, heading=heading, massgaben=tuple(numbers)) if numbers
                     else Step(State.UNCHANGED, heading=heading, carried=True))
    for unit, steps in amended:
        last = steps[-1]
        if unit.unit in touched_units:
            steps.append(Step(State.BY_MASSGABE, massgaben=tuple(touched_units[unit.unit])))
        elif last and last.state != State.AMENDMENT_DROPPED:
            steps.append(Step(State.UNCHANGED, carried=True))
        else:
            steps.append(None)
    known = {unit.unit: steps for unit, steps in amended}
    for key, numbers in new_units.items():
        if key in known:
            known[key][-1] = Step(State.BY_MASSGABE, massgaben=tuple(numbers))
            continue
        law, target = key.split("|", 1)
        unit = Amended(key, massgaben_mod.label(key), law, target.split(" ")[0] if target != "sonstige" else "sonstige",
                       None if target == "sonstige" else target.split(" ", 1)[-1])
        amended.append((unit, [None] * (count - 1) + [Step(State.NEWLY_AMENDED, massgaben=tuple(numbers))]))
    return {"method": massgaben_mod.VERSION, "version": version.key, "items": found,
            "unresolved": [m for m in found if not m["resolved"]]}
