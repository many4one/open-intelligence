"""Collections (dossier, buch) in the Redaktion (C2.3, ADR-078).

Thin handlers. What a collection may contain, whether it may be approved or exported, and what it is affected
by is decided by ``knowledge.collections.Collections``, which asks ``Articles`` and ``Exporter`` for every part.
The command line (``knowledge collection …``) uses the same class. Exports are written only into a folder
directly below the export folder chosen at start, as for articles.
"""

from __future__ import annotations

from starlette.requests import Request
from starlette.routing import Route

from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.collections import KIND_NAMES, Collections
from open_intelligence.knowledge.store import COLLECTION_KINDS, row_number
from open_intelligence.redaktion.app import Config, InputError, _back, _guarded, _number, _page, _stores
from open_intelligence.redaktion.writing import _FOLDER, STATUS_NAMES


def _collections(request: Request, *, reference: bool = False) -> tuple[Config, Collections]:
    config: Config = request.app.state.config
    _, _, knowledge = _stores(config, reference=reference)
    return config, Collections(Articles(knowledge))


def _parts(text: str) -> list[tuple[str, int | None]]:
    """One part per line: ``artikel`` or ``artikel:fassung``."""
    parts = []
    for line in (text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        slug, _, number = line.partition(":")
        number = number.strip()
        # A number no version can have is a version that does not exist (``row_number``), never 0 or "the
        # latest version"; refused there like any other.
        if number and not (number.isascii() and number.isdigit() and number.lstrip("0")):
            raise InputError(f"„{line}“: je Zeile ein Artikel, als kurzname oder kurzname:fassung")
        parts.append((slug.strip(), row_number(number) if number else None))
    return parts


@_guarded
async def collections_page(request: Request):
    config, collections = _collections(request)
    return _page(request, "collections.html.j2", collections=collections.collections(), kinds=COLLECTION_KINDS,
                 kind_names=KIND_NAMES, status_names=STATUS_NAMES,
                 articles=[a for a in collections.articles.articles() if a["latest"]])


@_guarded
async def create(request: Request):
    config, collections = _collections(request)
    form = await request.form()
    slug = str(form.get("slug", "")).strip()
    collections.create(slug, title=str(form.get("title", "")), kind=str(form.get("kind", "")), actor=config.actor)
    return _back(f"/sammlung/{slug}", "Sammlung angelegt; jetzt die Teile in ihrer Reihenfolge nennen")


@_guarded
async def collection_page(request: Request):
    config, collections = _collections(request, reference=True)
    slug = request.path_params["slug"]
    collection = collections.collection(slug)
    # One version for the whole page: everything about a version is read for the number read first, so a
    # version saved while the page is built cannot mix into it (its form carries this number as ``basis``).
    version = collections.version(slug)
    number = version["number"] if version else None
    problems = collections.problems(slug, number=number) if version else []
    approval = collections.approval(slug, number) if version else None
    newer = {n["position"]: n for n in collections.newer(slug, number)} if version else {}
    return _page(request, "collection.html.j2", collection=collection, version=version, approval=approval,
                 by_part={i: [p for p in problems if p["position"] == i]
                          for i in range(1, len(version["parts"]) + 1)} if version else {},
                 newer=newer, protection_of=collections.protection(slug, number) if version else None,
                 exports=collections.exports(slug), kind_names=KIND_NAMES, status_names=STATUS_NAMES,
                 export_dir=str(config.export_dir),
                 articles=[a for a in collections.articles.articles() if a["latest"]])


@_guarded
async def save(request: Request):
    config, collections = _collections(request)
    slug = request.path_params["slug"]
    form = await request.form()
    version = collections.save(slug, _parts(str(form.get("teile", ""))), actor=config.actor,
                               title=str(form.get("title", "")).strip() or None,
                               basis=_number(form, "basis_version", required=False) or 0)
    return _back(f"/sammlung/{slug}", f"Fassung {version['number']} gespeichert; sie ist noch nicht freigegeben")


@_guarded
async def approve(request: Request):
    config, collections = _collections(request)
    slug = request.path_params["slug"]
    form = await request.form()
    collections.approve(slug, purpose=str(form.get("purpose", "")), actor=config.actor,
                        note=str(form.get("note", "")), basis=_number(form, "basis_version"))
    return _back(f"/sammlung/{slug}", "Sammlung für diesen Zweck freigegeben")


@_guarded
async def withdraw(request: Request):
    config, collections = _collections(request)
    slug = request.path_params["slug"]
    form = await request.form()
    collections.withdraw(slug, note=str(form.get("note", "")), actor=config.actor,
                         basis=_number(form, "basis_version"))
    return _back(f"/sammlung/{slug}", "Fassung zurückgezogen")


@_guarded
async def release(request: Request):
    config, collections = _collections(request, reference=True)
    slug = request.path_params["slug"]
    form = await request.form()
    folder = str(form.get("folder", "")).strip()
    if not _FOLDER.fullmatch(folder):
        raise InputError("Ordnername: Buchstaben, Ziffern, Punkt, Bindestrich, Unterstrich")
    root = config.export_dir.resolve()
    target = (root / folder).resolve()  # a symbolic link is followed here, so it cannot lead outside
    if target.parent != root:
        raise InputError("der Ordner muss unmittelbar im Exportordner liegen (kein symbolischer Link nach außen)")
    result = collections.export(slug, target, purpose=str(form.get("purpose", "")), actor=config.actor,
                                number=_number(form, "basis_version"))
    return _back(f"/sammlung/{slug}", f"Geprüft und freigegebener Export {result['export']} geschrieben: "
                                      f"{result['parts']} Teile, {result['files']} Dateien")


def routes() -> list[Route]:
    return [Route("/sammlungen", collections_page), Route("/sammlungen", create, methods=["POST"]),
            Route("/sammlung/{slug}", collection_page),
            Route("/sammlung/{slug}/speichern", save, methods=["POST"]),
            Route("/sammlung/{slug}/freigeben", approve, methods=["POST"]),
            Route("/sammlung/{slug}/zurueckziehen", withdraw, methods=["POST"]),
            Route("/sammlung/{slug}/export", release, methods=["POST"])]
