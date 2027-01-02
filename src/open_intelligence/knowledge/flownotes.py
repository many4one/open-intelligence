"""The quotes of the numbered notes of a flowing text (ADR-082, addendum of 30.12.2026).

A quote hangs on a line of the list of sources as the mark of a verbatim claim (``flowown.source_lines``). Here: which
stored documents a web address stands for, the rules that follow from it, and the hanging of quotes a Claude session names
(``Notes``).

- **A quote comes from the document its line names** (``origin_problems``): its original is stored under the address of
  the line, or a case holds it with this address. A quote from another document is no quote of this source.
- **What is blocked or may not be passed on stops the text** (``source_problems``), also behind a note without a quote and
  for a document that belongs to no case.

That a quote stands in the original says nothing about whether it carries the sentence with the note: nobody assessed that.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from os.path import commonprefix
import re
import sqlite3

from open_intelligence.cases import prior_law
from open_intelligence.cases.store import CaseError, CaseStore
from open_intelligence.data import addresses, output, protection
from open_intelligence.data.original_store import StoreError
from open_intelligence.documents import source_text
from open_intelligence.knowledge import articles as texts_of_articles, flowown, flowtext, texts
from open_intelligence.knowledge.lesung import PROVIDER_URL, ReadingError, _hidden, handed_out, stores_of
from open_intelligence.knowledge.store import MAX_QUOTE_CHARS, TEXT_QUOTE, KnowledgeError, KnowledgeStore

SOURCE_NAME = "Zitate zu Fußnoten"
REGISTER = "https://www.lobbyregister.bundestag.de/"        # the day a paper was sent there is not the day it was written
REGISTER_PROVIDER = "lobbyregister"
FORMS = ("pdf", "html", "plain", "json")                    # the form read first


@dataclass(frozen=True)
class Held:
    """A stored document of a web address."""
    sha256: str
    pointer: str
    content_type: str


def _key(address: str) -> str | None:
    return addresses.same_key(address)


def held(k: KnowledgeStore, urls) -> dict[str, list[Held]]:
    """Per web address the documents stored under it, in a case or in none, and those a case names with it."""
    urls = list(dict.fromkeys(urls))
    found = {url: {(sha, ""): Held(sha, "", kind or "") for sha, kind, _ in rows}
             for url, rows in addresses.stored_under(k.ctx, urls, authority=k.authority).items()}
    linked: dict[str | None, list[tuple[str, str]]] = {}
    for link, sha, pointer in CaseStore(k.ctx).linked() if urls else ():
        linked.setdefault(_key(link), []).append((sha, pointer))
    for url in urls:
        key = _key(url)
        for sha, pointer in linked.get(key, ()) if key else ():
            if pointer:                     # the text is a field of this record, not the record as a whole
                found[url].pop((sha, ""), None)
            found[url].setdefault((sha, pointer), Held(sha, pointer, "json" if pointer else ""))
    return {url: list(rows.values()) for url, rows in found.items()}


def from_register(k: KnowledgeStore, sha256s, *addresses_shown) -> set[str]:
    """Those of these originals that are papers of the register of lobbyists: fetched there, or all of them if one of the
    addresses shown for them leads there. The day given for one is the day it was sent."""
    if any((_key(url) or "").startswith(REGISTER) for url in addresses_shown):
        return set(sha256s)
    return {sha for store in k.ctx.readable() if store.exists()
            for sha, copies in store.copies_of(sorted(set(sha256s)), authority=k.authority).items()
            if any(copy.provider == REGISTER_PROVIDER or any(url.startswith(REGISTER) for url in addresses.addresses_of(copy))
                   for copy in copies)}


def _addresses(k: KnowledgeStore, sha: str, pointer: str, linked) -> set[str]:
    """Every web address an original is stored under, or named with in a case for this field of it."""
    keys = {_key(link) for link, member, field_ in linked if (member, field_) == (sha, pointer)}
    for store in k.ctx.readable():
        if store.exists():
            for retrieval in store.list(authority=k.authority, sha256=sha):
                keys |= {*map(_key, addresses.addresses_of(retrieval)), _key((retrieval.metadata or {}).get("official_link"))}
    return keys - {None}


def origin_problems(articles, body: str) -> list[dict]:
    """The quotes on a source line that come from another document than the line names, as ``{at, code, claim, note,
    problem}`` (``at``: where the line begins)."""
    lines = [line for line in flowown.source_lines(body) if line.claims]
    if not lines:
        return []
    found, known, linked = [], {}, None
    for line in lines:
        for claim in line.claims:
            try:
                row = articles._quote_evidence(claim)
                if row is None:
                    continue            # no locked quote: ``Articles._locked_quote`` says so
                version = articles.k.text_version(row["text_version"])
                text = version["original_sha256"], version["pointer"]
                if text not in known:
                    linked = CaseStore(articles.k.ctx).linked() if linked is None else linked
                    known[text] = _addresses(articles.k, *text, linked)
                other = _key(line.address) not in known[text]
            except (KnowledgeError, StoreError, CaseError, OSError, sqlite3.Error):
                other = True
            if other:
                found.append({"at": line.start, "code": "quote_other_source", "claim": claim, "note": line.number,
                              "problem": f"claim A{claim} is no quote from the document that source {line.number} names"})
    return found


def source_problems(articles, body: str) -> list[dict]:
    """What stands against the documents a text leads to now, as ``{at, code, note, problem}``: one is blocked, or may not
    be passed on. Every web address of the text counts, on a line of a source or anywhere else (``note`` is None then).
    Only what is stored can be known."""
    from open_intelligence.knowledge.export import Exporter         # export imports ``articles``
    lines = [(line.start, line.number, line.address) for line in flowown.source_lines(body)]
    named = {address for _, _, address in lines}
    lines += [(at, None, address) for at, address in flowown.other_addresses(body) if address not in named]
    if not lines:
        return []
    k, exporter, asked, found = articles.k, Exporter(articles), {}, []
    try:
        documents = held(k, [address for _, _, address in lines])
        blocked = k.ctx.blocked_among(sorted({d.sha256 for rows in documents.values() for d in rows}))
    except (KnowledgeError, StoreError, CaseError, OSError, sqlite3.Error):
        return [{"at": lines[0][0], "code": "note_source_unchecked", "note": lines[0][1],
                 "problem": "the documents this text leads to cannot be checked now"}]
    said = set()
    for at, number, address in lines:
        which = f"source {number}" if number is not None else f"the address {address} in the text"
        for sha in dict.fromkeys(d.sha256 for d in documents[address]):
            if (at, number, sha) in said:       # another way to read the same address
                continue
            said.add((at, number, sha))
            if sha in blocked:
                found.append({"at": at, "code": "note_source_blocked", "note": number,
                              "problem": f"the document of {which} is blocked"})
                continue
            if sha not in asked:
                asked[sha] = exporter._passable(sha)[0]
            if asked[sha]:
                found.append({"at": at, "code": "note_source_not_passable", "note": number,
                              "problem": f"the document of {which} may not be passed on: {asked[sha]}"})
    return found


# -- which quote belongs to a sentence ------------------------------------------------------------------------------------

# words of more than three letters that stand in any sentence (German, English): two texts that share only these share nothing
_FILLERS = frozenset("""aber alle allem allen aller allerdings alles also andere anderem anderen anderer anderes auch beide beiden beim bereits bisher
    dabei dadurch dafür daher damit danach dann daran darauf darin darum dass davon davor dazu dein deine dem denen denn deren dessen deshalb dies diese
    diesem diesen dieser dieses doch dort durch eben eher eine einem einen einer eines einmal etwa etwas ganz ganze ganzen gegen genau gibt haben hatte
    hatten hier hinter ihnen ihre ihrem ihren ihrer immer jede jedem jeden jeder jedes jedoch jetzt kann kein keine keinem keinen keiner können könne
    könnte könnten laut machen macht manche mehr meist müssen musste muss nach nämlich nicht nichts noch nötig oder ohne rund schon sehr sein seine seinem
    seinen seiner seit selbst sich sind sogar solche solchen soll sollen sollte sollten somit sondern sonst sowie statt über überhaupt unter viel viele
    vielen von vor während wäre waren wären wegen weil weiter weitere weiteren welche welchen welcher wenig wenige wenigen weniger wenn werde
    werden wieder will wird wollen worden wurde wurden würde würden zudem zwar zwischen
    about after also been before being between both could does from have here into more most much only other over same should some such than that their
    them then there these they this those through under very were what when where which while will with would""".split())


def _alike(one: str, other: str) -> float:
    """1 for the same word, less for another form of it (``Anlage``, ``Anlagen``), 0 for another word."""
    return 1 if one == other else 0.7 if len(commonprefix([one, other])) >= 5 else 0


def quote_for(at: int, sentences: list[str], quotes: list[str]) -> int | None:
    """Which of the quotes of one note belongs to the sentence ``at`` of those that carry the note, or None if that is not
    clear. A note stands for a page of a document, so its quotes serve several sentences, and nothing stored says which. As
    many quotes as sentences stand in the same order, unless the words clearly name another one; otherwise the words decide.
    A guess to sort a page by: it never says that a quote carries the sentence. A quote that may not be shown is ''."""
    def words(text: str) -> set[str]:
        return {word for word in re.findall(r"\w+", text.casefold()) if word.isdigit() or len(word) > 3 and word not in _FILLERS}
    spoken = [words(quote) for quote in quotes]
    scores = [0.0] * len(quotes)
    for word in words(sentences[at]):
        found = [max((_alike(word, other) for other in there), default=0) for there in spoken]
        scores = [score + one / max(1, sum(map(bool, found))) for score, one in zip(scores, found)]
    ranked = sorted(scores, reverse=True)
    clear = scores.index(ranked[0]) if ranked[0] >= 1 and (len(ranked) == 1 or ranked[0] >= 1.5 * ranked[1]) else None
    if len(sentences) != len(quotes):
        return clear
    return at if clear in (None, at) else None


# -- hanging quotes on the notes ----------------------------------------------------------------------------------------

@dataclass
class Item:
    """A quote somebody names for a note, and what became of it."""
    note: int
    quote: str
    page: int | None = None
    kennung: str = ""                   # the stored text it is taken from, where an address has several
    said: str = ""                      # why it cannot hang there; '' if it can
    remark: str = ""
    document: Held | None = None
    version: int = 0
    start: int = 0
    end: int = 0
    found_page: int | None = None
    claim: int | None = None
    line: flowown.SourceLine | None = field(default=None, repr=False)


NOT_THERE = "steht so nicht im gespeicherten Dokument"
NOT_CHECKABLE = "nicht prüfbar: das Dokument ist gesperrt, für externe KI nicht erlaubt oder nicht lesbar"


def _unread_said(number: int) -> str:
    return f"{number} weitere Fassung{'en' if number > 1 else ''} nicht prüfbar"


def items_of(data) -> list[Item]:
    """The quotes of a file: a list of ``{"nummer": 12, "zitat": "…", "seite": 5}``, ``seite`` (the page of the PDF, not
    the printed number) if it is known, ``kennung`` (as ``bestand`` names it) for one certain text of an address."""
    if not isinstance(data, list) or not data:
        raise ReadingError("die Datei ist eine Liste von Zitaten: [{\"nummer\": 12, \"zitat\": \"…\", \"seite\": 5}]")
    out = []
    for at, one in enumerate(data, 1):
        if not isinstance(one, dict) or not set(one) <= {"nummer", "zitat", "seite", "kennung"} or type(one.get("nummer")) is not int \
                or not isinstance(one.get("zitat"), str) or len(one["zitat"].split()) < 2 \
                or not (one.get("seite") is None or type(one["seite"]) is int and one["seite"] > 0) \
                or not (one.get("kennung") is None or isinstance(one["kennung"], str) and one["kennung"]):
            raise ReadingError(f"Eintrag {at}: erwartet werden nummer (Zahl), zitat (Text) und, wenn bekannt, seite (Zahl)")
        out.append(Item(one["nummer"], " ".join(one["zitat"].split()), one.get("seite"),
                        one.get("kennung") or ""))
    return out


class Lookup:
    """Quotes looked up in the documents of numbered sources (``lines``), for a Claude session."""

    WHERE = "der Fußnote"

    def __init__(self, knowledge: KnowledgeStore, slug: str, *, case: str = ""):
        self.k, self.slug, self.case = knowledge, slug, case
        self.since = output.begin(knowledge.ctx)            # before the first read (ADR-079, E-1)
        self.articles = texts_of_articles.Articles(knowledge)
        self.version: dict | None = None
        self.lines: list[flowown.SourceLine] = []
        self._read: dict[Held, tuple | None] = {}
        self._textless: set[Held] = set()
        if case:
            CaseStore(knowledge.ctx).get(case)

    def _open(self) -> None:
        """The latest version of the flowing text, as ``version`` and ``body``. Refuses one that is no flowing text or holds
        something hidden."""
        self.version, _, _ = self.articles.editable(self.slug)
        if self.version is None or flowtext.form_of(self.version["parser"]) is None:
            raise ReadingError("dieser Artikel ist kein Fließtext")
        if self.version["protected"]:
            raise ReadingError("im Artikel steht eine gesperrte Stelle; sie muss zuerst heraus")
        self.body = self.articles._raw_version(self.slug, self.version["number"])["body"]

    def _called(self, line: flowown.SourceLine) -> str:
        return str(line.number)

    def look_up(self, items: list[Item], *, actor: str) -> list[Item]:
        """Each item with its place in the document of its note, or with why it has none."""
        by_number: dict[int, list] = {}
        for line in self.lines:
            by_number.setdefault(line.number, []).append(line)
        wanted = {by_number[i.note][0].address for i in items if len(by_number.get(i.note, ())) == 1}
        documents, hidden_texts = held(self.k, sorted(wanted)), self.articles._hidden_texts(record=False)
        for item in items:
            lines = by_number.get(item.note, [])
            if len(lines) != 1:
                item.said = "die Nummer steht mehrmals im Quellenverzeichnis" if lines else \
                    "diese Nummer steht nicht im Quellenverzeichnis"
                continue
            item.line = lines[0]
            if len(item.quote) > MAX_QUOTE_CHARS:
                item.said = f"zu lang: höchstens {MAX_QUOTE_CHARS} Zeichen, dieses hat {len(item.quote)}"
                continue
            if hidden_texts.reason(texts_of_articles._text(item.quote)) is not None:
                item.said = NOT_CHECKABLE       # wherever it is hidden: no answer says where else it stands
                continue
            self._place(item, documents[item.line.address], actor)
            if not item.said and hidden_texts.reason(texts_of_articles._text(self._wording(item)[1])) is not None:
                item.said = NOT_CHECKABLE
        self._elsewhere([item for item in items if item.said == NOT_THERE], documents)
        return items

    def _elsewhere(self, items: list[Item], documents: dict[str, list[Held]]) -> None:
        """Say of a quote its source does not hold which other source of the text does, among the documents read here."""
        for item in items:
            notes = []
            for line in self.lines:
                for document in documents.get(line.address, ()):
                    found = self._read.get(document)
                    if found and (m := source_text.quote_pattern(item.quote, found[0]["representation"]).search(found[1])) \
                            and not any(m.start() < end and start < m.end() for start, end in found[2]):
                        notes.append(self._called(line))
                        break
            if notes:
                item.said += f"; es steht im Dokument {self.WHERE} " + ", ".join(notes[:3]) + (" und weiterer" if len(notes) > 3 else "")

    def _text(self, document: Held, actor: str) -> tuple | None:
        """(text version, its text, the hidden ranges in it) of a document a session may have, else None."""
        if document not in self._read:
            self._read[document] = None
            try:
                protection.examine_model_request(       # its rules and its blocks, as for every document a session reads
                    self.k.ctx, self.k.authority, protection.originals_subject([document.sha256]),
                    protection.ModelEndpoint(PROVIDER_URL), env={})
                version, text = self.k.stored_text(document.sha256, document.pointer, TEXT_QUOTE, actor=actor)
                with stores_of(self.k) as stores:
                    self._read[document] = version, text, _hidden(stores, document.sha256, version["sha256"], text)
            except (KnowledgeError, StoreError, source_text.OriginalError, OSError, sqlite3.Error) as error:
                if (getattr(error, "failure", None) or {}).get("code") == "no_json_text":
                    self._textless.add(document)        # it may be read, and holds no text in this field
        return self._read[document]

    def _unread(self, document: Held) -> bool:
        """Of a document ``_text`` gave nothing of: whether it may be a copy that could not be read here."""
        return document not in self._textless and (document.pointer != "" or "json" not in document.content_type)

    def _place(self, item: Item, documents: list[Held], actor: str) -> None:
        if not documents:
            item.said = "unter dieser Adresse ist kein Dokument gespeichert"
            return
        read, unread, better = [], 0, False
        for document in documents:
            found = self._text(document, actor)
            if found is None:           # a record without a text field of its own is no text that could hold the quote
                unread += self._unread(document)
            else:
                read.append((self._form(found[0]["representation"]), document, *found))
        if item.kennung:
            read = [r for r in read if f"{r[1].sha256[:12]}-{r[2]['sha256'][:12]}" == item.kennung]
            if not read:
                item.said = "die genannte Fassung (kennung) liegt nicht unter dieser Adresse oder ist nicht prüfbar"
                return
        read.sort(key=lambda r: (FORMS.index(r[0]), r[1].sha256, r[1].pointer))
        elsewhere: set[int] = set()
        for form, document, version, text, hidden in read:
            places = [m.span() for m in source_text.quote_pattern(item.quote, version["representation"]).finditer(text)]
            if any(a < end and start < b for a, b in places for start, end in hidden):
                item.said = NOT_CHECKABLE
                return
            pages = {texts.page_of(text, a) for a, _ in places}
            if item.page is not None and pages and pages != {None}:
                elsewhere |= pages - {None}
                places = [span for span in places if texts.page_of(text, span[0]) == item.page]
            elif len(pages) > 1:
                item.said = "steht auf mehreren Seiten (" + ", ".join(map(str, sorted(pages))) + "); nenne die Seite"
                return
            if places:
                item.document, item.version, (item.start, item.end) = document, version["id"], places[0]
                item.found_page = texts.page_of(text, item.start)
                item.remark = "steht nur im Text des Registers, nicht im gespeicherten PDF" if better and form == "json" else ""
                self._which_law(item, [r for r in read if source_text.quote_pattern(
                    item.quote, r[2]["representation"]).search(r[3])])
                if item.said:           # which text is meant comes first: nothing is said of the one read first
                    return
                if unread and not item.kennung:         # says nothing of whether it holds the words
                    item.remark = "; ".join(filter(None, (item.remark, _unread_said(unread))))
                obstacle = self._not_passable(document.sha256)
                if obstacle:
                    item.said = "die Quelle darf nicht weitergegeben werden"
                return
            better = better or form == "pdf"
        if elsewhere:
            item.said = f"steht nicht auf Seite {item.page}, sondern auf Seite " + ", ".join(map(str, sorted(elsewhere)))
        elif not read:
            item.said = NOT_CHECKABLE
        else:
            item.said = NOT_THERE + (f" ({_unread_said(unread)})" if unread else "")

    def _which_law(self, item: Item, holding: list) -> None:
        """An address of the law holds another text after a change. Words that stand in several stored texts of it, one of
        them earlier law (``cases.prior_law``), hang nowhere until somebody says which is meant; words of earlier law are
        said to be that."""
        earlier = CaseStore(self.k.ctx).prior_law()
        if len({r[1].sha256 for r in holding}) > 1 and any(r[1].sha256 in earlier for r in holding):
            if any(m.start() < end and start < m.end() for _, _, version, text, hidden in holding
                   for m in source_text.quote_pattern(item.quote, version["representation"]).finditer(text)
                   for start, end in hidden):
                item.said = NOT_CHECKABLE       # hidden in one of them, whichever was read first: none is named
                return
            item.said = "steht in mehreren gespeicherten Fassungen dieser Adresse; nenne mit kennung, welche gemeint ist: " + "; ".join(
                f"{r[1].sha256[:12]}-{r[2]['sha256'][:12]} (" + (prior_law.version(earlier[r[1].sha256])
                                                                 if r[1].sha256 in earlier else "nicht als bisheriges Recht")
                + ")" for r in holding)
        elif recht := earlier.get(item.document.sha256):
            item.remark = f"bisheriges Recht, {prior_law.version(recht)}; heute kann dort ein anderer Text stehen"

    @staticmethod
    def _form(representation: str) -> str:
        return "json" if representation.startswith("JSON field") else "pdf" if representation == source_text.PDF_TEXT else \
            "html" if representation == source_text.HTML_TEXT else "plain"

    def _not_passable(self, sha: str) -> str | None:
        from open_intelligence.knowledge.export import Exporter
        return Exporter(self.articles)._passable(sha)[0]

    def _wording(self, item: Item) -> tuple[str, str]:
        """(the case its claim belongs to, '' for none; the text of its claim)."""
        d, case = item.document, self.case
        if case:
            try:
                self.k.check_case_document(case, d.sha256, d.pointer)
            except KnowledgeError:
                case = ""               # no confirmed document of the case: a claim of its own
        return case, self.k.verbatim_text(f"Laut {self.k._attribution_name(d.sha256, d.pointer, case)}", item.quote)

    def hand_out(self, text: str) -> str:
        """``text`` for the session: decided and recorded for every document it says something of, then returned
        (as ``Reading.hand_out``)."""
        read = {document: found for document, found in self._read.items() if found}
        if not read:
            return text                 # nothing was read: it only says what the text itself and the store lack
        return handed_out(self.k, text, {d.sha256 for d in read}, since=self.since, unchanged=lambda stores: all(
            _hidden(stores, document.sha256, version["sha256"], stored) == hidden
            for document, (version, stored, hidden) in read.items()))

    def _ready(self, basis: int) -> None:
        """Refuse a new version made from another one than ``basis``, or beside a proposal that waits."""
        if self.version["number"] != basis:
            raise ReadingError(f"der Artikel steht bei Version {self.version['number']}, nicht bei {basis}")
        if self.articles.open_drafts(self.slug):
            raise ReadingError("im Artikel wartet noch ein Vorschlag auf eine Entscheidung")

    def _claim(self, item: Item, actor: str) -> int:
        case, _ = self._wording(item)
        for claim in self.k.verbatim_at(item.version, item.start, item.end, case=case):
            if self.articles._locked_quote(claim) is None:
                return claim
        page = item.found_page
        return self.k.add_verbatim_claim(sha256=item.document.sha256, quote=item.quote, actor=actor,
                                         pointer=item.document.pointer, case=case, page=page)["claim"]


class Notes(Lookup):
    """The quotes of the notes of one flowing text, for a Claude session: everything is looked up and decided first, then
    the claims are made and the text is saved as one new version, or nothing is."""

    def __init__(self, knowledge: KnowledgeStore, slug: str, *, case: str = ""):
        super().__init__(knowledge, slug, case=case)
        self._open()
        self.lines = flowown.source_lines(self.body)

    def report(self, items: list[Item]) -> str:
        """What became of each quote, for the session. Names numbers and pages, no wording and no name of a source."""
        good = [i for i in items if not i.said]
        lines = [f"Artikel {self.slug} | Version {self.version['number']} | {len(items)} Zitate, {len(good)} gefunden, "
                 f"{len(items) - len(good)} nicht"]
        for at, i in enumerate(items, 1):
            words = i.said or ("gefunden" + (f", PDF-Seite {i.found_page}" if i.found_page else "")
                               + (f" ({i.remark})" if i.remark else ""))
            lines.append(f"{at}. Fußnote {i.note}: {words}")
        without = [line.number for line in self.lines if not line.claims and line.number not in {i.note for i in good}]
        if without:
            lines.append("Fußnoten ohne Zitat: " + ", ".join(map(str, without)))
        return "\n".join(lines) + "\n"

    def save(self, items: list[Item], *, basis: int, actor: str) -> dict:
        """Hang the quotes that were found on their lines, as one new version made from version ``basis``. A claim that
        says the same is used again. A claim made here stays if the text cannot be saved; the next try uses it."""
        self._ready(basis)
        good, hanging = [i for i in items if not i.said], {}
        if not good:
            raise ReadingError("keines der Zitate wurde gefunden; es gibt nichts zu speichern")
        for item in good:
            item.claim = self._claim(item, actor)
            hanging.setdefault(item.line.start, []).append(item.claim)
        return self.articles._save(self.slug, flowown.hung(self.body, hanging), actor=actor, origin="imported",
                                   source_name=SOURCE_NAME, basis=basis)
