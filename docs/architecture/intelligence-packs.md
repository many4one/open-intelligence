# Intelligence Packs – v0.1

## Role and Conceptual Content

An Intelligence Pack is a versioned package of domain knowledge and analysis for a defined task. It uses the domain-neutral Core and does not silently change its meaning.

| Part | Purpose | EU Funding Example |
| --- | --- | --- |
| Metadata | Identity, version, Provenance, licence, maintainer, and scope | Particular types of EU funding programmes |
| Schema | Known Entity, Claim, Relationship, and Event types | Programme, applicant, deadline, exclusion condition |
| Extraction specifications | Information sought, context, and Evidence requirements | Funding rate with reference basis and exception |
| Rules | Domain checks and traceable conclusions | Match conditions against company and project characteristics |
| Analysis goals and outputs | Tasks, result structure, and boundaries | Reasoned recommendation, later an application draft |
| Discovery specifications | Handling of previously unknown structures | Proposal for a new type of funding condition |
| Evaluation references | Benchmarks, reports, reviews, and known weaknesses | Tests for exceptions and conflicting deadlines |
| Compatibility and requirements | Required Core capabilities and components | Processing of tables and dated versions |

This is a domain contract, not yet a package format or executable manifest.

## Schema-guided Discovery

Known structures guide extraction and analysis. The system may also propose new Entity types, Claim types, Relationships, and patterns. These candidates carry Provenance, uncertainty, and a distinct proposal status.

An unknown criterion, “a cross-border consortium is required”, must not be discarded because the current schema does not recognise it. It is captured as a structural proposal supported by Evidence. Before inclusion in the schema, maintainers or domain experts review its meaning, compatibility, and Evaluation. Discovery does not automatically change published Packs or existing benchmarks.

## Example Workflow

The EU Funding Intelligence Pack extracts conditions from programme versions and separates declared company data from programme information supported by Evidence. Rules provide a status and reasoning for each condition. A ranking Interpretation can prioritise programmes, but must show assumptions and missing information.

A later application draft references the Provenance of its assertions. Missing company facts remain unresolved information; an LLM must not supply them as if they were known. Handing over or submitting an application is a separate, explicitly authorised operation.

## Versioning, Forks, and Interchangeability

Published versions remain referenceable. Changes to schemas, rules, prompts, or analysis components used must be traceable. An Evaluation result applies to the version and execution configuration actually tested, not automatically to later versions.

Forks reference their origin and may pursue different Interpretations or goals. Two funding Packs may, for example, use different prioritisation rules. Comparison is based on shared task and benchmark scope, not a blanket leaderboard. Explicit schema mappings and compatibility information enable collaboration without concealing differences.

Packs and Evaluation belong together. A Pack that has not yet been evaluated remains accessible, but carries the label `UNVERIFIED`. A bundled test collection or a maintainer's own assertion alone does not constitute independent verification.

## Open Questions

- **OPEN QUESTION:** Which Pack format, versioning scheme, and compatibility rules will be mandatory?
- **OPEN QUESTION:** Which types of declarative or executable rules are allowed, and how are they isolated?
- **OPEN QUESTION:** How are Pack dependencies, schema conflicts, and combined analyses resolved?
- **OPEN QUESTION:** Which licensing requirements apply to freely usable public Community Packs?
