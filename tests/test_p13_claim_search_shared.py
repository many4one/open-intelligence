"""Paket 13 (#207), claim search in a released scope: claims that are not usable here (they rest on an original
blocked here) change nothing in the report: same hits, no sentence that more hits may exist, no foreign hit.

Taken over from the verifier's probe of stage A (p13-befunde-A.md, point 4.1)."""

import json

import pytest

from open_intelligence.knowledge import research
from test_library_protection import block
from test_redaktion import root  # noqa: F401
from test_research import TEXTS, claims, release, store_of, three  # noqa: F401
from test_redaktion_library import connector_original, indexed
from test_p13_claim_search import many, strip


@pytest.fixture
def small(monkeypatch):
    monkeypatch.setattr(research, "CLAIM_LIMIT", 2)
    return 2


def _blocked_here(root, three):
    same = indexed(root, connector_original(root, "fall", name="papier-anderer", title="Stellungnahme anderer",
                                            text=TEXTS["anderer"]), "fall")
    assert same.sha256 == three["anderer"]["statement"].sha256
    block(root, same, "fall")


@pytest.mark.parametrize("query, topic_", [("Kostendeckel", ""), ("", "thema:kostendeckel"),
                                           ("Kostendeckel", "thema:kostendeckel")],
                         ids=["word", "topic", "word-and-topic"])
def test_claims_of_a_released_scope_resting_on_an_original_blocked_here_say_nothing(root, three, small, query,
                                                                                    topic_):
    release(root, "fall", "anderer")
    _blocked_here(root, three)
    before = strip(claims(root, query, topic=topic_, limit=small))
    knowledge = store_of(root, "anderer")
    for c in many(root, three["anderer"], 5, confirm=True, text="Position zum Kostendeckel der Verbände.",
                  workspace="anderer"):
        knowledge.assign(three["anderer"]["topic"], "claim", str(c), actor="jutta")
    knowledge.rebuild_claim_index()
    after = claims(root, query, topic=topic_, limit=small)
    assert strip(after) == before
    assert research.MORE not in json.dumps(after, ensure_ascii=False)
    assert all(r["scope"] == "own" for r in after["results"])
