# Analysis Runtime and Orchestration – Architecture v0.5

## Scope and Normative Language

Architecture v0.5 defines how an analysis is planned, validated, executed, supervised, modified, retried, budgeted, reviewed, and traced. It extends the [Knowledge Architecture](knowledge-architecture.md), [Intelligence Pack Model](intelligence-pack-model.md), and [Source Ingestion and Document Processing](source-ingestion-and-document-processing.md). It does not implement a Runtime or select technologies, schemas, interfaces, storage, scheduling algorithms, or deployment arrangements.

**Must** states a normative architectural constraint. **Should** states recommended behavior, including Supervised Mode as the recommended default. Examples illustrate configurable policies, not universal deployment settings. The accepted decisions below establish the model; OPEN QUESTIONS identify the remaining contracts and mechanisms.

## Architecture Decisions

The repository's sequential ADR convention is retained. ADR-009 through ADR-022 record all fourteen accepted v0.5 decisions, with AR-05 references matching this revision's decision list. Each ADR explicitly records context, decision, rationale, consequences, related concepts, and Non-Decisions. Acceptance is limited to the stated conceptual decision.

| v0.5 reference | Accepted decision | Architectural constraint |
| --- | --- | --- |
| AR-05-01 | [ADR-009: Analysis Run semantics](decisions/0009-analysis-run-semantics.md) | The initial Run definition is immutable; history and validated revisions evolve append-only; rerunning creates a new Run |
| AR-05-02 | [ADR-010: Dependency-graph execution](decisions/0010-dependency-graph-execution.md) | Analysis Steps form an Execution Graph supporting dependencies, parallelism, branching, and controlled expansion |
| AR-05-03 | [ADR-011: Hybrid planning authority](decisions/0011-hybrid-planning-authority.md) | AI proposes; Runtime validation checks deterministic constraints and applicable authority |
| AR-05-04 | [ADR-012: Non-destructive Pack composition](decisions/0012-non-destructive-pack-composition.md) | Each Pack produces attributable, append-only outputs without overwriting another Pack's artifacts |
| AR-05-05 | [ADR-013: Partial-success execution semantics](decisions/0013-partial-success-execution-semantics.md) | Successful work survives other Step failures; results expose completeness and omissions |
| AR-05-06 | [ADR-014: Retry and Rerun separation](decisions/0014-retry-and-rerun-separation.md) | Retry adds an Attempt to the same Step and Run; Rerun creates a new Run; history is preserved |
| AR-05-07 | [ADR-015: Budget as a first-class runtime constraint](decisions/0015-budget-as-a-first-class-runtime-constraint.md) | Planning considers budgets, Runtime enforces hard limits, and reductions are visible |
| AR-05-08 | [ADR-016: Mandatory provenance core](decisions/0016-mandatory-provenance-core.md) | Mandatory execution, analytical, Evidence, AI, and human-decision context supports reconstruction |
| AR-05-09 | [ADR-017: Controlled dynamic plan expansion](decisions/0017-controlled-dynamic-plan-expansion.md) | Proposed additions pass validation and required approval within bounded expansion policies |
| AR-05-10 | [ADR-018: Human-editable AI plans](decisions/0018-human-editable-ai-plans.md) | AI Plans are explainable Draft Plans editable by authorized humans before execution |
| AR-05-11 | [ADR-019: Human intervention during execution](decisions/0019-human-intervention-during-execution.md) | Authorized interventions are recorded; plan changes create explicit validated Plan Revisions |
| AR-05-12 | [ADR-020: Policy-controlled autonomy](decisions/0020-policy-controlled-autonomy.md) | Assisted, Supervised, and Autonomous Modes are policy-controlled; AI has no inherent authority |
| AR-05-13 | [ADR-021: Separate human Assessments from Findings](decisions/0021-separate-human-assessments-from-findings.md) | Independent, append-only Assessments never rewrite immutable Findings or earlier Assessments |
| AR-05-14 | [ADR-022: Explicit Resolution and configurable resolution authority](decisions/0022-explicit-resolution-and-configurable-resolution-authority.md) | Scoped Resolutions are distinct from Assessments, governed by policy, and append-only |

## Normative Architecture Principles

**No mutable single truth.** Open Intelligence must not represent analytical knowledge as one mutable final truth. Evidence, machine-generated Findings, derived Interpretations, human Assessments, and organizational/workflow Resolutions remain separate artifacts with independent identity, Provenance, authority, and lifecycle. They may reference one another; they are not mandatory successive stages or interchangeable truth statuses. The Core remains a manager of knowledge and history, not a truth authority.

**Provenance over replacement.** New Evidence, Pack output, AI Interpretation, human Assessment, or organizational Resolution must not erase prior analytical history. Changes use new artifacts, explicit relationships, revisions, or SUPERSEDES semantics. Supersession records scope and history; it does not delete competing evidence-backed assertions.

**Human authority is explicit.** AI may recommend plans, Packs, Steps, models, and further analysis, and may execute when authorized. Execution authority is determined by the human operator, applicable permissions, Runtime validation, and the configured Control Policy. Human decisions, AI decisions, Runtime decisions, and policy decisions must all be Provenance-tracked. Human edits cannot grant rights the actor does not possess; a Pack cannot grant permissions to itself.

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
| Analysis Run | One execution instance whose immutable initial definition identifies a specific validated Plan, inputs, configuration, Intelligence Packs, AI components, policies, and budgets; execution history and validated revisions evolve append-only |
| Execution Graph | The Run's dependency-aware view of planned and validated executable work, including controlled additions and unexecuted branches |
| Analysis Step | An identified executable unit with defined purpose, dependencies, input/output expectations, executing Pack/component, constraints, and plan context |
| Execution Attempt | One actual attempt to execute a Step, with actual inputs, component/configuration, timing, status, resource usage, outputs, and failure context |
| Plan Revision | An explicit proposed modification linked to the prior Plan/version and validation outcome; each validated revision has an explicit effective boundary identifying the work it governs |
| Control Policy / Autonomy Policy | The configured authority boundaries for planning, execution, expansion, intervention, and escalation; these names describe the same policy concern |
| Finding | An immutable analytical output stating an observation, candidate conclusion, detected issue, or derived result, with producer and input references; it is not automatically a factual Claim |
| Assessment | An independent human judgement about a Finding, with actor, decision, rationale/context, time, and optional supersession reference |
| Resolution | An explicit organizational or workflow determination about a Finding, with governing authority, scope, considered Assessments, rationale, and history |

A Finding may reference Claims, Evidence, an Interpretation, or a proposal. It must state what it represents and its support or limitations. It does not replace Claim or Interpretation, introduce an obligatory intermediate knowledge layer, or decide when a derived result becomes a Claim. **OPEN QUESTION:** Which Packs or components may create Claims, and under what extraction, derivation, refinement, and review responsibilities? Existing alternatives in the Knowledge Architecture remain unresolved.

Source still means information origin/Provenance context. Captured original means concrete acquired or observed content/version; Document is the document-oriented form. Inputs may instead reference structured records, media locations, or compound parts. Plans and Attempts identify actual versions and original-location context without introducing a universal resource or locator schema.

### Run Identity, Immutability, and Evolving Execution

The initial Analysis Run definition is immutable and must reference the exact validated Plan and starting execution context. A re-execution of the same question or Plan creates a new Run, even when all settings are unchanged. A Request may therefore lead to multiple Plans and Runs.

Execution history evolves append-only within the Run: Attempts, execution events, outputs, interventions, budget authorizations, and validated Plan Revisions may be appended. The initial definition, earlier Plan states, and earlier execution contexts are never rewritten; each Step/Attempt identifies its governing validated Plan state and execution context. Current execution state is a derived view over preserved history, not a replacement of past records.

A validated revision may add work or change authorized future work within the same Run. It must explicitly identify newly introduced inputs, Pack versions, models, configuration, policies, or budget authorization; these do not retroactively change the Run's original definition or earlier Attempts. Re-executing already completed work as a new analysis is a Rerun. Changing a Step's analytical meaning or configuration is not silently treated as a Retry: the revised work and its relationship to earlier work must be explicit.

Every validated Plan Revision must have an explicit effective boundary. It must be possible to determine which Steps and Attempts remain governed by the previous Plan state and which not-yet-executed or newly introduced work is governed by the revised state. Completed Attempts retain their original execution context and Provenance. This requirement identifies applicable context without selecting a transaction protocol, timestamp algorithm, graph-versioning implementation, Step identity/version schema, or locking/concurrency mechanism.

**OPEN QUESTION:** What detailed boundary distinguishes an in-Run revision of future work from a change that requires a new Run, and how are revised Step identities and dependent outputs represented? The non-replacement and Retry/Rerun distinctions are already accepted.

## Planning, Validation, and Explainability

```mermaid
flowchart TD
    REQ[Analysis Request / user goal] --> PL[AI Planner or human planning]
    PL --> D[Draft Analysis Plan]
    D --> V[Runtime validation]
    V --> H[Human Review / Control Policy evaluation]
    H -->|edits or unmet conditions| D
    H -->|checks and required approvals satisfied| VP[Validated Analysis Plan]
    VP -->|initial execution| RUN[Analysis Run / Execution Graph]
    H -->|revision checks and required approvals satisfied| REV[Validated Plan Revision]
    REV -->|governs subsequent work| RUN
    V -->|invalid or missing authority| D
    RUN --> STEP[Analysis Step]
    STEP --> ATT[Execution Attempt]
    ATT --> OUT[Attributable Findings / Interpretations / Evidence references]
    OUT --> AS[Independent human Assessments]
    AS --> RS[Scoped Resolution under review policy]
    RUN --> PRO[Dynamic Step or Pack proposal]
    PRO --> RD[Draft Plan Revision]
    RD --> V
    CROSS[Budgets / permissions / Control Policy / Provenance] -. constrains and accompanies .-> V
    CROSS -. constrains and accompanies .-> RUN
    CROSS -. constrains and accompanies .-> RS
```

This diagram describes responsibilities, not a fixed technical pipeline. Human inspection or editing can precede initial Runtime validation, and any edit requires revalidation. A Plan becomes validated only after all applicable deterministic checks, policy evaluation, and required human approvals are satisfied. An AI explanation or a human approval cannot replace Runtime checks. Humans may also author Plans without AI.

The Runtime must validate at least declared Pack dependencies, component compatibility, required AI capabilities, user permissions, data-access permissions, external-service permissions, budget constraints, Control Policy, and runtime safety constraints. Validation determines whether proposed work is admissible under known constraints, not whether its conclusions will be true. Missing information or denied permissions must be visible; validation must not silently assume a missing grant. Actual execution remains subject to applicable grants and hard limits, including changes since validation.

Authorized humans must be able to inspect and edit selected Packs and relevant versions, Steps, AI models/components, data sources, external services, budget, analysis depth, priorities, optional branches, and permissions/execution constraints before execution. A human may request or restrict a capability, but granting it remains subject to that actor's authority and host policy. Editing capabilities does not prescribe a Plan Builder UI.

For each AI-selected Pack or significant Step, explain why it was selected, which goal/requirement triggered it, expected outputs, dependencies, estimated cost, and expected analytical benefit. Significant automatic model selections and dynamic additions retain equivalent explanation. Estimates identify assumptions and uncertainty; Runtime enforcement uses actual consumption and current authorized limits. Pack selection algorithms and cost/benefit estimation methods remain OPEN QUESTION.

## Execution Graph and Runtime Behavior

Each Run must use a dependency-aware Execution Graph rather than assume that the Knowledge Architecture's conceptual location chain is a linear execution pipeline. The graph must support sequential and parallel work, branching, dependencies, fan-out/fan-in, dynamically proposed additions, and partial execution. An Analysis Step is the executable unit; an Execution Attempt records each actual execution of that unit.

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
    BR -->|proposal only| CHECK[Dependency / permission / policy / budget validation]
    CHECK --> APPROVE[Human approval if required]
    APPROVE --> REV[Validated Plan Revision / additional Step]
    RANK --> REPORT[Interpretation / completeness report]
    REV --> REPORT
```

This hypothetical composition demonstrates parallel branches and fan-in, not a requirement to run every Pack or block every result on all branches. Whether a Step requires all predecessors, can use partial inputs, or is optional must be explicit in the Plan. Conditional paths and unexecuted branches remain visible. The graph's representation, scheduling, and dependency-evaluation algorithms are not selected.

Runtime execution mediates actual Pack, AI component, and tool use within granted capabilities. Source documents, prompts, Pack content, extracted data, and tool responses remain inputs, never privileged system instructions. Private/proprietary Packs have no inherent trust advantage; public Packs and AI-generated extensions have no automatic execution rights. Supervised or Autonomous execution does not authorize external publication, disclosure, or other actions beyond explicit grants.

### Non-destructive Pack Outputs

Each Pack must produce its own attributable outputs retaining Pack identity and Pack version, producing component/model/configuration, inputs, and applicable Evidence references. Packs may consume/reference prior outputs, support or contradict findings, derive new findings, and produce Interpretations across multiple prior outputs. They must not destructively modify or overwrite another Pack's outputs, combine them into an unexplained mutable final truth, or erase disagreement.

Comparison, consolidation, and private ranking are new attributable artifacts with explicit inputs and assumptions. AI capability requirements remain vendor-independent where possible; actual model identity/version and configuration are recorded. Composition still requires independent scoped Evaluation of absolute performance and marginal change; compatibility and Runtime success do not prove quality. Production of output artifacts does not grant universal permission to persist Claims or validate Evidence.

### Controlled Dynamic Expansion

AI or rule-based components may propose additional Steps or Packs when new findings justify them. A proposal must retain the triggering Finding, reason, intended goal, expected outputs/benefit, dependencies, Pack/component versions, requested capabilities, and budget/resource impact. Proposal is distinct from approval or execution, even in Autonomous Mode.

Before execution, the proposal must pass dependency and compatibility validation, permission and policy validation, budget validation, and human approval where required. The resulting validated Plan Revision must identify added work and effective constraints. Permission to use one Pack does not automatically cover another Pack, model, service, input, or optional branch.

Configurable limits and policies must bound expansion, including recursive proposals, graph growth, repeated expansion, and consumption. AI cannot grant itself a larger budget or broader authority. Refused, deferred, or blocked proposals and their reasons remain traceable and appear in completeness context when relevant.

## Human Control Model

### Intervention and Plan Revisions

Authorized humans must be able to pause, resume, cancel, skip a Step, add a Step, add a Pack, reject a proposed Pack, change selected parameters, and approve/reject dynamic expansion. Budget changes may be supported within authorization limits. These capabilities remain subject to permissions, current execution state, and validation; an intervention cannot retroactively undo an external action or rewrite a completed output.

Each execution-time plan change must create an explicit Plan Revision retaining the previous Plan/version, modification, actor, timestamp, reason if supplied, and resulting validation outcome and validated Plan state where accepted. Each validated revision must retain the explicit effective boundary described above, distinguishing prior-context work from work governed by the revised Plan state; it cannot retroactively change completed Attempts. Rejected revisions remain distinguishable from effective revisions. Pause/resume/cancel actions and other control decisions also retain actor, timing, applicable authority, and affected work, whether or not they change the Plan.

Resume continues the same Run without erasing earlier Attempts. Work not yet attempted can start after resume; a repeated execution of a failed Step is a new Attempt under Retry rules. Parameter changes or added Packs affect explicitly identified future work; existing artifacts remain attached to the context that produced them. Any deliberate reduction of scope remains visible relative to the original goal and prior Plan, even if the revised work succeeds.

**OPEN QUESTION:** How are in-flight work, cancellation propagation, concurrent interventions, safe pause/resume points, and consequences of already performed external actions coordinated? No intervention protocol or transactional mechanism is selected.

### Configurable Autonomy

| Mode | Conceptual authority |
| --- | --- |
| Assisted Mode | AI proposes actions; human approval is required for significant planning and execution decisions |
| Supervised Mode | AI and Runtime may act automatically within explicitly defined trusted boundaries; recommended default |
| Autonomous Mode | Planning and execution may proceed automatically within predefined policies and hard limits |

All modes preserve the mandatory Provenance core, host-granted permissions, deterministic validation, budget enforcement, and bounded expansion. Autonomy is policy-controlled, not an inherent AI privilege. A deployment can choose its mode and decision boundaries; the model does not impose one global authority level.

A typical Supervised policy might allow trusted Packs and permitted Retries automatically while requiring approval for new/untrusted Packs, budget increases, or external API access. Trust is scoped by Provenance, Evaluation, review, execution characteristics, and permissions, not public/private visibility. Prior explicit authorization can define an external-service boundary; the example does not require a new prompt for every previously authorized API call. Approval requirements do not substitute for service/data-access grants.

**OPEN QUESTION:** Which actions count as significant, how are trusted boundaries described, and how do operator, administrator, organization, and task policies combine? Final policy representations and conflict rules remain undecided.

## Budget Model

Budget is a first-class part of the Run and must influence planning before execution. Conceptual dimensions include monetary cost, token usage, wall-clock time, compute consumption, external API calls, model-call count, and optionally storage or other resource limits. These dimensions are distinct; no universal conversion formula is introduced.

The Runtime must enforce authorized hard limits during execution, including across parallel work, Retries, and expansion. A planner's estimate is not a guarantee or a grant to exceed limits. Expected versus observed consumption, exhausted dimensions, and the affected work must be traceable. Runtime may continue work only where applicable policies and remaining limits permit it; otherwise it must stop or defer affected work and report why.

Budget-driven reductions of scope, analysis depth, model quality, source coverage, or execution breadth must be explicitly recorded and visible to the user. They must not silently downgrade quality or make a narrower analysis appear complete for the original Request. Proposed reductions affecting the Plan require a validated revision and any required human approval. Changes cannot waive a Pack's required capabilities; model/configuration changes identify the actual revised context and Evaluation limitations.

Authorized budget increases retain the original budget, the change, actor/authority, timing, and effective Plan Revision or authorization reference. AI cannot increase its own limit. Prior consumed resources and unsuccessful Attempts still count in the disclosed history; retrying or resuming does not erase consumption.

**OPEN QUESTION:** How are estimates, shared/parallel budget accounting, reservations, late external usage reports, and hard-limit enforcement represented and coordinated? No accounting algorithm, billing model, or technical enforcement mechanism is selected.

## Failure Semantics, Completeness, Retry, and Rerun

Run, Step, and Attempt status are separate. Execution status describes work performed, not Claim truth, Finding acceptance, Pack verification, or workflow Resolution.

| Required Run outcome | Meaning |
| --- | --- |
| SUCCESS | Work required by the effective validated Plan completed successfully; original-goal limitations and prior scope reductions remain visible |
| PARTIAL_SUCCESS | Some useful intended work succeeded while other intended dimensions remain unsuccessful or incomplete |
| FAILED | The Run could not deliver a usable analysis under its declared completion requirements; successful intermediate work is still retained |
| CANCELLED | Authorized cancellation terminated execution; completed and partial outputs remain identifiable |
| BUDGET_EXHAUSTED | An applicable hard budget limit prevented completion; successful work and missing dimensions remain visible |

Individual Steps and Attempts must have their own status and reason history. At minimum distinguish success, failure, timeout, cancellation, skipped work, blocked dependencies/permissions/budget, and work never executed where applicable. Waiting, running, and paused work must be distinguishable from terminal outcomes. A skipped Step need not have an Attempt; an unexecuted proposal must not appear as executed work. These distinctions do not prescribe a final state machine or the complete Step/Attempt status vocabulary.

A failed Step must not automatically invalidate successful independent Steps. Dependents cannot silently consume unavailable or invalid inputs; they may proceed with explicit partial-input support permitted by the validated Plan, or remain blocked/skipped. Successful work does not establish complete analysis when required dimensions are missing. The result must show intended versus executed scope, each dimension's outcome, failed/timed-out/skipped/never-executed work, reasons, blocked dependents, unresolved uncertainty, quality limitations, and any accepted scope reductions.

Cancellation and budget exhaustion may coexist with useful partial results. Their Run outcomes disclose termination, while separate completeness information preserves what succeeded. No output must present a CANCELLED or BUDGET_EXHAUSTED Run as fully completed merely because some Findings exist. Completed execution with no favorable domain findings can still be SUCCESS; runtime failure is not a negative domain assertion.

### Analytical Computation and External Effects

Analytical computation and externally observable effects are distinct execution concerns. Successful production of an analytical artifact does not itself authorize an external action. Authorization to execute a Step does not automatically authorize repetition of its externally observable effects. Retry semantics must not imply automatic repetition of publication, notification, mutation, transaction, disclosure, or other external effects.

Already performed external effects cannot be undone merely by revising, retrying, cancelling, or rerunning analytical work. Their history must remain attributable and auditable, including known uncertainty about the external outcome. This distinction does not define how effects are prevented, repeated, reconciled, or compensated.

**OPEN QUESTION:** How are idempotency handling, effect deduplication, compensation, retry eligibility, external transaction coordination, late success/failure responses, and exactly-once or at-least-once semantics addressed? These v0.6 mechanisms remain unresolved.

### Retry

A **Retry** is a new Execution Attempt of the same Analysis Step within the same Run. The Step's declared analytical purpose and effective execution specification remain identifiable; each Attempt retains actual inputs, configuration, outputs, consumption, and failure context. A timeout does not erase the timed-out Attempt. A changed analytical specification is revised work or a new Run, not an undisclosed Retry.

```text
Run R1
  Step S4
    Attempt 1: TIMEOUT
    Attempt 2: SUCCESS
```

Retries may be automatic under Control Policy and budget limits; they do not automatically authorize repeated external effects. Late outputs or partial effects from earlier Attempts must remain attributable rather than be silently mistaken for the successful Attempt's output.

### Rerun

A **Rerun** creates a new Analysis Run, retaining its relationship to the Request, Plan, and earlier Run where applicable. It may use the same or different Pack versions, models, inputs, budgets, policies, and configurations. Both Runs and their outputs remain distinguishable and available subject to retention/access restrictions; a rerun must not overwrite the earlier execution history or automatically inherit Evaluation.

**OPEN QUESTION:** What detailed completion criteria, terminal-outcome precedence, retry eligibility/backoff, repeated-effect safeguards, late-output handling, and reuse of prior results are appropriate? No universal aggregation, retry, or reuse algorithm is selected.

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

**OPEN QUESTION:** How are risk categories, reviewer eligibility, policy precedence, delegation, disagreement escalation, and competing scoped Resolutions represented? The separate append-only Assessment/Resolution model is accepted; workflow details remain open.

## Mandatory Provenance Requirements

The mandatory core must make it possible to reconstruct how a result was produced. Optional detailed or forensic levels may retain additional data, but may not remove the mandatory context. These requirements are conceptual references and relationships, not a final record schema, ID format, or fingerprint algorithm.

| Mandatory execution context | Requirement |
| --- | --- |
| Analysis Run / Analysis Plan | Run identity, initial validated Plan, effective Plan Revisions, Request/goal, and identified input/configuration/policy/budget context |
| Analysis Step / Execution Attempt | Work unit, dependencies, each actual Attempt, effective Plan state, execution status, reasons, and timestamps |
| Actor or Component / Component Version | Who or what proposed, validated, executed, intervened, or decided, and the version/configuration actually used |
| Intelligence Pack / Pack Version | Identity and exact version for each Pack contribution, including composition and extensions; non-Pack work is identified explicitly |
| Input References / Output References / Evidence References | Actual inputs, produced artifacts, relevant original-location Evidence, and links between them; absence or restricted access is explicit |
| Configuration Fingerprint | A stable reference distinguishing effective execution configurations; it supplements identifiable configuration context, not merely an opaque value |
| Policy / permissions / budgets | Applicable policy and grants, validation/approval decisions, limits, consumption, and reasons for reduced or blocked scope |
| Decisions and history | AI recommendations, Runtime checks, policy outcomes, human edits/reviews, revisions, supersession, retries, and rerun relationships |

For AI-based execution, additionally retain at least **Model Identity**, **Model Version**, **Prompt or Prompt-Template Identity**, **Context References**, and **Tool Outputs / Tool References**, alongside actual configuration. Versioned prompt/template references and the context actually supplied must be distinguishable from a later edited template. Actual provider/parameters remain required where needed by the existing Evaluation configuration scope; required/preferred capabilities or recommended models cannot substitute for the actual execution record.

| Provenance concern | What it reconstructs |
| --- | --- |
| Evidence provenance | Assertion-to-original-location support, contradiction, qualification, or context through captured content and Source origin |
| Analytical provenance | How inputs, Claims, Findings, rules, Pack outputs, assumptions, identity/time context, and Interpretations led to a result |
| Execution provenance | Which Run/Plan/Revision, Step/Attempt, component, model, prompt/context, tool interaction, policy, status, timing, and budget produced it |
| Human decision provenance | Who assessed, edited, approved, rejected, intervened, or resolved; under which authority, with which inputs, and what supersession history |

An auditor must be able to follow Finding → producing Pack/component → Attempt → Step → effective Plan/Revision → Run, then inspect inputs, rules/prompts/context, tools, Evidence, validation, and resource/authority decisions. Human Assessments and scoped Resolutions add separate attributed judgement; they must not be presented as AI output or Core truth. Runtime validation and policy decisions likewise remain distinguishable from analytical judgement.

Auditability requires reconstructability of decisions, inputs, authority, configuration, execution history, and known limitations; it does not require deterministic reproduction of every analytical or AI-generated output. Sufficient Provenance must explain how and under which authority a result was produced. Auditability must not be falsely described as deterministic reproducibility. Configuration fingerprints alone are insufficient if the underlying execution context cannot be meaningfully reconstructed.

Exact replay may be impossible because of non-deterministic models, unavailable external services, changed third-party state, deleted/restricted data, or unavailable historical model versions. Inability to reproduce an output exactly and the known reasons must be visible rather than hidden.

The mandatory core does not require every raw intermediate payload to be retained forever. Versioned references and sufficient descriptive context must preserve attribution and the execution path under applicable access, usage, disclosure, and retention constraints. Missing, deleted, inaccessible, or incompletely retained payloads and their effects on audit/reproduction must be disclosed; dangling references or a fingerprint alone must not be presented as full reproducibility. Exact replay of non-deterministic AI is not promised. Privacy, retained proprietary logic, rights, and deletion limits do not justify hiding that limitation or removing the required decision history silently.

**OPEN QUESTION:** What audit retention periods, reproducibility tiers, optional forensic logging/detail levels, protected audit access, configuration/prompt reference representations, and reproducibility guarantees are feasible across deployments? No persistence architecture, fingerprint mechanism, or permanent raw-payload retention requirement is selected.

## Hypothetical EU Funding Run

1. A Request asks about funding an energy-efficient production facility in Germany. The AI Planner proposes EU Funding Base, Germany Funding, Energy Efficiency, and Private Funding Consultancy Steps, with inputs, expected benefits, dependencies, and estimated consumption. General Intelligence is included only if useful and selected; default does not mean always active.
2. An authorized human edits the Draft Plan and budget. Runtime validation checks dependencies, compatibility, required AI capabilities, data/service grants, safety, Control Policy, and budgets. Required approvals precede the validated Plan and new Run R1.
3. Knowledge Extraction proposes Claims and Evidence links under active Pack specifications, execution contract, and host policy. Funding/national/energy Steps generate separate outputs; private ranking consumes them without modifying Community Pack artifacts. Claim persistence responsibility remains open.
4. The Germany Step times out. A policy-permitted Retry records another Attempt. If it still fails, independent successful work is retained, dependent ranking reports its input limitation, and the result exposes the missing national-analysis dimension as partial success or the applicable termination outcome.
5. A Finding suggests a regional programme. AI proposes another Pack/Step; dependency, permission, policy, and budget checks and required approval govern a Plan Revision. Budget exhaustion blocks further work and is disclosed, rather than silently lowering model quality or claiming comprehensive coverage.
6. Two analysts disagree about a Finding's eligibility Interpretation. Independent Assessments remain visible and a scoped Resolution may be DISPUTED. Later authorized reconsideration creates a superseding Assessment or Resolution, leaving the history intact. No decision declares funding approval or rewrites source assertions.
7. New guidelines or a new Pack version motivate Run R2. R1 remains attached to its original inputs, Attempts, effective Plan states, outputs, and decisions. Evaluation comparisons identify the actual configuration and omissions of each Run; private project data and proprietary algorithms are not automatically published.

## Architectural Consistency Review and Future Decisions

All fourteen v0.5 decisions are explicitly Accepted in the linked ADRs, not merely implied by diagrams. The immutable initial Run definition and appended revisions/history are distinct. Resolution authority is scoped workflow authority, not a replacement of the truth-neutral Core. Finding is an explicitly defined analytical-output term, not a rename of Claim, Evidence, or Interpretation.

v0.1–v0.4 principles remain in force: unchanged captured originals; heterogeneous addressable Evidence locations; Claim/Evidence epistemic foundation; Claim-grounded Relationships/Events; reversible Entity Resolution; competing Interpretations and multidimensional uncertainty; one primarily declarative Pack model; host grants; provider-independent AI requirements with actual tested configurations; no privileged AI trust; independent composition Evaluation; private-by-default data and explicit contribution. No previous Accepted ADR is superseded or changed. Plan editing and configurable autonomy do not settle Pack selection algorithms or universal Claim-writing permissions.

Potential v0.6 work includes detailed boundaries for Plan Revisions versus Reruns; Step output/dependency and partial-input contracts; concurrent/in-flight intervention and policy precedence; retry/external-effect mechanisms; budget accounting/reservations; review governance; audit retention and reproducibility; and stale-result/downstream invalidation semantics. Stale-result and downstream invalidation semantics remain an **OPEN QUESTION**, rather than being implied by Plan Revision or supersession. The OPEN QUESTIONS above identify these choices without resolving them through implementation assumptions. Wider retrieval, Security/Privacy/Access, publication, collaboration, and operations architectures remain future conceptual work in the [Architecture Roadmap](architecture-roadmap.md).

No application code, database, graph/vector/search technology, programming language, framework, AI/cloud provider, queue, storage product, schema, API, deployment technology, licensing decision, pricing, or business model is introduced.
