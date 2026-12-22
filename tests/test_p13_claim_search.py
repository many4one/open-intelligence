"""Paket 13 (#207), wert-listen-1: the search in claims loses no hit silently.

Every candidate is judged in its scope, in portions, until one usable claim more than the limit is found or the
candidates end; the topic is applied before that limit. Only then, when a usable claim is not shown, the one sentence
of the search in documents (``research.MORE``) stands with the scope. Claims that are not usable never lead to it and
never end a search early, so nothing tells of them, in the own scope and in a released one (Paket 8). The cases over
the limit run with the limit set to 2 (``small``). One case at the real limit, through the command line and the Redaktion, and the
comparison with the earlier function below ``CLAIM_LIMIT`` candidates are in ``test_p13_claim_search_full``."""

import json

import pytest

from open_intelligence.cli_common import context
from open_intelligence.documents.index import fts_query
from open_intelligence.knowledge import research
from test_redaktion import root  # noqa: F401 - fixture
from test_research import QUOTES, claims, filled, release, store_of, three  # noqa: F401 - fixtures

WORD = "Zinsdeckel"
SMALL = 2


def many(root, made, n, *, confirm=True, text=f"Position zum {WORD} der Verbände.", workspace="fall"):
    """``n`` further claims of ``workspace`` with one text (so the index ranks them by id), each quoting the
    statement of ``made``; confirmed (usable) or left unchecked (not usable)."""
    knowledge = store_of(root, workspace)
    ids = []
    for _ in range(n):
        claim = knowledge.add_claim_with_quote(text, kind="quellenaussage", rendering="sinngemaess", actor="jutta",
                                               sha256=made["statement"].sha256, quote=QUOTES[workspace])["claim"]
        if confirm:
            knowledge.assess(claim, decision="confirmed", note="ok", actor="jutta",
                             state=knowledge.status(claim)["state"])
        ids.append(claim)
    return ids


def notes(report):
    return [note for part in report["parts"] for note in part["notes"]]


def numbers(report):
    return [r["number"] for r in report["results"]]


def old_claims(root, query="", topic="", limit=research.CLAIM_LIMIT):
    """The selection of the function before Paket 13, for the own scope: the best ``limit`` index hits, then the
    topic, then the check."""
    ctx = context(root, "fall")
    knowledge = store_of(root, "fall")
    ids = ctx.claim_index().search(fts_query(query), limit) if query else None
    if topic:
        of_topic = research._claims_of_topic(knowledge, topic)
        ids = of_topic if ids is None else [i for i in ids if i in set(of_topic)]
    return [c["id"] for c in knowledge.usable_claims(ids[:limit])]


def listed(root):
    return [t["identity"] for t in research.topics(context(root, "fall"), store_of(root, "fall").authority,
                                                   person="jutta")]


def topic_of(root, made, claims_in_order, *, without_first=False):
    knowledge = store_of(root, "fall")
    if without_first:   # ``filled`` assigned its confirmed claim first
        [link] = [t["link"] for t in knowledge.topics_of("claim", str(made["claim"]))]
        knowledge.unlink(link, reason="Test", actor="jutta")
    for claim in claims_in_order:
        knowledge.assign(made["topic"], "claim", str(claim), actor="jutta")


@pytest.fixture
def made(root):
    return filled(root, "fall")


@pytest.fixture
def small(monkeypatch):
    """The limit set to 2: the portions of the walk and the hits shown (``limit``) both."""
    monkeypatch.setattr(research, "CLAIM_LIMIT", SMALL)
    return SMALL


def test_a_topic_claim_ranked_below_the_limit_is_found(root, made, small):
    """Better-ranked claims without the topic, as many as the limit, then one with it: the word and the topic
    find that one."""
    many(root, made, small)
    [last] = many(root, made, 1)
    store_of(root, "fall").assign(made["topic"], "claim", str(last), actor="jutta")
    assert old_claims(root, WORD, "thema:kostendeckel", limit=small) == []      # what was lost before
    report = claims(root, WORD, topic="thema:kostendeckel", limit=small)
    assert numbers(report) == [last] and notes(report) == []


def test_a_listed_topic_whose_first_claims_are_not_usable_finds_its_usable_claim(root, made, small):
    not_usable = many(root, made, small, confirm=False)
    [usable] = many(root, made, 1)
    topic_of(root, made, not_usable + [usable], without_first=True)
    assert listed(root) == ["thema:kostendeckel"]
    assert old_claims(root, topic="thema:kostendeckel", limit=small) == []      # listed, but found nothing before
    report = claims(root, "", topic="thema:kostendeckel", limit=small)
    assert numbers(report) == [usable] and notes(report) == []


def test_more_usable_claims_than_shown_are_said_with_the_one_sentence(root, made, small):
    found = many(root, made, small + 1)
    report = claims(root, WORD, limit=small)
    assert numbers(report) == found[:small]
    assert notes(report) == [research.MORE]
    assert research.MORE == "weitere Treffer möglich; die Suche enger fassen"   # the words of the search in documents


def test_exactly_as_many_usable_claims_as_shown_need_no_sentence(root, made, small):
    found = many(root, made, small)
    report = claims(root, WORD, limit=small)
    assert numbers(report) == found and notes(report) == []


def test_claims_that_are_not_usable_lead_to_no_sentence_and_change_nothing_shown(root, made, small):
    """A topic whose usable claim is followed by many that are not usable gives the same report as the topic with
    the usable claim alone: no sentence, no other hit. Nothing tells of the claims that are not shown."""
    alone = claims(root, "", topic="thema:kostendeckel", limit=small)
    topic_of(root, made, many(root, made, 4, confirm=False))
    with_tail = claims(root, "", topic="thema:kostendeckel", limit=small)
    assert with_tail == alone and numbers(alone) == [made["claim"]]
    assert notes(alone) == []


def test_blocked_and_deleted_claims_change_nothing_shown(root, made, small):
    """Usable claims that are then blocked or deleted are, for the search, as if they were not there."""
    alone = claims(root, WORD, limit=small)
    knowledge = store_of(root, "fall")
    gone = many(root, made, 6)
    for n, claim in enumerate(gone):
        knowledge.block("claim", claim, reason="privacy", actor="jutta", delete=bool(n % 2))
    assert claims(root, WORD, limit=small) == alone and notes(alone) == []


def test_a_usable_claim_beyond_the_limit_after_claims_that_are_not_usable_is_said(root, made, small):
    first = many(root, made, 1)
    topic_of(root, made, first + many(root, made, 4, confirm=False) + many(root, made, 1))
    report = claims(root, "", topic="thema:kostendeckel", limit=small)
    assert numbers(report) == [made["claim"]] + first
    assert notes(report) == [research.MORE]


def test_without_any_usable_claim_up_front_the_search_judges_to_the_end(root, made, small):
    """No limit stops the walk before the candidates end, so a listed topic always finds its claim: here after
    more than five times the limit of claims that are not usable."""
    late = many(root, made, 1)
    topic_of(root, made, many(root, made, 5 * small + 1, confirm=False) + late, without_first=True)
    assert listed(root) == ["thema:kostendeckel"]
    report = claims(root, "", topic="thema:kostendeckel", limit=small)
    assert numbers(report) == late and notes(report) == []


def test_a_topic_without_a_usable_claim_is_not_listed_however_many_it_has(root, made, small):
    topic_of(root, made, many(root, made, 4, confirm=False), without_first=True)
    assert listed(root) == []
    report = claims(root, "", topic="thema:kostendeckel", limit=small)
    assert report["results"] == [] and notes(report) == []


def test_the_topic_list_stops_at_its_first_usable_claim(root, made, small, monkeypatch):
    topic_of(root, made, many(root, made, 3))
    judged = []
    real = research._usable

    def counted(knowledge, part, ids, blocked_here):
        judged.append(len(ids))
        return real(knowledge, part, ids, blocked_here)
    monkeypatch.setattr(research, "_usable", counted)
    assert listed(root) == ["thema:kostendeckel"]
    assert judged == [1]


# -- a released scope (Paket 8: hidden there is hidden here too) -----------------------------------------------

def strip(report):
    return json.dumps({k: report[k] for k in ("results", "parts", "facets")}, sort_keys=True, ensure_ascii=False)


def extra(root, three, n, *, confirm):
    """``n`` further claims of the released workspace ``anderer`` on its topic, confirmed or left unchecked."""
    knowledge = store_of(root, "anderer")
    for claim in many(root, three["anderer"], n, confirm=confirm, text="Position zum Kostendeckel der Verbände.",
                      workspace="anderer"):
        knowledge.assign(three["anderer"]["topic"], "claim", str(claim), actor="jutta")
    knowledge.rebuild_claim_index()


@pytest.mark.parametrize("query, topic", [("Kostendeckel", ""), ("Kostendeckel", "thema:kostendeckel")])
def test_claims_that_are_not_usable_in_a_released_scope_change_nothing(root, three, small, query, topic):
    release(root, "fall", "anderer")
    before = strip(claims(root, query, topic=topic, limit=small))
    extra(root, three, 4, confirm=False)
    after = claims(root, query, topic=topic, limit=small)
    assert strip(after) == before
    assert research.MORE not in json.dumps(after["parts"], ensure_ascii=False)


def test_usable_claims_beyond_the_limit_in_a_released_scope_are_said_there(root, three, small):
    release(root, "fall", "anderer")
    extra(root, three, 2, confirm=True)
    report = claims(root, "", topic="thema:kostendeckel", limit=small)
    part = next(p for p in report["parts"] if p["label"] == "anderer")
    assert part["results"] == small and part["notes"] == [research.MORE]
    assert all(p["notes"] == [] for p in report["parts"] if p["label"] != "anderer")
