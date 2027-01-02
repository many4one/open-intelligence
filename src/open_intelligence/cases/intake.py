"""Fallaufnahme: how a stored retrieval becomes a proposed member of a case.

Every collector of a case (DIP procedure, Lobbyregister, draft bill, hearing, consultation) fetches
and stores originals with ``acquisition.collect.collect`` and then hands the outcomes to an
``Intake``: it counts what was stored and what failed, picks the stored part a member refers to,
adds the member as a proposal (``proposed``) with its Fundweg, and keeps the report of the run.

A member that is already in the case is never added twice. ``propose`` says which way:
``AlreadyFound`` (the same finding again, by its key) or ``FoundOtherWay`` (the same original, or
text field, already a member in this role, found another way; the report names that member).
Nothing is confirmed here: a person confirms what is compared.

A finding found again whose stored part is not the member's (the source has a newer version) never exchanges
the member: the run's report names it (``Report.newer``, one note per member, ``cases.versions``), so the person
decides whether to remove the member and collect the newer version. At the end of a run ``finish`` names every
other member of the case whose source now has a newer stored version, so also one the run did not find again
(a register statement the newly stored entry no longer contains, a document no longer listed).

An original that may not be read in this scope now (blocked, withdrawn, refused by its rules) is never added, and
one that is a member already is not found again either (``CaseStore.check_readable``, before the key is looked
up): ``propose`` answers ``Refused`` and records it as a problem of this one document, once per original and state
and naming nothing of it (no title, label or SHA-256; Paket 8), and the run goes on with the rest (it ends as
partial).

Known limit: a member stores one Fundweg. A further way is only named in the run's report and is
not kept; a member must later be able to keep several Fundwege (docs/plan.md, "Spätere
Anforderungen"), which needs a migration of the case database.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from open_intelligence.cases import versions
from open_intelligence.cases.store import AlreadyMember, CaseStore, FoundBy, Member, NotReadableHere


@dataclass
class Report:
    stored: int = 0
    added: dict = field(default_factory=dict)
    skipped: int = 0
    problems: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    newer: list = field(default_factory=list)   # cases.versions.Newer of members found again

    def count(self, role: str) -> None:
        self.added[role] = self.added.get(role, 0) + 1


@dataclass(frozen=True)
class Added:
    member: Member


@dataclass(frozen=True)
class AlreadyFound:
    key: str


@dataclass(frozen=True)
class FoundOtherWay:
    """Already a member, found another way. The new Fundweg is reported, not stored (see module)."""
    member: Member  # the member already in the case


@dataclass(frozen=True)
class Refused:
    """Not added: the original may not be read here now. The report names it as a problem (see module)."""
    key: str
    sha256: str
    state: str


def found_here(state: str) -> str:
    """The problem line of a run for a document it found that may not be read here now: by its state alone, never
    which document (no title, label or SHA-256; owner decision 6 of 18.12.2026, #207 Paket 8)."""
    if state == "blocked":
        return "a document found here is blocked here; it is not added to the case"
    return f"a document found here may not be read here now ({state}); it is not added to the case"


class Intake:
    """The intake of one collection run into one case."""

    def __init__(self, cases: CaseStore, name: str, *, authority, actor: str, incarnation: int | None = None):
        """``incarnation``: as for ``CaseStore.add``."""
        self.incarnation = incarnation
        self.cases, self.name, self.authority, self.actor = cases, name, authority, actor
        self.report = Report()
        self._problems: set = set()   # what the problems already reported are about (``problem``)

    def stored(self, outcomes, *, failures: bool = True) -> dict[str, dict]:
        """Count the parts these outcomes stored (and, with ``failures``, report every failed part
        under its item's title). Returns record_kind -> the first stored part (with sha256)."""
        parts = {}
        for outcome in outcomes:
            for part in outcome.parts:
                if part.get("status") == "stored":
                    self.report.stored += 1
                if part.get("repaired"):   # no title: the original may be blocked here (Paket 8)
                    self.report.notes.append("a stored copy that had failed verification was replaced by the "
                                             "fresh download")
                if part.get("status") == "failed" and failures:
                    self.report.problems.append(f"{outcome.item.title[:80]}: {part['error']}")
                if part.get("sha256"):
                    parts.setdefault(part["record_kind"], part)
        return parts

    def propose(self, part: dict, *, key: str, role: str, label: str, found_by: FoundBy, note: str = "",
                link: str = "", pointer: str = "") -> Added | AlreadyFound | FoundOtherWay | Refused:
        """Add the stored ``part`` to the case as a proposal, unless it is there already. Whether its original
        may be read here now is checked first (``CaseStore.check_readable``), also for a part that is a member
        already: a refused part is ``Refused`` whatever the case holds, so nothing is taken from it (no statement,
        no draft bill a register entry names) and no newer version is named from it."""
        try:
            self.cases.check_readable(part["sha256"], self.authority)
            found = next((m for m in self.cases.members(self.name) if m.found_by.key == key), None)
            if found is not None:
                self.report.skipped += 1
                if part["sha256"] != found.sha256:
                    self._newer(found, part)
                return AlreadyFound(key)
            member = self.cases.add(self.name, part["sha256"], role=role, label=label, note=note, link=link,
                                    pointer=pointer, authority=self.authority, actor=self.actor,
                                    found_by=found_by.with_(key=key), status="proposed", incarnation=self.incarnation)
        except NotReadableHere as error:
            # one problem line per original and reason, however many of its parts or text fields were proposed
            self.problem(found_here(error.state), about=(error.sha256, error.state))
            return Refused(key, error.sha256, error.state)
        except AlreadyMember as error:
            self.report.skipped += 1
            there = error.member
            self.report.notes.append(
                f"already in the case, found another way: {label} is member {there.id} ({there.found_by.method}"
                + (f": {there.found_by.detail[:100]}" if there.found_by.detail else "") + ")")
            return FoundOtherWay(there)
        self.report.count(role)
        return Added(member)

    def problem(self, text: str, *, about=None) -> None:
        """Report a problem of one document of this run, once however often it is met: once per ``about`` (what it
        is about, e.g. an original and its state, when the text does not name it), else once per text."""
        about = ("text", text) if about is None else ("about", about)
        if about not in self._problems:
            self._problems.add(about)
            self.report.problems.append(text)

    def finish(self) -> None:
        """At the end of a run (also one a source ended half way): name every member of the case whose source has
        a newer stored version that this run has not named yet, one note per member (``versions.newer_versions``,
        with its protection: nothing about an original that may not be shown)."""
        named = {n.member.id for n in self.report.newer}
        others = [m for m in self.cases.members(self.name) if m.id not in named]
        for item in versions.newer_versions(self.cases, self.name, authority=self.authority, members=others):
            self.report.newer.append(item)
            self.report.notes.append(versions.describe(item, self.name))

    def _newer(self, member: Member, part: dict) -> None:
        """Name a member whose source now has a newer stored version (never exchange it); the part this run
        stored is one of the versions looked at, so a differing part is never passed over."""
        if any(n.member.id == member.id for n in self.report.newer):
            return
        item = versions.newer(self.cases, member, authority=self.authority, part=part)
        if item is not None:
            self.report.newer.append(item)
            self.report.notes.append(versions.describe(item, self.name))


def describe(report: Report) -> str:
    added = ", ".join(f"{n} {role}" for role, n in sorted(report.added.items())) or "nothing new"
    return f"{report.stored} original(s) stored; added as proposed: {added}; already in the case: {report.skipped}"
