"""Documents fetched from an internet address (ADR-084): what the data layer has to know of them.

An address can carry a machine-readable reservation against AI services or text and data mining. Where the program
finds one while fetching (``acquisition.web_address``), it stores it as a record of its own under that address
(``PROVIDER``, ``RESERVATION``). ``reserved`` answers from these records whether a stored original came from a
reserved address, whatever connector or person stored it and whenever: also earlier versions are then not given to
an external model (``data.protection``). A later fetch without a reservation does not lift it.

The records are asked by their key (provider, kind, address), so the effort does not grow with the holdings.
"""

import re
import urllib.parse

PROVIDER = "internetadresse"
DOCUMENT = "dokument"           # record kind: what the address served
RESERVATION = "ki-vorbehalt"    # record kind: a reservation found for the address
OTHERS_ONLY = "ki-vorbehalt-andere"    # record kind: the site shuts out other AI services and expressly allows Claude
_ESCAPE = re.compile(r"%([0-9A-Fa-f]{2})")
_UNRESERVED = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")


def _escapes(text: str) -> str:
    """Percent escapes in one spelling (RFC 3986, 6.2.2): unreserved characters plain, hex in upper case."""
    text = urllib.parse.quote(text, safe="%/:?#[]@!$&'()*+,;=~")
    return _ESCAPE.sub(lambda m: c if (c := chr(int(m[1], 16))) in _UNRESERVED else m[0].upper(), text)


def _without_dots(path: str) -> str:
    """``.`` and ``..`` in a path resolved (RFC 3986, 5.2.4), as a server does before it answers."""
    kept, pieces = [], path.split("/")
    for number, piece in enumerate(pieces):
        if piece == "..":
            if len(kept) > 1:
                kept.pop()
        elif piece != ".":
            kept.append(piece)
            continue
        if number == len(pieces) - 1:
            kept.append("")
    return "/".join(kept)


def address_key(url) -> str | None:
    """One spelling for one address: https, the host in lower case (IDNA), no default port, no fragment, no ``..``. ``http``
    and ``https`` count as the same address. None if ``url`` is no web address."""
    try:
        parts = urllib.parse.urlsplit(str(url or "").strip())
        port = parts.port
        host = (parts.hostname or "").rstrip(".").encode("idna").decode("ascii").lower()
    except (ValueError, UnicodeError):
        return None
    if parts.scheme.lower() not in ("http", "https") or not host:
        return None
    netloc = host if port in (None, 80, 443) else f"{host}:{port}"
    return urllib.parse.urlunsplit(("https", netloc, _without_dots(_escapes(parts.path)) or "/", _escapes(parts.query), ""))


_COPY = re.compile(r"^(https?://web\.archive\.org/web/\d{4,14})(?:id_)?/", re.I)    # of the Web Archive; ``id_``: unchanged, without its bar


def same_key(url) -> str | None:
    """``address_key`` for comparing: also round brackets in one spelling, since sites and browsers write ``(03)`` and
    ``%2803%29`` for the same address, and one address for a copy of the Web Archive with and without its bar (``id_``). Only
    to compare, and to name a reservation: what is asked for and stored as the address of a document stays as it was given."""
    key = address_key(url)
    return key and _COPY.sub(r"\1/", key).replace("%28", "(").replace("%29", ")")


def spellings(url) -> tuple[str, ...]:
    """The keys a record of this address can be stored under: as given, with all round brackets plain or escaped, and for a
    copy of the Web Archive in both its forms.
    A record someone stored under a mixed spelling (``(03%29``) is found for that spelling only; new ones are stored plain."""
    key, plain = address_key(url), same_key(url)
    return tuple(dict.fromkeys((key, plain, plain.replace("(", "%28").replace(")", "%29"), _COPY.sub(r"\1id_/", plain)))) \
        if key else ()


_TAKEN_OF = re.compile(r"https://web\.archive\.org/web/(?:\d[^/]*/)?(?:https?:/+)?([^/?]+)(.*)", re.I)    # site and rest of the page
_LAW_SITE = re.compile(r"https://(?:www\.)?gesetze-im-internet\.de/")       # one site under two names


def reserving(url) -> tuple[str, ...]:
    """The keys of the addresses whose reservation holds for ``url``: its ``spellings``, for gesetze-im-internet.de with and
    without ``www``, and for a copy of the Web Archive those of the page it was taken of too. Not the other way round, and
    only for reservations: a copy stays another address."""
    url, keys = address_key(url), []
    while url:
        keys += spellings(url)
        if _LAW_SITE.match(url):
            keys += [key for www in ("", "www.") for key in spellings(_LAW_SITE.sub(f"https://{www}gesetze-im-internet.de/", url))]
        copy = _TAKEN_OF.fullmatch(url)
        url = copy and address_key(f"https://{urllib.parse.unquote(copy[1])}{copy[2]}")     # only the name: in a path one with ü is escaped
    return tuple(dict.fromkeys(keys))


def addresses_of(retrieval) -> tuple[str, ...]:
    """Every web address stored with a retrieval: requested (for an import the one stated, ``imports``), passed
    through and served from."""
    meta = retrieval.metadata or {}
    passed = meta.get("redirects")
    found = (address_key(url) for url in (retrieval.source_url, retrieval.final_url,
                                          *(passed if isinstance(passed, list) else ())))
    return tuple(dict.fromkeys(key for key in found if key))


_ODD = re.compile(r"/\.|%2|%(?![0-9A-Fa-f]{2})|[\x00-\x1f]")         # an address only its key can tell apart


def _rest(url: str) -> str:
    """What an address names behind its host, decoded: two addresses with one ``same_key`` never differ in it, unless
    one of them is ``_ODD``. So most are told apart without the key."""
    url = _COPY.sub(r"\1/", url.strip().partition("#")[0])
    return urllib.parse.unquote(re.sub(r"^[^/?]*/?", "", url.partition("://")[2])).rstrip("?")


def stored_under(ctx, urls, *, authority) -> dict[str, list[tuple[str, str | None, str]]]:
    """Per web address of ``urls`` the originals stored under it where ``ctx`` reads, in whatever case or in none:
    (SHA-256, content type, when retrieved last). A stored reservation (``RESERVATION``) is no document of its address.
    Reads each partition once, however many addresses are asked for."""
    keys = {url: same_key(url) for url in urls}
    wanted, rests = {key for key in keys.values() if key}, {_rest(key) for key in keys.values() if key}
    found: dict[str, dict[str, tuple[str, str | None, str]]] = {}
    for store in ctx.readable() if wanted else ():
        if not store.exists():
            continue
        for sha, provider, kind, content_type, at, trail in store.stored_addresses(authority=authority):
            if provider == PROVIDER and kind != DOCUMENT:
                continue
            for url in trail:
                if (_ODD.search(url) or _rest(url) in rests) and (key := same_key(url)) in wanted:
                    known = found.setdefault(key, {}).get(sha)
                    if known is None or known[2] < at:
                        found[key][sha] = (sha, content_type, at)
    return {url: list(found.get(key, {}).values()) for url, key in keys.items()}


def reserved(ctx, retrieval, *, authority, claude: bool = False) -> str | None:
    """The address of ``retrieval`` for which a reservation is stored where ``ctx`` reads, or None. ``claude``: the
    text would go to Claude itself, so a reservation against other services only (``OTHERS_ONLY``) does not count.
    What counts for an address: ``reserving``. Raises what reading the stores raises: the caller refuses then."""
    return reserved_among(ctx, addresses_of(retrieval), authority=authority, claude=claude)


def reserved_among(ctx, urls, *, authority, claude: bool = False) -> str | None:
    """``reserved`` for addresses a person states, before anything is stored under them."""
    for store in ctx.readable():
        if store.exists():
            for key in dict.fromkeys(form for url in urls for form in reserving(url)):
                if len(key) <= 2048 and any(store.latest(PROVIDER, kind, key, authority=authority) is not None
                                            for kind in ((RESERVATION,) if claude else (RESERVATION, OTHERS_ONLY))):
                    return key
    return None
