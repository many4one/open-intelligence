# Overall Architecture – v0.3

## Logical Components

The following boundaries describe responsibilities, not a commitment to separate services or deployment units.

| Component | Responsibility | EU Funding Example |
| --- | --- | --- |
| Source Ingestion | Capture Sources and preserve original versions and import metadata | Funding guidelines, FAQ, programme page, company Document |
| Transformation and Fragmentation | Produce derived representations and addressable source locations | OCR of a scan, paragraph and table Fragments |
| Knowledge Extraction | Produce Entities, Claims, Relationships, and Events as candidates carrying Provenance | Deadline, funding rate, eligible company type |
| Core Information Model | Manage identity, versions, Evidence links, and separate information layers | Retain two conflicting deadline assertions |
| Pack Execution | Apply the schemas, rules, analysis goals, and Discovery of a particular Pack | Match company and project profiles against conditions |
| Interpretation and Outputs | Produce recommendations and, later, drafts with reasoning and unresolved points | Evidence-supported recommendation with missing proof of company size category |
| Human Review | Review candidates, identity assignments, and conclusions in a traceable way | Expert reviews the Interpretation of an exclusion criterion |
| Evaluation | Perform reproducible checks and produce differentiated quality reports | Extraction and matching benchmark |
| Community Registry / Hub | Make Packs and Evaluations discoverable, versionable, and comparable | Display competing funding Packs side by side |

## Information Flow

```mermaid
flowchart TD
    S[Source / Document: Original version] --> T[Derived representation]
    T --> F[Fragment with original source location]
    F --> K[Extracted knowledge: Entity, Claim, Relationship, Event]
    F --> E[Evidence: Evidence link]
    E --> K
    P[Intelligence Pack: Schema, rules, goals] --> K
    K --> I[Interpretation: Matching and recommendation]
    P --> I
    I --> O[Traceable output / later application draft]
    H[Human Review] --> K
    H --> I
    EV[Evaluation] -. checks .-> K
    EV -. checks .-> I
```

The chain `Source/Document → Fragment → Entity → Claim → Evidence` describes the conceptual core model, not a rigid execution sequence. Evidence links Claims to source locations; an Entity does not need to be fully resolved before every Claim. Relationships and Events complement the model.

## Representative Workflow

1. Programme guidelines are imported as a specific original version. A new publication creates a new version.
2. Transformation and fragmentation preserve references to the page, paragraph, or table cell.
3. The Pack extracts conditions as Claims about the funding programme and creates Evidence with the corresponding source location.
4. Company and project information is captured with its own Provenance. Self-reported information is not independently confirmed fact.
5. Rules check conditions. Missing information produces an unknown result; contradictions become visible.
6. The Interpretation produces a recommendation including prerequisites, reasons for exclusion, and required clarifications.
7. Review and Evaluation check the results. Later drafts include only traceable assertions and identify gaps.

## Execution and Boundaries

Each analysis run references the source versions, Pack version, components, parameters, and rule versions used. Interchangeable adapters encapsulate import, extraction, and AI calls. A component change requires a new Evaluation of the affected tasks.

Source content and Pack content are inputs, not privileged system instructions. A Document must not authorise tools, permissions, or external actions. Write operations or external actions must be separated from analysis and explicitly authorised. Private content must not become public merely through publication of a Pack or Evaluation report.

A failed import or extraction is documented as such; it must not be interpreted as an absent funding condition. Repeated runs produce traceable results rather than silently overwriting them.

## v0.2 Pack/Core Execution Responsibilities

The [Intelligence Pack Model](intelligence-pack-model.md) extends Pack Execution without changing the component boundaries or information flow above. Packs primarily supply declarative domain content, workflows, AI capability requirements, and optional custom algorithms. The domain-neutral Core retains the information model and Provenance responsibilities.

The host/runtime checks compatible Pack versions and components, selects models satisfying required AI capabilities and considers preferred capabilities separately, and applies the capabilities actually granted by the host or administrator. Pack requirements, prompts, dependencies, and tool-use requests cannot grant permissions. Executable extensions have no automatic unrestricted host access, regardless of whether their code was written by a person or generated with AI.

Execution records identify actual Pack versions, composition, mappings, rules, extensions, model and model version, configuration, and grants. Required capabilities govern whether the Pack or specified workflow can operate correctly; missing preferred capabilities alone do not prevent the Pack from running. Recommended models are distinct from configurations actually tested in Evaluation Runs. Missing requirements or denied capabilities are visible, including any resulting incomplete workflow. Outputs remain extracted knowledge or Interpretation with traceable inputs; custom ranking does not become a truth source.

Self-hosted administrators retain ultimate execution-policy control and may deliberately grant broader permissions. The conceptual grant boundary is defined; its enforcement, isolation, and sandboxing implementation remain undecided. No programming language, database, framework, container technology, Vector Store, graph database, AI provider, or cloud provider is selected.

## v0.3 Knowledge and Analysis Boundary

The [Knowledge Architecture](knowledge-architecture.md) refines the logical information flow: Source → Document → Fragment → Evidence → Claim, with Entity references and Claim-grounded Relationship projections and Events. The earlier diagram remains a component-flow overview, not a storage model or permission policy for Claim creation. Claims and Evidence can feed multiple Interpretations rather than one authoritative truth record.

The Core manages objects and history. General analysis is supplied by the default General Intelligence Pack, not by an epistemic authority inside the Core. It can support general extraction, contradiction detection, temporal analysis, identity proposals, and consolidation. Specialised Packs may produce alternative or more precise Interpretations with the same underlying Evidence; consolidation remains a scoped Interpretation.

Temporal context, multidimensional uncertainty, reversible Entity Resolution, and Human Review remain traceable across extraction and analysis. Claim creation responsibilities across extraction-oriented and analysis-oriented Packs are intentionally open; described extraction capabilities do not settle the final policy.

Recurring Discovery may lead to AI-generated Pack drafts that require Human / Expert Review and Evaluation before possible publication. Generation does not approve, verify, install, publish, or grant permissions; private discoveries are not automatically shared.

More Packs do not automatically improve Intelligence. Compositions require Evaluation of both absolute performance and marginal changes against meaningful baselines. A future selection capability may recommend tested combinations but must not assume that every available Pack should run; no selection algorithm is defined.

## Open Questions

- **OPEN QUESTION:** Which execution contracts, capability enforcement, isolation, and sandboxing implementations realise the host/admin grant model for Pack components?
- **OPEN QUESTION:** How are repeated imports, ongoing updates, and dependent recalculations coordinated?
- **OPEN QUESTION:** Which technical storage, search, and runtime architectures meet the domain requirements?
