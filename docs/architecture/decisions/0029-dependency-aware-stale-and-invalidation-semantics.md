# ADR-029: Dependency-aware stale and downstream invalidation semantics

Status: Accepted

Decision context: Architecture v0.6.

Historical relationship: Completes the combined v0.6 Run-boundary and dependency-change decision area. Extends ADR-024 and ADR-025 and constrains internal reuse under ADR-027; it also resolves the semantic question left open in historical ADR-019. It does not restore in-Run analytical Plan Revisions or supersede historical-output preservation.

## Context

A new Run for a material analytical change establishes a stable mandate, but does not by itself determine which earlier artifacts remain valid for that Run. Treating all older outputs as current risks reusing results derived from changed context; treating every later output as stale risks indiscriminate invalidation and recomputation. The architecture needs explicit semantics independent of technical propagation or caching mechanisms.

## Decision

### Immutable Historical Outputs

A previously produced artifact remains a historical record of the context in which it was created. An upstream change must not delete, rewrite, or retroactively modify an earlier Finding, Claim, Interpretation, derived artifact, Step result, Evidence reference, or other analytical output. Stale does not mean historically invalid or deleted. Historical attribution is not a declaration that the original assertion or conclusion is true.

### Contextual Staleness

An artifact may become stale for future analytical use when a dependency relevant to its validity has changed for the intended context. Staleness is relative to that analytical context, not a global mutable truth status on the artifact. Dependencies may include changed/superseded source or input data, Entity Resolution, an upstream Finding or Interpretation, Pack/component versions, analytical parameters, relevant human analytical decisions, temporal context, or other dependencies whose semantics affect the result. This is not a universal exhaustive dependency list.

Change to an upstream output means a new output, decision, version, or relevant context, not permission to mutate the historical artifact. An artifact that is stale for one later context may still be appropriate for historical comparison or another compatible context when that use is explicit.

### Dependency-aware Downstream Propagation

Staleness must propagate only through relevant declared or reconstructable dependencies. Production order alone does not establish dependency: artifacts are not stale merely because they were produced later. Runtime must support determining which downstream artifacts are unaffected, potentially affected, stale for future reuse, or recomputed/replaced by new outputs where required. These are conceptual distinctions, not a final state vocabulary, propagation algorithm, or universal validity formula.

Uncertain or incomplete dependency information must remain visible; uncertainty must not silently be interpreted as proof that an artifact is unaffected or current.

### Separate Historical, Stale, Superseded, and Execution Outcomes

- **Historical output** records what was actually produced under the earlier context.
- **Stale** means it is no longer safe to assume current validity for a later analytical context because relevant dependencies changed.
- **Superseded** is an explicit semantic/history relationship in which an artifact or decision replaces another for a defined scope.
- **Invalid/failed execution** describes a Runtime/execution outcome, not contextual currentness.

Staleness does not automatically imply supersession or a failed execution. Recomputing produces a new output; any supersession relationship must be explicit and scoped. Earlier outputs, competing Interpretations, Assessments, and Resolutions retain their history. Later reuse assessment does not retroactively fail a completed Run or declare its outputs universally false.

### New Runs, Reuse, and Selective Recomputation

A material analytical change creates a new linked Run under ADR-024. That new Run does not automatically invalidate all artifacts from the previous Run. Runtime must assess relevant dependencies and whether prior artifacts remain compatible with the new mandate and actual execution context before reuse. ADR-025's in-scope adaptive execution remains permitted; this decision neither enlarges its mandate nor authorizes changed analytical work inside the old Run.

Reuse under ADR-027 is permitted only when relevant validity dependencies remain compatible with the intended context. An artifact depending on changed upstream context must not silently be reused as current. A historical reference may remain useful when explicitly identified as such; it is not a substitute for a current result.

Recomputation is not unconditional. Runtime may recompute affected work, retain stale historical artifacts unchanged, defer recomputation, report incomplete/currentness limitations, and reuse unaffected upstream/intermediate artifacts. Recomputed or replacement results are new attributable outputs, without requiring physical duplication of prior data. Exact recomputation policy and scheduling remain OPEN QUESTION.

### Provenance and Human Understanding

Mandatory Provenance must make it possible to understand the dependency change that caused or may have caused staleness, the relevant downstream relationships, and why reuse, recomputation, deferral, or non-recomputation occurred. It must identify what was reused, what was recomputed, what remained stale or potentially affected, and the original producing Run, execution context, inputs, and outputs together with the consuming analytical context. Uncertainty and known limitations remain attributable.

These are traceability requirements, not a new persisted stale-status object or schema. Assessing later currentness must preserve original producer/Evidence Provenance and independent human decision history. The human-facing model may summarize the change, relevant impact, reused work, and limitations; advanced inspection retains precise dependency and history context. Simple for humans, precise internally remains in force.

## Rationale

Run boundaries and the semantic consequences of dependency changes belong together: a new mandate gives analysis a stable context, while dependency-aware assessment determines what earlier work can safely contribute. Contextual staleness protects both historical accuracy and future analytical validity without turning the Core into a truth authority.

## Consequences

### Positive

Reuse and recomputation can be selective, explainable, and consistent with immutable historical outputs. Unaffected work need not be discarded, and stale results cannot silently appear current. Disagreement, prior decisions, and original execution history remain available for comparison under retention/access policy.

### Trade-offs

Incomplete dependency information can leave currentness uncertain and limit reuse. Some work may remain stale or deferred rather than yield a complete current analysis; those limitations must be reported.

## Non-Decisions

- **OPEN QUESTION:** Detailed dependency/output contracts, partial-input rules, dependency representation, final state vocabulary, propagation algorithms, and validity assessment methods.
- **OPEN QUESTION:** Cache/dependency invalidation mechanisms, hashing, semantic reuse, recomputation policy/scheduling, persistence/cache/storage implementation, and retention periods.
- Concurrent intervention, policy precedence, retry/idempotency/external-effect mechanisms, detailed resource accounting/reservations, review governance, and audit retention remain unresolved.
- No schema, database, queue, cache product, API, implementation technology, commercial pricing, or business-model choice is introduced.

## Related Architecture

- [ADR-024: One analytical mandate per Run](0024-one-analytical-mandate-per-run.md)
- [ADR-025: Mandate-bounded adaptive execution](0025-mandate-bounded-adaptive-execution.md)
- [ADR-027: Provenance-preserving internal reuse](0027-provenance-preserving-internal-reuse.md)
- [ADR-016: Mandatory provenance core](0016-mandatory-provenance-core.md)
- [ADR-019: Historical intervention decision and deferred semantic question](0019-human-intervention-during-execution.md)
- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md)
- [Provenance and Evidence](../provenance-evidence.md)
- [Core Concepts](../core-concepts.md)
- [Architecture Roadmap](../architecture-roadmap.md)
