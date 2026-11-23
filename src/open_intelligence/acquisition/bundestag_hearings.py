"""Public hearings of Bundestag committees (Anhörungen): the hearing page on bundestag.de.

A hearing page (``/ausschuesse/<committee>/.../<id>``, or a text-archive page of a
procedure, which may describe several hearings) names the hearing, its date, the
printed matters it is about (links to ``dserver.bundestag.de/btd/...``) and, in a side column
of headed link lists, the documents: "Tagesordnung", "Protokolle", "Sachverständigenliste"
and "Stellungnahmen" (the written statements). This connector reads those structured parts
of the page (format-specific parsing of this website, with the standard library's HTML
parser: no scripts, no external entities) and downloads the written statements only. A
document is a statement because the page lists it under the heading "Stellungnahmen", never
because of its file name.

Terms (checked 23.11.2026, https://www.bundestag.de/impressum): content of bundestag.de may be
downloaded or printed for private use only unless stated otherwise; exceptions exist for the
image database, the media library and DIP. Printed matters and plenary records are official
works (§ 5 UrhG). Written statements are works of their authors published by the committee;
they are stored for analysis in a private workspace (text and data mining, § 44b UrhG; no
machine-readable reservation was found), may be quoted (§ 51 UrhG) and must not be passed on
in full. External AI processing (ADR-066): the checked source is the imprint of bundestag.de, which
covers every page this connector reads (only bundestag.de) and has no rule on AI, so it is permitted;
a hearing page has no cover letter of its own. The statements' own text is not checked. The operator
still switches external processing on per run (ADR-039).

Each statement is identified by the hearing page and the document's ``resource/blob`` id, which
is also its version marker: a repeated collection does not download or store it again.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import datetime as dt
from html.parser import HTMLParser
import re
import urllib.parse

from open_intelligence.acquisition.collect import Discovered, Part
from open_intelligence.acquisition.common import TermsCheck, external_ai_decision, web_source_restrictions
from open_intelligence.acquisition.http import Fetched, Fetcher, FetchPolicy
from open_intelligence.core.foundation import SourceRestrictions

PROVIDER = "bundestag-anhoerung"
HOSTS = frozenset({"www.bundestag.de", "bundestag.de"})
TERMS = ("Deutscher Bundestag, öffentliche Anhörung eines Ausschusses (www.bundestag.de). Nutzungsbedingungen "
         "(Impressum, geprüft 23.11.2026): Inhalte nur für den privaten Gebrauch herunterladen oder ausdrucken; "
         "jede darüber hinausgehende Verwendung, insbesondere kommerzielle, bedarf der schriftlichen Zustimmung. "
         "Schriftliche Stellungnahmen sind Werke ihrer Verfasser: Auswertung im privaten Arbeitsbereich (Text- und "
         "Data-Mining, § 44b UrhG; kein maschinenlesbarer Vorbehalt gefunden), Zitate im Rahmen von § 51 UrhG; "
         "Volltext nicht weitergeben. Externe Modellverarbeitung: Impressum von bundestag.de geprüft, kein Verbot "
         "(ADR-066; Grundlage steht am Original); nur wenn der Betreiber sie für den Lauf freischaltet.")
STATEMENT_NOTE = ("Schriftliche Stellungnahme zu einer öffentlichen Anhörung des Bundestags (Werk der Verfasser); "
                  "nur zitieren, Volltext nicht weitergeben.")
# The check of the actual source for a rule on external AI processing (ADR-066).
IMPRINT_CHECK = TermsCheck(
    "Impressum www.bundestag.de (https://www.bundestag.de/impressum)", "2026-11-23",
    "Nutzungsbedingungen: Inhalte nur für den privaten Gebrauch herunterladen oder ausdrucken, weitere Verwendung "
    "nur mit schriftlicher Zustimmung; keine Regel zu KI oder Modellverarbeitung")


def external_ai() -> dict:
    return external_ai_decision({"imprint of bundestag.de": IMPRINT_CHECK})
SECTIONS = {"stellungnahmen": "statement", "tagesordnung": "agenda", "protokolle": "record", "protokoll": "record",
            "sachverständigenliste": "experts"}
COMMITTEES = {"a07_finanzen": "Finanzausschuss", "a11_arbeit_soziales": "Ausschuss für Arbeit und Soziales",
              "a06_recht": "Rechtsausschuss", "a09_wirtschaft": "Ausschuss für Wirtschaft und Energie"}
_MONTHS = {m: i for i, m in enumerate(("januar", "februar", "märz", "april", "mai", "juni", "juli", "august",
                                       "september", "oktober", "november", "dezember"), 1)}
_BLOB = re.compile(r"/resource/blob/(\d+)/")
_PRINTED = re.compile(r"/btd/(\d+)/\d+/(\d+)\.pdf$")


def restrictions() -> SourceRestrictions:
    return web_source_restrictions(external_ai()["permitted"])


def policy(max_bytes: int = 64 * 1024 * 1024) -> FetchPolicy:
    return FetchPolicy(allowed_hosts=HOSTS, max_bytes=max_bytes, timeout=60, max_retries=2, min_interval=1.0)


@dataclass
class Hearing:
    url: str
    hearing_id: str
    title: str = ""
    date: str | None = None            # ISO date of the hearing
    committee: str = ""
    printed_matters: list = field(default_factory=list)   # {"number", "label", "url"}
    documents: list = field(default_factory=list)         # {"section", "kind", "label", "url", "blob", "group"}
    groups: list = field(default_factory=list)            # per hearing on the page: {"topic", "date"}

    @property
    def statements(self) -> list[dict]:
        return [d for d in self.documents if d["kind"] == "statement"]

    @property
    def basis_needs_text(self) -> bool:
        """Several printed matters: which one a statement addresses only its text shows."""
        return len(self.printed_matters) > 1


class _Page(HTMLParser):
    """Headings, links and a few meta fields of a hearing page."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta: dict[str, str] = {}
        self.title = ""
        self._in_h, self._h_text, self.heading = None, [], ""
        self._in_a, self._a_href, self._a_text = False, None, []
        self.links: list[tuple[str, str, str]] = []   # (heading of the list it stands in, href, text)
        self._lists: list[str] = []                   # heading above each open <ul>/<ol>
        self.text: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("script", "style"):
            self._skip += 1
        elif tag == "meta" and a.get("name") in ("date",):
            self.meta[a["name"]] = a.get("content") or ""
        elif tag in ("h1", "h2", "h3"):
            self._in_h, self._h_text = tag, []
        elif tag in ("ul", "ol"):
            self._lists.append(self.heading)
        elif tag == "a" and a.get("href"):
            self._in_a, self._a_href, self._a_text = True, a["href"], []

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self._skip:
            self._skip -= 1
        elif tag == self._in_h:
            text = " ".join("".join(self._h_text).split())
            if tag == "h1" and not self.title:
                self.title = text
            else:
                self.heading = text
            self._in_h = None
        elif tag in ("ul", "ol") and self._lists:
            self._lists.pop()
        elif tag == "a" and self._in_a:
            # only a link inside a list under a heading belongs to that heading's section
            section = self._lists[-1] if self._lists else ""
            self.links.append((section, self._a_href, " ".join("".join(self._a_text).split())))
            self._in_a = False

    def handle_data(self, data):
        if self._skip:
            return
        if self._in_h:
            self._h_text.append(data)
        if self._in_a:
            self._a_text.append(data)
        self.text.append(data)


def _iso(meta_date: str, text: str) -> str | None:
    m = re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", meta_date.strip())
    if m:
        return dt.date(int(m[3]), int(m[2]), int(m[1])).isoformat()
    m = re.search(r"Zeit:\s*\w+,\s*(\d{1,2})\.\s*([A-Za-zäÄ]+)\s+(\d{4})", text)
    if m and m[2].lower() in _MONTHS:
        return dt.date(int(m[3]), _MONTHS[m[2].lower()], int(m[1])).isoformat()
    return None


def _label(text: str) -> str:
    text = re.sub(r"\s+PDF\s*\|.*$", "", text)
    return re.sub(r"\s*\((?:Dokument|PDF)[^)]*\)\s*$", "", text).strip()


def _group_date(label: str) -> str | None:
    m = re.search(r"am (\d{1,2})\.(\d{1,2})\.(\d{4})", label)
    if m:
        return dt.date(int(m[3]), int(m[2]), int(m[1])).isoformat()
    m = re.search(r"am (\d{1,2})\.\s*([A-Za-zäÄ]+)\s+(\d{4})", label)
    if m and m[2].lower() in _MONTHS:
        return dt.date(int(m[3]), _MONTHS[m[2].lower()], int(m[1])).isoformat()
    return None


def parse(page: bytes, url: str) -> Hearing:
    """The hearing(s) described by a page of bundestag.de (raises ValueError if it lists none).

    A page may describe several hearings (a text-archive page of a procedure): each block of
    "Tagesordnung", "Protokolle", "Sachverständigenliste" and "Stellungnahmen" is one hearing
    (``group``); a new agenda after statements starts the next block. Its date comes from the
    record's label ("Wortprotokoll der 15. Sitzung am 01.12.2025"), else from the page."""
    parts = urllib.parse.urlsplit(url)
    if (parts.hostname or "") not in HOSTS:
        raise ValueError("not a page of bundestag.de")
    parser = _Page()
    parser.feed(page.decode("utf-8", errors="replace").replace("\u00ad", ""))
    text = " ".join(" ".join(parser.text).split())
    segment = next((s for s in parts.path.split("/") if re.fullmatch(r"a\d{2}_\w+", s)), "")
    named = re.search(r"Anhörung de[rs] ([A-ZÄÖÜ][\w-]*ausschuss)(?:es|s)?\b", text)
    committee = COMMITTEES.get(segment) or (named[1] if named else "")
    hearing = Hearing(url=url, hearing_id=parts.path.rstrip("/").rsplit("/", 1)[-1], title=parser.title,
                      date=_iso(parser.meta.get("date", ""), text), committee=committee or segment)
    seen, group, groups = set(), -1, []
    for heading, href, label in parser.links:
        absolute = urllib.parse.urljoin(url, href)
        target = urllib.parse.urlsplit(absolute)
        printed = _PRINTED.search(target.path) if target.hostname == "dserver.bundestag.de" else None
        if printed:
            number = f"{printed[1]}/{int(printed[2][len(printed[1]):])}"
            known = next((p for p in hearing.printed_matters if p["number"] == number), None)
            label = _label(label)
            if known is None:
                hearing.printed_matters.append({"number": number, "label": label, "url": absolute})
            elif len(label) > len(known["label"]):
                known["label"] = label
            continue
        blob = _BLOB.search(target.path)
        if not blob or (target.hostname or "") not in HOSTS or not target.path.lower().endswith(".pdf"):
            continue
        kind = SECTIONS.get(heading.strip().lower(), "other")
        if absolute in seen:
            continue
        seen.add(absolute)
        label = _label(label)
        starts = group < 0 or (kind == "agenda" and any(d["kind"] != "agenda" for d in hearing.documents
                                                         if d["group"] == group))
        if kind != "other" and starts:
            group += 1
            groups.append({"topic": "", "date": None})
        if kind == "agenda" and not groups[group]["topic"]:
            groups[group]["topic"] = re.sub(r"^TO\s+", "", label)
        if kind == "record" and not groups[group]["date"]:
            groups[group]["date"] = _group_date(label)
        hearing.documents.append({"section": heading, "kind": kind, "label": label, "url": absolute,
                                  "blob": blob[1], "group": max(group, 0)})
    if not hearing.documents and not hearing.printed_matters:
        raise ValueError("the page lists no hearing documents")
    hearing.groups = groups or [{"topic": "", "date": None}]
    if hearing.groups[0]["date"] is None:
        hearing.groups[0]["date"] = hearing.date
    if len(hearing.groups) == 1:
        hearing.groups[0]["topic"] = hearing.groups[0]["topic"] or hearing.title
    return hearing


class HearingConnector:
    provider = PROVIDER
    terms = TERMS

    def __init__(self, fetcher: Fetcher):
        self.fetcher = fetcher
        self._headers = {"User-Agent": "OpenIntelligence/0.1 (+https://github.com/many4one/open-intelligence)"}

    def page(self, url: str) -> tuple[Hearing, Fetched]:
        fetched = self.fetcher.get(url, headers=self._headers)
        return parse(fetched.body, fetched.final_url or url), fetched

    def fetch(self, part: Part) -> Fetched:
        fetched = self.fetcher.get(part.url, headers=self._headers)
        if not fetched.body.startswith(b"%PDF-"):  # checked here: a failed fetch stores nothing
            raise ValueError("response is not a PDF document")
        return fetched

    def discovered(self, hearing: Hearing) -> list[Discovered]:
        """One document per written statement (only those listed under "Stellungnahmen")."""
        common = {"hearing_url": hearing.url, "hearing_title": hearing.title, "hearing_date": hearing.date,
                  "committee": hearing.committee, "printed_matters": hearing.printed_matters,
                  "basis_needs_text": hearing.basis_needs_text}
        found = []
        for d in hearing.statements:
            group = hearing.groups[d["group"]] if d["group"] < len(hearing.groups) else {"topic": "", "date": None}
            date = group["date"] or hearing.date
            found.append(Discovered(
                PROVIDER, f"{hearing.hearing_id}/{d['blob']}", d["label"], d["url"],
                {k: v for k, v in {"hearing_date": date}.items() if v},
                (Part("hearing-statement", d["url"], f"blob:{d['blob']}", description="written statement (PDF)",
                      metadata={"expects_text": True}),),
                {**common, "hearing_date": date, "hearing_topic": group["topic"], "hearing_block": d["group"],
                 "hearings_on_page": len(hearing.groups), "author": d["label"], "section": d["section"],
                 "blob": d["blob"], "full_text_disclosure": False, "external_ai": external_ai()}))
        return found

    def text(self, part, content, content_type):
        return None

    def extra_parts(self, part, fetched):
        return []
