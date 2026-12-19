"""Paket 9 (#207), plan step 7b: the purpose of a share is read by the other workspace, so it follows the one rule of
typed fields: asked when the share is requested and once more right before the shares are stored."""

import pytest

from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from test_p9_hostile_article import H
from test_p9_hostile_share import hide, read
from test_redaktion import root  # noqa: F401 - fixture
from test_research import store_of
from test_shares import LIBRARY, PURPOSE, made, received  # noqa: F401 - fixture


def test_a_purpose_that_repeats_hidden_wording_is_refused_by_name(root, made):
    hide(root)
    with pytest.raises(KnowledgeError) as refused:
        store_of(root, "fall").share([made["private"]], LIBRARY, purpose=f"Zweck: {H}", actor="jutta")
    assert "the purpose of the share repeats" in str(refused.value) and H not in str(refused.value)
    assert received(root) == []


@pytest.mark.parametrize("purpose", ["Zweck [[A1]]", "Zweck [\u00ad[A1]]"])
def test_a_purpose_that_holds_a_mark_is_refused(root, made, purpose):
    with pytest.raises(KnowledgeError, match=r"the purpose of the share holds \[\["):
        store_of(root, "fall").share([made["private"]], LIBRARY, purpose=purpose, actor="jutta")
    assert received(root) == []


def test_a_wording_hidden_while_the_share_is_made_is_refused_before_it_is_stored(root, made, monkeypatch):
    knowledge = store_of(root, "fall")
    usable = KnowledgeStore.usable_claims

    def late(self, ids):
        found = usable(self, ids)
        hide(root)
        return found
    monkeypatch.setattr(KnowledgeStore, "usable_claims", late)
    with pytest.raises(KnowledgeError, match="the purpose of the share repeats"):
        knowledge.share([made["private"]], LIBRARY, purpose=f"Zweck: {H}", actor="jutta")
    assert H not in read(root) and received(root) == []


def test_a_purpose_without_anything_hidden_is_shared(root, made):
    store_of(root, "fall").share([made["private"]], LIBRARY, purpose=PURPOSE, actor="jutta")
    assert [item["purpose"] for item in received(root)] == [PURPOSE]


def test_the_purpose_is_refused_before_the_claims_are_read(root, made, monkeypatch):
    hide(root)

    def never(self, ids):
        raise AssertionError("the claims were read before the purpose was checked")
    monkeypatch.setattr(KnowledgeStore, "usable_claims", never)
    with pytest.raises(KnowledgeError, match="the purpose of the share repeats"):
        store_of(root, "fall").share([made["private"]], LIBRARY, purpose=f"Zweck: {H}", actor="jutta")
