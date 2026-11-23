# ADR-066: External AI Processing of Documents from Public Websites

Status: Accepted

Decision context: Owner decisions of 23 November 2026 (Europe/Berlin): "External model processing is allowed unless explicitly forbidden by the website", and: the permission must match the source that was actually checked.

Historical relationship: Applies [ADR-039](0039-controlled-external-ai-processing.md) and [ADR-035](0035-host-controlled-access-and-pack-restrictions.md) to documents that connectors read from public websites (written statements of Bundestag hearings, statements from ministry consultations). No earlier decision is superseded.

## Context

ADR-039 permits sending content to an external model only when the source's restrictions allow it and the operator enables it. For documents read from websites, the connectors so far denied it by default, even where the website's terms say nothing about AI. The ministries publish consultation statements without forbidding their processing by AI, and the owner does not want to forbid it either.

## Decision

- A document read from a public website carries `EXTERNAL_PROCESS` in its source restrictions only if **every source that governs its use has been checked and none explicitly forbids processing by external AI models**. A source that was not checked is not permitted. A check of one website or project never stands in for another.
- What must be checked depends on the connector:
  - **Ministry consultations:** the imprint of the ministry's website, and the project's page with the ministry's cover letter to the associations. The two checks are separate; one ministry's check does not cover another ministry, and one project's check does not cover another project of the same ministry.
  - **Bundestag hearings:** the imprint of bundestag.de, which covers every page the connector reads; hearing pages have no cover letter.
- Checks are recorded in the code under review (`TermsCheck`: what was checked, when, what it says, the prohibition quoted if any). An operator may record a check of a project with `case consultation --external-ai-checked`; it is stored with the operator's name and date and counts only for that project.
- Every stored original carries the decision: whether processing is permitted, why, the checks it rests on, and what was not checked. The statements' own text is not checked.
- An explicit prohibition names AI or model processing, in the terms, the imprint, the project page, the cover letter or a machine-readable reservation. A general copyright notice or a "private use only" clause is not an explicit prohibition.
- The operator's opt-in per run, the recording of provider, model, configuration and content, and every other part of ADR-039 stay unchanged.
- Permission for external processing does not permit passing a document on to people. Full-text bans (`sources.NO_FULL_TEXT`, `full_text_disclosure: false`) and quotation limits stay as they are.
- Restrictions are stored with each original when it is stored. Originals stored earlier keep their narrower restrictions until they are explicitly changed.

## Consequences

Statements can be analysed with an external model where their sources were checked and the operator chooses to. Collecting from a ministry or project that was not checked stores the statements without that permission and says why. If a website adds an explicit prohibition, the recorded check must change, and newly stored originals carry it. Already stored originals need an explicit update.
