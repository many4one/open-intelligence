# MVP1 Architecture Clarifications

This document combines **Accepted MVP1-only decisions MVP1-A/B/C**, each explicitly approved by the project owner without substantive architectural changes, with unchanged **Accepted MVP1-D/1B, MVP1-E/2D and MVP1-F/3C**. A/B/C acceptance records their individual approvals, not a consequence of D/E/F or acceptance of unresolved platform-wide mechanisms. [Decision records](decision-records.md) preserve the dispositions; the [first mandate](first-analysis-mandate.md), [minimum contracts](first-analysis-contracts.md) and [readiness review](implementation-readiness.md) establish the bounded basis for a later deterministic-adapter increment. This documentation task authorizes no functional implementation.

The accepted Architecture v0.1–v0.10 remains the foundation: Evidence before conclusions, a truth-neutral Core, separate Intelligence Packs, current Host authority, mandatory Provenance, immutable analytical mandates and configuration-specific Evaluation. The first demonstration uses two documents; that MVP1 scenario does not make Core, Runtime, Knowledge, Pack or AI-component contracts document-only. Structured datasets, records, images, media and other modalities remain possible. No platform-wide format, parser, OCR engine, model or runtime is selected.

## A. Claim Proposals and Controlled Knowledge Admission

Accepted MVP1-A establishes explicit component and workflow responsibilities for MVP1. An authorized analytical component may produce Claim proposals; Pack membership alone grants neither proposal-writing nor knowledge-admission authority. The selected General Intelligence Pack may perform permitted extraction and produce proposals, while remaining outside the Core and subject to the same constraints as other Packs. This establishes neither universal Claim-writing for every Pack nor a permanent privileged extraction-Pack class.

Each proposal retains its actual producing component/version, applicable Pack/version, model/version and relevant configuration, Run/Step/Attempt context, actual inputs and claimed supporting Evidence. Non-Pack, non-AI or deterministic-test production is identified as such; it must not acquire an invented Pack or real-model identity. Unavailable or restricted context and resulting limitations must be explicit rather than invented. Mandatory [ADR-016 Provenance](../architecture/decisions/0016-mandatory-provenance-core.md) and the applicable information restrictions govern retention and disclosure.

The Core manages controlled knowledge admission: it validates the proposed object's applicable structural requirements and the existence and current admissibility of its Evidence references. Writing, admitting and later consuming a proposal require current Host permissions and applicable source/derived restrictions under the shared [Security, Privacy, and Access](../architecture/security-privacy-and-access.md) boundary. An earlier successful read, a Pack declaration or a model request cannot supply those permissions.

**A valid reference establishes that the referenced location exists and is admissible for the operation. It does not prove that its content supports the proposed statement.** Structural validity, claimed evidentiary support, actual semantic support and domain truth are distinct concerns. The Core does not certify semantic truth or promote an analytical conclusion into a factual Claim merely because its structure and references pass validation.

“Accepted proposal” here means accepted for the permitted knowledge-admission purpose, not an owner-approved architecture decision, verified fact or universal truth. Admitted Claims remain attributable assertions. Unsupported proposals remain distinguishable from adequately evidenced Claims, and a passing locator check alone cannot establish adequate support. Competing Claims retain their own origins, limitations and context without destructive overwriting.

Findings and Interpretations keep their established meanings. A derived conclusion can remain an Interpretation or Finding with explicit inputs, method, assumptions and uncertainty; it does not automatically become a factual Claim. More general derived-Claim policies and semantic acceptance procedures remain open under [Knowledge Architecture](../architecture/knowledge-architecture.md) and [ADR-002](../architecture/decisions/0002-claims-and-evidence-form-the-epistemic-foundation.md).

## B. Minimal Local Pack Selection and Execution

Accepted MVP1-B uses a minimal local General Intelligence Pack selected explicitly by an authorized actor for an analysis. This MVP1 profile is not a change to [ADR-004](../architecture/decisions/0004-general-intelligence-is-a-pack-not-core-functionality.md): platform-default availability still implies neither universal activation nor privilege. MVP1-D retains its explicitly selected local Pack demonstration; MVP1-B acceptance leaves broader Pack lifecycle mechanisms open.

The Pack declares relevant analytical capabilities and requirements. The actor identifies the intended Pack; the Host validates relevant compatibility, required capabilities, current permissions and available resources. The Runtime executes only the permitted work under its validated contracts. Selection, local availability, compatibility and activation do not independently grant execution authority under [ADR-035](../architecture/decisions/0035-host-controlled-access-and-pack-restrictions.md) and [ADR-053](../architecture/decisions/0053-publication-adoption-and-execution-trust-boundaries.md).

Produced knowledge proposals, Findings and Interpretations pass through their applicable validation and Provenance boundaries. Actual component, Pack, model and configuration versions remain attributable. Missing capabilities, denied operations, invalid outputs and incomplete work remain visible; technical execution cannot silently become complete or verified analysis. These responsibilities apply the [Runtime](../architecture/analysis-runtime-and-orchestration.md) rather than define another execution model.

The accepted initial MVP1 profile has no mandatory Community Registry or cloud service, automatic community Pack discovery, automatic installation of downloaded executable extensions, unrestricted third-party code execution, or universal Pack-selection algorithm. Dynamic Pack composition is outside the initial profile unless separately authorized and explicitly included in a later MVP1 increment. Such an increment would retain [ADR-006's composition-specific Evaluation](../architecture/decisions/0006-pack-composition-does-not-imply-quality-improvement.md) and current authority boundaries.

The selected Pack and relevant configuration belong to the accepted analytical mandate. Material Pack or analytical configuration changes after execution starts require a new linked Run under [ADR-024](../architecture/decisions/0024-one-analytical-mandate-per-run.md). Authorized, compatible, analytically immaterial adaptations remain governed by [ADR-025](../architecture/decisions/0025-mandate-bounded-adaptive-execution.md); actual changes and their reasons remain traceable. Reuse remains conditional under [ADR-027](../architecture/decisions/0027-provenance-preserving-internal-reuse.md), not fresh execution or automatic currentness.

Avoiding third-party executable extensions narrows this profile's exposure; it does not complete the platform's long-term sandboxing architecture. General loading, packaging, integrity, dependency resolution, compatibility, activation, isolation and update mechanisms remain open.

## C. Replaceable Local AI Boundary and Output Validation

Accepted MVP1-C establishes access to locally operated AI models through a replaceable provider-independent boundary for MVP1. Analytical components declare required AI capabilities rather than directly depend on a vendor or model. The adapter mediates an authorized invocation and returns an identifiable result for validation; analytical responsibilities remain independent of the underlying provider or runtime.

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

## MVP1-E: Layered Evidence Validation

**Accepted — MVP1 scope only; owner decision 2D.** Three assessment responsibilities remain conceptually distinct:

| Layer | Required responsibility and boundary |
| --- | --- |
| 1 — Mandatory structural/reference validation | Check applicable structure, reference existence and current admissibility, authorization and required attribution. This is a necessary Core-controlled admission boundary, not a judgement that the passage supports the Claim or that the assertion is factually correct. |
| 2 — Optional independent AI-based semantic assessment | A logically distinct analytical assessment may evaluate whether cited content supports, contradicts or fails to establish the proposed Claim. It has its own identifiable execution context, inputs, configuration, result and limitations, separate from extraction and Core validation. |
| 3 — Optional human review | A currently authorized reviewer may assess the Claim and its Evidence under the existing review architecture. The contribution remains separately attributable and does not overwrite the Claim, original AI output or earlier assessments. |

“Independent” in Layer 2 describes a logically distinct assessment. A separate model invocation does not establish independent Evidence, statistical independence or trustworthy verification. A separate assessment using the same underlying model is **not independent model corroboration**. No second model/provider, extra invocation for every Claim or universal human-review requirement is imposed. A particular consumer may nevertheless require additional assessment or review under MVP1-F.

Structural validity, reference existence/admissibility, claimed support, semantically assessed support, uncertainty/limitations, human judgement, workflow Resolution and factual truth remain distinct. Missing semantic assessment is **not a passed assessment**. An assessment can itself be uncertain or disputed; preserve its method, result and disagreement rather than silently selecting a supposedly authoritative answer. Semantically unsupported assertions cannot silently satisfy requirements for supported Evidence. The Core remains outside semantic or factual truth authority.

[Human Review and Collaboration](../architecture/human-review-and-collaboration.md) governs applicable review responsibilities. Finding Assessment/Resolution semantics under ADR-021/022 are not automatically imposed on Claim reviews; no final Claim-review state vocabulary is selected.

[ADR-049](../architecture/decisions/0049-multi-level-evaluation.md) separates structural/component validation, semantic-assessment quality, actual model performance and end-to-end workflow quality. Successful structured output or component checks do not verify the model assessor or complete analysis. Human evaluation, benchmark evidence and actual model performance retain distinct meanings. Under ADR-050, relevant model, prompt, Pack, configuration or assessment-method changes require Evaluation-applicability consideration; verification does not silently transfer and incomplete focused re-evaluation stays visible. No confidence score, universal threshold, model-judge procedure or truth-arbitration algorithm is selected.

## MVP1-F: Contract-Controlled Downstream Usability

**Accepted — MVP1 scope only; owner decision 3C.** Admission and consumption are separate decisions. A subsequent Step may consume an admitted Claim only when the validated analytical mandate, the consumer's effective dependency/output contract, actual Evidence/assessment limitations and current authorization permit that use. Admission is neither universal suitability nor automatic promotion to supported knowledge.

Runtime integrates and validates the effective contract through the existing ADR-030 authority boundary. Its applicable requirements concern intended analytical purpose, source/context suitability, evidence and semantic support, uncertainty, input admissibility, current restrictions, required/optional/conditionally required inputs, and explicitly permitted partial inputs. An AI proposal or permissive exploratory contract cannot override binding platform, organizational, security or source-use restrictions. Required dependencies cannot silently be waived; optional/partial treatment cannot convert invalid information into valid Evidence.

| Consumer context | Permitted conceptual use |
| --- | --- |
| Explicitly permitted exploratory work | Preliminary or unverified assertions may be consumed with their actual support gaps and limitations when the validated contract permits that use. This is not verified or complete analysis. |
| Work requiring established evidentiary support | Unsupported Claims or missing required assessment cannot satisfy the requirement. Additional semantic assessment or human review may be required; neither is automatically a truth verdict or guaranteed to resolve the gap. |
| Invalid, inaccessible or insufficient required input | The validated contract and [ADR-031](../architecture/decisions/0031-adaptive-partial-input-execution.md) govern blocking, deferral or explicitly allowed partial alternatives; the requirement and original mandate cannot be silently weakened. |

Preserve ADR-032's distinct dimensions: technical execution; fulfillment of required analytical work under the mandate; coverage/completeness; evidential support/uncertainty; and human acceptance or scoped organizational Resolution. A successful extraction can produce insufficiently supported Claims, and permitted exploratory consumption does not establish complete or verified analysis. Existing Run outcomes remain unchanged. Downstream results retain relevant input support, assumptions, assessment disagreements and limitations under [ADR-033](../architecture/decisions/0033-structured-uncertainty-and-domain-extensions.md).

Consumed Claims, governing contract and validation context, relevant assessment results, actual producer/consumer context and applicable restrictions remain traceable. Reuse preserves original production and current consumption attribution. Material changes to analytical requirements or selected analytical configurations follow ADR-024 with a new linked Run when required; no in-place analytical mandate revision is introduced. Already authorized, compatible and analytically immaterial adaptation remains subject to ADR-025. There is no universal Claim trust scale, quality score, final contract schema, policy-precedence algorithm or new Pack/AI privilege.

## MVP1-D: First End-to-End Demonstration

**Accepted — MVP1 scope only; owner decision 1B.** The first demonstration connects these logical responsibilities. It is not a universal platform workflow, mandatory component decomposition or implemented executable workflow:

1. Source Ingestion captures two authorized document versions with identifiable original locations, processing context and restrictions under the existing [ingestion model](../architecture/source-ingestion-and-document-processing.md). Missing/inaccessible sources and incomplete processing remain explicit; they do not establish evidence of absence.
2. An authorized actor explicitly selects the local General Intelligence Pack and analytical purpose. Host validation and Runtime contracts constrain the accepted mandate, actual capabilities, inputs and resources; selection grants no privileges.
3. Permitted extraction produces attributable Claim proposals using the authorized AI capability, preserving actual source references and component/Pack/model/configuration context. A deterministic test adapter may exercise the conceptual flow before real AI is available, with its test identity and simulated results clearly identified rather than claimed as validated real-model performance.
4. Mandatory Layer 1 checks validate proposal structure, reference existence/current admissibility, authorization and attribution. Permitted admission remains under the Core-controlled boundary. Invalid references are not invented or repaired, and passing validation does not certify semantic support. Optional Layers 2/3 produce separate attributable assessments; absence, uncertainty and disagreement remain explicit.
5. Knowledge preserves both attributable assertions with their Evidence, Provenance and actual admission/assessment limitations. The consumer's validated contract controls any further analytical use under MVP1-F; an admitted Claim is not automatically usable for every purpose.
6. An authorized analytical Step identifies a possible contradiction where its contract permits, preserving any lack of established support or required context. It produces an Interpretation of the possible conflict, not a universal declaration that either Source is wrong.
7. Present both Claims, their permitted source references, relevant uncertainty, validation/assessment limits and possible disagreement to the authorized user. A presentation cannot conceal incomplete extraction or imply complete, verified analysis merely because execution succeeded.

Current restrictions apply at each relevant use boundary. [ADR-040](../architecture/decisions/0040-revocation-and-derived-information-lifecycle.md) continues to govern revocation, derived content, retention and deletion; neither admission nor local execution creates permanent access or unlimited historical retention.

### Minimum Observable Responsibilities

The documentation establishes these acceptance criteria without implementing tests or selecting schemas/interfaces:

- The two captured versions and actual locations remain identifiable; missing sources, incomplete extraction and access/processing gaps are visible.
- Each proposal, mandatory check and any optional assessment has its actual producer, inputs, configuration, authority and relevant result/limitation context. Test responses are distinguishable from real AI execution.
- Both assertions remain attributable without destructive overwriting. Invalid references, unsupported assertions and absent semantic assessments do not silently appear validated, supported or complete.
- Each consuming Step exposes its applicable contract/use basis and carries relevant limitations downstream; a stricter requirement cannot be satisfied by merely admitting a Claim or permitting exploratory use elsewhere.
- The user can inspect the permitted assertions, sources, possible contradiction and unresolved context without being told that either Source is automatically correct. Technical status, analytical fulfillment, coverage, support and review remain distinct.

## Hypothetical Example: Different Founding Years

Two captured documents describe the same company: document version A states a founding year of 1998 at its actual paragraph location; document version B states 2001 at its actual paragraph location. Under the accepted mandate, an authorized General Intelligence Pack component uses a local AI model to extract two Claim proposals. Each retains its own document/version/location, claimed Evidence role, producing component/Pack/model/configuration and supplied context.

The Core performs Layer 1 checks and records permitted proposals with their actual Provenance and admission/support limitations. Valid locations do not prove that either passage supports the extracted assertion or that either year is true. A missing or invented location remains a failed/limited proposal rather than being silently repaired; the two assertions do not overwrite one another.

No semantic assessment has yet run, so semantic support is not marked passed. If permitted, a separately attributable Layer 2 assessment can examine whether each passage supports its Claim, contradicts it or fails to establish it. Reusing the same model for this logically distinct assessment is not independent model corroboration. An authorized human may add a separate review; conflicting assessments remain visible and neither overwrites the Claim or original model output.

An exploratory consumer may identify a **possible** contradiction from the preliminary assertions only if its effective contract explicitly allows that use with support gaps disclosed. A consumer requiring established support cannot treat either an existing locator or missing assessment as fulfillment; it may need further assessment/review or remain blocked/deferred under its contract. Any resulting Interpretation retains those limitations and the possibility that one Source means founding while the other means incorporation. The user sees both Claims and permitted references with the unresolved support/context, rather than an automatic declaration that either document is correct or a proven factual conflict exists.

Replacing the model creates a distinguishable configuration, requires the applicable ADR-050 reassessment and does not inherit earlier verification. Material analytical changes use a new linked Run; earlier proposals, assessments and execution context remain historically attributable as permitted. A successful deterministic demonstration would exercise this responsibility chain without demonstrating actual model quality.

## Remaining OPEN QUESTIONS

Accepted MVP1-A/B/C and unchanged MVP1-D/E/F constrain only their stated MVP1 responsibilities. The bounded first mandate/contracts resolve the initial increment's minimum context, not these broader full-platform or implementation questions:

- **OPEN QUESTION:** Universal Claim-writing authority across future Pack types; complete Claim/Evidence/locator schemas; advanced semantic deduplication; domain-specific admission procedures; detailed human-review governance; and derived Claim versus Interpretation policies beyond this MVP1 boundary.
- **OPEN QUESTION:** General Pack selection, installation, packaging, integrity, dependency resolution, compatibility, activation, isolation, sandboxing and update mechanisms. No universal selection algorithm or long-term execution-isolation design is accepted here.
- **OPEN QUESTION:** Specific model families/versions, prompt formats and generation techniques, context-window management, runtime products and protocols, quantization, hardware profiles, detailed validation schemas, benchmark methods/quality thresholds, multi-model orchestration and optional semantic-assessment methods. No mandatory second model, fixed confidence score, universal support threshold, automatic arbitration procedure or universal human review is introduced.

The [MVP1 README](README.md) and [readiness review](implementation-readiness.md) distinguish the now-established documentation basis for a bounded deterministic increment from actual execution prerequisites and safely deferred general mechanisms. This change introduces no functional code, tests, runtime product, model, schema, API, database or infrastructure. The platform-wide architecture and unresolved broader responsibilities remain intact.
