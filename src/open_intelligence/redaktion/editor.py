"""The Redaktion, the page of an article (ADR-082, point 10): it stands there finished; a person writes in the text
itself, with the locked quotes as blocks that can be moved or taken out and never changed, has it written in another
style, asks a short question, orders research that comes back as a new version, and releases it with one decision.

The page is a plain form; its one script (``skript/fliesstext.js``) turns the fields into a text to write in and
fills the same fields when it is saved. Nothing the script sends is trusted: ``orders.flow_save`` takes the quotes
from the stored version, and ``Articles.save`` checks every new one. The pages here give the script pieces to show
(the place of a quote in its original, the quotes that can be put in); no request to a model."""

from __future__ import annotations

from datetime import datetime, timezone
import re

from markupsafe import Markup, escape
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from open_intelligence.data import protection
from open_intelligence.data.original_store import StoreError
from open_intelligence.knowledge import flowblocks, flowexport, flowown, flowtext, library
from open_intelligence.knowledge.articles import HIDDEN, Articles
from open_intelligence.knowledge.export import Exporter
from open_intelligence.knowledge.flowexport import (MAX_PICTURE, PICTURE_TYPES, changed_pictures, picture_folder,
                                                    picture_sums, read_picture)
from open_intelligence.knowledge.filing import (LOCKED, MAX_ADDRESS, MAX_INTRODUCTION, MAX_PART, MAX_TITLE, MAX_TOPIC, PAGE, SERIES_PAGES, SERIES_WORDS,
                                                Filing, topic_name)
from open_intelligence.knowledge.flowcheck import Checks
from open_intelligence.knowledge.flownotes import from_register, quote_for
from open_intelligence.knowledge.flowown import own_places
from open_intelligence.knowledge.lesung import QUOTED, ReadingError
from open_intelligence.knowledge.lesung_ablage import MAX_QUESTION
from open_intelligence.knowledge.lesung_ansicht import View
from open_intelligence.knowledge.lesung_bericht import PLACE
from open_intelligence.knowledge.store import KnowledgeError, text_norm
from open_intelligence.redaktion.app import EDITOR_CSP, InputError, _back, _number, _page, _stores, page_number, shown_by
from open_intelligence.redaktion.messages import FLOW_CHECK, flow_check_lines
from open_intelligence.redaktion.orders import (_CLAIM, STATES, _flow, _inline, _linked, _orders, _page_of, _parts,
                                                _quotes, _with_claims, as_html, noted_of)

OFFERED = 30            # quotes on one page of the list
CONTEXT_CHARS = 700     # what stands before and after a quote in the window that shows its place
PURPOSE = flowtext.PUBLIC_PURPOSE


# -- the page ---------------------------------------------------------------------------------------------

def edit_page(request: Request, articles: Articles, version: dict, texts: list[str], quotes: list[int], *,
              form: str | None = None, licence: str | None = None, refused: str = "", out: frozenset | set = frozenset()) -> Response:
    """The article: ``texts`` between the locked ``quotes`` of ``version``, to read and to write in, and beside it what
    a person can have done with it. ``refused``: why what was typed was not saved; ``out``: the quotes (by place) the
    person took out."""
    from open_intelligence.redaktion.asking import FORM_NAMES       # it imports ``orders``
    slug = request.path_params["slug"]
    typed = [int(n) for text in texts for n in _CLAIM.findall(text)]
    shown = _quotes(articles, [*quotes, *typed])
    _, ctx, cases, _, orders = _orders(request)
    level = articles.protection(slug, version["number"])
    waiting = [p for p in articles.proposals(slug) if p["decision"] is None]
    stored = articles.shown(slug, version["number"])[0]["body"] or ""
    holds, packages, pictures, bound, public = False, [], [], None, False
    filing = Filing(articles, request.app.state.config.order_dir.parent)
    filed, topics = filing.shown(slug), filing.topics()
    if filed.get("thema", LOCKED) not in (LOCKED, *topics):
        topics.append(filed["thema"])
    seen, broken = _pictures(request, stored)
    if version["status"] == "approved":
        released = Articles(_stores(request.app.state.config, reference=True)[2], shown_by(request))
        approval = released.approval_shown(slug, version["number"])
        holds = approval["holds"]
        granted = next((a for a in approval["approvals"] if a["purpose"] == PURPOSE), None)
        pictures = changed_pictures(seen, granted["binding"]) if granted else []
        bound = granted["binding"].get("licence") if granted else None
        public = granted is not None
        under = Exporter(released).releases(slug)
        packages = [{**e, "licence": _licence_of(under.get(e["id"]), version["events"])} for e in Exporter(released).exports(slug, version["number"])]
    draft = version["status"] in ("draft", "in_review")
    external = protection.allows(ctx.protection, protection.Endpoint.EXTERNAL) \
        and level is not None and protection.allows(level, protection.Endpoint.EXTERNAL)
    check = Checks(articles, request.app.state.config.order_dir.parent).shown(slug, version)
    page = _page(request, "flow_edit.html.j2", code=400 if refused else 200, version=version, slug=slug, parts=texts,
                 quotes=[shown[q] for q in quotes], wording=list(shown.values()), hidden=HIDDEN,
                 order=",".join(map(str, quotes)), refused=refused, out=out, forms=FORM_NAMES,
                 form=form or flowtext.form_of(version["parser"]), opinions=sorted(flowtext.OPINION_FORMS),
                 cases=cases.list(), limit=MAX_QUESTION, case=_case_of(articles, quotes),
                 others=sum(not p["rewrite"] for p in waiting), waiting=[p for p in waiting if p["rewrite"] and p["number"] == version["number"]],
                 outdated=sum(p["rewrite"] and p["number"] != version["number"] for p in waiting),
                 seo=version["seo"], seo_fields=flowtext.SEO_FIELDS, seo_limits=flowtext.SEO_LIMITS, versions=articles.versions(slug),
                 own=own_places(flowown.without_quotes(stored), articles.own_text(slug, version["number"])),
                 noted=" ".join(f"{note}:{len(claims)}" for note, claims in version["noted"].items()),
                 holds=holds, bound=bound, public=public, stored_licence=articles.licence(slug) or flowtext.DEFAULT_LICENCE, licence=licence or articles.licence(slug) or flowtext.DEFAULT_LICENCE, licences=flowtext.LICENCES,
                 filed=filed, part=filing.shown_part(slug, aside=True), topics=topics, locked=LOCKED, series=SERIES_WORDS, series_pages=SERIES_PAGES, page_signs=PAGE, sources=flowown.SOURCES.lstrip("# "), topic_limit=MAX_TOPIC,
                 free=flowtext.FREE_LICENCES, free_note=flowtext.FREE_LICENCE_NOTE, pictures=pictures, broken=broken, seen=_as_seen(seen), packages=packages, purpose=PURPOSE,
                 folder=f"{slug}-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}",
                 draft=draft, states=STATES, check=check, check_words=FLOW_CHECK,
                 check_lines=flow_check_lines(check, draft=draft, external=external),
                 mine=[o for o in orders.for_article(slug) if o["stand"] != "zurueckgezogen"],
                 results=[{**o, "gefragt": orders.followups(o["id"])} for o in orders.shown(orders.all()[0])
                          if o["ergebnisse"]],
                 external=external)
    page.headers["Content-Security-Policy"] = EDITOR_CSP
    return page


def _pictures(request: Request, body: str) -> tuple[dict[str, str], str]:
    """(the pictures ``body`` shows with their SHA-256, or why one of them cannot go out)."""
    config, ctx, _, _, _ = _orders(request)
    try:
        return picture_sums(body, picture_folder(config.order_dir.parent, ctx)), ""
    except ValueError as error:
        return {}, str(error)


def _licence_of(release: str | None, events: list[dict]) -> str | None:
    """The name of the licence of the approval ``release``; "" if it had none, None if it cannot be told."""
    binding = next((e["binding"] for e in events if release and e["uid"] == release), None)
    if binding is None:
        return None
    licence = binding.get("licence")
    return flowtext.licence_name(licence) if licence in flowtext.LICENCES else ""


def _as_seen(pictures: dict[str, str]) -> str:
    """The pictures a page showed, for its form: a release is one of what the person saw."""
    return " ".join(f"{name}:{sha}" for name, sha in sorted(pictures.items()))


def _case_of(articles: Articles, quotes: list[int]) -> str:
    """The case of the first quote of the text that has one."""
    for claim in quotes:
        try:
            if case := articles.k.claim(claim)["case_name"]:
                return case
        except (KnowledgeError, StoreError):
            continue
    return ""


@_page_of
async def flow_edit(request: Request):
    _, articles, version, body = _flow(request)
    return edit_page(request, articles, version, *_parts(body))


# -- the place of a quote in its original -------------------------------------------------------------------

def _source(articles: Articles, claim: int, *, context: int = 0) -> dict | None:
    """The document of a locked quote (author, title, date), the page and the words around it, as the page of the claim
    shows them (``KnowledgeStore.evidence_view``); None while anything of it is hidden or cannot be read. Names that
    repeat hidden wording are left out."""
    try:
        found = [e for e in articles.k.evidence_view(claim, context_chars=context)
                 if e["active"] and e["direction"] == "supports" and e.get("excerpt") and e.get("title")]
        original = library.of_sha(articles.k, found[0]["version"]["original_sha256"]) if len(found) == 1 else None
        if original is None:
            return None
        hidden = articles._hidden_texts(record=False)
    except (KnowledgeError, StoreError):
        return None
    e, meta = found[0], original[1].metadata or {}
    if context:     # what is hidden in the public area only is not masked there: then the quote stands alone
        wide = articles.k.evidence_view(claim, context_chars=context + 2000)
        around = next((x.get("excerpt") for x in wide if x["id"] == e["id"]), None)
        if around is None or hidden.reason(text_norm("".join(around.values()))):
            return _source(articles, claim)

    def named(value) -> str:
        return "" if not value or hidden.reason(text_norm(str(value))) else str(value)
    return {"title": named(meta.get("title")) or named(e["title"]) or "Dokument ohne Titel",
            "author": named(meta.get("author")), "date": _day(str(meta.get("date") or "")), "page": e["page"],
            "excerpt": e["excerpt"], "sha256": e["version"]["original_sha256"],
            "text": f"/textfassung/{e['text_version']}?von={e['char_start']}&bis={e['char_end']}#beleg"}


def _day(date: str) -> str:
    """A date as people write it; a year or a month alone stays what it is."""
    parts = date.split("-")
    return ".".join(str(int(p)) for p in reversed(parts)) if len(parts) == 3 and all(p.isdigit() for p in parts) \
        else date


def _from_sentence(request: Request, body: str, number: int, rows: list[dict]) -> tuple[list[dict], str, bool]:
    """(the quotes of a note, the sentence the reader comes from or '', whether the first quote is the one for it). As
    they are where there is nothing to choose, or no such place: the text in the editor may be ahead of the stored one."""
    if "stelle" not in request.query_params or len(rows) < 2:
        return rows, "", False
    at, sentences = _number(request.query_params, "stelle") - 1, flowown.sentences_with(body, number)
    if not 0 <= at < len(sentences) or len(sentences) < 2:
        return rows, "", False
    chosen = quote_for(at, sentences, [row["source"]["excerpt"]["quote"] if row["source"] else "" for row in rows])
    words = re.sub(r"\*\*|^#+\s+", "", flowblocks.LINK.sub(r"\1", sentences[at])).strip()
    if chosen is None:
        return rows, words, False
    return [rows[chosen], *rows[:chosen], *rows[chosen + 1:]], words, True


@_page_of
async def quote_place(request: Request):
    """The window „im Original“: what stands before and after a quote. With ``fussnote`` the number is that of a note, and
    all quotes on its line in the list of sources are shown: in the window of the editor, or as a page (``seite``).
    ``fassung``: the note is one of this proposal for the whole text, and its page leads back there. ``stelle``: the reader
    comes from this place of the note (the first is 1); the quote for that sentence stands first then."""
    _, articles, version, body = _flow(request)
    number, note = int(request.path_params["nr"]), request.query_params.get("fussnote")
    noted, rewrite = version["noted"], None
    if note and "fassung" in request.query_params:
        from open_intelligence.redaktion.asking import _rewrite       # it imports ``orders``
        row, found = _rewrite(articles, request.path_params["slug"], _number(request.query_params, "fassung"))
        if found is None:
            raise InputError("diese neue Fassung enthält inzwischen gesperrten Wortlaut")
        # only to read: what is taken out is taken out of the article, never of a proposal
        note, rewrite, noted, body = "seite", row["id"], noted_of(found["body"]), flowown.without_quotes(found["body"])
    claims = noted.get(number, []) if note else [number]
    wording = _quotes(articles, claims)
    rows = [{"quote": wording[claim], "source": _source(articles, claim, context=CONTEXT_CHARS)
             if wording[claim]["text"] is not None else None} for claim in dict.fromkeys(claims)]
    line = next((line for line in flowown.source_lines(body) if line.number == number), None) if note else None
    if line:            # the day given in the register of lobbyists is the one a paper was sent, not the one it bears
        sent = from_register(articles.k, [row["source"]["sha256"] for row in rows if row["source"]], line.address)
        rows = [{**row, "source": {**row["source"], "date": ""}} if row["source"] and row["source"]["sha256"] in sent
                else row for row in rows]
    rows, sentence, first = _from_sentence(request, body, number, rows) if note else (rows, "", False)
    return _page(request, "flow_note.html.j2" if note == "seite" else "flow_place.html.j2", rows=rows, note=note, line=line,
                 number=number, slug=request.path_params["slug"], version=version, rewrite=rewrite, hidden=HIDDEN, sentence=sentence, first=first)


# -- quotes to put in ----------------------------------------------------------------------------------------

def _page_of_rows(rows: list, asked: str | None) -> tuple[list, int, int]:
    pages = max(1, -(-len(rows) // OFFERED))
    page = min(max(1, page_number(asked)), pages)
    return rows[(page - 1) * OFFERED:page * OFFERED], page, pages


def _next_rows(rows: list, asked: str | None, may_show) -> tuple[list, int, bool]:
    """(a page of the ``rows`` that ``may_show``, its number, whether more follow). Asks one row after the other and only as
    far as the page needs: each answer reads the store, and a case may hold thousands."""
    page, found = max(1, page_number(asked)), []
    for row in rows:
        if may_show(row):
            found.append(row)
            if len(found) > page * OFFERED:
                break
    page = min(page, max(1, -(-len(found) // OFFERED)))
    return found[(page - 1) * OFFERED:page * OFFERED], page, len(found) > page * OFFERED


def _finds(search: str, *texts) -> bool:
    text = " ".join(t for t in texts if t).casefold()
    return all(word in text for word in search.casefold().split())


@_page_of
async def offered_quotes(request: Request):
    """The quotes that can be put into the text: the verbatim claims of a case, or the entries of a finished research
    order. Those that cannot be used now are counted, not shown. A hidden one is dropped before the search and never
    counted for it: whether a word finds it would say what it holds."""
    _, _, cases, knowledge, orders = _orders(request)
    articles, params = Articles(knowledge), request.query_params
    known = cases.list()
    finished = [o for o in orders.shown(orders.all()[0]) if o["ergebnisse"]]
    chosen, search = params.get("quelle", ""), params.get("suche", "")[:200].strip()
    if not chosen and known:
        chosen = f"fall:{known[0]['name']}"
    kind, _, name = chosen.partition(":")
    values = dict(cases=known, orders=finished, chosen=chosen, search=search, number=None, rows=[], page=1, pages=None,
                  more=False, unusable=0)
    if kind == "auftrag":
        view = View(knowledge, orders.result(name))
        rows = [{**view.row(e), "vom": view.document(e["kennung"]).date} for e in view.by.values() if e["typ"] in QUOTED]
        rows = [r for r in rows if _finds(search, r["zitat"], r["aussage"], r["dokument"], r.get("wer"))]
        rows, values["page"], values["pages"] = _page_of_rows(rows, params.get("seite"))
        values["more"] = values["page"] < values["pages"]
        values.update(rows=[{"nr": r["nr"], "text": r["zitat"], "said": r["aussage"], "source": r["dokument"],
                             "date": _day(r["vom"]), "page": r["seite"]} for r in rows],
                      number=view.result["nummer"], order=name, unusable=view.hidden)
    elif kind == "fall":
        cases.get(name)     # a case that does not exist is said so, not shown as empty
        rows = [c for c in knowledge.claims(case=name) if c.get("rendering") == "woertlich" and c["text"] is not None
                and _finds(search, c["text"])]
        gate = articles._hidden_texts(record=False) if rows else None
        rows, values["page"], values["more"] = _next_rows(
            rows, params.get("seite"), lambda c: not articles.claim_repeats_hidden(c["id"], c["text"], gate))
        shown = _quotes(articles, [c["id"] for c in rows])
        usable = [c["id"] for c in rows if shown[c["id"]]["usable"] and articles._locked_quote(c["id"]) is None]
        values.update(rows=[{"claim": c, "text": shown[c]["text"]} for c in usable], unusable=len(rows) - len(usable))
    elif chosen:
        raise InputError("diese Auswahl gibt es nicht")
    return _page(request, "flow_quotes.html.j2", **values)


@_page_of
async def fetch_quote(request: Request):
    """Make the quote of a research result a verbatim claim, so that a text can cite it. The text itself changes when
    the person saves it."""
    config, _, _, knowledge, orders = _orders(request)
    form = await request.form()
    articles = Articles(knowledge)
    if not articles.flow_form(request.path_params["slug"]):
        raise InputError("dieser Artikel ist kein Fließtext")
    view = View(knowledge, orders.result(str(form.get("auftrag", "")), _number(form, "ergebnis")))
    claim = view.locked(_number(form, "nr"), actor=config.actor)
    wording = _quotes(articles, [claim])[claim]
    if not wording["usable"]:
        raise ReadingError("dieses Zitat ist gerade nicht verwendbar")
    return _page(request, "flow_quotes.html.j2", rows=[{"claim": claim, "text": wording["text"]}], only=True)


# -- the new version of a research order ----------------------------------------------------------------------

def _delivered(request: Request) -> tuple:
    """(config, articles, orders, the order, its result as it may be shown): refused unless it waits for a decision."""
    config, _, _, knowledge, orders = _orders(request)
    order = orders.get(request.path_params["id"])
    if order["artikel"] != request.path_params["slug"]:
        raise InputError("dieser Auftrag gehört nicht zu diesem Artikel")
    number = orders.offered(order)
    if number is None:
        raise InputError("zu diesem Auftrag wartet keine neue Fassung; vielleicht hast du schon entschieden oder den "
                         "Artikel inzwischen geändert")
    return config, Articles(knowledge), orders, order, View(knowledge, orders.result(order["id"], number))


def _apart(blocks: list[str], before: set[str]) -> list[str]:
    """``blocks`` with a list that only grew at its end (the sources) as two: only what was added is marked as new."""
    lists, out = [b for b in before if b.startswith("1. ")], []
    for block in blocks:
        lines = block.split("\n")
        at = next((n for n in range(len(lines) - 1, 0, -1) if " ".join(" ".join(lines[:n]).split()) in lists), 0)
        out += ["\n".join(lines[:at]), "\n".join(lines[at:])] if at else [block]
    return out


@_page_of
async def delivered_page(request: Request):
    """The article with what a research order added, in place; what is new is marked."""
    _, articles, orders, order, view = _delivered(request)
    version, packed, _, _ = orders.packed(order["artikel"])
    body = view.anew(packed)
    old = packed.unpack(packed.text)
    gone = {**flowtext.compare_rewrite(*map(flowown.without_quotes, (old, body))), "notes": flowtext.notes_left_out(old, body),
            "words": flowown.left_out(old, body, packed.hers)}
    before = {" ".join(block.split()) for block in re.split(r"\n{2,}", flowown.without_quotes(old))}
    body = flowown.without_quotes(body)         # what hangs on the list of sources is counted there, not shown
    blocks, wording = [], _quotes(articles, [*map(int, _CLAIM.findall(body)), *gone["left_out"]])
    for block in _apart(re.split(r"\n{2,}", body.strip("\n")), before):
        new = " ".join(block.split()) not in before
        if place := PLACE.fullmatch(block.strip()):
            blocks.append({"new": True, "entry": view.row(view.by[int(place[1])])})
        elif locked := re.fullmatch(r">\s*\[\[A(\d+)\]\]", block.strip()):
            blocks.append({"new": new, "quote": wording[int(locked[1])]})
        else:
            blocks.append({"new": new, "html": as_html(block, _with_claims)})
    now = {" ".join(block.split()) for block in _apart(re.split(r"\n{2,}", body.strip("\n")), before)}
    cut = [as_html(block, _with_claims) for block in re.split(r"\n{2,}", flowown.without_sources(flowown.without_quotes(old)).strip("\n"))
           if " ".join(block.split()) not in now and not re.fullmatch(r">\s*\[\[A\d+\]\]", block.strip())]     # a quote that is gone is named above
    anew = [flowown.NOTE.sub("", words) for words in flowown.left_out(flowown.without_quotes(body), flowown.without_quotes(old), frozenset())] \
        if order["kuerzen"] else []
    return _page(request, "flow_delivered.html.j2", cut=cut, anew=anew,
                 moved=[flowown.NOTE.sub("", words) for words, _ in flowown.notes_moved(flowown.without_quotes(old), body)] if order["kuerzen"] else [], short=order["kuerzen"], slug=order["artikel"], version=version, blocks=blocks, hidden=HIDDEN,
                 order=orders.shown([order])[0], base=f"/auftraege/{order['id']}", number=view.result["nummer"],
                 gone=gone, left_out=[wording[q] for q in gone["left_out"]],
                 own=len(own_places(old, packed.hers)))


@_page_of
async def decide_delivered(request: Request):
    config, _, orders, order, view = _delivered(request)
    number = view.result["nummer"]
    if _number(await request.form(), "ergebnis") != number:
        raise InputError("es gibt inzwischen eine neuere Fassung; Seite neu laden")
    decision = request.path_params["decision"]
    if decision == "uebernehmen":
        saved = view.into_article(orders, actor=config.actor)
        return _back(f"/fliesstext/{order['artikel']}", f"{'Die gekürzte Fassung' if order['kuerzen'] else 'Die Ergänzung'} steht jetzt im Artikel (Fassung {saved['number']}). "
                                                        "Die bisherige findest du unter „Frühere Fassungen“.")
    if decision != "verwerfen":
        raise InputError("unbekannte Entscheidung")
    orders.decide(order["id"], number, actor=config.actor, version=None)
    return _back(f"/fliesstext/{order['artikel']}", "Nicht übernommen. Dein Artikel bleibt, wie er ist.")


# -- release, pictures ---------------------------------------------------------------------------------------------

@_page_of
async def release(request: Request):
    """One decision of a person for the article as it stands: every rule of an approval is ``Articles.set_status``."""
    config, _, version, _ = _flow(request)
    # her click is the decision that its sources may be cited outside, as for an export; what a source forbids stays forbidden
    articles = Articles(_stores(config, reference=True)[2])
    form = await request.form()
    slug, basis = request.path_params["slug"], _number(form, "basis_version")
    seen, broken = _pictures(request, version["body"] or "")
    if not broken and _as_seen(seen) != str(form.get("bilder", "")):
        raise InputError("ein Bild des Artikels wurde geändert, seit du die Seite geöffnet hast; lade sie neu und sieh dir "
                         "das Bild an, bevor du freigibst")
    licence = str(form.get("lizenz", ""))
    stored = articles.licence(slug) or flowtext.DEFAULT_LICENCE
    if licence != stored and str(form.get("lizenz_vorher", stored)) != stored:
        raise InputError("die Lizenz wurde inzwischen in einem anderen Fenster geändert; Seite neu laden und noch einmal wählen")
    if not broken:
        flowtext.licence_to_bind(licence, PURPOSE)      # refused before anything is decided or moved
    if version["number"] == basis:
        for proposal in articles.proposals(slug):       # another style of an earlier version can only be left; the page says so
            if proposal["rewrite"] and proposal["decision"] is None and proposal["number"] != basis:
                articles.decide(proposal["id"], adopt=False, actor=config.actor)
    if version["status"] == "draft":
        articles.set_status(slug, "in_review", actor=config.actor, basis=basis)
    try:
        articles.set_status(slug, "approved", actor=config.actor, purpose=PURPOSE, basis=basis,
                            beside=config.order_dir.parent, licence=licence)
    except (KnowledgeError, StoreError):
        if version["status"] == "draft" and articles.version(slug)["number"] == basis:
            articles.set_status(slug, "draft", actor=config.actor, basis=basis)      # nothing was released: as it was
        raise
    return _back(f"/fliesstext/{slug}", f"Fassung {basis} ist freigegeben. Auf denkgut.eu steht sie damit noch nicht.")


@_page_of
async def file_article(request: Request):
    """The series and the topic of the article (``knowledge.filing``): no part of a version, so neither text nor release
    changes. A new topic is shown once more beside those there are before it is added."""
    config, _, _, _ = _flow(request)
    form, slug = await request.form(), request.path_params["slug"]
    # a new name is compared with the wording of received shares, which needs the authority to refer to them
    filing = Filing(Articles(_stores(config, reference=True)[2]), config.order_dir.parent)
    reihe, thema = str(form.get("reihe", "")), str(form.get("thema", ""))
    before, now = {name: str(form.get(f"{name}_vorher", "")) for name in ("reihe", "thema")}, filing.shown(slug)
    done = _back(f"/fliesstext/{slug}", "Format und Thema sind gespeichert.", "einordnung")
    if form.get("anlegen") == "ja" and now.get("thema") == topic_name(form.get("neu")) and now.get("reihe", "") == reihe:
        return done         # the button was pressed twice
    if any(before[name] != now.get(name, "") for name in before):       # a page left open would undo the later choice
        raise InputError("Format oder Thema wurde inzwischen in einem anderen Fenster geändert; lade die Seite neu und wähle noch einmal")
    filing.check_series(reihe)              # before a topic is added that nobody can take away
    if thema == "+":
        if not str(form.get("neu", "")).strip():
            raise InputError("schreibe den Namen des neuen Themas in das Feld darunter")
        if form.get("anlegen") != "ja":
            return _page(request, "flow_topic.html.j2", slug=slug, reihe=reihe, before=before, topic=filing.new_topic(form["neu"]),
                         topics=filing.topics())
        thema = filing.add_topic(form["neu"], actor=config.actor)
    filing.choose(slug, reihe=reihe, thema=thema, actor=config.actor)
    return done


@_page_of
async def dossier_page(request: Request):
    """Which dossier the article is a part of, and what that is called (``knowledge.filing``). A new one is shown once more
    before it is kept, because its link stays for good."""
    config, _, _, _ = _flow(request)
    slug = request.path_params["slug"]
    filing = Filing(Articles(_stores(config, reference=True)[2]), config.order_dir.parent)
    part = filing.shown_part(slug)
    now = {"reihe": filing.of(slug).get("reihe", ""), "dossier": part["adresse"] if part else "", "teil": str(part["teil"]) if part else ""}

    def page(asked=None):
        taken = filing.taken(but=slug)
        return _page(request, "flow_dossier.html.j2", slug=slug, part=part, before=now, asked=asked, locked=LOCKED,
                     dossiers=[] if asked else [{**d, "vergeben": taken.get(d["adresse"])} for d in filing.dossiers()],
                     packed=flowexport.DOSSIER_IN_PACKAGE,
                     limits={"titel": MAX_TITLE, "adresse": MAX_ADDRESS, "einleitung": MAX_INTRODUCTION, "teil": MAX_PART})
    if request.method != "POST":
        return page()
    form = await request.form()
    given = {name: str(form.get(name, "")) for name in ("was", "titel", "adresse", "einleitung", "teil")}
    done = _back(f"/fliesstext/{slug}", "Das Dossier ist gespeichert.", "dossier")
    words = part and all(given[name].split() == part[name].split() for name in ("titel", "einleitung"))
    same = {"waehlen": bool(part) and (now["dossier"], now["teil"]) == (str(form.get("dossier", "")), given["teil"]),
            "keines": now["reihe"] == "dossier" and not part, "aendern": words,
            "anlegen": words and form.get("bestaetigt") == "ja" and (now["dossier"], now["teil"]) == (given["adresse"], given["teil"])}
    if same.get(given["was"]):
        if given["was"] == "keines":        # written all the same: a choice whose dossier cannot be read is none here, but kept
            filing.choose_dossier(slug, "", None, actor=config.actor)
        return done         # it is so already: the button was pressed twice
    if any(str(form.get(f"{name}_vorher", "")) != now[name] for name in now):
        raise InputError("Format oder Dossier wurde inzwischen in einem anderen Fenster gewählt; lade die Seite neu und wähle noch einmal")
    if given["was"] == "waehlen":
        filing.choose_dossier(slug, str(form.get("dossier", "")) or LOCKED, given["teil"], actor=config.actor)
    elif given["was"] == "keines":
        filing.choose_dossier(slug, "", None, actor=config.actor)
    elif given["was"] == "aendern" and part:
        if any(str(form.get(f"{name}_vorher", "")).split() != part[name].split() for name in ("titel", "einleitung")):
            raise InputError("Das Dossier wurde inzwischen in einem anderen Fenster geändert; lade die Seite neu")
        filing.change_dossier(part["adresse"], titel=given["titel"], einleitung=given["einleitung"], actor=config.actor)
    elif given["was"] == "anlegen":
        number = filing.check_part(given["teil"])       # before a dossier is added that nobody can take away
        if form.get("bestaetigt") != "ja":
            return page({**filing.new_dossier(given["titel"], given["adresse"], given["einleitung"]), "teil": number})
        filing.choose_dossier(slug, filing.add_dossier(given["titel"], given["adresse"], given["einleitung"], actor=config.actor),
                              number, actor=config.actor)
    else:
        raise InputError("das geht hier nicht")
    return done


@_page_of
async def picture(request: Request):
    """A picture of a text, from the folder of this workspace beside the store. The page shows it as an image, where
    nothing in it runs; opened alone, the policy of every answer forbids scripts too."""
    config, ctx, _, _, _ = _orders(request)
    name = request.path_params["name"]
    try:
        data = read_picture(picture_folder(config.order_dir.parent, ctx), name, limit=MAX_PICTURE)
    except ValueError as error:
        raise InputError(str(error)) from None
    return Response(data, media_type=PICTURE_TYPES[name.rsplit(".", 1)[1]])


# -- the text as it would be printed ---------------------------------------------------------------------------

def printed(request: Request, articles: Articles, version: dict, texts: list[str], quotes: list[dict]) -> Response:
    """A working view (``print_parts``). Not a released edition."""
    return _page(request, "flow_print.html.j2", version=version, slug=request.path_params["slug"],
                 opinion=flowtext.opinion_line(flowtext.form_of(version["parser"])), **print_parts(articles, texts, quotes))


def print_parts(articles: Articles, texts: list[str], quotes: list[dict]) -> dict:
    """``blocks``, ``notes``, ``first`` (the number of the first note) and ``documents`` of a text as it would be printed: no links
    in the running text, numbered notes with a short reference, the documents at the end. A note with a line in the list of the
    sources keeps its number, and the list stands as it is; every other note is numbered on behind it."""
    notes, documents, read = [], {}, {}
    listed = {(line.number, line.address): line for text in texts for line in flowown.source_lines(text)}
    # behind every number of the list, also of an entry without a link
    last = max(int(number) for text in texts for number in re.findall(
        r"(?m)^[^\S\n]*(\d{1,4})[.)][^\S\n]", text[slice(*flowown.sources(text))])) if listed else 0

    def note(text: str) -> Markup:
        notes.append(text)
        return Markup("<sup>{}</sup>").format(last + len(notes))

    def numbered(number: int, text: str) -> Markup:
        line = next((one for (n, _), one in listed.items() if n == number and text.strip() == f"[{one.label}]({one.address})"), None)
        return inline(text) if line is None else Markup("{}<br>{}").format(_inline(line.label), re.sub(r"^https?://", "", line.address))

    def inline(text: str) -> Markup:
        if flowtext.interview_line(text):
            name, _, day = text.strip().removeprefix("—").strip().rpartition(", ")
            return Markup("— {}{}").format(name, note(f"{name}, Gespräch mit der Autorin, {_day(day)}."))
        out = Markup("")
        for words, address in _linked(text):
            if address is not None and words.isdecimal() and (int(words), address) in listed:
                out += Markup("<sup>{}</sup>").format(int(words))
                continue
            if address is not None and words.isdigit():     # a note without a line in the list: numbered here
                out += note(re.sub(r"^https?://", "", address))
                continue
            out += Markup(_CLAIM.sub(lambda m: str(cited(int(m[1]))), str(_inline(words))))
            if address is not None:
                out += note(re.sub(r"^https?://", "", address))
        return out.replace("</sup><sup>", Markup('</sup><sup class="auch">'))       # 1, 2 and not 12

    def cited(claim: int) -> Markup:
        if claim not in read:
            shown = _quotes(articles, [claim])[claim]["text"] is not None
            read[claim] = _source(articles, claim) if shown else None
        source = read[claim]
        if source is None:
            return note(f"A{claim}: Quelle gerade nicht verfügbar.")
        documents[source["sha256"]] = (f"{source['author']}: " if source["author"] else "") + \
            ", ".join(part for part in (source["title"], source["date"]) if part)
        return note(documents[source["sha256"]] + (f", S. {source['page']}" if source["page"] else "") + ".")

    blocks = []
    for at, text in enumerate(texts):
        blocks.append(as_html(text, inline, numbered))
        if at < len(quotes):
            quote = quotes[at]
            blocks.append(Markup("<blockquote>{}{}</blockquote>").format(
                HIDDEN if quote["text"] is None else escape(quote["text"]), cited(quote["claim"])))
    return {"blocks": blocks, "notes": notes, "first": last + 1, "documents": sorted(documents.values(), key=str.casefold)}


def routes() -> list[Route]:
    return [Route("/fliesstext/{slug}/bearbeiten", flow_edit), Route("/fliesstext/{slug}/zitat/{nr:nr}", quote_place),
            Route("/fliesstext/{slug}/zitate", offered_quotes),
            Route("/fliesstext/{slug}/zitat-holen", fetch_quote, methods=["POST"]),
            Route("/fliesstext/{slug}/nachtrag/{id}", delivered_page),
            Route("/fliesstext/{slug}/nachtrag/{id}/{decision}", decide_delivered, methods=["POST"]),
            Route("/fliesstext/{slug}/einordnung", file_article, methods=["POST"]),
            Route("/fliesstext/{slug}/dossier", dossier_page, methods=["GET", "POST"]),
            Route("/fliesstext/{slug}/freigeben", release, methods=["POST"]), Route("/bild/{name}", picture)]
