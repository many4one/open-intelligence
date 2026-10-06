# Core Concepts – v0.1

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
| Relationship | Typed connection between Entities, expressed as an assertion that can be supported by Evidence | Organisation administers Programme X |
| Event | Occurrence situated in time with participants | Funding call opens, deadline is extended |

Relationships and Events are subject to the same Provenance and Evidence requirements as other extracted assertions. The arrow chain of the core model does not assert that every Source has an Entity or every Claim has confirmed Evidence.

## Assertions, Context, and Identity

A Claim needs enough context to avoid being misleading: source version, domain validity, temporal context, restrictions, and extraction Provenance. Quantitative information preserves its unit and reference basis. “Up to 50% of eligible costs” must not be reduced to “50% of project costs”.

Identity resolution is a reviewable assignment. Identical names are not sufficient proof of identity. Merges and subsequent splits must remain traceable; earlier source locations and assertions must not be lost in the process.

For funding conditions, the Interpretation distinguishes at least **satisfied**, **unsatisfied**, and **unknown**. Conflicting Sources must also be identified. The absence of a Claim does not constitute a negative assertion. Model confidence scores must be distinguished from domain uncertainty and Evidence quality.

The Core does not store fixed funding terminology as a universal schema. The EU Funding Intelligence Pack defines, for example, `FundingProgramme`, `Applicant`, `eligible_cost`, and `deadline`; other Packs may use other vocabularies. Schema mappings must be explicit when Packs exchange knowledge.

## Interpretations and Revisions

Interpretations are distinct, versionable results with references to Claims, Evidence, rules, and assumptions. A review decision adds to the history. It neither automatically makes a Source assertion true nor modifies the Raw Source.

An updated Document can supersede or restrict an earlier Claim. Historical results remain traceable in the context of the knowledge available at the time. Domain validity time and capture time are different pieces of information.

## Open Questions

- **OPEN QUESTION:** How are Source identity, Document versions, and stable Fragment addresses formally specified?
- **OPEN QUESTION:** What minimal Claim structure represents negation, conditions, modality, and multilingual assertions?
- **OPEN QUESTION:** How are Relationships and Events formally linked to Claims without creating contradictory duplicate representations?
- **OPEN QUESTION:** Which schema compatibility and identity rules does the Core need across Packs?
