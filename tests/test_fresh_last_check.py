"""The last check before an approval is stored reads afresh and only reads (#207, Paket 3 point 5; audit finding
wert-speicher-1).

Before, the check inside the approval's write transaction (``_status_now``) did not ask whether the originals of a
cited claim are still permitted. For a verbatim claim resting on a Verlauf finding it reached ``history_ref``, which
brings the evidence up to date and so opened a second write transaction: after a withdrawal in the window between
the problems and the stored approval it waited about five seconds and failed with "database is locked"; for a
quote claim the approval was stored on a withdrawn original. Now the check asks, without writing, for every piece of
evidence of each cited claim that the reading sweep asks for (also replaced, contradicting and changed ones) whether
its originals may be read now; anything but yes stops the approval, at once.
"""

from __future__ import annotations

import time

import pytest

from open_intelligence.core.foundation import SourceRestrictions
from open_intelligence.knowledge.store import KnowledgeError

from test_export import AUTHORITY, PURPOSE, QUOTE, no_network, review_and_approve, root, rules, setup  # noqa: F401

FORBIDDEN = SourceRestrictions(purpose="nichts", allowed_operations=frozenset())


def _article(s, claims):
    s["articles"].create("w", title="T", actor="jutta")
    body = "# T\n\n" + "\n\n".join(f"Eigene Worte zum Beleg [[A{c}]]. {{: .quellenaussage}}" for c in claims) + "\n"
    s["articles"].save("w", body, actor="jutta")


def _verlauf_claim(s):
    return s["knowledge"].add_verbatim_finding(case="f", designation="§ 1", version="T2", actor="jutta")["claim"]


def _quote_claim(s):
    k = s["knowledge"]
    claim = k.add_claim("Eine eigene Deutung der Stellungnahme.", kind="quellenaussage", rendering="sinngemaess",
                        actor="jutta", case="f")
    k.add_quote(claim, sha256=s["statement"].sha256, quote=QUOTE, actor="jutta")
    k.assess(claim, decision="confirmed", note="geprüft", actor="anna", state=2)
    return claim


def _withdraw_in_the_window(s, rules, monkeypatch, *, providers=None):
    """After the problems of the approval were read and before it is stored, the source rules forbid the
    originals (of ``providers``, default all)."""
    articles = s["articles"]
    problems, armed = articles.problems, [True]
    allowed = rules.current

    def forbidding(retrieval):
        return FORBIDDEN if providers is None or retrieval.provider in providers else allowed(retrieval)

    def problems_then_withdraw(*args, **kwargs):
        found = problems(*args, **kwargs)
        if armed and armed.pop():
            rules.current = forbidding
        return found
    monkeypatch.setattr(articles, "problems", problems_then_withdraw)


def _approve_quickly(s):
    started = time.monotonic()
    with pytest.raises(KnowledgeError, match="not usable now"):
        review_and_approve(s, slug="w", case="f")
    return time.monotonic() - started


def test_a_verlauf_claim_withdrawn_in_the_window_stops_the_approval_at_once(setup, rules, monkeypatch):
    s = setup
    claim = _verlauf_claim(s)
    assert s["knowledge"].status(claim)["wording"] == "technisch_geprueft"
    _article(s, [claim])
    _withdraw_in_the_window(s, rules, monkeypatch, providers={"sec"})
    assert _approve_quickly(s) < 2          # no second write transaction waiting for the lock
    assert s["articles"].version("w")["status"] != "approved"



def test_a_quote_claim_withdrawn_in_the_window_stops_the_approval(setup, rules, monkeypatch):
    s = setup
    claim = _quote_claim(s)
    _article(s, [claim])
    _withdraw_in_the_window(s, rules, monkeypatch)
    _approve_quickly(s)
    assert s["articles"].version("w")["status"] != "approved"


def test_withdrawn_contradicting_evidence_counts_too(setup, rules, monkeypatch):
    """The reading sweep asks for every piece of evidence of a claim that is not recorded as withdrawn, not only
    the active supporting ones; the last check asks for the same."""
    s = setup
    k = s["knowledge"]
    claim = _quote_claim(s)
    k.add_history(claim, designation="§ 1", version="T2", direction="contradicts", actor="jutta")
    state = k.status(claim)["state"]
    k.assess(claim, decision="confirmed", note="Widerspruch gewogen", actor="anna", state=state)
    assert k.status(claim)["usable"]
    _article(s, [claim])
    _withdraw_in_the_window(s, rules, monkeypatch, providers={"sec"})   # only the contradicting Verlauf's originals
    _approve_quickly(s)


def test_the_last_check_opens_no_write_transaction(setup, rules):
    s = setup
    k = s["knowledge"]
    verlauf, quote = _verlauf_claim(s), _quote_claim(s)
    rules.current = lambda retrieval: FORBIDDEN

    def no_write(*args, **kwargs):
        raise AssertionError("the last check opened a write transaction")
    k._transaction = no_write
    for claim in (verlauf, quote):
        started = time.monotonic()
        now = k._status_now(claim)
        assert time.monotonic() - started < 2
        assert not now["usable"] and not now["usable_on_its_own"]
        assert now["fresh_check"]


def test_with_nothing_changed_the_approval_is_stored_and_the_status_is_unchanged(setup, monkeypatch):
    s = setup
    k = s["knowledge"]
    verlauf, quote = _verlauf_claim(s), _quote_claim(s)
    before = {c: k.status(c) for c in (verlauf, quote)}
    now = {c: k._status_now(c) for c in (verlauf, quote)}
    for c in (verlauf, quote):
        assert "fresh_check" not in now[c]
        assert {key: value for key, value in now[c].items() if key != "quote_today"} == \
            {key: value for key, value in before[c].items() if key != "quote_today"}
    _article(s, [verlauf, quote])
    review_and_approve(s, slug="w", case="f")
    assert s["articles"].version("w")["status"] == "approved"


def test_a_block_on_the_original_of_the_current_evidence_in_the_window_stops_the_approval(setup, monkeypatch):
    s = setup
    claim = _quote_claim(s)
    _article(s, [claim])
    articles, k = s["articles"], s["knowledge"]
    problems, armed = articles.problems, [True]
    version = next(e["text_version"] for e in k.evidence(claim) if e["kind"] == "quote")

    def problems_then_block(*args, **kwargs):
        found = problems(*args, **kwargs)
        if armed and armed.pop():
            k.block("text_version", version, reason="privacy", actor="jutta")
        return found
    monkeypatch.setattr(articles, "problems", problems_then_block)
    with pytest.raises(KnowledgeError):
        review_and_approve(s, slug="w", case="f")
    assert articles.version("w")["status"] != "approved"


@pytest.mark.parametrize("how", ["forbidden", "deleted"])
def test_inside_a_write_transaction_the_check_answers_at_once_and_not_usable(setup, rules, how):
    """The situation of the audit: the caller holds the write lock of this database (as the approval, a share and
    the release from ended bases do) and the original of a Verlauf claim was withdrawn after the last reading."""
    s = setup
    k = s["knowledge"]
    claim = _verlauf_claim(s)
    assert k.status(claim)["usable"]
    if how == "forbidden":
        rules.current = lambda retrieval: FORBIDDEN
    else:
        s["public"].originals().delete(s["t1"].retrieval_id, authority=AUTHORITY)
    started = time.monotonic()
    with k._transaction():
        now = k._status_now(claim)
    assert time.monotonic() - started < 2, "waited for its own write lock"
    assert not now["usable"] and now["fresh_check"]


def _replaced_quote_claim(s):
    """A claim whose first quote (on the workspace's statement) was replaced by one on the public T1, confirmed
    for the new evidence state: the statement's quote is replaced, not withdrawn, and still asked by the sweep."""
    from test_fault_is_no_withdrawal import _quote_of_t1
    k = s["knowledge"]
    claim = _quote_claim(s)
    old = next(e["id"] for e in k.evidence(claim) if e["kind"] == "quote")
    k.add_quote(claim, sha256=s["t1"].sha256, quote=_quote_of_t1(s), actor="jutta", replaces=old)
    k.assess(claim, decision="confirmed", note="neu geprüft", actor="anna", state=k.status(claim)["state"])
    assert k.status(claim)["usable"]
    return claim


def test_an_uncheckable_original_of_replaced_evidence_makes_the_claim_not_usable_for_the_last_check(setup):
    """The sweep hides a claim whose evidence (any, also replaced) rests on an original that cannot be checked now;
    the last check refuses as well (owner decision 3: no release on an uncheckable source)."""
    from test_fault_is_no_withdrawal import _damage_metadata
    from open_intelligence.knowledge.store import KnowledgeStore
    s = setup
    claim = _replaced_quote_claim(s)
    _damage_metadata(s["ctx"].originals().index)          # the workspace's register: the statement is uncheckable
    fresh = KnowledgeStore(s["ctx"], AUTHORITY)            # an object that has read nothing yet
    with fresh._transaction():
        now = fresh._status_now(claim)
    assert not now["usable"] and "cannot be checked now" in now["fresh_check"]


def test_a_block_of_the_public_area_on_an_original_of_the_claim_is_seen_by_the_last_check(setup):
    """A block set in the public area reaches a workspace's claim only through the reading sweep (``_sweep_blocks``),
    which records a new evidence state; the last check asks for it without writing."""
    from test_fault_is_no_withdrawal import _quote_of_t1
    from open_intelligence.knowledge.store import KnowledgeStore
    s = setup
    k = s["knowledge"]
    claim = k.add_claim("Eigene Deutung der Vorschrift.", kind="quellenaussage", rendering="sinngemaess",
                        actor="jutta", case="f")
    k.add_quote(claim, sha256=s["t1"].sha256, quote=_quote_of_t1(s), actor="jutta")
    k.assess(claim, decision="confirmed", note="geprüft", actor="anna", state=k.status(claim)["state"])
    assert k.status(claim)["usable"]
    public = KnowledgeStore(s["public"], AUTHORITY)
    other = public.add_claim("Öffentliche Aussage zur Vorschrift.", kind="quellenaussage", rendering="sinngemaess",
                             actor="jutta")
    added = public.add_quote(other, sha256=s["t1"].sha256, quote=_quote_of_t1(s), actor="jutta")
    public.block("text_version", added["text_version"], reason="privacy", actor="jutta")
    fresh = KnowledgeStore(s["ctx"], AUTHORITY)
    with fresh._transaction():
        now = fresh._status_now(claim)
    assert not now["usable"] and "blocked original" in now["fresh_check"]


def test_inside_the_transaction_a_withdrawn_contradicting_verlauf_is_named_as_withdrawn(setup, rules):
    """Evidence that contradicts counts like supporting evidence (the sweep asks for both), and a refusal by the
    source rules is named as a withdrawal, not as a fault."""
    from open_intelligence.knowledge.store import KnowledgeStore
    s = setup
    k = s["knowledge"]
    claim = _quote_claim(s)
    k.add_history(claim, designation="§ 1", version="T2", direction="contradicts", actor="jutta")
    k.assess(claim, decision="confirmed", note="Widerspruch gewogen", actor="anna", state=k.status(claim)["state"])
    assert k.status(claim)["usable"]
    allowed = rules.current
    rules.current = lambda retrieval: FORBIDDEN if retrieval.provider == "sec" else allowed(retrieval)
    fresh = KnowledgeStore(s["ctx"], AUTHORITY)
    with fresh._transaction():
        now = fresh._status_now(claim)
    assert not now["usable"] and "no longer permitted" in now["fresh_check"]
