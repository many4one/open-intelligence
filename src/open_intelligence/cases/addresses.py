"""Documents from internet addresses a person approved, stored and put into a case (ADR-084).

A person gives a list of addresses for one case. ``Order`` is that list as it will be fetched; its ``approval`` is a
short code over all of it (workspace, case, public or private, role, every address in order). Nothing is fetched
without the code of exactly this order, so a list shown to the person and then changed is no longer approved. The
command prints the list and the code first; the Redaktion shows the list on a page of its own.

``collect`` then takes the addresses one by one (``acquisition.web_address.Reader``):

- a reservation against AI found for an address is stored first, under every address of the way to the document
  (``data.addresses``), so no moment exists in which the document is there without it;
- the document goes into the public area (owner decision of 30.12.2026: what comes from the internet counts as public,
  statements on sites of the Bundestag and the ministries too). It stays in the workspace only if the person says so
  or if the workspace has a stricter level than the public area (or none that is known);
- it becomes a confirmed member of the case, with text version and search index;
- every address is noted in the case with what came of it (``attempts``), in the workspace only.

    python -m open_intelligence.cases.addresses holen FALL ADRESSE… [--liste DATEI] --workspace W --actor A
    python -m open_intelligence.cases.addresses liste FALL --workspace W --actor A

The law as it was before a change (``cases.prior_law``) comes in the same way with ``--rolle recht``, each address with the
name of the law: ``ADRESSE | BGB § 506``. A page saved by hand comes in with ``datei``, by the rules for files a person
imports (ADR-072): it stays in the workspace, and Claude reads it only with ``--extern-erlauben``. That choice holds for the
file for good, so the command wants one of the two said. For a file the holdings have already, the rules it has stay; the
command says so if Claude may read it in spite of ``--ohne-claude``.

    python -m open_intelligence.cases.addresses datei FALL DATEI --adresse URL --gesetz "BGB § 506" --extern-erlauben|--ohne-claude
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path
import re
import sys
import urllib.parse

from open_intelligence import cli_common
from open_intelligence.acquisition import sources, web_address
from open_intelligence.acquisition.collect import store_fetched
from open_intelligence.acquisition.common import external_ai_for_urls, web_source_restrictions
from open_intelligence.acquisition.fragdenstaat import _printable
from open_intelligence.acquisition.http import FetchError, check_url, ANY_PUBLIC
from open_intelligence.acquisition.imports import QUOTABLE, ImportRefused, content_type_of, import_original
from open_intelligence.cases import prior_law
from open_intelligence.cases.store import AlreadyMember, CaseError, CaseStore, FoundBy, Method, NotReadableHere
from open_intelligence.core.foundation import Operation
from open_intelligence.data import addresses, blocks, protection
from open_intelligence.data.original_store import LOCAL_FILE, OriginalRecord, StoreError
from open_intelligence.data.scope import PUBLIC_PROTECTION, ScopeError
from open_intelligence.documents import service
from open_intelligence.documents.chunking import ChunkConfig
from open_intelligence.documents.extract import ExtractionConfig, detect_format

MAX_ADDRESSES = 200
FEW_CHARACTERS = 200       # a text shorter than this is most likely not the document (a page made by scripts)
STAYS_CLOSED = ("eingelesen ohne --extern-erlauben. Das gilt für diese Datei auf Dauer, auch nach einem Löschen, und lässt sich nicht "
                "nachholen. Soll Claude den Text später doch lesen, braucht es eine andere Datei der Seite, zum Beispiel als PDF "
                "gespeichert, eingelesen mit --extern-erlauben")
READS_ON = ("Claude darf diesen Text weiter lesen: --ohne-claude hat nicht gewirkt. Die Datei war schon im Bestand, und was damals "
            "erlaubt wurde, gilt weiter")
NOT_READABLE = "Das Dokument darf hier nicht gelesen werden (gesperrt oder gelöscht); es kommt nicht in den Fall"
STORED_AGAIN = "Die Datei war früher gelöscht und ist jetzt wieder gespeichert, privat in diesem Arbeitsbereich"
RESERVED_ELSEWHERE = ("Die Datei kommt nicht in den Fall: Für diese Seite ist ein Vorbehalt gegen KI gespeichert. Er wirkt bei dieser Datei "
                      "nicht, weil sie schon ohne diese Adresse im Bestand ist; KI darf sie dort weiter lesen. Speichere die Seite "
                      "noch einmal in anderer Form, zum Beispiel als PDF, und lies diese Datei mit derselben Adresse ein. Dann gilt "
                      "der Vorbehalt")
RESERVED_SINCE = ("Die Datei steht schon im Fall. Inzwischen ist für diese Seite ein Vorbehalt gegen KI gespeichert. Er wirkt bei dieser "
                  "Datei nicht; KI darf sie weiter lesen. Soll der Vorbehalt gelten, nimm die Datei aus dem Fall, speichere die Seite noch "
                  "einmal in anderer Form, zum Beispiel als PDF, und lies diese Datei mit derselben Adresse ein")
TRANSPORT = None           # for tests: the transport and the sleep of the reader
SLEEP = None


class OrderError(ValueError):
    """The list cannot be fetched as it is; the message says which line."""


@dataclass(frozen=True)
class Order:
    case: str
    urls: tuple[str, ...]
    private: bool = False
    role: str = "source"
    laws: tuple[str, ...] = ()      # earlier law: per address the name of the law; then every address has one

    def approval(self, scope: str) -> str:
        whole = json.dumps([scope, self.case, self.private, self.role, list(self.urls),
                            *([list(self.laws)] if self.laws else [])], ensure_ascii=True)
        return hashlib.sha256(whole.encode()).hexdigest()[:12]


def order(case: str, lines, *, private: bool = False, role: str = "source") -> Order:
    """The order for the addresses in ``lines`` (one each, ``http`` is asked as ``https``; empty lines and lines
    beginning with # are left out). With the role ``recht`` a line is ``ADRESSE | GESETZ``."""
    found: dict[str, str] = {}
    for line in lines:
        given, law = str(line).strip(), ""
        if not given or given.startswith("#"):
            continue
        if role == "recht":
            given, _, law = map(str.strip, given.partition("|"))
            page, law = prior_law.page_of(given), prior_law.law_named(law)
            if page is None:
                raise OrderError("bisheriges Recht kommt von https://www.gesetze-im-internet.de/… oder aus dem Web-Archiv "
                                 f"(https://web.archive.org/web/JJJJMMTThhmmss/https://www.gesetze-im-internet.de/…): {given[:200]}")
            if law is None:
                raise OrderError(f"hinter der Adresse fehlt das Gesetz, zum Beispiel „| BGB § 506“: {given[:200]}")
            given = page.asked
        key = addresses.address_key(given)
        if key is not None and len(key) > web_address.MAX_ADDRESS:
            raise OrderError(f"diese Adresse ist zu lang (höchstens {web_address.MAX_ADDRESS} Zeichen): {given[:200]}")
        if "ß" in urllib.parse.urlsplit(given if key else "").netloc:     # two rules make two different names of it
            raise OrderError(f"ein ß im Namen der Seite ist nicht eindeutig; bitte die Adresse mit xn--… angeben: {given[:200]}")
        try:
            if key is None or len(given.split()) != 1 \
                    or urllib.parse.urlsplit(given).username is not None:
                raise ValueError
            named = found.setdefault(check_url(key, ANY_PUBLIC), law)
        except (ValueError, FetchError):
            raise OrderError(f"das ist keine Adresse des öffentlichen Internets (https://…): {given[:200]}") from None
        if named != law:
            raise OrderError(f"dieselbe Adresse steht mit zwei verschiedenen Gesetzen in der Liste: {given[:200]}")
    if not found:
        raise OrderError("die Liste enthält keine Adresse")
    if len(found) > MAX_ADDRESSES:
        raise OrderError(f"höchstens {MAX_ADDRESSES} Adressen auf einmal; die Liste enthält {len(found)}")
    if role == "recht":
        return Order(case, tuple(found), bool(private), "hint", tuple(found.values()))
    return Order(case, tuple(found), bool(private), role)


def stays_private(ctx, private: bool) -> str:
    """Why a document stays in the workspace, or an empty text: it goes into the public area."""
    if private:
        return "auf Wunsch"
    if protection.stricter(ctx.protection, PUBLIC_PROTECTION):
        return "wegen der Schutzstufe des Arbeitsbereichs"
    return ""


def shown(ctx, order: Order) -> list[dict]:
    """The list as the person sees it before the approval."""
    return [{"url": url, "privat": stays_private(ctx, order.private),
             "angaben": bool(urllib.parse.urlsplit(url).query)} for url in order.urls]


@dataclass
class Result:
    url: str
    ok: bool = False
    problem: str = ""
    notes: list = field(default_factory=list)
    sha256: str = ""
    retrieval_id: str = ""
    private: str = ""
    reserved: bool = False


def _standing(ctx, authority, sha256: str) -> dict:
    """What may be done with these bytes now, over every copy this workspace reads (``external``: by Claude)."""
    asking = cli_common.operator_authority(authority.actor, {Operation.READ, Operation.EXTERNAL_PROCESS})
    try:
        protection.examine_model_request(ctx, asking, protection.originals_subject([sha256]),
                                         protection.ModelEndpoint("https://api.anthropic.com/v1"), env={})
        external = True
    except StoreError:
        external = False
    disclosure = ctx.disclosure(sha256, authority=authority)
    return {"external": external, "full": disclosure.full, "barred": disclosure.barred,
            "internal": protection.internal_copy(ctx, sha256, authority=authority) is not None}


def _copies(ctx, authority, sha256: str) -> list:
    return [(store, r) for store in ctx.readable() if store.exists()
            for r in store.list(authority=authority, sha256=sha256)]


class _PublicAddresses:
    """The addresses the public area holds a document from, whatever source stored it, and for a copy of the Web Archive
    the page it was taken of (its reservation holds for the copy: ``addresses.reserving``). Read once for an order and
    only when a reservation is found that would otherwise stay in the workspace."""

    def __init__(self, public, authority):
        self._public, self._authority, self._keys, self._added = public, authority, None, set()

    def add(self, trail) -> None:
        self._added |= self._protecting(trail)

    @staticmethod
    def _protecting(urls) -> set:
        return {addresses.same_key(key) for url in urls for key in addresses.reserving(url)}

    def __contains__(self, key) -> bool:
        if self._keys is None:
            store = self._public.originals()
            self._keys = {k for r in (store.list(authority=self._authority) if store.exists() else ())
                          if r.provider != addresses.PROVIDER or r.record_kind == addresses.DOCUMENT
                          for k in self._protecting(addresses.addresses_of(r))}
        return key in self._keys or key in self._added


def _recorded(store, kind: str, urls, authority, *, keys_of=addresses.spellings):
    """The newest reservation of this kind stored for one address in any of its ``spellings`` (``keys_of``), or None."""
    keys = dict.fromkeys(key for url in urls for key in keys_of(url))
    found = [r for key in keys if (r := store.latest(addresses.PROVIDER, kind, key, authority=authority))
             ] if store.exists() else []
    return max(found, key=lambda r: r.retrieved_at, default=None)


def _store_reservations(ctx, held, public, authority, reading, *, publicly: bool) -> None:
    """One record under every address of the way. In the public area if the document goes there (``publicly``), and
    for an address the public area already holds a document from (``held``): the reservation then protects that
    document for every workspace, and the address is no secret. Then only the kind is recorded, not the other
    addresses of the way. Every other record stays in the workspace, so a failed or private address does not become
    public. A reservation this workspace found earlier goes along when the document becomes public now."""
    way = {}
    for sent in reading.trail:
        way.setdefault(addresses.same_key(sent), []).append(sent)
    for kind, given in ((addresses.RESERVATION, reading.reservations), (addresses.OTHERS_ONLY, reading.others_only)):
        for url, sent in way.items():
            found, target = given, public.originals()
            if not found:
                if not publicly or _recorded(ctx.originals(), kind, sent, authority,
                                                  keys_of=addresses.reserving) is None:
                    continue
                found = [{"art": "früher gefundener Vorbehalt"}]
            elif not publicly:
                if url in held:
                    found = [{"art": r["art"]} for r in found]
                else:
                    target = ctx.originals()
            content = json.dumps({"adresse": url, "gefunden": found}, ensure_ascii=False, sort_keys=True,
                                 indent=1).encode()
            known = _recorded(target, kind, sent, authority)
            if known is not None and (known.sha256 == hashlib.sha256(content).hexdigest() or not given):
                continue
            title = "Vorbehalt gegen KI" if kind == addresses.RESERVATION else "Vorbehalt gegen andere KI als Claude"
            target.put(OriginalRecord(content, addresses.PROVIDER, kind, url, url, url, _now(), "application/json", None,
                                      {"title": f"{title}: {url}"[:300], "terms": web_address.TERMS,
                                       "made_by": "Aufzeichnung des Programms, kein Dokument der Seite"}),
                       restrictions=web_source_restrictions(False), authority=authority)


def _now() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()


def _content_type(fetched) -> str:
    """The type the bytes have; the site's own statement (with its character set) where it says the same, and for a
    page it calls HTML that does not begin like one (a comment, ``<head>`` or a byte order mark comes first)."""
    found = content_type_of(fetched.body)
    served = (fetched.content_type or "").strip()
    kind = served.split(";")[0].strip().lower()
    if kind == found:
        return served if _decodes(served) else found
    page = kind in ("text/html", "application/xhtml+xml") and detect_format(fetched.body, served) == "html" \
        and b"<" in fetched.body[:2048]
    found = kind if page else found
    return served if page and _decodes(served) else found


def _decodes(served: str) -> bool:
    """Whether the character set a site names exists and decodes text."""
    named = re.search(r"charset\s*=\s*[\"']?([^\s;\"']+)", served, re.I)
    try:
        return named is None or b"a".decode(named[1]) is not None
    except (LookupError, UnicodeError):
        return False


def _kind(fetched) -> str:
    """The kind of file. What cannot be told, and what a site calls a PDF but does not begin like one (it would be
    read as text), is ``unsupported``."""
    try:
        kind = detect_format(fetched.body, _content_type(fetched), None)
    except Exception:  # noqa: BLE001 - a damaged file; a reservation found with it must still be stored
        return "unsupported"
    called = (fetched.content_type or "").split(";")[0].strip().lower()
    return "unsupported" if called == "application/pdf" and kind != "pdf" else kind


class _KeptHere:
    """Which originals are stored under an address where the workspace reads. Read once for an order, and only in a workspace;
    whether something of them is blocked is asked anew for every document."""

    def __init__(self, ctx, authority):
        self._ctx, self._authority, self._under = ctx, authority, None

    def under(self, trail) -> set[str]:
        if self._under is None:
            found: dict[str, set[str]] = {}     # kept only when all was read: a part of it would let a blocked document out
            for store in self._ctx.readable():
                for sha, provider, kind, _, _, urls in store.stored_addresses(authority=self._authority) if store.exists() else ():
                    if provider != addresses.PROVIDER or kind == addresses.DOCUMENT:
                        for url in urls:
                            found.setdefault(addresses.same_key(url), set()).add(sha)
            self._under = found
        return set().union(*(self._under.get(key, ()) for url in trail if (key := addresses.same_key(url))))


def _kept_here(ctx, stored: _KeptHere, reading) -> str:
    """Why this document stays in the workspace although its order is not private: the workspace blocked or deleted something
    of it, or of another version from the same address (as ``cases.destination`` decides for the connectors)."""
    if not ctx.is_private:
        return ""
    known = stored.under(reading.trail)
    if reading.fetched is not None:
        known.add(reading.fetched.sha256)
    return "weil hier etwas davon gesperrt oder gelöscht ist" if blocks.touched_in(ctx.directory, known) else ""


def _take(ctx, public, held_publicly, stored: _KeptHere, authority, order: Order, reading, result: Result):
    """Store what was read. Returns the SHA-256, or None with ``result.problem`` set."""
    result.private = stays_private(ctx, order.private) or _kept_here(ctx, stored, reading)
    target = (ctx if result.private else public).originals()
    versions = [found for store in ctx.readable() if store.exists() and (found := store.latest(
        addresses.PROVIDER, addresses.DOCUMENT, order_key(result.url), authority=authority)) is not None]
    earlier = max(versions, key=lambda r: r.retrieved_at, default=None)
    result.reserved = bool(reading.reservations)
    fetched = reading.fetched
    kind = _kind(fetched) if fetched is not None else ""
    publicly = not result.private and kind in QUOTABLE
    _store_reservations(ctx, held_publicly, public, authority, reading, publicly=publicly)
    if reading.reservations:
        result.notes.append("die Seite schließt KI aus; Claude bekommt Texte dieser Adresse nicht, auch nicht aus "
                            "früher gespeicherten Kopien")
    elif reading.others_only:
        result.notes.append("die Seite erlaubt Claude ausdrücklich und schließt andere KI-Dienste aus; nur Claude "
                            "darf diesen Text bekommen")
    if fetched is None:
        result.problem = reading.problem
        return None
    if kind not in QUOTABLE:
        result.problem = f"Diese Art von Datei ({kind}) kann das Programm nicht zitieren; nur PDF, Webseiten und Text"
        return None
    if publicly:
        held_publicly.add(reading.trail)
    copies = _copies(ctx, authority, fetched.sha256)
    before = _standing(ctx, authority, fetched.sha256) if copies else None
    site = external_ai_for_urls(reading.trail)
    permitted = site["permitted"] and not reading.reservations
    # The same file from the same address through a registered source (DIP, for instance) is the better record: a
    # second copy would add nothing but this way's stricter rules.
    way = {addresses.address_key(url) for url in reading.trail}
    held = next((r for _, r in copies if r.provider not in (addresses.PROVIDER, LOCAL_FILE)
                 and way & set(addresses.addresses_of(r))), None)
    if held is not None:
        result.retrieval_id = held.retrieval_id
        result.private = "" if held.scope == public.scope else result.private or "liegt schon im Arbeitsbereich"
        result.notes.append("war schon aus einer eingetragenen Quelle im Bestand")
    else:
        metadata = {**reading.described, "described_by": "Angabe der Seite, nicht geprüft",
                    "external_ai": {**site, "permitted": permitted, "rule": "ADR-084",
                                    "reservations": reading.reservations + reading.others_only,
                                    **({"reason": "the site reserves its text (machine-readable)"}
                                       if reading.reservations else {})}}
        ban = next(filter(None, map(sources.no_full_text_for_url, reading.trail)), None)
        if ban:
            metadata.update({"full_text_disclosure": False, "full_text_ban": {"source": ban[0], "reason": ban[1]}})
        stored = store_fetched(target, fetched, provider=addresses.PROVIDER, record_kind=addresses.DOCUMENT,
                               record_id=order_key(result.url), metadata=metadata, terms=web_address.TERMS,
                               restrictions=web_source_restrictions(permitted), authority=authority,
                               content=fetched.body, content_type=_content_type(fetched))
        result.retrieval_id = stored["retrieval_id"]
        if stored["status"] == "already_stored":
            result.notes.append("die Datei war schon im Bestand und ist unverändert")
        elif earlier is not None and earlier.sha256 != fetched.sha256:
            result.notes.append("neue Fassung; die frühere bleibt, und Zitate daraus gelten weiter für sie")
    if not reading.reservations and not site["permitted"]:
        result.notes.append("für diese Seite ist ein KI-Verbot eingetragen; Claude bekommt diesen Text nicht")
    if not reading.reservations and any(addresses.reserved(ctx, r, authority=authority, claude=True)
                                        for _, r in _copies(ctx, authority, fetched.sha256)):
        result.notes.append("früher schloss die Seite KI aus; das gilt weiter, Claude bekommt diesen Text nicht")
    after = _standing(ctx, authority, fetched.sha256)
    if before is not None:
        if before["external"] and not after["external"]:
            result.notes.append("die früher gespeicherte Kopie durfte Claude lesen, jetzt nicht mehr")
        elif permitted and not after["external"] and not protection.stricter(ctx.protection, PUBLIC_PROTECTION):
            result.notes.append("eine früher gespeicherte Kopie derselben Datei sperrt sie weiter für Claude")
        if before["full"] and not after["full"]:
            result.notes.append("das ganze Dokument durfte bisher weitergegeben werden, jetzt nicht mehr")
        if after["internal"]:
            result.notes.append("eine Kopie ohne öffentliche Adresse liegt im Bestand; Zitate daraus dürfen deshalb "
                                "nicht weitergegeben werden")
    return fetched.sha256


def order_key(url: str) -> str:
    return addresses.address_key(url)


def _as_delivered(url: str, reading, result: Result) -> prior_law.Page | None:
    """The page of earlier law that came for ``url``. Another page, or one the archive added its own parts to, is not kept."""
    if reading.fetched is None:
        return None
    page = prior_law.delivered(url, reading.fetched.final_url)
    if page is None or prior_law.altered(reading.fetched.body):
        reading.fetched, reading.problem = None, (
            "Geliefert wurde eine andere Seite als die gewünschte" if page is None else
            "Die gelieferte Seite enthält Zusätze des Web-Archivs") + "; nichts gespeichert"
        return None
    if page.asked != url:
        result.notes.append(f"das Web-Archiv lieferte eine andere Kopie als gewünscht: aufgenommen am {page.day}. Prüfe, ob sie "
                            "vor der Änderung liegt")
    return page


def _earlier_law(cases, authority, case: str, sha256: str, law: str, page, *, fetched: str, by_hand: bool = False) -> dict:
    """What the Fundweg records (``prior_law.as_found``). Refuses a document that counts as something else in the case; first
    of all one that may not be read here (``NotReadableHere``), of which nothing else is said."""
    cases.check_readable(sha256, authority)
    if any(m.sha256 == sha256 and not m.recht for m in cases.members(case)):
        raise OrderError("das Dokument steht schon in anderer Rolle im Fall; nimm es dort zuerst heraus")
    return prior_law.as_found(law, page, fetched=fetched, by_hand=by_hand)


def _finish(ctx, cases, knowledge, order: Order, reading, result: Result, *, actor: str, recht: dict | None = None,
            link: str = "") -> None:
    """Case, text version and search index of a stored document. ``recht``: of earlier law, with the ``link`` to it.
    Raises ``NotReadableHere``."""
    label = reading.described.get("title") or urllib.parse.unquote(
        urllib.parse.urlsplit(result.url).path.rstrip("/").rsplit("/", 1)[-1]) or urllib.parse.urlsplit(result.url).hostname
    label = label.replace("[[", "[ [")     # ``[[`` is a mark in articles; a page's title is not one
    found_by = FoundBy.of(Method.MANUAL, detail="von einer Internetadresse geholt")
    if recht:
        label, found_by = prior_law.label(recht), found_by.with_(
            recht=recht, **({"detail": "von Hand gespeicherte Seite"} if recht.get("von_hand") else {}))
    try:
        cases.add(order.case, result.sha256, role=order.role, label=label[:300], authority=knowledge.authority, actor=actor,
                  found_by=found_by, link=link or result.url)
        if recht:                               # names no word of the document: this goes to whoever runs the command
            result.notes.append(f"bisheriges Recht: {label}")
    except AlreadyMember as error:
        held = error.member.recht if recht else None
        result.notes.append("war schon im Fall" + (
            f" als bisheriges Recht: {prior_law.label(held)}. Gesetz, Tag und Link bleiben, wie sie dort stehen; für andere nimm das "
            "Dokument zuerst aus dem Fall" if held else ""))
    try:
        version = knowledge.prepare_text(result.sha256, actor=actor)
    except (ValueError, StoreError):
        from open_intelligence.knowledge import texts
        known = [texts.failure_note(f) for f in knowledge.text_failures_of(result.sha256)]
        result.problem = "Gespeichert, aber ohne lesbaren Text" + (f": {known[-1]}" if known else "")
        return
    if len(knowledge.read_text(version["id"]).strip()) < FEW_CHARACTERS:
        result.problem = "Gespeichert, aber fast ohne Text; vermutlich baut die Seite ihren Inhalt erst im Browser auf"
        return
    outcome = service.process(ctx, result.retrieval_id, authority=knowledge.authority, extraction=ExtractionConfig(),
                              chunking=ChunkConfig())
    if outcome.status not in ("indexed", "unchanged", "capture_added"):
        result.notes.append("nicht im Suchindex; der Text ist trotzdem lesbar und zitierbar")
    result.ok = True


def collect(ctx, public, knowledge, order: Order, *, approval: str, actor: str, progress=lambda step, done, total: None,
            transport=None, sleep=None) -> list[Result]:
    """Fetch an approved order. ``ctx``: the workspace of the case; ``public``: the public area of the same store."""
    if not ctx.is_private:
        raise OrderError("Adressen werden für einen Fall in einem Arbeitsbereich geholt")
    if approval != order.approval(ctx.scope):
        raise OrderError("diese Liste ist nicht freigegeben (oder seit der Freigabe geändert); es wurde nichts geholt")
    cases = CaseStore(ctx)
    cases.get(order.case)
    reader = web_address.Reader(transport or TRANSPORT, sleep or SLEEP)
    results, held_publicly, stored = [], _PublicAddresses(public, knowledge.authority), _KeptHere(ctx, knowledge.authority)
    for number, url in enumerate(order.urls):
        progress(f"Geholt wird {url}", number, len(order.urls))
        result = Result(url)
        results.append(result)
        try:
            reading = reader.read(url)
            page = _as_delivered(url, reading, result) if order.laws else None
            sha256 = _take(ctx, public, held_publicly, stored, knowledge.authority, order, reading, result)
            if sha256 is not None:
                result.sha256 = sha256
                earlier = {"recht": _earlier_law(cases, knowledge.authority, order.case, sha256, order.laws[number], page,
                                                 fetched=reading.fetched.retrieved_at), "link": page.link} \
                    if page else {}
                _finish(ctx, cases, knowledge, order, reading, result, actor=actor, **earlier)
        except OrderError as error:
            result.problem = str(error)
        except NotReadableHere:
            result.problem = NOT_READABLE
        except (StoreError, CaseError, OSError) as error:
            result.problem = f"Speichern fehlgeschlagen: {getattr(error, 'code', None) or type(error).__name__}"
        except Exception as error:  # noqa: BLE001 - one odd page must not end the order; it goes to the list
            result.problem = f"Mit dieser Seite kommt das Programm nicht zurecht ({type(error).__name__})"
        cases.record_search(order.case, source=addresses.PROVIDER, query=url, found=None, taken=int(result.ok),
                            actor=actor, note="; ".join(filter(None, (result.problem, *result.notes))))
    progress("fertig", len(order.urls), len(order.urls))
    return results


def take_file(ctx, knowledge, case: str, content: bytes, name: str, *, address: str, law: str, allow_external: bool,
              actor: str) -> Result:
    """Earlier law a person saved by hand, with the address it came from: imported like every file a person chose
    (``imports.import_original``, ADR-072), then a member of the case like a fetched one. A file the holdings have already
    is not stored again: a second copy could only bring stricter rules for both. So the stated address is stored nowhere, and
    the file is refused if a reservation of its page would be passed over."""
    page, named = prior_law.page_of(address), prior_law.law_named(law)
    if page is None or named is None:
        raise OrderError("nötig sind die Adresse der Seite bei gesetze-im-internet.de oder ihrer Kopie im Web-Archiv (mit allen "
                         "14 Ziffern) und der Name des Gesetzes")
    if prior_law.altered(content):
        raise OrderError("die Datei enthält Zusätze des Web-Archivs. Öffne diese Adresse und speichere die Seite dort: "
                         + page.asked)
    cases = CaseStore(ctx)
    cases.get(case)
    result, digest = Result(page.asked), hashlib.sha256(content).hexdigest()
    copies = _copies(ctx, knowledge.authority, digest)
    if copies:
        try:
            cases.check_readable(digest, knowledge.authority)
        except NotReadableHere:         # before anything is said of the copy or recorded
            raise OrderError(NOT_READABLE) from None
        if _passed_over(ctx, knowledge.authority, page.link, digest, copies):
            raise OrderError(RESERVED_SINCE if any(m.sha256 == digest for m in cases.members(case)) else RESERVED_ELSEWHERE)
        stored = max((copy for _, copy in copies), key=lambda r: r.retrieved_at)
        result.notes.append("die Datei war schon im Bestand; ihre Regeln gelten weiter")
    else:
        stored = import_original(ctx, knowledge.authority, content=content, name=name, public_url=page.link,
                                 allow_external=allow_external, formats=QUOTABLE).retrieval
    result.sha256, result.retrieval_id = digest, stored.retrieval_id
    result.private = "" if stored.scope != ctx.scope else "von Hand gespeichert"
    if _standing(ctx, knowledge.authority, digest)["external"]:
        if not allow_external:
            result.notes.append(READS_ON)
    else:
        refused = not allow_external if not copies else any(
            r.provider == LOCAL_FILE and (r.metadata or {}).get("external_ai", {}).get("opt_in") is False for _, r in copies)
        result.notes.append("Claude darf diesen Text nicht lesen" + (f"; {STAYS_CLOSED}" if refused else ""))
    try:
        recht = _earlier_law(cases, knowledge.authority, case, digest, named, page, fetched=_now(), by_hand=True)
        _finish(ctx, cases, knowledge, Order(case, (page.asked,), True, "hint", (named,)), web_address.Reading(), result,
                actor=actor, recht=recht, link=page.link)
    except NotReadableHere:
        result.problem = NOT_READABLE if copies else f"{NOT_READABLE}. {STORED_AGAIN}"
    cases.record_search(case, source=addresses.PROVIDER, query=page.asked, found=None, taken=int(result.ok), actor=actor,
                        note="; ".join(filter(None, (result.problem, *result.notes))))
    return result


def _passed_over(ctx, authority, link: str, sha256: str, copies) -> bool:
    """Whether a reservation is stored for the page a person names and an external model may read the stored file all the
    same, because no copy of it was stored under that page. ``examine_model_request`` asks for the stored addresses only."""
    if not _standing(ctx, authority, sha256)["external"]:
        return False
    return addresses.reserved_among(ctx, [link], authority=authority, claude=True) is not None or (
        addresses.reserved_among(ctx, [link], authority=authority) is not None
        and not any(addresses.reserved(ctx, copy, authority=authority) for _, copy in copies))


def attempts(cases: CaseStore, name: str) -> list[dict]:
    """The addresses asked for this case with what came of the last attempt, failures first."""
    last = {s["query"]: {"url": s["query"], "ok": bool(s["taken"]), "text": s["note"], "am": s["at"]}
            for s in cases.searches(name) if s["source"] == addresses.PROVIDER}
    return sorted(last.values(), key=lambda a: a["ok"])


# -- the command -------------------------------------------------------------------------------------------

def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m open_intelligence.cases.addresses",
                                     description="Dokumente von freigegebenen Internetadressen in einen Fall holen.")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("holen", help="Liste zeigen; mit --freigabe genau diese Liste holen")
    p.add_argument("fall")
    p.add_argument("adressen", nargs="*")
    p.add_argument("--liste", help="Textdatei mit einer Adresse je Zeile")
    p.add_argument("--privat", action="store_true", help="im Arbeitsbereich behalten statt im öffentlichen Bereich")
    p.add_argument("--rolle", choices=("source", "hint", "recht"), default="source",
                   help="recht: bisheriges Recht; jede Zeile ist dann „ADRESSE | GESETZ“, zum Beispiel „… | BGB § 506“")
    p.add_argument("--freigabe", metavar="CODE", help="der Code, der unter der gezeigten Liste steht")
    cli_common.add_common(p, json=False)
    p = sub.add_parser("datei", help="eine von Hand gespeicherte Seite als bisheriges Recht in den Fall aufnehmen")
    p.add_argument("fall")
    p.add_argument("datei")
    p.add_argument("--adresse", required=True, help="woher die Seite stammt")
    p.add_argument("--gesetz", required=True, help="zum Beispiel „BGB § 506“")
    choice = p.add_mutually_exclusive_group()
    choice.add_argument("--extern-erlauben", action="store_true", help="Claude darf den Text lesen (ADR-072); lässt sich nicht nachholen, "
                                                                               "wirkt also nur bei einer Datei, die noch nicht im Bestand war")
    choice.add_argument("--ohne-claude", action="store_true", help="Claude darf den Text nicht lesen; gilt für diese Datei auf Dauer. "
                                                                            "Ist sie schon im Bestand und darf Claude sie lesen, ändert es nichts")
    cli_common.add_common(p, json=False)
    p = sub.add_parser("liste", help="was aus den Adressen eines Falls wurde")
    p.add_argument("fall")
    cli_common.add_common(p, json=False)
    return parser


def _command(argv) -> int:
    from open_intelligence.knowledge.store import READ_OPERATIONS, KnowledgeStore
    args = _parser().parse_args(argv)
    if not args.workspace:
        print("Bitte den Arbeitsbereich nennen (--workspace).", file=sys.stderr)
        return cli_common.USAGE
    try:
        ctx = cli_common.context(args.store, args.workspace)
        cases = CaseStore(ctx)
        cases.get(args.fall)
        if args.command == "liste":
            found = attempts(cases, args.fall)
            for a in found:
                print(_printable(f"{'geholt      ' if a['ok'] else 'NICHT nutzbar'}  {a['url']}"
                                 + (f"\n              {a['text']}" if a["text"] else "")))
            return cli_common.OK if found else cli_common.NOTHING
        authority = cli_common.operator_authority(args.actor, READ_OPERATIONS)
        if args.command == "datei":
            if not (args.extern_erlauben or args.ohne_claude):
                print("Es wurde nichts gespeichert. Darf Claude den Text lesen? Das entscheidet die Bedienperson jetzt, denn für diese "
                      "Datei lässt es sich später nicht nachholen: --extern-erlauben (ja) oder --ohne-claude (nein).", file=sys.stderr)
                return cli_common.USAGE
            path = Path(args.datei)
            return _said([take_file(ctx, KnowledgeStore(ctx, authority), args.fall, path.read_bytes(), path.name,
                                    address=args.adresse, law=args.gesetz, allow_external=args.extern_erlauben,
                                    actor=args.actor.strip())])
        lines = [*args.adressen, *(Path(args.liste).read_text(encoding="utf-8").splitlines() if args.liste else ())]
        wanted = order(args.fall, lines, private=args.privat, role=args.rolle)
        if args.freigabe is None:
            print(f"{len(wanted.urls)} Adresse(n) für den Fall {args.fall}. Noch wurde nichts geholt.")
            for number, entry in enumerate(shown(ctx, wanted)):
                print(f"  {entry['url']}\n      " + (f"bleibt privat, {entry['privat']}" if entry["privat"] else "öffentlicher Bereich")
                      + ("; enthält Angaben hinter dem Fragezeichen" if entry["angaben"] else "")
                      + (f"; bisheriges Recht: {wanted.laws[number]}" if wanted.laws else ""))
            print(f"Freigabe für genau diese Liste: --freigabe {wanted.approval(ctx.scope)}")
            return cli_common.OK
        results = collect(ctx, cli_common.context(args.store, None), KnowledgeStore(ctx, authority), wanted,
                          approval=args.freigabe, actor=args.actor.strip(),
                          progress=lambda step, done, total: print(f"{done}/{total} {step}", file=sys.stderr))
    except ImportRefused as error:
        from open_intelligence.redaktion.sources import REFUSED
        print(_printable(REFUSED.get(error.code, str(error))), file=sys.stderr)
        return cli_common.USAGE
    except (ValueError, StoreError, ScopeError, OSError) as error:
        print(_printable(str(error)), file=sys.stderr)
        return cli_common.USAGE
    return _said(results)


def _said(results: list[Result]) -> int:
    for r in results:
        print(_printable(f"{'geholt      ' if r.ok else 'NICHT nutzbar' if r.sha256 else 'NICHT geholt'}  {r.url}"
                         + "".join(f"\n              {line}" for line in (r.problem, *r.notes) if line)
                         + (f"\n              {r.sha256[:12]}, " + (f"privat ({r.private})" if r.private else "öffentlicher Bereich")
                            if r.sha256 else "")))
    good = sum(r.ok for r in results)
    return cli_common.OK if good == len(results) else cli_common.PARTIAL if good else cli_common.FAILED


def main(argv=None) -> int:
    return cli_common.run(_command, argv)


if __name__ == "__main__":
    raise SystemExit(main())
