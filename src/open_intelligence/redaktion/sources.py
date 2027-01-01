"""The Redaktion, C1.1 and C1.2: the page „Quellen“. Import a document and follow its text version and search
index (C1.1); the library of the workspace with filters and full-text search, and the page of one document
with its text, the places it is cited from and „Aussage aus diesem Dokument“, also without a case (C1.2).

Every rule lives in the domain modules; this module only reads the form and shows the answer:

- storing the file: the import core ``acquisition.imports.import_original`` (the same as ``originals import``:
  workspace only, size limit, type from the content, a stated public address never permits external AI
  processing by itself, ADR-072), here with ``formats=QUOTABLE`` so that every accepted file has a text a
  quote can be verified in; the same file stored before is named with the result, only where the library
  would show it (``library.shown_copies``), with what the new copy means for passing on
  (``ImportResult.passing_on_change``);
- documents from internet addresses (ADR-084): ``cases.addresses`` (approval of the shown list, fetching, storing);
- adding it to a case: ``CaseStore.add`` (a confirmed member, found by hand);
- its text version and its search index, as a background job: ``KnowledgeStore.prepare_text`` and
  ``documents.service.process`` (local extraction; Docling and OCR only where they are installed); both are
  repeatable, so what is missing for a stored original (job not started, Redaktion restarted, index lost) is
  caught up on its page with the same job;
- whether external AI may process it now: ``data.protection.examine_model_request`` (workspace level and the stored and
  current rules of the original), not the restrictions stored at import alone;
- which originals the library shows and what its search finds: ``knowledge.library`` (own partition, readable
  now, text not blocked); what does not pass is not listed, counted or offered as a filter value;
- a claim from a document and its evidence: ``KnowledgeStore.add_claim``, ``add_verbatim_claim`` and
  ``add_quote``, with their rules (a claim of a case takes evidence only from that case's documents).

The filters of the library (origin, format, case, state of text and index, words of the title) only narrow
what the gate let through; they decide nothing about access.

Uploads are read within ``MAX_UPLOAD_BYTES`` and kept in memory, never in a temporary file outside the
workspace (C1.0c); ``app.Guard`` enforces the limit before a form is read.
"""

from __future__ import annotations

import re
import sqlite3
from urllib.parse import urlencode

from starlette.requests import Request
from starlette.responses import RedirectResponse
from starlette.routing import Route

from open_intelligence.acquisition.common import LOCAL_FILE
from open_intelligence import cli_common
from open_intelligence.acquisition.imports import QUOTABLE, ImportRefused, import_original, passing_on_change
from open_intelligence.cases import addresses
from open_intelligence.cases.store import CaseError, CaseStore, FoundBy
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import PUBLIC
from open_intelligence.data import addresses as stored_addresses, protection
from open_intelligence.documents import service
from open_intelligence.documents.chunking import ChunkConfig
from open_intelligence.documents.extract import ExtractionConfig
from open_intelligence.documents.index import QueryError
from open_intelligence.knowledge import library, texts
from open_intelligence.knowledge.labels import state_name
from open_intelligence.knowledge.store import PERSON_RENDERINGS, REGISTER_PROVIDERS, KnowledgeError, KnowledgeStore
from open_intelligence.redaktion.app import (CLAIM_KINDS, MAX_UPLOAD_BYTES, RENDERING_NAMES, Config, InputError, _back,
                                             _error, _guarded, _number, _page, _secure, _stores)
from open_intelligence.redaktion.messages import german

# How the import core's refusals read in the Redaktion (by code; the CLI has its own wording).
REFUSED = {"public_area": "Dateien werden nur in einen Arbeitsbereich aufgenommen, nie in den öffentlichen Bereich.",
           "too_large": "Die Datei ist größer als die Grenze des Speichers.",
           "empty": "Die Datei ist leer (0 Byte); nichts wurde gespeichert. Oft ist dann ein Download oder ein Export "
                    "fehlgeschlagen.",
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


PAGE_SIZE = 50
PREVIEW_CHARS = 1500
FORMATS = {"application/pdf": "PDF", "text/html": "HTML", "text/plain": "Text", "text/markdown": "Markdown",
           "application/json": "JSON", "application/xml": "XML", "text/xml": "XML"}
LEVELS = {"standard": "Standard", "keine_externe_ki": "keine externe KI"}
STATES = (("text", "mit Textfassung"), ("ohne-text", "ohne Textfassung"), ("index", "im Suchindex"),
          ("offen", "nicht im Suchindex"))
NOT_SHOWN = "dieses Original ist hier nicht gespeichert oder nicht lesbar"
_NUMBER = re.compile(r"[0-9]{1,9}")


def _plain_number(value) -> int | None:
    """A page or claim number from an address: plain ASCII digits, else nothing (never an error)."""
    return int(value) if isinstance(value, str) and _NUMBER.fullmatch(value) else None


def _memberships(cases) -> dict[str, list[dict]]:
    """Per original (SHA-256) the cases it is a member of, with the member's status."""
    found: dict[str, list[dict]] = {}
    for case in cases.list():
        for member in cases.members(case["name"]):
            entry = {"name": case["name"], "title": case["title"], "status": member.status, "member": member.id,
                     "role": member.shown_role}
            if entry not in found.setdefault(member.sha256, []):
                found[member.sha256].append(entry)
    return found


UNSETTLED = "nicht geklärt (intern, keine öffentliche Adresse)"


def _described(ctx, config: Config, store, retrieval, *, external: bool = True, internal: bool | None = None) -> dict:
    """What the stored data says about one original: title, author, date, origin, format and its rules.
    ``external=False`` (the list, for rows it may not show): without the decision about external models, which
    the list asks only for the rows of the page shown (``_external_ai``).

    „Weitergabe“ follows the rule of the ways out (``protection.internal_upload``) over every stored copy of the
    bytes: while one copy is an internal upload, passing on is not settled. ``internal``: whether one is, as the
    list already knows it from its own rows; None asks the stores (``protection.internal_copy``). It is a statement
    beforehand; the ways out decide again."""
    meta = retrieval.metadata or {}
    dates = meta.get("dates") if isinstance(meta.get("dates"), dict) else {}
    kind = (retrieval.content_type or "").split(";")[0].strip().lower()
    if retrieval.provider == LOCAL_FILE:
        origin = "hochgeladen, öffentliche Adresse angegeben" if meta.get("public_url") else "intern"
    else:
        origin = retrieval.provider
    try:
        if internal is None:
            asking = cli_common.operator_authority(config.actor, {Operation.READ})
            internal = protection.internal_copy(ctx, retrieval.sha256, authority=asking) is not None
        disclosure = ctx.rules.disclosure(retrieval)
        passing_on = UNSETTLED if internal else "nie im Volltext" if disclosure.barred \
            else "Volltext" if disclosure.full else "nur Auszüge"
    except StoreError:
        passing_on = "unbekannt"
    return {"title": meta.get("title") or meta.get("original_filename") or retrieval.record_id,
            "author": meta.get("author") or "", "date": meta.get("date") or next(iter(dates.values()), ""),
            "origin": origin, "provider": retrieval.provider, "format": FORMATS.get(kind, kind or "unbekannt"),
            "format_code": kind, "passing_on": passing_on,
            "external": _external_ai(ctx, config, store, retrieval) if external else None,
            "level": LEVELS.get(ctx.protection, ctx.protection or "nicht festgelegt")}


def _slug(retrieval) -> str:
    return f"quelle:{retrieval.retrieval_id}"


def _index_state(entry: dict | None, running: bool, aborted: dict | None = None) -> dict:
    """The search index of one original as the index records it. An entry is a success only with an ``ok`` or
    ``partial`` extraction that left sections in the index. ``aborted``: the last run, after the last successful
    one, that its protection ended (``DocumentIndex.aborted``, K3a F6); its German sentence is shown, and an earlier
    index, which stayed as it was, is named as such."""
    if running:
        return {"code": "running", "label": "Verarbeitung läuft"}
    note = [texts.index_failure_note(aborted)] if aborted is not None else []
    if entry is None:
        if note:
            return {"code": "failed", "label": "Indexierung abgebrochen", "warnings": note}
        return {"code": "pending", "label": "noch nicht verarbeitet"}
    status, count, warnings = entry["status"], entry["chunk_count"], entry.get("warnings") or []
    if status in ("ok", "partial") and count:
        return {"code": "indexed" if status == "ok" else "partial", "warnings": note or warnings,
                "label": f"{'indexiert' if status == 'ok' else 'teilweise indexiert'}: {count} Abschnitte im "
                         "Suchindex" + ("; der letzte Versuch wurde abgebrochen, der frühere Stand gilt weiter"
                                        if note else "")}
    if note:
        return {"code": "failed", "label": "Indexierung abgebrochen", "warnings": note}
    if status == "unsupported":
        return {"code": "unsupported", "label": "Format nicht unterstützt", "warnings": warnings}
    return {"code": "failed", "label": "Indexierung fehlgeschlagen", "warnings": warnings or ["kein Text gefunden"]}


def _state(request, ctx, knowledge, retrieval, *, failures: bool = False) -> dict:
    """Text version and search index of one original, as the stores and the running job report them.
    ``failures`` (the page of the document): also why the last attempt made no text version, as the knowledge
    store keeps it (``text_failures_of``), so the reason is still there after the Redaktion was started again,
    and for every text version the hint about its pages (``KnowledgeStore.page_statistics``, counted from the
    stored text; not in lists, which read no text)."""
    versions = knowledge.text_versions_of(retrieval.sha256)
    if failures:
        versions = [{**v, "page_note": texts.page_note(knowledge.page_statistics(v["id"]))} for v in versions]
    running = request.app.state.jobs.running(_slug(retrieval)) is not None
    document_index = ctx.document_index()
    index = _index_state(document_index.current(retrieval.sha256), running, document_index.aborted(retrieval.sha256))
    current = [v for v in versions if not v["superseded"]]
    # Why the last job „Text gewinnen“ of this original made no text version, while this process still knows the
    # job (``Jobs.last``): the German message it ended with. Nothing is stored for it; without one the page
    # names no cause.
    last = None if running or versions else request.app.state.jobs.last(_slug(retrieval))
    text_error = (last.result or {}).get("text_error") if last is not None and last.kind == "import" else None
    failed = []
    if failures and not running:
        # The stored reason, worded from its code. What this process remembers of its last job is used only where
        # nothing is stored (a cause that is no failed extraction, or a reason that could not be kept).
        # (worded as the job words it: "Original <first characters of its SHA-256>: <sentence of the code>")
        failed = [{"note": f"Original {retrieval.sha256[:12]}: {texts.failure_note(f)}"}
                  for f in knowledge.text_failures_of(retrieval.sha256)]
        if failed:
            text_error = failed[0]["note"]
    return {"versions": versions, "index": index, "text_error": text_error, "text_failures": failed,
            "missing": not running and (not current or index["code"] in ("pending", "failed", "unsupported"))}


def _external_ai(ctx, config: Config, holder, retrieval) -> dict:
    """Whether external model processing of this original is allowed now: the one central decision, asked
    as for a run with Claude the operator opted in to (level of this workspace, stored and current rules).
    ``only_claude``: the address of a copy is reserved against every other service (ADR-084)."""
    asking = cli_common.operator_authority(config.actor, {Operation.READ, Operation.EXTERNAL_PROCESS})
    stored = bool(retrieval.restrictions and Operation.EXTERNAL_PROCESS in retrieval.restrictions.allowed_operations)
    try:
        # Asked of the one decision (ADR-079), for an endpoint that is not local: the level,
        # the blocks and every stored copy of these bytes. It permits nothing; a request is decided when sent.
        protection.examine_model_request(ctx, asking, protection.originals_subject([retrieval.sha256]),
                                         protection.ModelEndpoint("https://api.anthropic.com/v1"), env={})
        only_claude = any(stored_addresses.reserved(ctx, copy, authority=asking) is not None
                          for store in ctx.readable() if store.exists()
                          for copy in store.list(authority=asking, sha256=retrieval.sha256))
    except StoreError as error:
        return {"allowed": False, "reason": german(str(error.detail or error)), "stored": stored}
    return {"allowed": True, "reason": "", "stored": stored, "only_claude": only_claude}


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
        # The final message reads the index as the page of the document does (``_index_state``): a run that left
        # no section in the index is no success, whatever status the run reported.
        document_index = job_ctx.document_index()
        result["index_state"] = _index_state(document_index.current(retrieval.sha256), False,
                                             document_index.aborted(retrieval.sha256))
        progress("fertig", 2, 2)
        return result
    return jobs.start("import", _slug(retrieval), "", 0, work)


def _matches(row: dict, params) -> bool:
    """Whether a library row passes the filters of the address (they narrow, they grant nothing)."""
    words = " ".join(str(params.get("titel", "")).lower().split())
    if words and words not in f"{row['title']} {row['author']} {row['retrieval'].record_id}".lower():
        return False
    if params.get("herkunft") and params["herkunft"] != row["provider"]:
        return False
    if params.get("format") and params["format"] != row["format_code"]:
        return False
    if params.get("thema") and params["thema"] not in {str(t["id"]) for t in row["topics"]}:
        return False
    case = params.get("fall", "")
    if case == "-" and row["cases"]:
        return False
    if case not in ("", "-") and case not in {c["name"] for c in row["cases"]}:
        return False
    if not params.get("stand", ""):   # no filter by state: the row needs no state (``sources_page``)
        return True
    current = any(not v["superseded"] for v in row["versions"])
    in_index = row["index"]["code"] in ("indexed", "partial")
    return {"text": current, "ohne-text": not current, "index": in_index,
            "offen": not in_index}.get(params["stand"], False)


@_guarded
async def sources_page(request: Request):
    """The library: every original of this scope that passes the gate of ``knowledge.library``, narrowed by the
    filters and, with ``q``, to the originals the full-text search finds (best first, with the passages).

    Text version, search index and the decision about external models are read for the rows of the page shown
    alone (K3a, measured at 100,000 documents); only the filter ``stand`` needs text version and index of every
    row, because it selects by them. What a row shows is the same either way."""
    config: Config = request.app.state.config
    ctx, cases, knowledge = _stores(config, reference=True)  # a search shows excerpts, as ``documents search``
    params = request.query_params
    member_of, topics = _memberships(cases), knowledge.topics_by_original()
    by_state = bool(params.get("stand", ""))
    holders, rows = {}, []
    listed = library.originals(knowledge)
    # Uploads go only into this workspace's own partition, which the list reads whole: its rows name every
    # internal copy (``_described``), without asking the stores again for each row.
    internal = {r.sha256 for _, r in listed if protection.internal_upload(r)}
    for store, r in listed:
        holders[r.retrieval_id] = store
        rows.append({"retrieval": r, "cases": member_of.get(r.sha256, []), "topics": topics.get(r.sha256, []),
                     **_described(ctx, config, store, r, external=False, internal=r.sha256 in internal),
                     **(_state(request, ctx, knowledge, r) if by_state else {})})

    def shown(row: dict) -> dict:
        retrieval = row["retrieval"]
        return {**row, **({} if by_state else _state(request, ctx, knowledge, retrieval)),
                "external": _external_ai(ctx, config, holders[retrieval.retrieval_id], retrieval)}
    options = {"herkunft": sorted({row["provider"] for row in rows}),
               "format": sorted({(row["format_code"], row["format"]) for row in rows}),
               "fall": sorted({(c["name"], c["title"]) for row in rows for c in row["cases"]}),
               "thema": sorted({(str(t["id"]), t["title"]) for row in rows for t in row["topics"]},
                               key=lambda t: t[1])}
    query, result = " ".join(str(params.get("q", "")).split()), library.Found()
    found = [row for row in rows if _matches(row, params)]
    if query:
        try:  # in the documents the filters left, so the search's limit counts passages of these alone
            result = library.search(knowledge, query, only={row["retrieval"].sha256 for row in found})
        except QueryError as error:
            raise InputError(f"Suche: {german(str(error))}") from None
        hits = result.hits
        found = sorted(({**row, "hits": hits[row["retrieval"].sha256][:3]} for row in found
                        if row["retrieval"].sha256 in hits), key=lambda row: row["hits"][0]["rank"])
    pages = max(1, -(-len(found) // PAGE_SIZE))
    page = min(max(_plain_number(params.get("seite")) or 1, 1), pages)
    kept = {k: params[k] for k in ("q", "titel", "herkunft", "format", "fall", "thema", "stand") if params.get(k)}
    return _page(request, "sources.html.j2", private=ctx.is_private, cases=cases.list(), options=options,
                 rows=[shown(row) for row in found[(page - 1) * PAGE_SIZE:page * PAGE_SIZE]],
                 found=len(found), total=len(rows),
                 states=STATES, chosen=kept, query=query, more=result.more, incomplete=result.incomplete,
                 page=page, pages=pages,
                 address="/quellen?" + urlencode(kept) + ("&" if kept else ""),
                 limit=library.SEARCH_LIMIT,
                 fetched=[{**c, "failed": [a for a in addresses.attempts(cases, c["name"]) if not a["ok"]]}
                          for c in cases.list()] if ctx.is_private else [],
                 max_mb=MAX_UPLOAD_BYTES // 1_000_000)


def _same_file(knowledge, done, workspace: str | None) -> str:
    """What the person is told about earlier copies of the uploaded bytes: those the library shows, by upload
    date and page, and whether the new copy changes passing on, judged from the shown copies alone (a hidden
    copy is not hinted at). Empty if there is none to tell of, and also if the earlier copies cannot be looked
    up now: the file is stored already, this only informs, and every output decides anew. Never a title, a file
    name or a path: the message travels in the page address."""
    try:
        shown = library.shown_copies(knowledge, list(done.earlier))
    except (StoreError, OSError, sqlite3.Error):
        return ""
    if not shown:
        return ""
    named = "; ".join(f"{'im öffentlichen Bereich, ' if copy.scope == PUBLIC else ''}aufgenommen am "
                      f"{copy.retrieval.stored_at[:10]} (/quelle/{copy.retrieval.retrieval_id})" for copy in shown[:3])
    more = f" und {len(shown) - 3} weitere" if len(shown) > 3 else ""
    text = f"Hinweis: Dieselbe Datei ist hier schon gespeichert: {named}{more}."
    change = passing_on_change(done.retrieval, shown)
    if change == "now_barred":
        text += (" Achtung: Diese neue Kopie hat keine öffentliche Adresse. Solange sie gespeichert ist, darf kein "
                 "Dokument mit diesen Bytes weitergegeben werden, auch nicht die früher gespeicherte Kopie; "
                 "Exporte, die es zitieren, gelten als betroffen. Wer das nicht will, löscht diese neue Kopie "
                 f"wieder (originals delete {done.retrieval.retrieval_id[:12]} --workspace {workspace} --confirm).")
    elif change == "still_barred":
        text += (" Achtung: Eine früher gespeicherte Kopie ohne öffentliche Adresse bleibt gespeichert; sie verhindert "
                 "die Weitergabe weiter, auch mit der hier angegebenen Adresse.")
    return text


def _fetch_addresses(request, config: Config, ctx, cases, form):
    """First the whole list with where each document will lie, then, with the approval of exactly this list, the
    job that fetches it (``cases.addresses``, which checks the approval itself)."""
    if not ctx.is_private:
        raise InputError(REFUSED["public_area"])
    case = str(form.get("fall", "")).strip()
    if not case:
        raise InputError("Bitte einen Fall wählen: Die geholten Dokumente und die Liste der Fehler gehören zu ihm")
    title = cases.get(case)["title"]
    order = addresses.order(case, str(form.get("adressen", "")).splitlines(), private=form.get("privat") == "ja")
    given = str(form.get("freigabe", ""))
    if given != order.approval(ctx.scope):
        return _page(request, "addresses.html.j2", order=order, title=title, entries=addresses.shown(ctx, order),
                     approval=order.approval(ctx.scope))

    def work(progress):
        job_ctx, _, job_knowledge = _stores(config)
        return {"results": addresses.collect(job_ctx, cli_common.context(config.store, None), job_knowledge, order,
                                             approval=given, actor=config.actor, progress=progress)}
    try:
        job = request.app.state.jobs.start("addresses", f"adressen:{case}", "", 0, work)
    except RuntimeError:
        raise InputError("für diesen Fall werden gerade schon Adressen geholt; bitte warten") from None
    return _back(f"/quellen/auftrag/{job.id}", "Liste freigegeben")


def _addresses_job(request, job):
    case = job.slug.split(":", 1)[1]
    if job.error is not None:
        return _error(request, f"Das Holen brach ab: {german(str(job.error))} Was schon geholt war, ist gespeichert; die "
                               "Liste des Falls unter „Quellen“ zeigt es.", back="/quellen")
    return _page(request, "addresses_job.html.j2", job=job, case=case,
                 results=[] if job.running else job.result["results"])


@_guarded
async def upload(request: Request):
    config: Config = request.app.state.config
    ctx, cases, knowledge = _stores(config)
    form = await request.form()
    if "adressen" in form:      # the other way in on this page: documents from internet addresses (ADR-084)
        return _fetch_addresses(request, config, ctx, cases, form)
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
    same = _same_file(knowledge, done, config.workspace)
    try:
        job = _start(request, config, retrieval)
    except RuntimeError as error:
        return _error(request, f"Die Datei ist gespeichert ({page}), aber Textfassung und Suchindex wurden nicht "
                               f"gestartet: {error}. Auf der Seite des Dokuments lassen sie sich nachholen."
                               + (f" {same}" if same else ""), back=page)
    if same:
        job.notes.append(same)
    if case:
        try:
            cases.add(case, retrieval.sha256, role="source", label=done.metadata.get("title") or retrieval.record_id,
                      authority=knowledge.authority, actor=config.actor, found_by=FoundBy.of("manual"),
                      note="in der Redaktion hochgeladen")
        except CaseError as error:  # e.g. already a member: the file is stored and processed, the case unchanged
            return _error(request, f"Die Datei ist gespeichert ({page}) und wird aufbereitet, aber nicht dem Fall "
                                   f"zugeordnet: {german(str(error))}" + (f" {same}" if same else ""), back=page)
    return _secure(RedirectResponse(f"/quellen/auftrag/{job.id}", status_code=303))


@_guarded
async def catch_up(request: Request):
    """Make what is missing for a stored original (text version, search index) with the same job."""
    config, _, _, _, _, retrieval = _document(request)  # only what the library shows is processed from here
    try:
        job = _start(request, config, retrieval)
    except RuntimeError as error:
        raise InputError(f"die Verarbeitung konnte nicht gestartet werden: {error}") from None
    return _secure(RedirectResponse(f"/quellen/auftrag/{job.id}", status_code=303))


@_guarded
async def import_job(request: Request):
    job = request.app.state.jobs.get(request.path_params["id"])
    if job is not None and job.kind == "addresses":
        return _addresses_job(request, job)
    if job is None or job.kind != "import":
        return _error(request, "Dieser Auftrag ist nicht bekannt (vielleicht wurde die Redaktion neu gestartet). "
                               "Eine hochgeladene Datei bleibt gespeichert; was ihr noch fehlt, zeigt ihre Seite unter "
                               "„Quellen“, und dort lässt es sich nachholen.", back="/quellen")
    rid = job.slug.split(":", 1)[1]
    if job.running:
        return _page(request, "source_job.html.j2", job=job, rid=rid)
    if job.error is not None:
        return _error(request, f"Die Datei ist gespeichert, aber Textfassung und Suchindex wurden nicht fertig: "
                               f"{german(str(job.error))}" + "".join(f" {note}" for note in job.notes),
                      back=f"/quelle/{rid}")
    result = job.result
    text = "Textfassung bereit" if result.get("text") else f"keine Textfassung: {result.get('text_error')}"
    index = (result.get("index_state") or {}).get("label") or INDEX_NAMES.get(result["index"], result["index"])
    return _back(f"/quelle/{rid}", f"Aufgenommen ({job.seconds} s): {text}; Suche: {index}"
                                   + "".join(f" {note}" for note in job.notes))


def _document(request: Request, *, reference: bool = False):
    """(config, context, cases, knowledge, store, retrieval) of the original a document address names, if it
    passes the library's gate; the same answer for every reason it does not."""
    config: Config = request.app.state.config
    ctx, cases, knowledge = _stores(config, reference=reference)
    try:
        store, retrieval = library.original(knowledge, request.path_params["rid"])
    except StoreError as error:
        if error.code != "not_found":
            raise  # e.g. block data that cannot be read: a store error, shown as such, nothing of the original
        raise InputError(NOT_SHOWN) from None
    return config, ctx, cases, knowledge, store, retrieval


def _own_cases(knowledge, member_of: list[dict], sha256: str) -> list[dict]:
    """The cases whose confirmed document this original is: only there may a claim made from it be put."""
    confirmed = []
    for case in member_of:
        try:
            knowledge.check_case_document(case["name"], sha256)
            confirmed.append(case)
        except KnowledgeError:
            pass
    return confirmed


@_guarded
async def source_page(request: Request):
    config, ctx, cases, knowledge, store, retrieval = _document(request, reference=True)
    member_of = _memberships(cases).get(retrieval.sha256, [])
    state = _state(request, ctx, knowledge, retrieval, failures=True)
    preview, current = None, next((v for v in reversed(state["versions"]) if not v["superseded"]), None)
    if current is not None:
        try:
            text = knowledge.read_text(current["id"])
            preview = {"text": text[:PREVIEW_CHARS], "more": len(text) > PREVIEW_CHARS, "version": current}
        except KnowledgeError:
            preview = None
    query, result = " ".join(str(request.query_params.get("q", "")).split()), library.Found()
    if query:
        try:  # in this document alone
            result = library.search(knowledge, query, only={retrieval.sha256})
        except QueryError as error:
            raise InputError(f"Suche: {german(str(error))}") from None
    claim = _plain_number(request.query_params.get("aussage"))
    replaces = _plain_number(request.query_params.get("ersetzt")) if claim else None
    topics = knowledge.topics_of("original", retrieval.sha256)
    assigned = {t["entry"]["id"] for t in topics}
    return _page(request, "source.html.j2", retrieval=retrieval, cases=member_of, topics=topics,
                 all_topics=[e for e in knowledge.entries() if e["kind"] == "thema" and not e["hidden"]
                             and e["id"] not in assigned],
                 all_cases=[c for c in (cases.list() if cases.path.exists() else [])],
                 meta=retrieval.metadata or {}, preview=preview, quotes=knowledge.quotes_from(retrieval.sha256),
                 query=query, hits=result.hits.get(retrieval.sha256, []), more=result.more,
                 incomplete=result.incomplete, own_cases=_own_cases(knowledge, member_of, retrieval.sha256),
                 kinds=CLAIM_KINDS, renderings=PERSON_RENDERINGS, rendering_names=RENDERING_NAMES,
                 register=retrieval.provider in REGISTER_PROVIDERS, claim=claim or "", replaces=replaces or "",
                 **_described(ctx, config, store, retrieval), **state)


@_guarded
async def claim_from_document(request: Request):
    """„Aussage aus diesem Dokument“ in a person's own words, with the quote that carries it; without a case
    unless the document is a confirmed document of the case chosen (the knowledge store's rule)."""
    config, _, _, knowledge, _, retrieval = _document(request)
    form = await request.form()
    quote = str(form.get("quote", ""))
    if not quote.strip():
        raise InputError("Zitat fehlt: eine Aussage aus einem Dokument nennt die Stelle, auf die sie sich stützt")
    # One transaction in the knowledge store: the claim and its quote, or nothing.
    made = knowledge.add_claim_with_quote(
        str(form.get("text", "")), kind=str(form.get("kind", "")), actor=config.actor,
        rendering=str(form.get("rendering", "")), sha256=retrieval.sha256, quote=quote,
        case=str(form.get("fall", "")).strip())
    if made["status"] != "verified":  # stored on purpose, and said: no evidence yet
        return _back(f"/aussage/{made['claim']}",
                     "Aussage angelegt, aber das Zitat steht so nicht im Text des Dokuments: Sie gilt als Hypothese, "
                     "bis ein gefundenes Zitat sie belegt (Beleg ersetzen)")
    return _back(f"/aussage/{made['claim']}", "Aussage angelegt; Zitat verifiziert. Jetzt inhaltlich prüfen")


@_guarded
async def verbatim_from_document(request: Request):
    """A verbatim claim from a quote of this document: the system writes its text (C1.0d)."""
    config, _, _, knowledge, _, retrieval = _document(request)
    form = await request.form()
    made = knowledge.add_verbatim_claim(sha256=retrieval.sha256, quote=str(form.get("quote", "")),
                                        actor=config.actor, case=str(form.get("fall", "")).strip(),
                                        kind=str(form.get("kind", "quellenaussage")))
    return _back(f"/aussage/{made['claim']}", "Wörtliche Aussage angelegt: Wortlaut technisch geprüft, keine "
                                              "Wortlautprüfung nötig")


@_guarded
async def evidence_from_document(request: Request):
    """A quote of this document as evidence of an existing claim, optionally in place of one of its active pieces
    of evidence (``replaces``, r3-alltag-6: a mistyped quote of a claim without a case); the knowledge store
    decides whether the claim may take it (a claim of a case only from that case's documents) and whether that
    evidence may be replaced (only active evidence of this claim), as on the command line."""
    config, _, _, knowledge, _, retrieval = _document(request)
    form = await request.form()
    claim_id = _number(form, "aussage")
    knowledge.changeable(claim_id)
    added = knowledge.add_quote(claim_id, sha256=retrieval.sha256, quote=str(form.get("quote", "")),
                                actor=config.actor, direction=str(form.get("direction", "supports")),
                                replaces=_number(form, "replaces", required=False))
    return _back(f"/aussage/{claim_id}", "Beleg gespeichert: Zitat " + state_name(added["status"]))


def routes() -> list[Route]:
    return [Route("/quellen", sources_page), Route("/quellen", upload, methods=["POST"]),
            Route("/quellen/auftrag/{id}", import_job), Route("/quelle/{rid}", source_page),
            Route("/quelle/{rid}/verarbeiten", catch_up, methods=["POST"]),
            Route("/quelle/{rid}/aussage", claim_from_document, methods=["POST"]),
            Route("/quelle/{rid}/woertlich", verbatim_from_document, methods=["POST"]),
            Route("/quelle/{rid}/beleg", evidence_from_document, methods=["POST"])]
