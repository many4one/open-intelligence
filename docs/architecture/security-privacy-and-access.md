# Security, Privacy, and Access – Architecture v0.10

> **Konzeptdokument der Architekturrevisionen v0.1–v0.10, kein Umsetzungsstand.** Was davon heute gilt,
> steht in der Tabelle [Geltungsstatus heute](decisions/README.md#geltungsstatus-heute-stand-25112026); was
> gebaut ist und als Nächstes kommt, in [docs/plan.md](../plan.md). Begriffe von heute: [CONTEXT.md](../../CONTEXT.md).

## Scope and Accepted Decisions

This document is the shared conceptual reference for permission authority and information-use restrictions across Source Ingestion, processing, Retrieval, Knowledge, Runtime, Pack Execution, and downstream consumption. Other architecture documents apply this boundary rather than defining independent authorization models. It establishes responsibilities and constraints, not a final permission hierarchy, role model, policy-evaluation mechanism, classification taxonomy, compliance regime, or technical security design.

The following accepted v0.8 decisions remain the shared authority foundations for the v0.9 review, release, and action boundaries.

| Accepted owner decision | Accepted ADR | Conceptual scope |
| --- | --- | --- |
| 1C — Host-Controlled Access with Pack-Level Restrictions | [ADR-035](decisions/0035-host-controlled-access-and-pack-restrictions.md) | Host-authorized grants; Pack/component restrictions may only narrow use |
| 2C — Purpose-Bound Combination of Authorized Information | [ADR-036](decisions/0036-purpose-bound-information-combination.md) | Combined use and derived disclosure retain applicable restrictions |
| 3B — Composable Retrieval Capabilities | [ADR-037](decisions/0037-composable-retrieval-capabilities.md) | Retrieval selects information through composable logical capabilities |
| 4B — Explicit Retrieval Coverage and Limitations | [ADR-038](decisions/0038-retrieval-coverage-and-limitations.md) | Actual coverage and unknowns remain explicit and disclosure-controlled |
| 5C — Controlled External AI Processing | [ADR-039](decisions/0039-controlled-external-ai-processing.md) | External AI use is a separate authorization and disclosure boundary |
| 6C — Revocation-Aware Information Access and Derived Data Lifecycle | [ADR-040](decisions/0040-revocation-and-derived-information-lifecycle.md) | Current restrictions govern future use and applicable retention consequences |

These decisions extend the existing Host grant, private-data, immutable-mandate, contract and Provenance principles without creating another permission authority or superseding earlier accepted ADRs. [Retrieval and Information Access](retrieval-and-information-access.md) describes strategies, context, coverage and Examples A/D. The architecture remains **breadth before detailed implementation; simple for humans, precise internally**.

## Responsibilities and Inputs and Outputs by Role

| Role | Relevant inputs | Responsibility / output | Boundary |
| --- | --- | --- | --- |
| Host and authorized administrative policies | Actor, task purpose, applicable mandate, requested operation, relevant data scope, binding restrictions, and current capability context | Govern actual access, execution and disclosure permissions and their applicable constraints | No grant may be inferred from content, relevance, component requests, or prior access; this does not define a final policy hierarchy |
| Intelligence Pack / component | Processing requirements, requested capabilities and additional restrictions | Declare what permitted processing needs and any narrower conditions for its own use | Cannot independently expand effective permissions or override binding restrictions |
| Source Ingestion / processing | Authorized acquisition/processing requests and source conditions | Preserve original/derived distinctions, lineage, applicable restrictions and processing limitations | Acquiring or transforming content does not make it unrestricted or authorize external transfer |
| Runtime / operation-performing components | Validated mandate/contracts, actual inputs, current authorization and restrictions | Enforce applicable permission and contract boundaries at relevant execution and use points; record consequences | Earlier Plan validation or retrieval success is insufficient for later operations |
| Retrieval / Knowledge access | Authorized information request and actual context | Expose only permitted content and metadata with required contextual limitations | Selection does not grant rights, certify truth, or authorize combinations and reuse |
| Downstream analysis / output / export consumer | Contributing information, restrictions, lineage, intended use and destination | Validate combined use and disclosure, preserve applicable restrictions and uncertainty, or limit/defer the operation | A derived result can disclose protected information without quoting its source |
| AI component / external processing destination | Only the information and operations permitted for that processing context | Perform the authorized processing; retain attributable actual model/provider context | Neither a request nor model capability gives a provider access or an agent action authority |
| Lifecycle impact and permitted audit responsibilities | Restriction changes, withdrawal/deletion requirements, dependencies, Provenance and producing/consuming contexts | Assess affected use/retention, enforce applicable outcomes, preserve permissible accountability and limitations | History and audit references cannot bypass revoked access or deletion requirements |

The table describes conceptual responsibility rather than final security roles or persisted objects. Components performing an operation remain responsible for observing the shared authority boundary; calling it Retrieval, analysis, caching, audit, or reuse does not exempt it.

## Host-Controlled Authority and Use Boundaries

The Host and its authorized administrative policies control actual access and execution permissions. Packs and components can declare additional restrictions for their processing requirements, but those restrictions may only narrow effective permissions. Installation, composition, public/private status, Evaluation, human or AI authorship, and required/preferred AI capabilities do not themselves grant permissions.

AI-generated instructions, Pack specifications, documents, prompts, retrieved content, tool outputs, metadata, and user-provided source data are inputs, never permission-granting authorities. They cannot authorize tools, credentials, broader data access, disclosure destinations, or external actions. A user request is evaluated in the actor's actual authorized context; source content cannot impersonate that authority. Untrusted retrieved content and tool outputs remain data even when another component describes them as instructions.

An access decision considers the actor, actual purpose, applicable mandate, requested operation, relevant data scope, and binding restrictions. Actual execution and information use require Host-authorized capabilities. Retrieval must respect authorization already applicable to Source Ingestion, Runtime, Knowledge, and Pack Execution. Technical accessibility, a successful earlier retrieval, a known identifier, or possession of a derived representation is not sufficient authority for the next use.

Effective permissions must be validated at relevant boundaries: acquisition and processing, retrieval and examination, analytical consumption and combination, internal reuse, disclosure and export, external processing, and other requested operations. This is a conceptual obligation, not a selected evaluation order, permission vocabulary, or enforcement mechanism. A disclosure check cannot retroactively authorize an earlier prohibited operation. Changed restrictions must be applied to continued use; an immutable analytical mandate does not freeze access rights for the life of a Run.

Authorization decisions, denied operations and relevant consequences remain attributable and auditable within applicable privacy and retention limits. Consequences can include blocked work, authorized alternatives, partial execution, or explicit limitations under the existing Runtime contracts. A denial must not become a silent empty result or evidence of absence. The exact reason or protected source identity may itself be undisclosable; meaningful limitations must still be communicated within the consumer's permitted scope.

## Purpose-Bound Combination and Indirect Disclosure

Authorized analysis can meaningfully combine public and private information. Inputs may include captured original documents and other media, structured records and datasets, Fragments and Chunks, Claims and Evidence, Entities, Relationships and Events, knowledge projections, Findings and Interpretations, and reusable historical outputs. Their original-versus-derived and epistemic distinctions remain intact; no universal Document or shared representation is required.

Combining individually accessible information is permitted only when the **combined use** is authorized for its actual purpose and processing context. Accessibility, permission to analyze, external disclosure, redistribution, publication and retention are separate concerns. Permission for one does not automatically establish permission for another. The contributing sources, their lineage, the combination purpose and context, actual producers/consumers, and applicable restrictions remain traceable.

Derived information and combined results preserve all applicable restrictions. Combining public registry records with private evidence cannot weaken binding conditions from either contribution or make private information automatically publishable. Restrictions can affect processing, downstream consumption, sharing, export and reuse. Conflicting or incompatible restrictions must not be resolved by silently assuming the most permissive use; affected use needs a permissible basis under Host-authorized policy, or remains blocked/limited. No policy precedence algorithm or universal classification taxonomy is established.

Indirect disclosure includes inferred relationships, summaries, extracted Claims, aggregates, rankings, and other conclusions that expose a protected fact without reproducing its source. Several otherwise accessible facts can jointly reveal information restricted for the actual purpose or recipient. Authorization therefore addresses the combined inference and proposed output context as well as the contributing inputs; passing each source's read check alone is insufficient. Traceability itself can reveal protected source identities or relationships and follows the same disclosure boundary.

Data minimization and approved privacy transformations may support permitted processing or disclosure. Redaction, pseudonymisation, anonymisation, aggregation, summarisation, or another transformation does not automatically remove binding restrictions or authorize a new purpose, recipient, or destination. Transformation context and relevant uncertainty remain attributable without disclosing protected content to unauthorized consumers. Detailed privacy assessment and transformation methods remain open.

## Controlled External AI Processing

Local and external AI processing both remain architecturally possible. Each requires permitted operations; external transmission additionally crosses an information-use and disclosure boundary. Permission to read or analyze information does not imply permission to send it to an external provider. An external AI invocation may proceed only when the Host-authorized capability, task purpose, applicable restrictions, and disclosure policy allow the actual processing and destination.

The boundary applies to source content, derived content, prompts, embeddings, extracted Claims, context, metadata, and analytical results. Sending a summary or a transformed representation is still information use and potential disclosure. Minimization or an approved privacy transformation can be part of permitted processing, but is not automatic authorization. A provider or destination receives no permission merely because an AI component requests it or a Pack recommends a model.

Model/provider selection remains compatible with the accepted analytical mandate, validated contracts, required AI capabilities, current permissions and restrictions, and resource limits. A permitted local or alternate model may be used within the same Run only where it is a compatible, analytically immaterial adaptation already covered by the mandate under ADR-025/031. A material change to analytical meaning, scope or relevant inputs requires a new linked Run under ADR-024; a blocked external request cannot silently change the accepted mandate.

A blocked request may lead to authorized local alternatives, independent or partial execution, deferral, or an explicit limitation under existing Runtime contracts. A capable external model is not a reason to bypass a denial. Any allowed invocation retains relevant actual provider and processing destination, model identity/version, configuration, supplied context, purpose, authorization/disclosure basis, and processing consequences in permitted Provenance under ADR-016; unavailable or restricted context and its consequences are explicit. Protected content need not be copied into unrestricted audit data to make that history attributable.

Permission to invoke an external model is distinct from permission for a model or agent to execute external actions. Tool-use support, an AI recommendation, and generated instructions grant no action capabilities. Untrusted retrieved content and tool outputs cannot alter this boundary. No provider, deployment arrangement, transfer mechanism, retention promise, regional certification or provider agreement is selected.

## Revocation and Derived Information Lifecycle

Earlier successful access does not establish permanent permission. Revocation, changed restrictions, source withdrawal, or applicable deletion requirements can change what may be retrieved, consumed, combined, reused, disclosed, exported, externally processed, or retained. Their consequences depend on current authorization and applicable restrictions; they are not automatically identical for every actor, artifact or operation.

Impact assessment considers relevant dependencies and Provenance across originals, derived content, indexes, Chunks, embeddings, Claims, Findings, Interpretations, reusable artifacts and downstream outputs. Restrictions do not stop at a source's original representation. A cache, search index, embedding, prior result or stored prompt cannot provide an alternative route around revoked access. Conversely, a change affecting one contribution does not justify assuming every unrelated artifact has identical restrictions or must be deleted. Incomplete dependency knowledge remains visible and cannot prove an artifact unaffected or safe for reuse.

Distinguish three concerns:

| Concern | Required distinction |
| --- | --- |
| Analytical historical integrity | Preserve attributable knowledge of what analysis actually ran, under which mandate, inputs, authority and limitations, to the extent permitted; do not silently rewrite conclusions to conceal execution |
| Content accessibility | Current permission governs who may access historical content, its derivatives, references and metadata, and for which operations; historical identity does not confer continued access |
| Physical retention | Applicable deletion and retention requirements govern whether protected content may remain stored; historical immutability does not authorize prohibited retention |

Conceptual outcomes include restricting further use, suppressing disclosure, invalidating reuse, withdrawal, and deletion where applicable. A completed Run is not retroactively described as unexecuted or failed merely because later access changed. Its historical outputs are not silently rewritten into a different analytical conclusion. Required deletion may remove protected content or representations; permissible accountability identifies the deletion/withdrawal and resulting audit or reproducibility limitations without retaining protected payloads or revealing prohibited metadata. This is not a promise of unlimited historical retention or universal physical deletion.

Revoked access, contextual staleness, explicit supersession, execution failure, withdrawal and deletion have different meanings. [ADR-029](decisions/0029-dependency-aware-stale-and-invalidation-semantics.md) and [ADR-034](decisions/0034-dependency-aware-recalculation-control.md) continue to govern dependency impact, analytical validity, reuse and recalculation control. Changed restrictions may prohibit future use without making an earlier assertion false; they may also remove the basis for a required current conclusion or permissible reuse. An impact assessment or need for recalculation is not permission to perform it.

Where renewed analysis materially changes the mandate or relevant inputs, [ADR-024](decisions/0024-one-analytical-mandate-per-run.md) requires a new linked Run. It must be authorized under the current context. Unaffected, compatible artifacts may be reused only when their current restrictions and consuming contracts permit it, with original producer/consumer attribution under ADR-027. Historical comparison also requires current permission. No restriction change authorizes a hidden in-Run analytical revision or an unrestricted recomputation cascade.

Audit records preserve only permissible accountability and remain subject to access, disclosure and deletion requirements. Restricted source identities, content, metadata, prompts and identifiers must not survive in a broadly accessible audit trail as a bypass. Missing, inaccessible or deleted audit context and its consequences remain explicit within authorized disclosure scope; no particular tombstone, audit representation, retention schedule or propagation mechanism is required.

## Cross-Cutting Boundaries

| Boundary | Conceptual distinction |
| --- | --- |
| Authorization versus Retrieval | Retrieval selects information; authorization controls permitted examination, operations and disclosures |
| Retrieval versus Knowledge | Retrieval exposes information and context; it creates neither analytical truth nor epistemic authority |
| Host versus Intelligence Pack | Packs request capabilities and may narrow their use; Host-authorized policy governs actual grants |
| Local versus External Processing | Both require permitted processing; external transfer adds destination and disclosure considerations |
| Historical Integrity versus Revocation | Preserve attributable history as permitted while current restrictions govern accessibility, use and retention |
| Internal Traceability versus User Disclosure | Permitted internal accountability need not reveal protected source content, identities or metadata to a particular consumer |
| Indexing versus Information Rights | Indexes, embeddings, caches, derived outputs and search metadata remain subject to applicable restrictions |

Human-facing explanations should make allowed work, important restrictions, disclosure consequences and relevant gaps understandable. Inspectability does not imply that every consumer may see every detail. Protected result counts, titles, document identifiers, scores, existence checks, error messages, and coverage reports must not leak restricted information. Where details cannot be disclosed, an authorized qualified explanation must not falsely imply complete analysis. Concrete presentation, metadata protection, isolation and enforcement mechanisms remain open.

## Hypothetical Examples

These examples demonstrate the accepted boundaries; their illustrative restrictions are not universal policies or new owner decisions.

### Example B – External AI Restrictions

An Intelligence Pack requests external AI analysis of a confidential dataset. The user and Run are authorized to read and analyze the dataset locally for the accepted investigation, but the actual disclosure policy does not permit transmitting it to the requested external provider. The Pack's capability requirement and the model's usefulness do not grant external disclosure permission. The request is blocked before transmitting source records, prompts containing private context, embeddings, extracted Claims, metadata, or derived results.

Runtime checks whether a permitted local alternative satisfies the required capabilities, effective contracts and mandate. A compatible, already authorized alternative can proceed with its actual configuration and limitations recorded. If it cannot satisfy required output conditions, dependent work is deferred or blocked while authorized independent work may continue; the result explains the resulting partial coverage. A transformed summary is not an automatic exception. Any material analytical change needs an authorized new linked Run. The denial and consequential choice remain attributable within privacy limits, and permission to invoke any model still grants no external action authority.

### Example C – Authorization Revocation

Run R1 completes using a confidential dataset under valid authorization. The user later loses access. Future retrieval and continued use are assessed under current rights; R1's success does not let that user read the dataset, its cached Chunks or embeddings, protected derived Claims, a revealing Interpretation, or an export. Previously produced outputs are not assumed disclosable merely because the user once saw them.

Dependency and Provenance context identifies affected derivatives, reusable artifacts and downstream reports, with uncertainty retained where relationships are incomplete. Applicable outcomes may restrict access, suppress disclosure, invalidate reuse or withdraw results; any applicable deletion requirement also governs retained protected content. Unrelated public artifacts are assessed under their own context rather than automatically receiving identical restrictions. A newly authorized analyst may reuse only currently permitted, valid material satisfying the consuming contract. Removing a relevant input and renewing the analytical conclusion creates a new linked Run where the material-input/mandate rule applies.

R1 remains attributable as the analysis actually performed, to the extent accountability retention is permitted. Its conclusion is not secretly changed to suggest the private dataset was never used. An authorized auditor may access only the accountability context they are currently permitted to inspect. If protected payloads must be deleted, permissible history records the resulting unavailability and audit/reproduction limits without preserving those payloads in logs or revealing source identities to the revoked user. The historical mandate is not rewritten, and historical immutability is not treated as a right to retain protected content.

[Examples A and D](retrieval-and-information-access.md#hypothetical-examples) show mixed public/private investigation and incomplete retrieval without metadata leakage or definitive negative conclusions.

## v0.9 Review, Release, and External Action Boundaries

[Human Review and Collaboration](human-review-and-collaboration.md) applies this shared authority model to actor-specific review access, eligibility, scoped Resolution, and escalation. Assignment or participation does not grant decision authority, broader data access, release rights, or action permissions. Independent/concurrent reviewers may legitimately have different permitted context; review tasks and explanations cannot leak protected content or metadata. Pack requirements can narrow review conditions, never grant authority. Single-user and multi-user operation follow the same boundaries without universal team approvals.

[Outputs and External Actions](outputs-and-external-actions.md) applies ADR-045/046 to the actual artifact/version, intended recipient/destination, purpose, and disclosure context. A positive Assessment, ACCEPTED Resolution, completed artifact, or privacy transformation grants no automatic release right. Source restrictions, combined-inference risks, protected Evidence/citations/metadata, current authorization, and ADR-040 lifecycle consequences apply to disclosure, export, publication, re-release, reuse, and retention. Policy/risk may require additional authorized review; release history remains attributable only as permitted.

ADR-047 action authorization is distinct from ADR-039 external AI processing and ADR-046 output disclosure. A release or model invocation cannot authorize an application submission, message, record change, or unrelated external effect. Execution requires sufficient current Host capability, permitted actor/delegated authority, actual operation/destination/purpose/scope, disclosure rights, resource limits, and applicable approval. Policy may permit bounded predefined automatic actions in existing autonomy modes; approval cannot silently extend to materially changed action content or unrelated recipients/operations. Current conditions are checked at the relevant execution boundary, including after revocation or restriction changes. ADR-048 requires uncertainty-aware repeat eligibility and, where necessary, authorized verification/reconciliation/intervention; none of these follow-up or remedial operations creates its own access authority. Detailed enforcement and action protocols remain open.

## v0.10 Evaluation, Exchange, and Operational Access

[Evaluation](evaluation-system.md), [Community Registry and Exchange](community-registry.md), and [Operations and Diagnostics](operations-and-diagnostics.md) apply this shared authority boundary. Test/reference inputs, disputed judgements, reports, local Registry references, feedback and moderation context can contain protected content or metadata. Publication, adoption/installation, integrity, compatibility, Evaluation, activation and actual execution remain distinct; Registry visibility, Board statements, moderation, offline availability or `UNVERIFIED` usability cannot grant rights. Explicitly authorized contribution still requires relevant review, sanitization and rights checks; participation/synchronization does not automatically upload private Packs, data, discoveries, activity or Evaluation inputs.

Independent self-hosting/offline use remains possible with locally available authorized resources, without inferred mandatory central connectivity, telemetry or private-data upload. Local administration cannot turn untrusted Pack/source content into permission authority. Debugging, logs, telemetry, backups and recovery context remain subject to current information-use/disclosure restrictions, protected metadata, retention, revocation and deletion; they must not collect unrestricted source content, prompts, credentials or private Evidence automatically. Recovery, verification and remedial work require applicable current permissions and resources; earlier grants or a restart do not restore revoked rights. Diagnostic sharing with development, community or an external processor requires its actual permitted purpose/destination and relevant disclosure authority.

## Open Questions

The conceptual authority, combination, disclosure and lifecycle responsibilities above are decided. Their detailed realization remains unresolved:

- **OPEN QUESTION:** Concrete identity and authorization models, administrative delegation and role arrangements, and detailed permission/restriction representations.
- **OPEN QUESTION:** Policy precedence and conflict-resolution algorithms. Binding restrictions cannot be silently weakened while these mechanisms remain open.
- **OPEN QUESTION:** Cross-boundary and multi-user isolation, capability enforcement, untrusted-input handling, and protected metadata/coverage disclosure mechanisms.
- **OPEN QUESTION:** Cache authorization and invalidation, indexing/access enforcement, detailed revocation propagation, deletion procedures and erasure propagation.
- **OPEN QUESTION:** Legal retention determination, retention schedules, audit representations and audit-data lifecycle, permissible accountability after deletion, and reproducibility/access tiers.
- **OPEN QUESTION:** External AI provider-specific agreements, disclosure assessment, transfer mechanisms, destination-specific conditions, and domain-specific compliance requirements. No provider retention or compliance promise is accepted here.
- **OPEN QUESTION:** Detailed privacy-transformation assessment and methods, and domain-specific handling of indirect disclosure and multi-source inference.
- **OPEN QUESTION:** Retrieval planning/ranking/indexing/query algorithms, storage/retrieval technology choices, and detailed schemas, APIs and implementation technologies, as also tracked in the [Retrieval reference](retrieval-and-information-access.md#limitations-and-open-questions).

No application code, database, retrieval engine, programming language, security product, cloud infrastructure, deployment system, API or schema is selected. Claim-writing responsibility and domain-specific review authority remain open. ADR-041 through ADR-048 now resolve common review/collaboration, scoped authority, correction, release, action-control, and outcome-safety responsibilities; target-specific states/criteria, reviewer qualification and risk thresholds, assignment/concurrency/escalation/delegation algorithms, release-approval and action-enforcement mechanisms, protocols, reconciliation/compensation, and retention/deletion implementation remain OPEN QUESTIONS. Other unrelated architecture choices remain open.

## Accepted Storage Extension

[ADR-060](decisions/0060-workspace-and-tenant-isolation.md) defines workspace/tenant isolation under the existing Host authority, with ADR-061 extending copy lifecycle and restore obligations. The [focused coverage review](storage-architecture-review.md#formal-acceptance-and-consistency-verification) records formal acceptance of ADR-058 through ADR-061, consistency with earlier accepted decisions and bounded MVP1-08 Draft PR #21, and remaining profile choices and verification. These accepted responsibilities preserve this reference's OPEN QUESTIONS and existing semantics. This acceptance changes documentation only; it establishes no production durability, cloud readiness, secure deletion or multi-user isolation, and starts no MVP1-09 work.

[ADR-058's deployment contexts](decisions/0058-storage-architecture-and-portability.md#deployment-independence) distinguish local single-user, self-hosted server and externally hosted multi-user trust. External hosting changes operational trust and requires permitted data placement/operator access; it grants neither external AI processing under ADR-039 nor third-party disclosure, and preserves ADR-055's independent local option.

## Accepted Target Architecture Extension

[ADR-062](decisions/0062-research-workspaces-and-purpose-bound-release.md) refines ADR-060: public scope is usable by authorized workspaces; workspace-bound artifacts, including derivations from public inputs, need an explicit, purpose-bound, revocable release. [ADR-063](decisions/0063-configurable-public-data-access.md) sets the operator maximum for sources, network and external AI, which a workspace may only narrow. Neither a workspace nor a Pack can lift operator restrictions, and self-declared identifiers grant nothing.
