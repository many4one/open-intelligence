# Provenance and Evidence – v0.10

> **Konzeptdokument der Architekturrevisionen v0.1–v0.10, kein Umsetzungsstand.** Was davon heute gilt,
> steht in der Tabelle [Geltungsstatus heute](decisions/README.md#geltungsstatus-heute-stand-25112026); was
> gebaut ist und als Nächstes kommt, in [docs/plan.md](../plan.md). Begriffe von heute: [CONTEXT.md](../../CONTEXT.md).

## Evidence Chain

Where possible, a result must expose the following general conceptual chain:

**Output → Interpretation and applied rules → Claims → Evidence → Fragment or addressable location → captured original / original location context → Source.**

Source denotes the information origin/Provenance context; captured original denotes the concrete content/version observed or acquired from it. Document is the established document-oriented form of captured original content. The document-oriented special case is Source → captured Document version → Fragment → Evidence. Non-document Evidence may instead reference captured structured/media content through an addressable original location.

Additional inputs, such as company self-reports and assumptions, remain explicitly identifiable. Without a complete Evidence chain, a result may exist as a proposal, but must not be presented as fully supported by Evidence.

Provenance describes where an object comes from and how it was produced. Evidence describes how a specific source location supports, refutes, or contextualises a particular assertion. Correct Provenance alone proves neither the truth of the Source nor the correctness of the Interpretation.

## Minimum Domain Requirements

| Conceptual target | Required traceable information |
| --- | --- |
| Captured original version | Provenance, capture time, known publication/validity information, integrity verification, and applicable access/usage/disclosure/retention conditions |
| Derived artefact | Input reference, transformation, component version, parameters, and known losses |
| Fragment / addressable location | Captured original version, appropriate original-location context, and traceable link to the original |
| Claim / Evidence | Assertion, source location, evidentiary role, extraction run, context, and review history |
| Interpretation / Output | Input objects, Pack version, rules, components, assumptions, and result status |

A locator may identify, for example, a PDF page and region, an HTML section, a table cell, a structured record/field, an image region, a media time span, or a compound-resource part. It must address a specific version; a mutable URL alone is insufficient. Integrity verification detects changes but does not guarantee authenticity or truth.

OCR, translation, and normalisation are derived content. Uncertainty in the mapping to the original location is made visible. Extraction errors are handled through new versions or corrections to derived knowledge, not by editing the original version.

## Example: Funding Recommendation

The recommendation “Programme X is suitable, subject to verification of the company size category” references:

- The Claim about the target group and the original paragraph that supports it.
- The Claim about eligible activities and the corresponding table.
- The project objectives from a private Document with its own Provenance.
- The matching rule of the specific Pack version.
- The unresolved company size and the resulting unknown satisfaction of this condition.

A later FAQ with a different deadline can lead the Knowledge Extraction component to propose another Claim with Evidence under the active specifications, execution contract, and host policy, followed by a visible conflict check. It does not silently replace the earlier guidelines. The domain-specific hierarchy of Sources is a Pack rule that must be supported by Evidence and evaluated.

## Reproduction, Access, and Boundaries

A run records inputs, versions, configuration, and the components actually used. Where permitted, artefacts needed for repetition are retained. For non-deterministic components, an exactly repeatable run is distinguished from a comparable Evaluation; identical generated text is not promised.

Public reports may contain Evidence references or sanitised examples only when their disclosure is authorized and does not expose protected Sources or metadata. Consumers must understand relevant support or independent-review limitations to the extent permitted, without revealing protected source existence, identities, locators, or reasons. Restricted or deleted context can limit reproducibility; report the permitted consequences without implying full reconstruction. If required context cannot be disclosed, a qualified output must still satisfy the consuming contract or be withheld from that use. Immutability does not imply indefinite retention.

## v0.2 Provenance Across Packs and Extensions

The [Intelligence Pack Model](intelligence-pack-model.md) extends the existing Evidence chain with the origins of contributing definitions, rules, mappings, workflow steps, prompts, and optional executable extensions. Execution records distinguish requested capabilities from actual grants and identify exact Pack versions, actual model and model version, configuration, and extension state. For Evaluation, the actual provider and parameters are also recorded; required or preferred AI capabilities and recommended models do not replace the record of what was actually tested.

In EU Funding Base Pack + Germany Funding Pack + Energy Efficiency Pack + Private Funding Consultancy Pack, eligibility Claims retain references to programme Document versions and Fragments. German schema mappings retain their originating Pack and transformation context; energy checks retain their rules and inputs. The private ranking retains input Claims, algorithm state, configuration, and assumptions without altering Community Pack Evidence. Its score is an Interpretation or derived calculation, not Evidence that funding will be approved.

Private algorithm details and private project facts need not be published. Limited reviewer access is disclosed rather than treated as full independent reproducibility. Discovery proposals retain Evidence, Provenance, and the context of discovery through review and possible inclusion in a future Pack version. Concept acceptance does not confirm each individual Claim.

User and organisation data are private by default. Explicit contribution creates a distinct reviewed and sanitised community proposal or test case only after rights checks and authorised disclosure; it does not automatically expose the private record.

**OPEN QUESTION:** How are cross-Pack rule, mapping, extension, capability, and contribution records represented while preserving private access boundaries?

## v0.3 Knowledge History and Competing Views

The [Knowledge Architecture](knowledge-architecture.md) defines Evidence roles as support, contradiction, qualification, or context. The Source assertion, its extracted Claim, and any resulting Interpretation remain distinct. Contradictions and corrections add traceable history rather than deleting competing Claims. Relationship projections retain Relationship → Claim(s) → Evidence → Fragment or addressable location → captured original / original location context → Source, together with their producing view and selection context. Events retain Claims about occurrence, participants, and time. Multiple Claims can support, contradict, constrain, or temporally qualify both Relationship and Event representations. Entity references may be used during Claim proposal; these dependencies are not a prescribed pipeline or physical storage design.

Entity Resolution retains original mentions/references, Evidence and matching signals, producing context, uncertainty, review decisions, and later reversals. Merges and splits preserve original Claims, Evidence, and historical result inputs. Claimed real-world validity, Source statement/publication time, capture/observation time, and analysis/Interpretation time are separate; an earlier-knowledge reconstruction must not silently include later discoveries.

General, specialised, and human-produced Interpretations retain inputs, reasoning, assumptions, Pack/component versions where applicable, actual model/configuration where used, identity and temporal context, Evaluation status, and review history. Human confirmation is an attributed decision, not a rewrite of captured original content or a Core truth verdict. Uncertainty records distinguish extraction, identity resolution, Source reliability/modality, Evidence quality, domain uncertainty, and Interpretation confidence without a universal score.

Generated Pack drafts preserve their originating discoveries and Evidence but do not trigger publication, installation, permission grants, or community contribution. The existing private access, retention, explicit sharing, sanitisation, and rights-check boundaries continue to apply.

**OPEN QUESTION:** How are Claim refinements, equivalence links, projection membership, identity reversals, review revisions, and temporal availability formally referenced while preserving complete Provenance?

## v0.4 Acquisition and Processing Context

[Source Ingestion and Document Processing](source-ingestion-and-document-processing.md) extends the existing Provenance requirements to acquisition attempts, original-version context, derived representations, structure, quality outcomes, and processing/retrieval Chunks. Repeated capture, copied content, and overlapping Chunks do not automatically establish independent corroboration.

A Chunk is conceptually a content unit for processing or retrieval; it does not automatically serve as a canonical Evidence location. Original-location and context mappings must remain available, including uncertain or lossy transformations. Whether Chunks and Fragments coincide, require separate identities, or use particular mappings remains an **OPEN QUESTION**.

Private content remains restricted through derived processing and analysis preparation. Acquisition and processing history remain identifiable when content is refreshed or reprocessed; source rights, deletion, and retention limitations still apply. This adds no final locator, schema, API, storage, or implementation decision.

## v0.6 Mandatory Run and Decision Provenance

[Analysis Runtime and Orchestration](analysis-runtime-and-orchestration.md) and [ADR-016](decisions/0016-mandatory-provenance-core.md) establish a mandatory Provenance core, with optional richer detail. Execution references Analysis Run, starting Plan and immutable analytical mandate, authorized execution adaptations, Analysis Step, Execution Attempt, Actor or Component, Component Version, Intelligence Pack and Pack Version where applicable, Input/Output/Evidence References, Execution Status, Timestamp, and Configuration Fingerprint. Non-Pack execution or absent Evidence is identified explicitly. Actual configuration, policy/grants, budgets/consumption, and validation/intervention decisions remain reconstructible; a fingerprint alone is insufficient.

AI execution additionally retains Model Identity, Model Version, Prompt or Prompt-Template Identity, Context References, and Tool Outputs / Tool References, with actual model/configuration and existing Evaluation context. References identify the effective versions and supplied context, not later edited templates. No fingerprint algorithm, locator, ID format, or record schema is selected.

Distinguish **evidence provenance** (assertion-to-captured-original-location support), **analytical provenance** (Claims, Findings, rules, assumptions, Pack outputs, and Interpretations), **execution provenance** (Run/Plan/Step/Attempt, components, tools, status, policy, and consumption), and **human decision provenance** (edits, approvals, interventions, Assessments, Resolutions, and supersession). AI recommendations, Runtime validation, and policy decisions are separately attributable. These relationships augment the Evidence chain rather than turn an execution log or workflow Resolution into Evidence of Source truth.

An auditor follows a Finding to its producing Pack/component and Attempt, Step, starting Plan/mandate and actual execution context, Run, inputs, tools/context, Evidence, and decisions. Initial Run definitions and analytical mandates, prior Attempts, starting Plans, conflicting Assessments, and earlier Resolutions are not overwritten by retries, within-mandate adaptations, new linked Runs, or reconsideration. A Resolution is authoritative only in its organizational/workflow scope, never a global Core truth.

Auditability reconstructs decisions, inputs, authority, configuration, execution history, and known limitations; it is not synonymous with deterministic reproduction. Exact replay can be limited by non-deterministic models, unavailable services/historical model versions, changed third-party state, or deleted/restricted data. These limitations remain visible, and fingerprints without meaningfully reconstructible context do not establish auditability.

A material analytical modification creates a new linked Run under [ADR-024](decisions/0024-one-analytical-mandate-per-run.md); v0.5 in-Run analytical Plan Revisions remain historical. A new Run may reuse valid earlier content or intermediates under [ADR-027](decisions/0027-provenance-preserving-internal-reuse.md). Reuse identifies the original producer/Attempt and actual inputs/configuration, the consuming Run, and the reuse decision/limitations; it must not appear as fresh computation or silently change original Evidence or human decision context. [ADR-029](decisions/0029-dependency-aware-stale-and-invalidation-semantics.md) constrains that reuse: changed relevant dependencies may make an artifact stale for the consuming context, without deleting or retroactively invalidating its historical record. Staleness is distinct from explicit supersession and failed execution; new Runs do not invalidate all earlier artifacts automatically.

Provenance must explain relevant changed dependencies and downstream relationships, what was reused/recomputed, what remained potentially affected or stale, and why recomputation was deferred or omitted, together with original producing and consuming Run/context. Precise inspection remains available; semantic rules are decided while dependency representations, propagation algorithms, and recomputation scheduling remain open. [ADR-034](decisions/0034-dependency-aware-recalculation-control.md) adds distinct impact, reuse-validity, recomputation-need, authority, selection, and scheduling/deferral responsibilities; an impact report is not permission to execute.

Inspectability does not imply mandatory exposure of internal complexity. Mandatory Provenance remains reconstructible for authorized inspection/audit as permitted by applicable access, disclosure, retention, and deletion requirements, even when Run/Step/Attempt, dependency, and reuse detail is outside default human interaction. Meaningful restrictions and incomplete support remain visible only in a form the consumer may receive; withholding protected detail cannot be represented as complete independent inspectability.

The mandatory core does not require perpetual retention of every raw intermediate payload. Access, usage, disclosure, privacy, proprietary content, and retention restrictions still apply. Missing or deleted payloads and restricted configuration details must expose their impact on audit/reproduction; non-deterministic AI does not promise exact replay. Retention/detail levels and protected audit access remain OPEN QUESTION; optional detail cannot remove mandatory attribution and decision history.

### v0.7 Contract, Partial-Input, and Uncertainty Context

The [current Runtime reference](analysis-runtime-and-orchestration.md#mandatory-provenance-requirements) integrates ADR-030 through ADR-034 into mandatory traceability: contract origins/versions and task-specific proposals; validation/authority and actual consumption basis; missing/conditional/partial input and hypothesis context; intended versus completed work; structured support, contradictions, assumptions, and limitations; and reuse/recalculation/deferral reasons with resources and linked Runs. Unknown dependency information remains visible. Reused or recomputed outputs retain their original producing versus consuming/new execution context; earlier outputs and review decisions are not rewritten.

[ADR-033](decisions/0033-structured-uncertainty-and-domain-extensions.md) defines the common uncertainty minimum and appropriate domain extensions. Source reliability, evidence strength, execution success, completeness, and human acceptance remain distinct. Access-restricted evidence or configuration must disclose its audit limitations rather than disappear from support/uncertainty summaries; Provenance never grants disclosure rights. No universal calibrated probability, uncertainty schema, or retention policy is selected.

## v0.8 Access, Disclosure, and Lifecycle Accountability

The shared [Security, Privacy, and Access](security-privacy-and-access.md) boundary governs Provenance consumption and disclosure. Authorization decisions and denied operations retain attributable actor/purpose/mandate, operation/data scope, binding restriction, and relevant consequence context as permitted. Internal accountability does not authorize revealing protected source identities, content, configuration, or metadata to a consumer. Even a locator, title, count, score, existence check, error, or coverage report can disclose protected information. Consumers receive an authorized explanation of support and audit limitations without acquiring access through the explanation itself.

[Retrieval and Information Access](retrieval-and-information-access.md) preserves requested versus actually examined scope, original/derived distinctions, relevant source and combination lineage, identity/time/version/filter context, exclusions, inaccessible material, processing gaps, and uncertainty needed by ADR-030 contracts. These are traceable conceptual responsibilities, not required fields. Selection/ranking is neither Evidence validity nor truth, and selected results do not automatically become Claims, Findings, or Interpretations. Restriction-preserving combination includes the purpose/context of multi-source analysis and indirect disclosure risks in derived results. Structured uncertainty and coverage limits must survive permitted downstream use under ADR-032/033.

External AI processing additionally retains relevant provider/destination, model/configuration, processing, authorization, and disclosure context under ADR-039; actual supplied content/context must be distinguishable from requested processing. Read permission, a privacy transformation, or a model's request does not independently authorize transfer. Prompts and tool outputs remain untrusted data; they cannot grant permissions. Accountability requirements do not imply perpetual retention of protected payloads or disclosure of private configuration.

[ADR-040](decisions/0040-revocation-and-derived-information-lifecycle.md) conceptually resolves the relationship between revocation, applicable deletion, and historical accountability. Earlier lawful access is no permanent entitlement. Relevant dependency/Provenance relationships inform effects on originals, indexes, derived knowledge, reused artifacts, and downstream outputs without assuming every artifact has identical restrictions. Analytical historical integrity, current accessibility, and physical retention remain distinct: preserve attributable history as permitted without silently rewriting prior execution or using immutable records to retain protected content against applicable deletion requirements. Restrict further use, suppress disclosure, invalidate reuse, withdraw, or delete where applicable, and expose resulting audit/reconstruction limitations only as authorized. Audit records and references cannot bypass revoked access or deletion requirements. Neither indefinite historical retention nor universal physical deletion is promised; ADR-029/034 reuse/currentness and ADR-024 new-Run boundaries remain in force.

## v0.9 Review, Release, and Action Accountability

[Human Review and Collaboration](human-review-and-collaboration.md) extends review attribution to identifiable targets/versions, reviewer or accountable actor, considered Evidence/context, scope, reasoning, timing, and history. Task assignments and concurrent contributions remain distinguishable from actual decision authority. Independent opinions, reconsideration, escalation, unresolved authority, and scoped supersession cannot silently overwrite one another. Finding Assessments/Resolutions retain ADR-021/022 meaning; other targets keep their own semantics. A correction alone is review/knowledge history; renewed materially changed analysis identifies its reason, prior work, and new linked Run, preserving original producing context and compatible reuse decisions.

[Outputs and External Actions](outputs-and-external-actions.md) retains output identity/version, source analysis, producing actor/component, relevant Evidence/assumptions/uncertainty/coverage/method limits, review context, and release authority for the specific version and recipient/destination/purpose. Actual release and later corrective versions/artifacts remain attributable. An accepted Finding/Resolution, a released deliverable, and sending/submitting that deliverable do not substitute for one another's authorization.

Action history distinguishes proposal/intention, authorization/approval, actual attempt, supplied artifact/version, destination, actor, timing, known response, observed/confirmed effects where available, and limitations. A technical timeout is not proof of no effect; missing confirmation cannot become either confirmed failure or success. Verification, reconciliation, further attempts, withdrawal, or compensation have their own attributable context and authorization; no remedy erases the earlier attempt. Analytical Retry/Rerun never implies repeating an external effect. This is traceability of conceptual responsibilities, not an action schema or delivery guarantee.

Review, release, action, and audit context remain subject to actor-specific access, protected metadata, current restrictions, revocation, and applicable deletion under the shared [Security, Privacy, and Access](security-privacy-and-access.md) boundary. Preserving release/version history does not grant unlimited retention of protected content or reveal private source identities through citations. Detailed review/task representations, release approval mechanisms, effect verification, delivery, reconciliation/compensation, and audit lifecycle mechanisms remain OPEN QUESTIONS.

## v0.10 Evaluation, Registry, and Operational Context

[Evaluation](evaluation-system.md) identifies the actual evaluated object/configuration/version, task, inputs, benchmark or assessment/reference basis, execution context, limitations and reproduction conditions. Reference judgements retain author/authority, Evidence, assumptions, scope/version and assessment method, including disputes. Changed references or configurations preserve historical report meaning; applicability and selective re-evaluation decisions retain their relevant change/risk/dependency basis without transferring unsupported verification. Quality, coverage, uncertainty, cost/runtime, operational reliability, review and Board statements remain distinguishable.

[Community Registry and Exchange](community-registry.md) preserves artifact identity/version/origin and the distinction between published information, local references, adoption, integrity, compatibility, Evaluation, activation and permitted execution. Feedback corrections, moderation context, withdrawals and supersession remain attributable as permitted without silently changing the artifacts earlier Runs referenced. Private activity, discoveries, Evaluation inputs and diagnostic context are not automatic contributions. Exchange follows explicit disclosure authority and applicable rights; Registry/Board status confers no permission.

[Operations and Diagnostics](operations-and-diagnostics.md) distinguishes failure/resource/recovery diagnosis from mandatory analytical Provenance while retaining appropriate relationships to actual Runs/Steps/Attempts and decisions. Diagnostic detail cannot replace the mandatory core or become an unrestricted copy of documents, prompts, credentials, private Evidence or metadata. Recovery/update context identifies actual versions, known completed/interrupted work, reused artifacts, changed dependencies, permitted continuation/new linked Runs and uncertain external effects without erasing history or claiming unconfirmed success. Current access, retention, revocation and deletion obligations apply to diagnostics, backups, audit and recovery material; neither offline operation nor debugging grants broader access or indefinite retention. Detailed collection, logging, audit lifecycle, backup/checkpoint and recovery/update methods remain OPEN QUESTIONS.

## Open Questions

- **OPEN QUESTION:** How are captured originals and addressable original locations represented across content types? Captured original remains a conceptual role, not a mandatory persisted CapturedOriginal Core object; no universal locator schema is selected.
- **OPEN QUESTION:** Which locator, integrity, and exchange formats are mandatory?
- **OPEN QUESTION:** Which detailed deletion procedures, legal retention determinations, erasure propagation, retention schedules, protected audit representations, and audit-data lifecycle realize ADR-040? The conceptual reconciliation of historical integrity with current access and applicable deletion is decided; its mechanisms remain open.
- **OPEN QUESTION:** Which review methods permit meaningful assessment of public results supported by private Evidence without disclosing protected content or metadata? ADR-036/038 establish purpose-bound combination and restricted coverage disclosure, not a universal review protocol.
- **OPEN QUESTION:** Which reproducibility levels apply to non-deterministic analyses?

## Accepted Storage Extension

[ADR-059](decisions/0059-multimodal-assets-and-original-integrity.md) defines version-bound original integrity and modality locations, with ADR-061 covering permissible persistent accountability and deletion limits. The [focused coverage review](storage-architecture-review.md#formal-acceptance-and-consistency-verification) records formal acceptance of ADR-058 through ADR-061, consistency with earlier accepted decisions and bounded MVP1-08 Draft PR #21, and remaining profile choices and verification. These accepted responsibilities preserve this reference's OPEN QUESTIONS and existing semantics. This acceptance changes documentation only; it establishes no production durability, cloud readiness, secure deletion or multi-user isolation, and starts no MVP1-09 work.

[ADR-058's historical interpretability requirement](decisions/0058-storage-architecture-and-portability.md#historical-interpretability) keeps retained results and permitted descriptive Provenance understandable without installed historical Packs, models or application executables. This is distinct from executable reproducibility; deleted/inaccessible context limits interpretation and verification as disclosed under ADR-016/040, without requiring prohibited retention.
