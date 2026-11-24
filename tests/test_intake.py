"""Fallaufnahme: stored outcomes become proposed members of a case, each once, with its Fundweg."""

import json
import sqlite3

import pytest

from open_intelligence.acquisition.collect import Discovered, Outcome, Part
from open_intelligence.acquisition.common import public_restrictions
from open_intelligence.cases.intake import Added, AlreadyFound, FoundOtherWay, Intake, describe
from open_intelligence.cases.store import CaseError, CaseStore, FoundBy, Method
from open_intelligence.cli_common import context
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import OperatorAuthority, OriginalRecord
from open_intelligence.data.scope import WorkspaceRegistry

AUTHORITY = OperatorAuthority("tester", "open-source-research",
                              frozenset({Operation.READ, Operation.PERSIST, Operation.PROCESS}), "test")


@pytest.fixture
def cases(tmp_path):
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("fall", actor="tester", purpose="test")
    store = CaseStore(context(root, "fall"))
    store.create("f", title="Testfall", question="", actor="tester")
    return store


def stored_part(cases, text: str, record_kind="document") -> dict:
    record = OriginalRecord(text.encode(), "dip", "document", text[:20], "https://example.test/x",
                            "https://example.test/x", "2026-11-24T10:00:00+00:00", "text/plain", 200, {})
    r = context(cases.ctx.root, None).originals().put(record, restrictions=public_restrictions(),
                                                      authority=AUTHORITY).retrieval
    return {"record_kind": record_kind, "status": "stored", "sha256": r.sha256}


def outcome(title, *parts):
    return Outcome(Discovered("dip", "1", title, "https://example.test/x", {}, (Part("document", "https://x"),)),
                   "stored", list(parts))


def test_outcomes_are_counted_and_failures_reported_under_their_title(cases):
    intake = Intake(cases, "f", authority=AUTHORITY, actor="tester")
    text = stored_part(cases, "Gesetzentwurf erster Text")
    parts = intake.stored([outcome("Gesetzentwurf", text, {"record_kind": "pdf", "status": "failed", "error": "HTTP 404"}),
                           outcome("Zweites", {"record_kind": "document", "status": "unchanged", "sha256": "f" * 64})])
    assert parts == {"document": text}  # the first stored part of each kind
    assert intake.report.stored == 1 and intake.report.problems == ["Gesetzentwurf: HTTP 404"]
    quiet = Intake(cases, "f", authority=AUTHORITY, actor="tester")
    quiet.stored([outcome("x", {"record_kind": "pdf", "status": "failed", "error": "e"})], failures=False)
    assert quiet.report.problems == []


def test_a_proposal_is_added_once_and_a_repeated_finding_is_skipped(cases):
    intake = Intake(cases, "f", authority=AUTHORITY, actor="tester")
    part = stored_part(cases, "Gesetzentwurf erster Text")
    found = FoundBy.of(Method.DIP, procedure="1", date="2026-01-01", detail="DIP-Vorgang 1")
    first = intake.propose(part, key="dip:1", role="target", label="Gesetzentwurf", found_by=found)
    assert isinstance(first, Added) and first.member.status == "proposed"
    assert first.member.found_by == found.with_(key="dip:1")
    again = intake.propose(part, key="dip:1", role="target", label="Gesetzentwurf", found_by=found)
    assert again == AlreadyFound("dip:1")
    assert intake.report.added == {"target": 1} and intake.report.skipped == 1 and intake.report.notes == []
    assert describe(intake.report) == "0 original(s) stored; added as proposed: 1 target; already in the case: 1"


def test_the_same_original_found_another_way_names_the_member_already_there(cases):
    intake = Intake(cases, "f", authority=AUTHORITY, actor="tester")
    part = stored_part(cases, "eine Stellungnahme")
    first = intake.propose(part, key="lobbyregister-statement:SG1", role="source", label="Verband: Stellungnahme",
                           found_by=FoundBy.of(Method.LOBBYREGISTER, detail="RV0000001 Reform"))
    other = intake.propose(part, key="bundestag-hearing:1", role="source", label="Verband: Anhörung",
                           found_by=FoundBy.of(Method.HEARING, detail="Finanzausschuss"))
    assert isinstance(other, FoundOtherWay) and other.member.id == first.member.id
    assert intake.report.skipped == 1 and len(cases.members("f")) == 1
    assert intake.report.notes == [f"already in the case, found another way: Verband: Anhörung is member "
                                   f"{first.member.id} (lobbyregister: RV0000001 Reform)"]


def test_the_fundweg_is_stored_as_before_and_read_back_unchanged(cases):
    """The JSON in the case database keeps its shape (method plus the fields), so stored cases stay readable."""
    part = stored_part(cases, "ein Entwurf")
    found = FoundBy.of(Method.LOBBYREGISTER, register_number="R000001", match="title", date=None,
                       regulatory_projects=["RV1"], detail="RV1 Titel")
    Intake(cases, "f", authority=AUTHORITY, actor="tester").propose(part, key="lobbyregister:R000001", role="hint",
                                                                   label="Eintrag", found_by=found)
    with sqlite3.connect(cases.ctx.directory / "cases.sqlite3") as db:
        (raw,) = db.execute("SELECT found_by FROM members").fetchone()
    assert json.loads(raw) == {"method": "lobbyregister", "register_number": "R000001", "match": "title",
                               "date": None, "regulatory_projects": ["RV1"], "detail": "RV1 Titel",
                               "key": "lobbyregister:R000001"}
    (member,) = cases.members("f")
    assert member.found_by.method is Method.LOBBYREGISTER and member.found_by.get("register_number") == "R000001"
    assert member.found_by.as_json() == json.loads(raw) and member.as_dict()["found_by"] == json.loads(raw)


def test_a_fundweg_needs_a_known_method_and_keeps_it_out_of_its_fields():
    with pytest.raises(ValueError):
        FoundBy.of("geraten")
    with pytest.raises(CaseError, match="unknown method"):
        FoundBy.from_json({"method": "geraten"})
    with pytest.raises(CaseError, match="needs a method"):
        FoundBy.from_json({"detail": "x"})
    with pytest.raises(KeyError):
        FoundBy.of(Method.MANUAL).get("method")


def test_only_the_unique_membership_counts_as_already_a_member(cases):
    """Another integrity failure of the case database is raised as it is, not hidden as a duplicate
    (and not as a StopIteration from looking for the member that does not exist)."""
    part = stored_part(cases, "ein Entwurf")
    with sqlite3.connect(cases.ctx.directory / "cases.sqlite3") as db:
        db.execute("CREATE TRIGGER refuse BEFORE INSERT ON members BEGIN SELECT RAISE(ABORT, 'refused by test'); END")
    with pytest.raises(sqlite3.IntegrityError, match="refused by test"):
        cases.add("f", part["sha256"], role="target", label="Entwurf", authority=AUTHORITY, actor="tester",
                  found_by=FoundBy.of(Method.MANUAL))
    assert cases.members("f") == []
