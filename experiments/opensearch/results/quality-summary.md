# OpenSearch quality comparison

Weitere gezielte Untersuchung erforderlich

| Question | Engine / method | Rel2 @20 | Rel>=1 @20 | Exact rel1 @20 | Rel2 @50 | Rel>=1 @50 | Required facts @20 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| de-1 | sqlite/words-all | 0/26 | 0/35 | 0/9 | 0/26 | 0/35 | 0/4 |
| de-1 | sqlite/words-any | 1/26 | 3/35 | 2/9 | 12/26 | 15/35 | 0/4 |
| de-1 | sqlite/semantic | 2/26 | 2/35 | 0/9 | 5/26 | 5/35 | 2/4 |
| de-1 | sqlite/hybrid | 5/26 | 6/35 | 1/9 | 5/26 | 7/35 | 2/4 |
| de-1 | opensearch/bm25 | 4/26 | 6/35 | 2/9 | 5/26 | 8/35 | 0/4 |
| de-1 | opensearch/knn | 2/26 | 2/35 | 0/9 | 5/26 | 5/35 | 2/4 |
| de-1 | opensearch/hybrid | 1/26 | 2/35 | 1/9 | 6/26 | 9/35 | 0/4 |
| de-3 | sqlite/words-all | 0/12 | 0/17 | 0/5 | 0/12 | 0/17 | 0/5 |
| de-3 | sqlite/words-any | 0/12 | 1/17 | 1/5 | 0/12 | 1/17 | 1/5 |
| de-3 | sqlite/semantic | 0/12 | 0/17 | 0/5 | 0/12 | 0/17 | 0/5 |
| de-3 | sqlite/hybrid | 0/12 | 1/17 | 1/5 | 0/12 | 1/17 | 1/5 |
| de-3 | opensearch/bm25 | 1/12 | 2/17 | 1/5 | 1/12 | 3/17 | 2/5 |
| de-3 | opensearch/knn | 0/12 | 0/17 | 0/5 | 0/12 | 0/17 | 0/5 |
| de-3 | opensearch/hybrid | 0/12 | 1/17 | 1/5 | 1/12 | 2/17 | 1/5 |
| de-4 | sqlite/words-all | 0/7 | 0/15 | 0/8 | 0/7 | 0/15 | 0/3 |
| de-4 | sqlite/words-any | 3/7 | 4/15 | 1/8 | 4/7 | 11/15 | 2/3 |
| de-4 | sqlite/semantic | 2/7 | 6/15 | 4/8 | 3/7 | 7/15 | 1/3 |
| de-4 | sqlite/hybrid | 3/7 | 7/15 | 4/8 | 4/7 | 8/15 | 2/3 |
| de-4 | opensearch/bm25 | 4/7 | 6/15 | 2/8 | 4/7 | 6/15 | 3/3 |
| de-4 | opensearch/knn | 2/7 | 6/15 | 4/8 | 3/7 | 7/15 | 1/3 |
| de-4 | opensearch/hybrid | 3/7 | 7/15 | 4/8 | 4/7 | 8/15 | 2/3 |

## de-3: all relevant spans (table units remain grouped in metrics)

| Span | Unit | SQLite hybrid rank | OpenSearch hybrid rank | OpenSearch stage at 20 |
| --- | --- | --- | --- | --- |
| G13 | G13 | None | None | outside_top50_channel_candidates |
| G25 | G25 | None | None | outside_top50_channel_candidates |
| G26 | G26 | None | None | outside_top50_channel_candidates |
| G27 | G27 | None | None | outside_top50_channel_candidates |
| G28 | G28 | None | None | outside_top50_channel_candidates |
| G29 | G29 | None | None | outside_top50_channel_candidates |
| G30 | G30 | None | None | outside_top50_channel_candidates |
| G31 | G31 | None | None | fusion_cutoff_at_50 |
| G32 | G32 | None | 37 | ranking_21_to_50 |
| G33 | G33 | 19 | 16 | found_at_20 |
| G52 | G52 | None | None | outside_top50_channel_candidates |
| G53 | G53 | None | None | outside_top50_channel_candidates |
| G54 | G54 | None | None | outside_top50_channel_candidates |
| G55 | G55 | None | None | outside_top50_channel_candidates |
| G56 | G56 | None | None | outside_top50_channel_candidates |
| G57 | G57 | None | None | outside_top50_channel_candidates |
| G58 | G58 | None | None | outside_top50_channel_candidates |

## Resources

```json
{
  "opensearch_limit_bytes": 2147483648,
  "jvm_heap_limit_bytes": 536870912,
  "client_limit_bytes": 536870912,
  "timings": {
    "opensearch_start": {
      "seconds": 20.839262861999998,
      "exit_code": 0
    },
    "sqlite_search": {
      "seconds": 1.4901146009999877,
      "exit_code": 0
    },
    "opensearch_import_and_search": {
      "seconds": 13.522119876999994,
      "exit_code": 0
    }
  },
  "runner_sampled": {
    "sample_interval_seconds": 1,
    "samples": 135,
    "runner_memory_total_bytes": 8317935616,
    "runner_memory_sampled_peak_bytes": 2284896256,
    "runner_disk_used_sampled_peak_bytes": 69371490304,
    "runner_cpu_utilization_sampled_max_percent": 100.0,
    "runner_cpu_busy_seconds": 125.68,
    "runner_cores": 2
  },
  "opensearch_cgroup_peak_bytes": 1148821504,
  "client_cgroup_peak_bytes": 48861184,
  "import": {
    "dimensions": 1024,
    "profile_digest": "016a2c5b16c6342467302d2c0a91626ff38a8ffbb4da1d109bef571b23eef9f8",
    "source_sha256": "980b652208d04a7f456559a068f37cf31edd8327a2d2661f44c23089f2130be5",
    "selection": "ALL anchored chunks",
    "documents": 201,
    "chunks": 4451,
    "data_kind": "public-baseline",
    "vectors_sha256": "fb481da6c9ea229aa7e0c9a4ba934e2a47b6fc83759d17af38e760d1582ef465",
    "restored_vectors_sha256": "fb481da6c9ea229aa7e0c9a4ba934e2a47b6fc83759d17af38e760d1582ef465",
    "count_api": 4451,
    "all_fields_roundtrip": true,
    "source_unchanged": true,
    "seconds_including_validation_indexing_and_roundtrip": 11.334439304
  },
  "index_primary_store_bytes": 28488412,
  "jvm": {
    "_iggb5JPS_STIS1Bv220YQ": {
      "timestamp": 1793553086661,
      "uptime_in_millis": 33472,
      "mem": {
        "heap_used_in_bytes": 278661120,
        "heap_used_percent": 51,
        "heap_committed_in_bytes": 536870912,
        "heap_max_in_bytes": 536870912,
        "non_heap_used_in_bytes": 252692712,
        "non_heap_committed_in_bytes": 259260416,
        "pools": {
          "young": {
            "used_in_bytes": 155189248,
            "max_in_bytes": 0,
            "peak_used_in_bytes": 317718528,
            "peak_max_in_bytes": 0,
            "last_gc_stats": {
              "used_in_bytes": 0,
              "max_in_bytes": 0,
              "usage_percent": -1
            }
          },
          "old": {
            "used_in_bytes": 111413248,
            "max_in_bytes": 536870912,
            "peak_used_in_bytes": 139460608,
            "peak_max_in_bytes": 536870912,
            "last_gc_stats": {
              "used_in_bytes": 111413248,
              "max_in_bytes": 536870912,
              "usage_percent": 20
            }
          },
          "survivor": {
            "used_in_bytes": 12058624,
            "max_in_bytes": 0,
            "peak_used_in_bytes": 37224448,
            "peak_max_in_bytes": 0,
            "last_gc_stats": {
              "used_in_bytes": 12058624,
              "max_in_bytes": 0,
              "usage_percent": -1
            }
          }
        }
      },
      "threads": {
        "count": 50,
        "peak_count": 50
      },
      "gc": {
        "collectors": {
          "young": {
            "collection_count": 33,
            "collection_time_in_millis": 613
          },
          "G1 Concurrent GC": {
            "collection_count": 18,
            "collection_time_in_millis": 111
          },
          "old": {
            "collection_count": 0,
            "collection_time_in_millis": 0
          }
        }
      },
      "buffer_pools": {
        "mapped": {
          "count": 28,
          "used_in_bytes": 28757944,
          "total_capacity_in_bytes": 28757944
        },
        "direct": {
          "count": 5,
          "used_in_bytes": 2228225,
          "total_capacity_in_bytes": 2228224
        },
        "mapped - 'non-volatile memory'": {
          "count": 0,
          "used_in_bytes": 0,
          "total_capacity_in_bytes": 0
        }
      },
      "classes": {
        "current_loaded_count": 36739,
        "total_loaded_count": 36740,
        "total_unloaded_count": 1
      }
    }
  }
}
```

## Search latency (single requests, milliseconds)

| Question | Engine | Method | Wall ms | OpenSearch took ms |
| --- | --- | --- | --- | --- |
| de-1 | sqlite | words-all | 4.664 |  |
| de-1 | sqlite | words-any | 23.505 |  |
| de-1 | sqlite | semantic | 215.219 |  |
| de-1 | sqlite | hybrid | 75.275 |  |
| de-3 | sqlite | words-all | 5.176 |  |
| de-3 | sqlite | words-any | 33.173 |  |
| de-3 | sqlite | semantic | 66.997 |  |
| de-3 | sqlite | hybrid | 75.293 |  |
| de-4 | sqlite | words-all | 5.054 |  |
| de-4 | sqlite | words-any | 32.671 |  |
| de-4 | sqlite | semantic | 59.644 |  |
| de-4 | sqlite | hybrid | 62.081 |  |
| de-1 | opensearch | bm25 | 62.927 | 53 |
| de-1 | opensearch | knn | 150.146 | 143 |
| de-1 | opensearch | hybrid | 211.174 | 203 |
| de-3 | opensearch | bm25 | 33.095 | 24 |
| de-3 | opensearch | knn | 116.785 | 108 |
| de-3 | opensearch | hybrid | 127.275 | 120 |
| de-4 | opensearch | bm25 | 19.742 | 15 |
| de-4 | opensearch | knn | 53.766 | 48 |
| de-4 | opensearch | hybrid | 54.367 | 49 |

## Limits

- Only three questions and the owner-labelled subset of the corpus; no statistical generalization.
- One measured request per method/question, no latency distribution; import verification warms caches.
- SQLite includes current authorization; OpenSearch does not implement production authorization.
- Recall is lenient; strict ranks and ambiguous/conservative results are retained.
- Top-50 candidate absence does not establish absence from the full corpus.
- PDF verification is not repeated; finalized owner gold is used without editing ratings.
