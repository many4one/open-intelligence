# Isolated OpenSearch proof of concept (step 1)

Step 2 is the separately scoped [quality comparison](QUALITY_METHOD.md), with
precommitted [parameters](quality_parameters.json) and workflow
`.github/workflows/opensearch-quality.yml`. It targets the step-1 branch, imports
the complete anchored public corpus in batches, and compares unchanged SQLite
search to OpenSearch with identical query-vector bytes. Decisive evidence is
retained under `experiments/opensearch/results/`; large Actions logs expire after
seven days. It introduces no production integration.

The measured [step-2 results and decision](results/RESULTS.md) retain all scored
rankings, gold metrics, de-3 diagnosis, fixed query bytes and resource evidence.

For the quality workflow, open the stacked PR or add the label
`run-opensearch-quality` (remove/re-add it to run again). Updates that only retain
results do not start fresh model runs. The first Actions-generated query vectors
are retained in `quality_queries_frozen.json`; subsequent runs verify the anchored
model files/profile and reuse these exact bytes, without query re-embedding.
The initial generator refuses to overwrite an existing frozen file. Source runs
and the observed effect of regenerating queries on a different runner are retained
with the decisive results. This is necessary to separate retrieval differences
from query-generation variation.

**Not production-ready.** OpenSearch 3.9.0 runs with its security plugin disabled.
Only explicitly synthetic data and the checksum-anchored public Qwen baseline are
admitted. There is no production integration, public API, dashboard, new embedding
model, re-embedding, re-chunking or change to the gold standard.

## Reproduce in GitHub Actions

Before this workflow exists on the default branch, open/update a PR changing the
experiment files or use **Re-run all jobs** on its Actions run. The workflow also
declares `workflow_dispatch`; GitHub's **Run workflow** entry point requires the
workflow to exist on the default branch. All package/image/release
downloads and Docker executions happen on the GitHub-hosted Ubuntu 24.04 runner.
The workflow uses only `contents: read` and the built-in GitHub token; no repository
secrets or external AI APIs are needed. PR runs use `pull_request`, never
`pull_request_target`. See the job summary and the seven-day
`opensearch-poc-RUN_ID-ATTEMPT` artifact for the evidence from that exact run.

The runner executes the existing offline application suite, importer rejection
tests, Compose configuration checks, real container isolation checks, and actual
BM25, kNN and native hybrid API calls. The workflow always removes its containers,
network and experiment volume after collecting logs. Nothing is downloaded or
run in Docker in the Codex development sandbox.

## Isolation and resources

The standalone `compose.opensearch.yaml` is selected explicitly with `-f`; never
combine it with `compose.yaml`. Ordinary `docker compose` still starts only the
existing application. The existing `compose.yaml` and `Dockerfile` are unchanged,
and Actions checks their bytes against the PR base. OpenSearch has:

- one node, one shard per test index, zero replicas (green single-node health);
- no published host ports, host networking, external networks or original-store
  mounts; only one `internal: true` Docker network shared with the test client;
- its own persistent named index volume, removed explicitly by CI cleanup;
- a fixed 512 MiB JVM heap and 2 GiB container memory limit;
- a 512 MiB client memory limit, limited capabilities and no-new-privileges;
- an automatic healthcheck and bounded startup wait.

Allow at least 3 GiB RAM for the containers, plus Docker and the runner OS.
The 2 GiB limit is a limit, not an observed measurement. `resources.json` records
OpenSearch's cgroup v2 `memory.peak` (including startup) and elapsed runner time
through result collection; `results.json` separately records API-test duration.
Client/host memory, full-corpus indexing performance and production sizing are
not measured. Docker administrators and the runner host remain trusted: an
internal bridge and no published ports are not isolation from host root.

The official `opensearchproject/opensearch:3.9.0` image is pulled by the runner
and pinned to the digest resolved there:
`sha256:3b55f6b6249cfdb92b52ee59adc8a266203ba9ef9f5d82544fad6f1af2f3609e`.
The Python client image is also digest-pinned. `image-digests.jsonl` records both
registry-resolved RepoDigests for every run. A missing image or unsuccessful API
run is a blocker, not a simulated pass. The client runs with the runner's UID/GID
(`OI_POC_UID`/`OI_POC_GID`) so it can write the results mount without capabilities.

## Import and profile identity

`import_chunks.py` opens `documents.sqlite3` using SQLite `mode=ro` and
`query_only`. It imports at most 100 chunks in lexical `chunk_id` order, without
touching originals. The smoke run chooses the first 20 anchored baseline chunks.
Each OpenSearch document preserves the chunk ID, original SHA-256, text, heading
path/headings, sequence, pages, kinds, extracted-text and original-byte offsets,
all source capture references, scope, document processing metadata and the full
stored embedding profile (including the original legacy description).

Dimensions come from that stored profile and are inserted into the mapping's
`dimension` placeholder. Existing `checked_profile`, `coverage` and
`scope_problems` checks are reused without changing production modules. The
profile identity includes revision, file digest, dimensions, query/document
prefixes, token limit and document-text construction. A legacy profile digest is
derived without rewriting SQLite. Vectors are decoded as little-endian float32;
they are never normalized, truncated or recomputed. Every imported `_source`
field and reconstructed float32 byte sequence is checked against its SQLite
input. Source-file SHA-256 is checked before and after import. Index creation
fails when an index already exists, so profiles cannot be mixed by append.

For real data, a public scope/provider name alone is insufficient: the entire
database must have the exact digest of `qwen-index.sqlite3` in the independent
committed anchor `eval/baselines/eval-baseline-qwen-2026-10-29.json`. Other real
databases are refused. Synthetic mode requires an explicitly synthetic model
identity and synthetic capture providers. Neither mode implements production
authorization or accepts arbitrary public/private stores.

## Qwen baseline restore gate

The runner downloads `eval-baseline-qwen-2026-10-29` and checks every asset and
`SHA256SUMS` against the committed anchor, following `eval-baseline.yml`. Before
the database can enter the test network it also checks the anchored corpus
archive, the frozen source commit's gold files and their manifest, existing
`verify-comparable` snapshot/input/coverage checks, `public-scope`, model manifest
file-list digest and complete stored profile identity. Only the verified database
is copied into the read-only input mount. No original store is mounted.

This reuses the restore workflow's applicable identity gates, but does not run
its model download, model-file verification or ranking recomputation. The PoC
does not need model execution: real API probes use an already stored document
vector and a lexical excerpt. That tests vector import/search, not the quality
of Qwen query embeddings. If download or an identity gate fails, no real input
is mounted; `baseline-status.json`, `baseline-restore.log` and the run summary
record **BLOCKED** and the concrete failing check. Synthetic API tests may still
pass; their success never implies a real import succeeded.

## Three API paths and evidence

`smoke_test.py` independently calls:

1. BM25: `multi_match` over `text` and `heading_path`.
2. Semantic: `knn` over unchanged stored vectors (Lucene HNSW, cosine similarity).
3. Hybrid: `hybrid` query with those two clauses and the native search pipeline's
   `score-ranker-processor`, `technique=rrf`, `rank_constant=60`, weights `[0.5, 0.5]`.

There is no Python RRF implementation or ranking fallback. The pipeline is
created and read back through OpenSearch. The synthetic fixture has three
documents/chunks with four-dimensional vectors, clearly labelled synthetic.
BM25 must find `synthetic-alpha` from its heading-only term **Heliotrope**;
the known vector must retrieve that same nearest neighbour; native hybrid must
return it first and also retain the two semantic-only candidates. Results and
request bodies are saved with exact chunk IDs, original digests and scores.
Private scopes, untrusted providers, missing source references, invalid dimensions,
non-finite vectors and mismatching profiles are tested offline before disclosure.

Artifacts contain public/synthetic results, configuration checks, native pipeline,
actual search requests/results, logs, image digests, counts, selection rule,
round-trip checks and resource measurements. They do not include downloaded
SQLite files, original archives, model files or credentials.

Offline importer tests (standard library, no network):

```sh
python3 -m unittest discover -s experiments/opensearch -p 'test_*.py' -v
```

## Decision for step 2

A green synthetic run proves that these OpenSearch APIs work in this isolated
setup. A verified real import additionally proves transport/provenance/profile
compatibility for the recorded selection. Neither proves better retrieval quality.
If these technical gates pass, decide whether to proceed with a controlled
comparison on the frozen corpus, identical query vectors, fixed gold and recorded
resource budgets. Production adoption separately needs current authorization,
revocation/deletion, purpose restrictions, secure transport/authentication,
operational durability and a measured quality/cost benefit. Until then keep this
experiment isolated and retain the existing search.
