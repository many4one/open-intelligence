# ADR-036: Purpose-Bound Information Combination

Status: Accepted

Decision context: Architecture v0.8. Accepted owner decision: **2C — Purpose-Bound Combination of Authorized Information**.

Historical relationship: Extends the existing public/private, Source lineage, and derived-content restrictions in Source Ingestion and Knowledge Architecture. Preserves ADR-002/005's epistemic distinctions, ADR-016 Provenance, ADR-027's conditional reuse, and ADR-030/033's consumption and uncertainty requirements. No earlier accepted decision is superseded.

## Context

Useful analysis may combine public records with confidential documents, knowledge objects, and prior analytical outputs. Individual accessibility does not establish that combined use, inference, disclosure, or retention is authorized. A derived output may reveal protected information without quoting a source.

## Decision

- Heterogeneous information may be combined only when the combined use is authorized for its actual purpose and processing context under the Host authority in ADR-035. This includes captured original documents and other media; structured records and datasets; Fragments and processing Chunks; Claims and Evidence; Entities, Relationships, and Events; Knowledge projections; Findings and Interpretations; and reusable historical analysis outputs.
- Accessibility, permission to analyze, external disclosure, redistribution, publication, and retention are separate concerns. Permission for one does not imply permission for another. Public information also remains subject to applicable usage and disclosure restrictions.
- Derived information and combined results must preserve all applicable restrictions. Combining sources must not weaken a binding restriction from any contributor; a public contribution does not make private information publishable. Applicable restrictions may affect processing, downstream consumption, sharing, export, retention, and reuse.
- Conflicting or incompatible restrictions must not be silently resolved through permissive assumptions. Affected combined use cannot proceed without an authorized compatible basis; existing Runtime contracts govern permissible limitation, alternatives, partial work, or blocking. This is a responsibility boundary, not a final policy precedence algorithm.
- Authorization and disclosure assessment must consider indirect disclosure from derived outputs and multi-source inference. Summaries, inferred ownership relationships, aggregates, associations, and outputs from repeated combinations may expose protected facts or identities even when no original passage is reproduced. Omitting names, transforming content, or labeling an output derived does not automatically authorize its use or disclosure.
- Source lineage, contributing originals versus derived representations, actual combination purpose/context, producer and consuming context, applicable restrictions, and known limitations remain traceable under ADR-016. Lineage is not itself an entitlement to expose protected contributors or infer source independence.
- Downstream consumers receive the context permitted and required for evaluating usability under ADR-030, with uncertainty and limitations preserved under ADR-032/033. Where restrictions prevent sufficient context or permissible use, the output cannot silently be presented as fully supported or unrestricted.
- Meaningful mixed public/private analysis remains possible within an authorized purpose and processing context. Subsequent sharing, export, publication, external processing, or reuse requires its own applicable authorization; authorization for internal combination does not establish public disclosure rights.

## Rationale

Purpose-bound combination supports useful analysis across information types while preventing derived information and inference from becoming routes around the rights attached to contributing sources.

## Consequences

### Positive

Authorized mixed-source analysis can preserve both analytical context and source restrictions. Downstream use remains accountable even when its information is derived rather than copied.

### Trade-offs

Individually accessible sources can be incompatible for a particular combined use. Restricted provenance and inference risk may limit dissemination, independent review, or reuse of otherwise useful results.

## Non-Decisions

- **OPEN QUESTION:** Policy precedence and conflict-resolution algorithms, detailed permission/restriction representations, and a concrete identity/authorization model.
- **OPEN QUESTION:** Domain-specific disclosure/inference assessment methods, compliance requirements, approved privacy transformations, and detailed retention determination.
- No universal classification taxonomy, automatic declassification rule, inference-risk score, technology, schema, API, or implementation mechanism is selected.

## Related Architecture

- [ADR-035: Host-Controlled Access and Pack Restrictions](0035-host-controlled-access-and-pack-restrictions.md)
- [ADR-016: Mandatory provenance core](0016-mandatory-provenance-core.md)
- [ADR-027: Provenance-preserving internal reuse](0027-provenance-preserving-internal-reuse.md)
- [ADR-030: Dependency and Output Contracts](0030-dependency-and-output-contracts.md)
- [ADR-033: Structured Uncertainty and Domain Extensions](0033-structured-uncertainty-and-domain-extensions.md)
- [Security, Privacy, and Access](../security-privacy-and-access.md)
- [Retrieval and Information Access](../retrieval-and-information-access.md)
- [Knowledge Architecture](../knowledge-architecture.md)
- [Provenance and Evidence](../provenance-evidence.md)
