# ADR-060: Workspace and Tenant Isolation

Status: Accepted

Decision context: Focused storage extension. Owner acceptance is recorded below.

Acceptance reference: Explicit project-owner approval on 23 October 2026 (Europe/Berlin) of these decisions as documented in merged PR #20, following [consistency verification](../storage-architecture-review.md#formal-acceptance-and-consistency-verification). Acceptance records architectural responsibilities; it does not establish implementation or production readiness.

Historical relationship: Applies ADR-035/036/038/039/040/046/056's shared authority, metadata protection and derived restrictions to persistence scope. It defines an isolation contract, not a second permission authority, production authentication or a complete tenant product model.

## Context

A workspace field or directory prefix cannot prevent access through a shared index, cached response, background task, export or backup. A local actor string also cannot establish a user's membership. Isolation must cover all representations and operations while permitting explicitly authorized collaboration.

## Decision

A **workspace** is an explicitly identified investigation/data scope with its own authorized operations, restrictions and accounting. A **tenant**, when a deployment uses one, is an administrative/security scope containing workspaces. Do not equate a tenant with an individual, organization account or process. A single-user installation may have one explicit local scope; this does not require a hosted identity service or artificial team. IDs are never credentials.

Apply the [local, self-hosted server and externally hosted trust boundaries](0058-storage-architecture-and-portability.md#deployment-independence) to the actual installation. A local single-user authority basis cannot establish remote user membership or hosted tenant isolation. Server/provider administrative access must have its own explicit trusted scope and controls; tenant membership does not confer administrative rights, and operational administration does not itself authorize analytical consumption, external AI processing or disclosure. External hosting therefore requires a fresh trust/access assessment, not merely a backend configuration change.

Every persisted object/reference and operation must have an unambiguous trusted scope, including staging, derived and audit data. Host-authorized policy establishes actor, tenant/workspace membership where applicable, operation, purpose, mandate and current restrictions. A client-supplied workspace ID, file path, imported manifest, Pack, source text or previous grant cannot establish that scope or broaden it. Missing/ambiguous scope fails closed before examination, lookup or disclosure.

Authorization at relevant use boundaries must bind the actual scope to the actual object/version and operation, including background workers and administrative jobs. Prevent guessing or substituting an ID and races between policy change and use. Revalidate before publishing/disclosing a result; suppress results no longer authorized. In-flight revocation coordination and unavoidable prior disclosure are explicit implementation concerns, never claims of retroactive recall.

| Surface | Isolation obligation |
| --- | --- |
| Originals, metadata, derived and analytical artifacts | Authorize reads, writes, listing, references, combinations and deletion within the actual scope; validate all referenced dependencies and compound parts |
| Indexes and retrieval | Constrain examination/query execution to authorized scope; protect snippets, counts, facets, ranking, existence, coverage and index administration; final result filtering alone is insufficient |
| Caches, embeddings and reuse | Scope keys and access by relevant workspace, purpose, restrictions/policy context and versions; current permission is still required on hits; source revocation reaches derivative access |
| Logs, diagnostics, provenance and metrics | Restrict collection and inspection; remove protected payloads and scope-revealing errors; administrative observability is not ordinary workspace access |
| Background jobs and scratch space | Propagate trusted scope/capabilities, bound resources, prevent path escape and clean interrupted data without cross-scope lookup or reuse |
| Backups, restore and migration | Preserve scope and restrictions in inventories; restrict operator access, validate target scope and current lifecycle decisions before serving restored data |
| Export and re-import | Authorize source disclosure and destination admission separately; imported scope labels and historical grants confer no rights |

Cross-workspace use requires explicit Host authorization for the contributing information and actual combined purpose, with source/consumer lineage and all restrictions preserved under ADR-036. Membership in two workspaces is insufficient on its own. A shared public reference is available only under its applicable grants/restrictions; public visibility is no shortcut for private derivatives. Tenant or workspace membership changes are distinct from moving data or changing retention obligations.

Do not introduce cross-tenant physical deduplication, shared content-address lookup or shared private caches by implication. Equal hashes cannot reveal another scope's content existence or confer access. Whether physical sharing can safely satisfy independent deletion, accounting and side-channel requirements is a later owner/design decision; the initial bounded profile should avoid it. A permitted cross-workspace reference must not create an untracked copy or bypass deletion obligations.

## Rationale

One shared authority boundary applied before examination and through secondary copies prevents workspace labels from becoming cosmetic. Explicit scope supports both independent local use and later hosted operation.

## Consequences

### Positive

Isolation has a reviewable contract across data, search, operations and recovery. Authorized collaboration retains lineage instead of silently merging tenant information.

### Trade-offs

Scoped indexes/caches and conservative sharing may duplicate data and increase operational cost. Revocation races and indirect metadata/timing leaks require a concrete threat model; logical scope alone cannot prove security.

## Non-Decisions and Verification Boundary

- **OPEN QUESTION:** Trusted local identity basis versus hosted authentication; tenant/workspace membership and collaboration model; privilege boundaries for operators; disconnected authorization freshness; enforcement at policy/use races.
- **OPEN QUESTION:** Physical isolation (process, machine, database, namespace or keys), encryption/key separation, leakage threat model and acceptable residual side channels. No role hierarchy or security product is selected.
- Architectural requirement: no unauthorized cross-workspace content, metadata or derived access, including via secondary stores. Later deployment evidence must include negative two-scope tests for every surface above, revoked cache hits, forged IDs, background-job scope, administrative access and restore into the wrong scope. A directory prefix, SQL filter, encryption setting or passing in-process harness test alone does not establish that guarantee.
- Protecting against a fully privileged infrastructure operator requires a separately approved trust/key-custody model; no such protection is claimed here. No implementation or hosted readiness is established.

## Related Architecture

- [Security, Privacy, and Access](../security-privacy-and-access.md)
- [Retrieval and Information Access](../retrieval-and-information-access.md)
- [Operations and Diagnostics](../operations-and-diagnostics.md)
- [ADR-035: Host-Controlled Access and Pack Restrictions](0035-host-controlled-access-and-pack-restrictions.md)
- [ADR-036: Purpose-Bound Information Combination](0036-purpose-bound-information-combination.md)
- [ADR-040: Revocation and Derived Information Lifecycle](0040-revocation-and-derived-information-lifecycle.md)
- [ADR-058: Storage Architecture and Portability](0058-storage-architecture-and-portability.md)
- [ADR-061: Persistence, Backup and Deletion Lifecycle](0061-persistence-backup-and-deletion-lifecycle.md)
- [Coverage review and owner decisions](../storage-architecture-review.md)
