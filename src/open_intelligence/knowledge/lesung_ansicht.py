"""A result of a reading (ADR-083, point 6) as a person may see it now, and the flowing text made from it.

The kept result holds places, no quotes (``lesung_ablage``). ``View`` reads each quoted document again and takes the
words from there. An entry is **not shown at all** – not its statement, party or date either, only counted – if

- its document is not shown here now, or its text version is another one than the one that was read;
- a document counts as something else in the case now than its place needs (earlier law is no rule and no statement);
- its quote touches wording hidden here or in the public area;
- one of its fields repeats such wording, or that cannot be checked now;
- it compares entries of which one is not shown.

A paragraph of the text goes with any entry it names. What a session said in its own words about a passage that was
blocked later, without naming an entry of it, is not recognised (as in ADR-083). When a hidden wording is deleted for
good with its original, a result from before that is not shown any more: whether it holds the words cannot be told
(``Repeats``)."""

from __future__ import annotations

import re

from open_intelligence.cases import prior_law
from open_intelligence.data.original_store import StoreError
from open_intelligence.documents import source_text
from open_intelligence.knowledge import articles, flowown, flowtext, marks
from open_intelligence.knowledge.lesung import (LABEL_COVERED, MISSING, POSITIONS, QUOTED, ROLES, Dated, Document, ReadingError,
                                                Repeats, _hidden, before, covered, joined)
from open_intelligence.knowledge.lesung_bericht import (CITE, FOLLOWED, GROUPS, LINK, LINKS, MARK, PLACE, STANCE, _day,
                                                        bracketed, limits, paragraphs)
from open_intelligence.knowledge.store import TEXT_CHECK, KnowledgeError

VIEWS = (("text", "Lesefassung"), ("zeit", "Nach Zeit"), ("beteiligte", "Wer was wollte"),
         ("ergebnis", "Was hineinkam"), ("regeln", "Was im Gesetz steht"), ("bisher", "Bisher und neu"),
         ("luecken", "Nicht gefunden"))
_FIELDS = ("aussage", "bedeutung", "sprecher", "vorschrift", "gesucht", "thema")
NO_WORDING = {"neu": "Diese Vorschrift ist neu.", "kein_gesetz": "Bisher gab es dazu kein Gesetz.",
              "woanders": "Das stand bisher an anderer Stelle.", "nicht_gefunden": "Die alte Fassung liegt nicht vor."}
NOT_RECORDED = "Das bisherige Recht ist hier nicht erfasst."


class View(Dated):
    def __init__(self, knowledge, result: dict):
        self.k, self.result = knowledge, result
        self.case = result["auftrag"]["fall"]
        self.all = {e["nr"]: e for e in result["eintraege"]}
        self.documents: dict[str, Document] = {}
        self.versions: dict[str, int] = {}               # kennung: number of its text version (a page shows it)
        self.members: dict[str, dict] = {}
        self._ranges: dict[str, list] = {}
        self._load()
        self.by = self._visible()
        self.hidden = len(self.all) - len(self.by)
        self.compared = {e["position_nr"]: e for e in self.by.values() if e["typ"] == "abgleich"}

    # -- what may be shown ------------------------------------------------------------------------------

    @staticmethod
    def _places(e: dict) -> list[dict]:
        return ([e] if e["typ"] in QUOTED else []) + ([e["erstmals"], *before(e)] if e["typ"] == "regelung" else [])

    def _load(self) -> None:
        cited = {i["kennung"] for e in self.all.values() for i in self._places(e)}
        shas = {kennung[:12] for kennung in cited}
        with self._stores() as stores:
            for key, item in (marks.offered_documents(self.k.ctx, self.case, authority=self.k.authority)
                              | prior_law.offered(self.k.ctx, self.case, authority=self.k.authority)).items():
                sha = item["sha256"]
                if sha[:12] not in shas:
                    continue
                try:
                    version, text = self.k.stored_text(sha, item.get("json_pointer") or "", TEXT_CHECK)
                    ranges = _hidden(stores, sha, version["sha256"], text)
                except (KnowledgeError, StoreError, source_text.OriginalError):
                    continue
                kennung = f"{sha[:12]}-{version['sha256'][:12]}"
                if kennung not in cited:
                    continue        # the same text twice in the case: the last one counts, as in ``Reading``
                self.documents[kennung] = Document(kennung, key, ROLES[key[0]],
                                                   item["label"], item.get("date") or "", sha, covered(text, ranges),
                                                   version["representation"])
                self.versions[kennung], self.members[kennung], self._ranges[kennung] = version["id"], item, ranges

    def _visible(self) -> dict[int, dict]:
        texts = {nr: "\n".join([*(e[f] for f in _FIELDS if e.get(f)), (e.get("bisher_fehlt") or {}).get("gesucht", "")])
                 for nr, e in self.all.items()}
        standing = {nr for nr, e in self.all.items() if all(self._stands(item) for item in self._places(e))
                    and self._in_place(e)}
        # the words of a quote too: they may be hidden as a quote of another document
        quotes = {nr: [self.quote(item) for item in self._places(self.all[nr])] for nr in standing}
        self._repeats = Repeats(self.k, self.case, self.result["am"])
        self._repeats.look_up([*texts.values(), *(q for found in quotes.values() for q in found)])
        shown = {nr: e for nr, e in self.all.items() if nr in standing
                 and not any(map(self._repeats, [texts[nr], *quotes[nr]]))}
        return {nr: e for nr, e in shown.items() if e["typ"] != "abgleich"
                or e["position_nr"] in shown and all(n in shown for n in e["regelung_nrn"])}

    def _stands(self, item: dict) -> bool:
        d = self.documents.get(item["kennung"])
        return d is not None and item["ende"] <= len(d.text) \
            and not any(start < item["ende"] and item["start"] < end for start, end in self._ranges[d.kennung])

    def _in_place(self, e: dict) -> bool:
        """Whether every document quoted still counts in the case as what ``Reading`` asks for at its place."""
        def role(item: dict) -> str:
            return self.documents[item["kennung"]].role
        if e["typ"] != "regelung":
            return e["typ"] not in QUOTED or role(e) != "recht"
        wanted = "recht" if e.get("bisher") else MISSING.get((e.get("bisher_fehlt") or {}).get("art"))
        return role(e) == role(e["erstmals"]) == "version" and all(role(item) == wanted for item in before(e))

    def last_versions(self) -> set[str]:
        """Those of the day of the reading: a version blocked since does not make an earlier one the law."""
        return set(self.result["letzte_fassungen"])

    def readings_reported(self) -> bool:
        """Whether the session said it did three readings and a check, and no entry is left unchecked. Its word,
        not a proof."""
        return {"lesegang_1", "lesegang_2", "lesegang_3", "pruefung"} <= set(self.result["gemeldet"]) \
            and all(e.get("pruefung", "offen") != "offen" for e in self.all.values())

    def label(self, kennung: str) -> str:
        label = self.documents[kennung].label
        return LABEL_COVERED if self._repeats(label) else label

    def quote(self, item: dict) -> str:
        return joined(self.documents[item["kennung"]].text[item["start"]:item["ende"]])

    # -- rows ---------------------------------------------------------------------------------------------

    def _source(self, item: dict) -> dict:
        d = self.documents[item["kennung"]]
        return {"zitat": self.quote(item), "dokument": self.label(d.kennung), "datum": d.date,
                "seite": d.page(item["start"]), "ziel": f"/textfassung/{self.versions[d.kennung]}?von={item['start']}"
                                                         f"&bis={item['ende']}#beleg"}

    def row(self, e: dict) -> dict:
        """An entry with its quote and what belongs to it, for a page."""
        row = {"nr": e["nr"], "typ": e["typ"], "aussage": e["aussage"], "thema": e.get("thema") or "",
               "pruefung": MARK[e.get("pruefung", "offen")], "gesucht": e.get("gesucht")}
        if e["typ"] in QUOTED:
            row.update(self._source(e))
        if e["typ"] == "regelung":
            reason = self.by.get(e.get("begruendung_nr"))
            row.update(vorschrift=e.get("vorschrift"), bedeutung=e.get("bedeutung"), frueher=self.former(e),
                       zuerst=self._source(e["erstmals"]), datum=self.document(e["erstmals"]["kennung"]).date,
                       begruendung={**self._source(reason), "nr": reason["nr"]} if reason else None,
                       begruendung_gesperrt=e.get("begruendung_nr") is not None and reason is None,
                       bisher=self._before(e))
        if e["typ"] in POSITIONS:
            row.update(wer=self.party(e), laut_register=e["sprecher_beleg"] == "register", art=STANCE[e["art"]],
                       datum=self.date_of(e), anlage=bool(e.get("anlage")))
            compared = self.compared.get(e["nr"])
            if compared:
                row.update(ergebnis=self.outcome(compared), abgleich=compared["aussage"],
                           regeln=compared["regelung_nrn"])
            elif any(c["typ"] == "abgleich" and c["position_nr"] == e["nr"] for c in self.all.values()):
                row["ergebnis_gesperrt"] = True
        return row

    def _before(self, e: dict) -> dict:
        """What the law said before a rule: its wording and which text of it that is, or the one sentence that says why
        there is none (``satz``), with the quote that shows it. Without either the result does not say."""
        missing = e.get("bisher_fehlt") or {}
        found = {"satz": None if e.get("bisher") else NO_WORDING.get(missing.get("art"), NOT_RECORDED),
                 "art": missing.get("art") or ("bisher" if e.get("bisher") else ""), "gesucht": missing.get("gesucht")}
        for item in before(e):
            found.update(self._source(item))
            if page := prior_law.page_of(self.members[item["kennung"]].get("link")) \
                    if self.documents[item["kennung"]].role == "recht" else None:
                state = prior_law.state_in(self.documents[item["kennung"]].text)
                found.update(link=page.link, archiv=bool(page.taken), hinweis=prior_law.NOT_OFFICIAL,
                             stand="" if self._repeats(state) else state)
        return found

    @staticmethod
    def party(e: dict) -> str:
        return "Verfasser unklar" if e["sprecher_beleg"] == "unklar" else e["sprecher"]

    def outcome(self, compared: dict) -> str:
        if self.by[compared["position_nr"]]["art"] != "forderung":
            return FOLLOWED[compared["ergebnis"]]
        return dict(GROUPS)[self.group(compared, self.by)] \
            + (" (das Gesetz regelt das Gegenteil)" if compared["ergebnis"] == "gegenlaeufig" else "")

    def themes(self) -> list[str]:
        return sorted({e["thema"] for e in self.by.values() if e.get("thema")}, key=str.casefold)

    def parties(self) -> list[str]:
        return sorted({self.party(e) for e in self.by.values() if e["typ"] in POSITIONS}, key=str.casefold)

    def outcomes(self) -> list[tuple[str, str, int]]:
        """Per result of a demand (key, name, how many), over everything shown."""
        found = [self.group(c, self.by) for c in self.compared.values()
                 if self.by[c["position_nr"]]["art"] == "forderung"]
        return [(key, name, found.count(key)) for key, name in GROUPS]

    def listed(self, view: str, *, theme: str = "", party: str = "", outcome: str = "") -> list[dict]:
        """The entries of a view in its order (``row`` makes a page's row of one)."""
        entries = [e for e in self.by.values() if (not theme or e.get("thema") == theme)
                   and (not party or e["typ"] in POSITIONS and self.party(e) == party)]
        positions = [e for e in entries if e["typ"] in POSITIONS]
        if view == "zeit":
            def day(e):
                return self.document(e["erstmals"]["kennung"]).date if e["typ"] == "regelung" else self.date_of(e)
            order = {"regelung": 0, "vorgang": 1}
            return sorted((e for e in entries if e["typ"] in QUOTED),
                          key=lambda e: (day(e) or "9999", order.get(e["typ"], 2), e["nr"]))
        if view == "beteiligte":
            return sorted(positions, key=lambda e: (self.party(e).casefold(), self.date_of(e), e["nr"]))
        if view == "ergebnis":
            order = [key for key, _ in GROUPS]
            found = [(self.group(self.compared[e["nr"]], self.by), e) for e in positions
                     if e["art"] == "forderung" and e["nr"] in self.compared]
            return [e for key, e in sorted(found, key=lambda f: (order.index(f[0]), self.party(f[1]).casefold(),
                                                                 f[1]["nr"])) if not outcome or key == outcome]
        if view in ("regeln", "bisher"):
            return sorted((e for e in entries if e["typ"] == "regelung"), key=lambda e: (self.former(e), e["nr"]))
        if view == "luecken":
            return [e for e in entries if e["typ"] == "fehlen"]
        raise ReadingError("diese Ansicht gibt es nicht")

    # -- the text -----------------------------------------------------------------------------------------

    def limits(self) -> list[str]:
        entries = list(self.all.values())
        return limits(self.result["umfang"], sum(e.get("pruefung", "offen") != "offen" for e in entries),
                      len(entries), self.result["zitierte_dokumente"])

    def paragraphs(self) -> list[str | None]:
        """The text of the session by paragraph, places unfilled; None for one that may not be shown now."""
        def words(block: str) -> str:
            return LINK.sub("", PLACE.sub("", block))
        shown = [None if any(int(n) not in self.by for p in (CITE, LINK) for n in p.findall(block))
                 or self._repeats(words(block)) else block for block in paragraphs(self.result["text"])]
        if self._repeats("\n".join(words(block) for block in shown if block)):     # runs across paragraphs
            return [None] * len(shown)
        return shown

    def flow_body(self, claim_of) -> tuple[str, int]:
        """(the body of a flowing text, how many paragraphs were left out because they may not be shown).
        ``claim_of(entry)`` gives the verbatim claim that locks the quote of an entry."""
        shown = self.paragraphs()
        if not shown or shown[0] is None:
            raise ReadingError("der Titel der Lesefassung ist gesperrt; daraus entsteht kein Text")
        kept = [LINKS.sub(_numbers, block) for block in shown if block is not None
                and not ((place := PLACE.fullmatch(block)) and self._repeats(self._origin(self.by[int(place[1])])))]
        if any(CITE.search(block) and not PLACE.fullmatch(block) for block in kept):
            raise ReadingError("ein Zitat der Lesefassung steht nicht als eigener Absatz")
        body = "\n\n".join(CITE.sub(lambda m: f"[[A{claim_of(self.by[int(m[1])])}]]", block) for block in kept)
        origin = "- **Nummern:** Eine Angabe wie Nr. 12 meint den Eintrag mit dieser Nummer im Rechercheauftrag vom " \
                 f"{_day(self.result['auftrag']['am'][:10])}, Ergebnis {self.result['nummer']}."
        return "\n".join([body, "", flowtext.LIMITS, "", *self.limits(), origin]) + "\n", \
            len(shown) - len(kept)

    def to_flow(self, slug: str, *, actor: str, form: str = "bericht") -> int:
        """Make a flowing text (ADR-082) of the text of this result: its quotes become verbatim claims, each
        checked anew by the knowledge store, and stand locked in the text. Returns how many paragraphs were left
        out. Nothing is made if the article exists or the text would be refused."""
        store = articles.Articles(self.k)
        if not articles._SLUG.fullmatch(slug or ""):
            raise ReadingError("der Kurzname besteht aus Kleinbuchstaben, Ziffern und Bindestrichen")
        with self.k._db() as db:
            if db.execute("SELECT 1 FROM articles WHERE slug = ?", (slug,)).fetchone():
                raise ReadingError("ein Text mit diesem Kurznamen besteht schon")
        body, _ = self.flow_body(lambda e: 1)                # the text itself, before any claim is made
        if articles.flow_problems(body) or articles.holds_placeholder(body):
            raise ReadingError("die Lesefassung hält die Regeln eines Fließtexts nicht ein")
        made: dict[int, int] = {}

        def claim_of(e: dict) -> int:
            if e["nr"] not in made:
                made[e["nr"]] = self._claim(e, actor)
            return made[e["nr"]]
        body, left_out = self.flow_body(claim_of)
        title = body.split("\n", 1)[0].removeprefix("#").strip()
        store.create(slug, title=title, actor=actor, flow=form, body=body, tools=self.result["hilfsmittel"])
        return left_out

    # -- a new version of an article ----------------------------------------------------------------------

    def anew(self, packed) -> str:
        """The article this result makes of the version ``packed`` (``Orders.packed``) was taken from: what had to
        stay is back at its marks, the notes are numbered on, and a new quote stands as ``> {{12}}``. Refuses if anything
        of it may not be shown now: an article with a hole is no new version."""
        shown = self.paragraphs()
        if not shown or any(block is None for block in shown):
            raise ReadingError("ein Teil der neuen Fassung stützt sich auf eine Stelle, die inzwischen gesperrt oder "
                               "gerade nicht prüfbar ist; lege einen neuen Auftrag an")
        body = packed.unpack("\n\n".join(shown))
        first, end = flowown.sources(body)
        lines = re.findall(r"(?m)^(\d{1,4})\. \[([^\[\]\n]*)\]\((https?://[^\s()<>\"]+)\)", body[first:end])
        # a line that names a page its address does not hold stands for that page only, not for another place there
        paged = {number for number, label, address in lines if re.search(r"Seite\s\d", label) and "#page=" not in address}
        found = {address: int(number) for number, address in [
            *((number, address) for number, _, address in lines), *flowown.NOTE.findall(body)] if number not in paged}
        listed = [int(n) for n in re.findall(r"(?m)^(\d{1,4})\. ", body[first:end])]
        new, last = [], max([0, *found.values(), *listed])

        def note(match) -> str:
            nonlocal last
            out = ""
            for number in LINK.findall(match[0]):
                e = self.by[int(number)]
                address, label = self._address(e)
                if address is None:
                    out += f" ({' '.join(label.split())})"
                    continue
                if address not in found:
                    last += 1
                    found[address] = last
                    new.append(f"{last}. [{label}]({address})")
                out += f"[{found[address]}]({address})"
            return out
        body = re.sub(rf"[ ]?{LINKS.pattern}", note, body)
        if new:
            first, end = flowown.sources(body)
            lines = [first + m.end() for m in re.finditer(r"(?m)^\d{1,4}\. .*$", body[first:end])]
            if lines:           # behind the last source, whatever follows the list
                body = f"{body[:lines[-1]]}\n{chr(10).join(new)}{body[lines[-1]:]}"
            else:
                body = body[:end].rstrip("\n") + ("" if first < end else f"\n\n{flowown.SOURCES}") + "\n\n" \
                    + "\n".join(new) + "\n\n" + body[end:]
        return body.rstrip("\n") + "\n"

    def _address(self, e: dict) -> tuple[str | None, str]:
        """(the public web address of the place an entry quotes, how the list of sources names it)."""
        d = self.documents[e["kennung"]]
        link, page = str(self.members[d.kennung].get("link") or ""), d.page(e["start"])
        label = re.sub(r"[\[\]()<>*_`|]", " ", self.label(d.kennung))
        if not flowown.ADDRESS.fullmatch(link):
            return None, label
        if page and (".pdf" in link or "/blob/" in link):
            link, label = f"{link}#page={page}", f"{label}, PDF-Seite {page}"
        return link, " ".join(label.split())

    def into_article(self, orders, *, actor: str) -> dict:
        """Take the new version over: its new quotes become verbatim claims and stand locked. The person's decision."""
        order, number = self.result["auftrag"], self.result["nummer"]
        if orders.offered(orders.get(order["id"])) != number:
            raise ReadingError("diese Fassung passt nicht mehr zum Artikel, oder du hast schon entschieden")
        version, packed, seo, limits = orders.packed(order["artikel"])
        if version["number"] != self.result["artikel_version"]:         # saved in this very moment, from elsewhere
            raise ReadingError("diese Fassung passt nicht mehr zum Artikel, oder du hast schon entschieden")
        text = self.anew(packed)
        for cited in CITE.findall(text):
            if self._repeats(self._origin(self.quoted(int(cited)))):
                raise ReadingError("der Name einer Quelle enthält gesperrten Wortlaut")
        body = CITE.sub(lambda m: f"[[A{self.locked(int(m[1]), actor=actor)}]]", text)
        body = flowtext.with_seo(flowtext.with_limits(body, limits, version["number"]), seo)
        tools = "; ".join(dict.fromkeys(part for part in (version["tools"], self.result["hilfsmittel"]) if part))
        saved = articles.Articles(self.k).save(order["artikel"], body, actor=actor, origin="imported", tools=tools,
                                               basis=version["number"], source_name=f"Rechercheauftrag {order['id'][:8]}")
        orders.decide(order["id"], number, actor=actor, version=saved["number"])
        return saved

    def quoted(self, number: int, part: str = "") -> dict:
        """The entry ``number`` if it has a quote that may be shown now; one answer for every other number. ``part``
        "bisher": in its place the quote that shows what the law said before (``before``)."""
        e = self.by.get(number)
        items = {"": [e], "bisher": before(e)}.get(part, []) if e is not None and e["typ"] in QUOTED else []
        if not items:
            raise ReadingError("diesen Eintrag gibt es nicht, er hat kein Zitat, oder er ist gesperrt oder gerade "
                               "nicht prüfbar")
        return items[0]

    def open_text(self, slug: str) -> tuple[dict, str]:
        """(version, body) of the flowing text ``slug`` if a quote can be put into it as it stands: saving it
        unchanged would be refused for nothing (a hidden place, a quote that is no locked quote any more)."""
        store = articles.Articles(self.k)
        version, _, body = store.editable(slug)
        if version is None or flowtext.form_of(version["parser"]) is None:
            raise ReadingError("dieser Artikel ist kein Fließtext")
        if version["protected"]:
            raise ReadingError("im Text steht eine gesperrte Stelle; bearbeite ihn zuerst")
        passages = articles.read(body)[1]
        store._protect(body, passages)
        store._protect_flow(body, passages)
        return version, body

    def into_text(self, number: int, slug: str, place: int, *, actor: str, basis: int, part: str = "") -> str:
        """Put the quote of an entry, locked, after passage ``place`` of the flowing text ``slug``: a new version,
        made from version ``basis``, which the person saw. Its claim is made last, when nothing found speaks against
        it; if the text is saved elsewhere in that moment, the claim stays in the case and the next try uses it.
        Returns the text up to the new quote."""
        self.quoted(number, part)
        version, body = self.open_text(slug)
        if version["number"] != basis:
            raise ReadingError("der Text hat inzwischen eine neuere Version; Seite neu laden")
        if place not in {p["position"] for p in articles.quote_places(body)}:
            raise ReadingError("an dieser Stelle kann kein Zitat stehen; Seite neu laden")
        claim = self.locked(number, actor=actor, part=part)
        made = articles.with_quote(body, place, claim)
        articles.Articles(self.k).save(slug, made, actor=actor, basis=basis)
        return made[:articles.read(made)[1][place]["end"]]

    def locked(self, number: int, *, actor: str, part: str = "") -> int:
        """The claim a flowing text cites for the quote of an entry (made now unless the case has it). It stays in the
        case, also if no text cites it in the end."""
        e = self.quoted(number, part)
        if self._repeats(self._origin(e)):
            raise ReadingError("der Name der Quelle enthält gesperrten Wortlaut")
        return self._claim(e, actor)

    def _origin(self, e: dict) -> str:
        """How the claim of the quote of ``e`` names its source."""
        d = self.documents[e["kennung"]]
        return self.k._attribution_name(d.sha256, self.members[d.kennung].get("json_pointer") or "", self._case_of(d))

    def _case_of(self, d: Document) -> str:
        """The case the claim of a quote belongs to: earlier law is no document of the case's evidence, so to none."""
        return "" if d.role == "recht" else self.case

    def _claim(self, e: dict, actor: str) -> int:
        """The verbatim claim of the quote of ``e``: the case's own if a flowing text can cite it, else a new
        one."""
        d, quote = self.documents[e["kennung"]], self.quote(e)
        pointer = self.members[e["kennung"]].get("json_pointer") or ""
        text = self.k.verbatim_text(f"Laut {self._origin(e)}", quote)
        same = [n for n in self.k.verbatim_at(self.versions[d.kennung], e["start"], e["ende"])
                if self.k.claim(n)["text"] == text] if d.role == "recht" else \
            [c["id"] for c in self.k.claims(case=self.case) if c.get("rendering") == "woertlich" and c["text"] == text]
        statuses, rests = self.k.statuses(same), self.k.rests_on(same)
        store = articles.Articles(self.k)
        for claim in same:
            if rests[claim]["originals"] == [d.sha256] and store._locked_quote(claim, status=statuses[claim]) is None:
                return claim
        return self.k.add_verbatim_claim(sha256=d.sha256, pointer=pointer, quote=quote, actor=actor,
                                         case=self._case_of(d))["claim"]


def _numbers(match) -> str:
    """The entries a sentence rests on, as plain text: a flowing text holds no link into the pages of a result."""
    return bracketed(match, lambda n: f"Nr. {n}")
