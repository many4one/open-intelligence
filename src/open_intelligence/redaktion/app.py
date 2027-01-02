"""The editorial workplace „Redaktion“, part one: read cases and review claims (B5, ADR-068).

A local Starlette application with Jinja2 pages in the KERN design. It works on one store and one
workspace chosen when it is started, with the authority of the operator who started it, like the
command line; it is **not** a multi-user application and does not protect against other users or
processes on the same machine.

Protection for the local case:

- it is bound to 127.0.0.1 by the command (``redaktion.cli``); requests for any other host name than
  ``127.0.0.1`` or ``localhost`` are refused (against DNS rebinding);
- a random token in the start address opens a session cookie (``HttpOnly``, ``SameSite=Strict``);
  every request without that cookie is refused;
- every form carries a CSRF token derived from the session, and every POST must come from the same
  origin;
- every page is escaped (Jinja2 autoescape) and sent with a strict Content-Security-Policy (no script; the
  editor of a flowing text: one local file, ``EDITOR_CSP``), no caching and no referrer to other sites.

Every request builds its own scope context and knowledge store (``_stores``); nothing is kept between
requests. Who decides is the operator given at start (``--actor``), never a form field. Later users,
roles and tenants (docs/plan.md) are a layer in front of ``_stores``, not a change of the stores.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
from pathlib import Path
from urllib.parse import urlencode, urlsplit

from jinja2 import Environment, FileSystemLoader, select_autoescape
from starlette.applications import Starlette
from starlette.convertors import IntegerConvertor, register_url_convertor
from starlette.datastructures import MutableHeaders
from starlette.formparsers import MultiPartParser
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import Request
from starlette.responses import HTMLResponse, PlainTextResponse, RedirectResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from open_intelligence import cli_common
from open_intelligence.cases import versions
from open_intelligence.cases.store import FILES_NOT_CHECKED, CaseError, CaseStore, member_state
from open_intelligence.comparison import pages
from open_intelligence.core.foundation import Operation
from open_intelligence.data import blocks, sqlite_busy
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import PROTECTION_LEVELS, ScopeError, WorkspaceRegistry
from open_intelligence.documents import source_text
from open_intelligence.knowledge import library, marks, texts
from open_intelligence.knowledge.export import FOLDER_NOT_FOUND
from open_intelligence.knowledge.labels import (SUPERSESSION_END_REASONS as END_REASON_NAMES, supersession_end_line,
                                                supersession_ended)
from open_intelligence.knowledge.labels import (deletion_notes, passing_on_note, state_name, supersede_warning,
                                               superseded_now, ways_text)
from open_intelligence.knowledge.store import (CLAIM_KINDS, PERSON_RENDERINGS, READ_OPERATIONS, REASONS, FassungChanged,
                                              KnowledgeError, KnowledgeStore)
from open_intelligence.knowledge.lesung_ablage import beside
from open_intelligence.knowledge.remembered import Remembered
from open_intelligence.redaktion.jobs import Jobs
from open_intelligence.redaktion.messages import TEXT_JOB, busy_text, german, problem_text, today_text

COOKIE = "oi_redaktion"
HOSTS = ("127.0.0.1", "localhost")
HIDDEN = "[gesperrt]"
PROTECTION_NAMES = {"standard": "Standard (externe KI nur, wo jede Quelle sie erlaubt und sie eingeschaltet ist)",
                    "keine_externe_ki": "keine externe KI (unabhängig von den Quellen)"}
CSP = ("default-src 'none'; style-src 'self' 'unsafe-inline'; font-src 'self'; img-src 'self'; "
       "form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
# The editor of a flowing text alone runs a script: the one local file of ``redaktion/skript`` (ADR-082, point 10).
# No script inside a page, none from elsewhere; it asks this Redaktion only.
EDITOR_CSP = f"{CSP}; script-src 'self'; connect-src 'self'"
# The browser protection every answer carries, error pages and static files too (``Headers``, B-26).
# Referrer-Policy same-origin: no referrer to other sites, but the browser keeps sending the page's own Origin with
# a form (with no-referrer it would send "Origin: null" and every form would be refused).
SECURITY_HEADERS = {"Content-Security-Policy": CSP, "X-Content-Type-Options": "nosniff",
                    "Referrer-Policy": "same-origin", "Cache-Control": "no-store", "X-Frame-Options": "DENY"}
# Sessions of other Redaktionen on this host kept in the one cookie (abdeckung-1): a browser sends a cookie to every
# port of 127.0.0.1, so a second Redaktion would otherwise overwrite the first one's session and lock it out.
SESSIONS_KEPT = 8
_SESSION = re.compile(r"[A-Za-z0-9_-]{43}")
KIND_NAMES = {"registerangabe": "Registerangabe (Selbstangabe)", "quellenaussage": "Quellenaussage",
              "tatsache": "Tatsache", "uebereinstimmung": "Übereinstimmung", "einordnung": "Einordnung",
              "hypothese": "Hypothese"}
DECISIONS = (("confirmed", "bestätigen"), ("corrected", "korrigiert (neue Aussage)"), ("rejected", "verwerfen"),
             ("research", "weitere Recherche verlangen"), ("uncertain", "unsicher"))
RENDERING_NAMES = {"woertlich": "wörtlich (vom System erzeugt)", "sinngemaess": "sinngemäß",
                   "zusammenfassung": "Zusammenfassung", "interpretation": "Interpretation, Schlussfolgerung oder Bewertung",
                   "quellenuebergreifend": "quellenübergreifende Analyse"}
CONTEXT_CHARS = 600
# The largest request the Redaktion reads (an upload with its form): the original store's own limit. A larger
# body is refused before anything is read into memory beyond it.
MAX_UPLOAD_BYTES = 64 * 1024 * 1024
MAX_BODY_BYTES = MAX_UPLOAD_BYTES + 1024 * 1024
# The most fields one form may carry: a joint review sends one per passage (r2-3).
MAX_FORM_FIELDS = 100_000
# The largest text field of a form, as sent: the edit form is sent URL-encoded, where one UTF-8 byte becomes up to
# three and a line end (CR LF) six. Six times the largest article that can be imported (``writing.MAX_IMPORT_BYTES``),
# so an article that can be imported can also be saved in the form, whatever its script and line ends (r2-3).
# Files sent with a form are bounded by the body limit above, not by this.
MAX_FIELD_BYTES = 12_000_000
# The permanent navigation (target picture of the editorial workplace). Entries without an address are
# planned for phase C and shown as such, never as working links.
NAV = (("Übersicht", "/", ("/",)), ("Fälle", "/faelle", ("/faelle", "/fall/", "/aussage/", "/textfassung/")),
       ("Termine", "/termine", ("/termine", "/termin/")), ("Gesetze", "/gesetze", ("/gesetze",)),
       ("Quellen", "/quellen", ("/quellen", "/quelle/")), ("Themen", "/themen", ("/themen", "/eintrag/")),
       ("Recherche", "/recherche", ("/recherche",)),
       ("Rechercheaufträge", "/auftraege", ("/auftraege",)), ("Geteiltes Wissen", "/geteilt", ("/geteilt",)),
       ("Wissensbibliothek", None, "Phase C"),
       ("Organisationen", None, "Phase C"),
       ("Offene Prüfungen", "/pruefungen", ("/pruefungen",)), ("Artikel", "/artikel", ("/artikel", "/fliesstext/")),
       ("Dossiers", "/dossiers", ("/dossiers",)), ("Sammlungen", "/sammlungen", ("/sammlungen", "/sammlung/")),
       ("Buchprojekte", "/buecher", ("/buecher",)),
       ("Exporte", "/exporte", ("/exporte",)))
_ENV = Environment(loader=FileSystemLoader(Path(__file__).parent / "templates"),
                   autoescape=select_autoescape(["html", "j2"]))
_ENV.filters["label"] = state_name
_ENV.filters["heute"] = today_text
_ENV.filters["kind"] = lambda value: KIND_NAMES.get(value, value)
_ENV.filters["de"] = german
_ENV.filters["aussagen"] = lambda ids: [f"A{i}" for i in ids]
_ENV.filters["teilungen"] = lambda uids: [f"G:{u}" for u in uids or ()]
_ENV.filters["hindernis"] = problem_text
_ENV.globals["folder_not_found"] = FOLDER_NOT_FOUND   # an export whose folder is not found (B-12)
# What the parser reported while a text version was made (B-21): the sentence only where the text may be
# incomplete (``lesefehler``), or for each of the three states in its own words (``lesestand``).
_ENV.filters["lesefehler"] = texts.diagnostics_note
_ENV.filters["lesestand"] = lambda version: texts.diagnostics_note(version, every_state=True)


class Config:
    """What the operator chose at start: store, workspace (``areas`` opens another one), actor, and the start token. The start token
    opens one session once; the session has a token of its own, so the start address cannot be used
    again (for example from the shell history or the browser history)."""

    def __init__(self, store: str, workspace: str | None, actor: str, token: str, export_dir: str | None = None,
                 manage_releases: bool = False, order_dir: str | None = None,
                 model_settings: str | None = None, model_key: str | None = None,
                 dip_key: str | None = None, register_key: str | None = None):
        if not actor.strip():
            raise ValueError("the Redaktion needs the operator's name (--actor)")
        if len(token) < 32:
            raise ValueError("the start token must be long and random")
        self.store, self.workspace, self.actor, self.token = store, workspace, actor.strip(), token
        # Whether this Redaktion also manages research releases (C1.4): chosen by the operator at start
        # (``--manage-releases``). Only then is there a page that names other workspaces as possible targets of a release
        # („Fall wechseln“ names them as well, as the starter does: to open one, never to read it from here)
        # and lists every release of this workspace; the research view itself never does.
        self.manage_releases = bool(manage_releases)
        # Released exports go only into folders below this one, chosen at start (never a path from a form).
        self.export_dir = Path(export_dir).resolve() if export_dir else Path(store).resolve().parent / "exporte"
        # The tray of research orders for a Claude session (ADR-083), where ``lesung_cli`` looks for them too.
        self.order_dir = Path(order_dir).resolve() if order_dir else beside(store)
        # The model of the two buttons that ask one (``redaktion.asking``): its settings file, read anew for each order,
        # and the key as it was given at the start (never printed, in no page).
        self.model_settings = model_settings or os.environ.get("OI_MODEL_SETTINGS") \
            or str(Path.home() / ".config/open-intelligence/modell.conf")
        self.model_key = model_key
        self.dip_key = dip_key      # of the Bundestag's interface, for the page „Gesetze“; without one ``DIP_API_KEY`` counts
        self.register_key = register_key    # of the Lobbyregister, for the new documents of a case; else ``LOBBYREGISTER_API_KEY``
        self.remembered = Remembered()      # the releases that hold, for the pages that only show them (``shown_by``)
        self.session = secrets.token_urlsafe(32)
        self.started = False  # the start token was used

    @property
    def csrf(self) -> str:
        """The mark of a form: of this session **and** of the area that is open, so a form of a page opened before another
        area was chosen (``areas``) never changes anything in the new one."""
        return hmac.new(self.session.encode(), b"csrf\0" + (self.workspace or "").encode(), hashlib.sha256).hexdigest()


    @property
    def area_mark(self) -> str:
        """Names the open area to a page that fetches or links by the numbers of that area (``AREA``); no secret of a form."""
        return hmac.new(self.session.encode(), b"area\0" + (self.workspace or "").encode(), hashlib.sha256).hexdigest()[:16]


AREA = "bereich"        # in an address, and ``X-Bereich`` of a fetch: the area the page that asks belongs to
PAGE_SIZE = 50   # rows of a list of claims or exports on one page (as in the library, ``sources.PAGE_SIZE``)


def page_number(value) -> int:
    """The page an address asks for (``?seite=``): plain ASCII digits, else the first (never an error)."""
    return int(value) if isinstance(value, str) and re.fullmatch(r"[0-9]{1,9}", value) else 1


def _stores(config: Config, *, reference: bool = False, external: bool = False):
    """The scope context, case store and knowledge store of one request or job, built anew. ``reference``
    adds the permission to pass excerpts on (for preflight, export and the list of exports only); ``external`` the
    operator's consent to a model outside this machine (``redaktion.asking`` only, for one order).

    The knowledge store gains no text on the spot (``gain_text`` false; K3a, #198 4.9): a request or job that
    needs the text of an original reads its stored text version, and without one it ends with a message that
    names the job „Text gewinnen“ (``sources._start``), which alone makes text versions here."""
    ctx = cli_common.context(config.store, config.workspace)
    operations = set(READ_OPERATIONS) | ({Operation.REFERENCE} if reference else set()) \
        | ({Operation.EXTERNAL_PROCESS} if external else set())
    authority = cli_common.operator_authority(config.actor, operations)
    return ctx, CaseStore(ctx), KnowledgeStore(ctx, authority, gain_text=False)


def shown_by(request: Request) -> Remembered | None:
    """What a page that only shows may remember; None for a form, which decides or stores (``knowledge.remembered``)."""
    return request.app.state.config.remembered if request.method in ("GET", "HEAD") else None


def _secure(response: Response) -> Response:
    response.headers.update(SECURITY_HEADERS)
    return response


class Headers:
    """Sets ``SECURITY_HEADERS`` on every answer of the application (pure ASGI, around everything, ``_App``): also
    on the refusals of the host check, on 404 and 405, on static files and on the answer to an unexpected error
    (B-26)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def secured(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in SECURITY_HEADERS.items():
                    headers.setdefault(name, value)     # a handler's own stricter value (a PDF original) stays
            await send(message)
        return await self.app(scope, receive, secured)


class _App(Starlette):
    """Starlette with ``Headers`` outside its own error handling, so that its answer to an unexpected error (500)
    carries the protection headers too."""

    def build_middleware_stack(self):
        return Headers(super().build_middleware_stack())


# The key that marks a message as the Redaktion's own (``_back``, ``_message``): a text given in the address
# is not shown as a message of the program (B-26). New for every process, so nothing is stored.
_MESSAGE_KEY = secrets.token_bytes(32)


def _message_mark(message: str) -> str:
    return hmac.new(_MESSAGE_KEY, message.encode("utf-8", "surrogatepass"), hashlib.sha256).hexdigest()[:32]


def _message(request: Request) -> str:
    """The message of the address (``?ok=``), only if the Redaktion made it (``_back``); else nothing."""
    message, mark = request.query_params.get("ok", ""), request.query_params.get("z", "")
    return message if message and _same(mark, _message_mark(message)) else ""


def _same(given: str, expected: str) -> bool:
    """Constant-time comparison of a value from a request with a secret; any character, never an error."""
    return hmac.compare_digest(given.encode("utf-8", "surrogatepass"), expected.encode("utf-8", "surrogatepass"))


def _sessions(cookie: str) -> list[str]:
    """The well-formed sessions in the cookie; anything else in it is dropped."""
    return [part for part in cookie.split(".") if _SESSION.fullmatch(part)]


def _nav(path: str) -> list[dict]:
    items = []
    for label, href, extra in NAV:
        if href is None:
            items.append({"label": label, "href": None, "note": extra})
        else:
            active = path == "/" if href == "/" else any(path == p or path.startswith(p) for p in extra)
            items.append({"label": label, "href": href, "active": active})
    return items


def _protection(config) -> str | None:
    """The protection level of the Redaktion's workspace now (None: not set or unknown)."""
    try:
        return cli_common.context(config.store, config.workspace).protection
    except ScopeError:
        return None


def _page(request: Request, name: str, code: int = 200, **values) -> Response:
    config: Config = request.app.state.config
    values.setdefault("nav", _nav(request.url.path))
    values.setdefault("protection", _protection(config))
    values.setdefault("protection_levels", PROTECTION_LEVELS)
    values.setdefault("reasons", REASONS)
    html = _ENV.get_template(name).render(csrf=config.csrf, area_mark=config.area_mark, actor=config.actor, workspace=config.workspace or "öffentlich",
                                          style=pages.STYLE, message=_message(request), **values)
    return _secure(HTMLResponse(html, status_code=code))


def _error(request: Request, text: str, code: int = 400, *, back: str | None = None,
           kept: list | None = None, way: dict | None = None) -> Response:
    return _page(request, "error.html.j2", code=code, error=text, back=back, kept=kept or [], way=way)


# The original a message about a missing text version names (``KnowledgeStore._missing``), by its SHA-256.
_TEXT_MISSING = re.compile(r"no text version of original \w{12}.*?'knowledge text prepare ([0-9a-f]{64})\b")


def _way_to_text_job(request: Request, message: str) -> dict | None:
    """For a request that ended because a text version is not stored (K3a, #198 4.9): the address of the page
    of that document, where the job „Text gewinnen“ is started. The page is the one the library shows for these
    bytes (``library.of_sha``: the same gate as the page itself); None if the message is about nothing of the
    kind or the document has no page here. The address is built here from the stored retrieval id and given to
    the template as a value: nothing of the message becomes markup."""
    named = _TEXT_MISSING.search(message)
    if named is None:
        return None
    try:
        found = library.of_sha(_stores(request.app.state.config)[2], named.group(1))
    except (KnowledgeError, StoreError, ScopeError, OSError, sqlite3.Error):
        return None
    if found is None or not re.fullmatch(r"[0-9A-Za-z_-]+", found[1].retrieval_id):
        return None
    return {"href": f"/quelle/{found[1].retrieval_id}",
            "label": f"Zur Seite des Dokuments (dort „{TEXT_JOB}“ wählen)"}


# Free text a refused form carried, shown again on the error page so that nothing typed is lost.
KEPT_FIELDS = {"body": "Text", "text": "Text", "note": "Notiz oder Begründung", "quote": "Zitat",
               "purpose": "Zweck", "vorschrift": "Vorschrift", "frage": "Frage", "wunsch": "Wunsch",
               "worum": "Worum geht es?", "notiz": "Was fehlt noch?", "untertitel": "Untertitel", "leitfrage": "Leitfrage",
               "kurz": "Kurzform", "voll": "Vollständige Angabe"}


def _back_path(request: Request) -> str | None:
    """The page the request came from, if it is a page of this Redaktion (path only)."""
    referer = request.headers.get("referer") or ""
    parts = urlsplit(referer)
    if parts.netloc != request.url.netloc or not parts.path.startswith("/") or parts.path.startswith("//"):
        return None
    return parts.path


async def _refused(request: Request, text: str, code: int = 400, *, way: dict | None = None) -> Response:
    kept = []
    if request.method == "POST":
        try:
            form = await request.form()  # already read by the handler; Starlette keeps it
        except Exception:  # noqa: BLE001 - an unreadable form keeps nothing
            form = {}
        parts = {name: f"Text {int(name[5:]) + 1}" for name in form if re.fullmatch(r"text_[0-9]{1,4}", name)}
        for name, label in (KEPT_FIELDS | parts).items():      # text_0 …: the texts between locked quotes
            value = form.get(name)
            if isinstance(value, str) and value.strip():
                kept.append({"label": label, "value": value[:200_000]})
    return _error(request, text, code, back=_back_path(request), kept=kept, way=way)


async def _busy(request: Request, error: sqlite3.OperationalError) -> Response:
    """The answer to a database error a request or a job ended with. A busy database is reported by the state
    the call was left in (``data.sqlite_busy``, #198 4.11: nothing changed, stored with a later step failed, a
    deletion partly done, uncertain), with what a repetition of this request does where that differs
    (``messages.busy_text``); every other database error stays the error it is. Only when nothing was changed is
    the form shown again: the page that shows it says „Nichts wurde gespeichert“."""
    state = sqlite_busy.state(error)
    if state is None:
        raise error
    told = busy_text(request.scope.get(HANDLER, ""), state)
    if state == sqlite_busy.NOTHING:
        return await _refused(request, told, 503)
    return _error(request, told, 503, back=_back_path(request))


FORM = "open_intelligence.form"  # scope key of the form checked by the guard
HANDLER = "open_intelligence.handler"  # scope key of the name of the handler a request runs (``_busy``)


class Guard:
    """Session, origin and CSRF checks around the application (pure ASGI, so static files are covered)."""

    def __init__(self, app, config: Config):
        self.app, self.config = app, config

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        request = Request(scope, receive)
        token = request.query_params.get("token")
        if token is not None:
            if self.config.started or not _same(token, self.config.token):
                return await _secure(PlainTextResponse(
                    "Zugang verweigert: die Startadresse gilt nur einmal; Redaktion neu starten", 403))(
                    scope, receive, send)
            self.config.started = True  # one session per start
            response = RedirectResponse(request.url.path, status_code=303)
            others = [s for s in _sessions(request.cookies.get(COOKIE, "")) if s != self.config.session]
            kept = ".".join([*others[-(SESSIONS_KEPT - 1):], self.config.session])
            response.set_cookie(COOKIE, kept, httponly=True, samesite="strict", path="/")
            return await _secure(response)(scope, receive, send)
        if not any(_same(s, self.config.session) for s in _sessions(request.cookies.get(COOKIE, ""))):
            return await _secure(PlainTextResponse(
                "Zugang verweigert: die Redaktion mit der Adresse öffnen, die beim Start angezeigt wird", 403))(
                scope, receive, send)
        area = request.headers.get("x-bereich") or request.query_params.get(AREA)
        if area and not _same(area, self.config.area_mark):     # numbers and quotes of one area mean others in another
            return await _error(request, "Diese Seite gehört zu einem anderen Arbeitsbereich als dem, der jetzt geöffnet ist. Öffne "
                                "zuerst wieder ihren Bereich („Fall wechseln“).", 409)(scope, receive, send)
        if request.method not in ("GET", "HEAD"):
            own = f"{request.url.scheme}://{request.url.netloc}"
            origin = request.headers.get("origin") or ""
            referer = request.headers.get("referer") or ""
            if not (origin == own or (not origin and referer and
                                      f"{urlsplit(referer).scheme}://{urlsplit(referer).netloc}" == own)):
                return await _secure(PlainTextResponse("Anfrage von fremder Herkunft verweigert", 403))(
                    scope, receive, send)
            declared = request.headers.get("content-length", "")
            if declared.isdigit() and int(declared) > MAX_BODY_BYTES:
                return await _secure(PlainTextResponse("Anfrage zu groß", 413))(scope, receive, send)
            chunks, size = [], 0
            async for chunk in request.stream():
                size += len(chunk)
                if size > MAX_BODY_BYTES:  # also without (or with a false) Content-Length
                    return await _secure(PlainTextResponse("Anfrage zu groß", 413))(scope, receive, send)
                chunks.append(chunk)
            body = [b"".join(chunks)]
            del chunks

            async def replay():
                return {"type": "http.request", "body": body.pop() if body else b"", "more_body": False}
            try:
                form = await Request(scope, replay).form(max_fields=MAX_FORM_FIELDS, max_part_size=MAX_FIELD_BYTES)
            except Exception:  # noqa: BLE001 - any malformed body is refused, never a server error
                return await _secure(PlainTextResponse("Formular nicht lesbar", 400))(scope, receive, send)
            if not _same(str(form.get("csrf", "")), self.config.csrf):
                await form.close()
                return await _secure(PlainTextResponse(
                    "Formular ungültig (CSRF). Gespeichert wurde nichts. Hast du inzwischen einen anderen Arbeitsbereich geöffnet? "
                    "Dann gehört dieses Formular noch zum vorigen: gehe im Browser zurück, kopiere deinen Text und öffne den "
                    "Bereich wieder, zu dem er gehört.", 403))(scope, receive, send)
            # The handler gets this checked form (``_guarded``), not a second copy parsed from the body: an
            # upload is held once as the form's in-memory file, the raw body is already dropped.
            scope[FORM] = form
            try:
                return await self.app(scope, replay, send)
            finally:
                await form.close()
        return await self.app(scope, receive, send)


# -- pages ------------------------------------------------------------------------------------------

class _Number(IntegerConvertor):
    """A number in an address (``{id:nr}``: a claim, a text version, a passage, …): at most 12 digits, as every
    number of a form (``_number``). An address with a longer one names nothing stored here and is not found
    (404); Starlette's ``int`` would refuse more than 4,300 digits and SQLite a number above its largest INTEGER,
    both as a server error."""

    regex = "[0-9]{1,12}"


register_url_convertor("nr", _Number())


class InputError(ValueError):
    """A form field that is missing or not what it must be."""


def _number(form, name: str, *, required: bool = True) -> int | None:
    value = str(form.get(name, "") or "").strip()
    if not value:
        if required:
            raise InputError(f"{name} fehlt")
        return None
    if not value.isdigit() or len(value) > 12:
        raise InputError(f"{name} muss eine Zahl sein")
    return int(value)


def _guarded(handler):
    async def wrapped(request: Request):
        if FORM in request.scope:  # the form the guard read and checked (Starlette keeps it on the request)
            request._form = request.scope[FORM]
        request.scope[HANDLER] = handler.__name__
        try:
            with sqlite_busy.call():   # this request is one call: what it committed words a busy database (4.11)
                return await handler(request)
        except sqlite3.OperationalError as error:
            return await _busy(request, error)
        except (KnowledgeError, CaseError, source_text.OriginalError, ScopeError) as error:
            return await _refused(request, german(str(error)), way=_way_to_text_job(request, str(error)))
        except InputError as error:
            return await _refused(request, f"Eingabe ungültig: {error}")
        except ValueError as error:  # any other malformed input is the user's, not a server error
            return await _refused(request, f"Eingabe ungültig: {german(str(error))}")
        except StoreError as error:
            return await _refused(request, f"Speicher: {german(str(error))}", 500)
    wrapped.guarded = True
    return wrapped


@_guarded
async def overview(request: Request):
    from open_intelligence.knowledge.articles import Articles
    from open_intelligence.redaktion.planning import soon
    _, cases, knowledge = _stores(request.app.state.config, reference=True)     # whether a release still holds asks for it
    claims = knowledge.claims()
    statuses = knowledge.statuses([c["id"] for c in claims])   # one question for the list (#198 section 4.4)
    claims = [{**c, "status": statuses[c["id"]]} for c in claims]
    articles = Articles(knowledge, shown_by(request)).articles()
    return _page(request, "overview.html.j2", cases=cases.list(), articles=articles, due=soon(request.app.state.config, Articles(knowledge)),
                 counts={"claims": len(claims), "usable": sum(1 for c in claims if c["status"]["usable"]),
                         "open": sum(1 for c in claims if c["status"]["needs_decision"]),
                         "articles": len(articles),
                         # approved now: recorded as approved and the approval still holds (B-17)
                         "approved": sum(1 for a in articles if a["latest"] and a["latest"]["status"] == "approved"
                                         and a["latest"]["holds"])})


@_guarded
async def home(request: Request):
    ctx, cases, knowledge = _stores(request.app.state.config)
    rows = cases.list()
    counts = knowledge.claim_counts()   # the numbers alone: no claim is read for this page (K3a)
    earlier = cases.prior_law_counts()
    for row in rows:
        row["claims"] = counts.get(row["name"], 0)
        if count := earlier.get(row["name"]):       # kept as hints, shown as what they are (``Member.shown_role``)
            hints = row["members"].pop("hint", count) - count
            row["members"] |= {"recht": count, **({"hint": hints} if hints > 0 else {})}
    return _page(request, "cases.html.j2", cases=rows, label=ctx.label, other=counts.get("", 0))


def _documents(ctx, name: str) -> dict[str, dict]:
    try:
        return marks.documents(ctx, name)
    except CaseError:
        return {}


def _offered(ctx, name: str, authority) -> dict[str, dict]:
    """The documents of the case a picker offers: none whose original may not be shown here now."""
    try:
        return marks.offered_documents(ctx, name, authority=authority)
    except CaseError:
        return {}


@_guarded
async def case_page(request: Request):
    ctx, cases, knowledge = _stores(request.app.state.config)
    name = request.path_params["name"]
    case = cases.get(name)
    reviews = cases.reviews(name)
    keys = {(d["sha256"], d.get("json_pointer", "")): key for key, d in _documents(ctx, name).items()}
    listed_members = cases.members(name)
    # a member whose source has a newer stored version is named, never exchanged (cases.versions)
    # a member whose original may not be shown here now names nothing of it (label, note, link, SHA-256), nor a
    # newer version of it
    shown = cases.members_shown(name, authority=knowledge.authority, members=listed_members)
    newer = versions.newer_shown(cases, shown, authority=knowledge.authority)
    members = [{**s.as_dict(), "role": m.shown_role, "key": keys.get((m.sha256, m.pointer), ""), "method": m.found_by.method.value,
                "review": reviews.get(m.id), "state": member_state(m, reviews.get(m.id)),
                "newer": newer[m.id].as_dict() if m.id in newer else None, "mark": s.mark}
               for s in shown for m in (s.member,)]
    query = request.query_params.get("q", "").strip().lower()
    if query:   # a hidden member is not found by its label
        members = [m for m in members if m["label"] is not None and query in m["label"].lower()]
    # The claims of the case, one page of them: status, blocks and permissions are read for these rows only.
    listed = knowledge.claims_page(case=name, page=page_number(request.query_params.get("seite")), size=PAGE_SIZE)
    statuses = knowledge.statuses([c["id"] for c in listed["rows"]])
    claims = [{**c, "status": statuses[c["id"]]} for c in listed["rows"]]
    documents = _offered(ctx, name, knowledge.authority)
    return _page(request, "case.html.j2", case=case, members=members, claims=claims, kinds=CLAIM_KINDS, query=query,
                 claims_total=listed["total"], page=listed["page"], pages=listed["pages"],
                 address=f"/fall/{name}?" + (urlencode({"q": query}) + "&" if query else ""),
                 removals=cases.removals(name, authority=knowledge.authority), topics=knowledge.topics_of("case", name),
                 renderings=PERSON_RENDERINGS, rendering_names=RENDERING_NAMES, documents=documents,
                 fassungen=[(key, d) for key, d in documents.items() if key.startswith("T")],
                 newer_count=len(newer), releases=cases.released(name, knowledge.authority),
                 files_not_checked=FILES_NOT_CHECKED,
                 counts={state: sum(1 for m in members if m["state"] == state)
                        for state in ("confirmed", "proposed", "rejected")})


def _excerpt(text: str, start: int, end: int) -> dict:
    lo, hi = max(0, start - CONTEXT_CHARS), min(len(text), end + CONTEXT_CHARS)
    return {"before": ("…" if lo else "") + text[lo:start], "quote": text[start:end],
            "after": text[end:hi] + ("…" if hi < len(text) else "")}


def _shares(config: Config, knowledge, claim_id: int) -> list[dict]:
    """The shares of a claim with the label of each target workspace (C2.1)."""
    labels = {w.workspace_id: w.label for w in WorkspaceRegistry(config.store).list()[0]}
    return [{**share, "target_label": labels.get(share["target"], "nicht mehr vorhanden")}
            for share in knowledge.shares(claim_id)]


@_guarded
async def claim_page(request: Request):
    ctx, cases, knowledge = _stores(request.app.state.config)
    claim_id = int(request.path_params["id"])
    claim = knowledge.claim(claim_id)
    status = knowledge.status(claim_id)
    evidence = knowledge.evidence_view(claim_id, context_chars=CONTEXT_CHARS)
    documents = _offered(ctx, claim["case_name"], knowledge.authority) if claim["case_name"] else {}
    topics = knowledge.topics_of("claim", str(claim_id))
    assigned = {t["entry"]["id"] for t in topics}
    return _page(request, "claim.html.j2", claim=claim, status=status, evidence=evidence, kinds=CLAIM_KINDS,
                 topics=topics, contradictions=knowledge.contradictions(claim_id),
                 all_topics=[e for e in knowledge.entries() if e["kind"] == "thema" and not e["hidden"]
                             and e["id"] not in assigned],
                 renderings=PERSON_RENDERINGS, rendering_names=RENDERING_NAMES,
                 assessments=knowledge.assessments(claim_id), decisions=DECISIONS, documents=documents,
                 shares=_shares(request.app.state.config, knowledge, claim_id), private=ctx.is_private,
                 bases=knowledge.bases(claim_id) if ctx.is_private else [],
                 # the corrected versions that replace it now (a „korrigiert“ names one of these)
                 successors=[s for s in knowledge.claims(case=claim["case_name"], supersedes=claim_id)
                             if s["id"] in status["superseded_by"]],
                 ends=[{**end, "line": supersession_end_line(end)} for end in knowledge.supersession_ends(claim_id)],
                 end_reasons=END_REASON_NAMES,
                 passing_on_note=passing_on_note(REASONS, blocks.PASSING_ON_BARRED_BY),
                 supersede_warning=supersede_warning(claim_id))


@_guarded
async def text_page(request: Request):
    _, _, knowledge = _stores(request.app.state.config)
    version_id = int(request.path_params["id"])
    version = knowledge.text_version(version_id)
    text = knowledge.read_text(version_id)  # refuses a blocked, withdrawn or damaged text
    start, end = int(request.query_params.get("von", 0)), int(request.query_params.get("bis", 0))
    parts = _excerpt(text, start, end) if 0 <= start < end <= len(text) else None
    return _page(request, "text.html.j2", version=version, text=text if parts is None else None,
                 page_note=texts.page_note(texts.page_statistics(text, version["representation"])),
                 parts={"before": text[:start], "quote": text[start:end], "after": text[end:]} if parts else None)


# -- forms ------------------------------------------------------------------------------------------

def _back(path: str, message: str, place: str = "") -> Response:
    """``place``: the id of an element of the page to go to."""
    from urllib.parse import quote
    return _secure(RedirectResponse(f"{path}{'&' if '?' in path else '?'}ok={quote(message)}&z={_message_mark(message)}"
                                    + (f"#{place}" if place else ""), status_code=303))


@_guarded
async def assess(request: Request):
    config: Config = request.app.state.config
    _, _, knowledge = _stores(config)
    claim_id = int(request.path_params["id"])
    form = await request.form()
    # The knowledge store refuses a blocked or protected claim (C1.0e), as on the command line.
    knowledge.assess(claim_id, decision=str(form.get("decision", "")), note=str(form.get("note", "")),
                     actor=config.actor, state=_number(form, "state"),
                     replacement=_number(form, "replacement", required=False))
    return _back(f"/aussage/{claim_id}", "Prüfvermerk gespeichert")


@_guarded
async def add_claim(request: Request):
    config: Config = request.app.state.config
    ctx, _, knowledge = _stores(config)
    name = request.path_params["name"]
    form = await request.form()
    # The knowledge store refuses a claim without a rendering, as it does on the command line.
    supersedes = _number(form, "supersedes", required=False)
    claim = knowledge.add_claim(str(form.get("text", "")), kind=str(form.get("kind", "")), actor=config.actor,
                                rendering=str(form.get("rendering", "")), case=name, supersedes=supersedes)
    return _back(f"/aussage/{claim}", "Aussage angelegt; jetzt einen Beleg hinzufügen"
                 + (f". {superseded_now(supersedes, claim)}" if supersedes is not None else ""))


def _chosen_document(ctx, knowledge, case: str, form) -> tuple[str, str]:
    """The original a form names (SHA-256 and text field), bound to its number in the case: if the number
    names another document by now, nothing is done. Whether the original is a confirmed document of the
    case is the knowledge store's rule (checked here first for a clear answer, and again when it stores)."""
    try:
        chosen = json.loads(str(form.get("doc", "")))
        sha256, pointer, key = str(chosen["sha256"]), str(chosen.get("pointer", "")), str(chosen.get("key", ""))
    except (ValueError, KeyError, TypeError, AttributeError):
        raise InputError("Dokument fehlt oder ist nicht lesbar") from None
    knowledge.check_case_document(case, sha256, pointer)
    now = _documents(ctx, case).get(key)
    if key and (now is None or now["sha256"] != sha256 or now.get("json_pointer", "") != pointer):
        raise InputError(f"die Nummer {key} bezeichnet inzwischen ein anderes Dokument; Seite neu laden und "
                         "erneut wählen")
    return sha256, pointer


def _chosen_fassung(form) -> tuple[str, str, str]:
    """(key, SHA-256, Vorschrift) a history form names; the key is bound to its original by SHA-256."""
    try:
        chosen = json.loads(str(form.get("fassung", "")))
        key, sha256 = str(chosen["key"]), str(chosen["sha256"])
    except (ValueError, KeyError, TypeError, AttributeError):
        raise InputError("Fassung fehlt oder ist nicht lesbar") from None
    designation = str(form.get("vorschrift", "")).strip()
    if not designation:
        raise InputError("Vorschrift fehlt (z. B. „EStG § 10a“ oder „Artikel 1 § 5“)")
    return key, sha256, designation


@_guarded
async def add_verbatim(request: Request):
    """A verbatim claim from a quote: the system writes its text (source and quote); it needs no review of
    its wording (C1.0d)."""
    config: Config = request.app.state.config
    ctx, _, knowledge = _stores(config)
    name = request.path_params["name"]
    form = await request.form()
    sha256, pointer = _chosen_document(ctx, knowledge, name, form)
    kind = str(form.get("kind", "quellenaussage"))
    made = knowledge.add_verbatim_claim(sha256=sha256, pointer=pointer, quote=str(form.get("quote", "")),
                                        actor=config.actor, case=name, kind=kind)
    return _back(f"/aussage/{made['claim']}", "Wörtliche Aussage angelegt: Wortlaut technisch geprüft, keine "
                                              "Wortlautprüfung nötig")


@_guarded
async def add_verbatim_finding(request: Request):
    config: Config = request.app.state.config
    _, _, knowledge = _stores(config)
    name = request.path_params["name"]
    form = await request.form()
    key, sha256, designation = _chosen_fassung(form)
    try:
        made = knowledge.add_verbatim_finding(case=name, designation=designation, version=key, version_sha256=sha256,
                                              actor=config.actor)
    except FassungChanged:
        raise InputError(f"die Nummer {key} bezeichnet inzwischen ein anderes Dokument; Seite neu laden") from None
    return _back(f"/aussage/{made['claim']}", f"Wörtliche Aussage aus dem Verlauf angelegt: {made['finding']}")


@_guarded
async def original_page(request: Request):
    """A stored original, to read beside a claim: a PDF opens in the browser (the page is given in the
    address), every other kind is shown as plain text, never as a web page."""
    from open_intelligence.knowledge import library
    _, _, knowledge = _stores(request.app.state.config)
    try:
        # the library's gate first (one decision for list, page, search and the stored original), then the
        # knowledge store's own checks
        library.original(knowledge, request.path_params["rid"])
        retrieval, content = knowledge.read_original(request.path_params["rid"])
    except StoreError as error:
        if error.code in ("integrity_failed", "store_unavailable"):
            raise  # a damaged original, or protection data that cannot be read: a store error, shown as such
        if error.code == "blocked":
            raise InputError("der Text dieses Originals ist hier gesperrt; das Original wird nicht angezeigt") from None
        raise InputError("dieses Original ist hier nicht gespeichert oder nicht lesbar") from None
    pdf = (retrieval.content_type or "").lower().startswith("application/pdf") or content[:5] == b"%PDF-"
    if pdf:
        response = Response(content, media_type="application/pdf",
                            headers={"Content-Disposition": f'inline; filename="{retrieval.sha256[:12]}.pdf"'})
        _secure(response)
        # The browser's own PDF viewer needs to run; the original still cannot load anything from elsewhere.
        response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"
        return response
    return _secure(Response(_shown_text(retrieval, content), media_type="text/plain; charset=utf-8",
                            headers={"Content-Disposition": "inline"}))


def _shown_text(retrieval, content: bytes) -> bytes:
    """The original as UTF-8 for the page „Original“: decoded in the encoding its text version is gained in
    (HTML: the declared charset, ``detect_encoding``), JSON as UTF-8; other text as UTF-8, else in the charset
    its content type names, else as windows-1252. A ``charset=`` written inside a plain text is text, not a
    declaration. Only what the browser shows changes, never the stored bytes."""
    from open_intelligence.ai.document import detect_encoding
    from open_intelligence.documents.source_text import form_of
    form, _ = form_of(retrieval, content)
    if form == "json":
        encoding = "utf-8"
    elif form == "html":
        encoding = detect_encoding(content, retrieval.content_type)
    else:
        encoding = "cp1252"
        declared = re.search(r"charset=[\"']?([A-Za-z0-9._-]+)", retrieval.content_type or "", re.IGNORECASE)
        for name in ("utf-8", *((declared.group(1),) if declared else ())):
            try:
                content.decode(name)
            except (LookupError, UnicodeDecodeError):
                continue
            encoding = name.lower()
            break
    if encoding in ("utf-8", "utf8"):
        return content
    return content.decode(encoding, errors="replace").encode("utf-8", "surrogatepass")


@_guarded
async def add_evidence(request: Request):
    config: Config = request.app.state.config
    ctx, _, knowledge = _stores(config)
    claim_id = int(request.path_params["id"])
    claim = knowledge.changeable(claim_id)  # refused at once; the store checks again when it stores
    form = await request.form()
    # The choice names the original itself (SHA-256 and text field), not its position S1/T3. Whether the
    # claim may take evidence, and whether the original is a confirmed document of its case, the knowledge
    # store decides (C1.0e), as on the command line.
    sha256, pointer = _chosen_document(ctx, knowledge, claim["case_name"], form)
    added = knowledge.add_quote(claim_id, sha256=sha256, pointer=pointer, quote=str(form.get("quote", "")),
                                actor=config.actor, direction=str(form.get("direction", "supports")),
                                replaces=_number(form, "replaces", required=False))
    return _back(f"/aussage/{claim_id}", "Beleg gespeichert: Zitat " + state_name(added["status"]))


@_guarded
async def add_history(request: Request):
    """A finding of the case's Verlauf as evidence. The knowledge store computes the case itself and only
    then counts the reference as checked; the chosen Fassung is bound to its original by SHA-256, so a
    number that names another document in the computed result is refused and nothing is stored."""
    config: Config = request.app.state.config
    _, _, knowledge = _stores(config)
    claim_id = int(request.path_params["id"])
    form = await request.form()
    key, sha256, designation = _chosen_fassung(form)
    try:
        added = knowledge.add_history(claim_id, designation=designation, version=key, version_sha256=sha256,
                                      actor=config.actor, direction=str(form.get("direction", "supports")))
    except FassungChanged:
        raise InputError(f"die Nummer {key} bezeichnet inzwischen ein anderes Dokument; Seite neu laden") from None
    return _back(f"/aussage/{claim_id}", f"Verlaufsbefund als Beleg gespeichert: {added['finding']}")


@_guarded
async def end_supersession(request: Request):
    """A person's decision that a corrected version no longer replaces the claim it corrects
    (``KnowledgeStore.end_supersession``, as ``knowledge claim end-supersession``): explicit, with a reason of the
    fixed list. The rules (a pair of claim and corrected version, ended once, the claim not protected) are the
    store's."""
    config: Config = request.app.state.config
    _, _, knowledge = _stores(config)
    claim_id = int(request.path_params["id"])
    form = await request.form()
    if form.get("bestaetigt") != "ja":
        raise InputError("bitte ausdrücklich bestätigen, dass die Ersetzung beendet werden soll")
    successor = _number(form, "nachfolger")
    ended = knowledge.end_supersession(claim_id, successor, reason=str(form.get("grund", "")), actor=config.actor)
    return _back(f"/aussage/{claim_id}", supersession_ended(claim_id, successor, ended["state"]))


@_guarded
async def release_text(request: Request):
    """A person's decision that a hidden claim's own text repeats nothing of its withdrawn or blocked evidence
    (``KnowledgeStore.release_text``, as ``knowledge claim release``): explicit, with a reason."""
    config: Config = request.app.state.config
    _, _, knowledge = _stores(config)
    claim_id = int(request.path_params["id"])
    form = await request.form()
    if form.get("bestaetigt") != "ja":
        raise InputError("bitte ausdrücklich bestätigen, dass der Text nichts Geschütztes wiederholt")
    released = knowledge.release_text(claim_id, actor=config.actor, note=str(form.get("note", "")))
    kept = ", ".join(map(str, released["evidence"])) or "–"
    return _back(f"/aussage/{claim_id}", f"Text freigegeben (Belege {kept} bleiben zurückgezogen oder gesperrt)")


@_guarded
async def set_protection(request: Request):
    """The operator sets the workspace's protection level: only stricter, recorded in its manifest."""
    config: Config = request.app.state.config
    if not config.workspace:
        raise InputError("der öffentliche Bereich hat eine feste Schutzstufe")
    form = await request.form()
    level = str(form.get("level", ""))
    if level not in PROTECTION_LEVELS:
        raise InputError("unbekannte Schutzstufe")
    WorkspaceRegistry(config.store).set_protection(config.workspace, level, actor=config.actor)
    return _back("/", f"Schutzstufe: {PROTECTION_NAMES[level]}")


BLOCKABLE = ("claim", "evidence", "text_version", "history_ref")


@_guarded
async def block_item(request: Request):
    """Block, or block and delete, a claim, a piece of evidence, a text version (the source withdrawn) or
    a history reference, with a ground code. Deleting needs a second, explicit confirmation."""
    config: Config = request.app.state.config
    _, _, knowledge = _stores(config)
    form = await request.form()
    kind = str(form.get("kind", ""))
    if kind not in BLOCKABLE:
        raise InputError("unbekannte Art")
    target = _number(form, "id")
    claim = _number(form, "claim")
    reason = str(form.get("reason", ""))
    if reason not in REASONS:
        raise InputError("Grund fehlt")
    delete = form.get("delete") == "ja"
    if delete and form.get("confirm") != "ja":
        raise InputError("Löschen bitte ausdrücklich bestätigen; es lässt sich nicht rückgängig machen")
    result = knowledge.block(kind, target, reason=reason, actor=config.actor, delete=delete)
    again = result.get("claims") or []
    names = {"claim": f"Aussage A{target}", "evidence": f"Beleg {target}", "text_version": f"Textfassung {target}",
             "history_ref": f"Verlaufsreferenz {target}"}
    return _back(f"/aussage/{claim}", f"{names[kind]} {'gesperrt und gelöscht' if delete else 'gesperrt'} "
                 f"({REASONS[reason]})" + (f"; erneut zu prüfen: {', '.join(f'A{c}' for c in again)}" if again else "")
                 + f". {ways_text(result['ways'])}" + "".join(f" {note}" for note in deletion_notes(result)))


@_guarded
async def verify(request: Request):
    config: Config = request.app.state.config
    _, _, knowledge = _stores(config)
    claim_id = int(request.path_params["id"])
    outcomes = knowledge.verify(claim_id, actor=config.actor)
    failed = [o for o in outcomes if o["result"] != "ok"]
    return _back(f"/aussage/{claim_id}", f"Geprüfte Belege: {len(outcomes)}" + (f", davon nicht in Ordnung: {len(failed)}"
                                                                               if failed else ""))


def create_app(config: Config) -> Starlette:
    """The Redaktion for one store, workspace and operator."""
    from open_intelligence.redaktion.sources import routes as source_routes
    from open_intelligence.redaktion.topics import routes as topic_routes
    from open_intelligence.redaktion.research import routes as research_routes
    from open_intelligence.redaktion.sharing import routes as sharing_routes
    from open_intelligence.redaktion.collections import routes as collection_routes
    from open_intelligence.redaktion.actors import routes as actor_routes
    from open_intelligence.redaktion.areas import routes as area_routes
    from open_intelligence.redaktion.asking import Offers, routes as asking_routes
    from open_intelligence.redaktion.books import routes as book_routes
    from open_intelligence.redaktion.editor import routes as editor_routes
    from open_intelligence.redaktion.orders import routes as order_routes
    from open_intelligence.redaktion.news import routes as news_routes
    from open_intelligence.redaktion.planning import routes as planning_routes
    from open_intelligence.redaktion.writing import routes as writing_routes
    # Uploads stay in memory up to the limit, never in a temporary file outside the workspace (C1.0c).
    MultiPartParser.spool_max_size = MAX_BODY_BYTES
    routes = [Route("/", overview), Route("/faelle", home), Route("/fall/{name}", case_page), Route("/fall/{name}/aussage", add_claim, methods=["POST"]),
              Route("/aussage/{id:nr}", claim_page), Route("/aussage/{id:nr}/pruefen", assess, methods=["POST"]),
              Route("/aussage/{id:nr}/beleg", add_evidence, methods=["POST"]),
              Route("/aussage/{id:nr}/nachpruefen", verify, methods=["POST"]),
              Route("/sperren", block_item, methods=["POST"]),
              Route("/fall/{name}/woertlich", add_verbatim, methods=["POST"]),
              Route("/fall/{name}/verlaufsaussage", add_verbatim_finding, methods=["POST"]),
              Route("/original/{rid}", original_page), Route("/schutzstufe", set_protection, methods=["POST"]),
              Route("/aussage/{id:nr}/verlauf", add_history, methods=["POST"]),
              Route("/aussage/{id:nr}/freigeben", release_text, methods=["POST"]),
              Route("/aussage/{id:nr}/ersetzung-beenden", end_supersession, methods=["POST"]), *source_routes(),
              Route("/textfassung/{id:nr}", text_page), *writing_routes(), *topic_routes(), *research_routes(), *sharing_routes(), *collection_routes(), *order_routes(),
              *asking_routes(), *editor_routes(), *book_routes(), *actor_routes(), *planning_routes(), *news_routes(), *area_routes(),
              Mount("/skript", app=StaticFiles(directory=Path(__file__).parent / "skript"), name="skript"),
              Mount("/kern", app=StaticFiles(directory=pages.KERN_DIR), name="kern")]
    app = _App(routes=routes, middleware=[Middleware(TrustedHostMiddleware, allowed_hosts=list(HOSTS),
                                                     www_redirect=False),
                                          Middleware(Guard, config=config)])
    app.state.config = config
    app.state.jobs = Jobs()
    app.state.offers = Offers()
    return app
