# ADR-074: Bounded Adaptive Research Execution under an Approved Research Concept

Status: Proposed

Decision context: Owner request of 26 November 2026 (Europe/Berlin), sections 3–5 and 12 of the research planner brief. Concept: [docs/rechercheplaner.md](../../rechercheplaner.md), sections 6 and 7. Not accepted until the owner accepts it.

Historical relationship: Takes over, for research projects ([ADR-073](0073-research-projects-and-approval-gates.md)) only, the principles of the deferred [ADR-025](0025-mandate-bounded-adaptive-execution.md) and [ADR-017](0017-controlled-dynamic-plan-expansion.md) (change the path, not the mandate; extensions are proposals), [ADR-015](0015-budget-as-a-first-class-runtime-constraint.md) and [ADR-028](0028-resource-ranges-and-bounded-exploration-policies.md) (budgets as hard limits, ranges as proposals, no self-granted resources), [ADR-019](0019-human-intervention-during-execution.md) (pause, resume, cancel) and [ADR-032](0032-completeness-and-execution-outcome-separation.md) (a limit is not completion). Applies [ADR-035](0035-host-controlled-access-and-pack-restrictions.md), [ADR-039](0039-controlled-external-ai-processing.md) and [ADR-071](0071-workspace-protection-levels-and-one-authorization.md).

## Context

After approval the owner wants the AI to work through the research tasks largely on its own, adapting search terms and paths, without running away in scope or cost, and with all enforcement outside the model. A general autonomous agent framework would bring its own state, tool and memory concepts that would have to be reconciled with `ScopeContext`, `authorize` and the knowledge store.

## Decision

- **No general agent framework.** Execution is a deterministic loop in the project's code: it picks the next task, may ask a model for a structured proposal, checks the proposal, reserves budget, executes, records and recomputes the state. The model is a tool inside the loop and never steers it.
- **A closed set of actions** (internal search, external search, follow references, relevance proposal, select, import, analyse, verify quotes, end a path, park a topic, propose a change, compute state). Anything else is refused. Each action names the concept version and task key, its authorization decision, inputs, outputs, consumption and reason, in an append-only action log.
- **Adaptation within the approved concept** needs no new approval: varying search terms, refining filters inside the agreed bounds, following references up to the task's depth, using other connectors listed for the task, reordering tasks of equal priority, ending unproductive paths, pursuing counter-evidence. Changing the goal, bounds, questions, format, length, budget, sources outside the concept, permissions or external-AI rules is a change proposal that stops the loop until gate P3. Topics outside the scope are parked, not researched.
- **Budgets are hard limits** stated in the approved concept, in dimensions such as external AI cost, tokens, local and external model calls, local compute time, connector requests, imports and bytes, analysed documents, cycles and a deadline. One function reserves the worst-case estimate in the same write as the action record and refuses when it would exceed; the actual consumption is settled afterwards. Consumption is summed from the action log, never kept as an editable counter. Unknown prices refuse external calls under a cost budget. The operator sets maxima in configuration; a concept above them is invalid.
- **Closing criteria are checkable** per question (confirmed claims with verified quotes, distinct originals, counter-evidence search done, saturation of recent searches, no open "further research" decision). The state shows each criterion as met, not met or for a person to judge, with its objects; no percentages. Criteria met or a budget exhausted stop the loop with a proposal; a person decides (gate P4/P5).
- **Persistent and resumable:** the execution state lives in the workspace store; the loop reads a pause request between actions; after a restart the project is "interrupted" and resumes at the first unfinished action without duplicate imports or double accounting.
- **Model output is data.** Documents and search results enter a model only as marked data; output is schema-checked; a model proposal is checked like any other. A model may estimate the marginal value of more research; the estimate is a labelled proposal next to the deterministic signals and sets no state.

## Rationale

Bounded autonomy is useful only if the bounds are enforced where the model cannot reach them. A small closed action set, one reservation point and an append-only log give that with the existing building blocks.

## Consequences

### Positive

- Every action is attributable to an approved question and task; cost and scope cannot grow silently.
- The same loop runs without a model on hand-written queries.

### Trade-offs

- Less flexibility than an open agent; new kinds of action need a code change and review.
- Worst-case reservations may stop a project earlier than its actual consumption would require.

## Non-Decisions

Estimation methods, default budget values, the exact saturation rule, scheduling of several projects, and background execution on a server (Schritt D).

## Related Architecture

[ADR-073](0073-research-projects-and-approval-gates.md), [ADR-075](0075-connector-catalogue-and-outbound-search-queries.md), [docs/rechercheplaner.md](../../rechercheplaner.md).
