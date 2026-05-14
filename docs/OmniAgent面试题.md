# OmniAgent 项目面试题大全

> 本文档基于 OmniAgent 项目源码，按照模块分类整理了 AI 应用开发面试中可能被问到的问题。
> 每道题都力求深入源码细节，帮助你真正做到"知其然，知其所以然"。

---

## 目录

- [一、系统架构与工程化](#一系统架构与工程化)
- [二、Agent 核心机制](#二agent-核心机制)
- [三、RAG 检索增强生成](#三rag-检索增强生成)
- [四、Tool Calling 与工具系统](#四tool-calling-与工具系统)
- [五、MCP 协议集成](#五mcp-协议集成)
- [六、模型管理与多模型调度](#六模型管理与多模型调度)
- [七、Skill 技能系统](#七skill-技能系统)
- [八、记忆系统 (Memory)](#八记忆系统-memory)
- [九、流式输出与前后端通信](#九流式输出与前后端通信)
- [十、安全认证与权限](#十安全认证与权限)
- [十一、Text2SQL Agent](#十一text2sql-agent)
- [十二、CodeAct Agent 与沙箱执行](#十二codeact-agent-与沙箱执行)
- [十三、Plan-Execute Agent](#十三plan-execute-agent)
- [十四、OpenAPI 工具适配器](#十四openapi-工具适配器)
- [十五、部署与运维](#十五部署与运维)
- [十六、综合设计题](#十六综合设计题)

---

## 一、系统架构与工程化

### 1.1 整体架构

**Q1: 请描述 OmniAgent 的分层架构设计，每一层的职责是什么？层与层之间如何解耦？**

> 提示：从用户层、对话层、Agent决策层、能力层、模型层、数据层六个维度展开，结合 `completion.py` 的请求链路说明。

**Q2: 项目为什么选择 FastAPI 而不是 Flask 或 Django？在异步场景下 FastAPI 有什么优势？**

> 提示：结合 `async/await`、SSE 流式输出、自动 OpenAPI 文档生成等特性分析。

**Q3: 项目的目录结构是如何组织的？`api/v1`、`api/services`、`core`、`services`、`tools` 这些目录各自的职责和边界在哪里？**

**Q4: 项目中 `database/dao` 和 `database/models` 是什么关系？为什么不直接在路由层操作数据库？**

### 1.2 配置管理

**Q5: `Settings` 类是如何实现配置热加载的？`config.yaml` 被修改后需要重启服务吗？**

> 提示：分析 `settings.py` 中 `initialize_app_settings` 的实现，以及 Pydantic `BaseSettings` 的使用。

**Q6: 项目中 `multi_models` 配置了哪些模型角色（conversation_model、tool_call_model、reasoning_model 等）？为什么要区分这些角色，而不是用一个模型处理所有任务？**

---

## 二、Agent 核心机制

### 2.1 GeneralAgent（通用 Agent）

**Q7: `GeneralAgent.init_agent()` 的初始化流程是怎样的？各个 setup 方法的执行顺序有什么讲究？**

> 提示：关注 MCP tools、普通 tools、Skill tools、Knowledge tool 的加载顺序和依赖关系。

**Q8: `GeneralAgent` 如何将 MCP Server、Skill、知识库都统一为 Tool 的形式？这种"万物皆 Tool"的设计有什么好处和潜在问题？**

> 提示：分析 `setup_mcp_agent_as_tools`、`setup_agent_skill_as_tools`、`setup_knowledge_tool` 三个方法。

**Q9: `tool_metadata_map` 字典的作用是什么？为什么需要区分工具的类型（工具/Skill/MCP）？在流式输出中如何体现？**

**Q10: `GeneralAgent` 使用了 LangChain 的 `create_agent` 而不是自己手写 ReAct 循环，对比项目中 `ReactAgent` 的手写实现，两种方式各有什么优劣？**

### 2.2 ReactAgent（ReAct 推理与执行）

**Q11: 请详细描述 `ReactAgent` 的 LangGraph 图结构：包含哪些节点？节点之间的边是如何定义的？`_should_continue` 条件边的判断逻辑是什么？**

> 提示：节点 `call_tool_node` → 条件边 → `execute_tool_node` / `END`，循环回到 `call_tool_node`。

**Q12: `ReactAgent` 中 `tool_call_count` 和 `model_call_count` 这两个状态变量的用途是什么？在实际运行中它们如何递增？如果不做上限控制会有什么风险？**

**Q13: `_call_tool_node` 中调用了 `model.bind_tools(self.tools)`，这里的 `bind_tools` 做了什么？LangChain 是如何将工具定义注入到 LLM 请求中的？**

**Q14: `ReactAgent` 使用了 `stream_mode=["messages", "custom"]`，这两种 stream mode 分别用于传输什么数据？`get_stream_writer()` 是如何与 `custom` 模式关联的？**

**Q15: 如果模型返回了不存在的 tool_name（幻觉），`ReactAgent` 的 `_execute_tool_node` 会怎么处理？有什么改进建议？**

### 2.3 Middleware 中间件机制

**Q16: `EmitEventAgentMiddleware` 实现了哪几个钩子方法？每个钩子在 Agent 执行的哪个阶段被调用？**

> 提示：`awrap_model_call`、`awrap_tool_call`、`aafter_model`。

**Q17: `aafter_model` 中当 `last_message.tool_calls` 存在时增加 `model_call_count`，否则跳转到 `end`。这个逻辑的设计意图是什么？为什么不直接用 LangGraph 的条件边来控制？**

**Q18: `awrap_model_call` 中从 `request.state` 获取 `available_tools` 并注入到请求中，这是为了支持什么功能？这个功能与 `search_available_tools` 工具有什么关系？**

---

## 三、RAG 检索增强生成

### 3.1 RAG 整体流程

**Q19: 请完整描述 OmniAgent 中一次 RAG 检索的完整链路（从用户输入到最终返回结果）。涉及哪些关键步骤和组件？**

> 提示：Query Rewrite → Mix Retrieval → Rerank → Filter & Concat，对应 `RagHandler.retrieve_ranked_documents`。

**Q20: 项目为什么要在检索前做 Query Rewrite（查询重写）？`QueryRewrite` 是如何实现的？重写后的多个 query 是如何参与后续检索的？**

> 提示：分析 `query_write.py`，LLM 将单个 query 扩展为多个相关 query，扩大召回率。

### 3.2 混合检索

**Q21: `MixRetrival` 实现了向量检索（Milvus/Chroma）和关键词检索（Elasticsearch）的混合方案。为什么需要两种检索方式？各自擅长捕捉什么类型的相关性？**

**Q22: 混合检索的结果是如何合并去重的？`seen_chunk_ids` 的去重策略是什么？为什么限制最多返回 10 个文档？**

**Q23: `RagHandler` 中先对 `summary` 字段检索，如果结果不足再对 `content` 字段检索（`rag_query_summary` 方法），这种两阶段检索策略的设计意图是什么？**

### 3.3 向量数据库

**Q24: 项目中 `MilvusClient` 实际使用了 ChromaDB 作为后端（`vector_db.py`），而不是真正的 Milvus。为什么做这种兼容层设计？如果要切换到真正的 Milvus 需要改动哪些地方？**

**Q25: 向量入库时，为什么为每个 chunk 同时存储 `content` 和 `summary` 两个 collection？这两个字段在检索时的作用有什么不同？**

### 3.4 重排序（Rerank）

**Q26: Reranker 是如何实现的？它调用的 API 接口是什么格式？`top_n` 参数设为 `top_k * 2` 的原因是什么？**

> 提示：分析 `rerank.py` 中 `request_rerank` 方法，注意阿里通义文本排序模型的调用格式。

**Q27: 重排序之后如何根据 `min_score` 过滤结果？如果所有文档分数都低于阈值会怎样？这对用户体验有什么影响？**

---

## 四、Tool Calling 与工具系统

### 4.1 工具调用机制

**Q28: 在 OmniAgent 中，LLM 是如何知道有哪些工具可用的？Tool Calling 的完整流程是什么？**

> 提示：`bind_tools` → LLM 返回 `tool_calls` → 解析参数 → 执行工具 → 返回 `ToolMessage` → 继续推理。

**Q29: `ToolCallModel`（`tool_call.py`）是自己实现的 OpenAI 客户端，而 `ModelManager` 使用的是 LangChain 的 `ChatOpenAI`。为什么项目中同时存在两种调用方式？它们的区别是什么？**

**Q30: `ToolCallModel.convert_message_to_dict` 中将 `SystemMessage` 的 role 转换为 `"user"`，这是一个 bug 还是设计意图？如果不转换会怎样？**

**Q31: 工具调用的参数中，LLM 生成的 JSON 如果包含单引号会出什么问题？项目在 prompt 中对此做了什么提示？**

### 4.2 内置工具

**Q32: 项目内置了哪些工具（arxiv、crawl_web、send_email、text2image 等）？它们的实现模式是否统一？如果要新增一个自定义工具，需要遵循什么规范？**

**Q33: `search_available_tools` 工具的设计目的是什么？什么场景下会被触发？它的实现中 `Command(update={"available_tools": found_tools})` 是如何影响 LangGraph 状态的？**

### 4.3 OpenAPI 工具适配

**Q34: `OpenAPIToolAdapter` 如何将一个 OpenAPI/Swagger 文档转换为 LLM 可调用的工具？关键步骤有哪些？**

> 提示：提取 base_url → 遍历 paths → 生成 JSON Schema → 保存执行元数据 → 实际 HTTP 调用。

**Q35: `OpenAPIToolAdapter` 的 `validate_openapi_schema` 做了哪些校验？为什么要求 `operationId` 必须存在且唯一？**

**Q36: 工具执行时，path 参数、query 参数、request body 是如何区分处理的？如果 OpenAPI spec 中定义了 `application/json` 之外的 content type 会怎样？**

---

## 五、MCP 协议集成

### 5.1 MCP 架构

**Q37: 什么是 MCP（Model Context Protocol）？OmniAgent 中 MCP 的集成方式是什么？MCP Agent 与普通 Agent 有什么区别？**

**Q38: `MCPManager` 使用了 `MultiServerMCPClient`，它支持同时连接多个 MCP Server。连接信息是如何传递的？`connection_info` 的格式是什么？**

**Q39: MCP Server 支持 SSE 和 STDIO 两种连接方式（`MCPConfig.type`），这两种方式的区别是什么？分别适用于什么场景？**

### 5.2 MCP Agent 实现

**Q40: `MCPAgent` 的初始化流程是怎样的？它是如何获取 MCP 工具列表并创建 ReAct Agent 的？**

**Q41: `MCPAgent` 作为 `GeneralAgent` 的子工具被调用（`setup_mcp_agent_as_tools`），这形成了一个 Agent → MCP Agent → MCP Tools 的两层嵌套。这种设计有什么好处？有没有性能或上下文长度方面的隐患？**

**Q42: `MCPAgent` 的 middleware `add_tool_call_args` 在每次工具调用前会注入 `mcp_user_config`，这是为了解决什么问题？请举一个实际场景的例子。**

### 5.3 MCP Chat 模式

**Q43: `MCPChatAgent`（`mcp_chat.py`）与 `GeneralAgent` + MCP 的方式有什么区别？它为什么使用 Anthropic 的模型而不是 OpenAI 兼容模型？**

**Q44: `MCPChatAgent` 的 STDIO Server 初始化方式（`enter_mcp_server` 传入 path 和 env）与 SSE 方式有什么不同？STDIO 方式适合什么场景？**

---

## 六、模型管理与多模型调度

### 6.1 ModelManager

**Q45: `ModelManager` 提供了哪些模型获取方法？每个方法返回什么类型的模型？它们在系统中分别扮演什么角色？**

> 方法列表：`get_conversation_model`、`get_tool_invocation_model`、`get_reasoning_model`、`get_embedding_model`、`get_user_model`、`get_qwen_vl_model`。

**Q46: `get_user_model` 方法接受动态的 `model`、`api_key`、`base_url` 参数，而其他方法从 `app_settings` 读取配置。这种设计是为了支持什么功能？有什么安全隐患？**

**Q47: 项目中 `conversation_model` 和 `tool_invocation_model` 使用了不同的配置，为什么工具调用需要单独的模型？对模型的什么能力有特别要求？**

### 6.2 Reasoning Model

**Q48: `ReasoningModel` 和普通的 `ChatOpenAI` 有什么区别？推理模型（如 DeepSeek-R1）的输出格式有什么特殊之处？项目是如何处理的？**

### 6.3 Embedding Model

**Q49: `EmbeddingModel` 封装了什么功能？项目中哪些地方用到了 Embedding？向量维度是多少？**

---

## 七、Skill 技能系统

### 7.1 Skill Agent 设计

**Q50: `SkillAgent` 的核心设计理念是什么？一个 Skill 是如何被加载、解析、并转化为可调用的 Agent 的？**

**Q51: `SkillAgent.load_skill_folder` 使用递归解析 JSON 结构，将文件树转为 `AgentSkillFolder` 和 `AgentSkillFile` 对象。为什么要缓存到 `file_cache` 字典中？**

**Q52: `SkillAgent` 为模型提供了 `get_file_content` 和 `list_skill_files` 两个工具。模型如何利用这两个工具来"按需加载"技能知识？这与一次性把所有文件内容塞入 System Prompt 相比有什么优势？**

### 7.2 Skill 作为工具

**Q53: Skill 被包装成 Tool 后挂载到 `GeneralAgent` 上（`setup_agent_skill_as_tools`），这意味着什么？用户对话时，LLM 如何决定是直接回答还是调用某个 Skill？**

**Q54: Skill Agent 执行完成后，返回的 messages 为什么要过滤掉 `HumanMessage` 和 `SystemMessage`？如果不过滤会怎样？**

---

## 八、记忆系统 (Memory)

### 8.1 记忆架构

**Q55: `AsyncMemory` 类支持哪些操作（add、search、get、update、delete）？它底层使用了什么作为向量存储？**

**Q56: 记忆系统将记忆分为哪几种类型（Semantic、Episodic、Procedural）？当前项目实际使用了哪种？Procedural Memory 的创建流程是什么？**

### 8.2 记忆添加流程

**Q57: `AsyncMemory.add` 方法中，当 `infer=True` 时，记忆添加的完整流程是什么？请描述以下步骤的意图：**

1. 从消息中提取事实（`get_fact_retrieval_messages`）
2. 对每个事实进行向量搜索，找到已有相关记忆
3. 调用 LLM 决定对每条记忆执行 ADD/UPDATE/DELETE/NONE 操作

> 提示：这是 Mem0 的核心算法，理解"记忆去重与更新"的设计。

**Q58: 为什么要用 LLM 来决定记忆的增删改操作，而不是简单地用向量相似度来判断？**

### 8.3 记忆与对话的集成

**Q59: 在 `completion.py` 中，`enable_memory=True` 时记忆如何参与对话？记忆搜索结果是如何注入 System Prompt 的？**

**Q60: 对话结束后，用户输入和助手回复是如何被保存到记忆系统的？`memory_client.add` 的 `run_id` 参数设为 `dialog_id`，这有什么作用？**

---

## 九、流式输出与前后端通信

### 9.1 SSE 流式响应

**Q61: `WatchedStreamingResponse` 继承了 FastAPI 的 `StreamingResponse`，它重写了什么方法？`listen_for_disconnect` 的作用是什么？**

**Q62: SSE 的数据格式是什么？每个事件的 `type` 字段有哪些取值（`response_chunk`、`event`）？前端如何区分文本内容和工具调用事件？**

**Q63: `chat_agent.astream(messages)` 返回的 AsyncGenerator 产出两种类型的字典，请描述它们的结构和用途。**

### 9.2 流式输出的生命周期

**Q64: 一次完整的流式对话从请求到响应，经过了哪些步骤？请按时间顺序列出：**

1. 用户请求 →
2. 获取 Agent 配置 →
3. 初始化 Agent →
4. 构建消息 →
5. 流式生成 →
6. 保存历史 → 返回响应

**Q65: 如果用户在流式输出过程中关闭了浏览器（`http.disconnect`），`WatchedStreamingResponse.callback` 会被触发。`stop_streaming_callback` 的实际作用是什么？当前实现中它只是设置了标志位，有没有真正中断模型调用？**

### 9.3 流式输出的异常处理

**Q66: `GeneralAgent.astream` 的 except 块返回了一条兜底消息："您的问题触及到我的知识盲区"。这种处理方式合理吗？有没有更好的方案？**

---

## 十、安全认证与权限

### 10.1 JWT 认证

**Q67: 项目中 JWT 认证是如何实现的？`get_login_user` 依赖注入做了什么？哪些 API 路径不需要认证？**

> 提示：分析 `whitelist_paths` 配置和 `JWT.py` 工具类。

**Q68: `fastapi_jwt_auth` 目录是项目自己维护的（不是 pip 安装的），为什么要这样做？它相比原版做了什么修改？**

**Q69: `mcp_chat.py` 的 `/mcp_chat` 接口没有使用 `Depends(get_login_user)`，这意味着什么？有什么安全隐患？**

### 10.2 验证码

**Q70: `utils/captcha.py` 是做什么的？验证码在注册/登录流程中的作用是什么？**

---

## 十一、Text2SQL Agent

**Q71: `Text2SQLAgent` 的工作流程是什么？它如何将自然语言转换为 SQL 并执行？**

> 提示：获取 Schema → 生成 SQL → 执行 → 出错则自纠循环 → 总结答案。

**Q72: `_execute_sql` 方法做了安全检查（只允许 SELECT），这种检查够安全吗？SQL 注入攻击的风险如何防范？**

**Q73: `Text2SQLAgent` 使用了 Self-Correction Loop（最多重试 3 次），这个机制是如何工作的？错误信息是如何反馈给 LLM 的？**

**Q74: Schema 缓存（`self.schema_str`）是在 Agent 初始化时获取的。如果数据库结构发生变化，Agent 会感知到吗？如何改进？**

---

## 十二、CodeAct Agent 与沙箱执行

**Q75: `CodeActAgent` 的设计理念是什么？它与 ReAct Agent 有什么根本区别？CodeAct 是如何让 LLM 通过生成代码来调用工具的？**

**Q76: `PyodideSandbox` 的作用是什么？为什么要在沙箱中执行 LLM 生成的代码？`allow_net=True` 意味着什么？**

**Q77: `CodeActAgent` 的 LangGraph 图结构是 `call_model` ↔ `sandbox` 的循环。当模型输出不包含代码块时跳转到 `END`，这个判断逻辑在哪里实现？**

**Q78: `create_default_prompt` 将所有工具的函数签名和文档字符串拼接进 System Prompt，这对 Token 消耗有什么影响？当工具数量很多时如何优化？**

---

## 十三、Plan-Execute Agent

**Q79: `PlanExecuteAgent` 的 Plan-Execute 范式与 ReAct 范式有什么区别？各自适用于什么场景？**

**Q80: `_plan_agent_actions` 使用了 `StructuredResponseAgent` 来获取结构化的 JSON 计划。为什么不用普通的 LLM 调用 + JSON 解析？当 LLM 输出非法 JSON 时的修复流程（`FIX_JSON_PROMPT`）是如何工作的？**

**Q81: `_execute_agent_actions` 按步骤执行计划，每个步骤可能包含并行工具调用。它是如何区分串行和并行的？**

**Q82: `PlanToolFlow` 的数据结构是什么样的？它的 JSON 结构中 `step_1`、`step_2` 是如何表达工具之间的依赖关系的？**

---

## 十四、OpenAPI 工具适配器

**Q83: `OpenAPIToolAdapter._generate_tools` 如何将 OpenAPI 的 paths 转换为 OpenAI Tool Calling 格式？请举例说明一个 GET 接口和一个 POST 接口的转换结果。**

**Q84: `_clean_schema` 方法过滤了 `allowed_keys` 之外的字段。为什么 OpenAPI Schema 中的某些字段（如 `nullable`、`default`、`example`）需要被移除？**

**Q85: 当用户上传一个自定义的 OpenAPI Schema 时，`validate_openapi_schema` 会做哪些校验？如果校验失败，前端应该如何提示用户？**

**Q86: `OpenAPIToolAdapter.execute` 方法中，POST 请求的 `json_body` 被设为整个 `kwargs`，这意味着 query 参数和 body 参数没有被区分。这在实际使用中会导致什么问题？**

---

## 十五、部署与运维

### 15.1 Docker Compose

**Q87: `docker-compose.yml` 定义了哪些服务？为什么 MySQL 映射到宿主机的 3307 而不是 3306？**

**Q88: 项目中 Redis 和 MySQL 分别用于什么？请列出所有使用到 Redis 的功能点。**

**Q89: `adminer` 服务的作用是什么？在生产环境中应该保留还是移除？**

### 15.2 数据存储

**Q90: 项目使用了 MySQL（SQLModel/SQLAlchemy）+ Redis + 向量数据库（ChromaDB）+ 对象存储（MiniO）。请说明每种存储适用于什么类型的数据，并给出具体的表名或用途。**

**Q91: `AgentTable` 中 `mcp_ids`、`tool_ids`、`knowledge_ids` 等字段使用 JSON 类型存储（`Column(JSON)`），而不是建立关联表。这种设计的优劣是什么？**

---

## 十六、综合设计题

### 16.1 架构设计

**Q92: 如果你要将 OmniAgent 从单用户扩展为多租户 SaaS 平台，需要做哪些改动？考虑数据隔离、资源配额、计费等维度。**

**Q93: 项目中 `GeneralAgent` 每次请求都会重新初始化（`init_agent`），包括加载 MCP 工具、构建 LangGraph 图。这种设计在高并发下有什么性能瓶颈？如何优化？**

**Q94: 如果要在 OmniAgent 中实现"多 Agent 协作"（多个 Agent 讨论后给出答案），你会如何设计？请描述你的架构方案。**

### 16.2 容错与可观测性

**Q95: 项目中多处使用了 `try/except` 捕获异常后返回兜底消息。这种"静默失败"的策略在生产环境中会带来什么问题？你会如何改进？**

**Q96: `usage_metadata_callback`（`callbacks/usage_metadata.py`）是做什么的？Token 使用量统计对于 AI 应用的成本控制有什么意义？**

**Q97: 项目集成了 Langfuse（`settings.py` 中 `langfuse` 配置），Langfuse 的作用是什么？它与 `usage_stats` 数据看板是什么关系？**

### 16.3 Prompt 工程

**Q98: `DEFAULT_CALL_PROMPT` 是通用 Agent 的系统提示词，它定义了哪些规则？其中"参数类型：Json中不允许出现单引号"这条规则是为了解决什么问题？**

**Q99: `CALL_END_PROMPT` 是 MCP Agent 的系统提示词，它要求 Agent 完成工具调用后返回固定的终止语："工具调用已完成，其他的都不可再返回"。为什么要这样设计？不返回终止语会怎样？**

**Q100: `PLAN_CALL_TOOL_PROMPT` 使用了 Few-shot 示例（4 个 Example），分别演示了串行调用、并行调用、缺失参数、无工具可用四种场景。为什么不在 Prompt 中直接描述规则，而是用示例来引导？**

### 16.4 性能优化

**Q101: `MCPManager.call_mcp_tools` 使用 `asyncio.gather` 并发执行多个 MCP 工具调用。如果其中一个调用超时或失败，`return_exceptions=True` 会怎样处理？这种策略在什么场景下可能不合适？**

**Q102: RAG 检索中，查询重写 + 混合检索 + 重排序的完整链路延迟大概有多少？如果要优化到 500ms 以内，你会从哪些环节入手？**

**Q103: 向量数据库的 `search` 操作每次都需要计算 query 的 embedding，这个计算能否缓存？在什么场景下缓存是有效的？**

### 16.5 扩展与改进

**Q104: 如果你要为 OmniAgent 添加一个"对话评估"功能，自动评分 Agent 的回答质量（准确性、完整性、安全性），你会如何设计？需要用到哪些数据？**

**Q105: 项目中历史消息（`HistoryService`）直接从 MySQL 按 dialog_id 查询，当对话轮次很多时（比如 100 轮），全部加载到上下文会有什么问题？你有什么优化方案？**

**Q106: 如果用户想要 OmniAgent 支持语音输入和输出（类似 ChatGPT 的语音模式），需要改动哪些模块？请给出你的设计方案。**

---

## 附录：面试准备建议

### 高频考点优先级

| 优先级 | 模块 | 核心问题 |
|--------|------|----------|
| ⭐⭐⭐ | Agent 机制 | ReAct、Tool Calling、多 Agent 协作 |
| ⭐⭐⭐ | RAG 系统 | 混合检索、重排序、Query Rewrite |
| ⭐⭐⭐ | 系统架构 | 分层设计、流式输出、模型管理 |
| ⭐⭐ | MCP 协议 | 工具集成、Agent 嵌套 |
| ⭐⭐ | 记忆系统 | 向量存储、记忆去重更新 |
| ⭐ | 安全认证 | JWT、权限控制 |
| ⭐ | 部署运维 | Docker、监控、性能优化 |

### 建议学习方法

1. **先跑通项目**：本地启动，走通一次完整的对话流程
2. **打断点调试**：在 `completion.py` 的 `general_generate` 函数中打断点，观察每一步的数据流
3. **画架构图**：手绘系统架构图和数据流图，加深理解
4. **模拟面试**：让朋友或用 AI 对你进行模拟面试，练习表达
5. **关注"为什么"**：不仅要理解代码做了什么，更要理解为什么这样设计