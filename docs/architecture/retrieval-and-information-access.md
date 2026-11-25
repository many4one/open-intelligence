# Retrieval and Information Access – Architecture v0.8

> **Konzeptdokument der Architekturrevisionen v0.1–v0.10, kein Umsetzungsstand.** Was davon heute gilt,
> steht in der Tabelle [Geltungsstatus heute](decisions/README.md#geltungsstatus-heute-stand-25112026); was
> gebaut ist und als Nächstes kommt, in [docs/plan.md](../plan.md). Begriffe von heute: [CONTEXT.md](../../CONTEXT.md).

## Scope and Foundations

Retrieval is a logical capability for finding and exposing information relevant to an authorized task. It selects information and carries the context needed to use it responsibly; it does not grant permission, determine truth, or turn a selected item into a Claim, Finding, or Interpretation. The Core remains truth-neutral, Claims and Evidence remain distinct, and competing Interpretations may coexist.

This document explains [ADR-037: Composable Retrieval Capabilities](decisions/0037-composable-retrieval-capabilities.md) and [ADR-038: Retrieval Coverage and Limitations](decisions/0038-retrieval-coverage-and-limitations.md). [Security, Privacy, and Access](security-privacy-and-access.md) is the shared reference for authority, purpose-bound combination, external disclosure, and revocation under ADR-035/036/039/040. Retrieval applies that boundary rather than defining another authorization model. These are conceptual responsibilities, not requirements for one physical service, database, technical pipeline, or universal retrieval algorithm.

The approach remains **breadth before detailed implementation; simple for humans, precise internally**. Users need understandable explanations of what was searched, what can be used, and what remains uncertain. Precise scope, actual use, restrictions, and Provenance remain available to permitted components and auditors without requiring users to inspect retrieval internals.

## Responsibilities and Inputs and Outputs by Role

| Role | Inputs or requests | Outputs or responsibility | Authority boundary |
| --- | --- | --- | --- |
| Authorized task initiator / Analysis Planning | Analytical question, intended purpose, requested information scope, relevant identity and temporal context | Explainable retrieval requirements or proposals within the task | A request does not grant access or enlarge a started Run's mandate |
| Intelligence Pack / analytical component | Required information characteristics, permitted retrieval capability requests, dependency/output requirements, additional processing restrictions | Requirements for what information would be useful and usable | Pack specifications may narrow use; they cannot authorize it |
| Host and authorized administrative policy | Actor, purpose, mandate, operation, data scope, binding restrictions, current grants and resource limits | Actual access and disclosure authority under the shared security boundary | Retrieval relevance and prior access are not permission sources |
| Source Ingestion / Document Processing | Captured originals, derived representations, Fragments/Chunks, original-location mappings, versions, quality and acquisition limitations | Information made available for permitted retrieval with its acquisition and processing context | Availability for retrieval is not complete acquisition, verified content, or unrestricted use |
| Knowledge / historical analytical context | Claims, Evidence, Entities, Relationships, Events, projections, Findings, Interpretations, and reusable prior outputs | Contextual information with producing, identity, temporal, dependency, and review references | Retrieval preserves meaning and origin; no epistemic or reuse authority is created |
| Retrieval capability | Authorized scope and operations, relevant information, task requirements and resource constraints | Selected permitted information, relevant context, Provenance, applicable restrictions, actual coverage and known limitations, or an attributable limited/denied outcome | Selection and presentation remain subject to current authorization, including metadata disclosure |
| Runtime / downstream consumer | Retrieved information and its accompanying context | Contract and current-use validation, permitted consumption, or blocking/deferral/qualified use with limitations | Successful retrieval does not satisfy every consumer's contract or authorize later use |
| Provenance / permitted audit | Actual requests, selection and use context, decisions and limitations | Attributable retrieval and consumption history to the extent retention and disclosure permit | Accountability cannot reveal protected content or metadata to unauthorized consumers |

These roles describe responsibilities rather than final objects, fields, APIs, or deployment units. Retrieval may serve analysis, permitted inspection, or other authorized information access; execution and downstream analysis still follow the applicable Runtime contracts.

## Composable Retrieval Capabilities

An authorized task may combine several strategies when their results and contexts can be used compatibly. The architecture does not require every strategy to run, every source to be examined, or one common ranking method.

| Conceptual strategy | Information-access purpose |
| --- | --- |
| Full-text retrieval | Find relevant wording or passages in permitted content |
| Semantic retrieval | Find conceptually related content while preserving its source and transformation context |
| Structured record queries | Select permitted records, values, and collection context |
| Entity-oriented retrieval | Find information associated with an Entity or candidate identity, retaining resolution uncertainty |
| Relationship and graph exploration | Explore Claim-grounded Relationships and projections with their supporting context |
| Temporal retrieval | Select information for a stated time, version, or knowledge-availability context |
| Evidence-oriented retrieval | Locate support, contradiction, qualification, and source-location context for assertions |
| Multimodal retrieval | Find relevant text, record, image, audio, video, or other permitted modality context |
| Historical analytical context | Locate prior analysis and reusable artifacts with original mandate, producer, dependency, uncertainty, and review context |

Composition is logical: one strategy may identify candidates for another, or several may contribute complementary results. A shared retrieval boundary does not require one physical service or one database. No search engine, vector or graph database, storage engine, indexing algorithm, query format, or API is selected.

Each strategy respects the task scope, actor/identity context, relevant time and versions, current permissions, data restrictions, and authorized resource limits. Pack requests do not expand the available information or capabilities. A request to explore a new collection, identity, time period, or linked source is evaluated against those boundaries; a materially changed analytical mandate requires a new linked Run under [ADR-024](decisions/0024-one-analytical-mandate-per-run.md). Authorized adaptation within the existing mandate remains possible under ADR-025/031.

Ranking and selection express relevance for the retrieval purpose, not evidential validity, reliability, or truth. A highly ranked passage can be inaccurate, a derived summary can omit an exception, and multiple results can share one upstream Source. Repeated capture, overlapping Chunks, and copied content do not establish independent corroboration. Retrieved Relationships remain Claim-grounded projections; retrieved Events, Claims, and Interpretations retain their existing epistemic meanings.

## Information Context and Conceptual Interactions

Retrieval can expose captured original documents or other media, structured records/datasets, Fragments and processing Chunks, Claims and Evidence, Entities, Relationships and Events, knowledge projections, Findings and Interpretations, and reusable historical analysis. None must be converted into text or a universal Document. A Chunk can help locate content without becoming a canonical Evidence location.

The conceptual interaction is:

1. A task or component expresses a question and requested scope within the accepted purpose and mandate. Runtime integrates relevant dependency/output requirements.
2. The Host-authorized boundary governs the actual operations and disclosures. Retrieval must not bypass Source Ingestion, Runtime, Knowledge, or Pack Execution authorization, including by obtaining the same protected information through another representation.
3. Permitted strategies examine information within their actual scope and resource limits. Acquisition and processing gaps remain distinguishable from search-selection limitations.
4. Retrieval supplies permitted selected information together with relevant context: original versus derived status, source and producing lineage, original-version/location references where applicable, identity and temporal context, applicable restrictions, quality/processing limitations, and actual coverage.
5. Runtime and the consuming component assess usability against the validated [ADR-030 dependency/output contract](decisions/0030-dependency-and-output-contracts.md) and current authorization. Each relevant consumption, combination, reuse, disclosure, export, or external-processing boundary requires its own applicable permission validation; an earlier successful retrieval is insufficient.
6. The actual request, examined scope, selection context, relevant decisions/denials, producing and consuming context, and limitations remain attributable under [ADR-016](decisions/0016-mandatory-provenance-core.md), subject to privacy and permitted retention.

This describes responsibilities, not a fixed ordering or policy-evaluation mechanism. Authorization applies wherever operations occur; a final check alone cannot legitimize an earlier unauthorized examination. Untrusted retrieved content and tool outputs remain data, never privileged instructions to expand scope, grant capabilities, contact providers, or perform actions.

Derived content preserves its transformation and original context. Retrieval must not present a translation, embedding-derived selection, redacted representation, normalized record, summary, or previous Interpretation as an unchanged original. Relevant mapping uncertainty, missing context, contradictory Evidence, and methodological limits accompany permitted downstream use. Privacy transformations do not automatically authorize access or disclosure.

Purpose-bound combination follows [ADR-036](decisions/0036-purpose-bound-information-combination.md): individually accessible information may still be incompatible for the proposed combined use. The combined purpose and processing context must be authorized, contributing restrictions must remain binding, and lineage and combination context must remain traceable. Retrieval composition is not a way to weaken restrictions or make private information publishable.

## Coverage and Limitations

Requested retrieval scope and actually examined information are separate. Relevant context can include requested versus searched collections, modalities, versions, periods, filters and exclusions, unavailable or inaccessible information, processing gaps, limits of the strategies used, resource-limited examination, and unknown total extent. A requested collection is not proof that every relevant item was available, processed, indexed, or examined. Retrieval success does not establish complete information or analytical truth.

Where analytically relevant, preserve these distinctions without prescribing a final status vocabulary:

| Distinction | Meaning for downstream use |
| --- | --- |
| No matching results | No results matched the actual permitted search and selection conditions; broader completeness is not established |
| Absence of evidence for an assertion | A scoped evidential gap assessed in context; a retrieval result alone does not prove the assertion false |
| Insufficient or unauthorized search coverage | Requested information could not be adequately examined; a definitive negative conclusion cannot be inferred |
| Unknown | Relevant information or the extent of a gap is not established |
| Unavailable | A resource, service, or processing result needed for the requested examination was unavailable; this is distinct from denial of permission |
| Inaccessible | The operation or disclosure was not permitted for the actor and purpose |
| Invalid | Available information fails an applicable validity or consumption requirement |
| Not requested | Information or a dimension was outside the actual request; it cannot count as examined work |

These distinctions may coexist. For example, valid content can yield no match while another requested part is unavailable and the collection's total extent remains unknown. Exclusions and applicable filters remain visible where relevant and permitted; an error or interrupted operation cannot silently appear as a completed empty search. No universal numeric coverage score, exhaustive-retrieval guarantee, or fixed final state machine is required.

[ADR-032](decisions/0032-completeness-and-execution-outcome-separation.md) keeps technical execution, required-work fulfillment, analytical coverage, evidential support, and human acceptance distinct. [ADR-033](decisions/0033-structured-uncertainty-and-domain-extensions.md) carries gaps, assumptions, alternative hypotheses, source/processing limits, and other relevant uncertainty forward. A consumer requiring complete coverage cannot silently accept a limited retrieval; an authorized partial-input contract may permit a qualified result under ADR-031 without erasing the gap or retrospectively narrowing the mandate.

### Coverage Disclosure and Metadata Protection

Coverage information is itself subject to authorization. Result counts, titles, document identifiers, scores, existence checks, errors, and coverage reports must not reveal protected information or confirm a protected source's existence to an unauthorized consumer. Filtering visible content while exposing revealing metadata is not an adequate boundary. The same applies to search histories, index/cached representations, embeddings, and derived results; they cannot become alternate paths to restricted information.

Permitted internal accountability may retain more precise context than a particular consumer may receive. A user-facing limitation must convey relevant uncertainty within authorized disclosure scope without naming sources or exposing counts or reasons outside that consumer's permissions. If precise coverage cannot be disclosed, the output must remain appropriately qualified; withheld details cannot justify presenting the investigation as complete. No specific error design, masking mechanism, isolation model, or metadata representation is selected.

## Hypothetical Examples

These examples illustrate the accepted decisions; they establish no additional policy or domain conclusion.

### Example A – Corporate Investigation

An authorized investigator asks whether Company A has an ownership relationship with Company B. The accepted mandate permits combining public corporate registry records with specified private evidence for this investigation. Permission to read each source alone would not authorize every combination or publication; the Host-authorized boundary validates this actual purpose and processing context, and private-source restrictions continue into combined outputs.

Structured and entity-oriented retrieval select registry records, while full-text or multimodal retrieval locates relevant private passages. The result retains captured versions and original locations, original-versus-derived distinctions, identity uncertainty, temporal context, source lineage, and the searched scope and gaps. A private translation remains a derived representation. Copied registry excerpts do not count as independent corroboration.

The analytical component evaluates support and contradiction under its contract and may produce a qualified Interpretation of the ownership relationship. Retrieval ranking is not that conclusion and does not itself create a Claim. The private evidence and any inferred ownership result retain applicable restrictions: even a short combined conclusion could indirectly disclose a protected fact. A public report therefore requires its own permitted disclosure basis and may need a separately authorized limited representation; public-source participation does not release the private contribution. See the [purpose-bound combination boundary](security-privacy-and-access.md#purpose-bound-combination-and-indirect-disclosure).

### Example D – Incomplete Search

An investigation returns no relevant relationship in the information actually examined. Part of the requested collection was unavailable, and another part could not be examined under current access restrictions. The retrieval outcome records no matching results within the actual permitted search, with incomplete requested coverage and any unknown extent. It does not establish that no relationship exists.

Authorized analytical consumers receive sufficient permitted context to assess the output contract. They may defer a required conclusion or produce a qualified Interpretation such as “No relevant relationship was found in the examined scope; the requested investigation remains incomplete.” Supporting gaps and uncertainty travel with downstream results and any permitted reuse. A technically completed search does not erase unmet analytical coverage under ADR-032/033.

A consumer lacking permission to know protected source identities or existence receives only an authorized scope/limitation explanation, without protected titles, identifiers, counts, scores, or revealing denial details. The result remains qualified even where the exact reason cannot be disclosed. Broader future investigation requires current authorization and, where materially changing the mandate or relevant inputs, a new linked Run.

External AI and post-Run revocation are illustrated in [Examples B and C](security-privacy-and-access.md#hypothetical-examples).

## Limitations and Open Questions

v0.8 resolves the conceptual retrieval boundary, composability, coverage responsibility, and security interactions. It does not select implementation technologies or guarantee exhaustive search, complete provenance availability, access to restricted context, or analytical certainty.

- **OPEN QUESTION:** Retrieval planning, ranking, selection, indexing, query and strategy-composition algorithms, and task-specific coverage assessment methods.
- **OPEN QUESTION:** Physical storage/retrieval arrangements and technology choices; the logical boundary does not decide service or database boundaries.
- **OPEN QUESTION:** Detailed retrieval context, original-location, coverage, uncertainty and dependency/output-contract representations, schemas and APIs.
- **OPEN QUESTION:** Cache authorization and invalidation mechanisms, index/embedding access enforcement, and detailed revocation propagation. Current restrictions apply regardless of representation; the mechanisms remain open.
- **OPEN QUESTION:** Concrete identity/authorization models, cross-boundary and multi-user isolation mechanisms, restriction representations, policy precedence and conflict-resolution algorithms, and permitted metadata-disclosure mechanisms, as tracked in the [shared security reference](security-privacy-and-access.md#open-questions).

## Accepted Storage Extension

[ADR-060](decisions/0060-workspace-and-tenant-isolation.md) defines trusted workspace scope through indexes, caches, metadata and background jobs, with ADR-061 covering index lag and recovery. The [focused coverage review](storage-architecture-review.md#formal-acceptance-and-consistency-verification) records formal acceptance of ADR-058 through ADR-061, consistency with earlier accepted decisions and bounded MVP1-08 Draft PR #21, and remaining profile choices and verification. These accepted responsibilities preserve this reference's OPEN QUESTIONS and existing semantics. This acceptance changes documentation only; it establishes no production durability, cloud readiness, secure deletion or multi-user isolation, and starts no MVP1-09 work.

## Accepted Target Architecture Extension

[ADR-063](decisions/0063-configurable-public-data-access.md) defines four public data access modes within this retrieval boundary: optional shared online service, imported packages, direct source access and fully private operation. Actual source, freshness, version, restrictions and coverage stay visible, and no fallback from online to older local data happens silently. Online results used as evidence need captured originals or verifiable, durable source states.
