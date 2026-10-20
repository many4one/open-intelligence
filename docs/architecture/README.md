# Open Intelligence – Architecture v0.8

Status: architectural documentation draft. This architecture describes domain boundaries and responsibilities; it does not prescribe implementation technologies.

## Revision Scope

v0.1 established the Vision and Core Concepts; v0.2 refined the Intelligence Pack model; v0.3 defined the Knowledge Architecture; v0.4 added heterogeneous Source Ingestion and Document Processing. v0.5 established Analysis Runtime and Orchestration and fourteen Accepted decisions, ADR-009 through ADR-022. Those records and the `docs/architecture-v0.5` branch preserve the historical v0.5 state.

Architecture v0.6 decides the Run-boundary model and the semantic consequences of dependency changes together, while leaving technical invalidation mechanisms for later design. It preserves the focused simplification: simple for humans, precise internally; one immutable analytical mandate per started Run; adaptive execution within that mandate; meaningful human control with optional technical inspection; valid internal reuse; understandable resource ranges/exploration policies; and dependency-aware contextual staleness. ADR-023 through ADR-029 record these decisions. ADR-024 partially supersedes ADR-009/019's in-Run analytical revisions, ADR-025 replaces ADR-010/017's analytical-revision bookkeeping while retaining validation and bounded expansion, and ADR-026 refines ADR-018's presentation. [ADR-029](decisions/0029-dependency-aware-stale-and-invalidation-semantics.md) constrains reuse through relevant dependencies, preserves immutable historical outputs, and distinguishes stale from superseded or failed. The [ADR index](decisions/README.md) identifies current applicability without rewriting historical v0.5 ADRs.

Architecture v0.7 extends the merged v0.6 baseline with **Dependency Contracts, Partial Inputs, Structured Uncertainty, and Dependency-Aware Recalculation**. Nine accepted owner decisions map to five new Accepted ADRs: [ADR-030: Dependency and Output Contracts](decisions/0030-dependency-and-output-contracts.md), [ADR-031: Adaptive Partial-Input Execution](decisions/0031-adaptive-partial-input-execution.md), [ADR-032: Completeness and Execution Outcome Separation](decisions/0032-completeness-and-execution-outcome-separation.md), [ADR-033: Structured Uncertainty and Domain Extensions](decisions/0033-structured-uncertainty-and-domain-extensions.md), and [ADR-034: Dependency-Aware Recalculation Control](decisions/0034-dependency-aware-recalculation-control.md). ADR-001 through ADR-029 remain unchanged. Contract and recalculation responsibilities are now decided conceptually; detailed representations, algorithms, and mechanisms remain open. The [Runtime reference](analysis-runtime-and-orchestration.md#accepted-v07-decisions-and-owner-decision-traceability) provides the full nine-decision mapping and hypothetical examples.

Architecture v0.8 extends the merged v0.7 baseline with **Retrieval, Information Access, Security and Privacy Boundaries**. Six accepted owner decisions map to [ADR-035 through ADR-040](decisions/README.md#architecture-v08-retrieval-information-access-security-and-privacy-decisions): Host-controlled access with Pack restrictions (1C), purpose-bound information combination (2C), composable retrieval (3B), explicit coverage and limitations (4B), controlled external AI processing (5C), and revocation-aware access and derived information lifecycle (6C). ADR-001 through ADR-034 remain unchanged. Current applicability is recorded in the index; no earlier accepted constraint is silently reinterpreted or superseded.

The Claim/Evidence foundation, truth-neutral Core, Pack model, non-destructive outputs, partial-success semantics, Retry/Attempt distinction, mandatory Provenance, independent Assessments/Resolutions, privacy, and scoped Evaluation remain in force. Historical analytical integrity does not grant continued access or retention contrary to applicable deletion requirements. No application code, UI specification, implementation technology, detailed schema/API, licensing choice, pricing, or business model is introduced.

## Architecture Development Approach

The agreed approach is breadth before detail: first describe the complete platform at component and responsibility level, then prioritise detailed contracts, pilot scope, algorithms, and implementation decisions. The [Architecture Roadmap](architecture-roadmap.md) records coverage, the next areas, and the conceptual coverage check. Remaining OPEN QUESTIONS do not imply that every later feature must be fully specified now.

The [Source Ingestion and Document Processing](source-ingestion-and-document-processing.md) document describes upload and URL/API acquisition of document, record/dataset, media, and composite input; original capture and integrity; lineage and near-duplicates; compound relationships; multimodal and privacy transformations; Fragments/Chunks and location mappings; quality; usage/disclosure restrictions; and analysis hand-off. No universal Document or text conversion is required. It does not commit to supported formats, a pilot, connector products, or a chunking implementation.

The [Analysis Runtime and Orchestration](analysis-runtime-and-orchestration.md) document retains immutable mandates and append-only execution history while defining validated semantic contracts, authorized partial-input adaptation, separate execution/fulfillment/coverage/support/review dimensions, structured uncertainty, and recalculation control. A mandate-changing modification starts a new linked Run; authorized adaptation may continue within the current Run. Relevant dependencies govern compatible reuse and selective/deferred recomputation without rewriting history. New Run does not mean recompute everything, and inspectability does not imply mandatory exposure of internal complexity. Finding does not replace Claim or Interpretation; scoped Resolutions do not establish Core truth. No application code is introduced.

[Retrieval and Information Access](retrieval-and-information-access.md) defines composable selection across originals, derived content, knowledge, and historical analysis, with provenance, requested versus examined scope, and restricted coverage reporting. [Security, Privacy, and Access](security-privacy-and-access.md) is the shared conceptual authority reference for Host grants, narrowing Pack restrictions, purpose-bound combination, external disclosure, and revocation. Retrieval consumes these authorization constraints; it creates neither permissions nor analytical truth. Hypothetical corporate investigation, external AI, revocation, and incomplete-search examples explain the boundaries without adding policy decisions.

## Decision Categories

- **Accepted Architecture Decisions:** The indexed ADRs record already decided principles; they do not settle questions outside their stated scope.
- **Current architectural model and constraints:** The documents describe those principles, conceptual dependencies, and hypothetical workflows without prescribing implementation.
- **Explicit OPEN QUESTIONS:** Unresolved choices are not accepted decisions, permission grants, or implementation assumptions.

## Reading Guide

1. [Vision](vision.md): goals, principles, and scope.
2. [Overall Architecture](overall-architecture.md): components and information flow.
3. [Core Concepts](core-concepts.md): domain-neutral information model; [Knowledge Architecture](knowledge-architecture.md): the detailed v0.3 epistemic and analytical model.
4. [Provenance and Evidence](provenance-evidence.md): Evidence chains, source locations, and reproducibility.
5. [Intelligence Packs](intelligence-packs.md): domain knowledge, Discovery, and versioning; [Intelligence Pack Model](intelligence-pack-model.md): the v0.2 Pack model with later knowledge/composition clarifications and v0.7 validated dependency/output-contract responsibilities.
6. [Evaluation System](evaluation-system.md): quality, review, and learning from errors.
7. [Community Registry](community-registry.md): publication, comparison, and open governance.
8. [Architecture Decision Records](decisions/README.md): index of accepted decisions and the process for future decisions.
9. [Source Ingestion and Document Processing](source-ingestion-and-document-processing.md): the complete conceptual input-to-analysis path in v0.4.
10. [Analysis Runtime and Orchestration](analysis-runtime-and-orchestration.md): execution, contracts, partial inputs, completeness, uncertainty, recalculation control, examples, and decision traceability over the v0.5/v0.6 foundations.
11. [Retrieval and Information Access](retrieval-and-information-access.md): composable retrieval, provenance, coverage, and downstream usability.
12. [Security, Privacy, and Access](security-privacy-and-access.md): the common authority boundary, combination, external processing, and information lifecycle.
13. [Architecture Roadmap](architecture-roadmap.md): platform coverage and subsequent conceptual work.

The main running example is an **EU Funding Intelligence Pack**. v0.3 also uses investigative / corporate network analysis to illustrate identity, contradictory Claims, Relationships, and temporal knowledge. All examples are hypothetical; funding examples do not constitute funding advice.

`OPEN QUESTION` marks an explicitly unresolved architectural question. The principles and domain boundaries of this draft must be distinguished from future ADRs and technical decisions. Databases, programming languages, frameworks, container technologies, Vector Stores, graph databases, AI providers, cloud providers, and isolation or sandboxing implementations remain undecided.
