# E4: one fixed document-first procedure

Base: PR #73, commit `fb9e9515631d644e94927ed23387451562f6d75c`.
`parameters.json` fixes the single procedure before any E4 gold evaluation.
It is a specification, not a claim that retrieval or evaluation has executed.

Use the recorded SQLite hybrid top-50, group by original SHA-256 and retain
**every distinct document**. Score a document by `61/(60+best_seed_rank)`;
additional hits from a long document do not increase its score. There is no
top-10/top-20 document cutoff and no gold label or gold chunk ID in selection.

Read all existing chunks and vectors of every candidate document once. Run the
existing FTS5 any-term expression/BM25 and exact cosine calculation on this
restricted pool, using the unchanged frozen query bytes. Compute channel ranks
across the complete pool, not separately inside each document. Keep all lexical
matches and all semantic candidates for this calculation. For a non-lexical
match the lexical contribution is zero.

Passage score is the equally weighted existing rank formula, normalized by its
maximum: `(61/2)*(1/(60+lexical_rank)+1/(60+semantic_rank))`. Final score is
`0.20*document_score + 0.80*passage_score`. Return exactly the first 20 distinct
chunks with the deterministic tie breaks in the parameters. There is no second
variant, tuning, new model, embedding generation, source transformation or
production adapter.

Record document ranking separately from passage ranking. Count actual distinct
chunk texts/characters and vectors read, FTS matches returned, candidate and output
counts, wall time and peak RSS. Index-file hashing is input validation and must
not be disguised as retrieval chunk reads. Compare costs with the historical
PR #73 baseline, identifying that these are different runs rather than claiming
a controlled same-host speed comparison.

Only after the final ranking is fixed use the unchanged gold mapping and
`question_metrics` for all three questions. Investigate the requested individual
fundstellen and the missing source for G28 only in the evaluation stage. Go
requires both primary metrics to improve for de-3 and neither primary metric to
regress for de-1 or de-4. At most one regular full E4 evaluation is authorized;
reruns may correct execution errors, not optimize parameters.

## Current input blocker

This workspace contains the fixed queries, rankings, gold and quote-to-chunk
mapping from PR #73, but no matching `qwen-index.sqlite3` / `documents.sqlite3`.
Those result artifacts do not contain every chunk text, FTS index or document
vector. Their scores cannot be extrapolated into scores for unseen passages;
gold quotations cannot replace the missing corpus without leaking evaluation
labels into retrieval.

Downloading the released corpus/index or installing dependencies is excluded by
the current assignment. No download, container, model call, E4 ranking or gold
evaluation is started. `preflight.py` checks already present files only and
records BLOCKED when the anchored index is absent. A matching existing file path
is required to continue. No new infrastructure has been introduced and no
quality Go/No-Go conclusion is claimed from this technical blocker.
