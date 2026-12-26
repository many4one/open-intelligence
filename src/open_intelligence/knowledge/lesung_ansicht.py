"""A result of a reading (ADR-083, point 6) as a person may see it now, and the flowing text made from it.

The kept result holds places, no quotes (``lesung_ablage``). ``View`` reads each quoted document again and takes the
words from there. An entry is **not shown at all** – not its statement, party or date either, only counted – if

- its document is not shown here now, or its text version is another one than the one that was read;
- its quote touches wording hidden here or in the public area;
- one of its fields repeats such wording, or that cannot be checked now;
- it compares entries of which one is not shown.

A paragraph of the text goes with any entry it names. What a session said in its own words about a passage that was
blocked later, without naming an entry of it, is not recognised (as in ADR-083)."""

from __future__ import annotations

import re

from open_intelligence.data.original_store import StoreError
from open_intelligence.documents import source_text
from open_intelligence.knowledge import articles, flowtext, marks
from open_intelligence.knowledge.lesung import (LABEL_COVERED, POSITIONS, QUOTED, Dated, Document, ReadingError,
                                                Repeats, _hidden, covered, joined)
from open_intelligence.knowledge.lesung_bericht import (CITE, FOLLOWED, GROUPS, LINK, LINKS, MARK, PLACE, STANCE, _day,
                                                        bracketed, limits, paragraphs)
from open_intelligence.knowledge.store import TEXT_CHECK, KnowledgeError

VIEWS = (("text", "Lesefassung"), ("zeit", "Nach Zeit"), ("beteiligte", "Wer was wollte"),
         ("ergebnis", "Was hineinkam"), ("regeln", "Was im Gesetz steht"), ("luecken", "Nicht gefunden"))
_FIELDS = ("aussage", "bedeutung", "sprecher", "vorschrift", "gesucht", "thema")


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
        return ([e] if e["typ"] in QUOTED else []) + ([e["erstmals"]] if e["typ"] == "regelung" else [])

    def _load(self) -> None:
        cited = {i["kennung"] for e in self.all.values() for i in self._places(e)}
        shas = {kennung[:12] for kennung in cited}
        with self._stores() as stores:
            for key, item in marks.offered_documents(self.k.ctx, self.case, authority=self.k.authority).items():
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
                self.documents[kennung] = Document(kennung, key, "version" if key[0] == "T" else "source",
                                                   item["label"], item.get("date") or "", sha, covered(text, ranges),
                                                   version["representation"])
                self.versions[kennung], self.members[kennung], self._ranges[kennung] = version["id"], item, ranges

    def _visible(self) -> dict[int, dict]:
        texts = {nr: "\n".join(e[f] for f in _FIELDS if e.get(f)) for nr, e in self.all.items()}
        standing = {nr for nr, e in self.all.items() if all(self._stands(item) for item in self._places(e))}
        # the words of a quote too: they may be hidden as a quote of another document
        quotes = {nr: [self.quote(item) for item in self._places(self.all[nr])] for nr in standing}
        self._repeats = Repeats(self.k, self.case)
        self._repeats.look_up([*texts.values(), *(q for found in quotes.values() for q in found)])
        shown = {nr: e for nr, e in self.all.items() if nr in standing
                 and not any(map(self._repeats, [texts[nr], *quotes[nr]]))}
        return {nr: e for nr, e in shown.items() if e["typ"] != "abgleich"
                or e["position_nr"] in shown and all(n in shown for n in e["regelung_nrn"])}

    def _stands(self, item: dict) -> bool:
        d = self.documents.get(item["kennung"])
        return d is not None and item["ende"] <= len(d.text) \
            and not any(start < item["ende"] and item["start"] < end for start, end in self._ranges[d.kennung])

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
                       begruendung_gesperrt=e.get("begruendung_nr") is not None and reason is None)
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
        if view == "regeln":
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

    def quoted(self, number: int) -> dict:
        """The entry ``number`` if it has a quote that may be shown now; one answer for every other number."""
        e = self.by.get(number)
        if e is None or e["typ"] not in QUOTED:
            raise ReadingError("diesen Eintrag gibt es nicht, er hat kein Zitat, oder er ist gesperrt oder gerade "
                               "nicht prüfbar")
        return e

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

    def into_text(self, number: int, slug: str, place: int, *, actor: str, basis: int) -> str:
        """Put the quote of an entry, locked, after passage ``place`` of the flowing text ``slug``: a new version,
        made from version ``basis``, which the person saw. Its claim is made last, when nothing found speaks against
        it; if the text is saved elsewhere in that moment, the claim stays in the case and the next try uses it.
        Returns the text up to the new quote."""
        e = self.quoted(number)
        version, body = self.open_text(slug)
        if version["number"] != basis:
            raise ReadingError("der Text hat inzwischen eine neuere Version; Seite neu laden")
        if place not in {p["position"] for p in articles.quote_places(body)}:
            raise ReadingError("an dieser Stelle kann kein Zitat stehen; Seite neu laden")
        if self._repeats(self._origin(e)):
            raise ReadingError("der Name der Quelle enthält gesperrten Wortlaut")
        claim = self._claim(e, actor)
        made = articles.with_quote(body, place, claim)
        articles.Articles(self.k).save(slug, made, actor=actor, basis=basis)
        return made[:articles.read(made)[1][place]["end"]]

    def _origin(self, e: dict) -> str:
        """How the claim of the quote of ``e`` names its source."""
        d = self.documents[e["kennung"]]
        return self.k._attribution_name(d.sha256, self.members[d.kennung].get("json_pointer") or "", self.case)

    def _claim(self, e: dict, actor: str) -> int:
        """The verbatim claim of the quote of ``e``: the case's own if a flowing text can cite it, else a new
        one."""
        d, quote = self.documents[e["kennung"]], self.quote(e)
        pointer = self.members[e["kennung"]].get("json_pointer") or ""
        text = self.k.verbatim_text(f"Laut {self._origin(e)}", quote)
        same = [c["id"] for c in self.k.claims(case=self.case) if c.get("rendering") == "woertlich"
                and c["text"] == text]
        statuses, rests = self.k.statuses(same), self.k.rests_on(same)
        store = articles.Articles(self.k)
        for claim in same:
            if rests[claim]["originals"] == [d.sha256] and store._locked_quote(claim, status=statuses[claim]) is None:
                return claim
        return self.k.add_verbatim_claim(sha256=d.sha256, pointer=pointer, quote=quote, actor=actor,
                                         case=self.case)["claim"]


def _numbers(match) -> str:
    """The entries a sentence rests on, as plain text: a flowing text holds no link into the pages of a result."""
    return bracketed(match, lambda n: f"Nr. {n}")
