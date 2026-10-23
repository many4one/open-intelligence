"""In-memory mandatory records and bounded canonical local representation."""

from dataclasses import dataclass, fields, is_dataclass
from enum import StrEnum
import json
from pathlib import Path

from open_intelligence.core.foundation import TestAuthorization, digest


def value(item, *, full_authority=False):
    if isinstance(item, TestAuthorization) and not full_authority:
        return {"authorization_ref": digest(encode(item, full_authority=True))}
    if is_dataclass(item):
        return {f.name: value(getattr(item, f.name), full_authority=full_authority)
                for f in fields(item)}
    if isinstance(item, bytes):
        return {"original_bytes_hex": item.hex()}
    if isinstance(item, Path):
        return str(item)
    if isinstance(item, (set, frozenset)):
        return sorted((value(i, full_authority=full_authority) for i in item),
                      key=lambda v: json.dumps(v, sort_keys=True))
    if isinstance(item, (list, tuple)):
        return [value(i, full_authority=full_authority) for i in item]
    if isinstance(item, dict):
        return {k: value(v, full_authority=full_authority) for k, v in item.items()}
    return item


def encode(item, *, full_authority=False) -> bytes:
    return json.dumps(value(item, full_authority=full_authority), sort_keys=True,
                      separators=(",", ":"), ensure_ascii=True).encode()


class Outcome(StrEnum):
    SUCCESS = "SUCCESS"
    PARTIAL_SUCCESS = "PARTIAL_SUCCESS"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    BUDGET_EXHAUSTED = "BUDGET_EXHAUSTED"


@dataclass(frozen=True)
class Attempt:
    identity: str
    step: str
    ordinal: int
    task_fingerprint: str
    started: str
    finished: str
    outcome: str
    reason: str
    context: object
    policy_index: int
    input_refs: tuple[str, ...]
    output_refs: tuple[str, ...]
    adapter_invocations: int


@dataclass(frozen=True)
class Step:
    identity: str
    work: str
    contract: str
    status: str
    reason: str
    attempts: tuple[Attempt, ...]
    required_steps: tuple[str, ...] = ()


@dataclass(frozen=True)
class Artifact:
    identity: str
    producing_attempt: str
    content: object


@dataclass(frozen=True)
class PolicyRecord:
    boundary: str
    timestamp: str
    authorization: object  # full reconstructible snapshot, not a second grant
    restrictions: object
    present_locally: bool
    retain_provenance: bool


@dataclass(frozen=True)
class Usage:
    input_sources: int = 0
    input_bytes: int = 0
    extraction_requests: int = 0
    comparison_requests: int = 0
    adapter_invocations: int = 0
    retries: int = 0
    elapsed_seconds: float = 0
    retained_bytes: int = 0
    network_calls: int = 0
    api_calls: int = 0
    model_calls: int = 0
    paid_calls: int = 0


@dataclass(frozen=True)
class RunResult:
    definition: object
    definition_fingerprint: str
    started: str
    finished: str
    outcome: Outcome
    fulfilled: bool
    coverage: tuple[str, ...]
    semantic_support: str
    human_review: str
    human_acceptance: str
    steps: tuple[Step, ...]
    artifacts: tuple[Artifact, ...]
    policy_history: tuple[PolicyRecord, ...]
    usage: Usage
    violations: tuple[str, ...]
    limitations: tuple[str, ...]

    def artifact(self, work: str):
        return next((a.content for a in reversed(self.artifacts)
                     if a.identity == self.definition.identity + "/" + work), None)

    def journal_bytes(self) -> bytes:
        """Internal accounting representation; disclosure must use presentation gates."""
        return encode(self)
