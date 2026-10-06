# Open Intelligence – Architecture v0.2

Status: architectural documentation draft. This architecture describes domain boundaries and responsibilities; it does not prescribe implementation technologies.

## Revision Scope

Architecture v0.2 extends v0.1 exclusively around the Intelligence Pack model. The Vision, Core Concepts, and ADR foundation remain at v0.1; their principles are unchanged. The updated documents retain the existing architecture and add the relevant Pack clarifications.

The [Intelligence Pack Model](intelligence-pack-model.md) defines the v0.2 extension and includes an explicit review against v0.1: preserved principles, refinements, new conceptual decisions, and unresolved questions. No application code, Pack Builder UI, technology selection, licensing choice, or business model is introduced.

## Reading Guide

1. [Vision](vision.md): goals, principles, and scope.
2. [Overall Architecture](overall-architecture.md): components and information flow.
3. [Core Concepts](core-concepts.md): domain-neutral information model.
4. [Provenance and Evidence](provenance-evidence.md): Evidence chains, source locations, and reproducibility.
5. [Intelligence Packs](intelligence-packs.md): domain knowledge, Discovery, and versioning; [Intelligence Pack Model](intelligence-pack-model.md): the detailed v0.2 model, execution capabilities, composition, and evolution.
6. [Evaluation System](evaluation-system.md): quality, review, and learning from errors.
7. [Community Registry](community-registry.md): publication, comparison, and open governance.
8. [Architecture Decision Records](decisions/README.md): foundation for future decisions.

The running example is an **EU Funding Intelligence Pack**. All programmes, companies, conditions, and results mentioned in this example are hypothetical and do not constitute funding advice.

`OPEN QUESTION` marks an explicitly unresolved architectural question. The principles and domain boundaries of this draft must be distinguished from future ADRs and technical decisions. Databases, programming languages, frameworks, container technologies, Vector Stores, graph databases, AI providers, cloud providers, and isolation or sandboxing implementations remain undecided.
