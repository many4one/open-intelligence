"""The Redaktion, C1.1: import a document (page „Quellen“) and follow its text version and search index.

Every rule lives in the domain modules; this module only reads the form and shows the answer:

- storing the file: the import core ``acquisition.imports.import_original`` (the same as ``originals import``:
  workspace only, size limit, type from the content, a stated public address never permits external AI
  processing by itself, ADR-072), here with ``formats=QUOTABLE`` so that every accepted file has a text a
  quote can be verified in;
- adding it to a case: ``CaseStore.add`` (a confirmed member, found by hand);
- its text version and its search index, as a background job: ``KnowledgeStore.prepare_text`` and
  ``documents.service.process`` (local extraction; Docling and OCR only where they are installed).

Uploads are read within ``MAX_UPLOAD_BYTES`` and kept in memory, never in a temporary file outside the
workspace (C1.0c); ``app.Guard`` enforces the limit before a form is read.
"""

from __future__ import annotations

from starlette.requests import Request
from starlette.responses import RedirectResponse
from starlette.routing import Route

from open_intelligence.acquisition.common import LOCAL_FILE
from open_intelligence.acquisition.imports import QUOTABLE, ImportRefused, import_original
from open_intelligence.cases.store import CaseError, CaseStore, FoundBy
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import StoreError
from open_intelligence.documents import service
from open_intelligence.documents.chunking import ChunkConfig
from open_intelligence.documents.extract import ExtractionConfig
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from open_intelligence.redaktion.app import (MAX_UPLOAD_BYTES, Config, InputError, _back, _guarded, _page, _secure,
                                             _stores)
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
           "description": "Titel und Verfasser höchstens 300 Zeichen; Datum als JJJJ, JJJJ-MM oder JJJJ-MM-TT."}
INDEX_NAMES = {"indexed": "im Suchindex", "unchanged": "im Suchindex", "capture_added": "im Suchindex",
               "unsupported": "nicht indexiert (Format ohne lokale Extraktion)", "failed": "Indexierung fehlgeschlagen",
               "refused": "nicht indexiert"}


def _imported(ctx, authority) -> list:
    """The files imported into this workspace, newest first (the library of all originals follows in C1.2)."""
    store = ctx.originals()
    if not store.exists():
        return []
    return sorted(store.list(authority=authority, provider=LOCAL_FILE), key=lambda r: r.stored_at, reverse=True)


def _state(ctx, knowledge, retrieval) -> dict:
    """Text version and search index of one original, as the stores report them."""
    versions = knowledge.text_versions_of(retrieval.sha256)
    index = ctx.document_index().current(retrieval.sha256)
    return {"versions": versions, "index": index}


@_guarded
async def sources_page(request: Request):
    config: Config = request.app.state.config
    ctx, cases, knowledge = _stores(config)
    rows = [{"retrieval": r, **_state(ctx, knowledge, r)} for r in _imported(ctx, knowledge.authority)] \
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
    if case:
        try:
            cases.add(case, retrieval.sha256, role="source", label=done.metadata.get("title") or retrieval.record_id,
                      authority=knowledge.authority, actor=config.actor, found_by=FoundBy.of("manual"),
                      note="in der Redaktion hochgeladen")
        except CaseError as error:  # e.g. already a member: the file is stored, the case unchanged
            raise InputError(f"Die Datei ist gespeichert, aber nicht dem Fall zugeordnet: {german(str(error))}") \
                from None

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
    try:
        job = request.app.state.jobs.start("import", f"quelle:{retrieval.retrieval_id}", "", 0, work)
    except RuntimeError as error:
        raise InputError(str(error)) from None
    return _secure(RedirectResponse(f"/quellen/auftrag/{job.id}", status_code=303))


@_guarded
async def import_job(request: Request):
    job = request.app.state.jobs.get(request.path_params["id"])
    if job is None or job.kind != "import":
        raise InputError("dieser Auftrag ist nicht bekannt (vielleicht wurde die Redaktion neu gestartet)")
    rid = job.slug.split(":", 1)[1]
    if job.running:
        return _page(request, "source_job.html.j2", job=job, rid=rid)
    if job.error is not None:
        raise InputError(f"Die Datei ist gespeichert, aber Textfassung und Suchindex wurden nicht fertig: "
                         f"{german(str(job.error))}")
    result = job.result
    text = "Textfassung bereit" if result.get("text") else f"keine Textfassung: {result.get('text_error')}"
    return _back(f"/quelle/{rid}", f"Aufgenommen ({job.seconds} s): {text}; "
                                   f"Suche: {INDEX_NAMES.get(result['index'], result['index'])}")


@_guarded
async def source_page(request: Request):
    config: Config = request.app.state.config
    ctx, cases, knowledge = _stores(config)
    try:
        _, retrieval = ctx.find_original(request.path_params["rid"], authority=knowledge.authority)
    except StoreError:
        raise InputError("dieses Original ist hier nicht gespeichert oder nicht lesbar") from None
    restrictions = retrieval.restrictions
    member_of = [c["name"] for c in cases.list()
                 if any(m.sha256 == retrieval.sha256 for m in cases.members(c["name"]))]
    return _page(request, "source.html.j2", retrieval=retrieval, meta=retrieval.metadata or {},
                 external=bool(restrictions and Operation.EXTERNAL_PROCESS in restrictions.allowed_operations),
                 cases=member_of, index_names=INDEX_NAMES, **_state(ctx, knowledge, retrieval))


def routes() -> list[Route]:
    return [Route("/quellen", sources_page), Route("/quellen", upload, methods=["POST"]),
            Route("/quellen/auftrag/{id}", import_job), Route("/quelle/{rid}", source_page)]
