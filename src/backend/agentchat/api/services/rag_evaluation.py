import time

from agentchat.schema.rag_eval import (
    RagCompareRequest,
    RagCompareResponse,
    RagEvalRequest,
    RagEvalResponse,
    RagEvalCaseResult,
)
from agentchat.services.rag.handler import RagHandler


class RagEvaluationService:
    @classmethod
    async def evaluate(cls, request: RagEvalRequest, variant_name: str = "default", retrieval_config=None):
        results = []

        for case in request.cases:
            start_time = time.perf_counter()
            result = await RagHandler.retrieve_ranked_document_models(
                query=case.question,
                collection_names=case.knowledge_ids,
                index_names=case.knowledge_ids,
                top_k=request.top_k,
                min_score=request.min_score,
                needs_query_rewrite=request.needs_query_rewrite,
                retrieval_config=retrieval_config,
                enable_elasticsearch=request.enable_elasticsearch,
                use_rerank=request.use_rerank,
                route_query=request.route_query,
                route_domain=request.route_domain,
                return_route=True,
            )
            documents, route_decision = result
            latency_ms = round((time.perf_counter() - start_time) * 1000, 2)

            references = [document.to_dict() for document in documents]
            content_blob = "\n".join([document.content or "" for document in documents]).lower()
            file_names = {document.file_name for document in documents}
            chunk_ids = {document.chunk_id for document in documents}

            keyword_hits = sum(
                1 for keyword in case.expected_keywords if keyword.lower() in content_blob
            )
            file_hits = sum(
                1 for file_name in case.expected_file_names if file_name in file_names
            )
            chunk_hits = sum(
                1 for chunk_id in case.expected_chunk_ids if chunk_id in chunk_ids
            )
            hit_count = keyword_hits + file_hits + chunk_hits
            passed = hit_count >= case.min_expected_hits

            results.append(
                RagEvalCaseResult(
                    question=case.question,
                    passed=passed,
                    hit_count=hit_count,
                    keyword_hits=keyword_hits,
                    file_hits=file_hits,
                    chunk_hits=chunk_hits,
                    retrieved_count=len(documents),
                    latency_ms=latency_ms,
                    route=route_decision.to_dict() if route_decision else None,
                    references=references,
                )
            )

        total = len(results)
        passed = sum(1 for result in results if result.passed)
        average_retrieved_count = (
            sum(result.retrieved_count for result in results) / total if total else 0.0
        )
        average_latency_ms = (
            sum(result.latency_ms for result in results) / total if total else 0.0
        )

        return RagEvalResponse(
            variant_name=variant_name,
            total=total,
            passed=passed,
            pass_rate=passed / total if total else 0.0,
            average_retrieved_count=average_retrieved_count,
            average_latency_ms=average_latency_ms,
            results=results,
        )

    @classmethod
    async def compare(cls, request: RagCompareRequest):
        variant_results = []

        for variant in request.variants:
            eval_request = RagEvalRequest(
                cases=request.cases,
                top_k=variant.top_k,
                min_score=variant.min_score,
                needs_query_rewrite=True if variant.needs_query_rewrite is None else variant.needs_query_rewrite,
                enable_elasticsearch=variant.enable_elasticsearch,
                use_rerank=True if variant.use_rerank is None else variant.use_rerank,
                route_query=variant.route_query,
                route_domain=variant.route_domain,
            )
            result = await cls.evaluate(
                eval_request,
                variant_name=variant.name,
                retrieval_config=variant.to_retrieval_config(),
            )
            variant_results.append(result)

        best_variant = None
        if variant_results:
            best = max(
                variant_results,
                key=lambda item: (item.pass_rate, -item.average_latency_ms),
            )
            best_variant = best.variant_name

        return RagCompareResponse(
            total_variants=len(variant_results),
            total_cases=len(request.cases),
            best_variant=best_variant,
            results=variant_results,
        )
