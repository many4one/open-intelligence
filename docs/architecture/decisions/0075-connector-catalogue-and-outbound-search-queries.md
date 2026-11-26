# ADR-075: One Authorization for Every Outbound Source Access, Released Outbound Terms and the Level `rein_lokal`

Status: Proposed

Decision context: Owner request of 26 November 2026 (Europe/Berlin), section 6 of the research planner brief, and the owner's review of PR #170 (complete security architecture; decision F2). Concept and tests: [docs/rechercheplaner.md](../../rechercheplaner.md), sections 9, 12 and 13.4 (S1–S12). Not accepted until the owner accepts it.

Historical relationship: Makes the planned [ADR-063](0063-configurable-public-data-access.md) concrete for direct source access (mode C) and fully private operation (mode D): queries can reveal confidential research interests, and results used as evidence need a captured original. Extends [ADR-071](0071-workspace-protection-levels-and-one-authorization.md) by one way out and one protection level; weakens no existing rule. Carries out the audit item K5 (one connector interface, [plan.md](../../plan.md#architekturentscheidungen-aus-dem-audit-vom-25112026)) once for command line, monitoring and the research planner. Applies [ADR-035](0035-host-controlled-access-and-pack-restrictions.md), [ADR-037](0037-composable-retrieval-capabilities.md), [ADR-038](0038-retrieval-coverage-and-limitations.md), [ADR-040](0040-revocation-and-derived-information-lifecycle.md) and [ADR-059](0059-multimodal-assets-and-original-integrity.md).

## Context

Today every connector fetches through `acquisition/http.py` `Fetcher`, but no fetch asks `authorize`: `Way.NETWORK` is refused for every level, yet it is not asked for these requests. A request already discloses what is being researched, and so do follow-up requests for the references or documents of a selected work. Automated research would send requests on its own, and a prepared document could steer a model to put confidential text into one. Not only documents are confidential: agreements, concepts, notes and the selection and metadata of candidates reveal the direction of research.

## Decision

- **Every external network access of a connector is a way out**: search requests, reference following, document fetches, every redirect hop, and any other connector request (tables of contents, metadata, robots.txt). It is decided by `authorize` under a new way, **source access**, with a permission of its own that no existing level implies. `Fetcher.get` sends nothing without a source-access decision for that workspace, connector and purpose, and decides every redirect again through `before_redirect` (host in the catalogue, current level, release). There is no other path for command line, monitoring or planner; an architecture test forbids network calls outside `acquisition/http.py` and `ai/model.py`. Model access stays `Way.EXTERNAL_AI` through `GuardedModel`; only an operator-trusted endpoint counts as local.
- **Internal context and outbound context are separate.** Internal context (agreement, concept, notes, conversation, hypotheses, claims, internal originals, candidate selection and metadata) never shapes an outbound request. Outbound context is only the **outbound release** of the approved concept (terms, combinations and parameters per connector, and whether reference following and fetching found documents are allowed) plus metadata fetched from public sources. The function that forms requests receives outbound context only.
- **Confidential projects** (the default): automatically formed requests consist solely of released terms and parameters, combined deterministically; a model may only choose among released combinations; follow-up requests only if released. **Open projects** (chosen by a person): a model may propose variants, from outbound context only. Every request is logged.
- **Length and character limits are not protection** against disclosure; they only limit errors. Protection is the separation of contexts.
- **New level `rein_lokal`.** Levels are ordered `standard` < `keine_externe_ki` < `rein_lokal` and can only be made stricter. `rein_lokal` refuses external AI and all source access (and, as every level today, upload, publication and sending content over the network); local processing, imports by a person and a model on an operator-trusted local endpoint remain. An unknown level refuses everything as before.
- **No weakening:** source access is checked in addition to everything that applies today. In `standard` and `keine_externe_ki` the operator's standing permission keeps today's connector use possible, now decided and logged; `Way.NETWORK`, upload and publication stay refused.
- **One connector interface** (search, fetch parts through `collect`, references) and a **connector catalogue** extending `acquisition/sources.py` (hosts including redirect targets, capabilities, access and cost per request, rate limit, retry safety, terms and their check date, storage of responses, full-text status, personal data, source-check document). A source without a completed check cannot be chosen in a concept. **Full text is never assumed**; each candidate carries its access status, and a work without lawful full text stays a metadata candidate and a visible research limit.
- **Search responses are stored within what the source permits** as small originals (request, time, provider, SHA-256) under size, protection and deletion rules; where storing is not permitted, only identifiers and time are kept and the candidate is marked not reproducible. Deleting such an original removes or marks its candidates; stored requests and released terms are cleared like other protected content. What was already sent to a provider cannot be recalled; this stays a documented limit.

## Rationale

A request is information about the research. Treating every network access as a way out, decided at the one existing authorization point and enforced in the one fetch path, closes today's unchecked path and makes model-written requests safe without trusting the model or a filter.

## Consequences

### Positive

- One interface, one catalogue, one decision for every network access, whoever starts it.
- Confidential and fully local workspaces cannot leak research interests through requests, follow-ups or redirects.

### Trade-offs

- Existing connector calls gain an authorization step, and each new source needs a written check before use.
- Confidential projects need an explicit outbound release before automated research can query anything.

## Non-Decisions

How the operator's standing source-access permission is recorded (per workspace and connector in the manifest is recommended); the order of new connectors; ranking and deduplication across sources; caching; terms of any specific provider (checked before integration).

## Related Architecture

[ADR-073](0073-research-projects-and-approval-gates.md), [ADR-074](0074-bounded-adaptive-research-execution.md), [docs/rechercheplaner.md](../../rechercheplaner.md), [docs/lobby-registers.md](../../lobby-registers.md).
