# ADR-005: Competing Interpretations may coexist

Status: Accepted

Historical basis: v0.1 source/Interpretation separation; v0.3 competing analytical views. Recorded during the Architecture v0.3 consistency review; this ADR documents an existing decision rather than resolving a new question.

## Context

General and specialised analysis may differ because of inputs, role semantics, identity decisions, time, or domain rules rather than a simple right/wrong distinction.

## Decision

- General and specialised Packs may produce different Interpretations; none automatically overwrites another.
- Inputs, Evidence, Entity Resolution decisions, temporal scope, rules, assumptions, producer versions, model/configuration where applicable, and Evaluation status remain visible.
- Comparison retains the contexts of the views being compared. Conflicts may themselves become the subject of further traceable analysis.
- Human Review can assess an Interpretation without erasing alternatives or creating global Core truth.

## Consequences

### Positive

Alternative explanations and specialised refinements can be compared without destroying their analytical histories.

### Trade-offs

Users must assess scope and meaning; a single unqualified answer cannot represent every competing view.

## Non-Decisions

- No final comparison contract, Interpretation-selection algorithm, precedence rule, database, or user-interface design is selected.
- No universal confidence or truth score is defined.
- Claim refinement and derived Claim versus Interpretation remain OPEN QUESTION.

## Related Architecture

- [knowledge-architecture.md](../knowledge-architecture.md)
- [core-concepts.md](../core-concepts.md)
- [provenance-evidence.md](../provenance-evidence.md)
