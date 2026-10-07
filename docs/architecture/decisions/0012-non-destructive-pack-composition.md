# ADR-012: Non-destructive Pack composition

Status: Accepted

Decision reference: AR-05-04 — Architecture v0.5.

## Context

Combining Packs in one mutable final-result record would obscure competing interpretations and the producer of each conclusion.

## Decision

- Each Intelligence Pack must produce its own independently attributable outputs retaining Pack identity and exact Pack version.
- Pack-produced analytical artifacts are append-only. A Pack must not destructively modify or overwrite another Pack's outputs.
- Packs may consume/reference previous outputs, support or contradict findings, derive new findings, and produce Interpretations over multiple prior outputs.
- Consolidation and ranking are new attributable outputs, not a mutable final truth. This decision does not grant all Packs permission to persist Claims or verify Evidence.

## Rationale

Attribution and disagreement are essential to traceability, independent Evaluation, and the truth-neutral Core.

## Consequences

### Positive

Comparative analysis and private ranking preserve Community Pack outputs and Evidence history.

### Trade-offs

Consumers must choose scoped Interpretations and inspect provenance rather than assume one final authoritative output.

## Non-Decisions

Claim creation responsibilities, semantic duplicate handling, conflict-resolution algorithms, and final output schemas remain OPEN QUESTION. No storage or composition technology is selected.

This decision selects no implementation technology, detailed schema/API, licensing terms, pricing, or business model.

## Related Architecture

Related concepts and dependencies: Intelligence Pack identity/version; Claim/Evidence; Finding; Interpretation; ADR-001; ADR-005; ADR-006.

- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md)
- [Overall Architecture](../overall-architecture.md)
- [Core Concepts](../core-concepts.md)
- [Provenance and Evidence](../provenance-evidence.md)
