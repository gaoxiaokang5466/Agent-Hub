# OmniAgent RAG 评测复盘：Multi-CPR

> 评测结果来源：`rag_eval_data/reports`  
> 评测日期：2026-05-14  
> 评测目标：验证 OmniAgent RAG 在不同垂直领域下，向量检索、混合检索、查询改写、Rerank 和查询路由的效果与性能取舍。

---

## 1. 评测设置

本次使用 Multi-CPR 的三个领域数据集做检索评测：

| 领域 | knowledge_id | Query 数 |
|---|---|---:|
| 电商 | `multi_cpr_ecom_dev` | 50 |
| 医疗 | `multi_cpr_medical_dev` | 50 |
| 视频 | `multi_cpr_video_dev` | 50 |

评测指标：

- `HitRate`：返回结果中是否命中标准相关文档。
- `MeanRecall`：平均召回率。当前样本大多是单相关文档，所以数值与 HitRate 基本一致。
- `AvgLatency(ms)`：平均检索耗时。

评测策略：

| 策略 | 含义 |
|---|---|
| `vector_top5_no_rewrite_no_rerank` | 只使用向量检索，返回 Top5 |
| `hybrid_top5_no_rewrite_no_rerank` | 向量 + ES 混合检索，返回 Top5 |
| `hybrid_top10_no_rewrite_no_rerank` | 向量 + ES 混合检索，扩大到 Top10 |
| `hybrid_top5_rewrite_rerank` | 混合检索 + Query Rewrite + Rerank |
| `routed_by_query_type` | 根据 Query 类型自动选择检索策略 |

---

## 2. 总体结果

| 领域 | 最优召回策略 | 最优 HitRate | 最低延迟策略 | 最低 AvgLatency |
|---|---|---:|---|---:|
| 电商 | `hybrid_top10_no_rewrite_no_rerank` | 0.94 | `hybrid_top10_no_rewrite_no_rerank` | 200.60ms |
| 医疗 | `hybrid_top10_no_rewrite_no_rerank` / `hybrid_top5_rewrite_rerank` | 0.92 | `hybrid_top5_no_rewrite_no_rerank` | 217.02ms |
| 视频 | `hybrid_top5_rewrite_rerank` | 1.00 | `vector_top5_no_rewrite_no_rerank` | 156.34ms |

完整指标：

| 领域 | 策略 | HitRate | MeanRecall | AvgLatency |
|---|---|---:|---:|---:|
| 电商 | vector top5 | 0.94 | 0.94 | 204.46ms |
| 电商 | hybrid top5 | 0.94 | 0.94 | 210.94ms |
| 电商 | hybrid top10 | 0.94 | 0.94 | 200.60ms |
| 电商 | rewrite + rerank | 0.92 | 0.92 | 12826.37ms |
| 电商 | routed | 0.94 | 0.94 | 204.54ms |
| 医疗 | vector top5 | 0.88 | 0.88 | 230.02ms |
| 医疗 | hybrid top5 | 0.86 | 0.86 | 217.02ms |
| 医疗 | hybrid top10 | 0.92 | 0.92 | 224.56ms |
| 医疗 | rewrite + rerank | 0.92 | 0.92 | 20060.00ms |
| 医疗 | routed | 0.90 | 0.90 | 19988.09ms |
| 视频 | vector top5 | 0.96 | 0.96 | 156.34ms |
| 视频 | hybrid top5 | 0.98 | 0.98 | 168.94ms |
| 视频 | hybrid top10 | 0.98 | 0.98 | 158.12ms |
| 视频 | rewrite + rerank | 1.00 | 1.00 | 16945.21ms |
| 视频 | routed | 0.96 | 0.96 | 184.61ms |

---

## 3. 关键结论

### 3.1 默认策略建议选 `hybrid_top10_no_rewrite_no_rerank`

从三域综合看，`hybrid_top10_no_rewrite_no_rerank` 是最稳的默认策略：

- 电商：HitRate 与最高值持平，延迟最低。
- 医疗：从纯向量的 0.88 提升到 0.92，同时平均延迟仍只有 224.56ms。
- 视频：达到 0.98，仅比 rewrite + rerank 低 0.02，但延迟从 16.9s 降到 158.12ms。

工程取舍上，它用很小的延迟成本换到了更稳定的召回，是更适合作为在线默认配置的方案。

### 3.2 Query Rewrite + Rerank 不适合默认全量开启

`hybrid_top5_rewrite_rerank` 在视频域达到 1.00，在医疗域达到 0.92，但平均耗时非常高：

- 电商：12.8s，且 HitRate 从 0.94 降到 0.92。
- 医疗：20.1s，存在 245s 级极端尾延迟。
- 视频：16.9s，召回最好但不适合实时链路默认开启。

这说明 Query Rewrite 和 Rerank 更适合作为“高风险问题、低置信召回、离线分析、用户愿意等待”的增强策略，而不是默认策略。

### 3.3 医疗域最能体现混合检索价值

医疗域中：

- 纯向量 Top5：0.88。
- 混合 Top5：0.86，反而略降。
- 混合 Top10：0.92，恢复并超过纯向量。

这说明医疗数据中存在一些关键词/实体匹配价值，但 Top5 容量偏小，混合结果竞争会挤掉正确文档。扩大到 Top10 后，混合检索的优势才体现出来。

### 3.4 查询路由策略还不够稳定

`routed_by_query_type` 的表现并没有稳定超过固定策略：

- 电商：0.94，基本等同简单策略。
- 医疗：0.90，低于 hybrid top10 的 0.92。
- 视频：0.96，低于 hybrid top5/top10 的 0.98。

路由统计显示，电商和视频 50 条 Query 都被路由为 `entity_search`，区分度不足；医疗域才出现 `hybrid_safe` 和 `question_search` 两类。后续需要增强路由特征，而不是只按粗粒度 Query 类型判断。

---

## 4. 失败样例观察

### 电商

多数策略共同漏掉：

```text
200015, 200034, 200039
```

rewrite + rerank 额外丢失：

```text
200008
```

说明电商域简单检索已经接近上限，复杂策略没有带来增益，反而可能因为改写或重排引入损失。

### 医疗

纯向量漏掉：

```text
6, 9, 17, 26, 30, 47
```

hybrid top10 相比纯向量追回：

```text
9, 17
```

rewrite + rerank 追回：

```text
6, 9, 17, 26
```

但同时丢失：

```text
16, 46
```

说明增强策略确实能救回部分问题，但也会带来策略性误伤，需要用置信度和超时机制做控制。

### 视频

纯向量漏掉：

```text
35603, 45393
```

hybrid top5/top10 追回：

```text
35603
```

rewrite + rerank 全部追回，达到 1.00。但 routed 策略虽然追回 `35603`，又丢失了 `18317`，说明当前路由规则在视频域有误判。

---

## 5. 后续优化方向

### 5.1 检索默认参数

建议默认配置：

```text
enable_elasticsearch = true
top_k = 10
needs_query_rewrite = false
use_rerank = false
```

原因是该配置在三域中整体效果稳定，平均延迟仍保持在 200ms 左右，适合在线问答默认链路。

### 5.2 条件式开启 Rewrite / Rerank

不建议全量开启 Query Rewrite + Rerank。可以增加触发条件：

- Top1 分数低于阈值。
- Top1 与 Top2 分差很小。
- 向量检索和 ES 检索结果分歧很大。
- 用户问题包含指代、省略、上下文依赖。
- 医疗等高风险领域需要更稳的召回。

同时需要增加：

- Rerank 超时控制。
- 最大候选文档数限制。
- 失败降级到 hybrid top10。
- P95/P99 延迟监控。

### 5.3 查询路由优化

当前 `routed_by_query_type` 区分度不够。建议路由特征从“Query 类型”扩展为“Query + 检索信号”：

- Query 长度。
- 是否包含数字、型号、品牌、专有名词。
- ES 命中强度。
- 向量 Top1 分数。
- Top1/Top2 分差。
- 向量结果和 ES 结果是否一致。
- 是否需要多轮上下文补全。

路由目标不是让策略变复杂，而是只在确实需要时启用昂贵能力。

### 5.4 评测体系补充

当前评测已经覆盖 HitRate、MeanRecall、Latency，但后续还可以补：

- Recall@1 / Recall@5 / Recall@10
- MRR
- NDCG
- Top1 Accuracy
- P50 / P95 / P99 latency
- 按 Query 类型分桶统计
- 生成层 Faithfulness / Answer Relevance / Context Precision

这样可以把 RAG 从“能检索”升级为“可回归、可比较、可优化”。

---

## 6. 面试表达版本

可以这样讲：

> 我后面没有只停留在“RAG 能跑通”，而是用 Multi-CPR 做了一轮检索评测，覆盖电商、医疗、视频三个领域，每个领域抽 50 条 dev query，对比了纯向量、混合检索、扩大 top_k、query rewrite、rerank 和查询路由几种策略。结果发现，默认最适合线上的是 hybrid top10，不开 rewrite 和 rerank：医疗域从 0.88 提到 0.92，视频域到 0.98，延迟仍在 200ms 左右。rewrite + rerank 在视频域能到 1.00，但平均延迟到 16 秒以上，医疗还有极端尾延迟，所以我不会默认全量开启，而是作为低置信召回或高风险场景的兜底策略。这个评测也暴露了当前 query router 区分度不够，后续应该结合检索分数、ES/向量一致性和 query 特征做条件路由。

这段话的重点是：你不是只知道 RAG 链路，还能用数据说明工程取舍。
