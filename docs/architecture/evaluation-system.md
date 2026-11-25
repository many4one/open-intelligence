# Evaluation System – v0.10

> **Konzeptdokument der Architekturrevisionen v0.1–v0.10, kein Umsetzungsstand.** Was davon heute gilt,
> steht in der Tabelle [Geltungsstatus heute](decisions/README.md#geltungsstatus-heute-stand-25112026); was
> gebaut ist und als Nächstes kommt, in [docs/plan.md](../plan.md). Begriffe von heute: [CONTEXT.md](../../CONTEXT.md).

## No intelligence without evaluation

Evaluation is part of the Pack lifecycle and can assess relevant components, configurations and complete analytical workflows. It makes quality and limitations reviewable for a specific task. Packs without Evaluation may exist, but must be identifiable as `UNVERIFIED`. Evaluation guarantees neither universal truth nor success in every real-world use.

Architecture v0.10 establishes [Multi-Level Evaluation](decisions/0049-multi-level-evaluation.md) (**1B**, ADR-049), [Change- and Risk-Based Re-Evaluation](decisions/0050-change-and-risk-based-re-evaluation.md) (**2B**, ADR-050), and [Plural Benchmark References and Disputed Judgements](decisions/0051-plural-benchmark-references-and-disputes.md) (**3B**, ADR-051). The [decision index](decisions/README.md#architecture-v010-evaluation-community-exchange-and-operations) records current applicability. These decisions extend the established Evaluation principles without changing historical ADRs, introducing universal verification or selecting implementation mechanisms.

## Multi-Level Scope and Responsibilities

Evaluation identifies the actual object or configuration, version, task, inputs, benchmark or other assessment basis, and relevant execution context. It can examine processing components, actual AI model/configuration choices, individual Packs, composed configurations, Source acquisition/processing, Retrieval results and information-access behavior, Runtime behavior, or complete analytical workflows and outcomes. These scopes need not use one universal evaluation procedure or become separate services.

| Evaluation scope | Illustrative question | Boundary |
| --- | --- | --- |
| Component or model/configuration | Does the identified component perform its stated task with the tested inputs and context? | Component quality cannot establish whole-system quality or transfer to another model/configuration |
| Pack or composed configuration | What absolute quality and marginal benefit/regression appear against meaningful baselines? | Compatible or individually evaluated members do not verify their combination |
| Acquisition, processing or Retrieval | Were relevant inputs acquired, mapped and selected with required context and limitations? | Successful processing/retrieval proves neither complete coverage nor Source truth |
| Runtime behavior | Are contracts, authority, limits, partial work and history handled as required in the tested situations? | Operational reliability is distinct from analytical correctness |
| Complete analytical workflow | Do interactions preserve Evidence, uncertainty, coverage, usable outputs and applicable action/effect boundaries? | Isolated Pack tests may miss workflow defects; one workflow result is not universal verification |

| Participant / responsibility | Relevant inputs | Conceptual output and boundary |
| --- | --- | --- |
| Evaluation-requesting actor or responsible component | Purpose, actual candidate configuration, task, changes and relevant risk/context | Identified Evaluation scope and assessment request; does not authorize execution or disclosure |
| Benchmark/reference authors and reviewers | Task, permitted data and Evidence, assumptions, assessment method and prior reference history | Attributable versioned reference basis and documented limits; no Core truth authority |
| Authorized Evaluation execution | Identified configuration/versions, benchmark or review basis, inputs, validated contracts, grants and resources | Actual test/review observations with attempted, completed, failed, incomplete, unavailable and skipped work distinguished |
| Human/domain reviewers | Accessible results, reference context, Evidence and object-specific criteria | Independent contextual judgement and reconsideration; does not automatically become a Board statement or verification |
| Change-impact/applicability assessment | Actual changes, dependencies, previous scope, risk, potential regressions and known gaps | Re-evaluation coverage basis and explicit limits on prior evidence/quality assertions; assessment alone grants no execution |
| Evaluation Board | Permitted reports, actual configuration/task/reference basis, review procedure and considered context | Separately attributable scoped statement, reasoning and limitations; no publication monopoly or Host permission grant |
| Pack selection, Registry and other consumers | Permitted reports/statements, actual scope, applicability and known limitations | Contextual quality information; popularity, compatibility, adoption and execution authority remain separate |

The responsibilities can be performed in a single-user installation or by multiple authorized participants. They define neither universal organizational roles nor a final review, policy or verification mechanism. [Human Review and Collaboration](human-review-and-collaboration.md) supplies object-specific review and scoped authority; [Security, Privacy, and Access](security-privacy-and-access.md) remains the shared authorization reference.

## Conceptual Evaluation Flow and Limits

An authorized Evaluation identifies its target and actual version/configuration, task, relevant inputs, assessment basis, planned coverage and constraints. Permitted execution or review then records what actually occurred. The report retains actual scope, outcomes and gaps, attribution, known limitations and reproducibility conditions. A Board may issue a separate scoped statement; publication or exchange follows its own authorization. None of those steps implies another's completion or permission.

Failed, incomplete, unavailable and skipped tests must not silently count as passing. Requested coverage and completed work remain distinct, including when benchmark data, reviewers, remote models or other dependencies are unavailable. An accessible subset cannot silently become the complete intended test scope. Qualifying or deferring a report does not turn missing tests into successful tests.

Analytical quality, task coverage, uncertainty handling, computational cost, runtime and operational reliability remain distinguishable. Preserve the further ADR-032/033 distinctions among execution outcome, required-work fulfillment, analytical completeness, evidential support and human acceptance. A technically successful run, ACCEPTED Resolution or verified component does not prove a particular analytical result correct. No universal Intelligence Score, truth metric or compulsory aggregate is introduced.

Normal customer Analysis Runs are **not required to execute a complete benchmark suite**. Evaluation can assess configurations and representative workflows separately while ordinary Runs retain their own mandatory contracts, authorization, uncertainty and Provenance obligations. An Evaluation Run retains its established benchmark/review meaning; where it uses Analysis Runtime, actual Analysis Runs/Steps/Attempts are referenced rather than conflated with it.

## Four Complementary Perspectives

| Perspective | Contribution | Limitations |
| --- | --- | --- |
| Reproducible benchmarks | Comparable tasks, expected results, and measurable errors | Coverage, data age, and possible test contamination |
| Human / Expert Review | Review of domain Interpretation, Evidence quality, and difficult cases | Effort, disagreement, and conflicts of interest |
| Community Ratings | Feedback on usability and experience | Manipulation, selection bias; not proof of verification |
| Real-world outcome metrics | Impact in actual use, where meaningfully measurable | Time lag, external influences, and missing comparison groups |

No perspective replaces the others. A rating is not a benchmark measurement; receiving funding after an application does not, by itself, prove the quality of the Pack.

## Benchmark and Reporting Concept

A benchmark has its own versioned identity, task description, data Provenance and usage rights, reference answers with reasoning, assessment criteria, and a documented execution protocol. Test data and development data should be distinguishable; known exposure is reported.

An Evaluation Run references the Pack version, benchmark version, specific source versions, component versions, configuration, and execution time. A report records results, errors, omitted cases, reasons for termination, and reproducibility limitations. Failed or unexecuted tests must not appear as passed.

Direct comparisons retain the established requirement for the same tasks, inputs and metric definitions, with the actual reference bases and execution conditions documented. Different benchmarks, reference bases or domain scopes must not be recast as an apparently comparable overall score; any contextual comparison must explain the relevant differences and limits.

## EU Funding: Initial Review Areas

- **Extraction:** Are deadlines, funding rates, reference bases, and exceptions captured completely and correctly?
- **Evidence:** Does the specific source location actually support the Claim? Is the original version accessible?
- **Matching:** Are satisfied, excluded, and unknown prerequisites correctly distinguished?
- **Conflicts and currency:** Are differing deadlines and outdated versions detected?
- **Recommendation:** Does the reasoning follow from the checked conditions without asserting approval?
- **Later drafts:** Are facts supported by Evidence and missing information visible rather than fabricated?

Suitable measurements may include extraction precision and completeness, source-location correctness, incorrect decisions on exclusion criteria, and appropriate handling of uncertainty. Cost or runtime are supplementary operational metrics, not Evidence of domain correctness. Specific thresholds remain undecided.

## Verification and Evaluation Boards

An Evaluation Board may publish a verification statement for a particular Pack version, configuration, task, and benchmark version. It includes reviewer identity, procedure, results, scope of validity, date, conflicts of interest, and known limitations. Other Evaluation Boards may reach different assessments.

Evaluation Boards have no central monopoly on publication. Publication, evaluated status, and a verification statement are separate pieces of information. A reviewed version verifies neither its forks nor all future versions. Community Ratings are displayed separately. The exact status taxonomy beyond `UNVERIFIED` remains undecided.

## Change Impact, Re-Evaluation and Quality Assertions

[ADR-050](decisions/0050-change-and-risk-based-re-evaluation.md) requires assessment of earlier Evaluation applicability when relevant configurations or dependencies change. Changes can include Pack versions, AI models/model versions, prompts and significant configuration, executable extensions, dependencies/mappings, composed configurations, Source-processing methods, Retrieval behavior, or relevant Evaluation context/benchmark versions. This list establishes relevant concerns, not an exhaustive trigger taxonomy or mandatory schedule.

**The amount of testing required and the validity of an earlier verification are separate questions.** Change relevance, risk, dependencies and potential regressions can justify focused re-evaluation. They cannot transfer verification to a materially different configuration, fork, model or composition, or label untested behavior verified. Under ADR-006 each relevant composed configuration still requires its own Evaluation basis; member results and unchanged evidence may inform that basis without verifying it automatically.

Impact assessment identifies what changed, affected or uncertain scope, relevant previous evidence, potential regressions, and the basis for new coverage or explicit deferral. Unchanged, relevant and valid evidence may be considered with its original scope and Provenance. Unknown impact or unavailable test context is a limitation, not proof that the change has no effect. Re-evaluation coverage, applicability of supporting evidence, and the scope of any new quality assertion remain separately attributable.

Quality assertions must identify whether supporting Evaluation remains applicable to the asserted scope, is limited, requires reassessment or is unavailable. These are conceptual applicability distinctions, not a final state vocabulary. A historical report remains referenceable as what was actually tested; an updated contextual applicability assessment or new statement must not silently revise its results, original configuration, benchmark basis or earlier Analysis Runs. Focused testing may support a suitably limited new assertion, not an unsupported general verification.

New Evaluation execution requires current Host capabilities, permitted inputs and processing/disclosure, validated contracts and resources. Evaluation does not grant execution, publication or disclosure authority. Where renewed analytical execution materially changes an accepted mandate or relevant inputs, ADR-024 requires a new linked Run; analytically immaterial authorized adaptation remains within ADR-025. ADR-027/029/034 govern compatible attributable reuse and dependency-aware recalculation rather than automatic retesting or a verification inheritance mechanism.

## Plural Benchmark References and Disputed Judgements

[ADR-051](decisions/0051-plural-benchmark-references-and-disputes.md) permits multiple justified benchmark references, expert Interpretations and Board judgements when a domain question is genuinely disputed. Each reference retains its author or reviewing authority, task, Evidence, assumptions, scope, version and assessment method. Disagreement remains visible; one reference is not silently overwritten as the supposedly universal correct answer.

Plural references do not make a particular comparison undefined. Each benchmark comparison still states the actual reference basis and Evaluation procedure it used. Results based on different reference answers or methods cannot be presented as directly comparable without appropriate context. Reports identify how a dispute affects the assessed scope and conclusions rather than hiding it inside an overall score or inventing a universal truth metric.

A dispute can lead to review, correction, alternative benchmark versions or explicitly qualified Evaluation. Changed reference bases create attributable later context; they do not retrospectively rewrite the historical meaning of earlier reports. Applicable review and scoped Resolution mechanisms can decide within a workflow, while preserving independent judgements and the Core's absence of universal truth authority. Neither reviewer majority nor one Board's statement automatically establishes universal correctness. Multiple Boards may issue different scoped statements with their own reasoning and limitations.

Benchmark data, reference Evidence, results and dispute metadata remain subject to current access permissions and usage rights. Restricted supporting context can limit independent review or reproduction; that limitation is communicated only to the extent disclosure permits, without leaking protected source identities, counts or content. Permission to test data does not imply permission to publish it. Domain-specific arbitration, expert eligibility and detailed dispute procedures remain open.

## Errors Become Test Cases

1. An error report references the Pack version, inputs, expected and observed behaviour, and Evidence.
2. Triage checks reproducibility, domain validity, privacy, and data rights.
3. After review, where appropriate, a sanitised or synthetic test case is created with a reference answer justified on domain grounds.
4. A new benchmark version includes the case; earlier reports retain their original references.
5. A corrected Pack is evaluated again. Improvements and potential regressions are reported comparably.

Example: A footnote containing an exception to the funding rate was overlooked. After domain review, a test for exception handling is added. The original error is not concealed by retroactively changing old test results.

## v0.2 Pack Configuration Scope

The [Intelligence Pack Model](intelligence-pack-model.md) makes Pack identity, Pack version, and execution configuration distinct. A version can reference benchmarks, Evaluation Runs, Human / Expert Reviews, known failures, known limitations, and compatible configurations. Supported compatibility is not verification.

An Evaluation always records the actual model, model version, provider, parameters, and configuration, including relevant prompts, executable extension states, dependencies, mappings, and any granted capabilities affecting the workflow. Required capabilities, preferred capabilities, and model recommendations are distinct from these actually tested configurations and cannot substitute for the execution record. The comparison unit is Pack version + model + configuration + benchmark. Verification of Pack 2.1 + Model A + Configuration X does not automatically verify Pack 2.2, Pack 2.1 + Model B, a fork, or a composed configuration.

For EU Funding Base Pack + Germany Funding Pack + Energy Efficiency Pack + Private Funding Consultancy Pack, Evaluation checks the full configured combination, including private ranking, conflicting conditions, and traceability to original Evidence. Member-Pack results provide context but do not verify the combination. Private code and data need not be published; restricted evaluator access and reproducibility limitations must be disclosed.

Unevaluated Packs remain usable and clearly `UNVERIFIED`, subject to host-granted capabilities. Evaluation is not permission to execute. Private failures and corrections become community cases only through explicit voluntary contribution, human review, sanitisation, and rights checks; the existing error-to-test lifecycle does not authorise automatic sharing.

**OPEN QUESTION:** Which detailed impact methods, risk thresholds and task-specific minimum coverage determine re-evaluation for changed models, extensions, mappings, dependencies or compositions? ADR-050 establishes change/risk-based responsibility and separates testing extent from previous-verification validity; those mechanisms and final scoring thresholds remain open.

## v0.3 Knowledge and Composition Quality

The [Knowledge Architecture](knowledge-architecture.md) requires comparison of general and specialised Interpretations without assigning the Core a single truth. Evaluation can assess Claim extraction, Evidence roles and source locations, Entity Resolution proposals and reversible history, Relationship traceability, Event and temporal Interpretation, contradiction handling, and Human Review outcomes. The General Intelligence Pack has its own version and Evaluation status; “default” confers no verification. “Default” means a generally available baseline Pack for domain-independent analysis. It does not imply automatic activation for every analysis, mandatory participation in every composition, privileged trust, or authority over specialised Packs. Future Pack selection may assess whether it is useful for a particular task; not every analysis must run it. The exact activation and selection policy remains an **OPEN QUESTION**.

More Packs do not automatically improve Intelligence. A composed configuration may improve, leave unchanged, or degrade task performance; introduce contradictions, false positives/negatives, or uncertainty; and increase runtime or computational/AI cost. Unnecessary context or complexity may degrade model performance. Each composition needs independent Evaluation of absolute performance and marginal change against meaningful baselines.

For EU Funding Pack versus EU Funding Pack + Energy Efficiency Pack, a report may show improved eligibility decisions alongside higher runtime, or a regression. Record the task, benchmark and input scope, actual Pack versions and dependencies, model/version/configuration, and relevant execution differences. A benefit for one task cannot be claimed for another untested task.

Keep extraction accuracy, Evidence accuracy, Entity Resolution quality, decision quality, false positives, false negatives, handling of unknowns, runtime, and computational/AI cost separate where appropriate. No universal Intelligence Score or combined confidence formula is introduced. Uncertainty dimensions in individual outputs are distinct from measured benchmark quality. Reference answers and expert judgements retain their basis and limitations rather than becoming authoritative Core truth.

Evaluation results apply only to the tested Pack versions + model + configuration + benchmark and task scope. A future Pack selection mechanism may use these results and known limitations but must not assume all available Packs are optimal; its algorithm remains undecided.

**OPEN QUESTION:** Which meaningful baselines, comparative protocols, and task-specific measures establish marginal changes, including uncertainty and non-deterministic variation? No final thresholds are selected.

## v0.4 Acquisition and Processing Evaluation

[Source Ingestion and Document Processing](source-ingestion-and-document-processing.md) requires Evaluation of the preparation of analysis inputs, not only later Claim extraction and Interpretation. Relevant dimensions include acquisition coverage and omissions, text/OCR fidelity, table and contextual preservation, original-location mapping correctness, and fragmentation/chunking suitability for a specified task.

A processing Evaluation identifies captured original versions, including Documents where applicable, the actual processing components and configuration, transformations, task scope, and benchmark or review basis. Any AI-assisted processing retains the actual model/version/configuration under the existing Evaluation requirements. Results do not establish Source truth, input safety, or quality of an untested downstream analysis; reprocessing does not automatically inherit verification.

Coverage limitations and restricted or incomplete handling of untrusted input must remain visible, rather than count as successful complete processing. Human reviews and reference materials retain Provenance and private access boundaries. There is no universal processing score.

**OPEN QUESTION:** Which reference materials, comparison protocols, processing metrics, and task-specific thresholds are appropriate? No final Evaluation formula or implementation is selected.

## v0.6 Runtime Outcomes, Mandates, and Human Decisions

[Analysis Runtime and Orchestration](analysis-runtime-and-orchestration.md) separates Request, Plan, Run, Step, and Attempt. An Evaluation Run retains its established meaning as a benchmark/review execution; when it uses the Analysis Runtime, it references the concrete Analysis Runs/Steps/Attempts assessed or executed. The concepts are not silently renamed or assumed to have identical scope.

Runtime SUCCESS is completion under the immutable accepted analytical mandate, not a quality assertion, Pack verification, or true Claim. PARTIAL_SUCCESS, FAILED, CANCELLED, and BUDGET_EXHAUSTED preserve successful work while exposing missing dimensions. Reports must identify mandate/scope, within-scope execution adaptations, failed/timed-out/skipped/unexecuted work, resource-driven limitations, and actual Pack/model/configuration choices. Material analytical changes use new linked Runs; incomplete work cannot appear fully covered by presenting a narrower Plan inside the same Run.

Retries preserve all Attempt outcomes and resource consumption; Reruns are distinct Runs. Material analytical changes to Packs, models, inputs, policy, or accepted resource scope create new Runs under [ADR-024](decisions/0024-one-analytical-mandate-per-run.md). Permitted compatible technical alternatives inside a mandate may adapt within the Run; neither kind of change inherits prior verification. Composition still requires its own absolute and marginal Evaluation against meaningful baselines, with actual Pack versions + model/version + configuration + benchmark + task scope identified. Estimated planning benefit, added Packs, organizational acceptance, and successful scheduling do not prove higher analytical quality. Internal reuse records both original producing context and the consuming Run, actual recomputation/reuse, costs, and limitations; reused artifacts do not become newly computed or automatically evaluated for the new mandate.

Human Assessments and scoped workflow Resolutions are distinct from benchmark reference answers, Evaluation Board statements, and general Evaluation status. Conflicting ACCEPT/REJECT Assessments remain separate; a DISPUTED or UNRESOLVED Resolution is not an execution failure. ACCEPTED Resolution does not automatically verify a Claim, Pack, or composition. Mandatory Provenance identifies what was executed and reviewed; confidentiality and reproduction limitations remain disclosed.

v0.7's [ADR-032](decisions/0032-completeness-and-execution-outcome-separation.md) explicitly separates technical status, required analytical work, coverage, evidential support/uncertainty, and review acceptance without changing Run outcomes. Reports retain effective-contract and accepted partial-input context rather than counting blocked work or unexecuted alternatives as completed. [ADR-033](decisions/0033-structured-uncertainty-and-domain-extensions.md) makes support, contradictions, missing information, assumptions, methods/processing limitations, alternatives, and attribution identifiable; domain-specific numerical uncertainty needs a defensible basis, not a universal confidence percentage. Recalculation under ADR-034 preserves earlier Evaluation/output history and identifies reused versus new work; it does not transfer verification automatically. Detailed benchmark protocols, calibration measures, and scoring thresholds remain open.

**OPEN QUESTION:** Which runtime-specific benchmarks and reporting protocols assess completeness, controlled expansion, authority, resource use, and review history alongside analytical quality? No universal score or final thresholds are selected.

## v0.9 Review, Releases, and External Effects

[Human Review and Collaboration](human-review-and-collaboration.md) extends review across target types while retaining Finding-specific Assessment and scoped Resolution semantics. Review of a Finding, Evidence link, identity proposal, Pack improvement or output candidate is not automatic verification of a Pack, model or composed configuration. Independent reviewers may disagree, reconsider or escalate within their authority; assignment or an ACCEPTED Resolution does not automatically establish a benchmark reference answer or Evaluation Board statement and grants no publication right or action capability. Object-specific qualifications, methods and criteria remain open; the existing Evaluation scope and private-data boundaries continue to apply.

[Outputs and External Actions](outputs-and-external-actions.md) requires source-analysis and version context for deliverables, and applicable Evidence, assumptions, uncertainty and coverage limits through release. A reviewed, technically complete or released report does not acquire verification beyond its actual Evaluation basis. Corrected output versions do not silently replace historical release or Evaluation records. Material renewed analytical execution still uses a new linked Run and does not inherit earlier verification; review activity alone does not require a Run.

External-action outcomes remain distinct from analytical execution and quality. A submission request being sent is not confirmed external success; a timeout can leave the effect unknown. Reports and real-world outcome metrics must retain the known response/effect and its limitations rather than count uncertain effects as confirmed success or failure. Follow-up verification, reconciliation and remedial work require their applicable authorization, restrictions and resources; no test or review grants permission for a consequential action. Release, review and audit disclosures follow the shared [Security, Privacy, and Access](security-privacy-and-access.md) reference, including protected metadata, revocation and applicable deletion. ADR-049 extends conceptual Evaluation to complete workflows, including relevant action behavior; detailed action protocols, test methods and metrics remain OPEN QUESTIONS.

## Community, Operations and Information Lifecycle

[Community Registry and Exchange](community-registry.md) makes permitted Pack/version, benchmark, report and Board references discoverable without turning publication, popularity or moderation into verification. Private error reports, discoveries and Evaluation inputs become community contributions only through explicit authorization, relevant review, sanitization and rights checks. Formal Evaluation, independent Human Review, scoped Resolution, Community Ratings and moderation retain separate responsibilities. Public/private Packs share one conceptual model; unevaluated Packs can remain `UNVERIFIED` and usable where Host policy permits.

[Operations and Diagnostics](operations-and-diagnostics.md) distinguishes operational health and recovery from analytical quality. Permitted diagnostic context can inform Evaluation and reviewed test cases without automatically transferring confidential payloads into development or community systems. A locally working installation can evaluate available permitted resources while offline; genuinely external dependencies or unavailable benchmark references remain explicit limitations. Local processing does not remove authority, resource or Provenance obligations.

Evaluation attribution preserves actual data/reference/configuration versions, producing context, review and any applicable Board statement, actual tests and gaps, original versus reused evidence, and relevant reproduction limits under ADR-016. Deterministic replay is not promised. Benchmark/reference/report history and audit relationships follow ADR-035/036/039/040 for current access, purpose-bound combination, external processing, revocation, retention and applicable deletion. Historical integrity does not authorize retaining prohibited content or exposing restricted Evidence or metadata in a public report. Missing or deleted context and its effects remain explicit within permitted disclosure scope.

## Hypothetical Architecture Examples

The following examples illustrate the accepted responsibilities, not benchmark datasets, domain policy, scoring formulas or funding advice.

### Example A: Pack Composition Evaluation

An Evaluation compares an EU funding Pack with that Pack plus a specialized energy-efficiency Pack on identified tasks, inputs, versions, actual model/configuration and benchmark reference basis. The combination's report records its absolute performance and marginal changes against the baseline: some energy-related cases improve, another exception is misinterpreted, and additional cost/runtime is incurred. Coverage and uncertainty behavior remain distinct from cost. The combination needs its own Evaluation basis; evaluated members do not verify it. An omitted task or unavailable test is reported as a gap, and benefit in the energy-related cases is not claimed for untested funding domains.

### Example B: Changed AI Model

A Pack was evaluated with Model A and now proposes Model B. The Model A report remains the historical record for its actual task/configuration. Change-impact assessment considers relevant model behavior, configuration, dependencies, risk and potential regressions. It may justify focused tests and consideration of unchanged valid evidence. Neither a smaller testing scope nor those prior results transfers Model A's verification to Model B. New results support only the actual tested scope and applicable assertion; untested or unavailable coverage remains explicit. Execution remains separately authorized and follows linked new-Run rules wherever the analytical mandate materially changes.

### Example C: Disputed Benchmark Reference

Two domain experts disagree about whether a funding eligibility exception applies to a hypothetical applicant. Both reference judgements retain their author, Evidence, assumptions, scope, method and version. A benchmark comparison specifies which justified reference basis and procedure it uses; an alternative benchmark version can use the other basis. Reports expose the dispute and cannot present differently based scores as unqualified direct comparisons. Boards may publish different scoped statements. Review or Resolution can determine a workflow's adopted basis without erasing the other judgement, changing earlier report meaning, or making the Core a universal truth authority.

## Open Questions

- **OPEN QUESTION:** Benchmark datasets, scoring algorithms, task-specific metrics, aggregation, minimum coverage, error severity and risk thresholds, calibration and meaningful baseline protocols. No universal Intelligence Score or truth metric is introduced.
- **OPEN QUESTION:** Re-evaluation impact algorithms, potential-regression assessment methods, schedules and detailed assertion/verification criteria. ADR-050's responsibility and no-transfer boundary are decided; testing extent is separate from earlier-verification validity.
- **OPEN QUESTION:** Evaluation Board governance mechanisms, expert eligibility, conflict-of-interest procedures, reference arbitration/voting, benchmark acceptance thresholds and detailed dispute workflows. ADR-051 permits justified plural references and requires explicit comparison bases without selecting arbitration or a central truth authority.
- **OPEN QUESTION:** How are ratings protected against abuse and displayed independently of verification?
- **OPEN QUESTION:** Which outcome metrics respect privacy and allow meaningful causal Interpretation?
- **OPEN QUESTION:** Evaluation execution technologies, detailed schemas/APIs, reference/report representations, policy-enforcement mechanisms, domain-specific regulatory requirements, and retention/audit/deletion implementations. No database, framework, provider, infrastructure, licensing, pricing or business-model choice is selected.
