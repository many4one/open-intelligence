# Open Intelligence – Pre-MVP1 Architecture Clarifications

Decision status: **MVP1-D/E/F are Accepted — MVP1 scope only**, by explicit owner decisions **1B / 2D / 3C**. **MVP1-A/B/C remain Proposed** and are not promoted by those approvals.

This area records a minimal, domain-independent MVP1 decision basis over Architecture v0.1–v0.10. Keep five concerns distinct: accepted platform principles; accepted MVP1-specific decisions D/E/F; proposed MVP1 decisions A/B/C; implementation choices not yet made; and explicit OPEN QUESTIONS. Overlapping responsibilities in D/E/F do not approve A/B/C as a bundle or convert them into universal platform rules. This documentation task authorizes no implementation, and the recorded decisions alone do not establish implementation readiness.

## Reading Guide

- [Architecture Clarifications](architecture-clarifications.md): the combined demonstration, layered Evidence assessment, consumer-contract boundary and two-document example.
- [Decision Records](decision-records.md): Proposed MVP1-A/B/C and Accepted MVP1-D/E/F, with separate scope, rationale, constraints and unresolved questions.
- [Architecture Roadmap](../architecture/architecture-roadmap.md): remaining platform-wide completeness review, lifecycle/AI-component work and later detailed contracts.
- [Accepted ADR index](../architecture/decisions/README.md): the unchanged platform decision sequence, ADR-001 through ADR-057.

## Owner Decisions and Existing Proposals

| Record | Owner decision | Status and scope | Responsibility |
| --- | --- | --- | --- |
| MVP1-A | No approval recorded | Proposed — MVP1 | Explicit Claim-proposal production and controlled knowledge admission |
| MVP1-B | No approval recorded | Proposed — MVP1 | Minimal explicit local Pack selection and execution responsibilities |
| MVP1-C | No approval recorded | Proposed — MVP1 | Replaceable local AI boundary and validated outputs |
| MVP1-D | **1B** | **Accepted — MVP1 only** | First end-to-end demonstration using two authorized documents and potentially conflicting Claims |
| MVP1-E | **2D** | **Accepted — MVP1 only** | Mandatory structural/reference validation, optional separately attributable AI semantic assessment and optional human review |
| MVP1-F | **3C** | **Accepted — MVP1 only** | Downstream usability determined by the validated mandate, the consumer's effective contract, actual Evidence limitations and current authorization |

The General Intelligence Pack remains separate from the Core, explicitly selected and Host-authorized. It gains neither special knowledge/execution authority nor unrestricted access. Claims, Evidence, Findings, Interpretations, human review and scoped Resolution retain their established meanings; no single mutable truth or trust status combines them. ADR-001 through ADR-057 and the platform ADR index remain unchanged, with no ADR-058 or higher created.

## First Demonstration and Validation Boundaries

MVP1-D identifies the first demonstration: capture two authorized source versions and their locations, extract attributable proposals through a selected local General Intelligence Pack and authorized AI capability, validate structure/references, preserve Evidence and Provenance, admit permitted Claims, and identify a possible contradiction through permitted analysis. The user sees both Claims, their actual references, uncertainty, validation limitations and relevant disagreement. Different meanings such as founding versus incorporation must not be presented as proven factual conflict or a verdict that either source is correct.

Under MVP1-E, a valid/admissible reference is necessary at the admission boundary and is not proof of semantic support. A logically distinct optional AI assessment records its own context and result; using the same model again is not independent model corroboration, independent Evidence or statistical independence. Optional human review retains separate attributable history. Missing or unperformed assessment is not a pass, and disagreements remain visible. Neither optional layer is universally mandatory; a particular consumer may require further assessment or review under MVP1-F.

Knowledge admission is separate from downstream usability. An exploratory consumer may use preliminary assertions only where its validated contract expressly permits qualified use. A consumer requiring established support cannot silently accept an unsupported assertion, missing assessment or invalid reference as satisfying that requirement. Optional/partial-input allowances cannot weaken binding requirements or authorization. Actual limitations travel into downstream results; technical success does not imply completeness, verified analysis, human acceptance or Resolution.

The [clarifications](architecture-clarifications.md) define the minimum observable responsibilities and failure/limitation cases, without implementing tests or a workflow. Two documents define this demonstration, not modality-specific Core or Runtime contracts; future records, datasets, images and media remain possible. No format, parser, OCR engine, model or runtime is chosen. Deterministic adapters can exercise the conceptual behavior before real AI is available, with identifiable test context and no claim of validated real-model performance.

## Before the First Implementation Increment

The following conditions still block starting the first implementation increment:

1. Record the explicit owner disposition of still-Proposed A/B/C for the responsibilities the increment will use. They may be approved or revised through their own decision process; D/E/F do not silently resolve that disposition. No additional approval of D/E/F is being invented here.
2. Agree the bounded increment's accepted mandate and minimum effective producer/consumer contracts: permitted source/location context, capabilities and resources, proposal/admission conditions, required versus optional/conditional dependencies, allowed partial inputs, semantic-support/review conditions and required output/limitation context. The consumer must have a determinate basis for using or refusing a Claim. No final platform schema or universal quality threshold is required.
3. Make the minimum observable acceptance criteria in the clarifications concrete enough to assess the increment, including missing sources, incomplete extraction, invalid/inadmissible references, unsupported or unassessed assertions, assessment disagreement, qualified consumption and attributable outcomes. Specify the permitted input or controlled fixture context and how test-adapter execution will be distinguished. This is preparation still needed; no executable tests or formats are selected or generated here.

These are outstanding approval, bounded-contract and acceptance-detail conditions, not an identified architectural contradiction. Documenting D/E/F alone does not satisfy them or authorize development.

## Questions That Can Remain Deferred

Full-platform Claim-writing authority, complete Claim/Evidence and contract schemas, advanced deduplication, domain-specific acceptance/review policy, general Pack packaging/installation/integrity/dependency resolution/activation/isolation/updates, universal selection or truth/quality scales, and detailed AI orchestration remain OPEN QUESTIONS. The increment needs only its bounded contracts; these broader mechanisms are not all prerequisites for starting it.

An identifiable deterministic test adapter may support later development without a large local model. It exercises contracts and validation without claiming unprovided AI capabilities or real-model quality. Actual model/runtime selection, capable model hardware, prompt/generation techniques and configuration-specific real-model Evaluation are separate later choices; they are not prerequisites for beginning a deterministic-adapter increment. Any real-model quality assertion will still require its actual Evaluation basis. Optional semantic or human assessment methods may remain deferred where the chosen consumer contract does not require them; absence must remain explicit.

No actual model, runtime product, hardware, prompt format, communication protocol, schema, API, database or framework is selected here. No application code, executable workflow or infrastructure is implemented. General platform decisions remain under their own approval and design processes.

## Consistency Assessment

**CONSISTENT — READY FOR OWNER REVIEW**

The cross-check against Architecture v0.1–v0.10 found no genuine contradiction. The Core remains truth-neutral; General Intelligence remains an unprivileged Pack; structure, references, claimed/assessed support, uncertainty, human judgement and actual truth remain separate. Runtime validates consumer contracts under binding authority, preserves the ADR-032 outcome/completeness distinctions and ADR-024/025 immutable-Run boundary, and records producing/consuming context. ADR-049/050 retain multi-level, configuration-specific Evaluation without verification transfer after model, prompt, Pack or assessment-method changes. Provenance, current Host restrictions, revocation and competing assertions remain effective.

Owner review concerns the faithful recording of the already accepted D/E/F decisions, the separate A/B/C disposition and the remaining bounded-increment conditions. It is not a statement that all questions are resolved or that MVP1 is implementation-ready. No application code, tests, adapters, executable workflows, schemas/APIs or infrastructure are implemented, and no runtime technology is selected.
