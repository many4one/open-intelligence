"""Collections (dossier, buch) in the Redaktion (C2.3, ADR-078).

Thin handlers. What a collection may contain, whether it may be approved or exported, and what it is affected
by is decided by ``knowledge.collections.Collections``, which asks ``Articles`` and ``Exporter`` for every part.
The command line (``knowledge collection …``) uses the same class. Exports are written only into a folder
directly below the export folder chosen at start, as for articles.

Approving and exporting check every part again and can take long. Each is taken on as a background job with the
key ``sammlung:<slug>`` (B-18, #198 4.13), so the Redaktion answers other requests meanwhile; the job does what
the request did, with stores of its own, and its page words a refusal as the request worded it.
"""

from __future__ import annotations

import asyncio
import time

from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.collections import KIND_NAMES, Collections
from open_intelligence.knowledge.store import COLLECTION_KINDS, row_number
from open_intelligence.redaktion.app import Config, InputError, _back, _guarded, _number, _page, _stores, shown_by
from open_intelligence.redaktion.writing import _FOLDER, STATUS_NAMES


JOB_WAIT_SECONDS = 3.0   # how long a form waits for its job before it shows the job's page instead


def _collections(request: Request, *, reference: bool = False) -> tuple[Config, Collections]:
    config: Config = request.app.state.config
    collections = _collections_of(config, reference=reference)
    collections.articles.remembered = shown_by(request)
    return config, collections


def _collections_of(config: Config, *, reference: bool = False) -> Collections:
    """Stores of its own for one request or one job."""
    _, _, knowledge = _stores(config, reference=reference)
    return Collections(Articles(knowledge))


async def _taken_on(request: Request, kind: str, slug: str, purpose: str, number: int, work) -> Response:
    """Start ``work`` as the job of this collection and answer with the job's page. A job that is done within
    ``JOB_WAIT_SECONDS`` is waited for without holding up other requests: a refusal known by then is the
    answer to the form, as before, and the page of a finished job leads on to its result. At most one job per
    collection runs at a time."""
    jobs, key = request.app.state.jobs, f"sammlung:{slug}"
    if jobs.running(key) is not None:
        raise InputError("für diese Sammlung läuft schon eine Freigabe oder ein Export; bitte warten")
    try:
        job = jobs.start(kind, key, purpose, number, lambda progress: work())
    except RuntimeError as error:
        raise InputError(str(error)) from None
    deadline = time.monotonic() + JOB_WAIT_SECONDS
    while job.running and time.monotonic() < deadline:
        await asyncio.sleep(0.02)
    if not job.running and job.error is not None:
        raise job.error   # a refusal that is known by now is the answer to the form, as before
    # ``_back``: the one place of the Redaktion that answers a form with a redirect (no response is built here)
    # and without a message: the page of the job says how it stands
    return _back(f"/sammlung/{slug}/auftrag/{job.id}", "")


@_guarded
async def job_page(request: Request):
    slug = request.path_params["slug"]
    job = request.app.state.jobs.get(request.path_params["id"])
    if job is None or job.slug != f"sammlung:{slug}":
        raise InputError("dieser Auftrag ist nicht bekannt (vielleicht wurde die Redaktion neu gestartet)")
    if job.running:
        return _page(request, "collection_job.html.j2", job=job, slug=slug)
    if job.error is not None:
        raise job.error   # worded here as the request worded it before (``_guarded``)
    return _back(f"/sammlung/{slug}", job.result)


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
    config, collections = _collections(request, reference=True)     # whether a release still holds asks for it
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
    if version is None:     # its own title as the list shows it: ``[gesperrt]`` while it repeats hidden wording
        collection["title"] = collections.articles.shown_title(collection["title"])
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
    config: Config = request.app.state.config
    slug = request.path_params["slug"]
    form = await request.form()
    purpose, note, basis = str(form.get("purpose", "")), str(form.get("note", "")), _number(form, "basis_version")

    def work() -> str:
        _collections_of(config).approve(slug, purpose=purpose, actor=config.actor, note=note, basis=basis)
        return "Sammlung für diesen Zweck freigegeben"
    return await _taken_on(request, "sammlung-freigabe", slug, purpose, basis, work)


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
    config: Config = request.app.state.config
    slug = request.path_params["slug"]
    form = await request.form()
    folder = str(form.get("folder", "")).strip()
    if not _FOLDER.fullmatch(folder):
        raise InputError("Ordnername: Buchstaben, Ziffern, Punkt, Bindestrich, Unterstrich")
    root = config.export_dir.resolve()
    target = (root / folder).resolve()  # a symbolic link is followed here, so it cannot lead outside
    if target.parent != root:
        raise InputError("der Ordner muss unmittelbar im Exportordner liegen (kein symbolischer Link nach außen)")
    purpose, number = str(form.get("purpose", "")), _number(form, "basis_version")

    def work() -> str:
        result = _collections_of(config, reference=True).export(slug, target, purpose=purpose, actor=config.actor,
                                                               number=number)
        return (f"Geprüft und freigegebener Export {result['export']} geschrieben: "
                f"{result['parts']} Teile, {result['files']} Dateien")
    return await _taken_on(request, "sammlung-export", slug, purpose, number, work)


def routes() -> list[Route]:
    return [Route("/sammlungen", collections_page), Route("/sammlungen", create, methods=["POST"]),
            Route("/sammlung/{slug}", collection_page),
            Route("/sammlung/{slug}/speichern", save, methods=["POST"]),
            Route("/sammlung/{slug}/freigeben", approve, methods=["POST"]),
            Route("/sammlung/{slug}/zurueckziehen", withdraw, methods=["POST"]),
            Route("/sammlung/{slug}/export", release, methods=["POST"]),
            Route("/sammlung/{slug}/auftrag/{id}", job_page)]
