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

Similarity and diffs are computed on words as the text-reuse comparison reads them
(``documents.reuse.tokens``: case-folded, hyphenation at line ends joined).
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
# Wording changed between the Bundesrat and the Bundestag printed matter of the same government bill
# (Regierungsentwurf): the text is the same bill, edited for print (see Zustand in CONTEXT.md).
EDITORIAL = "redaktionell geändert"

# Lines a page break adds in Bundestag and Bundesrat printed matter and ministry drafts.
_HEADER_PART = (r"(?:Drucksache \d+/\d+|Deutscher Bundestag|[-–][ \t]*\d+\.?[ \t]*(?:Wahlperiode)?[ \t]*[-–]?"
                r"|Seite \d+|Bearbeitungsstand:[^\n]*|Vorabfassung – wird durch die lektorierte Fassung ersetzt\.)")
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
    shown: list[str]
    kind: str = "vorschrift"

    def ref(self, version: str) -> dict:
        return {"version": version, "article": self.article, "number": self.number}


def _provisions(text: str) -> list[_Provision]:
    found = []
    for p in structure_mod.parse(text).units():
        newline = text.find("\n", p.start, p.end)
        body = compare_text(clean(text[newline + 1 if newline >= 0 else p.end:p.end]))  # without the heading line
        tokens = reuse.tokens(body)
        found.append(_Provision(p.article, p.number, p.title, p.start, p.end, [t.norm for t in tokens],
                                [reuse._BREAK.sub("", body[t.start:t.end]) for t in tokens], p.kind))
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


def word_diff(a_norms: list[str], b_norms: list[str], a_shown: list[str], b_shown: list[str]) -> list[dict]:
    """The differing words of two texts. A difference that is only a space inside or between the
    same letters ("Abga benordnung" / "Abgabenordnung", "zu Grunde" / "zugrunde") is white space,
    which does not count (see Zustand in CONTEXT.md)."""
    ops = SequenceMatcher(None, a_norms, b_norms, autojunk=False).get_opcodes()
    return [{"op": op, "old": " ".join(a_shown[i1:i2]), "new": " ".join(b_shown[j1:j2])}
            for op, i1, i2, j1, j2 in ops if op != "equal" and "".join(a_norms[i1:i2]) != "".join(b_norms[j1:j2])]


def _diff(a: _Provision, b: _Provision) -> list[dict]:
    return word_diff(a.norms, b.norms, a.shown, b.shown)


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


_GOVERNMENT_BILL = re.compile(r"Gesetzentwurf\s+der\s+Bundesregierung")
_BILL_TITLE = re.compile(r"Entwurf\s+eines\s+(.+?)\s+A\.\s+Problem", re.S)


def _bill_title(text: str) -> str | None:
    head = text[:4000]
    if not _GOVERNMENT_BILL.search(head):
        return None
    match = _BILL_TITLE.search(head)
    return " ".join(t.norm for t in reuse.tokens(compare_text(match.group(1)))) if match else None


def same_government_bill(earlier: Version, later: Version) -> bool:
    """Whether two versions are the same Regierungsentwurf printed for the Bundesrat and for the
    Bundestag: both a Gesetzentwurf, "Gesetzentwurf der Bundesregierung" on the first page and the
    same title. Differences between them are editorial, not a step of the procedure."""
    if earlier.kind != "gesetzentwurf" or later.kind != "gesetzentwurf":
        return False
    title = _bill_title(earlier.text)
    return title is not None and title == _bill_title(later.text)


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
        changed = EDITORIAL if same_government_bill(versions[v - 1], versions[v]) else "geändert"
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
            chain["steps"][v] = _step(b, changed if diff else "unverändert", offsets[v], diff=diff, **extra)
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


_INSTRUCTION_NUMBER = re.compile(r"^[ \t]*\d+[a-z]?\.[ \t]*")


def _amended_units(version: Version) -> dict[str, dict]:
    """unit key -> {label, law_key, kind, target, instructions, norms, shown} for one version.
    The words compared are those of the unit's instructions without their numbers, so a
    renumbered instruction is no change."""
    found: dict[str, dict] = {}
    for unit in amendments.units(amendments.read(version.text)):
        norms, shown, spans = [], [], []
        for instruction in unit.instructions:
            segment = compare_text(clean(version.text[instruction.start:instruction.end]))
            if instruction.sub is None:
                segment = _INSTRUCTION_NUMBER.sub("", segment, count=1)
            if instruction.kind == "§":
                # the unit names the §; a head "§ 5 Absatz 1 …" or an Artikel-wide "§ 5 wird …: 1. Absatz 1 …"
                # says the same, so the leading designation is not compared
                segment = re.sub(rf"^\s*§\s*{re.escape(instruction.target)}\b\s*", "", segment, count=1)
            tokens = reuse.tokens(segment)
            norms += [t.norm for t in tokens]
            shown += [reuse._BREAK.sub("", segment[t.start:t.end]) for t in tokens]
            spans.append({"article": instruction.article, "number": instruction.number, "sub": instruction.sub,
                          "start": instruction.start, "end": instruction.end,
                          **({"number_inferred": True} if instruction.number_inferred else {})})
        found[unit.key] = {"label": unit.label, "law_key": unit.law_key, "kind": unit.kind, "target": unit.target,
                           "instructions": spans, "norms": norms, "shown": shown}
    return found


def build_amended(versions: list[Version]) -> dict:
    """Chains of amended provisions (geänderte Vorschriften, "BGB § 356b") across the versions,
    matched by law and number (stable in the amended law). States: erste Fassung, neu geändert,
    geändert, unverändert, Änderung entfallen (the version no longer amends it); redaktionell
    geändert where the version is the same Regierungsentwurf as the one before (Bundesrat and
    Bundestag printed matter)."""
    per_version = [_amended_units(v) for v in versions]
    editorial = [index > 0 and same_government_bill(versions[index - 1], versions[index]) for index in range(len(versions))]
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
                diff = word_diff(previous["norms"], unit["norms"], previous["shown"], unit["shown"])
                state = (EDITORIAL if editorial[index] else "geändert") if diff else "unverändert"
            steps.append({"state": state, "instructions": instructions, "diff": diff})
            previous = unit
        chains.append({"id": f"A{number}", "unit": key, "label": first["label"], "law_key": first["law_key"],
                       "kind": first["kind"], "target": first["target"], "steps": steps})
    return {"method": VERSION, "versions": [v.key for v in versions], "chains": chains}
