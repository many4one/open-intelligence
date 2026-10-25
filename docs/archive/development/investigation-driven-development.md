# Investigation-Driven Development

Investigation-Driven Development (IDD) is Open Intelligence's primary strategy
for implementation and validation in the current development phase. Select work
by its demonstrable investigative value, using the recurring cycle below.

The earlier architecture-first phase established conceptual foundations across
Architecture v0.1–v0.10 and subsequent accepted extensions. That history remains
intact. IDD now guides implementation priorities; it does not replace accepted
architecture, promote proposals, or claim that the earlier phase followed IDD.
See the [architecture roadmap](../../architecture/architecture-roadmap.md) and
[accepted ADR index](../../architecture/decisions/README.md).

## Principles

### Research First

Significant new implementation work should answer a concrete investigative
question or an explicitly justified enabling requirement. Explain which observed
obstacle the requirement removes, why existing capabilities are insufficient and
how the investigation will demonstrate improvement. Security or integrity fixes
can be enabling work without promising an immediate new finding.

### Evidence First

Conclusions remain traceable to supporting original sources, their exact versions
and locations, with the supporting assertion, qualifications and producing
context intact. A plausible connection, a source URL or successful Core admission
does not establish semantic support or truth. Preserve contradictory evidence
and distinguish source assertions from analytical interpretations.

### Smallest Useful Implementation

Prefer the smallest implementation that advances the current investigation.
Avoid speculative generalization, unnecessary abstractions, additional
infrastructure and premature optimization. A narrow, explicit supported profile
is useful when its limits are visible. Do not require a complete platform first.

### Reuse Before Expansion

Inspect existing Core, Runtime, Pack, Evidence, Provenance and storage
capabilities before introducing components. Reuse compatible functionality under
current authority, actual input/version bindings and effective contracts.
Preserve original producer context; reused results are not freshly computed or
newly verified. A capability implemented for LEI XML is not automatically an SEC
document importer or a general relationship extractor.

### Human-Understandable Results

Users without programming expertise must be able to inspect and evaluate
results. Present the question, findings, relationship meaning, original passages,
dates, gaps and uncertainty in readable language. Make comparison with the
original possible without requiring code, JSON or dependency-graph inspection.
A readable local report can meet this goal before a graphical interface exists.

### Continuous Real-World Validation

Prefer authentic, versioned and legally usable source materials to evaluate
investigative usefulness. Record source identity, acquisition/version context,
integrity, permitted use and coverage limits. Public accessibility alone does
not authorize retention, combination, redistribution or external AI processing.
Synthetic data remains appropriate for isolated tests, edge cases and security
validation; it cannot establish performance on authentic investigations.

### Separate Technical and Investigative Quality

Evaluate technical correctness and investigative usefulness separately. Technical
checks address contracts, references, authorization, resource bounds, failures
and supported persistence. Investigative evaluation compares actual outputs
against independently checked reference findings and examines meaning, identity,
temporal accuracy, omissions, unsupported assertions and usefulness to a reader.
Passing automated tests establishes neither correct nor useful findings.
Reference judgements retain their author, method, evidence, version, assumptions
and disputes; they are not universal Core truth.

### Preserve Architecture and Security

IDD must not bypass accepted ADRs, authorization, source restrictions, Provenance,
uncertainty handling or resource constraints. Keep analytical Claims, Evidence,
Interpretations, human review and permissions distinct. Material changes to a
started analytical mandate require a new linked Run. Report unsupported work,
blocked access or insufficient resources honestly. If an actual architectural
contradiction arises, propose it separately; do not silently alter or accept a
decision to complete a demonstration.

## Recurring development cycle

1. **Define a specific investigative question.** State the bounded question,
   intended reader, temporal scope and what would count as useful progress.
2. **Identify relevant available sources.** Check actual availability, versions,
   rights and restrictions; record candidates and unsuccessful searches without
   assuming matching records exist.
3. **Establish independently verifiable reference findings.** Inspect originals
   independently of system extraction. Record exact passages/locations, identity
   reasoning, dates, reviewer/method and qualifications before comparison. A
   copied system answer is not an independent reference.
4. **Identify capabilities already implemented.** Inspect current code, reports
   and relevant open PRs; distinguish available, bounded, partial and planned work.
5. **Determine the smallest missing capability.** Explain the observed gap,
   reuse options, enabling requirements, scope and acceptance evidence.
6. **Implement and test that capability.** Use a focused change with applicable
   contracts, authority and security checks; preserve existing coverage.
7. **Execute the real investigation.** Use the selected versioned sources and
   record actual configuration, producing context and execution limitations.
8. **Compare system results with verified reference findings.** Inspect each
   relationship's identity, type, direction, time, quotation and uncertainty;
   record matches, omissions and unsupported or misinterpreted outputs.
9. **Record discoveries, errors, limitations and unresolved questions.** Separate
   technical outcomes, investigative usefulness and human assessment. Retain
   attributable reference corrections and prior comparison context.
10. **Select the next task by observed investigative value.** Choose the smallest
    useful next step, including correction, better evidence or stopping when
    sources cannot answer the question. Expand architecture only when justified.

Repeat this cycle incrementally. A partial or negative result may be useful;
missing evidence does not prove that no relationship exists. No relationship
count warrants fabrication or retrospective narrowing of a Run's mandate.

## Parallel evaluation of the methodology

IDD is a proposed and experimentally applied methodology, not an empirically
validated superior method. The [IDD methodology study](../research/idd-methodology-study.md)
evaluates its efficiency, maintainability, investigative usefulness and human
comprehensibility alongside practical development: a historical pre-IDD baseline,
prospective INV-001 cycles and later investigations. This is an exploratory
longitudinal case study; historical comparisons do not establish causation.

Keep the ten-step cycle above. Before the first INV-001 implementation cycle,
record its baseline; at cycle start record the intended useful outcome and
comparison basis, and at steps 9–10 append the study's minimal observations to
the existing investigation record or a linked Markdown note. Include measurable
effort, changes/reuse, failures/rework, output/reference comparison, actual reader
observations and evidence supporting or contradicting IDD. Mark absent data
`unknown` or `not measured`; preserve negative and unsuccessful outcomes.

TDD, automated regression testing, BDD and acceptance testing remain compatible
with IDD. Passing tests, code volume, relationship counts and a successful demo
are insufficient proof of method effectiveness. Research recording must not block
necessary security fixes: append available observations afterward when needed.
No telemetry, research framework, new approval process or architectural decision
is introduced; INV-001 remains the first bounded practical case.

## What to record per cycle

Keep a small readable investigation record rather than adding a new framework:

- Question and scope; selected source/version identifiers, original locations,
  integrity, acquisition context, rights and coverage gaps.
- Separately labeled reference findings, candidate relationships, actual system
  results and missing information; reference author/method and comparison basis.
- Existing capabilities reused, smallest change, actual commit/component/Pack
  versions and configuration, Run/Attempt references where executed.
- Technical checks and their scope; separate investigative comparison, errors,
  omissions, uncertainty and reader feedback where actually obtained.
- Retention/restart limitations, unresolved questions and next task with its
  expected investigative benefit. Do not label unperformed checks as passed.

## Accepted architecture reused

The [ADR index](../../architecture/decisions/README.md) governs current applicability;
this table is a reading aid, not a replacement or exhaustive exemption list.

| Existing decisions | Application to IDD |
| --- | --- |
| ADR-001–003, ADR-008 | Truth-neutral Core; relationships grounded in Claims and Evidence; reviewable identity decisions. |
| ADR-004, ADR-016, ADR-023 | Analysis remains outside Core; mandatory attributable Provenance; understandable human results. |
| ADR-015, ADR-024, ADR-027–034 | Bounded resources, immutable mandates, conditional reuse and effective contracts; separate completeness and structured uncertainty. |
| ADR-035–040, ADR-045–048 | Current Host authority, purpose/source restrictions, honest coverage, controlled external processing, lifecycle and distinct disclosure/action authority. |
| ADR-049–051 | Scoped evaluation, change-relevant checks, independent and potentially disputed reference bases. |
| ADR-055, ADR-058–061 | Independent local operation, original integrity, logical storage roles, scope isolation and persistence/lifecycle claims limited to demonstrated profiles. |

## Current investigation and readiness

[INV-001 — Economic Network of Giancarlo Devasini](../investigations/INV-001-tether-devasini.md)
defines the first real investigative target and its SEC demonstration. Definition
readiness is distinct from source readiness and implemented investigative ability.
This process document introduces no new ADR or production capability.

At the reviewed baseline `f9475cf2a52d2340972007b50082c40468c2d893`
(24 October 2026, Europe/Berlin), MVP1-08 is merged in
[PR #21](https://github.com/many4one/open-intelligence/pull/21), and ADR-058–061
are Accepted following [PR #22](https://github.com/many4one/open-intelligence/pull/22).
No open PR was returned by the pre-edit repository query. Historical reports
retain their original draft/proposal context. The local store persists originals
and descriptive capture metadata, not complete analytical results; INV-001 has
not been executed by this documentation change.
