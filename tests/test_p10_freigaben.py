"""Paket 10 (#207), Teil C (owner decisions 2, 5, 6 and 7 of 19.12.2026): the packages of a case given to a recipient
are listed in ``case show`` (text and ``--json`` key ``releases``) and in a section "Freigegebene Pakete" of the
Redaktion's case page, with recipient, purpose, date and "gilt" or "betroffen – <reasons>", always with "Dateien im
Paketordner werden nicht geprüft". ``CaseStore.released`` asks each package now: the level, every document
(``show_states`` first, so a hidden one is named by its key and state only; then ``protection.standing``, the one
rule of sources) and its typed fields (the one rule of typed fields; a field that repeats hidden wording now is
shown as ``[gesperrt]``). A newer stored version of a package document is a notice only. The record goes with
``case delete``; ``freigabe.json`` in the package folder stays (synthetic store, no network)."""

import json
import sqlite3

import pytest

from open_intelligence.acquisition.common import public_restrictions
from open_intelligence.acquisition.deletion import delete_original
from open_intelligence.cases.store import FILES_NOT_CHECKED, HIDDEN_MARK, CaseStore
from open_intelligence.cli_common import context
from open_intelligence.data import protection
from open_intelligence.data.original_store import OriginalRecord
from open_intelligence.data.scope import ScopeContext
from open_intelligence.knowledge.store import KnowledgeStore
from test_case_package import AUTHORITY, SHARED, case, cli, no_network, root  # noqa: F401 - fixtures
from test_k1_file_ways import drop_level
from test_library_protection import block, refuse
from test_p9_hostile_article import H, carries
from test_p9_hostile_package import hide, pack
from test_redaktion import client
from test_research import EVERYTHING

LABELS = ("Verband: Stellungnahme", "Gesetzentwurf, BT-Drs. 21/1")
LINKS = ("https://www.lobbyregister.bundestag.de/sg1.pdf", "https://dserver.bundestag.de/btd/21/1.pdf")


def cases(root) -> CaseStore:
    return CaseStore(context(root, "fall"))


def released(root) -> list[dict]:
    return cases(root).released("f", EVERYTHING)


def views(root, capsys) -> dict[str, str]:
    """Where released packages are shown: ``case show`` (text and ``--json``) and the Redaktion's case page."""
    capsys.readouterr()
    assert cli(root, "show", "f") == 0
    text = capsys.readouterr().out
    assert cli(root, "show", "f", "--json") == 0
    as_json = capsys.readouterr().out
    return {"case show": text, "case show --json": as_json, "case page": client(root).get("/fall/f").text}


def section(views_: dict) -> dict[str, str]:
    """Only the part of each view that lists the released packages."""
    return {"case show": views_["case show"].split("Freigegebene Pakete", 1)[1],
            "case show --json": json.dumps(json.loads(views_["case show --json"])["releases"], ensure_ascii=False),
            "case page": views_["case page"].split('id="pakete"', 1)[1].split("</ul>", 1)[0]}


@pytest.fixture
def packed(root, case, tmp_path):
    out = tmp_path / "paket"
    assert pack(root, out) == 0
    return out


def test_an_unchanged_package_holds_and_every_view_says_its_files_are_not_checked(root, case, packed, capsys):
    [row] = released(root)
    assert row["holds"] and row["affected"] == [] and row["notices"] == []
    assert row["recipient"] == "Finanzwende" and row["purpose"] == "Hilfestellung zur Recherche"
    assert row["files_checked"] is False
    shown = views(root, capsys)
    assert "für Finanzwende, Zweck Hilfestellung zur Recherche: gilt" in shown["case show"]
    assert FILES_NOT_CHECKED in shown["case show"] and FILES_NOT_CHECKED in shown["case page"]
    assert "Freigegebene Pakete" in shown["case page"] and "status-ok\">gilt" in section(shown)["case page"]
    [listed] = json.loads(shown["case show --json"])["releases"]
    assert listed["holds"] is True and listed["recipient"] == "Finanzwende"
    # the stored note names its documents; the list names none of them
    for part in section(shown).values():
        assert not any(label in part for label in LABELS) and not any(link in part for link in LINKS)


def test_a_case_without_a_package_shows_no_section(root, case, capsys):
    shown = views(root, capsys)
    assert "Freigegebene Pakete" not in shown["case show"] and "Freigegebene Pakete" not in shown["case page"]
    assert "releases" not in json.loads(shown["case show --json"])     # as before Paket 10


# -- what makes a package affected ------------------------------------------------------------------------------------

def blocked_here(root, case, monkeypatch):
    block(root, case["letter"])


def blocked_in_public(root, case, monkeypatch):
    block(root, case["letter"], None)


def refused_by_its_rules(root, case, monkeypatch):
    refuse(monkeypatch, case["letter"].retrieval_id)


def deleted_in_public(root, case, monkeypatch):
    assert delete_original(context(root, None), EVERYTHING, case["letter"].retrieval_id, actor="tester").complete


def barred_from_passing_on(root, case, monkeypatch):
    knowledge = KnowledgeStore(context(root, "fall"), EVERYTHING)
    claim = knowledge.add_verbatim_claim(sha256=case["letter"].sha256, quote=SHARED[:60], actor="tester")["claim"]
    knowledge.block("claim", claim, reason="legal_requirement", actor="tester")


# change -> (what the reasons say, whether S1 is hidden in the views)
CHANGES = {
    "block": (blocked_here, "S1: gesperrt", True),
    "public block": (blocked_in_public, "S1: gesperrt", True),
    "source rules refuse": (refused_by_its_rules, "S1: entzogen", True),
    "public deletion": (deleted_in_public, "S1: entzogen", True),
    "passing on barred": (barred_from_passing_on, "S1: claim 1 is blocked (legal_requirement), so the document it "
                                                  "rests on as a whole may not be passed on", False),
}


@pytest.mark.parametrize("how", sorted(CHANGES))
def test_a_package_whose_document_may_no_longer_go_out_is_affected_and_names_no_hidden_document(
        root, case, packed, capsys, monkeypatch, how):
    change, reason, hidden = CHANGES[how]
    change(root, case, monkeypatch)
    [row] = released(root)
    assert not row["holds"] and reason in row["affected"]
    shown = views(root, capsys)
    assert reason in shown["case show"] and "betroffen" in section(shown)["case page"]
    if hidden:
        # the hidden statement is named by its key and state only: not by its label, link or SHA-256 (Paket 8)
        for name, text in shown.items():
            assert LABELS[0] not in text and LINKS[0] not in text, name
            assert case["letter"].sha256[:12] not in text, name
    for part in section(shown).values():
        assert case["letter"].sha256[:12] not in part and case["law"].sha256[:12] not in part


def test_a_package_is_affected_when_the_workspace_has_no_level_any_more(root, case, packed):
    drop_level(root, "fall")
    [row] = released(root)
    assert not row["holds"] and any("the protection level is not set or unknown" in reason for reason in row["affected"])


@pytest.mark.parametrize("field", ("recipient", "purpose"))
def test_a_recipient_or_purpose_that_now_repeats_hidden_wording_is_shown_hidden_and_affects_the_package(
        root, case, tmp_path, capsys, field):
    out = tmp_path / "paket"
    assert (pack(root, out, H) if field == "recipient" else pack(root, out, "Finanzwende", H)) == 0
    [row] = released(root)
    assert row["holds"] and row[field] == H           # nothing hidden yet: shown as given
    hide(root)
    [row] = released(root)
    assert not row["holds"] and row[field] == HIDDEN_MARK
    assert any(reason.startswith(f"the {field} repeats") for reason in row["affected"])
    shown = views(root, capsys)
    assert carries(shown) == []
    assert HIDDEN_MARK in section(shown)["case show"]


def test_a_reason_for_a_full_text_that_now_repeats_hidden_wording_affects_the_package(root, case, tmp_path):
    out = tmp_path / "paket"
    assert pack(root, out, "Finanzwende", "Hilfestellung zur Recherche", "--full-text", f"S1={H}") == 0
    assert released(root)[0]["holds"]
    hide(root)
    [row] = released(root)
    assert not row["holds"] and any(r.startswith("the reason for the full text of S1 repeats") for r in row["affected"])
    assert carries({"row": json.dumps(row, ensure_ascii=False)}) == []


def test_a_document_that_went_out_in_full_and_may_no_longer_go_out_in_full_affects_the_package(root, case, packed):
    """T1 (official) went out in full; a copy of the same bytes stored later bars passing it on in full."""
    [copy] = (packed / "originale").iterdir()      # the bytes of T1, as they went out
    record = OriginalRecord(copy.read_bytes(), "dip", "document", "drucksache-zweit.txt", "https://example.test/zweit",
                            "https://example.test/zweit", "2026-11-18T10:00:00+00:00", "text/plain", 200,
                            {"full_text_disclosure": False})
    context(root, None).originals().put(record, restrictions=public_restrictions(), authority=AUTHORITY)
    [row] = released(root)
    assert not row["holds"]
    assert any(r.startswith("T1: the document may not be passed on in full") for r in row["affected"])
    assert not any(case["law"].sha256[:12] in r for r in row["affected"])


def test_a_statement_that_went_out_in_full_under_a_recorded_permission_holds(root, case, tmp_path):
    out = tmp_path / "paket"
    assert pack(root, out, "Finanzwende", "Hilfestellung zur Recherche", "--full-text",
                "S1=Erlaubnis des Verbands per E-Mail vom 21.11.2026") == 0
    [row] = released(root)
    assert row["holds"] and row["affected"] == []


def test_a_newer_stored_version_of_a_package_document_is_a_notice_only(root, case, packed, capsys):
    record = OriginalRecord(("Begründung, berichtigt. " + SHARED + ". Ende.").encode(), "dip", "document",
                            "drucksache.txt", "https://example.test/drucksache.txt",
                            "https://example.test/drucksache.txt", "2026-12-01T10:00:00+00:00", "text/plain", 200, {})
    context(root, None).originals().put(record, restrictions=public_restrictions(), authority=AUTHORITY)
    [row] = released(root)
    assert row["holds"] and row["affected"] == []
    assert [n.split(":", 1)[0] for n in row["notices"]] == ["T1"] and "2026-12-01" in row["notices"][0]
    shown = views(root, capsys)
    assert "Hinweis: T1:" in shown["case show"] and "Hinweis: T1:" in section(shown)["case page"]
    assert ": gilt" in shown["case show"]


def test_a_document_that_cannot_be_checked_now_affects_the_package_and_is_named_by_its_key(
        root, case, packed, monkeypatch):
    real = ScopeContext.show_states
    letter = case["letter"].sha256
    monkeypatch.setattr(ScopeContext, "show_states", lambda self, sha256s, operations, *, authority: {
        sha: ("unavailable" if sha == letter else state)
        for sha, state in real(self, list(sha256s), operations, authority=authority).items()})
    [row] = released(root)
    assert not row["holds"] and "S1: derzeit nicht prüfbar" in row["affected"]


def test_standing_reads_only_and_issues_no_permit(root, case, packed):
    before = protection.outstanding()
    ctx = context(root, "fall")
    assert protection.standing(ctx, EVERYTHING, case["law"].sha256, full_text=True) is None
    assert protection.outstanding() == before


# -- the record and case delete (decision 2) ---------------------------------------------------------------------------

def test_the_record_goes_with_the_case_and_the_release_note_in_the_folder_stays(root, case, packed):
    note = (packed / "freigabe.json").read_bytes()
    assert len(released(root)) == 1
    cases(root).delete("f", authority=EVERYTHING, actor="tester")
    with sqlite3.connect(cases(root).path) as db:
        assert db.execute("SELECT count(*) FROM releases").fetchone()[0] == 0
    assert (packed / "freigabe.json").read_bytes() == note
    cases(root).create("f", title="Neu", actor="tester")
    assert released(root) == []


def test_no_unused_way_to_record_a_release_is_left():
    assert not hasattr(CaseStore, "record_release")
