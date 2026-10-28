# Open Intelligence — independent architecture/code review and MacBook migration brief

Date: 2026-10-28. Review target: `main` (the starting point of this branch).
Status: **implementation brief for Claude; no production code changed here**.
Related work: PR #49 (retrieval architecture), PR #51 (gold-standard evaluation), PR #52 (local Streamlit review UI), PR #48 (reporting, not yet merged). These PRs must not be overwritten or silently merged by this change.

## Owner outcome / limits

The new Apple-silicon MacBook Pro (32 GB RAM, 1 TB SSD) is the primary **local** development, extraction, embedding and evaluation machine. Cloud GPU / Hetzner are not prerequisites. GitHub is a versioned exchange mechanism for code, protocols, reference data, **small, redacted outputs** and human review—not the canonical store of model weights, workspaces, all originals or vector databases. Make the user's path simple: **download once → process once → embed incrementally → compare locally → review → explicitly export a small exchange packet → PR**. No autonomous agent, no new public web UI or new backend service.

Start by reproducing the review findings below. If a finding is inaccurate after reading current changed code, document why rather than implementing blindly.

## Current architecture: what already works

- `src/open_intelligence/documents/index.py`: `documents.sqlite3`, SQLite FTS5, format v2, `embedding_model` and `embeddings`. Existing vectors **are already persisted on disk** and `embed` is incremental within a scope. Never claim the vectors live only in RAM.
- `documents/service.py`: all processing via `ScopeContext`, `_Authorizer`, per-capture permissions; all search results require live READ/REFERENCE; embedding requires READ/PROCESS. Private and public indexes stay separate.
- `documents/embeddings.py` and `device.py`: pinned, checksum-verified, offline local model, float32 normalized embeddings, Apple MPS probe with CPU fallback.
- `documents/chunking.py`: deterministic chunk ids that include source SHA, processing digest, position and content; text/page/byte mapping is explicitly qualified.
- `scripts/compare_search.py`, `scripts/compare_report.py`, `.github/workflows/embeddings-compare.yml`: initial comparison and pooling exist, but they are not yet a machine-independent long-lived experiment protocol.
- `docs/documents.md`: explicitly states that current format permits one embedding model per index, all vectors from a replaced model are lost, and search uses an exhaustive vector scan. Keep these truths in sync with changes.

## Code review: concrete defects/risks to address (in priority order)

**P0 — avoid accidental data loss / wasted computation**
1. `DocumentIndex.use_embedding_model(info, replace=True)` deletes *all* `embeddings` when the model digest changes; `documents embed --replace` recomputes them. This prevents A/B comparisons and burns Mac compute time. Introduce multiple simultaneously stored **embedding profiles** for each scope, with one active selectable profile; changing profiles must never delete another profile. `--replace` must be redesigned explicitly (recompute only one chosen profile after safe confirmation, or deprecate with an actionable migration message). Do not silently change CLI semantics.
2. `DocumentIndex.replace` deletes all chunks before inserting replacements; vector rows are FK-cascaded, even when unchanged chunk IDs/text would reproduce. Ensure unchanged content/config is not unnecessarily replaced and a restart recovers completed vectors. For **different chunker/extractor configurations**, compare in isolated experiment indexes/snapshots; do not silently replace the active baseline. Do not keep embeddings for deleted/unauthorized originals in a reusable global cache.
3. `read_manifest` and `Encoder.info`: the persisted model `digest` currently hashes the model **file list only**; it does not encode the query/document prefixes, max sequence length, encoding/version settings or instruction changes that affect output. Define an `embedding_profile_id` from canonical model commit+verified file digest+effective document/query prefix+length/truncation+normalization+embedding pipeline version. Record dependency versions/device/dtype in run provenance; distinguish identity-critical parameters from numeric-environment metadata. Do not label incompatible vectors equivalent.

**P1 — reproducibility / evaluation correctness**
4. `processing_digest` in `documents/service.py` always includes `docling_version()`, even for deterministic text/JSON extraction. PR #51 itself reports re-chunked text identical but chunk IDs different due to Docling version. Make the digest depend on the **engine actually used** and its relevant settings, not an unrelated optional installation. Preserve older IDs/migration and report compatibility, never rewrite frozen baselines.
5. `_ranked_semantic` loads all vectors and computes an exact similarity scan per query; it is appropriate for the current corpus but has linear CPU/RAM cost. First measure with 1k, 10k, 100k chunks on the actual Mac. **Do not introduce an external vector database/ANN engine now**. Optimize only after profiling; retain an exact-search reference and test rank recall of any proposed approximation.
6. `_ranked_words` merges BM25 values computed in different SQLite indexes. Corpus statistics differ; the documented cross-scope ordering is not properly calibrated. Preserve the scope boundary and compare rank-based fusion or within-index ranked lists when a workspace searches both. Ensure de-duplication and scoring keys use **(scope, chunk_id)** where required; existing `scores` and hybrid `fused` are keyed by `chunk_id` alone, which can be identical for the same source in public/private indexes. Add regression tests.
7. `compare_search.py` currently emits full chunk `text` in rankings. A public GitHub PR/comment/artifact must not automatically receive private text, original PDF bytes, API keys, model files, or database snapshots. Introduce a **redacted GitHub export by default** with explicit allowlist for public approved excerpts and a preview/size check. Never imply a SHA-256 alone proves a quote or allows independent checking: the reviewer also needs the legally shareable original, an approved excerpt, or a retrievable official source.
8. Avoid comparing a CPU run, an MPS run, a new corpus or new gold revisions as if they were the same experiment. `experiment_id` must cover immutable corpus manifest, source rendition, extractor/chunker, index/query settings, exact model profile, gold revision, question set, code commit and dependency lock. Hardware/device is a separately reported axis; quality metrics and hardware timings are distinct outputs. Report `git dirty` and reject or visibly flag dirty trees.

**P1 — durability/security**
9. SQLite safety: backups by SQLite online-backup API (not casual copy while a writer operates), integrity/foreign-key checks, atomic transaction per embedding batch, recovery after killing a run, and minimal schema migration with rollback, backup and forward-version rejection. Test a second-process reopen and a crash midway through a batch. Do not turn off foreign keys/authorization to speed experiments. Keep no accidental symlink/traversal paths.
10. Model and generated-data directories need explicit stable local paths, never `work/`, a GitHub Actions temporary runner, or an unmounted Docker directory as the only copy. Make Docker optional; native arm64 Python/uv/PyTorch is the reference for MPS (Docker's Linux environment is not a dependable path to the Mac GPU). Keep Linux CI exercising CPU fallback. Check pinned Python 3.12 / uv lock on arm64 and memory limits, never assume a GitHub-hosted Mac runner exposes MPS.

**P2 — maintainable collaboration**
11. Current cross-run search reports and PR comments have no validated standalone exchange format; repeated PR comments are a poor long-term source of truth. Adopt the companion `docs/protocols/experiment-exchange-v1.md`, with schemas, stable IDs, metrics and human adjudication. Git is canonical for **approved** small experiment packets, not for local full results. Keep raw intermediate artifacts local.
12. `README.md` Quick start claims Linux while the project has `mac-check.yml` and Apple-specific code. Add a tested Mac setup and an understandable command to print `data path / model / profile / vector coverage / last run`; update docs only after behavior tests pass.
13. Streamlit (PR #52) should only read the canonical store through existing authorization interfaces, show result → chunk neighbors → original/source and accept append-only local feedback; export must call the same protocol code as the CLI. **Do not create a separate evaluation DB-of-truth in Streamlit.**

## Proposed target (minimal changes, no unnecessary infrastructure)

```text
MacBook Pro (native arm64):
  ~/OpenIntelligence/store/          canonical originals / workspaces / index
  ~/OpenIntelligence/models/         downloaded once; verified offline
  ~/OpenIntelligence/experiments/    local runs, full rankings, logs, comparisons
                 |
  original store (immutable original hashes, permissions)
                 | extraction -> deterministic, versioned chunks -> SQLite FTS5
                 |                                       |
                 +---------------------------------- multiple persistent
                                                      embedding profiles
                                                          |
                         words / semantic / hybrid -> ranked evidence candidates
                                                          |
                             evaluation vs frozen owner-confirmed gold (PR #51)
                                                          |
                     Streamlit review (PR #52) / append-only human judgments
                                                          |
                      explicit sanitized export (small JSON/JSONL + manifest)
                                                          |
               private GitHub branch / PR -> Claude/ChatGPT review and compare
```

Keep source-specific originals unchanged. Partition every derived data set by workspace/scope and enforce source restrictions, including during export. For experiment variants use a *separate local store/index snapshot* while keeping the canonical originals unchanged, rather than introducing multi-variant chunking into the production schema now.

### Suggested persistence design (Claude must write a migration design before coding)

- SQLite format v3 example: `embedding_profiles(profile_id PK, model_manifest_sha256, encoder_spec_json, dimensions, created_at)`; `chunk_embeddings(chunk_row_id FK ON DELETE CASCADE, profile_id FK, payload_sha256, vector BLOB, PRIMARY KEY(chunk_row_id, profile_id))`; active profile stored as a **selection**, never as a destructive overwrite. Exact table names are not mandated; the semantics are.
- `payload_sha256` identifies the exact fully prepared document input (headings + content + document prefix) and guards against stale vector reuse. Query prefixes are part of profile identity as well.
- A reprocessing operation that yields *identical* chunk IDs and prepared text should preserve embeddings. Changed chunks invalidate only their affected vectors. Deletion/revocation must remove or make inaccessible all affected representations. No global cross-workspace vector cache.
- Upgrade v2→v3 must be idempotent, refuse downgrade, preserve the previous one-model vectors if metadata permits safe mapping; otherwise keep a clearly labeled **legacy/unverified profile** until recomputed without falsely asserting compatibility. Before any destructive migration, create a verified backup. Never silently discard existing vectors.
- CLI proposal: `documents embeddings list`, `documents embed --profile PROFILE`, `documents search --mode hybrid --profile PROFILE`, `documents embeddings verify`, plus a safe explicit profile-removal operation. Keep old CLI invocations working where unambiguous. Native database stored under the existing `--store`/ `OI_STORE`; no hidden second store.
- Embedding job restart after every atomic batch; record counts `embedded/skipped/invalid/stale` and profile ID. Resume automatically without another complete model or corpus download.

## Claude implementation order (separate PRs, *do not merge this planning PR as implementation*)

**A. Foundation and safety (first PR)**
- Read merged `main`, and open PRs #51/#52; submit a short proposed migration plan/table mapping v2→v3 and CLI compatibility first.
- Add persistence migration, profile identity, multiple models without overwrite, second-process resume, backup/restore/integrity tests, and authorization/deletion regression tests.
- Tests: after embedding 100 chunks with A, add B → both 100; close process/reopen → both preserved and selectable; abort halfway → resumable without re-encoding completed chunks; unchanged force reprocess → reuse; changed text → correct invalidation; old v2 DB → no vector loss; revocation → no unauthorized search/export.

**B. Mac local workflow (second PR)**
- Native Apple Silicon quickstart with the 32 GB Mac, `uv sync --locked --group documents --group embeddings`, pinned models in local path, CPU/MPS fallback. Check usable RAM and disk consumption for Qwen3, Docling, corpus, and backups. Do not make the GPU mandatory.
- Add `scripts`/CLI smoke test for store recovery, offline operation, SQLite verification, model reuse and MPS vs CPU result stability (rank identities within a documented tolerance, not byte-identical floating point).
- One command to perform `inspect → process → embed/resume → measure`; defaults must be offline after initial deliberate download. No dependency on Hetzner, hosted inference or Actions minutes.

**C. Local experiments and GitHub exchange (third PR)**
- Implement `docs/protocols/experiment-exchange-v1.md`, JSON schema and a CLI export/import/validate/compare workflow, with dry-run preview. Reuse PR #51 metrics, gold source/gates, and PR #52 review export rather than maintaining a second judgment format.
- Add CI that validates only lightweight packets and compares rankings against a frozen reference **when source material is available**; no downloading all models or CPU-heavy embedding by default. Include links to exact archived/public source, SHA-256 and explicit availability status.
- Compare BM25/all, BM25/any, semantic, hybrid with the same frozen corpus and owner-confirmed gold; explicitly show provisional results separately. Measure Recall@5/10/20, MRR/nDCG where meaningful, coverage and context/speaker/number/date correctness, latency, peak RSS and reuse ratio. Never equate retrieval rank to factual truth.

**D. Integration (after A–C review)**
- Adapt PR #52 Streamlit to list experiments, let owner review candidates and export the *same versioned packet*. Confirm PR #51 produces machine-readable measurements with compatible identifiers and respects final owner adjudication.
- Use separate branches/PRs; no merge and no production schema replacement without owner review.

## Acceptance criteria for independent code review

1. Fresh arm64 Mac install, no paid compute, completely offline processing/search after one-time intentional model download; tests and documented paths work.
2. Same Mac, same store, same embedding profile: restart/reopen and second embedding command produce `embedded=0`; no repeated 3-hour job.
3. Two different profiles may coexist; selecting profile B never erases A; old v2 corpus upgrade maintains recoverability.
4. Unchanged chunk is not re-embedded; changed content/settings invalidate only the correct scope/profile; deletion and source restriction are enforced, including review/export.
5. At least one fixed public corpus experiment can be reproduced on another machine from a verified original or archived permitted source + pinned manifests. Reviewer without source material sees **cannot independently verify**, not a false success.
6. Small GitHub packet is fully validated, reproducible, contains no private passages/DB/vector data by default, includes comparison summary, and distinguishes provisional/owner-confirmed gold.
7. Include before/after times, bytes stored, number of vectors saved, scope leakage tests, actual Apple MPS status, and relevant CI/test links in each implementation PR.

## Design non-goals

No new vector DB, no distributed workers, no remote DB, no background daemon, no automated Git pushes from a private workspace, no automatic model training from human reviews, no new hosted APIs, no claimed retrieval-quality improvement without the frozen evaluation. Keep the user's mental model **simple**.
