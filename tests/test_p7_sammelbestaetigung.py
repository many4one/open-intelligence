"""Paket 7 (finding r4-faelle-2): 'case confirm --role' takes only members still waiting for a first decision.

A paper a person rejected (its latest review is a rejection) stays rejected under the bulk form; the output says
how many were left out. Naming it again (its member id, or 'case project --confirm') still confirms it. 'case show'
and the Redaktion case page show it as 'verworfen'; the coverage and 'case projects' keep counting it as rejected,
and the comparison order does not take it."""

import json
import re

import pytest

from open_intelligence.cases.store import CaseError, CaseStore, FoundBy, member_state
from open_intelligence.cli_common import context
from test_case_collect import cli, root, server  # noqa: F401 (fixtures)
from test_knowledge import AUTHORITY, STATEMENT, put
from test_redaktion import client

COLLECT = ("collect", "f", "--dip-vorgang", "334922", "--draft-bill", "--topic-term", "Versorgungssicherheit")


def _label(member) -> str:
    found = re.search(r"\((SG\d)\)", member.label)
    return found.group(1) if found else ""


def _rejected_case(root, capsys) -> CaseStore:
    """The audit's case: project RV0000005 (SG4, SG5) rejected with a note."""
    assert cli(root, "create", "f", "--title", "StromVKG") == 0
    assert cli(root, *COLLECT) == 0
    assert cli(root, "project", "f", "RV0000005", "--reject", "--yes", "--note", "anderes Thema") == 0
    capsys.readouterr()
    return CaseStore(context(root, "fall"))


def _sources(store) -> dict[str, object]:
    return {_label(m): m for m in store.members("f") if m.role == "source"}


def test_reject_then_confirm_by_role_leaves_the_rejected_papers_out(root, server, capsys):
    store = _rejected_case(root, capsys)
    assert cli(root, "confirm", "f", "--role", "target") == 0
    assert capsys.readouterr().out.strip() == "f: 3 member(s) confirmed"  # nothing rejected: no extra words
    assert cli(root, "confirm", "f", "--role", "source") == 0
    out = capsys.readouterr().out
    assert "f: 2 member(s) confirmed; 2 rejected left out" in out
    assert "member id" in out and "case project --confirm" in out
    sources = _sources(store)
    assert {k: m.status for k, m in sources.items()} == {"SG1": "confirmed", "SG4": "proposed", "SG5": "proposed",
                                                         "SG6": "confirmed"}
    sg4 = store.reviews("f")[sources["SG4"].id]
    assert sg4["decision"] == "rejected" and sg4["note"] == "anderes Thema"
    # the rejected papers are not compared
    order = store.order("f", workspace="fall")
    labels = " ".join(s["label"] for s in order["sources"])
    assert "SG4" not in labels and "SG5" not in labels and "SG1" in labels and "SG6" in labels

    # the coverage and the project list still count them as rejected
    assert cli(root, "coverage", "f") == 0
    assert "R000004  Gleichverband  (topic; 1 ausgewertet, 0 zu bestätigen, 2 verworfen, 0 ohne Text)" \
        in capsys.readouterr().out
    assert cli(root, "projects", "f", "--all") == 0
    line = next(x for x in capsys.readouterr().out.splitlines() if x.startswith("RV0000005"))
    assert line.endswith("2 verworfen")

    # case show names them 'verworfen'; the JSON form gives the same state
    assert cli(root, "show", "f") == 0
    shown = {(_label_of(x)): x for x in capsys.readouterr().out.splitlines() if "Stellungnahme 20" in x}
    assert shown["SG4"].endswith("[verworfen]") and shown["SG5"].endswith("[verworfen]")
    assert not shown["SG1"].endswith("]") and not shown["SG6"].endswith("]")
    assert cli(root, "show", "f", "--json") == 0
    states = {_label_of(m["label"]): m["state"] for m in json.loads(capsys.readouterr().out)["members"]
              if m["role"] == "source"}
    assert states == {"SG1": "confirmed", "SG4": "rejected", "SG5": "rejected", "SG6": "confirmed"}


def _label_of(text: str) -> str:
    found = re.search(r"\((SG\d)\)", text)
    return found.group(1) if found else ""


def test_a_rejected_paper_is_still_confirmed_by_its_member_id(root, server, capsys):
    store = _rejected_case(root, capsys)
    sg4 = _sources(store)["SG4"]
    assert cli(root, "confirm", "f", str(sg4.id), "--note", "doch zum Vorhaben") == 0
    assert capsys.readouterr().out.strip() == "f: 1 member(s) confirmed"
    sources = _sources(store)
    assert sources["SG4"].status == "confirmed" and sources["SG5"].status == "proposed"
    assert store.reviews("f")[sg4.id]["decision"] == "confirmed"
    assert member_state(sources["SG4"], store.reviews("f")[sg4.id]) == "confirmed"


def test_a_member_id_named_beside_the_role_is_confirmed_and_not_counted_as_left_out(root, server, capsys):
    store = _rejected_case(root, capsys)
    sg5 = _sources(store)["SG5"]
    assert cli(root, "confirm", "f", str(sg5.id), "--role", "source") == 0
    assert "f: 3 member(s) confirmed; 1 rejected left out" in capsys.readouterr().out
    assert {k: m.status for k, m in _sources(store).items()} == {
        "SG1": "confirmed", "SG4": "proposed", "SG5": "confirmed", "SG6": "confirmed"}


def test_a_rejected_project_is_still_confirmed_with_case_project_confirm(root, server, capsys):
    store = _rejected_case(root, capsys)
    assert cli(root, "project", "f", "RV0000005", "--confirm", "--yes") == 0
    capsys.readouterr()
    sources = _sources(store)
    assert sources["SG4"].status == "confirmed" and sources["SG5"].status == "confirmed"
    assert cli(root, "projects", "f", "--all") == 0
    line = next(x for x in capsys.readouterr().out.splitlines() if x.startswith("RV0000005"))
    assert line.endswith("2 bestätigt")


def test_when_only_rejected_papers_remain_nothing_is_recorded_and_the_count_is_named(root, server, capsys):
    store = _rejected_case(root, capsys)
    assert cli(root, "confirm", "f", "--role", "source") == 0
    capsys.readouterr()
    before = store.reviews("f")
    assert cli(root, "confirm", "f", "--role", "source") != 0
    err = capsys.readouterr().err
    assert "2 rejected left out" in err and "member id" in err
    assert store.reviews("f") == before
    # with a Fundweg that has nothing open and nothing rejected the old message stays
    assert cli(root, "confirm", "f", "--role", "source", "--match", "title") != 0
    assert "name member ids or --role" in capsys.readouterr().err


def _store_case(root):
    docs = [put(root, f"Papier {n}: " + STATEMENT, f"p{n}.txt") for n in range(3)]
    store = CaseStore(context(root, "fall"))
    store.create("f", title="Titel", actor="jutta")
    ids = [store.add("f", d.sha256, role="source", label=f"Papier {n}", authority=AUTHORITY, actor="jutta",
                     found_by=FoundBy.of("manual"), status="proposed").id for n, d in enumerate(docs)]
    return store, ids


def test_the_store_rule_is_the_same_for_every_entry_point(root):
    store, ids = _store_case(root)
    store.review("f", [ids[0]], "rejected", actor="jutta", note="anderes Thema")
    store.review("f", [ids[1]], "rejected", actor="jutta")
    store.review("f", [ids[1]], "confirmed", actor="jutta")   # the latest decision counts
    store.review("f", [ids[1]], "rejected", actor="jutta")
    store.review("f", [ids[2]], "rejected", actor="jutta")
    store.review("f", [ids[2]], "confirmed", actor="jutta")
    store.review("f", [ids[2]], "rejected", actor="jutta")
    store.review("f", [ids[2]], "confirmed", actor="jutta")
    with pytest.raises(CaseError, match="2 rejected left out"):
        store.confirm("f", role="source", actor="jutta")
    with pytest.raises(CaseError, match="--match needs --role"):
        store.confirm("f", [ids[0]], match="title", actor="jutta")
    with pytest.raises(CaseError, match="no member 999"):
        store.confirm("f", [999], role="source", actor="jutta")
    states = {m.id: member_state(m, store.reviews("f").get(m.id)) for m in store.members("f")}
    assert states == {ids[0]: "rejected", ids[1]: "rejected", ids[2]: "confirmed"}
    assert store.confirm("f", [ids[0]], role="source", actor="jutta") == {"confirmed": [ids[0]],
                                                                          "rejected_left_out": 1}


def test_the_redaktion_case_page_shows_a_rejected_member_as_verworfen(root):
    store, ids = _store_case(root)
    store.review("f", [ids[0]], "rejected", actor="jutta", note="anderes Thema")
    store.review("f", [ids[1]], "confirmed", actor="jutta")
    page = client(root).get("/fall/f").text
    assert "1 bestätigte, 1 vorgeschlagene Mitglieder, 1 verworfene" in page
    rows = {n: re.search(rf"Papier {n}<br>.*?</tr>", page, re.S).group(0) for n in range(3)}
    assert ">verworfen</span>" in rows[0] and "status-nein" in rows[0]
    assert ">bestätigt</span>" in rows[1] and ">Vorschlag</span>" in rows[2]
    # the decision under the status is named in German too, never as the stored English word
    assert "verworfen von jutta" in rows[0] and "bestätigt von jutta" in rows[1]
    assert "rejected von" not in page and "confirmed von" not in page
    # nothing rejected: the count line keeps its earlier form
    store.review("f", [ids[0]], "confirmed", actor="jutta")
    page = client(root).get("/fall/f").text
    assert "2 bestätigte, 1 vorgeschlagene Mitglieder</p>" in page


def test_the_bulk_form_reads_the_latest_decision_after_a_confirmation(root):
    store, ids = _store_case(root)
    store.review("f", [ids[0]], "confirmed", actor="jutta")
    store.review("f", [ids[0]], "rejected", actor="jutta")   # the later rejection counts, not the confirmation
    done = store.confirm("f", role="source", actor="jutta")
    assert ids[0] not in done["confirmed"] and done["rejected_left_out"] == 1
