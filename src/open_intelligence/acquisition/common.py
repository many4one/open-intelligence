"""Small provider-neutral result types shared by connectors and the CLI."""

from dataclasses import dataclass, field

from open_intelligence.acquisition.http import Fetched
from open_intelligence.core.foundation import Operation, SourceRestrictions

RESEARCH_PURPOSE = "open-source-research"
# Operations the public GLEIF (CC0) and SEC EDGAR (public record) sources permit for
# this purpose. EXTERNAL_PROCESS still needs an explicit operator opt-in per run.
PUBLIC_SOURCE_OPERATIONS = frozenset({Operation.READ, Operation.PROCESS, Operation.REFERENCE,
                                      Operation.PERSIST, Operation.DELETE, Operation.EXTERNAL_PROCESS})


def public_restrictions() -> SourceRestrictions:
    return SourceRestrictions(RESEARCH_PURPOSE, PUBLIC_SOURCE_OPERATIONS)


# Documents read from a public website (hearing statements, consultation statements). Rule
# (ADR-066): external model processing is permitted only where a recorded check of the actual source
# found no explicit prohibition; an unchecked source is not permitted. EXTERNAL_PROCESS still needs the
# operator's opt-in per run (ADR-039), and permitting it does not permit passing the full text on.
WEB_SOURCE_OPERATIONS = frozenset({Operation.READ, Operation.PROCESS, Operation.REFERENCE,
                                   Operation.PERSIST, Operation.DELETE})


@dataclass(frozen=True)
class TermsCheck:
    """A person's check of one source (a website's imprint, or one project's page and cover letter)
    for a rule on processing by external AI models."""
    scope: str                       # what was checked, e.g. "Impressum bundesfinanzministerium.de"
    checked: str                     # date of the check (ISO)
    basis: str                       # what was read and what it says
    prohibition: str | None = None   # the prohibition, quoted, if the source has one
    by: str = "repository"           # who recorded the check (the code under review, or an operator)


def external_ai_decision(required: dict[str, "TermsCheck | None"]) -> dict:
    """Whether external AI processing is permitted: every required check is recorded and none found
    a prohibition. ``required`` maps what must be checked to its check (None: not checked)."""
    missing = [what for what, check in required.items() if check is None]
    prohibited = [c for c in required.values() if c is not None and c.prohibition]
    if prohibited:
        reason = "the source forbids it: " + "; ".join(f"{c.scope}: {c.prohibition}" for c in prohibited)
    elif missing:
        reason = "not checked: " + "; ".join(missing)
    else:
        reason = "checked, no explicit prohibition"
    return {"permitted": not missing and not prohibited, "reason": reason,
            "checks": {what: (vars(c).copy() if c else None) for what, c in required.items()},
            "not_checked": "the text of the documents themselves"}


def web_source_restrictions(external_ai_permitted: bool) -> SourceRestrictions:
    """Restrictions for a document from a public website (see ``external_ai_decision``)."""
    extra = {Operation.EXTERNAL_PROCESS} if external_ai_permitted else set()
    return SourceRestrictions(RESEARCH_PURPOSE, WEB_SOURCE_OPERATIONS | frozenset(extra))


# A file the operator imports into a private workspace. It is never a public source.
LOCAL_FILE = "local-file"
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
