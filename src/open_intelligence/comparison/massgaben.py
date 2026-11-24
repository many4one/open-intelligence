"""A Gesetzesbeschluss "mit beigefügten Maßgaben, im Übrigen unverändert angenommen": its
Maßgaben read as changes of the previous version (G1b). Terms as in CONTEXT.md.

Format-specific parsing of the Maßgaben language, labelled as such; no model. A Maßgabe is a
top-level number outside quotes. What it changes is read from its head:

- "Artikel 1 Nummer 28 … wird … ersetzt": the amended provisions instruction 28 of Artikel 1
  targets in the previous version;
- "Artikel 3 wird wie folgt geändert: a) Nummer 2 … b) Nach Nummer 3 wird die folgende
  Nummer 3a eingefügt: ‚3a. § 400 …‘": per sub-item, the instruction it names or the target
  of the inserted one;
- "Artikel 3 § 2 …" where Artikel 3 enacts a law: that Vorschrift;
- "Artikel 6 wird durch den folgenden Artikel 6 ersetzt: ‚…‘" and "Nach Artikel 14 wird der
  folgende Artikel 15 eingefügt: „…“": everything the old Artikel changed, and the targets of
  the quoted new Artikel read like any amending Artikel;
- anything else (the title of the bill, Inkrafttreten) stays unresolved and is listed.

Units the Maßgaben do not name were adopted unchanged ("im Übrigen unverändert").
"""

from __future__ import annotations

import re

from open_intelligence.comparison import amendments, history, structure as structure_mod
from open_intelligence.documents import reuse

VERSION = "massgaben-v1"
ENACTING_FORMULA = "Der Bundestag hat das folgende Gesetz beschlossen:\n"


def _quoted_text(text: str, start: int, end: int, quoted: list[bool]) -> str:
    """The first quoted passage in text[start:end], without its outer quotation marks."""
    first = next((i for i in range(start, end) if quoted[i]), None)
    if first is None:
        return ""
    last = first
    while last + 1 < end and quoted[last + 1]:
        last += 1
    inner = text[first + 1:last + 1]
    return inner[:-1] if inner.endswith(("“", "‘")) else inner


def _previous(reading: history.Reading):
    instructions, articles = reading.instructions, reading.structure.articles
    by_number: dict[tuple, list[str]] = {}
    for i in instructions:
        by_number.setdefault((i.article, i.number), []).append(i.unit_key)
    laws = {a.number: amendments.law_of(a.title) for a in articles if a.amending}
    enacting = {a.number for a in articles if not a.amending and a.provisions}
    return {"units": by_number, "all": {i.unit_key for i in instructions}, "laws": laws, "enacting": enacting,
            "by_article": {a: [k for (art, _), keys in by_number.items() if art == a for k in keys] for a in laws}}


def _keys_of_quoted_artikel(quoted_text: str) -> list[str]:
    """Unit keys a quoted new Artikel (an amending one) targets."""
    return [i.unit_key for i in amendments.read(ENACTING_FORMULA + quoted_text.strip() + "\n")]


def _regions(text: str, start: int, end: int, quoted: list[bool]) -> list[str]:
    """The top-level quoted passages in text[start:end], without their outer quotation marks."""
    found, i = [], start
    while i < end:
        if quoted[i] and (i == 0 or not quoted[i - 1]):
            j = i
            while j + 1 < end and quoted[j + 1]:
                j += 1
            inner = text[i + 1:j + 1]
            found.append(inner[:-1] if inner.endswith(("“", "‘")) else inner)
            i = j + 1
        else:
            i += 1
    return found


def _keys_in_passages(passages: list[str], law) -> list[str]:
    """Targets of instructions a Maßgabe inserts or substitutes. A passage that only rewrites a
    part of one instruction ("a) Absatz 1 wird …") names no new target; table of contents and
    headings stay "sonstige"."""
    if not law:
        return []
    name, abbreviation = law
    keys = []
    for passage in passages:
        if not re.search(r"§|Anlage|Inhaltsübersicht|Überschrift", passage) or not re.search(r"\bwird|\bwerden", passage):
            continue
        for instruction in amendments.read_body(passage, name, abbreviation):
            if instruction.kind != "sonstige" or amendments.is_elsewhere(instruction.head):
                keys.append(instruction.unit_key)
    return keys


def read(text: str, previous_text: str, previous_reading: history.Reading | None = None) -> list[dict]:
    """The Maßgaben of a Gesetzesbeschluss with what each changes in the previous version:
    ``units`` (amended provisions it changes), ``new_units`` (amended provisions it adds),
    ``provisions`` ([Artikel, §] of an enacted law it changes), ``inserted_articles`` (new
    Artikel that enact a law)."""
    previous = _previous(previous_reading or history.read(previous_text))
    quoted = amendments._quoted(text)
    numbers, last = [], 0
    for match in amendments._NUMBER.finditer(text):
        if quoted[match.start()]:
            continue
        value = int(match.group(1))
        if value == last + 1:
            numbers.append((match.start(), match.group(1), match.end()))
            last = value
    found = []
    for index, (start, number, body_start) in enumerate(numbers):
        end = numbers[index + 1][0] if index + 1 < len(numbers) else len(text)
        head = amendments._head(text, body_start, end, quoted)
        plain = amendments._unquoted(head)
        everything = "".join(" " if quoted[i] else text[i] for i in range(body_start, end))
        units, new_units, provisions, inserted = [], [], [], []

        def add(keys):
            for key in keys:
                (units if key in previous["all"] else new_units).append(key)

        if m := re.match(r"Artikel (\w+) Nummer (\d+[a-z]?)", plain):
            add(previous["units"].get((m.group(1), m.group(2)), []))
            if not re.match(r"Artikel \w+ Nummer \d+[a-z]? Buchstabe", plain):
                add(_keys_in_passages(_regions(text, body_start, end, quoted), previous["laws"].get(m.group(1))))
        elif (m := re.match(r"Artikel (\w+) § (\d+[a-z]?)", plain)) and m.group(1) in previous["enacting"]:
            provisions.append([m.group(1), m.group(2)])
        elif m := re.match(r"Artikel (\w+) wird durch den folgenden Artikel", plain):
            add(previous["by_article"].get(m.group(1), []))
            add(_keys_of_quoted_artikel(_quoted_text(text, body_start, end, quoted)))
        elif m := re.match(r"Artikel (\w+) wird wie folgt geändert", plain):
            artikel = m.group(1)
            for n in re.findall(r"\bNummer (\d+[a-z]?) wird (?:durch|wie folgt|gestrichen)", everything):
                add(previous["units"].get((artikel, n), []))
            if artikel in previous["enacting"]:
                provisions += [[artikel, n] for n in re.findall(r"(?:^|\s)§ (\d+[a-z]?) wird", everything)]
            add(_keys_in_passages(_regions(text, body_start, end, quoted), previous["laws"].get(artikel)))
        elif re.search(r"Nach Artikel \w+ wird der folgende Artikel \w+ eingefügt", everything):
            passage = _quoted_text(text, body_start, end, quoted)
            keys = _keys_of_quoted_artikel(passage)
            add(keys)
            if not keys:
                inserted += [{"number": a.number, "title": a.title}
                             for a in structure_mod.parse(ENACTING_FORMULA + passage.strip() + "\n").articles]
        found.append({"number": number, "head": head, "start": start, "end": end,
                      "byte_start": reuse.byte_offset(text, start), "byte_end": reuse.byte_offset(text, end),
                      "units": list(dict.fromkeys(units)), "new_units": list(dict.fromkeys(new_units)),
                      "provisions": provisions, "inserted_articles": inserted,
                      "resolved": bool(units or new_units or provisions or inserted)})
    return found


def _label(key: str) -> str:
    law, target = key.split("|", 1)
    return f"{law}: Sonstige Änderungen" if target == "sonstige" else f"{law} {target}"


def apply(g1: dict, amended: dict, version, previous) -> None:
    """Add ``version`` (a Gesetzesbeschluss with Maßgaben) as the last step of both histories:
    "durch Maßgabe geändert" where a Maßgabe names the unit, "neu geändert" for amended
    provisions a Maßgabe adds, otherwise "unverändert" (adopted unchanged, ``carried``)."""
    found = read(version.text, previous.text, previous.reading)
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
    g1["versions"].append(version.key)
    g1["skipped"] = [s for s in g1.get("skipped", []) if s["version"] != version.key]
    for chain in g1["chains"]:
        last = chain["steps"][-1]
        if not last or "number" not in last:
            chain["steps"].append(None)
            continue
        identity = {k: last[k] for k in ("kind", "article", "number", "title")}
        numbers = touched_provisions.get((last["article"], last["number"]))
        chain["steps"].append({**identity, "state": history.State.BY_MASSGABE, "massgaben": numbers} if numbers
                              else {**identity, "state": history.State.UNCHANGED, "carried": True})
    g1["massgaben"] = {"method": VERSION, "version": version.key, "items": found,
                       "unresolved": [m for m in found if not m["resolved"]]}
    amended["versions"].append(version.key)
    count = len(amended["versions"])
    for chain in amended["chains"]:
        last = chain["steps"][-1]
        if chain["unit"] in touched_units:
            chain["steps"].append({"state": history.State.BY_MASSGABE, "massgaben": touched_units[chain["unit"]]})
        elif last and last.get("state") != history.State.AMENDMENT_DROPPED:
            chain["steps"].append({"state": history.State.UNCHANGED, "carried": True})
        else:
            chain["steps"].append(None)
    known = {c["unit"] for c in amended["chains"]}
    for key, numbers in new_units.items():
        if key in known:
            chain = next(c for c in amended["chains"] if c["unit"] == key)
            chain["steps"][-1] = {"state": history.State.BY_MASSGABE, "massgaben": numbers}
            continue
        law, target = key.split("|", 1)
        amended["chains"].append({"id": f"A{len(amended['chains']) + 1}", "unit": key, "label": _label(key),
                                  "law_key": law, "kind": target.split(" ")[0] if target != "sonstige" else "sonstige",
                                  "target": None if target == "sonstige" else target.split(" ", 1)[-1],
                                  "steps": [None] * (count - 1) + [{"state": history.State.NEWLY_AMENDED, "massgaben": numbers}]})
