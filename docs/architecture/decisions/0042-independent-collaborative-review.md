# ADR-042: Independent Collaborative Review

Status: Accepted

Decision context: Architecture v0.9. Confirmed owner decision: **2C — Independent Collaborative Review**.

Historical relationship: Extends ADR-021's independent Finding Assessments and attributable reconsideration through ADR-041's common review context. Preserves ADR-005's competing views, ADR-022's separate scoped Resolution authority, ADR-023's simple human model, ADR-016 Provenance, and ADR-035/036/040 restrictions. It neither replaces the Finding-specific states nor supersedes earlier accepted decisions.

## Context

Multiple reviewers may disagree or work concurrently. A mutable shared approval flag would erase their contributions, while task assignment could be mistaken for authority to decide or act. Collaboration must also work when one authorized person performs the relevant responsibilities.

## Decision

- Support collaboration through independent review contributions, explicit responsibilities, and traceable concurrent activity. Multiple authorized reviewers may independently evaluate the same target; conflicting opinions coexist without automatically overwriting one another.
- Each contribution retains its reviewer, target/version and scope, Evidence/context considered, reasoning, timing, uncertainty and history. Concurrent activity must preserve individual contributions and decision context rather than silently replacing a previously accepted decision with a competing change.
- Reviewers may reconsider their own earlier decisions through attributable revisions or supersession appropriate to the target, preserving applicable history. Under ADR-021, a changed Finding Assessment is a new Assessment explicitly superseding that reviewer's earlier Assessment; it does not automatically supersede someone else's judgement.
- Review tasks may be assigned, accepted, reassigned, deferred or escalated under applicable authority. Assignment identifies responsibility; it does not automatically grant authority to accept a Finding, issue a Resolution, release an output or execute an action. Accepting a task is distinct from accepting its review target.
- Collaboration respects actor-specific current access permissions, purpose-bound use, source/derived restrictions, and protected metadata under the shared security authority. Task descriptions, target identifiers, review comments and reviewer context cannot become alternative disclosure paths. Limited access to Evidence remains a limitation, not proof that no Evidence exists.
- Conflicting or competing changes must not silently replace previously accepted decisions. No universal last-writer-wins policy or automatic majority-based truth is established. Different users may legitimately reach different conclusions; disagreement is analytical information, not an automatic system failure.
- A single-user installation remains usable without mandatory team workflows or artificial multi-person approval. One person may fulfill several responsibilities when applicable Host policy grants the necessary authority; their responsibilities and attributable decisions remain distinct. This does not waive access, risk, disclosure, or action boundaries.

## Rationale

Independent contributions preserve the information in disagreement and changing opinions. Separating collaboration from authority supports both teams and individuals without making participation a grant or concurrency a mechanism for erasing history.

## Consequences

### Positive

Reviewers can contribute and reconsider without destroying others' context. Assignments communicate responsibility, and single-user use remains practical while retaining accountable decisions.

### Trade-offs

Several valid contributions may remain unresolved or incompatible. Actor-specific access can limit comparisons, and preserving concurrent context requires more than a single mutable review status.

## Non-Decisions

- **OPEN QUESTION:** Locking, concurrent editing and conflict-resolution algorithms, notifications, task scheduling, assignment mechanisms, collaboration UI, persistence models, and exact conflict-detection mechanisms.
- No universal last-writer-wins rule, voting formula, mandatory reviewer count, automatic decision authority, detailed review-task state vocabulary or implementation mechanism is selected.
- Detailed schemas, APIs, technologies, infrastructure, commercial models, licensing and pricing remain undecided.

## Related Architecture

- [ADR-005: Competing Interpretations may coexist](0005-competing-interpretations-may-coexist.md)
- [ADR-021: Separate human Assessments from Findings](0021-separate-human-assessments-from-findings.md)
- [ADR-022: Explicit Resolution and configurable resolution authority](0022-explicit-resolution-and-configurable-resolution-authority.md)
- [ADR-035: Host-Controlled Access and Pack Restrictions](0035-host-controlled-access-and-pack-restrictions.md)
- [ADR-041: Extensible Human Review Model](0041-extensible-human-review-model.md)
- [ADR-043: Scoped Resolution Authority and Escalation](0043-scoped-resolution-authority-and-escalation.md)
- [Human Review and Collaboration](../human-review-and-collaboration.md)
- [Security, Privacy, and Access](../security-privacy-and-access.md)
- [Provenance and Evidence](../provenance-evidence.md)
