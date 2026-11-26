"""The Redaktion, C1.1: import a document (page „Quellen“) and follow its text version and search index.

Every rule lives in the domain modules; this module only reads the form and shows the answer:

- storing the file: the import core ``acquisition.imports.import_original`` (the same as ``originals import``:
  workspace only, size limit, type from the content, a stated public address never permits external AI
  processing by itself, ADR-072), here with ``formats=QUOTABLE`` so that every accepted file has a text a
  quote can be verified in;
- adding it to a case: ``CaseStore.add`` (a confirmed member, found by hand);
- its text version and its search index, as a background job: ``KnowledgeStore.prepare_text`` and
  ``documents.service.process`` (local extraction; Docling and OCR only where they are installed); both are
  repeatable, so what is missing for a stored original (job not started, Redaktion restarted, index lost) is
  caught up on its page with the same job;
- whether external AI may process it now: ``data.protection.authorize`` (workspace level and the stored and
  current rules of the original), not the restrictions stored at import alone.

Uploads are read within ``MAX_UPLOAD_BYTES`` and kept in memory, never in a temporary file outside the
workspace (C1.0c); ``app.Guard`` enforces the limit before a form is read.
"""

from __future__ import annotations

from starlette.requests import Request
from starlette.responses import RedirectResponse
from starlette.routing import Route

from open_intelligence.acquisition.common import LOCAL_FILE
from open_intelligence import cli_common
from open_intelligence.acquisition.imports import QUOTABLE, ImportRefused, import_original
from open_intelligence.cases.store import CaseError, CaseStore, FoundBy
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.protection import Way, authorize
from open_intelligence.documents import service
from open_intelligence.documents.chunking import ChunkConfig
from open_intelligence.documents.extract import ExtractionConfig
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from open_intelligence.redaktion.app import (MAX_UPLOAD_BYTES, Config, InputError, _back, _error, _guarded, _page,
                                             _secure, _stores)
from open_intelligence.redaktion.messages import german

# How the import core's refusals read in the Redaktion (by code; the CLI has its own wording).
REFUSED = {"public_area": "Dateien werden nur in einen Arbeitsbereich aufgenommen, nie in den öffentlichen Bereich.",
           "too_large": "Die Datei ist größer als die Grenze des Speichers.",
           "protection": "Dieser Bereich schließt externe KI aus (Schutzstufe keine_externe_ki); die Erlaubnis "
                         "für externe KI ist hier nicht möglich.",
           "forbidden_by_site": "Die angegebene Website verbietet die Verarbeitung durch KI; die Erlaubnis für "
                                "externe KI ist für diese Datei nicht möglich.",
           "url": "Die öffentliche Adresse muss mit http:// oder https:// beginnen und einen Rechnernamen haben.",
           "url_credentials": "Die öffentliche Adresse darf keinen Benutzernamen und kein Passwort enthalten.",
           "name": "Die Datei braucht einen Namen (höchstens 255 Zeichen).",
           "format": "Diese Art von Datei wird hier nicht aufgenommen. Aufgenommen werden PDF mit Textebene, HTML, "
                     "Markdown und Text; erkannt wird das am Inhalt, nicht am Namen.",
           "description": "Titel und Verfasser höchstens 300 Zeichen; Datum als JJJJ, JJJJ-MM oder JJJJ-MM-TT, "
                          "und es muss ein Kalenderdatum sein (kein Monat 13, kein 30. Februar)."}
INDEX_NAMES = {"indexed": "im Suchindex", "unchanged": "im Suchindex", "capture_added": "im Suchindex",
               "unsupported": "Format nicht unterstützt", "failed": "Indexierung fehlgeschlagen",
               "refused": "nicht indexiert"}


def _imported(ctx, authority) -> list:
    """The files imported into this workspace, newest first (the library of all originals follows in C1.2)."""
    store = ctx.originals()
    if not store.exists():
        return []
    return sorted(store.list(authority=authority, provider=LOCAL_FILE), key=lambda r: r.stored_at, reverse=True)


def _slug(retrieval) -> str:
    return f"quelle:{retrieval.retrieval_id}"


def _index_state(entry: dict | None, running: bool) -> dict:
    """The search index of one original as the index records it. An entry is a success only with an ``ok`` or
    ``partial`` extraction that left sections in the index."""
    if running:
        return {"code": "running", "label": "Verarbeitung läuft"}
    if entry is None:
        return {"code": "pending", "label": "noch nicht verarbeitet"}
    status, count, warnings = entry["status"], entry["chunk_count"], entry.get("warnings") or []
    if status in ("ok", "partial") and count:
        return {"code": "indexed" if status == "ok" else "partial", "warnings": warnings,
                "label": f"{'indexiert' if status == 'ok' else 'teilweise indexiert'}: {count} Abschnitte im "
                         "Suchindex"}
    if status == "unsupported":
        return {"code": "unsupported", "label": "Format nicht unterstützt", "warnings": warnings}
    return {"code": "failed", "label": "Indexierung fehlgeschlagen", "warnings": warnings or ["kein Text gefunden"]}


def _state(request, ctx, knowledge, retrieval) -> dict:
    """Text version and search index of one original, as the stores and the running job report them."""
    versions = knowledge.text_versions_of(retrieval.sha256)
    running = request.app.state.jobs.running(_slug(retrieval)) is not None
    index = _index_state(ctx.document_index().current(retrieval.sha256), running)
    current = [v for v in versions if not v["superseded"]]
    return {"versions": versions, "index": index,
            "missing": not running and (not current or index["code"] in ("pending", "failed", "unsupported"))}


def _external_ai(ctx, config: Config, holder, retrieval) -> dict:
    """Whether external model processing of this original is allowed now: the one central decision, asked
    as for a run the operator opted in to (level of this workspace, stored and current rules)."""
    asking = cli_common.operator_authority(config.actor, {Operation.READ, Operation.EXTERNAL_PROCESS})
    stored = bool(retrieval.restrictions and Operation.EXTERNAL_PROCESS in retrieval.restrictions.allowed_operations)
    try:
        authorize(ctx, asking, Way.EXTERNAL_AI, originals=[(holder, retrieval)])
    except StoreError as error:
        return {"allowed": False, "reason": german(str(error.detail or error)), "stored": stored}
    return {"allowed": True, "reason": "", "stored": stored}


def _start(request, config: Config, retrieval):
    """Start (or find) the job that makes the text version and the search index of a stored original."""
    jobs = request.app.state.jobs
    running = jobs.running(_slug(retrieval))
    if running is not None:
        return running

    def work(progress):
        job_ctx, _, job_knowledge = _stores(config)
        result = {"retrieval_id": retrieval.retrieval_id}
        progress("Textfassung wird erzeugt", 0, 2)
        try:
            result["text"] = job_knowledge.prepare_text(retrieval.sha256, actor=config.actor)
        except (KnowledgeError, StoreError) as error:
            result["text_error"] = german(str(error))
        progress("Suchindex wird aufgebaut", 1, 2)
        outcome = service.process(job_ctx, retrieval.retrieval_id, authority=job_knowledge.authority,
                                  extraction=ExtractionConfig(), chunking=ChunkConfig())
        result["index"], result["index_message"] = outcome.status, outcome.message
        progress("fertig", 2, 2)
        return result
    return jobs.start("import", _slug(retrieval), "", 0, work)


@_guarded
async def sources_page(request: Request):
    config: Config = request.app.state.config
    ctx, cases, knowledge = _stores(config)
    rows = [{"retrieval": r, **_state(request, ctx, knowledge, r)} for r in _imported(ctx, knowledge.authority)] \
        if ctx.is_private else []
    return _page(request, "sources.html.j2", private=ctx.is_private, rows=rows, cases=cases.list(),
                 max_mb=MAX_UPLOAD_BYTES // 1_000_000)


@_guarded
async def upload(request: Request):
    config: Config = request.app.state.config
    ctx, cases, knowledge = _stores(config)
    form = await request.form()
    file = form.get("datei")
    if file is None or not hasattr(file, "read"):
        raise InputError("Datei fehlt")
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise InputError(f"die Datei ist größer als {MAX_UPLOAD_BYTES // 1_000_000} MB")
    case = str(form.get("fall", "")).strip()
    if case:
        cases.get(case)  # an unknown case is refused before anything is stored
    try:
        done = import_original(ctx, knowledge.authority, content=content, name=str(file.filename or ""),
                               public_url=str(form.get("adresse", "")).strip() or None,
                               allow_external=form.get("extern") == "ja", imported_by=f"Redaktion ({config.actor})",
                               title=str(form.get("titel", "")), author=str(form.get("verfasser", "")),
                               date=str(form.get("datum", "")), formats=QUOTABLE)
    except ImportRefused as refused:
        raise InputError(REFUSED.get(refused.code, german(str(refused)))) from None
    retrieval = done.retrieval
    page = f"/quelle/{retrieval.retrieval_id}"
    # From here the file is stored: every failure says so and leads to its page, where the rest is caught up.
    try:
        job = _start(request, config, retrieval)
    except RuntimeError as error:
        return _error(request, f"Die Datei ist gespeichert ({page}), aber Textfassung und Suchindex wurden nicht "
                               f"gestartet: {error}. Auf der Seite des Dokuments lassen sie sich nachholen.", back=page)
    if case:
        try:
            cases.add(case, retrieval.sha256, role="source", label=done.metadata.get("title") or retrieval.record_id,
                      authority=knowledge.authority, actor=config.actor, found_by=FoundBy.of("manual"),
                      note="in der Redaktion hochgeladen")
        except CaseError as error:  # e.g. already a member: the file is stored and processed, the case unchanged
            return _error(request, f"Die Datei ist gespeichert ({page}) und wird aufbereitet, aber nicht dem Fall "
                                   f"zugeordnet: {german(str(error))}", back=page)
    return _secure(RedirectResponse(f"/quellen/auftrag/{job.id}", status_code=303))


@_guarded
async def catch_up(request: Request):
    """Make what is missing for a stored original (text version, search index) with the same job."""
    config: Config = request.app.state.config
    ctx, _, knowledge = _stores(config)
    try:
        _, retrieval = ctx.find_original(request.path_params["rid"], authority=knowledge.authority)
    except StoreError:
        raise InputError("dieses Original ist hier nicht gespeichert oder nicht lesbar") from None
    try:
        job = _start(request, config, retrieval)
    except RuntimeError as error:
        raise InputError(f"die Verarbeitung konnte nicht gestartet werden: {error}") from None
    return _secure(RedirectResponse(f"/quellen/auftrag/{job.id}", status_code=303))


@_guarded
async def import_job(request: Request):
    job = request.app.state.jobs.get(request.path_params["id"])
    if job is None or job.kind != "import":
        return _error(request, "Dieser Auftrag ist nicht bekannt (vielleicht wurde die Redaktion neu gestartet). "
                               "Eine hochgeladene Datei bleibt gespeichert; was ihr noch fehlt, zeigt ihre Seite unter "
                               "„Quellen“, und dort lässt es sich nachholen.", back="/quellen")
    rid = job.slug.split(":", 1)[1]
    if job.running:
        return _page(request, "source_job.html.j2", job=job, rid=rid)
    if job.error is not None:
        return _error(request, f"Die Datei ist gespeichert, aber Textfassung und Suchindex wurden nicht fertig: "
                               f"{german(str(job.error))}", back=f"/quelle/{rid}")
    result = job.result
    text = "Textfassung bereit" if result.get("text") else f"keine Textfassung: {result.get('text_error')}"
    return _back(f"/quelle/{rid}", f"Aufgenommen ({job.seconds} s): {text}; "
                                   f"Suche: {INDEX_NAMES.get(result['index'], result['index'])}")


@_guarded
async def source_page(request: Request):
    config: Config = request.app.state.config
    ctx, cases, knowledge = _stores(config)
    try:
        holder, retrieval = ctx.find_original(request.path_params["rid"], authority=knowledge.authority)
    except StoreError:
        raise InputError("dieses Original ist hier nicht gespeichert oder nicht lesbar") from None
    member_of = [c["name"] for c in cases.list()
                 if any(m.sha256 == retrieval.sha256 for m in cases.members(c["name"]))]
    return _page(request, "source.html.j2", retrieval=retrieval, meta=retrieval.metadata or {},
                 external=_external_ai(ctx, config, holder, retrieval), cases=member_of,
                 **_state(request, ctx, knowledge, retrieval))


def routes() -> list[Route]:
    return [Route("/quellen", sources_page), Route("/quellen", upload, methods=["POST"]),
            Route("/quellen/auftrag/{id}", import_job), Route("/quelle/{rid}", source_page),
            Route("/quelle/{rid}/verarbeiten", catch_up, methods=["POST"])]
