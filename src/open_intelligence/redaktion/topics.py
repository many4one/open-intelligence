"""Topics, assignments and contradictions in the Redaktion (C1.3, docs/c1-plan.md §7).

Thin handlers: every rule is the knowledge store's (``add_topic``, ``assign``, ``contradict``, ``unlink``) or the
case store's (``add``, ``remove`` with a reason), so the command line decides the same. Nothing is copied: a
document, a claim or a case is assigned by a relationship, to as many topics and cases as wanted.

What a page shows of an original passes the library's gate (``knowledge.library``): a blocked or no longer
permitted original is not listed on a topic's page and not counted. A claim whose text is hidden is listed
without text, and the note of a relationship is hidden with either of its ends (the knowledge store).
"""

from __future__ import annotations

from starlette.requests import Request
from starlette.routing import Route

from open_intelligence.cases.store import ROLES, CaseError, FoundBy
from open_intelligence.data import protection
from open_intelligence.data.original_store import StoreError
from open_intelligence.knowledge import library
from open_intelligence.redaktion.app import Config, InputError, _back, _guarded, _number, _page, _stores
from open_intelligence.redaktion.sources import _described, _document

ROLE_NAMES = {"hint": "Hinweis", "source": "Stellungnahme", "target": "Fassung"}
KIND_OF_FORM = {"aussage": "claim", "fall": "case"}


def _documents(ctx, config: Config, knowledge, shas: list[str]) -> list[dict]:
    """The originals among ``shas`` that pass the library's gate now, as the library describes them. Which of them
    has an internal copy („Weitergabe“) is asked once per partition for all of them (``protection.internal_uploads``),
    as the library list knows it from its rows, not once per document; if that cannot be read, each row asks on its
    own and says „unbekannt“ where it cannot."""
    blocked, found = knowledge.ctx.blocked_among(shas), []   # the blocks of these originals, by key
    try:
        internal = protection.internal_uploads(ctx, authority=knowledge.authority) if shas else set()
    except (StoreError, OSError):
        internal = None
    for sha256 in shas:
        hit = library.of_sha(knowledge, sha256, blocked)
        if hit is not None:
            found.append({"retrieval": hit[1], **_described(ctx, config, *hit, internal=None if internal is None
                                                            else sha256 in internal)})
    return found


def _entry(knowledge, entry_id: int) -> dict:
    view = knowledge.entry_view(entry_id)
    if view["entry"]["hidden"]:
        raise InputError("dieser Eintrag ist gesperrt")
    return view


@_guarded
async def topics_page(request: Request):
    config: Config = request.app.state.config
    ctx, cases, knowledge = _stores(config)
    blocked = knowledge.blocked_originals()
    rows = []
    for entry in knowledge.entries():
        if entry["hidden"]:
            continue
        view = knowledge.entry_view(entry["id"])
        rows.append({"entry": entry, "claims": len(view["claims"]), "cases": len(view["cases"]),
                     "documents": sum(1 for sha in view["originals"] if library.of_sha(knowledge, sha, blocked)),
                     "contradictions": len(view["contradictions"]),
                     "disputed": sum(1 for c in view["claims"] if c["status"]["support"] == "disputed")})
    return _page(request, "topics.html.j2", label=ctx.label,
                 topics=[r for r in rows if r["entry"]["kind"] == "thema"],
                 others=[r for r in rows if r["entry"]["kind"] != "thema"])


@_guarded
async def create_topic(request: Request):
    config: Config = request.app.state.config
    _, _, knowledge = _stores(config)
    form = await request.form()
    entry = knowledge.add_topic(str(form.get("kurzname", "")), title=str(form.get("titel", "")), actor=config.actor)
    return _back(f"/eintrag/{entry}", "Thema angelegt")


@_guarded
async def entry_page(request: Request):
    config: Config = request.app.state.config
    ctx, cases, knowledge = _stores(config)
    view = _entry(knowledge, int(request.path_params["id"]))
    links = {(a["kind"], a["ident"]): a for a in view["assignments"]}
    documents = _documents(ctx, config, knowledge, view["originals"])
    for document in documents:
        document["assignment"] = links.get(("original", document["retrieval"].sha256))
    claims = [{**claim, "assignment": links.get(("claim", str(claim["id"]))),
               "contradicts": [c["other"] for c in knowledge.contradictions(claim["id"])]} for claim in view["claims"]]
    known = {c["name"]: c for c in cases.list()} if cases.path.exists() else {}
    return _page(request, "entry.html.j2", entry=view["entry"], documents=documents, claims=claims,
                 cases=[{"name": name, "title": known.get(name, {}).get("title", name),
                         "assignment": links.get(("case", name))} for name in view["cases"]],
                 contradictions=view["contradiction_links"], removed=view["removed"],
                 all_cases=sorted(known.values(), key=lambda c: c["title"]), is_topic=view["entry"]["kind"] == "thema",
                 kind_names={"original": "Dokument", "claim": "Aussage", "case": "Fall", "entry": "Eintrag",
                             "history_ref": "Verlaufsbefund"})


@_guarded
async def assign_to_entry(request: Request):
    """A claim (by number) or a case (by name) is assigned to this topic."""
    config: Config = request.app.state.config
    _, _, knowledge = _stores(config)
    entry = int(request.path_params["id"])
    form = await request.form()
    kind = KIND_OF_FORM.get(str(form.get("art", "")))
    if kind is None:
        raise InputError("Art der Zuordnung fehlt (Aussage oder Fall)")
    ident = str(_number(form, "wert")) if kind == "claim" else str(form.get("wert", "")).strip()
    if not ident:
        raise InputError("Fall fehlt")
    knowledge.assign(entry, kind, ident, actor=config.actor, note=str(form.get("note", "")).strip())
    return _back(f"/eintrag/{entry}", "Zugeordnet")


@_guarded
async def assign_document(request: Request):
    """This document (it must pass the library's gate) is assigned to a topic."""
    config, _, _, knowledge, _, retrieval = _document(request)
    form = await request.form()
    knowledge.assign(_number(form, "thema"), "original", retrieval.sha256, actor=config.actor,
                     note=str(form.get("note", "")).strip())
    return _back(f"/quelle/{retrieval.retrieval_id}", "Dem Thema zugeordnet")


@_guarded
async def assign_claim(request: Request):
    config: Config = request.app.state.config
    _, _, knowledge = _stores(config)
    claim = int(request.path_params["id"])
    form = await request.form()
    knowledge.assign(_number(form, "thema"), "claim", str(claim), actor=config.actor,
                     note=str(form.get("note", "")).strip())
    return _back(f"/aussage/{claim}", "Dem Thema zugeordnet")


@_guarded
async def contradict(request: Request):
    config: Config = request.app.state.config
    _, _, knowledge = _stores(config)
    claim = int(request.path_params["id"])
    form = await request.form()
    knowledge.contradict(claim, _number(form, "andere"), actor=config.actor, note=str(form.get("note", "")).strip())
    return _back(f"/aussage/{claim}", "Widerspruch vermerkt; er ändert keinen Prüfstand")


def _own_path(value: str) -> str:
    """A path of this Redaktion to go back to (never another site); the list of topics otherwise."""
    value = str(value or "")
    ok = value.startswith("/") and not value.startswith("//") and "\\" not in value and "?" not in value
    return value if ok and all(c.isalnum() or c in "/-_." for c in value) else "/themen"


@_guarded
async def remove_link(request: Request):
    """Remove an assignment or a contradiction: a note with the reason, never a deletion."""
    config: Config = request.app.state.config
    _, _, knowledge = _stores(config)
    form = await request.form()
    reason = str(form.get("grund", ""))
    if not reason.strip():
        raise InputError("Grund fehlt: eine Zuordnung wird nur mit Begründung entfernt")
    knowledge.unlink(int(request.path_params["link"]), reason=reason, actor=config.actor)
    return _back(_own_path(form.get("zurueck")), "Entfernt; der Grund ist vermerkt")


@_guarded
async def add_to_case(request: Request):
    """This document becomes a member of a(nother) case: the same stored original, no copy."""
    config, _, cases, knowledge, _, retrieval = _document(request)
    form = await request.form()
    role = str(form.get("rolle", "hint"))
    if role not in ROLES:
        raise InputError("Rolle unbekannt")
    meta = retrieval.metadata or {}
    cases.add(str(form.get("zielfall", "")).strip(), retrieval.sha256, role=role,
              label=meta.get("title") or meta.get("original_filename") or retrieval.record_id,
              authority=knowledge.authority, actor=config.actor, found_by=FoundBy.of("manual"),
              note="in der Redaktion zugeordnet")
    return _back(f"/quelle/{retrieval.retrieval_id}", "Dem Fall zugeordnet")


@_guarded
async def remove_from_case(request: Request):
    config, _, cases, knowledge, _, retrieval = _document(request)
    form = await request.form()
    name, member_id = str(form.get("mitgliedsfall", "")).strip(), _number(form, "mitglied")
    if not any(m.id == member_id and m.sha256 == retrieval.sha256 for m in cases.members(name)):
        raise CaseError(f"case {name} has no member {member_id} for this document")
    reason = str(form.get("grund", ""))
    if not reason.strip():
        raise InputError("Grund fehlt: ein Dokument wird nur mit Begründung aus einem Fall entfernt")
    cases.remove(name, member_id, reason=reason, actor=config.actor, authority=knowledge.authority)
    return _back(f"/quelle/{retrieval.retrieval_id}", "Aus dem Fall entfernt; der Grund ist vermerkt")


def routes() -> list[Route]:
    return [Route("/themen", topics_page), Route("/themen", create_topic, methods=["POST"]),
            Route("/eintrag/{id:nr}", entry_page),
            Route("/eintrag/{id:nr}/zuordnen", assign_to_entry, methods=["POST"]),
            Route("/zuordnung/{link:nr}/entfernen", remove_link, methods=["POST"]),
            Route("/quelle/{rid}/thema", assign_document, methods=["POST"]),
            Route("/quelle/{rid}/fall", add_to_case, methods=["POST"]),
            Route("/quelle/{rid}/fall-entfernen", remove_from_case, methods=["POST"]),
            Route("/aussage/{id:nr}/thema", assign_claim, methods=["POST"]),
            Route("/aussage/{id:nr}/widerspruch", contradict, methods=["POST"])]


