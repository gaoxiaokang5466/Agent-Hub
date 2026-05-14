# Multi-CPR RAG Evaluation - medical

- knowledge_id: `multi_cpr_medical_dev`
- generated_at: `2026-05-14T11:21:46.752218`

| Variant | HitRate | MeanRecall | AvgLatency(ms) |
| --- | ---: | ---: | ---: |
| vector_top5_no_rewrite_no_rerank | 0.8800 | 0.8800 | 230.02 |
| hybrid_top5_no_rewrite_no_rerank | 0.8600 | 0.8600 | 217.02 |
| hybrid_top10_no_rewrite_no_rerank | 0.9200 | 0.9200 | 224.56 |
| hybrid_top5_rewrite_rerank | 0.9200 | 0.9200 | 20060.00 |
| routed_by_query_type | 0.9000 | 0.9000 | 19988.09 |