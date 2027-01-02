# Archive

Historical material from earlier development phases. It is kept for
background, decisions and technical findings. **It does not define current
tasks, processes or documentation duties.** Current priorities are in the
[plan](../plan.md); current working rules are in
[AGENTS.md](../../AGENTS.md).

Accepted architecture decisions were **not** moved; they remain in
[docs/architecture/decisions](../architecture/decisions/README.md) and
[docs/mvp1](../mvp1/README.md).

| Path | Content |
| --- | --- |
| [README-2026-10-25.md](README-2026-10-25.md) | Previous project README with detailed MVP1 command documentation |
| [DEVELOPMENT-2026-10-25.md](DEVELOPMENT-2026-10-25.md) | Previous developer guide (MVP1-01 to MVP1-08 details) |
| [AGENTS-2026-10-25.md](AGENTS-2026-10-25.md) | Previous agent instructions (Investigation-Driven Development) |
| [implementation/](implementation/) | Implementation reports MVP1-01 to MVP1-08 and INV-001-01/02, including execution records |
| [development/](development/) | Investigation-Driven Development method description |
| [research/](research/) | IDD methodology study, INV-001 cycle observations, four-investigation roadmap |
| [investigations/](investigations/) | INV-001 (Tether / Devasini) research question, reference versions and evidence manifests |
| [research/datashare-integration-assessment.md](research/datashare-integration-assessment.md) | Datashare integration assessment (25.10.2026, German); moved here on 25.11.2026 |
| [2026-11-dokumentanalyse/STREAMLIT_REVIEW_UI_MVP.md](2026-11-dokumentanalyse/STREAMLIT_REVIEW_UI_MVP.md) | Task for the early Streamlit review interface (28.10.2026); the interface is frozen (docs/eingefroren.md); moved here on 25.11.2026 |

The INV-001 source originals used by tests (SEC Schedule 13D, GLEIF records)
moved to [fixtures/inv-001](../../fixtures/inv-001/) with their acquisition
manifests.

The Investigation-Driven Development phase ended on 2026-10-25. Reason: it
produced extensive documentation for narrowly hard-coded extractors instead of
general research capabilities.

## 2026-12: the long plan

[2026-12-plan/plan-bis-2026-12-31.md](2026-12-plan/plan-bis-2026-12-31.md): the plan until the owner shortened it on 2026-12-31.

## 2026-11: document analysis phase

[2026-11-dokumentanalyse/](2026-11-dokumentanalyse/): the remediation plan of 25.10.2026. The
phase ended on 2026-11-17 with the change of goal described in [docs/plan.md](../plan.md).
Its experiments (architecture review, model comparison, segment pipeline, Tests 1 and 2,
retrieval experiments) were never merged into `main`; they are kept as `archive/*` tags
listed in [docs/eingefroren.md](../eingefroren.md).
