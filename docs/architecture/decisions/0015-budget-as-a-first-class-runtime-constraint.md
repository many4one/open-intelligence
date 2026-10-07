# ADR-015: Budget as a first-class runtime constraint

Status: Accepted

Decision reference: AR-05-07 — Architecture v0.5.

## Context

Planning without resource constraints can produce unaffordable execution or invisible reductions in coverage or quality.

## Decision

- Budget is a first-class part of the Analysis Run and must inform planning before execution. Runtime must enforce authorized hard limits.
- Supported conceptual dimensions include monetary cost, tokens, wall-clock time, compute, external API calls, model-call count, and optionally storage/other limits.
- Any budget-driven reduction of scope, depth, model quality, source coverage, or execution breadth must be Provenance-tracked and visible; no silent quality downgrade is permitted.
- Retries, parallel work, and expansion remain constrained. Authorized increases and Plan reductions retain prior limits, actor/authority, actual consumption, and effective context; AI cannot grant itself more budget.

## Rationale

Resource limits are part of the analytical contract, not merely operational reporting after completion.

## Consequences

### Positive

Users can see what resources were consumed and which intended work was prevented or reduced.

### Trade-offs

Estimation is uncertain; enforcement across concurrent work and external services requires explicit accounting.

## Non-Decisions

No accounting/reservation algorithm, resource conversion formula, billing model, prices, provider, or technical hard-limit mechanism is selected.

This decision selects no implementation technology, detailed schema/API, licensing terms, pricing, or business model.

## Related Architecture

Related concepts and dependencies: Analysis Plan/Run; Control Policy; Plan Revision; dynamic expansion; BUDGET_EXHAUSTED; Evaluation scope.

- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md)
- [Overall Architecture](../overall-architecture.md)
- [Core Concepts](../core-concepts.md)
- [Provenance and Evidence](../provenance-evidence.md)
