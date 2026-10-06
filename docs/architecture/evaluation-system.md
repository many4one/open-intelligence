# Evaluation System – v0.2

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

## Open Questions

- **OPEN QUESTION:** Which minimum coverage, error severity classes, and thresholds justify which quality assertions?
- **OPEN QUESTION:** How are Evaluation Boards legitimised, conflicts disclosed, and disputed reference answers handled?
- **OPEN QUESTION:** How are ratings protected against abuse and displayed independently of verification?
- **OPEN QUESTION:** Which outcome metrics respect privacy and allow meaningful causal Interpretation?
