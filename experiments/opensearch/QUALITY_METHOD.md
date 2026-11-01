# Step 2: fixed comparison, before the first quality run

The parameters in `quality_parameters.json` are committed separately before any
quality workflow is started. They must not be tuned after observing gold metrics.
This explicitly requested comparison specification and its durable evidence are
confined to the experiment; no production algorithm or gold data is changed.

Use the complete checksum-anchored public Qwen database and every question of the
owner-finalized gold at the base commit of PR #72. The previous frozen rankings
cannot prove identical query vectors and were measured on earlier labels. The
existing `compare_search.py` is unsuitable: its semantic path replaces document
embeddings. Instead reuse the unchanged authorized `documents.service.search`
with an experiment-only encoder returning previously generated query vectors.

Generate the three query embeddings exactly once on the Actions runner with the
verified model files and matching stored computational profile. Save little-endian
Float32 bytes and their SHA-256, profile digest, prompts and runtime. Verify that
the production query packer consumes those exact bytes and serialize those same
values into OpenSearch requests. Never compute document embeddings.

Keep all four existing SQLite reference modes (words-all, words-any, semantic,
hybrid). Compare OpenSearch's BM25 to words-any (both OR-based), its kNN to
semantic, and its native hybrid to hybrid. Words-all remains a separately reported
existing reference, not a new search experiment. Both engines use 50 final hits
and 50 candidates per hybrid channel. The SQLite reference keeps its original
authorization, normalization, tie-breaking and candidate rules. OpenSearch uses
the step-1 mapping, one shard, Lucene HNSW/cosine, standard BM25 analyzer, native
RRF constant 60 and equal weights. No stemming, analyzer changes, additional
methods, ANN parameter tuning, reranker or alternative fusion is introduced.

Tokenization differs: SQLite unicode61/remove_diacritics and its existing any-term
stopwords versus OpenSearch standard analyzer with default multi_match semantics.
SQLite semantic comparison is exhaustive; OpenSearch uses approximate HNSW.
SQLite RRF sums unweighted contributions, while OpenSearch uses weights summing
to one; the absolute fused scores therefore differ by scale. Record candidate
rankings, native pipeline, mapping, request bodies and effective index settings.

Run the existing `evaluate_gold.measure` unchanged for each engine, mapping
OpenSearch BM25/kNN/hybrid to its supported words-any/semantic/hybrid mode names.
Its matching ladder, quote-to-chunk mapping, owner relevance, table grouping and
required-fact logic remain authoritative. Reuse the unchanged `question_metrics`
function for Recall@50 in addition to its existing @20 output. Report relevance 2,
cumulative relevance >=1, and exact relevance-1 counts (difference of those
disjoint unit counts). Keep conservative/ambiguous and strict/lenient results.
All confirmed relevant spans, their chunk runs and per-question ranks are saved.

Diagnose de-3, explicitly including G13, G25, G26, G55 and G30, plus every other
missing relevant unit. A missing quote/chunk is a representation gap. A chunk
absent from both top-50 channels is a bounded candidate gap (no claim about its
unobserved full rank); one in the union but outside the fused top-50 is a fusion
cutoff; one ranked 21–50 is a ranking failure at 20. These are separate from
semantic support or factual truth. Gold coverage concerns only labelled sources.

Measure container startup, full import plus indexing, single-request wall latency
and OpenSearch `took`, index size, JVM/cgroup memory and sampled total runner RAM/
CPU/disk. Retain the exact step-1 memory limits; a resource failure is a failure,
never permission to enlarge them. SQLite timings include its existing current
authorization checks, absent from this isolated OpenSearch path; these are not
equivalent production service costs. Report that limitation and the small query
sample; one request per pair does not establish a latency distribution.

Publish complete scored rankings, compact gold metrics/span diagnosis, query
vectors and identity/resource evidence durably on this branch, as authorized by
the step-2 request. Large logs use seven-day Actions artifacts with expiry recorded.
The draft PR targets `experiment/opensearch-poc`, remains unmerged, and concludes
from quality metrics: pursue, targeted investigation, or end experiment. Technical
success alone is not evidence for a quality gain or production adoption.
