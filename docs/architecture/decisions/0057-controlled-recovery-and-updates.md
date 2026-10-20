# ADR-057: Controlled Recovery and Updates

Status: Accepted

Decision context: Architecture v0.10. Confirmed owner decision: **9B — Controlled Recovery and Updates**.

Historical relationship: Extends ADR-014's Retry/Rerun distinction, ADR-015/020's resource/policy boundaries, ADR-016's attributable history, ADR-024/025's mandate and adaptation rules, and ADR-027/029/030/034's conditional reuse/dependency responsibilities. Applies ADR-035/040 to protected recovery information, ADR-045/046 to applicable artifact/disclosure context, and ADR-047/048 to uncertain external effects and follow-up authority. Complements ADR-050's change/risk-based Evaluation applicability. Earlier accepted ADRs remain unchanged; this resolves conceptual recovery/update responsibilities, not previously deferred recovery mechanisms.

## Context

A restart or update can lose confirmation, interrupt work or make the prior component configuration unavailable. Treating all work as failed and replayable risks duplicate external effects, erased historical context, unpermitted reuse or silent changes of analytical meaning. Assuming everything can be restored also conceals unavailable context and resource limits.

## Decision

- Recovery must distinguish known completed work, incomplete work, failed work, interrupted Attempts and uncertain external effects. Restart must not silently rewrite analytical or execution outcomes, discard actual prior consumption or convert missing confirmation into unsupported success/failure.
- Continued work preserves the started Run's immutable accepted analytical mandate under ADR-024. Runtime may continue or genuinely retry work only where applicable Runtime contracts, current permissions/restrictions, relevant context, compatible capabilities and resource limits allow it. Recovery does not universally reopen terminal Runs or authorize resource-policy changes.
- A material change to the analytical mandate or relevant configuration requires an authorized new linked Run. Compatible, analytically immaterial adaptation already covered by the mandate remains possible under ADR-025/030/031; an operational update alone does not universally require a new analytical Run.
- Compatible previously produced work may be reused under established dependency, contract, Provenance and current authorization boundaries. Independent completed artifacts do not become invalid solely because infrastructure failed. Uncertain dependency/context information remains explicit rather than proving all work safe or requiring indiscriminate recomputation.
- Recovery must not blindly repeat externally consequential actions when a previous effect is uncertain. ADR-048's verification, reconciliation or authorized intervention responsibilities apply before further action where necessary. Checks and remedial work also require current capabilities, permitted disclosure and resources; inability to verify leaves explicit uncertainty.
- Platform/component updates must respect compatibility, dependency, version and actual configuration context. An update changing analytical meaning cannot silently alter an already started Run's basis or relabel historical artifacts as produced by the replacement. Unavailable prior context and resulting limitations remain visible.
- Previous Evaluation Reports retain their actual tested historical scope. Updated components/configurations do not automatically inherit verification; relevant change/risk and applicability assessment follows ADR-050. Focused testing and the validity of an earlier quality claim remain separate questions.
- Known recovery limitations, changed dependencies, interrupted work, unrecoverable context, recovery/update decisions and actual resulting execution must remain attributable. Permitted historical integrity does not promise restoration of every payload or deterministic replay.
- Recovery, verification, repeated Attempts and remedial work remain subject to applicable budgets and resources. Protected diagnostics, backups, historical copies and recovery information remain subject to current security, privacy, retention, revocation and applicable deletion requirements under ADR-040; restoration is not an access or retention exemption.
- No universal successful restoration, rollback or external-effect reversal is implied. Cancellation, withdrawal and compensation remain distinct; replay of internal computation does not authorize repeating or reversing external consequences.

## Rationale

Separating actual work, permission to continue, analytical change and external-effect uncertainty preserves attributable history and controlled recovery while allowing compatible reuse without blind replay or unsupported quality claims.

## Consequences

### Positive

Useful completed work can survive failures, authorized recovery remains bounded, and updates preserve actual analytical/configuration context. Unconfirmed external effects and unavailable context remain explicit rather than hidden by restart success.

### Trade-offs

Some work cannot safely continue or be restored. Recovery may require new linked Runs, authorized intervention or deferral, consume additional resources, and retain unresolved effects when confirmation is unavailable.

## Non-Decisions

- **OPEN QUESTION:** Checkpointing, backup formats, restore/rollback methods, transactions, upgrade protocols, persistence, infrastructure failover, exact restart/continuation algorithms, terminal-state coordination and recovery scheduling.
- **OPEN QUESTION:** Compatibility/change-impact methods, update coordination, idempotency, deduplication, external-effect verification/reconciliation, compensation and delivery mechanisms; conceptual ADR-048 duties remain binding.
- **OPEN QUESTION:** Detailed policy/permission enforcement, resource accounting, audit/recovery-data retention and lifecycle mechanisms, schemas, APIs and domain-specific regulatory requirements.
- No automatic replay of every interrupted Step or external action, universal restoration/rollback/reversal guarantee, fixed state format, implementation technology, product edition, licensing, pricing or business-model choice is selected.

## Related Architecture

- [Operations and Diagnostics](../operations-and-diagnostics.md#controlled-recovery-and-continuation)
- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md)
- [Outputs and External Actions](../outputs-and-external-actions.md)
- [Security, Privacy, and Access](../security-privacy-and-access.md)
- [Provenance and Evidence](../provenance-evidence.md)
- [Evaluation System](../evaluation-system.md)
- [ADR-014: Retry and Rerun separation](0014-retry-and-rerun-separation.md)
- [ADR-015: Budget as a first-class runtime constraint](0015-budget-as-a-first-class-runtime-constraint.md)
- [ADR-016: Mandatory provenance core](0016-mandatory-provenance-core.md)
- [ADR-020: Policy-controlled autonomy](0020-policy-controlled-autonomy.md)
- [ADR-024: One analytical mandate per Run](0024-one-analytical-mandate-per-run.md)
- [ADR-025: Mandate-bounded adaptive execution](0025-mandate-bounded-adaptive-execution.md)
- [ADR-027: Provenance-preserving internal reuse](0027-provenance-preserving-internal-reuse.md)
- [ADR-029: Dependency-aware stale and downstream invalidation semantics](0029-dependency-aware-stale-and-invalidation-semantics.md)
- [ADR-030: Dependency and Output Contracts](0030-dependency-and-output-contracts.md)
- [ADR-034: Dependency-Aware Recalculation Control](0034-dependency-aware-recalculation-control.md)
- [ADR-035: Host-Controlled Access and Pack Restrictions](0035-host-controlled-access-and-pack-restrictions.md)
- [ADR-040: Revocation and Derived Information Lifecycle](0040-revocation-and-derived-information-lifecycle.md)
- [ADR-048: External Action Outcomes and Retry Safety](0048-external-action-outcomes-and-retry-safety.md)
- [ADR-050: Change- and Risk-Based Re-Evaluation](0050-change-and-risk-based-re-evaluation.md)
- [v0.10 decision mapping](README.md#architecture-v010-evaluation-community-exchange-and-operations)
