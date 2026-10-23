"""Two reviewed immutable plans, not a workflow language or extension API."""

from dataclasses import dataclass
from pathlib import Path
import re
from types import MappingProxyType

from open_intelligence.analysis import composition_summary as summary
from open_intelligence.analysis.contracts import INTERFACE, ComponentContract
from open_intelligence.core import admission
from open_intelligence.core.foundation import Component, local_component
from open_intelligence.data import local_sources as sources
from open_intelligence.runtime.local_components import select
from open_intelligence.runtime.local_datasets import LOCAL_DATASETS

BASIS = "MVP1-06 bounded composition contracts/v1"
PLAN = "controlled-composition/v1"
SUMMARY_CONTRACT = ComponentContract(
    INTERFACE, select("founding-year").contract.producer, summary.COMPONENT,
    select("founding-year").contract.producer_configuration, summary.CONFIGURATION,
    select("founding-year").contract.proposal_revision,
    "attributed-interpretation-summary/v1", "attributed-summary",
)


@dataclass(frozen=True)
class Dependency:
    step: str
    contract: str


@dataclass(frozen=True)
class CompositionStep:
    identity: str
    component: Component
    pack: Component | None
    configuration: tuple[tuple[str, str], ...]
    required: tuple[Dependency, ...]
    output_contract: str


@dataclass(frozen=True)
class CompositionDefinition:
    identity: str
    version: str
    profile: str
    datasets: tuple[tuple[str, str], ...]
    interface: str
    steps: tuple[CompositionStep, ...]
    constraints: tuple[tuple[str, str], ...]
    contract_basis: str = BASIS


def order(definition: CompositionDefinition) -> tuple[str, ...]:
    """Small stable Kahn traversal. Validate the entire graph before any work."""
    if (type(definition) is not CompositionDefinition or type(definition.steps) is not tuple
            or not 1 <= len(definition.steps) <= 12
            or any(type(s) is not CompositionStep for s in definition.steps)):
        raise ValueError("composition requires 1–12 immutable steps")
    steps = definition.steps
    ids = tuple(s.identity for s in steps)
    if any(not isinstance(i, str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,31}", i) for i in ids):
        raise ValueError("invalid composition step identifier")
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate composition step identifier")
    by_id = {s.identity: s for s in steps}
    for s in steps:
        if (type(s.required) is not tuple or any(type(d) is not Dependency for d in s.required)
                or len({d.step for d in s.required}) != len(s.required)):
            raise ValueError("invalid or duplicate required dependency")
        for d in s.required:
            if d.step not in by_id:
                raise ValueError("missing required dependency reference")
            if d.contract != by_id[d.step].output_contract:
                raise ValueError("incompatible dependency input/output contract")
    ordered = []
    while len(ordered) < len(steps):
        eligible = next((s for s in steps if s.identity not in ordered
                         and all(d.step in ordered for d in s.required)), None)
        if eligible is None:
            raise ValueError("composition dependency cycle")
        ordered.append(eligible.identity)
    return tuple(ordered)


def _definition(key, branches):
    # Only reviewed code builds these records. No code locations or authority in data.
    founding = select("founding-year")

    def step(name, component, pack, config, required, output):
        return CompositionStep(name, component, pack, config,
                               tuple(Dependency(*d) for d in required), output)
    runtime = local_component("first-analysis-runtime", str(Path(__file__).with_name("runner.py")))
    steps = [step("preflight", runtime, None, (("contract", PLAN),), (), "validated-run/v1")]
    for letter in "ab":
        steps.extend((
            step("acquire-" + letter, sources.COMPONENT, None,
                 (("max_source_bytes", str(sources.MAX_SOURCE_BYTES)), ("representation", "utf-8-original-bytes")),
                 (("preflight", "validated-run/v1"),), "complete-original/v1"),
            step("extract-" + letter, founding.contract.producer, founding.pack,
                 founding.contract.producer_configuration,
                 (("acquire-" + letter, "complete-original/v1"),), "validated-proposal/v1"),
            step("admit-" + letter, admission.COMPONENT, None, admission.ADMISSION_CONFIGURATION,
                 (("extract-" + letter, "validated-proposal/v1"),), "admitted-claim/v1"),
        ))
    claims = (("admit-a", "admitted-claim/v1"), ("admit-b", "admitted-claim/v1"))
    steps.append(step("compare", founding.contract.consumer, founding.pack,
                      founding.contract.consumer_configuration, claims, "founding-interpretation/v1"))
    if branches:
        # Breadth-first declaration makes the two independent source branches visible.
        rank = ("preflight", "acquire-a", "acquire-b", "extract-a", "extract-b", "admit-a", "admit-b", "compare")
        steps.sort(key=lambda s: rank.index(s.identity))
    else:
        steps.append(step("summarize", summary.COMPONENT, summary.PACK, summary.CONFIGURATION,
                          (("compare", "founding-interpretation/v1"),), "attributed-summary/v1"))
    # This reporting step explicitly permits partial work; it is not analytical fan-in.
    steps.append(step("present", runtime, None, (("contract", PLAN),), (("preflight", "validated-run/v1"),),
                      "permitted-partial-presentation/v1"))
    return CompositionDefinition(key, "1", "MVP1 " + key + "/v1",
        tuple((d.identity, d.version) for d in LOCAL_DATASETS.values()), INTERFACE, tuple(steps),
        (("execution", "serial"), ("max_seconds", "60"), ("max_adapter_invocations", "6"),
         ("max_source_bytes", "16384"), ("max_extraction_requests", "2"),
         ("max_consumer_requests", "1"), ("max_retries_per_request", "1"),
         ("max_component_output_bytes", "16384"),
         ("max_retained_bytes", "1048576"), ("external_calls", "0"),
         ("partial_analytical_inputs", "forbidden"), ("resources", "one shared Run budget")))


COMPOSITIONS = MappingProxyType({
    key: _definition(key, branches) for key, branches in
    (("sequential-review", False), ("branched-review", True))
})


def select_composition(key: str) -> CompositionDefinition:
    if not isinstance(key, str) or key not in COMPOSITIONS:
        raise ValueError("unknown composition; choose sequential-review or branched-review")
    return COMPOSITIONS[key]
