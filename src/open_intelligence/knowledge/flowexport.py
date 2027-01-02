"""The released package of a flowing text for the public site (ADR-082, addendum of 29.12.2026; ADR-068).

A folder with ``paket.json`` (the text in parts, its locked quotes, its sources with their proof, its fields for search
engines, its release), ``bilder/`` and ``manifest.json``. It holds content, no page: the public site makes the pages,
the numbered edition and the design from it. Nothing here uploads, and a package is no publication.

It is made by ``Exporter`` with its checks, its staging, its decision and its record; what is added:

- **the notes.** A numbered note leads to a line of the list of sources, of the same number and address. Each source is
  given with the document of a case it comes from, and with the quotes that a research order rested the sentence on
  (``lesung_ablage``) or that hang on its line (``flownotes``), read again in the stored original. A source without such a
  quote is said to have none; it is no proof that somebody compared the sentence with it;
- **what is blocked** also counts for these: nothing goes out while a document stored under the address of a note is
  blocked, in a case or in none, or a quote behind a sentence is hidden, though no claim of the text names it;
- **the licence** a person chose for the article, as it was when the text was released (``LICENCE_IN_PACKAGE``);
- **the series and the topic** a person chose, as they are when the package is made; no release binds them
  (``FILING_IN_PACKAGE``), and the dossier the article is a part of (``DOSSIER_IN_PACKAGE``);
- **the pictures**: read from the folder of the workspace, only as they were when the text was released (the approval
  binds their SHA-256), an SVG only if nothing in it can run or load anything, and
  its words are examined like a field of the text.

``notices`` say what is no obstacle and what a person should know before publishing. They go into ``paket.json`` as
notes for the operator (``hinweise``), never onto a page."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import sqlite3

from lxml import etree

from open_intelligence.cases.store import CaseError, CaseStore
from open_intelligence.data import addresses as web, output
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.xml_safe import _safe_parser
from open_intelligence.core.foundation import digest
from open_intelligence.knowledge import flowblocks, flownotes, flowown, flowtext, lesung_ablage, marks as marks_module
from open_intelligence.knowledge.articles import claim_mark, field_obstacles
from open_intelligence.knowledge.export import ExportError, Exporter
from open_intelligence.knowledge.filing import SERIES, Filing, dossier_fields
from open_intelligence.knowledge.lesung import LABEL_COVERED, QUOTED, Dated, ReadingError, _hidden
from open_intelligence.knowledge.lesung_ansicht import View
from open_intelligence.knowledge.lesung_bericht import LINK
from open_intelligence.knowledge.store import TEXT_CHECK, KnowledgeError
from open_intelligence.documents import source_text

FORMAT = "open-intelligence/denkgut-paket/v1"
# Whether ``paket.json`` names the licence (``lizenz``). On since denkgut.eu reads the field (31.12.2026): a reader that
# does not know it would publish the text under another licence. Off, a hint names it instead. Changed only when the owner says so.
LICENCE_IN_PACKAGE = True
# Whether it names the series and the topic a person chose (``reihe``, ``thema``; ``knowledge.filing``). In the same way.
FILING_IN_PACKAGE = True
# Whether it names the dossier an article is a part of (``dossier``). In the same way.
DOSSIER_IN_PACKAGE = True
PICTURES = "bilder"         # the folder beside the store with the pictures of the texts, one folder in it per workspace
PICTURE_TYPES = {"svg": "image/svg+xml", "png": "image/png", "jpg": "image/jpeg", "webp": "image/webp"}
MAX_PICTURE = 8 * 1024 * 1024
_CLAIM = re.compile(r"\[\[A(\d{1,12})\]\]")
_PAGE = re.compile(r"Seite\s(\d+(?:\s?[–-]\s?\d+)?)")
_PDF_PAGE = re.compile(r"PDF-Seite\s(\d+(?:\s?[–-]\s?\d+)?)")
_OTHERS = -1                    # stands for the addresses of the text that are on no line of a source
_ADDED = re.compile(r", PDF-Seite \d+(?:\s?[–-]\s?\d+)?$")
_LEFT = re.compile(r"\[\[|\]\]|\{\{|\}\}")
_ENTRY = re.compile(r"\(Nr\. \d+(?:, \d+)*\)")
_DRAWN = frozenset("svg g title desc rect text tspan line circle ellipse path polyline polygon defs linearGradient "
                   "radialGradient stop clipPath marker symbol use".split())
_CALLS = frozenset("url rgb rgba hsl hsla translate rotate scale matrix".split())     # what a style may call
_LOADING = re.compile("fill|stroke|filter|mask|clip-path|cursor|color|marker(?:-start|-mid|-end)?|(?:stop|flood|lighting)-color")
_SIGNS = {"png": (b"\x89PNG\r\n\x1a\n",), "jpg": (b"\xff\xd8\xff",), "webp": (b"RIFF",)}


# -- pictures ------------------------------------------------------------------------------------------------

def picture_folder(beside: Path, ctx) -> Path:
    return Path(beside) / PICTURES / ctx.directory.name


def read_picture(folder: Path, name: str, *, limit: int = MAX_PICTURE) -> bytes:
    """The picture ``name`` of ``folder``; ValueError if there is none, it is linked or too large."""
    if not flowown.PICTURE.fullmatch(f"![](bild:{name})") or folder.is_symlink() or folder.parent.is_symlink():
        raise ValueError("dieses Bild gibt es nicht")
    try:
        fd = os.open(folder / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as handle:
            data = handle.read(limit + 1)
    except OSError:
        raise ValueError("dieses Bild gibt es nicht") from None
    if len(data) > limit:
        raise ValueError("dieses Bild ist zu groß")
    return data


def picture_sums(body: str, folder: Path) -> dict[str, str]:
    """{name: SHA-256} of the pictures ``body`` shows, read now: what a release binds. ValueError names one that is not
    there or could not go out (``picture_words``)."""
    sums = {}
    for name in sorted({block.name for block in flowblocks.blocks(body) if block.kind == "picture"}):
        try:
            data = read_picture(folder, name)
            picture_words(name, data)
            sums[name] = digest(data)
        except ValueError as error:
            raise ValueError(f"Bild {name}: {error}") from None
    return sums


def changed_pictures(now: dict[str, str], binding: dict) -> list[str]:
    """The pictures (``picture_sums``) that are not the ones the approval with this ``binding`` was given for. An
    approval made before pictures were bound names none, so each counts."""
    bound = binding.get("pictures") or {}
    return [name for name, sha in now.items() if bound.get(name) != sha]


def picture_words(name: str, data: bytes) -> str | None:
    """Every word an SVG holds, seen or not (texts, comments, names of its parts), for the comparison with hidden wording;
    None for a picture whose words cannot be read. ValueError for a file that is not what its name says, or an SVG that
    could run or load something on a public page."""
    kind = name.rsplit(".", 1)[1]
    if kind != "svg":
        if not data.startswith(_SIGNS[kind]) or kind == "webp" and data[8:12] != b"WEBP":
            raise ValueError("die Datei ist kein solches Bild")
        return None
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError("die Zeichnung ist nicht als UTF-8 gespeichert") from None
    declared = re.match(r"""<\?xml[^>]*?encoding\s*=\s*["']([^"']*)""", text)
    if "\0" in text or declared and declared[1].casefold() != "utf-8":
        raise ValueError("die Zeichnung ist nicht als UTF-8 gespeichert")
    if "<!" in re.sub(r"<!--.*?-->", "", text, flags=re.S):
        raise ValueError("die Zeichnung enthält eine DOCTYPE-Angabe")
    try:
        root = etree.fromstring(data, _safe_parser())
    except (etree.XMLSyntaxError, ValueError):
        raise ValueError("die Zeichnung ist nicht lesbar") from None
    words = []
    for beside in (*root.itersiblings(preceding=True), *root.itersiblings()):
        if beside.tag is not etree.Comment:
            raise ValueError("die Zeichnung lädt oder startet etwas")
        words.append(beside.text or "")
    for node in root.iter():
        if node.tag is etree.Comment:
            words.append(node.text or "")
            continue
        name_of = etree.QName(node).localname if isinstance(node.tag, str) else ""
        if name_of not in _DRAWN or node is root and name_of != "svg":
            raise ValueError("die Zeichnung enthält etwas, das auf einer öffentlichen Seite nichts zu suchen hat")
        for key, value in node.attrib.items():
            key = etree.QName(key).localname.casefold()
            loads = key in ("href", "src") and not value.startswith("#")
            shown = _LOADING.fullmatch(key)      # an attribute of the drawing that is read like a style
            if key.startswith("on") or loads or re.search(r"(?i)url\((?!\s*['\"]?#)|javascript:|@import|expression\(", value):
                raise ValueError("die Zeichnung lädt oder startet etwas")
            if (key == "style" or shown) and ("\\" in value or not _CALLS.issuperset(re.findall(r"([\w-]*)\(", value.casefold()))):
                raise ValueError("die Zeichnung lädt oder startet etwas")
            words.append(value)
    seen = [part for node in root.iter() if isinstance(node.tag, str) for part in (node.text, *(c.tail for c in node)) if part]
    whole = ["".join(node.itertext(tag="{*}*")) for node in root.iter("{*}text")]      # a word may be cut into pieces
    return " ".join(" ".join([*seen, *whole, *words]).split())


# -- the text in parts -------------------------------------------------------------------------------------------

def _pieces(text: str, wrong: list[str]) -> list[dict]:
    """The words of a line in pieces: ``text`` (with ``fett``, ``kursiv``, ``adresse``), a note (``quelle``: the number of
    the source) or a quote named inside a sentence (``zitat``)."""
    out = []

    def words(piece: str, more: dict) -> None:
        if _LEFT.search(piece):
            wrong.append("im Text steht noch eine Marke des Programms ([[…]] oder {{…}})")
        if piece:
            out.append({"text": piece, **more})
    for piece, address in flowblocks.linked(text):
        if address is not None and piece.isdecimal():
            out.append({"quelle": int(piece), "ziel": address})
            continue
        for run, bold, italic in flowblocks.runs(piece):
            more, at = {**({"fett": True} if bold else {}), **({"kursiv": True} if italic else {}),
                        **({"adresse": address} if address else {})}, 0
            for mark in _CLAIM.finditer(run) if address is None else ():
                words(run[at:mark.start()], more)
                out.append({"zitat": f"A{mark[1]}"})
                at = mark.end()
            words(run[at:], more)
    return out


def parts(body: str) -> tuple[list[dict], list[str]]:
    """(``body`` in parts as the package names them, what cannot go out)."""
    out, wrong = [], []

    def pieces(line: str) -> list[dict]:
        return _pieces(line, wrong)
    for block in flowblocks.blocks(body):
        if block.kind == "heading":
            out.append({"art": "ueberschrift", "ebene": block.level, "inhalt": pieces(block.lines[0])})
        elif block.kind == "picture":
            out.append({"art": "bild", "datei": f"{PICTURES}/{block.name}", "beschreibung": block.lines[0]})
        elif block.kind == "table":
            out.append({"art": "tabelle", "kopf": block.head,
                        "zeilen": [[pieces(cell) for cell in row] for row in block.rows]})
        elif block.kind in ("list", "numbers"):
            out.append({"art": "liste", "punkte": [pieces(line) for line in block.lines],
                        **({"nummern": list(block.values)} if block.values else {})})
        elif block.kind == "quote" and len(block.lines) == 1 and claim_mark(block.lines[0]) is not None:
            out.append({"art": "zitat", "zitat": f"A{claim_mark(block.lines[0])}"})
        elif block.kind == "quote" and flowtext.interview_line(block.lines[-1]):
            name, _, day = block.lines[-1].strip().removeprefix("—").strip().rpartition(", ")
            out.append({"art": "gespraech", "zeilen": [pieces(line) for line in block.lines[:-1]], "name": name,
                        "datum": day})
        elif block.kind == "quote":
            wrong.append("im Text steht ein Zitat ohne Beleg")
        else:
            out.append({"art": "absatz", "inhalt": pieces(" ".join(block.lines))})
    return out, wrong


def _all(value, key: str):
    """Every part or piece of ``value`` (``parts``) that has ``key``."""
    if isinstance(value, dict):
        if key in value:
            yield value
        for one in value.values():
            yield from _all(one, key)
    elif isinstance(value, list):
        for one in value:
            yield from _all(one, key)


def _notes(value):
    return _all(value, "quelle")


def _plain(words: str) -> str:
    """A title without the signs for bold and italics."""
    return "".join(run for run, _, _ in flowblocks.runs(words))


def _base(address: str) -> str:
    return address.partition("#")[0]


# -- the package --------------------------------------------------------------------------------------------------

class Packages(Exporter):
    """The released packages of the flowing texts of a workspace. ``beside``: the folder with the trays of the orders and
    the pictures (the folder of the store if not given). ``licence``: the one a person sees chosen when they ask for the
    package, else the one chosen last; it must be the one of the release."""

    flowing = True

    def __init__(self, articles, beside: Path | None = None, *, licence: str | None = None):
        super().__init__(articles)
        self.beside = Path(beside) if beside else lesung_ablage.beside(self.k.ctx.root).parent
        self.licence = licence

    def _subject(self, slug: str, number: int, purpose: str, check: dict):
        return self.articles.package_subject(slug, number, purpose=purpose,
                                             originals=[source["sha256"] for source in check["sources"]])

    def preflight(self, slug: str, *, purpose: str, number: int | None = None, case: str | None = None,
                  progress=None) -> dict:
        raw = self.articles._raw_version(slug, number)
        if raw is None or not flowtext.form_of(raw["parser"]):
            raise KnowledgeError("nur ein Fließtext wird als Paket für denkgut.eu ausgegeben")
        check = super().preflight(slug, purpose=purpose, number=number, case=case, progress=progress)
        if not check.get("fields"):     # refused before anything was read (the protection level)
            return check
        if progress:
            progress("Fußnoten, Quellen und Bilder prüfen", 1, 1)
        obstacles, hints = [], []
        package = self._package(slug, raw, check, obstacles, hints)
        known = {source["sha256"]: source for source in check["sources"]}
        for source in check["package"]["originals"]:
            if source in known:         # also behind a locked quote
                known[source]["used_by"] = [*known[source]["used_by"], *package["used"][source]]
            else:
                obstacle, described = self._passable(source)
                if obstacle:
                    obstacles.append(obstacle)
                else:
                    label = package["labels"].get(source, "")
                    if label:
                        package["fields"][f"the label of case document {source[:12]}"] = label
                    check["sources"].append({**described, "label": label, "used_by": package["used"].get(source, [])})
        for source in sorted(self.k.ctx.blocked_among(check["package"]["originals"])):
            obstacles.append(f"eine Quelle ist gesperrt: {', '.join(package['used'][source])}")
        obstacles += self._field_problems(package["fields"], check)
        check["fields"] = {**check["fields"], **package["fields"]}
        check["hints"] = list(dict.fromkeys(hints))
        check["obstacles"] = list(dict.fromkeys(check["obstacles"] + obstacles))
        return check

    def _field_problems(self, fields: dict, check: dict) -> list[str]:
        return field_obstacles(fields, self.articles._hidden_texts(record=False),
                               self.articles.share_wordings(check.get("field_shares")), own=False)

    def _package(self, slug: str, raw: dict, check: dict, obstacles: list[str], hints: list[str]) -> dict:
        """What goes into ``paket.json``, as ``check["package"]``; what stands against it is added to ``obstacles``."""
        text, seo = flowtext.split_seo(raw["body"])
        text, limits = flowtext.split_limits(text)
        first, last = flowown.sources(text)
        listed = "\n".join(text[first:last].split("\n")[1:])
        content, wrong = parts(text[:first] + "\n\n" + text[last:])
        obstacles += wrong
        content = [part for at, part in enumerate(content) if not (part["art"] == "ueberschrift" and part["ebene"] == 1)]
        for name, label in flowtext.SEO_FIELDS.items():
            if not seo.get(name):
                obstacles.append(f"bei den Angaben für Suchmaschinen fehlt: {label}")
        if limits:
            hints.append("Der Teil „Was geprüft ist und was nicht“ geht nicht mit hinaus.")
        if _ENTRY.search(text):
            obstacles.append("im Text stehen Verweise auf Einträge eines Rechercheauftrags (Nr. 12); ein Leser kann damit "
                             "nichts anfangen")
        rows, more = self._listed(listed, obstacles)
        for note in _notes(content):
            row = rows.get(note["quelle"])
            if row is None or row["adresse"] != note["ziel"]:
                obstacles.append(f"die Fußnote {note['quelle']} steht so nicht im Quellenverzeichnis")
        noted = {note["quelle"] for note in _notes(content)}
        for note in _notes(content):
            del note["ziel"]
        others = [address for _, address in flowown.other_addresses(text)]
        research = self._research(slug, raw["number"], rows, others)
        obstacles += research["obstacles"]
        hanging = self._hanging(text, check, research["dates"], research["sent"])
        taken_out, unseen = self._taken_out(slug, raw["number"], text), []
        for number, row in rows.items():
            by_place = {}
            for place, quote in hanging.get(number, ()):
                by_place.setdefault(place, quote)
            seen = len(by_place)
            for place, quote in research["quotes"].get(number, ()):
                if research["accepted"].get((number, place), 0) >= taken_out.get((row["adresse"], place), 0):
                    by_place.setdefault(place, quote)       # one quote from a mark and from research is one
            if number in noted and len(by_place) > seen:
                unseen.append(number)
            row["belege"] = []
            for quote in by_place.values():
                if quote not in row["belege"]:          # the same words twice on one page
                    row["belege"].append(quote)
            proven = {quote["original_sha256"] for quote in row["belege"]}
            row["original_sha256"] = next(iter(proven)) if len(proven) == 1 else research["documents"].get(number)
        used: dict[str, list[str]] = {}
        for number, shas in research["rests"].items():
            for sha in shas:
                used.setdefault(sha, []).append("Internetadresse im Text" if number == _OTHERS
                                                else f"Fußnote {number}" if number else "Quelle ohne Webadresse")
        without_page = [n for n in sorted(noted & set(rows)) if rows[n]["seite"] is None and ".pdf" in rows[n]["adresse"]]
        without_quote = [n for n in sorted(noted & set(rows)) if not rows[n]["belege"]]
        if without_page:
            hints.append(f"Ohne Seitenzahl: Fußnote {_some(without_page)}.")
        if without_quote:
            hints.append(f"Ohne gespeichertes Zitat, nur mit Verweis auf die Quelle: Fußnote {_some(without_quote)}.")
        if unseen:
            hints.append(f"Mit Zitaten aus einem Rechercheergebnis, die das Fenster der Fußnote nicht zeigt: Fußnote {_some(sorted(unseen))}.")
        shown = [part for part in (*content, *more) if part["art"] == "bild"]
        pictures, fields = self._pictures(shown, obstacles, hints)
        sums = {name: digest(data) for name, data in pictures.items()}
        if check["approval"]:       # without one the package is refused already
            obstacles += [f"Bild {name} wurde nach der Freigabe geändert oder gehört noch nicht zu ihr; gib den Artikel neu frei"
                          for name in changed_pictures(sums, check["approval"].get("binding") or {})]
            bound = (check["approval"].get("binding") or {}).get("licence")
            if bound not in flowtext.LICENCES:
                obstacles.append("der Artikel ist ohne Lizenz freigegeben; wähle eine Lizenz und gib ihn neu frei")
            elif bound != (self.articles.licence(slug) if self.licence is None else self.licence):
                obstacles.append("die Lizenz wurde nach der Freigabe geändert; gib den Artikel mit der neuen Lizenz neu frei")
            elif not LICENCE_IN_PACKAGE:
                hints.append(f"Lizenz dieses Artikels: {flowtext.LICENCES[bound]} Sie steht noch nicht im Paket. Prüfe vor dem "
                             "Veröffentlichen, dass Denkgut dieselbe verwendet.")
        filing = Filing(self.articles, self.beside)
        filed, part = filing.of(slug), filing.part(slug)
        if missing := [label for name, label in (("reihe", "Format"), ("thema", "Thema")) if name not in filed]:
            hints.append(f"Noch nicht gewählt: {' und '.join(missing)}. Das geht auf der Seite des Artikels unter „Format und Thema“.")
        if filed and not FILING_IN_PACKAGE:
            words = [f"Format {SERIES[filed['reihe']]}"] if "reihe" in filed else []
            words += [f"Thema {filed['thema']}"] if "thema" in filed else []
            hints.append(f"Gewählt: {', '.join(words)}. Das steht noch nicht im Paket. Trage es vor dem Veröffentlichen in Denkgut ein.")
        if "thema" in filed:
            fields["the topic"] = filed["thema"]
        if filed.get("reihe") == "dossier" and part is None:
            hints.append("Noch nicht gewählt: zu welchem Dossier der Artikel gehört. Das geht auf der Seite des Artikels unter „Dossier“.")
        if part:
            fields |= dossier_fields(part)
            if part["teil"] in filing.taken(but=slug).get(part["adresse"], ()):
                hints.append(f"Teil {part['teil']} ist in diesem Dossier zweimal vergeben.")
            if not DOSSIER_IN_PACKAGE:
                hints.append(f"Gewählt: Dossier „{part['titel']}“, Teil {part['teil']}. Das steht noch nicht im Paket. Trage es vor dem "
                             "Veröffentlichen in Denkgut ein.")
        # these go out as they are typed: a mark of the program or of a note would stand on the page
        for what, words in (("im Titel", raw["title"] or ""), *((f"in den Angaben für Suchmaschinen ({label})", seo.get(name) or "")
                                                               for name, label in flowtext.SEO_FIELDS.items()),
                            *(("in einer Bildbeschreibung", part["beschreibung"]) for part in shown)):
            if _LEFT.search(words):
                obstacles.append(f"{what} steht noch eine Marke des Programms ([[…]] oder {{{{…}}}})")
            elif any(address is not None for _, address in flowblocks.linked(words)):
                obstacles.append(f"{what} steht ein Link oder eine Fußnote; dort geht nur einfacher Text")
        cited = {found["zitat"] for found in _all([content, more], "zitat")}
        check["package"] = {"content": content, "seo": seo, "filed": filed, "part": part, "rows": rows, "more": more, "quotes": {mark: quote for mark, quote in self._quotes(check).items() if mark in cited},
                            "pictures": pictures, "research": research, "originals": sorted(used), "others": others}
        return {"fields": fields, "used": used, "labels": research["labels"]}

    def _hanging(self, text: str, check: dict, dates: dict[tuple[str, str], str | None], sent: frozenset[str]) -> dict[int, list[tuple]]:
        """Per number of a source the quotes that hang on its line, each with its place in its original."""
        evidence, found = {claim["id"]: claim["evidence"] for claim in check["claims"]}, {}
        for line in flowown.source_lines(text):
            for claim in line.claims:
                row = self.articles._quote_evidence(claim) if claim in evidence else None
                pointer = self.k.text_version(row["text_version"])["pointer"] if row else ""
                for item in evidence.get(claim, ()):
                    if item["kind"] == "quote":
                        sha = item["original_sha256"]
                        place = f"{sha[:12]}-{item['text_sha256'][:12]}", *item["chars"]
                        found.setdefault(line.number, []).append((place, {
                            "wortlaut": " ".join(item["quote"].split()), "seite": item["page"],
                            "datum": None if sha in sent or _sent(line.address) else dates.get((sha, pointer)), "original_sha256": sha}))
        return found

    def _taken_out(self, slug: str, number: int, text: str) -> dict[tuple, int]:
        """Per (address of a source, place of a quote) the version in which the quote was taken off the line while the line stayed: it
        does not come back from research accepted before. A quote that went with its sentence and its source was not judged."""
        def hung(body: str) -> dict[str, set[int]]:
            out: dict[str, set[int]] = {}
            for line in flowown.source_lines(flowtext.split_seo(body)[0]):
                out.setdefault(line.address, set()).update(line.claims)
            return out
        bodies = [hung(body) for body, _ in self.articles.written(slug, number)]
        gone: dict[tuple[str, int], int] = {}
        for at, (before, after) in enumerate(zip(bodies, bodies[1:]), number - len(bodies) + 2):
            gone |= {(address, claim): at for address in before.keys() & after.keys() for claim in before[address] - after[address]}
        out: dict[tuple, int] = {}
        for (address, claim), at in gone.items():
            if row := self.articles._quote_evidence(claim):
                version = self.k.text_version(row["text_version"])
                place = f"{version['original_sha256'][:12]}-{version['sha256'][:12]}", row["char_start"], row["char_end"]
                out[address, place] = max(at, out.get((address, place), 0))
        return out

    @staticmethod
    def _listed(text: str, obstacles: list[str]) -> tuple[dict[int, dict], list[dict]]:
        """(the numbered sources of the list by number, what else stands there in parts)."""
        rows, rest = {}, []
        for line in text.split("\n"):
            found = flowown.source_line(line)
            if not found:
                rest.append(line)
                continue
            number, label, address = found.number, found.label, found.address
            if number in rows:
                obstacles.append(f"die Nummer {number} steht zweimal im Quellenverzeichnis")
            page = _PDF_PAGE.search(label) or _PAGE.search(label)
            at = re.search(r"#page=(\d+)$", address)
            rows[number] = {"nummer": number, "bezeichnung": " ".join(label.split()), "adresse": address,
                            "seite": page[1] if page else at[1] if at else None, "original_sha256": None}
        more, wrong = parts("\n".join(rest))
        obstacles += wrong
        if any(True for _ in _notes(more)):
            obstacles.append("im Quellenverzeichnis steht eine Fußnote")
        return rows, more

    # -- the sources and what research found there ------------------------------------------------------------------

    def _research(self, slug: str, number: int, rows: dict[int, dict], others: list[str]) -> dict:
        """What the numbered sources rest on, read now: ``quotes`` and ``places`` per number, ``documents`` (the original of
        a case with this address, else the only one stored under it), ``rests`` (every original behind a number, in a
        case or in none; ``_OTHERS``: behind ``others``, the addresses on no line of a source), ``dates`` (of the documents of
        the cases, by SHA-256 and field), ``sent`` (papers of the register of lobbyists: their day is the one they were sent, so none is
        given), ``labels`` and ``obstacles``."""
        obstacles, quotes, places, documents, rests, labels, dates, sent = [], {}, [], {}, {}, {}, {}, set()
        by_link: dict[str, set[str]] = {}
        by_sha: dict[str, str] = {}
        cases = CaseStore(self.k.ctx)
        try:
            for case in cases.list():
                for member in marks_module.documents(self.k.ctx, case["name"]).values():
                    if _sent(member.get("link")):
                        sent.add(member["sha256"])
                    if member.get("date"):          # cases that disagree about the day name none
                        document = member["sha256"], member.get("json_pointer") or ""
                        dates[document] = member["date"] if dates.get(document, member["date"]) == member["date"] else None
                    link = _base(str(member.get("link") or ""))
                    if link:
                        by_link.setdefault(link, set()).add(member["sha256"])
                        by_sha[member["sha256"][:12]] = link
                        labels.setdefault(member["sha256"], member["label"])
        except (CaseError, StoreError) as error:
            obstacles.append(f"die Dokumente der Fälle sind gerade nicht lesbar: {error}")
        try:
            stored = flownotes.held(self.k, [*(row["adresse"] for row in rows.values()), *others])
        except (CaseError, StoreError, OSError, sqlite3.Error) as error:
            stored = {}
            obstacles.append(f"die Dokumente hinter den Fußnoten sind gerade nicht lesbar: {error}")
        for at, row in rows.items():
            shas = by_link.get(_base(row["adresse"]), set())
            under = {d.sha256 for d in stored.get(row["adresse"], ())}
            rests[at] = shas | under
            if len(shas or under) == 1:
                documents[at] = next(iter(shas or under))
        rests[_OTHERS] = {d.sha256 for address in others for d in stored.get(address, ())}
        orders, accepted = lesung_ablage.Orders(self.k, self.beside / lesung_ablage.FOLDER), {}
        taken, lost = orders.taken(slug, number)
        if lost:
            obstacles.append("ein Rechercheauftrag ist nicht lesbar; ob seine Quellen noch verwendet werden dürfen, lässt "
                             "sich nicht sagen")
        with self.k._db() as db:        # what the versions say of themselves, should the tray have been left behind
            said = {name for (name,) in db.execute(
                "SELECT v.source_name FROM article_versions v JOIN articles a ON a.id = v.article WHERE a.slug = ? AND "
                "v.number <= ? AND v.origin = 'imported' AND v.source_name LIKE 'Rechercheauftrag %'", (slug, number))}
        if said - {f"Rechercheauftrag {order[:8]}" for order, _ in taken}:
            obstacles.append("ein Rechercheauftrag, aus dem der Text ergänzt wurde, fehlt im Ordner der Aufträge; ob seine "
                             "Quellen noch verwendet werden dürfen, lässt sich nicht sagen")
        addresses = {row["adresse"] for row in rows.values()}
        for order, result in taken:
            try:
                view = View(self.k, orders.result(order, result))
            except (ReadingError, KnowledgeError, StoreError) as error:
                obstacles.append(f"ein übernommenes Rechercheergebnis ist gerade nicht prüfbar: {error}")
                continue
            for nr in dict.fromkeys(int(n) for n in LINK.findall(view.result["text"])):
                entry = view.all.get(nr)
                if entry is None or entry["typ"] not in QUOTED:
                    continue
                read = entry["kennung"] in view.documents
                address, label = view._address(entry) if read else (by_sha.get(entry["kennung"][:12]), "")
                if nr not in view.by:
                    # not shown any more: nothing goes out while a note may still lead there
                    if address is None or any(_base(address) == _base(a) for a in addresses):
                        obstacles.append("ein übernommenes Rechercheergebnis ist älter als eine Löschung und lässt sich nicht mehr "
                                         "prüfen; nimm die Sätze heraus, die sich darauf stützen, oder lass sie neu "
                                         "recherchieren" if view._repeats.too_old() else
                                         "eine Stelle, auf die sich der Text stützt, ist inzwischen gesperrt oder gerade "
                                         "nicht prüfbar; nimm den Satz heraus oder hebe die Sperre auf")
                    continue
                at, d = _number_of(rows, address, label), view.document(entry["kennung"])
                if at is None:
                    same = [n for n, row in rows.items() if row["adresse"] == address] if address else [0]
                    if not same:
                        continue        # no line leads there any more: the sentence is gone
                    # its name stands in the text without a note, or no line can be told from another: checked as every
                    # source is, now and later, though no line can show its quote
                    for n in same:
                        rests.setdefault(n, set()).add(d.sha256)
                    places.append(self._place(view, entry, d))
                    labels.setdefault(d.sha256, d.label)
                    continue
                if view.label(d.kennung) == LABEL_COVERED:
                    obstacles.append(f"die Bezeichnung der Quelle {at} enthält gesperrten Wortlaut")
                    continue
                quote = {"wortlaut": view.quote(entry), "seite": d.page(entry["start"]),
                         "datum": None if _sent(address) else d.date or None, "original_sha256": d.sha256}
                found = ((d.kennung, entry["start"], entry["ende"]), quote)
                accepted[at, found[0]] = max(orders.accepted_as(order, result), accepted.get((at, found[0]), 0))
                if found not in quotes.setdefault(at, []):
                    quotes[at].append(found)
                    places.append(self._place(view, entry, d))
                rests.setdefault(at, set()).add(d.sha256)
                labels.setdefault(d.sha256, d.label)
        try:
            sent |= flownotes.from_register(self.k, {sha for shas in rests.values() for sha in shas})
        except (StoreError, OSError, sqlite3.Error) as error:
            obstacles.append(f"die Herkunft der Dokumente ist gerade nicht lesbar: {error}")
        for _, quote in (one for found in quotes.values() for one in found):
            if quote["original_sha256"] in sent:
                quote["datum"] = None
        return {"quotes": quotes, "accepted": accepted, "places": places, "sent": sent, "documents": documents,
                "rests": {at: sorted(shas) for at, shas in rests.items() if shas}, "labels": labels,
                "dates": dates, "obstacles": list(dict.fromkeys(obstacles))}

    @staticmethod
    def _place(view: View, entry: dict, d) -> dict:
        return {"original_sha256": d.sha256, "text": entry["kennung"][13:], "start": entry["start"], "end": entry["ende"],
                "json_pointer": view.members[d.kennung].get("json_pointer") or ""}

    @staticmethod
    def _quotes(check: dict) -> dict[str, dict]:
        """The locked quotes of the text by their mark."""
        sources, found = {source["sha256"]: source for source in check["sources"]}, {}
        for claim in check["claims"]:
            for item in claim["evidence"]:
                if item["kind"] == "quote":
                    source = sources.get(item["original_sha256"], {})
                    address = source.get("source_url") or None
                    if address and item["page"] and ".pdf" in address and "#" not in address:
                        address += f"#page={item['page']}"
                    found[f"A{claim['id']}"] = {
                        "wortlaut": " ".join(item["quote"].split()), "seite": item["page"],
                        "bezeichnung": source.get("label") or source.get("record_kind") or "", "adresse": address,
                        "original_sha256": item["original_sha256"]}
        return found

    def _pictures(self, wanted: list[dict], obstacles: list[str], hints: list[str]) -> tuple[dict[str, bytes], dict]:
        found, fields = {}, {}
        folder = picture_folder(self.beside, self.k.ctx)
        for part in wanted:
            name = part["datei"].rpartition("/")[2]
            if name in found:
                continue
            try:
                data = read_picture(folder, name)
                words = picture_words(name, data)
            except ValueError as error:
                obstacles.append(f"Bild {name}: {error}")
                continue
            found[name] = data
            if words is None:
                hints.append(f"Bild {name}: Was darauf geschrieben steht, kann das Programm nicht lesen. Sieh es dir an.")
            else:
                fields[f"the text of picture {name}"] = words
            if not part["beschreibung"].strip():
                hints.append(f"Bild {name} hat keine Beschreibung für Menschen, die es nicht sehen.")
        return found, fields

    # -- writing ----------------------------------------------------------------------------------------------------------

    def _contents(self, stage: output.Staging, slug: str, raw: dict, shown: dict, check: dict) -> None:
        package, approval, form = check["package"], check["approval"], flowtext.form_of(raw["parser"])
        pictures = []
        for name, data in package["pictures"].items():
            (stage.path / PICTURES).mkdir(exist_ok=True)
            (stage.path / PICTURES / name).write_bytes(data)
            pictures.append({"datei": f"{PICTURES}/{name}", "typ": PICTURE_TYPES[name.rsplit(".", 1)[1]],
                             "bytes": len(data), "sha256": digest(data)})
        content = {
            "format": FORMAT, "bedeutung": "Freigegebener Inhalt für eine Veröffentlichung. Selbst noch keine Veröffentlichung.",
            "artikel": {"kennung": slug, "uid": self.articles.article(slug)["uid"]},
            "fassung": {"nummer": raw["number"], "uid": raw["uid"], "sha256": raw["sha256"],
                        "gespeichert_am": raw["created_at"]},
            "freigabe": {"zweck": approval["purpose"], "am": approval["at"], "uid": approval["uid"]},
            **({"lizenz": approval["binding"]["licence"]} if LICENCE_IN_PACKAGE else {}),
            **(package["filed"] if FILING_IN_PACKAGE else {}),
            **({"dossier": package["part"]} if DOSSIER_IN_PACKAGE and package["part"] else {}),
            "titel": _plain(shown["title"]), "form": form, "meinung": flowtext.opinion_line(form), "seo": package["seo"],
            "inhalt": package["content"], "zitate": package["quotes"],
            "quellen": [package["rows"][number] for number in sorted(package["rows"])], "quellentext": package["more"],
            "bilder": pictures, "hinweise": check["hints"]}
        (stage.path / "paket.json").write_text(json.dumps(content, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    def export(self, slug: str, out_dir: Path, **given) -> dict:
        """``Exporter.export``, and the ``hints`` of the package."""
        out = super().export(slug, out_dir, **given)
        written = json.loads((Path(out["out_dir"]) / "paket.json").read_text(encoding="utf-8"))
        return {**out, "hints": written["hinweise"]}

    def _described(self, slug: str, raw: dict, check: dict, purpose: str) -> dict:
        found = super()._described(slug, raw, check, purpose)
        found["format"], found["kind"] = FORMAT, "released package for the public site (not a publication)"
        found["preflight"]["checks"] = [
            "approval for this version and purpose holds: one decision of a person for the whole text, no review of single "
            "sentences", "nothing hidden in the text, its fields or the words of its drawings",
            "every locked quote verified again in its stored text",
            "every numbered note leads to its line in the list of sources",
            "every quote kept from research read again in the stored original, nothing of it hidden",
            "every document stored under the address of a note, and every document of a case behind one, permitted to be read and referenced now, no internal upload"]
        found["places"], found["hints"] = check["package"]["research"]["places"], check["hints"]
        return found

    def _final_check(self, check: dict, slug: str, recorded: str | None) -> None:
        """Also the sources, read once more: a block set while the package was made stops it."""
        super()._final_check(check, slug, recorded)
        # released again since the check began: its pictures and its licence may be others now
        approvals = self.articles._raw_version(slug, check["version"]["number"])["approvals"]
        if check["approval"]["uid"] not in {approval["uid"] for approval in approvals}:
            raise ExportError(["der Artikel wurde neu freigegeben, während das Paket entstand; gib es noch einmal aus"])
        now = self._research(slug, check["version"]["number"], check["package"]["rows"],
                             check["package"]["others"])
        if now["obstacles"] or now != check["package"]["research"]:
            raise ExportError(now["obstacles"] or ["die Quellen haben sich geändert, während das Paket entstand; gib es "
                                                   "noch einmal aus"])


def _sent(address) -> bool:
    """Whether a document comes from the register of lobbyists: the day given there is the one it was sent."""
    return (web.address_key(address) or "").startswith(flownotes.REGISTER)


def _some(numbers: list[int]) -> str:
    """1, 3 bis 5, 9"""
    ranges: list[list[int]] = []
    for number in numbers:
        if ranges and number == ranges[-1][1] + 1:
            ranges[-1][1] = number
        else:
            ranges.append([number, number])
    return ", ".join(str(a) if a == b else f"{a}, {b}" if b == a + 1 else f"{a} bis {b}" for a, b in ranges)


def _number_of(rows: dict[int, dict], address: str | None, label: str) -> int | None:
    """The number of the source with this address: the line that also has this name, or this name and a page added by
    hand (``_ADDED``), else the only one."""
    same, name = [at for at, row in rows.items() if row["adresse"] == address], " ".join(label.split())
    named = [at for at in same if rows[at]["bezeichnung"] == name] or \
            [at for at in same if _ADDED.sub("", rows[at]["bezeichnung"]) == name]
    return named[0] if len(named) == 1 else same[0] if len(same) == 1 else None


class _Places(Dated):
    documents: dict = {}

    def __init__(self, knowledge):
        self.k = knowledge


def package_affected(knowledge, manifest: dict) -> list[str]:
    """What stands against a package handed out before, beside what counts for every export: one of its sources is
    blocked now, or a quote it gave for a source (``places``) may no longer be shown. Reads only."""
    affected, read, places = [], {}, manifest["places"]
    try:
        if knowledge.ctx.blocked_among([source["sha256"] for source in manifest["sources"]]):
            affected.append("a source of this package is blocked now")
        with _Places(knowledge)._stores() as stores:
            for place in places:
                key = (place["original_sha256"], place["json_pointer"])
                if key not in read:
                    version, text = knowledge.stored_text(*key, TEXT_CHECK)
                    read[key] = version["sha256"], _hidden(stores, key[0], version["sha256"], text)
                sha256, ranges = read[key]
                if not sha256.startswith(place["text"]) or any(a < place["end"] and place["start"] < b for a, b in ranges):
                    affected.append("a quote of a source of this package is hidden now or its text changed")
    except (KnowledgeError, StoreError, source_text.OriginalError, OSError, sqlite3.Error):
        affected.append("a quote of a source of this package cannot be checked now")
    return list(dict.fromkeys(affected))


def content_affected(articles, folder: Path) -> list[str]:
    """Whether what a package shows beside the text (names and quotes of its sources, words in its drawings, its
    topic, its dossier and the hints to the person who publishes it) repeats wording hidden since, wherever that was hidden. Reads the folder, whose files were just compared with the manifest."""
    try:
        content = json.loads((folder / "paket.json").read_text(encoding="utf-8"))
        words = [text for row in content["quellen"] for text in (row["bezeichnung"], *(q["wortlaut"] for q in row["belege"]))]
        words += [text for quote in content["zitate"].values() for text in (quote["bezeichnung"], quote["wortlaut"])]
        fields = {f"the text of source {at}": text for at, text in enumerate(words, 1)}
        fields["the topic"] = content.get("thema") or ""
        fields |= dossier_fields(content.get("dossier") or {})
        fields |= {f"hint {at}": text for at, text in enumerate(content["hinweise"], 1)}      # one of them names the topic
        for picture in content["bilder"]:
            name = picture["datei"].rpartition("/")[2]
            fields[f"the text of picture {name}"] = picture_words(name, read_picture(folder / PICTURES, name)) or ""
        found = field_obstacles(fields, articles._hidden_texts(record=False), None, own=False)
    except (KnowledgeError, StoreError, OSError, ValueError, KeyError, TypeError, sqlite3.Error):
        return ["what this package shows beside its text cannot be checked now"]
    return ["what this package shows beside its text repeats hidden wording or cannot be checked now"] if found else []
