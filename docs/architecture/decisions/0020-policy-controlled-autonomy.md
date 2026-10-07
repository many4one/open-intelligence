# ADR-020: Policy-controlled autonomy

Status: Accepted

Decision reference: AR-05-12 — Architecture v0.5.

## Context

Deployments need different oversight levels, but AI must not gain authority merely through planning or executing capabilities.

## Decision

- Autonomy is governed by a configurable Control Policy / Autonomy Policy, not one hard-coded global level.
- Support Assisted Mode (human approval for significant decisions), Supervised Mode (automatic action within explicitly trusted boundaries), and Autonomous Mode (automatic planning/execution within predefined policy and hard limits).
- Supervised Mode is the recommended default. A typical policy permits trusted Packs and Retries automatically while requiring approval for new/untrusted Packs, budget increases, and external API access; these are examples, not immutable global rules.
- Every mode preserves mandatory Provenance, Runtime validation, host grants, hard budgets, and bounded expansion. AI has no inherent authority outside policy. Trust is not implied by visibility, proprietary content, or AI authorship.

## Rationale

Explicit policy accommodates individual and organizational oversight without weakening execution boundaries.

## Consequences

### Positive

Deployments can select appropriate autonomy while retaining accountable decisions.

### Trade-offs

Trust boundaries and significant-action definitions require careful configuration and visible policy context.

## Non-Decisions

No final trust classification, policy syntax/composition algorithm, approval threshold, permission enforcement, or sandbox implementation is selected.

This decision selects no implementation technology, detailed schema/API, licensing terms, pricing, or business model.

## Related Architecture

Related concepts and dependencies: Control Policy; human/operator authority; host grants; budget enforcement; provenance; ADR-007.

- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md)
- [Overall Architecture](../overall-architecture.md)
- [Core Concepts](../core-concepts.md)
- [Provenance and Evidence](../provenance-evidence.md)
