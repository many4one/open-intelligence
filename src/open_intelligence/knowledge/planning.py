"""What to write next: the dates a person keeps (``Dates``) and the bills of the Bundestag she chooses from (``Laws``). And, for each case,
what she set aside of the new documents found for it (``Aside``).

Both lie beside the store, like the dossiers (``knowledge.filing``), and are the same in every workspace, since one person plans all
her articles in one place; the pages say so. ``einordnung/planung/termine/<id>.json`` is one date, ``einordnung/planung/gesetze.json``
the list of bills as DIP gave it last, ``einordnung/planung/auswahl/<DIP id>.json`` what was chosen for one bill.

- A date or a choice decides nothing: nothing is fetched, written, released or sent because of it.
- The list of bills is a copy of public data of the Bundestag, replaced as a whole when a person fetches it again. It holds no original and no
  evidence; a case gets its documents the usual way.
- What a person types is refused if it repeats hidden wording of this workspace, and covered while it does, with the limits of
  ``knowledge.filing``: another workspace does not know the block, and a deletion does not reach these files.
- What was set aside lies in ``weggelegt/<digest of workspace and case>.json`` and holds the public numbers of DIP and the Lobbyregister and
  the day somebody looked last, no title and no name of a case. It stays when the case is deleted; a case made anew does not meet it.
- A note is for the person alone: ``Laws.picked``, which a Claude session asks (``lesung_cli gesetze``), names number and title only.
- Nothing in the folder is trusted: a file that is not what this module writes is counted as unreadable and never shown."""

from __future__ import annotations

from datetime import date
import hashlib
import html
from pathlib import Path
import re
import threading
import unicodedata
import uuid

from open_intelligence.knowledge.articles import HIDDEN, plain_field_obstacles
from open_intelligence.knowledge.filing import FOLDER
from open_intelligence.knowledge.lesung import ReadingError
from open_intelligence.knowledge.lesung_ablage import Orders, _now
from open_intelligence.knowledge.store import KnowledgeError

PLANS, DATES, CHOSEN, ASIDE, LAWS = "planung", "termine", "auswahl", "weggelegt", "gesetze.json"
KINDS = {"aktualisieren": "Artikel aktualisieren", "schreiben": "Artikel schreiben", "termin": "Termin im Blick behalten"}
MAX_WHAT, MAX_NOTE, MAX_SHORT = 200, 1_000, 1_200
CHOICES = {"auswerten": "auswerten", "merken": "merken", "nein": "nicht interessant"}
# what DIP calls the stage of a bill („Beratungsstand“), in three groups; a stage not named here counts as running
PASSED = frozenset({"Verabschiedet", "Angenommen", "Bundesrat hat zugestimmt", "Bundesrat hat Vermittlungsausschuss nicht angerufen"})
IN_FORCE = frozenset({"Verkündet"})
ENDED = frozenset({"Abgelehnt", "Einbringung abgelehnt", "Für erledigt erklärt", "Zurückgezogen", "Erledigt durch Ablauf der Wahlperiode", "Zustimmung versagt",
                   "Abgeschlossen - Ergebnis siehe Vorgangsablauf", "Für nichtig erklärt", "Zusammengeführt mit... (siehe Vorgangsablauf)",
                   "Nicht ausgefertigt wegen Zustimmungsverweigerung des Bundespräsidenten"})
GROUPS = {"laufend": "in Beratung", "beschlossen": "beschlossen, noch nicht verkündet", "verkuendet": "verkündet", "beendet": "gescheitert oder erledigt"}
_FOUND = re.compile(r"dip:(?:drucksache|plenarprotokoll):[0-9]{1,12}|lobbyregister(?:-statement)?:[A-Za-z0-9/_-]{1,40}")     # ``cases.news.Item.key``
MAX_ASIDE = 20_000
_CHANGING = threading.Lock()     # a look ends in a job of its own while the person sets something aside
_ID, _LAW, _DAY = re.compile("[0-9a-f]{32}"), re.compile("[0-9]{1,12}"), re.compile(r"\d{4}-\d{2}-\d{2}")


def group(stage: str) -> str:
    return "beschlossen" if stage in PASSED else "verkuendet" if stage in IN_FORCE else "beendet" if stage in ENDED else "laufend"


def day(value) -> str:
    """``value`` as a day (``2027-02-01``), typed so or as 1.2.2027. KnowledgeError if it is none."""
    text = str(value or "").strip()
    if german := re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", text):
        text = f"{german[3]}-{int(german[2]):02}-{int(german[1]):02}"
    try:
        if not _DAY.fullmatch(text) or not 2000 <= date.fromisoformat(text).year <= 2100:
            raise ValueError
    except ValueError:
        raise KnowledgeError("das Datum fehlt oder ist keines; schreibe es zum Beispiel so: 1.2.2027") from None
    return text


def _is_day(value) -> bool:
    try:
        return isinstance(value, str) and day(value) == value
    except KnowledgeError:
        return False


def _typed(value, most: int, what: str, *, empty: bool = False) -> str:
    text = unicodedata.normalize("NFC", str(value or "")).replace("\r\n", "\n").strip()
    text = text if empty else " ".join(text.split())
    if not text and not empty or len(text) > most:
        raise KnowledgeError(f"{what} {'ist' if empty else 'fehlt oder ist'} länger als {most} Zeichen")
    if any(unicodedata.category(c)[0] == "C" and c not in "\n\t" for c in text):
        raise KnowledgeError(f"{what} ist reiner Text; unsichtbare Zeichen gehen dort nicht")
    return text


class _Kept:
    """The folder of the plans. ``articles``: the articles of the workspace the Redaktion runs in; ``beside``: as for ``Filing``."""

    def __init__(self, articles, beside: Path):
        self.articles = articles
        self.beside = Path(beside)
        self.folder = self.beside / FOLDER / PLANS

    def _linked(self, folder: Path) -> bool:
        return any(path.is_symlink() for path in (self.beside / FOLDER, self.folder, folder))

    def _write(self, path: Path, data: dict, *, new: bool = False) -> None:
        folders = (self.beside / FOLDER, self.folder, *((path.parent,) if path.parent != self.folder else ()))
        Orders.folders(*folders)
        Orders._write(path, data, new=new)

    def _all(self, name: str, well_formed) -> tuple[dict[str, dict], int]:
        """({name of the file: what it holds}, how many cannot be read). OSError if the folder cannot be listed."""
        folder, found, lost = self.folder / name, {}, 0
        if self._linked(folder):
            return {}, 1
        try:
            paths = sorted(path for path in folder.iterdir() if path.suffix == ".json" and not path.name.startswith("."))
        except FileNotFoundError:
            return {}, 0
        for path in paths:
            try:
                data = Orders._read(path)
            except ReadingError:
                data = None
            if data is not None and well_formed(path.stem, data):
                found[path.stem] = data
            else:
                lost += 1
        return found, lost

    def _refuse_hidden(self, *texts: str) -> None:
        if plain_field_obstacles(self.articles.k.ctx, self.articles.k.authority, {f"text {n}": text for n, text in enumerate(texts) if text}):
            raise KnowledgeError("diese Angabe wiederholt gesperrten Wortlaut, oder das lässt sich gerade nicht prüfen")

    def _covered(self, rows: list[dict], *names: str) -> list[dict]:
        """``rows`` for a page: ``HIDDEN`` for each of these fields that repeats hidden wording of this workspace."""
        fields = {(n, name): row[name] for n, row in enumerate(rows) for name in names if row.get(name)}
        if not fields:
            return rows
        texts = self.articles._hidden_texts(record=False)
        if not self.articles.field_obstacles({f"{n} {name}": text for (n, name), text in fields.items()}, own=False, texts=texts):
            return rows
        covered = {key for key, text in fields.items() if self.articles.field_obstacles({"text": text}, own=False, texts=texts)}
        return [{**row, **{name: HIDDEN for name in names if (n, name) in covered}} for n, row in enumerate(rows)]


class Dates(_Kept):
    @staticmethod
    def _well_formed(name: str, data: dict) -> bool:
        return bool(_ID.fullmatch(name)) and _is_day(data.get("datum")) and isinstance(data.get("was"), str) and 0 < len(data["was"]) <= MAX_WHAT \
            and isinstance(data.get("art"), str) and data["art"] in KINDS and isinstance(data.get("notiz"), str) and len(data["notiz"]) <= MAX_NOTE \
            and isinstance(data.get("erledigt"), str) and isinstance(data.get("gesetz"), str) \
            and (not data["gesetz"] or bool(_LAW.fullmatch(data["gesetz"])))

    def all(self) -> tuple[list[dict], int]:
        """(every date with its ``id``, by day, those done last; how many files cannot be read)."""
        found, lost = self._all(DATES, self._well_formed)
        rows = sorted(({**data, "id": name} for name, data in found.items()), key=lambda r: (bool(r["erledigt"]), r["datum"], r["was"].casefold()))
        return self._covered(rows, "was", "notiz"), lost

    def due(self, today: date, within: int) -> tuple[list[dict], int]:
        """(the dates not done that are past or come within so many days; how many files cannot be read)."""
        rows, lost = self.all()
        return [row for row in rows if not row["erledigt"] and (date.fromisoformat(row["datum"]) - today).days <= within], lost

    def _place(self, name: str) -> Path:
        if not isinstance(name, str) or not _ID.fullmatch(name) or self._linked(self.folder / DATES):
            raise KnowledgeError("diesen Termin gibt es nicht")
        return self.folder / DATES / f"{name}.json"

    def _kept(self, name: str) -> dict:
        data = Orders._read(self._place(name))
        if data is None or not self._well_formed(name, data):
            raise KnowledgeError("diesen Termin gibt es nicht mehr; lade die Seite neu")
        return data

    def get(self, name: str) -> dict:
        return self._covered([{**self._kept(name), "id": name}], "was", "notiz")[0]

    def _given(self, datum, was, art, notiz, kept: dict | None = None) -> dict:
        """``kept``: what the date holds so far. A field that comes back as the page covered it stays as it is."""
        if art not in KINDS:
            raise KnowledgeError("wähle aus, was an dem Tag zu tun ist")
        given = {"datum": day(datum), "was": _typed(was, MAX_WHAT, "das Feld „Worum geht es?“"), "art": art,
                 "notiz": _typed(notiz, MAX_NOTE, "die Notiz", empty=True)}
        same = {name for name in ("was", "notiz") if kept and given[name] == HIDDEN}
        self._refuse_hidden(*(given[name] for name in ("was", "notiz") if name not in same))
        return {**given, **{name: kept[name] for name in same}}

    def add(self, *, datum, was, art, notiz="", gesetz="", actor: str) -> str:
        if gesetz and not _LAW.fullmatch(gesetz):
            raise KnowledgeError("dieses Gesetz gibt es nicht")
        name = uuid.uuid4().hex
        self._write(self._place(name), {**self._given(datum, was, art, notiz), "gesetz": gesetz, "erledigt": "", "von": actor, "am": _now()}, new=True)
        return name

    def change(self, name: str, *, datum, was, art, notiz="", actor: str) -> None:
        kept = self._kept(name)
        self._write(self._place(name), {**kept, **self._given(datum, was, art, notiz, kept), "von": actor, "am": _now()})

    def done(self, name: str, done: bool, *, actor: str) -> None:
        self._write(self._place(name), {**self._kept(name), "erledigt": _now() if done else "", "von": actor, "am": _now()})

    def remove(self, name: str) -> None:
        self._kept(name)
        self._place(name).unlink(missing_ok=True)


def _plain(text) -> str:
    """A text of DIP without its tags and entities, on one line."""
    return " ".join(html.unescape(re.sub(r"<[^>]{0,200}>", " ", text)).split()) if isinstance(text, str) else ""


def _words(value, most: int = 12) -> list[str]:
    return [text for one in value[:most] if (text := _plain(one)[:200])] if isinstance(value, list) else []


def bill(data: dict) -> dict | None:
    """What is kept of a procedure as DIP gives it, or None if it is no bill with a number and a title."""
    number, title = str(data.get("id", "")), _plain(data.get("titel"))
    if not _LAW.fullmatch(number) or not title or data.get("vorgangstyp") != "Gesetzgebung":
        return None
    starts = data.get("inkrafttreten")
    days = sorted({one["datum"] for one in starts if isinstance(one, dict) and _is_day(one.get("datum"))}) if isinstance(starts, list) else []
    return {"id": number, "titel": title[:500], "stand": _plain(data.get("beratungsstand"))[:200],
            "datum": data["datum"] if _is_day(data.get("datum")) else "", "von": _words(data.get("initiative")),
            "gebiete": _words(data.get("sachgebiet")), "kurz": _plain(data.get("abstract"))[:MAX_SHORT], "in_kraft": days[:10]}


def _is_bill(one) -> bool:
    return isinstance(one, dict) and all(isinstance(one.get(name), str) for name in ("id", "titel", "stand", "datum", "kurz")) \
        and bool(_LAW.fullmatch(one["id"])) and bool(one["titel"]) and (not one["datum"] or _is_day(one["datum"])) \
        and all(isinstance(one.get(name), list) and all(isinstance(word, str) for word in one[name]) for name in ("von", "gebiete", "in_kraft")) \
        and all(map(_is_day, one["in_kraft"]))


class Laws(_Kept):
    def keep(self, period: int, found: list[dict], total: int) -> int:
        """Replace the list by what DIP gave for this term of the Bundestag. Returns how many bills are kept. An empty answer replaces nothing."""
        bills = {one["id"]: one for data in found if (one := bill(data))}
        if not bills:
            raise KnowledgeError("das Bundestagssystem hat keine Gesetze geliefert; die bisherige Liste bleibt")
        self._write(self.folder / LAWS, {"abgerufen": _now(), "wahlperiode": period, "gesamt": total, "gesetze": list(bills.values())})
        return len(bills)

    def _list(self) -> dict | None:
        """The list as kept, None if there is none. KnowledgeError if it cannot be read."""
        if self._linked(self.folder):
            raise KnowledgeError("die Liste der Gesetze ist nicht lesbar; hole sie neu")
        try:
            data = Orders._read(self.folder / LAWS)
        except ReadingError:
            data = {}
        if data is None:
            return None
        if not (isinstance(data.get("abgerufen"), str) and type(data.get("wahlperiode")) is int and type(data.get("gesamt")) is int
                and isinstance(data.get("gesetze"), list) and all(map(_is_bill, data["gesetze"]))):
            raise KnowledgeError("die Liste der Gesetze ist nicht lesbar; hole sie neu")
        return data

    @staticmethod
    def _well_formed(name: str, data: dict) -> bool:
        return bool(_LAW.fullmatch(name)) and isinstance(data.get("wahl"), str) and data["wahl"] in CHOICES \
            and all(isinstance(data.get(field), str) for field in ("titel", "notiz", "stand", "datum")) and 0 < len(data["titel"]) <= 500 \
            and len(data["notiz"]) <= MAX_NOTE and (not data["datum"] or _is_day(data["datum"]))

    def all(self) -> dict:
        """``gesetze``: every bill, the one with the latest step first, with its ``gruppe``, its ``wahl`` and ``notiz`` and, if its stage or last
        step is another one than when it was chosen, ``vorher``. A chosen bill that is not in the list any more stays, with ``fehlt``.
        ``abgerufen`` is "" while there is no list, ``kaputt`` says that it cannot be read; ``unlesbar`` counts choices that cannot be read."""
        broken = False
        try:
            kept = self._list()
        except KnowledgeError:
            kept, broken = None, True
        chosen, lost = self._all(CHOSEN, self._well_formed)
        rows = []
        for one in kept["gesetze"] if kept else ():
            choice = chosen.pop(one["id"], None) or {"wahl": "", "notiz": ""}
            new = bool(choice["wahl"]) and (choice["stand"], choice["datum"]) != (one["stand"], one["datum"])
            rows.append({**one, "gruppe": group(one["stand"]), "wahl": choice["wahl"], "notiz": choice["notiz"], "fehlt": False,
                         "vorher": {"stand": choice["stand"], "datum": choice["datum"]} if new else None})
        rows += [{"id": number, "titel": c["titel"], "stand": c["stand"], "datum": c["datum"], "von": [], "gebiete": [], "kurz": "", "in_kraft": [],
                  "gruppe": group(c["stand"]), "wahl": c["wahl"], "notiz": c["notiz"], "fehlt": True, "vorher": None} for number, c in chosen.items()]
        rows.sort(key=lambda row: (row["datum"], int(row["id"])), reverse=True)
        return {"gesetze": self._covered(rows, "titel", "kurz", "notiz"), "abgerufen": kept["abgerufen"] if kept else "", "kaputt": broken,
                "wahlperiode": kept["wahlperiode"] if kept else None, "gesamt": kept["gesamt"] if kept else 0,
                "geholt": len(kept["gesetze"]) if kept else 0, "unlesbar": lost}

    def picked(self) -> list[dict]:
        """The bills to be analysed, for a session: number and title, no note."""
        return [{"id": row["id"], "titel": row["titel"]} for row in self.all()["gesetze"] if row["wahl"] == "auswerten"]

    def choose(self, number: str, wahl: str, notiz="", *, actor: str) -> None:
        """Keep the choice for a bill of the list or one chosen before, with the stage it has now. ``""``: no choice any more."""
        if not isinstance(number, str) or not _LAW.fullmatch(number) or wahl and wahl not in CHOICES:
            raise KnowledgeError("dieses Gesetz oder diese Auswahl gibt es nicht")
        folder = self.folder / CHOSEN
        if self._linked(folder):
            raise KnowledgeError("der Ordner der Auswahl darf keine Verknüpfung sein")
        path = folder / f"{number}.json"
        if not wahl:
            path.unlink(missing_ok=True)
            return
        kept, before = self._list(), Orders._read(path)
        before = before if before and self._well_formed(number, before) else None
        there = next((one for one in kept["gesetze"] if one["id"] == number), None) if kept else None
        if there is None:
            there = before
            if there is None:
                raise KnowledgeError("dieses Gesetz steht nicht in der Liste; hole sie neu")
        notiz = _typed(notiz, MAX_NOTE, "die Notiz", empty=True)
        if notiz == HIDDEN and before:      # as the page covered it: it stays as it is
            notiz = before["notiz"]
        else:
            self._refuse_hidden(notiz)
        self._write(path, {"wahl": wahl, "notiz": notiz, "titel": there["titel"], "stand": there["stand"], "datum": there["datum"],
                           "von": actor, "am": _now()})


class Aside(_Kept):
    """What a person set aside of the documents found for one case (``cases.news``). ``case``: its name and ``CaseStore.incarnation``."""

    def __init__(self, articles, beside: Path, case: tuple[str, int]):
        super().__init__(articles, beside)
        named = "\n".join((articles.k.ctx.scope, case[0], str(case[1])))
        self.path = self.folder / ASIDE / f"{hashlib.sha256(named.encode()).hexdigest()[:32]}.json"

    def read(self) -> dict:
        """``weg``: the keys set aside; ``zuletzt``: when somebody looked last, "" if never. KnowledgeError if the file is not readable."""
        try:
            data = None if self._linked(self.path.parent) else Orders._read(self.path) or {"weg": [], "zuletzt": ""}
        except ReadingError:
            data = None
        if data is None or not isinstance(data.get("zuletzt"), str) or not isinstance(data.get("weg"), list) \
                or not all(isinstance(key, str) and _FOUND.fullmatch(key) for key in data["weg"]):
            raise KnowledgeError("was du zu diesem Fall weggelegt hast, ist nicht lesbar; nichts wurde geändert")
        return data

    def put(self, keys) -> None:
        with _CHANGING:
            kept = self.read()
            weg = sorted({*kept["weg"], *keys})
            if len(weg) > MAX_ASIDE or not all(_FOUND.fullmatch(key) for key in weg):
                raise KnowledgeError("das lässt sich nicht weglegen")
            self._write(self.path, {**kept, "weg": weg})

    def clear(self) -> None:
        with _CHANGING:
            self._write(self.path, {**self.read(), "weg": []})

    def looked(self) -> None:
        with _CHANGING:
            self._write(self.path, {**self.read(), "zuletzt": _now()})
