# Architecture Development Roadmap

## Breadth Before Detailed Design

The agreed approach is to describe the whole platform conceptually before choosing pilots, detailed contracts, algorithms, formats, or implementation technologies. Source Ingestion and Document Processing use this approach in Architecture v0.4; Architecture v0.5 extends it to Analysis Runtime and Orchestration with explicitly accepted conceptual decisions. Architecture v0.6 decides the Run-boundary model and the semantic consequences of dependency changes together, while leaving technical invalidation mechanisms for later design. Its human-model simplification and mandate-bounded adaptation remain in force. Other areas will follow at the same level of abstraction.

This roadmap describes documentation work, not a deployment plan or a declaration that the platform is implemented. Existing Accepted ADRs remain in force except the explicitly scoped supersessions/refinements indexed for v0.6; historical records remain unchanged. OPEN QUESTIONS may remain unresolved when overall coverage is complete; not every future feature needs a final algorithm before detailed design can start.

## Human Mental Model before Internal Detail

Simple for humans, precise internally: describe goals, analytical scope/capabilities, important permissions/external services, resource ranges, outcomes, and limitations in understandable terms. Inspectability does not imply mandatory exposure of internal complexity. Runtime graphs, dependencies, concurrency, reuse/invalidation, Retry, and accounting remain internal architectural responsibilities, not a normal user workflow or a UI design. A mandate-changing modification starts a new Run; dependency-aware validity for future reuse and selective/deferred recomputation are decided in ADR-029 and handled internally without rewriting historical artifacts.

## Coverage and Next Areas

| Area | Current coverage | Next conceptual work |
| --- | --- | --- |
| Vision and principles | v0.1 foundation plus v0.6 simple-for-humans/precise-internally principle | Preserve the goals and boundaries across later revisions |
| Knowledge Architecture | v0.3 model, history, uncertainty, and open contracts | Preserve existing questions; revisit detailed contracts after platform coverage |
| Intelligence Pack model | v0.2 model with v0.3 clarifications and v0.5 execution/output boundaries | Preserve single-Pack characteristics, composition, and authority boundaries |
| Source Ingestion and Document Processing | v0.4 conceptual input-to-analysis path for document, record/dataset, media, and composite input | Carry open resource/locator representations, lineage and near-duplicate handling, integrity/authenticity mechanisms, multimodal processing, Fragment/Chunk roles, and restriction propagation into later detail work |
| Analysis Runtime and Orchestration | v0.5 graph/Attempt, partial-success, Retry, autonomy, Provenance foundation; v0.6 immutable mandate, new linked Runs, in-scope adaptation, resource ranges, and ADR-029 contextual staleness/dependency-aware reuse or selective recomputation | Mandate representation/borderline materiality, full dependency/partial-input contracts, concurrent/in-flight control, external-effect mechanisms, accounting/reservations, audit retention, detailed dependency contracts/propagation algorithms, cache invalidation implementation, recomputation policy/scheduling, and storage mechanisms |
| Pack Lifecycle and AI Components | Pack principles, capabilities, and versioned Evaluation | Loading/validation/activation boundaries, compatibility, component invocation, result validation, and visible model changes |
| Retrieval and Information Access | Analysis hand-off and Provenance requirements | Authorised selection of originals/derived content/knowledge, temporal and task scope, result context, and completeness limits |
| Security, Privacy, and Access | Host grants and private-by-default principles | Actors and boundaries, permission scope, propagation and combination of access/usage/disclosure/redistribution/retention constraints for originals and derived results, external processing, withdrawal, deletion, and audit |
| Human Review and Collaboration | v0.3 reviewed knowledge/history plus v0.5 immutable Findings, append-only Assessments, scoped Resolutions, and configurable authority | Review-task/collaboration contracts, risk and eligibility policy, escalation, competing scoped authority, and wider knowledge-review procedures |
| Outputs and External Actions | Recommendations, drafts, and explicit action authorisation | Result boundaries, citations, export/disclosure, release/review context, and separation of suggestions from actions |
| Evaluation Architecture | Benchmark/review perspectives and scoped composition quality | Evaluation workflow, reference data, comparison/reporting responsibilities, incomplete runs, and interactions with development |
| Community Registry and Exchange | Publication, forks, and plural Boards | Discovery/distribution/exchange boundaries, public versus private artefacts, scoped claims of quality, and contribution paths |
| Operations and Diagnostics | Failure visibility and versioned run context | Operational versus analytical failure, resource visibility, recoverability, and privacy-preserving diagnosis |

These are logical areas, not a decision to create a service for each row. Their boundaries can be refined without replacing the established principles.

## Working Order

1. Source Ingestion and Document Processing: describe how inputs become traceable, usable content.
2. Analysis Runtime and Orchestration: v0.5 foundation and v0.6 simplification are documented; remaining Pack Lifecycle/AI-component and runtime contracts stay open. Next continue platform coverage with the areas below.
3. Retrieval and Information Access, together with Security, Privacy, and Access boundaries.
4. Human Review and Collaboration, Outputs, and External Actions.
5. Evaluation workflows, Community Registry/Exchange, and Operations/Diagnostics.
6. Review the complete platform map, then move into prioritised detailed contracts and implementation planning.

The order reflects explanatory dependencies, not a mandatory runtime pipeline. Security, privacy, Provenance, and Evaluation requirements apply throughout; documenting them later does not exempt earlier components.

## A Consistent Deliverable for Each Area

Each conceptual area should describe purpose, inputs and outputs by role, responsibilities, boundaries, interactions, failure/uncertainty handling, cross-cutting constraints, and explicit OPEN QUESTIONS. Brief hypothetical examples can explain the model without establishing a pilot or format support commitment.

Only established or explicitly accepted architectural decisions belong in Accepted ADRs; the fourteen historical v0.5 decisions and seven v0.6 decisions (ADR-023 through ADR-029) are explicitly indexed with current applicability. Proposals, alternatives, and detailed implementation questions remain visibly distinct. No database, search/graph/vector product, programming language, framework, AI/cloud provider, storage product, deployment technology, licence, pricing, or business model is selected by this roadmap.

## Overall Architecture Coverage Check

Before entering detailed design, check that the documentation can explain:

- How public and private information enters the system and reaches analysis with origin and limitations intact.
- How tasks use Packs, components, selected information, and actual granted permissions.
- How processing, knowledge, Interpretation, review, and output responsibilities connect without a Core truth authority.
- How failures, partial results, mandate changes/new Runs, within-scope adaptations, reuse, and historical context remain traceable.
- How simple human choices remain meaningful without requiring knowledge of graphs, cache invalidation, resource accounting, or other inspectable internal mechanisms.
- How quality is evaluated and how optional community exchange avoids automatic sharing.
- Which decisions are accepted, which constraints describe the current model, and which choices remain OPEN QUESTION.

Meeting this check means conceptual coverage, not production readiness or resolution of every detail. The next stage can then choose a bounded workflow and make the decisions needed to implement and evaluate it.

## Open Questions

- **OPEN QUESTION:** Which detailed contracts and bounded workflow should be prioritised after the complete conceptual architecture is reviewed?
- **OPEN QUESTION:** How should remaining overlapping responsibilities be formalised across runtime, retrieval, security, review, and Evaluation?
