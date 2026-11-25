# Intelligence Packs – v0.3

> **Konzeptdokument der Architekturrevisionen v0.1–v0.10, kein Umsetzungsstand.** Was davon heute gilt,
> steht in der Tabelle [Geltungsstatus heute](decisions/README.md#geltungsstatus-heute-stand-25112026); was
> gebaut ist und als Nächstes kommt, in [docs/plan.md](../plan.md). Begriffe von heute: [CONTEXT.md](../../CONTEXT.md).

## Role and Conceptual Content

An Intelligence Pack is a versioned, primarily declarative package of domain knowledge and analysis capabilities for a defined task. It uses the domain-neutral Core and does not silently change its meaning. Declarative content is the default; executable extensions are optional. The [Intelligence Pack Model](intelligence-pack-model.md) retains the v0.2 conceptual requirements with v0.3 clarifications.

| Part | Purpose | EU Funding Example |
| --- | --- | --- |
| Metadata | Identity, version, Provenance, licence, maintainer, and scope | Particular types of EU funding programmes |
| Schema | Known Entity, Claim, Relationship, and Event types | Programme, applicant, deadline, exclusion condition |
| Extraction specifications | Information sought, context, and Evidence requirements | Funding rate with reference basis and exception |
| Rules | Domain checks and traceable conclusions | Match conditions against company and project characteristics |
| AI instructions / prompts | Guide compatible AI components within granted capabilities | Extract conditions with supporting Fragments |
| Workflows | Describe steps, inputs, outputs, and review points | Extract, review, match, rank, and later draft |
| Analysis goals and outputs | Tasks, result structure, and boundaries | Reasoned recommendation, later an application draft |
| Discovery specifications | Handling of previously unknown structures | Proposal for a new type of funding condition |
| Schema and Pack mappings | Make semantic correspondence explicit | Map applicant categories across funding Packs |
| Evaluation references and assets | Benchmarks, test cases, Evaluation Runs, and reviews | Tests for exceptions and conflicting deadlines |
| Known limitations | Identify failures, coverage gaps, and scope restrictions | Programme categories not yet reviewed |
| Compatibility and capability requirements | Required Core capabilities, components, compatible versions, and requested permissions | Processing of tables and dated versions with scoped access |
| Optional executable extensions | Implement custom algorithms or specialised processing | Private proprietary funding ranking |

This is a domain contract, not yet a package format or executable manifest.

## Schema-guided Discovery

Known structures guide extraction and analysis. The system may also propose new Entity types, Claim types, Relationships, and patterns. These candidates carry Provenance, uncertainty, and a distinct proposal status. Relationship candidates remain grounded in Claims, and Event candidates are described or supported by Claims and Evidence; neither is an unsupported Core fact.

An unknown criterion, “a cross-border consortium is required”, must not be discarded because the current schema does not recognise it. It is captured as a structural proposal supported by Evidence. Before inclusion in the schema, maintainers or domain experts review its meaning, compatibility, and Evaluation. Discovery does not automatically change published Packs or existing benchmarks.

## Example Workflow

The EU Funding Intelligence Pack specifies which conditions to seek in programme versions. The Knowledge Extraction component proposes Claims and Evidence links according to those specifications, the execution contract, and host policy, keeping declared company data separate from programme information supported by Evidence. Specifications do not grant a Pack permission to persist Claims. **OPEN QUESTION:** Which Packs or components may create Claims, and under what extraction, derivation, refinement, and review responsibilities? Rules provide a status and reasoning for each condition. A ranking Interpretation can prioritise programmes, but must show assumptions and missing information.

A later application draft references the Provenance of its assertions. Missing company facts remain unresolved information; an LLM must not supply them as if they were known. Handing over or submitting an application is a separate, explicitly authorised operation.

## Versioning, Forks, and Interchangeability

Published versions remain referenceable. Changes to schemas, rules, prompts, or analysis components used must be traceable. An Evaluation result applies to the version and execution configuration actually tested, not automatically to later versions.

Forks reference their origin and may pursue different Interpretations or goals. Two funding Packs may, for example, use different prioritisation rules. Comparison is based on shared task and benchmark scope, not a blanket leaderboard. Explicit schema mappings and compatibility information enable collaboration without concealing differences.

Packs and Evaluation belong together. A Pack that has not yet been evaluated remains accessible, but carries the label `UNVERIFIED`. A bundled test collection or a maintainer's own assertion alone does not constitute independent verification.

## v0.2 Authoring, Execution, and Evolution

Domain experts must be able to create and maintain useful declarative Packs without programming knowledge. AI-assisted authoring produces reviewable content, while optional executable extensions support custom algorithms. The conceptual model supports a future Pack Builder without defining its UI.

Private proprietary algorithms are first-class capabilities and need not be published. AI-generated and human-written code receive the same permissions and trust treatment. A Pack declares required capabilities; only the host or administrator grants them. One Intelligence Pack model supports independent visibility, executable content, open/proprietary/mixed content, Evaluation status, and requested/granted capability characteristics. These are not Pack classes or commercial tiers. Neither public nor private visibility automatically establishes trust.

Packs normally describe AI capabilities rather than require a vendor. Required capabilities are necessary for the Pack or a specified workflow to operate correctly; preferred capabilities improve quality or enable optional functionality without being mandatory for the Pack to run. Tested configurations identify models and configurations actually used in Evaluation Runs. Recommended models may also be documented, but are not automatically tested. Evaluation always records the actual model, version, provider, parameters, and configuration. A necessary model-specific feature that cannot be expressed as a general capability must be an explicit, visible dependency; whether such requirements are allowed or restricted remains an **OPEN QUESTION**. A Pack identity, a published version, and an execution configuration are distinct.

Composition records exact member versions, dependencies, mappings, conflicts, and documented precedence without altering the underlying Packs. The running combination is EU Funding Base Pack + Germany Funding Pack + Energy Efficiency Pack + Private Funding Consultancy Pack. Its private ranking extension preserves the Evidence and Provenance of the Community Pack results; the combination needs its own Evaluation.

Discovery follows a conceptual discovered → proposed → reviewed → accepted/rejected lifecycle, with possible inclusion in a future version. Acceptance of a concept is distinct from confirming a Claim. Every proposal retains Evidence, Provenance, and context. Private discoveries and corrections are contributed only explicitly and after appropriate review, sanitisation, and rights checks.

## Open Questions

- **OPEN QUESTION:** Which Pack format, versioning scheme, and compatibility rules will be mandatory?
- **OPEN QUESTION:** What declarative rule expressiveness and optional extension contracts are supported, and how are execution permissions and isolation implemented?
- **OPEN QUESTION:** How are Pack dependencies, schema conflicts, and combined analyses resolved?
- **OPEN QUESTION:** Which licensing requirements apply to freely usable public Community Packs?
