# ADR-047: Policy-Controlled External Actions

Status: Accepted

Decision context: Architecture v0.9. Confirmed owner decision: **7C — Policy-Controlled External Actions**.

Historical relationship: Extends the existing Pack/Runtime separation of analytical preparation from action authority, ADR-014's external-effect boundary, and ADR-020's policy-controlled autonomy. Applies ADR-035/036/040's current grants, restrictions and disclosure/lifecycle constraints. Preserves ADR-024/025's analytical mandate boundaries. ADR-039 governs external AI processing and information disclosure; it does not authorize consequential external actions. No earlier accepted ADR is replaced or rewritten.

## Context

Prepared outputs and AI recommendations can lead to operations with real-world consequences. Review acceptance, release, tool capability, or a permitted external model invocation cannot establish authority to send, submit or modify information externally. Different deployments need bounded automatic actions and risk-dependent human approval without unrestricted autonomy.

## Decision

- Support controlled external actions under explicitly authorized capabilities, applicable policy, resources and risk-dependent approval requirements. Examples include authorized messages, funding submissions, external record updates, external workflow-item creation, consequential service invocations and other specifically permitted operations; no integration is selected.
- External actions remain distinct from analytical computation and output preparation. A generated recommendation, prepared output, accepted review or released version is not execution authority. Action proposals, authorization/approval, actual attempts and outcomes/effects remain separate and attributable.
- Every action requires sufficient Host-authorized capability, permitted actor or delegated authority, allowed operation, intended destination, applicable purpose and approved scope through the shared security model. Current data/derived restrictions, disclosure rights and resource limits apply; human approval cannot substitute for missing capabilities.
- Policy may permit bounded automatic execution for predefined actions. Higher-risk or out-of-scope proposals may require explicit human approval or remain prohibited. Assisted, Supervised and Autonomous Modes under ADR-020 remain supported; Autonomous Mode grants no unrestricted external-action authority. No universal approval threshold or mandatory manual approval for all actions is established.
- Approval for one operation must not silently generalize to unrelated operations, recipients, destinations or materially changed content. Applicable authorization and approval conditions must remain valid at the relevant execution boundary; earlier approval does not override revocation or changed restrictions.
- Action plans/proposals, approvals and their applicable authority, actual execution attempts, outcomes and relevant effects remain attributable under ADR-016/048 with actual supplied artifact/version where relevant. Users must be able to understand significant proposed actions and consequences without inspecting execution graphs.
- Untrusted retrieved content, tool outputs, AI-generated prompts and Pack definitions cannot grant additional capabilities. Packs may request operations and narrow their processing conditions; they cannot authorize external effects.
- ADR-039's external AI processing/disclosure boundary and this action boundary are related but not interchangeable. An approved model invocation does not authorize an agent to submit an application, send a message, modify a record or perform another action. Operations crossing both boundaries satisfy both. Analytical material changes continue to require a new linked Run under ADR-024 rather than being hidden in action preparation or approval.

## Rationale

Separate, scope-specific authority permits useful controlled automation while keeping significant consequences within current Host grants, disclosure conditions and understandable human control.

## Consequences

### Positive

Individual users and organizations can authorize appropriate automatic or human-approved action without treating every prepared artifact as executable or every AI capability as an operational grant.

### Trade-offs

A ready output may remain unable to proceed, and changed restrictions may block an earlier approved operation. Action authority, disclosure and any approval require context distinct from analytical success.

## Non-Decisions

- **OPEN QUESTION:** External integrations/adapters, protocol formats, action-specific role/delegation representations, exact authorization/approval enforcement and detailed approval workflows.
- **OPEN QUESTION:** Risk thresholds, universal approval criteria, final policy precedence, external coordination and transaction mechanisms. No mandatory reviewer/approver count or universal role hierarchy is selected.
- Retry/effect-safety responsibilities are accepted in ADR-048; their algorithms and recovery mechanisms remain open. No implementation technology, schema, API, UI, product/provider, commercial model or pricing decision is introduced.

## Related Architecture

- [Outputs and External Actions](../outputs-and-external-actions.md)
- [Security, Privacy, and Access](../security-privacy-and-access.md)
- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md)
- [Intelligence Pack Model](../intelligence-pack-model.md)
- [ADR-014: Retry and Rerun separation](0014-retry-and-rerun-separation.md)
- [ADR-016: Mandatory provenance core](0016-mandatory-provenance-core.md)
- [ADR-020: Policy-controlled autonomy](0020-policy-controlled-autonomy.md)
- [ADR-024: One analytical mandate per Run](0024-one-analytical-mandate-per-run.md)
- [ADR-035: Host-Controlled Access and Pack Restrictions](0035-host-controlled-access-and-pack-restrictions.md)
- [ADR-039: Controlled External AI Processing](0039-controlled-external-ai-processing.md)
- [ADR-040: Revocation and Derived Information Lifecycle](0040-revocation-and-derived-information-lifecycle.md)
- [ADR-046: Purpose-Bound Output Disclosure and Publication](0046-purpose-bound-output-disclosure-and-publication.md)
- [ADR-048: External Action Outcomes and Retry Safety](0048-external-action-outcomes-and-retry-safety.md)
