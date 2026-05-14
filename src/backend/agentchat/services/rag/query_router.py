import re
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class RagRouteDecision:
    route: str
    reason: str
    needs_query_rewrite: bool
    use_rerank: bool
    enable_elasticsearch: Optional[bool] = None
    retrieval_config: dict = field(default_factory=dict)

    def to_dict(self):
        return {
            "route": self.route,
            "reason": self.reason,
            "needs_query_rewrite": self.needs_query_rewrite,
            "use_rerank": self.use_rerank,
            "enable_elasticsearch": self.enable_elasticsearch,
            "retrieval_config": self.retrieval_config,
        }


class RagQueryRouter:
    QUESTION_PATTERNS = (
        "什么",
        "为什么",
        "怎么",
        "如何",
        "是否",
        "有没有",
        "能不能",
        "怎么办",
        "影响",
        "原因",
        "治疗",
        "医生",
        "症状",
        "请问",
        "?",
        "？",
    )
    LATIN_OR_DIGIT_PATTERN = re.compile(r"[A-Za-z0-9]")
    MODEL_PATTERN = re.compile(r"[A-Za-z]+[-_A-Za-z0-9]*\d+|\d+[A-Za-z]+")
    COMPLEX_QUESTION_PATTERNS = (
        "为什么",
        "怎么",
        "如何",
        "怎么办",
        "原因",
        "影响",
        "治疗",
        "症状",
        "诊断",
        "方案",
        "步骤",
        "区别",
        "对比",
    )

    @classmethod
    def route(cls, query: str, domain: Optional[str] = None) -> RagRouteDecision:
        query = (query or "").strip()
        compact_query = re.sub(r"\s+", "", query)
        query_length = len(compact_query)
        has_question_pattern = any(pattern in query for pattern in cls.QUESTION_PATTERNS)
        complex_pattern_count = sum(1 for pattern in cls.COMPLEX_QUESTION_PATTERNS if pattern in query)
        has_complex_question_pattern = complex_pattern_count > 0
        should_use_high_recall = (
            (query_length >= 40 and has_complex_question_pattern)
            or (query_length >= 24 and complex_pattern_count >= 2)
        )
        has_latin_or_digit = bool(cls.LATIN_OR_DIGIT_PATTERN.search(query))
        has_model_pattern = bool(cls.MODEL_PATTERN.search(query))

        if domain in {"ecom", "video"}:
            return cls.entity_search(
                reason=f"domain={domain} is dominated by entity/title retrieval; use fast hybrid top10."
            )

        if domain == "medical":
            if should_use_high_recall:
                return cls.question_search(
                    reason="medical query is long and complex; use rewrite and rerank as a high-recall fallback."
                )
            return cls.hybrid_safe(
                reason="medical retrieval benefits from wider hybrid recall; keep latency stable with hybrid top10."
            )

        if query_length <= 18 and not has_question_pattern:
            return cls.entity_search(
                reason="short entity-like query; preserving exact terms is more important than rewriting."
            )

        if query_length <= 24 and (has_latin_or_digit or has_model_pattern) and not has_question_pattern:
            return cls.entity_search(
                reason="short query with latin/digit/model-like terms; exact matching is important."
            )

        if should_use_high_recall:
            return cls.question_search(
                reason="long complex question; query rewrite and rerank can improve semantic matching."
            )

        return cls.hybrid_safe(
            reason="ambiguous query; use hybrid top10 as the stable default."
        )

    @staticmethod
    def entity_search(reason: str) -> RagRouteDecision:
        return RagRouteDecision(
            route="entity_search",
            reason=reason,
            needs_query_rewrite=False,
            use_rerank=False,
            enable_elasticsearch=True,
            retrieval_config={
                "top_k": 10,
                "recall_limit": 40,
                "min_score": 0.0,
                "vector_weight": 1.0,
                "keyword_weight": 1.25,
            },
        )

    @staticmethod
    def question_search(reason: str) -> RagRouteDecision:
        return RagRouteDecision(
            route="question_search",
            reason=reason,
            needs_query_rewrite=True,
            use_rerank=True,
            enable_elasticsearch=True,
            retrieval_config={
                "top_k": 10,
                "recall_limit": 40,
                "min_score": 0.0,
                "vector_weight": 1.0,
                "keyword_weight": 1.0,
            },
        )

    @staticmethod
    def hybrid_safe(reason: str) -> RagRouteDecision:
        return RagRouteDecision(
            route="hybrid_safe",
            reason=reason,
            needs_query_rewrite=False,
            use_rerank=False,
            enable_elasticsearch=True,
            retrieval_config={
                "top_k": 10,
                "recall_limit": 40,
                "min_score": 0.0,
                "vector_weight": 1.0,
                "keyword_weight": 1.1,
            },
        )
