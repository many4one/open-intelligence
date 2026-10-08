# ADR-032: Completeness and Execution Outcome Separation

Status: Accepted

Decision context: Architecture v0.7. Accepted owner decision: **7C — Separate Execution Outcomes and Completeness**.

Historical relationship: Extends ADR-013's partial-success and completeness requirements without replacing its Run outcomes or resolving final state aggregation. Preserves ADR-021/022's separate Assessment and Resolution authority.

## Context

Technical completion, analytical coverage, evidential support, and human acceptance answer different questions. Combining them into one success flag conceals incomplete investigation or presents successful execution as truth.

## Decision

- Preserve the existing Run outcomes **SUCCESS**, **PARTIAL_SUCCESS**, **FAILED**, **CANCELLED**, and **BUDGET_EXHAUSTED**. Steps and Attempts retain independent execution status and reason history. No replacement success model is introduced.
- Keep five conceptual dimensions distinct: technical execution status; fulfillment of contractually required analytical work under the mandate; coverage/completeness of intended analysis dimensions; evidential support and uncertainty; human review/acceptance and separately governed workflow Resolution. None is a substitute for another.
- A technically successful Attempt may yield an uncertain Finding or output unusable for a particular downstream requirement. A Run may retain useful outputs under PARTIAL_SUCCESS without fulfilling all intended dimensions. A completed investigation finding no relevant Relationship may be SUCCESS if its required work and stated coverage are fulfilled; absence of evidence alone cannot justify that negative conclusion.
- CANCELLED or BUDGET_EXHAUSTED execution must not appear complete because useful intermediate outputs exist. Successful independent work remains identifiable when other work fails. Completion does not establish analytical truth, Pack verification, reviewer acceptance, or organizational Resolution.
- Results must make intended versus completed work understandable: required/optional/conditional dimensions and relevant conditions, performed work, blocked/failed/timed-out/skipped/never-executed work, reasons, accepted partial inputs, scope/coverage limits, unknown extent, and unresolved uncertainties. Unexecuted alternatives and unmet obligations cannot be silently counted as completed.
- Fulfillment is evaluated against the validated contract and immutable mandate, not a narrower retrospective description. A contract may permit a qualified or unknown answer, but that does not erase intended coverage gaps or evidence limitations. Contractually allowed partial execution is not proof of complete analysis.
- Users should understand what was investigated, what remains unresolved, and why results are limited without inspecting internal Steps or graphs. Detailed execution, coverage, evidence, and review context remains inspectable and independently attributable under mandatory Provenance.

## Rationale

Separate dimensions preserve useful partial results and meaningful human decisions without turning Runtime outcomes into epistemic verdicts.

## Consequences

### Positive

Useful outputs, negative findings, incomplete work, uncertainty, and reviewer disagreement can be represented without mislabeling one another.

### Trade-offs

An overall Run outcome alone is insufficient to describe an analysis. Reports must summarize several distinct concerns without overwhelming users.

## Non-Decisions

- **OPEN QUESTION:** Final Run/Step/Attempt state machines, terminal-outcome precedence, status aggregation, and task-specific detailed completion/coverage criteria.
- No universal numerical completeness score, confidence score, truth score, or Intelligence Score is required.
- Review governance, voting/conflict-resolution protocols, presentation layout, schemas, APIs, implementation technologies, and commercial choices remain unselected.

## Related Architecture

- [ADR-013: Partial-success execution semantics](0013-partial-success-execution-semantics.md)
- [ADR-021: Separate human Assessments from Findings](0021-separate-human-assessments-from-findings.md)
- [ADR-022: Explicit Resolution and configurable resolution authority](0022-explicit-resolution-and-configurable-resolution-authority.md)
- [ADR-030: Dependency and Output Contracts](0030-dependency-and-output-contracts.md)
- [ADR-033: Structured Uncertainty and Domain Extensions](0033-structured-uncertainty-and-domain-extensions.md)
- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md#execution-outcomes-and-analytical-completeness)
- [Evaluation System](../evaluation-system.md)
