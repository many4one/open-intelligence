"""Small provider-neutral result types shared by connectors and the CLI."""

from collections.abc import Iterable
from dataclasses import dataclass, field
import urllib.parse

from open_intelligence.acquisition.http import Fetched
from open_intelligence.core.foundation import Operation, SourceRestrictions

RESEARCH_PURPOSE = "open-source-research"
# Operations the public GLEIF (CC0) and SEC EDGAR (public record) sources permit for
# this purpose. EXTERNAL_PROCESS still needs an explicit operator opt-in per run.
PUBLIC_SOURCE_OPERATIONS = frozenset({Operation.READ, Operation.PROCESS, Operation.REFERENCE,
                                      Operation.PERSIST, Operation.DELETE, Operation.EXTERNAL_PROCESS})


def public_restrictions() -> SourceRestrictions:
    return SourceRestrictions(RESEARCH_PURPOSE, PUBLIC_SOURCE_OPERATIONS)


# Documents from a public website (hearing statements, consultation statements, files the operator
# downloaded from a public URL). Rule (ADR-067, amending ADR-066): external model processing is permitted
# unless the website explicitly forbids it; a recorded prohibition wins, no check is required.
# EXTERNAL_PROCESS still needs the operator's opt-in per run (ADR-039), and permitting it does not
# permit passing the full text on.
WEB_SOURCE_OPERATIONS = frozenset({Operation.READ, Operation.PROCESS, Operation.REFERENCE,
                                   Operation.PERSIST, Operation.DELETE})
ADR = "ADR-067"


@dataclass(frozen=True)
class TermsCheck:
    """A person's check of a website's imprint or terms of use for a rule on processing by external
    AI models (one check per website). Since ADR-067 a check is needed only to record a prohibition
    (or that none was found)."""
    scope: str                       # what was checked, e.g. "Impressum bundesfinanzministerium.de"
    checked: str                     # date of the check (ISO)
    basis: str                       # what was read and what it says
    prohibition: str | None = None   # the prohibition, quoted, if the source has one
    by: str = "repository"           # who recorded the check (the code under review)


# Recorded checks by website (host without "www."); a check covers the site's subdomains.
SITE_CHECKS = {
    "bundestag.de": TermsCheck(
        "Impressum www.bundestag.de (https://www.bundestag.de/impressum)", "2026-11-23",
        "Nutzungsbedingungen: Inhalte nur für den privaten Gebrauch herunterladen oder ausdrucken, weitere Verwendung "
        "nur mit schriftlicher Zustimmung; keine Regel zu KI oder Modellverarbeitung"),
    "bundesfinanzministerium.de": TermsCheck(
        "Impressum bundesfinanzministerium.de (Web/DE/Meta/Impressum/impressum.html)", "2026-11-23",
        "Urheberrechtshinweis: keine Vervielfältigung oder Verbreitung ohne Zustimmung des BMF; keine Regel zu KI "
        "oder Modellverarbeitung"),
    "bmas.de": TermsCheck(
        "Impressum bmas.de (DE/Infos/Impressum/impressum.html)", "2026-11-23",
        "Bildnachweise; Fotos und Texte der Seite, soweit nicht anders gekennzeichnet, unter CC BY-NC-ND 4.0; KI nur "
        "als Hinweis auf ein mit KI erweitertes Foto; keine Regel zu KI- oder Modellverarbeitung"),
    "bmjv.de": TermsCheck(
        "Impressum bmjv.de (DE/service/impressum/impressum_node.html)", "2026-11-23",
        "Anbieter, Haftungsausschluss und Zugriffsdaten; keine Nutzungsbedingungen für Inhalte, keine Regel zu KI oder "
        "Modellverarbeitung"),
    "bmj.de": TermsCheck(
        "Impressum bmjv.de (bmj.de leitet dorthin weiter; DE/service/impressum/impressum_node.html)", "2026-11-23",
        "Anbieter, Haftungsausschluss und Zugriffsdaten; keine Nutzungsbedingungen für Inhalte, keine Regel zu KI oder "
        "Modellverarbeitung"),
    "bundesgesundheitsministerium.de": TermsCheck(
        "Impressum bundesgesundheitsministerium.de (/impressum)", "2026-11-23",
        "Verlinkungs- und Veröffentlichungsregeln (Zitieren unverändert, mit Quellenangabe), Bildrechte; keine Regel "
        "zu KI oder Modellverarbeitung"),
}
# Not checked (23.11.2026): bmi.bund.de and bundeswirtschaftsministerium.de answer automated requests with a
# bot check, which is not circumvented. Since ADR-067 they are permitted like every unchecked public website.


def site_of(url: str) -> str:
    """The website of ``url``: its host in lower case, without a final DNS dot and without "www."."""
    return (urllib.parse.urlsplit(url).hostname or "").lower().rstrip(".").removeprefix("www.")


def on_site(site: str, sites) -> bool:
    """Whether ``site`` (from ``site_of``) is one of ``sites`` or a subdomain of one."""
    names = {name.lower().rstrip(".").removeprefix("www.") for name in sites}
    labels = site.split(".")
    return any(".".join(labels[i:]) in names for i in range(len(labels) - 1))


def recorded_check(site: str, checks: dict[str, TermsCheck] | None = None) -> TermsCheck | None:
    """The recorded check that decides for ``site`` (None: none recorded). Checks of ``site`` and of every
    parent domain it belongs to apply, since a check covers the site's subdomains: the nearest one that
    quotes a prohibition decides, so a subdomain check without one never hides a parent's prohibition.
    Without any prohibition, the nearest check is the one recorded."""
    checks = SITE_CHECKS if checks is None else checks
    labels = site.split(".")
    found = [c for c in (checks.get(".".join(labels[i:])) for i in range(len(labels) - 1)) if c is not None]
    return next((c for c in found if c.prohibition), found[0] if found else None)


def external_ai_decision(site: str, check: TermsCheck | None) -> dict:
    """Whether a document from the public website ``site`` may be processed by external AI models
    (ADR-067): yes, unless the recorded ``check`` quotes an explicit prohibition."""
    if check is not None and check.prohibition:
        permitted, reason = False, f"the website forbids it: {check.scope}: {check.prohibition}"
    elif check is not None:
        permitted, reason = True, "public website; its imprint or terms were checked, no explicit prohibition"
    else:
        permitted, reason = True, "public website; no prohibition known (its imprint or terms were not checked)"
    not_checked = "the text of the documents themselves" + ("" if check else "; the website's imprint and terms")
    return {"permitted": permitted, "reason": reason, "rule": ADR, "site": site,
            "check": vars(check).copy() if check else None, "not_checked": not_checked}


def external_ai_for_url(url: str, checks: dict[str, TermsCheck] | None = None) -> dict:
    """The decision on external AI processing for a document published at ``url``."""
    site = site_of(url)
    return external_ai_decision(site, recorded_check(site, checks))


def external_ai_for_urls(urls: Iterable[str], checks: dict[str, TermsCheck] | None = None) -> dict:
    """The decision for a document reached through several addresses: the one it was requested at and the
    one that served it after a redirect (e.g. bmj.de to bmjv.de). A prohibition of any of their websites
    forbids it. With one website this is that website's decision. With several, the first website that
    forbids it decides, and ``sites`` lists the decision for each website."""
    sites = list(dict.fromkeys(site_of(url) for url in urls))
    decisions = [external_ai_decision(site, recorded_check(site, checks)) for site in sites]
    if len(decisions) == 1:
        return decisions[0]
    forbidding = [d for d in decisions if not d["permitted"]]
    unchecked = [d["site"] for d in decisions if d["check"] is None]
    decision = {**(forbidding or decisions)[0], "sites": decisions,
                "not_checked": "the text of the documents themselves"
                               + (f"; the imprint and terms of {', '.join(unchecked)}" if unchecked else "")}
    if not forbidding:
        decision["reason"] = f"public websites {', '.join(sites)}; no prohibition known for any of them"
    return decision


def web_source_restrictions(external_ai_permitted: bool) -> SourceRestrictions:
    """Restrictions for a document from a public website (see ``external_ai_decision``)."""
    extra = {Operation.EXTERNAL_PROCESS} if external_ai_permitted else set()
    return SourceRestrictions(RESEARCH_PURPOSE, WEB_SOURCE_OPERATIONS | frozenset(extra))


# A file the operator imports into a private workspace. It is never a public source. Without a public
# URL it is internal material: external model processing only with an explicit opt-in (ADR-067).
from open_intelligence.data.original_store import LOCAL_FILE  # noqa: E402,F401 (defined in data/, named here)
PRIVATE_FILE_OPERATIONS = frozenset({Operation.READ, Operation.PROCESS, Operation.REFERENCE,
                                     Operation.PERSIST, Operation.DELETE})


def private_file_restrictions(allow_external: bool = False) -> SourceRestrictions:
    """Restrictions the operator sets when importing a private file; external model
    processing only if explicitly allowed at import."""
    operations = PRIVATE_FILE_OPERATIONS | ({Operation.EXTERNAL_PROCESS} if allow_external else set())
    return SourceRestrictions(RESEARCH_PURPOSE, frozenset(operations))


class InvalidResponse(Exception):
    """A provider answered, but not in the documented shape."""


@dataclass(frozen=True)
class Candidate:
    provider: str
    id_type: str  # "LEI" or "CIK"
    identifier: str
    name: str
    details: dict = field(default_factory=dict)
    matched_names: tuple[str, ...] = ()


@dataclass(frozen=True)
class SearchResult:
    provider: str
    query: str
    candidates: tuple[Candidate, ...]
    total: int  # matches reported or found by the provider (may exceed candidates shown)
    method: str  # how the search was performed, shown to the user
    notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class Download:
    """A retrieved original plus what it is; storage happens in the caller."""
    fetched: Fetched
    record_kind: str
    record_id: str
    metadata: dict
