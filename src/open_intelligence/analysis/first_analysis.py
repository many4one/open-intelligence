"""Executable local GI fixture Pack. No registry, activation or model runtime."""

from dataclasses import dataclass

from open_intelligence.analysis import deterministic
from open_intelligence.core.admission import ConsumerInputDecision
from open_intelligence.core.foundation import Component, ExecutionContext, local_component

PACK = local_component("first-analysis-local-gi-pack", __file__)
COMPARISON_ADAPTER = local_component("founding-year-comparison-fixture-adapter", __file__)
DESIGN_PROFILE = "first-analysis-gi/v1"
CONFIGURATION = (("profile", "first-analysis-deterministic/v1"),
                 ("comparison", "exact-founding-year-fixture/v1"))
COMPARISON_CONFIGURATION = (("contract", "first-analysis-exploratory/v1"),)
LIMITATIONS = (
    "same synthetic subject assumed by the initiating actor; no Entity Resolution",
    "whether both statements describe the same real-world event is unresolved",
    "founding versus incorporation is a hypothesis, not observed Evidence",
    "source reliability, independence and historical accuracy are unknown",
    "semantic assessment not performed; human review not performed",
    "only two exact fixture assertions examined; no general contradiction detection",
    "neither founding year is selected as factually correct",
    "local demonstration only; no publication, export, training or external processing grant",
)


@dataclass(frozen=True)
class Interpretation:
    identity: str
    kind: str
    text: str
    claim_ids: tuple[str, str]
    context: ExecutionContext
    pack: Component
    adapter: Component
    fixture_revision: str
    limitations: tuple[str, ...]
    model: str = "not applicable — deterministic fixture adapter"
    prompt: str = "not applicable — exact-founding-year-fixture/v1"


def extract(*args, **kwargs):
    """Pack entry point; inner producer remains the actual MVP1-02 adapter."""
    return deterministic.propose_founding_year(*args, pack=PACK, **kwargs)


def compare(decision: ConsumerInputDecision, *, context: ExecutionContext) -> Interpretation:
    """A controlled response for this pair, conditional on Runtime eligibility."""
    if (not decision.eligible or context != decision.contract.consumer
            or context.component != COMPARISON_ADAPTER
            or context.configuration != COMPARISON_CONFIGURATION):
        raise ValueError("comparison requires validated exploratory inputs and bindings")
    claims = decision.inputs
    if (len(claims) != 2 or tuple(c.proposal.value for c in claims) != ("1998", "2001")
            or any(c.proposal.subject != "Example Company"
                   or c.proposal.predicate != "founded-in-year"
                   or c.proposal.production.adapter != deterministic.COMPONENT
                   or c.proposal.production.fixture_revision != deterministic.FIXTURE_REVISION
                   for c in claims)):
        raise ValueError("unsupported comparison fixture; no general conflict inference")
    return Interpretation(
        context.operation_id + "/interpretation", "potential-contradiction",
        "The fixture assertions state 1998 and 2001. This is a potential contradiction "
        "if the assumed same subject and the word 'founded' refer to the same event. "
        "Whether both statements describe the same real-world event remains uncertain. "
        "Neither year is determined to be factually correct.",
        tuple(c.proposal.identity for c in claims), context, PACK, COMPARISON_ADAPTER,
        "exact-founding-year-fixture/v1", LIMITATIONS,
    )
