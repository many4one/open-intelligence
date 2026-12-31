"""The reading of a flowing text against its sources before a release (ADR-082, addendum of 31.12.2026): a Claude session
that did not write it reads every sentence beside the quotes of its notes and files a verdict on each (``Checks``).

- **What the session gets** is decided and recorded like the article of a research order: ``Articles.model_subject`` (a
  draft, nothing hidden in it, every original open to an external model), then hidden wording of any length.
- **What is kept** lies beside the store like the tray, ``gegenpruefung/<workspace>/<uid of the article>.json``: per place a
  salted mark of its words, the names and addresses of its sources and the quotes there, with the verdict. No words of the
  article and no quote. A place whose mark is known is unchanged; a sentence that changed has to be read again. The salt
  lies in the same file: it keeps marks of different articles apart, and does not stop whoever has the file from trying a guess.
- **Information, no lock:** nothing here stops or allows a release. Nothing in the folder is trusted: a file that is not what this
  module writes counts as no reading.

A verdict is what a model said. Nobody confirmed it, and the program cannot know whether another agent than the writer gave it."""

from __future__ import annotations

from collections import Counter
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from datetime import datetime
import hashlib
import hmac
import json
from pathlib import Path
import re
import secrets
import sqlite3

from open_intelligence.data import output, protection, scope
from open_intelligence.data.original_store import StoreError
from open_intelligence.documents import source_text
from open_intelligence.knowledge import articles as texts_of_articles, flowown, flowtext
from open_intelligence.knowledge.lesung import PROVIDER_URL, ReadingError, Repeats, _hidden, handed_out, stores_of
from open_intelligence.knowledge.lesung_ablage import Orders, _now
from open_intelligence.knowledge.store import MAX_QUOTE_CHARS, KnowledgeError, _masked

FOLDER = "gegenpruefung"
LOCK = ".gegenpruefung.lock"    # one filing at a time in a workspace; never written to
OPEN = ("teilweise", "nicht_getragen", "ohne_beleg")
VERDICTS = ("getragen", *OPEN, "eigene")
FIELDS = ("nr", "urteil", "grund", "vorschlag")
MAX_REASON, MAX_PROPOSAL = 600, 1_500
AROUND = 800                    # characters of the stored text shown before and after a quote
_SORTS = {"": "Satz", "#": "Überschrift", "|": "Tabelle", "!": "Bild", ">": "Gespräch"}
NOT_USABLE = "der Ordner gegenpruefung neben dem Bestand ist nicht benutzbar; nichts gespeichert"
NOT_CHECKABLE = "nicht prüfbar: gesperrt, für externe KI nicht erlaubt oder nicht lesbar"


@contextmanager
def _refusals():
    """What the decision refuses, as one message the command line knows in German."""
    try:
        yield
    except StoreError as error:
        raise ReadingError(f"article not read: {error.detail or error}") from None


@dataclass(frozen=True)
class Place:
    """A sentence, heading, table, picture or field for search engines of a text, as it is read and judged."""
    number: int
    sort: str
    words: str                  # as they stand in the body
    notes: tuple[int, ...]
    claims: tuple[int, ...]     # the quotes that stand inside its words
    basis: str                  # what its mark is made of

    @property
    def shown(self) -> str:
        """Its words with ``[12]`` for a note and ``[Zitat]`` for a quote inside them, without the sign of a heading."""
        words = re.sub(r"^#+\s+", "", self.words) if self.sort in ("Titel", "Überschrift") else self.words
        return flowown.CLAIM.sub("[Zitat]", flowown.NOTE.sub(r"[\1]", words))


def places(body: str, states: dict[int, str] | None = None) -> list[Place]:
    """What is judged of ``body``, in the order of the text. Not the locked quotes and the lines of the list of the sources.
    ``states``: the evidence state of each claim, so that another quote behind the same claim makes its places new."""
    text, seo = flowtext.split_seo(body)
    hanging: dict[int, list] = {}

    def stands(claims) -> list:
        return [[claim, (states or {}).get(claim)] for claim in claims]
    for line in flowown.source_lines(text):
        hanging.setdefault(line.number, []).append([line.label, line.address, stands(sorted(line.claims))])
    found = [("Titel" if re.match(r"#\s", words) else _SORTS[sort], words) for sort, words in flowown.pieces(text)]
    found += [(label, seo[name]) for name, label in flowtext.SEO_FIELDS.items() if name != "adresse" and seo.get(name)]
    rows = []
    for sort, words in found:
        notes = [(int(number), address) for number, address in flowown.NOTE.findall(words)]
        # the number of a note is no part of it: it moves when another note is put in before it
        claims = tuple(dict.fromkeys(map(int, flowown.CLAIM.findall(words))))
        basis = [sort, " ".join(flowown.NOTE.sub("[]", words).split()), [[a, sorted(hanging.get(n, ()))] for n, a in notes], stands(claims)]
        rows.append((sort, words, tuple(dict.fromkeys(n for n, _ in notes)), claims, json.dumps(basis, ensure_ascii=False)))
    around = ["", *(basis for *_, basis in rows), ""]
    times, seen = Counter(around), Counter()
    out = []
    for number, (sort, words, notes, claims, basis) in enumerate(rows, 1):
        seen[basis] += 1        # the same words twice: which one is meant is known only while there are as many and beside the same
        out.append(Place(number, sort, words, notes, claims, basis if times[basis] == 1 else json.dumps(
            [basis, seen[basis], times[basis], around[number - 1], around[number + 1]])))
    return out


def _well_formed(data: dict, uid: str) -> bool:
    """Whether a file has the shape ``Checks.save`` gives it, for this article."""
    def record(one) -> bool:
        if not isinstance(one, dict) or set(one) != {"urteil", "grund", "vorschlag", "von", "am", "version", "sha"} \
                or type(one["version"]) is not int or not all(isinstance(v, str) for k, v in one.items() if k != "version") \
                or one["urteil"] not in VERDICTS or len(one["grund"]) > MAX_REASON or len(one["vorschlag"]) > MAX_PROPOSAL:
            return False
        try:
            return datetime.fromisoformat(one["am"]).tzinfo is not None
        except ValueError:
            return False
    kept = data.get("stellen")
    return data.get("artikel") == uid and isinstance(data.get("salz"), str) and bool(re.fullmatch("[0-9a-f]{32}", data["salz"])) \
        and isinstance(kept, dict) and all(re.fullmatch("[0-9a-f]{64}", mark) and record(one) for mark, one in kept.items())


class Checks:
    """The readings of the articles of one workspace. ``beside``: the folder the trays lie in."""

    def __init__(self, articles, beside: Path):
        self.articles, self.k = articles, articles.k
        self.root = Path(beside) / FOLDER

    # -- the file ---------------------------------------------------------------------------------------------------------

    def _file(self, slug: str) -> tuple[Path, str]:
        uid = self.articles.article(slug)["uid"]
        return self.root / self.k.ctx.directory.name / f"{uid}.json", uid

    def _kept(self, slug: str) -> dict:
        """The file of the article, or an empty one with a new salt where there is none to be believed."""
        path, uid = self._file(slug)
        try:
            data = {} if self.root.is_symlink() or path.parent.is_symlink() else Orders._read(path) or {}
        except (ReadingError, OSError):
            data = {}
        return data if _well_formed(data, uid) else {"artikel": uid, "salz": secrets.token_hex(16), "stellen": {}}

    @contextmanager
    def _alone(self, slug: str):
        """The place of the file, for one filing at a time: nobody writes over the verdicts another one has just filed."""
        path, _ = self._file(slug)
        Orders.folders(self.root, path.parent)
        with ExitStack() as held:
            try:
                held.enter_context(scope._locked(path.parent / LOCK))
            except OSError:
                raise ReadingError(NOT_USABLE) from None
            yield path

    def _marked(self, kept: dict, body: str) -> list[tuple[Place, str, dict | None]]:
        """(place, its mark, what is kept of it) of every place of ``body``."""
        salt = bytes.fromhex(kept["salz"])
        states = {claim: now["state_uid"] for claim, now in self.k.rests_on(set(flowown.CLAIM.findall(body))).items()}
        marks = [(place, hmac.new(salt, place.basis.encode(), hashlib.sha256).hexdigest()) for place in places(body, states)]
        return [(place, mark, kept["stellen"].get(mark)) for place, mark in marks]

    def _repeats(self, slug: str):
        """A function (text, when it was written): whether it repeats wording hidden in any original this article ever quoted,
        however short, or hidden here at all; also if that cannot be said now."""
        ever = self.k.sources_ever(self.articles.cited_ever(slug)).values()
        if None in ever:
            return lambda text, written="": True
        known = Repeats(self.k, originals={sha for found in ever for sha in found})
        return lambda text, written="": known.of(written)(text)

    # -- the session --------------------------------------------------------------------------------------------------------

    def _draft(self, slug: str) -> tuple[tuple, object, dict]:
        """(when the reading began, the draft as the subject of the decision, its material). Refuses what may not go to an
        external model now."""
        since = output.begin(self.k.ctx)            # before the first read (ADR-079, E-1)
        with _refusals():
            subject = self.articles.model_subject(slug)
            material = subject.material()
            protection.examine_model_request(self.k.ctx, self.k.authority, subject, protection.ModelEndpoint(PROVIDER_URL), env={})
        return since, subject, material

    def _hand_out(self, slug: str, draft: tuple, text: str, *, read=None, more=()) -> str:
        """``text`` for the session: decided for the whole draft, recorded, then returned. ``read``: the stored texts it was made
        from (``_quote``); ``more``: other words that must repeat nothing hidden either, now and when it goes out."""
        since, subject, material = draft
        begun = self.articles._raw_version(slug, 1)["created_at"]       # a later version may have kept the words

        def repeats() -> bool:
            asked = self._repeats(slug)
            return any(asked(one, begun) for one in (text, material["body"])) or any(asked(one) for one in more)
        if repeats():
            raise ReadingError("im Artikel steht gesperrter Wortlaut, oder das lässt sich gerade nicht prüfen; er geht an "
                               "keine Claude-Sitzung")
        with _refusals():
            return handed_out(self.k, text, (), subject=subject, since=since, unchanged=lambda stores: not repeats() and all(
                _hidden(stores, sha, version, stored) == hidden for sha, version, stored, hidden in (read or {}).values()))

    def _quote(self, claim: int, repeats, read: dict, wide: dict, *, source: bool = False) -> list[str]:
        """The lines on a quote: its words and what stands around them in the stored text, with ``source`` also the address of
        its document. ``wide`` takes the longer piece that was compared with what is hidden, for ``_hand_out``."""
        try:
            row = self.articles._quote_evidence(claim)
            if row is None:
                raise KnowledgeError("no locked quote")
            at, start, end = row["text_version"], row["char_start"], row["char_end"]
            if at not in read:
                version, stored = self.k.text_version(at), self.k.read_text(at)
                with stores_of(self.k) as stores:
                    read[at] = version["original_sha256"], version["sha256"], stored, \
                        _hidden(stores, version["original_sha256"], version["sha256"], stored)
            *_, stored, hidden = read[at]
            text, more = _masked(stored, hidden), AROUND + MAX_QUOTE_CHARS
            piece = text[max(0, start - more):end + more]                       # so a hidden wording is not cut in two
            if any(a < end and start < b for a, b in hidden) or repeats(piece):
                raise KnowledgeError("hidden")
            address = source_text.find_by_sha(self.k.ctx, self.k.authority, read[at][0])[1].source_url if source else ""
        except (KnowledgeError, StoreError, source_text.OriginalError, OSError, sqlite3.Error):
            return [f"  Zitat {NOT_CHECKABLE}"]
        wide[claim] = piece
        page = (f" (PDF-Seite {row['page']})" if row["page"] else "") + (f" aus {address}" if address else "")
        return [f"  {name}: {' '.join(part.split())}" for name, part in (
            (f"Zitat{page}", text[start:end]), ("davor", text[max(0, start - AROUND):start]), ("danach", text[end:end + AROUND]))]

    def listing(self, slug: str, *, everything: bool = False) -> str:
        """The places of the latest version for the session, with the quotes of their notes. Those known from the last
        reading are counted only, unless ``everything`` is asked for."""
        draft = self._draft(slug)
        material, repeats, read, wide = draft[2], self._repeats(slug), {}, {}
        rows = self._marked(self._kept(slug), material["body"])
        known = [found for *_, found in rows if found]
        lines = [f"Artikel {slug} | Version {material['version']} | {len(rows)} Stellen, {len(rows) - len(known)} zu prüfen, "
                 f"{len(known)} unverändert seit der letzten Gegenprüfung (davon {sum(f['urteil'] in OPEN for f in known)} offen)"]
        if len(known) == len(rows):
            lines.append("Alles unverändert: Jede Stelle dieser Fassung ist schon gegengeprüft.")
        asked = [(place, found) for place, _, found in rows if everything or not found]
        own = self.articles.own_text(slug)
        for place, found in asked:
            hers = " (mit Worten der Autorin)" if flowown.own_places(place.words, own) else ""
            lines.append(f"{place.number}. {place.sort}{hers}: {place.shown}" + (f" (bisher: {found['urteil']})" if found else ""))
            lines += [said for claim in place.claims for said in self._quote(claim, repeats, read, wide, source=True)]
        lines_of: dict[int, list] = {}
        for line in flowown.source_lines(material["body"]):
            lines_of.setdefault(line.number, []).append(line)
        numbers = sorted({n for place, _ in asked for n in place.notes})
        lines += ["--- Fußnoten"] if numbers else []
        for number in numbers:
            lines += [f"[{number}] {line.label} ({line.address})" for line in lines_of.get(number, ())] or [f"[{number}] steht nicht im Quellenverzeichnis"]
            claims = dict.fromkeys(claim for line in lines_of.get(number, ()) for claim in line.claims)
            lines += [said for claim in claims for said in self._quote(claim, repeats, read, wide)] or ["  ohne Zitat"]
        return self._hand_out(slug, draft, "\n".join(lines) + "\n", read=read, more=tuple(wide.values()))

    def save(self, slug: str, data, *, basis: int, actor: str) -> str:
        """Keep the verdicts ``data`` on version ``basis``: one for every place that is new or changed, or nothing is kept. An
        unchanged place keeps its verdict unless a new one is given. Returns the answer for the session."""
        with self._alone(slug) as path:
            return self._save(slug, path, data, basis=basis, actor=actor)

    def _save(self, slug: str, path: Path, data, *, basis: int, actor: str) -> str:
        draft = self._draft(slug)
        material = draft[2]
        if material["version"] != basis:
            raise ReadingError(f"der Artikel steht bei Version {material['version']}, nicht bei {basis}; hole die Stellen neu")
        kept = self._kept(slug)
        rows = self._marked(kept, material["body"])
        given = _judged(data, {place.number: place for place, *_ in rows})
        if missing := [place.number for place, _, found in rows if not found and place.number not in given]:
            raise ReadingError("es fehlen Urteile zu den Stellen " + ", ".join(map(str, missing)))
        words = {f"Stelle {number}, {name}": one[name] for number, one in given.items() for name in ("grund", "vorschlag") if one[name]}
        repeats = self._repeats(slug)
        bad = [name for name, text in words.items() if repeats(text)]
        if bad or texts_of_articles.plain_field_obstacles(self.k.ctx, self.k.authority, words, own=False):
            raise ReadingError((", ".join(bad) or "ein Grund oder Vorschlag") + ": wiederholt gesperrten Wortlaut, oder das lässt "
                               "sich gerade nicht prüfen")
        by = {"von": actor, "am": _now(), "version": basis, "sha": material["version_sha256"]}
        kept["stellen"] = {mark: {**given[place.number], **by} if place.number in given else found for place, mark, found in rows}
        still = [place.number for place, mark, _ in rows if kept["stellen"][mark]["urteil"] in OPEN]
        answer = self._hand_out(slug, draft, f"Artikel {slug} | Version {basis} | {len(rows)} Stellen gegengeprüft, " + (
            f"{len(still)} offen: {', '.join(map(str, still))}" if still else "nichts offen") + "\n", more=tuple(words.values()))
        try:
            Orders._write(path, kept, new=False)
        except OSError:
            raise ReadingError(NOT_USABLE) from None
        return answer + "Gespeichert.\n"

    # -- the page of the article ----------------------------------------------------------------------------------------------

    def shown(self, slug: str, version: dict) -> dict | None:
        """``{am, stellen, neu, offen}`` for the page: the day of the last reading, how many places ``version`` (as it may be
        shown) has, how many of them are new or changed since, and the open ones as ``{urteil, satz, grund, vorschlag}``.
        None if there was no reading. Reads no original. A place that is not on the page is not told of either."""
        kept = self._kept(slug)
        if not kept["stellen"]:
            return None
        rows = self._marked(kept, self.articles._raw_version(slug, version["number"])["body"])
        still, repeats = [(place, found) for place, _, found in rows if found and found["urteil"] in OPEN], None
        offen = []
        for place, found in still:
            repeats = repeats or self._repeats(slug)
            there = place.words in (version["body"] or "")
            offen.append({"urteil": found["urteil"], "satz": place.shown if there else texts_of_articles.HIDDEN, **{
                name: found[name] if there and not repeats(found[name], found["am"]) else texts_of_articles.HIDDEN
                for name in ("grund", "vorschlag") if found[name]}})
        return {"am": max(kept["stellen"].values(), key=lambda one: datetime.fromisoformat(one["am"]))["am"], "stellen": len(rows),
                "neu": sum(found is None for *_, found in rows), "offen": offen}


def _judged(data, known: dict[int, Place]) -> dict[int, dict]:
    """{number: {urteil, grund, vorschlag}} of a file of verdicts, or what is wrong with it."""
    if not isinstance(data, list):
        raise ReadingError('die Datei ist eine Liste von Urteilen: [{"nr": 12, "urteil": "teilweise", "grund": "…", "vorschlag": "…"}]')
    out, bare = {}, []
    for at, one in enumerate(data, 1):
        if not isinstance(one, dict) or type(one.get("nr")) is not int:
            raise ReadingError(f"Eintrag {at}: nr ist die Nummer einer Stelle")
        number = one["nr"]
        if more := sorted(set(one) - set(FIELDS)):
            raise ReadingError(f"Stelle {number}: unbekannte Angabe {', '.join(more)}; erlaubt sind {', '.join(FIELDS)}")
        if number not in known:
            raise ReadingError(f"Stelle {number} gibt es in dieser Fassung nicht")
        if number in out:
            raise ReadingError(f"Stelle {number} steht mehrmals in der Datei")
        verdict, reason, proposal = one.get("urteil"), one.get("grund", ""), one.get("vorschlag", "")
        if verdict not in VERDICTS:
            raise ReadingError(f"Stelle {number}: urteil ist eines von {', '.join(VERDICTS)}")
        if not isinstance(reason, str) or not isinstance(proposal, str) or re.search("[\ud800-\udfff]", reason + proposal):
            raise ReadingError(f"Stelle {number}: grund und vorschlag sind Text")
        reason, proposal = " ".join(reason.split()), proposal.strip()
        if len(reason) > MAX_REASON or len(proposal) > MAX_PROPOSAL:
            raise ReadingError(f"Stelle {number}: zu lang; grund hat höchstens {MAX_REASON} Zeichen, vorschlag {MAX_PROPOSAL}")
        if not reason and not (verdict == "getragen" and known[number].notes):
            bare.append(str(number))
        if proposal and verdict not in OPEN:
            raise ReadingError(f"Stelle {number}: einen Vorschlag gibt es nur bei {', '.join(OPEN)}")
        out[number] = {"urteil": verdict, "grund": reason, "vorschlag": proposal}
    if bare:
        raise ReadingError(f"{'Stelle' if len(bare) == 1 else 'Stellen'} {', '.join(bare)}: grund fehlt; nur „getragen“ mit eigener Fußnote "
                           "braucht keinen")
    return out
