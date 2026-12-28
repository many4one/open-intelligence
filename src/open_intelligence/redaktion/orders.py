"""The Redaktion, research orders (ADR-083, point 6): put a question into the tray for a Claude session, see how far
it is, read the result with its quotes from the stored originals, and go on writing in a flowing text whose quotes
stay locked (ADR-082).

Thin pages: what an order is, what may be shown of a result and how a flowing text is made from it is decided in
``knowledge.lesung_ablage`` and ``knowledge.lesung_ansicht``; saving a text in ``Articles``. No request to a model."""

from __future__ import annotations

import re

from markupsafe import Markup, escape
from starlette.requests import Request
from starlette.routing import Route

from open_intelligence.data import protection
from open_intelligence.data.original_store import StoreError
from open_intelligence.knowledge import flowtext
from open_intelligence.knowledge.articles import HIDDEN, Articles, quote_places
from open_intelligence.knowledge.flowown import PICTURE
from open_intelligence.knowledge.lesung import ReadingError
from open_intelligence.knowledge.lesung_ablage import MAX_QUESTION, STEPS, Orders
from open_intelligence.knowledge.lesung_ansicht import VIEWS, View
from open_intelligence.knowledge.lesung_bericht import LINKS, PLACE, bracketed
from open_intelligence.knowledge.store import KnowledgeError
from open_intelligence.redaktion.app import (PAGE_SIZE, Config, InputError, _back, _guarded, _number, _page, _refused,
                                             _stores, page_number)
from open_intelligence.redaktion.messages import german

STATES = {"abgelegt": "liegt im Briefkasten", **STEPS, "fertig": "fertig", "zurueckgezogen": "zurückgezogen"}
_LOCKED = re.compile(r"(?m)^[ \t]*>[ \t]*\[\[A(\d{1,12})\]\][ \t]*$")
_CLAIM = re.compile(r"\[\[A(\d{1,12})\]\]")
_LINK = re.compile(r"\[([^\[\]\n]+)\]\((https?://[^\s()<>\"]+)\)")      # the script of the editor reads it the same way


def _page_of(handler):
    """``_guarded``; what the reading refuses is said in its own German words."""
    async def answered(request: Request):
        try:
            return await handler(request)
        except ReadingError as error:
            return await _refused(request, german(str(error)))
    answered.__name__ = handler.__name__
    return _guarded(answered)


def _orders(request: Request, *, reference: bool = False):
    """``reference``: the authority a question needs to be compared with the wording of received shares."""
    config: Config = request.app.state.config
    ctx, cases, knowledge = _stores(config, reference=reference)
    return config, ctx, cases, knowledge, Orders(knowledge, config.order_dir)


# -- a text as HTML -----------------------------------------------------------------------------------

def _inline(text: str) -> Markup:
    safe = str(escape(text))
    safe = re.sub(r"\*\*\*(?=\S)(.+?)(?<=\S)\*\*\*", r"<strong><em>\1</em></strong>", safe)
    safe = re.sub(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", r"<strong>\1</strong>", safe)
    return Markup(re.sub(r"(?<![\w*])\*(?=\S)([^*]+?)(?<=\S)\*(?![\w*])", r"<em>\1</em>", safe))


def _table(lines: list[str], inline) -> Markup:
    rows = [[cell.strip() for cell in line.strip().strip("|").split("|")] for line in lines]
    head = len(rows) > 1 and all(re.fullmatch(r":?-+:?", cell) for cell in rows[1])
    out = [Markup("<tr>{}</tr>").format(Markup("").join(
        Markup("<th>{}</th>" if head and at == 0 else "<td>{}</td>").format(inline(cell)) for cell in row))
        for at, row in enumerate(rows) if not (head and at == 1)]
    return Markup('<div class="tabelle"><table>{}</table></div>').format(Markup("").join(out))


def as_html(text: str, inline=_inline) -> Markup:
    """The simple Markdown of a text (headings, lists, block quotes, tables, pictures of the folder beside the store,
    bold, italics) as HTML; everything else, tags included, is shown as the characters it is."""
    out, lines, kind, values = [], [], None, []

    def close():
        nonlocal lines, kind, values
        if lines:
            body = Markup("").join(Markup("<li>{}</li>").format(inline(line)) for line in lines) if kind == "list" \
                else Markup("").join(Markup('<li value="{}">{}</li>').format(value, inline(line))
                                     for value, line in zip(values, lines)) if kind == "numbers" else \
                Markup("<br>" if kind == "quote" else " ").join(inline(line) for line in lines)
            out.append(Markup({"list": "<ul>{}</ul>", "numbers": "<ol>{}</ol>",
                               "quote": "<blockquote>{}</blockquote>"}.get(kind, "<p>{}</p>")).format(body))
        lines, kind, values = [], None, []
    table: list[str] = []
    for line in [*text.split("\n"), ""]:
        if line.strip().startswith("|"):
            close()
            table.append(line)
            continue
        if table:
            out.append(_table(table, inline))
            table = []
        if picture := PICTURE.fullmatch(line.strip()):
            close()
            out.append(Markup('<figure class="bild"><img src="/bild/{}" alt="{}"></figure>').format(picture[2], picture[1]))
            continue
        heading = re.match(r"(#{1,6})\s+(.*)", line)
        if heading:
            close()
            level = min(len(heading[1]) + 1, 6)         # the page has its own first heading
            out.append(Markup(f"<h{level}>{{}}</h{level}>").format(inline(heading[2])))
            continue
        stripped = line.strip()
        now = None if not stripped else "list" if re.match(r"[-*] ", stripped) else \
            "numbers" if (number := re.match(r"(\d{1,9})[.)] ", stripped)) else \
            "quote" if stripped.startswith(">") else "text"
        if now == "numbers" and kind in ("text", "list") and int(number[1]) != 1:
            now = "text"        # "… am" / "25. Juni 2026 …" is one sentence, as the reader of the text takes it
        if now != kind and not (kind in ("list", "numbers") and now == "text"):
            close()
        if now:
            if now == "numbers":
                values.append(int(number[1]))
            kind = kind or now
            if now == "text" and kind in ("list", "numbers"):
                lines[-1] += " " + stripped
            else:
                lines.append(stripped[1:].strip() if now in ("list", "quote") else
                             stripped[number.end():].strip() if now == "numbers" else stripped)
    close()
    return Markup("\n").join(out)


# -- orders and results ---------------------------------------------------------------------------------

@_page_of
async def orders_page(request: Request):
    _, ctx, cases, _, orders = _orders(request)
    found, lost = orders.all()
    return _page(request, "orders.html.j2", orders=orders.shown(found), lost=lost, states=STATES, cases=cases.list(),
                 allowed=protection.allows(ctx.protection, protection.Endpoint.EXTERNAL), limit=MAX_QUESTION)


@_page_of
async def place_order(request: Request):
    config, _, _, _, orders = _orders(request, reference=True)
    form = await request.form()
    article = str(form.get("artikel", ""))
    order = orders.place(str(form.get("fall", "")), str(form.get("frage", "")), actor=config.actor, article=article)
    if article:
        return _back(f"/fliesstext/{article}", "Der Auftrag liegt im Briefkasten. Sage in der Claude-Sitzung: „Hol die "
                                               "Aufträge ab.“ Die neue Fassung erscheint danach hier.")
    return _back(f"/auftraege/{order}", "Auftrag abgelegt")


@_page_of
async def withdraw_order(request: Request):
    config, _, _, _, orders = _orders(request)
    orders.withdraw(request.path_params["id"], actor=config.actor)
    return _back("/auftraege", "Auftrag zurückgezogen")


def _shown_result(request: Request, orders: Orders, knowledge) -> View:
    number = request.query_params.get("ergebnis", "")
    return View(knowledge, orders.result(request.path_params["id"], page_number(number) if number else None))


@_page_of
async def order_page(request: Request):
    _, ctx, _, knowledge, orders = _orders(request)
    order = orders.shown([orders.get(request.path_params["id"])])[0]
    if not order["ergebnisse"]:
        return _page(request, "order.html.j2", order=order, states=STATES, view=None)
    view = _shown_result(request, orders, knowledge)
    params = request.query_params
    which = params.get("ansicht", "text")
    if which not in dict(VIEWS):
        raise InputError("diese Ansicht gibt es nicht")
    base, number = f"/auftraege/{order['id']}", view.result["nummer"]
    values = dict(order=order, states=STATES, view=view, views=VIEWS, which=which, number=number,
                  base=base, limits=as_html("\n".join(view.limits())), asked=orders.followups(order["id"]),
                  external=protection.allows(ctx.protection, protection.Endpoint.EXTERNAL))
    if which == "text" and order["artikel"]:
        return _page(request, "order.html.j2", blocks=[], **values)
    if which == "text":
        def inline(text: str) -> Markup:
            return Markup(LINKS.sub(lambda m: bracketed(m, lambda n: f'<a href="{base}/nr/{n}?ergebnis={number}">'
                                                                     f"Nr.&nbsp;{n}</a>"), str(_inline(text))))
        blocks = []
        for block in view.paragraphs():
            place = PLACE.fullmatch(block) if block is not None else None
            blocks.append({"hidden": block is None, "quote": view.row(view.by[int(place[1])]) if place else None,
                           "html": as_html(block, inline) if block is not None and not place else None})
        return _page(request, "order.html.j2", blocks=blocks, **values)
    chosen = {name: params.get(name, "") for name in ("thema", "wer", "gruppe")}
    entries = view.listed(which, theme=chosen["thema"], party=chosen["wer"], outcome=chosen["gruppe"])
    pages = max(1, -(-len(entries) // PAGE_SIZE))
    page = min(max(1, page_number(params.get("seite"))), pages)
    return _page(request, "order.html.j2", rows=[view.row(e) for e in entries[(page - 1) * PAGE_SIZE:page * PAGE_SIZE]],
                 total=len(entries), page=page, pages=pages, chosen=chosen, themes=view.themes(),
                 parties=view.parties(), outcomes=view.outcomes(), **values)


@_page_of
async def entry_page(request: Request):
    _, _, _, knowledge, orders = _orders(request)
    view = _shown_result(request, orders, knowledge)
    number = int(request.path_params["nr"])
    entry = view.by.get(number)
    if entry is None:       # one answer for a number that does not exist and one that may not be shown
        raise ReadingError("diesen Eintrag gibt es nicht, oder er ist gesperrt oder gerade nicht prüfbar")
    if entry["typ"] == "abgleich":
        entry = view.by[entry["position_nr"]]
    related = view.compared[entry["nr"]]["regelung_nrn"] if entry["nr"] in view.compared else \
        [c["position_nr"] for c in view.compared.values() if entry["nr"] in c["regelung_nrn"]]
    return _page(request, "order_entry.html.j2", row=view.row(entry), related=[view.row(view.by[n]) for n in related],
                 base=f"/auftraege/{request.path_params['id']}", number=view.result["nummer"])


@_page_of
async def take_text(request: Request):
    """Make a flowing text of the Lesefassung: a person's decision, from then on their own text."""
    config, _, _, knowledge, orders = _orders(request)
    form = await request.form()
    slug = str(form.get("slug", "")).strip()
    view = View(knowledge, orders.result(request.path_params["id"], _number(form, "ergebnis")))
    if view.result["auftrag"]["artikel"]:
        raise InputError("dieses Ergebnis gehört zu einem Artikel; übernimm es dort")
    left_out = view.to_flow(slug, actor=config.actor)
    return _back(f"/fliesstext/{slug}", "Text angelegt. Du kannst ihn jetzt bearbeiten."
                 + (f" {left_out} Absätze fehlen, weil sie sich auf Gesperrtes stützen." if left_out else ""))


@_page_of
async def choose_place(request: Request):
    """Where the quote of an entry goes: into which flowing text, and after which part of it."""
    _, _, _, knowledge, orders = _orders(request)
    view = _shown_result(request, orders, knowledge)
    entry = view.quoted(int(request.path_params["nr"]))
    store, chosen, version, places, why, waiting = Articles(knowledge), None, None, [], None, False
    texts = store.flowing()
    if texts:
        chosen = request.query_params.get("text") or texts[0]["slug"]
        if chosen not in {t["slug"] for t in texts}:
            raise InputError("diesen Text gibt es nicht, oder er ist kein Fließtext")
        try:
            version, body = view.open_text(chosen)
        except (KnowledgeError, ReadingError) as error:
            why = german(str(error))
        else:
            waiting = bool(store.open_drafts(chosen))
            found = quote_places(body)
            wording = _quotes(store, [c for p in found for c in p["claims"]])
            for p in found:
                said = _CLAIM.sub(lambda m: wording[int(m[1])]["text"] or HIDDEN, p["text"]).replace("**", "")
                places.append({"position": p["position"], "kind": p["kind"],
                               "text": said if len(said) <= 110 else f"{said[:55].rstrip()} … {said[-50:].lstrip()}"})
    return _page(request, "take_quote.html.j2", row=view.row(entry), texts=texts, chosen=chosen, version=version,
                 title=next((t["title"] for t in texts if t["slug"] == chosen), None), why=why, waiting=waiting,
                 places=places, hidden=HIDDEN, base=f"/auftraege/{request.path_params['id']}",
                 number=view.result["nummer"])


@_page_of
async def take_quote(request: Request):
    config, _, _, knowledge, orders = _orders(request)
    form = await request.form()
    slug = str(form.get("text", ""))
    view = View(knowledge, orders.result(request.path_params["id"], _number(form, "ergebnis")))
    before = view.into_text(int(request.path_params["nr"]), slug, _number(form, "stelle"), actor=config.actor,
                            basis=_number(form, "basis_version"))
    return _back(f"/fliesstext/{slug}", "Zitat eingefügt. Die bisherige Fassung steht unter „Frühere Fassungen“.",
                 f"zitat-{len(_parts(before)[1])}")


# -- a flowing text ---------------------------------------------------------------------------------------

def _flow(request: Request) -> tuple[Config, Articles, dict, str]:
    """The latest version of a flowing text and its body as it may be shown now, without the fields for search engines:
    these are ``version["seo"]``."""
    config: Config = request.app.state.config
    articles = Articles(_stores(config)[2])
    slug = request.path_params["slug"]
    version, _, body = articles.editable(slug)
    if version is None or flowtext.form_of(version["parser"]) is None:
        raise InputError("dieser Artikel ist kein Fließtext")
    body, seo = flowtext.split_seo(body)
    return config, articles, {**version, "seo": seo}, body


def _parts(body: str) -> tuple[list[str], list[int]]:
    """(the texts between the locked quotes, the claims of these quotes): always one text more than quotes."""
    pieces = _LOCKED.split(body)
    return [piece.strip("\n") for piece in pieces[::2]], [int(number) for number in pieces[1::2]]


def _whole(texts: list[str], quotes: list[int | None]) -> str:
    """The body of these parts; a quote that is None was taken out."""
    out = [texts[0]]
    for number, text in zip(quotes, texts[1:]):
        out += [f"> [[A{number}]]" if number is not None else "", text]
    return "\n\n".join(part for part in out if part.strip()) + "\n"


def _quotes(articles: Articles, claims: list[int]) -> dict[int, dict]:
    """Per claim its wording as it may be shown now, and whether it still can be used."""
    found, hidden = {}, articles._hidden_texts(record=False)
    for claim in dict.fromkeys(claims):
        try:
            text, usable = articles.k.claim(claim)["text"], articles.k.status(claim)["usable"]
            if text is not None and articles.claim_repeats_hidden(claim, text, hidden):
                text = None     # hidden through another claim, or in the public area
        except (KnowledgeError, StoreError):
            text = None
        usable = text is not None and usable
        found[claim] = {"claim": claim, "text": text, "usable": usable}
    return found


def _with_claims(text: str) -> Markup:
    """A claim named inside a sentence leads to it; a quote stands on a line of its own. A web address with words
    (``[Wörter](https://…)``) is a link."""
    return Markup("").join(
        Markup('<sup><a href="{}" rel="noreferrer noopener" target="_blank">{}</a></sup>' if words.isdigit() else
               '<a href="{}" rel="noreferrer noopener" target="_blank">{}</a>').format(address, _inline(words))
        if address else Markup(_CLAIM.sub(r'<a href="/aussage/\1">A\1</a>', str(_inline(words))))
        for words, address in _linked(text)).replace("</sup><sup>", Markup('</sup><sup class="auch">'))


def _linked(text: str) -> list[tuple[str, str | None]]:
    """``text`` in pieces: (words, the address they lead to or None)."""
    found, at = [], 0
    for link in _LINK.finditer(text):
        found += [(text[at:link.start()], None), (link[1], link[2])]
        at = link.end()
    return [piece for piece in [*found, (text[at:], None)] if piece[0]]


@_page_of
async def flow_page(request: Request):
    """The article: finished to read, and to write in at once. ``ansicht``: ``lesen`` (nothing around it) or ``druck``."""
    from open_intelligence.redaktion.editor import edit_page, printed       # it imports this module
    _, articles, version, body = _flow(request)
    texts, quotes = _parts(body)
    which = request.query_params.get("ansicht")
    if which not in ("lesen", "druck"):
        return edit_page(request, articles, version, texts, quotes)
    shown = _quotes(articles, quotes)
    texts[0] = re.sub(r"\A\s*#[ \t][^\n]*\n?", "", texts[0])     # the title is the heading of the page
    if which == "druck":
        return printed(request, articles, version, texts, [shown[q] for q in quotes])
    return _page(request, "flow.html.j2", version=version, slug=request.path_params["slug"],
                 parts=[as_html(text, _with_claims) for text in texts], quotes=[shown[q] for q in quotes], hidden=HIDDEN,
                 opinion=flowtext.opinion_line(flowtext.form_of(version["parser"])))


@_page_of
async def flow_save(request: Request):
    """The texts come from the form, the quotes between them from the stored version: a form cannot change one. A new
    quote stands in a text as ``> [[A12]]`` and is checked like every other when the version is saved. What is refused
    comes back in the editor as it was typed."""
    config, articles, version, body = _flow(request)
    form = await request.form()
    basis, slug = _number(form, "basis_version"), request.path_params["slug"]
    texts, quotes = _parts(body)
    if basis != version["number"] or str(form.get("zitate", "")) != ",".join(map(str, quotes)):
        raise InputError("der Text wurde inzwischen geändert oder ein Zitat gesperrt; Seite neu laden")
    typed = [str(form.get(f"text_{i}", "")).replace("\r\n", "\n").strip("\n") for i in range(len(texts))]
    kept = [None if form.get(f"weg_{i}") == "ja" else number for i, number in enumerate(quotes)]
    before = flowtext.form_of(version["parser"])
    kind = str(form.get("form") or before)
    if kind not in flowtext.FORMS:
        raise InputError("diese Form gibt es nicht")
    back = f"/fliesstext/{slug}"
    seo = {name: " ".join(str(form.get(f"seo_{name}", version["seo"].get(name, ""))).split()) for name in flowtext.SEO_FIELDS}
    if typed == texts and kept == quotes and kind == before and {k: v for k, v in seo.items() if v} == version["seo"]:
        return _back(back, "Es gab nichts zu speichern.")
    try:
        saved = articles.save(slug, flowtext.with_seo(_whole(typed, kept), seo), actor=config.actor, basis=basis, flow=kind)
    except KnowledgeError as error:
        from open_intelligence.redaktion.editor import edit_page
        now, _, body = articles.editable(slug)
        if now["number"] != basis or _parts(flowtext.split_seo(body)[0])[1] != quotes:
            raise       # nothing typed here can be saved on this basis any more
        return edit_page(request, articles, {**now, "seo": seo}, typed, quotes, form=kind, refused=german(str(error)),
                         out={i for i, number in enumerate(kept) if number is None})
    return _back(back, f"Gespeichert als Fassung {saved['number']}.")


def routes() -> list[Route]:
    return [Route("/auftraege", orders_page), Route("/auftraege", place_order, methods=["POST"]),
            Route("/auftraege/{id}", order_page), Route("/auftraege/{id}/nr/{nr:nr}", entry_page),
            Route("/auftraege/{id}/nr/{nr:nr}/uebernehmen", choose_place),
            Route("/auftraege/{id}/nr/{nr:nr}/uebernehmen", take_quote, methods=["POST"]),
            Route("/auftraege/{id}/zurueckziehen", withdraw_order, methods=["POST"]),
            Route("/auftraege/{id}/text", take_text, methods=["POST"]),
            Route("/fliesstext/{slug}", flow_page),
            Route("/fliesstext/{slug}/speichern", flow_save, methods=["POST"])]
