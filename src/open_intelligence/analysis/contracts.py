"""Local analysis boundary v1; bounded Claim proposals and Interpretations only.

No authority, admission, assessment or Evaluation decision is returned by a Pack.
These types describe this local increment, not a universal Pack protocol.
"""

from dataclasses import dataclass
from typing import Protocol

from open_intelligence.core.admission import ConsumerInputDecision, SourceReferences
from open_intelligence.core.foundation import (
    ClaimProposal, Component, ExecutionContext, TestAuthorization, ValidationResult,
)
from open_intelligence.data.local_sources import ProcessingResult

INTERFACE = "local-analysis/v1"


@dataclass(frozen=True)
class ComponentContract:
    interface: str
    producer: Component
    consumer: Component
    producer_configuration: tuple[tuple[str, str], ...]
    consumer_configuration: tuple[tuple[str, str], ...]
    proposal_revision: str
    interpretation_revision: str
    interpretation_kind: str
    additional_interpretation_kinds: tuple[str, ...] = ()


@dataclass(frozen=True)
class ProposalResult:
    context: ExecutionContext
    authorization: TestAuthorization | None
    input_processing: ProcessingResult
    proposal: ClaimProposal | None
    validation: ValidationResult | None
    limitations: tuple[str, ...]


@dataclass(frozen=True)
class Interpretation:
    identity: str
    kind: str
    text: str
    claim_ids: tuple[str, ...]
    context: ExecutionContext
    pack: Component
    adapter: Component
    fixture_revision: str
    limitations: tuple[str, ...]
    model: str = "not applicable — deterministic fixture adapter"
    prompt: str = "not applicable — deterministic local component"


class LocalAnalysis(Protocol):
    def extract(self, processing: ProcessingResult, *, context: ExecutionContext,
                authorization: TestAuthorization | None,
                references: SourceReferences) -> ProposalResult: ...

    def compare(self, decision: ConsumerInputDecision, *,
                context: ExecutionContext) -> Interpretation: ...
