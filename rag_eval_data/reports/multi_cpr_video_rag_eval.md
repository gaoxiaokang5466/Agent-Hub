# Multi-CPR RAG Evaluation - video

- knowledge_id: `multi_cpr_video_dev`
- generated_at: `2026-05-14T14:33:28.971731`

| Variant | HitRate | MeanRecall | AvgLatency(ms) |
| --- | ---: | ---: | ---: |
| vector_top5_no_rewrite_no_rerank | 0.9600 | 0.9600 | 156.34 |
| hybrid_top5_no_rewrite_no_rerank | 0.9800 | 0.9800 | 168.94 |
| hybrid_top10_no_rewrite_no_rerank | 0.9800 | 0.9800 | 158.12 |
| hybrid_top5_rewrite_rerank | 1.0000 | 1.0000 | 16945.21 |
| routed_by_query_type | 0.9600 | 0.9600 | 184.61 |