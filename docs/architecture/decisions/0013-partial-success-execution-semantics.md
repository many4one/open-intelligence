# ADR-013: Partial-success execution semantics

Status: Accepted

Decision reference: AR-05-05 — Architecture v0.5.

## Context

One failed branch must not erase independent successful analysis, while a partial report must not masquerade as complete coverage.

## Decision

- Failure of an Analysis Step must not automatically invalidate successful Steps in the same Analysis Run.
- Run outcomes include SUCCESS, PARTIAL_SUCCESS, FAILED, CANCELLED, and BUDGET_EXHAUSTED. Steps and Attempts have independent execution states and reason history.
- Results expose intended versus performed analysis and dimensions that succeeded, failed, timed out, were skipped, blocked, or never executed; scope reductions remain visible against the original goal.
- Dependency failures cannot be silently ignored. Continued analysis on partial inputs requires explicit support and limitations. Cancellation or budget exhaustion retains useful prior work without implying complete execution.

## Rationale

Operational outcomes and analytical coverage are separate from domain truth or reviewer acceptance.

## Consequences

### Positive

Successful work remains useful and limitations are visible to users and auditors.

### Trade-offs

Completeness reporting is richer than a single overall status; terminal causes may coexist with partial outputs.

## Non-Decisions

Final state machines, completion criteria, terminal-status precedence, and universal status aggregation remain OPEN QUESTION. No runtime or storage implementation is selected.

This decision selects no implementation technology, detailed schema/API, licensing terms, pricing, or business model.

## Related Architecture

Related concepts and dependencies: Execution Graph; Step/Attempt states; dependency contracts; budget exhaustion; Findings; Evaluation.

- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md)
- [Overall Architecture](../overall-architecture.md)
- [Core Concepts](../core-concepts.md)
- [Provenance and Evidence](../provenance-evidence.md)
