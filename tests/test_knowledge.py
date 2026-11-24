"""Knowledge layer (ADR-068): claims, evidence states, assessments, text versions, history references,
links, blocking and deletion, model proposals."""

import copy
import json
import socket

import pytest

from open_intelligence.acquisition.common import LOCAL_FILE, private_file_restrictions, public_restrictions
from open_intelligence.cases.store import CaseStore, FoundBy
from open_intelligence.cli_common import context
from open_intelligence.comparison import run as comparison
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import OperatorAuthority, OriginalRecord
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.knowledge import cli as knowledge_cli, history_refs, texts
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore

AUTHORITY = OperatorAuthority("tester", "open-source-research",
                              frozenset({Operation.READ, Operation.PERSIST, Operation.PROCESS, Operation.DELETE}), "test")
STATEMENT = ("Der Verband fordert, den Kostendeckel im Standarddepot auf einen Prozentpunkt festzulegen "
             "und die Positivliste um Aktienfonds zu erweitern.")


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
    WorkspaceRegistry(root).create("fall", actor="tester", purpose="test")
    WorkspaceRegistry(root).create("anderer", actor="tester", purpose="test")
    return root


@pytest.fixture
def store(root):
    return KnowledgeStore(context(root, "fall"))


def claim_with_quote(store, root, quote="den Kostendeckel im Standarddepot auf einen Prozentpunkt festzulegen"):
    original = put(root, STATEMENT, "stellungnahme.txt")
    claim = store.add_claim("Der Verband fordert einen Kostendeckel von einem Prozentpunkt.", kind="quellenaussage",
                            actor="tester")
    evidence = store.add_quote(claim, sha256=original.sha256, quote=quote, authority=AUTHORITY, actor="tester")
    return claim, evidence, original


def test_a_confirmed_claim_with_a_verified_quote_is_usable(store, root):
    claim, evidence, original = claim_with_quote(store, root)
    assert evidence["status"] == "verified"
    status = store.status(claim)
    assert (status["quote"], status["support"], status["usable"]) == ("verified", "open", False)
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
                    authority=AUTHORITY, actor="tester", direction="context")
    status = store.status(claim)
    assert (status["state"], status["support"], status["usable"]) == (3, "review_again", False)
    store.assess(claim, decision="confirmed", note="erneut geprüft", actor="tester", state=3)
    assert store.status(claim)["usable"]


def test_replaced_and_blocked_evidence_changes_the_state(store, root):
    claim, evidence, original = claim_with_quote(store, root)
    replaced = store.add_quote(claim, sha256=original.sha256, quote="Der Verband fordert", authority=AUTHORITY,
                               actor="tester", replaces=evidence["evidence"])
    active = [e["id"] for e in store.evidence(claim) if e["active"]]
    assert active == [replaced["evidence"]]
    with pytest.raises(KnowledgeError, match="no active evidence"):
        store.add_quote(claim, sha256=original.sha256, quote="Der Verband", authority=AUTHORITY, actor="tester",
                        replaces=evidence["evidence"])
    store.assess(claim, decision="confirmed", note="ok", actor="tester", state=store.status(claim)["state"])
    store.block("evidence", replaced["evidence"], reason="Rechtsgrund", actor="tester")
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
                            actor="tester", supersedes=claim)
    store.assess(claim, decision="corrected", note="ungenau", actor="tester", state=2, replacement=newer)
    status = store.status(claim)
    assert status["support"] == "corrected" and status["superseded_by"] == [newer] and not status["usable"]


def test_originals_of_another_workspace_cannot_be_cited(store, root):
    hidden = put(root, STATEMENT, "geheim.txt", workspace="anderer")
    claim = store.add_claim("x y z", kind="quellenaussage", actor="tester")
    with pytest.raises(comparison.OrderError, match="no stored original"):
        store.add_quote(claim, sha256=hidden.sha256, quote="Der Verband", authority=AUTHORITY, actor="tester")


def test_public_originals_can_be_cited_from_a_workspace(store, root):
    public = put(root, STATEMENT, "amtlich.txt", workspace=None)
    claim = store.add_claim("x y z", kind="tatsache", actor="tester")
    assert store.add_quote(claim, sha256=public.sha256, quote="Der Verband", authority=AUTHORITY,
                           actor="tester")["status"] == "verified"


def test_a_pdf_text_version_is_kept_with_tool_version_and_pages(store, root, monkeypatch):
    original = put(root, STATEMENT, "stellungnahme.pdf")
    monkeypatch.setattr(comparison, "text_of", lambda r, c, p=None: ("Seite eins\fSeite zwei: " + STATEMENT,
                                                                     "pdftotext (reading order)"))
    monkeypatch.setattr(texts, "pdftotext_version", lambda: "pdftotext version 99.1")
    claim = store.add_claim("Forderung", kind="quellenaussage", actor="tester")
    evidence = store.add_quote(claim, sha256=original.sha256, quote="Positivliste um Aktienfonds", authority=AUTHORITY,
                               actor="tester")
    assert evidence["page"] == 2
    version = store.text_version(evidence["text_version"])
    assert (version["tool"], version["tool_version"], version["pages"]) == ("pdftotext", "pdftotext version 99.1", 2)
    # The check repeats against the stored text, whatever the tool does today.
    monkeypatch.setattr(comparison, "text_of", lambda r, c, p=None: ("ganz anderer Text", "pdftotext (reading order)"))
    assert [o["result"] for o in store.verify(claim, actor="tester")] == ["ok"]
    assert store.reextract(version["id"], authority=AUTHORITY)["same"] is False


def test_a_tampered_text_version_is_reported(store, root):
    claim, evidence, _ = claim_with_quote(store, root)
    version = store.text_version(evidence["text_version"])
    (store.texts / f"{version['sha256']}.txt").write_text("verändert")
    outcome = store.verify(claim, actor="tester")
    assert outcome[0]["result"] == "missing" and "does not match" in outcome[0]["detail"]
    store.assess(claim, decision="confirmed", note="x", actor="tester", state=2)
    assert store.status(claim)["support"] == "review_again"


def test_deleting_an_original_and_pruning_deletes_its_text_and_leaves_a_tombstone(store, root):
    claim, evidence, original = claim_with_quote(store, root)
    store.assess(claim, decision="confirmed", note="belegt", actor="tester", state=2)
    context(root, "fall").originals().delete(original.retrieval_id, authority=AUTHORITY)
    assert store.prune(authority=AUTHORITY, actor="tester")[0]["text_version"] == evidence["text_version"]
    assert store.text_version(evidence["text_version"])["blocked"] is None  # listed only
    store.prune(authority=AUTHORITY, actor="tester", apply=True)
    version = store.text_version(evidence["text_version"])
    assert version["blocked"] == "deleted"
    assert not (store.texts / f"{version['sha256']}.txt").exists()
    assert store.evidence(claim)[0]["quote"] == ""
    status = store.status(claim)
    assert status["quote"] == "none" and status["support"] == "review_again"


def test_a_deleted_claim_loses_its_text_but_stays_as_a_tombstone(store, root):
    claim, _, _ = claim_with_quote(store, root)
    result = store.block("claim", claim, reason="Persönlichkeitsrecht", actor="tester", delete=True)
    assert result["mode"] == "deleted" and store.claim(claim)["text"] == ""
    assert store.status(claim)["blocked"] == "deleted" and not store.status(claim)["usable"]
    with pytest.raises(KnowledgeError, match="blocked"):
        store.assess(claim, decision="confirmed", note="x", actor="tester", state=store.status(claim)["state"])


def test_a_model_may_not_write_an_einordnung_and_a_failed_run_stores_nothing(store, root):
    original = put(root, STATEMENT, "s.txt")
    run = {"provider": "ollama", "model": "qwen3.6:27b", "configuration": {"temperature": 0}, "external": False,
           "inputs": [original.sha256]}
    proposals = [{"text": "Der Verband fordert eine Ausweitung der Positivliste.", "kind": "quellenaussage",
                  "evidence": [{"sha256": original.sha256, "quote": "Positivliste um Aktienfonds"}]},
                 {"text": "Damit setzt sich die Branche durch.", "kind": "einordnung"}]
    result = store.propose(run, proposals, authority=AUTHORITY, actor="tester")
    assert result["outcome"] == "failed" and store.claims() == []
    assert "Einordnung" in store.model_run(result["run"])["detail"]
    result = store.propose({**run, "outcome": "failed", "detail": "timeout"}, proposals[:1], authority=AUTHORITY,
                           actor="tester")
    assert result["outcome"] == "failed" and store.claims() == []
    result = store.propose(run, proposals[:1], authority=AUTHORITY, actor="tester")
    claim = store.claims()[0]
    assert result["claims"] == [claim["id"]] and claim["origin"] == "model" and claim["model_run"] == result["run"]
    assert store.status(claim["id"])["support"] == "open"  # never confirmed by the run


def test_entries_link_claims_from_several_cases_and_show_contradictions(store, root):
    cases = CaseStore(context(root, "fall"))
    cases.create("altersvorsorge", title="AV", actor="tester")
    cases.create("standort", title="SF", actor="tester")
    entry = store.add_entry(kind="organisation", identity="lobbyregister:R000123", title="BVI", actor="tester")
    first = store.add_claim("BVI fordert A.", kind="quellenaussage", actor="tester", case="altersvorsorge")
    second = store.add_claim("BVI fordert nicht A.", kind="quellenaussage", actor="tester", case="standort")
    for claim in (first, second):
        store.link(("claim", str(claim)), "concerns", ("entry", "lobbyregister:R000123"), actor="tester")
    store.link(("claim", str(first)), "contradicts", ("claim", str(second)), actor="tester")
    view = store.entry_view(entry)
    assert [c["id"] for c in view["claims"]] == [first, second]
    assert view["cases"] == ["altersvorsorge", "standort"] and view["contradictions"] == [[first, second]]
    with pytest.raises(KnowledgeError, match="only claims"):
        store.link(("claim", str(first)), "contradicts", ("entry", str(entry)), actor="tester")
    with pytest.raises(KnowledgeError, match="no case"):
        store.add_claim("x y", kind="hypothese", actor="tester", case="unbekannt")
    with pytest.raises(KnowledgeError, match="scheme"):
        store.add_entry(kind="organisation", identity="BVI", title="BVI", actor="tester")


# -- history references -----------------------------------------------------------------------------

def result_record(t1, t2):
    step2 = {"state": "geändert", "instructions": [{"article": "1", "number": "3", "sub": None, "start": 5, "end": 40,
                                                     "byte_start": 5, "byte_end": 40}],
             "diff": [{"op": "replace", "old": "2 100 Euro", "new": "3 000 Euro"}]}
    return {"format": comparison.RESULT_FORMAT, "method": "reuse-v1", "created_at": "2026-11-24T10:00:00+00:00",
            "documents": [{"key": "T1", "role": "target", "sha256": t1, "kind": "gesetzentwurf", "label": "Entwurf"},
                          {"key": "T2", "role": "target", "sha256": t2, "kind": "gesetzesbeschluss", "label": "Beschluss"}],
            "history": {"method": "history-v1", "versions": ["T1", "T2"], "chains": [
                {"id": "V1", "steps": [{"kind": "vorschrift", "article": "1", "number": "5", "title": "Zulage",
                                        "start": 0, "end": 9, "byte_start": 0, "byte_end": 9, "state": "erste Fassung"},
                                       {"kind": "vorschrift", "article": "1", "number": "5", "title": "Zulage",
                                        "start": 0, "end": 9, "byte_start": 0, "byte_end": 9, "state": "unverändert"}]}],
                "amended": {"method": "history-v1", "versions": ["T1", "T2"], "chains": [
                    {"id": "A1", "unit": "EStG|§ 10a", "label": "EStG § 10a", "law_key": "EStG", "kind": "§",
                     "target": "10a", "steps": [{"state": "erste Fassung", "instructions": [], "diff": []}, step2]}]}}}


def test_a_history_reference_keeps_a_snapshot_and_finds_the_finding_again(store, root):
    t1, t2 = put(root, "Entwurf " + STATEMENT, "t1.txt", None), put(root, "Beschluss " + STATEMENT, "t2.txt", None)
    record = result_record(t1.sha256, t2.sha256)
    claim = store.add_claim("Der Beschluss erhöht den Höchstbetrag in EStG § 10a.", kind="tatsache", actor="tester")
    added = store.add_history(claim, record=record, designation="EStG § 10a", version="T2", authority=AUTHORITY,
                              actor="tester")
    ref = store.history_ref(added["history_ref"])
    assert ref["key"] == "amended|EStG|§ 10a" and ref["version_sha256"] == t2.sha256
    assert ref["processing"]["history"] == "history-v1" and ref["snapshot"]["step"]["state"] == "geändert"
    assert [i["sha256"] for i in ref["inputs"]] == [t1.sha256, t2.sha256]
    store.assess(claim, decision="confirmed", note="Verlauf geprüft", actor="tester", state=2)

    # The same finding in a newer result where chain ids and document keys moved.
    newer = copy.deepcopy(record)
    keys = {"T1": "T5", "T2": "T6"}
    for document in newer["documents"]:
        document["key"] = keys[document["key"]]
    for part in (newer["history"], newer["history"]["amended"]):
        part["versions"] = [keys[v] for v in part["versions"]]
    newer["history"]["amended"]["chains"][0]["id"] = "A9"
    assert history_refs.find_again(newer, ref) == ("ok", "unverändert")
    gone = copy.deepcopy(record)
    gone["history"]["amended"]["chains"] = []
    assert history_refs.find_again(gone, ref)[0] == "missing"
    assert store.verify(claim, actor="tester", result=record)[0]["result"] == "ok"
    assert store.status(claim)["usable"]

    changed = copy.deepcopy(record)
    changed["history"]["method"] = "history-v2"
    changed["history"]["amended"]["chains"][0]["steps"][1]["diff"] = []
    outcome = store.verify(claim, actor="tester", result=changed)[0]
    assert outcome["result"] == "changed" and "history-v2" in outcome["detail"]
    status = store.status(claim)
    assert status["support"] == "review_again" and not status["usable"]
    assert store.history_ref(added["history_ref"])["snapshot"]["step"]["diff"]  # snapshot stays readable


def test_a_vorschrift_is_referenced_by_its_designation_in_the_fassung(store, root):
    t1, t2 = put(root, "Entwurf", "t1.txt", None), put(root, "Beschluss", "t2.txt", None)
    record = result_record(t1.sha256, t2.sha256)
    claim = store.add_claim("§ 5 bleibt unverändert.", kind="tatsache", actor="tester")
    added = store.add_history(claim, record=record, designation="Artikel 1 § 5", version="T2", authority=AUTHORITY,
                              actor="tester")
    assert store.history_ref(added["history_ref"])["key"] == "provision|Artikel 1 § 5"
    with pytest.raises(KnowledgeError, match="no Vorschrift"):
        store.add_history(claim, record=record, designation="§ 99", version="T2", authority=AUTHORITY, actor="tester")


def test_a_history_reference_needs_readable_fassungen(store, root):
    t1 = put(root, "Entwurf", "t1.txt", None)
    hidden = put(root, "Beschluss", "t2.txt", "anderer")
    claim = store.add_claim("x y z", kind="tatsache", actor="tester")
    with pytest.raises(KnowledgeError, match="not readable here"):
        store.add_history(claim, record=result_record(t1.sha256, hidden.sha256), designation="EStG § 10a",
                          version="T2", authority=AUTHORITY, actor="tester")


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
                    "quellenaussage", "--case", "altersvorsorge", capsys=capsys)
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
