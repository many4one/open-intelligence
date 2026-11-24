"""Statements from a federal ministry's consultation of associations (Verbändebeteiligung).

Since 2022 federal ministries publish, on the page of a bill, the statements that associations and
experts sent on the Referentenentwurf (with their consent). The page of the bill
(``…/Gesetzestexte/Gesetze_Gesetzesvorhaben/…/0-Gesetz.html`` at the Federal Ministry of Finance)
names the bill, the date of the draft and lists documents in sections: headings or collapsible
panels such as "Referentenentwurf", "Stellungnahmen zum Referentenentwurf", "Regierungsentwurf".

This connector reads those structured parts of a ministry page (format-specific parsing of these
websites, with the standard library's HTML parser: no scripts, no external entities) and downloads
the statements only. A document is a statement because it stands in a section whose title names
statements ("Stellungnahmen …"), never because of its file name; drafts and the ministry's own
cover letter in that section are not statements.

Terms (checked 23.11.2026, robots.txt and imprint of bundesfinanzministerium.de): robots.txt asks
general crawlers for 180 seconds between requests and does not exclude ``/Content/DE``; the connector
waits that long. It reads each site's robots.txt before the first request to that site, also of a site
a link redirects to (bmj.de now redirects to bmjv.de; the fetcher hands each redirect target to the
connector before requesting it), and fetches nothing robots.txt excludes (bmas.de, for instance, excludes
every address with a query, so its download links are not fetched) and nothing from a site whose
robots.txt asks for a longer delay or cannot be read. The
imprint says texts on the site may not be reproduced, distributed or exhibited
without the ministry's consent (laws and official notices excepted). The statements are works of their
authors, published by the ministry with their consent: they are stored for analysis in a private
workspace (text and data mining, § 44b UrhG; no machine-readable reservation found), may be
quoted (§ 51 UrhG) and are never passed on in full (``sources.NO_FULL_TEXT``, and every stored original
carries ``full_text_disclosure: false``).

External AI processing (ADR-066) is permitted for every project of a ministry whose imprint or terms
of use were checked and say nothing that forbids AI processing (``SITE_CHECKS``); a website nobody
checked is not permitted. The operator still switches external processing on per run (ADR-039).

Each statement is identified by its path on the ministry's site; the ``v=`` parameter of its download
link is the version marker, so a repeated collection does not download or store it again.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import datetime as dt
from html.parser import HTMLParser
import re
import urllib.parse

from open_intelligence.acquisition import robots
from open_intelligence.acquisition.collect import Discovered, Part
from open_intelligence.acquisition.common import TermsCheck, external_ai_decision, web_source_restrictions
from open_intelligence.acquisition.http import Fetched, Fetcher, FetchError, FetchPolicy
from open_intelligence.core.foundation import SourceRestrictions

PROVIDER = "ministerium-stellungnahme"
# Websites of federal ministries (without "www."): short name, full name. Ministries change names and
# domains; the page structure is read generically, only the BMF page was checked live.
MINISTRIES = {
    "bundesfinanzministerium.de": ("BMF", "Bundesministerium der Finanzen"),
    "bmas.de": ("BMAS", "Bundesministerium für Arbeit und Soziales"),
    "bmj.de": ("BMJ", "Bundesministerium der Justiz"),
    "bmjv.de": ("BMJV", "Bundesministerium der Justiz und für Verbraucherschutz"),
    "bundeswirtschaftsministerium.de": ("BMWE", "Bundesministerium für Wirtschaft und Energie"),
    "bmwk.de": ("BMWK", "Bundesministerium für Wirtschaft und Klimaschutz"),
    "bmi.bund.de": ("BMI", "Bundesministerium des Innern"),
    "bundesgesundheitsministerium.de": ("BMG", "Bundesministerium für Gesundheit"),
}
HOSTS = frozenset({h for host in MINISTRIES for h in (host, f"www.{host}")})
# Seconds between requests: robots.txt of bundesfinanzministerium.de asks general crawlers for 180;
# used for every ministry unless a smaller value is known to be allowed.
CRAWL_DELAY = 180.0
TERMS = ("Stellungnahme aus der Verbändebeteiligung zu einem Referentenentwurf, veröffentlicht vom federführenden "
         "Bundesministerium mit Einverständnis der Verfasser. Werk der Verfasser; laut Impressum keine Vervielfältigung "
         "oder Verbreitung ohne Zustimmung. Auswertung im privaten "
         "Arbeitsbereich (Text- und Data-Mining, § 44b UrhG; kein maschinenlesbarer Vorbehalt gefunden), Zitate im "
         "Rahmen von § 51 UrhG; Volltext nicht weitergeben. Externe Modellverarbeitung, wenn Impressum oder "
         "Nutzungsbedingungen des Ministeriums geprüft sind und kein KI-Verbot enthalten (ADR-066; Entscheidung und "
         "Grundlage stehen am Original), und nur, wenn der Betreiber sie für den Lauf freischaltet. Abruf mit 180 "
         "Sekunden "
         "Abstand (robots.txt).")
STATEMENT_NOTE = ("Stellungnahme aus der Verbändebeteiligung, veröffentlicht vom Ministerium (Werk der Verfasser); "
                  "nur zitieren, Volltext nicht weitergeben.")
# Checks of each ministry's imprint or terms of use for a rule on external AI processing (ADR-066),
# by site (without "www."). A check covers every project on that site.
SITE_CHECKS = {
    "bundesfinanzministerium.de": TermsCheck(
        "Impressum bundesfinanzministerium.de (Web/DE/Meta/Impressum/impressum.html)", "2026-11-23",
        "Urheberrechtshinweis: keine Vervielfältigung oder Verbreitung ohne Zustimmung des BMF; keine Regel zu KI "
        "oder Modellverarbeitung"),
    "bmas.de": TermsCheck(
        "Impressum bmas.de (DE/Infos/Impressum/impressum.html)", "2026-11-23",
        "Bildnachweise; Fotos und Texte der Seite, soweit nicht anders gekennzeichnet, unter CC BY-NC-ND 4.0; KI nur "
        "als Hinweis auf ein mit KI erweitertes Foto; keine Regel zu KI- oder Modellverarbeitung"),
    "bmjv.de": TermsCheck(
        "Impressum bmjv.de (DE/service/impressum/impressum_node.html)", "2026-11-23",
        "Anbieter, Haftungsausschluss und Zugriffsdaten; keine Nutzungsbedingungen für Inhalte, keine Regel zu KI oder "
        "Modellverarbeitung"),
    "bmj.de": TermsCheck(
        "Impressum bmjv.de (bmj.de leitet dorthin weiter; DE/service/impressum/impressum_node.html)", "2026-11-23",
        "Anbieter, Haftungsausschluss und Zugriffsdaten; keine Nutzungsbedingungen für Inhalte, keine Regel zu KI oder "
        "Modellverarbeitung"),
    "bundesgesundheitsministerium.de": TermsCheck(
        "Impressum bundesgesundheitsministerium.de (/impressum)", "2026-11-23",
        "Verlinkungs- und Veröffentlichungsregeln (Zitieren unverändert, mit Quellenangabe), Bildrechte; keine Regel "
        "zu KI oder Modellverarbeitung"),
}
# Not checked (23.11.2026): bmi.bund.de and bundeswirtschaftsministerium.de answer automated requests with a
# bot check, which is not circumvented; bmwk.de is the former domain of the economics ministry.
SITE_TERMS = "imprint or terms of use of the website"


def external_ai(url: str) -> dict:
    """The decision on external AI processing for statements published on the site of ``url``."""
    host = (urllib.parse.urlsplit(url).hostname or "").removeprefix("www.")
    return external_ai_decision({SITE_TERMS: SITE_CHECKS.get(host)})


_DRAFT = re.compile(r"Referentenentwurf|Regierungsentwurf|Gesetzentwurf|Verordnungsentwurf|Formulierungshilfe|"
                    r"Diskussionsentwurf|Synopse|Gesetzesbeschluss|Beschlussempfehlung", re.I)
_COVER = re.compile(r"^\s*Anschreiben\b", re.I)
_STATEMENTS = re.compile(r"Stellungnahm", re.I)
_SIZE = re.compile(r"\s*\[(?:pdf|PDF)[^\]]*\]\s*$")
_PREFIX = re.compile(r"^\s*(?:(?:Gemeinsame\s+)?Stellungnahme|Brief|Schreiben)\s+(?:an\s.+?\s(?=von\s))?"
                     r"(?:(?:der|des|von|vom|dem)\s+)?", re.I)
_DATE = re.compile(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b")


def restrictions(decision: dict) -> SourceRestrictions:
    """Restrictions for the statements of one consultation (``decision`` from ``external_ai``)."""
    return web_source_restrictions(decision["permitted"])


def policy(max_bytes: int = 64 * 1024 * 1024, min_interval: float = CRAWL_DELAY) -> FetchPolicy:
    return FetchPolicy(allowed_hosts=HOSTS, max_bytes=max_bytes, timeout=60, max_retries=2, min_interval=min_interval,
                       backoff=30, max_backoff=600)


@dataclass
class Consultation:
    url: str
    ministry: str
    ministry_short: str = ""
    title: str = ""
    draft_date: str | None = None
    # {"section", "kind", "label", "author", "url", "version", "path", "date" (the statement's, if the page gives it)}
    documents: list = field(default_factory=list)

    @property
    def statements(self) -> list[dict]:
        return [d for d in self.documents if d["kind"] == "statement"]


class _Page(HTMLParser):
    """Section titles (headings and collapsible panel buttons), links and a few text fields."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title, self.subtitle, self.section = "", "", ""
        self.dates: list[str] = []
        self.links: list[tuple[str, str, str, str]] = []   # (section, href, text, text before it in the item)
        self._item: list[str] | None = None           # text of the current list item outside links
        self._stack: list[str] = []                   # what is being read: "h1", "sub", "section", "a", "date"
        self._text: list[str] = []
        self._href = None
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        classes = (a.get("class") or "").split()
        if tag in ("script", "style"):
            self._skip += 1
        elif tag == "h1" and "sr-only" not in classes:   # screen-reader headings ("Navigation") are not the title
            self._begin("h1")
        elif tag in ("h1", "h2", "h3", "h4") or (tag in ("a", "button") and a.get("aria-controls")) or (
                tag == "div" and "accordion" in (a.get("data-slot") or "")):   # timeline items (bmas.de)
            self._begin("section")
        elif tag == "li":
            self._item = []
        elif tag == "p" and "heading" in classes and self.title and not self.subtitle:
            self._begin("sub")
        elif tag == "a" and a.get("href"):
            self._href = a["href"]
            self._begin("a")
        elif tag == "span" and "value" in classes:
            self._begin("date")

    def _begin(self, what):
        self._stack.append(what)
        self._text = []

    def handle_endtag(self, tag):
        if tag == "li":
            self._item = None
        if tag in ("script", "style") and self._skip:
            self._skip -= 1
            return
        if not self._stack:
            return
        what = self._stack[-1]
        closes = {"h1": ("h1",), "section": ("h1", "h2", "h3", "h4", "a", "button", "div"), "sub": ("p",), "a": ("a",),
                  "date": ("span",)}[what]
        if tag not in closes:
            return
        self._stack.pop()
        text = " ".join("".join(self._text).replace("\u00ad", "").split())   # soft hyphens (&shy;) out
        if what == "h1" and not self.title:
            self.title = text
        elif what == "sub":
            self.subtitle = text
        elif what == "section" and text:
            self.section = text
        elif what == "a":
            self.links.append((self.section, self._href, text,
                               " ".join("".join(self._item).split()) if self._item is not None else ""))
        elif what == "date" and _DATE.fullmatch(text):
            self.dates.append(text)

    def handle_data(self, data):
        if self._skip:
            return
        if self._stack:
            self._text.append(data)
        if self._item is not None and (not self._stack or self._stack[-1] != "a"):
            self._item.append(data)


def _iso(value: str | None) -> str | None:
    m = _DATE.fullmatch(value or "")
    return dt.date(int(m[3]), int(m[2]), int(m[1])).isoformat() if m else None


def author_of(label: str) -> str:
    """The author named in a link label ("Stellungnahme des Gesamtverbandes … (GDV) [pdf, 1MB]")."""
    return _PREFIX.sub("", _SIZE.sub("", label)).strip() or _SIZE.sub("", label).strip()


def parse(page: bytes, url: str) -> Consultation:
    """The consultation described by a ministry's page of a bill (raises ValueError if it lists none)."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or (parts.hostname or "") not in HOSTS:
        raise ValueError("not the page of a federal ministry this connector knows (https)")
    short, ministry = MINISTRIES[parts.hostname.removeprefix("www.")]
    parser = _Page()
    parser.feed(page.decode("utf-8", errors="replace"))
    title = parser.title + (f" {parser.subtitle}" if parser.subtitle.startswith("(") else "")
    found = Consultation(url=url, ministry=ministry, ministry_short=short, title=title,
                         draft_date=_iso(parser.dates[0]) if parser.dates else None)
    seen = set()
    for section, href, label, before in parser.links:
        absolute = urllib.parse.urljoin(url, href)
        target = urllib.parse.urlsplit(absolute)
        if (target.hostname or "") != parts.hostname or not target.path.lower().endswith(".pdf"):
            continue
        if target.path in seen:
            continue
        seen.add(target.path)
        label = _SIZE.sub("", label).strip()
        if _COVER.search(label):
            kind = "cover letter"          # the ministry's letter inviting the statements
        elif _DRAFT.search(label):
            kind = "draft"
        elif _STATEMENTS.search(section):
            kind = "statement"
        elif _DRAFT.search(section):
            kind = "draft"
        else:
            kind = "other"
        version = (urllib.parse.parse_qs(target.query).get("v") or [None])[0]
        dated = _DATE.search(before)   # "17.06.2025: AKA" (bmas.de): the date the page gives the statement
        found.documents.append({"section": section, "kind": kind, "label": label, "author": author_of(label),
                                "url": absolute, "path": target.path, "version": version,
                                "date": _iso(dated[0]) if dated else None})
    if not found.documents:
        raise ValueError("the page lists no documents")
    return found


AGENT = "OpenIntelligence"


class ConsultationConnector:
    provider = PROVIDER
    terms = TERMS

    def __init__(self, fetcher: Fetcher):
        self.fetcher = fetcher
        self._headers = {"User-Agent": f"{AGENT}/0.1 (+https://github.com/many4one/open-intelligence)"}
        self._robots: dict[str, robots.Rules] = {}

    def rules(self, url: str) -> robots.Rules:
        """robots.txt of the site of ``url`` (read once per site)."""
        host = urllib.parse.urlsplit(url).hostname or ""
        if host not in self._robots:
            try:
                fetched = self.fetcher.get(f"https://{host}/robots.txt", headers=self._headers)
                rules = robots.parse(fetched.body.decode("utf-8", errors="replace"), AGENT)
            except FetchError as error:
                missing = error.status is not None and 400 <= error.status < 500
                rules = robots.Rules() if missing else robots.Rules(unreachable=True)
            self._robots[host] = rules
        return self._robots[host]

    def allowed(self, url: str) -> bool:
        return self.rules(url).allows(url)

    def _check(self, url: str) -> None:
        rules = self.rules(url)
        if rules.unreachable:
            raise ValueError("robots.txt of the site is unreachable; nothing fetched")
        if rules.crawl_delay and rules.crawl_delay > self.fetcher.policy.min_interval:
            raise ValueError(f"robots.txt asks for {rules.crawl_delay:g} s between requests, more than the "
                             f"{self.fetcher.policy.min_interval:g} s this connector waits; nothing fetched")
        if not rules.allows(url):
            raise ValueError("robots.txt of the site excludes this address; nothing fetched")

    def _check_redirect(self, url: str) -> None:
        """The same check for an address a request is redirected to (bmj.de, for instance, redirects to
        bmjv.de), made by the fetcher before it requests that address."""
        try:
            self._check(url)
        except ValueError as error:
            raise ValueError(f"redirected to {urllib.parse.urlsplit(url).hostname}: {error}") from None

    def page(self, url: str) -> tuple[Consultation, Fetched]:
        self._check(url)
        fetched = self.fetcher.get(url, headers=self._headers, before_redirect=self._check_redirect)
        return parse(fetched.body, fetched.final_url or url), fetched

    def fetch(self, part: Part) -> Fetched:
        self._check(part.url)
        fetched = self.fetcher.get(part.url, headers=self._headers, before_redirect=self._check_redirect)
        if not fetched.body.startswith(b"%PDF-"):  # checked here: a failed fetch stores nothing
            raise ValueError("response is not a PDF document")
        return fetched

    def discovered(self, consultation: Consultation, decision: dict | None = None) -> list[Discovered]:
        """One document per statement (only those in a section of statements); ``decision`` on
        external AI processing as from ``external_ai``."""
        common = {"external_ai": decision or external_ai(consultation.url), "consultation_url": consultation.url,
                  "bill": consultation.title, "ministry": consultation.ministry,
                  "ministry_short": consultation.ministry_short, "draft_date": consultation.draft_date,
                  "full_text_disclosure": False}
        return [Discovered(PROVIDER, d["path"], d["label"], d["url"],
                           {k: v for k, v in {"date": d["date"], "draft_date": consultation.draft_date}.items() if v},
                           (Part("consultation-statement", d["url"], f"v{d['version']}" if d["version"] else None,
                                 description="statement (PDF)", metadata={"expects_text": True}),),
                           {**common, "author": d["author"], "section": d["section"], "statement_date": d["date"]})
                for d in consultation.statements]

    def text(self, part, content, content_type):
        return None

    def extra_parts(self, part, fetched):
        return []


def knows(url: str) -> bool:
    """Whether ``url`` lies on a ministry website this connector reads."""
    parts = urllib.parse.urlsplit(url)
    return parts.scheme == "https" and (parts.hostname or "") in HOSTS
