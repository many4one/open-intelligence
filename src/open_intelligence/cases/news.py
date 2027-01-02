"""What the official interfaces hold for a case that the case does not hold yet: first a list, then, for what a person picked, the documents.

``look`` asks DIP for the documents of the procedures (Vorgänge) the case was collected from, and the Lobbyregister with the same kind of
questions as ``case collect``. It stores nothing. ``adopt`` stores the picked items through the functions ``case collect`` uses, as proposals.

- Nothing but what stood in the list is added: of a register entry only the statements the person saw.
- A document counts as known while it is a member, whatever its status. A document taken out of the case is found again, unless it may not be
  read here; a person can set it aside. Of an original that is deleted nothing is left to know it by.
- A procedure or a printed-matter number known only from a document that may not be read here asks nothing (nor do the earlier search
  terms then, which may come from it), and a register entry of the
  case that may not be read here brings no further statement of that organisation (owner decision of 18.12.2026, #207 Paket 8).
- A search term recorded in the case is sent again only if it repeats no hidden or shared wording.
- The register itself decides what its search finds; a draft bill, a hearing or a page of a ministry is not looked for."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
import re
import sqlite3

from open_intelligence.acquisition import lobbyregister
from open_intelligence.acquisition.common import InvalidResponse
from open_intelligence.acquisition.http import FetchError
from open_intelligence.cases import collect
from open_intelligence.cases.intake import Intake, Report
from open_intelligence.cases.store import CaseError, CaseStore, Method, _typed_obstacles
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import deletion_lock

REGISTER = "lobbyregister"
MAX_PROCEDURES, MAX_QUERIES, MAX_HITS = 5, 20, 400
# what one document or one question may end with, without ending the others: no answer, or one of another shape than documented
FAILS = (FetchError, InvalidResponse, CaseError, StoreError, OSError, sqlite3.Error, ValueError, TypeError, AttributeError, LookupError)
_PROCEDURE, _MATTER = re.compile("[0-9]{1,12}"), re.compile(r"\d{1,4}/\d{1,6}")


@dataclass(frozen=True)
class Item:
    key: str                    # as the Fundweg of the member will have it
    source: str                 # "bundestag" or "lobbyregister"
    title: str
    about: str = ""             # what the document or the organisation's project is about
    day: str = ""
    link: str = ""
    statements: tuple = ()      # the new statements of a register entry: (id, day, title)
    weak: bool = False          # found by a broader search term only
    known: bool = False         # the case holds this register entry already
    found: tuple = ()           # what ``adopt`` needs


@dataclass
class Look:
    case: str
    incarnation: int
    items: list = field(default_factory=list)
    procedures: list = field(default_factory=list)      # {"id", "title", "stage"}
    asked: list = field(default_factory=list)           # what the register was asked, as ``record_search`` takes it
    matters: set = field(default_factory=set)
    terms: tuple = ()
    topics: tuple = ()
    failed: list = field(default_factory=list)          # (source, what was asked, the error)
    held_back: int = 0                                  # search terms not sent
    unasked: list = field(default_factory=list)         # sources not asked: no key, or nothing to ask with
    recorded: bool = False                              # ``asked`` stands in the case

    @property
    def complete(self) -> bool:
        return not (self.failed or self.held_back or self.unasked or any(s["note"] for s in self.asked))


def _readable(cases: CaseStore, name: str, authority) -> tuple[list, set[str]]:
    """(the members that may be shown here now, the keys of those that may not). CaseError while that is open for one."""
    members = cases.members(name)
    states = cases.show_states((m.sha256 for m in members), authority)
    if "unavailable" in states.values():
        raise CaseError("ein Dokument des Falls lässt sich gerade nicht prüfen; versuche es später noch einmal")
    hidden = [m for m in members if states[m.sha256] != "ok"]
    # a later version of a register entry is another original, so the organisation counts by its number
    keys = {m.found_by.key for m in hidden} | {f"lobbyregister:{number}" for m in hidden if (number := m.found_by.get("register_number"))}
    return [m for m in members if states[m.sha256] == "ok"], keys | _removed_and_hidden(cases, name, authority)


def _removed_and_hidden(cases: CaseStore, name: str, authority) -> set[str]:
    """The keys of the documents taken out of the case that may not be read here, by their stored copies."""
    removed = cases.removed_originals(name)
    states = cases.show_states(removed, authority)
    if "unavailable" in states.values():
        raise CaseError("ein Dokument des Falls lässt sich gerade nicht prüfen; versuche es später noch einmal")
    copies = [copy for sha256 in removed if states[sha256] != "ok" for store in cases.ctx.readable() if store.exists()
              for copy in store.list(authority=authority, sha256=sha256)]
    return {f"lobbyregister:{c.record_id}" if c.provider == REGISTER else f"dip:{c.record_kind.partition('-')[0]}:{c.record_id}" for c in copies}


def procedures_of(case: dict, members: list) -> list[str]:
    """The DIP procedures the case was collected from: its anchor, and the Fundwege of these members."""
    anchor = re.fullmatch(r"dip-vorgang:([0-9]{1,12})", str(case.get("anchor") or "").strip())
    found = [anchor[1]] if anchor else []
    found += [str(m.found_by.get("procedure") or "") for m in members if m.found_by.method is Method.DIP]
    return [one for one in dict.fromkeys(found) if _PROCEDURE.fullmatch(one)]


def earlier_topics(cases: CaseStore, name: str, authority) -> tuple[list[str], int]:
    """(the words the register was asked for this case before, how many are held back). A number is left out: it counts only while its
    document may be read (``collect.printed_matters_of``)."""
    asked = dict.fromkeys(s["query"] for s in cases.searches(name) if s["source"] == REGISTER)
    words = [q for q in asked if q.strip() and len(q) <= 200 and not q.startswith("(") and not _MATTER.fullmatch(q.strip())]
    free = [q for q in words if not _typed_obstacles(cases.ctx, authority, {"query": q})]
    return free, len(words) - len(free)


def _documents(look: Look, dip, number: str, known: set, links: set) -> dict:
    procedure, documents = dip.procedure(number)
    look.procedures.append({"id": number, "title": " ".join(str(procedure.get("titel") or "").split()),
                            "stage": str(procedure.get("beratungsstand") or "")})
    for position, item in documents:
        key = f"dip:{collect.document_kind(item)}:{item.record_id}"
        if key in known or item.link in links:
            continue
        known.add(key)
        number_of = collect._number(item)
        if position.get("vorgangsposition") in collect.BILL_VERSIONS and number_of and not number_of.startswith("zu"):
            look.matters.add(number_of)         # the register is asked for it at once, not only when the case holds it
        look.items.append(Item(key, "bundestag", collect._label(position, item), item.title, collect._date(position.get("datum")) or "",
                               item.link if item.link.startswith("https://") else "", found=(number, position, item)))
    return procedure


def _entry(entry: dict, look: Look, known: set) -> Item | None:
    """What a register entry brings that the case does not hold, or None."""
    projects = lobbyregister.regulatory_matches(entry, printed_matters=look.matters, titles=look.terms, topics=look.topics)
    if not projects:
        return None
    number = entry["registerNumber"]
    statements = []
    for index, one in lobbyregister.statements_for(entry, {p["number"] for p in projects}):
        sid = collect.statement_id(number, index, one)
        if f"lobbyregister-statement:{sid}" not in known:
            groups = one.get("recipientGroups")
            days = sorted(day for g in (groups if isinstance(groups, list) else []) if isinstance(g, dict) and (day := collect._date(g.get("sendingDate"))))
            statements.append((sid, days[0] if days else "", " ".join(str(one.get("regulatoryProjectTitle") or "").split())[:200]))
    held = f"lobbyregister:{number}" in known
    if held and not statements:
        return None
    details = entry.get("registerEntryDetails")
    link = str((details if isinstance(details, dict) else {}).get("detailsPageUrl") or "")
    return Item(f"lobbyregister:{number}", REGISTER, lobbyregister.entry_name(entry), "; ".join(" ".join(p["title"].split())[:200] for p in projects),
                max((s[1] for s in statements), default=""), link if link.startswith("https://") else "", tuple(statements),
                all(p["match"] == "topic" for p in projects), held, (number,))


def look(cases: CaseStore, name: str, *, authority, dip=None, register=None, progress=lambda step, done, total: None) -> Look:
    """What is new for the case. ``dip`` and ``register``: the connectors, None for a source that cannot be asked. One source or question
    that fails ends neither the other nor the list: ``Look.failed`` names it. Stores nothing."""
    case, seen = cases.get(name), cases.incarnation(name)
    members, hidden = _readable(cases, name, authority)
    everyone = cases.members(name)
    known, links = {m.found_by.key for m in everyone} | hidden, {m.link for m in everyone if m.link}
    found = Look(name, seen)
    procedures, titles = procedures_of(case, members), []
    if dip is None or not procedures:
        found.unasked.append("bundestag")
    else:
        for number in procedures[:MAX_PROCEDURES]:
            progress("Der Bundestag wird gefragt", 0, 0)
            try:
                titles.append(_documents(found, dip, number, known, links))
            except FAILS as error:
                found.failed.append(("bundestag", f"Vorgang {number}", error))
        if len(procedures) > MAX_PROCEDURES:
            found.failed.append(("bundestag", f"{len(procedures) - MAX_PROCEDURES} weitere Vorgänge", None))
    found.matters |= collect.printed_matters_of(cases, name, authority)
    found.terms = tuple(dict.fromkeys(term for one in titles for term in collect.law_terms(one)))
    earlier, found.held_back = earlier_topics(cases, name, authority)
    if set(procedures_of({}, everyone)) - set(procedures):
        earlier, found.held_back = [], found.held_back + len(earlier)
    found.topics = tuple(q for q in earlier if q not in found.terms)
    queries = [*sorted(found.matters), *found.terms, *found.topics]
    if register is None or not queries:
        found.unasked.append(REGISTER)
        return found
    entries: dict[str, dict] = {}
    for at, query in enumerate(queries[:MAX_QUERIES]):
        progress("Das Lobbyregister wird gefragt", at, len(queries[:MAX_QUERIES]))
        try:
            hits = register.search(query, limit=MAX_HITS)
        except FAILS as error:
            found.failed.append((REGISTER, query, error))
            found.asked.append({"query": query, "found": None, "taken": 0, "note": f"failed: {type(error).__name__}"})
            continue
        total = register.searches[-1]["found"]
        found.asked.append({"query": query, "found": total, "taken": len(hits), "note": "cut off" if total > len(hits) else ""})
        entries.update({hit["registerNumber"]: hit for hit in hits})
    if len(queries) > MAX_QUERIES:
        found.failed.append((REGISTER, f"{len(queries) - MAX_QUERIES} weitere Suchwörter", None))
        found.asked += [{"query": query, "found": None, "taken": 0, "note": "failed: not asked, too many terms"} for query in queries[MAX_QUERIES:]]
    for number, entry in entries.items():
        if f"lobbyregister:{number}" in hidden:
            continue
        try:
            if (item := _entry(entry, found, known)) is not None:
                found.items.append(item)
        except FAILS as error:
            found.failed.append((REGISTER, f"Eintrag {number}", error))
    found.items.sort(key=lambda item: item.day, reverse=True)
    return found


def without(seen: Look, aside) -> Look:
    """``seen`` without what a person set aside (keys of items and statements). A register entry set aside comes back with a statement
    that was not."""
    items = []
    for item in seen.items:
        statements = tuple(s for s in item.statements if f"lobbyregister-statement:{s[0]}" not in aside)
        if statements or item.key not in aside and not (item.statements and item.known):
            items.append(replace(item, statements=statements))
    return replace(seen, items=items)


def keys_of(item: Item) -> list[str]:
    return [item.key, *(f"lobbyregister-statement:{s[0]}" for s in item.statements)]


@dataclass
class Adopted:
    report: Report
    members: list                                       # the new members
    failed: list = field(default_factory=list)          # (title, the error)


def adopt(cases: CaseStore, seen: Look, keys, store, *, authority, actor: str, dip=None, register=None,
          progress=lambda step, done, total: None) -> Adopted:
    """Store the items of ``seen`` with these ``keys`` and add them to the case as proposals. One that fails does not end the rest."""
    picked = [item for item in seen.items if item.key in set(keys)]
    if not picked or len(picked) != len(set(keys)):
        raise CaseError("diese Auswahl steht nicht in der Liste; sieh neu nach")
    cases.get(seen.case)
    cases.same_incarnation(seen.case, seen.incarnation)
    before = {m.id for m in cases.members(seen.case)}
    intake = Intake(cases, seen.case, authority=authority, actor=actor, incarnation=seen.incarnation)
    done = Adopted(intake.report, [])
    for at, item in enumerate(picked):
        progress("Dokumente werden geholt", at, len(picked))
        cases.same_incarnation(seen.case, seen.incarnation)
        try:
            if item.source == "bundestag":
                number, position, document = item.found
                collect.propose_document(intake, dip, store, position, document, procedure_id=number, text_needed=True)
                continue
            if item.key in _readable(cases, seen.case, authority)[1]:       # blocked since the list was made
                intake.problem("a document found here is blocked here; it is not added to the case")
                continue
            entry = register.entry(item.found[0])
            projects = lobbyregister.regulatory_matches(entry, printed_matters=seen.matters, titles=seen.terms, topics=seen.topics)
            wanted = {sid for sid, _, _ in item.statements}
            there = {collect.statement_id(entry["registerNumber"], index, one)
                     for index, one in lobbyregister.statements_for(entry, {p["number"] for p in projects})}
            if not projects or wanted - there:
                done.failed.append((item.title, None))      # the entry changed since the list was made
            if projects:
                collect.propose_entry(intake, register, store, entry, projects, only=wanted)
        except FAILS as error:
            done.failed.append((item.title, error))
    with deletion_lock(cases.ctx.root, exclusive=False):
        cases.same_incarnation(seen.case, seen.incarnation)
        done.members = [m for m in cases.members(seen.case) if m.id not in before]
        if not seen.recorded and any(m.found_by.method is Method.LOBBYREGISTER for m in done.members):
            for search in seen.asked:       # what the new members rest on (``cases.coverage``), once for each list
                if not _typed_obstacles(cases.ctx, authority, {"query": search["query"]}):      # hidden since the list was made
                    cases.record_search(seen.case, source=REGISTER, actor=actor, **search)
            seen.recorded = True
    return done
