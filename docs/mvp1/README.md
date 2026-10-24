# Open Intelligence – Pre-MVP1 Architecture Clarifications

Decision status: **MVP1-A/B/C are Accepted — MVP1 scope only**, each explicitly approved by the project owner without substantive architectural changes. **MVP1-D/E/F remain Accepted — MVP1 scope only**, by owner decisions **1B / 2D / 3C**.

This area records a minimal, domain-independent MVP1 decision basis over Architecture v0.1–v0.10. Keep accepted platform principles, accepted MVP1-specific decisions, bounded implementation contracts, implementation choices and explicit OPEN QUESTIONS distinct. A/B/C approval does not accept unresolved platform-wide mechanisms. This task finalizes documentation only; it implements no functional behavior.

## Current development phase

This area preserves the earlier MVP1 decision and first-fixture basis. Current
implementation priorities follow [Investigation-Driven Development](../development/investigation-driven-development.md)
and [Investigation 001](../investigations/INV-001-tether-devasini.md); source
selection and investigation execution remain pending. MVP1-01–08 are now merged,
and ADR-058–061 are Accepted; the earlier decision context below is preserved.
See the [current implementation table](../../README.md#current-implementation-status)
for available capabilities and limitations. IDD does not supersede these accepted
MVP1 contracts or the platform architecture.

## Reading Guide

- [Decision Records](decision-records.md): individual approvals for MVP1-A/B/C and unchanged accepted MVP1-D/E/F, with rationale, constraints and unresolved questions.
- [First Analysis Mandate](first-analysis-mandate.md): two authorized local fixture documents, immutable Run scope, selected deterministic capability, resource limits, coverage and fulfillment conditions.
- [First Analysis Contracts](first-analysis-contracts.md): minimum acquisition, proposal, admission, assessment, consumption and presentation responsibilities.
- [Implementation Readiness](implementation-readiness.md): architectural cross-check, observable acceptance criteria and the boundary between implementation readiness and actual execution prerequisites.
- [Architecture Clarifications](architecture-clarifications.md): combined demonstration, layered Evidence assessment, consumer-contract boundary and two-document example.
- [Architecture Roadmap](../architecture/architecture-roadmap.md) and [accepted ADR index](../architecture/decisions/README.md): broader open work and unchanged platform decisions ADR-001 through ADR-057.

## Owner Decisions

| Record | Owner decision | Status and scope | Responsibility |
| --- | --- | --- | --- |
| MVP1-A | Explicit individual owner approval | **Accepted — MVP1 scope only** | Explicit Claim-proposal production and controlled knowledge admission |
| MVP1-B | Explicit individual owner approval | **Accepted — MVP1 scope only** | Minimal explicit local Pack selection and execution responsibilities |
| MVP1-C | Explicit individual owner approval | **Accepted — MVP1 scope only** | Replaceable local AI boundary and validated outputs |
| MVP1-D | **1B**, unchanged | **Accepted — MVP1 scope only** | First end-to-end demonstration using two authorized documents and potentially conflicting Claims |
| MVP1-E | **2D**, unchanged | **Accepted — MVP1 scope only** | Mandatory structural/reference validation, optional separately attributable AI semantic assessment and optional human review |
| MVP1-F | **3C**, unchanged | **Accepted — MVP1 scope only** | Downstream usability determined by the validated mandate, the consumer's effective contract, actual Evidence limitations and current authorization |

The General Intelligence Pack remains separate from the Core, explicitly selected and Host-authorized. It gains neither special knowledge/execution authority nor unrestricted access. Claims, Evidence, Findings, Interpretations, human review and scoped Resolution retain their established meanings; no single mutable truth or trust status combines them. ADR-001 through ADR-057 and the platform ADR index remain unchanged, with no ADR-058 or higher created.

## First Demonstration and Validation Boundaries

MVP1-D identifies the first demonstration: capture two authorized source versions and their locations, extract attributable proposals through a selected local General Intelligence Pack and authorized AI capability, validate structure/references, preserve Evidence and Provenance, admit permitted Claims, and identify a possible contradiction through permitted analysis. The user sees both Claims, their actual references, uncertainty, validation limitations and relevant disagreement. Different meanings such as founding versus incorporation must not be presented as proven factual conflict or a verdict that either source is correct.

Under MVP1-E, a valid/admissible reference is necessary at the admission boundary and is not proof of semantic support. A logically distinct optional AI assessment records its own context and result; using the same model again is not independent model corroboration, independent Evidence or statistical independence. Optional human review retains separate attributable history. Missing or unperformed assessment is not a pass, and disagreements remain visible. Neither optional layer is universally mandatory; a particular consumer may require further assessment or review under MVP1-F.

Knowledge admission is separate from downstream usability. An exploratory consumer may use preliminary assertions only where its validated contract expressly permits qualified use. A consumer requiring established support cannot silently accept an unsupported assertion, missing assessment or invalid reference as satisfying that requirement. Optional/partial-input allowances cannot weaken binding requirements or authorization. Actual limitations travel into downstream results; technical success does not imply completeness, verified analysis, human acceptance or Resolution.

The [readiness criteria](implementation-readiness.md#observable-acceptance-criteria) make the observable responsibilities and failure/limitation cases concrete, without implementing tests or a workflow. Two documents define this demonstration, not modality-specific Core or Runtime contracts; future records, datasets, images and media remain possible. No platform-wide format, parser, OCR engine, model or runtime is chosen. Deterministic adapters can exercise the conceptual behavior before real AI is available, with identifiable test context and no claim of validated real-model performance.

## Before the First Implementation Increment

The earlier A/B/C-disposition, bounded-contract and acceptance-detail gaps are addressed for the first deterministic-adapter increment:

1. A/B/C each have explicit owner approval, individually recorded in the decision records. D/E/F retain their existing decisions.
2. The first mandate and contracts identify the authorized purpose, two local source versions/locations, actual-version binding obligations, deterministic fixture context, capabilities/resources, proposal/admission checks, exploratory versus stricter consumption, required/optional/conditional inputs, partial-work limits and visible outputs.
3. AC-01 through AC-18 define observable baseline, failure, restriction, support, partial-input, attribution, Run-change and Evaluation boundaries. They are future acceptance criteria, not implemented tests or evidence of successful analysis.

The documentation basis is ready for a separately scoped deterministic-adapter implementation task. Starting an actual Run will still require implemented components, concrete source and executable version/configuration bindings, enforceable contracts/resources and current authorization. Design profile labels must not impersonate executable Pack/model versions. These are execution prerequisites, not an identified contradiction or a requirement to resolve all platform-wide questions.

The completed [MVP1-01 bootstrap](../implementation/mvp1-01-bootstrap.md) and existing CI remain unchanged. Its report records the earlier prerequisite state at the time of that task; the current status is recorded here and in the readiness review. Bootstrap startup/build/smoke success does not establish analytical acceptance. Functional implementation remains outside this documentation task.

## Questions That Can Remain Deferred

Full-platform Claim-writing authority, complete Claim/Evidence and contract schemas, advanced deduplication, domain-specific acceptance/review policy, general Pack packaging/installation/integrity/dependency resolution/activation/isolation/updates, universal selection or truth/quality scales, and detailed AI orchestration remain OPEN QUESTIONS. The increment needs only its bounded contracts; these broader mechanisms are not all prerequisites for starting it.

An identifiable deterministic test adapter may support later development without a large local model. It exercises contracts and validation without claiming unprovided AI capabilities or real-model quality. Actual model/runtime selection, capable model hardware, prompt/generation techniques and configuration-specific real-model Evaluation are separate later choices; they are not prerequisites for beginning a deterministic-adapter increment. Any real-model quality assertion will still require its actual Evaluation basis. Optional semantic or human assessment methods may remain deferred where the chosen consumer contract does not require them; absence must remain explicit.

No production model, parser, storage system, universal ontology, runtime product or framework is selected here. The bounded fixture is not a general platform format requirement. This change adds no application code, executable workflow or infrastructure. General platform decisions remain under their own approval and design processes.

## Consistency Assessment

**CONSISTENT — DOCUMENTATION BASIS READY FOR THE BOUNDED DETERMINISTIC INCREMENT**

The [architectural review](implementation-readiness.md#architectural-consistency-review) found no genuine contradiction between approved A/B/C and the accepted platform architecture. Core truth neutrality, unprivileged Packs, mandatory attributable Provenance, current Host authority, immutable mandates, validated contracts and separate execution/completeness/support/review dimensions remain binding. Model/configuration changes cannot inherit verification; a deterministic fixture demonstration cannot establish real-model quality.

All six local decisions apply only to their stated MVP1 scope. Platform-wide OPEN QUESTIONS remain open, historical accepted ADRs and D/E/F substance remain unchanged, and no new platform ADR number is created. This establishes a bounded basis for later implementation, not implemented analytical functionality, successful acceptance observations or authorization to implement functional code in this task.
