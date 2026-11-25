# Operations and Diagnostics – Architecture v0.10

> **Konzeptdokument der Architekturrevisionen v0.1–v0.10, kein Umsetzungsstand.** Was davon heute gilt,
> steht in der Tabelle [Geltungsstatus heute](decisions/README.md#geltungsstatus-heute-stand-25112026); was
> gebaut ist und als Nächstes kommt, in [docs/plan.md](../plan.md). Begriffe von heute: [CONTEXT.md](../../CONTEXT.md).

## Purpose and Scope

Operations sustains an independently operated installation and makes relevant resource conditions, interruptions, failures and recovery limits understandable. Diagnostics supports investigation of those conditions. Neither determines analytical truth, completes missing analysis, grants permissions, or verifies a Pack or workflow merely because the platform is healthy.

This document explains three Accepted decisions: [ADR-055: Independent Self-Hosted and Offline Operation](decisions/0055-independent-self-hosted-and-offline-operation.md), [ADR-056: Privacy-Preserving Operations and Diagnostics](decisions/0056-privacy-preserving-operations-and-diagnostics.md), and [ADR-057: Controlled Recovery and Updates](decisions/0057-controlled-recovery-and-updates.md). [Security, Privacy, and Access](security-privacy-and-access.md) remains the shared authority and information-lifecycle model. [Analysis Runtime and Orchestration](analysis-runtime-and-orchestration.md) retains Run/Step/Attempt, mandate, contract, partial-success, autonomy and resource responsibilities; operations applies these boundaries rather than creating another execution model.

These are logical responsibilities, not a deployment architecture or a selection of infrastructure, observability products, state formats or recovery algorithms. The approach remains **breadth before detailed design; simple for humans, precise internally**. Conceptual coverage of this area does not declare the whole architecture complete or ready for implementation.

## Responsibilities and Inputs and Outputs by Role

| Role | Relevant inputs | Responsibility / outputs | Boundary |
| --- | --- | --- | --- |
| Installation operator / authorized administrator | Permitted operational context, locally available capabilities, resource conditions, proposed changes | Independently operate the installation; assess operational availability and authorized maintenance/recovery needs | Administrative operational control does not let Packs, source content or diagnostics grant themselves capabilities |
| Host-authorized policy and access boundary | Actor, actual purpose/operation, mandate where applicable, data and destination scope, current restrictions | Govern permitted access, execution, diagnostic collection/disclosure and recovery operations | Operations has no independent grant model; debug or restore access cannot bypass current restrictions |
| Runtime / executing components | Validated mandate/contracts, actual versions/configuration, prior Steps/Attempts, resources and available context | Report actual execution and consumption; identify what can continue, retry, reuse, defer or require a new Run | Recovery is not blanket permission to reopen terminal Runs, enlarge budgets or change analytical meaning |
| Operational diagnostics | Permitted failure/resource/service context and relevant execution references | Support attributable investigation of failed or blocked work, resource conditions and known recovery limitations | Operational observations do not establish analytical completeness, evidential support or Evaluation quality |
| Mandatory Provenance | Actual analytical/execution context, decisions, versions, inputs/outputs and permitted references | Preserve the ADR-016 accountability minimum and relate relevant diagnostic/recovery events to actual execution | Optional diagnostic detail cannot replace or disable mandatory attribution; neither requires unrestricted raw payload retention |
| Recovery / update responsibilities | Known completed, incomplete, failed or interrupted work, external-effect uncertainty, dependencies, proposed versions, current authority and resources | Assess permissible continuation/reuse, uncertainty-aware follow-up, changed context and explicit limitations; retain resulting history | A restart or update is not a new analytical or external-action authority |
| Evaluation / community exchange | Authorized error or regression context, actual tested configuration and proposed contribution | Assess applicable quality claims and possible reviewed test cases or improvements | Diagnostics does not automatically upload private information or transfer verification to a changed configuration |
| User / authorized inspector | Permitted summaries of availability, execution, consumption, blocked work and recovery consequences | Understand what happened, what remains usable or unresolved, and any proposed change | Raw telemetry and protected source identities are not required for meaningful human control |

One person may perform several roles; larger organizations may distribute them. The boundaries do not prescribe product editions, a team requirement, operational roles, interfaces or deployment units.

## Independent Self-Hosted and Offline Operation

Open Intelligence must conceptually support independent operation, including local or on-premises installations whose fundamental operation does not require a central cloud service. The same logical architecture supports individual users and organizations. No central account, mandatory telemetry, cloud synchronization or private-data upload follows merely from installation.

Offline workflows may operate when their required resources, data, models and capabilities are locally available **and authorized**. Local models and processing remain subject to Host grants, binding restrictions, validated dependency/output contracts, mandatory Provenance, historical integrity and resource limits. Untrusted Pack requirements, prompts, source content and tool outputs cannot grant permissions, including in a self-hosted installation.

External AI, public Registries, synchronization, updates, remote data sources and other connected services remain optional capabilities. An installation can maintain local Pack and Evaluation references under the [local-first Community Registry model](community-registry.md). A workflow that genuinely needs an unavailable remote dependency must expose the resulting limitation, block/defer dependent work or use an already authorized compatible alternative under its contract; connectivity loss cannot count as a complete empty search or a successful external effect. Independent permitted work may remain useful without satisfying every requested dimension.

Users should understand what is locally available, what is known from previously obtained Registry or Evaluation information, and what requires external connectivity. Local availability does not establish current remote availability, global completeness or knowledge of remote changes. Offline operation does not turn a prior grant into permanent permission or waive known revocation, deletion or binding restrictions. Required authorization or relevant context that cannot be established may constrain affected work. This establishes neither a mandatory central authorization service nor continuous online checks: disconnected authorization knowledge, freshness and enforcement mechanisms remain OPEN QUESTIONS under the shared security boundary.

## Operational Conditions versus Analytical Status

| Concern | What it describes | What it does not establish |
| --- | --- | --- |
| Operational health / availability | Whether relevant local components or connected dependencies can perform permitted work | Truth, complete source coverage, Pack verification or review acceptance |
| Execution status | Actual Run, Step and Attempt progress/outcomes and recorded failure reasons | That every analytical requirement was fulfilled or every external effect is known |
| Resource consumption and limits | Actual consumption, applicable limits, resource exhaustion and resulting blocked/reduced work | Authority to spend more or silently narrow the mandate |
| Analytical fulfillment / coverage | Work required versus performed under the validated contract and immutable mandate | Evidential strength or human acceptance |
| Evidential support / uncertainty | Supporting and contradictory Evidence, missing information, assumptions and limitations | Operational success or universal Core truth |
| Human Review / scoped Resolution | Attributable target-specific judgements and decisions within their authority | Domain-wide truth, execution permission or automatically applicable Evaluation |
| Evaluation outcomes | Measured or reviewed behavior of the identified configuration against its actual assessment basis | That a healthy installation or a different configuration is verified |

The established Runtime outcomes **SUCCESS, PARTIAL_SUCCESS, FAILED, CANCELLED and BUDGET_EXHAUSTED** retain their meanings. Operational observations do not create an alternative status scheme or settle final state aggregation. A failed infrastructure component does not automatically invalidate every independently completed artifact; each artifact's actual dependencies, context and downstream usability matter under ADR-027/029/030/034. Successful technical processing can still produce incomplete or uncertain analysis. Missing or failed information access is not evidence of absence.

Resource visibility covers applicable budgets and authorized limits, actual consumption, blocked work and known uncertainty. It does not require a pricing model, one universal metric, or raw technical detail in normal human interaction. Retries, recovery, verification and remedial work consume resources and remain bounded. An exhausted limit is not permission to exceed it, and a restart does not reset consumed resources or silently reopen terminal work. Continuation eligibility and detailed terminal-state behavior remain governed by applicable Runtime contracts; material resource-policy or mandate changes follow the new-Run boundary.

## Privacy-Preserving Diagnostics and Mandatory Provenance

Diagnostics must support attributable investigation of relevant failures, resource conditions, denied/blocked operations, affected components and recovery requirements. Relevant diagnostic observations can relate to actual Run/Step/Attempt and component/version context without copying the confidential inputs those references concern. The required detail depends on the authorized investigation; technical debugging is not unrestricted access.

Logs, telemetry and diagnostic collection must not automatically capture unrestricted documents, prompts, credentials, private Evidence, protected identifiers or other restricted metadata. Collection, inspection, sharing and external diagnostic processing remain subject to actual purpose, permitted operations, disclosure rights and binding restrictions. Minimized or transformed diagnostic content is still information use; a transformation does not automatically authorize disclosure. Denial details, resource reports and error messages must not leak protected content or source existence to unauthorized consumers.

Mandatory analytical and execution Provenance under [ADR-016](decisions/0016-mandatory-provenance-core.md) remains distinct from operational diagnostics. Provenance explains what analysis ran, under which authority, inputs, versions, configuration, decisions and limitations. Diagnostics explains relevant operational conditions and failure/recovery context. Where needed, their relationships must be attributable so that an authorized investigator can connect an observation to the affected execution without mistaking a debug record for Evidence of a Claim's truth. Optional diagnostic settings cannot remove the mandatory accountability minimum; that minimum does not require indefinite storage of raw payloads.

Diagnostics, telemetry, audit records, backups, historical copies and recovery information remain subject to current access, confidentiality, retention, revocation and applicable deletion requirements under [ADR-040](decisions/0040-revocation-and-derived-information-lifecycle.md). Debug access or restoration cannot re-expose information no longer permitted for the intended use. Preserve only permissible history and make missing/restricted/deleted context and its audit/reproduction consequences explicit within permitted disclosure scope. No universal retention period, physical deletion guarantee or capability to retract every remote copy is implied.

Relevant errors may inform the [Evaluation system](evaluation-system.md), selective regression assessment or reviewed future test cases. They do not automatically become development data, public benchmarks, community feedback or contributions. Transfer requires the applicable explicit authorization, review, sanitization and rights checks described in [Community Registry and Exchange](community-registry.md). Installation does not imply participation in remote diagnostics.

## Controlled Recovery and Continuation

Recovery assesses what is known and what is permitted now. Its conceptual interactions are:

1. Identify known completed work, incomplete work, failed work, interrupted Attempts, and uncertain external effects separately. Preserve actual history; absence of a local confirmation is not proof that work failed or an external effect did not occur. Unrecoverable or uncertain context remains explicit.
2. Assess current Host-authorized operations, information-use/disclosure restrictions, validated contracts, relevant identity/temporal/input/configuration context, available capabilities and remaining resource limits. A preserved historical grant or backup is not permission to continue under changed restrictions.
3. Determine permissible reuse through relevant dependencies and original producer/consumer Provenance under ADR-027/029/034. Completed independent work is not discarded merely because another component failed; incomplete dependency knowledge cannot establish universal safety or currentness.
4. Distinguish a permitted continuation or genuine Retry from renewed analysis. A genuine Retry creates another Attempt of the same work where Runtime contracts allow it. A material change to analytical mandate or relevant configuration requires an authorized new linked Run under ADR-024. Compatible, analytically immaterial adaptation already covered by the mandate may proceed under ADR-025/030/031. A recovery proposal grants neither choice automatically.
5. Apply [ADR-048](decisions/0048-external-action-outcomes-and-retry-safety.md) to uncertain external effects before further consequential action. Verification, reconciliation or authorized intervention may be needed; those checks and remedies also require current capabilities, disclosure rights and resources. If the effect cannot be established, retain uncertainty and any resulting deferral rather than blindly repeat the operation.
6. Attribute recovery decisions, actual resumed/retried work, reused artifacts, changed context, consumed resources and remaining limitations to their execution history. A restart does not rewrite an old outcome, remove previous consumption, silently complete skipped work or prove a restoration succeeded.

These are responsibility boundaries, not an execution sequence, checkpoint format, universal state machine or automatic replay policy. Terminal Run continuation is not universally guaranteed. Restoring internal processing does not reverse an already performed external effect. Cancellation, withdrawal and compensation retain their separate authorities and possible failure or uncertainty under ADR-048. No universal successful restoration, rollback or effect reversal is promised.

## Updates, Compatibility and Evaluation Context

Platform and component updates must preserve relevant version, compatibility, dependency and actual configuration context. An update cannot silently replace the analytical basis of an already started Run. If an old component or relevant context is unavailable, that limitation remains visible; it is not a reason to pretend the replacement executed earlier work.

An operational update does not universally require a new Analysis Run. A compatible, analytically immaterial technical alternative already permitted by the immutable mandate may be an attributable adaptation under ADR-025. A material change to analytical meaning, mandate or relevant configuration requires an authorized new linked Run under ADR-024, with prior work preserved as actually executed. Updated configurations may reuse only compatible, currently permitted artifacts satisfying their consuming contracts; an update does not invalidate all earlier work automatically.

Previous Evaluation Reports remain historical statements about what was actually tested. Updating a platform, component, Pack, model or significant configuration does not automatically transfer verification to the replacement or composition. The [Evaluation system](evaluation-system.md) and ADR-049/050 require applicability and change/risk assessment, with selective re-evaluation where justified and explicit limits on untested behavior. The amount of new testing and validity of an earlier quality claim are separate questions. Operational health, compatibility checks and successful restart do not substitute for that assessment.

Updates and their actual execution consequences remain attributable: relevant versions/configurations, affected dependencies, compatibility/authority decisions, continuation versus new-Run choice, reuse and known limitations. No update protocol, rollback method, maintenance schedule, migration format or deployment system is selected.

## Hypothetical Examples

These examples illustrate accepted responsibilities; they impose no new policy settings or mechanisms.

### Example F: Privacy-Preserving Diagnosis

A Run processing confidential company documents reaches an applicable resource limit. Permitted diagnostics identify the exhausted resource condition, affected component and Attempt, consumption and blocked work without indiscriminately recording document passages, raw prompts, credentials, private Evidence or protected metadata. Users receive an understandable permitted summary; authorized inspection can follow the relevant execution/Provenance relationships.

The actual Run/Step/Attempt outcomes follow Runtime contracts, including BUDGET_EXHAUSTED where applicable, while independently completed artifacts remain identifiable with their support, coverage, restrictions and downstream-use conditions. Neither the resource failure nor useful partial results establish complete analysis. Restarting does not restore consumed budget or authorize reopening a terminal Run. Any permitted recovery respects current rights, contracts and resources; a material resource-policy or analytical change uses a new linked Run. A potential regression case stays private unless a separate authorized contribution passes the required checks.

### Example G: Interrupted External Submission

A request to submit a released funding application is transmitted, then the platform restarts before confirmation is received. Recovery retains the attempted submission, actual supplied version, destination, authority and known transmission context as permitted. It records an **uncertain external effect**, rather than treating missing confirmation as confirmed failure or success. Successful restoration of local processing does not establish whether the destination accepted the application.

The system does not blindly resubmit. Under ADR-048, any verification, reconciliation or authorized intervention respects current access, action/disclosure permissions and resource limits. If confirmation is unavailable or follow-up cannot proceed, the uncertainty and resulting limitation remain explicit. Any later authorized further action retains the earlier Attempt/effect context; a Retry or new Run does not grant duplicate-effect authority or undo a prior submission.

### Example H: Platform Update Affecting a Running Analysis

A component is updated while earlier work depends on its prior configuration. The original producing context and applicable historical Evaluation remain identifiable. Recovery does not relabel old artifacts as produced by the new version or silently continue with analytically different behavior.

Runtime assesses compatibility, relevant dependencies, current rights, contracts and resources. A compatible, analytically immaterial alternative already permitted by the mandate can be recorded as an adaptation; a material analytical or relevant configuration change needs a new linked Run. Compatible unaffected work may be reused with producer/consumer attribution. If required old context cannot be recovered, that limitation and any deferral are explicit. The replacement receives no automatic verification: change/risk assessment determines relevant re-evaluation needs while earlier reports retain their tested scope.

## Open Questions and Completeness Boundary

- **OPEN QUESTION:** Operational logging, telemetry and diagnostic collection implementations, representations, monitoring protocols, alert thresholds and operational interfaces.
- **OPEN QUESTION:** Protected diagnostic/audit access, retention periods, audit-data lifecycle, backup lifecycle, revocation/deletion propagation and domain-specific regulatory requirements; existing restrictions remain binding.
- **OPEN QUESTION:** Disconnected authorization knowledge/freshness and enforcement, identity models, policy precedence and isolation/sandboxing mechanisms, without assuming mandatory central connectivity.
- **OPEN QUESTION:** Backup, restore, checkpoint, failover, persistence and rollback methods; detailed continuation eligibility/state handling, recovery coordination, scheduling and update mechanisms.
- **OPEN QUESTION:** Idempotency, external-effect verification/reconciliation, deduplication, compensation, late responses and delivery mechanisms. ADR-048's uncertainty and no-blind-repeat duties are already accepted.
- **OPEN QUESTION:** Detailed compatibility/change-impact and re-evaluation methods, coverage/risk thresholds and update assessment criteria, as tracked in the Evaluation and Pack architecture.
- **OPEN QUESTION:** Hardware, operating systems, local runtimes, storage/databases, network/deployment infrastructure, schemas, APIs and other implementation choices. Licensing and commercial arrangements remain deferred.

v0.10 supplies the requested conceptual Operations coverage. Platform-wide v0.1–v0.10 completeness and contradiction review, Pack Lifecycle and AI Components, cross-component gaps, prioritized detailed contracts, MVP boundaries and implementation planning remain subsequent work under the [Architecture Roadmap](architecture-roadmap.md). This revision selects no MVP, product edition or technical stack.

## Accepted Storage Extension

[ADR-061](decisions/0061-persistence-backup-and-deletion-lifecycle.md) defines backup/restore, copy expiry, deletion verification and quota responsibilities; ADR-058 applies ADR-055 to portable local and future hosted persistence. The [focused coverage review](storage-architecture-review.md#formal-acceptance-and-consistency-verification) records formal acceptance of ADR-058 through ADR-061, consistency with earlier accepted decisions and bounded MVP1-08 Draft PR #21, and remaining profile choices and verification. These accepted responsibilities preserve this reference's OPEN QUESTIONS and existing semantics. This acceptance changes documentation only; it establishes no production durability, cloud readiness, secure deletion or multi-user isolation, and starts no MVP1-09 work.

[ADR-061's durability scopes](decisions/0061-persistence-backup-and-deletion-lifecycle.md#mvp-and-production-durability-scope) distinguish the local persistence/restart minimum from later multi-user, backup/replica, hosted failure, monitoring and disaster-recovery controls. Deferring excluded capabilities creates no recovery guarantee or exemption for copies actually retained.
