"""Frozen local fixture definitions; selection is part of the immutable mandate."""

from dataclasses import dataclass, replace
from pathlib import Path
import platform
import inspect
from uuid import uuid4

from open_intelligence.analysis import deterministic
from open_intelligence.analysis.contracts import ComponentContract
from open_intelligence.runtime.local_components import DEFAULT, select
from open_intelligence.runtime.compositions import CompositionDefinition, select_composition
from open_intelligence.runtime.local_datasets import (
    DEFAULT_DATASET, PURPOSE, DatasetDefinition, controlled_variant, select_dataset,
)
from open_intelligence.core import admission, foundation
from open_intelligence.core.foundation import (
    Component, ExecutionContext, Grant, Operation, SourceRestrictions,
    TestAuthorization, digest, local_component,
)
from open_intelligence.data import local_sources as sources

PROFILE = "MVP1 first-analysis/v1"
PLAN = "first-analysis-fixed-plan/v1"
CONTRACT_BASIS = "runtime integrated first-analysis-contracts sections 1–7/v1"
EVALUATION_BASIS = ("fixture contract tests only; no inherited real-model verification; "
                    "no inherited Pack/component Evaluation")
REQUIRED = ("preflight", "acquire-a", "extract-a", "admit-a", "acquire-b", "extract-b",
            "admit-b", "compare", "present")
ORIGINALS = tuple(original for original, _ in deterministic.RESPONSES)


@dataclass(frozen=True)
class Limits:
    source_bytes: int = 16 * 1024
    extraction_requests: int = 2
    comparison_requests: int = 1
    retries_per_request: int = 1
    adapter_invocations: int = 6
    seconds: float = 60
    retained_bytes: int = 1024 * 1024
    external_calls: int = 0

    def valid(self) -> bool:
        maxima = ((self.source_bytes, 16 * 1024), (self.extraction_requests, 2),
                  (self.comparison_requests, 1), (self.retries_per_request, 1),
                  (self.adapter_invocations, 6), (self.retained_bytes, 1024 * 1024))
        return (all(type(value) is int and 0 <= value <= maximum for value, maximum in maxima)
                and type(self.seconds) in (int, float) and 0 < self.seconds <= 60
                and type(self.external_calls) is int and self.external_calls == 0)


@dataclass(frozen=True)
class PolicySnapshot:
    """Trusted local harness policy; never sourced from analytical data.

    Presentation/retention are explicit local rights, separate from foundation
    operations. This is not authentication or a production Host policy service.
    """
    authorization: TestAuthorization | None
    restrictions: tuple[SourceRestrictions, ...]
    present_locally: bool
    retain_provenance: bool = True


@dataclass(frozen=True)
class RunDefinition:
    identity: str
    actor: str
    authorization_basis: str
    accepted_profile: str
    design_profile: str
    selected_pack: Component
    components: tuple[Component, ...]
    configuration: tuple[tuple[str, str], ...]
    sources: tuple[sources.SourceRequest, ...]
    limits: Limits
    exploratory_contract: admission.EffectiveConsumerContract
    strict_contract: admission.EffectiveConsumerContract
    selection: str = DEFAULT
    component_contract: ComponentContract | None = None
    composition: CompositionDefinition | None = None
    dataset: DatasetDefinition = select_dataset(DEFAULT_DATASET)
    dataset_root: Path | None = None
    io_reader: Component = sources.COMPONENT
    processing_bytes: int = sources.MAX_SOURCE_BYTES
    python_version: str = platform.python_version()
    architecture_revision: str = "f80d47aab9c70add7e4a47591727de3801293e8a"
    plan: str = PLAN
    same_subject_assumption: bool = True
    prior_run: str | None = None
    change_reason: str | None = None
    scenario: str = "baseline"
    model: str = "not applicable — deterministic fixture adapter"
    prompt: str = "not applicable — deterministic fixture adapter"
    evaluation_basis: str = EVALUATION_BASIS

    @property
    def fingerprint(self) -> str:
        from open_intelligence.runtime.records import encode
        return digest(encode(self))


def processor_configuration(limit: int) -> tuple[tuple[str, str], ...]:
    return (("max_source_bytes", str(sources.MAX_SOURCE_BYTES)),
            ("max_processed_bytes", str(limit)), ("representation", "utf-8-original-bytes"))


def reader_binding(reader) -> Component:
    if reader is sources.read_local:
        return sources.COMPONENT
    return local_component("controlled-local-reader:" + reader.__module__ + "." + reader.__qualname__,
                           inspect.getsourcefile(reader))


def runtime_component() -> Component:
    # The executable Runtime module is separately included in the bound components.
    return local_component("first-analysis-runtime-definition", __file__)


def components(selection: str = DEFAULT, composition: CompositionDefinition | None = None) -> tuple[Component, ...]:
    binding = select(selection)
    from open_intelligence.runtime import runner, records, presentation, local_components, component_output, local_datasets
    from open_intelligence.analysis import contracts
    extra = ()
    if composition is not None:
        from open_intelligence.runtime import compositions
        from open_intelligence.analysis import composition_summary
        extra = (local_component("trusted-composition-definitions", compositions.__file__),)
        if composition.identity == "sequential-review":
            extra += (composition_summary.COMPONENT,)
    return extra + (runtime_component(), runner.COMPONENT,
            local_component("core-foundation", foundation.__file__),
            local_component("first-analysis-records", records.__file__),
            local_component("first-analysis-presentation", presentation.__file__),
            sources.COMPONENT, binding.contract.producer, admission.COMPONENT, binding.pack, binding.contract.consumer,
            local_component("local-analysis-contracts", contracts.__file__),
            local_component("trusted-local-component-mapping", local_components.__file__),
            local_component("runtime-component-output-validation", component_output.__file__),
            local_component("trusted-local-dataset-mapping", local_datasets.__file__))


def define_run(root: Path, *, actor: str, authorization_basis: str,
               selection: str = DEFAULT,
               dataset: str = DEFAULT_DATASET,
               composition: str | None = None,
               requests: tuple[sources.SourceRequest, ...] | None = None,
               reader: sources.ByteReader = sources.read_local,
               limits: Limits = Limits(), processing_bytes: int = sources.MAX_SOURCE_BYTES,
               prior_run: str | None = None,
               change_reason: str | None = None) -> RunDefinition:
    """Accept a concrete definition before execution; the caller is trusted local code.

    Nonbaseline versions are explicit linked controlled tests, never CLI fallbacks.
    Material changes require a fresh identity and prior Run/reason.
    """
    binding = select(selection)
    composed = select_composition(composition) if composition is not None else None
    if composed is not None and selection != DEFAULT:
        raise ValueError("compositions require --pack founding-year (or omit --pack)")
    accepted_dataset = select_dataset(dataset)
    root = root.resolve()
    run_id = "run-" + str(uuid4())
    baseline = accepted_dataset.requests(root)
    actual = baseline if requests is None else requests
    versions = tuple(item.expected_version for item in actual)
    variant = versions != tuple(r.expected_version for r in baseline)
    if variant:
        accepted_dataset = controlled_variant(accepted_dataset, actual)
    context = ExecutionContext(binding.contract.consumer, run_id + "/compare/attempt-1", PURPOSE,
                               binding.contract.consumer_configuration)
    exploratory = admission.EffectiveConsumerContract(
        binding.exploratory_identity, "1", binding.contract_basis, PURPOSE, context, versions,
        True, False, False,
    )
    strict = replace(exploratory, identity=binding.strict_identity,
                     allow_unassessed=False, require_established_support=True)
    return RunDefinition(
        run_id, actor, authorization_basis, composed.profile if composed else binding.profile, binding.design_profile, binding.pack,
        components(selection, composed), binding.configuration, actual, limits, exploratory, strict,
        selection=selection, component_contract=binding.contract, composition=composed,
        plan="controlled-composition/v1" if composed else PLAN,
        dataset=accepted_dataset, dataset_root=root,
        io_reader=reader_binding(reader), processing_bytes=processing_bytes, prior_run=prior_run, change_reason=change_reason,
        scenario="controlled-linked-source-variant" if variant else "baseline",
    )


def local_policy(definition: RunDefinition) -> PolicySnapshot:
    """An explicit grant by the local demo harness, not an inference from source text."""
    binding = select(definition.selection)
    consumers = ()
    if definition.composition is not None and definition.composition.identity == "sequential-review":
        from open_intelligence.analysis import composition_summary
        consumers = ((composition_summary.COMPONENT, binding.pack),)
    grants = frozenset(
        Grant(component, operation, request.expected_version)
        for component, operations in (
            (sources.COMPONENT, (Operation.READ, Operation.PROCESS, Operation.REFERENCE)),
            (binding.contract.producer, (Operation.PROPOSE, Operation.REFERENCE)),
            (admission.COMPONENT, (Operation.ADMIT, Operation.REFERENCE)),
            (binding.contract.consumer, (Operation.CONSUME, Operation.COMBINE, Operation.REFERENCE)),
            (binding.pack, (Operation.REFERENCE,)),
        ) for operation in operations for request in definition.sources
    )
    grants |= frozenset(
        Grant(component, operation, request.expected_version)
        for consumer, pack in consumers
        for component, operations in ((consumer, (Operation.CONSUME, Operation.COMBINE, Operation.REFERENCE)),
                                      (pack, (Operation.REFERENCE,)))
        for operation in operations for request in definition.sources
    )
    return PolicySnapshot(TestAuthorization(definition.actor, definition.authorization_basis,
                                            PURPOSE, grants),
                          tuple(r.restrictions for r in definition.sources), True)


def reselect_dataset(prior: RunDefinition, *, dataset: str, change_reason: str,
                     root: Path | None = None) -> RunDefinition:
    """Material input change: fresh linked definition, no artifacts or authority.

    The caller must separately supply current policy for these exact new inputs.
    There is no persistent history or automatic transfer of earlier results.
    """
    if not change_reason or not change_reason.strip():
        raise ValueError("material dataset change requires an attributable reason")
    return define_run(root if root is not None else prior.dataset_root,
                      actor=prior.actor, authorization_basis=prior.authorization_basis,
                      selection=prior.selection, dataset=dataset,
                      composition=prior.composition.identity if prior.composition else None,
                      limits=prior.limits, processing_bytes=prior.processing_bytes,
                      prior_run=prior.identity, change_reason=change_reason)


def reselect_run(prior: RunDefinition, *, selection: str, change_reason: str) -> RunDefinition:
    """Accept a material component change as a new linked Run, never a Retry.

    No artifacts, assessments or Evaluation outcomes are copied. The prior
    definition and results remain historical objects.
    """
    if not change_reason or not change_reason.strip():
        raise ValueError("material selection change requires an attributable reason")
    if prior.composition is not None:
        raise ValueError("material composition change requires reselect_composition")
    binding = select(selection)
    identity = "run-" + str(uuid4())
    context = ExecutionContext(binding.contract.consumer, identity + "/compare/attempt-1",
                               PURPOSE, binding.contract.consumer_configuration)
    exploratory = replace(prior.exploratory_contract, identity=binding.exploratory_identity,
                          validation_basis=binding.contract_basis, consumer=context)
    strict = replace(prior.strict_contract, identity=binding.strict_identity,
                     validation_basis=binding.contract_basis, consumer=context)
    return replace(prior, identity=identity, prior_run=prior.identity, change_reason=change_reason,
                   selection=selection, selected_pack=binding.pack, component_contract=binding.contract,
                   accepted_profile=binding.profile, design_profile=binding.design_profile,
                   components=components(selection), configuration=binding.configuration,
                   exploratory_contract=exploratory, strict_contract=strict,
                   evaluation_basis=EVALUATION_BASIS)


def reselect_composition(prior: RunDefinition, *, composition: str, change_reason: str) -> RunDefinition:
    """Fresh linked mandate; no prior artifacts, authority or Evaluation copied."""
    if not change_reason or not change_reason.strip():
        raise ValueError("material composition change requires an attributable reason")
    return define_run(prior.dataset_root, actor=prior.actor,
                      authorization_basis=prior.authorization_basis, dataset=prior.dataset.identity,
                      composition=composition, limits=prior.limits,
                      processing_bytes=prior.processing_bytes, prior_run=prior.identity,
                      change_reason=change_reason)
