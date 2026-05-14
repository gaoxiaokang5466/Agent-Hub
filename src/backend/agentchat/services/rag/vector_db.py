from __future__ import annotations

import re
from typing import List, Optional

from loguru import logger

try:
    from pymilvus import (
        Collection,
        CollectionSchema,
        DataType,
        FieldSchema,
        connections,
        utility,
    )
except Exception:
    Collection = None
    CollectionSchema = None
    DataType = None
    FieldSchema = None
    connections = None
    utility = None

from agentchat.core.models.manager import ModelManager
from agentchat.schema.search import SearchModel
from agentchat.settings import app_settings


class MilvusClient:
    """Milvus-backed vector store for RAG chunks."""

    def __init__(self):
        self._alias = "omni_rag"
        self._embed_model = None
        self._connected = False
        self._enabled = True

        if Collection is None:
            logger.warning("pymilvus is unavailable, vector retrieval will be disabled.")
            self._enabled = False

    def _get_config(self):
        rag = app_settings.rag
        vector_db = rag.vector_db if rag and rag.vector_db else {}
        return {
            "host": vector_db.get("host", "127.0.0.1"),
            "port": str(vector_db.get("port", "19530")),
            "user": vector_db.get("user") or "",
            "password": vector_db.get("password") or "",
            "db_name": vector_db.get("db_name") or "default",
            "metric_type": vector_db.get("metric_type", "COSINE"),
            "index_type": vector_db.get("index_type", "AUTOINDEX"),
        }

    def _connect(self):
        if not self._enabled or self._connected:
            return

        config = self._get_config()
        kwargs = {
            "alias": self._alias,
            "host": config["host"],
            "port": config["port"],
            "db_name": config["db_name"],
        }
        if config["user"]:
            kwargs["user"] = config["user"]
        if config["password"]:
            kwargs["password"] = config["password"]

        try:
            connections.connect(**kwargs)
            self._connected = True
            logger.info(f"Connected to Milvus at {config['host']}:{config['port']}")
        except Exception as err:
            logger.error(f"Connect Milvus failed: {err}")
            self._enabled = False

    def _get_embed_model(self):
        if self._embed_model is None:
            self._embed_model = ModelManager.get_embedding_model()
        return self._embed_model

    def _collection_name(self, knowledge_id: str, field: str):
        name = re.sub(r"[^0-9A-Za-z_]", "_", f"{knowledge_id}_{field}")
        if not re.match(r"^[A-Za-z_]", name):
            name = f"c_{name}"
        return name[:255]

    def _schema(self, dim: int):
        fields = [
            FieldSchema(name="chunk_id", dtype=DataType.VARCHAR, max_length=128, is_primary=True),
            FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=dim),
            FieldSchema(name="content", dtype=DataType.VARCHAR, max_length=65535),
            FieldSchema(name="summary", dtype=DataType.VARCHAR, max_length=4096),
            FieldSchema(name="file_id", dtype=DataType.VARCHAR, max_length=128),
            FieldSchema(name="file_name", dtype=DataType.VARCHAR, max_length=512),
            FieldSchema(name="knowledge_id", dtype=DataType.VARCHAR, max_length=128),
            FieldSchema(name="update_time", dtype=DataType.VARCHAR, max_length=64),
            FieldSchema(name="chunk_index", dtype=DataType.INT64),
            FieldSchema(name="char_count", dtype=DataType.INT64),
        ]
        return CollectionSchema(fields=fields, description="OmniAgent RAG chunks")

    def _collection(self, knowledge_id: str, field: str, dim: Optional[int] = None):
        self._connect()
        if not self._enabled:
            return None

        name = self._collection_name(knowledge_id, field)
        if not utility.has_collection(name, using=self._alias):
            if dim is None:
                raise ValueError("Milvus collection does not exist and embedding dim is unknown.")

            collection = Collection(
                name=name,
                schema=self._schema(dim),
                using=self._alias,
                shards_num=2,
            )
            config = self._get_config()
            collection.create_index(
                field_name="embedding",
                index_params={
                    "index_type": config["index_type"],
                    "metric_type": config["metric_type"],
                    "params": {},
                },
            )
            logger.info(f"Created Milvus collection: {name}")
        else:
            collection = Collection(name=name, using=self._alias)

        collection.load()
        return collection

    @staticmethod
    def _clip(value: str, max_length: int):
        value = value or ""
        return value[:max_length]

    async def insert(self, collection_name: str, chunks: List):
        if not self._enabled or not chunks:
            return

        try:
            embed_model = self._get_embed_model()

            content_embeddings = []
            summary_embeddings = []
            for chunk in chunks:
                content_text = (chunk.content or "").strip()
                summary_text = (chunk.summary or content_text).strip()
                content_embeddings.append(embed_model.embed(content_text))
                summary_embeddings.append(embed_model.embed(summary_text))

            if not content_embeddings:
                return

            dim = len(content_embeddings[0])
            content_col = self._collection(collection_name, "content", dim)
            summary_col = self._collection(collection_name, "summary", dim)

            def build_rows(embeddings):
                return [
                    {
                        "chunk_id": self._clip(chunk.chunk_id, 128),
                        "embedding": embeddings[index],
                        "content": self._clip(chunk.content, 65535),
                        "summary": self._clip(chunk.summary or chunk.content, 4096),
                        "file_id": self._clip(chunk.file_id, 128),
                        "file_name": self._clip(chunk.file_name, 512),
                        "knowledge_id": self._clip(chunk.knowledge_id, 128),
                        "update_time": self._clip(chunk.update_time, 64),
                        "chunk_index": int(getattr(chunk, "chunk_index", index)),
                        "char_count": int(getattr(chunk, "char_count", len(chunk.content or ""))),
                    }
                    for index, chunk in enumerate(chunks)
                ]

            content_col.upsert(build_rows(content_embeddings))
            summary_col.upsert(build_rows(summary_embeddings))
            content_col.flush()
            summary_col.flush()
        except Exception as err:
            logger.error(f"Insert Milvus documents failed: {err}")
            raise

    async def search(self, query: str, knowledge_id: str, top_k: int = 10):
        return await self._search_by_field(query, knowledge_id, field="content", top_k=top_k)

    async def search_summary(self, query: str, knowledge_id: str, top_k: int = 10):
        return await self._search_by_field(query, knowledge_id, field="summary", top_k=top_k)

    async def _search_by_field(self, query: str, knowledge_id: str, field: str, top_k: int = 10):
        if not self._enabled:
            return []

        try:
            embed_model = self._get_embed_model()
            query_embedding = embed_model.embed(query)
            collection = self._collection(knowledge_id, field)
            if collection is None:
                return []

            config = self._get_config()
            results = collection.search(
                data=[query_embedding],
                anns_field="embedding",
                param={"metric_type": config["metric_type"], "params": {}},
                limit=top_k,
                output_fields=[
                    "chunk_id",
                    "content",
                    "summary",
                    "file_id",
                    "file_name",
                    "knowledge_id",
                    "update_time",
                ],
            )

            documents = []
            for hit in results[0]:
                entity = hit.entity
                score = float(hit.score)
                documents.append(
                    SearchModel(
                        chunk_id=entity.get("chunk_id"),
                        content=entity.get("content"),
                        score=score,
                        file_id=entity.get("file_id"),
                        file_name=entity.get("file_name"),
                        update_time=entity.get("update_time"),
                        knowledge_id=entity.get("knowledge_id") or knowledge_id,
                        summary=entity.get("summary"),
                        source="milvus",
                    )
                )

            return documents
        except Exception as err:
            logger.error(f"Search Milvus documents failed: {err}")
            return []

    async def delete_by_file_id(self, file_id: str, knowledge_id: str):
        if not self._enabled:
            return

        try:
            for field in ("content", "summary"):
                collection = self._collection(knowledge_id, field)
                if collection is None:
                    continue
                collection.delete(expr=f'file_id == "{file_id}"')
                collection.flush()
        except Exception as err:
            logger.error(f"Delete Milvus documents failed: {err}")
            raise


milvus_client = MilvusClient()
