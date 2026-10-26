"""U.S. Lobbying Disclosure Act (LDA) connector: official REST API at lda.gov.

Verified against the official OpenAPI document (``https://lda.gov/api/openapi/v1/?format=openapi-json``,
"Lobbying Disclosure 1.0.0") and the Terms of Service (https://lda.gov/api/tos/):

- Base ``https://lda.gov/api/v1/`` (the former lda.senate.gov API was sunset on 31 July 2026).
- Anonymous use is allowed; an optional key from ``LDA_API_KEY`` is sent as
  ``Authorization: Token <key>``. Throttling: 15 requests/minute anonymous,
  120/minute with a key; HTTP 429 carries ``Retry-After``. Original HTML/PDF
  documents (``/filings/public/.../print/``) do not count towards the limit.
- Resources: ``filings`` (LD-1 registrations and LD-2 quarterly reports),
  ``contributions`` (LD-203), ``registrants``, ``clients``, ``lobbyists``,
  ``constants/...``. Lists are paginated (``page``, ``page_size`` up to 25,
  ``next``/``previous`` links).
- Terms: cite the retrieval date and state that "Senate Office of Public Records
  cannot vouch for the data or analyses derived from these data after the data
  have been retrieved from LDA.gov."

Filing types ending in ``A`` or containing ``@`` are amendments; ``T`` marks a
termination (official list: ``/constants/filing/filingtypes/``). Amendments are
separate filings with their own ``filing_uuid``; nothing is merged.
"""

from __future__ import annotations

import os
import urllib.parse

from open_intelligence.acquisition.collect import Discovered, Part, json_body
from open_intelligence.acquisition.common import InvalidResponse
from open_intelligence.acquisition.http import Fetched, Fetcher, FetchPolicy

PROVIDER = "lda"
HOST = "lda.gov"
API = f"https://{HOST}/api/v1/"
TERMS = ("U.S. Senate Office of Public Records, Lobbying Disclosure Act data via the LDA.gov REST API. Cite the "
         "retrieval date. \"Senate Office of Public Records cannot vouch for the data or analyses derived from "
         "these data after the data have been retrieved from LDA.gov.\" Filings are as reported by registrants.")
NAME_FILTERS = {"registrants": "registrant_name", "clients": "client_name", "lobbyists": "lobbyist_name"}
FILING_FILTERS = ("filing_year", "filing_period", "filing_type", "registrant_name", "client_name", "lobbyist_name",
                  "filing_dt_posted_after", "filing_dt_posted_before")
CONTRIBUTION_FILTERS = ("filing_year", "filing_period", "filing_type", "registrant_name", "lobbyist_name",
                        "contribution_payee", "contribution_honoree", "contribution_contributor")
PERIODS = ("first_quarter", "second_quarter", "third_quarter", "fourth_quarter", "mid_year", "year_end")
PAGE_SIZE = 25
MAX_PAGES = 20


def policy(with_key: bool, max_bytes: int = 32 * 1024 * 1024) -> FetchPolicy:
    # 15/min anonymous -> one request every 4.1 s; 120/min with a key -> every 0.55 s.
    return FetchPolicy(allowed_hosts=frozenset({HOST}), max_bytes=max_bytes, timeout=60, max_retries=3,
                       min_interval=0.55 if with_key else 4.1, backoff=10, max_backoff=60)


def api_key(value: str | None = None) -> str | None:
    key = (value if value is not None else os.environ.get("LDA_API_KEY", "")).strip()
    if key and (len(key) > 200 or any(c.isspace() for c in key)):
        raise ValueError("LDA_API_KEY is malformed")
    return key or None


def filing_flags(filing_type: str | None, display: str | None) -> dict:
    """Amendment / termination / no-activity flags from the official filing type (code and label)."""
    code, label = filing_type or "", display or ""
    return {"amendment": "Amendment" in label or code[1:2] == "A" or "@" in code,
            "termination": "Termination" in label or code[1:2] == "T" or "@" in code,
            "no_activity": "No Activity" in label}


class LDAConnector:
    provider = PROVIDER
    terms = TERMS

    def __init__(self, fetcher: Fetcher, key: str | None = None):
        self.fetcher = fetcher
        self._headers = {"Accept": "application/json", "User-Agent": "OpenIntelligence/0.1 (+https://github.com/many4one/open-intelligence)",
                         **({"Authorization": "Token " + key} if key else {})}
        self.stats: list[str] = []

    def fetch(self, part: Part) -> Fetched:
        headers = self._headers if part.url.startswith(API) else {"User-Agent": "OpenIntelligence/0.1 (+https://github.com/many4one/open-intelligence)"}
        return self.fetcher.get(part.url, headers=headers)

    def _list(self, resource: str, params: dict, limit: int) -> list[dict]:
        if not params:
            raise ValueError("give at least one filter (the API requires one when paginating)")
        url = API + f"{resource}/?" + urllib.parse.urlencode({**params, "page_size": min(PAGE_SIZE, limit)})
        found, pages, total = [], 0, 0
        while url and len(found) < limit and pages < MAX_PAGES:
            data = json_body(self.fetcher.get(url, headers=self._headers), f"LDA {resource}")
            if not isinstance(data, dict) or not isinstance(data.get("results"), list):
                raise InvalidResponse(f"LDA {resource}: response lacks 'results'")
            pages, total = pages + 1, data.get("count") if isinstance(data.get("count"), int) else total
            found.extend(r for r in data["results"] if isinstance(r, dict))
            nxt = data.get("next")
            url = nxt if isinstance(nxt, str) and nxt.startswith(API + f"{resource}/") else None
        shown = ", ".join(f"{k}={v}" for k, v in params.items())
        self.stats.append(f"{resource}?{shown}: {total} found, {min(len(found), limit)} taken, {pages} page(s)")
        return found[:limit]

    # -- search ----------------------------------------------------------------
    def search(self, kind: str, name: str, *, limit: int = 20) -> list[dict]:
        """Registrants, clients or lobbyists whose name contains ``name``."""
        if kind not in NAME_FILTERS:
            raise ValueError(f"kinds: {', '.join(NAME_FILTERS)}")
        if not name or len(name) > 200:
            raise ValueError("give a 1-200 character name")
        return self._list(kind, {NAME_FILTERS[kind]: name}, limit)

    def filings(self, filters: dict, *, limit: int = 10) -> list[Discovered]:
        unknown = set(filters) - set(FILING_FILTERS)
        if unknown:
            raise ValueError(f"unsupported filing filters: {sorted(unknown)}")
        return [self.discovered_filing(f) for f in self._list("filings", {k: v for k, v in filters.items() if v}, limit)
                if f.get("filing_uuid")]

    def contributions(self, filters: dict, *, limit: int = 10) -> list[Discovered]:
        unknown = set(filters) - set(CONTRIBUTION_FILTERS)
        if unknown:
            raise ValueError(f"unsupported contribution filters: {sorted(unknown)}")
        return [self.discovered_filing(c, kind="contribution")
                for c in self._list("contributions", {k: v for k, v in filters.items() if v}, limit)
                if c.get("filing_uuid")]

    def filing(self, uuid: str, *, kind: str = "filing") -> Discovered:
        """One filing (LD-1/LD-2) or contribution report (LD-203) by its filing UUID."""
        uuid = (uuid or "").strip().lower()
        if len(uuid) != 36 or any(c not in "0123456789abcdef-" for c in uuid):
            raise ValueError("a filing id is a UUID such as c49c5c2b-0cf8-4252-a2fc-f9d4b626b0e6")
        resource = "filings" if kind == "filing" else "contributions"
        data = json_body(self.fetcher.get(f"{API}{resource}/{uuid}/", headers=self._headers), f"LDA {kind}")
        if not isinstance(data, dict) or data.get("filing_uuid") != uuid:
            raise InvalidResponse(f"LDA {kind}: response does not describe {uuid}")
        return self.discovered_filing(data, kind=kind)

    def discovered_filing(self, f: dict, *, kind: str = "filing") -> Discovered:
        uuid = str(f["filing_uuid"])
        resource = "filings" if kind == "filing" else "contributions"
        posted = f.get("dt_posted")
        document = f.get("filing_document_url")
        parts = [Part(f"lda-{kind}", f"{API}{resource}/{uuid}/", posted, description=f"LDA {kind} record")]
        if isinstance(document, str) and document.startswith(f"https://{HOST}/filings/public/"):
            parts.append(Part(f"lda-{kind}-document", document, posted, optional=True,
                              description="filed document (official print view)"))
        registrant = f.get("registrant") if isinstance(f.get("registrant"), dict) else {}
        client = f.get("client") if isinstance(f.get("client"), dict) else {}
        lobbyist = f.get("lobbyist") if isinstance(f.get("lobbyist"), dict) else {}
        form = "LD-203" if kind == "contribution" else ("LD-1" if f.get("filing_type") in ("RR", "RA") else "LD-2")
        metadata = {"form": form, "filing_uuid": uuid, "filing_type": f.get("filing_type"),
                    "filing_type_display": f.get("filing_type_display"), "filing_year": f.get("filing_year"),
                    "filing_period": f.get("filing_period"), **filing_flags(f.get("filing_type"),
                                                                             f.get("filing_type_display")),
                    "income": f.get("income"), "expenses": f.get("expenses"),
                    "registrant": {"id": registrant.get("id"), "name": registrant.get("name"),
                                   "dt_updated": registrant.get("dt_updated")} if registrant else None,
                    "client": {"id": client.get("id"), "name": client.get("name")} if client else None,
                    "lobbyist": " ".join(x for x in (lobbyist.get("first_name"), lobbyist.get("last_name")) if x)
                    or None, "contribution_items": len(f.get("contribution_items") or []) if kind == "contribution"
                    else None, "api_url": f"{API}{resource}/{uuid}/"}
        title = " – ".join(x for x in (f"{form} {f.get('filing_type_display') or f.get('filing_type') or ''}".strip(),
                                       str(f.get("filing_year") or ""), registrant.get("name"),
                                       client.get("name")) if x)
        dates = {"posted": posted, "termination_date": f.get("termination_date")}
        return Discovered(PROVIDER, uuid, title, document or f"{API}{resource}/{uuid}/",
                          {k: v for k, v in dates.items() if v}, tuple(parts),
                          {k: v for k, v in metadata.items() if v not in (None, "", [])})

    def discovered_party(self, kind: str, record: dict) -> Discovered:
        """A registrant or client record (separate record types; no identity merging)."""
        if kind not in ("registrants", "clients", "lobbyists"):
            raise ValueError("party kinds: registrants, clients, lobbyists")
        record_id = str(record.get("id"))
        url = f"{API}{kind}/{record_id}/"
        version = record.get("dt_updated")  # registrants carry dt_updated; clients/lobbyists have no marker
        return Discovered(PROVIDER, f"{kind}/{record_id}", str(record.get("name") or record_id), url,
                          {k: v for k, v in {"updated": version, "effective_date": record.get("effective_date")}.items()
                           if v},
                          (Part(f"lda-{kind[:-1]}", url, version, description=f"LDA {kind[:-1]} record"),),
                          {"kind": kind[:-1], "lda_id": record_id, "name": record.get("name")})

    def text(self, part, content, content_type):
        return None

    def extra_parts(self, part, fetched):
        if part.url.startswith(API):
            try:
                json_body(fetched, f"LDA {part.record_kind}")  # stored either way; a non-JSON answer is reported
            except InvalidResponse as error:
                raise ValueError(str(error)) from None
        return []
