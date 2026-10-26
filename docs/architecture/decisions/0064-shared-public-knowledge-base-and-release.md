# ADR-064: Shared Public Knowledge Base and Release

Status: Accepted

Decision context: Target architecture extension, owner decision **N3=A**.

Acceptance reference: Project-owner approval of N3=A on 26 October 2026 (Europe/Berlin) for documentation, after two architecture review rounds. See the [target architecture overview](../target-architecture.md). The logical model is decided now; central operation and distribution follow later under [ADR-063](0063-configurable-public-data-access.md).

Historical relationship: Uses the existing knowledge concepts of [ADR-001](0001-core-is-not-a-truth-authority.md), [ADR-002](0002-claims-and-evidence-form-the-epistemic-foundation.md), [ADR-003](0003-relationships-and-events-are-grounded-in-claims-and-evidence.md), [ADR-005](0005-competing-interpretations-may-coexist.md) and [ADR-008](0008-entity-resolution-decisions-are-reversible-and-traceable.md), and the release and contribution rules of [ADR-045](0045-versioned-outputs-and-release-lifecycle.md), [ADR-046](0046-purpose-bound-output-disclosure-and-publication.md) and [ADR-054](0054-community-feedback-and-moderation-governance.md). It resolves the open question “Which Packs or components may create Claims?” **only for the public scope**; within workspaces it remains open.

## Context

A shared public knowledge base should let investigations reuse checked public knowledge without repeating the same analyses. It must neither turn into a truth authority nor become a route by which private findings become public.

## Decision

- The knowledge base distinguishes three **artifact kinds**. These are the existing concepts, not new Core types:
  - **Original:** unchanged captured source content with integrity evidence, origin, version and terms of use (captured original, ADR-058/059).
  - **Assertion:** a structured claim or documented source statement with source reference, evidence location and a traceable check status (Claim with Evidence, ADR-002). Values reported by structured sources are assertions with a field location.
  - **Interpretation:** an analytical conclusion, hypothesis or assessment with documented assumptions, uncertainty (ADR-033), the assertions it uses and its Provenance. Without a verified quotation, an extracted item is an Interpretation or hypothesis, not a supported assertion.
- **Checks stay separate, attributable assessments:** quotation verification, semantic support and independent corroboration. They are appended, never silently overwritten; a changed judgement is a new assessment. Independence of sources is assessed with its basis, never assumed. No combined “verified” seal replaces the separate checks.
- A **release for general use** is a versioned, revocable release record on a specific assertion or interpretation version. It names the releasing process or editorial authority, its basis and its time. It is not a fourth artifact kind. A release does not state that an assertion is finally true (ADR-001, ADR-005); corrections and withdrawals are new records (ADR-045).
- Entity Resolution decisions in the public knowledge base are attributable, reversible Interpretations (ADR-008). Matches on hard identifiers and reviewed decisions remain distinguishable.
- The public knowledge base contains only content whose use and publication are legally and technically permitted, including source terms and personal-data requirements.
- **Write authority for the public scope:** only authorized central processes or explicitly governed editorial procedures, using public inputs and permitted components.
- **Private never becomes public automatically.** Private analysis results cannot be published merely because the sources used are publicly accessible. Contributions from private investigations require an explicit release and review process (ADR-046, ADR-054). A public re-derivation must not silently take over protected private inputs or research metadata; who contributed remains protected metadata.
- Workspaces reuse public results with producer attribution (ADR-027). They may produce their own, competing Interpretations (ADR-005); public releases do not overwrite them.

## Rationale

Three kinds with separate checks and explicit release records keep the existing epistemic model intact while making public knowledge reusable. Restricting public writes to governed central processes prevents both truth claims and leakage of private findings.

## Consequences

### Positive

Checked public knowledge can be reused across investigations with full Provenance and history. Disagreement, uncertainty and withdrawal remain visible.

### Trade-offs

Editorial release requires a governed process. Content with unclear rights or personal data may stay out of the public scope.

## Non-Decisions

- **OPEN QUESTION:** schemas, release-record representation, editorial governance and qualification, corroboration methods, Claim-creation responsibilities within workspaces, legal review of sources and personal data.
- No storage technology, central service or distribution format is selected.

## Related Architecture

- [Knowledge Architecture](../knowledge-architecture.md)
- [ADR-045: Versioned Outputs and Release Lifecycle](0045-versioned-outputs-and-release-lifecycle.md)
- [ADR-046: Purpose-Bound Output Disclosure and Publication](0046-purpose-bound-output-disclosure-and-publication.md)
- [ADR-062: Research Workspaces and Purpose-Bound Release](0062-research-workspaces-and-purpose-bound-release.md)
- [ADR-063: Configurable Public Data Access](0063-configurable-public-data-access.md)
- [Target architecture overview](../target-architecture.md)
