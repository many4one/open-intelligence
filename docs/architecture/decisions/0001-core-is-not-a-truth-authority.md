# ADR-001: Core is not a truth authority

Status: Accepted

Historical basis: v0.1 separation of information layers; explicit v0.3 epistemic boundary. Recorded during the Architecture v0.3 consistency review; this ADR documents an existing decision rather than resolving a new question.

## Context

Contradictory Sources and analytical methods can yield incompatible Claims and conclusions. Managing their history must not turn the Core into an arbiter of universal truth.

## Decision

- The Core manages knowledge objects, history, Provenance, and references; it does not automatically declare any Claim globally true.
- Contradictory Claims may coexist without deletion or overwriting to resolve disagreement.
- A consolidated or current knowledge state is a scoped Interpretation with identifiable inputs, method, assumptions, and temporal context.
- Human Review records an attributed decision and history; it does not create globally immutable Core truth.

## Consequences

### Positive

Traceability and disagreement remain available for investigation and later reconsideration.

### Trade-offs

Consumers must identify the Interpretation and context they use rather than assume one authoritative current record.

## Non-Decisions

- No database, storage architecture, Claim schema, source-ranking formula, or universal truth-resolution algorithm is selected.
- Claim creation responsibilities and Interpretation selection mechanisms remain OPEN QUESTION.

## Related Architecture

- [knowledge-architecture.md](../knowledge-architecture.md)
- [core-concepts.md](../core-concepts.md)
- [overall-architecture.md](../overall-architecture.md)
