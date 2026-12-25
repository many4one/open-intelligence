"""The draft of a flowing text (ADR-082) that repeats wording hidden in the public area goes to no model, also when a
wording there or here lacks its mark (25.12.2026)."""

import sqlite3

import pytest

from open_intelligence.data.scope import ScopeContext
from open_intelligence.knowledge.store import KnowledgeStore
from test_flow_model_rule import AUTH, OPEN, Q1, ask, flow, net, refused, s  # noqa: F401 - fixtures


def public(s) -> KnowledgeStore:
    ctx = s["ctx"]
    return KnowledgeStore(ScopeContext.public(ctx.root, rules=ctx.rules, public_providers=ctx.public_providers), AUTH)


def hide(k, wording) -> None:
    claim = k.add_claim(wording, kind="hypothese", rendering="interpretation", actor="jutta")
    k.block("claim", claim, reason="privacy", actor="jutta")


@pytest.mark.parametrize("where", ["instruction", "the wording of a quote"])
def test_wording_hidden_in_the_public_area_goes_to_no_model(s, net, where):
    flow(s)
    ask(s, instruction=OPEN)
    hide(public(s), OPEN if where == "instruction" else Q1)
    refused(s, net, instruction=OPEN if where == "instruction" else "")


@pytest.mark.parametrize("area", ["public area", "workspace"])
def test_a_missing_mark_of_a_wording_stops_the_request(s, net, area):
    flow(s)
    k = public(s) if area == "public area" else s["k"]
    hide(k, OPEN)
    with sqlite3.connect(k.path) as db:
        db.execute("DELETE FROM wording_marks WHERE kind = 'claim'")
    said = refused(s, net, instruction=OPEN)
    assert "are not complete" in said and ("in the public area" in said) == (area == "public area")
