# ADR-023: Simple for humans, precise internally

Status: Accepted

Decision context: Architecture v0.6 simplification pass.

Historical relationship: Cross-cutting principle; extends the Vision and runtime presentation constraints.

## Context

Human understanding and control do not require routinely exposing every mechanism needed for correctness and auditability.

## Decision

- Open Intelligence should expose the simplest mental model sufficient for understanding, control, and meaningful decisions: simple for humans, precise internally.
- Inspectability does not imply mandatory exposure of internal complexity. Advanced technical details may remain inspectable without becoming part of the default experience.
- Execution Graphs, Steps/Attempts, dependencies, orchestration, caching/reuse, versioning, auditing, concurrency, retries, accounting, and safety remain precise internally.
- Relevant scope, restrictions, risks, external effects, cost/resource uncertainty, incompleteness, and significant limitations must remain understandable; simplification cannot conceal information needed for a meaningful decision.

## Rationale

Presentation and internal rigor serve different purposes. Progressive access to detail preserves control without making technical literacy a prerequisite.

## Consequences

### Positive

The human mental model can stay small while audit and execution requirements remain intact.

### Trade-offs

Architecture must determine which consequences matter to decisions without prescribing one universal presentation.

## Non-Decisions

No UI, navigation, default screen, product tier, workflow interface, API, schema, or logging/storage design is selected.

No implementation technology, detailed schema/API, deployment arrangement, licence, pricing, or product choice is introduced.

## Related Architecture


- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md)
- [Overall Architecture](../overall-architecture.md)
- [Vision](../vision.md)
- [Provenance and Evidence](../provenance-evidence.md)
