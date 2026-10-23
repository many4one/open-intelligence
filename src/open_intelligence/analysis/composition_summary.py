"""Deterministic local summary of attributed interpretations; no new evidence."""

from open_intelligence.analysis.contracts import Interpretation
from open_intelligence.analysis.first_analysis import PACK
from open_intelligence.core.admission import ConsumerInputDecision
from open_intelligence.core.foundation import ExecutionContext, local_component

COMPONENT = local_component("bounded-composition-summary", __file__)
CONFIGURATION = (("contract", "attributed-interpretation-summary/v1"),)
LIMITATIONS = (
    "summary repeats attributed interpretations; no new Evidence or independent assessment",
    "composition implies no improved quality, established support, Evaluation success or truth",
)


def summarize(inputs: tuple[Interpretation, ...], decision: ConsumerInputDecision, *,
              context: ExecutionContext) -> Interpretation:
    if (not decision.eligible or context != decision.contract.consumer
            or context.component != COMPONENT or context.configuration != CONFIGURATION
            or not inputs or any(type(i) is not Interpretation for i in inputs)
            or any(i.claim_ids != tuple(c.proposal.identity for c in decision.inputs) for i in inputs)):
        raise ValueError("summary requires validated complete attributed inputs")
    limitations = tuple(dict.fromkeys(LIMITATIONS + tuple(s for i in inputs for s in i.limitations)))
    return Interpretation(
        context.operation_id + "/interpretation", "attributed-summary",
        "\n".join(f"{i.pack.identity}@{i.pack.version} ({i.kind}): {i.text}" for i in inputs),
        tuple(c.proposal.identity for c in decision.inputs), context, PACK, COMPONENT,
        "attributed-interpretation-summary/v1", limitations,
    )
