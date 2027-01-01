"""A book project (ADR-082, addendum of 1.1.2027): which texts belong into a book, in which order, and what is still missing.

A book is an outline of one workspace. It lies beside the store, ``einordnung/buecher/<workspace>/<id>.json``, written through
``Orders`` like the reading before a release; no schema step. The file holds what a person typed and, per chapter, the uid of its
article, **never a text**. How far a chapter is, is worked out from the article whenever it is asked (``chapters``): there is no second
rule for what is released, and nothing here releases, locks or hands out anything.

A chapter has a text for the book and, if the person wants one, a second one for the public site (its „Webfassung“). Each is an article of its
own. Either can be researched: ``research`` puts an order for that article into the tray (``Orders.place``), by the rules of every order.

- **Every change names the state it was made on** (``stand``); a book that changed meanwhile refuses it. One change at a time.
- **Hidden wording** is treated as for a dossier (``knowledge.filing``), with the same limits: what is typed is refused if it repeats
  some, what was typed before is covered while it does. After a deletion nothing is left to compare with. So the book and every chapter
  keep since when their words stand (``seit``): words older than a deletion go into no order and no heading until the person says
  that they were read again (``fresh``).
- **Taking a chapter out** removes its line in the outline, never an article.
- Nothing in the folder is trusted: a file that is not what this module writes is said to be unreadable and is never written over."""

from __future__ import annotations

from contextlib import ExitStack, contextmanager
from pathlib import Path
import re
import unicodedata
import uuid

from open_intelligence.cases.store import CaseStore
from open_intelligence.data import scope
from open_intelligence.data.original_store import StoreError
from open_intelligence.knowledge import articles as texts_of_articles, flowtext
from open_intelligence.knowledge.articles import HIDDEN, not_asked
from open_intelligence.knowledge.filing import FOLDER, address_from
from open_intelligence.knowledge.flowcheck import Checks
from open_intelligence.knowledge.lesung import ReadingError, Repeats
from open_intelligence.knowledge.lesung_ablage import FOLDER as TRAY, Orders, _now
from open_intelligence.knowledge.store import KnowledgeError

BOOKS = "buecher"
LOCK = ".buecher.lock"          # one change at a time in a workspace; never written to
PREFIX = "Buch: "               # of the title of a text for the book only: denkgut.eu refuses it for the site
TOOLS = "Open Intelligence"     # of the empty text made here: else its heading would count as the author's own words
FORM = "feuilleton"             # of a new chapter; the page of the article can change it
MAX_CHAPTERS, MAX_PAGES, MAX_SLUG = 100, 999, 64
# what a person types: {name: (its name in a message, the most characters, whether it may be empty, whether lines are kept)}
ABOUT = {"titel": ("der Titel", 150, False, False), "untertitel": ("der Untertitel", 200, True, False),
         "leitfrage": ("die Leitfrage", 400, True, False)}
CHAPTER = {"titel": ("der Arbeitstitel", 150, False, False), "worum": ("das Feld „Worum geht es?“", 1_000, True, True),
           "notiz": ("das Feld „Was fehlt noch?“", 2_000, True, True)}
NUMBERED = ("ja", "nein")
BOOK_TEXT, WEB_TEXT = TEXTS = ("artikel", "webtext")      # the two texts a chapter can have
PLANNED, EMPTY, DRAFT, RELEASED, WITHDRAWN = "geplant", "ohne_text", "entwurf", "freigegeben", "zurueckgezogen"
LAPSED, UNCHECKED, LOST = "gilt_nicht", "nicht_pruefbar", "text_fehlt"
_ID = re.compile(r"[0-9a-f]{32}")
AGED = ("seit diese Angaben eingetragen wurden, wurde ein gesperrtes Dokument endgültig gelöscht, oder ein Fall lässt sich gerade nicht lesen. Das "
        "Programm kann nicht prüfen, ob gesperrter Wortlaut darin steht. Lies die Angaben {of} durch und speichere sie mit dem Haken „Ich habe die Angaben noch einmal gelesen“")
CHANGED = "das Buch wurde inzwischen geändert; lade die Seite neu und versuche es noch einmal"


def only_in_book(title: str | None) -> bool:
    """Whether denkgut.eu takes a text of this title for the book only (its ``istBuchtitel``)."""
    return re.match(r"\s*buch\s*:", title or "", re.I) is not None


def without_prefix(title: str) -> str:
    return re.sub(r"\A\s*buch\s*:\s*", "", title, flags=re.I)


def _typed(value, rule: tuple) -> str:
    """``value`` as it is kept: plain words. KnowledgeError if it is missing, too long, or holds a mark."""
    what, most, empty, lines = rule
    text = unicodedata.normalize("NFC", str(value or "")).replace("\r\n", "\n").strip()
    text = text if lines else " ".join(text.split())
    if not text and not empty or len(text) > most:
        raise KnowledgeError(f"{what} {'ist' if empty else 'fehlt oder ist'} länger als {most} Zeichen")
    if any(unicodedata.category(c)[0] == "C" and c not in "\n\t" for c in text) or re.search(r"\[\[|\]\]|\{\{|\}\}", text):
        raise KnowledgeError(f"{what} ist reiner Text; Marken und unsichtbare Zeichen gehen dort nicht")
    return text


def _pages(value) -> str:
    text = str(value or "").strip()
    if text and (not re.fullmatch("[0-9]{1,3}", text) or not 1 <= int(text) <= MAX_PAGES):
        raise KnowledgeError(f"die Seitenzahl ist eine Zahl von 1 bis {MAX_PAGES}, oder das Feld bleibt leer")
    return str(int(text)) if text else ""


def _well_formed(data: dict) -> bool:
    """Whether a file has the shape this module gives it."""
    def words(one: dict, rules: dict) -> bool:
        return all(isinstance(one.get(name), str) and len(one[name]) <= rule[1] and (rule[2] or one[name])
                   for name, rule in rules.items())

    def chapter(one) -> bool:
        return isinstance(one, dict) and words(one, CHAPTER) and isinstance(one.get("id"), str) and bool(_ID.fullmatch(one["id"])) \
            and all(isinstance(one.get(text), str) for text in TEXTS) and one.get("nummer") in NUMBERED and one.get("web") in NUMBERED \
            and not (one["webtext"] and one["web"] == "nein") \
            and isinstance(one.get("seit"), str) and isinstance(one.get("seiten"), str) and bool(re.fullmatch("(?:[1-9][0-9]{0,2})?", one["seiten"]))
    kept = data.get("kapitel")
    return words(data, ABOUT) and isinstance(data.get("seit"), str) and type(data.get("stand")) is int and isinstance(kept, list) and len(kept) <= MAX_CHAPTERS \
        and all(map(chapter, kept)) and len({one["id"] for one in kept}) == len(kept)


class Books:
    """The books of one workspace. ``beside``: the folder the trays and the pictures lie in. Whether a release holds and what is typed
    are asked with the authority to refer to sources (``Operation.REFERENCE``), as on the page of an article."""

    def __init__(self, articles, beside: Path):
        self.articles, self.k = articles, articles.k
        if not self.k.ctx.is_private:
            raise KnowledgeError("Buchprojekte gibt es nur in einem Arbeitsbereich")
        self.beside = Path(beside)
        self.folder = self.beside / FOLDER / BOOKS / self.k.ctx.directory.name

    # -- the file -----------------------------------------------------------------------------------------------------------

    def _folders(self) -> tuple[Path, ...]:
        return self.folder.parent.parent, self.folder.parent, self.folder

    def _read(self, book: str) -> dict:
        """The book as kept, with its ``id``. KnowledgeError if there is none or its file cannot be believed."""
        if not isinstance(book, str) or not _ID.fullmatch(book) or any(path.is_symlink() for path in self._folders()):
            raise KnowledgeError("dieses Buch gibt es hier nicht")
        try:
            data = Orders._read(self.folder / f"{book}.json")
        except ReadingError:
            data = {}
        if data is None:
            raise KnowledgeError("dieses Buch gibt es hier nicht")
        if not _well_formed(data):
            raise KnowledgeError("die Datei dieses Buches ist nicht lesbar; sie bleibt unverändert liegen")
        return {**data, "id": book}

    @contextmanager
    def _alone(self):
        """One change at a time: nobody writes over what another window has just kept."""
        with ExitStack() as held:
            try:
                Orders.folders(*self._folders())
                held.enter_context(scope._locked(self.folder / LOCK))
            except (ReadingError, OSError):
                raise KnowledgeError("der Ordner der Buchprojekte neben dem Bestand ist nicht benutzbar; nichts gespeichert") from None
            yield

    def _write(self, book: dict, *, actor: str, new: bool = False) -> None:
        data = {**{name: value for name, value in book.items() if name != "id"}, "stand": book["stand"] + 1, "von": actor, "am": _now()}
        try:
            Orders._write(self.folder / f"{book['id']}.json", data, new=new)
        except (ReadingError, OSError):
            try:            # only the folder was not synced: the book is kept as a whole
                there = Orders._read(self.folder / f"{book['id']}.json") == data
            except ReadingError:
                there = False
            if not there:
                raise KnowledgeError("das Buch ließ sich nicht speichern; es ist, wie es war") from None

    @contextmanager
    def _changing(self, book: str, stand: int, *, actor: str):
        """The book to be changed, kept when the block ends without an error. ``stand``: what the page showed."""
        with self._alone():
            there = self._read(book)
            if there["stand"] != stand:
                raise KnowledgeError(CHANGED)
            yield there
            self._write(there, actor=actor)

    # -- hidden wording -------------------------------------------------------------------------------------------------------

    def _covered(self, fields: dict[str, str], texts) -> dict[str, str]:
        """``fields`` as they may be shown: ``[gesperrt]`` for one that repeats hidden wording, or of which that cannot be said now."""
        return dict(zip(fields, self.articles.shown_fields(list(fields.values()), texts)))

    def _taken(self, given: dict, rules: dict, before: dict | None = None, *, fresh: bool = False) -> dict[str, str]:
        """What was typed, as it is kept. A field that is covered on the page comes back as it was shown there: it keeps its words, and
        nobody can say that they read it (``fresh``)."""
        covered = self._covered({name: before[name] for name in rules}, self.articles._hidden_texts()) if before else {}
        kept, typed = {}, {}
        for name, rule in rules.items():
            text = _typed(given.get(name), rule)
            if before and text == covered[name] == HIDDEN:
                if fresh:
                    raise KnowledgeError(f"{rule[0]} ist gerade verdeckt, du kannst die Angabe also nicht gelesen haben; schreibe sie zuerst neu")
                text = before[name]
            elif HIDDEN in text:
                raise KnowledgeError(f"{rule[0]} enthält „{HIDDEN}“; so zeigt das Programm gesperrten Wortlaut. Schreibe eigene Worte")
            elif not before or text != before[name]:
                typed[rule[0]] = text
            kept[name] = text
        if texts_of_articles.plain_field_obstacles(self.k.ctx, self.k.authority, typed):
            raise KnowledgeError("eine Angabe zum Buch wiederholt gesperrten Wortlaut, oder das lässt sich gerade nicht prüfen")
        return kept

    # -- books ------------------------------------------------------------------------------------------------------------------

    def _ids(self) -> list[str]:
        if any(path.is_symlink() for path in self._folders()) or not self.folder.is_dir():
            return []
        return sorted(path.stem for path in self.folder.glob("*.json") if _ID.fullmatch(path.stem))

    def all(self) -> tuple[list[dict], int]:
        """(the books by title as they may be shown, each with ``freigegeben``, the number of its released chapters; how many
        files could not be read)."""
        found, lost = [], 0
        texts = self.articles._hidden_texts()       # as the list of the articles: a permission that ended is noticed here
        for book in self._ids():
            try:
                there = self._read(book)
            except KnowledgeError:
                lost += 1
                continue
            released = sum(self._standing(one["artikel"], texts)["stand"] == RELEASED for one in there["kapitel"])
            found.append({**there, **self._covered({name: there[name] for name in ABOUT}, texts), "freigegeben": released})
        return sorted(found, key=lambda one: (one["titel"].casefold(), one["id"])), lost

    def _one_of_its_name(self, title: str, book: str = "") -> None:
        for other in self._ids():
            try:
                same = other != book and self._read(other)["titel"].casefold() == title.casefold()
            except KnowledgeError:
                continue
            if same:
                raise KnowledgeError("ein Buch mit diesem Titel gibt es schon")

    def create(self, *, actor: str, **given) -> str:
        """A new book without chapters. Returns its id."""
        kept = self._taken(given, ABOUT)
        with self._alone():
            self._one_of_its_name(kept["titel"])
            book = uuid.uuid4().hex
            self._write({"id": book, "stand": 0, **kept, "seit": _now(), "kapitel": []}, actor=actor, new=True)
        return book

    def change(self, book: str, stand: int, *, fresh: bool = False, actor: str, **given) -> None:
        """Another title, subtitle or question. ``fresh``: the person read all of them again."""
        with self._changing(book, stand, actor=actor) as there:
            kept = self._taken(given, ABOUT, there, fresh=fresh)
            if kept["titel"] != there["titel"]:
                self._one_of_its_name(kept["titel"], book)
            there.update(kept, **({"seit": _now()} if fresh else {}))

    # -- chapters -----------------------------------------------------------------------------------------------------------------

    @staticmethod
    def _at(there: dict, chapter: str) -> int:
        for at, one in enumerate(there["kapitel"]):
            if one["id"] == chapter:
                return at
        raise KnowledgeError("dieses Kapitel gibt es in dem Buch nicht")

    @staticmethod
    def _more(given: dict) -> dict:
        number = str(given.get("nummer", ""))
        if number not in NUMBERED:
            raise KnowledgeError("sage, ob das Kapitel eine Nummer bekommt")
        web = str(given.get("web", ""))
        if web not in NUMBERED:
            raise KnowledgeError("sage, ob es zu dem Kapitel eine Webfassung geben soll")
        return {"seiten": _pages(given.get("seiten")), "nummer": number, "web": web}

    def add(self, book: str, stand: int, *, after: str = "", actor: str, **given) -> str:
        """A planned chapter behind the chapter ``after``; ``""``: at the beginning. Returns its id."""
        with self._changing(book, stand, actor=actor) as there:
            at = self._at(there, after) + 1 if after else 0
            new = {"id": uuid.uuid4().hex, **self._taken(given, CHAPTER), **self._more(given), **dict.fromkeys(TEXTS, ""), "seit": _now()}
            self._insert(there, at, [new])
        return new["id"]

    @staticmethod
    def _insert(there: dict, at: int, new: list[dict]) -> None:
        if len(there["kapitel"]) + len(new) > MAX_CHAPTERS:
            raise KnowledgeError(f"ein Buch hat höchstens {MAX_CHAPTERS} Kapitel")
        there["kapitel"][at:at] = new

    def take(self, book: str, stand: int, slugs: list[str], *, after: str = "", actor: str) -> None:
        """Flowing texts there are already as chapters behind ``after``, in this order, all or none. Each chapter is called as its text."""
        with self._changing(book, stand, actor=actor) as there:
            at, new = self._at(there, after) + 1 if after else 0, []
            titles = {text["slug"]: text["title"] for text in self.articles.flowing()}
            for slug in dict.fromkeys(slugs):
                one = {"id": uuid.uuid4().hex, **dict.fromkeys(CHAPTER, ""), **dict.fromkeys(TEXTS, ""), "seiten": "", "nummer": "ja", "web": "nein"}
                self._join({"kapitel": [*there["kapitel"], *new]}, one, BOOK_TEXT, slug)
                name = without_prefix(titles[slug])
                given = {"titel": name if len(name) <= CHAPTER["titel"][1] else name[:CHAPTER["titel"][1] - 1].rstrip() + "…"}
                # the words are as old as the article: a later version may have kept them
                new.append({**one, **self._taken(given, CHAPTER), "seit": min(v["created_at"] for v in self.articles.versions(slug))})
            if not new:
                raise KnowledgeError("wähle mindestens einen Artikel aus")
            self._insert(there, at, new)

    def edit(self, book: str, stand: int, chapter: str, *, fresh: bool = False, actor: str, **given) -> None:
        """``fresh``: the person read all the words of the chapter again."""
        with self._changing(book, stand, actor=actor) as there:
            one = there["kapitel"][self._at(there, chapter)]
            one.update(self._taken(given, CHAPTER, one, fresh=fresh), **self._more(given), **({"seit": _now()} if fresh else {}))
            if one["webtext"] and one["web"] == "nein":
                raise KnowledgeError("zu diesem Kapitel gibt es schon eine Webfassung; löse sie zuerst vom Kapitel")

    def move(self, book: str, stand: int, chapter: str, step: int, *, actor: str) -> None:
        """One place up (-1) or down (1)."""
        with self._changing(book, stand, actor=actor) as there:
            at = self._at(there, chapter)
            if step not in (-1, 1) or not 0 <= at + step < len(there["kapitel"]):
                raise KnowledgeError("weiter lässt sich das Kapitel nicht verschieben")
            there["kapitel"].insert(at + step, there["kapitel"].pop(at))

    def place(self, book: str, stand: int, chapter: str, after: str, *, actor: str) -> None:
        """Right behind the chapter ``after``; ``""``: at the beginning."""
        with self._changing(book, stand, actor=actor) as there:
            one = there["kapitel"].pop(self._at(there, chapter))
            there["kapitel"].insert(self._at(there, after) + 1 if after else 0, one)

    def take_out(self, book: str, stand: int, chapter: str, *, actor: str) -> None:
        """Out of the outline. Its article stays what it is."""
        with self._changing(book, stand, actor=actor) as there:
            del there["kapitel"][self._at(there, chapter)]

    def connect(self, book: str, stand: int, chapter: str, slug: str, *, which: str = BOOK_TEXT, actor: str) -> None:
        """Make the flowing text ``slug`` the text of the chapter (``which``: one of ``TEXTS``); ``""``: of none, the article stays."""
        with self._changing(book, stand, actor=actor) as there:
            one = there["kapitel"][self._at(there, chapter)]
            self._wanted(one, which)
            if slug:
                self._join(there, one, which, slug)
            else:
                one[which] = ""

    @staticmethod
    def _wanted(one: dict, which: str) -> None:
        if which not in TEXTS:
            raise KnowledgeError("ein Kapitel hat einen Text fürs Buch und höchstens eine Webfassung")
        if which == WEB_TEXT and one["web"] == "nein":
            raise KnowledgeError("dieses Kapitel ist nur fürs Buch; wähle zuerst „mit eigener Webfassung“")

    def _join(self, there: dict, one: dict, which: str, slug: str) -> None:
        if not self.articles.flow_form(slug):
            raise KnowledgeError("ein Kapitel ist ein Fließtext; dieser Artikel ist keiner")
        uid = self.articles.article(slug)["uid"]
        if any(uid == other[text] for other in (*there["kapitel"], one) for text in TEXTS if (other is not one or text != which)):
            raise KnowledgeError("dieser Text gehört schon zu einem Kapitel des Buches")
        one[which] = uid

    def write(self, book: str, stand: int, chapter: str, *, which: str = BOOK_TEXT, actor: str) -> str:
        """Make the text of the chapter (``which``: one of ``TEXTS``): a flowing text with its heading and its address, nothing else.
        Returns its slug."""
        with self._naming() as made, self._changing(book, stand, actor=actor) as there:
            one = there["kapitel"][self._at(there, chapter)]
            if one[which if which in TEXTS else BOOK_TEXT]:
                raise KnowledgeError("diesen Text gibt es für das Kapitel schon")
            self._make(one, which, made, actor=actor)
        return made[0]

    @staticmethod
    @contextmanager
    def _naming():
        """Names the article that was made before the book could not be kept; it would lie there unnoticed."""
        made: list[str] = []
        try:
            yield made
        except (KnowledgeError, ReadingError) as error:
            if not made:
                raise
            raise KnowledgeError(f"der Text „{made[0]}“ ist angelegt und steht unter „Artikel“, gehört aber noch nicht zum Kapitel. Lade die "
                                 f"Seite neu und verbinde ihn unter „Ändern“ mit dem Kapitel. Grund: {error}") from error

    def _make(self, one: dict, which: str, made: list[str], *, actor: str) -> str:
        """The article names the program as its tool, so the heading is not taken for the author's own words and a session may put
        another one there."""
        self._wanted(one, which)
        self._not_aged(one["seit"], "des Kapitels")
        name = without_prefix(one["titel"])
        slug = self._free(address_from(name))
        title = PREFIX + name if which == BOOK_TEXT else name
        self.articles.create(slug, title=title, actor=actor, kind="kapitel" if which == BOOK_TEXT else "artikel", flow=FORM, tools=TOOLS,
                             body=flowtext.with_seo(f"# {title}\n", {"adresse": slug}))
        made.append(slug)
        one[which] = self.articles.article(slug)["uid"]
        return slug

    # -- research ----------------------------------------------------------------------------------------------------------------------

    def _orders(self) -> Orders:
        return Orders(self.k, self.beside / TRAY)

    def research(self, book: str, stand: int, chapter: str, case: str, *, which: str = BOOK_TEXT, actor: str) -> str:
        """Put an order for the chapter into the tray: a Claude session finds the sources in ``case`` and writes the text, or puts in what
        the person says is missing. The text is made if there is none. What comes back is a new version that the person takes or leaves.
        Returns the slug of the text."""
        orders = self._orders()
        with self._alone():
            there = self._read(book)
            if there["stand"] != stand:
                raise KnowledgeError(CHANGED)
            one = there["kapitel"][self._at(there, chapter)]
            self._wanted(one, which)
            how = self._standing(one[which], self.articles._hidden_texts())
            if how["stand"] == LOST:
                raise KnowledgeError("der Text dieses Kapitels ist nicht mehr da; löse ihn zuerst unter „Ändern“ vom Kapitel")
            if how["stand"] == UNCHECKED:
                raise KnowledgeError("der Text dieses Kapitels lässt sich gerade nicht prüfen; versuche es später noch einmal")
            if how["stand"] not in (PLANNED, EMPTY, DRAFT):
                raise KnowledgeError("recherchieren geht von hier aus, solange der Text ein Entwurf ist; sonst gib den Auftrag auf der Seite des Textes")
            if how["stand"] == DRAFT and not one["notiz"]:
                raise KnowledgeError("der Text ist schon geschrieben; trage unter „Was fehlt noch?“ ein, was recherchiert werden soll")
            if how["slug"] and self._order_for(how["slug"], orders, orders.all()[0]):
                raise KnowledgeError("zu diesem Text liegt schon ein Auftrag im Briefkasten, oder sein Ergebnis wartet auf dich")
            question = self._question(there, one, which, how["stand"] == DRAFT)
            # all that can stand against the order is asked before a text is made for it
            self._not_aged(there["seit"], "zum Buch")
            self._not_aged(one["seit"], "des Kapitels")
            orders.may_be_asked(case, question)
            slug = how["slug"]
            if not slug:            # the text belongs to its chapter before the order is placed: what fails then can be done again
                with self._naming() as made:
                    slug = self._make(one, which, made, actor=actor)
                    self._write(there, actor=actor)
            orders.place(case, question, actor=actor, article=slug)
        return slug

    def _not_aged(self, since: str, of: str) -> None:
        """Refuse words from before a deletion that nobody can compare any more, as the tray does (``Repeats``). In every case: an
        article made of them is in none. What cannot be asked now counts as such a deletion."""
        if any(Repeats(self.k, case["name"], since)("–") for case in CaseStore(self.k.ctx).list()):
            raise KnowledgeError(AGED.format(of=of))

    @staticmethod
    def _question(there: dict, one: dict, which: str, written: bool) -> str:
        """The order in words, as the person reads it in the tray: what was typed for the book and the chapter, nothing else. The name of
        the other text is left out: it was made of an earlier title, and nothing compares it with hidden wording."""
        what = "dieses Buchkapitel" if which == BOOK_TEXT else "die Webfassung dieses Buchkapitels"
        parts = [f"Ergänze {what} um das, was noch fehlt" if written else f"Recherchiere und schreibe {what}"]
        parts[0] += f": „{without_prefix(one['titel'])}“."
        parts.append(f"Buch: {there['titel']}" + (f"\nLeitfrage: {there['leitfrage']}" if there["leitfrage"] else ""))
        parts += [f"{name}:\n{one[field]}" for field, name in (("worum", "Worum es geht"), ("notiz", "Was noch fehlt")) if one[field]]
        parts.append("Der Titel beginnt mit „Buch:“." if which == BOOK_TEXT else
                     "Der Titel beginnt nicht mit „Buch:“. Das Kapitel im Buch ist ein eigener Artikel.")
        return "\n\n".join(parts)

    def _order_for(self, slug: str, orders: Orders, known: list[dict]) -> dict | None:
        """The order for the article that is open now, as {id, stand}: how far it is, or ``angeboten`` (its result waits for the person)
        or ``ueberholt`` (the article went on, a session has to put it in anew). ``known``: all orders."""
        for order in known:
            if order["artikel"] != slug or order["stand"] == "zurueckgezogen":
                continue
            try:
                how = order["stand"] if order["stand"] != "fertig" else \
                    "angeboten" if orders.offered(order) else "ueberholt" if orders.outdated(order) else None
            except ReadingError:        # a damaged result is said on the page of the order
                continue
            if how:
                return {"id": order["id"], "stand": how}
        return None

    def _free(self, address: str) -> str:
        """``address`` as the name of an article that does not exist yet."""
        address = address[:MAX_SLUG - 3]
        if not address:
            raise KnowledgeError("der Arbeitstitel braucht Buchstaben oder Ziffern; daraus entsteht die Adresse des Textes")
        if re.fullmatch(r"f\d+", address):      # looks like an edition of an article on the public site
            address = f"kapitel-{address}"
        address = address.strip("-")
        with self.k._db() as db:
            there = {row["slug"] for row in db.execute("SELECT slug FROM articles")}
        return next(name for name in (address, *(f"{address}-{n}" for n in range(2, 100)), f"{address[:30]}-{uuid.uuid4().hex[:8]}")
                    if name not in there)

    # -- how far it is ---------------------------------------------------------------------------------------------------------------

    def shown(self, book: str) -> dict:
        """The book as it may be shown, its ``kapitel`` with ``nr`` ("" for one without a number) and how far each is:
        ``stand`` (a constant of this module), ``slug``, ``text`` (the title of the article), ``fassung``, ``freigabe`` ({fassung, stand}
        of an earlier release under a new draft), ``pruefung`` (``Checks.shown``), ``paket`` ({fassung, am} of the last one made),
        ``nur_buch`` (None while the title is hidden), ``warnen`` (made for the book and without „Buch:“), ``auftrag`` (``_order_for``);
        ``webfassung``: the same of its second text, None if none is wanted."""
        there = self._read(book)
        texts = self.articles._hidden_texts()       # as the page of an article: a permission that ended is noticed here
        number, out, orders = 0, [], self._orders()
        known = orders.all()[0]

        def standing(uid: str) -> dict:
            how = self._standing(uid, texts, more=True)
            return {**how, "auftrag": self._order_for(how["slug"], orders, known) if how["slug"] else None}
        for one in there["kapitel"]:
            number += one["nummer"] == "ja"
            out.append({**one, **self._covered({name: one[name] for name in CHAPTER}, texts),
                        "nr": str(number) if one["nummer"] == "ja" else "", **standing(one["artikel"]),
                        "webfassung": standing(one["webtext"]) if one["web"] == "ja" else None})
        return {**there, **self._covered({name: there[name] for name in ABOUT}, texts), "kapitel": out}

    def _standing(self, uid: str, texts, *, more: bool = False) -> dict:
        """How far the article ``uid`` is now. ``more``: also the reading, the packages and an earlier release."""
        if not uid:
            return {"stand": PLANNED, "slug": ""}
        with self.k._db() as db:
            row = db.execute("SELECT slug, kind FROM articles WHERE uid = ?", (uid,)).fetchone()
        if row is None:
            return {"stand": LOST, "slug": ""}
        found = {"slug": row["slug"], "stand": UNCHECKED, "text": HIDDEN, "fassung": None, "nur_buch": None, "warnen": False}
        try:
            stored = self.articles._raw_version(row["slug"])
            if stored is None:
                return found
            version = self.articles._shown(stored, texts)[0]
            if not_asked(version["protected"]):
                return found
            title = version["title"]
            found.update(text=title, fassung=version["number"])
            if title != HIDDEN:
                found["nur_buch"] = only_in_book(title)
                found["warnen"] = row["kind"] == "kapitel" and not found["nur_buch"]
            found["stand"] = self._release(row["slug"], version, texts)
            if more:
                if found["stand"] in (EMPTY, DRAFT):
                    found["freigabe"] = self._earlier(row["slug"], version["number"], texts)
                if found["stand"] != EMPTY:
                    found["pruefung"] = Checks(self.articles, self.beside).shown(row["slug"], version)
                found["paket"] = self._package(row["slug"])
        except (KnowledgeError, ReadingError, StoreError, OSError):
            found["stand"] = UNCHECKED
        return found

    def _release(self, slug: str, version: dict, texts) -> str:
        if version["status"] == "approved":
            approval = self.articles.approval(slug, version["number"], texts=texts)
            return RELEASED if approval["holds"] else UNCHECKED if approval["unasked"] else LAPSED
        if version["status"] == "withdrawn":
            return WITHDRAWN
        return DRAFT if version["body"] is None or has_text(version["body"]) else EMPTY

    def _earlier(self, slug: str, number: int, texts) -> dict | None:
        """The last released version before ``number``, and whether its release holds now."""
        for before in range(number - 1, 0, -1):
            version = self.articles._raw_version(slug, before)
            if version["status"] == "approved":
                return {"fassung": before, "stand": self._release(slug, version, texts)}
        return None

    def _package(self, slug: str) -> dict | None:
        """The last package made of the article. Whether it still holds is said on the page of the article."""
        with self.k._db() as db:
            row = db.execute("SELECT v.number, e.at FROM exports e JOIN articles a ON a.id = e.article JOIN article_versions v "
                             "ON v.id = e.version WHERE a.slug = ? ORDER BY e.id DESC LIMIT 1", (slug,)).fetchone()
        return {"fassung": row["number"], "am": row["at"]} if row else None


def has_text(body: str) -> bool:
    """Whether a body holds more than its headings and its fields for search engines."""
    text, _ = flowtext.split_seo(body)
    return any(line.strip() and not re.match(r"\s{0,3}#{1,6}(?:\s|$)", line) for line in text.split("\n"))
