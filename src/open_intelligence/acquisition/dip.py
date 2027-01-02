"""Bundestag DIP connector (Dokumentations- und Informationssystem für Parlamentsmaterialien).

Official interface: ``https://search.dip.bundestag.de/api/v1`` (OpenAPI 1.5,
``/api/v1/openapi.yaml``). Verified properties used here:

- Every request needs an API key, sent as ``Authorization: ApiKey <key>``. The key
  comes from ``DIP_API_KEY``; it is never logged, stored or put into a URL.
- ``f.titel`` searches titles only (repeatable, OR); ``f.datum.start/end`` filter
  by document date, ``f.aktualisiert.start`` by last update (incremental runs).
  The API offers no full-text search.
- Lists return at most 100 entities (full-text resources about 10) and a
  ``cursor``; a follow-up repeats all parameters plus the cursor until the cursor
  stops changing. Results are sorted by date and id, descending.
- Information sheet: not more than 25 concurrent requests; the connector sends
  one request at a time with a pause between requests.
- Terms: cite as "Deutscher Bundestag/Bundesrat – DIP" with document type and
  number; PDF documents are official works and must not be altered.

Stored per document: the metadata response (``/drucksache/{id}``), the full-text
response (``/drucksache-text/{id}``) when DIP has text, and the official PDF from
``dserver.bundestag.de``. The same applies to plenary protocols.
"""

from __future__ import annotations

from dataclasses import dataclass
import os
import urllib.parse

from open_intelligence.acquisition.collect import Discovered, Part, json_body
from open_intelligence.acquisition.common import InvalidResponse
from open_intelligence.acquisition.http import Fetched, Fetcher, FetchPolicy

PROVIDER = "dip"
API = "https://search.dip.bundestag.de/api/v1/"
HOSTS = frozenset({"search.dip.bundestag.de", "dserver.bundestag.de"})
TERMS = ("Deutscher Bundestag/Bundesrat – DIP (search.dip.bundestag.de). Cite as \"Deutscher Bundestag/"
         "Bundesrat – DIP\" with document type and number (e.g. BT-Drs. 20/1234). API data may be reused "
         "with attribution and marked changes; PDF documents are official works and must not be altered. "
         "DIP accepts no liability for the accuracy of the data.")
KINDS = {"drucksache": "Drucksache", "plenarprotokoll": "Plenarprotokoll"}
MAX_PAGES = 20
MAX_PROCEDURES = 20  # procedures (Vorgänge) checked per search for linked documents


def policy(max_bytes: int = 64 * 1024 * 1024) -> FetchPolicy:
    return FetchPolicy(allowed_hosts=HOSTS, max_bytes=max_bytes, timeout=60, max_retries=3,
                       min_interval=1.0, backoff=5, max_backoff=60)


def api_key(value: str | None = None) -> str:
    key = (value if value is not None else os.environ.get("DIP_API_KEY", "")).strip()
    if not key or len(key) > 200 or any(c.isspace() for c in key):
        raise ValueError("the DIP API requires an API key: set DIP_API_KEY (see "
                         "https://dip.bundestag.de/über-dip/hilfe/api)")
    return key


@dataclass(frozen=True)
class SearchStats:
    endpoint: str
    params: tuple
    num_found: int
    pages: int
    taken: int


class DIPConnector:
    provider = PROVIDER
    terms = TERMS

    def __init__(self, fetcher: Fetcher, key: str):
        self.fetcher = fetcher
        self._headers = {"Authorization": "ApiKey " + api_key(key), "Accept": "application/json"}
        self.stats: list[SearchStats] = []

    # -- requests ------------------------------------------------------------
    def _get(self, url: str) -> Fetched:
        headers = self._headers if url.startswith(API) else {}
        return self.fetcher.get(url, headers=headers)

    def fetch(self, part: Part) -> Fetched:
        return self._get(part.url)

    def _list(self, endpoint: str, params: list[tuple[str, str]], limit: int) -> list[dict]:
        """Follow the cursor until it stops changing, ``limit`` entities or MAX_PAGES pages."""
        found, cursor, pages, total = [], None, 0, 0
        while pages < MAX_PAGES:
            query = params + ([("cursor", cursor)] if cursor else [])
            data = json_body(self._get(API + endpoint + "?" + urllib.parse.urlencode(query)), f"DIP {endpoint}")
            if not isinstance(data, dict) or not isinstance(data.get("documents"), list) \
                    or not isinstance(data.get("numFound"), int):
                raise InvalidResponse(f"DIP {endpoint}: response lacks documents/numFound")
            pages, total = pages + 1, data["numFound"]
            found.extend(d for d in data["documents"] if isinstance(d, dict) and str(d.get("id", "")).isdigit())
            nxt = data.get("cursor")
            if len(found) >= limit or not data["documents"] or not nxt or nxt == cursor:
                break
            cursor = nxt
        self.stats.append(SearchStats(endpoint, tuple(params), total, pages, min(len(found), limit)))
        return found[:limit]

    # -- discovery -----------------------------------------------------------
    def search(self, terms: list[str], *, date_from: str | None = None, date_to: str | None = None,
               updated_since: str | None = None, periods: tuple[int, ...] = (), doc_types: tuple[str, ...] = (),
               procedures: bool = True, max_results: int = 30, procedure_documents: int = 10,
               pdf: bool = True) -> list[Discovered]:
        """Up to ``max_results`` Drucksachen whose title contains any term, plus up to
        ``procedure_documents`` further documents linked to procedures (Vorgänge) whose title
        contains a term. The two budgets are independent; results are de-duplicated."""
        terms = [t.strip().strip('"') for t in terms if t.strip().strip('"')]
        if not terms or any(len(t) > 200 for t in terms):
            raise ValueError("give 1-200 character search terms")
        common = [("f.titel", t) for t in terms]
        common += [(k, v) for k, v in (("f.datum.start", date_from), ("f.datum.end", date_to),
                                       ("f.aktualisiert.start", updated_since)) if v]
        common += [("f.wahlperiode", str(p)) for p in periods]
        documents = self._list("drucksache", common + [("f.drucksachetyp", t) for t in doc_types], max_results)
        items = {("drucksache", str(d["id"])): self.discovered("drucksache", d, terms, pdf=pdf,
                                                               found_by="title search (f.titel)")
                 for d in documents}
        direct = sorted(items.values(), key=lambda i: (i.dates.get("document_date") or "", i.record_id), reverse=True)
        linked: dict = {}
        if procedures and procedure_documents > 0:
            checked = 0
            for vorgang in self._list("vorgang", common, MAX_PROCEDURES):
                checked += 1
                positions = self._list("vorgangsposition", [("f.vorgang", str(vorgang["id"]))], 100)
                wanted = {}
                for position in positions:
                    fundstelle = position.get("fundstelle") or {}
                    kind = {"Drucksache": "drucksache", "Plenarprotokoll": "plenarprotokoll"}.get(
                        fundstelle.get("dokumentart"))
                    key = (kind, str(fundstelle.get("id", "")))
                    if kind and key[1].isdigit() and key not in items and key not in linked \
                            and key[1] not in wanted.get(kind, []):
                        wanted.setdefault(kind, []).append(key[1])
                for kind, ids in wanted.items():
                    for chunk in range(0, len(ids), 50):
                        batch = [("f.id", i) for i in ids[chunk:chunk + 50]]
                        for d in self._list(kind, batch, len(batch)):
                            if date_from and str(d.get("datum", "")) < date_from or \
                                    date_to and str(d.get("datum", "")) > date_to:
                                continue
                            if len(linked) < procedure_documents:
                                linked.setdefault((kind, str(d["id"])), self.discovered(
                                    kind, d, terms, pdf=pdf,
                                    found_by=f"linked to procedure {vorgang['id']} ({vorgang.get('titel', '')[:120]})"))
                if len(linked) >= procedure_documents:
                    break
            self.stats.append(SearchStats(f"procedure expansion ({checked} procedures checked)", (),
                                          len(linked), 0, len(linked)))
        ordered = sorted(linked.values(), key=lambda i: (i.dates.get("document_date") or "", i.record_id),
                         reverse=True)
        return direct[:max_results] + ordered

    def by_number(self, number: str, *, kind: str = "drucksache", pdf: bool = True) -> list[Discovered]:
        """Exact lookup by document number, e.g. ``20/1234``."""
        if kind not in KINDS or not number.strip() or len(number) > 40:
            raise ValueError("give a document number such as 20/1234")
        return [self.discovered(kind, d, [], pdf=pdf, found_by="document number lookup")
                for d in self._list(kind, [("f.dokumentnummer", number.strip())], 10)]

    def procedure(self, procedure_id: str, *, pdf_kinds: tuple[str, ...] = ("drucksache",)
                  ) -> tuple[dict, list[tuple[dict, Discovered]]]:
        """A procedure (Vorgang) and every document its positions (Vorgangspositionen) cite,
        in the order of the positions. Returns (procedure, [(position, discovered)]);
        a document cited by several positions appears once, with its first position."""
        procedure_id = str(procedure_id).strip()
        if not procedure_id.isdigit() or len(procedure_id) > 12:
            raise ValueError("a DIP procedure id is a number such as 334922")
        procedure = json_body(self._get(f"{API}vorgang/{procedure_id}"), "DIP vorgang")
        if not isinstance(procedure, dict) or str(procedure.get("id")) != procedure_id:
            raise InvalidResponse(f"DIP vorgang: response does not describe procedure {procedure_id}")
        positions = sorted(self._list("vorgangsposition", [("f.vorgang", procedure_id)], 500),
                           key=lambda p: (str(p.get("datum") or ""), str(p.get("id"))))
        wanted: dict[tuple[str, str], dict] = {}
        for position in positions:
            fundstelle = position.get("fundstelle") or {}
            kind = {"Drucksache": "drucksache", "Plenarprotokoll": "plenarprotokoll"}.get(fundstelle.get("dokumentart"))
            key = (kind, str(fundstelle.get("id", "")))
            if kind and key[1].isdigit():
                wanted.setdefault(key, position)
        documents: dict[tuple[str, str], dict] = {}
        for kind in ("drucksache", "plenarprotokoll"):
            ids = [doc_id for k, doc_id in wanted if k == kind]
            for chunk in range(0, len(ids), 50):
                batch = [("f.id", i) for i in ids[chunk:chunk + 50]]
                documents.update({(kind, str(d["id"])): d for d in self._list(kind, batch, len(batch))})
        found = []
        for key, position in wanted.items():
            if key in documents:
                item = self.discovered(key[0], documents[key], [], pdf=key[0] in pdf_kinds,
                                       found_by=f"procedure {procedure_id}: {position.get('vorgangsposition')}")
                found.append((position, item))
        return procedure, found

    def bills(self, period: int) -> tuple[list[dict], int]:
        """(the bills (Gesetzgebung) of a term of the Bundestag as DIP describes them, how many it says there are)."""
        found = self._list("vorgang", [("f.vorgangstyp", "Gesetzgebung"), ("f.wahlperiode", str(period))], MAX_PAGES * 100)
        return found, self.stats[-1].num_found

    def discovered(self, kind: str, d: dict, terms: list[str], *, pdf: bool, found_by: str) -> Discovered:
        doc_id = str(d["id"])
        fundstelle = d.get("fundstelle") if isinstance(d.get("fundstelle"), dict) else {}
        number, period = d.get("dokumentnummer"), d.get("wahlperiode")
        version = d.get("aktualisiert")
        title = " ".join(str(d.get("titel") or "").split())  # DIP titles may contain line breaks
        pdf_url = fundstelle.get("pdf_url")
        parts = [Part(kind, f"{API}{kind}/{doc_id}", version, description=f"DIP {kind} metadata"),
                 Part(f"{kind}-text", f"{API}{kind}-text/{doc_id}", version, optional=True,
                      description="DIP full text", metadata={"expects_text": True})]
        if pdf and isinstance(pdf_url, str) and pdf_url.startswith("https://dserver.bundestag.de/"):
            parts.append(Part(f"{kind}-pdf", pdf_url, d.get("pdf_hash") or version, optional=True,
                              description="official PDF",
                              metadata={"pdf_md5_reported_by_dip": d.get("pdf_hash")}))
        metadata = {"dip_id": doc_id, "document_kind": KINDS[kind], "document_type": d.get("drucksachetyp") or kind,
                    "document_number": number, "parliamentary_term": period, "publisher": d.get("herausgeber"),
                    "authors": [u.get("titel") for u in d.get("urheber") or [] if isinstance(u, dict)][:10],
                    "procedures": [{"id": v.get("id"), "title": v.get("titel"), "type": v.get("vorgangstyp")}
                                   for v in d.get("vorgangsbezug") or [] if isinstance(v, dict)][:4],
                    "found_by": found_by, "search_terms": terms,
                    "pdf_url": pdf_url, "api_url": f"{API}{kind}/{doc_id}"}
        dates = {"document_date": d.get("datum"), "distribution_date": fundstelle.get("verteildatum"),
                 "record_updated": version}
        label = ("BT-Drs. " if d.get("herausgeber") == "BT" else "BR-Drs. ") if kind == "drucksache" else "PlPr. "
        return Discovered(PROVIDER, doc_id, title or f"{label}{number}", pdf_url or f"{API}{kind}/{doc_id}",
                          {k: v for k, v in dates.items() if v}, tuple(parts),
                          {k: v for k, v in metadata.items() if v not in (None, [], "")})

    # -- text for keyword matching ------------------------------------------
    def text(self, part: Part, content: bytes, content_type: str | None) -> str | None:
        if part.record_kind.endswith("-text"):
            data = json_body(content, "DIP full text")
            text = data.get("text") if isinstance(data, dict) else None
            return text if isinstance(text, str) and text.strip() else None
        return None

    def extra_parts(self, part, fetched):
        return []


def describe_stats(stats: list[SearchStats]) -> list[str]:
    lines = []
    for s in stats:
        if s.endpoint.startswith("procedure expansion"):
            lines.append(f"{s.endpoint}: {s.taken} additional document(s) linked to matching procedures")
            continue
        shown = ", ".join(f"{k}={v}" for k, v in s.params)
        lines.append(f"{s.endpoint}?{shown}: {s.num_found} found, {s.taken} taken, {s.pages} page(s)")
    return lines
