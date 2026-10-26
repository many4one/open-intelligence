# ADR-063: Configurable Public Data Access

Status: Accepted

Decision context: Target architecture extension, owner decisions **N2=A**, **F1=A**, **F2=A** and **F3=A**.

Acceptance reference: Project-owner approval on 26 October 2026 (Europe/Berlin) for documentation, after two architecture review rounds. See the [target architecture overview](../target-architecture.md). This is a long-term architecture goal; it authorizes no implementation, service or infrastructure.

Historical relationship: Applies [ADR-035](0035-host-controlled-access-and-pack-restrictions.md), [ADR-037](0037-composable-retrieval-capabilities.md), [ADR-038](0038-retrieval-coverage-and-limitations.md), [ADR-039](0039-controlled-external-ai-processing.md), [ADR-055](0055-independent-self-hosted-and-offline-operation.md), [ADR-058](0058-storage-architecture-and-portability.md) and [ADR-059](0059-multimodal-assets-and-original-integrity.md) to the ways public data is obtained. No earlier decision is superseded.

## Context

Public data can be fetched from the original sources, distributed as prepared packages, or queried from a shared service. Each way differs in currency, reproducibility, offline use, cost and in what it reveals about research interests. Some installations must work without any public data access.

## Decision

### Access modes

Open Intelligence supports, as a long-term goal, four modes of public data access. They can be combined.

| Mode | Description | Boundary |
| --- | --- | --- |
| A. Shared public online service | An optional Open Intelligence service may provide a source catalogue, public originals, supported assertions and search | Needs no private tenant data. Queries can reveal confidential research interests, so sending them is an information-use decision that the Host and the workspace may forbid |
| B. Locally imported public data packages | Public data is acquired, checked and versioned centrally and distributed as packages | Packages are organized by source and period or by larger subject collections, never by customer request or investigated entity. They carry Provenance, data versions, integrity evidence, licence/terms and revocation information. Offline use remains possible |
| C. Direct source access | The installation queries SEC, GLEIF, EU registers and other sources through its own connectors | All rules on integrity, source restrictions, retrieval records and storage of evidential originals apply |
| D. Fully private operation | Online service, package import and direct external source access are disabled | Research, and AI processing where configured, works with local or private documents only and without unauthorized network connections |

### Common requirements

- All modes are used through one retrieval boundary of the engine (ADR-037). None of them grants permissions.
- The Host or authorized operator sets the maximum permitted sources, network access and external AI use. A workspace may narrow these further, for example: no public online queries, local packages only, no external AI models, no outbound connections, restricted sources or purposes. Neither a workspace nor an Intelligence Pack can lift an operator restriction (ADR-035). A self-declared workspace or tenant identifier is no proof of authorization (ADR-060).
- The actually used source, its currency, version, restrictions and coverage remain visible (ADR-038). A fallback from current online data to an older local copy must never happen silently.
- Revocation information in packages is applied before content is served (ADR-040, ADR-061). Copies outside the operator's control remain an explicit limitation.
- Redistribution through packages or a service requires the rights to do so for each source. Licences, terms of use and personal data are binding requirements; a legal review before external distribution is not implied to be done.

### Evidential originals

- Online search may return transient hits. Results used as verifiable evidence require the captured original, or a uniquely verifiable, durably reachable and versioned source state.
- As applicable, record SHA-256 and integrity evidence, the exact source version, capture time, original provider and URL, the original location and the processing Provenance (ADR-016, ADR-059).
- If reliable capture is not possible, the result must not be presented as fully reproducible original evidence.
- This refines the existing integrity and Provenance rules; it does not replace them.

### Priority

- The shared online service is an optional operating mode, not a prerequisite for local, self-hosted or fully private operation (ADR-055).
- Priority remains: reliable acquisition and storage of originals; traceable, evidence-based research; safe separation of public and private data; composable Packs and Evaluation; further operating modes, packages and services only as actually needed.
- No multi-tenant cloud platform, public API service or full synchronization infrastructure is built now.

## Rationale

Several access modes let installations balance currency, privacy, offline use and cost. One retrieval boundary with operator maximums and workspace narrowing keeps that flexibility from weakening authorization, evidence or interest protection.

## Consequences

### Positive

The same architecture serves local, hybrid, fully private and later hosted operation. Users can see which data basis a result rests on.

### Trade-offs

Package cutting protects interests but costs storage. Each mode needs its own coverage and freshness reporting. Distribution rights must be checked per source.

## Non-Decisions

- **OPEN QUESTION:** HTTP API and contracts, package formats, signatures, deltas and synchronization, hosting, interest-protection mechanisms for the online service, legal review outcomes.
- No provider, database, search technology or network service is selected or authorized.

## Related Architecture

- [ADR-037: Composable Retrieval Capabilities](0037-composable-retrieval-capabilities.md)
- [ADR-038: Retrieval Coverage and Limitations](0038-retrieval-coverage-and-limitations.md)
- [ADR-055: Independent Self-Hosted and Offline Operation](0055-independent-self-hosted-and-offline-operation.md)
- [ADR-058: Storage Architecture and Portability](0058-storage-architecture-and-portability.md)
- [ADR-059: Multimodal Assets and Original Integrity](0059-multimodal-assets-and-original-integrity.md)
- [Target architecture overview](../target-architecture.md)
