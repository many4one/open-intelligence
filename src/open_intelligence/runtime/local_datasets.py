"""Reviewed local input profiles, independent of executable Pack selection.

These descriptions constrain inputs; they contain no grants. Adding an accepted
dataset requires a source change, never a document, plugin or filesystem scan.
"""

from dataclasses import dataclass, replace
from pathlib import Path
from types import MappingProxyType

from open_intelligence.analysis import deterministic
from open_intelligence.analysis.contracts import INTERFACE
from open_intelligence.core.foundation import (
    Component, Operation, SourceIdentity, SourceRestrictions, SourceVersion, digest,
)
from open_intelligence.data.local_sources import SourceRequest

DEFAULT_DATASET = "original-conflict"
PURPOSE = "first-analysis-local-demonstration"
RESTRICTIONS = SourceRestrictions(PURPOSE, frozenset(Operation))


@dataclass(frozen=True)
class SourceBinding:
    location: str  # relative to the explicitly accepted repository root
    version: SourceVersion
    restrictions: SourceRestrictions


@dataclass(frozen=True)
class DatasetDefinition:
    identity: str
    version: str
    sources: tuple[SourceBinding, SourceBinding]
    representation: str = "utf-8-original-bytes"
    purpose: str = PURPOSE
    contract_basis: str = "MVP1-05 accepted bounded synthetic input profiles/v1"
    producer: Component = deterministic.COMPONENT
    producer_contract: str = INTERFACE
    producer_configuration: tuple[tuple[str, str], ...] = deterministic.CONFIGURATION
    assumptions: tuple[str, ...] = (
        "two separately authored synthetic source records; independence is not inferred",
        "same Example Company subject assumed; no Entity Resolution",
        "one bounded founding-year line per source; same-event meaning unresolved",
        "no established support, historical accuracy or truth determination",
        "local demonstration only; no external processing or publication",
    )

    def requests(self, root: Path) -> tuple[SourceRequest, ...]:
        return tuple(SourceRequest((root / s.location).resolve(), s.version, s.restrictions)
                     for s in self.sources)


def _dataset(key, folder, years):
    # Literal accepted fixture bytes are an expected-version specification, never
    # the producer's source of assertions. Acquisition validates actual bytes.
    return DatasetDefinition(key, "1", tuple(
        SourceBinding(f"fixtures/mvp1/{folder}/source-{letter}.txt",
                      SourceVersion(SourceIdentity(
                          f"source-{letter}/v1" if key == DEFAULT_DATASET
                          else f"{key}/source-{letter}/v1"),
                          digest(f"Example Company was founded in {year}.\n".encode()), 37),
                      RESTRICTIONS)
        for letter, year in zip("ab", years)))


LOCAL_DATASETS = MappingProxyType({
    DEFAULT_DATASET: _dataset(DEFAULT_DATASET, "first-analysis", (1998, 2001)),
    "matching-years": _dataset("matching-years", "matching-years", (2010, 2010)),
    "different-conflict": _dataset("different-conflict", "different-conflict", (1984, 1987)),
})


def select_dataset(key: str) -> DatasetDefinition:
    if not isinstance(key, str) or key not in LOCAL_DATASETS:
        raise ValueError("unknown trusted local dataset selection")
    return LOCAL_DATASETS[key]


def controlled_variant(base: DatasetDefinition, requests: tuple[SourceRequest, ...]) -> DatasetDefinition:
    """Existing trusted harness failure tests only, never a CLI ingestion path.

    Preflight still requires a new linked Run and exact locations/identities.
    Bind the changed expected versions into a distinct dataset version so the
    original accepted version can never silently stand for different bytes.
    """
    versions = tuple(r.expected_version for r in requests)
    revision = digest(repr(versions).encode())
    return replace(base, version="controlled-" + revision,
                   sources=tuple(replace(s, version=v) for s, v in zip(base.sources, versions)))
