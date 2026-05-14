import json
from typing import List

from elasticsearch import Elasticsearch
from loguru import logger

from agentchat.config.es_index import ESIndex
from agentchat.schema.chunk import ChunkModel
from agentchat.schema.search import SearchModel
from agentchat.settings import app_settings


class ESClient:
    """Elasticsearch BM25 client used for keyword recall."""

    def __init__(self):
        self.client = None

    def _get_client(self):
        if self.client is None:
            hosts = app_settings.rag.elasticsearch.get("hosts")
            self.client = Elasticsearch(hosts=hosts)
        return self.client

    async def insert_documents(self, index_name, chunks: List[ChunkModel]):
        index_config = json.loads(ESIndex.index_config)
        client = self._get_client()

        if not client.indices.exists(index=index_name):
            try:
                client.indices.create(index=index_name, body=index_config)
                logger.info(f"Created Elasticsearch index: {index_name}")
            except Exception as err:
                logger.error(f"Create Elasticsearch index {index_name} failed: {err}")
                raise

        try:
            for chunk in chunks:
                client.index(index=index_name, id=chunk.chunk_id, document=chunk.to_dict())
            client.indices.refresh(index=index_name)
        except Exception as err:
            logger.error(f"Index Elasticsearch documents failed: {err}")
            raise

    async def index_documents(self, index_name, chunks):
        await self.insert_documents(index_name, chunks)

    async def search_documents(self, query, index_name):
        return await self._search(query, index_name, "content")

    async def search_documents_summary(self, query, index_name):
        return await self._search(query, index_name, "summary")

    async def _search(self, query, index_name, search_field):
        index_search = {
            "size": 10,
            "timeout": "3s",
            "query": {
                "match": {
                    search_field: {
                        "query": query,
                        "operator": "or",
                        "minimum_should_match": "60%",
                        "boost": 2.0,
                    }
                }
            },
        }
        documents = []

        try:
            client = self._get_client()
            if not client.indices.exists(index=index_name):
                return documents

            response = client.search(index=index_name, body=index_search)
            hits = response.get("hits", {}).get("hits", [])
            for hit in hits:
                source = hit.get("_source", {})
                documents.append(
                    SearchModel(
                        score=float(hit.get("_score") or 0.0),
                        chunk_id=source.get("chunk_id", ""),
                        update_time=source.get("update_time", ""),
                        content=source.get("content", ""),
                        file_name=source.get("file_name", ""),
                        summary=source.get("summary", ""),
                        file_id=source.get("file_id", ""),
                        knowledge_id=source.get("knowledge_id", index_name),
                        source="elasticsearch",
                    )
                )
        except Exception as err:
            logger.error(f"Search Elasticsearch documents failed: {err}")
        return documents

    async def delete_documents(self, file_id, index_name):
        try:
            client = self._get_client()
            if not client.indices.exists(index=index_name):
                return
            delete_query = json.loads(ESIndex.index_delete.format(file_id=file_id))
            client.delete_by_query(index=index_name, body=delete_query, refresh=True)
            logger.info(f"Deleted Elasticsearch documents for file_id={file_id}")
        except Exception as err:
            logger.error(f"Delete Elasticsearch documents failed: {err}")

    async def close(self):
        pass


client = ESClient()
