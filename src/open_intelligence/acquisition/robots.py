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
        best = None
        for allow, pattern in self.rules:
            if pattern and _matches(pattern, target):
                key = (len(pattern), allow)
                if best is None or key > best:
                    best = key
        return True if best is None else best[1]


def _matches(pattern: str, target: str) -> bool:
    anchored = pattern.endswith("$")
    body = pattern[:-1] if anchored else pattern
    regex = "".join(".*" if c == "*" else re.escape(c) for c in body)
    return re.match(regex + ("$" if anchored else ""), urllib.parse.unquote(target)) is not None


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
