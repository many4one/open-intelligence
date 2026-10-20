# Architecture Development Roadmap

## Breadth Before Detailed Design

The agreed approach is to describe the whole platform conceptually before choosing pilots, detailed contracts, algorithms, formats, or implementation technologies. Source Ingestion and Document Processing use this approach in Architecture v0.4; Architecture v0.5 extends it to Analysis Runtime and Orchestration with explicitly accepted conceptual decisions. Architecture v0.6 decides the Run-boundary model and the semantic consequences of dependency changes together, while leaving technical invalidation mechanisms for later design. Its human-model simplification and mandate-bounded adaptation remain in force. Other areas will follow at the same level of abstraction.

Architecture v0.7 adds explicitly accepted conceptual dependency/output contracts, authorized partial-input handling, separate outcome/completeness dimensions, structured uncertainty with domain extensions, and policy-controlled recalculation in ADR-030 through ADR-034. This focused extension resolves responsibilities, not formats or implementation; it does not complete the other platform areas.

Architecture v0.8 documents [Retrieval and Information Access](retrieval-and-information-access.md) together with [Security, Privacy, and Access](security-privacy-and-access.md). ADR-035 through ADR-040 record the six accepted decisions on Host authority and Pack restrictions, purpose-bound combination, composable retrieval, explicit coverage/limitations, external AI processing, and revocation-aware information lifecycle. These establish conceptual responsibilities across existing components; they do not specify enforcement or retrieval implementations.

Architecture v0.9 documents [Human Review and Collaboration](human-review-and-collaboration.md) and [Outputs and External Actions](outputs-and-external-actions.md). ADR-041 through ADR-048 establish extensible target-specific review, independent collaboration, scoped Resolution/escalation, correction/new-Run boundaries, versioned releases, purpose-bound disclosure, bounded action authority and effect-aware retry safety. These extend ADR-020/021/022/024 and the v0.8 information-use boundary without selecting detailed workflows, governance algorithms or implementation mechanisms.

This roadmap describes documentation work, not a deployment plan or a declaration that the platform is implemented. Existing Accepted ADRs remain in force except the explicitly scoped supersessions/refinements indexed for v0.6 and the compatible extensions indexed for v0.7/v0.8/v0.9; historical ADR-001 through ADR-040 remain unchanged in v0.9. OPEN QUESTIONS may remain unresolved when overall coverage is complete; not every future feature needs a final algorithm before detailed design can start.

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
| Pack Lifecycle and AI Components | Pack principles, capabilities, and versioned Evaluation | Loading/validation/activation boundaries, compatibility, component invocation, result validation, and visible model changes |
| Retrieval and Information Access | v0.8 composable logical capabilities, original/derived distinctions, context/Provenance and dependency-contract hand-off, explicit scope/coverage/limitations | Retrieval planning, ranking, indexing/query algorithms, storage/retrieval technology, detailed representations, and cache authorization/invalidation mechanisms |
| Security, Privacy, and Access | v0.8 shared Host authority with narrowing Pack restrictions, purpose-bound combination, protected metadata, separate external disclosure, revocation/derived lifecycle and permitted historical accountability | Concrete identity/authorization models, policy precedence/conflict resolution, restriction representations, cross-boundary/multi-user isolation, revocation/deletion propagation, retention/audit lifecycle, provider agreements/transfer mechanisms, and domain compliance |
| Human Review and Collaboration | v0.9 common review context with target-specific semantics, independent contributions/reconsideration, assignments, scoped authority/escalation and correction/new-Run boundaries; individual and team use | Target-specific states/criteria/eligibility, review-task representations, concurrency/conflict algorithms, assignment/notification, risk thresholds and voting/escalation/delegation mechanisms |
| Outputs and External Actions | v0.9 versioned drafts/releases, recipient/purpose-specific disclosure, Host-authorized actions, bounded autonomy, attempt/effect distinctions and safe retry/reconciliation responsibilities | Formats/rendering/templates/signatures, release-approval mechanisms, adapters/protocols, exact enforcement, idempotency/deduplication/transactions/delivery guarantees, effect verification/reconciliation/compensation and in-flight cancellation mechanisms |
| Evaluation Architecture | Benchmark/review perspectives and scoped composition quality | Evaluation workflow, reference data, comparison/reporting responsibilities, incomplete runs, and interactions with development |
| Community Registry and Exchange | Publication, forks, and plural Boards | Discovery/distribution/exchange boundaries, public versus private artefacts, scoped claims of quality, and contribution paths |
| Operations and Diagnostics | Failure visibility and versioned run context | Operational versus analytical failure, resource visibility, recoverability, and privacy-preserving diagnosis |

These are logical areas, not a decision to create a service for each row. Their boundaries can be refined without replacing the established principles.

## Working Order

1. Source Ingestion and Document Processing: describe how inputs become traceable, usable content.
2. Analysis Runtime and Orchestration: v0.5/v0.6 foundations and the focused v0.7 contract/partial-input/uncertainty/recalculation decisions are documented. Detailed representations/mechanisms and remaining Pack Lifecycle/AI-component boundaries stay open. Continue platform coverage with the areas below.
3. Retrieval and Information Access, together with Security, Privacy, and Access: v0.8 conceptual boundaries and the six accepted decisions are documented. Detailed models, algorithms, representations, and enforcement remain open; continue with the remaining areas.
4. Human Review and Collaboration, Outputs, and External Actions: v0.9 conceptual responsibilities and eight decisions are documented. Detailed target semantics, workflows, authority representations and technical mechanisms remain open.
5. Evaluation workflows, Community Registry/Exchange, and Operations/Diagnostics.
6. Review the complete platform map, then move into prioritised detailed contracts and implementation planning.

The order reflects explanatory dependencies, not a mandatory runtime pipeline. Security, privacy, Provenance, and Evaluation requirements apply throughout; documenting them later does not exempt earlier components.

## A Consistent Deliverable for Each Area

Each conceptual area should describe purpose, inputs and outputs by role, responsibilities, boundaries, interactions, failure/uncertainty handling, cross-cutting constraints, and explicit OPEN QUESTIONS. Brief hypothetical examples can explain the model without establishing a pilot or format support commitment.

Only established or explicitly accepted architectural decisions belong in Accepted ADRs; the fourteen historical v0.5 decisions, seven v0.6 decisions (ADR-023 through ADR-029), five v0.7 ADRs (ADR-030 through ADR-034, covering nine owner decisions), six v0.8 ADRs (ADR-035 through ADR-040, covering six owner decisions), and eight v0.9 ADRs (ADR-041 through ADR-048, covering eight owner decisions) are explicitly indexed with current applicability. Owner identifiers such as 1C are revision-scoped; the [ADR index](decisions/README.md) distinguishes their mappings. Proposals, alternatives, and detailed implementation questions remain visibly distinct. No database, search/graph/vector product, programming language, framework, AI/cloud provider, storage product, deployment technology, licence, pricing, or business model is selected by this roadmap.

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
- Which decisions are accepted, which constraints describe the current model, and which choices remain OPEN QUESTION.

Meeting this check means conceptual coverage, not production readiness or resolution of every detail. The next stage can then choose a bounded workflow and make the decisions needed to implement and evaluate it.

## Open Questions

- **OPEN QUESTION:** Which detailed contracts and bounded workflow should be prioritised after the complete conceptual architecture is reviewed?
- **OPEN QUESTION:** Which detailed cross-component contracts and remaining Evaluation, Community Exchange and Operations responsibilities should be formalised next? v0.8/v0.9 establish shared information-use, review, release and action boundaries; detailed enforcement and collaboration mechanisms remain open.

v0.7 resolves the conceptual responsibilities explicitly stated in ADR-030 through ADR-034. Detailed dependency/output representations, task-specific partial-input/quality criteria, uncertainty extension and calibration methods, propagation/reuse algorithms, recomputation scheduling, and repeated-change coordination remain open, alongside the already deferred concurrency, external-effect, resource accounting, policy precedence, detailed review-governance mechanisms, audit retention, and storage/retrieval decisions.

v0.8 resolves the conceptual authority, information-combination, retrieval, coverage, external-processing, and revocation/lifecycle responsibilities in ADR-035 through ADR-040. Concrete permission models, policy algorithms, detailed revocation/deletion procedures and retention determinations, provider-specific arrangements, domain compliance requirements, schemas, APIs, and implementation technologies remain OPEN QUESTIONS. Historical non-decisions are resolved only to this conceptual extent; no final permission hierarchy or universal classification taxonomy is accepted.

v0.9 resolves only the review, collaboration, authority/escalation, correction, output/release/disclosure and action/effect responsibilities in ADR-041 through ADR-048. Detailed review task lifecycles, qualifications, target states, assignment/concurrency, risk/voting/delegation/escalation algorithms, release and action enforcement, effect verification/reconciliation and recovery mechanisms, interfaces, retention/deletion implementation and legal/regulatory determinations remain OPEN QUESTIONS. The platform is ready for subsequent conceptual work on Evaluation, Community Exchange, Operations and overall completeness; v0.9 does not declare that work complete or select a pilot or implementation stack.
