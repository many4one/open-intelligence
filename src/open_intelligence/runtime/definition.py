"""Concrete frozen definitions for one fixture profile, not universal contracts."""

from dataclasses import dataclass, replace
from pathlib import Path
import platform
import inspect
from uuid import uuid4

from open_intelligence.analysis import deterministic, first_analysis as pack
from open_intelligence.core import admission, foundation
from open_intelligence.core.foundation import (
    Component, ExecutionContext, Grant, Operation, SourceIdentity, SourceRestrictions,
    SourceVersion, TestAuthorization, digest, local_component,
)
from open_intelligence.data import local_sources as sources

PROFILE = "MVP1 first-analysis/v1"
PURPOSE = "first-analysis-local-demonstration"
PLAN = "first-analysis-fixed-plan/v1"
CONTRACT_BASIS = "runtime integrated first-analysis-contracts sections 1–7/v1"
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
    io_reader: Component = sources.COMPONENT
    processing_bytes: int = sources.MAX_SOURCE_BYTES
    python_version: str = platform.python_version()
    architecture_revision: str = "16af442dc8b59d41e7405939baf96c7caf93e0ea"
    plan: str = PLAN
    same_subject_assumption: bool = True
    prior_run: str | None = None
    change_reason: str | None = None
    scenario: str = "baseline"
    model: str = "not applicable — deterministic fixture adapter"
    prompt: str = "not applicable — deterministic fixture adapter"
    evaluation_basis: str = "fixture contract tests only; no inherited real-model verification"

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


def components() -> tuple[Component, ...]:
    from open_intelligence.runtime import runner, records, presentation
    return (runtime_component(), runner.COMPONENT,
            local_component("core-foundation", foundation.__file__),
            local_component("first-analysis-records", records.__file__),
            local_component("first-analysis-presentation", presentation.__file__),
            sources.COMPONENT, deterministic.COMPONENT, admission.COMPONENT, pack.PACK, pack.COMPARISON_ADAPTER)


def define_run(root: Path, *, actor: str, authorization_basis: str,
               requests: tuple[sources.SourceRequest, ...] | None = None,
               reader: sources.ByteReader = sources.read_local,
               limits: Limits = Limits(), processing_bytes: int = sources.MAX_SOURCE_BYTES,
               prior_run: str | None = None,
               change_reason: str | None = None) -> RunDefinition:
    """Accept a concrete definition before execution; the caller is trusted local code.

    Nonbaseline versions are explicit linked controlled tests, never CLI fallbacks.
    Material changes require a fresh identity and prior Run/reason.
    """
    run_id = "run-" + str(uuid4())
    baseline = tuple(sources.SourceRequest(
        (root / "fixtures/mvp1/first-analysis" / f"source-{letter}.txt").resolve(),
        SourceVersion(SourceIdentity(f"source-{letter}/v1"), digest(original), len(original)),
        SourceRestrictions(PURPOSE, frozenset(Operation)),
    ) for letter, original in zip("ab", ORIGINALS))
    actual = baseline if requests is None else requests
    versions = tuple(item.expected_version for item in actual)
    context = ExecutionContext(pack.COMPARISON_ADAPTER, run_id + "/compare/attempt-1", PURPOSE,
                               pack.COMPARISON_CONFIGURATION)
    exploratory = admission.EffectiveConsumerContract(
        "first-analysis-exploratory", "1", CONTRACT_BASIS, PURPOSE, context, versions,
        True, False, False,
    )
    strict = replace(exploratory, identity="first-analysis-established-support",
                     allow_unassessed=False, require_established_support=True)
    return RunDefinition(
        run_id, actor, authorization_basis, PROFILE, pack.DESIGN_PROFILE, pack.PACK,
        components(), pack.CONFIGURATION, actual, limits, exploratory, strict,
        io_reader=reader_binding(reader), processing_bytes=processing_bytes, prior_run=prior_run, change_reason=change_reason,
        scenario="baseline" if versions == tuple(r.expected_version for r in baseline)
        else "controlled-linked-source-variant",
    )


def local_policy(definition: RunDefinition) -> PolicySnapshot:
    """An explicit grant by the local demo harness, not an inference from source text."""
    grants = frozenset(
        Grant(component, operation, request.expected_version)
        for component, operations in (
            (sources.COMPONENT, (Operation.READ, Operation.PROCESS, Operation.REFERENCE)),
            (deterministic.COMPONENT, (Operation.PROPOSE, Operation.REFERENCE)),
            (admission.COMPONENT, (Operation.ADMIT, Operation.REFERENCE)),
            (pack.COMPARISON_ADAPTER, (Operation.CONSUME, Operation.COMBINE, Operation.REFERENCE)),
            (pack.PACK, (Operation.REFERENCE,)),
        ) for operation in operations for request in definition.sources
    )
    return PolicySnapshot(TestAuthorization(definition.actor, definition.authorization_basis,
                                            PURPOSE, grants),
                          tuple(r.restrictions for r in definition.sources), True)
