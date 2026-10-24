"""Current local disclosure checks apply to human text and structured inspection."""

from open_intelligence.runtime.local_components import select
from open_intelligence.core.foundation import ExecutionContext, Operation
from open_intelligence.runtime.definition import PURPOSE, PolicySnapshot, RunDefinition
from open_intelligence.runtime.records import RunResult

WITHHELD = "Local result withheld under current authorization; protected context is unavailable."


def permits_inspection(d: RunDefinition, p: PolicySnapshot) -> bool:
    from open_intelligence.runtime.sec_profile import SECRunDefinition, permits_inspection as permits_sec
    if type(d) is SECRunDefinition:
        return permits_sec(d, p)
    from open_intelligence.runtime.lei_profile import LEIRunDefinition, permits_inspection as permits_lei
    if type(d) is LEIRunDefinition:
        return permits_lei(d, p)
    try:
        binding = select(d.selection)
    except ValueError:
        return False
    auth = p.authorization
    if (not p.present_locally or not p.retain_provenance or auth is None or auth.actor != d.actor
            or auth.purpose != PURPOSE or len(p.restrictions) != 2):
        return False
    context = ExecutionContext(binding.pack, d.identity + "/inspect", PURPOSE,
                               (("contract", "first-analysis-local-presentation/v1"),))
    consumption = ExecutionContext(binding.contract.consumer, d.identity + "/inspect-use", PURPOSE,
                                   binding.contract.consumer_configuration)
    if d.composition is not None and d.composition.identity == "sequential-review":
        from open_intelligence.analysis import composition_summary
        use = ExecutionContext(composition_summary.COMPONENT, d.identity + "/inspect-use", PURPOSE,
                               composition_summary.CONFIGURATION)
        if not all(auth.permits(use, op, r.expected_version)
                   and p.restrictions[index].permits(PURPOSE, op)
                   and r.restrictions.permits(PURPOSE, op)
                   for index, r in enumerate(d.sources)
                   for op in (Operation.REFERENCE, Operation.CONSUME, Operation.COMBINE)):
            return False
    return all(auth.permits(context, Operation.REFERENCE, r.expected_version)
               and all(auth.permits(consumption, operation, r.expected_version)
                       and p.restrictions[index].permits(PURPOSE, operation)
                       and r.restrictions.permits(PURPOSE, operation)
                       for operation in (Operation.REFERENCE, Operation.CONSUME, Operation.COMBINE))
               for index, r in enumerate(d.sources))


def render_json(result: RunResult, *, policy: PolicySnapshot) -> str:
    if not permits_inspection(result.definition, policy):
        return '{"presentation":"withheld under current authorization"}'
    return result.journal_bytes().decode()


def render_text(result: RunResult, *, policy: PolicySnapshot) -> str:
    if not permits_inspection(result.definition, policy):
        return WITHHELD
    d = result.definition
    from open_intelligence.runtime.sec_profile import SECRunDefinition, render_text as render_sec
    if type(d) is SECRunDefinition:
        return render_sec(result)
    from open_intelligence.runtime.lei_profile import LEIRunDefinition, render_text as render_lei
    if type(d) is LEIRunDefinition:
        return render_lei(result)
    if d.composition is not None:
        return _render_composition(result)
    binding = select(d.selection)
    lines = [f"Run: {d.identity}", f"Initiator: {d.actor}; local authority: {d.authorization_basis}",
             f"Technical execution: {result.outcome}",
             f"Mandate fulfillment: {'fulfilled' if result.fulfilled else 'UNFULFILLED — required work remains'}",
             "Analytical coverage: " + "; ".join(result.coverage),
             f"Semantic support: {result.semantic_support}", f"Human review: {result.human_review}",
             f"Human acceptance: {result.human_acceptance}",
             f"Selected executable Pack: {d.selected_pack.identity}@{d.selected_pack.version}",
             f"Selected input dataset: {d.dataset.identity}@{d.dataset.version}",
             f"Deterministic adapter: {binding.contract.producer.identity}@{binding.contract.producer.version}",
             f"Comparison adapter: {binding.contract.consumer.identity}@{binding.contract.consumer.version}",
             f"Fixture response revision: {binding.contract.proposal_revision}",
             f"Model/prompt: {d.model}"]
    for letter in "ab":
        decision = result.artifact("admit-" + letter)
        processing = result.artifact("acquire-" + letter)
        if decision and decision.claim:
            proposal = decision.claim.proposal
            location = proposal.evidence.location
            lines += [f"Assertion {letter.upper()}: {proposal.assertion}",
                      f"  Reference: {location.version.source.identity}; sha256:{location.version.sha256}; "
                      f"original bytes [{location.start},{location.end}); {processing.captured.resolved_path}",
                      "  Core structure/reference admission passed; claimed Evidence role: " + proposal.evidence.role]
        else:
            lines.append(f"Assertion {letter.upper()}: unavailable; " +
                         (f"{processing.state}: {'; '.join(processing.limitations)}" if processing else "not processed"))
    comparison = result.artifact("compare")
    if comparison and comparison["interpretation"]:
        lines.append("Interpretation: " + comparison["interpretation"].text)
    else:
        reason = next(s.reason for s in result.steps if s.work == "compare")
        lines.append("Comparison BLOCKED / not performed: " + reason)
    if comparison:
        lines.append("Strict consumer: REFUSED — " + "; ".join(comparison["strict"].validation.reasons))
    lines.append("Limitations: " + "; ".join(result.limitations))
    for step in result.steps:
        lines.append(f"Step {step.work}: {step.status}" + (f" — {step.reason}" if step.reason else ""))
        for attempt in step.attempts:
            lines.append(f"  Attempt {attempt.ordinal}: {attempt.identity}; {attempt.outcome}; "
                         f"{attempt.started} → {attempt.finished}; adapter invocations={attempt.adapter_invocations}")
    u = result.usage
    lines.append(f"Resources: {u.input_sources}/2 sources read; {u.input_bytes} input bytes; "
                 f"{u.extraction_requests}/2 extraction requests; {u.comparison_requests}/1 comparison requests; "
                 f"{u.adapter_invocations}/6 adapter invocations; {u.retries} retries; "
                 f"{u.elapsed_seconds:.6f}/{d.limits.seconds:g} seconds; "
                 f"{u.retained_bytes}/{d.limits.retained_bytes} retained bytes including mandatory Provenance; "
                 "network/API/model/paid calls=0")
    lines.append("Mandatory Provenance: retained independently of optional diagnostics; use --json for inspection.")
    return "\n".join(lines)


def _render_composition(result: RunResult) -> str:
    """Called only after the shared current disclosure gate succeeds."""
    d = result.definition
    lines = [f"Selected analysis: {d.composition.identity}@{d.composition.version}",
             f"Selected input dataset: {d.dataset.identity}@{d.dataset.version}",
             f"Technical execution: {result.outcome}",
             f"Mandate fulfillment: {'fulfilled' if result.fulfilled else 'UNFULFILLED — required work remains'}",
             "Analytical coverage: " + "; ".join(result.coverage)]
    summary = result.artifact("summarize")
    if summary and summary["interpretation"]:
        lines.append("Result: " + summary["interpretation"].text)
    else:
        if not result.fulfilled:
            lines.append("Required analysis unavailable; no conclusion from missing inputs.")
        for letter in "ab":
            admitted = result.artifact("admit-" + letter)
            if admitted and admitted.claim:
                lines.append(f"Assertion {letter.upper()}: {admitted.claim.proposal.assertion} (unassessed)")
        comparison = result.artifact("compare")
        if comparison and comparison["interpretation"]:
            lines.append("Result: " + comparison["interpretation"].text)
    groups = {}
    for step in result.steps:
        groups.setdefault(step.status, []).append(step.work)
    lines.extend(status + ": " + ", ".join(names) for status, names in groups.items())
    lines.extend(f"{s.work}: {s.reason}" for s in result.steps if s.status != "SUCCESS")
    lines.extend((f"Semantic support: {result.semantic_support}",
                  f"Human review: {result.human_review}; human acceptance: {result.human_acceptance}",
                  "Limitations: deterministic synthetic fixtures only; assumed same subject and unresolved event meaning; "
                  "source reliability and independence unknown; no new Evidence or independent assessment; "
                  "composition implies no improved quality, Evaluation success or truth; local use only",
                  f"Run: {d.identity}; use --json for dependencies, Attempts and mandatory Provenance."))
    return "\n".join(lines)
