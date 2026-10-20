# ADR-050: Change- and Risk-Based Re-Evaluation

Status: Accepted

Decision context: Architecture v0.10. Accepted owner decision: **2B — Change- and Risk-Based Re-Evaluation**.

Historical relationship: Resolves the Evaluation System's conceptual change-impact and re-evaluation responsibility while preserving ADR-006's own-Evaluation requirement for relevant compositions and actual tested-configuration scope. Complements ADR-027/029/034's dependency-aware reuse/recalculation without creating verification inheritance. Preserves ADR-016 history, ADR-024/025 Run boundaries, ADR-035/040 current restrictions, and ADR-041 through ADR-048's distinct review/release/action responsibilities. Earlier accepted files remain unchanged.

## Context

Pack versions, models, prompts, extensions, dependencies and context can change after Evaluation. Repeating every test is not always necessary, but doing fewer tests must not silently transfer a previous verification to a different configuration. Historical results and the present applicability of their supporting evidence answer different questions.

## Decision

- Establish responsibility for reassessing Evaluation validity when relevant configurations or dependencies change. Examples include Pack versions; models/model versions; prompts and significant configuration; executable extensions; dependencies/mappings; compositions; Source-processing methods; Retrieval behavior; and relevant Evaluation context or benchmark versions.
- A previous Evaluation remains a historical statement about what was actually tested. Verification must not silently transfer to a materially different configuration, fork, model or composition. Earlier reports and Analysis Runs are not retroactively altered by reassessment or re-evaluation.
- Relevant changes require an impact assessment of previous Evaluation applicability. New required coverage may be determined through change relevance, risk, dependencies and potential regressions. Unknown impact or incomplete dependency information remains an explicit limitation rather than proof of unaffected behavior.
- **The amount of testing required and the validity of an earlier verification are separate questions.** Focused testing may be appropriate but cannot automatically inherit a prior quality claim or misrepresent untested behavior as verified.
- ADR-006 continues to require each relevant composed configuration to have its own Evaluation basis. Individual member results and unchanged evidence can inform that basis without automatically verifying the new combination.
- Unchanged, relevant and valid Evaluation evidence may be considered with its actual scope and Provenance. A historical report remains referenceable with explicit original configuration, task, benchmark and limitations; it does not become evidence that untested new behavior passed.
- Quality assertions must identify whether supporting Evaluation remains applicable, is limited, requires reassessment or is unavailable. These are conceptual applicability distinctions, not a final state taxonomy. A new or updated scoped assertion identifies its actual supporting basis without silently revising historical report meaning.
- Re-evaluation preserves actual test coverage, gaps, reasons for focused or deferred work, relevant versions/configurations, dependencies and known limitations. New Evaluation execution remains subject to current permissions, contracts, resources and policy; Evaluation itself grants no execution, disclosure or publication rights.
- When Evaluation uses analytical execution, ADR-024/025's immutable-mandate and authorized-adaptation boundaries remain in force. Materially changed analytical execution uses a new linked Run. Reuse under ADR-027/029/034 preserves producing and consuming context and is not an automatic transfer of verification.

## Rationale

Change- and risk-based coverage can target meaningful regressions while explicit applicability protects consumers from unsupported quality claims. Historical evidence remains useful without pretending it tested new configurations.

## Consequences

### Positive

Focused re-evaluation can consider valid prior evidence and expose the actual scope of new support. Quality assertions remain accountable when dependencies or assessment context change.

### Trade-offs

A limited testing effort may support only a limited assertion. Unknown impact, inaccessible benchmarks or insufficient resources can leave quality claims requiring reassessment or unavailable rather than yield a general verification.

## Non-Decisions

- **OPEN QUESTION:** Final risk thresholds, change-impact algorithms, schedules, detailed coverage methods, mandatory scoring formulas and universal certification rules.
- Detailed assertion/verification representations and criteria, dependency propagation, policy enforcement, schemas/APIs and technologies remain open.
- No automatic verification inheritance, blanket retest-all rule, mandatory certification gate, implementation product, licensing, pricing or business-model decision is introduced.

## Related Architecture

- [ADR-006: Pack composition does not imply quality improvement](0006-pack-composition-does-not-imply-quality-improvement.md)
- [ADR-016: Mandatory provenance core](0016-mandatory-provenance-core.md)
- [ADR-024: One analytical mandate per Run](0024-one-analytical-mandate-per-run.md)
- [ADR-027: Provenance-preserving internal reuse](0027-provenance-preserving-internal-reuse.md)
- [ADR-029: Dependency-aware stale and downstream invalidation semantics](0029-dependency-aware-stale-and-invalidation-semantics.md)
- [ADR-034: Dependency-Aware Recalculation Control](0034-dependency-aware-recalculation-control.md)
- [ADR-049: Multi-Level Evaluation](0049-multi-level-evaluation.md)
- [Evaluation System](../evaluation-system.md)
- [Intelligence Pack Model](../intelligence-pack-model.md)
- [Operations and Diagnostics](../operations-and-diagnostics.md)
- [Security, Privacy, and Access](../security-privacy-and-access.md)
