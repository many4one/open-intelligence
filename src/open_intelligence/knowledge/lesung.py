"""Reading of a case by a Claude session (ADR-083): what the session is given, and the check of what it returns.

**Handing out.** A session is no endpoint this program sends to; it asks for text and forwards it to its provider.
Every text for it goes through ``Reading.hand_out``: the same decision as a request to an external model
(``protection.decide_model_request``: level, the operator's consent, EXTERNAL_PROCESS of every stored copy, blocks),
for exactly the bytes given, and the proof is recorded **before** they are returned, as of unknown transmission.
What this does not prove: which model received it, and that the session read nothing past this way (ADR-083).

A document that may not go to an external model is left out and counted. The wording of a hidden quote is
covered (same length, so places stay true) before anything is searched, read or checked.

**Checking.** ``problems`` holds the entries of a reading to what can be decided by code: the quote stands in the
document at its place, a speaker said to be named in the text is named there, references hold, the first version of
a rule is shown by a quote of that version. It never says that a quote supports a statement.

This module writes no file, starts no process and opens no connection.
"""

from __future__ import annotations

from contextlib import ExitStack, contextmanager
import copy
from dataclasses import dataclass
from datetime import date, datetime
import hashlib
import json
import re
import uuid

from open_intelligence.cases import prior_law
from open_intelligence.cases.report import QUOTATION_MARKS
from open_intelligence.cases.store import CaseError, CaseStore
from open_intelligence.data import output, protection
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import ScopeContext
from open_intelligence.documents import source_text
from open_intelligence.knowledge import articles, marks
from open_intelligence.knowledge.store import TEXT_CHECK, KnowledgeError, KnowledgeStore

PROVIDER_URL = "https://api.anthropic.com/v1"      # where a Claude session sends what it reads
PURPOSE = "Claude session: text handed out for reading"
MAX_READ_CHARS = 28_000
MAX_WINDOWS = 60
AROUND = 260
COVER = "█"
NEAR = 600          # how far around the named place a quote is looked for
MIN_QUOTE, MAX_QUOTE = 12, 900

KINDS = ("regelung", "position", "gegenposition", "vorgang", "abgleich", "fehlen")
QUOTED = ("regelung", "position", "gegenposition", "vorgang")
POSITIONS = ("position", "gegenposition")
STANCES = ("forderung", "zustimmung", "ablehnung", "pruefbitte", "hinweis")
RESULTS = ("entspricht", "teilweise", "nicht_uebernommen", "gegenlaeufig", "herausgenommen", "nicht_feststellbar")
SPEAKER = ("text", "register", "unklar")
CHECKED = ("offen", "bestaetigt", "berichtigt")
FIELDS = frozenset({"nr", "typ", "thema", "aussage", "kennung", "start", "ende", "zitat", "sprecher",
                    "sprecher_beleg", "art", "anlage", "datum", "vorschrift", "bedeutung", "begruendung_nr",
                    "erstmals", "position_nr", "regelung_nrn", "ergebnis", "gesucht", "pruefung", "bisher", "bisher_fehlt"})
QUOTE_FIELDS = frozenset({"kennung", "start", "ende", "zitat"})
# What the law said before a rule, where no earlier wording stands beside it, and what then shows it: a quote of the
# draft (its text or its reasons), a quote of the earlier law, or what was looked for.
MISSING = {"neu": "version", "kein_gesetz": "version", "woanders": "recht", "nicht_gefunden": None}
_PLACE = re.compile(r"([0-9a-f]{12}-[0-9a-f]{12})(?::(\d+)-(\d+))?")
_NOT_IN_QUOTE = ("[[", "]]", "|", "`", "{{", "}}")
_NOT_IN_TEXT = (*_NOT_IN_QUOTE, "](", "<", "\n", "\r")
# What would look like a quote nobody verified: any quotation mark; ' and ’ except inside a word; a block quote.
QUOTING = re.compile("[" + re.escape("".join(sorted(QUOTATION_MARKS | frozenset("‚‹›‘")))) + "]"
                     r"|(?<!\w)['’]|['’](?!\w)|^[ \t]*>(?!\s*\{\{\d+\}\}\s*$)", re.M)
LABEL_COVERED = "Bezeichnung verdeckt"
ROLES = {"S": "source", "T": "version", "R": "recht"}      # by the letter of a document's key in the case
_NAMES = {"source": "Dokument", "version": "Fassung", "recht": "Bisheriges Recht"}


class ReadingError(ValueError):
    pass


def before(e: dict) -> list[dict]:
    """The places in documents that show what the law said before a rule (``bisher``, ``bisher_fehlt``)."""
    return [e[f] for f in ("bisher", "bisher_fehlt") if isinstance(e.get(f), dict) and "kennung" in e[f]]


@dataclass(frozen=True)
class Document:
    kennung: str            # <first 12 of the original's SHA-256>-<first 12 of its text version's>
    key: str                # its key in the case now (S16, T3, R1); moves when members change
    role: str               # "version" (of the draft), "source", or "recht" (the law before it, ``cases.prior_law``)
    label: str
    date: str
    sha256: str
    text: str               # with the wording of hidden quotes covered
    representation: str

    def page(self, at: int) -> int | None:
        return self.text.count("\f", 0, at) + 1 if "\f" in self.text else None


@contextmanager
def stores_of(k: KnowledgeStore):
    """(store, open database) of this workspace and of the public area, whose blocks count here too."""
    ctx, stores = k.ctx, [k]
    if ctx.is_private:
        public = ScopeContext.public(ctx.root, rules=ctx.rules, public_providers=ctx.public_providers)
        shared = KnowledgeStore(public, k.authority, read_only=True)
        if shared.path.exists() or shared.path.is_symlink():
            stores.append(shared)
    with ExitStack() as stack:
        yield [(store, stack.enter_context(store._db())) for store in stores]


def handed_out(k: KnowledgeStore, text: str, originals, *, since: tuple, unchanged, subject=None) -> str:
    """``text``, which says something of ``originals``, for a Claude session: decided, recorded, then returned. Raises
    and returns nothing if it is refused, if ``unchanged(stores)`` says that what is hidden changed since the reading
    began (``since``), or if the proof cannot be recorded. ``subject``: decided about in place of ``originals`` (the draft
    of an article, which names its own)."""
    ctx, authority = k.ctx, k.authority
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    endpoint, operation = protection.ModelEndpoint(PROVIDER_URL), uuid.uuid4().hex
    permit = protection.decide_model_request(ctx, authority, subject or protection.originals_subject(sorted(originals)), endpoint,
                                             digest, operation=operation, purpose=PURPOSE, env={})
    try:
        protection.redeem(permit, ctx=ctx, authority=authority, way=permit.way, operation=operation,
                          content_sha256=digest, endpoint=endpoint)
    finally:
        protection.withdraw(permit)
    with stores_of(k) as stores:
        if not unchanged(stores):
            raise ReadingError("what is hidden here has changed since this reading began; start again")
    protection.record_run(ctx, authority, uuid.uuid4().hex,
                          [{"permit": permit, "transmission": protection.UNKNOWN_TRANSMISSION,
                            "response_sha256": None, "answer_sha256": None}], since=since)
    return text


class Dated:
    """What the dates of the documents say about entries, the same for a session and for the pages of a person."""

    documents: dict[str, Document]
    k: KnowledgeStore

    def _stores(self):
        return stores_of(self.k)

    def _wordings(self, originals) -> list[re.Pattern]:
        """Every wording hidden here or in the public area of these originals, of any length (the rule for fields
        knows wordings of 20 characters and more). One that cannot be read now refuses."""
        return self._wordings_and_gone(originals, refuse_gone=True)[0]

    def _wordings_and_gone(self, originals, *, refuse_gone: bool = False) -> tuple[list[re.Pattern], str]:
        """(``_wordings``, when the last hidden wording was deleted for good with its text, '' if none was): that one
        cannot be compared with anything any more."""
        found, gone = [], ""
        with self._stores() as stores:
            for store, db in stores:
                for row in (row for sha in originals for row in store._hidden_quotes(db, sha)):
                    wording = store._hidden_wording(row)
                    if wording is False and not refuse_gone \
                            and store._own_block(db, "text_version", row["text_version"]) == "deleted":
                        gone = max(gone, *(at for (at,) in db.execute(
                            "SELECT at FROM blocks WHERE target_kind = 'text_version' AND target_id = ?",
                            (row["text_version"],))))
                        continue
                    found += [source_text.quote_pattern(form, ignorecase=True) for form in _forms(wording)]
        return found, gone

    def document(self, kennung) -> Document:
        found = self.documents.get(kennung) if isinstance(kennung, str) else None
        if found is None:       # one answer for "unknown", "not permitted" and "not readable"
            raise ReadingError("no document of this case that may be read here")
        return found

    def last_versions(self) -> set[str]:
        """The latest version of the law that may be read here (more than one if they share the day)."""
        versions = [d for d in self.documents.values() if d.role == "version" and d.date]
        latest = max((d.date for d in versions), default="")
        return {d.kennung for d in versions if d.date == latest}

    def former(self, rule: dict) -> bool:
        """Whether a rule is quoted from a version that is not the last: it stood there and is not the law."""
        return rule["kennung"] not in self.last_versions()

    def date_of(self, e: dict) -> str:
        """The date of a position: that of the annex it stands in, otherwise of its document; '' if unknown."""
        if e.get("anlage"):
            return e.get("datum") or ""
        return self.document(e["kennung"]).date

    def group(self, comparison: dict, by: dict) -> str:
        """Where a demand stands in the result, from its stated result **and the dates**: what already stood in
        a version before the demand (or on its day) did not come in after it. By code, never by the model."""
        result = comparison["ergebnis"]
        if result in ("nicht_uebernommen", "gegenlaeufig"):
            return "nicht"
        if result == "herausgenommen":
            return "heraus"
        if result == "nicht_feststellbar":
            return "offen"
        said = self.date_of(by[comparison["position_nr"]])
        firsts = [self.document(by[n]["erstmals"]["kennung"]).date for n in comparison["regelung_nrn"]]
        if not said or not all(firsts):
            return "offen"
        if max(firsts) <= said:
            return "schon" if result == "entspricht" else "schonteil"
        return "hinein" if result == "entspricht" else "teilweise"


class Repeats(Dated):
    """Whether a text repeats wording hidden for a case: of any length in its originals (also those
    taken out of it: removing a document lifts no block), here or in the public area,
    and whatever else is hidden here. Not to be checked now counts as yes.

    ``written``: when the text was written ('' if it is written now). A hidden wording may be deleted for good with its
    original. The deletion does not reach the tray, so what was written there until then may still hold the words, and
    nobody can tell: it stays hidden. What is written later is compared with the wordings that are left.

    ``originals``: those of an article, which need be in no case, in place of those of ``case``."""

    def __init__(self, knowledge: KnowledgeStore, case: str = "", written: str = "", *, originals=None):
        self.k, self.written, self._gone = knowledge, written, ""
        try:
            if originals is None:
                originals = {d["sha256"] for docs in (marks, prior_law) for d in docs.documents(knowledge.ctx, case).values()} \
                    | CaseStore(knowledge.ctx).removed_originals(case)
            self._short, self._gone = self._wordings_and_gone(sorted(originals))
        except (KnowledgeError, CaseError):
            self._short = None
        self._texts = articles.Articles(knowledge)._hidden_texts(record=False)

    def of(self, written: str) -> Repeats:
        """The same for a text of another time."""
        other = copy.copy(self)
        other.written = written
        return other

    def too_old(self) -> bool:
        """Whether the text is from before a deletion after which nobody can compare it any more."""
        if not self._gone or not self.written:
            return False
        try:
            return datetime.fromisoformat(self.written) <= datetime.fromisoformat(self._gone)
        except (TypeError, ValueError):
            return True

    def look_up(self, texts) -> None:
        """Ask for many texts at once; ``__call__`` then answers without a search of its own."""
        self._texts.look_up([articles._text(text) for text in texts])

    def __call__(self, text: str) -> bool:
        if not text.strip():
            return False
        plain = re.sub(r"[*_`]+", "", text)     # emphasis inside a wording does not make it another one
        return self._short is None or self.too_old() or any(p.search(t) for p in self._short for t in (text, plain)) \
            or self._texts.reason(articles._text(text)) is not None


class Reading(Dated):
    """The documents of one case a session may read now."""

    def __init__(self, knowledge, case: str):
        self.k, self.case = knowledge, case
        self.since = output.begin(knowledge.ctx)            # before the first read (ADR-079, E-1)
        self.documents: dict[str, Document] = {}
        self.not_permitted: list[str] = []                  # case keys only: no text, no label
        self.unreadable: list[str] = []
        self._read: dict[str, tuple[str, str, list]] = {}   # kennung: (text version, stored text, hidden ranges)
        offered = marks.offered_documents(knowledge.ctx, case, authority=knowledge.authority) \
            | prior_law.offered(knowledge.ctx, case, authority=knowledge.authority)
        members = marks.documents(knowledge.ctx, case) | prior_law.documents(knowledge.ctx, case)
        self.blocked = [key for key in members if key not in offered]
        self.holds_prior_law = any(key[0] == "R" for key in members)        # also what may not be read here
        self._originals = sorted({item["sha256"] for item in offered.values()})
        self._labelled = {key: item["label"] for key, item in offered.items()}
        labels = self._labels(self._labelled)
        for key, item in offered.items():
            sha = item["sha256"]
            try:
                protection.examine_model_request(knowledge.ctx, knowledge.authority, protection.originals_subject([sha]),
                                                 protection.ModelEndpoint(PROVIDER_URL), env={})
            except StoreError:
                self.not_permitted.append(key)
                continue
            try:
                version, text = knowledge.stored_text(sha, item.get("json_pointer") or "", TEXT_CHECK)
                with self._stores() as stores:
                    hidden = _hidden(stores, sha, version["sha256"], text)
            except (KnowledgeError, StoreError, source_text.OriginalError):
                self.unreadable.append(key)
                continue
            document = Document(f"{sha[:12]}-{version['sha256'][:12]}", key, ROLES[key[0]],
                                labels[key], item.get("date") or "", sha, covered(text, hidden),
                                version["representation"])
            self.documents[document.kennung] = document
            self._read[document.kennung] = (version["sha256"], text, hidden)
        latest = max((d.date for d in self.documents.values() if d.role == "version"), default="")
        lost = [key for key in (*self.not_permitted, *self.blocked, *self.unreadable) if key[0] == "T"]
        self.lost_versions = len(lost)
        # Whether a version left out may be later than the last one read: then what was read is not the law.
        self.later_version_lost = any((members[key].get("date") or "9999") >= latest for key in lost)

    def _labels(self, labels: dict[str, str]) -> dict[str, str]:
        """The labels, one that repeats wording hidden here or in the public area replaced."""
        try:
            taken_out = CaseStore(self.k.ctx).removed_originals(self.case) - set(self._originals)
            short = self._wordings(self._originals) + self._wordings_and_gone(sorted(taken_out))[0]
        except (KnowledgeError, CaseError):      # a hidden wording that cannot be read: any label might repeat it
            return dict.fromkeys(labels, LABEL_COVERED)

        def clean(fields):
            if any(pattern.search(label) for pattern in short for label in fields.values()):
                return False        # of any length; the rule for fields knows wordings of 20 characters and more
            return not articles.plain_field_obstacles(self.k.ctx, self.k.authority, fields, own=False)
        if clean(labels):
            return labels
        return {key: label if clean({key: label}) else LABEL_COVERED for key, label in labels.items()}

    @property
    def extent(self) -> dict:
        """What the reading rests on, in numbers only (what the reports say of their limits)."""
        return {"dokumente": len(self.documents), "nicht_erlaubt": len(self.not_permitted),
                "gesperrt": len(self.blocked), "unlesbar": len(self.unreadable), "fassungen": self.lost_versions,
                "spaetere_fassung": self.later_version_lost}

    # -- what goes to the session ---------------------------------------------------------------------

    def hand_out(self, text: str, documents, *, also=()) -> str:
        """``text``, made of ``documents`` or saying something about them (a search without a hit does), for the
        session: decided, recorded, then returned. Raises and returns nothing if it is refused, if a quote was
        hidden or shown since the reading began, or if the proof cannot be recorded. ``also``: originals outside the
        case the text rests on (an article cites them); each is decided like the documents."""
        documents = list(documents) or list(self.documents.values())
        if not documents:
            return text         # no document may be read: only how many there are

        def unchanged(stores) -> bool:
            labels = self._labels({d.key: self._labelled[d.key] for d in documents})
            return all(labels[d.key] == d.label and _hidden(stores, d.sha256, version, stored) == hidden
                       for d in documents for version, stored, hidden in (self._read[d.kennung],))
        return handed_out(self.k, text, {d.sha256 for d in documents} | set(also), since=self.since, unchanged=unchanged)

    def listing(self) -> str:
        """The documents that may be read, and how many may not."""
        def state(d: Document) -> str:      # wording of the document, read from the text the session may have
            found = prior_law.state_in(d.text) if d.role == "recht" else ""
            return f" | Stand laut Seite: {found}" if found else ""
        lines = [f"{d.kennung} | {d.key} | {_NAMES[d.role]} | "
                 f"{d.date or 'ohne Datum'} | {len(d.text)} Zeichen | {d.label}{state(d)}" for d in self.documents.values()]
        lines += [f"Gesperrt und nicht gelesen: {len(self.blocked)}",
                  f"Nicht für externe KI erlaubt und nicht gelesen: {len(self.not_permitted)}",
                  f"Ohne lesbaren Text: {len(self.unreadable)}"]
        return self.hand_out("\n".join(lines) + "\n", self.documents.values())

    def read(self, places) -> str:
        """The text at each place (``KENNUNG`` or ``KENNUNG:START-ENDE``), at most ``MAX_READ_CHARS`` in all."""
        parts, used, left = [], [], MAX_READ_CHARS
        for place in places:
            match = _PLACE.fullmatch(place)
            if not match:
                raise ReadingError("a place is KENNUNG or KENNUNG:START-ENDE")
            d = self.document(match[1])
            start = int(match[2] or 0)
            end = min(int(match[3]) if match[3] else len(d.text), len(d.text))
            if start >= end:
                used.append(d)
                parts.append(f"=== {d.kennung}: hier steht nichts, der Text hat {len(d.text)} Zeichen")
                continue
            if left <= 0:
                parts.append(f"=== {d.kennung}: nicht ausgegeben, Grenze von {MAX_READ_CHARS} Zeichen erreicht")
                continue
            stop = min(end, start + left)
            left -= stop - start
            used.append(d)
            more = "" if stop == end else f" (gekürzt, weiter ab {stop} bis {end})"
            parts.append(f"=== {d.kennung} | {d.key} | {d.label} | Zeichen {start}-{stop} von {len(d.text)}{more}\n"
                         + d.text[start:stop])
        return self.hand_out("\n".join(parts) + "\n", used)

    def search(self, words, *, all_words: bool = False, only=(), role: str = "", limit: int = 30) -> str:
        """Every place of the words (part of a word counts, case does not, hyphenation at line ends is read over)
        with the text around it. ``all_words``: only where all stand within one window."""
        words = [" ".join(w.split()) for w in words]
        if not words or any(len(w) < 2 for w in words):
            raise ReadingError("search for words of at least 2 characters")
        patterns = [_word(w) for w in words]
        chosen = [d for d in ([self.document(k) for k in only] if only else self.documents.values())
                  if not role or d.role == role]
        if not chosen:
            raise ReadingError("no document to search in")
        limit = max(1, min(limit, MAX_WINDOWS))
        parts, hit, shown, total = [], 0, 0, 0
        for d in chosen:
            windows = _windows(d.text, patterns, all_words)
            total += len(windows)
            take = windows[:max(0, limit - shown)] if only else windows[:max(0, min(6, limit - shown))]
            shown += len(take)
            if windows:
                hit += 1
                parts.append(f"=== {d.kennung} | {d.key} | {d.date} | {d.label} | {len(windows)} Stellen, "
                             f"{len(take)} gezeigt")
            parts += [f"[{a}-{b}] " + " ".join(d.text[a:b].split()) for a, b in take]
        head = f"{total} Stellen in {hit} von {len(chosen)} durchsuchten Dokumenten, {shown} gezeigt."
        if not total:
            head += (" Das heißt nur: Die Wörter stehen in den durchsuchten Texten nirgends nahe beieinander."
                     if all_words and len(words) > 1 else
                     " Das heißt nur: Diese Wörter stehen nicht in den durchsuchten Texten.")
        return self.hand_out("\n".join([head, *parts]) + "\n", chosen)

    # -- what comes back ------------------------------------------------------------------------------

    def locate(self, item, cut: bool = False) -> tuple[Document, int, int] | None:
        """(document, start, end) of the quote of ``item`` nearest to the place it names, or None. ``cut``: also
        where it begins or ends within a word or number."""
        d = self.document(item.get("kennung"))
        quote, start, end = item.get("zitat"), item.get("start"), item.get("ende")
        if not isinstance(quote, str) or COVER in quote or type(start) is not int or type(end) is not int \
                or not 0 <= start < end:
            return None
        low = max(0, start - NEAR)
        window = d.text[low:start + NEAR + 2 * len(quote) + 200]
        found = [(low + m.start(), low + m.end())
                 for m in source_text.quote_pattern(" ".join(quote.split()), d.representation).finditer(window)
                 if cut or whole(d.text, low + m.start(), low + m.end())]
        return (d, *min(found, key=lambda f: abs(f[0] - start))) if found else None

    @staticmethod
    def _search(quote: str, text: str, representation: str):
        return source_text.quote_pattern(" ".join(quote.split()), representation).search(text)

    def _versions_with(self, quote: str) -> list[Document]:
        """The versions of the law that hold these words."""
        return [d for d in self.documents.values() if d.role == "version"
                and self._search(quote, d.text, d.representation)]

    def check(self, entries) -> tuple[list[str], str]:
        """``problems`` and the answer for the session: it tells of the documents cited, so it is handed out."""
        found = self.problems(entries)
        text = "\n".join([*found, *([] if found else self.hints(entries)), f"{len(found)} Mängel" if found else
                          f"{len(entries)} Einträge: Zitate, Stellen und Verweise halten. Ob die Zitate die Aussagen "
                          "tragen, ist damit nicht geprüft."]) + "\n"
        return found, self.hand_out(text, self.rested(entries))

    def hints(self, entries) -> list[str]:
        """What a checker should look at in entries that hold: a rule with a sentence that is older than the rule, or one
        that stands word for word in the text quoted as the law before it; one whose earlier law was not found while the case holds
        some."""
        out = []
        for e in entries:
            if e["typ"] != "regelung":
                continue
            first = self.document(e["erstmals"]["kennung"]).date
            sentences = [s for s in re.split(r"(?<=[.;])\s+", " ".join(e["zitat"].split()))]
            if len(sentences) > 1 and any(v.date < first for s in sentences if len(s) >= 25
                                          for v in self._versions_with(s)):
                out.append(f"Hinweis zu Nr. {e['nr']}: Ein Teil des Zitats stand schon in einer früheren Fassung. "
                           "Ist die Regel wirklich neu?")
            if (e.get("bisher_fehlt") or {}).get("art") == "nicht_gefunden" and self.holds_prior_law:
                out.append(f"Hinweis zu Nr. {e['nr']}: Im Fall liegt bisheriges Recht, vielleicht auch solches, das du nicht lesen "
                           "darfst. Frag die Bedienperson, ob die alte Fassung dabei ist.")
            if e.get("bisher"):         # a rule that only moved (``woanders``) stands there word for word
                d = self.document(e["bisher"]["kennung"])
                if self._search(e["zitat"], d.text, d.representation):
                    out.append(f"Hinweis zu Nr. {e['nr']}: Die neue Regel steht wörtlich schon im bisherigen Recht. Ist das "
                               "wirklich die Fassung vor der Änderung?")
        return out

    def sound(self, entries) -> dict[int, dict]:
        """The entries by number if nothing stands against them. Otherwise only that is said, and recorded."""
        if self.problems(entries):
            raise ReadingError(self.hand_out("Einträge halten nicht; erst „pruefen“", self.rested(entries)))
        return {e["nr"]: e for e in entries}

    def rested(self, entries) -> list[Document]:
        """What an answer about these entries rests on: the documents they quote and every version of the law, for
        "first in" is a statement about all of them; every earlier law too if one says that it was not found."""
        cited, roles = {d.kennung for d in self.cited(entries)}, {"version"}
        if isinstance(entries, list) and any(isinstance(e, dict) and isinstance(e.get("bisher_fehlt"), dict)
                                             and not before(e) for e in entries):
            roles.add("recht")
        return [d for d in self.documents.values() if d.kennung in cited or d.role in roles]

    def cited(self, entries) -> list[Document]:
        """The documents the entries quote, each once."""
        items = [i for e in entries if isinstance(e, dict) for i in (e, e.get("erstmals"), *before(e)) if isinstance(i, dict)] \
            if isinstance(entries, list) else []
        names = {i["kennung"] for i in items if isinstance(i.get("kennung"), str)}
        return [d for kennung, d in self.documents.items() if kennung in names]

    def problems(self, entries) -> list[str]:
        """What code can say against the entries of a reading; empty if nothing. No wording is repeated."""
        if not isinstance(entries, list) or not entries or not all(isinstance(e, dict) for e in entries):
            return ["die Datei ist keine Liste von Einträgen"]
        try:
            json.dumps(entries, ensure_ascii=False).encode("utf-8")
        except (UnicodeEncodeError, RecursionError, TypeError):
            return ["die Einträge enthalten Zeichen, die kein Text sind"]
        found, by = [], {}
        if any(d.role == "version" and not d.date for d in self.documents.values()) \
                and any(e.get("typ") in ("regelung", "abgleich") for e in entries):
            found.append("eine Fassung des Gesetzes hat im Fall kein Datum; ohne es steht nicht fest, welche die letzte "
                         "ist. Das Dokument aus dem Fall nehmen und mit „case import“ und seinem Datum neu "
                         "aufnehmen")
        for e in entries:
            nr = e.get("nr")
            if type(nr) is not int or nr < 1 or nr in by:
                found.append(f"Nr. {nr}: Nummer fehlt oder steht doppelt")
            else:
                by[nr] = e
        for nr, e in by.items():
            found += [f"Nr. {nr}: {p}" for p in self._entry(e, by)]
        compared = [e.get("position_nr") for e in by.values() if e.get("typ") == "abgleich"]
        found += [f"Nr. {nr}: mehrere Abgleiche" for nr in by if compared.count(nr) > 1]
        found += [f"Nr. {nr}: Forderung ohne Abgleich" for nr, e in by.items()
                  if e.get("typ") in POSITIONS and e.get("art") == "forderung" and nr not in compared]
        return found

    def _entry(self, e: dict, by: dict) -> list[str]:
        out, kind = [], e.get("typ")
        if kind not in KINDS:
            return ["unbekannter Typ"]
        wrong = [f for f in ("aussage", "bedeutung", "sprecher", "vorschrift", "gesucht", "thema", "kennung", "zitat",
                             "art", "sprecher_beleg", "ergebnis", "pruefung", "datum")
                 if e.get(f) is not None and not isinstance(e[f], str)]
        wrong += [f for f in ("begruendung_nr", "position_nr") if e.get(f) is not None and type(e[f]) is not int]
        rules = e.get("regelung_nrn")
        if rules is not None and not (isinstance(rules, list) and all(type(n) is int for n in rules)):
            wrong.append("regelung_nrn")
        if wrong:
            return [f"falsche Art von Wert: {', '.join(wrong)}"]
        if set(e) - FIELDS:
            out.append(f"unbekannte Felder: {', '.join(sorted(map(str, set(e) - FIELDS)))}")
        for field in ("aussage", "bedeutung", "sprecher", "vorschrift", "gesucht", "thema"):
            value = e.get(field)
            if value and (any(sign in value for sign in _NOT_IN_TEXT) or marks.opens_mark(value)):
                out.append(f"{field} enthält ein Zeichen, das im Bericht eine Marke wäre")
            elif value and field != "gesucht" and QUOTING.search(value):
                out.append(f"{field} enthält Anführungszeichen; wörtlich steht etwas nur im Zitat")
        if not (e.get("aussage") or "").strip():
            out.append("Aussage fehlt")
        if e.get("pruefung", "offen") not in CHECKED:
            out.append("unbekannter Prüfvermerk")
        stray = [f for f in ("position_nr", "regelung_nrn", "ergebnis") if kind != "abgleich" and e.get(f)]
        stray += [f for f in ("begruendung_nr", "erstmals", "bisher", "bisher_fehlt") if kind != "regelung" and e.get(f) is not None]
        stray += ["zitat"] if kind not in QUOTED and e.get("zitat") is not None else []
        if stray:
            out.append(f"gehört nicht zu diesem Typ: {', '.join(stray)}")
        if kind in QUOTED:
            out += self._quote(e, "Zitat")
            if kind != "regelung" and (d := self.documents.get(e.get("kennung"))) and d.role == "recht":
                out.append("bisheriges Recht wird nur bei einer Regelung unter „bisher“ zitiert")
        if kind in POSITIONS:
            out += self._position(e)
        if kind == "regelung":
            out += self._rule(e, by)
        if kind == "abgleich":
            position = by.get(e.get("position_nr"), {})
            if position.get("typ") not in POSITIONS:
                out.append("position_nr nennt keine Position")
            elif position.get("art") not in ("forderung", "ablehnung", "zustimmung"):
                out.append("eine Prüfbitte oder ein Hinweis wird nicht abgeglichen")
            if e.get("ergebnis") not in RESULTS:
                out.append("unbekanntes Ergebnis")
            if rules is None or any(by.get(n, {}).get("typ") != "regelung" for n in rules):
                out.append("regelung_nrn nennt etwas anderes als Regelungen")
            elif not rules and e.get("ergebnis") in ("entspricht", "teilweise", "herausgenommen"):
                out.append("ein Treffer braucht die Regelung, der er entspricht")
            elif rules and all(isinstance(by[n].get("kennung"), str) and by[n]["kennung"] in self.documents for n in rules) \
                    and (e.get("ergebnis") == "herausgenommen") != any(self.former(by[n]) for n in rules):
                out.append("„herausgenommen“ und nur das nennt eine Regel, die in der letzten Fassung nicht mehr steht")
        if kind == "fehlen" and not (e.get("gesucht") or "").strip():
            out.append("„nicht gefunden“ ohne Suchwörter")
        return out

    def _quote(self, item: dict, name: str) -> list[str]:
        quote = item.get("zitat")
        if not isinstance(quote, str) or not MIN_QUOTE <= len(" ".join(quote.split())) <= MAX_QUOTE:
            return [f"{name}: {MIN_QUOTE} bis {MAX_QUOTE} Zeichen erwartet"]
        if any(sign in quote for sign in _NOT_IN_QUOTE):
            return [f"{name} enthält ein Zeichen, das im Bericht eine Marke wäre"]
        try:
            found = self.locate(item)
            if not found and self.locate(item, cut=True):
                return [f"{name} beginnt oder endet mitten in einem Wort oder einer Zahl"]
            if not found:
                return [f"{name} steht nicht wörtlich an der Stelle"]
            # A mark in a report leads to the first place in the stored text, also where that is hidden.
            if self._search(quote, self._read[found[0].kennung][1], found[0].representation).start() != found[1]:
                return [f"{name} führt nicht eindeutig zu dieser Stelle; zitiere mehr von der Umgebung"]
            return []
        except ReadingError:
            return [f"{name}: Dokument unbekannt oder nicht lesbar"]

    def _position(self, e: dict) -> list[str]:
        out = []
        if e.get("art") not in STANCES:
            out.append("art fehlt (Forderung, Zustimmung, Ablehnung, Prüfbitte oder Hinweis)")
        if e.get("sprecher_beleg") not in SPEAKER or not (e.get("sprecher") or "").strip():
            out.append("Sprecher oder sprecher_beleg fehlt")
        elif d := self.documents.get(e.get("kennung")):
            if e["sprecher_beleg"] == "text" and not named(e["sprecher"], d.text):
                out.append("der Sprecher steht nicht im Text; dann „register“ oder „unklar“")
            elif e["sprecher_beleg"] == "register" and not named(e["sprecher"], d.label):
                out.append("der Sprecher steht nicht in der Bezeichnung des Dokuments; dann „unklar“")
        if e.get("anlage") not in (None, True, False):
            out.append("anlage ist true oder false")
        elif not e.get("anlage") and e.get("datum") is not None:
            out.append("ein eigenes datum hat nur eine Anlage")
        if e.get("anlage") and "datum" not in e:
            out.append("ein Zitat aus einer Anlage braucht das Datum der Anlage oder null")
        if e.get("datum") is not None and not _iso(e["datum"]):
            out.append("datum ist kein Datum JJJJ-MM-TT")
        return out

    def _before(self, e: dict) -> list[str]:
        """What stands against what a rule says of the law before it. Saying nothing of it is no fault."""
        old, missing = e.get("bisher"), e.get("bisher_fehlt")
        if old is None and missing is None:
            return []
        if old is not None and missing is not None:
            return ["bisher und bisher_fehlt schließen sich aus"]
        if old is not None:
            return self._evidence(old, "bisher", QUOTE_FIELDS, "recht")
        if not isinstance(missing, dict) or not isinstance(missing.get("art"), str) or missing["art"] not in MISSING:
            return ["bisher_fehlt braucht als art: " + ", ".join(MISSING)]
        role = MISSING[missing["art"]]
        if role:
            return self._evidence(missing, "bisher_fehlt", QUOTE_FIELDS | {"art"}, role)
        sought = missing.get("gesucht")
        if set(missing) != {"art", "gesucht"} or not isinstance(sought, str) or not sought.strip():
            return ["bisher_fehlt: „nicht_gefunden“ nennt unter gesucht, womit gesucht wurde, und sonst nichts"]
        if any(sign in sought for sign in _NOT_IN_TEXT) or marks.opens_mark(sought):
            return ["bisher_fehlt: gesucht enthält ein Zeichen, das im Bericht eine Marke wäre"]
        return []

    def _evidence(self, item, name: str, fields: frozenset, role: str) -> list[str]:
        if not isinstance(item, dict) or set(item) != fields or not isinstance(item["kennung"], str):
            return [f"{name} braucht genau: {', '.join(sorted(fields))}"]
        wrong = self._quote(item, name)
        d = self.documents.get(item["kennung"])
        if d and d.role != role:
            wrong.append(f"{name} wird hier aus " + ("bisherigem Recht (R1, R2 …) zitiert" if role == "recht" else
                                                      "einer Fassung oder Begründung des Falls (T1, T2 …) zitiert"))
        return wrong

    def _rule(self, e: dict, by: dict) -> list[str]:
        out, first = [], e.get("erstmals")
        if e.get("begruendung_nr") is not None and by.get(e["begruendung_nr"], {}).get("typ") != "vorgang":
            out.append("begruendung_nr nennt keinen Vorgang mit Zitat")
        out += self._before(e)
        d = self.documents.get(e.get("kennung"))
        if d and d.role != "version":
            out.append("eine Regelung wird aus einer Fassung des Gesetzes zitiert")
        if not isinstance(first, dict):
            return out + ["erstmals fehlt (Zitat aus der ersten Fassung mit dieser Regel)"]
        if not isinstance(first.get("kennung"), str):
            return out + ["erstmals: Dokument unbekannt oder nicht lesbar"]
        wrong = self._quote(first, "erstmals")
        d = self.documents.get(first["kennung"])
        if d and d.role != "version":
            wrong.append("erstmals nennt keine Fassung des Gesetzes")
        elif d and not wrong and not out and e.get("kennung") in self.documents:
            if any(v.date and v.date < d.date for v in self._versions_with(first["zitat"])):
                wrong.append("erstmals steht wörtlich schon in einer früheren Fassung")
            elif self.locate(e) and any(v.date and v.date < d.date for v in self._versions_with(e["zitat"])):
                wrong.append("die zitierte Regel steht wörtlich schon in einer früheren Fassung als erstmals")
            elif self.former(e) and any(v.kennung in self.last_versions() for v in self._versions_with(e["zitat"])):
                wrong.append("die zitierte Regel steht auch in der letzten Fassung; zitiere sie von dort")
        return out + wrong

def _hidden(stores, sha256: str, version: str, text: str) -> list[tuple[int, int]]:
    """Where hidden quotes of this original stand in its text: at their places and wherever else their wording
    stands (``KnowledgeStore.hidden_ranges`` looks for the wording only in other text versions). A wording that
    cannot be read now refuses."""
    found = set()
    for store, db in stores:
        found.update(store.hidden_ranges(db, sha256, version, text))
        for row in store._hidden_quotes(db, sha256):
            for wording in _forms(store._hidden_wording(row)):
                found.update(m.span() for m in source_text.quote_pattern(wording, ignorecase=True).finditer(text))
    return sorted(found)


def _forms(wording) -> list[str]:
    """A hidden wording as it may stand elsewhere: as kept, and without the line-end hyphens it was taken with
    ("Linden-" / "straße" also as "Lindenstraße", "EU-" / "Kommission" also as "EU-Kommission")."""
    if wording is False:
        raise KnowledgeError("a hidden wording cannot be read now, so the text is not shown")
    return list(dict.fromkeys((wording, re.sub(r"[-\u00ad\u0002]\s+|[\u00ad\u0002]", "", wording),
                               re.sub(r"-\s+", "-", wording)))) if wording else []


_JOINED = r"(?:und|oder|bzw|sowie|als|wie|bis|in|auf|für|noch|statt|von)\b"      # after "Alt-" these are words of their own, no rest of a word
_BREAK_BEFORE = re.compile(r"\w(?:-\s*\n\s*|[\u00ad\u0002](?:\s*\n\s*)?|-)$")
_BREAK_AFTER = re.compile(rf"(?:-\s*\n\s*|[\u00ad\u0002](?:\s*\n\s*)?)(?!{_JOINED})[a-zäöüß]")


def whole(text: str, start: int, end: int) -> bool:
    """Whether a passage begins and ends between words and numbers: "zulässig" is no quote of "unzulässig", nor
    "0 Prozent" of "1,0 Prozent", nor "Kosten" of "Kosten-" / "freiheit" across a line end."""
    before, after = text[max(0, start - 40):start], text[end:end + 40]
    head, tail = text[start:min(end, start + 8)], text[max(start, end - 8):end]
    if (before[-1:].isalpha() and head[:1].isalpha()) or (tail[-1:].isalpha() and after[:1].isalpha()):
        return False
    if re.match(rf"(?!{_JOINED})[a-zäöüß]", head) and _BREAK_BEFORE.search(before):
        return False
    if (tail[-1:].isalpha() and _BREAK_AFTER.match(after)) \
            or (re.search(r"\w[-\u00ad\u0002]$", tail) and re.match(rf"\s*\n\s*(?!{_JOINED})[a-zäöüß]", after)):
        return False
    if head[:1].isdigit() and (re.search(r"\d[.,]?$", before)
                               or re.match(r"\d{3}(?!\d)", head) and re.search(r"(?<!\d)\d{1,3}[ \u00a0\u202f]$", before)):
        return False
    return not (tail[-1:].isdigit() and (re.match(r"[.,]?\d", after) or re.search(r"(?<!\d)\d{1,3}$", tail)
                                         and re.match(r"[ \u00a0\u202f]\d{3}(?!\d)", after))
                or re.search(r"\d,$", tail) and after[:1].isdigit()
                or re.search(r"\d\.$", tail) and re.match(r"\d{3}(?!\d)", after))    # "2026." and a footnote digit is whole


def joined(quote: str) -> str:
    """The words of a passage in one line, a word divided at a line end whole again ("Linden-" / "straße")."""
    return " ".join(re.sub(rf"(?<=\w){_BREAK_AFTER.pattern}", lambda m: m[0][-1], quote).split())


def covered(text: str, ranges) -> str:
    """``text`` with every character of ``ranges`` covered, white space kept: the same length and places."""
    out, at = [], 0
    for start, end in sorted(ranges):
        start = max(start, at)
        if end > start:
            out += [text[at:start], re.sub(r"\S", COVER, text[start:end])]
            at = end
    return "".join(out) + text[at:]


def _word(word: str) -> re.Pattern:
    """The word as a text from a PDF may hold it: split at a line end, also behind its own hyphen."""
    split = r"(?:\u00ad|[-\u00ad\u0002]\s{0,20}\n\s{0,20})?"
    return re.compile(r"\s+".join(split.join(c + r"\s{0,20}" if c in "-/" else re.escape(c) for c in part)
                                  for part in word.split()), re.I)


def _windows(text: str, patterns, all_words: bool) -> list[tuple[int, int]]:
    hits = sorted((m.start(), m.end(), n) for n, p in enumerate(patterns) for m in p.finditer(text))
    windows: list[list] = []
    for start, end, n in hits:
        a, b = max(0, start - AROUND), min(len(text), end + AROUND)
        if windows and a <= windows[-1][1] and b - windows[-1][0] <= 6 * AROUND:
            windows[-1][1] = max(windows[-1][1], b)
            windows[-1][2].add(n)
        else:
            windows.append([a, b, {n}])
    return [(a, b) for a, b, seen in windows if not all_words or len(seen) == len(patterns)]


PARTIES = frozenset({"CDU", "CSU", "CDU/CSU", "SPD", "FDP", "AfD", "BSW", "SSW"})
ORGANISATION = re.compile("verband|verein|bund|gewerkschaft|institut|gesellschaft|ministerium|kammer|zentrale|stiftung|"
                          "ausschuss|wirtschaft|initiative|anstalt|genossenschaft|kasse|bank|amt\\b|rat\\b", re.I)


def named(speakers: str, text: str) -> bool:
    """Whether the text names every speaker (several stand apart by a comma or semicolon): by the whole name (a word
    may be inflected), or by the abbreviation in brackets behind it, exactly as written. An abbreviation counts only
    for an organisation it can stand for: "Erika Muster (SPD)" is not named where only the SPD is."""
    each = [part for part in re.split(r"[;,]\s*(?![^()]*\))", speakers) if part.strip()]
    return bool(each) and all(_named(part, text) for part in each)


def _named(speaker: str, text: str) -> bool:
    name = re.sub(r"\([^()]*\)|\be\.\s?V\.", " ", speaker)
    for short in re.findall(r"\(([^()\s]{2,20})\)", speaker):
        letters = re.sub(r"\W", "", short)
        apart = bool(re.search(r"\b(?:und|sowie)\b", name))
        made = re.match(r"\s*(?:(?:der|die|das)\s+)?" + ".*".join(map(re.escape, letters)), name, re.I | re.S)
        if short in PARTIES and not re.search("partei|fraktion|union|verband", name, re.I):
            continue            # a person of a party, or anybody else beside it
        if (made or ORGANISATION.search(name) and not apart) and (sum(c.isupper() for c in short) >= 2 or not re.search("[aeiouäöü]", short, re.I)) \
                and re.search(r"(?<!\w)" + re.escape(short) + r"(?!\w)", text):
            return True
    parts = []
    for word in name.split():
        stem = re.sub("(?:er|es|en|em|e|s|n)$", "", word) if len(word) > 5 else word
        forms = "|".join(dict.fromkeys(_word(w).pattern for w in (word, stem)))
        parts.append(f"(?:{forms})" + ("(?:ses|nen|er|es|en|em|e|s|n)?" if len(word) > 3 else ""))
    return bool(parts) and bool(re.search(r"(?<!\w)" + r"\s+".join(parts) + r"(?!\w)", text, re.I))


def _iso(value) -> bool:
    try:
        return isinstance(value, str) and date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def merged(lists) -> list[dict]:
    """The entries of several topics as one list, numbered anew, with their references. Only an entry that says the
    same in every field is dropped as a double; what merely quotes the same place is kept (``doubles`` names it)."""
    out, seen = [], {}
    for entries in lists:
        new: dict[int, int] = {}
        order = sorted(entries, key=lambda e: {"vorgang": 0, "regelung": 1, "abgleich": 3}.get(e["typ"], 2))
        for e in order:
            e = dict(e)
            if e.get("begruendung_nr") is not None:
                e["begruendung_nr"] = new[e["begruendung_nr"]]
            if e["typ"] == "abgleich":
                e["position_nr"] = new[e["position_nr"]]
                e["regelung_nrn"] = list(dict.fromkeys(new[n] for n in e["regelung_nrn"]))
            key = json.dumps({k: v for k, v in e.items() if k not in ("nr", "thema", "pruefung")}, sort_keys=True)
            if key in seen:
                new[e["nr"]] = seen[key]
                continue
            seen[key] = new[e["nr"]] = len(out) + 1
            out.append({**e, "nr": len(out) + 1})
    return out


def doubles(entries) -> list[list[int]]:
    """Numbers of entries of the same type that quote the same words of the same document: for the checker to judge."""
    places: dict[tuple, list[int]] = {}
    for e in entries:
        if e["typ"] in QUOTED:
            kind = "position" if e["typ"] in POSITIONS else e["typ"]
            places.setdefault((kind, e["kennung"], " ".join(e["zitat"].split())), []).append(e["nr"])
    return [numbers for numbers in places.values() if len(numbers) > 1]
