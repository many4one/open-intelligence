# Overall Architecture – v0.10

> **Konzeptdokument der Architekturrevisionen v0.1–v0.10, kein Umsetzungsstand.** Was davon heute gilt,
> steht in der Tabelle [Geltungsstatus heute](decisions/README.md#geltungsstatus-heute-stand-25112026); was
> gebaut ist und als Nächstes kommt, in [docs/plan.md](../plan.md). Begriffe von heute: [CONTEXT.md](../../CONTEXT.md).

## Simple for Humans, Precise Internally

Open Intelligence should expose the simplest mental model sufficient for understanding, control, and meaningful decisions. Users express a goal, inspect understandable capabilities/scope and resource ranges, run the analysis, and start a new Run for a mandate-changing modification. Inspectability does not imply mandatory exposure of internal complexity: graphs, Steps/Attempts, dependencies, accounting, caching/reuse, concurrency, and audit detail remain precise internally and available for advanced inspection. Important restrictions, external effects, uncertainty, and incomplete coverage remain understandable. This is an architecture principle, not a UI specification.

New Run does not mean physical duplication or recomputation of valid prior artifacts. Internal reuse must retain producer and consuming-Run Provenance. [ADR-029](decisions/0029-dependency-aware-stale-and-invalidation-semantics.md) requires contextual, dependency-aware currentness assessment: a new Run does not invalidate all prior artifacts, and changed dependencies do not rewrite history. Stale, superseded, and failed remain distinct; selective or deferred recomputation exposes limitations. Technical invalidation mechanisms remain open. Strict/adaptive/dynamic exploration policies describe permitted latitude and resource predictability, independently of Assisted/Supervised/Autonomous oversight; none is a product tier or pricing decision.

## Logical Components

The following boundaries describe responsibilities, not a commitment to separate services or deployment units.

| Component | Responsibility | EU Funding Example |
| --- | --- | --- |
| Source Ingestion | Acquire authorised document, record/dataset, media, or composite input through uploads, URL/API retrieval, or other paths; preserve originals, acquisition context, and meaningful resource relationships | Funding guidelines, FAQ, programme page, company Document |
| Document Processing, Fragmentation, and Chunking | Produce derived representations, structural/spatial/temporal context, addressable Fragments, and task-appropriate content units with original mappings, quality context, and applicable restrictions | OCR of a scan, paragraph and table Fragments |
| Knowledge Extraction | Propose Claims and Evidence links according to active Pack specifications, the execution contract, and host policy; retain Entity references and Claim-grounded Relationship/Event candidates | Deadline, funding rate, eligible company type |
| Core Information Model | Manage identity, versions, Evidence links, and separate information layers | Retain two conflicting deadline assertions |
| Retrieval and Information Access | Compose authorized selection strategies and expose usable information, original/derived context, Provenance, and coverage limitations | Retrieve programme conditions and permitted private applicant context with incomplete-search limits |
| Security, Privacy, and Access | Define shared Host-controlled authority, restrictions, purpose-bound use/disclosure, and revocation responsibilities across components | Permit private analysis while withholding unauthorized external transfer or publication |
| Analysis Planning | Produce explainable Draft Plans from Requests; support human edits | Propose funding/national/energy analysis with dependencies and budget |
| Analysis Runtime and Orchestration | Validate Plans and semantic dependency/output contracts; enforce partial-input and recalculation authority under mandate, policies, permissions, and resources; preserve distinct outcomes, completeness, uncertainty, and history | Retain independent funding work while blocking a conclusion lacking required applicant information |
| Pack Execution | Apply a Pack's schemas, rules, goals, and Discovery through authorized Steps; produce attributable non-destructive outputs | Match company/project profiles without overwriting another Pack's Interpretation |
| Interpretation and Analytical Results | Produce attributable Findings and Interpretations with reasoning, Evidence and uncertainty | Recommendation with missing proof of company size category |
| Human Review and Collaboration | Support target-specific review, independent contributions, assignments and scoped determinations without rewriting analysis or granting broader authority | Conflicting Finding Assessments coexist; a scoped Resolution may remain DISPUTED |
| Output Preparation and Release | Prepare versioned deliverables and identify specifically authorized releases with recipient, purpose, review and disclosure context | Expert-corrected application version released for an allowed recipient; submission needs separate authority |
| External Actions | Apply Host-authorized operation/destination/scope, current restrictions and required approval; preserve attempts, response/effect uncertainty and safe follow-up responsibilities | Authorized submission with a timeout remains unresolved until permitted verification or reconciliation |
| Evaluation | Assess actual component/configuration/workflow scope against an attributable basis, distinguish perspectives and dimensions, and reassess applicability after relevant change | Compare funding Pack compositions with absolute/marginal results and explicit regressions |
| Community Registry and Exchange | Maintain local references and optional connected discovery/exchange; distinguish publication, adoption, validation, activation, execution, feedback, Evaluation and moderation | Locally available UNVERIFIED Pack is evaluated for compatibility and Host-permitted use; no automatic private upload |
| Operations and Diagnostics | Support independent permitted local/offline work, resource/status visibility, restricted diagnostics and controlled recovery/updates | Recover an interrupted Run without changing its mandate or blindly repeating an uncertain submission |

## Information Flow

```mermaid
flowchart TD
    S[Source: information origin / Provenance context] --> D[Captured original: Document or other acquired-content context]
    D --> T[Derived representation across content types and modalities]
    T --> F[Fragment or addressable original location]
    F --> E[Evidence: Source-location link and role]
    E --> C[Claim: Proposed assertion]
    C --> N[Entity references]
    N --> R[Relationship projections / Event representations]
    C --> R
    R --> I[Interpretation: Matching and recommendation]
    C --> I
    E --> I
    P[Intelligence Pack: Specifications, rules, goals] -. guides proposals under execution contract and host policy .-> C
    P --> I
    I --> O[Traceable output / later application draft]
    H[Human Review] --> C
    H --> R
    H --> I
    EV[Evaluation] -. checks .-> C
    EV -. checks .-> R
    EV -. checks .-> I
```

The conceptual dependency is Source → captured original / original location context → Fragment or addressable location → Evidence → Claim → Entity references → Relationship / Event representations or projections → Interpretation. This is neither a prescribed technical pipeline nor a storage architecture. Entity references may be used during Claim proposal, and a Claim may contain a value rather than a second Entity reference. Source denotes origin/Provenance context; captured original denotes the concrete observed or acquired content/version, not a mandatory persisted Core object. Derived representations preserve their links to captured originals. The document-oriented special case is Source → captured Document version → Fragment → Evidence → Claim; record/dataset, media, and composite input need not become a Document or text. Appropriate original-location contexts may instead include a record/field, image region, audio/video interval, or compound-resource part; their final representation remains open.

Relationships must remain traceable to Claims and Evidence. Events are described or supported by Claims and Evidence. Multiple Claims may support, contradict, constrain, or temporally qualify either representation. The diagram does not assign persistent Claim-writing authority to a Pack or treat Relationships and Events as unsupported Core facts.

## Representative Workflow

1. Programme guidelines are imported as a specific original version. A new publication creates a new version.
2. Transformation and fragmentation preserve references to the page, paragraph, or table cell.
3. The Knowledge Extraction component proposes Claims about funding conditions and corresponding Evidence links according to the active Pack specifications, execution contract, and host policy. Pack specifications define what to seek; they do not imply that every Pack may persist Claims.
4. Company and project information is captured with its own Provenance. Self-reported information is not independently confirmed fact.
5. Rules check conditions. Missing information produces an unknown result; contradictions become visible.
6. The Interpretation produces a recommendation including prerequisites, reasons for exclusion, and required clarifications.
7. Review and Evaluation check the results. Later drafts include only traceable assertions and identify gaps.

## Execution and Boundaries

Each Analysis Run is one execution under one accepted analytical mandate, distinct from the Analysis Request. Its initial definition and mandate are immutable once execution starts; execution events, Attempts, outputs, and authorized within-mandate adaptations evolve append-only, with current state derived from preserved history. A material change to meaning, scope, relevant inputs, selected Packs, analytical parameters, or downstream human analytical decisions requires a new linked Run; the prior Run stops or completes in its actual state. Actual captured inputs, Pack/component/model versions, configuration, policies, resources, and reused artifacts remain attributable. Interchangeable adapters encapsulate import, extraction, and AI calls. Relevant component/configuration changes require assessment of Evaluation applicability and needed new coverage under ADR-050; focused testing does not automatically transfer earlier verification.

Source content and Pack content are inputs, not privileged system instructions. A Document must not authorise tools, permissions, or external actions. Write operations or external actions must be separated from analysis and explicitly authorised. Private content must not become public merely through publication of a Pack or Evaluation report.

A failed import or extraction is documented as such; it must not be interpreted as an absent funding condition. Repeated runs produce traceable results rather than silently overwriting them.

## v0.2 Pack/Core Execution Responsibilities

The [Intelligence Pack Model](intelligence-pack-model.md) extends Pack Execution without changing the component boundaries or information flow above. Packs primarily supply declarative domain content, workflows, AI capability requirements, and optional custom algorithms. The domain-neutral Core retains the information model and Provenance responsibilities.

The host/runtime checks compatible Pack versions and components, selects models satisfying required AI capabilities and considers preferred capabilities separately, and applies the capabilities actually granted by the host or administrator. Pack requirements, prompts, dependencies, and tool-use requests cannot grant permissions. Executable extensions have no automatic unrestricted host access, regardless of whether their code was written by a person or generated with AI.

Execution records identify actual Pack versions, composition, mappings, rules, extensions, model and model version, configuration, and grants. Required capabilities govern whether the Pack or specified workflow can operate correctly; missing preferred capabilities alone do not prevent the Pack from running. Recommended models are distinct from configurations actually tested in Evaluation Runs. Missing requirements or denied capabilities are visible, including any resulting incomplete workflow. Outputs remain extracted knowledge or Interpretation with traceable inputs; custom ranking does not become a truth source.

Self-hosted administrators retain ultimate execution-policy control and may deliberately grant broader permissions within applicable binding restrictions. Such grants do not erase narrowing Pack/component processing restrictions under ADR-035. The conceptual grant boundary is defined; its enforcement, isolation, and sandboxing implementation remain undecided. No programming language, database, framework, container technology, Vector Store, graph database, AI provider, or cloud provider is selected.

## v0.3 Knowledge and Analysis Boundary

The [Knowledge Architecture](knowledge-architecture.md) refines the logical information flow: Source → captured original / original location context → Fragment or addressable location → Evidence → Claim, with Entity references and Claim-grounded Relationship projections and Events. The diagram above makes epistemic dependencies explicit, not a technical pipeline, storage model, or permission policy for Claim creation. Claims and Evidence can feed multiple Interpretations rather than one authoritative truth record.

The Core manages objects and history. General analysis is supplied by the default General Intelligence Pack, not by an epistemic authority inside the Core. “Default” means a generally available baseline Pack for domain-independent analysis. It does not imply automatic activation for every analysis, mandatory participation in every composition, privileged trust, or authority over specialised Packs. Future Pack selection may assess whether it is useful for a particular task; not every analysis must run it. The exact activation and selection policy remains an **OPEN QUESTION**. It can support general extraction, contradiction detection, temporal analysis, identity proposals, and consolidation. Specialised Packs may produce alternative or more precise Interpretations with the same underlying Evidence; consolidation remains a scoped Interpretation.

Temporal context, multidimensional uncertainty, reversible Entity Resolution, and Human Review remain traceable across extraction and analysis. Claim creation responsibilities across extraction-oriented and analysis-oriented Packs are intentionally open; described extraction capabilities do not settle the final policy. **OPEN QUESTION:** Which Packs or components may create Claims, and under what extraction, derivation, refinement, and review responsibilities?

Recurring Discovery may lead to AI-generated Pack drafts that require Human / Expert Review and Evaluation before possible publication. Generation does not approve, verify, install, publish, or grant permissions; private discoveries are not automatically shared.

More Packs do not automatically improve Intelligence. Compositions require Evaluation of both absolute performance and marginal changes against meaningful baselines. A future selection capability may recommend tested combinations but must not assume that every available Pack should run; no selection algorithm is defined.

## v0.4 Source Ingestion and Document Processing

[Source Ingestion and Document Processing](source-ingestion-and-document-processing.md) describes the complete conceptual path from authorised input to analysis availability. It covers manual/recurring acquisition across document, record/dataset, media, and composite input; compound relationships; original-version integrity; Source lineage; duplicates/near-duplicates; multimodal derived processing and privacy transformations; structure and location mappings; Fragment/Chunk roles; quality, reprocessing, and usage/disclosure/retention restrictions through hand-off. These responsibilities do not prescribe services, physical storage, supported formats, a pilot, or algorithms.

Processing readiness is purpose-dependent and not a verification of source truth. Derived content must retain original context and limitations; denied access, failed processing, or incomplete acquisition must not appear as absent domain facts. Pack specifications guide downstream analysis without deciding persistent Claim-writing authority.

The [Architecture Roadmap](architecture-roadmap.md) continues platform-wide conceptual coverage before detailed design. v0.5 established Runtime decisions; v0.6 simplifies their human model and decides dependency-change semantics together with Run boundaries; v0.7 adds conceptual contracts, partial inputs, uncertainty, and recalculation control. v0.8 documents Retrieval and Security/Privacy/Access boundaries; v0.9 adds Human Review/Collaboration and Outputs/External Actions; v0.10 adds Evaluation, Community Exchange and Operations. A platform-wide completeness/contradiction review, remaining Pack Lifecycle/AI Components and cross-component gaps precede prioritization of detailed contracts, MVP boundaries and implementation planning. v0.10 does not declare overall completeness or readiness.

## Current Analysis Runtime over the v0.5/v0.6 Foundations

[Analysis Runtime and Orchestration](analysis-runtime-and-orchestration.md) preserves the historical v0.5 decisions in ADR-009 through ADR-022 and records the current simplification in ADR-023 through ADR-029. An Analysis Request leads to a Draft Plan, Runtime validation and required human/policy decisions, a Validated Plan, and a new Analysis Run. Execution uses a dependency-aware Execution Graph of Analysis Steps and Execution Attempts, not the epistemic location chain above as a prescribed linear pipeline.

AI proposes strategies and expansion; Runtime validates dependencies, compatibility, required capabilities, permissions, budgets, Control Policy, and safety. Authorized humans can edit Draft Plans before execution and inspect/pause/resume/cancel active Runs. AI may change the execution path within accepted mandate, permissions, and resources; material analytical changes start a new Run rather than an analytical Plan Revision. Assisted, Supervised (recommended default), and Autonomous Modes retain the same grant, budget, and Provenance boundaries.

Each Pack produces its own attributable append-only outputs. A failed Step does not automatically erase successful independent work. Run outcomes distinguish SUCCESS, PARTIAL_SUCCESS, FAILED, CANCELLED, and BUDGET_EXHAUSTED and expose missing dimensions. Retry adds an Attempt to the same Step/Run; Rerun creates a new Run. Budgets constrain both planning and execution, and any reduced scope or depth remains visible.

Findings are immutable analytical outputs, not a rename of Claim or Interpretation. Independent human Assessments and scoped workflow Resolutions retain their own authority and history. Conflicts can remain DISPUTED or UNRESOLVED; no Resolution declares universal Core truth. Mandatory Provenance identifies actual execution, Evidence, analytical inputs, and human/AI/Runtime/policy decisions. The general Claim-creation responsibility and final knowledge schemas remain OPEN QUESTION.

### v0.7 Dependencies, Partial Inputs, Uncertainty, and Recalculation

[ADR-030 through ADR-034](decisions/README.md#architecture-v07-dependency-uncertainty-and-recalculation-decisions) integrate nine accepted decisions. Component/Pack specifications and proposed task requirements become validated semantic contracts in the Run plan; Runtime enforces input admissibility and downstream output usability. Contracts apply to document, record/dataset, media, knowledge, and derived-content contexts and cannot override mandate, policy, permissions/restrictions, compatibility, resources, or quality requirements.

The [Runtime reference](analysis-runtime-and-orchestration.md#adaptive-partial-input-execution) defines permitted blocking/deferral, partial work, alternatives, hypotheses, and authorized information requests. Missing evidence is not automatically evidence of absence. Contract acceptance does not silently narrow the mandate. Technical status, required-work fulfillment, coverage/completeness, evidential support/uncertainty, and human acceptance remain distinct; structured uncertainty preserves its common minimum and domain-appropriate extensions without a universal score.

Recalculation control distinguishes dependency impact, reuse validity, recomputation need, new-Run authorization, compatible reuse selection, and scheduling/deferral. Policy may initiate, propose, defer, or permit requested work but cannot bypass immutable mandates or authorization. Historical artifacts remain unchanged; contextual staleness, explicit supersession, and failed execution remain distinct. Repeated changes cannot cause uncontrolled Runs or consumption. Users receive understandable impact/limitation summaries rather than mandatory dependency graphs; detailed mechanisms remain open.

## v0.8 Retrieval and Information-use Boundaries

[Retrieval and Information Access](retrieval-and-information-access.md) and [Security, Privacy, and Access](security-privacy-and-access.md) explain [ADR-035 through ADR-040](decisions/README.md#architecture-v08-retrieval-information-access-security-and-privacy-decisions). The security reference defines common authority responsibilities; other components apply them without introducing parallel authorization models. A shared logical retrieval boundary does not require one physical service, database, or universal algorithm.

The conceptual interaction is: a task supplies purpose, actor and mandate context; Host-authorized operations and binding restrictions constrain retrieval; selected information travels with permitted Provenance, coverage and use limitations; Runtime validates actual downstream consumption against contracts and current authorization. Combination, external processing, sharing, export, and reuse each require the applicable authorized use. A prior successful retrieval or a validated initial Plan is insufficient to establish future permission.

| Boundary | Responsibility and implication |
| --- | --- |
| Authorization versus Retrieval | Authorization controls permitted operations and disclosures; Retrieval selects information within those constraints. Selection relevance confers no authority. |
| Retrieval versus Knowledge | Retrieval exposes information and context; it neither determines truth nor automatically creates Claims, Findings, or Interpretations. |
| Host versus Intelligence Pack | Host and authorized administrative policy govern actual grants; Packs request capabilities and may narrow their own processing through additional restrictions. |
| Local versus External Processing | Both need permitted operations; external transfer additionally requires authorized disclosure. An external model invocation grant does not authorize external actions. |
| Historical Integrity versus Revocation | Preserve attributable analytical history as permitted; current restrictions govern content accessibility and retention, including applicable deletion. |
| Internal Traceability versus User Disclosure | Permitted internal accountability is distinct from disclosure to a consumer; protected content, identities, and metadata cannot leak through audit or coverage reports. |
| Indexing versus Information Rights | Indexes, embeddings, caches, derived outputs, and search metadata remain subject to applicable restrictions and cannot create alternative access paths. |

Requested retrieval scope differs from actually examined information. No matching results cannot silently become evidence of absence when coverage is incomplete, unknown, unavailable, or inaccessible. Authorized consumers receive meaningful limitations and structured uncertainty; counts, titles, identifiers, scores, existence checks, and errors must not disclose protected information. Mixed public/private analysis preserves contributing restrictions and indirect-inference risks in derived results; public inputs do not make a combined output publishable.

Current authorization is evaluated at relevant use boundaries without changing a started Run's immutable analytical mandate. Restriction changes trigger dependency-aware impact and reuse assessment under ADR-029/034. Material mandate or relevant input changes requiring renewed analysis create new linked Runs under ADR-024; history, staleness, disclosure suppression, withdrawal, and deletion remain distinct concerns. No blanket retention or universal deletion guarantee is introduced.

## v0.9 Review, Release, and External Effects

[Human Review and Collaboration](human-review-and-collaboration.md) and [Outputs and External Actions](outputs-and-external-actions.md) explain [ADR-041 through ADR-048](decisions/README.md#architecture-v09-human-review-collaboration-outputs-and-external-actions). Common review context supports Findings, Claims/Evidence, identity proposals, Relationships/temporal Interpretations, analytical Interpretations, Pack proposals, and output candidates without converting every target into a Finding. Target-specific criteria and authority remain distinct. Existing Finding Assessment and Resolution states retain their established scope; independent opinions and reconsiderations do not overwrite one another or determine majority truth.

| Boundary | Responsibility and implication |
| --- | --- |
| Review versus Resolution | Individual judgement and considered context differ from a determination by applicable scoped workflow authority; neither establishes universal Core truth. |
| Review versus Evaluation | Review of one artifact does not automatically verify a Pack, model, or composed configuration; Evaluation retains its benchmark and validation scope. |
| Collaboration versus Authority | Participation, assignment and access do not grant eligibility, Resolution authority, release rights or action capabilities. |
| Correction versus Reanalysis | Attributable corrections can update knowledge/review context without new execution; renewed analysis with material changes requires a new linked Run under ADR-024. |
| Output versus Release | A prepared or technically completed artifact is distinct from a specific version authorized for a recipient, purpose and disclosure context. |
| Release versus External Action | Release does not authorize sending, submission or mutation; actual operations must satisfy their applicable disclosure and action controls. |
| Authorization versus Execution | A proposal or human approval does not replace Host-granted capabilities, approved scope, current restrictions or resource limits. |
| Attempt versus Effect | Sending a request or observing local success differs from confirmed external effect; timeout or missing confirmation can leave the effect unknown. |
| Historical Integrity versus Retention | Preserve attributable review, release and action history as permitted; append-only principles do not authorize prohibited content retention. |

The conceptual flow is reviewable artifact/context → independent review contributions → a scoped determination where applicable → versioned output preparation → authorized release of a specific version/context → separately authorized action proposal and execution where requested. These are logical dependencies, not mandatory sequential workflows or separate services. One authorized user may perform several responsibilities when policy permits; no artificial team or mandatory multi-person approval is introduced.

Review alone does not create an Analysis Run or authorize recalculation. An accepted correction affecting identity, assumptions, relevant inputs, scope, parameters or downstream analytical decisions may make dependent work stale for its consuming context; materially renewed analysis follows ADR-024 with current authorization, contracts, resources and compatible reuse under ADR-027/029/034. Earlier Findings, Claims, mandates and completed execution are not silently rewritten, including during concurrent or in-flight review.

Output versions and releases retain their source analysis, producer, review/disclosure context, Evidence, assumptions, uncertainty, coverage and methodological limits. Current restrictions on contributing data, indirect inference, citations and metadata apply to each intended recipient and release purpose. A positive Assessment, ACCEPTED Resolution, released artifact or permitted external AI call supplies no independent action authority. Assisted, Supervised and Autonomous Modes remain constrained by Host grants, current restrictions, approved operation/destination/content scope and risk-dependent policy; bounded automatic actions remain possible.

External action accountability distinguishes intention, authorization, actual attempt, observed response and confirmed effect where available. Technical failure or timeout is not proof of no effect. Further consequential action requires authorized assessment of prior effect, duplication/conflict risk and retry eligibility, with verification, reconciliation or authorized intervention where necessary. Internal cancellation does not reverse an effect; withdrawal and compensation are separate attributable operations. Analytical Retry/Rerun remains unchanged and cannot silently repeat external effects. Attempts, checks and remedies remain subject to resources, privacy, revocation and retention/deletion restrictions.

## v0.10 Evaluation, Community Exchange, and Operations

[ADR-049 through ADR-057](decisions/README.md#architecture-v010-evaluation-community-exchange-and-operations) establish the responsibilities explained in [Evaluation System](evaluation-system.md), [Community Registry and Exchange](community-registry.md) and [Operations and Diagnostics](operations-and-diagnostics.md). These remain logical responsibilities, not mandatory services or a deployment architecture. Each applies the existing shared security, Provenance, contract and immutable-Run boundaries.

| Boundary | Required distinction |
| --- | --- |
| Evaluation versus Execution | Evaluation assesses an identified configuration/context. Technical success is not analytical quality; an Evaluation Run retains its established meaning and is not silently renamed an Analysis Run. |
| Evaluation versus Verification | Evidence, Board statements and quality assertions retain their actual scope. A changed configuration needs applicability assessment and cannot automatically inherit verification. |
| Evaluation versus Core Truth | Attributable reference answers and judgements may be disputed; comparisons use their stated basis rather than universal truth. |
| Publication versus Adoption | Discoverable published content is not automatically adopted, activated, compatible or trusted locally. |
| Adoption versus Execution | Local availability does not replace compatibility validation, current Host grants, contracts or binding restrictions. |
| Community Feedback versus Evaluation | Ratings, benchmarks, expert review and real-world outcomes are complementary perspectives; popularity and moderation are not verification. |
| Registry Exchange versus Private Data | Optional participation and synchronization grant no permission to upload private Packs, inputs, discoveries, activity or corrections. |
| Local Operation versus Connected Services | Fundamental operation can be independent; genuinely remote dependencies remain unavailable offline unless an authorized compatible alternative exists. |
| Diagnostics versus Analytical Provenance | Operational failure/resource context differs from mandatory analytical attribution; their relevant relationships are traceable without unrestricted payload collection. |
| Recovery versus Rerun | Permitted continuation preserves the mandate. Material analytical/configuration changes require linked new Runs, while analytically immaterial compatible adaptations remain under ADR-025. |
| Recovery versus External Effect | Restart or internal replay does not authorize repeating an uncertain consequential action; ADR-048 verification/reconciliation/intervention responsibilities remain effective. |
| Historical Integrity versus Retention | Preserve permissible history, while diagnostics, backups, registry/recovery copies and audit context remain subject to current restrictions and applicable deletion. |

Evaluation identifies the actual object/configuration, version, task, inputs, benchmark/assessment basis and execution/reproducibility context across processing, models, Packs, compositions, retrieval, Runtime and whole workflows. Component quality is not system quality. Reports keep analytical quality, coverage, uncertainty handling, cost/runtime and operational reliability distinct; failed/incomplete/unavailable/skipped tests are not passes. Composition requires absolute and marginal assessment against meaningful baselines under ADR-006; no normal customer Analysis Run is required to execute a full benchmark suite.

Change relevance, dependencies, risk and potential regression guide impact assessment and needed re-evaluation coverage. The amount of testing and the validity of an earlier verification are separate questions. Historical reports keep their actual meaning; selective tests or unchanged relevant evidence do not verify untested behavior in a new model, fork or composition. Plural justified references and Board statements coexist with attribution and limitations, but each comparison identifies the actual reference basis and procedure. Different bases cannot silently appear directly comparable, and no review or Resolution establishes universal Core truth.

Independent installations may retain their own Pack/Evaluation references and use permitted local content offline. A public Hub, multiple compatible Registries and possible future federation remain optional, with no mandatory central account or ongoing synchronization. Identity, version, origin and Provenance travel with exchanged references; integrity, compatibility, Evaluation, publication and execution remain separate. UNVERIFIED Packs may be published and used when Host policy permits. Feedback, formal reports, Board statements and moderation retain distinct authority and history. Contributions require explicit authorization, relevant review, sanitization and rights checks; challenges and appeals are supported conceptually without selecting governance procedures.

Operations distinguishes health, service/resource failures, execution status, analytical completeness, evidence, review and Evaluation. Restricted diagnostics may explain failed or blocked work without automatically collecting source content, prompts, credentials, private Evidence or protected metadata; debugging is not an access bypass. Diagnostic minimization cannot remove mandatory Provenance. Single-user and organizational self-hosting need no central cloud, telemetry or private-data upload. Offline work still requires available authorized data, models, resources, capabilities and relevant context; it does not promise external service availability or permanent authorization.

Recovery distinguishes completed, incomplete, failed and interrupted work from uncertain external effects. Continued or retried work must remain allowed by current permissions, contracts, relevant dependencies and resources; compatible reuse retains producer/consumer attribution. Updates preserve actual versions and historical context without silently changing a started mandate or transferring Evaluation. Material changes use linked new Runs; operational updates alone do not universally require them. Recovery limitations and unavailable context remain explicit, and no guaranteed restoration, rollback or external-effect reversal is introduced.

This completes the requested conceptual coverage of the three v0.10 areas. Overall architecture completeness, production readiness, a selected MVP and a technical stack remain unestablished; the [Roadmap](architecture-roadmap.md) records the next platform-wide review and remaining conceptual work.

## Open Questions

- **OPEN QUESTION:** Which detailed contract representations/compatibility methods, capability enforcement, isolation, and sandboxing implementations realise the host/admin grant model for Pack components? Conceptual contract authority and enforcement responsibilities are accepted in ADR-030.
- **OPEN QUESTION:** How are repeated imports, ongoing updates, and dependent recalculations technically coordinated? Dependency-aware impact/reuse and policy-controlled recalculation boundaries are accepted in ADR-029/034; propagation, repeated-change coordination, and scheduling mechanisms remain open.
- **OPEN QUESTION:** Which technical storage, search, and runtime architectures meet the domain requirements?
- **OPEN QUESTION:** Which concrete identity/authorization models, policy precedence, restriction representations, cross-boundary/multi-user isolation, and cache/revocation/deletion mechanisms implement the v0.8 responsibilities? Conceptual authority, purpose, disclosure, and lifecycle boundaries are accepted; detailed mechanisms and domain compliance determinations remain open in the [security reference](security-privacy-and-access.md).
- **OPEN QUESTION:** Which target-specific review states/criteria, reviewer representations/eligibility, concurrency/conflict handling, assignment/notification, risk thresholds, voting/escalation/delegation algorithms, output formats/rendering/signatures/templates, release approvals, action adapters/protocols, idempotency/transaction/delivery/reconciliation/compensation mechanisms and in-flight coordination realize v0.9? These details do not weaken the accepted boundaries; no implementation technology or final policy precedence is selected.
- **OPEN QUESTION:** Which Evaluation datasets, metrics, coverage/risk thresholds, applicability/impact methods and reference-dispute/Board procedures realize ADR-049/050/051? Which Registry namespaces/protocols/synchronization, packaging/signature/compatibility/activation mechanisms and rating/moderation/appeal procedures realize ADR-052/053/054? Which diagnostic collection/retention, backup/checkpoint/restore/failover, restart/update and recovery-coordination mechanisms realize ADR-055/056/057? These remain deferred alongside detailed schemas/APIs, implementation technologies and legal/commercial arrangements.

## Accepted Storage Extension

[ADR-058](decisions/0058-storage-architecture-and-portability.md) defines storage responsibilities and deployment portability within existing logical components, without creating a universal framework or new services. The [focused coverage review](storage-architecture-review.md#formal-acceptance-and-consistency-verification) records formal acceptance of ADR-058 through ADR-061, consistency with earlier accepted decisions and bounded MVP1-08 Draft PR #21, and remaining profile choices and verification. These accepted responsibilities preserve this reference's OPEN QUESTIONS and existing semantics. This acceptance changes documentation only; it establishes no production durability, cloud readiness, secure deletion or multi-user isolation, and starts no MVP1-09 work.
