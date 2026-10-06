# ADR-007: AI-generated Packs receive no privileged trust

Status: Accepted

Historical basis: v0.2 AI/human trust parity and private contribution; v0.3 generated Pack drafts. Recorded during the Architecture v0.3 consistency review; this ADR documents an existing decision rather than resolving a new question.

## Context

AI can propose useful domain structures, but generation is not an approval process and may depend on private discoveries or unverified assumptions.

## Decision

- AI may propose Packs or Pack improvements; AI-generated Packs begin as drafts.
- Generation does not mean approval, verification, publication, installation, or a permission grant.
- AI-generated and human-written executable code receive the same trust, permission, and Evaluation treatment; generation grants no exemption.
- Draft review, Evaluation, and possible publication remain distinguishable actions under the existing Pack and Discovery lifecycle.
- Private data, knowledge, and discoveries do not automatically become community contributions. Sharing requires explicit authorisation, sanitisation, and rights checks.

## Consequences

### Positive

AI-assisted authoring supports domain experts without bypassing review, authority boundaries, or privacy.

### Trade-offs

Generated drafts still require appropriate review and Evaluation; useful private material may remain unsuitable for contribution.

## Non-Decisions

- No AI provider, code-generation technology, final review protocol, Pack Builder UI, permission enforcement, or sandbox implementation is selected.
- Claim-writing policy, final Discovery statuses, and generated-draft Evaluation thresholds remain OPEN QUESTION.
- No publication obligation, licence choice, or business model is introduced.

## Related Architecture

- [knowledge-architecture.md](../knowledge-architecture.md)
- [intelligence-pack-model.md](../intelligence-pack-model.md)
- [community-registry.md](../community-registry.md)
