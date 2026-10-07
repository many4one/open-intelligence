# ADR-010: Dependency-graph execution

Status: Accepted

Decision reference: AR-05-02 — Architecture v0.5.

## Context

A fixed linear pipeline cannot represent independent Pack branches, optional paths, fan-in, or controlled additions prompted by findings.

## Decision

- An Analysis Run is modeled as a dependency-aware Execution Graph composed of Analysis Steps, not a fixed linear pipeline.
- The graph must support sequential work, parallel work, branching, dependencies, fan-out/fan-in, dynamically proposed Steps, and partial execution.
- Each actual execution of a Step is an Execution Attempt. The hierarchy is Analysis Run → Analysis Step → Execution Attempt.
- Required predecessors, optional branches, and permission to consume partial inputs must be explicit; proposed additions require validated Plan Revisions.

## Rationale

Dependency awareness makes execution, omitted work, and downstream effects explainable without prescribing a scheduler.

## Consequences

### Positive

Independent work can continue while dependencies and incomplete branches remain visible.

### Trade-offs

Validation, status reporting, and partial-input handling require explicit dependency context.

## Non-Decisions

No graph product, storage representation, scheduling algorithm, parallelism mechanism, or complete dependency/output contract is selected.

This decision selects no implementation technology, detailed schema/API, licensing terms, pricing, or business model.

## Related Architecture

Related concepts and dependencies: Execution Graph; Analysis Step; Execution Attempt; partial success; dynamic expansion; budgets.

- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md)
- [Overall Architecture](../overall-architecture.md)
- [Core Concepts](../core-concepts.md)
- [Provenance and Evidence](../provenance-evidence.md)
