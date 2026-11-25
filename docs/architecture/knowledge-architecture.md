# Knowledge Architecture – Architecture v0.10

> **Konzeptdokument der Architekturrevisionen v0.1–v0.10, kein Umsetzungsstand.** Was davon heute gilt,
> steht in der Tabelle [Geltungsstatus heute](decisions/README.md#geltungsstatus-heute-stand-25112026); was
> gebaut ist und als Nächstes kommt, in [docs/plan.md](../plan.md). Begriffe von heute: [CONTEXT.md](../../CONTEXT.md).

## Scope and Foundations

Architecture v0.3 extends the v0.1 [Core Concepts](core-concepts.md) and v0.2 [Intelligence Pack Model](intelligence-pack-model.md). It defines what knowledge means, how knowledge objects relate, and how analysis remains traceable. Architecture v0.4 clarifies heterogeneous captured originals and location chains; Architecture v0.5 established the execution/review boundary; v0.6 clarifies immutable analytical mandates and human-simple/internal-precise execution below. These extensions retain the v0.3 epistemic decisions and historical review. This document does not prescribe physical persistence, retrieval, algorithms, or deployment.

Architecture v0.7 extends this model with the [structured uncertainty and domain-extension decision](decisions/0033-structured-uncertainty-and-domain-extensions.md) and the contract, partial-input, completeness, and recalculation responsibilities in the [Runtime reference](analysis-runtime-and-orchestration.md). These additions do not change Claim/Evidence meaning, identity-review authority, or the Core's epistemic boundary.

The Core manages evidence-backed knowledge objects and their history; it does not establish a single authoritative truth. Claims, Evidence, Entity references, review decisions, and competing Interpretations remain distinguishable. A consolidated or “current” knowledge state is an Interpretation with a stated scope and method, not a global mutable truth record.

Evidence First, unchanged Raw Sources, domain neutrality, interchangeable AI, one conceptual Pack model, host-controlled permissions, scoped Evaluation, and private-by-default data remain in force. The examples below are hypothetical.

## Claim and Evidence as the Epistemic Foundation

A **Claim** represents an assertion. **Evidence** links an assertion to a concrete source location and describes whether that location supports, contradicts, qualifies, or otherwise provides context for the Claim. An Evidence link is not an automatic verdict that the Claim is true.

“The Source says X” records an attributed assertion. “Open Intelligence concludes X” is an Interpretation that retains the Claims, Evidence, reasoning, rules, assumptions, and producing context behind the conclusion. The system must not silently convert the former into the latter.

```mermaid
flowchart TD
    S[Source: information origin / Provenance context] --> D[Captured original / original location context]
    D --> F[Fragment or addressable original location]
    F --> E[Evidence]
    E --> C[Claim]
    C --> A[Entity reference A]
    C --> B[Entity reference B]
    C --> R[Relationship projection]
    C --> V[Event representation]
    A --> R
    B --> R
    A --> V
    B --> V
    R --> I[Interpretation]
    V --> I
    C --> I
    E --> I
```

The conceptual dependency is Source → captured original / original location context → Fragment or addressable location → Evidence → Claim → Entity references → Relationship / Event representations or projections → Interpretation. This is a conceptual dependency view, not a required processing sequence or storage structure. Entity references may already be used during Claim proposal. A Claim may have a value rather than a second Entity reference. Source denotes information origin/Provenance context, while captured original denotes the concrete content/version observed or acquired from it. Evidence connects Claims to addressable locations in that captured content; a Source URL alone is insufficient. Source → captured Document version → Fragment → Evidence → Claim is the document-oriented special case. Non-document locations may use record/field context, an image region, an audio/video interval, a compound-resource part, or other future addressable contexts. The Document chains in earlier architectural decisions describe the document-oriented case; they do not require every captured original to be a Document. Proposals without adequate Evidence remain identifiable as such and must not be presented as fully supported knowledge.

Contradictory Claims may coexist. An additional Claim, new Evidence, correction, or review adds traceable history rather than deleting or overwriting a competing assertion. Supersession and source priority are contextual analytical judgements that must remain visible. Historical results retain their original inputs even when later information changes an Interpretation.

**OPEN QUESTION:** How are captured originals and their addressable original-location contexts represented across document and non-document content? Captured original is a conceptual role, not a mandatory persisted CapturedOriginal Core object; no universal locator schema is defined.

**OPEN QUESTION:** What formal Claim and Evidence structures represent attribution, qualifiers, negation, modality, and semantic equivalence without losing source context?

## Relationships and Graph Projections

A **Relationship** is conceptually a typed graph view or projection grounded in one or more Claims, not an unexplained fact. For example, the Claim “Person A beneficial_owner_of Company B” may yield the representation **Person A ── beneficial_owner_of ──> Company B**.

The representation must retain the chain:

**Relationship → Claim(s) → Evidence → Fragment or addressable location → captured original / original location context → Source.**

Multiple Claims can support, contradict, qualify, or temporally constrain a Relationship. A projection must disclose which Claims it includes, which identity decisions and temporal constraints it uses, and any unresolved conflicts. A policy that selects one view over another belongs to an identifiable Interpretation; it does not erase excluded or conflicting Claims.

Entity Resolution can affect which Entity references a graph view connects. A revised identity decision can produce a revised projection without altering the original assertions or historical view. Graph traversal results and network conclusions likewise require their input view and producing context; an edge alone is insufficient Evidence for a conclusion.

No graph database, graph technology, or final projection algorithm is selected.

**OPEN QUESTION:** How are projection identity, Claim membership, temporal constraints, and conflicting edge views represented and compared?

## Events

An **Event** represents an occurrence with participating Entities, roles, temporal information, and supporting or conflicting Claims. Claims may describe that an Event occurred, who participated, when it happened, and how it affected a Relationship. Evidence retains the source locations for those assertions. Multiple Claims may support, contradict, constrain, or temporally qualify an Event representation, just as they can a Relationship projection.

An appointment Event might support a managing-director Relationship over a claimed period. A later departure Event might constrain that period. Conflicting appointment dates or participants remain visible; an Event representation is not proof that all its details are settled. Interpretations can differ about whether two reports describe the same Event.

Events can support historical network analysis without forcing a particular storage representation or requiring every Relationship to arise from an Event.

**OPEN QUESTION:** How are Event identity, participation, uncertain dates, and Claim-supported changes to Relationships formalised?

## Entity Resolution

An **Entity** is a referenceable object, not a guarantee that every source mention has been correctly identified. John Smith, J. Smith, and John M. Smith may refer to the same person or to different people. Their appearance in multiple Documents does not require automatic merging.

The conceptual resolution lifecycle is:

**Candidate identities → resolution proposal → Evidence / matching signals → confidence / uncertainty → review → accepted or rejected resolution.**

A proposal retains the original mentions or Entity references, the matching signals, relevant Evidence, producing Pack/component and configuration, assumptions, and review history. Signals such as a matching name or address must be distinguished from direct source support for identity. Confidence is not automatic acceptance.

An accepted resolution is a traceable identity decision within its reviewed context. Later Evidence can cause reconsideration. Merges and splits must be reviewable and reversible: original Claims, Evidence, source references, and historical analysis results are preserved, and earlier runs still identify the resolution state used.

Acceptance of identity does not confirm every Claim about that Entity, nor does rejection discard the source mentions. Reversal changes later analytical views while retaining the earlier decision and its rationale.

**OPEN QUESTION:** How are candidate identities, accepted resolution scope, reversible merge/split operations, and dependent view revisions represented?

**OPEN QUESTION:** Which matching methods and review criteria apply to Entity Resolution? No resolution algorithm is selected in v0.3.

## Temporal Knowledge

Time is a first-class concern. At least four distinct temporal meanings must remain identifiable when available:

| Temporal meaning | Question it answers | Example |
| --- | --- | --- |
| Claimed real-world validity | When is the assertion claimed to apply? | Müller was managing director from 2018 to 2021 |
| Source statement / publication time | When did the Source state or publish it? | A report published in 2022 describes that period |
| Capture / observation time | When did Open Intelligence capture or observe the information? | The report was imported in 2026 |
| Analysis / Interpretation time | When was an analytical result produced? | A comparison was produced after the 2026 import |

Unknown, approximate, disputed, or inferred dates must remain distinguishable from stated dates. Capture time must not be substituted for claimed real-world validity. Source publication time must not be treated as proof that information was available to a particular analyst then.

Historical analysis should eventually support questions such as: Who was director at a particular point in time? Which Relationships existed when an Event occurred? What information was available to an analyst at a particular time? Answers identify the relevant knowledge availability, access scope, Claim versions, identity decisions, projection rules, and Interpretation context. Later-discovered Evidence must not silently appear in a reconstruction of what was known earlier.

This is a logical temporal requirement, not a prescribed temporal database model.

**OPEN QUESTION:** How are temporal precision, intervals, uncertainty, retrospective corrections, and historical knowledge availability expressed?

## Uncertainty

Uncertainty is multidimensional and must be visible and traceable where applicable.

| Dimension | Meaning |
| --- | --- |
| Extraction confidence | Uncertainty about whether the Source content was correctly extracted |
| Entity Resolution confidence | Uncertainty about whether mentions or references identify the same Entity |
| Source reliability | Contextual assessment of the Source, with its assessing method and scope |
| Source certainty / modality | Whether the Source asserts, suspects, estimates, denies, or qualifies something |
| Evidence quality | How directly and adequately a Claim is supported, including source-location and contextual quality |
| Domain uncertainty | Unresolved domain meaning, applicability, exceptions, or missing expertise |
| Interpretation confidence | Uncertainty about the analytical conclusion given its inputs and method |

These dimensions need not share a representation and are not combined by a universal mathematical formula. Source reliability is an attributed assessment, not a Core-assigned global truth rank. A confident extraction of an uncertain source assertion does not make the assertion certain. High model confidence does not repair missing Evidence or an unresolved identity.

[ADR-033](decisions/0033-structured-uncertainty-and-domain-extensions.md) establishes the common semantic minimum for analytical results: identifiable supporting/contradictory Evidence, known missing/incomplete information, assumptions, methodological and Source/processing limitations, relevant alternative hypotheses, and attribution/Provenance. Unknown or unavailable context is not fabricated. Domain-specific extensions preserve this minimum and identify their method and limits; quantitative uncertainty requires a defensible basis rather than an invented calibrated probability. This extends the dimensions above without replacing them or introducing a mandatory confidence percentage.

**OPEN QUESTION:** How are uncertainty dimensions and extensions represented, reviewed, calibrated where appropriate, and compared without implying that unlike assessments are interchangeable? The common semantic minimum is accepted; final schemas and domain-specific methods remain undecided.

## Default General Intelligence Pack

The **General Intelligence Pack** is the default Pack for domain-independent analytical capabilities. It remains an Intelligence Pack separate from the Core, confers no epistemic authority on the Core, and is governed by the same identity, versioning, permissions, AI capability, privacy, and Evaluation requirements as other Packs. “Default” does not imply inherent trust, verification, or unrestricted execution. “Default” means a generally available baseline Pack for domain-independent analysis. It does not imply automatic activation for every analysis, mandatory participation in every composition, privileged trust, or authority over specialised Packs. Future Pack selection may assess whether it is useful for a particular task; not every analysis must run it. The exact activation and selection policy remains an **OPEN QUESTION**.

Its capabilities include general Entity recognition, general Claim extraction, Relationship and Event discovery, temporal information extraction, contradiction detection, general Entity Resolution proposals, source comparison, general knowledge consolidation, and Discovery of recurring structures and concepts.

The Pack may use AI extensively. Its outputs remain Claims, proposals, or Interpretations with Provenance and visible Evaluation status. General consolidation is an Interpretation, not authoritative Core truth. The exact assignment of Claim creation responsibilities across Packs remains open below; listing extraction as a capability does not settle which Packs may write which Claims.

The General Intelligence Pack can identify a possible ownership Relationship, funding condition, or legal role while indicating that specialised analysis may provide a more precise Interpretation. It must not present domain-specific conclusions as established truth when the required expertise is missing.

**OPEN QUESTION:** What initial scope, Evaluation coverage, and default activation policy apply to the General Intelligence Pack without making it mandatory or privileged?

## Specialised and Competing Interpretations

Specialised Packs may produce more precise, alternative, or competing Interpretations using the same underlying Claims and Evidence. Neither a general nor a specialised result automatically overrides another.

Hypothetical example:

- **General Intelligence Pack:** “Schmidt appears to be the current CEO.”
- **German Corporate Registry Intelligence Pack:** “Müller remains the legally registered managing director; Schmidt is described operationally as CEO.”

The distinction between operational and legally registered roles is part of the specialised Interpretation, not a Core declaration that one assertion is universally true. Both results retain their Pack version, input Claims and Evidence, temporal scope, rules, assumptions, actual model/version/configuration, review history, and Evaluation status. Comparing them can reveal a difference in role meaning rather than a direct contradiction; that comparison is itself traceable analysis.

**OPEN QUESTION:** What common comparison contract exposes differences in inputs, temporal scope, identity decisions, rules, uncertainty, and conclusions across Interpretations?

## Discovery and AI-Generated Pack Drafts

The General Intelligence Pack and other analysis components may discover recurring domain structures. Repeated analysis of funding Documents might suggest `FundingProgramme`, `Applicant`, `Project`, `EligibleCost`, `funding_rate`, `deadline`, and `eligible_region`.

AI may propose a new Pack or Pack improvement using such discoveries:

**General analysis → recurring Discovery → proposed domain model / Pack → draft → Human / Expert Review → Evaluation → possible publication.**

This extends the v0.2 Discovery lifecycle. Every proposal retains Evidence, Provenance, discovery context, and review history. Generation does not approve, verify, publish, install, or grant permissions. Acceptance of a concept is distinct from confirming an individual Claim. Review and Evaluation do not themselves trigger publication or installation.

AI-generated Packs are drafts and use the same model and trust treatment as human-authored Packs. Private discoveries, user data, organisational knowledge, and error cases must not automatically become community contributions. Any contribution requires explicit authorisation, sanitisation, and rights checks under v0.2.

**OPEN QUESTION:** How are recurring discoveries assessed for Pack proposals, and how are review and Evaluation requirements for generated drafts specified?

## Composition Quality and Future Pack Selection

**More Packs do not automatically mean better Intelligence.** Composition may improve quality, have no measurable benefit, improve one dimension while degrading another, introduce contradictions, increase false positives or false negatives, increase uncertainty, increase runtime or AI cost, or degrade model performance through unnecessary context or complexity.

A composed configuration therefore needs its own Evaluation, covering both absolute performance and marginal change against meaningful baselines. Consider **EU Funding Pack** versus **EU Funding Pack + Energy Efficiency Pack**. Evaluation should be able to show improved eligibility decisions with higher runtime, no measurable benefit, or a regression. A composition may help one task and harm another.

Keep dimensions separate where appropriate: extraction accuracy, Evidence accuracy, Entity Resolution quality, decision quality, false positives, false negatives, correct handling of unknowns, runtime, and computational or AI cost. There is no universal Intelligence Score. Results apply only to the tested Pack versions, actual model/version/configuration, benchmark version, and task scope. Comparisons disclose input and execution differences, uncertainty, omissions, and limitations.

A future selection or composition mechanism may recommend tested combinations based on task relevance, compatibility, Evaluation Evidence, known regressions, costs, and limitations. For “Assess funding opportunities for an energy-efficient production facility in Germany”, candidates might include General Intelligence, EU Funding, German Funding, Energy Efficiency, and Industrial Manufacturing. The system must not assume that all candidates should run. A recommendation does not grant capabilities or transfer verification to an untested configuration.

**OPEN QUESTION:** Which baselines, comparison protocols, and task-specific criteria make marginal quality changes meaningful? No universal scoring formula or final thresholds are defined.

**OPEN QUESTION:** How might future Pack selection use Evaluation Evidence and constraints? The selection algorithm and implementation remain undecided.

## Claim Creation by Packs: Alternatives and Trade-offs

v0.3 does not decide whether all Packs may create Claims or whether extraction-oriented and interpretation-oriented responsibilities should differ. The examples describe conceptual capabilities and possible outputs, not a final authorisation or producer-role policy. v0.2's illustrative write-derived-Claims capability remains subject to host grants and does not settle this question.

| Alternative | Benefits | Trade-offs and questions |
| --- | --- | --- |
| Any Pack can propose Claims within its granted capabilities | Independent extraction and specialised refinements are flexible; disagreement remains expressible | More overlapping Claims; requires clear attribution and separation of source assertions from derived conclusions |
| Extraction-oriented Packs create Claims; analysis-oriented Packs consume them and produce Interpretations | Clearer division between extraction and reasoning; easier producer-role expectations | Specialised analysis may need fresh extraction or a refinement path; rigid roles may limit useful workflows |
| Explicit workflow/component responsibilities rather than a fixed Pack role | A single Pack can separate extraction, refinement, and Interpretation steps | Requires a reviewable output contract and boundary enforcement; responsibilities may be harder to compare |

Multiple Packs might independently extract different Claims from the same Fragment. The model must preserve their distinct producer context if that is permitted. Semantically equivalent Claims could be grouped or linked for analysis while retaining every producing run and Evidence link; destructive deduplication would violate Provenance. Semantic equivalence must not be inferred from matching text alone when modality, context, or time differs.

A specialised Pack might propose a more precise Claim linked to a General Intelligence Pack result without overwriting it, or express the refinement as an Interpretation. A calculated or inferred result may be represented as a derived assertion with explicit reasoning or remain an Interpretation. The boundary between these options must not turn an inference into an apparently source-stated fact.

Whichever policy is chosen, the producing Pack/version, model/version/configuration, component, input objects, Evidence, transformations, assumptions, and review context remain visible. Semantic classification and granted write permission are separate concerns.

**OPEN QUESTION:** Which Packs or components may create Claims, and under what extraction, derivation, refinement, and review responsibilities?

**OPEN QUESTION:** How are equivalent or overlapping Claims recognised and linked without destroying Provenance or concealing disagreements?

**OPEN QUESTION:** When should a derived result be a Claim versus an Interpretation, and how should specialised refinement of a general Claim be represented?

## Human Review

Human Review is first-class. Humans may review extracted Claims, Evidence links, Entity Resolution proposals, contradiction handling, temporal Interpretation, Discovery proposals, Pack-generated Interpretations, and proposed Pack improvements.

Review decisions retain reviewer identity or accountable review context, target and version, inputs considered, rationale, scope, timing, and subsequent revisions. Human confirmation does not rewrite captured original content, remove competing Claims, establish global Core truth, or automatically publish private information. Disagreement and reconsideration remain part of history.

[Human Review and Collaboration](human-review-and-collaboration.md) and ADR-041 through ADR-044 define common review responsibilities, independent contributions, scoped authority/escalation, and correction/Run boundaries. Object-specific semantics remain distinct: Claim/Evidence review, identity review, temporal Interpretation, and Pack improvement need not use Finding Assessment or Resolution states. For Findings, ADR-021/022 retain their established decisions and authority. Disagreement, unresolved authority conflicts, and insufficient approval are distinguishable; no majority or latest contribution automatically establishes truth or replaces another reviewer's judgement.

Review-only correction creates attributable review or knowledge-history changes without automatically starting analysis. If renewed analysis uses a materially corrected identity decision or other relevant input, it creates a new linked Run under ADR-024; dependent results may become stale for that consuming context under ADR-029/034 while valid compatible work remains reusable. Review does not itself authorize recalculation or silently alter in-flight/executed analytical work. Review of an individual artifact does not automatically verify a Pack or composed configuration; Evaluation retains its distinct scope.

**OPEN QUESTION:** Which target-specific review states, qualification/eligibility models, domain-specific review authority and validation criteria, detailed disagreement/escalation mechanisms, and concurrent-change algorithms are appropriate? The common framework and authority boundaries are accepted, not a universal target vocabulary or final review procedure. Claim creation authority remains open.

## Running Examples

### EU Funding

1. General Intelligence Pack specifications guide analysis of specific programme Documents for conditions, dates, and applicant categories. The Knowledge Extraction component proposes Claims and Evidence links according to active specifications, the execution contract, and host policy. Producer and Evaluation context remain visible; this example does not settle persistent Claim-writing responsibilities.
2. A specialised EU Funding Pack interprets eligibility against private company and project information. Exceptions, unknown facts, and contrary Claims remain visible rather than being reduced to a confident recommendation.
3. Germany Funding and Energy Efficiency Packs may add national applicability and project-specific analysis using explicit mappings and versioned rules. Competing Interpretations are retained; composition does not automatically improve quality.
4. Evaluation compares the relevant configured baseline with the full composition, showing eligibility performance, false positives/negatives, handling of unknowns, and runtime/cost separately.
5. Repeated conditions may motivate a reviewed Pack draft. Neither the draft nor private project details are automatically contributed or published. Later application drafts and external actions retain the v0.2 authority boundaries.

### Investigative / Corporate Network Analysis

1. Multiple Sources report persons, companies, addresses, ownership, directorships, and Events. Specific Document versions and Fragments support Claims; a shared address is a signal, not proof of shared identity or ownership.
2. John Smith, J. Smith, and John M. Smith become an Entity Resolution proposal with Evidence, matching signals, uncertainty, and review. Acceptance or rejection retains all original source references; later Evidence can lead to a reversible split.
3. Ownership and directorship projections reference their supporting and conflicting Claims. Appointment and departure Events constrain possible periods without erasing inconsistent dates.
4. “Müller was managing director from 2018 to 2021” is distinguished from its publication and discovery in 2026. A historical network view identifies both its claimed validity period and the information available at the time of analysis.
5. General and corporate-registry Packs can produce the different Müller/Schmidt Interpretations above. Comparison exposes role semantics, Evidence, temporal assumptions, identity decisions, and Evaluation scope, without appointing the Core as arbiter of truth.

## v0.6 Execution and Review Boundary

[Analysis Runtime and Orchestration](analysis-runtime-and-orchestration.md) adds execution and human-control concepts without changing the epistemic model. Its dependency-aware Execution Graph is not the Source-to-Evidence conceptual chain as a fixed pipeline. Plans and Runs identify captured originals or knowledge inputs, Pack/component versions, policy, and resource limits. A started Run has one immutable analytical mandate; material changes to relevant inputs, selected Packs, scope/parameters, or downstream human analytical decisions create a new linked Run. Within-mandate exploration and valid internal reuse preserve actual input, identity/temporal, producer, and consuming-Run context; the truth-neutral Core and general/specialised Pack distinction remain unchanged.

A Finding is an immutable attributable analytical output, potentially referencing Claims, Evidence, an Interpretation, or a proposal. It does not replace these terms or introduce a mandatory extra epistemic stage. Pack outputs and competing Interpretations remain non-destructive. Which components may persist Claims and when a derived result becomes Claim versus Interpretation remain OPEN QUESTION.

Human judgement about Findings uses separate append-only Assessments and explicitly governed Resolutions. Resolution is authoritative only within organizational/workflow policy and scope, not global Core truth. Disagreement and later supersession remain visible, as do independent Assessment histories. The Finding review model remains accepted within its established scope; ADR-041 through ADR-044 extend common review and collaboration responsibilities to other targets while their detailed criteria, vocabularies, and domain-specific authority remain open. No source content, original Claim, Evidence, or historical analysis is rewritten by review.

### v0.7 Contract and Recalculation Extensions

The [Runtime reference](analysis-runtime-and-orchestration.md#dependency-and-output-contracts) explains validated semantic input/output contracts and authorized partial-input handling. Missing evidence is not automatically evidence of absence. Ambiguous identity can support separately attributable hypothetical views when contracts permit, without accepting an identity merge or forcing a single Interpretation. A downstream consumer requiring resolved identity cannot silently treat such a hypothesis as accepted identity. Execution, required-work fulfillment, coverage, support/uncertainty, and human acceptance remain distinct under ADR-032.

[ADR-034](decisions/0034-dependency-aware-recalculation-control.md) extends ADR-029: changed Source/input or Entity Resolution context can affect dependent projections and Interpretations while unrelated work remains reusable. Impact assessment is distinct from authority to recompute. Material analytical changes require a new linked Run, and recomputation produces new outputs without rewriting earlier Claims, Evidence, identity states, Interpretations, or review history. A historical output can be stale for a later consuming context without being superseded, deleted, or a failed execution. Detailed dependency representation and recalculation mechanisms remain open.

### v0.8 Retrieval and Restricted Knowledge Use

[Retrieval and Information Access](retrieval-and-information-access.md) may expose permitted Claims, Evidence, Entity/Relationship/Event context, projections, Findings, Interpretations, and historical outputs alongside captured originals or derived representations. Composable access strategies select relevant material; they neither certify truth nor confer Claim-writing authority. Original/derived distinctions, identity and temporal context, source lineage, uncertainty, and consumer-contract limitations must survive selection and downstream use. No matching result cannot establish a definitive negative Relationship conclusion when relevant information was not examined or coverage is insufficient.

The shared authority boundary is [Security, Privacy, and Access](security-privacy-and-access.md). Accessible knowledge is not automatically authorized for combined analysis, external AI processing, disclosure, publication, retention, or reuse. Purpose-bound combinations preserve binding contributing restrictions, including risks that a projection or inferred result indirectly reveals private information. Conflicts cannot be silently resolved through a permissive assumption. Evidence locations, graph memberships, source identities, scores, and other metadata are themselves subject to disclosure restrictions; a limited consumer receives meaningful limitations only to the extent permitted.

Revocation or changed restrictions can affect source content, extracted knowledge, projections, Interpretations, and downstream reuse through relevant dependencies, without assuming identical restrictions on every artifact. [ADR-040](decisions/0040-revocation-and-derived-information-lifecycle.md) distinguishes historical analytical integrity from future accessibility and physical retention. Restrictions can suppress disclosure, invalidate reuse, require withdrawal, or require deletion where applicable; they do not silently change the earlier analytical conclusion or make a completed Run retroactively fail. Analytical validity/currentness remains assessed under ADR-029/034. New analytical execution using materially changed inputs follows ADR-024; technical revocation, deletion, and retention mechanisms remain open.

## v0.10 Evaluation References and Knowledge Exchange

[Evaluation](evaluation-system.md) can assess extraction, identity/temporal handling, retrieval, Pack/composition behavior and complete workflows at their actual tested scope. References retain author/review authority, Evidence, assumptions, task/version/scope and method. Justified conflicting references or Board judgements can coexist; a comparison still identifies the particular reference basis/procedure used, and different bases cannot appear directly comparable without context. Scoped review/Resolution may govern a particular reference dispute without establishing universal Core truth. Changed references, configurations or benchmark context do not rewrite earlier reports or automatically transfer verification; change/risk-based applicability assessment remains distinct from testing coverage.

[Community Registry and Exchange](community-registry.md) preserves origin/version context for optional exchange of Pack, benchmark, Evaluation and community information. Registry publication, popularity or moderation is neither a knowledge-truth verdict nor execution authority. Private knowledge, Evidence, discoveries and corrected examples require explicit authorized disclosure, relevant review, sanitization and rights checks before contribution. [Operations and Diagnostics](operations-and-diagnostics.md) applies current restrictions to diagnostic/recovery context as well as derived knowledge; operational failure or restart does not rewrite completed analytical results, turn missing context into negative Evidence, or erase uncertainty. Claim creation authority and detailed reference-dispute methods remain OPEN QUESTIONS.

## Logical Architecture Boundary

Claims, Relationships, Documents, semantic retrieval, and full-text retrieval have logical responsibilities here. v0.3 does not decide whether Claims are relational, Relationships use a graph database, Documents use object storage, semantic retrieval uses a Vector Store, or full text uses a search engine. No programming language, framework, AI provider, storage product, or deployment technology is selected.

**OPEN QUESTION:** What future physical persistence and retrieval designs satisfy the logical requirements? This revision makes no such selection.

## Architectural Review Against v0.1 and v0.2

| Review requirement | Result |
| --- | --- |
| Preserved principles | Evidence First; immutable Raw Sources; separate source/extraction/Interpretation layers; domain-neutral Core; interchangeable AI; Schema-guided Discovery; competing, versioned, forkable Packs; Evaluation alongside Packs; `UNVERIFIED` usability; plural Evaluation Boards; private-by-default data and explicit contribution; primarily declarative Packs with optional proprietary extensions; programming-free authoring; equal treatment of human/AI-generated code; host/admin grants; one Pack model with independent characteristics; required/preferred/tested AI distinctions |
| Knowledge decisions introduced | Core-managed knowledge is not authoritative truth; Claim/Evidence foundation; Claim-grounded Relationship projections and Events; coexistence of competing consolidated Interpretations; reviewable reversible identity decisions; first-class temporal distinctions; multidimensional uncertainty; General Intelligence as a default Pack outside the Core; composition quality requires absolute and marginal Evaluation |
| Concepts refined | Claims and Evidence roles; graph traceability; Entity Resolution history; temporal availability; Human Review; general versus specialised analysis; Discovery into reviewed Pack drafts; composed quality and task-specific comparisons |
| Intentionally open | Claim creation responsibilities and deduplication; derived Claim versus Interpretation; formal Claim/Event/projection structures; identity algorithms; temporal and uncertainty representations; default Pack policy; comparison/review contracts; generated draft requirements; composition baselines and selection algorithms; existing v0.1/v0.2 implementation, format, licensing, and business questions |
| Implementation technology | None selected; logical knowledge remains independent of physical storage and retrieval |
| Core as truth authority | No; current or consolidated knowledge is a scoped Interpretation, not an authoritative record |
| General Intelligence as part of Core | No; it is a separately versioned and evaluated Pack with ordinary permission boundaries |
| Assumed composition benefit | No; no benefit, regressions, and task-specific trade-offs are explicit possibilities |
| Universal confidence or Intelligence score | None introduced; uncertainty and Evaluation dimensions remain distinct |
| Business model or licensing | No new decision, product tier, price, paywall, or licence choice introduced |

## Accepted Storage Extension

[ADR-058](decisions/0058-storage-architecture-and-portability.md) defines logical persistence roles without selecting physical stores or changing Claim/Evidence or projection semantics. The [focused coverage review](storage-architecture-review.md#formal-acceptance-and-consistency-verification) records formal acceptance of ADR-058 through ADR-061, consistency with earlier accepted decisions and bounded MVP1-08 Draft PR #21, and remaining profile choices and verification. These accepted responsibilities preserve this reference's OPEN QUESTIONS and existing semantics. This acceptance changes documentation only; it establishes no production durability, cloud readiness, secure deletion or multi-user isolation, and starts no MVP1-09 work.

## Accepted Target Architecture Extension

[ADR-064](decisions/0064-shared-public-knowledge-base-and-release.md) maps the shared public knowledge base onto the existing concepts: captured original, Claim with Evidence (assertion) and Interpretation. Quotation verification, semantic support and corroboration remain separate, appended assessments; a release record is versioned, revocable and no statement of truth. ADR-064 resolves the Claim-creation question above **only for the public scope** (authorized central or editorial processes). Within workspaces it remains an OPEN QUESTION.
