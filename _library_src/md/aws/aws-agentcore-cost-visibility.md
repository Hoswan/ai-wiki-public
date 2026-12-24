## 1. 为什么企业级 Agent 规模化的第一道拦路虎是“算不清账”

2026 年 12 月 18 日，AWS 在 Machine Learning Blog 推出《Agent 成本工程系列》首篇：**《Understanding AI agent costs: Agent-level cost visibility with Amazon Bedrock AgentCore》**，系统拆解了在 re:Invent 2026 亮相预览的 **Span 级成本归因、CloudWatch 成本告警、CloudWatch Omni 跨云租户分账，以及基于代码的任务成本效率评估器**。

AWS CEO Matt Garman 在 re:Invent 上点破了一个尴尬现实：**越来越多客户不是因为 Agent 能力不行而叫停上线，而是因为“失控账单恐惧症”**。与传统微服务不同，Agent 在运行时动态决定思考轮数、模型选择与工具调用路径，同样一个问题可能只调 1 次小模型，也可能拉起浏览器 + 代码沙箱狂转 10 轮。第三方分析师 Forrester（2026-12-10，经 Dinero IT 引述）甚至举了一个警示性极端场景：**在 Bedrock 默认仅靠吞吐配额限流的环境下，单个 Claude Sonnet 4.5 部署一小时最多可烧约 USD 900，一个周末无人察觉就能烧穿 USD 40,000**。

> **30 秒大白话速懂**：给传统微服务看账单就像给固定班车算油钱，跑一趟烧多少心里有数；给 AI Agent 看账单则像派一个能自己打车、点外卖、开会议室的出差员工——**你不仅要知道月底总账花了多少钱，还得拆开看每一张小票（Span），更要算清楚“这笔钱到底把合同签下来没有，还是白白逛了十圈空手而归”**。

> **核心结论速览**：账单管理必须从 **Tokenomics（算消耗了多少 Token）** 升级为 **Taskonomics（算每成功交付一个业务结果花了多少钱）**。在 AWS 的四智能体投研备忘录演示中，**单轮会话的推理成本占比为 61.8%，而四轮会话飙升至 94.6%**——看不清这一拆分，优化方向从一开始就会指错。

---

## 2. 三层成本治理版图与多 Agent 样本拓扑

AWS 在 re:Invent 2026 将成本控制拆为自顶向下的三层能力（当前多项处于预览阶段）：
1. **企业级 AI 成本治理（AI Cost Governance）**：跨 Bedrock、Kiro、Quick 的统一预算视图（注：Forrester 指出目前强制阻断力度不一，Bedrock 支持账号级硬上限，Kiro 与 Quick 仅支持告警不阻断）；
2. **机群成本（Fleet Cost in AWS Agent Registry，预览）**：跨账号汇总每个 Agent 的总账单、归属团队与生产审批状态；
3. **单体与步骤级成本（Agent Cost in AgentCore Observability，预览）**：下钻到 `Agent → Session → Trace → Span` 七大资源维度（模型推理、Runtime 算力、Gateway、Memory、Browser、Code Interpreter、在线评估）。

文章用一套基于 **Strands Agents SDK + ADOT（`aws-opentelemetry-distro`）** 的四智能体投研备忘录系统做实操示范：

```mermaid
flowchart LR
    Q["分析师提问 (ticker)"] --> O["Orchestrator<br/>(路由 + 汇总，2 次模型调用)"]
    O --> M["market_data Agent<br/>(Gateway 查 SEC EDGAR + Browser)"]
    O --> QT["quant Agent<br/>(Code Interpreter 算账)"]
    O --> MW["memo_writer Agent<br/>(AgentCore Memory 记写作风格)"]
    O --> OT["ADOT OpenTelemetry<br/>(每 Span 附 USD 成本属性)"]
    OT --> CW["CloudWatch / Omni<br/>(告警 + 租户分账 + 效率评估)"]
```

---

## 3. Span 级账本结构：关键字段与“unavailable 铁律”

启用前置条件很容易踩漏——**必须在目标账号与 Region 同时打开两处开关**：一是 CloudWatch Transaction Search（默认关闭），二是**逐资源开启 Tracing**（Runtime + Gateway + Memory + Code Interpreter + Browser）。如果只开了 Runtime 而漏开工具资源追踪，仪表盘里就只会看到模型调用费用，其余工具费用全部隐身。

以下是博客公布的真实模型调用 Span 精简样本（`us.anthropic.claude-opus-4-6-v1`）：

```text
name = chat us.anthropic.claude-opus-4-6-v1
attributes.gen_ai.operation.name         = chat
attributes.gen_ai.request.model          = us.anthropic.claude-opus-4-6-v1
attributes.gen_ai.usage.input_tokens     = 247
attributes.gen_ai.usage.output_tokens    = 41
attributes.aws.cost.inference.token.input  = 0.0013585
attributes.aws.cost.inference.token.output = 0.0011275
attributes.aws.cost.total                  = 0.002486
attributes.aws.cost.currency               = USD
attributes.session.id                      = finres-lifelike3-20261201-2214-...
```

工程设计上有四个极值得自建平台借鉴的细节：
1. **缓存 Token 自动计入总价**：`aws.cost.total` 已含缓存读写费，同时单独拆出输入/输出明细；非推理组件通过 `aws.agentcore.<service>.<dimension>` 上报（例如长期记忆检索）；
2. **绝不把“算不出价”静默写成 USD 0**：任何无法定价的 Span 一律标记为 **`"unavailable"`**，严防遥测缺口被误读为“免费调用”；
3. **异步延迟与口径边界**：Runtime 算力按**会话粒度、1 分钟间隔**上报，比模型调用 Span 晚数分钟到达；全部数字基于 **AWS 公开牌价估算（不含私有协议折扣），仅用于运维监控与优化，不可拿来财务对账**；
4. **占比决定药方**：在演示样本中，单轮会话推理占 **61.8%**（剩余近 4 成在算力与工具沙箱上，应去优化容器冷启动与资源配额），而四轮会话推理占 **94.6%**（此时优化容器毫无意义，必须砍 Prompt 体积、输出长度或切小模型）。

---

## 4. 主动告警与跨云租户分账：从被动看表到自动派单

只在控制台看排名属于事后救火。开启按 Agent 与 Region 的成本指标开关后（默认关闭，且**不回填开启前的历史数据**），AgentCore 会向 `AgentCore/CostGovernance` 命名空间发布 `EstimatedCostByAgent` 与 `EstimatedCostTotal`，工程师可直接用美元而不是 Token 数设告警：

```bash
aws cloudwatch put-metric-alarm \
  --alarm-name finres-orchestrator-estimated-cost-5min \
  --namespace AgentCore/CostGovernance \
  --metric-name EstimatedCostByAgent \
  --dimensions Name=AgentId,Value="$ORCHESTRATOR_ENDPOINT_ARN" Name=Currency,Value=USD \
  --statistic Sum --period 300 --evaluation-periods 1 \
  --threshold 1.25 --comparison-operator GreaterThanThreshold \
  --treat-missing-data notBreaching
```

面对多账号、多 Region 甚至多云部署的团队，**Amazon CloudWatch Omni** 提供了统一的 SSO 视图，并支持按任意自定义 OTEL Baggage 属性（如示例中的 **`tenant ID`**）做成本分组分摊。告警支持分级阈值（示例：**USD 15/小时 warning、USD 40/小时 critical**），并可勾选 **Auto-trigger an investigation with your agent**——阈值一破，自动唤起排障 Agent 关联指标、日志与 Trace 找根因。

---

## 5. 点睛之笔：用 1 行确定性公式把“成本”与“成功”绑在一起

单纯按美元排序会制造致命幻觉：**一个跑了 2 美元但失败的会话是纯亏损；若成功率只有 50%，你的真实“每成功任务成本”就是平均会话成本的 2 倍。** AWS 示范了一种极克制的**代码化会话级自定义评估器**——明确强调“只是加法和一次除法，别拿 LLM-as-a-Judge 去做算术”：

```text
成本效率分 = min(2.0,  baseline_cost × goal_outcome_score / session_cost)
```

其中 `baseline_cost` 建议取**同类成功会话的中位成本**，容忍带宽（tolerance）默认 **`1.5×`**；`goal_outcome_score` 启用内置在线评估 `Builtin.GoalSuccessRate` 并按 `session.id` 关联（**关键坑点**：多智能体共享同一 `session.id`，必须只筛选 `aws.evaluation.target.cloud.resource_id` 匹配 **Orchestrator Runtime ARN** 的结果，因为总控才对最终用户目标负责）。

由此将所有会话自动切入**四象限分诊看板**：

| 分诊象限 | 判定条件 | 工程排查优先级与动作 |
| :--- | :--- | :--- |
| **`Wasted spend`（浪费性失败）** | 任务失败 **且** 成本超容忍上限 | **P0 最先查**：死循环、失控检索或冗长报错重试 |
| **`Costly success`（昂贵成功）** | 任务成功 **但** 成本超容忍上限 | **P1 优化候选**：裁上下文、切小模型、缓存工具结果 |
| **`Cheap failure`（廉价失败）** | 任务失败 **但** 成本在容忍内 | 常见于早期鉴权失败、配置错误或路由误判 |
| **`Efficient`（高效成功）** | 任务成功 **且** 成本在容忍内 | 健康基线，可沉淀为回归参照集 |

---

## 6. 按资源占比对症下药：AgentOps 降本速查手册与上线清单

有了 Span 级拆账之后，工程团队最容易犯的错误仍是“哪里贵就先改哪里”，而忽略了**成本占比决定了优化杠杆**。下表整理了七大资源维度的典型排查抓手（直接对应 AgentCore Observability 的 `Cost by resource type` 视图）：

| 主导成本维度 | 常见失控症状 | 优先工程优化动作 |
| :--- | :--- | :--- |
| **模型推理（Inference）** | 四轮以上会话占比逼近 **90%–95%**，单轮输入/思考 Token 暴涨 | 裁剪无效工具返回、开启 Prompt Caching、把检索/路由子代理切至低价档模型、限制最大思考预算 |
| **Runtime 算力** | 短会话/单轮会话中占比近 3–4 成，存在长时挂起空转 | 检查容器空闲驻留时长与冷启动策略、复用会话沙箱、排查是否同步阻塞等待外部慢 IO |
| **Memory（长期记忆）** | 每轮高频无脑写入或召回大段历史记忆 | 改用按需检索门控、合并重复记忆抽取批次、对只读短问答跳过长期记忆写入 |
| **Gateway / Browser / Code** | 频繁拉起无头浏览器或重复查询同一外部 API | 对热点外部查询加缓存层、优先用轻量 API/MCP 替代浏览器点击、为代码沙箱设严格超时 |
| **在线评估（Evaluations）** | 对 100% 流量同步跑昂贵 LLM-as-a-Judge | 机械可算指标（如成本效率、格式合法率）一律改写为确定性代码评估器，仅抽样高价值会话跑 LLM 裁判 |

在正式把多智能体推进生产之前，团队无论是否采用 AWS 托管栈，都可以直接核对如下**四项上线前成本护栏清单**：
1. **双开关核验与历史盲区告知**：确认底层日志搜索（如 CloudWatch Transaction Search）与**每一个工具子资源**的 Tracing 均已开启，并明确告知财务与值班同事“指标开启前无历史回填、Runtime 算力存在数分钟入库延迟”；
2. **绝不把“算不出”当免费**：自建 OpenTelemetry 管线时，严格沿用 `"unavailable"` 标记缺失单价的 Span，严禁兜底填 `0`，防止某新模型上线忘了配价格表导致隐性烧钱；
3. **分账口径与财务对账物理隔离**：研发监控层使用公开牌价估算做趋势告警与版本对比（如灰度新版本对比老版本 `Efficient` 象限占比），月末财务核销仍以云厂商账单明细与私有折扣协议为准；
4. **先立硬上限再放开自动化**：监控告警只能发通知（甚至自动唤醒排障 Agent），无法阻断正在狂奔的死循环；上生产前必须核验**账号级/网关级硬配额与单会话最大步数熔断器**已处于生效状态（尤其注意 Kiro/Quick 等部分服务目前仍仅告警不阻断）。

---

## 原文出处与阅读延伸

- **官方技术博客**：*Understanding AI agent costs: Agent-level cost visibility with Amazon Bedrock AgentCore*（2026-12-18）— <https://aws.amazon.com/blogs/machine-learning/understanding-ai-agent-costs-agent-level-cost-visibility-with-amazon-bedrock-agentcore/>
- **第三方补充视角**：Dinero IT 引述 Forrester（2026-12-10）风险案例（<https://dineroit.com/en/insights/agentcore-agent-cost-visibility-ai-agent-budgets>）
- **站内延伸**：[AWS re:Invent 2026 成本控制与机群治理全景](../aws-reinvent-2026-fleets/) · [Harness 工程实战：Deep Insight 生产化](../aws-deep-insight-harness/) · [Harness Engineering 词条](../../../concepts/harness-engineering/)
