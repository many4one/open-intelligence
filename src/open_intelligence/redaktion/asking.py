"""The Redaktion, the two buttons that ask a model (ADR-083, step 5): „Kurz nachfragen“ about a result, „Anderer Stil“
for a flowing text.

Nothing is sent by the first form: it answers with a page that says to whom what would go and what it can cost at most.
Only the button there sends, once: the offer is taken out when it is used, and what it holds never comes from
the second form. That click is the operator's consent for this one order (EXTERNAL_PROCESS) and names its upper limit.

Thin pages: what may go, the cost rule, the answer and its keeping are decided in ``knowledge.flowroles``,
``knowledge.lesung_frage`` and the guard of the model adapter.

**The key** is given to this program at its start (a pipe from the starter, ``redaktion.cli._key``), held in memory and
handed to the Anthropic API at its one address only; it is in no environment, no argument, no page and no file."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
import math
from pathlib import Path
import re
import secrets
import threading
import time

from starlette.requests import Request
from starlette.routing import Route

from open_intelligence.ai.model import ModelConfig, ModelError
from open_intelligence.data.original_store import StoreError
from open_intelligence.knowledge import flowown, flowroles, flowtext, lesung_frage
from open_intelligence.knowledge.articles import HIDDEN, Articles
from open_intelligence.knowledge.flowown import own_places
from open_intelligence.knowledge.lesung import ReadingError
from open_intelligence.knowledge.lesung_ablage import Orders
from open_intelligence.knowledge.lesung_ansicht import View
from open_intelligence.knowledge.store import KnowledgeError
from open_intelligence.redaktion.app import (Config, InputError, _back, _number, _page, _stores)
from open_intelligence.redaktion.messages import FLOW_COST_NOT_REPORTED, flow_cost_line, german
from open_intelligence.redaktion.orders import _flow, _page_of, _parts, _quotes, _with_notes, as_html, noted_of

KEY_PROVIDER, KEY_ADDRESS = "anthropic", "https://api.anthropic.com/v1"
SETTINGS = ("OI_MODEL", "OI_MODEL_BASE_URL", "OI_MODEL_PROVIDER", "OI_MODEL_PRICE_INPUT_PER_MTOK",
            "OI_MODEL_PRICE_OUTPUT_PER_MTOK", "OI_MODEL_MAX_OUTPUT_TOKENS", "OI_MODEL_TIMEOUT")
# What an answer may use at most, the model's thinking included, and how long it may take: not sent again after that.
OUTPUT_TOKENS = {"nachfrage": 6_000, "stil": 32_000}
SECONDS = {"nachfrage": 180.0, "stil": 600.0}
OFFER_SECONDS = 1800
FORM_NAMES = {"bericht": "Bericht", "analyse": "Analyse", "kurzfassung": "Kurzfassung", "feature": "Feature",
              "reportage": "Reportage", "portraet": "Porträt", "feuilleton": "Feuilleton", "essay": "Essay",
              "kommentar": "Kommentar", "kolumne": "Kolumne", "glosse": "Glosse"}


# -- the model ------------------------------------------------------------------------------------------------------

def model_config(config: Config, kind: str) -> ModelConfig:
    """The model of the settings file ``scripts/claude-schluessel.sh`` writes, with the limits of ``kind``. Read line by
    line, never the environment of this process; the key only for the one address it belongs to."""
    path = Path(config.model_settings)
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        raise InputError("das Modell ist noch nicht eingerichtet; rufe zuerst scripts/claude-schluessel.sh auf") from None
    values = {}
    for number, line in enumerate(lines, 1):
        if not line or line.startswith("#"):
            continue
        name, equals, value = line.partition("=")
        if not equals or name not in SETTINGS:      # the line is not repeated: it could be something secret
            raise InputError(f"Zeile {number} der Einstellungen des Modells ist keine bekannte Einstellung")
        if name not in ("OI_MODEL_MAX_OUTPUT_TOKENS", "OI_MODEL_TIMEOUT"):      # set per button, below
            values[name] = value
    if re.match(r"(?i)sk-", values.get("OI_MODEL", "")):
        raise InputError("als Name des Modells steht dort etwas, das wie ein Schlüssel aussieht; rufe "
                         "scripts/claude-schluessel.sh auf und trage den Namen des Modells ein")
    if (values.get("OI_MODEL_PROVIDER"), values.get("OI_MODEL_BASE_URL")) == (KEY_PROVIDER, KEY_ADDRESS) \
            and config.model_key:
        values["OI_MODEL_API_KEY"] = config.model_key
    try:
        made = ModelConfig.from_env(env=values)
        return replace(made, max_output_tokens=OUTPUT_TOKENS[kind], timeout=SECONDS[kind])
    except ModelError as error:
        said = german(str(error))
        if said == str(error):          # a sentence of the adapter nobody worded for this page
            said = "eine Angabe stimmt nicht (Name, Adresse oder Preise)"
        raise InputError(f"das Modell ist nicht eingerichtet: {said}. Rufe scripts/claude-schluessel.sh auf und trage "
                         "die Angaben neu ein") from None


# -- offers ---------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Offer:
    kind: str               # "nachfrage" or "stil"
    target: str             # the order, or the short name of the text
    number: int             # the result, or the version the estimate was made for
    text: str               # the question, or the wish
    form: str
    model: tuple            # (provider, address, name): the recipient the page named
    limit_usd: float | None
    back: str
    id: str = field(default_factory=lambda: secrets.token_urlsafe(16))
    made: float = field(default_factory=time.monotonic)


class Offers:
    """What was estimated and not sent yet, in this process only. Each is used once."""

    def __init__(self):
        self._offers: dict[str, Offer] = {}
        self._lock = threading.Lock()

    def put(self, offer: Offer) -> str:
        with self._lock:
            self._offers = {k: o for k, o in list(self._offers.items())[-50:] if self._fresh(o)}
            self._offers[offer.id] = offer
        return offer.id

    def look(self, key: str) -> Offer:
        return self._found(lambda: self._offers.get(key))

    def take(self, key: str) -> Offer:
        """The offer, for good: it cannot be sent a second time."""
        return self._found(lambda: self._offers.pop(key, None))

    def _found(self, get) -> Offer:
        with self._lock:
            offer = get()
        if offer is None or not self._fresh(offer):
            raise InputError("dieses Angebot ist abgelaufen oder wurde schon gesendet; lass die Kosten neu schätzen")
        return offer

    @staticmethod
    def _fresh(offer: Offer) -> bool:
        return time.monotonic() - offer.made < OFFER_SECONDS


def _recipient(model: ModelConfig) -> tuple:
    return model.provider, model.base_url, model.model


def _limit(usd_max: float) -> float:
    """The bound to the next cent, never below it."""
    limit = math.ceil(round(usd_max * 100, 6)) / 100
    return limit if limit >= usd_max else round(limit + 0.01, 2)


def _run(config: Config, offer_kind: str, target: str, number: int | None, text: str, form: str, model: ModelConfig, *,
         limit_usd=None, estimate_only: bool = False) -> dict:
    """The one call of both buttons, estimate and order alike, on stores of its own (a job runs in a thread)."""
    knowledge = _stores(config, reference=True, external=True)[2]
    if offer_kind == "stil":
        return flowroles.restyle(Articles(knowledge), target, model, actor=config.actor, form=form, instruction=text,
                                 basis=number, limit_usd=limit_usd, estimate_only=estimate_only)
    return lesung_frage.ask(Orders(knowledge, config.order_dir), target, text, model, actor=config.actor, number=number,
                            limit_usd=limit_usd, estimate_only=estimate_only)


def _offer(request: Request, kind: str, target: str, number: int | None, text: str, form: str, back: str):
    config: Config = request.app.state.config
    model = model_config(config, kind)
    made = _run(config, kind, target, number, text, form, model, estimate_only=True)
    estimate, local = made["estimate"], made["endpoint"] == "local"
    if not local and estimate["usd_max"] is None:
        raise InputError(german(made["refusal"]))
    limit = None if local else _limit(estimate["usd_max"])
    offer = Offer(kind, target, made.get("number", made.get("version")), text, form, _recipient(model), limit, back)
    return _page(request, "asking_offer.html.j2", offer=request.app.state.offers.put(offer), kind=kind, made=made,
                 text=text, form_name=FORM_NAMES.get(form, ""), limit=limit, back=back, minutes=OFFER_SECONDS // 60,
                 one=None if local else _limit(estimate["request_usd_max"]),
                 key=model.provider != KEY_PROVIDER or bool(model.api_key))


@_page_of
async def offer_question(request: Request):
    form, order = await request.form(), request.path_params["id"]
    number = _number(form, "ergebnis")
    return _offer(request, "nachfrage", order, number, str(form.get("frage", "")), "",
                  f"/auftraege/{order}?ergebnis={number}")


@_page_of
async def offer_article_question(request: Request):
    """``offer_question`` for the form beside an article, where the finished order to ask is chosen in the form."""
    _flow(request)          # a text that does not exist is said so before anything is estimated
    form = await request.form()
    return _offer(request, "nachfrage", str(form.get("auftrag", "")), None, str(form.get("frage", "")), "",
                  f"/fliesstext/{request.path_params['slug']}")


@_page_of
async def offer_style(request: Request):
    form, slug = await request.form(), request.path_params["slug"]
    style = str(form.get("form", ""))
    if style not in FORM_NAMES:
        raise InputError("bitte eine Form wählen")
    return _offer(request, "stil", slug, _number(form, "basis_version"), str(form.get("wunsch", "")).replace("\r\n", "\n").strip(), style,
                  f"/fliesstext/{slug}")


@_page_of
async def send(request: Request):
    """The consent of a person for one order, and its upper limit: both stand on the button."""
    config: Config = request.app.state.config
    jobs, key = request.app.state.jobs, str((await request.form()).get("angebot", ""))
    offer = request.app.state.offers.look(key)          # a refusal here leaves it as it is
    slug = f"{offer.kind}:{offer.target}"
    if jobs.running(slug) is not None:
        raise InputError("hierfür läuft schon ein Auftrag an das Modell; bitte warten")
    model = model_config(config, offer.kind)
    if _recipient(model) != offer.model:
        raise InputError("das eingerichtete Modell oder seine Adresse ist inzwischen eine andere; lass die Kosten neu schätzen")

    def work(progress):
        return _run(config, offer.kind, offer.target, offer.number, offer.text, offer.form, model,
                    limit_usd=offer.limit_usd)
    request.app.state.offers.take(key)
    try:
        job = jobs.start(offer.kind, slug, offer.back, offer.number, work)
    except RuntimeError as error:
        raise InputError(str(error)) from None
    return _back(f"/modell/{job.id}", "")


def _cost(tokens: dict, cost_usd, endpoint: str | None, unanswered: int = 0, estimate: dict | None = None) -> str:
    """What an order counted and cost. A model on this machine costs nothing, whatever prices are set."""
    if endpoint == "local":
        return "Das Modell lief auf diesem Rechner. Es entstanden keine Kosten."
    said = flow_cost_line(tokens, cost_usd, estimate) if tokens.get("input") is not None else FLOW_COST_NOT_REPORTED
    if unanswered:
        said += f" {unanswered} Anfrage(n) blieben ohne Antwort und können zusätzlich berechnet worden sein."
    return said


def _spent(error) -> str:
    """What a failed order cost, as far as it is known; nothing if nothing was sent."""
    sent = error.sent if isinstance(error, lesung_frage.QuestionError) else \
        isinstance(error, flowroles.FlowRunError) and error.kind != "not_sent"
    return " " + _cost(error.tokens, error.cost_usd, error.endpoint, error.unanswered) if sent else ""


@_page_of
async def job_page(request: Request):
    job = request.app.state.jobs.get(request.path_params["id"])
    if job is None or job.kind not in OUTPUT_TOKENS:
        raise InputError("dieser Auftrag ist nicht bekannt (vielleicht wurde die Redaktion neu gestartet)")
    if job.running:
        return _page(request, "asking_job.html.j2", job=job)
    if job.error is not None:
        if isinstance(job.error, (KnowledgeError, ReadingError)):
            return _page(request, "error.html.j2", code=400, back=job.purpose, kept=[],
                         error=german(str(job.error)) + _spent(job.error))
        raise job.error
    done, target = job.result, job.slug.partition(":")[2]
    said = _cost(done["tokens"], done["cost_usd"], done["endpoint"], done["unanswered"], done["estimate"])
    if job.kind == "stil":
        return _back(f"/fliesstext/{target}/fassung/{done['proposals'][0]}", said)
    beside = re.fullmatch(r"/fliesstext/([^/?#]+)", job.purpose)
    return _back(f"/auftraege/{target}/nachfrage/{done['nachfrage']}" + (f"?text={beside[1]}" if beside else ""), said)


# -- the answers ------------------------------------------------------------------------------------------------------

@_page_of
async def answer_page(request: Request):
    config: Config = request.app.state.config
    orders = Orders(_stores(config)[2], config.order_dir)
    order = request.path_params["id"]
    kept = lesung_frage.shown(orders, order, int(request.path_params["nr"]),
                              lambda number: View(orders.k, orders.result(order, number)))
    view = kept["view"]
    parts = [None if p is None else {"text": p["text"], "nr": p["nr"], "rows": [view.row(view.by[n]) for n in p["nr"]]}
             for p in kept["antwort"]]
    text = request.query_params.get("text", "")
    if text and not Articles(orders.k).flow_form(text):
        raise InputError("dieser Artikel ist kein Fließtext")
    return _page(request, "asking_answer.html.j2", kept=kept, parts=parts, text=text, base=f"/auftraege/{order}",
                 cost=_cost(kept["token"], kept["kosten_usd"], kept.get("ort"), kept["unbeantwortet"]), hidden=HIDDEN)


def _rewrite(articles: Articles, slug: str, number: int) -> tuple[dict, dict | None]:
    """The proposal ``number`` of a text if it is the whole text anew, and what it holds (None while hidden)."""
    row = next((p for p in articles.proposals(slug) if p["id"] == number), None)
    if row is None or not row["rewrite"]:
        raise InputError("diese neue Fassung gibt es nicht")
    return row, flowtext.decode_rewrite(row["text"])


@_page_of
async def rewrite_page(request: Request):
    _, articles, version, _ = _flow(request)
    slug = request.path_params["slug"]
    row, found = _rewrite(articles, slug, int(request.path_params["nr"]))
    run = articles.k.model_run(row["model_run"])
    spent = flowroles.run_cost(articles, row["model_run"])
    values = dict(row=row, slug=slug, version=version, hidden=HIDDEN, found=None, cost=_cost(
        spent["tokens"], spent["cost_usd"], "external" if run["external"] else "local"))
    if found:
        body = flowown.without_quotes(found["body"])
        texts, quotes = _parts(body)
        inline, numbered = _with_notes(slug, {"noted": noted_of(found["body"])}, body, row["id"])
        before = articles.shown(slug, row["number"])[0]["body"]
        changed = flowtext.compare_rewrite(*map(flowown.without_quotes, (before, found["body"]))) if before is not None else None
        shown = _quotes(articles, quotes + (changed["left_out"] if changed else []))
        if changed is not None:
            changed = {**changed, "notes": flowtext.notes_left_out(before, found["body"])}
        own = own_places(before, articles.own_text(slug, row["number"])) if before is not None else []
        values.update(found=found, own=len(own), form_name=FORM_NAMES[found["form"]], changed=changed,
                      opinion=flowtext.opinion_line(found["form"]),
                      parts=[as_html(text, inline, numbered) for text in texts], quotes=[shown[q] for q in quotes],
                      left_out=[shown[q] for q in changed["left_out"]] if changed else [])
    return _page(request, "asking_rewrite.html.j2", **values)


@_page_of
async def decide_rewrite(request: Request):
    config, articles, _, _ = _flow(request)
    slug, number = request.path_params["slug"], int(request.path_params["nr"])
    decision = request.path_params["decision"]
    if decision not in ("uebernehmen", "verwerfen"):
        raise InputError("unbekannte Entscheidung")
    _rewrite(articles, slug, number)
    articles.decide(number, adopt=decision == "uebernehmen", actor=config.actor,
                    basis=_number(await request.form(), "basis_version"))
    return _back(f"/fliesstext/{slug}", "Neue Fassung übernommen. Die bisherige steht unter „Frühere Fassungen“."
                 if decision == "uebernehmen" else "Neue Fassung verworfen. Der Text bleibt, wie er ist.")


def routes() -> list[Route]:
    return [Route("/auftraege/{id}/nachfrage", offer_question, methods=["POST"]),
            Route("/auftraege/{id}/nachfrage/{nr:nr}", answer_page),
            Route("/fliesstext/{slug}/nachfrage", offer_article_question, methods=["POST"]),
            Route("/fliesstext/{slug}/stil", offer_style, methods=["POST"]),
            Route("/fliesstext/{slug}/fassung/{nr:nr}", rewrite_page),
            Route("/fliesstext/{slug}/fassung/{nr:nr}/{decision}", decide_rewrite, methods=["POST"]),
            Route("/modell/senden", send, methods=["POST"]), Route("/modell/{id}", job_page)]
