"""Documents from internet addresses a person approved (ADR-084), with a scripted transport (no network)."""

import json
import socket

import pytest

from open_intelligence.acquisition import http, sources, web_address as wa
from open_intelligence.acquisition.imports import import_original
from open_intelligence.cases import addresses as fetching, coverage
from open_intelligence.cases.store import CaseStore
from open_intelligence.cli_common import FAILED, OK, PARTIAL, USAGE, context, operator_authority
from open_intelligence.core.foundation import Operation
from open_intelligence.data import addresses, protection
from open_intelligence.data.original_store import OriginalRecord, StoreError
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.knowledge.store import READ_OPERATIONS, KnowledgeStore

SENTENCE = "Der Kostendeckel liegt bei einem Prozent des Vertragsguthabens und gilt ab Januar."
URL = "https://www.zeitung.de/artikel?id=7"
HTML = {"content-type": "text/html; charset=utf-8"}


def article(extra="", body=SENTENCE, head=""):
    return (f'<html><head><title>Der Deckel</title><meta name="author" content="Erika Beispiel">'
            f'<meta property="article:published_time" content="2026-10-05T08:00:00+02:00">{head}</head>'
            f"<body><p>{body}</p><p>{'Weiterer Text des Artikels. ' * 12}</p>{extra}</body></html>").encode()


class Answer:
    def __init__(self, status=200, body=b"", headers=None):
        self.status, self.body, self.headers = status, body, dict(headers or {})

    def read(self, size):
        chunk, self.body = self.body[:size], self.body[size:]
        return chunk

    def close(self):
        pass


class Site:
    """Pages by address; everything else, robots.txt included, is a 404."""

    def __init__(self, **pages):
        self.pages, self.asked = {}, []

    def put(self, url, body=b"", status=200, headers=HTML):
        self.pages[url] = (status, body, headers)
        return self

    def __call__(self, url, headers, timeout):
        self.asked.append((url, headers))
        page = self.pages.get(url, (404, b"", {}))
        if isinstance(page[1], Exception):
            raise page[1]
        return Answer(page[0], page[1], page[2])

    @property
    def urls(self):
        return [url for url, _ in self.asked]


@pytest.fixture
def root(tmp_path):
    return tmp_path / "store"


def world(root, level="standard", name="fall"):
    WorkspaceRegistry(root).create(name, actor="jutta", purpose="test", protection=level)
    ctx = context(root, name)
    CaseStore(ctx).create("deckel", title="Kostendeckel", actor="jutta")
    return ctx


@pytest.fixture
def ctx(root):
    return world(root)


AUTHORITY = operator_authority("jutta", READ_OPERATIONS)


def fetch(ctx, site, *urls, waits=None, **options):
    order = fetching.order("deckel", urls or [URL], **options)
    return fetching.collect(ctx, context(ctx.root, None), KnowledgeStore(ctx, AUTHORITY), order,
                            approval=order.approval(ctx.scope), actor="jutta", transport=site,
                            sleep=(waits.append if waits is not None else lambda s: None))


CLAUDE_API = "https://api.anthropic.com/v1"


def allowed_outside(ctx, sha256, url="https://external-model.invalid/v1") -> bool:
    asking = operator_authority("jutta", {Operation.READ, Operation.EXTERNAL_PROCESS})
    try:
        protection.examine_model_request(ctx, asking, protection.originals_subject([sha256]),
                                         protection.ModelEndpoint(url), env={})
    except StoreError as error:
        assert error.code == "protection"
        return False
    return True


def documents(ctx):
    return [r for r in ctx.originals().list(authority=AUTHORITY, provider=addresses.PROVIDER)
            if r.record_kind == addresses.DOCUMENT] if ctx.originals().exists() else []


# -- the whole way -----------------------------------------------------------------------------------------

def test_a_page_is_stored_publicly_read_and_quotable_in_the_case(ctx):
    [result] = fetch(ctx, Site().put(URL, article()))
    assert result.ok and not result.problem and not result.private
    [stored] = documents(context(ctx.root, None))
    assert documents(ctx) == []                                   # nothing of it in the workspace's own partition
    assert (stored.source_url, stored.final_url, stored.sha256) == (URL, URL, result.sha256)
    assert {k: stored.metadata[k] for k in ("title", "author", "date")} == {
        "title": "Der Deckel", "author": "Erika Beispiel", "date": "2026-10-05"}
    [member] = CaseStore(ctx).members("deckel")
    assert (member.sha256, member.status, member.label, member.link) == (stored.sha256, "confirmed", "Der Deckel", URL)
    made = KnowledgeStore(ctx, AUTHORITY).add_verbatim_claim(sha256=stored.sha256, quote=SENTENCE, actor="jutta",
                                                             case="deckel")
    assert made["claim"] and ctx.document_index().current(stored.sha256)["chunk_count"]
    assert allowed_outside(ctx, stored.sha256)
    disclosure = ctx.disclosure(stored.sha256, authority=AUTHORITY)
    assert not disclosure.full and not disclosure.barred          # excerpts; the whole only with a permission


def test_nothing_is_fetched_without_the_approval_of_exactly_this_list(ctx):
    site = Site().put(URL, article())
    order = fetching.order("deckel", [URL])
    other = {fetching.order("deckel", [URL, "https://www.zeitung.de/b"]).approval(ctx.scope),
             fetching.order("deckel", [URL], private=True).approval(ctx.scope),
             fetching.order("anderer", [URL]).approval(ctx.scope),
             fetching.order("deckel", [URL], role="hint").approval(ctx.scope), order.approval("private:x"), ""}
    assert len(other) == 6
    for code in other:
        with pytest.raises(fetching.OrderError):
            fetching.collect(ctx, context(ctx.root, None), KnowledgeStore(ctx, AUTHORITY), order, approval=code,
                             actor="jutta", transport=site)
    assert site.asked == []


def test_only_the_named_address_is_asked_and_only_the_program_is_named(ctx):
    site = Site().put(URL, article(extra='<a href="https://www.zeitung.de/anders">mehr</a><img src="/bild.png">'))
    fetch(ctx, site)
    assert site.urls == ["https://www.zeitung.de/robots.txt", URL, "https://www.zeitung.de/.well-known/tdmrep.json"]
    assert {headers["User-Agent"] for _, headers in site.asked} == {"OpenIntelligence/0.1"}
    assert all(set(headers) == {"User-Agent", "Accept-Encoding"} for _, headers in site.asked)


# -- what the site forbids ---------------------------------------------------------------------------------

def failed(ctx, site, *urls):
    [result] = fetch(ctx, site, *urls)
    assert not result.ok and result.problem
    [entry] = [a for a in fetching.attempts(CaseStore(ctx), "deckel") if a["url"] == result.url]
    assert not entry["ok"] and entry["text"].startswith(result.problem)
    return result


def test_robots_excludes_an_address(ctx):
    site = Site().put(URL, article()).put("https://www.zeitung.de/robots.txt", b"User-agent: *\nDisallow: /artikel")
    assert "robots.txt" in failed(ctx, site).problem
    assert URL not in site.urls and documents(context(ctx.root, None)) == []


@pytest.mark.parametrize("answer", [(500, b"", {}), (429, b"", {}), (200, TimeoutError(), {})])
def test_an_unreadable_robots_excludes_everything(ctx, answer):
    site = Site().put(URL, article()).put("https://www.zeitung.de/robots.txt", answer[1], answer[0])
    assert "nicht lesbar" in failed(ctx, site).problem
    assert URL not in site.urls


def test_robots_is_asked_before_a_redirect_is_followed(ctx):
    target = "https://archiv.de/geheim/7"
    site = Site().put(URL, status=302, headers={"location": target}).put(target, article()) \
        .put("https://archiv.de/robots.txt", b"User-agent: *\nDisallow: /geheim")
    failed(ctx, site)
    assert target not in site.urls


def test_the_wait_robots_asks_for_is_kept(ctx):
    waits = []
    robots = b"User-agent: *\nCrawl-delay: 180"
    fetch(ctx, Site().put(URL, article()).put("https://www.zeitung.de/robots.txt", robots), waits=waits)
    assert len(waits) == 2 and all(179 < wait <= 180 for wait in waits)


@pytest.mark.parametrize("delay", [b"3600", b"inf"])
def test_a_wait_that_is_too_long_is_reported(ctx, delay):
    site = Site().put(URL, article()).put("https://www.zeitung.de/robots.txt", b"User-agent: *\nCrawl-delay: " + delay)
    assert "Wartezeit" in failed(ctx, site).problem and URL not in site.urls


@pytest.mark.parametrize("body", [
    b"<html><head><title>Just a moment...</title></head><body>cf-chl-bypass</body></html>",
    article(head='<script type="application/ld+json">{"isAccessibleForFree": "False"}</script>'),
    article(head='<script type="application/ld+json">{"isAccessibleForFree":false}</script>'), b"  "])
def test_bot_check_paywall_and_empty_page_are_not_stored(ctx, body):
    failed(ctx, Site().put(URL, body))
    assert documents(context(ctx.root, None)) == [] and CaseStore(ctx).members("deckel") == []


@pytest.mark.parametrize("target", ["https://www.zeitung.de/login?next=7", "https://consent.zeitung.de/",
                                    "https://www.zeitung.de/anmelden"])
def test_a_sign_in_or_consent_page_is_not_followed(ctx, target):
    site = Site().put(URL, status=302, headers={"location": target}).put(target, article())
    failed(ctx, site)
    assert target not in site.urls


PASSWORD = '<form><input name=pw type="password"></form>'


def test_a_sign_in_at_the_address_itself_is_not_the_document(ctx):
    problem = failed(ctx, Site().put(URL, article(extra=PASSWORD))).problem
    assert "Anmeldung" in problem
    [result] = fetch(ctx, Site().put(URL, article(extra=PASSWORD + "<p>" + "Langer Artikel. " * 200 + "</p>")))
    assert result.ok                                              # a long text with a sign-in form in its margin


@pytest.mark.parametrize("script", ["/cdn-cgi/challenge-platform/x.js", "/_Incapsula_Resource?a", "/AwsWafIntegration.js"])
def test_a_script_of_a_bot_service_counts_only_without_a_text(ctx, script):
    head = f'<script src="{script}"></script>'
    long = article(head=head, extra="<p>" + "Langer Artikel. " * 100 + "</p>")
    [result] = fetch(ctx, Site().put(URL, long))
    assert result.ok
    assert "Bot" in failed(ctx, Site().put(URL, article(head=head))).problem


def test_a_redirect_to_an_endless_address_is_reported(ctx):
    target = "https://www.zeitung.de/" + "a" * 2050
    site = Site().put(URL, status=302, headers={"location": target}).put(target, article())
    assert "zu lange" in failed(ctx, site).problem and target not in site.urls


def test_a_file_that_comes_compressed_is_reported(ctx):
    assert "gepackt" in failed(ctx, Site().put(URL, article(), headers={**HTML, "content-encoding": "gzip"})).problem


def test_a_refusal_is_not_asked_again(ctx):
    site = Site().put(URL, status=403)
    assert "403" in failed(ctx, site).problem and site.urls.count(URL) == 1


def test_a_file_that_cannot_be_quoted_is_not_stored(ctx):
    failed(ctx, Site().put(URL, b'{"a": 1}', headers={"content-type": "application/json"}))
    assert documents(context(ctx.root, None)) == []


UMLAUT = "Die Gebühr beträgt höchstens zwei Prozent, sagt das Ministerium für Verbraucher."


@pytest.mark.parametrize("body, served", [
    (b"\xef\xbb\xbf" + article(body=UMLAUT), "text/html; charset=utf-8"),
    (b"<!-- Kopf -->\n" + article(body=UMLAUT), "text/html"),
    (article(body=UMLAUT).removeprefix(b"<html>"), "text/html; charset=UTF-8"),
    (b"<!-- Kopf -->\n" + article(body=UMLAUT).decode().encode("latin-1"), "text/html; charset=ISO-8859-1"),
    (b'<?xml version="1.0" encoding="utf-8"?>\n' + article(body=UMLAUT), "application/xhtml+xml; charset=utf-8"),
    (article(body=UMLAUT), "text/html; charset=undefined"), (article(body=UMLAUT), "text/html; charset=idna"),
    (b"<!-- Kopf -->\n" + article(body=UMLAUT), "text/html; charset=undefined")])
def test_a_page_is_read_as_a_page_however_it_begins(ctx, body, served):
    [result] = fetch(ctx, Site().put(URL, body, headers={"content-type": served}))
    assert result.ok, (result.problem, result.notes)
    knowledge = KnowledgeStore(ctx, AUTHORITY)
    text = knowledge.read_text(knowledge.prepare_text(result.sha256, actor="jutta")["id"])
    assert UMLAUT in text and "<" not in text


def test_a_pdf_that_does_not_begin_as_one_is_not_read_as_text(ctx):
    failed(ctx, Site().put(URL, b"\n%PDF-1.4 " + SENTENCE.encode() * 5, headers={"content-type": "application/pdf"}))
    assert documents(context(ctx.root, None)) == []


def test_dots_in_an_address_do_not_lead_around_robots(ctx):
    around = "https://www.zeitung.de/x/%2e%2e/artikel?id=7"
    assert fetching.order("deckel", [around]).urls == (URL,)
    assert addresses.address_key("https://a.de/x/./y/../../z/..") == "https://a.de/"
    assert addresses.address_key("https://a.de/../a//b/") == "https://a.de/a//b/"
    start = "https://www.zeitung.de/8"
    site = Site().put(ROBOTS, b"User-agent: *\nDisallow: /artikel").put(around, article()) \
        .put(start, status=302, headers={"location": around})
    failed(ctx, site, start)
    assert around not in site.urls


@pytest.mark.parametrize("piece", ["<", "<input ", "<script", "<!--", "<a <input type"])
def test_a_page_made_to_be_slow_does_not_stop_the_order(piece):
    # In a process of its own, so that a pattern that does not end can be stopped. It takes well under a second; the
    # quadratic pattern this guards against took about twenty minutes.
    import subprocess
    import sys
    code = (f"from open_intelligence.acquisition import web_address as w; w._obstacle({piece!r} * (2_000_000 // {len(piece)}))")
    subprocess.run([sys.executable, "-c", code], check=True, timeout=120)


@pytest.mark.parametrize("around", ["/x/../artikel?id=7", "/x/%2e%2e/artikel?id=7"])
@pytest.mark.parametrize("site", [
    lambda s: s.put(ROBOTS, b"User-agent: GPTBot\nUser-agent: ClaudeBot\nDisallow: /artikel"),
    lambda s: s.put(TDMREP, b'[{"location": "/artikel*", "tdm-reservation": 1}]')])
def test_dots_in_a_redirect_do_not_lead_around_a_reservation(ctx, around, site):
    start, sent = "https://www.zeitung.de/8", "https://www.zeitung.de" + around
    served = Site().put(sent, article()).put(URL, article()).put(start, status=302, headers={"location": sent})
    [result] = fetch(ctx, site(served), start)
    assert result.ok and result.reserved and not allowed_outside(ctx, result.sha256, CLAUDE_API)


@pytest.mark.parametrize("pattern, path, fits", [
    ("/a*b*c", "/aXbYc", True), ("/a*b*c$", "/aXbYcZ", False), ("/a*bc$", "/abcbc", True), ("/a*ab$", "/ab", False),
    ("/a$", "/a", True), ("/a$", "/ab", False), ("*", "/", True), ("/*$", "/x", True), ("/a*", "/b", False),
    ("/a**b", "/ab", True), ("/*?id=", "/x?id=7", True),
    ("/a$", "/a%0A", True)])
def test_wildcards_of_robots(pattern, path, fits):
    from open_intelligence.acquisition import robots
    assert robots.Rules([(False, pattern)]).allows("https://a.de" + path) is not fits


def test_a_rule_made_to_be_slow_does_not_stop_the_order():
    import subprocess
    import sys
    code = ("from open_intelligence.acquisition import robots; "
            "robots.Rules([(False, '/' + '*a' * 40 + '*b')]).allows('https://a.de/' + 'a' * 2000)")
    subprocess.run([sys.executable, "-c", code], check=True, timeout=60)


def test_a_binary_file_called_html_is_not_taken(ctx):
    failed(ctx, Site().put(URL, b"PK\x05\x06" + b"\x00" * 300, headers=HTML))
    assert documents(context(ctx.root, None)) == []


def test_a_page_without_text_is_stored_and_listed(ctx):
    result = failed(ctx, Site().put(URL, b"<html><head><title>App</title></head><body><p>JavaScript?</p></body></html>"))
    assert "fast ohne Text" in result.problem and len(documents(context(ctx.root, None))) == 1


# -- the public internet only ------------------------------------------------------------------------------

@pytest.mark.parametrize("line", ["https://127.0.0.1/", "https://[::1]/", "https://localhost/", "https://router.local/",
                                  "https://2130706433/", "https://0x7f.1/", "https://name:pw@www.zeitung.de/",
                                  "https://www.zeitung.de:8443/", "ftp://www.zeitung.de/", "kein Text", "https://intranet/",
                                  "https://www.zeitung.de/a b"])
def test_an_address_outside_the_public_internet_is_refused(line):
    with pytest.raises(fetching.OrderError):
        fetching.order("deckel", [line])


def test_an_order_reads_a_list():
    order = fetching.order("deckel", ["# Presse", "", "http://WWW.Zeitung.de/a#oben", "https://www.zeitung.de/a", URL])
    assert order.urls == ("https://www.zeitung.de/a", URL)
    with pytest.raises(fetching.OrderError):
        fetching.order("deckel", ["# nichts"])
    with pytest.raises(fetching.OrderError):
        fetching.order("deckel", [f"https://www.zeitung.de/{n}" for n in range(fetching.MAX_ADDRESSES + 1)])


@pytest.mark.parametrize("ip, public", [
    ("93.184.216.34", True), ("2606:4700::1111", True), ("64:ff9b::5db8:d822", True),
    ("127.0.0.1", False), ("10.0.0.5", False), ("192.168.1.1", False), ("169.254.169.254", False), ("100.64.0.1", False),
    ("0.0.0.0", False), ("224.0.0.1", False), ("::1", False), ("fe80::1%en0", False), ("fd00::1", False),
    ("fec0::1", False), ("::ffff:192.168.1.1", False), ("64:ff9b::c0a8:101", False), ("2002:c0a8:101::1", False),
    ("2002:5db8:d822::1", False), ("2001:0:4136:e378:8000:63bf:3fff:fdd2", False)])
def test_which_ip_addresses_are_public(ip, public):
    assert http._is_public(ip) is public


def resolving(monkeypatch, *ips):
    connected = []
    monkeypatch.setattr(http.socket, "getaddrinfo", lambda *a, **k: [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 443)) for ip in ips])

    def connect(address, *rest):
        connected.append(address)
        raise ConnectionRefusedError
    monkeypatch.setattr(http.socket, "create_connection", connect)
    monkeypatch.setattr(http.urllib.request, "getproxies", lambda: {})
    return connected


@pytest.mark.parametrize("ips", [["192.168.1.1"], ["93.184.216.34", "10.0.0.1"]])
def test_a_name_that_points_into_the_own_network_is_not_reached(monkeypatch, ips):
    connected = resolving(monkeypatch, *ips)
    with pytest.raises(http.FetchError) as error:
        http.public_transport("https://www.zeitung.de/", {}, 5)
    assert error.value.kind is http.FailureKind.BLOCKED_DESTINATION and connected == []


def test_the_connection_goes_to_the_checked_address_not_to_the_name(monkeypatch):
    connected = resolving(monkeypatch, "93.184.216.34")
    with pytest.raises(OSError):
        http.public_transport("https://www.zeitung.de/", {}, 5)
    assert connected == [("93.184.216.34", 443)]


def test_behind_a_proxy_nothing_is_fetched(monkeypatch):
    connected = resolving(monkeypatch, "93.184.216.34")
    monkeypatch.setattr(http.urllib.request, "getproxies", lambda: {"https": "http://proxy:3128"})
    monkeypatch.setattr(http.urllib.request, "proxy_bypass", lambda host: False)
    with pytest.raises(http.FetchError):
        http.public_transport("https://www.zeitung.de/", {}, 5)
    assert connected == []


def test_any_public_needs_the_checking_transport():
    with pytest.raises(ValueError):
        http.Fetcher(http.FetchPolicy(allowed_hosts=http.ANY_PUBLIC))
    assert wa.Reader()._transport is http.public_transport


# -- public or private -------------------------------------------------------------------------------------

def test_a_document_marked_private_stays_in_the_workspace(ctx):
    [result] = fetch(ctx, Site().put(URL, article()), private=True)
    assert result.ok and result.private and len(documents(ctx)) == 1
    assert not context(ctx.root, None).originals().exists()


def test_a_stricter_workspace_keeps_its_documents(root):
    strict = world(root, "keine_externe_ki")
    [result] = fetch(strict, Site().put(URL, article()))
    assert result.ok and result.private and len(documents(strict)) == 1
    assert not context(root, None).originals().exists() and not allowed_outside(strict, result.sha256)


@pytest.mark.parametrize("url", ["https://www.bundestag.de/resource/7", "https://www.bundesfinanzministerium.de/7"])
def test_documents_of_hearing_and_ministry_sites_are_public_but_never_passed_on_whole(ctx, url):
    [result] = fetch(ctx, Site().put(url, article()), url)
    assert result.ok and not result.private and documents(ctx) == []
    assert len(documents(context(ctx.root, None))) == 1 and ctx.disclosure(result.sha256, authority=AUTHORITY).barred


def test_the_ban_counts_also_behind_a_redirect(ctx):
    target = "https://www.bundestag.de/resource/7"
    site = Site().put(URL, status=301, headers={"location": target}).put(target, article())
    [result] = fetch(ctx, site)
    assert result.ok and not result.private and ctx.disclosure(result.sha256, authority=AUTHORITY).barred


# -- reservations against AI -------------------------------------------------------------------------------

ROBOTS = "https://www.zeitung.de/robots.txt"
TDMREP = "https://www.zeitung.de/.well-known/tdmrep.json"
RESERVED = {
    "robots": lambda s: s.put(URL, article()).put(ROBOTS, b"User-agent: ClaudeBot\nUser-agent: GPTBot\nDisallow: /"),
    "robots other service": lambda s: s.put(URL, article()).put(ROBOTS, b"User-agent: CCBot\nDisallow: /artikel"),
    "content signal": lambda s: s.put(URL, article()).put(
        ROBOTS, b"User-agent: *\nContent-Signal: search=yes,ai-train=no\nAllow: /"),
    "special group beside a general one": lambda s: s.put(URL, article()).put(
        ROBOTS, b"User-agent: Applebot\nAllow: /\n\nUser-agent: Applebot-Extended\nDisallow: /"),
    "usage preference": lambda s: s.put(URL, article(), headers={**HTML, "content-usage": "train-genai=n"}),
    "named service in a header": lambda s: s.put(URL, article(), headers={**HTML, "x-robots-tag": "GPTBot: nofollow, noindex"}),
    "tdmrep without a slash": lambda s: s.put(URL, article()).put(TDMREP, b'[{"location": "artikel*", "tdm-reservation": 1}]'),
    "header": lambda s: s.put(URL, article(), headers={**HTML, "tdm-reservation": "1"}),
    "robots header": lambda s: s.put(URL, article(), headers={**HTML, "x-robots-tag": "all, noai"}),
    "meta": lambda s: s.put(URL, article(head='<meta name="tdm-reservation" content="1">')),
    "meta robots": lambda s: s.put(URL, article(head='<META NAME="Robots" CONTENT="index, noai, noimageai">')),
    "tdmrep": lambda s: s.put(URL, article()).put(
        TDMREP, json.dumps([{"location": "/artikel*", "tdm-reservation": 1}]).encode()),
}


@pytest.mark.parametrize("way", RESERVED)
def test_a_reservation_keeps_the_text_from_an_external_model_only(ctx, way):
    [result] = fetch(ctx, RESERVED[way](Site()))
    assert result.ok and result.reserved and not allowed_outside(ctx, result.sha256)
    assert not allowed_outside(ctx, result.sha256, CLAUDE_API)
    KnowledgeStore(ctx, AUTHORITY).add_verbatim_claim(sha256=result.sha256, quote=SENTENCE, actor="jutta", case="deckel")
    for operation in (Operation.READ, Operation.PROCESS):         # reading here and a local model stay possible
        ctx.permitted_copies(result.sha256, (operation,), authority=AUTHORITY)
    protection._model_sources(ctx, AUTHORITY, protection.Facts(
        ctx.scope, "x", (result.sha256,), True), protection.Endpoint.LOCAL,
        protection.ModelEndpoint("http://127.0.0.1:11434/v1"))


LETS_CLAUDE_IN = b"User-agent: Bytespider\nDisallow: /\n\nUser-agent: ClaudeBot\nAllow: /\n"


def test_a_site_that_allows_claude_and_shuts_out_others(ctx):
    [result] = fetch(ctx, Site().put(URL, article()).put(ROBOTS, LETS_CLAUDE_IN))
    assert result.ok and not result.reserved and any("nur Claude" in note for note in result.notes)
    assert allowed_outside(ctx, result.sha256, CLAUDE_API)
    for other in ("https://external-model.invalid/v1", "https://api.anthropic.com.example.org/v1",
                  "http://api.anthropic.com/v1"):                 # the permission is for Claude alone
        assert not allowed_outside(ctx, result.sha256, other)


@pytest.mark.parametrize("site", [
    lambda s: s.put(ROBOTS, LETS_CLAUDE_IN + b"\nUser-agent: Claude-User\nDisallow: /"),
    lambda s: s.put(ROBOTS, LETS_CLAUDE_IN + b"\nUser-agent: anthropic-ai\nDisallow: /artikel"),
    lambda s: s.put(ROBOTS, LETS_CLAUDE_IN + b"".join(b"\nUser-agent: claude%d\nAllow: /\n" % n for n in range(60))),
    lambda s: s.put(ROBOTS, LETS_CLAUDE_IN + b"\nUser-agent: Claude-Research\nDisallow: /"),     # not in our list
    lambda s: s.put(ROBOTS, LETS_CLAUDE_IN.replace(b"Allow: /\n", b"Allow: /presse\n")),   # not for this address
    lambda s: s.put(ROBOTS, LETS_CLAUDE_IN.replace(b"Allow: /\n", b"Disallow: /intern\n")),     # no permission
    lambda s: s.put(ROBOTS, LETS_CLAUDE_IN.replace(b"ClaudeBot", b"GPTBot")),
    lambda s: s.put(ROBOTS, LETS_CLAUDE_IN.replace(b"ClaudeBot", b"*")),
    lambda s: s.put(ROBOTS, LETS_CLAUDE_IN + b"Content-Signal: ai-train=no\n"),
    lambda s: s.put(ROBOTS, LETS_CLAUDE_IN).put(URL, article(), headers={**HTML, "tdm-reservation": "1"}),
    lambda s: s.put(ROBOTS, LETS_CLAUDE_IN).put(TDMREP, b'[{"location": "/", "tdm-reservation": 1}]')])
def test_what_is_no_permission_for_claude(ctx, site):
    [result] = fetch(ctx, site(Site().put(URL, article())))
    assert result.ok and result.reserved and not allowed_outside(ctx, result.sha256, CLAUDE_API)


def test_a_permission_for_claude_does_not_replace_the_check_of_tdmrep(ctx):
    failed(ctx, Site().put(URL, article()).put(ROBOTS, LETS_CLAUDE_IN).put(TDMREP, status=503))


def test_a_permission_for_claude_does_not_lift_an_earlier_lock(ctx):
    fetch(ctx, Site().put(URL, article(), headers=RESERVES))
    [result] = fetch(ctx, Site().put(URL, article(body="Neu. " + SENTENCE)).put(ROBOTS, LETS_CLAUDE_IN))
    assert not allowed_outside(ctx, result.sha256, CLAUDE_API)


def test_the_lock_for_other_services_reaches_earlier_versions_and_the_public_area(ctx):
    [first] = fetch(ctx, Site().put(URL, article()))
    fetch(world(ctx.root, name="zweiter"), Site().put(URL, article()).put(ROBOTS, LETS_CLAUDE_IN), private=True)
    assert not allowed_outside(ctx, first.sha256) and allowed_outside(ctx, first.sha256, CLAUDE_API)


@pytest.mark.parametrize("make", [
    lambda s: s.put(ROBOTS, b"User-agent: ClaudeBot\nDisallow: /intern"),
    lambda s: s.put(ROBOTS, b"User-agent: *\nContent-Signal: search=no,ai-train=yes"),
    lambda s: s.put(TDMREP, json.dumps([{"location": "/bilder/*", "tdm-reservation": 1}]).encode()),
    lambda s: s.put(TDMREP, json.dumps([{"location": "/", "tdm-reservation": 0}]).encode()),
    lambda s: s.put(TDMREP, article()),
    lambda s: s.put(URL, article(), headers={**HTML, "x-robots-tag": "noindex"}),
    lambda s: s.put(ROBOTS, b"User-agent: Applebot\nDisallow: /\n\nUser-agent: Applebot-Extended\nAllow: /"),
    lambda s: s.put(ROBOTS, b"User-agent: Fetch\nDisallow: /")])      # a part of ``meta-externalfetcher``, not its name
def test_what_is_no_reservation_for_this_address(ctx, make):
    [result] = fetch(ctx, make(Site().put(URL, article())))
    assert result.ok and not result.reserved and allowed_outside(ctx, result.sha256)


@pytest.mark.parametrize("make", [
    lambda s: s.put(TDMREP, status=503), lambda s: s.put(TDMREP, status=429),
    lambda s: s.put(TDMREP, b"[]", headers={"content-encoding": "gzip"}), lambda s: s.put(TDMREP, b"[{broken"),
    lambda s: s.put(TDMREP, status=302, headers={"location": "http://www.zeitung.de/x"}),
    lambda s: s.put(ROBOTS, b"User-agent: *\nDisallow: /.well-known/")])
def test_a_reservation_that_cannot_be_checked_stores_nothing(ctx, make):
    assert "ließ sich nicht prüfen" in failed(ctx, make(Site().put(URL, article()))).problem
    assert documents(context(ctx.root, None)) == []


RESERVES = {**HTML, "tdm-reservation": "1"}


@pytest.mark.parametrize("make", [
    lambda s: s.put(URL, article(head='<script>{"isAccessibleForFree": false}</script>'), headers=RESERVES),
    lambda s: s.put(URL, article(head='<script>{"isAccessibleForFree": false}</script>'
                                      '<meta name="tdm-reservation" content="1">')),
    lambda s: s.put(URL, status=403, headers=RESERVES), lambda s: s.put(URL, b" ", headers=RESERVES),
    lambda s: s.put(URL, article(), headers=RESERVES).put(TDMREP, status=503),
    lambda s: s.put(URL, status=404).put(TDMREP, b'[{"location": "/", "tdm-reservation": 1}]')])
def test_a_reservation_of_a_page_that_is_not_kept_reaches_the_earlier_version(ctx, make):
    [first] = fetch(ctx, Site().put(URL, article()))
    assert allowed_outside(ctx, first.sha256)
    fetch(ctx, make(Site()))
    assert not allowed_outside(ctx, first.sha256)


@pytest.mark.parametrize("name", [b"ClaudeBot/1.0", b"GPTBot/1.1 (+https://x)", b"claude"])
def test_a_service_is_recognised_with_its_version(ctx, name):
    site = Site().put(URL, article()).put(ROBOTS, b"User-agent: " + name + b"\nDisallow: /")
    [result] = fetch(ctx, site)
    assert result.reserved


def public_records(ctx):
    public = context(ctx.root, None).originals()
    return public.list(authority=AUTHORITY) if public.exists() else []


def test_the_address_of_a_failed_fetch_does_not_become_public(ctx):
    failed(ctx, Site().put(URL, status=404).put(ROBOTS, b"User-agent: GPTBot\nDisallow: /"))
    assert public_records(ctx) == []
    result = failed(ctx, Site().put(URL, b'{"a": 1}', headers={"tdm-reservation": "1"}))
    assert "nicht zitieren" in result.problem and public_records(ctx) == []


def test_a_private_order_protects_the_public_copy_without_naming_its_own_address(ctx):
    [public] = fetch(ctx, Site().put(URL, article()))
    other = world(ctx.root, name="zweiter")
    own = "https://www.zeitung.de/geheime-frage"
    site = Site().put(own, status=302, headers={"location": URL, "tdm-reservation": "1"}) \
        .put(URL, article(), headers=RESERVES)
    [result] = fetch(other, site, own, private=True)
    assert result.private and not allowed_outside(ctx, public.sha256)
    shared = context(ctx.root, None).originals()
    assert not any("geheime-frage" in str(r.__dict__) or b"geheime-frage" in shared.read(r.retrieval_id,
                   authority=AUTHORITY)[1] for r in public_records(ctx))


def test_it_protects_a_public_copy_of_a_registered_source_too(ctx):
    url = "http://dserver.bundestag.de/btd/21/x.html"
    kept = context(ctx.root, None).originals().put(
        OriginalRecord(article(), "dip", "drucksache", "21/1", url, url, "2026-12-01T00:00:00+00:00", "text/html", 200, {}),
        restrictions=sources.TRUSTED_RESTRICTIONS["dip"], authority=AUTHORITY).retrieval
    assert allowed_outside(ctx, kept.sha256)
    fetch(world(ctx.root, name="zweiter"), Site().put(url.replace("http:", "https:"), status=403, headers=RESERVES), url)
    assert not allowed_outside(ctx, kept.sha256)


def test_it_protects_a_document_stored_earlier_in_the_same_order(ctx):
    other = "https://www.zeitung.de/8"

    class Changing(Site):
        def __call__(self, url, headers, timeout):
            answer = super().__call__(url, headers, timeout)
            if url == URL:                                         # the second time it refuses
                self.put(URL, status=403, headers=RESERVES)
            return answer
    site = Changing().put(URL, article()).put(other, status=302, headers={"location": URL})
    before = "https://www.zeitung.de/6"                            # the public area is looked through here, before URL
    site.put(before, status=403, headers=RESERVES)
    _, first, _ = fetch(ctx, site, before, URL, other)
    assert first.ok and not allowed_outside(world(ctx.root, name="zweiter"), first.sha256)


def test_a_reservation_found_privately_goes_along_when_the_document_becomes_public(ctx):
    fetch(ctx, Site().put(URL, article(), headers=RESERVES), private=True)
    [now] = fetch(ctx, Site().put(URL, article(body="Neu. " + SENTENCE)))
    assert now.ok and not now.private and any("früher schloss" in note for note in now.notes)
    assert not allowed_outside(world(ctx.root, name="zweiter"), now.sha256)


def test_a_damaged_file_does_not_lose_the_reservation(ctx, monkeypatch):
    [first] = fetch(ctx, Site().put(URL, article()))

    def broken(*args):
        raise NotImplementedError
    monkeypatch.setattr(fetching, "detect_format", broken)
    failed(ctx, Site().put(URL, b"PK\x03\x04", headers=RESERVES))
    assert not allowed_outside(ctx, first.sha256)


def test_a_prohibition_for_a_site_in_between_counts(ctx, monkeypatch):
    middle, target = "https://mitte.de/7", "https://ziel.de/7"
    [first] = fetch(ctx, Site().put(URL, status=302, headers={"location": middle})
                    .put(middle, status=302, headers={"location": target}).put(target, article()))
    assert allowed_outside(ctx, first.sha256)
    from open_intelligence.acquisition import common
    monkeypatch.setitem(common.SITE_CHECKS, "mitte.de", common.TermsCheck("Impressum", "2026-12-30", "", "keine KI"))
    assert not allowed_outside(ctx, first.sha256)


def test_a_reservation_in_a_pdf():
    body = b"%PDF-1.7 <rdf:Description><tdm:reservation>1</tdm:reservation></rdf:Description>"
    fetched = http.Fetched(URL, URL, 200, body, "", len(body), "", {}, 1)
    assert wa.document_reservations(fetched)
    clear = http.Fetched(URL, URL, 200, body.replace(b">1<", b">0<"), "", len(body), "", {}, 1)
    assert not wa.document_reservations(clear)
    typed = body.replace(b"<tdm:reservation>1", b'<tdm:reservation rdf:datatype="x">1')
    assert wa.document_reservations(http.Fetched(URL, URL, 200, typed, "", len(typed), "", {}, 1))


def test_no_header_line_is_hidden_by_a_later_one():
    from email.message import Message
    headers = Message()
    headers["X-Robots-Tag"], headers["x-robots-tag"] = "noai", "index"

    class Raw:
        pass
    raw = Raw()
    raw.headers = headers
    assert http._UrllibResponse(raw, 200).headers["x-robots-tag"] == "noai, index"


def test_a_new_reservation_reaches_earlier_versions_and_hand_imports(ctx):
    [first] = fetch(ctx, Site().put(URL, article()))
    by_hand = import_original(ctx, AUTHORITY, content=b"Von Hand geladen: " + SENTENCE.encode(), name="a.txt",
                              public_url="http://www.zeitung.de/artikel?id=7#teil", allow_external=True).retrieval
    assert allowed_outside(ctx, first.sha256) and allowed_outside(ctx, by_hand.sha256)
    [second] = fetch(ctx, RESERVED["header"](Site().put(URL, b"")).put(
        URL, article(body="Neu. " + SENTENCE), headers={**HTML, "tdm-reservation": "1"}))
    assert second.sha256 != first.sha256
    assert not any(allowed_outside(ctx, sha) for sha in (first.sha256, second.sha256, by_hand.sha256))
    # a later fetch without a reservation does not lift it
    [third] = fetch(ctx, Site().put(URL, article(body="Noch neuer. " + SENTENCE)))
    assert third.ok and not allowed_outside(ctx, third.sha256)
    assert any("früher" in note or "sperrt" in note or "KI" in note for note in third.notes), third.notes


def test_a_reservation_counts_for_every_address_of_the_way(ctx):
    target = "https://www.zeitung.de/neu/7"
    [first] = fetch(ctx, Site().put(target, article()), target)
    assert allowed_outside(ctx, first.sha256)
    fetch(ctx, Site().put(URL, status=301, headers={"location": target})
          .put(target, article(body="Neu. " + SENTENCE), headers={**HTML, "tdm-reservation": "1"}))
    assert not allowed_outside(ctx, first.sha256)


def test_a_reservation_counts_also_when_the_page_is_not_fetched(ctx):
    [first] = fetch(ctx, Site().put(URL, article()))
    fetch(ctx, Site().put(URL, status=404).put(ROBOTS, b"User-agent: anthropic-ai\nDisallow: /"))
    assert not allowed_outside(ctx, first.sha256)


def test_a_private_reservation_is_not_shown_to_other_workspaces(ctx):
    fetch(ctx, Site().put(URL, article(), headers={**HTML, "tdm-reservation": "1"}), private=True)
    assert not context(ctx.root, None).originals().exists()


def test_a_prohibition_recorded_for_the_site_counts(ctx, monkeypatch):
    [first] = fetch(ctx, Site().put(URL, article()))
    from open_intelligence.acquisition import common
    monkeypatch.setitem(common.SITE_CHECKS, "zeitung.de", common.TermsCheck("Impressum", "2026-12-30", "", "keine KI"))
    assert not allowed_outside(ctx, first.sha256)


# -- several copies and versions ---------------------------------------------------------------------------

def test_an_unchanged_file_is_no_new_version_and_a_changed_one_is(ctx):
    [first] = fetch(ctx, Site().put(URL, article()))
    [again] = fetch(ctx, Site().put(URL, article()))
    assert again.ok and again.sha256 == first.sha256 and "war schon im Fall" in again.notes
    [new] = fetch(ctx, Site().put(URL, article(body="Neu. " + SENTENCE)))
    assert new.ok and new.sha256 != first.sha256 and any("neue Fassung" in note for note in new.notes)
    members = CaseStore(ctx).members("deckel")
    assert [m.sha256 for m in members] == [first.sha256, new.sha256]
    from open_intelligence.cases import versions
    [newer] = versions.newer_versions(CaseStore(ctx), "deckel", authority=AUTHORITY)
    assert newer.member.sha256 == first.sha256 and newer.sha256 == new.sha256


def test_a_file_from_a_registered_source_keeps_its_better_rules(ctx):
    url, body = "https://dserver.bundestag.de/btd/21/x.html", article()
    public = context(ctx.root, None).originals()
    kept = public.put(OriginalRecord(body, "dip", "drucksache", "21/1", url, url, "2026-12-01T00:00:00+00:00",
                                     "text/html", 200, {}), restrictions=sources.TRUSTED_RESTRICTIONS["dip"],
                      authority=AUTHORITY).retrieval
    [result] = fetch(ctx, Site().put(url, body), url)
    assert result.ok and result.retrieval_id == kept.retrieval_id and documents(context(ctx.root, None)) == []
    assert ctx.disclosure(kept.sha256, authority=AUTHORITY).full


def test_an_older_lock_stays_and_is_said(ctx):
    import_original(ctx, AUTHORITY, content=article(), name="a.html")       # internal, no external AI
    [result] = fetch(ctx, Site().put(URL, article()))
    assert result.ok and not allowed_outside(ctx, result.sha256)
    assert any("sperrt sie weiter" in note for note in result.notes)
    assert any("ohne öffentliche Adresse" in note for note in result.notes)


def test_a_date_is_never_made_up(ctx):
    [result] = fetch(ctx, Site().put(URL, f"<html><head><title>T</title></head><body>{SENTENCE * 4}</body></html>".encode()))
    [stored] = documents(context(ctx.root, None))
    assert result.ok and "date" not in stored.metadata and "author" not in stored.metadata


@pytest.mark.parametrize("head, date", [
    ('<meta name="date" content="2026-13-40">', None), ('<meta name="date" content="gestern">', None),
    ('<meta name="citation_publication_date" content="2026/10">', "2026-10"),
    ('<script>{"datePublished": "2026-10-05T01:00"}</script>', "2026-10-05"),
    ('<script>{"datePublished": "2026-10-05"},{"datePublished": "2025-01-01"}</script>', None),
    ('<meta name="date" content="2026-10-05"><script>{"datePublished": "2025-01-01"}</script>', None),
    ('<meta name="date" content="2026-10"><script>{"datePublished": "2026-10-05"}</script>', "2026-10")])
def test_dates_a_page_states(head, date):
    body = f"<html><head>{head}</head><body>x</body></html>".encode()
    assert wa.described(http.Fetched(URL, URL, 200, body, "", 1, "", {}, 1)).get("date") == date


def test_a_teaser_or_comment_further_down_is_not_the_page():
    body = (b'<html><head><title>T</title><script>{"datePublished": "2026-10-05"}</script></head><body>'
            b'<meta itemprop="datePublished" content="2019-01-01"><meta name="author" content="Kommentar">x</body></html>')
    assert wa.described(http.Fetched(URL, URL, 200, body, "", 1, "", {}, 1)) == {"title": "T", "date": "2026-10-05"}
    late = body.replace(b"</body>", b'<meta name="tdm-reservation" content="1"></body>')
    assert wa.document_reservations(http.Fetched(URL, URL, 200, late, "", 1, "", {}, 1))   # there in doubt it counts


def test_a_name_that_is_not_clear_and_an_address_that_is_too_long_are_named():
    with pytest.raises(fetching.OrderError, match="nicht eindeutig"):
        fetching.order("deckel", ["https://straße.de/"])
    with pytest.raises(fetching.OrderError, match="zu lang"):
        fetching.order("deckel", ["https://www.zeitung.de/" + "ü" * 700])
    assert fetching.order("deckel", ["https://müller.de/straße"]).urls == ("https://xn--mller-kva.de/stra%C3%9Fe",)


def test_a_new_lock_is_said_even_if_nothing_was_fetched(ctx):
    fetch(ctx, Site().put(URL, article()))
    [result] = fetch(ctx, Site().put(URL, status=404).put(ROBOTS, b"User-agent: GPTBot\nDisallow: /"))
    assert not result.ok and any("schließt KI aus" in note for note in result.notes)
    [entry] = fetching.attempts(CaseStore(ctx), "deckel")
    assert "schließt KI aus" in entry["text"]


def test_a_ban_on_passing_on_the_whole_stays_with_the_document(ctx):
    url = "https://www.bundestag.de/resource/7"
    fetch(ctx, Site().put(url, article()), url)
    assert documents(context(ctx.root, None))[0].metadata["full_text_disclosure"] is False


# -- the private list, the command -------------------------------------------------------------------------

def test_the_list_stays_private_to_the_case_and_shows_the_last_attempt(ctx):
    failed(ctx, Site())
    cases = CaseStore(ctx)
    assert coverage.build(cases, "deckel", authority=AUTHORITY)["searches"] == []
    fetch(ctx, Site().put(URL, article()))
    assert [a["ok"] for a in fetching.attempts(cases, "deckel")] == [True]


def test_an_odd_redirect_is_followed_as_the_server_wrote_it(ctx):
    target = "https://www.zeitung.de/f%C3%BCr%20alle"
    wire = "/für alle ".encode().decode("latin-1")                 # how http.client hands a raw header over
    [result] = fetch(ctx, Site().put(URL, status=302, headers={"location": wire}).put(target, article()))
    assert result.ok


def test_an_unexpected_error_is_noted_and_the_order_goes_on(ctx, monkeypatch):
    read = wa.Reader.read

    def broken(self, url):
        if "a.de" in url:
            raise UnicodeError
        return read(self, url)
    monkeypatch.setattr(wa.Reader, "read", broken)
    results = fetch(ctx, Site().put("https://b.de/x", article()), "https://a.de/x", "https://b.de/x")
    assert [r.ok for r in results] == [False, True]
    assert {a["url"]: a["ok"] for a in fetching.attempts(CaseStore(ctx), "deckel")} == {
        "https://a.de/x": False, "https://b.de/x": True}


def test_a_site_that_asks_for_a_pause_is_left_alone(ctx):
    more = "https://www.zeitung.de/8"
    site = Site().put(URL, status=429, headers={"retry-after": "3600"}).put(more, article())
    results = fetch(ctx, site, URL, more)
    assert [r.problem.split(";")[0] for r in results] == ["Die Seite bittet um eine Pause"] * 2
    assert more not in site.urls


def test_brackets_of_a_page_do_not_block_the_outputs_of_the_case(ctx):
    url = "https://www.zeitung.de/a?x=[[1]]"
    page = article().replace(b"Der Deckel", b"Array [[1,2]]")
    [result] = fetch(ctx, Site().put(url, page), url)
    assert result.ok and CaseStore(ctx).field_obstacles("deckel", AUTHORITY) == []
    CaseStore(ctx).record_search("deckel", source="dip", query="[[1]]", found=1, taken=0, actor="jutta", note="")
    assert CaseStore(ctx).field_obstacles("deckel", AUTHORITY)


def test_deleting_says_what_stays_and_what_a_reservation_protected(ctx):
    from open_intelligence.acquisition import deletion
    from open_intelligence.core.foundation import Operation as Op
    [result] = fetch(ctx, Site().put(URL, article(), headers=RESERVES), private=True)
    rights = operator_authority("jutta", {*READ_OPERATIONS, Op.DELETE, Op.PERSIST, Op.PROCESS})
    [record] = [r for r in ctx.originals().list(authority=AUTHORITY) if r.record_kind == addresses.RESERVATION]
    gone = deletion.delete_original(ctx, rights, result.retrieval_id, actor="jutta")
    assert gone.complete and deletion.KEPT_RESERVATION in gone.kept
    assert deletion.LIFTED_RESERVATION in deletion.delete_original(ctx, rights, record.retrieval_id, actor="jutta").kept


def test_one_failure_does_not_stop_the_others(ctx):
    results = fetch(ctx, Site().put("https://b.de/x", article()), "https://a.de/x", "https://b.de/x")
    assert [r.ok for r in results] == [False, True]


def test_the_command_shows_the_list_first_and_fetches_only_with_its_code(root, ctx, monkeypatch, capsys):
    site = Site().put(URL, article())
    monkeypatch.setattr(fetching, "TRANSPORT", site)
    monkeypatch.setattr(fetching, "SLEEP", lambda s: None)
    base = ["--store", str(root), "--workspace", "fall", "--actor", "jutta"]
    assert fetching.main(["holen", "deckel", URL, *base]) == OK
    out = capsys.readouterr().out
    assert URL in out and "nichts geholt" in out and site.asked == []
    code = out.split("--freigabe ")[1].strip()
    assert fetching.main(["holen", "deckel", URL, "https://a.de/x", "--freigabe", code, *base]) == USAGE
    assert site.asked == []
    assert fetching.main(["holen", "deckel", URL, "--freigabe", code, *base]) == OK
    assert fetching.main(["liste", "deckel", *base]) == OK
    assert "geholt" in capsys.readouterr().out
    assert fetching.main(["holen", "fehlt", URL, *base]) == USAGE
    assert fetching.main(["holen", "deckel", URL, "--store", str(root), "--actor", "jutta"]) == USAGE


def test_the_command_says_what_failed(root, ctx, monkeypatch, capsys):
    monkeypatch.setattr(fetching, "TRANSPORT", Site().put(URL, article()))
    monkeypatch.setattr(fetching, "SLEEP", lambda s: None)
    base = ["--store", str(root), "--workspace", "fall", "--actor", "jutta"]
    for urls, code in ((["https://a.de/x"], FAILED), ([URL, "https://a.de/x"], PARTIAL)):
        approval = fetching.order("deckel", urls).approval(ctx.scope)
        assert fetching.main(["holen", "deckel", *urls, "--freigabe", approval, *base]) == code
        assert "NICHT geholt" in capsys.readouterr().out
