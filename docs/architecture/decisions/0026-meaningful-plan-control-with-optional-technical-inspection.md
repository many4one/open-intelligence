# ADR-026: Meaningful plan control with optional technical inspection

Status: Accepted

Decision context: Architecture v0.6 simplification pass.

Historical relationship: Refines ADR-018 presentation requirements without removing pre-execution inspectability, editability, explainability, or validation.

## Context

An editable AI Plan should not require every operator to understand the Execution Graph or low-level component settings.

## Decision

- AI-generated Plans remain Draft Plans, inspectable and editable by authorized humans before execution. Edits require validation and applicable approval.
- A default human-facing Plan may explain purpose, selected capabilities/Packs, expected scope, important external data/services, resource/cost ranges, important permissions, and significant limitations.
- Individual Steps, graph structure, dependencies, model/component choices, and low-level configuration may be available through advanced inspection rather than required in default interaction.
- Inspectability does not imply mandatory exposure of internal complexity. Detail that changes meaningful choices, risk, scope, or authority must still be understandable.
- After execution starts, material analytical changes use a new Run under ADR-024, not analytical Plan Revisions in the active Run.

## Rationale

Human control depends on meaningful choices and consequences, not compulsory inspection of every internal setting.

## Consequences

### Positive

Nontechnical operators retain control while experts and auditors can inspect the precise execution model.

### Trade-offs

Summarized Plans must convey important uncertainty and limitations without falsely promising precision or completeness.

## Non-Decisions

No UI layout, edit API, advanced feature tier, universal manual approval procedure, or final plan summary schema is selected.

No implementation technology, detailed schema/API, deployment arrangement, licence, pricing, or product choice is introduced.

## Related Architecture

- [ADR-018](0018-human-editable-ai-plans.md)
- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md)
- [Overall Architecture](../overall-architecture.md)
- [Vision](../vision.md)
- [Provenance and Evidence](../provenance-evidence.md)
