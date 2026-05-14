class ChunkModel:
    def __init__(
        self,
        chunk_id,
        content,
        file_id,
        file_name,
        update_time,
        knowledge_id,
        summary="",
        chunk_index=0,
        char_count=None,
    ):
        self.chunk_id = chunk_id
        self.content = content
        self.file_id = file_id
        self.file_name = file_name
        self.update_time = update_time
        self.knowledge_id = knowledge_id
        self.summary = summary
        self.chunk_index = chunk_index
        self.char_count = char_count if char_count is not None else len(content or "")

    def to_dict(self):
        return {
            "chunk_id": self.chunk_id,
            "content": self.content,
            "file_id": self.file_id,
            "file_name": self.file_name,
            "knowledge_id": self.knowledge_id,
            "update_time": self.update_time,
            "summary": self.summary,
            "chunk_index": self.chunk_index,
            "char_count": self.char_count
        }
