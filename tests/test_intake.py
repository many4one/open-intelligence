"""Fallaufnahme: stored outcomes become proposed members of a case, each once, with its Fundweg."""

import dataclasses
import json
import os
import sqlite3
import time

import pytest

from open_intelligence.documents import source_text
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
    WorkspaceRegistry(root).create("fall", actor="tester", purpose="test", protection="standard")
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


def test_reading_a_member_again_is_checked_again(tmp_path):
    """A rule recorded after a member was read applies to the next read in the same process: no text
    is kept past the store's check (the hearing match read it once and then served it from a cache)."""
    from fixed_rules import FixedRules
    from open_intelligence.acquisition.common import private_file_restrictions, web_source_restrictions
    from open_intelligence.cases import hearings
    from open_intelligence.core.foundation import SourceRestrictions
    from open_intelligence.data.scope import ScopeContext
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("fall", actor="tester", purpose="test", protection="standard")
    rules = FixedRules({"bundestag-anhoerung": web_source_restrictions(True)})
    cases = CaseStore(ScopeContext.workspace(root, "fall", rules=rules))
    cases.create("f", title="Testfall", question="", actor="tester")
    text = "Stellungnahme: " + " ".join(f"wort{n}" for n in range(60))
    for provider, restrictions, label in (("bundestag-anhoerung", web_source_restrictions(True), "Anhörung"),
                                          ("local-file", private_file_restrictions(), "Register")):
        record = OriginalRecord((text + f" ({label})").encode(), provider, "document", label, "https://x.test/" + label,
                                "https://x.test/" + label, "2026-11-24T10:00:00+00:00", "text/plain", 200, {})
        stored = cases.ctx.originals().put(record, restrictions=restrictions, authority=AUTHORITY).retrieval
        method = Method.HEARING if provider == "bundestag-anhoerung" else Method.MANUAL
        cases.add("f", stored.sha256, role="source", label=label, authority=AUTHORITY, actor="tester",
                  found_by=FoundBy.of(method))
    assert [r["verdict"] for r in hearings.match(cases, "f", AUTHORITY)] == ["already in the case"]
    rules.table["bundestag-anhoerung"] = SourceRestrictions("other-purpose", frozenset({Operation.READ}))
    assert [r["verdict"] for r in hearings.match(cases, "f", AUTHORITY)] == ["no text"]


def test_a_member_is_read_through_the_case_store(cases):
    """content gives the stored original, text the member's text (its JSON field, if it names one);
    anything that cannot be read is Unreadable, whatever the cause."""
    from open_intelligence.cases.store import Unreadable
    entry = json.dumps({"statements": [{"text": "Wir fordern eine Klarstellung."}, {"text": ""}]}).encode()
    record = OriginalRecord(entry, "lobbyregister", "registerentry", "R1", "https://x.test/R1", "https://x.test/R1",
                            "2026-11-24T10:00:00+00:00", "application/json", 200, {})
    stored = context(cases.ctx.root, None).originals().put(record, restrictions=public_restrictions(),
                                                           authority=AUTHORITY).retrieval
    for n, role in ((0, "source"), (1, "hint")):
        cases.add("f", stored.sha256, role=role, label=f"S{n}", authority=AUTHORITY, actor="tester",
                  found_by=FoundBy.of(Method.MANUAL), pointer=f"/statements/{n}/text")
    with_text, empty = cases.members("f")
    assert cases.content(with_text, authority=AUTHORITY) == entry
    assert cases.text(with_text, authority=AUTHORITY) == "Wir fordern eine Klarstellung."
    with pytest.raises(Unreadable, match="no text"):
        cases.text(empty, authority=AUTHORITY)
    missing = dataclasses.replace(with_text, sha256="0" * 64)  # an original no readable partition holds
    with pytest.raises(Unreadable) as error:
        cases.content(missing, authority=AUTHORITY)
    assert error.value.member is missing


@pytest.mark.parametrize("failure", ["timeout", "oserror"])
def test_a_text_extraction_that_fails_is_unreadable(cases, monkeypatch, tmp_path, failure):
    """pdftotext running out of time, or the operating system refusing, makes the member Unreadable
    instead of escaping as a TimeoutExpired or an OSError.

    Since K3a the extraction starts its child with ``subprocess.Popen`` and watches it itself, so the two
    failures are made where they really happen: a program in the place of pdftotext that does not end, with
    the time limit lowered; and the start of the child refused by the operating system."""
    from open_intelligence.cases.store import Unreadable
    record = OriginalRecord(b"%PDF-1.4 ein Entwurf", "dip", "document", "e.pdf", "https://x.test/e.pdf",
                            "https://x.test/e.pdf", "2026-11-24T10:00:00+00:00", "application/pdf", 200, {})
    stored = context(cases.ctx.root, None).originals().put(record, restrictions=public_restrictions(),
                                                           authority=AUTHORITY).retrieval
    member = cases.add("f", stored.sha256, role="target", label="Entwurf", authority=AUTHORITY, actor="tester",
                       found_by=FoundBy.of(Method.MANUAL))

    program = tmp_path / "bin" / "pdftotext"         # stands in for pdftotext: reads nothing, does not end
    program.parent.mkdir()
    program.write_text("#!/bin/sh\nexec sleep 30\n", encoding="utf-8")
    program.chmod(0o700)
    monkeypatch.setenv("PATH", f"{program.parent}{os.pathsep}{os.environ.get('PATH', '')}")
    started = []
    start = source_text.subprocess.Popen

    def recorded(args, **kwargs):
        started.append(list(args))
        if failure == "oserror":
            raise PermissionError("no access")
        return start(args, **kwargs)
    monkeypatch.setattr(source_text.subprocess, "Popen", recorded)
    if failure == "timeout":
        monkeypatch.setattr(source_text, "TIME_LIMIT_SECONDS", 0.5)
    began = time.monotonic()
    with pytest.raises(Unreadable, match="no text"):
        cases.text(member, authority=AUTHORITY)
    # the failure came from the call the extraction really makes, and (timeout) from the limit, not the program
    assert len(started) == 1 and str(program) in started[0], started
    assert time.monotonic() - began < 20
