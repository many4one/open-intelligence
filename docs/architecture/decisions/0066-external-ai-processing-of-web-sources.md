# ADR-066: External AI Processing of Documents from Public Websites

Status: Accepted; amended by [ADR-067](0067-public-sources-permit-external-ai-processing.md) (no per-website check required; a known prohibition still wins)

Decision context: Owner decisions of 23 November 2026 (Europe/Berlin): "External model processing is allowed unless explicitly forbidden by the website"; the permission must match the source that was actually checked; and the check is made once per website, on its imprint or terms of use, not per law.

Historical relationship: Applies [ADR-039](0039-controlled-external-ai-processing.md) and [ADR-035](0035-host-controlled-access-and-pack-restrictions.md) to documents that connectors read from public websites (written statements of Bundestag hearings, statements from ministry consultations). No earlier decision is superseded.

## Context

ADR-039 permits sending content to an external model only when the source's restrictions allow it and the operator enables it. For documents read from websites, the connectors so far denied it by default, even where the website's terms say nothing about AI. The ministries publish consultation statements without forbidding their processing by AI, and the owner does not want to forbid it either.

## Decision

- A document read from a public website carries `EXTERNAL_PROCESS` in its source restrictions if **the website's imprint or terms of use were checked and say nothing that forbids processing by AI**. The check is made once per website and covers every page and project on it; projects, cover letters and single documents are not checked one by one.
- A website nobody checked is not permitted. A check of one website never stands in for another.
- Checks are recorded in the code under review (`TermsCheck`: what was read, when, what it says, the prohibition quoted if any). Every stored original carries the decision, the check it rests on and what was not checked (the documents' own text).
- An explicit prohibition names AI or model processing (in the imprint, the terms of use or a machine-readable reservation). A general copyright notice or a "private use only" clause is not an explicit prohibition.
- The operator's opt-in per run, the recording of provider, model, configuration and content, and every other part of ADR-039 stay unchanged.
- Permission for external processing does not permit passing a document on to people. Full-text bans (`sources.NO_FULL_TEXT`, `full_text_disclosure: false`) and quotation limits stay as they are.
- Restrictions are stored with each original when it is stored. Originals stored earlier keep their narrower restrictions until they are explicitly changed.

## Consequences

Statements can be analysed with an external model where the website was checked and the operator chooses to. Collecting from a website that was not checked stores the statements without that permission and says why; recording a check needs a change under review. If a website adds an explicit prohibition, the recorded check must change, and newly stored originals carry it. Already stored originals need an explicit update.
