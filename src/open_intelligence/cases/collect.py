"""Collect the documents of a case from official interfaces, as proposals.

- DIP: every document a procedure (Vorgang) cites. Bill versions (Gesetzentwurf,
  Beschlussempfehlung, Gesetzesbeschluss) become targets; everything else is a hint.
- Lobbyregister: register entries whose regulatory projects (Regelungsvorhaben) refer
  to the law, found by free-text search and then checked against structured fields
  (``lobbyregister.regulatory_matches``). Each statement with text becomes a source
  (a JSON pointer into the stored entry); each entry itself becomes a hint.

Everything is added as ``proposed``; a person confirms what is compared. Each member
records how it was found. Membership says a document was collected for the question,
not that its author took part in the law.
"""

from __future__ import annotations

from dataclasses import replace
from html.parser import HTMLParser
import json
import re
import urllib.parse

from open_intelligence.acquisition import lobbyregister
from open_intelligence.acquisition.collect import Discovered, Part, collect
from open_intelligence.acquisition.common import InvalidResponse, public_restrictions
from open_intelligence.acquisition.http import Fetched, FetchError, FetchPolicy
from open_intelligence.cases.intake import Intake, Refused
from open_intelligence.cases.store import POSITION_KINDS, CaseStore, FoundBy, Method, NotReadableHere, Unreadable

# Positions (Vorgangspositionen) whose document is a version of the bill text.
BILL_VERSIONS = set(POSITION_KINDS)
STATEMENT_NOTE = ("Selbstangabe im Lobbyregister; Text der Stellungnahme wie vom Register bereitgestellt. "
                  "Kann urheberrechtlich geschützt sein; Nutzung nur im urheberrechtlich zulässigen Rahmen.")
ENTRY_NOTE = "Selbstangabe im Lobbyregister (Regelungsvorhaben); kein Beleg für Mitwirkung am Gesetz."


def _date(value) -> str | None:
    value = str(value or "")[:10]
    return value if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) else None


def _number(discovered) -> str:
    return str(discovered.metadata.get("document_number") or "")


def _label(position: dict, discovered) -> str:
    kind = discovered.metadata.get("document_kind")
    if kind == "Drucksache":
        prefix = "BT-Drs." if discovered.metadata.get("publisher") == "BT" else "BR-Drs."
    else:
        prefix = "BT-PlPr." if position.get("zuordnung") == "BT" else "BR-PlPr."
    date = str(position.get("datum") or discovered.dates.get("document_date") or "")
    return f"{position.get('vorgangsposition')}, {prefix} {_number(discovered)} ({date})"


class NoText(InvalidResponse):
    """A version of a bill whose text DIP does not give now."""


def document_kind(item) -> str:
    return "drucksache" if item.metadata.get("document_kind") == "Drucksache" else "plenarprotokoll"


def propose_document(intake: Intake, connector, store, position: dict, item, *, procedure_id: str,
                     text_needed: bool = False) -> None:
    """Store one document a procedure cites and add it to the case. ``text_needed``: a version of the bill without text is not added
    (``NoText``), so it can be fetched again; else it becomes a hint."""
    outcomes = collect(store, connector, [item], authority=intake.authority, restrictions=public_restrictions(),
                       max_documents=1)
    parts = intake.stored(outcomes)
    number = _number(item)
    bill = position.get("vorgangsposition") in BILL_VERSIONS and not number.startswith("zu")
    # Text for comparison: the official PDF (page numbers), else DIP's full text; a bill
    # version with neither stays a hint (its metadata alone cannot be compared).
    kind = document_kind(item)
    text_part = parts.get(f"{kind}-pdf") or parts.get(f"{kind}-text")
    chosen = text_part or parts.get(kind)
    if text_needed and bill and text_part is None:
        raise NoText(f"{number}: no text")
    if chosen is None:
        intake.report.problems.append(f"{item.title[:80]}: nothing stored")
        return
    intake.propose(chosen, key=f"dip:{kind}:{item.record_id}", role="target" if bill and text_part else "hint",
                   label=_label(position, item), link=item.link if item.link.startswith("https://") else "",
                   found_by=FoundBy.of(Method.DIP, procedure=procedure_id, date=_date(position.get("datum")),
                                       position=position.get("vorgangsposition"), detail=
                                       f"DIP-Vorgang {procedure_id}: {position.get('vorgangsposition')} "
                                       f"({position.get('zuordnung')})"))


def collect_dip(intake: Intake, connector, store, *, procedure_id: str) -> dict:
    """Store the procedure's documents and add them to the case. Returns the procedure."""
    procedure, documents = connector.procedure(procedure_id)
    for position, item in documents:
        propose_document(intake, connector, store, position, item, procedure_id=procedure_id)
    return procedure


def law_terms(procedure: dict) -> tuple[str, ...]:
    """Short titles and abbreviations of the law as DIP states them in parentheses, in the
    procedure's title (``(Standortfördergesetz - StoFöG)``, ``(Altersvorsorgereformgesetz)``)
    or its abstract (``(Strom-Versorgungssicherheits- und Kapazitätengesetz – StromVKG)``)."""
    found = []
    for field in ("titel", "abstract"):
        text = re.sub(r"<[^>]+>", "", str(procedure.get(field) or ""))
        text = text.replace("&ndash;", "–").replace("&nbsp;", " ")
        for match in re.finditer(r"\(([^()]{5,120}?[Gg]esetz)(?:\s*[–-]\s*([A-Za-zÄÖÜäöü0-9-]{3,20}))?\)", text):
            found += [" ".join(match.group(1).split()), *([match.group(2)] if match.group(2) else [])]
    return tuple(dict.fromkeys(found))


def statement_id(number: str, index: int, statement: dict) -> str:
    return str(statement.get("statementNumber") or f"{number}/{index}")


def propose_entry(intake: Intake, connector, store, entry: dict, projects: list[dict], *,
                  only: set[str] | None = None) -> list[dict]:
    """Store a fetched register entry and add it and the statements of these ``projects`` to the case (``only``: none
    but the statements of these ids). Returns the draft bills the entry names for them."""
    report, number = intake.report, entry["registerNumber"]
    outcomes = collect(store, connector, connector.discovered(entry), authority=intake.authority,
                       restrictions=public_restrictions(), max_documents=1)
    stored = intake.stored(outcomes, failures=False).get("registerentry")
    if stored is None:
        report.problems.append(f"{number}: register entry not stored")
        return []
    org = lobbyregister.entry_name(entry)
    strongest = next(m for m in ("printed-matter", "title", "topic") if any(p["match"] == m for p in projects))
    project_text = "; ".join(f"{p['number']} {p['title'][:100]} ({p['evidence']})" for p in projects)
    base = FoundBy.of(Method.LOBBYREGISTER, register_number=number, match=strongest,
                      regulatory_projects=[p["number"] for p in projects])
    link = entry.get("registerEntryDetails", {}).get("detailsPageUrl") or ""
    entered = intake.propose(stored, key=f"lobbyregister:{number}", role="hint",
                             label=f"Lobbyregister {number}: {org}", note=ENTRY_NOTE,
                             link=link if link.startswith("https://") else "", found_by=base.with_(detail=project_text))
    if isinstance(entered, Refused):
        return []  # the entry may not be read here: none of its statements, and no draft bill it names
    for index, statement in lobbyregister.statements_for(entry, {p["number"] for p in projects}):
        text = (statement.get("text") or {}).get("text") if isinstance(statement.get("text"), dict) else None
        dates = sorted(g.get("sendingDate") for g in statement.get("recipientGroups") or []
                       if isinstance(g, dict) and g.get("sendingDate"))
        sid = statement_id(number, index, statement)
        if only is not None and sid not in only:
            continue
        pdf = statement.get("pdfUrl") if str(statement.get("pdfUrl") or "").startswith("https://") else ""
        label = f"{org}: Stellungnahme {dates[0] if dates else ''} ({sid})".replace("  ", " ")
        own = ({statement.get("regulatoryProjectNumber")} | {
            q.get("regulatoryProjectNumber") for q in statement.get("regulatoryProjects") or [] if isinstance(q, dict)})
        match = next(m for m in ("printed-matter", "title", "topic")
                     if any(p["match"] == m for p in projects if p["number"] in own))
        found = base.with_(match=match, statement=sid, date=_date(dates[0] if dates else None),
                           project=statement.get("regulatoryProjectNumber") or "",
                           detail=f"{statement.get('regulatoryProjectNumber')} "
                                  f"{str(statement.get('regulatoryProjectTitle') or '')[:100]}")
        if isinstance(text, str) and text.strip():
            intake.propose(stored, key=f"lobbyregister-statement:{sid}", role="source", label=label,
                           note=STATEMENT_NOTE, link=pdf, pointer=f"/statements/statements/{index}/text/text",
                           found_by=found)
        else:
            intake.propose(stored, key=f"lobbyregister-statement:{sid}", role="hint",
                           label=label + " – kein Text im Register", note=STATEMENT_NOTE, link=pdf,
                           pointer=f"/statements/statements/{index}", found_by=found)
    return draft_bills(entry, {p["number"] for p in projects})


def collect_lobbyregister(intake: Intake, connector, store, *, printed_matters: set[str], terms: tuple[str, ...],
                          max_entries: int = 100, topics: tuple[str, ...] = ()) -> list[dict]:
    """Search the register for the law's printed-matter numbers, terms and broader ``topics``,
    keep entries whose regulatory projects refer to it, store them and add statements and
    entries. A project found only by a topic is a candidate (``match: "topic"``): its statements
    are proposed sources a person confirms or removes. Every search is recorded in the case with
    the number of hits the register reports and the number looked at; a search or a candidate list
    cut off by ``max_entries`` is reported. Returns the draft bills (Referentenentwürfe) these
    entries name; nothing is fetched for them."""
    cases, name, actor, report = intake.cases, intake.name, intake.actor, intake.report
    candidates: dict[str, dict] = {}
    drafts: list[dict] = []
    queries = list(dict.fromkeys([*sorted(printed_matters), *terms, *topics]))
    for query in queries:
        try:
            results = connector.search(query, limit=max_entries)
        except (FetchError, InvalidResponse) as error:  # one slow search does not end the collection
            report.problems.append(f"Lobbyregister search '{query}': {error}")
            cases.record_search(name, source="lobbyregister", query=query, found=None, taken=0, actor=actor,
                                note=f"failed: {error}")
            continue
        logged = (getattr(connector, "searches", None) or [{}])[-1]
        found = logged.get("found") if logged.get("query") == query else None
        cut = found is not None and found > len(results)
        cases.record_search(name, source="lobbyregister", query=query, found=found, taken=len(results), actor=actor,
                            note="cut off" if cut else "")
        if cut:
            report.notes.append(f"Lobbyregister search '{query}': {found} hits, only {len(results)} looked at "
                                f"(raise --max-entries)")
        for result in results:
            number = result.get("registerNumber")
            if number not in candidates and lobbyregister.regulatory_matches(
                    result, printed_matters=printed_matters, titles=terms, topics=topics):
                candidates[number] = result
    report.notes.append(f"Lobbyregister: {len(candidates)} entries refer to the law or a topic "
                        f"(searched: {', '.join(queries)})")
    if len(candidates) > max_entries:
        report.notes.append(f"Lobbyregister: only the first {max_entries} of {len(candidates)} entries collected "
                            f"(raise --max-entries)")
        cases.record_search(name, source="lobbyregister", query="(entries referring to the law)",
                            found=len(candidates), taken=max_entries, actor=actor, note="cut off")
    for number in list(candidates)[:max_entries]:
        try:
            entry = connector.entry(number)
        except (FetchError, InvalidResponse) as error:
            report.problems.append(f"Lobbyregister entry {number}: {error}")
            continue
        projects = lobbyregister.regulatory_matches(entry, printed_matters=printed_matters, titles=terms,
                                                    topics=topics)
        if not projects:
            continue  # the current entry no longer refers to the law
        drafts += propose_entry(intake, connector, store, entry, projects)
    return drafts


DRAFT_PROVIDER = "ministry-draft-bill"
DRAFT_TERMS = ("Referentenentwurf (draft bill), published by the leading federal ministry; link as stated in the "
               "Lobbyregister (regulatoryProjects.draftBill). The connector states no licence; cite ministry, title "
               "and date.")
DRAFT_NOTE = "Referentenentwurf des federführenden Ministeriums (Link aus dem Lobbyregister)."


def draft_bills(entry: dict, project_numbers: set[str]) -> list[dict]:
    """Draft bills (Referentenentwürfe) the register names for these projects, kept only
    when the document lies on a host the register gives for that ministry (its website or the
    draft's project page; ministries change names and domains, e.g. bmwk.de)."""
    found = []
    for project in (entry.get("regulatoryProjects") or {}).get("regulatoryProjects") or []:
        if not isinstance(project, dict) or project.get("regulatoryProjectNumber") not in project_numbers:
            continue
        drafts = [project.get("draftBill")] + [m.get("migratedDraftBill") for m in project.get("printedMatters") or []
                                                if isinstance(m, dict)]
        for draft in [d for d in drafts if isinstance(d, dict)]:
            for ministry in draft.get("leadingMinistries") or []:
                url = ministry.get("draftBillDocumentUrl")
                if not (isinstance(url, str) and url.startswith("https://")):
                    continue
                host = urllib.parse.urlsplit(url).hostname or ""
                # hosts the register itself gives for this ministry: its website and the project page
                named = {(urllib.parse.urlsplit(u).hostname or "").removeprefix("www.")
                         for u in (ministry.get("url"), ministry.get("draftBillProjectUrl")) if isinstance(u, str)}
                if host.removeprefix("www.") not in named:
                    continue
                found.append({"url": url, "host": host, "title": " ".join(str(draft.get("title") or "").split()),
                              "date": _date(draft.get("publicationDate")), "ministry": ministry.get("shortTitle") or "",
                              "project_page": ministry.get("draftBillProjectUrl") or ""})
    return found


class _Links(HTMLParser):
    """The href of every <a> in a page (stdlib parser: no scripts, no external entities)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hrefs: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.hrefs += [value for name, value in attrs if name == "href" and value]


def pdf_links(page: bytes, page_url: str) -> list[str]:
    """Distinct links to a PDF (path ends in .pdf) on the page's own host, absolute, without fragment."""
    parser = _Links()
    parser.feed(page.decode("utf-8", errors="replace"))
    host = (urllib.parse.urlsplit(page_url).hostname or "").removeprefix("www.")
    found = []
    for href in parser.hrefs:
        url = urllib.parse.urldefrag(urllib.parse.urljoin(page_url, href.strip()))[0]
        parts = urllib.parse.urlsplit(url)
        if (parts.scheme == "https" and (parts.hostname or "").removeprefix("www.") == host
                and parts.path.lower().endswith(".pdf") and url not in found):
            found.append(url)
    return found


class DraftBillConnector:
    """Downloads one ministry draft-bill PDF per discovered item (hosts fixed per instance).

    The register sometimes names the ministry's page for the draft instead of the PDF (BMJV). Then
    the one PDF that page links on its own host is downloaded; the page itself is never stored.
    ``linked_from`` maps each PDF fetched this way to the page that linked it."""
    provider = DRAFT_PROVIDER
    terms = DRAFT_TERMS

    def __init__(self, fetcher_factory, hosts: set[str]):
        self.fetcher = fetcher_factory(FetchPolicy(allowed_hosts=frozenset(hosts), max_bytes=64 * 1024 * 1024,
                                                   timeout=60, max_retries=2, min_interval=1.0, backoff=5,
                                                   max_backoff=30))
        self.linked_from: dict[str, str] = {}

    def _get(self, url: str) -> Fetched:
        return self.fetcher.get(url, headers={"User-Agent": "OpenIntelligence/0.1"})

    def fetch(self, part: Part) -> Fetched:
        fetched = self._get(part.url)
        # Checked before anything is stored: a landing page (HTML) is not the draft bill.
        if fetched.body.startswith(b"%PDF-"):
            return fetched
        if "html" not in (fetched.content_type or "").lower():
            raise ValueError("response is not a PDF document; nothing stored")
        links = pdf_links(fetched.body, fetched.final_url)
        if len(links) != 1:
            found = f"several PDF links ({' '.join(links[:5])})" if links else "no PDF link on the same host"
            raise ValueError(f"response is not a PDF document but a web page with {found}; nothing stored")
        pdf = self._get(links[0])
        if not pdf.body.startswith(b"%PDF-"):
            raise ValueError(f"the PDF linked from the page is not a PDF document ({links[0]}); nothing stored")
        self.linked_from[pdf.requested_url] = fetched.final_url
        # The original comes from the PDF's URL; the page the register names is recorded on the way.
        return replace(pdf, redirects=(*fetched.redirects, fetched.final_url, *pdf.redirects))

    def text(self, part, content, content_type):
        return None

    def extra_parts(self, part, fetched):
        return []


class Drafts(list):
    """The draft bills ``stored_draft_bills`` found, and in ``problems`` one line per register entry of the case that
    may not be read here now (by its state alone: no label, no SHA-256; Paket 8)."""

    def __init__(self):
        super().__init__()
        self.problems: list[str] = []
        self.about: list = []   # what each problem is about (its original and state), for ``Intake.problem``


def stored_draft_bills(cases: CaseStore, name: str, authority) -> Drafts:
    """Draft bills named by the register entries already stored for this case (no request). Whether an entry may be
    read here now is checked first (``CaseStore.check_readable``, the rule of every collection): one that may not
    (blocked, withdrawn, refused by its rules) gives no draft bill and is named in ``Drafts.problems``; the rest go
    on. An open answer (``unavailable``) ends it with ``CaseError``; an entry that cannot be read otherwise ends it
    with ``Unreadable`` as it is, and only an entry that was read and is not JSON is said to be so."""
    drafts = Drafts()
    for member in cases.members(name):
        if member.found_by.method is not Method.LOBBYREGISTER or member.pointer or member.role != "hint":
            continue
        try:
            cases.check_readable(member.sha256, authority)
        except NotReadableHere as error:
            drafts.problems.append("a register entry of the case is blocked here; no draft bill is taken from it"
                                   if error.state == "blocked" else f"a register entry of the case may not be read "
                                   f"here now ({error.state}); no draft bill is taken from it")
            drafts.about.append((error.sha256, error.state))
            continue
        content = cases.content(member, authority=authority)   # Unreadable stays what it is
        try:
            entry = json.loads(content)
        except ValueError:
            raise Unreadable(member, "the stored register entry is not valid JSON") from None
        drafts += draft_bills(entry, set(member.found_by.get("regulatory_projects") or []))
    return drafts


def drafts_of_case(intake: Intake) -> Drafts:
    """``stored_draft_bills`` for a collection run: a register entry that may not be read here now is a problem of
    this one document in the run's report, and the run goes on."""
    drafts = stored_draft_bills(intake.cases, intake.name, intake.authority)
    for problem, about in zip(drafts.problems, drafts.about):
        intake.problem(problem, about=("draft bills", *about))
    return drafts


# Words of a bill title that say nothing about its subject.
_GENERIC = {"gesetz", "gesetzes", "gesetzen", "entwurf", "entwurfs", "änderung", "änderungen", "umsetzung", "richtlinie",
            "richtlinien", "verordnung", "verordnungen", "anpassung", "stärkung", "modernisierung", "weiterer",
            "maßnahmen", "vorschriften", "regelung", "regelungen", "einführung", "verbesserung", "rahmens", "sowie",
            "durch", "hinsichtlich", "bestimmter", "anderer", "gesetzlichen", "gesetzliche", "europäischen", "parlaments",
            "rates", "deutschen", "bundes"}


def _subject_words(title: str) -> set[str]:
    words = {w.casefold() for w in re.findall(r"[\wäöüßÄÖÜ/-]{5,}", title or "")}
    return {w[:9] for w in words if w not in _GENERIC}


def title_fits(draft_title: str, procedure_title: str) -> bool:
    """Whether a draft bill's title shares a word on its subject with the procedure's title (word
    stems; generic words such as "Gesetz", "Änderung", "Umsetzung" do not count). Without a title
    there is no evidence against it."""
    if not (draft_title or "").strip() or not (procedure_title or "").strip():
        return True
    return bool(_subject_words(draft_title) & _subject_words(procedure_title))


def collect_draft_bills(intake: Intake, drafts: list[dict], fetcher_factory, store, *,
                        procedure_title: str = "") -> None:
    unique = list({d["url"]: d for d in drafts}.values())
    if not unique:
        return
    connector = DraftBillConnector(fetcher_factory, {d["host"] for d in unique})
    for draft in unique:
        record_id = urllib.parse.urlsplit(draft["url"]).path.rsplit("/", 1)[-1][:120]
        item = Discovered(DRAFT_PROVIDER, record_id, draft["title"] or record_id, draft["url"],
                          {"publication_date": draft["date"]} if draft["date"] else {},
                          (Part("draft-bill-pdf", draft["url"], description="Referentenentwurf (PDF)"),),
                          {"ministry": draft["ministry"], "project_page": draft["project_page"]})
        outcomes = collect(store, connector, [item], authority=intake.authority, restrictions=public_restrictions(),
                           max_documents=1)
        stored = intake.stored(outcomes, failures=False).get("draft-bill-pdf")
        if stored is None:
            intake.report.problems += [f"draft bill {record_id}: {p.get('error')}" for o in outcomes for p in o.parts] or [
                f"draft bill {record_id}: not stored"]
            continue
        label = f"Referentenentwurf {draft['ministry']}".strip() + f" ({draft['date'] or 'Datum unbekannt'})"
        detail = f"{draft['title'][:140]} – named in Lobbyregister entries as draftBill"
        page = connector.linked_from.get(stored["source_url"])
        if page:
            detail += f"; the register names the page {draft['url']}, this is the PDF linked there"
        fits = title_fits(draft["title"], procedure_title)
        if not fits:  # a register entry may name the draft of another law for its project
            detail += "; Titel passt nicht zum Vorgang: nur als Hinweis aufgenommen, nicht als Fassung"
        intake.propose(stored, key=f"draft-bill:{draft['url']}", role="target" if fits else "hint", label=label,
                       note=DRAFT_NOTE, link=stored["source_url"] if page else draft["url"],
                       found_by=FoundBy.of(Method.DRAFT_BILL, date=draft["date"], detail=detail))


def printed_matters_of(cases: CaseStore, name: str, authority) -> set[str]:
    """Printed-matter numbers of the bill versions collected from DIP for this case (``found_by["printed_matter"]``
    first, kept when a person corrected the label; else the number in a label a source gave, never one a person
    typed). Only a target that may be read here now counts (``CaseStore.check_readable``): a blocked, withdrawn or
    refused original drives no search and so fetches nothing further. An open answer (``unavailable``) ends it with ``CaseError``."""
    numbers = set()
    for member in cases.members(name):
        if member.found_by.method is Method.DIP and member.role == "target":
            try:
                cases.check_readable(member.sha256, authority)
            except NotReadableHere:
                continue
            # the number kept when a person corrected the label (``CaseStore.correct``), else the one in the label
            # a source gave: a number a person typed into a label never drives a search
            match = re.search(r"Drs\. (\S+)", member.label) if member.found_by.get("label_origin") != "person" \
                else None
            number = member.found_by.get("printed_matter") or (match.group(1) if match else None)
            if number:
                numbers.add(number)
    return numbers
