"""Sharing claims with another workspace, and the claims shared with this one, in the Redaktion (C2.1, ADR-076).

Thin handlers. Whether a claim may be shared, with whom, in which evidence state and under which protection
level is decided by ``KnowledgeStore.share`` and ``revoke_share``; what this workspace may see of what others
shared with it by ``knowledge.shared``. The command line (``knowledge share …``, ``knowledge shared``) uses the
same functions.

The target of a share is typed by its label: the Redaktion offers no list of the other workspaces of the store
(C1.4: such a list belongs to management only).
"""

from __future__ import annotations

from starlette.requests import Request
from starlette.routing import Route

from open_intelligence.knowledge import shared
from open_intelligence.knowledge.articles import Articles
from open_intelligence.redaktion.app import Config, InputError, _back, _guarded, _number, _page, _stores


@_guarded
async def share_claim(request: Request):
    config: Config = request.app.state.config
    _, _, knowledge = _stores(config, reference=True)
    claim = int(request.path_params["id"])
    form = await request.form()
    target = str(form.get("zielbereich", "")).strip()
    if not target:
        raise InputError("Zielbereich fehlt: den Namen des Arbeitsbereichs angeben")
    knowledge.share([claim], target, purpose=str(form.get("zweck", "")), actor=config.actor,
                    carry=form.get("schutz_mitgeben") == "ja")
    return _back(f"/aussage/{claim}", "Geteilt; der andere Bereich liest die Aussage hier, nichts wurde kopiert")


@_guarded
async def revoke_share(request: Request):
    config: Config = request.app.state.config
    _, _, knowledge = _stores(config)
    form = await request.form()
    record = knowledge.revoke_share(_number(request.path_params, "share"), reason=str(form.get("grund", "")),
                                    actor=config.actor)
    return _back(f"/aussage/{record['claim']}", "Teilung widerrufen; sie gilt ab sofort nicht mehr")


@_guarded
async def shared_page(request: Request):
    config: Config = request.app.state.config
    ctx, _, knowledge = _stores(config, reference=True)
    # Read in this order: what depends on shares here (this workspace's own data) first, the live view last,
    # so the page shows every share as it stands at the last reading (ADR-076, ADR-077).
    uses = Articles(knowledge).dependents()
    items = shared.received(ctx, knowledge.authority)
    for item in items:
        item["uses"] = uses.get(item["share"], {}).get("passages", [])
        item["based"] = uses.get(item["share"], {}).get("claims", [])
    return _page(request, "shared.html.j2", label=ctx.label, private=ctx.is_private, items=items)


@_guarded
async def add_basis(request: Request):
    config: Config = request.app.state.config
    _, _, knowledge = _stores(config)
    claim = int(request.path_params["id"])
    form = await request.form()
    knowledge.add_basis(claim, str(form.get("teilung", "")).strip(), actor=config.actor)
    return _back(f"/aussage/{claim}", "Grundlage genannt; die Aussage hängt jetzt von dieser Teilung ab. Belegt "
                                      "ist sie dadurch nicht")


@_guarded
async def end_basis(request: Request):
    config: Config = request.app.state.config
    _, _, knowledge = _stores(config)
    form = await request.form()
    record = knowledge.end_basis(_number(request.path_params, "basis"), reason=str(form.get("grund", "")),
                                 actor=config.actor)
    return _back(f"/aussage/{record['claim']}", "Grundlage beendet. Die Aussage ist damit nicht wieder verwendbar; "
                                                "das entscheiden Sie ausdrücklich")


@_guarded
async def release_from_bases(request: Request):
    config: Config = request.app.state.config
    _, _, knowledge = _stores(config)
    claim = int(request.path_params["id"])
    form = await request.form()
    knowledge.release_from_bases(claim, reason=str(form.get("grund", "")), actor=config.actor)
    return _back(f"/aussage/{claim}", "Entscheidung vermerkt: Die Aussage gilt ohne ihre frühere Grundlage. "
                                      "Passagen, die sie zitieren, sind neu zu prüfen")


def routes() -> list[Route]:
    return [Route("/geteilt", shared_page),
            Route("/aussage/{id:int}/grundlage", add_basis, methods=["POST"]),
            Route("/grundlage/{basis:int}/beenden", end_basis, methods=["POST"]),
            Route("/aussage/{id:int}/grundlage/loesen", release_from_bases, methods=["POST"]),
            Route("/aussage/{id:int}/teilen", share_claim, methods=["POST"]),
            Route("/teilung/{share:int}/widerrufen", revoke_share, methods=["POST"])]
