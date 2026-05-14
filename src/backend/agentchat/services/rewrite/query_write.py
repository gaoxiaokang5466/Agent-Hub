import json
import re

from loguru import logger
from langchain_core.messages import HumanMessage, SystemMessage

from agentchat.core.models.manager import ModelManager
from agentchat.prompts.rewrite import system_query_rewrite
from agentchat.prompts.rewrite import user_query_write

class QueryRewrite:
    def __init__(self):
        self.client = ModelManager.get_conversation_model(temperature=0)

    @staticmethod
    def _strip_code_fence(content):
        cleaned = content.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
            cleaned = re.sub(r"\s*```$", "", cleaned)
        return cleaned.strip()

    @staticmethod
    def _remove_reasoning(content):
        return re.sub(r"<think>[\s\S]*?</think>", "", content, flags=re.IGNORECASE).strip()

    @staticmethod
    def _is_useful_json(value):
        if isinstance(value, list):
            return any(isinstance(item, str) and item.strip() for item in value)
        if isinstance(value, dict):
            for key in ("variations", "queries", "rewrites"):
                items = value.get(key)
                if isinstance(items, list) and any(isinstance(item, str) and item.strip() for item in items):
                    return True
        return False

    @staticmethod
    def _extract_json(content):
        cleaned = QueryRewrite._remove_reasoning(QueryRewrite._strip_code_fence(content))
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            pass

        decoder = json.JSONDecoder()
        candidates = []
        for index, char in enumerate(cleaned):
            if char not in "[{":
                continue
            try:
                value, _ = decoder.raw_decode(cleaned[index:])
            except json.JSONDecodeError:
                continue
            candidates.append(value)

        for candidate in reversed(candidates):
            if QueryRewrite._is_useful_json(candidate):
                return candidate
        raise ValueError("No valid JSON array or object found in rewrite response.")

    @staticmethod
    def _normalize_result(result, user_input):
        if isinstance(result, dict):
            result = result.get("variations") or result.get("queries") or result.get("rewrites") or []

        if not isinstance(result, list):
            return [user_input]

        queries = [item.strip() for item in result if isinstance(item, str) and item.strip()]
        deduped = []
        for query in [user_input, *queries[:3]]:
            if query not in deduped:
                deduped.append(query)

        return deduped or [user_input]

    async def rewrite(self, user_input):
        rewrite_prompt = user_query_write.format(user_input=user_input)
        response = self.client.invoke([SystemMessage(content=system_query_rewrite), HumanMessage(content=rewrite_prompt)])

        try:
            result = self._extract_json(response.content or "")
            return self._normalize_result(result, user_input)
        except Exception as e:
            logger.info(f"json loads error: {e}")
            return [user_input]

query_rewriter = QueryRewrite()
