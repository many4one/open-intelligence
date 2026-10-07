# ADR-009: Analysis Run semantics

Status: Accepted

Decision reference: AR-05-01 — Architecture v0.5.

## Context

Using the user's question as an execution identifier conceals changes to inputs, Packs, models, policies, and budgets and makes reruns indistinguishable.

## Decision

- An Analysis Request expresses the analytical goal; an Analysis Plan expresses the execution strategy. Draft and Validated Analysis Plans are distinct.
- An Analysis Run is one execution instance of a specific validated Analysis Plan against explicitly identified inputs, configuration, Intelligence Packs, AI components, policies, and budgets. Its initial definition is immutable; execution history and validated revisions evolve append-only within the Run. It is not synonymous with the question.
- Re-running the same question or Plan creates a new Analysis Run, even when the configuration is unchanged.
- Attempts, execution events, outputs, interventions, budget authorizations, and validated Plan Revisions may be appended. Earlier Plan states and execution contexts are never rewritten; current execution state is a derived view over preserved history. Each validated revision identifies the effective boundary of the work it governs without replacing the initial definition or completed Attempts' original context.

## Rationale

Execution identity must support comparison and reconstruction while allowing supervised execution to progress through explicit history.

## Consequences

### Positive

Runs can be compared using their actual inputs and execution contexts; revised work remains attributable.

### Trade-offs

Consumers must distinguish the immutable starting definition, effective Plan Revisions, and the history-derived current execution view.

## Non-Decisions

No final Run/Plan schema, ID format, persistence mechanism, or complete revision-versus-new-Run boundary is selected; the latter remains OPEN QUESTION.

This decision selects no implementation technology, detailed schema/API, licensing terms, pricing, or business model.

## Related Architecture

Related concepts and dependencies: Analysis Request; Draft/Validated Analysis Plan; Plan Revision; Analysis Step; Execution Attempt; Retry/Rerun.

- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md)
- [Overall Architecture](../overall-architecture.md)
- [Core Concepts](../core-concepts.md)
- [Provenance and Evidence](../provenance-evidence.md)
