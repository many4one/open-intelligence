# ADR-051: Plural Benchmark References and Disputed Judgements

Status: Accepted

Decision context: Architecture v0.10. Accepted owner decision: **3B — Plural Benchmark References and Disputed Judgements**.

Historical relationship: Extends the Evaluation System's versioned references and plural Evaluation Boards. Preserves ADR-001/005's truth-neutrality and competing Interpretations, ADR-006's contextual comparison, ADR-016 Provenance, ADR-041/042's independent object-specific review, ADR-043's scoped authority, and ADR-035/036/040's access and lifecycle boundaries. Earlier accepted files remain unchanged; disputed reference answers do not become universal Core truth or a forced majority outcome.

## Context

Domain experts and Evaluation Boards may reasonably disagree about an exception, evidentiary interpretation or assessment basis. Silently replacing one answer as universally correct erases the context of earlier comparisons. Plural references still require a defined basis for each Evaluation and transparent limits on comparability.

## Decision

- Permit multiple justified benchmark references, expert Interpretations and Evaluation Board judgements to coexist where a domain question is genuinely disputed. Disagreement is visible rather than overwritten by one supposedly universal correct answer.
- Benchmark reference answers remain attributable to their author or reviewing authority, task, Evidence, assumptions, scope, version and assessment method. Each judgement retains its basis and relevant limitations rather than acquiring Core epistemic authority.
- Every particular benchmark comparison still defines the actual reference basis and Evaluation procedure used. Plural references do not permit an unspecified procedure or conceal the reference choice behind a result.
- Results using different reference bases must not be presented as directly comparable without appropriate context. Differences in assumptions, task/scope, versions or methods and their consequences for interpretation remain explicit; no universal score removes those differences.
- Reference disputes may lead to review, correction, alternative benchmark versions or explicitly qualified Evaluation. A changed reference basis does not retrospectively rewrite the historical meaning of earlier Evaluation Reports, their results or original inputs. Later assessments retain their new basis and relationship to prior work.
- Applicable review and scoped Resolution mechanisms may govern decisions within a particular workflow without making the Core an authority over universal truth. Independent judgements remain distinguishable; majority opinion does not automatically become truth, and Finding-specific Assessment/Resolution states are not universally imposed on benchmark references.
- Evaluation Boards may issue different scoped statements with reasoning, considered context and limitations visible to permitted consumers. No central Board or publication gatekeeper determines universal correctness.
- Current access restrictions and usage rights apply to benchmark data, reference Evidence and Evaluation results, including dispute context and protected metadata. Testing access does not grant public disclosure or publication rights. Restricted or deleted context and its implications for review/reproducibility remain explicit only within permitted disclosure scope.

## Rationale

Plural attributable references preserve legitimate domain disagreement while a specified comparison basis keeps Evaluation meaningful. Contextual comparability and historical integrity prevent changed judgements from rewriting prior evidence or claiming universal authority.

## Consequences

### Positive

Experts and Boards can publish independent contextual conclusions without erasing alternatives. Consumers can identify which reference basis supports a result and understand the implications of disputes or later correction.

### Trade-offs

Differently based results may remain incomparable or require qualified interpretation. Access restrictions can limit independent scrutiny, and disputed references may delay a workflow's scoped decision without implying execution failure.

## Non-Decisions

- **OPEN QUESTION:** Reference arbitration algorithms, voting procedures, benchmark acceptance thresholds, expert eligibility, detailed dispute workflows and Board governance mechanisms.
- No central truth authority, automatic majority judgement, universal correct-answer taxonomy, final review vocabulary, schema, API or implementation technology is selected.
- Detailed policy precedence, rights enforcement, retention/audit/deletion implementation, domain-specific regulatory requirements and commercial/licensing arrangements remain open.

## Related Architecture

- [ADR-001: Core is not a truth authority](0001-core-is-not-a-truth-authority.md)
- [ADR-005: Competing Interpretations may coexist](0005-competing-interpretations-may-coexist.md)
- [ADR-006: Pack composition does not imply quality improvement](0006-pack-composition-does-not-imply-quality-improvement.md)
- [ADR-041: Extensible Human Review Model](0041-extensible-human-review-model.md)
- [ADR-042: Independent Collaborative Review](0042-independent-collaborative-review.md)
- [ADR-043: Scoped Resolution Authority and Escalation](0043-scoped-resolution-authority-and-escalation.md)
- [ADR-049: Multi-Level Evaluation](0049-multi-level-evaluation.md)
- [Evaluation System](../evaluation-system.md)
- [Human Review and Collaboration](../human-review-and-collaboration.md)
- [Community Registry and Exchange](../community-registry.md)
- [Security, Privacy, and Access](../security-privacy-and-access.md)
