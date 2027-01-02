"""The tray between the Redaktion and a Claude session (ADR-083, point 6): orders, how far they are, their results.

A folder of the operator beside the store, one part per workspace. An order is what a person wrote; a result is the
checked entries of a reading and the text of its Lesefassung. **No quote is kept here**: only its place (document, text
version, characters). Whoever shows a result reads the words again in the stored original (``lesung_ansicht``), so a
block counts at once. What a session said in its own words does lie here and is not reached by a later deletion;
it is never shown while its place may not be.

Every rule about an order is here, for the Redaktion and the command line alike. Nothing in this folder is trusted:
a file that is not what this module writes is said to be unreadable."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import uuid

from open_intelligence.cases.store import CaseStore
from open_intelligence.data import protection
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import fsync_directory
from open_intelligence.knowledge import articles, flowown, flowtext, lesung_bericht
from open_intelligence.knowledge.lesung import (CHECKED, KINDS, MISSING, POSITIONS, PROVIDER_URL, QUOTED, RESULTS, SPEAKER, STANCES,
                                                Reading, ReadingError, Repeats)
from open_intelligence.knowledge.store import KnowledgeError

FOLDER = "rechercheauftraege"
STEPS = {"abgeholt": "abgeholt", "lesegang_1": "erster Lesegang", "lesegang_2": "zweiter Lesegang",
         "lesegang_3": "dritter Lesegang", "pruefung": "Prüfer liest nach"}
MAX_QUESTION = 4_000
MAX_FILE = 32 * 1024 * 1024
_ID = re.compile(r"[0-9a-f]{32}")
_RESULT = re.compile(r"ergebnis-([0-9]{1,4})\.json")
_FOLLOWUP = re.compile(r"nachfrage-([0-9]{1,4})\.json")
_KENNUNG = re.compile(r"[0-9a-f]{12}-[0-9a-f]{12}")
_TEXTS = ("aussage", "bedeutung", "sprecher", "vorschrift", "gesucht", "thema", "datum")
# What is kept of an entry, by its type. Nothing else reaches the file: it could be wording nobody looks for there.
_COMMON, _PLACE = {"nr", "typ", "thema", "aussage", "pruefung"}, {"kennung", "start", "ende"}
KEPT = {"regelung": _COMMON | _PLACE | {"vorschrift", "bedeutung", "begruendung_nr", "erstmals", "bisher",
                                             "bisher_fehlt"},
        "vorgang": _COMMON | _PLACE, "abgleich": _COMMON | {"position_nr", "regelung_nrn", "ergebnis"},
        "fehlen": _COMMON | {"gesucht"},
        **{kind: _COMMON | _PLACE | {"sprecher", "sprecher_beleg", "art", "anlage", "datum"} for kind in POSITIONS}}
EXTENT = {"dokumente": int, "nicht_erlaubt": int, "gesperrt": int, "unlesbar": int, "fassungen": int,
          "spaetere_fassung": bool}


def beside(store) -> Path:
    """The folder of the orders of a store, where the Redaktion and the session both look."""
    return Path(store).resolve().parent / FOLDER


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Orders:
    """The orders of one workspace."""

    def __init__(self, knowledge, folder):
        self.k = knowledge
        if not knowledge.ctx.is_private:
            raise ReadingError("Rechercheaufträge gibt es nur in einem Arbeitsbereich")
        self.folder = Path(folder) / knowledge.ctx.directory.name

    # -- files ----------------------------------------------------------------------------------------

    def _place(self, order: str) -> Path:
        if not isinstance(order, str) or not _ID.fullmatch(order):
            raise ReadingError("diesen Rechercheauftrag gibt es hier nicht")
        for path in (self.folder.parent, self.folder, self.folder / order):
            if path.is_symlink():
                raise ReadingError("der Ordner der Rechercheaufträge darf keine Verknüpfung sein")
        return self.folder / order

    @staticmethod
    def folders(*paths: Path) -> None:
        """Make these folders beside the store where they are missing, each inside the one before; never through a link."""
        for path in paths:
            try:
                if path.is_symlink():
                    raise ReadingError("ein Ordner neben dem Bestand darf keine Verknüpfung sein")
                path.mkdir(mode=0o700, exist_ok=True)
            except OSError:
                raise ReadingError(f"der Ordner {path.name} neben dem Bestand ist nicht benutzbar") from None

    @staticmethod
    def _read(path: Path) -> dict | None:
        """The JSON object in ``path``; None if there is no file. A link, too much or anything else refuses."""
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError:
            return None
        except OSError:
            raise ReadingError(f"{path.name} ist nicht lesbar") from None
        try:
            with os.fdopen(fd, "rb") as handle:
                raw = handle.read(MAX_FILE + 1)
            data = json.loads(raw.decode("utf-8")) if len(raw) <= MAX_FILE else None
            json.dumps(data, ensure_ascii=False).encode("utf-8")        # half a character could not be shown
        except (OSError, ValueError, RecursionError):
            data = None
        if not isinstance(data, dict):
            raise ReadingError(f"{path.name} ist nicht lesbar")
        return data

    @staticmethod
    def _write(path: Path, data: dict, *, new: bool) -> None:
        """Whole or not at all. ``new``: a name that exists is never replaced."""
        body = json.dumps(data, ensure_ascii=False, indent=1).encode("utf-8")
        if len(body) > MAX_FILE:
            raise ReadingError("das ist für einen Rechercheauftrag zu groß")
        temp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
        try:
            with os.fdopen(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as handle:
                handle.write(body)
                handle.flush()
                os.fsync(handle.fileno())
            if new:
                os.link(temp, path)
            else:
                os.replace(temp, path)
        except FileExistsError:
            raise ReadingError("das gibt es schon; bitte neu laden") from None
        finally:
            temp.unlink(missing_ok=True)
        fsync_directory(path.parent)

    # -- orders ---------------------------------------------------------------------------------------

    def _level(self) -> None:
        if not protection.allows(self.k.ctx.protection, protection.Endpoint.EXTERNAL):
            raise ReadingError("die Schutzstufe dieses Arbeitsbereichs lässt keine externe KI zu; eine Claude-Sitzung "
                               "darf hier nichts lesen")

    def _may_go_out(self, question: str, case: str, written: str = "") -> None:
        """An order is read by an external model: the level must allow that, and the question repeats nothing hidden.
        ``written``: when it was placed, unless that is now."""
        self._level()
        if articles.plain_field_obstacles(self.k.ctx, self.k.authority, {"die Frage": question}, own=False) \
                or Repeats(self.k, case, written)(question):
            raise ReadingError("die Frage wiederholt gesperrten Wortlaut, oder das lässt sich gerade nicht prüfen")

    def may_be_asked(self, case: str, question: str) -> str:
        """The question as an order keeps it; refused if no order of it may be placed for this case."""
        question = (question or "").replace("\r\n", "\n").strip()
        if not question or len(question) > MAX_QUESTION:
            raise ReadingError(f"die Frage braucht 1 bis {MAX_QUESTION} Zeichen")
        CaseStore(self.k.ctx).get(case)
        self._may_go_out(question, case)
        return question

    def place(self, case: str, question: str, *, actor: str, article: str = "", shorten: bool = False) -> str:
        """A new order in the tray. Returns its id. ``article``: the flowing text the answer belongs into; then the
        result is a new version of it (``deliver``). ``shorten``: the order only makes it shorter, so the answer comes without entries.
        Only a draft goes to a session: a released text gets one of the same words, and the release stays with its version."""
        version = self.packed(article)[0] if article else None   # what stands against it is said now, to the person, not later to the session
        question = self.may_be_asked(case, question)
        if version and version["status"] == "approved":
            store = articles.Articles(self.k)
            body = store.editable(article)[2]
            end = "\n" if body.endswith("\n\n") else "\n\n"      # a version has to differ from the one before, here by an empty line
            store.save(article, body.rstrip("\n") + end, actor=actor, basis=version["number"])
        elif version and version["status"] not in articles.FLOW_DRAFT_STATUSES:
            raise ReadingError("dieser Artikel ist zurückgezogen; nur ein Entwurf geht an eine Claude-Sitzung. Ändere und speichere ihn zuerst")
        order = uuid.uuid4().hex
        place = self._place(order)
        self.folders(self.folder.parent, self.folder, place)
        self._write(place / "auftrag.json", {"fall": case, "frage": question, "von": actor, "am": _now(),
                                             **({"artikel": article} if article else {}),
                                             **({"kuerzen": True} if article and shorten else {})}, new=True)
        return order

    def shown(self, orders: list[dict]) -> list[dict]:
        """The orders for a page: a question that repeats wording hidden now, or cannot be checked, is covered."""
        repeats = {case: Repeats(self.k, case) for case in {o["fall"] for o in orders}}
        return [{**o, "frage": articles.HIDDEN} if repeats[o["fall"]].of(o["am"])(o["frage"]) else o for o in orders]

    def get(self, order: str) -> dict:
        """The order with its state: ``abgelegt``, a step of ``STEPS``, ``zurueckgezogen`` or ``fertig``."""
        place = self._place(order)
        data = self._read(place / "auftrag.json")
        if data is None or not all(isinstance(data.get(f), str) for f in ("fall", "frage", "von", "am")):
            raise ReadingError("diesen Rechercheauftrag gibt es hier nicht")
        step = self._read(place / "stand.json") or {}
        withdrawn = (place / "zurueckgezogen.json").exists()
        numbers = self._numbers(place)
        state = "fertig" if numbers else "zurueckgezogen" if withdrawn else \
            step["schritt"] if isinstance(step.get("schritt"), str) and step["schritt"] in STEPS else "abgelegt"
        since = step.get("am") if state in STEPS and isinstance(step.get("am"), str) else data["am"]
        return {"id": order, **{f: data[f] for f in ("fall", "frage", "von", "am")}, "stand": state, "seit": since,
                "ergebnisse": numbers, "gemeldet": self._reported(step),
                "artikel": data["artikel"] if isinstance(data.get("artikel"), str) else "", "kuerzen": data.get("kuerzen") is True}

    @staticmethod
    def _reported(step: dict) -> list[str]:
        given = step.get("gemeldet")
        return [s for s in STEPS if s in given] if isinstance(given, list) else []

    @staticmethod
    def _numbers(place: Path) -> list[int]:
        return sorted(int(m[1]) for name in os.listdir(place) if (m := _RESULT.fullmatch(name)))

    def all(self) -> tuple[list[dict], int]:
        """(the orders, newest first, how many folders could not be read)."""
        if self.folder.is_symlink() or not self.folder.is_dir():
            return [], 0
        found, lost = [], 0
        for name in sorted(os.listdir(self.folder)):
            if not _ID.fullmatch(name):
                continue
            try:
                found.append(self.get(name))
            except (ReadingError, OSError):
                lost += 1
        return sorted(found, key=lambda o: (o["am"], o["id"]), reverse=True), lost

    def withdraw(self, order: str, *, actor: str) -> dict:
        """Take an order back and return it as it was. One whose result the article has outgrown would be handed to every
        session again: it is closed by leaving that result."""
        found = self.get(order)
        if self.outdated(found):
            self.decide(order, found["ergebnisse"][-1], actor=actor, version=None)
        elif found["stand"] in ("fertig", "zurueckgezogen"):
            raise ReadingError("dieser Rechercheauftrag ist schon fertig oder zurückgezogen")
        else:
            self._write(self._place(order) / "zurueckgezogen.json", {"von": actor, "am": _now()}, new=True)
        return found

    def _running(self, order: str) -> dict:
        found = self.get(order)
        if found["stand"] == "zurueckgezogen":
            raise ReadingError("dieser Rechercheauftrag wurde zurückgezogen")
        if found["artikel"] and found["ergebnisse"] and self.decided(order, found["ergebnisse"][-1]):
            raise ReadingError("dieser Rechercheauftrag ist erledigt: Über sein letztes Ergebnis wurde entschieden")
        return found

    # -- an order for an article ------------------------------------------------------------------------

    def packed(self, slug: str) -> tuple[dict, flowown.Packed, dict[str, str], str]:
        """(version, its text with marks for what must stay, its fields for search engines, its part on what was
        checked) of a flowing text, as a session gets it. Refuses one with a hidden place."""
        store = articles.Articles(self.k)
        version, _, body = store.editable(slug)
        if version is None or flowtext.form_of(version["parser"]) is None:
            raise ReadingError("dieser Artikel ist kein Fließtext")
        if version["protected"]:
            raise ReadingError("im Artikel steht eine gesperrte Stelle; sie muss zuerst heraus")
        whole, seo = flowtext.split_seo(body)
        text, limits = flowtext.split_limits(whole)
        if "{{" in text or "}}" in text:
            raise ReadingError("im Artikel stehen die Zeichen „{{“ oder „}}“; so schreibt eine Recherche ihre Zitate hinein. "
                               "Nimm sie zuerst heraus")
        return version, flowown.pack(text, store.own_text(slug, version["number"])), seo, limits

    def decided(self, order: str, number: int) -> bool:
        return (self._place(order) / f"entschieden-{number}.json").exists()

    def offered(self, order: dict) -> int | None:
        """The result of an order for an article that waits for the person: the last one, while the article is at the
        version it was written for. ``order``: from ``get``."""
        found = self._last_for(order)
        return found[0] if found and found[1] else None

    def outdated(self, order: dict) -> bool:
        """Whether the article went on after the last result was written: the session has to put it in anew."""
        found = self._last_for(order)
        return bool(found) and not found[1]

    def _last_for(self, order: dict) -> tuple[int, bool] | None:
        if not order["artikel"] or not order["ergebnisse"] or self.decided(order["id"], order["ergebnisse"][-1]):
            return None
        number = order["ergebnisse"][-1]
        with self.k._db() as db:
            now = db.execute("SELECT MAX(v.number) FROM article_versions v JOIN articles a ON a.id = v.article "
                             "WHERE a.slug = ?", (order["artikel"],)).fetchone()[0]
        return number, self.result(order["id"], number)["artikel_version"] == now

    def for_article(self, slug: str) -> list[dict]:
        """The orders for an article, newest first, as they may be shown; each says whether its result is
        ``angeboten`` (its number) or ``ueberholt``."""
        found = [o for o in self.all()[0] if o["artikel"] == slug]
        states = {}
        for order in found:
            try:
                states[order["id"]] = {"angeboten": self.offered(order), "ueberholt": self.outdated(order)}
            except ReadingError:        # a damaged result is said on the page of the order
                states[order["id"]] = {"angeboten": None, "ueberholt": False}
        return [{**o, **states[o["id"]]} for o in self.shown(found)]

    def decide(self, order: str, number: int, *, actor: str, version: int | None) -> None:
        """That a person took the new version (``version``: as which one) or left it."""
        if self.get(order)["ergebnisse"][-1:] != [number]:
            raise ReadingError("dieses Ergebnis gibt es nicht, oder es gibt ein neueres")
        self._write(self._place(order) / f"entschieden-{number}.json",
                    {"uebernommen_als": version, "von": actor, "am": _now()}, new=True)

    def taken(self, slug: str, version: int) -> tuple[list[tuple[str, int]], int]:
        """([(order, result)] that went into the article up to ``version``, how many orders could not be read)."""
        orders, lost = self.all()
        found = []
        for order in orders:
            for number in order["ergebnisse"] if order["artikel"] == slug else ():
                try:
                    decision = self._read(self._place(order["id"]) / f"entschieden-{number}.json") or {}
                except ReadingError:
                    lost += 1
                    continue
                made = decision.get("uebernommen_als")
                if type(made) is int and made <= version:
                    found.append((order["id"], number))
        return found, lost

    def accepted_as(self, order: str, result: int) -> int:
        """The version of the article a result of ``taken`` became."""
        return self._read(self._place(order) / f"entschieden-{result}.json")["uebernommen_als"]

    # -- the session ----------------------------------------------------------------------------------

    def hand_out(self, order: str) -> str:
        """The order as text for a session: decided and recorded like every output for it (``Reading.hand_out``)."""
        found = self._running(order)
        self._level()
        reading = Reading(self.k, found["fall"])
        self._may_go_out(found["frage"], found["fall"], found["am"])     # after the reading began: it notices any block from then on
        if not reading.documents:
            raise ReadingError("in diesem Fall darf eine Claude-Sitzung kein Dokument lesen")
        head = f"=== Auftrag {order} | Fall {found['fall']} | {found['stand']}\n{found['frage']}\n"
        if not found["artikel"]:
            return reading.hand_out(head, reading.documents.values())
        text, originals = self._article_for(found["artikel"], anew=self.outdated(found),
                                            case=found["fall"], question=found["frage"])
        return reading.hand_out(head + text, reading.documents.values(), also=originals)

    def _article_for(self, slug: str, *, anew: bool, case: str, question: str) -> tuple[str, set[str]]:
        """The article an order belongs to, for the session, and the originals it rests on. Decided first by the rule
        for a draft that goes to a model (``Articles.model_subject``): shares, levels and hidden wording included, the
        question as its instruction; then like a document of the case, for hidden wording of any length."""
        store = articles.Articles(self.k)
        subject = store.model_subject(slug)
        try:
            material = subject.material(instruction=question)
            protection.examine_model_request(self.k.ctx, self.k.authority, subject,
                                             protection.ModelEndpoint(PROVIDER_URL), env={})
            originals = set(subject.facts(self.k.ctx, self.k.authority).originals)      # every one that was examined
        except (KnowledgeError, StoreError) as error:
            raise ReadingError(f"der Artikel darf gerade nicht an eine Claude-Sitzung gehen: {error}") from None
        version, packed, _, _ = self.packed(slug)
        if material["version"] != version["number"]:
            raise ReadingError("der Artikel wird gerade geändert; bitte noch einmal")
        out = [f"--- Artikel {slug} | Version {version['number']} | Form {material['form']}"
               + (" | der Artikel wurde seit deinem Ergebnis geändert: Setze die Ergänzung in diese Version" if anew else ""),
               packed.text, "--- Was hinter den Marken steht und Wort für Wort bleibt"]
        out += [f"[[{name}]]: {words}" for name, words in packed.own().items()]
        out += [f"[[A{claim}]]: {words}" for claim, words in sorted(material["quotes"].items())]
        # from its first version on: a later one may have kept the words
        repeats, whole = Repeats(self.k, case, store.begun(slug)), "\n".join([*out, ""])
        if any(repeats(part) for part in [whole, *packed.own().values(), *material["quotes"].values()]):
            raise ReadingError("im Artikel steht gesperrter Wortlaut, oder das lässt sich gerade nicht prüfen; er geht "
                               "an keine Claude-Sitzung")
        return whole, originals

    def step(self, order: str, step: str) -> None:
        if step not in STEPS:
            raise ReadingError(f"der Schritt ist einer von {', '.join(STEPS)}")
        before = self._running(order)["gemeldet"]
        self._write(self._place(order) / "stand.json",
                    {"schritt": step, "am": _now(), "gemeldet": [*before, *([] if step in before else [step])]},
                    new=False)

    def deliver(self, order: str, reading: Reading, entries, text: str, *, stand: str, tools: str,
                version: int | None = None) -> str:
        """Keep a result: only entries nothing stands against now, and a text that sets no quotes of its own. The
        words of the quotes are left out, their places are kept exactly. Returns the answer for the
        session, decided and recorded before anything is kept: that all entries hold tells of the documents.
        For an order with an article ``text`` is the whole article anew, with the marks it was handed out with, and
        ``version`` the version it was made from."""
        found = self._running(order)
        if reading.case != found["fall"]:
            raise ReadingError("das Ergebnis gehört zu einem anderen Fall als der Auftrag")
        lesung_bericht._is_day(stand)
        if found["artikel"]:
            self._can_become_the_article(found["artikel"], text, entries, version)
        else:
            lesung_bericht.allowed(text, entries)
            self._can_become_a_text(text)
        if found["kuerzen"]:        # nothing was read for it, so there is nothing to check and nothing new may come
            if entries != []:
                raise ReadingError("ein Auftrag zum Kürzen bringt nichts Neues; gib ihn mit einer leeren Liste von Einträgen ab")
            self._only_shorter(found["artikel"], text)
        else:
            reading.sound(entries)
        kept = [self._without_words(reading, e) for e in entries]
        self._running(order)        # withdrawn while the entries were checked
        place = self._place(order)
        number = max(self._numbers(place), default=0) + 1
        answer = reading.hand_out(f"Ergebnis {number} liegt in der Redaktion bei Auftrag {order}",
                                  reading.rested(entries))
        self._write(place / f"ergebnis-{number}.json",
                    {"stand": stand, "hilfsmittel": tools, "am": _now(), "umfang": reading.extent,
                     "gemeldet": found["gemeldet"],
                     "zitierte_dokumente": len(reading.cited(entries)),
                     "letzte_fassungen": sorted(reading.last_versions()), "eintraege": kept, "text": text,
                     **({"artikel_version": version} if found["artikel"] else {})}, new=True)
        return answer

    def _only_shorter(self, slug: str, text: str) -> None:
        """Refuse a shortened text that is not shorter than the article it was handed out as, or brings a new number or a note
        to a sentence that did not have it. Sentences in other words are shown to the person as such (``flowown.left_out``): whether they say
        the same, no program can tell."""
        packed = self.packed(slug)[1]
        old, new = packed.unpack(packed.text), packed.unpack(text)
        if len(text) >= len(packed.text):
            raise ReadingError("der Text ist nicht kürzer geworden")
        if flowtext.compare_rewrite(old, new)["numbers"]:
            raise ReadingError("im gekürzten Text steht eine neue Zahl")
        if wrong := [words for words, right in flowown.notes_moved(old, new) if not right]:
            raise ReadingError(f"ein Satz, der gleich geblieben ist, hat andere Fußnoten als vorher: „{wrong[0][:120]}“")

    def _can_become_the_article(self, slug: str, text: str, entries, version: int | None) -> None:
        now, packed, _, _ = self.packed(slug)
        if version != now["number"]:
            raise ReadingError(f"der Artikel ist bei Version {now['number']}; nenne mit --artikel-version die Version, "
                               "aus der dein Text entstand, und hole den Artikel neu, wenn es eine andere ist")
        before = packed.unpack(packed.text)
        lesung_bericht.allowed_in_article(text, entries, flowtext.spoken(before), packed.text)
        try:
            body = packed.unpack(text)
        except flowown.PackError as error:
            raise ReadingError(f"eine Marke stimmt nicht: {error}") from None
        if flowtext.split_limits(body)[1] or flowtext.SEO in body.split("\n"):
            raise ReadingError("den Teil über die Prüfung und die Angaben für Suchmaschinen setzt das Programm; lass sie weg")
        if flowown.new_addresses(before, body):
            raise ReadingError("im Text steht eine neue Internetadresse; auf eine Quelle verweist du mit {{nr 12}}")
        def marks(part: str) -> set[str]:
            return set(re.findall(r"\[\[A\d+\]\]", part))
        own_mark = "ein neues Zitat setzt du mit {{Nummer}}, nicht mit einer eigenen Marke"
        if marks(body) - marks(before):
            raise ReadingError(own_mark)
        if not set(flowtext.interview_quotes(body)) <= set(flowtext.interview_quotes(before)) | {
                f"{{{{{n}}}}}" for n in lesung_bericht.CITE.findall(body)}:
            raise ReadingError("ein Zitat aus einem Gespräch der Autorin wurde verändert")
        if flowown.beside_sources(before, body) is None:
            raise ReadingError("das Quellenverzeichnis bleibt, wie es ist; auf eine neue Quelle verweist du mit {{nr 12}}")
        if marks(flowown.without_sources(body)) - marks(flowown.without_sources(before)):       # one that only hung on a source
            raise ReadingError(own_mark)
        self._can_become_a_text(body)

    @staticmethod
    def _can_become_a_text(text: str) -> None:
        """Refuse here what a person could not repair later: the page and the flowing text need these forms."""
        if any(lesung_bericht.CITE.search(b) and not lesung_bericht.PLACE.fullmatch(b)
               for b in lesung_bericht.paragraphs(text)):
            raise ReadingError("in der Lesefassung steht jedes Zitat als eigener Absatz „> {{Nummer}}“")
        body = lesung_bericht.CITE.sub("[[A1]]", lesung_bericht.LINKS.sub("(Nr. 1)", text.replace("\r\n", "\n")))
        if articles.holds_placeholder(body):
            raise ReadingError("eine Zeile der Lesefassung beginnt mit „[gesperrt]“; das ist für gesperrte Stellen da")
        if articles.flow_problems(body):
            raise ReadingError("die Lesefassung hat genau eine Überschrift „# …“ und keine eigenen Zitate oder Marken")

    @staticmethod
    def _without_words(reading: Reading, e: dict) -> dict:
        def placed(item: dict) -> dict:
            _, start, end = reading.locate(item)
            return {"kennung": item["kennung"], "start": start, "ende": end}
        kept = {k: v for k, v in e.items() if k in KEPT[e["typ"]] and k not in ("erstmals", "bisher", "bisher_fehlt")}
        if e["typ"] in QUOTED:
            kept.update(placed(e))
        if e["typ"] != "regelung":
            return kept
        if e.get("bisher"):
            kept["bisher"] = placed(e["bisher"])
        if missing := e.get("bisher_fehlt"):
            kept["bisher_fehlt"] = {"art": missing["art"], **(placed(missing) if MISSING[missing["art"]] else
                                                              {"gesucht": missing["gesucht"]})}
        return {**kept, "erstmals": placed(e["erstmals"])}

    # -- results --------------------------------------------------------------------------------------

    def keep_followup(self, order: str, data: dict) -> int:
        """Keep the answer to a short question about a result (``lesung_frage``): the numbers of the entries it rests
        on and the model's words, no quote. Returns its number."""
        place, data = self._place(order), {**data, "am": _now()}
        for _ in range(5):          # another Redaktion on this store may take the number at the same moment
            number = max(self._followups(place), default=0) + 1
            try:
                self._write(place / f"nachfrage-{number}.json", data, new=True)
                return number
            except ReadingError:
                if number not in self._followups(place):
                    raise
        raise ReadingError("die Antwort ließ sich nicht ablegen; bitte neu laden")

    @staticmethod
    def _followups(place: Path) -> list[int]:
        return sorted(int(m[1]) for name in os.listdir(place) if (m := _FOLLOWUP.fullmatch(name)))

    def followups(self, order: str) -> list[int]:
        self.get(order)
        return self._followups(self._place(order))

    def followup(self, order: str, number: int) -> dict:
        """A question about a result with its answer. Whatever is not as ``lesung_frage`` writes it is refused."""
        if number not in self.followups(order):
            raise ReadingError("diese Nachfrage gibt es nicht")
        data = self._read(self._place(order) / f"nachfrage-{number}.json") or {}
        parts, tokens, rests = data.get("antwort"), data.get("token"), data.get("beruht_auf")
        if not (all(isinstance(data.get(f), str) for f in ("frage", "von", "am", "offen", "modell"))
                and all(type(data.get(f)) is int for f in ("ergebnis", "gesendet", "von_eintraegen", "unbeantwortet"))
                and (data.get("kosten_usd") is None or type(data["kosten_usd"]) in (int, float))
                and isinstance(rests, dict) and all(isinstance(v, list) and all(type(n) is int for n in v)
                                                    for v in rests.values())
                and isinstance(tokens, dict) and isinstance(parts, list) and all(
                    isinstance(p, dict) and isinstance(p.get("text"), str) and isinstance(p.get("nr"), list) and p["nr"]
                    and all(type(n) is int and str(n) in rests for n in p["nr"]) for p in parts)):
            raise ReadingError(f"die Nachfrage {number} wurde verändert oder ist beschädigt und wird nicht gezeigt")
        return {**data, "nummer": number}

    def result(self, order: str, number: int | None = None) -> dict:
        """A result, its last one without ``number``. Whatever is not as ``deliver`` writes it is refused."""
        found = self.get(order)
        if not found["ergebnisse"] or number is not None and number not in found["ergebnisse"]:
            raise ReadingError("dieses Ergebnis gibt es nicht")
        number = number or found["ergebnisse"][-1]
        data = self._read(self._place(order) / f"ergebnis-{number}.json") or {}
        extent = data.get("umfang")
        if not (all(isinstance(data.get(f), str) for f in ("stand", "hilfsmittel", "am", "text"))
                and type(data.get("zitierte_dokumente")) is int and isinstance(data.get("letzte_fassungen"), list)
                and all(isinstance(k, str) for k in data["letzte_fassungen"])
                and isinstance(extent, dict) and all(type(extent.get(f)) is kind for f, kind in EXTENT.items())
                and _well_formed(data.get("eintraege"))
                and (not found["artikel"] or type(data.get("artikel_version")) is int)):
            raise ReadingError(f"das Ergebnis {number} wurde verändert oder ist beschädigt und wird nicht gezeigt")
        return {**data, "nummer": number, "auftrag": found, "gemeldet": self._reported(data)}


def _well_formed(entries) -> bool:
    """Whether the entries have the shape ``deliver`` gives them, so a page can rely on it. Says nothing about
    what they claim."""
    if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
        return False

    def placed(item) -> bool:
        return isinstance(item, dict) and isinstance(item.get("kennung"), str) \
            and bool(_KENNUNG.fullmatch(item["kennung"])) and type(item.get("start")) is int \
            and type(item.get("ende")) is int and 0 <= item["start"] < item["ende"]
    by = {e.get("nr"): e for e in entries if type(e.get("nr")) is int}
    if len(by) != len(entries):
        return False

    def before(old, missing) -> bool:
        """Whether what is kept of the law before a rule is a place, or says why there is none; never both."""
        if old is not None:
            return missing is None and placed(old) and set(old) == {"kennung", "start", "ende"}
        if missing is None:
            return True
        if not isinstance(missing, dict) or not isinstance(missing.get("art"), str) or missing["art"] not in MISSING:
            return False
        if MISSING[missing["art"]]:
            return placed(missing) and set(missing) == {"art", "kennung", "start", "ende"}
        return set(missing) == {"art", "gesucht"} and isinstance(missing["gesucht"], str)

    def kind(number, kinds) -> bool:
        return type(number) is int and by.get(number, {}).get("typ") in kinds
    for e in entries:
        typ, rules = e.get("typ"), e.get("regelung_nrn")
        if typ not in KINDS or set(e) - KEPT[typ] or \
                not isinstance(e.get("aussage"), str) \
                or any(e.get(f) is not None and not isinstance(e[f], str) for f in _TEXTS) \
                or e.get("pruefung", "offen") not in CHECKED:
            return False
        if typ in QUOTED and not placed(e):
            return False
        if typ in POSITIONS and not (isinstance(e.get("sprecher"), str) and e.get("sprecher_beleg") in SPEAKER
                                     and e.get("art") in STANCES):
            return False
        if typ == "regelung" and not (placed(e.get("erstmals")) and set(e["erstmals"]) == {"kennung", "start", "ende"} and
                                      (e.get("begruendung_nr") is None
                                       or kind(e["begruendung_nr"], ("vorgang",)))
                                      and before(e.get("bisher"), e.get("bisher_fehlt"))):
            return False
        if typ == "abgleich" and not (kind(e.get("position_nr"), POSITIONS) and e.get("ergebnis") in RESULTS
                                      and isinstance(rules, list) and all(kind(n, ("regelung",)) for n in rules)):
            return False
    return True
