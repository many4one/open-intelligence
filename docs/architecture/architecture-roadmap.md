# Architecture Development Roadmap

> **Konzeptdokument der Architekturrevisionen v0.1–v0.10, kein Umsetzungsstand.** Was davon heute gilt,
> steht in der Tabelle [Geltungsstatus heute](decisions/README.md#geltungsstatus-heute-stand-25112026); was
> gebaut ist und als Nächstes kommt, in [docs/plan.md](../plan.md). Begriffe von heute: [CONTEXT.md](../../CONTEXT.md).

## Current implementation priority

The earlier architecture-first phase established the conceptual foundations
recorded below. The subsequent Investigation-Driven Development phase has ended
(October 2026; see the [archive](../archive/README.md)). Current implementation
priorities are in the [plan](../plan.md). The working order
below is historical; it is not a prerequisite to complete the platform before
building usable research capabilities.

Accepted ADRs and security, Evidence, Provenance, uncertainty and resource
obligations remain binding. This process priority neither weakens architectural
guarantees nor establishes that their full implementation is available. Continue
conceptual review when relevant gaps affect the selected work; keep other open
questions explicit without speculative expansion or automatic ADR acceptance.

Baseline of the architecture-first phase (historical, October 2026): MVP1-01–08 are merged; ADR-058–061 are Accepted. The original
reports and review records retain their historical status and evidence. The
SEC investigation is defined, with source/reference selection and execution
pending; no new investigative functionality is introduced here.

## Breadth Before Detailed Design

The following records the architecture-first phase's approach and revision
sequence; its future-looking wording is retained as historical context.

The agreed approach is to describe the whole platform conceptually before choosing pilots, detailed contracts, algorithms, formats, or implementation technologies. Source Ingestion and Document Processing use this approach in Architecture v0.4; Architecture v0.5 extends it to Analysis Runtime and Orchestration with explicitly accepted conceptual decisions. Architecture v0.6 decides the Run-boundary model and the semantic consequences of dependency changes together, while leaving technical invalidation mechanisms for later design. Its human-model simplification and mandate-bounded adaptation remain in force. Other areas will follow at the same level of abstraction.

Architecture v0.7 adds explicitly accepted conceptual dependency/output contracts, authorized partial-input handling, separate outcome/completeness dimensions, structured uncertainty with domain extensions, and policy-controlled recalculation in ADR-030 through ADR-034. This focused extension resolves responsibilities, not formats or implementation; it does not complete the other platform areas.

Architecture v0.8 documents [Retrieval and Information Access](retrieval-and-information-access.md) together with [Security, Privacy, and Access](security-privacy-and-access.md). ADR-035 through ADR-040 record the six accepted decisions on Host authority and Pack restrictions, purpose-bound combination, composable retrieval, explicit coverage/limitations, external AI processing, and revocation-aware information lifecycle. These establish conceptual responsibilities across existing components; they do not specify enforcement or retrieval implementations.

Architecture v0.9 documents [Human Review and Collaboration](human-review-and-collaboration.md) and [Outputs and External Actions](outputs-and-external-actions.md). ADR-041 through ADR-048 establish extensible target-specific review, independent collaboration, scoped Resolution/escalation, correction/new-Run boundaries, versioned releases, purpose-bound disclosure, bounded action authority and effect-aware retry safety. These extend ADR-020/021/022/024 and the v0.8 information-use boundary without selecting detailed workflows, governance algorithms or implementation mechanisms.

Architecture v0.10 documents multi-level Evaluation, change/risk-based re-evaluation and plural references in [Evaluation System](evaluation-system.md); local-first optional exchange, distinct publication/adoption/execution trust and independent feedback/moderation in [Community Registry and Exchange](community-registry.md); and independent self-hosted/offline operation, restricted diagnostics and controlled recovery/updates in [Operations and Diagnostics](operations-and-diagnostics.md). ADR-049 through ADR-057 establish these nine conceptual responsibilities without selecting mechanisms or technologies.

This roadmap describes documentation work, not a deployment plan or a declaration that the platform is implemented. Existing Accepted ADRs remain in force except the explicitly scoped supersessions/refinements indexed for v0.6 and the compatible extensions indexed for v0.7 through v0.10; historical ADR-001 through ADR-048 remain unchanged in v0.10. OPEN QUESTIONS may remain unresolved when overall coverage is complete; not every future feature needs a final algorithm before detailed design can start. v0.10 completes the requested coverage for its three areas and does not automatically complete the platform architecture or establish implementation/production readiness.

## Human Mental Model before Internal Detail

Simple for humans, precise internally: describe goals, analytical scope/capabilities, important permissions/external services, resource ranges, outcomes, and limitations in understandable terms. Inspectability does not imply mandatory exposure of internal complexity. Runtime graphs, dependencies, concurrency, reuse/invalidation, Retry, and accounting remain internal architectural responsibilities, not a normal user workflow or a UI design. A mandate-changing modification starts a new Run; dependency-aware validity for future reuse and selective/deferred recomputation are decided in ADR-029 and handled internally without rewriting historical artifacts.

## Coverage and Next Areas

| Area | Current coverage | Next conceptual work |
| --- | --- | --- |
| Vision and principles | v0.1 foundation plus v0.6 simple-for-humans/precise-internally principle | Preserve the goals and boundaries across later revisions |
| Knowledge Architecture | v0.3 epistemic model/history plus v0.7 common structured uncertainty minimum and domain extensions | Detailed uncertainty representations/comparison/calibration; existing Claim, identity, temporal, and review questions |
| Intelligence Pack model | v0.2 model with knowledge/runtime boundaries and v0.7 specification-origin dependency/output requirements | Pack/extension formats, compatibility assessment, composition/conflict handling, and authority enforcement mechanisms |
| Source Ingestion and Document Processing | v0.4 conceptual input-to-analysis path for document, record/dataset, media, and composite input | Carry open resource/locator representations, lineage and near-duplicate handling, integrity/authenticity mechanisms, multimodal processing, Fragment/Chunk roles, and restriction propagation into later detail work |
| Analysis Runtime and Orchestration | v0.5 graph/Attempt, outcomes, Retry, autonomy, Provenance; v0.6 mandate/adaptation/reuse/staleness; v0.7 effective contracts, partial-input responses, completeness separation, uncertainty context, and policy-controlled recalculation | Mandate representation/borderline materiality, contract representations and task-specific input/output/compatibility criteria, final state aggregation, concurrent control, external effects, accounting, policy precedence, audit retention, propagation/reuse algorithms, exact recalculation triggers, repeated-change coordination, recomputation scheduling, and storage |
| Pack Lifecycle and AI Components | Pack principles/capabilities/versioned Evaluation plus ADR-053's conceptual separation of discovery/publication, adoption, validation, activation and execution authority | Remaining lifecycle/AI-component responsibility gaps, detailed loading/validation/activation and dependency-resolution contracts, compatibility methods, component invocation/result validation, visible model changes, packaging/integrity and enforcement mechanisms |
| Retrieval and Information Access | v0.8 composable logical capabilities, original/derived distinctions, context/Provenance and dependency-contract hand-off, explicit scope/coverage/limitations | Retrieval planning, ranking, indexing/query algorithms, storage/retrieval technology, detailed representations, and cache authorization/invalidation mechanisms |
| Security, Privacy, and Access | v0.8 shared Host authority with narrowing Pack restrictions, purpose-bound combination, protected metadata, separate external disclosure, revocation/derived lifecycle and permitted historical accountability | Concrete identity/authorization models, policy precedence/conflict resolution, restriction representations, cross-boundary/multi-user isolation, revocation/deletion propagation, retention/audit lifecycle, provider agreements/transfer mechanisms, and domain compliance |
| Human Review and Collaboration | v0.9 common review context with target-specific semantics, independent contributions/reconsideration, assignments, scoped authority/escalation and correction/new-Run boundaries; individual and team use | Target-specific states/criteria/eligibility, review-task representations, concurrency/conflict algorithms, assignment/notification, risk thresholds and voting/escalation/delegation mechanisms |
| Outputs and External Actions | v0.9 versioned drafts/releases, recipient/purpose-specific disclosure, Host-authorized actions, bounded autonomy, attempt/effect distinctions and safe retry/reconciliation responsibilities | Formats/rendering/templates/signatures, release-approval mechanisms, adapters/protocols, exact enforcement, idempotency/deduplication/transactions/delivery guarantees, effect verification/reconciliation/compensation and in-flight cancellation mechanisms |
| Evaluation Architecture | v0.10 component-to-workflow scopes, actual tested context, four perspectives, absolute/marginal composition basis, change/risk impact versus verification validity, plural references and incomplete-report context | Datasets/metrics/scoring/calibration, coverage/risk thresholds, impact algorithms, schedules, reference disputes and Board governance mechanisms; no universal score or normal-Run full-suite requirement |
| Community Registry and Exchange | v0.10 local-first optional Registries/Hub, publication/adoption/activation/trust distinctions, meaningful version/origin references, independent ratings/reports/Board statements/moderation, voluntary contributions and withdrawal | Protocols/namespaces/synchronization/federation/topology, artifact/signature/validation/installation/activation mechanisms, rating/moderation/appeal procedures and governance institutions |
| Operations and Diagnostics | v0.10 independent self-hosted/offline capability, honest connected-service limits, operational/analytical status separation, restricted diagnostics, safe recovery/continuation and updates | Logging/telemetry/alerts, authorization enforcement, retention/audit lifecycle, backups/restores/checkpoints/failover, restart/update coordination and external-effect reconciliation mechanisms; no guaranteed restoration or reversal |

These are logical areas, not a decision to create a service for each row. Their boundaries can be refined without replacing the established principles.

## Working Order

This is the earlier architecture documentation order. Current implementation
priorities follow the remediation plan linked above.

1. Source Ingestion and Document Processing: describe how inputs become traceable, usable content.
2. Analysis Runtime and Orchestration: v0.5/v0.6 foundations and the focused v0.7 contract/partial-input/uncertainty/recalculation decisions are documented. Detailed representations/mechanisms and remaining Pack Lifecycle/AI-component boundaries stay open. Continue platform coverage with the areas below.
3. Retrieval and Information Access, together with Security, Privacy, and Access: v0.8 conceptual boundaries and the six accepted decisions are documented. Detailed models, algorithms, representations, and enforcement remain open; continue with the remaining areas.
4. Human Review and Collaboration, Outputs, and External Actions: v0.9 conceptual responsibilities and eight decisions are documented. Detailed target semantics, workflows, authority representations and technical mechanisms remain open.
5. Evaluation, Community Registry/Exchange, and Operations/Diagnostics: v0.10 conceptual coverage and the nine accepted decisions are documented. Detailed methods and mechanisms remain open.
6. Next perform a platform-wide **v0.1–v0.10 completeness and contradiction review**, including Pack Lifecycle/AI Components, cross-component responsibility gaps and architecture-wide consistency. Conceptual publication/adoption/activation boundaries under ADR-053 do not complete those remaining lifecycle and AI-component responsibilities.
7. After that review, prioritize remaining conceptual work and detailed contracts, then determine MVP boundaries and implementation planning through their own decisions. v0.10 selects neither the MVP, development stack nor implementation roadmap.

The order reflects explanatory dependencies, not a mandatory runtime pipeline. Security, privacy, Provenance, and Evaluation requirements apply throughout; documenting them later does not exempt earlier components.

The separately documented [MVP1 Architecture Clarifications](../mvp1/README.md)
now record **MVP1-A/B/C and MVP1-D/E/F as Accepted, MVP1-scoped**. Their original
bounded fixture demonstration, admission and downstream usability obligations
remain in force. Those approvals do not settle general lifecycle/AI-component
mechanisms or require a full platform before the next useful investigation.

## A Consistent Deliverable for Each Area

Each conceptual area should describe purpose, inputs and outputs by role, responsibilities, boundaries, interactions, failure/uncertainty handling, cross-cutting constraints, and explicit OPEN QUESTIONS. Brief hypothetical examples can explain the model without establishing a pilot or format support commitment.

Only established or explicitly accepted architectural decisions belong in Accepted ADRs; the fourteen historical v0.5 decisions, seven v0.6 decisions (ADR-023 through ADR-029), five v0.7 ADRs (ADR-030 through ADR-034, covering nine owner decisions), six v0.8 ADRs (ADR-035 through ADR-040), eight v0.9 ADRs (ADR-041 through ADR-048), and nine v0.10 ADRs (ADR-049 through ADR-057) are explicitly indexed with current applicability. The separately accepted storage extension adds ADR-058 through ADR-061 without renumbering these revisions. The last three revisions map one owner decision to each new ADR. Owner identifiers such as 1C are revision-scoped; the [ADR index](decisions/README.md) distinguishes their mappings. Proposals, alternatives, and detailed implementation questions remain visibly distinct. No database, search/graph/vector product, programming language, framework, AI/cloud provider, storage product, deployment technology, licence, pricing, or business model is selected by this roadmap.

## Overall Architecture Coverage Check

Before entering detailed design, check that the documentation can explain:

- How public and private information enters the system and reaches analysis with origin and limitations intact.
- How tasks use Packs, components, selected information, and actual granted permissions.
- How processing, knowledge, Interpretation, review, and output responsibilities connect without a Core truth authority.
- How failures, partial results, mandate changes/new Runs, within-scope adaptations, reuse, and historical context remain traceable.
- How validated semantic contracts govern partial input and downstream consumption, how completeness differs from execution and evidential support, and how policy controls dependency-aware recalculation without changing old results.
- How retrieval coverage differs from requested scope and absence of evidence, how combined and derived information preserves restrictions, and how metadata and indirect inference avoid unauthorized disclosure.
- How current authorization governs later consumption, external AI disclosure, and reuse while revocation, applicable deletion, and permitted historical accountability remain distinct.
- How independent review and scoped determinations preserve disagreement, how corrections connect to new analytical Runs when material, and how single-user and multi-user operation retain the same boundaries.
- How output versions, authorized releases and actual external actions differ, and how unknown effects constrain repeated action without implying delivery or rollback guarantees.
- How simple human choices remain meaningful without requiring knowledge of graphs, cache invalidation, resource accounting, or other inspectable internal mechanisms.
- How quality is evaluated and how optional community exchange avoids automatic sharing.
- How multi-level Evaluation, focused re-evaluation and plural references preserve actual applicability without inherited verification or misleading comparison.
- How independent installations distinguish local availability from optional Registry/connected services, and how publication/adoption/activation preserve current Host authority.
- How permitted diagnostics, resources and recovery distinguish operational failure from analytical quality while preserving mandates, known completed work and uncertain external effects.
- Which decisions are accepted, which constraints describe the current model, and which choices remain OPEN QUESTION.

This check is input to the platform-wide completeness and contradiction review, not a declaration that overall coverage or production readiness has been established. Only after the remaining conceptual gaps are assessed should detailed contracts, MVP boundaries and implementation planning be prioritized. No bounded workflow or implementation is selected here.

## Open Questions

- **OPEN QUESTION:** Which detailed contracts and bounded workflow should be prioritised after the complete conceptual architecture is reviewed?
- **OPEN QUESTION:** Which Pack Lifecycle/AI Components and cross-component responsibility gaps remain after the platform-wide v0.1–v0.10 review? ADR-049 through ADR-057 complete the requested conceptual Evaluation, Community Exchange and Operations coverage without resolving all detailed contracts, mechanisms or lifecycle responsibilities.

v0.7 resolves the conceptual responsibilities explicitly stated in ADR-030 through ADR-034. Detailed dependency/output representations, task-specific partial-input/quality criteria, uncertainty extension and calibration methods, propagation/reuse algorithms, recomputation scheduling, and repeated-change coordination remain open, alongside the already deferred concurrency, external-effect, resource accounting, policy precedence, detailed review-governance mechanisms, audit retention, and storage/retrieval decisions.

v0.8 resolves the conceptual authority, information-combination, retrieval, coverage, external-processing, and revocation/lifecycle responsibilities in ADR-035 through ADR-040. Concrete permission models, policy algorithms, detailed revocation/deletion procedures and retention determinations, provider-specific arrangements, domain compliance requirements, schemas, APIs, and implementation technologies remain OPEN QUESTIONS. Historical non-decisions are resolved only to this conceptual extent; no final permission hierarchy or universal classification taxonomy is accepted.

v0.9 resolves only the review, collaboration, authority/escalation, correction, output/release/disclosure and action/effect responsibilities in ADR-041 through ADR-048. Detailed review task lifecycles, qualifications, target states, assignment/concurrency, risk/voting/delegation/escalation algorithms, release and action enforcement, effect verification/reconciliation and recovery mechanisms, interfaces, retention/deletion implementation and legal/regulatory determinations remain OPEN QUESTIONS. The platform is ready for subsequent conceptual work on Evaluation, Community Exchange, Operations and overall completeness; v0.9 does not declare that work complete or select a pilot or implementation stack.

v0.10 resolves the conceptual responsibilities in ADR-049 through ADR-057. Benchmark datasets/scoring, coverage/risk thresholds, re-evaluation impact methods, reference-dispute and Board procedures, rating/moderation rules, Registry namespaces/protocols/synchronization/federation, artifact formats/signatures/validation, detailed installation/activation/dependency resolution, isolation, identity/authorization enforcement, logging/telemetry, retention/audit lifecycle, backup/restore/failover/checkpointing, recovery/update coordination, idempotency/external reconciliation, hardware/runtime/storage/infrastructure, APIs/schemas, domain regulation, licensing and commercial arrangements remain OPEN QUESTIONS. They are not exemptions from accepted responsibilities. Remaining platform-wide completeness work, detailed contracts, MVP boundaries and implementation planning remain separate from this revision.

## Accepted Storage, Multimodal and Deployment Responsibilities

The [focused review](storage-architecture-review.md#formal-acceptance-and-consistency-verification) records formal project-owner acceptance of ADR-058 through ADR-061 after verification against merged PR #20 and bounded MVP1-08 PR #21 (then Draft, now merged). All four are **Accepted**. Earlier decisions and OPEN QUESTIONS retain their scope; no production readiness or implementation beyond a separately authorized profile follows from acceptance. Provisional Deployment and Storage Independence is consolidated into ADR-058 because ADR-055 already establishes offline/self-hosted independence; no ADR-062 is allocated.

| Area | Accepted architectural responsibility | Remaining design and verification |
| --- | --- | --- |
| Storage and portability | ADR-058: originals/metadata/derived/analytical/index roles, ownership, stable references, export/import and backend/deployment independence | Bounded contracts/IDs/export version, destination authority, migration/cutover tests; no mandated engine/provider |
| Multimodal assets | ADR-059: native representations, immutable captured bytes, integrity and original locations, safe processing | Initially supported profiles, locators, parser isolation/limits and adversarial/mapping tests |
| Workspace and tenant scope | ADR-060: trusted scope through storage, retrieval, caches, jobs, logs and recovery copies | Identity/operator trust, membership/collaboration, offline freshness and negative isolation tests |
| Persistence and lifecycle | ADR-061: commit/recovery, retention/deletion/backup expiry, permissible audit and resource accounting | Failure/durability model, retention authority/schedules, backup RPO/RTO, quotas and fault/restore/deletion tests |

Working order for this extension:

1. Owner disposition and four-record consolidation (review decision S1) are complete: ADR-058–061 are Accepted under the explicit approval recorded in the focused review.
2. Keep implementation mandates and exclusions separately authorized (S2), using the [local MVP1-08 persistence minimum](storage-architecture-review.md#mvp1-08-readiness-assessment) without importing later production recovery requirements. Merged PR #21 records the separately authorized bounded MVP1-08 implementation; this acceptance adds no implementation authority or MVP1-09 scope.
3. The bounded local profile's scope/authority, commit/failure contract and retention limits are recorded in the historical [MVP1-08 report](../archive/implementation/mvp1-08-local-persistence.md); resolve those obligations for each further enabled profile (S3–S5); backup/replica and hosted recovery controls/evidence are prerequisites when those capabilities are enabled.
4. Resolve identity/locations, quotas, export/import and processing profiles before their affected capabilities (S6–S9). Hosted backend, key custody and operational objectives require separate profile decisions/evidence (S10).
5. Implement only within each separately authorized mandate, then verify architectural requirements using profile-specific fault, isolation, lifecycle, portability and offline tests. Existing CI cannot establish unimplemented capabilities or untested guarantees.

**OPEN QUESTIONS:** The [prioritized issue and owner-decision register](storage-architecture-review.md#prioritized-unresolved-issues-and-owner-decisions) is the review checklist for this extension. Overall completeness review, Pack Lifecycle/AI Components, general Claim-writing policy and other previously deferred mechanisms remain on the roadmap; this focused review does not settle them. The local durability implementation and evidence are scoped in merged PR #21; its bounded original-store evidence does not establish complete persistent Run history, hosted isolation, production durability, backup recovery or secure deletion. The earlier PR #20 readiness assessment is historical and is preserved as such.

## Accepted Target Architecture Extension

The [target architecture overview](target-architecture.md) records owner acceptance of ADR-062 through ADR-065 (26 October 2026, documentation only). Number 062 is now allocated to research workspaces; the note above that no ADR-062 is allocated concerned the provisional deployment-independence record, which stays consolidated into ADR-058.

Priority for later operating modes (F3, [ADR-063](decisions/0063-configurable-public-data-access.md#priority)):

1. Reliable acquisition and storage of originals.
2. Traceable, evidence-based research.
3. Safe separation of public and private data.
4. Composable Packs and Evaluation.
5. Further operating modes, packages and services only as actually needed.

The shared online service is optional and not a prerequisite. No multi-tenant cloud platform, public API service or synchronization infrastructure is built now. This order is consistent with the [remediation plan](../archive/2026-11-dokumentanalyse/sanierungsplan.md) and does not replace it.
