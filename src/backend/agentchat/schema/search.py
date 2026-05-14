
class SearchModel:
    def __init__(
        self,
        chunk_id,
        content,
        score,
        file_id,
        file_name,
        update_time,
        knowledge_id,
        summary,
        source="vector",
        fused_score=None,
        rerank_score=None,
        rank=None,
    ):
        self.chunk_id = chunk_id
        self.content = content
        self.summary = summary
        self.file_id = file_id
        self.score = score
        self.fused_score = fused_score
        self.rerank_score = rerank_score
        self.rank = rank
        self.source = source
        self.file_name = file_name
        self.update_time = update_time
        self.knowledge_id = knowledge_id

    def to_dict(self):
        return {
            "chunk_id": self.chunk_id,
            "content": self.content,
            "score": self.score,
            "fused_score": self.fused_score,
            "rerank_score": self.rerank_score,
            "rank": self.rank,
            "source": self.source,
            "summary": self.summary,
            "file_id": self.file_id,
            "file_name": self.file_name,
            "knowledge_id": self.knowledge_id,
            "update_time": self.update_time
        }

    def reference_label(self):
        return f"{self.file_name} | chunk_id={self.chunk_id} | source={self.source}"
