# ADR-049: Multi-Level Evaluation

Status: Accepted

Decision context: Architecture v0.10. Accepted owner decision: **1B — Multi-Level Evaluation**.

Historical relationship: Extends the Evaluation System's four complementary perspectives and component/Pack/workflow responsibilities. Preserves ADR-006's composition-specific absolute/marginal Evaluation, ADR-001/005's truth-neutrality and competing views, ADR-016 Provenance, ADR-024/030's mandate/contracts, ADR-032/033's outcome/coverage/uncertainty distinctions, and ADR-041 through ADR-048's separate review, release and effect boundaries. Earlier accepted files remain unchanged; no universal test procedure or quality score is introduced.

## Context

An individually capable component or evaluated Pack can participate in a defective complete workflow. Interactions between acquisition, Retrieval, configuration, Runtime and downstream use can introduce omissions or failures invisible to isolated tests. Evaluation needs explicit scope rather than a blanket assertion of system correctness.

## Decision

- Establish a conceptual Evaluation model covering relevant levels: individual processing components; AI model/configuration choices; Intelligence Packs; composed configurations; Source acquisition/processing; Retrieval and information-access results; Runtime behavior; and complete analytical workflows/outcomes. These scopes require neither one universal procedure nor mandatory separate services.
- Every Evaluation identifies the actual object or configuration, its version, task, inputs, benchmark or assessment basis, and relevant execution context. Reports retain actual scope, results and gaps, known limitations, Provenance and relevant reproducibility conditions.
- Components may be assessed individually and combinations as a whole. Component quality does not automatically establish system-level quality, and complete workflows may contain defects not revealed by isolated Pack Evaluations.
- Preserve the complementary perspectives of reproducible benchmarks, Human/Expert Review, Community Ratings and real-world outcomes. Their contributions and limitations remain distinct; they are not interchangeable forms of verification.
- Distinguish analytical quality, task coverage, uncertainty handling, computational cost, runtime and operational reliability. Preserve the existing separation of execution outcome, analytical completeness, evidential support and human acceptance; no universal Intelligence Score or truth metric is established.
- Composition Evaluation considers absolute performance and marginal changes against meaningful baselines under ADR-006. A relevant composed configuration requires its own Evaluation basis, not inherited verification from its members.
- Failed, incomplete, unavailable or skipped tests must not silently count as passing. Actual completed coverage cannot be substituted for a wider intended scope without explicit limitations.
- Normal customer Analysis Runs are not required to execute a complete benchmark suite. Evaluation Runs retain their established meaning and reference any actual Analysis Runtime Runs/Steps/Attempts used rather than being conflated with them.
- Successful technical execution, an accepted human Resolution or a verified component does not automatically prove an analytical result correct. Evaluation, review, Board statements, release and Host execution/disclosure permissions remain distinct. Actual testing and any consequential effects require applicable authorization and resources.

## Rationale

Multi-level scope exposes both local defects and failures introduced by interaction while retaining meaningful, context-specific comparison. Separating perspectives and dimensions prevents successful execution or popularity from becoming an unsupported correctness claim.

## Consequences

### Positive

Reports can identify what was tested and where confidence is limited across components, combinations and workflows. Ordinary analytical work retains its contracts and Provenance without mandatory complete benchmark execution.

### Trade-offs

Good component results may coexist with workflow failures. Broader testing can expose gaps, conflicting quality dimensions or additional resource costs rather than one overall winner; unavailable or restricted test context can limit conclusions.

## Non-Decisions

- **OPEN QUESTION:** Benchmark algorithms, final metrics, aggregation, reference datasets, thresholds, calibration procedures, and Evaluation execution technologies.
- No universal suite, Intelligence Score, truth metric, final verification-status vocabulary, mandatory benchmark-per-customer-Run rule, schema, API, provider, product or infrastructure is selected.
- Detailed policy enforcement, domain-specific regulatory obligations, licensing, pricing and business models remain undecided.

## Related Architecture

- [ADR-006: Pack composition does not imply quality improvement](0006-pack-composition-does-not-imply-quality-improvement.md)
- [ADR-016: Mandatory provenance core](0016-mandatory-provenance-core.md)
- [ADR-032: Completeness and Execution Outcome Separation](0032-completeness-and-execution-outcome-separation.md)
- [ADR-033: Structured Uncertainty and Domain Extensions](0033-structured-uncertainty-and-domain-extensions.md)
- [ADR-041: Extensible Human Review Model](0041-extensible-human-review-model.md)
- [ADR-050: Change- and Risk-Based Re-Evaluation](0050-change-and-risk-based-re-evaluation.md)
- [ADR-051: Plural Benchmark References and Disputed Judgements](0051-plural-benchmark-references-and-disputes.md)
- [Evaluation System](../evaluation-system.md)
- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md)
- [Community Registry and Exchange](../community-registry.md)
- [Operations and Diagnostics](../operations-and-diagnostics.md)
