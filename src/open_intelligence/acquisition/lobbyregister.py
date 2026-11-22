"""German Bundestag lobbying register (Lobbyregister) connector: official API V2.

Verified against the official OpenAPI document (``/rest/v2/R2.27-de.yaml``, linked
from ``/rest/v2/swagger-ui/``; "Deutscher Bundestag - Lobbyregister 2.0.0"):

- Base ``https://api.lobbyregister.bundestag.de/rest/v2``; every request needs an
  API key, sent as ``Authorization: ApiKey <key>`` (read from
  ``LOBBYREGISTER_API_KEY``; never logged, stored or put into a URL). Keys:
  lobbyregister@bundestag.de, or the general key on the open-data page.
- ``GET /registerentries?q=...`` free-text search, paginated with ``cursor``;
  ``GET /registerentries/{registerNumber}`` (``R`` + 6 digits) the current entry;
  ``GET /registerentries/{registerNumber}/{version}`` a published version.
  ``accountDetails.registerEntryVersions`` lists all versions.
- Entries reference documents: the entry PDF (``registerEntryDetails.pdfUrl``),
  annual reports, codes of conduct and statements (``pdfUrl``).
- No rate limit and no licence are published; the open-data page states
  "© Deutscher Bundestag". The connector sends one request per second.

Every response contains ``sourceDate`` (time of the query), so two downloads of an
unchanged entry differ in bytes. Change detection therefore uses the entry's own
version number and ``lastUpdateDate``; with ``--refresh`` a new original is stored.
Entries are self-declarations of the registered interest representatives.
"""

from __future__ import annotations

import os
import re
import urllib.parse

from open_intelligence.acquisition.collect import Discovered, Part, json_body
from open_intelligence.acquisition.common import InvalidResponse
from open_intelligence.acquisition.http import Fetched, Fetcher, FetchPolicy

PROVIDER = "lobbyregister"
API = "https://api.lobbyregister.bundestag.de/rest/v2"
HOSTS = frozenset({"api.lobbyregister.bundestag.de", "www.lobbyregister.bundestag.de"})
TERMS = ("Lobbyregister des Deutschen Bundestages, API V2 (api.lobbyregister.bundestag.de), © Deutscher "
         "Bundestag. Entries are self-declarations of the registered interest representatives; no licence "
         "is published on the open-data page. Statements and expert opinions (statements.text) may contain "
         "copyrighted works; the register permits use only within the limits of copyright law.")
_NUMBER = re.compile(r"^R\d{6}$")
MAX_PAGES = 20


def policy(max_bytes: int = 64 * 1024 * 1024) -> FetchPolicy:
    # The register answers large entries slowly (14 s per entry observed on 18.11.2026).
    return FetchPolicy(allowed_hosts=HOSTS, max_bytes=max_bytes, timeout=120, max_retries=3,
                       min_interval=1.0, backoff=5, max_backoff=60)


def api_key(value: str | None = None) -> str:
    key = (value if value is not None else os.environ.get("LOBBYREGISTER_API_KEY", "")).strip()
    if not key or len(key) > 200 or any(c.isspace() for c in key):
        raise ValueError("the Lobbyregister API requires an API key: set LOBBYREGISTER_API_KEY "
                         "(lobbyregister@bundestag.de or the general key on the open-data page)")
    return key


def register_number(value: str) -> str:
    value = (value or "").strip().upper()
    if not _NUMBER.match(value):
        raise ValueError("a register number looks like R001234")
    return value


def _documents(entry: dict) -> list[dict]:
    """References to supplementary official documents in an entry (no download)."""
    found = []
    annual = entry.get("annualReports") or {}
    if isinstance(annual, dict) and annual.get("annualReportPdfUrl"):
        found.append({"kind": "annual-report", "url": annual["annualReportPdfUrl"]})
    conduct = entry.get("codeOfConduct") or {}
    if isinstance(conduct, dict) and conduct.get("codeOfConductPdfUrl"):
        found.append({"kind": "code-of-conduct", "url": conduct["codeOfConductPdfUrl"]})
    statements = (entry.get("statements") or {}).get("statements") if isinstance(entry.get("statements"), dict) else []
    for s in statements or []:
        if isinstance(s, dict) and s.get("pdfUrl"):
            found.append({"kind": "statement", "url": s["pdfUrl"], "id": s.get("statementNumber"),
                          "regulatory_project": s.get("regulatoryProjectNumber")})
    return [d for d in found if isinstance(d["url"], str)]


def _norm_number(value) -> str:
    return re.sub(r"\s+", "", str(value or ""))


def regulatory_matches(entry: dict, *, printed_matters: set[str], titles: tuple[str, ...] = (),
                       topics: tuple[str, ...] = ()) -> list[dict]:
    """Regulatory projects (Regelungsvorhaben) of an entry that refer to a law.

    Structured fields only (format-specific parsing of this register): a project matches
    ``"printed-matter"`` when one of its ``printedMatters[].printingNumber`` is in
    ``printed_matters`` (e.g. ``21/6279``), else ``"title"`` when its own title or the
    title of the referenced draft bill (Referentenentwurf) contains one of ``titles``, else
    ``"topic"`` when its title or description contains one of ``topics`` (a broader term such
    as "Altersvorsorge": the project may be about the law without naming it; a candidate a
    person confirms). The project is the interest representative's own statement of what it
    lobbies on."""
    wanted = {_norm_number(n) for n in printed_matters}
    lowered = [t.lower() for t in titles if t.strip()]
    broader = [t.lower() for t in topics if t.strip()]
    found = []
    projects = (entry.get("regulatoryProjects") or {}).get("regulatoryProjects") or []
    for project in projects if isinstance(projects, list) else []:
        if not isinstance(project, dict) or not project.get("regulatoryProjectNumber"):
            continue
        numbers = [_norm_number(m.get("printingNumber")) for m in project.get("printedMatters") or []
                   if isinstance(m, dict)]
        hit = sorted(n for n in numbers if n in wanted)
        draft = project.get("draftBill") if isinstance(project.get("draftBill"), dict) else {}
        migrated = [m.get("migratedDraftBill") for m in project.get("printedMatters") or []
                    if isinstance(m, dict) and isinstance(m.get("migratedDraftBill"), dict)]
        names = [project.get("title"), draft.get("title"), draft.get("customTitle"), *[m.get("title") for m in migrated]]
        text = " ".join(str(n) for n in names if n).lower()
        term = next((t for t in lowered if t in text), None)
        about = " ".join(str(project.get(k) or "") for k in ("title", "description")).lower()
        topic = next((t for t in broader if t in about), None)
        if hit or term:
            found.append({"number": project["regulatoryProjectNumber"], "title": project.get("title") or "",
                          "match": "printed-matter" if hit else "title",
                          "evidence": f"printedMatters {', '.join(hit)}" if hit else f"title contains '{term}'"})
        elif topic:
            found.append({"number": project["regulatoryProjectNumber"], "title": project.get("title") or "",
                          "match": "topic", "evidence": f"title or description contains '{topic}'"})
    return found


def statements_for(entry: dict, project_numbers: set[str]) -> list[tuple[int, dict]]:
    """(index in statements.statements, statement) for the statements of these projects."""
    statements = (entry.get("statements") or {}).get("statements") or []
    found = []
    for index, statement in enumerate(statements if isinstance(statements, list) else []):
        if not isinstance(statement, dict):
            continue
        own = {statement.get("regulatoryProjectNumber")} | {
            p.get("regulatoryProjectNumber") for p in statement.get("regulatoryProjects") or [] if isinstance(p, dict)}
        if own & project_numbers:
            found.append((index, statement))
    return found


def entry_name(entry: dict) -> str:
    identity = entry.get("lobbyistIdentity") if isinstance(entry.get("lobbyistIdentity"), dict) else {}
    return " ".join(str(identity.get("name") or identity.get("companyName") or " ".join(
        x for x in (identity.get("firstName") or identity.get("commonFirstName"), identity.get("lastName")) if x)
        or entry.get("registerNumber") or "").split())


class LobbyregisterConnector:
    provider = PROVIDER
    terms = TERMS

    def __init__(self, fetcher: Fetcher, key: str):
        self.fetcher = fetcher
        self._headers = {"Authorization": "ApiKey " + api_key(key), "Accept": "application/json",
                         "User-Agent": "OpenIntelligence/0.1 (+https://github.com/many4one/open-intelligence)"}
        self._prefetched: dict[str, Fetched] = {}
        self.stats: list[str] = []
        self.searches: list[dict] = []  # per search: query, found (as the register reports), taken

    def fetch(self, part: Part) -> Fetched:
        cached = self._prefetched.pop(part.url, None)
        if cached is not None:
            return cached
        headers = self._headers if part.url.startswith(API) else {"User-Agent": "OpenIntelligence/0.1 (+https://github.com/many4one/open-intelligence)"}
        return self.fetcher.get(part.url, headers=headers)

    def search(self, query: str, *, limit: int = 10) -> list[dict]:
        query = (query or "").strip()
        if not query or len(query) > 200:
            raise ValueError("give a 1-200 character search term")
        found, cursor, pages, total = [], None, 0, 0
        while pages < MAX_PAGES and len(found) < limit:
            params = {"q": query, "format": "json", **({"cursor": cursor} if cursor else {})}
            data = json_body(self.fetcher.get(f"{API}/registerentries?" + urllib.parse.urlencode(params),
                                              headers=self._headers), "Lobbyregister search")
            if not isinstance(data, dict) or not isinstance(data.get("results"), list):
                raise InvalidResponse("Lobbyregister search: response lacks 'results'")
            pages += 1
            total = data.get("totalResultCount") if isinstance(data.get("totalResultCount"), int) else total
            found.extend(r for r in data["results"] if isinstance(r, dict) and _NUMBER.match(str(r.get("registerNumber"))))
            nxt = data.get("cursor")
            if not data["results"] or not nxt or nxt == cursor:
                break
            cursor = nxt
        self.stats.append(f"registerentries?q={query}: {total} found, {min(len(found), limit)} taken, {pages} page(s)")
        self.searches.append({"query": query, "found": total, "taken": min(len(found), limit)})
        return found[:limit]

    def entry(self, number: str) -> dict:
        """Fetch the current entry (kept for the following acquisition, not fetched twice)."""
        number = register_number(number)
        url = f"{API}/registerentries/{number}"
        fetched = self.fetcher.get(url, headers=self._headers)
        data = json_body(fetched, "Lobbyregister entry")
        if not isinstance(data, dict) or data.get("registerNumber") != number:
            raise InvalidResponse(f"Lobbyregister entry: response does not describe {number}")
        self._prefetched[url] = fetched
        return data

    def discovered(self, entry: dict, *, versions: int = 0, documents: int = 0, pdf: bool = False) -> list[Discovered]:
        """The current entry, up to ``versions`` earlier published versions and up to ``documents``
        referenced supplementary documents, each as its own document."""
        number = register_number(entry.get("registerNumber"))
        details = entry.get("registerEntryDetails") if isinstance(entry.get("registerEntryDetails"), dict) else {}
        account = entry.get("accountDetails") if isinstance(entry.get("accountDetails"), dict) else {}
        identity = entry.get("lobbyistIdentity") if isinstance(entry.get("lobbyistIdentity"), dict) else {}
        name = identity.get("name") or identity.get("companyName") or " ".join(
            x for x in (identity.get("firstName") or identity.get("commonFirstName"), identity.get("lastName")) if x)
        version = details.get("version")
        marker = f"{version}|{account.get('lastUpdateDate')}" if version is not None else None
        dates = {"first_publication": account.get("firstPublicationDate"),
                 "last_update": account.get("lastUpdateDate"), "valid_from": details.get("validFromDate"),
                 "valid_until": details.get("validUntilDate")}
        refs = _documents(entry)
        metadata = {"register_number": number, "entry_version": version, "register_entry_id": details.get("registerEntryId"),
                    "legislation": details.get("legislation"), "active_lobbyist": account.get("activeLobbyist"),
                    "identity_type": identity.get("identity"), "details_page": details.get("detailsPageUrl"),
                    "pdf_url": details.get("pdfUrl"), "document_references": refs,
                    "published_versions": [v.get("version") for v in account.get("registerEntryVersions") or []
                                           if isinstance(v, dict)]}
        parts = [Part("registerentry", f"{API}/registerentries/{number}", marker, description="register entry (JSON)")]
        pdf_url = details.get("pdfUrl")
        if pdf and isinstance(pdf_url, str) and urllib.parse.urlsplit(pdf_url).hostname in HOSTS:
            parts.append(Part("registerentry-pdf", pdf_url, marker, optional=True, description="register entry PDF"))
        items = [Discovered(PROVIDER, number, name or number, details.get("detailsPageUrl") or parts[0].url,
                            {k: v for k, v in dates.items() if v}, tuple(parts),
                            {k: v for k, v in metadata.items() if v not in (None, "", [])})]
        earlier = sorted({v.get("version") for v in account.get("registerEntryVersions") or []
                          if isinstance(v, dict) and isinstance(v.get("version"), int) and v.get("version") != version},
                         reverse=True)
        for old in earlier[:versions]:
            info = next(v for v in account["registerEntryVersions"] if isinstance(v, dict) and v.get("version") == old)
            url = f"{API}/registerentries/{number}/{old}"
            items.append(Discovered(
                PROVIDER, f"{number}/{old}", f"{name or number} (version {old})", url,
                {k: v for k, v in {"valid_from": info.get("validFromDate"),
                                   "valid_until": info.get("validUntilDate")}.items() if v},
                (Part("registerentry-version", url, f"v{old}", description=f"published version {old}"),),
                {"register_number": number, "entry_version": old, "legislation": info.get("legislation")}))
        for ref in refs[:documents]:
            host = urllib.parse.urlsplit(ref["url"]).hostname
            if host not in HOSTS:
                continue  # only documents on the register's own hosts are downloaded
            items.append(Discovered(
                PROVIDER, f"{number}/{ref['kind']}/{ref['url'].rsplit('/', 1)[-1][:80]}",
                f"{name or number}: {ref['kind']}", ref["url"], {},
                (Part("supplementary-document", ref["url"], description=f"{ref['kind']} document"),),
                {"register_number": number, **ref}))
        return items

    def text(self, part, content, content_type):
        return None

    def extra_parts(self, part, fetched):
        if part.url.startswith(API):
            try:
                json_body(fetched, f"Lobbyregister {part.record_kind}")
            except InvalidResponse as error:
                raise ValueError(str(error)) from None
        elif not fetched.body.startswith(b"%PDF-"):
            raise ValueError("response is not a PDF document")
        return []
