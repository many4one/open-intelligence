"""What the law said before it was changed ("bisheriges Recht"; ADR-083 and ADR-084, addenda of 31.12.2026).

gesetze-im-internet.de shows the law of today only. An earlier text is therefore a page stored while it was still in
force, or the copy the Web Archive took of it. Such a document is a member of a case as a hint whose Fundweg says so
(``recht``: law, day of the archive copy, day it was fetched). It is neither a statement (S) nor
a version of the draft (T): it takes no part in a comparison, in source marks or in a package.

Format-specific reading of two sites, labelled so: which addresses count, the day in the address of an archive copy
and the line "Stand:" of a whole law. The day of a copy is read from the address the archive delivered, never guessed, and
is no date of the document. The state a law names of itself is wording of the document: it is read from the text that may be
shown or handed out at that moment (``state_in``), and stands neither in the case nor in what ``cases.addresses`` prints. That a page is the law before a change is a
person's or a session's statement; nothing here checks it. The texts are not the official publication."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import re
import urllib.parse

from open_intelligence.cases.store import CaseStore
from open_intelligence.data.addresses import address_key

HOSTS = ("www.gesetze-im-internet.de", "gesetze-im-internet.de")
NOT_OFFICIAL = "Text von gesetze-im-internet.de, nicht die amtliche Verkündung."
MAX_LAW = 120
_COPY = re.compile(r"https://web\.archive\.org/web/(\d{14})(?:id_)?/(https?://.+)")
# "Stand:" and the last change, perhaps behind the last new edition; over the ends of cells and lines. Anything else, and an
# end that cannot be told, is no state.
_STATE = re.compile(r"(?m)^[ \t]*Stand:\s+((?:Neugefasst\s+durch\s[^\[\]{}<>|█]{1,200}?;\s*)?[Zz]uletzt\s+geändert\s+durch\s[^\[\]{}<>|█;]{1,80}?"
                    r"\sv\.\s+\d{1,2}\.\s?\d{1,2}\.\s?\d{4}\s+[IV]+\s+(?:Nr\.\s+)?\d+)[ \t]*$(?!\s*[a-zäöüß0-9,;])")
_ADDED = re.compile(rb"wm-ipp|WAYBACK TOOLBAR INSERT|/_static/js/(?:wombat|bundle-playback)|FILE ARCHIVED ON \d")


@dataclass(frozen=True)
class Page:
    """A page of the law. ``asked``: the address its unchanged bytes come from; ``link``: the one a reader opens."""
    asked: str
    link: str
    original: str       # the address on gesetze-im-internet.de, for comparing
    taken: str = ""     # YYYYMMDDhhmmss of the archive copy

    @property
    def day(self) -> str:
        return f"{self.taken[:4]}-{self.taken[4:6]}-{self.taken[6:8]}" if self.taken else ""


def page_of(url) -> Page | None:
    """The page of the law ``url`` names, or None: only gesetze-im-internet.de, or a copy of it in the Web Archive whose
    address holds the whole time it was taken."""
    key = address_key(url)
    copy = _COPY.fullmatch(key or "")
    original = address_key(copy[2]) if copy else key
    parts = urllib.parse.urlsplit(original or "")
    if parts.netloc not in HOSTS:
        return None
    plain = urllib.parse.urlunsplit(("https", HOSTS[0], parts.path, parts.query, ""))
    if copy is None:
        return Page(key, key, plain)
    try:
        datetime.strptime(copy[1], "%Y%m%d%H%M%S")
    except ValueError:
        return None
    base = f"https://web.archive.org/web/{copy[1]}"
    return Page(f"{base}id_/{copy[2]}", f"{base}/{copy[2]}", plain, copy[1])


def delivered(url: str, final_url: str) -> Page | None:
    """What was delivered for ``url``: the same page, in the archive perhaps the copy of another time. None: another page."""
    asked, got = page_of(url), page_of(final_url)
    return got if asked and got and (got.original, bool(got.taken)) == (asked.original, bool(asked.taken)) else None


def altered(content: bytes) -> bool:
    """Whether the archive added its own parts to the page (its bar, its scripts), as it does for a reader. Only the
    unchanged copy (``Page.asked``) holds nothing but what the site had delivered."""
    return _ADDED.search(content) is not None


def state_in(text: str) -> str:
    """The state a whole law names of itself ("Stand: Zuletzt geändert durch …"), '' if it names none, as the page of a
    single paragraph does, or if it cannot be read whole. It concerns the whole law and says nothing of the day a
    paragraph changed. ``text``: with hidden wording covered (``knowledge.lesung.covered``); a state that holds some is none."""
    found = _STATE.search(text)
    return " ".join(found[1].split()) if found else ""


def law_named(text: str) -> str | None:
    """The name of a law or paragraph as a person gave it, or None if it is no plain short line."""
    name = " ".join(text.split())
    return name if 0 < len(name) <= MAX_LAW and name.isprintable() and not re.search(r"\[\[|\]\]|[<>|`{}]", name) else None


def as_found(law: str, page: Page, *, fetched: str, by_hand: bool = False) -> dict:
    """What the Fundweg of such a member records (``FoundBy`` field ``recht``)."""
    return {"gesetz": law, "archiv": page.day, "abgerufen": fetched[:10],
            **({"von_hand": True} if by_hand else {})}


def version(recht: dict) -> str:
    """Which text it is, in the words the pages show."""
    def day(value: str) -> str:
        return ".".join(reversed(value.split("-")))
    if recht.get("von_hand"):
        return (f"archivierte Fassung vom {day(recht['archiv'])} (Angabe nicht geprüft), " if recht.get("archiv") else "") \
            + f"von Hand gespeichert, eingelesen am {day(recht['abgerufen'])}"
    return f"archivierte Fassung vom {day(recht['archiv'])}" if recht.get("archiv") else \
        f"Fassung abgerufen am {day(recht['abgerufen'])}"


def label(recht: dict) -> str:
    """What names it in the case: only what a person or this program stated, no word of the document."""
    return f"{recht['gesetz']}, {version(recht)}"


def offered(ctx, case: str, *, authority) -> dict[str, dict]:
    """Those of ``documents`` that may be shown here now, under the same keys (``knowledge.marks.offered_documents``)."""
    docs = documents(ctx, case)
    states = CaseStore(ctx).show_states((d["sha256"] for d in docs.values()), authority)
    return {key: d for key, d in docs.items() if states[d["sha256"]] == "ok"}


def documents(ctx, case: str) -> dict[str, dict]:
    """The confirmed members of a case that hold earlier law, by key (R1 …), as ``knowledge.marks.documents`` gives the others.
    One that is a statement or a version of the case too counts as that only."""
    cases = CaseStore(ctx)
    compared = {m.sha256 for m in cases.compared(case)}
    found = [m for m in cases.members(case) if m.recht and m.status == "confirmed"]
    return {f"R{number}": {"label": label(m.recht), "sha256": m.sha256, "json_pointer": m.pointer, "link": m.link,
                           "recht": m.recht} for number, m in enumerate(found, 1) if m.sha256 not in compared}
