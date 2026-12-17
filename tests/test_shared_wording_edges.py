"""The wording of a shared claim is recognized without the punctuation at its ends (#207, Paket 2b): the same rule
as for hidden wording (``erasure.repeats``) at the three places that compare a text with shared wording."""

from __future__ import annotations

import pytest

from open_intelligence.cli_common import context
from open_intelligence.knowledge.articles import foreign_text_obstacles
from open_intelligence.knowledge.store import KnowledgeError

from test_redaktion import root  # noqa: F401 - fixture
from test_redaktion_library import EVERYTHING
from test_research import store_of
from test_shared_use import OWN, based, library
from test_shares import LIBRARY, made, share  # noqa: F401 - fixture

# the shared claim's wording is "Aussage aus fall: Position zum Kostendeckel." (``test_shares``)
CONTINUED = "Aussage aus fall: Position zum Kostendeckel, so heißt es dort"


def test_a_passage_repeating_the_shared_wording_without_its_full_stop_is_not_stored(root, made):
    record = share(root, made["fall"]["claim"])
    _, articles = library(root)
    articles.create("notiz", title="x", actor="jutta")
    with pytest.raises(KnowledgeError, match="repeats the wording of the shared claim"):
        articles.save("notiz", f"# x\n\n{OWN} [[G:{record['uid']}]]. {{: .quellenaussage}}\n\n"
                               f"Wörtlich: {CONTINUED}. {{: .einordnung}}\n", actor="jutta")


def test_a_corrected_claim_repeating_the_shared_wording_without_its_full_stop_is_not_stored(root, made):
    _, claim, _ = based(root, made)
    with pytest.raises(KnowledgeError, match="repeats the wording of the shared claim"):
        store_of(root, LIBRARY).add_claim(f"Korrigiert: {CONTINUED}.", kind="einordnung", rendering="sinngemaess",
                                          actor="jutta", supersedes=claim)


def test_a_report_repeating_the_shared_wording_without_its_full_stop_has_an_obstacle(root, made):
    share(root, made["fall"]["claim"])
    found = foreign_text_obstacles(context(root, LIBRARY), EVERYTHING, f"# Bericht\n\n{CONTINUED}.\n")
    assert any("shared claim" in reason for reason in found)
