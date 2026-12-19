"""Paket 9 (#207), Korrektur 1, the case world: what the checks of stages 1 to 4 found open.

- ``case correct`` refuses a member whose original is withdrawn (deleted, or a copy's rules refuse reading), not only
  a blocked one; a corrected field is one line also for NEL and the line and paragraph separators; who corrected a
  member last is recorded with its Fundweg;
- a printed-matter number a person typed into a label never drives a DIP search;
- a package is refused for ``[[`` in the query of a recorded search (mutant m4) and for hidden wording in the note of
  a search (mutant m7);
- hidden wording imported into a case (its title, its question, a label a source gave) never reaches a package;
- ``[[`` with each of five invisible characters in every field typed into a case or given to a package, and hidden
  wording written otherwise (decomposed umlauts, Markdown inside, doubled spaces) in the case title."""

import json
import unicodedata

import pytest

from open_intelligence.cases import collect
from open_intelligence.cases.store import CaseError, CaseStore, FoundBy, Method
from open_intelligence.cli_common import context, operator_authority
from open_intelligence.comparison import run as comparison
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import StoreError
from open_intelligence.knowledge.articles import SHARES_UNREADABLE
from open_intelligence.redaktion.messages import german
from test_case_package import AUTHORITY, case, cli, no_network, put, root  # noqa: F401 - fixtures
from test_p9_hostile_article import H, INVISIBLE, carries, files
from test_p9_hostile_package import hide, pack
from test_research import EVERYTHING

READ = operator_authority("tester", {Operation.READ})
VARIANTS = {"decomposed umlauts": unicodedata.normalize("NFD", H),
            "markdown inside": H.replace("geheimen Vermerk", "**geheimen Vermerk**"),
            "doubled spaces": H.replace(" ", "  ")}


def cases(root) -> CaseStore:
    return CaseStore(context(root, "fall"))


def member(root, number):
    return next(m for m in cases(root).members("f") if m.id == number)


def told(capsys) -> str:
    captured = capsys.readouterr()
    return captured.out + captured.err


# -- case correct: the states of an original, one line, who corrected ---------------------------------------------------

def _refused_for(store, number, state):
    before = member(store["root"], number)
    with pytest.raises(CaseError) as refused:
        store["cases"].correct("f", member=number, label="Neu", actor="tester", authority=READ)
    assert str(refused.value) == (f"member {number}: its original may not be shown here now ({state}); what names it "
                                  f"stays hidden and is not corrected. Remove it from the case: case remove f "
                                  f"{number} --reason …")
    assert "Verband" not in str(refused.value) and before.sha256[:8] not in str(refused.value)
    assert member(store["root"], number) == before


def test_a_member_whose_original_was_deleted_is_not_corrected(root, case):
    context(root, None).originals().delete(case["letter"].retrieval_id, authority=EVERYTHING)
    _refused_for({"root": root, "cases": cases(root)}, 1, "withdrawn")


def test_a_member_whose_copy_may_not_be_read_any_more_is_not_corrected(root, case):
    store = cases(root)

    def refuse(*args, **kwargs):
        raise StoreError("restricted")
    store.ctx.permitted_copies = refuse
    _refused_for({"root": root, "cases": store}, 1, "withdrawn")


@pytest.mark.parametrize("state", ["withdrawn", "blocked", "deleted"])
def test_every_state_but_ok_refuses_the_correction(root, case, monkeypatch, state):
    store = cases(root)
    monkeypatch.setattr(store, "show_states", lambda digests, authority: dict.fromkeys(digests, state))
    _refused_for({"root": root, "cases": store}, 1, state)


@pytest.mark.parametrize("separator", ["\x85", "\u2028", "\u2029", "\x9b", "\x1e"])
@pytest.mark.parametrize("field", ["label", "title", "query"])
def test_a_corrected_field_with_a_line_break_of_any_kind_is_refused(root, case, separator, field):
    cases(root).record_search("f", source="lobbyregister", query="Rente", found=1, taken=1, actor="tester")
    where = {"label": {"member": 1}, "title": {}, "query": {"search": 1}}[field]
    before = (cases(root).get("f"), cases(root).members("f"), cases(root).searches("f"))
    with pytest.raises(CaseError, match=f"--{field} is one line of at most 500 characters"):
        cases(root).correct("f", actor="tester", authority=READ, **where, **{field: f"erste{separator}zweite"})
    assert (cases(root).get("f"), cases(root).members("f"), cases(root).searches("f")) == before


def test_who_corrected_a_member_last_is_recorded_with_its_fundweg(root, case):
    cases(root).correct("f", member=1, label="Erste Fassung", actor="tester", authority=READ)
    cases(root).correct("f", member=1, note="zweite", actor="someone-else", authority=READ)
    found_by = member(root, 1).found_by
    assert found_by.get("corrected_by") == "someone-else" and found_by.get("label_origin") == "person"
    assert found_by.get("corrected_at", "").endswith("+00:00")
    assert "corrected_by" not in member(root, 2).found_by.fields


# -- a number a person typed drives no DIP search ------------------------------------------------------------------------

def test_a_number_a_person_typed_into_the_label_of_a_dip_document_drives_no_search(root, case):
    protocol = put(root, b"Plenarprotokoll. Rede zum Gesetz.", "plpr-21-5.txt", "dip")
    added = cases(root).add("f", protocol.sha256, role="target", label="BT-PlPr. 21/5 (2026-03-01)",
                            authority=AUTHORITY, actor="tester",
                            found_by=FoundBy.of(Method.DIP, position="Plenarprotokoll", date="2026-03-01"))
    assert collect.printed_matters_of(cases(root), "f", AUTHORITY) == set()     # no number in its label
    cases(root).correct("f", member=added.id, label="Entwurf, BT-Drs. 99/1234", actor="tester", authority=READ)
    assert member(root, added.id).found_by.get("printed_matter") is None
    assert collect.printed_matters_of(cases(root), "f", AUTHORITY) == set()


# -- searches reaching a package (mutants m4 and m7) ----------------------------------------------------------------------

@pytest.mark.parametrize("invisible", ["", *INVISIBLE])
def test_brackets_in_the_query_of_a_search_hold_the_package(root, case, tmp_path, capsys, invisible):
    cases(root).record_search("f", source="lobbyregister", query=f"Rente [{invisible}[S1]]", found=1, taken=1,
                              actor="tester")
    out = tmp_path / "paket"
    assert pack(root, out) != 0
    assert "the query of search 1 holds [[" in told(capsys) and not out.exists()


def test_hidden_wording_in_the_note_of_a_search_holds_the_package(root, case, tmp_path, capsys):
    cases(root).record_search("f", source="lobbyregister", query="Rente", found=1, taken=1, actor="tester")
    cases(root).correct("f", search=1, note=f"Notiz: {H}", actor="tester", authority=READ)
    hide(root)
    out = tmp_path / "paket"
    assert pack(root, out) != 0
    message = told(capsys)
    assert "the note of search 1 repeats" in message and H not in message and not out.exists()


def test_a_search_note_with_brackets_is_no_obstacle(root, case, tmp_path):
    """Notes are checked for hidden and shared wording only, not for ``[[`` (owner question 4 of Korrektur 1)."""
    cases(root).record_search("f", source="lobbyregister", query="Rente", found=1, taken=1, actor="tester",
                              note="Treffer [[1]] und [[2]]")
    assert pack(root, tmp_path / "paket") == 0


# -- hidden wording imported into a case ---------------------------------------------------------------------------------

@pytest.fixture
def imported(root, tmp_path, request):
    """A case imported from an order whose title, description (the question) or source label is H."""
    letter = put(root, b"Wir schlagen eine Positivliste vor. Ende.", "stellungnahme.txt", "lobbyregister")
    law = put(root, b"Begruendung. Eine Positivliste. Ende.", "drucksache.txt", "dip")
    where = request.param
    order = {"format": comparison.ORDER_FORMAT, "title": H if where == "title" else "Fall",
             "settings": {"min_tokens": 3},
             "sources": [{"label": H if where == "label" else "Verband", "sha256": letter.sha256,
                          "date": "2026-01-10"}],
             "targets": [{"label": "Gesetzentwurf, BT-Drs. 21/1", "sha256": law.sha256, "date": "2026-02-01"}]}
    if where == "question":
        order["description"] = H
    path = tmp_path / "order.json"
    path.write_text(json.dumps(order))
    assert cli(root, "import", "f", str(path)) == 0
    return where


@pytest.mark.parametrize("imported", ["title", "question", "label"], indirect=True)
def test_hidden_wording_imported_into_a_case_never_reaches_its_package(root, imported, tmp_path, capsys):
    hide(root)
    out = tmp_path / "paket"
    assert pack(root, out) != 0
    assert carries(files(out) if out.is_dir() else {}) == [] and H not in told(capsys)


# -- '[[' with invisible characters, and hidden wording written otherwise ------------------------------------------------

@pytest.mark.parametrize("invisible", INVISIBLE)
@pytest.mark.parametrize("field", ["title", "question", "label", "query"])
def test_brackets_kept_apart_in_a_field_typed_into_a_case_are_refused(root, case, invisible, field):
    cases(root).record_search("f", source="lobbyregister", query="Rente", found=1, taken=1, actor="tester")
    where = {"label": {"member": 1}, "query": {"search": 1}}.get(field, {})
    with pytest.raises(CaseError, match=f"nothing corrected: the {field} of .* holds \\[\\["):
        cases(root).correct("f", actor="tester", authority=READ, **where, **{field: f"x [{invisible}[S1]]"})


@pytest.mark.parametrize("invisible", INVISIBLE)
@pytest.mark.parametrize("field", ["recipient", "purpose", "hosting", "reason"])
def test_brackets_kept_apart_in_a_field_of_a_package_are_refused(root, case, tmp_path, capsys, invisible, field):
    value = f"Verband [{invisible}[S1]]"
    given = {"recipient": (value, "Zweck"), "purpose": ("Finanzwende", value),
             "hosting": ("Finanzwende", "Zweck", "--hosting", value),
             "reason": ("Finanzwende", "Zweck", "--full-text", f"S1={value}")}[field]
    assert pack(root, tmp_path / "paket", *given) != 0
    assert "holds [[" in told(capsys) and not (tmp_path / "paket").exists()


@pytest.mark.parametrize("variant", sorted(VARIANTS))
def test_hidden_wording_written_otherwise_as_the_case_title_never_reaches_its_package(root, case, tmp_path, variant):
    assert cli(root, "correct", "f", "--title", VARIANTS[variant]) == 0
    hide(root)
    out = tmp_path / "paket"
    assert pack(root, out) != 0
    outputs = files(out) if out.is_dir() else {}
    assert carries(outputs) == [] and carries(outputs, VARIANTS[variant]) == []
    with pytest.raises(CaseError, match="nothing corrected: the title of the case repeats"):
        cases(root).correct("f", title=VARIANTS[variant] + " ", actor="tester", authority=READ)


def test_the_redaktion_says_in_german_that_nothing_was_shared_while_the_shares_cannot_be_read():
    said = german(f"nothing shared: {SHARES_UNREADABLE}")
    assert said.startswith("Nichts geteilt: Die an diesen Bereich gerichteten Teilungen sind derzeit nicht lesbar")
