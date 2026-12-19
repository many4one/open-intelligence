"""Paket 9 (#207), Korrektur 3, shares: the reason of a revocation is a field typed beside the content, as the purpose
is. While it repeats wording hidden in the workspace, or this cannot be checked, every way the workspace gives its
shares out names it ``[gesperrt]``: ``shares``, ``revoke_share``, ``share list`` in text and JSON and the claim page
of the Redaktion (Paket 8: hidden is hidden everywhere). Nothing stored changes; the other workspace never read the
reason (``shared.received`` gives who revoked, not why)."""

import json

import pytest

from open_intelligence.knowledge import cli as knowledge_cli
from open_intelligence.data.original_store import StoreError
from open_intelligence.knowledge.articles import HIDDEN, HiddenWordings
from test_p9_hostile_article import H
from test_p9_hostile_share import hide
from test_redaktion import root  # noqa: F401 - fixture
from test_research import store_of
from test_shares import LIBRARY, PURPOSE, made, received  # noqa: F401 - fixture

REASON = f"Grund: {H}"


def cli(root, *arguments):
    return knowledge_cli.main([*arguments, "--actor", "jutta", "--store", str(root), "--workspace", "fall"])


def revoked(root, made, reason=REASON):
    knowledge = store_of(root, "fall")
    record = knowledge.share([made["private"]], LIBRARY, purpose=PURPOSE, actor="jutta")[0]
    return knowledge.revoke_share(record["id"], reason=reason, actor="jutta")


def test_a_reason_of_a_revocation_hidden_later_is_given_as_gesperrt(root, made):
    record = revoked(root, made)
    assert record["revoked_reason"] == REASON                     # what the test rests on: shown before
    hide(root)
    knowledge = store_of(root, "fall")
    [listed] = knowledge.shares()
    assert listed["revoked_reason"] == HIDDEN and listed["purpose"] == PURPOSE
    assert H not in json.dumps(knowledge.shares(made["private"]), ensure_ascii=False, default=str)


def test_the_reason_is_gesperrt_when_hidden_wording_cannot_be_read(root, made, monkeypatch):
    revoked(root, made, reason="erledigt")

    def incomplete(self, normalized):
        raise StoreError("store_unavailable", "the marks of the wordings are not complete")
    monkeypatch.setattr(HiddenWordings, "look_up", incomplete)
    [listed] = store_of(root, "fall").shares()
    assert listed["revoked_reason"] == HIDDEN


def test_a_reason_without_hidden_wording_is_given_as_stored(root, made):
    revoked(root, made, reason="erledigt")
    hide(root)
    [listed] = store_of(root, "fall").shares()
    assert listed["revoked_reason"] == "erledigt" and listed["status"] == "revoked"


@pytest.mark.parametrize("as_json", [False, True])
def test_the_command_line_names_no_hidden_reason(root, made, capsys, as_json):
    revoked(root, made)
    hide(root)
    capsys.readouterr()
    assert cli(root, "share", "list", *(["--json"] if as_json else [])) == 0
    out = capsys.readouterr().out
    assert H not in out and "Vermerk zur Fondsliste" not in out
    if as_json:
        assert json.loads(out)[0]["revoked_reason"] == HIDDEN


def test_the_claim_page_of_the_redaktion_names_no_hidden_reason(root, made):
    from test_redaktion import client
    revoked(root, made)
    c = client(root, "fall")
    page = f"/aussage/{made['private']}"
    assert H in c.get(page).text                                   # what the test rests on
    hide(root)
    text = c.get(page).text
    assert H not in text and "Vermerk zur Fondsliste" not in text and HIDDEN in text


def test_the_other_workspace_reads_no_reason(root, made):
    revoked(root, made)
    assert H not in json.dumps(received(root), ensure_ascii=False, default=str)
