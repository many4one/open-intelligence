"""Paket 7, finding r4-faelle-3: an unchanged Verlauf finding stays unchanged when the case gains an earlier
Fassung or a person confirms the Zuordnung it rests on (ADR-068: a history reference is kept by a stable
identifier with no internal numbering).

``history_refs.find_again`` compares the step as it says something: every document key in it (the Fassung a
Zuordnung, split or merge names) counts as that Fassung's SHA-256, the Fassung the step is compared against
counts as well, and who confirmed a Zuordnung and when does not count. The stored snapshot is not changed.
A real change is still a change: another previous Fassung, another Zustand, similarity, certainty or text.
"""

from __future__ import annotations

import copy

import pytest

from open_intelligence.cases.store import CaseStore, FoundBy
from open_intelligence.cli_common import context
from open_intelligence.comparison import run as comparison
from open_intelligence.knowledge import history_refs
from open_intelligence.knowledge.store import KnowledgeStore

from test_cases import LAW_V1, LAW_V2
from test_export import AUTHORITY as EXPORT_AUTHORITY
from test_export import PURPOSE, review_and_approve, rules, setup, store_original  # noqa: F401 - fixtures
from test_knowledge import AUTHORITY, case_with_versions, no_network, put, root, store  # noqa: F401 - fixtures

A, B, C, Z = "a" * 64, "b" * 64, "c" * 64, "f" * 64
# An earlier draft: § 1 reads differently from the Gesetzentwurf.
DRAFT = "§ 1\nZiel\nZiel ist die Versorgungssicherheit in Deutschland.\n"


# -- the comparison itself, on results written by hand ------------------------------------------------------

def _position(number="1", state="unverändert", **extra):
    return {"kind": "vorschrift", "article": None, "number": number, "title": "Ziel", "start": 0, "end": 60,
            "byte_start": 0, "byte_end": 60, "state": state, "diff": [], **extra}


def _link(version="T1", similarity=1.0, certain=True, **extra):
    return {"from": {"version": version, "article": None, "number": "1"}, "similarity": similarity,
            "same_title": True, "certain": certain, **extra}


def _record(steps, documents=((("T1", A, "gesetzentwurf")), ("T2", B, "gesetzesbeschluss")), versions=None):
    documents = [{"key": k, "sha256": s, "kind": kind, "label": kind} for k, s, kind in documents]
    return {"format": comparison.RESULT_FORMAT, "documents": documents, "method": "cmp",
            "history": {"method": "history-v1", "versions": versions or [d["key"] for d in documents],
                        "chains": [{"id": "V1", "steps": steps}]}}


def _base():
    return _record([_position(state="erste Fassung"), _position(link=_link())])


def _ref(record=None):
    return history_refs.locate(record or _base(), "§ 1", "T2")


def _step(record, index=-1):
    return record["history"]["chains"][0]["steps"][index]


def test_keys_that_move_with_an_earlier_fassung_leave_the_finding_unchanged():
    ref = _ref()
    moved = _record([None, _position(state="erste Fassung"), _position(link=_link("T2"))],
                    documents=(("T1", C, "referentenentwurf"), ("T2", A, "gesetzentwurf"),
                               ("T3", B, "gesetzesbeschluss")))
    assert history_refs.find_again(moved, ref) == ("ok", "unverändert")


def test_who_confirmed_the_zuordnung_and_when_does_not_count():
    ref = _ref()
    confirmed = _base()
    _step(confirmed)["link"]["decided"] = {"decision": "same", "by": "anna", "at": "2026-12-18T10:00:00+00:00"}
    assert history_refs.find_again(confirmed, ref) == ("ok", "unverändert")
    # Nor the other way round: a confirmed snapshot against a result without the confirmation.
    assert history_refs.find_again(_base(), _ref(confirmed)) == ("ok", "unverändert")



def test_confirming_an_uncertain_zuordnung_makes_it_certain_and_that_is_a_change():
    uncertain = _record([_position(state="erste Fassung"), _position(link=_link(similarity=0.8, certain=False))])
    ref = _ref(uncertain)
    confirmed = copy.deepcopy(uncertain)
    _step(confirmed)["link"].update(certain=True, decided={"decision": "same", "by": "anna",
                                                           "at": "2026-12-18T10:00:00+00:00"})
    assert history_refs.find_again(confirmed, ref) == ("changed", "geändert: link")

@pytest.mark.parametrize("change, expected", [
    (lambda step: step.update(state="geändert"), "state"),
    (lambda step: step["link"].update(similarity=0.9), "link"),
    (lambda step: step["link"].update(certain=False), "link"),
    (lambda step: step["link"].update(same_title=False), "link"),
    (lambda step: step["link"]["from"].update(number="2"), "link"),
    (lambda step: step.update(diff=[{"op": "replace", "old": "mit Strom", "new": "mit Gas"}]), "diff"),
    (lambda step: step.update(end=61, byte_end=61), "byte_end, end"),
    (lambda step: step.update(renumbered_from=None), "renumbered_from"),  # present as null is not absent
    (lambda step: step.pop("diff"), "diff"),
])
def test_a_real_change_of_the_step_is_still_a_change(change, expected):
    ref = _ref()
    changed = _base()
    change(_step(changed))
    assert history_refs.find_again(changed, ref) == ("changed", f"geändert: {expected}")


def test_a_zuordnung_to_another_fassung_is_a_change():
    ref = _ref()
    # The step compares against T1 as before, but its Zuordnung names another Fassung of the result.
    other = _record([_position(state="erste Fassung"), _position(link=_link("T0"))],
                    documents=(("T0", C, "referentenentwurf"), ("T1", A, "gesetzentwurf"),
                               ("T2", B, "gesetzesbeschluss")), versions=["T1", "T2"])
    assert history_refs.find_again(other, ref) == ("changed", "geändert: link")
    # A key the result does not describe names no Fassung.
    dangling = _base()
    _step(dangling)["link"]["from"]["version"] = "T9"
    assert history_refs.find_again(dangling, ref) == ("changed", "geändert: link")


def test_another_previous_fassung_is_a_change_even_where_the_step_names_none():
    base = _record([None, _position(state="neu")])
    ref = _ref(base)
    other = _record([None, _position(state="neu")], documents=(("T1", C, "gesetzentwurf"),
                                                               ("T2", B, "gesetzesbeschluss")))
    assert history_refs.find_again(other, ref) == ("changed", "geändert: vorherige Fassung")
    # The first Fassung of a result compares against none.
    first = _record([_position(state="erste Fassung")], documents=(("T1", B, "gesetzesbeschluss"),))
    ref = history_refs.locate(first, "§ 1", "T1")
    later_key = _record([None, _position(state="erste Fassung")], documents=(("T0", A, "gesetzentwurf"),
                                                                             ("T1", B, "gesetzesbeschluss")))
    assert history_refs.find_again(later_key, ref) == ("changed", "geändert: vorherige Fassung")


def test_a_split_names_the_previous_fassung_a_merge_the_own_one():
    split = {"version": "T1", "article": None, "number": "2"}
    ref = _ref(_record([None, _position(state="neu", split_from=split)]))
    moved = _record([None, None, _position(state="neu", split_from={**split, "version": "T2"})],
                    documents=(("T1", C, "referentenentwurf"), ("T2", A, "gesetzentwurf"),
                               ("T3", B, "gesetzesbeschluss")))
    assert history_refs.find_again(moved, ref) == ("ok", "unverändert")
    own = _record([None, _position(state="neu", split_from={**split, "version": "T2"})])
    assert history_refs.find_again(own, ref) == ("changed", "geändert: split_from")

    # Written by hand with a position, so the step is found by its number.
    merged = {"version": "T2", "article": None, "number": "2"}
    record = _record([_position(state="erste Fassung"), _position(state="gestrichen", merged_into=merged)])
    ref = _ref(record)
    moved = copy.deepcopy(record)
    moved["documents"] = [{"key": "T0", "sha256": C, "kind": "referentenentwurf", "label": ""}] + [
        {**d, "key": {"T1": "T5", "T2": "T6"}[d["key"]]} for d in record["documents"]]
    moved["history"]["versions"] = ["T5", "T6"]
    _step(moved)["merged_into"]["version"] = "T6"
    assert history_refs.find_again(moved, ref) == ("ok", "unverändert")
    _step(moved)["merged_into"]["version"] = "T5"
    assert history_refs.find_again(moved, ref) == ("changed", "geändert: merged_into")


def test_since_names_a_fassung_by_its_checksum():
    ref = _ref(_record([_position(state="erste Fassung"), _position(link=_link(), since="T1")]))
    moved = _record([None, _position(state="erste Fassung"), _position(link=_link("T2"), since="T2")],
                    documents=(("T1", C, "referentenentwurf"), ("T2", A, "gesetzentwurf"),
                               ("T3", B, "gesetzesbeschluss")))
    assert history_refs.find_again(moved, ref) == ("ok", "unverändert")
    _step(moved)["since"] = "T1"
    assert history_refs.find_again(moved, ref) == ("changed", "geändert: since")


def test_the_stored_snapshot_is_not_changed():
    ref = _ref()
    kept = copy.deepcopy(ref)
    history_refs.find_again(_base(), ref)
    assert ref == kept and ref["snapshot"]["step"]["link"]["from"]["version"] == "T1"


# -- the same through the knowledge store and a case ----------------------------------------------------------

def _claim(store, root):
    case_with_versions(root, put(root, LAW_V1, "v1.txt", None), put(root, LAW_V2, "v2.txt", None))
    claim = store.add_claim("§ 1 bleibt im Beschluss unverändert.", kind="tatsache", rendering="sinngemaess",
                            actor="tester", case="f")
    store.add_history(claim, designation="§ 1", version="T2", actor="tester")
    store.assess(claim, decision="confirmed", note="geprüft", actor="tester", state=2)
    return claim


def _add(root, text, name, kind, date):
    original = put(root, text, name, None)
    CaseStore(context(root, "fall")).add("f", original.sha256, role="target", label=kind, authority=AUTHORITY,
                                         actor="tester", found_by=FoundBy.of("manual", kind=kind, date=date))


def test_an_earlier_fassung_added_to_the_case_keeps_the_claim_usable(store, root):
    claim = _claim(store, root)
    _add(root, DRAFT, "refe.txt", "referentenentwurf", "2025-10-01")
    assert store.verify(claim, actor="tester") == [
        {"evidence": 1, "method": "recomputed", "result": "ok", "detail": "unverändert"}]
    status = store.status(claim)
    assert (status["usable"], status["finding"], status["support"]) == (True, "verified", "confirmed")


def test_confirming_the_zuordnung_the_finding_rests_on_keeps_the_claim_usable(store, root):
    claim = _claim(store, root)
    cases = CaseStore(context(root, "fall"))
    t1, t2 = [m for m in cases.members("f") if m.role == "target"]
    cases.decide("f", earlier=(t1.sha256, "/1"), later=(t2.sha256, "/1"), decision="same", actor="anna")
    assert store.verify(claim, actor="tester")[0]["result"] == "ok"
    assert store.status(claim)["usable"]


def test_a_fassung_between_the_two_is_a_real_change(store, root):
    claim = _claim(store, root)
    # Between Gesetzentwurf and Gesetzesbeschluss, with § 1 worded as in both: the Zustand of § 1 in the
    # Beschluss stays „unverändert“, but against another Fassung.
    between = LAW_V1.replace("vier Wochen", "drei Wochen")
    _add(root, between, "zwischen.txt", "gesetzentwurf", "2026-02-01")
    outcome = store.verify(claim, actor="tester")[0]
    assert outcome["result"] == "changed" and "link" in outcome["detail"] and "vorherige Fassung" in outcome["detail"]
    assert not store.status(claim)["usable"]


def test_an_earlier_fassung_keeps_an_approved_export_valid(setup, tmp_path):
    s = setup
    k = s["knowledge"]
    claim = k.add_claim("§ 1 bleibt im Beschluss unverändert.", kind="tatsache", rendering="sinngemaess",
                        actor="jutta", case="f")
    k.add_history(claim, designation="§ 1", version="T2", actor="jutta")
    k.assess(claim, decision="confirmed", note="Verlauf", actor="jutta", state=2)
    s["articles"].create("befund", title="Befund", actor="jutta")
    s["articles"].save("befund", f"# Befund\n\nParagraf 1 blieb [[A{claim}]]. {{: .tatsache}}\n", actor="jutta")
    review_and_approve(s, slug="befund")
    assert s["exporter"].export("befund", tmp_path / "a", purpose=PURPOSE, actor="jutta")
    draft = store_original(s["public"], DRAFT, "refe.txt", provider="sec")
    s["cases"].add("f", draft.sha256, role="target", label="RefE", authority=EXPORT_AUTHORITY, actor="jutta",
                   found_by=FoundBy.of("manual", kind="referentenentwurf", date="2025-10-01"))
    assert s["exporter"].preflight("befund", purpose=PURPOSE)["obstacles"] == []
    assert k.status(claim)["usable"] and k.evidence(claim)[0]["invalidated"] is None
    assert [x["holds"] for x in s["exporter"].exports("befund")] == [True]
