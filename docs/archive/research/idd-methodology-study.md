# IDD methodology study

Status: exploratory protocol; no empirical superiority established. This study
evaluates [Investigation-Driven Development (IDD)](../development/investigation-driven-development.md)
as applied in Open Intelligence. IDD is currently a **proposed and experimentally
applied methodology, not an empirically validated superior method**. Choosing it
as the current development strategy is distinct from establishing its efficacy.
This Markdown protocol introduces no production research framework or telemetry.

## Research questions and working hypotheses

**Does Investigation-Driven Development improve the efficiency, maintainability,
investigative usefulness and human comprehensibility of AI-assisted software
development compared with conventional development approaches?**

Here, conventional approaches means the documented pre-IDD architecture-first
and increment/acceptance-driven development in this repository. Reconstruct its
actual practices rather than assuming that all conventional development is the
same. TDD, automated regression testing, BDD and acceptance testing are compatible
with IDD and can be used within either period; they need not be abandoned.

The following are tentative, falsifiable expectations, not conclusions. For each,
record improvement, no observed improvement, deterioration or insufficient
evidence under the stated comparison basis. Do not turn missing data into a null
result or combine these dimensions into one effectiveness score.

| ID | Research subquestion | Working hypothesis and contrary evidence to seek |
| --- | --- | --- |
| RQ1 / H1 | How much time and human/agent effort is needed to reach a useful result? | Small investigation-led increments may reduce effort to a predeclared useful outcome. Greater total effort, including source verification, review, rework and research recording, would qualify or contradict that expectation. |
| RQ2 / H2 | How do production code growth and architectural complexity change? | Reuse and demonstrated needs may limit unnecessary code and dependencies. Added coupling, duplicated mechanisms, speculative abstractions or deferred integration costs would count against this expectation. |
| RQ3 / H3 | How reliable and maintainable is the resulting software? | Focused increments with appropriate tests may preserve reliability and ease later changes. Regressions, repeated failures, corrective effort or difficult subsequent changes would provide contrary evidence. |
| RQ4 / H4 | How accurate, traceable and useful are investigative results? | Early comparison with independent references may expose omissions and unsupported interpretations sooner. Unsupported outputs, missed references, incorrect locations or unusable findings would limit this expectation. |
| RQ5 / H5 | Can humans understand and validate the results? | Readable findings with exact original passages may help readers explain and check results. Reader misunderstanding, inability to locate support or excessive validation effort would count against this expectation. |
| RQ6 / H6 | Are capabilities reusable across investigations? | Needs-led capabilities may support later sources and tasks with limited adaptation. Expensive rewrites, incompatible profiles or unused abstractions would provide contrary evidence. |
| RQ7 / H7 | Where is IDD less effective, and what trade-offs arise? | Benefits may depend on accessible sources, bounded questions and available reviewers. Source-poor tasks, broad enabling work, high verification cost or repeated local patches may favor other sequencing. Seek these cases explicitly. |

## Study design and stages

Open Intelligence is a **longitudinal exploratory case study**, with meaningful
development cycles as observation units nested within investigations. A cycle
can be partial, unsuccessful, abandoned or enabling work, including security
fixes; it is not necessarily one PR or one analytical Run. Record related PRs and
Runs without conflating those units. Include unsuccessful cycles and stopping
decisions as carefully as successful ones to reduce selective reporting.

### Stage A — Historical baseline

Reconstruct the pre-IDD period up to merged `main` at
`f9475cf2a52d2340972007b50082c40468c2d893` (MVP1-01–08), before the IDD
documentation commit `c08ce3a8a7f2ffaa3961ec067432d48e81351de5` in
[Draft PR #23](https://github.com/many4one/open-intelligence/pull/23).
Use Git history and diffs, implementation reports, PRs, recorded test/CI outcomes
and architectural records. Preserve those original records and their historical
wording. Do not relabel earlier development as IDD or assume it lacked testing,
review, reuse or useful outputs.

For each reconstructed cycle, cite its evidence and classify each value:
**observed** (direct measurement or explicitly attributed historical report),
**reconstructed estimate** (method, assumptions and uncertainty supplied), or
**unavailable** (`unknown` or `not measured`, with the reason). Historical reports
are observations of what was reported, not fresh independent reproductions.
Commit/PR dates delimit events; elapsed calendar time is not actual work effort.
Do not estimate hours from timestamps, commit counts or generated text volume.

### Stage B — Prospective Investigation 001

Use [INV-001 — Tether/Devasini](../investigations/INV-001-tether-devasini.md)
as the first practical case. Before its first IDD implementation cycle, pin the
starting commit and baseline date, actual available capabilities, code/test and
dependency snapshot, known failures, source/reference readiness and reviewer
availability. The baseline below is a starting snapshot; refresh it if the
implementation start differs. Do not retroactively label later observations as
pre-cycle measurements.

At cycle start, specify the question, capability gap, intended useful outcome,
comparison basis and feasible observations. Record source/version and reference
basis before inspecting system outputs, where feasible. At cycle end, append
actual changes, effort when measured, failures/rework, output comparison and
reader observations. Record unperformed work and follow-up costs when discovered.
The first source-selection/reference cycle also counts; it need not change code.

Use the same measurement definitions as Stage A where evidence permits. Historical
fixture/LEI milestones and an SEC investigation have different tasks and inputs:
compare dimensions with explicit qualifications, and leave incompatible measures
uncompared. No historical INV-001 result or effort baseline currently exists.
INV-001 retains its practical scope; this protocol does not expand it into a
general research-framework implementation.

### Stage C — Repeated investigations

Repeat the lightweight records across later investigations with different
document types, sources and analytical requirements. Record the selection reason,
starting architecture, adaptations and actual reused components for each case.
Reassess H1–H7 across cases, including failures and contradictory patterns. A
future reuse claim requires an actual later consumer and adaptation evidence;
potential reuse or passing the original tests does not establish it.

### Comparison and interpretation

Compare cycle outcomes against their predeclared useful-result criteria and,
where sufficiently similar, historical task scope, source types and constraints.
Explain why each comparison is meaningful; do not pool unlike tasks into an
average. Report raw observations, missingness and separate directional findings
for each question. Preserve trade-offs such as lower effort with poorer coverage,
or more code with better security. No minimum sample size, universal threshold
or causal effect is claimed by this exploratory protocol.

**An uncontrolled historical comparison is not a controlled experiment.** There
is no random assignment or isolated treatment here. Observed associations can
motivate a later matched or controlled study, but cannot establish that IDD
caused an improvement or that it generalizes to AI-assisted development overall.
Date and explain protocol/criterion changes; retain the prior basis and explain
which comparisons they affect rather than changing criteria to fit outcomes.

## Lightweight cycle observations

Keep one short Markdown entry per meaningful cycle in the relevant investigation
record or a linked Markdown note. Reuse existing references and avoid duplicating
restricted source material. The table is a copyable checklist, not a new system
schema or approval gate. Fill missing values with `unknown` (not known) or
`not measured` (no measurement taken), with a reason where useful. Use
`not applicable` only with an explanation; a blank, zero and unknown differ.

| Field | Minimal observation and basis |
| --- | --- |
| Identity and purpose | Cycle ID, stage/investigation, bounded question, capability gap or enabling need, intended useful outcome and comparison basis. |
| Dates and effort | Start/end dates and timezone; measured human and agent effort separately, units and collection method. Distinguish wall time, active human time and agent runtime; note overlap, waiting and missing portions. Include source checking, review, rework and recording effort where measured. |
| Implementation context | Start/end commits, PRs, actual tools/model versions and relevant configuration when known; unknown model identifiers stay unknown. Source/reference versions, restrictions and actual Run/Attempt references if executed. |
| Changes and reuse | Production additions/deletions and counting scope, test changes/outcomes, dependency/lock changes, existing components reused and adaptation needed. A line count is a size proxy, not a quality result. |
| Failures and maintenance | Technical failures, regressions, unsuccessful attempts, corrective work/effort, coupling/complexity concerns and later maintenance observations linked back to this cycle. Distinguish reviewer concerns from demonstrated defects. |
| Independent reference basis | Reference findings established independently of system extraction, author/reviewer, method/date, source/version and exact locations, assumptions, uncertainty and disputes. An unavailable reference set is not an empty verified set. |
| Investigative output comparison | Actual supported outputs, missed reference findings, unsupported outputs, ambiguous/disputed items and coverage limits; links to the item-level evidence/result ledger. Preserve identity, type/direction, time and location qualifications. |
| Human review and usefulness | Reviewer and relevant experience, task and report/version reviewed, observations of understanding and source validation, assistance and measured review effort if any. Describe the useful investigative decision/progress or why the outcome was not useful. Unperformed review is `not measured`. |
| Methodology finding and next step | Evidence supporting/contradicting H1–H7, recording overhead, trade-offs/confounders, limits and next useful action or stopping reason. Separate observed facts, estimates and interpretation. |

For output comparison, retain raw counts and item identities. If reporting rates,
define the unit and denominator first: supported outputs / assessable reported
outputs; detected reference findings / in-scope independently checked reference
findings. Deduplicate repeated mentions, explain handling of ambiguous/disputed
items, and report excluded/unassessable items separately. A missing or zero
denominator makes a rate unavailable, not perfect accuracy or complete coverage.
A reference set's recall covers only that set, not all real-world relationships.

For reader review, ask a reader to explain a finding, locate its original support
and identify its main uncertainty. Record the task, assistance and actual
observations, including errors and disagreement. Self-review or a developer
review is labeled as such; do not imply independent non-programmer review.

## Available baseline and missing measurements

Snapshot reviewed on **24 October 2026 (Europe/Berlin)**. No INV-001 implementation
cycle or fresh behavioral test run is claimed by this documentation refinement.

| Dimension | Currently available evidence | Missing or limited evidence |
| --- | --- | --- |
| Historical sequence | Git history through `f9475cf…`, MVP1-01–08 reports, PRs and ADRs; [current increment navigation](../README-2026-10-25.md#current-implementation-status). | Comparable per-cycle useful-result criteria and complete historical effort: `unknown`; individual cycles still need evidence-based reconstruction. |
| Production/test size | Observed at `f9475cf…`: 30 tracked `.py` files under `src/`, 4,299 physical lines; nine under `tests/`, 3,794 lines. Count each Git blob with `splitlines()`, including comments/blanks; exclude assets/docs and other paths. | These are size observations, not complexity or maintainability scores. Comparable whole-project structural trend and later maintenance burden: `not measured`. |
| Dependencies | Observed [project metadata](../../../pyproject.toml): runtime `lxml==6.1.1`, development `pytest==8.3.5`, build backend `uv_build==0.12.19`; [lockfile](../../../uv.lock) available. | No attribution of dependency or code size to method effectiveness. |
| Reliability | [MVP1-08 report](../implementation/mvp1-08-local-persistence.md#acceptance-evidence) records 628 passing cases in 136.92 seconds and implementation CI at `25c31e07e1854c001a742e6a247d1e5c596f33bc`. | Historical reported execution, not a new run, effort measurement, SEC support or general reliability proof. Comparable longitudinal regression/rework rates: `unknown`. |
| Maintainability | [MVP1-07 audit](../implementation/mvp1-07-maintainability-audit.md#historical-beforeafter-structural-assessment-of-the-audit-refactor) records scoped size/decision/duplication measures and unresolved concerns; MVP1-08 records growth and review. | Audit measures concern fixed historical file sets/commits; do not compare them directly with whole-project counts. Measured effort for subsequent changes: `not measured`. |
| INV-001 readiness | Existing [capability inventory and limits](../investigations/INV-001-tether-devasini.md#existing-capabilities-and-missing-work); definition exists, source selection and execution pending. | Selected SEC source/version, independent reference findings and actual system results: `unknown`/not yet established; review, usefulness and human/agent effort: `not measured`. No result-quality baseline can be inferred. |

Prospective INV-001 collection therefore begins with the missing source/reference
basis and the implementation-start snapshot, then records effort, diffs/reuse,
technical outcomes and rework, supported/missed/unsupported outputs, actual reader
validation, usefulness and method observations for every meaningful cycle. Do
not manufacture estimates to fill the historical or prospective gaps.

## Recorded prospective INV-001 cycles

| Cycle | Reference basis and observed outcome |
| --- | --- |
| [01 — Source selection/reference preparation](INV-001-cycle-01.md) | Historical v0.1 preparation in merged PR #24; rendered passages checked, native/GLEIF acquisition blocked. |
| [02 — Reference validation v0.2](INV-001-cycle-02.md) | Starts from PR #24 merge `a122983…`; three fresh direct acquisition failures, renewed attribution checks, no verified native ranges and two unresolved LEI candidates. Reference remains provisional; effort/reader/application results unmeasured. |

These research cycles introduce no implementation or evidence of IDD superiority.
The earlier baseline remains a dated historical snapshot, not current source
readiness; use each cycle's recorded starting commit and actual measurements.

## Evaluation boundaries and architectural consistency

| Dimension | Evidence considered; limit on interpretation |
| --- | --- |
| Technical correctness | Scoped contract, integrity, authority, regression and failure checks for the actual configuration; passing tests does not prove investigative accuracy. |
| Investigative result quality | Independently checked meaning, identities, time, exact original references, omissions and unsupported outputs; a filing assertion or reference judgement is not universal truth. |
| Development efficiency | Effort to the stated useful outcome, including verification/rework and recording overhead; elapsed PR time and generated code volume are insufficient. |
| Maintainability | Scope-aware structure/reuse review plus observed later change and correction burden; smaller code alone is insufficient, and necessary security complexity remains justified. |
| Human comprehensibility | Actual reader explanation and validation observations; developer confidence, report length or a readable-looking demonstration is insufficient. |
| Evidence about IDD | Qualified comparisons and repeated positive/negative observations across these dimensions; tests, code volume, relationship counts or one successful demonstration cannot prove method effectiveness. |

This is development-method research, not a new architectural decision or a new
general Evaluation implementation. It follows [ADR-049](../../architecture/decisions/0049-multi-level-evaluation.md)
by keeping scope, context, quality dimensions and gaps explicit;
[ADR-050](../../architecture/decisions/0050-change-and-risk-based-re-evaluation.md)
by assessing relevant changes without transferring earlier verification or
requiring blanket retesting; and
[ADR-051](../../architecture/decisions/0051-plural-benchmark-references-and-disputes.md)
by retaining attributable, versioned and possibly disputed references with an
explicit comparison basis. See the [Evaluation System](../../architecture/evaluation-system.md).
No architectural contradiction requiring a new ADR was identified.

Method observations do not change accepted Run mandates, Core truth-neutrality,
authorization, source/purpose restrictions, disclosure or retention obligations.
Keep restricted evidence/metadata within its permitted scope; a research record
does not grant publication rights or authorize external processing. No telemetry
infrastructure, automatic data collection or additional approval process is
introduced. Recording must not delay necessary security fixes: fix first when
needed, append the minimal available observations afterward and mark missing
measurements honestly.

## Limitations and confounding factors

Record relevant confounders per cycle: task difficulty and scope; changing AI
models, prompts/tools and configuration; developer familiarity and learning;
accumulated architecture; prior code reuse; and availability, representation,
quality and rights of source material. Also note reviewer expertise/independence,
reference-set coverage, changing tests, infrastructure, concurrent work, selection
of tractable investigations, publication bias and research-recording overhead.

The pre-IDD architecture enables later IDD work, so later reuse or speed cannot
be credited solely to IDD. Different tasks and missing effort records can prevent
meaningful direct comparisons. Developers evaluating their own method risk
confirmation bias; independent review should be identified when actually done.
Repeated observations in one evolving project are not independent experimental
replications. Small samples, disputed references, unmeasured maintenance costs
and inaccessible sources limit both causal inference and generalization.

Record null, negative, failed and abandoned outcomes with the same evidence care
as successes. IDD may incur excessive verification overhead, favor locally useful
patches over coherent enabling work, or be less effective when no usable sources
or reviewers exist. These possibilities are research findings to examine, not
exceptions to hide or reasons to weaken architecture/security obligations.
