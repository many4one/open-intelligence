"""ADR-084 in the Redaktion: a list of addresses is shown, approved once and fetched as a background job."""

import html
import re
import time

from open_intelligence.cases import addresses as fetching
from open_intelligence.cases.store import CaseStore
from open_intelligence.cli_common import context
from test_addresses import URL, Site, article
from test_redaktion import BASE, client, csrf, data, root  # noqa: F401 - fixtures

MISSING = "https://www.zeitung.de/fehlt"


def send(c, page, **fields):
    return c.post("/quellen", data={"csrf": csrf(page), **fields}, headers={"Origin": BASE})


def test_the_list_is_shown_then_fetched_and_failures_stay_with_the_case(root, data, monkeypatch):  # noqa: F811
    site = Site().put(URL, article())
    monkeypatch.setattr(fetching, "TRANSPORT", site)
    monkeypatch.setattr(fetching, "SLEEP", lambda s: None)
    c = client(root)
    page = c.get("/quellen").text
    fields = {"adressen": f"{URL}\n{MISSING}", "fall": "altersvorsorge"}
    asked = send(c, page, **fields)
    assert asked.status_code == 200 and URL in html.unescape(asked.text) and "Noch wurde nichts geholt" in asked.text
    code = re.search(r'name="freigabe" value="(\w+)"', asked.text)[1]
    changed = send(c, page, adressen=f"{URL}\nhttps://a.de/x", fall="altersvorsorge", freigabe=code)
    assert changed.status_code == 200 and "Noch wurde nichts geholt" in changed.text and site.asked == []
    started = send(c, page, **fields, freigabe=code)
    assert started.status_code == 303
    deadline = time.monotonic() + 120
    while 'http-equiv="refresh"' in (shown := c.get(started.headers["location"]).text) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert "1 von 2 geholt" in shown and "gibt es nichts" in shown
    listing = c.get("/quellen").text
    assert "Nicht geholt oder nicht lesbar: 1 Adresse" in listing and MISSING in listing
    member = CaseStore(context(root, "fall")).members("altersvorsorge")[-1]
    assert member.link == URL and member.status == "confirmed"


def test_the_page_of_a_document_says_that_only_claude_may_read_it(root, data, monkeypatch):  # noqa: F811
    other = "https://www.offen.de/a"                               # the same file from a site without a reservation
    robots = b"User-agent: Bytespider\nDisallow: /\n\nUser-agent: ClaudeBot\nAllow: /\n"
    monkeypatch.setattr(fetching, "TRANSPORT", Site().put(URL, article()).put(other, article())
                        .put("https://www.zeitung.de/robots.txt", robots))
    monkeypatch.setattr(fetching, "SLEEP", lambda s: None)
    from open_intelligence.cli_common import operator_authority
    from open_intelligence.knowledge.store import READ_OPERATIONS, KnowledgeStore
    ctx = context(root, "fall")
    knowledge = KnowledgeStore(ctx, operator_authority("jutta", READ_OPERATIONS))
    order = fetching.order("altersvorsorge", [URL, other])
    results = fetching.collect(ctx, context(root, None), knowledge, order, approval=order.approval(ctx.scope), actor="jutta")
    assert len({r.retrieval_id for r in results}) == 2 and len({r.sha256 for r in results}) == 1
    for result in results:
        page = client(root).get(f"/quelle/{result.retrieval_id}").text
        assert "Externe KI</th><td>erlaubt, aber nur Claude" in page and "ausdrückliche Wahl" not in page


def test_an_order_needs_a_case_and_real_addresses(root, data):  # noqa: F811
    c = client(root)
    page = c.get("/quellen").text
    assert send(c, page, adressen=URL, fall="").status_code == 400
    assert send(c, page, adressen="https://127.0.0.1/", fall="altersvorsorge").status_code == 400
