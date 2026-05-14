# OmniAgent 项目深度讲解

> **目标**：读完这份文档，你可以向别人讲清楚 OmniAgent 是怎么工作的，理解它和普通 ChatBot 的区别，并掌握核心设计思想。

---

## 一、OmniAgent 是什么？

**一句话**：OmniAgent 不是一个聊天机器人，而是一个 **AI 能力的整合与调度平台**。

### 类比理解

想象一家公司：

| 角色 | 对应 OmniAgent |
|------|---------------|
| **前台** | Web 前端（Vue3 界面） |
| **客服经理** | GeneralAgent（主 Agent） |
| **专业技术团队** | MCP Agent / Skill Agent（子 Agent） |
| **资料室** | RAG 知识库系统 |
| **工具箱** | Tool Calling 机制 |
| **档案室** | Memory 记忆系统 |

普通 ChatBot 只有"前台+一个员工"，OmniAgent 则有完整的组织架构——**前台接单 → 经理分配 → 专家执行 → 资料室辅助 → 结果汇总输出**。

### 和普通 ChatBot 的核心区别

```
普通 ChatBot:  用户 → 大模型 → 回复
OmniAgent:     用户 → Agent调度 → [知识检索/工具调用/子Agent协作] → 大模型 → 回复
```

OmniAgent 多出来的部分，正是它强大的原因：**AI 不只是"回答"，而是"做事"**。

---

## 二、系统整体架构

### 2.1 分层架构图

```
┌─────────────────────────────────────────────────────┐
│                    用户层 (Vue3 + TS)                │
│              实时对话 · Agent配置 · 知识库管理        │
└──────────────────────┬──────────────────────────────┘
                       │ HTTP/SSE
┌──────────────────────▼──────────────────────────────┐
│                 API 层 (FastAPI)                     │
│         对话接口 · 认证鉴权 · 路由分发               │
└──────────────────────┬──────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────┐
│              Agent 决策层 (LangGraph)                │
│                                                      │
│  ┌─────────────┐  ┌───────────┐  ┌───────────────┐  │
│  │GeneralAgent │  │ MCPAgent  │  │  SkillAgent   │  │
│  │  (主Agent)  │  │ (子Agent) │  │  (技能Agent)  │  │
│  └──────┬──────┘  └─────┬─────┘  └──────┬────────┘  │
│         │               │                │           │
│  ┌──────▼───────────────▼────────────────▼────────┐  │
│  │           ReAct 循环 (推理-行动-观察)           │  │
│  │     Model → [Tool Call?] → Execute → Observe   │  │
│  └────────────────────────────────────────────────┘  │
└──────────────────────┬──────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────┐
│                   能力层                             │
│                                                      │
│  ┌──────────┐  ┌──────────┐  ┌──────────────────┐  │
│  │   RAG    │  │  Tools   │  │  MCP (模型上下文  │  │
│  │ 知识检索 │  │ 工具调用 │  │   协议扩展)      │  │
│  └──────────┘  └──────────┘  └──────────────────┘  │
└──────────────────────┬──────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────┐
│                  模型层                              │
│                                                      │
│  ┌────────────┐ ┌──────────────┐ ┌──────────────┐  │
│  │ 对话模型   │ │ 工具调用模型 │ │ 推理模型     │  │
│  │(对话生成)  │ │(意图识别)    │ │(深度思考)    │  │
│  └────────────┘ └──────────────┘ └──────────────┘  │
│  ┌────────────┐                                     │
│  │ Embedding  │  (文本向量化，用于检索)              │
│  └────────────┘                                     │
└──────────────────────┬──────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────┐
│                  数据层                              │
│  ┌──────┐ ┌───────┐ ┌────────┐ ┌──────┐ ┌───────┐ │
│  │MySQL │ │ Redis │ │Milvus  │ │ ES   │ │MinIO │ │
│  │业务DB│ │ 缓存  │ │向量库  │ │全文  │ │对象  │ │
│  └──────┘ └───────┘ └────────┘ └──────┘ └───────┘ │
└─────────────────────────────────────────────────────┘
```

### 2.2 为什么这样分层？

**核心思想：解耦**

- 每一层只做一件事，层与层之间通过清晰的接口交互
- 想换模型？只改模型层
- 想加新工具？只改能力层
- 想换前端？只改用户层

这就像搭积木——每块积木独立，但能组合出各种形态。

---

## 三、核心执行流程（最重要！）

### 3.1 一次对话的完整旅程

```
用户输入问题
    │
    ▼
┌─────────────────────────────────────────────┐
│ ① API层接收请求 (completion.py)             │
│   - JWT认证                                 │
│   - 获取Agent配置（用哪个模型、绑了哪些工具）│
│   - 加载历史对话/记忆                        │
└─────────────────┬───────────────────────────┘
                  │
                  ▼
┌─────────────────────────────────────────────┐
│ ② GeneralAgent 初始化                        │
│   - 加载工具(Tools)                          │
│   - 加载MCP子Agent                           │
│   - 加载Skill子Agent                         │
│   - 加载知识库检索工具                        │
│   - 创建ReAct Agent                          │
└─────────────────┬───────────────────────────┘
                  │
                  ▼
┌─────────────────────────────────────────────┐
│ ③ ReAct 循环开始                             │
│                                              │
│   ┌──→ 思考(Reason) ──→ 大模型推理           │
│   │        │                                 │
│   │   需要调用工具？                          │
│   │    ├── 是 → 行动(Act): 调用工具          │
│   │    │         ├── 普通Tool → 直接执行      │
│   │    │         ├── MCP Agent → 子Agent处理  │
│   │    │         ├── Skill Agent → 技能Agent  │
│   │    │         └── 知识库 → RAG检索          │
│   │    │                                     │
│   │    │    观察(Observe): 获取工具结果       │
│   │    └── 否 → 生成最终回答                 │
│   │                                          │
│   └──────────────────────────────────────────┘
│                                              │
└─────────────────┬───────────────────────────┘
                  │
                  ▼
┌─────────────────────────────────────────────┐
│ ④ 流式输出 (SSE)                            │
│   - 文本片段实时推送                          │
│   - 工具调用状态推送（开始/结束/错误）        │
│   - 断开连接时自动停止                        │
└─────────────────┬───────────────────────────┘
                  │
                  ▼
┌─────────────────────────────────────────────┐
│ ⑤ 后处理                                    │
│   - 保存对话历史到MySQL                       │
│   - 如开启记忆 → 向量化存储到Memory          │
│   - 统计Token用量                             │
└─────────────────────────────────────────────┘
```

### 3.2 关键代码映射

| 流程步骤 | 对应源码文件 |
|---------|------------|
| 接收请求、组装消息 | `api/v1/completion.py` |
| Agent初始化、工具加载 | `core/agents/general_agent.py` |
| ReAct推理循环 | LangGraph 的 `create_agent` |
| MCP子Agent | `core/agents/mcp_agent.py` |
| Skill子Agent | `core/agents/skill_agent.py` |
| 知识库检索 | `services/rag/handler.py` |
| 记忆系统 | `services/memory/client.py` |
| 深度搜索 | `services/deepsearch/graph.py` |

---

## 四、关键模块详解

### 4.1 GeneralAgent —— 总指挥

GeneralAgent 是整个系统的"大脑"，负责协调所有能力。

```python
# 初始化过程做了什么？
async def init_agent(self):
    self.mcp_agent_as_tools = await self.setup_mcp_agent_as_tools()   # ① 把MCP服务变成工具
    self.tools = await self.setup_tools()                               # ② 加载用户自定义工具
    self.skill_agent_as_tools = await self.setup_agent_skill_as_tools() # ③ 把技能变成工具
    await self.setup_knowledge_tool()                                   # ④ 把知识库变成工具
    await self.setup_language_model()                                   # ⑤ 加载语言模型
    self.middlewares = await self.setup_agent_middleware()               # ⑥ 加载中间件
    self.react_agent = self.setup_react_agent()                         # ⑦ 组装ReAct Agent
```

**设计亮点**：所有能力（MCP、Skill、知识库）都被**统一抽象为 Tool**。这样大模型只需要知道"我有哪些工具可以用"，不需要关心工具背后是什么。

> **类比**：就像智能手机——电话、相机、计算器、浏览器都是"App"，用户不需要知道 App 是用什么语言写的，点击图标就能用。

*★★★**面试官可能这样问：**

> "你的系统里有多种外部能力（知识库、MCP、自定义工具），你怎么统一管理调度的？"

标准回答思路：

1. **问题**：能力类型多、接口各异，如果每种能力写一套调度逻辑，代码膨胀且难维护
2. **方案**：用 `@tool` 装饰器统一抽象为 LangChain Tool，对外只暴露 name/description/schema
3. **好处**：主 Agent 只需要一套 ReAct 循环 + Tool 列表，不关心背后实现；新增能力类型零改动
4. **本质上就是适配器模式**（Adapter Pattern）

最后一句话才是加分项：**"本质上就是适配器模式"**——面试官一听就知道你理解的是设计模式层面的东西，而不只是照着 LangChain 文档用了 `@tool`。

### 4.2 MCP Agent —— 可扩展的外部能力

MCP（Model Context Protocol）让 Agent 能调用外部服务。

```python
# MCP Agent 的核心逻辑
class MCPAgent:
    async def init_mcp_agent(self):
        self.mcp_tools = await self.setup_mcp_tools()     # 从MCP服务器获取可用工具
        self.conversation_model = ...                       # 加载对话模型
        self.react_agent = create_agent(                    # 创建独立的ReAct Agent
            model=self.conversation_model,
            tools=self.mcp_tools,                           # 只用MCP工具
            system_prompt=CALL_END_PROMPT                   # 专注工具调用的Prompt
        )
```

**执行流程**：
1. 主 Agent 把 MCP 服务包装成一个 Tool
2. 当用户问题需要 MCP 能力时，主 Agent 调用这个 Tool
3. MCP Agent 独立运行，可能调用多个 MCP 工具
4. 执行完毕后，结果返回给主 Agent

> **类比**：主 Agent 是项目经理，MCP Agent 是外包团队。项目经理把需求丢给外包，外包自己搞定后交结果。

### 4.3 Skill Agent —— 技能专家

Skill 是一种特殊的"带说明书的子 Agent"。

```python
# Skill Agent 的独特之处
class SkillAgent:
    def setup_skill_agent_tools(self):
        # 技能Agent可以读取自己的文件（SKILL.md等）
        # 就像一个专家可以翻阅自己的手册
        return [get_file_content, list_skill_files]

    def setup_react_agent(self):
        skill_md = self.get_skill_md()  # 读取技能说明文档
        return create_agent(
            model=self.conversation_model,
            tools=self.tools,
            system_prompt=f"你是一个专门的技能Agent...\n# 技能文档\n{skill_md}"
        )
```

**Skill 和 MCP 的区别**：

- **MCP**：连接外部服务（API、数据库等），重点是"能做事"
- **Skill**：携带知识文档的智能体，重点是"懂方法"

> **类比**：MCP 是"工具"（锤子、螺丝刀），Skill 是"培训教材"（教你怎么修水管的手册 + 一个懂行的师傅）。

| MCP          | Skill                   |                              |
| ------------ | ----------------------- | ---------------------------- |
| **类比**     | USB设备（插上就能用）   | 培训手册（读了就会做）       |
| **本质**     | 外部服务的标准化接口    | 知识文档 + 推理能力          |
| **提供的是** | **做事的能力**（调API） | **思考的方法**（按规范推理） |
| **典型场景** | 发消息、建日程、查数据  | 简历优化、代码审查、方案生成 |

面试官如果问"为什么要同时支持 MCP 和 Skill"，你就说：

> **MCP 解决的是"能做什么"（操作能力），Skill 解决的是"怎么做"（方法知识）。一个给 AI 装手，一个给 AI 装脑子，两者互补。**

### 4.4 RAG 系统 —— 知识检索增强

RAG（Retrieval-Augmented Generation）让 AI 能查询私有知识。

```
用户提问
    │
    ▼
┌──────────────┐     ┌──────────────┐
│ 查询重写     │     │ 原始问题     │
│ (LLM优化查询)│     │              │
└──────┬───────┘     └──────────────┘
       │
       ▼
┌──────────────────────────────────────┐
│         混合检索                      │
│  ┌──────────┐    ┌──────────────┐   │
│  │ Milvus   │    │ Elasticsearch│   │
│  │ 语义检索 │    │  关键词检索  │   │
│  └────┬─────┘    └──────┬───────┘   │
│       │                 │           │
│       └────────┬────────┘           │
│                ▼                    │
│         合并 + 去重                  │
└────────────────┬─────────────────────┘
                 │
                 ▼
┌──────────────────────────────────────┐
│         重排序 (Reranker)            │
│    用专门模型对结果重新打分排序       │
└────────────────┬─────────────────────┘
                 │
                 ▼
┌──────────────────────────────────────┐
│         过滤 & 拼接                   │
│    低于阈值的结果丢弃，剩余拼接为上下文│
└────────────────┬─────────────────────┘
                 │
                 ▼
           注入到Prompt中
```

**为什么需要查询重写？**

用户问"那个东西怎么用"，系统需要理解"那个东西"指什么。查询重写就是让 LLM 把模糊问题变成精确的检索词。

**为什么混合检索？**

- 语义检索：理解意思，但可能漏掉精确匹配
- 关键词检索：精确匹配，但不懂语义
- 两者结合：**既懂意思，又不漏关键词**

### 4.5 Memory 记忆系统

Memory 让 AI 能"记住"之前的对话。

```
对话发生
    │
    ▼
┌─────────────────────────────────────┐
│ 提取事实 (LLM)                      │
│ 从对话中抽取出关键事实              │
│ 例："用户喜欢Python" "项目用FastAPI" │
└─────────────────┬───────────────────┘
                  │
                  ▼
┌─────────────────────────────────────┐
│ 与旧记忆对比 (LLM)                  │
│ - 新事实 → ADD                      │
│ - 已存在但内容变化 → UPDATE         │
│ - 不再相关 → DELETE                 │
│ - 无变化 → NONE                     │
└─────────────────┬───────────────────┘
                  │
                  ▼
┌─────────────────────────────────────┐
│ 向量化存储 (ChromaDB)               │
│ 每条记忆用Embedding向量化后存入     │
└─────────────────┬───────────────────┘
                  │
                  ▼
           下次对话时
                  │
                  ▼
┌─────────────────────────────────────┐
│ 语义检索相关记忆                    │
│ 根据当前问题，检索最相关的历史记忆  │
│ 注入到System Prompt中               │
└─────────────────────────────────────┘
```

**为什么不直接存原始对话？**

原始对话太长、太杂。Memory 系统用 LLM **提炼**出关键事实，就像人类只记住要点，不会记住每句话的原文。

### 4.6 Deep Search —— 深度搜索

Deep Search 是一个基于 LangGraph 的 **多轮搜索+反思** 系统：

```
用户问题
    │
    ▼
生成多个搜索查询 (LLM)
    │
    ├──→ 搜索查询1 ──→ Tavily搜索 ──┐
    ├──→ 搜索查询2 ──→ Tavily搜索 ──┤ 并行执行
    └──→ 搜索查询3 ──→ Tavily搜索 ──┘
                                     │
                                     ▼
                              反思评估 (LLM)
                              "信息够了吗？"
                                │
                    ┌── 不够 ───┤
                    │           └── 够了 ──→ 生成最终答案
                    ▼
              生成后续查询
              继续搜索...
              (最多N轮)
```

这就像一个研究助理：先搜一轮，看结果够不够，不够就换个角度再搜，直到信息充分为止。

### Tavily搜索是什么？为什么不用 Google/Bing API来进行搜索？

|          | Google/Bing API       | Tavily                 |
| -------- | --------------------- | ---------------------- |
| 返回内容 | 链接+摘要，还得自己爬 | **直接返回正文内容**   |
| 格式     | HTML，需要清洗        | **直接返回 Markdown**  |
| 适合AI？ | 需要大量后处理        | **天然适合 AI 消费**   |
| 价格     | 不便宜                | 有免费额度，AI场景优化 |

**本质上就是：Tavily 是"给 AI 用的搜索引擎"，省去了"搜索→爬网页→清洗内容"这一大堆脏活。**

### 4.7 MarsAgent —— 工作台智能体

MarsAgent 是工作台模式下的高级 Agent，特点是**推理模型 + 工具调用并行**：

```python
async def ainvoke_stream(self, messages):
    # 同时启动两个任务：
    # 1. 推理模型：边思考边输出（给用户看思考过程）
    # 2. Mars Agent：在后台调用工具
    # 工具调用有结果时，中断推理，输出工具结果
```

**设计思想**：用户不用干等工具执行完毕，而是先看到 AI 的思考过程，体验更流畅。

### 4.8 模型管理 —— 多模型统一调度

```python
class ModelManager:
    get_conversation_model()      # 对话模型：日常聊天
    get_tool_invocation_model()   # 工具调用模型：判断用什么工具
    get_reasoning_model()         # 推理模型：深度思考
    get_embedding_model()         # Embedding模型：文本向量化
    get_user_model(**kwargs)      # 用户自定义模型
```

**为什么需要多个模型？**

| 模型 | 用途 | 要求 |
|------|------|------|
| 对话模型 | 生成回复 | 效果好，成本适中 |
| 工具调用模型 | 理解意图、选工具 | Function Call 能力强 |
| 推理模型 | 深度思考 | 支持推理链输出 |
| Embedding模型 | 文本向量化 | 语义表示能力强 |

不同任务用不同模型，就像公司里不同岗位用不同工具——设计师用 Figma，程序员用 IDE，财务用 Excel。

---

## 五、中间件机制 —— Agent 的"拦截器"

中间件是 Agent 执行流程中的"钩子"，可以在关键节点插入自定义逻辑：

```python
class EmitEventAgentMiddleware(AgentMiddleware):
    # 在模型调用前：决定注入哪些工具
    async def awrap_model_call(self, request, handler):
        if available_tools := request.state.get("available_tools", []):
            request.tools = available_tools  # 动态注入工具
        response = await handler(request)
        return response

    # 在模型调用后：判断是否结束
    async def aafter_model(self, state, runtime):
        last_message = state["messages"][-1]
        if last_message.tool_calls:
            return {"model_call_count": state["model_call_count"] + 1}
        return {"jump_to": "end"}  # 没有工具调用了，结束

    # 在工具调用时：发送进度事件
    async def awrap_tool_call(self, request, handler):
        # 发送"开始"事件
        writer({"status": "START", "title": f"执行工具: {tool_name}"})
        result = await handler(request)
        # 发送"结束"事件
        writer({"status": "END", "message": result.content})
        return result
```

> **类比**：中间件就像快递的"物流追踪"——包裹每到一个节点，就给你发一条通知。

---

## 六、配置系统

系统通过 `config.yaml` 统一管理所有配置：

```yaml
# 数据库
mysql: { host, port, user, password, database }
redis: { host, port, password }

# 多模型配置
multi_models:
  conversation_model: { model_name, api_key, base_url }  # 对话模型
  tool_call_model: { ... }                                 # 工具调用模型
  reasoning_model: { ... }                                 # 推理模型
  embedding: { ... }                                       # Embedding模型

# RAG配置
rag:
  enable_elasticsearch: true
  retrival: { min_score, top_k }

# 存储
storage:
  type: minio  # 或 local
```

启动时通过 `initialize_app_settings()` 加载到全局 `app_settings` 对象中。

---

## 七、流式输出机制 (SSE)

OmniAgent 使用 **Server-Sent Events (SSE)** 实现实时流式输出：

```python
# 前端请求 → 后端流式响应
async def general_generate():
    async for event in chat_agent.astream(messages):
        if event.get("type") == "response_chunk":
            # 文本片段 → 实时显示
            yield f'data: {json.dumps(event)}\n\n'
        else:
            # 工具调用状态事件 → 显示进度
            yield f'data: {json.dumps(event)}\n\n'
```

**特殊设计**：`WatchedStreamingResponse` 监听客户端断开，自动停止生成，避免浪费 Token。

---

## 八、项目学习路径

### 📖 推荐阅读顺序

```
第1步：理解骨架（1-2小时）
├── README.md                          # 项目介绍
├── config.yaml                        # 配置文件，了解系统用了什么组件
├── agentchat/main.py                  # 入口文件，了解启动流程
└── agentchat/api/router.py            # 路由，了解系统有哪些API

第2步：跟踪一次对话（2-3小时）
├── agentchat/api/v1/completion.py     # ⭐ 对话入口，核心！
├── agentchat/core/agents/general_agent.py  # ⭐⭐ 主Agent，最核心！
├── agentchat/prompts/completion.py    # Prompt模板
└── agentchat/settings.py              # 配置加载

第3步：理解Agent机制（2-3小时）
├── agentchat/core/agents/mcp_agent.py     # MCP子Agent
├── agentchat/core/agents/skill_agent.py   # Skill子Agent
├── agentchat/services/mars/mars_agent.py  # Mars工作台Agent
└── agentchat/core/models/manager.py       # 模型管理

第4步：理解能力层（2-3小时）
├── agentchat/services/rag/handler.py      # RAG检索
├── agentchat/services/rag/retrieval.py    # 混合检索
├── agentchat/services/memory/client.py    # 记忆系统
├── agentchat/services/mcp/manager.py      # MCP管理
└── agentchat/tools/                       # 工具目录

第5步：理解高级功能（选读）
├── agentchat/services/deepsearch/graph.py # 深度搜索
├── agentchat/services/workspace/          # 工作台相关
└── agentchat/api/v1/                      # 其他API接口
```

### 💡 阅读技巧

1. **先跑起来再看**：启动项目，用浏览器操作一遍，有了直观感受再读代码
2. **打断点跟踪**：在 `completion.py` 的 `completion` 函数打断点，发一条消息，逐步跟踪
3. **画调用链**：每读一个函数，记下它调用了谁，最终画出完整的调用图
4. **关注数据流**：用户输入是怎么一步步变成最终输出的？数据在每个节点长什么样？

---

## 九、常见理解误区

### ❌ 误区 1："Agent 就是加了 Function Calling 的 ChatBot"

**真相**：OmniAgent 的 Agent 是基于 LangGraph 的 **ReAct 循环**，不是简单的 Function Call。

- 普通FC：模型输出 → 调用工具 → 结束
- ReAct：模型输出 → 可能调用工具 → **观察结果 → 继续思考 → 可能再调用 → ... → 最终回答**

ReAct 允许**多轮推理**，这才是真正的 Agent。

### ❌ 误区 2："MCP Agent 和普通 Tool 一样"

**真相**：MCP Agent 是一个**独立的子 Agent**，有自己的 LLM 和工具集。

普通 Tool：`function(params) → result`，一次调用就完事。

MCP Agent：主 Agent 调用 → MCP Agent 自己也会做 ReAct 循环（思考 → 调用多个 MCP 工具 → 汇总）→ 返回结果。

### ❌ 误区 3："知识库就是存文件"

**真相**：知识库经过了完整的 ETL 流程：
1. 文档解析（PDF/Word/Markdown）
2. 智能分块（Chunking）
3. 向量化（Embedding）
4. 存储（Milvus + ES 双写）
5. 检索时还有**查询重写 + 混合检索 + 重排序**三道工序

### ❌ 误区 4："Memory 就是存聊天记录"

**真相**：Memory 系统会：
1. 用 LLM 从对话中**提取事实**
2. 与已有记忆**对比**（新增/更新/删除/不变）
3. 只存关键信息到向量数据库
4. 检索时按**语义相似度**召回

### ❌ 误区 5："middleware 只是日志/追踪"

**真相**：middleware 可以：
- 动态注入工具（`awrap_model_call`）
- 控制流程走向（`aafter_model` 返回 `jump_to: "end"`）
- 包装工具调用（`awrap_tool_call`）
- 限制工具调用次数

它是 Agent 行为的**核心控制点**。

### ❌ 误区 6：看起来复杂但其实简单的部分

- **config.yaml**：就是普通的 YAML 配置文件，没什么魔法
- **API路由**：FastAPI 标准写法，每个路由对应一个功能模块
- **数据库模型**：SQLAlchemy 的标准用法

---

## 十、核心设计思想总结

### 设计思想 1：一切皆 Tool

不管是 MCP 服务、Skill 技能、还是知识库检索，在 GeneralAgent 眼里都是"工具"。大模型只需要判断"该不该调用工具"，不需要知道工具背后是什么。

这带来极大的**可扩展性**：加新能力 = 加新 Tool。

### 设计思想 2：ReAct 循环

Agent 不是"调一次模型就完事"，而是**思考 → 行动 → 观察 → 再思考**的循环。这让 Agent 能处理复杂的多步骤任务。

### 设计思想 3：分层解耦

每一层职责清晰，互不干扰。换模型不影响业务逻辑，加工具不影响对话流程，换前端不影响后端架构。

### 设计思想 4：中间件模式

通过 middleware 在不修改核心逻辑的情况下，插入进度追踪、错误处理、流程控制等横切关注点。

### 设计思想 5：多模型协作

不同任务用不同模型——对话用大模型、工具选择用小模型、Embedding 用专用模型。**成本和效果的平衡**。

---

## 十一、一页总结

### 🎯 系统本质

OmniAgent 是一个 **AI 能力整合与调度平台**，核心价值是把大模型的"理解能力"和各种外部工具/知识/服务的"执行能力"结合起来，形成一个能**理解需求、规划步骤、调用工具、综合回答**的智能系统。

### 🔄 核心流程

```
用户输入 → Agent理解意图 → [需要工具？] → ReAct循环调用 → 综合结果 → 流式输出
                  ↓                              ↓
            [需要知识？] → RAG检索          MCP/Skill子Agent
                  ↓
            [需要记忆？] → Memory检索
```

### ⭐ 三个关键点

1. **ReAct 循环**：Agent 不是一次调用就结束，而是"思考→行动→观察→再思考"的闭环，能处理复杂多步骤任务
2. **一切皆 Tool**：MCP、Skill、知识库都统一抽象为工具，大模型用同一套逻辑调度所有能力
3. **分层解耦**：用户层/API层/Agent层/能力层/模型层/数据层各司其职，高度可扩展

---

## 附录：技术栈速查

| 类别 | 技术 |
|------|------|
| 后端框架 | FastAPI + Uvicorn |
| Agent框架 | LangGraph (LangChain) |
| 前端框架 | Vue 3 + TypeScript + Element Plus |
| 数据库 | MySQL |
| 缓存 | Redis |
| 向量数据库 | ChromaDB (Memory) / Milvus (RAG) |
| 全文搜索 | Elasticsearch |
| 对象存储 | MinIO |
| 认证 | JWT |
| 流式输出 | SSE (Server-Sent Events) |
| MCP客户端 | MultiServerMCPClient |
| 搜索引擎 | Tavily (Deep Search) |
| 语言 | Python 3.12+ / TypeScript |