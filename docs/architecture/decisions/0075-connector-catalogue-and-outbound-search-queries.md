# ADR-075: Connector Catalogue, One Connector Interface and Outbound Search Queries as an Authorized Way Out

Status: Proposed

Decision context: Owner request of 26 November 2026 (Europe/Berlin), section 6 of the research planner brief (scientific, bibliographic, political, economic and international sources). Concept: [docs/rechercheplaner.md](../../rechercheplaner.md), sections 8 and 11. Not accepted until the owner accepts it.

Historical relationship: Makes the query part of the planned [ADR-063](0063-configurable-public-data-access.md) concrete for direct source access (mode C): queries can reveal confidential research interests, and results used as evidence need a captured original. Extends [ADR-071](0071-workspace-protection-levels-and-one-authorization.md) by one way out and one protection level. Carries out the audit item K5 (one connector interface, [plan.md](../../plan.md#architekturentscheidungen-aus-dem-audit-vom-25112026)) once for monitoring and the research planner. Applies [ADR-035](0035-host-controlled-access-and-pack-restrictions.md), [ADR-037](0037-composable-retrieval-capabilities.md), [ADR-038](0038-retrieval-coverage-and-limitations.md) and [ADR-059](0059-multimodal-assets-and-original-integrity.md).

## Context

The planner should choose suitable sources per question, never search everything. Many candidate sources list works whose full text is not accessible or not redistributable. Today's connectors are called from the command line and send search terms to the provider without passing `authorize`; `Way.NETWORK` is refused for every level, but it is not used for these calls. Automated research would send model-varied terms on its own, and a prepared document could steer a model to put confidential text into a query.

## Decision

- **One connector interface** in `acquisition/`: metadata search, parts to fetch through `collect` where lawfully accessible, and references where the source offers them. Existing connectors move to it step by step; monitoring step 2 uses the same interface.
- **A connector catalogue** extends `acquisition/sources.py`: capabilities, access (key, cost, rate limit), terms and their check date, full-text status, personal data, and whether a source check document exists. A source without a completed check cannot be chosen in a research concept.
- **Full text is never assumed.** Each candidate carries its access status (metadata only, open full text with licence, not accessible). Claims arise only from stored originals; a work without lawful full text stays a metadata candidate until a person imports it through the import core.
- **Search responses are stored as small originals** (query, time, provider, SHA-256), so candidates are traceable and, where the source is stable, reproducible.
- **An outbound search query is a way out.** `authorize` gets a new way for "search query to a public interface", with a permission of its own (none of today's levels implies it). The research loop sends every external query through it. A new protection level refuses all outbound queries (fully private operation, ADR-063 mode D); its name and whether it includes `keine_externe_ki` are for the owner to decide. Levels stay only stricter.
- **Query content is controlled outside the model:** the context for proposing queries holds only the agreement, the concept and metadata of public sources, never content of internal or confidential originals (decided by source restrictions); queries have length and character limits; a workspace may restrict queries to the approved term list and its combinations; every query is logged.
- The command-line connectors keep working; they pass the same check from the step that introduces it.

## Rationale

A query is information about the research. Treating it as a way out, decided at the one existing authorization point, keeps confidential workspaces closed and makes the new risk of model-written queries manageable without trusting the model.

## Consequences

### Positive

- One interface and one catalogue for monitoring and research; sources are chosen with stated reasons.
- Confidential or fully private workspaces cannot leak research interests through automated queries.

### Trade-offs

- Each new source needs a written check before it can be used.
- Existing connector calls gain an authorization step and stored responses use some storage.

## Non-Decisions

The order and selection of new connectors, ranking and deduplication algorithms across sources, caching, the name of the new protection level, and terms of any specific provider (each is checked before integration).

## Related Architecture

[ADR-073](0073-research-projects-and-approval-gates.md), [ADR-074](0074-bounded-adaptive-research-execution.md), [docs/rechercheplaner.md](../../rechercheplaner.md), [docs/lobby-registers.md](../../lobby-registers.md).
