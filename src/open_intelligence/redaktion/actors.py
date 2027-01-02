"""The page „Organisationen“: who of the register of lobbyists appears in which cases, over the workspaces (ADR-085). Reads only."""

from __future__ import annotations

from starlette.requests import Request
from starlette.routing import Route

from open_intelligence.cases.actors import overview
from open_intelligence.redaktion.app import PAGE_SIZE, Config, _guarded, _page, _stores, page_number

MATCH_WORDS = {"printed-matter": "nennt die Drucksache", "title": "nennt das Gesetz", "topic": "nur über ein Thema gefunden"}
MAX_SEARCH = 100


def _euro(actor: dict) -> str:
    spent = actor["entry"]["spent"]
    if spent is None:
        return ""
    low, high = (f"{n:,}".replace(",", ".") for n in spent)
    return f"{low} bis {high} Euro" if low != high else f"{low} Euro"


def _day(day: str) -> str:
    return ".".join(reversed(day.split("-")))


@_guarded
async def actors_page(request: Request):
    config: Config = request.app.state.config
    _, _, knowledge = _stores(config)
    found = overview(config.store, knowledge.authority)
    query, every = request.query_params.get("q", "").strip()[:MAX_SEARCH], request.query_params.get("alle") == "ja"
    several = [one for one in found["actors"] if len(one["cases"]) > 1]
    listed = found["actors"] if every or query else several        # a search looks at all of them
    if query:
        listed = [one for one in listed if query.casefold() in one["entry"]["name"].casefold() or query.casefold() == one["number"].casefold()]
    pages = max(1, -(-len(listed) // PAGE_SIZE))
    page = min(max(1, page_number(request.query_params.get("seite"))), pages)
    rows = [{**one, "euro": _euro(one), "day": _day(one["entry"]["day"])} for one in listed[(page - 1) * PAGE_SIZE:page * PAGE_SIZE]]
    return _page(request, "actors.html.j2", actors=rows, total=len(listed), every=every, query=query, page=page, pages=pages,
                 all_count=len(found["actors"]), several=len(several), found=found, here=config.workspace or "", words=MATCH_WORDS,
                 max_search=MAX_SEARCH)


def routes() -> list[Route]:
    return [Route("/organisationen", actors_page)]
