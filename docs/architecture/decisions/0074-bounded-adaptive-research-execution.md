# ADR-074: Bounded Adaptive Research Execution under an Approved Research Concept

Status: Proposed

Decision context: Owner request of 26 November 2026 (Europe/Berlin), sections 3–5 and 12 of the research planner brief, and the owner's review of PR #170 (continuous research, budgets, concurrency and restart, quality instead of quantity, reuse of existing knowledge). Concept and acceptance tests: [docs/rechercheplaner.md](../../rechercheplaner.md), sections 6–8 and 13. Not accepted until the owner accepts it.

Historical relationship: Takes over, for research projects ([ADR-073](0073-research-projects-and-approval-gates.md)) only, the principles of the deferred [ADR-025](0025-mandate-bounded-adaptive-execution.md) and [ADR-017](0017-controlled-dynamic-plan-expansion.md) (change the path, not the mandate; extensions are proposals), [ADR-015](0015-budget-as-a-first-class-runtime-constraint.md) and [ADR-028](0028-resource-ranges-and-bounded-exploration-policies.md) (hard limits, ranges as proposals, no self-granted resources, visible reductions), [ADR-019](0019-human-intervention-during-execution.md) (pause, resume, cancel) and [ADR-032](0032-completeness-and-execution-outcome-separation.md). Applies [ADR-035](0035-host-controlled-access-and-pack-restrictions.md), [ADR-039](0039-controlled-external-ai-processing.md), [ADR-048](0048-external-action-outcomes-and-retry-safety.md) (retry safety, in principle) and [ADR-071](0071-workspace-protection-levels-and-one-authorization.md).

## Context

After approval the AI should work through all agreed questions largely on its own, without running away in scope or cost, with enforcement outside the model, without paying twice for a call after a crash, and without two processes running the same project. A general agent framework would add state, tool and memory concepts beside `ScopeContext`, `authorize` and the knowledge store.

## Decision

- **No agent framework.** Execution is a deterministic loop in the project's store code: pick the next question and task, optionally ask a model for a structured proposal, check it, reserve budget, execute, record, recompute states. A closed set of actions; anything else is refused and logged. Existing import, analysis, evidence, review, authorization and export functions are used; no parallel domain logic.
- **Own knowledge first.** Every concept version starts with a stock-taking of the workspace (and, only with a valid research release, other workspaces, read-only): existing originals and usable claims, answered sub-questions, outdated knowledge (claims to be re-checked or disputed, blocked or withdrawn evidence, newer stored versions, dates outside the agreed period), and gaps. Tasks target the gaps. An analysis note per original, question and method version prevents analysing the same document again. Protection, blocking and release rules apply unchanged; nothing is copied across workspaces. Knowledge not needed for the publication stays in the workspace.
- **Continuous.** The loop works through all questions by priority. A question is technically complete when its tasks are done or exhausted, its searches are saturated, or its question budget is reached; the loop then moves on. The whole project halts only for the reasons in ADR-073.
- **Adaptation within the concept** needs no approval: forming queries from the outbound release (and, in open projects only, variants from outbound context, [ADR-075](0075-connector-catalogue-and-outbound-search-queries.md)), filters within released parameters, following references to the task's depth when released, other connectors of the task, reordering, ending unproductive paths, counter-evidence searches. Anything that changes goal, bounds, questions, format, length, budget, connectors, outbound release, permissions or external-AI rules is a change proposal; topics outside the scope are parked.
- **Action states:** reserved → started → completed | failed (certainly not billed) | billing unclear; reserved → discarded. "Started" is written before anything is sent. Available budget = limit − completed − billing unclear − open reservations. After a crash, started actions become "billing unclear", reserved ones "discarded". **External model calls are never retried automatically**; connector requests only if the catalogue marks them free and retry-safe; local actions without external effect are retried. A retry is a new action with its own reservation, linked to the unclear one.
- **One execution per project:** a lease (holder, expiry, renewed between actions) with a cross-process file lock like `deletion_lock`; a second process is refused; an expired lease is taken over with the crash rules above.
- **Limits on three levels:** installation (operator configuration, per period, with a content-free installation ledger), workspace (manifest, only narrower), project (concept totals and question budgets, only narrower). A reservation checks all three at once; missing or unreadable limits refuse. Budgets are totals over all concept versions; a new concept never resets consumption. Dimensions include external AI cost, **connector cost**, tokens, local and external model calls, local compute time, connector requests, imports and bytes, analysed documents, deadline. Unknown prices or connector costs refuse paid actions. Several projects share workspace and installation limits and connector rate limits.
- **Time limits and cancellation:** fetcher and model timeouts, a maximum duration per action, a project deadline. A halt request is read between actions; the running action ends normally or at its timeout; an action that times out after sending is "billing unclear". On a stricter protection level, block or deletion during a run, every following action is refused and the project halts; a request already sent cannot be recalled and is recorded as such; an external model result is not stored as a proposal (existing check at storing); fetched public bytes may be stored but are not used for any further way out.
- **Quality, not quantity.** Counts of claims and sources are auxiliary indicators, never closing conditions. Criteria per question combine machine signals (coverage of agreed sub-questions, perspectives and counter-positions; source families that share a primary source, versions, translations, reprints or wording; currency; source type against methodological requirements; contradictions; marginal gain; research limits) with the person's judgement, shown as met, not met, open or for a person to judge, without percentages. A failed counter-evidence search is a research limit, never a refutation; a refutation is a confirmed claim with its own evidence. Inaccessible or missing sources stay visible as limits. No action creates claims except the analysis of a document for a question.
- **Model output is data.** Documents and results enter a model only as marked data; output is schema-checked and checked like any other proposal.

## Rationale

Bounded autonomy is useful only if the bounds are enforced where the model cannot reach them. A small action set, explicit action states, one reservation point over three levels and a lease give that with the existing building blocks, and make crashes safe for cost.

## Consequences

### Positive

- Research runs through all questions without needless stops; every action is attributable; cost cannot grow silently or be paid twice by an automatic retry.
- The same loop runs without a model on released terms.

### Trade-offs

- Worst-case reservations and conservative handling of unclear actions may stop a project earlier than actual consumption requires and need occasional human clarification.
- New kinds of action need a code change.

## Non-Decisions

Estimation methods; default budget values and the saturation parameter; scheduling between projects; how unclear billing is reconciled where a provider offers no usage query; background execution on a server (Schritt D).

## Related Architecture

[ADR-073](0073-research-projects-and-approval-gates.md), [ADR-075](0075-connector-catalogue-and-outbound-search-queries.md), [docs/rechercheplaner.md](../../rechercheplaner.md).
