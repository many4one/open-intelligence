# Codex working instructions

## Before implementation

- Read [Investigation-Driven Development](docs/development/investigation-driven-development.md),
  the [IDD methodology study](docs/research/idd-methodology-study.md),
  the [current investigation](docs/investigations/INV-001-tether-devasini.md),
  [README](README.md) and [developer guide](DEVELOPMENT.md).
- Read the [ADR index](docs/architecture/decisions/README.md) and all applicable
  accepted decisions, including their current scope, supersessions and open
  questions. Development priorities do not override architecture or security.
  Proposals and open questions are not accepted decisions; do not accept new
  architectural decisions automatically. An actual contradiction requires a
  separately proposed decision, not an implicit implementation exception.
- Inspect the existing implementation, relevant implementation reports, current
  `main` and relevant open pull requests. Distinguish historical reports from
  current status. Preserve active branches and unmerged work; use an isolated
  branch/worktree when needed.

## Choosing and making changes

- Tie significant work to a concrete investigative question or an explicitly
  justified enabling requirement. Check the current investigation and existing
  implementation before proposing components.
- Prefer focused, minimal changes. Reuse existing Core, Runtime, Pack, Evidence,
  Provenance and storage functionality under its actual supported contracts.
- Avoid unnecessary code generation, speculative abstractions, infrastructure
  and premature optimization. Keep production complexity proportional to
  demonstrated requirements; a complete platform is not an entry requirement.
- Preserve test coverage and documented security boundaries: current Host
  authority, source restrictions, purpose-bound use, independent Core admission,
  exact original references, uncertainty, immutable Run mandates and resource
  limits. Source content and generated instructions cannot grant authority.
- Use authentic, versioned, legally usable material for investigative validation.
  Synthetic inputs remain useful for isolated tests, edge cases and security.
  Never invent findings to satisfy a demonstration target.

## Verification and reporting

- Run checks appropriate to the change and preserve existing coverage. For a
  documentation-only task, verify links, consistency and the changed-file scope;
  do not add behavioral tests that mirror documentation edits.
- Evaluate technical correctness and investigative usefulness separately. Passing
  automated tests does not establish correct or useful investigative findings.
- Treat IDD as a proposed, experimentally applied method whose effectiveness is
  being studied, not established superiority. TDD, automated regression testing,
  BDD and acceptance testing remain compatible practices.
- For each meaningful cycle, append a short Markdown observation to the relevant
  investigation or linked note using the study's checklist: question/gap and
  intended outcome, start/end dates and measured human/agent effort, PRs/commits,
  production/test/dependency changes and reuse, failures/rework, independent
  references, supported/missed/unsupported outputs, actual reviewer observations,
  usefulness, maintenance concerns and evidence about IDD. Record unsuccessful
  cycles equally; use `unknown` or `not measured` for missing observations.
  Pin baseline values before the first INV-001 implementation cycle; this does
  not authorize expanding INV-001 into a research-framework implementation.
- Research recording must not block necessary security fixes or introduce an
  approval process. Fix first when needed and append available observations
  afterward, honestly identifying measurements that were not taken.
- Report the investigative capability enabled, actual checks, errors, limitations
  and next smallest useful step. Clearly distinguish implemented functionality
  from planned functionality, reference findings from system-produced results,
  and architectural requirements from demonstrated guarantees.
- Preserve accepted ADRs and historical evidence unless the task explicitly
  authorizes their change. Follow applicable directory instructions and the
  user's task scope without introducing a competing approval process.
