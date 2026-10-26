"""U.S. Foreign Agents Registration Act (FARA) connector: official FARA eFile API and bulk data.

Official interfaces (efile.fara.gov, U.S. Department of Justice), as verified:

- API v1 ``https://efile.fara.gov/api/v1/``, no key. Endpoints used:
  ``Registrants/json/{Active|Terminated}``, ``Registrants/json/New?from=MM-DD-YYYY&to=MM-DD-YYYY``,
  ``RegDocs/json/{registrationNumber}`` (document list with PDF URLs),
  ``ForeignPrincipals/json/{Active|Terminated}/{registrationNumber}``,
  ``ShortFormRegistrants/json/{Active|Terminated}/{registrationNumber}``.
  Throttle: 5 requests per rolling 10 seconds (HTTP 429 beyond). Results are
  declared ISO-8859-1. Some endpoints answer via a redirect on the same host.
  The API has no name search.
- Bulk data ``https://efile.fara.gov/bulk/zip/FARA_All_<Dataset>.csv.zip``: one CSV
  per ZIP, updated daily (per the provider). The provider declares "iso-8859-1, or
  ansi for Windows users"; the files contain Windows-1252 bytes (e.g. 0x92 for a
  typographic apostrophe), so CSV text is decoded as Windows-1252 and falls back to
  ISO-8859-1 only if that fails; the encoding used is reported. Name search is done
  locally over a stored bulk original and is labelled as such.

A FARA registration documents that a registrant filed under the Act; it is not
a finding of unlawful conduct.
"""

from __future__ import annotations

import csv
from collections import Counter
from dataclasses import dataclass
import io
import json
import re
import zipfile

from open_intelligence.acquisition.collect import Discovered, Part
from open_intelligence.acquisition.common import InvalidResponse
from open_intelligence.acquisition.http import Fetched, Fetcher, FetchPolicy

PROVIDER = "fara"
HOST = "efile.fara.gov"
API = f"https://{HOST}/api/v1/"
BULK_BASE = f"https://{HOST}/bulk/zip/"
TERMS = ("U.S. Department of Justice, FARA eFile (efile.fara.gov): public API and bulk data. A registration "
         "documents a filing under the Foreign Agents Registration Act; it is not a finding of unlawful "
         "conduct. Data are as filed by registrants.")
DATASETS = {"registrants": "FARA_All_Registrants", "registrant-docs": "FARA_All_RegistrantDocs",
            "short-forms": "FARA_All_ShortForms", "foreign-principals": "FARA_All_ForeignPrincipals"}
# Header rows of the official CSV files as retrieved; others are reported, not guessed.
EXPECTED_COLUMNS = {
    "registrants": ["Registration Number", "Registration Date", "Termination Date", "Name", "Business Name",
                    "Address 1", "Address 2", "City", "State", "Zip"],
    "foreign-principals": ["Foreign Principal Termination Date", "Foreign Principal",
                           "Foreign Principal Registration Date", "Country/Location Represented",
                           "Registration Number", "Registrant Date", "Registrant Name", "Address 1", "Address 2",
                           "City", "State", "Zip"],
    "registrant-docs": ["Date Stamped", "Registrant Name", "Registration Number", "Document Type",
                        "Short Form Name", "Foreign Principal Name", "Foreign Principal Country", "URL"],
    "short-forms": ["Short Form Termination Date", "Short Form Date", "Short Form Last Name",
                    "Short Form First Name", "Registration Number", "Registration Date", "Registrant Name",
                    "Address 1", "Address 2", "City", "State", "Zip"],
}
ENCODING = "iso-8859-1"   # declared by the provider for API results
CSV_ENCODINGS = ("cp1252", "iso-8859-1")  # observed Windows-1252 bytes in the bulk CSV files
MAX_UNCOMPRESSED = 300 * 1024 * 1024
MAX_RATIO = 200
# The FARA servers refuse the default Python-urllib User-Agent (HTTP 403, observed); declare one.
HEADERS = {"User-Agent": "OpenIntelligence/0.1 (+https://github.com/many4one/open-intelligence)"}
_NUMBER = re.compile(r"^[0-9]{1,6}$")
_PDF = re.compile(r"^https://efile\.fara\.gov/docs/[A-Za-z0-9._()\-]{1,200}\.pdf$")


def policy(max_bytes: int = 100 * 1024 * 1024) -> FetchPolicy:
    # 5 requests per rolling 10 s: one request every 2.2 s; a 429 waits out the window.
    return FetchPolicy(allowed_hosts=frozenset({HOST}), max_bytes=max_bytes, timeout=60, max_retries=3,
                       min_interval=2.2, backoff=10, max_backoff=60)


def registration_number(value) -> str:
    value = str(value or "").strip()
    if not _NUMBER.match(value):
        raise ValueError("a FARA registration number has 1-6 digits")
    return value


def charset(content_type: str | None) -> str:
    found = re.search(r"charset=([A-Za-z0-9_\-]+)", content_type or "")
    return found.group(1).lower() if found else ENCODING


def rows(content: bytes, content_type: str | None, what: str) -> list[dict]:
    """Rows of a FARA JSON answer ({"<NAME>": {"ROW": object | [objects]}}); [] if there are none."""
    try:
        data = json.loads(content.decode(charset(content_type), errors="strict"))
    except (UnicodeDecodeError, LookupError, ValueError):
        text = content[:200].decode(ENCODING, errors="replace")
        raise InvalidResponse(f"FARA {what}: not a JSON result ({text.strip()[:120]})") from None
    if not isinstance(data, dict):
        raise InvalidResponse(f"FARA {what}: unexpected JSON shape")
    if data.get("Success") is False:
        raise InvalidResponse(f"FARA {what}: {data.get('Message', 'error')}")
    for value in data.values():
        if isinstance(value, dict) and "ROW" in value:
            row = value["ROW"]
            found = row if isinstance(row, list) else [row]
            return [r for r in found if isinstance(r, dict)]
        if value in ("", None) or value == {}:
            return []
    raise InvalidResponse(f"FARA {what}: no ROW element")


# -- bulk data ----------------------------------------------------------------------

@dataclass(frozen=True)
class BulkTable:
    dataset: str
    member: str
    columns: list
    rows: list
    encoding: str
    checks: list
    malformed: list = ()   # (row number, raw fields) whose field count differs from the header


def read_bulk(content: bytes, dataset: str) -> BulkTable:
    """Validate an official bulk ZIP and read its CSV without extracting anything to disk."""
    expected_name = DATASETS[dataset] + ".csv"
    try:
        archive = zipfile.ZipFile(io.BytesIO(content))
        members = archive.infolist()
    except (zipfile.BadZipFile, ValueError):
        raise ValueError("bulk file is not a readable ZIP archive") from None
    if len(members) != 1:
        raise ValueError(f"bulk ZIP has {len(members)} members; expected exactly one CSV")
    member = members[0]
    if member.filename != expected_name:
        raise ValueError(f"bulk ZIP member '{member.filename[:80]}' is not the expected '{expected_name}'")
    if member.flag_bits & 0x1:
        raise ValueError("bulk ZIP member is encrypted")
    if member.file_size > MAX_UNCOMPRESSED:
        raise ValueError("bulk CSV exceeds the size limit")
    if member.compress_size and member.file_size / member.compress_size > MAX_RATIO:
        raise ValueError("bulk CSV has an implausible compression ratio")
    with archive.open(member) as handle:
        data = handle.read(MAX_UNCOMPRESSED + 1)
    if len(data) > MAX_UNCOMPRESSED or len(data) != member.file_size:
        raise ValueError("bulk CSV size differs from the ZIP directory")
    for encoding in CSV_ENCODINGS:
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    checks = [f"one member {member.filename}, {member.file_size:,} bytes uncompressed",
              f"decoded as {encoding}" + ("" if encoding == "cp1252" else
                                          " (not valid Windows-1252; ISO-8859-1 maps every byte)")]
    if "\x00" in text:
        raise ValueError("bulk CSV contains NUL bytes")
    reader = csv.reader(io.StringIO(text, newline=""))
    try:
        columns = next(reader)
    except StopIteration:
        raise ValueError("bulk CSV is empty") from None
    expected = EXPECTED_COLUMNS.get(dataset)
    if expected is not None and columns != expected:
        raise ValueError(f"bulk CSV columns differ from the expected header: {columns[:12]}")
    checks.append("header matches the expected columns" if expected else
                  f"header recorded ({len(columns)} columns; no fixed expectation)")
    table, malformed = [], []
    for number, values in enumerate(reader, 2):
        if not values:
            continue
        if len(values) != len(columns):
            # Seen in the official files: unescaped quotes inside fields. The row is kept raw and reported,
            # never guessed into columns.
            malformed.append((number, values))
            continue
        table.append(dict(zip(columns, values)))
    checks.append(f"{len(table):,} rows with {len(columns)} fields")
    if malformed:
        checks.append(f"{len(malformed)} record(s) with a different field count (e.g. records "
                      f"{', '.join(str(n) for n, _ in malformed[:5])}); kept raw, not mapped to columns or searched")
    if not table:
        raise ValueError("bulk CSV has no well-formed rows")
    return BulkTable(dataset, member.filename, columns, table, encoding, checks, malformed)


def diff_tables(old: BulkTable | None, new: BulkTable) -> dict:
    """Rows added and removed between two versions of a dataset (rows compared as a whole)."""
    if old is None:
        return {"previous_version": False, "rows": len(new.rows)}
    before = Counter([tuple(r.values()) for r in old.rows] + [tuple(v) for _, v in old.malformed])
    after = Counter([tuple(r.values()) for r in new.rows] + [tuple(v) for _, v in new.malformed])
    return {"previous_version": True, "rows": len(new.rows), "rows_before": len(old.rows),
            "added": sum((after - before).values()), "removed": sum((before - after).values())}


def search_tables(query: str, registrants: BulkTable, principals: BulkTable | None, *, limit: int = 20) -> list[dict]:
    """Local, case-insensitive search of registrant names and foreign principal names."""
    wanted = " ".join(query.split()).casefold()
    if len(wanted) < 2:
        raise ValueError("give at least two characters to search")
    found: dict[str, dict] = {}
    for row in registrants.rows:
        names = (row.get("Name", ""), row.get("Business Name", ""))
        if any(wanted in n.casefold() for n in names if n):
            found.setdefault(row["Registration Number"], {
                "registration_number": row["Registration Number"], "registrant": row.get("Name"),
                "registration_date": row.get("Registration Date"),
                "termination_date": row.get("Termination Date") or None, "matched": "registrant name",
                "foreign_principals": []})
    for row in principals.rows if principals else []:
        number = row.get("Registration Number", "")
        hit = wanted in row.get("Foreign Principal", "").casefold()
        if hit or number in found:
            entry = found.setdefault(number, {
                "registration_number": number, "registrant": row.get("Registrant Name"),
                "registration_date": row.get("Registrant Date"), "termination_date": None,
                "matched": "foreign principal name", "foreign_principals": []})
            if len(entry["foreign_principals"]) < 10:
                entry["foreign_principals"].append({
                    "name": row.get("Foreign Principal"), "country": row.get("Country/Location Represented"),
                    "registration_date": row.get("Foreign Principal Registration Date"),
                    "termination_date": row.get("Foreign Principal Termination Date") or None})
    ordered = sorted(found.values(), key=lambda e: (e["termination_date"] is not None,
                                                   -int(e["registration_number"] or 0)))
    return ordered[:limit]


def new_path(date_from: str, date_to: str) -> str:
    for value in (date_from, date_to):
        if not re.match(r"^\d{2}-\d{2}-\d{4}$", value or ""):
            raise ValueError("dates for new registrations use the format MM-DD-YYYY (both required)")
    return f"Registrants/json/New?from={date_from}&to={date_to}"


# -- connector ----------------------------------------------------------------------

class FARAConnector:
    provider = PROVIDER
    terms = TERMS

    def __init__(self, fetcher: Fetcher):
        self.fetcher = fetcher
        self.stats: list[str] = []

    def fetch(self, part: Part) -> Fetched:
        return self.fetcher.get(part.url, headers=HEADERS)

    def get(self, path: str) -> Fetched:
        return self.fetcher.get(API + path, headers=HEADERS)

    def registrants(self, status: str = "Active") -> list[dict]:
        if status not in ("Active", "Terminated"):
            raise ValueError("status is Active or Terminated")
        fetched = self.get(f"Registrants/json/{status}")
        found = rows(fetched.body, fetched.content_type, f"{status.lower()} registrants")
        self.stats.append(f"Registrants/json/{status}: {len(found)} rows")
        return found

    def new_registrants(self, date_from: str, date_to: str) -> list[dict]:
        """Registrations between two dates (MM-DD-YYYY, both required by the API)."""
        fetched = self.get(new_path(date_from, date_to))
        return rows(fetched.body, fetched.content_type, "new registrants")

    def registration(self, number: str, *, name: str | None = None) -> Discovered:
        """API metadata of one registration: document list, foreign principals, short-form registrants."""
        number = registration_number(number)
        parts = (Part("regdocs", f"{API}RegDocs/json/{number}", description="document list (RegDocs)"),
                 Part("foreign-principals-active", f"{API}ForeignPrincipals/json/Active/{number}",
                      description="active foreign principals"),
                 Part("foreign-principals-terminated", f"{API}ForeignPrincipals/json/Terminated/{number}",
                      description="terminated foreign principals"),
                 Part("short-forms-active", f"{API}ShortFormRegistrants/json/Active/{number}",
                      description="active short-form registrants"))
        return Discovered(PROVIDER, number, name or f"FARA registration {number}",
                          f"{API}RegDocs/html/{number}", {}, parts,
                          {"registration_number": number, "registrant": name})

    def documents(self, number: str, regdocs: list[dict], *, limit: int = 1) -> list[Discovered]:
        """The newest ``limit`` PDF filings listed for a registration (official eFile URLs only)."""
        number = registration_number(number)
        docs = [d for d in regdocs if _PDF.match(str(d.get("URL", "")))]
        docs.sort(key=lambda d: (str(d.get("DATE_STAMPED", "")), str(d.get("URL"))), reverse=True)
        found = []
        for d in docs[:limit]:
            name = d["URL"].rsplit("/", 1)[-1]
            found.append(Discovered(
                PROVIDER, f"{number}/{name}", f"{d.get('DOCUMENT_TYPE', 'document')} – {d.get('REGISTRANT_NAME', '')}",
                d["URL"], {k: v for k, v in {"date_stamped": str(d.get("DATE_STAMPED", ""))[:10] or None}.items() if v},
                (Part("filing-pdf", d["URL"], description="official filing PDF"),),
                {"registration_number": number, "document_type": d.get("DOCUMENT_TYPE"),
                 "foreign_principal": d.get("FOREIGN_PRINCIPAL_NAME") or None,
                 "foreign_principal_country": d.get("FOREIGN_PRINCIPAL_COUNTRY") or None,
                 "short_form_name": d.get("SHORT_FORM_NAME") or None}))
        return found

    def bulk(self, dataset: str) -> Discovered:
        if dataset not in DATASETS:
            raise ValueError(f"datasets: {', '.join(DATASETS)}")
        url = f"{BULK_BASE}{DATASETS[dataset]}.csv.zip"
        return Discovered(PROVIDER, DATASETS[dataset], f"FARA bulk dataset {DATASETS[dataset]} (CSV)", url, {},
                          (Part("bulk-zip", url, description=f"bulk ZIP {DATASETS[dataset]}",
                                metadata={"dataset": dataset}),),
                          {"dataset": dataset, "format": "csv.zip", "encoding": ENCODING})

    def extra_parts(self, part: Part, fetched: Fetched):
        """Validate content before storage; nothing derived is stored."""
        if part.record_kind == "bulk-zip":
            read_bulk(fetched.body, part.metadata["dataset"])
        elif part.record_kind == "filing-pdf" and not fetched.body.startswith(b"%PDF-"):
            raise ValueError("response is not a PDF document")
        elif part.record_kind != "filing-pdf":
            try:
                rows(fetched.body, fetched.content_type, part.description or part.record_kind)
            except InvalidResponse as error:
                raise ValueError(str(error)) from None
        return []

    def text(self, part, content, content_type):
        return None
