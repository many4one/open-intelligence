# MVP1 Decision Records

MVP1-A/B/C are **Accepted — MVP1 scope only**, each explicitly approved by the project owner without substantive architectural changes. MVP1-D/E/F remain **Accepted — MVP1 scope only**, recording the expressly approved owner decisions **1B / 2D / 3C**. All six identifiers are local to this documentation; they are not new numbers in the platform ADR sequence. No platform-wide accepted ADR is created, modified or superseded; ADR-001 through ADR-057 retain their recorded scope and current applicability.

Accepted platform principles remain binding. A/B/C acceptance comes from their individual explicit owner approvals, not overlap with D/E/F. Each record establishes only its stated MVP1 responsibilities; implementation choices and unresolved general platform mechanisms remain open. Separately, a Claim proposal being accepted for knowledge admission means an attributable admission decision, never owner approval of an architectural proposal, verified semantic support or factual truth. The [first mandate](first-analysis-mandate.md), [minimum contracts](first-analysis-contracts.md) and [readiness review and observable criteria](implementation-readiness.md) bound the first analytical increment; this task implements no functional behavior.

## MVP1-A: Claim Proposals and Controlled Knowledge Admission

Status: Accepted — MVP1 scope only.

Owner approval: The project owner explicitly accepted **MVP1-A: Claim Proposals and Controlled Knowledge Admission**, without requesting substantive architectural changes. This approval applies to MVP1 only and leaves the OPEN QUESTIONS below unresolved.

### Scope and Proposal

For MVP1, explicit component and workflow responsibilities determine which authorized analytical work may produce Claim proposals. This grants neither universal Claim-writing rights to every Pack nor permanent exclusive authority to a special Pack class. The minimal General Intelligence Pack may perform authorized extraction and submit proposals under the same Host-controlled boundaries as other components.

Each proposal retains its actual component, applicable Pack/version, model/version, relevant configuration, input/source context and proposed supporting Evidence. Non-Pack, non-AI or deterministic-test production is explicit rather than attributed to an invented Pack or real model. The Core controls admission by validating the proposed object's structural requirements and the existence and current admissibility of its Evidence references. Proposal generation, reference validation and knowledge admission remain distinct responsibilities; the adapter or Pack cannot bypass the Core's admission boundary.

A valid reference means that the location exists and can permissibly be used for this operation. It does not prove that the source supports the assertion. An admitted Claim remains an attributed assertion. Unsupported proposals, failed or incomplete validation, and uncertain output remain distinguishable from adequately evidenced Claims and cannot silently satisfy downstream contracts. Reference checks alone never establish adequate semantic support.

Contradictory Claims can coexist without destructive overwriting. Derived conclusions do not automatically become factual Claims; Findings and Interpretations keep their established meanings. Proposal production and admission both respect current Host grants, binding source/derived restrictions and mandatory Provenance.

### Rationale and Consequences

Explicit responsibility permits useful MVP1 extraction without resolving Claim-writing authority for every future Pack. Controlled admission makes structural and reference failures visible while leaving domain truth outside the Core. Consumers still need the actual evidentiary context and limitations; successful admission cannot stand in for semantic assessment or complete analysis.

### Preserved and Open Boundaries

**OPEN QUESTION:** Universal Claim-writing authority across future Pack types; complete Claim/Evidence and admission representations; advanced semantic deduplication; domain-specific acceptance; detailed human-review governance; and derived Claim versus Interpretation policy beyond this MVP1 boundary. No final admission-state vocabulary, automatic semantic acceptance method, source-priority rule or truth status is selected.

Related accepted architecture: [ADR-001](../architecture/decisions/0001-core-is-not-a-truth-authority.md), [ADR-002](../architecture/decisions/0002-claims-and-evidence-form-the-epistemic-foundation.md), [ADR-004](../architecture/decisions/0004-general-intelligence-is-a-pack-not-core-functionality.md), [ADR-005](../architecture/decisions/0005-competing-interpretations-may-coexist.md), [ADR-007](../architecture/decisions/0007-ai-generated-packs-receive-no-privileged-trust.md), [ADR-016](../architecture/decisions/0016-mandatory-provenance-core.md), [ADR-030](../architecture/decisions/0030-dependency-and-output-contracts.md), [ADR-032](../architecture/decisions/0032-completeness-and-execution-outcome-separation.md), [ADR-035](../architecture/decisions/0035-host-controlled-access-and-pack-restrictions.md), and [ADR-040](../architecture/decisions/0040-revocation-and-derived-information-lifecycle.md).

## MVP1-B: Explicit Local Pack Selection and Execution

Status: Accepted — MVP1 scope only.

Owner approval: The project owner explicitly accepted **MVP1-B: Explicit Local Pack Selection and Execution**, without requesting substantive architectural changes. This approval applies to MVP1 only and leaves the OPEN QUESTIONS below unresolved.

### Scope and Proposal

MVP1 initially uses a minimal local General Intelligence Pack, explicitly selected by an authorized actor for the analysis. A Pack declares relevant capabilities and requirements. The Host validates relevant compatibility, actual permissions and available resources; Runtime executes only the permitted work under validated contracts. Knowledge proposals, Findings and Interpretations follow their existing validation and Provenance boundaries. Missing capabilities, denied operations and incomplete work remain visible.

Selection is not a capability grant, unrestricted activation or automatic execution. The General Intelligence Pack remains separate from the Core with no privileged trust, epistemic authority or unrestricted write access. The actual selected Pack/version and relevant configuration belong to the accepted analytical mandate and remain attributable with actual components/models. Material analytical Pack changes require a new linked Run under ADR-024; permitted analytically immaterial adaptations remain subject to ADR-025.

The proposed initial scope requires no Community Registry or cloud service, performs no automatic community Pack discovery or installation of downloaded executable extensions, and permits no unrestricted third-party code execution. It selects no universal Pack-selection algorithm. Dynamic Pack composition is outside this profile unless separately authorized and explicitly included in a later MVP1 increment; no such increment or composition is approved here.

### Rationale and Consequences

An explicit local choice keeps first-use responsibilities understandable while retaining Host validation and Runtime enforcement. It limits the initial surface without redefining the single Pack model or claiming that all future selection and activation questions are solved. Capability gaps may block or limit work; the Pack's local availability or usefulness cannot remove those conditions.

### Preserved and Open Boundaries

**OPEN QUESTION:** General installation/packaging, integrity, dependency resolution, compatibility/activation mechanisms, isolation, sandboxing and updates; universal selection policies and algorithms. Avoiding third-party executable extensions in this profile does not complete the long-term sandboxing architecture or weaken ADR-035/053. Platform-wide General Intelligence availability is not universal mandatory activation.

Related accepted architecture: [ADR-004](../architecture/decisions/0004-general-intelligence-is-a-pack-not-core-functionality.md), [ADR-006](../architecture/decisions/0006-pack-composition-does-not-imply-quality-improvement.md), [ADR-007](../architecture/decisions/0007-ai-generated-packs-receive-no-privileged-trust.md), [ADR-020](../architecture/decisions/0020-policy-controlled-autonomy.md), [ADR-024](../architecture/decisions/0024-one-analytical-mandate-per-run.md), [ADR-025](../architecture/decisions/0025-mandate-bounded-adaptive-execution.md), [ADR-027](../architecture/decisions/0027-provenance-preserving-internal-reuse.md), [ADR-030](../architecture/decisions/0030-dependency-and-output-contracts.md), [ADR-035](../architecture/decisions/0035-host-controlled-access-and-pack-restrictions.md), [ADR-053](../architecture/decisions/0053-publication-adoption-and-execution-trust-boundaries.md), and [ADR-055](../architecture/decisions/0055-independent-self-hosted-and-offline-operation.md).

## MVP1-C: Replaceable Local AI Boundary and Validated Outputs

Status: Accepted — MVP1 scope only.

Owner approval: The project owner explicitly accepted **MVP1-C: Replaceable Local AI Boundary and Validated Outputs**, without requesting substantive architectural changes. This approval applies to MVP1 only and leaves the OPEN QUESTIONS below unresolved.

### Scope and Proposal

Analytical components declare required AI capabilities and use a replaceable, provider-independent boundary. The model adapter mediates an authorized invocation and returns an identifiable result for validation. Locally operated AI is the initial MVP1 target; future alternative local runtimes remain possible without coupling application-level analytical responsibilities to one provider, runtime, CPU, GPU or operating system.

Actual model/version, relevant generation configuration, task, supplied input context and source references remain identifiable. Structured output is validated before knowledge-processing consumption, including reference existence and permitted use. Validation does not prove factual correctness or actual semantic support. Invalid, incomplete, unsupported and uncertain responses retain their actual limits; source references are not silently invented or repaired. Model/source/retrieved content stays untrusted data and cannot grant Host capabilities.

A replacement is a distinguishable configuration, with actual version/history and ADR-050 Evaluation-applicability assessment; neither capability compatibility nor a prior model's results transfer verification. Material analytical/configuration changes require a new linked Run under ADR-024; authorized, compatible and analytically immaterial adaptation already covered by the mandate may follow ADR-025. Reuse still requires dependency/contract compatibility, attribution and current permissions.

A deterministic test adapter can exercise the boundary during development and automated testing without a large model. It must identify itself and its fixture/test context rather than impersonate a real model, assert unprovided AI capabilities or claim real-model quality. Its successful contract tests do not verify a future local model or end-to-end analysis. Actual local-model/runtime selection and configuration-specific Evaluation remain separate later decisions.

### Rationale and Consequences

A replaceable boundary isolates analytical responsibility from runtime choice while output validation constrains untrusted responses. Hardware-independent test development is possible before choosing a real model. Structurally admissible responses still require evidentiary assessment, and required capabilities or output conditions that cannot be met must remain explicit rather than be hidden by an adapter.

### Preserved and Open Boundaries

**OPEN QUESTION:** Model families/versions; prompt formats and generation techniques; context-window management; runtime products/protocols; quantization; hardware profiles; detailed validation schemas; benchmark methods/thresholds; and multi-model orchestration. No external AI processing is selected for MVP1; any future such capability remains subject to ADR-039's separate authorized processing/disclosure boundary.

Related accepted architecture: [ADR-016](../architecture/decisions/0016-mandatory-provenance-core.md), [ADR-024](../architecture/decisions/0024-one-analytical-mandate-per-run.md), [ADR-025](../architecture/decisions/0025-mandate-bounded-adaptive-execution.md), [ADR-027](../architecture/decisions/0027-provenance-preserving-internal-reuse.md), [ADR-030](../architecture/decisions/0030-dependency-and-output-contracts.md), [ADR-032](../architecture/decisions/0032-completeness-and-execution-outcome-separation.md), [ADR-035](../architecture/decisions/0035-host-controlled-access-and-pack-restrictions.md), [ADR-039](../architecture/decisions/0039-controlled-external-ai-processing.md), [ADR-040](../architecture/decisions/0040-revocation-and-derived-information-lifecycle.md), [ADR-049](../architecture/decisions/0049-multi-level-evaluation.md), [ADR-050](../architecture/decisions/0050-change-and-risk-based-re-evaluation.md), and [ADR-055](../architecture/decisions/0055-independent-self-hosted-and-offline-operation.md).

## MVP1-D: First End-to-End Demonstration

Status: Accepted — MVP1 scope only.

Owner Decision: **1B**.

### Context

A small demonstration should expose how permitted ingestion, Claim proposals, Core-controlled admission and contradiction-aware analysis connect. Two sources can state different company founding years without establishing that either source is false or that both use the same meaning of founding.

### Decision

The first demonstrable MVP1 workflow conceptually supports capturing two authorized source documents with identifiable original versions and locations; extracting attributable Claim proposals through an explicitly selected local General Intelligence Pack and an authorized AI capability; validating proposal structure and source references; preserving each actual Evidence reference and its Provenance; admitting permitted Claims through the Core-controlled admission boundary; and identifying potential conflicts through an authorized analytical Step.

The user receives both assertions, their permitted source references, uncertainty, validation limitations and any relevant disagreement. In the illustration, document A states 1998 and document B states 2001. Both attributable Claims remain available without destructive overwriting. An Interpretation may identify a possible contradiction, including a possible distinction between founding and incorporation; neither document is automatically declared correct or wrong.

### Rationale

This bounded example demonstrates useful local analysis and its epistemic boundaries without making one domain or source type the architecture of the whole platform.

### Consequences

- Minimum observable responsibilities are version/location attribution for both sources; traceable proposal, validation and admission context; an authorized comparison; and a permitted presentation retaining both assertions and their limits. Observable acceptance criteria concern these outcomes, not an implementation of tests.
- Missing sources, incomplete extraction, invalid or inadmissible references, unsupported assertions and unresolved conflicts remain explicit. No missing or failed work counts as complete analysis, and an unavailable source is not evidence of absence. Core reference checks alone do not establish semantic support; downstream use follows MVP1-F.

### Constraints

This is the first demonstration, not a universal platform workflow. Core, Runtime, Knowledge, Pack and AI-component contracts remain modality-neutral; future records, datasets, images and media remain possible. The General Intelligence Pack remains separate and unprivileged, and current Host grants, source restrictions, contracts and resources govern actual work. No document format, parser, OCR engine, programming language or model is selected. An identifiable deterministic test adapter may support the conceptual demonstration before real AI is available; its results cannot be presented as validated real-model analytical performance. Acceptance of this record is not implementation authorization or acceptance of MVP1-A/B/C.

### Non-Decisions

Input formats and processing technologies, detailed interfaces/representations, implementation tests, model/runtime selection, final admission or display states, and universal cross-modality workflows remain unselected. This decision does not establish a final domain ontology or complete the broader Pack lifecycle, AI-component or platform architecture.

### Related ADRs and Architecture

[ADR-001](../architecture/decisions/0001-core-is-not-a-truth-authority.md), [ADR-002](../architecture/decisions/0002-claims-and-evidence-form-the-epistemic-foundation.md), [ADR-004](../architecture/decisions/0004-general-intelligence-is-a-pack-not-core-functionality.md), [ADR-005](../architecture/decisions/0005-competing-interpretations-may-coexist.md), [ADR-016](../architecture/decisions/0016-mandatory-provenance-core.md), [ADR-030](../architecture/decisions/0030-dependency-and-output-contracts.md), [ADR-032](../architecture/decisions/0032-completeness-and-execution-outcome-separation.md), [ADR-035](../architecture/decisions/0035-host-controlled-access-and-pack-restrictions.md); [Source Ingestion](../architecture/source-ingestion-and-document-processing.md), [Knowledge Architecture](../architecture/knowledge-architecture.md) and [the combined MVP1 clarification](architecture-clarifications.md).

## MVP1-E: Layered Evidence Validation

Status: Accepted — MVP1 scope only.

Owner Decision: **2D**.

### Context

An existing, permitted source location may fail to support its proposed Claim. Structural admission, semantic assessment and human judgement therefore require distinct responsibility and attribution rather than one mutable verification flag.

### Decision

MVP1 distinguishes three layers:

1. **Mandatory structural and reference validation:** check applicable structure, reference existence and current admissibility, authorization and required attribution. This necessary admission boundary establishes neither semantic support nor factual correctness; a passing check is not automatic permission for every downstream use.
2. **Optional independent AI-based semantic assessment:** a logically distinct analytical assessment with its own identifiable execution context and result may assess whether cited content supports, contradicts or fails to establish the Claim. A separate invocation alone establishes neither independent Evidence, statistical independence nor trustworthy verification. Reusing the same underlying model must not be represented as independent model corroboration. No second model/provider or extra invocation is mandatory for every Claim.
3. **Optional human review:** a permitted reviewer may assess the Claim and its Evidence under the existing target-specific review architecture. Human contributions remain separately attributable artifacts; they do not silently overwrite the original Claim, original AI output or earlier assessments. Finding Assessments and scoped Resolutions retain ADR-021/022's established meanings rather than becoming universal Claim-review states.

Keep structural validity, reference existence/admissibility, claimed support, semantically assessed support, uncertainty/limitations, human assessment, workflow Resolution and actual factual truth distinct. The Core is not a semantic or factual truth authority. A missing semantic assessment is not a passed assessment; semantically unsupported proposals remain explicit and cannot silently satisfy downstream requirements for supported evidence. Preserve conflicting assessments and their context instead of destructively resolving disagreement. Layers 2/3 are optional at profile level, while an actual validated consumer contract may require appropriate additional assessment before that consumer proceeds under MVP1-F.

### Rationale

Layered attribution permits useful evidentiary examination while exposing the limits of machine structure, model judgement and human review. It avoids turning either a valid locator or a repeated model answer into automatic factual verification.

### Consequences

- Consumers can distinguish what was checked, what remains unassessed, and where assessments disagree. Optional work may remain absent or inconclusive; that context and its downstream limitations remain visible rather than count as successful verification.
- Under ADR-049, component validation, semantic-assessment quality and whole-workflow quality are distinct Evaluation scopes. Valid structured output does not establish model assessment quality; component results alone do not establish end-to-end quality. Human evaluation, benchmark evidence and actual model performance remain distinguishable.
- Under ADR-050, relevant model, prompt, Pack, configuration or assessment-method changes require applicable reassessment of prior Evaluation. Previous verification cannot silently transfer; focused re-evaluation may be appropriate, with incomplete testing and actual tested configuration remaining explicit.

### Constraints

All layers require their actual Host-authorized operations, permitted context, contracts and resources. Preserve actual producer/model/configuration, supplied Evidence and assessment context under ADR-016, with access, revocation, retention and deletion restrictions under ADR-035/040. Neither semantic assessment nor human review grants knowledge-write, publication or execution privileges. Accepted MVP1 scope does not settle detailed review governance or promote MVP1-A/B/C.

### Non-Decisions

No fixed numeric confidence, universal evidence threshold, mandatory second model, universal model-judge procedure, automated truth arbitration, universal human-review requirement, final status taxonomy, database schema or implementation architecture is selected. Specific assessment methods, prompts, qualification criteria, benchmark methods and quality thresholds remain OPEN QUESTIONS.

### Related ADRs and Architecture

[ADR-001](../architecture/decisions/0001-core-is-not-a-truth-authority.md), [ADR-002](../architecture/decisions/0002-claims-and-evidence-form-the-epistemic-foundation.md), [ADR-016](../architecture/decisions/0016-mandatory-provenance-core.md), [ADR-021](../architecture/decisions/0021-separate-human-assessments-from-findings.md), [ADR-022](../architecture/decisions/0022-explicit-resolution-and-configurable-resolution-authority.md), [ADR-033](../architecture/decisions/0033-structured-uncertainty-and-domain-extensions.md), [ADR-035](../architecture/decisions/0035-host-controlled-access-and-pack-restrictions.md), [ADR-040](../architecture/decisions/0040-revocation-and-derived-information-lifecycle.md), [ADR-041](../architecture/decisions/0041-extensible-human-review-model.md), [ADR-049](../architecture/decisions/0049-multi-level-evaluation.md), [ADR-050](../architecture/decisions/0050-change-and-risk-based-re-evaluation.md); [Human Review](../architecture/human-review-and-collaboration.md), [Evaluation](../architecture/evaluation-system.md) and [the combined MVP1 clarification](architecture-clarifications.md).

## MVP1-F: Contract-Controlled Downstream Claim Usability

Status: Accepted — MVP1 scope only.

Owner Decision: **3C**.

### Context

Knowledge admission records an attributable assertion under its admission conditions. Different analytical consumers may need different evidentiary support, context and authorization; an admitted Claim is not universally usable.

### Decision

For each relevant consuming Step, usability depends on the validated analytical mandate, that consumer's effective dependency/output contract, actual evidence and assessment limitations, and current authorization. The effective contract states applicable evidence/semantic-support conditions, uncertainty and known limits, input admissibility, required/optional/conditional inputs, expressly permitted partial inputs, source/contextual suitability and intended analytical purpose. It remains validated and enforced by the existing Runtime/Host authority boundary under ADR-030; the Claim, Pack or AI cannot validate its own permission to be consumed.

An exploratory consumer may use preliminary or unverified assertions only when its validated contract explicitly permits that use with the appropriate limitations. A more demanding consumer may require additional semantic assessment or human review before use. A permissive exploratory contract or AI proposal cannot override binding platform, organizational, security or source-use restrictions, silently weaken required dependencies, or convert invalid information into valid evidence. Unsupported Claims cannot satisfy requirements demanding established evidentiary support. Task-specific conditions do not establish a universal quality scale or automatically promote every admitted Claim.

ADR-032's dimensions remain separate: technical execution; fulfillment of required analytical work under the mandate; analytical coverage/completeness; evidentiary support/uncertainty; and human acceptance or scoped organizational Resolution. A successful extraction can produce uncertain or insufficiently supported Claims. Permitted exploratory use does not establish complete or verified analysis, and downstream results retain the relevant limitations of consumed inputs.

### Rationale

Separating admission from actual consumer usability permits bounded exploration without misrepresenting evidence or allowing weaker consumers to waive stronger requirements for other work.

### Consequences

- One Claim can be usable for a qualified exploratory purpose and unusable for a consumer demanding established support. Missing required assessment or unsuitable inputs can block or defer that consumer; authorized partial work follows ADR-031 without erasing gaps or retrospectively narrowing the mandate.
- Preserve existing Run outcomes **SUCCESS, PARTIAL_SUCCESS, FAILED, CANCELLED, BUDGET_EXHAUSTED**. No new outcome, Claim trust level or mutable universal usability flag substitutes for actual contracts and context.
- Consumed Claims, governing contracts and their validation basis, actual admission/assessment context, uncertainty and applicable restrictions remain Provenance-traceable. Reuse retains original producer and current consumer context instead of appearing newly computed or newly verified.

### Constraints

Material changes to accepted analytical requirements, relevant inputs or selected analytical configurations follow ADR-024 and require a new linked Run where renewed execution is required; no in-place analytical mandate revision is introduced. Already authorized, compatible, analytically immaterial adaptation remains subject to ADR-025 and validated contracts. Current Host authority, information restrictions and resources apply at consumption and reuse boundaries; approval or earlier admission does not freeze permissions or bypass ADR-040 lifecycle requirements.

### Non-Decisions

No universal Claim trust levels, quality score, automatic post-admission promotion, final contract schema, policy-precedence algorithm, mandatory human approval for all analyses, or new Pack/AI privilege is introduced. Detailed consumer requirements, contract representations, semantic-assessment methods, partial-input criteria and enforcement mechanisms remain OPEN QUESTIONS beyond the accepted responsibilities. No implementation is authorized.

### Related ADRs and Architecture

[ADR-016](../architecture/decisions/0016-mandatory-provenance-core.md), [ADR-024](../architecture/decisions/0024-one-analytical-mandate-per-run.md), [ADR-025](../architecture/decisions/0025-mandate-bounded-adaptive-execution.md), [ADR-027](../architecture/decisions/0027-provenance-preserving-internal-reuse.md), [ADR-030](../architecture/decisions/0030-dependency-and-output-contracts.md), [ADR-031](../architecture/decisions/0031-adaptive-partial-input-execution.md), [ADR-032](../architecture/decisions/0032-completeness-and-execution-outcome-separation.md), [ADR-033](../architecture/decisions/0033-structured-uncertainty-and-domain-extensions.md), [ADR-035](../architecture/decisions/0035-host-controlled-access-and-pack-restrictions.md), [ADR-040](../architecture/decisions/0040-revocation-and-derived-information-lifecycle.md); [Analysis Runtime](../architecture/analysis-runtime-and-orchestration.md), [Intelligence Pack Model](../architecture/intelligence-pack-model.md) and [the combined MVP1 clarification](architecture-clarifications.md).

## Disposition and Implementation Boundary

MVP1-A/B/C and MVP1-D/E/F are Accepted for their stated MVP1 scope only. A/B/C approval does not resolve platform-wide OPEN QUESTIONS or alter D/1B, E/2D or F/3C. The [readiness review](implementation-readiness.md) records the architectural consistency assessment, bounded implementation basis and remaining execution prerequisites. No historical platform ADR is changed. The accepted decisions and bounded documents prepare a later deterministic-adapter increment; they do not authorize functional implementation in this documentation task or establish real-model analytical quality.
