# OmniAgent 大厂面试问题与答案：Agent 开发方向

> 使用方式：这份文档不是让你死记硬背，而是帮你形成“项目表达框架”。面试时先讲业务价值，再讲架构设计，最后落到源码实现、权衡和改进点。

---

## 1. 项目总览类

### 1.1 你这个项目主要做了什么？

**参考回答：**

OmniAgent 是一个基于 FastAPI、Vue3、LangGraph/LangChain 的 AI Agent 能力整合平台。它不是简单调用大模型做聊天，而是把大模型对话、Agent 调度、RAG 知识库、Tool Calling、MCP 服务、Skill 技能、长期记忆、多模型管理和前端可视化管理整合到一个完整系统中。

用户发起请求后，系统会根据当前会话绑定的 Agent 配置，动态加载工具、知识库、MCP 子 Agent、Skill 子 Agent 和模型配置，然后通过 ReAct 循环进行多轮推理和工具调用，最后用 SSE 将模型文本和工具执行过程实时返回给前端。

**回答重点：**

- 不要只说“做了一个聊天机器人”。
- 要强调“Agent 能力调度平台”。
- 要说清楚它整合了哪些 AI 工程能力。

---

### 1.2 它和普通 ChatBot 的区别是什么？

**参考回答：**

普通 ChatBot 的流程通常是：

```text
用户输入 -> 大模型 -> 直接回答
```

OmniAgent 的流程是：

```text
用户输入
  -> Agent 理解任务
  -> 判断是否需要工具、知识库、MCP、Skill、记忆
  -> 多轮推理和执行
  -> 综合结果
  -> 流式返回
```

区别在于，普通 ChatBot 主要解决“回答问题”，而 OmniAgent 解决的是“理解任务并调度能力完成任务”。它可以查知识库、调用 API、调用 MCP 外部服务、调用 Skill 子 Agent，并把执行过程展示给用户。

**追问点：**

如果面试官问“这不就是 Function Calling 吗？”你要回答：Function Calling 是能力之一，Agent 的关键在于多轮 ReAct 循环，模型可以根据工具返回结果继续思考和执行，而不是一次工具调用就结束。

---

### 1.3 这个项目的核心设计思想是什么？

**参考回答：**

我认为核心设计思想有三个：

第一是“一切皆 Tool”。普通工具、OpenAPI 工具、知识库检索、MCP Agent、Skill Agent 最后都会被统一包装成 LangChain Tool，交给 GeneralAgent 调度。

第二是 ReAct 循环。Agent 不是一次模型调用，而是“思考 -> 行动 -> 观察 -> 再思考”的多轮过程，所以可以处理复杂的多步骤任务。

第三是分层解耦。前端、API、Agent 调度、能力层、模型层、数据层职责分开，后续替换模型、新增工具、升级 RAG 都不会大面积影响其他模块。

---

## 2. 架构设计类

### 2.1 请你画一下项目整体架构。

**参考回答：**

可以分成六层：

```text
用户层：Vue3 前端，负责聊天、Agent 管理、知识库管理、工具管理
API 层：FastAPI，负责鉴权、路由、上下文组装、SSE 流式响应
Agent 层：GeneralAgent / MCPAgent / SkillAgent，负责推理和调度
能力层：Tools / RAG / MCP / Skill / Memory
模型层：对话模型、工具调用模型、推理模型、Embedding、Rerank
数据层：MySQL、Redis、Chroma、Milvus、Elasticsearch、MinIO
```

核心请求链路是：

```text
前端 sendMessage
  -> /api/v1/completion
  -> DialogService 获取 Agent 配置
  -> GeneralAgent 初始化
  -> create_agent 创建 ReAct Agent
  -> astream 流式执行
  -> SSE 返回前端
  -> 保存历史和记忆
```

---

### 2.2 为什么要分层？不分层会有什么问题？

**参考回答：**

这个项目涉及的能力很多：模型调用、工具调用、知识库、MCP、记忆、数据库、前端展示。如果不分层，API 层会堆很多业务逻辑，比如直接写模型调用、工具执行、知识检索，后期会很难维护。

分层后，每层只关心自己的职责：

- API 层只关心请求和响应。
- Agent 层只关心调度。
- 能力层只关心具体能力实现。
- 模型层统一创建模型。
- 数据层负责持久化。

这样新增一种工具或替换一个模型，不需要改动整个请求链路。

---

### 2.3 你觉得这个项目最有工程价值的点是什么？

**参考回答：**

最有工程价值的是它把很多 AI 应用开发中的“单点能力”串成了一个完整闭环。

很多 Demo 只展示大模型调用，或者只展示 RAG。但真实业务里需要用户系统、会话管理、流式响应、工具执行、知识库管理、模型管理、权限、文件存储、调用统计等。这个项目把这些都整合起来，并且通过 Agent 统一调度，比较接近真实 AI 应用系统。

---

## 3. 对话链路类

### 3.1 用户发起一次对话，后端完整流程是什么？

**参考回答：**

核心入口是 `api/v1/completion.py`。

流程如下：

```text
1. 前端通过 fetchEventSource 请求 /api/v1/completion
2. 后端通过 JWT 获取当前登录用户
3. 根据 dialog_id 查询当前会话绑定的 Agent 配置
4. 用 AgentConfig 创建 GeneralAgent
5. 初始化 GeneralAgent，加载模型、工具、MCP、Skill、知识库工具
6. 根据是否开启记忆，加载 Memory 或数据库历史记录
7. 构建 SystemMessage 和 HumanMessage
8. 调用 chat_agent.astream(messages)
9. 将模型 chunk 和工具事件包装成 SSE 返回
10. finally 中保存 assistant 回复
11. 如果开启记忆，把本轮对话写入 Memory
```

**源码对应：**

- `src/backend/agentchat/api/v1/completion.py`
- `src/backend/agentchat/core/agents/general_agent.py`
- `src/frontend/src/apis/chat.ts`

---

### 3.2 为什么要先保存用户消息，再流式返回 AI 回复？

**参考回答：**

这样可以保证会话记录完整。用户消息是请求开始时就确定的，所以可以先保存。AI 回复是流式生成的，只有流结束或者异常进入 finally 后，才能拿到累积的完整回复，再保存 assistant 消息。

同时，流式过程中可能断开连接，所以在 finally 中保存可以尽量保证即使异常中断，也能记录已经生成的内容。

---

### 3.3 如果用户中途停止生成，后端怎么处理？

**参考回答：**

项目里自定义了 `WatchedStreamingResponse`，重写了 `listen_for_disconnect`。当客户端断开连接时，会触发 callback，也就是 `chat_agent.stop_streaming_callback`。

这个设计的目的是检测 HTTP 断开，停止后续生成，避免继续消耗模型 Token。

不过从代码看，`stop_streaming` 标志位目前设置了，但在 `astream` 主循环里没有明显用它主动中断模型流，所以这里还可以进一步完善：在流式循环里检查 `self.stop_streaming`，如果为 true 就 break，或者向底层任务传递取消信号。

**这个回答很加分：**

既说明你看懂了设计，也能指出当前实现还有优化空间。

---

## 4. Agent 核心类

### 4.1 GeneralAgent 的职责是什么？

**参考回答：**

GeneralAgent 是系统的主 Agent，也是调度中心。它负责根据会话绑定的配置加载各种能力，然后创建 ReAct Agent。

它主要做这些事情：

```text
1. 加载普通工具
2. 加载用户自定义 OpenAPI 工具
3. 加载 MCP 子 Agent，并包装成 Tool
4. 加载 Skill 子 Agent，并包装成 Tool
5. 如果绑定知识库，则创建知识库检索 Tool
6. 加载对话模型和工具调用模型
7. 加载中间件
8. 创建 LangGraph/LangChain ReAct Agent
9. 对外提供 astream 流式执行入口
```

---

### 4.2 为什么说“一切皆 Tool”？

**参考回答：**

在 GeneralAgent 里，不同类型能力最后都会变成统一的 Tool：

- 内置工具：从 `AgentToolsWithName` 获取。
- 用户自定义工具：通过 OpenAPI schema 转成 StructuredTool。
- MCP：先创建 MCPAgent，再把 MCPAgent 包装成 Tool。
- Skill：先创建 SkillAgent，再把 SkillAgent 包装成 Tool。
- 知识库：把 `RagHandler.retrieve_ranked_documents` 包装成 Tool。

这样主 Agent 只需要面对一组工具列表，不需要关心工具背后是函数、API、知识库还是另一个 Agent。

本质上这是适配器模式，把不同能力适配成统一调用接口。

---

### 4.3 这样设计有什么好处？

**参考回答：**

有三个好处：

第一，扩展性好。新增一种能力，只要包装成 Tool，就可以接入主 Agent。

第二，调度逻辑统一。主 Agent 不需要为 RAG、MCP、Skill 分别写一套调度逻辑。

第三，模型更容易使用。模型只需要根据工具名、描述和参数 schema 判断是否调用。

---

### 4.4 这样设计有什么风险？

**参考回答：**

风险主要有几个：

第一，工具太多会占用上下文，影响模型选择工具的准确性。

第二，工具描述写得不好，模型可能误调用或者不会调用。

第三，工具之间可能存在能力重叠，导致选择不稳定。

第四，工具返回结果不可控，如果直接进入上下文，可能造成提示词污染或注入风险。

项目里已经考虑了工具过多的问题，比如定义了 `MAX_TOOLS_SIZE` 和搜索工具的思路，也创建了 `LLMToolSelectorMiddleware`，但当前代码里工具选择中间件还没有真正加入返回的 middleware 列表，这是一个可优化点。

---

## 5. ReAct 与 Tool Calling

### 5.1 什么是 ReAct？

**参考回答：**

ReAct 是 Reasoning and Acting 的缩写。它让模型在执行任务时交替进行推理和行动：

```text
Reason：思考下一步
Act：调用工具
Observe：观察工具结果
Reason：基于结果继续思考
...
Final：给出最终答案
```

相比一次性 Function Calling，ReAct 更适合多步骤任务，因为它可以根据工具结果继续决策。

---

### 5.2 ReAct 和普通 Function Calling 的区别是什么？

**参考回答：**

普通 Function Calling 更像：

```text
模型判断需要工具 -> 调用一次工具 -> 返回结果
```

ReAct 更像：

```text
模型思考 -> 调工具 -> 看结果 -> 再思考 -> 可能继续调工具 -> 最终回答
```

区别在于 ReAct 是一个循环，可以处理需要多个工具、多步依赖和中间反馈的任务。

---

### 5.3 什么时候不适合用 Agent？

**参考回答：**

不是所有任务都适合 Agent。

如果任务很简单，比如文本摘要、分类、改写、固定格式抽取，直接调用模型或固定工作流更稳定。

Agent 适合：

- 工具选择不固定
- 任务步骤不固定
- 需要根据中间结果继续决策
- 需要组合多种能力

不适合：

- 强确定性流程
- 低延迟场景
- 对输出稳定性要求极高的简单任务
- 工具调用成本很高但收益不明显的任务

---

### 5.4 如何限制 Agent 乱调用工具？

**参考回答：**

可以从几层限制：

第一，工具层：工具描述要清晰，参数 schema 要严格，危险操作要加权限或确认。

第二，选择层：不要把所有工具一次性暴露给模型，可以先做工具检索或工具选择，只给相关工具。

第三，中间件层：限制最大工具调用次数、限制可用工具集合、拦截高风险工具。

第四，执行层：工具执行前做参数校验，执行后对返回内容做清洗。

第五，观测层：记录工具调用日志，便于排查和优化。

---

## 6. Middleware 类

### 6.1 项目里的 Agent Middleware 做了什么？

**参考回答：**

`EmitEventAgentMiddleware` 主要有三个钩子：

`aafter_model`：模型调用后检查是否还有 tool_calls。如果有工具调用就继续循环，否则跳到结束。

`awrap_model_call`：模型调用前可以动态调整本轮可见工具。

`awrap_tool_call`：包装工具调用过程，在工具开始、结束、失败时向前端发送事件。

所以它既控制 Agent 流程，又提升可观测性。

---

### 6.2 为什么 Agent 需要可观测性？

**参考回答：**

Agent 和普通接口不同，它中间会进行多轮模型调用和工具调用。如果没有可观测性，用户只看到最后答案，不知道系统卡在哪里，也不知道是否调用了正确工具。

可观测性可以帮助：

- 前端展示执行进度
- 用户理解 Agent 正在做什么
- 开发者调试工具调用问题
- 后续统计工具成功率和耗时

项目里通过 SSE 把工具 START / END / ERROR 实时返回给前端，就是可观测性设计。

---

### 6.3 你会如何进一步增强可观测性？

**参考回答：**

可以增加：

- 每次模型调用的耗时
- 每个工具调用的耗时
- tool input 和 output 的脱敏日志
- trace_id 贯穿一次请求
- Token 使用统计
- Agent 每轮决策记录
- 工具失败原因分类
- Langfuse 或 OpenTelemetry 接入

项目里已经有 TraceIDMiddleware 和 usage metadata callback，可以在这个基础上继续完善。

---

## 7. RAG 类

### 7.1 项目里的 RAG 是怎么做的？

**参考回答：**

RAG 分成入库和查询两条链路。

入库时：

```text
上传文件
  -> 保存文件记录
  -> 按文件类型解析
  -> 切分 chunk
  -> 可选生成摘要
  -> 写入 Milvus 向量库
  -> 如果开启 ES，也写入 Elasticsearch
```

查询时：

```text
用户问题
  -> Query Rewrite
  -> Milvus 语义检索
  -> 可选 ES 关键词检索
  -> 合并去重
  -> Rerank 重排
  -> top_k 和 min_score 过滤
  -> 拼接结果返回给 Agent
```

核心文件是 `services/rag/handler.py`。

---

### 7.2 为什么要 Query Rewrite？

**参考回答：**

用户的问题经常不适合作为检索词。比如用户说“这个怎么用”，如果没有上下文，检索效果会很差。

Query Rewrite 的作用是用 LLM 把用户问题改写成更适合检索的表达，或者生成多个检索 query，提高召回率。

尤其在多轮对话中，用户可能使用代词、省略表达，重写可以补全语义。

---

### 7.3 为什么要混合检索？

**参考回答：**

向量检索擅长语义相似，但可能漏掉精确关键词，比如型号、函数名、错误码。

关键词检索擅长精确匹配，但不理解语义。

混合检索把 Milvus 的语义检索和 Elasticsearch 的关键词检索结合起来，既能找语义相关内容，又不容易漏掉关键术语。

---

### 7.4 为什么还要 Rerank？

**参考回答：**

第一阶段检索通常追求召回，可能返回一些相关性一般的片段。Rerank 是第二阶段精排，用更强的模型判断 query 和文档片段的相关性，重新排序并过滤低质量结果。

这样可以减少无关上下文进入 Prompt，提高回答质量，也减少 Token 浪费。

---

### 7.5 RAG 中 chunk 太大或太小分别有什么问题？

**参考回答：**

chunk 太大：

- 检索粒度粗
- 容易带入无关内容
- Token 成本高
- Rerank 效果可能下降

chunk 太小：

- 语义不完整
- 缺少上下文
- 模型回答时容易断章取义

比较好的做法是根据文档类型做结构化切分，比如 Markdown 按标题，PDF 按段落或版面，必要时增加 overlap 保留上下文。

---

### 7.6 如果 RAG 回答不准确，你会怎么排查？

**参考回答：**

我会按链路排查：

第一，看文档解析是否正确，chunk 是否乱码或丢内容。

第二，看 embedding 是否正常，向量库是否写入成功。

第三，看 query rewrite 是否把问题改偏。

第四，看召回结果是否相关，分别看 Milvus 和 ES 结果。

第五，看 rerank 是否把正确结果排到后面。

第六，看 Prompt 是否正确注入上下文。

第七，看模型是否没有遵循上下文，出现幻觉。

除了单次排查，我还会做标准问题集回归。我用 Multi-CPR 对电商、医疗、视频三个领域各抽 50 条 dev query 做过检索评测，对比了纯向量、混合检索、扩大 top_k、query rewrite、rerank 和查询路由。结果显示，`hybrid_top10_no_rewrite_no_rerank` 更适合作为默认在线策略：医疗域 HitRate 从 0.88 提升到 0.92，视频域达到 0.98，延迟仍在 200ms 左右；`rewrite + rerank` 在视频域可以达到 1.00，但平均延迟超过 16 秒，所以更适合作为低置信召回或高风险场景的兜底策略。

---

## 8. MCP 类

### 8.1 MCP 在这个项目里解决什么问题？

**参考回答：**

MCP 解决的是 Agent 外部能力扩展问题。通过 MCP，模型可以调用文件系统、飞书、日历、搜索、数据库等外部服务，而不是所有能力都写死在项目里。

项目中 MCP Server 会被 MCPManager 加载成工具，再由 MCPAgent 创建独立 Agent，最后 MCPAgent 又被 GeneralAgent 包装成 Tool。

---

### 8.2 为什么 MCPAgent 要作为子 Agent，而不是直接把 MCP 工具交给 GeneralAgent？

**参考回答：**

直接把 MCP 工具交给 GeneralAgent 当然可以，但工具多了会让主 Agent 上下文膨胀，而且主 Agent 需要理解太多细节。

包装成 MCPAgent 的好处是：

- 每个 MCPAgent 管理自己的一组 MCP 工具。
- MCPAgent 可以自己进行 ReAct 多轮调用。
- 主 Agent 只需要把任务交给这个子 Agent。
- 降低主 Agent 的工具数量和认知负担。

比如飞书 MCP 可能包含查用户、发消息、建文档、建日程等多个工具。主 Agent 不需要每个都知道，只需要调用“飞书 MCP Agent”。

---

### 8.3 MCP 调用中的用户鉴权怎么处理？

**参考回答：**

项目里在 MCPAgent 的工具调用 middleware 中，会根据 user_id 和 mcp_server_id 查询用户级配置：

```text
MCPUserConfigService.get_mcp_user_config(user_id, mcp_server_id)
```

然后把这些配置注入到工具调用参数中。这适合处理飞书、邮箱等需要用户个人 token 或配置的 MCP 服务。

---

## 9. Skill 类

### 9.1 Skill 和 Tool 有什么区别？

**参考回答：**

Tool 更像一个具体函数或 API，输入参数，返回结果。

Skill 更像一套“任务处理规范 + 参考资料 + 小 Agent”。它通常有 `SKILL.md`，里面定义了该技能的使用规则、流程和注意事项。SkillAgent 可以读取 Skill 文件夹里的文件，然后按文档指导完成任务。

所以 Tool 偏执行，Skill 偏领域能力封装。

---

### 9.2 SkillAgent 是怎么工作的？

**参考回答：**

SkillAgent 初始化时会：

```text
1. 加载 Skill 文件夹结构
2. 找到 SKILL.md
3. 构建系统提示词
4. 提供 get_file_content 和 list_skill_files 工具
5. 创建独立 ReAct Agent
```

GeneralAgent 会把 SkillAgent 包装成 Tool，当主 Agent 判断需要这个技能时，就把用户任务交给 SkillAgent 处理。

---

### 9.3 什么场景适合做成 Skill？

**参考回答：**

适合 Skill 的场景包括：

- 有固定操作流程的任务
- 有专门领域文档的任务
- 需要模型遵循某种规范的任务
- 业务规则经常变，但不希望频繁改代码

比如简历优化、报告生成、代码审查规范、客服话术规范，都可以做成 Skill。

---

## 10. Memory 类

### 10.1 Memory 和聊天历史有什么区别？

**参考回答：**

聊天历史是完整对话记录，主要用于会话展示和短期上下文。

Memory 是长期语义记忆。它不会简单保存每句话，而是用 LLM 从对话里抽取关键事实，比如用户偏好、项目背景、长期目标，然后向量化存储。下一次对话时，根据当前问题语义检索相关记忆，再注入 Prompt。

---

### 10.2 Memory 写入流程是什么？

**参考回答：**

流程是：

```text
1. 对话结束后，把 user 和 assistant 消息传入 memory_client.add
2. LLM 从对话中抽取 facts
3. 对每个 fact 做 embedding
4. 检索旧记忆
5. LLM 判断是 ADD / UPDATE / DELETE / NONE
6. 对新增或更新内容写入 Chroma
7. 记录 memory_history
```

---

### 10.3 为什么不直接把所有历史对话塞进上下文？

**参考回答：**

因为历史对话会越来越长，Token 成本高，而且噪声很大。很多历史内容和当前问题无关，直接塞进去会影响模型注意力。

Memory 的思路是提炼关键事实，并按语义相关性召回，这样上下文更短、更精准。

---

### 10.4 Memory 可能有什么风险？

**参考回答：**

主要风险有：

- 抽取事实错误，导致记错用户信息。
- 旧记忆更新策略不准。
- 隐私问题，敏感信息不应该长期保存。
- 召回错误记忆，影响回答。
- 不同用户或不同会话隔离不严格，会造成数据串扰。

解决方式包括：加用户级过滤、敏感信息脱敏、记忆可查看可删除、提高抽取和更新 Prompt 的稳定性、增加记忆置信度。

---

## 11. 多模型与成本控制

### 11.1 为什么项目要配置多个模型？

**参考回答：**

因为不同任务对模型能力要求不同。

比如：

- 对话生成需要表达能力强的模型。
- 工具选择需要 function calling 能力好的模型。
- 深度推理可以用 reasoning model。
- RAG 入库和检索需要 embedding model。
- 检索精排需要 rerank model。
- 图片理解需要 VL model。

拆分模型可以在效果和成本之间做平衡，不必所有任务都用最贵的大模型。

---

### 11.2 如何降低 Agent 系统的 Token 成本？

**参考回答：**

可以从几个方向优化：

- 减少暴露给模型的工具数量。
- 做工具检索或工具选择。
- 历史对话做摘要或使用 Memory 语义召回。
- RAG 只注入 top_k 的高质量上下文。
- 工具返回内容做摘要和截断。
- 简单任务走小模型。
- 缓存稳定结果，比如工具 schema、知识库摘要。

---

## 12. 流式输出与前端

### 12.1 为什么要用 SSE？

**参考回答：**

大模型生成是逐 token 或逐 chunk 的，如果等完整回答生成完再返回，用户等待时间会很长。SSE 可以让后端持续推送文本片段，前端实时展示，用户体验更好。

项目里不仅用 SSE 返回文本，还返回工具执行事件，所以用户可以看到 Agent 正在调用什么能力。

---

### 12.2 SSE 和 WebSocket 怎么选？

**参考回答：**

SSE 适合服务端单向推送，比如模型流式输出；实现简单，基于 HTTP，浏览器支持好。

WebSocket 适合双向实时通信，比如多人协作、实时控制、低延迟交互。

这个项目主要是用户发起请求后，后端持续返回模型结果和事件，SSE 就足够了。

---

### 12.3 前端如何区分文本和工具事件？

**参考回答：**

后端返回的数据里有 `type` 字段。

如果是：

```text
response_chunk
```

前端就把 `data.chunk` 追加到当前 AI 消息。

如果是：

```text
event
```

前端就根据 `status`、`title`、`message` 更新工具执行状态，比如 START、END、ERROR。

对应前端文件是 `chatPage.vue`。

---

## 13. 工具系统类

### 13.1 内置工具和用户自定义工具怎么接入？

**参考回答：**

内置工具通过 `AgentToolsWithName` 按名称获取，比如天气、搜索、邮件、文件转换等。

用户自定义工具通过 OpenAPI schema 接入。系统用 `OpenAPIToolAdapter` 解析 OpenAPI 文档，把每个接口转换成 StructuredTool，模型就可以按 schema 调用。

---

### 13.2 OpenAPI 工具接入有什么难点？

**参考回答：**

难点包括：

- OpenAPI schema 质量不稳定。
- 参数结构可能复杂。
- 鉴权方式不同，比如 API Key、Bearer Token、Header。
- 接口错误返回需要统一处理。
- 工具描述会影响模型是否正确调用。
- 外部 API 不稳定，需要超时和重试。

---

### 13.3 工具调用失败怎么办？

**参考回答：**

项目里 middleware 会捕获工具调用异常，并返回 ToolMessage，同时向前端发送 ERROR 事件。

更完善的做法是：

- 区分参数错误、网络错误、权限错误、业务错误。
- 对可重试错误做重试。
- 对不可重试错误返回可理解的错误信息。
- 让 Agent 基于错误信息决定是否换工具或向用户澄清。

---

## 14. 安全与权限

### 14.1 这个项目有哪些权限控制？

**参考回答：**

主要有：

- JWT 登录鉴权。
- 路由白名单。
- 用户级资源权限校验，比如知识库文件权限。
- MCP 用户配置按 user_id 隔离。
- 前端路由守卫检查 token。

---

### 14.2 Agent 系统有哪些安全风险？

**参考回答：**

Agent 系统的风险包括：

- Prompt Injection：用户或文档诱导模型泄露信息或调用危险工具。
- Tool Injection：工具返回恶意内容影响模型后续决策。
- 权限越界：调用不属于当前用户的知识库或 MCP 配置。
- 敏感信息泄露：工具参数、API Key、记忆内容泄露。
- 高风险工具误调用：比如发邮件、删除文件、转账等。

应对方式：

- 工具权限控制。
- 高风险操作二次确认。
- 工具返回内容清洗。
- 用户隔离和资源鉴权。
- 日志脱敏。
- Prompt 中明确不执行越权操作。

---

## 15. 稳定性与性能

### 15.1 Agent 系统性能瓶颈在哪里？

**参考回答：**

主要瓶颈包括：

- 多轮模型调用导致延迟高。
- RAG 检索和 rerank 耗时。
- 工具调用依赖外部 API，可能不稳定。
- 文件解析和入库耗时。
- 工具数量多导致上下文变长。
- 流式连接多时后端并发压力大。

---

### 15.2 如何优化首 token 延迟？

**参考回答：**

可以：

- Agent 初始化中可缓存的部分提前缓存。
- 工具 schema 缓存。
- 会话历史和 Agent 配置减少数据库查询。
- RAG 或工具调用前先流式输出状态事件。
- 简单问题绕过 Agent 工具链，直接模型回答。
- 使用更快的模型处理首轮意图判断。

---

### 15.3 文件入库耗时很长怎么优化？

**参考回答：**

可以把入库改成异步任务：

```text
上传文件 -> 创建记录，状态为 processing -> 后台任务解析和入库 -> 前端轮询状态
```

同时可以：

- chunk 摘要并发生成。
- 文档解析任务队列化。
- 大文件分批写入向量库。
- 失败 chunk 可重试。
- 解析状态细分，比如 parsing、embedding、indexing、success。

---

## 16. 测试与评估

### 16.1 Agent 项目怎么测试？

**参考回答：**

Agent 测试不能只测接口返回 200，还要测行为。

可以分层测试：

- 单元测试：工具函数、RAG parser、DAO。
- 集成测试：completion 接口、知识库入库和检索。
- Agent 行为测试：给定问题，是否选择正确工具。
- 回归测试：固定问题集，比较答案质量。
- 安全测试：Prompt Injection、越权调用。

---

### 16.2 RAG 效果怎么评估？

**参考回答：**

可以从检索和生成两层评估。

检索层：

- Recall@K
- MRR
- NDCG
- 命中文档比例

生成层：

- Faithfulness，回答是否忠实于上下文。
- Answer Relevance，回答是否相关。
- Context Precision，上下文是否精确。
- 人工评测。

实际工程中可以维护一组标准问题和标准引用文档，持续回归。

在这个项目里，我用 Multi-CPR 做过一轮检索层回归，覆盖电商、医疗、视频三个领域。评测发现 hybrid top10 的性价比最高，能在低延迟下提升医疗和视频场景召回；rewrite + rerank 召回上限更高，但延迟过大，不适合默认全量开启。这个结论可以反过来指导线上配置：默认走混合 Top10，只有低置信或高风险问题再触发 rewrite/rerank。

---

### 16.3 工具调用效果怎么评估？

**参考回答：**

可以看：

- 工具选择准确率。
- 参数生成正确率。
- 工具调用成功率。
- 工具调用平均耗时。
- 不必要调用率。
- 调用失败后恢复率。

这些指标可以通过 middleware 记录。

---

## 17. 项目改进类

### 17.1 如果让你继续优化这个项目，你会做什么？

**参考回答：**

我会优先做几件事：

第一，完善工具选择机制。目前代码中创建了 `LLMToolSelectorMiddleware`，但没有真正加入 middleware 列表，可以启用它，或者做基于 embedding 的工具检索，减少工具上下文。

第二，增强 Agent 可观测性。记录每轮模型调用、工具调用、耗时、Token、错误原因，并接入 Langfuse 或 OpenTelemetry。

第三，完善 RAG 评测。建立标准问题集，评估召回、重排和最终答案质量。

第四，增强安全控制。对高风险工具加二次确认，对工具返回内容做清洗，对用户资源做更细粒度权限控制。

第五，把知识库入库做成异步任务队列，提升大文件处理体验。

---

### 17.2 你觉得当前代码里有什么明显问题？

**参考回答：**

我看到几个可以优化的点：

第一，`GeneralAgent.setup_agent_middleware` 创建了工具选择 middleware，但返回时只返回了 `emit_event_middleware`，工具选择没有生效。

第二，`stop_streaming_callback` 设置了停止标志，但 `astream` 中没有明显检查这个标志主动中断，停止生成可以进一步完善。

第三，部分配置里包含示例密钥字段，生产环境应该改成环境变量注入。

第四，README 和部分文档有编码错位，应该统一 UTF-8。

第五，一些异常被统一兜底成“知识盲区”，生产环境最好区分模型错误、工具错误、权限错误和检索错误。

---

### 17.3 如果工具很多，你怎么让模型准确选择？

**参考回答：**

可以做多级工具路由：

```text
用户问题
  -> 工具检索或工具分类
  -> 选出 top_n 候选工具
  -> 只把候选工具暴露给 Agent
  -> Agent 再做 ReAct 调用
```

工具检索可以基于：

- 工具 name 和 description 的 embedding
- 关键词匹配
- LLM 工具选择
- 历史调用统计

另外工具描述要规范，参数 schema 要严格，能力相似的工具要合并或加清晰边界。

---

## 18. 高阶 Agent 开发问题

### 18.1 Agent 和 Workflow 的区别是什么？

**参考回答：**

Workflow 是预定义流程，步骤固定，稳定性强，适合确定性任务。

Agent 是动态决策流程，步骤不固定，由模型根据上下文决定下一步，适合开放任务和复杂任务。

对比：

| 维度 | Workflow | Agent |
|---|---|---|
| 流程 | 固定 | 动态 |
| 稳定性 | 高 | 相对低 |
| 灵活性 | 中低 | 高 |
| 可控性 | 强 | 需要额外约束 |
| 适用场景 | 审批、ETL、固定流程 | 多工具、多步骤、开放任务 |

实际系统里通常会混合使用：能 workflow 的地方不要 Agent，只有不确定路径才交给 Agent。

---

### 18.2 Multi-Agent 是不是 Agent 越多越好？

**参考回答：**

不是。Agent 越多，协调成本越高，延迟和不可控性也会上升。

Multi-Agent 适合在职责明确、上下文边界清晰的情况下使用，比如：

- MCPAgent 管理一类外部服务工具。
- SkillAgent 处理一个特定领域任务。
- GeneralAgent 只做总调度。

如果多个 Agent 职责重叠，反而会导致重复推理、互相传递冗余信息、结果不稳定。

---

### 18.3 如何设计一个可靠的 Agent？

**参考回答：**

可靠 Agent 需要从五个方面设计：

第一，清晰的任务边界。Agent 应该知道自己能做什么，不能做什么。

第二，受控的工具集合。只给它必要工具，并限制高风险操作。

第三，结构化输入输出。工具参数和返回尽量结构化。

第四，执行过程可观测。记录每轮模型调用和工具调用。

第五，失败可恢复。工具失败后能重试、换工具或向用户澄清。

---

### 18.4 Agent 为什么容易不稳定？

**参考回答：**

因为 Agent 的核心决策由大模型完成，而模型输出具有概率性。再加上工具返回结果、上下文内容、历史消息都会影响下一步决策，所以同样问题可能出现不同执行路径。

解决方式：

- 降低 temperature。
- 缩小工具集合。
- 强化 system prompt。
- 使用结构化输出。
- 设置最大调用步数。
- 对关键路径使用 workflow。
- 做离线评测和线上监控。

---

## 19. 场景题

### 19.1 用户问“帮我查一下项目文档里 RAG 怎么实现的”，系统如何执行？

**参考回答：**

如果当前 Agent 绑定了项目知识库，GeneralAgent 会有一个 `retrival_knowledge` 工具。

模型判断这个问题需要查知识库，于是调用知识库工具：

```text
query -> query rewrite -> Milvus/ES 检索 -> rerank -> 返回相关片段
```

Agent 拿到片段后，再基于检索内容组织答案，通过 SSE 流式返回给前端。

前端会同时显示工具调用事件，比如“执行工具：检索知识库”。

---

### 19.2 用户让 Agent 发一封邮件，如何防止误发？

**参考回答：**

发邮件属于高风险工具，不能让模型直接执行最终发送。

可以设计成两阶段：

```text
第一阶段：Agent 生成邮件草稿
第二阶段：用户确认后才调用 send_email 工具
```

同时要校验收件人、标题、正文，限制附件和敏感内容，记录操作日志。

---

### 19.3 如果知识库没有答案，Agent 应该怎么办？

**参考回答：**

RAG 工具如果返回 `No relevant documents found.`，Agent 应该明确告诉用户知识库中没有找到相关内容，而不是编造。

更好的做法是：

- 说明没有找到依据。
- 询问用户是否扩大范围。
- 如果允许联网搜索，再调用搜索工具。
- 如果不允许，就基于通用知识回答并标注不来自知识库。

---

### 19.4 如果模型调用了错误工具，你怎么优化？

**参考回答：**

我会先看工具调用日志，判断错误原因：

- 工具描述不清楚。
- 工具太多。
- 用户意图模糊。
- 工具参数 schema 不合理。
- Prompt 没有限制工具使用场景。

优化方式：

- 改工具 name 和 description。
- 做工具检索，只暴露相关工具。
- 给工具加 few-shot 示例。
- 对相似工具合并或明确边界。
- 增加用户澄清步骤。

---

## 20. 最容易被深挖的源码点

面试前建议重点准备这些文件：

```text
src/backend/agentchat/api/v1/completion.py
src/backend/agentchat/core/agents/general_agent.py
src/backend/agentchat/core/agents/mcp_agent.py
src/backend/agentchat/core/agents/skill_agent.py
src/backend/agentchat/services/rag/handler.py
src/backend/agentchat/services/rag/parser.py
src/backend/agentchat/services/memory/client.py
src/backend/agentchat/core/models/manager.py
src/frontend/src/apis/chat.ts
src/frontend/src/pages/conversation/chatPage/chatPage.vue
```

你至少要能讲清楚：

```text
1. /completion 是怎么处理请求的
2. GeneralAgent 初始化加载了什么
3. 为什么 MCPAgent 和 SkillAgent 都被包装成 Tool
4. RAG 的入库和检索流程
5. Memory 和 History 的区别
6. SSE 怎么把文本和事件传给前端
7. 当前项目有什么可以优化的点
```

---

## 21. 一分钟项目介绍

面试刚开始可以这样说：

> 我做的 OmniAgent 是一个 AI Agent 能力整合平台，后端用 FastAPI，前端用 Vue3，Agent 部分基于 LangGraph/LangChain。它不是简单的大模型聊天，而是支持 Agent 根据用户任务动态调度工具、知识库、MCP 服务和 Skill 子 Agent。用户发起对话后，后端会根据会话绑定的 Agent 配置加载模型、工具、知识库和子 Agent，通过 ReAct 循环完成多轮推理和工具调用，并用 SSE 把模型回答和工具执行过程实时返回给前端。项目里还实现了 RAG 知识库、长期记忆、多模型管理、用户自定义工具和 MCP 接入，整体更接近一个完整的 AI 应用工程系统。

---

## 22. 三分钟深度介绍

如果面试官让你详细讲，可以这样展开：

> 整个系统分成前端、API、Agent 调度、能力层、模型层和数据层。前端负责聊天页面、Agent 管理、知识库管理和工具管理；API 层用 FastAPI 做 JWT 鉴权、路由分发和 SSE 流式响应；Agent 层的核心是 GeneralAgent，它会根据当前会话配置加载普通工具、OpenAPI 工具、知识库工具、MCP 子 Agent 和 Skill 子 Agent，然后通过 LangGraph 的 create_agent 创建 ReAct Agent。
>
> 项目最核心的设计是“一切皆 Tool”。不管是普通函数、外部 OpenAPI、RAG 检索、MCP 服务，还是 Skill，都被统一包装成 Tool 交给主 Agent 调度。这样新增能力时不需要改主流程，只要新增一个 Tool 或子 Agent。
>
> RAG 方面，文件上传后会按类型解析成 chunk，写入 Milvus，如果开启 ES 也会写关键词索引；查询时先 query rewrite，然后混合检索、去重、rerank，再把高相关片段返回给 Agent。Memory 方面，系统不会简单保存所有聊天，而是用 LLM 抽取关键事实，向量化存入 Chroma，下次对话按语义召回。
>
> 前端通过 fetchEventSource 接收 SSE。后端不仅返回模型文本 chunk，还返回工具执行 START、END、ERROR 事件，所以用户能看到 Agent 正在执行什么。这让 Agent 从黑箱变成相对可观测的过程。

---

## 23. 最后提醒

大厂面试不是只听你说“用了什么技术”，更关注：

```text
你为什么这么设计？
这个设计有什么问题？
你怎么优化？
你能不能讲清楚一条请求链路？
你是否理解 Agent 的不稳定性和工程约束？
```

所以回答时尽量使用这个结构：

```text
背景问题 -> 我的方案 -> 源码落点 -> 优点 -> 风险 -> 优化方向
```

能这样回答，面试官会觉得你不是只跑过项目，而是真的理解 Agent 工程开发。
