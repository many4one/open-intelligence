# Open Intelligence – Pre-MVP1 Architecture Clarifications

Status: Proposed — MVP1 scope only; awaiting explicit owner approval of the three proposals.

This area proposes a minimal, domain-independent decision basis for the intended first implementation of Open Intelligence. It builds on the merged Architecture v0.1–v0.10. Accepted platform principles continue to apply; the narrower MVP1 profile below is not an accepted universal platform architecture, a completed MVP specification, or permission to begin implementation in this documentation task.

## Reading Guide

- [Architecture Clarifications](architecture-clarifications.md): responsibilities, conceptual interactions, validation limits, and the two-document example.
- [Proposed Decision Records](decision-records.md): MVP1-A, MVP1-B and MVP1-C, their scope, rationale, consequences and unresolved questions.
- [Architecture Roadmap](../architecture/architecture-roadmap.md): remaining platform-wide completeness review, lifecycle/AI-component work and later detailed contracts.
- [Accepted ADR index](../architecture/decisions/README.md): the unchanged platform decision sequence, ADR-001 through ADR-057.

## Proposed Profile and Existing Principles

| Proposal | Proposed MVP1 constraint | Accepted platform boundaries retained |
| --- | --- | --- |
| MVP1-A | Explicit authorized component/workflow production of Claim proposals, followed by controlled Core admission | Claims, Evidence, Findings and Interpretations remain distinct; structure and reference admissibility are not semantic support or truth |
| MVP1-B | Explicit local selection of a minimal General Intelligence Pack, Host validation, and permitted Runtime execution | The Pack stays separate and unprivileged; selection/installation cannot grant capabilities or alter a started mandate |
| MVP1-C | Replaceable provider-independent AI boundary, initially targeting local processing with output validation | Current permissions, actual model/configuration/context, untrusted-data handling and configuration-specific Evaluation remain mandatory |

The General Intelligence Pack can perform authorized extraction under this proposed profile. Its use here neither grants every Pack Claim-writing authority nor makes it a privileged Core component or a permanent special Pack class. The full platform's selection/activation and Claim-authority questions remain open beyond this profile.

## Before the First Implementation Increment

1. Obtain an explicit owner disposition for all three proposed records and preserve the agreed MVP1 scope. Their current **Proposed** status is not approval or a new accepted platform rule.
2. Bound the first increment: identify the intended task, permitted input/source-location context, selected Pack and component responsibilities, required AI capabilities, and minimum proposal/output and consumption contracts. Define only the increment's necessary structural/reference checks and authorization/use boundaries; full Claim/Evidence schemas and general lifecycle mechanisms remain open.
3. Agree observable acceptance checks for that increment: actual producer/configuration attribution; reference existence and admissibility without a truth verdict; visible invalid/incomplete/unsupported/uncertain output; no fabricated references; preserved competing assertions; denied-capability handling; and correct model-change/Evaluation and new-Run boundaries. This document describes responsibilities, not implemented tests or final thresholds.
4. Permit development with an identifiable deterministic test adapter and controlled fixtures when useful. It exercises contracts and validation without claiming real AI capabilities or analytical quality. Selecting a real model/runtime, obtaining capable model hardware, and performing configuration-specific Evaluation are separate later implementation/testing decisions, not prerequisites for starting development through that test boundary.

No actual model, runtime product, hardware, prompt format, communication protocol, schema, API, database or framework is selected here. No application code, executable workflow or infrastructure is implemented. General platform decisions remain under their own approval and design processes.

## Approval Readiness and Limits

These proposals are intended to be reviewable as one coherent, narrowly scoped MVP1 basis. Approval would concern these responsibilities and constraints; it would not certify analytical truth or quality, grant execution/disclosure permissions, settle the remaining platform-wide OPEN QUESTIONS, or imply that the full architecture is complete. The [decision records](decision-records.md) identify those limits explicitly.
