# Evaluation System – v0.9

## No intelligence without evaluation

Evaluation is part of the Pack lifecycle. It makes quality and limitations reviewable for a specific task. Packs without Evaluation may exist, but must be identifiable as `UNVERIFIED`. Evaluation guarantees neither universal truth nor success in every real-world use.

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

Comparisons require the same tasks, inputs, metric definitions, and documented execution conditions. Different benchmarks or domain scopes must not be recast as an apparently comparable overall score.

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

**OPEN QUESTION:** Which re-evaluation scope and minimum coverage are required for changes to models, extensions, mappings, dependencies, or composed configurations? Final scoring thresholds remain undecided.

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

External-action outcomes remain distinct from analytical execution and quality. A submission request being sent is not confirmed external success; a timeout can leave the effect unknown. Reports and real-world outcome metrics must retain the known response/effect and its limitations rather than count uncertain effects as confirmed success or failure. Follow-up verification, reconciliation and remedial work require their applicable authorization, restrictions and resources; no test or review grants permission for a consequential action. Release, review and audit disclosures follow the shared [Security, Privacy, and Access](security-privacy-and-access.md) reference, including protected metadata, revocation and applicable deletion. Detailed action Evaluation protocols and metrics remain OPEN QUESTIONS for subsequent Evaluation architecture work.

## Open Questions

- **OPEN QUESTION:** Which minimum coverage, error severity classes, and thresholds justify which quality assertions?
- **OPEN QUESTION:** How are Evaluation Boards legitimised, conflicts disclosed, and disputed reference answers handled?
- **OPEN QUESTION:** How are ratings protected against abuse and displayed independently of verification?
- **OPEN QUESTION:** Which outcome metrics respect privacy and allow meaningful causal Interpretation?
