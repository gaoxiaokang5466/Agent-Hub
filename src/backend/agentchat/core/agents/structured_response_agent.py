import json
import re
from pydantic import BaseModel
from langchain_core.messages import SystemMessage, HumanMessage

from agentchat.core.callbacks import usage_metadata_callback
from agentchat.core.models.manager import ModelManager


class StructuredResponseAgent:
    def __init__(self, response_format):
        self.response_format = response_format
        self.model = ModelManager.get_conversation_model()

    def get_structured_response(self, messages):
        prompt = messages if isinstance(messages, str) else json.dumps(messages, ensure_ascii=False)

        model_messages = [
            SystemMessage(content="你是一个只输出JSON对象的助手。不要输出Markdown，不要输出额外文字。"),
            HumanMessage(content=prompt),
        ]

        result = self.model.invoke(
            model_messages,
            config={"callbacks": [usage_metadata_callback]},
        )
        content = (getattr(result, "content", None) or "").strip()

        def _try_parse(payload: str):
            try:
                return self.response_format.model_validate_json(payload)
            except Exception:
                return None

        # 1) 先按严格对象解析
        parsed = _try_parse(content)
        if parsed is not None:
            return parsed

        try:
            # 2) 兼容模型返回数组 JSON 的情况，取第一个对象
            data = json.loads(content)
            if isinstance(data, list) and data:
                first = data[0]
                if isinstance(first, dict):
                    parsed = _try_parse(json.dumps(first, ensure_ascii=False))
                    if parsed is not None:
                        return parsed
        except Exception:
            pass

        # 3) 从文本中提取首个 JSON 对象再解析
        match = re.search(r"\{[\s\S]*\}", content)
        if match:
            parsed = _try_parse(match.group(0))
            if parsed is not None:
                return parsed
        raise ValueError(f"Invalid structured JSON output: {content}")
