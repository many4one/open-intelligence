"""The research view in the Redaktion (C1.4, docs/c1-plan.md §6), and, apart from it, the management of research
releases.

Two things with a line between them:

- **The research view** (``/recherche``): search in the originals and the usable claims of this workspace, of
  the public area and of the workspaces a valid release for this person names. It names no other workspace:
  no list of workspaces, no release that is revoked, expired or someone else's. Which scopes are searched and
  what each shows is decided by ``knowledge.research``.
- **The management of releases** (``/recherche/freigaben``): see every release of this workspace, create one
  (choosing among the other workspaces of the store), revoke one. It exists only in a Redaktion the operator
  started with ``--manage-releases``; otherwise the address answers 403 and the command line is the place
  (``knowledge research release | releases | revoke``). What may be seen and done there is
  ``knowledge.release_admin`` and ``data.releases``.

The person is the name the Redaktion was started with; it is not authentication (see ``release_admin``).

A hit of another workspace is shown with its scope and case, but has no address here: this Redaktion opens
pages of its own workspace and the public area only.
"""

from __future__ import annotations

import os

from starlette.requests import Request
from starlette.routing import Route

from open_intelligence.data.releases import ResearchReleases
from open_intelligence.documents.embeddings import ENV_MODEL, Encoder
from open_intelligence.documents.index import QueryError
from open_intelligence.knowledge import release_admin, research
from open_intelligence.redaktion.app import Config, InputError, _back, _error, _guarded, _page, _stores
from open_intelligence.redaktion.messages import german

MODES = {"worte": "words", "semantisch": "semantic", "hybrid": "hybrid"}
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
    # One answer on one last reading of the releases (``research.view``): the search, the topic list and the
    # released workspaces together. Nothing about another workspace is read here after it.
    try:
        view = research.view(ctx, knowledge.authority, person=config.actor,
                             what={"dokumente": "documents", "aussagen": "claims"}[what], query=query,
                             topic=topic, mode=MODES[mode], encoder=encoder if mode != "worte" else None,
                             gain_text=knowledge.gain_text)
    except QueryError as error:
        raise InputError(f"Suche: {german(str(error))}") from None
    return _page(request, "research.html.j2", label=ctx.label, private=ctx.is_private, query=query, what=what,
                 topic=topic, mode=mode, semantic=encoder is not None, report=view["report"],
                 topics=view["topics"], parts=view["released"], manage=config.manage_releases)


def _managing(request: Request):
    """None in a Redaktion that manages releases; otherwise the refusal (403)."""
    if request.app.state.config.manage_releases:
        return None
    return _error(request, "Recherchefreigaben werden in dieser Redaktion nicht verwaltet. Die Bedienerin startet "
                           "sie dafür mit --manage-releases oder nutzt die Kommandozeile (knowledge research "
                           "release, releases, revoke).", 403)


@_guarded
async def releases_page(request: Request):
    config: Config = request.app.state.config
    refused = _managing(request)
    if refused is not None:
        return refused
    ctx, _, _ = _stores(config)
    return _page(request, "releases.html.j2", label=ctx.label, private=ctx.is_private,
                 releases=release_admin.overview(ctx, person=config.actor), workspaces=release_admin.targets(ctx))


@_guarded
async def create_release(request: Request):
    """The operator's decision: this person's research view, opened here, may also search the chosen workspaces."""
    config: Config = request.app.state.config
    refused = _managing(request)
    if refused is not None:
        return refused
    ctx, _, knowledge = _stores(config)
    if not ctx.is_private:
        raise InputError("eine Recherchefreigabe verbindet Arbeitsbereiche; der öffentliche Bereich braucht keine")
    form = await request.form()
    chosen = [str(value) for value in form.getlist("bereich")]
    if not chosen:
        raise InputError("mindestens einen weiteren Arbeitsbereich wählen")
    release_admin.create(ctx, knowledge.authority, [ctx.scope.split(":", 1)[1], *chosen],
                         purpose=str(form.get("zweck", "")), valid_until=str(form.get("gueltig_bis", "")),
                         actor=config.actor, gain_text=knowledge.gain_text)
    return _back("/recherche/freigaben", "Recherchefreigabe angelegt; sie erlaubt nur die Rechercheansicht")


@_guarded
async def revoke_release(request: Request):
    config: Config = request.app.state.config
    refused = _managing(request)
    if refused is not None:
        return refused
    ctx, _, _ = _stores(config)
    form = await request.form()
    releases = ResearchReleases(config.store)
    release = releases.find(str(request.path_params["release"]))
    if not ctx.is_private or ctx.scope.split(":", 1)[1] not in release.workspaces:
        raise InputError("diese Recherchefreigabe nennt diesen Arbeitsbereich nicht")
    releases.revoke(release.release_id, actor=config.actor, reason=str(form.get("grund", "")))
    return _back("/recherche/freigaben", "Recherchefreigabe widerrufen; sie gilt ab sofort nicht mehr")


def routes() -> list[Route]:
    return [Route("/recherche", research_page), Route("/recherche/freigaben", releases_page),
            Route("/recherche/freigabe", create_release, methods=["POST"]),
            Route("/recherche/freigabe/{release}/widerrufen", revoke_release, methods=["POST"])]
