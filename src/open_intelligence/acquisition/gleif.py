"""GLEIF connector (official API, https://api.gleif.org/api/v1).

Only GLEIF endpoints built here from validated LEIs are requested. Remote
content decides *which* known parent endpoint applies (by the presence of a
relationship or reporting-exception link), never the URL itself.
"""

from dataclasses import dataclass, field
import json
import re
import urllib.parse

from open_intelligence.acquisition.common import Candidate, Download, InvalidResponse, SearchResult
from open_intelligence.acquisition.http import FailureKind, FetchError, Fetcher, FetchPolicy

PROVIDER = "gleif"
BASE = "https://api.gleif.org/api/v1"
HOSTS = frozenset({"api.gleif.org"})
TERMS = ("GLEIF LEI data is published under CC0 1.0. Registration data is self-reported by "
         "the legal entity and validated to the level stated in registration.corroborationLevel; "
         "it is not independent proof of ownership or control.")
HEADERS = {"Accept": "application/vnd.api+json",
           "User-Agent": "OpenIntelligence/0.1 (+https://github.com/many4one/open-intelligence)"}
PAGE_SIZE = 50
MAX_PAGES = 5
_LEI = re.compile(r"^[A-Z0-9]{18}[0-9]{2}$")


def policy(max_bytes: int = 10 * 1024 * 1024) -> FetchPolicy:
    # GLEIF publishes a limit of 60 requests per minute; stay below it.
    return FetchPolicy(allowed_hosts=HOSTS, max_bytes=max_bytes, timeout=30, max_retries=2,
                       min_interval=1.1, backoff=5, max_backoff=60)


def valid_lei(value: str) -> bool:
    """ISO 17442 format and ISO 7064 MOD 97-10 check digits."""
    if not isinstance(value, str) or not _LEI.match(value):
        return False
    return int("".join(str(int(c, 36)) for c in value)) % 97 == 1


def _json(fetched) -> dict:
    try:
        data = json.loads(fetched.body)
    except (UnicodeDecodeError, ValueError):
        raise InvalidResponse("GLEIF returned data that is not JSON") from None
    if not isinstance(data, dict):
        raise InvalidResponse("GLEIF returned an unexpected JSON shape")
    return data


def _candidate(record: dict) -> Candidate:
    try:
        attributes = record["attributes"]
        entity, registration = attributes["entity"], attributes.get("registration") or {}
        lei = attributes["lei"]
        name = entity["legalName"]["name"]
    except (KeyError, TypeError):
        raise InvalidResponse("GLEIF record lacks LEI or legal name") from None
    address = entity.get("legalAddress") or {}
    other = tuple(n.get("name") for n in entity.get("otherNames") or [] if isinstance(n, dict) and n.get("name"))
    details = {"jurisdiction": entity.get("jurisdiction"), "country": address.get("country"),
               "city": address.get("city"), "entity_status": entity.get("status"),
               "registration_status": registration.get("status"),
               "corroboration_level": registration.get("corroborationLevel"),
               "other_names": list(other[:3])}
    return Candidate(PROVIDER, "LEI", lei, name, {k: v for k, v in details.items() if v})


@dataclass(frozen=True)
class ParentFinding:
    level: str  # "direct" or "ultimate"
    outcome: str  # relationship | reporting_exception | not_reported | not_available | failed
    detail: str
    parent_lei: str | None = None


@dataclass
class AcquireResult:
    candidate: Candidate
    downloads: list[Download] = field(default_factory=list)
    parents: list[ParentFinding] = field(default_factory=list)
    failures: list[tuple[str, FetchError | InvalidResponse]] = field(default_factory=list)


class GLEIFConnector:
    provider = PROVIDER

    def __init__(self, fetcher: Fetcher):
        self.fetcher = fetcher

    def _get(self, path: str, params: dict | None = None):
        url = BASE + path + ("?" + urllib.parse.urlencode(params) if params else "")
        return self.fetcher.get(url, headers=HEADERS)

    def search(self, name: str, *, max_results: int = 20) -> SearchResult:
        name = (name or "").strip()
        if not name or len(name) > 200:
            raise ValueError("company name must be 1-200 characters")
        notes = []
        for method, key in (("legal name", "filter[entity.legalName]"), ("full text", "filter[fulltext]")):
            candidates, total, page = [], 0, 1
            while page <= MAX_PAGES and len(candidates) < max_results:
                data = _json(self._get("/lei-records", {key: name, "page[size]": PAGE_SIZE, "page[number]": page}))
                records = data.get("data")
                if not isinstance(records, list):
                    raise InvalidResponse("GLEIF search response has no data list")
                pagination = (data.get("meta") or {}).get("pagination") or {}
                total = pagination.get("total", total + len(records)) if isinstance(pagination, dict) else total
                candidates.extend(_candidate(r) for r in records)
                last = pagination.get("lastPage") if isinstance(pagination, dict) else None
                if not records or len(records) < PAGE_SIZE or (isinstance(last, int) and page >= last):
                    break
                page += 1
            if candidates:
                if total > len(candidates[:max_results]):
                    notes.append(f"showing {min(len(candidates), max_results)} of {total} matches; refine the name")
                return SearchResult(PROVIDER, name, tuple(candidates[:max_results]), int(total),
                                    f"GLEIF API, {method} filter", tuple(notes))
            notes.append(f"no match with the {method} filter")
        return SearchResult(PROVIDER, name, (), 0, "GLEIF API, legal name then full text filter", tuple(notes))

    def lookup(self, lei: str) -> tuple[Candidate, Download]:
        lei = (lei or "").strip().upper()
        if not valid_lei(lei):
            raise ValueError("not a valid LEI (20 characters, ISO 17442 check digits)")
        fetched = self._get(f"/lei-records/{lei}")
        data = _json(fetched)
        record = data.get("data")
        if not isinstance(record, dict) or record.get("id") != lei:
            raise InvalidResponse("GLEIF response does not describe the requested LEI")
        candidate = _candidate(record)
        return candidate, Download(fetched, "lei-record", lei,
                                   {"lei": lei, "legal_name": candidate.name,
                                    "golden_copy_publish_date": ((data.get("meta") or {}).get("goldenCopy") or {}).get("publishDate")})

    def acquire(self, lei: str) -> AcquireResult:
        candidate, record_download = self.lookup(lei)
        lei = candidate.identifier
        result = AcquireResult(candidate, [record_download])
        relationships = (_json(record_download.fetched)["data"].get("relationships") or {})
        for level in ("direct", "ultimate"):
            links = ((relationships.get(f"{level}-parent") or {}).get("links") or {})
            if not isinstance(links, dict) or not links:
                result.parents.append(ParentFinding(level, "not_reported",
                                                    "GLEIF lists neither a parent relationship nor a reporting exception"))
                continue
            if "reporting-exception" in links:
                kind, path = "reporting-exception", f"/lei-records/{lei}/{level}-parent-reporting-exception"
            else:
                kind, path = "relationship", f"/lei-records/{lei}/{level}-parent-relationship"
            try:
                fetched = self._get(path)
                data = _json(fetched).get("data")
                if not isinstance(data, dict):
                    raise InvalidResponse("missing data object")
            except FetchError as error:
                if error.kind is FailureKind.NOT_FOUND:
                    result.parents.append(ParentFinding(level, "not_available",
                                                        f"GLEIF has no {level}-parent {kind} record (HTTP 404)"))
                else:
                    result.parents.append(ParentFinding(level, "failed", f"{level}-parent {kind}: {error.detail}"))
                    result.failures.append((f"{level}-parent {kind}", error))
                continue
            except InvalidResponse as error:
                result.parents.append(ParentFinding(level, "failed", f"{level}-parent {kind}: {error}"))
                result.failures.append((f"{level}-parent {kind}", error))
                continue
            attributes = data.get("attributes") or {}
            if kind == "reporting-exception":
                reason = attributes.get("reason") or "reason not stated"
                finding = ParentFinding(level, "reporting_exception",
                                        f"no {level} parent reported; exception category "
                                        f"{attributes.get('category') or 'unknown'}, reason {reason}")
                metadata = {"lei": lei, "level": level, "category": attributes.get("category"), "reason": reason}
            else:
                relationship = attributes.get("relationship") or {}
                parent = (relationship.get("endNode") or {}).get("id")
                parent = parent if valid_lei(parent or "") else None
                finding = ParentFinding(level, "relationship",
                                        f"{level} parent reported by GLEIF: "
                                        f"{parent or 'parent LEI not parsed; see stored record'}", parent)
                metadata = {"lei": lei, "level": level, "parent_lei": parent,
                            "relationship_type": relationship.get("type")}
            result.parents.append(finding)
            result.downloads.append(Download(fetched, f"{level}-parent-{kind}", lei, metadata))
        return result
