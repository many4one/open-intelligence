"""Paket 13 (#207), wert-listen-1, at the real limit (heavy: it makes some hundred claims). One usable claim more than
``research.CLAIM_LIMIT`` gives ``CLAIM_LIMIT`` hits and the one sentence, in the search, on the command line and in
the Redaktion. Below the limit the hits are those of the function before Paket 13 (kept here as the reference).
The cases over a limit set to 2 are in ``test_p13_claim_search``."""

import pytest

from open_intelligence.knowledge import cli as knowledge_cli, research
from test_p13_claim_search import WORD, made, many, notes, numbers, old_claims  # noqa: F401 - fixture
from test_redaktion import client, root  # noqa: F401 - fixture
from test_redaktion_library import shown
from test_research import claims, store_of


def test_one_usable_claim_more_than_the_limit_is_said_everywhere(root, made, capsys):
    found = many(root, made, research.CLAIM_LIMIT + 1)
    report = claims(root, WORD)
    assert numbers(report) == found[:research.CLAIM_LIMIT] and notes(report) == [research.MORE]
    assert knowledge_cli.main(["research", "claims", WORD, "--actor", "jutta", "--store", str(root),
                               "--workspace", "fall"]) == 0
    out = capsys.readouterr().out
    assert f"({research.CLAIM_LIMIT} Treffer); {research.MORE}" in out
    page = shown(client(root).get(f"/recherche?was=aussagen&q={WORD}").text)
    assert research.MORE in page
    # one fewer: no sentence
    store_of(root, "fall").block("claim", found[-1], reason="privacy", actor="jutta")
    report = claims(root, WORD)
    assert numbers(report) == found[:research.CLAIM_LIMIT] and notes(report) == []
    assert research.MORE not in shown(client(root).get(f"/recherche?was=aussagen&q={WORD}").text)


@pytest.mark.parametrize("query, topic", [(WORD, ""), ("", "thema:kostendeckel"), (WORD, "thema:kostendeckel"),
                                          ("Kostendeckel", ""), ("gibtesnicht", "")])
def test_below_the_limit_the_hits_are_those_of_the_earlier_function(root, made, query, topic):
    knowledge = store_of(root, "fall")
    usable = many(root, made, 30)
    unchecked = many(root, made, 20, confirm=False)
    for claim in usable[::3] + unchecked[::4]:
        knowledge.assign(made["topic"], "claim", str(claim), actor="jutta")
    knowledge.block("claim", usable[1], reason="editorial_withdrawal", actor="jutta")
    report = claims(root, query, topic=topic)
    assert numbers(report) == old_claims(root, query, topic)
    assert notes(report) == []
