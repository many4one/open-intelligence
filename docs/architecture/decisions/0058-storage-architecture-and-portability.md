# ADR-058: Storage Architecture and Portability

Status: Accepted

Decision context: Focused storage, multimodal and deployment extension, reviewed against `main` at `f2a33067bc2a67b5a3ee86542d739eb9c40e78ae`. Owner acceptance is recorded below.

Acceptance reference: Explicit project-owner approval on 23 October 2026 (Europe/Berlin) of these decisions as documented in merged PR #20, following [consistency verification](../storage-architecture-review.md#formal-acceptance-and-consistency-verification). Acceptance records architectural responsibilities; it does not establish implementation or production readiness.

Historical relationship: Defines persistence responsibilities beneath ADR-016/024/027/029/034/035/037/040/045/046/055/057. Their conceptual decisions remain accepted and unchanged. Deployment and Storage Independence is consolidated here; no separate ADR-062 is needed for the same portability boundary.

## Context

The existing architecture distinguishes information roles and permits independent offline operation, but leaves persistence and migration contracts open. A provider path or one universal object model would couple analytical identity to infrastructure. Separating responsibilities must not create a universal storage framework or a service per role.

## Decision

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

### Historical interpretability

Retained analytical results and their permitted descriptive context must remain understandable to authorized readers when the producing Intelligence Pack version is no longer installed, a model is unavailable or the application has changed. Preserve meaningful result/representation definitions, producer identity, actual Pack/component/model versions and relevant configuration, Evidence/input references, reasoning or method context, limitations and recorded execution, authority and review decisions under ADR-016. Opaque IDs or fingerprints alone are insufficient. Supported reading/export or documented format migration must preserve that meaning and original attribution without requiring the original executable Pack or application version.

Historical interpretability explains what a retained result means, how it was produced and what can still be inspected; executable reproducibility reruns that production and is a separate, potentially unavailable capability. Deleted or inaccessible Sources, derived artifacts or configuration leave explicit permitted availability and support/reconstruction limits, never fabricated Evidence or a claim of complete verification. ADR-040 still governs retention and disclosure of both results and context: no permanent retention of prohibited content, obsolete executable environments, model weights or entire application versions is required. Where lawful deletion removes interpretive context or the result itself, expose only the permissible limitation; interpretability is no entitlement to preserve or reveal it.

### Export, migration and authorized re-import

An authorized investigation export identifies its scope and consistent snapshot/commit boundary. A versioned manifest conceptually inventories included objects and integrity values, logical identities/versions, containment and original locators, producing/dependency/Run links, permitted policy context, review/release history, and explicit omissions or unavailable/restricted/deleted dependencies. Preserve native originals and modality context; an export is not obligatorily a text report or complete backup. The exact format remains open.

Export authorization is distinct from read, backup and analysis permission under ADR-046. Assess the actual recipient, purpose and destination, including metadata, inference and hash disclosure. Do not export credentials, keys, executable activation, live grants or unrestricted policy payloads. Permissible historical authorization context describes past execution; it is never an imported grant. Selective or redacted exports disclose limitations only as permitted and must not claim complete reconstruction.

Re-import treats bytes, paths, manifests, IDs, policy assertions and included code as untrusted. The destination authorizes the import and each intended use, verifies content/reference consistency within resource limits, reconciles identity collisions and records import lineage without overwriting existing history. Preserve original logical identities with an explicit origin namespace or traceable mapping when necessary; never silently merge equal IDs or identical bytes. Missing dependencies remain explicit. Imported terminal Runs remain historical records, not execution requests; no automatic Pack activation, replay, Evaluation inheritance or resurrection of locally deleted/revoked material. Subsequent materially changed analysis uses a new linked Run.

A migration validates an inventory, object integrity, references, restrictions and supported format versions before cutover; interrupted migration leaves the prior committed state usable or a clearly restricted recovery state. Back up and test recovery before destructive cutover, subject to retention permission. Old copies remain accounted for until authorized cleanup/expiry is verified. Simultaneous authoritative writers and merge/synchronization are outside this decision.

### Deployment independence

ADR-055 already accepts offline/self-hosted independence. This decision applies that decision to persistence: required local data, metadata, policy context and recovery material must be usable without a required external object service, database service, account, registry or cloud control plane. Missing remote authorization knowledge remains a limitation, not permanent permission.

| Execution context | Operational trust boundary |
| --- | --- |
| Local single-user execution | The user's device, local OS account and approved local capabilities form the stated boundary; this supplies no multi-user isolation or external disclosure grant |
| Self-hosted server operation | The installation operator controls the service; remote users, service identities, server administrators and storage/backup access require explicit authority, even on privately controlled hardware |
| Externally hosted multi-user operation | Infrastructure/provider administrators and shared operational systems enter the boundary alongside service operators and tenants; assess their actual access, key custody and permitted processing before placing data there |

These contexts describe responsibilities, not product editions; a self-managed server on external infrastructure also has the external-hosting boundary. Moving to external hosting changes operational trust even when logical storage contracts stay identical. Storage access, tenant isolation, administrative access, authorized external processing and disclosure remain independently controlled. Authorize the actual hosting/storage placement and operational access under applicable restrictions; hosting does not automatically authorize external AI calls under ADR-039, third-party disclosure under ADR-046 or unrestricted diagnostics under ADR-056. Independent local operation under ADR-055 remains supported. No provider is selected.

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
- Logical portability, identity preservation, historical interpretability and authorization are architectural requirements. Offline startup, restore, migration/cutover and round-trip import need later implementation and profile-specific tests. Historical reading/export must also be tested without the producing Pack installed or model available, across supported reader/version changes and with deleted/inaccessible dependencies and permitted limitations. This document establishes no such guarantee empirically and requires no executable replay.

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
