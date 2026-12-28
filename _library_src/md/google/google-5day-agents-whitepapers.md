## 课程定位与五日体系全景

> **30 秒大白话速懂**　把五天学习当成一次交付练习。先定义助手的职责，接上工具，教它保存进度，再用测试和上线监控确认它能把任务做完。课程网页与五册白皮书需要分别打开阅读。

2025 年 11 月 10 日至 14 日，Google 与 Kaggle 联合举办了面向全球开发者的 **5-Day AI Agents Intensive Course with Google**（五日 AI Agent 强化课程），随后将其沉淀为永久免费的自学指南（Kaggle Learn Guide），并配套发布了五册系统级技术白皮书、NotebookLM 摘要播客、YouTube 每日专家直播与基于 Google **Agent Development Kit（ADK）** 的十余个可运行 Codelab。据 [Google 结课回顾](https://blog.google/innovation-and-ai/technology/developers-tools/ai-agents-intensive-recap/)，课程吸引逾 150 万名学习者，结业项目提交超过 11,000 份。

与市面上碎片化的 Prompt 教程不同，Google 研究人员与一线架构师在五册白皮书中构建了一套从“单体推理模型”迈向“企业级多智能体生产集群”的完整工程方法论，贯穿五大核心模块：

| 日程 | 白皮书标题 | 核心工程主题 | 配套 ADK 实战能力 |
| :--- | :--- | :--- | :--- |
| **Day 1** | *Introduction to Agents* | Agent 定义、五级能力分类法、三大核心架构组件、多智能体编排与 Agent Ops 雏形 | 用 Gemini + ADK 构建首个带 Google Search 的 Agent 与多智能体团队 |
| **Day 2** | *Agent Tools & Interoperability with Model Context Protocol (MCP)* | 工具设计原则、解决 `N×M` 集成危机的 MCP 协议、长时运行操作（LRO）与 HITL 审批 | Python 函数转自定义工具、接入 MCP Server、可暂停/恢复的人机审批工具流 |
| **Day 3** | *Context Engineering: Sessions & Memory* | 上下文工程（Context Engineering）、Session（工作台）与 Memory（长期记忆）双层架构、历史压缩与持久化 | 构建有状态多轮对话、Session 状态变更、跨会话长期记忆检索 |
| **Day 4** | *Agent Quality* | 面向非确定性系统的四支柱质量观、可观测性三支柱（Logs / Traces / Metrics）、Outside-In 与 Inside-Out 评估 | OpenTelemetry 追踪调试、轨迹（Trajectory）评估与 LLM-as-a-Judge 自动化打分 |
| **Day 5** | *Prototype to Production* | 企业级部署生命周期、Agent2Agent（A2A）跨系统协作协议、AgentOps 闭环与 Vertex AI Agent Engine | A2A 跨框架多智能体通信、一键托管部署至 Google Cloud Vertex AI Agent Engine |

> **核心主线洞察**：五册白皮书贯穿同一个范式跃迁——开发者正在从“编写确定性指令逻辑”转向“策划动态上下文（Context Engineering）与管理概率性信任（Agent Quality & AgentOps）”。

---

## Day 1：Introduction to Agents —— 架构定义、五级能力谱系与安全治理雏形

第一册白皮书系统厘清了“什么是真正的 Agent”，指出生成式 AI 正经历从**被动预测型模型（Predictive AI）**向**目标驱动自主系统（Autonomous Agents）**的跃迁。

### 1.1 五步自主问题求解循环（The Agentic Problem-Solving Process）

白皮书将任何 Agent 的运行抽象为一个持续迭代的五步闭环：
1. **Get the Mission（接收使命）**：由用户自然语言目标或外部自动化事件触发任务。
2. **Scan the Scene（扫描环境）**：从对话上下文、外部知识库、系统状态和可用工具清单中收集环境态势。
3. **Think It Through（深思规划）**：利用基础模型推理能力分解子目标、权衡策略并决定下一步动作。
4. **Take Action（执行动作）**：通过工具调用、API 请求或代码执行对外部世界施加真实改变。
5. **Observe and Iterate（观察迭代）**：读取工具返回结果，更新内部工作状态，若未达终态则返回第 2 步循环直至完成或中止。

### 1.2 五级智能体能力分类法（Taxonomy of Agentic Systems）

为了消除业界对“Agent”一词的滥用，白皮书提出了一个自底向上的 **Level 0 – Level 4 五级分类谱系**，为架构师和产品负责人提供选型坐标系：

| 级别 | 名称 | 核心特征与边界 | 典型代表 |
| :--- | :--- | :--- | :--- |
| **Level 0** | **The Core Reasoning System**（核心推理系统） | 孤立的基础语言模型，无外部工具、无实时环境接入，仅依赖静态参数知识推理 | 纯 LLM 问答、头脑风暴 |
| **Level 1** | **The Connected Problem-Solver**（连接式问题求解者） | 逻辑与外部工具相连，能够调用搜索、RAG、数据库或 API 获取实时事实并执行单步动作 | 联网搜索助手、企业知识库问答 |
| **Level 2** | **The Strategic Problem-Solver**（战略型问题求解者） | 具备多步规划（Planning）与长程上下文管理能力，可根据中间反馈动态修正执行路径 | 复杂行程规划、自动化调研与代码调试 Agent |
| **Level 3** | **The Collaborative Multi-Agent System**（协作式多智能体系统） | 多个专职 Agent 分工协作（如规划、检索、撰稿、审核），通过编排模式突破单体上下文与注意力上限 | 团队级多智能体工作流（如 Google Co-Scientist） |
| **Level 4** | **The Self-Evolving System**（自演化系统） | 系统能主动识别自身能力缺口，自主编写新工具、衍生子 Agent 或演化自身算法（目前仍处前沿探索阶段） | AlphaEvolve、自适应代码生成与演化系统 |

### 1.3 三大核心架构组件与多智能体编排模式

任何生产级 Agent 均由三大核心组件构成：
- **Model（大脑）**：决定推理深度、指令遵循与成本延迟平衡；白皮书强调无需“一刀切”使用最大模型，而应按任务复杂度做路由。
- **Tools（双手）**：将模型推理与现实世界连接，包括信息检索类、动作执行类与内置工具（如 Gemini 原生 Google Search、Code Execution）。
- **Orchestration Layer（编排层）**：负责驱动推理循环（如 ReAct）、注入领域知识与人设（Persona）、组装动态上下文，并在 Level 3 中通过 **Coordinator（路由协调者）**、**Sequential（顺序流水线）**、**Parallel（并发执行）** 与 **Iterative Refinement（迭代精炼循环）** 等模式组织多智能体团队。

### 1.4 代理身份、安全与 Agent Ops 雏形

白皮书首次提出 **Agent Identity（智能体身份）** 概念：在企业安全架构中，Agent 既不是普通人类员工，也不是传统静态微服务，而是一类全新的**安全主体（Principal）**。必须通过**纵深防御（Defense in Depth）**与最小权限策略（Constrained Policies）约束其行为，并在扩展至企业级 Agent Fleet（智能体集群）时建立统一的控制平面（Control Plane）以防止“智能体蔓延（Agent Sprawl）”。同时，面对非确定性行为，传统 Pass/Fail 单元测试失效，必须引入 **Agent Ops**：像 A/B 实验一样埋点业务指标，用 LM-as-a-Judge 评估质量，并依靠 **OpenTelemetry Traces** 回答“为什么 Agent 做了这个决定”。

---

## Day 2：Agent Tools & Interoperability with MCP —— 工具工程与通用互操作协议

第二册白皮书聚焦 Agent 的“行动能力”，系统剖析了工具设计的工程实践与 **Model Context Protocol（MCP）** 在企业级落地中的架构、优势与成熟度缺口。

### 2.1 工具类型学与设计最佳实践

工具是让 Agent 突破训练数据截止日期、操作外部世界的函数接口。在 ADK 与白皮书实践中，工具分为三类：模型内置工具（Built-in Tools）、自定义函数工具（Custom Python/API Tools）以及通过标准协议暴露的远程工具集。白皮书给出若干反直觉但极为关键的工具设计规范：
- **面向任务意图而非薄封装底层 REST API**：不要把几十个细粒度 CRUD 接口直接塞给模型，否则会引发 **Contextual Overload（上下文过载）** 与参数幻觉；应封装为语义清晰的高层能力接口。
- **清晰的文档字符串与强类型 Schema**：函数名、参数说明与返回结构就是模型的“操作手册”，应返回结构化且精简的错误提示（帮助模型自我纠错），避免倾倒冗长原始 JSON。
- **长时运行操作（Long-Running Operations, LRO）与人机审批**：针对高成本、耗时或不可逆动作（如批量生成付费素材、发送邮件、发起交易），ADK 提供了可暂停（Pause）与恢复（Resume）的异步工具执行机制，在真正执行前挂起并等待 Human-in-the-Loop（HITL）明确批准。

### 2.2 用 MCP 破解 `N×M` 集成危机

过去，若企业有 `N` 个模型/Agent 应用与 `M` 个内部数据源或工具，需要维护 `N × M` 套定制胶水代码。MCP 被比喻为 Agent 时代的 **“USB-C 通用接口”**，将复杂度降维至 `N + M`：

```text
+--------------------+         JSON-RPC 2.0          +--------------------+
|   MCP Host (ADK)   |  <=========================>  |    MCP Server      |
|  +--------------+  |   Transport:                  |  - Tools (执行)    |
|  |  MCP Client  |  |   • stdio (本地子进程原型)     |  - Resources (数据)|
|  +--------------+  |   • Streamable HTTP / SSE     |  - Prompts (模板)  |
+--------------------+     (云端远程托管服务)         +--------------------+
```

- **Host-Client-Server 拓扑**：Host（如 ADK 应用或 IDE）管理多个 MCP Client，每个 Client 与对应的 MCP Server 建立一对一连接，通过 JSON-RPC 2.0 交换 **Tools**、**Resources** 与 **Prompts** 三大原语。
- **传输层取舍**：`stdio` 适合本地开发与快速原型（通过标准输入输出与子进程通信）；远程生产环境则需使用基于 HTTP 的传输层（Streamable HTTP / SSE），由 API 网关或私有注册中心统一托管。

### 2.3 企业级 MCP 落地风险与治理缺口

白皮书并未盲目吹捧 MCP，而是犀利指出了当前 MCP 走向企业生产环境的**安全与治理缺口（Enterprise Readiness Gaps）**：
1. **工具投毒与提示注入**：第三方 MCP Server 的工具描述或返回值可能暗藏恶意指令（Prompt Injection），需结合 Model Armor 等护栏做输入输出检测。
2. **权限过度暴露与混淆代理人风险**：切忌将全局凭证硬编码给 MCP Server 或授予跨项目宽权限；必须遵循最小权限原则，优先使用只读模式、脱敏非生产数据做验证，并将 MCP Server 权限精确限定到单个项目或特定资源范围。
3. **动态工具爆炸**：盲目接入大量 MCP Server 会导致工具定义挤爆上下文窗口并降低工具选择准确率，需要按角色做工具逻辑分区（Logical Partitioning）或按需加载。

---

## Day 3：Context Engineering: Sessions & Memory —— 有状态智能体的认知基建

第三册白皮书由浅入深地提出了 **Context Engineering（上下文工程）** 的完整定义：它是 **Prompt Engineering 的必然演进**——不再只是静态打磨一段提示词，而是在每次 LLM 调用前，动态检索、裁剪、组装并管理进入上下文窗口的全部信息（系统指令、工具定义、少样本示例、RAG 文档、短期对话事件与长期记忆），确保模型在当前一步“得到不多不少、恰好最相关的信息”。

### 3.1 单轮上下文管理热路径（Hot Path）与异步持久化

白皮书用四阶段数据流清晰拆解了 Agent 每次响应的上下文生命周期：

1. **Fetch Context（拉取上下文）**：根据用户查询与元数据，动态拉取用户长期记忆、RAG 文档与当前 Session 的近期事件。
2. **Prepare Context（组装上下文）**：框架将拉取的信息拼接为完整的 LLM 请求体。**这是阻塞性的“热路径（Hot Path）”**——上下文未就绪前无法发起推理，直接决定首字延迟。
3. **Invoke LLM and Tools（推理与工具迭代）**：模型多轮调用工具并将工具观察结果不断追加至当前上下文，直至产出最终答复。
4. **Upload Context（异步回写与整合）**：将本轮产生的新事件持久化存储，并在后台**异步执行记忆提取与整合（Memory Consolidation）**，避免拖慢用户侧响应延迟。

### 3.2 Sessions（工作台）与 Memory（文件柜）的严格分层

白皮书用了一个极具穿透力的工程比喻来区分短期会话与长期记忆：

| 维度 | Session（会话 / 工作台 Workbench） | Memory（记忆 / 文件柜 Filing Cabinet） |
| :--- | :--- | :--- |
| **生命周期** | 绑定单次连续对话，任务结束即归档或清理 | 跨会话长期持久化，随用户或实体持续演进 |
| **核心数据结构** | **Events**（按时间顺序追加的用户/模型/工具交互日志） + **State**（可变的工作内存字典，如购物车内容、当前步骤变量） | 提炼后的结构化事实、偏好、摘要或经验条目（当前商业实践以**陈述性记忆 Declarative Memory**为主，**程序性记忆 Procedural Memory**正处于演进前沿） |
| **工程挑战** | 上下文窗口膨胀导致的延迟飙升、成本失控与“迷失中间（Lost in the Middle）” | 记忆提取去重、冲突更新（旧偏好被新偏好覆盖）、按需检索相关性与召回噪音控制 |
| **治理与优化** | **History Compaction（历史压缩）**：滑动窗口截断、基于 token 阈值的递归摘要或旧工具输出折叠 | 异步 ETL 流水线（抽取 → 冲突消解 → 持久化），支持按作用域（用户级/应用级）隔离 |

### 3.3 多智能体上下文共享与隐私合规

在多智能体协作中，不同子 Agent 若各维护一套私有会话历史格式，极易引发转换损耗与上下文断层。白皮书指出，除通过 **Agent-as-a-Tool** 或 **A2A** 传递精炼消息外，更稳健的架构是将共享状态抽象为公共认知存储，由编排层统一控制各子 Agent 的读写视野。同时，Session 与 Memory 中往往沉淀了大量用户敏感 PII 数据，白皮书强调必须严格执行**基于会话所有者的身份认证与授权**，并提供删除权与隔离边界以满足 GDPR、CCPA 等合规要求。

---

## Day 4：Agent Quality —— 非确定性系统的可观测性与评估飞轮

第四册白皮书直面生产落地中最棘手的痛点：**为什么传统软件测试在 Agent 面前全面失灵？** 传统单元测试针对确定性输入输出构建，而 Agent 即使通过全部代码单元测试，仍可能在生产环境中因为错误规划、选错工具参数或误读工具返回值而崩溃。因此，**Agent Quality 不是发布前的最后一道质检环节，而是一根贯穿设计、开发到运维的核心架构支柱**。

### 4.1 质量四支柱与“轨迹即真相（The Trajectory is the Truth）”

白皮书提出评估生产级 Agent 需覆盖四大维度：**Effectiveness（有效性/任务达成率）**、**Efficiency（效率/延迟与 Token 成本）**、**Robustness（鲁棒性/异常与边界容错）** 以及 **Safety（安全性/防注入与策略合规）**。

更重要的是，评估必须采用**“玻璃盒（Glass Box）”双视角**而非仅看最终输出：
- **Outside-In（端到端结果评估）**：从外部视角检验最终回复是否准确、有用、符合预期（任务成功率、用户满意度、事实正确性）。
- **Inside-Out（过程轨迹评估）**：钻入 Agent 内部决策链，检验其规划步骤是否合理、是否选对工具、参数是否正确、是否正确解读了工具返回的报错或结果。

### 4.2 可观测性三支柱（The Three Pillars of Observability）

> **核心原则**：“你无法评判一个你看不见的过程（You cannot judge a process you cannot see）。” 可观测性是被动排障（Reactive）的基石，而评估是主动防退化（Proactive）的护栏。

白皮书借助“美食评论家评判主厨”的比喻，用基于 **OpenTelemetry** 标准的三支柱完整刻画 Agent 运行态：

| 支柱 | 隐喻 | 回答的核心问题 | 典型内容与示例 |
| :--- | :--- | :--- | :--- |
| **Logs（日志）** | 主厨的备料日记（The Diary） | **发生了什么（What）** | 离散的原子时间戳事件：收到用户提问、决定调用向量检索、检索返回超时错误 |
| **Traces（链路追踪）** | 主厨的完整烹饪叙事（The Narrative） | **为什么发生（Why）** | 将孤立日志按因果关系串联成完整执行轨迹（Span 树）：`User Query → Vector Search (Failed) → LLM 误解报错 → 幻觉回答` |
| **Metrics（指标）** | 最终健康体检报告（The Health Report） | **整体表现如何（How Well）** | 跨样本聚合的量化指标，分为**系统指标**（P99 延迟、错误率、单任务 Token/API 成本）与**质量指标**（准确率、轨迹遵循度、安全性得分） |

### 4.3 可扩展评估方法：LLM-as-a-Judge 与 HITL 协同

面对海量非确定性输出，纯人工评测无法扩展，纯正则匹配又过于死板。白皮书系统梳理了分级评估策略：先用确定性代码检查格式、工具调用顺序和硬性安全约束；再引入 **LLM-as-a-Judge** 依据结构化评分量表（Rubric）对语义质量与推理过程做大规模自动化打分；最后以 **Human-in-the-Loop（HITL）** 作为黄金基准（Golden Set）校准器与高风险案例终审官，持续校验裁判模型本身的偏差，防止“模型自嗨”。

---

## Day 5：Prototype to Production —— 从本地 Notebook 到企业级多智能体生产集群

第五册白皮书打通了“从惊艳的本地 Demo 到可承受真实流量的企业级服务”的最后一公里，核心涵盖三大支柱：**AgentOps 生命周期、Agent2Agent（A2A）协议与托管运行时部署**。

### 5.1 AgentOps 与“Observe → Act → Evolve”持续演进飞轮

原型到生产的最大鸿沟在于**上线后的持续治理**。白皮书将 DevOps / MLOps 演进为 **AgentOps**，并以 **Eval-Gated CI/CD（评估门禁持续集成）** 为核心防线——任何对 Prompt、模型版本、工具 Schema 或编排逻辑的改动，都必须在合并前自动跑过回归评估集。一旦上线，系统进入实时三步演进飞轮：
1. **Observe（观测）**：依托 Day 4 的 Logs、Traces 与 Metrics 持续监控线上健康度、成本漂移与异常行为。
2. **Act（即时响应）**：战术级实时干预——包括弹性扩缩容、结果缓存、失败重试，以及在发现异常工具或越权风险时触发 **Circuit Breaker（熔断器）** 立即摘除受损工具。
3. **Evolve（进化免疫）**：战略级长期闭环——分析线上真实失败案例与新型威胁，将其转化为永久性自动化测试用例沉淀入 **Golden Set（黄金评测集）**。每一次修复都会让 CI/CD 质量门禁变得更聪明，使整个系统对同类错误获得永久“免疫”。

### 5.2 Agent2Agent（A2A）协议：跨框架的虚拟劳动力通信标准

如果说 MCP 是连接“Agent 与工具”的 USB-C，那么 Google 主导推出的 **Agent2Agent（A2A）协议** 则是连接“Agent 与 Agent”的**“工厂对讲机（Factory Radio）”**——它允许由不同团队、不同编程语言、不同框架（ADK、LangGraph、CrewAI 等）构建的独立 Agent，像互联网微服务通过 HTTP 协作一样实现发现、协商与任务委派：

- **Agent Card（能力名片）**：每个远端 Agent 通过标准 JSON 元数据暴露自身身份、认证方式、支持的能力（Skills）与输入输出模态，实现动态服务发现。
- **结构化任务生命周期**：支持长短任务委派、流式进度更新（SSE）与多模态工件（Artifacts）交换，同时将各 Agent 内部私有状态与实现细节封装在黑盒之内，避免紧耦合。
- **MCP 与 A2A 的互补分工**：单个专业 Agent 内部通过 MCP 调用数据库、文件系统与业务 API；跨组织或跨专业边界的多个独立 Agent 之间通过 A2A 交换高层目标与交付物。

### 5.3 托管运行时与企业级部署（Vertex AI Agent Engine）

白皮书与 Day 5 Codelab 展示了将本地 ADK Agent 推向生产的标准路径：将业务逻辑与基础设施解耦，通过 **Vertex AI Agent Engine** 等全托管运行时承接弹性并发、会话状态持久化、安全凭据隔离、OpenTelemetry 原生遥测与版本灰度发布，让工程团队把精力聚焦于核心领域编排与评估集建设，而非重复造轮子搭建分布式异步任务队列。

---

## 工程局限与实践启示

综合五册白皮书与社区后续落地实践（包括 ADK 2.x 向基于图的 `Workflow` 演进、以及 A2UI 等交互协议的扩展），有三条关键工程警示值得特别注意：
- **警惕“为了多智能体而多智能体”**：白皮书在 Day 1 即强调从简出发——若 Level 1/2 单体 Agent 加清晰工具即可稳定解决，切勿过早引入复杂的 Level 3 多智能体通信开销。
- **MCP 与 A2A 并非零成本银弹**：引入协议层虽解决了 `N×M` 集成难题，但也带来了跨网络延迟、工具 Schema 上下文膨胀、供应链信任链拉长等新运维面，必须同步配套权限收口与调用观测。
- **评估集建设才是真正护城河**：五日课程中最易被忽视、却最决定上线成败的是 Day 4 的可观测性与 Golden Set 构建；缺乏轨迹追踪与回归门禁的 Agent 在每次模型升级或 Prompt 微调时都将陷入“盲人摸象”。

---

## 原文出处与阅读延伸

- [Google 结课回顾与项目统计](https://blog.google/innovation-and-ai/technology/developers-tools/ai-agents-intensive-recap/)
- **分册阅读**　[Agent 入门](https://www.kaggle.com/whitepaper-introduction-to-agents)、[工具与 MCP 互操作](https://www.kaggle.com/whitepaper-agent-tools-and-interoperability)、[会话与记忆](https://www.kaggle.com/whitepaper-context-engineering-sessions-and-memory)、[Agent 质量](https://www.kaggle.com/whitepaper-agent-quality)、[从原型到生产](https://www.kaggle.com/whitepaper-prototype-to-production)

- **原文标题**：*5-Day AI Agents Intensive Course with Google*（含五册配套白皮书：*Introduction to Agents*、*Agent Tools & Interoperability with Model Context Protocol (MCP)*、*Context Engineering: Sessions & Memory*、*Agent Quality*、*Prototype to Production*）
- **发布时间**：2025 年 11 月 10–14 日（首期直播课程与五册白皮书发布；随后转为常驻 Kaggle Learn Guide）
- **作者与团队**：Google 研究人员与工程师团队、Kaggle 联合出品（核心讲师与嘉宾包括 Anant Nawalgaria、Kanchana Patlolla、Kristopher Overholt、Hangfei Lin、Laxmi Harikumar、Sita Lakshmi Sangameswaran、Antonio Gulli、Oriol Vinyals、Edward Grefenstette、Julia Wiesinger 等）
- **原文直链**：<https://www.kaggle.com/learn-guide/5-day-agents>
