"""robots.txt rules for a connector that reads web pages (not APIs), after RFC 9309.

The group for the connector's product token is used, or else the ``*`` group. Paths match
with ``*`` (any characters) and a final ``$`` (end of the URL); the longest matching rule decides,
``Allow`` wins a tie. ``Crawl-delay`` is not part of the RFC but ministries use it; it is reported
so a connector can refuse to run faster than asked.

A missing robots.txt (4xx) allows everything; an unreachable one (network error, 5xx) allows
nothing, as the RFC requires.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import re
import urllib.parse


@dataclass
class Rules:
    rules: list = field(default_factory=list)   # (allow: bool, pattern: str)
    crawl_delay: float | None = None
    unreachable: bool = False

    def allows(self, url: str) -> bool:
        if self.unreachable:
            return False
        parts = urllib.parse.urlsplit(url)
        target = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        # In doubt, refuse (#207, Paket 5): a Disallow applies when it matches in the wide comparison, an Allow
        # only when it matches in the narrow one. The longest rule decides.
        disallowed, allowed = None, None
        for allow, pattern in self.rules:
            if not pattern:
                continue
            # An Allow counts with its shorter, decoded length, a Disallow with its longer, narrow one.
            if allow and _matches(pattern, target, keep_reserved=True):
                allowed = max(allowed or 0, len(_octets(pattern, keep_reserved=False)))
            elif not allow and _matches(pattern, target, keep_reserved=False):
                disallowed = max(disallowed or 0, len(_octets(pattern, keep_reserved=True)))
        if disallowed is None:
            return True
        return allowed is not None and allowed >= disallowed     # Allow wins a tie


_UNRESERVED = frozenset(b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")
_ESCAPE = re.compile(r"%([0-9A-Fa-f]{2})")


def _octets(text: str, *, keep_reserved: bool) -> bytes:
    """``text`` (a rule piece or a path) as octets for the comparison of RFC 9309 2.2.2: raw characters as UTF-8,
    escapes of unreserved and of non-ASCII octets decoded. ``keep_reserved`` (the narrow form): an escape of a
    reserved or other ASCII character stays an escape with upper-case hex, so ``%2F`` is not ``/``. Without it
    (the wide form) every escape is decoded. Octets are compared, never decoded text: two different
    non-UTF-8 escapes (``%E4``, ``%F6``) never become the same character. In the narrow form a ``%`` that begins
    no escape is the escape ``%25``, so a rule ending in ``%2`` does not reach into a kept ``%2F``."""
    out, position = bytearray(), 0

    def raw(piece: str) -> bytes:
        octets = piece.encode("utf-8", "surrogatepass")
        return octets.replace(b"%", b"%25") if keep_reserved else octets
    for escape in _ESCAPE.finditer(text):
        out += raw(text[position:escape.start()])
        octet = int(escape.group(1), 16)
        if keep_reserved and octet < 0x80 and octet not in _UNRESERVED:
            out += b"%" + escape.group(1).upper().encode()
        else:
            out.append(octet)
        position = escape.end()
    out += raw(text[position:])
    return bytes(out)


def _matches(pattern: str, target: str, *, keep_reserved: bool) -> bool:
    anchored = pattern.endswith("$")
    body = pattern[:-1] if anchored else pattern
    # The raw ``*`` and the final ``$`` are the only operators; ``%2A`` and ``%24`` are characters.
    first, *pieces = (_octets(piece, keep_reserved=keep_reserved) for piece in body.split("*"))

    def in_order(form: bytes) -> bool:
        """The pieces one after the other, each at the first place it is found. The work grows with the length of
        the address; a regular expression with several ``.*`` could take hours on a rule made for it."""
        if not pieces:
            return form == first if anchored else form.startswith(first)
        if not form.startswith(first):
            return False
        position = len(first)
        for piece in pieces[:-1] if anchored else pieces:
            position = form.find(piece, position)
            if position < 0:
                return False
            position += len(piece)
        return not anchored or (len(form) - len(pieces[-1]) >= position and form.endswith(pieces[-1]))

    def fits(form: bytes) -> bool:      # one line break at the end is no way around ``$``
        return in_order(form) or (anchored and form.endswith(b"\n") and in_order(form[:-1]))
    if keep_reserved:
        return fits(_octets(target, keep_reserved=True))
    # The wide form (a Disallow) applies when it matches the address decoded once or after any further decoding
    # up to eight (``%2541`` is ``%41`` and then ``A``): a server that decodes twice serves what it names. In
    # doubt, the exclusion applies.
    seen = set()
    level = _octets(target, keep_reserved=False)
    for _ in range(8):
        seen.add(level)
        decoded = urllib.parse.unquote_to_bytes(level)
        if decoded == level:
            break
        level = decoded
    seen.add(level)
    return any(fits(form) for form in seen)


def parse(text: str, agent: str) -> Rules:
    """The rules for ``agent`` (product token, e.g. "OpenIntelligence")."""
    groups: list[tuple[list[str], Rules]] = []
    agents: list[str] = []
    current: Rules | None = None
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        key, value = (s.strip() for s in line.split(":", 1))
        key = key.lower()
        if key == "user-agent":
            if current is not None:          # a new group starts after rules
                agents, current = [], None
            agents.append(value.lower())
        elif key in ("allow", "disallow", "crawl-delay"):
            if current is None:
                if not agents:
                    continue
                current = Rules()
                groups.append((agents, current))
            if key == "crawl-delay":
                try:
                    current.crawl_delay = float(value)
                except ValueError:
                    pass
            else:
                current.rules.append((key == "allow", value))
    token = agent.lower()
    mine = [r for names, r in groups if any(n != "*" and n in token for n in names)]
    chosen = mine or [r for names, r in groups if "*" in names]
    merged = Rules()
    for r in chosen:
        merged.rules += r.rules
        if r.crawl_delay is not None:
            merged.crawl_delay = max(merged.crawl_delay or 0, r.crawl_delay)
    return merged
