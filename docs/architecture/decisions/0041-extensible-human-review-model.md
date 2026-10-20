# ADR-041: Extensible Human Review Model

Status: Accepted

Decision context: Architecture v0.9. Confirmed owner decision: **1B — Extensible Human Review Model**.

Historical relationship: Extends the review responsibilities anticipated by Knowledge Architecture and ADR-021/022. Their Finding-specific Assessment and Resolution semantics remain authoritative and are extended, not replaced or universally applied. Preserves ADR-001/005's truth-neutrality and competing views, ADR-016 Provenance, ADR-024's immutable mandates, ADR-032/033 uncertainty, and ADR-035/036/040 access and lifecycle boundaries. Earlier ADR files remain unchanged.

## Context

Human review concerns more than Findings. Identity proposals, Evidence links, Pack improvements, and output drafts need accountable review, but their criteria and decisions do not have identical meanings. A common framework must support attribution without flattening these objects into Findings or universal acceptance states.

## Decision

- Establish a common conceptual framework for human review while preserving object-specific semantics, criteria, permissions, eligibility, and authority. Reviewable targets may include Findings; Claims and Evidence links; Entity Resolution proposals; Relationships and temporal Interpretations; analytical Interpretations; Intelligence Pack proposals and improvements; output drafts and release candidates; and other domain-specific artifacts.
- The framework supports identifiable targets and relevant version/context, reviewer attribution, Evidence/context considered, review scope, reasoning, timing, and review history. Uncertainty, disagreement, relevant limitations and Provenance remain attributable through downstream use.
- A common review framework does not require every target to become a Finding. Reviewing an Evidence link, an identity proposal, or a release candidate does not automatically give it Finding semantics or settle Claim-creation authority.
- Finding Assessments remain separate append-only artifacts under ADR-021 with **ACCEPT**, **REJECT**, **UNCERTAIN**, and **NEEDS_REVIEW**. Finding Resolutions remain separate policy-scoped determinations under ADR-022 with **ACCEPTED**, **REJECTED**, **UNRESOLVED**, **DISPUTED**, and **SUPERSEDED**. These vocabularies retain their established meanings and do not automatically govern unrelated targets.
- Human review must not rewrite immutable analytical artifacts. Corrections and reconsiderations retain attributable review or knowledge history; material renewed analytical execution follows ADR-024 and ADR-044 rather than mutation of prior Runs or outputs.
- Domain-specific Packs may declare additional review requirements but cannot grant review authority, override Host restrictions, or weaken binding requirements. Actual review access and permitted operations use the shared security authority in ADR-035.
- Review completion does not automatically establish factual truth, Pack/model/composition verification, permission to disclose information, output release, or authority to perform an external action. Evaluation and those other responsibilities remain distinct.

## Rationale

Common attribution and context allow review across the platform while target-specific meaning prevents an identity decision, analytical judgement, workflow determination and disclosure approval from collapsing into one status.

## Consequences

### Positive

Review can be extended without making every object a Finding. Existing Finding Assessments and Resolutions remain compatible, and downstream consumers can identify the judgement, context and limits that apply.

### Trade-offs

Different target types may require different criteria, permissible outcomes and eligibility. A generic completed-review indication cannot establish every target-specific requirement or substitute for missing Evidence and authority.

## Non-Decisions

- **OPEN QUESTION:** Detailed review schemas, target-specific state vocabularies, reviewer qualification and eligibility models, review interfaces, and domain-specific validation methods.
- Claim creation and detailed domain-specific review authority remain open. This decision assigns no universal persistent Claim-writing permission.
- No universal Finding Assessment/Resolution semantics, truth status, role model, storage architecture, API, implementation technology, commercial model or licensing decision is selected.

## Related Architecture

- [ADR-021: Separate human Assessments from Findings](0021-separate-human-assessments-from-findings.md)
- [ADR-022: Explicit Resolution and configurable resolution authority](0022-explicit-resolution-and-configurable-resolution-authority.md)
- [ADR-024: One analytical mandate per Run](0024-one-analytical-mandate-per-run.md)
- [ADR-033: Structured Uncertainty and Domain Extensions](0033-structured-uncertainty-and-domain-extensions.md)
- [ADR-035: Host-Controlled Access and Pack Restrictions](0035-host-controlled-access-and-pack-restrictions.md)
- [ADR-044: Review Corrections and Run Boundaries](0044-review-corrections-and-run-boundaries.md)
- [Human Review and Collaboration](../human-review-and-collaboration.md)
- [Knowledge Architecture](../knowledge-architecture.md)
- [Evaluation System](../evaluation-system.md)
