"""Core-controlled component admission and explicitly contracted input gates."""

from dataclasses import dataclass
from typing import Protocol

from open_intelligence.core.foundation import (
    AdmittedClaim, AssessmentStatus, ClaimProposal, ExecutionContext, Operation, ProposedEvidence,
    SourceLocation, SourceVersion, StructuredProduction, ReportedRoleProduction, ReportedPurchaseProduction, TestAuthorization, TestProduction, ValidationResult,
    local_component, nonempty, proposal_fingerprint,
)

COMPONENT = local_component("core-admission", __file__)
ADMISSION_CONFIGURATION = (("contract", "mvp1-02-admission/v1"),)
PROPOSAL_CHECKS = ("proposal structure/attribution", "reference integrity/current use")
ADMISSION_CHECKS = PROPOSAL_CHECKS + ("proposal/admission authority",)
SUPPORT_LIMITS = ("semantic assessment not performed", "human review not performed",
                  "reference integrity does not establish semantic support or factual truth")


class ReferenceResult(Protocol):
    content: bytes | None
    reasons: tuple[str, ...]
    limitations: tuple[str, ...]
    processing_context: ExecutionContext | None
    complete_processing: bool


class SourceReferences(Protocol):
    def resolve(self, location: SourceLocation, *, context: ExecutionContext,
                authorization: TestAuthorization | None,
                operation: Operation = Operation.REFERENCE) -> ReferenceResult: ...


def validate_proposal(proposal: object, *, references: SourceReferences,
                      context: ExecutionContext,
                      authorization: TestAuthorization | None) -> ValidationResult:
    """Check a typed proposal and supplied originals, with no semantic judgement."""
    reasons: list[str] = []
    limits: tuple[str, ...] = SUPPORT_LIMITS
    if not isinstance(proposal, ClaimProposal):
        reasons.append("expected ClaimProposal")
    else:
        if not all(nonempty(value) for value in (
            proposal.identity, proposal.assertion, proposal.subject, proposal.predicate,
            proposal.value, proposal.processing_operation_id,
        )):
            reasons.append("missing assertion, meaning, identity or processing attribution")
        if not isinstance(proposal.context, ExecutionContext) or not proposal.context.valid():
            reasons.append("missing producer attribution/configuration")
        elif proposal.context.purpose != context.purpose:
            reasons.append("producer purpose incompatible with validation purpose")
        if (not isinstance(proposal.production, (TestProduction, StructuredProduction, ReportedRoleProduction, ReportedPurchaseProduction)) or not proposal.production.valid()
                or not isinstance(proposal.context, ExecutionContext)
                or proposal.production.adapter != proposal.context.component):
            reasons.append("invalid structured production attribution" if isinstance(proposal.production, (StructuredProduction, ReportedRoleProduction, ReportedPurchaseProduction))
                           else "invalid deterministic test production attribution")
        if (not isinstance(proposal.limitations, tuple)
                or not all(nonempty(item) for item in proposal.limitations)):
            reasons.append("invalid limitation context")
        else:
            limits += proposal.limitations
        evidence = proposal.evidence
        if (not isinstance(evidence, ProposedEvidence)
                or not isinstance(evidence.location, SourceLocation)
                or not evidence.location.valid()
                or not isinstance(evidence.quotation, bytes) or not evidence.quotation
                or not isinstance(evidence.role, str) or evidence.role not in {"supports", "contradicts", "qualifies", "context"}):
            reasons.append("malformed proposed Evidence reference")
        else:
            resolved = references.resolve(evidence.location, context=context,
                                          authorization=authorization)
            reasons.extend(resolved.reasons)
            limits += resolved.limitations
            if not resolved.reasons:
                if (resolved.processing_context is None
                        or not resolved.processing_context.valid()
                        or proposal.processing_operation_id != resolved.processing_context.operation_id):
                    reasons.append("input processing attribution mismatch")
                if (not isinstance(proposal.authorization, TestAuthorization)
                        or not isinstance(proposal.context, ExecutionContext)
                        or not proposal.authorization.permits(
                            proposal.context, Operation.PROPOSE, evidence.location.version)):
                    reasons.append("missing producing test authority")
            if not resolved.reasons and resolved.content != evidence.quotation:
                reasons.append("quotation differs from actual original location")
    if not context.valid():
        reasons.append("missing validator attribution/configuration")
    return ValidationResult(
        proposal.identity if isinstance(proposal, ClaimProposal) else "invalid-proposal",
        context, authorization, PROPOSAL_CHECKS,
        tuple(reasons), tuple(dict.fromkeys(limits)),
    )


@dataclass(frozen=True)
class AdmissionDecision:
    proposal: object
    validation: ValidationResult
    claim: AdmittedClaim | None


def _valid_admission_context(context: object) -> bool:
    return (isinstance(context, ExecutionContext) and context.valid()
            and context.component == COMPONENT
            and dict(context.configuration) == dict(ADMISSION_CONFIGURATION))


def _consistent_admission_record(claim: AdmittedClaim) -> bool:
    """Check declared original admission, not proof that trusted code executed.

    Historical grants explain the original operation. Current source restrictions
    and consumer authority are checked separately at the present use boundary.
    """
    record = claim.admission
    proposal = claim.proposal  # Proposal structure has already been checked.
    if (not isinstance(record, ValidationResult) or record.reasons != ()
            or record.target != proposal.identity
            or not _valid_admission_context(record.context)
            or record.context.purpose != proposal.context.purpose
            or record.checks != ADMISSION_CHECKS
            or not isinstance(record.limitations, tuple)
            or not all(nonempty(item) for item in record.limitations)
            or not set(SUPPORT_LIMITS + proposal.limitations) <= set(record.limitations)
            or claim.proposal_fingerprint != proposal_fingerprint(proposal)):
        return False
    original_authority = record.authorization
    version = proposal.evidence.location.version
    return (isinstance(original_authority, TestAuthorization)
            and original_authority.permits(record.context, Operation.REFERENCE, version)
            and original_authority.permits(record.context, Operation.ADMIT, version)
            and original_authority.permits(proposal.context, Operation.PROPOSE, version))


def evaluate_admission(proposal: object, *, references: SourceReferences,
                       context: ExecutionContext,
                       authorization: TestAuthorization | None) -> AdmissionDecision:
    """Revalidate independently of any producer's reported validation success."""
    validation = validate_proposal(proposal, references=references, context=context,
                                   authorization=authorization)
    reasons = list(validation.reasons)
    if not _valid_admission_context(context):
        reasons.append("incompatible Core admission component/configuration")
    if isinstance(proposal, ClaimProposal) and isinstance(proposal.evidence, ProposedEvidence):
        location = proposal.evidence.location
        if isinstance(location, SourceLocation) and location.valid():
            for operation, operation_context in (
                (Operation.PROPOSE, proposal.context), (Operation.ADMIT, context),
            ):
                if not isinstance(operation_context, ExecutionContext):
                    reasons.append(f"missing {operation} context")
                    continue
                checked = references.resolve(location, context=operation_context,
                                             authorization=authorization, operation=operation)
                reasons.extend(checked.reasons)
    validation = ValidationResult(validation.target, context, authorization,
                                  ADMISSION_CHECKS,
                                  tuple(reasons), validation.limitations)
    claim = (AdmittedClaim(proposal, validation, proposal_fingerprint(proposal))
             if validation.passed and isinstance(proposal, ClaimProposal) else None)
    return AdmissionDecision(proposal, validation, claim)


@dataclass(frozen=True)
class EffectiveConsumerContract:
    """Already accepted by a trusted test harness, not validated by a producer.

    The fields record that basis; no production Runtime authority is implied.
    This gate implements eligibility only, not comparison or support assessment.
    """
    identity: str
    version: str
    validation_basis: str
    purpose: str
    consumer: ExecutionContext
    required_versions: tuple[SourceVersion, ...]
    allow_unassessed: bool
    require_established_support: bool
    allow_partial_processing: bool

    @property
    def required_claims(self) -> int:
        return len(self.required_versions)


@dataclass(frozen=True)
class ConsumerInputDecision:
    contract: EffectiveConsumerContract
    inputs: tuple[AdmittedClaim, ...]
    validation: ValidationResult

    @property
    def eligible(self) -> bool:
        return self.validation.passed


def check_consumer_inputs(claims: tuple[AdmittedClaim, ...], *,
                          contract: EffectiveConsumerContract,
                          references: SourceReferences,
                          authorization: TestAuthorization | None) -> ConsumerInputDecision:
    reasons: list[str] = []
    limits: list[str] = list(SUPPORT_LIMITS)
    context = contract.consumer
    if (not all(nonempty(item) for item in (
        contract.identity, contract.version, contract.validation_basis, contract.purpose,
    )) or not context.valid() or context.purpose != contract.purpose
            or not isinstance(contract.required_versions, tuple) or not contract.required_versions
            or not all(isinstance(item, SourceVersion) and item.valid()
                       for item in contract.required_versions)
            or any(type(flag) is not bool for flag in (
                contract.allow_unassessed, contract.require_established_support,
                contract.allow_partial_processing,
            ))):
        reasons.append("invalid effective contract/bindings")
    if len(claims) != contract.required_claims:
        reasons.append("required input count unmet; no partial-input substitution")
    seen_identities: set[str] = set()
    seen_versions: set[SourceVersion] = set()
    for claim in claims:
        if not isinstance(claim, AdmittedClaim):
            reasons.append("expected admitted Claim input")
            continue
        proposal = claim.proposal
        validation = validate_proposal(proposal, references=references,
                                       context=context, authorization=authorization)
        reasons.extend(validation.reasons)
        limits.extend(validation.limitations)
        if validation.reasons:
            continue
        if proposal.identity in seen_identities:
            reasons.append("duplicate Claim input")
        seen_identities.add(proposal.identity)
        input_version = proposal.evidence.location.version
        if input_version in seen_versions or input_version not in contract.required_versions:
            reasons.append("incompatible or duplicate required source version")
        seen_versions.add(input_version)
        if not _consistent_admission_record(claim):
            reasons.append("input has no successful Core admission")
            reasons.append("inconsistent original Core admission record")
        resolved = references.resolve(proposal.evidence.location, context=context,
                                      authorization=authorization, operation=Operation.CONSUME)
        reasons.extend(resolved.reasons)
        if len(claims) > 1:
            combined = references.resolve(proposal.evidence.location, context=context,
                                          authorization=authorization, operation=Operation.COMBINE)
            reasons.extend(combined.reasons)
        if not contract.allow_partial_processing and not resolved.complete_processing:
            reasons.append("consumer requires complete processing")
        if (claim.semantic_assessment is not AssessmentStatus.NOT_PERFORMED
                or claim.human_review is not AssessmentStatus.NOT_PERFORMED):
            reasons.append("unsupported assessment/review input; no assessment mechanism implemented")
        # No support-assessment mechanism exists in this increment. Fail closed,
        # even if a caller attempts to attach a simulated/supported status.
        if contract.require_established_support or not contract.allow_unassessed:
            reasons.append("established support unavailable: assessment mechanism not implemented")
    if set(contract.required_versions) != seen_versions:
        reasons.append("required source version bindings unmet")
    validation = ValidationResult(
        contract.identity, context, authorization,
        ("effective input contract", "current reference/use", "support requirement"),
        tuple(reasons), tuple(dict.fromkeys(limits)),
    )
    return ConsumerInputDecision(contract, claims, validation)
