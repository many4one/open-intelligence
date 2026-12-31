"""Where an article is sorted in on the public site: its series (``reihe``) and its topic (``thema``), ADR-082.

Both are chosen by a person and say nothing about what an article may be used for. So they are no part of a version and no
release binds them: they can change at any time, and the package takes what is chosen when it is made.

They lie beside the store, like the pictures: ``einordnung/<workspace>/<uid of the article>.json`` holds the choice for an
article, ``einordnung/themen/<key>.json`` one topic a person added. The added topics are offered in every workspace of the
store, since the public site has one list; whoever adds one is told so. Nothing in this folder is trusted: a file that
is not what this module writes counts as no choice.

A topic is a person's own words. A block or a deletion does not reach these files, as it does not reach the tray. While wording is
blocked, a name that repeats it (by the one rule for fields, from ``MIN_REUSE_CHARS`` characters on) is not offered or shown in the
workspace where it is blocked (all, if it is public), and stops a package there. Another workspace does not know that block: it
goes on offering the name and hands it out. After a **deletion** nothing is left to compare with: the name is offered and goes out
like any other, until a person chooses another one."""

from __future__ import annotations

import hashlib
from pathlib import Path
import re
import unicodedata

from open_intelligence.knowledge import articles as texts_of_articles
from open_intelligence.knowledge.lesung import ReadingError
from open_intelligence.knowledge.lesung_ablage import Orders, _now
from open_intelligence.knowledge.store import KnowledgeError

FOLDER = "einordnung"
ADDED = "themen"
SERIES = {"kompakt": "Kompakt", "analyse": "Analyse", "dossier": "Dossier"}
SERIES_WORDS = {"kompakt": "Kompakt (3 bis 8 Seiten, eine enge Frage)", "analyse": "Analyse (10 bis 25 Seiten, vertieft)",
                "dossier": "Dossier (Teil einer Artikelreihe)"}
TOPICS = ("Geld und Vorsorge", "Digitales und Daten", "Steuern und Wirtschaft", "Energie und Klima")     # those of denkgut.eu
MAX_TOPIC = 40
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


class Filing:
    """The choices for the articles of one workspace. ``beside``: the folder the trays and the pictures lie in."""

    def __init__(self, articles, beside: Path):
        self.articles = articles
        self.root = Path(beside) / FOLDER

    def _read(self, path: Path) -> dict:
        if self.root.is_symlink() or path.parent.is_symlink():
            return {}
        try:
            return Orders._read(path) or {}
        except ReadingError:
            return {}

    def _write(self, path: Path, data: dict, *, new: bool) -> None:
        for folder in (self.root, path.parent):
            if folder.is_symlink():
                raise KnowledgeError("der Ordner für Format und Thema darf keine Verknüpfung sein")
            folder.mkdir(mode=0o700, exist_ok=True)
        Orders._write(path, data, new=new)

    def _place(self, slug: str) -> Path:
        return self.root / self.articles.k.ctx.directory.name / f"{self.articles.article(slug)['uid']}.json"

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
        self._write(self._place(slug), {**chosen, "von": actor, "am": _now()}, new=False)
