"""Paket 10 (#207), Korrektur 1: the open points of the review of Teil C (p10-befunde-C.md).

W1: a package names every member of its case on its coverage page (a hint from a register by its name and link), and
the decision checked them all when it was made. ``CaseStore.released`` now asks them all again (recorded with the
release as ``checked_originals``, in the database only; ``freigabe.json`` stays as written): one that may not be shown
here now, or that the decision would refuse now, makes the package "betroffen", counted, never named. A release
recorded without them gets a notice that they are not checked. N1: the case page of a case without a package is as
before Paket 10. N2: when the shares cannot be read, recipient and purpose are shown ``[gesperrt]``. N3: ``[[`` in a
recorded recipient is no reason (``own=False``). N5: ``--json`` carries the sentence on the files of the folder.
Synthetic store, no network."""

import json
import sqlite3

import pytest

from open_intelligence.cases.store import (FILES_NOT_CHECKED, HIDDEN_MARK, OTHER_MEMBERS, OTHER_MEMBERS_UNRECORDED,
                                           CaseStore, FoundBy, Method)
from open_intelligence.cli_common import context
from open_intelligence.data.original_store import StoreError
from open_intelligence.knowledge import shared
from test_case_package import AUTHORITY, case, cli, no_network, put, root  # noqa: F401 - fixtures
from test_library_protection import block, refuse
from test_p9_hostile_package import pack
from test_redaktion import client
from test_research import EVERYTHING

HINT_NAME = "Lobbyregister R9: Geheimverband Nordwest"
HINT_LINK = "https://example.test/geheimverband"


def cases(root) -> CaseStore:
    return CaseStore(context(root, "fall"))


def released(root) -> list[dict]:
    return cases(root).released("f", EVERYTHING)


def views(root, capsys) -> dict[str, str]:
    capsys.readouterr()
    assert cli(root, "show", "f") == 0
    text = capsys.readouterr().out
    assert cli(root, "show", "f", "--json") == 0
    as_json = capsys.readouterr().out
    return {"case show": text, "case show --json": as_json, "case page": client(root).get("/fall/f").text}


@pytest.fixture
def hint(root, case):
    """A hint from the lobbying register, named on the coverage page of a package by its label, with its link."""
    entry = put(root, b"Registereintrag R9 Geheimverband Nordwest mit genug Text fuer eine Textfassung.", "r9.txt",
                "lobbyregister")
    cases(root).add("f", entry.sha256, role="hint", label=HINT_NAME, authority=AUTHORITY, actor="tester",
                    found_by=FoundBy.of(Method.LOBBYREGISTER, register_number="R9"), link=HINT_LINK)
    return entry


@pytest.fixture
def packed(root, case, hint, tmp_path):
    out = tmp_path / "paket"
    assert pack(root, out) == 0
    assert "Geheimverband Nordwest" in (out / "abdeckung.html").read_text(encoding="utf-8")   # it went out
    return out


def blocked(root, entry, monkeypatch):
    block(root, entry)


def refused_by_its_rules(root, entry, monkeypatch):
    refuse(monkeypatch, entry.retrieval_id)


def unavailable(root, entry, monkeypatch):
    from open_intelligence.data.scope import ScopeContext
    real = ScopeContext.show_states
    monkeypatch.setattr(ScopeContext, "show_states", lambda self, sha256s, operations, *, authority: {
        sha: ("unavailable" if sha == entry.sha256 else state)
        for sha, state in real(self, list(sha256s), operations, authority=authority).items()})


CHANGES = {"blocked": (blocked, "gesperrt"), "source rules refuse": (refused_by_its_rules, "entzogen"),
           "not checkable": (unavailable, "derzeit nicht prüfbar")}


@pytest.mark.parametrize("how", sorted(CHANGES))
def test_a_hint_named_on_the_coverage_page_that_may_no_longer_be_shown_affects_the_package_unnamed(
        root, case, hint, packed, capsys, monkeypatch, how):
    assert released(root)[0]["holds"]
    change, state = CHANGES[how]
    change(root, hint, monkeypatch)
    [row] = released(root)
    assert not row["holds"] and row["affected"] == [f"{OTHER_MEMBERS}: 1 {state}"]
    if how == "not checkable":
        return      # the monkeypatched state reaches ``released`` only, not the views of other processes
    shown = views(root, capsys)
    assert f"{OTHER_MEMBERS}: 1 {state}" in shown["case show"] and "betroffen" in shown["case page"]
    for name, text in shown.items():
        assert "Geheimverband" not in text and HINT_LINK not in text and hint.sha256[:12] not in text, name


def test_a_hint_the_decision_would_refuse_now_affects_the_package(root, case, hint, packed, monkeypatch):
    """Shown here, but the one rule of sources refuses it now (``protection.standing``): named as "the document"."""
    from open_intelligence.data import protection
    real = protection.standing
    monkeypatch.setattr(protection, "standing", lambda ctx, authority, sha256, **kw: (
        "the document may not be passed on" if sha256 == hint.sha256 else real(ctx, authority, sha256, **kw)))
    [row] = released(root)
    assert row["affected"] == [f"{OTHER_MEMBERS}: 1 the document may not be passed on"]


def test_the_checked_members_are_recorded_in_the_database_only(root, case, hint, packed):
    with sqlite3.connect(cases(root).path) as db:
        [note] = [json.loads(r[0]) for r in db.execute("SELECT note FROM releases")]
    assert note["checked_originals"] == sorted({case["letter"].sha256, case["law"].sha256, hint.sha256})
    assert "checked_originals" not in json.loads((packed / "freigabe.json").read_text(encoding="utf-8"))


def test_a_release_recorded_without_its_members_says_they_are_not_checked(root, case, hint, packed):
    with sqlite3.connect(cases(root).path) as db:
        [(number, text)] = db.execute("SELECT id, note FROM releases").fetchall()
        note = json.loads(text)
        del note["checked_originals"]
        db.execute("UPDATE releases SET note = ? WHERE id = ?", (json.dumps(note), number))
    block(root, hint)
    [row] = released(root)
    assert row["holds"] and row["notices"] == [OTHER_MEMBERS_UNRECORDED]


def test_a_package_with_its_members_unchanged_holds_without_notice(root, case, hint, packed):
    [row] = released(root)
    assert row["holds"] and row["affected"] == [] and row["notices"] == []


# -- N1: the case page without a package is as before ------------------------------------------------------------------

def test_the_case_page_without_a_package_has_no_extra_line(root, case):
    page = client(root).get("/fall/f").text
    # as 774ccc3 renders it: the members table, then the three empty optional sections, then the end of <main>
    assert page.split("</table>")[-1].startswith("\n\n\n</main>")


# -- N2: shares that cannot be read ------------------------------------------------------------------------------------

def test_recipient_and_purpose_are_shown_hidden_when_the_shares_cannot_be_read(root, case, tmp_path, monkeypatch):
    assert pack(root, tmp_path / "p", "Empfänger X", "Zweck Y") == 0
    import open_intelligence.data.scope as scope
    monkeypatch.setattr(scope.ScopeContext, "is_private", property(lambda self: True))
    monkeypatch.setattr(shared, "received", lambda *a, **k: [{"share": "x"}])

    def unreadable(*a, **k):
        raise StoreError("unreadable", "the shares cannot be read")
    monkeypatch.setattr(shared, "wording", unreadable)
    [row] = released(root)
    assert not row["holds"]
    assert row["recipient"] == HIDDEN_MARK and row["purpose"] == HIDDEN_MARK


# -- N3: ``[[`` in a recorded field is no reason -----------------------------------------------------------------------

def test_a_mark_opening_in_a_recorded_recipient_is_no_reason(root, case, tmp_path):
    assert pack(root, tmp_path / "p") == 0
    with sqlite3.connect(cases(root).path) as db:
        db.execute("UPDATE releases SET recipient = ?", ("Redaktion [[A1]]",))
    [row] = released(root)
    assert row["holds"] and row["recipient"] == "Redaktion [[A1]]"


# -- N5: the machine form carries the sentence too ---------------------------------------------------------------------

def test_the_json_list_says_the_files_of_the_folder_are_not_checked(root, case, tmp_path, capsys):
    assert pack(root, tmp_path / "p") == 0
    [listed] = json.loads(views(root, capsys)["case show --json"])["releases"]
    assert listed["files"] == FILES_NOT_CHECKED and listed["files_checked"] is False
