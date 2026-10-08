# ADR-031: Adaptive Partial-Input Execution

Status: Accepted

Decision context: Architecture v0.7. Accepted owner decisions: **2D — Adaptive Handling of Partial Inputs** and **6C — Mandate-Bounded AI Flexibility**.

Historical relationship: Extends ADR-013 and refines adaptive execution under ADR-024/025 using ADR-030's validated contracts. Preserves ADR-014's genuine same-work Retry and new-Run Rerun distinction.

## Context

Inputs can be missing, incomplete, ambiguous, delayed, or invalid even when independent work is available. An unconditional stop wastes useful work, while unchecked continuation can conceal missing evidence or silently narrow an agreed analysis.

## Decision

- Runtime must support controlled responses to unavailable or unsuitable inputs under the validated effective contract and applicable policy: block/defer dependent work, continue on explicitly accepted partial inputs, execute permitted alternatives, explore distinguishable hypotheses/scenarios, request additional authorized information, or report unresolved limitations. These are possible responses, not universal fallbacks.
- AI may recommend a response but cannot override binding contract requirements, permissions, policies, or resource limits. A hard required dependency with no validated partial or alternative allowance blocks that dependent work; available optional inputs alone do not satisfy it. Independent admissible Steps may continue.
- Missing evidence must never automatically mean evidence of absence. Unavailable, incomplete, ambiguous, delayed, invalid, observed empty, and not-requested inputs must remain distinguishable where relevant. Hypothetical assumptions and alternative identity or analytical scenarios cannot be silently presented as observed facts or resolved knowledge.
- Partial-input acceptance must not silently narrow the mandate, treat an unmet required analysis dimension as fulfilled, or present uncertain/unexecuted work as a definitive negative finding. Outputs preserve the accepted input basis, missing information, assumptions, excluded/blocked work, and limitations on downstream use under ADR-030.
- Within ADR-024/025's accepted mandate, adaptations may reorder compatible Steps, select permitted alternative components, explore approved entities, perform authorized additional verification, or choose an allowed partial-input strategy. Each must satisfy validated dependencies, approved scope, authorized data/services, selected Pack boundaries, policies, and accepted resources.
- A material change to analytical scope, relevant inputs, Pack selection, parameters, or downstream analytical decisions requires an authorized new linked Run. Broader source access or a Pack outside the mandate is an extension proposal, not an in-Run analytical Plan Revision, Retry, or minor adaptation. Additional information may be requested within an already authorized exploration scope only when it does not materially change the mandate.
- Preserve the adaptation trigger/reason, alternatives considered and unexecuted alternatives where relevant, validation, authority, actual inputs/outputs, producer versions/configuration, resource impact, and resulting limitations. Unperformed alternatives are not successful work. Users receive an understandable explanation of what could proceed and what remains unresolved; graph detail remains optional inspection.

## Rationale

Contract-guided adaptation permits useful partial analysis while retaining stable mandates, explicit authority, and visible uncertainty.

## Consequences

### Positive

Independent work survives input gaps. Scenario analysis can preserve ambiguity without forcing a single unverified answer or hiding incomplete coverage.

### Trade-offs

Alternative hypotheses may increase work and consumption without resolving uncertainty. Contracts and policy may require deferral even when AI suggests plausible continuation.

## Non-Decisions

- **OPEN QUESTION:** Strategy selection algorithms, domain-specific partial-input criteria, detailed conditional evaluation, hypothesis representations, and information-request mechanisms.
- Borderline mandate materiality, concurrent/in-flight intervention, policy precedence, Retry/idempotency/external-effect coordination, detailed resource accounting, and scheduling remain open.
- No universal permission grant, automated identity merge, Claim-writing authorization, specialized domain implementation, technology, schema, API, UI, or commercial decision is introduced.

## Related Architecture

- [ADR-013: Partial-success execution semantics](0013-partial-success-execution-semantics.md)
- [ADR-014: Retry and Rerun separation](0014-retry-and-rerun-separation.md)
- [ADR-024: One analytical mandate per Run](0024-one-analytical-mandate-per-run.md)
- [ADR-025: Mandate-bounded adaptive execution](0025-mandate-bounded-adaptive-execution.md)
- [ADR-030: Dependency and Output Contracts](0030-dependency-and-output-contracts.md)
- [ADR-032: Completeness and Execution Outcome Separation](0032-completeness-and-execution-outcome-separation.md)
- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md#adaptive-partial-input-execution)
- [Knowledge Architecture](../knowledge-architecture.md)
