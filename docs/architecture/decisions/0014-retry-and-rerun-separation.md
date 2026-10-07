# ADR-014: Retry and Rerun separation

Status: Accepted

Decision reference: AR-05-06 — Architecture v0.5.

## Context

Repeating a failed operation and executing a new analysis have different identity, audit, resource, and comparison consequences.

## Decision

- A Retry creates another Execution Attempt of the same Analysis Step within the same Run.
- A Rerun creates a new Analysis Run, whether it uses the same or different Packs/versions, models, inputs, budgets, policies, or configuration.
- Neither Retries nor Reruns erase execution history, including earlier Attempts, Runs, outputs, failure context, or resource consumption.
- Changed analytical meaning or execution specification must be represented as explicit revised work or a new Run, not hidden within a Retry. Retries remain subject to permissions, Control Policy, budgets, and safeguards for repeated external effects.

Analytical computation and externally observable effects are distinct execution concerns. Producing an analytical artifact does not authorize an external action, and Step authorization does not automatically authorize repeated effects. Retry semantics do not imply repetition of publication, notification, mutation, transaction, disclosure, or other external effects. Already performed effects are not undone merely by a Plan Revision, Retry, cancellation, or Rerun; their history remains attributable and auditable.

## Rationale

Historical execution must distinguish recovery from analytical change.

## Consequences

### Positive

Timeouts, recovery, and comparisons remain attributable rather than overwritten by the last successful outcome.

### Trade-offs

Repeated effects and late outputs require care, and retrying consumes resources.

## Non-Decisions

Retry eligibility, timing/backoff, idempotency handling, effect deduplication, compensation, external transaction coordination, late success/failure responses, exactly-once or at-least-once semantics, prior-result reuse, and detailed Step-revision boundaries remain OPEN QUESTION for v0.6. No retry or coordination algorithm is selected.

This decision selects no implementation technology, detailed schema/API, licensing terms, pricing, or business model.

## Related Architecture

Related concepts and dependencies: Analysis Run; Analysis Step; Execution Attempt; Plan Revision; budgets; external-action authority.

- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md)
- [Overall Architecture](../overall-architecture.md)
- [Core Concepts](../core-concepts.md)
- [Provenance and Evidence](../provenance-evidence.md)
