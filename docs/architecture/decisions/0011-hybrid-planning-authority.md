# ADR-011: Hybrid planning authority

Status: Accepted

Decision reference: AR-05-03 — Architecture v0.5.

## Context

AI can propose useful strategies but proposals and explanations cannot establish permissions, compatibility, or safe resource use.

## Decision

- AI may propose Analysis Plans; these remain Draft Plans until validated. Human-authored Plans use the same validation boundary.
- Runtime validation must check deterministic constraints including declared Pack dependencies, component compatibility, required AI capabilities, user/data-access/external-service permissions, budgets, Control Policy, and runtime safety constraints.
- AI planning, Runtime validation, policy evaluation, and required Human Review are distinguishable responsibilities.
- Human edits require revalidation; a validated Plan is not a permanent grant or a verdict on analytical truth. Execution remains subject to applicable permissions and limits.

## Rationale

Planning flexibility must coexist with an explicit, accountable authority boundary.

## Consequences

### Positive

AI proposals cannot silently authorize tools, data access, services, or execution.

### Trade-offs

Incomplete context or denied grants can prevent execution despite a plausible Plan.

## Non-Decisions

No planning algorithm, policy language, validator implementation, AI provider, permission-enforcement mechanism, or sandbox is selected.

This decision selects no implementation technology, detailed schema/API, licensing terms, pricing, or business model.

## Related Architecture

Related concepts and dependencies: Draft/Validated Analysis Plan; host capability grants; Control Policy; Human Review; budgets.

- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md)
- [Overall Architecture](../overall-architecture.md)
- [Core Concepts](../core-concepts.md)
- [Provenance and Evidence](../provenance-evidence.md)
