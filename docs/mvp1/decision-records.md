# Proposed MVP1 Decision Records

The three records below are **Proposed**, limited to the MVP1 implementation profile and awaiting explicit owner approval. MVP1-A/B/C are local document identifiers, not new numbers in the platform ADR sequence. No accepted ADR is created, modified or superseded; ADR-001 through ADR-057 retain their recorded scope and current applicability.

An accepted platform principle is binding already. A proposed MVP1 constraint describes the intended first implementation only if approved. Separately, a Claim proposal being accepted for knowledge admission means an attributable admission decision, never owner approval of these records, verified semantic support or factual truth.

## MVP1-A: Claim Proposals and Controlled Knowledge Admission

Status: Proposed.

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

Status: Proposed.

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

Status: Proposed.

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

## Disposition and Implementation Boundary

All three records remain **Proposed**. Their responsibilities are consistent with the accepted platform principles when limited as stated; no genuine contradiction has been identified. The recommendation is to submit them for owner approval as a coherent MVP1 profile, then agree the bounded contracts and observable checks described in the [MVP1 README](README.md#before-the-first-implementation-increment). This is not approval, a platform-wide completeness finding, a technology selection or the start of implementation.
