# E4 status: BLOCKED before retrieval and gold evaluation

The complete frozen SQLite corpus/index is not present in this workspace. Only
PR #73's immutable query vectors, ranked results and gold mapping are available.
They cannot supply scores for additional passages. Restoring the release would
require a download, which the E4 assignment explicitly excludes.

The one procedure is fixed in `parameters.json` and `METHOD.md` in separate commit
`2f64f06c48d475f8c563a9d10d116d359f316742`, before any E4 gold evaluation. All
distinct originals in the existing SQLite hybrid top-50 are candidates. A
generic best-hit document score contributes 20%, passage ranking over all their
existing chunks contributes 80%; the final output would contain 20 chunks.
There is no document-count cutoff, gold-specific rule, alternate variant or
post-evaluation tuning.

## Evidence and result

`preflight-result.json` records the actual local input check. Existing queries,
baseline results and gold fingerprints match PR #73; each gold file also matches
its manifest. The required complete index is absent at the known cache paths;
a workspace/temporary-directory filename search found no documents.sqlite3 or
qwen-index.sqlite3. An existing path was requested before continuing. No corpus
download or fallback using gold quotations was attempted.

| Question | PR #73 SQLite hybrid R2@20 | Required facts@20 | E4 |
| --- | --- | --- | --- |
| de-1 | 5/26 | 2/4 | BLOCKED; not measured |
| de-3 | 0/12 | 1/5 | BLOCKED; not measured |
| de-4 | 3/7 | 2/3 | BLOCKED; not measured |

These are previously published reference metrics, not a fresh evaluation. E4
rankings, target-span outcomes, chunk-read budget, runtime and memory consumption
are **not measured**. Regular full E4 evaluations used: **0 of 1**. Retrieval and
its implementation were stopped at the input blocker; only the fixed procedure
and an input-only preflight are prepared.

Decision: **technical No-Go for execution with the currently available inputs**.
There is no E4 quality Go/No-Go result. This is not evidence against document-first
retrieval. Continue only when an already supplied local index matching SHA-256
`980b652208d04a7f456559a068f37cf31edd8327a2d2661f44c23089f2130be5`
is available; no new infrastructure is needed for the proposed small experiment.

## Input check, without acquisition

```sh
python3 experiments/e4/preflight.py --index /existing/path/qwen-index.sqlite3 --report work/e4-preflight.json
python3 -m unittest discover -s experiments/e4 -p 'test_*.py' -v
```

The preflight reads an existing index only after its full digest matches the
authorized public release, then checks read-only coverage, scope and profile.
READY means input admission only; it is not a retrieval or evaluation result.
Absent inputs yield BLOCKED, mismatched inputs FAIL. No packages, corpora or
models are fetched. No workflow, container, model, production adapter or source/
gold/Docker change is introduced. This draft is stacked on PR #73 and remains
unmerged.
