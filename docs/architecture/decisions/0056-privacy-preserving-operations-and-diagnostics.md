# ADR-056: Privacy-Preserving Operations and Diagnostics

Status: Accepted

Decision context: Architecture v0.10. Confirmed owner decision: **8B — Privacy-Preserving Operations and Diagnostics**.

Historical relationship: Extends ADR-013/015's partial-work/resource visibility, ADR-016's mandatory Provenance and optional diagnostic detail, and ADR-032/033's separate execution/completeness/support/uncertainty dimensions. Applies ADR-035/036/039/040's access, disclosure and lifecycle boundaries to diagnostics, with ADR-045/046 governing any applicable released diagnostic artifact. Complements ADR-049 Evaluation scopes and ADR-054's voluntary error-to-community contribution boundary. Earlier accepted ADR files remain unchanged; no status or permission model is replaced.

## Context

Operators need to investigate failures, blocked work and resource conditions without turning technical health into an analytical quality claim or confidential source content into unrestricted logs. Mandatory analytical accountability and operational troubleshooting overlap in attribution while serving distinct purposes.

## Decision

- Distinguish operational health, execution failures, analytical completeness, evidential support, review status and Evaluation outcomes. Technical success does not automatically establish correct or high-quality analysis; failed infrastructure does not automatically invalidate independently completed analytical artifacts.
- Diagnostics must support attributable investigation of relevant execution failures, blocked operations, resource conditions and recovery requirements. Runtime status and resource visibility remain compatible with established Run, Step, Attempt, budget and partial-success semantics; no alternative state model or final aggregation algorithm is introduced.
- Logs, telemetry and diagnostics must respect access permissions, confidentiality, current information-use/disclosure restrictions, retention, revocation and applicable deletion requirements. They must not automatically collect unrestricted documents, prompts, credentials, private Evidence or protected metadata.
- Internal debugging access cannot bypass Host authority or information-use restrictions. Resource consumption, failed/unavailable services, blocked work and known recovery limitations must be visible at the appropriate permitted level without leaking protected content, identities or metadata.
- Operational diagnostics and mandatory analytical/execution Provenance have distinct responsibilities and retain appropriate attributable relationships. ADR-016's minimum remains mandatory even when optional diagnostics are disabled; neither role requires permanent retention of raw payloads. Missing/restricted/deleted context and its audit/reproduction limitations remain explicit within permitted disclosure scope.
- Relevant error and diagnostic context may inform Evaluation or reviewed test cases, but private context does not automatically transfer into development or community systems. Applicable explicit authorization, review, sanitization and rights checks remain necessary.
- Human-facing diagnostic summaries must make material operational conditions and analytical consequences understandable without requiring inspection of raw telemetry. No mandatory remote diagnostics or telemetry service follows from installation.

## Rationale

Separate operational and analytical responsibilities permit useful troubleshooting, meaningful resource visibility and preserved partial work while preventing debugging facilities from becoming disclosure or permission bypasses.

## Consequences

### Positive

Authorized investigators can relate a failure or resource condition to affected execution without indiscriminate source capture. Users can distinguish service health, successful partial work, analytical gaps and Evaluation quality; errors can inform improvements through controlled contribution.

### Trade-offs

Restricted or deleted diagnostic context can limit troubleshooting and reproducibility. Summaries must communicate consequential limits without disclosing protected details, and optional diagnostic detail cannot substitute for required Provenance.

## Non-Decisions

- **OPEN QUESTION:** Logging/observability frameworks and products, telemetry formats, monitoring protocols, diagnostic collection mechanisms, alert thresholds and operational interfaces.
- **OPEN QUESTION:** Retention periods, protected audit/debug representations, lifecycle enforcement, revocation/deletion propagation and domain-specific regulatory requirements.
- No mandatory remote service, unrestricted payload capture, universal analytical quality metric, status aggregation algorithm, fixed retention duration or automatic private-data contribution is selected.
- No implementation technology, schema, API, product edition, licensing, pricing or business-model choice is introduced.

## Related Architecture

- [Operations and Diagnostics](../operations-and-diagnostics.md#privacy-preserving-diagnostics-and-mandatory-provenance)
- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md)
- [Provenance and Evidence](../provenance-evidence.md)
- [Security, Privacy, and Access](../security-privacy-and-access.md)
- [Evaluation System](../evaluation-system.md)
- [Community Registry and Exchange](../community-registry.md)
- [ADR-013: Partial-success execution semantics](0013-partial-success-execution-semantics.md)
- [ADR-015: Budget as a first-class runtime constraint](0015-budget-as-a-first-class-runtime-constraint.md)
- [ADR-016: Mandatory provenance core](0016-mandatory-provenance-core.md)
- [ADR-032: Completeness and Execution Outcome Separation](0032-completeness-and-execution-outcome-separation.md)
- [ADR-035: Host-Controlled Access and Pack Restrictions](0035-host-controlled-access-and-pack-restrictions.md)
- [ADR-040: Revocation and Derived Information Lifecycle](0040-revocation-and-derived-information-lifecycle.md)
- [ADR-049: Multi-Level Evaluation](0049-multi-level-evaluation.md)
- [ADR-054: Community Feedback and Moderation Governance](0054-community-feedback-and-moderation-governance.md)
- [v0.10 decision mapping](README.md#architecture-v010-evaluation-community-exchange-and-operations)
