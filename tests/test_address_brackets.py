"""An address with round brackets is one address, whether they are written as they are or as ``%28`` and ``%29`` (ADR-084).

EUR-Lex shows ``CELEX:52022XC0218(03)``, while a browser copies ``CELEX:52022XC0218%2803%29``. A note leads to its document
in both spellings, and a block, a rule against passing on and a reservation against AI count for both. The address that is
asked for and stored stays the one that was given."""

import pytest

from open_intelligence.cases.store import CaseStore, FoundBy
from open_intelligence.data import addresses
from open_intelligence.data.original_store import LOCAL_FILE, OriginalRecord
from open_intelligence.knowledge import flownotes
from test_addresses import CLAUDE_API, HTML, RESERVES, Site, allowed_outside, article, context, ctx, fetch, \
    fetching, root  # noqa: F401
from test_asking import a  # noqa: F401
from test_flow_article import t  # noqa: F401
from test_flow_notes import CONSENT, OPEN, block, claim, keep, n  # noqa: F401
from test_lesung import s  # noqa: F401
from test_lesung_redaktion import d  # noqa: F401

PLAIN = "https://eur-lex.example.org/TXT/?uri=CELEX:52022XC0218(03)"
CODED = "https://eur-lex.example.org/TXT/?uri=CELEX:52022XC0218%2803%29"
MIXED = "https://eur-lex.example.org/TXT/?uri=CELEX:52022XC0218(03%29"
WAYS = [(PLAIN, CODED), (CODED, PLAIN), (MIXED, CODED), (PLAIN, MIXED)]


@pytest.mark.parametrize("stored, named", WAYS)
def test_a_note_leads_to_its_document_in_both_spellings(n, stored, named):  # noqa: F811
    paper = keep(n["ctx"], "Die Kosten sollten zugewiesen werden.", stored)
    assert [x.sha256 for x in flownotes.held(n["k"], [named])[named]] == [paper.sha256]
    number = n["k"].add_verbatim_claim(sha256=paper.sha256, quote="Die Kosten sollten", actor="jutta")["claim"]
    assert flownotes.origin_problems(n["texts"], f"## Quellen\n\n1. [Leitlinien]({named}) [[A{number}]]\n") == []


@pytest.mark.parametrize("stored, named", WAYS)
def test_the_address_of_a_case_counts_in_both_spellings_too(n, stored, named):  # noqa: F811
    CaseStore(n["ctx"]).add("f", n["anderes"].sha256, role="source", label="Leitlinien", authority=CONSENT, actor="jutta",
                            link=stored, found_by=FoundBy.of("manual"))
    assert [x.sha256 for x in flownotes.held(n["k"], [named])[named]] == [n["anderes"].sha256]
    number = claim(n, "anderes", "Ganz andere Worte")
    assert flownotes.origin_problems(n["texts"], f"## Quellen\n\n1. [Leitlinien]({named}) [[A{number}]]\n") == []


@pytest.mark.parametrize("stored, named", WAYS)
def test_a_block_and_a_rule_against_passing_on_count_in_both_spellings(n, stored, named):  # noqa: F811
    text = f"## Quellen\n\n1. [Leitlinien]({named})\n"
    n["eu"] = keep(n["ctx"], "Ein internes Papier.", stored, provider=LOCAL_FILE)
    assert [x["code"] for x in flownotes.source_problems(n["texts"], text)] == ["note_source_not_passable"]
    block(n, "eu")
    assert "note_source_blocked" in [x["code"] for x in flownotes.source_problems(n["texts"], text)]


def test_other_addresses_stay_different(n):  # noqa: F811
    keep(n["ctx"], "Teil drei.", PLAIN)
    others = [PLAIN.replace("(03)", "(02)"), PLAIN.replace("(03)", "03"), PLAIN.replace("(03)", "%252803%2529"),
              PLAIN.replace("(03)", "%5B03%5D")]
    assert not any(flownotes.held(n["k"], others).values())
    assert addresses.same_key("https://a.de/x%2Fy") != addresses.same_key("https://a.de/x/y")
    assert addresses.same_key("https://a.de/?q=a%26b") != addresses.same_key("https://a.de/?q=a&b")
    assert addresses.same_key("mailto:a@b.c") is None


@pytest.mark.parametrize("stored, reserved", [*WAYS[:3], (MIXED, PLAIN), (MIXED, MIXED)])
def test_a_reservation_counts_in_both_spellings(ctx, stored, reserved):  # noqa: F811
    # not (PLAIN, MIXED): a record of an earlier version under a mixed spelling counts for that spelling only
    paper = keep(ctx, "Text der Leitlinien.", stored)
    assert allowed_outside(ctx, paper.sha256, CLAUDE_API)
    key = addresses.address_key(reserved)
    ctx.originals().put(OriginalRecord(b"{}", addresses.PROVIDER, addresses.RESERVATION, key, key, key,
                                       "2026-12-01T00:00:00+00:00", "application/json", None, {}),
                        restrictions=OPEN, authority=CONSENT)
    assert not allowed_outside(ctx, paper.sha256, CLAUDE_API)


@pytest.mark.parametrize("first, second", [(PLAIN, CODED), (CODED, PLAIN), (PLAIN, MIXED), (CODED, MIXED)])
def test_a_reservation_found_privately_protects_the_public_copy_of_the_other_spelling(ctx, first, second):  # noqa: F811
    [public] = fetch(ctx, Site().put(first, article()), first)
    assert public.ok and allowed_outside(ctx, public.sha256, CLAUDE_API)
    [private] = fetch(ctx, Site().put(second, article(head='<meta name="tdm-reservation" content="1">')), second, private=True)
    assert private.reserved
    assert not allowed_outside(context(ctx.root, None), public.sha256, CLAUDE_API)      # for every workspace


@pytest.mark.parametrize("url", [PLAIN, CODED])
def test_the_address_asked_for_is_the_one_given(ctx, url):  # noqa: F811
    site = Site().put(url, article(), headers=HTML)
    assert fetching.order("deckel", [url]).urls == (url,)
    [result] = fetch(ctx, site, url)
    assert result.ok and url in site.urls


@pytest.mark.parametrize("first, second", [(PLAIN, CODED), (CODED, PLAIN)])
def test_a_document_of_the_same_order_is_protected_in_the_other_spelling(ctx, first, second):  # noqa: F811
    before = "https://eur-lex.example.org/vorher"                 # the public area is looked through here, before ``first``
    site = Site().put(before, status=403, headers=RESERVES).put(first, article()).put(second, status=403, headers=RESERVES)
    _, public, failed = fetch(ctx, site, before, first, second)
    assert public.ok and not failed.ok and failed.reserved
    assert not allowed_outside(context(ctx.root, None), public.sha256, CLAUDE_API)


@pytest.mark.parametrize("recorded, asked", [(CODED, PLAIN), (PLAIN, CODED), (MIXED, MIXED)])
def test_a_reservation_recorded_earlier_goes_along_in_the_other_spelling(ctx, recorded, asked):  # noqa: F811
    ctx.originals().put(OriginalRecord(b"{}", addresses.PROVIDER, addresses.RESERVATION, recorded, recorded, recorded,
                                       "2026-12-01T00:00:00+00:00", "application/json", None, {}),
                        restrictions=OPEN, authority=CONSENT)
    [result] = fetch(ctx, Site().put(asked, article()), asked)
    assert result.ok and not result.private
    assert not allowed_outside(context(ctx.root, None), result.sha256, CLAUDE_API)
