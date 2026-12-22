"""Statements per Vorschrift: where a statement cites one ("zitiert") or shares its wording
("Wortlaut geteilt"). Without a model; terms as in CONTEXT.md.

- **zitiert:** citations such as ``§ 12 Abs. 3 StromVKG``, ``Artikel 1 § 12``, ``§§ 3 bis 5``
  or ``Anlage 2`` in the statement text (format-specific reading of German legal citations).
  A citation naming this law (its short title or abbreviation from the versions, also with
  ``-E``) counts as named; one naming another law (``§ 13 EnWG``, ``§ 5 des
  Energiewirtschaftsgesetzes``) does not count; one naming no law counts, marked as unnamed,
  since the statement belongs to this law's procedure. The number is read in the version
  that was the latest on the statement's date and follows that unit's history (Zuordnung).
  Without a date, before the first version, with a number the version lacks or one found in
  several Artikel, the citation is listed as unclear, never guessed.
- **Wortlaut geteilt:** passages the text-reuse comparison found between a statement and a
  version, attached to the unit of the version that holds them (reference-only passages
  left out).

A citation or shared wording shows that a statement refers to a provision, not that it caused
a change (see Übereinstimmung in CONTEXT.md).
"""

from __future__ import annotations

from dataclasses import dataclass, field
import re

from open_intelligence.comparison import amendments, history

VERSION = "references-v1"

_SPACES = str.maketrans({" ": " ", " ": " ", " ": " ", "\r": " "})
_CITE = re.compile(r"(?:\b(?:Artikel|Art\.)[ \t]*(\d+[a-z]?)[ \t]+)?(§§?|\bAnlagen?\b)[ \t]*"
                   r"(\d+(?:[ \t]?[a-z]\b)?(?:[ \t]*(?:,|und|sowie|bis|-|–)[ \t]*\d+(?:[ \t]?[a-z]\b)?)*)")
# A citation may wrap onto the next line and continue with "und Absatz 5a" or "1. Alt".
_QUALIFIER = re.compile(r"[ \t]*(?:\n[ \t]*)?(?:,[ \t]*)?(?:(?:und|oder|sowie)[ \t]+)?(?:\d+\.[ \t]*Alt(?:ernative|\.)?\b|"
                        r"(?:letzter|erster)[ \t]+Satz\b|"
                        r"(?:Abs(?:atz|\.|\b)|Ab-?[ \t]*(?:\n[ \t]*)?satz|Absätze|Satz|Sätze|S\.|Nrn?\.|Nummern?|"
                        r"Buchst(?:abe|aben|\.)|Doppelbuchstabe|lit\.|Halbsatz|Unterabs(?:atz|\.)|Ziffer|Zeile|"
                        r"Randnummer|Rn\.|Alternative|Alt\.)[ \t]*(?:\n[ \t]*)?\d*[a-z]?\)?"
                        r"(?:[ \t]*(?:,|und|oder|sowie|bis|-|–)[ \t]*\d+[a-z]?\)?)*|ff\.?|\(neu\))")
# Another law right after the citation, also on the next line: "EnWG", "KWKAusV", "des
# Energiewirtschaftsgesetzes", "des Bürgerlichen Gesetzbuchs", "Kapazitätsreserveverordnung".
# "EnWG", also "eWpG"; a numbered law keeps its ordinal ("5. VermBG").
_ABBREVIATION = r"(?:[a-zäöü](?=[A-ZÄÖÜ]))?[A-ZÄÖÜ][A-Za-zÄÖÜäöü]*[A-ZÄÖÜ][\w-]*"
_OTHER_LAW = re.compile(r"[ \t]*(?:\n[ \t]*)?(?:(?:des|der|im|nach dem)[ \t]+(?:[A-ZÄÖÜ]\w+[ \t]+)?)?(?:\d+\.[ \t]*)?"
                        r"(?:(?:[A-ZÄÖÜ][\wäöüß-]*?)?(?:[Gg]esetz(?:es|buch(?:e?s)?)?|[Vv]erordnung|[Oo]rdnung"
                        r"|[Rr]ichtlinie)\b|" + _ABBREVIATION + ")")
# ... or right before it: "CEEAG § 341".
_OTHER_LAW_BEFORE = re.compile(r"(?:^|[\s(])(" + _ABBREVIATION + r")[ \t]*$")
# "§ 1 i. V. m. § 3 BauSparkG", "§ 6 und § 61 VVG": the law named at the end counts for the chain.
_IN_CONNECTION = re.compile(r"[ \t]*(?:,[ \t]*)?(?:i\.[ \t]?V\.[ \t]?m\.|in Verbindung mit|und|sowie|oder|,)[ \t]*(?=§)")
# A marginal number ("§ 22, Rn. 3") cites a commentary, not a law.
_COMMENTARY = re.compile(r"\b(?:Rn\.|Randnummer)")
# A heading line "§ 1 Sachkundeprüfung": the citation starts the line and a short phrase,
# not a sentence, follows. Its words are compared with the unit's title.
_TITLE_AFTER = re.compile(r"[ \t]*([A-ZÄÖÜ][^\n.:;]{2,58})[ \t]*(?:\n|$)")
_SENTENCE_START = re.compile(r"(?:Der|Die|Das|Den|Dem|Ein|Eine|Einer|Es|Er|Sie|Wer|Wir|Für|In|Im|Bei|Nach|Laut|Mit)\b")
_DRAFT = re.compile(r"[ \t]*(?:des[ \t]+(?:Gesetz|Referenten)?[Ee]ntwurfs\b|-E\b)")
_SHORT_TITLE = re.compile(r"\(([^()]{5,120}?[Gg]esetz)(?:\s*[–-]\s*([A-Za-zÄÖÜäöü0-9-]{3,20}))?\)")


def _numbers(group: str) -> list[str]:
    group = re.sub(r"(\d)[ \t]([a-z])\b", r"\1\2", group.strip())  # "§ 7 a" is § 7a
    parts = re.split(r"\s*(,|und|sowie|bis|-|–)\s*", group)
    numbers, previous_range = [], False
    for part in parts:
        if part in (",", "und", "sowie"):
            previous_range = False
        elif part in ("bis", "-", "–"):
            previous_range = True
        elif part:
            if previous_range and numbers and part.isdigit() and numbers[-1].isdigit() \
                    and 0 < int(part) - int(numbers[-1]) <= 15:
                numbers += [str(n) for n in range(int(numbers[-1]) + 1, int(part) + 1)]
            else:
                numbers.append(part)
            previous_range = False
    return list(dict.fromkeys(numbers))


def amended_laws(laws) -> list[tuple[str, re.Pattern, re.Pattern]]:
    """For the laws a bill amends, given as (name, abbreviation): (law key, pattern matching the
    law named right after a citation, pattern finding the law named anywhere). The abbreviation
    may carry "-E", "-neu", "-RefE" or "-RegE"; the full name may stand in the genitive."""
    found = []
    for name, abbreviation in dict.fromkeys(laws):
        pattern = next((p for p, _, a in amendments.ABBREVIATIONS if abbreviation and a == abbreviation),
                       re.escape(name) + r"(?:e?s)?")
        names = [rf"(?i:{pattern})"] + ([rf"{re.escape(abbreviation)}(?:-E|-neu|-RefE|-RegE)?\b"] if abbreviation else [])
        alternatives = "|".join(sorted(names, key=len, reverse=True))
        found.append((abbreviation or name,
                      re.compile(rf"[ \t]*(?:\n[ \t]*)?(?:(?:des|der|im)[ \t]+)?(?:{alternatives})"),
                      re.compile(rf"(?<![\w-])(?:{alternatives})")))
    return sorted(found, key=lambda law: -len(law[0]))


def citations(text: str, terms: tuple[str, ...], amended: list = ()) -> list[dict]:
    """Citations of §§ and annexes in ``text``: start, end, kind ("§" or "Anlage"), article,
    numbers and law: "this" (the enacted law), "amended" (a law the bill amends, named in
    ``amended_law``), "other" or "unnamed"."""
    original = (text or "").translate(_SPACES)
    # a word split at a line end ("Bürger-lichen") is read joined; offsets stay those of the text
    keep = [i for i in range(len(original))
            if not (original[i] == "-" and 0 < i < len(original) - 1
                    and original[i - 1].islower() and original[i + 1].islower())]
    text = "".join(original[i] for i in keep)
    named = re.compile(r"[ \t]*(?:(?:des|der|im)[ \t]+)?(?:" + "|".join(re.escape(t) for t in terms if t) + r")",
                       re.IGNORECASE) if any(terms) else None
    found = []
    for match in _CITE.finditer(text):
        position = match.end()
        while (qualifier := _QUALIFIER.match(text, position)) and qualifier.end() > position:
            position = qualifier.end()
        law, end, amended_law = "unnamed", position, None
        if _COMMENTARY.search(text, match.end(), position):
            found.append({"start": match.start(), "end": position, "kind": "§", "article": match.group(1),
                          "numbers": _numbers(match.group(3)), "law": "other", "title": None, "chained": False,
                          "amended_law": None})
            continue
        before = _OTHER_LAW_BEFORE.search(text, max(0, match.start() - 25), match.start())
        after_amended = next(((key, m) for key, rx, _ in amended if (m := rx.match(text, position))), None)
        if before and not (named and named.fullmatch(before.group(1))):
            before_key = next((key for key, rx, _ in amended if rx.fullmatch(before.group(1))), None)
            law, amended_law = ("amended", before_key) if before_key else ("other", None)
        elif named and (this := named.match(text, position)):
            law, end = "this", this.end()
            if suffix := _DRAFT.match(text, end):
                end = suffix.end()
        elif after_amended:
            law, amended_law, end = "amended", after_amended[0], after_amended[1].end()
        elif draft := _DRAFT.match(text, position):
            law, end = "this", draft.end()
        elif other := _OTHER_LAW.match(text, position):
            law, end = "other", other.end()
        elif match.group(1):
            law = "this"  # "Artikel 1 § 12": a provision of this (Mantel-)law
        title = None
        line_start = text.rfind("\n", 0, match.start()) + 1
        if (law == "unnamed" and not text[line_start:match.start()].strip() and len(_numbers(match.group(3))) == 1
                and (after := _TITLE_AFTER.match(text, end)) and not _SENTENCE_START.match(after.group(1))
                and len(after.group(1).split()) <= 8):
            title = after.group(1).strip(" ,;")
        found.append({"start": match.start(), "end": end, "kind": "Anlage" if match.group(2).startswith("Anlage")
                      else "§", "article": match.group(1), "numbers": _numbers(match.group(3)), "law": law,
                      "title": title, "chained": bool(_IN_CONNECTION.match(text, end)), "amended_law": amended_law})
    # "§§ 1, 4 i. V. m. § 1 Abs. 3 BauSparkG": a chain takes the law named at its end
    for index in range(len(found) - 2, -1, -1):
        if found[index]["chained"] and found[index]["law"] == "unnamed" and found[index + 1]["law"] != "unnamed":
            found[index]["law"], found[index]["title"] = found[index + 1]["law"], None
            found[index]["amended_law"] = found[index + 1]["amended_law"]
    if len(keep) != len(original):
        for citation in found:
            citation["start"] = keep[citation["start"]]
            citation["end"] = keep[citation["end"] - 1] + 1
    return found


def _words(text: str) -> list[str]:
    return [w.casefold() for w in re.findall(r"[\wäöüßÄÖÜ]+", text) if len(w) >= 4]


def _title_fits(cited: str, title: str) -> bool:
    """Whether a heading after a citation can be the unit's title: one of its longer words
    occurs in the title (compared on the first six letters)."""
    stems = {w[:6] for w in _words(title)}
    cited_words = _words(cited)
    return not cited_words or not stems or any(w[:6] in stems for w in cited_words)


def law_terms(versions) -> tuple[str, ...]:
    """Short titles and abbreviations of the laws the versions enact, from their Artikel titles."""
    terms = []
    for version in versions:
        for article in version.reading.structure.articles:
            for match in _SHORT_TITLE.finditer(article.title):
                terms += [" ".join(match.group(1).split()), *([match.group(2)] if match.group(2) else [])]
    return tuple(dict.fromkeys(terms))


def _version_at(versions, date: str | None):
    if not date:
        return None, "ohne Datum"
    if any(not v.date for v in versions):
        return None, "Fassungen ohne Datum"
    earlier = [v for v in versions if v.date <= date]
    return (earlier[-1], None) if earlier else (None, "vor der ersten Fassung")


@dataclass
class Bezug:
    """That a statement cites a unit ("zitiert") or shares wording with it ("Wortlaut geteilt"),
    read in one version of the unit's Verlauf (CONTEXT.md). A Vorschrift or Anlage is named by
    ``article`` and ``number``, a geänderte Vorschrift by ``unit`` ("§ 356b"). ``count`` counts
    repetitions of the same Bezug; shared wording adds up its ``equal_tokens``."""
    source: str
    relation: str  # ZITIERT or GETEILT
    version: str
    article: str | None = None
    number: str | None = None
    unit: str | None = None
    named: bool | None = None  # zitiert: the citation names the law
    citation: str | None = None
    source_chars: tuple[int, int] | None = None
    equal_tokens: int | None = None  # Wortlaut geteilt
    new_vs_earlier: bool | None = None
    count: int = 1

    def as_dict(self) -> dict:
        names = {"unit": self.unit} if self.unit is not None else {"article": self.article, "number": self.number}
        if self.relation == ZITIERT:
            detail = {"named": self.named, "citation": self.citation, "source_chars": list(self.source_chars)}
        else:
            detail = {"equal_tokens": self.equal_tokens, "new_vs_earlier": self.new_vs_earlier}
        return {"source": self.source, "relation": self.relation, "version": self.version, **names, **detail,
                "count": self.count}


ZITIERT = "zitiert"
GETEILT = "Wortlaut geteilt"


@dataclass
class References:
    """The Bezüge of the statements to a law's Verlauf: per chain id, in the order found;
    ``unclear`` citations (listed, never guessed); ``not_amended``: citations of a § of an amended
    law the bill does not amend; ``law_terms``: the names of the law read from its versions."""
    by_chain: dict[str, list[Bezug]] = field(default_factory=dict)
    unclear: list[dict] = field(default_factory=list)
    not_amended: list[dict] = field(default_factory=list)
    law_terms: tuple[str, ...] = ()

    def renamed(self, ids: dict[str, str]) -> References:
        """The same Bezüge for chains whose ids changed as ``ids`` says (old -> new)."""
        return References({ids.get(k, k): v for k, v in self.by_chain.items()}, self.unclear, self.not_amended,
                          self.law_terms)

    def of(self, chain_id: str) -> list[Bezug]:
        return self.by_chain.get(chain_id, [])

    def _add(self, chain, bezug: Bezug) -> None:
        found = self.by_chain.setdefault(chain.id, [])
        for existing in found:
            if _key(existing) == _key(bezug):
                existing.count += 1
                if bezug.equal_tokens is not None:
                    existing.equal_tokens += bezug.equal_tokens
                    existing.new_vs_earlier = existing.new_vs_earlier or bezug.new_vs_earlier
                return
        found.append(bezug)

    def into(self, result: dict) -> dict:
        """``result`` (``History.as_dict``) with the Bezüge written into it, as the comparison
        result format v1 has them: ``statements`` per chain, ``not_amended`` with the geänderte
        Vorschriften, ``unclear`` and ``references`` at the end."""
        for chain in [*result["chains"], *result["amended"]["chains"]]:
            if chain["id"] in self.by_chain:
                chain["statements"] = [b.as_dict() for b in self.by_chain[chain["id"]]]
        result["amended"]["not_amended"] = list(self.not_amended)
        result["unclear"] = list(self.unclear)
        result["references"] = {"method": VERSION, "law_terms": list(self.law_terms)}
        return result


def _key(b: Bezug) -> tuple:
    """Which Bezüge of one chain count as the same: source, relation, version and the unit."""
    return (b.source, b.relation, b.version, b.unit if b.unit is not None else b.number)


def _target(cite: dict, number: str) -> str:
    if cite["kind"] != "§":
        return f"Anlage {number}"
    return f"Artikel {cite['article']} § {number}" if cite["article"] else f"§ {number}"


def _present(chain, versions: tuple[str, ...], version_key: str) -> bool:
    if not chain or version_key not in versions:
        return False
    step = chain.steps[versions.index(version_key)]
    return bool(step) and step.present


def _has(law: str, number: str, cite: dict, version_key: str, units: dict, result, amended_index: dict) -> bool:
    """Whether ``law`` ("this" or an amended law) has this § or Anlage in the version."""
    if law == "this":
        unit = number if cite["kind"] == "§" else f"Anlage {number}"
        return any(u.number == unit for u in units.get(version_key, []))
    return _present(amended_index.get(f"{law}|{_target(cite, number)}"), result.versions, version_key)


def _unclear(source: dict, shown: str, cite: dict, unit: str, reason: str) -> dict:
    return {"source": source["key"], "citation": shown, "unit": unit, "reason": reason,
            "source_chars": [cite["start"], cite["end"]]}


def find(result: history.History, versions: list, sources: list[dict], pairs: list[dict]) -> References:
    """The Bezüge of the statements to the Verlauf ``result`` of ``versions``. ``sources`` carry
    key, date and text; ``pairs`` are the comparison's source-target pairs. Only the versions the
    history kept are read (see history.build, ``skipped``); the Verlauf itself is not changed."""
    # A Maßgaben version has no full text: citations are read in the version before it.
    massgaben_version = (result.massgaben or {}).get("version")
    versions = [v for v in versions if v.key in result.versions and v.key != massgaben_version]
    units = {v.key: v.reading.structure.units() for v in versions}
    chain_of = {(result.versions[i], s.position.article, s.position.number): chain
                for chain in result.chains for i, s in enumerate(chain.steps) if s and s.position}
    terms = law_terms(versions)
    found_refs = References(law_terms=terms)
    unclear, not_amended = found_refs.unclear, found_refs.not_amended
    amended_index = {c.amended.unit: c for c in result.amended}
    instructions = {v.key: v.reading.instructions for v in versions}
    laws = amended_laws([(i.law, i.abbreviation) for found in instructions.values() for i in found])
    names_law = re.compile("|".join(re.escape(t) for t in terms), re.IGNORECASE) if terms else None
    for source in sources:
        text = (source.get("text") or "").translate(_SPACES)
        # Which of the bill's laws the statement names anywhere: a bare "§ 1" counts only for the
        # one law it names (in a Mantelgesetz it can mean any amended law).
        named_laws = ({"this"} if names_law and names_law.search(text) else set()) | {
            key for key, _, anywhere in laws if anywhere.search(text)}
        for cite in citations(text, terms, laws):
            if cite["law"] == "other":
                continue
            shown = text[cite["start"]:cite["end"]].strip()
            version, reason = _version_at(versions, source.get("date"))
            for number in cite["numbers"]:
                law, amended_law, implicit = cite["law"], cite.get("amended_law"), False
                if law == "unnamed":
                    if names_law is None and not laws:
                        law = "this"  # no law name known at all: cannot tell
                    elif not named_laws:
                        unclear.append(_unclear(source, shown, cite, number, "Gesetz in der Stellungnahme nicht genannt"))
                        continue
                    else:
                        # among the bill's laws the statement names, the only one with this number
                        having = [n for n in named_laws if version is not None
                                  and _has(n, number, cite, version.key, units, result, amended_index)]
                        options = having if having else (list(named_laws) if len(named_laws) == 1 else [])
                        if len(options) != 1:
                            unclear.append(_unclear(source, shown, cite, number, "mehrere Gesetze des Entwurfs genannt"
                                                    if len(options) > 1 else "in keinem genannten Gesetz des Entwurfs"))
                            continue
                        law, amended_law = ("this", None) if options[0] == "this" else ("amended", options[0])
                        implicit = True
                if law == "amended":
                    target = _target(cite, number)
                    entry = {"source": source["key"], "citation": shown, "law": amended_law, "unit": target,
                             "source_chars": [cite["start"], cite["end"]]}
                    if version is None:
                        unclear.append({**entry, "reason": reason})
                        continue
                    chain = amended_index.get(f"{amended_law}|{target}")
                    if not _present(chain, result.versions, version.key):
                        not_amended.append({**entry, "version": version.key})
                        continue
                    found_refs._add(chain, Bezug(source["key"], ZITIERT, version.key, unit=target, named=not implicit,
                                                 citation=shown, source_chars=(cite["start"], cite["end"])))
                    continue
                unit = number if cite["kind"] == "§" else f"Anlage {number}"
                if version is not None:
                    candidates = [u for u in units[version.key] if u.number == unit
                                  and (cite["article"] is None or u.article == cite["article"])]
                    reason = (f"in {version.key} nicht vorhanden" if not candidates
                              else "mehrdeutig" if len(candidates) > 1 else None)
                if reason:
                    unclear.append(_unclear(source, shown, cite, unit, reason))
                    continue
                found = candidates[0]
                if cite.get("title") and not _title_fits(cite["title"], found.title):
                    unclear.append(_unclear(source, shown, cite, unit, f"anderer Titel: {cite['title'][:40]}"))
                    continue
                chain = chain_of[(version.key, found.article, found.number)]
                found_refs._add(chain, Bezug(source["key"], ZITIERT, version.key, found.article, found.number,
                                             named=law == "this" and not implicit, citation=shown,
                                             source_chars=(cite["start"], cite["end"])))
    for pair in pairs:
        if pair["target"] not in units:
            continue
        for row in pair["matches"]:
            if row.get("reference_only"):
                continue
            position = row["target"]["chars"][0]
            found = next((u for u in units[pair["target"]] if u.start <= position < u.end), None)
            if found is None:
                # inside an amending instruction: the amended provisions it targets (G1b)
                for instruction in instructions[pair["target"]]:
                    chain = amended_index.get(instruction.unit_key)
                    if chain and instruction.start <= position < instruction.end:
                        found_refs._add(chain, Bezug(pair["source"], GETEILT, pair["target"],
                                                     unit=instruction.unit_key.split("|", 1)[1],
                                                     equal_tokens=row["equal_tokens"],
                                                     new_vs_earlier=bool(row.get("new_vs_earlier"))))
                continue  # otherwise outside every Vorschrift and annex (e.g. the Begründung)
            chain = chain_of[(pair["target"], found.article, found.number)]
            found_refs._add(chain, Bezug(pair["source"], GETEILT, pair["target"], found.article, found.number,
                                         equal_tokens=row["equal_tokens"], new_vs_earlier=bool(row.get("new_vs_earlier"))))
    return found_refs
