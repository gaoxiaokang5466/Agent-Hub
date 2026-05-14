from typing import Optional

from loguru import logger

from agentchat.services.rag.es_client import client as es_client
from agentchat.services.rag.rerank import Reranker
from agentchat.services.rag.retrieval import MixRetrival
from agentchat.services.rag.vector_db import milvus_client
from agentchat.services.rag.query_router import RagQueryRouter
from agentchat.services.rewrite.query_write import query_rewriter
from agentchat.settings import app_settings


class RagHandler:
    @classmethod
    async def query_rewrite(cls, query):
        query_list = await query_rewriter.rewrite(query)
        return query_list

    @classmethod
    async def index_milvus_documents(cls, collection_name, chunks):
        await milvus_client.insert(collection_name, chunks)

    @classmethod
    async def index_es_documents(cls, index_name, chunks):
        await es_client.index_documents(index_name, chunks)

    @classmethod
    def _normalize_names(cls, value):
        if value is None:
            return []
        return value if isinstance(value, list) else [value]

    @classmethod
    def _retrieval_config(cls, overrides=None):
        rag = app_settings.rag
        config = dict(rag.retrival if rag and rag.retrival else {})
        if overrides:
            config.update({key: value for key, value in overrides.items() if value is not None})
        return config

    @classmethod
    def _fuse_documents(cls, es_documents, milvus_documents, limit=20, retrieval_config=None):
        config = cls._retrieval_config(retrieval_config)
        rrf_k = config.get("rrf_k", 60)
        vector_weight = config.get("vector_weight", 1.0)
        keyword_weight = config.get("keyword_weight", 1.0)

        fused = {}

        def add_documents(documents, weight, source):
            documents.sort(key=lambda item: item.score, reverse=True)
            for rank, doc in enumerate(documents, start=1):
                key = doc.chunk_id
                rrf_score = weight * (1.0 / (rrf_k + rank))
                if key not in fused:
                    doc.fused_score = 0.0
                    doc.source = source
                    doc.rank = rank
                    fused[key] = doc
                else:
                    current = fused[key]
                    current.source = "+".join(sorted(set(current.source.split("+") + [source])))
                    current.score = max(current.score, doc.score)
                    if len(doc.content or "") > len(current.content or ""):
                        current.content = doc.content
                    if doc.summary and not current.summary:
                        current.summary = doc.summary
                fused[key].fused_score += rrf_score

        add_documents(milvus_documents, vector_weight, "milvus")
        add_documents(es_documents, keyword_weight, "elasticsearch")

        documents = list(fused.values())
        documents.sort(key=lambda item: item.fused_score or item.score, reverse=True)
        return documents[:limit]

    @classmethod
    async def mix_retrival_documents(
        cls,
        query_list,
        collection_names,
        search_field="summary",
        index_names=None,
        retrieval_config=None,
        enable_elasticsearch=None,
    ):
        collection_names = cls._normalize_names(collection_names)
        index_names = cls._normalize_names(index_names) or collection_names
        config = cls._retrieval_config(retrieval_config)
        recall_limit = config.get("recall_limit", 20)

        if enable_elasticsearch is None:
            enable_elasticsearch = app_settings.rag.enable_elasticsearch

        if enable_elasticsearch:
            es_documents, milvus_documents = await MixRetrival.mix_retrival_documents(
                query_list,
                collection_names,
                index_names,
                search_field,
            )
            return cls._fuse_documents(
                es_documents,
                milvus_documents,
                limit=recall_limit,
                retrieval_config=config,
            )

        documents = await MixRetrival.retrival_milvus_documents(query_list, collection_names, search_field)
        documents.sort(key=lambda item: item.score, reverse=True)

        deduped = []
        seen_chunk_ids = set()
        for doc in documents:
            if doc.chunk_id in seen_chunk_ids:
                continue
            seen_chunk_ids.add(doc.chunk_id)
            doc.fused_score = doc.score
            deduped.append(doc)
            if len(deduped) >= recall_limit:
                break
        return deduped

    @classmethod
    def _document_score(cls, doc):
        if doc.rerank_score is not None:
            return doc.rerank_score
        if doc.fused_score is not None:
            return doc.fused_score
        return doc.score

    @classmethod
    def _format_documents_with_references(cls, documents):
        if not documents:
            return "No relevant documents found."

        blocks = []
        for index, doc in enumerate(documents, start=1):
            score = cls._document_score(doc)
            blocks.append(
                "\n".join(
                    [
                        f"[Reference {index}]",
                        f"file_name: {doc.file_name}",
                        f"chunk_id: {doc.chunk_id}",
                        f"knowledge_id: {doc.knowledge_id}",
                        f"source: {doc.source}",
                        f"score: {score:.4f}",
                        "content:",
                        doc.content or "",
                    ]
                )
        )
        return "\n\n".join(blocks)

    @classmethod
    def _format_reference_summary(cls, documents):
        if not documents:
            return []

        references = []
        for index, doc in enumerate(documents, start=1):
            references.append(
                {
                    "reference_id": index,
                    "file_name": doc.file_name,
                    "chunk_id": doc.chunk_id,
                    "file_id": doc.file_id,
                    "knowledge_id": doc.knowledge_id,
                    "source": doc.source,
                    "score": cls._document_score(doc),
                    "raw_score": doc.score,
                    "fused_score": doc.fused_score,
                    "rerank_score": doc.rerank_score,
                    "rank": doc.rank,
                    "summary": doc.summary,
                    "content": doc.content,
                    "update_time": doc.update_time,
                }
            )
        return references

    @classmethod
    async def retrieve_ranked_document_models(
        cls,
        query,
        collection_names,
        index_names=None,
        min_score: Optional[float] = None,
        top_k: Optional[int] = None,
        needs_query_rewrite: bool = True,
        search_field: str = "content",
        retrieval_config=None,
        enable_elasticsearch=None,
        use_rerank: bool = True,
        route_query: bool = False,
        route_domain: Optional[str] = None,
        return_route: bool = False,
    ):
        route_decision = None
        if route_query:
            route_decision = RagQueryRouter.route(query, domain=route_domain)
            route_config = route_decision.retrieval_config
            route_config.update(retrieval_config or {})
            retrieval_config = route_config
            needs_query_rewrite = route_decision.needs_query_rewrite
            use_rerank = route_decision.use_rerank
            if enable_elasticsearch is None:
                enable_elasticsearch = route_decision.enable_elasticsearch

        config = cls._retrieval_config(retrieval_config)
        if min_score is None:
            min_score = config.get("min_score", 0.0)
        if top_k is None:
            top_k = config.get("top_k", 5)

        if needs_query_rewrite:
            rewritten_queries = await cls.query_rewrite(query)
        else:
            rewritten_queries = [query]

        retrieved_documents = await cls.mix_retrival_documents(
            rewritten_queries,
            collection_names,
            search_field,
            index_names=index_names,
            retrieval_config=config,
            enable_elasticsearch=enable_elasticsearch,
        )
        if not retrieved_documents:
            return ([], route_decision) if return_route else []

        if not use_rerank:
            filtered_results = []
            retrieved_documents.sort(key=cls._document_score, reverse=True)
            for doc in retrieved_documents[:top_k]:
                score = cls._document_score(doc)
                if min_score is not None and score < min_score:
                    continue
                filtered_results.append(doc)
            return (filtered_results, route_decision) if return_route else filtered_results

        documents_to_rerank = [doc.content for doc in retrieved_documents]
        reranked_docs = await Reranker.rerank_documents(query, documents_to_rerank)

        filtered_results = []
        actual_top_k = top_k if top_k is not None else 0
        for reranked_doc in reranked_docs[:actual_top_k]:
            if min_score is not None and reranked_doc.score < min_score:
                continue
            original_doc = retrieved_documents[reranked_doc.index]
            original_doc.rerank_score = reranked_doc.score
            original_doc.content = reranked_doc.content
            filtered_results.append(original_doc)

        return (filtered_results, route_decision) if return_route else filtered_results

    @classmethod
    async def rag_query_summary(
        cls,
        query,
        knowledges_id,
        min_score: Optional[float] = None,
        top_k: Optional[int] = None,
        needs_query_rewrite: bool = True,
        retrieval_config=None,
        enable_elasticsearch=None,
        use_rerank: bool = True,
        route_query: bool = False,
        route_domain: Optional[str] = None,
    ):
        documents = await cls.retrieve_ranked_document_models(
            query=query,
            collection_names=knowledges_id,
            index_names=knowledges_id,
            min_score=min_score,
            top_k=top_k,
            needs_query_rewrite=needs_query_rewrite,
            search_field="summary",
            retrieval_config=retrieval_config,
            enable_elasticsearch=enable_elasticsearch,
            use_rerank=use_rerank,
            route_query=route_query,
            route_domain=route_domain,
        )
        if len(documents) < (top_k or cls._retrieval_config(retrieval_config).get("top_k", 5)):
            logger.info("Summary recall is insufficient, falling back to content recall.")
            return await cls.retrieve_ranked_documents(
                query,
                knowledges_id,
                knowledges_id,
                min_score=min_score,
                top_k=top_k,
                needs_query_rewrite=needs_query_rewrite,
                retrieval_config=retrieval_config,
                enable_elasticsearch=enable_elasticsearch,
                use_rerank=use_rerank,
                route_query=route_query,
                route_domain=route_domain,
            )
        return cls._format_documents_with_references(documents)

    @classmethod
    async def retrieve_ranked_documents(
        cls,
        query,
        collection_names,
        index_names=None,
        min_score: Optional[float] = None,
        top_k: Optional[int] = None,
        needs_query_rewrite: bool = True,
        retrieval_config=None,
        enable_elasticsearch=None,
        use_rerank: bool = True,
        route_query: bool = False,
        route_domain: Optional[str] = None,
    ):
        documents = await cls.retrieve_ranked_document_models(
            query=query,
            collection_names=collection_names,
            index_names=index_names,
            min_score=min_score,
            top_k=top_k,
            needs_query_rewrite=needs_query_rewrite,
            search_field="content",
            retrieval_config=retrieval_config,
            enable_elasticsearch=enable_elasticsearch,
            use_rerank=use_rerank,
            route_query=route_query,
            route_domain=route_domain,
        )
        return cls._format_documents_with_references(documents)

    @classmethod
    async def retrieve_with_references(
        cls,
        query,
        collection_names,
        index_names=None,
        min_score: Optional[float] = None,
        top_k: Optional[int] = None,
        needs_query_rewrite: bool = True,
        retrieval_config=None,
        enable_elasticsearch=None,
        use_rerank: bool = True,
        route_query: bool = False,
        route_domain: Optional[str] = None,
    ):
        result = await cls.retrieve_ranked_document_models(
            query=query,
            collection_names=collection_names,
            index_names=index_names,
            min_score=min_score,
            top_k=top_k,
            needs_query_rewrite=needs_query_rewrite,
            retrieval_config=retrieval_config,
            enable_elasticsearch=enable_elasticsearch,
            use_rerank=use_rerank,
            route_query=route_query,
            route_domain=route_domain,
            return_route=True,
        )
        documents, route_decision = result
        return {
            "query": query,
            "content": cls._format_documents_with_references(documents),
            "references": cls._format_reference_summary(documents),
            "reference_count": len(documents),
            "route": route_decision.to_dict() if route_decision else None,
        }

    @classmethod
    async def delete_documents_es_milvus(cls, file_id, knowledge_id):
        if app_settings.rag.enable_elasticsearch:
            await es_client.delete_documents(file_id, knowledge_id)
        await milvus_client.delete_by_file_id(file_id, knowledge_id)
