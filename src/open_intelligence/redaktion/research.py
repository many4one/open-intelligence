"""The research view in the Redaktion (C1.4, docs/c1-plan.md §6): search in the originals and the usable claims
of this workspace, of the public area and of the workspaces a valid research release names; and the releases
themselves (create, see, revoke).

Thin handlers: which scopes are searched, what each of them shows and that nothing is stored in another scope
is decided by ``knowledge.research``; what a release must name and when it holds by ``data.releases``. The
command line (``knowledge research …``) uses the same two modules.

A hit of another workspace is shown with its scope and case, but has no address here: this Redaktion opens
pages of its own workspace and the public area only.
"""

from __future__ import annotations

from datetime import datetime, timezone
import os

from starlette.requests import Request
from starlette.routing import Route

from open_intelligence.data.releases import ResearchReleases
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.documents.embeddings import ENV_MODEL, Encoder
from open_intelligence.documents.index import QueryError
from open_intelligence.knowledge import research
from open_intelligence.redaktion.app import Config, InputError, _back, _guarded, _page, _stores
from open_intelligence.redaktion.messages import german

MODES = {"worte": "words", "semantisch": "semantic", "hybrid": "hybrid"}
STATE_NAMES = {"valid": "gültig", "expired": "abgelaufen", "revoked": "widerrufen"}
ENCODER = None  # replaced in tests: callable(model_dir) -> encoder


def _encoder(request: Request):
    """The local embedding model for semantic search, if the operator configured one (``OI_EMBEDDING_MODEL``);
    loaded once per Redaktion. None: only the full-text search is offered."""
    directory = os.environ.get(ENV_MODEL, "")
    if not directory and ENCODER is None:
        return None
    state = request.app.state
    if getattr(state, "research_encoder", None) is None:
        state.research_encoder = (ENCODER or Encoder)(directory)
    return state.research_encoder


def _releases(config: Config, own_id: str | None) -> list[dict]:
    """Every release of this store that names this workspace, newest first, with its state now."""
    releases = ResearchReleases(config.store)
    names = {w.workspace_id: w.label for w in releases.registry.list()[0]}
    now = datetime.now(timezone.utc)
    return [{"release": r, "state": r.state(now), "state_name": STATE_NAMES[r.state(now)],
             "mine": r.person == config.actor,
             "workspaces": [names.get(w, "nicht mehr vorhanden") for w in r.workspaces]}
            for r in releases.list()[0] if own_id in r.workspaces]


@_guarded
async def research_page(request: Request):
    config: Config = request.app.state.config
    ctx, _, knowledge = _stores(config, reference=True)
    params = request.query_params
    query, what = params.get("q", "").strip(), params.get("was", "dokumente")
    topic, mode = params.get("thema", "").strip(), params.get("art", "worte")
    if what not in ("dokumente", "aussagen") or mode not in MODES:
        raise InputError("unbekannte Suchart")
    encoder = _encoder(request)
    if mode != "worte" and encoder is None:
        raise InputError("für die semantische Suche ist kein lokales Modell eingerichtet (OI_EMBEDDING_MODEL)")
    report = None
    try:
        if what == "dokumente" and query:
            report = research.documents(ctx, knowledge.authority, query, person=config.actor, mode=MODES[mode],
                                        encoder=encoder if mode != "worte" else None)
        elif what == "aussagen" and (query or topic):
            report = research.claims(ctx, knowledge.authority, query, person=config.actor, topic=topic)
    except QueryError as error:
        raise InputError(f"Suche: {german(str(error))}") from None
    own_id = ctx.scope.split(":", 1)[1] if ctx.is_private else None
    workspaces = [w for w in WorkspaceRegistry(config.store).list()[0]
                  if w.workspace_id != own_id and w.protection is not None] if own_id else []
    return _page(request, "research.html.j2", label=ctx.label, private=ctx.is_private, query=query, what=what,
                 topic=topic, mode=mode, semantic=encoder is not None, report=report,
                 topics=research.topics(ctx, knowledge.authority, person=config.actor),
                 parts=[p for p in research.parts(ctx, person=config.actor) if p.kind == research.RELEASED],
                 releases=_releases(config, own_id), workspaces=workspaces)


@_guarded
async def create_release(request: Request):
    """The operator's decision: this person's research view, opened here, may also search the chosen workspaces."""
    config: Config = request.app.state.config
    ctx, _, knowledge = _stores(config)
    if not ctx.is_private:
        raise InputError("eine Recherchefreigabe verbindet Arbeitsbereiche; der öffentliche Bereich braucht keine")
    form = await request.form()
    chosen = [str(value) for value in form.getlist("bereich")]
    if not chosen:
        raise InputError("mindestens einen weiteren Arbeitsbereich wählen")
    release = ResearchReleases(config.store).create(
        [ctx.scope.split(":", 1)[1], *chosen], purpose=str(form.get("zweck", "")),
        valid_until=str(form.get("gueltig_bis", "")), actor=config.actor)
    research.build_indexes(ctx, release, knowledge.authority)
    return _back("/recherche", "Recherchefreigabe angelegt; sie erlaubt nur diese Rechercheansicht")


@_guarded
async def revoke_release(request: Request):
    config: Config = request.app.state.config
    ctx, _, _ = _stores(config)
    form = await request.form()
    releases = ResearchReleases(config.store)
    release = releases.find(str(request.path_params["release"]))
    if not ctx.is_private or ctx.scope.split(":", 1)[1] not in release.workspaces:
        raise InputError("diese Recherchefreigabe nennt diesen Arbeitsbereich nicht")
    releases.revoke(release.release_id, actor=config.actor, reason=str(form.get("grund", "")))
    return _back("/recherche", "Recherchefreigabe widerrufen; sie gilt ab sofort nicht mehr")


def routes() -> list[Route]:
    return [Route("/recherche", research_page),
            Route("/recherche/freigabe", create_release, methods=["POST"]),
            Route("/recherche/freigabe/{release}/widerrufen", revoke_release, methods=["POST"])]
