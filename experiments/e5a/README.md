# E5a: BLOCKED before inference; frozen inputs verified

[Results and cost report](results/RESULTS.md): all 87/160/113 candidates and
their exact chunk texts passed admission. The existing API and explicit prices
are configured, but the configured model is only exposed as `gpt-5.4-mini`.
The official fixed snapshot `gpt-5.4-mini-2026-03-17` returns HTTP 404 for the
current credential. No fixed model version can therefore be admitted from the
observed configuration. No inference, paid probe, gold evaluation or model
substitution was performed. Actual model tokens/cost: **0 / USD 0.00**.
E5a quality and the case for E5b remain **NOT_ASSESSED**.

Isolated from main at `7ae36fc3e0fe274bfab45fa5ed19106dbd44aea0`.
The E1 input ZIP is pinned by artifact ID, run, code commit and SHA-256 in
`registration.json`. Only existing E1-B candidate lists are used: 87/160/113.
No candidate search, query generation, embeddings or document expansion.

`prompt.txt`, the response schema, evidence validation, batching, tie-breaks,
budget and success criteria are fixed before any paid model call. The copied
upstream E1 source is immutable reference material: only its unchanged
`digest`, `key`, `candidates` functions are loaded by AST. None of its search,
query-planning, model or gold functions are imported or called.

The first Actions workflow is deliberately **input/config preflight only**:
restore the one SQLite asset and the existing E1 ZIP; validate identities,
scope/profile/vector coverage, the complete union and every actual chunk text;
freeze the exact original questions and full-union RRF rankings. It inspects
the already configured model slots and explicit operator prices without
contacting a model endpoint. Separate subsequent jobs use only free GET model
metadata to check access/version availability. No inference, gold evaluation, tokenizer/model
download or production change. Raw index and chunk texts stay in the runner
and are deleted; only hashes and identities are exported.

No local API configuration is present. Actions does have an existing endpoint,
key and explicit repository price variable; the mini tariff is USD 0.75/4.50 per
million input/output tokens. These were read from configuration, not substituted
from workflow defaults. Missing endpoint, key or explicit matching prices
means BLOCKED. Configuration presence alone does not prove model suitability,
an immutable version, endpoint access or token accounting. Before any inference,
an exact model admission record must be committed separately, and every HTTP
attempt (including adapter retries) must be conservatively budgeted against
the hard total of USD 2.00. There is no automatic model substitution or paid probe.

The 360 candidate occurrences fit into 19 regular batches of at most 20 chunks
(5/8/6), under the limit of 24. Every level-2/3 quote must be an exact nonempty
substring of that chunk text. Invalid quotations retain their raw requested
score and validation failure but receive effective score 1. Malformed or
incomplete batches fail; no partial-quality conclusion or paid repair call.
The fixed ranking is effective score descending, frozen full E1-RRF rank
ascending, source SHA-256, chunk ID.

Only after all ratings/rankings are persisted and hashed may the existing gold
evaluation compare exactly the same B candidate union. The full-union RRF
baseline is not the 50-candidate E1-B result. Primary success: at least one new
de-3 R2 unit@20 and more owner-required facts@20, without primary regression
for de-1/de-4. These remain three known development questions.

Twelve synthetic technical tests pass locally; the initial nine also passed in
the real input-preflight job. They include exact negative/uncertainty quotations,
invalid evidence, complete input identity, frozen ties, missing prices and mocked
free metadata requests. No hard-budget inference executor or gold-comparison
runner was added after the model-admission blocker was established.

```sh
python3 -m unittest discover -s experiments/e5a -p 'test_*.py' -v
```

No quality recommendation for E5b can be inferred from an input/model blocker.
This PR remains Draft and unmerged. The preflight consumes zero of the one
authorized full E5a quality evaluations and zero of the USD 2 inference budget.
