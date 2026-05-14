from agentchat.services.rag.es_client import client as es_client
from agentchat.services.rag.vector_db import milvus_client


class MixRetrival:
    @staticmethod
    def _normalize_names(value):
        if value is None:
            return []
        return value if isinstance(value, list) else [value]

    @classmethod
    async def retrival_milvus_documents(cls, query, knowledges_id, search_field):
        documents = []
        queries = query if isinstance(query, list) else [query]
        knowledges_id = cls._normalize_names(knowledges_id)

        for current_query in queries:
            for knowledge_id in knowledges_id:
                if search_field == "summary":
                    documents += await milvus_client.search_summary(current_query, knowledge_id)
                else:
                    documents += await milvus_client.search(current_query, knowledge_id)

        return documents

    @classmethod
    async def retrival_es_documents(cls, query, index_names, search_field):
        documents = []
        queries = query if isinstance(query, list) else [query]
        index_names = cls._normalize_names(index_names)

        for current_query in queries:
            for index_name in index_names:
                if search_field == "summary":
                    documents += await es_client.search_documents_summary(current_query, index_name)
                else:
                    documents += await es_client.search_documents(current_query, index_name)

        return documents

    @classmethod
    async def mix_retrival_documents(cls, query_list, collection_names, index_names, search_field):
        es_documents = []
        milvus_documents = []

        for query in query_list:
            es_documents += await cls.retrival_es_documents(query, index_names, search_field)
            milvus_documents += await cls.retrival_milvus_documents(query, collection_names, search_field)

        return es_documents, milvus_documents
