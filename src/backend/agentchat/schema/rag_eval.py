from typing import List, Optional

from pydantic import BaseModel, Field


class RagEvalCase(BaseModel):
    question: str = Field(..., description="Question to evaluate.")
    knowledge_ids: List[str] = Field(..., description="Knowledge bases used for retrieval.")
    expected_keywords: List[str] = Field(default_factory=list, description="Keywords expected in recalled chunks.")
    expected_file_names: List[str] = Field(default_factory=list, description="Files expected to be cited.")
    expected_chunk_ids: List[str] = Field(default_factory=list, description="Chunk ids expected to be recalled.")
    min_expected_hits: int = Field(default=1, description="Minimum keyword/file hits to count this case as passed.")


class RagRetrievalVariant(BaseModel):
    name: str = Field(..., description="Variant name shown in the comparison report.")
    top_k: Optional[int] = None
    min_score: Optional[float] = None
    recall_limit: Optional[int] = None
    rrf_k: Optional[int] = None
    vector_weight: Optional[float] = None
    keyword_weight: Optional[float] = None
    enable_elasticsearch: Optional[bool] = None
    needs_query_rewrite: Optional[bool] = None
    use_rerank: Optional[bool] = None
    route_query: bool = False
    route_domain: Optional[str] = None

    def to_retrieval_config(self):
        config = {
            "top_k": self.top_k,
            "min_score": self.min_score,
            "recall_limit": self.recall_limit,
            "rrf_k": self.rrf_k,
            "vector_weight": self.vector_weight,
            "keyword_weight": self.keyword_weight,
        }
        return {key: value for key, value in config.items() if value is not None}


class RagEvalRequest(BaseModel):
    cases: List[RagEvalCase]
    top_k: Optional[int] = None
    min_score: Optional[float] = None
    needs_query_rewrite: bool = True
    enable_elasticsearch: Optional[bool] = None
    use_rerank: bool = True
    route_query: bool = False
    route_domain: Optional[str] = None


class RagEvalCaseResult(BaseModel):
    question: str
    passed: bool
    hit_count: int
    keyword_hits: int
    file_hits: int
    chunk_hits: int
    retrieved_count: int
    latency_ms: float
    route: Optional[dict] = None
    references: List[dict]


class RagEvalResponse(BaseModel):
    variant_name: str = "default"
    total: int
    passed: int
    pass_rate: float
    average_retrieved_count: float
    average_latency_ms: float
    results: List[RagEvalCaseResult]


class RagCompareRequest(BaseModel):
    cases: List[RagEvalCase]
    variants: List[RagRetrievalVariant]


class RagCompareResponse(BaseModel):
    total_variants: int
    total_cases: int
    best_variant: Optional[str] = None
    results: List[RagEvalResponse]
