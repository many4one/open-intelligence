"""Paket 9 (#207), Korrektur 2, shares: revoking a share gives its record back with the purpose as ``shares`` gives
it; a purpose that repeats wording hidden later is ``[gesperrt]`` there too, on the command line in text and JSON.
Revoking is what a person does after something was hidden (Paket 8: hidden is hidden everywhere)."""

import json

from open_intelligence.knowledge import cli as knowledge_cli
from open_intelligence.knowledge.articles import HIDDEN
from test_p9_hostile_article import H
from test_p9_hostile_share import hide
from test_redaktion import root  # noqa: F401 - fixture
from test_research import store_of
from test_shares import LIBRARY, PURPOSE, made  # noqa: F401 - fixture


def cli(root, *arguments):
    return knowledge_cli.main([*arguments, "--actor", "jutta", "--store", str(root), "--workspace", "fall"])


def share(root, made, purpose, claim=None):
    claim = made["private"] if claim is None else claim
    return store_of(root, "fall").share([claim], LIBRARY, purpose=purpose, actor="jutta")[0]


def test_revoking_a_share_whose_purpose_is_hidden_later_gives_the_purpose_as_gesperrt(root, made):
    record = share(root, made, f"Zweck: {H}")
    hide(root)
    revoked = store_of(root, "fall").revoke_share(record["id"], reason="gesperrt", actor="jutta")
    assert revoked["status"] == "revoked" and revoked["purpose"] == HIDDEN
    assert H not in json.dumps(revoked, ensure_ascii=False, default=str)


def test_revoking_a_share_with_a_purpose_that_is_not_hidden_gives_it_as_stored(root, made):
    record = share(root, made, PURPOSE)
    revoked = store_of(root, "fall").revoke_share(record["uid"], reason="erledigt", actor="jutta")
    assert revoked["purpose"] == PURPOSE and revoked["status"] == "revoked"


def test_the_command_line_revoking_names_no_hidden_purpose_in_text_or_json(root, made, capsys):
    first, second = share(root, made, f"Zweck: {H}"), share(root, made, f"Anderer Zweck: {H}", made["fall"]["claim"])
    hide(root)
    capsys.readouterr()
    assert cli(root, "share", "revoke", first["uid"], "--reason", "gesperrt") == 0
    out = capsys.readouterr().out
    assert out.startswith("widerrufen: ") and f"Zweck: {HIDDEN}" in out and H not in out
    assert cli(root, "share", "revoke", second["uid"], "--reason", "gesperrt", "--json") == 0
    out = capsys.readouterr().out
    assert json.loads(out)["purpose"] == HIDDEN and H not in out
