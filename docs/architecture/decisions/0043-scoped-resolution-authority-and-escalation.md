# ADR-043: Scoped Resolution Authority and Escalation

Status: Accepted

Decision context: Architecture v0.9. Confirmed owner decision: **3C — Scoped Resolution Authority and Escalation**.

Historical relationship: Extends ADR-022's configurable organizational/workflow authority with explicit context-dependent and risk-aware responsibilities. ADR-022 remains authoritative for Findings and its established Resolution states. Preserves ADR-001/005's absence of universal truth authority, ADR-021's separate Assessments, ADR-023's human model, and ADR-035's shared Host grant boundary. No earlier accepted decision is replaced.

## Context

Independent review does not establish who may decide for a particular workflow. The deciding authority and required approval may differ by scope, actor eligibility and consequence. Agreement alone cannot repair missing authority, and disagreement must not become automatic majority truth.

## Decision

- Resolution authority depends on applicable Host/organizational policy, workflow, scope, actor eligibility and relevant risk. Support individual users, small teams and formal organizations conceptually without imposing a universal role hierarchy or number of reviewers.
- Policy may require one or multiple authorized reviewers or explicit escalation for consequential decisions. Participation, assignment and access to review material do not themselves confer approval or Resolution authority.
- Conflicting Assessments must not automatically produce a majority-based truth. Review disagreement, unresolved authority conflicts and insufficient approval remain distinct: agreement does not establish authority, and authorized scope does not erase disagreement.
- A valid Resolution identifies its scope, applicable authority, considered review context, decision basis, timing and history. Later authorized Resolutions may explicitly supersede earlier Resolutions within the applicable scope without destroying their historical records or other reviewers' contributions.
- ADR-022's separate, append-only Finding Resolution model remains authoritative: **ACCEPTED**, **REJECTED**, **UNRESOLVED**, **DISPUTED**, and **SUPERSEDED** retain their established meanings. Review outcomes for other target types may have different governance semantics; this decision does not impose those Finding states universally.
- Review or Resolution authority grants no broader access, external publication rights, or external-action permissions. Applicable Host grants and source/derived restrictions remain effective; an authorized workflow determination is not universal Core truth or Pack verification.
- AI may propose a Resolution or escalation but cannot independently acquire authority outside applicable policy or turn an AI proposal into attributed human judgement. The shared security architecture remains the permission reference, not a new review authorization model.
- Human-facing interaction must make consequential decisions, relevant disagreement, missing approvals and unresolved authority understandable without exposing unnecessary governance complexity or protected context.

## Rationale

Contextual authority permits meaningful organizational decisions while retaining individual disagreement and a truth-neutral Core. Explicit scope and history prevent a workflow determination from becoming an unrestricted grant or universal epistemic verdict.

## Consequences

### Positive

Individuals and organizations can govern consequential review while preserving independent contributions. A decision can remain unresolved for an identifiable authority or approval reason rather than falsely appearing analytically settled.

### Trade-offs

Authority conflicts or missing approvals can delay a determination even when reviewers agree. Risk-dependent governance requires attributable context and can limit what participants may inspect.

## Non-Decisions

- **OPEN QUESTION:** Mandatory reviewer counts where applicable, universal organizational roles, risk/eligibility thresholds, voting formulas, escalation and delegation algorithms, exact approval enforcement, and final policy precedence rules.
- Domain-specific governance and review-authority details remain open. No universal Resolution vocabulary for non-Finding targets or automatic majority rule is selected.
- No detailed workflow, interface, schema, API, database, framework, infrastructure, technology, commercial model, licensing or pricing decision is introduced.

## Related Architecture

- [ADR-001: Core is not a truth authority](0001-core-is-not-a-truth-authority.md)
- [ADR-021: Separate human Assessments from Findings](0021-separate-human-assessments-from-findings.md)
- [ADR-022: Explicit Resolution and configurable resolution authority](0022-explicit-resolution-and-configurable-resolution-authority.md)
- [ADR-023: Simple for humans, precise internally](0023-simple-for-humans-precise-internally.md)
- [ADR-035: Host-Controlled Access and Pack Restrictions](0035-host-controlled-access-and-pack-restrictions.md)
- [ADR-041: Extensible Human Review Model](0041-extensible-human-review-model.md)
- [ADR-042: Independent Collaborative Review](0042-independent-collaborative-review.md)
- [Human Review and Collaboration](../human-review-and-collaboration.md)
- [Security, Privacy, and Access](../security-privacy-and-access.md)
