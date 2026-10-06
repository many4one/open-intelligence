# Architecture Decision Records – Foundation v0.1

This directory provides the foundation for future Architecture Decision Records (ADRs). The architecture draft v0.1 does not yet make decisions about databases, programming languages, frameworks, Vector Stores, graph databases, or LLM providers.

## Process

An open question is closed only by a traceably documented decision. An ADR describes context, requirements, alternatives, the decision, and consequences. Technology selection should be justified by the development workflow, domain requirements, and appropriate Evaluation.

Proposed convention: `NNNN-short-title.md`, numbered sequentially. If the direction later changes, an accepted ADR is superseded by a new ADR; the historical rationale is retained. The corresponding architecture text and its `OPEN QUESTION` are then updated.

## Template for Future ADRs

```markdown
# NNNN – Title

Status: Proposed | Accepted | Rejected | Superseded
Date: YYYY-MM-DD
Responsible parties / Participants:
Reference: Architectural question, task, or earlier ADRs

## Context and Problem

## Requirements and Decision Criteria

## Alternatives Considered

## Decision and Rationale

## Consequences and Limitations

## Validation / Evaluation

## Supersession and Remaining Open Questions
```

## Initial Potential Decision Topics

- **OPEN QUESTION:** Formalisation of the Core schema and Provenance locators.
- **OPEN QUESTION:** Pack format, versioning, and compatibility contract.
- **OPEN QUESTION:** Evaluation protocol and scope of verification statements.
- **OPEN QUESTION:** Execution isolation and permissions for Pack components.
- **OPEN QUESTION:** Technical implementation after review of these domain requirements.

There are no accepted ADRs in v0.1 yet. This list does not prioritise any technology and does not pre-empt a decision.
