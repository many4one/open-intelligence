"""Runtime output checks independent of producer-reported validation success."""

from open_intelligence.analysis.contracts import Interpretation, ProposalResult
from open_intelligence.core import admission
from open_intelligence.core.foundation import ClaimProposal, TestProduction, nonempty
from open_intelligence.runtime.records import encode

# Bounds for this exact local profile; components cannot raise them.
MAX_OUTPUT_BYTES = 16 * 1024


def proposal_errors(result, *, binding, context, authorization, processing, references):
    if type(result) is not ProposalResult:
        return ("invalid local proposal result type",)
    if (result.context != context or result.authorization != authorization
            or result.input_processing != processing
            or not isinstance(result.limitations, tuple)
            or not all(nonempty(s) for s in result.limitations)):
        return ("invalid actual proposal execution/input attribution",)
    proposal = result.proposal
    if proposal is not None:
        if type(proposal) is not ClaimProposal or type(proposal.production) is not TestProduction:
            return ("invalid local proposal structure",)
        if proposal.production.pack != binding.pack:
            return ("actual proposal Pack attribution differs from selected executable",)
        if (proposal.context != context or proposal.authorization != authorization
                or proposal.production.adapter != binding.contract.producer
                or proposal.production.fixture_revision != binding.contract.proposal_revision
                or proposal.processing_operation_id != processing.context.operation_id):
            return ("proposal differs from selected producer/version/configuration or actual input",)
        checked = admission.validate_proposal(proposal, references=references,
                                             context=context, authorization=authorization)
        if not checked.passed:
            return checked.reasons
    # Never retain arbitrary producer objects in the mandatory journal.
    if result.validation is not None and type(result.validation) is not admission.ValidationResult:
        return ("invalid producer validation record",)
    if len(encode(result)) > MAX_OUTPUT_BYTES:
        return ("component output exceeds fixed retained-data output bound",)
    return ()


def interpretation_errors(result, *, binding, context, decision):
    if type(result) is not Interpretation:
        return ("invalid local interpretation result type",)
    if (not nonempty(result.identity) or not nonempty(result.text)
            or result.context != context or result.pack != binding.pack
            or result.adapter != binding.contract.consumer
            or result.fixture_revision != binding.contract.interpretation_revision
            or result.kind not in (binding.contract.interpretation_kind,
                                   *binding.contract.additional_interpretation_kinds)
            or result.claim_ids != tuple(c.proposal.identity for c in decision.inputs)
            or not isinstance(result.limitations, tuple)
            or not all(nonempty(s) for s in result.limitations)
            or not set(binding.limitations) <= set(result.limitations)
            or result.model != "not applicable — deterministic fixture adapter"
            or not isinstance(result.prompt, str) or not result.prompt.startswith("not applicable — ")):
        return ("invalid interpretation attribution, references, output contract or limitations",)
    if len(encode(result)) > MAX_OUTPUT_BYTES:
        return ("component output exceeds fixed retained-data output bound",)
    return ()
