# Experiment exchange protocol v1 — Mac ↔ GitHub ↔ Claude/ChatGPT

Date: 2026-10-28. Status: **specification, not implemented**. Companion to
`docs/reviews/macbook-local-architecture-review-2026-10-28.md`.
Integrate with PR #51 (`eval/gold/v1`) and PR #52 (Streamlit review export), do not fork their adjudication rules.

## Why this protocol

Claude and ChatGPT cannot read the owner's Mac filesystem, local SQLite DB, model cache or raw chunks in a private working directory. A PR gives both reviewers **versioned, small, approved evidence and metrics**. A ranking can be independently audited only if the reviewer can access the matching original document (public official URL or permitted frozen release) *and* verify its checksum. Hashes alone do not disclose the content, nor prove semantics.

There are **three distinct roles**:
1. **Local Mac**: stores original files, indexes, model weights, complete rankings and measurements; creates approved share packets.
2. **GitHub private repository**: code, frozen public/authorized corpus manifest and gold references, sanitized JSONL/JSON metrics, human reviews; small, immutable, PR-reviewed commits.
3. **Independent reviewers** (owner, Claude, ChatGPT): review provenance, document availability, chunk boundaries, ranking relevance and gold labels; give differentiated assessments. Only owner-confirmed, independently verifiable gold enters official metrics.

## Directory/layout (proposed)

Local, not in Git (stable, user-configurable):

```text
~/OpenIntelligence/
  store/                         # canonical, scope-partitioned originals and SQLite
  models/                        # verified immutable model downloads
  experiments/
    <local_run_id>/
      full-rankings.jsonl        # may contain text, NEVER published by default
      full-review.jsonl          # private reviews
      device-log.json
      manifest.json
      export/                    # allowlisted GitHub packet
```

Git-tracked example (a new PR adds this structure only when tooling exists):

```text
experiments/
  README.md
  public/
    <experiment_id>/
      manifest.json
      rankings.jsonl
      metrics.json
      assessments.jsonl
      SHA256SUMS
schemas/
  experiment-v1-manifest.schema.json
  experiment-v1-ranking.schema.json
  experiment-v1-assessment.schema.json
  experiment-v1-metrics.schema.json
```

Use normal small tracked files; for larger public source archives prefer an owner-approved GitHub release with a permanent content SHA and documented access. **Never** commit private corpora, `documents.sqlite3`, `index.sqlite3`, `*.safetensors`, model caches, raw full-text dump or API secrets. Add explicit ignore patterns plus an export allowlist and pre-commit CI guards; `.gitignore` by itself is insufficient.

## Data contract

All records have `schema_version: "oi-experiment/v1"`. IDs use canonical UTF-8 JSON with sorted keys and specified normalization (document this in implementation) and SHA-256; the exchange must not contain absolute local paths, random timestamps inside deterministic IDs, usernames, hostnames or tokens.

`experiment_id`: SHA-256 over a canonical descriptor of the **scientific comparison target**:
- frozen corpus release/tag + archive SHA-256 and manifest digest; exact source representations/selected originals;
- questions/version; ground-truth reference version, its SHA, **owner-confirmed only** vs provisional explicitly;
- extractor/processing digest, chunker configuration and version;
- retrieval settings: BM25 query mode/stopwords/query rewriting if any, semantic embedding profile, hybrid fusion settings (`RRF_K`, candidate pool, top-K), scope policy;
- source code commit SHA, `uv.lock` SHA-256, any relevant prompts or model settings.

`run_id` is a unique execution instance under that `experiment_id`; it records machine/device, time and sample variability. Same experimental specification on a CPU and Mac MPS share `experiment_id` but get different `run_id`, enabling comparisons; profile identity is independent of device when the intended numerical algorithm is the same. Report actual MPS availability and any CPU fallbacks.

Proposed minimal `manifest.json` (the values below are **illustrative placeholders**, not real measurements or source SHA values):

```json
{
  "schema_version": "oi-experiment/v1",
  "experiment_id": "<sha256>",
  "run_id": "<unique execution ID>",
  "created_at": "<RFC3339 UTC>",
  "visibility": "public-approved-source-only",
  "source_access": "official-url-and-verified-digest",
  "code": {"commit": "<sha>", "dirty": false, "uv_lock_sha256": "<sha256>"},
  "corpus": {"id": "corpus-2026-10-26", "archive_sha256": "<sha256>", "manifest_sha256": "<sha256>"},
  "gold": {"version": "eval/gold/v1", "sha256": "<sha256>", "status": "owner-confirmed-or-provisional"},
  "questions_sha256": "<sha256>",
  "processing": {"extractor_digest": "<sha256>", "chunker_digest": "<sha256>"},
  "retrieval": {"methods": ["words-all", "words-any", "semantic", "hybrid"], "rrf_k": 60, "candidate_pool": 50},
  "embedding": {"profile_id": "<sha256>", "model": "Qwen/Qwen3-Embedding-0.6B", "revision": "<full-commit>"},
  "environment": {"os": "macOS", "architecture": "arm64", "device": "mps-or-cpu", "ram_gib": 32},
  "files": {"rankings.jsonl": "<sha256>", "metrics.json": "<sha256>", "assessments.jsonl": "<sha256>"}
}
```

Proposed `rankings.jsonl` one row per (run, question, method, result) containing `run_id, question_id, method, rank, scope_id` (a non-identifying partition label), `source_sha256, source_version_id, chunk_id, chunking_version, score_kind, score, citation_reference, authorized_excerpt_status, authorized_excerpt_sha256` (if allowed), `coverage`/warnings. **Never** include full chunk text by default. If source access is impossible, `verification_status` = `unavailable` or `unverified`; not `verified`. Key on (scope, source hash, chunk ID, representation/version) to avoid collisions.

Proposed `metrics.json` contains denominators as well as values and warnings. At minimum: number of queries, number of confirmed gold spans/facts by category, source coverage, chunk presence and boundary/context failure counts, Recall@5/10/20, nDCG@10 or MRR if labels support it, retrieval and ranking failure classifications, reuse/embedded-vector counts, elapsed/warm and cold latency, peak RSS MiB, device and error counts. Separate `labels_status=provisional` and `labels_status=confirmed`; if confirmed denominator = 0 output **N/A**, not 0. Never call unassessed pool passages irrelevant; precision on incompletely judged pools is a lower bound only.

Proposed `assessments.jsonl` is **append-only**; one assessment per row, with:
`assessment_id, assessor_id (owner/claude/chatgpt/...), reviewer_role, timestamp, question_id, fact_id?, source_sha256, chunk_id, extraction_version, experiment_id, dimension (retrieval_relevance|attribution|speaker|date|number|context|chunk_boundary|quote_verification), grade, explanation, confidence?, final`.
Revisions append an `amends_assessment_id`; never overwrite a human judgment. Preserve PR #51 `adjudications.jsonl` as canonical for gold. Conversion requires explicit mapping and must honor owner > ChatGPT > Claude authority for *display/selection as currently documented* while keeping individual disagreeing assessments; only the owner may set `final=true` for gold. Review feedback does **not** train a model automatically.

## Commands, validations and safety

Suggested future CLI/UI contract (exact command names can be changed with rationale):

```sh
open-intelligence eval run --corpus REF --gold eval/gold/v1 --methods words,semantic,hybrid --out DIR
open-intelligence eval compare --baseline DIR --candidate DIR
open-intelligence eval export --run DIR --out DIR/export --dry-run
open-intelligence eval export --run DIR --out DIR/export --public-approved
open-intelligence eval validate DIR/export
open-intelligence eval import DIR/export --review-only
```

- `run`: fully local; run against pinned snapshot, report model/profile, rerun if incomplete, never change the frozen reference or owner judgments.
- `compare`: refuse incompatible corpora/questions/gold/processing unless `--cross-version` explicitly labels the result as *not directly comparable*; show delta and denominators, including missing/unverified source references.
- `export`: default **dry-run/preview** of exact files, sizes, scope, text fields, source licenses, secrets and access restrictions; actual export needs explicit confirmation. The export defaults to metadata/results only; private scope is denied unless owner authorizes a dedicated redacted format, and is never implicitly made public because the repo is private.
- `validate`: verify schemas, checksums, referential integrity, unique ranks/IDs, stable ordering, file size ceiling, no absolute paths/unapproved textual blobs/secret patterns, prompt injection is displayed as *untrusted data*, and signature of final judgments. Reject missing original or PDF checksums for a claim labeled independently verified; allow `unverified` with explanation.
- `import`: read-only review copy into separate experiment directory; no execution of payload scripts, no implicit write into originals, graph or gold, no model download.
- Validate any reproducible public benchmark from a fresh checkout without the Mac's store: exact origin/frozen release retrieval with hash checks is a separate explicit, bounded step. No source access = cannot independently verify content.

## GitHub process

1. Claude changes one implementation branch and opens a PR with pinned commit, schema migrations, tests and a **small** comparison packet.
2. Owner runs local experiment on Mac, reviews in Streamlit, explicitly exports an approved packet to `experiments/public/<experiment_id>/`, and commits/pushes it on a **different** review branch (or attaches a sanitized artifact).
3. Claude and ChatGPT read the same immutable packet + licensed accessible original (or source excerpts when verification is possible), independently score discrepancies and comment on PR. Their comments are advice, not final gold.
4. Owner adjudicates disputed labels; append a new owner row in PR #51-compatible format. Any label/data revision changes its version/hash and yields a new comparison target. No hidden overwrite.
5. CI on PR verifies packet integrity/schemas, computes **lightweight metrics** on committed rankings and frozen gold where available, and posts concise delta + source-access limitations. Expensive embedding and PDF acquisition are on-demand jobs, not default CI.
6. Review/merge keeps run manifests and comparison history permanently in Git. Raw local corpora, local DB and model weights remain local with a separate backup strategy.

## Minimum acceptance tests

- Two Mac runs, identical corpus/profile but different `run_id`: can compare, deterministic ordering or numerical tolerance explained.
- Modified source bytes, question text, processing configuration, prompt or gold revision changes the experiment/specification identity (or is rejected as incompatible).
- Incomplete/unreviewed gold is not silently counted as ground truth.
- Public and private identical chunk IDs do not collide; unauthorized data is never exported.
- Tampered manifest / missing linked files / swapped ranks / forged final gold / missing accessible source produce explicit validation error or `unverified`.
- A second reviewer can follow each ranking to **accessible** official source → extracted text → chunk without guessing offsets; inaccessibility is explicitly recorded.
- CI needs no Mac, no MPS, no model download, no hosted inference, no tokens beyond ordinary GitHub permissions; a PR with only a valid small packet completes.
