# ADR-053: Publication, Adoption and Execution Trust Boundaries

Status: Accepted

Decision context: Architecture v0.10. Accepted owner decision: **5B — Separation of Publication, Adoption and Execution Trust**.

Historical relationship: Extends the existing single Pack model, version/fork attribution and distinction between publication, Evaluation and Host execution grants. Preserves ADR-006's composition Evaluation scope, ADR-007's absence of privileged AI trust, ADR-024/025's immutable mandate and compatible adaptation, ADR-030 contracts, and ADR-035/040 current restrictions/lifecycle. It clarifies conceptual lifecycle responsibilities without resolving packaging, installation or activation mechanisms or replacing earlier accepted decisions.

## Context

Published or locally installed content can appear trusted merely because it is visible, popular, compatible or evaluated in another context. These signals answer different questions from whether an actual operation is authorized and suitable for a particular analytical mandate.

## Decision

- Distinguish discovering, publishing, adopting, validating, activating and executing Intelligence Packs as conceptual responsibilities, not a mandatory technical sequence or separate services. Publication makes an artifact available only within its authorized publication context.
- Discoverability establishes neither compatibility, safety, Evaluation quality nor execution authority. Adoption or installation does not automatically authorize activation or execution. A locally available private Pack need not be publicly published.
- Artifact origin, Provenance and integrity remain distinct from analytical correctness and trustworthy execution behavior. Compatibility assessment does not establish domain quality, and Evaluation status does not grant execution permissions.
- Actual execution requires Host-granted capabilities, current binding restrictions, applicable mandate, contracts and resource limits under existing architecture. Registry information, Evaluation Boards, Pack definitions, generated content and earlier successful use cannot independently grant capabilities.
- Executable extensions receive no privileged trust because they are published, popular, commercial, manually written or AI-generated. Public and private Packs remain one conceptual model with the same authority and Evaluation boundaries.
- `UNVERIFIED` Packs may remain discoverable and usable where actual Host policy permits. A particular Evaluation Board must not become a mandatory publication gatekeeper. Quality assertions retain their own tested configuration/task basis under ADR-006/049/050.
- Pack versions, forks and updates remain distinguishable and attributable. An updated or substituted Pack cannot silently change a started Run's accepted analytical mandate. Material analytical changes require a new linked Run under ADR-024; permitted compatible adaptation remains under ADR-025 with actual producing context.
- Relevant failures and unmet compatibility or capability conditions remain visible rather than appearing as successful complete execution. Authorized partial work retains its omissions, output-use limits and uncertainty under ADR-030/032/033.

## Rationale

Separate lifecycle and trust responsibilities prevent community visibility, installation or quality statements from becoming permission authorities while allowing useful adoption of public and private Packs.

## Consequences

### Positive

Users can distinguish what is discoverable, available, compatible, evaluated and actually permitted. Pack choice and updates remain attributable without granting privileged trust or silently changing active analysis.

### Trade-offs

A visible, installed or well-evaluated Pack may still be incompatible or unauthorized for a task. Independent validation and visible limitations remain necessary, and local availability alone cannot guarantee successful execution.

## Non-Decisions

- **OPEN QUESTION:** Package formats, signing/integrity mechanisms, installation workflows, detailed loading/validation/activation and dependency resolution, compatibility algorithms and activation interfaces.
- **OPEN QUESTION:** Isolation/sandboxing, identity and exact permission enforcement, detailed lifecycle representations and update mechanisms.
- No packaging product, mandatory publication pipeline, new permission hierarchy, universal trust score, schema, API, technology, commercial edition, pricing or licensing decision is selected. Remaining Pack Lifecycle and AI Components work is not declared complete.

## Related Architecture

- [Community Registry and Exchange](../community-registry.md)
- [Intelligence Pack Model](../intelligence-pack-model.md)
- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md)
- [Evaluation System](../evaluation-system.md)
- [Security, Privacy, and Access](../security-privacy-and-access.md)
- [ADR-006: Pack composition does not imply quality improvement](0006-pack-composition-does-not-imply-quality-improvement.md)
- [ADR-007: AI-generated Packs receive no privileged trust](0007-ai-generated-packs-receive-no-privileged-trust.md)
- [ADR-024: One analytical mandate per Run](0024-one-analytical-mandate-per-run.md)
- [ADR-035: Host-Controlled Access and Pack Restrictions](0035-host-controlled-access-and-pack-restrictions.md)
- [ADR-050: Change- and Risk-Based Re-Evaluation](0050-change-and-risk-based-re-evaluation.md)
- [ADR-052: Local-First Community Registry Architecture](0052-local-first-community-registry-architecture.md)
