# ADR-058: Storage Architecture and Portability

Status: Proposed — awaiting owner approval

Decision context: Focused storage, multimodal and deployment extension, reviewed against `main` at `f2a33067bc2a67b5a3ee86542d739eb9c40e78ae`. No owner acceptance is recorded.

Historical relationship: Proposes persistence responsibilities beneath ADR-016/024/027/029/034/035/037/040/045/046/055/057. Their conceptual decisions remain accepted and unchanged. Deployment and Storage Independence is consolidated here; no separate ADR-062 is needed for the same portability boundary.

## Context

The existing architecture distinguishes information roles and permits independent offline operation, but leaves persistence and migration contracts open. A provider path or one universal object model would couple analytical identity to infrastructure. Separating responsibilities must not create a universal storage framework or a service per role.

## Proposed Decision

### Logical responsibilities

Persist information according to these roles, independently of physical placement:

| Role | Responsibility and authority |
| --- | --- |
| Captured originals | Retain exact acquired bytes, stable logical references, capture/version context and integrity information; transformations never replace them |
| Metadata and Provenance | Describe identities, versions, containment, original locations, restrictions, dependencies, actual producing/consuming context and lifecycle/commit state; retain mandatory accountability as permitted |
| Derived representations | Keep OCR, transcripts, thumbnails, translations, normalized records and similar transformations separately identified with inputs, versions, losses and original mappings |
| Analytical artifacts | Preserve Claims/Evidence, Findings/Interpretations, Run/Step/Attempt history, reviews and output/release versions with their distinct semantics and authority |
| Indexes and caches | Accelerate permitted selection or reuse; never become the sole authoritative copy of required originals, analytical history, restrictions or Provenance |

These are logical roles, not five databases, new universal Core types, or permission grants. Metadata may itself be a protected stored object. Derived or analytical artifacts are not disposable merely because they were computed; reconstruction may be costly, impossible or unauthorized. Index/cache rebuilds use only currently retained, authorized inputs and expose any coverage gap.

### Storage contract and ownership

Define the smallest contract needed by an approved increment: resolve a logical version reference; write/verify an object; publish a consistent committed reference set; read under current authorization; inspect permitted integrity/availability; apply authorized lifecycle actions; and export/import permitted versioned information. These are behavioral obligations, not an API, adapter hierarchy or mandatory generic subsystem.

- Ingestion owns capture context; processing owns transformation lineage and mapping quality; Core retains its existing admission/information-model responsibility. A storage write never admits a Claim or verifies semantic support.
- Runtime owns execution, contracts, reuse validity and resource policy; Host-authorized policy owns grants. Storage access must enforce the supplied trusted scope and current authority rather than infer either from paths or content.
- Persistence owns durable object/reference consistency under [ADR-061](0061-persistence-backup-and-deletion-lifecycle.md). Retrieval owns index selection and honest coverage, including rebuilding/refreshing from authorized committed information. Operations owns backup, restore and migration execution under current policy.
- Logical references must survive a move between physical backends. Paths, bucket keys, database row locations and provider URLs are implementation locators, never sufficient identity or access authority. Backend errors must have permitted, attributable outcomes; unavailable or corrupt data must not become an empty successful result.
- The contract must make consistency, durability and unsupported operations explicit. A backend unable to satisfy required behavior cannot silently weaken the contract. Read-only or limited operation may be exposed honestly under an approved profile.

### Export, migration and authorized re-import

An authorized investigation export identifies its scope and consistent snapshot/commit boundary. A versioned manifest conceptually inventories included objects and integrity values, logical identities/versions, containment and original locators, producing/dependency/Run links, permitted policy context, review/release history, and explicit omissions or unavailable/restricted/deleted dependencies. Preserve native originals and modality context; an export is not obligatorily a text report or complete backup. The exact format remains open.

Export authorization is distinct from read, backup and analysis permission under ADR-046. Assess the actual recipient, purpose and destination, including metadata, inference and hash disclosure. Do not export credentials, keys, executable activation, live grants or unrestricted policy payloads. Permissible historical authorization context describes past execution; it is never an imported grant. Selective or redacted exports disclose limitations only as permitted and must not claim complete reconstruction.

Re-import treats bytes, paths, manifests, IDs, policy assertions and included code as untrusted. The destination authorizes the import and each intended use, verifies content/reference consistency within resource limits, reconciles identity collisions and records import lineage without overwriting existing history. Preserve original logical identities with an explicit origin namespace or traceable mapping when necessary; never silently merge equal IDs or identical bytes. Missing dependencies remain explicit. Imported terminal Runs remain historical records, not execution requests; no automatic Pack activation, replay, Evaluation inheritance or resurrection of locally deleted/revoked material. Subsequent materially changed analysis uses a new linked Run.

A migration validates an inventory, object integrity, references, restrictions and supported format versions before cutover; interrupted migration leaves the prior committed state usable or a clearly restricted recovery state. Back up and test recovery before destructive cutover, subject to retention permission. Old copies remain accounted for until authorized cleanup/expiry is verified. Simultaneous authoritative writers and merge/synchronization are outside this proposal.

### Deployment independence

ADR-055 already accepts offline/self-hosted independence. This proposal applies that decision to persistence: required local data, metadata, policy context and recovery material must be usable without a required external object service, database service, account, registry or cloud control plane. Missing remote authorization knowledge remains a limitation, not permanent permission.

The same logical contracts may later be satisfied by local filesystem/database choices or hosted infrastructure such as Hetzner. Neither Hetzner nor S3 semantics enter domain identities or analytical contracts. Deployment selects physical storage, credentials, transport security, encryption/key custody, process isolation, backup media and durability configuration, with evidence that the profile meets the approved contract. Moving providers may require conversion and downtime; portability is not a promise of automatic live migration or equal performance.

## Rationale

Separate information authority from placement while keeping implementations small. Native-content exports and stable references make an investigation transferable without importing permissions or erasing its evidentiary limits.

## Consequences

### Positive

Local and future hosted profiles can share analytical semantics. Storage replacement need not change Evidence identity; secondary stores cannot quietly become alternative authorities.

### Trade-offs

Consistent inventories, identity reconciliation and full lineage cost space and operational work. Restricted exports can be intentionally incomplete. A portable contract does not eliminate backend-specific failure modes or the need to test each deployment.

## Non-Decisions and Verification Boundary

- **OPEN QUESTION:** Bounded contract/version and export format, identity namespace/collision policy, compatibility/migration procedure and first deployment profile; see owner decisions in the [coverage review](../storage-architecture-review.md#prioritized-unresolved-issues-and-owner-decisions).
- No SQLite, PostgreSQL, S3, filesystem layout, cloud provider, graph/vector store, distributed database, service mesh or Kubernetes is mandated. No universal storage framework or adapter implementation is authorized.
- Logical portability, identity preservation and authorization are proposed guarantees. Offline startup, restore, migration/cutover and round-trip import need later implementation and profile-specific tests; this document establishes none of them empirically.

## Related Architecture

- [Source Ingestion and Document Processing](../source-ingestion-and-document-processing.md)
- [Knowledge Architecture](../knowledge-architecture.md)
- [Provenance and Evidence](../provenance-evidence.md)
- [Retrieval and Information Access](../retrieval-and-information-access.md)
- [Security, Privacy, and Access](../security-privacy-and-access.md)
- [Operations and Diagnostics](../operations-and-diagnostics.md)
- [ADR index and accepted decision mappings](README.md)
- [ADR-055: Independent Self-Hosted and Offline Operation](0055-independent-self-hosted-and-offline-operation.md)
- [ADR-059: Multimodal Assets and Original Integrity](0059-multimodal-assets-and-original-integrity.md)
- [ADR-060: Workspace and Tenant Isolation](0060-workspace-and-tenant-isolation.md)
