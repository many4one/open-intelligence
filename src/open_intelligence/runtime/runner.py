"""Reusable bounded fixture orchestration. No plugin loader or extensible scheduler."""

from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
import signal
import platform
import sys
from threading import current_thread, main_thread
import time
from typing import Callable

from open_intelligence.analysis.contracts import ProposalResult
from open_intelligence.analysis import composition_summary
from open_intelligence.runtime.compositions import (
    BASIS, PLAN as COMPOSITION_PLAN, SUMMARY_CONTRACT, order, select_composition,
)
from open_intelligence.runtime.local_components import select
from open_intelligence.runtime.local_datasets import DatasetDefinition, controlled_variant, select_dataset
from open_intelligence.runtime.component_output import proposal_errors, interpretation_errors
from open_intelligence.core import admission
from open_intelligence.core.foundation import (
    Component, ExecutionContext, Operation, SourceRestrictions, SourceVersion,
    TestAuthorization, digest, local_component, nonempty,
)
from open_intelligence.data import local_sources as sources
from open_intelligence.runtime.definition import (
    EVALUATION_BASIS, PLAN, PURPOSE, REQUIRED, Limits, PolicySnapshot,
    RunDefinition, components, processor_configuration, reader_binding,
)
from open_intelligence.runtime.records import (
    Artifact, Attempt, Outcome, PolicyRecord, RunResult, Step, Usage, encode, value,
)

COMPONENT = local_component("first-analysis-runtime", __file__)
# Conservative pre-work reservation for fixed-size fixture outputs + mandatory history.
WORK_RESERVE = 192 * 1024
FINAL_RESERVE = 64 * 1024
_STARTED_RUNS: set[str] = set()  # one execution per accepted identity in this local process


class RetryableError(Exception):
    """A transient failure of unchanged local adapter work, never revised analysis."""


@dataclass(frozen=True)
class PreflightRefusal(Exception):
    run_id: str
    actor: str
    authorization_basis: str
    timestamp: str
    reasons: tuple[str, ...]
    outcome: Outcome = Outcome.FAILED
    analytical_execution_started: bool = False


class Stop(Exception):
    def __init__(self, outcome: Outcome, reason: str):
        self.outcome, self.reason = outcome, reason


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def _deadline_available() -> bool:
    """Exclusive process-global signal ownership, checked again at acquisition."""
    if (current_thread() is not main_thread() or any(not hasattr(signal, name) for name in
            ("setitimer", "getitimer", "pthread_sigmask", "sigpending", "sigwait"))):
        return False
    try:
        return (not any(signal.getitimer(signal.ITIMER_REAL))
                and not signal.sigpending().intersection({signal.SIGALRM, signal.SIGINT})
                and not signal.pthread_sigmask(signal.SIG_BLOCK, set()).intersection(
                    {signal.SIGALRM, signal.SIGINT})
                and all(callable(handler) or handler in (signal.SIG_DFL, signal.SIG_IGN)
                        for handler in (signal.getsignal(signal.SIGALRM), signal.getsignal(signal.SIGINT))))
    except (OSError, ValueError):
        return False


@contextmanager
def deadline(seconds: float):
    """Own an idle ITIMER_REAL only; never suspend a caller's active timer."""
    if not _deadline_available():
        raise Stop(Outcome.FAILED, "exclusive local wall-clock enforcement unavailable")
    try:
        previous_mask = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGALRM, signal.SIGINT})
    except (OSError, ValueError) as error:
        raise Stop(Outcome.FAILED, "local deadline setup failed") from error
    try:
        # Preflight and entry are separate: an intervening timer/pending signal
        # belongs to the caller and must not be relabeled as this Run's timeout.
        try:
            occupied = (any(signal.getitimer(signal.ITIMER_REAL))
                        or signal.sigpending().intersection({signal.SIGALRM, signal.SIGINT}))
            previous = signal.getsignal(signal.SIGALRM)
            previous_interrupt = signal.getsignal(signal.SIGINT)
        except (OSError, ValueError) as error:
            raise Stop(Outcome.FAILED, "local deadline setup failed") from error
        if occupied:
            raise Stop(Outcome.FAILED, "exclusive local wall-clock enforcement unavailable")
        previous_timer = (0.0, 0.0)
        timer_changed = False

        def expired(signum, frame):
            raise Stop(Outcome.BUDGET_EXHAUSTED, "Run wall-clock timeout")

        def interrupted(signum, frame):
            raise Stop(Outcome.CANCELLED, "local interrupt cancellation requested")

        try:
            try:
                signal.signal(signal.SIGALRM, expired)
                signal.signal(signal.SIGINT, interrupted)
                # Cleanup also covers an arming call that fails after mutation.
                timer_changed = True
                previous_timer = signal.setitimer(signal.ITIMER_REAL, seconds)
                if any(previous_timer):
                    # A cooperative caller raced the idle check. Restore BOTH
                    # returned fields during rollback; never execute this body.
                    raise Stop(Outcome.FAILED, "exclusive local wall-clock enforcement unavailable")
            except (OSError, ValueError) as error:
                raise Stop(Outcome.FAILED, "local deadline setup failed") from error
            signal.pthread_sigmask(signal.SIG_SETMASK, previous_mask)
            yield
        finally:
            unwinding = sys.exc_info()[0] is not None
            pending_stop = None
            with record_completion():
                try:
                    if timer_changed:
                        try:
                            signal.setitimer(signal.ITIMER_REAL, 0)
                        except OSError:
                            # alarm(0) cancels the same Linux real-time timer.
                            # Still report the failed cleanup call, after rollback.
                            signal.alarm(0)
                            pending_stop = Stop(Outcome.FAILED, "local deadline cleanup failed")
                        if not any(previous_timer):
                            for signum, outcome, reason in (
                                (signal.SIGALRM, Outcome.BUDGET_EXHAUSTED, "Run wall-clock timeout"),
                                (signal.SIGINT, Outcome.CANCELLED, "local interrupt cancellation requested"),
                            ):
                                if signum in signal.sigpending():
                                    # Do not deliver a queued Run-owned signal to
                                    # a restored caller handler (possibly SIG_DFL).
                                    signal.sigwait({signum})
                                    if pending_stop is None:
                                        pending_stop = Stop(outcome, reason)
                finally:
                    try:
                        signal.signal(signal.SIGALRM, previous)
                    finally:
                        try:
                            signal.signal(signal.SIGINT, previous_interrupt)
                        finally:
                            if timer_changed and any(previous_timer):
                                signal.setitimer(signal.ITIMER_REAL, *previous_timer)
            # Preserve an already raised cancellation, timeout or body exception.
            if pending_stop is not None and not unwinding:
                raise pending_stop
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, previous_mask)


@contextmanager
def record_completion():
    previous = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGALRM, signal.SIGINT})
    try:
        yield
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, previous)


def preflight(definition: RunDefinition, policy: PolicySnapshot) -> tuple[str, ...]:
    """Runtime integrates exact specifications, bindings, grants and fixed contracts."""
    d, reasons = definition, []
    try:
        binding = select(d.selection)
    except ValueError:
        return ("unknown trusted local analysis selection",)
    if d.composition is not None:
        try:
            order(d.composition)
            accepted_composition = select_composition(d.composition.identity)
        except (ValueError, AttributeError, TypeError) as error:
            return ("invalid composition graph: " + str(error),)
        if (d.composition != accepted_composition or d.selection != "founding-year"
                or not isinstance(d.dataset, DatasetDefinition)
                or (d.dataset.identity, d.dataset.version) not in accepted_composition.datasets
                or (d.composition.identity == "sequential-review"
                    and composition_summary.COMPONENT != local_component(
                        composition_summary.COMPONENT.identity, composition_summary.__file__))):
            reasons.append("incompatible trusted composition/dataset/executable binding")
    if d.component_contract != binding.contract or not binding.intact():
        reasons.append("incompatible local component contract or installed executable binding")
    if not isinstance(d.limits, Limits):
        return ("invalid fixture resource limits",)
    if (not isinstance(d.sources, tuple) or len(d.sources) != 2
            or any(not isinstance(r, sources.SourceRequest)
                   or not isinstance(r.path, Path)
                   or not isinstance(r.expected_version, SourceVersion)
                   or not isinstance(r.restrictions, SourceRestrictions)
                   or not isinstance(r.restrictions.allowed_operations, frozenset) for r in d.sources)):
        return ("invalid exact local source version/location binding; exactly two are required",)
    if not isinstance(d.dataset, DatasetDefinition) or not isinstance(d.dataset_root, Path):
        return ("missing trusted dataset definition/location binding",)
    try:
        accepted_dataset = select_dataset(d.dataset.identity)
    except ValueError:
        return ("unknown trusted local dataset selection",)
    expected_dataset = accepted_dataset
    if d.scenario == "controlled-linked-source-variant":
        expected_dataset = controlled_variant(accepted_dataset, d.sources)
        if not nonempty(d.prior_run) or not nonempty(d.change_reason):
            reasons.append("material source variant requires an explicit new linked controlled Run")
    elif d.scenario != "baseline":
        reasons.append("unknown dataset scenario")
    if (d.dataset != expected_dataset or not d.dataset_root.is_absolute()
            or d.dataset.producer != binding.contract.producer
            or d.dataset.producer_contract != binding.contract.interface
            or d.dataset.producer_configuration != binding.contract.producer_configuration
            or d.dataset.purpose != PURPOSE
            or d.dataset.representation != "utf-8-original-bytes"):
        reasons.append("incompatible trusted dataset/version/producer binding")
    expected_requests = expected_dataset.requests(d.dataset_root)
    if (not isinstance(policy, PolicySnapshot) or not isinstance(policy.restrictions, tuple)
            or len(policy.restrictions) != 2
            or any(not isinstance(r, SourceRestrictions)
                   or not isinstance(r.allowed_operations, frozenset) for r in policy.restrictions)
            or not isinstance(policy.authorization, TestAuthorization)
            or not isinstance(policy.authorization.grants, frozenset)):
        return ("missing or invalid trusted local authority/restrictions",)
    if (not nonempty(d.identity) or not nonempty(d.actor) or not nonempty(d.authorization_basis)
            or d.accepted_profile != (d.composition.profile if d.composition else binding.profile)
            or d.design_profile != binding.design_profile
            or d.selected_pack != binding.pack or d.components != components(d.selection, d.composition)
            or d.configuration != binding.configuration or d.plan != (COMPOSITION_PLAN if d.composition else PLAN)
            or d.python_version != platform.python_version()
            or d.same_subject_assumption is not True
            or d.model != "not applicable — deterministic fixture adapter"
            or d.prompt != "not applicable — deterministic fixture adapter"
            or d.evaluation_basis != EVALUATION_BASIS):
        reasons.append("incomplete or incompatible immutable mandate/executable bindings")
    if not isinstance(d.io_reader, Component) or not d.io_reader.valid():
        reasons.append("missing actual local IO component binding")
    if not d.limits.valid():
        reasons.append("invalid or unenforceable fixture resource limits")
    if not _deadline_available():
        reasons.append("exclusive local wall-clock enforcement unavailable")
    if len(d.sources) != 2 or len(policy.restrictions) != 2:
        reasons.append("exactly two required source bindings/restrictions are required")
    else:
        for index, request in enumerate(d.sources):
            v = request.expected_version
            expected_request = expected_requests[index]
            if (not v.valid() or v != expected_request.expected_version
                    or v.source != accepted_dataset.sources[index].version.source
                    or request.path != expected_request.path
                    or request.restrictions.purpose != expected_request.restrictions.purpose
                    or not request.restrictions.allowed_operations <= expected_request.restrictions.allowed_operations):
                reasons.append("invalid exact local source version/location binding")
            if v.byte_length > d.limits.source_bytes:
                reasons.append("required source exceeds accepted source-size budget")
            for component, operations in (
                (sources.COMPONENT, (Operation.READ, Operation.PROCESS)),
                (binding.contract.producer, (Operation.PROPOSE, Operation.REFERENCE)),
                (admission.COMPONENT, (Operation.ADMIT, Operation.REFERENCE)),
                (binding.contract.consumer, (Operation.CONSUME, Operation.COMBINE, Operation.REFERENCE)),
                (binding.pack, (Operation.REFERENCE,)),
            ):
                ctx = ExecutionContext(component, d.identity + "/preflight", PURPOSE,
                                       (("contract", PLAN),))
                for operation in operations:
                    if (policy.authorization is None
                            or not policy.authorization.permits(ctx, operation, v)
                            or not policy.restrictions[index].permits(PURPOSE, operation)
                            or not request.restrictions.permits(PURPOSE, operation)):
                        reasons.append("current local authority/restriction does not permit required work")
    if d.composition is not None and d.composition.identity == "sequential-review":
        ctx = ExecutionContext(composition_summary.COMPONENT, d.identity + "/preflight", PURPOSE,
                               composition_summary.CONFIGURATION)
        for index, request in enumerate(d.sources):
            for op in (Operation.REFERENCE, Operation.CONSUME, Operation.COMBINE):
                if (not policy.authorization.permits(ctx, op, request.expected_version)
                        or not policy.restrictions[index].permits(PURPOSE, op)
                        or not request.restrictions.permits(PURPOSE, op)):
                    reasons.append("current authority/restriction does not permit composed consumer")
    auth = policy.authorization
    if (auth is None or auth.actor != d.actor or auth.basis != d.authorization_basis
            or auth.purpose != PURPOSE or not policy.retain_provenance
            or not policy.present_locally):
        reasons.append("initiating authority, lawful Provenance retention or local presentation unavailable")
    versions = tuple(r.expected_version for r in d.sources)
    expected_context = ExecutionContext(binding.contract.consumer, d.identity + "/compare/attempt-1", PURPOSE,
                                        binding.contract.consumer_configuration)
    expected = admission.EffectiveConsumerContract(
        binding.exploratory_identity, "1", binding.contract_basis, PURPOSE, expected_context,
        versions, True, False, False,
    )
    strict = replace(expected, identity=binding.strict_identity,
                     allow_unassessed=False, require_established_support=True)
    if d.exploratory_contract != expected or d.strict_contract != strict:
        reasons.append("invalid or incompatible effective consumer contract")
    if bool(d.prior_run) != bool(d.change_reason) or d.prior_run == d.identity:
        reasons.append("invalid linked Run/change reason")
    return tuple(dict.fromkeys(reasons))


@dataclass(frozen=True)
class WorkOutput:
    content: object
    status: str = "SUCCESS"
    reason: str = ""


def run(definition: RunDefinition, *, policy_provider: Callable[[str], PolicySnapshot],
        cancelled: Callable[[], bool] = lambda: False,
        clock: Callable[[], float] = time.monotonic,
        reader: sources.ByteReader = sources.read_local) -> RunResult:
    """Run only the bound Pack. IO/clock/policy injection is trusted local testing.

    No caller-supplied analytical function or producer claim grants permission.
    Optional diagnostics are not used to store any mandatory records.
    """
    d = definition
    from open_intelligence.runtime.lei_profile import LEIRunDefinition, LEIExecution
    from open_intelligence.runtime.sec_profile import SECRunDefinition, SECExecution
    lei = (LEIExecution(d) if type(d) is LEIRunDefinition else
           SECExecution(d) if type(d) is SECRunDefinition else None)
    processed_bytes = d.processing_bytes
    initial_policy = policy_provider("preflight")
    problems = lei.preflight(initial_policy) if lei else preflight(d, initial_policy)
    if lei and not _deadline_available():
        problems += ("exclusive local wall-clock enforcement unavailable",)
    if reader_binding(reader) != d.io_reader:
        problems += ("actual reader differs from accepted implementation binding",)
    processing_ceiling = lei.d.xml_limits.input_bytes if lei else sources.MAX_SOURCE_BYTES
    if type(processed_bytes) is not int or not 0 <= processed_bytes <= processing_ceiling:
        problems += ("invalid local processing extent",)
    # The processing extent is operational coverage, not an alternative analytical task.
    # It is always retained in the actual processor configuration/Attempt.
    if (isinstance(d.limits, Limits) and type(d.limits.retained_bytes) is int
            and d.limits.retained_bytes < 2 * FINAL_RESERVE):
        problems += ("insufficient budget for mandatory Run record reservation",)
    if (not problems and len(encode((d, value(initial_policy.authorization, full_authority=True),
                                    initial_policy.restrictions))) + FINAL_RESERVE > d.limits.retained_bytes):
        problems += ("mandatory initial definition/authority cannot fit retained-data budget",)
    if d.identity in _STARTED_RUNS:
        problems += ("Run identity already executed; rerun requires a new linked definition",)
    if problems:
        # No analytical Run has started. This is an attributable caller-owned control
        # refusal, not retained analytical output secretly exempted from a Run budget.
        raise PreflightRefusal(d.identity, d.actor, d.authorization_basis, timestamp(), problems)

    binding = lei.binding if lei else select(d.selection)
    required = lei.required if lei else order(d.composition) if d.composition else REQUIRED
    specifications = lei.specifications if lei else {s.identity: s for s in d.composition.steps} if d.composition else {}
    step_basis = lei.binding.contract_basis if lei else BASIS if specifications else binding.contract_basis
    seconds = lei.seconds if lei else d.limits.seconds
    limitations = tuple(dict.fromkeys(binding.limitations + (
        composition_summary.LIMITATIONS if "summarize" in required else ())))

    def dependencies(work):
        return tuple(d.identity + "/" + dep.step for dep in specifications[work].required) if specifications else ()

    def consumer_binding(work):
        if work == "summarize":
            return replace(binding, contract=SUMMARY_CONTRACT, limitations=composition_summary.LIMITATIONS)
        return binding

    _STARTED_RUNS.add(d.identity)
    started, start_clock = timestamp(), clock()
    steps, artifacts, violations = [], [], []
    policies = [PolicyRecord("preflight", started,
                             value(initial_policy.authorization, full_authority=True),
                             initial_policy.restrictions, initial_policy.present_locally,
                             initial_policy.retain_provenance)]
    counters = dict(input_sources=0, input_bytes=0, extraction_requests=0,
                    comparison_requests=0, adapter_invocations=0, retries=0)
    stopped: Stop | None = None

    def snapshot(outcome=Outcome.FAILED, fulfilled=False):
        coverage = lei.coverage(get) if lei else tuple(
            f"source-{'ab'[index]}: " + (
                f"{p.state}; {p.processed_bytes}/{len(p.captured.original) if p.captured else '?'} bytes processed"
                if (p := get(f"acquire-{'ab'[index]}")) is not None else "not processed")
            for index in range(2)
        )
        result = RunResult(d, d.fingerprint, started, timestamp(), outcome, fulfilled,
                           coverage, "unassessed — semantic assessment not performed",
                           "not performed", "not performed; no organizational Resolution",
                           tuple(steps), tuple(artifacts), tuple(policies),
                           Usage(**counters, elapsed_seconds=max(0, clock() - start_clock)),
                           tuple(violations), limitations)
        for _ in range(4):
            result = replace(result, usage=replace(result.usage,
                                                  retained_bytes=len(result.journal_bytes())))
        return result

    def get(work):
        return next((a.content for a in reversed(artifacts)
                     if a.identity == d.identity + "/" + work), None)

    def checkpoint():
        if cancelled():
            raise Stop(Outcome.CANCELLED, "local cancellation requested")
        if clock() - start_clock >= seconds:
            raise Stop(Outcome.BUDGET_EXHAUSTED, "Run wall-clock timeout")

    def reserve():
        checkpoint()
        if len(snapshot().journal_bytes()) + WORK_RESERVE + FINAL_RESERVE > d.limits.retained_bytes:
            raise Stop(Outcome.BUDGET_EXHAUSTED, "retained-data budget reservation exhausted")

    def current_policy(boundary):
        p = policy_provider(boundary)
        # No arbitrary policy payloads: this interface is trusted local harness code.
        record = PolicyRecord(boundary, timestamp(), value(p.authorization, full_authority=True),
                              p.restrictions, p.present_locally, p.retain_provenance)
        if len(encode(record)) + len(snapshot().journal_bytes()) + WORK_RESERVE + FINAL_RESERVE > d.limits.retained_bytes:
            raise Stop(Outcome.BUDGET_EXHAUSTED, "mandatory policy history cannot fit retained-data reservation")
        policies.append(record)
        return p

    def effective_restriction(index, p):
        accepted = d.sources[index].restrictions
        if (len(p.restrictions) != 2 or accepted.purpose != PURPOSE
                or p.restrictions[index].purpose != PURPOSE):
            return SourceRestrictions(PURPOSE, frozenset())
        return SourceRestrictions(PURPOSE, accepted.allowed_operations
                                  & p.restrictions[index].allowed_operations)

    def refs(p):
        results = []
        for index, letter in enumerate("ab"):
            result = get("acquire-" + letter)
            if result is not None:
                restriction = effective_restriction(index, p)
                if len(p.restrictions) != 2:
                    restriction = replace(restriction, allowed_operations=frozenset())
                results.append(replace(result, request=replace(result.request, restrictions=restriction)))
        return sources.LocalSourceReferences(tuple(results))

    def context_for(work, attempt):
        if lei:
            return lei.context(work, attempt)
        if work == "summarize":
            active = consumer_binding(work)
            return ExecutionContext(active.contract.consumer, d.identity + f"/{work}/attempt-{attempt}",
                                    PURPOSE, active.contract.consumer_configuration)
        component, configuration = (
            (sources.COMPONENT, processor_configuration(processed_bytes)) if work.startswith("acquire") else
            (binding.contract.producer, binding.contract.producer_configuration) if work.startswith("extract") else
            (admission.COMPONENT, admission.ADMISSION_CONFIGURATION) if work.startswith("admit") else
            (binding.contract.consumer, binding.contract.consumer_configuration) if work == "compare" else
            (COMPONENT, (("contract", d.plan),))
        )
        return ExecutionContext(component, d.identity + f"/{work}/attempt-{attempt}", PURPOSE, configuration)

    def invoke(kind, callback):
        checkpoint()
        field, maximum = (("extraction_requests", d.limits.extraction_requests)
                          if kind.startswith("extract") else ("comparison_requests", d.limits.comparison_requests))
        # Logical requests are charged once; each Retry is a separate invocation.
        # The summary adapter uses the same invocation ceiling; the sole Pack
        # consumer request retains its existing shared comparison-request ceiling.
        if kind not in ("summarize", "validate") and kind not in requested:
            if counters[field] >= maximum:
                raise Stop(Outcome.BUDGET_EXHAUSTED, field + " budget exhausted")
            counters[field] += 1
            requested.add(kind)
        if counters["adapter_invocations"] >= d.limits.adapter_invocations:
            raise Stop(Outcome.BUDGET_EXHAUSTED, "adapter invocation budget exhausted")
        counters["adapter_invocations"] += 1
        output = callback()
        checkpoint()
        return output

    requested: set[str] = set()

    def analytical_permission(p, ctx, indexes, operations, active=None):
        active = active or binding
        intact = (binding.intact() and composition_summary.COMPONENT == local_component(
            composition_summary.COMPONENT.identity, composition_summary.__file__)
            if ctx.component == composition_summary.COMPONENT else active.intact())
        if (d.component_contract != binding.contract or not intact):
            return "selected local component executable/contract changed"
        pack_context = replace(ctx, component=active.pack)
        for index in indexes:
            version = d.sources[index].expected_version
            if (not p.authorization.permits(pack_context, Operation.REFERENCE, version)
                    or any(not p.authorization.permits(ctx, operation, version)
                           or not effective_restriction(index, p).permits(PURPOSE, operation)
                           for operation in operations)):
                return "current local authority/restriction does not permit selected analytical execution"
        return ""

    def perform(work, ctx, p, retain=None):
        if lei:
            return lei.perform(work, ctx, p, get=get, invoke=invoke, checkpoint=checkpoint,
                               counters=counters, reader=reader, retain=retain)
        auth = p.authorization
        if (auth is None or auth.actor != d.actor or auth.purpose != PURPOSE
                or not p.retain_provenance):
            return WorkOutput(None, "BLOCKED", "current authority/retention unavailable")
        if work == "preflight":
            return WorkOutput({"checks": ("immutable mandate", "actual executable versions", "effective contracts",
                                           "trusted local authority", "restrictions", "enforceable limits"),
                               "reasons": (), "contract_basis": binding.contract_basis})
        if work.startswith("acquire"):
            index = "ab".index(work[-1])
            if len(p.restrictions) != 2:
                return WorkOutput(None, "BLOCKED", "current restrictions unavailable")
            request = replace(d.sources[index], restrictions=effective_restriction(index, p))

            def counted_reader(path, limit):
                checkpoint()
                if reader is sources.read_local and path.stat().st_size > d.limits.source_bytes:
                    raise Stop(Outcome.BUDGET_EXHAUSTED, "source-size budget exhausted before read")
                data = reader(path, min(limit, d.limits.source_bytes + 1))
                counters["input_sources"] += 1
                counters["input_bytes"] += len(data)
                checkpoint()
                if len(data) > d.limits.source_bytes:
                    raise Stop(Outcome.BUDGET_EXHAUSTED, "source-size budget exhausted; original not retained")
                return data

            result = sources.acquire_local(request, context=ctx, authorization=auth,
                                           max_processed_bytes=processed_bytes, reader=counted_reader)
            return WorkOutput(result, "SUCCESS" if result.complete else "FAILED",
                              "; ".join(result.limitations))
        if work.startswith("extract"):
            processing = get("acquire-" + work[-1])
            denied = analytical_permission(p, ctx, ("ab".index(work[-1]),),
                                           (Operation.PROPOSE, Operation.REFERENCE))
            if denied:
                return WorkOutput(ProposalResult(ctx, auth, processing, None, None, (denied,)),
                                  "BLOCKED", denied)
            result = invoke(work, lambda: binding.executable.extract(processing, context=ctx,
                                                       authorization=auth, references=refs(p)))
            errors = proposal_errors(result, binding=binding, context=ctx, authorization=auth,
                                     processing=processing, references=refs(p))
            if errors:
                return WorkOutput(None, "FAILED", "; ".join(errors))
            return WorkOutput(result, "SUCCESS" if result.proposal else "FAILED",
                              "" if result.proposal else "; ".join(result.limitations))
        if work.startswith("admit"):
            result = admission.evaluate_admission(get("extract-" + work[-1]).proposal,
                references=refs(p), context=ctx, authorization=auth)
            return WorkOutput(result, "SUCCESS" if result.claim else "FAILED",
                              "; ".join(result.validation.reasons))
        claims = tuple(result.claim for letter in "ab"
                       if (result := get("admit-" + letter)) is not None and result.claim is not None)
        if work in ("compare", "summarize"):
            active = consumer_binding(work)
            exploratory_contract = replace(d.exploratory_contract, consumer=ctx)
            strict_contract = replace(d.strict_contract, consumer=ctx)
            if work != "compare":
                exploratory_contract = replace(exploratory_contract, identity=work + "-exploratory",
                                               validation_basis=BASIS)
                strict_contract = replace(strict_contract, identity=work + "-established-support",
                                          validation_basis=BASIS)
            exploratory = admission.check_consumer_inputs(claims,
                contract=exploratory_contract, references=refs(p), authorization=auth)
            strict = admission.check_consumer_inputs(claims,
                contract=strict_contract, references=refs(p), authorization=auth)
            output = {"exploratory": exploratory, "strict": strict, "interpretation": None}
            if not exploratory.eligible:
                return WorkOutput(output, "BLOCKED", "; ".join(exploratory.validation.reasons))
            denied = analytical_permission(p, ctx, (0, 1),
                (Operation.CONSUME, Operation.COMBINE, Operation.REFERENCE), active)
            if denied:
                return WorkOutput(output, "BLOCKED", denied)
            if work == "summarize":
                inputs = []
                for dep in specifications[work].required:
                    prior = get(dep.step)
                    producing = next(s for s in steps if s.work == dep.step).attempts[-1]
                    errors = interpretation_errors(prior["interpretation"], binding=consumer_binding(dep.step),
                        context=producing.context, decision=prior["exploratory"])
                    if errors:
                        return WorkOutput(output, "BLOCKED", "; ".join(errors))
                    inputs.append(prior["interpretation"])
                interpretation = invoke(work, lambda: composition_summary.summarize(
                    tuple(inputs), exploratory, context=ctx))
                active = replace(active, limitations=tuple(dict.fromkeys(
                    active.limitations + tuple(limit for i in inputs for limit in i.limitations))))
            else:
                interpretation = invoke(work, lambda: active.executable.compare(exploratory, context=ctx))
            errors = interpretation_errors(interpretation, binding=active, context=ctx,
                                           decision=exploratory)
            if errors:
                return WorkOutput(output, "FAILED", "; ".join(errors))
            output["interpretation"] = interpretation
            return WorkOutput(output)
        if work == "present":
            # Presentation is an independent disclosure boundary; all contributing
            # metadata is protected together when sufficient context is unavailable.
            from open_intelligence.runtime.presentation import permits_inspection
            if not permits_inspection(d, p):
                return WorkOutput(None, "BLOCKED", "local presentation restricted")
            return WorkOutput({"local_presentation_permitted": True,
                               "purpose": PURPOSE, "required_inputs": 2,
                               "assertions_available": len(claims)})
        raise AssertionError("unbound fixture work")

    def input_refs(work):
        if lei:
            return lei.input_refs(work, get)
        if work == "preflight":
            return ("accepted-definition:" + d.fingerprint,)
        if work.startswith("acquire"):
            source = d.sources["ab".index(work[-1])].expected_version
            return (source.source.identity + ":sha256:" + source.sha256,)
        if work == "summarize":
            names = tuple(dep.step for dep in specifications[work].required) + ("admit-a", "admit-b", "acquire-a", "acquire-b")
            return tuple(dict.fromkeys(d.identity + "/" + name for name in names if get(name) is not None))
        required = (("acquire-" + work[-1],) if work.startswith("extract") else
                    ("extract-" + work[-1], "acquire-" + work[-1]) if work.startswith("admit") else
                    ("admit-a", "admit-b", "acquire-a", "acquire-b") if work == "compare" else
                    tuple(a.identity.removeprefix(d.identity + "/") for a in artifacts))
        return tuple(d.identity + "/" + name for name in required if get(name) is not None)

    def execute(work):
        attempts = []
        task = digest(encode((d.fingerprint, work, processed_bytes)))
        retry_limit = d.limits.retries_per_request if work.startswith("extract") or work in ("compare", "summarize") else 0
        for ordinal in range(1, retry_limit + 2):
            reserve()
            ctx = context_for(work, ordinal)
            if specifications:
                spec = specifications[work]
                if (ctx.component != spec.component
                        or not set(spec.configuration) <= set(ctx.configuration)):
                    raise Stop(Outcome.FAILED, "actual step binding differs from validated composition")
            p = initial_policy if work == "preflight" else current_policy(work)
            if ordinal > 1:
                counters["retries"] += 1
            begin, before = timestamp(), counters["adapter_invocations"]
            status, reason, output_refs = "FAILED", "", ()
            retry = False
            def retain(suffix, content):
                nonlocal output_refs
                # Completed record-scoped Core work survives a later stop in
                # the same bounded batch Attempt. No new Attempt is invented.
                reference = d.identity + "/" + work + "/" + suffix
                with record_completion():
                    if len(encode(content)) + len(snapshot().journal_bytes()) + FINAL_RESERVE > d.limits.retained_bytes:
                        raise Stop(Outcome.BUDGET_EXHAUSTED, "record output retention budget exhausted")
                    artifacts.append(Artifact(reference, ctx.operation_id, content))
                    output_refs += (reference,)
                return reference
            try:
                checkpoint()
                result = perform(work, ctx, p, retain=retain)
                checkpoint()
                status, reason = result.status, result.reason
                if result.content is not None:
                    if lei and len(encode(result.content)) + len(snapshot().journal_bytes()) + FINAL_RESERVE > d.limits.retained_bytes:
                        raise Stop(Outcome.BUDGET_EXHAUSTED, "LEI output cannot fit retained-data budget")
                    reference = d.identity + "/" + work
                    artifacts.append(Artifact(reference, ctx.operation_id, result.content))
                    output_refs += (reference,)
            except RetryableError:
                # Exception payloads may contain source data: retain only this safe reason.
                reason, retry = "transient local adapter failure; unchanged request", ordinal <= retry_limit
            except Stop as error:
                status, reason = error.outcome.value, error.reason
                raise
            except (ValueError, OSError, TypeError, AttributeError):
                reason = "local work failed its bounded contract; no substitute result"
            finally:
                with record_completion():
                    attempts.append(Attempt(ctx.operation_id, d.identity + "/" + work, ordinal,
                        task, begin, timestamp(), status, reason, ctx, len(policies) - 1,
                        input_refs(work),
                        output_refs, counters["adapter_invocations"] - before))
                    # Preserve the failed/in-flight Attempt even when a stop interrupts work.
                    step = Step(d.identity + "/" + work, work,
                                step_basis,
                                status, reason, tuple(attempts), dependencies(work))
                    if steps and steps[-1].work == work:
                        steps[-1] = step
                    else:
                        steps.append(step)
            if not retry:
                break
            checkpoint()

    try:
        with deadline(seconds):
            for work in required:
                checkpoint()
                if specifications:
                    unavailable = tuple(dep.step for dep in specifications[work].required
                                        if not any(s.work == dep.step and s.status == "SUCCESS" for s in steps))
                    if unavailable:
                        steps.append(Step(d.identity + "/" + work, work, step_basis, "BLOCKED",
                                          "required successful inputs unavailable: " + ", ".join(unavailable),
                                          (), dependencies(work)))
                        continue
                # Independent second-source work continues after a first-source failure.
                if not lei and work.startswith("extract") and get("acquire-" + work[-1]) is None:
                    steps.append(Step(d.identity + "/" + work, work, binding.contract_basis,
                                      "BLOCKED", "required processing unavailable", ()))
                    continue
                if not lei and work.startswith("admit") and (get("extract-" + work[-1]) is None
                                                  or get("extract-" + work[-1]).proposal is None
                                                  or next(s.status for s in steps if s.work == "extract-" + work[-1]) != "SUCCESS"):
                    steps.append(Step(d.identity + "/" + work, work, binding.contract_basis,
                                      "BLOCKED", "required proposal unavailable", ()))
                    continue
                execute(work)
    except Stop as error:
        stopped = error
        violations.append(error.reason)
    for work in required:
        if not any(s.work == work for s in steps):
            steps.append(Step(d.identity + "/" + work, work, step_basis,
                              "NEVER_EXECUTED", stopped.reason if stopped else "required work unavailable", (), dependencies(work)))
    fulfilled = all(s.status == "SUCCESS" for s in steps) and (lei is None or lei.fulfilled(get))
    if stopped:
        outcome = stopped.outcome
        fulfilled = False
    elif fulfilled:
        outcome = Outcome.SUCCESS
    elif (bool(lei.claims(get)) if lei else any((r := get("admit-" + letter)) is not None and r.claim for letter in "ab")):
        outcome = Outcome.PARTIAL_SUCCESS
    else:
        outcome = Outcome.FAILED
    result = snapshot(outcome, fulfilled)
    # Fixed-size component outputs and the pre-work reserve bound this tail.
    if len(result.journal_bytes()) > d.limits.retained_bytes:
        raise AssertionError("mandatory record reservation invariant failed")
    return result
