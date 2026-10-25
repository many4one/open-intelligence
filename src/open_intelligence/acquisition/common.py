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
