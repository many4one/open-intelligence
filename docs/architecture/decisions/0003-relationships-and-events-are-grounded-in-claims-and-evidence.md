# ADR-003: Relationships and Events are grounded in Claims and Evidence

Status: Accepted

Historical basis: v0.1 Provenance requirements; v0.3 graph projections and Event grounding. Recorded during the Architecture v0.3 consistency review; this ADR documents an existing decision rather than resolving a new question.

## Context

Network and Event representations can appear factual even when their source assertions are disputed, qualified, or time-limited.

## Decision

- Relationships are not unsupported Core facts. Relationship views or projections remain traceable through Claim(s) → Evidence → Fragment → Document → Source.
- Events are described or supported by Claims and Evidence, including occurrence, participants, and temporal context.
- Multiple Claims may support, contradict, constrain, or temporally qualify a Relationship or Event. Conflicts and uncertainty remain visible.
- Entity references may be used during Claim proposal. The conceptual dependencies do not mandate a sequential pipeline or physical storage representation.

## Consequences

### Positive

Graph and Event analysis preserves the basis of each representation and permits competing historical views.

### Trade-offs

Views must retain membership, identity, temporal, and selection context rather than expose unexplained edges or occurrences.

## Non-Decisions

- No graph database, graph product, storage architecture, projection algorithm, or final Event/Relationship schema is selected.
- Event identity, temporal representation, and formal projection contracts remain OPEN QUESTION.
- This ADR does not assign Claim-writing responsibilities to Packs.

## Related Architecture

- [knowledge-architecture.md](../knowledge-architecture.md)
- [overall-architecture.md](../overall-architecture.md)
- [core-concepts.md](../core-concepts.md)
- [provenance-evidence.md](../provenance-evidence.md)
