"""The Redaktion, part two: write, review passages, compare versions, preview and export (B6, ADR-068).

Every page and form here goes through the same guard as part one (session, origin, CSRF) and does
exactly what the ``knowledge article`` commands do, with the same rules: passages reviewed against
text, context and evidence states, no reuse of hidden claims, approval for one version and purpose,
preflight before every released export. Released exports are written only into a folder below the
export folder chosen at start (``--export-dir``); the form names a folder, never a path.
"""

from __future__ import annotations

from datetime import datetime, timezone
import re
import sqlite3

from starlette.requests import Request
from starlette.responses import RedirectResponse, Response
from starlette.routing import Route

from open_intelligence.knowledge.articles import BASES, KINDS, Articles, front_matter, moves, tools_given
from open_intelligence.knowledge.export import ExportError, Exporter
from open_intelligence.knowledge.filing import Filing
from open_intelligence.knowledge.flowexport import Packages
from open_intelligence.knowledge.store import ARTICLE_LABELS, KnowledgeError
from open_intelligence.redaktion.app import (PAGE_SIZE, Config, InputError, _back, _busy, _guarded, _number, _page,
                                             _secure, _stores, page_number, shown_by)
from open_intelligence.redaktion.messages import german

MAX_IMPORT_BYTES = 2_000_000
_FOLDER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}")
STATUS_NAMES = {"draft": "Entwurf", "in_review": "in fachlicher Prüfung", "approved": "freigegeben",
                "withdrawn": "zurückgezogen"}
BASIS_NAMES = {"belegt": "belegt (zitiert verwendbare Aussagen)", "allgemein_bekannt": "allgemein bekannt",
               "keine_tatsache": "keine Tatsachenbehauptung"}
LABEL_NAMES = {"tatsache": "Tatsache", "quellenaussage": "Quellenaussage", "hypothese": "Hypothese",
               "meinung": "Meinung", "einordnung": "Einordnung", "ueberleitung": "Überleitung"}
KIND_NAMES = {"title": "Titel", "heading": "Überschrift", "paragraph": "Absatz", "list_item": "Listenpunkt",
              "table_head": "Tabellenkopf", "table_row": "Tabellenzeile", "quote": "Zitat"}


def _articles(request: Request, *, reference: bool = False) -> tuple[Config, Articles]:
    config: Config = request.app.state.config
    articles = _articles_of(config, reference=reference)
    articles.remembered = shown_by(request)
    return config, articles


def _articles_of(config: Config, *, reference: bool = False) -> Articles:
    _, _, knowledge = _stores(config, reference=reference)
    return Articles(knowledge)


def _seen(form, *, required: bool = True) -> int:
    """The version the page showed (``basis_version``; 0: none yet). The knowledge layer compares it with the
    latest version inside the transaction that stores the change, so a page left open while a newer version
    was saved cannot act on that newer version."""
    return _number(form, "basis_version", required=required) or 0


def _current(articles: Articles, slug: str, form) -> dict:
    """The latest version, if it is the one the page showed. Only for preflight and export, which work on that
    version by its number (nothing is stored over a newer one); every change checks ``_seen`` atomically."""
    seen = _seen(form)
    latest = articles.version(slug)
    if latest is None or latest["number"] != seen:
        raise InputError(f"die Seite zeigt Version {seen or '–'}, aktuell ist Version "
                         f"{latest['number'] if latest else '–'}; Seite neu laden")
    return latest


def _names() -> dict:
    return {"status_names": STATUS_NAMES, "basis_names": BASIS_NAMES, "label_names": LABEL_NAMES,
            "kind_names": KIND_NAMES, "labels": ARTICLE_LABELS, "bases": BASES}


def _earlier_open(version: dict, passages: list[dict], comments: list[dict], commented: dict) -> list[dict]:
    """Open comments on earlier versions. A new version does not settle them: each stays shown, with the
    version and passage it was made on and, where the same wording still stands, the passage it now is.
    ``comments`` of every version and the passages of the versions that have one (``Articles.page``)."""
    if not version:
        return []
    here = {p["text_sha256"]: p["position"] for p in passages if p.get("text_sha256")}
    texts: dict[int, dict] = {}
    found = []
    for c in comments:
        if c["resolved"] or c["number"] >= version["number"]:
            continue
        if c["position"] and c["number"] not in texts:
            texts[c["number"]] = {p["position"]: p.get("text_sha256") for p in commented[c["number"]]}
        sha = texts.get(c["number"], {}).get(c["position"]) if c["position"] else None
        found.append({**c, "now": here.get(sha) if sha else None})
    return found


def _article(articles: Articles, slug: str, version: dict | None = None) -> dict:
    """The article with the title its latest version gives itself (the stored one is the first title)."""
    article = articles.article(slug)
    version = version if version is not None else articles.version(slug)
    if version and version.get("title"):
        article = {**article, "title": version["title"]}
    elif version is None:   # no version yet: the article's own title, as the list shows it
        article = {**article, "title": articles.shown_title(article["title"])}
    return article


# -- articles --------------------------------------------------------------------------------------

@_guarded
async def articles_page(request: Request):
    _, articles = _articles(request, reference=True)      # whether a release still holds asks for it
    listed = articles.articles_page(page=page_number(request.query_params.get("seite")), size=PAGE_SIZE)
    return _page(request, "articles.html.j2", articles=listed["rows"], total=listed["total"], page=listed["page"],
                 pages=listed["pages"], address="/artikel", kinds=KINDS, **_names())


@_guarded
async def create_article(request: Request):
    config, articles = _articles(request)
    form = await request.form()
    slug = str(form.get("slug", "")).strip()
    articles.create(slug, title=str(form.get("title", "")), actor=config.actor, kind=str(form.get("kind", "artikel")))
    return _back(f"/artikel/{slug}/bearbeiten", "Artikel angelegt; jetzt den ersten Text schreiben")


@_guarded
async def import_article(request: Request):
    config, articles = _articles(request)
    form = await request.form()
    upload = form.get("datei")
    if upload is None or not hasattr(upload, "read"):
        raise InputError("Markdown-Datei fehlt")
    raw = await upload.read(MAX_IMPORT_BYTES + 1)
    if len(raw) > MAX_IMPORT_BYTES:
        raise InputError(f"die Datei ist größer als {MAX_IMPORT_BYTES // 1_000_000} MB")
    slug = str(form.get("slug", "")).strip()
    version = articles.import_markdown(raw, name=str(upload.filename or "import.md")[:120], slug=slug,
                                       actor=config.actor, tools=str(form.get("tools", "")),
                                       kind=str(form.get("kind", "artikel")))
    note = "unverändert, keine neue Version" if version.get("unchanged") else f"Version {version['number']} importiert"
    return _back(f"/artikel/{slug}", note)


@_guarded
async def article_page(request: Request):
    _, articles = _articles(request)
    slug = request.path_params["slug"]
    flowing = articles.flow_form(slug) is not None
    # Whether the quotes of a flowing text may be passed on is asked with the authority the question needs.
    asked = _articles_of(request.app.state.config, reference=True) if flowing else articles
    shown = asked.page(slug)   # one reading of what is hidden for everything the page shows (#198 4.5, 4.6)
    version, passages, reviews, problems = shown["version"], shown["passages"], shown["reviews"], shown["problems"]
    article = _article(articles, slug, version)
    comments = [c for c in shown["comments"] if c["number"] == version["number"]] if version else []
    earlier = _earlier_open(version, passages, shown["comments"], shown["commented"])
    by_position = {}
    for problem in problems:
        by_position.setdefault(problem["position"], []).append(problem)
    # The claims that can be taken over, one page of them by number (#198 4.6): the status is read for these
    # rows alone. A claim that is not usable or is hidden keeps its place and cannot be chosen.
    offered = articles.k.claims_page(case=None, page=page_number(request.query_params.get("seite")), size=PAGE_SIZE)
    statuses = articles.k.statuses([c["id"] for c in offered["rows"]])
    offered["rows"] = [{"id": c["id"], "text": c["text"], "usable": statuses[c["id"]]["usable"]}
                       for c in offered["rows"]]
    batch = len(shown["batch"])
    exported = [e for e in Exporter(_articles_of(request.app.state.config, reference=True)).exports(slug)
                if e["affected"]] if version else []   # a folder not found alone is not "betroffen" (B-12)
    hit = {p["position"]: e["id"] for e in exported if e["number"] == version["number"] for p in e["passages"]}
    return _page(request, "article.html.j2", article=article, version=version, passages=passages, reviews=reviews,
                 exported=exported, hit=hit, offered=offered, batch=batch,
                 comments=comments, earlier=earlier, problems=problems, by_position=by_position,
                 notices=shown["notices"], approval=shown["approval"],
                 passing_on=articles.passing_on_notices(slug, passages=passages) if version else [],
                 flowing=flowing,
                 # only the possible steps (#207, Paket 6)
                 moves=[m for m in moves(version["status"]) if not (flowing and m == "approved")] if version else [],
                 proposals=[p for p in shown["proposals"] if not p["decision"]], **_names())


@_guarded
async def edit_page(request: Request):
    _, articles = _articles(request)
    slug = request.path_params["slug"]
    version, passages, body = articles.editable(slug)   # after a block: the text as shown (r3-alltag-3)
    article = _article(articles, slug, version)
    cited = []
    numbers = sorted({c for p in passages for c in p["claims"]})
    try:   # one question for the cited claims (#198 4.6); a number without a claim has no status
        statuses = articles.k.statuses(numbers)
    except KnowledgeError:
        statuses = {}
    for claim_id in numbers:
        try:
            cited.append({"id": claim_id, "text": articles.k.claim(claim_id)["text"],
                          "usable": statuses[claim_id]["usable"]})
        except (KnowledgeError, KeyError):
            cited.append({"id": claim_id, "text": None, "usable": False})
    # The shared claims the text cites, read last and anew (r3-alltag-5): content only while the share holds.
    shares = _articles_of(request.app.state.config, reference=True).shared_claims(
        sorted({uid for p in passages for uid in p["shares"]}))
    return _page(request, "edit.html.j2", article=article, version=version, cited=cited, shares=shares, body=body,
                 **_names())


@_guarded
async def save_article(request: Request):
    config, articles = _articles(request)
    slug = request.path_params["slug"]
    form = await request.form()
    seen = _seen(form, required=False)
    body = str(form.get("body", "")).replace("\r\n", "\n")
    meta, body = front_matter(body)
    # The entry as typed, empty included; only a form without the field keeps the latest version's (#207, Paket 6).
    typed = form.get("tools")
    tools = tools_given(None if typed is None else str(typed), meta)
    version = articles.save(slug, body, actor=config.actor, tools=tools, basis=seen)
    if version.get("unchanged"):
        return _back(f"/artikel/{slug}", "keine Änderung, keine neue Version")
    unknown = version.get("unknown_labels") or []
    return _back(f"/artikel/{slug}", f"Version {version['number']} gespeichert"
                 + (f"; unbekannte Kennzeichnungen: {', '.join(unknown)}" if unknown else ""))


# -- passages, comments, proposals -----------------------------------------------------------------

@_guarded
async def passage_page(request: Request):
    _, articles = _articles(request)
    slug, position = request.path_params["slug"], int(request.path_params["position"])
    shown = articles.page(slug)   # one reading of what is hidden for everything the page shows (#198 4.5, 4.6)
    version, passages = shown["version"], shown["passages"]
    passage = next((p for p in passages if p["position"] == position), None)
    if passage is None:
        raise KnowledgeError(f"article {slug} has no passage {position}")
    neighbours = [p for p in passages if p["position"] in passage["neighbours"]]
    claims = []
    for claim_id in passage["claims"]:
        try:
            claims.append({**articles.k.claim(claim_id), "status": articles.k.status(claim_id)})
        except KnowledgeError:
            claims.append({"id": claim_id, "text": None, "status": None})
    # The shared claims it cites, read last and anew through the shared view (r3-alltag-5): the reviewer sees
    # what the support says, and nothing of it once the share no longer holds.
    shares = _articles_of(request.app.state.config, reference=True).shared_claims(passage["shares"])
    return _page(request, "passage.html.j2", slug=slug, version=version, passage=passage, neighbours=neighbours,
                 last=len(passages),
                 claims=claims, shares=shares, review=shown["reviews"].get(position),
                 comments=[c for c in shown["comments"]
                           if c["number"] == version["number"] and c["position"] == position],
                 earlier=[c for c in _earlier_open(version, passages, shown["comments"], shown["commented"])
                          if c["now"] == position],
                 proposals=[p for p in shown["proposals"]
                            if not p["decision"] and p["number"] == version["number"] and p["position"] == position],
                 problems=[p for p in shown["problems"] if p["position"] == position], **_names())


@_guarded
async def review_passage(request: Request):
    config, articles = _articles(request)
    slug, position = request.path_params["slug"], int(request.path_params["position"])
    form = await request.form()
    result = articles.review(slug, position, asserts_fact=form.get("asserts_fact") == "ja",
                             basis=str(form.get("basis", "")), result=str(form.get("result", "")),
                             actor=config.actor, note=str(form.get("note", "")), seen=_seen(form))
    message = "Prüfung gespeichert: " + ("in Ordnung" if result["result"] == "ok" else "Änderung verlangt")
    if result["finding"] == "relabelled_fact":
        message += " – als Meinung, Hypothese oder Einordnung gekennzeichnete Tatsache: belegen oder umformulieren"
    return _back(f"/artikel/{slug}/passage/{position}", message)


@_guarded
async def add_comment(request: Request):
    config, articles = _articles(request)
    slug = request.path_params["slug"]
    form = await request.form()
    seen = _seen(form)
    position = _number(form, "position", required=False)
    articles.comment(slug, str(form.get("text", "")), actor=config.actor, position=position, number=seen or None,
                     basis=seen)
    return _back(f"/artikel/{slug}/passage/{position}" if position else f"/artikel/{slug}", "Kommentar gespeichert")


@_guarded
async def resolve_comment(request: Request):
    config, articles = _articles(request)
    form = await request.form()
    comment = int(request.path_params["id"])
    articles.resolve(comment, actor=config.actor, note=str(form.get("note", "")))
    return _back(str(form.get("back", "/artikel")) if str(form.get("back", "")).startswith("/artikel/") else "/artikel",
                 "Kommentar erledigt")


@_guarded
async def propose(request: Request):
    config, articles = _articles(request)
    slug, position = request.path_params["slug"], int(request.path_params["position"])
    form = await request.form()
    articles.propose(slug, position, str(form.get("text", "")), actor=config.actor, basis=_seen(form))
    return _back(f"/artikel/{slug}/passage/{position}", "Vorschlag gespeichert; der Text bleibt, bis er übernommen wird")


@_guarded
async def decide_proposal(request: Request):
    config, articles = _articles(request)
    form = await request.form()
    if request.path_params["decision"] not in ("uebernehmen", "verwerfen"):
        raise InputError("unbekannte Entscheidung")
    adopt = request.path_params["decision"] == "uebernehmen"
    slug = str(form.get("slug", ""))
    result = articles.decide(int(request.path_params["id"]), adopt=adopt, actor=config.actor, basis=_seen(form))
    return _back(f"/artikel/{slug}" if slug else "/artikel",
                 "Vorschlag übernommen: neue Version" if adopt else "Vorschlag verworfen")


@_guarded
async def take_over(request: Request):
    """Take a usable claim over into the article unchanged; it inherits the claim's review (C1.0d)."""
    config, articles = _articles(request)
    slug = request.path_params["slug"]
    form = await request.form()
    after = str(form.get("after", ""))
    # the number typed in, if any, else the claim chosen from the page of the list
    chosen = "nummer" if str(form.get("nummer", "")).strip() else "claim"
    result = articles.take_over(slug, _number(form, chosen), actor=config.actor,
                                after=_number(form, "after") if after.isdigit() else None,
                                basis=_seen(form, required=False))
    return _back(f"/artikel/{slug}", f"A{result['claim']} übernommen als Passage {result['position']} "
                                     f"(Version {result['version']}); geprüft durch Übernahme")


@_guarded
async def batch_page(request: Request):
    _, articles = _articles(request)
    slug = request.path_params["slug"]
    version = articles.version(slug)
    # the title as the article page shows it (without a version: the stored one as it may be shown)
    return _page(request, "batch.html.j2", article=_article(articles, slug, version), version=version,
                 candidates=articles.batch_candidates(slug), **_names())


@_guarded
async def review_batch(request: Request):
    """The joint review: only passages with an explicit decision are recorded (nothing is preset)."""
    config, articles = _articles(request)
    slug = request.path_params["slug"]
    form = await request.form()
    decisions = {}
    for key, value in form.multi_items():
        if key.startswith("p") and key[1:].isdigit() and value in ("ja", "nein"):
            if len(key) > 13:   # at most 12 digits, as every number of a form (``_number``)
                raise InputError("Passage muss eine Zahl sein")
            decisions[int(key[1:])] = value == "ja"
    if not decisions:
        raise InputError("keine Passage entschieden; jede Passage braucht eine ausdrückliche Entscheidung")
    result = articles.review_batch(slug, decisions, actor=config.actor, basis_version=_seen(form))
    return _back(f"/artikel/{slug}", f"Sammelprüfung: {len(result['reviewed'])} Passagen entschieden"
                 + (f", {len(result['open'])} offen" if result["open"] else ""))


# -- versions, status, preview, export -------------------------------------------------------------

@_guarded
async def versions_page(request: Request):
    _, articles = _articles(request)
    slug = request.path_params["slug"]
    versions = articles.versions(slug)
    a, b = request.query_params.get("a"), request.query_params.get("b")
    diff = None
    if a and b:
        # at most 12 digits, as every number of a form (``_number``)
        if not (a.isdigit() and b.isdigit()) or max(len(a), len(b)) > 12:
            raise InputError("Versionen sind Zahlen")
        diff = {"a": int(a), "b": int(b), "changes": articles.diff(slug, int(a), int(b))}
    return _page(request, "versions.html.j2", article=_article(articles, slug), versions=versions, diff=diff,
                 **_names())


@_guarded
async def restore(request: Request):
    config, articles = _articles(request)
    slug = request.path_params["slug"]
    form = await request.form()
    number = _number(form, "number")
    version = articles.restore(slug, number, actor=config.actor, basis=_seen(form))
    if form.get("zurueck") == "text" and articles.flow_form(slug):
        return _back(f"/fliesstext/{slug}", f"Fassung {number} ist wieder da, als Fassung {version['number']}.")
    if version.get("unchanged"):
        return _back(f"/artikel/{slug}", f"unverändert: Version {version['number']} hat schon den Text von "
                                         f"Version {number}, keine neue Version")
    return _back(f"/artikel/{slug}", f"als Version {version['number']} wiederhergestellt")


@_guarded
async def set_status(request: Request):
    config, articles = _articles(request)
    slug = request.path_params["slug"]
    form = await request.form()
    to = str(form.get("to", ""))
    if to == "approved" and not str(form.get("purpose", "")).strip():
        raise InputError("eine Freigabe nennt ihren Zweck")
    # purpose and case are passed for every move: the shared rule refuses them on a move that is no approval,
    # so a purpose typed for an approval is never dropped while another move is made
    version = articles.set_status(slug, to, actor=config.actor, note=str(form.get("note", "")),
                                  purpose=str(form.get("purpose", "")),
                                  case=str(form.get("case", "")).strip() or None,
                                  basis=_seen(form), beside=config.order_dir.parent)
    return _back(f"/artikel/{slug}", f"Version {version['number']}: {STATUS_NAMES[version['status']]}")


@_guarded
async def preview(request: Request):
    _, articles = _articles(request)
    number = request.query_params.get("version")
    if number is not None and (not number.isdigit() or len(number) > 12):   # at most 12 digits, as ``_number``
        raise InputError("Version ist eine Zahl")
    # an internal working output (ADR-079): decided for exactly the bytes that are sent
    body = Exporter(articles).preview_response(request.path_params["slug"], number=int(number) if number else None,
                                               assets="/kern/")
    return _secure(Response(body, media_type="text/html; charset=utf-8"))


@_guarded
async def markdown(request: Request):
    _, articles = _articles(request)
    slug = request.path_params["slug"]
    # an internal working output (ADR-079): decided for exactly the bytes that are sent
    body = articles.markdown_response(slug, with_comments=request.query_params.get("kommentare") == "ja")
    response = Response(body, media_type="text/markdown; charset=utf-8")
    response.headers["Content-Disposition"] = f'attachment; filename="{slug}-arbeitsfassung.md"'
    return _secure(response)


async def _export_view(request: Request, *, purpose: str = "", check: dict | None = None, seconds: int | None = None):
    config, articles = _articles(request, reference=True)
    slug = request.path_params["slug"]
    approval = articles.approval(slug)
    folder = f"{slug}-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}"
    return _page(request, "export.html.j2", article=_article(articles, slug), approval=approval, purpose=purpose,
                 check=check, seconds=seconds, export_dir=str(config.export_dir), folder=folder,
                 exports=Exporter(articles).exports(slug), **_names())


@_guarded
async def export_page(request: Request):
    return await _export_view(request)


def _exporter(config: Config, slug: str, licence: str | None = None) -> Exporter:
    """What puts this article out: the package for denkgut.eu for a flowing text (ADR-082), else the page. ``licence``: the
    one chosen on the page of a flowing text."""
    articles = _articles_of(config, reference=True)
    return Packages(articles, config.order_dir.parent, licence=licence) if articles.flow_form(slug) else Exporter(articles)


def _check(found: dict, number: int) -> dict:
    return {"obstacles": found["obstacles"], "sources": found["sources"], "claims": found["claims"],
            "marks": found["marks"], "version": number, "notices": found.get("notices", []),
            "hints": found.get("hints", [])}


@_guarded
async def preflight(request: Request):
    """The preflight runs only on a POST, as a background job: it verifies evidence again and records the
    checks, and a changed finding invalidates evidence. The answer is the job's progress page."""
    config, articles = _articles(request, reference=True)
    slug = request.path_params["slug"]
    form = await request.form()
    number = _current(articles, slug, form)["number"]
    purpose = str(form.get("purpose", ""))

    def work(progress):
        found = _exporter(config, slug).preflight(slug, purpose=purpose, number=number, progress=progress)
        return _check(found, number)
    return _start(request, "preflight", slug, purpose, number, work)


@_guarded
async def release(request: Request):
    """Check and export in one run: the export's own preflight is the check, so nothing is computed twice
    (ADR-068: every export checks again, whatever ran before)."""
    config, articles = _articles(request, reference=True)
    slug = request.path_params["slug"]
    form = await request.form()
    number = _current(articles, slug, form)["number"]
    purpose = str(form.get("purpose", ""))
    licence = str(form["lizenz"]) if "lizenz" in form else None
    folder = str(form.get("folder", "")).strip()
    if not _FOLDER.fullmatch(folder):
        raise InputError("Ordnername: Buchstaben, Ziffern, Punkt, Bindestrich, Unterstrich")
    root = config.export_dir.resolve()
    target = (root / folder).resolve()  # a symbolic link is followed here, so it cannot lead outside
    if target.parent != root:
        raise InputError("der Ordner muss unmittelbar im Exportordner liegen (kein symbolischer Link nach außen)")

    def work(progress):
        return _exporter(config, slug, licence).export(
            slug, target, purpose=purpose, actor=config.actor, number=number, progress=progress)
    return _start(request, "export", slug, purpose, number, work)


def _start(request: Request, kind: str, slug: str, purpose: str, number: int, work) -> Response:
    try:
        job = request.app.state.jobs.start(kind, slug, purpose, number, work)
    except RuntimeError as error:
        raise InputError(str(error)) from None
    return _secure(RedirectResponse(f"/artikel/{slug}/auftrag/{job.id}", status_code=303))


@_guarded
async def job_page(request: Request):
    slug, job_id = request.path_params["slug"], request.path_params["id"]
    job = request.app.state.jobs.get(job_id)
    if job is None or job.slug != slug:
        raise InputError("diese Prüfung ist nicht bekannt (vielleicht wurde die Redaktion neu gestartet)")
    if job.running:
        return _page(request, "job.html.j2", job=job)
    error = job.error
    flowing = _articles(request)[1].flow_form(slug) is not None
    if isinstance(error, ExportError):
        return _page(request, "error.html.j2", code=400,
                     error=("Kein Paket: " if flowing else "Kein Export: ") + "; ".join(german(o) for o in error.obstacles[:8])
                     + (f" (und {len(error.obstacles) - 8} weitere)" if len(error.obstacles) > 8 else ""),
                     back=f"/fliesstext/{slug}" if flowing else f"/artikel/{slug}/export", kept=[])
    if isinstance(error, (KnowledgeError, ValueError, OSError)):
        return _page(request, "error.html.j2", code=400, error=f"{german(str(error))} (nach {job.seconds} s)",
                     back=f"/fliesstext/{slug}" if flowing else f"/artikel/{slug}/export", kept=[])
    if isinstance(error, sqlite3.OperationalError):   # busy: by what the job had stored; else the error it is
        return await _busy(request, error)
    if error is not None:
        raise error
    if job.kind == "preflight":
        return await _export_view(request, purpose=job.purpose, check=job.result, seconds=job.seconds)
    result = job.result
    if flowing:
        hints = "".join(f" {hint}" for hint in result["hints"])
        return _back(f"/fliesstext/{slug}", f"Das Paket für denkgut.eu liegt in {result['out_dir']}. Im Internet steht "
                                            f"damit noch nichts.{hints}")
    return _back(f"/artikel/{slug}/export", f"Geprüft und freigegebener Export {result['export']} geschrieben: "
                 f"{result['out_dir']} ({result['files']} Dateien, {job.seconds} s) – keine Veröffentlichung")


@_guarded
async def open_reviews(request: Request):
    """What waits for a person: claims not (or no longer) confirmed, and article versions with obstacles."""
    _, articles = _articles(request, reference=True)      # whether a release still holds asks for it
    knowledge = articles.k
    claims = []
    listed = knowledge.claims()
    statuses = knowledge.statuses([claim["id"] for claim in listed])
    for claim in listed:
        status = statuses[claim["id"]]
        # Only what a person must decide (the knowledge store's rule, also counted on the overview); a
        # request for more research is listed with its note.
        if status["needs_decision"]:
            note = next((a["note"] for a in reversed(knowledge.assessments(claim["id"]))
                         if a["decision"] == "research"), None) if status["support"] == "research" else None
            claims.append({**claim, "status": status, "research_note": note})
    return _page(request, "reviews.html.j2", claims=claims, articles=articles.waiting(), **_names())


@_guarded
async def all_exports(request: Request):
    _, articles = _articles(request, reference=True)
    listed = Exporter(articles).exports_page(page=page_number(request.query_params.get("seite")), size=PAGE_SIZE)
    return _page(request, "exports.html.j2", exports=listed["rows"], total=listed["total"], page=listed["page"],
                 pages=listed["pages"], **_names())


@_guarded
async def dossiers(request: Request):
    """The dossiers of the public site with their parts (``Filing.with_parts``), then the articles of the kind „dossier“, by pages."""
    config, articles = _articles(request, reference=True)      # whether a release still holds asks for it
    listed = articles.articles_page(page=page_number(request.query_params.get("seite")), size=PAGE_SIZE,
                                    kind="dossier")
    series, unseen, lost, unread = [], 0, 0, False
    asked = listed["page"] == 1 and articles.k.ctx.is_private
    if asked:       # the public area has no parts; the further pages are of the articles below
        try:
            series, unseen, lost = Filing(articles, config.order_dir.parent).with_parts()
        except OSError:     # the folder beside the store cannot be read: the articles are shown all the same
            unread = True
    return _page(request, "articles.html.j2", articles=listed["rows"], total=listed["total"], page=listed["page"],
                 pages=listed["pages"], address="/dossiers", series=series, unseen=unseen, lost=lost, asked=asked, unread=unread,
                 kinds=("dossier",) + tuple(k for k in KINDS if k != "dossier"), heading="Dossiers", **_names())


def routes() -> list[Route]:
    return [Route("/pruefungen", open_reviews), Route("/exporte", all_exports), Route("/dossiers", dossiers),
            Route("/artikel", articles_page), Route("/artikel", create_article, methods=["POST"]),
            Route("/artikel-import", import_article, methods=["POST"]),
            Route("/artikel/{slug}", article_page), Route("/artikel/{slug}/bearbeiten", edit_page),
            Route("/artikel/{slug}/speichern", save_article, methods=["POST"]),
            Route("/artikel/{slug}/passage/{position:nr}", passage_page),
            Route("/artikel/{slug}/passage/{position:nr}/pruefen", review_passage, methods=["POST"]),
            Route("/artikel/{slug}/passage/{position:nr}/vorschlag", propose, methods=["POST"]),
            Route("/artikel/{slug}/kommentar", add_comment, methods=["POST"]),
            Route("/kommentar/{id:nr}/erledigt", resolve_comment, methods=["POST"]),
            Route("/vorschlag/{id:nr}/{decision:str}", decide_proposal, methods=["POST"]),
            Route("/artikel/{slug}/versionen", versions_page),
            Route("/artikel/{slug}/wiederherstellen", restore, methods=["POST"]),
            Route("/artikel/{slug}/status", set_status, methods=["POST"]),
            Route("/artikel/{slug}/vorschau", preview), Route("/artikel/{slug}/arbeitsfassung.md", markdown),
            Route("/artikel/{slug}/export", export_page),
            Route("/artikel/{slug}/export", release, methods=["POST"]),
            Route("/artikel/{slug}/auftrag/{id}", job_page),
            Route("/artikel/{slug}/uebernehmen", take_over, methods=["POST"]),
            Route("/artikel/{slug}/sammelpruefung", batch_page),
            Route("/artikel/{slug}/sammelpruefung", review_batch, methods=["POST"]),
            Route("/artikel/{slug}/vorpruefung", preflight, methods=["POST"])]
