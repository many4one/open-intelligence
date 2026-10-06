# ADR-008: Entity Resolution decisions are reversible and traceable

Status: Accepted

Historical basis: v0.1 reviewable identity assignment; v0.3 reversible resolution history. Recorded during the Architecture v0.3 consistency review; this ADR documents an existing decision rather than resolving a new question.

## Context

Similar names and shared addresses can suggest identity but do not prove it. Later Evidence may invalidate an accepted match.

## Decision

- Entity Resolution is not an irreversible mutation that destroys earlier references.
- Candidate identities, matching signals, Evidence, confidence/uncertainty, producer context, review, and accepted or rejected decisions remain traceable.
- Merge and split decisions must be reviewable and reversible; new Evidence may trigger reconsideration.
- Original Claims, Evidence, Source references, and historical results are preserved.
- Historical analyses identify the resolution state used at the time, even when later analytical views adopt a revised state.

## Consequences

### Positive

Mistaken identity decisions can be reconsidered while original assertions and earlier analytical reasoning remain available.

### Trade-offs

Revised identity views require explicit history and dependent-view context rather than silent reassignment.

## Non-Decisions

- No Entity Resolution algorithm, matching threshold, universal confidence formula, Entity schema, or storage technology is selected.
- Exact resolution-state representation, review criteria, and merge/split implementation remain OPEN QUESTION.
- Acceptance of identity does not confirm every Claim concerning that Entity.

## Related Architecture

- [knowledge-architecture.md](../knowledge-architecture.md)
- [core-concepts.md](../core-concepts.md)
- [provenance-evidence.md](../provenance-evidence.md)
