# Vision – Architecture v0.6

> **Konzeptdokument der Architekturrevisionen v0.1–v0.10, kein Umsetzungsstand.** Was davon heute gilt,
> steht in der Tabelle [Geltungsstatus heute](decisions/README.md#geltungsstatus-heute-stand-25112026); was
> gebaut ist und als Nächstes kommt, in [docs/plan.md](../plan.md). Begriffe von heute: [CONTEXT.md](../../CONTEXT.md).

## Goal

Open Intelligence aims to become a domain-neutral open-source platform for evidence-based analysis of heterogeneous information sources. It supports the investigation of public data and private Documents, the discovery of connections, and the development of traceable recommendations for action.

The platform makes visible **which Source asserts what**, which information was extracted from it, and which Interpretation led to a result. Plausible-sounding text alone is not a reliable analytical result.

## Guiding Principles

The v0.1 foundation remains in force; v0.6 adds the human/internal-model principle without selecting a UI or implementation.

- **Simple for humans, precise internally:** Expose the simplest mental model sufficient for understanding, control, and meaningful decisions. Inspectability does not imply mandatory exposure of internal complexity. Precise dependency, orchestration, caching/reuse, versioning, audit, concurrency, Retry, resource-accounting, and safety mechanisms may remain internal unless their consequences matter to a decision. Advanced details may be inspectable without being part of default interaction; significant limitations, permissions, and uncertainty remain understandable. See [ADR-023](decisions/0023-simple-for-humans-precise-internally.md).
- **Evidence First:** Results should be traceable to a specific source location in a particular original version. Missing Evidence is made visible rather than replaced with generated assertions.
- **Separate layers:** Sources, extracted knowledge, and Interpretation remain distinguishable.
- **Unchanged Raw Sources:** Imported original versions are not overwritten. Cleaning, OCR, and other transformations produce derived artefacts.
- **Interchangeable AI:** LLMs and other analysis components support extraction and Interpretation. They are neither a source of truth nor an automatic verification authority.
- **Domain-neutral Core:** The Core manages general information objects, Provenance, execution, and Evaluation. Domain terminology and domain rules come from Intelligence Packs.
- **Schema-guided Discovery:** Packs define known structures and goals; new Entities, Claim types, and patterns can emerge as proposals that can be reviewed.
- **Open diversity:** Packs can be versioned, forked, improved, and compared. Competing Packs for the same task are encouraged.
- **No intelligence without evaluation:** Quality assertions must reference traceable Evaluations. Unevaluated Packs may be published, but carry the label `UNVERIFIED`.

## Running Example

An EU Funding Intelligence Pack specifies the programme information to import and analyse, including target groups, deadlines, eligible costs, and exclusion criteria. The Knowledge Extraction component proposes Claims and Evidence links under active Pack specifications, the execution contract, and host policy. Which Packs or components may create persistent Claims remains an **OPEN QUESTION**. This information is matched against company characteristics and project objectives.

A recommendation shows satisfied, unsatisfied, and unknown conditions, the Sources used, and the domain rules applied. A strong match does not establish legally binding funding eligibility or a probability of approval. Later, application drafts may be produced whose assertions are also traceable to Sources or explicitly confirmed information.

## Scope of v0.1

This draft defines the conceptual model, responsibilities, and quality requirements. It contains neither application code nor technology product selections. A Community Registry / Open Intelligence Hub is a long-term goal; its operating model is not assumed.

Public Community Packs should be freely usable. Private Packs and commercial services are possible future business models. Access and Provenance boundaries must be considered without deciding their technical or commercial implementation today.

## Open Questions

- **OPEN QUESTION:** Which initial user group and narrowly scoped funding workflow will serve as the pilot?
- **OPEN QUESTION:** Which open licensing model ensures free use of Packs and Evaluations when rights to source data differ?
- **OPEN QUESTION:** Which tasks require domain expert approval, particularly before application drafts are used externally?
