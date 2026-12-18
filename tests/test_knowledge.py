"""Knowledge layer (ADR-068): claims, evidence states, assessments, text versions, history references,
links, blocking and deletion, model proposals."""

import copy
import json
import socket
import sqlite3

import pytest

from open_intelligence.data import output  # K2: the deletion identity taken before a run

from fixed_rules import FixedRules
from open_intelligence.documents import source_text
from open_intelligence.acquisition.common import (LOCAL_FILE, RESEARCH_PURPOSE, private_file_restrictions,
                                                  public_restrictions)
from open_intelligence.cases.store import CaseStore, FoundBy
from open_intelligence.cli_common import context
from open_intelligence.comparison import run as comparison
from open_intelligence.core.foundation import Operation, SourceRestrictions
from open_intelligence.data.original_store import OperatorAuthority, OriginalRecord
from open_intelligence.data.scope import ScopeContext, WorkspaceRegistry
from open_intelligence.knowledge import cli as knowledge_cli, history_refs, texts
from open_intelligence.knowledge.store import SCHEMA_VERSION, KnowledgeError, KnowledgeStore, recompute_case
from model_runs import proven
from open_intelligence.data.original_store import StoreError  # noqa: F811
from test_cases import LAW_V1, LAW_V2

AUTHORITY = OperatorAuthority("tester", "open-source-research",
                              frozenset({Operation.READ, Operation.PERSIST, Operation.PROCESS, Operation.DELETE}), "test")
STATEMENT = ("Der Verband fordert, den Kostendeckel im Standarddepot auf einen Prozentpunkt festzulegen "
             "und die Positivliste um Aktienfonds zu erweitern.")
QUOTE = "den Kostendeckel im Standarddepot auf einen Prozentpunkt festzulegen"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        pytest.fail("knowledge tried to reach the network")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


def put(root, text, name, workspace="fall"):
    record = OriginalRecord(text.encode(), "sec" if workspace is None else LOCAL_FILE, "document", name,
                            f"https://example.test/{name}", f"https://example.test/{name}",
                            "2026-11-24T10:00:00+00:00", "text/plain", 200, {})
    restrictions = public_restrictions() if workspace is None else private_file_restrictions()
    return context(root, workspace).originals().put(record, restrictions=restrictions, authority=AUTHORITY).retrieval


@pytest.fixture
def root(tmp_path):
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("fall", actor="tester", purpose="test", protection="standard")
    WorkspaceRegistry(root).create("anderer", actor="tester", purpose="test", protection="standard")
    return root


@pytest.fixture
def store(root):
    return KnowledgeStore(context(root, "fall"), AUTHORITY)


def claim_with_quote(store, root, quote=QUOTE, text="Der Verband fordert einen Kostendeckel von einem Prozentpunkt."):
    original = put(root, STATEMENT, "stellungnahme.txt")
    claim = store.add_claim(text, kind="quellenaussage", rendering="sinngemaess", actor="tester")
    evidence = store.add_quote(claim, sha256=original.sha256, quote=quote, actor="tester")
    return claim, evidence, original


def test_a_confirmed_claim_with_a_verified_quote_is_usable(store, root):
    claim, evidence, original = claim_with_quote(store, root)
    assert evidence["status"] == "verified"
    status = store.status(claim)
    assert (status["quote"], status["finding"], status["support"], status["usable"]) == ("verified", "none", "open",
                                                                                         False)
    store.assess(claim, decision="confirmed", note="steht so in der Stellungnahme", actor="tester",
                 state=status["state"])
    status = store.status(claim)
    assert (status["support"], status["usable"], status["state"]) == ("confirmed", True, 2)
    version = store.text_version(evidence["text_version"])
    assert version["original_sha256"] == original.sha256 and version["tool"] == "utf-8"
    assert store.read_text(version["id"]) == STATEMENT


def test_an_assessment_names_the_current_evidence_state(store, root):
    claim, _, original = claim_with_quote(store, root)
    with pytest.raises(KnowledgeError, match="evidence state 2, not 1"):
        store.assess(claim, decision="confirmed", note="x", actor="tester", state=1)
    with pytest.raises(KnowledgeError, match="reason"):
        store.assess(claim, decision="confirmed", note="  ", actor="tester", state=2)


def test_new_evidence_makes_a_confirmation_lapse(store, root):
    claim, _, original = claim_with_quote(store, root)
    store.assess(claim, decision="confirmed", note="belegt", actor="tester", state=2)
    store.add_quote(claim, sha256=original.sha256, quote="die Positivliste um Aktienfonds zu erweitern",
                    actor="tester", direction="context")
    status = store.status(claim)
    assert (status["state"], status["support"], status["usable"]) == (3, "review_again", False)
    store.assess(claim, decision="confirmed", note="erneut geprüft", actor="tester", state=3)
    assert store.status(claim)["usable"]


def test_replaced_and_blocked_evidence_changes_the_state(store, root):
    claim, evidence, original = claim_with_quote(store, root)
    replaced = store.add_quote(claim, sha256=original.sha256, quote="Der Verband fordert", actor="tester",
                               replaces=evidence["evidence"])
    assert [e["id"] for e in store.evidence(claim) if e["active"]] == [replaced["evidence"]]
    with pytest.raises(KnowledgeError, match="no active evidence"):
        store.add_quote(claim, sha256=original.sha256, quote="Der Verband", actor="tester",
                        replaces=evidence["evidence"])
    store.assess(claim, decision="confirmed", note="ok", actor="tester", state=store.status(claim)["state"])
    store.block("evidence", replaced["evidence"], reason="legal_requirement", actor="tester")
    status = store.status(claim)
    assert status["quote"] == "none" and status["support"] == "review_again" and not status["usable"]


def test_disagreeing_assessments_never_count_as_confirmed(store, root):
    claim, _, _ = claim_with_quote(store, root)
    store.assess(claim, decision="confirmed", note="passt", actor="anna", state=2)
    store.assess(claim, decision="rejected", note="Forderung anders gemeint", actor="ben", state=2)
    status = store.status(claim)
    assert (status["support"], status["usable"]) == ("disputed", False)
    store.assess(claim, decision="confirmed", note="nach Rücksprache", actor="ben", state=2)
    assert store.status(claim)["support"] == "confirmed"


def test_a_quote_that_is_not_found_leaves_a_hypothesis(store, root):
    claim, evidence, _ = claim_with_quote(store, root, quote="steht nirgends im Text")
    assert evidence["status"] == "not_found"
    status = store.status(claim)
    assert (status["quote"], status["effective_kind"], status["usable"]) == ("not_found", "hypothese", False)


def test_a_correction_names_the_claim_that_supersedes_it(store, root):
    claim, _, _ = claim_with_quote(store, root)
    with pytest.raises(KnowledgeError, match="replacement"):
        store.assess(claim, decision="corrected", note="ungenau", actor="tester", state=2)
    newer = store.add_claim("Der Verband fordert einen Kostendeckel von 1 %.", kind="quellenaussage",
                            rendering="sinngemaess",
                            actor="tester", supersedes=claim)
    store.assess(claim, decision="corrected", note="ungenau", actor="tester", state=2, replacement=newer)
    status = store.status(claim)
    assert status["support"] == "corrected" and status["superseded_by"] == [newer] and not status["usable"]


def test_originals_of_another_workspace_cannot_be_cited(store, root):
    hidden = put(root, STATEMENT, "geheim.txt", workspace="anderer")
    claim = store.add_claim("x y z", kind="quellenaussage", rendering="sinngemaess", actor="tester")
    with pytest.raises(source_text.OriginalError, match="no stored original"):
        store.add_quote(claim, sha256=hidden.sha256, quote="Der Verband", actor="tester")


def test_public_originals_can_be_cited_from_a_workspace(store, root):
    public = put(root, STATEMENT, "amtlich.txt", workspace=None)
    claim = store.add_claim("x y z", kind="tatsache", rendering="sinngemaess", actor="tester")
    assert store.add_quote(claim, sha256=public.sha256, quote="Der Verband", actor="tester")["status"] == "verified"


def test_a_pdf_text_version_is_kept_with_tool_version_and_pages(store, root, monkeypatch):
    original = put(root, STATEMENT, "stellungnahme.pdf")
    monkeypatch.setattr(source_text, "text_of", lambda r, c, p=None: ("Seite eins\fSeite zwei: " + STATEMENT,
                                                                     "pdftotext (reading order)"))
    monkeypatch.setattr(texts, "pdftotext_version", lambda: "pdftotext version 99.1")
    claim = store.add_claim("Forderung", kind="quellenaussage", rendering="sinngemaess", actor="tester")
    evidence = store.add_quote(claim, sha256=original.sha256, quote="Positivliste um Aktienfonds", actor="tester")
    assert evidence["page"] == 2
    version = store.text_version(evidence["text_version"])
    assert (version["tool"], version["tool_version"], version["pages"]) == ("pdftotext", "pdftotext version 99.1", 2)
    # The check repeats against the stored text, whatever the tool does today.
    monkeypatch.setattr(source_text, "text_of", lambda r, c, p=None: ("ganz anderer Text", "pdftotext (reading order)"))
    assert [o["result"] for o in store.verify(claim, actor="tester")] == ["ok"]
    assert store.reextract(version["id"])["same"] is False


def test_a_damaged_text_file_is_unavailable_not_invalid_and_recovers(store, root):
    claim, evidence, _ = claim_with_quote(store, root)
    store.assess(claim, decision="confirmed", note="x", actor="tester", state=2)
    path = store.texts / f"{store.text_version(evidence['text_version'])['sha256']}.txt"
    path.write_text("verändert")
    outcome = store.verify(claim, actor="tester")
    assert outcome[0]["result"] == "unavailable" and "does not match" in outcome[0]["detail"]
    status = store.status(claim)
    assert status["quote"] == "unavailable" and not status["usable"] and status["state"] == 2
    path.write_text(STATEMENT)  # restored from a backup: a technical problem, nothing changed
    store.verify(claim, actor="tester")
    assert store.status(claim)["usable"]


def test_a_model_may_not_write_an_einordnung_and_a_failed_run_stores_nothing(store, root):
    original = put(root, STATEMENT, "s.txt")
    run = {"provider": "ollama", "model": "qwen3.6:27b", "configuration": {"temperature": 0}, "external": False,
           "inputs": [original.sha256]}
    proposals = [{"text": "Der Verband fordert eine Ausweitung der Positivliste.", "kind": "quellenaussage",
                  "evidence": [{"sha256": original.sha256, "quote": "Positivliste um Aktienfonds"}]},
                 {"text": "Damit setzt sich die Branche durch.", "kind": "einordnung"}]
    # K1 (ADR-079, way 15): a run that names originals is stored only with the proof of the run
    run = proven(store.ctx, store.authority, run, [original.sha256], proposals=proposals)
    result = store.propose(run, proposals, actor="tester", since=output.begin(store.ctx))
    assert result["outcome"] == "failed" and store.claims() == []
    assert "Einordnung" in store.model_run(result["run"])["detail"]
    result = store.propose({**run, "outcome": "failed", "detail": "timeout"}, proposals[:1], actor="tester", since=output.begin(store.ctx))
    assert result["outcome"] == "failed" and store.claims() == []
    result = store.propose(run, proposals[:1], actor="tester", since=output.begin(store.ctx))
    claim = store.claims()[0]
    assert result["claims"] == [claim["id"]] and claim["origin"] == "model" and claim["model_run"] == result["run"]
    assert store.status(claim["id"])["support"] == "open"  # never confirmed by the run


def test_entries_link_claims_from_several_cases_and_show_contradictions(store, root):
    cases = CaseStore(context(root, "fall"))
    cases.create("altersvorsorge", title="AV", actor="tester")
    cases.create("standort", title="SF", actor="tester")
    entry = store.add_entry(kind="organisation", identity="lobbyregister:R000123", title="BVI", actor="tester")
    first = store.add_claim("BVI fordert A.", kind="quellenaussage",
                            rendering="sinngemaess", actor="tester", case="altersvorsorge")
    second = store.add_claim("BVI fordert nicht A.", kind="quellenaussage",
                             rendering="sinngemaess", actor="tester", case="standort")
    for claim in (first, second):
        store.link(("claim", str(claim)), "concerns", ("entry", "lobbyregister:R000123"), actor="tester")
    store.link(("claim", str(first)), "contradicts", ("claim", str(second)), actor="tester")
    view = store.entry_view(entry)
    assert [c["id"] for c in view["claims"]] == [first, second]
    assert view["cases"] == ["altersvorsorge", "standort"] and view["contradictions"] == [[first, second]]
    with pytest.raises(KnowledgeError, match="only claims"):
        store.link(("claim", str(first)), "contradicts", ("entry", str(entry)), actor="tester")
    with pytest.raises(KnowledgeError, match="no case"):
        store.add_claim("x y", kind="hypothese", rendering="sinngemaess", actor="tester", case="unbekannt")
    with pytest.raises(KnowledgeError, match="scheme"):
        store.add_entry(kind="organisation", identity="BVI", title="BVI", actor="tester")


# -- current source rules on every read (review of #147, finding 2) -----------------------------------

def test_a_source_restricted_later_makes_its_text_quotes_and_claims_unusable_without_prune(root):
    rules = FixedRules()
    ctx = ScopeContext.workspace(root, "fall", rules=rules)
    store = KnowledgeStore(ctx, AUTHORITY)
    claim, evidence, _ = claim_with_quote(store, root)
    store.assess(claim, decision="confirmed", note="belegt", actor="tester", state=2)
    assert store.status(claim)["usable"]
    rules.table[LOCAL_FILE] = SourceRestrictions(RESEARCH_PURPOSE, frozenset({Operation.READ}))  # no longer PERSIST
    with pytest.raises(KnowledgeError, match="not permitted"):
        store.read_text(evidence["text_version"])
    status = store.status(claim)
    assert not status["usable"] and status["quote"] == "none" and status["support"] == "review_again"
    shown = store.evidence(claim)[0]
    assert shown["quote"] is None and shown["invalidated"]["cause"] == "withdrawn"
    assert store.claim(claim)["text"] is None  # derived from the withdrawn source
    assert store.verify(claim, actor="tester") == []  # nothing active left to check
    # Lifting the restriction again does not revive the withdrawn evidence or the old confirmation.
    rules.table.clear()
    assert not store.status(claim)["usable"]


# -- hidden content on every reading path (finding 3) -------------------------------------------------

def test_a_blocked_claim_shows_no_text_quote_note_or_snapshot_anywhere(store, root, capsys):
    CaseStore(context(root, "fall")).create("f", title="F", actor="tester")
    claim, evidence, _ = claim_with_quote(store, root, text="Geheime Aussage über den Verband.")
    store.assess(claim, decision="confirmed", note=f"Zitat: {QUOTE}", actor="tester", state=2)
    entry = store.add_entry(kind="organisation", identity="lobbyregister:R1", title="Verband", actor="tester")
    store.link(("claim", str(claim)), "concerns", ("entry", str(entry)), actor="tester", note="Notiz zum Verband")
    store.block("claim", claim, reason="legal_requirement", actor="tester")
    assert store.claim(claim)["text"] is None and store.claims()[0]["text"] is None
    assert store.entry_view(entry)["claims"][0]["text"] is None
    assert all(e["quote"] is None for e in store.evidence(claim))
    assert all(a["note"] is None for a in store.assessments(claim))
    assert store.links("claim", str(claim))[0]["note"] is None
    assert not store.status(claim)["usable"]
    assert knowledge_cli.main(["show", str(claim), "--actor", "tester", "--store", str(root), "--workspace",
                               "fall"]) == 0
    assert knowledge_cli.main(["entry", "show", str(entry), "--actor", "tester", "--store", str(root),
                               "--workspace", "fall", "--json"]) == 0
    shown = capsys.readouterr().out
    assert "Geheime Aussage" not in shown and QUOTE not in shown and "[gesperrt]" in shown


def test_blocked_evidence_hides_its_quote_and_the_notes_that_judged_it(store, root):
    claim, evidence, _ = claim_with_quote(store, root)
    store.assess(claim, decision="confirmed", note=f"Zitat: {QUOTE}", actor="tester", state=2)
    store.block("text_version", evidence["text_version"], reason="legal_requirement", actor="tester")
    assert store.evidence(claim)[0]["quote"] is None
    assert store.assessments(claim)[0]["note"] is None
    # The claim may repeat what the blocked source says: hidden until a person releases its text.
    assert store.claim(claim)["text"] is None
    store.release_text(claim, actor="tester", note="wiederholt nichts")
    assert store.claim(claim)["text"]
    with pytest.raises(KnowledgeError, match="blocked"):
        store.read_text(evidence["text_version"])


def test_a_blocked_entry_shows_no_title(store, root):
    entry = store.add_entry(kind="organisation", identity="lobbyregister:R7", title="Person X", actor="tester")
    store.block("entry", entry, reason="privacy", actor="tester", delete=True)
    assert store.entry(entry)["title"] is None and store.entries()[0]["identity"] is None


def _dump(store) -> str:
    with sqlite3.connect(store.path) as db:
        return "\n".join(db.iterdump())


def test_a_deletion_leaves_no_protected_content_in_any_table_or_file(store, root):
    claim, evidence, _ = claim_with_quote(store, root, text="Der Verband will einen Deckel.")
    store.assess(claim, decision="confirmed", note=f"Zitat geprüft: „{QUOTE}“", actor="tester", state=2)
    version = store.text_version(evidence["text_version"])
    store.block("text_version", version["id"], reason="legal_requirement", actor="tester", delete=True)
    dump = _dump(store)
    assert QUOTE not in dump and "Kostendeckel" not in dump and "Positivliste" not in dump
    assert not (store.texts / f"{version['sha256']}.txt").exists()
    assert "'legal_requirement'" in dump  # the tombstone: a ground code, not content
    states = store.states(claim)
    assert states[-1]["reason"] == f"text_version {version['id']} deleted"


def test_a_deleted_claim_loses_text_quotes_notes_and_snapshots(store, root):
    t1, t2 = put(root, LAW_V1, "v1.txt", None), put(root, LAW_V2, "v2.txt", None)
    case_with_versions(root, t1, t2)
    claim = store.add_claim("Geheime Einschätzung zu § 1.", kind="tatsache",
                            rendering="sinngemaess", actor="tester", case="f")
    store.add_history(claim, designation="§ 1", version="T2", actor="tester")
    original = put(root, STATEMENT, "s.txt")
    CaseStore(context(root, "fall")).add("f", original.sha256, role="source", label="Stellungnahme",
                                         authority=AUTHORITY, actor="tester", found_by=FoundBy.of("manual"))
    store.add_quote(claim, sha256=original.sha256, quote=QUOTE, actor="tester", direction="context")
    store.assess(claim, decision="confirmed", note=f"vgl. {QUOTE}", actor="tester", state=store.status(claim)["state"])
    store.block("claim", claim, reason="legal_requirement", actor="tester", delete=True)
    dump = _dump(store)
    assert "Geheime Einschätzung" not in dump and QUOTE not in dump and "Versorgungssicherheit" not in dump
    assert store.history_ref(1)["snapshot"] is None
    with pytest.raises(KnowledgeError, match="blocked|protected"):
        store.assess(claim, decision="confirmed", note="x", actor="tester", state=store.status(claim)["state"])


# -- history references (findings 1, 4, 5) ------------------------------------------------------------

def case_with_versions(root, t1, t2, name="f"):
    cases = CaseStore(context(root, "fall"))
    cases.create(name, title="F", actor="tester")
    letter = put(root, "Brief: " + STATEMENT, f"brief-{name}.txt")
    cases.add(name, letter.sha256, role="source", label="Brief", authority=AUTHORITY, actor="tester",
              found_by=FoundBy.of("manual"))
    for original, kind, date in ((t1, "gesetzentwurf", "2026-01-01"), (t2, "gesetzesbeschluss", "2026-03-01")):
        cases.add(name, original.sha256, role="target", label=kind, authority=AUTHORITY, actor="tester",
                  found_by=FoundBy.of("manual", kind=kind, date=date))
    return cases


def test_a_manipulated_result_with_valid_checksums_gives_no_usable_claim(store, root):
    t1, t2 = put(root, LAW_V1, "v1.txt", None), put(root, LAW_V2, "v2.txt", None)
    case_with_versions(root, t1, t2)
    honest = recompute_case(store.ctx, "f", "tester")
    forged = copy.deepcopy(honest)
    step = next(c for c in forged["history"]["chains"] if c["steps"][1] and c["steps"][1]["number"] == "1")["steps"][1]
    assert step["state"] == "unverändert"
    step["state"], step["diff"] = "geändert", [{"op": "replace", "old": "Strom", "new": "Gas"}]
    claim = store.add_claim("Der Beschluss ändert § 1.", kind="tatsache",
                            rendering="sinngemaess", actor="tester", case="f")
    added = store.add_history(claim, record=forged, designation="§ 1", version="T2", actor="tester")
    assert added["checked"] is False
    with pytest.raises(KnowledgeError, match="technically verified"):
        store.assess(claim, decision="confirmed", note="laut Ergebnisdatei", actor="tester", state=2)
    store.assess(claim, decision="uncertain", note="Datei nicht geprüft", actor="tester", state=2)
    status = store.status(claim)
    assert not status["usable"]
    assert (status["finding"], status["quote"]) == ("unchecked", "none")
    assert status["effective_kind"] == "hypothese"
    outcome = store.verify(claim, actor="tester")  # the store computes the case itself
    assert outcome[0]["result"] == "changed" and outcome[0]["method"] == "recomputed"
    status = store.status(claim)
    assert status["support"] == "review_again" and status["finding"] == "none" and not status["usable"]


def test_a_computed_history_reference_is_checked_and_can_carry_a_claim(store, root):
    t1, t2 = put(root, LAW_V1, "v1.txt", None), put(root, LAW_V2, "v2.txt", None)
    case_with_versions(root, t1, t2)
    claim = store.add_claim("§ 1 bleibt im Beschluss unverändert.", kind="tatsache",
                            rendering="sinngemaess", actor="tester", case="f")
    added = store.add_history(claim, designation="§ 1", version="T2", actor="tester")
    ref = store.history_ref(added["history_ref"])
    assert added["checked"] and ref["origin"] == "recomputed" and ref["key"] == "provision|§ 1"
    assert [i["sha256"] for i in ref["inputs"]] == [t1.sha256, t2.sha256]
    assert ref["processing"]["history"] == "history-v1" and ref["snapshot"]["step"]["state"] == "unverändert"
    assert store.status(claim)["finding"] == "verified"
    store.assess(claim, decision="confirmed", note="Verlauf geprüft", actor="tester", state=2)
    assert store.status(claim)["usable"]
    assert store.verify(claim, actor="tester")[0]["result"] == "ok"
    assert store.status(claim)["usable"]


def test_the_chosen_fassung_is_bound_to_its_sha256_and_only_own_computation_counts_as_verified(store, root):
    from open_intelligence.knowledge.store import FassungChanged
    t1, t2 = put(root, LAW_V1, "v1.txt", None), put(root, LAW_V2, "v2.txt", None)
    case_with_versions(root, t1, t2)
    claim = store.add_claim("§ 1 bleibt im Beschluss unverändert.", kind="tatsache",
                            rendering="sinngemaess", actor="tester", case="f")
    # T2 is the Beschluss; naming it with the Entwurf's checksum is refused and stores nothing
    with pytest.raises(FassungChanged):
        store.add_history(claim, designation="§ 1", version="T2", version_sha256=t1.sha256, actor="tester")
    assert store.evidence(claim) == [] and store.status(claim)["finding"] == "none"
    # a genuine result computed outside the store is still only a proposal: unchecked, not usable
    record = store.compute("f", "tester")
    handed = store.add_history(claim, designation="§ 1", version="T2", version_sha256=t2.sha256, record=record,
                               actor="tester")
    assert not handed["checked"] and store.history_ref(handed["history_ref"])["origin"] == "file"
    assert store.status(claim)["finding"] == "unchecked" and not store.status(claim)["evidenced"]
    # a handed-over result naming another original for the key is refused as well
    with pytest.raises(FassungChanged):
        store.add_history(claim, designation="§ 1", version="T2", version_sha256="0" * 64, record=record,
                          actor="tester")
    # only the store's own recomputation verifies it
    outcome = store.verify(claim, actor="tester")
    assert [(o["method"], o["result"]) for o in outcome] == [("recomputed", "ok")]
    assert store.status(claim)["finding"] == "verified"
    # computed by the store with the right checksum: verified at once
    other = store.add_claim("§ 1 bleibt unverändert.", kind="tatsache",
                            rendering="sinngemaess", actor="tester", case="f")
    added = store.add_history(other, designation="§ 1", version="T2", version_sha256=t2.sha256, actor="tester")
    assert added["checked"] and store.status(other)["finding"] == "verified"


def test_withdrawing_a_fassung_makes_a_history_only_claim_unusable_and_prune_removes_its_snapshot(store, root):
    t1, t2 = put(root, LAW_V1, "v1.txt", None), put(root, LAW_V2, "v2.txt", None)
    case_with_versions(root, t1, t2)
    claim = store.add_claim("§ 1 bleibt unverändert.", kind="tatsache",
                            rendering="sinngemaess", actor="tester", case="f")
    added = store.add_history(claim, designation="§ 1", version="T2", actor="tester")
    store.assess(claim, decision="confirmed", note="geprüft", actor="tester", state=2)
    assert store.status(claim)["usable"]
    context(root, None).originals().delete(t1.retrieval_id, authority=AUTHORITY)
    status = store.status(claim)  # no prune needed
    assert not status["usable"] and status["finding"] == "none" and status["support"] == "review_again"
    assert store.history_ref(added["history_ref"])["snapshot"] is None
    found = store.prune(actor="tester")
    assert [(f["kind"], f["id"]) for f in found] == [("history_ref", added["history_ref"])]
    store.prune(actor="tester", apply=True)
    assert "Versorgungssicherheit" not in _dump(store)


def test_a_changed_finding_needs_a_new_human_review_even_after_a_later_successful_check(store, root):
    t1, t2 = put(root, LAW_V1, "v1.txt", None), put(root, LAW_V2, "v2.txt", None)
    case_with_versions(root, t1, t2)
    honest = recompute_case(store.ctx, "f", "tester")
    changed = copy.deepcopy(honest)
    step = next(c for c in changed["history"]["chains"] if c["steps"][1] and c["steps"][1]["number"] == "1")["steps"][1]
    step["state"] = "geändert"
    results = [honest, changed, honest]

    def compute(case, actor):  # what the parser computes, run after run
        result = results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result
    store = KnowledgeStore(store.ctx, AUTHORITY, compute=compute)
    claim = store.add_claim("§ 1 bleibt unverändert.", kind="tatsache",
                            rendering="sinngemaess", actor="tester", case="f")
    store.add_history(claim, designation="§ 1", version="T2", actor="tester")
    store.assess(claim, decision="confirmed", note="geprüft", actor="tester", state=2)
    assert store.status(claim)["usable"]
    assert store.verify(claim, actor="tester")[0]["result"] == "changed"
    later = store.verify(claim, actor="tester")  # the parser computes the old finding again
    status = store.status(claim)
    assert status["support"] == "review_again" and not status["usable"]
    assert later == []  # the invalidated reference is not checked back to life
    assert store.evidence(claim)[0]["invalidated"]["cause"] == "changed"


def test_a_check_that_cannot_run_is_temporary(store, root):
    t1, t2 = put(root, LAW_V1, "v1.txt", None), put(root, LAW_V2, "v2.txt", None)
    case_with_versions(root, t1, t2)
    honest = recompute_case(store.ctx, "f", "tester")
    results = [honest, source_text.OriginalError("pdftotext (Poppler) is not installed"), honest]

    def compute(case, actor):
        result = results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result
    store = KnowledgeStore(store.ctx, AUTHORITY, compute=compute)
    claim = store.add_claim("§ 1 bleibt unverändert.", kind="tatsache",
                            rendering="sinngemaess", actor="tester", case="f")
    store.add_history(claim, designation="§ 1", version="T2", actor="tester")
    store.assess(claim, decision="confirmed", note="geprüft", actor="tester", state=2)
    assert store.verify(claim, actor="tester")[0]["result"] == "unavailable"
    assert store.status(claim)["finding"] == "unavailable" and not store.status(claim)["usable"]
    assert store.verify(claim, actor="tester")[0]["result"] == "ok"
    assert store.status(claim)["usable"]


def test_find_again_follows_the_stable_key_when_ids_and_keys_move(store, root):
    t1, t2 = put(root, LAW_V1, "v1.txt", None), put(root, LAW_V2, "v2.txt", None)
    case_with_versions(root, t1, t2)
    record = recompute_case(store.ctx, "f", "tester")
    ref = history_refs.locate(record, "§ 1", "T2")
    moved = copy.deepcopy(record)
    keys = {"T1": "T5", "T2": "T6"}
    for document in moved["documents"]:
        document["key"] = keys.get(document["key"], document["key"])
    moved["history"]["versions"] = [keys[v] for v in moved["history"]["versions"]]
    for chain in moved["history"]["chains"]:
        chain["id"] = "X" + chain["id"]
        for step in chain["steps"]:   # the key inside a step's Zuordnung moves too (approved 18.12.2026, #207 Paket 7)
            if step and "link" in step:
                step["link"]["from"]["version"] = keys[step["link"]["from"]["version"]]
    assert history_refs.find_again(moved, ref) == ("ok", "unverändert")
    with pytest.raises(history_refs.HistoryRefError, match="no Vorschrift"):
        history_refs.locate(record, "§ 99", "T2")


def test_a_history_reference_needs_readable_fassungen(store, root):
    t1 = put(root, LAW_V1, "v1.txt", None)
    hidden = put(root, LAW_V2, "v2.txt", "anderer")
    record = {"format": comparison.RESULT_FORMAT, "documents": [
        {"key": "T1", "sha256": t1.sha256, "kind": "gesetzentwurf"},
        {"key": "T2", "sha256": hidden.sha256, "kind": "gesetzesbeschluss"}],
        "history": {"method": "history-v1", "versions": ["T1", "T2"], "chains": [
            {"id": "V1", "steps": [None, {"kind": "vorschrift", "article": None, "number": "1", "state": "neu"}]}]}}
    claim = store.add_claim("x y z", kind="tatsache", rendering="sinngemaess", actor="tester")
    with pytest.raises(KnowledgeError, match="not readable here"):
        store.add_history(claim, record=record, designation="§ 1", version="T2", actor="tester")


# -- command line -----------------------------------------------------------------------------------

def cli(root, *argv, capsys=None):
    code = knowledge_cli.main([*argv, "--actor", "tester", "--store", str(root), "--workspace", "fall", "--json"])
    return code, (json.loads(capsys.readouterr().out) if capsys else None)


def test_the_command_line_runs_a_claim_from_case_document_to_confirmation(root, capsys):
    original = put(root, STATEMENT, "stellungnahme.txt")
    cases = CaseStore(context(root, "fall"))
    cases.create("altersvorsorge", title="AV", actor="tester")
    cases.add("altersvorsorge", original.sha256, role="source", label="Verband", authority=AUTHORITY, actor="tester",
              found_by=FoundBy.of("manual"))
    code, out = cli(root, "claim", "add", "--text", "Der Verband fordert einen Kostendeckel.", "--kind",
                    "quellenaussage", "--rendering", "sinngemaess", "--case", "altersvorsorge", capsys=capsys)
    assert code == 0
    claim = str(out["claim"])
    code, out = cli(root, "evidence", "add", claim, "--doc", "S1", "--quote", "Kostendeckel im Standarddepot",
                    capsys=capsys)
    assert code == 0 and out["status"] == "verified"
    code, out = cli(root, "assess", claim, "--decision", "confirmed", "--note", "steht so da", "--state", "2",
                    capsys=capsys)
    assert code == 0
    code, out = cli(root, "show", claim, "--verify", capsys=capsys)
    assert code == 0 and out["status"]["usable"] and out["verified"][0]["result"] == "ok"
    assert out["evidence"][0]["quote"] == "Kostendeckel im Standarddepot"
    code, _ = cli(root, "assess", claim, "--decision", "confirmed", "--note", "x", "--state", "1")
    assert code == 2


def test_the_command_line_marks_a_history_reference_from_a_file_as_unchecked(root, tmp_path, capsys):
    t1, t2 = put(root, LAW_V1, "v1.txt", None), put(root, LAW_V2, "v2.txt", None)
    case_with_versions(root, t1, t2)
    path = tmp_path / "ergebnis.json"
    path.write_text(json.dumps(recompute_case(context(root, "fall"), "f", "tester")))
    code, out = cli(root, "claim", "add", "--text", "§ 1 bleibt.", "--kind", "tatsache", "--rendering", "sinngemaess",
                    "--case", "f", capsys=capsys)
    claim = str(out["claim"])
    code, out = cli(root, "evidence", "history", claim, "--result", str(path), "--vorschrift", "§ 1", "--fassung",
                    "T2", capsys=capsys)
    assert code == 0 and out["checked"] is False
    code, out = cli(root, "show", claim, capsys=capsys)
    assert out["status"]["finding"] == "unchecked"
    code, out = cli(root, "show", claim, "--verify", capsys=capsys)
    assert out["verified"][0]["method"] == "recomputed" and out["status"]["finding"] == "verified"


# -- external model processing (ADR-039, plan: lasting goals) ----------------------------------------

def test_an_external_model_run_is_stored_only_where_every_original_and_the_operator_permit_it(root):
    private = put(root, STATEMENT, "intern.txt")  # imported without --allow-external-processing
    public = put(root, "Amtlich: " + STATEMENT, "amtlich.txt", None)
    proposal = lambda sha: [{"text": "Der Verband fordert eine Ausweitung der Positivliste.", "kind": "quellenaussage",  # noqa: E731
                             "evidence": [{"sha256": sha, "quote": "Positivliste um Aktienfonds"}]}]
    run = {"provider": "openai", "model": "gpt-5.1", "external": True}
    external = OperatorAuthority("tester", "open-source-research", AUTHORITY.operations
                                 | {Operation.EXTERNAL_PROCESS}, "test")
    store = KnowledgeStore(context(root, "fall"), external)
    # K1 (ADR-079, way 15): whether a run may go to an external model is decided before every request, and a run
    # is stored only with the proof of that. So the refusals of this test come where they now happen: the
    # request is not decided (no proof), and without a proof nothing is stored. What it shows is unchanged.
    with pytest.raises(StoreError, match="external-process"):
        proven(store.ctx, external, run, [private.sha256], kind="external")
    result = store.propose({**run, "inputs": [private.sha256]}, proposal(private.sha256), actor="tester", since=output.begin(store.ctx))
    assert result["outcome"] == "failed" and store.claims() == []
    assert "proof of the run" in store.model_run(result["run"])["detail"]
    # The operator did not opt in to external processing for this run.
    local_only = KnowledgeStore(context(root, "fall"), AUTHORITY)
    with pytest.raises(StoreError):
        proven(local_only.ctx, AUTHORITY, run, [public.sha256], kind="external")
    result = local_only.propose({**run, "inputs": [public.sha256]}, proposal(public.sha256), actor="tester", since=output.begin(local_only.ctx))
    assert result["outcome"] == "failed" and local_only.claims() == []
    # Whether a run left this machine is taken from its proof, never from what the caller states.
    result = store.propose({"provider": "x", "model": "y", "inputs": []}, proposal(public.sha256), actor="tester", since=output.begin(store.ctx))
    assert result["outcome"] == "failed"
    sent = proven(store.ctx, external, {**run, "external": False, "inputs": [public.sha256]}, [public.sha256],
                  kind="external", proposals=proposal(public.sha256))
    result = store.propose(sent, proposal(public.sha256), actor="tester", since=output.begin(store.ctx))
    assert result["outcome"] == "ok" and store.model_run(result["run"])["external"] == 1


# -- final review of #147 ---------------------------------------------------------------------------

def test_a_confirmation_needs_technically_verified_evidence_while_doubts_can_be_recorded_before(store, root):
    bare = store.add_claim("Ohne Beleg.", kind="quellenaussage", rendering="sinngemaess", actor="tester")
    with pytest.raises(KnowledgeError, match="technically verified"):
        store.assess(bare, decision="confirmed", note="x", actor="tester", state=1)
    store.assess(bare, decision="uncertain", note="Beleg fehlt noch", actor="tester", state=1)
    claim, _, _ = claim_with_quote(store, root, quote="steht nirgends im Text")
    with pytest.raises(KnowledgeError, match="technically verified"):
        store.assess(claim, decision="confirmed", note="x", actor="tester", state=2)
    with pytest.raises(KnowledgeError, match="technically verified"):
        store.assess(claim, decision="corroborated", note="x", actor="tester", state=2, stage="corroboration")
    store.assess(claim, decision="rejected", note="Zitat nicht gefunden", actor="tester", state=2)
    newer = store.add_claim("Richtiger Satz.", kind="quellenaussage",
                            rendering="sinngemaess", actor="tester", supersedes=claim)
    store.assess(claim, decision="corrected", note="neu gefasst", actor="tester", state=2, replacement=newer)
    assert store.status(claim)["support"] == "corrected"


def test_block_reasons_are_codes_not_free_text(store, root):
    claim, _, _ = claim_with_quote(store, root)
    with pytest.raises(KnowledgeError, match="reason must be one of"):
        store.block("claim", claim, reason="weil der Verband fordert, den Kostendeckel …", actor="tester")
    assert store.block("claim", claim, reason="editorial_withdrawal", actor="tester")["mode"] == "blocked"
    with pytest.raises(SystemExit):
        knowledge_cli.main(["block", "claim", str(claim), "--reason", "Freitext", "--actor", "tester",
                            "--store", str(root), "--workspace", "fall"])


def test_an_uncheckable_permission_hides_content_and_recovers_without_deletion(store, root, monkeypatch):
    from open_intelligence.data.original_store import OriginalStore, StoreError
    claim, evidence, _ = claim_with_quote(store, root, text="Der Verband will den Deckel bei einem Punkt.")
    store.assess(claim, decision="confirmed", note=f"Zitat: {QUOTE}", actor="tester", state=2)
    original_list = OriginalStore.list

    def broken(self, **kwargs):
        raise StoreError("store_unavailable", "OperationalError")
    monkeypatch.setattr(OriginalStore, "list", broken)
    status = store.status(claim)
    assert not status["usable"] and status["quote"] == "unavailable" and status["state"] == 2
    assert store.claim(claim)["text"] is None and store.claims()[0]["text"] is None
    assert store.evidence(claim)[0]["quote"] is None and store.assessments(claim)[0]["note"] is None
    with pytest.raises(KnowledgeError):
        store.read_text(evidence["text_version"])
    monkeypatch.setattr(OriginalStore, "list", original_list)
    assert store.evidence(claim)[0]["invalidated"] is None  # nothing was withdrawn or deleted
    assert store.status(claim)["usable"] and store.claim(claim)["text"]
    assert store.read_text(evidence["text_version"]) == STATEMENT


def test_a_withdrawn_source_hides_the_claims_text_until_a_person_releases_it(root, capsys):
    rules = FixedRules()
    store = KnowledgeStore(ScopeContext.workspace(root, "fall", rules=rules), AUTHORITY)
    secret = "Der Verband will den Deckel bei genau einem Prozentpunkt."
    claim, _, _ = claim_with_quote(store, root, text=secret)
    public = put(root, "Amtlich: " + STATEMENT, "amtlich.txt", None)
    store.add_quote(claim, sha256=public.sha256, quote="Positivliste um Aktienfonds", actor="tester",
                    direction="context")
    entry = store.add_entry(kind="organisation", identity="lobbyregister:R9", title="Verband", actor="tester")
    store.link(("claim", str(claim)), "concerns", ("entry", str(entry)), actor="tester")
    store.assess(claim, decision="confirmed", note="belegt", actor="tester", state=3)
    rules.table[LOCAL_FILE] = SourceRestrictions(RESEARCH_PURPOSE, frozenset({Operation.READ}))
    assert store.claim(claim)["text"] is None and store.claims()[0]["text"] is None
    assert store.entry_view(entry)["claims"][0]["text"] is None and not store.status(claim)["usable"]
    ctx_cli = ["--actor", "tester", "--store", str(root), "--workspace", "fall"]
    knowledge_cli.main(["claim", "list", *ctx_cli])
    assert secret not in capsys.readouterr().out
    # a person decides the text repeats nothing protected
    released = store.release_text(claim, actor="tester", note="wiederholt nichts")
    assert released["evidence"] and store.claim(claim)["text"] == secret
    assert not store.status(claim)["usable"]  # the withdrawn evidence stays withdrawn


def test_a_deletion_also_overwrites_the_removed_text_in_the_database_file(store, root):
    claim, evidence, _ = claim_with_quote(store, root, text="Der Verband will einen Deckel.")
    store.assess(claim, decision="confirmed", note=f"Zitat geprüft: {QUOTE}", actor="tester", state=2)
    store.block("text_version", evidence["text_version"], reason="legal_requirement", actor="tester", delete=True)
    raw = store.path.read_bytes()
    assert QUOTE.encode() not in raw and "Kostendeckel".encode() not in raw
    assert not any(p.name.startswith("wissen.sqlite3-") for p in store.path.parent.iterdir())  # no journal left


# -- C1.0b: durable identifiers (ADR-070) ----------------------------------------------------------

def _uids(store, table):
    with store._db() as db:
        return [r[0] for r in db.execute(f"SELECT uid FROM {table} ORDER BY rowid")]


def test_every_stored_row_gets_a_random_uid_that_never_changes(store, root):
    import sqlite3
    from open_intelligence.knowledge.store import UID_PATTERN, UID_TABLES
    claim, evidence, _ = claim_with_quote(store, root)
    store.assess(claim, decision="confirmed", note="passt", actor="tester", state=2)
    every = []
    for table in ("claims", "evidence", "evidence_states", "text_versions", "assessments"):
        uids = _uids(store, table)
        assert uids and all(UID_PATTERN.match(u) for u in uids), table
        every += uids
    assert len(every) == len(set(every))
    with store._db() as db:
        assert {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")} >= set(UID_TABLES)
        with pytest.raises(sqlite3.IntegrityError, match="a uid never changes"):
            db.execute("UPDATE claims SET uid = '00000000-0000-4000-8000-000000000000' WHERE id = ?", (claim,))
        # a uid given by a writer is kept, not replaced
        db.execute("INSERT INTO entries (kind, identity, title, created_at, created_by, uid) VALUES "
                   "('thema', 'thema:x', 'X', 'now', 'tester', '11111111-1111-4111-8111-111111111111')")
    assert _uids(store, "entries") == ["11111111-1111-4111-8111-111111111111"]
    assert store.claim(claim)["uid"] == _uids(store, "claims")[0]


def _v4_database(ctx):
    import sqlite3
    from open_intelligence.knowledge.store import ARTICLE_SCHEMA, BINDING_SCHEMA, EXPORT_SCHEMA, SCHEMA
    path = ctx.directory / "wissen.sqlite3"
    db = sqlite3.connect(path)
    db.executescript("BEGIN;" + SCHEMA + ARTICLE_SCHEMA + EXPORT_SCHEMA + BINDING_SCHEMA + "COMMIT;")
    db.execute("INSERT INTO claims (text, kind, origin, created_at, created_by) VALUES "
               "('Alt.', 'hypothese', 'person', '2026-11-24', 'tester')")
    db.execute("INSERT INTO evidence_states (claim, number, digest, evidence, reason, created_at) VALUES "
               "(1, 1, 'x', '[]', 'claim created', '2026-11-24')")
    db.execute("INSERT INTO articles (slug, title, kind, created_at, created_by) VALUES "
               "('a', 'A', 'artikel', '2026-11-24', 'tester')")
    db.commit()
    db.close()
    return path


def test_the_migration_from_v4_keeps_every_row_and_value_and_can_run_again(root):
    from open_intelligence.knowledge.store import SCHEMA_VERSION, table_digests
    ctx = context(root, "fall")
    path = _v4_database(ctx)
    before = table_digests(path)
    report = KnowledgeStore(ctx, AUTHORITY).migrate()
    assert (report["from"], report["to"], report["problems"]) == (4, SCHEMA_VERSION, [])
    after = table_digests(path, {t: v["columns"] for t, v in before["tables"].items()})
    assert all((before["tables"][t]["rows"], before["tables"][t]["content"])
               == (after["tables"][t]["rows"], after["tables"][t]["content"]) for t in before["tables"])
    assert after["tables"]["claims"]["missing_uid"] == 0
    after = table_digests(path)
    again = KnowledgeStore(ctx, AUTHORITY).migrate()  # a second run changes nothing
    assert (again["from"], again["to"], again["problems"]) == (SCHEMA_VERSION, SCHEMA_VERSION, [])
    assert table_digests(path) == after


def test_an_interrupted_migration_leaves_the_database_as_it_was(root, monkeypatch):
    import sqlite3
    from open_intelligence.knowledge import store as store_module
    from open_intelligence.knowledge.store import table_digests
    ctx = context(root, "fall")
    path = _v4_database(ctx)
    before = table_digests(path)
    monkeypatch.setattr(store_module, "UID_SCHEMA", store_module.UID_SCHEMA.replace(
        "PRAGMA user_version = 5;", "INSERT INTO no_such_table VALUES (1);"))
    with pytest.raises(sqlite3.OperationalError):
        KnowledgeStore(ctx, AUTHORITY).claim(1)
    assert table_digests(path) == before  # version 4, no uid column, every value as it was
    monkeypatch.undo()
    assert KnowledgeStore(ctx, AUTHORITY).migrate()["problems"] == []


def test_uids_survive_a_copy_of_the_store(store, root, tmp_path):
    import shutil
    claim, _, _ = claim_with_quote(store, root)
    uid = store.claim(claim)["uid"]
    copy = tmp_path / "kopie"
    shutil.copytree(root, copy)
    assert KnowledgeStore(context(copy, "fall"), AUTHORITY).claim(claim)["uid"] == uid


def test_migrate_creates_no_database_where_there_is_none(root, capsys):
    from open_intelligence.knowledge import cli as knowledge_cli
    assert knowledge_cli.main(["migrate", "--actor", "tester", "--store", str(root), "--workspace", "anderer"]) == 0
    assert "keine Wissensdatenbank" in capsys.readouterr().out
    assert not (context(root, "anderer").directory / "wissen.sqlite3").exists()


# -- C1.0b review: the database itself guards uids --------------------------------------------------

@pytest.mark.parametrize("bad", [
    "A4ABB9A4-E168-4703-8607-349A655F4ADC",          # upper case
    "a4abb9a4-e168-1703-8607-349a655f4adc",          # version 1, not 4
    "a4abb9a4-e168-4703-c607-349a655f4adc",          # wrong variant
    "a4abb9a4-e168-4703-8607-349a655f4adc\n",        # trailing newline
    "{a4abb9a4-e168-4703-8607-349a655f4adc}",        # braces
    "a4abb9a4e16847038607349a655f4adc",              # no hyphens
    "a4abb9a4-e168-4703-8607-349a655f4ad",           # too short
    "",
    123,
    b"a4abb9a4-e168-4703-8607-349a655f4adc",         # a blob, not text
])
def test_a_uid_brought_by_a_writer_must_be_a_canonical_uuid4(store, bad):
    import sqlite3
    with store._db() as db:
        with pytest.raises(sqlite3.IntegrityError, match="lowercase UUID version 4"):
            db.execute("INSERT INTO entries (kind, identity, title, created_at, created_by, uid) VALUES "
                       "('thema', 'thema:x', 'X', 'now', 'tester', ?)", (bad,))
        assert db.execute("SELECT count(*) FROM entries").fetchone()[0] == 0


def test_a_uid_cannot_be_removed_or_replaced_by_update(store, root):
    import sqlite3
    claim, _, _ = claim_with_quote(store, root)
    with store._db() as db:
        for value in (None, "not-a-uid"):
            with pytest.raises(sqlite3.IntegrityError, match="a uid never changes"):
                db.execute("UPDATE claims SET uid = ? WHERE id = ?", (value, claim))


def test_replace_cannot_swap_a_stored_row_and_its_uid(store, root):
    import sqlite3
    claim, _, _ = claim_with_quote(store, root)
    from open_intelligence.knowledge.articles import Articles
    Articles(store).create("a", title="A", actor="tester")
    before = {t: _uids(store, t) for t in ("claims", "articles")}
    old_uid = before["claims"][0]
    attempts = [
        # same primary key
        ("INSERT OR REPLACE INTO claims (id, text, kind, origin, created_at, created_by) VALUES "
         "(?, 'Ersetzt', 'hypothese', 'person', 'now', 'x')", (claim,)),
        ("REPLACE INTO claims (id, text, kind, origin, created_at, created_by) VALUES "
         "(?, 'Ersetzt', 'hypothese', 'person', 'now', 'x')", (claim,)),
        # same uid under a new id
        ("INSERT OR REPLACE INTO claims (text, kind, origin, created_at, created_by, uid) VALUES "
         "('Ersetzt', 'hypothese', 'person', 'now', 'x', ?)", (old_uid,)),
        # another unique key (the article's name)
        ("REPLACE INTO articles (slug, title, kind, created_at, created_by) VALUES "
         "('a', 'Ersetzt', 'artikel', 'now', 'x')", ()),
        # ignoring a clash is refused alike (writers check first)
        ("INSERT OR IGNORE INTO articles (slug, title, kind, created_at, created_by) VALUES "
         "('a', 'Ersetzt', 'artikel', 'now', 'x')", ()),
    ]
    with store._db() as db:
        for sql, args in attempts:
            with pytest.raises(sqlite3.IntegrityError, match="never replaced"):
                db.execute(sql, args)
    assert {t: _uids(store, t) for t in ("claims", "articles")} == before
    assert store.claim(claim)["text"] != "Ersetzt" and Articles(store).article("a")["title"] == "A"
    # deleting by the deletion rules still works: a block with deletion, and a plain DELETE of a row
    store.block("claim", claim, reason="legal_requirement", delete=True, actor="tester")
    assert store.claim(claim)["uid"] == old_uid
    store.add_entry(kind="thema", identity="thema:weg", title="Weg", actor="tester")
    with store._db() as db:
        db.execute("DELETE FROM entries WHERE identity = 'thema:weg'")
        assert db.execute("SELECT count(*) FROM entries").fetchone()[0] == 0


def test_every_unique_key_of_the_schema_is_guarded_against_replace(store):
    from open_intelligence.knowledge.store import UID_TABLES, UNIQUE_KEYS
    with store._db() as db:
        for table in UID_TABLES:
            keys = set()
            for index in db.execute(f"PRAGMA index_list({table})").fetchall():
                if index["unique"]:
                    keys.add(tuple(r["name"] for r in db.execute(f"PRAGMA index_info({index['name']})")))
            pk = [r["name"] for r in db.execute(f"PRAGMA table_info({table})") if r["pk"]]
            keys.add(tuple(pk))
            assert keys <= set(UNIQUE_KEYS[table]), (table, keys - set(UNIQUE_KEYS[table]))


def test_a_second_opener_waits_for_the_migration_and_does_not_run_it_again(root):
    import sqlite3
    import threading
    import time as clock
    from open_intelligence.knowledge.store import UID_SCHEMA, _statements, table_digests
    ctx = context(root, "fall")
    path = _v4_database(ctx)
    holder = sqlite3.connect(path, isolation_level=None)
    holder.execute("BEGIN IMMEDIATE")  # another process is migrating and holds the write lock
    for statement in _statements(UID_SCHEMA):
        holder.execute(statement)
    outcome = {}

    def open_meanwhile():
        try:
            outcome["claim"] = KnowledgeStore(ctx, AUTHORITY).claim(1)  # read version 4, then wait for the lock
        except Exception as error:  # noqa: BLE001 - reported below
            outcome["error"] = error
    thread = threading.Thread(target=open_meanwhile)
    thread.start()
    clock.sleep(0.3)
    holder.execute("COMMIT")
    holder.close()
    thread.join(10)
    assert "error" not in outcome, outcome.get("error")  # not "duplicate column name: uid"
    assert outcome["claim"]["text"] == "Alt." and outcome["claim"]["uid"]
    after = table_digests(path)
    assert after["version"] == SCHEMA_VERSION and after["tables"]["claims"]["missing_uid"] == 0


def test_the_migration_check_ends_with_a_message_on_damaged_data(root, capsys):
    import sqlite3
    from open_intelligence.knowledge import cli as knowledge_cli
    from open_intelligence.knowledge.store import UID_TABLES
    ctx = context(root, "fall")
    path = _v4_database(ctx)
    KnowledgeStore(ctx, AUTHORITY).migrate()
    db = sqlite3.connect(path)  # damaged from outside: a uid of the wrong type
    for table in UID_TABLES:
        for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'trigger' AND tbl_name = ?", (table,)):
            db.execute(f"DROP TRIGGER {name}")
    db.execute("UPDATE claims SET uid = 42 WHERE id = 1")
    db.execute("UPDATE articles SET uid = x'00ff' WHERE id = 1")
    db.commit()
    db.close()
    args = ["migrate", "--actor", "tester", "--store", str(root), "--workspace", "fall"]
    assert knowledge_cli.main(args) == 1
    out = capsys.readouterr().out
    assert "PROBLEME" in out and "claims: 0 rows without uid, 1 invalid" in out and "articles: 0 rows without uid, 1 invalid" in out
    path.write_bytes(b"this is no database " * 100)  # a damaged file
    assert knowledge_cli.main(args) != 0
    err = capsys.readouterr().err
    assert "cannot be checked as a knowledge database" in err and "Traceback" not in err
