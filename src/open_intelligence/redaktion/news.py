"""The page „Neue Dokumente“ of a case: what the Bundestag and the Lobbyregister hold that the case does not, and taking over what is picked.

A thin page over ``cases.news``. Both steps run as a job. The list is kept in the memory of this process only; on disk is what the person set
aside (``knowledge.planning.Aside``). What is fetched is taken from the list this page showed, never from the form, which names keys of it."""

from __future__ import annotations

from datetime import datetime

from starlette.requests import Request
from starlette.routing import Route

from open_intelligence.acquisition import dip, lobbyregister
from open_intelligence.acquisition.common import InvalidResponse
from open_intelligence.acquisition.http import Fetcher, FetchError
from open_intelligence.cases import news
from open_intelligence.cases.collect import NoText
from open_intelligence.cases.destination import store_for
from open_intelligence.cases.store import CaseError, Method
from open_intelligence.data.original_store import StoreError
from open_intelligence.documents import service, source_text
from open_intelligence.documents.chunking import ChunkConfig
from open_intelligence.documents.extract import ExtractionConfig
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.planning import Aside
from open_intelligence.knowledge.store import KnowledgeError
from open_intelligence.redaktion.app import Config, InputError, _back, _page, _stores
from open_intelligence.redaktion.messages import german
from open_intelligence.redaktion.planning import _page_of, german_day

TRANSPORT = None        # for tests: the transport of the fetchers
STARTED = "Auftrag angenommen."      # stays true when the job has ended; the page itself says how far it is
NAMES = {"bundestag": "Bundestag", news.REGISTER: "Lobbyregister"}


def _connectors(config: Config) -> dict:
    """{source: its connector, or None without a key}."""
    def made(module, kind, key):
        try:
            key = module.api_key(key)
        except ValueError:
            return None
        return kind(Fetcher(module.policy()) if TRANSPORT is None else Fetcher(module.policy(), transport=TRANSPORT, sleep=lambda s: None), key)
    return {"dip": made(dip, dip.DIPConnector, config.dip_key),
            "register": made(lobbyregister, lobbyregister.LobbyregisterConnector, config.register_key)}


def _aside(config: Config, knowledge, cases, name: str) -> Aside:
    return Aside(Articles(knowledge), config.order_dir.parent, (name, cases.incarnation(name)))


def _slug(name: str) -> str:
    return f"neues:{name}"


def _reason(error) -> str:
    """Why a source did not answer, without the address asked."""
    if isinstance(error, FetchError):
        return "der Zugangsschlüssel wurde abgelehnt" if error.status in (401, 403) else "nicht erreichbar"
    if isinstance(error, NoText):
        return "der Text des Gesetzes ist beim Bundestag gerade nicht zu bekommen; versuche es später noch einmal"
    if isinstance(error, (InvalidResponse, TypeError, AttributeError, LookupError)):
        return "die Antwort war nicht zu verwenden"
    return "das ließ sich gerade nicht prüfen oder speichern" if isinstance(error, news.FAILS) else ""


def _problem(text: str) -> str:
    """A problem of ``Intake`` in German: by its state, or the document one part of which could not be fetched."""
    if text.startswith("a document found here"):
        return "Ein Dokument ist hier gesperrt oder darf hier gerade nicht gelesen werden. Es kommt nicht in den Fall."
    return f"Nicht alles ließ sich holen: {text.rpartition(': ')[0] or 'ein Dokument'}"


def _last(request: Request, cases, name: str):
    """(the job that ended last for this case, its list or None): a list made for an earlier case of the name does not count."""
    job = request.app.state.jobs.last(_slug(name))
    seen = job.result["look"] if job and job.result else None
    return job, seen if seen is not None and seen.incarnation == cases.incarnation(name) else None


@_page_of
async def news_page(request: Request):
    config: Config = request.app.state.config
    _, cases, knowledge = _stores(config, reference=True)
    name = request.path_params["name"]
    case, aside = cases.get(name), _aside(config, knowledge, cases, name)
    running, (job, seen), kept = request.app.state.jobs.running(_slug(name)), _last(request, cases, name), aside.read()
    rows, adopted, failed = [], None, []
    if seen is not None:
        for item in news.without(seen, set(kept["weg"])).items:
            rows.append({"key": item.key, "source": item.source, "title": item.title, "about": item.about, "tag": german_day(item.day), "link": item.link,
                         "weak": item.weak, "known": item.known,
                         "statements": aside._covered([{"tag": german_day(day), "title": title} for _, day, title in item.statements], "title")})
        rows = aside._covered(rows, "title", "about")
        failed = aside._covered([{"source": NAMES[source], "what": what, "why": _reason(error)} for source, what, error in seen.failed], "what")
        adopted = job.result.get("adopted")
        adopted = adopted and {**adopted, "failed": aside._covered(adopted["failed"], "title"),
                                 "problems": aside._covered(adopted["problems"], "text")}
    asked = aside._covered(seen.asked, "query") if seen else []
    procedures = aside._covered(seen.procedures, "title") if seen else []
    when = ""
    if kept["zuletzt"]:
        try:
            when = datetime.fromisoformat(kept["zuletzt"]).astimezone().strftime("%d.%m.%Y, %H:%M Uhr")
        except ValueError:
            when = "unbekannt"
    return _page(request, "news.html.j2", case=case, running=running, job=job, look=seen, adopted=adopted, failed=failed, when=when, asked=asked, procedures=procedures, aside=len(kept["weg"]),
                 broke=german(str(job.error)) if job and job.error and isinstance(job.error, CaseError) else job and _reason(job.error), names=NAMES,
                 groups=[(NAMES[source], [r for r in rows if r["source"] == source]) for source in NAMES],
                 missing=[source for source, one in zip(NAMES, _connectors(config).values()) if one is None])


def _prepare(ctx, knowledge, members, actor: str, progress) -> int:
    """Text version and search index of the new members. Returns for how many that did not work; the page of the document names it."""
    lost, done = 0, {}
    members = [m for m in members if not (m.found_by.method is Method.LOBBYREGISTER and m.role == "hint")]    # a register entry as such is no text
    for at, member in enumerate(members):
        progress("Textfassung und Suchindex werden erzeugt", at, len(members))
        try:
            knowledge.prepare_text(member.sha256, pointer=member.pointer, actor=actor)
            if member.sha256 not in done:
                _, retrieval = source_text.find_by_sha(ctx, knowledge.authority, member.sha256)
                done[member.sha256] = service.process(ctx, retrieval.retrieval_id, authority=knowledge.authority, extraction=ExtractionConfig(),
                                                      chunking=ChunkConfig()).status in ("indexed", "unchanged", "capture_added")
            lost += not done[member.sha256]
        except (KnowledgeError, source_text.OriginalError, *news.FAILS):
            lost += 1
    return lost


def _start(request: Request, name: str, kind: str, work):
    try:
        request.app.state.jobs.start(kind, _slug(name), "", 0, work)
    except RuntimeError:
        raise InputError("für diesen Fall läuft das gerade schon; bitte warten") from None


def _look(request: Request, config: Config, name: str):
    connectors = _connectors(config)
    if not any(connectors.values()):
        raise InputError("es fehlen die Zugangsschlüssel. Beende die Redaktion, rufe im Terminal scripts/bundestag-schluessel.sh und "
                         "scripts/bundestag-schluessel.sh lobbyregister auf und starte die Redaktion neu")

    def work(progress):
        _, cases, knowledge = _stores(config, reference=True)
        seen = news.look(cases, name, authority=knowledge.authority, progress=progress, **connectors)
        if seen.complete:
            _aside(config, knowledge, cases, name).looked()
        return {"look": seen}
    _start(request, name, "nachsehen", work)


def _adopt(request: Request, config: Config, name: str, seen, keys: list[str]):
    connectors = _connectors(config)
    for source, connector in zip(NAMES, connectors.values()):
        if connector is None and any(item.source == source and item.key in keys for item in seen.items):
            raise InputError(f"der Zugangsschlüssel für „{NAMES[source]}“ fehlt")

    def work(progress):
        ctx, cases, knowledge = _stores(config, reference=True)
        done = news.adopt(cases, seen, keys, store_for(ctx), authority=knowledge.authority, actor=config.actor, progress=progress, **connectors)
        lost = _prepare(ctx, knowledge, done.members, config.actor, progress)
        held = {m.found_by.key for m in done.members}
        rest = news.without(seen, held)      # what failed stays in the list
        rest.items = [item for item in rest.items if item.key not in held]
        unclear = {title for title, _ in done.failed}
        there = [item for item in rest.items if item.key in keys and item.title not in unclear] if not done.report.problems else []
        rest.items = [item for item in rest.items if item not in there]      # the same document, found another way before
        return {"look": rest, "adopted": {"members": len(done.members), "there": len(there), "lost": lost, "problems": [{"text": text} for text in dict.fromkeys(map(_problem, done.report.problems))],
                                          "failed": [{"title": title, "why": _reason(error) or "hat sich seit dem Nachsehen geändert; sieh neu nach"}
                                                     for title, error in done.failed]}}
    _start(request, name, "uebernehmen", work)


@_page_of
async def news_step(request: Request):
    config: Config = request.app.state.config
    _, cases, knowledge = _stores(config, reference=True)
    name, form = request.path_params["name"], await request.form()
    cases.get(name)
    step, page = str(form.get("schritt", "")), f"/fall/{name}/neues"
    if step == "nachsehen":
        _look(request, config, name)
        return _back(page, STARTED)
    aside = _aside(config, knowledge, cases, name)
    if step == "zurueckholen":
        aside.clear()
        return _back(page, "Weggelegtes erscheint wieder in der Liste.")
    if step not in ("uebernehmen", "weglegen"):
        raise InputError("diesen Schritt gibt es nicht")
    job, seen = _last(request, cases, name)
    if seen is None or str(form.get("liste", "")) != job.id:
        raise CaseError("diese Liste gibt es nicht mehr; sieh neu nach")
    seen, keys = news.without(seen, set(aside.read()["weg"])), list(dict.fromkeys(str(key) for key in form.getlist("auswahl")))
    picked = [item for item in seen.items if item.key in keys]
    if not keys or len(picked) != len(keys):
        raise InputError("wähle mindestens ein Dokument aus der Liste" if not keys else "diese Auswahl steht nicht mehr in der Liste; lade die Seite neu")
    if step == "weglegen":
        aside.put([key for item in picked for key in news.keys_of(item)])
        return _back(page, "Weggelegt. Es erscheint beim nächsten Nachsehen nicht mehr.")
    _adopt(request, config, name, seen, keys)
    return _back(page, STARTED)


def routes() -> list[Route]:
    return [Route("/fall/{name}/neues", news_page), Route("/fall/{name}/neues", news_step, methods=["POST"])]
