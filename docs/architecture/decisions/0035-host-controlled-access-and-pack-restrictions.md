# ADR-035: Host-Controlled Access and Pack Restrictions

Status: Accepted

Decision context: Architecture v0.8. Accepted owner decision: **1C — Host-Controlled Access with Pack-Level Restrictions**.

Historical relationship: Extends the Host grant boundary and ADR-007's absence of privileged trust for AI-generated Packs. Preserves ADR-016 Provenance, ADR-023's human/internal distinction, ADR-024/025 mandate boundaries, and ADR-030's validated contracts. It clarifies conceptual authority without superseding an earlier accepted decision or rewriting historical ADRs.

## Context

Retrieval, composed Packs, derived content, and AI requests can make information technically reachable without establishing permission to use it. A successful earlier retrieval or a Pack's declared requirement cannot become an independent grant. Additional processing restrictions may nevertheless be necessary for a Pack or component to operate within its own requirements.

## Decision

- The Host and its authorized administrative policies control actual access and execution permissions. Intelligence Packs and components may declare additional restrictions for their own processing requirements; those restrictions may only narrow effective permissions and never independently expand them.
- AI-generated instructions, Pack specifications, documents, prompts, retrieved content, tool outputs, and user-provided source data are data or requirements, never permission-granting authorities. Untrusted content must not become privileged instructions through retrieval or processing.
- An access decision must consider the actor, actual task purpose, applicable analytical mandate, requested operation, relevant data scope, and binding restrictions. A capability request, compatible specification, or validated dependency contract does not itself grant access.
- Retrieval must respect authorization established for Source Ingestion, Runtime, Knowledge, and Pack Execution. It cannot open a parallel route around any of those boundaries. Indexes, embeddings, cached representations, derived results, and search metadata remain subject to applicable restrictions.
- Effective permissions must be validated at relevant use boundaries, including retrieval, processing, downstream consumption, reuse, disclosure, export, and external processing. Previous successful access is not evidence of continuing permission or permission for a different operation.
- Authorization decisions, denied operations, responsible actors or components, relevant policy/restriction context, and consequences for execution or output usability must remain attributable and auditable under applicable privacy and disclosure restrictions. Internal accountability does not authorize disclosure of protected content, source identities, or metadata.
- Runtime enforces applicable grants and validated contracts for actual execution. A Pack may request permitted capabilities or decline processing under its own stricter requirements; it cannot manufacture Host authority. An incompatible or denied request remains explicit and follows existing Runtime limitation, blocking, or partial-execution contracts.

This decision establishes conceptual authority and responsibility. It does not define a final permission hierarchy, role model, policy-evaluation mechanism, or precedence algorithm. [Security, Privacy, and Access](../security-privacy-and-access.md) is the shared conceptual authority reference; other architecture areas apply that boundary rather than define competing authorization models.

## Rationale

One accountable grant boundary permits useful Pack composition and retrieval while preventing specifications, AI instructions, and technical reachability from becoming self-authorization. Narrowing restrictions preserve processing requirements without creating another source of grants.

## Consequences

### Positive

The same authority governs information access across ingestion, retrieval, execution, reuse, and disclosure. Denials and restrictions remain explainable without making internal policy machinery the default human model.

### Trade-offs

Technically feasible work may be blocked or limited. Current authorization and narrower component requirements must be considered at relevant boundaries, and protected audit context can limit what a consumer may inspect.

## Non-Decisions

- **OPEN QUESTION:** Concrete identity and authorization models, detailed permission/restriction representations, policy precedence and conflict-resolution algorithms, and policy-evaluation/enforcement mechanisms.
- **OPEN QUESTION:** Cross-boundary and multi-user isolation, cache authorization/invalidation, and privacy-preserving audit representations and lifecycle.
- No role hierarchy, universal classification taxonomy, security product, storage system, deployment arrangement, implementation technology, schema, API, or unrelated governance choice is selected.

## Related Architecture

- [ADR-007: AI-generated Packs receive no privileged trust](0007-ai-generated-packs-receive-no-privileged-trust.md)
- [ADR-016: Mandatory provenance core](0016-mandatory-provenance-core.md)
- [ADR-024: One analytical mandate per Run](0024-one-analytical-mandate-per-run.md)
- [ADR-030: Dependency and Output Contracts](0030-dependency-and-output-contracts.md)
- [Security, Privacy, and Access](../security-privacy-and-access.md)
- [Retrieval and Information Access](../retrieval-and-information-access.md)
- [Intelligence Pack Model](../intelligence-pack-model.md)
- [Source Ingestion and Document Processing](../source-ingestion-and-document-processing.md)
