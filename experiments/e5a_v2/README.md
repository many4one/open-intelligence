# E5a-V2

Separate method stacked on PR #75 at `6c152bc57325276452f6aee9808e90edd9aed81d`.
All original `experiments/e5a/` files remain unchanged. No new search, candidate,
embedding, probe, model alias or ranking variant. Only five-passage batches,
shorter verbatim evidence instructions, and one bounded missing-ID request.

`registration.json`, `prompt.txt`, `MODEL_AUTHORIZATION.json`, code and technical
tests are committed and hashed in `METHOD.sha256` before any new inference.
The existing admitted snapshot is `gpt-5.4-mini-2026-03-17`. Temperature 0,
JSON mode, 4096 maximum output tokens; incompatible parameter fallback stops.
The existing adapter handles transient retries; every HTTP attempt passes the
persistent guard. Each missing-ID repair allows at most **one actual HTTP
attempt**, including retries. Quotes that fail the exact substring check retain
raw scores but receive effective relevance 1. Other contract violations stop.

73 regular batches cover de-1=87, de-3=160, de-4=113. Maximum 90 additional
HTTP attempts. Before every HTTP POST reserve UTF-8 request bytes + 8192 input
framing tokens and all 4096 output tokens at standard uncached prices. Charge
actual bounded usage, including cached tokens, only after saving response evidence.
Unknown/error attempts retain full reserves. Historical spend 0.014814 USD remains
charged against the 2 USD total; V2 is limited to 1.985186 USD. Repository price
configuration must still match 0.75 input and 4.50 output USD/M tokens; cache
price 0.075 comes from the already verified admission.

Run local offline technical tests:

```sh
python -m unittest discover -s experiments/e5a_v2 -p 'test_*.py' -v
python -m unittest discover -s experiments/e5a -p 'test_*.py' -v
```

Apply `run-e5a-v2-once` to the new Draft PR targeting
`experiment/e5a-llm-passage-ranking` exactly once. Actions first runs tests,
pushes a permanent single-run lease, then uses the verified E1/SQLite restore
paths. It freezes all ratings, evidence checks, complete rankings and HTTP evidence
before downloading/reading gold references. The evaluator is the E5a evaluator
with the method key `e5a_v2`; the existing gold metric functions and success gate
are unchanged. Exactly one evaluation-start marker prevents gold reruns.

The runner's `always()` steps remove temporary inputs and preserve every output,
raw HTTP request/response without authorization headers, token ledger, logs,
report and `SHA256SUMS` directly on this branch; the small result artifact is a
backup. Codex downloads no SQLite or large input artifacts. Results are in
`quality/RESULTS.md` once completed. Repository contents write permission is
limited in use to the lease and the V2 result directory; no production changes.

A saved successful batch is reconstructed from its hash-verified HTTP evidence
before reuse. A missing completed-batch file can be rebuilt without another HTTP
request. A surviving RESERVED attempt, failed request without a saved successful
response, altered inputs/evidence, or terminal status blocks blind repetition.
A cancelled runner must not be replaced by a fresh paid job: its committed lease
blocks relabeling and Actions reruns. Recover its durable journal first; this task
authorizes no deletion of the lease or resetting the ledger. The old E5a's 18/20
ratings are never imported as V2 scores.

Known gold questions are development data, not independent validation. An exact
quote demonstrates text occurrence only, not semantic support or truth.
No merge, product integration, E5b implementation or OpenAleph analysis.
