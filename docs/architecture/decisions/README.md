# Architecture Decision Records – Architecture v0.8

## Purpose and Decision Boundaries

ADRs record accepted architectural principles, their rationale, consequences, and explicit Non-Decisions. ADR-001 through ADR-008 preserve decisions established in Architecture v0.1 through v0.3. ADR-009 through ADR-022 record the fourteen explicitly accepted Architecture v0.5 runtime and human-control decisions. ADR-023 through ADR-029 record v0.6's combined Run-boundary and dependency-change semantics with the human/internal-model simplification. None selects implementation technologies or product choices. Historical ADR-001 through ADR-022 are unchanged; the applicability table below explicitly identifies scoped supersession/refinement.

ADR-030 through ADR-034 record the nine explicitly accepted v0.7 decisions on dependency/output contracts, partial inputs, completeness, structured uncertainty, and recalculation control. ADR-001 through ADR-029 remain unchanged from the merged v0.6 baseline. Their historical Non-Decisions are resolved only to the conceptual extent specified by the new records; detailed mechanisms remain open.

ADR-035 through ADR-040 record the six explicitly accepted v0.8 decisions on retrieval, information access, security and privacy boundaries. ADR-001 through ADR-034 remain unchanged from the merged v0.7 baseline. v0.8 extends their constraints without superseding them; current applicability below distinguishes conceptual resolutions from still-open representations, algorithms, and enforcement. Owner decision identifiers are local to their architecture revision, so v0.7 and v0.8 uses of identifiers such as 1C denote different decisions.

The architecture distinguishes three categories:

1. **Accepted Architecture Decisions:** The indexed ADRs and their stated scope.
2. **Current architectural model and constraints:** The architecture documents explain concepts, dependencies, and examples consistent with those decisions.
3. **Explicit OPEN QUESTIONS:** Unresolved alternatives and details, not accepted decisions or implicit implementation assumptions.

An `OPEN QUESTION` in any architecture document, including an ADR's Non-Decisions, is explicitly not an accepted decision. `Status: Accepted` applies only to the Decision section and its scope; it does not accept an alternative listed as unresolved elsewhere. These ADRs do not exhaust every existing principle or make unindexed principles invalid.

## Status Terms

| Status | Meaning |
| --- | --- |
| Proposed | A decision proposal under discussion, not yet accepted |
| Accepted | An established decision within the record's stated scope |
| Rejected | A considered proposal that was not adopted; retained for context |
| Superseded | A previously accepted decision replaced by another referenced ADR |

## Accepted Decision Index

- [ADR-001: Core is not a truth authority](0001-core-is-not-a-truth-authority.md)
- [ADR-002: Claims and Evidence form the epistemic foundation](0002-claims-and-evidence-form-the-epistemic-foundation.md)
- [ADR-003: Relationships and Events are grounded in Claims and Evidence](0003-relationships-and-events-are-grounded-in-claims-and-evidence.md)
- [ADR-004: General Intelligence is an Intelligence Pack, not Core functionality](0004-general-intelligence-is-a-pack-not-core-functionality.md)
- [ADR-005: Competing Interpretations may coexist](0005-competing-interpretations-may-coexist.md)
- [ADR-006: Pack composition does not imply quality improvement](0006-pack-composition-does-not-imply-quality-improvement.md)
- [ADR-007: AI-generated Packs receive no privileged trust](0007-ai-generated-packs-receive-no-privileged-trust.md)
- [ADR-008: Entity Resolution decisions are reversible and traceable](0008-entity-resolution-decisions-are-reversible-and-traceable.md)

## Architecture v0.5 Historical Decision Index

The fourteen v0.5 references retain their sequential ADR identifiers and recorded Status: Accepted as the historical v0.5 state. Acceptance in that historical context does not make a clause superseded below a current requirement. All prior decision files and the `docs/architecture-v0.5` branch remain unchanged; current applicability is recorded explicitly rather than erasing earlier decisions.

- [ADR-009: Analysis Run semantics](0009-analysis-run-semantics.md) — AR-05-01
- [ADR-010: Dependency-graph execution](0010-dependency-graph-execution.md) — AR-05-02
- [ADR-011: Hybrid planning authority](0011-hybrid-planning-authority.md) — AR-05-03
- [ADR-012: Non-destructive Pack composition](0012-non-destructive-pack-composition.md) — AR-05-04
- [ADR-013: Partial-success execution semantics](0013-partial-success-execution-semantics.md) — AR-05-05
- [ADR-014: Retry and Rerun separation](0014-retry-and-rerun-separation.md) — AR-05-06
- [ADR-015: Budget as a first-class runtime constraint](0015-budget-as-a-first-class-runtime-constraint.md) — AR-05-07
- [ADR-016: Mandatory provenance core](0016-mandatory-provenance-core.md) — AR-05-08
- [ADR-017: Controlled dynamic plan expansion](0017-controlled-dynamic-plan-expansion.md) — AR-05-09
- [ADR-018: Human-editable AI plans](0018-human-editable-ai-plans.md) — AR-05-10
- [ADR-019: Human intervention during execution](0019-human-intervention-during-execution.md) — AR-05-11
- [ADR-020: Policy-controlled autonomy](0020-policy-controlled-autonomy.md) — AR-05-12
- [ADR-021: Separate human Assessments from Findings](0021-separate-human-assessments-from-findings.md) — AR-05-13
- [ADR-022: Explicit Resolution and configurable resolution authority](0022-explicit-resolution-and-configurable-resolution-authority.md) — AR-05-14

## Architecture v0.6 Run-boundary and Dependency-change Decisions

- [ADR-023: Simple for humans, precise internally](0023-simple-for-humans-precise-internally.md) — Status: Accepted
- [ADR-024: One analytical mandate per Run](0024-one-analytical-mandate-per-run.md) — Status: Accepted
- [ADR-025: Mandate-bounded adaptive execution](0025-mandate-bounded-adaptive-execution.md) — Status: Accepted
- [ADR-026: Meaningful plan control with optional technical inspection](0026-meaningful-plan-control-with-optional-technical-inspection.md) — Status: Accepted
- [ADR-027: Provenance-preserving internal reuse](0027-provenance-preserving-internal-reuse.md) — Status: Accepted
- [ADR-028: Resource ranges and bounded exploration policies](0028-resource-ranges-and-bounded-exploration-policies.md) — Status: Accepted
- [ADR-029: Dependency-aware stale and downstream invalidation semantics](0029-dependency-aware-stale-and-invalidation-semantics.md) — Status: Accepted

Architecture v0.6 decides the Run-boundary model and the semantic consequences of dependency changes together, while leaving technical invalidation mechanisms for later design. ADR-029 extends ADR-024/025 and constrains ADR-027: new Runs preserve historical outputs and assess relevant dependencies for selective reuse/recomputation; staleness is contextual and does not automatically imply supersession or failed execution.

## Architecture v0.7 Dependency, Uncertainty, and Recalculation Decisions

| Accepted ADR | Accepted owner decisions | Earlier scope extended |
| --- | --- | --- |
| [ADR-030: Dependency and Output Contracts](0030-dependency-and-output-contracts.md) | 1C — Contractually Defined Dependencies; 5C — Combined Contract Authority | ADR-010/011 dependency/validation responsibilities; contract boundaries in ADR-024/025/027/029 |
| [ADR-031: Adaptive Partial-Input Execution](0031-adaptive-partial-input-execution.md) | 2D — Adaptive Handling of Partial Inputs; 6C — Mandate-Bounded AI Flexibility | ADR-013 partial work and ADR-024/025 immutable-mandate/adaptation limits |
| [ADR-032: Completeness and Execution Outcome Separation](0032-completeness-and-execution-outcome-separation.md) | 7C — Separate Execution Outcomes and Completeness | ADR-013 outcomes retained, fulfillment/coverage/support/review distinguished |
| [ADR-033: Structured Uncertainty and Domain Extensions](0033-structured-uncertainty-and-domain-extensions.md) | 3C — Structured Evidence and Uncertainty; 8C — Common Uncertainty Minimum with Domain Extensions | Knowledge Architecture and ADR-002/005/008 epistemic/identity boundaries |
| [ADR-034: Dependency-Aware Recalculation Control](0034-dependency-aware-recalculation-control.md) | 4C — Dependency-Aware Recalculation; 9C — Policy-Controlled Recalculation | ADR-027/029 reuse/staleness, ADR-024/025 Run boundaries, and policy-controlled execution |

All five records have **Status: Accepted**. None supersedes an earlier accepted constraint. The [current Runtime reference](../analysis-runtime-and-orchestration.md) explains their operating model and examples. Specifications and AI requirements do not authorize execution; structured uncertainty is not truth; recomputation does not mutate history.

## Architecture v0.8 Retrieval, Information Access, Security and Privacy Decisions

| Accepted owner decision | Accepted ADR | Conceptual responsibility |
| --- | --- | --- |
| **1C — Host-Controlled Access with Pack-Level Restrictions** | [ADR-035: Host-Controlled Access and Pack Restrictions](0035-host-controlled-access-and-pack-restrictions.md) | Host/admin authority, narrowing Pack restrictions, use-boundary checks and attributable denials |
| **2C — Purpose-Bound Combination of Authorized Information** | [ADR-036: Purpose-Bound Information Combination](0036-purpose-bound-information-combination.md) | Authorized combined purpose/context, contributing restrictions, lineage, and indirect disclosure |
| **3B — Composable Retrieval Capabilities** | [ADR-037: Composable Retrieval Capabilities](0037-composable-retrieval-capabilities.md) | Multiple logical strategies, distinct original/derived and epistemic roles, contract-compatible results |
| **4B — Explicit Retrieval Coverage and Limitations** | [ADR-038: Retrieval Coverage and Limitations](0038-retrieval-coverage-and-limitations.md) | Requested versus examined scope, gaps/unknowns, protected metadata, and no unsupported negative conclusions |
| **5C — Controlled External AI Processing** | [ADR-039: Controlled External AI Processing](0039-controlled-external-ai-processing.md) | Separately authorized external use/disclosure, compatible alternatives, and invocation/action separation |
| **6C — Revocation-Aware Information Access and Derived Data Lifecycle** | [ADR-040: Revocation and Derived Information Lifecycle](0040-revocation-and-derived-information-lifecycle.md) | Current authorization, dependency-aware impact, restricted reuse/disclosure, permitted history, and applicable deletion |

All six records have **Status: Accepted**. The [retrieval reference](../retrieval-and-information-access.md) explains selection, composition, context and coverage; the [security reference](../security-privacy-and-access.md) defines their shared conceptual authority and information-use boundaries. No Pack, AI instruction, retrieved content, index, prior grant, or audit record becomes an alternative permission authority. No additional owner decision is introduced.

## Current Applicability of Earlier Decisions

| Historical decision | Current applicability through v0.8 |
| --- | --- |
| ADR-009: Analysis Run semantics | Partially superseded by ADR-024: Run identity and initial/history preservation remain; analytical mandate changes require new Runs rather than in-Run analytical Plan Revisions |
| ADR-010: Dependency-graph execution | Graph/Step/Attempt/dependency model retained; ADR-025 partially supersedes the requirement for proposed additions to create analytical Plan Revisions |
| ADR-019: Human intervention | Partially superseded by ADR-024: inspect/pause/resume/cancel remain operational controls; material analytical interventions start new linked Runs; ADR-029 resolves the historically deferred stale/downstream semantic question |
| ADR-017: Controlled dynamic expansion | Refined/partially superseded by ADR-025: validation, approvals, and bounded expansion remain; within-mandate adaptation is recorded without analytical Plan Revisions; mandate expansion creates a new Run |
| ADR-018: Human-editable AI plans | Refined by ADR-026: inspectability/editability remain; internal graph/model/Step details need not be mandatory in default interaction |
| ADR-015: First-class budget | Refined by ADR-028: hard limits/accounting remain; users need not type budgets, ranges are not customer prices, and ADR-024 requires new Runs for material scope/resource-policy changes |
| ADR-014: Retry/Rerun separation | Compatible and retained: Retry is another Attempt of the same work; rerun or material mandate change creates a new Run |
| ADR-016: Mandatory Provenance | Retained, with ADR-024/025/027 context: preserve mandates, actual adaptations, new-Run links, and producer/consumer reuse attribution; historical revisions remain historical records; ADR-029 adds dependency-change/currentness attribution |
| ADR-010/011 and contract Non-Decisions in ADR-024/025/027/029 | ADR-030/031 resolve conceptual contract origins, validation/enforcement, dependency categories, output-use conditions, and permitted partial-input responses; final representations, assessment methods, and algorithms remain open |
| ADR-013: Partial-success semantics | ADR-032 extends completeness separation; SUCCESS, PARTIAL_SUCCESS, FAILED, CANCELLED, and BUDGET_EXHAUSTED are retained; final status aggregation remains open |
| Knowledge uncertainty principles and ADR-002/005/008 | ADR-033 establishes a common semantic minimum and domain extensions; no universal score, final schema, or identity algorithm is selected |
| ADR-027/029: Reuse and dependency-change semantics | ADR-034 resolves policy-controlled recalculation responsibilities and authorized initiation/deferral; detailed validity/propagation methods, exact triggers, scheduling, and implementation remain open |
| Other v0.1–v0.5 decisions | Remain in force; no Core truth authority, knowledge, Pack attribution, partial-success, Assessment/Resolution, privacy, or Evaluation principle is superseded |

The following v0.8 clarifications apply together with the retained scopes above:

| Earlier scope | Current applicability under v0.8 |
| --- | --- |
| ADR-007 and Host-controlled Pack capabilities | ADR-035 establishes common conceptual authority and Pack/component restrictions that can only narrow effective permission. Concrete identity/role models, policy precedence, permission representations, and isolation/enforcement remain open. |
| v0.4 acquisition/processing restrictions | ADR-035/036/037 extend the same access/use/disclosure/retention boundaries through retrieval, combination, and downstream consumption. Originals and derived representations remain distinct; no retrieval path bypasses ingestion or Runtime/Knowledge/Pack authorization. |
| ADR-016 mandatory Provenance | ADR-035/038/039/040 extend attribution to use-boundary decisions, restricted coverage, external processing/disclosure, and lifecycle effects. Internal audit context is retained and disclosed only as permitted; protected source existence, content, metadata, and deleted payloads cannot be exposed through audit references. Detailed audit representations/retention remain open. |
| ADR-023 simple human model | Relevant permissions, disclosure consequences, coverage gaps and lifecycle limitations remain understandable without mandatory internal policy, graph, or retrieval details. |
| ADR-024/025 immutable mandate and bounded adaptation | Accepted mandates do not freeze grants. Current authorization may prevent future work without modifying the historical mandate. Permitted alternatives remain contract- and mandate-bound; material analytical or relevant input changes requiring renewed execution create new linked Runs. |
| ADR-027 valid reuse | Prior successful retrieval or production never creates permanent permission. ADR-036/040 require current purpose/use authorization and all applicable contributing restrictions for reused originals, intermediates and analytical outputs. Cache/index mechanisms remain open. |
| ADR-029 historical outputs and contextual staleness | Its prohibition on deletion/rewrite in response to analytical dependency changes remains in force. It does not establish retention against applicable deletion requirements: ADR-016 already recognizes deleted/restricted content and ADR-024 qualifies preservation by retention policy. ADR-040 distinguishes analytical historical integrity from accessibility and physical retention; preserve permissible attribution without silently changing prior conclusions or retaining prohibited content. |
| ADR-030/031 contracts and partial-input adaptation | Retrieved, combined, transformed or reused information must satisfy the actual consumer's contract and current authorization. Redaction or loss of required context may limit or block use; a contract/AI request never grants access. Permitted partial work does not silently waive unmet obligations. |
| ADR-032/033 completeness and uncertainty | ADR-038 carries examined scope, exclusions, gaps, and relevant uncertainty downstream without metadata leakage. No matches, insufficient coverage, and evidence of absence remain distinct. Successful retrieval is neither completeness nor truth. |
| ADR-029/034 impact and recalculation | Restriction changes require dependency/provenance-aware assessment of affected use, validity and reuse; not all descendants have identical restrictions or become analytically stale. Impact or deletion obligations do not authorize recalculation, and changed access does not retroactively fail prior execution. Propagation, scheduling, exact triggers, and detailed deletion procedures remain open. |

The v0.6 decisions replace only the scopes stated in their Historical relationship sections; v0.7 and v0.8 extend them without changing those boundaries. A historical file's unchanged status is not a claim that a superseded clause is still current or that a conceptual question explicitly resolved later remains wholly open. No high-level material mandate change may be kept inside a started Run by treating the detailed implementation boundary as unresolved.

## Process and Numbering

Use sequential filenames `NNNN-short-title.md` and titles `ADR-NNN: Title`. Preserve an accepted record's historical rationale when direction changes; document the replacement in a new ADR and link the superseded decision. Update affected architecture text and `OPEN QUESTION` markers only when a decision actually resolves their scope. Editorial clarification does not settle a separate open choice.

These records use a lightweight format. Non-Decisions must state which related schemas, algorithms, technologies, permissions, or other choices remain unresolved. No database, programming language, graph product, Vector Store, AI platform, framework, storage product, or deployment technology is selected by these records. Licensing and business-model questions remain open.

## Template

```markdown
# ADR-NNN: Title

Status: Proposed | Accepted | Rejected | Superseded

Historical basis or decision context:

## Context

## Decision

## Rationale

## Consequences

### Positive

### Trade-offs

## Non-Decisions

## Related Architecture
```

## Explicitly Unresolved Topics

- **OPEN QUESTION:** Which Packs or components may create Claims, and under what extraction, derivation, refinement, and review responsibilities?
- **OPEN QUESTION:** Formal Claim schemas, Evidence locators, Event and projection representations, temporal models, and equivalence handling.
- **OPEN QUESTION:** Pack formats, composition/conflict-resolution algorithms, selection algorithms, exact General Intelligence activation policy, Evaluation protocols, baselines, and final scoring thresholds. v0.5 accepts controlled proposal/validation boundaries, not those algorithms.
- **OPEN QUESTION:** Entity Resolution algorithms and review criteria, permission enforcement, and isolation/sandboxing implementation.
- **OPEN QUESTION:** Mandate representation and borderline materiality, detailed dependency/output-contract representations, domain-specific partial-input/output criteria and compatibility methods, uncertainty extension/calibration/comparison protocols, concurrent/in-flight intervention, policy precedence, retry/external-effect mechanisms (including idempotency, deduplication, compensation, transaction coordination, late responses, and delivery semantics), budget accounting/reservations, review governance, audit retention/reproducibility tiers, propagation algorithms, internal caching/semantic reuse methods, hashing, cache invalidation, exact recalculation triggers/approval thresholds, repeated-change coordination, recomputation scheduling, and persistence/storage mechanisms. Run boundaries and core invalidation semantics are accepted in ADR-024/029; conceptual contract, partial-input, completeness, uncertainty, and policy-controlled recalculation boundaries are accepted in ADR-030 through ADR-034. Internal mechanisms are not the default human mental model.
- **OPEN QUESTION:** Future physical storage/retrieval, technology selection, licensing, and business decisions.
- **OPEN QUESTION:** Concrete identity and authorization models; policy precedence/conflict-resolution algorithms; permission/restriction representations; cross-boundary and multi-user isolation; retrieval planning, ranking, indexing and query algorithms; cache authorization/invalidation; detailed revocation propagation/deletion/erasure procedures; legal retention determination, retention schedules and audit-data lifecycle; external AI provider agreements/transfer mechanisms; domain compliance requirements; detailed schemas, APIs and implementation technologies. ADR-035 through ADR-040 establish the conceptual responsibilities, not these choices.
