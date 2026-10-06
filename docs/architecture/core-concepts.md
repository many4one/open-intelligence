# Core Concepts – v0.3

The v0.1 concepts below remain the foundation. Architecture v0.3 refines their epistemic meaning in the [Knowledge Architecture](knowledge-architecture.md) without choosing storage or making the Core a truth authority.

## Information Layers

| Layer | Content | Boundary |
| --- | --- | --- |
| Source | Imported original version and descriptive Provenance | Unchanged; no subsequent correction of the original |
| Extracted knowledge | Structured assertions about what Sources contain | May be incomplete, incorrectly extracted, or contradictory |
| Interpretation | Interpretation, hypothesis, assessment, recommendation, or draft | Must show inputs, rules, assumptions, and uncertainty |

The model distinguishes the assertion “The guidelines specify 50%” from “This project should apply”. A source location supporting a funding rate does not automatically support the recommendation.

## Core Objects

| Concept | Meaning | EU Funding Example |
| --- | --- | --- |
| Source | Origin and capture context of an information resource | Official programme portal or private upload |
| Document | Specific imported original version of content | Guidelines in the version available at the time of import |
| Fragment | Addressable excerpt linked to the original version | Paragraph on eligible applicants |
| Entity | Referenceable object with a type defined by a schema | Programme, company, project |
| Claim | Individual assertion with a subject, predicate, and value or object | Programme X targets companies in a particular size category |
| Evidence | Link between a Claim and a specific source location, including its evidentiary role | Paragraph supports the Claim; FAQ contradicts another deadline |
| Relationship | Typed graph view or projection between Entities grounded in Claims and their Evidence | Organisation administers Programme X |
| Event | Representation of an occurrence situated in time with participants, grounded in Claims and Evidence | Funding call opens, deadline is extended |

Relationships are Claim-grounded projections, and Events are described or supported by Claims and Evidence. Multiple Claims may support, contradict, constrain, or temporally qualify either representation. The conceptual dependency Source → Document → Fragment → Evidence → Claim → Entity references → Relationship / Event representations or projections → Interpretation is not a technical pipeline or storage model. Entity references may already be used during Claim proposal; not every Claim needs a second Entity reference or has confirmed Evidence.

## Assertions, Context, and Identity

A Claim needs enough context to avoid being misleading: source version, domain validity, temporal context, restrictions, and extraction Provenance. Quantitative information preserves its unit and reference basis. “Up to 50% of eligible costs” must not be reduced to “50% of project costs”.

Identity resolution is a reviewable assignment. Identical names are not sufficient proof of identity. Merges and subsequent splits must remain traceable; earlier source locations and assertions must not be lost in the process.

For funding conditions, the Interpretation distinguishes at least **satisfied**, **unsatisfied**, and **unknown**. Conflicting Sources must also be identified. The absence of a Claim does not constitute a negative assertion. Model confidence scores must be distinguished from domain uncertainty and Evidence quality.

The Core does not store fixed funding terminology as a universal schema. The EU Funding Intelligence Pack defines, for example, `FundingProgramme`, `Applicant`, `eligible_cost`, and `deadline`; other Packs may use other vocabularies. Schema mappings must be explicit when Packs exchange knowledge.

## Interpretations and Revisions

Interpretations are distinct, versionable results with references to Claims, Evidence, rules, and assumptions. A review decision adds to the history. It neither automatically makes a Source assertion true nor modifies the Raw Source.

An updated Document can provide Evidence for an Interpretation that supersedes or restricts an earlier Claim within a stated scope; it does not overwrite that Claim. Historical results remain traceable in the context of the knowledge available at the time. Claimed real-world validity, Source statement/publication time, capture/observation time, and analysis/Interpretation time are distinct.

## v0.3 Epistemic Refinements

Claims and Evidence form the primary epistemic foundation. Evidence describes support, contradiction, qualification, or context at a concrete source location. “The Source says X” is distinct from an Interpretation that concludes X. Contradictory Claims coexist; a consolidated or current knowledge state is an Interpretation, not a Core truth record.

Relationships are Claim-grounded projections with the chain Relationship → Claim(s) → Evidence → Fragment → Document → Source. Events retain Claims about occurrences, participants, and temporal constraints without imposing a final representation. Identity decisions and graph views preserve their producing and review context.

Entity Resolution proposals are reviewable and reversible, with Evidence, matching signals, uncertainty, accepted/rejected decisions, and history. Merge/split operations preserve original assertions and historical results. Uncertainty distinguishes extraction, resolution, Source reliability and modality, Evidence quality, domain uncertainty, and Interpretation confidence; no universal confidence formula is defined.

The General Intelligence Pack provides domain-independent analysis outside the Core. General and specialised Interpretations may coexist. Human Review records its own Provenance and never rewrites a Raw Source or establishes global truth.

**OPEN QUESTION:** Which Packs or components may create Claims, and under what extraction, derivation, refinement, and review responsibilities? Equivalent Claim handling and the boundary between derived Claims and Interpretations also remain open. See the alternatives in the [Knowledge Architecture](knowledge-architecture.md).

## Open Questions

- **OPEN QUESTION:** How are Source identity, Document versions, and stable Fragment addresses formally specified?
- **OPEN QUESTION:** What minimal Claim structure represents negation, conditions, modality, and multilingual assertions?
- **OPEN QUESTION:** How are Claim-grounded Relationship projections and Event representations formally specified without losing contradictory or historical assertions?
- **OPEN QUESTION:** Which schema compatibility and identity rules does the Core need across Packs?
