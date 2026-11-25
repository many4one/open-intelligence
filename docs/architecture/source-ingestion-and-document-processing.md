# Source Ingestion and Document Processing – Architecture v0.4

> **Konzeptdokument der Architekturrevisionen v0.1–v0.10, kein Umsetzungsstand.** Was davon heute gilt,
> steht in der Tabelle [Geltungsstatus heute](decisions/README.md#geltungsstatus-heute-stand-25112026); was
> gebaut ist und als Nächstes kommt, in [docs/plan.md](../plan.md). Begriffe von heute: [CONTEXT.md](../../CONTEXT.md).

## Scope and Level of Detail

This revision describes the complete conceptual path from information input to availability for analysis. It extends the v0.1–v0.3 principles and accepted [ADRs](decisions/README.md), without resolving the open Knowledge or Intelligence Pack contracts.

The architecture is being developed across the whole platform before detailed specifications or implementation. This document defines responsibilities, boundaries, information flow, and unresolved questions. It does not choose a pilot, mandatory formats, connector products, processing tools, algorithms, physical storage, APIs, or deployment architecture.

Source Ingestion and Document Processing are related logical responsibilities, not necessarily separate services. Claim extraction and domain Interpretation follow the hand-off described here. [Analysis Runtime and Orchestration](analysis-runtime-and-orchestration.md) defines the execution and human-control boundary, refined in v0.6 to one analytical mandate per Run and extended in v0.7 with conceptual dependency/output contracts, partial-input handling, and recalculation control. This document retains its v0.4 acquisition/processing scope. Architecture v0.8 defines the related [Retrieval and Information Access](retrieval-and-information-access.md) and shared [Security, Privacy, and Access](security-privacy-and-access.md) boundaries. Architecture v0.9 adds [Human Review and Collaboration](human-review-and-collaboration.md) and [Outputs and External Actions](outputs-and-external-actions.md) while acquisition-specific criteria and detailed representations/mechanisms remain open in the [Architecture Roadmap](architecture-roadmap.md).

## Heterogeneous Acquired Content

An acquired information resource may be document-oriented, record-oriented, media-oriented, or composite. The architecture must not require every Source or acquisition result to be converted conceptually into a Document. Input may include documents, structured datasets, individual API records, record collections, images, audio, video, and composite or container resources.

Source denotes the information origin/Provenance context. A captured original is the concrete content/version observed or acquired from that Source during acquisition. Document remains the established document-oriented form of captured original content. The terms dataset, record, media, and resource here describe conceptual input characteristics, not final persisted object types. Source Ingestion and Document Processing includes preparation of these different content types without requiring conversion to text or a universal document wrapper.

Evidence must eventually be able to reference appropriate original locations: a page, paragraph, or table cell; a structured record or field; an image region; an audio/video time interval; or a compound-resource part or other future addressable original-location context. The general dependency is Source → captured original / original location context → Fragment or addressable location → Evidence → Claim. Source → captured Document version → Fragment → Evidence → Claim is the document-oriented special case, not a mandatory processing sequence. The exact representations and locator contracts remain open; existing document-oriented examples do not restrict all acquired content to that path.

**OPEN QUESTION:** How are document-oriented, record-oriented, media-oriented, and composite acquired content represented while preserving original capture, versions, location context, and Evidence traceability? Captured original is a conceptual role, not a mandatory persisted CapturedOriginal Core object. No final CapturedOriginal, Dataset, Record, Media, or Resource object model is defined.

## Conceptual Flow

```mermaid
flowchart TD
    IN[Upload / URL / API / other authorised input] --> AC[Source acquisition]
    AC --> OR[Captured originals and version context]
    OR --> PR[Derived processing across content types and modalities]
    PR --> ST[Structure / spatial / temporal context and original-location mapping]
    ST --> FR[Addressable Fragments]
    ST --> CH[Processing or retrieval Chunks]
    FR --> MAP[Traceable context and mappings]
    CH --> MAP
    MAP --> OUT[Availability for authorised analysis / retrieval]
    Q[Quality and processing outcomes] -. accompanies .-> OUT
    PV[Provenance and access / usage / disclosure restrictions] -. applies throughout .-> AC
    PV -. accompanies .-> OUT
```

This is a conceptual overview, not a mandatory technical pipeline. Some inputs may already be structured or may remain in their original modality; processing can be partial or unnecessary for a particular purpose. Original capture does not imply a Document or text-only representation. Fragment and Chunk roles must preserve their association with original content, but their final relationship remains open. Analysis availability does not imply successful extraction, verified knowledge, unrestricted access, or general fitness for every downstream task.

## Responsibility Boundaries

| Responsibility | Conceptual scope | Boundary |
| --- | --- | --- |
| Source Ingestion | Accept authorised input, acquire content, and record capture context | Does not establish the truth of acquired information |
| Original capture | Preserve acquired originals, meaningful resource relationships, version context, and stable integrity information | Does not silently overwrite earlier originals or equate integrity with authenticity or truth |
| Document Processing | Produce derived, usable representations across content types and modalities; preserve structural, spatial, and temporal context | Does not present cleaned or AI-produced content as the captured original |
| Fragmentation / Chunking | Provide addressable locations and task-appropriate content units | Does not itself establish Claims or determine Evidence support |
| Quality assessment | Expose acquisition and processing limitations | Does not certify downstream domain conclusions |
| Analysis hand-off | Make permitted inputs and their context available | Does not grant Pack permissions or decide Claim-writing responsibilities |

## Input and Acquisition Paths

| Input path | Conceptual considerations |
| --- | --- |
| File upload | User-provided content, declared origin, applicable access/usage/disclosure/retention restrictions, and capture context |
| URL retrieval | Requested location, observed response, retrieval context, changes over time, and permitted access |
| API retrieval | Authorised endpoint and operation, structured responses, collection boundaries, pagination, incomplete responses, and linked content |
| Other authorised connectors | Additional source types can use the same acquisition responsibilities without a final connector taxonomy |

Manual acquisition and recurring acquisition are both within the conceptual scope. Recurring access must not be assumed to retain valid credentials, rights, or unchanged content available from a Source. Following links, expanding a collection, or acquiring private content requires the applicable host policy; input content cannot authorise those actions itself.

An API response may contain multiple records, a partial collection, metadata, or references to separate Documents. A website may expose a programme page, guidelines, and attachments. One acquisition request can result in multiple related captured resources and is not necessarily one Source or one Document. Their relationships to each other and to acquisition context must remain traceable without fixing a universal representation or cardinality here.

Missing, unavailable, or inaccessible content must be distinguishable from an empty response and from information that was never requested where analytically relevant. Disclosure of these distinctions must itself respect authorization, including protected source existence and metadata. Credentials remain outside Pack content and acquired content; their use follows explicitly granted capabilities.

**OPEN QUESTION:** How are acquisition requests, collections, API records, attachments, and acquired-content boundaries represented without requiring every result to be a Document?

**OPEN QUESTION:** Which input types and formats will initially be supported, and how are unsupported inputs reported?

**OPEN QUESTION:** What policies govern recurring acquisition, collection completeness, link traversal, external-service constraints, and credential renewal?

## Compound and Container Resources

Acquisition must preserve meaningful containment, membership, attachment, and parent/child relationships between compound resources and their parts. Examples include ZIP archives, email plus attachments, webpages with linked or embedded files, spreadsheets with multiple sheets, PDFs with embedded images or attachments, and API collections containing many records. These are illustrative resource forms, not selected implementation formats or a promise of initial support.

Captured parts retain their acquisition and parent context. A linked resource is not automatically contained content, and a collection member is not automatically an independent Source. Access to a parent does not implicitly authorise acquisition or processing of every part; omissions and restrictions remain visible. Separating content for processing must not silently discard its compound context.

**OPEN QUESTION:** How are containment, membership, attachments, links, and parent/child relationships represented across acquired resources and their parts without a universal container schema?

## Acquisition Scope and Coverage

An acquisition must distinguish what was requested, what was actually captured, and known omissions. Relevant scope may include pages, attachments, API records, collection segments, filters, and the acquisition period. Requested scope is not proof that the Source exposes all relevant content or that the acquisition captured it completely.

A successful response or completed import does not imply complete source coverage. Access restrictions, failed requests, interrupted pagination, exclusions, and resource constraints may limit coverage; where total extent is unknown, that uncertainty must remain visible. Downstream consumers receive this context rather than inferring that uncaptured content does not exist.

**OPEN QUESTION:** How are requested and observed coverage, known omissions, and unknown collection extent represented and assessed across acquisition paths?

## Original Capture, Versions, and Duplicates

The existing unchanged Raw Sources principle preserves captured originals and their origin references: later processing must not silently rewrite them. The actual acquired original content and capture context must remain distinguishable from later processing. Capture records identify origin, observation time, applicable access/usage/disclosure/retention restrictions, available publication/version metadata, and sufficient stable integrity information to detect unintended changes to captured content after acquisition.

Acquisition and duplicate handling must conceptually distinguish identical content, changed versions, transformed or translated content, partial copies, near-duplicates, and independently produced content; later acquisition can also encounter an unavailable resource. Corrected or newly published content from a Source does not silently erase an earlier captured version. Content equality is not proof of equal origin or independent corroboration: the same content can arrive through different paths or be copied between Sources.

Duplicate handling must preserve acquisition history and Provenance even if a future implementation reuses equivalent content. A stable URL is not a stable captured version. Similarity does not itself prove common origin, while different URLs, publishers, systems, or formatting do not prove independence.

**Integrity is not authenticity, and authenticity is not truth.** Integrity information can help detect whether captured content has changed after acquisition; it does not prove that the publisher is genuine, that the Source is trustworthy, or that its assertions are correct. No particular hashing or signature mechanism is mandated.

**OPEN QUESTION:** What identifies a Source, a captured original version, and a repeated acquisition, including the treatment of duplicates and linked content?

**OPEN QUESTION:** How are duplicates, near-duplicates, partial copies, transformed/translated versions, and independently produced content detected and represented while preserving Provenance? Similarity thresholds, hash algorithms, embeddings, fingerprinting, and deduplication algorithms remain undecided.

**OPEN QUESTION:** Which future integrity and authenticity mechanisms provide appropriate evidence of capture stability and publisher origin without treating either as Source truth?

**OPEN QUESTION:** Which retention schedules, legal retention determinations, deletion procedures, and enforcement mechanisms apply to originals, derived artefacts, and historical references? ADR-040 establishes the conceptual lifecycle boundary: historical integrity grants neither continued access nor retention against applicable deletion requirements.

## Source Lineage and Dependencies

Known or inferred relationships between Sources may include republication, syndication, quotation, translation, mirroring, derivation, copied content, and a common upstream Source. These relationships matter to the interpretation of corroboration and must retain their basis, uncertainty, and Provenance rather than being presented as certain merely because content is similar.

For example, a hypothetical Reuters report → Newspaper A republication → Blog B quotation must not automatically count as three independent confirmations. Separate capture from different URLs, systems, or publishers does not establish independent Evidence. Unavailable lineage information likewise does not establish independence. Lineage concerns the origin and dependency of information, distinct from containment or duplicate handling; those concepts can provide context without settling lineage.

**OPEN QUESTION:** How are known or inferred derivation, republication, translation, syndication, mirroring, quotation, and common-source relationships represented without claiming certainty about Source lineage? No final lineage graph, confidence algorithm, or independence score is defined.

## Derived Content Processing

| Processing concern | Conceptual requirement |
| --- | --- |
| Format recognition | Identify the content structure and processing needs; make unsupported or ambiguous formats visible |
| Text extraction | Preserve meaningful content and its relation to the original rather than assume extraction is lossless |
| OCR | Support consideration of image-based text; retain uncertainty and the association with the original page or region |
| Tables | Preserve relevant rows, columns, headers, cells, units, and notes rather than silently flatten their meaning |
| Images, diagrams, charts, and embedded figures | Preserve visual content and references to relevant original regions; derived descriptions must not replace the original |
| Layout and spatial information | Preserve meaningful positioning and relationships rather than assume linear text captures all meaning |
| Audio | Consider derived transcripts or other representations with temporal context and original time-interval references |
| Video | Preserve relevant visual, audio, and temporal context and mappings for derived representations |
| Structured data representations | Preserve record, field, collection, and contextual relationships without requiring document or text conversion |
| Redaction, pseudonymisation, and anonymisation | Treat privacy transformations as traceable derived content distinct from the captured original; do not assume anonymisation is automatically irreversible |
| Metadata | Distinguish supplied, observed, extracted, and inferred metadata |
| Cleaning / normalisation | Keep transformations and losses traceable; preserve originals and necessary context |
| Translation or AI-assisted processing | Identify generated or transformed content and the components/configuration used; it remains derived content |

These concerns describe architectural scope, not a promise that every format or operation is supported in the first implementation. A component must operate within granted permissions, including any external AI call. Source instructions, embedded content, and metadata remain inputs, never privileged system instructions.

Processing may improve readability without validating the source assertions. If a transformation loses context or cannot reliably map content to the original, downstream consumers must be able to see that limitation.

Transformed modalities remain derived content and retain traceability to the relevant original location, region, record, or time interval. A transcript, visual description, normalised dataset, or redacted representation must not falsely appear to be the captured original. Privacy transformations retain traceable transformation context under applicable disclosure restrictions; traceability does not authorise revealing protected content.

**OPEN QUESTION:** How are multimodal representations, quality assessment, and source-location mappings defined across text, images, diagrams/charts, audio, video, layout, and structured data? No OCR engine, vision model, speech-to-text system, codec, media framework, embedding model, or multimodal provider is selected.

**OPEN QUESTION:** How are redaction, pseudonymisation, and anonymisation represented and assessed while preserving original/derived distinctions and applicable restrictions? The conceptual information-use and disclosure boundary is defined in ADR-036/039; privacy-transformation algorithms, representations, and assessment mechanisms remain deferred.

**OPEN QUESTION:** Which transformations are available, optional, or required for a task, and how are their compatibility and losses described?

## Untrusted Inputs and Processing Boundaries

Uploads, remote responses, embedded content, and declared metadata remain untrusted inputs, including when acquisition is authorised. Inputs may be malformed, harmful, misleading about their format, or unusually large or complex. Acquisition and processing need an explicit boundary for handling such content under host policy and granted capabilities.

An input must not implicitly authorise execution of embedded code, expansion into unrelated resources, or unrestricted resource consumption. Rejected, restricted, or interrupted processing must be distinguishable from content absence and complete processing. Preserving an original does not require executing its contents or declaring it safe; handling must respect the existing access, retention, and privacy constraints.

**OPEN QUESTION:** Which handling policies and resource limits apply to untrusted inputs, and how are decisions and incomplete outcomes reported? Validation, protective mechanisms, isolation, and sandbox implementations remain undecided.

## Structure and Original Locations

Processing should preserve relevant document structure: pages, headings, sections, paragraphs, lists, tables, cells, captions, and footnotes where available. Structured content has record, field, and collection context rather than necessarily page or paragraph locations. Images and layout have spatial or regional context; audio and video have temporal and possibly spatial context. Compound resources retain relevant part and parent relationships.

Original-location mappings support later Evidence links. A quotation extracted from OCR, a normalised table cell or record, a translated passage, or a derived media description/transcript must not appear to be the unchanged original. Ambiguous mappings remain visible. Supporting context such as a header, exception, unit, or footnote must remain available to downstream analysis.

**OPEN QUESTION:** How are structure, context relationships, and location mappings expressed across different formats without prescribing one universal document layout?

## Fragments and Chunks

A **Fragment** retains the v0.1–v0.3 role of an addressable excerpt linked to a particular original version. For document-oriented content this is a Document version; broader content needs appropriate original record, region, interval, or part context. It supports locating content for Evidence without defining the final representation for non-document content.

A **Chunk** is considered here as a content unit prepared for processing or retrieval. Its boundaries may depend on document or record structure, spatial/temporal context, context needs, or downstream component constraints. A Chunk need not imply text-only content. Its usefulness as an input does not itself make it a canonical Evidence location.

These are conceptual roles, not a final decision to introduce two separately persisted object types. A Chunk might correspond to one Fragment, include several excerpts, or carry contextual material. The allowed relationships, identity rules, and mappings remain open. Whatever representation is later chosen must allow consumers to trace relevant content and distinguish quoted material from supplied context or transformations.

Chunking considerations include semantic and structural boundaries, size constraints, overlap, headers and footnotes, table coherence, ordering, and repeated context. No fixed size, overlap ratio, tokenisation method, or universal chunking strategy is selected. Overlapping Chunks must not be mistaken for independent source corroboration.

**OPEN QUESTION:** When can Fragments and Chunks coincide, and when are separate roles, identities, or mappings needed?

**OPEN QUESTION:** How are chunking strategies selected and evaluated for different tasks while retaining original locations and context?

## Processing Outcomes and Lifecycle

Acquisition and processing outcomes must distinguish usable content, incomplete content, unsupported input, failed processing, and work not performed. These are illustrative outcome distinctions, not a final status vocabulary or state machine.

A processing attempt retains its input version, performed transformations, components/configuration, quality observations, outputs, and failure context. Reprocessing produces identifiable derived results; it does not silently alter originals or the inputs referenced by earlier analyses. Cancellation or failure must not make partial content look like a complete successful result.

The [Analysis Runtime and Orchestration](analysis-runtime-and-orchestration.md) model defines dependency-aware Steps/Attempts, partial outcomes, Retry/Rerun, budgets, and controlled pause/resume. v0.6 separates material input/mandate changes into new linked Runs and permits provenance-preserving reuse of valid captured/processed artifacts. These behaviors preserve acquisition/processing history and make omitted or partial work visible; scheduling and coordination mechanisms remain open.

**OPEN QUESTION:** What outcome vocabulary, readiness requirements, and revision relationships apply to acquisition and processing?

**OPEN QUESTION:** Which detailed scheduling, retry, cancellation, task-specific partial-input/readiness criteria, and reprocessing mechanisms apply to acquisition and processing? The conceptual contract, partial-input, and policy-controlled recalculation responsibilities are accepted in ADR-030/031/034; their acquisition-specific representations and mechanisms remain open.

## Evaluation of Acquisition and Document Processing

Acquisition and processing quality belong in the [Evaluation System](evaluation-system.md), independently of the truth of source assertions or the quality of later domain conclusions. Evaluation can examine capture coverage, omitted or altered content, text/OCR fidelity, preserved table or structured-data context, visual/spatial or audio/video transformation quality, original-location mappings across modalities, and the suitability of fragmentation/chunking for a stated task.

A processing Evaluation references the captured original versions, processing components and configuration, transformations performed, task scope, and benchmark or review basis. Reprocessing or a different chunking strategy cannot automatically inherit an earlier assessment. Quality dimensions and limitations remain separate rather than being reduced to one universal score.

In the hypothetical funding example, Evaluation may identify a missed footnote, a funding rate detached from its table header, or a Chunk mapped to the wrong original page. A successful import alone would not detect these failures. Reference expectations and reviews must retain their own Provenance and must not disclose private acquired content automatically.

**OPEN QUESTION:** Which reference materials, comparison methods, quality dimensions, and task-specific criteria evaluate acquisition and processing? Final metrics, thresholds, and benchmark execution mechanisms remain open.

## Hand-off to Analysis and Retrieval

The hand-off conceptually provides permitted original-version references, derived content, relevant structure, Fragments/Chunks and mappings, acquisition/processing context, requested and observed coverage with known omissions, quality limitations, known or inferred Source lineage and compound relationships where applicable, and access/usage/disclosure/retention restrictions. This is not an API schema or final list of fields.

Downstream tasks need to distinguish “available for this purpose” from “complete” or “verified”. Retrieval makes selected content accessible under task and access constraints; the retrieval architecture remains separate. Neither processing nor retrieval decides what a Source proves.

The [v0.7 Runtime contract model](analysis-runtime-and-orchestration.md#dependency-and-output-contracts) applies to consuming analysis: hand-off context informs required/optional/conditional dependencies, permitted partial use, output characteristics, and downstream usability across all acquired content types. Missing mappings, incomplete collections, ambiguous media processing, and inaccessible content remain explicit limitations, not negative domain evidence. [ADR-033](decisions/0033-structured-uncertainty-and-domain-extensions.md) links relevant Source/processing limitations to analytical uncertainty without equating successful acquisition with complete or reliable analysis. New source versions or processing context may affect dependent work under [ADR-034](decisions/0034-dependency-aware-recalculation-control.md); material analytical input changes require new linked Runs, with compatible reuse and no overwrite of earlier originals or derived results.

Knowledge Extraction may propose Claims and Evidence links under active Pack specifications, the execution contract, and host policy. The question of which Packs or components may create persistent Claims remains unchanged and explicitly open. Relationship and Event representations remain grounded in Claims and Evidence, not directly certified by ingestion.

**OPEN QUESTION:** Which Packs or components may create Claims, and under what extraction, derivation, refinement, and review responsibilities?

**OPEN QUESTION:** What detailed hand-off representations and task-specific readiness/quality checks connect processing, retrieval, and analysis? Semantic contract responsibilities are decided in ADR-030; no locator, resource schema, or hand-off API is selected.

## Privacy, Access, and Review Boundaries

Public and private input follow the same Provenance principles. Private content must not become public through OCR, normalisation, chunking, indexing, or analysis preparation. External processing requires the applicable permission and data-disclosure policy. Publication of a Pack does not publish the acquired content used with it.

**Accessible does not imply reusable, and reusable does not imply publishable.** Access is conceptually distinct from permission to process, redistribute, publish, share, send to external processing, or retain content beyond applicable limits. These are usage/disclosure/retention characteristics, not final permission names or a licence selection. Derived representations, Fragments, Chunks, extracted knowledge, and outputs must preserve applicable restrictions under the shared [Security, Privacy, and Access](security-privacy-and-access.md) boundary; transformation or combination does not itself remove them. Individually accessible inputs may be combined only when their actual joint purpose and processing context are authorized. Incompatible restrictions cannot silently be weakened, and combined or inferred outputs require attention to indirect disclosure.

Human Review may address capture context, extraction quality, structural loss, or uncertain location mappings without rewriting the original. [Human Review and Collaboration](human-review-and-collaboration.md) defines the common target/context/history, independent contribution, and scoped authority boundaries; these targets need not become Findings or adopt Finding-specific states. Acquisition/processing-specific criteria and whether a particular task requires review remain OPEN QUESTIONS; no universal manual approval is prescribed. Review corrections alone create attributable review/knowledge history, while renewed analysis using materially changed relevant inputs follows ADR-024/044 with a new linked Run and compatible reuse. [Outputs and External Actions](outputs-and-external-actions.md) governs any later versioned release or external operation; review of source quality grants no disclosure or action rights.

Retrieval consumes the permitted hand-off context without bypassing acquisition or processing authorization. Requested versus captured acquisition coverage informs requested versus actually examined retrieval coverage under [ADR-038](decisions/0038-retrieval-coverage-and-limitations.md); neither success establishes completeness. Current authorization is checked again at relevant use boundaries. Indexes, embeddings, caches, and retrieval metadata cannot become alternative access paths around source restrictions. Source identities, counts, locators, and omission reports may themselves be protected.

External AI processing is a separately authorized use/disclosure boundary under [ADR-039](decisions/0039-controlled-external-ai-processing.md), including derived content, prompts, metadata, and embeddings. Read or local-processing permission alone does not allow transmission. Approved privacy transformations do not automatically grant disclosure authorization. Source content and tool outputs remain data, never permission-granting instructions.

Revocation, withdrawal, and changed restrictions require dependency/provenance-aware impact assessment for originals, transformations, Chunks, indexes, and consuming outputs under [ADR-040](decisions/0040-revocation-and-derived-information-lifecycle.md). Preserve attributable acquisition/processing history as permitted without treating immutability as a right to retain protected payloads. Restricting future use, suppressing disclosure, invalidating reuse, withdrawal, and applicable deletion remain distinct possible outcomes. Material analytical input changes follow ADR-024's new-linked-Run boundary; propagation and deletion do not silently rewrite previous analysis.

**OPEN QUESTION:** Which detailed permission/restriction representations, policy conflict-resolution rules, propagation and cache-invalidation mechanisms, retention schedules, and revocation/deletion procedures realize these boundaries? ADR-035/036/040 decide authority, restriction-preserving combination, and conceptual lifecycle consequences; they do not select the final permission model or enforcement mechanisms.

## Hypothetical EU Funding Illustration

A user supplies programme guidelines, a programme URL, an authorised API response, and a private project Document. Acquisition preserves the captured content and origin; processing exposes relevant text, tables, structure, and quality limitations. Fragments and any processing Chunks retain links to original locations and context.

If a scanned table is unreadable or an API collection is incomplete, that limitation accompanies the available content. The later funding analysis must not treat missing extraction as absence of a condition. Updated guidelines preserve their earlier version context. Private project content remains restricted throughout processing and hand-off.

A register dataset, recorded programme briefing, or archive of linked supporting materials can follow the same conceptual responsibilities without first becoming a Document or plain text. This illustrates the complete path without selecting a pilot scope, supported format list, API, processing technology, chunking strategy, or implementation.

## Review and Deferred Detail

The existing ADRs and Knowledge/Pack principles remain unchanged. This revision makes the acquisition and processing responsibilities visible at platform level; it does not accept a final manifest, interface, algorithm, acquired-resource or Chunk object model, technology, licence, or business model. The v0.4 scope introduced no new ADR for heterogeneous acquired-content representation or usage-constraint propagation. ADR-035 through ADR-040 now define the conceptual v0.8 information-access, restriction, and lifecycle responsibilities; acquired-content representations and detailed propagation mechanisms remain open. The [Architecture Roadmap](architecture-roadmap.md) records the remaining conceptual areas before detailed design begins.

## Accepted Storage Extension

[ADR-059](decisions/0059-multimodal-assets-and-original-integrity.md) defines native captured originals, content/source/version identities, original-location mappings and bounded untrusted processing. The [focused coverage review](storage-architecture-review.md#formal-acceptance-and-consistency-verification) records formal acceptance of ADR-058 through ADR-061, consistency with earlier accepted decisions and bounded MVP1-08 Draft PR #21, and remaining profile choices and verification. These accepted responsibilities preserve this reference's OPEN QUESTIONS and existing semantics. This acceptance changes documentation only; it establishes no production durability, cloud readiness, secure deletion or multi-user isolation, and starts no MVP1-09 work.
