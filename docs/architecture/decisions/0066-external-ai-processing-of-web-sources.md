# ADR-066: External AI Processing of Documents from Public Websites

Status: Accepted

Decision context: Owner decision of 23 November 2026 (Europe/Berlin): "External model processing is allowed unless explicitly forbidden by the website."

Historical relationship: Applies [ADR-039](0039-controlled-external-ai-processing.md) and [ADR-035](0035-host-controlled-access-and-pack-restrictions.md) to documents that connectors read from public websites (written statements of Bundestag hearings, statements from ministry consultations). No earlier decision is superseded.

## Context

ADR-039 permits sending content to an external model only when the source's restrictions allow it and the operator enables it. For documents read from websites, the connectors so far denied it by default, even where the website's terms say nothing about AI. The ministries publish consultation statements without forbidding their processing by AI, and the owner does not want to forbid it either.

## Decision

- A document read from a public website carries `EXTERNAL_PROCESS` in its source restrictions **unless the website explicitly forbids processing by external AI models**. Each connector records the result of its terms check (`EXTERNAL_AI_PROHIBITION`: `None`, or the prohibition quoted) and the check's date in its terms.
- An explicit prohibition is a statement in the website's terms, the imprint, the document or its cover letter, or a machine-readable reservation that names AI or model processing. A general copyright notice or a "private use only" clause is not an explicit prohibition of AI processing.
- The operator's opt-in per run, the recording of provider, model, configuration and content, and every other part of ADR-039 stay unchanged.
- Permission for external processing does not permit passing a document on to people. Full-text bans (`sources.NO_FULL_TEXT`, `full_text_disclosure: false`) and quotation limits stay as they are.
- Restrictions are stored with each original when it is stored. Originals stored earlier keep their narrower restrictions until they are explicitly changed.

## Consequences

Statements from hearings and consultations can be analysed with an external model when the operator chooses to. If a website adds an explicit prohibition, the connector's recorded check must change, and newly stored originals carry it. Already stored originals need an explicit update.
