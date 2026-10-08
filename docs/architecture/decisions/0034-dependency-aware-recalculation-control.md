# ADR-034: Dependency-Aware Recalculation Control

Status: Accepted

Decision context: Architecture v0.7. Accepted owner decisions: **4C — Dependency-Aware Recalculation** and **9C — Policy-Controlled Recalculation**.

Historical relationship: Extends ADR-027/029's compatible reuse and contextual staleness with recalculation-control responsibilities. Preserves ADR-024's immutable mandate, ADR-025's in-scope adaptation, ADR-014's Retry/Rerun separation, and ADR-016's mandatory Provenance. It does not reinterpret ADR-029 as unconditional recomputation.

## Context

Detecting a dependency change does not itself authorize new execution or prove that all earlier work must be repeated. Control must distinguish dependency impact, reuse validity, recomputation need, authority, and scheduling while preventing cascading Runs and preserving history.

## Decision

- Runtime must be able to identify affected downstream work through relevant declared or reconstructable dependencies when context changes. Distinguish unaffected results, potentially affected results, stale-for-a-specific-consuming-context results, recomputed/replacement results, and historical results retained without recomputation. These are semantic distinctions, not a final state vocabulary or an exhaustive dependency list. Production order alone is not a dependency.
- Incomplete dependency knowledge must remain visible; it does not establish that an output is unaffected or reusable. Changed Source/input context, Entity Resolution, upstream output, component/Pack versions, analytical parameters/decisions, or temporal context may affect dependent work without affecting unrelated results.
- Keep distinct responsibilities for detecting/reporting impact; assessing validity for reuse; determining recomputation need; authorizing a new Run where required; selecting compatible reusable work; and scheduling or deferring affected computation. An impact report, stale designation, or AI recommendation is not execution authority.
- Recalculation may be automatically initiated, proposed for approval, deferred, or explicitly requested according to authorized policy. Every route respects binding contracts, permissions and data restrictions, selected Pack boundaries, accepted resources, and Control Policy. Automatic action cannot bypass required validation, approval, or immutable mandates.
- Material changes to mandate, relevant inputs, or downstream analytical decisions require a new linked Run under ADR-024, including policy-authorized automatic recalculation. Only analytically immaterial adaptation already covered by the mandate may remain within the Run under ADR-025. Recalculation is not disguised as a Retry or in-Run analytical Plan Revision.
- New Runs do not invalidate all earlier artifacts and do not require physical duplication or complete recomputation. Reuse under ADR-027/029 requires compatible relevant dependencies, analytical context, permissions/restrictions, and the consuming contract. Stale or uncertain-for-reuse artifacts must not silently appear current; historical use must be explicit rather than substitute for required current work.
- Recalculation produces new attributable outputs, never retroactive mutation of historical Findings, Claims, Evidence, Interpretations, derived results, Steps/Attempts, Assessments, or Resolutions. Contextual staleness is not explicit scoped supersession, failed execution, historical deletion, or a Core truth verdict. Replacement relationships must be explicit where applicable.
- Recompute only as authorized and needed; unaffected work may be reused, affected work may be deferred or omitted with visible limitations, and stale historical material may remain unchanged. Avoid unnecessary recomputation and duplicated execution. Repeated changes must not cause uncontrolled cascading Runs or resource consumption; policy and resource boundaries apply to both Run creation and resulting work, without selecting a coordination algorithm.
- Preserve dependency changes and known gaps, affected-work assessment, reuse validity/contract basis, recomputation/deferral/omission reasons, actor or component, policy/approval and authority, resource impact, original producing context, consuming context, and new-Run relationships. Users can receive an understandable change/impact/limitation summary while precise dependency and execution history remains inspectable.

## Rationale

Dependency-aware impact and policy-controlled execution are separate gates. This preserves valid reusable work, stable analytical authority, and historical traceability without uncontrolled repeated computation.

## Consequences

### Positive

Changed context leads to selective, attributable recalculation instead of blanket invalidation or hidden stale reuse. Automatic and human-requested workflows share the same authority boundaries.

### Trade-offs

Incomplete dependencies or denied authorization can leave current analysis unresolved. Frequent changes require bounded control, and deferral can limit current coverage even while useful historical outputs remain available.

## Non-Decisions

- **OPEN QUESTION:** Dependency representation, affected-work assessment methods, propagation/traversal algorithms, semantic reuse tests, cache/hash/invalidation mechanisms, and concrete scheduling/coordination of recomputation or repeated changes.
- **OPEN QUESTION:** Exact recalculation triggers, policy configurations/precedence, approval thresholds, and domain-specific validity criteria. Policy-controlled initiation and the distinct control responsibilities are decided.
- Detailed output/partial-input representations, concurrent intervention, external-effect/idempotency mechanisms, resource accounting/reservations, review governance, audit retention, and persistence remain open.
- No scheduler, queue, cache product, storage technology, schema, API, permission hierarchy, specialized subsystem, or commercial decision is selected.

## Related Architecture

- [ADR-014: Retry and Rerun separation](0014-retry-and-rerun-separation.md)
- [ADR-024: One analytical mandate per Run](0024-one-analytical-mandate-per-run.md)
- [ADR-025: Mandate-bounded adaptive execution](0025-mandate-bounded-adaptive-execution.md)
- [ADR-027: Provenance-preserving internal reuse](0027-provenance-preserving-internal-reuse.md)
- [ADR-029: Dependency-aware stale and downstream invalidation semantics](0029-dependency-aware-stale-and-invalidation-semantics.md)
- [ADR-030: Dependency and Output Contracts](0030-dependency-and-output-contracts.md)
- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md#dependency-aware-recalculation-control)
- [Provenance and Evidence](../provenance-evidence.md)
- [Architecture Roadmap](../architecture-roadmap.md)
