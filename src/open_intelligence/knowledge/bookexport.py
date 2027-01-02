"""A book handed out for the press (ADR-082, addendum „Handing out a book“): a folder for denkgut.eu with

- ``buch.json``: title, the released versions in their order, the footnotes of every chapter and the list of sources;
- ``kapitel/…``: for every chapter that is for the book only the package of its released version, byte for byte as it was made;
- ``manifest.json``: the SHA-256 of every file.

A chapter that stands on the public site is named with its version, not copied: denkgut.eu has it. Nothing is printed or uploaded here.

There is no second rule for what may go out. Every chapter has to be released and needs a package that holds now (``Packages``: release,
sources, quotes, pictures); a missing one of a text for the book only is made first, as its own button would. Then the whole goes through
the staging and one decision (``subjects.BookSubject``), in which every chapter is asked once more. The words around the chapters are
compared with hidden wording; words a person typed before a deletion go out only after they were read again (``Books``).

The button is the decision of a person that these released versions are printed. The release itself keeps its purpose. What was handed
out is noted in the file of the book (``ausgaben``), not in the database: no schema step."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3

from open_intelligence.cases.store import CaseError
from open_intelligence.core.foundation import digest
from open_intelligence.data import output, protection
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import ScopeError
from open_intelligence.knowledge import articles as texts_of_articles, booklength, books, flowown, store as knowledge_store, subjects, texts
from open_intelligence.knowledge.citations import NO_NAME, Citations, footnotes, printed
from open_intelligence.knowledge.export import ExportError, not_recorded, verify_files
from open_intelligence.knowledge.filing import address_from
from open_intelligence.knowledge.flowexport import FORMAT as PACKAGE, Packages, content_affected, package_affected
from open_intelligence.knowledge.flowtext import PUBLIC_PURPOSE
from open_intelligence.knowledge.lesung import ReadingError
from open_intelligence.knowledge.lesung_ablage import _now
from open_intelligence.knowledge.store import KnowledgeError

FORMAT = "open-intelligence/denkgut-buch/v2"
PURPOSE = "Gedrucktes Buch bei Denkgut"
CHAPTERS = "kapitel"
BOOK_ONLY, ON_SITE = "buchtext", "website"


class Editions:
    """What a book of ``store`` (``Books``) hands out."""

    def __init__(self, store: books.Books):
        self.books, self.articles, self.k = store, store.articles, store.k

    # -- what the page shows --------------------------------------------------------------------------------------------------

    def shown(self, book: str) -> dict:
        """The book as its page for the press shows it: ``buch`` (``Books.shown``), per chapter its ``anmerkungen`` (every note of the
        text) and the ``fussnoten`` made of them, the ``quellen``,
        what stands against handing it out (``hindernisse``), what nobody checked yet (``offen``), the ``ausgaben``, newest first,
        each with ``gilt``: whether the book still is what was handed out. Drafts count as they are now."""
        there = self.books.shown(book)
        kept, hidden = self.books._read(book), self.articles._hidden_texts()
        cited = Citations(self.articles, self._covered(kept["quellen"], hidden))
        bodies, problems = [], []
        for one in there["kapitel"]:
            problem = self._problem(one)
            if problem:
                problems.append(f"{one['titel']}: {problem}")
            if one["slug"]:
                body = self.articles.shown(one["slug"], one["fassung"])[0]["body"] if one["fassung"] else None
                try:
                    cited.notes(body or "")
                except KnowledgeError as error:
                    problems.append(f"{one['titel']}: {error}")
                    continue
                bodies.append((one["id"], body or ""))
        if not there["kapitel"]:
            problems.append("das Buch hat noch kein Kapitel")
        notes, sources = cited.of(bodies)
        feet, titles = {}, {one["id"]: one["titel"] for one in there["kapitel"]}
        for chapter, body in bodies:
            try:
                feet[chapter] = footnotes(body, notes[chapter], sources)
            except KnowledgeError as error:
                feet[chapter] = []
                problems.append(f"{titles[chapter]}: {error}")
        if self._cover(notes, sources, feet, hidden):
            problems.append("der Name einer Quelle ist gerade verdeckt, weil er gesperrten Wortlaut enthält, oder das lässt sich gerade nicht prüfen")
        problems += self._aged(kept, sources)
        length = self._length(kept, there["kapitel"], dict(bodies), feet, sources)
        now = self._inhalt(there, kept, feet, sources)
        editions = [{**one, "gilt": not problems and one["inhalt"] == now} for one in reversed(kept["ausgaben"])]
        return {"buch": there, "anmerkungen": notes, "fussnoten": feet, "quellen": sources, "hindernisse": problems,
                "offen": [*_open(notes, feet, sources, there["kapitel"]), *_too_long(length)],
                "umfang": length,
                "ausgaben": editions}

    def _cover(self, notes: dict[str, list[dict]], sources: list[dict], feet: dict[str, list[dict]], hidden) -> bool:
        """Cover every word about a source that repeats hidden wording: names also come from the documents of the cases. Returns whether any did."""
        fields = [(one, name) for one in sources for name in ("kurz", "voll", "kurz_auto", "voll_auto", "eintrag")] \
            + [(note, name) for found in notes.values() for note in found for name in ("text", "stelle")] \
            + [(one, "text") for found in feet.values() for one in found]
        for (one, name), words in zip(fields, self.articles.shown_fields([one[name] for one, name in fields], hidden), strict=True):
            one[name] = words
        for one in sources:
            one["namen"] = self.articles.shown_fields(one["namen"], hidden) if len(one["namen"]) > 1 else []
            one["verdeckt"] = any(texts_of_articles.HIDDEN in one[name] for name in ("kurz", "voll", "kurz_auto", "voll_auto", "eintrag"))
        return any(one["verdeckt"] for one in sources) or any(texts_of_articles.HIDDEN in note["text"] for found in (*notes.values(), *feet.values()) for note in found)

    def _covered(self, typed: dict[str, dict], hidden) -> dict[str, dict]:
        out = {}
        for key, one in typed.items():
            places = self.books._covered(one["stellen"], hidden)
            out[key] = {**one, **self.books._covered({name: one[name] for name in books.SOURCE}, hidden), "stellen": places}
        return out

    @staticmethod
    def _problem(one: dict) -> str:
        """Why a chapter (``Books.shown``) cannot go out as it is; ""."""
        if one["stand"] != books.RELEASED:
            return "noch nicht freigegeben"
        if one["warnen"]:
            return "im Titel des Textes fehlt „Buch:“"
        return "" if one["nur_buch"] is not None else "der Titel ist gerade verdeckt"

    @staticmethod
    def _inhalt(there: dict, kept: dict, feet: dict, sources: list[dict]) -> str:
        """What a book consists of, as one sum: the released versions in their order and every word around them."""
        return digest(json.dumps([kept["titel"], kept["untertitel"], kept["format"], kept["umfang"], [[one["nr"], one["slug"], one.get("fassung")] for one in there["kapitel"]],
                                  [[[one["nummer"], one["text"]] for one in feet.get(chapter["id"], ())] for chapter in there["kapitel"]],
                                  [one["eintrag"] for one in sources]], ensure_ascii=False).encode("utf-8"))

    def _length(self, kept: dict, chapters: list[dict], bodies: dict[str, str], feet: dict[str, list[dict]], sources: list[dict]) -> dict:
        """``booklength.plan`` of the book: an estimate, the press counts."""
        form, measured = booklength.FORMATS[kept["format"]], []
        for one in chapters:
            body = bodies.get(one["id"], "")
            quotes = {claim: "x" * (row["char_end"] - row["char_start"]) for claim in {int(n) for n in flowown.CLAIM.findall(printed(body))}
                      if (row := self.articles._quote_evidence(claim))}
            measured.append({"id": one["id"], "seiten": one["seiten"],
                             **(booklength.measured(body, form, quotes, [foot["text"] for foot in feet.get(one["id"], ())]) if body and books.has_text(body) else {})})
        small = [booklength.small_print([one["eintrag"] for one in sources], form)]
        return booklength.plan(measured, small, int(kept["umfang"]) if kept["umfang"] else None, form)

    def shorten(self, book: str, stand: int, case: str, *, actor: str) -> tuple[int, list[str]]:
        """An order for every chapter that has to be shorter for the book to get to its pages. Returns (how many, what was refused)."""
        shown = self.shown(book)
        if shown["buch"]["stand"] != stand:
            raise KnowledgeError(books.CHANGED)
        wanted = [one for one in shown["umfang"]["kapitel"] if "hoechstens" in one]
        if not wanted:
            raise KnowledgeError("kein Kapitel muss kürzer werden")
        busy = "Der Bestand ist gerade beschäftigt. Versuche es gleich noch einmal"      # said here: orders placed before stay in the tray
        names, placed, refused = {one["id"]: one["titel"] for one in shown["buch"]["kapitel"]}, 0, []
        for one in wanted:
            try:
                _, stand = self.books.shorten(book, stand, one["id"], case, one, actor=actor)
                placed += 1
            except (KnowledgeError, ReadingError, CaseError, StoreError, ScopeError, OSError) as error:
                stand = getattr(error, "stand", stand)
                refused.append(f"{names[one['id']]}: {error}")
            except sqlite3.OperationalError as error:
                stand = getattr(error, "stand", stand)
                refused.append(f"{names[one['id']]}: {busy}")
        return placed, refused

    # -- handing out ------------------------------------------------------------------------------------------------------------

    def export(self, book: str, stand: int, root: Path, *, actor: str, progress=None) -> dict:
        """Hand the book out into a new folder in ``root``. ``stand``: what the page showed. Returns ``{out_dir, offen}``."""
        say = progress or (lambda *_: None)
        root, stamp = Path(root).resolve(), datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        for at, one in enumerate(chapters := self._ready(book, stand), 1):
            say(f"Paket zu „{one['titel']}“ prüfen", at, len(chapters))
            if self._package(one) is None:
                if not one["nur_buch"]:
                    raise ExportError([f"{one['titel']}: dieser Artikel ist für die Website, und zu seiner freigegebenen Fassung gibt es kein Paket, "
                                       "das noch gilt. Gib ihn zuerst auf seiner Seite aus und veröffentliche ihn bei Denkgut"])
                try:
                    Packages(self.articles, self.books.beside).export(one["slug"], root / f"{one['slug']}-{stamp}", purpose=PUBLIC_PURPOSE,
                                                                      actor=actor, number=one["fassung"])
                except ExportError as error:
                    raise ExportError([f"{one['titel']}: {problem}" for problem in error.obstacles]) from None
        say("Buch zusammenstellen", 1, 1)
        root.mkdir(parents=True, exist_ok=True)
        with output.staging(self.k.ctx) as stage:       # before anything of the book is read (E-3)
            stage.check_whole(also=knowledge_store.passing_on_marks)
            if wanting := texts_of_articles.public_marks_obstacles(self.k.ctx, self.k.authority, "the text"):
                raise ExportError(wanting)
            return self._write(stage, book, stand, root, stamp, actor)

    def _ready(self, book: str, stand: int) -> list[dict]:
        there = self.books.shown(book)
        if there["stand"] != stand:
            raise KnowledgeError(books.CHANGED)
        problems = [f"{one['titel']}: {problem}" for one in there["kapitel"] if (problem := self._problem(one))]
        if problems or not there["kapitel"]:
            raise ExportError(problems or ["das Buch hat noch kein Kapitel"])
        return there["kapitel"]

    def _package(self, one: dict) -> dict | None:
        """The newest package of the released version of a chapter that holds now, as {ordner, manifest, sha256}."""
        for row in reversed(Packages(self.articles, self.books.beside).exports(one["slug"])):
            if row["number"] == one["fassung"] and row["purpose"] == PUBLIC_PURPOSE and row["holds"]:
                folder = Path(row["out_dir"])
                manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
                if manifest.get("format") == PACKAGE and not verify_files(folder, manifest, row["manifest_sha256"]):
                    return {"ordner": folder, "manifest": manifest, "sha256": row["manifest_sha256"]}
        return None

    def _write(self, stage, book: str, stand: int, root: Path, stamp: str, actor: str) -> dict:
        there, chapters, packages = self.books._read(book), self._ready(book, stand), []
        for one in chapters:
            found = self._package(one)
            if found is None:
                raise ExportError([f"{one['titel']}: das Paket gilt nicht mehr; versuche es noch einmal"])
            packages.append(found)
        bodies = [(one["id"], self.articles._raw_version(one["slug"], one["fassung"])["body"]) for one in chapters]
        notes, sources = Citations(self.articles, there["quellen"]).of(bodies)
        feet, listed = {chapter: footnotes(body, notes[chapter], sources) for chapter, body in bodies}, []
        for at, (one, package) in enumerate(zip(chapters, packages, strict=True), 1):
            content, number = package["manifest"], int(one["nr"]) if one["nr"] else None
            entry = {"nummer": number, "titel": books.without_prefix(one["text"]), "art": BOOK_ONLY if one["nur_buch"] else ON_SITE,
                     "artikel": {"kennung": content["article"]["slug"], "uid": content["article"]["uid"]},
                     "fassung": {name: content["version"][name] for name in ("number", "uid", "sha256")}, "paket_manifest_sha256": package["sha256"]}
            entry["fassung"]["nummer"] = entry["fassung"].pop("number")
            if one["nur_buch"]:
                entry["paket"] = f"{CHAPTERS}/{at:02d}-{one['slug']}"
                self._copy(package, stage.path / entry["paket"])
            entry["fussnoten"] = feet[one["id"]]
            listed.append(entry)
        length = self._length(there, chapters, dict(bodies), feet, sources)
        open_ = [*_open(notes, feet, sources, chapters), *_too_long(length)]
        data = {"format": FORMAT, "bedeutung": "Freigegebene Kapitel für ein gedrucktes Buch. Selbst noch keine Veröffentlichung.",
                "buch": {"uid": book, "titel": there["titel"], "untertitel": there["untertitel"], "format": there["format"],
                                                           "hoechstens_seiten": length["gewuenscht"], "geschaetzte_seiten": length["heute"]}, "kapitel": listed,
                "quellen": [{"kennung": one["kennung"], "eintrag": one["eintrag"]} for one in sources], "offen": open_}
        (stage.path / "buch.json").write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        files = sorted(path for path in stage.path.rglob("*") if path.is_file())
        manifest = {"format": FORMAT, "kind": "released chapters of a book for the press (not a publication)", "book": book, "purpose": PURPOSE,
                    "chapters": [{"uid": one["artikel"]["uid"], "version": one["fassung"]["uid"], "package": one["paket_manifest_sha256"]} for one in listed],
                    "sources": sorted({source["sha256"] for package in packages for source in package["manifest"]["sources"]}),
                    "files": [{"path": str(path.relative_to(stage.path)), "sha256": digest(path.read_bytes()), "bytes": path.stat().st_size} for path in files],
                    "exported_at": _now(), "software": texts.software_version(),
                    "limits": "A source reporting something is not proof that it is true. Places named by the program were checked by nobody."}
        text = json.dumps(manifest, indent=1, ensure_ascii=False, sort_keys=True) + "\n"
        (stage.path / "manifest.json").write_text(text, encoding="utf-8")
        fields = {"the title of the book": there["titel"], "the subtitle of the book": there["untertitel"]}
        for at, one in enumerate(listed, 1):
            fields[f"the heading of chapter {at} of the book"] = one["titel"]
            fields |= {f"a note of chapter {at} of the book ({n})": note["text"] for n, note in enumerate(one["fussnoten"], 1)}
        fields |= {f"source {at} of the book": one["eintrag"] for at, one in enumerate(sources, 1)}
        fields |= {f"hint {at} of the book": text for at, text in enumerate(open_, 1)}
        subject = subjects.book_edition(self.articles, book, [(one["slug"], one["fassung"], [s["sha256"] for s in package["manifest"]["sources"]])
                                                              for one, package in zip(chapters, packages, strict=True)],
                                        fields)
        out = root / f"buch-{address_from(there['titel'])[:50].strip('-') or 'ohne-namen'}-{stamp}"
        try:
            # one change of the book at a time, then the locks of the release, then the database: nothing is blocked between the last look and the move
            with self.books._alone():
                if self.books._read(book)["stand"] != stand:
                    raise KnowledgeError(books.CHANGED)
                with stage.locked(out), self.k._transaction():
                    for one, package, entry in zip(chapters, packages, listed, strict=True):
                        affected = package_affected(self.k, package["manifest"])
                        if one["nur_buch"]:             # its package lies in this folder
                            affected += content_affected(self.articles, stage.path / entry["paket"])
                        if affected:
                            raise ExportError([f"{one['titel']}: {problem}" for problem in affected])
                    self._read_again(there, sources)
                    try:
                        stage.release(self.k.authority, subject, protection.Output.THIRD_PARTY, PURPOSE, out)
                    except StoreError as error:
                        if error.code != "protection":
                            raise
                        refusal = ExportError([error.detail or str(error)])
                        refusal.output = getattr(error, "output", None)
                        raise refusal from None
                edition = {"am": _now(), "ordner": str(out), "manifest_sha256": digest(text.encode("utf-8")),
                           "inhalt": self._inhalt({"kapitel": chapters}, there, feet, sources), "kapitel": [one["artikel"]["uid"] for one in listed]}
                self.books._write({**there, "ausgaben": [*there["ausgaben"], edition][-books.MAX_EDITIONS:]}, actor=actor)
        except BaseException as error:
            not_recorded(stage, error)          # what was placed is taken back, or the error says where it lies
            raise
        return {"out_dir": str(out), "offen": open_}

    def _read_again(self, there: dict, sources: list[dict]) -> None:
        if problems := self._aged(there, sources):
            raise ExportError(problems)

    def _aged(self, there: dict, sources: list[dict]) -> list[str]:
        """What stands against the words a person typed for the book and for ``sources``: those from before a deletion can be compared with
        nothing any more, so a person has to read them again. Such a source gets ``alt``."""
        known: dict[str, str] = {}

        def aged(since: str, of: str) -> str:
            if since not in known:
                try:
                    self.books._not_aged(since, of)
                    known[since] = ""
                except KnowledgeError as error:
                    known[since] = str(error)
            return known[since]
        problems = [aged(there["seit"], "zum Buch")]
        for one in sources:
            typed = there["quellen"].get(one["key"])
            one["alt"] = bool(typed and (typed["kurz"] or typed["voll"] or typed["stellen"]) and aged(typed["seit"], "zu den Quellen"))
        if old := sum(one["alt"] for one in sources):
            problems.append(f"{old} {'Quellenangabe wurde' if old == 1 else 'Quellenangaben wurden'} vor einer endgültigen Löschung geschrieben, oder ein "
                            "Fall lässt sich gerade nicht lesen. Lies sie im Quellenverzeichnis noch einmal und speichere sie")
        return [one for one in problems if one]

    @staticmethod
    def _copy(package: dict, target: Path) -> None:
        """The files of a package as its manifest names them, each compared again with its sum."""
        for path, sha in [*((one["path"], one["sha256"]) for one in package["manifest"]["files"]), ("manifest.json", package["sha256"])]:
            data = (package["ordner"] / path).read_bytes()
            if digest(data) != sha:
                raise ExportError([f"die Datei {path} eines Pakets wurde geändert"])
            (target / path).parent.mkdir(parents=True, exist_ok=True)
            (target / path).write_bytes(data)


def _too_long(length: dict) -> list[str]:
    if length["gewuenscht"] is None or length["heute"] <= length["gewuenscht"]:
        return []
    return [f"Das Buch hat geschätzt {length['heute']} Seiten, gewünscht sind höchstens {length['gewuenscht']}"]


def places_of(notes: list[dict], feet: list[dict]) -> str:
    """Where notes of a text stand in the book: „Fußnote 3, 5“."""
    marks = {note.get("nummer") or note["zitat"] for note in notes}
    found = [one["nummer"] for one in feet if marks & set(one["ersetzt"])]
    numbers = [str(number) for number in found if number]
    return " und ".join([*([f"Fußnote {', '.join(numbers)}"] if numbers else []), *(["Quelle unter einer Tabelle"] if None in found else [])])


def _open(notes: dict[str, list[dict]], feet: dict[str, list[dict]], sources: list[dict], chapters: list[dict]) -> list[str]:
    """What a person should look at before the book is printed; no obstacle."""
    out = []
    for one in chapters:
        if not feet.get(one["id"]):         # nothing is cited, or its footnotes cannot be made: that is said as an obstacle
            continue
        name, mine, mine_feet = f"„{books.without_prefix(one.get('text') or one['titel'])}“", notes.get(one["id"], ()), feet.get(one["id"], ())
        for said, which in (("ohne Paragraf", lambda note: note["offen"]), ("Paragraf vom Programm ermittelt, von niemandem geprüft", lambda note: note["ermittelt"]),
                            ("gedruckte Seitenzahl nicht erkannt, es steht die Seite der PDF-Datei", lambda note: "PDF-S. " in note["stelle"])):
            if found := [note for note in mine if which(note)]:
                out.append(f"{name}, {places_of(found, mine_feet)}: {said}")
        out += [f"{name}, {places_of([note], mine_feet)}: gedruckt wird {note['stelle']}, das Zitat dahinter steht in {note['anders']}" for note in mine if note["anders"]]
        out += [f"{name}, {places_of([note], mine_feet)}: In der Datei stehen mehrere Quellen; zu welcher das Zitat {note['zitat']} gehört, ist nicht klar"
                for note in mine if note["unklar"]]
    out += [f"„{one['kurz']}“ hat im Buch verschiedene Namen: {'; '.join(one['namen'])}. Gedruckt wird überall ein Name; prüfe, ob es dieselbe Quelle ist"
            for one in sources if len(one["namen"]) > 1]
    out += [f"„{one['kurz']}“: Abrufdatum nicht bekannt" for one in sources if one["ohne_tag"]]
    # how many, never the words: they can be older than a deletion, and this goes out with the book
    out += [f"„{one['kurz']}“: {one['lose']} von dir eingetragene {'Angabe passt' if one['lose'] == 1 else 'Angaben passen'} zu keiner Fußnote mehr, weil "
            "sich der Text geändert hat. Sieh die Quelle durch und speichere sie einmal" for one in sources if one["lose"]]
    out += [f"{one['eintrag']} Diese Quelle hat keinen Namen; trage ihn ein" for one in sources if one["voll"] == NO_NAME]
    short: dict[str, int] = {}
    for one in sources:
        short[one["kurz"]] = short.get(one["kurz"], 0) + 1
    out += [f"Die Kurzform „{kurz}“ steht für {number} verschiedene Quellen" for kurz, number in short.items() if number > 1]
    return out
