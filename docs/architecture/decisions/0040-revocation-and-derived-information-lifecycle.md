# ADR-040: Revocation and Derived Information Lifecycle

Status: Accepted

Decision context: Architecture v0.8. Accepted owner decision: **6C — Revocation-Aware Information Access and Derived Data Lifecycle**.

Historical relationship: Clarifies the existing access/retention qualifications in ADR-016 and Source Ingestion alongside ADR-024/027/029/034's historical integrity and conditional reuse. ADR-029's prohibition on deleting or rewriting outputs because an upstream dependency changed governs staleness and recalculation; it is not an exemption from applicable deletion requirements. ADR-016 already recognizes restricted/deleted content and limited replay, and ADR-024 qualifies historical preservation by retention policy. This decision does not supersede historical-output integrity, create an indefinite retention entitlement, or reinterpret contextual staleness as deletion. Earlier ADRs remain unchanged.

## Context

Permission and restrictions can change after content has been retrieved or an Analysis Run has completed. Copies and derived representations can otherwise provide routes around revoked access. Analytical history must remain attributable as permitted, while immutability cannot override applicable deletion requirements.

## Decision

- Earlier successful access does not establish permanent permission. Continued retrieval, consumption, reuse, disclosure, export, and external processing must respect current applicable authorization under ADR-035. An immutable analytical mandate records the accepted analytical basis; it does not freeze permissions or guarantee completion after revocation.
- Revocation, changed restrictions, withdrawal, and applicable deletion requirements may affect originals, derived content, indexes, Chunks, embeddings, Claims, Findings, Interpretations, reused artifacts, and downstream outputs. Cached or indexed representations, search metadata, and historical outputs must not become alternate access paths.
- Assess impact through relevant dependency and Provenance relationships without assuming that every related item has identical restrictions. Separate unaffected information, potentially affected information, and information whose use, disclosure, reuse, or retention is constrained. Incomplete dependency knowledge remains an explicit limitation rather than proof of no impact.
- Existing historical analytical records must not be silently rewritten to conceal prior execution or present a different analytical basis. Distinguish analytical historical integrity, present content accessibility, and physical retention. A completed Run is not retroactively failed merely because access later changes.
- Historical immutability is not permission to retain protected content against applicable deletion requirements. Where content must be deleted or withdrawn, preserve only permissible accountability context about prior execution and the lifecycle action, with explicit audit/reproducibility limits. Neither hidden retention in audit records nor re-exposure through references is permitted. This establishes no final audit representation or universal entitlement to retain identifiers or metadata.
- Conceptual outcomes include restricting further use, suppressing disclosure, invalidating reuse, withdrawal, and deletion where applicable. The appropriate outcome depends on current applicable authorization and obligations; revocation does not universally require physical deletion, and historical integrity does not promise unlimited retention.
- Preserve permissible attribution of restriction changes, impact assessment, authority, resulting use/reuse/disclosure/lifecycle consequences, and known gaps. Internal audit access remains restricted and cannot bypass revoked access or deletion requirements. Consumer explanations must not reveal protected source identities, content, or metadata.
- Restriction changes affecting analytical validity or reuse follow ADR-029/034's relevant dependency assessment and policy-controlled recalculation boundaries. Changed access, contextual staleness, analytical supersession, and physical deletion remain distinct concerns. Detection of impact does not authorize recomputation or access restoration.
- Material mandate or relevant input changes requiring renewed analytical execution follow ADR-024 and create new linked Runs where applicable. Only authorized, compatible adaptation within the immutable mandate may proceed under ADR-025/030/031. New outputs retain their new producing context; they do not overwrite the earlier analysis.

## Rationale

Separating historical accountability from accessibility and retention protects the integrity of past analysis without preserving information rights that no longer apply. Dependency-aware impact extends those responsibilities to derived and reused information.

## Consequences

### Positive

Revocation can constrain future use across original and derived information while permitted history continues to explain what actually happened. Mandatory deletion and attributable analysis can coexist without silent analytical revision.

### Trade-offs

Changed rights may make previous results unavailable, unusable, or difficult to verify. Incomplete dependencies and deletion can limit impact assessment or reproducibility; these limits must remain visible to the extent disclosure is permitted.

## Non-Decisions

- **OPEN QUESTION:** Detailed revocation propagation and deletion procedures, erasure propagation, legal retention determination, retention schedules, audit representations and audit-data lifecycle, and enforcement mechanisms.
- **OPEN QUESTION:** Cache authorization/invalidation, dependency impact methods, policy precedence, concrete identity/authorization models, and domain-specific compliance requirements.
- No unlimited historical retention, universal physical deletion guarantee, deletion schedule, retained audit field, storage technology, schema, API, or implementation mechanism is selected.

## Related Architecture

- [ADR-016: Mandatory provenance core](0016-mandatory-provenance-core.md)
- [ADR-024: One analytical mandate per Run](0024-one-analytical-mandate-per-run.md)
- [ADR-025: Mandate-bounded adaptive execution](0025-mandate-bounded-adaptive-execution.md)
- [ADR-027: Provenance-preserving internal reuse](0027-provenance-preserving-internal-reuse.md)
- [ADR-029: Dependency-aware stale and downstream invalidation semantics](0029-dependency-aware-stale-and-invalidation-semantics.md)
- [ADR-034: Dependency-Aware Recalculation Control](0034-dependency-aware-recalculation-control.md)
- [ADR-035: Host-Controlled Access and Pack Restrictions](0035-host-controlled-access-and-pack-restrictions.md)
- [Security, Privacy, and Access](../security-privacy-and-access.md)
- [Retrieval and Information Access](../retrieval-and-information-access.md)
- [Provenance and Evidence](../provenance-evidence.md)
- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md)
