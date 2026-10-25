"""SEC EDGAR connector using documented SEC facilities only.

- Name -> CIK: the official ``cik-lookup-data.txt`` list of all EDGAR entity
  names and CIKs (includes former names, funds and individuals; not a search
  API, and it may contain entities that no longer file).
- CIK -> company and filings: ``data.sec.gov/submissions/CIK##########.json``
  (CIK-based; not a name search). Only the ``filings.recent`` block is used.
- Documents: ``www.sec.gov/Archives/edgar/data/<cik>/<accession>/<document>``.

SEC fair access: a declared User-Agent with operator contact is required, and
requests stay well below the published maximum of 10 per second.
"""

from dataclasses import dataclass
import json
import re

from open_intelligence.acquisition.common import Candidate, Download, InvalidResponse, SearchResult
from open_intelligence.acquisition.http import Fetched, Fetcher, FetchPolicy

PROVIDER = "sec"
HOSTS = frozenset({"www.sec.gov", "data.sec.gov"})
CIK_LOOKUP_URL = "https://www.sec.gov/Archives/edgar/cik-lookup-data.txt"
TERMS = ("SEC EDGAR public data. Access is subject to the SEC fair-access policy (declared "
         "User-Agent, limited request rate). Filings contain statements reported by the filer; "
         "they are not independently verified by the SEC.")
_CIK = re.compile(r"^[0-9]{1,10}$")
_ACCESSION = re.compile(r"^[0-9]{10}-[0-9]{2}-[0-9]{6}$")
_DOCUMENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,200}$")
_LOOKUP_LINE = re.compile(r"^(.*):([0-9]{10}):\s*$")
_EMAIL = re.compile(r"[^\s@<>]+@[^\s@<>]+\.[A-Za-z]{2,}")


def policy(max_bytes: int = 50 * 1024 * 1024) -> FetchPolicy:
    # Two requests per second at most (published maximum: 10/s); no aggressive retries.
    return FetchPolicy(allowed_hosts=HOSTS, max_bytes=max_bytes, timeout=60, max_retries=2,
                       min_interval=0.5, backoff=10, max_backoff=60)


def check_user_agent(value: str | None) -> str:
    value = (value or "").strip()
    if (not value or len(value) > 200 or "\r" in value or "\n" in value or not _EMAIL.search(value)
            or not _EMAIL.sub("", value).strip()):
        raise ValueError("SEC requires a declared User-Agent with a name and contact email, "
                         "e.g. 'Example Org admin@example.org' (set OI_SEC_USER_AGENT)")
    return value


def normalize_cik(value: str) -> str:
    value = (value or "").strip()
    if value.upper().startswith("CIK"):
        value = value[3:]
    if not _CIK.match(value) or int(value) == 0:
        raise ValueError("not a valid CIK (1-10 digits)")
    return value.zfill(10)


def _tokens(text: str) -> list[str]:
    return re.sub(r"[^0-9a-z]+", " ", text.casefold()).split()


def match_names(lookup: bytes, query: str, *, max_results: int = 20) -> tuple[list[Candidate], int, int]:
    """Search the official name list. Returns (candidates, total matches, entities in list)."""
    wanted = _tokens(query)
    if not wanted:
        raise ValueError("company name must contain letters or digits")
    phrase = " ".join(wanted)
    by_cik: dict[str, tuple[int, int, list[str]]] = {}
    entities = set()
    for raw in lookup.decode("latin-1").splitlines():
        found = _LOOKUP_LINE.match(raw)
        if not found:
            continue
        name, cik = found.group(1).strip(), found.group(2)
        entities.add(cik)
        tokens = _tokens(name)
        if not all(token in tokens for token in wanted):
            continue
        normalized = " ".join(tokens)
        rank = 0 if normalized == phrase else 1 if normalized.startswith(phrase) else 2
        best, size, names = by_cik.get(cik, (3, 10**6, []))
        names.append(name)
        by_cik[cik] = (min(best, rank), min(size, len(tokens)), names)
    if not entities:
        raise InvalidResponse("SEC name list could not be parsed")
    # Best match first: exact, then prefix, then fewer extra words, then name.
    ordered = sorted(by_cik.items(), key=lambda item: (item[1][0], item[1][1], item[1][2][0]))
    candidates = [Candidate(PROVIDER, "CIK", cik, names[0], {"match": ("exact name", "name starts with query",
                                                                        "all words in name")[rank]},
                            tuple(names[:5]))
                  for cik, (rank, _, names) in ordered[:max_results]]
    return candidates, len(ordered), len(entities)


@dataclass(frozen=True)
class Filing:
    cik: str
    accession: str
    form: str
    filing_date: str
    report_date: str | None
    document: str
    description: str | None

    @property
    def url(self) -> str:
        return (f"https://www.sec.gov/Archives/edgar/data/{int(self.cik)}/"
                f"{self.accession.replace('-', '')}/{self.document}")


def _json(fetched: Fetched) -> dict:
    try:
        data = json.loads(fetched.body)
    except (UnicodeDecodeError, ValueError):
        raise InvalidResponse("SEC returned data that is not JSON") from None
    if not isinstance(data, dict):
        raise InvalidResponse("SEC returned an unexpected JSON shape")
    return data


def company(submissions: dict, cik: str) -> Candidate:
    name = submissions.get("name")
    if not isinstance(name, str) or not name.strip():
        raise InvalidResponse("SEC submissions lack a company name")
    if str(submissions.get("cik", "")).lstrip("0") != cik.lstrip("0"):
        raise InvalidResponse("SEC submissions describe a different CIK")
    details = {"tickers": submissions.get("tickers") or [], "exchanges": submissions.get("exchanges") or [],
               "sic": submissions.get("sicDescription"), "state_of_incorporation": submissions.get("stateOfIncorporation"),
               "entity_type": submissions.get("entityType"),
               "former_names": [f.get("name") for f in submissions.get("formerNames") or [] if isinstance(f, dict)][:3]}
    return Candidate(PROVIDER, "CIK", cik, name.strip(), {k: v for k, v in details.items() if v})


def filings(submissions: dict, cik: str, *, forms: tuple[str, ...] = (), limit: int = 3) -> tuple[list[Filing], int]:
    """Most recent filings from ``filings.recent``. Returns (selected, total listed)."""
    recent = ((submissions.get("filings") or {}).get("recent") or {})
    columns = ("accessionNumber", "form", "filingDate", "primaryDocument")
    if not isinstance(recent, dict) or not all(isinstance(recent.get(c), list) for c in columns):
        raise InvalidResponse("SEC submissions lack the filings.recent columns")
    count = len(recent["accessionNumber"])
    if any(len(recent[c]) != count for c in columns):
        raise InvalidResponse("SEC filings.recent columns have different lengths")
    wanted = {f.strip().upper() for f in forms if f.strip()}

    def column(name, index):
        values = recent.get(name)
        return values[index] if isinstance(values, list) and len(values) == count else None

    selected = []
    for index in range(count):
        form = str(recent["form"][index]).strip()
        if wanted and form.upper() not in wanted:
            continue
        accession = str(recent["accessionNumber"][index])
        document = str(recent["primaryDocument"][index] or "")
        # XML forms list an XSL-rendered view ("xslForm/primary_doc.xml"); fetch the raw original.
        document = document.rsplit("/", 1)[-1] if document.startswith("xsl") else document
        if not _ACCESSION.match(accession):
            continue
        if not document:
            document = accession + ".txt"  # complete submission text file
        if not _DOCUMENT.match(document) or ".." in document:
            continue
        selected.append(Filing(cik, accession, form, str(recent["filingDate"][index]),
                               column("reportDate", index) or None, document,
                               column("primaryDocDescription", index) or None))
        if len(selected) >= limit:
            break
    return selected, count


class SECConnector:
    provider = PROVIDER

    def __init__(self, fetcher: Fetcher, user_agent: str):
        self.fetcher = fetcher
        self.headers = {"User-Agent": check_user_agent(user_agent)}

    def fetch_name_list(self) -> Fetched:
        return self.fetcher.get(CIK_LOOKUP_URL, headers=self.headers)

    def search(self, name: str, lookup: bytes, *, max_results: int = 20, source_note: str = "") -> SearchResult:
        name = (name or "").strip()
        if not name or len(name) > 200:
            raise ValueError("company name must be 1-200 characters")
        candidates, total, entities = match_names(lookup, name, max_results=max_results)
        notes = [f"searched {entities:,} EDGAR entities in the official cik-lookup-data.txt{source_note}",
                 "the list includes former names, funds and individuals; verify the CIK before acquiring"]
        if total > len(candidates):
            notes.append(f"showing {len(candidates)} of {total} matches; refine the name")
        return SearchResult(PROVIDER, name, tuple(candidates), total, "SEC EDGAR name list (all words must match)",
                            tuple(notes))

    def lookup(self, cik: str) -> tuple[Candidate, Download, dict]:
        cik = normalize_cik(cik)
        fetched = self.fetcher.get(f"https://data.sec.gov/submissions/CIK{cik}.json", headers=self.headers)
        data = _json(fetched)
        candidate = company(data, cik)
        return candidate, Download(fetched, "submissions", cik, {"cik": cik, "company_name": candidate.name}), data

    def download(self, filing: Filing) -> Download:
        if not _ACCESSION.match(filing.accession) or not _DOCUMENT.match(filing.document):
            raise ValueError("invalid filing reference")
        fetched = self.fetcher.get(filing.url, headers=self.headers)
        return Download(fetched, "filing-document", f"{filing.accession}/{filing.document}",
                        {"cik": filing.cik, "accession_number": filing.accession, "form": filing.form,
                         "filing_date": filing.filing_date, "report_date": filing.report_date,
                         "document": filing.document, "document_description": filing.description})
