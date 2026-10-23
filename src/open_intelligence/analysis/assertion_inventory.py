"""Bounded-fixture assertion inventory: repeat admitted assertions, infer nothing.

Reuses the founding-year proposal adapter honestly. This Pack adds no Evidence,
support assessment, independence claim or conflict/consistency conclusion.
"""

from open_intelligence.analysis import deterministic
from open_intelligence.analysis.contracts import Interpretation
from open_intelligence.core.admission import ConsumerInputDecision
from open_intelligence.core.foundation import ExecutionContext, local_component

PACK = local_component("assertion-inventory-local-pack", __file__)
COMPARISON_ADAPTER = local_component("assertion-inventory-fixture-adapter", __file__)
DESIGN_PROFILE = "assertion-inventory/v1"
CONFIGURATION = (("profile", "assertion-inventory-deterministic/v1"),)
COMPARISON_CONFIGURATION = (("contract", "assertion-inventory-exploratory/v1"),)
LIMITATIONS = (
    "inventory of two admitted fixture assertions only; no conflict or consistency inference",
    "shared bounded-grammar founding-year producer; no new or independent Evidence",
    "same synthetic subject assumed; no Entity Resolution",
    "source reliability, independence and historical accuracy unknown",
    "semantic assessment not performed; human review not performed",
    "neither assertion is established as factually correct",
    "local demonstration only; no publication, export, training or external processing grant",
)


def extract(*args, **kwargs):
    return deterministic.propose_founding_year(*args, pack=PACK, **kwargs)


def compare(decision: ConsumerInputDecision, *, context: ExecutionContext) -> Interpretation:
    if (not decision.eligible or context != decision.contract.consumer
            or context.component != COMPARISON_ADAPTER
            or context.configuration != COMPARISON_CONFIGURATION):
        raise ValueError("inventory requires validated exploratory inputs and bindings")
    return Interpretation(
        context.operation_id + "/interpretation", "assertion-inventory",
        "Supplied assertions (semantic support unassessed): "
        + " | ".join(c.proposal.assertion for c in decision.inputs)
        + " No conflict, consistency or factual correctness conclusion is made.",
        tuple(c.proposal.identity for c in decision.inputs), context, PACK, COMPARISON_ADAPTER,
        "assertion-inventory/v1", LIMITATIONS,
        prompt="not applicable — assertion-inventory/v1",
    )
