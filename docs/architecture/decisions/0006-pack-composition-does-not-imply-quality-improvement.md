# ADR-006: Pack composition does not imply quality improvement

Status: Accepted

Historical basis: v0.2 independent composition Evaluation; v0.3 absolute and marginal quality. Recorded during the Architecture v0.3 consistency review; this ADR documents an existing decision rather than resolving a new question.

## Context

Compatibility and individual Pack quality do not establish that a combination improves the task. Additional context and rules can introduce regressions.

## Decision

**More Packs do not automatically mean better Intelligence.**

- Composition may improve, degrade, or leave quality unchanged, and may introduce contradictions, false positives, false negatives, uncertainty, cost, or runtime overhead.
- Each relevant composed configuration requires its own Evaluation, not inherited verification from member Packs.
- Evaluation considers absolute quality and marginal change against meaningful baselines. Dimensions remain separate where appropriate; there is no universal Intelligence Score.
- Results apply only to tested Pack versions, actual model/version/configuration, benchmark, and task scope.
- Future Pack selection may consider Evaluation Evidence, known regressions, relevance, compatibility, costs, and limitations; running all available Packs is not presumed optimal.

## Consequences

### Positive

Task-specific benefit and harm can be reported alongside operational costs rather than hidden in a blanket quality claim.

### Trade-offs

Comparative Evaluation needs meaningful baselines and can expose trade-offs rather than one overall winner.

## Non-Decisions

- No Pack-selection, composition, or conflict-resolution algorithm is selected.
- Final baseline protocols, scoring thresholds, and scoring formulas remain OPEN QUESTION.
- No AI provider, runtime, benchmark execution technology, pricing, or business model is selected.

## Related Architecture

- [knowledge-architecture.md](../knowledge-architecture.md)
- [evaluation-system.md](../evaluation-system.md)
- [intelligence-pack-model.md](../intelligence-pack-model.md)
