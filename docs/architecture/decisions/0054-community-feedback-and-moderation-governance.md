# ADR-054: Community Feedback and Moderation Governance

Status: Accepted

Decision context: Architecture v0.10. Accepted owner decision: **6B — Independent Community Feedback, Evaluation and Moderation**.

Historical relationship: Extends the Community Registry's established separation of Community Ratings, scoped Evaluation, plural Evaluation Boards, moderation and voluntary contribution. Preserves ADR-001/005's truth neutrality and competing views, ADR-006/007's quality and trust boundaries, ADR-035/036/040 privacy/lifecycle restrictions and ADR-041 through ADR-048's separate review, disclosure and action responsibilities. Earlier accepted ADRs remain unchanged; no Registry governance institution or verification monopoly is introduced.

## Context

Popularity, commercial visibility, user experience and formal Evaluation may all influence discovery but have different meaning. Moderating community abuse or rights violations must not become an authority over analytical truth, and private errors or useful discoveries must not become public contributions automatically.

## Decision

- Maintain separate responsibilities for community experience, formal Evaluation, verification statements and moderation. Community Ratings express attributable user experience or feedback in its actual context; popularity, reviews, download counts and commercial visibility do not establish analytical verification.
- Evaluation Reports retain their tested task, benchmark/reference basis and actual configuration scope. Evaluation Board statements remain separately attributable and scoped, with reasoning and limitations; neither experience nor moderation substitutes for that basis.
- Moderation addresses abuse, misleading presentation, rights violations and other applicable community conduct concerns. Moderation decisions do not automatically determine scientific or analytical truth. Multiple Boards and competing Packs may coexist without a verification monopoly or mandatory Board publication gatekeeper.
- Support understandable challenges, corrections, disputes or appeals about community information and moderation. Relevant feedback history, corrections and applicable moderation context remain attributable under permitted access and retention. No voting, reputation, rating or appeal mechanism is selected.
- Error reports and improvements may inform reviewed benchmark cases or future Pack versions. Errors do not automatically become public test cases or contributions. Publication/exchange of discoveries, private data, Evaluation examples or corrections requires explicit authorization, relevant review, sanitisation and rights checks.
- Registry participation, synchronization and community visibility do not authorize private-data upload. Moderation and visibility respect current disclosure permission, source/derived restrictions, confidentiality and protected metadata, including information revealed through references or reasons. Review acceptance or transformed content does not independently authorize sharing.
- Apply ADR-040 to feedback, community artifacts, moderation and audit context where relevant. Preserve permissible attribution without retaining or exposing content contrary to revocation, retention or deletion requirements.
- Public Community Packs remain intended to be freely usable, consistent with earlier architecture. Public/private Pack characteristics do not establish commercial product tiers or new licensing, subscription, pricing or business-model decisions.

## Rationale

Attributable but separate community signals support useful exchange without presenting popularity, moderation or a single Board as universal verification or truth. Explicit contribution rights protect the boundary between private work and public improvement.

## Consequences

### Positive

Competing Packs and Board judgements can coexist with understandable community feedback and conduct handling. Authorized reviewed contributions can improve benchmarks or Pack versions without automatic private disclosure.

### Trade-offs

Community information and disputes can remain incomplete or contested. Privacy limits may restrict visible moderation context, and a useful error may remain unsuitable for public contribution.

## Non-Decisions

- **OPEN QUESTION:** Voting algorithms, rating formulas, moderation thresholds, appeal/dispute procedures, reputation systems, Board governance mechanisms and Registry institutions.
- **OPEN QUESTION:** Detailed contribution, identity, review/rights-check, confidentiality and audit representations; authorization/enforcement, retention/deletion and domain-specific regulatory mechanisms.
- No central truth authority, verification monopoly, automatic contribution obligation, commercial model, licensing change, pricing, technology, schema, API or implementation product is selected.

## Related Architecture

- [Community Registry and Exchange](../community-registry.md)
- [Evaluation System](../evaluation-system.md)
- [Human Review and Collaboration](../human-review-and-collaboration.md)
- [Outputs and External Actions](../outputs-and-external-actions.md)
- [Security, Privacy, and Access](../security-privacy-and-access.md)
- [ADR-001: Core is not a truth authority](0001-core-is-not-a-truth-authority.md)
- [ADR-007: AI-generated Packs receive no privileged trust](0007-ai-generated-packs-receive-no-privileged-trust.md)
- [ADR-036: Purpose-Bound Information Combination](0036-purpose-bound-information-combination.md)
- [ADR-040: Revocation and Derived Information Lifecycle](0040-revocation-and-derived-information-lifecycle.md)
- [ADR-046: Purpose-Bound Output Disclosure and Publication](0046-purpose-bound-output-disclosure-and-publication.md)
- [ADR-051: Plural Benchmark References and Disputed Judgements](0051-plural-benchmark-references-and-disputes.md)
- [ADR-052: Local-First Community Registry Architecture](0052-local-first-community-registry-architecture.md)
