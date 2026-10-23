# ADR-059: Multimodal Assets and Original Integrity

Status: Accepted

Decision context: Focused storage extension. Owner acceptance is recorded below.

Acceptance reference: Explicit project-owner approval on 23 October 2026 (Europe/Berlin) of these decisions as documented in merged PR #20, following [consistency verification](../storage-architecture-review.md#formal-acceptance-and-consistency-verification). Acceptance records architectural responsibilities; it does not establish implementation or production readiness.

Historical relationship: Preserves the heterogeneous captured-original and original-location model already described in Source Ingestion, Knowledge and Provenance, and ADR-016/027/035/036/037/039/040. Defines identity and safe-processing obligations; it does not newly decide that all inputs are Documents or change Claim/Evidence semantics.

## Context

Exact captured bytes must remain distinguishable from OCR, transcripts, transformed datasets or AI descriptions. Matching bytes do not imply the same Source, independent corroboration or permission. File handling also crosses a resource and execution boundary before any analytical admission.

## Decision

### Identity, integrity and lineage

- Keep content identity, Source identity, captured-version identity and acquisition-event identity distinct. A stable content identity denotes the exact captured bytes with algorithm/version-qualified digest and length plus collision handling. Select the algorithm and ID encoding later; a mutable URL, display name or physical path is insufficient.
- A Source/captured-version reference retains origin, capture event/time, declared publication/version and authenticity limitations. Two captures of identical bytes can share content identity while retaining separate origin, restrictions and capture history. Changed bytes create a new captured version; normalization never occurs before identifying the original capture.
- Verify byte length and integrity before committed publication and on retrieval/transfer or scheduled checks as the approved risk profile requires. Record failed or unavailable verification; corrupt or truncated bytes cannot silently satisfy a valid-original reference. Preserve the fact of capture and its limitations rather than inventing a complete original after an interrupted acquisition.
- A digest verifies consistency with a capture, not publisher authenticity or factual truth. Protect hashes and equality/existence queries as metadata under [ADR-060](0060-workspace-and-tenant-isolation.md); content addressing grants no access or cross-workspace deduplication right.
- Original bytes are immutable while retained. Corrections, redaction, transcription, resampling, conversion and reprocessing create separately attributed representations. Permitted deletion under ADR-040 and [ADR-061](0061-persistence-backup-and-deletion-lifecycle.md) remains applicable; immutability is not indefinite retention.

### Native modalities and evidence locations

No universal Document type or mandatory text conversion is introduced. Use modality-appropriate representations and version-bound locations:

| Input | Original location context and derived limitations |
| --- | --- |
| Documents | Original version, page/paragraph/region/table-cell or exact byte context as appropriate; OCR/layout extraction may lose ordering, headers or footnotes |
| Images | Original version, dimensions/orientation and region coordinate basis; crops, resized pixels and generated descriptions retain mappings and uncertainty |
| Audio | Original version, stream/channel and interval/time basis; transcripts retain alignment, speaker uncertainty and omissions |
| Video | Original version, stream, time interval/frame basis and synchronization context; extracted frames/audio are derived representations |
| Structured datasets / records | Original snapshot, record identity or ordinal, field and relevant schema/unit/context; query results or normalized rows retain selection and transformation history |
| Composite resources | Original container and member/part identity plus containment/membership/attachment lineage; extracted bytes retain both parent context and their own integrity information |

These examples set responsibilities, not supported formats or a universal locator schema. A record key can be ambiguous or change; a time interval can depend on a codec or timebase. A locator must identify the relevant captured version and enough context to interpret the location. An original container and an extracted member are not interchangeable originals; do not reconstruct a subset and label it the unchanged publisher resource.

Derived representations identify actual inputs and versions, producer/component/model where applicable, configuration, transformations, original-location mappings, known losses and coverage. Evidence cites appropriate captured original context, using a derived view with explicit mapping limits where necessary. A Chunk ID, transcript offset or embedding match alone cannot pretend to be an exact original location. Missing or uncertain mappings constrain consumer usability under ADR-030/033/038; integrity checks do not establish semantic support. This does not settle Fragment/Chunk identity or general Claim-writing authority.

### Bounded untrusted processing

Acquisition authorization does not make content or its metadata trusted. Before processing, identify actual format/capability and validate a supported bounded profile; unsupported or ambiguous input has an explicit outcome. Treat filenames, media metadata, schemas, embedded instructions, manifests and links as data.

- Do not execute embedded code/macros, auto-load plugins, follow resource links, load external entities/schemas or grant network/filesystem access from source declarations. Any needed external acquisition is separately authorized, scoped and accounted for.
- Confine processing to Host-authorized inputs and scratch space. Prevent traversal, absolute-path writes, symlink/hardlink escapes and unsafe archive extraction. Preserve compound context; parent access does not grant every part.
- Bound input and expanded bytes, nesting/depth, archive members, image dimensions/pixels, frames/duration, records/elements, decoded buffers, output size, scratch storage, memory, CPU, wall time and concurrency as applicable. Check expansion costs before large allocations; compressed size alone is insufficient. Numeric limits are profile decisions, not new platform-wide constants.
- Isolate risky parsers/codecs and contain their privileges according to the threat model. A cooperative timeout or module digest alone is not hostile-file isolation. Bound subprocess termination and cleanup, including abandoned scratch data and interrupted uploads, under lifecycle policy.
- Admit only validated outputs at trusted boundaries; parser success does not bypass independent Core admission, current use checks or permitted output contracts. Attribute rejected/partial/interrupted processing without logging raw parser payloads or protected paths.

## Rationale

Stable original references preserve evidence across representations. Explicit processing bounds prevent native modalities and containers from implying unlimited work or ambient authority.

## Consequences

### Positive

Native multimodal analysis can retain original integrity and qualified evidence locations without a document wrapper. Capture equality remains separate from origin, trust and authorization.

### Trade-offs

Mappings can be lossy, unsupported formats remain unavailable, and safe limits can prevent complete processing. Keeping originals and derived representations increases storage and lifecycle obligations.

## Non-Decisions and Verification Boundary

- **OPEN QUESTION:** Digest/ID algorithms, locator conventions and minimum metadata per initially supported modality; authenticity evidence, mapping-quality acceptance and first supported input profiles.
- **OPEN QUESTION:** Parser/codec selection, isolation mechanism and exact per-profile limits. Later adversarial tests must cover expansion bombs, malformed files, traversal, remote resolution, timeout/memory exhaustion, cleanup and mapping fidelity.
- No OCR, transcription, vision model, media stack, universal resource schema, storage engine or executable importer is selected or implemented. Existing MVP1-07's fixed XML profile does not establish safety for arbitrary uploads.

## Related Architecture

- [Source Ingestion and Document Processing](../source-ingestion-and-document-processing.md)
- [Knowledge Architecture](../knowledge-architecture.md)
- [Provenance and Evidence](../provenance-evidence.md)
- [ADR-016: Mandatory provenance core](0016-mandatory-provenance-core.md)
- [ADR-030: Dependency and Output Contracts](0030-dependency-and-output-contracts.md)
- [ADR-038: Retrieval Coverage and Limitations](0038-retrieval-coverage-and-limitations.md)
- [ADR-058: Storage Architecture and Portability](0058-storage-architecture-and-portability.md)
- [Coverage review and owner decisions](../storage-architecture-review.md)
