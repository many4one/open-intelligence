# ADR-027: Provenance-preserving internal reuse

Status: Accepted

Decision context: Architecture v0.6 simplification pass.

Historical relationship: Extends Run separation and Provenance constraints; preserves ADR-014 Retry/Rerun and ADR-016 mandatory Provenance. Reuse is explicitly constrained by the dependency-change semantics accepted in ADR-029.

## Context

A new Run for a mandate change should not force physical duplication or needless recomputation, but reuse can conceal earlier context if it is unrecorded.

## Decision

- New Run does not mean recompute everything. Runtime may internally reuse safe, valid prior inputs and intermediate artifacts without physical duplication.
- Examples include captured originals, OCR, deterministic parsing, embeddings, normalized records, resolved/proposed entities, and other intermediate results. These examples select no technology or universal reuse entitlement.
- Validity is assessed for the new mandate, actual inputs/versions, applicable permissions/restrictions, configuration/dependencies, and relevant identity/temporal context. Relevant dependency changes may make a prior artifact stale for the intended later context under ADR-029; stale artifacts must not silently be reused as current. Prior derived results do not become true merely through reuse.
- Reuse retains original producer and execution/Evidence Provenance and identifies the consuming Run and reuse decision. A reused artifact must not appear freshly recomputed; historical outputs are not modified to fit a new Run.
- ADR-029 establishes contextual staleness and dependency-aware downstream propagation, distinct from supersession, historical validity, and failed execution. New Runs do not invalidate everything automatically; only relevant dependencies guide reuse/currentness assessment. Reuse decisions retain the changed context and relevant dependency basis with Provenance.
- Core invalidation semantics are decided; detailed propagation, dependency/cache invalidation, hashing, and semantic reuse mechanisms remain internal runtime concerns. Recompute may be selective or deferred; stale historical artifacts remain unchanged and currentness/completeness limitations must be visible.

## Rationale

Logical analysis isolation can coexist with efficient execution when reuse is attributable and valid under current constraints.

## Consequences

### Positive

Historical comparison and resource efficiency do not require duplicate content or hidden provenance changes.

### Trade-offs

Reuse is conditional; limitations or invalid context may require recomputation, and an earlier assessment cannot be assumed current.

## Non-Decisions

Core stale/downstream invalidation semantics are decided in ADR-029. Detailed reuse/cache/invalidation algorithms, dependency representations/contracts, hashing, storage, duplication strategy, validity assessment methods, recomputation policy/scheduling, and retention periods remain OPEN QUESTION. No embedding model, Vector Store, or Entity Resolution algorithm is selected.

No implementation technology, detailed schema/API, deployment arrangement, licence, pricing, or product choice is introduced.

## Related Architecture

- [ADR-014](0014-retry-and-rerun-separation.md)
- [ADR-016](0016-mandatory-provenance-core.md)
- [ADR-029: Dependency-aware stale and downstream invalidation semantics](0029-dependency-aware-stale-and-invalidation-semantics.md)
- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md)
- [Overall Architecture](../overall-architecture.md)
- [Vision](../vision.md)
- [Provenance and Evidence](../provenance-evidence.md)
