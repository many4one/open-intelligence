# ADR-061: Persistence, Backup and Deletion Lifecycle

Status: Accepted

Decision context: Focused storage extension. Owner acceptance is recorded below.

Acceptance reference: Explicit project-owner approval on 23 October 2026 (Europe/Berlin) of these decisions as documented in merged PR #20, following [consistency verification](../storage-architecture-review.md#formal-acceptance-and-consistency-verification). Acceptance records architectural responsibilities; it does not establish implementation or production readiness.

Historical relationship: Defines persistence completion and lifecycle obligations beneath ADR-016/024/027/029/034/040/045/056/057. Staleness does not delete history; applicable deletion still governs protected content. Recovery does not authorize changed analysis or blind repetition of external effects under ADR-048.

## Context

Writing bytes and metadata separately can leave a dangling ready reference, orphan object or ambiguous commit after interruption. Backups can later restore revoked material. Resource accounting and lifecycle completion must cover all copies without promising unlimited retention or instantaneous erasure.

## Decision

### MVP and production durability scope

The following are architectural requirements for the affected profile. They remain **unimplemented** in the reviewed MVP1-07 application; documentation and its existing in-memory tests establish no persistence guarantee.

| Profile | Required scope and evidence before claiming support |
| --- | --- |
| MVP1-08 local persistence minimum | Local persistent storage; verified integrity of stored originals; atomic or otherwise failure-safe publication of persisted metadata/object references so incomplete sets never appear ready; explicit handling of interrupted imports/incomplete writes; basic tested process restart and recovery of consistent committed state, with incomplete/uncertain work identified |
| Later production operation | Multi-user operational recovery, coordinated backups/restoration, deletion across replicas/backups, hosted storage failures, operational monitoring and disaster recovery, with deployment-specific tests and objectives before enabling or claiming those capabilities |

The local minimum needs a stated bounded failure model and honest limits, not distributed transactions, database servers, S3 or complex infrastructure. Sequential staged writes may satisfy the required logical publication boundary. Restart tests alone do not establish power-loss, disk-loss, backup restoration or disaster recovery. Production controls can be deferred when those capabilities are excluded; all copies actually created and operations enabled remain subject to current authorization, retention/deletion and accounting obligations. This distinction scopes later implementation and testing; it does not authorize MVP1-08 or MVP1-09 here.

### Atomic visibility and durable completion

Define an explicit commit unit and durability boundary for each approved persistence operation. Publish a ready reference set only when required objects have been durably stored and verified and required metadata, Provenance, scope and accounting are durable and consistent. Publication must be atomic or otherwise failure-safe so incomplete or inconsistent sets cannot be consumed as committed. Acknowledged durable completion must survive failures within the deployment's stated durability model. Do not advertise untested power-loss, disk-loss or regional-loss guarantees.

This is logical atomic visibility, not a requirement for a distributed transaction across every backend. Staging plus a commit marker/manifest, a local transaction or another small mechanism may satisfy it. Partial analytical success remains possible: independently completed, consistent units can commit while other work remains incomplete. A stored object is not automatically admitted knowledge or a completed Step.

| Interruption or inconsistency | Required persistence behavior |
| --- | --- |
| Upload/object write incomplete | Keep inaccessible staging, record interruption as permitted and clean up under policy; no complete-original claim |
| Object verified but reference publication incomplete | Retain as uncommitted/quarantined pending reconciliation; never expose via ordinary listings, indexes or guessed paths; collect only when safe |
| Commit durable but acknowledgement lost | Reconcile by operation identity and expected object/version set before repeating; distinguish unknown from confirmed completion |
| Metadata exists but required object missing/corrupt | Block affected ready reads, record availability/integrity limitation and recover or quarantine; never substitute a different version silently |
| Index/cache update interrupted or behind commit | Rebuild/refresh from permitted committed information; report coverage lag, enforce current restrictions and do not treat index success as persistence success |
| Worker crashes or old worker returns late | Preserve actual Attempt/output attribution; prevent stale writers from publishing over new committed context; do not invent success or reset consumption |

Persistence retries may reconcile the same immutable commit unit; changed content under the same operation identity is a conflict, not an overwrite. This is distinct from an analytical Retry, which creates a new Attempt. Recovery identifies known committed, incomplete and uncertain work, preserves accounting, and applies current authority/contracts. Material input/mandate changes use linked new Runs; storage reconciliation neither reopens terminal Runs universally nor repeats external actions. Exact locking, fencing, idempotency and restart mechanisms remain open.

### Retention, revocation and deletion

Retention policy covers originals, metadata, derived and analytical artifacts, indexes/caches, temporary files, exports under installation control, logs/audit and backups. Specify applicable retention basis, permitted exceptions/holds, expiry and cleanup responsibility per scope/category before storing affected information. A hold needs an authorized applicable basis and restricted access; it is not a universal exception to deletion. Resolve conflicts through authorized legal/policy determination, not a storage default.

Separate immediate access restriction from physical deletion and backup expiry. On applicable revocation, prevent subsequent unauthorized use through all representations while assessing dependencies under ADR-040. On a deletion request, authorize and determine scope/obligations, restrict affected use, identify controlled copies and derivatives, execute required erasure/expiry, verify completion and record only permissible accountability. Missing dependency/copy information prevents an unsupported declaration of complete deletion; uncertain related material stays restricted for the affected use pending resolution.

Shared objects may be reclaimed only after checking all permissible references and retention obligations; releasing one logical reference must not erase another lawful independent capture, or leave the removed reference usable. Physical sharing may not defeat an applicable erasure obligation; the design must support required independent lifecycle behavior or avoid that sharing. No global reference count or deduplication algorithm is selected.

Lifecycle outcomes distinguish restricted/withdrawn, deletion pending, verified deletion from active stores, backup expiry pending and verified completion within the controlled scope. These are conceptual distinctions, not mandatory status names. Do not report complete erasure while controlled backups or export copies await expiry. Media/provider erasure limits and copies outside installation control must be explicit; authorized release does not imply a power to retract every recipient's copy.

Permissible audit history may describe the action, authority, scope and resulting reconstruction limits only where retaining that information is allowed. A tombstone, ID, digest, source name or old policy snapshot can itself be protected. Do not retain prohibited payloads or identifiers under the label of audit, and do not silently rewrite the analytical conclusion to hide a deletion. Where even detailed linkage cannot remain, report the permitted audit limitation instead of promising a complete chain. Ordinary storage remanence, secure-media erasure and cryptographic erasure are different assurance levels requiring later controls and evidence.

### Backups and restore

Operations defines backup scope, consistency point, access/key custody, inventory, expiry, recovery-point and recovery-time objectives for the deployment. Include sufficient permitted object, metadata, version and restriction context to reconstruct a consistent committed state; test actual restoration rather than infer it from successful copy creation. Indexes may be rebuilt where authorized; non-reconstructible derived/analytical records need explicit retention coverage.

Backups are restricted copies with bounded expiry, never a hidden indefinite archive. Where selective deletion is unavailable, an approved policy must permit restricted retention until a bounded backup expiry; otherwise that backup design is unsuitable. Record outstanding generations and deletion/expiry limitations. Snapshot rollback or backup restore must not roll back current revocations/deletion obligations: reconcile with current authorized lifecycle state before serving data. Protect that reconciliation state outside the rollback boundary as permitted; if it is unavailable or freshness is insufficient, restrict affected restored data pending reconciliation. No central online service is required by this responsibility.

Restore verifies inventory, integrity, commit/reference consistency, tenant/workspace target, current policy/lifecycle constraints, consumption and actual historical versions. Reconstructed history remains historical. Restore neither grants membership nor activates imported code nor guarantees analytical continuation; external effects remain uncertain where not confirmed. Backup formats, encryption, immutable media and off-site placement are deployment choices subject to these obligations.

### Quotas and resource accounting

Account per workspace/tenant where applicable, with deployment-wide limits and attribution to producing work. Include original bytes, metadata/Provenance, derivatives, analytical artifacts, indexes/caches, staging/scratch, exports and backups. Distinguish logical retained size, physical usage/shared allocation, reserved/in-flight space and transient processing costs; no billing model follows.

Reserve conservatively before writes/expansion, enforce limits across concurrent work and retries, reconcile actual usage after commit/cleanup, and preserve consumed resources and unresolved reservations across crashes. Free physical capacity only after confirmed cleanup; restart, reference deletion or quota changes cannot invent space or erase historical usage. Backup/temporary copies cannot escape quotas merely by living outside the primary store. Exact allocation for shared storage and backup overhead is an owner/profile decision.

On exhaustion, stop/defer affected work with an attributable limitation while preserving consistent completed units. Reserve enough bounded capacity for mandatory failure/Provenance recording or refuse work before starting; disk-full must not falsely report durable completion. Cleanup or eviction may remove only material eligible under current retention/dependency policy. Never silently evict a retained original or unique history to make space.

## Rationale

Explicit commit and copy-lifecycle boundaries prevent technical partial writes, retries and old backups from changing the meaning or accessibility of historical analysis.

## Consequences

### Positive

Failure recovery, lifecycle claims and resource reports have concrete evidence obligations. Useful committed work survives independent failures without turning backup restoration into permission restoration.

### Trade-offs

Staging, recovery inventories, lifecycle reconciliation and quota reservations consume space and operational effort. Restricted backup expiry can delay physical deletion only where permitted; stricter obligations can require different media or reduced backup scope. Some history becomes unavailable and cannot be reconstructed.

## Non-Decisions and Verification Boundary

- **OPEN QUESTION:** Commit unit, supported failure/durability model, concurrency/coordination mechanism and first bounded persistence acceptance contract.
- **OPEN QUESTION:** Retention/deletion deadlines, hold authority, permissible audit fields, backup expiry and RPO/RTO, lifecycle-state protection, quota ceilings and shared-capacity allocation.
- No transaction engine, filesystem, database, object service, scheduler, backup product, key system, fixed retention duration or universal physical-erasure guarantee is selected. No lifecycle implementation is authorized.
- The local minimum requires later restart/interruption tests at publication boundaries, incomplete imports/writes, disk-full behavior, original integrity and missing/corrupt-object reconciliation, plus applicable accounting and repeated-request checks. Concurrent quota/writer coordination, index recovery, backup expiry, restore-after-deletion, replicas and hosted failure/disaster recovery need evidence before their respective capabilities are enabled; they are not mandatory infrastructure for a local-only MVP. All checks preserve ADR-024/029/040/048/057 semantics; no false durability or recovery guarantee follows from a narrower test.

## Related Architecture

- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md)
- [Provenance and Evidence](../provenance-evidence.md)
- [Operations and Diagnostics](../operations-and-diagnostics.md)
- [ADR-016: Mandatory provenance core](0016-mandatory-provenance-core.md)
- [ADR-029: Dependency-aware stale and downstream invalidation semantics](0029-dependency-aware-stale-and-invalidation-semantics.md)
- [ADR-040: Revocation and Derived Information Lifecycle](0040-revocation-and-derived-information-lifecycle.md)
- [ADR-048: External Action Outcomes and Retry Safety](0048-external-action-outcomes-and-retry-safety.md)
- [ADR-057: Controlled Recovery and Updates](0057-controlled-recovery-and-updates.md)
- [ADR-058: Storage Architecture and Portability](0058-storage-architecture-and-portability.md)
- [ADR-060: Workspace and Tenant Isolation](0060-workspace-and-tenant-isolation.md)
- [Coverage review and owner decisions](../storage-architecture-review.md)
