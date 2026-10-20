# ADR-046: Purpose-Bound Output Disclosure and Publication

Status: Accepted

Decision context: Architecture v0.9. Confirmed owner decision: **6B — Purpose-Bound Output Disclosure and Publication**.

Historical relationship: Applies ADR-035 Host-controlled access, ADR-036 purpose-bound combination and indirect disclosure, and ADR-040 current restrictions/lifecycle to output release. Extends ADR-021/022's explicit separation of review acceptance from publication rights and complements ADR-045's versioned release context. ADR-039 remains the separate external-AI disclosure boundary; action permission is governed by ADR-047. Earlier accepted ADR files remain unchanged.

## Context

An internally authorized analysis can produce an accepted conclusion whose contributing evidence or inferred content cannot be shared with a proposed recipient. Review success, shorter wording or a transformed representation cannot settle whether that particular disclosure is permitted.

## Decision

- Output release, disclosure, export and publication require independent authorization for the intended recipient, actual purpose and disclosure context. A positive Assessment or ACCEPTED Resolution does not automatically grant these rights, and permission to analyze information does not imply permission to share the resulting output.
- Apply the shared Security, Privacy, and Access model: relevant Host grants, source restrictions, derived-information restrictions, recipient scope, purpose and current authorization govern disclosure. No alternate permission authority is established.
- Consider contributing data and indirect inferences under ADR-036. Summaries, recommendations, aggregates, inferred Relationships and shortened reports may disclose protected information even without source quotations. Protected Evidence, references, citations, metadata and source identities must not leak through released content or its surrounding context.
- Different targets, including internal inspection, limited external sharing and public publication, can have different permitted conditions and authorized representations. Additional authorized human review may be required by policy and risk; no mandatory reviewer count or universal release-approval process is introduced.
- Transformations, including anonymization or redaction, do not automatically authorize publication. Relevant restrictions and residual disclosure risk still apply. Required uncertainty, coverage and support limitations must survive permitted release; undisclosable support cannot be presented as fully independently inspectable evidence.
- Release does not automatically authorize external submission, a message, payment, record mutation or another action. Where realizing a release itself performs consequential publication/delivery, the operation must satisfy applicable action authority as well as disclosure rights.
- Revocation or changed restrictions can constrain later disclosure, re-release, reuse, withdrawal or retention under ADR-040. Prior approval or release does not establish permanent permission. Preserve permissible historical accountability without retaining or re-exposing protected content contrary to applicable requirements.
- Relevant release authorization, restrictions, actor, recipient/destination and purpose, specific artifact/version, and resulting actual disclosure remain attributable under ADR-016/045 and applicable privacy limits. An authorization is not proof that disclosure or delivery occurred.

## Rationale

Separating release/disclosure authority from analysis and review permits useful public/private work while preventing accepted outputs or transformed content from becoming unrestricted disclosure channels.

## Consequences

### Positive

Specific audiences can receive appropriate authorized representations while protected content and relevant limitations remain controlled. Release decisions and actual disclosure can be audited in their true context.

### Trade-offs

A supported or accepted result may still be unsuitable for a recipient or publication. Restrictions may prevent disclosure of supporting detail or require withholding an output from a use whose contract cannot be satisfied.

## Non-Decisions

- **OPEN QUESTION:** Detailed disclosure classifications, legal review processes, signature requirements, publication channels, redaction/privacy-transformation algorithms, release approval/enforcement and delivery implementation.
- **OPEN QUESTION:** Policy precedence, recipient/permission representations, domain-specific legal/regulatory obligations, retention/audit/deletion/revocation mechanisms.
- No automatic publication entitlement after review or transformation, universal classification taxonomy, external integration, technology, schema, API, UI, product/provider or commercial decision is selected.

## Related Architecture

- [Outputs and External Actions](../outputs-and-external-actions.md)
- [Security, Privacy, and Access](../security-privacy-and-access.md)
- [Human Review and Collaboration](../human-review-and-collaboration.md)
- [Provenance and Evidence](../provenance-evidence.md)
- [ADR-022: Explicit Resolution and configurable resolution authority](0022-explicit-resolution-and-configurable-resolution-authority.md)
- [ADR-035: Host-Controlled Access and Pack Restrictions](0035-host-controlled-access-and-pack-restrictions.md)
- [ADR-036: Purpose-Bound Information Combination](0036-purpose-bound-information-combination.md)
- [ADR-039: Controlled External AI Processing](0039-controlled-external-ai-processing.md)
- [ADR-040: Revocation and Derived Information Lifecycle](0040-revocation-and-derived-information-lifecycle.md)
- [ADR-045: Versioned Outputs and Release Lifecycle](0045-versioned-outputs-and-release-lifecycle.md)
- [ADR-047: Policy-Controlled External Actions](0047-policy-controlled-external-actions.md)
