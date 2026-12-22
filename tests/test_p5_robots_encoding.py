"""Paket 5, abdeckung-2: robots.txt rules with umlauts and spaces apply however they are written.

RFC 9309 (2.2.2) compares the rule and the URL path after percent-encoding normalisation: a rule
written percent-encoded (``/gesch%C3%BCtzt/``), as the RFC recommends, must exclude the same
addresses as the same rule written with the raw characters.
"""

import pytest

from open_intelligence.acquisition import robots

AGENT = "OpenIntelligence"


@pytest.mark.parametrize("rule,url", [
    ("/gesch%C3%BCtzt/", "https://x.de/gesch%C3%BCtzt/a.pdf"),   # encoded rule, encoded URL
    ("/gesch%C3%BCtzt/", "https://x.de/geschützt/a.pdf"),         # encoded rule, raw URL
    ("/geschützt/", "https://x.de/gesch%C3%BCtzt/a.pdf"),         # raw rule, encoded URL
    ("/gesch%c3%bctzt/", "https://x.de/gesch%C3%BCtzt/a.pdf"),   # lower-case hex digits
    ("/a%20b/", "https://x.de/a%20b/c.pdf"),                       # encoded space
    ("/a b/", "https://x.de/a%20b/c.pdf"),                         # raw space in the rule
    ("/*/%C3%BC*.pdf$", "https://x.de/x/%C3%BCber.pdf"),           # with wildcards and end anchor
])
def test_disallow_with_umlauts_and_spaces_applies(rule, url):
    rules = robots.parse(f"User-agent: *\nDisallow: {rule}\n", AGENT)
    assert not rules.allows(url)


def test_encoded_rule_does_not_reach_other_addresses():
    rules = robots.parse("User-agent: *\nDisallow: /gesch%C3%BCtzt/\nDisallow: /a%20b/\n", AGENT)
    assert rules.allows("https://x.de/geschutzt/a.pdf")
    assert rules.allows("https://x.de/ab/c.pdf")


def test_encoded_wildcard_and_dollar_stay_literal():
    """``%2A`` and ``%24`` in a rule are the characters ``*`` and ``$``, not a wildcard or an end anchor."""
    star = robots.parse("User-agent: *\nDisallow: /a%2Ab\n", AGENT)
    assert not star.allows("https://x.de/a*b") and star.allows("https://x.de/axxb")
    dollar = robots.parse("User-agent: *\nDisallow: /preis%24\n", AGENT)
    assert not dollar.allows("https://x.de/preis$/x")


def test_encoded_allow_still_wins_over_shorter_disallow():
    rules = robots.parse("User-agent: *\nDisallow: /\nAllow: /%C3%B6ffentlich/\n", AGENT)
    assert rules.allows("https://x.de/öffentlich/a.html")
    assert not rules.allows("https://x.de/intern/a.html")


def test_an_encoded_allow_does_not_outrank_a_more_specific_disallow():
    """The longest rule decides by its length after decoding (RFC 9309): an encoded Allow is not longer than it means."""
    rules = robots.parse("User-agent: *\nDisallow: /intern/geheim\nAllow: /%69%6E%74%65%72%6E/\n", "OpenIntelligence")
    assert not rules.allows("https://x.de/intern/geheim/a.pdf")
    assert rules.allows("https://x.de/intern/offen.pdf")
    rules = robots.parse("User-agent: *\nDisallow: /üx\nAllow: /%C3%BC\n", "OpenIntelligence")
    assert not rules.allows("https://x.de/%C3%BCx/geheim.pdf")


@pytest.mark.parametrize("robots_txt,url", [
    # escapes that are not UTF-8 stay different octets (a Latin-1 site): one Allow does not open another path
    ("Disallow: /\nAllow: /%E4rger/", "https://x.de/%F6rger/geheim.pdf"),
    ("Disallow: /\nAllow: /%FE", "https://x.de/%FF/x"),
    ("Disallow: /intern/\nAllow: /intern/%FCbersicht", "https://x.de/intern/%E4bersicht"),
    ("Disallow: /intern/\nAllow: /intern/%FC", "https://x.de/intern/%80geheim"),
    # an encoded slash is not a slash: an Allow for one resource does not open a directory
    ("Disallow: /a/\nAllow: /a%2Fb/", "https://x.de/a/b/x"),
    ("Disallow: /a\nAllow: /a%2F", "https://x.de/a/geheim"),
    ("Disallow: /a\nAllow: /a%3Fx", "https://x.de/a?x=1"),
    # a % that begins no escape does not reach into a kept escape
    ("Disallow: /a\nAllow: /a%", "https://x.de/a%2Fgeheim"),
    ("Disallow: /a\nAllow: /a%2", "https://x.de/a%2Fgeheim"),
    ("Disallow: /a\nAllow: /a%3", "https://x.de/a%3Fx=1"),
    ("Disallow: /\nAllow: /%", "https://x.de/%2Fgeheim"),
    # an Allow counts with its decoded length: an encoded slash does not make it longer than it means
    ("Disallow: /intern/geh\nAllow: /intern%2Fg", "https://x.de/intern%2Fgeheim/x.pdf"),
    ("Disallow: /a/bc\nAllow: /a%2Fb", "https://x.de/a%2Fbc"),
])
def test_an_allow_opens_only_what_it_names(robots_txt, url):
    rules = robots.parse(f"User-agent: *\n{robots_txt}\n", AGENT)
    assert not rules.allows(url)


def test_a_disallow_with_an_encoded_slash_or_latin1_escape_still_applies():
    """In doubt the Disallow applies: ``%2F`` excludes ``/`` and the Latin-1 escape its own octet."""
    rules = robots.parse("User-agent: *\nDisallow: /a%2Fb/\nDisallow: /%E4rger/\n", AGENT)
    assert not rules.allows("https://x.de/a/b/x") and not rules.allows("https://x.de/a%2Fb/x")
    assert not rules.allows("https://x.de/%E4rger/x") and rules.allows("https://x.de/%F6rger/x")


def test_an_allow_with_the_same_encoded_slash_still_opens_its_resource():
    rules = robots.parse("User-agent: *\nDisallow: /a/\nAllow: /a%2Fb/\n", AGENT)
    assert rules.allows("https://x.de/a%2fb/x")


def test_an_allow_with_escaped_unreserved_characters_opens_what_it_names():
    """``%69`` is ``i`` (unreserved): the Allow names ``/intern/`` and wins over the shorter Disallow."""
    rules = robots.parse("User-agent: *\nDisallow: /\nAllow: /%69ntern/\n", AGENT)
    assert rules.allows("https://x.de/intern/a.pdf") and not rules.allows("https://x.de/extern/a.pdf")


def test_allow_wins_a_tie_of_equal_length():
    rules = robots.parse("User-agent: *\nDisallow: /%C3%BCber\nAllow: /über\n", AGENT)
    assert rules.allows("https://x.de/über/a.pdf")


def test_a_literal_percent_in_an_allow_still_opens_a_literal_percent():
    rules = robots.parse("User-agent: *\nDisallow: /a\nAllow: /a%zz\nAllow: /b%25\n", AGENT)
    assert rules.allows("https://x.de/a%zz") and rules.allows("https://x.de/b%25x")


@pytest.mark.parametrize("rule,url", [
    ("/gesch%C3%BCtzt/", "https://x.de/gesch%25C3%25BCtzt/a.pdf"),
    ("/geschützt/", "https://x.de/gesch%25C3%25BCtzt/a.pdf"),
    ("/%41", "https://x.de/%2541"),
    # every level counts, also the address as written and an intermediate one
    ("/100%", "https://x.de/100%2541"),
    ("/ä%", "https://x.de/ä%2%41"),
    ("/%a", "https://x.de/%25aa"),
    ("/%a", "https://x.de/%a%41"),
    ("/%2525", "https://x.de/%2525"),
    ("/a%252Fb", "https://x.de/a%252Fb"),
    ("/%25", "https://x.de/%2541"),
])
def test_a_disallow_also_applies_to_an_address_encoded_twice(rule, url):
    """In doubt the exclusion applies: a server that decodes twice would serve the excluded resource."""
    assert not robots.parse(f"User-agent: *\nDisallow: {rule}\n", AGENT).allows(url)
