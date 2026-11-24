"""Fallaufnahme: how a stored retrieval becomes a proposed member of a case.

Every collector of a case (DIP procedure, Lobbyregister, draft bill, hearing, consultation) fetches
and stores originals with ``acquisition.collect.collect`` and then hands the outcomes to an
``Intake``: it counts what was stored and what failed, picks the stored part a member refers to,
adds the member as a proposal (``proposed``) with its Fundweg, and keeps the report of the run.

A member that is already in the case is never added twice. ``propose`` says which way:
``AlreadyFound`` (the same finding again, by its key) or ``FoundOtherWay`` (the same original, or
text field, already a member in this role, found another way; the report names that member).
Nothing is confirmed here: a person confirms what is compared.

Known limit: a member stores one Fundweg. A further way is only named in the run's report and is
not kept; a member must later be able to keep several Fundwege (docs/plan.md, "Spätere
Anforderungen"), which needs a migration of the case database.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from open_intelligence.cases.store import AlreadyMember, CaseStore, FoundBy, Member


@dataclass
class Report:
    stored: int = 0
    added: dict = field(default_factory=dict)
    skipped: int = 0
    problems: list = field(default_factory=list)
    notes: list = field(default_factory=list)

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


class Intake:
    """The intake of one collection run into one case."""

    def __init__(self, cases: CaseStore, name: str, *, authority, actor: str):
        self.cases, self.name, self.authority, self.actor = cases, name, authority, actor
        self.report = Report()

    def stored(self, outcomes, *, failures: bool = True) -> dict[str, dict]:
        """Count the parts these outcomes stored (and, with ``failures``, report every failed part
        under its item's title). Returns record_kind -> the first stored part (with sha256)."""
        parts = {}
        for outcome in outcomes:
            for part in outcome.parts:
                if part.get("status") == "stored":
                    self.report.stored += 1
                if part.get("status") == "failed" and failures:
                    self.report.problems.append(f"{outcome.item.title[:80]}: {part['error']}")
                if part.get("sha256"):
                    parts.setdefault(part["record_kind"], part)
        return parts

    def propose(self, part: dict, *, key: str, role: str, label: str, found_by: FoundBy, note: str = "",
                link: str = "", pointer: str = "") -> Added | AlreadyFound | FoundOtherWay:
        """Add the stored ``part`` to the case as a proposal, unless it is there already."""
        if self.cases.has(self.name, key):
            self.report.skipped += 1
            return AlreadyFound(key)
        try:
            member = self.cases.add(self.name, part["sha256"], role=role, label=label, note=note, link=link,
                                    pointer=pointer, authority=self.authority, actor=self.actor,
                                    found_by=found_by.with_(key=key), status="proposed")
        except AlreadyMember as error:
            self.report.skipped += 1
            there = error.member
            self.report.notes.append(
                f"already in the case, found another way: {label} is member {there.id} ({there.found_by.method}"
                + (f": {there.found_by.detail[:100]}" if there.found_by.detail else "") + ")")
            return FoundOtherWay(there)
        self.report.count(role)
        return Added(member)


def describe(report: Report) -> str:
    added = ", ".join(f"{n} {role}" for role, n in sorted(report.added.items())) or "nothing new"
    return f"{report.stored} original(s) stored; added as proposed: {added}; already in the case: {report.skipped}"
