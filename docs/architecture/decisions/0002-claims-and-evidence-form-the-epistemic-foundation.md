# ADR-002: Claims and Evidence form the epistemic foundation

Status: Accepted

Historical basis: v0.1 Evidence First and unchanged Raw Sources; v0.3 Claim/Evidence foundation. Recorded during the Architecture v0.3 consistency review; this ADR documents an existing decision rather than resolving a new question.

## Context

A source assertion and an analytical conclusion need different meanings and traceable connections. A plausible output or source citation alone is insufficient.

## Decision

- Claims represent assertions. Evidence connects them to concrete Source, Document-version, and Fragment contexts.
- Evidence may support, contradict, qualify, or provide context for a Claim; it is not an automatic truth verdict.
- Source assertions and Open Intelligence Interpretations remain distinguishable; Interpretations retain their reasoning and inputs.
- Raw Sources are not overwritten. Transformations and corrections preserve references to the original versions.

## Consequences

### Positive

Outputs can be checked against original locations while extraction errors and contradictions remain visible.

### Trade-offs

Correct attribution and complete Evidence chains require contextual information; a link alone cannot establish truth.

## Non-Decisions

- No final Claim schema, Evidence format, locator format, integrity implementation, or persistence technology is selected.
- Which Packs or components may create Claims, under what extraction, derivation, refinement, and review responsibilities, remains OPEN QUESTION.
- No universal Evidence-quality formula or source-reliability score is adopted.

## Related Architecture

- [knowledge-architecture.md](../knowledge-architecture.md)
- [provenance-evidence.md](../provenance-evidence.md)
- [core-concepts.md](../core-concepts.md)
