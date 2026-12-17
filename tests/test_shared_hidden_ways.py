"""A shared claim carries no hidden wording into another workspace (#207, Paket 2d; audit finding r3-wege-3).

A claim whose text or quote hands on hidden wording (``KnowledgeStore.hands_on_hidden``) is not shared, and a share
made before the block gives nothing when it is read. The reading writes nothing into the sharing workspace and
refuses when its marks cannot be relied on: a mark not computed, a mark row missing (two separate proofs).
"""

from __future__ import annotations

import sqlite3

import pytest

from open_intelligence.knowledge.store import KnowledgeError

from test_redaktion import root  # noqa: F401 - fixture
from test_research import QUOTES, store_of
from test_shares import made, received, share  # noqa: F401 - fixture

SECRET = "Frau Beispiel schuldet dem Verband 4711 Euro."


def _hide_in_fall(root, made, *, text=None):
    """In ``fall``: a blocked claim whose quote is the place the shared claim quotes (``text``: or a blocked claim
    with this text)."""
    knowledge = store_of(root, "fall")
    if text is not None:
        hidden = knowledge.add_claim(text, kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    else:
        hidden = knowledge.add_claim_with_quote("Verborgene Aussage.", kind="quellenaussage",
                                                rendering="sinngemaess", actor="jutta",
                                                sha256=made["fall"]["statement"].sha256,
                                                quote=QUOTES["fall"])["claim"]
    knowledge.block("claim", hidden, reason="privacy", actor="jutta")


def test_a_claim_quoting_a_hidden_place_is_not_shared(root, made):
    _hide_in_fall(root, made)
    with pytest.raises(KnowledgeError, match="hands on hidden wording"):
        share(root, made["fall"]["claim"])
    assert store_of(root, "fall").shares() == []


def test_a_claim_repeating_a_hidden_sentence_is_not_shared(root, made):
    knowledge = store_of(root, "fall")
    claim = knowledge.add_claim_with_quote("Laut Papier gilt: " + SECRET, kind="quellenaussage",
                                           rendering="sinngemaess", actor="jutta",
                                           sha256=made["fall"]["statement"].sha256, quote=QUOTES["fall"])["claim"]
    knowledge.assess(claim, decision="confirmed", note="geprüft", actor="jutta", state=knowledge.status(claim)["state"])
    _hide_in_fall(root, made, text=SECRET)
    with pytest.raises(KnowledgeError, match="hands on hidden wording"):
        share(root, claim)


def test_a_share_made_before_the_block_gives_nothing_when_it_is_read(root, made):
    record = share(root, made["fall"]["claim"])
    assert received(root)[0]["status"] == "active"
    before = _snapshot(root, "fall")
    _hide_in_fall(root, made)
    after_block = _snapshot(root, "fall")
    assert received(root)[0]["status"] == "unavailable"
    assert _snapshot(root, "fall") == after_block != before      # the reading wrote nothing into ``fall``
    assert record["uid"]


def _snapshot(root, workspace):
    path = store_of(root, workspace).path
    return path.read_bytes()


def _fall_db(root):
    return sqlite3.connect(store_of(root, "fall").path, isolation_level=None)


def test_the_reading_of_a_share_refuses_a_mark_that_is_not_computed(root, made):
    share(root, made["fall"]["claim"])
    db = _fall_db(root)
    try:
        db.execute("UPDATE wording_marks SET mark = NULL WHERE rowid = (SELECT max(rowid) FROM wording_marks)")
    finally:
        db.close()
    assert received(root)[0]["status"] == "unavailable"


def test_a_mark_row_missing_as_a_whole_is_named_by_the_check_of_the_store(root, made):
    """The second case, proved apart (plan 2d): the running comparison does not see a row that is missing as a
    whole (it would have to count every text for that); the check of the store names it."""
    share(root, made["fall"]["claim"])
    db = _fall_db(root)
    try:
        db.execute("DELETE FROM wording_marks WHERE rowid = (SELECT max(rowid) FROM wording_marks)")
    finally:
        db.close()
    problems = store_of(root, "fall").verify_store()["problems"]
    assert any("the mark of its wording is missing" in line for line in problems)
