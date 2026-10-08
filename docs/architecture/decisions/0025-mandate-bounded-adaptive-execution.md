# ADR-025: Mandate-bounded adaptive execution

Status: Accepted

Decision context: Architecture v0.6 simplification pass.

Historical relationship: Refines ADR-010/011/017. Partially supersedes ADR-010/017's requirement that proposed/dynamic additions create in-Run analytical Plan Revisions; validation, bounded expansion, reasons, and approval where required remain in force.

## Context

A stable analytical mandate must not be mistaken for a fixed execution path that prevents already authorized exploration.

## Decision

- The AI may change the path, but it may not silently enlarge its mandate.
- Subject to dependency/compatibility validation, policy, permissions, and accepted resource limits, Runtime/AI may adapt ordering, internal Steps covered by selected Packs, entity exploration, depth within accepted policy, and permitted compatible component/model choices within the same Run.
- Genuine Retry remains a new Attempt of the same work in that Run. Material analytical change, including a model/component change that changes analytical meaning, requires a new Run under ADR-024.
- Each adaptation retains trigger, reason, actual inputs/outputs, Pack/component/model/version/configuration, validation, authority, and resource impact in append-only history; it does not rewrite earlier context or become an analytical Plan Revision.
- A useful extension outside the mandate, selected Packs, data/service permission scope, or accepted resource policy is a proposal, not self-authorization. Acceptance by an authorized human or policy-controlled authority creates a new linked Run after required validation.
- Where the original mandate and permissions explicitly covered that exploration, it may proceed within the current Run. All exploration remains bounded and denied proposals remain attributable.

## Rationale

Flexible execution and stable analytical authority can coexist when actual work is constrained and recorded.

## Consequences

### Positive

AI discovery remains useful without silently broadening the analysis or erasing provenance.

### Trade-offs

Permitted technical alternatives and scope boundaries must be explicit enough to distinguish adaptation from a mandate change.

## Non-Decisions

No expansion/selection/scheduling algorithm, policy precedence, Step identity scheme, in-flight protocol, or dependency contract is selected. Authorization representation and borderline materiality assessment remain OPEN QUESTION; the new-Run rule for material changes is decided.

No implementation technology, detailed schema/API, deployment arrangement, licence, pricing, or product choice is introduced.

## Related Architecture

- [ADR-010](0010-dependency-graph-execution.md)
- [ADR-011](0011-hybrid-planning-authority.md)
- [ADR-017](0017-controlled-dynamic-plan-expansion.md)
- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md)
- [Overall Architecture](../overall-architecture.md)
- [Vision](../vision.md)
- [Provenance and Evidence](../provenance-evidence.md)
