# ADR-027: Provenance-preserving internal reuse

Status: Accepted

Decision context: Architecture v0.6 simplification pass.

Historical relationship: Extends Run separation and Provenance constraints; preserves ADR-014 Retry/Rerun and ADR-016 mandatory Provenance.

## Context

A new Run for a mandate change should not force physical duplication or needless recomputation, but reuse can conceal earlier context if it is unrecorded.

## Decision

- New Run does not mean recompute everything. Runtime may internally reuse safe, valid prior inputs and intermediate artifacts without physical duplication.
- Examples include captured originals, OCR, deterministic parsing, embeddings, normalized records, resolved/proposed entities, and other intermediate results. These examples select no technology or universal reuse entitlement.
- Validity is assessed for the new mandate, actual inputs/versions, applicable permissions/restrictions, configuration/dependencies, and relevant identity/temporal context. Prior derived results do not become true merely through reuse.
- Reuse retains original producer and execution/Evidence Provenance and identifies the consuming Run and reuse decision. A reused artifact must not appear freshly recomputed; historical outputs are not modified to fit a new Run.
- Stale propagation, dependency/cache invalidation, hashing, and semantic reuse are internal runtime concerns, not the normal human model. Significant reuse limitations remain visible when needed for meaningful decisions.

## Rationale

Logical analysis isolation can coexist with efficient execution when reuse is attributable and valid under current constraints.

## Consequences

### Positive

Historical comparison and resource efficiency do not require duplicate content or hidden provenance changes.

### Trade-offs

Reuse is conditional; limitations or invalid context may require recomputation, and an earlier assessment cannot be assumed current.

## Non-Decisions

Detailed reuse/cache/invalidation algorithms, hashing, storage, duplication strategy, dependency contracts, validity formulas, and retention periods remain OPEN QUESTION. No embedding model, Vector Store, or Entity Resolution algorithm is selected.

No implementation technology, detailed schema/API, deployment arrangement, licence, pricing, or product choice is introduced.

## Related Architecture

- [ADR-014](0014-retry-and-rerun-separation.md)
- [ADR-016](0016-mandatory-provenance-core.md)
- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md)
- [Overall Architecture](../overall-architecture.md)
- [Vision](../vision.md)
- [Provenance and Evidence](../provenance-evidence.md)
