# ADR-048: External Action Outcomes and Retry Safety

Status: Accepted

Decision context: Architecture v0.9. Confirmed owner decision: **8C — External Action Outcomes and Retry Safety**.

Historical relationship: Extends ADR-014's explicit distinction between analytical Retry/Rerun and repeated external effects, resolving conceptual retry-eligibility, uncertain-effect and follow-up responsibilities while leaving mechanisms open. Preserves ADR-024's new-Run boundary, ADR-020's policy/resource limits, ADR-016 Provenance, and ADR-032's separate execution/completeness meanings. Applies ADR-035/040 current authorization/lifecycle and complements ADR-047's action authority. Earlier accepted files remain unchanged; no delivery guarantee or universal outcome taxonomy is introduced.

## Context

An external destination can complete an operation before a response is lost or times out. Treating that local failure as proof of no effect can cause duplicate submissions or conflicting mutations. Cancelling internal execution cannot reliably undo an operation already performed elsewhere.

## Decision

- Distinguish intended/proposed action, authorization, attempted execution, observed response, and confirmed effect where available. External action/effect outcomes are distinct from analytical execution outcomes. A sent request, locally successful processing or response receipt is not by itself proof of the intended external effect.
- A technical failure or timeout does not prove that no external effect occurred. Missing confirmation remains distinguishable from confirmed failure and confirmed success. Responses and effect observations are recorded with their actual scope and limitations rather than expanded into unsupported certainty.
- Externally consequential operations must not be repeated blindly when the earlier effect is uncertain. Retry eligibility depends on applicable current authorization, known execution context, risk, and whether repetition could cause duplicate or conflicting effects. ADR-020's permitted automatic retries do not bypass this responsibility.
- Where necessary, uncertain outcomes require verification, reconciliation or authorized human intervention before further consequential action. Such follow-up checks and remedial work also require applicable access, operation/disclosure permission and resources. If the effect cannot be established, uncertainty remains explicit rather than silently becoming success or failure.
- Cancellation, withdrawal and compensation are distinct operations. Stopping internal execution does not automatically reverse an external effect. Any consequential withdrawal or compensation requires its own applicable authority, and its outcome must not be assumed. Later correction, reconciliation or compensation remains attributable rather than silently erasing the earlier action.
- Action attempts retain relevant actor/component, authorization and applicable approval, action identity/context, destination, supplied artifact/version where applicable, timing, known response, observed effects and limitations. Proposed/requested operation and actual attempted operation remain distinguishable. History and payloads remain subject to applicable privacy, access, retention, revocation and deletion requirements.
- Analytical Retry/Rerun semantics under ADR-014/024 remain intact: a genuine Retry creates another Attempt of the same Step/Run; Rerun or material analytical mandate change uses a new Run. Repeating an analytical Step or creating a new Run must not silently repeat an earlier consequential action or confer repeat-effect authorization.
- Budgets and resource limits apply to attempts, retries, follow-up checks and remedial work. Effect uncertainty, a recovery proposal or exhausted resources do not authorize extra work outside those limits or justify claiming an unconfirmed effect succeeded.

## Rationale

Separating attempt, response and effect preserves truthful accountability and prevents uncertain technical outcomes from becoming unsafe duplicate operations. Accepted safety responsibilities can remain precise without selecting transport or transaction mechanisms.

## Consequences

### Positive

Uncertain submissions or mutations can be handled explicitly, with attributable follow-up and safe decision boundaries. Analytical recovery cannot silently repeat an external consequence.

### Trade-offs

An effect can remain unresolved when verification is unavailable, restricted or resource-limited. Further action may need deferral or authorized intervention, and correction/compensation may not reverse the original effect.

## Non-Decisions

- **OPEN QUESTION:** Idempotency, deduplication, transaction protocols, effect-verification methods, delivery guarantees/semantics, retry algorithms/timing, compensation mechanisms, external-service coordination, reconciliation and recovery scheduling.
- **OPEN QUESTION:** Concurrent/in-flight cancellation, late response handling, detailed outcome representations, authorization/approval enforcement, audit-data lifecycle and domain-specific legal/regulatory requirements.
- Conceptual retry eligibility, uncertainty preservation and verification/reconciliation/intervention responsibilities are accepted. Their unresolved mechanisms do not permit blind repetition or unsupported success claims.
- No universal action state machine, exactly-once guarantee, automatic rollback, implementation technology, detailed schema/API, UI, external integration or commercial decision is selected.

## Related Architecture

- [Outputs and External Actions](../outputs-and-external-actions.md)
- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md)
- [Security, Privacy, and Access](../security-privacy-and-access.md)
- [Provenance and Evidence](../provenance-evidence.md)
- [ADR-014: Retry and Rerun separation](0014-retry-and-rerun-separation.md)
- [ADR-016: Mandatory provenance core](0016-mandatory-provenance-core.md)
- [ADR-020: Policy-controlled autonomy](0020-policy-controlled-autonomy.md)
- [ADR-024: One analytical mandate per Run](0024-one-analytical-mandate-per-run.md)
- [ADR-032: Completeness and Execution Outcome Separation](0032-completeness-and-execution-outcome-separation.md)
- [ADR-035: Host-Controlled Access and Pack Restrictions](0035-host-controlled-access-and-pack-restrictions.md)
- [ADR-040: Revocation and Derived Information Lifecycle](0040-revocation-and-derived-information-lifecycle.md)
- [ADR-047: Policy-Controlled External Actions](0047-policy-controlled-external-actions.md)
