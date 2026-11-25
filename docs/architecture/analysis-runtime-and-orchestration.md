# Analysis Runtime and Orchestration – Architecture v0.10

> **Konzeptdokument der Architekturrevisionen v0.1–v0.10, kein Umsetzungsstand.** Was davon heute gilt,
> steht in der Tabelle [Geltungsstatus heute](decisions/README.md#geltungsstatus-heute-stand-25112026); was
> gebaut ist und als Nächstes kommt, in [docs/plan.md](../plan.md). Begriffe von heute: [CONTEXT.md](../../CONTEXT.md).

## Scope and Normative Language

Architecture v0.5 established planning, execution, review, and mandatory Provenance. Architecture v0.6 simplifies the human mental model and replaces in-Run analytical Plan Revisions with one immutable analytical mandate per Run. Adaptive execution remains possible inside that mandate. Architecture v0.6 decides the Run-boundary model and the semantic consequences of dependency changes together, while leaving technical invalidation mechanisms for later design. Historical v0.5 decisions remain recorded in their unchanged ADRs; the scoped supersessions and refinements below define the current model. It extends the [Knowledge Architecture](knowledge-architecture.md), [Intelligence Pack Model](intelligence-pack-model.md), and [Source Ingestion and Document Processing](source-ingestion-and-document-processing.md). It does not implement a Runtime or select technologies, schemas, interfaces, storage, scheduling algorithms, or deployment arrangements.

Architecture v0.7 extends these foundations with validated semantic dependency/output contracts, controlled partial-input execution, distinct outcome/completeness dimensions, a common structured uncertainty minimum with domain extensions, and policy-controlled dependency-aware recalculation. The accepted ADRs are authoritative; the sections below explain their conceptual responsibilities and runtime behavior. Detailed representations and mechanisms remain open.

Architecture v0.8 adds [Retrieval and Information Access](retrieval-and-information-access.md) and the shared [Security, Privacy, and Access](security-privacy-and-access.md) authority/lifecycle boundary through ADR-035 through ADR-040. These extend the retained contracts and execution model without creating a second authorization model, changing accepted mandates, or rewriting historical ADRs.

Architecture v0.9 adds the [Human Review and Collaboration](human-review-and-collaboration.md) and [Outputs and External Actions](outputs-and-external-actions.md) references through ADR-041 through ADR-048. Review, scoped Resolution, versioned release, action authority, and observed external effects remain separate responsibilities under the existing shared security boundary.

Architecture v0.10 adds multi-level [Evaluation](evaluation-system.md), local-first [Community Registry and Exchange](community-registry.md), and [Operations and Diagnostics](operations-and-diagnostics.md) through [ADR-049 through ADR-057](decisions/README.md#architecture-v010-evaluation-community-exchange-and-operations). These apply the existing authority, contract, immutable-Run, privacy and effect-safety boundaries rather than redefine execution success or impose benchmark execution on every normal Run.

**Must** states a normative architectural constraint. **Should** states recommended behavior, including Supervised Mode as the recommended default. Examples illustrate configurable policies, not universal deployment settings. The accepted decisions below establish the model; OPEN QUESTIONS identify the remaining detailed contracts and mechanisms.

## Architecture Decisions

The repository's sequential ADR convention is retained. ADR-023 through ADR-029 record the v0.6 Run-boundary, human/internal-model, resource/reuse, and dependency-change decisions. ADR-024 partially supersedes ADR-009/019's analytical Plan Revisions inside a started Run. ADR-025 replaces ADR-010/017's requirement to represent proposed/dynamic additions as such revisions, retaining validation and bounded expansion. ADR-026 refines ADR-018's presentation requirements; ADR-028 refines ADR-015's resource presentation. ADR-029 completes the combined Run-boundary and dependency-aware stale/downstream invalidation semantics and constrains reuse under ADR-027. Other established constraints remain in force.

| v0.6 foundation retained in v0.7 | Scope |
| --- | --- |
| [ADR-023: Simple for humans, precise internally](decisions/0023-simple-for-humans-precise-internally.md) | Human mental model and precise internal model remain distinct |
| [ADR-024: One analytical mandate per Run](decisions/0024-one-analytical-mandate-per-run.md) | Material analytical changes start new linked Runs |
| [ADR-025: Mandate-bounded adaptive execution](decisions/0025-mandate-bounded-adaptive-execution.md) | AI may change the path within its authority, not silently enlarge the mandate |
| [ADR-026: Meaningful plan control with optional technical inspection](decisions/0026-meaningful-plan-control-with-optional-technical-inspection.md) | Draft Plans stay editable; technical inspection is optional in default interaction |
| [ADR-027: Provenance-preserving internal reuse](decisions/0027-provenance-preserving-internal-reuse.md) | A new Run need not duplicate or recompute valid prior artifacts |
| [ADR-028: Resource ranges and bounded exploration policies](decisions/0028-resource-ranges-and-bounded-exploration-policies.md) | Understandable uncertain resource ranges with accepted execution boundaries |
| [ADR-029: Dependency-aware stale and downstream invalidation semantics](decisions/0029-dependency-aware-stale-and-invalidation-semantics.md) | Contextual staleness and selective dependency-aware reuse/recomputation preserve immutable historical outputs |

### Accepted v0.7 Decisions and Owner-decision Traceability

Five new ADRs integrate all nine accepted owner decisions. They extend the earlier decisions without rewriting ADR-001 through ADR-029 or restoring analytical Plan Revisions inside started Runs.

| Accepted owner decision | Authoritative ADR | Conceptual responsibility |
| --- | --- | --- |
| 1C — Contractually Defined Dependencies | [ADR-030](decisions/0030-dependency-and-output-contracts.md) | Every executable Step has a validated semantic dependency/output contract |
| 2D — Adaptive Handling of Partial Inputs | [ADR-031](decisions/0031-adaptive-partial-input-execution.md) | Permitted partial work, alternatives, hypotheses, blocking, and limitations |
| 3C — Structured Evidence and Uncertainty | [ADR-033](decisions/0033-structured-uncertainty-and-domain-extensions.md) | Attributable support, contradiction, gaps, assumptions, and limitations |
| 4C — Dependency-Aware Recalculation | [ADR-034](decisions/0034-dependency-aware-recalculation-control.md) | Relevant impact assessment and compatible reuse extend ADR-029 |
| 5C — Combined Contract Authority | [ADR-030](decisions/0030-dependency-and-output-contracts.md) | Specification and proposed task requirements are integrated and Runtime-validated |
| 6C — Mandate-Bounded AI Flexibility | [ADR-031](decisions/0031-adaptive-partial-input-execution.md) | Adaptations satisfy contracts and ADR-024/025 authority boundaries |
| 7C — Separate Execution Outcomes and Completeness | [ADR-032](decisions/0032-completeness-and-execution-outcome-separation.md) | Existing outcomes coexist with separate fulfillment, coverage, support, and review |
| 8C — Common Uncertainty Minimum with Domain Extensions | [ADR-033](decisions/0033-structured-uncertainty-and-domain-extensions.md) | Cross-domain semantic minimum permits method-appropriate extensions |
| 9C — Policy-Controlled Recalculation | [ADR-034](decisions/0034-dependency-aware-recalculation-control.md) | Impact, reuse, recomputation need, authorization, and scheduling are distinct |

### Historical v0.5 Decisions and Current Applicability

All fourteen v0.5 decisions remain explicit historical records. The following mapping identifies the affected scopes; it does not treat superseded in-Run analytical revision clauses as current requirements.

| v0.5 reference | Historical Accepted decision | Current applicability |
| --- | --- | --- |
| AR-05-01 | [ADR-009: Analysis Run semantics](decisions/0009-analysis-run-semantics.md) | Run identity/history retained; in-Run analytical revisions replaced by one immutable mandate under ADR-024 |
| AR-05-02 | [ADR-010: Dependency-graph execution](decisions/0010-dependency-graph-execution.md) | Graph/dependency model retained; addition bookkeeping refined by ADR-025 |
| AR-05-03 | [ADR-011: Hybrid planning authority](decisions/0011-hybrid-planning-authority.md) | AI proposes; Runtime validation checks deterministic constraints and applicable authority |
| AR-05-04 | [ADR-012: Non-destructive Pack composition](decisions/0012-non-destructive-pack-composition.md) | Each Pack produces attributable, append-only outputs without overwriting another Pack's artifacts |
| AR-05-05 | [ADR-013: Partial-success execution semantics](decisions/0013-partial-success-execution-semantics.md) | Successful work survives other Step failures; results expose completeness and omissions |
| AR-05-06 | [ADR-014: Retry and Rerun separation](decisions/0014-retry-and-rerun-separation.md) | Retry adds an Attempt to the same Step and Run; Rerun creates a new Run; history is preserved |
| AR-05-07 | [ADR-015: Budget as a first-class runtime constraint](decisions/0015-budget-as-a-first-class-runtime-constraint.md) | Planning considers budgets, Runtime enforces hard limits, and reductions are visible |
| AR-05-08 | [ADR-016: Mandatory provenance core](decisions/0016-mandatory-provenance-core.md) | Mandatory execution, analytical, Evidence, AI, and human-decision context supports reconstruction |
| AR-05-09 | [ADR-017: Controlled dynamic plan expansion](decisions/0017-controlled-dynamic-plan-expansion.md) | Validation and bounded expansion retained; adaptation/new-Run boundary under ADR-025 replaces in-Run analytical revisions |
| AR-05-10 | [ADR-018: Human-editable AI plans](decisions/0018-human-editable-ai-plans.md) | Draft/edit/explainability retained; optional technical inspection clarified by ADR-026 |
| AR-05-11 | [ADR-019: Human intervention during execution](decisions/0019-human-intervention-during-execution.md) | Operational controls retained; material analytical interventions create new Runs under ADR-024 |
| AR-05-12 | [ADR-020: Policy-controlled autonomy](decisions/0020-policy-controlled-autonomy.md) | Assisted, Supervised, and Autonomous Modes are policy-controlled; AI has no inherent authority |
| AR-05-13 | [ADR-021: Separate human Assessments from Findings](decisions/0021-separate-human-assessments-from-findings.md) | Independent, append-only Assessments never rewrite immutable Findings or earlier Assessments |
| AR-05-14 | [ADR-022: Explicit Resolution and configurable resolution authority](decisions/0022-explicit-resolution-and-configurable-resolution-authority.md) | Scoped Resolutions are distinct from Assessments, governed by policy, and append-only |

## Normative Architecture Principles

**Simple for humans, precise internally.** Open Intelligence should expose the simplest mental model sufficient for human understanding, control, and meaningful decisions. Inspectability does not imply mandatory exposure of internal complexity. Dependency handling, orchestration, caching/reuse, versioning, auditing, concurrency, retries, resource accounting, and safety may remain internal unless their consequences matter to a decision. Advanced inspection remains available without making technical details mandatory in default interaction. This principle does not permit hiding important permissions, external effects, uncertainty, incompleteness, or limitations and does not prescribe a UI.

**No mutable single truth.** Open Intelligence must not represent analytical knowledge as one mutable final truth. Evidence, machine-generated Findings, derived Interpretations, human Assessments, and organizational/workflow Resolutions remain separate artifacts with independent identity, Provenance, authority, and lifecycle. They may reference one another; they are not mandatory successive stages or interchangeable truth statuses. The Core remains a manager of knowledge and history, not a truth authority.

**Provenance over replacement.** New Evidence, Pack output, AI Interpretation, human Assessment, or organizational Resolution must not erase prior analytical history. Changes use new artifacts, explicit relationships, new linked Runs for mandate changes, or SUPERSEDES semantics. Supersession records scope and history; it does not delete competing evidence-backed assertions.

**Human authority is explicit.** AI may recommend plans, Packs, Steps, models, and further analysis, and may execute when authorized. Execution authority follows Host-authorized capabilities and its authorized administrative policies, applied through Runtime validation and the configured Control Policy. Human operators act within their authority; their requests or edits cannot grant rights they do not possess. Human decisions, AI decisions, Runtime decisions, and policy decisions must all be Provenance-tracked. A Pack cannot grant permissions to itself.

**Disagreement is information.** Conflicting machine outputs and human Assessments are valid analytical states. The system must preserve disagreement rather than force premature consensus. DISPUTED and UNRESOLVED are legitimate review states, not failures of the knowledge model.

**Explainability of orchestration.** Significant automatically selected Packs, Steps, models, and dynamic expansions must retain their selection rationale, trigger, goal, expected outputs, dependencies, and estimated execution cost/resource impact. Expected analytical benefit is an estimate with assumptions, not proof of improved quality; more Packs do not automatically mean better Intelligence.

## Conceptual Domain Model

These are logical concepts, not final persisted types or schema fields.

| Concept | Meaning and boundary |
| --- | --- |
| Analysis Request | The user's analytical goal or question, with supplied scope and constraints; it is not an execution |
| Analysis Plan | An identified execution strategy linking goals, inputs, Packs/components, Steps, dependencies, policies, and budgets |
| Draft Analysis Plan | A proposed strategy, including AI-generated proposals and human edits, not yet authorized for execution |
| Validated Analysis Plan | An identified Plan state that has passed Runtime checks and the required human/policy decisions; validation is scoped, not a permanent permission grant |
| Analysis Run | One execution under one analytical mandate; initial definition and mandate are immutable once execution starts, while operational history and authorized execution adaptations evolve append-only |
| Execution Graph | The Run's dependency-aware view of planned and validated executable work, including controlled additions and unexecuted branches |
| Analysis Step | An identified executable unit with defined purpose, dependencies, input/output expectations, executing Pack/component, constraints, and plan context |
| Execution Attempt | One actual attempt to execute a Step, with actual inputs, component/configuration, timing, status, resource usage, outputs, and failure context |
| Analytical mandate | Accepted analytical meaning, goal/scope, relevant input boundaries, selected Packs, analytical parameters/decisions, and permitted exploration/resource choices; a conceptual boundary, not a new required schema or user-facing technical object |
| Execution adaptation | Internal adjustment of the execution path inside the existing mandate, validated and attributable; it is not an analytical Plan Revision |
| Dependency contract / effective contract | Semantic input requirements, output characteristics, and consumption conditions; the effective contract is the applicable validated combination for a Step under its mandate and authority |
| Control Policy / Autonomy Policy | The configured authority boundaries for planning, execution, expansion, intervention, and escalation; these names describe the same policy concern |
| Finding | An immutable analytical output stating an observation, candidate conclusion, detected issue, or derived result, with producer and input references; it is not automatically a factual Claim |
| Assessment | An independent human judgement about a Finding, with actor, decision, rationale/context, time, and optional supersession reference |
| Resolution | An explicit organizational or workflow determination about a Finding, with governing authority, scope, considered Assessments, rationale, and history |

A Finding may reference Claims, Evidence, an Interpretation, or a proposal. It must state what it represents and its support or limitations. It does not replace Claim or Interpretation, introduce an obligatory intermediate knowledge layer, or decide when a derived result becomes a Claim. **OPEN QUESTION:** Which Packs or components may create Claims, and under what extraction, derivation, refinement, and review responsibilities? Existing alternatives in the Knowledge Architecture remain unresolved.

Source still means information origin/Provenance context. Captured original means concrete acquired or observed content/version; Document is the document-oriented form. Inputs may instead reference structured records, media locations, or compound parts. Plans and Attempts identify actual versions and original-location context without introducing a universal resource or locator schema.

### User Mental Model and Internal Execution Model

For humans, the model is: express a goal, understand and control the proposed analysis, execute it, inspect progress/results, and start a new Run for a mandate-changing modification. Users do not need to understand graph versions, Step identities, Attempt bookkeeping, or stale propagation to use this model.

Internally, the Execution Graph, Analysis Steps, Execution Attempts, dependencies, actual model/components, resource accounting, validation, and Provenance remain precise and inspectable. The human model summarizes these responsibilities rather than removing them. Significant consequences remain understandable even when their internal mechanisms are hidden.

### One Analytical Mandate per Run

An Analysis Run represents one execution under one accepted analytical mandate. Its initial definition identifies the validated starting Plan, inputs and allowed input scope, selected Packs, configuration/compatible technical choices, policies, resource limits, and relevant human analytical decisions. Once execution starts, the analytical mandate is immutable.

A material change to analytical meaning, goal/scope, relevant inputs, Pack selection, analytical parameters, or human analytical decisions does not modify future analysis inside that Run. The previous Run is stopped or completed in its actual state, and a new Run is created, explicitly linked to the previous Run and the reason for modification, extension, or rerun. Prior history remains available according to retention/access policy and is never silently overwritten. Operational stopping and in-flight coordination remain open mechanisms; a new mandate is not retroactively applied to the earlier Run.

Attempts, execution events, outputs, operational interventions, and authorized execution adaptations are appended to history. Each Step/Attempt retains its actual analytical and execution context; completed Attempts are never rewritten. Current execution state is a derived view over preserved history. Analytical Plan Revisions inside a started Run are the historical v0.5 model, explicitly superseded for current behavior by ADR-024/025.

A new Run does not automatically invalidate prior artifacts: dependency relevance and validity for its new context govern reuse under ADR-029. A re-execution of the same question or Plan creates a new Run. Technical Retry remains another Attempt of the same work within the same Run. New Run does not mean physical duplication or recomputation of everything; valid internal reuse is described below.

### Analytical Change versus Adaptive Execution

**The AI may change the path, but it may not silently enlarge its mandate.** Within existing authority, the Runtime/AI may reorder work, add internal Steps already covered by selected Packs and scope, retry failed operations, follow discovered Entities where exploration was accepted, adjust depth within authorized policy, or choose permitted compatible technical components/models. These actions remain subject to dependency/compatibility checks, permissions, Control Policy, safety, and accepted resource limits.

Adaptation records trigger/reason, work and actual input references, validation and authority, actual Pack/component/model/version/configuration, outputs, and resource impact. It preserves the original mandate and earlier execution context without introducing an in-Run analytical revision. Technical compatibility alone does not prove that a change is analytically immaterial; a choice that changes analytical meaning requires a new Run.

**OPEN QUESTION:** How are mandate boundaries and permitted technical choices expressed, and borderline materiality assessed? One mandate per Run and new Run for a material analytical change are decided; representation, concurrency, detailed contract representations/assessment methods, and policy precedence remain open. ADR-030/031 define the conceptual contract and partial-input boundaries.

## Planning, Validation, and Explainability

```mermaid
flowchart TD
    REQ[Analysis Request / user goal] --> PL[AI or human planning]
    PL --> D[Draft Plan: understandable scope and choices]
    D --> V[Runtime validation / Control Policy / required review]
    V -->|edit or unmet condition| D
    V --> VP[Validated starting Plan and mandate]
    VP --> RUN[Analysis Run]
    RUN --> G[Internal Execution Graph / Steps / Attempts]
    G --> AD[Proposed execution adaptation]
    AD --> CHECK[Mandate / dependency / permission / policy / resource checks]
    CHECK -->|within existing mandate| G
    CHECK -->|outside existing mandate| EXT[Explain extension and expected impact]
    EXT --> ACCEPT[Authorized human or policy-controlled acceptance]
    ACCEPT --> NEW[New validated Plan and linked Run]
    RUN --> OUT[Attributable outputs / completeness]
    OUT --> AS[Independent Assessments]
    AS --> RS[Scoped workflow Resolution]
    CROSS[Permissions / resources / Provenance / audit history] -. applies throughout .-> V
    CROSS -. applies throughout .-> G
```

This diagram describes responsibilities, not a fixed technical pipeline. Human inspection or editing can precede initial Runtime validation, and any edit requires revalidation. A starting Plan and mandate become validated only after all applicable deterministic checks, policy evaluation, and required human approvals are satisfied. An AI explanation or a human approval cannot replace Runtime checks. Humans may also author Plans without AI.

The Runtime must validate at least declared Pack dependencies, component compatibility, required AI capabilities, user permissions, data-access permissions, external-service permissions, budget constraints, Control Policy, and runtime safety constraints. Validation determines whether proposed work is admissible under known constraints, not whether its conclusions will be true. Missing information or denied permissions must be visible; validation must not silently assume a missing grant. Actual execution remains subject to applicable grants and hard limits, including changes since validation.

AI-generated Plans remain Draft Plans inspectable and editable by authorized humans before execution. The default human-facing Plan may describe purpose, selected capabilities/Packs, scope, important external data/services, expected resource/cost range, important permissions, and significant limitations. Individual Steps, graph structure, dependency contracts, model choices, and low-level configuration may be available through advanced inspection rather than mandatory default interaction. Meaningful details cannot be hidden merely because they are technical.

Humans retain the ability to edit permitted choices, including Packs/versions, Steps, components, sources, services, depth, priorities, optional work, and constraints where relevant; they need not inspect every choice or manually type a budget. Edits require validation and applicable approval. Granting capabilities remains subject to actor/host authority. Inspectability does not imply mandatory exposure of internal complexity; no Plan Builder UI is prescribed.

For each AI-selected Pack or significant Step, explain why it was selected, which goal/requirement triggered it, expected outputs, dependencies, estimated resource/cost range with uncertainty, and expected analytical benefit. Significant automatic model selections and dynamic additions retain equivalent explanation. Estimates identify assumptions and uncertainty; Runtime enforcement uses actual consumption and current authorized limits. Pack selection algorithms and cost/benefit estimation methods remain OPEN QUESTION.

## Execution Graph and Runtime Behavior

Each Run must use a dependency-aware Execution Graph rather than assume that the Knowledge Architecture's conceptual location chain is a linear execution pipeline. The graph must support sequential and parallel work, branching, dependencies, fan-out/fan-in, dynamically proposed additions within mandate, and partial execution. An Analysis Step is the executable unit; an Execution Attempt records each actual execution of that unit.

```mermaid
flowchart TD
    INPUT[Identify permitted inputs] --> EX[Knowledge Extraction Step]
    EX --> EU[EU Funding Base Pack Step]
    EX --> DE[Germany Funding Pack Step]
    EX --> EN[Energy Efficiency Pack Step]
    EU --> COMP[Compare attributable outputs]
    DE --> COMP
    EN --> COMP
    COMP --> RANK[Private Funding Consultancy ranking Step]
    COMP --> BR{Further analysis justified?}
    BR -->|proposal only| CHECK[Mandate / dependency / permission / policy / resource validation]
    CHECK -->|within mandate| APPROVE[Human approval if required]
    APPROVE --> ADAPT[Authorized internal Step]
    CHECK -->|outside mandate| EXT[Extension proposal]
    EXT --> ACCEPT[Acceptance and validation of new mandate]
    ACCEPT --> NEW[New linked Run / separate outputs]
    RANK --> REPORT[Interpretation / completeness report]
    ADAPT --> REPORT
```

This hypothetical composition demonstrates parallel branches and fan-in, not a requirement to run every Pack or block every result on all branches. Whether a Step requires all predecessors, can use partial inputs, or is optional must be explicit in the Plan. Conditional paths and unexecuted branches remain visible. The graph's representation, scheduling, and dependency-evaluation algorithms are not selected.

### Dependency and Output Contracts

[ADR-030](decisions/0030-dependency-and-output-contracts.md) establishes an explicit validated dependency contract for every executable Step. Technical connectivity is insufficient: inputs must have the meaning and context the analytical task requires, and outputs must satisfy the conditions for their intended consumption. These are conceptual obligations across modalities, not a universal data model or interface.

| Contract distinction | Execution and consumption meaning |
| --- | --- |
| Required input | Dependent work requires it unless an explicit validated partial/alternative allowance applies |
| Optional input | May enrich permitted work; its absence and resulting limitations remain visible |
| Conditionally required input | Becomes required under an explicit condition; an unknown condition cannot silently be assumed false |
| Accepted partial input | Identifies which incomplete context is admissible, for which work, and with which output/use limitations |
| Incompatible or invalid input | Cannot silently be consumed as valid, including when associated with an optional dependency |
| Required output characteristics | Meaning, context, support, quality, coverage, or other relevant requirements for usable output |
| Downstream consumption conditions | Whether a particular consumer may use that output under its own validated requirements, mandate, and restrictions |

Component and Pack specifications supply compatible requirements; AI may propose additional task-specific requirements. The validated Plan integrates their origins and actual versions into the effective contract. Runtime checks the mandate, applicable platform/organizational policies, permissions and data restrictions, component/Pack compatibility, accepted resources, and required output/quality constraints. Contract declarations grant no permissions, and proposed requirements cannot override binding obligations. Conflicts or unvalidated requirements remain visible and block affected execution until admissible requirements are validated.

Runtime checks actual input admissibility and output usability at execution/consumption, not only during planning. A successful producer Attempt does not guarantee suitability for every consumer. Source/original-location references, derived-content limitations, identity/time context, and uncertainty can be relevant semantic requirements. Documents, structured records/datasets, images, other media, and knowledge or derived artifacts are supported conceptually without compulsory text conversion. Contract validation never certifies truth or settles Claim creation authority.

### Adaptive Partial-Input Execution

Under [ADR-031](decisions/0031-adaptive-partial-input-execution.md), missing, incomplete, ambiguous, delayed, or invalid inputs lead to a contract- and policy-controlled response. Runtime may block/defer dependent work, accept expressly permitted partial inputs, execute permitted alternatives, explore attributable hypotheses/scenarios, request additional authorized information, or report unresolved limitations. Available optional information is not a substitute for a hard required dependency without a validated allowance. Independent admissible work may continue.

AI can recommend an option; it cannot waive binding requirements or use an uncertainty gap to acquire new authority. An unknown conditional requirement remains unresolved until contract-permitted handling or additional authorized information resolves it. Hypotheses, assumptions, negative findings, observed empty responses, and unrequested/unavailable information remain distinguishable. Missing evidence is not automatically evidence of absence.

Reordering, compatible alternative components, approved entity exploration, additional authorized verification, and permitted partial-input strategies stay within the Run only when they satisfy the mandate, contracts, selected Packs, authorized data/services, policy, and resources. A materially changed analytical input or wider Pack/source/scope requires a new linked Run. Partial-input acceptance does not silently narrow the mandate or count blocked/unexecuted dimensions as complete.

The adaptation record retains its trigger/reason, permitted option and relevant unexecuted alternatives, validation/authority, input/output context, producing versions/configuration, resource impact, and limitations. Consumer contracts determine whether resulting qualified outputs may be used. These records support explanation and audit without requiring users to inspect the graph.

**OPEN QUESTION:** What detailed representations and compatibility/validation methods express contract conditions, partial allowances, hypotheses, and domain-specific output criteria? Strategy selection and policy precedence remain undecided; the conceptual responsibilities and authorized response boundaries are accepted.

Runtime execution mediates actual Pack, AI component, and tool use within granted capabilities. Source documents, prompts, Pack content, extracted data, and tool responses remain inputs, never privileged system instructions. Private/proprietary Packs have no inherent trust advantage; public Packs and AI-generated extensions have no automatic execution rights. Supervised or Autonomous execution does not authorize external publication, disclosure, or other actions beyond explicit grants.

### v0.8 Retrieval, Authorization, and Information Use

Runtime validates actual information use against the shared [Security, Privacy, and Access](security-privacy-and-access.md) boundary, including actor, task purpose, mandate, operation, relevant data scope, and binding restrictions. Host-authorized grants govern execution; Packs/components may only narrow their processing. AI instructions, Pack specifications, retrieved content, user source data, and tool outputs are data or proposals, never permission-granting authorities. Current effective permissions must be checked at relevant retrieval, consumption, reuse, export/disclosure, and external-processing boundaries; a prior successful read or immutable mandate does not freeze grants.

[Retrieval and Information Access](retrieval-and-information-access.md) selects permitted material through composable strategies and supplies context, Provenance, and limitations for ADR-030 input/output validation. Runtime retains requested versus actually examined scope and relevant filters, temporal/version context, omissions, processing gaps, and unknown coverage. Unknown, unavailable, inaccessible, invalid, and not-requested information remain distinct where analytically relevant. No matches, absent evidence, and insufficient or unauthorized search coverage cannot silently become a definitive negative conclusion. Coverage reporting itself must not expose protected counts, titles, identities, scores, existence, or error details; permitted consumers receive enough qualified context to assess contract usability, with support and completeness distinctions preserved under ADR-032/033. A sanitized or partial explanation must still satisfy the consuming contract; when necessary context cannot permissibly be supplied, that use is limited or blocked rather than silently accepted.

Individually accessible inputs may be combined only for an authorized actual purpose and processing context under ADR-036. Applicable restrictions follow derived content and multi-source inference into downstream use and disclosure; incompatible restrictions cannot be resolved by permissive assumptions. An output or recommendation can indirectly disclose private information even without quoting its source. Analytical success, review acceptance, and evidence traceability provide no independent sharing, publication, or retention authority.

External AI invocation is separately authorized under ADR-039 for the actual input/context and processing destination. Read access does not authorize transmitting sources, derived content, prompts, embeddings, extracted Claims, metadata, or analytical results. Authorized local alternatives or permitted partial execution may proceed when compatible with the mandate and contracts; otherwise block/defer affected work and expose an explicit limitation. Model/provider changes must respect required capabilities and analytical meaning under ADR-024/025. Approved minimization/privacy transformations do not automatically authorize disclosure, and external-model invocation does not authorize model/agent external actions. Provider, configuration, processing, authorization, and disclosure context remain attributable under applicable privacy restrictions.

### v0.8 Revocation and Historical Integrity

Under [ADR-040](decisions/0040-revocation-and-derived-information-lifecycle.md), changed restrictions, revocation, withdrawal, or applicable deletion requirements may affect originals, derived representations, indexes, Chunks, embeddings, Claims, Findings, Interpretations, reused artifacts, and downstream outputs. Dependency/provenance-aware impact assessment distinguishes affected, potentially affected, and unaffected use without assuming identical restrictions on all artifacts. Incomplete dependency knowledge remains a limitation. Outcomes may include restricting future use, suppressing disclosure, invalidating reuse, withdrawal, or applicable deletion; access loss is distinct from analytical staleness, explicit supersession, and execution failure.

An earlier Run remains attributable as permitted and is not silently rewritten to conceal prior execution. Historical analytical integrity, present content accessibility, and physical retention are distinct: immutable analytical records do not authorize protected-content retention against deletion requirements, and audit references or retained metadata cannot bypass revoked access. Permissible audit context records consequential restrictions and resulting audit/replay limitations without revealing protected identities or payloads. No unlimited retention or universal physical-deletion guarantee is made.

Current authorization constrains continued execution and reuse without changing the accepted mandate. If restrictions prevent required work, preserve the intended-versus-completed distinction and use the existing block/defer/partial-result contracts; do not silently narrow the mandate. Restriction changes affecting validity/reuse follow ADR-029/034. Renewed analytical execution using materially changed relevant inputs or mandate follows ADR-024 and creates a new linked Run where applicable; a new Run does not restore revoked permissions. Detailed in-flight coordination, revocation propagation, deletion procedures, retention schedules, and audit representations remain OPEN QUESTIONS.

### Non-destructive Pack Outputs

Each Pack must produce its own attributable outputs retaining Pack identity and Pack version, producing component/model/configuration, inputs, and applicable Evidence references. Packs may consume/reference prior outputs, support or contradict findings, derive new findings, and produce Interpretations across multiple prior outputs. They must not destructively modify or overwrite another Pack's outputs, combine them into an unexplained mutable final truth, or erase disagreement.

Comparison, consolidation, and private ranking are new attributable artifacts with explicit inputs and assumptions. AI capability requirements remain vendor-independent where possible; actual model identity/version and configuration are recorded. Composition still requires independent scoped Evaluation of absolute performance and marginal change; compatibility and Runtime success do not prove quality. Production of output artifacts does not grant universal permission to persist Claims or validate Evidence.

### Controlled Dynamic Expansion

AI or rule-based components may propose additional work when Findings justify it. A proposal retains its trigger, reason, goal, expected output/benefit, dependencies, actual Pack/component choices, requested capabilities, and resource impact. Proposal is distinct from authorization and execution, even in Autonomous Mode.

If work is already covered by the accepted mandate, selected Packs, data/service scope, permissions, and resource policy, it may proceed within the Run after required dependency/compatibility, policy, safety, resource checks, and approval where required. Record the adaptation and its effective execution context; earlier Steps/Attempts remain unchanged. The original mandate may explicitly authorize exploration of discovered Entities or alternatives without naming each internal Step in advance.

If useful broader work exceeds those accepted boundaries, it must not silently extend the current Run. Explain the extension and its expected benefit/resource impact. Human or policy-controlled acceptance by an authorized authority leads to validation of a new mandate and a new linked Analysis Run; it does not retroactively enlarge the earlier Run. Refusal, deferral, or blocked access remains traceable.

Configurable limits must bound graph growth, recursive proposals, repeated exploration, and consumption. AI cannot grant itself more permissions, a larger mandate, or a broader resource policy. Automatic within-scope exploration and policy-controlled acceptance of a new Run remain different actions.

## Human Control Model

### Human Intervention and New-Run Boundaries

Authorized humans may inspect, pause, resume, or cancel within the same Run. A genuine technical Retry is another Attempt of the same work. Operational controls preserve prior Attempts, artifacts, consumption, decisions, and the immutable analytical mandate; their actor, timing, authority, and affected work remain traceable.

Interventions that materially change the analysis require a new linked Run. Examples include adding/removing a Pack where scope changes, changing relevant analytical parameters or input data, changing goal/scope, changing a human analytical decision affecting downstream work, or adding an external Source/service outside the original authorized mandate. Skipping or adding internal work is an in-Run adaptation only where already permitted and analytically immaterial; changing the accepted coverage is not hidden as a skipped Step or narrower Plan.

Human Assessments and Resolutions remain independent append-only artifacts. Reconsideration does not erase prior judgement. If a changed judgement is used to alter downstream analysis materially, that analytical work belongs to a new Run; recording a review artifact alone does not automatically rerun analysis.

A modification proposal records the earlier Run, change, actor/authority, time, reason where supplied, and validation/approval outcome. If accepted as a mandate change, it results in a new starting Plan/mandate and Run with an explicit prior-Run relationship. It is not an analytical Plan Revision within the active Run. The prior Run is stopped or completed in its actual state and still discloses partial work and external effects.

**OPEN QUESTION:** How are concurrent/in-flight intervention, stopping, cancellation propagation, safe pause/resume points, and already performed external effects coordinated? No transaction, locking, timestamp, or stop/resume mechanism is selected.

### v0.9 Review Corrections and Renewed Analysis

[ADR-044](decisions/0044-review-corrections-and-run-boundaries.md) applies ADR-024 to accepted review corrections. Review, reconsideration, Assessment, or Resolution alone creates attributable review/knowledge history without automatically creating a Run. If renewed analysis materially changes assumptions, identity decisions, relevant inputs, scope, parameters, or downstream decisions, it requires a new linked Run identifying the prior work and reason. The prior Run retains its actual execution meaning, subject to current access and retention rules; corrections cannot be silently inserted into already executed work.

Dependency impact, contextual staleness, reuse validity, recalculation need, execution authority, and scheduling remain distinct under ADR-027/029/034. A human correction does not authorize computation; current grants, contracts, resources, and policy apply. Compatible work may be reused; permitted analytically immaterial adaptation remains governed by ADR-025. In-flight correction coordination and materiality/propagation/scheduling algorithms remain open. [Human Review and Collaboration](human-review-and-collaboration.md) covers the independent review context.

### Configurable Autonomy

| Mode | Conceptual authority |
| --- | --- |
| Assisted Mode | AI proposes actions; human approval is required for significant planning and execution decisions |
| Supervised Mode | AI and Runtime may act automatically within explicitly defined trusted boundaries; recommended default |
| Autonomous Mode | Planning and execution may proceed automatically within predefined policies and hard limits |

All modes preserve the mandatory Provenance core, host-granted permissions, deterministic validation, budget enforcement, and bounded expansion. Autonomy is policy-controlled, not an inherent AI privilege. A deployment can choose its mode and decision boundaries; the model does not impose one global authority level.

A typical Supervised policy might allow trusted Packs and permitted Retries automatically while requiring approval for new/untrusted Packs, budget increases, or external API access. Trust is scoped by Provenance, Evaluation, review, execution characteristics, and permissions, not public/private visibility. Prior explicit authorization can define an external-service boundary; the example does not require a new prompt for every previously authorized API call. Approval requirements do not substitute for service/data-access grants.

**OPEN QUESTION:** Which actions count as significant, how are trusted boundaries described, and how do operator, administrator, organization, and task policies combine? Final policy representations and conflict rules remain undecided.

## Resource Control and Execution Policies

Budget/resource control remains a first-class internal architectural capability informing planning and enforced hard limits. Users are not required to manually specify a ceiling such as “maximum €5”, tokens, or compute allowances. The system may estimate resources, explain important uncertainty, and propose understandable execution options under the applicable operator/organization policy.

Resource dimensions include external AI/API cost, local GPU/CPU usage, wall-clock time, tokens, external service/model calls, storage, and other significant resources. Estimates are ranges with uncertainty, not promises, and may be refined during execution. Hard limits and grants remain authoritative even when estimates change; AI cannot grant itself a broader resource policy.

| Conceptual exploration/resource policy | Intended behavior |
| --- | --- |
| Strict | Limited exploration and tighter predictability within accepted constraints |
| Adaptive | Dynamic execution within a reasonable accepted range; suitable default behavior |
| Dynamic | Broader exploration within explicit policy, permissions, and authority boundaries |

These names are descriptive examples, not fixed product names, commercial tiers, numeric limits, or algorithms. Exploration/resource policy is distinct from autonomy policy: adaptive execution can be Supervised, and dynamic execution does not imply Autonomous authority. Supervised Mode remains the recommended oversight default.

Adaptation of depth, work ordering, or permitted compatible models inside the accepted mandate/resource policy may remain in the Run, with actual consumption and limitations recorded. Broadening the accepted resource policy or materially changing scope/meaning requires an accepted new mandate and a new linked Run. Merely revising an estimate within existing authorization is not a mandate change. Restrictions imposed during execution cannot authorize more work; an inability to complete the original mandate must remain visible rather than silently reclassifying narrower analysis as complete.

Budget-driven reductions, incomplete coverage, and quality/resource trade-offs must be attributable and understandable when relevant to decisions. Runtime must enforce limits across parallel work, Retries, reuse, and exploration. Prior consumed resources are not erased by Retry, resume, cancellation, or a new Run; reuse costs must not be presented as newly performed computation. Required Pack capabilities cannot be silently waived.

Technical resource cost is not commercial customer price. Pricing, margins, billing, subscriptions, credits, and business model remain outside the Analysis Runtime and this decision.

**OPEN QUESTION:** How are ranges estimated/refined, parallel/shared consumption, reservations, late usage reports, and hard limits coordinated? Detailed accounting, estimation algorithms, enforcement mechanisms, and policy precedence remain unresolved.

## Failure Semantics, Completeness, Retry, and Rerun

Run, Step, and Attempt status are separate. Execution status describes work performed, not Claim truth, Finding acceptance, Pack verification, or workflow Resolution.

### Execution Outcomes and Analytical Completeness

[ADR-032](decisions/0032-completeness-and-execution-outcome-separation.md) extends ADR-013 without replacing its outcomes. Results keep the following dimensions separate:

| Dimension | What it explains |
| --- | --- |
| Technical execution status | What ran, completed, failed, timed out, stopped, or never executed at Run/Step/Attempt level |
| Required analytical work | Which effective-contract obligations under the immutable mandate were fulfilled or remain unmet |
| Coverage and completeness | Which intended dimensions and source/input scope were examined, omitted, or have unknown extent |
| Evidential support and uncertainty | Supporting/contradictory evidence, gaps, assumptions, and limits on the result |
| Human review and acceptance | Independent Assessments and separate policy-scoped Resolutions, not machine execution status |

These dimensions are not interchangeable or summarized by a universal numerical completeness score. A technically successful Step can produce an uncertain Finding or fail a consumer's output requirements. Contract fulfillment can permit an unknown or qualified answer, while intended coverage gaps and evidential limitations remain visible. Neither partial-input permission nor a technically completed Attempt justifies reclassifying unmet obligations as fulfilled.

| Required Run outcome | Meaning |
| --- | --- |
| SUCCESS | Required analysis under the immutable accepted mandate completed successfully; optional/unexecuted work and limitations remain visible |
| PARTIAL_SUCCESS | Some useful intended work succeeded while other intended dimensions remain unsuccessful or incomplete |
| FAILED | The Run could not deliver a usable analysis under its declared completion requirements; successful intermediate work is still retained |
| CANCELLED | Authorized cancellation terminated execution; completed and partial outputs remain identifiable |
| BUDGET_EXHAUSTED | An applicable hard budget limit prevented completion; successful work and missing dimensions remain visible |

Individual Steps and Attempts must have their own status and reason history. At minimum distinguish success, failure, timeout, cancellation, skipped work, blocked dependencies/permissions/budget, and work never executed where applicable. Waiting, running, and paused work must be distinguishable from terminal outcomes. A skipped Step need not have an Attempt; an unexecuted proposal must not appear as executed work. These distinctions do not prescribe a final state machine or the complete Step/Attempt status vocabulary.

A failed Step must not automatically invalidate successful independent Steps. Dependents cannot silently consume unavailable or invalid inputs; they may proceed with explicit partial-input support permitted by the validated Plan, or remain blocked/skipped. Successful work does not establish complete analysis when required dimensions are missing. The result must show intended versus executed scope, each dimension's outcome, failed/timed-out/skipped/never-executed work, reasons, blocked dependents, unresolved uncertainty, quality limitations, and resource-driven reductions inside the authorized execution policy. A mandate change belongs to a new Run, not an accepted narrowing of this Run's scope.

Cancellation and budget exhaustion may coexist with useful partial results. Their Run outcomes disclose termination, while separate completeness information preserves what succeeded. No output must present a CANCELLED or BUDGET_EXHAUSTED Run as fully completed merely because some Findings exist. Completed execution with no favorable domain findings can still be SUCCESS; runtime failure is not a negative domain assertion.

### Analytical Computation and External Effects

Analytical computation and externally observable effects are distinct execution concerns. Successful production of an analytical artifact does not itself authorize an external action. Authorization to execute a Step does not automatically authorize repetition of its externally observable effects. Retry semantics must not imply automatic repetition of publication, notification, mutation, transaction, disclosure, or other external effects.

Already performed external effects cannot be undone merely by changing an analytical mandate, retrying, cancelling, or rerunning analytical work. Their history must remain attributable and auditable, including known uncertainty about the external outcome. ADR-047/048 now establish the conceptual authorization and outcome-safety responsibilities below; detailed prevention, repetition, reconciliation, and compensation mechanisms remain open.

[Outputs and External Actions](outputs-and-external-actions.md) distinguishes a prepared/versioned output, release authorization for its actual recipient/purpose, an action proposal, authorization, an execution attempt, observed response, and confirmed effect where available. A released artifact or accepted Resolution does not authorize sending/submitting it. Actual action requires sufficient current Host capability, permitted actor/delegated authority, operation, destination, purpose, scope, disclosure rights, resources, and applicable risk-based approval. Assisted, Supervised, and Autonomous Modes remain subject to the same boundary; policy may permit bounded predefined automatic actions. Approval cannot be generalized to unrelated recipients, destinations, operations, or materially changed content. ADR-039 external AI permission does not grant ADR-047 action authority.

Under [ADR-048](decisions/0048-external-action-outcomes-and-retry-safety.md), a timeout or technical failure does not prove absence of an external effect. Missing confirmation is distinct from confirmed failure or confirmed success; sending a request or local completion does not prove success. Consequential operations must not repeat blindly while prior effects are uncertain. Retry eligibility considers current authorization, actual execution context, risk, and possible duplicate/conflicting effects; verification, reconciliation, or authorized intervention may be needed before further action. Follow-up checks and remedial work also respect resource limits. Cancellation, withdrawal, and compensation are distinct operations, and stopping internal execution does not reverse external effects. Corrections or remedies retain attributable history.

**OPEN QUESTION:** Which idempotency, effect-verification/deduplication, transaction/delivery, compensation, external coordination, late-response, retry/backoff, reconciliation, and recovery-scheduling mechanisms realize ADR-047/048? The conceptual authorization, uncertain-outcome, and no-blind-repeat responsibilities are accepted; no universal delivery guarantee or retry algorithm is selected.

### Retry

A **Retry** is a new Execution Attempt of the same Analysis Step within the same Run. The Step's analytical purpose and genuine same-work execution context remain identifiable; each Attempt retains actual inputs, configuration, outputs, consumption, and failure context. A timeout does not erase the timed-out Attempt. A material change to analytical specification requires a new Run, not an undisclosed Retry. Authorized technical adaptation of other work remains separately attributable within the mandate.

```text
Run R1
  Step S4
    Attempt 1: TIMEOUT
    Attempt 2: SUCCESS
```

Retries may be automatic under Control Policy and budget limits; they do not automatically authorize repeated external effects. Late outputs or partial effects from earlier Attempts must remain attributable rather than be silently mistaken for the successful Attempt's output.

### Rerun

A **Rerun** creates a new Analysis Run. A new Run resulting from modification, extension, or rerun must explicitly retain its relationship to the earlier Run and reason, as well as Request and starting Plan context. It may use the same or different Pack versions, models, inputs, budgets, policies, and configurations. Both Runs and their outputs remain distinguishable and available subject to retention/access restrictions; a rerun must not overwrite the earlier execution history or automatically inherit Evaluation.

**OPEN QUESTION:** What detailed completion criteria, terminal-outcome precedence, retry/backoff algorithms, repeated-effect enforcement mechanisms, late-output handling, and validity assessment methods for internal reuse are appropriate? ADR-048 establishes conceptual external-action retry eligibility and uncertain-effect safety; no universal aggregation, delivery, retry, or reuse algorithm is selected.

### Structured Evidence and Uncertainty

[ADR-033](decisions/0033-structured-uncertainty-and-domain-extensions.md) establishes the common cross-domain semantic minimum for analytical outputs: identifiable supporting and contradictory Evidence where available; known missing/incomplete evidence and coverage; explicit assumptions; methodological and Source/processing limitations; relevant alternatives; and attribution/Provenance. Relevant context that is unknown, unavailable, or not applicable is made explicit rather than fabricated. This minimum is not a final set of fields or a required persisted uncertainty object.

The [Knowledge Architecture](knowledge-architecture.md#uncertainty) retains distinct extraction, identity, source reliability/modality, Evidence quality, domain, and Interpretation dimensions. Execution success, completeness, Evidence strength, review acceptance, and truth are not substitutes for those dimensions. Numbers require a defensible method and visible basis/limitations; a model's confidence label is not automatically calibrated probability.

Domain components can extend the minimum with suitable methods/metrics, such as ambiguous identity candidates, statistically justified measures, spatial/methodological limits, or forecast uncertainty and validation limits. The Core remains domain-neutral; these compatibility examples implement no specialized subsystem. Downstream consumption and reuse retain relevant uncertainty rather than silently discarding contradictions or converting unknowns into certainty. Detailed representation, extension compatibility, calibration/validation, and comparison protocols remain **OPEN QUESTION**; no universal confidence percentage or formula is required.

## Internal Reuse, Staleness, and Recomputation

**New Run does not mean recompute everything.** Runtime may reuse safe, valid prior inputs and intermediate artifacts without physically duplicating them: captured originals, OCR, deterministic parsing, embeddings, normalized records, resolved/proposed Entities, or other intermediates. Examples select no model, representation, storage product, or universally reusable artifact category. Prior identity decisions, uncertainty, and time context remain visible; reuse does not certify truth or current validity.

Reuse must be valid for the consuming mandate, actual inputs/versions, relevant configuration/dependencies, identity/temporal context, permissions, and usage/disclosure/retention restrictions. Provenance retains the original producer/Run/Attempt and identifies the consuming Run, actual reused artifact, and reuse decision/limitations. Reused output must not look freshly recomputed, and previous outputs must not be rewritten to fit the new analysis. Actual component/model/configuration lineage remains available even when computation is reused. ADR-029 requires dependency-aware assessment for the new analytical context; changed dependencies must not be hidden behind a reused artifact presented as current.

For users, a mandate-changing modification starts a new Run. Internally, Runtime determines what can be reused and what requires recomputation. Detailed stale propagation, cache/dependency invalidation, content hashing, and semantic reuse are internal concerns, not a normal user mental model. Significant limitations remain understandable when needed for a meaningful decision.

### Staleness and Downstream Invalidation

[ADR-029](decisions/0029-dependency-aware-stale-and-invalidation-semantics.md) defines the semantic consequences of dependency changes together with the new-Run boundary. Historical outputs remain immutable records of their original context. Changed upstream context must not delete, rewrite, or retroactively modify earlier Findings, Claims, Interpretations, derived artifacts, Step results, Evidence, or human decision history. Historical validity is attribution, not proof of analytical truth. This protection against analytical rewriting does not authorize continued content access or retention against applicable deletion requirements; ADR-040 separates historical integrity, accessibility, and physical retention.

Staleness is contextual: an artifact may be stale for future analytical use when a dependency relevant to its validity has changed. Examples include input/source versions, Entity Resolution, upstream Findings/Interpretations, Pack/component versions, analytical parameters, relevant human decisions, temporal context, or another semantically relevant dependency. These examples are not an exhaustive dependency contract; upstream outputs change through new artifacts/context, not mutation of historical outputs.

Propagation must follow relevant declared or reconstructable dependencies, not mere production order. Runtime must support distinguishing unaffected, potentially affected, and stale-for-reuse artifacts and identify recomputed/replacement outputs where required, without selecting a final status vocabulary or algorithm. Missing or uncertain dependency information remains visible and must not silently establish current validity.

Historical output records what was produced. Stale means unsafe to assume current for the intended later context. Superseded is an explicit replacement relationship for a defined scope. Invalid/failed execution is a runtime outcome. Staleness does not automatically mean supersession, execution failure, deletion, or universal falsehood; a later assessment does not retroactively fail a completed Run or collapse competing Interpretations.

When a material change creates a new linked Run, assess dependency relevance and compatibility with its mandate/execution context before reuse. The new Run does not invalidate everything automatically. Reuse of unaffected valid intermediates may continue; affected work may be recomputed as new outputs, left stale as historical material, or deferred with explicit incompleteness/currentness limitations. Recompute is not unconditional. Historical references may remain useful when identified as earlier-context material rather than substituted for current results.

Provenance must identify the dependency change that caused or may have caused staleness, downstream relationships, original producing Run/context, consuming analytical context, and what was reused, recomputed, potentially affected, left stale, or intentionally not recomputed with its reasons. Users may see an understandable impact summary; advanced inspection preserves precise dependency and history information.

### Dependency-Aware Recalculation Control

[ADR-034](decisions/0034-dependency-aware-recalculation-control.md) extends ADR-027/029. Dependency impact does not itself authorize computation. Runtime distinguishes detecting/reporting impact, assessing validity for reuse, deciding whether recomputation is necessary, authorizing a new Run when required, selecting compatible reusable work, and scheduling or deferring affected computation. Recalculation may be automatically initiated, proposed for approval, deferred, or explicitly requested under authorized policy; all routes retain contract validation, permissions/restrictions, Pack boundaries, Control Policy, and resource limits.

Material changes to relevant inputs, Entity Resolution or other downstream analytical decisions, or mandate require a new linked Run under ADR-024 even when initiation is automatic. Analytically immaterial adaptation already authorized by the mandate may remain in the Run under ADR-025. Recalculation does not silently become a Retry or an analytical Plan Revision. A new Run's consuming contracts and context determine whether earlier artifacts remain reusable; potentially affected or stale artifacts cannot silently appear current. Unknown dependencies remain visible rather than prove compatibility.

Recomputation is selective and not mandatory for every stale artifact. Affected work may be recomputed as new outputs, proposed, deferred, or intentionally omitted; unaffected valid work may be reused and historical results remain unchanged. Reasons and currentness/completeness limitations accompany each decision. Repeated changes must not cause uncontrolled cascading Runs or consumption; authority and resources constrain both Run creation and work. Avoid unnecessary recomputation and duplicated execution without selecting a coordination mechanism.

Provenance records the change/impact and known dependency gaps, effective contract and reuse-validity basis, recomputation need, authorization or refusal, reusable selection, deferred/omitted work and reasons, resource impact, original producing/consuming contexts, and linked Runs. Human summaries explain what changed, affected conclusions, reused work, and unresolved limitations; advanced inspection retains the precise dependency/history model.

```mermaid
flowchart TD
    CHANGE[Relevant dependency change] --> IMPACT[Assess impact and known dependency gaps]
    IMPACT --> VALID[Assess validity for intended reuse]
    VALID --> NEED[Determine affected work and recomputation need]
    NEED --> CONTROL[Policy / contract / permission / resource checks]
    CONTROL -->|defer or not authorized| LIMIT[Preserve history and disclose limitations]
    CONTROL -->|authorized material change| NEW[Validate new mandate / new linked Run]
    CONTROL -->|authorized within-mandate adaptation| SAME[Continue within existing Run]
    NEW --> SELECT[Select compatible reuse and affected work]
    SAME --> SELECT
    SELECT --> WORK[Schedule or defer / attributable new outputs]
    HISTORY[Original outputs and execution context remain unchanged] -. preserved throughout .-> IMPACT
```

This is a responsibility view, not a scheduler, mandatory serial implementation, or authority for input changes within an old mandate. Detailed propagation and recalculation mechanisms remain **OPEN QUESTION**: dependency representations, compatibility/validity methods, traversal and cache-invalidation algorithms, hashing/semantic reuse, exact triggers and approval thresholds, coordination of repeated changes, recomputation scheduling, and persistence/storage. Contract responsibilities, core invalidation semantics, and policy-controlled recalculation boundaries are accepted.

## Human Assessments and Workflow Resolutions

A Finding must remain immutable. Human review is not a mutable status on that Finding. Multiple humans may independently add Assessments; conflicting judgements retain their actor and basis. The model must support Assessment decisions **ACCEPT**, **REJECT**, **UNCERTAIN**, and **NEEDS_REVIEW** without treating these as execution or Evaluation statuses.

If an analyst changes their judgement, a new Assessment explicitly SUPERSEDES that analyst's earlier Assessment; the earlier artifact remains unchanged. One person's Assessment does not automatically supersede another person's independent judgement. Inputs and reasons considered in the assessment remain traceable, with disclosure restrictions intact.

A Resolution is separate from individual Assessments. It represents the currently authoritative organizational/workflow determination within an explicit policy and scope, not universal epistemic truth or a mutation of the Finding, Claim, Evidence, or Interpretation. The model must support **ACCEPTED**, **REJECTED**, **UNRESOLVED**, **DISPUTED**, and **SUPERSEDED**. Conflicting Assessments must not automatically collapse into a single truth or a majority result; they may be recorded as DISPUTED pending the governed process.

A later Resolution creates a new artifact that explicitly SUPERSEDES the earlier Resolution. The current determination is a policy-scoped view of this history. SUPERSEDED denotes that historical relation/state; it does not require rewriting the older Resolution. Parallel or disputed authority claims must remain visible until resolved under applicable policy.

```mermaid
flowchart TD
    F[Immutable Finding F4711] --> A1[Assessment A1: Analyst 1 REJECT]
    F --> A2[Assessment A2: Analyst 2 ACCEPT]
    F --> A3[Assessment A3: Analyst 3 UNCERTAIN]
    F --> A4[Assessment A4: Analyst 1 ACCEPT]
    A4 -. SUPERSEDES .-> A1
    A1 --> R1[Resolution R1: DISPUTED]
    A2 --> R1
    A3 --> R1
    A4 --> R2[Resolution R2 under authorized review policy]
    R2 -. SUPERSEDES .-> R1
```

Assessment and Resolution decisions retain actor/accountable authority, target Finding, Evidence and analytical inputs considered, rationale, scope, time, governing policy, and supersession history. A workflow's acceptance does not establish global truth, verify an entire Pack, grant permissions, or authorize publication by itself. It does not decide the still-open semantic boundary between Claim and Interpretation.

### Resolution Authority

Review/approval policy must support individual-user installations, small teams, organizations with formal review, role-based approval, multiple reviewers, and risk-dependent requirements. Roles may be used, but configurable policy determines actual authority; users do not all receive equal resolution powers.

For illustration, a low-risk Finding might require one reviewer, a high-risk Finding two reviewers and an approver, and external publication a senior approver. These are examples, not fixed roles, counts, thresholds, or a product-tier distinction. Resolution and external publication remain separate authorized decisions, and a permitted Resolution cannot bypass data rights or disclosure restrictions.

[Human Review and Collaboration](human-review-and-collaboration.md) extends this model through ADR-041/042/043 without replacing Finding Assessments or Resolutions. Review targets retain their specific criteria, decisions, and permissions; they need not become Findings. Independent concurrent reviews preserve each contribution and its considered context. Assignment, reassignment, deferral, or escalation of a review task does not confer acceptance, Resolution, release, or action authority. A reviewer may reconsider their own decision through attributable history without silently overwriting another contribution. Single-user operation requires no artificial team or mandatory multiple-reviewer approval.

Resolution authority follows applicable Host/organizational policy, workflow, scope, actor eligibility, and relevant risk. Policies may require one or several eligible reviewers or escalation; no mandatory roles/counts are selected. Disagreement, authority conflict, and insufficient approval remain distinct. AI may propose a Resolution or escalation within policy, without acquiring authority. A review decision does not verify a Pack/configuration, grant wider access, authorize release, or execute an external action.

**OPEN QUESTION:** How are reviewer identities/eligibility, risk thresholds, delegation/escalation, concurrent conflict handling, assignment/notification, competing scoped Resolutions, and policy precedence represented and enforced? The common review, independent collaboration, scoped authority, and correction boundaries are accepted in ADR-041 through ADR-044; detailed target-specific decisions, qualification models, and mechanisms remain open.

## v0.10 Operational Status, Recovery, and Updates

[Operations and Diagnostics](operations-and-diagnostics.md) separates operational health, failed/interrupted services, resources and recovery limitations from analytical completeness, evidential support, human review and Evaluation outcomes. A failed operational component does not invalidate independently completed artifacts automatically; partial-success, Run/Step/Attempt and budget semantics remain in force. Permitted summaries make blocked work, consumption and known limits understandable without exposing protected payloads/metadata or requiring raw telemetry. Diagnostic context may inform authorized Evaluation/reviewed test cases, but is distinct from mandatory analytical Provenance and cannot automatically transfer private data to development or community systems.

Self-hosted and offline operation require no mandatory central service, community synchronization, telemetry or private-data upload. Offline workflows may proceed only with the resources, data, models and capabilities actually available and authorized. Unavailable external AI, registries, updates, sources or other services remain real limitations under the effective contracts; local operation cannot falsely count dependent work as completed. Pack publication, local adoption or activation and Evaluation do not substitute for current Host grants.

[ADR-057](decisions/0057-controlled-recovery-and-updates.md) distinguishes known completed, incomplete, failed and interrupted work from uncertain external effects. Continuing or retrying work after interruption requires the same immutable mandate, current authorization/restrictions, validated contracts, relevant input/configuration context and resource limits. Compatible prior work may be reused under ADR-027/029/034 with its actual producing context; missing or unrecoverable context and dependency changes remain limitations. A material change to the analytical mandate or relevant configuration requires a new linked Run, while permitted analytically immaterial adaptation remains under ADR-025. Recovery cannot rewrite prior outcomes or silently replace actual versions.

Updates respect compatibility, dependencies and version context; a component replacement cannot silently change a started Run's analytical meaning. [ADR-050](decisions/0050-change-and-risk-based-re-evaluation.md) requires applicability assessment for prior Evaluation evidence without automatic verification transfer. Recovery never blindly replays externally consequential work whose prior effect is uncertain: ADR-048 verification, reconciliation or authorized intervention applies, with resources and current permissions governing follow-up/remedies too. Protected diagnostics, backups, history and recovery context remain subject to access, retention, revocation and deletion requirements. No universal restoration, rollback or effect reversal is promised; restart, coordination, persistence and update mechanisms remain open.

## Mandatory Provenance Requirements

The mandatory core must make it possible to reconstruct how a result was produced. Optional detailed or forensic levels may retain additional data, but may not remove the mandatory context. These requirements are conceptual references and relationships, not a final record schema, ID format, or fingerprint algorithm.

| Mandatory execution context | Requirement |
| --- | --- |
| Analysis Run / Analysis Plan | Run identity, starting validated Plan and immutable mandate, prior-Run relationships, Request/goal, actual input/configuration/policy/resource context, and authorized execution adaptations |
| Analysis Step / Execution Attempt | Work unit, dependencies, each actual Attempt, governing mandate and actual execution context, execution status, reasons, and timestamps |
| Actor or Component / Component Version | Who or what proposed, validated, executed, intervened, or decided, and the version/configuration actually used |
| Intelligence Pack / Pack Version | Identity and exact version for each Pack contribution, including composition and extensions; non-Pack work is identified explicitly |
| Input References / Output References / Evidence References | Actual inputs, produced artifacts, relevant original-location Evidence, and links between them; absence or restricted access is explicit |
| Configuration Fingerprint | A stable reference distinguishing effective execution configurations; it supplements identifiable configuration context, not merely an opaque value |
| Policy / permissions / budgets | Applicable policy and grants, validation/approval decisions, limits, consumption, and reasons for reduced or blocked scope |
| Decisions and history | AI recommendations, Runtime checks, policy outcomes, human edits/reviews, execution adaptations, modification/extension decisions, supersession, retries, reuse decisions, and new-Run relationships |
| Dependency/currentness context | Relevant dependency changes and downstream relationships, original producing and consuming contexts, reuse/recomputation decisions, stale/potentially affected work, and reasons for deferred or omitted recomputation |
| Effective contract / partial-input context | Specification origins/versions, proposed task requirements, validation, actual admissibility/consumption basis, missing/conditional inputs, accepted partial use, hypotheses, blocked or unexecuted alternatives, and limitations |
| Coverage / uncertainty / recalculation control | Intended versus completed analytical dimensions, structured support/gaps/assumptions, dependency knowledge limits, impact/reuse/need/authority/scheduling decisions, and resource consequences |

For AI-based execution, additionally retain at least **Model Identity**, **Model Version**, **Prompt or Prompt-Template Identity**, **Context References**, and **Tool Outputs / Tool References**, alongside actual configuration. Versioned prompt/template references and the context actually supplied must be distinguishable from a later edited template. Actual provider/parameters remain required where needed by the existing Evaluation configuration scope; required/preferred capabilities or recommended models cannot substitute for the actual execution record.

| Provenance concern | What it reconstructs |
| --- | --- |
| Evidence provenance | Assertion-to-original-location support, contradiction, qualification, or context through captured content and Source origin |
| Analytical provenance | How inputs, Claims, Findings, rules, Pack outputs, assumptions, identity/time context, and Interpretations led to a result |
| Execution provenance | Which Run/starting Plan/mandate, execution adaptation, Step/Attempt, component, model, prompt/context, tool interaction, policy, status, timing, and budget produced it |
| Human decision provenance | Who assessed, edited, approved, rejected, intervened, or resolved; under which authority, with which inputs, and what supersession history |

An authorized auditor must be able to follow Finding → producing Pack/component → Attempt → Step → starting Plan/mandate and actual execution context → Run, then inspect inputs, rules/prompts/context, tools, Evidence, validation, and resource/authority decisions to the extent permitted by applicable access, disclosure, retention, and deletion restrictions. Protected or unavailable context and its audit/reconstruction consequences must be acknowledged in an authorized form rather than hidden or disclosed through metadata. Human Assessments and scoped Resolutions add separate attributed judgement; they must not be presented as AI output or Core truth. Runtime validation and policy decisions likewise remain distinguishable from analytical judgement.

Auditability requires reconstructability of decisions, inputs, authority, configuration, execution history, and known limitations; it does not require deterministic reproduction of every analytical or AI-generated output. Sufficient Provenance must explain how and under which authority a result was produced. Auditability must not be falsely described as deterministic reproducibility. Configuration fingerprints alone are insufficient if the underlying execution context cannot be meaningfully reconstructed.

Exact replay may be impossible because of non-deterministic models, unavailable external services, changed third-party state, deleted/restricted data, or unavailable historical model versions. Inability to reproduce an output exactly and the known reasons must be visible rather than hidden.

The mandatory core does not require every raw intermediate payload to be retained forever. Versioned references and sufficient descriptive context must preserve attribution and the execution path under applicable access, usage, disclosure, and retention constraints. Missing, deleted, inaccessible, or incompletely retained payloads and their effects on audit/reproduction must be disclosed; dangling references or a fingerprint alone must not be presented as full reproducibility. Exact replay of non-deterministic AI is not promised. Privacy, retained proprietary logic, rights, and deletion limits do not justify hiding that limitation or removing the required decision history silently.

**OPEN QUESTION:** What audit retention periods, reproducibility tiers, optional forensic logging/detail levels, protected audit access, configuration/prompt reference representations, and reproducibility guarantees are feasible across deployments? No persistence architecture, fingerprint mechanism, or permanent raw-payload retention requirement is selected.

## Hypothetical EU Funding Run

1. A Request asks about funding an energy-efficient production facility in Germany. The AI Planner proposes EU Funding Base, Germany Funding, Energy Efficiency, and Private Funding Consultancy Steps, with inputs, expected benefits, dependencies, and estimated consumption. General Intelligence is included only if useful and selected; default does not mean always active.
2. An authorized human inspects the purpose, Packs/scope, important services/permissions, resource ranges, and limitations and edits relevant Draft choices; technical detail remains optionally inspectable. Runtime validation checks dependencies, compatibility, required AI capabilities, data/service grants, safety, Control Policy, and budgets. Required approvals precede the validated Plan and new Run R1.
3. Knowledge Extraction proposes Claims and Evidence links under active Pack specifications, execution contract, and host policy. Funding/national/energy Steps generate separate outputs; private ranking consumes them without modifying Community Pack artifacts. Claim persistence responsibility remains open.
4. The Germany Step times out. A policy-permitted Retry records another Attempt. If it still fails, independent successful work is retained, dependent ranking reports its input limitation, and the result exposes the missing national-analysis dimension as partial success or the applicable termination outcome.
5. A Finding suggests a regional programme. If exploring it was already covered by selected Packs, mandate, permissions, and resource policy, validated internal Steps can continue within R1. If it needs broader scope or another Pack beyond those boundaries, AI explains an extension. Authorized acceptance creates a new linked Run; R1 stops or completes in its actual state. Budget exhaustion remains visible instead of silently narrowing the mandate.
6. Two analysts disagree about a Finding's eligibility Interpretation. Independent Assessments remain visible and a scoped Resolution may be DISPUTED. Later authorized reconsideration creates a superseding Assessment or Resolution, leaving the history intact. No decision declares funding approval or rewrites source assertions.
7. Relevant new guidelines, changed analytical judgement, or a new Pack selection motivate a new linked Run. R1 remains attached to its original mandate, inputs, Attempts, outputs, and decisions. If programme conditions changed, earlier eligibility/ranking outputs may be stale for the new analysis, while unaffected company-input/OCR artifacts may remain reusable. Dependency relevance determines selective reuse or recomputation; earlier recommendations and review history remain unchanged and any deferred current analysis is disclosed. Evaluation comparisons identify the actual configuration and omissions of each Run; private project data and proprietary algorithms are not automatically published.

## Additional Hypothetical Contract Examples

### Example A – Partial Inputs

An EU Funding eligibility Step requires the applicant's size category, while optional energy-consumption data is available. The effective contract prohibits a definitive eligibility conclusion without the required category. That dependent conclusion is blocked/deferred; available optional data does not satisfy the requirement. Independent programme analysis can continue. If the validated contract permits scenario comparison by possible size category, it may produce explicitly conditional Interpretations rather than verified eligibility. The result explains the missing fact, scenarios and assumptions, work performed, blocked eligibility decision, and limits on ranking/downstream use. No missing value becomes an exclusion fact or a silently reduced mandate. [ADR-030/031/032](decisions/README.md#architecture-v07-dependency-uncertainty-and-recalculation-decisions) govern these distinctions.

### Example B – Ambiguous Evidence

Corporate-network analysis finds two plausible identity matches for “J. Smith”. Each candidate retains matching signals, supporting and contradictory Evidence, missing discriminating information, and producer/review context. Where the contract permits, two hypothetical Relationship views and Interpretations remain attributable to their distinct identity assumptions; neither becomes an accepted merge or unverified single truth. A downstream Step requiring an accepted identity cannot substitute either hypothesis without a contract allowance. Human Assessments/identity review retain separate history, and no unsupported numerical probability is invented. [ADR-033](decisions/0033-structured-uncertainty-and-domain-extensions.md) extends the existing reversible Entity Resolution model.

### Example C – Dependency Change

After Run R1, new Evidence leads to a revised Entity Resolution decision. Projections and network conclusions using that decision are assessed as potentially affected or stale for the new consuming context; independent funding-programme extraction need not be affected. Dependency gaps remain explicit. Authorized downstream recalculation that uses the materially changed identity decision creates linked Run R2; compatible unchanged extraction may be reused under its contracts and restrictions. R2 produces new attributable projections/Interpretations or discloses deferred work. R1's outputs, identity context, Assessments, and Resolutions remain unchanged; staleness alone neither supersedes nor retroactively fails them. [ADR-034](decisions/0034-dependency-aware-recalculation-control.md) controls execution while ADR-029 preserves historical/currentness distinctions.

### Example D – New Run Boundary

An AI proposes a new external register or another funding Pack outside the accepted mandate. Its proposal explains the analytical benefit, new dependencies, data/service permissions, and resource uncertainty. Useful additional evidence does not authorize access or waive contracts. Acceptance by an authorized human or policy-controlled authority requires validation of a new mandate and linked Run, with the earlier Run stopped/completed in its actual state. It cannot be an in-Run analytical Plan Revision, Retry, or hidden partial-input fallback. The new Run may reuse valid previous work without claiming fresh computation. [ADR-031](decisions/0031-adaptive-partial-input-execution.md) preserves ADR-024/025's boundary.

## Architectural Consistency Review and Future Decisions

Historical v0.5 remains the accepted state recorded in ADR-009 through ADR-022 and the unchanged `docs/architecture-v0.5` branch. v0.6 applicability is explicit in ADR-023 through ADR-029 and the [ADR index](decisions/README.md). ADR-030 through ADR-034 extend that current model; the nine owner decisions are mapped individually above. ADR-001 through ADR-029 remain unchanged. Conflicting historical in-Run analytical Plan Revision clauses remain partially superseded, not silently rewritten. Run identity/history, Retry/Attempt separation, non-destructive Pack output, partial outcomes, mandatory Provenance, separate Assessments/Resolutions, and configurable autonomy remain intact.

The Core is not a truth authority. Claim/Evidence meaning, heterogeneous original locations, Claim-grounded Relationships/Events, reversible Entity Resolution, multidimensional uncertainty, competing Interpretations, Pack identity/version, independent composition Evaluation, provider-independent AI capabilities, and private-by-default contribution remain unchanged. Claim-writing responsibilities are still OPEN QUESTION. Simple human presentation does not remove auditability or hide completeness, permissions, or important analytical limitations.

The high-level new-Run boundary and contextual stale/downstream semantics remain decided in ADR-024/029. v0.7 resolves conceptual dependency/output-contract authority, partial-input response boundaries, separate completeness/outcome dimensions, the common uncertainty minimum and domain extensions, and policy-controlled recalculation responsibilities. No material mandate change may remain inside a Run; within-mandate adaptation remains possible. Missing/invalid/uncertain inputs cannot silently become valid, complete, or negative evidence. Reuse requires compatible dependencies, context, contracts, and permissions; recalculation creates attributable new outputs rather than rewriting history. Stale, superseded, failed, and historical remain distinct. No universal calibrated confidence or completeness score is introduced.

All relevant adaptations, partial results, assumptions, reuse/recomputation/deferral decisions, authority, and resource impact remain Provenance-tracked. Packs and AI cannot weaken binding contracts or override policies; modality independence, distinct knowledge/review artifacts, and simple human presentation remain in force. No conflict with the retained scope of ADR-001 through ADR-029 is introduced. Earlier Non-Decisions about contracts/recalculation are narrowed only by the explicitly accepted v0.7 scope and applicability index.

### v0.7 Acceptance Review

| Check | Consistency result |
| --- | --- |
| 1. Nine accepted decisions | Each maps explicitly to ADR-030 through ADR-034 in the traceability table |
| 2. Earlier decisions | ADR-001 through ADR-029 remain unchanged; their current accepted constraints are preserved and extended |
| 3. Run outcomes | SUCCESS, PARTIAL_SUCCESS, FAILED, CANCELLED, and BUDGET_EXHAUSTED are retained |
| 4. Immutable mandate | Material analytical changes require authorized new linked Runs |
| 5. Adaptive execution | Contract-validated, authorized within-mandate alternatives remain possible |
| 6. Missing or uncertain input | Cannot silently become valid/complete input or evidence of absence |
| 7. Numerical uncertainty | No universal calibrated probability is assumed; numbers require a defensible method |
| 8. Historical outputs | Recalculation produces new outputs and never overwrites earlier artifacts |
| 9. Currentness distinctions | Contextual stale, explicit supersession, execution failure, and historical output remain separate |
| 10. Reuse | Requires compatible relevant dependencies, consuming contract/context, permissions, and restrictions |
| 11. Provenance | Adaptations, partial results, reuse, recalculation, authority, reasons, and resource impact are attributable |
| 12. Pack authority | Specifications and proposals cannot weaken binding contracts or override restrictions |
| 13. Modality independence | Contracts accommodate document, structured, media, knowledge, and derived inputs without implementing specialized domains |
| 14. Human model | Users can understand coverage/impact/limitations without inspecting dependency graphs |
| 15. Non-goals | No implementation technology, detailed schema/API, commercial price, product tier, or business/licensing choice is selected |

Remaining **OPEN QUESTIONS** concern concrete identity/authorization models, detailed restriction representations, cross-boundary/multi-user isolation, external-provider agreements/transfer mechanisms and domain-specific compliance, detailed revocation/deletion procedures and audit-data lifecycle, retrieval planning/ranking/indexing/query algorithms, mandate representation/borderline materiality, detailed contract representations/compatibility and task-specific partial/output criteria, uncertainty extension/calibration/comparison protocols, concurrent/in-flight intervention, retry/idempotency/external-effect mechanisms, detailed resource accounting/reservations, policy precedence, detailed target-specific review governance/eligibility and escalation mechanisms, audit retention, storage/retrieval technologies, dependency/propagation and semantic reuse algorithms, cache invalidation mechanisms, exact recalculation triggers/approval thresholds, repeated-change coordination, and recomputation scheduling. Claim creation authority and knowledge schemas remain open. Commercial pricing and business-model questions remain outside this revision. Unresolved mechanisms cannot justify analytical Plan Revisions inside a started Run or unvalidated input consumption.

The [Architecture Roadmap](architecture-roadmap.md) continues broader platform coverage before detailed design; this pass does not resolve the remaining runtime mechanisms.

No application code, database, graph/vector/search technology, programming language, framework, AI/cloud provider, queue, storage product, schema, API, deployment technology, licensing decision, pricing, or business model is introduced.

## Accepted Storage Extension

[ADR-061](decisions/0061-persistence-backup-and-deletion-lifecycle.md) defines atomic persistence, interruption reconciliation and durable resource accounting without changing mandate, Attempt or external-effect semantics. The [focused coverage review](storage-architecture-review.md#formal-acceptance-and-consistency-verification) records formal acceptance of ADR-058 through ADR-061, consistency with earlier accepted decisions and bounded MVP1-08 Draft PR #21, and remaining profile choices and verification. These accepted responsibilities preserve this reference's OPEN QUESTIONS and existing semantics. This acceptance changes documentation only; it establishes no production durability, cloud readiness, secure deletion or multi-user isolation, and starts no MVP1-09 work.
