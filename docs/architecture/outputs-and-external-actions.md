# Outputs and External Actions – Architecture v0.10

> **Konzeptdokument der Architekturrevisionen v0.1–v0.10, kein Umsetzungsstand.** Was davon heute gilt,
> steht in der Tabelle [Geltungsstatus heute](decisions/README.md#geltungsstatus-heute-stand-25112026); was
> gebaut ist und als Nächstes kommt, in [docs/plan.md](../plan.md). Begriffe von heute: [CONTEXT.md](../../CONTEXT.md).

## Purpose and Scope

This document defines conceptual responsibilities for preparing deliverables, managing versions and releases, authorizing disclosure, and performing external actions with attributable outcomes. It explains the four accepted decisions [ADR-045 through ADR-048](decisions/README.md#architecture-v09-human-review-collaboration-outputs-and-external-actions), preserving **breadth before detailed implementation; simple for humans, precise internally**. These are logical responsibilities, not mandatory separate services, interfaces, or implemented workflows.

The shared [Security, Privacy, and Access](security-privacy-and-access.md) architecture governs actual authority, current permissions, purpose-bound use, restrictions, external AI disclosure, and revocation. This document applies that model rather than creating another permission hierarchy. [Human Review and Collaboration](human-review-and-collaboration.md) describes review contributions and scoped determinations. Neither review, release, nor external execution makes the Core a truth authority.

## Distinct Concepts

| Concept | Meaning and boundary |
| --- | --- |
| Analytical result | An attributable Finding, Interpretation, calculation, or other analysis output under its actual mandate and dependencies; it is not automatically a releasable deliverable |
| Output draft / deliverable | A report, recommendation, structured result collection, Evidence summary, funding application, exportable dataset, human-readable document, or other domain-specific artifact prepared for an intended use |
| Artifact version | An identifiable form of an output with its producing context and changes; an evolving draft does not silently replace a prior version or immutable analytical result |
| Review contribution / scoped determination | Object-specific judgement and authority under the review model; Finding Assessments and Resolutions retain their own meanings and are not universal output statuses |
| Release authorization | Applicable authority for releasing a specified artifact/version in a stated review, recipient, purpose, and disclosure context; it does not prove that release or delivery occurred |
| Actual release / disclosure | The attributable making available, disclosure, export, or publication of the specific authorized representation in its actual context; this is distinct from analytical success and from any subsequent external action |
| Action proposal | A proposed consequential operation with intended purpose, destination, scope, supplied artifact/version where relevant, and significant consequences; proposing is not executing |
| Action capability and applicable approval | Host-authorized operational authority and any policy-required approval for that actual operation; review acceptance and release authorization are insufficient substitutes |
| Action execution attempt | An actual attempt to perform an authorized operation, with actual supplied content, actor/component, destination, timing, and execution context |
| Observed response / confirmed effect | What was observed and what effect is established, to the extent known; transmission, local completion, an acknowledgement, and the intended real-world effect are not interchangeable |

These distinctions establish no universal lifecycle state vocabulary, final object schema, or mandatory sequence for every output. A Finding, an ACCEPTED Resolution about that Finding, a released document, and a submitted application remain separate. The existing execution, completeness, evidential-support, and review dimensions under ADR-032/033 also remain separate from release and external-effect outcomes.

## Responsibilities and Inputs and Outputs by Role

| Role | Relevant inputs | Responsibility / outputs | Authority boundary |
| --- | --- | --- | --- |
| Output-producing actor/component or Pack | Source analysis, supporting context, intended purpose/recipient, output requirements and restrictions | Prepare attributable draft versions and changes with source lineage and limitations | Preparation cannot rewrite immutable analysis, grant disclosure, or authorize actions |
| Authorized reviewer / applicable release authority | Specific review target/version, Evidence/context, criteria, policy and eligibility | Review contributions, corrections, scoped determinations, and release decisions where authorized | Assignment, access, a positive Assessment, or Resolution does not grant release rights |
| Host and authorized administrative policy | Actual actor/delegation, purpose, operation, destination, data/artifact scope, current restrictions and resources | Govern grants and applicable approval conditions through the shared security boundary | Human approval, AI instructions, retrieved content and Pack definitions cannot create missing capabilities |
| Disclosure/release responsibility | Specific representation/version, intended recipients and purpose, contributing restrictions, review context and current authority | Validate eligibility and disclosure; make permitted release/disclosure attributable or explain why it cannot proceed | Analysis permission is not publication permission; prior release is not permanent permission |
| Action planning / proposing component | Intended effect, scope, destination, supplied artifact, known risks and resource context | Explainable action proposal and requested capabilities/approval | Useful recommendations and prepared content are not execution grants |
| Runtime / action-performing component | Valid current action authority, applicable approval, scope/content, destination and limits | Validate at execution boundaries, perform permitted attempts, preserve response/effect distinctions | Mode selection and earlier approvals do not override changed restrictions or justify unsafe repetition |
| Effect verification / reconciliation / authorized intervention | Prior attempt context, known responses and effects, uncertainty, current authority and limits | Establish what can be known, reconcile inconsistent observations, determine permissible further action or retain explicit uncertainty | Follow-up checks and remedial operations require their own applicable permissions and resources |
| Provenance / lifecycle responsibility | Output versions, reviews, release decisions/events, action attempts, observed effects, restriction changes | Permitted attribution, dependency/lifecycle assessment and qualified audit context | History is not a route around protected content, revoked access or deletion requirements |

The same authorized person may fulfill several responsibilities in a single-user installation. No artificial team, mandatory reviewer count, fixed role hierarchy, or required manual approval for every action is established.

## Versioned Preparation, Review, and Release

[ADR-045](decisions/0045-versioned-outputs-and-release-lifecycle.md) requires an output to retain its identity, relevant version context, producing actor/component, source analysis and Provenance. Drafts may evolve through attributable versions. Corrections to already released content create identifiable subsequent versions or corrective artifacts; they do not silently replace release history. An output version must remain distinguishable from the original Sources and from the analytical objects on which it depends.

A technically completed artifact is not automatically reviewed, eligible for release, or authorized for disclosure. Review and release eligibility concern the actual artifact/version, applicable criteria and authority, intended use, current permissions, and contributing context. A release identifies the specific artifact/version, applicable review and authority, and disclosure context. Review of one version cannot silently approve materially changed content in another. Review criteria can differ by output type; the Finding-specific Assessment and Resolution vocabularies are not imposed on drafts or releases. Reviewing or releasing a deliverable does not automatically verify its producing Pack, model or composed configuration; Evaluation retains its separate scoped validation responsibilities.

Releases preserve relevant Evidence, assumptions, uncertainties, coverage gaps and methodological limits under ADR-030/032/033. Shortening a report cannot silently make incomplete analysis definitive or discard relevant contradictions. Stale, superseded, restricted or withdrawn inputs are assessed for the actual consumption and release purpose under ADR-027/029/034/040. An explicit historical comparison may be usable where a current conclusion would not be; neither use bypasses current authorization or the consuming contract.

Draft correction, editing or release alone need not create a new Analysis Run. A presentational correction can produce a new output version with attributable changes while preserving its source analysis. If an accepted correction materially changes analytical assumptions, identity, relevant inputs, scope, parameters or downstream analytical decisions and renewed analysis is required, ADR-024/044 require an authorized new linked Run. Only compatible, currently permitted work may be reused. Output editing cannot disguise reanalysis inside a completed or started Run or silently rewrite its Findings and Interpretations.

## Purpose-Bound Disclosure and Publication

[ADR-046](decisions/0046-purpose-bound-output-disclosure-and-publication.md) applies the v0.8 security model to actual recipient, purpose and disclosure context. A positive Assessment or ACCEPTED Finding Resolution does not grant disclosure or publication rights. Permission to analyze does not imply permission to share the resulting deliverable. Applicable Host grants, source restrictions, derived-information restrictions and current authorization govern release, disclosure, export and publication independently of analytical or review success.

Contributing information and indirect inferences remain relevant under ADR-036. A summary, recommendation, aggregate, inferred Relationship or shortened report can reveal restricted information without quoting its Source. Protected Evidence, citations, locators, source identities and other metadata must not leak through output content, references, attachments or release context. Redaction, anonymization or another transformation is not automatic permission to publish; it creates a derived representation whose permitted use must be assessed.

Internal inspection, limited external sharing and public publication can have different permitted conditions and require different authorized representations. Additional human review may be required by policy and risk; no universal legal review, signature, classification or approval count is selected. If protected context cannot be disclosed, the permitted output must still communicate relevant limitations and satisfy the consuming contract, or be withheld from that use. Restricted support cannot be silently presented as complete independently inspectable Evidence.

Release authorization, actual release/disclosure, responsible actors, relevant restrictions, recipient/destination and purpose remain attributable. A release does not automatically authorize sending a message, submitting an application, changing an external record, making a payment, or another external action. If realizing a release itself performs consequential publication or delivery, that operation must also satisfy the external-action boundary; naming it a release does not avoid action authorization. Revocation or changed restrictions can constrain subsequent disclosure, re-release, reuse, withdrawal or retention under ADR-040.

## Policy-Controlled External Actions

[ADR-047](decisions/0047-policy-controlled-external-actions.md) covers consequential operations such as an authorized message, funding submission, external record update, workflow-item creation or permitted external-service operation. External actions remain distinct from analytical computation and output preparation. An action proposal should make significant intended consequences, destination, supplied content/version, operation scope, approval needs and relevant uncertainty understandable without requiring inspection of execution graphs.

Execution requires sufficient Host-authorized capability, a permitted actor or delegated authority, an allowed operation and destination, applicable purpose, and approved scope. Current restrictions, disclosure rights and resource limits apply. Human approval is not a replacement for missing capabilities. Approval of one operation must not silently extend to unrelated operations, recipients, destinations or materially changed content. Applicable authorization and approval conditions must remain valid at the relevant execution boundary; an old approval cannot override later revocation.

The Assisted, Supervised and Autonomous Modes of ADR-020 remain supported. Policy can permit bounded automatic execution of predefined actions, while higher-risk or out-of-scope proposals may need explicit human approval or remain prohibited. Autonomous Mode is not unrestricted authority. No mandatory approval threshold, universal human review for every operation, or action-specific role hierarchy is established. Untrusted retrieved content, tool outputs, generated prompts and Pack definitions cannot grant additional capabilities.

ADR-039 governs external AI processing and its disclosure. An allowed model invocation does not authorize the model or agent to submit, send, modify, or otherwise act externally. Conversely, action authority does not automatically permit supplying protected content to an external model during preparation. If an operation crosses both boundaries, each must be satisfied. A materially changed analytical mandate still follows ADR-024; action planning and approval cannot authorize hidden analytical changes.

## Attempts, Effects, and Safe Further Action

[ADR-048](decisions/0048-external-action-outcomes-and-retry-safety.md) distinguishes intended/proposed action, authorization, actual attempt, observed response and confirmed effect where available. A sent request or locally completed Step does not establish external success. A technical failure or timeout does not prove that no effect occurred. Missing confirmation remains distinct from confirmed failure and confirmed success; an acknowledgement may establish only receipt rather than the full intended effect. Known limits of confirmation remain explicit.

Externally consequential work must not be repeated blindly while an earlier effect is uncertain. Retry eligibility depends on current authorization, known execution context, risk, and possible duplicate or conflicting effects. Where necessary, verification, reconciliation or authorized human intervention precedes further consequential action. Verification and remedial work themselves require permitted access/operations, disclosure and resource scope. If confirmation cannot be obtained, uncertainty remains visible rather than being converted into either success or failure for convenience.

ADR-014's analytical Retry remains another Attempt of the same Step in the same Run; Rerun and material mandate changes follow ADR-014/024's new-Run boundaries. Neither a technical Retry nor a new Run automatically permits repeating an earlier external effect. Repeating analysis, regenerating a draft, replaying work, or resuming after interruption must not silently resend, resubmit or remutate external information. ADR-020's policy-controlled automatic Retries remain subject to these effect-safety requirements. Budgets and other resource limits apply to attempts, retries, follow-up checks and remedial work.

Cancellation of internal execution, withdrawal of an output or external request, and compensation for an effect are distinct operations. Stopping a Run does not reverse an already performed external effect. Withdrawal or compensation may require separately authorized consequential work, and can itself fail or remain uncertain. Later corrections, reconciliation, withdrawal and compensation retain their relationship to earlier attempts rather than erasing them. No universal undo, transaction, delivery, idempotency, deduplication or compensation mechanism is promised.

## Provenance, Privacy, and Lifecycle

Output provenance connects the artifact/version and its producing actor/component to source analysis, relevant contributing inputs, Evidence, assumptions, limitations, version changes, review context, release authority and actual disclosure. Action provenance distinguishes the plan/proposal, applicable authorization and approval, actual actor/component, action identity/context, destination, supplied artifact/version where relevant, timing, known responses, observed/confirmed effects, uncertainty and follow-up decisions. Requested action and actually attempted operation must remain distinguishable; no schema or identity mechanism is selected.

The mandatory core under ADR-016 remains applicable, including actual AI model/configuration and supplied context where AI participates. Analytical support, human judgement, release decisions, execution responses and external effects are different forms of accountability; an action receipt is not proof of the underlying Claim or of a funding award. Relevant limitations remain understandable while precise context is inspectable only as permitted.

ADR-040 governs originals and derivatives, output versions, released representations, action payloads, response metadata and audit context as applicable. Historical integrity, present accessibility and physical retention remain distinct. Versioned or append-only history is not a right to retain content against deletion requirements, and an earlier release does not guarantee permanent permission to re-release. Preserve attributable release/action history only as permitted, with explicit consequences when supporting content is restricted, withdrawn or deleted. Audit references must not become alternate disclosure paths. No ability to retract all external copies or undo every external effect is assumed.

## v0.10 Scoped Quality Claims, Exchange, and Recovery

[Evaluation](evaluation-system.md) quality assertions in deliverables retain the actual tested configuration, task/reference basis and limitations. Technical completion, human acceptance, publication, popularity, moderation and verified components do not automatically verify the complete workflow or analytical result. Relevant changes require assessment of earlier Evaluation applicability; focused testing does not transfer unsupported verification or change historical reports. [Community Registry and Exchange](community-registry.md) publication of Packs, benchmarks, reports, Board statements or contributed examples applies this document's disclosure/release boundary; discoverability/adoption does not authorize local activation or execution, and private contribution is never automatic.

[Operations and Diagnostics](operations-and-diagnostics.md) applies ADR-055 through ADR-057 to interruption and updates. Offline output preparation may proceed with locally available authorized inputs/capabilities; unavailable remote delivery, submission or verification remains an explicit limitation. Recovery preserves actual output versions, release decisions, attempts, known responses/effects and uncertainty. Restart/continuation never blindly resubmits a consequential action: ADR-048 requires effect-aware eligibility and appropriate authorized verification, reconciliation or intervention. Materially changed analytical meaning follows ADR-024 with a new linked Run; compatible reuse, updates and remedial work retain context/current permissions/contracts/resources. Protected action, diagnostic, backup and recovery information remains subject to lifecycle restrictions, without a universal rollback or external-effect reversal guarantee.

## Hypothetical Examples

The examples illustrate accepted responsibilities without specifying an integration, approval threshold or implementation. Funding examples are hypothetical and do not constitute funding advice.

### Example C: Versioned Funding Application

An AI prepares application draft V1 using an attributable analysis and permitted private applicant information. An expert reviews the specific draft and corrects its presentation, producing V2 with the correction and considered context recorded. This editing alone does not require reanalysis. If a correction instead changes a material eligibility assumption, renewed analysis requires an authorized linked Run and V2 identifies the actual analysis it uses; V1 and its analytical history are not silently changed.

An authorized person approves V2 for release to the specified recipient and purpose after applicable review and disclosure checks. The release identifies V2, the authority, review context and actual permitted representation; private Evidence, citations and indirect inferences remain restricted. V1 approval, if any, is not silently inherited by materially changed V2, and this release is not a global truth or public-publication status. The output is not automatically submitted.

### Example D: Authorized External Submission

The released V2 application is the subject of a separate proposal to submit it to the specified external service for the stated funding process. The proposal identifies the operation, destination, supplied version, scope and significant consequences. The Host-authorized capability and actor/delegation must permit that submission; applicable policy supplies any required human approval or bounded automatic authority. Earlier review and release do not substitute for action authorization.

At the execution boundary, current permission, disclosure rights, applicable approval, unchanged authorized content/scope and resource limits are validated. If restrictions changed after approval, the operation cannot proceed on the earlier approval alone. A permitted actual attempt records its actor/component, destination, V2 and supplied context, timing, authority and observed response. If the service confirms acceptance of the submission, that scoped effect is recorded; it is not proof that funding was awarded. Missing or narrower confirmation remains explicit.

### Example E: Uncertain External Effect

The submission request is transmitted, but a timeout occurs before a response is received. The service may already have accepted V2. The attempt records the transmission and timeout, while the effect remains unconfirmed; neither failure nor success is invented. Repeating the Step cannot blindly resubmit the application.

The responsible component evaluates repeat-execution risk and current authority. Where necessary, permitted verification or reconciliation of the earlier attempt, or authorized human intervention, determines whether further consequential action is safe and allowed. These checks consume resources and may themselves be denied or inconclusive. If uncertainty persists, it remains visible. Any later response, correction, withdrawal or compensation is attributed to the earlier attempt; cancelling local work does not undo an accepted submission. No idempotency or transaction mechanism is selected.

### Example F: Single-User Workflow

A single user operates locally with a self-hosted model and performs the review described in [the review example](human-review-and-collaboration.md#example-f-single-user-workflow). When authorized, that same person can prepare a draft, review and correct it, and authorize a specific version's release for a permitted recipient. The responsibilities remain distinguishable even though they are performed by one person; no artificial second reviewer or mandatory team procedure is required.

A permitted external action still needs the actual Host-granted capability, purpose, destination and scope, current disclosure permission, applicable policy/approval and resource allowance. Policy may permit a predefined bounded action automatically or require that user's explicit approval for a consequential proposal. Running the model locally gives it no independent action authority. An uncertain effect still requires safe verification/reconciliation or intervention rather than blind repetition. The user can understand the proposal, released version and known outcome without inspecting internal graphs.

## Open Questions

The responsibilities for versioned release, independent disclosure authorization, controlled actions and safe treatment of uncertain effects are accepted. Detailed mechanisms remain open and cannot be used to waive those responsibilities.

- **OPEN QUESTION:** Output formats, rendering, editing systems, templates, signatures, storage arrangements, and detailed release-status vocabularies.
- **OPEN QUESTION:** Target-specific review/release eligibility criteria, actor/role representations, risk thresholds, approval mechanisms and workflows, delegation, and exact authorization/approval enforcement. No universal reviewer count or action-approval threshold is selected.
- **OPEN QUESTION:** Detailed policy precedence, disclosure classifications, legal review processes, publication channels, redaction/privacy-transformation algorithms, and domain-specific legal/regulatory obligations.
- **OPEN QUESTION:** External-service adapters, action protocols, effect-verification methods, retry algorithms, deduplication, idempotency, transactions, external coordination and delivery semantics/guarantees.
- **OPEN QUESTION:** Reconciliation and compensation mechanisms, recovery scheduling, and concurrent or in-flight cancellation and response coordination.
- **OPEN QUESTION:** Review/task lifecycle schemas, concurrent editing/conflict-resolution, assignment/notification mechanisms, review interfaces, and Claim creation/domain-specific review authority; see the [review reference](human-review-and-collaboration.md).
- **OPEN QUESTION:** Retention, audit, deletion and revocation implementation; detailed dependency propagation, currentness and release-impact mechanisms; schemas, APIs, databases, frameworks and infrastructure.

No application code, UI, external integration, technology, product/provider, final state machine, commercial model, subscription tier, licensing change or pricing decision is introduced.

## Accepted Storage Extension

[ADR-058](decisions/0058-storage-architecture-and-portability.md) defines authorized investigation export, migration and destination re-import; release and action authority remain distinct. The [focused coverage review](storage-architecture-review.md#formal-acceptance-and-consistency-verification) records formal acceptance of ADR-058 through ADR-061, consistency with earlier accepted decisions and bounded MVP1-08 Draft PR #21, and remaining profile choices and verification. These accepted responsibilities preserve this reference's OPEN QUESTIONS and existing semantics. This acceptance changes documentation only; it establishes no production durability, cloud readiness, secure deletion or multi-user isolation, and starts no MVP1-09 work.
