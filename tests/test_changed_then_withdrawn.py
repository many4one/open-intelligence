"""Evidence recorded as changed and whose original is withdrawn later is hidden (#207, Paket 3 point 4, owner
decision of 17.12.2026): it is asked at every read and by the final check, hidden as withdrawn while that holds, and
nothing is recorded for it; the „changed“ stays."""

from __future__ import annotations

import copy
import sqlite3

from open_intelligence.knowledge.store import KnowledgeStore, recompute_case

from test_export import AUTHORITY, no_network, root, rules, setup  # noqa: F401 (fixtures)
from test_fault_is_no_withdrawal import _forbidding


def _rows(s, sql):
    db = sqlite3.connect(f"file:{s['knowledge'].path}?mode=ro", uri=True)
    try:
        return db.execute(sql).fetchall()
    finally:
        db.close()


def _changed(s):
    """A claim resting on a Verlauf finding of the public law versions, recorded as changed."""
    k = s["knowledge"]
    claim = k.add_claim("Die Vorschrift wurde im Verfahren neu gefasst.", kind="tatsache", rendering="sinngemaess",
                        actor="jutta", case="f")
    k.add_history(claim, designation="§ 1", version="T2", actor="jutta")
    changed = copy.deepcopy(recompute_case(s["ctx"], "f", "jutta"))
    step = next(c for c in changed["history"]["chains"]
                if c["steps"][1] and c["steps"][1]["number"] == "1")["steps"][1]
    step["state"] = "geändert" if step["state"] != "geändert" else "unverändert"
    s["honest"]["override"] = changed
    assert k.verify(claim, actor="jutta")[0]["result"] == "changed"
    s["honest"].pop("override")
    evidence = k.evidence(claim)[0]
    assert evidence["invalidated"]["cause"] == "changed" and not evidence["hidden"]
    return claim, evidence["id"]


def _withdraw(rules):
    before = rules.current
    rules.current = lambda retrieval: _forbidding(rules, retrieval)
    return before


def test_changed_evidence_whose_original_is_withdrawn_is_hidden_and_nothing_is_recorded(setup, rules):
    s = setup
    claim, evidence = _changed(s)
    recorded = _rows(s, "SELECT evidence, cause, detail, at, actor FROM invalidations")
    states = _rows(s, "SELECT count(*) FROM evidence_states")
    _withdraw(rules)
    k = KnowledgeStore(s["ctx"], AUTHORITY)
    shown = next(e for e in k.evidence(claim) if e["id"] == evidence)
    assert shown["hidden"] == "withdrawn"
    assert shown["invalidated"]["cause"] == "changed"                   # the „changed“ stays
    assert _rows(s, "SELECT evidence, cause, detail, at, actor FROM invalidations") == recorded
    assert _rows(s, "SELECT count(*) FROM evidence_states") == states   # nothing recorded


def test_the_claim_text_is_hidden_and_the_claim_not_usable(setup, rules):
    s = setup
    claim, _ = _changed(s)
    _withdraw(rules)
    k = KnowledgeStore(s["ctx"], AUTHORITY)
    status = k.status(claim)
    assert not status["usable"]
    assert k.claim(claim)["text_hidden"]


def test_the_final_check_asks_changed_evidence_afresh(setup, rules):
    s = setup
    claim, evidence = _changed(s)
    k = KnowledgeStore(s["ctx"], AUTHORITY)
    assert k._fresh_check(claim) is None
    _withdraw(rules)
    found = k._fresh_check(claim)                     # the same store, no read in between: asked afresh
    assert found and f"evidence {evidence}" in found and "no longer permitted" in found


def test_permitted_again_the_evidence_shows_again(setup, rules):
    s = setup
    claim, evidence = _changed(s)
    before = _withdraw(rules)
    k = KnowledgeStore(s["ctx"], AUTHORITY)
    assert next(e for e in k.evidence(claim) if e["id"] == evidence)["hidden"] == "withdrawn"
    rules.current = before
    shown = next(e for e in k.evidence(claim) if e["id"] == evidence)
    assert not shown["hidden"] and shown["invalidated"]["cause"] == "changed"
    assert k.withdrawn_but_permitted() == []          # it was never recorded as withdrawn


def test_an_original_that_cannot_be_checked_hides_changed_evidence(setup, rules, monkeypatch):
    s = setup
    claim, evidence = _changed(s)
    k = KnowledgeStore(s["ctx"], AUTHORITY)
    monkeypatch.setattr(k, "_permission", lambda sha, cache=None: ("unavailable", "index damaged"))
    shown = next(e for e in k.evidence(claim) if e["id"] == evidence)
    assert shown["hidden"] == "permission not checkable"
    assert k.claim(claim)["text_hidden"] == "permission of a source not checkable"


def test_evidence_without_a_record_is_still_recorded_as_withdrawn(setup, rules):
    s = setup
    claim, changed = _changed(s)
    k = s["knowledge"]
    other = k.add_history(claim, designation="§ 1", version="T1", actor="jutta")["evidence"]
    _withdraw(rules)
    KnowledgeStore(s["ctx"], AUTHORITY).evidence(claim)
    causes = dict(_rows(s, "SELECT evidence, cause FROM invalidations"))
    assert causes[changed] == "changed" and causes[other] == "withdrawn"


def test_a_store_that_is_only_read_hides_it_as_withdrawn_and_records_nothing(setup, rules):
    s = setup
    claim, evidence = _changed(s)
    states = _rows(s, "SELECT count(*) FROM evidence_states")
    _withdraw(rules)
    k = KnowledgeStore(s["ctx"], AUTHORITY, read_only=True)
    assert next(e for e in k.evidence(claim) if e["id"] == evidence)["hidden"] == "withdrawn"
    assert _rows(s, "SELECT count(*) FROM evidence_states") == states


def test_once_the_text_is_released_the_final_check_lets_the_claim_through(setup, rules):
    """As for a recorded withdrawal: a person released the claim's text for the hidden piece."""
    s = setup
    claim, evidence = _changed(s)
    _withdraw(rules)
    k = KnowledgeStore(s["ctx"], AUTHORITY)
    assert k._fresh_check(claim)
    assert evidence in k.release_text(claim, actor="anna", note="geprüft")["evidence"]
    assert k._fresh_check(claim) is None and not k.claim(claim)["text_hidden"]


def test_a_check_that_reads_only_finds_the_hidden_claim_text_without_a_read_before(setup, rules):
    from open_intelligence.knowledge.articles import foreign_text_obstacles
    s = setup
    claim, _ = _changed(s)
    text = "Bericht: Die Vorschrift wurde im Verfahren neu gefasst. Ende."
    assert not any(f"hidden claim A{claim}" in o for o in foreign_text_obstacles(s["ctx"], AUTHORITY, text))
    _withdraw(rules)
    assert any(f"hidden claim A{claim}" in o for o in foreign_text_obstacles(s["ctx"], AUTHORITY, text))


def test_the_full_reading_that_records_nothing_finds_it_too(setup, rules):
    from open_intelligence.knowledge.articles import HiddenWordings
    s = setup
    claim, _ = _changed(s)
    _withdraw(rules)
    found = list(HiddenWordings(KnowledgeStore(s["ctx"], AUTHORITY, read_only=True), False))
    assert any(what == f"the wording of hidden claim A{claim}" for what, _ in found)


def test_a_released_piece_not_recorded_as_changed_still_stops_the_final_check(setup, rules):
    """Only a changed piece is let through by a release: any other withdrawal is still to be recorded."""
    s = setup
    k = s["knowledge"]
    claim = k.add_claim("Eine eigene Deutung der geänderten Vorschrift.", kind="quellenaussage",
                        rendering="sinngemaess", actor="jutta", case="f")
    evidence = k.add_quote(claim, sha256=s["t1"].sha256, quote=_quote(s), actor="jutta")["evidence"]
    k.block("evidence", evidence, reason="privacy", actor="jutta")
    assert evidence in k.release_text(claim, actor="anna", note="geprüft")["evidence"]
    assert k._fresh_check(claim) is None
    _withdraw(rules)
    found = KnowledgeStore(s["ctx"], AUTHORITY)._fresh_check(claim)
    assert found and f"evidence {evidence}" in found


def _quote(s):
    from test_fault_is_no_withdrawal import _quote_of_t1
    return _quote_of_t1(s)
