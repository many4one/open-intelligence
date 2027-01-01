"""How a book names its sources (ADR-082, addendum „Handing out a book“): one footnote to a paragraph, and every source once in a list.

On the site nearly every sentence has its note. A printed book has one footnote where the last note of a paragraph stood; it names every
source of the paragraph once, with all places (``footnotes``). What is lost is which sentence a source belongs to, and that one of several notes meant the whole paper.

Sources are told apart by the web address of their line, without the place in it. What the program can work out it proposes: the name
from the line itself, the printed page number from the stored text, the paragraph of a law from the place of the quote. What a person
types for a source goes first. **A proposal is no check:** nobody compared a paragraph found here with the law, so it is said to be one.

A web address is printed only for a source that has no number a library or a register finds it by (``FIXED``), and only if it is short."""

from __future__ import annotations

from collections import Counter
from datetime import datetime
import re
import sqlite3
from urllib.parse import urlsplit

from open_intelligence.cases.store import CaseError, CaseStore
from open_intelligence.core.foundation import digest
from open_intelligence.data.original_store import StoreError
from open_intelligence.documents.source_text import OriginalError
from open_intelligence.knowledge import flowexport, flownotes, flowown, flowtext, marks
from open_intelligence.knowledge.articles import HIDDEN
from open_intelligence.knowledge.store import TEXT_CHECK, KnowledgeError

LINK = ("auto", "ja", "nein")
MAX_LINK = 50                   # a longer address is not printed, only the site
LAWS = ("www.gesetze-im-internet.de", "gesetze-im-internet.de")
_PLACE = re.compile(r",\s*(PDF-Seite|Seite|Randnummer)\s(\d+(?:\s?[–-]\s?\d+)?)$")
FIXED = re.compile(r"\b(?:Bundestags|Bundesrats)?drucksache \d+/\d+|\bPlenarprotokoll \d+/\d+|\bWortprotokoll\b|\bSG\d{6,}\b|\bClimate Change \d+/\d{4}|\bBGBl\b|\bISBN\b", re.I)
_REGISTER = re.compile(r"\s*\(Lobbyregister [^()]*\)$")
_NUMBER = re.compile(r"(?<![\d/.,])\d{1,5}(?![\d/,]|\.\d)")
_PARAGRAPH = re.compile(r"(?m)^[ \t]*(?:§[ \t]*(\d+[a-z]?)(?=[ \t]*$|[ \t]+(?!Absatz|Abs\.|Nummer|Nr\.|Satz|Buchstabe)[A-ZÄÖÜ])|(Anlage(?:[ \t]+\d+)?)(?=[ \t]*$|[ \t]*\(zu))")
_SECTION = re.compile(r"(?m)^[ \t]*\((\d+[a-z]?)\)")
_CLAIM = re.compile(r"\[\[A(\d{1,12})\]\]")
_PART = r"(?:§§?|Artikel|Art\.|Anlage) ?\d+[a-z]?(?:(?: ?(?:,|und|bis|–|-))? ?(?:(?:Absatz|Abs\.|Satz|S\.|Nummer|Nr\.|Buchstabe|Buchst\.) ?)?(?:\d+[a-z]?|(?<=Buchstabe )[a-z]|(?<=Buchst\. )[a-z])\b)*"
_LAW_LAST = re.compile(rf"^(?:(.+?)(?:, ?| ?\()|(\S+) )({_PART})\)?$")       # "EnWG, § 11 Abs. 2", "BGB (§ 5)", "KWKG § 7b"
_LAW_FIRST = re.compile(rf"^({_PART}) (?:des |der )?(\S+)$")                  # "§ 12 StromVKG"
NO_NAME = "Quelle ohne Namen"
NAMED = ("§", "Anlage", "Art")
_PAPER = re.compile(r"\b(Bundestags|Bundesrats|BT-|BR-)?[Dd]rucksache (\d+/\d+)(?! ?\(neu)")
_PAGE = re.compile(r"(S\.|PDF-S\.|Rn\.) (\d+)")
_RANGE = re.compile(r"(S\.|PDF-S\.|Rn\.) (\d+) ?[–-] ?(\d+)")
_DRUCKSACHE = re.compile(r"\b(?:Bundestags|Bundesrats)?drucksache \d+/\d+", re.I)
_PARLIAMENT = ("bundestag.de", "bundesrat.de")
_SORTED = str.maketrans({"ä": "a", "ö": "o", "ü": "u"})


def base(address: str) -> str:
    return address.partition("#")[0]


def key_of(address: str) -> str:
    """What tells the sources apart: the address without the place in it; of a law its folder, as every paragraph has a page of its own."""
    parts = urlsplit(base(address))
    if parts.hostname in LAWS and (law := parts.path.strip("/").split("/")[0]):
        return f"https://{LAWS[0]}/{law}/"
    return base(address)


def _beyond(said: str, places: list[str]) -> str:
    """Those of ``places`` that lie in another paragraph than ``said`` names."""
    named = set(re.findall(r"\d+[a-z]?\b", re.sub(r"(?:Absatz|Abs\.|Satz|S\.|Nummer|Nr\.) ?\d+[a-z]?", "", said)))
    return ", ".join(one for one in places if not (named & set(one.split()[1:2]) or said.startswith("Anlage") and one.startswith(said)))


def has_number(name: str, typed: str, address: str) -> bool:
    """Whether a library or a register finds the source by a number (``FIXED``). The Drucksache a line speaks of counts only at the
    parliament: a statement „zu Drucksache 21/6279“ on the site of an association has no number of its own."""
    host = urlsplit(address).hostname or ""
    if not any(host == one or host.endswith(f".{one}") for one in _PARLIAMENT):
        name = _DRUCKSACHE.sub("", name)
    return bool(FIXED.search(name) or FIXED.search(typed))


def _typed_place(places: dict[str, str], ort: str) -> tuple[str, str]:
    """(the place a person typed for the note ``ort``, where it is kept): also if another quote hangs on its line since."""
    if ort in places:
        return places[ort], ort
    number, _, claims = ort.partition("|")
    found = [(text, at) for at, text in places.items() if at.partition("|")[0] == number and re.fullmatch(r"\d+(,\d+)*", at.partition("|")[2])
             and set(at.partition("|")[2].split(",")) < set(claims.split(","))]
    return found[0] if len({text for text, _ in found}) == 1 else ("", "")


def named(label: str) -> tuple[str, str, str]:
    """(the name of a source without the place, the kind of the place, its number)."""
    label = " ".join(label.split())
    found = _PLACE.search(label)
    return (label[:found.start()], found[1], found[2]) if found else (label, "", "")


def of_a_law(name: str) -> tuple[str, str]:
    """(the name of a law, the paragraph the line of the article names), if the line is nothing but these two; else (the line, "")."""
    name = name.removesuffix(" - Einzelnorm")       # how the site names the page of one paragraph
    if found := _LAW_LAST.match(name):
        return found[1] or found[2], found[3]
    return (found[2], found[1]) if (found := _LAW_FIRST.match(name)) else (name, "")


def printed_page(text: str, page: int) -> int | None:
    """The number printed on the page ``page`` of a PDF, None if the text does not show it: page numbers stand at the head or the foot,
    and most pages agree on how far they are from the count of the PDF; a page beside this one has to show it too."""
    pages = text.split("\f")
    shown = []
    for at, one in enumerate(pages, 1):
        lines = [line for line in one.split("\n") if line.strip()]
        shown.append({int(n) - at for line in (*lines[:3], *lines[-3:]) for n in _NUMBER.findall(line)})
    counted = Counter(away for one in shown for away in one).most_common(2)
    filled = sum(1 for one in pages if one.strip())
    if not counted or counted[0][1] < max(3, filled / 2) or len(counted) > 1 and counted[1][1] * 2 > counted[0][1]:
        return None
    away = counted[0][0]
    near = shown[max(0, page - 3):page + 2]
    return page + away if page + away > 0 and any(away in one for one in near) else None


def paragraph(text: str, start: int) -> str:
    """The paragraph of a law a place lies in, by the last heading before it; "" if there is none."""
    head = None
    for head in _PARAGRAPH.finditer(text, 0, start + 1):
        pass
    if head is None:
        return ""
    if head[2]:
        return " ".join(head[2].split())
    sections = _SECTION.findall(text, head.end(), start + 4)
    return f"§ {head[1]}" + (f" Abs. {sections[-1]}" if sections else "")


def day(at: str) -> str:
    when = datetime.fromisoformat(at)
    return f"{when.day}.{when.month}.{when.year}"


def online(address: str) -> str:
    """How a source on the web is found: its address if it is short and plain, else its site."""
    parts = urlsplit(address)
    site = (parts.hostname or "").removeprefix("www.")
    short = (site + parts.path).rstrip("/")
    return short if len(short) <= MAX_LINK and not parts.query and "%" not in short else f"online auf {site}"


def printed(body: str) -> str:
    """What a book prints of a text: without its list of sources, its fields for search engines and the part that says what was checked."""
    return flowown.without_sources(flowtext.split_limits(flowtext.split_seo(body)[0])[0])


def _paper_of(name: str, address: str) -> tuple[str, str, str] | None:
    """(short word, full word, number) of the paper of the Bundestag or Bundesrat at ``address``, if ``name`` names just this one: a line
    may also speak of another paper („Beschlussempfehlung zu Drucksache …“), and that number must not stand for this one."""
    parts, found = urlsplit(address), _PAPER.findall(name)
    if parts.hostname != "dserver.bundestag.de" or len(found) != 1:
        return None
    said, number = found[0]
    first, second = number.split("/")
    for path, file, own, words in (("/btd/", f"{int(first):02d}{int(second):05d}.pdf", ("Bundestags", "BT-"), ("BT-Drs.", "Bundestagsdrucksache")),
                                   ("/brd/", f"{int(first):04d}-{second}.pdf", ("Bundesrats", "BR-"), ("BR-Drs.", "Bundesratsdrucksache"))):
        if parts.path.startswith(path) and parts.path.endswith(f"/{file}") and said in ("", *own):
            return (*words, number)
    return None


def _marks(value) -> list[int | str]:
    """The notes (numbers) and quotes (``A12``) in a part of a package, in the order of the text."""
    if isinstance(value, dict):
        for name in ("quelle", "zitat"):
            if name in value:
                return [value[name]]
        return [mark for one in value.values() for mark in _marks(one)]
    return [mark for one in value for mark in _marks(one)] if isinstance(value, list) else []


def together(places: list[str]) -> str:
    """Places in one source: „S. 5, 6 und 8“, each once; a page inside a range that is named too is not named again."""
    places, out = list(dict.fromkeys(one for one in places if one)), []
    ranges = [(found[1], int(found[2]), int(found[3])) for one in places if (found := _RANGE.fullmatch(one))]
    places = [one for one in places if not ((found := _PAGE.fullmatch(one)) and any(word == found[1] and a <= int(found[2]) <= z for word, a, z in ranges))]
    pages: dict[str, list[int]] = {}
    for one in places:
        if found := _PAGE.fullmatch(one):
            if found[1] not in pages:
                out.append(found[1])
            pages.setdefault(found[1], []).append(int(found[2]))
        else:
            out.append(one)

    def said(word: str) -> str:
        *most, last = map(str, sorted(pages[word]))
        return f"{word} {', '.join(most)} und {last}" if most else f"{word} {last}"
    return ", ".join(said(one) if one in pages else one for one in out)


def footnotes(body: str, notes: list[dict], sources: list[dict]) -> list[dict]:
    """The footnotes of one text, in its order: {nummer, ersetzt, text}. One for every paragraph, point of a list, heading and quote that has a
    note; it stands where the last one stood. A table has no number (None): its sources stand below it. ``ersetzt``: the marks it stands for, as
    often as the text has them. Read from the parts of the package, so the press finds the same."""
    by, short, out, number = {one.get("nummer") or one["zitat"]: one for one in notes}, {one["kennung"]: one["kurz"] for one in sources}, [], 0
    for part in flowexport.parts(printed(body))[0]:
        if part["art"] == "ueberschrift" and part["ebene"] == 1:        # the title is no part of the package
            continue
        for unit in part["punkte"] if part["art"] == "liste" else [part]:
            found = _marks(unit)
            if not found:
                continue
            if lost := [mark for mark in found if mark not in by]:
                raise KnowledgeError(f"zur Fußnote {lost[0]} fehlt die Quelle")
            places: dict[str, list[str]] = {}
            for mark in found:
                places.setdefault(by[mark]["quelle"], []).append(by[mark]["stelle"])
            text = _ended("; ".join(", ".join(filter(None, (short[source], together(these)))) for source, these in places.items()))
            if part["art"] == "tabelle":
                out.append({"nummer": None, "ersetzt": found, "text": f"{'Quellen' if len(places) > 1 else 'Quelle'}: {text}"})
            else:
                number += 1
                out.append({"nummer": number, "ersetzt": found, "text": text})
    return out


def _ended(text: str) -> str:
    return text if text.endswith((".", "!", "?")) else f"{text}."


class Citations:
    """The notes and the sources of texts, read now. ``typed``: what a person wrote for a source (``Books``)."""

    def __init__(self, articles, typed: dict[str, dict]):
        self.articles, self.k, self.typed = articles, articles.k, typed
        self._texts: dict[tuple[str, str], str] = {}
        self._read: dict[str, list[dict]] = {}

    def of(self, texts: list[tuple[str, str]]) -> tuple[dict[str, list[dict]], list[dict]]:
        """For ``texts``, [(id of the chapter, body)]: (per chapter its notes {nummer or zitat, quelle, text, stelle, ort, ermittelt},
        the sources sorted by name). ``ort`` names a place a person can correct: of a law, or a page counted in the file; ``ermittelt``: the program found it."""
        raw = [(chapter, one) for chapter, body in texts for one in self.notes(body)]
        names: dict[tuple[str, str], set[str]] = {}
        for chapter, one in raw:
            if "nummer" in one["mark"]:     # the quote in the text has its name from the case; the article's own list names it better
                names.setdefault((chapter, one["address"]), set()).add(one["name"].casefold())
        # one text that gives a file two names means two papers in it: the one must not be printed as the other. Two texts may name one paper
        # differently; that is one source, and ``namen`` tells the person
        several = {address for (_, address), found in names.items() if len(found) > 1}
        for chapter, one in raw:
            # a name that still has a paragraph in it must not stand for another paragraph of the law
            one["key"] = key_of(one["address"])
            if one["law"] and re.search(_PART, one["name"]):
                one["key"] += " " + digest(one["name"].casefold().encode("utf-8"))[:16]
            if one["address"] in several and not one["law"]:
                name = one["name"]
                if "zitat" in one["mark"]:      # named by the case: it belongs to the paper whose note leads to the same quote, or else page
                    name = self._paper(chapter, one, raw)
                    one["unclear"] = not name
                    name = name or one["name"]
                one["key"] += " " + digest(name.casefold().encode("utf-8"))[:16]
        groups: dict[str, list[dict]] = {}
        for _, one in raw:
            groups.setdefault(one["key"], []).append(one)
        days = self._days(groups)
        sources = [self._source(key, notes, days.get(key)) for key, notes in groups.items()]
        found = {id(one): _typed_place(self.typed.get(one["key"], {}).get("stellen", {}), one["ort"]) for _, one in raw}
        for source in sources:      # what a person typed and nothing in the book takes up any more
            used = {found[id(one)][1] for one in groups[source["key"]]}
            source["lose"] = sum(at not in used for at in self.typed.get(source["key"], {}).get("stellen", {}))
            source["verwaist"] = []     # the keys that fell away: dropped when a person saves this source
        for key, typed in self.typed.items():       # one file has two names now, or one again
            if key not in groups and (now := [one for one in sources if one["key"].split(" ")[0] == key.split(" ")[0]]):
                now[0]["lose"] += sum(bool(text) for text in (typed.get("kurz"), typed.get("voll"), *typed.get("stellen", {}).values()))
                now[0]["verwaist"].append(key)
        sources.sort(key=lambda one: (one["eintrag"].casefold().translate(_SORTED), one["key"]))
        for at, one in enumerate(sources, 1):
            one["kennung"] = f"q{at}"
        by = {one["key"]: one for one in sources}
        out: dict[str, list[dict]] = {chapter: [] for chapter, _ in texts}
        for chapter, one in raw:
            source = by[one["key"]]
            own = found[id(one)][0]
            place = own or one["place"]
            out[chapter].append({**one["mark"], "quelle": source["kennung"], "stelle": place, "ort": one["ort"] if own or one["law"] or one["counted"] else "",
                                 "ermittelt": bool(one["law"] and not own and not one["said"] and one["place"].startswith(NAMED)),
                                 "offen": bool(one["law"] and not own and not one["place"].startswith(NAMED)),
                                 "anders": one["other"] if not own else _beyond(own, one["found"]) if found[id(one)][1] != one["ort"] else "", "unklar": one.get("unclear", False),
                                 "text": _ended(source["kurz"] + (f", {place}" if place else ""))})
        return out, sources

    @staticmethod
    def _paper(chapter: str, quote: dict, raw: list[tuple[str, dict]]) -> str:
        """The name of the one paper in a file a quote in the text belongs to; "" if the notes do not say it."""
        notes = [(at, one) for at, one in raw if one["address"] == quote["address"] and "nummer" in one["mark"]]
        for same in (lambda one: quote["quote"]["claim"] in one["claims"], lambda one: one["counted"] and one["number"] == quote["number"]):
            for found in ({one["name"] for at, one in notes if at == chapter and same(one)}, {one["name"] for _, one in notes if same(one)}):
                if found:
                    return found.pop() if len(found) == 1 else ""
        return ""

    # -- one text -------------------------------------------------------------------------------------------------------------

    def notes(self, body: str) -> list[dict]:
        """What the notes and the quotes of one text lead to; refused if the source of a quote cannot be read now."""
        if body not in self._read:
            self._read[body] = self._notes(body)
        return self._read[body]

    def _notes(self, body: str) -> list[dict]:
        found = []
        used = {int(number) for number, _ in flowown.NOTE.findall(printed(body))}
        for line in flowown.source_lines(body):
            if int(line.number) not in used:        # its sentence was cut: a printed book names no source nothing leads to
                continue
            name, kind, number = named(line.label)
            at = re.search(r"#page=(\d+)$", line.address)
            if not kind and at:
                kind, number = "PDF-Seite", at[1]
            quotes = [quote for claim in line.claims if (quote := self._quote(claim))]
            found.append(self._note({"nummer": line.number}, base(line.address), name, kind, number, quotes, line.claims))
            if found[-1]["ort"] == "|":         # no page and no quote tells it from another note to the same source: its sentence does
                # not its number, which changes when text before it goes
                said = " ".join([line.label, *flowown.sentences_with(body, int(line.number))])
                ort = f"|{digest(said.encode('utf-8'))[:16]}"
                same = sum(one["ort"].partition(":")[0] == ort for one in found)
                found[-1]["ort"] = f"{ort}:{same + 1}" if same else ort
        for claim in dict.fromkeys(int(n) for n in _CLAIM.findall(printed(body))):
            quote = self._quote(claim)
            if quote is None:
                raise KnowledgeError(f"die Quelle des Zitats A{claim} lässt sich gerade nicht lesen")
            label, link = self._known().get(quote["sha"], ("", ""))
            page = quote["page"]
            found.append(self._note({"zitat": f"A{claim}"}, base(link) or f"original:{quote['sha']}", named(label)[0] or NO_NAME,
                                    "PDF-Seite" if page else "", str(page or ""), [quote], (claim,)))
        return found

    def _note(self, mark: dict, key: str, name: str, kind: str, number: str, quotes: list[dict], claims) -> dict:
        quote = quotes[0] if quotes else None
        law = urlsplit(key).hostname in LAWS
        places: list[str] = []
        place = f"Rn. {number}" if kind == "Randnummer" else f"S. {number}" if kind == "Seite" else ""
        if law and quote:
            places = list(dict.fromkeys(filter(None, (paragraph(self._text(one), one["start"]) for one in quotes))))
            place = ", ".join(places)
        name, said = of_a_law(name) if law else (name, "")
        # a quote lies in another paragraph
        other = _beyond(said, places) if said else ""
        place = said or place
        counted = not place and kind == "PDF-Seite"
        if counted:
            place = self._page(quote, number)
        return {"mark": mark, "address": key, "name": name, "place": place, "law": law, "quote": quote, "claims": tuple(claims), "number": number, "counted": counted, "said": bool(said), "other": other, "found": places,
                "ort": f"{number}|{','.join(map(str, claims))}"}

    def _page(self, quote: dict | None, number: str) -> str:
        text = self._text(quote) if quote else ""
        ends = [int(n) for n in re.findall(r"\d+", number)]
        printed = [printed_page(text, n) for n in ends] if text else [None]
        return f"PDF-S. {number}" if None in printed else "S. " + "–".join(map(str, printed))

    def _quote(self, claim: int) -> dict | None:
        row = self.articles._quote_evidence(claim)
        if row is None or row["hidden"]:
            return None
        version = self.k.text_version(row["text_version"])
        return {"claim": claim, "sha": version["original_sha256"], "pointer": version["pointer"], "version": version["sha256"],
                "start": row["char_start"], "page": row["page"]}

    def _text(self, quote: dict) -> str:
        """The stored text a quote is counted in; "" if it may not be read now or is another one: then nothing is proposed."""
        key = quote["sha"], quote["pointer"]
        if key not in self._texts:
            try:
                version, text = self.k.stored_text(*key, TEXT_CHECK)
                self._texts[key] = text if version["sha256"] == quote["version"] else ""
            except (KnowledgeError, StoreError, OriginalError, OSError):
                self._texts[key] = ""
        return self._texts[key]

    def _known(self) -> dict[str, tuple[str, str]]:
        """{SHA-256: (name, address)} of the documents of the cases."""
        if not hasattr(self, "_documents"):
            self._documents = {}
            try:
                for case in CaseStore(self.k.ctx).list():
                    for member in marks.documents(self.k.ctx, case["name"]).values():
                        self._documents.setdefault(member["sha256"], (member["label"], str(member.get("link") or "")))
            except (CaseError, StoreError) as error:
                raise KnowledgeError(f"die Dokumente der Fälle sind gerade nicht lesbar: {error}") from None
        return self._documents

    # -- one source -----------------------------------------------------------------------------------------------------------

    def _days(self, groups: dict[str, list[dict]]) -> dict[str, str]:
        """The day each source was fetched last: of the originals its quotes stand in, else of those stored under its address."""
        try:
            address = {key: {one["address"] for one in notes} for key, notes in groups.items()}
            held = flownotes.held(self.k, sorted({one for all_of in address.values() for one in all_of if not one.startswith("original:")}))
            shas = {key: {one["quote"]["sha"] for one in notes if one["quote"]} or {d.sha256 for one in address[key] for d in held.get(one, ())}
                    for key, notes in groups.items()}
            wanted, at = sorted(set().union(*shas.values())) if shas else [], {}
            for store in self.k.ctx.readable():
                if store.exists():
                    for sha, copies in store.copies_of(wanted, authority=self.k.authority).items():
                        at[sha] = max([*(copy.retrieved_at for copy in copies), *([at[sha]] if sha in at else [])])
        except (StoreError, CaseError, OSError, sqlite3.Error) as error:
            raise KnowledgeError(f"die Dokumente hinter den Fußnoten sind gerade nicht lesbar: {error}") from None
        return {key: day(max(at[sha] for sha in found if sha in at)) for key, found in shas.items() if any(sha in at for sha in found)}

    def _source(self, key: str, notes: list[dict], fetched: str | None) -> dict:
        typed, address = self.typed.get(key, {}), notes[0]["address"]
        name = next((one["name"] for one in notes if "nummer" in one["mark"]), notes[0]["name"])
        short, full = _REGISTER.sub("", name).replace(": ", ", ", 1), name
        if paper := _paper_of(name, address):
            short, full = f"{paper[0]} {paper[2]}", _PAPER.sub(f"{paper[1]} ({paper[0]}) {paper[2]}", name)
        elif notes[0]["law"]:
            short = short.removesuffix(", geltende Fassung")
        kurz, voll, link = typed.get("kurz") or short, typed.get("voll") or full, typed.get("link", "auto")
        web, law = not address.startswith("original:"), notes[0]["law"]
        printed = web and (link == "ja" or link == "auto" and not law and not has_number(name, typed.get("voll", ""), address))
        entry = voll
        if printed:
            entry += f", {online(address)}" + (f", abgerufen am {fetched}" if fetched else "")
        elif law and not typed.get("voll") and fetched:
            entry += f", abgerufen am {fetched}"
        return {"key": key, "adresse": address if web else "", "kurz": kurz, "voll": voll, "kurz_auto": short, "voll_auto": full, "link": link,
                "gedruckt": printed, "eintrag": _ended(entry), "gesetz": law, "verdeckt": HIDDEN in entry + kurz,
                "ohne_tag": printed and not fetched,
                "namen": list(dict.fromkeys(one["name"] for one in notes if "nummer" in one["mark"]))}
