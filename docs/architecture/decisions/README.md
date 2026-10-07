# Architecture Decision Records – Architecture v0.5

## Purpose and Decision Boundaries

ADRs record accepted architectural principles, their rationale, consequences, and explicit Non-Decisions. ADR-001 through ADR-008 preserve decisions established in Architecture v0.1 through v0.3. ADR-009 through ADR-022 record the fourteen explicitly accepted Architecture v0.5 runtime and human-control decisions. None selects implementation technologies or product choices.

The architecture distinguishes three categories:

1. **Accepted Architecture Decisions:** The indexed ADRs and their stated scope.
2. **Current architectural model and constraints:** The architecture documents explain concepts, dependencies, and examples consistent with those decisions.
3. **Explicit OPEN QUESTIONS:** Unresolved alternatives and details, not accepted decisions or implicit implementation assumptions.

An `OPEN QUESTION` in any architecture document, including an ADR's Non-Decisions, is explicitly not an accepted decision. `Status: Accepted` applies only to the Decision section and its scope; it does not accept an alternative listed as unresolved elsewhere. These ADRs do not exhaust every existing principle or make unindexed principles invalid.

## Status Terms

| Status | Meaning |
| --- | --- |
| Proposed | A decision proposal under discussion, not yet accepted |
| Accepted | An established decision within the record's stated scope |
| Rejected | A considered proposal that was not adopted; retained for context |
| Superseded | A previously accepted decision replaced by another referenced ADR |

## Accepted Decision Index

- [ADR-001: Core is not a truth authority](0001-core-is-not-a-truth-authority.md)
- [ADR-002: Claims and Evidence form the epistemic foundation](0002-claims-and-evidence-form-the-epistemic-foundation.md)
- [ADR-003: Relationships and Events are grounded in Claims and Evidence](0003-relationships-and-events-are-grounded-in-claims-and-evidence.md)
- [ADR-004: General Intelligence is an Intelligence Pack, not Core functionality](0004-general-intelligence-is-a-pack-not-core-functionality.md)
- [ADR-005: Competing Interpretations may coexist](0005-competing-interpretations-may-coexist.md)
- [ADR-006: Pack composition does not imply quality improvement](0006-pack-composition-does-not-imply-quality-improvement.md)
- [ADR-007: AI-generated Packs receive no privileged trust](0007-ai-generated-packs-receive-no-privileged-trust.md)
- [ADR-008: Entity Resolution decisions are reversible and traceable](0008-entity-resolution-decisions-are-reversible-and-traceable.md)

## Architecture v0.5 Decision Index

The [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md) Architecture Decisions section maps the fourteen v0.5 references to the sequential ADR convention. Each record has Status: Accepted, with explicit context, decision, rationale, consequences, related concepts, and Non-Decisions. Existing ADR-001 through ADR-008 are unchanged.

- [ADR-009: Analysis Run semantics](0009-analysis-run-semantics.md) — AR-05-01
- [ADR-010: Dependency-graph execution](0010-dependency-graph-execution.md) — AR-05-02
- [ADR-011: Hybrid planning authority](0011-hybrid-planning-authority.md) — AR-05-03
- [ADR-012: Non-destructive Pack composition](0012-non-destructive-pack-composition.md) — AR-05-04
- [ADR-013: Partial-success execution semantics](0013-partial-success-execution-semantics.md) — AR-05-05
- [ADR-014: Retry and Rerun separation](0014-retry-and-rerun-separation.md) — AR-05-06
- [ADR-015: Budget as a first-class runtime constraint](0015-budget-as-a-first-class-runtime-constraint.md) — AR-05-07
- [ADR-016: Mandatory provenance core](0016-mandatory-provenance-core.md) — AR-05-08
- [ADR-017: Controlled dynamic plan expansion](0017-controlled-dynamic-plan-expansion.md) — AR-05-09
- [ADR-018: Human-editable AI plans](0018-human-editable-ai-plans.md) — AR-05-10
- [ADR-019: Human intervention during execution](0019-human-intervention-during-execution.md) — AR-05-11
- [ADR-020: Policy-controlled autonomy](0020-policy-controlled-autonomy.md) — AR-05-12
- [ADR-021: Separate human Assessments from Findings](0021-separate-human-assessments-from-findings.md) — AR-05-13
- [ADR-022: Explicit Resolution and configurable resolution authority](0022-explicit-resolution-and-configurable-resolution-authority.md) — AR-05-14

## Process and Numbering

Use sequential filenames `NNNN-short-title.md` and titles `ADR-NNN: Title`. Preserve an accepted record's historical rationale when direction changes; document the replacement in a new ADR and link the superseded decision. Update affected architecture text and `OPEN QUESTION` markers only when a decision actually resolves their scope. Editorial clarification does not settle a separate open choice.

These records use a lightweight format. Non-Decisions must state which related schemas, algorithms, technologies, permissions, or other choices remain unresolved. No database, programming language, graph product, Vector Store, AI platform, framework, storage product, or deployment technology is selected by these records. Licensing and business-model questions remain open.

## Template

```markdown
# ADR-NNN: Title

Status: Proposed | Accepted | Rejected | Superseded

Historical basis or decision context:

## Context

## Decision

## Rationale

## Consequences

### Positive

### Trade-offs

## Non-Decisions

## Related Architecture
```

## Explicitly Unresolved Topics

- **OPEN QUESTION:** Which Packs or components may create Claims, and under what extraction, derivation, refinement, and review responsibilities?
- **OPEN QUESTION:** Formal Claim schemas, Evidence locators, Event and projection representations, temporal models, and equivalence handling.
- **OPEN QUESTION:** Pack formats, composition/conflict-resolution algorithms, selection algorithms, exact General Intelligence activation policy, Evaluation protocols, baselines, and final scoring thresholds. v0.5 accepts controlled proposal/validation boundaries, not those algorithms.
- **OPEN QUESTION:** Entity Resolution algorithms and review criteria, permission enforcement, and isolation/sandboxing implementation.
- **OPEN QUESTION:** Detailed Plan Revision/Rerun boundaries, dependency/output and partial-input contracts, concurrent/in-flight intervention, policy precedence, retry/external-effect mechanisms (including idempotency, deduplication, compensation, transaction coordination, late responses, and delivery semantics), budget accounting/reservations, review governance, audit retention/reproducibility tiers, and stale-result/downstream invalidation semantics.
- **OPEN QUESTION:** Future physical storage/retrieval, technology selection, licensing, and business decisions.
