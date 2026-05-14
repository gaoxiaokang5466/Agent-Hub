chunk切分：

*我的 chunk 切分不是简单按固定长度截断，而是按文件类型做结构化处理。普通文本按行累积，默认 500 字符一个 chunk，并保留 100 字符 overlap，避免跨块语义断裂。Markdown 会先解析 1-5 级标题，维护标题路径，把标题路径拼到每个 chunk 前面，再按段落合并到 256-512 字符左右；如果段落过长，会优先在句子边界切分，并避免切断 Markdown 链接和图片，同时保留 128 字符 overlap。PDF 会先用 pymupdf4llm 转成 Markdown，抽取图片并重写图片链接，然后复用 Markdown 切分；DOCX 和 PPTX 先转 PDF，再走 PDF 到 Markdown 的链路；Excel 会按 sheet 转成文本，保留 sheet 名和行结构；图片会用视觉模型生成 300 字以内描述后再作为文本入库。最终每个 chunk 都会保存 chunk_id、file_id、file_name、knowledge_id、chunk_index、char_count 等元数据，后续分别写入 Milvus 的 content/summary 双字段向量索引和 ES 关键词索引。*



我设计的 RAG 不是单纯向量检索，而是完整的检索增强链路。入库时先做多格式文档解析，把 Markdown、PDF、DOCX、PPT、图片、Excel 等文件统一转成 chunk；每个 chunk 保存 content、summary 和文件元信息。索引层我做了 content/summary 双字段向量索引，分别写入 Milvus，同时写入 Elasticsearch 做关键词索引。查询时先根据 query 类型走自适应路由：实体、标题、型号类问题走低延迟 hybrid top10；普通问题走 hybrid_safe；复杂长问答或医疗高风险问题才触发 query rewrite 和 rerank。混合召回时用 Milvus 做语义检索、ES 做关键词检索，再用 RRF 融合排序，最后按 top_k 和 min_score 过滤，并带引用信息返回给 Agent。后面我用 Multi-CPR 做了电商、医疗、视频三域评测，发现 hybrid top10 是默认性价比最高的策略，医疗域 HitRate/MeanRecall 从 88% 提到 92%，视频域达到 98%，平均延迟约 200ms；rewrite + rerank 虽然召回上限更高，但延迟太大，所以我把它设计成复杂问题兜底，而不是默认全量开启。