"""FragDenStaat: earlier freedom-of-information requests, read through the official public API.

    python -m open_intelligence.acquisition.fragdenstaat suche "Kraftwerksstrategie EnBW" [--seit 2026-01-01]
    python -m open_intelligence.acquisition.fragdenstaat anfrage 368363

Reads only: nothing is stored, nothing is sent except the search words and filters or the request asked for, and no
request to an authority can be made here. A document found is kept with ``originals import --public-url`` like any other downloaded file.

Written against the published source code of the platform (github.com/okfde/froide: ``FoiRequestViewSet``,
``FoiRequestFilterSet``, ``FoiRequestDetailSerializer``, ``CustomLimitOffsetPagination``), read on 2026-12-30 and tried against the live service the same day:

- ``/api/v1/request/search/``: ``q``, ``publicbody`` (slug), ``first_after`` (date of the first message),
  ``limit`` (at most 50) and ``offset``; answers ``meta.total_count`` and ``objects``.
- ``/api/v1/request/<id>/``: one request with ``messages`` and their ``attachments``. ``/api/v1/request/?slug=``
  finds the request behind a page address.
- Public requests need no login.

What the page says is the requester's and the authority's own wording, not a checked fact. The fields with
the requester's name and user number are left out. A name written in a text (a salutation, a signature) can still
appear: texts are passed on as published, apart from control characters.
"""

from __future__ import annotations

import argparse
from datetime import date
import json
import re
import sys
import unicodedata
import urllib.parse

from open_intelligence.acquisition.collect import json_body
from open_intelligence.acquisition.common import InvalidResponse
from open_intelligence.acquisition.http import FailureKind, FetchError, Fetcher, FetchPolicy
from open_intelligence.cli_common import FAILED, NOTHING, OK, PARTIAL, USAGE

HOST = "fragdenstaat.de"
SITE = f"https://{HOST}"
API = f"{SITE}/api/v1/request/"
HEADERS = {"Accept": "application/json", "User-Agent": "OpenIntelligence/0.1"}   # no address or account of the user
PAGE_SIZE = 50
MAX_RESULTS = 200

# A test substitutes a transport here, as in ``acquisition.cli``.
TRANSPORT = None


def policy() -> FetchPolicy:
    return FetchPolicy(allowed_hosts=frozenset({HOST}), max_bytes=16 * 1024 * 1024, timeout=30, max_retries=1,
                       min_interval=2.0, backoff=5)


def _text(value) -> str:
    return value.strip() if isinstance(value, str) else ""


def _printable(text: str) -> str:
    """Text of others without control characters; line breaks, tabs and every kind of space stay."""
    text = re.sub("\r\n|[\r\v\f\x85\u2028\u2029]", "\n", text)
    return "".join(c for c in text if c in "\n\t" or c.isprintable() or unicodedata.category(c) == "Zs")


def _line(value) -> str:
    """A title or a name on one line, so that it cannot look like another line of the output."""
    return " ".join(_printable(_text(value)).split("\n"))


def _on_site(value) -> str:
    """An address on FragDenStaat, or nothing."""
    address = _text(value)
    return address if re.fullmatch(re.escape(SITE) + r"/[^\s\\]*", address) else ""


def _summary(record) -> dict:
    """The fields of a request that are shown; never the requester."""
    if not isinstance(record, dict) or not isinstance(record.get("id"), int):
        raise InvalidResponse("FragDenStaat: a request without a number")
    body = record.get("public_body") if isinstance(record.get("public_body"), dict) else {}
    # ``url`` is a path on the site. Anything else is not followed or shown; the short address always works.
    path = _text(record.get("url"))
    page = SITE + path if re.fullmatch(r"/[^/\s\\][^\s\\]*", path) else f"{SITE}/a/{record['id']}/"
    return {"id": record["id"], "titel": _line(record.get("title")), "behoerde": _line(body.get("name")),
            "gestellt": _text(record.get("created_at"))[:10],
            "letzte_nachricht": _text(record.get("last_message"))[:10],
            "stand": _line(record.get("readable_status")) or _line(record.get("status")),
            "ablehnungsgrund": _line(record.get("refusal_reason")), "seite": page,
            "beschreibung": _text(record.get("description"))}


def _message(record) -> dict:
    if not isinstance(record, dict) or not isinstance(record.get("attachments"), list) \
            or not isinstance(record.get("is_response"), bool):
        raise InvalidResponse("FragDenStaat: a message in an unexpected form")
    attachments = [a for a in record["attachments"] if isinstance(a, dict)]
    public = [a for a in attachments if a.get("approved") is True]
    hidden = record.get("content_hidden") is True
    return {"datum": _text(record.get("timestamp"))[:10],
            "von": "Behörde" if record["is_response"] else "Antragstellende Person",
            "betreff": _line(record.get("subject")), "text": "" if hidden else _text(record.get("content")),
            "text_verborgen": hidden,
            "anhaenge": [{"name": _line(a.get("name")), "art": _line(a.get("filetype")),
                          "seite": _on_site(a.get("site_url"))} for a in public],
            "anhaenge_nicht_oeffentlich": len(record["attachments"]) - len(public)}


class FragDenStaat:
    def __init__(self, fetcher: Fetcher):
        self.fetcher = fetcher

    def _get(self, path: str, params: dict | None = None):
        url = API + path + ("?" + urllib.parse.urlencode(params) if params else "")
        return json_body(self.fetcher.get(url, headers=HEADERS), "FragDenStaat")

    def _page(self, path: str, params: dict) -> tuple[list, int]:
        data = self._get(path, params)
        meta = data.get("meta") if isinstance(data, dict) else None
        if not isinstance(meta, dict) or not isinstance(meta.get("total_count"), int) \
                or not isinstance(data.get("objects"), list):
            raise InvalidResponse("FragDenStaat: the answer lacks 'meta' or 'objects'")
        return data["objects"], meta["total_count"]

    def search(self, words: str, *, authority: str | None = None, asked_from: date | None = None,
               limit: int = 20) -> tuple[list[dict], int]:
        """Public requests matching ``words``, best match first, and how many there are in all.

        Fewer than ``min(limit, total)`` means that the service did not deliver the rest."""
        words = words.strip()
        if not words or len(words) > 200:
            raise ValueError("Suchwörter: 1 bis 200 Zeichen")
        if not 1 <= limit <= MAX_RESULTS:
            raise ValueError(f"Anzahl: 1 bis {MAX_RESULTS}")
        params = {"q": words, **({"publicbody": authority} if authority else {}),
                  **({"first_after": asked_from.isoformat()} if asked_from else {})}
        found, total, offset = {}, 0, 0
        while len(found) < limit:
            objects, total = self._page("search/", {**params, "limit": min(PAGE_SIZE, limit - len(found)),
                                                    "offset": offset})
            before = len(found)
            for entry in map(_summary, objects):
                found.setdefault(entry["id"], entry)
            offset += len(objects)   # the service may send fewer than asked for
            if len(found) == before or offset >= total:
                break
        return list(found.values())[:limit], total

    def request(self, reference: str) -> dict:
        """One request with its messages, by number or by the address of its page."""
        number = self._number(reference.strip())
        data = self._get(f"{number}/")
        if not isinstance(data, dict) or data.get("id") != number:
            raise InvalidResponse(f"FragDenStaat: the answer does not describe request {number}")
        if not isinstance(data.get("messages"), list):
            raise InvalidResponse(f"FragDenStaat: request {number} came without its messages")
        return {**_summary(data), "nachrichten": [_message(m) for m in data["messages"]]}

    def _number(self, reference: str) -> int:
        if re.fullmatch(r"[0-9]{1,10}", reference):
            return int(reference)
        url = urllib.parse.urlsplit(reference)
        if url.scheme != "https" or url.netloc != HOST:
            raise ValueError("Gib die Nummer einer Anfrage oder ihre Adresse auf https://fragdenstaat.de an")
        if short := re.fullmatch(r"/a/([0-9]{1,10})/?", url.path):
            return int(short.group(1))
        page = re.fullmatch(r"(?:/en)?/(?:anfrage|request)/([a-z0-9_-]+)(?:/.*)?", url.path)
        if page is None:
            raise ValueError("Diese Adresse ist keine einzelne Anfrage")
        objects, _ = self._page("", {"slug": page.group(1), "limit": 2})
        if len(objects) != 1:
            raise LookupError("FragDenStaat: nicht gefunden oder nicht öffentlich")
        return _summary(objects[0])["id"]


def _head(entry: dict) -> str:
    lines = [f"{entry['titel'] or 'ohne Titel'}  (Nr. {entry['id']})",
             f"  an: {entry['behoerde'] or 'nicht angegeben'}",
             f"  gestellt: {entry['gestellt'] or '?'}, letzte Nachricht: {entry['letzte_nachricht'] or '?'}",
             f"  Stand: {entry['stand'] or 'nicht angegeben'}"]
    if entry["ablehnungsgrund"]:
        lines.append(f"  Ablehnungsgrund: {entry['ablehnungsgrund']}")
    return "\n".join([*lines, f"  {entry['seite']}"])


def _failure(error: FetchError) -> str:
    if error.kind is FailureKind.NOT_FOUND:
        return "FragDenStaat: nicht gefunden oder nicht öffentlich"
    if error.kind is FailureKind.FORBIDDEN:
        return f"FragDenStaat verweigert den Zugriff ({error.detail})"
    if error.kind is FailureKind.RATE_LIMITED:
        return f"FragDenStaat bittet um eine Pause ({error.detail})"
    if error.kind is FailureKind.UNAVAILABLE:
        return (f"FragDenStaat ist von hier aus nicht erreichbar ({error.detail}). Das sagt nichts darüber, ob es "
                "Anfragen gibt.")
    return f"FragDenStaat: Abruf fehlgeschlagen ({error.kind.value}: {error.detail})"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m open_intelligence.acquisition.fragdenstaat",
                                     description="Frühere Anfragen auf FragDenStaat suchen und lesen. Speichert nichts.")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("suche", help="öffentliche Anfragen nach Wörtern suchen")
    p.add_argument("woerter")
    p.add_argument("--behoerde", metavar="KURZNAME", help="Kurzname der Behörde aus ihrer Adresse auf FragDenStaat")
    p.add_argument("--seit", type=date.fromisoformat, metavar="JJJJ-MM-TT", help="nur seit diesem Tag gestellte")
    p.add_argument("--anzahl", type=int, default=20, help=f"höchstens so viele (Vorgabe 20, höchstens {MAX_RESULTS})")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("anfrage", help="eine Anfrage mit allen Nachrichten lesen")
    p.add_argument("nummer", help="Nummer oder Adresse der Anfrage")
    p.add_argument("--json", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    fetcher = Fetcher(policy()) if TRANSPORT is None else Fetcher(policy(), transport=TRANSPORT, sleep=lambda s: None)
    source = FragDenStaat(fetcher)
    try:
        if args.command == "suche":
            found, total = source.search(args.woerter, authority=args.behoerde, asked_from=args.seit, limit=args.anzahl)
            if args.json:
                print(json.dumps({"gesamt": total, "anfragen": found}, ensure_ascii=True, indent=1))
            else:
                print(_printable("\n\n".join([f"{total} Anfragen gefunden, {len(found)} gezeigt.", *map(_head, found)])))
            if len(found) < min(args.anzahl, total):
                print(f"Unvollständig: FragDenStaat meldet {total} Anfragen, geliefert wurden nur {len(found)}.",
                      file=sys.stderr)
                return PARTIAL
            return OK if found else NOTHING
        entry = source.request(args.nummer)
    except ValueError as error:
        print(error, file=sys.stderr)
        return USAGE
    except LookupError as error:
        print(error, file=sys.stderr)
        return NOTHING
    except FetchError as error:
        print(_failure(error), file=sys.stderr)
        return NOTHING if error.kind is FailureKind.NOT_FOUND else FAILED
    except InvalidResponse as error:
        print(f"Unerwartete Antwort: {error}", file=sys.stderr)
        return FAILED
    if args.json:
        print(json.dumps(entry, ensure_ascii=True, indent=1))
        return OK
    parts = [_head(entry), entry["beschreibung"]]
    for message in entry["nachrichten"]:
        text = "(Text auf FragDenStaat nicht öffentlich)" if message["text_verborgen"] else message["text"]
        files = "".join(f"\n  Anhang: {a['name']} {a['seite']}" for a in message["anhaenge"])
        if count := message["anhaenge_nicht_oeffentlich"]:
            files += f"\n  Nicht öffentliche Anhänge: {count}"
        parts.append(f"--- {message['datum']}, {message['von']}: {message['betreff']}\n{text}{files}")
    print(_printable("\n\n".join(p for p in parts if p)))
    return OK


if __name__ == "__main__":
    raise SystemExit(main())
