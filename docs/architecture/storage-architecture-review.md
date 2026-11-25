# Storage, Multimodal and Deployment Architecture Review

> **Konzeptdokument der Architekturrevisionen v0.1–v0.10, kein Umsetzungsstand.** Was davon heute gilt,
> steht in der Tabelle [Geltungsstatus heute](decisions/README.md#geltungsstatus-heute-stand-25112026); was
> gebaut ist und als Nächstes kommt, in [docs/plan.md](../plan.md). Begriffe von heute: [CONTEXT.md](../../CONTEXT.md).

Status: **Accepted architecture — ADR-058 through ADR-061**, following explicit project-owner approval and consistency verification on 23 October 2026 (Europe/Berlin). ADR-001 through ADR-057 retain their existing scopes and statuses. This acceptance changes documentation only.

## Formal Acceptance and Consistency Verification

The project owner explicitly approved **ADR-058, ADR-059, ADR-060 and ADR-061 as
documented in merged PR #20**, subject to consistency verification. That check
found **no material architectural contradiction** requiring a change to any
decision, constraint or future-work boundary. All four records now have
`Status: Accepted`; the changes to their text are acceptance references and
proposal-to-decision framing only.

Verified baseline and comparison:

- Fetched latest `main`: `96bddd95c9975d43dbc47cc90bd9f68b96ef7401`, the merge of
  [PR #20](https://github.com/many4one/open-intelligence/pull/20). All four ADRs
  were byte-identical to PR #20's final approved-for-review text at
  `687e3dcb44d79cdb0a2db17c84bf07eb4083a3c1` before this acceptance update.
- Compared with previously Accepted ADR-016, 024, 027, 029, 034–040, 045–046 and
  055–057, including their provenance, mandate/reuse, authority, lifecycle,
  offline-operation and recovery boundaries. Their files and applicability are
  unchanged; no unrelated ADR status is altered.
- Inspected separately authorized [MVP1-08 Draft PR #21](https://github.com/many4one/open-intelligence/pull/21)
  at `c4837ffd8124ed2a8a7792763fd1674c9ebbd0a1`, including its implementation,
  supported consumption boundary, tests and documented limits. It remains Draft
  and unmerged. This documentation task changes none of its implementation files
  or historical acceptance evidence.

| Accepted decision | Consistency finding and retained boundary |
| --- | --- |
| ADR-058 — Storage Architecture and Portability | Logical storage roles and backend-independent source/version references preserve ADR-016/027/029/034/037/045/046/055. PR #21 retains exact originals and descriptive capture context, not analytical results or complete Runs; its explicit historical-reading limitations do not claim full analytical-history preservation, migration or export support. Those broader obligations remain for affected later profiles. |
| ADR-059 — Multimodal Assets and Original Integrity | Existing exact-byte source/version, container/member lineage and integrity checks remain distinct from authenticity or factual truth. PR #21 uses the already supported fixed LEI source and unchanged Core admission; it adds no general uploads, multimodal processing or hostile-file isolation claim. |
| ADR-060 — Workspace and Tenant Isolation | The existing Host-controlled authority and purpose/restriction boundaries remain in force. PR #21 has one trusted local OS/account scope, current per-operation harness grants and no persisted live permissions; it makes no remote-membership, privileged-operator or multi-user isolation claim. Separate hosted/two-scope controls and evidence remain required before enabling those profiles. |
| ADR-061 — Persistence, Backup and Deletion Lifecycle | PR #21's durable intents, atomic original/reference publication, bounded reservations, integrity checks and process-interruption recovery fit the local minimum. Storage reconciliation remains distinct from analytical Attempts and new linked Runs. Seven-day read expiry plus explicit operator cleanup is not automatic physical erasure; SQLite remanence and unsupported power/disk-loss remain disclosed. Production durability, backup/restore and deletion across replicas/backups are not established. |

The scope distinctions above are not exemptions from architectural requirements.
Each enabled capability still needs its separately authorized contract, current
authority, resource/lifecycle policy and profile-specific evidence. No requirement
was weakened to fit an implementation. Accepting the conceptual decisions does
not establish production durability, cloud readiness, secure deletion, multi-user
isolation or universal backend conformance, and authorizes no new implementation
or MVP1-09 work.

Owner-decision disposition: **S1 (acceptance and four-record consolidation) is
resolved**. The separate MVP1-08 mandate and its bounded profile choices address
S2 and the applicable local portions of S3–S7 only within PR #21's stated scope.
The general design, policy and verification questions in S3–S10 remain open for
other affected capabilities, including hosted operation, arbitrary inputs,
export/import and coordinated backups. No backend, quota, retention duration or
production deployment choice is imposed universally by this acceptance.

The original MVP1-08 report's Proposed-status discrepancy and AC-01 PARTIAL are
historically correct for its implementation baseline and remain unchanged. This
later owner decision records the formal acceptance; it does not retroactively
rewrite that baseline or turn prior tests into evidence of additional guarantees.

Documentation verification passed: **1,161 relative Markdown links**, including
**75 anchor references**, across 97 tracked Markdown files; no broken target or
anchor was found. Exactly ADR-058–061 change status. The preceding 57 ADR files,
historical review body and every other tracked file outside the 18 changed
Markdown documents remain byte-identical to the verified baseline. The four
ADRs differ only by the explicitly checked acceptance/status framing; their
OPEN QUESTION lines and substantive requirements are preserved. `git diff
--check` passes. No production/test changes or new behavioral verification are
part of this documentation acceptance.

## Historical PR #20 Review Record

**The sections from “Verified Baseline” through “Verification and Delivery
Evidence” below preserve the original PR #20 review verbatim.** Their references
to Proposed status, pending owner decisions, a then-unimplemented MVP1-08 and
draft-only delivery describe that earlier review, not the current disposition.
Current acceptance and remaining scope are recorded above. Historical
implementation reports and their original acceptance evidence are untouched.

## Verified Baseline

Reviewed on 23 October 2026 (Europe/Berlin), repository `many4one/open-intelligence`:

- GitHub reports [PR #19](https://github.com/many4one/open-intelligence/pull/19) merged at **2026-10-23 20:03:28 Europe/Berlin**, merge commit `f2a33067bc2a67b5a3ee86542d739eb9c40e78ae`.
- Fetched current `main` through the GitHub connector and subsequently `git fetch origin main`. `origin/main`, `FETCH_HEAD` and the branch's starting commit match that merge. Its parents are `06c43378635eb062e93b239e34be4ba3c149e518` and PR #19 head `dc65d79faf126508cbdf15ad53d0b59149bdc50a`; local ancestry confirms that head is included.
- Separate branch: `docs/storage-multimodal-deployment-architecture`, based directly on that verified `main`. No changes to PR #19, its branch, or its historical reports.
- Final refinement baseline: [Draft PR #20](https://github.com/many4one/open-intelligence/pull/20) head `dde52b7494b2669afa2d63c66b31370a1d0a2efd`, verified against fetched `main`: one commit ahead, zero behind, direct parent `f2a33067bc2a67b5a3ee86542d739eb9c40e78ae`. Continue this existing branch/PR only; create no ADR or replacement branch/PR.
- Actual code inspected includes `data/local_sources.py` (captured bytes/reference checks), `runtime/records.py` (explicitly in-memory history), Core admission, the LEI profile and its [implementation limitations](../archive/implementation/mvp1-07-lei-cdf-ingestion.md#13-unsupported-capabilities-and-residual-risks). Packaged XML/ZIP/schema assets are captured test inputs, not an investigation persistence service. Trusted actor/policy inputs and cooperative budgets do not establish production authentication, tenant isolation, crash durability or physical deletion.

The root README's current PR #19 status is corrected; prior implementation reports remain historical. Their original Draft/do-not-merge statements describe those tasks, not the current GitHub state. Test counts in those older summaries are not substituted for current validation.

## Review Before Drafting

Reviewed the ADR index and the relevant Source Ingestion, Knowledge, Security/Privacy, Provenance, Retrieval, Runtime, Operations and Overall Architecture references. The following accepted decisions constrain this increment:

| Existing decision/reference | Contradiction, overlap or missing responsibility identified | Proposal disposition |
| --- | --- | --- |
| [ADR-016](decisions/0016-mandatory-provenance-core.md) | Mandatory reconstructible context is accepted; fingerprints alone are insufficient. Persistence/durability and audit lifetime are deferred | ADR-058 separates metadata/history from caches; ADR-061 publishes only consistent units and preserves only permissible audit context |
| [ADR-024](decisions/0024-one-analytical-mandate-per-run.md) | Recovery/import could accidentally mutate or reopen an immutable analytical mandate | ADR-058/061 retain historical Runs and require current continuation authority or new linked Runs for material changes |
| [ADR-027](decisions/0027-provenance-preserving-internal-reuse.md), [ADR-029](decisions/0029-dependency-aware-stale-and-invalidation-semantics.md), [ADR-034](decisions/0034-dependency-aware-recalculation-control.md) | Reuse/currentness and selective recomputation are already decided; equal bytes or index rebuild cannot prove reusable semantics | Retain those decisions; propose storage identity, commit and copy tracking rather than another invalidation/recalculation ADR |
| [ADR-035](decisions/0035-host-controlled-access-and-pack-restrictions.md), [ADR-036](decisions/0036-purpose-bound-information-combination.md) | Host authority and purpose-bound combined use already apply. Trusted workspace scope through background/storage operations is unspecified | ADR-060 applies existing authority across every representation and operation; no new grants or role hierarchy |
| [ADR-037](decisions/0037-composable-retrieval-capabilities.md), [ADR-038](decisions/0038-retrieval-coverage-and-limitations.md) | Composable retrieval and restricted coverage are accepted; index authority, lag and scoped examination need persistence responsibilities | ADR-058/060/061 make indexes secondary and scope examination, caches and metadata; lag remains a coverage limitation |
| [ADR-039](decisions/0039-controlled-external-ai-processing.md) | External processing is already a separate disclosure boundary | ADR-059 forbids source-driven external resolution; local persistence/deployment does not authorize provider transfer |
| [ADR-040](decisions/0040-revocation-and-derived-information-lifecycle.md) | Apparent immutable-history versus deletion conflict is already resolved. Copy inventories, backup expiry and restore reconciliation are missing | ADR-061 adds lifecycle completion obligations; no blanket erasure on revocation and no perpetual audit entitlement |
| [ADR-045](decisions/0045-versioned-outputs-and-release-lifecycle.md), [ADR-046](decisions/0046-purpose-bound-output-disclosure-and-publication.md) | Output versions and purpose-specific export/disclosure are accepted; portable investigation packages/import are unspecified | ADR-058 proposes scoped manifest, native bytes, lineage, omissions and destination reauthorization without a second release model |
| [ADR-055](decisions/0055-independent-self-hosted-and-offline-operation.md) | Independent offline/self-hosted operation is already accepted; a separate deployment-independence ADR would largely duplicate it | Consolidate provisional ADR-062 into ADR-058's storage portability/deployment boundary |
| [ADR-056](decisions/0056-privacy-preserving-operations-and-diagnostics.md), [ADR-057](decisions/0057-controlled-recovery-and-updates.md) | Protected diagnostics, actual versions and no blind replay are accepted; durable commit/recovery/copy procedures remain open | ADR-060/061 cover scoped operational copies, interruption reconciliation and bounded accounting; no restoration/effect-reversal promise |
| [Source Ingestion](source-ingestion-and-document-processing.md), [Knowledge](knowledge-architecture.md), [Provenance](provenance-evidence.md) | Native non-document originals and mapping limits are already explicit. No universal Document gap exists | ADR-059 proposes stable identity and safe multimodal persistence/processing obligations while leaving exact types/locators open |

No unresolved contradiction between these accepted conceptual decisions was found in the reviewed scope. Historical ADR-009/019's analytical revisions remain superseded only as indexed by ADR-024; this increment does not restore them. Missing mechanisms are implementation/design gaps, not exemptions. This focused review does not complete the platform-wide Pack Lifecycle/AI Components or overall architecture review.

The final review of all four proposals against ADR-039/040/055/056/057 clarifies three gaps without new abstractions: ADR-058 distinguishes operational trust by deployment context and historical interpretability from replay; ADR-060 applies that trust boundary to operator and tenant access; ADR-061 separates local MVP durability from production recovery. ADR-059 needs no change. Physical mechanisms and later acceptance evidence remain open; accepted authority, Provenance and deletion decisions remain unchanged. All four proposed ADRs are ready for owner acceptance at their stated conceptual scope, with implementation choices still gated below; none is marked Accepted.

## Proposed Decisions and Consolidation

| Proposed ADR | New responsibility | Main trade-off |
| --- | --- | --- |
| [ADR-058: Storage Architecture and Portability](decisions/0058-storage-architecture-and-portability.md) | Logical storage roles, stable references, ownership, authorized export/re-import and deployment independence | Portable inventories and conversion/cutover work; no automatic live migration |
| [ADR-059: Multimodal Assets and Original Integrity](decisions/0059-multimodal-assets-and-original-integrity.md) | Distinct content/source/version/capture identities, native modality locations, bounded untrusted processing | Extra retained context and storage; lossy mappings or unsupported inputs can block work |
| [ADR-060: Workspace and Tenant Isolation](decisions/0060-workspace-and-tenant-isolation.md) | Trusted scope through primary/secondary stores, background jobs and operational copies | Less sharing and more scoped operations; threat model and enforcement need evidence |
| [ADR-061: Persistence, Backup and Deletion Lifecycle](decisions/0061-persistence-backup-and-deletion-lifecycle.md) | Atomic visibility/durable acknowledgement, interruption reconciliation, copy lifecycle, backups and quotas | Staging/reservations/reconciliation cost; bounded backup expiry may not meet every erasure obligation |

Recommend **four** new ADRs. Provisional “ADR-062 — Deployment and Storage Independence” is consolidated into ADR-058 because the distinct new decision is backend-independent persistence/transfer, while offline independence is already accepted in ADR-055. Number 062 is not allocated or reserved here. ADR-061 groups commit, recovery, backup and deletion around the same question: when can a persistence/lifecycle operation truthfully be declared complete? No accepted ADR is modified, superseded or marked newly approved.

## Architecture Coverage

All entries below are proposal coverage, not implemented guarantees.

| Requirement | Primary proposal coverage | Later evidence required |
| --- | --- | --- |
| Originals / metadata / derived / analytical / index separation | ADR-058 logical responsibilities | Required history survives index loss; readers reject uncommitted references |
| Documents, images, audio, video, structured and composite input | ADR-059 native modalities | Profile-specific integrity, location/mapping fidelity and explicit unsupported outcomes |
| Content versus Source/version identity; Evidence and Provenance | ADR-059 identity and lineage, ADR-058 stable references | Repeated/equal captures retain origin; changed versions and migration retain exact references |
| Logical contracts independent of filesystem/S3/database/provider | ADR-058 contract and deployment independence | Capability/conformance review of each selected backend |
| Cross-workspace isolation, including caches/indexes/logs/backups | ADR-060 surface table | Negative two-scope tests including examination, metadata, cache hits, job and restore scope |
| Safe bounded untrusted files | ADR-059 bounded processing, ADR-061 scratch accounting | Malformed/hostile input, expansion, traversal, external resolution, resource/cleanup tests |
| Atomic persistence, crash/interruption and object/metadata consistency | ADR-061 commit/interruption table | Kill/disk-full/late-writer/retry reconciliation tests at every boundary |
| Retention/revocation/deletion, backup expiry, permissible history | ADR-061 lifecycle and restore | Controlled-copy inventory, denied derivative access, expiry verification, restore after deletion; protected audit review |
| Quotas and resource accounting | ADR-061 quotas | Concurrent reservations, crash reconciliation, failure-record capacity, backup/scratch usage |
| Export/migration/authorized re-import | ADR-058 transfer contract | Authorized native-content round trip, identity collisions, missing dependencies, interrupted migration, denied resurrection |
| Offline/self-hosted without required external services | ADR-058 applying accepted ADR-055 | Disconnected provisioned startup/work/restore, with honest unavailable dependencies and authorization freshness |
| Future Hetzner/other hosting without lock-in | ADR-058 deployment independence | Profile-specific durability/isolation/key/backup validation and provider migration rehearsal |

## MVP1-08 Readiness Assessment

**Ready for owner acceptance of the conceptual ADRs; no implementation begins under this task.** The refinement establishes the local persistence minimum below for a later MVP1-08 design; it is not a complete or approved execution mandate, contract or acceptance suite, and adds no general uploads or hosted scope. This task starts neither MVP1-08 nor MVP1-09.

| MVP1-08 minimum architectural requirement | Required later evidence; currently unimplemented |
| --- | --- |
| Local persistent storage | Permitted analytical results and context remain readable across process restart under the bounded profile |
| Verified integrity of stored originals | Stored-byte length/digest checks detect missing, truncated or changed originals; no authenticity/truth inference |
| Atomic or otherwise failure-safe metadata/object reference publication | Injected interruption leaves a consistent ready commit or explicit incomplete/uncertain state, never a dangling ready reference |
| Interrupted imports and incomplete writes | Partial staging is not served as complete; reconciliation/cleanup is explicit and preserves known committed work |
| Basic tested restart/recovery | Restart tests establish only the stated failure model; report unrecoverable context and make no untested durability/recovery promise |

Disposition of relevant proposals, bounded trusted local scope, failure/durability model, concrete commit/reference and quota contracts, applicable retention/audit policy and observable acceptance criteria remain prerequisites for implementation. No distributed transaction, database server, S3 or complex infrastructure is required. A local-only profile may exclude concurrent multi-user writers, hosted tenancy, arbitrary uploads, media processing and coordinated backups. Later production requirements are multi-user operational recovery, coordinated backups/restoration, deletion across replicas/backups, hosted storage failure handling, monitoring and disaster recovery, each tested before support is claimed. Backup policy and restoration evidence are prerequisites when backups are enabled; actual retained copies never escape authorization, accounting or lifecycle obligations. Universal schemas, all backends and a production stack need not precede the local increment.

MVP1-07 supplies useful exact-byte lineage, independent admission, qualified downstream consumption and bounded offline examples. It supplies no cross-process persistence, production identity/isolation, backup or erasure evidence. Its single-snapshot LEI examples also do not empirically establish genuine same-LEI historical comparison; storage proposals do not repair that analytical evidence gap. An implementation plan must map its own observable criteria to exact code/configuration and evidence; existing passing tests cannot verify a not-yet-built persistence subsystem.

## Prioritized Unresolved Issues and Owner Decisions

These are explicit decisions required before the affected implementation, not silent defaults. Suggested accountable roles identify responsibility, not assigned individuals or mandatory organizational roles.

| Priority / ID | Owner decision required | Recommendation / architectural risk |
| --- | --- | --- |
| P0 / S1 | Repository owner: accept, revise or reject each ADR-058–061 and four-record consolidation | Keep proposals separate from accepted v0.10; accepting a concept does not select a backend or authorize an implementation task |
| P0 / S2 | Repository owner: define the next increment's mandate, exclusions and acceptance criteria | Use the local persistence minimum above for MVP1-08; approve its bounded contract separately without inferring hosted or general-upload scope |
| P0 / S3 | Security/Host owner: approve trusted local identity/scope basis, actor/operator trust and revocation freshness/failure behavior | Deny missing/ambiguous scope; single-user harness identity is insufficient for hostile multi-user access; offline unknown remote state cannot be advertised as current |
| P0 / S4 | Architecture/implementation owner: approve commit unit, durability/failure model, reference/operation identity and bounded restart/recovery contract | Prefer the smallest failure-safe publication mechanism; exclude concurrent writers until coordinated/tested; disk-full and lost acknowledgement cannot become false completion |
| P0 / S5 | Data/policy owner: determine retention/holds, erasure deadlines and permitted audit fields; backup scope/expiry and restore authority when enabled | Explicit per-category schedules before retention; backups/replicas need compatible deletion and recovery evidence before use, not mandatory production infrastructure for the local minimum |
| P1 / S6 | Architecture owner: select bounded content/source/version/capture IDs, integrity algorithm/collision handling and modality locator contracts | Keep identity stable across storage moves; hashes/record keys do not prove origin, support or rights |
| P1 / S7 | Runtime/operations owner: approve quotas, reservations, backup/scratch/shared allocation and failure-record capacity | Persist/reconcile usage; restarts, hidden copies or concurrent writes must not bypass limits |
| P1 / S8 | Data/security owner: approve export/import inventory/version format, destination grants, collision mapping and migration/cutover checks | Preserve native bytes and authorized lineage; do not import live grants, activation or deleted material; incomplete exports must remain qualified |
| P1 / S9 | Security/processing owner: approve initially supported input profiles, parsers/codecs, isolation and numeric ceilings | Only required before those formats/untrusted uploads are enabled; current cooperative XML limits do not establish arbitrary-file safety |
| P2 / S10 | Deployment owner: choose local/hosted physical backend, keys/operator access, RPO/RTO, backup media and profile conformance evidence | Keep provider details out of domain contracts; Hetzner is illustrative. Hosted deployment needs its own isolation, transport, durability and restore evidence |

P1 items become prerequisites for the first increment enabling their affected capability; they are not permission to implement before resolution. Pack lifecycle/AI-component contracts, universal Claim-writing authority, semantic assessment quality, policy precedence, detailed locator schemas and domain regulation remain open in their existing references. No mandatory graph/vector store, universal storage framework, distributed database, service mesh or Kubernetes is introduced.

## Verification and Delivery Evidence

This increment changes Markdown only. Relative-link targets/anchors and ADR identifiers/statuses are checked across the repository, with any baseline issues distinguished from new errors. Accepted ADR files, application code, assets, tests, dependency lock, packaging and CI workflow must remain byte-identical to the verified baseline.

The repository has no dedicated documentation lint/link CI job. Initial reviewed commit `dde52b7` passed: `git diff --check`; all **1,153 relative Markdown links**, including **55 anchor references**; **1,493 ADR mentions**, sequential numbering/status checks, and byte comparison of all **57 existing ADRs**. Both its baseline and proposed tree had zero broken relative links/anchors. Its **18 changed files are Markdown**; other tracked files remain unchanged. The one-off documentation audit lives only in ignored `work/`.

For that initial reviewed commit, locked setup passed with CPython **3.12.14**, uv **0.12.19** and unchanged `uv.lock`. The complete locked offline suite passed **575 tests in 154.07 seconds**. All other existing CI command steps passed locally: console/module startup and version, deterministic and inventory demonstrations, genuine LEI text/JSON, dataset/Pack and composition matrices, scenarios A/B/C, distribution build and fresh offline installed wheel/sdist checks. No test, workflow or application behavior was changed. Refinement verification and GitHub results are recorded in Draft PR #20 for its exact head, separately from this historical evidence and PR #19. None of these checks proves the proposed persistence, security or lifecycle guarantees.

Deliver refinements on the existing PR #20 branch, targeting `main`, with that PR kept Draft and unmerged. Do not create another ADR/branch/PR, promote proposed ADRs to Accepted, deploy infrastructure or begin either subsequent MVP increment.
