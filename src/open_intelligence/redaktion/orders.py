"""The Redaktion, research orders (ADR-083, point 6): put a question into the tray for a Claude session, see how far
it is, read the result with its quotes from the stored originals, and go on writing in a flowing text whose quotes
stay locked (ADR-082).

Thin pages: what an order is, what may be shown of a result and how a flowing text is made from it is decided in
``knowledge.lesung_ablage`` and ``knowledge.lesung_ansicht``; saving a text in ``Articles``. No request to a model."""

from __future__ import annotations

from collections import Counter
import re

from markupsafe import Markup, escape
from starlette.requests import Request
from starlette.routing import Route

from open_intelligence.data import protection
from open_intelligence.data.original_store import StoreError
from open_intelligence.knowledge import flowblocks, flowown, flowtext
from open_intelligence.knowledge.articles import FLOW_DRAFT_STATUSES, HIDDEN, Articles, quote_places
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
    safe = str(escape(flowblocks.emphasis(text)))
    for sign, tag in ((flowblocks.BOLD, "<strong>"), (flowblocks.BOLD_END, "</strong>"), (flowblocks.ITALIC, "<em>"),
                      (flowblocks.ITALIC_END, "</em>")):
        safe = safe.replace(sign, tag)
    return Markup(safe)


def _table(block: flowblocks.Block, inline) -> Markup:
    out = [Markup("<tr>{}</tr>").format(Markup("").join(
        Markup("<th>{}</th>" if block.head and at == 0 else "<td>{}</td>").format(inline(cell)) for cell in row))
        for at, row in enumerate(block.rows)]
    return Markup('<div class="tabelle"><table>{}</table></div>').format(Markup("").join(out))


def as_html(text: str, inline=_inline, numbered=None) -> Markup:
    """The simple Markdown of a text (``flowblocks``) as HTML; everything it does not know, tags included, is shown as
    the characters it is. ``numbered(number, line)``: how an item of a numbered list is shown, if not as ``inline``."""
    out = []
    for block in flowblocks.blocks(text):
        if block.kind == "table":
            out.append(_table(block, inline))
        elif block.kind == "picture":
            out.append(Markup('<figure class="bild"><img src="/bild/{}" alt="{}"></figure>').format(
                block.name, block.lines[0]))
        elif block.kind == "heading":
            level = min(block.level + 1, 6)         # the page has its own first heading
            out.append(Markup(f"<h{level}>{{}}</h{level}>").format(inline(block.lines[0])))
        else:
            body = Markup("").join(Markup("<li>{}</li>").format(inline(line)) for line in block.lines) \
                if block.kind == "list" else \
                Markup("").join(Markup('<li value="{}">{}</li>').format(value, numbered(value, line) if numbered else inline(line))
                                for value, line in zip(block.values, block.lines)) if block.kind == "numbers" else \
                Markup("<br>" if block.kind == "quote" else " ").join(inline(line) for line in block.lines)
            out.append(Markup({"list": "<ul>{}</ul>", "numbers": "<ol>{}</ol>",
                               "quote": "<blockquote>{}</blockquote>"}.get(block.kind, "<p>{}</p>")).format(body))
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
    released = bool(article) and orders.packed(article)[0]["status"] == "approved"
    order = orders.place(str(form.get("fall", "")), str(form.get("frage", "")), actor=config.actor, article=article)
    if article:
        return _back(f"/fliesstext/{article}", "Der Auftrag liegt im Briefkasten. Sage in der Claude-Sitzung: „Hol die "
                                               "Aufträge ab.“ Die neue Fassung erscheint danach hier."
                     + (" Dafür gibt es jetzt einen Entwurf mit demselben Text; die freigegebene Fassung bleibt. Gehört der Artikel zu einem Buch, gib ihn vor der Buchausgabe neu frei." if released else ""))
    return _back(f"/auftraege/{order}", "Auftrag abgelegt")


@_page_of
async def withdraw_order(request: Request):
    config, _, _, _, orders = _orders(request)
    order = orders.withdraw(request.path_params["id"], actor=config.actor)
    if (await request.form()).get("artikel") and order["artikel"]:      # the button beside the article
        return _back(f"/fliesstext/{order['artikel']}", "Auftrag erledigt; der Artikel bleibt, wie er ist")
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
    number, part = int(request.path_params["nr"]), request.query_params.get("teil", "")
    view.quoted(number, part)
    row = view.row(view.by[number])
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
            waiting = bool(store.open_drafts(chosen)) or any(order["angeboten"] for order in orders.for_article(chosen))
            found = quote_places(body)
            first, last = flowown.sources(body)
            wording = _quotes(store, [c for p in found for c in p["claims"] if not first <= p["start"] < last])
            for p in found:
                said = _CLAIM.sub("" if first <= p["start"] < last else (lambda m: wording[int(m[1])]["text"] or HIDDEN),
                                  p["text"]).replace("**", "").rstrip()
                places.append({"position": p["position"], "kind": p["kind"],
                               "text": said if len(said) <= 110 else f"{said[:55].rstrip()} … {said[-50:].lstrip()}"})
    return _page(request, "take_quote.html.j2", row={**row["bisher"], "nr": number} if part else row, part=part,
                 texts=texts, chosen=chosen, version=version,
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
                            basis=_number(form, "basis_version"), part=str(form.get("teil", "")))
    return _back(f"/fliesstext/{slug}", "Zitat eingefügt. Die bisherige Fassung steht unter „Frühere Fassungen“.",
                 f"zitat-{len(_parts(before)[1])}")


# -- a flowing text ---------------------------------------------------------------------------------------

def noted_of(body: str) -> dict[int, list[int]]:
    """Which claims hang on the source of a number, in a body with the quotes on its list of sources."""
    noted: dict[int, list[int]] = {}
    for line in flowown.source_lines(body):
        if line.claims:
            noted.setdefault(line.number, []).extend(line.claims)
    return noted


def flow_of(articles: Articles, slug: str) -> tuple[dict, str]:
    """The latest version of a flowing text and its body as it may be shown now, without the fields for search engines
    (these are ``version["seo"]``) and without the quotes that hang on its list of sources: ``version["hanging"]`` is the
    body with them, ``version["noted"]`` says which claims hang on the source of a number, ``version["barred"]`` which of
    these are hidden."""
    version, _, body = articles.editable(slug)
    if version is None or flowtext.form_of(version["parser"]) is None:
        raise InputError("dieser Artikel ist kein Fließtext")
    hanging, seo = flowtext.split_seo(body)
    noted = noted_of(hanging)
    hidden = {claim for claims in version["hidden_quotes"].values() for claim in claims}
    barred = {number: found for number, claims in noted.items() if (found := [c for c in claims if c in hidden])}
    return {**version, "seo": seo, "hanging": hanging, "noted": noted, "barred": barred}, flowown.without_quotes(hanging)


def _flow(request: Request) -> tuple[Config, Articles, dict, str]:
    """``flow_of`` for the article a request names."""
    config: Config = request.app.state.config
    articles = Articles(_stores(config)[2])
    return config, articles, *flow_of(articles, request.path_params["slug"])


def _parts(body: str) -> tuple[list[str], list[int]]:
    """(the texts between the locked quotes, the claims of these quotes): always one text more than quotes."""
    pieces = _LOCKED.split(body)
    return [piece.strip("\n") for piece in pieces[::2]], [int(number) for number in pieces[1::2]]


def without_title(text: str) -> str:
    """The first text of an article without its title."""
    return re.sub(r"\A\s*#[ \t][^\n]*\n?", "", text)


_linked = flowblocks.linked


def _whole(texts: list[str], quotes: list[int | None]) -> str:
    """The body of these parts; a quote that is None was taken out."""
    out = [texts[0]]
    for number, text in zip(quotes, texts[1:]):
        out += [f"> [[A{number}]]" if number is not None else "", text]
    return "\n\n".join(part for part in out if part.strip()) + "\n"


def _quotes(articles: Articles, claims: list[int]) -> dict[int, dict]:
    """Per claim its wording as it may be shown now, and whether it still can be used."""
    found, hidden = {}, articles._hidden_texts(record=False)
    with articles.k.reading_together():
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


def _with_notes(slug: str, version: dict, body: str, rewrite: int | None = None):
    """As ``_with_claims``, for the page that only shows: a note with quotes leads to them, and its line in the list of
    sources says how many there are. ``rewrite``: the number of the proposal ``body`` is from; its notes lead to its own
    list of sources, not to that of the article."""
    noted = version["noted"]
    listed = {(line.number, f"[{line.label}]({line.address})") for line in flowown.source_lines(body)}
    # a note with several quotes that stands at several places says from which one a reader comes
    several = {number for number, claims in noted.items() if len(claims) > 1 and len(flowown.sentences_with(body, number)) > 1}
    title = re.match(r"\s*#[ \t][^\n]*", body) if rewrite is None else None     # a place too, though the page shows it elsewhere
    passed: Counter[int] = Counter(int(number) for number, _ in flowown.NOTE.findall(title[0] if title else ""))

    def to(number: int, place: int = 0) -> Markup:
        return Markup("/fliesstext/{}/zitat/{}?fussnote=seite").format(slug, number) \
            + (f"&fassung={rewrite}" if rewrite is not None else "") + (f"&stelle={place}" if place else "")

    def note(found: re.Match) -> str:
        number = int(found[2])
        if number not in noted:
            return found[0]
        passed[number] += 1
        return f'{found[1]}<a href="{to(number, passed[number] if number in several else 0)}">{number}</a>'

    def inline(text: str) -> Markup:
        return Markup(re.sub(r'(<sup(?: class="auch")?>)<a href="[^"]*" rel="noreferrer noopener" target="_blank">(\d+)</a>',
                             note, str(_with_claims(text))))

    def numbered(number: int, text: str) -> Markup:
        if (number, text.strip()) not in listed:
            return inline(text)
        return _with_claims(text) + (Markup(' <a class="belege" href="{}">{}</a>').format(
            to(number), counted(len(noted[number]))) if number in noted else "")
    return inline, numbered


def counted(quotes: int) -> str:
    return "1 Zitat" if quotes == 1 else f"{quotes} Zitate"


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
    texts[0] = without_title(texts[0])      # the title is the heading of the page
    if which == "druck":
        return printed(request, articles, version, texts, [shown[q] for q in quotes])
    inline, numbered = _with_notes(request.path_params["slug"], version, body)
    return _page(request, "flow.html.j2", version=version, slug=request.path_params["slug"],
                 parts=[as_html(text, inline, numbered) for text in texts], quotes=[shown[q] for q in quotes], hidden=HIDDEN,
                 opinion=flowtext.opinion_line(flowtext.form_of(version["parser"])))


def _refusal(error: KnowledgeError, back: tuple[flowown.SourceLine, ...] = ()) -> str:
    """Why a text was not saved, in German; of a quote that may not be used now also the way out on this page.
    ``back``: the sources that would have come back with this text."""
    quote = re.fullmatch(r"passage (\d+) cites claim A(\d+) \((.+)\) and may not be used in an article", str(error), re.S)
    if quote is None:
        return german(str(error))
    if any(int(quote[2]) in line.claims for line in back):
        return ("Eine eingefügte Fußnote gehört zu einer früheren Quelle, an der ein Zitat hängt, das nicht mehr verwendet werden darf. "
                "Nimm die Fußnote aus dem Satz, oder trage die Quelle ohne Zitat selbst ins Verzeichnis ein.")
    return (f"Das Zitat A{quote[2]} in Passage {quote[1]} darf nicht mehr verwendet werden: {german(quote[3])}. Hängt es an "
            "einer Fußnote, lade die Seite neu und wähle „Gesperrte Zitate herausnehmen und speichern“.")


def _taken_out(values) -> dict[int, set[int]]:
    """The quotes of notes a person takes out, as the buttons name them: „12:340 12:341“ (note and claim)."""
    out: dict[int, set[int]] = {}
    for one in " ".join(map(str, values)).split():
        if not re.fullmatch(r"\d{1,4}:\d{1,12}", one):
            raise InputError("dieses Zitat gibt es hier nicht")
        number, claim = map(int, one.split(":"))
        out.setdefault(number, set()).add(claim)
    return out


@_page_of
async def flow_save(request: Request):
    """The texts come from the form, the quotes between them from the stored version: a form cannot change one. A new
    quote stands in a text as ``> [[A12]]`` and is checked like every other when the version is saved. What is refused
    comes back in the editor as it was typed. „Zitat herausnehmen“ (``heraus``) saves in the same way, without the quotes of
    a note it names: the line of the source stays, the version before keeps them. A source whose last note went with a
    deleted sentence goes too, and the notes are numbered anew (``flowown.tidied``)."""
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
    out = _taken_out(form.getlist("heraus"))
    stored = articles.licence(slug) or flowtext.DEFAULT_LICENCE
    # chosen beside the text and kept with the draft; only what a person changed on this page counts as a choice
    loaded = str(form.get("lizenz_vorher", stored))
    licence = str(form.get("lizenz", loaded))
    if licence in (loaded, stored):
        licence = stored
    elif loaded != stored:
        raise InputError("die Lizenz wurde inzwischen in einem anderen Fenster geändert; Seite neu laden und noch einmal wählen")
    if licence and licence not in flowtext.LICENCES:
        raise InputError("diese Lizenz gibt es nicht")
    earlier = [flowtext.split_seo(one)[0] for one, _ in articles.written(slug)]
    if not out and typed == texts and kept == quotes and kind == before \
            and {k: v for k, v in seo.items() if v} == version["seo"]:
        if licence != stored and licence:
            articles.choose_licence(slug, licence, actor=config.actor, basis=basis)
            return _back(back, f"Lizenz gespeichert: {flowtext.LICENCES[licence]}")
        # text that was deleted in an earlier version may have left sources; a text with hidden words cannot be saved
        if version["protected"] or flowown.tidied(version["hanging"], version["hanging"], earlier).body == version["hanging"]:
            return _back(back, "Es gab nichts zu speichern.")
    tidy = None
    try:
        whole, gone = flowown.with_quotes(flowown.unhung(version["hanging"], out), _whole(typed, kept))
        tidy = flowown.tidied(whole, version["hanging"], earlier)
        whole = tidy.body
        saved = articles.save(slug, flowtext.with_seo(whole, seo), actor=config.actor, basis=basis, flow=kind)
        if licence and licence != stored and saved["status"] in FLOW_DRAFT_STATUSES:
            articles.choose_licence(slug, licence, actor=config.actor, basis=saved["number"])
    except KnowledgeError as error:
        from open_intelligence.redaktion.editor import edit_page
        now, _, body = articles.editable(slug)
        if now["number"] != basis or _parts(flowtext.split_seo(body)[0])[1] != quotes:
            raise       # nothing typed here can be saved on this basis any more
        return edit_page(request, articles, {**now, "seo": seo, "noted": version["noted"], "barred": version["barred"]},
                         typed, quotes, form=kind, licence=licence, refused=_refusal(error, tidy.back if tidy else ()),
                         out={i for i, number in enumerate(kept) if number is None})
    lost = sum(len(line.claims) for line in gone)
    taken = sum(map(len, out.values()))
    here = {line.address for line in flowown.source_lines(whole)}
    stays = all(line.address in here for line in flowown.source_lines(version["hanging"]) if line.number in out)
    return _back(back, f"Gespeichert als Fassung {saved['number']}." + (
        f" {'1 Zitat ist' if taken == 1 else f'{taken} Zitate sind'} herausgenommen{', die Quelle bleibt stehen' if stays else ''}." if taken else "") + (
        f" Mit {'der entfernten Quelle' if len(gone) == 1 else f'{len(gone)} entfernten Quellen'} "
        f"{'ist auch 1 Zitat' if lost == 1 else f'sind auch {lost} Zitate'} weg; die bisherige Fassung hat sie noch." if gone else "") + _tidied_said(tidy))


def _tidied_said(tidy: flowown.Tidied) -> str:
    """What saving changed in the list of the sources."""
    gone, back = len(tidy.gone), len(tidy.back)
    return (f" {'1 Quelle, auf die' if gone == 1 else f'{gone} Quellen, auf die'} kein Satz mehr verweist, "
            f"{'ist' if gone == 1 else 'sind'} herausgenommen." if gone else "") \
        + (f" {'1 frühere Quelle steht' if back == 1 else f'{back} frühere Quellen stehen'} wieder im Verzeichnis, weil eine "
           "eingefügte Fußnote darauf verweist." if back else "") \
        + (" Die Fußnoten sind neu nummeriert." if tidy.anew else "")


def routes() -> list[Route]:
    return [Route("/auftraege", orders_page), Route("/auftraege", place_order, methods=["POST"]),
            Route("/auftraege/{id}", order_page), Route("/auftraege/{id}/nr/{nr:nr}", entry_page),
            Route("/auftraege/{id}/nr/{nr:nr}/uebernehmen", choose_place),
            Route("/auftraege/{id}/nr/{nr:nr}/uebernehmen", take_quote, methods=["POST"]),
            Route("/auftraege/{id}/zurueckziehen", withdraw_order, methods=["POST"]),
            Route("/auftraege/{id}/text", take_text, methods=["POST"]),
            Route("/fliesstext/{slug}", flow_page),
            Route("/fliesstext/{slug}/speichern", flow_save, methods=["POST"])]
