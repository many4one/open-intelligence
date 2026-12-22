"""Federal court decisions from the two official federal publication services.

Both adapters return ``Discovered`` documents for ``collect`` and store the
original files unchanged.

``rii`` - Rechtsprechung im Internet (BMJV / Bundesamt für Justiz),
www.rechtsprechung-im-internet.de: selected decisions of BVerfG, BGH, BVerwG,
BFH, BAG, BSG and BPatG since 2010, one source for all courts (no separate BGH
or BFH adapter). It has no documented search API. Discovery uses the official
table of contents ``rii-toc.xml`` (court + senate, decision date, file number,
ZIP link, last modification); the ZIP per decision contains the XML original.
Keyword filtering is local: candidates selected by court/date/file number are
downloaded (bounded) and kept only if their text contains a term. The site
states that the decisions may be freely used and re-used and that the data is
updated daily. It refuses connections from many cloud networks (observed from
GitHub Actions); run it from a network the site accepts.

``neuris`` - Rechtsinformationsportal des Bundes (BMJV / DigitalService),
testphase.rechtsinformationen.bund.de, the announced successor of RII, in a
test phase with an incomplete data set. Documented REST API without key:
``/v1/rechtsprechung`` with ``searchTerm`` (all tokens; quotes for a phrase),
``court``, ``fileNumber``, ``ecli``, ``type``, ``dateFrom``/``dateTo``,
``size`` (max 300) and ``pageIndex`` (result window 10,000); documents as JSON
metadata and LegalDocML XML. Rate limit: 600 requests per minute per IP.
"""

from __future__ import annotations

from datetime import date
import io
import re
import urllib.parse
import zipfile

from lxml import etree

from open_intelligence.acquisition.collect import Discovered, Part, json_body
from open_intelligence.acquisition.common import InvalidResponse
from open_intelligence.acquisition.http import Fetched, Fetcher, FetchPolicy
from open_intelligence.data.xml_safe import _safe_parser

NEURIS, RII = "neuris", "rii"
NEURIS_BASE = "https://testphase.rechtsinformationen.bund.de"
RII_BASE = "https://www.rechtsprechung-im-internet.de"
RII_TOC = RII_BASE + "/rii-toc.xml"
TERMS = {
    NEURIS: ("Rechtsinformationsportal des Bundes (testphase.rechtsinformationen.bund.de), BMJV/DigitalService; "
             "test phase, data set incomplete. Court decisions are official works (§ 5 UrhG). API: 600 requests "
             "per minute per IP."),
    RII: ("Rechtsprechung im Internet (www.rechtsprechung-im-internet.de), BMJV/Bundesamt für Justiz: selected "
          "federal court decisions since 2010, anonymised, in all formats free to use and re-use; updated daily."),
}
_DOC_NUMBER = re.compile(r"^[A-Z]{4}[0-9]{9}$")
_RII_LINK = re.compile(r"^https?://www\.rechtsprechung-im-internet\.de/jportal/docs/bsjrs/jb-([A-Za-z0-9]{4,40})\.zip$")
_MEMBER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,200}$")
MAX_MEMBERS, MAX_MEMBER_BYTES = 20, 20 * 1024 * 1024
# NeuRIS search: at most this many result pages per search (#207, Paket 13; einstieg-abruf-3). A search that needs
# more ends with what it has and says so; at the usual page size of up to 100 this is far above any --max-results.
MAX_PAGES = 20


def neuris_policy(max_bytes: int = 32 * 1024 * 1024) -> FetchPolicy:
    # 600/min allowed; stay at about 2 per second.
    return FetchPolicy(allowed_hosts=frozenset({"testphase.rechtsinformationen.bund.de"}), max_bytes=max_bytes,
                       timeout=60, max_retries=3, min_interval=0.5, backoff=5, max_backoff=60)


def rii_policy(max_bytes: int = 200 * 1024 * 1024) -> FetchPolicy:
    return FetchPolicy(allowed_hosts=frozenset({"www.rechtsprechung-im-internet.de"}), max_bytes=max_bytes,
                       timeout=60, max_retries=1, min_interval=1.0, backoff=5, max_backoff=60)


def normalize_file_number(value: str) -> str:
    return " ".join((value or "").split()).casefold()


def file_number_parts(value: str) -> set[str]:
    """A TOC field may list several numbers, e.g. 'I R 51/23 (I R 20/18), I R 51/23, I R 20/18'."""
    return {normalize_file_number(part) for part in re.split(r"[,;()]", value or "") if part.strip()}


def _iso(value: str | None) -> str | None:
    """'20100108' or '2010-01-08' -> '2010-01-08'; anything else -> None."""
    digits = re.sub(r"[^0-9]", "", value or "")
    if len(digits) != 8:
        return None
    try:
        return date(int(digits[:4]), int(digits[4:6]), int(digits[6:])).isoformat()
    except ValueError:
        return None


def xml_text(content: bytes) -> str:
    """All character data of an XML document (safe parser: no DTD, no entities, no network)."""
    try:
        root = etree.fromstring(content, _safe_parser())
    except etree.LxmlError as error:
        raise ValueError(f"not well-formed XML ({type(error).__name__})") from None
    return " ".join(" ".join(t.split()) for t in root.itertext() if t.strip())


# -- NeuRIS ---------------------------------------------------------------------

class NeurisConnector:
    provider = NEURIS
    terms = TERMS[NEURIS]

    def __init__(self, fetcher: Fetcher):
        self.fetcher = fetcher
        self.stats: list[str] = []

    def fetch(self, part: Part) -> Fetched:
        return self.fetcher.get(part.url, headers={"Accept": "application/json" if part.record_kind == "decision"
                                                   else "application/xml"})

    def search(self, query: str | None = None, *, court: str | None = None, date_from: str | None = None,
               date_to: str | None = None, file_number: str | None = None, doc_type: str | None = None,
               max_results: int = 20) -> list[Discovered]:
        params = {k: v for k, v in (("searchTerm", query), ("court", court), ("dateFrom", date_from),
                                    ("dateTo", date_to), ("fileNumber", file_number), ("type", doc_type)) if v}
        if not params:
            raise ValueError("give a search term, court, date range or file number")
        if any(len(str(v)) > 300 for v in params.values()):
            raise ValueError("search parameters are limited to 300 characters")
        size = max(1, min(100, max_results))
        url = f"{NEURIS_BASE}/v1/rechtsprechung?" + urllib.parse.urlencode({**params, "size": size, "pageIndex": 0})
        found, total, pages, seen, ended = [], 0, 0, set(), ""
        while url and len(found) < max_results:
            if pages >= MAX_PAGES:
                ended = f"; stopped after {MAX_PAGES} pages, the search may have more results (narrow it)"
                break
            if url in seen:   # the server named a page it already gave: following it would never end
                ended = "; stopped: the service named a page it had already sent"
                break
            seen.add(url)
            pages += 1
            data = json_body(self.fetcher.get(url, headers={"Accept": "application/json"}), "NeuRIS search")
            if not isinstance(data, dict) or not isinstance(data.get("member"), list):
                raise InvalidResponse("NeuRIS search: response lacks 'member'")
            total = data.get("totalItems") if isinstance(data.get("totalItems"), int) else total
            for member in data["member"]:
                item = member.get("item") if isinstance(member, dict) else None
                if isinstance(item, dict) and _DOC_NUMBER.match(str(item.get("documentNumber", ""))):
                    matches = member.get("textMatches")
                    found.append(self.discovered(item, matches if isinstance(matches, list) else [], query))
            view = data.get("view")
            nxt = view.get("next") if isinstance(view, dict) else None
            url = urllib.parse.urljoin(NEURIS_BASE, nxt) if isinstance(nxt, str) and nxt.startswith("/v1/") else None
        self.stats.append(f"NeuRIS /v1/rechtsprechung {params}: {total} found, {min(len(found), max_results)} taken"
                          + ended)
        return found[:max_results]

    def discovered(self, item: dict, matches: list, query: str | None) -> Discovered:
        doc = item["documentNumber"]
        listed = item.get("fileNumbers")
        file_numbers = [f for f in listed if isinstance(f, str)] if isinstance(listed, list) else []
        title = " ".join(x for x in (item.get("headline"), item.get("titleLine")) if isinstance(x, str) and x)
        # a text field in another format (a list, an object, a number) is passed over, like decisionDate
        text = {name: value for name, value in item.items() if isinstance(value, str)}
        metadata = {"court": text.get("courtName"), "court_type": text.get("courtType"),
                    "judicial_body": text.get("judicialBody"), "location": text.get("location"),
                    "file_numbers": file_numbers, "decision_type": text.get("documentType"),
                    "ecli": text.get("ecli"), "document_number": doc, "search_query": query,
                    "api_url": f"{NEURIS_BASE}/v1/rechtsprechung/{doc}"}
        snippets = tuple(re.sub(r"</?mark>", "", m.get("text", ""))[:300] for m in matches
                         if isinstance(m, dict) and isinstance(m.get("text"), str))[:3]
        parts = (Part("decision", f"{NEURIS_BASE}/v1/rechtsprechung/{doc}", description="NeuRIS decision metadata"),
                 Part("decision-xml", f"{NEURIS_BASE}/v1/rechtsprechung/{doc}.xml",
                      description="decision XML (LegalDocML)", metadata={"expects_text": True}))
        return Discovered(NEURIS, doc, title or doc, f"{NEURIS_BASE}/v1/rechtsprechung/{doc}.html",
                          {k: v for k, v in {"decision_date": item.get("decisionDate")}.items()
                           if v and isinstance(v, str)},
                          parts, {k: v for k, v in metadata.items() if v not in (None, [], "")}, snippets)

    def text(self, part: Part, content: bytes, content_type: str | None) -> str | None:
        return xml_text(content) if part.record_kind == "decision-xml" else None

    def extra_parts(self, part, fetched):
        return []


# -- Rechtsprechung im Internet ---------------------------------------------------

def parse_toc(content: bytes) -> list[dict]:
    """Entries of the official rii-toc.xml (gericht, entsch-datum, aktenzeichen, link, modified)."""
    try:
        root = etree.fromstring(content, _safe_parser())
    except etree.LxmlError:
        raise InvalidResponse("RII table of contents is not well-formed XML") from None
    if root.tag != "items":
        raise InvalidResponse("RII table of contents has an unexpected root element")
    entries = []
    for item in root.iter("item"):
        fields = {child.tag: (child.text or "").strip() for child in item if isinstance(child.tag, str)}
        found = _RII_LINK.match(fields.get("link", ""))
        if not found:
            continue
        entries.append({"document_id": found.group(1), "court": " ".join(fields.get("gericht", "").split()),
                        "decision_date": _iso(fields.get("entsch-datum")), "file_number": " ".join(
                            fields.get("aktenzeichen", "").split()),
                        "zip_url": RII_BASE + urllib.parse.urlsplit(fields["link"]).path,
                        "modified": fields.get("modified") or None})
    if not entries and len(root):
        raise InvalidResponse("RII table of contents contains no usable entries")
    return entries


def select(entries: list[dict], *, court: str | None = None, date_from: str | None = None,
           date_to: str | None = None, file_number: str | None = None,
           file_numbers: tuple[str, ...] = ()) -> list[dict]:
    """Filter TOC entries; court matches the start of 'gericht' (e.g. 'BFH' or 'BGH 1. Strafsenat');
    a file number matches any of the numbers listed in an entry."""
    wanted_court = (court or "").strip().casefold()
    wanted_numbers = {normalize_file_number(n) for n in (file_number, *file_numbers) if n and n.strip()}
    chosen = [e for e in entries
              if (not wanted_court or e["court"].casefold().startswith(wanted_court))
              and (not date_from or (e["decision_date"] or "") >= date_from)
              and (not date_to or (e["decision_date"] or "9999") <= date_to)
              and (not wanted_numbers or wanted_numbers & file_number_parts(e["file_number"]))]
    return sorted(chosen, key=lambda e: (e["decision_date"] or "", e["document_id"]), reverse=True)


class RIIConnector:
    provider = RII
    terms = TERMS[RII]

    def __init__(self, fetcher: Fetcher):
        self.fetcher = fetcher
        self.stats: list[str] = []

    def fetch_toc(self) -> Fetched:
        return self.fetcher.get(RII_TOC)

    def fetch(self, part: Part) -> Fetched:
        return self.fetcher.get(part.url)

    def discovered(self, entry: dict) -> Discovered:
        doc = entry["document_id"]
        title = " - ".join(x for x in (entry["court"], entry["decision_date"], entry["file_number"]) if x)
        link = f"{RII_BASE}/jportal/?quelle=jlink&docid={doc}&psml=bsjrsprod.psml&max=true"
        metadata = {"court": entry["court"], "file_numbers": [entry["file_number"]] if entry["file_number"] else [],
                    "document_number": doc, "zip_url": entry["zip_url"], "toc_modified": entry["modified"]}
        return Discovered(RII, doc, title or doc, link,
                          {k: v for k, v in {"decision_date": entry["decision_date"]}.items() if v},
                          (Part("decision-zip", entry["zip_url"], entry["modified"], description="decision ZIP"),),
                          {k: v for k, v in metadata.items() if v not in (None, [], "")})

    def extra_parts(self, part: Part, fetched: Fetched) -> list[tuple[Part, bytes, str | None]]:
        """The XML documents inside a decision ZIP, stored as originals of their own."""
        if part.record_kind != "decision-zip":
            return []
        try:
            archive = zipfile.ZipFile(io.BytesIO(fetched.body))
            members = archive.infolist()
        except (zipfile.BadZipFile, ValueError):
            raise ValueError("decision ZIP is not a readable ZIP archive") from None
        if len(members) > MAX_MEMBERS:
            raise ValueError("decision ZIP has too many members")
        extracted = []
        for member in members:
            name = member.filename
            if member.is_dir() or not name.lower().endswith(".xml"):
                continue
            if not _MEMBER.match(name) or ".." in name or member.file_size > MAX_MEMBER_BYTES:
                raise ValueError("decision ZIP contains an unsafe or oversized member")
            content = archive.read(member)
            if len(content) > MAX_MEMBER_BYTES:
                raise ValueError("decision ZIP member exceeds the size limit")
            extracted.append((Part("decision-xml", f"{part.url}#{name}", part.version,
                                   description="decision XML from the ZIP",
                                   metadata={"archive_member": name, "archive_sha256": fetched.sha256,
                                             "archive_url": part.url, "expects_text": True,
                                             **decision_fields(content)}),
                              content, "application/xml"))
        if not extracted:
            raise ValueError("decision ZIP contains no XML document")
        return extracted

    def text(self, part: Part, content: bytes, content_type: str | None) -> str | None:
        return xml_text(content) if part.record_kind == "decision-xml" else None


RII_FIELDS = {"gertyp": "court_type", "gerort": "court_location", "spruchkoerper": "judicial_body",
              "entsch-datum": "decision_date", "aktenzeichen": "file_number", "doktyp": "decision_type",
              "ecli": "ecli", "doknr": "document_number"}


def decision_fields(content: bytes) -> dict:
    """Structured header fields of an RII decision XML, where present (format parsing, no interpretation)."""
    try:
        root = etree.fromstring(content, _safe_parser())
    except etree.LxmlError:
        return {}
    fields = {}
    for element in root.iter():
        if isinstance(element.tag, str) and element.tag in RII_FIELDS and RII_FIELDS[element.tag] not in fields:
            value = " ".join("".join(element.itertext()).split())
            if value:
                fields[RII_FIELDS[element.tag]] = _iso(value) if element.tag == "entsch-datum" else value
    return {"xml_fields": fields} if fields else {}
