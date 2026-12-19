"""Paket 10 (#207), Teil C: the test gaps N1 to N3 of the review of Teil B (p10-befunde-B.md). The code was right; these
pin it. N1: a claim whose original is in any state but ``ok`` is listed by number only. N2: a document that is in
the case twice (a source with a typed label and a target with a connector's label) is named as ``_source_label``
names it, sources before targets. N3: the member is chosen by its JSON pointer too."""

import json

import pytest

from open_intelligence.acquisition.common import private_file_restrictions
from open_intelligence.cases.store import CaseStore, FoundBy, Method
from open_intelligence.cli_common import context
from open_intelligence.data.original_store import OriginalRecord
from open_intelligence.data.scope import ScopeContext
from open_intelligence.knowledge.store import KnowledgeStore
from test_knowledge import AUTHORITY
from test_p10_quellenhinweis import CONNECTOR_TITLE, LABEL, _case, _old_typed_claim, _put, root  # noqa: F401


@pytest.mark.parametrize("state", ["blocked", "withdrawn", "unavailable"])
def test_a_claim_whose_original_is_in_any_state_but_ok_is_listed_by_number_only(root, monkeypatch, state):
    doc, claim = _old_typed_claim(root, monkeypatch)
    own = ScopeContext.show_states
    monkeypatch.setattr(ScopeContext, "show_states", lambda self, shas, ops, *, authority: {
        sha: (state if sha == doc.sha256 else now) for sha, now in own(self, shas, ops, authority=authority).items()})
    found = KnowledgeStore(context(root, "fall"), AUTHORITY, read_only=True).typed_sources()
    assert found == [{"claim": claim, "hidden": True}]


CONNECTOR_LABEL = "Bezeichnung aus dem Abruf"


def test_a_document_in_the_case_twice_is_named_by_its_source_member_first(root):
    """The source member's label was typed, the target member's came from a connector: the attribution takes the
    member ``_source_label`` takes (the source), so it names neither label but the connector's title."""
    doc = _put(root, "sec", "a.txt", {"title": CONNECTOR_TITLE})
    _case(root, doc.sha256, Method.MANUAL)
    CaseStore(context(root, "fall")).add("f", doc.sha256, role="target", label=CONNECTOR_LABEL, authority=AUTHORITY,
                                         actor="t", found_by=FoundBy.of(Method.DIP))
    k = KnowledgeStore(context(root, "fall"), AUTHORITY)
    assert k._source_label(doc.sha256, "", "f") == LABEL
    assert k._attribution_name(doc.sha256, "", "f") == CONNECTOR_TITLE


def test_the_member_is_chosen_by_its_pointer_too(root):
    data = json.dumps({"a": "Erster Text des Registers.", "b": "Zweiter Text des Registers."}).encode()
    record = OriginalRecord(data, "lobbyregister", "register-entry", "r1", "https://example.test/r1",
                            "https://example.test/r1", "2026-11-24T10:00:00+00:00", "application/json", 200,
                            {"title": CONNECTOR_TITLE})
    doc = context(root, "fall").originals().put(record, restrictions=private_file_restrictions(),
                                                authority=AUTHORITY).retrieval
    cases = CaseStore(context(root, "fall"))
    cases.create("f", title="F", actor="t")
    cases.add("f", doc.sha256, role="source", label=LABEL, authority=AUTHORITY, actor="t",
              found_by=FoundBy.of(Method.MANUAL), pointer="/a")
    cases.add("f", doc.sha256, role="source", label=CONNECTOR_LABEL, authority=AUTHORITY, actor="t",
              found_by=FoundBy.of(Method.LOBBYREGISTER), pointer="/b")
    k = KnowledgeStore(context(root, "fall"), AUTHORITY)
    assert k._attribution_name(doc.sha256, "/b", "f") == CONNECTOR_LABEL
    assert k._attribution_name(doc.sha256, "/a", "f") == CONNECTOR_TITLE
