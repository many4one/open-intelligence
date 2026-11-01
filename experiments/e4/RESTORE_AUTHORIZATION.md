# E4 input-restore authorization, 2026-11-01

After the original method registration in commit
`2f64f06c48d475f8c563a9d10d116d359f316742`, the operator explicitly authorized
GitHub Actions to restore exactly the existing release asset
`eval-baseline-qwen-2026-10-29/qwen-index.sqlite3`.

Required SHA-256:
`980b652208d04a7f456559a068f37cf31edd8327a2d2661f44c23089f2130be5`.
It must equal both the independently committed anchor in
`eval/baselines/eval-baseline-qwen-2026-10-29.json` and the digest of the actual
downloaded asset. Public scope, complete vector coverage, stored profile and the
existing E4 preflight remain mandatory before retrieval.

This supersedes only the index-acquisition prohibition recorded in the original
assignment and its historical BLOCKED report. The registered parameters and
METHOD.md remain byte-identical: candidate selection, formulas, weights, output
limit, diagnostics and success criteria do not change.

Codex itself downloads no index. No model weights, packages, new document sources,
embeddings, OpenSearch containers or external AI services are acquired or used.
The runner uses its existing Python standard library and existing repository
code. Source checkout and the built-in GitHub token are used for the requested
Actions execution; no repository secrets are needed.

Tests and technical checks precede the single regular full E4 gold evaluation.
Only technical failures may justify another attempt. A completed result prevents
another regular evaluation. Decisive results are retained in this branch; the PR
stays draft and unmerged.
