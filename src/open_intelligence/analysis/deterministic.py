"""Two exact controlled responses, not AI or a text-extraction engine."""

from dataclasses import dataclass
import json

from open_intelligence.core.admission import SourceReferences, validate_proposal
from open_intelligence.core.foundation import (
    ClaimProposal, Component, ExecutionContext, Operation, ProposedEvidence, SourceLocation,
    TestAuthorization, TestProduction, ValidationResult, digest, local_component,
)
from open_intelligence.data.local_sources import ProcessingResult, SourceState

COMPONENT = local_component("founding-year-fixture-adapter", __file__)
FIXTURE_REVISION = "founding-years/v1"
CONFIGURATION = (("fixture_revision", FIXTURE_REVISION), ("mode", "exact-original-bytes"))
RESPONSES = (
    (b"Example Company was founded in 1998.\n", "1998"),
    (b"Example Company was founded in 2001.\n", "2001"),
)
LIMITATIONS = (
    "controlled fixture response; no AI execution or general extraction",
    "same synthetic subject assumed; event meaning unresolved",
    "source reliability and independence unknown",
)


@dataclass(frozen=True)
class ProposalResult:
    context: ExecutionContext
    authorization: TestAuthorization | None
    input_processing: ProcessingResult
    proposal: ClaimProposal | None
    validation: ValidationResult | None
    limitations: tuple[str, ...]


def propose_founding_year(processing: ProcessingResult, *, context: ExecutionContext,
                          authorization: TestAuthorization | None,
                          references: SourceReferences,
                          pack: Component | None = None) -> ProposalResult:
    def refused(reason: str, validation: ValidationResult | None = None) -> ProposalResult:
        return ProposalResult(context, authorization, processing, None, validation,
                              processing.limitations + LIMITATIONS + (reason,))

    if (not context.valid() or context.component != COMPONENT
            or context.configuration != CONFIGURATION):
        return refused("missing or incompatible deterministic producer bindings")
    captured = processing.captured
    if (processing.state != SourceState.AVAILABLE or captured is None
            or not processing.complete):
        return refused("fixture producer requires a fully processed available original")
    location = SourceLocation(captured.version, 0, len(captured.original) - 1)
    resolved = references.resolve(location, context=context, authorization=authorization,
                                  operation=Operation.PROPOSE)
    if resolved.reasons:
        return refused("proposal use denied or unavailable")
    year = next((year for original, year in RESPONSES if original == captured.original), None)
    if year is None:
        return refused("unsupported fixture input; no assertion proposed")
    proposal = ClaimProposal(
        identity=digest(json.dumps([context.operation_id, captured.version.source.identity,
                                    captured.version.sha256], separators=(",", ":")).encode()),
        assertion=f"Example Company was founded in {year}.",
        subject="Example Company", predicate="founded-in-year", value=year,
        evidence=ProposedEvidence(location, captured.original[:-1], "supports"),
        context=context, production=TestProduction(COMPONENT, FIXTURE_REVISION, pack=pack),
        processing_operation_id=processing.context.operation_id,
        authorization=authorization,
        limitations=processing.limitations + LIMITATIONS,
    )
    validation = validate_proposal(proposal, references=references, context=context,
                                   authorization=authorization)
    if not validation.passed:
        return refused("producer output validation failed", validation)
    return ProposalResult(context, authorization, processing, proposal, validation,
                          validation.limitations)
