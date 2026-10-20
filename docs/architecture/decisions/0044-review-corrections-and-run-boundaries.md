# ADR-044: Review Corrections and Run Boundaries

Status: Accepted

Decision context: Architecture v0.9. Confirmed owner decision: **4B — Review Corrections and Run Boundaries**.

Historical relationship: Extends review/knowledge-history responsibilities under ADR-008/021/022 without changing ADR-024's one immutable analytical mandate per started Run. Preserves ADR-025's bounded adaptation, ADR-027's attributable reuse, ADR-029's contextual staleness, ADR-030 contracts, ADR-034's separate recalculation authority, and ADR-035/040's current access and retention requirements. Earlier runtime scoped supersessions remain in force; no in-Run analytical Plan Revisions are restored.

## Context

A human may correct an identity match, reconsider a Finding, or change a scoped determination after analytical work has executed. Treating every review as a Run would be unnecessary; inserting a material correction into a historical Run would conceal its original basis. Correction history, dependency impact and permission to perform renewed analysis need distinct responsibilities.

## Decision

- Corrections, reconsiderations, Assessments and Resolutions create attributable review or knowledge-history changes. Review activity alone does not automatically create a new Analysis Run, rewrite immutable analytical artifacts, or settle open Claim-writing authority.
- If an accepted correction materially changes analytical assumptions, identity decisions, relevant inputs, scope, parameters or downstream decisions and renewed analysis is required, that analysis must use a new linked Run under ADR-024. A material change cannot be inserted as an in-Run analytical Plan Revision or disguised as a Retry of unchanged work.
- The previous Run retains its actual historical meaning and execution context, including the input and identity/review basis actually used, subject to applicable retention and access rules. The new Run identifies relevant prior work and the reason for renewed analysis rather than overwriting the earlier outputs or mandate.
- Valid compatible work may be reused under ADR-027/029/034 with original producer and consuming-Run attribution, relevant dependency compatibility, current authorization and ADR-030 consumption contracts. A new Run does not imply physical duplication or complete recomputation.
- Dependent results may become stale for a particular consuming context without being retroactively rewritten, automatically superseded, or described as failed execution. Impact assessment follows relevant dependencies; unknown dependency extent remains explicit rather than proving work unaffected.
- A human review decision does not itself authorize recalculation. Current permissions, binding restrictions, validated contracts, resources and policy govern whether renewed analysis is permitted, initiated, proposed, deferred or blocked under ADR-034. Impact, reuse validity, recomputation need, authorization and scheduling remain separate concerns.
- Authorized adaptations that do not materially change the existing mandate remain governed by ADR-025. This flexibility cannot silently incorporate a material correction or alter the analytical basis of already executed work.
- In-flight or concurrent corrections must not be silently inserted into already executed analytical work. Preserve the target/version and review/knowledge context actually consumed, the correction and its timing, impact/deferral reasons, authority and any linked new Run under ADR-016. Detailed coordination remains open without weakening the immutable-mandate boundary.
- Permissible historical accountability coexists with current restrictions, withdrawal and deletion under ADR-040. Append-only principles do not authorize retaining protected content or metadata contrary to applicable requirements.

## Rationale

Separating review history from analytical execution avoids unnecessary Runs while preserving a stable basis for material renewed analysis. Dependency-aware reuse retains efficiency without disguising earlier work as corrected or freshly executed.

## Consequences

### Positive

Human corrections can improve current knowledge and review context while completed analyses remain attributable. Authorized linked reanalysis can selectively reuse unaffected work and explicitly address dependent conclusions.

### Trade-offs

An accepted correction may leave downstream analysis stale or deferred when new execution is unauthorized or resources are insufficient. Incomplete dependency information and concurrent changes can limit certainty about impact.

## Non-Decisions

- **OPEN QUESTION:** Detailed dependency propagation, concurrency handling, review-triggered recalculation scheduling, mandate materiality algorithms, technical state coordination, and concurrent/in-flight cancellation.
- **OPEN QUESTION:** Review/knowledge correction representations, detailed Claim creation/domain review authority, and retention/audit/deletion implementation.
- No new Run-boundary model, automatic recalculation permission, state machine, transaction mechanism, schema, API, implementation technology, commercial model, licensing or pricing decision is selected.

## Related Architecture

- [ADR-008: Entity Resolution decisions are reversible and traceable](0008-entity-resolution-decisions-are-reversible-and-traceable.md)
- [ADR-016: Mandatory provenance core](0016-mandatory-provenance-core.md)
- [ADR-024: One analytical mandate per Run](0024-one-analytical-mandate-per-run.md)
- [ADR-025: Mandate-bounded adaptive execution](0025-mandate-bounded-adaptive-execution.md)
- [ADR-027: Provenance-preserving internal reuse](0027-provenance-preserving-internal-reuse.md)
- [ADR-029: Dependency-aware stale and downstream invalidation semantics](0029-dependency-aware-stale-and-invalidation-semantics.md)
- [ADR-030: Dependency and Output Contracts](0030-dependency-and-output-contracts.md)
- [ADR-034: Dependency-Aware Recalculation Control](0034-dependency-aware-recalculation-control.md)
- [ADR-040: Revocation and Derived Information Lifecycle](0040-revocation-and-derived-information-lifecycle.md)
- [Human Review and Collaboration](../human-review-and-collaboration.md)
- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md)
- [Provenance and Evidence](../provenance-evidence.md)
