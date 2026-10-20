# ADR-037: Composable Retrieval Capabilities

Status: Accepted

Decision context: Architecture v0.8. Accepted owner decision: **3B — Composable Retrieval Capabilities**.

Historical relationship: Extends the logical retrieval responsibilities anticipated by Knowledge Architecture and v0.4 Source Ingestion. Preserves ADR-001/002/005 epistemic boundaries, ADR-024/025's immutable mandate and bounded adaptation, ADR-027 reuse, and ADR-030's dependency/output contracts. It selects no implementation and supersedes no accepted decision.

## Context

Analytical tasks need access to heterogeneous originals, knowledge, and historical context. Different questions require different selection strategies. A shared information-access boundary should preserve consistent context and restrictions without requiring one universal algorithm or turning search relevance into truth.

## Decision

- Retrieval is a logical information-access capability whose strategies must be composable. Conceptual strategies may include full-text, semantic, structured record queries, entity-oriented, relationship/graph exploration, temporal, evidence-oriented, multimodal, and historical analytical-context retrieval. These are examples, not mandatory implementations or an exhaustive list.
- The architecture does not require a single universal retrieval algorithm. A shared logical retrieval boundary does not require one physical service, one database, or a particular storage arrangement.
- Intelligence Packs may express retrieval requirements or request permitted capabilities. Actual access and operations remain governed by Host-authorized capabilities and binding restrictions under ADR-035/036; neither a Pack requirement nor a retrieval plan creates permission authority.
- Retrieval respects task scope, actor/identity context, applicable immutable mandate, temporal context, permissions, data restrictions, and authorized resource limits. It cannot bypass Source Ingestion, Runtime, Knowledge, or Pack Execution authorization. External processing used in retrieval is also subject to ADR-039.
- Results preserve distinctions among captured originals, derived representations, Fragments, Chunks, Claims, Evidence, projections, Findings, and Interpretations. Processing Chunks do not automatically become canonical Evidence locations; original-version and appropriate original-location mappings remain available with their limitations.
- Results provide relevant context, Provenance, restrictions, and limitations required by permitted downstream consumers. Relevant context includes producing and selected versions, identity and temporal basis, contributing-source lineage, processing losses, and retrieval coverage under ADR-038. Disclosure of that context itself remains restricted.
- Retrieved information must satisfy the applicable v0.7 dependency and output contracts. Runtime validates admissibility and downstream usability under ADR-030; a successful selection does not waive a required dependency or allow incompatible output use. Partial inputs follow ADR-031 and preserve ADR-032/033 completeness and uncertainty distinctions.
- Ranking or selection relevance does not imply evidential validity, reliability, corroboration, or truth. Retrieved information does not automatically constitute a Claim, Finding, or Interpretation; existing authorized extraction and analytical responsibilities remain separate. The Core gains no epistemic authority.
- Retrieval from prior analytical context retains original producer, historical inputs, uncertainty, and consuming-use attribution. Reuse requires current authorization and dependency/context compatibility under ADR-027/029/034/040; prior access or ranking cannot establish current reuse validity.

## Rationale

Composable capabilities support heterogeneous analytical questions while a consistent logical boundary preserves the context and restrictions needed for responsible consumption.

## Consequences

### Positive

Tasks and Packs can combine suitable information-access strategies without adopting a universal retrieval system. Consumers can assess selected information without mistaking technical retrieval for analytical support or permission.

### Trade-offs

Different strategies can yield overlapping, incomplete, or incomparable results. Composition must preserve context and limitations, and suitable information may remain inaccessible or unusable under the consuming contract.

## Non-Decisions

- **OPEN QUESTION:** Retrieval planning, ranking, indexing, query, strategy-composition, selection, and deduplication algorithms.
- **OPEN QUESTION:** Storage/retrieval technologies, cache authorization/invalidation mechanisms, detailed representations, schemas, APIs, and physical service boundaries.
- No search engine, vector database, graph database, storage engine, indexing algorithm, programming language, provider, or deployment arrangement is selected.

## Related Architecture

- [ADR-035: Host-Controlled Access and Pack Restrictions](0035-host-controlled-access-and-pack-restrictions.md)
- [ADR-036: Purpose-Bound Information Combination](0036-purpose-bound-information-combination.md)
- [ADR-038: Retrieval Coverage and Limitations](0038-retrieval-coverage-and-limitations.md)
- [ADR-030: Dependency and Output Contracts](0030-dependency-and-output-contracts.md)
- [Retrieval and Information Access](../retrieval-and-information-access.md)
- [Security, Privacy, and Access](../security-privacy-and-access.md)
- [Knowledge Architecture](../knowledge-architecture.md)
- [Source Ingestion and Document Processing](../source-ingestion-and-document-processing.md)
- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md)
