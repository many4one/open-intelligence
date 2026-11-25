# Intelligence Pack Model – Architecture v0.10

> **Konzeptdokument der Architekturrevisionen v0.1–v0.10, kein Umsetzungsstand.** Was davon heute gilt,
> steht in der Tabelle [Geltungsstatus heute](decisions/README.md#geltungsstatus-heute-stand-25112026); was
> gebaut ist und als Nächstes kommt, in [docs/plan.md](../plan.md). Begriffe von heute: [CONTEXT.md](../../CONTEXT.md).

## Historical Scope and Later Extensions

Architecture v0.2 extended the [v0.1 Intelligence Pack concepts](intelligence-packs.md), focusing exclusively on the Pack model and its interaction with the Core. Those decisions remain in force. Architecture v0.3 adds the [Knowledge Architecture](knowledge-architecture.md) and the clarifications below. Architecture v0.5 established the Runtime contract; v0.6 refines it to mandate-bounded adaptation and new Runs for material analytical changes, with [Analysis Runtime and Orchestration](analysis-runtime-and-orchestration.md). The [Vision](vision.md), [Core Concepts](core-concepts.md), and existing Evidence First principles remain the foundation.

Architecture v0.7 clarifies the Pack/component origins of validated dependency/output contracts and their relationship to partial inputs, structured uncertainty, completeness, and recalculation. ADR-030 through ADR-034 extend the Runtime boundary; they select no Pack format or executable interface and grant no new Pack authority.

This document defines conceptual responsibilities and constraints, not a package format, executable interface, Pack Builder UI, or implementation technology. All programmes and results in the EU Funding Intelligence Pack example remain hypothetical.

## Definition and Identity

An **Intelligence Pack** is a versioned, primarily declarative package of domain knowledge and analysis capabilities. Declarative content is the default. Executable extensions are optional mechanisms for custom algorithms or specialised processing, not the foundation of the model.

**Pack identity** identifies a maintained body of domain knowledge and capabilities across releases. A **Pack version** identifies a particular published state of that Pack. An execution configuration specifies how particular versions and components are used for a run; it is not interchangeable with Pack identity or Pack version. A fork has its own identity and retains a reference to its origin.

Published versions remain referenceable and must not silently change. Authoring revisions, Discovery proposals, and execution results do not mutate a published version. Changes intended for publication belong to a future version. This distinction does not prescribe a version numbering scheme.

## Conceptual Contents

| Content | Conceptual role | EU Funding example |
| --- | --- | --- |
| Metadata | Identity, version, origin, maintainer, scope, and existing licence information | Funding analysis scope and Pack lineage |
| Domain schemas | Vocabulary and structural constraints | Programme and applicant schema |
| Entity, Claim, Relationship, and Event definitions | Domain-specific types using the Core model | Programme, eligible cost, administering organisation, call opening |
| Extraction specifications | Information sought, context, and Evidence requirements | Funding rate, reference basis, exceptions, and source location |
| Domain rules | Explicit checks and domain reasoning | Compare eligibility conditions with company characteristics |
| AI instructions / prompts | Analysis instructions interpreted within host-authorised execution | Extract conditions with supporting Fragments |
| Analysis goals | Tasks, expected outputs, and boundaries | Explain suitable programmes and unresolved prerequisites |
| Workflows | Relationships between steps, semantic input/output requirements, and review points, integrated into validated effective contracts | Extract, review, match, rank, and later draft |
| Discovery specifications | How unknown concepts and patterns become proposals | Propose a previously unmodelled consortium requirement |
| Mappings to other schemas or Packs | Explicit semantic correspondence and transformations | Map German applicant categories to a shared applicant schema |
| Evaluation references and assets | Benchmarks, test cases, Evaluation Runs, and reviews | Tests for funding exceptions and conflicting deadlines |
| Known limitations | Documented gaps, failures, and scope restrictions | Unreviewed categories or incomplete programme coverage |
| Compatibility and capability requirements | Required Core functions, compatible versions, and requested permissions | Structured output support and scoped Document access |
| Optional executable extensions | Custom algorithms or specialised processing | Private consultancy ranking algorithm |

These contents are not a mandatory list of fields or a final manifest. A useful Pack can be entirely declarative. Evaluation assets remain subject to data rights and privacy boundaries; referring to an asset does not authorise access to it.

## Domain Experts First

The model must support useful Pack creation and maintenance without programming knowledge. Funding consultants, journalists, researchers, compliance specialists, and investigators should eventually be able to author domain knowledge through a future Pack Builder.

| Authoring path | Responsibility and boundary |
| --- | --- |
| Declarative domain authoring | Experts express schemas, extraction specifications, rules, goals, workflows, and Evaluation content without writing code |
| AI-assisted content generation | AI proposes Pack content that remains reviewable, with its origin recorded; generation does not approve or publish it |
| Optional executable extension development | Developers or AI-assisted authors implement capabilities that need custom algorithms; executable content is identified separately |

The conceptual model must expose domain meaning, dependencies, Evidence requirements, limitations, and review context independently of executable implementation details. It must distinguish authored content, generated proposals, and accepted content. This supports a future Pack Builder without defining its interface.

**OPEN QUESTION:** Which declarative rule and workflow expressiveness is sufficient for useful expert-authored Packs, and where are executable extensions necessary?

**OPEN QUESTION:** What authoring representation and validation contract will support a future Pack Builder without requiring programming knowledge?

## Interaction with the Core

The Pack supplies domain meaning, specifications, workflows, and optional algorithms. The Core remains domain-neutral and manages Source, Document, Fragment, Entity, Claim, Evidence, Relationship, Event, Interpretation, Provenance, execution records, and Evaluation references as described in v0.1.

The host/runtime interprets Pack requirements, selects compatible components, applies administrator policy, and mediates execution within granted capabilities. A Pack declares what it needs; it cannot decide what it is authorised to access or do. Domain rules and AI instructions remain subject to the same authority boundary.

Outputs preserve the distinction between extracted knowledge and Interpretation. A custom eligibility score or funding ranking is an Interpretation or derived calculation with traceable inputs and method, not a new authoritative Source. Where Claim creation is permitted, writing derived Claims does not bypass Evidence requirements or review, and no Pack component may overwrite Raw Sources. **OPEN QUESTION:** Which Packs or components may create Claims, and under what extraction, derivation, refinement, and review responsibilities? Pack specifications guide proposals; neither specifications nor the illustrative capabilities below grant every Pack permission to persist Claims.

Conceptually, a run identifies the selected Pack versions and composition, checks compatibility, resolves granted capabilities and AI requirements, executes permitted workflow steps, and records outputs and failures with Provenance. This is a responsibility model, not a fixed scheduling or execution algorithm. An unmet requirement must remain visible rather than silently producing an apparently complete result; a permitted partial workflow must disclose its omissions.

**OPEN QUESTION:** What detailed representations and interfaces connect declarative execution, executable extensions, and Core-managed results? Conceptual dependency/output-contract origins, validation, and consumption responsibilities are accepted in ADR-030; packaging and formal interfaces remain undecided.

## Custom Algorithms as First-Class Capabilities

Organisations may use proprietary algorithms within private Intelligence Packs without publishing the algorithm or private domain knowledge. Examples include custom funding-programme ranking, proprietary eligibility scoring, company-network analysis, specialised Entity resolution, organisation-specific risk models, and domain-specific calculations.

An executable extension declares its purpose, inputs, outputs, compatibility requirements, limitations, and requested capabilities. Its version or identifiable state is part of execution Provenance and Evaluation. These conceptual requirements do not specify an extension interface or packaging technology.

Custom code may be human-written or generated with AI assistance. Both receive exactly the same permission and trust treatment. AI generation confers no authority, exemption from review, or implicit permission to execute.

Private execution records can retain enough information to trace inputs, algorithm state, configuration, and outputs without publishing implementation details. If an evaluator cannot inspect an algorithm or its data, the resulting limitation must be disclosed rather than described as full independent reproducibility.

## Capability and Execution Policy

Capabilities express requested operations and their scope. The host or administrator decides which are actually granted. The following examples illustrate the model; they are not a final permission vocabulary.

| Requested capability | Example scope | Authority boundary |
| --- | --- | --- |
| Read imported Documents | Selected programme versions or explicitly provided project Documents | Does not authorise reading unrelated host files |
| Read structured knowledge | Selected Entities, Claims, and Evidence | Does not imply access to all private knowledge |
| Write derived Claims | Derived results for a specified analysis | Does not permit changing originals or declaring results verified |
| Execute local computation | Run the designated ranking algorithm | Does not imply unrestricted host access |
| Call an AI model | Use compatible capabilities for a designated task and input scope | Does not authorise sending arbitrary private data |
| Access a specific external API | Specified destination and operation | Does not imply general external network access |
| Access explicitly provided credentials | Credentials scoped to an approved operation | No credentials are embedded in the Pack; access is not a grant for unrelated use |
| Perform an external action | A specifically authorised submission or other action | Analysis, recommendation, and draft generation do not authorise the action |

Declarations and grants must be distinguishable in execution records. Dependency declarations, composed Packs, AI instructions, generated code, and model tool-use requests cannot grant or expand permissions. Source Documents, prompts, Pack content, and extracted data are inputs and must never implicitly become privileged system instructions.

Trust assessment considers Provenance, permissions, Evaluation, review, and execution characteristics. Verification of domain quality does not itself grant execution capabilities. Denied capabilities and their effect on the workflow must be visible.

In self-hosted installations, the system administrator retains execution-policy control and may deliberately grant broader capabilities within applicable binding restrictions. That is an administrator decision, not Pack self-authorisation or an implicit consequence of installation. Pack/component processing restrictions may only narrow effective use and cannot be treated as permissions or silently removed by a broader grant.

The shared [Security, Privacy, and Access](security-privacy-and-access.md) reference defines conceptual authority under [ADR-035](decisions/0035-host-controlled-access-and-pack-restrictions.md). The Host and its authorized administrative policies govern actual grants; Pack/component restrictions can narrow their own processing requirements. Actual use considers actor, purpose, mandate, operation, data scope, and binding restrictions, with current authorization validated at relevant use boundaries. No final permission hierarchy is introduced here.

**OPEN QUESTION:** How are concrete identity, capability scopes, grants, revocation, delegation, restriction representations, and enforcement mechanisms defined? Conceptual authority and lifecycle consequences are accepted in ADR-035/040; detailed models remain open.

**OPEN QUESTION:** Which isolation and sandboxing implementations enforce the conceptual boundaries, including local computation and external access?

**OPEN QUESTION:** How are deliberate broader administrator grants and their consequences made explicit in execution and Evaluation records?

## Pack Characteristics and Trust

Open Intelligence has one conceptual Intelligence Pack model. Visibility, executable content, content openness, Evaluation status, trust, and requested or granted capabilities are independent characteristics, not separate Pack classes or commercial tiers.

| Characteristic | Illustrative values or distinctions |
| --- | --- |
| Visibility | Public or private |
| Executable extensions | Present or absent |
| Content | Open, proprietary, or mixed |
| Evaluation status | Unevaluated (`UNVERIFIED`) or evaluated; other future statuses remain an **OPEN QUESTION** |
| Capabilities | Requested capabilities versus capabilities actually granted by the host or administrator |

These examples are conceptual, not final field names, manifest syntax, or an implementation format. A public Pack may contain executable extensions; a private Pack may be completely declarative. Proprietary content does not make a Pack an Enterprise product. Evaluated status does not itself establish verification or trust.

Neither public nor private visibility automatically establishes trust. Trust depends on Provenance, Evaluation, review, execution characteristics, and permissions rather than visibility or commercial status. Declarative content can still request consequential workflows or AI operations, so declarative authoring is not a blanket security guarantee.

The model supports both open Community Packs and private proprietary Packs without requiring publication of private knowledge or introducing a paywall or licensing restriction.

**OPEN QUESTION:** How should independent Pack characteristics and trust information be described consistently without defining separate Pack classes?

## AI Provider Independence

Packs should normally describe AI capabilities rather than require a specific vendor or model. They distinguish the following concepts:

| Concept | Meaning | Illustrative examples |
| --- | --- | --- |
| Required capabilities | Capabilities without which the Pack or a specified workflow cannot operate correctly | Structured output, minimum context capacity, required language or multilingual capability |
| Preferred capabilities | Capabilities that improve quality or enable optional functionality but are not mandatory for the Pack to run | Vision support, higher reasoning capability, a larger context window |
| Tested configurations | Specific models, model versions, providers, parameters, and configurations actually used in Evaluation Runs | A specific model and version with the configuration recorded in an Evaluation Run |

These distinctions are conceptual only; they do not define YAML, JSON, final field names, or a manifest format. Whether a capability is required or preferred depends on the Pack and workflow; the examples do not assign a universal category to vision, reasoning, or other capabilities. Missing preferred capabilities do not by themselves prevent the Pack from running; limitations affecting optional functionality or quality must remain visible.

AI capabilities are distinct from execution permissions: tool-use support does not grant authority to use a tool, and AI access does not authorise unrestricted data disclosure.

The Core/runtime may satisfy required capabilities with different compatible models and consider preferred capabilities separately. Maintainers may document recommended or tested models without making the Pack fundamentally dependent on one provider. A recommendation is not evidence of a tested configuration, and selection of a compatible model is not proof of equivalent quality. If a Pack truly needs a model-specific feature that cannot be expressed as a general capability, that dependency must be explicit and visible rather than hidden.

Evaluation always records the actual model, model version, provider, parameters, and configuration used, including relevant AI instructions and component states; required or preferred capabilities and recommended models cannot substitute for this record. The conceptual unit of comparison is **Pack version + model + configuration + benchmark**. A model substitution creates a different execution configuration whose quality cannot inherit verification automatically.

**OPEN QUESTION:** How are required and preferred AI capabilities expressed and compatibility assessed across models?

**OPEN QUESTION:** Should explicit model-specific requirements that cannot be expressed as general capabilities be allowed or restricted?

**OPEN QUESTION:** Which model and configuration details are needed for meaningful reproducibility when a provider changes model behaviour?

## Pack Composition

Composition combines explicitly selected Pack versions without modifying their underlying published content. Dependencies identify required Packs or capabilities; version constraints express acceptable dependencies. An actual run records the exact versions selected, not only the constraints.

Extension or inheritance may add or specialise domain definitions and rules. It must preserve origin and make the relationship to the base explicit. Composition is not assumed to be inheritance, and inheritance is not a silent rewrite of a base Pack.

| Requirement | Conceptual obligation |
| --- | --- |
| Dependencies and version constraints | Declare requirements and record actual selected versions; surface unmet requirements |
| Extension / inheritance | Identify the base and added or specialised content without mutating it |
| Schema mappings | Preserve semantic correspondence, transformations, and any loss of meaning |
| Conflicting definitions | Surface incompatible meanings and retain their Pack origins |
| Conflicting rules | Make disagreements visible rather than silently treating them as equivalent |
| Precedence | Document which definition or rule is used and why; never infer authority solely from visibility or list order |
| Compatibility | Assess schemas, Core requirements, components, and capabilities for the composed configuration |
| Provenance | Trace outputs through contributing Pack versions, mappings, rules, and extensions to the original Evidence |
| Evaluation | Evaluate the composed configuration; individual Pack results do not verify the combination |

No final conflict-resolution algorithm or precedence hierarchy is defined. Unresolved conflicts must not disappear behind an apparently definitive recommendation. Compatibility of a composition does not establish its domain correctness. v0.3 further requires that composition quality be measured rather than assumed: more Packs can add no benefit, cause regressions, increase uncertainty or cost, or degrade model performance through unnecessary context and complexity. Evaluate both absolute performance and marginal changes relative to meaningful baselines, keeping quality and cost dimensions separate; there is no universal Intelligence Score.

### Running Composition Example

**EU Funding Base Pack + Germany Funding Pack + Energy Efficiency Pack + Private Funding Consultancy Pack**

The EU Funding Base Pack supplies common programme concepts, Evidence requirements, and extraction specifications. The Germany Funding Pack adds relevant German programme conditions and explicit mappings. The Energy Efficiency Pack adds relevant project concepts and domain checks. The Private Funding Consultancy Pack adds agency knowledge and a proprietary ranking extension, without modifying the Community Packs.

This sequence names the participating Packs; it does not establish precedence. Any disagreement about applicant categories, eligibility, or ranking inputs must retain its origin and be reviewed or explicitly resolved under a documented composition policy. Private consultancy preferences cannot silently replace official conditions.

A programme recommendation traces eligibility Claims to Fragments of specific programme Documents; mappings to their supplying Pack versions; energy-related checks to the relevant rules; and ranking to the private extension version, configuration, and input Claims. Private project facts retain separate Provenance. The ranking explains its role and assumptions without being presented as Evidence of approval. Proprietary internals need not be published, and any resulting review limitation is disclosed.

The analysis run records all four selected versions, mappings, applicable rules and documented precedence decisions, granted capabilities, actual AI model, and configuration. Its Evaluation checks the full combination, including ranking and preservation of the Evidence chain. Changing one member or the private algorithm changes the evaluated configuration.

**OPEN QUESTION:** What dependency, version-constraint, extension, and inheritance semantics will be formalised?

**OPEN QUESTION:** How are definition and rule conflicts detected, reviewed, and resolved, and how is precedence established?

**OPEN QUESTION:** Which schema mapping and compatibility guarantees are required for composition?

## Discovery Lifecycle

New concepts discovered during analysis must not silently modify a Pack. The following lifecycle is conceptual; exact status names remain subject to refinement.

```mermaid
flowchart TD
    D[Discovered] --> P[Proposed]
    P --> R[Reviewed]
    R --> A[Accepted]
    R --> X[Rejected]
    A --> F[Possible inclusion in a future Pack version]
```

Every proposal retains Evidence, Provenance, and its discovery context: contributing Pack versions, Source and Document references, relevant Fragments, configuration, and assumptions. Review decisions and their reasoning remain traceable, including rejection.

Acceptance means the proposed concept is suitable for the reviewed purpose. It does not automatically publish a version, change an existing schema, or establish that every individual Claim using the concept is correct. Accepting an individual Claim as correct is a separate decision from accepting a concept into a Pack. Possible inclusion requires an explicit version change with compatibility and Evaluation considerations.

For example, a consortium requirement discovered in a programme paragraph may become a reviewed proposal for a new condition type. Acceptance of that type does not confirm a particular applicant's consortium membership or prove that the requirement applies to all programmes.

**OPEN QUESTION:** Which target-specific statuses, reviewer qualification/authority details, and acceptance criteria govern Discovery proposals and later Pack inclusion? ADR-041 through ADR-044 establish common review/collaboration, scoped authority, and correction boundaries without assigning Finding states to Discovery or settling domain-specific acceptance.

## Versioning and Evaluation

“No intelligence without evaluation” means quality assertions need scoped, traceable Evaluation. Unevaluated Packs remain usable but are clearly `UNVERIFIED`; usability does not authorise capabilities that the host has not granted.

A Pack version can reference benchmarks, Evaluation Runs, Human / Expert Reviews, known failures, known limitations, and compatible configurations. Compatibility information identifies supported use; it is not itself verification. These references retain the versions and configurations actually assessed.

Verification of **Pack 2.1 + Model A + Configuration X** does not automatically verify **Pack 2.2**, **Pack 2.1 + Model B**, a fork, or a composed Pack configuration. Changes to executable extensions, dependencies, mappings, or prompts must be identifiable in the evaluated state. Individual Pack Evaluation may inform composition review but does not replace Evaluation of the combination.

Evaluation retains v0.1's distinct benchmark, expert review, Community Rating, and real-world outcome perspectives. Evaluation Boards can publish scoped verification statements without controlling publication. Final scoring thresholds remain undecided in Architecture v0.7.

The [Evaluation reference](evaluation-system.md) explains ADR-049/050's multi-level Evaluation and change/risk-based applicability assessment. Relevant changes to versions, models, prompts/configuration, extensions, dependencies/mappings, processing/retrieval behavior, compositions, or benchmark context require assessment of the earlier Evaluation's applicability. Testing coverage can be selective according to relevant change, risk, dependencies and regressions, without claiming untested behavior is verified. Historical results retain what was actually tested; quality assertions identify whether their supporting basis remains applicable, limited, requires reassessment, or is unavailable. Unchanged valid evidence may inform the new assessment, while each relevant composition retains its own Evaluation basis under ADR-006. Required testing and validity of earlier verification are separate questions.

**OPEN QUESTION:** Which detailed impact methods, coverage criteria, risk thresholds, schedules, and assessment algorithms determine appropriate re-evaluation? The conceptual reassessment responsibility is accepted; no universal certification or full-suite requirement for ordinary Analysis Runs is imposed.

**OPEN QUESTION:** Which task-specific coverage, metrics, calibration, and reporting representations apply to executable and composed configurations? ADR-049/050 require identifiable actual tested context, incomplete-test visibility, scoped reports and applicability assessment; detailed criteria remain open.

## Private Data and Voluntary Community Learning

User and organisation data remain private by default. Discoveries, corrections, Pack improvements, and error cases must not be automatically uploaded or contributed to the community. Private Packs and their algorithms do not acquire a publication obligation through use or Evaluation.

A possible contribution path is:

**Private discovery → human review → optional contribution → sanitisation / rights check → community proposal or Evaluation test case.**

Sharing is always explicit. Human review does not itself authorise sharing; choosing to contribute does not bypass sanitisation or rights checks. A contribution is not released until those checks are complete and the intended disclosure is explicitly authorised. The private record remains distinct from the contributed version.

For example, a consultant may find a missed exception while analysing a private project. After review, they may choose to contribute a suitable public-source example or a sanitised test case. Company data, consultancy logic, and private Evidence are not included automatically. If rights or privacy constraints cannot be satisfied, the case remains private.

**OPEN QUESTION:** How are explicit contribution authorisation, sanitisation review, and data-rights checks recorded and governed?

## v0.7 Runtime Contract and Non-destructive Outputs

[Analysis Runtime and Orchestration](analysis-runtime-and-orchestration.md) defines how Pack workflows participate in validated Plans and dependency-aware Steps/Attempts. Packs remain one primarily declarative model; the Runtime validates compatibility, dependencies, required AI capabilities, permissions, budgets, Control Policy, and safety separately from AI planning. Workflow specifications are not self-granted authority or a fixed platform pipeline.

Each Pack contribution retains identity/version and producing component/model/configuration, input, Evidence, and Run/Step/Attempt context. Outputs are append-only: another Pack may consume, reference, support, contradict, derive from, or interpret them, but may not destructively overwrite them. Consolidation and proprietary ranking create new attributable artifacts. Finding is a runtime analytical-output concept, not a replacement for Claim or Interpretation and not blanket permission for all Packs to persist Claims.

AI-selected Packs in Draft Plans must be explainable and editable by authorized humans. During a Run, additional internal Steps within the already selected Packs and accepted scope may proceed after dependency, permission, policy, resource, and required approval checks. Pack selection or broader work that materially changes the mandate is an extension proposal; authorized acceptance creates a new linked Run rather than an analytical Plan Revision inside the active Run. AI may change the path without silently enlarging the mandate. Explainable Draft choices may be human-simple, while Steps/components remain optionally inspectable. Autonomy is configurable; Supervised Mode is recommended, without making a public, private, General Intelligence, or AI-generated Pack inherently trusted. Future selection/conflict-resolution algorithms remain OPEN QUESTION and composition quality still needs independent Evaluation.

Execution failure or skipped work is visible without removing successful output from other Packs. Retry adds an Attempt to the same Step/Run; Rerun creates a new Run. Review adds independent Assessments and policy-scoped Resolutions without changing Pack output, publication status, permission grants, or global truth.

Pack and component specifications supply semantic dependency/output requirements under [ADR-030](decisions/0030-dependency-and-output-contracts.md). AI may propose task-specific additions; the Runtime integrates and validates the effective contract under mandate, policies, permissions/restrictions, compatibility, resources, and required quality/output constraints. A Pack cannot waive binding requirements or grant authority through a contract. The [Runtime reference](analysis-runtime-and-orchestration.md#dependency-and-output-contracts) defines required, optional, conditional, partial, and invalid-input distinctions and downstream consumption conditions across modalities.

Partial-input adaptations follow [ADR-031](decisions/0031-adaptive-partial-input-execution.md); outputs preserve [ADR-033's structured uncertainty minimum](decisions/0033-structured-uncertainty-and-domain-extensions.md) and appropriate domain extensions. Technical success is not complete coverage or verified knowledge. Changed contributing Pack/component or upstream context is assessed for reuse and authorized recalculation under ADR-034 without mutating any Pack's earlier artifacts. Detailed format, interface, composition/conflict resolution, compatibility methods, and policy precedence remain open.

## v0.8 Retrieval, Combination, and External Processing

Packs may express retrieval requirements or request composable permitted strategies under [ADR-037](decisions/0037-composable-retrieval-capabilities.md). [Retrieval and Information Access](retrieval-and-information-access.md) supplies selected information with original/derived distinctions, source context, Provenance, and coverage limitations; it grants no access authority and creates no Claim, Finding, or Interpretation merely by selection. Requirements and results remain subject to ADR-030 contracts and ADR-032/033 completeness/uncertainty distinctions. A Pack cannot turn incomplete search or inaccessible information into a definitive absence conclusion.

Combining public/private information or outputs from multiple Packs requires authorization for the actual combined purpose and processing context under ADR-036. Binding contributing restrictions continue into derived outputs and indirect inferences, downstream consumption, sharing, export, and reuse. Pack composition or individually accessible inputs cannot make private information publishable. Historical reuse must satisfy current authorization; restriction changes can invalidate reuse or disclosure without retroactively changing the producing Pack's analytical result.

Local and external AI processing remain possible. [ADR-039](decisions/0039-controlled-external-ai-processing.md) makes external invocation a separately authorized information-use and disclosure boundary covering sources, derived content, prompts, embeddings, Claims, context, metadata, and results. A model request or read grant cannot authorize transmission or external actions. Compatible model/provider choice must satisfy the accepted mandate, required capabilities, restrictions, and permitted destination; blocked external processing may permit an authorized local alternative or qualified partial work under Runtime contracts. Material analytical changes create new linked Runs. Minimization or privacy transformations do not automatically authorize transfer; actual provider/configuration, authorization, and disclosure context remain traceable under applicable privacy restrictions.

## v0.9 Review, Release, and Action Requirements

Packs may declare additional object-specific review requirements under [Human Review and Collaboration](human-review-and-collaboration.md), but cannot grant reviewer eligibility, Resolution, release, or action authority or weaken Host restrictions. The common framework covers Pack proposals/improvements alongside knowledge and analytical targets without requiring them all to become Findings or adopting Finding-specific states universally. Independent human reviews preserve disagreement and reconsideration; review completion does not itself verify a Pack or composed configuration. Target-specific criteria, qualification models, and Discovery inclusion states remain open.

[Outputs and External Actions](outputs-and-external-actions.md) applies ADR-045 through ADR-048 to deliverables prepared by Pack workflows. Draft/version preparation, human review, authorization to release a specific artifact/version for a recipient/purpose, and external sending/submission are separate concerns. Actual outputs retain source analysis, Pack/component/version, Evidence, uncertainty, coverage limits, and restrictions; release does not turn content into Core truth or grant disclosure rights beyond the approved context. Changed release content needs attributable subsequent versions/corrective artifacts, subject to retention/deletion requirements.

Pack action requests and model tool-use requests remain proposals until permitted under current Host grants, scope, destination, disclosure rights, policy, resources, and applicable approval. Bounded automated actions can operate in the existing autonomy modes; external AI permission grants no external-action authority. Action attempts retain known responses/effects and uncertainty; timeouts do not justify blind repeat execution or establish failure. Review corrections alone require no Run, but materially renewed analysis follows ADR-024 with valid reuse under ADR-027/029/034.

## v0.10 Local Availability, Adoption, and Controlled Updates

[Community Registry and Exchange](community-registry.md) defines local-first optional discovery/exchange under ADR-052 through ADR-054. Local Pack/Evaluation references preserve identity, version, origin and Provenance; public or connected discovery does not imply local adoption. Publication, adoption/installation, compatibility validation, activation, and actual execution have distinct responsibilities. Provenance/integrity is not analytical correctness; Evaluation, popularity, Board statements, moderation and commercial visibility grant no execution rights. `UNVERIFIED` Packs remain discoverable and usable where Host policy permits, with no mandatory Board publication gatekeeper. Private Packs/data/discoveries/activity and Evaluation inputs are not automatically synchronized or contributed; explicit authorized contribution retains review, sanitization and rights checks. Public and private Packs retain one conceptual model.

[Operations and Diagnostics](operations-and-diagnostics.md) supports locally available authorized Packs, models, data and capabilities without mandatory central connectivity or telemetry. Work requiring unavailable remote resources exposes its limitations. Current Host grants, contracts, restrictions and resources still govern local execution. Adoption, updates or component substitution cannot silently alter a started Run's mandate or analytical meaning, or transfer quality assertions. Material analytical changes create new linked Runs; compatible permitted reuse and actual versions remain attributable. Artifact formats, integrity/compatibility/activation mechanisms, isolation, update procedures and dependency-resolution algorithms remain OPEN QUESTIONS.

## Future Business and Licensing Decisions

The Pack model remains technically capable of supporting open Community Packs and private proprietary Packs. Public Community Packs remain intended to be freely usable under v0.1. This revision introduces no commercial paywalls or licensing restrictions and does not select a business model.

**OPEN QUESTION:** Future business and licensing decisions include paid features, possible Enterprise editions, commercial licensing terms, AGPL versus another licence, SaaS pricing, private Registry pricing, and support pricing. None is decided in Architecture v0.7.

## Review Against Architecture v0.1

| Review category | Result |
| --- | --- |
| Preserved principles | Evidence First; unchanged Raw Sources; separation of Sources, extracted knowledge, and Interpretation; domain-neutral Core; interchangeable AI; Schema-guided Discovery; versioning and forks; competing Packs; Evaluation alongside Packs; `UNVERIFIED` publication; plural Evaluation Boards without a publication monopoly; privacy and free use of public Community Packs |
| Refined concepts | Pack identity versus version and configuration; Core/Pack responsibilities; provider-independent AI requirements; scoped Evaluation and verification; composition and cross-Pack Provenance; Discovery review versus Claim correctness; voluntary community learning |
| New architectural decisions | Primarily declarative Packs with optional executable extensions; programming-free domain authoring as a model requirement; first-class private proprietary algorithms; identical trust treatment of AI-generated and human-written code; declared capabilities separated from host/admin grants; trust independent of visibility; private-by-default data and explicit contribution |
| Remaining open questions | Pack and authoring formats; declarative expressiveness; extension contracts; permission enforcement, isolation, and sandboxing; trust descriptors; AI compatibility; composition semantics and conflict resolution; Discovery statuses; detailed Evaluation coverage/impact methods and thresholds; contribution-governance mechanisms; future business/licensing decisions |
| Technology, licensing, and business-model review | No implementation technology, licence selection, product tier, pricing, or business model is selected. Pack characteristics are descriptive, not commercial editions. No application code or Pack Builder UI is introduced. |

The new decisions above are conceptual constraints requested for v0.2. They extend v0.1 rather than replacing its principles. This review does not turn any `OPEN QUESTION` into an implementation assumption.

## v0.3 General Analysis, Knowledge Outputs, and Pack Evolution

The General Intelligence Pack is a default Pack under the same model, separate from the Core and not a new Pack class; it confers no epistemic authority on the Core. “Default” means a generally available baseline Pack for domain-independent analysis. It does not imply automatic activation for every analysis, mandatory participation in every composition, privileged trust, or authority over specialised Packs. Future Pack selection may assess whether it is useful for a particular task; not every analysis must run it. The exact activation and selection policy remains an **OPEN QUESTION**. It provides domain-independent analysis; specialised Packs can produce alternative Interpretations from the same Claims and Evidence. Each retains its version, actual model/configuration, reasoning, Evaluation scope, and Provenance. Neither overwrites competing Claims or Interpretations. Relationships remain Claim-grounded projections, and Events remain described or supported by Claims and Evidence; multiple Claims may support, contradict, constrain, or temporally qualify them. Entity references can be used during Claim proposal. These dependencies do not prescribe a pipeline or physical storage representation.

Recurring Discovery can motivate a proposed domain model or Pack draft, followed by Human / Expert Review, Evaluation, and possible publication. AI generation does not approve, verify, install, publish, or grant permissions. The v0.2 private-by-default and explicit-contribution rules remain unchanged.

The [Knowledge Architecture](knowledge-architecture.md) analyses alternatives for Claim creation by Packs, semantic duplication, and specialised refinement. All remain **OPEN QUESTION**: extraction responsibilities might apply to all Packs, to extraction-oriented Packs, or to explicit workflow components. No example workflow or requested capability grants universal authority to create factual Claims.

Future Pack selection may consider task relevance, compatibility, Evaluation Evidence, regressions, costs, and limitations rather than run all available Packs. Selection and composition algorithms remain **OPEN QUESTION**; a recommendation does not verify an untested combination or grant permissions.

## Accepted Target Architecture Extension

[ADR-065](decisions/0065-engine-and-intelligence-pack-boundary.md) keeps this model as the basis and makes the engine boundary explicit: mandatory declarations, optional executable domain algorithms, access only through engine interfaces, engine-recorded Provenance, Host-chosen execution (an SDK is not a sandbox), composition evaluation and a new linked Run for an added Pack. Domain web applications are an interface plus a preset, versioned and evaluated Pack combination. Isolation technology, Pack format and SDK remain OPEN QUESTIONS.
