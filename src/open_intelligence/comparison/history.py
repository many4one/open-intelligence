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

from dataclasses import dataclass
from difflib import SequenceMatcher
import re

from open_intelligence.comparison import amendments, structure as structure_mod
from open_intelligence.documents import reuse

VERSION = "history-v1"
MIN_SIMILARITY = 0.3
CERTAIN_WITH_TITLE = 0.5
CERTAIN_WITHOUT_TITLE = 0.8
PART_OF = 0.6
# Only the spelling differs, by a rule below (see Zustand in CONTEXT.md).
EDITORIAL = "redaktionell geändert"

# Lines a page break adds in Bundestag and Bundesrat printed matter, ministry drafts and the
# Federal Law Gazette ("Bundesgesetzblatt Jahrgang 2026 Teil I Nr. 156, ausgegeben zu Bonn am …",
# "Seite 2 von 24").
GAZETTE_HEAD = r"Bundesgesetzblatt Jahrgang \d{4} Teil I{1,2} Nr\. \d+, ausgegeben zu Bonn am \d{1,2}\. [A-Za-zä]+ \d{4}"
_HEADER_PART = (r"(?:Drucksache \d+/\d+|Deutscher Bundestag|[-–][ \t]*\d+\.?[ \t]*(?:Wahlperiode)?[ \t]*[-–]?"
                r"|Seite \d+(?: von \d+)?|Bearbeitungsstand:[^\n]*|Vorabfassung – wird durch die lektorierte Fassung ersetzt\."
                rf"|{GAZETTE_HEAD})")
_HEADER = re.compile(rf"[ \t]*(?:{_HEADER_PART}[ \t]*)+")
_PAGE_PREFIX = re.compile(r"^[ \t]*[-–][ \t]*\d+[ \t]*[-–]?[ \t]*(?=\S)")


@dataclass(frozen=True)
class Version:
    key: str
    kind: str
    date: str | None
    text: str
    sha256: str = ""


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


_COMPOUND = re.compile(r"(?<=[A-Za-zÄÖÜäöüß])-[ \t]*\n?[ \t]*(?=[A-Za-zÄÖÜäöüß])")


def compare_text(text: str) -> str:
    """Text as compared between versions: hyphens between letters left out, so a compound
    reads the same whether written with a hyphen, broken at a line end, or glued by the
    text extraction ("Allgemein-Verbraucher…", "AllgemeinVerbraucher…")."""
    return _COMPOUND.sub("", text)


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

    def ref(self, version: str) -> dict:
        return {"version": version, "article": self.article, "number": self.number}


def _provisions(text: str) -> list[_Provision]:
    found = []
    for p in structure_mod.parse(text).units():
        newline = text.find("\n", p.start, p.end)
        body = clean(text[newline + 1 if newline >= 0 else p.end:p.end]).strip()  # without the heading line
        found_words = words(body)
        found.append(_Provision(p.article, p.number, p.title, p.start, p.end, [w.norm for w in found_words],
                                found_words, p.kind))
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


def word_diff(a: list[Word], b: list[Word]) -> list[dict]:
    """The differences of two word lists that count: changed wording, and spelling changes marked
    ``"kind": "Schreibweise"``. Extraction artefacts are left out."""
    op_names = {(True, True): "replace", (True, False): "delete", (False, True): "insert"}
    return [{"op": op_names[(i2 > i1, j2 > j1)], "old": " ".join(w.shown for w in a[i1:i2]),
             "new": " ".join(w.shown for w in b[j1:j2]), **({"kind": "Schreibweise"} if kind == "spelling" else {})}
            for kind, i1, i2, j1, j2 in compare_words([w.norm for w in a], [w.norm for w in b],
                                                      [w.spaced for w in a], [w.spaced for w in b])
            if kind in ("wording", "spelling")]


def state_of(diff: list[dict]) -> str:
    """unverändert without a difference, redaktionell geändert when only the spelling differs,
    otherwise (or when it cannot be told) geändert."""
    if not diff:
        return "unverändert"
    return EDITORIAL if all(d.get("kind") == "Schreibweise" for d in diff) else "geändert"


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


def _diff(a: _Provision, b: _Provision) -> list[dict]:
    return word_diff(a.words, b.words)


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


def _step(p: _Provision, state: str, offsets: dict[int, int], **extra) -> dict:
    return {"kind": p.kind, "article": p.article, "number": p.number, "title": p.title, "start": p.start, "end": p.end,
            "byte_start": offsets[p.start], "byte_end": offsets[p.end], "state": state, **extra}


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


def _unreadable(version: Version, units: list, others_have_units: bool) -> str | None:
    """Why a version cannot be read as a complete text of the law, or None. A Gesetzesbeschluss
    "mit beigefügten Maßgaben" holds only amending instructions to the bill; reading it as a
    version would report every Vorschrift as struck out."""
    head = version.text[:6000]
    if _INSTRUCTIONS_ONLY.search(head) and not _ENACTING.search(version.text):
        return "nur Maßgaben (Änderungen), kein Volltext"
    if not units and others_have_units:
        return "keine Vorschrift erkannt"
    return None


def build(versions: list[Version], decisions=()) -> dict:
    """Chains of Vorschriften across the versions, in the order given (earliest first).
    ``decisions`` are a person's confirmations ("same") and rejections ("different") of
    matches, naming each side by the version's SHA-256 and ``unit_key``. Versions that are
    not a readable complete text are left out and listed under ``skipped`` with the reason."""
    all_parsed = [_provisions(v.text) for v in versions]
    # A version is readable when it has Vorschriften or amending instructions (G1b) like the others.
    has_units = [bool(units) or bool(amendments.read(v.text)) for v, units in zip(versions, all_parsed)]
    reasons = [_unreadable(v, [True] if has else [], any(has_units)) for v, has in zip(versions, has_units)]
    skipped = [{"version": v.key, "reason": r} for v, r in zip(versions, reasons) if r]
    versions = [v for v, r in zip(versions, reasons) if not r]
    parsed = [units for units, r in zip(all_parsed, reasons) if not r]
    offsets = [_byte_offsets(v.text, {x for p in ps for x in (p.start, p.end)}) for v, ps in zip(versions, parsed)]
    count = len(versions)
    chains: list[dict] = []
    current: dict[int, dict] = {}  # index of a provision in the previous version -> its chain
    for j, p in enumerate(parsed[0] if parsed else []):
        chain = {"steps": [_step(p, "erste Fassung", offsets[0])] + [None] * (count - 1)}
        chains.append(chain)
        current[j] = chain
    for v in range(1, count):
        earlier, later = parsed[v - 1], parsed[v]
        same, different = _decided(decisions, versions[v - 1], versions[v], earlier, later)
        links, compared = _match(earlier, later, set(same), different)
        linked_a = {i: (j, s, t) for i, j, s, t in links}
        linked_b = {j: i for i, j, _, _ in links}
        following: dict[int, dict] = {}
        for i, (j, similarity, same_title) in sorted(linked_a.items()):
            a, b = earlier[i], later[j]
            certain = ((i, j) in same or (same_title and similarity >= CERTAIN_WITH_TITLE)
                       or similarity >= CERTAIN_WITHOUT_TITLE)
            extra = {"link": {"from": a.ref(versions[v - 1].key), "similarity": round(similarity, 3),
                              "same_title": same_title, "certain": certain}}
            if (i, j) in same:
                extra["link"]["decided"] = {k: same[i, j][k] for k in ("decision", "by", "at")}
            if (a.article, a.number) != (b.article, b.number):
                extra["renumbered_from"] = a.number if a.article == b.article else f"Artikel {a.article} § {a.number}"
            diff = _diff(a, b)
            chain = current[i]
            chain["steps"][v] = _step(b, state_of(diff), offsets[v], diff=diff, **extra)
            following[j] = chain
        for i, a in enumerate(earlier):
            if i in linked_a:
                continue
            step = {"state": "gestrichen"}
            into = max(((compared[i, j][1], j) for j in linked_b if (i, j) in compared), default=None)
            if into and into[0] >= PART_OF:
                step["merged_into"] = later[into[1]].ref(versions[v].key)
            current[i]["steps"][v] = step
        for j, b in enumerate(later):
            if j in linked_b:
                continue
            step = _step(b, "neu", offsets[v])
            source = max(((compared[i, j][2], i) for i in linked_a if (i, j) in compared), default=None)
            if source and source[0] >= PART_OF:
                step["split_from"] = earlier[source[1]].ref(versions[v - 1].key)
            chain = {"steps": [None] * count}
            chain["steps"][v] = step
            chains.append(chain)
            following[j] = chain
        current = following
    for number, chain in enumerate(chains, 1):
        chain["id"] = f"V{number}"
    return {"method": VERSION, "versions": [v.key for v in versions], "skipped": skipped,
            "parameters": {"min_similarity": MIN_SIMILARITY, "certain_with_title": CERTAIN_WITH_TITLE,
                           "certain_without_title": CERTAIN_WITHOUT_TITLE, "part_of": PART_OF},
            "chains": chains}


def proposals(result: dict) -> list[dict]:
    """What a person should decide: uncertain matches, splits and merges, in chain order.
    Each names both sides as {version, article, number, title}."""
    titles = {(result["versions"][v], s.get("article"), s["number"]): s.get("title")
              for chain in result["chains"] for v, s in enumerate(chain["steps"]) if s and "number" in s}

    def side(ref: dict) -> dict:
        return {**ref, "title": titles.get((ref["version"], ref["article"], ref["number"]), "")}

    found = []
    for chain in result["chains"]:
        for v, step in enumerate(chain["steps"]):
            if not step:
                continue
            here = {"version": result["versions"][v], "article": step.get("article"), "number": step.get("number")}
            link = step.get("link")
            if link and not link["certain"]:
                found.append({"kind": "match", "earlier": side(link["from"]), "later": side(here),
                              "similarity": link["similarity"]})
            if "split_from" in step:
                found.append({"kind": "split", "earlier": side(step["split_from"]), "later": side(here)})
            if "merged_into" in step:
                previous = chain["steps"][v - 1]
                found.append({"kind": "merge", "earlier": side({"version": result["versions"][v - 1],
                                                                "article": previous.get("article"),
                                                                "number": previous.get("number")}),
                              "later": side(step["merged_into"])})
    # step by step through the versions (T1 → T2 first), chain order within a step
    return sorted(found, key=lambda p: result["versions"].index(p["later"]["version"]))


def _amended_units(version: Version) -> dict[str, dict]:
    """unit key -> {label, law_key, kind, target, instructions, words} for one version.
    The words compared are those of the unit's instructions without their numbers, so a
    renumbered instruction is no change."""
    found: dict[str, dict] = {}
    instructions = amendments.read(version.text)
    moved = [i.moved_from for i in instructions if i.moved_from]
    for unit in amendments.units(instructions):
        spans = [{"article": i.article, "number": i.number, "sub": i.sub, "start": i.start, "end": i.end,
                  **({"number_inferred": True} if i.number_inferred else {}),
                  **({"blank": [list(m) for m in moved if i.start <= m[0] < i.end]}
                     if any(i.start <= m[0] < i.end for m in moved) else {})}
                 for i in unit.instructions]
        _, unit_words = instruction_words(version.text, spans, unit.kind, unit.target)
        found[unit.key] = {"label": unit.label, "law_key": unit.law_key, "kind": unit.kind, "target": unit.target,
                           "instructions": spans, "words": unit_words}
    return found


def build_amended(versions: list[Version]) -> dict:
    """Chains of amended provisions (geänderte Vorschriften, "BGB § 356b") across the versions,
    matched by law and number (stable in the amended law). States: erste Fassung, neu geändert,
    geändert, redaktionell geändert (only the spelling differs), unverändert, Änderung entfallen (the
    version no longer amends it)."""
    per_version = [_amended_units(v) for v in versions]
    keys = list(dict.fromkeys(key for units in per_version for key in units))
    chains = []
    for number, key in enumerate(keys, 1):
        first = next(units[key] for units in per_version if key in units)
        steps, previous = [], None
        for index, (version, units) in enumerate(zip(versions, per_version)):
            unit = units.get(key)
            if unit is None:
                steps.append({"state": "Änderung entfallen"} if previous is not None else None)
                previous = None
                continue
            offsets = _byte_offsets(version.text, {x for i in unit["instructions"] for x in (i["start"], i["end"])})
            instructions = [{**i, "byte_start": offsets[i["start"]], "byte_end": offsets[i["end"]]}
                            for i in unit["instructions"]]
            if previous is None:
                state, diff = ("erste Fassung" if index == 0 else "neu geändert"), []
            else:
                diff = word_diff(previous["words"], unit["words"])
                state = state_of(diff)
            steps.append({"state": state, "instructions": instructions, "diff": diff})
            previous = unit
        chains.append({"id": f"A{number}", "unit": key, "label": first["label"], "law_key": first["law_key"],
                       "kind": first["kind"], "target": first["target"], "steps": steps})
    return {"method": VERSION, "versions": [v.key for v in versions], "chains": chains}
