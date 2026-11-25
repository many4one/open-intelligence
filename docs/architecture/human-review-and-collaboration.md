# Human Review and Collaboration – Architecture v0.10

> **Konzeptdokument der Architekturrevisionen v0.1–v0.10, kein Umsetzungsstand.** Was davon heute gilt,
> steht in der Tabelle [Geltungsstatus heute](decisions/README.md#geltungsstatus-heute-stand-25112026); was
> gebaut ist und als Nächstes kommt, in [docs/plan.md](../plan.md). Begriffe von heute: [CONTEXT.md](../../CONTEXT.md).

## Purpose and Scope

Human review records attributable judgement about a specific artifact and context. Collaboration allows independent people to contribute, reconsider, and take responsibility without turning disagreement into a system failure or a Core truth verdict. A scoped organizational/workflow determination remains distinct from individual review, analytical execution, output release, and an actual external action.

This document applies [ADR-041 through ADR-044](decisions/README.md#architecture-v09-human-review-collaboration-outputs-and-external-actions). It extends the Finding-specific framework in ADR-021/022 without replacing it or imposing its states on unrelated objects. These are logical responsibilities, not mandatory separate services, persisted types, interfaces, or implemented workflows. The principle remains **breadth before detailed implementation; simple for humans, precise internally**.

| Accepted owner decision | Accepted ADR | Conceptual responsibility |
| --- | --- | --- |
| 1B — Extensible Human Review Model | [ADR-041](decisions/0041-extensible-human-review-model.md) | Common attribution and review context with target-specific semantics |
| 2C — Independent Collaborative Review | [ADR-042](decisions/0042-independent-collaborative-review.md) | Independent concurrent contributions, assignment, and reconsideration |
| 3C — Scoped Resolution Authority and Escalation | [ADR-043](decisions/0043-scoped-resolution-authority-and-escalation.md) | Policy-scoped, context-dependent decision authority |
| 4B — Review Corrections and Run Boundaries | [ADR-044](decisions/0044-review-corrections-and-run-boundaries.md) | Separate review/knowledge history from authorized renewed analysis |

## Reviewable Targets and Common Context

Review can concern Findings; Claims and Evidence links; Entity Resolution proposals; Relationships and temporal Interpretations; analytical Interpretations; Intelligence Pack proposals and improvements; output drafts and release candidates; or other domain-specific artifacts. A reviewable target retains its original meaning. An Evidence link is not a Claim, an identity proposal is not a confirmed identity, and an output draft need not become a Finding to be reviewed.

The common conceptual framework identifies the specific target and relevant version/context, reviewer, considered Evidence and inputs, review scope, reasoning, timing, and review history. Relevant uncertainty, missing or inaccessible context, disagreements, and Provenance must survive downstream consumption. It must be possible to distinguish reviewing a source assertion from reviewing its extraction, evidentiary role, identity association, analytical use, or suitability for a particular output.

Object-specific criteria, permissible decisions, permissions, and reviewer eligibility remain meaningful. For example, questioning an Evidence link does not by itself reject the underlying Claim, and accepting an identity proposal does not confirm every Claim about the Entity. Intelligence Packs may declare additional review requirements for their domain or processing, but cannot grant review authority, weaken binding requirements, or override Host restrictions. General Claim-creation and domain-specific review-authority details remain open.

## Responsibilities and Inputs and Outputs by Role

| Role / responsibility | Relevant inputs | Conceptual result | Authority boundary |
| --- | --- | --- | --- |
| Review-requesting actor or component | Target/version, reason for review, intended purpose, applicable requirements | Review request and permitted context | Requesting review does not grant access, eligibility, or decision rights |
| Authorized reviewer | Identifiable target, accessible Evidence/context, criteria, review scope | Independent attributable judgement, reasoning, uncertainty, and considered context | Review does not rewrite the target or authorize release, action, or recalculation |
| Review-task coordination | Requests, responsibility context, actor permissions, assignments and responses | Attributable assignment, acceptance, reassignment, deferral, or escalation | Assignment and participation confer no independent decision authority |
| Scoped resolution responsibility | Applicable Host/organizational policy, workflow, scope, actor eligibility, relevant risk, considered reviews | Authorized determination or explicit unresolved/escalated condition with decision basis and history | Authority is contextual; no universal truth, access, publication, or action grant |
| Knowledge-history responsibility | Authorized correction or reconsideration, affected target and supporting context | Attributable correction/proposal/history relationship preserving prior context | Does not settle the open Claim-writing model or overwrite historical analysis |
| Runtime and dependency impact | Relevant accepted correction, producing/consuming context, dependencies, contracts and current grants | Impact/reuse assessment and, only as authorized, linked renewed analysis or explicit deferral | A correction or impact report does not authorize execution or mutate a started mandate |
| Output/release and action responsibilities | Permitted review context, specific artifact/version and intended use | Evaluation of review conditions for release or action under their own boundaries | An Assessment or Resolution is not disclosure or action authorization |

These roles describe responsibilities that may be fulfilled by one authorized person or several actors. They establish no universal job titles, role hierarchy, or mandatory reviewer counts. [Security, Privacy, and Access](security-privacy-and-access.md) remains the shared authorization reference. Components apply that authority rather than invent another review permission system.

## Existing Finding Assessments and Resolutions

[ADR-021](decisions/0021-separate-human-assessments-from-findings.md) remains authoritative for human Assessments of Findings. A Finding is an immutable analytical output; an Assessment is a separate append-only human judgement. Preserve its decisions **ACCEPT**, **REJECT**, **UNCERTAIN**, and **NEEDS_REVIEW**. Multiple Assessments can coexist. A reviewer changing their opinion creates a new Assessment explicitly superseding their own earlier Assessment; it does not silently supersede another person's contribution. Supersession is a history relationship, not an additional Finding Assessment decision.

[ADR-022](decisions/0022-explicit-resolution-and-configurable-resolution-authority.md) remains authoritative for Finding Resolution: a currently authoritative organizational/workflow determination within explicit scope and policy. Preserve **ACCEPTED**, **REJECTED**, **UNRESOLVED**, **DISPUTED**, and **SUPERSEDED**. Assessments do not automatically aggregate into Resolution. A later authorized Resolution explicitly supersedes an earlier Resolution within its applicable scope; preserved history explains the change.

These vocabularies do not automatically apply to Claims, identity proposals, Pack proposals, output release, or other review targets. Their review outcomes can require different meanings and governance. There is no single mutable acceptance flag combining Evidence, Claims, Findings, Interpretations, individual judgement, Resolution, release, and actual action.

## Assignment, Independent Contributions, and Reconsideration

Review tasks may be assigned, accepted, reassigned, deferred, or escalated under applicable authority. Coordination identifies requested responsibility and relevant context without selecting a detailed task lifecycle. Accepting a task means accepting responsibility for review; it does not mean accepting a Finding or acquiring authority to issue a Resolution, release an output, or execute an action.

Multiple authorized reviewers may evaluate the same target independently and concurrently. Their contributions retain the target/version considered, accessible Evidence/context, rationale, time, scope, and history. Different users may legitimately reach different conclusions, including because their permitted Evidence differs. An inaccessible source is a limitation on a reviewer's assessment, not evidence that the source or underlying assertion is absent.

Conflicting opinions and competing changes coexist rather than silently replacing previously accepted decisions. Reconsideration creates attributable revision or supersession appropriate to the target; Finding Assessments follow ADR-021's specific rule. No universal last-writer-wins or majority policy is introduced. The architecture requires preservation of individual context while leaving locking, concurrency, and conflict-detection mechanisms open.

## Scoped Authority and Escalation

Resolution authority depends on applicable Host/organizational policy, workflow, scope, actor eligibility, and relevant risk. An individual user, a small team, or a formal organization can apply the same conceptual separation. Policy may require one or multiple authorized reviewers or escalation for consequential decisions, without imposing a universal reviewer count, role set, risk threshold, voting formula, or delegation algorithm.

Distinguish **review disagreement**, **unresolved authority conflicts**, and **insufficient approval**. Reviewers may disagree even when the deciding authority is clear. Authority may remain disputed even if opinions agree. A decision may lack required approval despite no expressed disagreement. None automatically establishes analytical falsity, execution failure, or a majority-based truth.

A valid Resolution identifies scope, applicable authority, considered review context, decision basis, timing, and history. Later scoped Resolutions may supersede earlier ones without erasing their basis. A Resolution cannot decide for an unrelated scope or erase contrary Assessments. Other target types may use different governed review outcomes; the Finding Resolution vocabulary is not universalized.

AI may propose a determination or escalation, but cannot independently acquire authority outside applicable policy or impersonate human judgement. Participation, assignment, access to review material, and review authority do not grant broader access, publication rights, or external-action permissions. Human-facing interaction should explain the decision, relevant disagreement, missing approval or authority, and consequential next steps without requiring internal governance detail.

## Corrections, Dependency Impact, and Analytical Runs

Corrections, reconsiderations, Assessments, and Resolutions create attributable review or knowledge-history changes. They do not rewrite immutable Findings, historical Claims, earlier Interpretations, or completed Run context. Object-specific correction and version history remain distinct from the analytical artifacts that originally used them. Reviewing, proposing, or accepting a correction alone does **not** automatically create an Analysis Run. Editing an output draft may produce an attributable new draft version without renewed analysis; a correction that materially changes the underlying analytical basis follows the separate new-Run boundary below.

Where an accepted correction materially changes analytical assumptions, identity decisions, relevant inputs, scope, parameters, or downstream decisions and renewed analysis is required, that analysis uses a new linked Run under [ADR-024](decisions/0024-one-analytical-mandate-per-run.md). The new Run identifies relevant prior work and the reason for renewed analysis. The earlier Run retains its actual mandate, inputs, identity state and execution meaning, subject to current access and retention requirements. A correction is not an in-Run analytical Plan Revision or a Retry of unchanged work.

[ADR-029](decisions/0029-dependency-aware-stale-and-invalidation-semantics.md) and [ADR-034](decisions/0034-dependency-aware-recalculation-control.md) govern relevant dependency impact. Dependent results may become stale for a particular consuming context without retroactive rewriting, automatic supersession, or a retroactive failed Run. Incomplete dependency knowledge remains explicit; production order alone is not dependency. [ADR-027](decisions/0027-provenance-preserving-internal-reuse.md) permits compatible reuse with original producer and consuming-Run attribution, current authorization, and validated [ADR-030](decisions/0030-dependency-and-output-contracts.md) contracts.

A human correction or Resolution does not authorize recalculation. Current permissions, applicable restrictions, accepted resources, contracts, policy and new-Run authority still apply. Impact assessment, reuse validity, recomputation need, authorization, and scheduling remain separate responsibilities. Authorized, analytically immaterial adaptations within an existing immutable mandate remain governed by ADR-025; they cannot be used to hide a material correction.

In-flight or concurrent corrections must not silently enter already executed work or make outputs appear to have used a later decision. Each actual consumption retains the relevant version and review/knowledge context. Required renewed analysis respects the linked new-Run boundary. Coordination of concurrent changes, pausing/cancellation, scheduling, and borderline materiality remains open; this does not permit mutation of the accepted mandate or historical input basis.

## Access, Privacy, and Historical Accountability

Review applies actor-specific current permissions, source/derived restrictions, and purpose-bound combination under ADR-035/036. Assignment, review comments, invitations, task descriptions, target identifiers, titles, Evidence links, reviewer identities and other metadata can themselves be restricted. Collaboration must not leak protected context to a participant who may see another portion of the analysis. Permitted summaries of disagreement or missing context must not imply comprehensive review when access or coverage was limited.

Relevant target/version, reviewer, scope, considered Evidence/context, reasoning, timing, task and authority decisions, supersession, correction, dependency consequences, and producing/consuming context remain attributable under ADR-016. Preserve uncertainty and coverage limitations under ADR-032/033. Internal accountability is not permission to disclose that context to every reviewer, output recipient, or auditor.

ADR-040 governs revocation, withdrawal, applicable deletion, and derived information lifecycle. Preserve attributable history as permitted; append-only principles do not authorize retaining prohibited payloads or protected metadata. Later access loss does not silently erase prior review or analytical meaning, and permitted audit context must expose resulting limitations without bypassing revoked access or deletion requirements.

## Distinct Responsibilities Across the Platform

| Boundary | Required distinction |
| --- | --- |
| Review versus Resolution | Individual judgement and context differ from an authorized policy-scoped workflow determination; neither establishes Core truth |
| Review versus Evaluation | Reviewing an artifact does not automatically verify a Pack, model, or composed configuration; [Evaluation](evaluation-system.md) retains benchmark and validation responsibilities |
| Collaboration versus Authority | Participation, assignment, and access confer no automatic approval or Resolution rights |
| Correction versus Reanalysis | Review/knowledge history can change without a new Run; materially renewed analysis requires a linked new Run |
| Review versus Output Release | Review may satisfy an applicable condition; a specific artifact/version still needs release and disclosure authority |
| Review versus External Action | Positive judgement, Resolution, or output release does not authorize sending, submitting, modifying, or another external effect |
| Historical Integrity versus Retention | Preserve permissible history without treating immutability as an unlimited content-retention entitlement |

[Outputs and External Actions](outputs-and-external-actions.md) applies the separate preparation, release, disclosure, action and effect boundaries. Its review requirements use the framework here without replacing the shared security authority or making every release candidate a Finding.

## v0.10 Evaluation References and Community Judgements

[Evaluation](evaluation-system.md) permits plural justified benchmark references, expert Interpretations and Board judgements under ADR-049/050/051. Attributable reference context identifies author/review authority, task, Evidence, assumptions, scope/version and method; the actual comparison still uses an explicit basis and procedure. Applicable review and scoped Resolution may govern a workflow's disputed reference, correction or alternative version without making the Core a truth authority, forcing universal consensus, or rewriting earlier Evaluation Reports. Different reference bases need context before comparison. Individual review, formal Evaluation, Community Ratings and Board statements retain their separate responsibilities.

[Community Registry and Exchange](community-registry.md) separates attributable community experience, scoped verification and moderation. Popularity or moderation is not analytical verification or truth; understandable challenges/corrections/disputes or appeals must remain possible while detailed procedures stay open. Error reports and corrections may become reviewed benchmark cases or future Pack versions only through explicit contribution/disclosure authority, relevant review, sanitization and rights checks. [Operations and Diagnostics](operations-and-diagnostics.md) likewise permits diagnostic context to inform authorized review/Evaluation without automatically exposing confidential inputs or relaxing review access restrictions.

## Hypothetical Examples

These examples illustrate accepted boundaries; their domain circumstances are not policy defaults or new owner decisions. The EU funding example is not funding advice.

### Example A: Conflicting Expert Reviews

An AI produces a Finding that a hypothetical applicant appears eligible for an EU funding call. Expert A records **ACCEPT**, citing the programme criteria. Expert B records **REJECT**, citing additional authorized Evidence of an exclusion. Expert C records **NEEDS_REVIEW**, requesting further examination of the exclusion's temporal applicability. Each Assessment identifies the same Finding and its own Evidence, rationale, scope and time; none overwrites the others or changes the Finding's original context.

The applicable authority may retain an explicit **DISPUTED** Resolution while the conflict is considered, or **UNRESOLVED** if no authorized determination can yet be made. A reviewer count does not decide truth. Disagreement about eligibility, missing required approval, and a conflict over who may resolve it remain distinct. Any later authorized Resolution retains its considered context and explicitly supersedes a prior scoped Resolution where applicable. Review does not verify the Pack or authorize publishing applicant information.

### Example B: Corrected Entity Resolution

After an investigation completes, an investigator identifies that two similarly named companies were incorrectly matched. Their review cites the distinct registry identifiers and the original identity context. An authorized object-specific correction records the revised identity decision and its basis without turning it into a Finding Assessment, destroying original references, or rewriting the completed Run's identity state.

Dependency assessment identifies ownership projections and Interpretations that used the incorrect match, while leaving unrelated work distinct and exposing unknown dependency extent. Those results may be stale for a later corrected analysis. The review itself starts no Run and grants no recalculation permission. If renewed analysis materially adopts the revised identity, authorization creates a linked new Run explaining the correction and referencing the earlier work. Valid, permitted source captures and unaffected processing may be reused with producer/consumer attribution; affected conclusions are newly produced. Current access/deletion restrictions remain effective throughout.

### Example F: Single-User Workflow

A single user works locally with a self-hosted model. The user inspects the model's Finding and records their own attributed Assessment. Where Host policy grants the necessary scoped authority, the same person may also issue a separate Finding Resolution; the model's output or the user's participation alone grants nothing. No artificial team, mandatory assignment cycle, or universal second reviewer is required. Relevant disagreement with the model, uncertainty, and historical context remain visible.

The user can prepare a draft, review it and consider a specific version for release under the separate [single-user output/action example](outputs-and-external-actions.md#example-f-single-user-workflow). Disclosure and any permitted external action still require current authority, destination/purpose checks, resources and applicable risk conditions. Self-hosted processing does not remove source restrictions or create unrestricted action rights.

## Open Questions

- **OPEN QUESTION:** Review-task schemas and detailed lifecycle states; target-specific review vocabularies, criteria, domain validation methods, and reviewer qualification/eligibility models. Common context and the existing Finding-specific states are decided, not universalized.
- **OPEN QUESTION:** Reviewer identity and role representations, exact review eligibility and risk thresholds, voting/escalation/delegation algorithms, and detailed policy precedence. Scoped authority is required without selecting universal roles, counts or formulas.
- **OPEN QUESTION:** Claim creation and domain-specific review authority, including detailed correction, refinement and knowledge-history representations. Reviewing an artifact does not settle persistent Claim-writing rights.
- **OPEN QUESTION:** Concurrent editing, conflict detection/resolution algorithms, locking, task scheduling, assignment/notification mechanisms, persistence models, UI and collaboration interfaces. Independent contributions and attributable reconsideration remain required.
- **OPEN QUESTION:** Detailed dependency propagation, materiality algorithms, review-triggered recalculation scheduling, concurrent/in-flight correction or cancellation, and technical state coordination. ADR-024/025/029/034's conceptual boundaries remain binding.
- **OPEN QUESTION:** Release-approval mechanisms, output formats/rendering/signatures/templates, action protocols and adapters, exact authorization/approval enforcement, and action retry/reconciliation/compensation mechanisms; see [Outputs and External Actions](outputs-and-external-actions.md).
- **OPEN QUESTION:** Domain-specific legal/regulatory obligations and concrete retention, audit, deletion and revocation implementation. ADR-040's current-rights and permissible-history boundaries remain effective.
- **OPEN QUESTION:** Detailed schemas, APIs, databases, frameworks, infrastructure, and all other implementation technologies. No commercial model, subscription tier, licensing change or pricing decision is introduced.
