"""Paket 9 (#207), hostile tests first: hidden wording as the purpose of a share never reaches the workspace the
claim is shared with (S). The stages are named in ``test_p9_hostile_article``.

The last test pins what the other workspace reads of a share without anything hidden."""

import json

from open_intelligence.knowledge.store import KnowledgeError
from test_p9_hostile_article import H, carries, digests
from test_redaktion import root  # noqa: F401 - fixture
from test_research import store_of
from test_shares import LIBRARY, PURPOSE, made, received  # noqa: F401 - fixture

def hide(root, wording=H):
    knowledge = store_of(root, "fall")
    claim = knowledge.add_claim(wording, kind="hypothese", rendering="interpretation", actor="jutta")
    knowledge.block("claim", claim, reason="privacy", actor="jutta")


def read(root) -> str:
    return json.dumps(received(root), ensure_ascii=False, sort_keys=True, default=str)


def test_hidden_wording_as_the_purpose_of_a_share_never_reaches_the_other_workspace(root, made):
    hide(root)
    try:
        store_of(root, "fall").share([made["private"]], LIBRARY, purpose=H, actor="jutta")
    except KnowledgeError:      # refused where it is typed
        pass
    assert carries({"received": read(root)}) == []


def test_a_share_is_read_by_the_other_workspace_with_its_purpose(root, made):
    """The test above rests on this: the purpose of a share reaches the other workspace."""
    store_of(root, "fall").share([made["private"]], LIBRARY, purpose=PURPOSE, actor="jutta")
    assert carries({"received": read(root)}, PURPOSE) == ["received"]


PINNED = {   # the state before Paket 9 (eae3319); a change here is a change of what goes out
    "received": "dfdb7b9597ee2913",
}


def test_without_anything_hidden_a_share_reads_the_same(root, made):
    store_of(root, "fall").share([made["private"]], LIBRARY, purpose=PURPOSE, actor="jutta")
    assert digests({"received": read(root).encode()}) == PINNED
