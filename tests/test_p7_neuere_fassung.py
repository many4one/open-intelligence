"""Paket 7, r4-faelle-1: collecting again stores a newer version of a document; the case member keeps its version,
but never silently. The collect output, ``case show``, the Redaktion's case page and ``case package`` (and its
release note) name the member (scripted sources, synthetic store, no network)."""

import copy
import json
from pathlib import Path
import socket
import sys

import pytest
from starlette.testclient import TestClient

from open_intelligence.acquisition.common import private_file_restrictions, public_restrictions
from open_intelligence.cases import cli as case_cli, versions
from open_intelligence.cases.store import CaseStore, FoundBy
from open_intelligence.cli_common import context
from open_intelligence.comparison import run as comparison
from open_intelligence.core.foundation import Operation, SourceRestrictions
from open_intelligence.data.original_store import LOCAL_FILE, OperatorAuthority, OriginalRecord
from open_intelligence.data.scope import ScopeContext, WorkspaceRegistry
from open_intelligence.knowledge.store import KnowledgeStore
from open_intelligence.redaktion.app import Config, create_app

sys.path.insert(0, str(Path(__file__).parent))
import test_case_collect as dip_case  # noqa: E402
import test_ministry_consultation as consultation  # noqa: E402


# The one rule of what may be shown is ``ScopeContext.show_states`` (``show_state`` asks it for one original). A test
# that decides the state of single originals replaces it by one question per original (``by_one``); ``REAL_STATE``
# is the stored answer for one.
REAL_STATES = getattr(ScopeContext, "show_states", None)   # None on a tree before Paket 8


def REAL_STATE(self, sha256, operations, *, authority):
    return REAL_STATES(self, [sha256], operations, authority=authority)[sha256]


def by_one(monkeypatch, state):
    monkeypatch.setattr(ScopeContext, "show_states", lambda self, sha256s, operations, *, authority: {
        sha256: state(self, sha256, operations, authority=authority) for sha256 in dict.fromkeys(sha256s)})

AUTHORITY = OperatorAuthority("tester", "open-source-research",
                              frozenset({Operation.READ, Operation.PERSIST, Operation.PROCESS}), "test")
SHARED = ("in der Praxis ergeben sich einzelne Fragen im Zusammenhang mit der Abwicklung von Aktiengeschäften "
          "die vor dem Ausschüttungstermin abgeschlossen aber erst danach erfüllt werden")
EARLY, LATE = "2026-11-17T10:00:00+00:00", "2026-12-01T10:00:00+00:00"
TOKEN = "t" * 43
BASE = "http://127.0.0.1:8123"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        pytest.fail("tried to reach the network")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


@pytest.fixture
def root(tmp_path):
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("fall", actor="tester", purpose="test", protection="standard")
    return root


def cli(root, *argv):
    return case_cli.main([*argv, "--actor", "tester", "--store", str(root), "--workspace", "fall"])


def put(root, content, *, provider="dip", record="2", at=EARLY, kind="drucksache-text", content_type="text/plain",
        restrictions=None):
    record = OriginalRecord(content if isinstance(content, bytes) else content.encode(), provider, kind, record,
                            f"https://example.test/{record}", f"https://example.test/{record}", at, content_type, 200, {})
    return context(root, "fall").originals().put(record, restrictions=restrictions or public_restrictions(),
                                                  authority=AUTHORITY).retrieval


def block(root, sha256):
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    knowledge.prepare_text(sha256, actor="tester")
    [version] = knowledge.text_versions_of(sha256)
    knowledge.block("text_version", version["id"], reason="privacy", actor="tester")
    assert sha256 in context(root, "fall").blocked_originals()


def newer_ids(root, name="f"):
    cases = CaseStore(context(root, "fall"))
    return {n.member.id: n.kind for n in versions.newer_versions(cases, name, authority=AUTHORITY)}


# --- collecting again: DIP, the register, the ministry ------------------------------------------------------------

@pytest.fixture
def server(monkeypatch):
    # the scripted sources change in this file: the module's data is changed on copies only
    monkeypatch.setattr(dip_case, "DOCS", copy.deepcopy(dip_case.DOCS))
    monkeypatch.setattr(dip_case, "ENTRIES", copy.deepcopy(dip_case.ENTRIES))
    server = dip_case.Server()
    monkeypatch.setattr(case_cli, "TRANSPORT", server)
    monkeypatch.setenv("DIP_API_KEY", "dip-test")
    monkeypatch.setenv("LOBBYREGISTER_API_KEY", "lobby-test")
    return server


def by_label(members, text):
    return next(m for m in members if text in m.label)


def test_collect_again_names_each_member_whose_source_changed_and_keeps_its_version(root, server, capsys):
    assert cli(root, "create", "f", "--title", "StromVKG") == 0
    assert cli(root, "collect", "f", "--dip-vorgang", "334922") == 0
    assert cli(root, "confirm", "f", "--role", "source") == 0 and cli(root, "confirm", "f", "--role", "target") == 0
    store = CaseStore(context(root, "fall"))
    before = {m.id: m.sha256 for m in store.members("f")}
    capsys.readouterr()

    # the register entry: a note added to one statement; DIP: the Beschlussempfehlung corrected
    entry = dip_case.ENTRIES["R000001"]
    entry["statements"]["statements"][0]["text"]["text"] += " Nachtrag der Netz GmbH."
    entry["registerEntryDetails"]["version"] = 4
    doc = dict(dip_case.DOCS["2"][0], aktualisiert="2026-07-20T10:00:00+02:00")
    dip_case.DOCS["2"] = (doc, dip_case.COMMITTEE + " Berichtigung.")
    assert cli(root, "collect", "f", "--dip-vorgang", "334922") == 0
    out = capsys.readouterr().out
    members = store.members("f")
    committee = by_label(members, "Beschlussempfehlung")
    statement = by_label(members, "(SG1)")
    without_text = by_label(members, "(SG2)")
    assert f"member {committee.id} (Beschlussempfehlung" in out and f"member {statement.id} (Netz GmbH" in out
    assert out.count("the source has a newer version") == 3   # the entry, its changed statement, the committee
    assert f"member {without_text.id} " not in out             # its statement did not change
    assert "nothing was exchanged" in out and f"case remove f {committee.id} --reason" in out
    assert "added as proposed: nothing new" in out
    # never exchanged: every member keeps its version
    assert {m.id: m.sha256 for m in members} == before

    assert cli(root, "show", "f") == 0
    shown = capsys.readouterr().out
    assert shown.count("      note: member ") == 3 and f"note: member {committee.id} (" in shown
    assert cli(root, "show", "f", "--json") == 0
    data = json.loads(capsys.readouterr().out)
    newer = {n["member"]: n for n in data["newer_versions"]}
    assert set(newer) == {committee.id, statement.id, by_label(members, "Lobbyregister R000001").id}
    assert newer[committee.id]["used_sha256"] == committee.sha256 != newer[committee.id]["newer_sha256"]

    # the way to the newer version: remove the member and collect again; it is proposed, not confirmed
    assert cli(root, "remove", "f", str(committee.id), "--reason", "neuere Fassung") == 0
    assert cli(root, "collect", "f", "--dip-vorgang", "334922") == 0
    again = by_label(store.members("f"), "Beschlussempfehlung")
    assert again.sha256 == newer[committee.id]["newer_sha256"] and again.status == "proposed"
    assert committee.id not in newer_ids(root)


def test_a_statement_whose_text_the_register_publishes_later_is_named(root, server, capsys):
    assert cli(root, "create", "f", "--title", "StromVKG") == 0
    assert cli(root, "collect", "f", "--dip-vorgang", "334922") == 0
    store = CaseStore(context(root, "fall"))
    hint = by_label(store.members("f"), "kein Text im Register")
    capsys.readouterr()
    dip_case.ENTRIES["R000001"]["statements"]["statements"][1]["text"] = {"text": "Jetzt mit Text: wir fordern X."}
    dip_case.ENTRIES["R000001"]["registerEntryDetails"]["version"] = 4
    assert cli(root, "collect", "f", "--dip-vorgang", "334922") == 0
    out = capsys.readouterr().out
    assert f"member {hint.id} (" in out and "the register now has a text for this statement" in out
    assert "it stays a hint" in out
    # the unchanged statement with text is not named
    assert f"member {by_label(store.members('f'), '(SG1)').id} " not in out
    assert newer_ids(root)[hint.id] == versions.TEXT_PUBLISHED
    assert by_label(store.members("f"), "(SG2)").sha256 == hint.sha256   # nothing exchanged
    assert cli(root, "remove", "f", str(hint.id), "--reason", "Text erschienen") == 0
    assert cli(root, "collect", "f", "--dip-vorgang", "334922") == 0
    source = next(m for m in store.members("f") if "(SG2)" in m.label)
    assert source.role == "source" and source.status == "proposed" and "kein Text" not in source.label


def test_a_consultation_statement_with_a_new_version_is_named(root, monkeypatch, capsys):
    server = consultation.Server()
    monkeypatch.setattr(case_cli, "TRANSPORT", server)
    assert cli(root, "create", "k", "--title", "K") == 0
    cli(root, "consultation", "k", consultation.PAGE_URL)
    store = CaseStore(context(root, "fall"))
    vzbv = by_label(store.members("k"), "(vzbv)")
    capsys.readouterr()

    class Changed(consultation.Server):
        def __call__(self, url, headers, timeout):
            if "Stellungnahme-vzbv.pdf" in url:
                self.urls.append(url)
                return consultation.FakeResponse(200, consultation.pdf("Neue Fassung des vzbv " + SHARED),
                                                 "application/pdf")
            return super().__call__(url, headers, timeout)

    monkeypatch.setattr(case_cli, "TRANSPORT", Changed(version="5"))
    cli(root, "consultation", "k", consultation.PAGE_URL)
    out = capsys.readouterr().out
    assert f"member {vzbv.id} (" in out and "the source has a newer version" in out
    assert by_label(store.members("k"), "(vzbv)").sha256 == vzbv.sha256
    assert f"member {by_label(store.members('k'), '(GDV)').id} " not in out


# --- what counts as a newer version -------------------------------------------------------------------------------

def member_of(root, retrieval, *, role="target", pointer="", found_by=None, name="f"):
    cases = CaseStore(context(root, "fall"))
    if name not in {c["name"] for c in cases.list()}:
        cases.create(name, title="T", actor="tester")
    return cases.add(name, retrieval.sha256, role=role, label="Gesetzentwurf, BT-Drs. 21/1", authority=AUTHORITY,
                     actor="tester", found_by=found_by or FoundBy.of("manual"), pointer=pointer)


def test_only_a_later_retrieval_of_the_same_record_with_other_bytes_counts(root):
    old = put(root, "Fassung eins. " + SHARED)
    member = member_of(root, old)
    put(root, "eine andere Drucksache", record="99", at=LATE)                    # another record
    put(root, "früher abgerufen, andere Bytes", at="2026-11-01T10:00:00+00:00")  # earlier
    assert newer_ids(root) == {}
    put(root, "Fassung eins. " + SHARED, at=LATE)                                # the same bytes again
    assert newer_ids(root) == {}
    newer = put(root, "Fassung zwei. " + SHARED, at="2026-12-02T10:00:00+00:00")
    [found] = versions.newer_versions(CaseStore(context(root, "fall")), "f", authority=AUTHORITY)
    assert (found.member.id, found.kind, found.sha256) == (member.id, versions.CHANGED, newer.sha256)


def test_a_hand_import_is_never_taken_for_a_version_of_another_file_of_the_same_name(root):
    restrictions = private_file_restrictions()
    old = put(root, "Datei eins", provider=LOCAL_FILE, kind="file", record="brief.txt", restrictions=restrictions)
    member_of(root, old)
    put(root, "eine ganz andere Datei", provider=LOCAL_FILE, kind="file", record="brief.txt", at=LATE,
        restrictions=restrictions)
    assert newer_ids(root) == {}


def entry_json(*statements):
    return json.dumps({"registerNumber": "R1", "statements": {"statements": [
        {"statementNumber": number, "text": ({"text": text} if text else {})} for number, text in statements]}})


def test_a_register_statement_is_compared_by_its_number_not_by_the_entry(root):
    old = put(root, entry_json(("SG1", "eins"), ("SG2", "zwei")), provider="lobbyregister", kind="registerentry",
              record="R1", content_type="application/json")
    found = FoundBy.of("lobbyregister", statement="SG2")
    member = member_of(root, old, role="source", pointer="/statements/statements/1/text/text", found_by=found)
    # another statement changed and the order changed: this statement did not
    put(root, entry_json(("SG2", "zwei"), ("SG1", "eins, geändert")), provider="lobbyregister", kind="registerentry",
        record="R1", at=LATE, content_type="application/json")
    assert newer_ids(root) == {}
    put(root, entry_json(("SG2", "zwei, geändert"), ("SG1", "eins")), provider="lobbyregister",
        kind="registerentry", record="R1", at="2026-12-02T10:00:00+00:00", content_type="application/json")
    assert newer_ids(root) == {member.id: versions.CHANGED}
    put(root, entry_json(("SG1", "eins")), provider="lobbyregister", kind="registerentry", record="R1",
        at="2026-12-03T10:00:00+00:00", content_type="application/json")
    [gone] = versions.newer_versions(CaseStore(context(root, "fall")), "f", authority=AUTHORITY)
    assert gone.kind == versions.GONE and "no longer contains it" in versions.describe(gone, "f")


# --- protection: nothing about an original that may not be shown -------------------------------------------------

def test_a_blocked_newer_version_is_not_named_anywhere(root, capsys):
    member_of(root, put(root, "Fassung eins. " + SHARED))
    newer = put(root, "Fassung zwei. " + SHARED, at=LATE)
    assert len(newer_ids(root)) == 1
    block(root, newer.sha256)
    assert newer_ids(root) == {}
    assert cli(root, "show", "f") == 0 and cli(root, "show", "f", "--json") == 0
    out = capsys.readouterr().out
    assert "newer version" not in out and newer.sha256[:12] not in out
    assert json.loads(out[out.index("{"):])["newer_versions"] == []


def test_a_blocked_member_gets_no_notice(root):
    old = put(root, "Fassung eins. " + SHARED)
    member_of(root, old)
    put(root, "Fassung zwei. " + SHARED, at=LATE)
    block(root, old.sha256)
    assert newer_ids(root) == {}


def test_a_newer_version_whose_stored_copy_may_not_be_read_is_not_named(root):
    member_of(root, put(root, "Fassung eins. " + SHARED))
    # stored, but its source rules do not permit reading (as after a withdrawal of the permission)
    put(root, "Fassung zwei. " + SHARED, at=LATE,
        restrictions=SourceRestrictions(public_restrictions().purpose, frozenset({Operation.PERSIST})))
    assert newer_ids(root) == {}


def test_a_member_that_may_not_be_read_for_another_reason_than_a_block_gets_no_notice(root, monkeypatch):
    # every state but 'ok' keeps the notice back, not only 'blocked' (here: withdrawn after it became a member)
    old = put(root, "Fassung eins. " + SHARED)
    member_of(root, old)
    put(root, "Fassung zwei. " + SHARED, at=LATE)
    assert len(newer_ids(root)) == 1
    shown = REAL_STATE
    by_one(monkeypatch, lambda self, sha256, *a, **k:
                        "withdrawn" if sha256 == old.sha256 else shown(self, sha256, *a, **k))
    assert newer_ids(root) == {}


# --- package and Redaktion ----------------------------------------------------------------------------------------

@pytest.fixture
def compared(root, tmp_path):
    letter = put(root, "Wir schlagen vor: " + SHARED + ". Ende.", provider="lobbyregister", record="sg1")
    law = put(root, "Begründung. " + SHARED.replace("ergeben", "haben") + ". Ende.")
    order = tmp_path / "order.json"
    order.write_text(json.dumps({"format": comparison.ORDER_FORMAT, "title": "Fall", "settings": {"min_tokens": 8},
                                 "sources": [{"label": "Verband: Stellungnahme", "sha256": letter.sha256}],
                                 "targets": [{"label": "Gesetzentwurf, BT-Drs. 21/1", "sha256": law.sha256}]}))
    assert cli(root, "import", "f", str(order)) == 0
    return {"letter": letter, "law": law}


def package(root, out):
    return cli(root, "package", "f", "--out", str(out), "--recipient", "Finanzwende", "--purpose", "Recherche",
               "--no-pdf")


def test_the_package_says_so_before_it_is_made_and_in_its_release_note(root, compared, tmp_path, capsys):
    newer = put(root, "Begründung, berichtigt. " + SHARED + ". Ende.", at=LATE)
    out = tmp_path / "paket"
    assert package(root, out) == 0
    err = capsys.readouterr().err
    assert "case package: note: member 2 (Gesetzentwurf, BT-Drs. 21/1): the source has a newer version" in err
    note = json.loads((out / "freigabe.json").read_text())
    assert note["newer_versions"] == [{"label": "Gesetzentwurf, BT-Drs. 21/1", "kind": versions.CHANGED,
                                       "used_sha256": compared["law"].sha256, "retrieved_at": LATE[:10]}]
    page = (out / "freigabe.html").read_text()
    assert "Neuere Fassungen der Quellen" in page and compared["law"].sha256[:12] in page
    assert newer.sha256 not in json.dumps(note)       # the newer original is not named in what goes out
    # the package compares the version the case uses
    assert json.loads((out / "auftrag.json").read_text())["targets"][0]["sha256"] == compared["law"].sha256


def test_a_package_without_newer_versions_has_no_such_entry(root, compared, tmp_path, capsys):
    out = tmp_path / "paket"
    assert package(root, out) == 0
    assert "newer version" not in capsys.readouterr().err
    assert "newer_versions" not in json.loads((out / "freigabe.json").read_text())
    assert "Neuere Fassungen" not in (out / "freigabe.html").read_text()


def test_the_redaktion_case_page_names_the_newer_version(root, compared):
    app = create_app(Config(str(root), "fall", "tester", TOKEN))
    c = TestClient(app, base_url=BASE, follow_redirects=False)
    assert c.get(f"/?token={TOKEN}").status_code == 303
    assert "Neuere Fassung" not in c.get("/fall/f").text
    newer = put(root, "Begründung, berichtigt. " + SHARED + ". Ende.", at=LATE)
    page = c.get("/fall/f").text
    assert "Neuere Fassung:" in page and newer.sha256[:12] in page and LATE[:10] in page
    assert "1 Dokument(e) dieses Falls: die Quelle hat eine neuere gespeicherte Fassung" in page
    block(root, newer.sha256)
    page = c.get("/fall/f").text
    assert "Neuere Fassung" not in page and newer.sha256[:12] not in page


# --- second round: every record of the member's bytes, the collected part, one definition of what is compared ----

def test_the_same_bytes_under_another_record_do_not_hide_a_newer_version(root):
    old = put(root, "Fassung eins. " + SHARED)
    put(root, "Fassung eins. " + SHARED, record="77", at=LATE)    # the same bytes reached another way, later
    member = member_of(root, old)
    newer = put(root, "Fassung zwei. " + SHARED, at="2026-12-05T10:00:00+00:00")
    [found] = versions.newer_versions(CaseStore(context(root, "fall")), "f", authority=AUTHORITY)
    assert (found.member.id, found.kind, found.sha256) == (member.id, versions.CHANGED, newer.sha256)


def test_the_same_bytes_also_imported_by_hand_do_not_hide_a_newer_version(root):
    old = put(root, "Fassung eins. " + SHARED)
    put(root, "Fassung eins. " + SHARED, provider=LOCAL_FILE, kind="file", record="ds.pdf", at=LATE,
        restrictions=private_file_restrictions())
    member = member_of(root, old)
    newer = put(root, "Fassung zwei. " + SHARED, at="2026-12-05T10:00:00+00:00")
    [found] = versions.newer_versions(CaseStore(context(root, "fall")), "f", authority=AUTHORITY)
    assert (found.member.id, found.sha256) == (member.id, newer.sha256)


def test_a_collected_part_with_other_bytes_is_never_passed_over(root):
    from open_intelligence.cases.intake import AlreadyFound, Intake
    member = member_of(root, put(root, "Fassung eins. " + SHARED), found_by=FoundBy.of("manual").with_(key="k"))
    # the finding is found again under a record that never held the member's bytes
    part = put(root, "Fassung zwei. " + SHARED, record="88", at=LATE)
    assert newer_ids(root) == {}                    # from what is stored for the member alone, nothing to name
    intake = Intake(CaseStore(context(root, "fall")), "f", authority=AUTHORITY, actor="tester")
    answer = intake.propose({"sha256": part.sha256, "retrieval_id": part.retrieval_id}, key="k", role="target",
                            label="x", found_by=FoundBy.of("manual"))
    assert isinstance(answer, AlreadyFound)
    assert [(n.member.id, n.sha256) for n in intake.report.newer] == [(member.id, part.sha256)]
    assert any(f"member {member.id} (" in note for note in intake.report.notes)


def test_a_store_error_names_nothing_and_breaks_neither_case_show_nor_the_case_page(root, compared, monkeypatch,
                                                                                    capsys):
    import sqlite3
    from open_intelligence.data import original_store
    put(root, "Begründung, berichtigt. " + SHARED + ". Ende.", at=LATE)
    assert len(newer_ids(root)) == 1

    def broken(*args, **kwargs):
        raise sqlite3.DatabaseError("file is not a database")
    monkeypatch.setattr(original_store.OriginalStore, "latest", broken)
    assert newer_ids(root) == {}
    capsys.readouterr()
    assert cli(root, "show", "f") == 0
    assert "newer version" not in capsys.readouterr().out
    app = create_app(Config(str(root), "fall", "tester", TOKEN))
    c = TestClient(app, base_url=BASE, follow_redirects=False)
    assert c.get(f"/?token={TOKEN}").status_code == 303
    page = c.get("/fall/f")
    assert page.status_code == 200 and "Neuere Fassung" not in page.text


def test_only_compared_members_are_named_in_what_a_package_hands_out(root, compared, tmp_path, capsys):
    cases = CaseStore(context(root, "fall"))
    proposed = put(root, "Ein vorgeschlagener Entwurf. " + SHARED, record="55")
    cases.add("f", proposed.sha256, role="target", label="UNBESTAETIGT-XYZ", authority=AUTHORITY, actor="tester",
              found_by=FoundBy.of("manual"), status="proposed")
    hint = put(root, "Ein Hinweis. " + SHARED, record="56")
    cases.add("f", hint.sha256, role="hint", label="HINWEIS-XYZ", authority=AUTHORITY, actor="tester",
              found_by=FoundBy.of("manual"))
    put(root, "Ein vorgeschlagener Entwurf, neu. " + SHARED, record="55", at=LATE)
    put(root, "Ein Hinweis, neu. " + SHARED, record="56", at=LATE)
    put(root, "Begründung, berichtigt. " + SHARED + ". Ende.", at=LATE)          # the compared target
    assert len(newer_ids(root)) == 3
    assert [m.label for m in cases.compared("f")] == ["Verband: Stellungnahme", "Gesetzentwurf, BT-Drs. 21/1"]
    out = tmp_path / "paket"
    assert package(root, out) == 0
    err = capsys.readouterr().err
    note, page = (out / "freigabe.json").read_text(), (out / "freigabe.html").read_text()
    assert [n["label"] for n in json.loads(note)["newer_versions"]] == ["Gesetzentwurf, BT-Drs. 21/1"]
    for text in (note, page, err):
        assert "UNBESTAETIGT-XYZ" not in text and "HINWEIS-XYZ" not in text


def test_a_blocked_part_is_refused_and_a_blocked_member_is_not_named_when_found_again(root):
    from open_intelligence.cases.intake import AlreadyFound, Intake, Refused
    old = put(root, "Fassung eins. " + SHARED)
    member = member_of(root, old, found_by=FoundBy.of("manual").with_(key="k"))
    newer = put(root, "Fassung zwei. " + SHARED, at=LATE)
    part = {"sha256": newer.sha256, "retrieval_id": newer.retrieval_id}
    cases = CaseStore(context(root, "fall"))
    block(root, newer.sha256)
    # the part this run found is blocked: refused, before anything is said about the member's versions
    intake = Intake(cases, "f", authority=AUTHORITY, actor="tester")
    answer = intake.propose(part, key="k", role="target", label="x", found_by=FoundBy.of("manual"))
    assert isinstance(answer, Refused) and intake.report.newer == [] and intake.report.skipped == 0
    assert not [n for n in intake.report.notes if "newer version" in n]
    assert intake.report.problems == ["a document found here is blocked here; "
                                      "it is not added to the case"]
    # the member itself is blocked, the part is readable: found again, nothing named about the blocked member
    third = put(root, "Fassung drei. " + SHARED, at="2026-12-05T10:00:00+00:00")
    block(root, old.sha256)
    intake = Intake(cases, "f", authority=AUTHORITY, actor="tester")
    answer = intake.propose({"sha256": third.sha256, "retrieval_id": third.retrieval_id}, key="k", role="target",
                            label="x", found_by=FoundBy.of("manual"))
    assert isinstance(answer, AlreadyFound) and intake.report.newer == [] and intake.report.notes == []
    assert cases.members("f")[0].id == member.id


# --- review of 18.12.2026: another part of the same document, members a run did not find again, test gaps ---------

def test_another_part_of_the_same_unchanged_document_is_not_a_newer_version(root):
    from open_intelligence.cases.intake import AlreadyFound, Intake
    # first run: DIP stored the PDF and the full text of the same Drucksache; the member got the PDF
    pdf = put(root, b"%PDF-1.4 Fassung eins", kind="drucksache-pdf", content_type="application/pdf")
    text = put(root, "Fassung eins. " + SHARED, kind="drucksache-text")
    member_of(root, pdf, found_by=FoundBy.of("manual").with_(key="dip:drucksache:2"))
    # a later run: the PDF download failed, the unchanged text part is proposed under the same key
    again = put(root, "Fassung eins. " + SHARED, kind="drucksache-text", at=LATE)
    assert again.sha256 == text.sha256
    cases = CaseStore(context(root, "fall"))
    intake = Intake(cases, "f", authority=AUTHORITY, actor="tester")
    answer = intake.propose({"sha256": again.sha256, "retrieval_id": again.retrieval_id}, key="dip:drucksache:2",
                            role="target", label="x", found_by=FoundBy.of("manual"))
    assert isinstance(answer, AlreadyFound)
    intake.finish()
    assert intake.report.newer == [] and intake.report.notes == []
    # the converse: a really newer PDF of the same Drucksache is named
    newer = put(root, b"%PDF-1.4 Fassung zwei", kind="drucksache-pdf", content_type="application/pdf",
                at="2026-12-05T10:00:00+00:00")
    intake = Intake(cases, "f", authority=AUTHORITY, actor="tester")
    intake.propose({"sha256": newer.sha256, "retrieval_id": newer.retrieval_id}, key="dip:drucksache:2",
                   role="target", label="x", found_by=FoundBy.of("manual"))
    assert [(n.kind, n.sha256) for n in intake.report.newer] == [(versions.CHANGED, newer.sha256)]


def test_a_text_member_is_not_named_when_the_unchanged_pdf_is_collected(root):
    from open_intelligence.cases.intake import Intake
    text = put(root, "Fassung eins. " + SHARED, kind="drucksache-text")
    member_of(root, text, found_by=FoundBy.of("manual").with_(key="dip:drucksache:2"))
    pdf = put(root, b"%PDF-1.4 Fassung eins", kind="drucksache-pdf", content_type="application/pdf", at=LATE)
    intake = Intake(CaseStore(context(root, "fall")), "f", authority=AUTHORITY, actor="tester")
    intake.propose({"sha256": pdf.sha256, "retrieval_id": pdf.retrieval_id}, key="dip:drucksache:2", role="target",
                   label="x", found_by=FoundBy.of("manual"))
    assert intake.report.newer == []


def test_a_statement_the_new_entry_no_longer_contains_is_named_by_the_collect_run(root, server, capsys):
    assert cli(root, "create", "f", "--title", "StromVKG") == 0
    assert cli(root, "collect", "f", "--dip-vorgang", "334922") == 0
    store = CaseStore(context(root, "fall"))
    statement = by_label(store.members("f"), "(SG1)")
    entry = by_label(store.members("f"), "Lobbyregister R000001")
    capsys.readouterr()
    # the register drops the statement SG1 from the entry
    statements = dip_case.ENTRIES["R000001"]["statements"]["statements"]
    statements[:] = [s for s in statements if s["statementNumber"] != "SG1"]
    dip_case.ENTRIES["R000001"]["registerEntryDetails"]["version"] = 4
    assert cli(root, "collect", "f", "--dip-vorgang", "334922") == 0
    out = capsys.readouterr().out
    gone = [line for line in out.splitlines() if line.startswith(f"member {statement.id} (")]
    assert len(gone) == 1 and "no longer contains it" in gone[0]
    assert len([line for line in out.splitlines() if line.startswith(f"member {entry.id} (")]) == 1
    assert out.count("member ") == 2 and out.index(gone[0]) < out.index("original(s) stored")

    # without the entry as a member: the run adds the entry anew and still names the statement once
    assert cli(root, "remove", "f", str(entry.id), "--reason", "test") == 0
    capsys.readouterr()
    assert cli(root, "collect", "f", "--dip-vorgang", "334922") == 0
    out = capsys.readouterr().out
    assert len([line for line in out.splitlines() if line.startswith(f"member {statement.id} (")]) == 1
    assert "added as proposed: 1 hint" in out


def test_finishing_a_run_names_a_member_it_did_not_find_again_once(root):
    from open_intelligence.cases.intake import Intake
    old = put(root, entry_json(("SG1", "eins"), ("SG2", "zwei")), provider="lobbyregister", kind="registerentry",
              record="R1", content_type="application/json")
    cases = CaseStore(context(root, "fall"))
    cases.create("f", title="T", actor="tester")
    statement = cases.add("f", old.sha256, role="source", label="SG2", authority=AUTHORITY, actor="tester",
                          found_by=FoundBy.of("lobbyregister", statement="SG2").with_(key="lobbyregister-statement:SG2"),
                          pointer="/statements/statements/1/text/text")
    changed = member_of(root, put(root, "Fassung eins. " + SHARED), found_by=FoundBy.of("manual").with_(key="k"))
    put(root, entry_json(("SG1", "eins")), provider="lobbyregister", kind="registerentry", record="R1", at=LATE,
        content_type="application/json")
    newer = put(root, "Fassung zwei. " + SHARED, at=LATE)
    intake = Intake(cases, "f", authority=AUTHORITY, actor="tester")
    intake.propose({"sha256": newer.sha256, "retrieval_id": newer.retrieval_id}, key="k", role="target", label="x",
                   found_by=FoundBy.of("manual"))
    assert [n.member.id for n in intake.report.newer] == [changed.id]
    intake.finish()
    assert sorted((n.member.id, n.kind) for n in intake.report.newer) == sorted(
        [(changed.id, versions.CHANGED), (statement.id, versions.GONE)])
    assert len(intake.report.notes) == 2
    assert len([n for n in intake.report.notes if n.startswith(f"member {changed.id} (")]) == 1


def test_a_collect_run_a_source_ends_half_way_prints_its_notes_and_problems(root, server, monkeypatch, capsys):
    from open_intelligence.acquisition.common import InvalidResponse
    from open_intelligence.cases import collect
    from open_intelligence.cli_common import FAILED
    assert cli(root, "create", "f", "--title", "StromVKG") == 0
    assert cli(root, "collect", "f", "--dip-vorgang", "334922", "--no-lobbyregister") == 0
    members = CaseStore(context(root, "fall")).members("f")
    committee, middle = by_label(members, "Beschlussempfehlung"), by_label(members, "Unterrichtung")
    block(root, middle.sha256)
    doc = dict(dip_case.DOCS["2"][0], aktualisiert="2026-07-20T10:00:00+02:00")
    dip_case.DOCS["2"] = (doc, dip_case.COMMITTEE + " Berichtigung.")

    def fails(*args, **kwargs):
        raise InvalidResponse("Lobbyregister search: response lacks 'results'")
    monkeypatch.setattr(collect, "collect_lobbyregister", fails)   # the register fails after the DIP part
    capsys.readouterr()
    code = cli(root, "collect", "f", "--dip-vorgang", "334922")
    out = capsys.readouterr()
    assert code == FAILED   # nothing was added: the run failed, as before
    assert "source not reachable or invalid" in out.err
    assert "problem: a document found here is blocked here" in out.err
    assert f"member {committee.id} (Beschlussempfehlung" in out.out and "the source has a newer version" in out.out
    assert "original(s) stored" in out.out


def test_a_newer_version_in_the_area_read_second_is_named(root):
    # the workspace holds the record with the member's bytes; the public area a later retrieval with other bytes
    old = put(root, "Fassung eins. " + SHARED)
    member = member_of(root, old)
    public = context(root, None).originals()
    record = OriginalRecord(("Fassung zwei. " + SHARED).encode(), "dip", "drucksache-text", "2",
                            "https://example.test/2", "https://example.test/2", LATE, "text/plain", 200, {})
    newer = public.put(record, restrictions=public_restrictions(), authority=AUTHORITY).retrieval
    stores = context(root, "fall").readable()
    assert stores[0].directory != stores[-1].directory and len(stores) == 2   # the workspace is read first
    [found] = versions.newer_versions(CaseStore(context(root, "fall")), "f", authority=AUTHORITY)
    assert (found.member.id, found.sha256, found.retrieved_at) == (member.id, newer.sha256, LATE)


def test_of_several_records_with_newer_versions_the_newest_is_named(root):
    old = put(root, "Fassung eins. " + SHARED)
    put(root, "Fassung eins. " + SHARED, provider="bundestag-hearing", kind="hearing-statement", record="h1")
    member = member_of(root, old)
    put(root, "Fassung zwei. " + SHARED, at=LATE)                                        # DIP, earlier
    newest = put(root, "Fassung drei. " + SHARED, provider="bundestag-hearing", kind="hearing-statement",
                 record="h1", at="2026-12-07T10:00:00+00:00")                            # the hearing page, later
    put(root, "Fassung vier. " + SHARED, record="2", at="2026-12-03T10:00:00+00:00")     # DIP, in between
    [found] = versions.newer_versions(CaseStore(context(root, "fall")), "f", authority=AUTHORITY)
    assert (found.member.id, found.sha256, found.retrieved_at) == (member.id, newest.sha256,
                                                                   "2026-12-07T10:00:00+00:00")


def test_a_member_found_again_twice_in_one_run_is_named_once(root):
    from open_intelligence.cases.intake import Intake
    member = member_of(root, put(root, "Fassung eins. " + SHARED), found_by=FoundBy.of("manual").with_(key="k"))
    newer = put(root, "Fassung zwei. " + SHARED, at=LATE)
    intake = Intake(CaseStore(context(root, "fall")), "f", authority=AUTHORITY, actor="tester")
    part = {"sha256": newer.sha256, "retrieval_id": newer.retrieval_id}
    for _ in range(2):   # e.g. a Drucksache listed under two Vorgangspositionen
        intake.propose(part, key="k", role="target", label="x", found_by=FoundBy.of("manual"))
    intake.finish()
    assert [n.member.id for n in intake.report.newer] == [member.id]
    assert len(intake.report.notes) == 1 and intake.report.notes[0].startswith(f"member {member.id} (")


def test_a_hearing_or_consultation_run_names_a_member_with_a_newer_version_it_did_not_collect(root, monkeypatch,
                                                                                              capsys):
    import test_bundestag_hearings as hearing
    member = member_of(root, put(root, "Fassung eins. " + SHARED), name="h")
    put(root, "Fassung zwei. " + SHARED, at=LATE)
    capsys.readouterr()
    monkeypatch.setattr(case_cli, "TRANSPORT", hearing.Server())
    cli(root, "hearing", "h", hearing.HEARING)
    out = capsys.readouterr().out
    assert len([line for line in out.splitlines() if line.startswith(f"member {member.id} (")]) == 1
    assert out.index(f"member {member.id} (") < out.index("original(s) stored")
    monkeypatch.setattr(case_cli, "TRANSPORT", consultation.Server())
    cli(root, "consultation", "h", consultation.PAGE_URL)
    out = capsys.readouterr().out
    assert len([line for line in out.splitlines() if line.startswith(f"member {member.id} (")]) == 1


def test_a_part_of_another_provider_is_not_a_version_even_with_the_same_record_kind(root):
    from open_intelligence.cases.intake import Intake
    member_of(root, put(root, "Fassung eins. " + SHARED), found_by=FoundBy.of("manual").with_(key="k"))
    other = put(root, "Fassung zwei. " + SHARED, provider="lobbyregister", record="2", at=LATE)
    intake = Intake(CaseStore(context(root, "fall")), "f", authority=AUTHORITY, actor="tester")
    intake.propose({"sha256": other.sha256, "retrieval_id": other.retrieval_id}, key="k", role="target", label="x",
                   found_by=FoundBy.of("manual"))
    assert intake.report.newer == []


def test_half_way_run_names_member_it_did_not_find_again(root, server, monkeypatch, capsys):
    from open_intelligence.acquisition.common import InvalidResponse
    from open_intelligence.cases import collect
    assert cli(root, "create", "f", "--title", "StromVKG") == 0
    assert cli(root, "collect", "f", "--dip-vorgang", "334922", "--no-lobbyregister") == 0
    other = member_of(root, put(root, "Fassung eins. " + SHARED, record="99"))
    put(root, "Fassung zwei. " + SHARED, record="99", at=LATE)

    def fails(*a, **k):
        raise InvalidResponse("Lobbyregister search: response lacks 'results'")
    monkeypatch.setattr(collect, "collect_lobbyregister", fails)
    capsys.readouterr()
    cli(root, "collect", "f", "--dip-vorgang", "334922")
    out = capsys.readouterr().out
    assert f"member {other.id} (" in out


@pytest.mark.parametrize("command, module, function", [("hearing", "hearings", "collect_hearing"),
                                                       ("consultation", "consultations", "collect_consultation")])
def test_a_hearing_or_consultation_run_that_ends_half_way_still_names_newer_versions(root, monkeypatch, capsys,
                                                                                   command, module, function):
    import importlib
    from open_intelligence.acquisition.common import InvalidResponse
    other = member_of(root, put(root, "Fassung eins. " + SHARED, record="99"))
    put(root, "Fassung zwei. " + SHARED, record="99", at=LATE)

    def fails(*a, **k):
        raise InvalidResponse("not a page of this kind")
    monkeypatch.setattr(importlib.import_module(f"open_intelligence.cases.{module}"), function, fails)
    capsys.readouterr()
    assert cli(root, command, "f", "https://example.test/page") != 0
    out = capsys.readouterr().out
    assert f"member {other.id} (" in out
