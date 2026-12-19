"""Paket 9 (#207), plan step 7a: what an Auswertungspaket carries beside its documents (recipient, purpose, hosting,
the reason of each full text) and what was typed into its case (title, question, labels, notes, searches) follows the
one rule of typed fields: asked before anything is built, and again by the decision inside the transaction that
records the release, before the output decision and the release record name recipient and purpose."""

import pytest

from open_intelligence.cases import package as package_mod
from open_intelligence.cases.store import CaseStore
from open_intelligence.cli_common import context
from test_case_package import case, cli, no_network, root  # noqa: F401 - fixtures
from test_p9_hostile_article import H, carries, files
from test_p9_hostile_package import FIELDS, hide, pack, stored


def told(capsys) -> str:
    captured = capsys.readouterr()
    return captured.out + captured.err


@pytest.mark.parametrize("field", sorted(FIELDS))
def test_a_field_of_a_package_that_repeats_hidden_wording_is_refused_by_name(root, case, tmp_path, capsys, field):
    hide(root)
    out = tmp_path / "paket"
    assert FIELDS[field](root, out) != 0
    message = told(capsys)
    assert H not in message and "repeats" in message and not out.exists()
    named = {"recipient": "the recipient", "purpose": "the purpose", "hosting": "the hosting",
             "full-text reason": "the reason for the full text of S1"}[field]
    assert named in message


@pytest.mark.parametrize("where", ["recipient", "hosting", "reason"])
def test_a_field_of_a_package_that_holds_a_mark_is_refused(root, case, tmp_path, capsys, where):
    value = "Verband [\u200b[S1]]"
    extra = {"recipient": (value, "Zweck"), "hosting": ("Finanzwende", "Zweck", "--hosting", value),
             "reason": ("Finanzwende", "Zweck", "--full-text", f"S1={value}")}[where]
    assert pack(root, tmp_path / "paket", *extra) != 0
    assert "[[" in told(capsys) and not (tmp_path / "paket").exists()


def test_a_label_a_source_gave_may_hold_brackets_a_corrected_one_may_not(root, case, tmp_path, capsys):
    cases = CaseStore(context(root, "fall"))
    member = cases.compared("f")[0]
    with cases._db() as db:          # a label as a source gave it (no person typed it: a connector's Fundweg; the
        # fixture's members come from an order, whose labels a person typed, CaseStore.typed_label, Korrektur 4)
        db.execute("UPDATE members SET label = ?, found_by = ? WHERE id = ?",
                   ("Quelle [[1]]", '{"method": "dip-procedure"}', member.id))
    assert pack(root, tmp_path / "a") == 0
    fields = {"the recipient": "Finanzwende"}
    from open_intelligence.cli_common import operator_authority
    from open_intelligence.core.foundation import Operation
    authority = operator_authority("tester", {Operation.READ, Operation.REFERENCE})
    assert cases.field_obstacles("f", authority, fields) == []
    with cases._db() as db:
        db.execute("UPDATE members SET found_by = json_set(found_by, '$.label_origin', 'person') WHERE id = ?",
                   (member.id,))
    assert cases.field_obstacles("f", authority, fields) == [
        f"the label of member {member.id} holds [[ (also with invisible characters between), which a page would "
        "show as the opening of a mark; write [ [ with a space"]
    assert pack(root, tmp_path / "b") != 0 and not (tmp_path / "b").exists()


def test_a_field_hidden_while_the_package_is_built_is_refused_by_the_last_check(root, case, tmp_path, monkeypatch,
                                                                                capsys):
    """The wording is hidden after the check before the build: the decision in the release transaction refuses, and
    nothing is recorded (no release, no package, nothing of it in the store)."""
    build = package_mod._build

    def late(*args, **kwargs):
        made = build(*args, **kwargs)
        hide(root)
        return made
    monkeypatch.setattr(package_mod, "_build", late)
    out = tmp_path / "paket"
    assert pack(root, out, "Finanzwende", H) != 0
    assert H not in told(capsys) and not out.exists()
    assert CaseStore(context(root, "fall")).releases("f") == []
    assert carries(stored(root)) == []


def test_the_last_check_refuses_on_its_own(root, case, tmp_path, monkeypatch, capsys):
    """Without the check before the build, the decision alone refuses a field typed into the case."""
    hide(root)
    with CaseStore(context(root, "fall"))._db() as db:
        db.execute("UPDATE cases SET question = ? WHERE name = 'f'", (f"Frage: {H}",))
    monkeypatch.setattr(package_mod, "_refuse_fields", lambda *args: None)
    out = tmp_path / "paket"
    assert pack(root, out) != 0
    message = told(capsys)
    assert "the question of the case repeats" in message and H not in message
    assert not out.exists() and CaseStore(context(root, "fall")).releases("f") == []


def test_a_field_that_cannot_be_checked_now_is_refused(root, case, tmp_path, monkeypatch, capsys):
    from open_intelligence.data.original_store import StoreError
    from open_intelligence.knowledge import articles

    def broken(self, texts):
        raise StoreError("store_unavailable", "the wording marks are not complete")
    hide(root)
    monkeypatch.setattr(articles.HiddenWordings, "look_up", broken)
    assert pack(root, tmp_path / "paket") != 0
    assert "cannot be checked" in told(capsys) and not (tmp_path / "paket").exists()


def test_without_anything_hidden_every_field_reaches_the_package(root, case, tmp_path):
    out = tmp_path / "paket"
    assert pack(root, out, "Empfänger X", "Zweck Y", "--hosting", "Seite Z", "--full-text", "S1=Erlaubnis W") == 0
    got = files(out)
    for text in ("Empfänger X", "Zweck Y", "Seite Z", "Erlaubnis W"):
        assert carries(got, text), text


def test_a_field_is_refused_before_anything_is_built(root, case, tmp_path, monkeypatch, capsys):
    hide(root)

    def never(*args, **kwargs):
        raise AssertionError("the package was built before its fields were checked")
    monkeypatch.setattr(package_mod, "_build", never)
    assert pack(root, tmp_path / "paket", "Finanzwende", H) != 0
    message = told(capsys)
    assert "the purpose repeats" in message and "built before" not in message
