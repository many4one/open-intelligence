"""Paket 7 (r4-faelle-4): one original that may not be read here ends no collection run.

A blocked original is still refused (it never becomes a member), but the run reports it as a problem of this one
document, by the first characters of its SHA-256 and never by its title or label, goes on with the rest and ends
as partial (exit code 3). Scripted answers of the official interfaces, no network."""

import pytest

import test_bundestag_hearings as hearing_test
import test_case_collect as collect_test
from open_intelligence.cases import cli as case_cli
from open_intelligence.cases.intake import Intake
from open_intelligence.cases.store import CaseError, CaseStore, FoundBy, Method
from open_intelligence.cli_common import PARTIAL, context
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import OperatorAuthority
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.knowledge import cli as knowledge_cli

KEEPER = OperatorAuthority("tester", "open-source-research",
                           frozenset({Operation.READ, Operation.PERSIST, Operation.PROCESS}), "test")
MIDDLE = "Unterrichtung über Stellungnahme des BR und Gegenäußerung der BRg"  # the second of three DIP positions


@pytest.fixture
def root(tmp_path):
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("fall", actor="tester", purpose="test", protection="standard")
    return root


@pytest.fixture
def dip_server(monkeypatch):
    server = collect_test.Server()
    monkeypatch.setattr(case_cli, "TRANSPORT", server)
    monkeypatch.setenv("DIP_API_KEY", "dip-test")
    monkeypatch.setenv("LOBBYREGISTER_API_KEY", "lobby-test")
    return server


@pytest.fixture
def hearing_server(monkeypatch):
    server = hearing_test.Server()
    monkeypatch.setattr(case_cli, "TRANSPORT", server)
    return server


def cli(root, *argv):
    return case_cli.main([*argv, "--actor", "tester", "--store", str(root), "--workspace", "fall"])


def block(root, sha256, capsys, *pointer):
    """Block the text of this original in the workspace (privacy), as a person does on the command line; a register
    entry by the text version of one of its statements (``pointer``)."""
    def knowledge(*argv):
        assert knowledge_cli.main([*argv, "--actor", "tester", "--store", str(root), "--workspace", "fall"]) == 0
    knowledge("text", "prepare", sha256, *pointer)
    number = __import__("re").search(r"Textfassung T(\d+)", capsys.readouterr().out).group(1)
    knowledge("block", "text_version", number, "--reason", "privacy")
    capsys.readouterr()
    assert context(root, "fall").original_blocked(sha256)


def members(root, name):
    return CaseStore(context(root, "fall")).members(name)


def test_a_blocked_document_in_the_middle_of_a_procedure_ends_nothing(root, dip_server, capsys):
    assert cli(root, "create", "f", "--title", "StromVKG") == 0
    assert cli(root, "collect", "f", "--dip-vorgang", "334922", "--no-lobbyregister") == 0
    middle = next(m for m in members(root, "f") if m.label.startswith(MIDDLE))
    capsys.readouterr()
    block(root, middle.sha256, capsys)

    assert cli(root, "create", "g", "--title", "StromVKG 2") == 0
    capsys.readouterr()
    assert cli(root, "collect", "g", "--dip-vorgang", "334922", "--no-lobbyregister") == PARTIAL
    out = capsys.readouterr()
    labels = [m.label for m in members(root, "g")]
    # the documents before and after the blocked one are collected; the blocked one is not
    assert labels == ["Gesetzentwurf, BR-Drs. 293/26 (2026-05-15)",
                      "Beschlussempfehlung und Bericht, BT-Drs. 21/6998 (2026-07-08)"]
    assert middle.sha256 not in {m.sha256 for m in members(root, "g")}
    assert f"problem: original {middle.sha256[:12]} may not be read here now (blocked)" in out.err
    assert "added as proposed: 2 target" in out.out and "Review with" in out.out
    text = out.out + out.err
    assert "Unterrichtung" not in text and "21/6563" not in text and "Gegenäußerung" not in text


def test_a_blocked_register_entry_is_reported_once_and_the_later_entry_is_collected(root, dip_server, capsys):
    assert cli(root, "create", "f", "--title", "StromVKG") == 0
    assert cli(root, "collect", "f", "--dip-vorgang", "334922") == 0
    entry = next(m for m in members(root, "f") if m.label.startswith("Lobbyregister R000001"))
    capsys.readouterr()
    block(root, entry.sha256, capsys, "--pointer", "/statements/statements/0/text/text")

    assert cli(root, "create", "g", "--title", "StromVKG 2") == 0
    capsys.readouterr()
    assert cli(root, "collect", "g", "--dip-vorgang", "334922") == PARTIAL
    out = capsys.readouterr()
    found = members(root, "g")
    assert entry.sha256 not in {m.sha256 for m in found}       # neither the entry nor any of its statements
    assert [m.label for m in found if m.found_by.method == Method.LOBBYREGISTER] == ["Lobbyregister R000002: Verband"]
    assert len([m for m in found if m.found_by.method == Method.DIP]) == 3
    problems = [line for line in out.err.splitlines() if "problem:" in line]
    assert problems == [f"  problem: original {entry.sha256[:12]} may not be read here now (blocked); "
                        "it is not added to a case"]
    text = out.out + out.err
    assert "Netz GmbH" not in text and "SG1" not in text and "Stellungnahme" not in text
    # the draft bill this blocked entry names is neither named nor fetched
    assert "draft bill" not in text and collect_test.DRAFT_URL not in dip_server.urls


def test_a_blocked_entry_names_no_draft_bill_to_fetch(root, dip_server, capsys):
    assert cli(root, "create", "f", "--title", "StromVKG") == 0
    assert cli(root, "collect", "f", "--dip-vorgang", "334922") == 0
    entry = next(m for m in members(root, "f") if m.label.startswith("Lobbyregister R000001"))
    capsys.readouterr()
    # before the block, a case over the same procedure fetches the draft bill the entry names
    assert cli(root, "create", "e", "--title", "StromVKG 0") == 0
    cli(root, "collect", "e", "--dip-vorgang", "334922", "--draft-bill")
    assert collect_test.DRAFT_URL in dip_server.urls
    block(root, entry.sha256, capsys, "--pointer", "/statements/statements/0/text/text")
    fetched = len(dip_server.urls)
    assert cli(root, "create", "g", "--title", "StromVKG 2") == 0
    assert cli(root, "collect", "g", "--dip-vorgang", "334922", "--draft-bill") == PARTIAL
    assert collect_test.DRAFT_URL not in dip_server.urls[fetched:]
    assert not [m for m in members(root, "g") if m.found_by.method == Method.DRAFT_BILL]


def test_a_blocked_hearing_statement_is_skipped_and_the_next_one_collected(root, hearing_server, capsys):
    assert cli(root, "create", "f", "--title", "Altersvorsorge") == 0
    cli(root, "hearing", "f", hearing_test.HEARING)
    dgb = next(m for m in members(root, "f") if "DGB" in m.label)
    capsys.readouterr()
    block(root, dgb.sha256, capsys)

    assert cli(root, "create", "g", "--title", "Altersvorsorge 2") == 0
    capsys.readouterr()
    assert cli(root, "hearing", "g", hearing_test.HEARING) == PARTIAL
    out = capsys.readouterr()
    assert [m.label.split(":")[0] for m in members(root, "g")] == ["Verbraucherzentrale Bundesverband e. V."]
    assert f"problem: original {dgb.sha256[:12]} may not be read here now (blocked)" in out.err
    assert "Gewerkschaftsbund" not in out.out + out.err and "DGB" not in out.out + out.err


def test_the_store_still_refuses_a_blocked_original_with_its_own_error(root, dip_server, capsys):
    from open_intelligence.cases.intake import Refused
    from open_intelligence.cases.store import NotReadableHere
    assert cli(root, "create", "f", "--title", "StromVKG") == 0
    assert cli(root, "collect", "f", "--dip-vorgang", "334922", "--no-lobbyregister") == 0
    middle = next(m for m in members(root, "f") if m.label.startswith(MIDDLE))
    capsys.readouterr()
    block(root, middle.sha256, capsys)
    store = CaseStore(context(root, "fall"))
    store.create("h", title="Hand", actor="tester")
    with pytest.raises(NotReadableHere) as refused:
        store.add("h", middle.sha256, role="hint", label="by hand", authority=KEEPER, actor="tester",
                  found_by=FoundBy.of(Method.MANUAL))
    assert isinstance(refused.value, CaseError) and refused.value.state == "blocked"
    assert MIDDLE not in str(refused.value)
    # by hand on the command line it is still an error that ends the command
    assert cli(root, "add", "h", middle.sha256, "--role", "hint", "--label", "by hand") != 0
    assert "may not be read here now (blocked)" in capsys.readouterr().err
    # through the intake: refused, reported once, nothing added
    intake = Intake(store, "h", authority=KEEPER, actor="tester")
    part = {"sha256": middle.sha256}
    first = intake.propose(part, key="k1", role="hint", label=MIDDLE, found_by=FoundBy.of(Method.MANUAL))
    second = intake.propose(part, key="k2", role="hint", label=MIDDLE, found_by=FoundBy.of(Method.MANUAL))
    assert isinstance(first, Refused) and isinstance(second, Refused) and first.state == "blocked"
    assert len(intake.report.problems) == 1 and MIDDLE not in intake.report.problems[0]
    assert intake.report.added == {} and store.members("h") == []


def test_a_blocked_consultation_statement_is_skipped_and_the_next_one_collected(root, monkeypatch, capsys):
    import test_ministry_consultation as consultation_test
    monkeypatch.setattr(case_cli, "TRANSPORT", consultation_test.Server())
    assert cli(root, "create", "f", "--title", "Altersvorsorge") == 0
    cli(root, "consultation", "f", consultation_test.PAGE_URL)
    first, later = sorted(members(root, "f"), key=lambda m: m.id)
    capsys.readouterr()
    block(root, first.sha256, capsys)

    assert cli(root, "create", "g", "--title", "Altersvorsorge 2") == 0
    capsys.readouterr()
    assert cli(root, "consultation", "g", consultation_test.PAGE_URL) == PARTIAL
    out = capsys.readouterr()
    assert [m.sha256 for m in members(root, "g")] == [later.sha256]
    assert f"problem: original {first.sha256[:12]} may not be read here now (blocked)" in out.err
    author = first.label.split(":")[0]
    assert author not in out.out + out.err


def test_a_copy_refused_after_the_check_is_refused_for_this_document_only(root, dip_server, capsys):
    """Between the check of the scope and the choice of the copy a copy's rules can refuse: the same refusal."""
    from open_intelligence.cases.intake import Refused
    from open_intelligence.data.original_store import StoreError
    assert cli(root, "create", "f", "--title", "StromVKG") == 0
    assert cli(root, "collect", "f", "--dip-vorgang", "334922", "--no-lobbyregister") == 0
    sha256 = members(root, "f")[0].sha256
    store = CaseStore(context(root, "fall"))
    store.create("h", title="Hand", actor="tester")

    def refuse(*args, **kwargs):
        raise StoreError("restricted")
    store.ctx.show_state = lambda *args, **kwargs: "ok"
    store.ctx.permitted_copies = refuse
    intake = Intake(store, "h", authority=KEEPER, actor="tester")
    answer = intake.propose({"sha256": sha256}, key="k", role="hint", label="secret label",
                            found_by=FoundBy.of(Method.MANUAL))
    assert isinstance(answer, Refused) and answer.state == "restricted"
    assert intake.report.problems == [f"original {sha256[:12]} may not be read here now (restricted); "
                                      "it is not added to a case"]
    assert CaseStore(context(root, "fall")).members("h") == []


def test_the_keys_a_hearing_run_returns_leave_out_a_refused_statement(root, hearing_server, capsys):
    from open_intelligence.acquisition import bundestag_hearings
    from open_intelligence.cases import hearings
    assert cli(root, "create", "f", "--title", "Altersvorsorge") == 0
    cli(root, "hearing", "f", hearing_test.HEARING)
    dgb = next(m for m in members(root, "f") if "DGB" in m.label)
    vzbv = next(m for m in members(root, "f") if "vzbv" in m.link)
    capsys.readouterr()
    block(root, dgb.sha256, capsys)
    store = CaseStore(context(root, "fall"))
    store.create("h", title="Hand", actor="tester")
    connector = bundestag_hearings.HearingConnector(case_cli._fetcher(bundestag_hearings.policy()))
    keys = hearings.collect_hearing(Intake(store, "h", authority=KEEPER, actor="tester"), connector,
                                    store.ctx.originals(), hearing_test.HEARING)
    assert keys == [vzbv.found_by.key]


def test_an_entry_already_a_member_and_then_blocked_gives_no_statement_and_no_draft_bill(root, dip_server, capsys):
    assert cli(root, "create", "f", "--title", "StromVKG") == 0
    assert cli(root, "collect", "f", "--dip-vorgang", "334922") == 0
    entry = next(m for m in members(root, "f") if m.label.startswith("Lobbyregister R000001"))
    statement = next(m for m in members(root, "f") if m.found_by.key == "lobbyregister-statement:SG1")
    CaseStore(context(root, "fall")).remove("f", statement.id, reason="test", actor="tester", authority=KEEPER)
    capsys.readouterr()
    block(root, entry.sha256, capsys, "--pointer", "/statements/statements/0/text/text")
    fetched = len(dip_server.urls)
    assert cli(root, "collect", "f", "--dip-vorgang", "334922", "--draft-bill") == PARTIAL
    out = capsys.readouterr()
    assert collect_test.DRAFT_URL not in dip_server.urls[fetched:]
    found = members(root, "f")
    assert not [m for m in found if m.found_by.method == Method.DRAFT_BILL]
    assert "lobbyregister-statement:SG1" not in {m.found_by.key for m in found}   # nothing comes from the entry
    problems = [line for line in out.err.splitlines() if "problem:" in line]
    assert problems == [f"  problem: original {entry.sha256[:12]} may not be read here now (blocked); "
                        "it is not added to a case"]
    assert "Netz GmbH" not in out.out + out.err and "SG1" not in out.out + out.err


def test_an_open_answer_for_one_document_ends_the_run(root, dip_server, monkeypatch, capsys):
    from open_intelligence.cli_common import OK
    from open_intelligence.data.scope import ScopeContext
    assert cli(root, "create", "f", "--title", "StromVKG") == 0
    assert cli(root, "collect", "f", "--dip-vorgang", "334922", "--no-lobbyregister") == 0
    middle = next(m for m in members(root, "f") if m.label.startswith(MIDDLE))
    show_state = ScopeContext.show_state

    def open_answer(self, sha256, *args, **kwargs):
        return "unavailable" if sha256 == middle.sha256 else show_state(self, sha256, *args, **kwargs)
    monkeypatch.setattr(ScopeContext, "show_state", open_answer)
    assert cli(root, "create", "g", "--title", "StromVKG 2") == 0
    capsys.readouterr()
    code = cli(root, "collect", "g", "--dip-vorgang", "334922", "--no-lobbyregister")
    err = capsys.readouterr().err
    assert code not in (OK, PARTIAL)
    assert f"original {middle.sha256[:12]} cannot be checked now" in err
    assert [m.label for m in members(root, "g")] == ["Gesetzentwurf, BR-Drs. 293/26 (2026-05-15)"]


# --- review of 18.12.2026: draft bills of the stored entries, the printed matters of the targets, consultation keys -

SECOND_DRAFT_PAGE = collect_test.MINISTRY + "/Artikel/zweiter-entwurf.html"


@pytest.fixture
def second_draft(monkeypatch):
    """R000002 also names a draft bill (the PDF the scripted ministry serves as LINKED), so that a run that skips the
    blocked R000001 still has a readable entry to take a draft bill from."""
    entry = dict(collect_test.ENTRIES["R000002"])
    entry["regulatoryProjects"] = {"regulatoryProjects": [{
        "regulatoryProjectNumber": "RV0000003", "title": "StromVKG umsetzen",
        "draftBill": {"title": "Zweiter Entwurf zur Versorgungssicherheit Strom", "publicationDate": "2026-04-28",
                      "leadingMinistries": [{"shortTitle": "BMWE", "url": collect_test.MINISTRY + "/",
                                             "draftBillProjectUrl": SECOND_DRAFT_PAGE,
                                             "draftBillDocumentUrl": collect_test.LINKED}]}}]}
    monkeypatch.setitem(collect_test.ENTRIES, "R000002", entry)


def collected_then_entry_blocked(root, capsys):
    assert cli(root, "create", "f", "--title", "StromVKG") == 0
    assert cli(root, "collect", "f", "--dip-vorgang", "334922") == 0
    entry = next(m for m in members(root, "f") if m.label.startswith("Lobbyregister R000001"))
    capsys.readouterr()
    block(root, entry.sha256, capsys, "--pointer", "/statements/statements/0/text/text")
    return entry


def test_draft_bills_of_the_stored_entries_skip_a_blocked_entry_and_go_on(root, dip_server, second_draft, capsys):
    entry = collected_then_entry_blocked(root, capsys)
    fetched = len(dip_server.urls)
    code = cli(root, "collect", "f", "--dip-vorgang", "334922", "--no-lobbyregister", "--draft-bill")
    out = capsys.readouterr()
    assert code == PARTIAL
    problems = [line for line in out.err.splitlines() if "problem:" in line]
    assert problems == [f"  problem: original {entry.sha256[:12]} may not be read here now (blocked); "
                        "no draft bill is taken from it"]
    text = out.out + out.err
    assert "Netz GmbH" not in text and "R000001" not in text and "not valid JSON" not in text
    # the run went on: the draft bill of the readable entry is fetched, that of the blocked entry is not
    assert collect_test.LINKED in dip_server.urls[fetched:] and collect_test.DRAFT_URL not in dip_server.urls[fetched:]
    drafts = [m for m in members(root, "f") if m.found_by.method == Method.DRAFT_BILL]
    assert [m.link for m in drafts] == [collect_test.LINKED]
    assert "Review with" in out.out


def test_without_url_the_consultation_pages_skip_a_blocked_entry_and_name_it_by_its_checksum(root, dip_server,
                                                                                              second_draft, capsys):
    entry = collected_then_entry_blocked(root, capsys)
    code = cli(root, "consultation", "f")
    out = capsys.readouterr()
    assert code == PARTIAL
    assert out.err.splitlines() == [f"  problem: original {entry.sha256[:12]} may not be read here now (blocked); "
                                    "no draft bill is taken from it"]
    assert SECOND_DRAFT_PAGE in out.out and collect_test.MINISTRY + "/Artikel/entwurf.html" not in out.out
    text = out.out + out.err
    assert "Netz GmbH" not in text and "R000001" not in text and "not valid JSON" not in text


def test_draft_bills_of_the_stored_entries_end_on_an_open_answer_and_say_what_failed(root, dip_server, monkeypatch,
                                                                                    capsys):
    from open_intelligence.cases import collect
    from open_intelligence.cases.store import Unreadable
    from open_intelligence.data.scope import ScopeContext
    assert cli(root, "create", "f", "--title", "StromVKG") == 0
    assert cli(root, "collect", "f", "--dip-vorgang", "334922") == 0
    entry = next(m for m in members(root, "f") if m.label.startswith("Lobbyregister R000001"))
    store = CaseStore(context(root, "fall"))
    # an entry that cannot be read for another reason keeps its own error, never "not valid JSON"
    def damaged(member, *, authority):
        raise Unreadable(member, "stored original damaged")
    with monkeypatch.context() as patch:
        patch.setattr(store, "content", damaged)
        with pytest.raises(Unreadable) as failed:
            collect.stored_draft_bills(store, "f", KEEPER)
        assert "stored original damaged" in str(failed.value) and "not valid JSON" not in str(failed.value)
        # an entry that was read and is not JSON is said to be so
        patch.setattr(store, "content", lambda member, *, authority: b"<html>")
        with pytest.raises(Unreadable, match="not valid JSON"):
            collect.stored_draft_bills(store, "f", KEEPER)
    # an open answer ends it (nothing is decided on it), by the checksum prefix only
    show_state = ScopeContext.show_state
    monkeypatch.setattr(ScopeContext, "show_state", lambda self, sha256, *a, **k:
                        "unavailable" if sha256 == entry.sha256 else show_state(self, sha256, *a, **k))
    capsys.readouterr()
    code = cli(root, "collect", "f", "--dip-vorgang", "334922", "--no-lobbyregister", "--draft-bill")
    err = capsys.readouterr().err
    assert code not in (0, PARTIAL) and f"original {entry.sha256[:12]} cannot be checked now" in err
    assert "Netz GmbH" not in err


def test_a_blocked_target_drives_no_register_search(root, dip_server, capsys):
    assert cli(root, "create", "f", "--title", "StromVKG") == 0
    assert cli(root, "collect", "f", "--dip-vorgang", "334922") == 0
    target = next(m for m in members(root, "f") if m.label.startswith("Gesetzentwurf, BR-Drs. 293/26"))
    entry = next(m for m in members(root, "f") if m.label.startswith("Lobbyregister R000001"))
    # R000001 is found only through the printed matter 293/26: remove it, so that only that search could bring it back
    CaseStore(context(root, "fall")).remove("f", entry.id, reason="test", actor="tester", authority=KEEPER)
    capsys.readouterr()
    block(root, target.sha256, capsys)
    fetched = len(dip_server.urls)
    assert cli(root, "collect", "f", "--dip-vorgang", "334922") == PARTIAL
    out = capsys.readouterr()
    sent = dip_server.urls[fetched:]
    assert not [url for url in sent if "q=293%2F26" in url or "q=293/26" in url]
    assert not [url for url in sent if url.endswith("/registerentries/R000001")]
    assert [url for url in sent if "q=21%2F6998" in url or "q=21/6998" in url]   # a readable target still searches
    assert "lobbyregister:R000001" not in {m.found_by.key for m in members(root, "f")}
    assert f"problem: original {target.sha256[:12]} may not be read here now (blocked)" in out.err
    assert "293/26" not in out.out + out.err


def test_the_keys_a_consultation_run_returns_leave_out_a_refused_statement(root, monkeypatch, capsys):
    import test_ministry_consultation as consultation_test
    from open_intelligence.acquisition import ministry_consultation
    from open_intelligence.cases import consultations
    monkeypatch.setattr(case_cli, "TRANSPORT", consultation_test.Server())
    assert cli(root, "create", "f", "--title", "Altersvorsorge") == 0
    cli(root, "consultation", "f", consultation_test.PAGE_URL)
    first, later = sorted(members(root, "f"), key=lambda m: m.id)
    capsys.readouterr()
    block(root, first.sha256, capsys)
    store = CaseStore(context(root, "fall"))
    store.create("h", title="Hand", actor="tester")
    connector = ministry_consultation.ConsultationConnector(case_cli._fetcher(ministry_consultation.policy()))
    keys = consultations.collect_consultation(Intake(store, "h", authority=KEEPER, actor="tester"), connector,
                                              store.ctx.originals(), consultation_test.PAGE_URL)
    assert keys == [later.found_by.key]


def test_an_open_answer_for_a_target_ends_the_register_search(tmp_path, monkeypatch):
    # a member target whose state is open ('unavailable') is not skipped like a refusal: the search ends with an error
    from open_intelligence.cases import collect
    from open_intelligence.cases.store import CaseError, CaseStore, NotReadableHere
    from open_intelligence.data.scope import ScopeContext
    store = CaseStore.__new__(CaseStore)
    member = type("M", (), {"found_by": type("F", (), {"method": collect.Method.DIP})(), "role": "target",
                            "sha256": "a" * 64, "label": "Gesetzentwurf, BR-Drs. 1/26"})()
    monkeypatch.setattr(CaseStore, "members", lambda self, name: [member])
    monkeypatch.setattr(CaseStore, "check_readable", lambda self, sha256, authority:
                        (_ for _ in ()).throw(CaseError(f"original {sha256[:12]} cannot be checked now")))
    with pytest.raises(CaseError, match="cannot be checked now"):
        collect.printed_matters_of(store, "f", None)
    monkeypatch.setattr(CaseStore, "check_readable", lambda self, sha256, authority:
                        (_ for _ in ()).throw(NotReadableHere(sha256, "blocked")))
    assert collect.printed_matters_of(store, "f", None) == set()
