"""A read-only list of evidence recorded as withdrawn although its original may be read now (#207, Paket 3 point 7).

The list restores nothing and records nothing; it names identifiers, never a wording.
"""

from __future__ import annotations

import importlib.util
import sqlite3
from pathlib import Path

from open_intelligence import cli_common
from open_intelligence.data.scope import ScopeContext
from open_intelligence.knowledge.store import KnowledgeStore

from test_export import AUTHORITY, no_network, root, rules, setup  # noqa: F401 (fixtures)
from test_fault_is_no_withdrawal import _claims, _forbidding

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "withdrawn_but_permitted.py"


def _script():
    spec = importlib.util.spec_from_file_location("withdrawn_but_permitted", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _rows(path, sql):
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        return db.execute(sql).fetchall()
    finally:
        db.close()


def _withdraw_then_permit(s, rules):
    own, verbatim = _claims(s)
    before = rules.current
    rules.current = lambda retrieval: _forbidding(rules, retrieval)
    assert not KnowledgeStore(s["ctx"], AUTHORITY).status(own)["usable"]      # records the withdrawal
    rules.current = before
    return own


def test_withdrawn_evidence_whose_original_is_permitted_again_is_listed_and_nothing_changes(setup, rules):
    s = setup
    own = _withdraw_then_permit(s, rules)
    k = KnowledgeStore(s["ctx"], AUTHORITY, read_only=True)
    state = _rows(k.path, "SELECT * FROM invalidations"), _rows(k.path, "SELECT count(*) FROM evidence_states")
    listed = k.withdrawn_but_permitted()
    assert own in {entry["claim"] for entry in listed}
    assert all(entry["originals"] == [s["t1"].sha256[:12]] for entry in listed)
    assert all(set(entry) == {"evidence", "claim", "kind", "withdrawn_at", "withdrawn_by", "originals"}
               for entry in listed)                                             # identifiers only, no wording
    assert (_rows(k.path, "SELECT * FROM invalidations"), _rows(k.path, "SELECT count(*) FROM evidence_states")) == state
    assert not KnowledgeStore(s["ctx"], AUTHORITY).status(own)["usable"]        # nothing restored


def test_still_forbidden_evidence_is_not_listed(setup, rules):
    s = setup
    _claims(s)
    rules.current = lambda retrieval: _forbidding(rules, retrieval)
    k = KnowledgeStore(s["ctx"], AUTHORITY)
    k.status(1)
    assert _rows(k.path, "SELECT count(*) FROM invalidations")[0][0] > 0
    assert k.withdrawn_but_permitted() == []


def test_the_script_lists_per_area_and_reports_by_its_exit_code(setup, rules, monkeypatch, capsys):
    s = setup
    own = _withdraw_then_permit(s, rules)
    root = s["ctx"].root

    def context(store, workspace):
        return (ScopeContext.workspace(store, workspace, rules=rules) if workspace is not None
                else ScopeContext.public(store, rules=rules, public_providers=frozenset({"sec"})))
    monkeypatch.setattr(cli_common, "context", context)
    script = _script()
    entries, problems = script.scan(root)
    assert problems == []
    assert {(e["area"], e["claim"]) for e in entries} >= {("fall", own)}
    assert script.main(["--store", str(root)]) == 1
    out = capsys.readouterr().out
    assert f"claim A{own}" in out and "Eigene Deutung" not in out
    assert script.main(["--store", str(root), "--workspace", "fall", "--json"]) == 1
