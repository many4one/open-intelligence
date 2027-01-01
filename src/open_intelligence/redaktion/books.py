"""The Redaktion, book projects (ADR-082, addendum of 1.1.2027): the outline of a book, how far each chapter is, and its texts one after the
other to read or to print as a draft.

Thin pages: what a book is, what may be shown of it and how far a chapter is, is decided in ``knowledge.books``. A chapter is written, checked
and released on the page of its article like every other text."""

from __future__ import annotations

import sqlite3

from starlette.requests import Request
from starlette.routing import Route

from open_intelligence.cases.store import CaseError, CaseStore
from open_intelligence.data import protection
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import ScopeError
from open_intelligence.documents.source_text import OriginalError
from open_intelligence.knowledge import books, flowtext
from open_intelligence.knowledge.articles import HIDDEN, Articles
from open_intelligence.knowledge.books import Books
from open_intelligence.knowledge.lesung import ReadingError
from open_intelligence.knowledge.store import KnowledgeError
from open_intelligence.redaktion.app import Config, InputError, _back, _number, _page, _stores
from open_intelligence.redaktion.editor import print_parts
from open_intelligence.redaktion.messages import german
from open_intelligence.redaktion.orders import STATES, _page_of, _parts, _quotes, _with_notes, as_html, flow_of, without_title

# what the page calls how far a chapter is, and how it is marked
WORDS = {books.PLANNED: ("geplant", ""), books.EMPTY: ("noch ohne Text", ""), books.DRAFT: ("Entwurf", "status-offen"),
         books.RELEASED: ("freigegeben", "status-ok"), books.WITHDRAWN: ("zurückgezogen", "status-nein"),
         books.LAPSED: ("Freigabe gilt nicht mehr", "status-nein"), books.UNCHECKED: ("gerade nicht prüfbar", "status-offen"),
         books.LOST: ("Text nicht gefunden", "status-nein")}
FIELDS = ("titel", "worum", "seiten", "notiz", "nummer", "web")
ORDERS = {**STATES, "angeboten": "Das Ergebnis ist da. Sieh es dir an und übernimm es oder nicht.",
          "ueberholt": "Du hast den Text seitdem geändert. Sage in der Claude-Sitzung noch einmal: „Hol die Aufträge ab.“"}
FETCH = "Sage jetzt in der Claude-Sitzung: „Hol die Aufträge ab.“"


def _books(request: Request) -> tuple[Config, Articles, Books]:
    """With the authority to refer to sources: whether a release holds asks for it, and so does what a person types."""
    config: Config = request.app.state.config
    articles = Articles(_stores(config, reference=True)[2])
    return config, articles, Books(articles, config.order_dir.parent)


@_page_of
async def books_page(request: Request):
    _, _, store = _books(request)
    found, lost = store.all()
    return _page(request, "books.html.j2", books=found, lost=lost, limits=books.ABOUT)


@_page_of
async def create_book(request: Request):
    config, _, store = _books(request)
    form = await request.form()
    book = store.create(actor=config.actor, **{name: str(form.get(name, "")) for name in books.ABOUT})
    return _back(f"/buecher/{book}", "Buch angelegt. Jetzt kannst du die Kapitel eintragen.")


@_page_of
async def book_page(request: Request):
    _, articles, store = _books(request)
    book = store.shown(request.path_params["id"])
    used = {text["slug"] for one in book["kapitel"] for text in (one, one["webfassung"]) if text}
    return _page(request, "book.html.j2", book=book, words=WORDS, limits=books.ABOUT, chapter_limits=books.CHAPTER, pages_limit=books.MAX_PAGES,
                 texts=[text for text in articles.flowing() if text["slug"] not in used], prefix=books.PREFIX.strip(), orders=ORDERS, cases=CaseStore(articles.k.ctx).list(),
                 external=protection.allows(articles.k.ctx.protection, protection.Endpoint.EXTERNAL),
                 written=sum(_readable(one) for one in book["kapitel"]))


@_page_of
async def change_book(request: Request):
    """Every change of a book: ``was`` names it, ``stand`` the state the page showed."""
    config, _, store = _books(request)
    form = await request.form()
    book, was, chapter = request.path_params["id"], str(form.get("was", "")), str(form.get("kapitel", ""))
    of = (book, _number(form, "stand"))
    given, which = {name: str(form.get(name, "")) for name in FIELDS}, str(form.get("welcher", books.BOOK_TEXT))
    fresh = bool(form.get("gelesen"))
    place = f"kapitel-{chapter}" if chapter else ""
    if was == "angaben":
        store.change(*of, fresh=fresh, actor=config.actor, **{name: str(form.get(name, "")) for name in books.ABOUT})
        said, place = "Die Angaben zum Buch sind gespeichert.", ""
    elif was == "neu":
        new = store.add(*of, after=str(form.get("nach", "")), actor=config.actor, **given)
        said, place = "Kapitel eingetragen.", f"kapitel-{new}"
        if form.get("recherche"):
            said = f"{said} {_research_all(store, book, new, str(form.get('fall', '')), given['web'] == 'ja', config.actor)}"
    elif was == "aufnehmen":
        store.take(*of, [str(slug) for slug in form.getlist("text")], after=str(form.get("nach", "")), actor=config.actor)
        said, place = "Aufgenommen.", "gliederung"
    elif was == "recherche":
        store.research(*of, chapter, str(form.get("fall", "")), which=which, actor=config.actor)
        said = f"Der Auftrag liegt im Briefkasten. {FETCH}"
    elif was == "aendern":
        store.edit(*of, chapter, fresh=fresh, actor=config.actor, **given)
        said = "Kapitel gespeichert."
    elif was in ("hoch", "runter"):
        store.move(*of, chapter, -1 if was == "hoch" else 1, actor=config.actor)
        said = "Kapitel verschoben."
    elif was == "stelle":
        store.place(*of, chapter, str(form.get("nach", "")), actor=config.actor)
        said = "Kapitel verschoben."
    elif was == "heraus":
        store.take_out(*of, chapter, actor=config.actor)
        said, place = "Kapitel aus der Gliederung genommen. Sein Text bleibt unter „Artikel“.", "gliederung"
    elif was == "verbinden":
        slug = str(form.get("text", ""))
        if not slug:
            raise InputError("wähle einen Text aus")
        store.connect(*of, chapter, slug, which=which, actor=config.actor)
        said = "Der Text gehört jetzt zu diesem Kapitel."
    elif was == "loesen":
        store.connect(*of, chapter, "", which=which, actor=config.actor)
        said = "Der Text gehört nicht mehr zu diesem Kapitel. Er bleibt unter „Artikel“."
    elif was == "schreiben":
        slug = store.write(*of, chapter, which=which, actor=config.actor)
        return _back(f"/fliesstext/{slug}", "Der Text ist angelegt, bisher nur mit Überschrift. Du kannst ihn jetzt schreiben.")
    else:
        raise InputError("das geht hier nicht")
    return _back(f"/buecher/{book}", said, place)


def _research_all(store: Books, book: str, chapter: str, case: str, web: bool, actor: str) -> str:
    """The orders for a chapter that was entered just now: for the book and, if wanted, for its Webfassung. What is refused is said
    with what is kept already: the chapter stands in the book."""
    placed = 0
    for which in books.TEXTS[:2 if web else 1]:
        try:
            store.research(book, store.shown(book)["stand"], chapter, case, which=which, actor=actor)
            placed += 1
        except (KnowledgeError, ReadingError, CaseError, StoreError, ScopeError) as error:
            why = german(str(error))
        except sqlite3.OperationalError:        # said here: the page of the error would say that nothing was kept
            why = "Der Bestand ist gerade beschäftigt. Versuche es gleich noch einmal"
        else:
            continue
        return f"{'Der Auftrag für die Webfassung' if placed else 'Der Rechercheauftrag'} ließ sich nicht ablegen: {why}"
    return f"{'Zwei Aufträge liegen' if placed == 2 else 'Der Auftrag liegt'} im Briefkasten. {FETCH}"


# -- the texts one after the other ------------------------------------------------------------------------------------------

def _readable(chapter: dict) -> bool:
    return bool(chapter["slug"]) and chapter["stand"] != books.EMPTY


def _text(articles: Articles, chapter: dict, *, printed: bool) -> dict:
    """The text of a chapter for the page; ``missing``: why there is none."""
    if chapter["stand"] == books.LOST:
        return {"missing": "Der Text dieses Kapitels ist nicht mehr da."}
    if not _readable(chapter):
        return {"missing": "Dieses Kapitel hat noch keinen Text."}
    try:
        version, body = flow_of(articles, chapter["slug"])
        texts, claims = _parts(body)
        shown = _quotes(articles, claims)
        quotes = [shown[claim] for claim in claims]
        texts[0] = without_title(texts[0])
        found = {"version": version, "opinion": flowtext.opinion_line(flowtext.form_of(version["parser"]))}
        if printed:
            return {**found, **print_parts(articles, texts, quotes)}
        inline, numbered = _with_notes(chapter["slug"], version, body)
        return {**found, "parts": [as_html(text, inline, numbered) for text in texts], "quotes": quotes}
    except (KnowledgeError, ReadingError, StoreError, InputError, OriginalError, CaseError, ScopeError) as error:
        return {"missing": f"Dieses Kapitel lässt sich gerade nicht zeigen: {german(str(error))}"}


@_page_of
async def read_book(request: Request):
    """Every chapter as its article stands now, drafts too: a working view, no released edition. ``ansicht=druck``: as it would be
    printed, with the notes of each chapter behind it."""
    _, articles, store = _books(request)
    book = store.shown(request.path_params["id"])
    printed = request.query_params.get("ansicht") == "druck"
    chapters = [{**one, "ueberschrift": books.without_prefix(one["text"]) if _readable(one) and one["text"] != HIDDEN else one["titel"],
                 **_text(articles, one, printed=printed)} for one in book["kapitel"]]
    return _page(request, "book_read.html.j2", book=book, chapters=chapters, printed=printed, words=WORDS, hidden=HIDDEN)


def routes() -> list[Route]:
    return [Route("/buecher", books_page), Route("/buecher", create_book, methods=["POST"]),
            Route("/buecher/{id}", book_page), Route("/buecher/{id}", change_book, methods=["POST"]),
            Route("/buecher/{id}/lesen", read_book)]
