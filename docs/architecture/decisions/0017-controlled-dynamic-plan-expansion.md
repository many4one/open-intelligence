# ADR-017: Controlled dynamic plan expansion

Status: Accepted

Decision reference: AR-05-09 — Architecture v0.5.

## Context

New findings may justify additional analysis, but recursive AI expansion can otherwise exceed authority, scope, or resources.

## Decision

- AI or rule-based components may propose additional Steps/Packs during a Run; proposal is distinct from approval and execution.
- Added work must pass dependency/compatibility, policy, permission, and budget validation and human approval where required before execution.
- Each addition records its triggering Finding, reason, goal, expected outputs/benefit, dependencies, and resource impact and creates an explicit validated Plan Revision.
- Configurable policies and hard limits must bound recursive expansion, graph growth, and consumption. Unbounded recursive autonomous expansion is not permitted, and denied proposals remain traceable.

## Rationale

Discovery-driven analysis is useful only when expansion retains accountable constraints.

## Consequences

### Positive

New analytical opportunities remain possible without giving AI unbounded execution authority.

### Trade-offs

Proposals may be rejected or deferred, and expansion overhead must remain within budget.

## Non-Decisions

Expansion algorithms, numeric limits, approval thresholds, graph representation, and final policy composition remain OPEN QUESTION.

This decision selects no implementation technology, detailed schema/API, licensing terms, pricing, or business model.

## Related Architecture

Related concepts and dependencies: Finding; dynamic Step proposal; Pack selection; Plan Revision; Control Policy; budget; host grants.

- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md)
- [Overall Architecture](../overall-architecture.md)
- [Core Concepts](../core-concepts.md)
- [Provenance and Evidence](../provenance-evidence.md)
