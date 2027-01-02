"""One document from an internet address a person approved (ADR-084): asking the site, fetching, reading its signs.

Nothing here decides which addresses are fetched and nothing is stored here (``cases.addresses``). ``Reader.read``
asks for exactly the address it is given and follows no link of a page:

- robots.txt of the site is read before the first request to it, also of a site a redirect leads to; what it
  excludes is not fetched, the wait it asks for is kept, and a robots.txt that cannot be read excludes everything;
- only https and only the public internet (``http.ANY_PUBLIC``);
- a sign-in, a paywall, a bot check or a consent page is recognised by simple marks and reported, never passed;
- reservations against AI services or text and data mining (TDM) are looked for in robots.txt, in the headers, in the
  page or PDF and in ``/.well-known/tdmrep.json``. In doubt a reservation counts.

Title, author and date are what the page's own head says. A date is never replaced by the day of the fetch.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import html
from html.parser import HTMLParser
import json
import re
import urllib.parse

from open_intelligence.acquisition import robots
from open_intelligence.acquisition.http import (ANY_PUBLIC, FailureKind, Fetched, Fetcher, FetchError, FetchPolicy,
                                                RESERVING_HEADERS, public_transport)
from open_intelligence.data.addresses import address_key
from open_intelligence.data.original_store import DEFAULT_MAX_BYTES

AGENT = "OpenIntelligence"
TERMS = ("Von einer Internetadresse geholt, die ein Mensch freigegeben hat (ADR-084). Werk seiner Verfasser: zitieren "
         "(§ 51 UrhG); das ganze Dokument nur mit eingetragener Erlaubnis weitergeben. Die Nutzungsbedingungen der "
         "Seite wurden nicht gelesen; beachtet sind robots.txt und maschinenlesbare Vorbehalte.")
MAX_ADDRESS = 2048        # characters of an address, also of one a redirect leads to
MAX_WAIT = 600.0          # a longer Crawl-delay is not waited for: the address goes to the list of failures
HEAD_BYTES = 2_000_000    # how much of a page is searched for its head and marks
# Names by which AI services are addressed in robots.txt.
AI_AGENTS = ("ClaudeBot", "Claude-User", "Claude-SearchBot", "Claude-Web", "anthropic-ai", "GPTBot", "ChatGPT-User",
             "OAI-SearchBot", "Google-Extended", "CCBot", "PerplexityBot", "Perplexity-User", "Applebot-Extended",
             "meta-externalagent", "Bytespider", "Amazonbot", "cohere-ai", "Diffbot", "AI2Bot", "MistralAI-User", "Claude-Code",
             "cohere-training-data-crawler", "meta-externalfetcher", "FacebookBot", "Google-CloudVertexBot",
             "DeepSeekBot", "YouBot")

CLAUDE = tuple(agent for agent in AI_AGENTS if agent.lower().startswith(("claude", "anthropic")))

UNREADABLE_RESERVATION = "Ob die Seite KI ausschließt, ließ sich nicht prüfen (tdmrep.json nicht lesbar); nichts gespeichert"
PAUSED = "Die Seite bittet um eine Pause; später noch einmal versuchen"


class NotFetched(Exception):
    """Nothing is fetched or kept from this address; the message is the reason a person reads."""


@dataclass
class Reading:
    """What came of one address. ``trail``: every address asked for the document (the first, then redirects)."""
    trail: list = field(default_factory=list)
    reservations: list = field(default_factory=list)   # {"art", "stelle", "wortlaut"}, for every external model
    others_only: list = field(default_factory=list)    # the same, where the site expressly allows Claude
    fetched: Fetched | None = None
    problem: str = ""
    described: dict = field(default_factory=dict)      # title, author, date as the page states them


class _Head(HTMLParser):
    """The meta fields and the title of a page. ``meta`` holds those of the whole page (for reservations: in doubt
    one counts), ``own`` only those of its head (for title, author and date: a teaser or a comment further down
    may state its own)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta: list[tuple[str, str]] = []
        self.own: list[tuple[str, str]] = []
        self.title, self._in_title, self._in_head = "", False, True

    def handle_starttag(self, tag, attrs):
        given = {k: v or "" for k, v in attrs}
        if tag == "meta":
            name = given.get("name") or given.get("property") or given.get("itemprop") or given.get("http-equiv")
            if name:
                self.meta.append((name.strip().lower(), given.get("content", "").strip()))
                if self._in_head:
                    self.own.append(self.meta[-1])
        elif tag == "title" and self._in_head and not self.title:
            self._in_title = True
        elif tag == "body":
            self._in_head = False

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        elif tag == "head":
            self._in_head = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data

    def first(self, *names) -> str:
        return next((value for name in names for key, value in self.own if key == name and value), "")


def _text(fetched: Fetched) -> str:
    """The beginning of a page as text (for its head and marks only; the text version is made elsewhere)."""
    body = fetched.body[:HEAD_BYTES]
    named = re.search(r"charset=[\"']?([\w-]+)", fetched.content_type or "") \
        or re.search(r"charset=[\"']?([\w-]+)", body[:4096].decode("ascii", errors="replace"))
    try:
        return body.decode(named[1] if named else "utf-8", errors="replace")
    except (LookupError, UnicodeError):          # an unknown name, or one that decodes no page (``idna``)
        return body.decode("utf-8", errors="replace")


def _head(text: str) -> _Head:
    head = _Head()
    head.feed(text)
    return head


# -- reservations ------------------------------------------------------------------------------------------

_NO_AI = re.compile(r"\b(noai|noml|notrain)\b", re.I)
_SIGNAL = re.compile(r"\b(?:ai-train|ai-input|train-ai|train-genai|ai|tdm|bots)\s*=\s*(?:no?)\b", re.I)
# ``X-Robots-Tag: GPTBot: noindex``: a rule for one named service
_NAMED_NO_INDEX = re.compile(rf"\b(?:{'|'.join(map(re.escape, AI_AGENTS))})\s*:\s*(?:[\w-]+\s*,\s*)*(?:noindex|none)\b", re.I)
_XMP = re.compile(rb"tdm:reservation(?:\s*=\s*[\"']|(?:\s[^>]{0,200})?>)\s*1")


def robots_reservations(text: str, url: str) -> list[dict]:
    """The rules of a robots.txt that shut AI services out of ``url``: a group that names one and excludes the
    address, or a content signal or usage preference against AI. An entry with ``nur_andere`` does not concern
    Claude (owner decision of 30.12.2026): no name of Claude is shut out, and a group that names Claude has an
    ``Allow`` for this address."""
    where = f"https://{urllib.parse.urlsplit(url).hostname}/robots.txt"
    lines = [line.split("#", 1)[0].strip() for line in text.splitlines()]
    named, at = set(), {}                                          # at: line -> the name it gives
    for number, line in enumerate(lines):
        key, _, value = line.partition(":")
        if key.strip().lower() == "user-agent" and value.strip():
            name = re.split(r"[/\s]", value.strip())[0]           # ``GPTBot/1.1`` names GPTBot
            at[number] = name.lower()
            named.add(name.lower())
    named -= {"*", ""}

    def rules_for(agent: str) -> robots.Rules | None:
        """Only the groups with the longest name that fits decide: ``Applebot`` may be let in where
        ``Applebot-Extended`` is not."""
        best = max((name for name in named if agent.lower().startswith(name)), key=len, default=None)
        if best is None:
            return None
        own = [line if number not in at else f"User-agent: {agent if at[number] == best else '-other-'}"
               for number, line in enumerate(lines)]
        return robots.parse("\n".join(own), agent)
    rules = {agent: found for agent in AI_AGENTS if (found := rules_for(agent)) is not None}
    shut = [agent for agent, found in rules.items() if not found.allows(url)]
    # With everything else forbidden, only an ``Allow`` that names this address still lets Claude in.
    allowed = any(robots.Rules([(False, "/"), *rules[agent].rules]).allows(url) for agent in CLAUDE if agent in rules)
    found = [{"art": "robots.txt schließt KI-Dienste aus", "stelle": where, "wortlaut": ", ".join(shut)}] if shut else []
    ours = {*CLAUDE, *(name for name in named if name.startswith(("claude", "anthropic")))}   # also names not listed above
    # A file with more such names than any real one has is not worked through: in doubt the reservation counts.
    if found and allowed and len(ours) <= 50 and all((given := rules_for(name)) is None or given.allows(url) for name in ours):
        found[0].update({"art": "robots.txt schließt andere KI-Dienste aus und erlaubt Claude", "nur_andere": True})
    signals = [line for line in lines if re.match(r"content-(signal|usage)\s*:", line, re.I)
               and _SIGNAL.search(line)]
    if signals:
        found.append({"art": "Nutzungsvorbehalt in robots.txt", "stelle": where, "wortlaut": signals[0][:300]})
    return found


def _reserves(name: str, value: str) -> bool:
    if name == "tdm-reservation":
        return "1" in re.split(r"[\s,;]+", value)
    if name in ("content-signal", "content-usage"):
        return _SIGNAL.search(value) is not None
    return _NO_AI.search(value) is not None or _NAMED_NO_INDEX.search(value) is not None


def header_reservations(headers: dict) -> list[dict]:
    """The reservations in ``headers`` (address -> all headers it answered with)."""
    return [{"art": "Vorbehalt im Antwortkopf", "stelle": url, "wortlaut": f"{name}: {given[name]}"[:300]}
            for url, given in headers.items() for name in RESERVING_HEADERS
            if name in given and _reserves(name, given[name])]


def document_reservations(fetched: Fetched) -> list[dict]:
    """The reservations a document carries itself: in the head of a page, in the metadata (XMP) of a PDF."""
    found = []
    if _XMP.search(fetched.body):
        found.append({"art": "Vorbehalt in den Angaben der Datei", "stelle": fetched.final_url,
                      "wortlaut": "tdm:reservation 1"})
    if fetched.body.startswith(b"%PDF-"):
        return found
    watched = {"robots", *RESERVING_HEADERS, *(agent.lower() for agent in AI_AGENTS)}
    for name, value in _head(_text(fetched)).meta:
        if name in watched and (_reserves(name, value) or (name in {a.lower() for a in AI_AGENTS}
                                                           and re.search(r"\b(noindex|none)\b", value, re.I))):
            found.append({"art": "Vorbehalt im Kopf der Seite", "stelle": fetched.final_url,
                          "wortlaut": f"{name}: {value}"[:300]})
    return found


def tdmrep_reservations(body: bytes, url: str) -> list[dict]:
    """The entries of a ``tdmrep.json`` that reserve ``url``. A page served in its place (many sites answer every
    unknown address with one) reserves nothing; any other content that cannot be read raises ``NotFetched``."""
    if not body.strip() or body.lstrip(b"\xef\xbb\xbf \t\r\n").startswith(b"<"):
        return []
    try:
        entries = json.loads(body)
    except (ValueError, RecursionError):
        raise NotFetched(UNREADABLE_RESERVATION) from None
    found = []
    for entry in entries if isinstance(entries, list) else [entries]:
        if not isinstance(entry, dict) or str(entry.get("tdm-reservation")).strip().lower() not in ("1", "1.0", "true"):
            continue
        location = entry.get("location")
        pattern = location if isinstance(location, str) and location else "/"
        if pattern.startswith("/") is False and address_key(pattern):
            pattern = urllib.parse.urlsplit(pattern).path or "/"
        if not pattern.startswith(("/", "*")):
            pattern = f"/{pattern}"
        if not robots.Rules([(False, pattern)]).allows(url):
            found.append({"art": "Vorbehalt in tdmrep.json",
                          "stelle": f"https://{urllib.parse.urlsplit(url).hostname}/.well-known/tdmrep.json",
                          "wortlaut": f"{pattern}: tdm-reservation 1"[:300]})
    return found


# -- pages that are not the document -----------------------------------------------------------------------

_GATE = re.compile(r"/(log-?in|sign-?in|anmeld(en|ung)|sso|oauth2?|auth|consent|cookie-?wall|captcha|challenge|zustimmung)"
                   r"(/|\.|$)", re.I)
_BOT = ("cf-chl-", "captcha-delivery.com", "px-captcha", "<title>just a moment", "<title>attention required! | cloudflare",
        "<title>access denied", "<title>bot verification")
# Scripts of such services that also run on ordinary pages: a mark only where there is hardly any text.
_BOT_SCRIPTS = ("/cdn-cgi/challenge-platform", "_incapsula_resource", "awswafintegration")
_PASSWORD = re.compile(r"<input\b[^<>]*\btype\s*=\s*[\"']?password", re.I)
_NO_TEXT = re.compile(r"<(script|style|noscript|template)\b.*?(</\1\s*>|$)|<!--.*?(-->|$)|<[^<>]*>", re.I | re.S)
_PAYWALL = re.compile(r"[\"']isAccessibleForFree[\"']\s*:\s*[\"']?false", re.I)


def _gate(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    if (parts.hostname or "").split(".")[0] in ("login", "consent", "sso", "auth", "accounts") or _GATE.search(parts.path):
        return "Die Seite leitet zu einer Anmeldung, Zustimmung oder Prüfung weiter"
    return ""


def _obstacle(text: str) -> str:
    lowered = text.lower()
    # A long page is the document itself even if it loads such a script; the check pages are short.
    if len(lowered) < 60_000 and any(mark in lowered for mark in _BOT):
        return "Die Seite prüft, ob ein Mensch sie aufruft (Bot-Prüfung)"
    visible = len(" ".join(_NO_TEXT.sub(" ", text).split()))
    if visible < 1_000 and any(mark in lowered for mark in _BOT_SCRIPTS):
        return "Die Seite prüft, ob ein Mensch sie aufruft (Bot-Prüfung)"
    if visible < 2_000 and _PASSWORD.search(text):
        return "Unter der Adresse steht eine Anmeldung, nicht das Dokument"
    if _PAYWALL.search(text):
        return "Die Seite gibt an, dass der Text nicht frei zugänglich ist (Bezahlschranke)"
    return ""


# -- what the page says about itself -------------------------------------------------------------------------

def _one_date(value: str) -> str:
    match = re.match(r"(\d{4})(?:[-/](\d{2})(?:[-/](\d{2}))?)?(?=$|[T\s])", value.strip())
    return "-".join(part for part in match.groups() if part) if match else ""


def described(fetched: Fetched) -> dict:
    """Title, author and date as the page's head states them (nothing for a PDF or a text file)."""
    from open_intelligence.acquisition.imports import MAX_DESCRIPTION, _calendar
    text = _text(fetched)
    head = _head(text)
    date = _one_date(head.first("article:published_time", "citation_publication_date", "citation_date", "dcterms.issued",
                                "dc.date.issued", "dcterms.date", "dc.date", "datepublished", "date"))
    # The structured data of the page: used if it names one single day, and a head that says otherwise is no answer.
    days = set(re.findall(r"\"datePublished\"\s*:\s*\"(\d{4}-\d{2}-\d{2})", text))
    if not date:
        date = days.pop() if len(days) == 1 else ""
    elif days and not any(day.startswith(date) for day in days):
        date = ""
    author = head.first("author", "citation_author", "dcterms.creator", "dc.creator", "article:author")
    given = {"title": head.first("og:title", "citation_title", "dcterms.title", "dc.title") or head.title,
             "author": "" if address_key(author) else author}
    given = {k: " ".join(html.unescape(v).split())[:MAX_DESCRIPTION] for k, v in given.items()}
    return {k: v for k, v in {**given, "date": date if date and _calendar(date) else ""}.items() if v}


# -- the reader --------------------------------------------------------------------------------------------

def reason(error: FetchError) -> str:
    """Why an address could not be fetched, for the person's list."""
    if error.kind is FailureKind.HTTP_ERROR and error.status == 200:
        return "Die Seite schickt die Datei nur gepackt; das Original ließe sich nicht unverändert speichern"
    return {FailureKind.BLOCKED_DESTINATION: "Die Adresse ist keine https-Adresse des öffentlichen Internets, oder sie "
                                             "lässt sich hinter einem Proxy nicht prüfen",
            FailureKind.UNSAFE_REDIRECT: "Die Seite leitet an eine Adresse weiter, die nicht abgerufen wird",
            FailureKind.TOO_MANY_REDIRECTS: "Die Seite leitet zu oft weiter",
            FailureKind.NOT_FOUND: "Unter der Adresse gibt es nichts (mehr)",
            FailureKind.FORBIDDEN: "Die Seite verweigert den Zugriff",
            FailureKind.RATE_LIMITED: PAUSED,
            FailureKind.UNAVAILABLE: "Die Seite ist nicht erreichbar",
            FailureKind.TOO_LARGE: "Die Datei ist zu groß",
            FailureKind.INTERRUPTED: "Die Übertragung brach ab"}.get(error.kind, "Der Abruf ist fehlgeschlagen") \
        + (f" (HTTP {error.status})" if error.status else "")


class Reader:
    """Reads approved addresses one after the other. ``transport`` and ``sleep``: for tests."""

    def __init__(self, transport=None, sleep=None, max_bytes: int = DEFAULT_MAX_BYTES):
        self._transport = transport or public_transport
        self._answers: dict[str, dict] = {}        # address -> every header it answered with
        policy = FetchPolicy(allowed_hosts=ANY_PUBLIC, max_bytes=max_bytes, timeout=60, max_retries=2, min_interval=2.0,
                             backoff=5, max_backoff=120, max_redirects=5)
        self.fetcher = Fetcher(policy, transport=self._send, **({"sleep": sleep} if sleep else {}))
        self._headers = {"User-Agent": f"{AGENT}/0.1"}
        self._robots: dict[str, tuple[robots.Rules, str]] = {}
        self._tdmrep: dict[str, bytes | None] = {}       # None: could not be read
        self._paused: set[str] = set()                    # hosts that asked for a pause: not asked again

    def _send(self, url, headers, timeout):
        response = self._transport(url, headers, timeout)
        self._answers[url] = dict(response.headers)
        return response

    def _rules(self, url: str) -> tuple[robots.Rules, str]:
        host = urllib.parse.urlsplit(url).hostname or ""
        if host not in self._robots:
            text = ""
            try:
                fetched = self.fetcher.get(f"https://{host}/robots.txt", headers=self._headers)
                text = fetched.body.decode("utf-8", errors="replace").removeprefix("\ufeff")
                rules = robots.parse(text, AGENT)
            except FetchError as error:
                missing = error.status is not None and 400 <= error.status < 500 and error.status != 429
                if error.kind is FailureKind.BLOCKED_DESTINATION:
                    raise
                self._note_pause(error)
                rules = robots.Rules() if missing else robots.Rules(unreachable=True)
            if rules.crawl_delay is not None and rules.crawl_delay <= MAX_WAIT:
                self.fetcher.intervals[host] = rules.crawl_delay
            self._robots[host] = rules, text
        return self._robots[host]

    def _allowed(self, url: str) -> None:
        if urllib.parse.urlsplit(url).hostname in self._paused:
            raise NotFetched(PAUSED)
        rules, _ = self._rules(url)
        if rules.unreachable:
            raise NotFetched("Die robots.txt der Seite ist nicht lesbar; ohne sie wird nichts geholt"
                             + (f". {PAUSED}" if urllib.parse.urlsplit(url).hostname in self._paused else ""))
        if rules.crawl_delay is not None and not rules.crawl_delay <= MAX_WAIT:
            raise NotFetched(f"Die robots.txt verlangt {rules.crawl_delay:g} Sekunden Wartezeit; so lange wartet das "
                             "Programm nicht")
        if not rules.allows(url):
            raise NotFetched("Die robots.txt der Seite schließt diese Adresse aus")

    def _tdmrep_of(self, host: str) -> bytes | None:
        """``tdmrep.json`` of a site: empty if there is none (4xx, as RFC 9309 has it for robots.txt), None if that
        cannot be told: an error of the server, a redirect that is not followed, or robots.txt excludes the file."""
        address = f"https://{host}/.well-known/tdmrep.json"
        try:
            self._allowed(address)
            return self.fetcher.get(address, headers=self._headers, before_redirect=self._allowed).body
        except NotFetched:
            return None
        except FetchError as error:
            self._note_pause(error)
            missing = error.status is not None and 400 <= error.status < 500 and error.status != 429
            return b"" if missing else None

    def _reserved_by_site(self, trail) -> tuple[list[dict], bool]:
        """What ``tdmrep.json`` of every site of the way reserves, and whether all of them could be read."""
        found, readable = [], True
        for url in trail:
            host = urllib.parse.urlsplit(url).hostname or ""
            if host not in self._tdmrep:
                self._tdmrep[host] = self._tdmrep_of(host)
            body = self._tdmrep[host]
            try:
                found += tdmrep_reservations(body, url) if body is not None else []
            except NotFetched:
                body = None
            readable = readable and body is not None
        return found, readable

    def _note_pause(self, error: FetchError) -> None:
        if error.kind is FailureKind.RATE_LIMITED and error.url:
            self._paused.add(urllib.parse.urlsplit(error.url).hostname or "")

    def read(self, url: str) -> Reading:
        """Ask for ``url``. A problem is an answer, not an exception. Reservations are looked for whatever came of
        the address: they also count for what was fetched from it before."""
        reading = Reading(trail=[url])

        def follow(target: str) -> None:
            if gate := _gate(target):
                raise NotFetched(gate)
            if len(target) > MAX_ADDRESS:
                raise NotFetched("Die Seite leitet an eine zu lange Adresse weiter")
            reading.trail.append(target)
            for form in dict.fromkeys((target, address_key(target) or target)):   # also with ``..`` resolved
                self._allowed(form)
        fetched, text = None, ""
        self._answers.clear()
        try:
            self._allowed(url)
            fetched = self.fetcher.get(url, headers=self._headers, before_redirect=follow)
            text = "" if fetched.body.startswith(b"%PDF-") else _text(fetched)
            if not fetched.body.strip():
                raise NotFetched("Die Antwort der Seite ist leer")
            if obstacle := _obstacle(text):
                raise NotFetched(obstacle)
        except NotFetched as error:
            reading.problem = str(error)
        except FetchError as error:
            self._note_pause(error)
            reading.problem = reason(error)
        found = header_reservations({address: self._answers.get(address, {}) for address in reading.trail})
        found += document_reservations(fetched) if fetched is not None else []
        # Every address of the way as it was sent and as a server reads it (``..`` resolved): both can be reserved.
        ways = list(dict.fromkeys(form for sent in reading.trail for form in (sent, address_key(sent) or sent)))
        by_site, readable = self._reserved_by_site(ways)
        found += by_site
        for address in ways:
            _, rules = self._robots.get(urllib.parse.urlsplit(address).hostname or "", (None, ""))
            found += robots_reservations(rules, address)
        found = [r for n, r in enumerate(found) if r not in found[:n]]
        reading.reservations = [r for r in found if not r.get("nur_andere")]
        reading.others_only = [r for r in found if r.get("nur_andere")]
        if not reading.problem and not readable and not reading.reservations:
            reading.problem = UNREADABLE_RESERVATION + (f". {PAUSED}" if any(
                urllib.parse.urlsplit(url).hostname in self._paused for url in ways) else "")
        if not reading.problem:
            reading.described = described(fetched) if "<" in text else {}
            reading.fetched = fetched
        return reading
