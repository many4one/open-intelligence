# ADR-022: Explicit Resolution and configurable resolution authority

Status: Accepted

Decision reference: AR-05-14 — Architecture v0.5.

## Context

Independent Assessments do not alone define who may make a workflow determination, especially when reviewers disagree or risk levels differ.

## Decision

- Assessments and Resolution are separate artifacts. Resolution is a currently authoritative organizational/workflow determination about a Finding within explicit scope and policy, not universal Core truth.
- Support ACCEPTED, REJECTED, UNRESOLVED, DISPUTED, and SUPERSEDED. Conflicting Assessments must not automatically collapse into a single truth or majority outcome.
- Resolutions are append-only. A later Resolution explicitly SUPERSEDES an earlier Resolution without overwriting it; current status is a scoped view of preserved history.
- Configurable review/approval policy governs resolution authority and supports individual users, small teams, formal organizations, roles, multiple reviewers, and risk-dependent approval. No fixed universal role/count model is imposed.
- Resolution retains authority, considered Assessments/Evidence, rationale, scope, time, and history. Resolution does not itself grant external publication rights, verify a Pack, or rewrite Claims, Findings, Interpretations, or captured originals.

## Rationale

Accountable organizational action can coexist with preserved disagreement and a truth-neutral Core.

## Consequences

### Positive

Deployments can govern review authority and retain conflicting views and later reconsideration.

### Trade-offs

Policy scope, competing authority claims, and escalation require visible governance rather than automatic consensus.

## Non-Decisions

No risk thresholds, mandatory roles/reviewer counts, workflow schema, voting/escalation algorithm, final policy precedence, or business/product tier is selected.

This decision selects no implementation technology, detailed schema/API, licensing terms, pricing, or business model.

## Related Architecture

Related concepts and dependencies: Finding; Assessment; scoped Resolution; Control Policy; Human Review; authority; ADR-001; ADR-005.

- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md)
- [Overall Architecture](../overall-architecture.md)
- [Core Concepts](../core-concepts.md)
- [Provenance and Evidence](../provenance-evidence.md)
