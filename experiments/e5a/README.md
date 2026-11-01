# E5a: input/model preflight, no quality run yet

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
contacting a model endpoint. No inference, gold evaluation, tokenizer/model
download or production change. Raw index and chunk texts stay in the runner
and are deleted; only hashes and identities are exported.

No local API configuration is present. Existing repository workflow defaults
for model prices are examples/defaults, not proof of actual configured pricing;
E5a will not inherit them. Missing endpoint, key or explicit matching prices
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

```sh
python3 -m unittest discover -s experiments/e5a -p 'test_*.py' -v
```

No quality recommendation for E5b can be inferred from an input/model blocker.
This PR remains Draft and unmerged. The preflight consumes zero of the one
authorized full E5a quality evaluations and zero of the USD 2 inference budget.
