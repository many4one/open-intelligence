# MVP1 Architecture Clarifications

Status: **Proposed — MVP1 scope only**. The responsibilities below describe the proposed profile conditional on owner approval; they do not authorize implementation or establish new Accepted platform decisions. [Decision records](decision-records.md) identify MVP1-A, MVP1-B and MVP1-C; [the MVP1 overview](README.md) identifies what must precede the first implementation increment.

The accepted Architecture v0.1–v0.10 remains the foundation: Evidence before conclusions, a truth-neutral Core, separate Intelligence Packs, current Host authority, mandatory Provenance, immutable analytical mandates and configuration-specific Evaluation. MVP1 remains domain-independent. The company-document example below illustrates these boundaries rather than selecting a specialized use case or supported format list.

## A. Claim Proposals and Controlled Knowledge Admission

MVP1-A proposes explicit component and workflow responsibilities. An authorized analytical component may produce Claim proposals; Pack membership alone grants neither proposal-writing nor knowledge-admission authority. The selected General Intelligence Pack may perform permitted extraction and produce proposals, while remaining outside the Core and subject to the same constraints as other Packs. This establishes neither universal Claim-writing for every Pack nor a permanent privileged extraction-Pack class.

Each proposal retains its actual producing component/version, applicable Pack/version, model/version and relevant configuration, Run/Step/Attempt context, actual inputs and claimed supporting Evidence. Non-Pack, non-AI or deterministic-test production is identified as such; it must not acquire an invented Pack or real-model identity. Unavailable or restricted context and resulting limitations must be explicit rather than invented. Mandatory [ADR-016 Provenance](../architecture/decisions/0016-mandatory-provenance-core.md) and the applicable information restrictions govern retention and disclosure.

The Core manages controlled knowledge admission: it validates the proposed object's applicable structural requirements and the existence and current admissibility of its Evidence references. Writing, admitting and later consuming a proposal require current Host permissions and applicable source/derived restrictions under the shared [Security, Privacy, and Access](../architecture/security-privacy-and-access.md) boundary. An earlier successful read, a Pack declaration or a model request cannot supply those permissions.

**A valid reference establishes that the referenced location exists and is admissible for the operation. It does not prove that its content supports the proposed statement.** Structural validity, claimed evidentiary support, actual semantic support and domain truth are distinct concerns. The Core does not certify semantic truth or promote an analytical conclusion into a factual Claim merely because its structure and references pass validation.

“Accepted proposal” here means accepted for the permitted knowledge-admission purpose, not an owner-approved architecture decision, verified fact or universal truth. Admitted Claims remain attributable assertions. Unsupported proposals remain distinguishable from adequately evidenced Claims, and a passing locator check alone cannot establish adequate support. Competing Claims retain their own origins, limitations and context without destructive overwriting.

Findings and Interpretations keep their established meanings. A derived conclusion can remain an Interpretation or Finding with explicit inputs, method, assumptions and uncertainty; it does not automatically become a factual Claim. More general derived-Claim policies and semantic acceptance procedures remain open under [Knowledge Architecture](../architecture/knowledge-architecture.md) and [ADR-002](../architecture/decisions/0002-claims-and-evidence-form-the-epistemic-foundation.md).

## B. Minimal Local Pack Selection and Execution

MVP1-B proposes a minimal local General Intelligence Pack selected explicitly by an authorized actor for an analysis. This is an MVP1 implementation constraint, not a change to [ADR-004](../architecture/decisions/0004-general-intelligence-is-a-pack-not-core-functionality.md): platform-default availability still implies neither universal activation nor privilege.

The Pack declares relevant analytical capabilities and requirements. The actor identifies the intended Pack; the Host validates relevant compatibility, required capabilities, current permissions and available resources. The Runtime executes only the permitted work under its validated contracts. Selection, local availability, compatibility and activation do not independently grant execution authority under [ADR-035](../architecture/decisions/0035-host-controlled-access-and-pack-restrictions.md) and [ADR-053](../architecture/decisions/0053-publication-adoption-and-execution-trust-boundaries.md).

Produced knowledge proposals, Findings and Interpretations pass through their applicable validation and Provenance boundaries. Actual component, Pack, model and configuration versions remain attributable. Missing capabilities, denied operations, invalid outputs and incomplete work remain visible; technical execution cannot silently become complete or verified analysis. These responsibilities apply the [Runtime](../architecture/analysis-runtime-and-orchestration.md) rather than define another execution model.

The proposed initial profile has no mandatory Community Registry or cloud service, automatic community Pack discovery, automatic installation of downloaded executable extensions, unrestricted third-party code execution, or universal Pack-selection algorithm. Dynamic Pack composition is outside the initial profile unless separately authorized and explicitly included in a later MVP1 increment. Such an increment would retain [ADR-006's composition-specific Evaluation](../architecture/decisions/0006-pack-composition-does-not-imply-quality-improvement.md) and current authority boundaries.

The selected Pack and relevant configuration belong to the accepted analytical mandate. Material Pack or analytical configuration changes after execution starts require a new linked Run under [ADR-024](../architecture/decisions/0024-one-analytical-mandate-per-run.md). Authorized, compatible, analytically immaterial adaptations remain governed by [ADR-025](../architecture/decisions/0025-mandate-bounded-adaptive-execution.md); actual changes and their reasons remain traceable. Reuse remains conditional under [ADR-027](../architecture/decisions/0027-provenance-preserving-internal-reuse.md), not fresh execution or automatic currentness.

Avoiding third-party executable extensions narrows this profile's exposure; it does not complete the platform's long-term sandboxing architecture. General loading, packaging, integrity, dependency resolution, compatibility, activation, isolation and update mechanisms remain open.

## C. Replaceable Local AI Boundary and Output Validation

MVP1-C proposes access to locally operated AI models through a replaceable provider-independent boundary. Analytical components declare required AI capabilities rather than directly depend on a vendor or model. The adapter mediates an authorized invocation and returns an identifiable result for validation; analytical responsibilities remain independent of the underlying provider or runtime.

The actual invocation identifies model and model version, relevant generation configuration, the task, actual input context and source references supplied. Component/Pack/version and execution context remain connected through Provenance. Required capabilities must actually be available for the intended work; a model recommendation or adapter interface is not proof of capability or quality. Missing identity, version or context is an explicit limitation rather than fabricated attribution.

Structured outputs are validated before entering the knowledge-processing workflow. The applicable structural requirements, reference existence and permitted use must be checked; subsequent Core admission retains its own knowledge and current-authorization responsibilities. Model output, retrieved text and document content are untrusted data, never privileged instructions or grants of additional Host capabilities.

| Response or proposal condition | Required conceptual treatment |
| --- | --- |
| Invalid structure | Do not admit it as a structurally valid knowledge object; preserve the permitted failure context and consequence |
| Missing, nonexistent or inadmissible Evidence reference | Do not silently invent, substitute or repair the reference; expose the limitation within authorized disclosure scope and prevent unsupported dependent use |
| Unsupported assertion | Keep its proposal/support limitations distinguishable; neither valid structure nor an existing locator makes it adequately evidenced |
| Incomplete or uncertain response | Preserve gaps and uncertainty, distinguish them from execution success and apply the consumer's actual contract |
| Structurally valid response with admissible references | It may proceed only under its authorized admission/use conditions; this remains no certification of semantic support or truth |

These are semantic distinctions, not final status names, persisted fields or a validation schema. Blocking, qualified partial work or deferral follows [ADR-030 dependency/output contracts](../architecture/decisions/0030-dependency-and-output-contracts.md); limitations cannot silently waive a required input or output condition. [ADR-032](../architecture/decisions/0032-completeness-and-execution-outcome-separation.md) keeps execution, fulfillment, coverage, support and review distinct. Any corrected proposal must remain attributable rather than appear as the model's unchanged original response.

Model substitution creates a distinguishable actual configuration; interface compatibility is not equivalent analytical quality. [ADR-050](../architecture/decisions/0050-change-and-risk-based-re-evaluation.md) governs assessment of earlier Evaluation applicability and needed new coverage without inherited verification. A material change to analytical meaning, mandate or relevant configuration requires a new linked Run under ADR-024. Only an already authorized compatible, analytically immaterial substitution may adapt within a Run under ADR-025, retaining its actual history.

The conceptual boundary requires no particular CPU, GPU, operating system or model runtime. Development need not run a large language model. An identifiable deterministic test adapter may exercise invocation, validation and failure paths with controlled test responses, without claiming real AI capability or analytical quality. Its outputs and test configuration remain distinguishable from real model execution; tests using it do not verify the eventual model. Selecting a local runtime and model is a separate later implementation decision.

Local operation remains permission-controlled under [ADR-055](../architecture/decisions/0055-independent-self-hosted-and-offline-operation.md). The platform's future alternative local runtimes remain possible. Future external AI would separately require [ADR-039](../architecture/decisions/0039-controlled-external-ai-processing.md) processing/disclosure authorization; a replaceable adapter creates no such permission or MVP1 cloud dependency.

## Expected Interaction

These logical responsibilities describe the proposed information flow without choosing APIs, storage or mandatory separate services:

1. Source Ingestion captures permitted original versions and exposes addressable original locations, processing context and restrictions under the existing [ingestion model](../architecture/source-ingestion-and-document-processing.md). An address or reference alone does not establish what a source proves.
2. An authorized actor selects the local Pack and analytical purpose. Host validation and Runtime contracts constrain the accepted mandate, available capabilities, inputs and resources.
3. A permitted analytical component uses the selected Pack's requirements and an authorized AI adapter invocation. Actual supplied source context and actual execution configuration remain identifiable.
4. Returned structured proposals pass output checks and Core-controlled admission requirements. Evidence links retain the proposed evidentiary role and actual original-location context; validation does not certify that role's semantic correctness.
5. Knowledge retains admitted assertions and relevant proposal/admission limitations with Provenance. Later permitted analysis consumes only information usable under its contract and may produce separate Findings or Interpretations, preserving contradictory Claims and structured uncertainty.

Current restrictions apply at each relevant use boundary. [ADR-040](../architecture/decisions/0040-revocation-and-derived-information-lifecycle.md) continues to govern revocation, derived content, retention and deletion; neither admission nor local execution creates permanent access or unlimited historical retention.

## Hypothetical Example: Different Founding Years

Two captured documents describe the same company: document version A states a founding year of 1998 at its actual paragraph location; document version B states 2001 at its actual paragraph location. Under the accepted mandate, an authorized General Intelligence Pack component uses a local AI model to extract two Claim proposals. Each retains its own document/version/location, claimed Evidence role, producing component/Pack/model/configuration and supplied context.

The Core checks each proposal's structure and the existence and current admissibility of its referenced location. It records the permitted proposals with their actual Provenance and explicit admission/support limitations. Passing those checks does not establish that a passage really supports the extraction or that either year is true. A missing or invented location would remain a failed/limited proposal rather than be silently repaired. The two attributable Claims remain distinct; one does not overwrite the other.

A permitted analytical step may produce an Interpretation identifying a possible contradiction and the need to examine context, such as differing meanings of founding or incorporation. It does not automatically declare either source wrong or write that conclusion as a factual Claim. Replacing the model creates a distinguishable configuration, requires the applicable ADR-050 reassessment and does not inherit the previous model's Evaluation. Material analytical changes use a new linked Run; earlier proposals and execution context remain historically attributable as permitted.

## Remaining OPEN QUESTIONS

The proposed profile narrows the intended first implementation; it does not resolve these full-platform questions:

- **OPEN QUESTION:** Universal Claim-writing authority across future Pack types; complete Claim/Evidence/locator schemas; advanced semantic deduplication; domain-specific admission procedures; detailed human-review governance; and derived Claim versus Interpretation policies beyond this MVP1 boundary.
- **OPEN QUESTION:** General Pack selection, installation, packaging, integrity, dependency resolution, compatibility, activation, isolation, sandboxing and update mechanisms. No universal selection algorithm or long-term execution-isolation design is accepted here.
- **OPEN QUESTION:** Specific model families/versions, prompt formats and generation techniques, context-window management, runtime products and protocols, quantization, hardware profiles, detailed validation schemas, benchmark methods/quality thresholds and multi-model orchestration.

No application code, runtime product, model, schema, API, database, infrastructure or business decision is introduced. Owner approval would apply only to the three stated MVP1 proposals; the accepted platform architecture and its unresolved broader responsibilities remain intact.
