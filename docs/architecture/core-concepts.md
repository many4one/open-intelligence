# Core Concepts – v0.10

> **Konzeptdokument der Architekturrevisionen v0.1–v0.10, kein Umsetzungsstand.** Was davon heute gilt,
> steht in der Tabelle [Geltungsstatus heute](decisions/README.md#geltungsstatus-heute-stand-25112026); was
> gebaut ist und als Nächstes kommt, in [docs/plan.md](../plan.md). Begriffe von heute: [CONTEXT.md](../../CONTEXT.md).

The v0.1 concepts below remain the foundation. Architecture v0.3 refines their epistemic meaning in the [Knowledge Architecture](knowledge-architecture.md) without choosing storage or making the Core a truth authority.

## Information Layers

| Layer | Content | Boundary |
| --- | --- | --- |
| Source context and captured originals | Information origin and descriptive Provenance, distinct from the concrete content/version observed or acquired | Captured originals are not silently rewritten by later processing |
| Extracted knowledge | Structured assertions about content captured from Sources | May be incomplete, incorrectly extracted, or contradictory |
| Interpretation | Interpretation, hypothesis, assessment, recommendation, or draft | Must show inputs, rules, assumptions, and uncertainty |

The model distinguishes the assertion “The guidelines specify 50%” from “This project should apply”. A source location supporting a funding rate does not automatically support the recommendation.

## Core Objects

| Concept | Meaning | EU Funding Example |
| --- | --- | --- |
| Source | Information origin and Provenance context | Official programme portal or private upload |
| Document | Specific imported original version of document-oriented content | Guidelines in the version available at the time of import |
| Fragment | Addressable excerpt linked to an original version and its appropriate location context | Paragraph on eligible applicants |
| Entity | Referenceable object with a type defined by a schema | Programme, company, project |
| Claim | Individual assertion with a subject, predicate, and value or object | Programme X targets companies in a particular size category |
| Evidence | Link between a Claim and a specific source location, including its evidentiary role | Paragraph supports the Claim; FAQ contradicts another deadline |
| Relationship | Typed graph view or projection between Entities grounded in Claims and their Evidence | Organisation administers Programme X |
| Event | Representation of an occurrence situated in time with participants, grounded in Claims and Evidence | Funding call opens, deadline is extended |

Relationships are Claim-grounded projections, and Events are described or supported by Claims and Evidence. Multiple Claims may support, contradict, constrain, or temporally qualify either representation. The conceptual dependency Source → captured original / original location context → Fragment or addressable location → Evidence → Claim → Entity references → Relationship / Event representations or projections → Interpretation is not a technical pipeline or storage model. Entity references may already be used during Claim proposal; not every Claim needs a second Entity reference or has confirmed Evidence.

## v0.4 Acquired Content Beyond Documents

A Source is the information origin/Provenance context, not the acquired content version. A captured original is the concrete content/version observed or acquired from that Source; Document is its established document-oriented form. Acquired content may be document-oriented, record-oriented, media-oriented, or composite, including datasets, API records/collections, images, audio/video, and containers. Document remains the established document-oriented concept; no final persisted Dataset, Record, Media, or Resource types are introduced.

The document-oriented special case is Source → captured Document version → Fragment → Evidence → Claim, not a requirement to wrap every original as a Document. Evidence must eventually be able to refer to appropriate original page/paragraph/cell, record/field, image-region, audio/video-interval, or compound-resource-part context. Fragments preserve addressability to originals across these contexts; Chunks serve processing/retrieval roles and need not be text-only. Their final representations and relationships remain open in [Source Ingestion and Document Processing](source-ingestion-and-document-processing.md).

Source lineage, content similarity, and compound membership are distinct contextual relationships, not automatic proof of independent Evidence. Stable integrity information detects unintended change without proving authenticity or truth. Accessible content is not automatically reusable or publishable, and derived results retain applicable usage/disclosure/retention restrictions.

**OPEN QUESTION:** How are heterogeneous captured originals, appropriate Evidence locations, Fragment/Chunk roles, Source lineage, and usage-constraint propagation formally represented? Captured original is a conceptual role, not a mandatory persisted CapturedOriginal Core object. Its final representation remains open; no locator schema, object model, or algorithm is selected.

## Assertions, Context, and Identity

A Claim needs enough context to avoid being misleading: captured original version, domain validity, temporal context, restrictions, and extraction Provenance. Quantitative information preserves its unit and reference basis. “Up to 50% of eligible costs” must not be reduced to “50% of project costs”.

Identity resolution is a reviewable assignment. Identical names are not sufficient proof of identity. Merges and subsequent splits must remain traceable; earlier source locations and assertions must not be lost in the process.

For funding conditions, the Interpretation distinguishes at least **satisfied**, **unsatisfied**, and **unknown**. Conflicting Sources must also be identified. The absence of a Claim does not constitute a negative assertion. Model confidence scores must be distinguished from domain uncertainty and Evidence quality.

The Core does not store fixed funding terminology as a universal schema. The EU Funding Intelligence Pack defines, for example, `FundingProgramme`, `Applicant`, `eligible_cost`, and `deadline`; other Packs may use other vocabularies. Schema mappings must be explicit when Packs exchange knowledge.

## Interpretations and Revisions

Interpretations are distinct, versionable results with references to Claims, Evidence, rules, and assumptions. A review decision adds to the history. It neither automatically makes a Source assertion true nor modifies the captured original.

An updated Document can provide Evidence for an Interpretation that supersedes or restricts an earlier Claim within a stated scope; it does not overwrite that Claim. Historical results remain traceable in the context of the knowledge available at the time. Claimed real-world validity, Source statement/publication time, capture/observation time, and analysis/Interpretation time are distinct.

## v0.3 Epistemic Refinements

Claims and Evidence form the primary epistemic foundation. Evidence describes support, contradiction, qualification, or context at a concrete source location. “The Source says X” is distinct from an Interpretation that concludes X. Contradictory Claims coexist; a consolidated or current knowledge state is an Interpretation, not a Core truth record.

Relationships are Claim-grounded projections with the chain Relationship → Claim(s) → Evidence → Fragment or addressable location → captured original / original location context → Source. Events retain Claims about occurrences, participants, and temporal constraints without imposing a final representation. Identity decisions and graph views preserve their producing and review context.

Entity Resolution proposals are reviewable and reversible, with Evidence, matching signals, uncertainty, accepted/rejected decisions, and history. Merge/split operations preserve original assertions and historical results. Uncertainty distinguishes extraction, resolution, Source reliability and modality, Evidence quality, domain uncertainty, and Interpretation confidence; no universal confidence formula is defined.

The General Intelligence Pack provides domain-independent analysis outside the Core. General and specialised Interpretations may coexist. Human Review records its own Provenance and never rewrites captured original content or establishes global truth.

**OPEN QUESTION:** Which Packs or components may create Claims, and under what extraction, derivation, refinement, and review responsibilities? Equivalent Claim handling and the boundary between derived Claims and Interpretations also remain open. See the alternatives in the [Knowledge Architecture](knowledge-architecture.md).

## v0.6 Analysis Execution and Review Concepts

The [Analysis Runtime and Orchestration](analysis-runtime-and-orchestration.md) model adds Analysis Request (goal), Draft/Validated Analysis Plan (strategy and admitted Plan state), Analysis Run (one execution with an immutable starting definition and accepted analytical mandate), Analysis Step (executable work unit), and Execution Attempt (each actual execution). Execution uses dependencies, not a mandatory linear epistemic pipeline. The initial definition and mandate remain immutable once execution starts. Execution history and authorized within-mandate adaptations evolve append-only; current execution state is a derived view over preserved history. Material analytical changes stop or complete the prior Run in its actual state and create a new linked Run, rather than analytical Plan Revisions inside it. Retry adds an Attempt in the same Step/Run; Rerun creates a new Run.

A **Finding** is an immutable analytical output expressing an observation, candidate conclusion, detected issue, or derived result. It may reference Claims, Evidence, Interpretations, or proposals; it does not replace those concepts or automatically become a factual Claim. Producing Pack/component, version, input, execution, and support/limitations remain visible. Pack outputs are non-destructive and separately attributable.

An **Assessment** is a separate append-only human judgement about a Finding (ACCEPT, REJECT, UNCERTAIN, or NEEDS_REVIEW). A **Resolution** is a separate append-only organizational/workflow determination (ACCEPTED, REJECTED, UNRESOLVED, DISPUTED, or SUPERSEDED), authoritative only within an explicit policy and scope. Reconsideration creates new artifacts with explicit supersession; neither review concept rewrites the Finding or establishes universal Core truth. These decisions refine Human Review without settling Claim/Interpretation semantics or all knowledge-review procedures.

Execution adaptations, Control Policy, resource limits, completeness, and mandatory Provenance govern the internal execution model. The human model need not expose graph/Attempt details: inspectability does not imply mandatory exposure of internal complexity. New Runs can reuse valid artifacts with producer/consumer Provenance without physical duplication or falsely claiming fresh computation. The v0.5 Plan Revision clauses remain historical decisions, with scoped supersession in [ADR-024](decisions/0024-one-analytical-mandate-per-run.md) and [ADR-025](decisions/0025-mandate-bounded-adaptive-execution.md). [ADR-029](decisions/0029-dependency-aware-stale-and-invalidation-semantics.md) also establishes contextual staleness for future use through relevant declared or reconstructable dependencies. Historical output, stale-for-context, explicit supersession, and failed execution are distinct; a new Run does not automatically invalidate every prior artifact. Historical Claims/Findings/Interpretations and review artifacts remain unchanged while reuse or selective/deferred recomputation is attributable. Detailed contract representations, propagation algorithms, and final representations remain open; no persisted type schema or implementation is selected.

### v0.7 Contract, Completeness, and Uncertainty Extensions

A **dependency contract** expresses a Step's semantic input requirements, output characteristics, and downstream consumption conditions. Its **effective contract** is the validated applicable combination of compatible component/Pack specifications and proposed task requirements, subject to mandate and authority; neither term introduces a mandatory persisted object. [ADR-030 through ADR-034](decisions/README.md#architecture-v07-dependency-uncertainty-and-recalculation-decisions) define partial-input response boundaries, distinct execution/fulfillment/coverage/support/review dimensions, structured uncertainty with domain extensions, and policy-controlled recalculation. These concepts connect existing knowledge and execution responsibilities without making the Core a truth authority or requiring document/text inputs. Claim/Evidence/Interpretation and Finding/Assessment/Resolution retain their established meanings. The [Runtime reference](analysis-runtime-and-orchestration.md) is authoritative for the current operating model and examples.

## v0.8 Retrieval, Information Use, and Lifecycle Boundaries

[Retrieval and Information Access](retrieval-and-information-access.md) selects permitted information and supplies context, Provenance, and coverage limitations across originals, derived representations, knowledge, and historical analysis. Retrieval relevance does not establish evidential validity or truth, and a retrieval result does not automatically become a Claim, Finding, or Interpretation. Requested scope, actual examination, no matches, missing evidence, and insufficient coverage remain distinct.

[Security, Privacy, and Access](security-privacy-and-access.md) defines the shared conceptual authority boundary: the Host and its authorized administrative policies control actual grants; Packs/components may add restrictions that only narrow their processing. Individually accessible inputs may be combined only for an authorized purpose and context. Applicable restrictions continue into derived outputs and multi-source inferences, including indirect disclosure risks. Read access, analysis, external disclosure, redistribution/publication, and retention are separate concerns; neither a retrieval result nor an AI request grants any of them.

Current authorization applies at relevant use boundaries, including downstream consumption and reuse. Historical analytical integrity, content accessibility, and physical retention are distinct: an immutable mandate or earlier successful access cannot authorize later use or protected-content retention against applicable deletion requirements. Revocation-aware outcomes and permissible accountability follow [ADR-040](decisions/0040-revocation-and-derived-information-lifecycle.md), without silently rewriting prior analysis. Material analytical changes still require new linked Runs under ADR-024. Detailed permission representations, policy conflict handling, and lifecycle enforcement remain OPEN QUESTIONS.

## v0.9 Review, Outputs, and External Effects

[Human Review and Collaboration](human-review-and-collaboration.md) establishes a common review framework with identifiable targets, reviewer attribution, considered context, scope, reasoning, timing, and history. Claims/Evidence links, identity proposals, Interpretations, Pack proposals, and output drafts can have their own review criteria and authority; they need not become Findings. ADR-021 Finding Assessments and ADR-022 scoped Resolutions retain their existing states and meanings. Independent concurrent contributions and disagreement remain attributable; assignment or participation does not confer decision authority, and a single user need not create artificial team approvals.

A correction or reconsideration alone does not create a Run or rewrite an immutable target. If renewed analysis materially changes relevant inputs, identity decisions, assumptions, scope, or downstream decisions, ADR-024 requires a new linked Run, with compatible reuse under ADR-027/029/034. Current permissions, contracts, resources, and policy still govern execution; review acceptance is not recalculation authority.

[Outputs and External Actions](outputs-and-external-actions.md) distinguishes source analysis, versioned deliverables/drafts, release of a specific artifact/version for an authorized recipient/purpose, and separately authorized external actions. A Finding, Assessment, Resolution, released output, execution attempt, and confirmed effect remain distinct. Release preserves relevant Evidence, uncertainty, and limitations; positive review does not grant publication or action rights. A sent request or timeout does not establish its external effect, and uncertain effects prohibit blind repetition. Corrections, releases, attempts, and any remedies retain their actual history subject to the shared access, privacy, retention, and deletion boundary.

## v0.10 Evaluation, Exchange, and Operational Boundaries

[Evaluation](evaluation-system.md) assesses an identified component, model/configuration, Pack/composition, acquisition, retrieval, Runtime behavior, or workflow against its actual task, inputs, version, benchmark/assessment basis, and execution context. Component quality, technical success, review acceptance, and system-level quality remain distinct. Change/risk-based testing coverage does not transfer earlier verification; relevant compositions retain their own Evaluation basis. Plural justified references and Board judgements can coexist with explicit comparison bases, without Core truth authority or a universal score. Normal Analysis Runs need not run a complete benchmark suite.

[Community Registry and Exchange](community-registry.md) supports local references and optional connected Registries. Publication, discovery, adoption, integrity, compatibility, Evaluation, activation, and actual Host-authorized execution remain separate; `UNVERIFIED` use can be permitted by Host policy. Feedback, formal Evaluation, Board statements, and moderation retain distinct responsibilities. Registry participation does not automatically upload private content, discoveries, activity, or Evaluation inputs.

[Operations and Diagnostics](operations-and-diagnostics.md) supports independent self-hosted operation and offline workflows with locally available authorized resources. External dependencies can remain unavailable, with explicit limitations. Operational health/resource diagnostics differ from analytical completeness, support, review, Evaluation, and mandatory Provenance; privacy and current restrictions apply to all retained context. Recovery preserves actual history and the accepted mandate, validates permitted continuation/reuse, and never blindly repeats uncertain external effects. Material analytical changes require new linked Runs; updates do not silently change analytical meaning or transfer verification. Detailed mechanisms and platform-wide completeness assessment remain subsequent work.

## Open Questions

- **OPEN QUESTION:** How are Source identity, captured original versions (including Documents), and stable original-location references formally specified?
- **OPEN QUESTION:** What minimal Claim structure represents negation, conditions, modality, and multilingual assertions?
- **OPEN QUESTION:** How are Claim-grounded Relationship projections and Event representations formally specified without losing contradictory or historical assertions?
- **OPEN QUESTION:** Which schema compatibility and identity rules does the Core need across Packs?
