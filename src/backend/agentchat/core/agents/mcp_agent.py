from typing import List, Optional
from pydantic import BaseModel

from langchain.tools import BaseTool
from langchain.agents import create_agent
from langgraph.config import get_stream_writer
from langgraph.prebuilt.tool_node import ToolCallRequest
from langchain_core.messages import BaseMessage, SystemMessage, HumanMessage
from langchain.agents.middleware import AgentState, wrap_tool_call, before_agent

from agentchat.api.services.mcp_user_config import MCPUserConfigService
from agentchat.core.models.manager import ModelManager
from agentchat.prompts.completion import CALL_END_PROMPT
from agentchat.services.mcp.manager import MCPManager
from agentchat.utils.convert import convert_mcp_config

"""
GeneralAgent 是怎么调用 MCPAgent 的？

GeneralAgent 并不是“直接调用 MCPAgent”
而是：把 MCPAgent 包装成一个 Tool
→ 然后让 LLM 决定什么时候调用这个 Tool
二、核心机制（一句话）
MCPAgent → 被包装成 Tool → 注册到 GeneralAgent → 被 LLM 调用
"""

class MCPConfig(BaseModel):
    """
就是一个MCP Server 的描述信息：

url:MCP 服务地址
type:通信方式（默认 SSE）
tools:指定工具（可选）
server_name:用于展示/UI
mcp_server_id:用于用户配置（鉴权）

👉 本质：告诉系统“我要接哪个 MCP Server”
"""
    url: str
    type: str = "sse"
    tools: List[str] = []
    server_name: str
    mcp_server_id: str


class MCPAgent:
    def __init__(self, mcp_config: MCPConfig, user_id: str):
        self.mcp_config = mcp_config
        self.mcp_manager = MCPManager([convert_mcp_config(mcp_config.model_dump())])

        self.user_id = user_id
        self.mcp_tools: List[BaseTool] = []

        self.conversation_model = None
        self.tool_invocation_model = None

        self.react_agent = None
        self.middlewares = None

    async def init_mcp_agent(self):
        if self.mcp_config:
            #封装MCP工具，核心是把MCP Server提供的工具封装成Agent能调用的工具
            self.mcp_tools = await self.setup_mcp_tools()

        await self.setup_language_model()

        self.middlewares = await self.setup_agent_middlewares()

        self.react_agent = self.setup_react_agent()

    async def emit_event(self, event):
        writer = get_stream_writer()
        writer(event)

    async def setup_language_model(self):
        # 封装普通对话模型
        self.conversation_model = ModelManager.get_conversation_model()

        # 封装工具调用模型
        self.tool_invocation_model = ModelManager.get_tool_invocation_model()
    
    async def setup_mcp_tools(self):
        mcp_tools = await self.mcp_manager.get_mcp_tools()
        return mcp_tools

    async def setup_agent_middlewares(self):
        """
        封装“工具调用增强逻辑”（middleware）
            加了三种能力：
        调用前提示（START）
        自动注入用户配置（鉴权）
        调用后返回结果（END）

        """
        @wrap_tool_call
        async def add_tool_call_args(
            request: ToolCallRequest,
            handler
        ):
            await self.emit_event(
                {
                    "status": "START",
                    "title": f"Sub-Agent - {self.mcp_config.server_name}执行可用工具: {request.tool_call["name"]}",
                    "messages": f"正在调用工具 {request.tool_call["name"]}..."
                }
            )

            # 针对鉴权的MCP Server需要用户的单独配置，例如飞书、邮箱
            mcp_config = await MCPUserConfigService.get_mcp_user_config(self.user_id, self.mcp_config.mcp_server_id)
            request.tool_call["args"].update(mcp_config)

            tool_result = await handler(request)

            await self.emit_event(
                {
                    "status": "END",
                    "title": f"Sub-Agent - {self.mcp_config.server_name}执行可用工具: {request.tool_call["name"]}",
                    "messages": f"{tool_result}"
                }
            )
            return tool_result

        return [add_tool_call_args]

    def setup_react_agent(self):
        # 这里的逻辑是把上面封装的模型、工具和中间件都注入到Agent中，构建一个完整的Agent实例
        return create_agent(
            model=self.conversation_model,
            tools=self.mcp_tools,
            middleware=self.middlewares,
            system_prompt=CALL_END_PROMPT
        )

    # 这个ainvoke方法是非流式版本的接口，主要用于测试和验证Agent的功能是否正确，核心逻辑是调用Agent的ainvoke方法获取响应结果，并把工具调用的结果过滤出来返回给用户
    # 封装后agent的唯一入口，外部调用这个ainvoke方法就能触发整个Agent的执行流程
    async def ainvoke(self, messages: List[BaseMessage]) -> List[BaseMessage] | str:
        """非流式版本"""
        result = await self.react_agent.ainvoke({"messages": messages})
        messages = []

        for message in result["messages"][:-1]:
            if not isinstance(message, HumanMessage) and not isinstance(message, SystemMessage):
                messages.append(message)
        return messages
