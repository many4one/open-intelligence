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

import re

from open_intelligence.comparison import structure as structure_mod

VERSION = "references-v1"

_SPACES = str.maketrans({" ": " ", " ": " ", " ": " ", "\r": " "})
_CITE = re.compile(r"(?:\b(?:Artikel|Art\.)[ \t]*(\d+[a-z]?)[ \t]+)?(§§?|\bAnlagen?\b)[ \t]*"
                   r"(\d+[a-z]?(?:[ \t]*(?:,|und|sowie|bis|-|–)[ \t]*\d+[a-z]?)*)")
_QUALIFIER = re.compile(r"[ \t]*(?:(?:Abs(?:atz|\.)|Satz|S\.|Nr\.|Nummer|Buchst(?:abe|\.)|lit\.|Halbsatz|"
                        r"Unterabs(?:atz|\.))[ \t]*\d*[a-z]?\)?|ff\.?|\(neu\))")
# Another law right after the citation, also on the next line: "EnWG", "KWKAusV", "des
# Energiewirtschaftsgesetzes", "des Bürgerlichen Gesetzbuchs", "Kapazitätsreserveverordnung".
_ABBREVIATION = r"[A-ZÄÖÜ][A-Za-zÄÖÜäöü]*[A-ZÄÖÜ][\w-]*"
_OTHER_LAW = re.compile(r"[ \t]*\n?[ \t]*(?:(?:des|der|im|nach dem)[ \t]+(?:[A-ZÄÖÜ]\w+[ \t]+)?)?"
                        r"(?:(?:[A-ZÄÖÜ][\wäöüß-]*?)?(?:[Gg]esetz(?:es|buch(?:e?s)?)?|[Vv]erordnung|[Oo]rdnung"
                        r"|[Rr]ichtlinie)\b|" + _ABBREVIATION + ")")
# ... or right before it: "CEEAG § 341".
_OTHER_LAW_BEFORE = re.compile(r"(?:^|[\s(])(" + _ABBREVIATION + r")[ \t]*$")
_DRAFT = re.compile(r"[ \t]*(?:des[ \t]+(?:Gesetz|Referenten)?[Ee]ntwurfs\b|-E\b)")
_SHORT_TITLE = re.compile(r"\(([^()]{5,120}?[Gg]esetz)(?:\s*[–-]\s*([A-Za-zÄÖÜäöü0-9-]{3,20}))?\)")


def _numbers(group: str) -> list[str]:
    parts = re.split(r"\s*(,|und|sowie|bis|-|–)\s*", group.strip())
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


def citations(text: str, terms: tuple[str, ...]) -> list[dict]:
    """Citations of §§ and annexes in ``text``: start, end, kind ("§" or "Anlage"), article,
    numbers and law ("this", "other" or "unnamed")."""
    text = (text or "").translate(_SPACES)
    named = re.compile(r"[ \t]*(?:(?:des|der|im)[ \t]+)?(?:" + "|".join(re.escape(t) for t in terms if t) + r")",
                       re.IGNORECASE) if any(terms) else None
    found = []
    for match in _CITE.finditer(text):
        position = match.end()
        while (qualifier := _QUALIFIER.match(text, position)) and qualifier.end() > position:
            position = qualifier.end()
        law, end = "unnamed", position
        before = _OTHER_LAW_BEFORE.search(text, max(0, match.start() - 25), match.start())
        if before and not (named and named.fullmatch(before.group(1))):
            law = "other"
        elif named and (this := named.match(text, position)):
            law, end = "this", this.end()
            if suffix := _DRAFT.match(text, end):
                end = suffix.end()
        elif draft := _DRAFT.match(text, position):
            law, end = "this", draft.end()
        elif other := _OTHER_LAW.match(text, position):
            law, end = "other", other.end()
        elif match.group(1):
            law = "this"  # "Artikel 1 § 12": a provision of this (Mantel-)law
        found.append({"start": match.start(), "end": end, "kind": "Anlage" if match.group(2).startswith("Anlage")
                      else "§", "article": match.group(1), "numbers": _numbers(match.group(3)), "law": law})
    return found


def law_terms(versions) -> tuple[str, ...]:
    """Short titles and abbreviations of the laws the versions enact, from their Artikel titles."""
    terms = []
    for version in versions:
        for article in structure_mod.parse(version.text).articles:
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


def _add(chain: dict, entry: dict, key: tuple) -> None:
    statements = chain.setdefault("statements", [])
    for existing in statements:
        if existing["_key"] == key:
            existing["count"] += 1
            if "equal_tokens" in entry:
                existing["equal_tokens"] += entry["equal_tokens"]
                existing["new_vs_earlier"] = existing["new_vs_earlier"] or entry["new_vs_earlier"]
            return
    statements.append({**entry, "count": 1, "_key": key})


def attach(result: dict, versions: list, sources: list[dict], pairs: list[dict]) -> None:
    """Add ``statements`` to the chains of a history result and ``unclear`` citations to it.
    ``sources`` carry key, date and text; ``pairs`` are the comparison's source-target pairs."""
    units = {v.key: structure_mod.parse(v.text).units() for v in versions}
    chain_of = {(result["versions"][i], s["article"], s["number"]): chain
                for chain in result["chains"] for i, s in enumerate(chain["steps"]) if s and "number" in s}
    terms = law_terms(versions)
    unclear = []
    for source in sources:
        text = (source.get("text") or "").translate(_SPACES)
        for cite in citations(text, terms):
            if cite["law"] == "other":
                continue
            shown = text[cite["start"]:cite["end"]].strip()
            version, reason = _version_at(versions, source.get("date"))
            for number in cite["numbers"]:
                unit = number if cite["kind"] == "§" else f"Anlage {number}"
                if version is not None:
                    candidates = [u for u in units[version.key] if u.number == unit
                                  and (cite["article"] is None or u.article == cite["article"])]
                    reason = (f"in {version.key} nicht vorhanden" if not candidates
                              else "mehrdeutig" if len(candidates) > 1 else None)
                if reason:
                    unclear.append({"source": source["key"], "citation": shown, "unit": unit, "reason": reason,
                                    "source_chars": [cite["start"], cite["end"]]})
                    continue
                found = candidates[0]
                chain = chain_of[(version.key, found.article, found.number)]
                _add(chain, {"source": source["key"], "relation": "zitiert", "version": version.key,
                             "article": found.article, "number": found.number, "named": cite["law"] == "this",
                             "citation": shown, "source_chars": [cite["start"], cite["end"]]},
                     (source["key"], "zitiert", version.key, found.number))
    for pair in pairs:
        if pair["target"] not in units:
            continue
        for row in pair["matches"]:
            if row.get("reference_only"):
                continue
            position = row["target"]["chars"][0]
            found = next((u for u in units[pair["target"]] if u.start <= position < u.end), None)
            if found is None:
                continue  # outside every Vorschrift and annex (e.g. the Begründung)
            chain = chain_of[(pair["target"], found.article, found.number)]
            _add(chain, {"source": pair["source"], "relation": "Wortlaut geteilt", "version": pair["target"],
                         "article": found.article, "number": found.number, "equal_tokens": row["equal_tokens"],
                         "new_vs_earlier": bool(row.get("new_vs_earlier"))},
                 (pair["source"], "Wortlaut geteilt", pair["target"], found.number))
    for chain in result["chains"]:
        for entry in chain.get("statements", []):
            entry.pop("_key")
    result["unclear"] = unclear
    result["references"] = {"method": VERSION, "law_terms": list(terms)}
