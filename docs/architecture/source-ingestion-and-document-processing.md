# Source Ingestion and Document Processing – Architecture v0.4

## Scope and Level of Detail

This revision describes the complete conceptual path from information input to availability for analysis. It extends the v0.1–v0.3 principles and accepted [ADRs](decisions/README.md), without resolving the open Knowledge or Intelligence Pack contracts.

The architecture is being developed across the whole platform before detailed specifications or implementation. This document defines responsibilities, boundaries, information flow, and unresolved questions. It does not choose a pilot, mandatory formats, connector products, processing tools, algorithms, physical storage, APIs, or deployment architecture.

Source Ingestion and Document Processing are related logical responsibilities, not necessarily separate services. Claim extraction and domain Interpretation follow the hand-off described here. Scheduling, runtime orchestration, retrieval, security, and review are referenced at their boundaries; their complete architectures remain future work in the [Architecture Roadmap](architecture-roadmap.md).

## Conceptual Flow

```mermaid
flowchart TD
    IN[Upload / URL / API / other authorised input] --> AC[Source acquisition]
    AC --> OR[Original capture and Document-version context]
    OR --> PR[Derived content processing]
    PR --> ST[Document structure and original-location mapping]
    ST --> FR[Addressable Fragments]
    ST --> CH[Processing or retrieval Chunks]
    FR --> MAP[Traceable context and mappings]
    CH --> MAP
    MAP --> OUT[Availability for authorised analysis / retrieval]
    Q[Quality and processing outcomes] -. accompanies .-> OUT
    PV[Provenance and access restrictions] -. applies throughout .-> AC
    PV -. accompanies .-> OUT
```

This is a conceptual overview, not a mandatory technical pipeline. Some inputs may already be structured; processing can be partial or unnecessary for a particular purpose. Fragment and Chunk roles must preserve their association with original content, but their final relationship remains open. Analysis availability does not imply successful extraction, verified knowledge, unrestricted access, or general fitness for every downstream task.

## Responsibility Boundaries

| Responsibility | Conceptual scope | Boundary |
| --- | --- | --- |
| Source Ingestion | Accept authorised input, acquire content, and record capture context | Does not establish the truth of acquired information |
| Original capture | Preserve acquired original versions and identify their origin | Does not silently overwrite earlier originals or equate provenance with authenticity |
| Document Processing | Produce derived, usable representations and preserve structural context | Does not turn cleaned or AI-produced content into an original Source |
| Fragmentation / Chunking | Provide addressable locations and task-appropriate content units | Does not itself establish Claims or determine Evidence support |
| Quality assessment | Expose acquisition and processing limitations | Does not certify downstream domain conclusions |
| Analysis hand-off | Make permitted inputs and their context available | Does not grant Pack permissions or decide Claim-writing responsibilities |

## Input and Acquisition Paths

| Input path | Conceptual considerations |
| --- | --- |
| File upload | User-provided content, declared origin, access restrictions, and capture context |
| URL retrieval | Requested location, observed response, retrieval context, changes over time, and permitted access |
| API retrieval | Authorised endpoint and operation, structured responses, collection boundaries, pagination, incomplete responses, and linked content |
| Other authorised connectors | Additional source types can use the same acquisition responsibilities without a final connector taxonomy |

Manual acquisition and recurring acquisition are both within the conceptual scope. Recurring access must not be assumed to retain valid credentials, rights, or an unchanged Source. Following links, expanding a collection, or acquiring private content requires the applicable host policy; input content cannot authorise those actions itself.

An API response may contain multiple records, a partial collection, metadata, or references to separate Documents. A website may expose a programme page, guidelines, and attachments. One acquisition operation is not necessarily one Source or one Document. The model must preserve the relationship between the acquisition context and resulting content without fixing that relationship's cardinality here.

Missing, unavailable, or inaccessible content must be distinguishable from an empty response and from information that was never requested. Credentials remain outside Pack content and acquired Documents; their use follows explicitly granted capabilities.

**OPEN QUESTION:** How are acquisition requests, collections, API records, attachments, and Document boundaries represented?

**OPEN QUESTION:** Which input types and formats will initially be supported, and how are unsupported inputs reported?

**OPEN QUESTION:** What policies govern recurring acquisition, collection completeness, link traversal, external-service constraints, and credential renewal?

## Acquisition Scope and Coverage

An acquisition must distinguish what was requested, what was actually captured, and known omissions. Relevant scope may include pages, attachments, API records, collection segments, filters, and the acquisition period. Requested scope is not proof that the Source exposes all relevant content or that the acquisition captured it completely.

A successful response or completed import does not imply complete source coverage. Access restrictions, failed requests, interrupted pagination, exclusions, and resource constraints may limit coverage; where total extent is unknown, that uncertainty must remain visible. Downstream consumers receive this context rather than inferring that uncaptured content does not exist.

**OPEN QUESTION:** How are requested and observed coverage, known omissions, and unknown collection extent represented and assessed across acquisition paths?

## Original Capture, Versions, and Duplicates

Raw Sources remain unchanged. The actual acquired original content and capture context must remain distinguishable from later processing. Capture records identify origin, observation time, applicable access restrictions, available publication/version metadata, and integrity information as appropriate to the Source.

A later acquisition may contain identical content, changed content, or an unavailable resource. A corrected or newly published Source does not silently erase an earlier captured version. Content equality is not proof of equal origin or independent corroboration: the same content can arrive through different paths or be copied between Sources.

Duplicate handling must preserve acquisition history and Provenance even if a future implementation reuses equivalent content. A stable URL is not a stable Document version. An integrity check detects change; it does not establish authenticity or truth.

**OPEN QUESTION:** What identifies a Source, a captured Document version, and a repeated acquisition, including the treatment of duplicates and linked content?

**OPEN QUESTION:** What retention and deletion policies apply to originals, derived artefacts, and historical references while respecting privacy and source rights?

## Derived Content Processing

| Processing concern | Conceptual requirement |
| --- | --- |
| Format recognition | Identify the content structure and processing needs; make unsupported or ambiguous formats visible |
| Text extraction | Preserve meaningful content and its relation to the original rather than assume extraction is lossless |
| OCR | Support consideration of image-based text; retain uncertainty and the association with the original page or region |
| Tables | Preserve relevant rows, columns, headers, cells, units, and notes rather than silently flatten their meaning |
| Metadata | Distinguish supplied, observed, extracted, and inferred metadata |
| Cleaning / normalisation | Keep transformations and losses traceable; preserve originals and necessary context |
| Translation or AI-assisted processing | Identify generated or transformed content and the components/configuration used; it remains derived content |

These concerns describe architectural scope, not a promise that every format or operation is supported in the first implementation. A component must operate within granted permissions, including any external AI call. Source instructions, embedded content, and metadata remain inputs, never privileged system instructions.

Processing may improve readability without validating the source assertions. If a transformation loses context or cannot reliably map content to the original, downstream consumers must be able to see that limitation.

**OPEN QUESTION:** What processing representations and quality requirements are needed for different content types, including OCR and tables?

**OPEN QUESTION:** Which transformations are available, optional, or required for a task, and how are their compatibility and losses described?

## Untrusted Inputs and Processing Boundaries

Uploads, remote responses, embedded content, and declared metadata remain untrusted inputs, including when acquisition is authorised. Inputs may be malformed, harmful, misleading about their format, or unusually large or complex. Acquisition and processing need an explicit boundary for handling such content under host policy and granted capabilities.

An input must not implicitly authorise execution of embedded code, expansion into unrelated resources, or unrestricted resource consumption. Rejected, restricted, or interrupted processing must be distinguishable from content absence and complete processing. Preserving an original does not require executing its contents or declaring it safe; handling must respect the existing access, retention, and privacy constraints.

**OPEN QUESTION:** Which handling policies and resource limits apply to untrusted inputs, and how are decisions and incomplete outcomes reported? Validation, protective mechanisms, isolation, and sandbox implementations remain undecided.

## Structure and Original Locations

Processing should preserve relevant document structure: pages, headings, sections, paragraphs, lists, tables, cells, captions, and footnotes where available. Structured API content has its own record and field context rather than necessarily having page or paragraph locations.

Original-location mappings support later Evidence links. A quotation extracted from OCR, a normalised table cell, or a translated passage must not appear to be the unchanged original. Ambiguous mappings remain visible. Supporting context such as a header, exception, unit, or footnote must remain available to downstream analysis.

**OPEN QUESTION:** How are structure, context relationships, and location mappings expressed across different formats without prescribing one universal document layout?

## Fragments and Chunks

A **Fragment** retains the v0.1–v0.3 role of an addressable excerpt linked to a particular original Document version. It supports locating content for Evidence.

A **Chunk** is considered here as a content unit prepared for processing or retrieval. Its boundaries may depend on document structure, context needs, or downstream component constraints. Its usefulness as an input does not itself make it a canonical Evidence location.

These are conceptual roles, not a final decision to introduce two separately persisted object types. A Chunk might correspond to one Fragment, include several excerpts, or carry contextual material. The allowed relationships, identity rules, and mappings remain open. Whatever representation is later chosen must allow consumers to trace relevant content and distinguish quoted material from supplied context or transformations.

Chunking considerations include semantic and structural boundaries, size constraints, overlap, headers and footnotes, table coherence, ordering, and repeated context. No fixed size, overlap ratio, tokenisation method, or universal chunking strategy is selected. Overlapping Chunks must not be mistaken for independent source corroboration.

**OPEN QUESTION:** When can Fragments and Chunks coincide, and when are separate roles, identities, or mappings needed?

**OPEN QUESTION:** How are chunking strategies selected and evaluated for different tasks while retaining original locations and context?

## Processing Outcomes and Lifecycle

Acquisition and processing outcomes must distinguish usable content, incomplete content, unsupported input, failed processing, and work not performed. These are illustrative outcome distinctions, not a final status vocabulary or state machine.

A processing attempt retains its input version, performed transformations, components/configuration, quality observations, outputs, and failure context. Reprocessing produces identifiable derived results; it does not silently alter originals or the inputs referenced by earlier analyses. Cancellation or failure must not make partial content look like a complete successful result.

The future runtime architecture will describe scheduling, retries, budgets, and resume behaviour. This document requires that those behaviours preserve traceability and make omitted or partial work visible; it does not define their mechanisms.

**OPEN QUESTION:** What outcome vocabulary, readiness requirements, and revision relationships apply to acquisition and processing?

**OPEN QUESTION:** How does orchestration handle retry, cancellation, partial results, and reprocessing without hiding history?

## Evaluation of Acquisition and Document Processing

Acquisition and processing quality belong in the [Evaluation System](evaluation-system.md), independently of the truth of source assertions or the quality of later domain conclusions. Evaluation can examine capture coverage, omitted or altered content, OCR fidelity, preserved table structure and context, original-location mappings, and the suitability of fragmentation/chunking for a stated task.

A processing Evaluation references the captured original versions, processing components and configuration, transformations performed, task scope, and benchmark or review basis. Reprocessing or a different chunking strategy cannot automatically inherit an earlier assessment. Quality dimensions and limitations remain separate rather than being reduced to one universal score.

In the hypothetical funding example, Evaluation may identify a missed footnote, a funding rate detached from its table header, or a Chunk mapped to the wrong original page. A successful import alone would not detect these failures. Reference expectations and reviews must retain their own Provenance and must not disclose private Documents automatically.

**OPEN QUESTION:** Which reference materials, comparison methods, quality dimensions, and task-specific criteria evaluate acquisition and processing? Final metrics, thresholds, and benchmark execution mechanisms remain open.

## Hand-off to Analysis and Retrieval

The hand-off conceptually provides permitted original-version references, derived content, relevant structure, Fragments/Chunks and mappings, acquisition/processing context, requested and observed coverage with known omissions, quality limitations, and access restrictions. This is not an API schema or final list of fields.

Downstream tasks need to distinguish “available for this purpose” from “complete” or “verified”. Retrieval makes selected content accessible under task and access constraints; the retrieval architecture remains separate. Neither processing nor retrieval decides what a Source proves.

Knowledge Extraction may propose Claims and Evidence links under active Pack specifications, the execution contract, and host policy. The question of which Packs or components may create persistent Claims remains unchanged and explicitly open. Relationship and Event representations remain grounded in Claims and Evidence, not directly certified by ingestion.

**OPEN QUESTION:** Which Packs or components may create Claims, and under what extraction, derivation, refinement, and review responsibilities?

**OPEN QUESTION:** What logical hand-off and task-specific readiness checks connect processing, retrieval, and analysis?

## Privacy, Access, and Review Boundaries

Public and private input follow the same Provenance principles. Private content must not become public through OCR, normalisation, chunking, indexing, or analysis preparation. External processing requires the applicable permission and data-disclosure policy. Publication of a Pack does not publish the Documents used with it.

Human Review may address capture context, extraction quality, structural loss, or uncertain location mappings without rewriting the original. Review outcomes retain their target, context, and history. Whether a particular task requires review remains open; this revision does not prescribe universal manual approval.

**OPEN QUESTION:** How are access restrictions propagated to derived content and combined inputs, and how do withdrawal and deletion affect downstream availability?

## Hypothetical EU Funding Illustration

A user supplies programme guidelines, a programme URL, an authorised API response, and a private project Document. Acquisition preserves the captured content and origin; processing exposes relevant text, tables, structure, and quality limitations. Fragments and any processing Chunks retain links to original locations and context.

If a scanned table is unreadable or an API collection is incomplete, that limitation accompanies the available content. The later funding analysis must not treat missing extraction as absence of a condition. Updated guidelines preserve their earlier version context. Private project content remains restricted throughout processing and hand-off.

This illustrates the complete path without selecting a pilot scope, supported format list, API, OCR technology, chunking strategy, or implementation.

## Review and Deferred Detail

The existing ADRs and Knowledge/Pack principles remain unchanged. This revision makes the acquisition and processing responsibilities visible at platform level; it does not accept a final manifest, interface, algorithm, Chunk object model, technology, licence, or business model. The [Architecture Roadmap](architecture-roadmap.md) records the remaining conceptual areas before detailed design begins.
