## 1. 托管运行时走向跨厂商收敛：在 AWS 上跑 OpenAI Codex 脚手架

2026 年 12 月 28 日，AWS 在 Machine Learning Blog 发布 **《Introducing Amazon Bedrock Managed Agents for OpenAI (preview)》**（作者：Fahad Ahmed、Henry Ipince），正式推出 **Amazon Bedrock Managed Agents for OpenAI（简称 BMA）** 预览版。【官方披露】它解决的核心问题是：企业虽然已经能通过 Bedrock 调用 OpenAI 模型，但真正把模型做成能跑数小时甚至数天的长时智能体（Agent）时，仍需自建运行循环、会话持久化、上下文压缩、子智能体编排与安全执行沙箱。BMA 直接把 **OpenAI Codex 背后的 Agent Harness（智能体脚手架，即包裹在模型外围负责调工具、管记忆、做压缩和控流程的编排软件）** 作为托管服务放进 Amazon Bedrock，并保持“推理与状态留在 Bedrock，命令与文件留在客户自控算力”的解耦格局。

> **30 秒大白话速懂**：以前自己造一个能干活的 AI 助理，相当于既要请厨师（大模型），又要自己盖厨房、装抽油烟机、买账本记每道菜做到哪一步（运行循环、沙箱、会话数据库、上下文压缩）。BMA 的做法是**把 OpenAI 已经打磨成熟的“厨房调度员”（Codex 脚手架）直接搬进 AWS 云上替你托管**，而灶台和食材仓库（执行环境与业务文件）仍然锁在你自己的 AWS 账号或内网机器里。厨房干活时，由灶台旁边的小管家（`exec server`）主动向云端发起安全连接领取指令，不需要往你内网开任何入站端口。

> **核心结论速览**
> 1. 【官方披露】架构解耦：推理与会话状态（`items` / `events`）托管于 Amazon Bedrock，本地命令执行通过 `codex exec-server` 主动出站并经 AWS SigV4 签名拉取指令，无需入站端口；无执行环境模式（`none`）可直接对接 AgentCore Gateway 远程 MCP 工具。
> 2. 【官方披露】API 与生态兼容：接口沿用 OpenAI Agents API 形态（`https://bedrock.<region>.amazonaws.com/openai/v1`），配套 `openai[bedrock]>=3.29.0` SDK，免 OpenAI API Key，改用 IAM 角色会话与 SigV4 鉴权。
> 3. 【官方披露】三权分立 IAM：调用方（caller）、会话执行角色（session role，须带标签 `ManagedAgentsExecutionRole=enabled`）与执行环境身份相互隔离，拒绝 IAM 长期用户与根用户直接调用。
> 4. 【官方披露】能力与计费边界：预览期无额外 BMA 平台费，仅按标准费率支付模型推理与底层 AWS 资源费用；会话与 Agent 不会自动删除，CloudTrail 数据事件须手动启用并另行计费；目前仍处于 Preview，具体可用区域、并发限额与生产延迟 SLO 在本篇博客中未披露。

---

## 2. 控制流与三模式执行环境：`exec-server` 反向出站模型

BMA 将托管能力封装在 **7 项 Harness 原语**中：Agent 循环、跨天持久化会话状态（Session State）、上下文压缩（Context Compaction）、并行子智能体编排（通过 `multi_agent` 配置项按需开启）、工具路由（本地环境、本地 STDIO MCP 或远程 AgentCore Gateway）、技能目录发现（扫描 `environment.capability_directories` 下的 `SKILL.md`）以及运行中转向与取消（Steering / Cancel）。

从系统拓扑看，**“会话生命周期”与“工作区文件生命周期”彼此独立**：删除会话不会自动删掉执行环境里的文件，反之执行环境重启也不抹除 Bedrock 上已落盘的 `items`。

```mermaid
flowchart LR
    App["业务应用<br/>(IAM Role Session + SigV4)"] -->|"POST /openai/v1/agents/sessions/{id}/events"| BMA["Bedrock Managed Agents<br/>(托管 Codex Harness + 会话存储)"]
    BMA -->|"Assume session role<br/>(需 ManagedAgentsExecutionRole=enabled)"| Model["Bedrock 托管 OpenAI 模型<br/>(例: global.openai.gpt-5.6-luna)"]
    BMA -->|"远程 MCP 调用"| GW["AgentCore Gateway<br/>(Lambda / Secrets Manager)"]
    Exec["codex exec-server<br/>(运行于客户自控环境)"] -->|"主动出站 SigV4 连接<br/>(无入站端口)"| BMA
    Exec --> Local["本地工作区文件<br/>+ SKILL.md + STDIO MCP<br/>(仅暴露 allowed_tools)"]
    BMA -.->|"流式 SSE events<br/>持久化 items 审计"| App
```

开发者仅需修改 `session` 创建时的 `environment.type` 参数，即可在同一套 API 下切换三种执行形态：【官方披露】

| 执行环境类型 | 客户需提供的基础设施 | 典型适用场景 | 关键隔离与状态边界 |
| :--- | :--- | :--- | :--- |
| `none` | 无（零容器、零主机） | 纯对话、结构化输出、图像理解，或全部工具都是经 AgentCore Gateway 的远程 MCP | 无本地工作区，不能执行本地命令或加载 `SKILL.md` 技能 |
| `self_hosted` | 自有主机、工作区目录、出站网络与运行中的 `codex exec-server` | 复用现有开发者机器、容器或内部算力机群 | 依赖宿主机 IAM 角色与 OS 用户权限；启动时传入创建会话返回的 `environment ID` |
| `aws_bedrock_agentcore` | 预置了 `codex exec-server` 的 AgentCore Runtime | 希望 AWS 在客户自己账号内托管计算与存储资源 | 注意 **AgentCore Runtime 会话与 BMA 会话彼此独立**；session role 需额外授予 `bedrock-agentcore:InvokeAgentRuntime` 与 `bedrock-agentcore:StopRuntimeSession` |

这种“反向连接”拓扑与企业防火墙规范高度契合：在多租户私有网段或本地开发机上，传统“云端回调本地端口”往往需要打通 VPN 或反向隧道；而 `codex exec-server` 主动向 Bedrock 区域端点发起 SigV4 签名长连接，让工具执行留在数据与内网旁边，同时让控制面保持集中托管。

【编辑推演】博客未公开 `codex exec-server` 出站连接使用的具体传输协议（如 WebSocket 还是 gRPC 双向流）、断线重连退避策略、命令执行幂等键以及单条工具输出的截断阈值。对于跨天运行的长会话，若网络抖动发生在 `hold_payment` 等有副作用命令已发往执行端但回执未返回云端之前，业务侧仍需在工具内部自行实现幂等性保护，不可仅依赖会话层的事件重放。

---

## 3. API 契约与双轮发票核验实例

BMA 的**核心 API 数据与控制对象有五个**（另有执行环境、`exec-server` 与会话角色在原文 7 行概念表中一并界定）：**Agent**（可复用配置快照，含模型推理配置 ID、指令、工具与 `role_arn`）、**Session**（创建时拷贝一份 Agent 配置并持续到显式删除）、**Turn**（对单条输入消息的完整推理与工具调用循环）、**Items**（持久化审计记录，含消息、推理摘要、命令文本、退出码、stdout 与 `turn_id`）和 **Events**（实时流式进度）。

官方博客给出了用 `openai[bedrock]>=3.29.0` 驱动的示例代码；下方是其**四阶段调用骨架（精简版，删去了官方示例的 `wait_turn(session.id)` 轮询函数、`FAILED` 状态集合与 `try...finally` 清理，不可直接顺序运行；本文未在真实 AWS 账号实测）**：【官方披露】

```python
# 来源：AWS 博客官方示例的精简骨架（需 BMA_ROLE_ARN 与 IAM 角色会话；未经本环境实测）
from openai import OpenAI
from openai.providers import bedrock

client = OpenAI(provider=bedrock(
    region="us-east-1",
    endpoint="runtime",
    base_url="https://bedrock.us-east-1.amazonaws.com/openai/v1",
))

# 1. 一次创建 Agent（须填推理配置 ID，如 global.openai.gpt-5.6-luna）
agent = client.beta.agents.create(
    name="hello-bma",
    model="global.openai.gpt-5.6-luna",
    instructions="You are a concise assistant.",
    extra_body={"role_arn": role_arn},
)

# 2. 创建 Session（environment={"type": "none"} 时必须携带首条输入消息，并异步启动 Turn 1）
session = client.beta.agents.sessions.create(
    agent_id=agent.id,
    environment={"type": "none"},
    input="Remember the number 7. Reply with only OK.",
    stream=False,
)
# 官方完整示例此处先调用 wait_turn(session.id) 等待 Turn 1 完成，再进入 Turn 2

# 3. 发起后续 Turn 前先打开 events 流，避免漏掉快速完成事件
with client.beta.agents.sessions.events.stream(session.id) as events:
    client.beta.agents.sessions.events.create(
        session.id,
        events=[{"type": "agent.session.input.message",
                 "input": [{"role": "user", "content": [{"type": "input_text", "text": "Double it."}]}]}],
    )
    # 遍历 events 直到 agent.session.turn.completed；遇 failed/cancelled/error 抛异常

# 4. 事后按顺序读取持久化 items，并显式清理（Preview 阶段 BMA 不会自动删除）
items = client.beta.agents.sessions.items.list(session.id, order="asc").data
client.beta.agents.sessions.delete(session.id)
client.beta.agents.delete(agent.id)
```

为了展示长会话工程落地，AWS 设计了一个具体的 **“发票核验 Agent”** 场景：采购单约定 400 个显示器支架、单价 `USD 40`（总计 `USD 16,000`），而供应商首轮发票开了 `USD 18,400`，按 `(18,400 - 16,000) / 16,000` 复算刚好高出 **`USD 2,400`（`+15.0%`）**，触发“超出采购单 2% 即挂起”的财务策略。【官方披露】

| 架构组件 | 职责划分 | 权限与安全设计要点 |
| :--- | :--- | :--- |
| AgentCore Runtime | 托管发票文件与 Python 校验工作区 | 运行 `codex exec-server`，仅挂载任务所需文件 |
| Purchasing MCP（STDIO） | 暴露 `get_order` 与 `get_delivery` | 通过 `allowed_tools` 白名单收敛可见工具集 |
| `invoice-policy` Skill | 用自然语言描述“超 2% 即挂起”规则 | **官方明确警示：Skill 只引导模型，不负责强制执行规则** |
| Finance Tools（AgentCore Gateway） | 暴露 `hold_payment` 与 `clear_hold` | Lambda 独占 Secrets Manager API Key；由下游财务 API 决定该调用方无付款权限 |
| Trigger Lambda + DynamoDB | 监听发票到达/修改事件 | 维护 `invoice_id → session_id` 映射，确保纠错后仍路由到同一会话 |

第 1 轮收到 `USD 18,400` 发票后，Agent 调用 Python 与采购工具核出 `USD 2,400` 差额并调用 `hold_payment` 挂起待审；第 2 轮供应商补发 `USD 16,000` 正确发票时，**业务应用先将更正后的发票提供给 Agent（例如更新到工作区目录）**，再向同一会话发送一句新消息，Agent 核对无误后调用 `clear_hold`，**最终付款仍由人工执行**。最后由应用导出 `items` 归档合规审计记录，并显式删除 Session。

---

## 4. 安全边界、数据审计与跨厂商托管 Harness 横向对照

把这篇发布放到 **Runtime / Harness / Model / Eval & Infra / Safety & Limits** 五层看，它最值得关注的是**“大脑—状态—双手”三段式架构在 2026 年上半年率先提出、下半年开始向跨云厂商收敛**：

| 对比维度 | AWS BMA for OpenAI（2026-12） | OpenAI Agents API（2026-09） | Anthropic Managed Agents（2026-04） |
| :--- | :--- | :--- | :--- |
| 托管 Harness 核心 | OpenAI Codex Harness（跑在 Bedrock） | OpenAI 云端 Codex 级 Harness | Anthropic Claude Harness |
| 状态与审计原语 | `items`（持久化）+ `events`（流式） | 云端 Session + `capability_directories` 工作区（注：`Manifest` 为 2026-04 SDK 抽象） | 只追加外部事件日志（`getEvents` / `emitEvent`） |
| 计算解耦方式 | `none` / `self_hosted` / `AgentCore Runtime`（`exec-server` 主动出站） | 托管沙箱或 E2B / Modal / Daytona / Cloudflare 等 | 惰性拉起的隔离沙箱容器 |
| 认证与密钥边界 | 三重 IAM 角色 + SigV4（无 OpenAI API Key） | API Key + `vault_ids` 凭证库隔离 | Vault 代注 OAuth，密钥严禁入沙箱 |
| 静态加密与审计 | 默认 AWS 自有密钥（`AWS owned key`），可选客户 KMS；CloudTrail 记录管理事件，数据事件需自配 | 站内对照文未详述（待核实） | 站内对照文未详述（待核实） |

在定价与成本维度，预览期 BMA **不单独收取托管编排费**，账单取决于模型推理与实际启用的底层 AWS 资源；由于本篇博客未公布预览期 Token 单价、上下文压缩触发阈值、会话持久化保留成本（GA 后是否单列收费亦未知）与 `exec-server` 延迟开销，实际每任务总成本尚待核实。团队在评估时可按下列结构自行测算（括号内为启用对应可选组件时计费）：【编辑推演】
`总成本 = (主循环 + 压缩摘要 + 并行子代理) 推理 Token 费用 + AgentCore/自控主机时长费 + (可选) CloudTrail 数据事件费 + (可选) 网关/KMS 费`。需要特别留意：**开启并行子代理与高频上下文压缩会成倍抬高推理 Token 消耗**，不应仅按主循环轮次估算账单。

同时要警惕三个常被忽略的**真实约束与踩坑点**：
1. **Prompt 注入与“软规则”幻觉**：发票、邮件、网页均属不可信输入，博客直白强调 `SKILL.md` 里的业务红线（如“不得自行付款、超 2% 挂起”）**没有强制执行力**，必须下沉到下游 API 权限、IAM 或 Cedar 策略引擎（如 AgentCore Policy）里做硬阻断。
2. **默认推理配置与清理遗漏**：`model` 必须传 `global.openai.gpt-5.6-luna` 这类推理配置 ID（示例为 `global.` 前缀，实际前缀随目标 Region 变化）而非基础模型 ID，否则调用失败；同时 **Preview 阶段 Agent 与 Session 永不自动过期删除（GA 后策略仍待复核）**，若缺乏生命周期回收任务，容易累积长期保留的 `items`（含命令输出与推理摘要）合规暴露面。
3. **推理摘要 ≠ 完整思维链，数据事件默认关闭**：Figure 4 中的推理行仅是 `reasoning summaries`；且若想审计每次 `events` 发送与 `items` 读取，必须额外添加针对 `AWS::Bedrock::OpenAISession` 的 CloudTrail 高级事件选择器，否则只有 `CreateOpenAISession` 等管理事件落账。

---

## 5. 工程迁移建议

**值得直接借鉴**：① “反向出站 `exec-server` + 无入站端口”的企业混部模式；② `events`（实时流）与 `items`（事后可核验的命令、退出码与回执）双轨抽象；③ 严格拆开“业务引导 Skill”与“API/IAM 硬权限”的纵深思维；④ 将调用方、模型会话角色、执行环境角色三权分离。

**适合采用 / 不适合采用**：若团队已在 AWS 体系内受 IAM、KMS、区域数据驻留与 CloudTrail 审计约束，且希望用 OpenAI 模型承担跨小时/跨天的编码、文档核验、理赔或合同审核流程，BMA 可省去自建循环与会话存储。反之，若追求跨多云供应商自由切换底层模型、需要完全掌控上下文压缩算法与原始 CoT、或场景对亚百毫秒级端到端延迟敏感，自建轻量循环或使用开源 Harness 仍更可控。此外，BMA 现阶段仍处 Preview，生产核心链路需先确认目标区域支持矩阵（查阅外链 *Supported Regions and Endpoints* 文档）、配额上限与 SLA，并保留可切换的模型与回退路径。

---

## 原文出处与阅读延伸

- **AWS 官方技术博客**：*Introducing Amazon Bedrock Managed Agents for OpenAI (preview)*（2026-12-28，Fahad Ahmed & Henry Ipince）— [英文原文](https://aws.amazon.com/blogs/machine-learning/introducing-amazon-bedrock-managed-agents-for-openai-preview/)
- **证据说明**：本文依据 AWS 公开博客全文（含 5 张结构表、架构文字说明与 Python 示例）整理核验，未在真实 AWS 环境中执行 Preview API 或验证 `exec-server` 底层传输协议；本篇博客未披露延迟基准、压缩阈值、具体区域列表（外链官方文档）或与自建循环的定量对照。
- **站内延伸**：[Harness Engineering 词条](../../../concepts/harness-engineering/) · [Anthropic Managed Agents：大脑与双手解耦](../../anthropic/anthropic-managed-agents/) · [OpenAI Agents API 与下一代 SDK](../../openai/openai-agents-api/) · [展开 Codex Agent 主循环](../../openai/openai-codex-loop/) · [下一代 AgentCore 运行时](../aws-agentcore-nextgen/)
