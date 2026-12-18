"""K3a (#198 section 4.3), work package 3, step 3.1: the single checks an independent mutation review found
held by no test (``6ec16cf``).

Each test asks a public entry point and fails when the check it names no longer asks for the blocks of the
originals concerned:

- a block set in a transaction that is still open counts at once for the checks of that transaction
  (``KnowledgeStore._blocked_among`` reads the scope's own blocks in the open connection; the one test here that
  asks a private helper, because the promise is about it, beside one that shows it through ``block`` alone);
- a store that is only read counts evidence resting on a blocked original as not checkable (``_sweep``);
- ``library.of_sha`` asked without a set of blocks asks for them itself;
- ``share`` asks under the write lock for the blocks of every original the claim's evidence rests on;
- ``repair_text`` writes no text file of an original of which another text version is blocked.

The history view (``_ref_hidden``) asks for the blocks of the originals a reference was computed from as well; no
test here holds that line alone, because the evidence every history reference is made with answers the same
question first (``_hidden_evidence``), so removing it changes nothing that can be observed.
"""

import json

import pytest

from open_intelligence.acquisition.common import LOCAL_FILE, private_file_restrictions
from open_intelligence.data.original_store import OriginalRecord
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.knowledge import library
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from protection_fixtures import AUTHORITY
from test_k3a_query_plans import LIBRARY, WORKSPACE, prepared, quote, sentence, store  # noqa: F401 - fixtures

THIRD = "dritte"


def two_fields(store):  # noqa: F811
    """A JSON original of the workspace with two fields, so two text versions with different texts: the text
    version of the field ``text``, that of the field ``anhang``, and a claim with a quote in each."""
    content = json.dumps({"text": sentence(71), "anhang": sentence(72)}, ensure_ascii=False).encode("utf-8")
    record = OriginalRecord(content, LOCAL_FILE, "document", "akte.json", "https://example.test/akte.json",
                            "https://example.test/akte.json", "2026-12-06T10:00:00+00:00", "application/json", 200, {})
    sha256 = store.ctx(WORKSPACE).originals().put(record, restrictions=private_file_restrictions(),
                                                  authority=AUTHORITY).retrieval.sha256
    knowledge = store.knowledge(WORKSPACE)
    main = knowledge.prepare_text(sha256, actor="tester")
    annex = knowledge.prepare_text(sha256, actor="tester", pointer="/anhang")
    assert main["id"] != annex["id"] and main["sha256"] != annex["sha256"]
    made = knowledge.add_claim_with_quote("Aussage 71 zum Kostendeckel.", kind="quellenaussage",
                                          rendering="sinngemaess", actor="tester", sha256=sha256, quote=quote(71))
    in_annex = knowledge.add_quote(made["claim"], sha256=sha256, pointer="/anhang", quote=quote(72),
                                   actor="tester")
    assert made["status"] == in_annex["status"] == "verified"
    assert (made["text_version"], in_annex["text_version"]) == (main["id"], annex["id"])
    return knowledge, sha256, main, annex, made["claim"]


# == a block set in the open transaction counts at once (M11) ===========================================

def test_a_block_counts_in_the_transaction_that_sets_it_before_it_is_committed(store, monkeypatch):  # noqa: F811
    """``block`` stores the block row and the new evidence states in one transaction. Asked in that transaction,
    after the row and before the commit, the original is blocked already; before the block it was not."""
    free = store.made["own_free"]
    knowledge = store.knowledge(WORKSPACE)
    with knowledge._db() as db:
        assert knowledge._blocked_among(db, [free["sha256"]]) == set()
    real, seen = KnowledgeStore._new_state, []

    def asked_first(self, db, claim, reason):
        assert db.in_transaction
        seen.append(self._blocked_among(db, [free["sha256"], store.made["public_free"]["sha256"]]))
        return real(self, db, claim, reason)
    monkeypatch.setattr(KnowledgeStore, "_new_state", asked_first)
    knowledge.block("text_version", free[WORKSPACE]["text_version"], reason="privacy", actor="tester")
    assert seen == [{free["sha256"]}]


def test_blocking_one_text_version_takes_the_evidence_on_another_of_the_same_original_out_at_once(
        store):  # noqa: F811
    """The same through ``block`` alone. A claim quotes two text versions of one original; one of them is blocked.
    The state the block itself writes holds neither quote: the one on the other text version rests on an original
    that is blocked by the row of this very transaction. No later reading has to correct that state."""
    knowledge, _, main, annex, claim = two_fields(store)
    before = knowledge.states(claim)
    assert len(before[-1]["evidence"]) == 2
    knowledge.block("text_version", annex["id"], reason="privacy", actor="tester")
    after = store.knowledge(WORKSPACE).states(claim)
    assert [(state["evidence"], state["reason"]) for state in after[len(before):]] == [
        ([], f"text_version {annex['id']} blocked")]


# == a store that is only read (M17) ====================================================================

def test_a_store_that_is_only_read_does_not_use_evidence_that_rests_on_a_blocked_original(store):  # noqa: F811
    """The public area blocked the text of an original after the workspace last looked: the workspace's current
    evidence state still names the quote. A reader that stores nothing cannot write the new state, so it counts
    that evidence as not checkable: the quote is not verified and the claim is not usable."""
    blocked, free = store.made["public_blocked"][WORKSPACE]["claim"], store.made["public_free"][WORKSPACE]["claim"]
    reader = KnowledgeStore(store.ctx(WORKSPACE), AUTHORITY, read_only=True)
    status = reader.status(blocked)
    assert (status["quote"], status["usable"]) == ("unavailable", False)
    assert reader.status(free)["usable"] and reader.status(free)["quote"] == "verified"
    assert [claim["id"] for claim in reader.usable_claims([blocked, free])] == [free]
    with store.knowledge(WORKSPACE)._db() as db:      # nothing was stored: the state still names the quote
        [last] = db.execute("SELECT evidence FROM evidence_states WHERE claim = ? ORDER BY number DESC LIMIT 1",
                            (blocked,)).fetchall()
    assert len(json.loads(last[0])) == 1


# == the library, asked for one original by its SHA-256 (M19) ===========================================

def test_the_library_asked_by_sha_without_a_set_of_blocks_asks_for_them_itself(store):  # noqa: F811
    made = store.made
    here, public, other = store.knowledge(WORKSPACE), store.knowledge("public"), store.knowledge(LIBRARY)
    for key in ("own_free", "public_free"):
        assert library.of_sha(here, made[key]["sha256"])[1].sha256 == made[key]["sha256"]
    assert library.of_sha(here, made["own_blocked"]["sha256"]) is None       # blocked in the workspace itself
    assert library.of_sha(here, made["public_blocked"]["sha256"]) is None    # blocked by the public area
    assert library.of_sha(public, made["public_blocked"]["sha256"]) is None
    assert library.of_sha(other, made["public_blocked"]["sha256"]) is None
    assert library.of_sha(public, made["public_free"]["sha256"]) is not None
    # a set handed in is taken as it is, as before
    assert library.of_sha(here, made["own_free"]["sha256"], {made["own_free"]["sha256"]}) is None


# == sharing: the blocks of every source of the claim, asked under the write lock (M22) ================

def test_a_claim_with_released_text_is_not_shared_while_evidence_of_it_rests_on_a_blocked_original(
        store):  # noqa: F811
    """A claim with two quotes from two originals; the text of one original is blocked. A person releases the
    claim's own text and confirms the claim on the quote that is left, so it is usable again and every other check
    of ``share`` passes (the claim may be changed, its state is the one looked at, both originals may be read).
    The blocks of **every** original its evidence rests on, also of evidence that is no longer active, are what
    refuses the share."""
    made, knowledge = store.made, store.knowledge(WORKSPACE)
    claim = made["own_free"][WORKSPACE]["claim"]
    added = knowledge.add_quote(claim, sha256=made["public_free"]["sha256"], quote=quote(3), actor="tester")
    assert added["status"] == "verified"
    knowledge.block("text_version", made["own_free"][WORKSPACE]["text_version"], reason="privacy", actor="tester")
    assert knowledge.claim(claim)["text_hidden"] and not knowledge.status(claim)["usable"]
    knowledge.release_text(claim, actor="tester", note="wiederholt nichts aus dem gesperrten Papier")
    knowledge.assess(claim, decision="confirmed", note="belegt", actor="tester",
                     state=knowledge.status(claim)["state"])
    assert knowledge.status(claim)["usable"] and knowledge.states(claim)[-1]["evidence"] == [added["evidence"]]
    assert [found["id"] for found in knowledge.usable_claims([claim])] == [claim]
    shares = len(knowledge.shares(claim))
    with pytest.raises(KnowledgeError, match=f"claim {claim} is not usable now; only a usable claim is shared"):
        knowledge.share([claim], LIBRARY, purpose="Positionen zusammenführen", actor="tester")
    assert len(store.knowledge(WORKSPACE).shares(claim)) == shares
    # the other claim that quotes the second original alone is shared with a third workspace as before
    WorkspaceRegistry(store.root).create(THIRD, actor="tester", purpose="open-source-research",
                                         protection="standard")
    [record] = knowledge.share([made["public_free"][WORKSPACE]["claim"]], THIRD, purpose="Positionen zusammenführen",
                               actor="tester")
    assert record["uid"] and len(knowledge.shares(made["public_free"][WORKSPACE]["claim"])) == 2


# == writing a text file again (M29) ====================================================================

@pytest.mark.parametrize("file", ["intact", "missing"])
def test_no_text_file_is_written_again_for_an_original_of_which_another_text_version_is_blocked(
        store, file):  # noqa: F811
    """Two text versions of one original with different texts (two fields). One is blocked. The other is not
    blocked itself and is no twin of it (another text file), yet nothing of this original is written again: the
    order is refused by the rule, whether the file is there or not, and before anything is read."""
    knowledge, sha256, main, annex, _ = two_fields(store)
    path = knowledge._text_path(main["sha256"])
    assert knowledge.repair_text(main["id"], actor="tester")["state"] == "intact"
    knowledge.block("text_version", annex["id"], reason="privacy", actor="tester")
    assert knowledge.text_version(main["id"])["blocked"] is None       # not blocked itself
    if file == "missing":
        path.unlink()
    with pytest.raises(KnowledgeError,
                       match=f"text version {main['id']}: the text of its original is blocked here; no text file of it is written again"):
        knowledge.repair_text(main["id"], actor="tester")
    assert path.exists() is (file == "intact")
