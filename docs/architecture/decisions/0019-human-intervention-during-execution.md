# ADR-019: Human intervention during execution

Status: Accepted

Decision reference: AR-05-11 — Architecture v0.5.

## Context

Active analysis may require correction, suspension, or additional work without rewriting its original authorization or completed history.

## Decision

- Authorized humans may pause, resume, cancel, skip a Step, add a Step/Pack, reject a proposed Pack, change selected parameters, and approve/reject expansion. Budget modification may be supported within authorization limits.
- Execution-time plan changes create explicit Plan Revisions; each retains prior Plan/version, modification, actor, timestamp, reason if supplied, and resulting validation outcome/effective validated Plan state.
- Every validated revision must have an explicit effective boundary identifying which Steps/Attempts retain the previous Plan state and which not-yet-executed or newly introduced work uses the revised state. Completed Attempts retain their original execution context and Provenance. Only validated revisions govern subsequent execution. Control actions and rejected revisions remain Provenance-tracked; original Plan states and completed outputs are not silently mutated.
- Resume continues the same Run with prior Attempts intact; intervention cannot retroactively undo external effects or change the provenance of already produced artifacts. Revising, retrying, cancelling, or rerunning analytical work does not itself undo already performed external effects; their history remains attributable and auditable.

## Rationale

Human supervision needs both operational control and a durable distinction between past execution and revised future work.

## Consequences

### Positive

Corrections and authorization changes can be applied while preserving audit history.

### Trade-offs

In-flight work, concurrent edits, and already executed external effects can complicate intervention.

## Non-Decisions

No pause/resume protocol, transaction/timestamp protocol, graph-versioning implementation, Step ID/version schema, locking/concurrency mechanism, final revision schema, or detailed revision-versus-Rerun boundary is selected. Concurrent/in-flight intervention and stale-result/downstream invalidation semantics remain OPEN QUESTION for v0.6.

This decision selects no implementation technology, detailed schema/API, licensing terms, pricing, or business model.

## Related Architecture

Related concepts and dependencies: Plan Revision; Execution Graph; Control Policy; permissions; budgets; Retry/Rerun; execution history.

- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md)
- [Overall Architecture](../overall-architecture.md)
- [Core Concepts](../core-concepts.md)
- [Provenance and Evidence](../provenance-evidence.md)
