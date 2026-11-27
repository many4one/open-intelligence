# ADR-075: One Authorization for Every Outbound Source Access, Released Outbound Terms and the Level `rein_lokal`

Status: Accepted

Decision context: Owner request of 26 November 2026 (Europe/Berlin), section 6 of the research planner brief, and the owner's two reviews of PR #170 (complete security architecture; decisions F2 and V1, V2, V4, V7, V8). Concept and tests: [docs/rechercheplaner.md](../../rechercheplaner.md), sections 9, 12 and 13.4 (S1–S12). Accepted by the owner on 26 November 2026 (Europe/Berlin), explicitly, after the third review of PR #170. Accepted means binding for the steps that build it (Geltung „geplant“); nothing of it is implemented yet.

Historical relationship: Makes the planned [ADR-063](0063-configurable-public-data-access.md) concrete for direct source access (mode C) and fully private operation (mode D): queries can reveal confidential research interests, and results used as evidence need a captured original. Extends [ADR-071](0071-workspace-protection-levels-and-one-authorization.md) by one way out and one protection level; weakens no existing rule. Carries out the audit item K5 (one connector interface, [plan.md](../../plan.md#architekturentscheidungen-aus-dem-audit-vom-25112026)) once for command line, monitoring and the research planner. Applies [ADR-035](0035-host-controlled-access-and-pack-restrictions.md), [ADR-037](0037-composable-retrieval-capabilities.md), [ADR-038](0038-retrieval-coverage-and-limitations.md), [ADR-040](0040-revocation-and-derived-information-lifecycle.md) and [ADR-059](0059-multimodal-assets-and-original-integrity.md).

## Context

Today every connector fetches through `acquisition/http.py` `Fetcher`, but no fetch asks `authorize`: `Way.NETWORK` is refused for every level, yet it is not asked for these requests. A request already discloses what is being researched, and so do follow-up requests for the references or documents of a selected work. Automated research would send requests on its own, and a prepared document could steer a model to put confidential text into one. Not only documents are confidential: agreements, concepts, notes and the selection and metadata of candidates reveal the direction of research.

## Decision

- **Every external network access of a connector is a way out**: search requests, reference following, document fetches, every redirect hop, and any other connector request (tables of contents, metadata, robots.txt). It is decided by `authorize` under a new way, **source access**, with a permission of its own that no existing level implies. `Fetcher.get` sends nothing without a source-access decision for that workspace, connector and purpose, and decides every redirect again through `before_redirect` (host in the catalogue, current level, release). There is no other path for command line, monitoring or planner; an architecture test forbids network calls outside `acquisition/http.py` and `ai/model.py`. Model access stays `Way.EXTERNAL_AI` through `GuardedModel`; only an operator-trusted endpoint counts as local.
- **Internal context and outbound context are separate.** Internal context (agreement, concept, notes, conversation, hypotheses, claims, internal originals, candidate selection and metadata) never shapes an outbound request. Outbound context is only the **outbound release** of the approved concept (terms, combinations and parameters per connector, and whether reference following and fetching found documents are allowed) plus metadata fetched from public sources. The function that forms requests receives outbound context only.
- **Confidential projects** (the default): automatically formed requests consist solely of released terms and parameters, combined deterministically; a model may only choose among released combinations; follow-up requests only if released. **Open projects** (chosen by a person): a model may propose variants, from outbound context only. Every request is logged.
- **Length and character limits are not protection** against disclosure; they only limit errors. Protection is the separation of contexts.
- **New level `rein_lokal`.** Levels are ordered `standard` < `keine_externe_ki` < `rein_lokal` and can only be made stricter. `rein_lokal` refuses external AI and all source access (and, as every level today, upload, publication and sending content over the network); local processing, imports by a person and a model on an operator-trusted local endpoint remain. An unknown level refuses everything as before.
- **Explicit permission per workspace and connector** in the workspace manifest, set by the operator; without an entry there is no source access (fail closed). Planner projects and monitoring jobs additionally need a valid outbound release. **Migration:** a one-time command proposes, per workspace, the connectors whose originals are already stored there (and, for the public area, the public providers); only the operator's confirmation writes the permissions; until then the workspace refuses source access and names the command. `rein_lokal` workspaces get none.
- **No weakening:** source access is checked in addition to everything that applies today; `Way.NETWORK`, upload and publication stay refused. Every access is logged.
- **Remaining disclosure, documented, not prevented.** Every permitted access discloses to the provider the released terms and parameters, time and frequency, the chosen connectors, follow-up requests (which works were selected), the installation's network address and, with an API key, the account; network operators see at least the hosts. Together these may reveal the research interest. Providers may log and pass this on; it cannot be recalled. The architecture limits what leaves; it gives no guarantee against inference from what was released. Workspaces that must exclude this use `rein_lokal`.
- **One connector interface** (search, fetch parts through `collect`, references) and a **connector catalogue** extending `acquisition/sources.py` (hosts including redirect targets, capabilities, access and cost per request, rate limit, retry safety, terms and their check date, storage of responses, full-text status, personal data, source-check document). A source without a completed check cannot be chosen in a concept. **Full text is never assumed**; each candidate carries its access status, and a work without lawful full text stays a metadata candidate and a visible research limit.
- **Search responses are stored within what the source permits** as small originals (request, time, provider, SHA-256) under size, protection and deletion rules; where storing is not permitted, the response is used only as a search hint within what is allowed (identifiers and time), the candidate is marked not reproducible, and no claim arises without a stored original. Corrections and retractions come from provider statements and, where needed, further trusted metadata sources that are themselves checked connectors. Deleting such an original removes or marks its candidates; stored requests and released terms are cleared like other protected content. What was already sent to a provider cannot be recalled; this stays a documented limit.

## Rationale

A request is information about the research. Treating every network access as a way out, decided at the one existing authorization point and enforced in the one fetch path, closes today's unchecked path and makes model-written requests safe without trusting the model or a filter.

## Consequences

### Positive

- One interface, one catalogue, one decision for every network access, whoever starts it.
- Internal context does not enter requests, follow-ups or redirects; what leaves is limited to what a person released; `rein_lokal` workspaces send nothing.

### Trade-offs

- Existing connector calls gain an authorization step, and each new source needs a written check before use.
- Confidential projects need an explicit outbound release before automated research can query anything; existing workspaces need a confirmed migration of connector permissions before their next fetch.
- Released terms remain visible to providers; this is a stated limit, not a solved problem.

## Non-Decisions

The manifest format of connector permissions; which further metadata source for retractions comes first; the order of new connectors; ranking and deduplication across sources; caching; terms of any specific provider (checked before integration).

## Related Architecture

[ADR-073](0073-research-projects-and-approval-gates.md), [ADR-074](0074-bounded-adaptive-research-execution.md), [docs/rechercheplaner.md](../../rechercheplaner.md), [docs/lobby-registers.md](../../lobby-registers.md).
