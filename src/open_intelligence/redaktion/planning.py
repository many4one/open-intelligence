"""The pages „Termine“ and „Gesetze“: when an article is due, and which bills of the Bundestag are worth one.

Thin pages over ``knowledge.planning``. Fetching the list of bills is the only call to the network here: to DIP, only on a click, and it
names nothing but the kind of procedure and the term of the Bundestag."""

from __future__ import annotations

from datetime import date, datetime
import re
import sqlite3
from urllib.parse import urlencode

from starlette.requests import Request
from starlette.routing import Route

from open_intelligence.acquisition import dip
from open_intelligence.acquisition.http import Fetcher, FetchError
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.planning import CHOICES, GROUPS, KINDS, MAX_NOTE, MAX_WHAT, Dates, Laws
from open_intelligence.knowledge.store import KnowledgeError
from open_intelligence.redaktion.app import PAGE_SIZE, Config, InputError, _back, _page, _stores, page_number
from open_intelligence.redaktion.orders import _page_of as _page_of_reading

PERIOD = 21             # the term of the Bundestag since 2025
_PLACE = re.compile("[ag][0-9]{1,12}")     # a row of the page „Gesetze“: chosen ones above (a), the list (g)
TRANSPORT = None        # for tests: the transport of the fetcher
JOB = "gesetze"
SOON = 14               # days: what the overview reminds of
MAX_SEARCH = 100
SHOWN = {"offen": "noch nicht verkündet", **GROUPS, "alle": "alle"}
NO_KEY = ("Für die Liste fehlt der Zugangsschlüssel des Bundestags. Beende die Redaktion, rufe im Terminal scripts/bundestag-schluessel.sh auf und "
          "starte die Redaktion neu")


def _page_of(handler):
    """``_page_of`` of the orders; a folder that cannot be read or written is said, too."""
    async def answered(request: Request):
        try:
            return await handler(request)
        except OSError:
            raise KnowledgeError("der Ordner „planung“ neben dem Bestand lässt sich nicht lesen oder beschreiben; nichts wurde geändert") from None
    answered.__name__ = handler.__name__
    return _page_of_reading(answered)


def german_day(value: str) -> str:
    return ".".join(str(int(part)) for part in reversed(value.split("-"))) if value else ""


def _kept(request: Request, kind):
    config: Config = request.app.state.config
    return config, kind(Articles(_stores(config, reference=True)[2]), config.order_dir.parent)


def _when(row: dict, today: date) -> dict:
    days = (date.fromisoformat(row["datum"]) - today).days
    words = "heute" if days == 0 else "morgen" if days == 1 else f"in {days} Tagen" if days > 0 else "gestern" if days == -1 else f"seit {-days} Tagen überfällig"
    return {**row, "tag": german_day(row["datum"]), "wann": "" if row["erledigt"] else words, "vorbei": days < 0 and not row["erledigt"]}


def soon(config: Config, articles) -> dict:
    """For the overview: ``dates`` past or due soon; ``lost``: some or all could not be read. Never an error: the overview stands without it."""
    today = date.today()
    try:
        rows, lost = Dates(articles, config.order_dir.parent).due(today, SOON)
        return {"dates": [_when(row, today) for row in rows], "lost": bool(lost)}
    except (OSError, RuntimeError, ValueError, sqlite3.Error):
        return {"dates": [], "lost": True}


@_page_of
async def dates_page(request: Request):
    _, dates = _kept(request, Dates)
    rows, lost = dates.all()
    given, number = {"datum": "", "was": "", "art": "schreiben", "notiz": ""}, request.query_params.get("gesetz", "")
    if number:          # from the list of bills: filled in, not kept
        laws = _kept(request, Laws)[1].all()["gesetze"]
        law = next((one for one in laws if one["id"] == number), None)
        if law is None:
            raise InputError("dieses Gesetz steht nicht in der Liste")
        coming = next((d for d in law["in_kraft"] if d >= date.today().isoformat()), "")
        given |= {"was": law["titel"][:MAX_WHAT], "datum": german_day(coming), "notiz": "Tritt laut Bundestag an diesem Tag in Kraft, vielleicht nur in Teilen." if coming else ""}
    rows = [_when(row, date.today()) for row in rows]
    return _page(request, "dates.html.j2", dates=[r for r in rows if not r["erledigt"]], done=[r for r in rows if r["erledigt"]][::-1], lost=lost,
                 kinds=KINDS, given=given, law=number, max_what=MAX_WHAT, max_note=MAX_NOTE)


@_page_of
async def date_page(request: Request):
    _, dates = _kept(request, Dates)
    row = dates.get(request.path_params["id"])
    return _page(request, "date.html.j2", d={**row, "tag": german_day(row["datum"])}, kinds=KINDS, max_what=MAX_WHAT, max_note=MAX_NOTE)


def _typed(form) -> dict:
    return {name: str(form.get(name, "")) for name in ("datum", "was", "art", "notiz")}


@_page_of
async def add_date(request: Request):
    config, dates = _kept(request, Dates)
    form = await request.form()
    dates.add(**_typed(form), gesetz=str(form.get("gesetz", "")), actor=config.actor)
    return _back("/termine", "Der Termin ist eingetragen.")


@_page_of
async def change_date(request: Request):
    config, dates = _kept(request, Dates)
    form, name = await request.form(), request.path_params["id"]
    was = str(form.get("schritt", ""))
    if was == "aendern":
        dates.change(name, **_typed(form), actor=config.actor)
        said = "Der Termin ist geändert."
    elif was in ("erledigt", "offen"):
        dates.done(name, was == "erledigt", actor=config.actor)
        said = "Der Termin ist erledigt." if was == "erledigt" else "Der Termin steht wieder an."
    elif was == "loeschen":
        dates.remove(name)
        said = "Der Termin ist gelöscht."
    else:
        raise InputError("diesen Schritt gibt es nicht")
    return _back("/termine", said)


@_page_of
async def laws_page(request: Request):
    _, laws = _kept(request, Laws)
    jobs, asked = request.app.state.jobs, request.query_params
    running = jobs.running(JOB)          # before the list: one that arrives in between is shown by the next look
    found, last = laws.all(), jobs.last(JOB)
    rows = found["gesetze"]
    query, field = asked.get("q", "").strip()[:MAX_SEARCH], asked.get("gebiet", "")
    state = asked.get("stand") if asked.get("stand") in SHOWN else "offen"
    listed = [r for r in rows if (state == "alle" or r["gruppe"] == state or state == "offen" and r["gruppe"] in ("laufend", "beschlossen"))
              and (not field or field in r["gebiete"]) and query.casefold() in f"{r['titel']} {r['kurz']}".casefold()
              ]
    aside = 0 if query else sum(r["wahl"] == "nein" for r in listed)
    listed = [r for r in listed if r["wahl"] != "nein" or query]
    pages = max(1, -(-len(listed) // PAGE_SIZE))
    page = min(max(1, page_number(asked.get("seite"))), pages)
    today = date.today().isoformat()

    def shown(row: dict) -> dict:
        return {**row, "tag": german_day(row["datum"]), "kommt": [german_day(d) for d in row["in_kraft"] if d >= today],
                "gruppe_name": GROUPS[row["gruppe"]], "vorher": row["vorher"] and {**row["vorher"], "tag": german_day(row["vorher"]["datum"])}}
    day = ""
    if found["abgerufen"]:
        try:
            day = datetime.fromisoformat(found["abgerufen"]).astimezone().strftime("%d.%m.%Y, %H:%M Uhr")
        except ValueError:
            day = "unbekannt"
    return _page(request, "laws.html.j2", found=found, day=day, job=running, failed=_reason(last.error) if last and last.error else "",
                 picked=[shown(r) for r in rows if r["wahl"] == "auswerten"], kept=[shown(r) for r in rows if r["wahl"] == "merken"],
                 laws=[shown(r) for r in listed[(page - 1) * PAGE_SIZE:page * PAGE_SIZE]], total=len(listed), aside=aside, page=page, pages=pages,
                 states=SHOWN, state=state, query=query, field=field, fields=sorted({g for r in rows for g in r["gebiete"]}, key=str.casefold),
                 choices=CHOICES, max_note=MAX_NOTE, max_search=MAX_SEARCH)


def _reason(error: Exception) -> str:
    if isinstance(error, FetchError):
        return ("Der Bundestag hat den Zugangsschlüssel abgelehnt. Trage ihn mit scripts/bundestag-schluessel.sh neu ein."
                if error.status in (401, 403) else "Das Bundestagssystem war nicht erreichbar. Versuche es später noch einmal.")
    if isinstance(error, OSError):
        return "Die Liste ließ sich nicht speichern."
    return str(error)[:1].upper() + str(error)[1:] + "." if isinstance(error, KnowledgeError) else \
        "Die Antwort des Bundestagssystems war nicht zu verwenden."


@_page_of
async def fetch_laws(request: Request):
    config: Config = request.app.state.config
    try:
        key = dip.api_key(config.dip_key)
    except ValueError:
        raise InputError(NO_KEY) from None

    def work(progress):
        progress("Das Bundestagssystem wird gefragt", 0, 0)
        connector = dip.DIPConnector(Fetcher(dip.policy()) if TRANSPORT is None else Fetcher(dip.policy(), transport=TRANSPORT, sleep=lambda s: None),
                                     key)
        found, total = connector.bills(PERIOD)
        return {"kept": Laws(Articles(_stores(config)[2]), config.order_dir.parent).keep(PERIOD, found, total)}
    try:
        request.app.state.jobs.start(JOB, JOB, "", 0, work)
    except RuntimeError:
        raise InputError("die Liste wird gerade schon geholt; bitte warten") from None
    return _back("/gesetze", "Die Liste wird geholt.")


@_page_of
async def choose_law(request: Request):
    config, laws = _kept(request, Laws)
    form = await request.form()
    wahl = str(form.get("wahl", ""))
    laws.choose(request.path_params["id"], wahl, str(form.get("notiz", "")), actor=config.actor)
    # back to the same part of the list, and to the row clicked or, if it is gone from there, the one beside it
    kept = {name: str(form.get(name, ""))[:200] for name in ("seite", "stand", "q", "gebiet") if form.get(name)}
    place, search = str(form.get("platz", "")), kept.get("q", "").strip()
    gone = wahl != str(form.get("bisher", "")) if place.startswith("a") else wahl == "nein" and not search
    place = str(form.get("daneben", "")) if gone else place
    return _back("/gesetze" + ("?" + urlencode(kept) if kept else ""), {"auswerten": "Ausgewählt. Es steht jetzt oben unter „Das will ich auswerten“.", "merken": "Gemerkt.",
                              "nein": "Ausgeblendet. Über die Suche findest du es wieder."}.get(wahl, "Die Auswahl ist zurückgenommen."),
                 place if _PLACE.fullmatch(place) else "")


def routes() -> list[Route]:
    return [Route("/termine", dates_page), Route("/termine", add_date, methods=["POST"]), Route("/termin/{id}", date_page),
            Route("/termin/{id}", change_date, methods=["POST"]), Route("/gesetze", laws_page), Route("/gesetze/holen", fetch_laws, methods=["POST"]),
            Route("/gesetz/{id}", choose_law, methods=["POST"])]
