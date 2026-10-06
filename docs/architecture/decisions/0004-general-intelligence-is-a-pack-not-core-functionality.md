# ADR-004: General Intelligence is an Intelligence Pack, not Core functionality

Status: Accepted

Historical basis: v0.2 single Pack model and host grants; v0.3 General Intelligence boundary. Recorded during the Architecture v0.3 consistency review; this ADR documents an existing decision rather than resolving a new question.

## Context

Domain-independent baseline analysis is useful, but general consolidation must not acquire authority merely because it is available by default.

## Decision

- General Intelligence is outside the Core and uses the same Intelligence Pack model as specialised Packs.
- It has no special epistemic authority or authority over specialised Packs. Specialised Packs may produce alternative or more precise Interpretations.
- It is versioned, evaluable, permission-controlled, and subject to the same Provenance, privacy, and Evaluation requirements as other Packs.
- “Default” means a generally available baseline Pack for domain-independent analysis, not automatic activation for every analysis, mandatory membership of every composition, privileged trust, or unrestricted permissions.
- A future Pack selection mechanism may assess its usefulness for a task; not every analysis must run it.

## Consequences

### Positive

General analysis remains replaceable, comparable, and accountable under ordinary Pack boundaries.

### Trade-offs

Availability does not guarantee that the baseline is suitable, evaluated, or beneficial for every task.

## Non-Decisions

- Exact activation and selection policy remains OPEN QUESTION; no Pack-selection algorithm is selected.
- Initial baseline scope, benchmark coverage, Claim creation responsibilities, and final Pack format remain OPEN QUESTION.
- No AI provider, model, framework, permission enforcement, or sandbox implementation is selected.

## Related Architecture

- [knowledge-architecture.md](../knowledge-architecture.md)
- [intelligence-pack-model.md](../intelligence-pack-model.md)
- [overall-architecture.md](../overall-architecture.md)
- [evaluation-system.md](../evaluation-system.md)
