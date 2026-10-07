# ADR-024: One analytical mandate per Run

Status: Accepted

Decision context: Architecture v0.6 simplification pass.

Historical relationship: Partially supersedes ADR-009 and ADR-019: their permission for analytical Plan Revisions inside a started Run is replaced. Their Run identity, preserved history, operational control, and new-Run-for-Rerun requirements remain in force.

## Context

In-Run analytical Plan Revisions force humans to reason about changing mandates and downstream histories inside what appears to be one analysis.

## Decision

- An Analysis Run is one execution under one analytical mandate. Once execution starts, its accepted mandate is immutable, alongside its initial definition.
- A material change to analytical meaning, goal/scope, relevant inputs, selected Packs, analytical parameters, or human analytical decisions requires a new Run. Analytical Plan Revisions do not change future analytical work inside the started Run.
- The prior Run is stopped or completed in its actual state and preserved according to retention policy. The new Run explicitly references the prior Run and the reason for modification, extension, or rerun; it never silently overwrites it.
- Inspect, pause, resume, cancel, and genuine Retry may remain within the same Run. Adaptive execution within an already authorized mandate is governed by ADR-025.
- Changes to human Assessments/Resolutions remain separate append-only review artifacts; if a changed judgement materially affects downstream analysis, that analysis uses a new Run.
- New Run does not require physical duplication of data or recomputation of valid artifacts; reuse is governed by ADR-027 and ADR-029. A new Run does not automatically invalidate every artifact from the previous Run. Runtime assesses relevant dependency changes and validity for reuse under the new mandate and execution context, preserving earlier historical outputs.

## Rationale

One execution mandate per Run gives users and auditors a stable analytical basis while allowing operational history to evolve append-only.

## Consequences

### Positive

Modifications and historical comparisons have an explicit Run boundary rather than hidden changes of meaning.

### Trade-offs

Mandate changes produce additional linked Runs; resources already consumed or external effects already performed remain part of the earlier history.

## Non-Decisions

Operational stop/cancellation coordination, concurrent/in-flight changes, precise mandate/permission representations, dependency contracts, review governance, audit retention, and internal invalidation algorithms remain OPEN QUESTION. No storage/schema or transaction mechanism is selected.

No implementation technology, detailed schema/API, deployment arrangement, licence, pricing, or product choice is introduced.

## Related Architecture

- [ADR-009](0009-analysis-run-semantics.md)
- [ADR-019](0019-human-intervention-during-execution.md)
- [ADR-014](0014-retry-and-rerun-separation.md)
- [ADR-029: Dependency-aware stale and downstream invalidation semantics](0029-dependency-aware-stale-and-invalidation-semantics.md)
- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md)
- [Overall Architecture](../overall-architecture.md)
- [Vision](../vision.md)
- [Provenance and Evidence](../provenance-evidence.md)
