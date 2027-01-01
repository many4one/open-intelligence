"""A finished article out of a draft and its quotes (ADR-082, addendum of 30.12.2026, stage 3), for a Claude session.

The session writes the draft in Markdown and puts a mark behind each sentence that rests on a source: ``{frist}``. A second
file says what the marks stand for: the sources (name and web address) and, per mark, its source and the words quoted
from it. ``Build`` looks up every quote in the stored document of its source and makes the text with numbered notes, the
pages of the PDFs and the list of sources with the quotes hanging on it.

- **One note per source and page**, numbered as they appear. Marks side by side that lead to the same place are one note.
- **All or nothing.** A quote that is not found, a mark nobody explains or a missing day stops the article.
- **A paper of the register of lobbyists** is named with two days: the one in the paper, which the session gives and which
  must stand in the stored text, and the one it was sent, which comes from the register entry. Neither is guessed.
- **What the author wrote stays.** A new version of an article is refused if one of her sentences is missing from the draft.

That a quote stands in the original says nothing about whether it carries the sentence: nobody assessed that."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date
import re
import unicodedata

from open_intelligence.cases.store import CaseStore
from open_intelligence.knowledge import articles as texts_of_articles, flownotes, flowown, flowtext, texts
from open_intelligence.knowledge.flownotes import NOT_CHECKABLE, REGISTER, Held, Item, held, items_of
from open_intelligence.knowledge.lesung import ReadingError
from open_intelligence.knowledge.store import KnowledgeError

SOURCE_NAME = "Entwurf mit Zitaten"
FORM = "bericht"                    # of a new article, if none is named
SHOWN_DAYS = 6
NEAR = 1000                         # characters
_NAME = r"[\w-]{1,60}"
_KEY = re.compile(_NAME)
_MARK = re.compile(r"\{(" + _NAME + r")\}")
_RUN = re.compile(r"(?:\{" + _NAME + r"\})+")
_IN_LINK = re.compile(r"\[[^\[\]\n]*\{[^\[\]\n]*\]\(|\]\([^()\n]*\{")      # a mark in the words or the address of a link or picture
_AFTER_LABEL = re.compile(r"\{:[^{}\n]*\}[ \t]*\{")               # a mark behind the label of a passage
_HEADING = re.compile(r"(?m)^\s{0,3}#.*$")
_LOCKED = re.compile(r"(?m)^>[ \t]*\[\[A(\d{1,12})\]\][ \t]*$")       # a quote she put into the text herself
_ADDRESS = re.compile(r"https?://[^\s()<>\"]+")
_LABEL = re.compile(r"[^\[\]\n{}]+")
_NUMBER = re.compile(r"SG\d{10}")
RULES = {"title_rule": "der Entwurf braucht genau eine Überschrift „# …“",
         "flow_block_quote": "ein Blockzitat ist nur als Interview-Zitat erlaubt, mit der letzten Zeile > — Name, JJJJ-MM-TT"}
MONTHS = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November",
          "Dezember")
_BEGINS = ("jan", "feb", "mär", "apr", "mai", "jun", "jul", "aug", "sep", "okt", "nov", "dez")
_ALSO = {"mar": 3, "mrz": 3, "mae": 3, "may": 5, "oct": 10, "dec": 12}
_WORD = (r"(?:Januar|January|Jan|Februar|February|Feb|M(?:ä|a\u0308|ae)rz|March|Mär|Mrz|Mar|April|Apr|Mai|May|Juni|June|Jun|"
         r"Juli|July|Jul|August|Aug|September|Sept|Sep|Oktober|October|Okt|Oct|November|Nov|Dezember|December|Dez|Dec)\b\.?")
_YEAR = r"(?:19|20)\d\d"
_DAY = re.compile(
    rf"(?<![\d.])(?:(?P<d1>\d{{1,2}})\.\s*(?P<m1>\d{{1,2}})\.\s*(?P<y1>{_YEAR})|(?P<d2>\d\d)\.(?P<m2>\d\d)\.(?P<y2>\d\d)|"
    rf"(?P<y3>{_YEAR})-(?P<m3>\d\d)-(?P<d3>\d\d)|(?P<d4>\d{{1,2}})(?:(?:\.|st|nd|rd|th)\s*|[ \t]+)(?P<m4>{_WORD}),?\s+(?P<y4>{_YEAR})|"
    rf"\b(?P<m5>{_WORD})\s+(?P<d5>\d{{1,2}}),\s*(?P<y5>{_YEAR})|\b(?P<m6>{_WORD})\s+(?P<y6>{_YEAR}))(?!\d|\.\d)", re.I)
_GIVEN = re.compile(rf"\d{{1,2}}\.\d{{1,2}}\.{_YEAR}|(?:\d{{1,2}}\. )?(?:{'|'.join(MONTHS)}) {_YEAR}")

Day = tuple[int, int, int]          # year, month, day (0: only the month is named)


def days_in(text: str) -> list[tuple[int, int, Day]]:
    """(start, end, day) of every date in a text that names at least month and year, in the usual German and English forms."""
    found = []
    for m in _DAY.finditer(text):
        form = next(n for n in "123456" if m[f"y{n}"])
        month, year = m[f"m{form}"], int(m[f"y{form}"]) + (2000 if form == "2" else 0)
        if not month.isdecimal():
            begins = unicodedata.normalize("NFC", month).casefold()[:3]
            month = _BEGINS.index(begins) + 1 if begins in _BEGINS else _ALSO[begins]
        day = int(m[f"d{form}"]) if form != "6" else 0
        try:
            date(year, int(month), day if form != "6" else 1)
        except ValueError:
            continue
        found.append((m.start(), m.end(), (year, int(month), day)))
    return found


def _over(start: int, end: int, hidden) -> bool:
    return any(start < b and a < end for a, b in hidden)


def _touched(versions) -> tuple[set, set]:
    """What a person brought in and what a person took out, of what stands in the last version or is missing there; each
    version of a person against the one before it, so that an undo counts. ``versions``: (what stands in it, whether a
    person wrote it), in order."""
    before, came, went = set(), set(), set()
    for now, person in versions:
        if person:
            came, went = (came | now - before) - (before - now), (went | before - now) - (now - before)
        before = now
    return came & before, went - before


def _squeezed(text: str) -> str:
    return re.sub(r"[\s\u00ad-]+", "", text).casefold()


def _says(line: str) -> str:
    """The bare words of a line, without marks, links, labels, signs and what cannot be seen."""
    line = re.sub(r"\[([^\[\]]*)\]\([^()]*\)", r"\1", flowtext.LABEL.sub("", _MARK.sub("", line)))
    line = "".join(c for c in unicodedata.normalize("NFC", line) if unicodedata.category(c) != "Cf")
    return " ".join(re.findall(r"[^\W_]+", line)).casefold()


def said(day: Day) -> str:
    return f"{day[2]:02d}.{day[1]:02d}.{day[0]}" if day[2] else f"{MONTHS[day[1] - 1]} {day[0]}"


@dataclass
class Source:
    key: str
    name: str
    address: str
    day: Day | None = None
    day_given: bool = False             # the session said which day the paper names, or that it names none
    remarks: list[str] = field(default_factory=list)
    sent: str = ""

    @property
    def register(self) -> bool:
        """Whether the address is that of a paper in the register of lobbyists (not of an entry there)."""
        return (flownotes._key(self.address) or "").startswith(REGISTER + "media/")


@dataclass
class Plan:
    """What the second file says: the sources by their key, and per mark its source and its quote (None: a mere pointer)."""
    sources: dict[str, Source]
    marks: dict[str, tuple[str, Item | None]]


def _fields(one, what: str, needed: set[str], allowed: set[str]) -> dict:
    if not isinstance(one, dict) or not needed <= set(one) <= allowed:
        raise ReadingError(f"{what}: erwartet werden {', '.join(sorted(needed))}"
                           + (f" und, wenn nötig, {', '.join(sorted(allowed - needed))}" if allowed - needed else ""))
    return one


def plan_of(data) -> Plan:
    """The second file: ``{"quellen": [{"kuerzel", "name", "adresse", "datum"}], "zitate": [{"marke", "quelle", "zitat",
    "seite", "kennung"}]}``. ``datum`` is for papers of the register of lobbyists: the day in the paper, "" if it names none."""
    data = _fields(data, "die Datei", {"quellen", "zitate"}, {"quellen", "zitate"})
    if not all(isinstance(data[part], list) for part in data):
        raise ReadingError("quellen und zitate sind Listen")
    sources: dict[str, Source] = {}
    marks: dict[str, tuple[str, Item | None]] = {}
    for at, one in enumerate(data["quellen"], 1):
        what = f"Quelle {at}"
        one = _fields(one, what, {"kuerzel", "name", "adresse"}, {"kuerzel", "name", "adresse", "datum"})
        if not all(isinstance(v, str) for v in one.values()):
            raise ReadingError(f"{what}: alle Angaben sind Text")
        key, name, address = one["kuerzel"], " ".join(one["name"].split()), one["adresse"].strip()
        if not _KEY.fullmatch(key) or key in sources:
            raise ReadingError(f"{what}: das Kürzel fehlt, hat verbotene Zeichen oder steht schon da")
        if not name or not _LABEL.fullmatch(name) or "PDF-Seite" in name:
            raise ReadingError(f"{what} ({key}): der Name ist leer, hat Klammern [ ] {{ }} oder nennt eine PDF-Seite; "
                               "die Seite setzt das Programm")
        if not _ADDRESS.fullmatch(address) or "#page=" in address:
            raise ReadingError(f"{what} ({key}): die Adresse beginnt mit http, hat keine Leerzeichen und runden Klammern "
                               "(dafür %28 und %29) und nennt keine Seite")
        if any(flownotes._key(address) == flownotes._key(s.address) for s in sources.values()):
            raise ReadingError(f"{what} ({key}): diese Adresse hat schon eine andere Quelle")
        day = None
        if (one.get("datum") or "").strip():
            found = days_in(one["datum"].strip())
            if not found or not _GIVEN.fullmatch(one["datum"].strip()):
                raise ReadingError(f"{what} ({key}): das Datum heißt TT.MM.JJJJ oder „Juli 2025“; steht keines im Papier: \"\"")
            day = found[0][2]
        sources[key] = Source(key, name, address, day, "datum" in one)
    for at, one in enumerate(data["zitate"], 1):
        one = _fields(one, f"Zitat {at}", {"marke", "quelle"}, {"marke", "quelle", "zitat", "seite", "kennung"})
        mark, source = one["marke"], one["quelle"]
        if not isinstance(mark, str) or not _KEY.fullmatch(mark) or mark in marks:
            raise ReadingError(f"Zitat {at}: die Marke fehlt, hat verbotene Zeichen oder steht schon da")
        if not isinstance(source, str) or source not in sources:
            raise ReadingError(f"Zitat {at} ({mark}): diese Quelle steht nicht bei den Quellen")
        item = None
        if one.get("zitat") is not None:
            try:
                item, = items_of([{"nummer": [*sources].index(source) + 1, "zitat": one["zitat"], "seite": one.get("seite"),
                                   "kennung": one.get("kennung")}])
            except ReadingError:
                raise ReadingError(f"Zitat {at} ({mark}): das Zitat ist Text aus mehreren Wörtern, die Seite eine Zahl, "
                                   "die kennung Text") from None
        elif one.get("seite") is not None or one.get("kennung") is not None:
            raise ReadingError(f"Zitat {at} ({mark}): eine Seite oder kennung ohne Zitat prüft niemand; lass sie weg")
        marks[mark] = source, item
    return Plan(sources, marks)


REFUSED = ("im Text oder im Namen einer Quelle steht gesperrter Wortlaut, oder das lässt sich gerade nicht prüfen; so wird "
           "der Artikel nicht gespeichert")

FAILED = ("das Speichern ist gescheitert, der Artikel steht nicht im Bestand; den Grund nennt das Programm hier nicht, weil er "
          "gesperrten Wortlaut verraten könnte")


class Build(flownotes.Lookup):
    """One article made of a draft: ``look`` says what stands against it, ``save`` stores it as a new flowing text, or as
    the next version of one."""

    WHERE = "der Quelle"

    def __init__(self, knowledge, slug: str, draft: str, plan: Plan, *, case: str = "", form: str | None = None):
        super().__init__(knowledge, slug, case=case)
        self.plan, self.form, self.given = plan, form, draft
        if form is not None:
            flowtext.marker(form)
        self.draft, self.seo = flowtext.split_seo(draft.replace("\r\n", "\n").lstrip("\ufeff").rstrip() + "\n")
        self.body, self.limits = "", ""
        self.hers: list[tuple[str, bool]] = []          # the versions so far, and which of them a person wrote
        try:
            self.articles.article(slug)
        except KnowledgeError:
            pass                        # a new one; ``_save`` refuses a name that is taken
        else:
            self._open()
            self.hers = self.articles.written(slug, self.version["number"])
        # its own copies: what is found here is not written into the plan
        self.sources = {key: replace(source, remarks=[]) for key, source in plan.sources.items()}
        self.lines = [flowown.SourceLine(n, s.name, s.address, (), 0, 0) for n, s in enumerate(self.sources.values(), 1)]
        self.used = list(dict.fromkeys(_MARK.findall(self.draft)))
        self.items = {mark: Item(item.note, item.quote, item.page, item.kennung) for mark in self.used
                      if (item := plan.marks.get(mark, ("", None))[1])}
        self.problems: list[str] = []
        self.remarks: list[str] = []

    def _called(self, line: flowown.SourceLine) -> str:
        return [*self.sources][line.number - 1]

    # -- looking ------------------------------------------------------------------------------------------------

    def look(self, *, actor: str) -> None:
        """Fill ``problems`` (each stops the article) and ``remarks``. Nothing is stored."""
        self._look_at_place()
        self._look_at_draft()
        self.look_up(list(self.items.values()), actor=actor)
        self.problems += [f"{mark}: {item.said}" for mark, item in self.items.items() if item.said]
        used = {self.plan.marks[mark][0] for mark in self.used if mark in self.plan.marks}
        sources = [s for key, s in self.sources.items() if key in used]
        documents = held(self.k, [s.address for s in sources])
        for source in sources:
            self._look_at_source(source, documents[source.address], actor)
        if unused := [mark for mark in self.plan.marks if mark not in self.used]:
            self.remarks.append("Nicht verwendet: " + ", ".join(unused))
        if self.version is not None:
            self._look_at_versions()
        if not self.seo:
            self.remarks.append("Angaben für Suchmaschinen fehlen")
        if not self.problems:
            text = self.made(claims=False)
            hidden, across = self.articles._hidden(text, texts_of_articles.read(text)[1], record=False)
            if hidden or across:                # not said where, nor which quote it is
                self.problems.append(REFUSED)

    def _look_at_place(self) -> None:
        if self.version is None and not texts_of_articles._SLUG.fullmatch(self.slug):
            self.problems.append("der Kurzname besteht aus Kleinbuchstaben, Ziffern und Bindestrichen, höchstens 64 Zeichen")
        if self.version is not None and self.articles.open_drafts(self.slug):
            self.problems.append("im Artikel wartet noch ein Vorschlag auf eine Entscheidung")

    def _look_at_draft(self) -> None:
        draft, there = self.draft, {int(n) for n in _LOCKED.findall(self.body)}
        if unknown := [mark for mark in self.used if mark not in self.plan.marks]:
            self.problems.append("Marken ohne Eintrag bei den Zitaten: " + ", ".join(unknown))
        rest = "\n".join(flowtext.LABEL.sub("", line) for line in _MARK.sub("", draft).split("\n"))
        if "{" in rest or "}" in rest or _AFTER_LABEL.search(draft):
            self.problems.append("im Entwurf steht eine unlesbare Marke; eine Marke heißt {kuerzel} und steht vor {: .kennzeichen}")
        headings = [m[0] for m in _HEADING.finditer(draft)]
        if _IN_LINK.search(draft) or any(_MARK.search(line) for line in headings):
            self.problems.append("eine Marke steht in einem Link, einem Bild oder einer Überschrift; sie gehört hinter einen Satz")
        if any("{" in value or "}" in value for value in self.seo.values()):
            self.problems.append("in den Angaben für Suchmaschinen steht eine Marke")
        if any(_says(line) == _says(flowown.SOURCES) for line in headings) or flowown.NOTE.search(draft):
            self.problems.append("Fußnoten und den Teil „Quellen“ setzt das Programm; lass sie im Entwurf weg")
        if any(_says(line) == _says(flowtext.LIMITS) for line in draft.split("\n")):
            self.problems.append("den Teil über die Prüfung schreibt nicht die Sitzung; lass ihn weg")
        if "[[" in _LOCKED.sub(lambda m: "" if int(m[1]) in there else m[0], draft):
            self.problems.append("im Entwurf steht eine eigene Marke [[…]]")
        self.problems += [f"das feste Zitat A{claim} ist gerade nicht verwendbar" for claim in dict.fromkeys(
            int(n) for n in _LOCKED.findall(draft)) if claim in there and self.articles._locked_quote(claim, recorded=True)]
        if any(_says(line) == _says(flowtext.SEO) for line in headings):
            self.problems.append("die Angaben für Suchmaschinen stehen am Ende unter „" + flowtext.SEO + "“: - Suchtitel: …, "
                                 "- Kurzbeschreibung: …, - Adresse: …")
        for name, value in self.seo.items():
            if len(value) > flowtext.SEO_LIMITS[name]:
                self.problems.append(f"{flowtext.SEO_FIELDS[name]}: höchstens {flowtext.SEO_LIMITS[name]} Zeichen")
        if self.seo.get("adresse") and not flowtext._ADDRESS.fullmatch(self.seo["adresse"]):
            self.problems.append("Adresse: nur Kleinbuchstaben, Ziffern und Bindestriche, zum Beispiel altersvorsorgedepot-2027")
        if not self.used:
            self.problems.append("im Entwurf steht keine Marke")
        spoken, before = self._spoken(draft), self._spoken(self.body)
        if spoken and self.version is None:
            self.remarks.append(f"Worte aus Gesprächen im Entwurf: {len(spoken)}. Ihren Wortlaut prüft das Programm nicht")
        elif spoken - before:
            self.problems.append("ein Zitat aus einem Gespräch ist neu oder verändert; das schreibt nur die Autorin selbst")
        elif before - spoken:
            self.remarks.append(f"Zitate aus Gesprächen, die im Entwurf fehlen: {len(before - spoken)}")
        if not self.problems:
            text = self.made(claims=False)
            if texts_of_articles.holds_placeholder(text):
                self.problems.append("eine Zeile beginnt mit „[gesperrt]“; das ist für gesperrte Stellen da")
            for problem in texts_of_articles.flow_problems(text)[:1]:
                self.problems.append((f"Absatz {problem['position']}: " if problem["position"] else "")
                                     + RULES.get(problem["code"], "das ist in einem Fließtext nicht erlaubt"))

    @staticmethod
    def _spoken(body: str) -> set[str]:
        return set(flowtext.interview_quotes(flowown.NOTE.sub("", _MARK.sub("", flowown.without_sources(
            flowtext.split_limits(flowtext.split_seo(body)[0])[0])))))

    def _look_at_source(self, source: Source, documents: list[Held], actor: str) -> None:
        if not documents:
            self.remarks.append(f"{source.key}: unter dieser Adresse ist kein Dokument gespeichert")
        read, unread = [], 0
        for document in documents:
            if found := self._text(document, actor):
                read.append((document, *found))
            else:                       # a record without a text field of its own is no copy of the paper
                unread += self._unread(document)
        if unread or documents and not read:
            self.remarks.append(f"{source.key}: " + ("eine weitere gespeicherte Fassung ist " if read else "") + NOT_CHECKABLE)
        if not source.register:
            if source.day_given:
                self.problems.append(f"{source.key}: das Datum gehört in den Namen; die Angabe datum ist für Papiere aus dem "
                                     "Lobbyregister")
            return
        read.sort(key=lambda r: flownotes.FORMS.index(self._form(r[1]["representation"])))
        # a day hidden in one copy of the paper is not taken from another; of a copy nobody may read here that is not known
        barred = {day for _, _, text, hidden in read for a, b, day in days_in(text) if _over(a, b, hidden)}
        covered = [_squeezed(text[a:b]) for _, _, text, hidden in read for a, b in hidden]      # also where a line breaks it
        open_days = [[(a, day) for a, b, day in days_in(text) if day not in barred
                      and not any(_squeezed(text[a:b]) in words for words in covered)] for _, _, text, _ in read]
        if unread:
            source.remarks.append("das Datum im Papier ist nicht prüfbar")
        elif read:
            there = self._days(read[0][2], open_days[0])
            source.remarks.append("im Papier: " + ", ".join(there) if there else
                                  "am Anfang und Ende des Papiers steht kein lesbares Datum")
            if self._form(read[0][1]["representation"]) == "json":
                source.remarks.append("gespeichert ist nur der Text des Registers, nicht das PDF; deshalb ohne Seitenzahl")
        if not source.day_given:
            self.problems.append(f"{source.key}: nenne bei datum den Tag, der im Papier steht, oder \"\", wenn keiner darin steht")
        elif source.day and (unread or not read):
            self.problems.append(f"{source.key}: das Datum ist nicht prüfbar; ohne Datum: \"\"")
        elif source.day and not any(day == source.day for days in open_days for _, day in days):
            self.problems.append(f"{source.key}: das Datum {said(source.day)} steht so nicht im gespeicherten Papier")
        source.sent = self._sent({(d.sha256, d.pointer) for d, *_ in read})
        source.remarks.append(f"laut Lobbyregister übermittelt am {source.sent}" if source.sent else
                              "das Versanddatum steht nicht im Bestand")
        ends = {day for a, b, day in days_in(source.name) if source.name[:a].endswith("vom ") and not source.name[b:].strip(" .)")}
        if re.search(r"\bLobbyregister\b", source.name) or {said(day) for day in ends} & {
                source.sent, said(source.day) if source.day else ""}:
            self.problems.append(f"{source.key}: im Namen steht das Datum des Papiers oder das Lobbyregister; beides setzt das "
                                 "Programm")
        elif ends - {day for days in open_days for _, day in days} or ends and unread:
            self.problems.append(f"{source.key}: der Tag am Ende des Namens steht nicht prüfbar im gespeicherten Papier; lass ihn weg")

    @staticmethod
    def _days(text: str, days: list[tuple[int, Day]]) -> list[str]:
        """The days on the first and on the last page (of a text without pages: near its two ends), where a paper says when
        it was written."""
        last = text.rstrip("\f \n").count("\f") + 1
        found = dict.fromkeys((day, page) for at, day in days
                              if (page := texts.page_of(text, at)) in (1, last)
                              or page is None and (at < NEAR or at > len(text) - NEAR))
        return [said(day) + (f" (Seite {page})" if page else "") for day, page in found][:SHOWN_DAYS]

    def _sent(self, read: set[tuple[str, str]]) -> str:
        """The day the register says, from entries the session may read; '' if none or if they disagree."""
        days = {day for sha, pointer, day in CaseStore(self.k.ctx).sent_days() if (sha, pointer) in read}
        found = re.fullmatch(r"(\d{4})-(\d\d)-(\d\d)", days.pop()) if len(days) == 1 else None
        return f"{found[3]}.{found[2]}.{found[1]}" if found else ""

    def _look_at_versions(self) -> None:
        """What the author did stays: her sentences and the quotes she put in are asked back, her fields for search engines
        (also one she took out) and the part on what was checked are kept. A sentence she struck out that comes back and a
        line of a source she wrote that goes are named."""
        old, seo = flowtext.split_seo(self.body)
        self.limits = flowtext.split_limits(old)[1]

        def touched(what) -> tuple[set, set]:
            return _touched((what(body), person) for body, person in self.hers)
        came, went = touched(lambda body: set(flowtext.split_seo(body)[1].items()))
        mine = {name: seo[name] for name, _ in came} | {name: "" for name, _ in went if name not in seo}
        if changed := [title for name, title in flowtext.SEO_FIELDS.items()
                       if name in mine and self.seo.get(name, mine[name]) != mine[name]]:
            self.remarks.append("Es bleibt, wie die Autorin es selbst gesetzt oder herausgenommen hat: " + ", ".join(changed))
        self.seo = {name: value for name, value in {**seo, **self.seo, **mine}.items() if value}
        if self.problems:
            return
        text, number = self.made(claims=False), self.version["number"]
        quotes = sorted(set(_LOCKED.findall(self.body)) - set(_LOCKED.findall(text)), key=int)
        if quotes:
            self.problems.append(f"feste Zitate aus Version {number} fehlen im Entwurf; setze sie wieder als eigenen Absatz ein: "
                                 + ", ".join(f"> [[A{claim}]]" for claim in quotes))

        def words(body: str) -> set[str]:
            return set(flowown.authored([(_LOCKED.sub("", flowown.without_sources(body)), True)]))
        now, (came, went) = words(text), touched(words)
        if lost := came - now:
            self.problems.append((f"{len(lost)} Sätze der Autorin aus Version {number} fehlen" if len(lost) > 1 else
                                  f"ein Satz der Autorin aus Version {number} fehlt") + " im Entwurf; übernimm, was sie "
                                 "geschrieben hat, Wort für Wort")
        if back := went & now:
            self.remarks.append(f"Sätze, die die Autorin gestrichen oder geändert hatte und die wieder dastehen: {len(back)}")

        def named(body: str) -> set[tuple[str, str]]:
            return {(line.label, line.address) for line in flowown.source_lines(body)}
        gone = touched(named)[0] - named(text)
        if numbers := [str(line.number) for line in flowown.source_lines(self.body) if (line.label, line.address) in gone]:
            self.remarks.append(f"Im Quellenverzeichnis von Version {number} hat die Autorin diese Zeilen selbst geschrieben; so "
                                "stehen sie nicht mehr da: " + ", ".join(numbers))
        def hanging(body: str) -> set[int]:
            return {claim for line in flowown.source_lines(body) for claim in line.claims}
        out = touched(hanging)[1]
        if marks := [mark for mark, item in self.items.items() if not item.said and out & set(
                self.k.verbatim_at(item.version, item.start, item.end, case=self._wording(item)[0]))]:
            self.remarks.append("Zitate, die die Autorin herausgenommen hatte und die wieder dranhängen: " + ", ".join(marks))
        before, now = len(hanging(self.body)), self._quotes() + len(hanging(text))      # in ``text`` only those of ``_limits``
        if now < before:
            self.remarks.append(f"In Version {number} hängen {before} Zitate, jetzt sind es {now}")

    # -- making -------------------------------------------------------------------------------------------------

    def _named(self, source: Source) -> str:
        if not source.register:
            return source.name
        number = _NUMBER.search(source.address)
        place = "Lobbyregister" + (f" {number[0]}" if number else "") + (f", übermittelt am {source.sent}" if source.sent else "")
        return source.name + (f" vom {said(source.day)}" if source.day else "") + f" ({place})"

    def _places(self) -> dict[tuple[str, int], list[Item]]:
        """The notes in the order they appear: (source, page or 0) with the quotes of each."""
        places: dict[tuple[str, int], list[Item]] = {}
        for mark in self.used:
            source, item = self.plan.marks[mark][0], self.items.get(mark)
            here = places.setdefault((source, item.found_page or 0 if item else 0), [])
            if item:
                here.append(item)
        return places

    def _quotes(self) -> int:
        return len({(place, item.start, item.end) for place, items in self._places().items() for item in items})

    def _limits(self, numbers: dict[str, int], lines: list[str]) -> str:
        """Her part on what was checked, its notes with the numbers of now; a source only she names there keeps its line
        and its quotes that may be used now."""
        old = {line.address: line for line in flowown.source_lines(self.body)}

        def note(m) -> str:
            if m[2] not in numbers and m[2] in old:
                numbers[m[2]] = len(lines) + 1
                lines.append(f"{numbers[m[2]]}. [{old[m[2]].label}]({m[2]})" + "".join(
                    f" [[A{claim}]]" for claim in old[m[2]].claims
                    if self.articles._locked_quote(claim, recorded=True) is None))
            return f"[{numbers.get(m[2], m[1])}]({m[2]})"
        return flowown.NOTE.sub(note, self.limits)

    def made(self, *, claims: bool) -> str:
        """The article: notes for the marks, the list of sources, the fields for search engines."""
        places = self._places()
        numbers = {place: n for n, place in enumerate(places, 1)}

        def address(place) -> str:
            whole = self.sources[place[0]].address
            return f"{flowown.base_of(whole)}#page={place[1]}" if place[1] else whole

        def notes(run) -> str:
            here = dict.fromkeys((self.plan.marks[mark][0], item.found_page or 0 if (item := self.items.get(mark)) else 0)
                                 for mark in _MARK.findall(run[0]))
            return "".join(f"[{numbers[place]}]({address(place)})" for place in here)
        lines = []
        for place, items in places.items():
            page = f", PDF-Seite {place[1]}" if place[1] else ""
            hanging = "".join(f" [[A{claim}]]" for claim in dict.fromkeys(i.claim for i in items)) if claims else ""
            lines.append(f"{numbers[place]}. [{self._named(self.sources[place[0]])}{page}]({address(place)}){hanging}")
        text = _RUN.sub(notes, self.draft).strip("\n")
        if self.limits:
            text += f"\n\n{self._limits({address(place): n for place, n in numbers.items()}, lines)}"
        return flowtext.with_seo("\n".join([text, "", flowown.SOURCES, "", *lines, ""]), self.seo)

    def report(self) -> str:
        """What was found, for the session: its own marks and names, pages and days, no quote."""
        old = f"Version {self.version['number']}" if self.version else "neu"
        found = [item for item in self.items.values() if not item.said]
        out = [f"Artikel {self.slug} | {old} | {len(self.items)} Zitate, {len(found)} gefunden, "
               f"{len(self.items) - len(found)} nicht"]
        for mark, item in self.items.items():
            if not item.said and (item.found_page or item.remark):
                out.append(f"{mark}: gefunden" + (f", PDF-Seite {item.found_page}" if item.found_page else "")
                           + (f" ({item.remark})" if item.remark else ""))
        for source in self.sources.values():
            if source.register and source.remarks:
                out.append(f"Lobbypapier {source.key}: {'; '.join(source.remarks)}; Name: {self._named(source)}")
        out += [f"Hinweis: {remark}" for remark in self.remarks]
        if self.problems:
            out += [f"Fehlt: {problem}" for problem in self.problems]
            return "\n".join([*out, "So entsteht kein Artikel.", ""])
        places = self._places()
        if without := [str(n) for n, items in enumerate(places.values(), 1) if not items]:
            out.append("Fußnoten ohne Zitat: " + ", ".join(without))
        return "\n".join([*out, f"Fertig: {len(places)} Fußnoten, {self._quotes()} Zitate.", ""])

    def save(self, *, basis: int | None, actor: str, tools: str) -> dict:
        """Store the article: a new flowing text without ``basis``, else the version after it. Everything the text can be
        refused for without its quotes is asked before the first claim is made; a claim made here stays if the text is
        refused after all, and the next try uses it."""
        if self.problems:
            raise ReadingError("der Artikel ist noch nicht fertig")
        if self.version is None and basis is not None:
            raise ReadingError("diesen Artikel gibt es noch nicht; lass --artikel-version weg")
        if self.version is not None:
            if basis is None:
                raise ReadingError(f"diesen Artikel gibt es schon (Version {self.version['number']}); für eine neue Fassung "
                                   "nenne --artikel-version")
            self._ready(basis)
        again = Build(self.k, self.slug, self.given, self.plan, case=self.case, form=self.form)
        again.look(actor=actor)         # what is blocked or was written since the answer was given
        if (again.report(), again.made(claims=False) if not again.problems else "") != (self.report(), self.made(claims=False)):
            raise ReadingError("seit der Prüfung hat sich etwas geändert; ruf den Befehl noch einmal auf")
        text = self.made(claims=False)
        title, passages = texts_of_articles.read(text)
        new = {"title": title, "kind": "artikel"} if self.version is None else None
        try:
            self.articles._protect(text, passages)
        except KnowledgeError:          # its words would say which hidden quote the text repeats
            raise ReadingError(REFUSED) from None
        try:
            if new:
                self.articles._new_article(self.slug, title=title, kind="artikel", beside=False)
            for item in self.items.values():
                item.claim = self._claim(item, actor)
            return self.articles._save(self.slug, self.made(claims=True), actor=actor, origin="imported", tools=tools,
                                       source_name=SOURCE_NAME, basis=basis, flow=self.form or (FORM if new else None), new=new)
        except texts_of_articles.VersionConflict:
            raise
        except KnowledgeError:
            raise ReadingError(FAILED) from None
