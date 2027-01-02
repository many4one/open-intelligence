"""The page „Fall wechseln“: another area of the same store in the running Redaktion.

Every private case has a workspace of its own, and a Redaktion shows one area at a time: the one chosen at the start, or
the one a person opens here. It is the choice the starter offers (``scripts/redaktion-starten.sh``), made without starting
anew. Nothing is carried over: every request builds its stores for the area that is open (``app._stores``), with the rules
and the protection level of that area; the jobs and offers of the area left are gone with it. A form of a page opened before is
refused (``Config.csrf``), and so is what such a page fetches or links to by a number (``Config.area_mark``). While a job runs, no
other area is opened: the job belongs to the one it was started in."""

from __future__ import annotations

from starlette.requests import Request
from starlette.routing import Route

from open_intelligence import cli_common
from open_intelligence.data.scope import ScopeError, WorkspaceRegistry
from open_intelligence.redaktion.app import Config, InputError, _back, _guarded, _page
from open_intelligence.redaktion.asking import Offers
from open_intelligence.redaktion.jobs import Jobs

PUBLIC = "oeffentlich"      # the value of the public area in the form; a label of a workspace comes with „fall:“ before it


def _areas(config: Config) -> tuple[list[dict], int]:
    """(the areas that can be opened, the public one first; how many folders are no readable workspace)."""
    registry, here = WorkspaceRegistry(config.store), None
    valid, invalid = registry.list()
    if config.workspace:
        try:
            here = registry.resolve(config.workspace).workspace_id
        except ScopeError:      # it is gone: then another one can be opened all the same
            pass
    return [{"value": PUBLIC, "name": "Öffentlicher Bereich", "level": None, "open": not config.workspace, "scope": ""}] + [
        {"value": f"fall:{w.workspace_id}", "name": w.label, "level": w.protection or "", "open": w.workspace_id == here, "scope": w.scope}
        for w in valid], len(invalid)


@_guarded
async def areas_page(request: Request):
    areas, unread = _areas(request.app.state.config)
    return _page(request, "areas.html.j2", areas=areas, unread=unread, running=request.app.state.jobs.any_running())


@_guarded
async def open_area(request: Request):
    config: Config = request.app.state.config
    form = await request.form()
    chosen = str(form.get("bereich", ""))
    area = next((one for one in _areas(config)[0] if one["value"] == chosen), None)
    if area is None:
        raise InputError("diesen Arbeitsbereich gibt es hier nicht")
    if request.app.state.jobs.any_running():
        raise InputError("hier läuft noch eine Prüfung oder ein Auftrag; warte, bis sie fertig ist, und wechsle dann")
    reference = None if chosen == PUBLIC else area["name"]
    ctx = cli_common.context(config.store, reference)       # refuses here, before anything is changed
    if reference is not None and ctx.scope != area["scope"]:
        raise ScopeError("another workspace answers to this name")
    # Everything that belongs to the area left goes in one step: nothing waits between these lines.
    config.workspace = reference
    request.app.state.jobs, request.app.state.offers = Jobs(), Offers()
    return _back("/faelle", f"Geöffnet: {area['name']}")


def routes() -> list[Route]:
    return [Route("/bereich", areas_page), Route("/bereich", open_area, methods=["POST"])]
