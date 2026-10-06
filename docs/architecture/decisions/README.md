# Architecture Decision Records – Architecture v0.3

## Purpose and Decision Boundaries

ADRs record accepted architectural principles, their rationale, consequences, and explicit Non-Decisions. The records below capture decisions already established in Architecture v0.1 through v0.3; documenting them does not introduce implementation or product choices.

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

## Consequences

### Positive

### Trade-offs

## Non-Decisions

## Related Architecture
```

## Explicitly Unresolved Topics

- **OPEN QUESTION:** Which Packs or components may create Claims, and under what extraction, derivation, refinement, and review responsibilities?
- **OPEN QUESTION:** Formal Claim schemas, Evidence locators, Event and projection representations, temporal models, and equivalence handling.
- **OPEN QUESTION:** Pack formats, composition/conflict-resolution rules, selection and activation policies, Evaluation protocols, baselines, and final scoring thresholds.
- **OPEN QUESTION:** Entity Resolution algorithms and review criteria, permission enforcement, and isolation/sandboxing implementation.
- **OPEN QUESTION:** Future physical storage/retrieval, technology selection, licensing, and business decisions.
