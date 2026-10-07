# ADR-016: Mandatory provenance core

Status: Accepted

Decision reference: AR-05-08 — Architecture v0.5.

## Context

Configurable diagnostics alone cannot guarantee that an auditor can distinguish producing analysis, execution, policy, and human judgement.

## Decision

- Every Analysis Run must retain mandatory Provenance sufficient to reconstruct how outputs were produced, even when optional forensic detail is disabled.
- At minimum retain Analysis Run, Analysis Step, Execution Attempt, Actor or Component, Component Version, Intelligence Pack and Pack Version where applicable, Input References, Output References, Evidence References, Execution Status, Timestamp, and Configuration Fingerprint. Explicitly identify non-Pack execution and unavailable Evidence rather than inventing references.
- AI execution additionally retains Model Identity, Model Version, Prompt or Prompt-Template Identity, Context References, and Tool Outputs / Tool References, with actual configuration and required Evaluation context.
- Preserve Plan/Revision, authority/validation, policy, budget, and decision history. Distinguish evidence, analytical, execution, and human-decision Provenance, including AI, Runtime, and policy decisions.
- Raw intermediate payloads need not be retained forever. Missing/restricted/deleted content and its effects on auditability or reproducibility must be disclosed; opaque fingerprints alone do not establish full reconstruction.

Auditability requires reconstructability of decisions, inputs, authority, configuration, execution history, and known limitations, not deterministic reproduction of every analytical or AI output. Provenance must explain how and under which authority a result was produced. Exact replay may be impossible due to non-deterministic models, unavailable services or historical models, changed third-party state, or deleted/restricted data; that limitation must be visible. Auditability must not be described as deterministic reproducibility, and configuration fingerprints alone are insufficient without meaningfully reconstructible execution context.

## Rationale

Attribution and explainability require a minimum independent of deployment detail preferences, without promising infinite retention or deterministic AI replay.

## Consequences

### Positive

Auditors can follow a Finding to its producing Attempt, inputs, Evidence, Plan, and separate review decisions.

### Trade-offs

Privacy, rights, proprietary content, non-determinism, and deletion can limit replay; those limitations remain explicit.

## Non-Decisions

No provenance schema, ID/fingerprint algorithm, persistence architecture, raw-payload retention duration, or exact replay guarantee is selected. Protected audit access, audit retention periods, reproducibility tiers, and optional forensic logging/detail-level contracts remain OPEN QUESTION for v0.6.

This decision selects no implementation technology, detailed schema/API, licensing terms, pricing, or business model.

## Related Architecture

Related concepts and dependencies: Provenance and Evidence; Plan Revisions; Attempts; Findings; Assessments/Resolutions; Evaluation.

- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md)
- [Overall Architecture](../overall-architecture.md)
- [Core Concepts](../core-concepts.md)
- [Provenance and Evidence](../provenance-evidence.md)
