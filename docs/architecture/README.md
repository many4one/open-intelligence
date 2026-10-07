# Open Intelligence – Architecture v0.5

Status: architectural documentation draft. This architecture describes domain boundaries and responsibilities; it does not prescribe implementation technologies.

## Revision Scope

Architecture v0.3 extended v0.1 and v0.2 with the Knowledge Architecture. Architecture v0.4 adds the conceptual Source Ingestion and Document Processing path and a roadmap for completing platform-wide conceptual coverage before detailed design. v0.1 established the principles and Core Concepts; v0.2 refined the Intelligence Pack model. Architecture v0.5 adds Analysis Runtime and Orchestration: Request/Plan/Run semantics, dependency-graph execution, controlled planning and intervention, budgets, partial outcomes, mandatory Provenance, and separate Assessments/Resolutions. Their historical scope and decisions remain in force. The Vision retains its v0.1 scope with a Claim-responsibility clarification. Updated documents retain the v0.3 clarifications and v0.4 acquisition/processing overview, with v0.5 runtime and review cross-references. The ADR index preserves ADR-001 through ADR-008 and records the fourteen explicitly accepted v0.5 decisions as ADR-009 through ADR-022 (AR-05-01 through AR-05-14).

The [Intelligence Pack Model](intelligence-pack-model.md) retains the v0.2 extension and its review against v0.1, with v0.3 clarifications. The [Knowledge Architecture](knowledge-architecture.md) defines the Claim/Evidence foundation, projections, identity, time, uncertainty, competing Interpretations, and general/specialised analysis, and includes the v0.3 architectural review. No application code, Pack Builder UI, technology selection, licensing choice, or business model is introduced.

## Architecture Development Approach

The agreed approach is breadth before detail: first describe the complete platform at component and responsibility level, then prioritise detailed contracts, pilot scope, algorithms, and implementation decisions. The [Architecture Roadmap](architecture-roadmap.md) records coverage, the next areas, and the conceptual coverage check. Remaining OPEN QUESTIONS do not imply that every later feature must be fully specified now.

The [Source Ingestion and Document Processing](source-ingestion-and-document-processing.md) document describes upload and URL/API acquisition of document, record/dataset, media, and composite input; original capture and integrity; lineage and near-duplicates; compound relationships; multimodal and privacy transformations; Fragments/Chunks and location mappings; quality; usage/disclosure restrictions; and analysis hand-off. No universal Document or text conversion is required. It does not commit to supported formats, a pilot, connector products, or a chunking implementation.

The [Analysis Runtime and Orchestration](analysis-runtime-and-orchestration.md) document distinguishes immutable Run definitions from appended execution history and validated Plan Revisions. Finding is an analytical-output concept, not a replacement for Claim or Interpretation. Scoped organizational/workflow Resolutions do not establish universal Core truth. No application code is introduced.

## Decision Categories

- **Accepted Architecture Decisions:** The indexed ADRs record already decided principles; they do not settle questions outside their stated scope.
- **Current architectural model and constraints:** The documents describe those principles, conceptual dependencies, and hypothetical workflows without prescribing implementation.
- **Explicit OPEN QUESTIONS:** Unresolved choices are not accepted decisions, permission grants, or implementation assumptions.

## Reading Guide

1. [Vision](vision.md): goals, principles, and scope.
2. [Overall Architecture](overall-architecture.md): components and information flow.
3. [Core Concepts](core-concepts.md): domain-neutral information model; [Knowledge Architecture](knowledge-architecture.md): the detailed v0.3 epistemic and analytical model.
4. [Provenance and Evidence](provenance-evidence.md): Evidence chains, source locations, and reproducibility.
5. [Intelligence Packs](intelligence-packs.md): domain knowledge, Discovery, and versioning; [Intelligence Pack Model](intelligence-pack-model.md): the v0.2 Pack model with v0.3 knowledge/composition clarifications and the v0.5 runtime contract.
6. [Evaluation System](evaluation-system.md): quality, review, and learning from errors.
7. [Community Registry](community-registry.md): publication, comparison, and open governance.
8. [Architecture Decision Records](decisions/README.md): index of accepted decisions and the process for future decisions.
9. [Source Ingestion and Document Processing](source-ingestion-and-document-processing.md): the complete conceptual input-to-analysis path in v0.4.
10. [Analysis Runtime and Orchestration](analysis-runtime-and-orchestration.md): the v0.5 normative decisions, conceptual domain model, runtime behavior, human control, failures, Provenance, and future questions.
11. [Architecture Roadmap](architecture-roadmap.md): platform coverage and subsequent conceptual work.

The main running example is an **EU Funding Intelligence Pack**. v0.3 also uses investigative / corporate network analysis to illustrate identity, contradictory Claims, Relationships, and temporal knowledge. All examples are hypothetical; funding examples do not constitute funding advice.

`OPEN QUESTION` marks an explicitly unresolved architectural question. The principles and domain boundaries of this draft must be distinguished from future ADRs and technical decisions. Databases, programming languages, frameworks, container technologies, Vector Stores, graph databases, AI providers, cloud providers, and isolation or sandboxing implementations remain undecided.
