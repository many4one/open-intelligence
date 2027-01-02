"""Where an article is sorted in on the public site: its series (``reihe``), its topic (``thema``) and, in the series „Dossier“, the
dossier it is a part of (ADR-082).

All are chosen by a person and say nothing about what an article may be used for. So they are no part of a version and no
release binds them: they can change at any time, and the package takes what is chosen when it is made.

They lie beside the store, like the pictures: ``einordnung/<workspace>/<uid of the article>.json`` holds the choice for an
article, ``einordnung/themen/<key>.json`` one topic a person added, ``einordnung/dossiers/<address>.json`` the title and the introduction of a
dossier. The added topics and the dossiers are offered in every workspace of the store, since the public site has one list; whoever
adds one is told so. The address of a dossier never changes: released parts point to it. Nothing in this folder is trusted: a file that
is not what this module writes counts as no choice.

A topic and what a dossier is called are a person's own words. A block or a deletion does not reach these files, as it does not reach the tray. While wording is
blocked, a name that repeats it (by the one rule for fields, from ``MIN_REUSE_CHARS`` characters on) is not offered or shown in the
workspace where it is blocked (all, if it is public), and stops a package there. Another workspace does not know that block: it
goes on offering the name and hands it out. After a **deletion** nothing is left to compare with: the name is offered and goes out
like any other, until a person chooses another one."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
import re
import unicodedata

from open_intelligence.knowledge import articles as texts_of_articles
from open_intelligence.knowledge.lesung import ReadingError
from open_intelligence.knowledge.lesung_ablage import Orders, _now
from open_intelligence.knowledge.store import KnowledgeError

FOLDER = "einordnung"
ADDED = "themen"
DOSSIERS = "dossiers"
SERIES = {"kompakt": "Kompakt", "analyse": "Analyse", "dossier": "Dossier"}
SERIES_WORDS = {"kompakt": "Kompakt (3 bis 8 Seiten, eine enge Frage)", "analyse": "Analyse (10 bis 25 Seiten, vertieft)",
                "dossier": "Dossier (Teil einer Artikelreihe)"}
SERIES_PAGES = {"kompakt": (3, 8), "analyse": (10, 25)}    # those of SERIES_WORDS; a part of a dossier has no set length
PAGE = 1800                # characters with spaces, the usual measure of a manuscript page („Normseite“)
TOPICS = ("Geld und Vorsorge", "Digitales und Daten", "Steuern und Wirtschaft", "Energie und Klima")     # those of denkgut.eu
MAX_TOPIC = 40
MAX_TITLE, MAX_ADDRESS, MAX_INTRODUCTION, MAX_PART = 100, 80, 400, 99
DOSSIER_FIELDS = {"titel": "the title of the dossier", "einleitung": "the description of the dossier",
                  "adresse": "the link of the dossier"}
LOCKED = "?"            # stands for the chosen topic where its name may not be shown; no topic can be called that
_FORMS = ("Brief", "Kompakt", "Analyse", "Dossier", "Sachbuch")        # of denkgut.eu, which takes none of them as a topic
_FILLERS = frozenset({"und"})


def topic_name(name) -> str:
    """``name`` as it is kept: one line of plain words. KnowledgeError if it is no name of a topic."""
    name = " ".join(unicodedata.normalize("NFC", str(name or "")).split())
    if not 2 <= len(name) <= MAX_TOPIC or not name[0].isalpha() or not all(c.isalnum() or c in " -,&." for c in name):
        raise KnowledgeError(f"ein Thema hat 2 bis {MAX_TOPIC} Zeichen, beginnt mit einem Buchstaben und besteht aus Wörtern "
                             "(erlaubt sind auch Ziffern, Komma, Punkt, Bindestrich und &)")
    return name


def _key(name: str) -> str:
    """The same for names a reader would take for one topic: case, signs, order of the words and „und“ do not count."""
    return " ".join(sorted({w for w in re.split(r"[\W_]+", name.casefold()) if w} - _FILLERS))


def _line(text, most: int, what: str) -> str:
    """``text`` as one line of plain words. KnowledgeError if there is none, too much, or a mark in it."""
    text = " ".join(unicodedata.normalize("NFC", str(text or "")).split())
    if not text or len(text) > most:
        raise KnowledgeError(f"{what} fehlt oder ist länger als {most} Zeichen")
    if any(unicodedata.category(c)[0] == "C" for c in text) or re.search(r"\[\[|\]\]|\{\{|\}\}|\]\(", text):
        raise KnowledgeError(f"{what} ist reiner Text; Links, Marken und unsichtbare Zeichen gehen dort nicht")
    return text


def dossier_address(text) -> str:
    """The name of a dossier in its link, or KnowledgeError. „f1“ would look like an edition of an article."""
    text = str(text or "").strip()
    if len(text) > MAX_ADDRESS or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", text) or re.fullmatch(r"f\d+", text):
        raise KnowledgeError(f"der Link eines Dossiers besteht aus höchstens {MAX_ADDRESS} Kleinbuchstaben, Ziffern und Bindestrichen, "
                             "ohne Umlaute, zum Beispiel „neue-gaskraftwerke“")
    return text


def address_from(title: str) -> str:
    """A link made of a title, to be looked at by a person before it is kept."""
    plain = title.casefold().translate({ord("ä"): "ae", ord("ö"): "oe", ord("ü"): "ue"})
    plain = "".join(c for c in unicodedata.normalize("NFKD", plain) if not unicodedata.combining(c))
    words, made = re.findall("[a-z0-9]+", plain), ""
    for word in words:
        if len(made) + len(word) + 1 > MAX_ADDRESS:
            break
        made = f"{made}-{word}".strip("-")
    return made


def dossier_fields(given: dict) -> dict[str, str]:
    """What a dossier is called, as fields for the one rule (``field_obstacles``); its link also as the words it is made of.
    A link has no umlaut, „ß“, accent, punctuation or hyphen of its own: hidden wording with one of these inside is not found in it."""
    words = {name: value if isinstance(value := given.get(name), str) else "" for name in DOSSIER_FIELDS}
    words["adresse"] += texts_of_articles.APART + words["adresse"].replace("-", " ") if words["adresse"] else ""
    return {DOSSIER_FIELDS[name]: text for name, text in words.items()}


class Filing:
    """The choices for the articles of one workspace. ``beside``: the folder the trays and the pictures lie in."""

    def __init__(self, articles, beside: Path):
        self.articles = articles
        self.root = Path(beside) / FOLDER

    def _kept(self, path: Path) -> dict:
        """What is kept there, {} if nothing is or a folder is a link. ReadingError if it cannot be read."""
        return {} if self.root.is_symlink() or path.parent.is_symlink() else Orders._read(path) or {}

    def _read(self, path: Path) -> dict:
        try:
            return self._kept(path)
        except ReadingError:
            return {}

    def _write(self, path: Path, data: dict, *, new: bool) -> None:
        for folder in (self.root, path.parent):
            if folder.is_symlink():
                raise KnowledgeError("der Ordner für Format und Thema darf keine Verknüpfung sein")
            folder.mkdir(mode=0o700, exist_ok=True)
        Orders._write(path, data, new=new)

    def _place(self, slug: str) -> Path:
        return self._file(self.articles.article(slug)["uid"])

    def _file(self, uid: str) -> Path:
        return self.root / self.articles.k.ctx.directory.name / f"{uid}.json"

    def _hidden(self, names: list[str]) -> set[str]:
        """Those of ``names`` that repeat wording hidden for this workspace, or of which that cannot be said now."""
        if not names:
            return set()
        texts = self.articles._hidden_texts(record=False)
        return {name for name in names if self.articles.field_obstacles({"the topic": name}, own=False, texts=texts)}

    def _topic_file(self, name: str) -> Path:
        return self.root / ADDED / f"{hashlib.sha256(_key(name).encode()).hexdigest()[:32]}.json"

    def topics(self) -> list[str]:
        """The topics of the public site, then those a person added, by name; none that repeats hidden wording."""
        folder, found = self.root / ADDED, {}
        for path in sorted(folder.glob("*.json")) if folder.is_dir() else ():
            try:
                name = topic_name(self._read(path).get("thema"))
            except KnowledgeError:
                continue
            found.setdefault(_key(name), name)
        for name in TOPICS:
            found.pop(_key(name), None)
        hidden = self._hidden(list(found.values()))
        return [*TOPICS, *sorted((name for name in found.values() if name not in hidden), key=str.casefold)]

    def of(self, slug: str) -> dict[str, str]:
        """{"reihe": …, "thema": …} as chosen for the article; what was not chosen is missing."""
        kept, found = self._read(self._place(slug)), {}
        if isinstance(kept.get("reihe"), str) and kept["reihe"] in SERIES:
            found["reihe"] = kept["reihe"]
        try:
            found["thema"] = topic_name(kept.get("thema"))
        except KnowledgeError:
            pass
        return found

    def shown(self, slug: str) -> dict[str, str]:
        """``of`` for a page: ``LOCKED`` for a topic whose name repeats hidden wording."""
        found = self.of(slug)
        if found.get("thema") not in (None, *TOPICS) and self._hidden([found["thema"]]):
            found["thema"] = LOCKED
        return found

    def new_topic(self, name) -> str:
        """``name`` if it can be added. KnowledgeError names the topic there already is, or says what is wrong."""
        name = topic_name(name)
        key = _key(name)
        if not key:
            raise KnowledgeError("ein Thema braucht ein Wort, das es von anderen unterscheidet")
        if set(key.split()) - {"denkgut"} in [{_key(form)} for form in _FORMS]:      # „Denkgut Analyse“ is one there as well
            raise KnowledgeError("so heißt schon ein Format; nimm für das Thema einen anderen Namen")
        if there := next((t for t in self.topics() if _key(t) == key), None):
            raise KnowledgeError(f"dieses Thema gibt es schon: „{there}“. Wähle es in der Liste aus")
        if self._topic_file(name).exists():
            raise KnowledgeError("ein Thema aus denselben Wörtern gibt es schon, es lässt sich hier aber nicht anzeigen; nimm "
                                 "andere Wörter")
        # other workspaces are shown it: it repeats nothing that is hidden here
        if texts_of_articles.plain_field_obstacles(self.articles.k.ctx, self.articles.k.authority, {"the topic": name}):
            raise KnowledgeError("der Name des Themas wiederholt gesperrten Wortlaut, oder das lässt sich gerade nicht prüfen")
        return name

    def add_topic(self, name, *, actor: str) -> str:
        name = self.new_topic(name)
        try:
            self._write(self._topic_file(name), {"thema": name, "von": actor, "am": _now()}, new=True)
        except ReadingError as error:       # added in another window meanwhile, or a file nobody can read
            raise KnowledgeError(str(error)) from None
        return name

    @staticmethod
    def check_series(reihe: str) -> None:
        if reihe and reihe not in SERIES:
            raise KnowledgeError("dieses Format gibt es nicht")

    def choose(self, slug: str, *, reihe: str = "", thema: str = "", actor: str) -> None:
        """Keep both for the article; an empty one is no choice."""
        self.check_series(reihe)
        if thema == LOCKED:
            thema = self.of(slug).get("thema", "")
        if thema and thema not in self.topics() and thema != self.of(slug).get("thema"):
            raise KnowledgeError("dieses Thema gibt es nicht; lege es als neues Thema an")
        chosen = {name: value for name, value in (("reihe", reihe), ("thema", thema)) if value}
        # the dossier is kept while another series is chosen, so choosing by mistake loses nothing; it counts only in its own
        self._write(self._place(slug), {**chosen, **self._part(self._read(self._place(slug))), "von": actor, "am": _now()}, new=False)

    # -- dossiers ---------------------------------------------------------------------------------------------------------

    @staticmethod
    def _part(kept: dict) -> dict:
        """{"dossier": address, "teil": number} of a kept choice, {} if it is none."""
        try:
            address, number = dossier_address(kept.get("dossier")), kept.get("teil")
        except KnowledgeError:
            return {}
        return {"dossier": address, "teil": number} if type(number) is int and 1 <= number <= MAX_PART else {}

    def dossier(self, address: str) -> dict | None:
        """{"adresse", "titel", "einleitung"} as kept, None if there is no such dossier."""
        path = self.root / DOSSIERS / f"{dossier_address(address)}.json"
        kept = self._read(path)
        try:
            return {"adresse": address, "titel": _line(kept.get("titel"), MAX_TITLE, "der Titel"),
                    "einleitung": _line(kept.get("einleitung"), MAX_INTRODUCTION, "die Beschreibung")}
        except KnowledgeError:
            return None

    def _repeats(self, dossier: dict, texts=None) -> bool:
        texts = texts or self.articles._hidden_texts(record=False)
        return bool(self.articles.field_obstacles(dossier_fields(dossier), own=False, texts=texts))

    def dossiers(self) -> list[dict]:
        """The dossiers there are, by title; none that repeats hidden wording."""
        folder, found = self.root / DOSSIERS, []
        for path in sorted(folder.glob("*.json")) if folder.is_dir() else ():
            try:
                found.append(self.dossier(path.stem))
            except KnowledgeError:
                continue
        texts = self.articles._hidden_texts(record=False) if any(found) else None
        return sorted((d for d in found if d and not self._repeats(d, texts)), key=lambda d: d["titel"].casefold())

    def part(self, slug: str, *, aside: bool = False) -> dict | None:
        """The dossier the article is a part of, with ``teil``; None if none was chosen, and in another series, unless what is
        set ``aside`` meanwhile is asked for: it counts again as soon as the series is „Dossier“."""
        kept = self._read(self._place(slug))
        chosen = self._part(kept) if aside or kept.get("reihe") == "dossier" else {}
        there = self.dossier(chosen["dossier"]) if chosen else None
        return {**there, "teil": chosen["teil"]} if there else None

    def shown_part(self, slug: str, *, aside: bool = False) -> dict | None:
        """``part`` for a page: ``LOCKED`` for a dossier that repeats hidden wording."""
        part = self.part(slug, aside=aside)
        return {"adresse": LOCKED, "titel": LOCKED, "einleitung": LOCKED, "teil": part["teil"]} if part and self._repeats(part) else part

    def taken(self, *, but: str) -> dict[str, list[int]]:
        """{address of a dossier: the numbers other articles of this workspace have in it}. Other workspaces are not asked."""
        found: dict[str, list[int]] = {}
        for part in self._parts(but=but)[0].values():
            found.setdefault(part["dossier"], []).append(part["teil"])
        return {address: sorted(numbers) for address, numbers in found.items()}

    def _parts(self, *, but: str = "") -> tuple[dict[str, dict], int]:
        """({uid of an article of this workspace: the part it is, as ``_part``}, for those in the series „Dossier“; of how many
        articles the choice cannot be read)."""
        with self.articles.k._db() as db:
            uids = [row["uid"] for row in db.execute("SELECT uid FROM articles WHERE slug != ?", (but,))]
        parts, lost = {}, 0
        for uid in uids:
            try:
                data = self._kept(self._file(uid))
            except ReadingError:
                lost += 1
                continue
            if data.get("reihe") == "dossier" and (part := self._part(data)):
                parts[uid] = part
        return parts, lost

    def with_parts(self) -> tuple[list[dict], int, int]:
        """(``dossiers()``, each with ``teile``: its articles of this workspace by number, as a list of articles shows them, with
        ``teil``; how many articles are a part of a dossier that is not among them: gone, unreadable or repeating hidden wording;
        of how many articles the choice cannot be read). OSError if the folder of the dossiers cannot be listed."""
        try:
            os.scandir(self.root / DOSSIERS).close()        # ``glob`` finds nothing in a folder it may not read
        except FileNotFoundError:
            pass
        shown, (parts, lost) = {d["adresse"]: {**d, "teile": []} for d in self.dossiers()}, self._parts()
        there = {uid: part for uid, part in parts.items() if part["dossier"] in shown}
        for row in self.articles.listed(set(there)):
            shown[there[row["uid"]]["dossier"]]["teile"].append({**row, "teil": there[row["uid"]]["teil"]})
        for one in shown.values():
            one["teile"].sort(key=lambda row: row["teil"])
        return list(shown.values()), len(parts) - len(there), lost

    def new_dossier(self, titel, adresse, einleitung) -> dict:
        """The dossier as it would be kept. Without ``adresse`` its link is made of the title."""
        given = {"titel": _line(titel, MAX_TITLE, "der Titel"),
                 "einleitung": _line(einleitung, MAX_INTRODUCTION, "die Beschreibung")}
        given["adresse"] = dossier_address(str(adresse or "").strip() or address_from(given["titel"]))
        if there := next((d for d in self.dossiers() if d["adresse"] == given["adresse"] or _key(d["titel"]) == _key(given["titel"])), None):
            raise KnowledgeError(f"dieses Dossier gibt es schon: „{there['titel']}“. Wähle es in der Liste aus")
        if (self.root / DOSSIERS / f"{given['adresse']}.json").exists():
            raise KnowledgeError("ein Dossier mit diesem Link gibt es schon, es lässt sich hier aber nicht anzeigen; nimm einen anderen Link")
        self._refuse_hidden(given)
        return given

    def _refuse_hidden(self, given: dict) -> None:
        if texts_of_articles.plain_field_obstacles(self.articles.k.ctx, self.articles.k.authority, dossier_fields(given)):
            raise KnowledgeError("eine Angabe zum Dossier wiederholt gesperrten Wortlaut, oder das lässt sich gerade nicht prüfen")

    def add_dossier(self, titel, adresse, einleitung, *, actor: str) -> str:
        """Keep a new dossier; returns its address."""
        given = self.new_dossier(titel, adresse, einleitung)
        address = given.pop("adresse")
        try:
            self._write(self.root / DOSSIERS / f"{address}.json", {**given, "von": actor, "am": _now()}, new=True)
        except ReadingError as error:
            raise KnowledgeError(str(error)) from None
        return address

    def change_dossier(self, address: str, *, titel, einleitung, actor: str) -> None:
        """Another title or introduction. The link stays."""
        there = self.dossier(address)
        if there is None or self._repeats(there):
            raise KnowledgeError("dieses Dossier gibt es nicht")
        given = {"titel": _line(titel, MAX_TITLE, "der Titel"),
                 "einleitung": _line(einleitung, MAX_INTRODUCTION, "die Beschreibung")}
        if other := next((d for d in self.dossiers() if d["adresse"] != address and _key(d["titel"]) == _key(given["titel"])), None):
            raise KnowledgeError(f"so heißt schon ein anderes Dossier: „{other['titel']}“")
        self._refuse_hidden({**given, "adresse": address})
        self._write(self.root / DOSSIERS / f"{address}.json", {**given, "von": actor, "am": _now()}, new=False)

    @staticmethod
    def check_part(teil) -> int:
        text = str(teil or "").strip()
        if not re.fullmatch("[0-9]{1,2}", text) or not 1 <= int(text) <= MAX_PART:
            raise KnowledgeError(f"trage ein, der wievielte Teil der Artikel ist: eine Zahl von 1 bis {MAX_PART}")
        return int(text)

    def choose_dossier(self, slug: str, address: str, teil, *, actor: str) -> None:
        """Make the article a part of the dossier, and its series „Dossier“. ``""``: of none."""
        chosen = {}
        if address:
            there = self.dossier(address)
            if there is None or self._repeats(there):
                raise KnowledgeError("dieses Dossier gibt es nicht; lege es als neues Dossier an")
            chosen = {"dossier": address, "teil": self.check_part(teil)}
        self._write(self._place(slug), {**self.of(slug), "reihe": "dossier", **chosen, "von": actor, "am": _now()}, new=False)
